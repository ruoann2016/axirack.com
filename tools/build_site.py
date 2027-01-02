# -*- coding: utf-8 -*-
"""
Build script for the Axirack static site.
Generates pure-static HTML (en/ru/fa), sitemap.xml, robots.txt, og placeholder image.
Run:  python tools/build_site.py     (from website/ directory)

Safety: this script has no argument parser.  "--help" / "-h" only print this
docstring, they never start a build.  Use tools/rebuild.py for the full chain.
"""
import json
import math
import os
import posixpath
import re
import struct
import sys
import zlib
from datetime import date
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import site_content as C
import product_stock as PS
import html as _html


def esc(text):
    """HTML-escape dynamic (crawled) text for element/attribute context."""
    return _html.escape(str(text), quote=True)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")

LANGS = C.LANGS
BASE = C.BASE_URL
TODAY = date.today().isoformat()


# ---------------------------------------------------------------- helpers
def file_path(lang, path):
    """Site-relative file path for a langless page path."""
    return ("" if lang == "en" else lang + "/") + path + "index.html"


def href(lang, cur_path, tgt_path):
    """Relative link from page (lang, cur_path) to page (lang, tgt_path)."""
    cur_dir = posixpath.dirname(file_path(lang, cur_path))
    rel = posixpath.relpath(file_path(lang, tgt_path), cur_dir) if cur_dir else file_path(lang, tgt_path)
    return rel


def lang_href(cur_lang, path, target_lang):
    """Relative link from the CURRENT page to the same page in another language."""
    cur_dir = posixpath.dirname(file_path(cur_lang, path))
    rel = posixpath.relpath(file_path(target_lang, path), cur_dir) if cur_dir else file_path(target_lang, path)
    return rel


def asset(lang, cur_path, target):
    """Relative link to a static asset, e.g. assets/css/style.css."""
    cur_dir = posixpath.dirname(file_path(lang, cur_path))
    return posixpath.relpath(target, cur_dir) if cur_dir else target


def abs_url(lang, path):
    return BASE + "/" + ("" if lang == "en" else lang + "/") + path


def wa_link(text=None):
    t = C.UI["en"]["wa_greet"] if text is None else text
    return "https://wa.me/" + C.WA_NUMBER + "?text=" + quote(t)


def _esc(text):
    """Escape a string for an HTML element body (title, headings)."""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def _esc_attr(text):
    """Escape a string for an HTML attribute value (meta content, og, twitter).

    Product names regularly carry a raw quote — a 2.5" drive, a 19" rack unit.
    Unescaped it terminates content="" and the search engine only ever reads
    the fragment in front of the quote."""
    return _esc(text).replace('"', "&quot;").replace("'", "&#39;")


def norm_tdk(text):
    """Neutralize 24h-promise wording until client confirmation."""
    if C.PROMISE_24H:
        return text
    for old, new in sorted(C.TDK_24H_REPLACEMENTS, key=lambda x: -len(x[0])):
        text = text.replace(old, new)
    return text


def tdk(lang, path):
    title, desc = C.TDK[path][lang]
    title = norm_tdk(title)
    desc = norm_tdk(desc)
    if len(desc) < DESC_MIN:
        # short hub/category descriptions get topped up with the localized filler
        pad = C.UI[lang].get("tdk_pad", "")
        if pad:
            desc = _clip_words(_squash(desc + " " + pad), DESC_MAX)
    return title, desc


# ---------------------------------------------------------------- detail-page TDK
# v11: every product detail page gets
#   title       = "<model> <key spec> — Axirack", hard-capped at 60 characters
#   description = localized lead + category + value proposition, clipped into the
#                 140-160 character band, unique inside its category
# The three builders (build_products / build_jmsd / build_v8) all call
# detail_seo() so the rules stay in one place.
TITLE_MAX = 60
DESC_MIN = 140
DESC_MAX = 160
TITLE_SUFFIX = " — Axirack"


def _squash(text):
    """Collapse whitespace runs into single spaces."""
    return " ".join(str(text or "").split())


