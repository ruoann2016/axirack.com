# -*- coding: utf-8 -*-
"""
build_search_index.py — v15 站内搜索：构建期 JSON 索引 + /search/ 三语页面 + 客户端检索。

为什么是纯静态方案
------------------
零后端、零第三方依赖：构建期把全站可搜索内容（产品 / 博客 / 信任页 / 常规页）
导出为每语言一份 JSON 索引，/search/ 页面用纯 vanilla JS（assets/js/search.js）
懒加载索引并本地检索。型号（keywords）命中的产品排在最前。

数据源（全部只读 import / 只读读取 site/ 已构建页面，不臆造任何内容）
----------------------------------------------------------------
* 产品   tools/product_stock.py + jmsd_stock.py + cat8_stock.py +
         extra2_stock.py + ntx_stock.py 的 STOCK（title/url/category/
         keywords 来自 SKU 数据；title 与 hint 优先读取 site/ 里已构建
         详情页的真实 <title> 与 meta description——三语标题、
         " (2)" 去重编号与本地化描述全部与线上页面一致）
* 博客   tools/build_blog.py ARTICLES（en 全文标题，ru/fa 落地页标题）
* 信任页 tools/build_trust_pages.py PAGE_SPECS（faq/ 等 6 路径三语标题与简介）
* 常规页 tools/site_content.py TDK（首页 / 产品 / 解决方案 / 分类 / About /
         Contact 等三语标题与描述）

v17 搜索召回修复（本轮改动）
--------------------------
用户实测：/search/ 搜 "firewall" 只命中 supplier 页。根因：USG 等产品索引的
title/hint 是模板拼接（"USG6500E Series | — Security"），keywords 只有型号/品牌，
详情页正文里的领域词（firewall / NGFW / VPN …）完全丢失。本轮三项修复（只动本
脚本，不改 site/ 页面与 gh-repo/）：

  1. 正文真实词提取：读每条产品已构建详情页 HTML 的 <main> 正文（剔除 g-stock
     交叉销售区块，避免把其它类目词串进来），在一个**人工维护的领域词表**
     DOMAIN_WORDS（en/ru/fa 各 20~40 个真实通用词，如 firewall、rack server、
     межсетевой экран、فایروال）范围内做**整词**匹配，命中的词追加进该记录的
     keywords。禁止臆造：只有正文真实出现的词才会加入，且每条最多追加 8 个。
  2. 类目主题词兜底：CAT_TOPICS 把类目 slug 映射到人工维护的真实领域词
     （如 network-security → firewall ngfw utm vpn load balancer，三语各自维护），
     并入该类目全部产品记录以及对应类目页记录的 keywords（与正文提取取并集）。
     即使某产品正文词表未覆盖，类目兜底也能保证搜 "firewall" 出全部 6 款 USG。
  3. 索引 title 展示清洗：产品索引 title 形如 "USG6500E Series | — Security"、
     "Dell PowerEdge R6515 1U Single-Socket — Servers"，尾部 " — X" 是模板拼接的
     类目残片。_clean_title() 在**索引展示层**把这类尾段剥掉（X 必须精确等于
     DEBRIS_TAILS 中的类目残片词才剥），只留主体；站点页面 HTML 本身不动。

search.js 无需改动：keywords 一直是空格分隔字符串，body/类目词直接并入该字段；
追加词走既有的 keyword 权重通道，检索行为与 v16 完全兼容。meta.v 哈希会因
记录内容变化而更新（属预期，缓存自动失效重建）。

输出（默认 site/，可用 --out-dir 覆盖）
--------------------------------------
  {out}/assets/search/index-{lang}.json          每语言一份索引（顶部带 meta：
                                                 {"v": 记录体 SHA256 前 10 位,
                                                 "generated": 构建日期, "lang": …}，
                                                 供 search.js 的 localStorage 缓存
                                                 做哈希校验；>2MB 自动去掉产品
                                                 hint；>2.5MB 自动按分片 manifest
                                                 重新导出）
  {out}/search/index.html  /ru/search/  /fa/     三语搜索页（noindex,follow）
  {out}/assets/js/search.js                      检索脚本（每次构建重写，
                                                 因此 rebuild --clean 后仍会回归）
                                                 v16：关键词 <mark> 高亮（纯 DOM
                                                 API，查询词永不进 innerHTML）、
                                                 三层拼写容错（西里尔同形字母归一
                                                 化 / 西里尔→拉丁转写变体 /
                                                 keywords 编辑距离≤1，均排在精确
                                                 命中之后且仅在精确命中<5条时启用
                                                 模糊层）、localStorage 索引缓存
                                                 （哈希一致直接用缓存，不一致或
                                                 无 meta 的旧索引当作 miss）。

安全：本脚本从不修改 site/ 以外的构建产物，不触碰 gh-repo/，可重复执行（幂等）。
用法：
    python tools/build_search_index.py                 # 输出到 site/
    python tools/build_search_index.py --out-dir tmp/  # 局部自测，不污染 site/
    python tools/build_search_index.py --help          # 只打印本说明
"""
from __future__ import annotations

import argparse
import hashlib
import html as html_mod
import json
import os
import re
import sys
from datetime import date

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

import site_content as C
import build_site as B
import build_products as BP
import product_stock as PS
import build_trust_pages as TP
from jmsd_stock import STOCK as JMSD_STOCK
from cat8_stock import STOCK as CAT8_STOCK
from extra2_stock import STOCK as EXTRA2_STOCK
from ntx_stock import STOCK as NTX_STOCK

LANGS = C.LANGS                       # ("en", "ru", "fa")
TODAY = date.today().isoformat()
SEARCH_PATH = "search/"

# 产品数据源：与构建链一致的四个 stock 模块（own / 竞品扩展 / cat8 / ntx / 单款）
PRODUCT_SOURCES = (PS.STOCK, JMSD_STOCK, CAT8_STOCK, EXTRA2_STOCK, NTX_STOCK)

# 体积策略：单文件优先；超过 2MB 先去掉产品 hint；仍超过 2.5MB 改分片 manifest
SIZE_DROP_HINT = 2.0 * 1024 * 1024
SIZE_SHARD = 2.5 * 1024 * 1024
SHARD_TARGET = 1.0 * 1024 * 1024
HINT_MAX = 120

TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
DESC_RE = re.compile(r'<meta name="description" content="(.*?)"', re.S | re.I)


# ---------------------------------------------------------------- v17 domain words
# 人工维护的领域词表（en/ru/fa 各 ~40 个真实通用词）。这些词只会作为**正文提取
# 的候选范围**——只有详情页正文里真实出现（整词匹配）的词才会进 keywords，
# 词表本身绝不直接写入索引。俄/波词按正文实际写法维护（波斯语 ZWNJ 已归一
# 成空格；俄语正文里拉丁词 firewall 实测高频出现，一并保留候选）。
DOMAIN_WORDS = {
    "en": [
        "firewall", "ngfw", "utm", "vpn", "load balancer", "switch", "ethernet",
        "poe", "transceiver", "sfp", "qsfp", "dac", "aoc", "patch cord",
        "patch panel", "fiber optic cable", "rack server", "blade server",
        "gpu server", "ai server", "workstation", "nas", "storage array",
        "ssd", "hdd", "nvme", "tape library", "lto", "backup", "camera",
        "cctv", "nvr", "video surveillance", "power supply", "rack", "chassis",
        "motherboard", "raid controller", "network card", "cpu",
    ],
    "ru": [
        "межсетевой экран", "firewall", "vpn", "коммутатор", "маршрутизатор",
        "сервер", "rack server", "gpu server", "рабочая станция", "workstation",
        "схд", "хранилище", "san", "hdd", "gpu",
        "ленточная библиотека", "lto", "резервное копирование", "камера",
        "видеонаблюдение", "nvr", "трансивер", "оптический модуль", "dac",
        "aoc", "патч-корд", "патч-панель", "кабель", "блок питания", "шасси",
        "материнская плата", "сетевая карта",
    ],
    "fa": [
        "فایروال", "firewall", "vpn", "سوییچ", "روتر", "rack server",
        "gpu server", "ایستگاه کاری", "workstation", "سامانه ذخیره سازی",
        "ssd", "hdd", "gpu",
        "کتابخانه نوار", "lto", "پشتیبان گیری", "دوربین", "دوربین مداربسته",
        "nvr", "ماژول نوری", "ترنسیور", "dac", "aoc", "پچ کورد", "پچ پنل",
        "شاسی", "مادربرد", "کارت شبکه", "کامپیوتر",
    ],
}

