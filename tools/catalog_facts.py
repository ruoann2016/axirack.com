# -*- coding: utf-8 -*-
"""
catalog_facts.py — the product specific facts that are shared by the three
language engines.

Why this module exists
----------------------
Several product families are published in the source catalogue with one
and the same specification table: the sixteen patch cords of the cabling
line share every table row and differ only in the connector pair, the
core count, the flame rating and the length — all of which live in the
title, not in the table.  The Russian and Persian bodies are built from
the category templates, so without these facts every sibling ended up with
the same text (measured similarity up to 1.000).

This module parses those elements out of the product payload and renders
them in the three site languages, so the English body (en_body.py) and the
localised body (l10n_body.py) speak about the very same machine in the
very same way.

Rules
-----
1. Every value comes from the product's own payload: the crawled title,
   the specification table, the trade attributes or the source file name.
   Nothing is invented.
2. No value introduces a number that is not already in the payload — the
   engines assert that themselves.
3. Technical identifiers (LC, SC, OS2, 9/125, LSZH, 10G, SFP28, DAC, L3 …)
   stay in their international spelling in all three languages.
"""

from __future__ import annotations

import re

LANGS = ("en", "ru", "fa")

_WS = re.compile(r"\s+")


def _clean(text):
    return _WS.sub(" ", str(text or "")).strip()


# =====================================================================
# 1. Parsers — everything is read out of the title or the table
# =====================================================================
_RE_CONN_PAIR = re.compile(r"\b([A-Z]{1,4}(?:/[A-Z]{3,4})?)\s*-\s*([A-Z]{1,4}(?:/[A-Z]{3,4})?)\b")
_RE_FIBRE_COUNT = re.compile(r"\b(Simplex|Duplex)\b", re.I)
_RE_FIBRE_TYPE = re.compile(r"\b((?:OS|OM)\d)\s*(\d+/\d+)\b", re.I)
_RE_FIBRE_MODE = re.compile(r"\b(single mode|multi mode|multimode|single-mode|multi-mode)\b", re.I)
_RE_FLAKE = re.compile(r"\b(LSZH-R|LSZH|OFNR|CMR|LS|PVC)\b", re.I)
_RE_LENGTH = re.compile(r"(\d+(?:\.\d+)?)\s?(m|cm)\b")
_RE_SPEED = re.compile(r"\b(\d{1,3}(?:\.\d{1,2})?G)\b")
_RE_KIND = re.compile(r"\b(DAC|AOC)\b")
_RE_PASSIVE = re.compile(r"\b(Passive|Active)\b")
_RE_POE = re.compile(r"\b(POE\b|PoE\+|POE\s*\d+W|PoE)", re.I)
_RE_LAYER = re.compile(r"\b(L2\+|L3|L2)\b")
_RE_PORTS = re.compile(r"\b(\d{1,3})\s*[- ]?(?:port|ports)\b", re.I)
_RE_SERIES = re.compile(r"\b([A-Z]{2,6}\d{3,6}[A-Z0-9-]*)\b")
_RE_PART = re.compile(r"\b([A-Z]{1,6}[0-9]{2,}[A-Z0-9-]*)\b")
_RE_MODEL_CODE = re.compile(r"\b([A-Za-z]{1,6}[0-9]{2,6}[A-Za-z0-9-]*)\b")

# Model codes that are not model codes.
_NOT_A_CODE = {
    "1000base", "100base", "10gbase", "gbasesr", "gbaseslx", "sfp10g",
    "qsfp10", "sff8431", "poe", "l3", "l2", "usb", "rj45", "cat6", "cat6a",
}