def _clip_words(text, limit):
    """Cut text to at most `limit` characters, on a word boundary."""
    text = _squash(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if text[limit] == " ":
        # the limit falls exactly on a word boundary — keep the whole word
        return cut.rstrip()
    sp = cut.rfind(" ")
    if sp > 0:
        cut = cut[:sp]
    return cut.rstrip(" ,;:.—-–/|")


def _lead_base(prod, budget):
    """Shortest reliable identifier for a product.

    Prefer the SKU label (usually "BRAND MODEL"), fall back to brand + model,
    and only then to the head of the marketing title (trimmed so that room is
    left for the key spec tokens that follow it)."""
    title = _squash(prod.get("title"))
    sku = _squash(prod.get("sku_label"))
    brand = _squash(prod.get("brand"))
    model = _squash(prod.get("model"))
    if sku and len(sku) <= 30 and sku.lower() != title.lower():
        return sku
    base = " ".join(x for x in (brand, model) if x)
    if base:
        return base
    return _clip_words(title, max(14, budget - 10))


def _spec_tokens(prod, base):
    """Tokens that follow `base` in the source title."""
    toks = _squash(prod.get("title")).split()
    low = [t.lower() for t in toks]
    bl = _squash(base).lower().split()
    start = len(bl)
    for i in range(len(low) - len(bl) + 1):
        if low[i:i + len(bl)] == bl:
            start = i + len(bl)
            break
    return toks[start:]


def _extend(lead, tokens, budget):
    """Append tokens to the lead while it still fits the character budget."""
    for t in tokens:
        cand = lead + " " + t
        if len(cand) <= budget:
            lead = cand
        else:
            break
    return lead


_STOP = {"for", "and", "with", "in", "of", "the", "to", "a", "an", "or",
         "on", "at", "by", "from", "per", "also", "for"}


def _strip_stop(text):
    """Drop dangling function words left over by a hard cut."""
    words = text.split()
    while len(words) > 1 and words[-1].lower().strip(",.;:") in _STOP:
        words.pop()
    return " ".join(words)


def _file_words(prod):
    """Words from the source file name — the last resort to split two listings
    that carry identical titles, specs and images (same product, two URLs)."""
    fn = _squash(prod.get("file") or "").replace(".html", "")
    return [t for t in fn.replace("-", " ").split() if t and not t.isdigit()]


# Marketing filler that a buyer never needs in a title: it only makes the
# listing look like a marketplace ad instead of a hardware catalogue.
_FLUFF_WORDS = {"good", "price", "prices", "used", "new", "original", "sale",
                "best", "cheap", "cheapest", "wholesale", "quality", "high",
                "low", "free", "hot", "top", "super", "genuine", "stock",
                "ready", "for", "a", "an", "the", "and", "with", "in", "of",
                "to", "server", "system", "pc", "supply", "supplies", "type",
                "performance", "double", "single", "brand", "custom",
                "special", "big", "biggest", "fast", "real", "full"}


def _split_words(prod, members):
    """File-name words that only this listing has, best ones first.

    Identifier-like words (R540, 8SFF, ME5084, NF8480M5) come first: they tell
    the buyer what the machine actually is. Marketing filler such as
    "good price" or "used" is dropped so it never leaks into the title."""
    sibs = set()
    for q in members:
        if q is not prod:
            sibs.update(w.lower() for w in _file_words(q))
    extra = [w for w in _file_words(prod) if w.lower() not in sibs]
    ident = [w for w in extra if any(ch.isdigit() for ch in w)]
    other = [w for w in extra
             if w not in ident and w.lower() not in _FLUFF_WORDS]
    return ident + other


def _lead_for(prod, budget):
    """The short label used at the head of the title and the description.

    "<brand/model> <key spec>" — the numbered tokens that follow the model in the
    source title (capacity, speed, CPU model) are what separates one SKU from
    another, so they win over generic marketing words such as "Rack Server"
    when the character budget runs out."""
    base = _lead_base(prod, budget)
    rest = _spec_tokens(prod, base)
    ident = [t for t in rest if any(ch.isdigit() for ch in t)]
    generic = [t for t in rest if t not in ident]
    lead = base
    for t in ident[:3]:
        if len(lead) + 1 + len(t) <= budget:
            lead += " " + t
        else:
            break
    for t in generic[:2]:
        if len(lead) + 1 + len(t) <= budget:
            lead += " " + t
        else:
            break
    return _strip_stop(_clip_words(lead, budget))


def _page_title(lead, kw):
    """Assemble the final page title from the lead and the category keyword."""
    return lead + " — " + kw + TITLE_SUFFIX if kw else lead + TITLE_SUFFIX


def _fit_desc(text, lang):
    """Clip a description into the DESC_MIN..DESC_MAX band, preferring clause ends."""
    d = _squash(text)
    if len(d) > DESC_MAX:
        cut = d[:DESC_MAX]
        done = False
        for sep in (". ", "; ", ", "):
            i = cut.rfind(sep)
            if i >= DESC_MIN - 1:
                d = cut[:i].rstrip()
                done = True
                break
        if not done:
            d = _strip_stop(_clip_words(d, DESC_MAX))
    if len(d) < DESC_MIN:
        pad = C.UI[lang].get("tdk_pad", "")
        if pad:
            d = _clip_words(d + " " + pad, DESC_MAX)
    return d


_TDK_MARKER = {}

# (lang, category) -> {lowercase title: slug}
# Titles already published for that pair, used to keep the three builders
# (product / jmsd / v8) from shipping the same title twice in one category.
_TDK_SEEN = {}


def detail_seo_batch(lang, prods, cat):
    """Build {slug: (title, description)} for every product of one category.

    Titles are unique inside the category: when two catalog entries carry the
    same model and the same specs (the same product listed under two source
    URLs), the second one is separated with a marker instead of being left as an
    exact copy of the first."""
    kw = C.CAT_KW.get(cat["slug"], {}).get(lang, "")
    cat_name = cat["name"][lang]
    budget = TITLE_MAX - len(TITLE_SUFFIX) - len(kw) - 3
    leads = {}
    for p in prods:
        leads[p["slug"]] = _lead_for(p, budget)

    groups = {}
    for p in prods:
        # Group case-insensitively: "Intel Xeon Cpu" and "Intel Xeon CPU" are
        # the same title for a search engine, so they have to be split exactly
        # like two entries that share an identical lead.
        groups.setdefault(leads[p["slug"]].lower(), []).append(p)
    # one counter per language+category, shared by every stock list, so the
    # listing numbers never repeat across the builders either
    mkey = (lang, cat["slug"])
    counter = _TDK_MARKER.get(mkey, 1)
    for members in groups.values():
        if len(members) < 2:
            continue
        lead = leads[members[0]["slug"]]
        for i, p in enumerate(members):
            if not i:
                continue                      # the first entry keeps the plain lead
            # try to split them with real words first
            cand = _extend(lead, _split_words(p, members), budget)
            if cand == lead:
                # nothing distinguishing left: shorten the lead and number the listing
                counter += 1
                marker = " (%d)" % counter
                cand = _clip_words(lead, budget - len(marker)).rstrip() + marker
            leads[p["slug"]] = cand
    _TDK_MARKER[mkey] = counter

    # Cross-builder safety net: two stock lists can publish the same model into
    # the same category and the per-pool pass above cannot see the other list.
    # The registry keeps the title that shipped first and numbers the later one.
    seen = _TDK_SEEN.setdefault(mkey, {})
    for p in prods:
        slug = p["slug"]
        lead = leads[slug]
        if _page_title(lead, kw).lower() in seen:
            counter += 1
            marker = " (%d)" % counter
            cand = _clip_words(lead, budget - len(marker)).rstrip() + marker
            while _page_title(cand, kw).lower() in seen:
                counter += 1
                marker = " (%d)" % counter
                cand = _clip_words(lead, budget - len(marker)).rstrip() + marker
            leads[slug] = cand
    for p in prods:
        seen[_page_title(leads[p["slug"]], kw).lower()] = p["slug"]
    _TDK_MARKER[mkey] = counter

    out = {}
    for p in prods:
        lead = leads[p["slug"]]
        title = _page_title(lead, kw)
        desc = C.DETAIL_DESC_TPL[lang].format(lead=lead, cat=cat_name)
        out[p["slug"]] = (title, _fit_desc(desc, lang))
    return out


_TDK_BATCH = {}


def detail_seo(lang, prod, cat, pool=None):
    """(title, description) for one product detail page.

    The batch is cached per pool: each builder owns one stock list per category,
    and the uniqueness pass has to see the whole list it belongs to."""
    if pool:
        key = (lang, cat["slug"], id(pool))
    else:
        # no list to work with: keep one stable cache entry per product so the
        # title is never numbered twice
        key = (lang, cat["slug"], "solo", prod["slug"])
    cached = _TDK_BATCH.get(key)
    if cached is None:
        cached = (detail_seo_batch(lang, pool if pool else [prod], cat), pool)
        _TDK_BATCH[key] = cached          # keep the pool alive so its id stays unique
    batch = cached[0]
    got = batch.get(prod["slug"])
    if got is None:
        # the product belongs to another stock list of the same category
        fkey = (lang, cat["slug"], "solo", prod["slug"])
        cached = _TDK_BATCH.get(fkey)
        if cached is None:
            cached = (detail_seo_batch(lang, [prod], cat), None)
            _TDK_BATCH[fkey] = cached
        got = cached[0].get(prod["slug"])
    return got


def fit_page_tdk(lang, title, desc):
    """Cap a hub / category title at 60 characters and its description at 160."""
    t = _squash(title)
    if len(t) > TITLE_MAX:
        t = _strip_stop(_clip_words(t, TITLE_MAX))
    return t, _fit_desc(desc, lang)



def svg_icon(name, cls="ico"):
    return ('<svg class="%s" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>'
            % (cls, C.ICONS[name]))


def ld(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- JSON-LD blocks
ORG_LD = ld({
    "@context": "https://schema.org", "@type": "Organization",
    "name": C.SITE_NAME, "url": BASE + "/", "logo": BASE + "/assets/og/og-cover.png",
    "description": "Beijing-based B2B IT hardware distributor and exporter: 1G-100G optical transceivers, DAC/AOC cables, enterprise and fiber switches, NGFW, load balancers, servers, GPU, storage, tape libraries, server parts, PCs and surveillance equipment.",
    "email": C.EMAIL,
    "address": {"@type": "PostalAddress", "addressLocality": "Beijing", "addressCountry": "CN"},
    "contactPoint": [{"@type": "ContactPoint", "contactType": "sales", "name": C.CONTACT_PERSON,
                      "email": C.EMAIL, "telephone": C.WA_TEL,
                      "availableLanguage": ["English", "Russian", "Persian", "Chinese"],
                      "contactOption": [
                          {"@type": "ContactPoint", "contactType": "customer support",
                           "name": "WeChat", "telephone": C.WEECHAT_ID,
                           "url": "https://axirack.com/contact/"},
                          {"@type": "ContactPoint", "contactType": "customer support",
                           "name": "Telegram", "telephone": C.TELEGRAM_DISPLAY,
                           "url": C.TELEGRAM_LINK},
                          {"@type": "ContactPoint", "contactType": "customer support",
                           "name": "WhatsApp", "telephone": C.WA_DISPLAY,
                           "url": "https://wa.me/" + C.WA_NUMBER}]}],
    "sameAs": [C.TELEGRAM_LINK, "https://wa.me/" + C.WA_NUMBER],
    "areaServed": ["Russia", "Iran", "Middle East", "Southeast Asia", "Global"],
    "knowsLanguage": ["en", "ru", "fa", "zh"],
})

WEBSITE_LD = ld({
    "@context": "https://schema.org", "@type": "WebSite",
    "name": C.SITE_NAME, "url": BASE + "/", "inLanguage": ["en", "ru", "fa"],
    # v15: on-site search exists (/search/), so the Google sitelinks
    # searchbox becomes eligible again.
    "potentialAction": {
        "@type": "SearchAction",
        "target": {
            "@type": "EntryPoint",
            "urlTemplate": "https://axirack.com/search/?q={search_term_string}"
        },
        "query-input": "required name=search_term_string"
    },
})


def itemlist_ld(lang, cat):
    url = abs_url(lang, "products/" + cat["slug"] + "/")
    items = []
    for i, prod in enumerate(cat["products"], 1):
        items.append({"@type": "ListItem", "position": i,
                      "url": url + "#p%d" % i, "name": prod["model"]})
    return ld({"@context": "https://schema.org", "@type": "ItemList",
               "name": cat["name"]["en"], "numberOfItems": len(items),
               "itemListElement": items})


def breadcrumb_ld(lang, path, crumbs):
    elems = []
    for i, (label, url) in enumerate(crumbs, 1):
        el = {"@type": "ListItem", "position": i, "name": label}
        if url:
            el["item"] = url
        elems.append(el)
    return ld({"@context": "https://schema.org", "@type": "BreadcrumbList",
               "itemListElement": elems})


def faq_ld(faq_pairs):
    return ld({"@context": "https://schema.org", "@type": "FAQPage",
               "mainEntity": [{"@type": "Question", "name": q,
                               "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq_pairs]})


# ---------------------------------------------------------------- page chrome
def crumbs_for(lang, path):
    """Visible breadcrumb list: [(label, absolute_url_or_None)] + JSON-LD ready."""
    t = C.UI[lang]
    bc = [(t["bc_home"], abs_url(lang, ""))]
    parts = path.strip("/").split("/") if path else []
    if parts[0:1] == ["products"]:
        bc.append((t["bc_products"], abs_url(lang, "products/")))
        rest = parts[1:]
        if rest:
            cat = C.CAT_BY_SLUG[rest[0]]
            if len(rest) == 1:
                bc.append((cat["name"][lang], None))
            elif len(rest) >= 3 and rest[1] == "page":
                # a paginated category page: category -> "page N of M"
                bc.append((cat["name"][lang], abs_url(lang, "products/%s/" % rest[0])))
                bc.append((C.UI[lang]["page_of"].format(n=rest[2],
                                                        total=category_page_total(lang, rest[0])), None))
    elif parts[0:1] == ["solutions"]:
        bc.append((t["bc_solutions"], abs_url(lang, "solutions/")))
        rest = parts[1:]
        if rest:
            sol = C.SOL_BY_SLUG[rest[0]]
            if len(rest) == 1:
                bc.append((sol["name"][lang], None))
    elif parts[0:1] == ["about"]:
        bc.append((t["nav_about"], None))
    elif parts[0:1] == ["blog"]:
        bc.append((t["nav_blog"], None))
    elif parts[0:1] == ["contact"]:
        bc.append((t["nav_contact"], None))
    return bc


def bc_html(lang, path):
    crumbs = crumbs_for(lang, path)
    items = []
    for i, (label, url) in enumerate(crumbs):
        last = i == len(crumbs) - 1
        if url and not last:
            items.append('<li><a href="%s">%s</a></li>' % (url, label))
        else:
            items.append('<li aria-current="page">%s</li>' % label)
    return ('<nav class="breadcrumb" aria-label="Breadcrumb"><ol>%s</ol></nav>'
            % "".join(items))


def head(lang, path, extra_ld="", title=None, desc=None, extra_head=""):
    if title is None:
        title, desc = tdk(lang, path)
    else:
        title, desc = norm_tdk(title), norm_tdk(desc)
    t = C.UI[lang]
    og_img = BASE + "/assets/og/og-cover.png"
    alt = ""
    for l in LANGS:
        alt += '<link rel="alternate" hreflang="%s" href="%s">' % (l, abs_url(l, path))
    alt += '<link rel="alternate" hreflang="x-default" href="%s">' % abs_url("en", path)
    canonical = '<link rel="canonical" href="%s">' % abs_url(lang, path)
    css = asset(lang, path, "assets/css/style.css")
    js = asset(lang, path, "assets/js/main.js")
    favicon = asset(lang, path, "assets/favicon.svg")
    apple_icon = asset(lang, path, "assets/apple-touch-icon.png")
    # the manifest lives at the site root, so it is referenced by absolute URL:
    # a relative "manifest.webmanifest" would resolve to /ru/... on a
    # localised page and 404.
    manifest_url = BASE + "/manifest.webmanifest"
    # A product title may carry a raw quote ("2.5" disk"). Written unescaped it
    # closes the content="" attribute early, so the search engine only reads a
    # truncated description — the same short prefix in every language.
    title_txt = _esc(title)
    title_attr = _esc_attr(title)
    desc_attr = _esc_attr(desc)
    return (('<!DOCTYPE html>\n<html lang="{hl}" dir="{dir}">\n<head>\n'
             '<meta charset="utf-8">\n'
             '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
             '<title>{title_txt}</title>\n'
             '<meta name="description" content="{desc_attr}">\n'
             '{canonical}\n{alt}\n'
             '<link rel="icon" type="image/svg+xml" href="{favicon}">\n'
             '<link rel="apple-touch-icon" sizes="180x180" href="{apple_icon}">\n'
             '<link rel="manifest" href="{manifest_url}">\n'
             '<meta name="theme-color" content="{theme}">\n'
             '<meta property="og:type" content="website">\n'
             '<meta property="og:site_name" content="{site}">\n'
             '<meta property="og:title" content="{title_attr}">\n'
             '<meta property="og:description" content="{desc_attr}">\n'
             '<meta property="og:url" content="{ourl}">\n'
             '<meta property="og:locale" content="{loc}">\n'
             '<meta property="og:image" content="{ogimg}">\n'
             '<meta name="twitter:card" content="summary_large_image">\n'
             '<meta name="twitter:title" content="{title_attr}">\n'
             '<meta name="twitter:description" content="{desc_attr}">\n'
             '<meta name="twitter:image" content="{ogimg}">\n'
             '<link rel="stylesheet" href="{css}">\n'
             '{extra_head}'
             '<script type="application/ld+json">{org}</script>\n'
             '{extra_ld}\n'
             '{website_ld}'
             '</head>\n').format(
        hl=t["html_lang"], dir=("rtl" if lang == "fa" else "ltr"),
        title_txt=title_txt, title_attr=title_attr, desc_attr=desc_attr,
        canonical=canonical, alt=alt,
        favicon=favicon, apple_icon=apple_icon, manifest_url=manifest_url,
        theme=THEME_COLOR,
        site=C.SITE_NAME, ourl=abs_url(lang, path), loc=t["og_locale"],
        ogimg=og_img, css=css, org=ORG_LD, extra_ld=extra_ld, extra_head=extra_head,
        website_ld='<script type="application/ld+json">%s</script>\n' % WEBSITE_LD if path == "" else ""))


# v15: header search entry — a plain GET form pointing at the per-language
# /search/ page (results are rendered client-side by assets/js/search.js).
# A form (not a link) keeps the site usable with JS disabled: submitting
# simply lands on /search/?q=… . Placeholders/aria labels per language;
# the /search/ page input reuses SEARCH_PH so the wording never drifts.
SEARCH_PH = {"en": "Search products…", "ru": "Поиск товаров…", "fa": "جستجوی محصولات…"}
SEARCH_ARIA = {"en": "Search", "ru": "Поиск", "fa": "جستجو"}
SEARCH_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
               'stroke-width="2" stroke-linecap="round" aria-hidden="true">'
               '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg>')


def header(lang, path):
    t = C.UI[lang]
    home = href(lang, path, "")
    prod = href(lang, path, "products/")
    sol = href(lang, path, "solutions/")
    about = href(lang, path, "about/")
    blog = href(lang, path, "blog/")
    contact = href(lang, path, "contact/")
    net_group = C.NET_GROUP
    comp_group = C.COMP_GROUP
    lis = []
    for slug in net_group:
        lis.append('<li><a href="%s">%s</a></li>' % (href(lang, path, "products/" + slug + "/"), C.CAT_BY_SLUG[slug]["name"][lang]))
    sub_net = "".join(lis)
    lis = []
    for slug in comp_group:
        lis.append('<li><a href="%s">%s</a></li>' % (href(lang, path, "products/" + slug + "/"), C.CAT_BY_SLUG[slug]["name"][lang]))
    sub_comp = "".join(lis)
    lis = []
    for s in C.SOLUTIONS:
        lis.append('<li><a href="%s">%s</a></li>' % (href(lang, path, "solutions/" + s["slug"] + "/"), s["name"][lang]))
    sub_sol = "".join(lis)
    lang_links = []
    for l in LANGS:
        cls = ' class="active"' if l == lang else ""
        lang_links.append('<a%s href="%s" lang="%s" hreflang="%s">%s</a>'
                          % (cls, lang_href(lang, path, l), l, l, C.LANG_NAMES.get(l, l.upper())))
    lang_switch = "".join(lang_links)
    # v15 search entry: relative action survives any nesting depth
    # (/ru/products/servers/sale-…/ → /ru/search/?q=…)
    search_action = href(lang, path, "search/")
    if search_action.endswith("index.html"):
        search_action = search_action[:-len("index.html")]
    logo_svg = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
                '<path d="M12 2l2.6 6.3L21 9.4l-5 4.4 1.6 6.6L12 16.9 6.4 20.4 8 13.8 3 9.4l6.4-1.1z"/></svg>')
    return ((
        '<header class="site-header">\n'
        '<div class="topbar"><div class="container topbar-in">'
        '<a class="tb-item" href="mailto:{email}">{email}</a>'
        '<a class="tb-item tb-tg" href="{tg}" target="_blank" rel="noopener">Telegram <span dir="ltr">{tgdisp}</span></a>'
        '<button type="button" class="tb-item tb-wechat" data-copy-wechat data-wechat-id="{wechat}" '
        'data-copied-text="{copied}">{wc_label} <span dir="ltr">{wechat}</span></button>'
        '<span class="tb-note">{note}</span>'
        '</div></div>\n'
        '<div class="container header-in">'
        '<button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="Menu">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>'
        '</button>'
        '<a class="logo" href="{home}">{logo}<span><b>Axirack</b></span></a>'
        '<nav id="site-nav" class="site-nav" aria-label="Main">'
        '<ul class="nav-list">'
        '<li class="has-sub"><a href="{prod}">{nav_products} <span class="caret" aria-hidden="true">▾</span></a>'
        '<div class="sub sub-2col"><div><p class="sub-h">{gnet}</p><ul>{sub_net}</ul></div>'
        '<div><p class="sub-h">{gcomp}</p><ul>{sub_comp}</ul></div></div></li>'
        '<li class="has-sub"><a href="{sol}">{nav_solutions} <span class="caret" aria-hidden="true">▾</span></a>'
        '<div class="sub"><ul>{sub_sol}</ul></div></li>'
        '<li><a href="{about}">{nav_about}</a></li>'
        '<li><a href="{blog}">{nav_blog}</a></li>'
        '</ul></nav>'
        '<div class="header-cta">'
        '<form class="hdr-search" role="search" action="{search_action}" method="get">'
        '<input type="search" name="q" placeholder="{search_ph}" aria-label="{search_aria}" autocomplete="off">'
        '<button type="submit" aria-label="{search_aria}">{search_icon}</button>'
        '</form>'
        '<nav class="lang-switch" aria-label="Language">{lang_switch}</nav>'
        '<a class="btn btn-accent btn-sm" href="{contact}">{nav_contact}</a>'
        '</div>'
        '</div>\n</header>\n'
    )).format(email=C.EMAIL, wa=wa_link(), wadisp=C.WA_DISPLAY, note=t["topbar_note"],
              tg=C.TELEGRAM_LINK, tgdisp=C.TELEGRAM_DISPLAY, wechat=C.WEECHAT_ID,
              wc_label=t["wechat_label"], copied=t["wechat_copied"],
              home=home, logo=logo_svg, prod=prod, sol=sol, about=about, blog=blog,
              contact=contact, nav_products=t["nav_products"], nav_solutions=t["nav_solutions"],
              nav_about=t["nav_about"], nav_blog=t["nav_blog"], nav_contact=t["nav_contact"],
              gnet=t["group_net"], gcomp=t["group_comp"], sub_net=sub_net, sub_comp=sub_comp,
              sub_sol=sub_sol, lang_switch=lang_switch,
              search_action=search_action, search_ph=SEARCH_PH[lang],
              search_aria=SEARCH_ARIA[lang], search_icon=SEARCH_ICON)


# Trust / buyer-information pages generated by tools/build_trust_pages.py.
# Labels live here so site_content.py's SEO/GEO sections stay untouched.
TRUST_PAGES = (
    ("faq/", {"en": "FAQ", "ru": "Вопросы и ответы", "fa": "پرسش‌های متداول"}),
    ("certifications/", {"en": "Certifications", "ru": "Сертификация", "fa": "گواهینامه‌ها"}),
    ("quality-control/", {"en": "Quality Control", "ru": "Контроль качества", "fa": "کنترل کیفیت"}),
    ("shipping/", {"en": "Shipping", "ru": "Доставка", "fa": "حمل و نقل"}),
    ("warranty/", {"en": "Warranty", "ru": "Гарантия", "fa": "گارانتی"}),
    ("privacy-policy/", {"en": "Privacy Policy", "ru": "Политика конфиденциальности",
                         "fa": "سیاست حفظ حریم خصوصی"}),
)
TRUST_H = {"en": "Buyer Information", "ru": "Информация для покупателей",
           "fa": "اطلاعات برای خریداران"}


def footer(lang, path):
    t = C.UI[lang]
    p_links = "".join('<li><a href="%s">%s</a></li>' % (href(lang, path, "products/" + c["slug"] + "/"), c["name"][lang]) for c in C.CATS)
    c_links = ('<li><a href="%s">%s</a></li>'
               '<li><a href="%s">%s</a></li>'
               '<li><a href="%s">%s</a></li>'
               '<li><a href="%s">%s</a></li>') % (
        href(lang, path, "about/"), t["nav_about"],
        href(lang, path, "solutions/"), t["nav_solutions"],
        href(lang, path, "blog/"), t["nav_blog"],
        href(lang, path, "contact/"), t["nav_contact"])
    trust_links = "".join('<li><a href="%s">%s</a></li>'
                          % (href(lang, path, slug), label[lang])
                          for slug, label in TRUST_PAGES)
    lang_links = "".join('<a href="%s" lang="%s">%s</a>'
                          % (lang_href(lang, path, l), l, C.LANG_NAMES.get(l, l.upper()))
                          for l in LANGS)
    return ((
        '<footer class="site-footer">\n<div class="container footer-grid">\n'
        '<div class="f-col f-brand"><p class="f-name">Axirack</p>'
        '<p class="f-addr">Beijing, China</p>'
        '<p class="f-nap"><a href="mailto:{email}">{email}</a><br>'
        '<button type="button" class="wb-copy" data-copy-wechat data-wechat-id="{wechat}" '
        'data-copied-text="{copied}">'
        '{wc_label} <span dir="ltr">{wechat}</span></button><br>'
        '<a href="{tg}" target="_blank" rel="noopener">Telegram <span dir="ltr">{tgdisp}</span></a><br>'
        '<a class="f-wa" href="{wa}" target="_blank" rel="noopener">WhatsApp <span dir="ltr">{wadisp}</span></a></p>'
        '<p class="f-note">{note}</p></div>\n'
        '<div class="f-col"><h3>{h_products}</h3><ul>{p_links}</ul></div>\n'
        '<div class="f-col"><h3>{h_company}</h3><ul>{c_links}</ul>'
        '<h3 class="f-subh">{h_trust}</h3><ul>{trust_links}</ul></div>\n'
        '<div class="f-col"><h3>{h_contact}</h3>'
        '<p class="f-person">{person}<br><span>{role}</span></p>'
        '<ul class="f-langs"><li>{lang_links}</li></ul></div>\n'
        '</div>\n'
        '<div class="footer-bottom"><div class="container">'
        '<p>© <span class="year">2025</span> Axirack. {copyright}</p>'
        '</div></div>\n</footer>\n'
    )).format(email=C.EMAIL, wa=wa_link(), wadisp=C.WA_DISPLAY, note=t["topbar_note"],
              tg=C.TELEGRAM_LINK, tgdisp=C.TELEGRAM_DISPLAY, wechat=C.WEECHAT_ID,
              wc_label=t["wechat_label"], copied=t["wechat_copied"],
              h_products=t["footer_h_products"], h_company=t["footer_h_company"],
              h_contact=t["footer_h_contact"], p_links=p_links, c_links=c_links,
              h_trust=TRUST_H[lang], trust_links=trust_links,
              person=C.CONTACT_PERSON, role=t["contact_role"], lang_links=lang_links,
              copyright=t["copyright"])


def rfq_form(lang, form_id):
    """RFQ form: name / email / WhatsApp-mobile (required) + models / qty / message (optional).

    v11: the "company" and "country" fields were removed — they only added friction
    for buyers. The country <select> and its C.COUNTRIES option list are gone with them.
    """
    t = C.UI[lang]
    tpl = t["wa_text_tpl"].replace("\n", "\\n")
    return ((
        '<form class="rfq-form" id="{fid}" data-email="{email}" data-watext="{tpl}">\n'
        '<input type="text" name="website" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true">\n'
        '<div class="form-grid">\n'
        '<div class="field"><label for="{fid}-name">{f_name} <span class="req">*</span></label>'
        '<input id="{fid}-name" name="name" type="text" required autocomplete="name"></div>\n'
        '<div class="field"><label for="{fid}-email">{f_email} <span class="req">*</span></label>'
        '<input id="{fid}-email" name="email" type="email" required autocomplete="email"></div>\n'
        '</div>\n'
        '<div class="field"><label for="{fid}-phone">{f_phone} <span class="req">*</span></label>'
        '<input id="{fid}-phone" name="phone" type="text" required autocomplete="tel" placeholder="{p_ph}"></div>\n'
        '<div class="form-grid">\n'
        '<div class="field"><label for="{fid}-models">{f_models} <span class="opt">{f_opt}</span></label>'
        '<input id="{fid}-models" name="models" type="text" placeholder="{m_ph}"></div>\n'
        '<div class="field"><label for="{fid}-qty">{f_qty} <span class="opt">{f_opt}</span></label>'
        '<input id="{fid}-qty" name="qty" type="number" min="1" placeholder="{q_ph}"></div>\n'
        '</div>\n'
        '<div class="field"><label for="{fid}-msg">{f_msg} <span class="opt">{f_opt}</span></label>'
        '<textarea id="{fid}-msg" name="message" rows="4" placeholder="{msg_ph}"></textarea></div>\n'
        '<label class="privacy"><input type="checkbox" name="privacy" required> {privacy}</label>\n'
        '<button class="btn btn-accent btn-block" type="submit">{submit}</button>\n'
        '<p class="form-alt">{f_alt} — <a href="{wa}" target="_blank" rel="noopener">WhatsApp</a>'
        ' · <a href="{tg}" target="_blank" rel="noopener">Telegram</a></p>\n'
        '<div class="form-success" hidden>\n'
        '<h3>{suc_t}</h3><p>{suc_b}</p>\n'
        '<a class="btn btn-wa" data-wa-fallback href="#">WhatsApp</a>\n'
        '<a class="btn btn-tg" data-tg-fallback href="{tg}" target="_blank" rel="noopener">Telegram</a>\n'
        '</div>\n'
        '</form>\n'
    )).format(fid=form_id, email=C.EMAIL, tpl=tpl,
              f_name=t["f_name"], f_email=t["f_email"], f_phone=t["f_phone"],
              p_ph=t["f_phone_ph"],
              f_models=t["f_models"], m_ph=t["f_models_ph"], f_qty=t["f_qty"],
              q_ph=t["f_qty_ph"], f_msg=t["f_msg"], msg_ph=t["f_msg_ph"],
              f_opt=t["f_opt"], privacy=t["f_privacy"], submit=t["f_submit"],
              f_alt=t["f_alt"], wa=wa_link(), tg=C.TELEGRAM_LINK,
              suc_t=t["f_success_t"], suc_b=t["f_success_b"].format(email=C.EMAIL))


def quote_modal(lang):
    t = C.UI[lang]
    return ((
        '<div id="quote-modal" class="modal" hidden role="dialog" aria-modal="true" aria-labelledby="qm-title">\n'
        '<div class="modal-box">\n'
        '<button class="modal-x" type="button" data-close aria-label="Close">&times;</button>\n'
        '<h2 id="qm-title">{mh}</h2><p class="modal-sub">{ms}</p>\n'
        '{form}\n'
        '</div>\n</div>\n'
    )).format(mh=t["modal_h"], ms=t["modal_sub"], form=rfq_form(lang, "quote-form"))


def contact_rows(lang):
    """Shared contact rows — email, WeChat (copy-to-clipboard), Telegram, WhatsApp.

    WeChat + Telegram are the primary channels since v11; WhatsApp stays as the
    secondary fallback for buyers who prefer it.
    """
    t = C.UI[lang]
    return (
        '<li><a href="mailto:%s">%s</a></li>'
        '<li class="cw-wechat"><button type="button" class="wb-copy" data-copy-wechat '
        'data-wechat-id="%s" data-copied-text="%s">%s <span dir="ltr">%s</span></button><span class="wb-hint">%s</span></li>'
        '<li><a href="%s" target="_blank" rel="noopener">Telegram <span dir="ltr">%s</span></a></li>'
        '<li class="cw-wa"><a href="%s" target="_blank" rel="noopener">WhatsApp <span dir="ltr">%s</span></a></li>'
    ) % (C.EMAIL, C.EMAIL, C.WEECHAT_ID, t["wechat_copied"], t["wechat_label"],
         C.WEECHAT_ID, t["wechat_copy_hint"], C.TELEGRAM_LINK,
         C.TELEGRAM_DISPLAY, wa_link(t["wa_greet"]), C.WA_DISPLAY)


def wa_float(lang):
    """Floating contact stack (WeChat copy + Telegram + WhatsApp), bottom-right."""
    t = C.UI[lang]
    wa_svg = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
              '<path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5.1-1.3A10 10 0 1 0 12 2zm0 2a8 8 0 1 1-4.2 14.8l-.5-.3-2.6.7.7-2.5-.3-.5A8 8 0 0 1 12 4zm-3 3.5c-.3 0-.7.1-1 .5-.4.4-.9 1-.9 2 0 1.1.8 2.2.9 2.4.1.2 1.6 2.6 4 3.5 2 .8 2.4.7 2.8.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.1-1.2-.1-.1-.3-.2-.6-.3l-1.5-.7c-.2-.1-.4-.1-.5.1l-.6.8c-.1.2-.3.2-.5.1-.7-.3-1.5-.9-2.2-1.7-.5-.6-.9-1.2-1-1.4-.1-.2 0-.3.1-.4l.4-.5c.1-.2.2-.3.2-.5s-.2-.6-.3-.9l-.6-1.4c-.2-.4-.4-.4-.5-.4z"/></svg>')
    tg_svg = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
              '<path d="M21.9 4.3 18.9 19c-.2 1-.9 1.3-1.8.8l-4.7-3.5-2.3 2.2c-.3.3-.5.5-1 .5l.4-4.8L18 6.2c.4-.4-.1-.6-.6-.2L6.6 12.3 2 11c-1-.3-1-1 .2-1.4L20.9 3c.8-.3 1.5.2 1 1.3z"/></svg>')
    wc_svg = ('<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
              '<path d="M9.2 3C5 3 1.6 5.8 1.6 9.4c0 2 1.1 3.9 2.9 5.1l-.7 2.2 2.6-1.3c.9.2 1.8.4 2.8.4h.6a5.5 5.5 0 0 1-.2-1.4c0-3.4 3.2-6.2 7.2-6.2h.6C16.5 4.9 13.2 3 9.2 3zm-2.5 3.4a.9.9 0 1 1 0 1.9.9.9 0 0 1 0-1.9zm5.1 0a.9.9 0 1 1 0 1.9.9.9 0 0 1 0-1.9z"/>'
              '<path d="M22.4 14.1c0-2.9-2.7-5.3-6-5.3s-6 2.3-6 5.2 2.7 5.2 6 5.2c.7 0 1.4-.1 2-.3l1.8 1.1-.4-1.6c1.6-.9 2.6-2.4 2.6-4.3zm-8-1.9a.8.8 0 1 1 0 1.6.8.8 0 0 1 0-1.6zm4.1 0a.8.8 0 1 1 0 1.6.8.8 0 0 1 0-1.6z"/></svg>')
    return (
        '<div class="contact-float" role="group" aria-label="%s">\n'
        '<button type="button" class="float-btn wc-float" data-copy-wechat data-wechat-id="%s" '
        'data-copied-text="%s" aria-label="%s" title="%s">%s<span class="float-tip">%s <span dir="ltr">%s</span></span></button>\n'
        '<a class="float-btn tg-float" href="%s" target="_blank" rel="noopener" '
        'aria-label="%s" title="Telegram %s">%s<span class="float-tip">Telegram %s</span></a>\n'
        '<a class="float-btn wa-float" href="%s" target="_blank" rel="noopener" '
        'aria-label="%s" title="WhatsApp %s">%s<span class="float-tip">WhatsApp %s</span></a>\n'
        '</div>\n'
    ) % (t["footer_h_contact"], C.WEECHAT_ID, t["wechat_copied"],
         t["wechat_float_aria"], t["wechat_copy_hint"], wc_svg,
         t["wechat_label"], C.WEECHAT_ID,
         C.TELEGRAM_LINK, t["telegram_float_aria"], C.TELEGRAM_DISPLAY, tg_svg,
         C.TELEGRAM_DISPLAY,
         wa_link(t["wa_greet"]), t["wa_float_aria"], C.WA_DISPLAY, wa_svg, C.WA_DISPLAY)


def banner(lang, path):
    t = C.UI[lang]
    return ((
        '<section class="quote-banner"><div class="container banner-in">'
        '<p>{text}</p><a class="btn btn-invert" href="{contact}">{btn}</a>'
        '</div></section>\n'
    )).format(text=t["banner_text"], contact=href(lang, path, "contact/"), btn=t["banner_btn"])


def trust_strip(lang, count=4):
    items = []
    for title, text in C.TRUST[lang][:count]:
        items.append(('<div class="trust-item"><span class="tick" aria-hidden="true">'
                      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" '
                      'stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5 5L20 6.5"/></svg>'
                      '</span><div><h3>%s</h3><p>%s</p></div></div>') % (title, text))
    return '<div class="grid g-trust">%s</div>' % "".join(items)


def card_detail_target(cat_slug, model):
    """(cat, slug) of the representative product detail page for a brand card.

    Priority:
      1. BRAND_CARD_IMG[model] when the slug is registered in PS.PRODUCT_BY_SLUG
         (own catalog / v8-registered products);
      2. CARD_PRODUCT_IMG[model] when the card's real photo comes from a specific SKU
         (covers every v13 brand card that used to have an SVG placeholder);
      3. first real-image SKU in the same category (CARD_FIRST_SKU).
    """
    slug = C.BRAND_CARD_IMG.get(model)
    if slug:
        sp = PS.PRODUCT_BY_SLUG.get(slug)
        if sp and sp.get("local_images"):
            return sp["cat"], sp["slug"]
    cm = C.CARD_PRODUCT_IMG.get(model)
    if cm:
        return cm[2], cm[3]
    return C.CARD_FIRST_SKU.get(cat_slug)


def prod_card(lang, path, cat, prod, idx, img=None, img_alt=None):
    desc = prod["desc"][lang]
    params = "".join("<li>%s</li>" % p for p in prod["params"])
    if img:
        if img_alt:
            # category-level stock photo with a generic, meaningful alt text
            ph = ('<div class="ph has-img">'
                  '<img src="%s" alt="%s" loading="lazy" width="480" height="360"></div>'
                  % (img, esc(img_alt)))
        else:
            # real product photo (brand card top) — alt repeats the card title
            ph = ('<div class="ph has-img">'
                  '<img src="%s" alt="%s" loading="lazy" width="480" height="360"></div>'
                  % (img, esc(prod.get("model") or prod.get("title") or "")))
    else:
        ph = '<div class="ph" aria-hidden="true">%s</div>' % svg_icon(cat["icon"])
    target = card_detail_target(cat["slug"], prod["model"])
    more = ""
    if target:
        more = ('\n<a class="stock-more" href="%s">%s <span class="arr">→</span></a>'
                % (href(lang, path, "products/%s/%s/" % target),
                   PS.UI[lang]["view_details"]))
    return ((
        '<article class="prod-card card" id="p{idx}">\n'
        '{ph}\n'
        '<h3>{model}</h3>\n'
        '<ul class="params">{params}</ul>\n'
        '<p class="prod-desc">{desc}</p>\n'
        '<button class="btn btn-accent btn-block" type="button" data-quote="{model}">{gq}</button>'
        '{more}\n'
        '</article>\n'
    )).format(idx=idx, ph=ph, model=prod["model"],
              params=params, desc=desc, gq=C.UI[lang]["get_quote"], more=more)


def hot_card(lang, path, prod):
    """Homepage Hot Products card: real photo + title + category + details/quote."""
    t = C.UI[lang]
    ui = PS.UI[lang]
    cat = C.CAT_BY_SLUG[prod["cat"]]
    detail = href(lang, path, "products/%s/%s/" % (prod["cat"], prod["slug"]))
    img_src = asset(lang, path, PS.product_dir(prod["slug"]) + "/" + prod["local_images"][0])
    return ((
        '<article class="hot-card card">\n'
        '<a class="hot-img" href="{detail}" tabindex="-1" aria-hidden="true">'
        '<img src="{img}" alt="{alt}" loading="lazy" width="480" height="360"></a>\n'
        '<span class="hot-cat">{cat}</span>\n'
        '<h3><a href="{detail}">{title}</a></h3>\n'
        '<div class="hot-cta">'
        '<a class="btn btn-accent btn-sm" href="{detail}">{more}</a>'
        '<button class="btn btn-ghost btn-sm" type="button" data-quote="{sku}">{gq}</button>'
        '</div>\n'
        '</article>\n'
    )).format(detail=detail, img=img_src, alt=esc(prod["title"]),
              cat=esc(cat["name"][lang]), title=esc(prod["title"]),
              sku=esc(prod["sku_label"]), more=ui["view_details"], gq=ui["get_quote"])


def brand_card_img(lang, path, cat_slug, model):
    """Real photo URL for a brand card, or None when no matching photo exists."""
    slug = C.BRAND_CARD_IMG.get(model)
    if not slug:
        return None
    sp = PS.PRODUCT_BY_SLUG.get(slug)
    if not sp or not sp["local_images"]:
        return None
    return asset(lang, path, PS.product_dir(sp["slug"]) + "/" + sp["local_images"][0])


def cat_showcase_img(lang, path, cat_slug):
    """Real photo URL for a products-hub category card, or None."""
    slug = C.CAT_SHOWCASE_IMG.get(cat_slug)
    if slug:
        sp = PS.PRODUCT_BY_SLUG.get(slug)
        if sp and sp["local_images"]:
            return asset(lang, path, PS.product_dir(sp["slug"]) + "/" + sp["local_images"][0])
    # no crawled product photo -> category-level stock photo, if available
    stock = C.CAT_STOCK_SHOWCASE.get(cat_slug)
    if stock:
        return asset(lang, path, stock)
    return None


def stock_card(lang, path, prod):
    """Card for an official-site SKU on a category page (image + attrs + quote)."""
    t = C.UI[lang]
    ui = PS.UI[lang]
    detail = href(lang, path, "products/%s/%s/" % (prod["cat"], prod["slug"]))
    img_src = asset(lang, path, PS.product_dir(prod["slug"]) + "/" + prod["local_images"][0])
    rows = []
    if prod["brand"]:
        rows.append('<li>%s: <b>%s</b></li>' % (ui["lbl_brand"], esc(prod["brand"])))
    if prod["model"]:
        rows.append('<li>%s: <b>%s</b></li>' % (ui["lbl_model"], esc(prod["model"])))
    if prod["attrs"].get("Minimum Order Quantity"):
        rows.append('<li>%s: <b>%s</b></li>' % (ui["lbl_moq"], esc(prod["attrs"]["Minimum Order Quantity"])))
    if prod["attrs"].get("Delivery Time"):
        rows.append('<li>%s: <b>%s</b></li>' % (ui["lbl_lead"], esc(prod["attrs"]["Delivery Time"])))
    return ((
        '<article class="stock-card" data-product="{slug}">\n'
        '<a class="stock-img" href="{detail}" tabindex="-1" aria-hidden="true">'
        '<img src="{img}" alt="{alt}" loading="lazy" width="480" height="360"></a>\n'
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


def stock_section(lang, path, cat_slug):
    """'Official Stock List' section appended after the brand-level card groups."""
    stock = PS.BY_CAT.get(cat_slug) or []
    if not stock:
        return ""
    ui = PS.UI[lang]
    group_h = ""
    if cat_slug == "server-parts":
        group_h = '<h3 class="prod-group stock-group">%s</h3>' % ui["drives_group"]
    cards = "".join(stock_card(lang, path, p) for p in stock)
    return ((
        '<section class="section stock-section" id="stock">\n<div class="container">\n'
        '<h2 class="prod-group">%s</h2>\n'
        '<p class="stock-sub">%s</p>\n'
        '<p class="sku-count-line">%s</p>\n'
        '%s\n'
        '<div class="grid g-stock">%s</div>\n'
        '</div></section>\n'
    ) % (ui["stock_h"], ui["stock_sub"], ui["stock_count"].format(n=len(stock)),
         group_h, cards))


def faq_html(lang, faq_pairs):
    t = C.UI[lang]
    items = "".join('<details><summary>%s</summary><p>%s</p></details>' % (q, a) for q, a in faq_pairs)
    return '<section class="section faq"><div class="container"><h2>%s</h2>%s</div></section>\n' % (t["faq_h"], items)


# ---------------------------------------------------------------- page bodies
def body_home(lang):
    t = C.UI[lang]
    path = ""
    wa = wa_link(t["wa_greet"])
    out = ['<main id="main" class="home">\n']
    out.append((
        '<section class="hero"><div class="container">'
        '<p class="badge">%s</p>'
        '<h1>%s</h1>'
        '<p class="hero-sub">%s</p>'
        '<div class="hero-cta"><a class="btn btn-accent btn-lg" href="%s">%s</a>'
        '<a class="btn btn-wa btn-lg" href="%s" target="_blank" rel="noopener">%s</a></div>'
        '</div></section>\n'
    ) % (t["hero_badge"], t["hero_h1"], t["hero_sub"],
         href(lang, path, "contact/"), t["request_quote"], wa, t["whatsapp_us"]))
    out.append('<section class="section"><div class="container"><h2>%s</h2>%s</div></section>\n'
               % (t["trust_h"], trust_strip(lang)))
    # product lines
    cards = []
    for cat in C.CATS:
        cards.append((
            '<a class="cat-card card" href="%s">'
            '<span class="cat-ico">%s</span>'
            '<h3>%s</h3><p>%s</p><span class="more">%s <span class="arr">→</span></span></a>'
        ) % (href(lang, path, "products/" + cat["slug"] + "/"), svg_icon(cat["icon"]),
             cat["name"][lang], cat["short"][lang], t["view_products"]))
    out.append('<section class="section sec-alt"><div class="container"><h2>%s</h2><p class="sub">%s</p>'
               '<div class="grid g-lines">%s</div></div></section>\n'
               % (t["lines_h"], t["lines_sub"], "".join(cards)))
    # solutions
    cards = []
    for s in C.SOLUTIONS:
        cards.append((
            '<a class="sol-card card" href="%s"><h3>%s</h3><p>%s</p><span class="more">%s <span class="arr">→</span></span></a>'
        ) % (href(lang, path, "solutions/" + s["slug"] + "/"), s["name"][lang], s["tag"][lang], t["nav_solutions"]))
    out.append('<section class="section"><div class="container"><h2>%s</h2><p class="sub">%s</p>'
               '<div class="grid g-sol">%s</div></div></section>\n'
               % (t["solutions_h"], t["solutions_sub"], "".join(cards)))
    # hot products — real photos from the official stock catalog
    cards = []
    for slug in C.HOT_PRODUCTS:
        prod = PS.PRODUCT_BY_SLUG.get(slug)
        if prod and prod["local_images"]:
            cards.append(hot_card(lang, path, prod))
    out.append('<section class="section sec-alt"><div class="container"><h2>%s</h2><p class="sub">%s</p>'
               '<div class="grid g-hot">%s</div></div></section>\n'
               % (t["popular_h"], t["popular_sub"], "".join(cards)))
    out.append(banner(lang, path))
    out.append('</main>\n')
    return "".join(out)


def body_products_hub(lang):
    t = C.UI[lang]
    path = "products/"
    cards = []
    for cat in C.CATS:
        n = PS.CAT_COUNTS.get(cat["slug"], 0)
        badge = '<span class="sku-badge">%d SKUs</span>' % n if n else ""
        img = cat_showcase_img(lang, path, cat["slug"])
        if img:
            # representative real photo as the card visual (replaces the icon)
            visual = ('<span class="cat-img">'
                      '<img src="%s" alt="%s" loading="lazy" width="480" height="360"></span>'
                      % (img, esc(cat["name"][lang])))
        else:
            visual = '<span class="cat-ico">%s</span>' % svg_icon(cat["icon"])
        cards.append((
            '<a class="cat-card card" href="%s">'
            '%s'
            '<h3>%s%s</h3><p>%s</p><span class="more">%s <span class="arr">→</span></span></a>'
        ) % (href(lang, path, "products/" + cat["slug"] + "/"), visual,
             cat["name"][lang], badge, cat["short"][lang], t["view_products"]))
    return ('<main id="main">\n%s<section class="section"><div class="container">'
            '<h1>%s</h1><p class="sub">%s</p><div class="grid g-lines">%s</div></div></section>\n%s%s</main>\n'
            % (bc_html(lang, path), t["lines_h"], t["products_intro"], "".join(cards),
               faq_html(lang, C.PRODUCTS_FAQ[lang]), banner(lang, path)))


def body_category(lang, cat, page=1, groups=None, pages=1):
    t = C.UI[lang]
    path = category_page_path(cat["slug"], page)
    out = ['<main id="main">\n', bc_html(lang, path)]
    out.append((
        '<section class="section page-head"><div class="container">'
        '<h1>%s</h1><p class="lead">%s</p>'
        '<div class="cta-row"><a class="btn btn-accent" href="%s">%s</a>'
        '<a class="btn btn-wa" href="%s" target="_blank" rel="noopener">%s</a></div>'
        '</div></section>\n'
    ) % (cat["name"][lang], cat["intro"][lang] if cat["real"] else cat["short"][lang],
         href(lang, path, "contact/"), t["request_quote"], wa_link(t["wa_greet"]), t["whatsapp_us"]))
    if cat["real"] and page == 1:
        out.append('<section class="section sec-alt"><div class="container">%s</div></section>\n'
                   % trust_strip(lang, 3))
        # products, split into labeled groups when a card carries a "group" key
        brand_groups = []          # [(group_title_or_None, [cards])]
        for i, prod in enumerate(cat["products"], 1):
            g = prod.get("group")
            gtitle = g[lang] if g else None
            # brand cards: swap the SVG placeholder for a representative real photo
            img = brand_card_img(lang, path, cat["slug"], prod["model"]) if g else None
            img_alt = None
            if not img:
                # v13: real local product photo mapped to this brand/category card
                pm = C.CARD_PRODUCT_IMG.get(prod["model"])
                if pm:
                    img, img_alt = asset(lang, path, pm[0]), pm[1]
            if not img:
                # category-level stock photo (generic category illustration)
                stock = C.CARD_STOCK_IMG.get(prod["model"])
                if stock:
                    img, img_alt = asset(lang, path, stock[0]), stock[1]
            card = prod_card(lang, path, cat, prod, i, img=img, img_alt=img_alt)
            if brand_groups and brand_groups[-1][0] == gtitle:
                brand_groups[-1][1].append(card)
            else:
                brand_groups.append((gtitle, [card]))
        for gtitle, cards in brand_groups:
            h = '<h2 class="prod-group">%s</h2>' % gtitle if gtitle else ""
            out.append('<section class="section"><div class="container">%s'
                       '<div class="grid g-prod">%s</div></div></section>\n' % (h, "".join(cards)))

    # SKU list — paginated when the category carries many models
    if groups is None:
        groups = category_sku_groups(lang, cat["slug"])
    for open_html, head_html, cards in category_page_slice(
            lang, path, groups, page, CATEGORY_PAGE_SIZE):
        out.append(open_html + head_html
                   + '<div class="grid g-stock">%s</div>\n' % "".join(cards)
                   + '</div></section>\n')
    out.append(pagination_nav(lang, path, cat["slug"], page, pages))
    if page == 1 and cat["real"]:
        out.append(faq_html(lang, cat["faq"][lang]))
    else:
        out.append((
            '<section class="section"><div class="container">'
            '<div class="placeholder-card"><h2>%s</h2><p>%s</p>'
            '<div class="cta-row"><button class="btn btn-accent" type="button" data-quote="">%s</button>'
            '<a class="btn btn-wa" href="%s" target="_blank" rel="noopener">%s</a></div>'
            '</div></div></section>\n'
        ) % (t["ph_title"], t["ph_text"], t["ph_btn"], wa_link(t["wa_greet"]), t["whatsapp_us"]))
    out.append(banner(lang, path))
    out.append('</main>\n')
    return "".join(out)


def body_solutions_hub(lang):
    t = C.UI[lang]
    path = "solutions/"
    cards = []
    for s in C.SOLUTIONS:
        cards.append((
            '<a class="sol-card card" href="%s"><h3>%s</h3><p>%s</p><span class="more">%s <span class="arr">→</span></span></a>'
        ) % (href(lang, path, "solutions/" + s["slug"] + "/"), s["name"][lang], s["tag"][lang], t["nav_solutions"]))
    return ('<main id="main">\n%s<section class="section"><div class="container">'
            '<h1>%s</h1><p class="sub">%s</p><div class="grid g-sol">%s</div></div></section>\n%s</main>\n'
            % (bc_html(lang, path), t["solutions_h"], t["solutions_sub"], "".join(cards), banner(lang, path)))


def body_solution(lang, sol):
    t = C.UI[lang]
    path = "solutions/" + sol["slug"] + "/"
    out = ['<main id="main">\n', bc_html(lang, path)]
    out.append('<section class="section page-head"><div class="container">'
               '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
               % (sol["name"][lang], sol["intro"][lang]))
    out.append('<section class="section sec-alt"><div class="container two-col"><div>'
               '<h2>%s</h2><ul class="checks">%s</ul></div><div>'
               '<h2>%s</h2><ul class="checks tick">%s</ul></div></div></section>\n'
               % (t["solutions_h"], "".join("<li>%s</li>" % x for x in sol["challenges"][lang]),
                  t["trust_h"], "".join("<li>%s</li>" % x for x in sol["help"][lang])))
    # product mix
    mix = []
    for slug, label in sol["mix"]:
        cat = C.CAT_BY_SLUG[slug]
        mix.append('<a class="mix-card card" href="%s"><span class="cat-ico">%s</span>'
                   '<div><h3>%s</h3><p>%s</p></div></a>'
                   % (href(lang, path, "products/" + slug + "/"), svg_icon(cat["icon"]),
                      label[lang], cat["short"][lang]))
    out.append('<section class="section"><div class="container"><h2>%s</h2>'
               '<div class="grid g-mix">%s</div></div></section>\n'
               % (t["lines_h"], "".join(mix)))
    out.append(faq_html(lang, sol["faq"][lang]))
    out.append(banner(lang, path))
    out.append('</main>\n')
    return "".join(out)


def body_about(lang):
    t = C.UI[lang]
    a = C.ABOUT[lang]
    path = "about/"
    how = "".join("<li>%s</li>" % x for x in a["how"])
    strengths = "".join("<li>%s</li>" % x for x in a["strengths"])
    brands = "".join('<span class="brand-chip">%s</span>' % b for b in C.BRANDS)
    contact_card = (
        '<div class="contact-card card"><h3>%s</h3><p class="person">%s<br><span>%s</span></p>'
        '<ul class="contact-list">'
        '%s'
        '<li>%s</li>'
        '</ul><a class="btn btn-accent" href="%s">%s</a></div>'
    ) % (t["nav_about"], C.CONTACT_PERSON, t["contact_role"], contact_rows(lang),
         C.LOCATION,
         href(lang, path, "contact/"), t["nav_contact"])
    return ('<main id="main">\n%s<section class="section page-head"><div class="container">'
            '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
            '<section class="section"><div class="container"><h2>%s</h2>'
            '<ul class="checks tick">%s</ul></div></section>\n'
            '<section class="section sec-alt"><div class="container"><h2>%s</h2>'
            '<p class="sub">%s</p><div class="brand-chips">%s</div></div></section>\n'
            '<section class="section"><div class="container two-col"><div>'
            '<h2>%s</h2><ul class="checks tick">%s</ul></div>'
            '<div><h2>%s</h2><p>%s</p>%s</div></div></section>\n%s</main>\n'
            % (bc_html(lang, path), t["nav_about"], a["p1"],
               a["strengths_h"], strengths,
               a["brands_h"], a["brands_note"], brands,
               a["how_h"], how, a["promise_h"], a["promise"], contact_card, banner(lang, path)))


def body_contact(lang):
    t = C.UI[lang]
    path = "contact/"
    contact_card = (
        '<div class="contact-card card"><h3>%s</h3>'
        '<p class="person">%s<br><span>%s</span></p>'
        '<ul class="contact-list">'
        '%s'
        '<li>%s</li>'
        '</ul><p class="note">%s</p></div>'
    ) % (t["nav_contact"], C.CONTACT_PERSON, t["contact_role"], contact_rows(lang),
         C.LOCATION, t["contact_fast"])
    faq_pairs = list(C.CONTACT_FAQ[lang])
    if C.PROMISE_24H:
        faq_pairs.append(C.CONTACT_FAQ_24H[lang])
    return ('<main id="main">\n%s<section class="section page-head"><div class="container">'
            '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
            '<section class="section"><div class="container two-col">'
            '<div class="card form-card">%s</div>%s</div></section>\n%s%s</main>\n'
            % (bc_html(lang, path), t["nav_contact"], t["contact_intro"],
               rfq_form(lang, "contact-form"), contact_card, faq_html(lang, faq_pairs), banner(lang, path)))


def body_blog(lang):
    t = C.UI[lang]
    path = "blog/"
    topics = "".join('<li><article class="topic-card card"><h3>%s</h3>'
                     '<span class="badge-sm">%s</span></article></li>'
                     % (topic, t["ph_title"]) for topic in C.BLOG_TOPICS[lang])
    return ('<main id="main">\n%s<section class="section page-head"><div class="container">'
            '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
            '<section class="section"><div class="container"><ul class="topic-list">%s</ul>'
            '<p class="note blog-note">%s <a href="%s">%s <span class="arr">→</span></a></p></div></section>\n%s</main>\n'
            % (bc_html(lang, path), t["nav_blog"], tdk(lang, path)[1], topics,
               t["blog_note"], href(lang, path, "contact/"), t["nav_contact"], banner(lang, path)))


def body_404(lang="en"):
    """Localised 404 body with home / category hub / contact escape routes."""
    t = C.UI[lang]
    return ('<main id="main"><section class="section page-head"><div class="container">'
            '<h1>%s</h1>'
            '<p class="lead">%s</p>'
            '<div class="cta-row"><a class="btn btn-accent" href="%s">%s</a>'
            '<a class="btn btn-ghost" href="%s">%s</a>'
            '<a class="btn btn-ghost" href="%s">%s</a></div>'
            '</div></section></main>'
            % (_esc(t["e404_h"]), _esc(t["e404_lead"]),
               href(lang, "", ""), t["bc_home"],
               href(lang, "", "products/"), t["nav_products"],
               href(lang, "", "contact/"), t["nav_contact"]))


# ---------------------------------------------------------------- page registry
# Category pagination ------------------------------------------------------
# A category landing page with hundreds of inline SKU cards used to weigh
# ~800 KB (server-parts).  The cards are already minimal (image + model +
# key attributes + buttons), so the only way to cut the payload is to split
# the SKU list over several server-rendered pages.
#
# The pages are path based (/products/servers/page/2/) because the site is
# static: a ?page=2 query string would be ignored by the host and every page
# would serve the same HTML.
CATEGORY_PAGE_SIZE = 60       # SKUs per category page
CATEGORY_PAGINATE_MIN = 200   # paginate a category from this many SKUs

# SKU groups contributed by the extension builders (build_jmsd / build_v8):
#   cat_slug -> [{"open": html, "head": html, "items": [prod, ...],
#                 "render": fn(lang, path, prod) -> card html}, ...]
# The cards are rendered per page because their asset paths are relative to
# the page they live on.
CAT_SKU_GROUPS = {}


def category_page_path(cat_slug, page=1):
    """URL path of a category page (page 1 keeps the plain category path)."""
    return ("products/%s/" % cat_slug if page <= 1
            else "products/%s/page/%d/" % (cat_slug, page))


def category_page_no(path):
    """Page number of a category path (1 for the category root)."""
    m = re.search(r"/page/(\d+)/?$", path or "")
    return int(m.group(1)) if m else 1


def register_sku_groups(cat_slug, groups):
    """Register the extra SKU groups of a category (replaces earlier ones)."""
    CAT_SKU_GROUPS[cat_slug] = groups


def own_sku_groups(lang, cat_slug):
    """The 'official stock list' group of a category (own crawled catalog)."""
    stock = PS.BY_CAT.get(cat_slug) or []
    if not stock:
        return []
    ui = PS.UI[lang]
    group_h = ""
    if cat_slug == "server-parts":
        group_h = '<h3 class="prod-group stock-group">%s</h3>' % ui["drives_group"]
    open_html = ('<section class="section stock-section" id="stock">\n'
                 '<div class="container">\n')
    head_html = ('<h2 class="prod-group">%s</h2>\n<p class="stock-sub">%s</p>\n'
                 '<p class="sku-count-line">%s</p>\n%s\n'
                 % (ui["stock_h"], ui["stock_sub"],
                    ui["stock_count"].format(n=len(stock)), group_h))
    return [{"open": open_html, "head": head_html, "items": list(stock),
             "render": lambda l, pth, prod: stock_card(l, pth, prod)}]


def _g_open(g, lang):
    o = g["open"]
    return o(lang) if callable(o) else o


def _g_head(g, lang):
    h = g["head"]
    return h(lang) if callable(h) else h


def category_sku_groups(lang, cat_slug):
    """All SKU groups of a category: own list + the registered extensions."""
    groups = own_sku_groups(lang, cat_slug)
    for g in CAT_SKU_GROUPS.get(cat_slug, []):
        groups.append({"open": _g_open(g, lang), "head": _g_head(g, lang),
                       "items": g["items"], "render": g["render"]})
    return groups


def paginated_category_paths():
    """Every paginated category page path (page 2 and up)."""
    out = []
    for cat in C.CATS:
        slug = cat["slug"]
        _total, pages = category_page_count(category_sku_groups("en", slug))
        for p in range(2, pages + 1):
            out.append(category_page_path(slug, p))
    return out


def category_page_count(groups):
    """(total SKUs, number of pages) for a category."""
    total = sum(len(g["items"]) for g in groups)
    if total <= CATEGORY_PAGINATE_MIN:
        return total, 1
    return total, int(math.ceil(total / float(CATEGORY_PAGE_SIZE)))


def category_page_total(lang, cat_slug):
    """Number of pages of a category (1 when it is not paginated).

    The count depends on the SKU groups the extension builders have already
    registered, so it is resolved at call time and never cached across builds.
    """
    try:
        return category_page_count(category_sku_groups(lang, cat_slug))[1]
    except Exception:
        return 1


def category_page_slice(lang, path, groups, page, page_size):
    """The SKU groups as they appear on one page.

    Every group keeps its own heading on each page it spans, so the section
    structure (official list / extended list / …) survives the split.
    """
    lo = (page - 1) * page_size
    hi = lo + page_size
    offset = 0
    out = []
    for g in groups:
        n = len(g["items"])
        start, end = offset, offset + n
        offset = end
        s, e = max(start, lo), min(end, hi)
        if s >= e:
            continue
        items = g["items"][s - start:e - start]
        out.append((g["open"], g["head"],
                    [g["render"](lang, path, p) for p in items]))
    return out


def pagination_nav(lang, path, cat_slug, page, pages):
    """Server rendered pagination bar (prev / numbered / next).

    Plain <a> links, no JavaScript: the crawler sees every page.
    """
    if pages <= 1:
        return ""
    t = C.UI[lang]
    parts = ['<nav class="pagination" aria-label="%s"><ul>' % _esc_attr(t["page_h"])]
    if page > 1:
        parts.append('<li class="pg-prev"><a rel="prev" href="%s">&larr; %s</a></li>'
                     % (href(lang, path, category_page_path(cat_slug, page - 1)),
                        _esc(t["page_prev"])))
    for p in range(1, pages + 1):
        if p == page:
            parts.append('<li class="pg-num current" aria-current="page">%d</li>' % p)
        else:
            parts.append('<li class="pg-num"><a href="%s">%d</a></li>'
                         % (href(lang, path, category_page_path(cat_slug, p)), p))
    if page < pages:
        parts.append('<li class="pg-next"><a rel="next" href="%s">%s &rarr;</a></li>'
                     % (href(lang, path, category_page_path(cat_slug, page + 1)),
                        _esc(t["page_next"])))
    parts.append('</ul><p class="pg-of">%s</p></nav>'
                 % _esc(t["page_of"].format(n=page, total=pages)))
    return '<div class="container">%s</div>' % "".join(parts)


def pagination_link_head(lang, path, cat_slug, page, pages):
    """<link rel="prev"> / <link rel="next"> for the document head."""
    out = []
    if pages <= 1:
        return ""
    if page > 1:
        out.append('<link rel="prev" href="%s">' % abs_url(lang, category_page_path(cat_slug, page - 1)))
    if page < pages:
        out.append('<link rel="next" href="%s">' % abs_url(lang, category_page_path(cat_slug, page + 1)))
    return "\n".join(out) + ("\n" if out else "")


def category_page_tdk(lang, cat_slug, page, pages):
    """(title, description) for a category page; page 2+ gets its own TDK.

    The title keeps the "page N of M" marker: the base title is trimmed first
    so the marker always survives the 60 character cap.
    """
    path = category_page_path(cat_slug, 1)
    title, desc = tdk(lang, path)
    if page <= 1:
        return title, desc
    t = C.UI[lang]
    marker = t["page_of"].split("{")[0].strip() or "Page"
    suffix = " — %s %d/%d" % (marker, page, pages)
    room = TITLE_MAX - len(suffix)
    base = title if len(title) <= room else _strip_stop(_clip_words(title, room))
    new_title = (base + suffix).strip()
    if len(new_title) > TITLE_MAX:
        new_title = _strip_stop(_clip_words(new_title, TITLE_MAX))
    new_desc = _fit_desc(desc + " " + t["page_of"].format(n=page, total=pages) + ".", lang)
    return new_title, new_desc


def write_category_pages(lang, cat_slug):
    """Write every page of a category (page 1 + the paginated pages)."""
    cat = C.CAT_BY_SLUG[cat_slug]
    groups = category_sku_groups(lang, cat_slug)
    total, pages = category_page_count(groups)
    written = []
    for page in range(1, pages + 1):
        path = category_page_path(cat_slug, page)
        title, desc = category_page_tdk(lang, cat_slug, page, pages)
        extra_head = pagination_link_head(lang, path, cat_slug, page, pages)
        extra_ld = page_extra_ld(lang, path, cat_slug, page)
        html = head(lang, path, extra_ld, title=title, desc=desc,
                    extra_head=extra_head)
        html += ('<body>\n<a class="skip" href="#main">%s</a>\n'
                 % C.UI[lang]["skip"])
        html += header(lang, path)
        html += body_category(lang, cat, page=page, groups=groups, pages=pages)
        html += footer(lang, path) + wa_float(lang) + quote_modal(lang)
        html += '<script src="%s"></script>\n</body>\n</html>\n' % asset(lang, path, "assets/js/main.js")
        write_file(file_path(lang, path), html)
        written.append(path)
    purge_category_pages(lang, cat_slug, pages) if PURGE_STALE_PAGES else None
    return written


# v14: 独立运行 build_site.py 时扩展构建器（jmsd/v8）尚未注册 SKU，
# 此刻算出的分页数是中间态（server-parts 只有 own SKU，pages=1），
# 立即 purge 会把基线的 page/2..9 删掉、随后又被扩展构建器原样重建——
# 白白删建一轮。所以默认关闭即时 purge，改由 tools/rebuild.py 在全部
# 构建器跑完之后统一调用 purge_all_stale_pages()（那时页数才是终态）。
PURGE_STALE_PAGES = False


def purge_all_stale_pages():
    """Final purge pass: run after all extension builders wrote their pages.

    v14a: runs as a separate process from rebuild.py, so the in-memory
    CAT_SKU_GROUPS of build_jmsd/build_v8 are NOT available here. Counting
    SKUs from the registry would see only the own stock and would wrongly
    purge every paginated page the extension builders just wrote.
    Instead, derive the final page count from the detail pages actually
    present on disk (same math as category_page_count: 60 per page,
    paginate from 200).
    """
    langs = ("en", "ru", "fa")
    for cat in C.CATS:
        slug = cat["slug"]
        for lang in langs:
            cat_dir = os.path.join(SITE, "" if lang == "en" else lang,
                                   "products", slug)
            if not os.path.isdir(cat_dir):
                continue
            total = sum(
                1 for name in os.listdir(cat_dir)
                if name.startswith("sale-")
                and os.path.isfile(os.path.join(cat_dir, name, "index.html"))
            )
            pages = 1 if total <= CATEGORY_PAGINATE_MIN else int(
                math.ceil(total / float(CATEGORY_PAGE_SIZE)))
            purge_category_pages(lang, slug, pages)


def purge_category_pages(lang, cat_slug, pages):
    """Remove stale paginated pages of a category (after a shrinking rebuild)."""
    import shutil
    root = os.path.join(SITE, "" if lang == "en" else lang, "products", cat_slug, "page")
    if not os.path.isdir(root):
        return
    for name in sorted(os.listdir(root)):
        try:
            n = int(name)
        except ValueError:
            continue
        if n > pages:
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)


def page_extra_ld(lang, path, cat_slug=None, page=None):
    blocks = []
    if path != "":
        crumbs = crumbs_for(lang, path)
        blocks.append(breadcrumb_ld(lang, path, crumbs))
    if path == "contact/":
        faq_pairs = list(C.CONTACT_FAQ[lang])
        if C.PROMISE_24H:
            faq_pairs.append(C.CONTACT_FAQ_24H[lang])
        blocks.append(faq_ld(faq_pairs))
    if path == "products/":
        # Product overview page: ItemList = the 13 product lines, FAQPage = the
        # general trading questions. Both mirror the visible FAQ block on the page.
        items = [{"@type": "ListItem", "position": i,
                  "url": abs_url(lang, "products/%s/" % cat["slug"]),
                  "name": cat["name"][lang]}
                 for i, cat in enumerate(C.CATS, 1)]
        blocks.append(ld({"@context": "https://schema.org", "@type": "ItemList",
                          "name": C.UI[lang]["lines_h"],
                          "numberOfItems": len(items), "itemListElement": items}))
        blocks.append(faq_ld(C.PRODUCTS_FAQ[lang]))
    if path.startswith("products/") and path != "products/":
        slug = cat_slug or path.strip("/").split("/")[1]
        page = page or category_page_no(path)
        cat = C.CAT_BY_SLUG[slug]
        if page > 1:
            # a paginated page carries the breadcrumb only: the category
            # ItemList and the FAQ live on page 1 and repeating them would
            # duplicate the same structured data on every page
            return "".join('<script type="application/ld+json">%s</script>\n' % b for b in blocks)
        if cat["real"] and cat.get("products"):
            blocks.append(itemlist_ld(lang, cat))
        if cat["real"]:
            blocks.append(faq_ld(cat["faq"][lang]))
        # official SKUs: ItemList pointing at the real detail-page URLs
        stock = PS.BY_CAT.get(slug) or []
        if stock:
            url = abs_url(lang, path)
            items = [{"@type": "ListItem", "position": i,
                      "url": abs_url(lang, "products/%s/%s/" % (slug, p["slug"])),
                      "name": p["title"]}
                     for i, p in enumerate(stock, 1)]
            blocks.append(ld({"@context": "https://schema.org", "@type": "ItemList",
                              "name": PS.UI["en"]["stock_h"] + " — " + cat["name"]["en"],
                              "numberOfItems": len(items), "itemListElement": items}))
    if path.startswith("solutions/") and path != "solutions/":
        slug = path.strip("/").split("/")[1]
        sol = C.SOL_BY_SLUG[slug]
        blocks.append(faq_ld(sol["faq"][lang]))
    return "".join('<script type="application/ld+json">%s</script>\n' % b for b in blocks)


PAGES = [
    ("", body_home),
    ("products/", body_products_hub),
    ("products/optical-transceivers/", None),
    ("products/dac-aoc-cables/", None),
    ("products/fiber-switches/", None),
    ("products/enterprise-switches/", None),
    ("products/network-security/", None),
    ("products/cabling/", None),
    ("products/servers/", None),
    ("products/gpu/", None),
    ("products/storage/", None),
    ("products/tape-library/", None),
    ("products/server-parts/", None),
    ("products/pc/", None),
    ("products/surveillance/", None),
    ("solutions/", body_solutions_hub),
    ("solutions/data-center/", None),
    ("solutions/enterprise-network/", None),
    ("solutions/surveillance-deployment/", None),
    ("solutions/storage-backup/", None),
    ("about/", body_about),
    ("blog/", body_blog),
    ("contact/", body_contact),
]


def build_page(lang, path):
    if path == "":
        body = body_home(lang)
    elif path.startswith("products/") and path != "products/":
        slug = path.strip("/").split("/")[1]
        body = body_category(lang, C.CAT_BY_SLUG[slug])
    elif path.startswith("solutions/") and path != "solutions/":
        slug = path.strip("/").split("/")[1]
        body = body_solution(lang, C.SOL_BY_SLUG[slug])
    else:
        body = dict(PAGES)[path](lang)
    extra = page_extra_ld(lang, path)
    html = head(lang, path, extra) + '<body>\n<a class="skip" href="#main">%s</a>\n' % C.UI[lang]["skip"]
    html += header(lang, path) + body + footer(lang, path) + wa_float(lang) + quote_modal(lang)
    html += '<script src="%s"></script>\n</body>\n</html>\n' % asset(lang, path, "assets/js/main.js")
    return html


def write_file(rel, content):
    full = os.path.join(SITE, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def write_binary(rel, data):
    full = os.path.join(SITE, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)


def png_solid(path, w, h, rgb):
    row = b"\x00" + bytes(rgb) * w
    raw = row * h

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    # --clean 清空 site/ 后 assets/og 等目录尚不存在，必须按需创建父目录
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
               '<rect width="24" height="24" rx="5" fill="#0b2e4f"/>'
               '<path fill="#f0a03c" d="M12 4l2.2 5.2 5.6.9-4.1 3.6 1.3 5.5L12 16.4l-5 2.8 1.3-5.5L4.2 10.1l5.6-.9z"/></svg>')

# Brand colours, taken from the site CSS variables (--navy / --accent).
THEME_COLOR = "#0b2e4f"
ICON_BG = (0x0b, 0x2e, 0x4f)
ICON_FG = (0xe8, 0x73, 0x0c)

MANIFEST = {
    "name": "Axirack — B2B IT Hardware Exporter",
    "short_name": "Axirack",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "orientation": "any",
    "background_color": "#ffffff",
    "theme_color": THEME_COLOR,
    "icons": [
        {"src": "/assets/icon-192.png", "sizes": "192x192", "type": "image/png",
         "purpose": "any"},
        {"src": "/assets/icon-512.png", "sizes": "512x512", "type": "image/png",
         "purpose": "any"},
    ],
}


def _star_points(size, cx, cy, outer, inner):
    """Five point star, the same shape as the favicon glyph."""
    pts = []
    for i in range(10):
        r = outer if i % 2 == 0 else inner
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def png_brand_icon(size):
    """Rasterise the brand glyph (navy tile + orange star) as a PNG.

    Pure standard-library implementation so the build has no image dependency.
    """
    ss = 2                                     # vertical supersampling
    cx = cy = size / 2.0
    outer = size * 8.0 / 24.0                  # same proportion as favicon.svg
    inner = size * 4.4 / 24.0
    poly = _star_points(size, cx, cy, outer, inner)
    edges = [(poly[i][0], poly[i][1], poly[(i + 1) % len(poly)][0],
              poly[(i + 1) % len(poly)][1]) for i in range(len(poly))]
    rows = []
    for py in range(size):
        cov = [0] * size
        for sy in range(ss):
            y = py + (sy + 0.5) / ss
            xs = []
            for x0, y0, x1, y1 in edges:
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[i] - 0.5)))
                xb = min(size - 1, int(math.floor(xs[i + 1] - 0.5)))
                for px in range(xa, xb + 1):
                    cov[px] += 1
        row = bytearray()
        for px in range(size):
            a = cov[px] / float(ss)
            if a <= 0:
                row += bytes(ICON_BG)
            elif a >= 1:
                row += bytes(ICON_FG)
            else:
                row += bytes(int(ICON_BG[i] + (ICON_FG[i] - ICON_BG[i]) * a)
                             for i in range(3))
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def build_manifest():
    write_file("manifest.webmanifest", json.dumps(MANIFEST, indent=2,
                                                  ensure_ascii=False) + "\n")
    for size in (180, 192, 512):
        name = ("assets/apple-touch-icon.png" if size == 180
                else "assets/icon-%d.png" % size)
        write_binary(name, png_brand_icon(size))


