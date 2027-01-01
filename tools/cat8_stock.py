# -*- coding: utf-8 -*-
"""
Cat8 stock catalog — real products filling the 8 previously-empty categories:
optical-transceivers, dac-aoc-cables, fiber-switches, enterprise-switches,
network-security, tape-library, surveillance, cabling.

Sources (all official product documentation, crawled & parsed into
ref/fs-crawl/cat8_parsed.json):
  - FiberMall      (fibermall.com product pages; specs + 640x640 photos)
  - Dahua          (dahuasecurity.com product pages; specs + product photos)
  - Huawei         (support.huawei.cn family pages + ekit.huawei.com product
                    pages; specs + official product PNGs)
  - Quantum        (quantum.com comparison table + product pages; overview photos)

Exports the same interface as jmsd_stock.py:
  STOCK / BY_CAT / CAT_COUNTS / UI (per category) / ASSET_BASE / IMG_DIR
"""
import json
import os
import re

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
CRAWL_DIR = os.path.join(ROOT, "ref", "fs-crawl")
IMG_DIR = os.path.join(CRAWL_DIR, "cat8_images")
ASSET_BASE = "assets/products_cat8"

with open(os.path.join(CRAWL_DIR, "cat8_parsed.json"), encoding="utf-8") as _f:
    _PARSED = json.load(_f)

V8_CATS = ("optical-transceivers", "dac-aoc-cables", "fiber-switches",
           "enterprise-switches", "network-security", "tape-library",
           "surveillance", "cabling")


def _model_from_title(title):
    """First token that looks like a part number (has digits + dash/digits)."""
    tok = title.split(" ")[0].strip(",()")
    if re.match(r"^[A-Za-z0-9][A-Za-z0-9\-\.]{2,}$", tok) and re.search(r"\d", tok) \
            and not re.match(r"^\d+(m|ft)\b", tok, re.I):
        return tok
    return ""


def _stock_from_fm():
    out = []
    for r in _PARSED.get("fm", []):
        if not r.get("img"):
            continue
        slug = r["href"].strip("/").split("/")[-1].replace(".htm", "")
        title = r["title"]
        model = _model_from_title(title)
        tables = [r["specs"]] if r.get("specs") else []
        prose = [("p", r["intro"])] if r.get("intro") else []
        out.append({
            "slug": slug,
            "title": title,
            "model": model,
            "brand": "FiberMall",
            "cat": r["cat"],
            "attrs": {"Brand Name": "FiberMall", "Model Number": model},
            "sku_label": model or title[:70],
            "images": [r["img"]],
            "local_images": [r["img"]],
            "tables": tables,
            "prose": prose,
        })
    return out


def _stock_from_dahua():
    out = []
    for r in _PARSED.get("dahua", []):
        if not r.get("img"):
            continue
        title = r["title"]
        model = _model_from_title(title) or r["slug"].upper()
        out.append({
            "slug": r["slug"],
            "title": title,
            "model": model,
            "brand": "Dahua",
            "cat": "surveillance",
            "attrs": {"Brand Name": "Dahua", "Model Number": model},
            "sku_label": model,
            "images": [r["img"]],
            "local_images": [r["img"]],
            "tables": [r["specs"]] if r.get("specs") else [],
            "prose": [],
        })
    return out


def _stock_from_huawei():
    out = []
    for r in _PARSED.get("huawei", []):
        if not r.get("img"):
            continue
        title = r["title"]
        fam = r["fam"]
        model = {"usg6500e": "USG6500E", "usg6500f": "USG6500F", "usg6600f": "USG6600F",
                 "usg6700e": "USG6700E", "ekit-usg6000e-s03": "USG6000E-S03",
                 "ekit-usg6000e-s13": "USG6000E-S13"}.get(fam, fam.upper())
        out.append({
            "slug": fam,
            "title": title,
            "model": model,
            "brand": "Huawei",
            "cat": "network-security",
            "attrs": {"Brand Name": "Huawei", "Model Number": model},
            "sku_label": model,
            "images": [r["img"]],
            "local_images": [r["img"]],
            "tables": [r["specs"]] if r.get("specs") else [],
            "prose": [],
        })
    return out