# 类目 → 主题词兜底（人工维护的真实领域词）。并入该类目全部产品记录与类目页
# 记录的 keywords，与正文提取取并集——保证类目核心词必中（如 network-security
# 的全部产品必含 firewall，即使某条正文恰好没提）。
CAT_TOPICS = {
    "en": {
        "servers": ["rack server", "gpu server", "blade server"],
        "gpu": ["gpu server", "ai server"],
        "storage": ["nas", "san", "storage array", "ssd", "hdd"],
        "tape-library": ["tape library", "lto", "backup"],
        "surveillance": ["camera", "cctv", "nvr", "video surveillance"],
        "optical-transceivers": ["transceiver", "sfp", "qsfp"],
        "dac-aoc-cables": ["dac", "aoc"],
        "fiber-switches": ["switch", "ethernet", "sfp"],
        "enterprise-switches": ["switch", "ethernet", "poe"],
        "network-security": ["firewall", "ngfw", "utm", "vpn", "load balancer"],
        "cabling": ["patch cord", "patch panel", "fiber optic cable"],
        "server-parts": ["cpu", "motherboard", "raid controller", "network card",
                         "power supply"],
        "pc": ["workstation", "desktop pc", "mini pc"],
    },
    "ru": {
        "servers": ["сервер", "rack server", "gpu server"],
        "gpu": ["gpu", "gpu server", "ai server"],
        "storage": ["схд", "хранилище", "nas", "san", "ssd", "hdd"],
        "tape-library": ["ленточная библиотека", "lto", "резервное копирование"],
        "surveillance": ["камера", "видеонаблюдение", "nvr"],
        "optical-transceivers": ["трансивер", "оптический модуль", "sfp", "qsfp"],
        "dac-aoc-cables": ["dac", "aoc"],
        "fiber-switches": ["коммутатор", "ethernet", "sfp"],
        "enterprise-switches": ["коммутатор", "ethernet", "poe"],
        "network-security": ["межсетевой экран", "файрвол", "firewall", "ngfw",
                             "utm", "vpn"],
        "cabling": ["патч-корд", "патч-панель", "кабель"],
        "server-parts": ["контроллер", "материнская плата", "сетевая карта",
                         "блок питания"],
        "pc": ["рабочая станция", "компьютер"],
    },
    "fa": {
        "servers": ["سرور", "rack server", "gpu server"],
        "gpu": ["gpu", "gpu server", "ai server"],
        "storage": ["ذخیره سازی", "سامانه ذخیره سازی", "ssd", "hdd"],
        "tape-library": ["کتابخانه نوار", "lto", "پشتیبان گیری"],
        "surveillance": ["دوربین", "دوربین مداربسته", "nvr"],
        "optical-transceivers": ["ماژول نوری", "ترنسیور", "sfp", "qsfp"],
        "dac-aoc-cables": ["dac", "aoc"],
        "fiber-switches": ["سوییچ", "ethernet", "sfp"],
        "enterprise-switches": ["سوییچ", "ethernet", "poe"],
        "network-security": ["فایروال", "firewall", "ngfw", "utm", "vpn"],
        "cabling": ["پچ کورد", "پچ پنل", "کابل"],
        "server-parts": ["کنترلر", "مادربرد", "کارت شبکه", "منبع تغذیه"],
        "pc": ["ایستگاه کاری", "کامپیوتر"],
    },
}

# 关键词追加上限（条/记录），控制索引体积
EXTRA_WORDS_CAP = 8

# 产品索引 title 的类目残片尾段（人工核对自线上 title 实测值，三语各自维护）。
# "USG6500E Series | — Security" / "Dell PowerEdge R6515 — Servers" / fa
# "… — ذخیره‌سازی"。_clean_title 只剥"恰好等于残片词"的尾段，主体保留。
DEBRIS_TAILS = {
    "en": {"parts", "servers", "storage", "pcs", "gpu & ai", "switches",
           "optics", "surveillance", "cables", "cabling", "security", "tape"},
    "ru": {"комплектующие", "серверы", "хранилище", "пк", "gpu и ии",
           "коммутаторы", "оптика", "наблюдение", "кабели", "скс",
           "безопасность", "ленты"},
    "fa": {"قطعات", "سرور", "ذخیره سازی", "رایانه", "gpu و ai", "سوییچ",
           "اپتیک", "نظارت", "کابل", "کابل کشی", "امنیت", "نوار"},
}
# 尾段分隔符：".*?(?: | — | — )tail$" —— 贪婪取最后一个分隔符
DEBRIS_SEP_RE = re.compile(r"^(.+?)(?:\s*\|\s*—\s*|\s+—\s+)(\S.*)$", re.S)

# 详情页正文提取：取 <main>，剔除 g-stock 交叉销售区块（防跨类目词串场）
G_STOCK_RE = re.compile(r'<div class="grid g-stock">.*?</section>', re.S | re.I)
MAIN_TAG_RE = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>",
                         re.S | re.I)
# 正文领域词整词匹配（预编译；ZWNJ 归一在文本侧完成）
_WORD_RES = {}


def _word_matchers(lang):
    """Precompiled whole-word regexes for this language's domain vocabulary."""
    if lang not in _WORD_RES:
        _WORD_RES[lang] = [
            (w, re.compile(r"(?<!\w)" + re.escape(w) + r"(?!\w)"))
            for w in DOMAIN_WORDS[lang]
        ]
    return _WORD_RES[lang]


def _body_text(site_dir, lang, path):
    """Lowercased plain text of the built detail page's <main> (g-stock removed).

    Persian ZWNJ is normalized to a plain space so vocabulary entries written
    with regular spaces match real page text. Returns "" when page is missing.
    """
    fp = os.path.join(site_dir, B.file_path(lang, path).replace("/", os.sep))
    if not os.path.isfile(fp):
        return ""
    with open(fp, encoding="utf-8") as f:
        raw = f.read()
    i = raw.find("<main")
    if i < 0:
        return ""
    j = raw.find("</main>", i)
    seg = raw[i:j] if j > i else raw[i:]
    seg = G_STOCK_RE.sub(" ", seg)
    text = html_mod.unescape(" ".join(MAIN_TAG_RE.sub(" ", seg).split())).lower()
    return text.replace("\u200c", " ")


def _body_words(lang, text):
    """Domain words genuinely present in the body text (whole-word, in vocab order)."""
    return [w for w, rx in _word_matchers(lang) if rx.search(text)]


def _clean_title(raw, lang):
    """Strip the template category-debris tail from a product title for display.

    "USG6500E Series | — Security" -> "USG6500E Series";
    "… 2.5-inch 12GB - — Parts"    -> "… 2.5-inch 12GB".
    The tail is removed ONLY when it exactly equals a known category fragment
    (DEBRIS_TAILS); real titles ending in similar wording are left intact.
    Non-product titles are never passed through here.
    """
    t = _display_title(raw)
    tails = DEBRIS_TAILS[lang]
    for _ in range(3):                          # defensive: chained debris
        m = DEBRIS_SEP_RE.match(t)
        if not m:
            break
        tail = m.group(2).strip().replace("\u200c", " ").lower()
        if tail in tails:
            t = m.group(1).rstrip(" |—-")
        else:
            break
    return t


