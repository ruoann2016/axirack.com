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
  {out}/assets/search/index-{lang}.json          每语言一份索引（>2MB 自动去掉
                                                 产品 hint；>2.5MB 自动按分片
                                                 manifest 重新导出）
  {out}/search/index.html  /ru/search/  /fa/     三语搜索页（noindex,follow）
  {out}/assets/js/search.js                      检索脚本（每次构建重写，
                                                 因此 rebuild --clean 后仍会回归）

安全：本脚本从不修改 site/ 以外的构建产物，不触碰 gh-repo/，可重复执行（幂等）。
用法：
    python tools/build_search_index.py                 # 输出到 site/
    python tools/build_search_index.py --out-dir tmp/  # 局部自测，不污染 site/
    python tools/build_search_index.py --help          # 只打印本说明
"""
from __future__ import annotations

import argparse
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


def serialize_index(lang, records, out_dir, stats):
    """Write assets/search/index-{lang}.json, applying the size policy.

    1) single file (preferred)  2) drop product hints  3) sharded manifest.
    Returns (bytes_written, mode).
    """
    search_dir = os.path.join(out_dir, "assets", "search")
    os.makedirs(search_dir, exist_ok=True)
    payload = {"lang": lang, "generated": TODAY, "records": records}
    data = _dumps(payload)
    mode = "single"
    if len(data.encode("utf-8")) > SIZE_DROP_HINT:
        slim = [r if r["type"] != "product" else {k: v for k, v in r.items() if k != "hint"}
                for r in records]
        payload["records"] = slim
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
        manifest = {"lang": lang, "generated": TODAY, "manifest": True,
                    "shards": _shard_urls("assets/search", lang, len(shards))}
        data = _dumps(manifest)
        mode = "sharded(%d)" % len(shards)
    fp = os.path.join(search_dir, "index-%s.json" % lang)
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(data + "\n")
    return len(data.encode("utf-8")), mode


# ---------------------------------------------------------------- search.js
SEARCH_JS = r"""/* Axirack site search (v15, build_search_index.py) — vanilla JS, no
   external dependencies. Loads the build-time JSON index for the current
   language, searches title/keywords/category/hint locally, and renders
   results grouped by type. SKU/keyword hits outrank title hits. */
(function () {
  "use strict";

  var MAX_SHOWN = 50;
  var DEBOUNCE_MS = 300;

  var input = document.getElementById("site-search");
  if (!input) return;
  var i18nNode = document.getElementById("search-i18n");
  var I = {};
  try { I = JSON.parse(i18nNode.textContent || "{}"); } catch (e) { I = {}; }
  var form = document.getElementById("search-form");
  var statusEl = document.getElementById("search-status");
  var outEl = document.getElementById("search-results");

  var records = null;
  var loadFailed = false;
  var loadPromise = null;

  function fmt(tpl, map) {
    return String(tpl || "").replace(/\{(\w+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(map, k) ? map[k] : m;
    });
  }

  /* ---------- index loading (lazy, once) ---------- */
  function loadIndex() {
    if (records) return Promise.resolve(records);
    if (!loadPromise) {
      loadPromise = fetch(I.index_url, { credentials: "same-origin" })
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        })
        .then(function (d) {
          if (d && d.manifest && d.shards) {      // sharded index: fetch parts
            return Promise.all(d.shards.map(function (u) {
              return fetch(u, { credentials: "same-origin" })
                .then(function (r) { return r.json(); });
            })).then(function (parts) {
              records = [].concat.apply([], parts.map(function (p) {
                return p.records || p;
              }));
              return records;
            });
          }
          records = (d && d.records) || d || [];
          return records;
        })
        .catch(function () {
          loadFailed = true;
          records = [];
          return records;
        });
    }
    return loadPromise;
  }

  /* ---------- matching & ranking ---------- */
  function norm(s) { return (s || "").toLowerCase(); }

  function scoreRecord(rec, q, toks) {
    var t = norm(rec.title), k = norm(rec.keywords), c = norm(rec.category);
    var h = norm(rec.hint);
    var hay = t + " " + k + " " + c + " " + h;
    var s = 0, i, all;

    if (toks.length > 1) {                        // multi-word: every token must hit
      for (i = 0; i < toks.length; i++) {
        if (hay.indexOf(toks[i]) < 0) return -1;
      }
    } else if (hay.indexOf(q) < 0) {              // single term: substring
      return -1;
    }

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
    return s > 0 ? s : 1;                         // matched without a ranking signal
  }

  function search(q) {
    q = norm(q);                                  // case-insensitive haystacks
    var toks = q.split(/\s+/).filter(Boolean);
    if (!toks.length) return [];
    var hits = [];
    for (var i = 0; i < records.length; i++) {
      var s = scoreRecord(records[i], q, toks);
      if (s > 0) hits.push([s, i, records[i]]);
    }
    hits.sort(function (a, b) { return b[0] - a[0] || a[1] - b[1]; });
    return hits.map(function (x) { return x[2]; });
  }

  /* ---------- rendering (textContent only — query text is never innerHTML) ---------- */
  var GROUPS = [
    { type: "product", label: I.g_products || "Products" },
    { type: "blog", label: I.g_blog || "Blog" },
    { type: "info", label: I.g_info || "Information" }
  ];
  function groupOf(t) { return t === "blog" ? "blog" : (t === "product" ? "product" : "info"); }

  function makeLink(rec) {
    var a = document.createElement("a");
    a.className = "search-hit";
    a.href = rec.url;
    var title = document.createElement("span");
    title.className = "hit-title";
    title.textContent = rec.title;
    a.appendChild(title);
    if (rec.category) {
      var meta = document.createElement("span");
      meta.className = "hit-meta";
      meta.textContent = rec.category;
      a.appendChild(meta);
    }
    if (rec.hint) {
      var hint = document.createElement("span");
      hint.className = "hit-hint";
      hint.textContent = rec.hint;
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
      var shown = hits.slice(0, MAX_SHOWN);
      GROUPS.forEach(function (g) {
        var items = shown.filter(function (r) { return groupOf(r.type) === g.type; });
        if (!items.length) return;
        var h = document.createElement("h2");
        h.className = "search-group-h";
        h.textContent = g.label + " (" + items.length + ")";
        outEl.appendChild(h);
        items.forEach(function (r) { outEl.appendChild(makeLink(r)); });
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
