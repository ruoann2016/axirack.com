/* Axirack site search (v15, build_search_index.py) — vanilla JS, no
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