# What each connector type is.  The same dictionary is used by the English
# engine; the localised engines only need the names.
CONNECTOR_DESC = {
    "LC": "a Lucent Connector in the push-pull form, the termination used by most "
          "modern fibre patch panels and by the pluggable transceivers on the market",
    "SC": "a Square Connector with a square push-pull body, the termination still "
          "found in ODF closures and in older single-mode links",
    "ST": "a Straight Tip bayonet ferrule, the legacy multimode termination still "
          "seen in older campus and building riser installations",
    "FC": "a Ferrule Connector with a threaded ferrule that screws into the "
          "adapter, the termination of the older single-mode plant",
    "MPO": "a Multi-fiber Push On ferrule that terminates many fibres in one "
           "connector, used for high-density parallel links between patch panels",
    "RJ45": "a Registered Jack 45 connector, the eight-contact copper plug used "
            "by every Ethernet port",
    "SFP": "an SFP cage, the classic pluggable form factor for gigabit Ethernet links",
    "SFP+": "an SFP+ cage, the pluggable form factor used by gigabit Ethernet "
            "switches and servers",
    "SFP28": "an SFP28 cage, the pluggable form factor used by the newer "
             "high-speed Ethernet platforms",
    "QSFP+": "a QSFP+ cage, the quad form factor used on carrier and campus "
             "aggregation switches",
    "QSFP28": "a QSFP28 cage, the quad form factor used on modern spine and "
              "leaf switches",
    "QSFP56": "a QSFP56 cage, the quad form factor used on the newest core switches",
    "XFP": "an XFP cage, the older pluggable form factor still seen on legacy "
           "core switches",
}

# Flame rating of a jacket.
FLAME_DESC = {
    "LSZH": {"en": "the low-smoke, zero-halogen grade that building codes ask for "
                   "in public areas",
             "ru": "малодымный безгалогенный класс, который требуют строительные "
                   "нормы в общественных помещениях",
             "fa": "درجه‌ی کم‌دود و بدون هالوژن که در فضاهای عمومی الزامی است"},
    "LSZH-R": {"en": "the low-smoke, zero-halogen, armoured grade",
               "ru": "малодымный безгалогенный армированный класс",
               "fa": "درجه‌ی کم‌دود، بدون هالوژن و آرمور"},
    "LS": {"en": "the low-smoke grade", "ru": "малодымный класс",
           "fa": "درجه‌ی کم‌دود"},
    "OFNR": {"en": "the office-grade flame rating", "ru": "офисный класс стойкости",
             "fa": "درجه‌ی مقاومت حریق اداری"},
    "CMR": {"en": "the riser-grade flame rating", "ru": "класс стойкости для стояков",
            "fa": "درجه‌ی مقاومت حریق رایزر"},
    "PVC": {"en": "a PVC jacket", "ru": "оболочка из ПВХ",
            "fa": "روکش PVC"},
}

# What a given length is used for.
LENGTH_NOTE = {
    "0.3": {"en": "a lead that stays inside one cabinet",
            "ru": "кабель, который остаётся внутри одного шкафа",
            "fa": "کابلی که درون یک رک باقی می‌ماند"},
    "0.5": {"en": "a lead that stays inside one cabinet",
            "ru": "кабель, который остаётся внутри одного шкафа",
            "fa": "کابلی که درون یک رک باقی می‌ماند"},
    "1": {"en": "a lead for in-cabinet patching",
         "ru": "кабель для коммутации внутри шкафа",
         "fa": "کابلی برای پچ داخل رک"},
    "2": {"en": "a lead that reaches to the neighbouring cabinet",
         "ru": "кабель, достающий до соседнего шкафа",
         "fa": "کابلی که تا رک مجاور می‌رسد"},
    "3": {"en": "a lead that reaches to the neighbouring cabinet",
         "ru": "кабель, достающий до соседнего шкафа",
         "fa": "کابلی که تا رک مجاور می‌رسد"},
    "5": {"en": "a lead that crosses a rack aisle",
         "ru": "кабель, пересекающий проход между рядами стоек",
         "fa": "کابلی که از راهرو بین ردیف رک‌ها عبور می‌کند"},
    "10": {"en": "a lead for a room or ceiling pathway",
          "ru": "кабель для прокладки по помещению или над фальшполом",
          "fa": "کابلی برای مسیر سقفی یا داخل اتاق"},
    "15": {"en": "a lead for a floor or building riser run",
          "ru": "кабель для магистрали по этажу или стояку здания",
          "fa": "کابلی برای مسیر افقی یا رایزر ساختمان"},
    "20": {"en": "a lead for a building riser run",
          "ru": "кабель для магистрали в стояке здания",
          "fa": "کابلی برای مسیر رایزر ساختمان"},
    "30": {"en": "a lead for a building riser run",
          "ru": "кабель для магистрали в стояке здания",
          "fa": "کابلی برای مسیر رایزر ساختمان"},
    "40": {"en": "a lead for a building riser run",
          "ru": "кабель для магистрали в стояке здания",
          "fa": "کابلی برای مسیر رایزر ساختمان"},
    "50": {"en": "a lead for a building riser run",
          "ru": "кабель для магистрали в стояке здания",
          "fa": "کابلی برای مسیر رایزر ساختمان"},
    "100": {"en": "a lead for a campus backbone run",
            "ru": "кабель для магистрали кампуса",
            "fa": "کابلی برای بک‌بون شبکه‌ی کمپوس"},
}

