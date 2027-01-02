# -*- coding: utf-8 -*-
"""Axirack 站点唯一构建入口 —— 把构建顺序与全部铁律固化成一条命令。

为什么需要它
------------
历史上多次踩坑，根因都是"构建顺序/参数靠人记"：

1. ``build_jmsd.py`` 的画廊默认是**开启**的（``INCLUDE_GALLERY = True``），
   只有显式传 ``--no-gallery`` 才关闭。漏传一次就会把金马时代 1346 款产品的
   全部爬取图复制进站点，站点从 ~234MB 膨胀到 ~669MB，触发托管平台 413。
2. ``build_v8.py`` 会把宁畅 / Dell / HPE 的**未压缩原始 PNG** 复制进产物目录。
   漏跑压缩步骤，站点会从 ~214MB 反弹到 ~368MB。
3. ``build_site.py`` / ``build_products.py`` / ``build_v8.py`` **没有 argparse**，
   拿 ``--help`` 去探测会**直接执行一次真实构建**（本项目已因此误触发过一次）。

所以：请不要单独调用各个 build_*.py，也不要用 ``--help`` 探测它们。
统一用本脚本。

用法
----
    python tools/rebuild.py            # 完整重建（含审计、llms、sitemap）
    python tools/rebuild.py --clean    # 先把 site/ 重置到 gh-repo 已提交基线再重建
    python tools/rebuild.py --no-audit # 跳过审计（仅调试用，勿用于发布）

⚠ --clean 不是「清空目录」：本站是「以 gh-repo 已提交产物为种子增量重建」，
   assets/css/style.css、assets/js/main.js 以及已压缩图片只存在于 gh-repo/assets/，
   build_*.py 并不从零生成它们。把 site/ 清空会导致 build_products.py 直接
   FileNotFoundError。所以 --clean 会先从 gh-repo 拷回基线（排除 .git/.github/tools/ref），
   再跑构建。

铁律（顺序不可颠倒、参数不可省略）
------------------------------------
    build_site.py
    build_trust_pages.py             # 6 个信任/合规页三语版（页脚链接目标）
    build_products.py
    build_jmsd.py --no-gallery        # 省略 = 体积暴涨 + 平台 413
    build_v8.py
    build_blog.py                    # 5 篇博客 + 全站详情页卖点/FAQ 幂等增强
    optimize_images.py
    optimize_images.py --report site/assets/products_ntx site/assets/products_v8 site/assets/products_cat8
    fix_canonical.py --write-site      # canonical 合并（幂等）；必须在 sitemap 之前、audit 之前
    seo_geo_automation.py gen-llms --update-robots
    seo_geo_automation.py sitemap
    seo_geo_automation.py audit        # BLOCK > 0 中止
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SITE = ROOT / "site"
REF = ROOT / "ref"

INDEXNOW_KEY = "01999dcebdb745b3"

# 产物根目录里必须保留的文件（--clean 时不要删）
KEEP_IN_SITE = {"01999dcebdb745b3.txt"}


def log(msg: str) -> None:
    print(f"[rebuild] {msg}", flush=True)


def run(cmd: list[str], label: str, must_pass: bool = True) -> int:
    t0 = time.time()
    log(f"▶ {label}: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    dt = time.time() - t0
    out = (proc.stdout or "").rstrip()
    err = (proc.stderr or "").rstrip()
    if out:
        for line in out.splitlines()[-25:]:
            print(f"    {line}")
    if err:
        for line in err.splitlines()[-15:]:
            print(f"    ! {line}")
    status = "OK" if proc.returncode == 0 else f"FAIL({proc.returncode})"
    log(f"◀ {label} {status} {dt:.1f}s")
    if must_pass and proc.returncode != 0:
        log(f"步骤失败，中止重建：{label}")
        sys.exit(proc.returncode)
    return proc.returncode


def site_stats() -> dict:
    html = sum(1 for _ in SITE.rglob("*.html"))
    files = sum(1 for _ in SITE.rglob("*") if _.is_file())
    total = sum(f.stat().st_size for f in SITE.rglob("*") if f.is_file())
    return {"html": html, "files": files, "mb": total / 1024 / 1024}


GH = ROOT / "gh-repo"
SEED_EXCLUDE = {".git", ".github", "tools", "ref"}


def seed_from_ghrepo() -> bool:
    """把 gh-repo 里已提交的站点产物拷回 site/ 作为构建种子。

    style.css / main.js / 已压缩图片只存在于 gh-repo/assets/，
    build_*.py 不生成它们，只做增量更新。
    """
    if not GH.is_dir():
        log("[WARN] gh-repo 不存在，无法从已提交基线重置")
        return False

    def _ignore(_dirs, names):
        return {n for n in names if n in SEED_EXCLUDE}

    shutil.copytree(GH, SITE, ignore=_ignore, dirs_exist_ok=True)
    log("已从 gh-repo 重置 site/ 基线（排除 .git/.github/tools/ref）")
    return True


def main() -> int:
    clean = "--clean" in sys.argv
    do_audit = "--no-audit" not in sys.argv

    log(f"站点根目录: {SITE}")
    if clean:
        if not GH.is_dir():
            log("--clean 需要 gh-repo 基线存在，中止")
            return 2
        if SITE.exists():
            log("--clean: 清空 site/（保留 IndexNow key 文件）")
            for item in SITE.iterdir():
                if item.name in KEEP_IN_SITE:
                    continue
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    try:
                        item.unlink()
                    except OSError:
                        pass
    SITE.mkdir(parents=True, exist_ok=True)
    if clean or not (SITE / "assets" / "css" / "style.css").is_file():
        seed_from_ghrepo()

    py = sys.executable or "python"

    log("=" * 60)
    log("构建阶段")
    log("=" * 60)
    run([py, str(TOOLS / "build_site.py")], "build_site.py")
    run([py, str(TOOLS / "build_trust_pages.py")], "build_trust_pages.py")
    run([py, str(TOOLS / "build_products.py")], "build_products.py")
    run([py, str(TOOLS / "build_jmsd.py"), "--no-gallery"], "build_jmsd.py --no-gallery")
    run([py, str(TOOLS / "build_v8.py")], "build_v8.py")
    # build_blog.py 末尾会调用 build_products.enhance_detail_files()，
    # 必须在三个详情构建器全部跑完之后执行，保证 own/jmsd/v8 详情页都被增强。
    run([py, str(TOOLS / "build_blog.py")], "build_blog.py")
    # v15 站内搜索：搜索页（/search/ 三语，noindex）+ 每语言索引 JSON。
    # 依赖 build_site 外壳与真实产品数据，放在详情构建器之后。
    run([py, str(TOOLS / "build_search_index.py")], "build_search_index.py")
    # 终态分页清理：所有扩展构建器已注册 SKU，此刻的分页数才是真实的，
    # 删除超出终态的旧 /page/N/ 目录（v14 起 build_site.py 不再即时 purge）。
    run([py, "-c",
         "import sys; sys.path.insert(0, r'%s'); import build_site as B; "
         "B.purge_all_stale_pages()" % str(TOOLS)],
        "purge_all_stale_pages")

    log("=" * 60)
    log("图片压缩阶段（build_v8 之后两步，顺序不可省）")
    log("=" * 60)
    run([py, str(TOOLS / "optimize_images.py")], "optimize_images.py")
    run([py, str(TOOLS / "optimize_images.py"), "--report",
         "site/assets/products_ntx", "site/assets/products_v8", "site/assets/products_cat8"],
        "optimize_images.py --report（ntx/v8/cat8）")

    # IndexNow 公开验证文件必须随产物上线，否则服务端校验失败
    key_file = SITE / f"{INDEXNOW_KEY}.txt"
    if not key_file.exists():
        key_file.write_text(INDEXNOW_KEY + "\n", encoding="utf-8")
        log(f"已生成 IndexNow key 文件: {key_file.name}")

    log("=" * 60)
    log("SEO/GEO 阶段")
    log("=" * 60)

    # ---- canonical 合并（v13 启用；当前默认关闭）----
    # 为什么最终必须进构建流水线：CI 每次都会「从 ref/ 重新构建全站」，
    # 如果合并只是构建之后的一次性后处理，下一次定时重建会把合并结果整个冲掉。
    # 顺序铁律：必须在 sitemap 之前、audit 之前；该步骤幂等。
    #
    # v12a 为何默认关闭：v12 接入 l10n_body / en_body 后，ru/fa 正文与 en 正文
    # 结构不同，判重簇发生真实变化（259 簇 / 273 输家），fix_canonical.py 的
    # 「簇同构性」「hreflang 完整性」两道闸门按设计拒绝写盘（FAIL，未修改 site/）。
    # 这是安全拦截，不是可绕过的错误。整套 v13 资产（canonical-map.json、
    # redirect-map.json、cloudflare-worker-redirect.js）已备好，待闸门重新 PASS
    # 后再用 --canonical 打开，切忌关掉闸门硬写。
    if "--canonical" in sys.argv:
        run([py, str(TOOLS / "fix_canonical.py"), "--write-site"],
            "fix_canonical.py --write-site（canonical 合并 + 301 映射 + sitemap 剔除）")
    else:
        log("canonical 合并未启用（v13 待闸门通过；加 --canonical 显式开启）")

    run([py, str(TOOLS / "seo_geo_automation.py"), "gen-llms", "--update-robots"],
        "gen-llms --update-robots")
    run([py, str(TOOLS / "seo_geo_automation.py"), "sitemap"], "sitemap")

    if do_audit:
        log("=" * 60)
        log("审计阶段")
        log("=" * 60)
        rc = run([py, str(TOOLS / "seo_geo_automation.py"), "audit"], "audit", must_pass=False)
        if rc != 0:
            log("审计未通过（BLOCK > 0），已中止。产物不可发布，请先修复。")
            return rc

    st = site_stats()
    log("=" * 60)
    log(f"重建完成：HTML {st['html']} | 文件 {st['files']} | 体积 {st['mb']:.1f}MB")
    log("下一步：robocopy site gh-repo /E /R:1 /W:1 → commit → push → Cloudflare 自动发布")
    log("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