def build_sitemap():
    # one <url> per language page, each carrying its own hreflang set
    urls = []
    paths = [p for p, _ in PAGES] + paginated_category_paths()
    for path in paths:
        for lang in LANGS:
            alts = "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (l, abs_url(l, path)) for l in LANGS)
            alts += '<xhtml:link rel="alternate" hreflang="x-default" href="%s"/>' % abs_url("en", path)
            urls.append('<url><loc>%s</loc><lastmod>%s</lastmod>%s</url>'
                        % (abs_url(lang, path), TODAY, alts))
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
           + "\n".join(urls) + "\n</urlset>\n")
    write_file("sitemap.xml", xml)


AI_CRAWLERS_FALLBACK = [
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-User",
    "anthropic-ai", "PerplexityBot", "Perplexity-User", "Google-Extended",
    "CCBot", "Bytespider", "Amazonbot", "meta-externalagent",
    "Applebot-Extended", "Baiduspider", "Yandex", "Applebot",
]


def ai_crawlers():
    """The AI crawlers we explicitly allow.

    site/ai-robots.txt (written by tools/seo_geo_automation.py gen-llms) is the
    single source of truth; it is read when it is already there. The hardcoded
    fallback keeps a clean build correct even before the SEO tool has run, so
    a rebuild can never silently drop the AI User-agent groups from
    robots.txt again."""
    path = os.path.join(SITE, "ai-robots.txt")
    if os.path.exists(path):
        agents = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.lower().startswith("user-agent:"):
                        ua = line.split(":", 1)[1].strip()
                        if ua and ua != "*" and ua not in agents:
                            agents.append(ua)
        except OSError:
            agents = []
        if agents:
            return agents
    return list(AI_CRAWLERS_FALLBACK)


