# -*- coding: utf-8 -*-
"""
V8 builder — integrates three new stock catalogs into the static site:

  NTX  (tools/ntx_stock.py)    — 19 Nettrix (宁畅) rack + GPU servers
  EX   (tools/extra2_stock.py) — Dell PowerEdge R6515, HPE ProLiant DL380 Gen10
  CT   (tools/cat8_stock.py)   — ~104 products filling the 8 empty categories
       (optical transceivers, DAC/AOC, fiber & enterprise switches, network
        security, tape libraries, surveillance, cabling)

Run AFTER the standard chain:
    python tools/build_site.py && python tools/build_products.py \
        && python tools/build_jmsd.py --no-gallery && python tools/build_v8.py

Generates:
  1. site/assets/products_ntx / products_v8 / products_cat8  — images
  2. site/products/<cat>/<slug>/index.html — detail pages x 3 langs (en/ru/vi)
  3. 10 category pages regenerated with the new stock sections injected
     (jmsd extended + Dell/HPE + Nettrix + cat8), FAQ kept last
  4. products hub SKU badges updated to combined totals (own + jmsd + v8)
  5. category TDK adjusted (combined model counts, neutral wording)
  6. site/sitemap.xml regenerated (base pages + all stock sources, hreflang)
  7. self-checks: coverage, links, sitemap<->files, JSON-LD, hreflang, residue

Idempotent: safe to re-run.

Safety: this script has no argument parser.  "--help" / "-h" only print this
docstring, they never start a build.  Use tools/rebuild.py for the full chain.
"""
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
import ntx_stock as NTX
import extra2_stock as EX
import cat8_stock as CT

LANGS = C.LANGS
BASE = C.BASE_URL
TODAY = date.today().isoformat()

# categories whose pages/hub badges get the v8 treatment
V8_CATS = ("servers", "gpu") + CT.V8_CATS

STOCK_MODULES = (("ntx", NTX), ("ex", EX), ("ct", CT))
ALL_V8_STOCK = NTX.STOCK + EX.STOCK + CT.STOCK

# residue patterns that must never appear on generated pages (visible text)
RESIDUE_PAT = re.compile(
    r"(?<![A-Za-z0-9\-])(?:24|۲۴)\s*(?:h\b|hours?|час[аоы]?|часов|giờ|ساعت)"
    r"|get best price"
    r"|rackgpuserver|jmsd|jinma|金马"
    r"|fibermall\.com|dahuasecurity\.com|quantum\.com|cloudninjas|price\s*:",
    re.I)


def esc(text):
    return html_mod.escape(str(text), quote=True)


# ---------------------------------------------------------------- image dir registry
def _register_assets():
    """Register v8 products in PS lookups so brand cards / hub photos resolve."""
    mapping = {}
    for _key, mod in STOCK_MODULES:
        for p in mod.STOCK:
            mapping[p["slug"]] = mod.ASSET_BASE
            if p["slug"] not in PS.PRODUCT_BY_SLUG:
                PS.PRODUCT_BY_SLUG[p["slug"]] = p

    _orig_product_dir = PS.product_dir

    def product_dir_v8(slug):
        return mapping.get(slug) or _orig_product_dir(slug)

    PS.product_dir = product_dir_v8
    return mapping


# ---------------------------------------------------------------- 1. images
def copy_images():
    """Copy only referenced images into the flat v8 asset dirs."""
    n = 0
    missing = []
    for _key, mod in STOCK_MODULES:
        dst_dir = os.path.join(SITE, mod.ASSET_BASE)
        os.makedirs(dst_dir, exist_ok=True)
        wanted = set()
        for p in mod.STOCK:
            wanted.update(p["local_images"])
        hero = getattr(mod, "BRAND_HERO_IMAGE", None)
        if hero:
            wanted.add(hero)
        img_dir = getattr(mod, "IMG_DIR", None)
        if not img_dir:
            continue   # module copies its own images (extra2_stock.copy_images)
        for fn in wanted:
            src = os.path.join(mod.IMG_DIR, fn)
            dst = os.path.join(dst_dir, fn)
            if not os.path.exists(src):
                missing.append(mod.__name__ + ":" + fn)
                continue
            if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
                shutil.copy2(src, dst)
            n += 1
    # extra2 ships its own copy_images() (returns copied filenames)
    ex_copied = EX.copy_images()
    return n + len(ex_copied), missing


# ---------------------------------------------------------------- 2. cards & sections
def v8_card(lang, path, prod):
    """Card for a v8 stock SKU (flat asset dir, mirrors build_jmsd.ext_card)."""
    t = C.UI[lang]
    ui = PS.UI[lang]
    asset_base = _DIR_BY_SLUG[prod["slug"]]
    detail = B.href(lang, path, BP.detail_path(prod))
    img_src = B.asset(lang, path, asset_base + "/" + prod["local_images"][0])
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


