#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync_ghrepo.py —— 把「构建所需」的文件同步进 GitHub Pages 仓库

背景
----
GitHub Pages 仓库（gh-repo/）的**仓库根就是站点根**。它需要两类东西：

  A. 站点产物（site/ 的内容）—— 已经在了，由部署流程维护；
  B. 构建能力（tools/ + ref 元数据 + workflow）—— 本脚本负责同步。

关于 ref/ 的取舍（重要）
-----------------------
ref/ 原始爬取数据约 991MB，其中**图片约 500MB**。图片绝不能进 Git：

  · GitHub 单文件上限 100MB，仓库总体积也不建议超过 1GB；
  · 图片二进制在 Git 里几乎无法增量压缩，每轮重建都会把仓库撑大；
  · 更关键：图片**早被 optimize_images.py 压缩过并提交在 site/assets/**，
    CI 重��建只需要 HTML，图片直接复用已提交资产即可。

所以 gh-repo 只入库 **结构化元数据**（约 19MB），图片由 CI 在运行时
用「资产反向映射」（tools/ci_build.py）现场补齐。

同步清单
--------
    gh-repo/tools/            构建与自动化脚本（.py）
    gh-repo/ref/site-crawl/   products_full.json / image_map.json / detail/*.html
    gh-repo/ref/competitor-crawl/ jmsd_products_full.json / jmsd_category_map.json
    gh-repo/ref/nettrix-crawl/    nettrix_parsed.json
    gh-repo/ref/fs-crawl/         cat8_parsed.json
    gh-repo/.github/workflows/    CI 工作流
    gh-repo/requirements.txt      Python 依赖
    gh-repo/<IndexNow key>.txt    公开验证文件（必须随产物上线）
    gh-repo/README.md             仓库说明

用法
----
    python tools/sync_ghrepo.py --dry-run    # 只看会同步什么
    python tools/sync_ghrepo.py              # 实际同步（不提交、不推送）
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
REF = os.path.join(ROOT, "ref")
SITE = os.path.join(ROOT, "site")
GH = os.path.join(ROOT, "gh-repo")

INDEXNOW_KEY = "01999dcebdb745b3"

# 单文件同步清单：(源, 目标相对 gh-repo 的路径)
FILES = (
    (os.path.join(SITE, "%s.txt" % INDEXNOW_KEY), "%s.txt" % INDEXNOW_KEY),
)

# 目录同步清单：(源目录, 目标目录相对 gh-repo, 是否递归)
DIRS = (
    (os.path.join(REF, "site-crawl"), "ref/site-crawl", False),
    (os.path.join(REF, "competitor-crawl"), "ref/competitor-crawl", False),
    (os.path.join(REF, "nettrix-crawl"), "ref/nettrix-crawl", False),
    (os.path.join(REF, "fs-crawl"), "ref/fs-crawl", False),
)

# ref 元数据白名单：**只同步构建链真正会读的文件**。
# 白名单之外的东西（竞品列表页、供应商页、各类抓取 HTML、解析脚本）
# 一律不进 Git —— 它们既不参与构建，又占几百 MB。
REF_FILES = (
    # site-crawl：产品元数据 + 图片映射 + 规格解析所需的详情页
    "site-crawl/products_full.json",
    "site-crawl/products.json",
    "site-crawl/image_map.json",
    "site-crawl/category_map.json",
    "site-crawl/detail",                       # 目录：detail/*.html
    # competitor-crawl：竞品扩展目录（1346 款）
    "competitor-crawl/jmsd_products_full.json",
    "competitor-crawl/jmsd_image_map.json",
    "competitor-crawl/jmsd_category_map.json",
    # nettrix-crawl：宁畅机型（19 款）
    "nettrix-crawl/nettrix_parsed.json",
    # fs-crawl：光纤跳线/线缆目录（113 款）
    "fs-crawl/cat8_parsed.json",
    # seo-geo：L3 机器可读 301 映射 —— sitemap 排除逻辑与 audit 豁免的唯一权威来源。
    # 必须入库：CI 的 sitemap 步骤要读它来剔除被合并的 303 条 URL。
    "seo-geo/redirect-map.json",
)

# ref/ 下的这些内容**绝不入库**（体积原因，CI 用镜像方式现场补齐）
REF_EXCLUDE_NOTE = """\
ref/ 里以下内容不进 Git：
  · ref/*/images/、ref/*/jmsd_images/、ref/*/cat8_images/  —— 原始爬取大图，约 500MB
  · 竞品列表页 / 供应商页 / 各类抓取 HTML                  —— 合计数百 MB
  · parse_*.py / crawl_*.py 等抓取脚本                     —— 一次性工具，无复现价值