def build_robots():
    """robots.txt: everybody may crawl, and every AI crawler is named.

    The AI groups must stay in sync with site/ai-robots.txt — the SEO/GEO
    audit reports ROBOTS_NO_AI_RULE_* when one of them goes missing."""
    lines = ["User-agent: *", "Allow: /", "",
             "Sitemap: %s/sitemap.xml" % BASE, "",
             "# --- AI crawlers (axirack: explicitly allowed) ---"]
    for ua in ai_crawlers():
        lines += ["User-agent: %s" % ua, "Allow: /"]
    write_file("robots.txt", "\n".join(lines) + "\n")


DETAIL_TARGET_RE = re.compile(r"sale-\d+[a-z0-9-]*/index\.html$|/assets/products/")


def check_links():
    """Verify every relative internal link/src resolves to an existing file.

    Targets of the crawled-catalog pages/images (generated afterwards by
    build_products.py) are skipped here to avoid false positives.
    """
    broken = []
    href_re = re.compile(r'(?:href|src)="([^"]+)"')
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            full = os.path.join(dirpath, fn)
            rel_file = os.path.relpath(full, SITE).replace(os.sep, "/")
            with open(full, encoding="utf-8") as f:
                html = f.read()
            for m in href_re.finditer(html):
                target = m.group(1)
                if (target.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:"))
                        or not target):
                    continue
                target = target.split("#")[0].split("?")[0]
                if not target:
                    continue
                if DETAIL_TARGET_RE.search(target):
                    continue
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(rel_file), target))
                if not os.path.exists(os.path.join(SITE, resolved.replace("/", os.sep))):
                    broken.append("%s -> %s" % (rel_file, target))
    return broken


