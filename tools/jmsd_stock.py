# -*- coding: utf-8 -*-
"""
Extended-catalog data module — integrates the crawled extended stock catalog
(1346 products + 8084 images) into the static site.

Reads (read-only):  ref/competitor-crawl/jmsd_products_full.json
                    ref/competitor-crawl/jmsd_images/        (8084 jpg files)

Exposes:
  STOCK       list of product dicts (file, title, slug, cat, brand, model,
              attrs, sku_label, images, local_images, tables, prose)
  BY_CAT      {cat_slug: [product, ...]}
  CAT_COUNTS  {cat_slug: n}
  EXT_CATS    the five site categories this catalog feeds
  UI          per-language UI strings for the extended list & detail pages
  IMG_DIR     crawl image source dir
  ASSET_BASE  asset dir under site/ ("assets/products_jmsd")
"""
import html as html_mod
import json
import os
import re
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRAWL_DIR = os.path.join(ROOT, "ref", "competitor-crawl")
IMG_DIR = os.path.join(CRAWL_DIR, "jmsd_images")
ASSET_BASE = "assets/products_jmsd"

EXT_CATS = ("servers", "storage", "server-parts", "pc", "gpu")

ATTR_ORDER = ["Brand Name", "Model Number", "Minimum Order Quantity",
              "Delivery Time", "Payment Terms", "Supply Ability", "Place of Origin"]
# crawled attr keys arrive with random casing ("brand", "Place Of Origin", ...)
ATTR_ALIAS = {
    "brand name": "Brand Name", "brand": "Brand Name", "brandname": "Brand Name",
    "model number": "Model Number", "model": "Model Number",
    "place of origin": "Place of Origin",
    "minimum order quantity": "Minimum Order Quantity", "moq": "Minimum Order Quantity",
    "delivery time": "Delivery Time",
    "payment terms": "Payment Terms",
    "supply ability": "Supply Ability",
}


