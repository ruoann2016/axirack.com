# -*- coding: utf-8 -*-
"""
Product stock data module — integrates the crawled official-site catalog
(61 products + 317 images) into the static site.

Reads (read-only):  ref/site-crawl/products_full.json
                    ref/site-crawl/image_map.json
                    ref/site-crawl/detail/*.html   (full, untruncated pages)

Exposes:
  STOCK      list of product dicts (file, title, slug, cat, brand, model,
             attrs, images[local names], tables, prose, sku_label)
  BY_CAT     {cat_slug: [product, ...]}
  CAT_COUNTS {cat_slug: n}
  UI         per-language UI strings for the stock list & detail pages
  product_dir(slug)  local asset dir under site/assets/products/
"""
import html as html_mod
import json
import os
import re
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRAWL = os.path.join(ROOT, "ref", "site-crawl")
IMG_DIR = os.path.join(CRAWL, "images")

# official-site supplier page -> brand (fallback when attrs lack Brand Name)
SUPPLIER_BRAND = {
    "supplier-4818873": "Lenovo ThinkSystem",
    "supplier-4832486": "Lenovo ThinkSystem",
    "supplier-4818892": "Dell",
    "supplier-4825761": "HPE",
    "supplier-4832487": "Supermicro",
    "supplier-4832488": "xFusion",
    "supplier-4894184": "Gooxi",
    "supplier-4832484": "NetApp",
    "supplier-4832807": "NetApp",
    "supplier-4832810": "NetApp",
    "supplier-4832788": "IBM",
}

SERVER_SUPPLIERS = ("supplier-4818873", "supplier-4818892", "supplier-4825761",
                    "supplier-4832487", "supplier-4832488", "supplier-4894184",
                    "supplier-4832482")
STORAGE_SUPPLIERS = ("supplier-4832483", "supplier-4832484", "supplier-4832788",
                     "supplier-4832486", "supplier-4832807", "supplier-4832810")

DRIVE_RE = re.compile(r"(ssd|hdd|hard[- ]?drives?|hard[- ]?disks?|solid[- ]state)", re.I)

ATTR_LABEL_ORDER = ["Brand Name", "Model Number", "Minimum Order Quantity",
                    "Delivery Time", "Payment Terms", "Supply Ability", "Place of Origin"]