def _kw_has(kw_string, word):
    """True when `word` (single token or space-separated phrase) is already a
    keyword of the record for dedup purposes: whole-keyword match where each
    boundary is a token edge, so "rack" also counts once "rack server" exists."""
    return (" " + word + " ") in (" " + kw_string + " ")


def _kw_exact(kw_string, word):
    """Strict form of _kw_has used by the traceability audit: `word` must be a
    standalone token run ("rack" does NOT match inside "rack server")."""
    return re.search(r"(?<!\S)" + re.escape(word) + r"(?!\S)", kw_string) is not None


def audit_untraceable(lang, kw, base_kw, body, topics):
    """Return appended domain words in `kw` that cannot be traced to any real
    source: the page body (whole-word match), the category fallback topics, or
    the stock-derived baseline keywords. Multi-word entries are checked as
    phrases; single tokens are explained when they occur only as part of a
    traceable multi-word entry (e.g. "rack" inside appended "rack server")."""
    topics = set(topics)

    def traceable(w):
        if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", body):
            return True
        return w in topics or _kw_exact(base_kw, w)

    toks = kw.split()
    phrases = [v for v in DOMAIN_WORDS[lang] if " " in v]
    singles = [v for v in DOMAIN_WORDS[lang] if " " not in v]
    bad = []
    for v in phrases:
        if _kw_has(kw, v) and not traceable(v):
            bad.append(v)
    for i, t in enumerate(toks):
        if t in bad or t not in singles:
            continue
        explained = False
        for v in phrases:
            vt = v.split()
            for off in range(len(vt)):          # head or tail of the phrase
                start = i - off
                if start < 0 or vt[off] != t:
                    continue
                if toks[start:start + len(vt)] == vt and traceable(v):
                    explained = True
                    break
            if explained:
                break
        if not explained and not traceable(t):
            bad.append(t)
    return bad


def _merge_keywords(kw_string, extra):
    """Append up to EXTRA_WORDS_CAP new domain words after the model tokens."""
    added = 0
    for w in extra:
        if added >= EXTRA_WORDS_CAP:
            break
        if not _kw_has(kw_string, w):
            kw_string = (kw_string + " " + w).strip()
            added += 1
    return kw_string


# ---------------------------------------------------------------- i18n
# 搜索 UI 文案：三语齐全，与 site_content.UI / PS.UI 的 l10n 风格一致。
# 页头占位符（SEARCH_PH / SEARCH_ARIA）定义在 build_site.header() 旁，
# 搜索页复用同一份，保证两处文案永远一致。
SEARCH_UI = {
    "en": {
        "page_title": "Search — Axirack",
        "page_desc": ("Search 1,400+ SKUs of servers, switches, optical transceivers, "
                      "DAC/AOC cables, drives and parts, plus buying guides and buyer "
                      "information."),
        "h1": "Search",
        "lead": ("Find products by part number, model or category — or search our "
                 "buying guides and buyer information."),
        "btn": "Search",
        "results_for": "{n} results for \u201c{q}\u201d",
        "no_results": ("Nothing found for \u201c{q}\u201d. Try a part number or "
                       "brand + model, or contact us directly:"),
        "no_results_hint": ("We reply with availability and pricing, usually the same "
                            "business day."),
        "load_error": "The search index could not be loaded. Please contact us directly:",
        "g_products": "Products",
        "g_blog": "Blog",
        "g_info": "Information",
        "google_more": "Search axirack.com on Google",
        "more_note": ("Showing the top {shown} of {total} results. Refine your query "
                      "or search on Google:"),
        "contact_wa": "WhatsApp",
        "contact_tg": "Telegram",
        "approx_badge": "approximate match",
    },
    "ru": {
        "page_title": "Поиск — Axirack",
        "page_desc": ("Поиск по каталогу Axirack: серверы, коммутаторы, оптические "
                      "трансиверы, кабели DAC/AOC, диски и комплектующие, а также "
                      "статьи и информация для покупателей."),
        "h1": "Поиск",
        "lead": ("Найдите продукцию по артикулу, модели или категории — или найдите "
                 "статьи и информацию для покупателей."),
        "btn": "Найти",
        "results_for": "Результатов по запросу «{q}»: {n}",
        "no_results": ("По запросу «{q}» ничего не найдено. Укажите артикул или "
                       "производителя и модель — или свяжитесь с нами напрямую:"),
        "no_results_hint": ("Отвечаем с наличием и ценами, как правило в течение "
                            "рабочего дня."),
        "load_error": ("Не удалось загрузить поисковый индекс. Свяжитесь с нами "
                       "напрямую:"),
        "g_products": "Продукты",
        "g_blog": "Блог",
        "g_info": "Информация",
        "google_more": "Искать axirack.com в Google",
        "more_note": ("Показаны первые {shown} из {total} результатов. Уточните "
                      "запрос или выполните поиск в Google:"),
        "contact_wa": "WhatsApp",
        "contact_tg": "Telegram",
        "approx_badge": "приблизительное совпадение",
    },
    "fa": {
        "page_title": "جستجو — Axirack",
        "page_desc": ("جستجو در کاتالوگ Axirack: سرور، سوییچ، ماژول نوری، کابل DAC/AOC، "
                      "هارد و قطعات، به‌همراه مقالات و راهنمای خرید."),
        "h1": "جستجو",
        "lead": ("محصولات را بر اساس پارت‌نامبر، مدل یا دسته‌بندی پیدا کنید — یا "
                 "مقالات و اطلاعات خرید را جستجو کنید."),
        "btn": "جستجو",
        "results_for": "{n} نتیجه برای «{q}»",
        "no_results": ("برای «{q}» نتیجه‌ای یافت نشد. پارت‌نامبر یا برند و مدل را "
                       "امتحان کنید، یا مستقیماً با ما تماس بگیرید:"),
        "no_results_hint": "پاسخ شامل موجودی و قیمت، معمولاً در همان روز کاری.",
        "load_error": "بارگذاری ایندکس جستجو ناموفق بود. مستقیماً با ما تماس بگیرید:",
        "g_products": "محصولات",
        "g_blog": "وبلاگ",
        "g_info": "اطلاعات",
        "google_more": "جستجوی axirack.com در گوگل",
        "more_note": ("{shown} نتیجه از {total} نتیجه نمایش داده شد. عبارت را دقیق‌تر "
                      "کنید یا در گوگل جستجو کنید:"),
        "contact_wa": "واتس‌اپ",
        "contact_tg": "تلگرام",
        "approx_badge": "تطابق تقریبی",
    },
}


# ---------------------------------------------------------------- helpers
def _prefix(lang):
    """Site-root URL prefix for a language: en = "", ru = "ru/…"."""
    return "" if lang == "en" else lang + "/"


