# -*- coding: utf-8 -*-
"""
Extended catalog builder — integrates the crawled extended stock catalog
(1346 products, 5 categories) into the static site.

Run AFTER tools/build_site.py && tools/build_products.py:
    python tools/build_site.py && python tools/build_products.py && python tools/build_jmsd.py

Idempotent: safe to re-run (images copied once, pages regenerated in place).

Generates:
  1. site/assets/products_jmsd/*.jpg          — crawled catalog images (flat dir)
  2. site/products/<cat>/<slug>/index.html    — 1346 detail pages x 3 langs (en/ru/fa)
  3. 5 category pages re-generated with an "Extended Stock List" card section
     (after the existing Official Stock List section, before the FAQ)
  4. products hub SKU badges updated to own + extended totals
  5. 5 category TDK adjusted (catalog size mention, neutral wording)
  6. site/sitemap.xml regenerated: base pages + own + extended details (hreflang)
  7. self-checks: coverage, links, sitemap<->files, JSON-LD, hreflang, residue

GALLERY switch (explicit argparse, safe default):
    python tools/build_jmsd.py                 # gallery OFF  (default, narrow)
    python tools/build_jmsd.py --gallery       # gallery ON   (wide, dangerous)
  OFF (default): copy only the ps*.jpg main images; the detail pages show the
         main image only.  This is the size-safe mode and the one the deploy
         chain uses.
  ON  (--gallery): copy every crawled image and show a photo gallery on the
         detail pages.  This adds ~6800 gallery images and grows the site from
         ~234 MB to ~670 MB, which triggers HTTP 413 (payload too large) on
         the CDN and GitHub Pages upload.  Never enable it for a deploy.

Safety: an explicit argparse means a missing or misspelled flag can no longer
silently switch the wide mode on.  "--help" / "-h" only print this docstring.
Use tools/rebuild.py for the full, ordered build chain.
"""
import argparse
import html as html_mod
import json
import os
import posixpath
import re
import shutil
import sys
from datetime import date
from urllib.parse import quote

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SITE = os.path.join(ROOT, "site")

sys.path.insert(0, TOOLS)
import site_content as C
import product_stock as PS
import build_site as B
import build_products as BP
import jmsd_stock as J

LANGS = C.LANGS
BASE = C.BASE_URL
TODAY = date.today().isoformat()

INCLUDE_GALLERY = False   # safe default; only --gallery turns it on

# residue patterns that must never appear on generated pages
RESIDUE_PAT = re.compile(
    r"(?<![A-Za-z0-9\-])(?:24|۲۴)\s*(?:h\b|hours?|час[аоы]?|часов|giờ|ساعت)"
    r"|get best price"
    r"|rackgpuserver|jmsd|jinma|金马"
    r"|price\s*:",
    re.I)


def esc(text):
    return html_mod.escape(str(text), quote=True)


# ---------------------------------------------------------------- 1. images
def copy_images():
    """Flat copy of the crawled images into site/assets/products_jmsd/."""
    dst_dir = os.path.join(SITE, J.ASSET_BASE)
    os.makedirs(dst_dir, exist_ok=True)
    n, missing = 0, []
    wanted = None
    if not INCLUDE_GALLERY:
        wanted = {f for p in J.STOCK for f in J.gallery_images(p, False)}
    for fn in os.listdir(J.IMG_DIR):
        if wanted is not None and fn not in wanted:
            continue
        src = os.path.join(J.IMG_DIR, fn)
        dst = os.path.join(dst_dir, fn)
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
            shutil.copy2(src, dst)
        n += 1
    return n, missing