# ---------------------------------------------------------------- text utils
class _TextGrab(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buf = []

    def handle_data(self, data):
        self.buf.append(data)


def strip_tags(fragment):
    p = _TextGrab()
    p.feed(fragment)
    return html_mod.unescape(" ".join("".join(p.buf).split())).strip()


def _norm_space(text):
    return re.sub(r"\s+", " ", text).strip()


def _cell(v):
    v = _norm_space(strip_tags(str(v)))
    return "" if v.lower() == "checkbox" else v


# ---------------------------------------------------------------- detail page parsing
def _desc_region(raw):
    """HTML of the .desc block on a crawled detail page (balanced div scan)."""
    m = re.search(r'<div class="desc[^"]*"', raw)
    if not m:
        return ""
    start = m.start()
    depth = 0
    for tag in re.finditer(r'<div\b|</div>', raw[start:]):
        if tag.group(0) == "</div>":
            depth -= 1
        else:
            depth += 1
        if depth == 0:
            return raw[start:start + tag.end()]
    return raw[start:start + 60000]


def _multi_text(fragment):
    """Strip tags but keep <br>-separated lines as separate text segments."""
    frag = re.sub(r"<br\s*/?>", "\x00", fragment, flags=re.I)
    out = []
    for seg in frag.split("\x00"):
        t = strip_tags(seg)
        if t:
            out.append(t)
    return out


def parse_detail(file):
    """Return (prose, extra_tables) parsed from the crawled detail page.

    prose: list of (kind, text) — kind 'p' paragraph, 'li' bullet item, 'h' heading
    extra_tables: list of tables (list of row lists) mined when JSON tables are absent
    """
    path = os.path.join(CRAWL, "detail", file)
    raw = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
    region = _desc_region(raw)
    prose, extra_tables = [], []

    if region:
        # drop <style>/<script> blocks so they can never leak into prose
        region = re.sub(r"<(style|script)\b.*?</\1>", "", region, flags=re.S | re.I)

        # prose paragraphs end at the spec heading IF it is a real <h2>/<h3>;
        # subtitle paragraphs / bullet lists (xfusion, supermicro pages) stay in prose
        cut = len(region)
        for m in re.finditer(r"<h([23])\b[^>]*>(.*?)</h\1>", region, re.S | re.I):
            head_txt = strip_tags(m.group(2))
            if re.match(r"technical\s+spec", head_txt, re.I):
                cut = m.start()
                break
        spec_part, prose_part = region[cut:], region[:cut]

        # headings + paragraphs + bullets, in document order
        for m in re.finditer(r"<(h[23]|p|li)\b[^>]*>(.*?)</\1>", prose_part, re.S | re.I):
            tag = m.group(1).lower()
            kind = "h" if tag.startswith("h") else ("li" if tag == "li" else "p")
            for text in _multi_text(m.group(2)):
                prose.append((kind, text))

        # spec name/value blocks (xfusion/gooxi style)
        rows = []
        for m in re.finditer(r'class="name[^"]*"[^>]*>(.*?)</div>\s*'
                             r'<div class="value[^"]*"[^>]*>(.*?)</div>', region, re.S | re.I):
            name = strip_tags(m.group(1))
            value = strip_tags(m.group(2))
            if name and value:
                rows.append([name, value])
        if rows:
            extra_tables.append(rows)

        # plain <table> markup (ibm tape / netapp style fallbacks)
        for tm in re.finditer(r"<table\b.*?</table>", region, re.S | re.I):
            rows = []
            for tr in re.finditer(r"<tr[^>]*>(.*?)</tr>", tm.group(0), re.S | re.I):
                cells = [_cell(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr.group(1), re.S | re.I)]
                cells = [c for c in cells if c]
                if cells:
                    rows.append(cells)
            if rows:
                extra_tables.append(rows)

    return prose, extra_tables


# ---------------------------------------------------------------- classification
def classify(prod):
    """Official product -> site category slug (servers / storage / server-parts)."""
    hay = prod["title"] + " " + prod["file"]
    if DRIVE_RE.search(hay):
        return "server-parts"          # enterprise drives & SSD
    cats = prod.get("site_categories") or []
    if any(c.startswith(SERVER_SUPPLIERS) for c in cats):
        return "servers"
    if any(c.startswith(STORAGE_SUPPLIERS) for c in cats):
        return "storage"
    return {"server": "servers", "storage": "storage",
            "parts-drives": "server-parts"}.get(prod.get("fallback_category"), "servers")


def make_slug(file, used):
    """sale-id + short name, from the official file name (<= 80 chars, unique)."""
    stem = file[:-len(".html")] if file.endswith(".html") else file
    stem = stem.replace("--", "-")
    if len(stem) > 80:
        cut = stem[:80]
        if "-" in cut[60:]:
            cut = cut[:cut.rindex("-")]
        stem = cut.rstrip("-")
    slug = stem
    n = 2
    while slug in used:
        slug = "%s-%d" % (stem, n)
        n += 1
    used.add(slug)
    return slug


# ---------------------------------------------------------------- load & build
def _load():
    with open(os.path.join(CRAWL, "products_full.json"), encoding="utf-8") as f:
        raw_products = json.load(f)
    with open(os.path.join(CRAWL, "image_map.json"), encoding="utf-8") as f:
        image_map = json.load(f)

    stock, used = [], set()
    for p in raw_products:
        attrs = p.get("attrs") or {}
        cats = p.get("site_categories") or []
        brand = attrs.get("Brand Name", "")
        if not brand:
            for c in cats:
                brand = SUPPLIER_BRAND.get(c.split("-")[1] if False else c[:16], "")
                if brand:
                    break
        model = attrs.get("Model Number", "")
        # full quote-prefill label: brand + model, else the full title (part numbers)
        sku_label = (brand + " " + model).strip() if model else p["title"]
        images = image_map.get(p["url"]) or []
        # local asset names: keep the unique photo id prefix only, to stay
        # safely under the Windows 260-char path limit
        local_images = []
        for fn in images:
            stem, _, ext = fn.rpartition(".")
            local_images.append(stem.split("-")[0] + "." + ext if stem else fn)
        prose, extra_tables = parse_detail(p["file"])
        tables = []
        for tb in p.get("description_tables") or []:
            rows = []
            for row in tb:
                cells = [_cell(c) for c in row]
                cells = [c for c in cells if c]
                if cells:
                    rows.append(cells)
            if rows:
                tables.append(rows)
        if not tables:
            tables = extra_tables
        stock.append({
            "file": p["file"],
            "title": p["title"],
            "slug": make_slug(p["file"], used),
            "cat": classify(p),
            "brand": brand,
            "model": model,
            "attrs": {k: attrs.get(k, "") for k in ATTR_LABEL_ORDER},
            "sku_label": sku_label,
            "images": images,
            "local_images": local_images,
            "tables": tables,
            "prose": prose,
        })
    return stock


STOCK = _load()
BY_CAT = {}
for _p in STOCK:
    BY_CAT.setdefault(_p["cat"], []).append(_p)
CAT_COUNTS = {k: len(v) for k, v in BY_CAT.items()}
PRODUCT_BY_SLUG = {p["slug"]: p for p in STOCK}


def product_dir(slug):
    return "assets/products/" + slug


# ---------------------------------------------------------------- UI strings
UI = {
    "en": {
        "stock_h": "Official Stock List",
        "stock_sub": "Products currently sold through our official export inventory. "
                     "Contact us for current stock and price.",
        "stock_count": "SKUs listed: {n}",
        "note_stock": "Contact us for current stock and price.",
        "lbl_brand": "Brand", "lbl_model": "Model No.",
        "lbl_moq": "MOQ", "lbl_lead": "Lead Time",
        "lbl_payment": "Payment Terms", "lbl_supply": "Supply Ability",
        "lbl_origin": "Place of Origin",
        "specs_h": "Specifications",
        "desc_h": "Product Description",
        "related_h": "Related Products",
        "view_details": "View details",
        "drives_group": "Enterprise Drives & SSD",
        "get_quote": "Get Quote",
        "page_suffix": " — Axirack",
        "tdk_tpl": "{title} from Axirack — B2B IT hardware exporter. "
                   "Contact us for current stock and price.",
    },
    "ru": {
        "stock_h": "Официальный каталог продукции",
        "stock_sub": "Продукция, которую мы сейчас поставляем на экспорт. "
                     "Актуальное наличие и цену уточняйте у нас.",
        "stock_count": "Позиций: {n}",
        "note_stock": "Актуальное наличие и цену уточняйте у нас.",
        "lbl_brand": "Бренд", "lbl_model": "Модель",
        "lbl_moq": "Мин. заказ", "lbl_lead": "Срок поставки",
        "lbl_payment": "Условия оплаты", "lbl_supply": "Возможности поставки",
        "lbl_origin": "Страна происхождения",
        "specs_h": "Технические характеристики",
        "desc_h": "Описание продукта",
        "related_h": "Похожие продукты",
        "view_details": "Подробнее",
        "drives_group": "Корпоративные диски и SSD",
        "get_quote": "Запросить цену",
        "page_suffix": " — Axirack",
        "tdk_tpl": "{title} — B2B-поставки ИТ-оборудования от Axirack. "
                   "Актуальное наличие и цену уточняйте у нас.",
    },
    "fa": {
        "stock_h": "کاتالوگ رسمی محصولات",
        "stock_sub": "محصولاتی که در حال حاضر در کاتالوگ صادراتی خود تأمین می‌کنیم. برای موجودی و قیمت فعلی با ما تماس بگیرید.",
        "stock_count": "تعداد محصولات: {n}",
        "note_stock": "برای موجودی و قیمت فعلی با ما تماس بگیرید.",
        "lbl_brand": "برند", "lbl_model": "مدل",
        "lbl_moq": "حداقل سفارش", "lbl_lead": "زمان تحویل",
        "lbl_payment": "شرایط پرداخت", "lbl_supply": "توان تأمین",
        "lbl_origin": "کشور سازنده",
        "specs_h": "مشخصات فنی",
        "desc_h": "توضیح محصول",
        "related_h": "محصولات مرتبط",
        "view_details": "مشاهده جزئیات",
        "drives_group": "هارد دیسک سازمانی و SSD",
        "get_quote": "دریافت قیمت",
        "page_suffix": " — Axirack",
        "tdk_tpl": "{title} — صادرکننده سخت‌افزار IT در قالب B2B از Axirack. برای موجودی و قیمت فعلی با ما تماس بگیرید.",
    },
}

ATTR_LABELS = {  # attrs dict key -> UI key
    "Brand Name": "lbl_brand",
    "Model Number": "lbl_model",
    "Minimum Order Quantity": "lbl_moq",
    "Delivery Time": "lbl_lead",
    "Payment Terms": "lbl_payment",
    "Supply Ability": "lbl_supply",
    "Place of Origin": "lbl_origin",
}

if __name__ == "__main__":
    from collections import Counter
    print("products:", len(STOCK))
    print("by category:", dict(CAT_COUNTS))
    print("brands:", Counter(p["brand"] or "(none)" for p in STOCK))
    no_img = [p["slug"] for p in STOCK if not p["images"]]
    no_tbl = [p["slug"] for p in STOCK if not p["tables"]]
    no_prose = [p["slug"] for p in STOCK if not p["prose"]]
    print("no images:", no_img)
    print("no tables:", no_tbl)
    print("no prose:", len(no_prose), no_prose[:5])
    dupes = [s for s, c in Counter(p["slug"] for p in STOCK).items() if c > 1]
    print("slug dupes:", dupes)
