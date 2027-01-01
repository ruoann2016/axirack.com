#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ci_build.py —— CI 构建适配器（不改任何构建脚本，可直接喂给 tools/rebuild.py）

为什么需要它
------------
构建链 build_site → build_products → build_jmsd → build_v8 需要 `ref/` 下的
**原始爬取图片**，这些图合计约 500MB，不适合进 Git 仓库。
但 CI 真正要重产出的是 **HTML**（正文、TDK、结构化数据、sitemap）；
图片资产早已被 optimize_images.py 压缩好并提交在 `site/assets/` 里。

做法：**把已提交的压缩图片「反向映射」回 ref/*/images/ 作为构建源**。

    ref/site-crawl/images/<原始长名>        ← site/assets/products/<slug>/<短名>
    ref/competitor-crawl/jmsd_images/<名>    ← site/assets/products_jmsd/<名>
    ref/nettrix-crawl/images/<名>            ← site/assets/products_ntx/<名>
    ref/fs-crawl/cat8_images/<名>            ← site/assets/products_cat8/<名>

映射用的是**字节级拷贝**，所以两边文件大小完全一致。而三个 copy_images()
的复制条件都是：

    if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
        shutil.copy2(src, dst)

大小相同 → **跳过复制** → 已提交的压缩资产原样保留，站点体积不会从 214MB
反弹到 368MB；同时 HTML 里引用的文件名与已提交版本完全一致。

用 0 字节占位文件是不行的：那会让 getsize 不相等，从而把占位文件复制进
site/assets，把好图覆盖成空文件。

因此本脚本的产物可以直接喂给唯一构建入口 `python tools/rebuild.py`，
不需要改动任何构建脚本，也不需要 monkeypatch。

用法
----
    python tools/ci_build.py --prepare-only   # 只做镜像 + 校验（秒级，不构建）
    python tools/ci_build.py                  # 镜像 + 校验 + 调 tools/rebuild.py
    python tools/ci_build.py --no-rebuild     # 镜像 + 校验，但不跑构建
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "ref")
SITE = os.path.join(ROOT, "site")
TOOLS = os.path.join(ROOT, "tools")

IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")


def basename_of(s: str) -> str:
    s = s.split("?", 1)[0].split("#", 1)[0]
    return s.replace("\\", "/").rsplit("/", 1)[-1]


def log(msg: str) -> None:
    print("[ci_build] %s" % msg, flush=True)


# ---------------------------------------------------------------- 镜像
def mirror_dir(src_asset_dir: str, dst_ref_dir: str, force: bool = False) -> tuple:
    """把资产目录整份拷到 ref 目录（同名）。返回 (文件数, 字节数)。

    默认**不覆盖**已存在的 ref 图片：本地 ref/ 里放的是抓取到的原始大图，
    覆盖成压缩版就再也回不去了。CI 工作区是全新的，ref 里没有图片，
    所以照样会被完整填充。
    """
    os.makedirs(dst_ref_dir, exist_ok=True)
    n = 0
    total = 0
    for fn in sorted(os.listdir(src_asset_dir)):
        src = os.path.join(src_asset_dir, fn)
        dst = os.path.join(dst_ref_dir, fn)
        if not os.path.isfile(src):
            continue
        if not os.path.exists(dst) or (force and os.path.getsize(dst) != os.path.getsize(src)):
            shutil.copy2(src, dst)
        n += 1
        total += os.path.getsize(src)
    return n, total


def mirror_site_crawl(ref_dir: str, site_dir: str, force: bool = False) -> tuple:
    """site-crawl 的源文件名是长名、资产文件名是短名，需要按产品逐张映射。

    依赖 product_stock 的解析结果（它只读 JSON，不碰图片目录，可安全导入）。
    """
    sys.path.insert(0, TOOLS)
    import product_stock as PS

    src_dir = os.path.join(ref_dir, "site-crawl", "images")
    os.makedirs(src_dir, exist_ok=True)
    n = 0
    total = 0
    for p in PS.STOCK:
        asset_dir = os.path.join(site_dir, "assets", "products", p["slug"])
        srcs = list(p.get("images") or [])
        dsts = list(p.get("local_images") or [])
        for s, d in zip(srcs, dsts):
            donor = os.path.join(asset_dir, d)
            if not os.path.isfile(donor):
                continue
            target = os.path.join(src_dir, basename_of(s))
            if not os.path.exists(target) or (
                    force and os.path.getsize(target) != os.path.getsize(donor)):
                shutil.copy2(donor, target)
            n += 1
            total += os.path.getsize(donor)
    return n, total


def mirror_extra2(ref_dir: str, site_dir: str) -> int:
    """extra2_stock 直接引用两个源文件；目标资产已存在时不会被复制，但补齐更保险。"""
    sys.path.insert(0, TOOLS)
    try:
        import extra2_stock as EX
    except Exception:  # noqa: BLE001
        return 0
    pairs = []
    for attr in ("R6515_IMG_SRC", "DL380_IMG_SRC"):
        p = getattr(EX, attr, None)
        if p:
            pairs.append(p)
    n = 0
    for src in pairs:
        if not os.path.isfile(src):
            continue
        dst_dir = os.path.dirname(src)
        os.makedirs(dst_dir, exist_ok=True)
        target = os.path.join(dst_dir, os.path.basename(src))
        if not os.path.exists(target):
            shutil.copy2(src, target)
        n += 1
    return n


def prepare_mirror(ref_dir: str, site_dir: str, force: bool = False):
    """建立 ref 图片镜像。返回统计字典。"""
    stats = {}
    stats["site-crawl"] = mirror_site_crawl(ref_dir, site_dir, force)
    stats["jmsd"] = mirror_dir(
        os.path.join(site_dir, "assets", "products_jmsd"),
        os.path.join(ref_dir, "competitor-crawl", "jmsd_images"), force)
    stats["ntx"] = mirror_dir(
        os.path.join(site_dir, "assets", "products_ntx"),
        os.path.join(ref_dir, "nettrix-crawl", "images"), force)
    stats["cat8"] = mirror_dir(
        os.path.join(site_dir, "assets", "products_cat8"),
        os.path.join(ref_dir, "fs-crawl", "cat8_images"), force)
    stats["extra2"] = (mirror_extra2(ref_dir, site_dir), 0)
    return stats


# ---------------------------------------------------------------- 校验
def verify_ntx_resolution(site_dir: str) -> list:
    """子进程里导入 ntx_stock，核对解析出的图片名与已提交资产是否完全一致。

    ntx_stock 在 import 时就会按 os.listdir() 反查图片名，如果镜像不完整，
    解析结果会与已提交产物不一致 → CI 必须在这里就炸掉，而不是产出错图页面。
    """
    code = (
        "import json,sys;sys.path.insert(0,%r);"
        "import ntx_stock as N;"
        "print(json.dumps(sorted({f for p in N.STOCK for f in p['local_images']})))"
        % TOOLS
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return ["ntx_stock 导入失败：%s" % (proc.stderr or "").strip()[-300:]]
    try:
        resolved = set(json.loads((proc.stdout or "").strip().splitlines()[-1]))
    except Exception as exc:  # noqa: BLE001
        return ["ntx_stock 解析结果无法解析：%s" % exc]
    asset_dir = os.path.join(site_dir, "assets", "products_ntx")
    committed = set(os.listdir(asset_dir)) if os.path.isdir(asset_dir) else set()
    problems = []
    if resolved - committed:
        problems.append("ntx 解析出 %d 个资产里没有的图片：%s"
                        % (len(resolved - committed), sorted(resolved - committed)[:3]))
    if committed - resolved:
        problems.append("ntx 资产里有 %d 个没被解析的图片：%s"
                        % (len(committed - resolved), sorted(committed - resolved)[:3]))
    return problems


def verify_assets_untouched(before: dict, site_dir: str) -> list:
    """核对构建前后 site/assets 的文件清单与大小没变（防占位/原始图覆盖资产）。"""
    problems = []
    after = {}
    for dp, _dn, fns in os.walk(os.path.join(site_dir, "assets")):
        for fn in fns:
            fp = os.path.join(dp, fn)
            try:
                after[os.path.relpath(fp, site_dir)] = os.path.getsize(fp)
            except OSError:
                pass
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(k for k in set(before) & set(after) if before[k] != after[k])
    if added:
        problems.append("构建后新增了 %d 个资产文件：%s" % (len(added), added[:3]))
    if removed:
        problems.append("构建后少了 %d 个资产文件：%s" % (len(removed), removed[:3]))
    if changed:
        problems.append("构建后 %d 个资产文件大小变了：%s" % (len(changed), changed[:3]))
    return problems


def snapshot_assets(site_dir: str) -> dict:
    snap = {}
    root = os.path.join(site_dir, "assets")
    for dp, _dn, fns in os.walk(root):
        for fn in fns:
            fp = os.path.join(dp, fn)
            try:
                snap[os.path.relpath(fp, site_dir)] = os.path.getsize(fp)
            except OSError:
                pass
    return snap


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="CI 构建适配器（镜像 ref 图片 + 调 rebuild.py）")
    ap.add_argument("--ref-dir", default=REF)
    ap.add_argument("--site-dir", default=SITE)
    ap.add_argument("--prepare-only", action="store_true", help="只做镜像 + 校验")
    ap.add_argument("--no-rebuild", action="store_true", help="只做镜像 + 校验，不跑构建")
    ap.add_argument("--skip-verify", action="store_true")
    ap.add_argument("--force-mirror", action="store_true",
                    help="覆盖 ref/ 里已存在的图片（默认不覆盖，保护本地原始大图）")
    ap.add_argument("--rebuild-arg", default="", help="透传给 rebuild.py 的参数")
    args = ap.parse_args()

    ref_dir = args.ref_dir
    site_dir = args.site_dir
    if not os.path.isdir(ref_dir):
        log("ref 目录不存在：%s" % ref_dir)
        return 2
    if not os.path.isdir(site_dir):
        log("site 目录不存在：%s" % site_dir)
        return 2

    log("[1/3] 建立 ref 图片镜像（字节级拷贝已提交的压缩资产）...")
    stats = prepare_mirror(ref_dir, site_dir, args.force_mirror)
    for k, (n, b) in stats.items():
        log("      %-12s %6d 个文件  %8.2f MB" % (k, n, b / 1048576))

    if not args.skip_verify:
        log("[2/3] 校验 ntx 图片解析结果与已提交资产一致 ...")
        problems = verify_ntx_resolution(site_dir)
        if problems:
            for p in problems:
                log("  [FAIL] %s" % p)
            log("镜像方案与已提交产物不一致，终止。")
            return 1
        log("      [OK] ntx 解析结果与已提交资产完全一致。")

    if args.prepare_only or args.no_rebuild:
        log("      [SKIP] 未执行构建（--prepare-only / --no-rebuild）。")
        return 0

    log("[3/3] 调用唯一构建入口 tools/rebuild.py ...")
    before = snapshot_assets(site_dir)
    cmd = [sys.executable, os.path.join(TOOLS, "rebuild.py")]
    if args.rebuild_arg:
        cmd += args.rebuild_arg.split()
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode != 0:
        log("rebuild.py 返回 %d" % proc.returncode)
        return proc.returncode

    log("核对构建前后 site/assets 是否被改动 ...")
    problems = verify_assets_untouched(before, site_dir)
    if problems:
        for p in problems:
            log("  [WARN] %s" % p)
    else:
        log("      [OK] site/assets 未被改写（镜像映射生效）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