# ---------------------------------------------------------------- 2. cards & sections
def ext_card(lang, path, prod):
    """Card for an extended-catalog SKU (mirrors build_site.stock_card, flat assets)."""
    t = C.UI[lang]
    ui = PS.UI[lang]
    detail = B.href(lang, path, BP.detail_path(prod))
    img_src = B.asset(lang, path, J.ASSET_BASE + "/" + prod["local_images"][0])
    rows = []
    if prod["brand"]:
        rows.append('<li>%s: <b>%s</b></li>' % (ui["lbl_brand"], esc(prod["brand"])))
    if prod["model"]:
        rows.append('<li>%s: <b>%s</b></li>' % (ui["lbl_model"], esc(prod["model"])))
    return ((
        '<article class="stock-card" data-product="{slug}">\n'
        '<a class="stock-img" href="{detail}" tabindex="-1" aria-hidden="true">'
        '<img src="{img}" alt="{alt}" loading="lazy" decoding="async" width="480" height="360"></a>\n'
        '<div class="stock-body">\n'
        '<h3><a href="{detail}">{title}</a></h3>\n'
        '<ul class="stock-attrs">{rows}</ul>\n'
        '</div>\n'
        '<div class="stock-cta">\n'
        '<button class="btn btn-accent btn-sm" type="button" data-quote="{sku}">{gq}</button>\n'
        '<a class="stock-more" href="{detail}">{more} <span class="arr">→</span></a>\n'
        '</div>\n'
        '</article>\n'
    )).format(slug=esc(prod["slug"]), detail=detail, img=img_src, alt=esc(prod["title"]),
              title=esc(prod["title"]), rows="".join(rows), sku=esc(prod["sku_label"]),
              gq=ui["get_quote"], more=ui["view_details"])


def ext_section(lang, path, cat_slug):
    """'Extended Stock List' section appended after the Official Stock List."""
    stock = J.BY_CAT.get(cat_slug) or []
    if not stock:
        return ""
    ui = J.UI[lang]
    cards = "".join(ext_card(lang, path, p) for p in stock)
    return ((
        '<section class="section stock-section" id="extended">\n<div class="container">\n'
        '<h2 class="prod-group">%s</h2>\n'
        '<p class="stock-sub">%s</p>\n'
        '<p class="sku-count-line">%s</p>\n'
        '<div class="grid g-stock">%s</div>\n'
        '</div></section>\n'
    ) % (ui["ext_h"], ui["ext_sub"], ui["ext_count"].format(n=len(stock)), cards))


FAQ_MARK = '<section class="section faq">'


def ext_sku_group(lang, cat_slug):
    """Register the extended SKU list of a category (paginated by build_site)."""
    stock = J.BY_CAT.get(cat_slug) or []
    if not stock:
        return None
    ui = J.UI[lang]
    open_html = ('<section class="section stock-section" id="extended">\n'
                 '<div class="container">\n')
    head_html = ('<h2 class="prod-group">%s</h2>\n<p class="stock-sub">%s</p>\n'
                 '<p class="sku-count-line">%s</p>\n'
                 % (ui["ext_h"], ui["ext_sub"], ui["ext_count"].format(n=len(stock))))
    return {"open": open_html, "head": head_html, "items": list(stock),
            "render": lambda l, pth, prod: ext_card(l, pth, prod)}


def build_cat_page(lang, cat_slug):
    """Re-generate a category page (own list + extended list, paginated)."""
    group = ext_sku_group(lang, cat_slug)
    B.register_sku_groups(cat_slug, [group] if group else [])
    B.write_category_pages(lang, cat_slug)
    return B.category_page_path(cat_slug, 1)


# ---------------------------------------------------------------- 3. TDK & hub counts
def patch_counts_and_tdk():
    """Combined SKU counts (own + extended) + neutral catalog-size TDK lines."""
    for slug in J.EXT_CATS:
        n = PS.CAT_COUNTS.get(slug, 0) + J.CAT_COUNTS.get(slug, 0)
        PS.CAT_COUNTS[slug] = n                      # products hub badge
        path = "products/" + slug + "/"
        catname = C.CAT_BY_SLUG[slug]
        for lang in LANGS:
            ui = J.UI[lang]
            title, desc = C.TDK[path][lang]
            cat_l = catname["name"][lang]
            suffix = ui["models_suffix"].format(n=n)
            if suffix not in title:
                # keep the model count, trim the rest so the title stays <= 60 chars
                room = B.TITLE_MAX - len(suffix)
                base = title if len(title) <= room else B._strip_stop(B._clip_words(title, room))
                title = base + suffix
            if ui["cat_models"].format(n=n, cat=cat_l) not in desc:
                desc = desc.strip() + " " + ui["cat_models"].format(n=n, cat=cat_l)
            C.TDK[path][lang] = B.fit_page_tdk(lang, title, desc)