# The connector name in the three languages.  The international abbreviation
# always stays in front, so a buyer can search for it.
CONNECTOR_NAME = {
    "en": {"LC": "LC (Lucent Connector)", "SC": "SC (Square Connector)",
           "ST": "ST (Straight Tip)", "FC": "FC (Ferrule Connector)",
           "MPO": "MPO (Multi-fiber Push On)", "RJ45": "RJ45 (Registered Jack 45)",
           "SFP": "SFP", "SFP+": "SFP+", "SFP28": "SFP28", "QSFP+": "QSFP+",
           "QSFP28": "QSFP28", "QSFP56": "QSFP56", "XFP": "XFP"},
    "ru": {"LC": "LC (Lucent Connector, разъём push-pull)",
           "SC": "SC (Square Connector, корпус push-pull)",
           "ST": "ST (Straight Tip, байонетный разъём)",
           "FC": "FC (Ferrule Connector, резьбовой разъём)",
           "MPO": "MPO (Multi-fiber Push On, многожильный разъём)",
           "RJ45": "RJ45 (Registered Jack 45)",
           "SFP": "SFP", "SFP+": "SFP+", "SFP28": "SFP28", "QSFP+": "QSFP+",
           "QSFP28": "QSFP28", "QSFP56": "QSFP56", "XFP": "XFP"},
    "fa": {"LC": "LC (Lucent Connector، کانکتور فشاری)",
           "SC": "SC (Square Connector، بدنه‌ی فشاری)",
           "ST": "ST (Straight Tip، کانکتور بایonet)",
           "FC": "FC (Ferrule Connector، کانکتور رزوه‌ای)",
           "MPO": "MPO (Multi-fiber Push On، کانکتور چندفیبری)",
           "RJ45": "RJ45 (Registered Jack 45)",
           "SFP": "SFP", "SFP+": "SFP+", "SFP28": "SFP28", "QSFP+": "QSFP+",
           "QSFP28": "QSFP28", "QSFP56": "QSFP56", "XFP": "XFP"},
}


# =====================================================================
# 2. Reading the product payload
# =====================================================================
def table_pairs(prod):
    """[(label, value)] of the crawled table, header row removed."""
    out = []
    seen = set()
    for tb in prod.get("tables") or []:
        if not tb:
            continue
        rows = tb
        if len(tb) > 1:
            head = tb[0]
            if len(head) > 1 and all(len(_clean(c)) <= 40 for c in head) \
                    and not head[0].strip().endswith(":"):
                rows = tb[1:]
        for row in rows:
            if not row:
                continue
            cells = [c for c in row if c is not None and _clean(c)]
            if not cells:
                continue
            pairs = []
            if len(cells) >= 4 and len(cells) % 2 == 0:
                ok = True
                for i in range(0, len(cells), 2):
                    if not _looks_like_label(cells[i]):
                        ok = False
                        break
                    pairs.append((_clean(cells[i]).rstrip(":").strip(), _clean(cells[i + 1])))
                if ok:
                    out.extend(pairs)
                    continue
            out.append((_clean(cells[0]).rstrip(":").strip(),
                        _clean(" ".join(cells[1:]))))
    # de-duplicate, keep the first occurrence
    res = []
    for label, value in out:
        if not label or not value:
            continue
        key = label.lower()
        if key in seen:
            continue
        seen.add(key)
        res.append((label, value))
    return res


def _looks_like_label(text):
    t = _clean(text)
    if not t:
        return False
    if t.endswith(":"):
        return True
    if len(t) > 40:
        return False
    return not re.search(r"\d", t)


def table_value(pairs, *labels):
    """The value of the first row whose label matches."""
    for want in labels:
        for label, value in pairs:
            if label.strip().lower() == want.lower():
                return value
    for want in labels:
        for label, value in pairs:
            if want.lower() in label.strip().lower():
                return value
    return ""


# Words that carry no information in a file name.
_DESIGNATION_STOP = {
    "to", "for", "with", "and", "of", "the", "a", "an", "in", "on", "new",
    "sale", "wholesale", "hot", "best", "price", "server", "system", "pc",
}


