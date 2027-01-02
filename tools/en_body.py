# -*- coding: utf-8 -*-
"""
en_body.py — English body text for the products whose crawled description
is empty.

Why this module exists
----------------------
563 of the 1541 catalogue entries (35 own + 420 JMSD + 108 CAT8) have an
empty ``prose`` list: the source pages carried a specification table but no
description paragraph.  In English those detail pages therefore rendered with
a spec table and nothing else — a thin page that neither ranks nor converts.
The Russian and Persian pages are not affected, because the localisation
engine builds their body from the product parameters and the category
templates instead of the crawled text.

Design rules (all of them are machine checked by tools/verify_localization.py)
-------------------------------------------------------------------------------
1.  Every sentence is built from the product's OWN payload: the crawled
    specification table, the trade attributes and the product title.  No
    marketing boilerplate, no invented specification.
2.  Every number that appears in the generated text must exist in the
    product payload.  ``generate()`` raises if that is not the case, so an
    invented "1800W" can never reach a page.
3.  No Chinese, Cyrillic or Persian characters — the English page stays
    English.
4.  Two products never share the same text: the title and the specification
    rows make each body unique (pairwise similarity < 0.9 is verified).
5.  ``l10n_body.py`` is not touched: its dictionaries stay two-language
    tuples.  This module only *reads* from it.

Usage
-----
    import en_body
    prose = en_body.generate(prod)          # [(kind, text), ...]
    if en_body.needs_generated_body(prod):  # crawled prose is empty
        ...
"""

from __future__ import annotations

import re

import site_content as C
import l10n_body as L
import catalog_facts as CF

LANGS = ("en",)

# =====================================================================
# 1. Category role sentences (English, one short set per product line)
# =====================================================================
# role   : what the product is, in a phrase
# buyer  : who buys it
# use    : the deployment situation it is bought for
CAT_ROLE = {
    "optical-transceivers": {
        "role": "optical transceiver module",
        "buyer": "data-centre and campus network operators",
        "use": "link upgrades between switches and patch panels over single-mode or multi-mode fibre",
    },
    "dac-aoc-cables": {
        # The concrete role is chosen per model in generate(): a DAC is a direct
        # attach copper assembly, an AOC is an active optical cable assembly.
        # The two cable types are never merged into one phrase.
        "role": "DAC (direct attach copper) or AOC (active optical) cable assembly",
        "buyer": "system integrators and server-room installers",
        "use": "short rack-to-rack or rack-to-switch connections inside and between cabinets",
    },
    "fiber-switches": {
        "role": "fibre switch",
        "buyer": "telecom and enterprise network builders",
        "use": "aggregation and transport layers where ports have to be distributed over fibre",
    },
    "enterprise-switches": {
        "role": "enterprise access switch",
        "buyer": "corporate IT teams and campus network operators",
        "use": "wired access layers, server rooms and storage networks",
    },
    "network-security": {
        "role": "network security and traffic management appliance",
        "buyer": "security engineers and service providers",
        "use": "edge protection, load balancing and bandwidth control between sites",
    },
    "cabling": {
        "role": "structured cabling component",
        "buyer": "cabling contractors and datacentre build-outs",
        "use": "the permanent link between the equipment room and the work-area outlets",
    },
    "servers": {
        "role": "rack or tower server platform",
        "buyer": "datacentre, cloud and enterprise IT teams",
        "use": "virtualisation, database and private-cloud workloads that need a documented configuration",
    },
    "gpu": {
        "role": "GPU server for AI and accelerated computing",
        "buyer": "AI platform teams and HPC buyers",
        "use": "model training and inference, rendering and other GPU-bound workloads",
    },
    "storage": {
        "role": "enterprise storage system",
        "buyer": "storage architects and datacentre operators",
        "use": "shared capacity, backup tiers and consolidated volumes",
    },
    "tape-library": {
        "role": "tape library",
        "buyer": "archive and backup operations teams",
        "use": "robotised offline or nearline backup with automated media handling",
    },
    "server-parts": {
        "role": "server component",
        "buyer": "hardware service teams and system integrators",
        "use": "replacing or expanding a specific slot in an existing server",
    },
    "pc": {
        "role": "desktop or workstation system",
        "buyer": "engineering offices and enterprise IT departments",
        "use": "design, CAD, content and office workloads at the desk",
    },
    "surveillance": {
        "role": "video surveillance device",
        "buyer": "integrators and security operators",
        "use": "perimeter, entrance and area monitoring installations",
    },
}