EXTRA2_UI = {
    "en": {"ext_h": "Dell & HPE Rack Servers",
           "ext_sub": "Current-generation single-socket AMD and proven dual-socket Intel platforms, "
                      "specifications from the manufacturers' documentation.",
           "ext_count": "Models listed: {n}"},
    "ru": {"ext_h": "Стоечные серверы Dell и HPE",
           "ext_sub": "Актуальные платформы: односокетный AMD и проверенный двухсокетный Intel — "
                      "характеристики по документации производителей.",
           "ext_count": "Моделей: {n}"},
    "fa": {"ext_h": "سرورهای رک Dell و HPE",
           "ext_sub": "پلتفرم‌های نسل جاری: AMD تک‌سوکته و Intel دوسوکته آزموده‌شده — مشخصات بر پایه مستندات سازندگان.",
           "ext_count": "تعداد مدل: {n}"},
}


def v8_section(lang, path, cat_slug):
    """Sections injected before the FAQ, in display order."""
    parts = []
    # 1) jmsd extended catalog (re-injected: B.build_page does not include it)
    jsec = _jmsd_section(lang, path, cat_slug)
    if jsec:
        parts.append(jsec)
    # 2) Dell R6515 + HPE DL380 Gen10 (servers only)
    if cat_slug == "servers":
        stock = [p for p in EX.STOCK if p["cat"] == "servers"]
        if stock:
            parts.append(_section_html(lang, path, stock, EXTRA2_UI[lang]))
    # 3) Nettrix
    ntx = NTX.BY_CAT.get(cat_slug) or []
    if ntx:
        parts.append(_section_html(lang, path, ntx, NTX.UI[lang]))
    # 4) cat8
    ct = CT.BY_CAT.get(cat_slug) or []
    if ct:
        parts.append(_section_html(lang, path, ct, CT.UI[cat_slug][lang]))
    return "".join(parts)


def _jmsd_section(lang, path, cat_slug):
    from build_jmsd import ext_section
    return ext_section(lang, path, cat_slug)


def _section_html(lang, path, stock, ui):
    cards = "".join(v8_card(lang, path, p) for p in stock)
    return ((
        '<section class="section stock-section" id="extended">\n<div class="container">\n'
        '<h2 class="prod-group">%s</h2>\n'
        '<p class="stock-sub">%s</p>\n'
        '<p class="sku-count-line">%s</p>\n'
        '<div class="grid g-stock">%s</div>\n'
        '</div></section>\n'
    ) % (ui["ext_h"], ui["ext_sub"], ui["ext_count"].format(n=len(stock)), cards))


FAQ_MARK = '<section class="section faq">'


def _v8_sources(lang, cat_slug):
    """[(stock list, ui dict)] of the v8 sources that feed a category.

    Each source carries its own UI dictionary, so the section heading and the
    model count are rendered in the language of the page.
    """
    out = []
    if cat_slug == "servers":
        stock = [p for p in EX.STOCK if p["cat"] == "servers"]
        if stock:
            out.append((stock, EXTRA2_UI[lang]))
    ntx = NTX.BY_CAT.get(cat_slug) or []
    if ntx:
        out.append((ntx, NTX.UI[lang]))
    ct = CT.BY_CAT.get(cat_slug) or []
    if ct:
        out.append((ct, CT.UI[cat_slug][lang]))
    return out


def v8_sku_groups(lang, cat_slug):
    """The v8 SKU groups of a category (paginated by build_site)."""
    groups = []
    for stock, ui in _v8_sources(lang, cat_slug):
        if not stock:
            continue
        open_html = ('<section class="section stock-section" id="extended">\n'
                     '<div class="container">\n')
        head_html = ('<h2 class="prod-group">%s</h2>\n<p class="stock-sub">%s</p>\n'
                     '<p class="sku-count-line">%s</p>\n'
                     % (ui["ext_h"], ui["ext_sub"], ui["ext_count"].format(n=len(stock))))
        groups.append({"open": open_html, "head": head_html, "items": list(stock),
                       "render": lambda l, pth, prod: v8_card(l, pth, prod)})
    return groups


