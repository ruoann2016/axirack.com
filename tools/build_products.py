# -*- coding: utf-8 -*-
"""
Product catalog builder — integrates the crawled official-site catalog.

Run AFTER tools/build_site.py:   python tools/build_site.py && python tools/build_products.py

Generates:
  1. site/assets/products/<slug>/*.jpg        — 317 localized product images
  2. site/products/<cat>/<slug>/index.html    — 61 detail pages x 3 langs (en/ru/fa)
  3. site/sitemap.xml                         — base pages + 183 detail URLs (hreflang)
  4. appends stock/detail CSS to site/assets/css/style.css (idempotent)
  5. self-checks: coverage, links, sitemap<->files, JSON-LD, hreflang, 24h residue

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
from urllib.parse import quote

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SITE = os.path.join(ROOT, "site")
CRAWL = os.path.join(ROOT, "ref", "site-crawl")

sys.path.insert(0, TOOLS)
import site_content as C
import product_stock as PS
import l10n_body as L10N
import en_body as EN
import catalog_facts as CF
import build_site as B

LANGS = C.LANGS
BASE = C.BASE_URL
CSS_MARKER = "/* ---- official stock list & product detail pages (build_products.py) ---- */"
V13_CARD_MARKER = "/* ---- v13 brand-card details link & RFQ form error styling ---- */"
V13_CARD_CSS = """
""" + V13_CARD_MARKER + """
.prod-card .stock-more { display: inline-block; margin-top: 8px; }
.form-error { margin: 10px 0; padding: 10px 12px; border-radius: 8px; background: #fff4f2; border: 1px solid #e5b4aa; color: #8c2f1b; font-size: 0.88rem; }
.form-error a { color: inherit; font-weight: 700; }
"""
V14_DETAIL_MARKER = "/* ---- v14 product detail highlights & FAQ (build_products.py) ---- */"
V15_SEARCH_MARKER = "/* ---- v15 site search: header entry + /search/ page (build_products.py) ---- */"
V15_SEARCH_CSS = """
""" + V15_SEARCH_MARKER + """
.hdr-search { display: flex; align-items: stretch; border: 1px solid var(--line); border-radius: 8px; background: #fff; overflow: hidden; }
.hdr-search input[type="search"] { border: 0; background: transparent; padding: 7px 10px; width: 180px; font: inherit; font-size: 14px; color: var(--ink); outline: none; }
.hdr-search input[type="search"]::-webkit-search-cancel-button { -webkit-appearance: none; }
.hdr-search button { border: 0; background: transparent; color: var(--navy); cursor: pointer; padding: 0 9px; display: inline-flex; align-items: center; }
.hdr-search button svg { width: 18px; height: 18px; }
.hdr-search button:hover { color: var(--accent); }
.search-box { display: flex; gap: 10px; max-width: 760px; }
.search-box .search-input { flex: 1 1 auto; min-width: 0; padding: 13px 16px; border: 1px solid var(--line); border-radius: 10px; font: inherit; font-size: 1rem; color: var(--ink); outline: none; background: #fff; }
.search-box .search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(232, 115, 12, 0.14); }
.search-status { color: var(--muted); margin: 16px 0 4px; font-size: 0.95rem; }
.search-group-h { font-size: 1.1rem; margin: 26px 0 12px; color: var(--navy); }
.search-hit { display: block; padding: 12px 16px; border: 1px solid var(--line); border-radius: 10px; margin-bottom: 10px; text-decoration: none; background: #fff; transition: border-color 0.15s ease, box-shadow 0.15s ease; }
.search-hit:hover { border-color: var(--accent); box-shadow: 0 6px 16px rgba(11, 46, 79, 0.08); }
.hit-title { display: block; color: var(--navy); font-weight: 600; line-height: 1.45; }
.search-hit:hover .hit-title { color: var(--accent); }
.hit-meta { display: inline-block; font-size: 0.8rem; color: var(--muted); margin-top: 4px; background: var(--bg); border-radius: 999px; padding: 1px 9px; }
.hit-hint { display: block; font-size: 0.88rem; color: var(--muted); margin-top: 6px; line-height: 1.5; }
.search-note { margin-top: 16px; color: var(--muted); }
.search-note a { color: var(--accent); font-weight: 600; text-decoration: none; }
.search-note a:hover { text-decoration: underline; }
[dir="rtl"] .hdr-search input[type="search"] { direction: rtl; text-align: right; }
@media (max-width: 1180px) { .hdr-search input[type="search"] { width: 130px; } }
/* narrow header: only the magnifier stays visible; an empty submit simply
   navigates to the language's /search/ page */
@media (max-width: 1024px) { .hdr-search input[type="search"] { display: none; } .hdr-search { border: 0; background: transparent; } }
"""
V16_SEARCH_HL_MARKER = "/* ---- v16 search: keyword highlight + approximate-match badge (build_products.py) ---- */"
V16_SEARCH_CSS = """
""" + V16_SEARCH_HL_MARKER + """
/* keyword highlight inside search results: restrained accent tint, B2B style */
.search-hit mark, .search-hl { background: rgba(232, 115, 12, 0.16); color: var(--navy); font-weight: 600; border-radius: 3px; padding: 0 1px; }
/* badge for edit-distance ("approximate") matches, e.g. R620 hit by R630 */
.hit-approx { display: inline-block; margin-left: 8px; padding: 0 8px; font-size: 0.72rem; font-weight: 600; color: var(--muted); background: var(--bg); border: 1px solid var(--line); border-radius: 999px; vertical-align: middle; white-space: nowrap; }
[dir="rtl"] .hit-approx { margin-left: 0; margin-right: 8px; }
"""
V14_DETAIL_CSS = """
""" + V14_DETAIL_MARKER + """
.pd-highlights { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
.pd-highlights li { background: var(--card); border: 1px solid var(--line); border-left: 3px solid var(--accent); border-radius: 8px; padding: 10px 14px; font-size: 0.9rem; line-height: 1.45; color: var(--ink); }
.pd-highlights b { color: var(--navy); font-weight: 700; }
.pd-faq .pd-faq-list details { max-width: 900px; }
.f-col .f-subh { margin-top: 16px; }
"""

# Generic, factual product-page Q&As.  Every language version sticks to
# verifiable process facts (spec check, RFQ input, contact channels) and makes
# no certification, stock or warranty promise.
DETAIL_I18N = {
    "en": {
        "highlights_h": "Key specifications",
        "faq_h": "Common questions about this item",
        "faq": [
            ("How do I check compatibility with my existing equipment?",
             "Compare the model, interface and connector details listed above with your "
             "device documentation. If you are unsure, send us the host device model and "
             "we will confirm the matching option in writing."),
            ("Can I request a different cable length or configuration?",
             "Include the required length, connector type and quantity in your RFQ; we "
             "will confirm availability and quote the requested configuration."),
            ("How does the quotation process work?",
             "Send the part numbers, quantities and delivery requirements to "
             "info@axirack.com or WhatsApp (+86 183 0063 2556). We will reply with "
             "availability, pricing and written order terms."),
        ],
    },
    "ru": {
        "highlights_h": "Ключевые характеристики",
        "faq_h": "Частые вопросы по этой позиции",
        "faq": [
            ("Как проверить совместимость с моим оборудованием?",
             "Сверьте модель, интерфейс и тип разъёма из таблицы выше с документацией "
             "на ваше устройство. Если сомневаетесь, пришлите модель оборудования — "
             "мы подтвердим подходящий вариант письменно."),
            ("Можно запросить другую длину кабеля или иную конфигурацию?",
             "Укажите нужную длину, тип разъёма и количество в запросе RFQ — мы "
             "уточним возможность поставки и подготовим предложение."),
            ("Как проходит запрос цены?",
             "Отправьте артикулы, количество и требования к поставке на "
             "info@axirack.com или в WhatsApp (+86 183 0063 2556). Мы ответим "
             "наличием, ценой и условиями в письменном предложении."),
        ],
    },
    "fa": {
        "highlights_h": "مشخصات کلیدی",
        "faq_h": "پرسش‌های رایج درباره این کالا",
        "faq": [
            ("چگونه سازگاری با تجهیزات موجود خود را بررسی کنم؟",
             "مدل، رابط و نوع کانکتور درج‌شده در جدول بالا را با مستندات دستگاه خود "
             "مطابقت دهید. در صورت تردید، مدل دستگاه را برای ما بفرستید تا گزینه‌ی "
             "مناسب را به‌صورت کتبی تأیید کنیم."),
            ("آیا امکان درخواست طول کابل یا پیکربندی متفاوت وجود دارد؟",
             "طول، نوع کانکتور و تعداد مورد نظر را در درخواست قیمت (RFQ) ذکر کنید؛ "
             "ما امکان تأمین را بررسی و پیشنهاد قیمتی ارائه می‌دهیم."),
            ("روند دریافت پیشنهاد قیمتی چگونه است؟",
             "کد کالا، تعداد و شرایط تحویل مورد نظر را به نشانی info@axirack.com یا "
             "واتس‌اپ (+86 183 0063 2556) بفرستید؛ ما موجودی، قیمت و شرایط سفارش "
             "را به‌صورت کتبی پاسخ می‌دهیم."),
        ],
    },
}
DETAIL_ENHANCE_MARKER = "<!-- v14 detail highlights + FAQ -->"


def esc(text):
    return html_mod.escape(str(text), quote=True)


# ---------------------------------------------------------------- 1. images
def copy_images():
    src_dir = os.path.join(CRAWL, "images")
    n_files, missing = 0, []
    for p in PS.STOCK:
        dst_dir = os.path.join(SITE, "assets", "products", p["slug"])
        os.makedirs(dst_dir, exist_ok=True)
        for src_name, dst_name in zip(p["images"], p["local_images"]):
            src = os.path.join(src_dir, src_name)
            dst = os.path.join(dst_dir, dst_name)
            if not os.path.exists(src):
                missing.append(fn)
                continue
            if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
                shutil.copy2(src, dst)
            n_files += 1
    return n_files, missing


# ---------------------------------------------------------------- 2. detail pages
def detail_tdk(lang, prod):
    """(title, meta description) for a detail page in the given language."""
    cat = C.CAT_BY_SLUG[prod["cat"]]
    return B.detail_seo(lang, prod, cat, PS.BY_CAT.get(prod["cat"]))


def detail_path(prod):
    return "products/%s/%s/" % (prod["cat"], prod["slug"])


def img_href(lang, path, prod, lf):
    return B.asset(lang, path, PS.product_dir(prod["slug"]) + "/" + lf)


def abs_img(prod, lf):
    return "%s/assets/products/%s/%s" % (BASE, prod["slug"], lf)


def bc_detail_html(lang, prod):
    t = C.UI[lang]
    cat = C.CAT_BY_SLUG[prod["cat"]]
    path = detail_path(prod)
    # (label, langless site path) — None marks the current page
    items = [
        (t["bc_home"], ""),
        (t["bc_products"], "products/"),
        (cat["name"][lang], "products/" + prod["cat"] + "/"),
        (prod["title"], None),
    ]
    lis = []
    for i, (label, url) in enumerate(items):
        last = i == len(items) - 1
        if url is not None and not last:
            lis.append('<li><a href="%s">%s</a></li>' % (B.href(lang, path, url), label))
        else:
            lis.append('<li aria-current="page">%s</li>' % esc(label))
    return '<nav class="breadcrumb" aria-label="Breadcrumb"><ol>%s</ol></nav>' % "".join(lis)


def attrs_rows(lang, prod):
    ui = PS.UI[lang]
    rows = []
    for key, ui_key in PS.ATTR_LABELS.items():
        val = prod["attrs"].get(key, "")
        if not val:
            continue
        rows.append('<li><span class="k">%s</span><span class="v">%s</span></li>'
                    % (ui[ui_key], esc(val)))
    return "".join(rows)


def prose_html(prose):
    out, in_ul = [], False
    for kind, text in prose:
        t = esc(text)
        if kind == "li":
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append("<li>%s</li>" % t)
        else:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if kind == "h":
                out.append("<h3>%s</h3>" % t)
            else:
                out.append("<p>%s</p>" % t)
    if in_ul:
        out.append("</ul>")
    return "".join(out)


def tables_html(tables):
    parts = []
    for tb in tables:
        if not tb:
            continue
        head_cells = tb[0]
        has_header = (len(tb) > 1 and len(head_cells) > 1
                      and all(len(c) <= 40 for c in head_cells))
        rows = []
        for row in tb:
            cells = "".join("<td>%s</td>" % esc(c) for c in row[1:]) or "<td>—</td>"
            rows.append("<tr><th>%s</th>%s</tr>" % (esc(row[0]), cells))
        thead = ""
        if has_header:
            thead = "<thead><tr>%s</tr></thead>" % "".join("<th>%s</th>" % esc(c) for c in head_cells)
            rows = []
            for row in tb[1:]:
                cells = "".join("<td>%s</td>" % esc(c) for c in row[1:]) or "<td>—</td>"
                rows.append("<tr><th>%s</th>%s</tr>" % (esc(row[0]), cells))
        parts.append('<table class="spec-table">%s<tbody>%s</tbody></table>' % (thead, "".join(rows)))
    return "\n".join(parts)


def body_parts(lang, prod):
    """(prose html, spec table html) for a product detail page.

    English keeps the crawled text verbatim.  When the crawled description is
    empty — 563 of the 1541 catalogue entries — an English body is generated
    from the product's own specification table and trade attributes by
    tools/en_body.py, so the page is not left without a description.
    Russian and Persian get the generated, fully localised body from
    tools/l10n_body.py: the prose is rebuilt from per-category templates plus
    the parameters extracted from the crawled payload, and the spec tables are
    translated through the glossary.
    """
    if lang == "en":
        prose = prod["prose"]
        if EN.needs_generated_body(prod):
            prose = EN.generate(prod)
        return prose_html(prose), tables_html(prod["tables"])
    lb = L10N.localized_body(lang, prod)
    return prose_html(lb["prose"]), tables_html(lb["tables"])


def units_note(lang):
    """Short unit legend printed under the localised spec table."""
    if lang == "en":
        return ""
    return '<p class="pd-note">%s</p>' % esc(L10N.spec_units_note(lang))


def related_products(prod, n=5):
    """4-6 real sibling links from the same category (paths verified by build)."""
    pool = [p for p in PS.BY_CAT[prod["cat"]] if p["slug"] != prod["slug"]]
    if not pool:
        pool = [p for p in PS.STOCK if p["slug"] != prod["slug"]]
    start = PS.BY_CAT[prod["cat"]].index(prod)
    return [pool[(start + i) % len(pool)] for i in range(min(n, len(pool)))]


_HIGHLIGHT_SKIP = {"highlight", "product name", "item condition", "package",
                   "products status", "private mold"}


def detail_highlights(lang, prod, limit=4):
    """3-5 factual selling points taken from this product's own table rows.

    Uses the crawled label/value pairs verbatim (with the existing l10n
    glossary for ru/fa labels), so no specification is ever invented or
    relabelled.  Falls back to parsed model facts when a table is sparse.
    """
    items = []
    for label, value in EN.spec_pairs(prod):
        if label.strip().lower() in _HIGHLIGHT_SKIP or len(str(value)) > 160:
            continue
        if value.strip().lower() == label.strip().lower():
            continue
        # Technical values stay verbatim: auto-translating long spec strings
        # garbles hardware terminology, while labels use the l10n glossary.
        if lang != "en":
            label = L10N.translate_label(lang, label) or label
        clean = _clean_text("%s: %s" % (label, value))
        if clean and clean not in items:
            items.append(clean)
        if len(items) >= limit:
            return items
    for _kind, text in CF.bullets(lang, prod):
        clean = _clean_text(text)
        if clean and clean not in items:
            items.append(clean)
        if len(items) >= limit:
            break
    return items[:limit]


def _clean_text(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().rstrip(".")


def detail_enhance_html(lang, prod, path):
    """Highlights + pure-CSS FAQ block appended to a product detail page.

    Breadcrumbs (Home / Products / Category / Model) and related product links
    are already emitted by all three detail builders; this block completes
    the spec-driven bullet list and the <details>/<summary> FAQ.
    """
    i18n = DETAIL_I18N.get(lang, DETAIL_I18N["en"])
    out = [DETAIL_ENHANCE_MARKER]
    items = detail_highlights(lang, prod)
    if items:
        lis = "".join("<li>%s</li>" % esc(x) for x in items)
        out.append('<section class="section pd-highlights-sec"><div class="container">'
                   '<h2>%s</h2><ul class="pd-highlights">%s</ul></div></section>\n'
                   % (esc(i18n["highlights_h"]), lis))
    faq_items = "".join('<details><summary>%s</summary><p>%s</p></details>'
                        % (esc(q), esc(a)) for q, a in i18n["faq"])
    # FAQPage JSON-LD inside the same idempotent block: the audit requires the
    # question/answer strings to match the visible <details> text verbatim,
    # which they do because both come from the same DETAIL_I18N entries.
    out.append('<section class="section sec-alt faq pd-faq"><div class="container">'
               '<h2>%s</h2><div class="pd-faq-list">%s</div></div></section>\n'
               '<script type="application/ld+json">%s</script>\n'
               % (esc(i18n["faq_h"]), faq_items, B.faq_ld(i18n["faq"])))
    return "".join(out)


def enhance_detail_files():
    """Idempotent post-processing for every generated product detail page.

    Covers own catalog (build_products), extended catalog (build_jmsd) and v8
    stock (build_v8) without touching their source files: each page gets the
    highlights + FAQ block once, inserted just before the closing </main>.
    """
    from jmsd_stock import STOCK as J_STOCK
    from cat8_stock import STOCK as C8_STOCK
    from extra2_stock import STOCK as EX_STOCK
    from ntx_stock import STOCK as NT_STOCK

    lookup = {}
    for mod_stock in (PS.STOCK, J_STOCK, C8_STOCK, EX_STOCK, NT_STOCK):
        for p in mod_stock:
            lookup["products/%s/%s/" % (p["cat"], p["slug"])] = p
    changed = 0
    for lang in LANGS:
        root = os.path.join(SITE, lang) if lang != "en" else SITE
        base = os.path.join(root, "products")
        if not os.path.isdir(base):
            continue
        for cat in os.listdir(base):
            cat_dir = os.path.join(base, cat)
            if not os.path.isdir(cat_dir):
                continue
            for slug in os.listdir(cat_dir):
                page_file = os.path.join(cat_dir, slug, "index.html")
                if not os.path.isfile(page_file):
                    continue
                rel = "products/%s/%s/" % (cat, slug)
                prod = lookup.get(rel)
                if not prod:
                    continue
                with open(page_file, encoding="utf-8") as f:
                    html = f.read()
                if DETAIL_ENHANCE_MARKER in html or "</main>" not in html:
                    continue
                block = detail_enhance_html(lang, prod, rel)
                anchor = '<section class="quote-banner">'
                if anchor in html:
                    html = html.replace(anchor, block + anchor, 1)
                else:
                    html = html.replace("</main>", block + "</main>", 1)
                with open(page_file, "w", encoding="utf-8", newline="\n") as f:
                    f.write(html)
                changed += 1
    return changed


GALLERY_JS = ('<script>(function(){var m=document.getElementById("pd-main-img");'
              'if(!m)return;var bs=document.querySelectorAll(".pd-thumbs button");'
              'bs.forEach(function(b){b.addEventListener("click",function(){'
              'm.src=b.getAttribute("data-src");'
              'bs.forEach(function(x){x.classList.remove("active")});'
              'b.classList.add("active");});});})();</script>\n')


def build_detail(lang, prod):
    t = C.UI[lang]
    ui = PS.UI[lang]
    path = detail_path(prod)
    cat = C.CAT_BY_SLUG[prod["cat"]]

    title, desc = detail_tdk(lang, prod)
    # JSON-LD: Product (B2B, no offers) + BreadcrumbList
    prod_ld = B.ld({
        "@context": "https://schema.org", "@type": "Product",
        "name": prod["title"],
        "image": [abs_img(prod, lf) for lf in prod["local_images"]],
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

    body = ['<main id="main">\n', bc_detail_html(lang, prod)]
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
           % (img_href(lang, path, prod, prod["local_images"][0]), esc(prod["title"]))]
    if len(prod["local_images"]) > 1:
        thumbs = ['<div class="pd-thumbs" role="list">'
                  '<button type="button" class="active" data-src="%s">'
                  '<img src="%s" alt="%s" loading="lazy"></button>'
                  % (img_href(lang, path, prod, prod["local_images"][0]),
                     img_href(lang, path, prod, prod["local_images"][0]), esc(prod["title"]))]
        for lf in prod["local_images"][1:]:
            thumbs.append('<button type="button" data-src="%s">'
                          '<img src="%s" alt="%s" loading="lazy"></button>'
                          % (img_href(lang, path, prod, lf),
                             img_href(lang, path, prod, lf), esc(prod["title"])))
        thumbs.append("</div>")
        gal.append("".join(thumbs))
    gal.append("</div>")

    wa = ("https://wa.me/" + C.WA_NUMBER + "?text="
          + quote(prod["title"] + " — " + t["wa_greet"]))
    side = ['<aside class="pd-side card">',
            '<ul class="pd-attrs">%s</ul>' % attrs_rows(lang, prod),
            '<p class="pd-note">%s</p>' % ui["note_stock"],
            '<button class="btn btn-accent btn-block" type="button" data-quote="%s">%s</button>'
            % (esc(prod["sku_label"]), ui["get_quote"]),
            '<a class="btn btn-wa btn-block" href="%s" target="_blank" rel="noopener">%s</a>'
            % (wa, t["whatsapp_us"]),
            "</aside>"]
    body.append('<section class="section"><div class="container pd-grid">%s%s</div></section>\n'
                % ("".join(gal), "".join(side)))

    # description prose + spec tables (localised for ru / fa)
    prose_h, tables_h = body_parts(lang, prod)
    if prose_h:
        body.append('<section class="section sec-alt"><div class="container">'
                    '<h2>%s</h2><div class="pd-prose">%s</div></div></section>\n'
                    % (ui["desc_h"], prose_h))

    if tables_h:
        body.append('<section class="section"><div class="container">'
                    '<h2>%s</h2>%s%s</div></section>\n'
                    % (ui["specs_h"], tables_h, units_note(lang)))

    # related products
    rel = related_products(prod)
    if rel:
        cards = "".join(B.stock_card(lang, path, p) for p in rel)
        body.append('<section class="section sec-alt"><div class="container">'
                    '<h2>%s</h2><div class="grid g-stock">%s</div></div></section>\n'
                    % (ui["related_h"], cards))

    body.append(B.banner(lang, path))
    body.append("</main>\n")
    page += "".join(body)
    page += B.footer(lang, path) + B.wa_float(lang) + B.quote_modal(lang)
    if len(prod["local_images"]) > 1:
        page += GALLERY_JS
    page += '<script src="%s"></script>\n</body>\n</html>\n' % B.asset(lang, path, "assets/js/main.js")
    return page


def purge_stale_details(extra_expected=frozenset()):
    """Remove detail-page dirs from earlier builds whose (category, slug) is no longer current.

    extra_expected lets build_jmsd.py protect its own detail dirs (extended
    catalog pages share the sale-* prefix)."""
    expected = {(p["cat"], p["slug"]) for p in PS.STOCK} | set(extra_expected)
    # Also protect v8 stock sources (ntx/cat8/extra2) — they are regenerated
    # later in the build chain, not stale.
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


# ---------------------------------------------------------------- 3. sitemap
def build_sitemap():
    urls = []
    base_paths = [p for p, _ in B.PAGES]
    detail_paths = [detail_path(p) for p in PS.STOCK]
    for path in base_paths + detail_paths:
        for lang in LANGS:
            alts = "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>'
                           % (l, B.abs_url(l, path)) for l in LANGS)
            alts += '<xhtml:link rel="alternate" hreflang="x-default" href="%s"/>' % B.abs_url("en", path)
            urls.append("<url><loc>%s</loc><lastmod>%s</lastmod>%s</url>"
                        % (B.abs_url(lang, path), B.TODAY, alts))
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(urls) + "\n</urlset>\n")
    B.write_file("sitemap.xml", xml)
    return len(urls)


# ---------------------------------------------------------------- 4. CSS
STOCK_CSS = """
/* ---- official stock list & product detail pages (build_products.py) ---- */
.stock-sub { color: var(--muted); max-width: 760px; margin: 8px 0 6px; }
.sku-count-line { font-weight: 700; color: var(--navy); margin-bottom: 18px; }
.g-stock { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 20px; }
.stock-card {
  background: var(--card); border: 1px solid var(--line); border-radius: var(--radius);
  box-shadow: var(--shadow); display: flex; flex-direction: column; overflow: hidden;
}
.stock-img { display: block; background: #fff; }
.stock-img img { width: 100%; aspect-ratio: 4 / 3; object-fit: contain; padding: 12px; }
.stock-body { padding: 14px 16px 6px; flex: 1; }
.stock-body h3 { font-size: 0.98rem; line-height: 1.35; color: var(--navy); margin-bottom: 8px; }
.stock-body h3 a { color: inherit; text-decoration: none; }
.stock-body h3 a:hover { color: var(--accent); }
.stock-attrs { list-style: none; margin: 0; padding: 0; font-size: 0.85rem; color: var(--muted); }
.stock-attrs li { padding: 2px 0; }
.stock-attrs b { color: var(--ink); font-weight: 600; }
.stock-cta { padding: 10px 16px 16px; }
.stock-cta .btn { margin-bottom: 8px; }
.stock-more { font-size: 0.88rem; color: var(--navy); text-decoration: none; font-weight: 600; }
.stock-more:hover { color: var(--accent); }
.sku-badge {
  display: inline-block; margin-left: 8px; padding: 2px 10px; border-radius: 999px;
  background: var(--accent); color: #fff; font-size: 0.76rem; font-weight: 700; vertical-align: middle;
}
.pd-head h1 { max-width: 900px; }
.pd-meta { color: var(--muted); margin-top: 6px; }
.pd-meta b { color: var(--ink); }
.pd-grid { display: grid; grid-template-columns: 1.4fr 1fr; gap: 28px; align-items: start; }
.pd-gallery .pd-main { margin: 0; border: 1px solid var(--line); border-radius: var(--radius); background: #fff; }
.pd-gallery .pd-main img { width: 100%; aspect-ratio: 4 / 3; object-fit: contain; padding: 18px; }
.pd-thumbs { display: grid; grid-template-columns: repeat(auto-fill, minmax(90px, 1fr)); gap: 10px; margin-top: 14px; }
.pd-thumbs button { padding: 0; border: 1px solid var(--line); border-radius: 8px; background: #fff; cursor: pointer; overflow: hidden; }
.pd-thumbs button.active { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.pd-thumbs img { width: 100%; aspect-ratio: 1; object-fit: contain; padding: 6px; display: block; }
.pd-side { padding: 22px; }
.pd-attrs { list-style: none; margin: 0 0 14px; padding: 0; font-size: 0.92rem; }
.pd-attrs li { display: flex; gap: 10px; padding: 7px 0; border-bottom: 1px dashed var(--line); }
.pd-attrs .k { min-width: 110px; flex-shrink: 0; color: var(--muted); }
.pd-attrs .v { color: var(--ink); font-weight: 600; word-break: break-word; }
.pd-note { color: var(--muted); font-size: 0.88rem; margin: 0 0 14px; }
.pd-prose { max-width: 880px; }
.pd-prose h3 { color: var(--navy); margin: 22px 0 8px; }
.pd-prose ul { padding-left: 20px; }
.pd-prose li { margin: 4px 0; }
.spec-table { width: 100%; border-collapse: collapse; background: var(--card); font-size: 0.9rem; margin-bottom: 24px; border: 1px solid var(--line); }
.spec-table th, .spec-table td { border: 1px solid var(--line); padding: 9px 12px; text-align: left; vertical-align: top; }
.spec-table thead th { background: var(--navy); color: #fff; }
.spec-table tbody th { width: 26%; background: #f7f9fa; color: var(--navy); }
@media (max-width: 960px) {
  .pd-grid { grid-template-columns: 1fr; }
  .stock-attrs .k { min-width: 90px; }
}
/* hot products (homepage), hub category photos & brand card photos */
.g-hot { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.hot-card { display: flex; flex-direction: column; padding: 0; overflow: hidden; }
.hot-img { display: block; background: #fff; }
.hot-img img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; display: block; }
.hot-cat {
  display: inline-block; align-self: flex-start; margin: 14px 16px 0;
  padding: 2px 10px; border-radius: 999px; background: rgba(232, 115, 12, 0.1);
  color: var(--accent); font-size: 0.74rem; font-weight: 700;
}
.hot-card h3 {
  font-size: 0.95rem; line-height: 1.35; color: var(--navy);
  margin: 8px 16px 0;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
}
.hot-card h3 a { color: inherit; text-decoration: none; }
.hot-card h3 a:hover { color: var(--accent); }
.hot-cta { display: flex; gap: 8px; padding: 12px 16px 16px; margin-top: auto; }
.hot-cta .btn { flex: 1; }
.cat-img { display: block; margin-bottom: 12px; }
.cat-img img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; border-radius: 9px; display: block; }
.prod-card .ph.has-img { padding: 0; overflow: hidden; background: #fff; }
.prod-card .ph.has-img img { width: 100%; height: 100%; object-fit: cover; display: block; }
@media (max-width: 1080px) {
  .g-hot { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .g-hot { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
"""


def inject_css():
    css_path = os.path.join(SITE, "assets", "css", "style.css")
    with open(css_path, encoding="utf-8") as f:
        css = f.read()
    changed = False
    if CSS_MARKER not in css:
        with open(css_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(STOCK_CSS)
        changed = True
    if V13_CARD_MARKER not in css:
        with open(css_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(V13_CARD_CSS)
        changed = True
    if V14_DETAIL_MARKER not in css:
        with open(css_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(V14_DETAIL_CSS)
        changed = True
    if V15_SEARCH_MARKER not in css:
        with open(css_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(V15_SEARCH_CSS)
        changed = True
    if V16_SEARCH_HL_MARKER not in css:
        with open(css_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(V16_SEARCH_CSS)
        changed = True
    return changed


# ---------------------------------------------------------------- 5. validation
def _path_of(abs_url):
    """'https://axirack.com/ru/products/x/' -> 'ru/products/x/'"""
    return abs_url[len(BASE) + 1:] if abs_url.startswith(BASE) else abs_url


def validate(copied):
    report = {}

    # 1) all detail files exist
    missing = [p["slug"] for p in PS.STOCK
               for l in LANGS
               if not os.path.exists(os.path.join(SITE, B.file_path(l, detail_path(p))))]
    report["missing_detail_files"] = missing

    # 2) coverage: every product card appears on its (en) category page
    not_listed = []
    for cat, prods in PS.BY_CAT.items():
        html = open(os.path.join(SITE, "products", cat, "index.html"), encoding="utf-8").read()
        for p in prods:
            if 'data-product="%s"' % p["slug"] not in html:
                not_listed.append("%s/%s" % (cat, p["slug"]))
    report["not_listed_on_category_page"] = not_listed

    # 3) images referenced exist (reuse build_site link checker over the whole site)
    broken = B.check_links()
    report["broken_links"] = broken

    # 4) sitemap <-> files
    sitemap = open(os.path.join(SITE, "sitemap.xml"), encoding="utf-8").read()
    locs = re.findall(r"<loc>(.*?)</loc>", sitemap)
    sm_missing, sm_orphan = [], []
    sm_set = set()
    for loc in locs:
        rel = _path_of(loc)
        fp = B.file_path(*_lang_path(rel))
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
                # extended-catalog (jmsd) detail pages are added to the sitemap
                # later by build_jmsd.py — not orphans of this build
                lang, rel_path = _lang_path(path)
                parts = rel_path.strip("/").split("/")
                if len(parts) == 3 and parts[0] == "products" \
                        and (parts[1], parts[2]) in _jmsd_keys():
                    continue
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

    # 6) hreflang + canonical on detail pages
    bad_alt = []
    for p in PS.STOCK:
        for l in LANGS:
            fp = os.path.join(SITE, B.file_path(l, detail_path(p)))
            with open(fp, encoding="utf-8") as f:
                html = f.read()
            if html.count('rel="alternate" hreflang=') != 4 or 'rel="canonical"' not in html:
                bad_alt.append(B.file_path(l, detail_path(p)))
    report["bad_hreflang_detail"] = bad_alt

    # 7) 24h promise residue (visible text only; SKU fragments like "E1CR24H" excluded)
    res24 = []
    pat = re.compile(r"(?<![A-Za-z0-9\-])(?:24|۲۴)\s*(?:h\b|hours?|час[аоы]?|часов|giờ|ساعت)", re.I)
    tag_re = re.compile(r"<[^>]+>")
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if fn.endswith(".html"):
                with open(os.path.join(dirpath, fn), encoding="utf-8") as f:
                    text = tag_re.sub(" ", f.read())
                if pat.search(text):
                    res24.append(os.path.relpath(os.path.join(dirpath, fn), SITE))
    report["residue_24h"] = res24

    report["copied_images"] = copied
    return report


def _lang_path(rel):
    """'ru/products/x/' -> ('ru','products/x/') ; 'products/x/' -> ('en','products/x/')"""
    parts = rel.split("/", 1)
    if parts[0] in LANGS:
        return parts[0], parts[1]
    return "en", rel


def _jmsd_keys():
    """(cat, slug) set of the extended catalog, empty when not installed."""
    try:
        import jmsd_stock as _JS
        return {(p["cat"], p["slug"]) for p in _JS.STOCK}
    except ImportError:
        return set()


def main():
    print("== build_products ==")
    copied, missing_imgs = copy_images()
    print("images copied/referenced: %d, missing: %d %s"
          % (copied, len(missing_imgs), missing_imgs[:5]))

    if inject_css():
        print("stock CSS appended to style.css")
    else:
        print("stock CSS already present")

    # protect extended-catalog (jmsd) detail dirs, which share the sale- prefix
    extra_expected = frozenset()
    try:
        import jmsd_stock as _JS
        extra_expected = {(p["cat"], p["slug"]) for p in _JS.STOCK}
    except ImportError:
        pass
    removed = purge_stale_details(extra_expected)
    if removed:
        print("stale detail dirs removed: %d" % removed)

    n = 0
    for prod in PS.STOCK:
        for lang in LANGS:
            B.write_file(B.file_path(lang, detail_path(prod)), build_detail(lang, prod))
            n += 1
    print("detail pages generated: %d (%d products x %d langs)"
          % (n, len(PS.STOCK), len(LANGS)))

    urls = build_sitemap()
    print("sitemap urls: %d" % urls)

    enhanced = enhance_detail_files()
    print("detail pages enhanced: %d" % enhanced)

    rep = validate(copied)
    ok = True
    for k, v in rep.items():
        if isinstance(v, list):
            print("%s: %d %s" % (k, len(v), v[:5] if v else ""))
            ok = ok and not v
        else:
            print("%s: %s" % (k, v))
    print("SELF-CHECK %s" % ("OK" if ok and not missing_imgs else "FAILED"))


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