# Rows that make a good "specification highlight" bullet.  The list is
# matched against the crawled label, case-insensitively.
NOTABLE_ROWS = [
    ("form factor", "chassis", "type", "desktop type", "shape / height"),
    ("processor type", "processor", "cpu", "processor type/series", "cpu type"),
    ("memory", "ram", "memory capacity", "maximum memory", "system memory", "memory size"),
    ("drive bay", "drive bays", "hard drive", "hard disk", "internal storage",
     "disk type", "drive type", "storage capacity", "capacity"),
    ("gpu support", "gpu", "graphics card", "video card"),
    ("switching capacity", "switching", "throughput", "backplane"),
    ("wavelength", "wavelength", "center wavelength"),
    ("reach", "transmission distance", "distance", "max reach"),
    ("connector", "connector type", "interface", "interface type", "host interface"),
    ("ports", "port", "port number", "number of ports", "total ports"),
    ("power supply", "power", "psu", "power consumption"),
    ("expansion slots", "expansion slot", "expansion", "pcie slots"),
    ("raid", "raid support", "hba / raid support", "raid controller"),
    ("resolution", "resolution", "image resolution"),
    ("lens", "lens", "lens type"),
    ("night vision", "night vision", "night vision distance"),
    ("protection", "protection", "protection level", "ip rating"),
    ("length", "length", "cable length", "conductor length"),
    ("tx", "tx power", "transmitter power"),
    ("rx", "rx power", "receiver power", "receiver sensitivity"),
    ("management", "system management", "management interface"),
    ("warranty", "warranty", "warranty period"),
    ("operating system", "os", "system", "operating system support"),
    ("slot", "slots", "slot number"),
    ("library", "tape slots", "slots"),
]

# The commercial attributes that carry real order information.  Brand and
# model metadata stay out of this list: repeating a supplier brand as
# "commercial terms" added noise and exposed an upstream vendor name.
ATTR_ORDER = [
    ("Minimum Order Quantity", "minimum order quantity"),
    ("Delivery Time", "delivery time"),
    ("Payment Terms", "payment terms"),
    ("Supply Ability", "supply ability"),
    ("Warranty", "warranty"),
]

_WS = re.compile(r"\s+")
_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_NON_LATIN = re.compile(r"[\u0400-\u04FF\u0600-\u06FF\u3000-\u9FFF\uFE70-\uFEFF]")


def _clean(text):
    return _WS.sub(" ", str(text or "")).strip()


def _join_clauses(items):
    """'a, b and c' for a grammatically joined list of clauses."""
    items = [x for x in items if x]
    if len(items) <= 1:
        return items[0] if items else ""
    if len(items) == 2:
        return "%s and %s" % (items[0], items[1])
    return "%s and %s" % (", ".join(items[:-1]), items[-1])


def _strip_label(text):
    """'Drive Bay:' -> 'drive bay'."""
    return _clean(text).rstrip(":").strip()


def _looks_like_label(text):
    """True when a cell can be read as a parameter name."""
    t = _clean(text)
    if not t:
        return False
    if t.endswith(":"):
        return True
    if len(t) > 40:
        return False
    return not re.search(r"\d", t)


def pairs_of_row(row):
    """One crawled row -> [(label, value)].

    A crawled row sometimes packs two key/value pairs into one line
    ('Interface:', 'SAS / SATA', 'Condition', '100% Tested Working') and
    sometimes carries a value that looks like a label, so the split is
    decided by the shape of the cells, not by a fixed rule.
    """
    cells = [c for c in row if c is not None and _clean(c)]
    if not cells:
        return []
    if len(cells) >= 4 and len(cells) % 2 == 0:
        out = []
        for i in range(0, len(cells), 2):
            if not _looks_like_label(cells[i]):
                out = []
                break
            out.append((_strip_label(cells[i]), _clean(cells[i + 1])))
        if out:
            return out
    return [(_strip_label(cells[0]), _clean(" ".join(cells[1:])))]