def listing_designation(prod):
    """The supplier's own wording of the listing, from the source file name.

    Several catalogues publish the same machine twice under two file names
    ('…-server-rack-server.html' and '…-server.html').  The tail of the file
    name is the only wording that tells the two listings apart, so it goes
    into the body of both.

    A single generic word is not a designation — it would only repeat
    itself on every page — so at least two meaningful words are required.
    """
    for key in ("file", "slug"):
        raw = _clean(prod.get(key))
        if not raw:
            continue
        stem = raw.rsplit("/", 1)[-1]
        if stem.lower().endswith(".html"):
            stem = stem[:-5]
        stem = re.sub(r"^sale-\d+-", "", stem)
        words = [w for w in re.split(r"[^A-Za-z]+", stem) if w]
        tail = []
        for w in reversed(words):
            if w.isdigit():
                continue
            if not re.search(r"[aeiouAEIOU]", w):
                continue
            tail.append(w.lower())
            if len(tail) >= 3:
                break
        tail.reverse()
        tail = [w for w in tail if w not in _DESIGNATION_STOP]
        if len(tail) >= 2:
            return " ".join(tail)
    return ""


# =====================================================================
# 3. The parsed facts
# =====================================================================
def parse(prod):
    """{key: value} — the elements that tell this model from its siblings."""
    title = _clean(prod.get("title"))
    pairs = table_pairs(prod)
    f = {}

    m = _RE_CONN_PAIR.search(title)
    if m:
        f["conn_a"] = m.group(1)
        f["conn_b"] = m.group(2)

    m = _RE_FIBRE_COUNT.search(title)
    if m:
        f["fibre_count"] = m.group(1).lower()

    m = _RE_FIBRE_TYPE.search(title)
    if m:
        f["fibre_type"] = "%s %s" % (m.group(1).upper(), m.group(2))

    m = _RE_FIBRE_MODE.search(title)
    if m:
        mode = m.group(1).lower().replace("-", " ")
        f["fibre_mode"] = "single" if mode.startswith("single") else "multi"

    m = _RE_FLAKE.search(title)
    if m:
        f["flame"] = m.group(1).upper()

    length = ""
    m = _RE_LENGTH.search(title)
    if m:
        unit = "m" if m.group(2).lower() == "m" else "cm"
        length = "%s %s" % (m.group(1), unit)
    if not length:
        raw = table_value(pairs, "Cable Length", "Length")
        m = _RE_LENGTH.search(raw)
        if m:
            unit = "m" if m.group(2).lower() == "m" else "cm"
            length = "%s %s" % (m.group(1), unit)
    if length:
        f["length"] = length

    m = _RE_SPEED.search(title)
    if m:
        f["speed"] = m.group(1)

    m = _RE_KIND.search(title)
    if m:
        f["cable_kind"] = m.group(1)

    m = _RE_PASSIVE.search(title)
    if m:
        f["passive"] = m.group(1).lower()

    if _RE_POE.search(title):
        f["poe"] = "yes"

    m = _RE_LAYER.search(title)
    if m:
        f["layer"] = m.group(1)

    m = _RE_PORTS.search(title)
    if m:
        f["ports_title"] = m.group(1)

    m = _RE_SERIES.search(title)
    if m:
        f["series"] = m.group(1)

    # form factor / mounting straight from the table
    mounting = table_value(pairs, "Mounting Methods", "Mounting", "Installation")
    if mounting:
        f["mounting"] = mounting
    form = table_value(pairs, "Form Factor/Height", "Product Model", "Form Factor",
                       "Shape / height", "Chassis")
    if form:
        f["form_factor"] = form
    # optical parameters
    for key, labels in (("wavelength", ("Wavelength", "Center Wavelength")),
                         ("reach", ("Reach", "Transmission Distance", "Max Reach",
                                    "Distance")),
                         ("connector", ("Connector", "Connector Type")),
                         ("switching", ("Switching Capacity", "Switching", "Backplane")),
                         ("ports", ("Ports", "Port", "Port Number", "Number of Ports")),
                         ("jacket", ("Jacket Material", "Jacket", "Flame Rating")),
                         ("interface", ("Fixed Interface", "Fixed Interfaces",
                                        "Interface", "Interface Type")),
                         ("slots", ("Slot", "Slots", "Slot Number")),
                         ("throughput", ("Throughput", "Performance", "Bandwidth")),
                         # tape libraries
                         ("slot_capacity", ("Slot Capacity",)),
                         ("cod", ("Capacity-on-Demand (CoD)", "Capacity on Demand")),
                         ("tape_drives", ("Tape Drive Type and Capacity",)),
                         ("rating", ("80 Plus Efficiency Rating",)),
                         ("scalability", ("Scalability / Density",)),
                         # storage arrays
                         ("scale_out", ("Maximum scale-out",)),
                         ("max_ssd", ("Maximum SSD",)),
                         ("max_drives", ("Maximum Drives per HA Pair (2 nodes)",)),
                         ("raw_capacity", ("Maximum Raw Capacity per HA Pair",
                                           "Raw maximum capacity within single enclosure")),
                         ("effective_capacity", ("Max Effective capacity [4]",
                                                 "Effective maximum capacity within "
                                                 "single enclosure 1")),
                         ("bandwidth", ("Maximum bandwidth (reads)",)),
                         ("response", ("Response times (reads)",)),
                         ("io_ports", ("Maximum I/O ports within a single enclosure",)),
                         ("chassis", ("Controller chassis form factor",
                                      "Controller Chassis Form factor")),
                         ("power", ("Power consumption (median)",)),
                         ("use_cases", ("Use cases",))):
        v = table_value(pairs, *labels)
        if v:
            f[key] = v

    # the model designation, read from the title
    for m in _RE_MODEL_CODE.finditer(title):
        code = m.group(1)
        if code.lower() in _NOT_A_CODE:
            continue
        if len(code) < 4:
            continue
        f["model_code"] = code
        break

    f["designation"] = listing_designation(prod)
    return f