def regenerate_cat_and_hub_pages():
    count = 0
    for slug in J.EXT_CATS:
        for lang in LANGS:
            # build_cat_page() writes every page of the category itself
            # (page 1 + the /page/N/ pages), so nothing is written twice.
            build_cat_page(lang, slug)
            count += 1
    for lang in LANGS:
        B.write_file(B.file_path(lang, "products/"), B.build_page(lang, "products/"))
        count += 1
    return count


# ---------------------------------------------------------------- 4. detail pages
def jimg_href(lang, path, filename):
    return B.asset(lang, path, J.ASSET_BASE + "/" + filename)


def jabs_img(filename):
    return "%s/%s/%s" % (BASE, J.ASSET_BASE, filename)


def jdetail_tdk(lang, prod):
    """(title, meta description) for an extended-catalog detail page.

    v11: title is the compact "<model> <spec> — Axirack" label capped at 60
    characters, description sits in the 140-160 band and is unique inside the
    category (see build_site.detail_seo)."""
    cat = C.CAT_BY_SLUG[prod["cat"]]
    return B.detail_seo(lang, prod, cat, J.BY_CAT.get(prod["cat"]))


def jrelated(prod, n=4):
    pool = J.BY_CAT.get(prod["cat"]) or J.STOCK
    idx = pool.index(prod)
    return [pool[(idx + i) % len(pool)] for i in range(min(n, len(pool) - 1))]


def jbuild_detail(lang, prod):
    """Detail page for an extended-catalog SKU (mirrors build_products.build_detail)."""
    t = C.UI[lang]
    ui = PS.UI[lang]
    path = BP.detail_path(prod)
    cat = C.CAT_BY_SLUG[prod["cat"]]
    images = J.gallery_images(prod, INCLUDE_GALLERY)

    title, desc = jdetail_tdk(lang, prod)
    prod_ld = B.ld({
        "@context": "https://schema.org", "@type": "Product",
        "name": prod["title"],
        "image": [jabs_img(lf) for lf in images],
        "description": desc,
        "category": cat["name"]["en"],
        "brand": {"@type": "Brand", "name": prod["brand"] or cat["name"]["en"]},
        **({"sku": prod["model"]} if prod["model"] else {}),
    })
    crumbs = [(t["bc_home"], B.abs_url(lang, "")),
              (t["bc_products"], B.abs_url(lang, "products/")),
              (cat["name"][lang], B.abs_url(lang, "products/" + prod["cat"] + "/")),
              (prod["title"], None)]
    extra_ld = ('<script type="application/ld+json">%s</script>\n'
                '<script type="application/ld+json">%s</script>\n'
                % (B.breadcrumb_ld(lang, path, crumbs), prod_ld))
    page = B.head(lang, path, extra_ld, title=title, desc=desc)
    page += '<body>\n<a class="skip" href="#main">%s</a>\n' % t["skip"]
    page += B.header(lang, path)

    body = ['<main id="main">\n', BP.bc_detail_html(lang, prod)]
    body.append(('<section class="section page-head pd-head"><div class="container">'
                 '<h1>%s</h1>%s</div></section>\n'
                 ) % (esc(prod["title"]),
                      '<p class="pd-meta">%s: <b>%s</b>%s</p>' % (
                          ui["lbl_brand"], esc(prod["brand"]),
                          (" &middot; %s: <b>%s</b>" % (ui["lbl_model"], esc(prod["model"])))
                          if prod["model"] else "") if prod["brand"] else ""))

    # gallery + side card
    gal = ['<div class="pd-gallery">'
           '<figure class="pd-main"><img id="pd-main-img" src="%s" alt="%s"></figure>'
           % (jimg_href(lang, path, images[0]), esc(prod["title"]))]
    if len(images) > 1:
        thumbs = ['<div class="pd-thumbs" role="list">'
                  '<button type="button" class="active" data-src="%s">'
                  '<img src="%s" alt="%s" loading="lazy" decoding="async"></button>'
                  % (jimg_href(lang, path, images[0]),
                     jimg_href(lang, path, images[0]), esc(prod["title"]))]
        for lf in images[1:]:
            thumbs.append('<button type="button" data-src="%s">'
                          '<img src="%s" alt="%s" loading="lazy" decoding="async"></button>'
                          % (jimg_href(lang, path, lf),
                             jimg_href(lang, path, lf), esc(prod["title"])))
        thumbs.append("</div>")
        gal.append("".join(thumbs))
    gal.append("</div>")

    wa = ("https://wa.me/" + C.WA_NUMBER + "?text="
          + quote(prod["title"] + " — " + t["wa_greet"]))
    side = ['<aside class="pd-side card">',
            '<ul class="pd-attrs">%s</ul>' % BP.attrs_rows(lang, prod),
            '<p class="pd-note">%s</p>' % ui["note_stock"],
            '<button class="btn btn-accent btn-block" type="button" data-quote="%s">%s</button>'
            % (esc(prod["sku_label"]), ui["get_quote"]),
            '<a class="btn btn-wa btn-block" href="%s" target="_blank" rel="noopener">%s</a>'
            % (wa, t["whatsapp_us"]),
            "</aside>"]
    body.append('<section class="section"><div class="container pd-grid">%s%s</div></section>\n'
                % ("".join(gal), "".join(side)))

    # description prose + spec tables
    # (English keeps the crawled text; ru / fa get the localised body)
    prose_h, tables_h = BP.body_parts(lang, prod)
    if prose_h:
        body.append('<section class="section sec-alt"><div class="container">'
                    '<h2>%s</h2><div class="pd-prose">%s</div></div></section>\n'
                    % (ui["desc_h"], prose_h))

    if tables_h:
        body.append('<section class="section"><div class="container">'
                    '<h2>%s</h2>%s%s</div></section>\n'
                    % (ui["specs_h"], tables_h, BP.units_note(lang)))

    # related products from the same extended category
    rel = jrelated(prod)
    if rel:
        cards = "".join(ext_card(lang, path, p) for p in rel)
        body.append('<section class="section sec-alt"><div class="container">'
                    '<h2>%s</h2><div class="grid g-stock">%s</div></div></section>\n'
                    % (ui["related_h"], cards))

    body.append(B.banner(lang, path))
    body.append("</main>\n")
    page += "".join(body)
    page += B.footer(lang, path) + B.wa_float(lang) + B.quote_modal(lang)
    if len(images) > 1:
        page += BP.GALLERY_JS
    page += '<script src="%s"></script>\n</body>\n</html>\n' % B.asset(lang, path, "assets/js/main.js")
    return page