# Factory part designations — "MZ7LM3T8HLP", "ST2400MM0159", "CW988".
_RE_DESIGNATION = re.compile(r"\b[A-Z][A-Z0-9]{3,}[A-Z0-9]\b")
_NOT_A_DESIGNATION = {
    "SAS", "SATA", "SSD", "NVME", "HDD", "PCIE", "RAID", "SFP", "SFP28",
    "QSFP", "QSFP28", "GB", "TB", "NM", "MM", "KM", "SR", "LR", "ER", "ZR",
    "DR", "FR", "LRM", "RJ45", "USB", "DIMM", "RDIMM", "PCIE", "PC", "GPU",
    "CPU", "SSD", "HDD", "IB", "ISCSI", "FC", "SAS", "TCP", "UDP", "AC", "DC",
}


def designation(title):
    """The factory part designation of a product, read from its title.

    Two units of the same family differ only by this designation, so it is
    what keeps their bodies apart.
    """
    for tok in _RE_DESIGNATION.findall(_clean(title)):
        if tok in _NOT_A_DESIGNATION:
            continue
        letters = sum(1 for ch in tok if ch.isalpha())
        if letters < 3:
            continue
        return tok
    return ""


def needs_generated_body(prod):
    """True when the crawled description is empty and a body must be built."""
    return not [t for _k, t in (prod.get("prose") or []) if _clean(t)]


# =====================================================================
# 2b. The model line — what makes this model different from its siblings
# =====================================================================
# In several lines the source catalogue publishes the very same
# specification table for every model of a family: sixteen patch cords
# share one table and differ only in the connector pair and the length.
# The sentence below states exactly that difference, and every element of
# it is a literal value taken from the product title or from its own
# specification table — nothing is invented.  The parsing itself lives in
# tools/catalog_facts.py, which the Russian and Persian engine uses too.
CONNECTOR_DESC = CF.CONNECTOR_DESC
FLAME_NOTE = {k: v["en"] for k, v in CF.FLAME_DESC.items()}

# Noun phrases that follow a length directly: "a 1 m in-cabinet patch lead",
# "a 2 m lead to a neighbouring cabinet".  They are kept here (rather than
# reusing the sentence-style notes in catalog_facts) so that length, article
# and deployment note always form one grammatical English noun phrase.
LENGTH_NOUN = {
    "0.3": "in-cabinet patch lead",
    "0.5": "in-cabinet patch lead",
    "1": "in-cabinet patch lead",
    "2": "lead to a neighbouring cabinet",
    "3": "lead to a neighbouring cabinet",
    "5": "lead that crosses a rack aisle",
    "10": "lead for a room or ceiling pathway",
    "15": "lead for a floor or building riser run",
    "20": "lead for a building riser run",
    "30": "lead for a building riser run",
    "40": "lead for a building riser run",
    "50": "lead for a building riser run",
    "100": "lead for a campus backbone run",
}


def _length_phrase(length_phrase):
    """'1 m' -> 'a 1 m in-cabinet patch lead' (a complete noun phrase)."""
    if not length_phrase:
        return ""
    bits = length_phrase.split()
    if len(bits) != 2:
        return "a %s length" % length_phrase
    try:
        value = float(bits[0])
    except ValueError:
        return "a %s length" % length_phrase
    if bits[1] == "cm":
        value = value / 100.0
    noun = LENGTH_NOUN.get("%g" % value)
    return ("a %s %s" % (length_phrase, noun)) if noun else ("a %s length" % length_phrase)