def main():
    count = 0
    for path in [p for p, _ in PAGES]:
        if path.startswith("products/") and path != "products/":
            # a category may span several paginated pages
            slug = path.strip("/").split("/")[1]
            for lang in LANGS:
                write_category_pages(lang, slug)
                count += 1
            continue
        for lang in LANGS:
            write_file(file_path(lang, path), build_page(lang, path))
            count += 1
    # Each language gets its own 404 page: a Russian or Persian visitor who
    # lands on a missing URL must not be served the English root 404, otherwise
    # the search engine reads the localised site as English duplicate content.
    # The pages keep the noindex behaviour and never self-canonicalise.
    for lang in LANGS:
        if lang == "en":
            title_404 = "Page Not Found (404) — Axirack"
            desc_404 = ("The page you requested is not available. Browse our optical transceivers, "
                        "switches, servers, GPU, storage and server parts, or ask us for a quote.")
        else:
            title_404 = "%s — Axirack" % C.UI[lang]["e404_h"]
            desc_404 = C.UI[lang]["e404_lead"]
        p404 = head(lang, "", "", title=title_404, desc=desc_404)
        p404 = re.sub(r'<link rel="canonical"[^>]*>\n?', "", p404)
        p404 = re.sub(r'<link rel="alternate"[^>]*>\n?', "", p404)
        p404 = p404.replace("<meta charset=\"utf-8\">",
                            "<meta charset=\"utf-8\">\n<meta name=\"robots\" content=\"noindex\">")
        write_file(("" if lang == "en" else lang + "/") + "404.html",
                   p404 + "<body>\n" + header(lang, "") + body_404(lang)
                   + footer(lang, "") + wa_float(lang)
                   + '<script src="%s"></script>\n</body>\n</html>\n'
                   % asset(lang, "", "assets/js/main.js"))
        count += 1
    write_file("assets/favicon.svg", FAVICON_SVG)
    build_manifest()
    png_solid(os.path.join(SITE, "assets", "og", "og-cover.png"), 1200, 630, (11, 46, 79))
    build_sitemap()
    build_robots()
    broken = check_links()
    print("Generated HTML pages: %d" % count)
    print("Broken internal links: %d" % len(broken))
    for b in broken[:10]:
        try:
            print("  BROKEN:", b)
        except OSError:
            print("  BROKEN: (unprintable path)")
    # hreflang sanity: every page must contain 4 alternate links + canonical
    missing = []
    for dirpath, _dirs, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            with open(os.path.join(dirpath, fn), encoding="utf-8") as f:
                html = f.read()
            rel = os.path.relpath(os.path.join(dirpath, fn), SITE).replace("\\", "/")
            if rel.endswith("404.html"):
                continue          # 404 pages are noindex and carry no hreflang set
            n_alt = html.count('rel="alternate" hreflang=')
            if n_alt != 4 or 'rel="canonical"' not in html:
                missing.append(rel)
    print("Pages with bad hreflang/canonical: %d %s" % (len(missing), missing[:5]))
    if not broken and not missing:
        print("SELF-CHECK OK")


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