CI 重建 HTML 时，图片由 tools/ci_build.py 从已提交的 site/assets/ 反向映射补齐，
构建链无需改动。
"""

TOOL_FILES = (
    "build_site.py", "build_products.py", "build_jmsd.py", "build_v8.py",
    "optimize_images.py", "site_content.py", "product_stock.py",
    "jmsd_stock.py", "ntx_stock.py", "extra2_stock.py", "cat8_stock.py",
    "seo_geo_automation.py", "rebuild.py", "ci_build.py",
    "ci_sitemap_guard.py", "ci_local.py", "fix_canonical.py",
    "ci_indexnow_sim.py",
    "check_real_images.py",
    # l10n_body.py 是 build_products.py 的硬依赖（`import l10n_body as L10N`），
    # 漏掉它 GitHub Actions 里的重建会直接 ImportError 崩掉，必须入库。
    "l10n_body.py",
    # en_body.py 是英文正文生成器（563 款原本没有英文描述正文的产品靠它补齐），
    # 同样是 build_*.py 的硬依赖，漏掉会让 CI 重建出的英文正文退回空白。
    "en_body.py",
    # catalog_facts.py 是 en_body.py 与 l10n_body.py 共用的事实抽取层，
    # 漏掉会让 CI 重建直接 ModuleNotFoundError: No module named 'catalog_facts'。
    "catalog_facts.py",
    # v14 信任/合规页（6 路径 × 3 语言，页脚链接目标）与博客/详情页增强生成器
    "build_trust_pages.py", "build_blog.py",
    # v15 站内搜索（/search/ 三语页 + 每语言索引 JSON 生成器）
    "build_search_index.py",
    # v12 本地化与性能验收脚本（可在 CI 里做质量闸门）
    "verify_localization.py",
    # 独立工具（无 import 依赖），一并入库便于在 CI 里复用
    "gen_outreach_copy.py", "sync_ghrepo.py",
)

# ref/site-crawl 需要带上的子目录（detail/*.html 是规格解析的输入）
REF_KEEP_SUBDIRS = {
    "site-crawl": ("detail",),
}


def md5(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: str, dst: str, dry: bool) -> str:
    if os.path.exists(dst) and md5(src) == md5(dst):
        return "same"
    if not dry:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    return "updated"


def sync_ref_entry(rel: str, dry: bool) -> int:
    """按白名单同步一个 ref 条目（文件或目录）。返回复制的文件数。"""
    src = os.path.join(REF, rel.replace("/", os.sep))
    dst = os.path.join(GH, "ref", rel.replace("/", os.sep))
    if not os.path.exists(src):
        return 0
    if os.path.isfile(src):
        copy_file(src, dst, dry)
        return 1
    n = 0
    for name in sorted(os.listdir(src)):
        s = os.path.join(src, name)
        if not os.path.isfile(s):
            continue
        if not name.lower().endswith((".html", ".json")):
            continue
        copy_file(s, os.path.join(dst, name), dry)
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description="同步构建所需文件到 GitHub Pages 仓库")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--gh", default=GH)
    args = ap.parse_args()
    gh = args.gh
    dry = args.dry_run

    if not os.path.isdir(gh):
        print("[ERROR] gh-repo 不存在：%s" % gh)
        return 2

    print("== 1. tools/ ==")
    for fn in TOOL_FILES:
        src = os.path.join(TOOLS, fn)
        if not os.path.isfile(src):
            print("   [SKIP] 源文件不存在：%s" % fn)
            continue
        dst = os.path.join(gh, "tools", fn)
        r = copy_file(src, dst, dry)
        print("   %-8s tools/%s" % ("[同]" if r == "same" else "[更新]", fn))

    print("== 2. ref/ 元数据白名单（不含图片与抓取页）==")
    for rel in REF_FILES:
        n = sync_ref_entry(rel, dry)
        print("   [写入] ref/%-42s %d 个文件" % (rel, n))
    print(REF_EXCLUDE_NOTE)

    print("== 3. IndexNow 公开验证文件 ==")
    for src, rel in FILES:
        if not os.path.isfile(src):
            print("   [WARN] 缺少 %s" % src)
            continue
        dst = os.path.join(gh, rel)
        r = copy_file(src, dst, dry)
        print("   %-8s %s" % ("[同]" if r == "same" else "[更新]", rel))

    print("== 4. requirements.txt ==")
    # 单一源：website/requirements.txt → gh-repo/requirements.txt
    # 以前这里是硬编码 "Pillow>=9.1\n"，会把精确锁定的版本号覆盖回范围版本，
    # 导致 CI 与本地的 Pillow 版本漂移 → 每次定时构建都提交一批全站图片差异。
    req_src = os.path.join(ROOT, "requirements.txt")
    req = os.path.join(gh, "requirements.txt")
    if not os.path.isfile(req_src):
        print("   [WARN] 缺少 %s，保持 gh-repo 现版本不动" % req_src)
    else:
        with open(req_src, encoding="utf-8") as f:
            content = f.read()
        if not os.path.exists(req) or open(req, encoding="utf-8").read() != content:
            if not dry:
                with open(req, "w", encoding="utf-8", newline="\n") as f:
                    f.write(content)
            print("   [更新] requirements.txt")
        else:
            print("   [同] requirements.txt")

    print("== 5. 仓库体积核对 ==")
    total = 0
    for dp, _dn, fns in os.walk(gh):
        if ".git" in dp.split(os.sep):
            continue
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    print("   gh-repo（不含 .git）约 %.1f MB" % (total / 1048576))

    if dry:
        print("\n  [DRY-RUN] 未写入任何文件。")
    else:
        print("\n  [DONE] 已同步到 gh-repo（未 commit、未 push）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