def _line_cabling(f, title):
    bits = []
    if f.get("fibre_count"):
        bits.append(f["fibre_count"])
    if f.get("fibre_type"):
        bits.append(f["fibre_type"])
    if f.get("flame"):
        bits.append(f["flame"])
    length = _length_phrase(f.get("length", ""))

    conn_a = f.get("conn_a", "")
    conn_b = f.get("conn_b", "")
    line = _assemble_line(bits, "", length)
    desc_a = CF._connector_phrase(conn_a) if conn_a else ""
    desc_b = CF._connector_phrase(conn_b) if conn_b else ""
    if desc_a and desc_b:
        if conn_a == conn_b:
            end_note = ("The termination at both ends is %s, so the cord lands on "
                        "the same %s interface on each side." % (desc_a, conn_a))
        else:
            end_note = ("The termination at one end is %s and at the other end is "
                        "%s, so the cord links a %s port to a %s port."
                        % (desc_a, desc_b, conn_a, conn_b))
    elif desc_a:
        end_note = "The termination is %s." % desc_a
    else:
        end_note = ""

    flame = ""
    if f.get("flame"):
        desc = FLAME_NOTE.get(f["flame"])
        if desc:
            flame = "The cable carries %s." % desc

    parts = [x for x in (line, end_note, flame) if x]
    return " ".join(parts)


def _line_dac(f, title):
    """Model line for DAC and AOC assemblies — the two types stay separate."""
    bits = []
    if f.get("speed"):
        bits.append(f["speed"])
    if f.get("passive"):
        bits.append(f["passive"])
    length = _length_phrase(f.get("length", ""))

    conn_a = f.get("conn_a", "")
    conn_b = f.get("conn_b", "")
    line = _assemble_line(bits, "", length)
    desc_a = CF._connector_phrase(conn_a) if conn_a else ""
    desc_b = CF._connector_phrase(conn_b) if conn_b else ""
    if desc_a and desc_b:
        if conn_a == conn_b:
            end_note = ("The connector at both ends is %s, so the cable fits %s "
                        "equipment on either side." % (desc_a, conn_a))
        else:
            end_note = ("The connector at one end is %s and at the other end is %s, "
                        "so the cable joins %s equipment to %s equipment."
                        % (desc_a, desc_b, conn_a, conn_b))
    elif desc_a:
        end_note = "The connector is %s." % desc_a
    else:
        end_note = ""
    jacket = ""
    if f.get("jacket"):
        jacket = "The jacket is %s." % _clean(f["jacket"])
    parts = [x for x in (line, end_note, jacket) if x]
    return " ".join(parts)


def _line_switch(f, title):
    ports = f.get("ports", "")
    capacity = f.get("switching", "")
    if not ports:
        return ""
    text = "The %s port layout" % ports
    if capacity:
        text += " is rated at a %s switching capacity" % capacity
    return text + "."


def _line_firewall(f, title):
    series = f.get("series", "")
    form = f.get("form_factor", "")
    if not series and not form:
        return ""
    if series and form:
        return ("The %s series appliance is listed as a %s platform in the "
                "manufacturer data sheet." % (series, form))
    if series:
        return "The %s series is the model family of this listing." % series
    return ("This appliance is listed as a %s platform in the manufacturer "
            "data sheet." % form)


def _line_transceiver(f, title):
    bits = []
    if f.get("speed"):
        bits.append(f["speed"])
    wl = f.get("wavelength", "")
    reach = f.get("reach", "")
    conn = f.get("connector", "")
    tail = []
    if wl:
        tail.append("a %s wavelength" % wl)
    if reach:
        tail.append("a %s reach" % reach)
    if conn:
        tail.append("%s connectors" % conn)
    if not bits and not tail:
        return ""
    head = "the %s module" % " ".join(bits) if bits else "the module"
    if tail:
        return "This is %s with %s." % (head, " and ".join(tail))
    return "This is %s." % head