def build_cat_page(lang, cat_slug):
    """Re-generate a category page (own + jmsd + v8 lists, paginated).

    build_site.write_category_pages() writes page 1 plus every /page/N/ page
    of the category and removes the stale ones, so the URL set always matches
    the number of SKUs on disk.
    """
    from build_jmsd import ext_sku_group
    groups = []
    jmsd_group = ext_sku_group(lang, cat_slug)
    if jmsd_group:
        groups.append(jmsd_group)
    groups.extend(v8_sku_groups(lang, cat_slug))
    B.register_sku_groups(cat_slug, groups)
    B.write_category_pages(lang, cat_slug)
    return B.category_page_path(cat_slug, 1)


def register_foreign_groups():
    """Register the jmsd groups of the categories build_v8 does not rewrite.

    build_v8 rebuilds sitemap.xml from scratch, so it must know how many pages
    the jmsd-only categories have — otherwise their /page/N/ URLs would fall
    out of the sitemap.  Only the counts are needed, no page is written.
    """
    from build_jmsd import ext_sku_group
    n = 0
    for slug in J.EXT_CATS:
        if slug in V8_CATS:
            continue
        group = ext_sku_group("en", slug)
        if group:
            B.register_sku_groups(slug, [group])
            n += 1
    return n


# ---------------------------------------------------------------- 3. TDK & hub counts
_PS_COUNTS_ORIG = None   # snapshot taken before patch_counts_and_tdk()


def combined_count(cat_slug):
    base = (_PS_COUNTS_ORIG or PS.CAT_COUNTS).get(cat_slug, 0)
    return base + J.CAT_COUNTS.get(cat_slug, 0) \
        + len([p for p in ALL_V8_STOCK if p["cat"] == cat_slug])


def patch_counts_and_tdk():
    global _PS_COUNTS_ORIG
    _PS_COUNTS_ORIG = dict(PS.CAT_COUNTS)
    for slug in V8_CATS:
        n = combined_count(slug)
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
    for slug in V8_CATS:
        for lang in LANGS:
            # build_cat_page() writes page 1 plus every /page/N/ page itself
            build_cat_page(lang, slug)
            count += 1
    for lang in LANGS:
        B.write_file(B.file_path(lang, "products/"), B.build_page(lang, "products/"))
        count += 1
    return count


# ---------------------------------------------------------------- 4. detail pages
def img_href(lang, path, prod, filename):
    return B.asset(lang, path, _DIR_BY_SLUG[prod["slug"]] + "/" + filename)


def abs_img(prod, filename):
    return "%s/%s/%s" % (BASE, _DIR_BY_SLUG[prod["slug"]], filename)


def detail_tdk(lang, prod):
    """(title, meta description) for a v8 detail page.

    v11: shared with the other two builders — compact title capped at 60
    characters, description in the 140-160 band, unique inside the category."""
    cat = C.CAT_BY_SLUG[prod["cat"]]
    pool = NTX.BY_CAT.get(prod["cat"]) or CT.BY_CAT.get(prod["cat"]) or EX.STOCK
    return B.detail_seo(lang, prod, cat, pool)


def related(prod, n=4):
    pool = NTX.BY_CAT.get(prod["cat"]) or CT.BY_CAT.get(prod["cat"]) \
        or EX.STOCK or ALL_V8_STOCK
    if prod in pool:
        idx = pool.index(prod)
        return [pool[(idx + i) % len(pool)] for i in range(min(n, len(pool) - 1))]
    return pool[:n]