def purge_stale_details():
    """Remove crawled-catalog detail dirs that are no longer in either catalog."""
    expected = {(p["cat"], p["slug"]) for p in PS.STOCK} | \
               {(p["cat"], p["slug"]) for p in J.STOCK}
    # Also protect v8 stock sources (ntx/cat8/extra2) — regenerated by build_v8,
    # not stale.
    for mod_name in ("ntx_stock", "cat8_stock", "extra2_stock"):
        try:
            mod = __import__(mod_name)
            expected |= {(p["cat"], p["slug"]) for p in mod.STOCK}
        except ImportError:
            pass
    removed = 0
    for root in [SITE] + [os.path.join(SITE, l) for l in LANGS]:
        products_dir = os.path.join(root, "products")
        if not os.path.isdir(products_dir):
            continue
        for cat in os.listdir(products_dir):
            cat_dir = os.path.join(products_dir, cat)
            if not os.path.isdir(cat_dir):
                continue
            for name in os.listdir(cat_dir):
                sub = os.path.join(cat_dir, name)
                if os.path.isdir(sub) and name.startswith("sale-") and (cat, name) not in expected:
                    shutil.rmtree(sub)
                    removed += 1
    return removed


# ---------------------------------------------------------------- 5. sitemap
def build_sitemap():
    urls = []
    detail_paths = [BP.detail_path(p) for p in PS.STOCK] + \
                   [BP.detail_path(p) for p in J.STOCK]
    paths = [p for p, _ in B.PAGES] + detail_paths + B.paginated_category_paths()
    for path in paths:
        for lang in LANGS:
            alts = "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>'
                           % (l, B.abs_url(l, path)) for l in LANGS)
            alts += '<xhtml:link rel="alternate" hreflang="x-default" href="%s"/>' % B.abs_url("en", path)
            urls.append("<url><loc>%s</loc><lastmod>%s</lastmod>%s</url>"
                        % (B.abs_url(lang, path), TODAY, alts))
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(urls) + "\n</urlset>\n")
    B.write_file("sitemap.xml", xml)
    return len(urls)


