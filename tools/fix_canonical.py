#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_canonical.py —— canonical 归一 + 301 重定向映射生成器（幂等、默认零写盘）

背景
----
Axirack 站点从竞品站/原厂站抓取产品数据时，同一个产品在源站常常有两个 URL
（同一 sale-id、不同 slug 后缀；或不同 sale-id、但标题/描述/规格表完全一样）。
抓取后这些页面被原样生成成两套静态 HTML，于是同一型号在同一语言内出现
「同型号双 URL」，对搜索引擎而言是纯重复内容（duplicate content），
会稀释权重、浪费抓取预算。

口径（v12 修订，**已锁定**）
--------------------------
* **canonical 一律自引用，跨语言关联交给 hreflang。**
  ru/fa 页面绝不允许把 canonical 指向英文页——那是把 hreflang 的活抢了，
  会直接废掉 v11 建立的三语互指，让俄语区/波斯语区收录归零。
* **重复只在「同一语言内部」判定**：分组键 = (lang, H1)，
  en/ru/fa 三组各自独立成簇，跨语言相似**不能**作为重复证据。
* **真重复定义**：同一语言下 H1 完全一致、型号 token 相同或互为子集、
  描述相似度 ≥ --prose-sim、规格表相似度 ≥ --table-sim。
  宁可漏判（多一条待收敛 URL），也不要误 301 掉一个真实在卖的产品页。
* 跨语言同源产品单独记入 `cross_lang_siblings`，**从重复判定里剥离**。

输出三件套（都不碰 site/，除非显式 --write-site）
--------------------------------------------------
1. `canonical-map.json`   —— 完整决策底稿：簇、权威页、输家、301 映射、自检结论
2. `canonical-report.md` —— 人读报告（含自检三问的实测答案）
3. `_redirects.candidate` —— Cloudflare Pages 原生 _redirects 候选文件
   （放在 site/ 外，确认无误后由主理人决定是否拷进 site/ 生效）

--write-site：一次完成、原子、幂等
-------------------------------
`--write-site` 是一条**完整的原子操作**（v13 启用时一条命令跑完）：

  1) 输家页 canonical            → 同语言权威页
  2) 输家页 hreflang 四元组       → 收敛后的三语权威页
  3) 落 `site/_redirects`         → Cloudflare Pages 原生格式（旧路径 新路径 301）
  4) 重生成 `site/sitemap.xml`    → 剔除被 301 的 URL（4692 → 4389）
  5) 复检并输出                  → 跨语言 canonical = 0 / 无 hreflang 指向 301 /
                                   收敛后自引用全部通过

* **原子**：所有新内容先在内存算好，再逐个「同目录临时文件 + os.replace」落盘；
  任何一步抛错 → 用内存里的备份把已改文件全部还原（新建文件则删除），不留半成品。
* **幂等**：内容已是目标值就不动；重复执行第二次是 no-op。
* **默认只读**：不带 `--write-site` 绝不写 site/。

注意：v13 启用后，`tools/seo_geo_automation.py audit` 必须认识 `_redirects`，
否则被 301 的页面会因为「canonical 非自引用 / hreflang 缺自引用 / 未进 sitemap」
被判成 BLOCK，把 CI 发布闸门打红 —— 该工具已做对应豁免。

用法
----
    python tools/fix_canonical.py                       # 只出报告 + 候选文件（零写盘）
    python tools/fix_canonical.py --verify-consistency  # 只跑四道闸门（只读，启用前必跑）
    python tools/fix_canonical.py --write-site          # 原子收敛 site/（需主理人授权后再用）
    python tools/fix_canonical.py --langs en            # 只分析某一种语言

参数
----
    --site DIR        站点根目录（默认 ../site）
    --map FILE        映射表输出（默认 ../ref/seo-geo/canonical-map.json）
    --report FILE     Markdown 报告（默认 ../ref/seo-geo/canonical-report.md）
    --candidates DIR  候选 _redirects 输出目录（默认 ../ref/seo-geo/candidates）
    --prose-sim F     描述相似度阈值（默认 0.95）
    --table-sim F     规格表相似度阈值（默认 0.90）
    --thin-img N      薄内容判定：图片数 < N 且描述 < 200 字时改跳分类页（默认 1）