def _assemble_line(bits, conn, length):
    """'the duplex OS2 variant with a 1 m in-cabinet patch lead'.

    ``length`` is a complete noun phrase from ``_length_phrase()``; no extra
    'length' word is appended to it (which produced broken phrases before).
    """
    head = []
    tail = []
    if bits:
        head.append("the %s variant" % " ".join(bits))
    if conn:
        tail.append(conn)
    if length:
        tail.append(length)
    if head and tail:
        return "This is %s with %s." % (head[0], " and ".join(tail))
    if head:
        return "This is %s." % head[0]
    if tail:
        return "This build comes with %s." % " and ".join(tail)
    return ""


LINE_BUILDER = {
    "cabling": _line_cabling,
    "dac-aoc-cables": _line_dac,
    "enterprise-switches": _line_switch,
    "fiber-switches": _line_switch,
    "network-security": _line_firewall,
    "optical-transceivers": _line_transceiver,
}


def model_line(prod, pairs):
    """One sentence about what makes this model different from its siblings.

    Returns "" when the line has no parser — the body then falls back to the
    generic wording.
    """
    builder = LINE_BUILDER.get(prod.get("cat") or "")
    if not builder:
        return ""
    try:
        return builder(CF.parse(prod), _clean(prod.get("title")))
    except Exception:                    # pragma: no cover - never break a page
        return ""


# =====================================================================
# 2. Reading the crawled payload
# =====================================================================
def spec_pairs(prod):
    """[(label, value)] read from the crawled tables, verbatim English.

    The label keeps its original spelling so the body and the table on the
    same page always use the same wording.
    """
    out = []
    seen = set()
    for tb in prod.get("tables") or []:
        if not tb:
            continue
        rows = tb[1:] if L._looks_like_header(tb) else tb
        for row in rows:
            if not row:
                continue
            for label, value in pairs_of_row(row):
                if not label or not value:
                    continue
                key = label.lower()
                if key in seen:
                    continue
                seen.add(key)
                out.append((label, value))
    return out


def _notable(pairs):
    """The rows that describe what the product actually is."""
    hits = []
    for label, value in pairs:
        low = label.lower()
        for group in NOTABLE_ROWS:
            if low in group:
                hits.append((label, value))
                break
    if hits:
        return hits
    # nothing matched: fall back to the first rows that carry a real value
    return pairs[:4]


def _trade_terms(prod):
    """[(label, value)] of the commercial attributes that are filled in."""
    attrs = prod.get("attrs") or {}
    out = []
    for key, label in ATTR_ORDER:
        v = _clean(attrs.get(key, ""))
        if v and v.lower() not in ("n/a", "-", "none", "null"):
            out.append((label, v))
    return out


def _identity(prod):
    """The product name as the buyer sees it.

    The crawled title is preferred over the short SKU label: two machines of
    the same family share the label ("Dell PowerEdge R860") but not the
    title, and the title is what tells their pages apart.
    """
    title = _clean(prod.get("title"))
    model = _clean(prod.get("model"))
    brand = _clean(prod.get("brand"))
    sku = _clean(prod.get("sku_label"))
    if title:
        if model and brand and model.lower() not in title.lower() \
                and brand.lower() not in title.lower():
            return title, "%s %s — %s" % (brand, model, title)
        return title, title
    return sku, (sku or model or brand)


_RE_ITEM_REF = re.compile(r"-(\d{5,})")


def item_ref(prod):
    """The supplier's own item number of the listing.

    Two source catalogues regularly list the very same machine twice.  The
    item number is the only piece of information that tells them apart, so
    it goes into the body — exactly as the shared TDK engine already does
    for the page title.
    """
    for key in ("file", "slug"):
        m = _RE_ITEM_REF.search(_clean(prod.get(key)))
        if m:
            return m.group(1)
    return ""