# ---------------------------------------------------------------- 6. validation
def _path_of(abs_url):
    return abs_url[len(BASE) + 1:] if abs_url.startswith(BASE) else abs_url


def validate():
    report = {}

    # 1) all extended detail files exist
    missing = [p["slug"] for p in J.STOCK
               for l in LANGS
               if not os.path.exists(os.path.join(SITE, B.file_path(l, BP.detail_path(p))))]
    report["missing_detail_files"] = missing

    # 2) coverage & counts: every extended card on its (en) category page,
    #    and data-product total per page == own + extended count
    not_listed, bad_count = [], []
    for slug in J.EXT_CATS:
        html = open(os.path.join(SITE, "products", slug, "index.html"),
                    encoding="utf-8").read()
        own_n = PS.CAT_COUNTS_ORIG.get(slug, 0)
        ext_n = J.CAT_COUNTS.get(slug, 0)
        n_cards = len(re.findall(r'data-product="', html))
        if n_cards != own_n + ext_n:
            bad_count.append("%s: %d != %d+%d" % (slug, n_cards, own_n, ext_n))
        for p in J.BY_CAT.get(slug, []):
            if 'data-product="%s"' % p["slug"] not in html:
                not_listed.append("%s/%s" % (slug, p["slug"]))
    report["ext_not_listed_on_category_page"] = not_listed
    report["bad_card_counts"] = bad_count

    # 2b) hub badges show combined counts (each count string is unique site-wide)
    hub_bad = []
    for lang in LANGS:
        fp = os.path.join(SITE, *( [lang] if lang != "en" else [] ),
                          "products", "index.html")
        html = open(fp, encoding="utf-8").read()
        for slug in J.EXT_CATS:
            want = "%d SKUs" % (PS.CAT_COUNTS_ORIG.get(slug, 0) + J.CAT_COUNTS.get(slug, 0))
            if ("<span class=\"sku-badge\">%s</span>" % want) not in html:
                hub_bad.append("%s: %s" % (lang, slug))
    report["bad_hub_badges"] = hub_bad

    # 3) images referenced exist (full-site link check incl. products_jmsd assets)
    broken = B.check_links()
    report["broken_links"] = broken

    # 4) sitemap <-> files
    sitemap = open(os.path.join(SITE, "sitemap.xml"), encoding="utf-8").read()
    locs = re.findall(r"<loc>(.*?)</loc>", sitemap)
    sm_missing, sm_orphan = [], []
    sm_set = set()
    for loc in locs:
        rel = _path_of(loc)
        fp = B.file_path(*BP._lang_path(rel))
        sm_set.add(rel)
        if not os.path.exists(os.path.join(SITE, fp.replace("/", os.sep))):
            sm_missing.append(rel)
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), SITE).replace(os.sep, "/")
            if rel == "404.html":
                continue
            if rel.endswith("/index.html"):
                path = rel[:-len("index.html")]
                if path not in sm_set:
                    sm_orphan.append(path)
    report["sitemap_urls"] = len(locs)
    report["sitemap_missing_files"] = sm_missing
    report["files_missing_in_sitemap"] = sm_orphan

    # 5) JSON-LD parses on every page
    ld_bad = []
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            full = os.path.join(dirpath, fn)
            with open(full, encoding="utf-8") as f:
                html = f.read()
            for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
                try:
                    json.loads(m.group(1))
                except Exception as e:
                    ld_bad.append("%s: %s" % (os.path.relpath(full, SITE), e))
    report["bad_jsonld"] = ld_bad

    # 6) hreflang + canonical on extended detail pages
    bad_alt = []
    for p in J.STOCK:
        for l in LANGS:
            fp = os.path.join(SITE, B.file_path(l, BP.detail_path(p)))
            with open(fp, encoding="utf-8") as f:
                html = f.read()
            if html.count('rel="alternate" hreflang=') != 4 or 'rel="canonical"' not in html:
                bad_alt.append(B.file_path(l, BP.detail_path(p)))
    report["bad_hreflang_detail"] = bad_alt

    # 7) residue: 24h promises, crawled CTAs/prices, source-site brand words
    res = []
    tag_re = re.compile(r"<[^>]+>")
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            full = os.path.join(dirpath, fn)
            with open(full, encoding="utf-8") as f:
                html = f.read()
            # visible text only: drop script/style blocks (JSON-LD image URLs may
            # legitimately contain the asset dir name) then remaining tags
            text = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
            text = tag_re.sub(" ", text)
            m = RESIDUE_PAT.search(text)
            if m:
                res.append("%s: %s" % (os.path.relpath(full, SITE), m.group(0)))
    report["residue"] = res

    # 8) extended gallery refs are all in the flat asset dir & files exist
    img_missing = []
    for p in J.STOCK:
        for fn in J.gallery_images(p, INCLUDE_GALLERY):
            if not os.path.exists(os.path.join(SITE, J.ASSET_BASE, fn)):
                img_missing.append(fn)
    report["missing_images"] = img_missing

    return report