"""

from __future__ import annotations

import argparse
import collections
import difflib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SITE = os.path.join(ROOT, "site")
DEFAULT_MAP = os.path.join(ROOT, "ref", "seo-geo", "canonical-map.json")
DEFAULT_REPORT = os.path.join(ROOT, "ref", "seo-geo", "canonical-report.md")
DEFAULT_CAND = os.path.join(ROOT, "ref", "seo-geo", "candidates")
DEFAULT_APPLIED = os.path.join(ROOT, "ref", "seo-geo", "canonical-applied-report.md")
DEFAULT_REDMAP = os.path.join(ROOT, "ref", "seo-geo", "redirect-map.json")
DEFAULT_WORKER = os.path.join(ROOT, "ref", "seo-geo", "cloudflare-worker-redirect.js")
BASE_URL = "https://axirack.com"

LANGS = ("en", "ru", "fa")
LANG_PREFIX = {"en": "", "ru": "ru/", "fa": "fa/"}

# ---------------------------------------------------------------- 营销噪音词
# 竞品 slug 里常见的营销前缀/后缀：越少越"干净"，越干净越适合当权威 URL。
NOISE_WORDS = frozenset((
    "original", "oem", "odm", "wholesale", "hotsale", "hotsell", "hot",
    "bestprice", "best", "cheap", "cheapest", "price", "discount", "sale",
    "quality", "highquality", "newest", "brandnew", "newgenuine", "genuine",
    "authentic", "preowned", "secondhand", "used", "professional",
    "highperformance", "highend", "top", "premium", "free", "promotion",
    "promo", "goodprice", "good", "instock", "factory", "supply", "special",
    "bigdiscount", "high", "new",
))

# 分类 → 语义合理度（数值越小越优先作为权威页归属分类）。
# 同一型号被分到两个分类时，选「更像该型号」的那个。
CAT_PRIORITY = {
    "servers": 0,
    "server-parts": 1,
    "storage": 2,
    "pc": 3,
    "gpu": 4,
    "enterprise-switches": 5,
    "fiber-switches": 6,
    "network-security": 7,
    "optical-transceivers": 8,
    "dac-aoc-cables": 9,
    "cabling": 10,
    "surveillance": 11,
    "tape-library": 12,
}

# ---------------------------------------------------------------- 分类适配度
# 判重时会出现「同一型号被源站分到了两个分类」（例如竞品把 SR658 挂在 storage，
# 又挂在 servers）。此时不能靠 slug 噪音分决定胜者——必须靠**品类归属是否合理**：
# 一台机架服务器放进 /products/storage/ 是分类错误，会让产品落在错误的分类页里，
# 损害相关性与询盘。
# 做法：先用关键词算出这段内容「本该属于」的分类（best_cat），再按 fallback 顺序
# 给各候选分类排名，排名靠前者胜出。
CAT_KEYWORDS = {
    "servers": {
        "poweredge": 3, "proliant": 3, "rack server": 3, "rackmount server": 3,
        "tower server": 3, "gpu server": 3, "server chassis": 3, "enterprise server": 3,
        "thinksystem": 2, "inspur": 2, "server": 1, "sr658": 3, "sr650": 3,
        "sr588": 3, "sr630": 3, "nf5270": 3, "nf5466": 3, "nf5468": 3, "nf5280": 3,
        "nf3120": 3, "r750": 3, "r760": 3, "r740": 3, "r640": 3, "r650": 3,
        "r620": 3, "r730": 3, "r440": 3, "r470": 3, "r7525": 3, "r7625": 3,
        "r6715": 3, "r6615": 3, "h3c r4900": 3,
    },
    "server-parts": {
        "cpu": 3, "processor": 3, "hard drive": 3, "hdd": 3, "ssd": 3, "nvme": 3,
        "scsi": 3, "raid card": 3, "hba": 3, "motherboard": 3, "heatsink": 3,
        "backplane": 3, "network card": 3, "memory": 2, "ram": 2, "ddr": 2,
        "sas": 2, "adapter": 2, "power supply": 2, "fan": 2, "cage": 2,
        "m.2": 2, "controller": 2, "drive": 2,
    },
    "storage": {
        "storage array": 4, "powervault": 4, "me5024": 4, "me5012": 4,
        "me5016": 4, "powerstore": 4, "all-flash": 3, "data storage": 3,
        "storage system": 3, "disk library": 4, "unity": 3, "san": 3, "nas": 3,
        "netapp": 3, "3par": 4, "nimble": 4, "tape": 3,
    },
    "pc": {
        "laptop": 4, "notebook": 4, "elitebook": 4, "probook": 4, "thinkpad": 4,
        "all-in-one": 4, "imac": 4, "macbook": 4, "optiplex": 4, "thinkcentre": 4,
        "desktop": 3, "precision": 3, "monitor": 3, "workstation": 2, "mobile": 2,
        "tower computer": 3,
    },
    "gpu": {
        "graphics card": 4, "geforce": 4, "quadro": 4, "rtx a4000": 4,
        "rtx a2000": 4, "rtx 4000": 4, "rtx 5000": 4, "rtx 6000": 4,
        "vga": 3, "gpu card": 3, "a100": 3, "h100": 3, "l40": 3,
    },
    "enterprise-switches": {"access switch": 4, "tor switch": 4, "nexus": 4, "switch": 1},
    "fiber-switches": {"fiber switch": 4, "optical switch": 4, "nvidia switch": 4},
    "network-security": {"firewall": 4, "security appliance": 4, "utm": 3, "ips": 3},
    "optical-transceivers": {"transceiver": 4, "optical module": 4, "fiber module": 4,
                              "sfp": 3, "qsfp": 3},
    "dac-aoc-cables": {"dac": 4, "aoc": 4, "active optical cable": 4, "passive": 3},
    "cabling": {"patch cable": 4, "patch cord": 4, "cat6": 4, "cat8": 4,
                "trunk cable": 4, "fiber patch": 4, "cable": 1},
    "surveillance": {"camera": 4, "nvr": 4, "dvr": 4, "surveillance": 4},
    "tape-library": {"tape library": 4, "tape drive": 4, "lto": 4},
}

# 当内容「本该属于」best_cat 时，其它分类的合理度排序（越靠前越合理）。
CAT_FALLBACK_ORDER = {
    "servers": ["servers", "server-parts", "storage", "pc", "gpu", "tape-library",
                "enterprise-switches", "fiber-switches", "network-security",
                "optical-transceivers", "dac-aoc-cables", "cabling", "surveillance"],
    "server-parts": ["server-parts", "servers", "storage", "pc", "gpu",
                     "optical-transceivers", "network-security", "tape-library",
                     "enterprise-switches", "fiber-switches", "dac-aoc-cables",
                     "cabling", "surveillance"],
    "storage": ["storage", "servers", "server-parts", "tape-library", "pc",
                "network-security", "enterprise-switches", "fiber-switches",
                "optical-transceivers", "gpu", "dac-aoc-cables", "cabling",
                "surveillance"],
    "pc": ["pc", "gpu", "servers", "server-parts", "storage", "enterprise-switches",
           "fiber-switches", "network-security", "optical-transceivers",
           "dac-aoc-cables", "cabling", "surveillance", "tape-library"],
    "gpu": ["gpu", "pc", "servers", "server-parts", "storage",
            "enterprise-switches", "fiber-switches", "network-security",
            "optical-transceivers", "dac-aoc-cables", "cabling", "surveillance",
            "tape-library"],
}
for _c in CAT_KEYWORDS:
    CAT_FALLBACK_ORDER.setdefault(_c, [k for k in CAT_PRIORITY if k != _c])

RE_CANON = re.compile(r'(<link\s+rel="canonical"\s+href=")([^"]+)(">)', re.I)
RE_H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)
RE_IMG = re.compile(r'<img[^>]+src="([^"]+)"', re.I)
RE_TABLE = re.compile(r"<table.*?</table>", re.S | re.I)
RE_TAG = re.compile(r"<[^>]+>")
RE_PROSE = re.compile(r'<div class="pd-prose">(.*?)</div>', re.S | re.I)
RE_ALT = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', re.I)
RE_SALE_ID = re.compile(r"^sale-(\d+)")
RE_SLUG_TOKEN = re.compile(r"[a-z]*\d[a-z0-9]*")


# ---------------------------------------------------------------- 工具函数
def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", RE_TAG.sub(" ", s or "")).strip()


def slug_tokens(slug: str) -> list:
    """slug 切词（去掉 sale-id 前缀）。"""
    s = slug
    m = RE_SALE_ID.match(s)
    if m:
        s = s[m.end():]
    return [w for w in s.split("-") if w]


def model_tokens(slug: str) -> set:
    """提取「型号 token」：含数字的词（去掉 sale-id 本身）。

      sale-462700-h3c-s5590-24x4yc-ei  -> {24x4yc}
      sale-462701-h3c-s5590-24uxmc-ei  -> {24uxmc}   → 不同型号，不算重复
      sale-37840327-...-rtx-a2000-8gb  -> {a2000, 8gb}
    """
    return {w for w in slug_tokens(slug) if RE_SLUG_TOKEN.fullmatch(w)}


def noise_score(slug: str) -> int:
    """slug 里营销噪音词的数量（越少越好）。"""
    n = 0
    for w in slug_tokens(slug):
        ww = w.replace("-", "")
        if ww in NOISE_WORDS:
            n += 1
    return n


def has_dup_suffix(slug: str) -> int:
    """是否带 -2 / -3 这类抓取去重后缀（是则为输家）。"""
    m = re.search(r"-(\d+)$", slug)
    if m and int(m.group(1)) >= 2:
        return int(m.group(1))
    return 0


def similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def lang_of_path(path: str) -> str:
    """从站点路径前缀判断语言：/ru/... → ru，/fa/... → fa，其余 → en。"""
    if path.startswith("/ru/"):
        return "ru"
    if path.startswith("/fa/"):
        return "fa"
    return "en"


# ---------------------------------------------------------------- 分类适配度
def category_fit(cat: str, text: str) -> int:
    """该分类对这段内容的适配分（越高越贴切）。"""
    rules = CAT_KEYWORDS.get(cat)
    if not rules:
        return 0
    return sum(w for kw, w in rules.items() if kw in text)


def best_category(text: str):
    """这段内容「本该属于」的分类及其适配分。"""
    scored = sorted(((category_fit(c, text), c) for c in CAT_KEYWORDS),
                    key=lambda x: (-x[0], CAT_PRIORITY.get(x[1], 50)))
    return scored[0][1], scored[0][0]


def cat_rank(cat: str, best: str) -> int:
    """当内容本该属于 best 时，cat 这个分类的合理度排名（越小越合理）。"""
    order = CAT_FALLBACK_ORDER.get(best, [])
    return order.index(cat) if cat in order else len(order)


# ---------------------------------------------------------------- 数据模型
class Page:
    __slots__ = ("lang", "cat", "slug", "rel", "path", "url",
                 "h1", "prose", "tables", "imgs", "alt", "canon")

    def __init__(self, lang, cat, slug, rel, h1, prose, tables, imgs, alt, canon=None):
        self.lang = lang
        self.cat = cat
        self.slug = slug
        self.rel = rel            # 相对 site/ 的路径，如 products/pc/sale-x/index.html
        self.path = "/%sproducts/%s/%s/" % (LANG_PREFIX[lang], cat, slug)
        self.url = BASE_URL + self.path
        self.h1 = h1
        self.prose = prose
        self.tables = tables
        self.imgs = imgs
        self.alt = alt            # [(hreflang, href), ...]
        self.canon = canon        # 当前 canonical 的值

    def key(self):
        return (self.lang, self.cat, self.slug)

    def text(self):
        """用于分类适配度判断的检索文本。"""
        return ("%s %s %s" % (self.h1, self.slug.replace("-", " "),
                              self.prose[:800])).lower()

    def richness(self):
        """内容厚度（描述字数 + 图片数权重），越大内容越完整。"""
        return len(self.prose) + 100 * len(self.imgs)

    def score(self):
        """权威页打分（仅同分类簇内使用）：越小越权威。"""
        return (noise_score(self.slug),
                has_dup_suffix(self.slug),
                -self.richness(),
                len(self.slug),
                CAT_PRIORITY.get(self.cat, 50),
                self.slug)


# ---------------------------------------------------------------- 扫描
def scan_site(site: str, langs):
    """扫描 site/，返回 Page 列表（产品详情页）。"""
    pages = []
    for lang in langs:
        root = site if lang == "en" else os.path.join(site, lang)
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            # 英文层必须排除 ru/ 与 fa/ 子树，否则三语页面会被重复统计
            if lang == "en":
                dirnames[:] = [d for d in dirnames if d not in ("ru", "fa")]
            if "index.html" not in filenames:
                continue
            rel = os.path.relpath(os.path.join(dirpath, "index.html"), site).replace("\\", "/")
            parts = rel.split("/")
            if parts[0] in ("ru", "fa"):
                parts = parts[1:]
            # products/<cat>/<slug>/index.html
            if len(parts) != 4 or parts[0] != "products" or parts[3] != "index.html":
                continue
            cat, slug = parts[1], parts[2]
            if slug == "index.html":
                continue
            with open(os.path.join(dirpath, "index.html"), encoding="utf-8", errors="ignore") as f:
                html = f.read()
            m = RE_H1.search(html)
            h1 = norm_text(m.group(1)) if m else ""
            m = RE_PROSE.search(html)
            prose = norm_text(m.group(1)) if m else ""
            tables = [norm_text(t) for t in RE_TABLE.findall(html)]
            imgs = [i for i in RE_IMG.findall(html) if "/assets/products" in i]
            alt = [(a, b) for a, b in RE_ALT.findall(html)]
            mc = RE_CANON.search(html)
            canon = mc.group(2) if mc else None
            pages.append(Page(lang, cat, slug, rel, h1, prose, tables, imgs, alt, canon))
    return pages


# ---------------------------------------------------------------- 判重
def is_dup_pair(a: Page, b: Page, prose_sim: float, table_sim: float) -> bool:
    """判定两个页面是否指向同一型号（真重复）。

    前置硬约束：**a.lang == b.lang**。跨语言一律不算重复。
    """
    if a.lang != b.lang:
        return False
    if not a.h1 or a.h1 != b.h1:
        return False
    ta, tb = model_tokens(a.slug), model_tokens(b.slug)
    if not (ta == tb or ta <= tb or tb <= ta):
        return False
    if similarity(a.prose, b.prose) < prose_sim:
        return False
    if similarity(" | ".join(a.tables), " | ".join(b.tables)) < table_sim:
        return False
    return True


def find_clusters(pages, prose_sim, table_sim):
    """按 (语言, H1) 聚簇 + 并查集，得到真重复簇。

    必须按语言切：三语详情页的 H1 用的是同一个英文产品标题
    （只有 <title>/description 本地化），不切会把三语的同一型号并成 6 元素簇，
    进而产生跨语言的错误重定向。
    """
    by_key = collections.defaultdict(list)
    for p in pages:
        by_key[(p.lang, p.h1)].append(p)
    clusters = []
    for (lang, h1), group in by_key.items():
        if len(group) < 2:
            continue
        parent = list(range(len(group)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def union(i, j):
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri

        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                if is_dup_pair(group[i], group[j], prose_sim, table_sim):
                    union(i, j)
        buckets = collections.defaultdict(list)
        for i in range(len(group)):
            buckets[find(i)].append(group[i])
        for members in buckets.values():
            if len(members) > 1:
                clusters.append(members)
    return clusters


def find_cross_lang_siblings(pages):
    """跨语言同源产品：同一型号在另一种语言下的对应页。

    只做记录，**不参与**重复判定、不生成任何 301 / canonical 改写。
    """
    by_sig = collections.defaultdict(list)
    for p in pages:
        sig = model_tokens(p.slug)
        if not sig:
            continue
        by_sig[frozenset(sig)].append(p)
    out = []
    for sig, group in by_sig.items():
        langs = {p.lang for p in group}
        if len(langs) < 2:
            continue
        # 只在「同 sale-id 或同 H1」的强信号下登记，避免误连
        by_h1 = collections.defaultdict(list)
        for p in group:
            by_h1[p.h1].append(p)
        for h1, members in by_h1.items():
            if len({m.lang for m in members}) < 2:
                continue
            out.append(dict(
                h1=h1,
                model_tokens=sorted(sig),
                pages=[dict(lang=m.lang, cat=m.cat, slug=m.slug, path=m.path, url=m.url)
                       for m in sorted(members, key=lambda x: (x.lang, x.cat, x.slug))],
            ))
    return out


def check_hreflang(pages):
    """hreflang 自检：每个页面应有 en/ru/fa/x-default 四条，且指向同语言路径。"""
    issues = []
    for p in pages:
        got = dict(p.alt)
        expect = {"en", "ru", "fa", "x-default"}
        if set(got) != expect:
            issues.append(dict(page=p.rel, issue="hreflang 集合不全",
                               found=sorted(got), expected=sorted(expect)))
            continue
        for hl, href in got.items():
            if hl == "x-default":
                if not href.startswith(BASE_URL + "/"):
                    issues.append(dict(page=p.rel, issue="x-default 未指向英文页", href=href))
                continue
            if not href.startswith(BASE_URL + "/" + LANG_PREFIX[hl]):
                issues.append(dict(page=p.rel, issue="hreflang %s 指向了别的语言" % hl, href=href))
    return issues


# ---------------------------------------------------------------- 决策
def decide(clusters, thin_img):
    """对每个簇选出权威页，其余判为输家。

    胜者排序（先分类归属、再内容、再 URL 观感）：
      1. 自身分类对内容有实际关键词命中（fit > 0）优先
      2. 按「内容本该属于的分类」的 fallback 顺序排名（越小越合理）
         —— 这一步专门解决「机架服务器被源站挂到 /storage/」这类分类错误
      3. 内容更完整（描述更长、图片更多）
      4. slug 营销噪音更少
      5. 无 -2 抓取去重后缀
      6. slug 更短 → slug 字典序
    """
    decisions = []
    for members in clusters:
        text = members[0].text()
        best, _best_fit = best_category(text)

        def key(m, _text=text, _best=best):
            return (0 if category_fit(m.cat, _text) > 0 else 1,
                    cat_rank(m.cat, _best),
                    -m.richness(),
                    noise_score(m.slug),
                    has_dup_suffix(m.slug),
                    len(m.slug),
                    m.slug)

        members = sorted(members, key=key)
        winner = members[0]
        losers = []
        for m in members[1:]:
            # 薄内容输家：图片极少且描述很短 → 没有独立价值，改跳分类页
            if len(m.imgs) < thin_img and len(m.prose) < 200:
                losers.append((m, "category"))
            else:
                losers.append((m, "sibling"))
        decisions.append(dict(
            lang=winner.lang,
            h1=winner.h1,
            best_category=best,
            winner=dict(lang=winner.lang, cat=winner.cat, slug=winner.slug,
                        path=winner.path, url=winner.url, rel=winner.rel),
            losers=[dict(lang=m.lang, cat=m.cat, slug=m.slug, path=m.path,
                         url=m.url, rel=m.rel, action=act,
                         img_count=len(m.imgs), prose_len=len(m.prose))
                    for m, act in losers],
        ))
    return decisions


def build_redirect_map(decisions, site):
    """生成 _redirects 条目 + canonical 改写映射（含跨语言硬拦截）。"""
    losers = {}
    for d in decisions:
        for l in d["losers"]:
            losers[(l["lang"], l["cat"], l["slug"])] = l
    winners = {}
    for d in decisions:
        winners[(d["winner"]["lang"], d["winner"]["cat"], d["winner"]["slug"])] = d["winner"]

    redirects = []
    canonical = {}
    skipped = []
    for d in decisions:
        w = d["winner"]
        for l in d["losers"]:
            # ---- 硬约束 1：源与目标必须同语言 ----
            if l["lang"] != w["lang"]:
                skipped.append((l["url"], "跨语言目标被拒绝（%s → %s）" % (l["lang"], w["lang"])))
                continue
            if l["action"] == "category":
                target = "/%sproducts/%s/" % (LANG_PREFIX[l["lang"]], l["cat"])
            else:
                target = w["path"]
            # ---- 硬约束 2：目标文件必须真实存在 ----
            tgt_file = os.path.join(site, target.strip("/").replace("/", os.sep), "index.html")
            if not os.path.exists(tgt_file):
                skipped.append((l["url"], "目标文件不存在：%s" % target))
                continue
            # ---- 硬约束 3：目标不能是别的输家（防链/防环）----
            tgt_key = None
            for cand in winners.values():
                if cand["lang"] == l["lang"] and cand["path"] == target:
                    tgt_key = (cand["lang"], cand["cat"], cand["slug"])
            if tgt_key and tgt_key in losers:
                skipped.append((l["url"], "目标自身是输家（重定向链）"))
                continue
            # ---- 硬约束 4：目标语言前缀必须与源一致 ----
            if lang_of_path(target) != lang_of_path(l["path"]):
                skipped.append((l["url"], "目标语言前缀不一致"))
                continue
            redirects.append(dict(source=l["path"], target=target, code=301,
                                  source_url=l["url"], target_url=BASE_URL + target))
            canonical[l["rel"]] = BASE_URL + target
    return redirects, canonical, skipped


def self_check(redirects, canonical):
    """自检三问（写进报告，必须能被机器复核）。"""
    total = len(redirects)
    cross_to_en = 0
    for r in redirects:
        src_lang = lang_of_path(r["source"])
        tgt_lang = lang_of_path(r["target"])
        if src_lang in ("ru", "fa") and tgt_lang == "en":
            cross_to_en += 1
    same_lang = all(lang_of_path(r["source"]) == lang_of_path(r["target"]) for r in redirects)
    # canonical 改写同样复核
    canon_cross_to_en = 0
    for rel, target in canonical.items():
        if rel.startswith("ru/") or rel.startswith("fa/"):
            if not target.startswith(BASE_URL + "/ru/") and not target.startswith(BASE_URL + "/fa/"):
                canon_cross_to_en += 1
    return dict(
        total_rewrites=total,
        cross_lang_to_english=cross_to_en,
        canonical_cross_lang_to_english=canon_cross_to_en,
        all_same_language=bool(same_lang),
        verdict=("PASS" if cross_to_en == 0 and canon_cross_to_en == 0 and same_lang
                 else "FAIL"),
    )


# ---------------------------------------------------------------- 一致性检查
def parse_path_info(path: str):
    """把站点路径解析成 (lang, cat, slug)。"""
    for lang in ("ru", "fa"):
        if path.startswith("/%s/" % lang):
            rest = path[len(lang) + 1:]
            break
    else:
        lang = "en"
        rest = path[1:]
    parts = [p for p in rest.split("/") if p]
    if len(parts) >= 3 and parts[0] == "products":
        return lang, parts[1], parts[2]
    return lang, None, None


def build_hreflang_map(pages, decisions):
    """收敛后需要改写的 hreflang。

    机制：权威页 A（en）与它的兄弟页 A'（ru/fa）**共用同一个 slug**。
    A' 被 301 到同语言的权威页后，A 的 hreflang 里指向 A' 的那条就变成了
    「指向一个会 301 的 URL」——搜索引擎会认为该语言版本不存在。
    所以收敛必须**三语同进同退**，并且把权威页的 hreflang 一起改到收敛后的兄弟页。
    """
    # loser (lang, cat, slug) → winner (lang, cat, slug)
    loser_to_winner = {}
    for d in decisions:
        w = d["winner"]
        for l in d["losers"]:
            loser_to_winner[(l["lang"], l["cat"], l["slug"])] = (w["lang"], w["cat"], w["slug"])

    loser_paths = set()
    for (lang, cat, slug) in loser_to_winner:
        loser_paths.add("/%sproducts/%s/%s/" % (LANG_PREFIX[lang], cat, slug))

    href_map = {}
    for p in pages:
        new_targets = {}
        for hl, href in p.alt:
            if hl == "x-default":
                continue
            path = href[len(BASE_URL):] if href.startswith(BASE_URL) else href
            info = parse_path_info(path)
            if info in loser_to_winner:
                wl, wc, ws = loser_to_winner[info]
                newpath = "/%sproducts/%s/%s/" % (LANG_PREFIX[wl], wc, ws)
                new_targets[href] = BASE_URL + newpath
        if new_targets:
            href_map[p.rel] = new_targets
    return href_map, loser_to_winner, loser_paths


def check_consistency(pages, decisions, redirects, canonical, site_dir=None):
    """启用前的四道一致性检查（任一不过 → 不允许启用）。"""
    res = {}
    by_lang = collections.defaultdict(list)
    for d in decisions:
        by_lang[d["lang"]].append(d)

    # ---- 1. 簇同构性：三语的判定结果必须一致 ----
    def sig(d):
        """簇的型号签名：权威页 + 输家的 slug 集合（去掉营销噪音词后比较）。"""
        return tuple(sorted([d["winner"]["slug"]] + [l["slug"] for l in d["losers"]]))

    en_sigs = {sig(d) for d in by_lang.get("en", [])}
    iso_issues = []
    for lang in ("ru", "fa"):
        other = {sig(d) for d in by_lang.get(lang, [])}
        only_en = en_sigs - other
        only_other = other - en_sigs
        if only_en or only_other:
            iso_issues.append(dict(
                lang=lang,
                only_en=sorted(only_en)[:5], only_other=sorted(only_other)[:5],
                only_en_count=len(only_en), only_other_count=len(only_other)))
    res["cluster_isomorphism"] = dict(
        en_clusters=len(by_lang.get("en", [])), ru_clusters=len(by_lang.get("ru", [])),
        fa_clusters=len(by_lang.get("fa", [])),
        isomorphic=not iso_issues, issues=iso_issues)

    # ---- 2. hreflang 完整性：要 301 的页，其三语兄弟页必须同进同退 ----
    #
    # 「同进同退」有两种合法状态，闸门必须同时认：
    #   (a) 收敛前：输家页的 hreflang 兄弟页**也都在输家名单里** → 会一起被 301；
    #   (b) 收敛后：输家页的 hreflang 兄弟页**已经指向收敛后的权威页**。
    # 只认 (a) 的话，收敛完成后再跑一次闸门反而会 FAIL —— 那是闸门自己
    # 的状态盲区，不是站点出了问题。
    href_map, loser_to_winner, loser_paths = build_hreflang_map(pages, decisions)

    # 簇签名 → 各语言的权威页路径（用于判定「已经收敛」）
    def sig_of(d):
        return tuple(sorted([d["winner"]["slug"]] + [l["slug"] for l in d["losers"]]))

    sig_winner = {}
    for d in decisions:
        sig_winner.setdefault(sig_of(d), {})[d["lang"]] = d["winner"]["path"]
    # 输家 → 它所在簇的三语权威页路径集合
    loser_converged_paths = {}
    for d in decisions:
        conv = set(sig_winner.get(sig_of(d), {}).values())
        for l in d["losers"]:
            loser_converged_paths[(l["lang"], l["cat"], l["slug"])] = conv

    hl_issues = []
    already_converged = 0
    for (lang, cat, slug), (wl, wc, ws) in loser_to_winner.items():
        src_path = "/%sproducts/%s/%s/" % (LANG_PREFIX[lang], cat, slug)
        page = next((p for p in pages if p.lang == lang and p.cat == cat and p.slug == slug), None)
        if page is None:
            hl_issues.append(dict(page=src_path, issue="找不到该输家页"))
            continue
        conv = loser_converged_paths.get((lang, cat, slug), set())
        for hl, href in page.alt:
            if hl == "x-default":
                continue
            sib = href[len(BASE_URL):] if href.startswith(BASE_URL) else href
            if sib in loser_paths:
                continue                      # (a) 收敛前：兄弟页同进同退
            if sib in conv:
                already_converged += 1
                continue                      # (b) 收敛后：已指向权威页
            hl_issues.append(dict(page=src_path, issue="hreflang 兄弟页 %s 未同进同退" % hl,
                                  href=href))
    res["hreflang_completeness"] = dict(
        losers=len(loser_to_winner), issues=hl_issues,
        hreflang_rewrites=len(href_map),
        already_converged=already_converged,
        state=("已收敛" if already_converged and not href_map else "待收敛"),
        ok=not hl_issues)

    # ---- 3. 收敛后自引用校验 ----
    selfref_bad = []
    cross_lang_bad = []
    kept_pages = [p for p in pages if p.key() not in loser_to_winner]
    canon_by_rel = dict(canonical)
    for p in kept_pages:
        own = BASE_URL + p.path
        cur = p.canon
        if cur is not None and cur != own:
            selfref_bad.append(dict(page=p.rel, canonical=cur, expected=own))
        if cur is not None and lang_of_path(cur[len(BASE_URL):]) != p.lang:
            cross_lang_bad.append(dict(page=p.rel, canonical=cur))
        # 收敛后是否还有 hreflang 指向会被 301 的 URL
        fixed = href_map.get(p.rel, {})
        for hl, href in p.alt:
            target = fixed.get(href, href)
            tpath = target[len(BASE_URL):] if target.startswith(BASE_URL) else target
            if tpath in loser_paths:
                selfref_bad.append(dict(page=p.rel, issue="收敛后 hreflang 仍指向会 301 的 URL",
                                        href=target))
    res["post_convergence"] = dict(
        kept_pages=len(kept_pages),
        canonical_not_self_referencing=len(selfref_bad),
        cross_language_canonical=len(cross_lang_bad),
        hreflang_pointing_to_redirect=len([x for x in selfref_bad if "issue" in x]),
        ok=not selfref_bad and not cross_lang_bad)

    # ---- 4. sitemap 一致性 ----
    sm_path = os.path.join(site_dir or DEFAULT_SITE, "sitemap.xml")
    sm_urls = 0
    if os.path.isfile(sm_path):
        with open(sm_path, encoding="utf-8", errors="ignore") as f:
            sm_urls = len(re.findall(r"<loc>", f.read()))
    res["sitemap"] = dict(
        current_urls=sm_urls,
        will_remove=len(redirects),
        after_urls=sm_urls - len(redirects),
        note="部署阶段必须重跑 `python tools/seo_geo_automation.py sitemap`（rebuild.py 已内置）")

    res["verdict"] = "PASS" if (res["cluster_isomorphism"]["isomorphic"]
                                and res["hreflang_completeness"]["ok"]
                                and res["post_convergence"]["ok"]) else "FAIL"
    return res, href_map


# ---------------------------------------------------------------- 写入
def apply_canonical(site, mapping):
    """改写 canonical 标签（幂等：已是目标值则不动）。

    ⚠️ 已废弃：只改 canonical、不改 hreflang、不落 _redirects、不动 sitemap，
    会留下「一半收敛」的危险中间态。写盘请一律走 `converge_site()`（原子操作）。
    保留此函数仅为兼容旧调用，不再被 main() 调用。
    """
    changed = 0
    for rel, target in sorted(mapping.items()):
        fp = os.path.join(site, rel.replace("/", os.sep))
        if not os.path.exists(fp):
            continue
        with open(fp, encoding="utf-8") as f:
            html = f.read()
        m = RE_CANON.search(html)
        if not m or m.group(2) == target:
            continue
        new = RE_CANON.sub(lambda mm: mm.group(1) + target + mm.group(3), html, count=1)
        with open(fp, "w", encoding="utf-8", newline="") as f:
            f.write(new)
        changed += 1
    return changed


def render_redirects(redirects):
    """渲染 Cloudflare Pages / Netlify 语法的 _redirects 文本（确定性排序 → 幂等）。

    ⚠️⚠️ **本站当前不会读这个文件**：`axirack.com` 走 Cloudflare 代理 → GitHub Pages，
    而 **GitHub Pages 不解析 `_redirects`**（那是 Netlify / Cloudflare Pages 的约定）。
    所以本文件只是「将来迁 Cloudflare Pages 时的现成资产」，**现在不生效**。
    现在真正生效的收敛手段是 **canonical（无条件生效）**；
    要真 301，必须由用户在 Cloudflare 后台部署 Worker
    （脚本见 `ref/seo-geo/cloudflare-worker-redirect.js`）。

    ⚠️ 头部**不写生成时间戳**：`site/_redirects` 是要进 Git 的产物，
    带时间戳会让每次 CI 重建都产生一处 diff → 触发无意义的提交与 Cloudflare 重建循环。
    """
    lines = [
        "# Axirack —— 同语言内同型号重复 URL 301 归一（Netlify / Cloudflare Pages 语法）",
        "# ⚠️ GitHub Pages 不读本文件，现在不生效；保留它只为将来迁 Cloudflare Pages 时可直接使用。",
        "#    当前生效的收敛手段 = canonical（同语言权威页）+ sitemap 剔除 + hreflang 同步。",
        "#    要真 301：在 Cloudflare 后台部署 Worker（ref/seo-geo/cloudflare-worker-redirect.js）。",
        "# 生成器：tools/fix_canonical.py（--write-site，原子操作）",
        "# 规则自上而下匹配，第一条命中即生效；source 精确匹配（区分大小写）",
        "# 注意：本文件所有 source/target 均在同一语言内（en↔en、ru↔ru、fa↔fa）",
        "# 被 301 的页面：canonical 指向同语言权威页，hreflang 指向收敛后的三语权威页，",
        "#                并且不再出现在 sitemap.xml 里（sitemap 生成时读 ref/seo-geo/redirect-map.json 自动排除）",
    ]
    seen = set()
    for r in sorted(redirects, key=lambda x: x["source"]):
        if r["source"] in seen:
            continue
        seen.add(r["source"])
        lines.append("%s  %s  %d" % (r["source"], r["target"], r["code"]))
    lines.append("# 规则条数：%d" % len(seen))
    return "\n".join(lines) + "\n", len(seen)


def redirect_map_dict(redirects):
    """L3 机器可读映射：{"/旧路径/": "/新路径/"}（路径带尾斜杠，同语言）"""
    out = {}
    for r in sorted(redirects, key=lambda x: x["source"]):
        if r["source"] in out:
            continue
        out[r["source"]] = r["target"]
    return out


def write_redirect_map_json(path, redirects):
    """写 `ref/seo-geo/redirect-map.json`（L3）。

    这是 sitemap 排除逻辑与所有校验的**唯一权威来源**
    （不再依赖 `_redirects` —— 那个文件 GitHub Pages 不读）。
    """
    m = redirect_map_dict(redirects)
    payload = {
        "version": 1,
        "generated": datetime.now().isoformat(timespec="seconds"),
        "count": len(m),
        "note": ("同语言内同型号重复 URL 的合并映射。source/target 均为 URL 路径（带尾斜杠），"
                 "绝不跨语言。sitemap 生成、audit 豁免、Cloudflare Worker 均读此文件。"),
        "map": m,
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    return path, len(m)


def write_cloudflare_worker(path, redirects):
    """写 `ref/seo-geo/cloudflare-worker-redirect.js`（L2）。

    Cloudflare Worker 才能在 axirack.com 上发**真 301**（GitHub Pages 发不出）。
    单例 Redirects 免费版只有 10 条，且这些重复项是同一商品号的随机截断后缀，
    无法用通配规则压缩 → 只能用 Worker 内嵌完整映射。
    """
    m = redirect_map_dict(redirects)
    lines = []
    lines.append("/**")
    lines.append(" * Axirack —— 同语言内同型号重复 URL 的真 301（Cloudflare Worker）")
    lines.append(" *")
    lines.append(" * 为什么需要它")
    lines.append(" * --------------")
    lines.append(" * 本站 axirack.com 是 Cloudflare 代理 → GitHub Pages。")
    lines.append(" * GitHub Pages **不支持**服务器端重定向配置（官方只提供 Jekyll 的")
    lines.append(" * jekyll-redirect-from 插件），`_redirects` 是 Netlify / Cloudflare Pages 的约定，")
    lines.append(" * GitHub Pages 会当普通文件忽略。所以真 301 只能落在 Cloudflare 层。")
    lines.append(" *")
    lines.append(" * 为什么不用 Single Redirects")
    lines.append(" * ----------------------")
    lines.append(" * 免费版只有 10 条规则，覆盖不了 %d 条；而且这些重复项是同一商品号的" % len(m))
    lines.append(" * 随机截断后缀，无法用通配规则压缩。只能用 Worker 内嵌完整映射。")
    lines.append(" *")
    lines.append(" * 部署步骤")
    lines.append(" * ----------")
    lines.append(" * 1) Cloudflare Dashboard → Workers & Pages → Create → Worker")
    lines.append(" * 2) 点 Deploy → Edit code → 粘贴本文件全部内容 → Deploy")
    lines.append(" * 3) Settings → Triggers → Add route")
    lines.append(" *    - 路由：`axirack.com/*`")
    lines.append(" *    - Zone：`axirack.com`")
    lines.append(" * 4) 验证：curl -I https://axirack.com<任一旧路径>  应返回 301 + Location")
    lines.append(" *")
    lines.append(" * 注意")
    lines.append(" * ----")
    lines.append(" * · 本映射**只做同语言跳转**（en↔en、ru↔ru、fa↔fa），绝不跨语言。")
    lines.append(" * · 路径大小写敏感、尾斜杠必须与站点实际路径完全一致。")
    lines.append(" * · 未命中的请求直接透传给 GitHub Pages（return fetch(request)）。")
    lines.append(" * · 生效后，本脚本的 canonical 收敛仍然保留（双保险，不冲突）。")
    lines.append(" */")
    lines.append("")
    lines.append("const REDIRECTS = {")
    for src in sorted(m):
        lines.append('  %s: %s,' % (json.dumps(src), json.dumps(m[src])))
    lines.append("};")
    lines.append("")
    lines.append("export default {")
    lines.append("  async fetch(request) {")
    lines.append("    const url = new URL(request.url);")
    lines.append("    const target = REDIRECTS[url.pathname];")
    lines.append("    if (target) {")
    lines.append("      return new Response(null, {")
    lines.append('        status: 301,')
    lines.append('        headers: { "Location": "https://axirack.com" + target },')
    lines.append("      });")
    lines.append("    }")
    lines.append("    return fetch(request);")
    lines.append("  },")
    lines.append("};")
    lines.append("")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return path, len(m)


def write_redirects_to(path, redirects):
    text, n = render_redirects(redirects)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path, n


# ==============================================================================
# 原子收敛：--write-site 的一次性完整操作
# ==============================================================================
#
# 设计约束
#   * 原子：所有新内容先在内存算好，再逐个「同目录临时文件 + os.replace」落盘；
#           任一步抛错 → 用内存备份把已改文件全部还原（新建文件则删除），不留半成品。
#   * 幂等：内容已是目标值就不动；第二次执行是 no-op。
#   * 只读优先：不带 --write-site 绝不写 site/。

RE_ALT_LINK = re.compile(
    r'<link\s+rel="alternate"\s+hreflang="([^"]+)"\s+href="([^"]+)"\s*/?>', re.I)


def atomic_write_text(path, text):
    """原子写：同目录临时文件 → os.replace（与 seo_geo_automation.py 同口径）。"""
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".fixcanon_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def rewrite_canonical_text(html, target):
    """canonical → target。已是目标值则原样返回（幂等）。"""
    m = RE_CANON.search(html)
    if not m or m.group(2) == target:
        return html, False
    out = RE_CANON.sub(lambda mm: mm.group(1) + target + mm.group(3), html, count=1)
    return out, True


def rewrite_hreflang_text(html, targets):
    """把 hreflang 四元组里指向 301 页的 href 换成收敛后的权威 URL。"""
    if not targets:
        return html, 0
    hits = 0

    def _sub(m):
        nonlocal hits
        hl, href = m.group(1), m.group(2)
        new = targets.get(href)
        if not new:
            return m.group(0)
        hits += 1
        return '<link rel="alternate" hreflang="%s" href="%s">' % (hl, new)

    return RE_ALT_LINK.sub(_sub, html), hits


def sitemap_without_urls(sitemap_text, remove_urls):
    """从 sitemap.xml 文本里剔除指定的 <url> 块（其余内容逐字保留）。

    ⚠️ 剔除时必须把游标 `pos` 推进到被删块的末尾，否则「块之间的间隙文本」
    会把被删块的内容又带进输出 —— 计数显示删了 N 条，文件却没变。
    （这是实测踩过的坑：删 303 条后 sitemap 仍是 4692。）
    """
    if not remove_urls:
        return sitemap_text, 0
    out = []
    removed = 0
    pos = 0
    for m in re.finditer(r"<url>.*?</url>", sitemap_text, re.S):
        block = m.group(0)
        lm = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block)
        loc = lm.group(1) if lm else ""
        if loc in remove_urls:
            removed += 1
            pos = m.end()          # ← 关键：跳过被删块自身的文本
            continue
        out.append(sitemap_text[pos:m.start()])
        out.append(block)
        pos = m.end()
    out.append(sitemap_text[pos:])
    new_text = "".join(out)
    # 自检：实际 URL 数必须真的少了 removed 条
    before = len(re.findall(r"<loc>", sitemap_text))
    after = len(re.findall(r"<loc>", new_text))
    if before - after != removed:
        raise RuntimeError("sitemap 剔除不一致：声明删 %d 条，实际 %d → %d"
                           % (removed, before, after))
    return new_text, removed


def page_url(lang, cat, slug):
    return "%s/%sproducts/%s/%s/" % (BASE_URL, LANG_PREFIX[lang], cat, slug)


# ---------------------------------------------------------------- 收敛计划
def build_convergence_plan(site, canonical_map, href_map, redirects):
    """算出收敛后的**全部新内容**（纯内存，不落盘）。

    返回 plan：
      files        {abs_path: {"new": str, "orig": str|None, "rel": str}}
      redirects_text / sitemap_text / sitemap_removed
      canonical_hits / hreflang_hits
    """
    site = os.path.abspath(site)
    affected = sorted(set(canonical_map) | set(href_map))
    files = {}
    canon_hits = 0
    href_hits = 0
    for rel in affected:
        ap = os.path.join(site, rel.replace("/", os.sep))
        if not os.path.exists(ap):
            continue
        with open(ap, encoding="utf-8", errors="ignore") as f:
            orig = f.read()
        new = orig
        if rel in canonical_map:
            new, changed = rewrite_canonical_text(new, canonical_map[rel])
            if changed:
                canon_hits += 1
        if rel in href_map:
            new, hits = rewrite_hreflang_text(new, href_map[rel])
            href_hits += hits
        if new != orig:
            files[ap] = {"new": new, "orig": orig, "rel": rel}

    redirects_path = os.path.join(site, "_redirects")
    redirects_text, n_redirects = render_redirects(redirects)
    redirects_orig = None
    if os.path.exists(redirects_path):
        with open(redirects_path, encoding="utf-8", errors="ignore") as f:
            redirects_orig = f.read()
    if redirects_text != redirects_orig:
        files[redirects_path] = {"new": redirects_text, "orig": redirects_orig,
                                  "rel": "_redirects"}

    sitemap_path = os.path.join(site, "sitemap.xml")
    sitemap_new = None
    sitemap_orig = None
    removed_urls = 0
    if os.path.exists(sitemap_path):
        with open(sitemap_path, encoding="utf-8", errors="ignore") as f:
            sitemap_orig = f.read()
        remove_urls = {r["source_url"] for r in redirects}
        sitemap_new, removed_urls = sitemap_without_urls(sitemap_orig, remove_urls)
        if sitemap_new != sitemap_orig:
            files[sitemap_path] = {"new": sitemap_new, "orig": sitemap_orig,
                                   "rel": "sitemap.xml"}

    return {
        "files": files,
        "redirects_text": redirects_text,
        "redirects_entries": n_redirects,
        "sitemap_text": sitemap_new,
        "sitemap_removed": removed_urls,
        "canonical_hits": canon_hits,
        "hreflang_hits": href_hits,
    }


# ---------------------------------------------------------------- 收敛校验
def verify_plan(site, plan, redirects, langs=("en", "ru", "fa")):
    """对**收敛后的状态**做全量校验（dry-run 与真写盘共用同一套）。

    校验清单：
      ①  每个 301 目标文件在 site/ 中**真实存在**
      ②  301 源与目标**同语言**（跨语言改写数必须为 0）
      ③  **无重定向链**（A→B 且 B→C）与**无自环**（A→A）
      ④  每页 hreflang 四元组完整（en + ru + fa + x-default 一个不缺）
      ⑤  四元组**互指一致**（存活页之间）
      ⑥  **没有任何 alternate 指向会被 301 的 URL**
      ⑦  存活页 canonical 仍自引用；被 301 页 canonical 指向同语言权威页
      ⑧  sitemap 与页面集合一致（存活页都在，被 301 的都不在）
    """
    site = os.path.abspath(site)
    src_paths = {r["source"] for r in redirects}
    src_norm = {s.rstrip("/") for s in src_paths}
    tgt_norm = {r["target"].rstrip("/") for r in redirects}

    # ---- ③ 重定向链 / 自环 ----
    chains = []
    self_loops = []
    for r in redirects:
        if r["target"].rstrip("/") == r["source"].rstrip("/"):
            self_loops.append(r["source"])
        elif r["target"].rstrip("/") in src_norm:
            chains.append((r["source"], r["target"]))

    # ---- ① 目标文件存在性（逐条） ----
    missing_targets = []
    for r in redirects:
        tgt_file = os.path.join(site, r["target"].strip("/").replace("/", os.sep), "index.html")
        if not os.path.isfile(tgt_file):
            missing_targets.append(r["target"])

    # ---- ② 跨语言 ----
    cross_lang = []
    for r in redirects:
        if lang_of_path(r["source"]) != lang_of_path(r["target"]):
            cross_lang.append((r["source"], r["target"]))

    # ---- 收敛后的页面状态（canonical + hreflang），优先取计划里的新内容 ----
    def content_of(rel):
        ap = os.path.join(site, rel.replace("/", os.sep))
        for p, info in plan["files"].items():
            if info["rel"] == rel:
                return info["new"]
        if os.path.isfile(ap):
            with open(ap, encoding="utf-8", errors="ignore") as f:
                return f.read()
        return None

    pages = []
    for lang in langs:
        root = site if lang == "en" else os.path.join(site, lang)
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            if lang == "en":
                dirnames[:] = [d for d in dirnames if d not in ("ru", "fa")]
            if "index.html" not in filenames:
                continue
            rel = os.path.relpath(os.path.join(dirpath, "index.html"), site).replace("\\", "/")
            parts = rel.split("/")
            if parts[0] in ("ru", "fa"):
                parts = parts[1:]
            if len(parts) != 4 or parts[0] != "products" or parts[3] != "index.html":
                continue
            html = content_of(rel)
            if html is None:
                continue
            mc = RE_CANON.search(html)
            alt = RE_ALT.findall(html)
            pages.append({
                "lang": lang, "cat": parts[1], "slug": parts[2], "rel": rel,
                "path": "/%sproducts/%s/%s/" % (LANG_PREFIX[lang], parts[1], parts[2]),
                "canon": mc.group(2) if mc else None,
                "alt": alt,
            })

    by_path = {p["path"]: p for p in pages}
    quad_bad = []        # ④ 四元组不完整
    hl_to_301 = []       # ⑥ alternate 指向会被 301 的 URL
    not_self = []        # ⑦ 存活页 canonical 非自引用
    canon_cross = []     # ⑦ canonical 跨语言
    canon_missing = []   # ⑦ canonical 缺失

    for p in pages:
        codes = {c for c, _ in p["alt"]}
        need = {"en", "ru", "fa", "x-default"}
        if codes != need:
            quad_bad.append({"page": p["path"], "codes": sorted(codes),
                             "missing": sorted(need - codes)})
        for hl, href in p["alt"]:
            hpath = href[len(BASE_URL):] if href.startswith(BASE_URL) else href
            if hpath.rstrip("/") in src_norm:
                hl_to_301.append({"page": p["path"], "hreflang": hl, "href": href})
        if not p["canon"]:
            canon_missing.append(p["path"])
        else:
            cpath = p["canon"][len(BASE_URL):] if p["canon"].startswith(BASE_URL) else p["canon"]
            if lang_of_path(cpath) != p["lang"]:
                canon_cross.append({"page": p["path"], "canonical": p["canon"]})
            elif p["path"].rstrip("/") in src_norm:
                pass        # 被 301 的页：canonical 指向权威页是正确做法
            elif cpath.rstrip("/") != p["path"].rstrip("/"):
                not_self.append({"page": p["path"], "canonical": p["canon"]})

    # ---- ⑤ 互指一致（只在存活页之间检查） ----
    reciprocal_bad = []
    for p in pages:
        if p["path"].rstrip("/") in src_norm:
            continue      # 被 301 的页指向权威页，不参与互指一致性
        for hl, href in p["alt"]:
            if hl == "x-default":
                continue
            hpath = href[len(BASE_URL):] if href.startswith(BASE_URL) else href
            other = by_path.get(hpath)
            if other is None:
                continue
            back = None
            for c2, h2 in other["alt"]:
                if c2 == p["lang"]:
                    back = h2
            mine = None
            for c1, h1 in p["alt"]:
                if c1 == other["lang"]:
                    mine = h1
            if not back or not mine:
                continue
            bp = back[len(BASE_URL):] if back.startswith(BASE_URL) else back
            mp = mine[len(BASE_URL):] if mine.startswith(BASE_URL) else mine
            if bp.rstrip("/") != p["path"].rstrip("/") or mp.rstrip("/") != other["path"].rstrip("/"):
                reciprocal_bad.append({"page": p["path"], "hreflang": hl, "href": href,
                                       "back": back})

    # ---- ⑧ sitemap 一致性 ----
    sm_text = plan.get("sitemap_text")
    if sm_text is None:
        sp = os.path.join(site, "sitemap.xml")
        if os.path.isfile(sp):
            with open(sp, encoding="utf-8", errors="ignore") as f:
                sm_text = f.read()
    sm_urls = set(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sm_text or ""))
    live_urls = {BASE_URL + p["path"] for p in pages
                 if p["path"].rstrip("/") not in src_norm}
    redirect_urls = {r["source_url"] for r in redirects}
    sm_missing = sorted(live_urls - sm_urls)
    sm_has_redirected = sorted(sm_urls & redirect_urls)

    checks = [
        ("301 目标文件真实存在", not missing_targets,
         "%d/%d 条目标存在" % (len(redirects) - len(missing_targets), len(redirects))),
        ("跨语言改写数 = 0", not cross_lang, "%d 处" % len(cross_lang)),
        ("无重定向链", not chains, "%d 处" % len(chains)),
        ("无自环", not self_loops, "%d 处" % len(self_loops)),
        ("hreflang 四元组完整", not quad_bad, "%d 页异常" % len(quad_bad)),
        ("hreflang 互指一致", not reciprocal_bad, "%d 处异常" % len(reciprocal_bad)),
        ("无 alternate 指向 301 URL", not hl_to_301, "%d 处" % len(hl_to_301)),
        ("canonical 无跨语言", not canon_cross, "%d 处" % len(canon_cross)),
        ("存活页 canonical 自引用", not not_self, "%d 处" % len(not_self)),
        ("canonical 不缺失", not canon_missing, "%d 处" % len(canon_missing)),
        ("sitemap 不含被 301 的 URL", not sm_has_redirected, "%d 条" % len(sm_has_redirected)),
        ("sitemap 覆盖全部存活页", not sm_missing, "缺 %d 条" % len(sm_missing)),
    ]
    ok = all(c[1] for c in checks)
    return {
        "ok": ok,
        "checks": [{"name": c[0], "pass": c[1], "detail": c[2]} for c in checks],
        "pages_scanned": len(pages),
        "missing_targets": missing_targets,
        "cross_lang": cross_lang,
        "chains": chains,
        "self_loops": self_loops,
        "quad_bad": quad_bad,
        "reciprocal_bad": reciprocal_bad,
        "hl_to_301": hl_to_301,
        "canon_cross": canon_cross,
        "not_self": not_self,
        "canon_missing": canon_missing,
        "sm_missing": sm_missing,
        "sm_has_redirected": sm_has_redirected,
    }


# ---------------------------------------------------------------- 落盘（原子）
def apply_plan(site, plan, redirects):
    """把 plan 原子地落盘。

    流程（每一步都可回滚）：
      1) 建 staging 目录，把**全部新内容**写进去（不动 site/）
      2) 建 backup 目录，把**将被覆盖的原文件**复制进去
      3) 在 staging 上做一次完整校验（内容与目标一致）
      4) 逐个 os.replace(staging 文件 → site 文件)（同分区，单文件原子）
      5) 全部成功 → 删除 staging + backup
         任一步异常 → 从 backup 还原已替换的文件 → 删除 staging + backup

    不使用 /MIR、/PURGE 等会删掉无关文件的同步方式：只碰 plan 里列出的文件。
    """
    site = os.path.abspath(site)
    parent = os.path.dirname(site)
    base = os.path.basename(site)
    staging = os.path.join(parent, base + ".__staging__")
    backup = os.path.join(parent, base + ".__backup__")

    def _clean(d, attempts=12):
        """删除目录（尽力而为，不抛异常）。

        Windows 上 `shutil.rmtree` 对几百个长路径文件很慢，单次可能就要十几秒；
        而且刚写完的文件偶尔被 AV / 索引器占住。
        所以这里**允许多次重试**（每次 rmtree(ignore_errors=True) 都会删掉一部分，
        反复执行可累积进度），并且**清理失败绝不当作写入失败** ——
        写入已经成功，清理只是 housekeeping，最多留个警告。
        返回 True = 已删干净。
        """
        for _ in range(attempts):
            if not os.path.isdir(d):
                return True
            shutil.rmtree(d, ignore_errors=True)
            if not os.path.isdir(d):
                return True
            time.sleep(0.5)
        return not os.path.isdir(d)

    def _restore(replaced):
        """从 backup 还原已替换的文件（原文件不存在则删除）。"""
        for done in replaced:
            rel = os.path.relpath(done, site).replace("\\", "/")
            bp = os.path.join(backup, rel.replace("/", os.sep))
            if not os.path.isfile(bp):
                continue
            with open(bp, encoding="utf-8", errors="ignore") as f:
                orig = f.read()
            if orig == "":
                if os.path.exists(done):
                    os.remove(done)
            else:
                atomic_write_text(done, orig)

    _clean(staging)
    _clean(backup)
    try:
        os.makedirs(staging, exist_ok=True)
        os.makedirs(backup, exist_ok=True)

        # 1) staging：全部新内容
        staged = {}
        for ap, info in plan["files"].items():
            rel = os.path.relpath(ap, site).replace("\\", "/")
            sp = os.path.join(staging, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(sp), exist_ok=True)
            atomic_write_text(sp, info["new"])
            staged[ap] = sp

        # 2) backup：将被覆盖的原文件
        for ap, info in plan["files"].items():
            rel = os.path.relpath(ap, site).replace("\\", "/")
            bp = os.path.join(backup, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(bp), exist_ok=True)
            if info["orig"] is not None:
                atomic_write_text(bp, info["orig"])
            else:
                with open(bp, "w", encoding="utf-8", newline="") as f:
                    f.write("")     # 占位：该文件原本不存在 → 回滚时删除

        # 3) staging 自检：读回内容必须与计划一致
        for ap, info in plan["files"].items():
            with open(staged[ap], encoding="utf-8", errors="ignore") as f:
                got = f.read()
            if got != info["new"]:
                raise RuntimeError("staging 内容与计划不一致：%s" % ap)

        # 4) 逐个 rename 覆盖（单文件原子）
        replaced = []
        for ap, info in plan["files"].items():
            sp = staged[ap]
            try:
                os.replace(sp, ap)
                replaced.append(ap)
            except Exception:
                # 单个失败 → 立刻回滚已替换的部分 → 抛出
                _restore(replaced)
                raise
        # 5) 成功（清理只是 housekeeping，失败只警告，不影响写入结果）
        warnings = []
        if not _clean(staging):
            warnings.append("staging 目录未能完全清理：%s" % staging)
        if not _clean(backup):
            warnings.append("backup 目录未能完全清理：%s" % backup)
        return {"ok": True, "replaced": len(replaced), "warnings": warnings}
    except Exception:
        _clean(staging)
        _clean(backup)
        raise


def _rollback(plans, written):
    """把已改文件还原：原文件存在 → 写回原文；原本不存在 → 删除。

    ⚠️ 已被 `apply_plan()` 的 staging+backup 机制取代，保留仅作兜底。
    """
    done = set(written)
    for ap, _new, orig in plans:
        if ap not in done:
            continue
        try:
            if orig is None:
                if os.path.exists(ap):
                    os.remove(ap)
            else:
                atomic_write_text(ap, orig)
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- 落盘报告
def write_applied_report(path, site, plan, verification, redirects, mode):
    """写 `ref/seo-geo/canonical-applied-report.md`（dry-run 与真写盘共用）。"""
    L = []
    L.append("# Axirack canonical 合并落盘报告")
    L.append("")
    L.append("- 生成时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    L.append("- 执行模式：**%s**" % ("DRY-RUN（预演，未写 site/ 任何文件）"
                                     if mode == "dry-run" else "WRITE-SITE（已落盘）"))
    L.append("- 站点目录：`%s`" % os.path.abspath(site))
    L.append("")
    L.append("## 一、动作统计")
    L.append("")
    L.append("| 项 | 数量 |")
    L.append("|---|---|")
    L.append("| canonical 改写页数 | %d |" % plan["canonical_hits"])
    L.append("| hreflang 修复处数 | %d |" % plan["hreflang_hits"])
    L.append("| 生成 `_redirects` 行数 | %d |" % plan["redirects_entries"])
    L.append("| sitemap 剔除 URL 数 | %d |" % plan["sitemap_removed"])
    L.append("| 待写文件总数 | %d |" % len(plan["files"]))
    L.append("")
    L.append("## 二、校验清单（全部必须通过才允许落盘）")
    L.append("")
    L.append("| 校验项 | 结果 | 明细 |")
    L.append("|---|---|---|")
    for c in verification["checks"]:
        L.append("| %s | %s | %s |" % (c["name"], "✅" if c["pass"] else "❌", c["detail"]))
    L.append("")
    L.append("**总判定：%s**" % ("✅ PASS" if verification["ok"] else "❌ FAIL"))
    L.append("")
    L.append("## 三、301 目标存在性（逐条校验，共 %d 条）" % len(redirects))
    L.append("")
    if verification["missing_targets"]:
        L.append("❌ 以下目标文件在 site/ 中**不存在**，必须中止：")
        L.append("")
        for t in verification["missing_targets"][:50]:
            L.append("- `%s`" % t)
    else:
        L.append("✅ 全部 %d 条 301 规则的目标文件都在 site/ 中真实存在（逐条校验通过）。"
                 % len(redirects))
    L.append("")
    L.append("## 四、301 规则抽样（10 条 / 共 %d 条）" % len(redirects))
    L.append("")
    L.append("```")
    L.append("# 格式：旧路径  新路径  状态码")
    for r in redirects[:10]:
        L.append("%s  %s  %d" % (r["source"], r["target"], r["code"]))
    L.append("```")
    L.append("")
    L.append("## 五、跨语言改写数（硬约束：必须为 0）")
    L.append("")
    L.append("**跨语言改写数：%d**" % len(verification["cross_lang"]))
    if verification["cross_lang"]:
        L.append("")
        for s, t in verification["cross_lang"][:50]:
            L.append("- ❌ `%s` → `%s`" % (s, t))
    else:
        L.append("")
        L.append("✅ 全部 301 规则的源与目标都在同一语言内（en↔en、ru↔ru、fa↔fa）。")
    L.append("")
    L.append("## 六、重定向链 / 自环")
    L.append("")
    L.append("- 重定向链（A→B 且 B→C）：**%d**" % len(verification["chains"]))
    L.append("- 自环（A→A）：**%d**" % len(verification["self_loops"]))
    L.append("")
    L.append("## 七、hreflang 复核")
    L.append("")
    L.append("| 项 | 数量 |")
    L.append("|---|---|")
    L.append("| 扫描页面数 | %d |" % verification["pages_scanned"])
    L.append("| 四元组不完整（缺 en/ru/fa/x-default） | %d |" % len(verification["quad_bad"]))
    L.append("| 互指不一致 | %d |" % len(verification["reciprocal_bad"]))
    L.append("| alternate 指向会被 301 的 URL | %d |" % len(verification["hl_to_301"]))
    L.append("")
    L.append("## 八、sitemap 复核")
    L.append("")
    L.append("- 被 301 的 URL 仍留在 sitemap 里的：**%d**" % len(verification["sm_has_redirected"]))
    L.append("- sitemap 缺失的存活页：**%d**" % len(verification["sm_missing"]))
    L.append("- sitemap 剔除数：**%d**" % plan["sitemap_removed"])
    L.append("")
    L.append("> sitemap 的 `lastmod` **沿用原值**（只删被 301 的 URL 块，不重写其余条目），")
    L.append("> 与 `tools/ci_sitemap_guard.py` 的保护口径一致 —— 避免 checkout 把全站时间戳刷成「今天」。")
    L.append("")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    return path


# ---------------------------------------------------------------- 报告
def write_report(path, decisions, redirects, canonical, skipped, pages,
                 check, hl_issues, siblings, thresholds, consistency=None, href_map=None):
    L = []
    L.append("# Axirack canonical 归一报告（v12 · 同语言内口径）")
    L.append("")
    L.append("- 生成时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    L.append("- 扫描产品详情页：%d 个（en/ru/fa 三语）" % len(pages))
    L.append("- 同语言内真重复簇：%d 组" % len(decisions))
    L.append("- 需 301 的 URL：%d 条" % len(redirects))
    L.append("- 需改写 canonical 的页面：%d 个" % len(canonical))
    L.append("- 跳过（目标缺失/成链/跨语言拦截）：%d 条" % len(skipped))
    L.append("- 跨语言同源产品（仅记录，不参与判定）：%d 组" % len(siblings))
    L.append("")
    L.append("## 一、判定口径（已锁定）")
    L.append("")
    L.append("> **canonical 一律自引用；跨语言关联交给 hreflang。**")
    L.append("> ru/fa 页面绝不把 canonical 指向英文页——那等于告诉搜索引擎"
             "「ru/fa 是 en 的重复副本」，会直接废掉 v11 的三语互指，"
             "让俄语区/波斯语区收录归零。")
    L.append("")
    L.append("- 分组键：**`(lang, H1)`**，en/ru/fa 各自独立成簇。")
    L.append("- 真重复 = 同语言 + H1 完全一致 + 型号 token 相同或互为子集 "
             "+ 描述相似度 ≥ %.2f + 规格表相似度 ≥ %.2f。"
             % (thresholds["prose_sim"], thresholds["table_sim"]))
    L.append("- 权威页选择顺序：营销噪音词更少 → 无 `-2` 抓取后缀 → slug 更短 → "
             "分类语义更贴切 → slug 字典序。")
    L.append("- 宁可漏判也不误 301：误 301 的代价是丢掉一个能带来询盘的商品页。")
    L.append("")
    L.append("## 二、自检结论（机器复核）")
    L.append("")
    L.append("| 自检项 | 实测 | 判定 |")
    L.append("|---|---|---|")
    L.append("| 全站改写总数（301 条目） | %d | — |" % check["total_rewrites"])
    L.append("| 其中源为 `/ru/` 或 `/fa/` 且目标为英文 URL 的条数 | **%d** | %s |"
             % (check["cross_lang_to_english"], "✅ 必须为 0，已满足" if check["cross_lang_to_english"] == 0 else "❌ 违反口径"))
    L.append("| canonical 改写中跨语言指向英文的条数 | **%d** | %s |"
             % (check["canonical_cross_lang_to_english"],
                "✅ 必须为 0，已满足" if check["canonical_cross_lang_to_english"] == 0 else "❌ 违反口径"))
    L.append("| 每个改写是否都落在同一语言内 | %s | %s |"
             % ("是" if check["all_same_language"] else "否",
                "✅" if check["all_same_language"] else "❌"))
    L.append("| **总判定** | `%s` | %s |"
             % (check["verdict"], "✅ 通过" if check["verdict"] == "PASS" else "❌ 未通过"))
    L.append("")
    L.append("## 三、同语言内重复簇明细")
    L.append("")
    L.append("| # | 语言 | 权威页 | 重复页（→ 目标） | H1 |")
    L.append("|---|---|---|---|---|")
    for i, d in enumerate(decisions, 1):
        w = d["winner"]
        losers = "<br>".join(
            "`%s` → `%s`" % (l["path"],
                             ("/%sproducts/%s/" % (LANG_PREFIX[l["lang"]], l["cat"]))
                             if l["action"] == "category" else w["path"])
            for l in d["losers"])
        L.append("| %d | %s | `%s` | %s | %s |" % (i, d["lang"], w["path"], losers, d["h1"][:48]))
    L.append("")
    L.append("## 四、跳过项")
    L.append("")
    if skipped:
        for u, why in skipped:
            L.append("- `%s` —— %s" % (u, why))
    else:
        L.append("无。全部候选都通过了「目标文件存在 / 同语言 / 不成链」三项硬约束。")
    L.append("")
    L.append("## 五、hreflang 自检")
    L.append("")
    if hl_issues:
        L.append("发现 %d 处 hreflang 异常（**这是要修 hreflang，不是改 canonical**）：" % len(hl_issues))
        L.append("")
        for it in hl_issues[:50]:
            L.append("- `%s` —— %s %s" % (it["page"], it["issue"],
                                          it.get("href", "") if it.get("href") else ""))
    else:
        L.append("全部 %d 个产品详情页的 hreflang 四元组（en/ru/fa/x-default）齐全且指向正确语言，"
                 "**无需修复**。" % len(pages))
    L.append("")
    if consistency:
        L.append("## 六、启用前一致性检查（四道闸门）")
        L.append("")
        L.append("> 这是**放行闸门**：任何一项不过，都不允许启用本轮的 301 / canonical 改写。")
        L.append("")
        iso = consistency["cluster_isomorphism"]
        L.append("### 闸门 1：簇同构性")
        L.append("")
        L.append("| 项 | 值 |")
        L.append("|---|---|")
        L.append("| en 簇数 | %d |" % iso["en_clusters"])
        L.append("| ru 簇数 | %d |" % iso["ru_clusters"])
        L.append("| fa 簇数 | %d |" % iso["fa_clusters"])
        L.append("| 三语判定同构 | %s |" % ("✅ 是" if iso["isomorphic"] else "❌ 否"))
        if iso["issues"]:
            for it in iso["issues"]:
                L.append("- `%s`：仅 en 有 %d 组、仅 %s 有 %d 组 → 三语内容存在差异，需单独复核"
                         % (it["lang"], it["only_en_count"], it["lang"], it["only_other_count"]))
        L.append("")
        L.append("> 为什么要同构：三语的详情页 H1 与描述是**同一份英文原文**（只有 `<title>` 本地化），"
                 "所以三语应当判定出**同一批**重复。若某个型号在 en 判重复、在 ru 不判，"
                 "说明三语内容不一致，收敛决策必须单独复核。")
        L.append("")
        h = consistency["hreflang_completeness"]
        L.append("### 闸门 2：hreflang 完整性")
        L.append("")
        L.append("- 要 301 的页面数：%d" % h["losers"])
        L.append("- hreflang 兄弟页未同进同退的条数：**%d**" % len(h["issues"]))
        L.append("- 收敛后需改写 hreflang 的页面数：%d" % h["hreflang_rewrites"])
        L.append("- 判定：%s" % ("✅ 通过" if h["ok"] else "❌ 不通过"))
        if h["issues"]:
            for it in h["issues"][:30]:
                L.append("  - `%s` —— %s %s" % (it["page"], it["issue"], it.get("href", "")))
        L.append("")
        pc = consistency["post_convergence"]
        L.append("### 闸门 3：收敛后自引用校验")
        L.append("")
        L.append("- 收敛后保留页面数：%d" % pc["kept_pages"])
        L.append("- canonical 不再自引用：%d" % pc["canonical_not_self_referencing"])
        L.append("- canonical 跨语言：%d" % pc["cross_language_canonical"])
        L.append("- hreflang 仍指向会 301 的 URL：%d" % pc["hreflang_pointing_to_redirect"])
        L.append("- 判定：%s" % ("✅ 通过" if pc["ok"] else "❌ 不通过"))
        L.append("")
        sm = consistency["sitemap"]
        L.append("### 闸门 4：sitemap 一致性")
        L.append("")
        L.append("- 当前 sitemap URL 数：%d" % sm["current_urls"])
        L.append("- 收敛后减少：%d" % sm["will_remove"])
        L.append("- 收敛后 URL 数：%d" % sm["after_urls"])
        L.append("- 部署阶段动作：%s" % sm["note"])
        L.append("")
        L.append("**总判定：`%s`**" % consistency["verdict"])
        L.append("")
        L.append("### 启用条件（v13 放行清单）")
        L.append("")
        L.append("1. v12 上线并稳定运行 **7 天**；")
        L.append("2. 分页方案定型、URL 集合不再变动（判定输入已更新，需**复跑** `fix_canonical.py`）；")
        L.append("3. 四道闸门全部 ✅；")
        L.append("4. **三语同批次一起启用**——en/ru/fa 是同一批产品的镜像，"
                 "只放行一种语言会让 hreflang 指向已被 301 的 URL；")
        L.append("5. 启用后重跑 `python tools/seo_geo_automation.py sitemap` 同步 URL 集合。")
        L.append("")
    L.append("## 七、跨语言同源产品（仅记录）")
    L.append("")
    L.append("这些是同一型号在 en/ru/fa 下的对应页，**不是重复**，"
             "各自保持自引用 canonical，靠 hreflang 四元组互指。本次不产生任何改写。")
    L.append("")
    L.append("| 型号 | en | ru | fa |")
    L.append("|---|---|---|---|")
    for s in siblings[:40]:
        by = {p["lang"]: p["path"] for p in s["pages"]}
        L.append("| %s | %s | %s | %s |"
                 % (s["h1"][:40],
                    ("`%s`" % by["en"]) if "en" in by else "—",
                    ("`%s`" % by["ru"]) if "ru" in by else "—",
                    ("`%s`" % by["fa"]) if "fa" in by else "—"))
    L.append("")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L) + "\n")
    return path


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="canonical 归一 + 301 映射生成（默认零写盘）")
    ap.add_argument("--site", default=DEFAULT_SITE)
    ap.add_argument("--map", dest="mapfile", default=DEFAULT_MAP)
    ap.add_argument("--report", default=DEFAULT_REPORT)
    ap.add_argument("--candidates", default=DEFAULT_CAND)
    ap.add_argument("--prose-sim", type=float, default=0.95)
    ap.add_argument("--table-sim", type=float, default=0.90)
    ap.add_argument("--thin-img", type=int, default=1)
    ap.add_argument("--langs", default="en,ru,fa")
    ap.add_argument("--write-site", action="store_true",
                    help="原子收敛 site/：canonical + hreflang + _redirects + sitemap（默认只出报告，不碰 site/）")
    ap.add_argument("--dry-run", action="store_true",
                    help="预演：算出收敛方案 + 跑全部校验 + 出落盘报告，但**不写 site/ 任何文件**")
    ap.add_argument("--applied-report", default=DEFAULT_APPLIED,
                    help="落盘报告输出路径（默认 ../ref/seo-geo/canonical-applied-report.md）")
    ap.add_argument("--redirect-map", default=DEFAULT_REDMAP,
                    help="L3 机器可读映射输出路径（默认 ../ref/seo-geo/redirect-map.json）")
    ap.add_argument("--worker", default=DEFAULT_WORKER,
                    help="L2 Cloudflare Worker 输出路径（默认 ../ref/seo-geo/cloudflare-worker-redirect.js）")
    ap.add_argument("--canonical-only", action="store_true",
                    help="[已废弃] --write-site 现在是原子操作，不再支持只写其中一项")
    ap.add_argument("--redirects-only", action="store_true",
                    help="[已废弃] --write-site 现在是原子操作，不再支持只写其中一项")
    ap.add_argument("--no-report", action="store_true")
    ap.add_argument("--verify-consistency", action="store_true",
                    help="只跑启用前一致性检查（四道闸门），不写盘")
    args = ap.parse_args()

    langs = tuple(x.strip() for x in args.langs.split(",") if x.strip())
    site = args.site
    if not os.path.isdir(site):
        print("[ERROR] site dir not found: %s" % site)
        return 2

    print("[1/6] 扫描 %s ..." % site)
    pages = scan_site(site, langs)
    per_lang = collections.Counter(p.lang for p in pages)
    print("      产品详情页：%d（%s）" % (len(pages), dict(per_lang)))

    print("[2/6] 判重（语言锁定，prose_sim=%.2f, table_sim=%.2f）..." % (args.prose_sim, args.table_sim))
    clusters = find_clusters(pages, args.prose_sim, args.table_sim)
    print("      同语言内真重复簇：%d 组" % len(clusters))

    print("[3/6] 决策权威页 ...")
    decisions = decide(clusters, args.thin_img)
    print("      权威页：%d / 输家：%d"
          % (len(decisions), sum(len(d["losers"]) for d in decisions)))

    print("[4/6] 生成映射 + 硬约束校验（目标存在 / 同语言 / 不成链）...")
    redirects, canonical, skipped = build_redirect_map(decisions, site)
    check = self_check(redirects, canonical)
    print("      301 条目：%d   canonical 改写：%d   跳过：%d   自检：%s"
          % (len(redirects), len(canonical), len(skipped), check["verdict"]))
    if check["verdict"] != "PASS":
        print("[ABORT] 自检未通过，拒绝输出任何改写结果。")
        return 1

    consistency = None
    href_map = {}
    if args.verify_consistency or args.write_site or args.dry_run:
        print("[5/7] 启用前一致性检查（四道闸门）...")
        consistency, href_map = check_consistency(pages, decisions, redirects, canonical, site)
        print("      簇同构性：%s" % ("✅ 一致" if consistency["cluster_isomorphism"]["isomorphic"]
                                    else "❌ 不一致"))
        print("      hreflang 完整性：%s（需改写 %d 个页面的 hreflang）"
              % ("✅" if consistency["hreflang_completeness"]["ok"] else "❌",
                 consistency["hreflang_completeness"]["hreflang_rewrites"]))
        print("      收敛后自引用：%s" % ("✅" if consistency["post_convergence"]["ok"] else "❌"))
        print("      sitemap 一致性：%d → %d（部署阶段重跑 sitemap）"
              % (consistency["sitemap"]["current_urls"],
                 consistency["sitemap"]["after_urls"]))
        print("      总判定：%s" % consistency["verdict"])
        if args.write_site and consistency["verdict"] != "PASS":
            print("\n[ABORT] 四道闸门未通过，拒绝写盘。site/ 未被修改。")
            return 1
    else:
        print("[5/7] 跨语言同源 + hreflang 自检 ...")
    siblings = find_cross_lang_siblings(pages)
    hl_issues = check_hreflang(pages)
    print("      跨语言同源组：%d   hreflang 异常：%d" % (len(siblings), len(hl_issues)))

    print("[6/7] 输出 ...")
    os.makedirs(os.path.dirname(args.mapfile), exist_ok=True)
    payload = dict(
        generated_at=datetime.now().isoformat(timespec="seconds"),
        policy="same-language-only; canonical self-referencing; cross-language via hreflang",
        thresholds=dict(prose_sim=args.prose_sim, table_sim=args.table_sim,
                        thin_img=args.thin_img),
        stats=dict(pages_scanned=len(pages), pages_per_lang=dict(per_lang),
                   clusters=len(decisions),
                   redirects=len(redirects), canonical_rewrites=len(canonical),
                   skipped=len(skipped), cross_lang_sibling_groups=len(siblings),
                   hreflang_issues=len(hl_issues)),
        self_check=check,
        decisions=decisions,
        redirects=redirects,
        canonical=canonical,
        cross_lang_siblings=siblings,
        consistency=consistency,
        hreflang_rewrites=href_map,
        hreflang_issues=hl_issues,
        skipped=[dict(source=u, reason=why) for u, why in skipped],
    )
    with open(args.mapfile, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print("      映射表：%s" % args.mapfile)

    cand = os.path.join(args.candidates, "_redirects.candidate")
    out, n = write_redirects_to(cand, redirects)
    print("      候选 _redirects：%s（%d 条，未拷贝进 site/）" % (out, n))

    # L3：机器可读映射 —— sitemap 排除逻辑与所有校验的**唯一权威来源**
    out, n = write_redirect_map_json(args.redirect_map, redirects)
    print("      301 映射（机器可读）：%s（%d 条）" % (out, n))

    # L2：Cloudflare Worker —— axirack.com 上真 301 的唯一途径
    out, n = write_cloudflare_worker(args.worker, redirects)
    print("      Cloudflare Worker：%s（%d 条映射）" % (out, n))

    if not args.no_report:
        thresholds = dict(prose_sim=args.prose_sim, table_sim=args.table_sim)
        write_report(args.report, decisions, redirects, canonical, skipped, pages,
                     check, hl_issues, siblings, thresholds, consistency, href_map)
        print("      报告：%s" % args.report)

    if args.write_site or args.dry_run:
        mode = "write-site" if args.write_site else "dry-run"
        print("[7/7] %s ..."
              % ("原子收敛（canonical + hreflang + _redirects + sitemap）" if args.write_site
                 else "DRY-RUN 预演（算方案 + 全量校验 + 出报告，不写 site/）"))
        plan = build_convergence_plan(site, canonical, href_map, redirects)
        print("      计划改写文件：%d   canonical：%d   hreflang：%d"
              % (len(plan["files"]), plan["canonical_hits"], plan["hreflang_hits"]))
        print("      _redirects：%d 条   sitemap 剔除 URL：%d 条"
              % (plan["redirects_entries"], plan["sitemap_removed"]))
        ver = verify_plan(site, plan, redirects, langs)
        for c in ver["checks"]:
            print("      %s %-26s %s" % ("✅" if c["pass"] else "❌", c["name"], c["detail"]))
        if not ver["ok"]:
            print("\n[ABORT] 校验未通过，拒绝落盘。site/ 未被修改。")
            write_applied_report(args.applied_report, site, plan, ver, redirects, mode)
            print("      报告：%s" % args.applied_report)
            return 1
        if args.write_site:
            try:
                res = apply_plan(site, plan, redirects)
                print("      ✅ 已落盘（原子替换 %d 个文件）" % res["replaced"])
            except Exception as exc:  # noqa: BLE001
                print("      ❌ 落盘失败：%s: %s（已回滚，site/ 保持执行前状态）"
                      % (type(exc).__name__, exc))
                write_applied_report(args.applied_report, site, plan, ver, redirects, "failed")
                return 1
        else:
            print("      ✅ 校验全部通过（DRY-RUN：site/ 未被修改）")
        write_applied_report(args.applied_report, site, plan, ver, redirects, mode)
        print("      落盘报告：%s" % args.applied_report)
    else:
        print("\n  [READ-ONLY] 未修改 site/ 任何文件；_redirects 候选在 %s" % cand)
        print("             预演：python tools/fix_canonical.py --dry-run")
        print("             落盘：python tools/fix_canonical.py --write-site")
    return 0


if __name__ == "__main__":
    sys.exit(main())