# =====================================================================
# 4. Rendering the facts in the three languages
# =====================================================================
FACT_H = {
    "en": "Model details",
    "ru": "Особенности этой модели",
    "fa": "مشخصات این مدل",
}

FACT_LABEL = {
    "conn_pair": {"en": "Connector pair", "ru": "Пара разъёмов", "fa": "جفت کانکتور"},
    "fibre_count": {"en": "Core count", "ru": "Число волокон", "fa": "تعداد فیبر"},
    "fibre_type": {"en": "Fibre type", "ru": "Тип оптического волокна", "fa": "نوع فیبر نوری"},
    "flame": {"en": "Flame rating", "ru": "Класс пожарной стойкости оболочки",
              "fa": "درجه‌ی مقاومت حریق روکش"},
    "length": {"en": "Length", "ru": "Длина", "fa": "طول"},
    "speed": {"en": "Speed class", "ru": "Класс скорости", "fa": "رده‌ی سرعت"},
    "cable_kind": {"en": "Cable type", "ru": "Тип кабельной сборки", "fa": "نوع کابل"},
    "passive": {"en": "Signal mode", "ru": "Режим передачи сигнала", "fa": "حالت انتقال سیگنال"},
    "poe": {"en": "Power over Ethernet", "ru": "Питание по Ethernet",
            "fa": "تغذیه روی اترنت"},
    "layer": {"en": "Network layer", "ru": "Уровень сетевой модели", "fa": "سطح مدل شبکه"},
    "ports": {"en": "Port layout", "ru": "Состав портов", "fa": "ترکیب پورت‌ها"},
    "switching": {"en": "Switching capacity", "ru": "Коммутационная ёмкость",
                  "fa": "ظرفیت سوییچینگ"},
    "mounting": {"en": "Mounting", "ru": "Способ монтажа", "fa": "شیوه‌ی نصب"},
    "form_factor": {"en": "Form factor", "ru": "Форм-фактор", "fa": "فرم‌فاکتور"},
    "wavelength": {"en": "Wavelength", "ru": "Рабочая длина волны", "fa": "طول موجب کاری"},
    "reach": {"en": "Reach", "ru": "Дальность передачи", "fa": "برد انتقال"},
    "connector": {"en": "Connector", "ru": "Разъём", "fa": "کانکتور"},
    "jacket": {"en": "Jacket", "ru": "Материал оболочки", "fa": "جنس روکش"},
    "interface": {"en": "Interfaces", "ru": "Интерфейсы", "fa": "رابط‌ها"},
    "slots": {"en": "Slots", "ru": "Отсеков", "fa": "اسلات‌ها"},
    "throughput": {"en": "Throughput", "ru": "Производительность", "fa": "توان عبوری"},
    "series": {"en": "Series", "ru": "Серия", "fa": "سری"},
    "model_code": {"en": "Model designation", "ru": "Обозначение модели",
                   "fa": "کد مدل"},
    "slot_capacity": {"en": "Slot capacity", "ru": "Количество отсеков",
                      "fa": "ظرفیت اسلات"},
    "cod": {"en": "Capacity on demand", "ru": "Расширение по требованию",
            "fa": "ظرفیت توسعه‌پذیر"},
    "tape_drives": {"en": "Tape drives", "ru": "Ленточные приводы",
                    "fa": "درایوهای نواری"},
    "rating": {"en": "Efficiency rating", "ru": "Класс энергоэффективности",
               "fa": "رده‌ی بازدهی انرژی"},
    "scalability": {"en": "Density", "ru": "Плотность размещения",
                    "fa": "تراکم چیدمان"},
    "scale_out": {"en": "Maximum scale-out", "ru": "Максимальное масштабирование",
                  "fa": "بیشینه گسترش"},
    "max_ssd": {"en": "Maximum SSD count", "ru": "Максимум твердотельных накопителей",
                "fa": "بیشینه تعداد SSD"},
    "max_drives": {"en": "Maximum drives per pair", "ru": "Максимум накопителей в паре",
                   "fa": "بیشینه تعداد دیسک در هر جفت"},
    "raw_capacity": {"en": "Raw capacity", "ru": "Полезная ёмкость без сжатия",
                     "fa": "ظرفیت خام"},
    "effective_capacity": {"en": "Effective capacity", "ru": "Эффективная ёмкость",
                           "fa": "ظرفیت مؤثر"},
    "bandwidth": {"en": "Maximum bandwidth", "ru": "Максимальная пропускная способность",
                  "fa": "بیشینه پهنای باند"},
    "response": {"en": "Response time", "ru": "Время отклика", "fa": "زمان پاسخ"},
    "io_ports": {"en": "I/O ports per enclosure", "ru": "Порты ввода-вывода в шасси",
                 "fa": "پورت‌های I/O در هر شاسی"},
    "chassis": {"en": "Controller chassis", "ru": "Шасси контроллеров",
                "fa": "شاسی کنترلرها"},
    "power": {"en": "Power consumption", "ru": "Энергопотребление",
              "fa": "مصرف برق"},
    "use_cases": {"en": "Use cases", "ru": "Сценарии применения",
                  "fa": "سناریوهای کاربرد"},
    "designation": {"en": "Supplier listing", "ru": "Наименование позиции у поставщика",
                    "fa": "عنوان کالا در فهرست تأمین‌کننده"},
}