def _clip(text, limit=HINT_MAX):
    """Collapse whitespace and cut on a word boundary (no mid-word truncation)."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sp = cut.rfind(" ")
    if sp > 0:
        cut = cut[:sp]
    return cut.rstrip(" ,;:.—-–/|")


def _display_title(raw):
    """Strip the site-wide title suffix for display in search results."""
    t = " ".join(str(raw or "").split())
    if t.endswith(B.TITLE_SUFFIX):
        t = t[: -len(B.TITLE_SUFFIX)]
    return t


def _keywords(prod):
    """Lowercase model / SKU / brand / slug tokens — the fast lookup lane."""
    parts = [prod.get("sku_label") or "", prod.get("model") or "",
             prod.get("brand") or "", prod["slug"].replace("-", " ")]
    toks = []
    for p in parts:
        for tok in str(p).lower().split():
            if tok and tok not in toks:
                toks.append(tok)
    return " ".join(toks)


def _page_url(lang, path):
    """Site-root-relative URL ("/ru/products/…/") for a langless page path."""
    return "/" + _prefix(lang) + path


def read_page_meta(site_dir, lang, path):
    """(title, meta description) parsed from the built HTML, or None."""
    fp = os.path.join(site_dir, B.file_path(lang, path).replace("/", os.sep))
    if not os.path.isfile(fp):
        return None
    with open(fp, encoding="utf-8") as f:
        raw = f.read(32768)                     # head() markup sits in the first KBs
    m = TITLE_RE.search(raw)
    d = DESC_RE.search(raw)
    if not m:
        return None
    title = html_mod.unescape(m.group(1))
    desc = html_mod.unescape(d.group(1)) if d else ""
    return title, desc


# ---------------------------------------------------------------- record builders
def product_records(lang, site_dir, stats):
    """One record per SKU of this language, title/hint from the built page.

    v17: title debris cleaned for display; keywords gain body-extracted domain
    words plus the category fallback topics (union, capped at 8 appended).
    """
    cat_names = {cat["slug"]: cat["name"][lang] for cat in C.CATS}
    cat_topics = CAT_TOPICS.get(lang, {})
    body_cache = {}                             # path -> body text (read once)
    out = []
    for source in PRODUCT_SOURCES:
        for prod in source:
            path = BP.detail_path(prod)             # products/<cat>/<slug>/
            meta = read_page_meta(site_dir, lang, path)
            if meta:
                title = _clean_title(meta[0], lang)
                hint = _clip(meta[1])
                stats["title_from_site"] += 1
            else:
                # 详情页缺失时退回爬取标题（自检的抽样会再核对一次）
                title = _clean_title(prod.get("title") or "", lang)
                hint = ""
                stats["title_fallback"] += 1
            # v17 关键词 = 模型/SKU/品牌 tokens + 正文真实领域词 + 类目兜底词
            kw = _keywords(prod)
            if path in body_cache:
                body = body_cache[path]
            else:
                body = _body_text(site_dir, lang, path)
                body_cache[path] = body
            found = _body_words(lang, body) if body else []
            if found:
                stats["body_words"] += len(found)
            topics = cat_topics.get(prod["cat"], [])
            kw = _merge_keywords(kw, found + topics)
            out.append({
                "type": "product",
                "title": title,
                "url": _page_url(lang, path),
                "category": cat_names.get(prod["cat"], ""),
                "hint": hint,
                "keywords": kw,
            })
    return out


def blog_records(lang):
    """The five buying guides: en full article, ru/fa localized landing pages."""
    import build_blog as BL
    out = []
    for art in BL.ARTICLES:
        if lang == "en":
            title, hint = art["title"], art["desc"]
        else:
            loc = art["ru"] if lang == "ru" else art["fa"]
            title, hint = loc["title"], loc["lead"]
        out.append({
            "type": "blog",
            "title": title,
            "url": _page_url(lang, "blog/%s/" % art["slug"]),
            "category": "",
            "hint": _clip(hint),
            "keywords": art["slug"].replace("-", " "),
        })
    return out


def faq_records(lang):
    """The six trust / buyer-information pages (faq/ … privacy-policy/)."""
    out = []
    for slug, _labels in B.TRUST_PAGES:
        spec = TP.PAGE_SPECS.get(slug, {}).get(lang)
        if not spec:
            continue
        out.append({
            "type": "faq",
            "title": spec["title"],
            "url": _page_url(lang, slug),
            "category": "",
            "hint": _clip(spec.get("desc") or spec.get("lead") or ""),
        })
    return out


def page_records(lang):
    """Regular pages: home, products hub, categories, solutions, about, blog, contact."""
    paths = ["", "products/", "solutions/", "about/", "blog/", "contact/"]
    paths += ["products/%s/" % cat["slug"] for cat in C.CATS]
    paths += ["solutions/%s/" % s["slug"] for s in C.SOLUTIONS]
    cat_topics = CAT_TOPICS.get(lang, {})
    out = []
    for path in paths:
        tdk = C.TDK.get(path, {}).get(lang)
        if not tdk:
            continue
        title, desc = tdk
        # 分类页把英文 slug 塞进 keywords，让 "sfp28"、"gpu" 这类词也能命中
        kw = ""
        if path.startswith(("products/", "solutions/")):
            kw = path.strip("/").split("/")[-1].replace("-", " ")
            # v17: 类目页并入同类目产品的主题词兜底，保证核心词可召回类目页
            cat_slug = path.strip("/").split("/")[-1]
            kw = _merge_keywords(kw, cat_topics.get(cat_slug, []))
        out.append({
            "type": "page",
            "title": title,
            "url": _page_url(lang, path),
            "category": "",
            "hint": _clip(desc),
            **({"keywords": kw} if kw else {}),
        })
    return out


# ---------------------------------------------------------------- index assembly
def build_records(lang, site_dir, stats):
    """Ordered record list for one language (pages/faq/blog first, products last)."""
    return (page_records(lang) + faq_records(lang) + blog_records(lang)
            + product_records(lang, site_dir, stats))


def _dumps(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _shard_urls(out_rel_root, lang, n):
    base = "/assets/search/%s" % lang
    return ["%s/shard-%d.json" % (base, i) for i in range(1, n + 1)]


def _meta_of(lang, recs):
    """Index meta: content hash (first 10 hex of SHA256 over the serialized
    record body) + build date. search.js uses meta.v to validate its
    localStorage cache; legacy indexes without meta simply miss the cache."""
    v = hashlib.sha256(_dumps(recs).encode("utf-8")).hexdigest()[:10]
    return {"v": v, "generated": TODAY, "lang": lang}


def serialize_index(lang, records, out_dir, stats):
    """Write assets/search/index-{lang}.json, applying the size policy.

    1) single file (preferred)  2) drop product hints  3) sharded manifest.
    Returns (bytes_written, mode).
    """
    search_dir = os.path.join(out_dir, "assets", "search")
    os.makedirs(search_dir, exist_ok=True)
    payload = {"meta": _meta_of(lang, records),
               "lang": lang, "generated": TODAY, "records": records}
    data = _dumps(payload)
    mode = "single"
    if len(data.encode("utf-8")) > SIZE_DROP_HINT:
        slim = [r if r["type"] != "product" else {k: v for k, v in r.items() if k != "hint"}
                for r in records]
        payload["records"] = slim
        payload["meta"] = _meta_of(lang, slim)      # hash covers what is written
        data = _dumps(payload)
        mode = "single-no-hint"
        stats["hint_dropped"] = True
    if len(data.encode("utf-8")) > SIZE_SHARD:
        # 分片：把产品记录按 ~1MB 一片切开，索引文件只留 manifest
        size = max(1, len(records) // 40)       # 粗切：每片 ~2.5% 记录，再按字节校验
        shards, chunk = [], []
        for rec in records:
            chunk.append(rec)
            if len(_dumps({"records": chunk}).encode("utf-8")) >= SHARD_TARGET:
                shards.append(chunk)
                chunk = []
        if chunk:
            shards.append(chunk)
        lang_dir = os.path.join(search_dir, lang)
        os.makedirs(lang_dir, exist_ok=True)
        for i, part in enumerate(shards, 1):
            fp = os.path.join(lang_dir, "shard-%d.json" % i)
            with open(fp, "w", encoding="utf-8", newline="\n") as f:
                f.write(_dumps({"records": part}))
        manifest = {"meta": _meta_of(lang, records), "lang": lang,
                    "generated": TODAY, "manifest": True,
                    "shards": _shard_urls("assets/search", lang, len(shards))}
        data = _dumps(manifest)
        mode = "sharded(%d)" % len(shards)
    fp = os.path.join(search_dir, "index-%s.json" % lang)
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(data + "\n")
    return len(data.encode("utf-8")), mode


# ---------------------------------------------------------------- search.js
SEARCH_JS = r"""/* Axirack site search (v16, build_search_index.py) — vanilla JS, no
   external dependencies. Loads the build-time JSON index for the current
   language (localStorage-cached, hash-validated), searches
   title/keywords/category/hint locally with three tolerance layers —
   Cyrillic homoglyph normalization, Cyrillic->Latin transliteration
   variants, and edit-distance <= 1 on keywords (exact matches always
   outrank tolerance matches) — and renders results grouped by type with
   <mark> keyword highlights. Rendering uses the DOM API only: the query
   is never passed to innerHTML. */