def build_detail(lang, prod):
    """Detail page for a v8 stock SKU (mirrors build_jmsd.jbuild_detail)."""
    t = C.UI[lang]
    ui = PS.UI[lang]
    path = BP.detail_path(prod)
    cat = C.CAT_BY_SLUG[prod["cat"]]
    images = prod["local_images"]

    title, desc = detail_tdk(lang, prod)
    prod_ld = B.ld({
        "@context": "https://schema.org", "@type": "Product",
        "name": prod["title"],
        "image": [abs_img(prod, lf) for lf in images],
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
           % (img_href(lang, path, prod, images[0]), esc(prod["title"]))]
    if len(images) > 1:
        thumbs = ['<div class="pd-thumbs" role="list">'
                  '<button type="button" class="active" data-src="%s">'
                  '<img src="%s" alt="%s" loading="lazy" decoding="async"></button>'
                  % (img_href(lang, path, prod, images[0]),
                     img_href(lang, path, prod, images[0]), esc(prod["title"]))]
        for lf in images[1:]:
            thumbs.append('<button type="button" data-src="%s">'
                          '<img src="%s" alt="%s" loading="lazy" decoding="async"></button>'
                          % (img_href(lang, path, prod, lf),
                             img_href(lang, path, prod, lf), esc(prod["title"])))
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

    # related products
    rel = related(prod)
    if rel:
        cards = "".join(v8_card(lang, path, p) for p in rel)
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


# ---------------------------------------------------------------- 5. sitemap
def build_sitemap():
    urls = []
    detail_paths = [BP.detail_path(p) for p in PS.STOCK] + \
                   [BP.detail_path(p) for p in J.STOCK] + \
                   [BP.detail_path(p) for p in ALL_V8_STOCK]
    # the paginated category pages (/page/N/) belong to the URL set as well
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

    # 1) all v8 detail files exist
    missing = [p["slug"] for p in ALL_V8_STOCK
               for l in LANGS
               if not os.path.exists(os.path.join(SITE, B.file_path(l, BP.detail_path(p))))]
    report["missing_detail_files"] = missing

    # 2) coverage & counts on (en) category pages
    not_listed, bad_count = [], []
    for slug in V8_CATS:
        html = open(os.path.join(SITE, "products", slug, "index.html"),
                    encoding="utf-8").read()
        for p in (NTX.BY_CAT.get(slug, []) + CT.BY_CAT.get(slug, [])
                  + [p for p in EX.STOCK if p["cat"] == slug]):
            if 'data-product="%s"' % p["slug"] not in html:
                not_listed.append("%s/%s" % (slug, p["slug"]))
    report["v8_not_listed_on_category_page"] = not_listed

    # 2b) hub badges show combined counts
    hub_bad = []
    for lang in LANGS:
        fp = os.path.join(SITE, *([lang] if lang != "en" else []),
                          "products", "index.html")
        html = open(fp, encoding="utf-8").read()
        for slug in V8_CATS:
            want = "%d SKUs" % combined_count(slug)
            if ("<span class=\"sku-badge\">%s</span>" % want) not in html:
                hub_bad.append("%s: %s" % (lang, slug))
    report["bad_hub_badges"] = hub_bad

    # 3) images referenced exist (full-site link check incl. v8 assets)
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

    # 6) hreflang + canonical on v8 detail pages
    bad_alt = []
    for p in ALL_V8_STOCK:
        for l in LANGS:
            fp = os.path.join(SITE, B.file_path(l, BP.detail_path(p)))
            with open(fp, encoding="utf-8") as f:
                html = f.read()
            if html.count('rel="alternate" hreflang=') != 4 or 'rel="canonical"' not in html:
                bad_alt.append(B.file_path(l, BP.detail_path(p)))
    report["bad_hreflang_detail"] = bad_alt

    # 7) residue: 24h promises, crawled CTAs/prices, source-site URLs
    res = []
    tag_re = re.compile(r"<[^>]+>")
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            full = os.path.join(dirpath, fn)
            with open(full, encoding="utf-8") as f:
                html = f.read()
            text = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
            text = tag_re.sub(" ", text)
            m = RESIDUE_PAT.search(text)
            if m:
                res.append("%s: %s" % (os.path.relpath(full, SITE), m.group(0)))
    report["residue"] = res

    # 8) v8 image refs exist in the flat asset dirs
    img_missing = []
    for p in ALL_V8_STOCK:
        for fn in p["local_images"]:
            if not os.path.exists(os.path.join(SITE, _DIR_BY_SLUG[p["slug"]], fn)):
                img_missing.append(p["slug"] + "/" + fn)
    report["missing_images"] = img_missing

    return report


# ---------------------------------------------------------------- main
_DIR_BY_SLUG = {}


def main():
    global _DIR_BY_SLUG
    print("== build_v8 ==")
    _DIR_BY_SLUG = _register_assets()

    copied, missing = copy_images()
    print("images copied this run: %d; missing: %d %s" % (copied, len(missing), missing[:5]))

    patch_counts_and_tdk()
    foreign = register_foreign_groups()
    print("jmsd-only categories registered for the sitemap: %d" % foreign)
    pages = regenerate_cat_and_hub_pages()
    print("category & hub pages regenerated: %d" % pages)

    n = 0
    for prod in ALL_V8_STOCK:
        for lang in LANGS:
            B.write_file(B.file_path(lang, BP.detail_path(prod)), build_detail(lang, prod))
        n += 1
    print("detail pages generated: %d (%d products x %d langs)"
          % (n * len(LANGS), len(ALL_V8_STOCK), len(LANGS)))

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


def _print_usage_and_exit():
    """Safety guard: --help / -h must never start a build.

    These scripts have no argument parser, so an unknown flag used to be
    ignored and the script executed a full build (which copies thousands of
    gallery images and inflates the site to hundreds of MB).
    """
    print(__doc__)
    sys.exit(0)


if __name__ == "__main__":
    if any(a in ("--help", "-h") for a in sys.argv[1:]):
        _print_usage_and_exit()
    main()