# The order in which the facts are printed.
FACT_ORDER = ("model_code", "conn_pair", "fibre_count", "fibre_type", "flame", "length",
              "speed", "cable_kind", "passive", "poe", "layer", "ports", "switching",
              "mounting", "form_factor", "wavelength", "reach", "connector", "jacket",
              "interface", "slots", "slot_capacity", "cod", "tape_drives", "rating",
              "scalability", "scale_out", "max_ssd", "max_drives", "raw_capacity",
              "effective_capacity", "bandwidth", "response", "io_ports", "chassis",
              "power", "use_cases", "series", "designation")


def _conn_name(lang, code):
    base = code.split("/")[0]
    return CONNECTOR_NAME.get(lang, {}).get(base, base)


def _conn_family(name):
    """'LC/UPC' -> ('LC', 'UPC polish')."""
    name = (name or "").strip()
    if "/" in name:
        base, polish = name.split("/", 1)
        return base, "%s polish" % polish.upper()
    return name, ""


def _connector_phrase(name):
    """The English description of one connector end."""
    base, polish = _conn_family(name)
    desc = CONNECTOR_DESC.get(base)
    if not desc:
        return ""
    if polish:
        desc += ", with %s" % polish
    return desc


def _value(lang, key, f):
    """The value of one fact in one language ('' when it does not apply)."""
    if key == "conn_pair":
        a, b = f.get("conn_a"), f.get("conn_b")
        if not a or not b:
            return ""
        return "%s — %s" % (_conn_name(lang, a), _conn_name(lang, b))
    if key == "fibre_count":
        v = f.get("fibre_count")
        if not v:
            return ""
        if lang == "ru":
            return "одноволоконный (Simplex)" if v == "simplex" else "двухволоконный (Duplex)"
        if lang == "fa":
            return "تک‌فیبر (Simplex)" if v == "simplex" else "دو‌فیبر (Duplex)"
        return v
    if key == "fibre_type":
        v = f.get("fibre_type")
        if not v:
            return ""
        mode = f.get("fibre_mode")
        if mode == "single":
            if lang == "ru":
                return "%s, одномодовое" % v
            if lang == "fa":
                return "%s تک‌مد" % v
            return "%s single-mode" % v
        if mode == "multi":
            if lang == "ru":
                return "%s, многомодовое" % v
            if lang == "fa":
                return "%s چندمد" % v
            return "%s multi-mode" % v
        return v
    if key == "flame":
        v = f.get("flame")
        if not v:
            return ""
        desc = FLAME_DESC.get(v, {}).get(lang, "")
        return "%s%s" % (v, (" — " + desc) if desc else "")
    if key == "length":
        v = f.get("length")
        if not v:
            return ""
        num, unit = v.split(" ", 1)
        if lang == "ru":
            return "%s %s" % (num, "м" if unit == "m" else "см")
        if lang == "fa":
            return "%s %s" % (num, "متر" if unit == "m" else "سانتی‌متر")
        return v
    if key == "speed":
        return f.get("speed", "")
    if key == "cable_kind":
        v = f.get("cable_kind")
        if not v:
            return ""
        if lang == "ru":
            return "DAC — пассивный медный twinax" if v == "DAC" else "AOC — активный оптический"
        if lang == "fa":
            return "DAC — کابل مسی توینکس" if v == "DAC" else "AOC — کابل نوری فعال"
        return "DAC (passive copper twinax)" if v == "DAC" else "AOC (active optical)"
    if key == "passive":
        v = f.get("passive")
        if not v:
            return ""
        if lang == "ru":
            return "пассивный" if v == "passive" else "активный"
        if lang == "fa":
            return "غیرفعال" if v == "passive" else "فعال"
        return v
    if key == "poe":
        if not f.get("poe"):
            return ""
        return {"en": "supported", "ru": "поддерживается",
                "fa": "پشتیبانی می‌شود"}[lang]
    if key == "layer":
        v = f.get("layer")
        if not v:
            return ""
        if lang == "ru":
            return "уровень %s" % v
        if lang == "fa":
            return "سطح %s" % v
        return "level %s" % v
    if key == "ports":
        v = f.get("ports")
        if not v:
            return ""
        return v
    if key == "switching":
        return f.get("switching", "")
    if key == "mounting":
        v = f.get("mounting", "")
        if not v:
            return ""
        low = v.lower()
        if lang == "ru":
            if "rack" in low:
                return "монтаж в стойку 19 дюймов"
            if "desktop" in low:
                return "настольный монтаж"
        if lang == "fa":
            if "rack" in low:
                return "نصب در رک 19 اینچ"
            if "desktop" in low:
                return "نصب رومیزی"
        return v
    if key == "form_factor":
        return f.get("form_factor", "")
    if key == "wavelength":
        return f.get("wavelength", "")
    if key == "reach":
        return f.get("reach", "")
    if key == "connector":
        return f.get("connector", "")
    if key == "jacket":
        return f.get("jacket", "")
    if key == "interface":
        return f.get("interface", "")
    if key == "slots":
        return f.get("slots", "")
    if key == "throughput":
        return f.get("throughput", "")
    if key == "series":
        return f.get("series", "")
    if key == "model_code":
        return f.get("model_code", "")
    for plain in ("slot_capacity", "cod", "tape_drives", "rating", "scalability",
                  "scale_out", "max_ssd", "max_drives", "raw_capacity",
                  "effective_capacity", "bandwidth", "response", "io_ports",
                  "chassis", "power", "use_cases"):
        if key == plain:
            return f.get(plain, "")
    if key == "designation":
        return f.get("designation", "")
    return ""


def bullets(lang, prod):
    """[(kind, text)] — the product specific facts, in the given language."""
    f = parse(prod)
    out = []
    for key in FACT_ORDER:
        val = _value(lang, key, f)
        if not val:
            continue
        label = FACT_LABEL.get(key, {}).get(lang, key)
        out.append(("li", "%s: %s." % (label, val)))
    return out


def facts_section(lang, prod):
    """[(kind, text)] — a heading plus the bullets, or [] when nothing is known."""
    items = bullets(lang, prod)
    if not items:
        return []
    return [("h", FACT_H[lang])] + items