def _stock_from_quantum():
    out = []
    for r in _PARSED.get("quantum", []):
        if not r.get("img"):
            continue
        title = r["title"]
        model = title.replace("Quantum ", "")
        out.append({
            "slug": r["slug"],
            "title": title,
            "model": model,
            "brand": "Quantum",
            "cat": "tape-library",
            "attrs": {"Brand Name": "Quantum", "Model Number": model},
            "sku_label": model,
            "images": [r["img"]],
            "local_images": [r["img"]],
            "tables": [r["specs"]] if r.get("specs") else [],
            "prose": [("p", r["intro"])] if r.get("intro") else [],
        })
    return out


STOCK = _stock_from_fm() + _stock_from_dahua() + _stock_from_huawei() + _stock_from_quantum()

BY_CAT = {}
for _p in STOCK:
    BY_CAT.setdefault(_p["cat"], []).append(_p)
CAT_COUNTS = {k: len(v) for k, v in BY_CAT.items()}

# ---------------------------------------------------------------- UI strings (per category, 3 langs)
_SUB = {
    "en": "Real product lines from official vendor documentation — specifications "
          "as published by the manufacturer. Contact us for availability and a quote.",
    "ru": "Реальные продуктовые линейки по официальной документации вендоров — "
          "характеристики приведены по данным производителя. Наличие и цену уточняйте у нас.",
    "fa": "خطوط محصول واقعی بر پایه مستندات رسمی سازنده — مشخصات مطابق اعلام رسمی شرکت. برای بررسی موجودی و دریافت قیمت با ما تماس بگیرید.",
}

_UI = {
    "optical-transceivers": {
        "en": "Optical Transceiver Lines", "ru": "Линейки оптических трансиверов",
        "fa": "خط ماژول‌های نوری"},
    "dac-aoc-cables": {
        "en": "DAC & AOC Cable Lines", "ru": "Линейки кабелей DAC и AOC",
        "fa": "خط کابل DAC و AOC"},
    "fiber-switches": {
        "en": "Fiber & Data Center Switches", "ru": "Оптические и ЦОД-коммутаторы",
        "fa": "سوییچ نوری و مرکز داده"},
    "enterprise-switches": {
        "en": "Enterprise & Campus Switches", "ru": "Корпоративные коммутаторы",
        "fa": "سوییچ سازمانی و campus"},
    "network-security": {
        "en": "Firewalls & Network Security", "ru": "Межсетевые экраны и сетевая безопасность",
        "fa": "فایروال و امنیت شبکه"},
    "tape-library": {
        "en": "Tape Libraries & Autoloaders", "ru": "Ленточные библиотеки и автозагрузчики",
        "fa": "کتابخانه نوار و بارگذار خودکار"},
    "surveillance": {
        "en": "Surveillance Cameras & NVRs", "ru": "Камеры видеонаблюдения и NVR",
        "fa": "دوربین نظارتی و NVR"},
    "cabling": {
        "en": "Fiber Cabling & Patch Cords", "ru": "Оптический кабель и патч-корды",
        "fa": "کابل نوری و کابل رابط"},
}

UI = {}
for _cat, _h in _UI.items():
    UI[_cat] = {}
    for _lang, _title in _h.items():
        UI[_cat][_lang] = {
            "ext_h": _title,
            "ext_sub": _SUB[_lang],
            "ext_count": "SKUs listed: {n}",
        }

if __name__ == "__main__":
    from collections import Counter
    print("products:", len(STOCK))
    print("by cat:", dict(CAT_COUNTS))
    no_img = [p["slug"] for p in STOCK if not os.path.exists(os.path.join(IMG_DIR, p["local_images"][0]))]
    print("missing image files:", len(no_img), no_img[:5])
    no_tbl = [p["slug"] for p in STOCK if not p["tables"]]
    print("no specs:", len(no_tbl), no_tbl[:10])
    dupes = [s for s, c in Counter(p["slug"] for p in STOCK).items() if c > 1]
    print("dupes:", dupes)
