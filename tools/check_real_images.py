# -*- coding: utf-8 -*-
"""
Self-check for real product photo coverage (run after build_site + build_products):
  1. every /assets/products/ image referenced by any HTML page exists on disk
  2. homepage (en/ru/vi): Hot Products section has >= 8 real-photo cards
  3. products hub (en/ru/vi): exactly the 3 photo-backed categories carry photos
  4. servers/storage category pages: brand cards carry real photos
  5. BRAND_CARD_IMG keys all match actual card model names (typo guard)
  6. no 24h-promise residue; JSON-LD parses everywhere
Run:  python tools/check_real_images.py
"""
import json
import os
import posixpath
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SITE = os.path.join(ROOT, "site")
sys.path.insert(0, TOOLS)
import site_content as C
import product_stock as PS

errors, warnings = [], []


def read(rel):
    with open(os.path.join(SITE, rel.replace("/", os.sep)), encoding="utf-8") as f:
        return f.read()


# ---- 1. all product image references resolve -------------------------------
missing_refs = []
for dirpath, _dirs, files in os.walk(SITE):
    for fn in files:
        if not fn.endswith(".html"):
            continue
        rel_file = os.path.relpath(os.path.join(dirpath, fn), SITE).replace(os.sep, "/")
        html = read(rel_file)
        for m in re.finditer(r'(?:src|href)="([^"]*assets/products/[^"]+)"', html):
            target = m.group(1).split("#")[0].split("?")[0]
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(rel_file), target))
            if not os.path.exists(os.path.join(SITE, resolved.replace("/", os.sep))):
                missing_refs.append("%s -> %s" % (rel_file, target))
print("product-image refs missing on disk: %d %s" % (len(missing_refs), missing_refs[:5]))
if missing_refs:
    errors.append("missing product image files")

# ---- 2. homepage Hot Products ----------------------------------------------
for lang, rel in (("en", "index.html"), ("ru", "ru/index.html"), ("fa", "fa/index.html")):
    html = read(rel)
    n_hot = html.count('class="hot-card card"')
    n_imgs = len(re.findall(r'src="[^"]*assets/products/[^"]+\.jpg"', html))
    h = C.UI[lang]["popular_h"]
    ok_section = ("<h2>%s</h2>" % h) in html and 'class="grid g-hot"' in html
    print("home %-3s hot-cards=%d real-img-refs=%d section(%s)=%s" % (lang, n_hot, n_imgs, h, ok_section))
    if n_hot < 8 or n_imgs < 8 or not ok_section:
        errors.append("homepage %s hot products incomplete" % lang)

# ---- 3. products hub category photos ----------------------------------------
expected_cats = sorted(C.CAT_SHOWCASE_IMG.keys())
for lang, rel in (("en", "products/index.html"), ("ru", "ru/products/index.html"), ("fa", "fa/products/index.html")):
    html = read(rel)
    n_imgs = len(re.findall(r'class="cat-img"', html))
    borrowed = []
    for cat in C.CATS:
        block_m = re.search(r'<a class="cat-card card" href="[^"]*products/%s/".*?</a>' % cat["slug"], html, re.S)
        if not block_m:
            continue
        block = block_m.group(0)
        has_img = 'class="cat-img"' in block
        if has_img != (cat["slug"] in expected_cats):
            borrowed.append(cat["slug"])
    print("hub  %-3s cat-photo cards=%d expected=%d mismatch=%s" % (lang, n_imgs, len(expected_cats), borrowed))
    if n_imgs != len(expected_cats) or borrowed:
        errors.append("hub %s category photo coverage wrong" % lang)

# ---- 4. category page brand cards -------------------------------------------
for cat_slug in ("servers", "storage", "server-parts"):
    for lang in C.LANGS:
        rel = ("ru/" if lang == "ru" else "fa/" if lang == "fa" else "") + "products/%s/index.html" % cat_slug
        html = read(rel)
        n_brand_img = html.count('class="ph has-img"')
        print("cat  %-3s %-13s brand-card photos=%d" % (lang, cat_slug, n_brand_img))
        if cat_slug in ("servers", "storage") and n_brand_img == 0:
            errors.append("no brand-card photos on %s/%s" % (cat_slug, lang))

# ---- 5. mapping key typo guard ----------------------------------------------
models = {prod["model"] for cat in C.CATS for prod in cat.get("products") or []}
unmatched = [k for k in C.BRAND_CARD_IMG if k not in models]
unrenderable = [k for k in C.BRAND_CARD_IMG if PS.PRODUCT_BY_SLUG.get(k if False else C.BRAND_CARD_IMG[k]) is None]
missing_imgs = [k for k, v in C.BRAND_CARD_IMG.items()
                if PS.PRODUCT_BY_SLUG.get(v) and not PS.PRODUCT_BY_SLUG[v]["local_images"]]
hot_bad = [s for s in C.HOT_PRODUCTS
           if not (PS.PRODUCT_BY_SLUG.get(s) and PS.PRODUCT_BY_SLUG[s]["local_images"])]
showcase_bad = [s for s in C.CAT_SHOWCASE_IMG.values()
                if not (PS.PRODUCT_BY_SLUG.get(s) and PS.PRODUCT_BY_SLUG[s]["local_images"])]
print("BRAND_CARD_IMG keys not matching any card model: %d %s" % (len(unmatched), unmatched))
print("BRAND_CARD_IMG values without product:", unrenderable)
print("BRAND_CARD_IMG products without images:", missing_imgs)
print("HOT_PRODUCTS broken slugs:", hot_bad)
print("CAT_SHOWCASE_IMG broken slugs:", showcase_bad)
if unmatched or unrenderable or missing_imgs or hot_bad or showcase_bad:
    errors.append("image mapping inconsistencies")

# ---- 6. 24h residue + JSON-LD ------------------------------------------------
pat = re.compile(r"(?<![A-Za-z0-9\-])(?:24|۲۴)\s*(?:h\b|hours?|час[аоы]?|часов|giờ|ساعت)", re.I)
tag_re = re.compile(r"<[^>]+>")
res24 = []
ld_bad = []
for dirpath, _dirs, files in os.walk(SITE):
    for fn in files:
        if not fn.endswith(".html"):
            continue
        full = os.path.join(dirpath, fn)
        html = read(os.path.relpath(full, SITE).replace(os.sep, "/"))
        if pat.search(tag_re.sub(" ", html)):
            res24.append(fn)
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
            try:
                json.loads(m.group(1))
            except Exception as e:
                ld_bad.append("%s: %s" % (fn, e))
print("24h residue pages: %d %s" % (len(res24), res24[:5]))
print("bad JSON-LD blocks: %d %s" % (len(ld_bad), ld_bad[:3]))
if res24 or ld_bad:
    errors.append("24h residue / JSON-LD failure")

print()
if warnings:
    print("WARNINGS:", warnings)
if errors:
    print("SELF-CHECK FAILED:", errors)
    sys.exit(1)
print("SELF-CHECK OK — real photo coverage verified")
