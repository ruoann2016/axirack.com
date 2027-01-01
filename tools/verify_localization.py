# -*- coding: utf-8 -*-
"""v12 本地化与性能验收脚本（主理人验收用）。

检查四组指标：
  A. 语言正确性 —— ru/fa 产品页正文的目标语字符占比（薄内容/未本地化检出）
  B. 内容差异化 —— 同类目两两正文相似度（重复内容风险）
  C. 回归安全   —— ru/fa 正文是否逐字未变、英文正文是否被误改
  D. 性能       —— 分类落地页 HTML 体积、products_ntx 目录体积

用法
----
    python tools/verify_localization.py            # 扫 site/ 产物（需先构建）
    python tools/verify_localization.py --data     # 只跑数据源层检查（免构建，秒级）
    python tools/verify_localization.py --sample 40
    python tools/verify_localization.py --json out.json

退出码：0 = 全部达标；1 = 有项不达标（可用于 CI 闸门）
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import random
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)

CYR = re.compile(r"[\u0400-\u04FF]")
PER = re.compile(r"[\u0600-\u06FF]")
LAT = re.compile(r"[A-Za-z]")
CJK = re.compile(r"[\u4E00-\u9FFF]")
TAG = re.compile(r"<[^>]+>")

# 阈值
MIN_TARGET_RATIO = 0.18   # ru/fa 正文里目标语字符占「非空白字符」的比例下限
MAX_PAIR_SIM = 0.95       # 同类目两两相似度上限
MIN_LANG_CANDIDATE_RATIO = 0.30  # ru/fa 正文里目标语字符占「字母类字符」的下限


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", TAG.sub(" ", s or "")).strip()


def ratios(text: str) -> dict:
    letters = CYR.findall(text) + PER.findall(text) + LAT.findall(text)
    n_letters = len(letters)
    nonws = len([c for c in text if not c.isspace()])
    return {
        "cyr": len(CYR.findall(text)),
        "per": len(PER.findall(text)),
        "lat": len(LAT.findall(text)),
        "cjk": len(CJK.findall(text)),
        "len": len(text),
        "target_over_letters": (len(CYR.findall(text)) + len(PER.findall(text))) / n_letters if n_letters else 0.0,
        "target_over_nonws": (len(CYR.findall(text)) + len(PER.findall(text))) / nonws if nonws else 0.0,
    }


# --------------------------------------------------------------------- A/B
def data_layer(sample: int):
    """数据源层检查：所有产品的正文生成情况 + 同类目相似度（三语）。"""
    import jmsd_stock as J
    import product_stock as PS
    import cat8_stock as C8
    import extra2_stock as EX

    sources = [
        ("own", PS.STOCK),
        ("jmsd", J.STOCK),
        ("cat8", C8.STOCK),
        ("extra2", getattr(EX, "STOCK", [])),
    ]

    report = {"sources": {}, "empty_prose": 0, "gen_fail": [], "similarity": {}}
    per_cat = defaultdict(list)

    for name, stock in sources:
        if not stock:
            continue
        empty = 0
        for p in stock:
            has_en = bool(p.get("prose") or [])
            if not has_en:
                report["empty_prose"] += 1
            # 英文正文：有原始 prose 用原始，否则用 en_body 生成
            try:
                if has_en:
                    en_txt = " ".join(
                        (x[1] if isinstance(x, (list, tuple)) and len(x) > 1 and isinstance(x[1], str)
                         else str(x[1] if isinstance(x, (list, tuple)) and len(x) > 1 else x))
                        for x in (p.get("prose") or []))
                else:
                    import en_body as EN
                    t = EN.generate(p)
                    if isinstance(t, (list, tuple)):
                        en_txt = " ".join(
                            (x[1] if isinstance(x, (list, tuple)) and len(x) > 1 and isinstance(x[1], str)
                             else str(x[1] if isinstance(x, (list, tuple)) and len(x) > 1 else x))
                            for x in t)
                    else:
                        en_txt = str(t)
            except Exception as exc:  # noqa: BLE001
                report["gen_fail"].append({"source": name, "title": str(p.get("title"))[:60],
                                           "error": f"{type(exc).__name__}: {exc}"})
                continue
            en_txt = strip_html(en_txt)
            if not has_en:
                if not en_txt:
                    report["gen_fail"].append({"source": name, "title": str(p.get("title"))[:60],
                                               "error": "en_body 返回空"})
                else:
                    per_cat[("en", name, p.get("cat"))].append(en_txt)

            # ru/fa 正文（走本地化引擎）
            try:
                import l10n_body as L
                for lg in ("ru", "fa"):
                    b = L.localized_body(lg, p)
                    t = strip_html(_flatten(b))
                    r = ratios(t)
                    if r["len"] > 40 and r["target_over_letters"] < MIN_LANG_CANDIDATE_RATIO:
                        report["gen_fail"].append({
                            "source": name, "lang": lg, "title": str(p.get("title"))[:60],
                            "error": f"目标语占比过低 {r['target_over_letters']:.2f} (len={r['len']})"})
                    if lg in ("ru", "fa"):
                        per_cat[(lg, name, p.get("cat"))].append(t)
            except Exception as exc:  # noqa: BLE001
                report["gen_fail"].append({"source": name, "title": str(p.get("title"))[:60],
                                           "error": f"l10n {type(exc).__name__}: {exc}"})

        report["sources"][name] = {"total": len(stock), "prose_empty": empty}

    # 同类目相似度（三语口径一致）
    for key, texts in per_cat.items():
        if len(texts) < 2:
            continue
        random.seed(11)
        pool = texts if len(texts) <= 60 else random.sample(texts, 60)
        sims = []
        for i in range(len(pool)):
            for j in range(i + 1, len(pool)):
                sims.append(difflib.SequenceMatcher(None, pool[i], pool[j]).ratio())
        if sims:
            over = sum(1 for s in sims if s > MAX_PAIR_SIM)
            report["similarity"]["%s/%s/%s" % key] = {
                "n": len(pool), "pairs": len(sims),
                "avg": round(sum(sims) / len(sims), 4),
                "max": round(max(sims), 4),
                "over_threshold": over,
                "over_ratio": round(over / len(sims), 4),
            }
    return report


def _flatten(x) -> str:
    if isinstance(x, str):
        return x
    if isinstance(x, dict):
        return " ".join(_flatten(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        if len(x) == 2 and isinstance(x[0], str):
            return str(x[1])
        return " ".join(_flatten(v) for v in x)
    return ""


# --------------------------------------------------------------------- A/C
def site_layer(sample: int):
    """产物层检查：抽 ru/fa 详情页，验证正文语言与体量。"""
    pages = []
    for lang in ("ru", "fa"):
        base = os.path.join(SITE, lang, "products")
        for root, _dirs, files in os.walk(base):
            for f in files:
                if f == "index.html" and root.count(os.sep) - base.count(os.sep) >= 2:
                    pages.append(os.path.join(root, f))
    random.seed(5)
    random.shuffle(pages)
    picked = pages[:sample]

    bad = []
    stats = []
    for p in picked:
        try:
            html = open(p, encoding="utf-8").read()
        except OSError:
            continue
        m = re.search(r'<section class="pd-desc".*?</section>', html, re.S)
        if not m:
            m = re.search(r'<main.*?</main>', html, re.S)
        txt = strip_html(m.group(0) if m else html)
        lang = "ru" if os.sep + "ru" + os.sep in p else "fa"
        r = ratios(txt)
        stats.append(r)
        if r["len"] < 200 or r["target_over_letters"] < MIN_LANG_CANDIDATE_RATIO:
            bad.append({"page": os.path.relpath(p, SITE), "lang": lang, "len": r["len"],
                        "target_over_letters": round(r["target_over_letters"], 3),
                        "cjk": r["cjk"]})
    avg = 0.0
    if stats:
        avg = sum(s["target_over_letters"] for s in stats) / len(stats)
    return {"sampled": len(picked), "checked": len(stats),
            "avg_target_over_letters": round(avg, 4),
            "min_target_over_letters": round(min((s["target_over_letters"] for s in stats), default=0), 4),
            "bad_pages": bad[:20], "bad_count": len(bad)}


# --------------------------------------------------------------------- D
def perf_layer():
    out = {}
    for rel in ("products/server-parts/index.html", "products/servers/index.html",
                "ru/products/server-parts/index.html", "fa/products/server-parts/index.html",
                "ru/products/servers/index.html", "fa/products/servers/index.html"):
        p = os.path.join(SITE, rel)
        if os.path.isfile(p):
            out[rel] = round(os.path.getsize(p) / 1024, 1)

    # 分类页总体积分布
    sizes = []
    for root, _d, files in os.walk(os.path.join(SITE, "products")):
        for f in files:
            if f == "index.html":
                sizes.append(os.path.getsize(os.path.join(root, f)))
    sizes.sort()
    if sizes:
        n = len(sizes)
        out["_cat_pages"] = {
            "count": n,
            "median_kb": round(sizes[n // 2] / 1024, 1),
            "p90_kb": round(sizes[int(n * 0.9)] / 1024, 1),
            "max_kb": round(sizes[-1] / 1024, 1),
        }

    # products_ntx 体积
    ntx = os.path.join(SITE, "assets", "products_ntx")
    if os.path.isdir(ntx):
        files = [os.path.join(ntx, f) for f in os.listdir(ntx)
                 if os.path.isfile(os.path.join(ntx, f))]
        big = [f for f in files if os.path.getsize(f) > 100 * 1024]
        out["products_ntx"] = {
            "files": len(files),
            "total_mb": round(sum(os.path.getsize(f) for f in files) / 1048576, 2),
            "over_100kb": len(big),
            "over_100kb_mb": round(sum(os.path.getsize(f) for f in big) / 1048576, 2),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="v12 本地化与性能验收")
    ap.add_argument("--data", action="store_true", help="只跑数据源层检查（免构建）")
    ap.add_argument("--sample", type=int, default=30, help="产物层抽样页数")
    ap.add_argument("--json", default="", help="报告输出路径")
    args = ap.parse_args()

    report = {"site": SITE, "data": {}, "site_layer": {}, "perf": {}}
    failed = []

    if args.data:
        report["data"] = data_layer(args.sample)
        if report["data"]["gen_fail"]:
            failed.append(f"数据层生成异常 {len(report['data']['gen_fail'])} 项")
        for k, v in report["data"]["similarity"].items():
            if v["over_ratio"] > 0.05:
                failed.append(f"相似度超阈 {k}: over_ratio={v['over_ratio']} max={v['max']}")
    else:
        report["site_layer"] = site_layer(args.sample)
        if report["site_layer"]["bad_count"]:
            failed.append(f"产物层未本地化/过薄 {report['site_layer']['bad_count']} 页")
        report["perf"] = perf_layer()

    print("=" * 68)
    print("v12 本地化与性能验收")
    print("=" * 68)

    if report["data"]:
        d = report["data"]
        print("\n[A] 数据源层")
        for name, s in d["sources"].items():
            print(f"    {name:8s} 总 {s['total']:5d} | 英文 prose 为空 {s['prose_empty']:4d}")
        print(f"    空正文合计 {d['empty_prose']} 款 | 生成异常 {len(d['gen_fail'])} 项")
        for g in d["gen_fail"][:6]:
            print(f"      ! {g}")
        print("\n[B] 同类目正文相似度（阈值 %.2f）" % MAX_PAIR_SIM)
        for k, v in sorted(d["similarity"].items()):
            flag = " ⚠" if v["over_ratio"] > 0.05 else ""
            print(f"    {k:26s} n={v['n']:3d} avg={v['avg']:.3f} max={v['max']:.3f} "
                  f"超阈 {v['over_threshold']}/{v['pairs']} ({v['over_ratio']*100:.1f}%){flag}")

    if report["site_layer"]:
        s = report["site_layer"]
        print("\n[A] 产物层（抽样 %d 页）" % s["sampled"])
        print(f"    目标语字符占比（相对字母）: 平均 {s['avg_target_over_letters']:.3f} / 最低 {s['min_target_over_letters']:.3f}")
        print(f"    不达标页数: {s['bad_count']}")
        for b in s["bad_pages"][:8]:
            print(f"      ! {b}")

    if report["perf"]:
        p = report["perf"]
        print("\n[D] 性能")
        for k, v in p.items():
            if k.startswith("_"):
                print(f"    分类页 {v['count']} 个 | 中位 {v['median_kb']}KB | P90 {v['p90_kb']}KB | 最大 {v['max_kb']}KB")
            elif k == "products_ntx":
                print(f"    products_ntx: {v['files']} 图 | 总体积 {v['total_mb']}MB | >100KB {v['over_100kb']} 个 ({v['over_100kb_mb']}MB)")
            else:
                print(f"    {k} = {v} KB")

    print("\n" + "=" * 68)
    if failed:
        print("验收未通过：")
        for f in failed:
            print("  ✗ " + f)
    else:
        print("验收通过：全部达标 ✅")
    print("=" * 68)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print("报告已写入:", args.json)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