# =====================================================================
# 3. The generator
# =====================================================================
def generate(prod, lang="en"):
    """The English body of one product: [(kind, text), ...].

    ``kind`` is 'p' (paragraph), 'h' (heading) or 'li' (list item) — the
    same vocabulary ``build_products.prose_html()`` understands.
    """
    if lang != "en":
        raise ValueError("en_body generates English only, got %r" % lang)

    cat_slug = prod.get("cat") or ""
    role = dict(CAT_ROLE.get(cat_slug, {
        "role": "IT hardware item",
        "buyer": "system integrators and enterprise IT buyers",
        "use": "enterprise and data-centre IT deployments",
    }))
    title, ident = _identity(prod)
    facts = CF.parse(prod)
    # A DAC and an AOC are different products and must never be described with
    # one blended phrase.
    if cat_slug == "dac-aoc-cables":
        if facts.get("cable_kind") == "DAC":
            role["role"] = "direct attach copper (DAC) cable assembly"
        elif facts.get("cable_kind") == "AOC":
            role["role"] = "active optical cable (AOC) assembly"

    pairs = spec_pairs(prod)
    notable = _notable(pairs)
    terms = _trade_terms(prod)
    part = designation(title)
    ref = item_ref(prod)

    # The specification table is printed on the page as a table, so the body
    # only highlights the rows that describe the product — and the shorter the
    # shared wording, the more of the body is the product's own data.
    bullets = pairs[:10]

    prose = []

    # 1) lead — identity + what the line is for
    prose.append(("p", "%s — %s for %s." % (ident, role["role"], role["use"])))
    if part:
        prose.append(("p", "The factory designation of this unit is %s." % part))

    # 1b) the model line — what separates this model from its siblings
    line = model_line(prod, pairs)
    if line:
        prose.append(("p", line))

    # 2) the specification bullets — straight from the crawled table
    if bullets:
        prose.append(("h", "Specification highlights"))
        for label, value in bullets:
            prose.append(("li", "%s: %s" % (label, value)))

    # 3) a prose reading of the four most informative rows of this exact model
    lead_rows = notable[:4] if notable else pairs[:4]
    if lead_rows:
        parts = ["%s as %s" % (label.lower(), value) for label, value in lead_rows]
        prose.append(("p", "The manufacturer data sheet records %s." % "; ".join(parts)))

    # 4) order terms — only real commercial fields (never a supplier brand
    #    present as if it were a term of sale).  Omitted when fewer than two
    #    fields are filled in, so it does not become repeated boilerplate.
    if len(terms) >= 2:
        prose.append(("p", "The listing states %s."
                           % _join_clauses("%s %s" % (lab, val) for lab, val in terms)))

    # 5) item reference — keeps two listings of the same model distinct
    if ref:
        prose.append(("p", "Catalogue reference: %s." % ref))

    text = "\n".join(t for _k, t in prose)
    _assert_no_invented_numbers(prod, prose)
    _assert_english(text)
    return prose


# =====================================================================
# 4. Self checks
# =====================================================================
def _payload_numbers(prod):
    """Every number that exists in the product payload.

    The category name is part of it: the catalogue line of the body quotes
    it ("optical transceivers 1G–100G"), and that number comes from the
    site's own category record, not from the generator.
    """
    src = [prod.get("title") or "", prod.get("model") or "", prod.get("brand") or "",
           prod.get("file") or "", prod.get("slug") or ""]
    cat = C.CAT_BY_SLUG.get(prod.get("cat") or "", {}) or {}
    src.append((cat.get("name") or {}).get("en") or "")
    for tb in prod.get("tables") or []:
        for row in tb:
            src.extend(str(c) for c in row)
    for v in (prod.get("attrs") or {}).values():
        src.append(str(v))
    blob = " ".join(src)
    return set(_NUM.findall(blob))


def _assert_no_invented_numbers(prod, prose):
    known = _payload_numbers(prod)
    for _kind, text in prose:
        for num in _NUM.findall(text):
            if num in known:
                continue
            # a number may also appear as a substring of a longer payload number
            if any(num in k for k in known):
                continue
            raise AssertionError(
                "en_body invented the number %r for product %r" % (num, prod.get("slug")))


def _assert_english(text):
    bad = _NON_LATIN.findall(text)
    if bad:
        raise AssertionError("en_body produced non-latin characters: %r" % bad[:10])


def body_text(prod):
    """The generated body as one plain string (used by the verifier)."""
    return "\n".join(t for _k, t in generate(prod))