# ---------------------------------------------------------------- main
def parse_args(argv):
    """Explicit argument parser.

    The gallery is OFF unless --gallery is given, so a missing or misspelled
    flag can never put the site into the 670 MB mode by accident.
    """
    ap = argparse.ArgumentParser(
        prog="build_jmsd.py",
        description="Extended catalog builder (1346 products x 3 languages). "
                    "The photo gallery is OFF by default; pass --gallery to "
                    "enable it (not recommended for a deploy: the site grows "
                    "from ~234 MB to ~670 MB and CDN uploads fail with 413).")
    ap.add_argument("--gallery", action="store_true",
                    help="copy every crawled image and render a photo gallery "
                         "on the detail pages (off by default)")
    ap.add_argument("--no-gallery", action="store_true",
                    help="kept for backwards compatibility; the gallery is off "
                         "by default anyway")
    return ap.parse_known_args(argv)[0]


def main():
    global INCLUDE_GALLERY
    args = parse_args(sys.argv[1:])
    INCLUDE_GALLERY = bool(args.gallery) and not args.no_gallery

    print("== build_jmsd (INCLUDE_GALLERY=%s) ==" % INCLUDE_GALLERY)
    copied, _ = copy_images()
    asset_dir = os.path.join(SITE, J.ASSET_BASE)
    n_files = len(os.listdir(asset_dir))
    size_mb = sum(os.path.getsize(os.path.join(asset_dir, f)) for f in os.listdir(asset_dir)) // (1024 * 1024)
    print("images copied this run: %d; asset dir now: %d files / %d MB" % (copied, n_files, size_mb))

    # remember original own counts for later checks
    PS.CAT_COUNTS_ORIG = dict(PS.CAT_COUNTS)
    for slug in J.EXT_CATS:
        PS.CAT_COUNTS_ORIG.setdefault(slug, PS.CAT_COUNTS.get(slug, 0))

    patch_counts_and_tdk()
    pages = regenerate_cat_and_hub_pages()
    print("category & hub pages regenerated: %d" % pages)

    removed = purge_stale_details()
    if removed:
        print("stale detail dirs removed: %d" % removed)

    n = 0
    for prod in J.STOCK:
        for lang in LANGS:
            B.write_file(B.file_path(lang, BP.detail_path(prod)), jbuild_detail(lang, prod))
        n += 1
        if n % 300 == 0:
            print("  detail pages: %d products done" % n)
    print("detail pages generated: %d (%d products x %d langs)"
          % (n * len(LANGS), len(J.STOCK), len(LANGS)))

    urls = build_sitemap()
    print("sitemap urls: %d" % urls)

    rep = validate()
    ok = True
    for k, v in rep.items():
        if isinstance(v, list):
            print("%s: %d %s" % (k, len(v), v[:5] if v else ""))
            ok = ok and not v
        else:
            print("%s: %s" % (k, v))
    site_mb = 0
    for dirpath, _dirs, files in os.walk(SITE):
        for f in files:
            try:
                site_mb += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    print("total site size: %d MB" % (site_mb // (1024 * 1024)))
    print("SELF-CHECK %s" % ("OK" if ok else "FAILED"))


if __name__ == "__main__":
    if any(a in ("--help", "-h") for a in sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    main()
