#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ci_sitemap_guard.py —— CI 里的 sitemap lastmod 保护

问题
----
`seo_geo_automation.py sitemap` 用**各 HTML 文件的实际修改时间**当 lastmod。
在 CI 里，git checkout 会把每个文件的时间戳刷成「检出时刻」，
于是重算出来的 sitemap 会把 4692 条 URL 全部标成「刚刚更新」——
这对搜索引擎是假新鲜度信号，等于告诉 Google「全站每天都改」。

处理
----
1. 比对「重建后的 sitemap」与「仓库里已提交的 sitemap」的 **URL 集合**；
2. URL 集合一致 → 说明本次没有任何页面增删 → **还原已提交的 sitemap**
   （保留它正确的 lastmod）；
3. URL 集合有变化 → 保留新 sitemap（增删页面必须更新 lastmod），并打印差异明细。

用法
----
    python tools/ci_sitemap_guard.py --site <构建出的站点目录> --committed <仓库里的 sitemap.xml>
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys

RE_LOC = re.compile(r"<loc>(.*?)</loc>")


def locs(path: str) -> list:
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="ignore") as f:
        return RE_LOC.findall(f.read())


def main():
    ap = argparse.ArgumentParser(description="sitemap lastmod 保护（URL 集合一致则还原）")
    ap.add_argument("--site", required=True, help="重建后的站点目录")
    ap.add_argument("--committed", required=True, help="仓库里已提交的 sitemap.xml 路径")
    ap.add_argument("--sitemap-name", default="sitemap.xml")
    args = ap.parse_args()

    new_path = os.path.join(args.site, args.sitemap_name)
    new = locs(new_path)
    old = locs(args.committed)
    if not new:
        print("[ci_sitemap_guard] 新 sitemap 无 URL，跳过。")
        return 0
    if not old:
        print("[ci_sitemap_guard] 无已提交 sitemap 可比对，保留新文件。")
        return 0

    new_set, old_set = set(new), set(old)
    added = sorted(new_set - old_set)
    removed = sorted(old_set - new_set)
    if not added and not removed:
        shutil.copyfile(args.committed, new_path)
        # v14: 分片与 index 同样按文件 mtime 生成 lastmod，URL 集合未变时
        # 一并还原已提交版本，避免 CI checkout 时间戳造成每日假新鲜度与无意义 diff。
        committed_dir = os.path.dirname(os.path.abspath(args.committed))
        restored = ["sitemap.xml"]
        for name in sorted(os.listdir(committed_dir)):
            if name != "sitemap-index.xml" and not re.fullmatch(r"sitemap-\d+\.xml", name):
                continue
            src = os.path.join(committed_dir, name)
            dst = os.path.join(args.site, name)
            if os.path.isfile(src) and os.path.isfile(dst):
                shutil.copyfile(src, dst)
                restored.append(name)
        print("[ci_sitemap_guard] URL 集合一致（%d 条）→ 还原已提交 %s，"
              "保留正确的 lastmod。" % (len(new_set), ", ".join(restored)))
        return 0

    print("[ci_sitemap_guard] URL 集合有变化：新增 %d / 移除 %d → 保留新 sitemap。"
          % (len(added), len(removed)))
    for u in added[:10]:
        print("      + %s" % u)
    for u in removed[:10]:
        print("      - %s" % u)
    return 0


if __name__ == "__main__":
    sys.exit(main())
