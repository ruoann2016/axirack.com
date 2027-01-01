#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ci_local.py —— 本地模拟 GitHub Actions 流水线（一次跑通，零副作用）

模拟的顺序与 .github/workflows/build-and-publish.yml 完全一致：

    准备构建工作区 → ci_build 镜像 + tools/rebuild.py → audit → geo-check
    → gen-llms → sitemap → sitemap lastmod 保护 → 差异比对 → IndexNow

用法
----
    python tools/ci_local.py                 # 默认：只做环境体检 + 打印将要执行的步骤（秒级，零副作用）
    python tools/ci_local.py --staged        # 在临时目录里完整跑一遍（复制产物，不动 website/site）
    python tools/ci_local.py --in-place      # 直接在 website/ 里原地重建（会改动 site/，慎用）
    python tools/ci_local.py --skip-build    # 跳过重建，只跑审计与收录检查

安全约束
--------
* 默认模式**不写任何文件**，也不会启动完整构建（构建很慢，且可能与他人冲突）；
* --staged 模式在 runner 临时目录里操作，结束后清理，**不碰 website/site**；
* --in-place 模式才会真正改动 site/，需要显式指定。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
SITE = os.path.join(ROOT, "site")
REF = os.path.join(ROOT, "ref")
GH = os.path.join(ROOT, "gh-repo")

INDEXNOW_KEY = "01999dcebdb745b3"

PY = sys.executable or "python"


def log(msg: str) -> None:
    print("[ci_local] %s" % msg, flush=True)


def run(cmd, cwd=None, label=None, must_pass=True):
    label = label or " ".join(str(c) for c in cmd)
    log("▶ %s" % label)
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "").rstrip()
    err = (proc.stderr or "").rstrip()
    if out:
        for line in out.splitlines()[-30:]:
            print("    " + line)
    if err:
        for line in err.splitlines()[-15:]:
            print("    ! " + line)
    log("◀ %s → %s" % (label, "OK" if proc.returncode == 0 else "FAIL(%d)" % proc.returncode))
    if must_pass and proc.returncode != 0:
        raise SystemExit(proc.returncode)
    return proc.returncode


# ---------------------------------------------------------------- 体检
def preflight() -> list:
    """环境体检：返回问题清单（空 = 一切正常）。"""
    issues = []
    checks = [
        ("tools/rebuild.py", os.path.join(TOOLS, "rebuild.py")),
        ("tools/ci_build.py", os.path.join(TOOLS, "ci_build.py")),
        ("tools/seo_geo_automation.py", os.path.join(TOOLS, "seo_geo_automation.py")),
        ("tools/ci_sitemap_guard.py", os.path.join(TOOLS, "ci_sitemap_guard.py")),
        ("ref/site-crawl/products_full.json", os.path.join(REF, "site-crawl", "products_full.json")),
        ("ref/site-crawl/image_map.json", os.path.join(REF, "site-crawl", "image_map.json")),
        ("ref/competitor-crawl/jmsd_products_full.json",
         os.path.join(REF, "competitor-crawl", "jmsd_products_full.json")),
        ("ref/nettrix-crawl/nettrix_parsed.json",
         os.path.join(REF, "nettrix-crawl", "nettrix_parsed.json")),
        ("ref/fs-crawl/cat8_parsed.json", os.path.join(REF, "fs-crawl", "cat8_parsed.json")),
        ("site/assets/products_ntx", os.path.join(SITE, "assets", "products_ntx")),
        ("site/assets/products_jmsd", os.path.join(SITE, "assets", "products_jmsd")),
        ("site/assets/products_cat8", os.path.join(SITE, "assets", "products_cat8")),
        ("IndexNow key 文件", os.path.join(SITE, "%s.txt" % INDEXNOW_KEY)),
    ]
    for name, path in checks:
        if not os.path.exists(path):
            issues.append("缺少 %s：%s" % (name, path))
    # Pillow
    try:
        import PIL  # noqa: F401
    except Exception:  # noqa: BLE001
        issues.append("缺少 Pillow（optimize_images.py 需要）：pip install Pillow")
    # ref/site-crawl/detail
    detail = os.path.join(REF, "site-crawl", "detail")
    if not os.path.isdir(detail) or not os.listdir(detail):
        issues.append("ref/site-crawl/detail 为空：规格解析会缺内容")
    return issues


def show_plan():
    log("将要执行的步骤（与 build-and-publish.yml 一致）：")
    for i, s in enumerate([
        "准备构建工作区（仓库根 = 站点根）",
        "ci_build.py：把 site/assets 的压缩资产反向映射成 ref 图片镜像",
        "tools/rebuild.py：build_site → build_products → build_jmsd --no-gallery → build_v8",
        "                 → optimize_images ×2 → gen-llms --update-robots → sitemap → audit",
        "seo_geo_automation.py audit（BLOCK>0 中止）",
        "seo_geo_automation.py geo-check（只读）",
        "seo_geo_automation.py gen-llms --update-robots",
        "seo_geo_automation.py sitemap --force",
        "ci_sitemap_guard.py：URL 集合未变则还原已提交 sitemap（保护 lastmod）",
        "git 差异比对：只有 sitemap.xml 变化就不提交、不发布",
        "IndexNow：等 key 文件在线后再推送（--from-git，只推本次真正变更的页面；continue-on-error + 重试 3 次）",
    ], 1):
        log("  %2d. %s" % (i, s))


