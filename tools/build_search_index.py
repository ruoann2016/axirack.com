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
    """One record per SKU of this language, title/hint from the built page."""
    cat_names = {cat["slug"]: cat["name"][lang] for cat in C.CATS}
    out = []
    for source in PRODUCT_SOURCES:
        for prod in source:
            path = BP.detail_path(prod)             # products/<cat>/<slug>/
            meta = read_page_meta(site_dir, lang, path)
            if meta:
                title = _display_title(meta[0])
                hint = _clip(meta[1])
                stats["title_from_site"] += 1
            else:
                # 详情页缺失时退回爬取标题（自检的抽样会再核对一次）
                title = prod.get("title") or ""
                hint = ""
                stats["title_fallback"] += 1
            out.append({
                "type": "product",
                "title": title,
                "url": _page_url(lang, path),
                "category": cat_names.get(prod["cat"], ""),
                "hint": hint,
                "keywords": _keywords(prod),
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
        stats = {"title_from_site": 0, "title_fallback": 0, "hint_dropped": False}
        records = build_records(lang, site_dir, stats)
        size, mode = serialize_index(lang, records, out_dir, stats)
        by_type = {}
        for r in records:
            by_type[r["type"]] = by_type.get(r["type"], 0) + 1
        print("index-%s.json: %d records (%s) | %.1f KB | mode=%s | titles from site: %d, fallback: %d"
              % (lang, len(records),
                 ", ".join("%s=%d" % kv for kv in sorted(by_type.items())),
                 size / 1024.0, mode, stats["title_from_site"], stats["title_fallback"]))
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