(function () {
  "use strict";

  var MAX_SHOWN = 50;
  var DEBOUNCE_MS = 300;
  var HL_PENALTY = 15;        // homoglyph/translit matches: score penalty
  var FUZZY_WEIGHT = 30;      // edit-distance <= 1 hits score here
  var FUZZY_MIN_EXACT = 5;    // fuzzy lane only when exact hits < 5
  var FUZZY_MIN_LEN = 4;      // min token length for edit-distance matching

  /* --- v16 pure logic: begin (extracted verbatim by tools/_selftest_v16_search.py) --- */
  // Cyrillic look-alikes -> Latin. Applied to BOTH query and haystack, so a
  // Latin keyboard typing over Cyrillic habit still hits the Latin SKU.
  // Latin text is untouched, so v15 exact behaviour is kept.
  var HOMO = { "а": "a", "е": "e", "ё": "e", "о": "o", "р": "p", "с": "c",
               "у": "y", "х": "x", "к": "k", "м": "m", "т": "t", "в": "b", "н": "h" };
  // Ambiguous look-alikes get a SECOND phonetic candidate ("р" reads as the
  // Russian r yet looks like Latin p), so both "p620" and "r620" variants
  // are tried. Ranked below exact matches like every tolerance lane.
  var AMB = { "р": ["p", "r"], "с": ["c", "s"], "у": ["y", "u"],
              "х": ["x", "h"], "в": ["b", "v"], "н": ["h", "n"] };
  var VAR_CAP = 8;            // max homoglyph variants per query (anti-explosion)
  // Cyrillic -> Latin transliteration (letter-name table): builds a query
  // VARIANT for Cyrillic input ("сфп28" -> "sfp28"). Only queries that
  // actually contain Cyrillic get a variant — pure Latin queries are never
  // transliterated, so no false reverse-hits. Ranks below exact matches.
  var TRANS = { "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
                "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
                "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
                "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
                "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y",
                "ь": "", "э": "e", "ю": "yu", "я": "ya" };

  function norm(s) {
    s = (s || "").toLowerCase();
    if (!/[а-яё]/.test(s)) return s;
    var out = "";
    for (var i = 0; i < s.length; i++) {
      var mapped = HOMO[s.charAt(i)];
      out += mapped === undefined ? s.charAt(i) : mapped;
    }
    return out;
  }

  function translit(s) {
    var out = "";
    for (var i = 0; i < s.length; i++) {
      var mapped = TRANS[s.charAt(i)];
      out += mapped === undefined ? s.charAt(i) : mapped;
    }
    return out;
  }

  // Latin-normalized homoglyph variants of a Cyrillic query: every
  // look-alike char maps to its Latin candidate(s), ambiguous ones to
  // both. Over-ambiguous queries fall back to the plain visual form.
  function homoVariants(q, cap) {
    var out = [""], i, v, c, next, cands;
    for (i = 0; i < q.length; i++) {
      var ch = q.charAt(i);
      if (AMB[ch]) cands = AMB[ch];
      else if (HOMO[ch] !== undefined) cands = [HOMO[ch]];
      else cands = [ch];
      if (cands.length === 1) {
        for (v = 0; v < out.length; v++) out[v] += cands[0];
        continue;
      }
      next = [];
      for (v = 0; v < out.length; v++) {
        for (c = 0; c < cands.length; c++) {
          var s = out[v] + cands[c];
          if (next.indexOf(s) < 0) next.push(s);
        }
      }
      if (next.length > cap) return [norm(q)];   // too ambiguous: visual form only
      out = next;
    }
    return out;
  }

  // True when one insertion, deletion or substitution turns b into a
  // (O(n) early-exit Levenshtein bound for k = 1).
  function withinOne(a, b) {
    if (a === b) return true;
    var la = a.length, lb = b.length, t, lt;
    if (la > lb) { t = a; a = b; b = t; lt = la; la = lb; lb = lt; }
    if (lb - la > 1) return false;
    var edits = 0, i = 0, j = 0;
    while (i < la && j < lb) {
      if (a.charAt(i) === b.charAt(j)) { i++; j++; continue; }
      if (++edits > 1) return false;
      if (la === lb) i++;                       // substitution: consume both
      j++;                                      // insertion: consume the extra char
    }
    return true;
  }

  /* ---------- matching & ranking ---------- */
  var records = null;
  var PRE = null;

  function setRecords(recs) { records = recs; PRE = null; }

  // Precomputed normalized haystacks + keyword token arrays (~15k tokens
  // per language): built once per loaded index, reused by every keystroke.
  function ensurePrep() {
    if (PRE) return;
    var T = [], K = [], C = [], H = [], HAY = [], KT = [];
    for (var i = 0; i < records.length; i++) {
      var r = records[i];
      var t = norm(r.title), k = norm(r.keywords);
      var c = norm(r.category), h = norm(r.hint);
      T.push(t);
      K.push(k);
      C.push(c);
      H.push(h);
      HAY.push(t + " " + k + " " + c + " " + h);
      KT.push(k ? k.split(/\s+/).filter(Boolean) : []);
    }
    PRE = { T: T, K: K, C: C, H: H, HAY: HAY, KT: KT };
  }

  function weightOf(t, k, c, h, q, toks) {
    var s = 0, i, all;
    all = true;                                   // every token inside keywords (SKU/model)
    for (i = 0; i < toks.length; i++) { if (k.indexOf(toks[i]) < 0) { all = false; break; } }
    if (k && all) s += 100;
    else if (k && k.indexOf(q) >= 0) s += 80;
    all = true;                                   // every token inside the title
    for (i = 0; i < toks.length; i++) { if (t.indexOf(toks[i]) < 0) { all = false; break; } }
    if (all) s += 60;
    if (q) {                                      // phrase / partial signals
      if (t.indexOf(q) === 0) s += 40;
      else if (t.indexOf(q) >= 0) s += 30;
      else if (c.indexOf(q) >= 0) s += 15;
      else if (h.indexOf(q) >= 0) s += 10;
    }
    return s;
  }

  function gate(hay, q, toks) {
    var i;
    if (toks.length > 1) {                        // multi-word: every token must hit
      for (i = 0; i < toks.length; i++) {
        if (hay.indexOf(toks[i]) < 0) return false;
      }
      return true;
    }
    return hay.indexOf(q) >= 0;                   // single term: substring
  }

  function scoreFields(hay, t, k, c, h, q, toks, penalty) {
    if (!gate(hay, q, toks)) return -1;
    var s = weightOf(t, k, c, h, q, toks);
    if (penalty) s -= penalty;
    return s > 0 ? s : 1;
  }

  function search(q) {
    ensurePrep();
    var raw = (q || "").toLowerCase();
    if (!raw.trim()) return [];
    var nq = norm(raw);
    var nt = nq.split(/\s+/).filter(Boolean);
    var penalty = nq !== raw ? HL_PENALTY : 0;    // homoglyph lane ranks below exact
    var variants = [], i, v;
    if (/[а-яё]/.test(raw)) {
      var seen = {};
      function pushVariant(str) {
        if (str && str !== raw && str !== nq && !seen[str]) {
          seen[str] = true;
          variants.push({ q: str, toks: str.split(/\s+/).filter(Boolean), penalty: HL_PENALTY });
        }
      }
      var hv = homoVariants(raw, VAR_CAP);        // "р620" -> "p620", "r620"
      for (i = 0; i < hv.length; i++) pushVariant(hv[i]);
      pushVariant(translit(raw));                 // "сфп28" -> "sfp28"
    }
    var hits = [];
    for (i = 0; i < records.length; i++) {
      var s = scoreFields(PRE.HAY[i], PRE.T[i], PRE.K[i], PRE.C[i], PRE.H[i], nq, nt, penalty);
      for (v = 0; s < 0 && v < variants.length; v++) {
        s = scoreFields(PRE.HAY[i], PRE.T[i], PRE.K[i], PRE.C[i], PRE.H[i],
                        variants[v].q, variants[v].toks, variants[v].penalty);
      }
      if (s > 0) hits.push([s, i, records[i], false]);
    }
    if (hits.length < FUZZY_MIN_EXACT) {
      var tl = [nt];
      for (v = 0; v < variants.length; v++) tl.push(variants[v].toks);
      addFuzzy(hits, tl);                          // variant tokens too ("ксфп28")
    }
    hits.sort(function (a, b) {
      if (a[3] !== b[3]) return a[3] ? 1 : -1;    // exact hits always before fuzzy
      if (b[0] !== a[0]) return b[0] - a[0];
      return a[1] - b[1];
    });
    return hits;
  }

  // Edit-distance <= 1 lane, keywords only, both token-level and full
  // keyword string ("dac1m" ~ "dac 1m"). Query token lists include the
  // homoglyph/translit variants ("ксфп28" ~ "ksfp28" ~ "sfp28"). Weight
  // fixed at FUZZY_WEIGHT and flagged, so they sort after every exact hit
  // and get an "approximate match" badge. Only invoked when exact hits
  // < FUZZY_MIN_EXACT.
  function addFuzzy(hits, tokLists) {
    var have = {}, qt = [], i, j, n;
    for (i = 0; i < hits.length; i++) have[hits[i][1]] = true;
    for (i = 0; i < tokLists.length; i++) {
      var list = tokLists[i];
      for (j = 0; j < list.length; j++) {
        if (list[j].length >= FUZZY_MIN_LEN && qt.indexOf(list[j]) < 0) qt.push(list[j]);
      }
    }
    if (!qt.length) return;
    for (i = 0; i < records.length; i++) {
      if (have[i]) continue;
      var kt = PRE.KT[i], kf = PRE.K[i];
      var fuzzyHit = false;
      for (j = 0; j < kt.length && !fuzzyHit; j++) {
        if (kt[j].length < FUZZY_MIN_LEN) continue;
        for (n = 0; n < qt.length; n++) {
          if (withinOne(kt[j], qt[n])) { fuzzyHit = true; break; }
        }
      }
      if (!fuzzyHit && kf && kf.length >= FUZZY_MIN_LEN) {
        for (n = 0; n < qt.length; n++) {
          if (withinOne(kf, qt[n])) { fuzzyHit = true; break; }
        }
      }
      if (fuzzyHit) {
        hits.push([FUZZY_WEIGHT, i, records[i], true]);
        have[i] = true;
      }
    }
  }

  /* ---------- highlight terms ---------- */
  function buildHlTerms(q) {
    var raw = (q || "").toLowerCase();
    var terms = [], i;
    function add(s) {
      if (s && s.length > 1 && terms.indexOf(s) < 0) terms.push(s);
    }
    var toks = raw.split(/\s+/).filter(Boolean);
    var ntoks = norm(raw).split(/\s+/).filter(Boolean);
    for (i = 0; i < toks.length; i++) add(toks[i]);
    for (i = 0; i < ntoks.length; i++) add(ntoks[i]);
    if (/[а-яё]/.test(raw)) {
      var hv = homoVariants(raw, VAR_CAP);
      for (i = 0; i < hv.length; i++) {
        var ht = hv[i].split(/\s+/).filter(Boolean);
        for (var j = 0; j < ht.length; j++) add(ht[j]);
      }
      var vt = translit(raw).split(/\s+/).filter(Boolean);
      for (i = 0; i < vt.length; i++) add(vt[i]);
    }
    return terms;
  }

  // Splits text around term hits and wraps each hit range in a <mark>
  // element. DOM API only (createElement + textContent): the query never
  // reaches innerHTML, so highlighting is XSS-safe by construction.
  function highlightInto(el, text, terms) {
    text = String(text == null ? "" : text);
    if (!terms || !terms.length) { el.textContent = text; return; }
    var lower = text.toLowerCase();
    var spans = [], pos = 0, n = text.length;
    while (pos < n) {
      var best = 0;
      for (var i = 0; i < terms.length; i++) {
        var t = terms[i];
        if (t.length > best && lower.indexOf(t, pos) === pos) best = t.length;
      }
      if (best > 0) { spans.push(pos, pos + best); pos += best; }
      else pos++;
    }
    if (!spans.length) { el.textContent = text; return; }
    var cur = 0;
    for (var s2 = 0; s2 < spans.length; s2 += 2) {
      if (spans[s2] > cur) el.appendChild(document.createTextNode(text.slice(cur, spans[s2])));
      var mk = document.createElement("mark");
      mk.className = "search-hl";
      mk.textContent = text.slice(spans[s2], spans[s2 + 1]);
      el.appendChild(mk);
      cur = spans[s2 + 1];
    }
    if (cur < n) el.appendChild(document.createTextNode(text.slice(cur)));
  }

  /* ---------- index cache (localStorage, hash-validated) ---------- */
  function readCache() {
    try {
      var raw = localStorage.getItem(CACHE_KEY);
      if (!raw) return null;
      var c = JSON.parse(raw);
      if (c && c.v && Array.isArray(c.records) && c.records.length) return c;
    } catch (e) { /* private mode or corrupt entry: treat as no cache */ }
    return null;
  }

  function writeCache(v, recs) {
    try { localStorage.setItem(CACHE_KEY, JSON.stringify({ v: v, records: recs })); }
    catch (e) { /* quota exceeded / private mode: cache is best-effort */ }
  }

  // Cache verdict once the fresh index meta is known: identical content
  // hash -> keep the cached records (hit); hash drift or a legacy index
  // without meta -> swap in the fresh records and refresh the entry (miss).
  function finish(metaV, fresh) {
    if (metaV && metaV === cachedV && records && records.length) return records;
    setRecords(fresh);
    if (metaV) writeCache(metaV, fresh);
    return records;
  }
  /* --- v16 pure logic: end --- */

  var input = document.getElementById("site-search");
  if (!input) return;
  var i18nNode = document.getElementById("search-i18n");
  var I = {};
  try { I = JSON.parse(i18nNode.textContent || "{}"); } catch (e) { I = {}; }
  var form = document.getElementById("search-form");
  var statusEl = document.getElementById("search-status");
  var outEl = document.getElementById("search-results");

  var CACHE_KEY = "axirack-search-idx-" + (I.lang || "en");
  var cachedV = "";
  var loadFailed = false;
  var loadPromise = null;

  function fmt(tpl, map) {
    return String(tpl || "").replace(/\{(\w+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(map, k) ? map[k] : m;
    });
  }

  /* ---------- index loading (lazy, once; cache-first, hash-validated) ---------- */
  function loadIndex() {
    if (records) return Promise.resolve(records);
    if (!loadPromise) {
      loadPromise = (function () {
        var cached = readCache();
        if (cached) { setRecords(cached.records); cachedV = cached.v; }
        return fetch(I.index_url, { credentials: "same-origin" })
          .then(function (r) {
            if (!r.ok) throw new Error("HTTP " + r.status);
            return r.json();
          })
          .then(function (d) {
            var metaV = d && d.meta && d.meta.v ? String(d.meta.v) : "";
            if (d && d.manifest && d.shards) {      // sharded index: fetch parts
              return Promise.all(d.shards.map(function (u) {
                return fetch(u, { credentials: "same-origin" })
                  .then(function (r2) { return r2.json(); });
              })).then(function (parts) {
                return finish(metaV,
                  [].concat.apply([], parts.map(function (p) { return p.records || p; })));
              });
            }
            return finish(metaV, (d && d.records) || d || []);
          })
          .catch(function () {
            if (records && records.length) return records;   // stale cache beats an error
            loadFailed = true;
            setRecords([]);
            return records;
          });
      })();
    }
    return loadPromise;
  }

  /* ---------- matching & ranking: see "v16 pure logic" above ---------- */

  /* ---------- rendering (textContent only — query text is never innerHTML) ---------- */
  var GROUPS = [
    { type: "product", label: I.g_products || "Products" },
    { type: "blog", label: I.g_blog || "Blog" },
    { type: "info", label: I.g_info || "Information" }
  ];
  function groupOf(t) { return t === "blog" ? "blog" : (t === "product" ? "product" : "info"); }

  function makeLink(rec, fuzzy, terms) {
    var a = document.createElement("a");
    a.className = "search-hit";
    a.href = rec.url;
    var title = document.createElement("span");
    title.className = "hit-title";
    highlightInto(title, rec.title, terms);
    a.appendChild(title);
    if (fuzzy) {                                  // edit-distance lane: flagged
      var badge = document.createElement("span");
      badge.className = "hit-approx";
      badge.textContent = I.approx_badge || "*";
      a.appendChild(badge);
    }
    if (rec.category) {
      var meta = document.createElement("span");
      meta.className = "hit-meta";
      meta.textContent = rec.category;
      a.appendChild(meta);
    }
    if (rec.hint) {
      var hint = document.createElement("span");
      hint.className = "hit-hint";
      highlightInto(hint, rec.hint, terms);
      a.appendChild(hint);
    }
    return a;
  }

  function contactBlock() {
    var p = document.createElement("p");
    p.className = "search-note";
    function addLink(text, href) {
      var a = document.createElement("a");
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener";
      a.textContent = text;
      p.appendChild(a);
    }
    addLink(I.contact_wa || "WhatsApp", I.wa_url || "#");
    p.appendChild(document.createTextNode(" · "));
    addLink(I.contact_tg || "Telegram", I.tg_url || "#");
    p.appendChild(document.createTextNode(" · "));
    var mail = document.createElement("a");
    mail.href = "mailto:" + (I.email || "");
    mail.textContent = I.email || "";
    p.appendChild(mail);
    return p;
  }

  function googleNote(q) {
    var p = document.createElement("p");
    p.className = "search-note";
    var a = document.createElement("a");
    a.href = "https://www.google.com/search?q=" + encodeURIComponent("site:axirack.com " + q);
    a.target = "_blank";
    a.rel = "noopener nofollow";
    a.textContent = I.google_more || "Search more on Google";
    p.appendChild(a);
    return p;
  }

  function run(q) {
    outEl.textContent = "";
    statusEl.textContent = "";
    q = String(q || "").trim();
    if (!q) return;
    loadIndex().then(function () {
      if (loadFailed) {
        statusEl.textContent = I.load_error || "Search is unavailable. Please contact us directly:";
        outEl.appendChild(contactBlock());
        return;
      }
      var hits = search(q);
      if (!hits.length) {
        statusEl.textContent = fmt(I.no_results, { q: q });
        var hint = document.createElement("p");
        hint.className = "search-note";
        hint.textContent = I.no_results_hint || "";
        outEl.appendChild(hint);
        outEl.appendChild(contactBlock());
        outEl.appendChild(googleNote(q));
        return;
      }
      statusEl.textContent = fmt(I.results_for, { n: hits.length, q: q });
      var terms = buildHlTerms(q);
      var shown = hits.slice(0, MAX_SHOWN);
      GROUPS.forEach(function (g) {
        var items = shown.filter(function (r) { return groupOf(r[2].type) === g.type; });
        if (!items.length) return;
        var h = document.createElement("h2");
        h.className = "search-group-h";
        h.textContent = g.label + " (" + items.length + ")";
        outEl.appendChild(h);
        items.forEach(function (r) { outEl.appendChild(makeLink(r[2], r[3], terms)); });
      });
      if (hits.length > MAX_SHOWN) {
        var note = document.createElement("p");
        note.className = "search-note";
        note.textContent = fmt(I.more_note, { shown: MAX_SHOWN, total: hits.length });
        outEl.appendChild(note);
        outEl.appendChild(googleNote(q));
      }
    });
  }

  /* ---------- wiring: debounce, submit, ?q= prefill ---------- */
  var timer = null;
  input.addEventListener("input", function () {
    if (timer) clearTimeout(timer);
    timer = setTimeout(function () { run(input.value); }, DEBOUNCE_MS);
  });
  if (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (timer) clearTimeout(timer);
      run(input.value);
      try {                                   // keep the URL shareable, no reload
        var url = new URL(window.location.href);
        url.searchParams.set("q", input.value);
        window.history.replaceState(null, "", url);
      } catch (err) { /* older browser: skip */ }
    });
  }
  var initial = "";
  try { initial = new URLSearchParams(window.location.search).get("q") || ""; } catch (e) {}
  if (initial) {
    input.value = initial;
    run(initial);
    input.focus();
  }
})();
"""


def write_search_js(out_dir):
    fp = os.path.join(out_dir, "assets", "js", "search.js")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(SEARCH_JS)
    return fp


# ---------------------------------------------------------------- search pages
def search_page_html(lang, out_dir):
    """Trilingual /search/ page reusing the build_site shell (head/header/footer)."""
    ui = SEARCH_UI[lang]
    t = C.UI[lang]
    path = SEARCH_PATH
    index_url = B.asset(lang, path, "assets/search/index-%s.json" % lang)
    # i18n payload for the client — plain JSON, never executed as markup
    i18n = {
        "lang": lang,
        "index_url": index_url,
        "wa_url": "https://wa.me/" + C.WA_NUMBER,
        "tg_url": C.TELEGRAM_LINK,
        "email": C.EMAIL,
        "results_for": ui["results_for"],
        "no_results": ui["no_results"],
        "no_results_hint": ui["no_results_hint"],
        "load_error": ui["load_error"],
        "g_products": ui["g_products"],
        "g_blog": ui["g_blog"],
        "g_info": ui["g_info"],
        "google_more": ui["google_more"],
        "more_note": ui["more_note"],
        "contact_wa": ui["contact_wa"],
        "contact_tg": ui["contact_tg"],
        "approx_badge": ui["approx_badge"],
    }
    i18n_json = _dumps(i18n).replace("</", "<\\/")   # never close the script tag early

    extra_head = '<meta name="robots" content="noindex,follow">\n'
    page = B.head(lang, path, B.page_extra_ld(lang, path),
                  title=ui["page_title"], desc=ui["page_desc"], extra_head=extra_head)
    page += '<body>\n<a class="skip" href="#main">%s</a>\n' % t["skip"]
    page += B.header(lang, path)
    page += '<main id="main">\n' + B.bc_html(lang, path)
    page += ('<section class="section page-head"><div class="container">'
             '<h1>%s</h1><p class="lead">%s</p></div></section>\n'
             % (B._esc(ui["h1"]), B._esc(ui["lead"])))
    page += '<section class="section"><div class="container">\n'
    # No action attribute: GET submits to the current URL (?q= is shareable).
    # The placeholder reuses build_site's header string so the header box and
    # this input always read identically in every language.
    ph = B.SEARCH_PH[lang]
    page += ('<form class="search-box" id="search-form" role="search" method="get">\n'
             '<input type="search" id="site-search" class="search-input" name="q" '
             'placeholder="%s" aria-label="%s" autocomplete="off" spellcheck="false" autofocus>\n'
             '<button class="btn btn-accent" type="submit">%s</button>\n'
             '</form>\n'
             '<p class="search-status" id="search-status" aria-live="polite"></p>\n'
             '<div class="search-results" id="search-results"></div>\n'
             % (B._esc_attr(ph), B._esc_attr(B.SEARCH_ARIA[lang]), B._esc(ui["btn"])))
    page += '</div></section>\n</main>\n'
    page += (B.footer(lang, path) + B.wa_float(lang) + B.quote_modal(lang))
    page += '<script id="search-i18n" type="application/json">%s</script>\n' % i18n_json
    page += '<script src="%s"></script>\n' % B.asset(lang, path, "assets/js/main.js")
    page += '<script src="%s"></script>\n</body>\n</html>\n' % B.asset(lang, path, "assets/js/search.js")
    return page


# ---------------------------------------------------------------- self-checks
def self_check(lang, records, out_dir, site_dir):
    """JSON parse + language prefix isolation + sample URLs exist in site/."""
    problems = []
    fp = os.path.join(out_dir, "assets", "search", "index-%s.json" % lang)
    with open(fp, encoding="utf-8") as f:
        parsed = json.load(f)
    recs = parsed.get("records", [])
    if len(recs) != len(records):
        problems.append("record count mismatch after write")
    # v16 meta: hash over the serialized record body must round-trip
    if "meta" not in parsed:
        problems.append("missing meta (cache validation impossible)")
    else:
        meta = parsed["meta"]
        if meta.get("lang") != lang:
            problems.append("meta.lang mismatch: %r" % meta.get("lang"))
        if not parsed.get("manifest"):
            body = json.dumps(parsed.get("records", []),
                              ensure_ascii=False, separators=(",", ":"))
            expect = hashlib.sha256(body.encode("utf-8")).hexdigest()[:10]
            if meta.get("v") != expect:
                problems.append("meta.v hash mismatch: %r != %r" % (meta.get("v"), expect))
    prefix = "/%s/" % lang
    for r in recs:
        u = r.get("url", "")
        if lang == "en":
            if u.startswith("/ru/") or u.startswith("/fa/"):
                problems.append("cross-language url in en index: %s" % u)
            elif not u.startswith("/"):
                problems.append("url lacks site-root slash: %s" % u)
        elif not u.startswith(prefix):
            problems.append("cross-language url in %s index: %s" % (lang, u))
    prods = [r for r in recs if r["type"] == "product"]
    for r in prods[:10]:                        # sample: file really exists in site/
        rel = r["url"].lstrip("/") + "index.html"
        if not os.path.isfile(os.path.join(site_dir, rel.replace("/", os.sep))):
            problems.append("sample url missing in site/: %s" % r["url"])
    # v17: no title debris may survive into the index
    tails = DEBRIS_TAILS[lang]
    for r in prods:
        m = DEBRIS_SEP_RE.match(r["title"])
        if m:
            tail = m.group(2).strip().replace("\u200c", " ").lower()
            if tail in tails:
                problems.append("title debris survived: %r" % r["title"])
                break
    # v17 spot audit: appended domain words must be traceable to the real page
    # body (whole-word) or to the category fallback map — never invented.
    # Stock-derived keyword tokens (SKU/model/slug) are the baseline and are
    # exempt: they were already in the index before v17.
    cat_topics = CAT_TOPICS.get(lang, {})
    base_kw = {}
    for source in PRODUCT_SOURCES:
        for prod in source:
            base_kw[BP.detail_path(prod)] = _keywords(prod)
    for r in prods[:5]:
        rel = r["url"].lstrip("/")
        path = rel[len(lang) + 1:] if lang != "en" else rel
        body = _body_text(site_dir, lang, path)
        cat_slug = path.strip("/").split("/")[1]
        bad = audit_untraceable(lang, r.get("keywords", ""),
                                base_kw.get(path, ""), body,
                                cat_topics.get(cat_slug, []))
        if bad:
            problems.append("untraceable keyword %r on %s" % (bad[0], r["url"]))
    return problems


def sitemap_crosscheck(site_dir, counts):
    """Compare per-language product URL counts in the built sitemap shards.

    Deduped across all sitemap*.xml files (the full sitemap.xml and its
    shards intentionally overlap). Informational: the SEO tool regenerates
    the sitemap later in the rebuild chain, so a small drift (stale URLs,
    301-merged entries) is expected and reported, not fatal.
    """
    import glob
    locs = set()
    for fp in glob.glob(os.path.join(site_dir, "sitemap*.xml")):
        with open(fp, encoding="utf-8") as f:
            locs.update(re.findall(r"<loc>(.*?)</loc>", f.read()))
    base = C.BASE_URL
    report = {}
    for lang in LANGS:
        pref = "" if lang == "en" else "/%s" % lang
        n = 0
        for loc in locs:
            path = loc[len(base):] if loc.startswith(base) else loc
            if not path.startswith(pref + "/products/"):
                continue
            parts = path.strip("/").split("/")
            tail = parts[1:] if lang != "en" else parts
            # detail page = products/<cat>/<slug>/ (3 segments after the lang)
            if len(tail) == 3 and tail[0] == "products":
                n += 1
        report[lang] = (n, counts.get(lang, 0))
    return report


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="build_search_index.py",
        description="v15 site search: per-language JSON index + trilingual /search/ "
                    "pages + assets/js/search.js. Safe to re-run (idempotent).")
    ap.add_argument("--out-dir", default=None,
                    help="output root (default: site/; use a temp dir for testing)")
    args = ap.parse_args(argv)

    out_dir = os.path.abspath(args.out_dir) if args.out_dir else B.SITE
    site_dir = B.SITE                    # real built pages: read-only title source
    print("== build_search_index ==")
    print("out-dir:", out_dir)

    write_search_js(out_dir)
    print("search.js written: assets/js/search.js")

    problems = []
    for lang in LANGS:
        stats = {"title_from_site": 0, "title_fallback": 0, "hint_dropped": False,
                 "body_words": 0}
        records = build_records(lang, site_dir, stats)
        size, mode = serialize_index(lang, records, out_dir, stats)
        by_type = {}
        for r in records:
            by_type[r["type"]] = by_type.get(r["type"], 0) + 1
        print("index-%s.json: %d records (%s) | %.1f KB | mode=%s | titles from site: %d, "
              "fallback: %d | body words added: %d"
              % (lang, len(records),
                 ", ".join("%s=%d" % kv for kv in sorted(by_type.items())),
                 size / 1024.0, mode, stats["title_from_site"], stats["title_fallback"],
                 stats["body_words"]))
        problems += ["%s: %s" % (lang, p) for p in self_check(lang, records, out_dir, site_dir)]

    # sitemap cross-check (informational: the SEO tool regenerates shards later)
    counts = {}
    for lang in LANGS:
        try:
            with open(os.path.join(out_dir, "assets", "search", "index-%s.json" % lang),
                      encoding="utf-8") as f:
                counts[lang] = sum(1 for r in json.load(f)["records"]
                                   if r.get("type") == "product")
        except Exception:
            counts[lang] = -1
    sm = sitemap_crosscheck(site_dir, counts)
    for lang, (n_sm, n_idx) in sm.items():
        flag = "OK" if n_sm == n_idx else "MISMATCH (sitemap may predate this build)"
        print("sitemap cross-check %s: sitemap=%d index=%d %s" % (lang, n_sm, n_idx, flag))

    # three search pages
    for lang in LANGS:
        html = search_page_html(lang, out_dir)
        fp = os.path.join(out_dir, B.file_path(lang, SEARCH_PATH).replace("/", os.sep))
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        print("search page written:", B.file_path(lang, SEARCH_PATH))

    if problems:
        print("SELF-CHECK FAILED:")
        for p in problems[:20]:
            print("  -", p)
        return 1
    print("SELF-CHECK OK")
    return 0


if __name__ == "__main__":
    if any(a in ("--help", "-h") for a in sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