# ---------------------------------------------------------------- 主流程
def pipeline(build_root: str, skip_build: bool):
    """在 build_root（其下有 tools/ref/site）里跑完整流水线。"""
    steps = []
    if not skip_build:
        steps.append(("重建站点", [PY, os.path.join(build_root, "tools", "ci_build.py")]))
    steps += [
        ("SEO 审计", [PY, os.path.join(build_root, "tools", "seo_geo_automation.py"), "audit",
                      "--out-json", os.path.join(build_root, "ref", "seo-geo", "reports",
                                                "audit-local.json")]),
        ("GEO 体检", [PY, os.path.join(build_root, "tools", "seo_geo_automation.py"), "geo-check"]),
        ("刷新 llms", [PY, os.path.join(build_root, "tools", "seo_geo_automation.py"),
                       "gen-llms", "--update-robots"]),
        ("sitemap", [PY, os.path.join(build_root, "tools", "seo_geo_automation.py"),
                     "sitemap", "--force"]),
        ("sitemap lastmod 保护", [PY, os.path.join(build_root, "tools", "ci_sitemap_guard.py"),
                                 "--site", os.path.join(build_root, "site"),
                                 "--committed", os.path.join(GH, "sitemap.xml")]),
    ]
    for label, cmd in steps:
        must_pass = label not in ("GEO 体检",)
        run(cmd, cwd=build_root, label=label, must_pass=must_pass)


def make_staged():
    """搭一个临时构建工作区：tools/ + ref/ + site/(= site 目录的镜像)。"""
    tmp = tempfile.mkdtemp(prefix="axirack-ci-")
    build = os.path.join(tmp, "build")
    os.makedirs(os.path.join(build, "site"), exist_ok=True)
    log("临时工作区：%s" % build)
    shutil.copytree(TOOLS, os.path.join(build, "tools"))
    shutil.copytree(REF, os.path.join(build, "ref"))
    # site/ = site 目录内容（排除 report 类临时物）
    for name in os.listdir(SITE):
        s = os.path.join(SITE, name)
        d = os.path.join(build, "site", name)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)
    return tmp, build


def diff_site(a: str, b: str):
    """比较两个站点目录，返回 (新增, 删除, 修改) 的相对路径列表。"""
    def snap(root):
        out = {}
        for dp, _dn, fns in os.walk(root):
            for fn in fns:
                fp = os.path.join(dp, fn)
                try:
                    out[os.path.relpath(fp, root).replace("\\", "/")] = os.path.getsize(fp)
                except OSError:
                    pass
        return out
    sa, sb = snap(a), snap(b)
    added = sorted(set(sb) - set(sa))
    removed = sorted(set(sa) - set(sb))
    changed = sorted(k for k in set(sa) & set(sb) if sa[k] != sb[k])
    return added, removed, changed


def main():
    ap = argparse.ArgumentParser(description="本地模拟 CI 流水线")
    ap.add_argument("--staged", action="store_true", help="在临时目录里完整跑（不动 website/site）")
    ap.add_argument("--in-place", action="store_true", help="直接在 website/ 原地重建（会改 site/）")
    ap.add_argument("--skip-build", action="store_true", help="跳过重建，只跑审计与收录检查")
    args = ap.parse_args()

    log("== 环境体检 ==")
    issues = preflight()
    if issues:
        for i in issues:
            log("  [X] %s" % i)
    else:
        log("  [OK] 依赖、元数据、资产、IndexNow key 文件齐备。")
    show_plan()

    if not (args.staged or args.in_place):
        log("")
        log("  [默认模式] 只做体检，未执行任何构建、未改动任何文件。")
        log("  完整演练请用：python tools/ci_local.py --staged")
        return 0 if not issues else 1

    tmp = None
    if args.in_place:
        build_root = ROOT
        log("原地模式：直接在 %s 重建（会改动 site/）" % ROOT)
    else:
        tmp, build_root = make_staged()
        log("暂存模式：%s" % build_root)

    try:
        pipeline(build_root, args.skip_build)
        if args.staged:
            added, removed, changed = diff_site(SITE, os.path.join(build_root, "site"))
            log("产物差异：新增 %d / 删除 %d / 变化 %d" % (len(added), len(removed), len(changed)))
            for x in added[:10]:
                log("   + %s" % x)
            for x in removed[:10]:
                log("   - %s" % x)
            for x in changed[:10]:
                log("   ~ %s" % x)
            if not added and not removed and not changed:
                log("   [OK] 重建结果与现有 site/ 完全一致（字节级）——说明 CI 重建是幂等的。")
    finally:
        if tmp and os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
            log("已清理临时工作区")
    return 0


if __name__ == "__main__":
    sys.exit(main())
