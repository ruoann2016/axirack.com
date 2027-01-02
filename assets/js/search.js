/* Axirack site search (v16, build_search_index.py) — vanilla JS, no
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