# ---------------------------------------------------------------- text utils
class _TextGrab(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buf = []

    def handle_data(self, data):
        self.buf.append(data)


def strip_tags(fragment):
    p = _TextGrab()
    p.feed(str(fragment))
    return html_mod.unescape(" ".join("".join(p.buf).split())).strip()


def _cell(v):
    """Normalize a table cell: strip markup, collapse whitespace, drop junk."""
    v = strip_tags(v)
    if v.lower() in ("checkbox", ""):
        return ""
    # never leak crawled price fragments into our pages
    v = re.sub(r"(?:US\$|\$|USD\s?|EUR\s?)\s*\d[\d,.]*", " ", v)
    return re.sub(r"\s+", " ", v).strip()


# supplier company-profile boilerplate (leaked into crawled text/tables) —
# must never appear on our site: it names the source company
COMPANY_JUNK_RE = re.compile(
    r"jinma|guangtian|runze|co\.?\s*,?\s*ltd|co\.?,?\s*ltd\."
    r"|established\s+in\s+(?:19|20)\d{2}"
    r"|subsidiary|branch\s+of|headquarter"
    r"|central\s+(?:direct\s+)?procurement|government\s+procurement"
    r"|was\s+founded", re.I)

# delivery-time promises (24h wording) and crawled price fragments must not
# reach our pages either
PROMISE_RE = re.compile(r"(?<![A-Za-z0-9\-])24\s*(?:h\b|hours?)", re.I)
PRICE_RE = re.compile(r"\bprice\b", re.I)


# ---------------------------------------------------------------- prose cleaning
def _split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _strip_leading_kv(t):
    """Drop key:value fragments glued to the start of the cleaned text."""
    while True:
        m = re.match(r"[A-Z][A-Za-z0-9 &/()#+.'\-]{1,40}:\s[^:]{0,120}?\s+(?=[A-Z])", t)
        if m:
            t = t[m.end():]
            continue
        m = re.match(r"[A-Z][A-Za-z0-9 &/()#+.'\-]{1,40}:\s+", t)
        if m:
            t = t[m.end():]
            continue
        break
    return t


def clean_prose(text):
    """Clean the crawled detail text into display paragraphs.

    The crawl keeps the whole detail-page text: breadcrumb/nav junk, supplier
    attr boilerplate, 'Get Best Price' CTAs, price lines, alibaba CSS junk and
    duplicated spec dumps. Everything that already lives in the spec tables is
    dropped here — remaining readable sentences become the description.
    """
    t = text or ""
    i = t.find("Product Description")
    if i >= 0:
        t = t[i + len("Product Description"):]
    # alibaba decorate CSS blocks
    t = re.sub(r"#detail_decorate_root[^{}#]*\{[^}]*\}", " ", t)
    t = re.sub(r"#detail_decorate_root\S*", " ", t)
    t = re.sub(r"\.magic-\d+\S*", " ", t)
    # keyword-highlight spam segment (ends at the next key:value dump)
    t = re.sub(r"Highlight:.*?(?=[A-Z][A-Za-z0-9 &/()#+.'\-]{1,40}:\s|$)", " ", t, flags=re.S)
    # key:value spec runs — duplicated in the spec tables, remove iteratively
    prev = None
    while prev != t:
        prev = t
        t = re.sub(r"[A-Z][A-Za-z0-9 &/()#+.'\-]{1,40}:\s[^:]{0,160}?"
                   r"(?=\s*[A-Z][A-Za-z0-9 &/()#+.'\-]{1,40}:\s|$)", " ", t)
    # boilerplate / CTA / price junk
    for junk in ("Get Best Price", "Payment & Shipping Terms", "Minimum Order Quantity",
                 "Packaging Details", "Supply Ability", "Company Profile", "About Us",
                 "Products Status", "item value", "Product Description",
                 "Products Description"):
        t = t.replace(junk, " ")
    t = re.sub(r"(?:US\$|\$|USD\s?)\d[\d,.]*", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    # the crawl truncates at 4000 chars — trim to the last sentence boundary
    ends = list(re.finditer(r"[.!?] ", t))
    if ends:
        t = t[:ends[-1].end()].strip()
    elif len(t) < 80:
        return []
    t = _strip_leading_kv(t)
    # paragraph split: ~3 sentences per paragraph, skip near-empty tails
    # and any sentence carrying supplier company-profile boilerplate
    sents = [s for s in _split_sentences(t)
             if len(s) >= 25
             and not COMPANY_JUNK_RE.search(s)
             and not PROMISE_RE.search(s)
             and not PRICE_RE.search(s)]
    paras = []
    for i in range(0, len(sents), 3):
        chunk = " ".join(sents[i:i + 3]).strip()
        if chunk:
            paras.append(chunk)
    return paras


# ---------------------------------------------------------------- brand / model
BRAND_RES = [
    ("Dell", r"\b(?:d-?ell|de\s?ll|dells)\b"),
    ("Lenovo", r"\b(?:len-?ovo|len\s?ovo|lenovos)\b"),
    ("HPE", r"\bhpe\b"),
    ("HP", r"\bhp\b"),
    ("Supermicro", r"\bsuper\s?micro\b"),
    ("Inspur", r"\binsp?ur\b"),
    ("NetApp", r"\bnetapp\b|\bunity\b|\baff\b|\bfas\b"),
    ("IBM", r"\bibm\b"),
    ("Huawei", r"\bhuawei\b"),
    ("H3C", r"\bh3c\b"),
    ("xFusion", r"\bxfusion\b"),
    ("Gooxi", r"\bgooxi\b"),
    ("NVIDIA", r"\bnvidia\b"),
    ("AMD", r"\bamd\b"),
    ("Intel", r"\bintel\b|\bin\s?tel\b"),
    ("Samsung", r"\bsamsung\b"),
    ("Seagate", r"\bseagate\b"),
    ("Western Digital", r"\bwestern\s+digital\b"),
    ("Micron", r"\bmicron\b"),
    ("Kingston", r"\bkingston\b"),
    ("Cisco", r"\bcisco\b"),
    ("Juniper", r"\bjuniper\b"),
    ("Solidigm", r"\bsolidigm\b"),
    ("Kioxia", r"\bkioxia\b"),
    ("Fujitsu", r"\bfujitsu\b"),
    ("ITBK", r"\bitbk\b"),
    ("Quanta", r"\bquanta\b"),
    ("Tyan", r"\btyan\b"),
    ("Gigabyte", r"\bgigabyte\b"),
    ("ASUS", r"\basus\b"),
    ("MSI", r"\bmsi\b"),
    ("Acer", r"\bacer\b"),
    ("Oracle", r"\boracle\b"),
    ("Eaton", r"\beaton\b"),
    ("Mellanox", r"\bmellanox\b"),
    ("LSI", r"\blsi\b"),
    ("Adaptec", r"\badaptec\b"),
    ("Broadcom", r"\bbroadcom\b"),
    ("VMware", r"\bvmware\b"),
    ("Microsoft", r"\bmicrosoft\b"),
]
BRAND_COMPILED = [(name, re.compile(pat, re.I)) for name, pat in BRAND_RES]

_BRAND_WORDS = ("dell|hpe|hp|lenovo|lenovos|ibm|inspur|huawei|netapp|supermicro|"
                "intel|amd|nvidia|samsung|seagate|micron|kingston|cisco|juniper|"
                "xfusion|gooxi|solidigm|kioxia|fujitsu|wd|emc|oracle|quanta|tyan|"
                "gigabyte|asus|msi|acer|microsoft|vmware|adaptec|lsi|avago|"
                "mellanox|brocade|broadcom|qlogic|raritan|eaton|apc|"
                "thinksystemserver")
_MODEL_STOP = re.compile(
    r"^(?:" + _BRAND_WORDS +
    r"|server|servers|rack|rackmount|rackable|storage|gpu|graphics|card|cards|"
    r"computer|computers|notebook|laptop|desktop|workstation|mini|tower|switch|"
    r"switches|with|for|and|new|newest|original|used|odm|oem|customized|custom|"
    r"high|end|enterprise|data|center|network|pc|support|supports|equipped|"
    r"chassis|case|barebone|system|price|best|hot|sale|stock|ready|to|ship|in|"
    r"good|quality|fast|delivery|the|a|of|processor|processors|memory|ram|"
    r"ddr4|ddr3|ssd|hdd|sata|sas|nvme|port|ports|inch|power)$", re.I)
_LINE_NAMES = {"poweredge", "proliant", "thinksystem", "thinkserver", "thinkpad",
               "thinkcentre", "thinkstation", "elitebook", "probook", "zbook",
               "powerstore", "powervault", "precision", "latitude", "optiplex",
               "ideapad", "legion", "netfinity", "fas", "aff", "unity", "vnx",
               "isilon", "primergy", "xeon", "epyc", "opteron", "ryzen", "core",
               "rtx", "quadro", "tesla", "geforce", "firepro", "radeon", "atom",
               "celeron", "pentium", "gold", "silver", "bronze", "platinum",
               "max", "flex", "grid"}
_MODELISH = re.compile(r"^[A-Za-z][A-Za-z]*\d[\w\-]*$")
_GENISH = re.compile(r"^(?:gen|g|v|e|mk|series|s|m)\s?\d+[a-z]*$", re.I)


def find_brand(title):
    """Earliest known brand mention in the title -> (span, canonical_name) or None."""
    hits = []
    for name, rx in BRAND_COMPILED:
        m = rx.search(title)
        if m:
            hits.append((m.start(), m.end(), name))
    if not hits:
        return None
    hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
    s, e, name = hits[0]
    return (s, e), name


def find_model(title, brand_span=None):
    """Extract a model number from the title (tokens after the brand).

    Conservative: only tokens found in the title are used; returns '' when no
    credible model token is present. Never invents anything.
    """
    tokens = [(m.group(0).strip(".-"), m.start(), m.end())
              for m in re.finditer(r"[A-Za-z0-9][A-Za-z0-9\.\-]*", title)]
    start = 0
    if brand_span:
        start = next((i for i, (t, s, e) in enumerate(tokens) if s >= brand_span[1]), len(tokens))
    window = tokens[start:start + 16]
    line_i, model_i = None, None
    for i, (t, s, e) in enumerate(window):
        low = t.lower()
        if not t:
            continue
        if low in _LINE_NAMES:
            line_i = i
            continue
        if _MODELISH.match(t):
            model_i = i
            break
        if _GENISH.match(t) and line_i is not None:
            model_i = i
            break
        if t[0].isdigit() or _MODEL_STOP.match(t):
            continue
        if line_i is not None:      # unknown word right after a line name -> give up
            break
        continue                    # leading junk, keep scanning
    if model_i is None:
        return ""
    first = line_i if line_i is not None else model_i
    parts = [window[i][0] for i in range(first, model_i + 1)]
    j = model_i + 1
    if j < len(window) and _GENISH.match(window[j][0]):
        parts.append(window[j][0])
    return " ".join(parts)


def _normalize_attrs(raw):
    """Random-cased crawled attrs -> canonical ATTR_ORDER dict, empties dropped."""
    out = {}
    for k, v in (raw or {}).items():
        canon = ATTR_ALIAS.get(str(k).strip().lower())
        v = strip_tags(v)
        if canon and v:
            out[canon] = v
    return {k: out.get(k, "") for k in ATTR_ORDER}


def make_slug(slug, used):
    """De-duplicate crawled slugs (19 pairs share one) — append -2, -3 ..."""
    if slug not in used:
        used.add(slug)
        return slug
    n = 2
    while "%s-%d" % (slug, n) in used:
        n += 1
    slug = "%s-%d" % (slug, n)
    used.add(slug)
    return slug


# ---------------------------------------------------------------- load
def _load():
    with open(os.path.join(CRAWL_DIR, "jmsd_products_full.json"), encoding="utf-8") as f:
        raw_products = json.load(f)

    stock, used = [], set()
    for p in raw_products:
        attrs = _normalize_attrs(p.get("attrs"))
        brand = attrs.get("Brand Name", "")
        bspan = None
        if not brand:
            b = find_brand(p["title"])
            if b:
                bspan, brand = b
        model = attrs.get("Model Number", "") or find_model(p["title"], bspan)
        sku_label = (brand + " " + model).strip() if model else p["title"]
        images = list(p.get("images") or [])
        # main image (ps*.jpg) always first — crawled order guarantees this
        prose = [("p", t) for t in clean_prose(p.get("description_text") or "")]
        tables = []
        for tb in p.get("description_tables") or []:
            rows = []
            for row in tb:
                cells = [_cell(c) for c in row]
                cells = [c for c in cells if c]
                if not cells:
                    continue
                joined = " ".join(cells)
                if COMPANY_JUNK_RE.search(joined) or PROMISE_RE.search(joined) \
                        or PRICE_RE.search(joined):
                    continue      # drop supplier-boilerplate / promise / price rows
                rows.append(cells)
            if rows:
                tables.append(rows)
        stock.append({
            "file": p["file"],
            "title": p["title"],
            "slug": make_slug(p["slug"], used),
            "cat": p["category"],
            "brand": brand,
            "model": model,
            "attrs": attrs,
            "sku_label": sku_label,
            "images": images,                      # original filenames (flat asset dir)
            "local_images": images,
            "tables": tables,
            "prose": prose,
        })
    return stock


# v13: 85 exact-duplicate SKUs (identical title/sku_label/attrs/tables/prose to a
# retained sibling; each is already a 301 source in ref/seo-geo/redirect-map.json).
# Keeping them would recreate duplicate detail pages on every rebuild.
EXACT_DUP_DROP_SLUGS = frozenset({
    'sale-37838387-proliant-4u-hpe-rack-server-hpe-dl580-gen10-xeon-gold-6148-p-2',
    'sale-37838527-customized-proliant-dl345-gen10-hpe-rack-server-dimm-ilo-ddr-2',
    'sale-37838544-xeon-gold-5218-cpu-dl580-gen10-hpe-proliant-ilo-4u-server-cu-2',
    'sale-37838558-intel-xeon-e5-2600-hpe-rack-server-proliant-ml110-gen9-v3-v4-2',
    'sale-37838573-5u-hpe-rack-server-proliant-ml150-gen-9-supports-e5-2600-v3--2',
    'sale-37838736-business-inspur-data-storage-server-nf5466m6-4u-dual-channel-2',
    'sale-37838795-odm-original-inspur-gpu-server-xeon-gold-5318h-2u-rackmount-',
    'sale-37838825-scalable-original-inspur-gpu-server-custom-rackmount-server-',
    'sale-37838879-r730xd-server-e5-2600v3-v4-new-2u-server-rack-server-enterpr',
    'sale-37838910-r730xd-server-e5-2600v3-v4-new-2u-server-rack-server-enterpr',
    'sale-37839096-poweredge-t40-server-2224g-8gecc-1t-dvdrw-tower-server-rack-',
    'sale-37839169-high-quality-5u-gpu-power-edge-t440-server-chassis',
    'sale-37839195-r720xd-r720-16sff-server-rack-server-enterprise-rackmount-se',
    'sale-37839196-poweredge-r720-e5-2620v2-8g-300-g-h310-dvd-server-rack-serve',
    'sale-37839361-manufacturer-price-storage-poweredge-r540-server',
    'sale-37839400-server-poweredge-r7525-2u-rack-server-amd-epyc-7642-processo',
    'sale-37839424-d-ell-poweredge-r740-3204-8g-600g-sas-10k-h750-dvd-495w-2-5--2',
    'sale-37839478-24x32gb-h740p-poweredge-r740-server-intel-xeon-2u-2-6230r-10',
    'sale-37839487-2933mhz-r640-poweredge-gpu-server-64gb-dual-socket-intel-xeo',
    'sale-37839571-delle-poweredge-r450-r650-r750-r750xa-r350-server-rack-serve',
    'sale-37840282-original-4-socket-huawei-gpu-server-pro-2488h-v5-sata-raid',
    'sale-37840327-professional-ecc-visualization-gpu-graphics-card-nvidia-rtx-',
    'sale-37840328-quadro-nvidia-rtx-a4000-gaming-16gb-gddr6-graphics-cards-for-2',
    'sale-37840536-gpu-nvidia-rtx-a4000-16gb-computer-graphics-card-oem',
    'sale-37840654-high-end-engineering-workstation-laptop-elitebook-830-g9-i5--2',
    'sale-37840665-high-end-custom-workstation-laptop-elitebook-840g9-i5-1240p--2',
    'sale-37840709-odm-office-workstation-laptop-computer-elitebook-840-g9-i7-1-2',
    'sale-37840723-commercial-workstation-laptop-computer-hp-probook-340-g7-i3--2',
    'sale-37840729-windows-10-14inch-cad-workstation-laptop-computer-core-i5-8g-2',
    'sale-37840849-original-tower-workstation-computer-dell-5820-tower-workstat',
    'sale-37840861-original-dell-desktop-tower-workstation-computer-cpu-intel-x',
    'sale-37840866-oem-graphics-precision-5820-tower-workstation-i9-10900x',
    'sale-37840872-desktop-tower-workstation-computer-dells-t7920-3204-processo-2',
    'sale-37840885-thinkstation-p350-tower-workstation-computer-t400-4g-oem',
    'sale-37840939-sata-laptop-hard-disk-500gb-6tb-ssd-internal-hard-drive-rack',
    'sale-37840971-desktop-3-5-sata-hdd-hard-disk-2tb-4tb-8tb-for-enterprise-se-2',
    'sale-37840990-laptop-hdd-server-hard-disk-drives-300g-500gb-sas-2-5-10k-ra',
    'sale-37841016-rohs-desktop-server-memory-ram-ddr4-16gb-2400mhz-rack-server',
    'sale-37841405-oem-20mb-intel-xeon-gold-6126-cpu-6130-6132-6133-14-nanomete',
    'sale-37841421-used-server-microprocessor-cpus-intel-xeon-srfpq-24-core-gol',
    'sale-37841471-original-intel-xeon-silver-4208-2-1-ghz-processor-server-cpu',
    'sale-37841503-server-cpu-xeon-intel-3204-1-90-ghz-gold-6336y-2-4ghz-oem',
    'sale-37841542-desktop-lga-1700-cpu-core-i5-intel-processor-six-core-18mb-r',
    'sale-37841549-four-cores-desktop-server-microprocessor-intel-core-i5-10105',
    'sale-37841625-original-intel-eight-core-server-workstation-xeon-e5-v4-8mb',
    'sale-37841632-original-new-wave-5270m6-2u-gpu-rackmount-computer-intel-xeo',
    'sale-37841642-thinksystem-sr650-rack-work-station-server-intel-xeon-silver',
    'sale-37841643-dual-core-desktop-rackmount-storage-server-network-xeon-h3c--2',
    'sale-50619978-h-pe-proliant-dl380-g10-nas-server-server-dl380-gen10-rack-s',
    'sale-50619989-poweredge-r650-intel-xeon-processor-1u-rack-server-enterpris',
    'sale-51629325-delle-poweredge-r7625-amd-cpu-2u-synology-de-ll-network-serv',
    'sale-51876871-poweredge-r7615-server-built-scalability-multiple-network-in',
    'sale-52000684-original-brand-poweredge-r6715-rack-server-1u-xeon-processor',
    'sale-52055551-poweredge-r470-unprecedented-single-socket-server-with-optim',
    'sale-52055607-poweredge-r470-rack-server-for-internet-computer-data-storag',
    'sale-52055631-poweredge-r470-unprecedented-single-socket-server-with-optim',
    'sale-52159576-lenovo-thinksystem-big-memory-32g-ddr4-550w-10-pcie-2u-sr658',
    'sale-52159578-new-l-enovo-thinksystem-sr658-rack-mounted-server-intel-xeon',
    'sale-52159597-new-lenovos-thinksystem-sr658-rack-mounted-server-intel-xeon',
    'sale-52159602-brand-new-2u-sr658-rack-server-sr658-enterprise-rackmount-se',
    'sale-52159613-dedicated-lenovo-thinksystem-sr658-2u-rack-computer-server-r',
    'sale-52159633-pre-owned-sr658-up-to-2-2th-intel-xeon-scalable-processor-pl',
    'sale-52159639-2u-new-len-ovo-sr658-rack-server-thinksytem-sr658-stock-ente',
    'sale-52159644-lenovo-thinksystem-sr658-equipped-with-xeon-intel-2cpu-super-2',
    'sale-52665521-lenovo-expandable-processor-platinum-intel-xeon-cpu-sr868-4u',
    'sale-52819410-lenovo-server-st558-system-storage-website-network-nas-compu',
    'sale-53093325-wholesale-dell-server-ram-server-rack-computer-server-me5024',
    'sale-53093352-original-new-dell-powervault-me5024-2u-rack-storage-array-la',
    'sale-53093362-storage-powervault-me5-me5024-2u-array-data-storage-for-dell',
    'sale-53093424-original-new-release-powervault-me5-storage-me5024-3-84t-sas',
    'sale-53093460-original-dell-storage-powervaul-me5024-24sff-san-cloud-for-d',
    'sale-53105754-unity-xt380-hybrid-flash-storage-new-2u-rack-size-with-ssd-u',
    'sale-53190505-brand-new-original-nf5270m6-rack-server-nf5270m6',
    'sale-53190519-internet-server-price-oem-inspur-nf5270m6-win-web-hosting-se',
    'sale-53190534-second-hand-inspur-nf5270m6-server-2u-rack-server-inspur-ser',
    'sale-53190649-inspur-nf5270m6-rack-server-1u-2u-4u-with-xeon-processor-64g-2',
    'sale-53190679-oem-inspur-nf5270m6-2022-data-center-2u-server-rack-used-int',
    'sale-53196381-inspur-nf3120m5-server-4-3-5-2224-16g-2tb-sata-2-ge-400w-rai',
    'sale-53201058-hpe-proliant-dl385-gen11-8sff-configure-to-order-server-for-',
    'sale-53212509-hpe-proliant-dl385-gen10-gen10plus-gen11-amd-epyc-7452-proce',
    'sale-53233393-hpe-proliant-dl360-gen11-2u-rack-server-for-ai-computing-ser',
    'sale-53595284-powerstore-1200t-all-flash-array-1200tb-enterprise-storage',
    'sale-53604979-dell-poweredge-r960-4u-rack-server-with-intel-xeon-gold-proc',
    'sale-53604990-dell-poweredge-r6725-1u-rack-server-with-amd-epyc-9005-proce',
    'sale-53613625-h3c-r4900-dual-core-desktop-server-with-64gb-memory-rack-ser',
})

STOCK = [p for p in _load() if p["slug"] not in EXACT_DUP_DROP_SLUGS]  # noqa: E305
BY_CAT = {}
for _p in STOCK:
    BY_CAT.setdefault(_p["cat"], []).append(_p)
CAT_COUNTS = {k: len(v) for k, v in BY_CAT.items() if k in EXT_CATS}
PRODUCT_BY_SLUG = {p["slug"]: p for p in STOCK}


def gallery_images(prod, include_gallery=True):
    """Image list for a detail page: all photos, or only the ps*.jpg main image."""
    if include_gallery:
        return prod["local_images"]
    return [f for f in prod["local_images"] if f.startswith("ps")]


def product_dir():
    return ASSET_BASE


# ---------------------------------------------------------------- UI strings
UI = {
    "en": {
        "ext_h": "Extended Stock List",
        "ext_sub": "More items from our extended export catalog. "
                   "Contact us for current stock and price.",
        "ext_count": "SKUs listed: {n}",
        "jdesc_tpl": "{title} in the {cat} extended stock list from Axirack "
                     "— B2B IT hardware exporter. Contact us for current stock and price.",
        "jtitle_tpl": "{title} | {cat} — Axirack",
        "cat_models": "Our extended stock list covers {n}+ {cat} models — "
                      "contact us for current stock and price.",
        "models_suffix": " | {n}+ Models",
    },
    "ru": {
        "ext_h": "Расширенный каталог продукции",
        "ext_sub": "Дополнительные позиции из нашего расширенного экспортного каталога. "
                   "Актуальное наличие и цену уточняйте у нас.",
        "ext_count": "Позиций: {n}",
        "jdesc_tpl": "{title} в расширенном каталоге {cat} от Axirack "
                     "— B2B-поставки ИТ-оборудования. Актуальное наличие и цену уточняйте у нас.",
        "jtitle_tpl": "{title} | {cat} — Axirack",
        "cat_models": "В нашем расширенном каталоге более {n} моделей категории "
                      "«{cat}» — уточняйте наличие и цену.",
        "models_suffix": " | {n}+ моделей",
    },
    "fa": {
        "ext_h": "کاتالوگ گسترده",
        "ext_sub": "سایر محصولات کاتالوگ صادراتی گسترده ما. برای موجودی و قیمت فعلی با ما تماس بگیرید.",
        "ext_count": "تعداد محصولات: {n}",
        "jdesc_tpl": "{title} در فهرست موجودی گسترده {cat} از Axirack — صادرکننده سخت‌افزار IT در قالب B2B. برای موجودی و قیمت فعلی با ما تماس بگیرید.",
        "jtitle_tpl": "{title} | {cat} — Axirack",
        "cat_models": "کاتالوگ گسترده ما بیش از {n} مدل {cat} دارد — برای موجودی و قیمت با ما تماس بگیرید.",
        "models_suffix": " | بیش از {n} مدل",
    },
}


if __name__ == "__main__":
    from collections import Counter
    print("products:", len(STOCK))
    print("by category:", dict(CAT_COUNTS))
    print("brands:", Counter(p["brand"] or "(none)" for p in STOCK).most_common(12))
    print("with model:", sum(1 for p in STOCK if p["model"]))
    no_img = [p["slug"] for p in STOCK if not p["images"]]
    no_tbl = [p["slug"] for p in STOCK if not p["tables"]]
    no_prose = [p["slug"] for p in STOCK if not p["prose"]]
    print("no images:", len(no_img), "no tables:", len(no_tbl), "no prose:", len(no_prose))
    dupes = [s for s, c in Counter(p["slug"] for p in STOCK).items() if c > 1]
    print("slug dupes:", dupes)
    own = set()
    import product_stock as PS
    own = set(PS.PRODUCT_BY_SLUG)
    print("slug overlap with own catalog:", set(PRODUCT_BY_SLUG) & own)
