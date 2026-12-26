// The chapter reader: the Bible text on the left and, beside it, the panel
// of what the church has said about the chosen verse (see chapter_page in
// scripts/build_site.py). The page carries its chapter as JSON in
// #chapter-data: the Open Word Bible text, its Greek or Hebrew words,
// translation notes, cross-references, the commentaries on this chapter and
// the interface text in the page's language (ui). Settings come from the gear
// menu through window.LogiaPrefs (web/site.js): the translation level, the
// Open Word Bible's wording settings and how much of each excerpt to show;
// the eras and traditions shown are kept here, as logia-eras and logia-kinds.
(function () {
  "use strict";
  var holder = document.getElementById("chapter-data");
  if (!holder) return;
  var DATA = JSON.parse(holder.textContent);
  var U = DATA.ui;
  // A heading that names its place in the work is a running head, set in
  // small capitals; keep in step with RUNHEAD in scripts/build_site.py.
  var RUNHEAD = /^(Homily|Tractate|Sermon|Lecture|Discourse|Exposition|Book|Chapter|Section|Part|Psalm|Hom\.|Serm\.)\b.{0,80}$/;
  var ERAS = DATA.eras;
  var Prefs = window.LogiaPrefs;
  var $ = function (s) { return document.querySelector(s); };
  var esc = function (s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  };
  var fmt = function (s, vals) { return s.replace(/\{(\w+)\}/g, function (_, k) { return vals[k] !== undefined ? vals[k] : ""; }); };

  // The traditions a voice can be filtered by (the kinds in library/families.json).
  var KINDS = DATA.kinds;
  // Commentators the reader has pinned to the top of the panel, by name.
  var pinned = (function () { try { return JSON.parse(localStorage.getItem("logia-pinned") || "[]"); } catch (e) { return []; } })();
  function isPinned(w) { return pinned.indexOf(w.author) >= 0; }
  function hidden(key) {
    try { return JSON.parse(localStorage.getItem(key) || "[]"); } catch (e) { return []; }
  }
  var state = { verse: DATA.verses[0], tab: "comm", token: null, eras: new Set(ERAS), kinds: new Set(KINDS), marks: null, counts: {}, note: null, open: {} };
  // Whether a voice is shown under the era and tradition filters.
  // Voices the reader has opened on a verse are marked read (logia-heard,
  // by comment key, kept on the device); "Only unread" hides them.
  var heard = (function () { try { return JSON.parse(localStorage.getItem("logia-heard") || "{}"); } catch (e) { return {}; } })();
  var isHeard = function (w, v) { return !!heard[keyOf(w, v)]; };
  function markHeard(w, v) {
    heard[keyOf(w, v)] = 1;
    try { localStorage.setItem("logia-heard", JSON.stringify(heard)); } catch (e) { /* storage blocked: for this page */ }
  }
  var shownBy = function (w) {
    // A voice opened since "Only unread" was chosen stays, so it doesn't vanish as it is read.
    return state.eras.has(w.era) && state.kinds.has(w.kind) && !(state.unread && isHeard(w, state.verse) && !(state.kept || {})[w.work_id]) &&
      inPreset(w);
  };
  // A fair spread in one tap (the presets over the filter, logia-preset):
  // one voice from each era, or one from each family of churches (early,
  // Catholic, Orthodox, Protestant), the one who wrote most on the verse;
  // or only the voices the reader has pinned.
  try { state.preset = localStorage.getItem("logia-preset") || ""; } catch (e) { state.preset = ""; }
  function presetPicks(v, field) {
    var best = {};
    works.forEach(function (w) {
      var es = entriesFor(w, v);
      if (!es.length) return;
      var n = es.reduce(function (k, e) { return k + (e.excerpt || "").length; }, 0), g = w[field];
      if (!best[g] || n > best[g].n) best[g] = { n: n, id: w.work_id };
    });
    var ids = {};
    Object.keys(best).forEach(function (g) { ids[best[g].id] = true; });
    return ids;
  }
  function inPreset(w) {
    if (state.preset === "pinned") return isPinned(w) || !pinned.length;
    if (state.preset === "era" || state.preset === "kind") return !!presetPicks(state.verse, state.preset)[w.work_id];
    return true;
  }
  var Account = window.LogiaAccount;
  var CHAPTER = DATA.book + "." + DATA.chapter;
  // A comment's key: <work>.<BOOK>.<chapter>.<verse> (backend/logia/ in open-word-bible).
  var keyOf = function (w, v) { return w.work_id + "." + CHAPTER + "." + v; };
  var ICON = {
    like: '<svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.3C.9 8.2 3 4.5 6.6 4.5c2 0 3.6 1.1 4.4 2.6.8-1.5 2.4-2.6 4.4-2.6 3.6 0 5.7 3.7 4.2 7.2C19.5 16.4 12 21 12 21z"/></svg>',
    save: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M6 3.5h12v17l-6-4.2-6 4.2z"/></svg>',
    share: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 15V3.5M7.5 8 12 3.5 16.5 8M5 12.5v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg>'
  };
  ICON.chevron = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
  ICON.sheet = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M12 12v6M9 15h6"/></svg>';
  ICON.flag = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 21V4m0 0h11l-2 4 2 4H5"/></svg>';
  ICON.copy = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></svg>';
  ICON.pin = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 4h6l-1 5 3 3v2H7v-2l3-3zM12 14v6"/></svg>';
  ICON.filter = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16l-6 7.5V19l-4 2v-8.5z"/></svg>';
  ICON.columns = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/></svg>';
  hidden("logia-eras").forEach(function (e) { state.eras.delete(e); });
  hidden("logia-kinds").forEach(function (k) { state.kinds.delete(k); });
  // "Only unread", kept from chapter to chapter like the filters.
  try { state.unread = localStorage.getItem("logia-unread") === "1"; } catch (e) { /* storage blocked */ }
  // Whether a voice's card is open on the chosen verse (see commTab).
  // A voice with nothing new since the verse before starts closed, while
  // another voice has something new.
  function isOpen(work) {
    if (work in state.open) return state.open[work];
    if (fullExcerpts()) return true;
    var shown = works.filter(function (w) { return shownBy(w) && entriesFor(w, state.verse).length; });
    var fresh = shown.filter(function (w) { return !alsoBefore(w, state.verse); });
    if (fresh.length && fresh.length < shown.length && alsoBefore(byId(work), state.verse)) return false;
    return (fresh.length || shown.length) <= 2;
  }
  var byId = function (id) { return works.filter(function (w) { return w.work_id === id; })[0]; };
  // The verse before this one in the text (past any the Bible leaves out).
  function before(v) { var i = DATA.verses.indexOf(v); return i > 0 ? DATA.verses[i - 1] : null; }
  // Whether everything a voice says on this verse was on the verse before:
  // it comments on a passage the reader is stepping through (Calvin on 1:1-17).
  function alsoBefore(w, v) {
    var p = before(v), es = w ? entriesFor(w, v) : [];
    return p !== null && es.length > 0 && es.every(function (e) { return e.start <= p; });
  }
  function level() { return Prefs ? Prefs.get("level") : "B"; }

  // The Open Word Bible writes its reader settings into the text as spans,
  // {{gender:all people|men}}, and its poetry lines as "\q" (owb/markup.py).
  // DATA.wording lists each setting's values in the order of its options;
  // the menu's choice picks the option, and a missing one keeps the default
  // (the first, or "He" for pronouns for God).
  var SPAN = /\{\{([a-z_]+):([^{}]*)\}\}/g;
  var LINES = / ?\\q ?/g, LINE = / ?\\q ?/;
  var DEFAULT_OPTION = { deity_pronoun: 1 };
  function wording(text, next) {
    return typeset(String(text || "").replace(SPAN, function (_, name, opts) {
      var options = opts.split("|"), values = DATA.wording[name];
      var i = values && Prefs ? values.indexOf(Prefs.get(name)) : -1;
      if (i < 0) i = DEFAULT_OPTION[name] || 0;
      return i < options.length ? options[i] : options[0];
    }), next);
  }
  // Typewriter marks set as a printer would: curly quotes and apostrophes,
  // one ellipsis. Keep in step with TYPESET in scripts/build_site.py.
  // next is what follows text, where text is one piece of a verse: a mark that
  // ends the piece opens a quotation when it stands before a word.
  function typeset(text, next) {
    if (next && /^[\w"'([{\u2014\u2013]/.test(next)) {
      text = text.replace(/(^|[\s(\u2014]|\\q)(["']+)$/, function (_, before, marks) {
        return before + marks.replace(/"/g, "\u201C").replace(/'/g, "\u2018");
      });
    }
    return text.replace(/\.(?: ?\.){2}/g, "\u2026")
      .replace(/"(?=[\w\u2018'(\[\u2014\u2013{])/g, "\u201C").replace(/"/g, "\u201D")
      .replace(/(\w)'/g, "$1\u2019").replace(/'(?=\w)/g, "\u2018").replace(/'/g, "\u2019");
  }
  // The divine name in capitals and small capitals ("The LORD", "Lord GOD"),
  // on text already escaped for HTML.
  function divineCaps(html) {
    return html.replace(/\b(L)(ORD)\b|\b(G)(OD)\b/g, function (_, a, b, c, d) { return (a || c) + '<span class="lg-sc">' + (b || d) + "</span>"; });
  }
  // On one line (the panel, notes): a poetic line break reads as a space.
  function flat(text) { return wording(text).replace(LINES, " "); }
  // In the passage: each poetic line on its own line.
  function lined(text, next) { return divineCaps(esc(wording(text, next))).replace(LINES, '<br class="cx-q">'); }
  var HEBREW = DATA.source === "hbo";
  var SOURCE_LANG = HEBREW ? "hbo" : "grc";
  var DIR = HEBREW ? ' dir="rtl"' : "";
  function fullExcerpts() { return Prefs && Prefs.get("excerpt") === "full"; }

  var works = DATA.commentaries;
  // A chapter with no commentary yet opens on its translation notes, with
  // the commentary tab last; the timeline and the era filter stay hidden.
  var EMPTY = !works.length;
  var FIRST = DATA.verses[0], LAST = DATA.verses[DATA.verses.length - 1];
  var REF = function (v) { return (DATA.refName || DATA.bookName) + " " + DATA.chapter + ":" + v; };
  // A verse of two sentences is in two records (one per sentence).
  var recsFor = function (v) { return DATA.records.filter(function (r) { return r.verses.indexOf(v) >= 0; }); };
  var entriesFor = function (w, v) { return w.entries.filter(function (e) { return e.start <= v && v <= e.end; }); };

  // A verse of two sentences is in two records: its text is all of them.
  function verseText(v) {
    var lv = level();
    return recsFor(v).map(function (r) {
      if (lv === "B") return flat(r.pieces.filter(function (p) { return p[0] === v; }).map(function (p) { return p[1]; }).join("")).trim();
      return flat(r[lv][v] || "").trim();
    }).join(" ");
  }

  function renderText() {
    var out = [], lv = level(), seen = {};
    DATA.records.forEach(function (r) {
      if (r.heading && r.verses[0] !== FIRST) out.push('<h2 class="cx-head" id="s' + r.verses[0] + '">' + esc(flat(r.heading)) + "</h2>");
      // A sentence set as poetry at any level starts each verse on its own line.
      var poem = ["L", "R"].some(function (l) { return Object.keys(r[l]).some(function (k) { return LINE.test(r[l][k]); }); }) ||
        r.pieces.some(function (p) { return LINE.test(p[1]); });
      r.verses.forEach(function (v) {
        var inner;
        if (lv === "B") {
          inner = r.pieces.filter(function (p) { return p[0] === v; }).map(function (p, i, all) {
            var next = all[i + 1] && all[i + 1][1];
            return p[2] ? '<span class="cx-w" data-tok="' + p[2].join(" ") + '">' + lined(p[1], next) + "</span>" : lined(p[1], next);
          }).join("");
        } else inner = lined(r[lv][v] || "");
        // The verse's next sentence, in a later record: it carries on the
        // verse already begun, without its number again.
        if (seen[v]) {
          out.push('<span class="cx-verse cx-cont' + (v === state.verse ? " cx-on" : "") + (poem ? " cx-poem" : "") + '" data-v="' + v + '">' + inner + "</span> ");
          return;
        }
        seen[v] = true;
        // Verses the Open Word Bible leaves out, just before the verse after them.
        if ((DATA.gaps || {})[v]) out.push(DATA.gaps[v]);
        // The gold count beside a verse number: how many voices comment on it.
        var n = works.filter(function (w) { return entriesFor(w, v).length; }).length;
        var label = n ? fmt(n === 1 ? U.verse_voices_one : U.verse_voices, { ref: REF(v), n: n }) : REF(v);
        // A chapter opens as printed Bibles open one: its number large, in
        // gold, set into the first lines in place of the verse number 1.
        var opens = v === 1 && FIRST === 1;
        if (opens) out.push('<span class="cx-bignum" aria-hidden="true">' + DATA.chapter + "</span>");
        out.push('<span class="cx-verse' + (opens ? " cx-opens" : "") + (v === state.verse ? " cx-on" : "") + (n ? " cx-has" : "") + (poem ? " cx-poem" : "") + '" data-v="' + v +
          '" tabindex="0" role="button" aria-label="' + esc(label) + '" title="' + esc(heatTitle(v)) + '"><span class="cx-vn">' + v + "</span>" +
          inner + "</span> ");
      });
    });
    $("#text").innerHTML = out.join("") + '<div class="cx-gutter" id="gutter"></div>';
    $("#text").classList.add("cx-ready");
    drawGutter();
    sectionJumps();
    document.querySelectorAll(".cx-levels button").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.level === lv); });
    markTokens();
  }
  // How much is written on a verse: every voice's excerpts that cover it.
  function wordsOn(v) {
    return works.reduce(function (n, w) {
      return n + entriesFor(w, v).reduce(function (m, e) { return m + (e.words || 0); }, 0);
    }, 0);
  }
  function heatTitle(v) {
    var n = works.filter(function (w) { return entriesFor(w, v).length; }).length;
    return n ? fmt(n === 1 ? U.heat_title_one : U.heat_title, { ref: REF(v), n: n, words: wordsOn(v).toLocaleString() }) : REF(v);
  }
  // Beside the text, a gold line darker where more is written on a verse
  // and, further out, a bracket for each comment on a passage of three
  // verses or more (Calvin, Henry and Ryle on Matthew 1:1-17); a bracket
  // goes to its first verse. Drawn from where the verses fall on the page,
  // so again when the text reflows.
  function drawGutter() {
    var g = $("#gutter"), box = $("#text");
    if (!g || EMPTY) return;
    var top0 = box.getBoundingClientRect().top;
    var span = function (a, b) {
      var first = box.querySelector('.cx-verse[data-v="' + a + '"]');
      var lasts = box.querySelectorAll('.cx-verse[data-v="' + b + '"]');
      if (!first || !lasts.length) return null;
      var r1 = first.getClientRects(), r2 = lasts[lasts.length - 1].getClientRects();
      if (!r1.length || !r2.length) return null;
      return { top: r1[0].top - top0 + 3, bottom: r2[r2.length - 1].bottom - top0 - 3 };
    };
    var max = Math.max.apply(null, DATA.verses.map(wordsOn).concat([1]));
    var h = "";
    DATA.verses.forEach(function (v) {
      var words = wordsOn(v), s = span(v, v);
      if (!words || !s) return;
      var r = words / max, lvl = r > 0.66 ? 3 : r > 0.33 ? 2 : 1;
      h += '<i class="cx-heat cx-heat' + lvl + '" style="top:' + s.top + "px;height:" + Math.max(6, s.bottom - s.top) + 'px"></i>';
      // The same shade on the verse's number, which phones show instead of the line.
      var vn = box.querySelector('.cx-verse[data-v="' + v + '"] .cx-vn');
      if (vn) vn.setAttribute("data-heat", lvl);
    });
    // One bracket for each passage, naming every voice that comments on it.
    var spans = {};
    works.forEach(function (w) {
      w.entries.forEach(function (e) {
        if (e.end - e.start < 2) return;
        var k = e.start + "-" + e.end;
        spans[k] = spans[k] || { a: e.start, b: e.end, names: [] };
        var nm = w.short_name || w.author;
        if (spans[k].names.indexOf(nm) < 0) spans[k].names.push(nm);
      });
    });
    var lanes = [];
    Object.keys(spans).map(function (k) { return spans[k]; })
      .sort(function (x, y) { return x.a - y.a || (y.b - y.a) - (x.b - x.a); })
      .forEach(function (p) {
        var lane = 0;
        while (lane < lanes.length && lanes[lane] >= p.a) lane++;
        if (lane > 2) return;
        lanes[lane] = p.b;
        var s = span(p.a, p.b);
        if (!s) return;
        var label = fmt(U.passage, { names: p.names.join(", "), a: DATA.chapter + ":" + p.a, b: p.b });
        h += '<button type="button" class="cx-brk cx-brk' + lane + '" data-v="' + p.a + '" data-b="' + p.b + '" style="top:' + s.top + "px;height:" +
          (s.bottom - s.top) + 'px" title="' + esc(label) + '" aria-label="' + esc(label) + '"></button>';
      });
    g.innerHTML = h;
    markBrackets();
  }
  // Only the brackets around the chosen verse show at rest: the gutter is one
  // gold line, and a passage comment appears where it applies.
  function markBrackets() {
    document.querySelectorAll(".cx-brk").forEach(function (x) {
      x.classList.toggle("cx-brk-on", state.verse >= +x.dataset.v && state.verse <= +x.dataset.b);
    });
  }
  if (window.ResizeObserver) {
    var lastW = 0;
    new ResizeObserver(function (rs) {
      var w = Math.round(rs[0].contentRect.width);
      if (w !== lastW) { lastW = w; drawGutter(); }
    }).observe($("#text"));
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { drawGutter(); });
  function markTokens() {
    document.querySelectorAll(".cx-w").forEach(function (el) {
      el.classList.toggle("cx-on", !!state.token && el.dataset.tok.split(" ").indexOf(state.token) >= 0);
    });
  }

  // The commentators on a line of centuries, each a labelled pill at the year
  // they died: tap one to open what they say. Pills that would overlap stack
  // in up to three lanes; any that still don't fit fold into one "+N" pill at
  // the top right, which opens them all. A voice with nothing on this verse
  // is faded.
  // The timeline over the panel: a dot for each voice in the chapter, at the
  // year they died, in their era's colour, stacked in rows where dots would
  // touch. A voice's name shows on hover or focus; voices not on this verse
  // (or filtered out) are faded.
  function renderRail() {
    var lo = 200, hi = 1950, pos = function (y) { return ((y - lo) / (hi - lo)) * 100; };
    // At most three rows, dots a hair apart: a flat strip, so the first
    // voices fit above the fold, and voices who died within a few years of
    // each other (Delitzsch, Spurgeon, Fausset) still each show whole.
    var width = $("#rail").offsetWidth || 480, DOT = 14, ROWS = 3;
    var h = "", rows = [];
    [300, 600, 900, 1200, 1500, 1800].forEach(function (t) { h += '<span class="cx-tick" style="left:' + pos(t) + '%">' + t + "</span>"; });
    works.slice().sort(function (a, b) { return a.died - b.died; }).forEach(function (w) {
      var on = entriesFor(w, state.verse).length > 0 && shownBy(w);
      var x = pos(w.died), px = x / 100 * width;
      var row = 0;
      while (row < ROWS - 1 && rows[row] !== undefined && px - rows[row] < DOT) row++;
      // Still touching on the last row: step aside, with a hairline back to the year.
      var dx = rows[row] !== undefined && px - rows[row] < DOT ? rows[row] + DOT - px : 0;
      // Never past the strip's right end, where the panel would cut it off.
      if (px + dx > width - DOT / 2) dx = Math.max(0, width - DOT / 2 - px);
      if (dx) { px += dx; x = px / width * 100; }
      rows[row] = px;
      h += '<button type="button" class="cx-dot lg-era-' + ERAS.indexOf(w.era) + (on ? "" : " cx-off") + (dx ? " cx-nudged" : "") +
        (on && state.open[w.work_id] ? " cx-cur" : "") + (isPinned(w) ? " cx-pinned" : "") + '" style="left:' + x + "%;--row:" + row + (dx ? ";--dx:" + Math.round(dx) + "px" : "") + '" data-work="' + w.work_id +
        '" data-name="' + esc(w.short_name || w.author) + '" title="' + esc(w.author + ", " + w.author_dates) +
        '" aria-label="' + esc(w.author + ", " + w.author_dates) + '" tabindex="-1"' + (on ? "" : " disabled") + "></button>";
    });
    $("#rail").style.setProperty("--lanes", rows.length);
    $("#rail").innerHTML = '<div class="cx-rail-line"></div>' + h;
    // One stop in the tab order: the open voice's dot, else the first.
    var dots = railDots();
    var first = dots.filter(function (d) { return d.classList.contains("cx-cur"); })[0] || dots[0];
    if (first) first.tabIndex = 0;
  }
  // The voices' dots in time order, those on this verse only.
  function railDots() {
    return [].slice.call($("#rail").querySelectorAll(".cx-dot:not([disabled])")).sort(function (a, b) {
      return parseFloat(a.style.left) - parseFloat(b.style.left);
    });
  }
  // Arrow keys move along the timeline (Home and End to its ends); Enter or
  // Space opens the voice, as a click does.
  $("#rail").addEventListener("keydown", function (e) {
    var dots = railDots(), at = dots.indexOf(document.activeElement);
    if (at < 0) return;
    var to = e.key === "ArrowRight" || e.key === "ArrowDown" ? at + 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? at - 1
      : e.key === "Home" ? 0 : e.key === "End" ? dots.length - 1 : null;
    if (to === null) return;
    // The reader's own arrow keys step through the verses; here they stay on the timeline.
    e.preventDefault(); e.stopPropagation();
    to = Math.max(0, Math.min(dots.length - 1, to));
    dots[at].tabIndex = -1; dots[to].tabIndex = 0; dots[to].focus();
  });
  window.addEventListener("resize", function () { if ($("#rail").offsetWidth) renderRail(); });

  function renderPanel() {
    var v = state.verse;
    $("#ref").textContent = REF(v);
    $("#ph-text").innerHTML = divineCaps(esc(verseText(v)));
    $("#prev").disabled = v === FIRST; $("#next").disabled = v === LAST;
    var pos = { n: DATA.verses.indexOf(v) + 1, total: DATA.verses.length };
    $("#vpos").textContent = fmt(U.verse_of, pos);
    $("#vpos").title = fmt(U.verse_of_label, pos);
    var voices = works.filter(function (w) { return entriesFor(w, v).length; });
    var eras = new Set(voices.map(function (w) { return w.era; }));
    $("#summary").textContent = voices.length
      ? fmt(voices.length === 1 ? U.summary_one : U.summary, {
          n: voices.length, eras: eras.size,
          first: voices[0].short_name, last: voices[voices.length - 1].short_name })
      : EMPTY ? fmt(U.none_book, { book: DATA.bookName }) : U.none_yet;
    // On a phone's resting sheet: the voices as a row of seals, not a sentence cut off.
    if ($("#faces")) $("#faces").innerHTML = voices.slice(0, 5).map(function (w) {
      return '<span class="cx-disc lg-era-' + ERAS.indexOf(w.era) + '">' + esc((w.short_name || w.author).slice(0, 2)) + "</span>";
    }).join("") + (voices.length > 5 ? '<span class="cx-faces-more">+' + (voices.length - 5) + "</span>" : "");
    $("#rail").hidden = EMPTY;
    // A verse with commentary has a page of its own (verse_page in scripts/build_site.py).
    $("#vpage").hidden = !voices.length;
    if (voices.length) {
      $("#vpage").href = "/" + DATA.book.toLowerCase() + "/" + DATA.chapter + "/" + v + "/";
      $("#vpage").textContent = fmt(U.verse_page, { ref: REF(v) }) + " →";
    }
    var rs = recsFor(v);
    $("#n-comm").textContent = voices.length;
    $("#n-words").textContent = DATA.wordCounts[v] || 0;
    $("#n-notes").textContent = rs.reduce(function (sum, r) { return sum + r.notes; }, 0);
    $("#n-xref").textContent = (DATA.crossrefs[v] || []).length + ((DATA.parallels || {})[v] || []).length;
    document.querySelectorAll(".cx-tabs button").forEach(function (b) { b.setAttribute("aria-selected", b.dataset.tab === state.tab); });
    renderRail();
    var keep = $("#pb").scrollTop;
    $("#pb").innerHTML = state.tab === "comm" && !ready(state.verse) ? firstVoice() || waiting(commFailed, "comm")
      : needsPanel() && !PANEL ? panelWaiting()
      : ({ comm: commTab, words: wordsTab, notes: notesTab, xref: xrefTab })[state.tab]();
    $("#pb").scrollTop = state.keepScroll ? keep : 0;
    state.keepScroll = false;
  }
  // The words and notes tabs read the chapter's panel file (DATA.panel:
  // /panel/<BOOK>.<chapter>.json, see panel_file in scripts/build_site.py),
  // fetched the first time one of them is opened.
  var PANEL = null, panelLoad = null, panelFailed = false;
  function needsPanel() { return state.tab === "words" || state.tab === "notes"; }
  function loadPanel() {
    if (!panelLoad) {
      panelFailed = false;
      panelLoad = fetch(DATA.panel).then(function (res) {
        if (!res.ok) throw new Error(res.status);
        return res.json();
      }).then(function (p) { PANEL = p; refresh(); }, function () {
        panelLoad = null; panelFailed = true; refresh();
      });
    }
    return panelLoad;
  }
  function waiting(failed, what) {
    if (failed) {
      return '<p class="cx-empty">' + esc(U.panel_failed) + ' <button type="button" class="lg-linkish" data-retry="' + what + '">' +
        esc(U.try_again) + "</button></p>";
    }
    return '<p class="cx-empty" role="status">' + esc(U.loading) + "</p>";
  }
  // While the commentary loads, the first voice on the first verse anyone
  // comments on, from the page itself (DATA.first, chapter_page in
  // scripts/build_site.py, which draws the same before this script runs).
  function firstVoice() {
    var f = DATA.first;
    if (!f || commFailed || f.v !== state.verse) return "";
    var w = works.filter(function (x) { return x.work_id === f.work_id; })[0];
    if (!w || !shownBy(w)) return "";
    return '<section class="cx-card cx-first"><div class="cx-who"><span class="cx-disc lg-era-' + ERAS.indexOf(w.era) + '" aria-hidden="true">' +
      esc((w.short_name || w.author).slice(0, 2)) + "</span><b>" + esc(w.author) + "</b></div>" +
      '<p class="cx-peek">' + esc(f.peek) + "…</p></section>" + waiting(false, "comm");
  }
  function panelWaiting() {
    if (!panelFailed) loadPanel();
    return waiting(panelFailed, "panel");
  }

  // The commentary's text and the excerpts elsewhere that cite this
  // chapter (DATA.comm: /comm/<BOOK>.<chapter>.json, see comm_file in
  // scripts/build_site.py), preloaded by the page's head and read at once.
  // Until it arrives, works holds the page's index: who comments on which
  // verses, enough for the timeline, the summary and the verse numbers.
  var COMM = DATA.comm ? null : { commentaries: [], citedBy: {} }, commLoad = null, commFailed = false, pendingCard = null;
  DATA.citedBy = {};
  // A big chapter's file also comes in parts of a few verses (DATA.commParts,
  // comm_parts in scripts/build_site.py): the part with the verse being
  // opened is read first, and shown, while the whole file follows. part
  // holds its range; until the whole file is in, verses outside it wait.
  var part = null;
  function ready(v) { return !!COMM || (!!part && part.lo <= v && v <= part.hi); }
  function loadPart() {
    var P = DATA.commParts;
    if (!P || part) return Promise.resolve();
    var n = Math.floor((state.verse - 1) / P.size);
    return fetch(P.url.replace("{n}", n)).then(function (res) {
      if (!res.ok) throw new Error(res.status);
      return res.json();
    }).then(function (p) {
      if (COMM) return;
      // The page's index for every verse, the part's excerpts for its own.
      var full = {};
      p.commentaries.forEach(function (w) { full[w.work_id] = w; });
      works = DATA.commentaries.map(function (w) {
        var f = full[w.work_id];
        if (!f) return w;
        var keep = w.entries.filter(function (x) { return x.start > p.hi || x.end < p.lo; });
        return Object.assign({}, f, { entries: keep.concat(f.entries).sort(function (a, b) { return a.start - b.start || a.end - b.end; }) });
      });
      part = { lo: p.lo, hi: p.hi };
      refresh();
      if (pendingCard && ready(state.verse)) { var card = pendingCard; pendingCard = null; showCard(card); }
    }).catch(function () { /* the whole file follows */ });
  }
  function loadComm() {
    if (COMM || commLoad) return;
    commFailed = false;
    commLoad = loadPart().then(function () { return fetch(DATA.comm); }).then(function (res) {
      if (!res.ok) throw new Error(res.status);
      return res.json();
    }).then(function (c) {
      COMM = c; works = c.commentaries; DATA.citedBy = c.citedBy;
      commLoad = null; refresh();
      if (pendingCard) { var card = pendingCard; pendingCard = null; showCard(card); }
    }, function () { commLoad = null; commFailed = true; refresh(); });
  }
  var notesOf = function (r) { return PANEL.records[r.id]; };

  // Re-render the panel where the reader is, after likes or saves arrive.
  function refresh() { state.keepScroll = true; renderPanel(); }

  // Paragraphs of an excerpt already made into HTML (by linked()).
  // The edition's own section number ("2. ") set apart, and an opening
  // quotation mark hung outside the line, as dress_para does in the build.
  function paras(h) {
    return langSpans(h.split(/\n\s*\n/).map(function (p) {
      p = p.trim();
      var m = /^(\d{1,3})\.\s+/.exec(p);
      if (m) return '<p class="lg-numbered"><span class="lg-pn">' + m[1] + ".</span> " + p.slice(m[0].length) + "</p>";
      return (/^(“|‘|&quot;)/.test(p) ? '<p class="lg-hang">' : "<p>") + p + "</p>";
    }).join(""));
  }
  // Greek and Hebrew in an excerpt, as the source prints them, marked with
  // their language (lang_spans in scripts/build_site.py does the same).
  var GREEK_RUN = /[\u0370-\u03ff\u1f00-\u1fff](?:[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f\u00b7\u0387',.;: ]*[\u0370-\u03ff\u1f00-\u1fff])?/g;
  var HEBREW_RUN = /[\u0590-\u05ff\ufb1d-\ufb4f](?:[\u0590-\u05ff\ufb1d-\ufb4f ,.]*[\u0590-\u05ff\ufb1d-\ufb4f])?/g;
  function langSpans(h) {
    if (!/[\u0370-\u03ff\u1f00-\u1fff\u0590-\u05ff]/.test(h)) return h;
    return h.split(/(<[^>]+>)/).map(function (part, i) {
      return i % 2 ? part : part.replace(GREEK_RUN, '<span lang="grc">$&</span>').replace(HEBREW_RUN, '<span lang="hbo" dir="rtl">$&</span>');
    }).join("");
  }
  // An excerpt's text with the Scripture it cites made into links
  // (library/citations, docs/references.md).
  // In a Catena excerpt, the name that opens each quotation (speakers, from
  // catena_speakers in scripts/build_site.py) is set apart as it is printed.
  function linked(text, cites, speakers) {
    var h = "", pos = 0;
    (speakers || []).forEach(function (s) {
      cites = (cites || []).filter(function (c) { return c.at + c.text.length <= s.at || c.at >= s.at + s.len; });
    });
    var marks = (cites || []).concat((speakers || []).map(function (s) { return { at: s.at, len: s.len, who: s.who }; }));
    marks.sort(function (a, b) { return a.at - b.at; }).forEach(function (c) {
      if (c.at < pos) return;
      if (c.who) {
        var name = (U.fathers || {})[c.who] || "";
        h += esc(text.slice(pos, c.at)) + '<span class="cx-speaker" title="' + esc(name) + '">' + esc(text.slice(c.at, c.at + c.len)) + "</span>";
        pos = c.at + c.len;
        return;
      }
      var same = cites.filter(function (x) { return x.at === c.at; }).map(function (x) { return x.label; }).join(", ");
      var words = esc(text.slice(c.at, c.at + c.text.length));
      var ext = c.href && c.href.indexOf("http") === 0 ? ' target="_blank" rel="noopener"' : "";
      h += esc(text.slice(pos, c.at)) + (c.href
        ? '<a class="cx-cite" href="' + esc(c.href) + '"' + ext + ' title="' + esc(same) + '">' + words + "</a>"
        : '<span class="cx-cite" title="' + esc(same) + '">' + words + "</span>");
      pos = c.at + c.text.length;
    });
    return h + esc(text.slice(pos));
  }
  // "Homily 2 §8" from a work's divisions and an excerpt's locus (locus_label
  // in scripts/build_site.py).
  function locusLabel(w, locus) {
    if (!locus || !Array.isArray(w.divisions)) return "";
    return locus.split(".").reduce(function (out, n, i) {
      var name = i ? w.divisions[i].toLowerCase() : w.divisions[i];
      return out + (i && name === "section" ? " \u00A7" + n : (i ? ", " : "") + name + " " + n);
    }, "");
  }
  // The Catena's quotations, both ways: under a Catena excerpt, the Father's
  // passage each comes from; under that passage, that the Catena quotes it.
  function traced(e) {
    var unchecked = function (q) {
      return q.status === "reviewed" ? "" : ' <a class="lg-ai lg-ai-unchecked" href="/about/#checked" title="' + esc(U.unchecked_title) + '"><span class="lg-ai-star" aria-hidden="true">?</span>' + esc(U.unchecked) + "</a>";
    };
    var rows = (e.quotes || []).map(function (q) {
      return "<div><b>" + esc(q.label) + "</b> " + esc(q.author) + ", " + esc(q.where) +
        (q.exact ? "" : " " + esc(U.not_pinned)) + ": " +
        (q.href ? '<a href="' + esc(q.href) + '">' + esc(fmt(U.read_it_on, { ref: q.ref })) + "</a> · " : "") +
        '<a href="' + esc(q.url) + '" target="_blank" rel="noopener">' + esc(U.full_text_short) + " ↗</a>" + unchecked(q) + "</div>";
    }).concat((e.quotedIn || []).map(function (q) {
      var label = esc(fmt(U.quoted_by, { name: q.author, title: q.title, ref: q.ref }));
      return "<div>" + (q.href ? '<a href="' + esc(q.href) + '">' + label + "</a>" : label) + unchecked(q) + "</div>";
    })).concat((e.names || []).map(function (n) {
      // Another commentator this excerpt names: a fact of the page, not a judgement of agreement.
      return '<div title="' + esc(U.names_title) + '"><a href="' + esc(n.url) + '">' + esc(fmt(U.names, { name: n.author })) + "</a>" +
        (n.href ? ' · <a href="' + esc(n.href) + '">' + esc(fmt(U.names_here, { name: n.author, ref: n.ref })) + "</a>" : "") + "</div>";
    }));
    return rows.length ? '<div class="cx-qs">' + rows.join("") + "</div>" : "";
  }
  // Whole homilies and tractates on this verse: the works' second structure,
  // by the verse they expound (library/texts), even where Logia has no excerpt.
  function wholeTexts(v) {
    var rows = DATA.wholeTexts[v] || [];
    if (!rows.length) return "";
    return '<p class="cx-whole">' + esc(U.whole_texts) + ": " + rows.map(function (r) {
      return '<a href="' + esc(r.href) + '">' + esc(r.short) + ", " + esc(r.where) + "</a>";
    }).join(" · ") + "</p>";
  }
  // Excerpts on other verses that refer to this one (the other way of a citation).
  // The creeds and confessions that cite the verse (DATA.creeds, from
  // library/creeds, as verse pages show them).
  function creedsOn(v) {
    var rows = (DATA.creeds || {})[v];
    if (!rows || !rows.length) return "";
    return '<section class="cx-elsewhere cx-creeds"><div class="cx-era">' + esc(U.creeds_on) + "</div>" +
      '<p class="cx-hint">' + esc(fmt(U.creeds_hint, { ref: REF(v) })) + "</p><ul>" + rows.map(function (r) {
        return '<li><a href="' + esc(r[1]) + '"><b>' + esc(r[0]) + '</b></a> <span class="cx-d">' + esc(r[2]) + "</span></li>";
      }).join("") + "</ul></section>";
  }
  function elsewhere(v) {
    var rows = (DATA.citedBy[v] || []).filter(function (r) { return state.eras.has(r.era); });
    if (!rows.length) return "";
    return '<section class="cx-elsewhere"><div class="cx-era">' + esc(U.elsewhere) + "</div>" +
      '<p class="cx-hint">' + esc(fmt(U.elsewhere_hint, { ref: REF(v) })) + "</p>" + rows.map(function (r) {
        var i = r.snippet.indexOf(r.text);
        var q = i < 0 ? esc(r.snippet)
          : esc(r.snippet.slice(0, i)) + "<mark>" + esc(r.text) + "</mark>" + esc(r.snippet.slice(i + r.text.length));
        return '<div class="cx-cb"><div class="cx-who"><b>' + esc(r.author) + '</b><span class="cx-d">' + esc(r.author_dates) +
          '</span><span class="cx-tag">' + esc(r.tradition) + "</span></div><q>" + q + '</q><div><a href="' + esc(r.href) + '">' +
          esc(fmt(U.read_it_on, { ref: r.ref })) + "</a></div></div>";
      }).join("") + "</section>";
  }
  // A pointer to the commentator's note on a parallel passage ("See on
  // Mt 10:2-4"), with that note folded under it (library/folds.json).
  function seeNotes(e) {
    return (e.see || []).map(function (n) {
      return '<details class="cx-see"><summary>' + esc(fmt(U.see_note, { ref: n.ref })) + "</summary>" +
        (n.heading ? '<div class="cx-lemma">' + esc(n.heading) + "</div>" : "") +
        n.text.split(/\n\s*\n/).map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("") +
        '<p class="cx-hint"><a href="' + esc(n.href) + '">' + esc(fmt(U.see_open, { ref: n.ref })) + "</a></p></details>";
    }).join("");
  }
  // A voice's excerpts on a verse: where each sits, its lemma, its text.
  // The commentator's own words on these verses, in the language he wrote,
  // folded under the English (chapter data "original", from
  // scripts/extract_originals.py, copied from the scan of the original).
  function originalHtml(w, es) {
    var o = w.original, O = U.original || {};
    if (!o) return "";
    var lo = Math.min.apply(null, es.map(function (e) { return e.start; }));
    var hi = Math.max.apply(null, es.map(function (e) { return e.end; }));
    var paras = [];
    for (var v = lo; v <= hi; v++) (o.verses[v] || []).forEach(function (p) { paras.push(p); });
    if (!paras.length) return "";
    var mark = o.status === "ai_draft"
      ? ' <a class="lg-ai lg-ai-draft" href="/ai/" title="' + esc(U.ai_draft_title) + '"><span class="lg-ai-star" aria-hidden="true">\u2726</span>' + esc(U.ai_draft) + "</a>"
      : "";
    return '<details class="cx-orig"><summary>' + esc(fmt(O.summary, { name: w.author, language: o.language })) + "</summary>" +
      '<div class="cx-orig-text" lang="' + esc(o.lang) + '">' + paras.map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("") + "</div>" +
      '<p class="cx-orig-note">' + esc(fmt(O.note, { edition: o.edition })) + ' <a href="' + esc(o.scan) + '" target="_blank" rel="noopener">' +
      esc(O.scan) + " \u2197</a>" + mark + "</p></details>";
  }

  function excerptsHtml(w, es) {
    return es.map(function (e) {
      var where = [e.start === e.end ? "" : fmt(U.on_verses, { a: e.start, b: e.end }), locusLabel(w, e.locus)]
        .filter(Boolean).join(" · ");
      var range = where ? '<div class="cx-range">' + esc(where) + "</div>" : "";
      var lemma = e.heading && e.excerpt.replace(/^\s*\d+\.\s*/, "").toLowerCase().indexOf(e.heading.toLowerCase()) !== 0
        ? '<div class="cx-lemma' + (RUNHEAD.test(e.heading) ? " cx-runhead" : "") + '">' + esc(e.heading) + "</div>" : "";
      return range + lemma + paras(linked(e.excerpt, e.cites, e.speakers)) + seeNotes(e) + traced(e);
    }).join("");
  }
  // Under a voice's name: how much it says here and where in the work, and
  // for a Catena, the Fathers it quotes.
  function facts(w, es, words) {
    // Where in the work, how many excerpts when more than one, and the
    // reading time.
    var bits = [];
    var firsts = es.map(function (e) { return e.locus ? +e.locus.split(".")[0] : NaN; }).filter(function (n) { return !isNaN(n); });
    if (firsts.length && Array.isArray(w.divisions) && w.divisions.length) {
      var a = Math.min.apply(null, firsts), b = Math.max.apply(null, firsts);
      bits.push(fmt(a === b ? U.facts_where : U.facts_where_range, { div: w.divisions[0], a: a, b: b }));
    }
    if (es.length > 1) bits.push(fmt(U.facts, { n: es.length }));
    var who = [];
    es.forEach(function (e) { (e.speakers || []).forEach(function (s) { if (who.indexOf(s.who) < 0) who.push(s.who); }); });
    var names = who.map(function (k) { return (U.fathers || {})[k]; }).filter(Boolean);
    var quoting = names.length ? '<div class="cx-quoting">' + esc(fmt(U.quoting, { names: names.join(", ") })) + "</div>" : "";
    // The reading time ends the same line in every row, so it never sits
    // alone where a voice has no homily or count to show.
    bits.push(fmt(U.facts_time, { min: Math.max(1, Math.round(words / 200)) }));
    return '<div class="cx-facts"><span>' + esc(bits.join(" · ")) + "</span></div>" + quoting;
  }
  // Two rows of filter chips over the voices on a verse: the eras, then the
  // traditions, each with how many voices on this verse it holds. A chip is
  // left out where no voice on the verse is in it; "Show all" undoes them.
  function filters(v) {
    var on = works.filter(function (w) { return entriesFor(w, v).length; });
    function row(key, values, label, names, chosen, field, title) {
      var chips = values.map(function (x) {
        var n = on.filter(function (w) { return w[field] === x; }).length;
        return n ? '<button type="button" class="cx-chip" data-' + key + '="' + esc(x) + '" aria-pressed="' + chosen.has(x) + '">' +
          esc(names[x]) + ' <span class="cx-chip-n">' + n + "</span></button>" : "";
      }).join("");
      return '<div class="cx-chips" role="group" aria-label="' + esc(label) + '"><span class="cx-chips-label" aria-hidden="true">' + esc(title) + "</span>" + chips + "</div>";
    }
    var off = ERAS.some(function (x) { return !state.eras.has(x); }) || KINDS.some(function (x) { return !state.kinds.has(x); });
    // All of it folded into one "Filter" button, which says what it is doing:
    // "Filter · 10 voices", or "Filter · 3 of 10 voices" when some are hidden.
    var shownN = on.filter(shownBy).length;
    var label = shownN === on.length ? fmt(U.filter_all, { n: on.length }) : fmt(U.filter_some, { n: shownN, total: on.length });
    var presets = [["", U.preset_all], ["era", U.preset_era], ["kind", U.preset_kind]].concat(pinned.length ? [["pinned", U.pinned]] : [])
      .map(function (p) { return '<button type="button" class="cx-chip" data-preset="' + p[0] + '" aria-pressed="' + (state.preset === p[0]) + '">' + esc(p[1]) + "</button>"; }).join("");
    return '<details class="cx-filter-box"' + (state.filtersOpen ? " open" : "") + '><summary class="cx-chip' + (shownN < on.length ? " cx-filter-on" : "") + '">' +
      ICON.filter + esc(label) + '</summary><div class="cx-filters">' +
      '<div class="cx-chips cx-presets" role="group" aria-label="' + esc(U.preset_label) + '"><span class="cx-chips-label" aria-hidden="true">' + esc(U.preset_title) + "</span>" + presets + "</div>" +
      row("era", ERAS, U.show_eras, U.eras, state.eras, "era", U.filter_era) +
      row("kind", KINDS, U.show_kinds, U.kinds, state.kinds, "kind", U.filter_kind) +
      (off ? '<button type="button" class="cx-chip-all" data-show-all>' + esc(fmt(U.show_all, { n: on.length })) + "</button>" : "") +
      (on.some(function (w) { return isHeard(w, v); })
        ? '<button type="button" class="cx-chip cx-unread" data-unread aria-pressed="' + !!state.unread + '">' +
          esc(fmt(U.only_unread, { n: on.filter(function (w) { return !isHeard(w, v); }).length })) + "</button>" : "") + "</div></details>";
  }
  function commTab() {
    var v = state.verse;
    var onVerse = works.some(function (w) { return entriesFor(w, v).length; });
    var h = !onVerse ? "" : '<div class="cx-panel-tools">' + filters(v);
    var shown = works.filter(function (w) { return shownBy(w) && entriesFor(w, v).length; });
    if (ready(v) && shown.length > 1) {
      h += '<button type="button" class="cx-compare-btn" data-compare>' + ICON.columns + esc(U.compare) + "</button>";
    }
    if (onVerse) h += "</div>";
    var shownOn = shown, fresh = shown.filter(function (w) { return !alsoBefore(w, v); });
    var any = false;
    // Voices the reader has pinned come first, under their own heading, on
    // every verse they speak on (kept as logia-pinned, by commentator).
    var pinnedHere = shown.filter(function (w) { return isPinned(w); });
    var groups = [];
    if (pinnedHere.length) groups.push({ label: U.pinned, ws: pinnedHere });
    ERAS.forEach(function (era) {
      if (!state.eras.has(era)) return;
      var ws = works.filter(function (w) { return w.era === era && shownBy(w) && entriesFor(w, v).length && !isPinned(w); });
      if (ws.length) groups.push({ label: U.eras[era], ws: ws, era: ERAS.indexOf(era) });
    });
    // With many voices, a row that jumps to each era's heading in the panel.
    var eraGroups = groups.filter(function (g) { return g.era >= 0; });
    if (eraGroups.length >= 3 && shown.length >= 5) {
      h += '<nav class="cx-era-jumps" aria-label="' + esc(U.era_jumps) + '">' + eraGroups.map(function (g) {
        return '<button type="button" class="lg-era-' + g.era + '" data-jump-era="' + g.era + '">' + esc(g.label) + ' <span class="cx-chip-n">' + g.ws.length + "</span></button>";
      }).join("") + "</nav>";
    }
    groups.forEach(function (g) {
      var ws = g.ws;
      any = true;
      h += '<div class="cx-era' + (g.era >= 0 ? " lg-era-" + g.era : "") + '"' + (g.era >= 0 ? ' id="era-' + g.era + '"' : "") + ">" + esc(g.label) + "</div>";
      ws.forEach(function (w) {
        var es = entriesFor(w, v);
        var body = excerptsHtml(w, es);
        var words = es.reduce(function (n, e) { return n + e.excerpt.split(/\s+/).length; }, 0);
        var long = words > 140 && !fullExcerpts();
        // A voice opens as two lines of its excerpt; the reader opens the ones
        // they want. With one or two voices, or "In full" chosen, all are open.
        var open = isOpen(w.work_id);
        var peek = es[0].excerpt.split(/\n\s*\n/)[0].split(/\s+/).slice(0, 48).join(" ");
        var badge = fresh.length && fresh.length < shownOn.length
          ? (alsoBefore(w, v)
            ? '<span class="cx-also" title="' + esc(fmt(U.also_on_title, { ref: REF(before(v)) })) + '">' + esc(fmt(U.also_on, { ref: REF(before(v)) })) + "</span>"
            : '<span class="cx-new">' + esc(U.new_here) + "</span>")
          : "";
        h += '<section class="cx-card' + (open ? "" : " cx-shut") + '" id="c-' + w.work_id + '">' +
          '<div class="cx-who"><span class="cx-disc lg-era-' + ERAS.indexOf(w.era) + '" aria-hidden="true">' + esc((w.short_name || w.author).slice(0, 2)) + "</span>" +
          '<a href="' + w.author_url + '"><b>' + esc(w.author) + "</b></a>" +
          '<span class="cx-d">' + esc(w.author_dates) + '</span><span class="cx-tag">' + esc(w.tradition) + "</span>" + badge +
          (isHeard(w, v) ? '<span class="cx-heard" title="' + esc(U.heard_title) + '">' + esc(U.heard) + "</span>" : "") +
          '<button type="button" class="cx-pin" data-pin="' + esc(w.author) + '" aria-pressed="' + isPinned(w) + '" title="' +
          esc(fmt(isPinned(w) ? U.unpin : U.pin, { name: w.author })) + '" aria-label="' + esc(fmt(isPinned(w) ? U.unpin : U.pin, { name: w.author })) + '">' + ICON.pin + "</button>" +
          '<button type="button" class="cx-toggle" data-toggle="' + w.work_id + '" aria-expanded="' + open + '" aria-controls="cb-' + w.work_id +
          '" aria-label="' + esc(fmt(open ? U.hide_voice : U.show_voice, { name: w.author })) + '">' + ICON.chevron + "</button></div>" +
          facts(w, es, words) +
          (open ? "" : '<button type="button" class="cx-peek" data-toggle="' + w.work_id + '">' + esc(peek) + "</button>") +
          '<div class="cx-body" id="cb-' + w.work_id + '"' + (open ? "" : " hidden") + ">" +
          '<div class="cx-work"><a href="' + w.work_url + '" title="' + esc(w.title) + '"><i>' + esc(w.short || w.title) + "</i></a> · " + esc(w.edition_short) + "</div>" +
          '<div class="cx-ex' + (long ? " cx-clamp" : "") + '">' + body + "</div>" + originalHtml(w, es) +
          '<div class="cx-more">' + (long ? '<button type="button" data-expand>' + esc(fmt(U.read_all, { n: words.toLocaleString() })) + "</button>" : "") +
          (es[0].inFull ? '<a href="' + esc(es[0].inFull) + '">' +
            esc(fmt(U.read_in_full, { where: locusLabel(w, es[0].locus.split(".")[0]) })) + "</a>" : "") +
          '<a href="' + esc(es[0].source_url) + '" target="_blank" rel="noopener">' + esc(U.full_text) + " ↗</a>" +
          (es[0].scan ? '<a href="' + esc(es[0].scan.url) + '" target="_blank" rel="noopener" title="' + esc(U.printed_title) + '">' +
            esc(es[0].scan.page ? fmt(U.printed_page, { page: es[0].scan.page }) : U.printed_leaf) + " ↗</a>" : "") + "</div>" +
          actions(w, v) + "</div></section>";
      });
    });
    if (!any) {
      h += '<p class="cx-empty' + (onVerse ? "" : " cx-empty-box") + '">' + esc(onVerse ? U.none_in_eras : EMPTY ? fmt(U.none_book_long, { book: DATA.bookName }) : U.none_yet_long) + "</p>";
    }
    return h + related(v) + wholeTexts(v) + elsewhere(v) + creedsOn(v);
  }
  // Where no one comments on a verse: the verses it cross-references that
  // have commentary, with one voice's first words on each.
  function related(v) {
    var rows = (DATA.related || {})[v] || [];
    if (!rows.length) return "";
    return '<section class="cx-related"><div class="cx-era">' + esc(U.related) + "</div>" + rows.map(function (r) {
      return '<div class="cx-rel"><a class="cx-rel-verse" href="' + esc(r.href) + '"><span class="cx-rel-ref">' + esc(r.ref) +
        '</span><span class="cx-vc">' + r.n + "</span><span class=\"cx-rel-text\">" + esc(r.text) + "</span></a>" +
        '<div class="cx-who"><b>' + esc(r.author) + '</b><span class="cx-d">' + esc(U.eras[r.era]) + "</span></div>" +
        '<p class="cx-rel-snip">' + esc(r.snippet) + '</p><a class="cx-rel-all" href="' + esc(r.href) + '">' +
        esc(fmt(U.related_all, { n: r.n, ref: r.ref })) + " \u2192</a></div>";
    }).join("") + "</section>";
  }

  // Like, save and share under a card. Likes and saves need an account
  // (web/account.js); sharing does not.
  function actions(w, v) {
    var key = keyOf(w, v);
    var liked = !!(state.marks && state.marks.liked[key]);
    var isSaved = !!(state.marks && state.marks.saved[key]) || !!(Account && Account.device && Account.device.has(key));
    // The public counts are cached for a minute, so a like of the reader's
    // own may be newer than them: it always counts.
    var n = Math.max(state.counts[key] || 0, liked ? 1 : 0);
    var note = state.note && state.note.key === key
      ? '<p class="cx-act-note" role="status">' + state.note.html + "</p>" : "";
    return '<div class="cx-actions" data-key="' + key + '" data-work="' + w.work_id + '">' +
      '<button type="button" class="cx-act cx-like" data-act="like" aria-pressed="' + liked + '" aria-label="' +
      esc(liked ? U.unlike : U.like) + '" title="' + esc(liked ? U.unlike : U.like) + '">' + ICON.like + '<span class="cx-count">' + (n ? n : "") + "</span>" +
      '<span class="cx-act-label">' + esc(liked ? U.liked : U.like) + "</span></button>" +
      '<button type="button" class="cx-act cx-save" data-act="save" aria-pressed="' + isSaved + '" title="' + esc(isSaved ? U.saved : U.save) + '">' + ICON.save +
      '<span class="cx-act-label">' + esc(isSaved ? U.saved : U.save) + "</span></button>" +
      '<button type="button" class="cx-act" data-act="cite" title="' + esc(U.copy_cite) + '">' + ICON.copy + '<span class="cx-act-label">' + esc(U.copy_cite) +
      "</span></button>" +
      '<button type="button" class="cx-act" data-act="sheet" title="' + esc(U.add_to_sheet) + '">' + ICON.sheet + '<span class="cx-act-label">' + esc(U.add_to_sheet) +
      "</span></button>" +
      '<button type="button" class="cx-act" data-act="share" title="' + esc(U.share) + '">' + ICON.share + '<span class="cx-act-label">' + esc(U.share) +
      "</span></button>" +
      '<a class="cx-act" href="' + esc(reportUrl(w, v)) + '" target="_blank" rel="noopener" title="' + esc(U.report) + '">' + ICON.flag +
      '<span class="cx-act-label">' + esc(U.report) + "</span></a></div>" + note;
  }

  // "Report a mistake": a new issue on GitHub, filled in with which excerpt,
  // where it was copied from and this page, so a misreading can be checked
  // against the printed page and fixed in library/corrections/.
  function reportUrl(w, v) {
    var es = entriesFor(w, v);
    var page = location.origin + location.pathname + "#v" + v + "-" + w.work_id;
    var title = fmt(U.report_title, { name: w.author, ref: REF(v) });
    var body = fmt(U.report_body, {
      ids: es.map(function (e) { return e.id; }).join(", "), title: w.title, edition: w.edition_short, ref: REF(v),
      sources: es.map(function (e) { return e.source_url; }).filter(function (u, i, all) { return u && all.indexOf(u) === i; }).join(" "), url: page });
    return DATA.issues + "?title=" + encodeURIComponent(title) + "&body=" + encodeURIComponent(body);
  }

  function signInNote(key) {
    state.note = { key: key, html: esc(U.sign_in_to) + ' <a href="' + esc(Account ? Account.signInUrl() : "#") + '">' +
      esc(U.sign_in) + "</a>" };
    refresh();
  }

  // "Add to sheet": web/sheets.js keeps the reader's study sheets in this browser.
  function toSheet(key) {
    var got = window.LogiaSheets ? window.LogiaSheets.add(key) : { ok: false };
    state.note = { key: key, html: got.ok
      ? esc(fmt(got.already ? U.sheet_already : U.sheet_added, { title: got.title, n: got.n })) + ' <a href="/sheets/">' + esc(U.sheet_open) + "</a>"
      : esc(U.sheet_failed) };
    refresh();
  }

  function act(button) {
    var box = button.closest(".cx-actions");
    var key = box.getAttribute("data-key");
    var w = works.filter(function (x) { return x.work_id === box.getAttribute("data-work"); })[0];
    var kind = button.getAttribute("data-act");
    if (kind === "share") return share(w, key);
    if (kind === "cite") return cite(w, key);
    if (kind === "sheet") return toSheet(key);
    // Signed out, a save is kept on this device (web/account.js), with a
    // word that signing in keeps it everywhere; a like needs an account.
    if (kind === "save" && Account && Account.device && (!Account.user() || Account.device.has(key))) {
      var on = Account.device.toggle(key);
      state.note = on ? { key: key, html: esc(U.saved_device) + ' <a href="' + esc(Account.signInUrl()) + '">' + esc(U.sign_in) + "</a>" } : null;
      refresh();
      return;
    }
    if (!Account || !Account.user()) return signInNote(key);
    var mark = kind === "like" ? "liked" : "saved";
    var on = !(state.marks && state.marks[mark][key]);
    if (!state.marks) state.marks = { saved: {}, liked: {} };
    // Show it at once; put it back if the API says no.
    if (on) state.marks[mark][key] = true; else delete state.marks[mark][key];
    if (kind === "like") state.counts[key] = Math.max(0, (state.counts[key] || 0) + (on ? 1 : -1));
    state.note = null;
    refresh();
    Account.setMark(mark, key, on).catch(function (err) {
      if (on) delete state.marks[mark][key]; else state.marks[mark][key] = true;
      if (kind === "like") state.counts[key] = Math.max(0, (state.counts[key] || 0) + (on ? -1 : 1));
      if (err.signedOut) return signInNote(key);
      state.note = { key: key, html: esc(err.message) };
      refresh();
    });
  }

  // A link to this comment (/jhn/1/#v14-calvin), through the device's share
  // sheet where there is one, else copied.
  function share(w, key) {
    var v = +key.split(".").pop();
    var url = location.origin + location.pathname + "#v" + v + "-" + w.work_id;
    var title = fmt(U.share_title, { name: w.author, ref: REF(v) });
    if (navigator.share) {
      navigator.share({ title: title, text: title, url: url }).catch(function () { /* closed */ });
      return;
    }
    var done = function (ok) {
      state.note = { key: key, html: ok ? esc(U.copied) : esc(U.copy_this) + ' <input class="cx-copy" readonly value="' + esc(url) + '">' };
      refresh();
    };
    if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { done(true); }, function () { done(false); });
    else done(false);
  }

  // The excerpt with its citation, for a sermon or a paper: the words as
  // Logia has them, then who, which work and edition, the verse, and a link.
  function cite(w, key) {
    var v = +key.split(".").pop();
    var url = location.origin + location.pathname + "#v" + v + "-" + w.work_id;
    var words = entriesFor(w, v).map(function (e) { return e.excerpt.trim(); }).join("\n\n");
    var text = "\u201c" + words + "\u201d\n\n" + fmt(U.citation, { name: w.author, title: w.title, edition: w.edition_short, ref: REF(v), url: url });
    var done = function (ok) {
      state.note = { key: key, html: ok ? esc(U.copied_cite) : esc(U.copy_this) + ' <textarea class="cx-copy" readonly rows="4">' + esc(text) + "</textarea>" };
      refresh();
    };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
    else done(false);
  }

  function wordsTab() {
    var v = state.verse, toks = PANEL.words[v] || [];
    var h = '<div class="cx-greek" lang="' + SOURCE_LANG + '"' + DIR + ">" + toks.map(function (t) {
      return '<span class="cx-g' + (t.id === state.token ? " cx-on" : "") + '" data-gid="' + t.id + '" role="button" tabindex="0">' +
        esc(t.text) + "</span>" + esc(t.after === "" ? "" : (t.after || " ").replace(/([^\s\u05be])$/, "$1 "));
    }).join("") + "</div>";
    var t = toks.filter(function (x) { return x.id === state.token; })[0];
    if (!t) return h + '<p class="cx-empty">' + esc(U.tap_word) + "</p>";
    var lang = HEBREW && t.lang === "A" ? "arc" : SOURCE_LANG;
    h += '<div class="cx-word"><div class="cx-big cx-gk" lang="' + lang + '"' + DIR + ">" + esc(t.text) + "</div><dl>" +
      (t.transliteration ? "<dt>" + esc(U.transliteration) + "</dt><dd><i>" + esc(t.transliteration) + "</i></dd>" : "") +
      "<dt>" + esc(U.lemma) + '</dt><dd class="cx-gk" lang="' + lang + '"' + DIR + ">" + esc(t.lemma) + "</dd>" +
      (t.parse ? "<dt>" + esc(U.grammar) + "</dt><dd>" + esc(t.parse) + "</dd>" : "") +
      "<dt>" + esc(U.gloss) + "</dt><dd>" + esc(t.gloss) + "</dd>" +
      (t.strong ? "<dt>" + esc(U.strong) + "</dt><dd>" + (HEBREW ? "H" + esc(t.strong.replace(/^0+/, "")) : "G" + esc(t.strong)) + "</dd>" : "") +
      "</dl></div>";
    var decs = [].concat.apply([], recsFor(v).map(function (r) { return notesOf(r).decisions; })).filter(function (d) { return (d.tokens || []).indexOf(t.id) >= 0; });
    if (decs.length) h += '<div class="cx-era cx-gap">' + esc(U.how_translated) + "</div>" + decs.map(noteHtml).join("");
    return h;
  }

  function noteHtml(d) {
    var kind = d.layer === "meaning" ? U.meaning
      : fmt(U.english_levels, { levels: (d.levels || []).map(function (l) { return U.levels[l]; }).join(", ") });
    return '<div class="cx-note"><h4>' + esc(flat(d.choice)) + ' <span class="cx-tag">' + esc(U.categories[d.category] || d.category) +
      '</span><span class="cx-tag">' + esc(kind) + "</span>" + (d.uncertain ? '<span class="cx-tag">' + esc(U.uncertain) + "</span>" : "") + "</h4>" +
      (d.alternatives && d.alternatives.length ? '<div class="cx-alt">' + esc(U.not_) + " " +
        d.alternatives.map(function (a) { return esc(flat(a)); }).join(" · ") + "</div>" : "") +
      "<p>" + esc(flat(d.reason)) + "</p></div>";
  }
  function notesTab() {
    return recsFor(state.verse).map(function (r) {
      var n = notesOf(r);
      var span = r.verses.length > 1
        ? '<div class="cx-range">' + esc(fmt(U.sentence_spans, { a: r.verses[0], b: r.verses[r.verses.length - 1] })) + "</div>" : "";
      return span + '<div class="cx-src" lang="' + SOURCE_LANG + '"' + DIR + ">" + esc(n.source) + '</div><div class="cx-gloss">' + esc(U.word_for_word) + " " +
        esc(n.gloss) + "</div>" + n.decisions.map(noteHtml).join("");
    }).join("");
  }
  function xrefTab() {
    var xs = DATA.crossrefs[state.verse] || [];
    // Wesley's notes that only list the parallel places, shown here as his.
    var theirs = ((DATA.parallels || {})[state.verse] || []).map(function (p) {
      return '<p class="cx-parallels"><b>' + esc(fmt(U.parallels, { author: p.author })) + "</b> " + p.links.map(function (x) {
        return x.href ? '<a href="' + esc(x.href) + '">' + esc(x.label) + "</a>" : esc(x.label);
      }).join(", ") + "</p>";
    }).join("");
    if (!xs.length) return theirs || '<p class="cx-empty">' + esc(U.no_xrefs) + "</p>";
    return theirs + '<div class="cx-xr">' + xs.map(function (x) {
      // Every chapter of the Bible is in Logia, so a reference opens here.
      var p = x.split(".");
      var verse = (p[2] || "").split("-")[0];
      var href = "/" + p[0].toLowerCase() + "/" + p[1] + "/" + (verse ? "#v" + verse : "");
      return '<a href="' + href + '">' + esc((DATA.books[p[0]] || p[0]) + " " + p[1] + (p[2] ? ":" + p[2] : "")) + "</a>";
    }).join("") + '</div><p class="cx-hint">' + esc(U.xref_credit) + "</p>";
  }

  // Compare: two or three voices on the chosen verse in columns, in a
  // dialog over the page (#compare, chapter_page in scripts/build_site.py).
  var cmp = { picked: [] };
  function voicesHere() {
    return works.filter(function (w) { return entriesFor(w, state.verse).length; });
  }
  function openCompare() {
    var vs = voicesHere();
    var ids = vs.map(function (w) { return w.work_id; });
    cmp.picked = cmp.picked.filter(function (id) { return ids.indexOf(id) >= 0; });
    if (cmp.picked.length < 2) {
      // The earliest, the latest and one between: the widest spread of the eras.
      var pick = vs.length <= 3 ? vs : [vs[0], vs[Math.floor((vs.length - 1) / 2)], vs[vs.length - 1]];
      cmp.picked = pick.map(function (w) { return w.work_id; });
    }
    renderCompare();
    var d = $("#compare");
    if (d.showModal && !d.open) d.showModal(); else d.setAttribute("open", "");
  }
  function renderCompare() {
    var v = state.verse, vs = voicesHere();
    var chips = vs.map(function (w) {
      var on = cmp.picked.indexOf(w.work_id) >= 0;
      return '<button type="button" class="cx-chip" data-pick="' + w.work_id + '" aria-pressed="' + on + '"' +
        (!on && cmp.picked.length >= 3 ? " disabled" : "") + ">" + esc(w.short_name) + "</button>";
    }).join("");
    var cols = vs.filter(function (w) { return cmp.picked.indexOf(w.work_id) >= 0; }).map(function (w) {
      return '<section class="cx-col"><div class="cx-who"><a href="' + w.author_url + '"><b>' + esc(w.author) + "</b></a>" +
        '<span class="cx-d">' + esc(w.author_dates) + "</span></div>" +
        '<div class="cx-work">' + esc(U.eras[w.era]) + " · <i>" + esc(w.short || w.title) + "</i></div>" +
        '<div class="cx-ex">' + excerptsHtml(w, entriesFor(w, v)) + "</div></section>";
    }).join("");
    $("#compare-ref").textContent = fmt(U.compare_on, { ref: REF(v) });
    $("#compare-text").innerHTML = divineCaps(esc(verseText(v)));
    $("#compare-picks").innerHTML = '<span class="cx-picks-label">' + esc(U.compare_pick) + "</span>" + chips;
    // With two chosen, the two across the whole chapter (its side-by-side page).
    var two = vs.filter(function (w) { return cmp.picked.indexOf(w.work_id) >= 0; });
    $("#compare-cols").innerHTML = cols + (two.length === 2 && works.length > 1
      ? '<p class="cx-compare-side"><a href="' + esc(DATA.sideBySide + "?a=" + encodeURIComponent(two[0].work_id) + "&b=" + encodeURIComponent(two[1].work_id)) + '">' +
        esc(U.compare_side) + " →</a></p>" : "");
    $("#compare-cols").style.setProperty("--cols", cmp.picked.length);
  }
  (function () {
    var d = $("#compare");
    if (!d) return;
    d.addEventListener("click", function (e) {
      if (e.target === d || e.target.closest("[data-close]")) { if (d.close) d.close(); else d.removeAttribute("open"); return; }
      var p = e.target.closest("[data-pick]");
      if (!p) return;
      var id = p.getAttribute("data-pick"), i = cmp.picked.indexOf(id);
      if (i >= 0) { if (cmp.picked.length > 1) cmp.picked.splice(i, 1); } else if (cmp.picked.length < 3) cmp.picked.push(id);
      renderCompare();
    });
  })();

  function go(v, opts) {
    opts = opts || {};
    var to = Math.max(FIRST, Math.min(LAST, v));
    if (to !== state.verse) { state.open = {}; state.kept = {}; }
    state.verse = to;
    if (!opts.keepToken) state.token = null;
    state.note = null;
    document.querySelectorAll(".cx-verse").forEach(function (el) { el.classList.toggle("cx-on", +el.dataset.v === state.verse); });
    markTokens();
    markBrackets();
    renderPanel();
    // Say where the reader is now, for a screen reader (#announce, polite).
    var said = $("#announce");
    if (said && to !== said.getAttribute("data-v")) {
      var n = works.filter(function (w) { return entriesFor(w, state.verse).length; }).length;
      said.setAttribute("data-v", to);
      said.textContent = n ? fmt(n === 1 ? U.verse_voices_one : U.verse_voices, { ref: REF(state.verse), n: n }) : REF(state.verse);
    }
    // The last verse read, for "Continue reading" (web/logia.js).
    try { localStorage.setItem("logia-last", JSON.stringify({ href: location.pathname + "#v" + state.verse, ref: REF(state.verse) })); }
    catch (err) { /* storage blocked */ }
    var cur = location.hash.match(/^#v(\d+)/);
    // The address names a verse only once the reader has picked one: a
    // chapter opened without one keeps its plain address (for links and Back).
    if ((cur || !opts.initial) && (!cur || +cur[1] !== state.verse)) history.replaceState(null, "", "#v" + state.verse);
    // Moving to another verse while listening reads from there.
    if (listen && listen.on && !listen.moving) listenFrom(state.verse);
  }

  $("#text").addEventListener("click", function (e) {
    var brk = e.target.closest(".cx-brk");
    if (brk) {
      go(+brk.dataset.v); sheet("half");
      keepInView(document.querySelector('.cx-verse[data-v="' + brk.dataset.v + '"]'));
      return;
    }
    var w = e.target.closest(".cx-w"), vs = e.target.closest(".cx-verse");
    if (!vs) return;
    var v = +vs.dataset.v;
    if (w && v === state.verse) {
      var ids = w.dataset.tok.split(" ");
      state.token = ids[ids.length - 1];
      state.tab = "words";
      go(v, { keepToken: true });
    } else go(v);
    sheet("half");
    keepInView(vs);
  });
  $("#text").addEventListener("keydown", function (e) {
    var vs = e.target.closest(".cx-verse");
    if (vs && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); go(+vs.dataset.v); }
  });
  document.querySelector(".cx-levels").addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return;
    if (Prefs) Prefs.set("level", b.dataset.level);   // fires logia:prefs, which re-renders
  });
  document.addEventListener("logia:prefs", function () { state.token = null; renderText(); renderPanel(); });
  document.querySelector(".cx-tabs").addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return;
    state.tab = b.dataset.tab; renderPanel();
    // Kept for the next chapter too, so a reader studying the Greek stays on it.
    try { localStorage.setItem("logia-tab", state.tab); } catch (err) { /* storage blocked */ }
  });
  // On a phone the panel is a sheet over the text: a peek, half the screen
  // or nearly all of it. The handle steps through them; dragging the sheet's
  // head up or down moves one step.
  var PHONE = window.matchMedia("(max-width: 880px)");
  function sheetState() {
    var p = $("#panel");
    return p.classList.contains("cx-min") ? "min" : p.classList.contains("cx-full") ? "full" : "half";
  }
  function sheet(to) {
    var p = $("#panel");
    p.classList.toggle("cx-min", to === "min");
    p.classList.toggle("cx-full", to === "full");
    $("#grab").setAttribute("aria-expanded", to !== "min");
    // The handle says what pressing it will do next (it steps min → half → full → min).
    $("#grab").setAttribute("aria-label", U["sheet_" + to] || $("#grab").getAttribute("aria-label"));
  }
  // Scroll the chosen verse into the space above a half-height sheet.
  // Below the header sits the chapter bar once the title has scrolled away
  // (about 46px), and the half-height sheet covers 44% of the screen.
  function keepInView(el) {
    if (!PHONE.matches || !el) return;
    var top = (parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-h")) || 64) + 46;
    var r = el.getBoundingClientRect(), room = window.innerHeight * 0.56;
    if (r.top < top + 8 || r.bottom > room - 8) {
      var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      window.scrollBy({ top: r.top - top - 16, behavior: reduce ? "auto" : "smooth" });
    }
  }
  // "Skip to the commentary" (the page's second skip link) opens the sheet
  // on a phone and puts focus in it.
  var skipTo = document.querySelector("[data-skip-to]");
  if (skipTo) skipTo.addEventListener("click", function (ev) {
    ev.preventDefault();
    if (PHONE.matches && sheetState() === "min") sheet("half");
    $("#panel").focus();
  });
  // The Filter button stays open or closed as the panel redraws.
  $("#pb").addEventListener("toggle", function (e) {
    if (e.target.classList && e.target.classList.contains("cx-filter-box")) state.filtersOpen = e.target.open;
  }, true);
  // The "how to use this page" line under the title: shown until dismissed once.
  (function () {
    var tip = document.querySelector('[data-tip="reader"]'), x = tip && tip.querySelector("[data-tip-close]");
    if (!tip || !x) return;
    try { if (localStorage.getItem("logia-tip-reader") === "1") { tip.hidden = true; return; } } catch (err) { /* storage blocked */ }
    x.hidden = false;
    // After the first chapter read on this device, the tip folds to one line
    // ("How to read this") that opens it.
    var seen = 0;
    try { seen = +(localStorage.getItem("logia-tip-reader-seen") || 0); localStorage.setItem("logia-tip-reader-seen", seen + 1); } catch (err) { /* storage blocked */ }
    if (seen > 0 && tip.getAttribute("data-tip-open")) {
      var open = document.createElement("button");
      open.type = "button"; open.className = "lg-linkish cx-tip-open";
      open.textContent = tip.getAttribute("data-tip-open");
      tip.hidden = true;
      tip.parentNode.insertBefore(open, tip);
      open.addEventListener("click", function () { tip.hidden = false; open.remove(); });
    }
    x.addEventListener("click", function () {
      tip.hidden = true;
      try { localStorage.setItem("logia-tip-reader", "1"); } catch (err) { /* storage blocked */ }
    });
  })();
  // The slim resting sheet opens when its line is tapped.
  document.querySelector(".cx-ph").addEventListener("click", function (ev) {
    if (PHONE.matches && sheetState() === "min" && !ev.target.closest("button, a")) sheet("half");
  });
  $("#grab").addEventListener("click", function () {
    sheet({ min: "half", half: "full", full: "min" }[sheetState()]);
  });
  (function () {
    var head = document.querySelector(".cx-ph"), y0 = null;
    [head, $("#grab")].forEach(function (el) {
      el.addEventListener("touchstart", function (e) { y0 = e.touches[0].clientY; }, { passive: true });
      el.addEventListener("touchend", function (e) {
        if (y0 === null) return;
        var dy = e.changedTouches[0].clientY - y0; y0 = null;
        if (Math.abs(dy) < 40) return;
        var order = ["min", "half", "full"], i = order.indexOf(sheetState());
        sheet(order[Math.max(0, Math.min(2, i + (dy < 0 ? 1 : -1)))]);
      });
    });
  })();
  if (window.innerWidth <= 880 && !location.hash) $("#panel").classList.add("cx-min");
  // The verse before or after this one, past any the Bible text leaves out (John 5:4).
  function step(d) {
    var i = DATA.verses.indexOf(state.verse) + d;
    if (i >= 0 && i < DATA.verses.length) go(DATA.verses[i]);
  }
  $("#prev").addEventListener("click", function () { step(-1); });
  $("#next").addEventListener("click", function () { step(1); });
  // On a phone, a sideways swipe on the panel's head moves one verse (an
  // up or down drag still moves the sheet).
  (function () {
    var head = document.querySelector(".cx-ph"), x0 = null, y0 = 0;
    if (!head) return;
    head.addEventListener("touchstart", function (e) { if (e.touches.length === 1) { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; } }, { passive: true });
    head.addEventListener("touchend", function (e) {
      if (x0 === null) return;
      var t = e.changedTouches[0], dx = t.clientX - x0, dy = t.clientY - y0;
      x0 = null;
      if (Math.abs(dx) > 60 && Math.abs(dx) > 2 * Math.abs(dy) && !e.target.closest("#rail, .cx-tabs")) step(dx < 0 ? 1 : -1);
    }, { passive: true });
  })();

  // Who comments on which verse: one row per voice, one cell per verse,
  // drawn when the box is first opened. A cell opens that voice on that verse.
  (function () {
    var box = document.getElementById("who-grid"), body = document.getElementById("who-grid-body");
    if (!box || !body) return;
    box.addEventListener("toggle", function () {
      if (!box.open) return;
      var ws = works.slice().sort(function (a, b) { return a.died - b.died; });
      body.style.setProperty("--n", DATA.verses.length);
      body.innerHTML = '<div class="cx-wg-head" aria-hidden="true"><span></span><span class="cx-wg-cells">' + DATA.verses.map(function (v) {
        return "<i>" + (v === 1 || v % 5 === 0 ? v : "") + "</i>";
      }).join("") + "</span><span></span></div>" + ws.map(function (w) {
        var n = 0, cells = DATA.verses.map(function (v) {
          if (!entriesFor(w, v).length) return "<i></i>";
          n++;
          return '<a class="lg-era-' + ERAS.indexOf(w.era) + (v === state.verse ? " cx-wg-cur" : "") + '" href="#v' + v + "-" + w.work_id + '" title="' +
            esc(fmt(U.who_cell, { name: w.short_name || w.author, ref: REF(v) })) + '" aria-label="' + esc(fmt(U.who_cell, { name: w.short_name || w.author, ref: REF(v) })) + '"></a>';
        }).join("");
        return '<div class="cx-wg-row"><span class="cx-wg-name">' + esc(w.short_name || w.author) + '</span><span class="cx-wg-cells">' + cells +
          '</span><span class="cx-wg-n">' + n + "</span></div>";
      }).join("");
    });
  })();

  // Focus: the chapter on its own, without the panel, the gutter or the
  // tip. Picking a verse brings the commentary back.
  (function () {
    var btn = document.getElementById("focus");
    if (!btn) return;
    btn.hidden = false;
    var set = function (on) {
      document.body.classList.toggle("cx-focus", on);
      btn.setAttribute("aria-pressed", on);
      if (on) sheet("min");
      requestAnimationFrame(drawGutter);
    };
    btn.addEventListener("click", function () { set(!document.body.classList.contains("cx-focus")); });
    $("#text").addEventListener("click", function (e) {
      if (document.body.classList.contains("cx-focus") && e.target.closest(".cx-verse")) set(false);
    });
  })();
  // The left and right arrow keys move a verse, when nothing else uses them:
  // not while typing, in a menu, the panel's tabs or the compare dialog.
  document.addEventListener("keydown", function (e) {
    if ((e.key !== "ArrowLeft" && e.key !== "ArrowRight") || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    var el = document.activeElement;
    if (el && (/input|textarea|select/i.test(el.tagName) || el.isContentEditable ||
        el.closest('[role="tablist"], [role="radiogroup"], [role="menu"], dialog, .dropdown, .prefs-menu, .account-pop'))) return;
    if ($("#compare").open) return;
    e.preventDefault();
    step(e.key === "ArrowLeft" ? -1 : 1);
    var on = document.querySelector('.cx-verse[data-v="' + state.verse + '"]');
    if (on) on.scrollIntoView({ block: "nearest" });
  });
  $("#pb").addEventListener("click", function (e) {
    var actButton = e.target.closest("[data-act]");
    if (actButton) { act(actButton); return; }
    if (e.target.closest("[data-compare]")) { openCompare(); return; }
    var pin = e.target.closest("[data-pin]");
    if (pin) {
      var who = pin.getAttribute("data-pin"), at = pinned.indexOf(who);
      if (at >= 0) pinned.splice(at, 1); else pinned.push(who);
      try { localStorage.setItem("logia-pinned", JSON.stringify(pinned)); } catch (err) { /* storage blocked: for this page */ }
      refresh();
      var again = document.querySelector('[data-pin="' + who.replace(/"/g, '\\"') + '"]');
      if (again) again.focus();
      return;
    }
    var toggle = e.target.closest("[data-toggle]");
    if (toggle) {
      var wid = toggle.getAttribute("data-toggle");
      state.open[wid] = !isOpen(wid);
      if (state.open[wid]) {
        markHeard(byId(wid), state.verse); (state.kept = state.kept || {})[wid] = true;
        // The last voice opened, for "Continue: John 3:16 with Calvin" (web/logia.js).
        var ow = byId(wid);
        try { localStorage.setItem("logia-last", JSON.stringify({ href: location.pathname + "#v" + state.verse + "-" + wid, ref: REF(state.verse), voice: ow.short_name || ow.author })); }
        catch (err) { /* storage blocked */ }
      }
      refresh();
      var again = document.querySelector('[data-toggle="' + wid + '"].cx-toggle');
      if (again) again.focus();
      return;
    }
    var jump = e.target.closest("[data-jump-era]");
    if (jump) {
      var head = document.getElementById("era-" + jump.getAttribute("data-jump-era"));
      if (head) head.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      return;
    }
    var preset = e.target.closest("[data-preset]");
    if (preset) {
      state.preset = preset.getAttribute("data-preset");
      try { localStorage.setItem("logia-preset", state.preset); } catch (err) { /* storage blocked */ }
      renderPanel();
      var p2 = document.querySelector('[data-preset="' + state.preset + '"]'); if (p2) p2.focus();
      return;
    }
    if (e.target.closest("[data-unread]")) {
      state.unread = !state.unread; state.kept = {};
      try { localStorage.setItem("logia-unread", state.unread ? "1" : "0"); } catch (err) { /* storage blocked */ }
      renderPanel(); var u = document.querySelector("[data-unread]"); if (u) u.focus(); return; }
    var chip = e.target.closest(".cx-filters .cx-chip:not([data-unread]), [data-show-all]");
    if (chip) {
      if (chip.hasAttribute("data-show-all")) { state.eras = new Set(ERAS); state.kinds = new Set(KINDS); }
      else if (chip.dataset.era) { var era = chip.dataset.era; if (state.eras.has(era)) state.eras.delete(era); else state.eras.add(era); }
      else { var kind = chip.dataset.kind; if (state.kinds.has(kind)) state.kinds.delete(kind); else state.kinds.add(kind); }
      try {
        localStorage.setItem("logia-eras", JSON.stringify(ERAS.filter(function (x) { return !state.eras.has(x); })));
        localStorage.setItem("logia-kinds", JSON.stringify(KINDS.filter(function (x) { return !state.kinds.has(x); })));
      } catch (err) { /* storage blocked: the choice lasts for this page */ }
      renderPanel();
      var again = chip.dataset.era ? document.querySelector('.cx-filters [data-era="' + chip.dataset.era + '"]')
        : chip.dataset.kind ? document.querySelector('.cx-filters [data-kind="' + chip.dataset.kind + '"]') : null;
      if (again) again.focus();
      return;
    }
    var retry = e.target.closest("[data-retry]");
    if (retry) {
      if (retry.getAttribute("data-retry") === "comm") loadComm(); else panelFailed = false;
      refresh(); return;
    }
    var ex = e.target.closest("[data-expand]");
    if (ex) { ex.closest(".cx-card").querySelector(".cx-ex").classList.remove("cx-clamp"); ex.remove(); return; }
    var g = e.target.closest(".cx-g");
    if (g) { state.token = g.dataset.gid; markTokens(); renderPanel(); }
  });
  $("#pb").addEventListener("keydown", function (e) {
    var g = e.target.closest(".cx-g");
    if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); state.token = g.dataset.gid; markTokens(); renderPanel(); }
  });
  $("#rail").addEventListener("click", function (e) {
    var d = e.target.closest(".cx-dot"); if (!d || d.classList.contains("cx-off")) return;
    var ids = [d.dataset.work];
    ids.forEach(function (id) { state.open[id] = true; });
    state.tab = "comm"; renderPanel();
    var card = document.getElementById("c-" + ids[0]);
    if (card) {
      card.scrollIntoView({ behavior: "smooth", block: "start" });
      card.classList.remove("cx-flash"); void card.offsetWidth; card.classList.add("cx-flash");
      // From the keyboard, the voice opened takes the focus, so its name is read next.
      if (e.detail === 0) {
        if (!card.hasAttribute("tabindex")) card.setAttribute("tabindex", "-1");
        card.focus({ preventScroll: true });
      }
    }
  });
  // #v14 opens verse 14; #v14-calvin opens it at Calvin's comment (a shared link).
  var HASH = /^#v(\d+)(?:-([a-z][a-z0-9-]*))?$/;
  function showCard(work) {
    if (!ready(state.verse)) { pendingCard = work; return; }
    if (!isOpen(work)) { state.open[work] = true; renderPanel(); }
    var card = document.getElementById("c-" + work);
    if (!card) return;
    card.scrollIntoView({ block: "start" });
    card.classList.remove("cx-flash"); void card.offsetWidth; card.classList.add("cx-flash");
  }
  window.addEventListener("hashchange", function () {
    var m = location.hash.match(HASH);
    if (!m) return;
    if (+m[1] !== state.verse) { if (!EMPTY) state.tab = "comm"; go(+m[1]); }
    if (m[2]) { sheet("half"); showCard(m[2]); }
    else if (PHONE.matches) keepInView(document.querySelector('.cx-verse[data-v="' + state.verse + '"]'));
  });

  // The chapter's own sections (Salt and light, Jesus and the law...), at the
  // top of the chapter bar's list, so a long chapter can be crossed in a tap.
  function sectionJumps() {
    var list = document.querySelector(".cx-pick-list"), heads = document.querySelectorAll("#text .cx-head");
    if (!list) return;
    list.querySelectorAll(".cx-pick-sec").forEach(function (x) { x.remove(); });
    if (heads.length < 2) return;
    var h = '<li class="cx-pick-sec cx-pick-sec-head" aria-hidden="true">' + esc(U.sections) + "</li>" +
      '<li class="cx-pick-sec"><a href="#top" data-sec="">' + esc(document.querySelector(".cx-passage h1").textContent) + "</a></li>";
    heads.forEach(function (x) { h += '<li class="cx-pick-sec"><a href="#' + x.id + '" data-sec="' + x.id + '">' + esc(x.textContent) + "</a></li>"; });
    list.insertAdjacentHTML("afterbegin", h + '<li class="cx-pick-sec cx-pick-sec-end" aria-hidden="true"></li>');
  }
  document.querySelector(".cx-pick-list") && document.querySelector(".cx-pick-list").addEventListener("click", function (e) {
    var a = e.target.closest("a[data-sec]");
    if (!a) return;
    e.preventDefault();
    var to = a.dataset.sec ? document.getElementById(a.dataset.sec) : document.querySelector(".cx-passage h1");
    var top = to.getBoundingClientRect().top + window.scrollY - (parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--header-h")) || 64) - 56;
    window.scrollTo({ top: top, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    document.querySelector(".cx-pick").open = false;
  });

  // The chapter bar: once the chapter's title has scrolled away, a slim bar
  // under the header with the chapters before and after, a list of the
  // book's chapters, and how far through the text the reader is.
  (function () {
    var bar = $("#cx-bar"), title = document.querySelector(".cx-passage h1"), text = $("#text");
    if (!bar || !title || !window.IntersectionObserver) return;
    new IntersectionObserver(function (es) { bar.hidden = es[0].isIntersecting || es[0].boundingClientRect.top > 0; }).observe(title);
    var tick = false;
    window.addEventListener("scroll", function () {
      if (tick) return;
      tick = true;
      requestAnimationFrame(function () {
        tick = false;
        var r = text.getBoundingClientRect(), span = r.height - window.innerHeight * 0.5;
        var done = span > 0 ? Math.min(1, Math.max(0, -r.top / span)) : 1;
        $("#cx-progress").style.width = (done * 100).toFixed(1) + "%";
      });
    }, { passive: true });
    document.addEventListener("click", function (e) {
      var pick = bar.querySelector(".cx-pick");
      if (pick.open && !pick.contains(e.target)) pick.open = false;
    });
  })();

  if (EMPTY) {
    // ... unless the verse cross-references one the church comments on.
    var hv = location.hash.match(/^#v(\d+)/);
    state.tab = (DATA.related || {})[hv ? hv[1] : DATA.verses[0]] ? "comm" : "notes";
    var commTabButton = $("#tab-comm");
    commTabButton.parentNode.appendChild(commTabButton);
    commTabButton.classList.add("cx-zero");
  }
  var m0 = location.hash.match(HASH);
  // The tab last chosen (logia-tab), unless the address points at a voice's
  // comment, or the chapter has no commentary (set above).
  if (!EMPTY && !(m0 && m0[2])) {
    try { var lastTab = localStorage.getItem("logia-tab"); if (/^(comm|words|notes|xref)$/.test(lastTab || "")) state.tab = lastTab; } catch (err) { /* storage blocked */ }
  }
  // A verse the Open Word Bible leaves out (#v1 on John 8): open at the verse
  // after it, and show the note that stands in its place.
  var gapAsked = m0 && DATA.verses.indexOf(+m0[1]) < 0 && (DATA.verses.filter(function (v) { return v > +m0[1]; })[0] || 0);
  if (gapAsked) state.verse = gapAsked;
  else if (m0) state.verse = Math.max(FIRST, Math.min(LAST, +m0[1]));
  else {
    // With no verse asked for ("Next chapter"), open at the first verse a
    // pinned voice comments on, with its card open, so a commentator can be
    // read on through a book; else at the first verse with commentary.
    var pinnedHere = works.filter(isPinned)[0];
    var firstPinned = pinnedHere && DATA.verses.filter(function (v) { return entriesFor(pinnedHere, v).length; })[0];
    var firstWith = DATA.verses.filter(function (v) { return works.some(function (w) { return entriesFor(w, v).length; }); })[0];
    if (firstPinned) { state.verse = firstPinned; var openPinned = pinnedHere.work_id; }
    else if (firstWith) state.verse = firstWith;
  }
  // This chapter, read: kept for the dot on its chip (web/logia.js).
  try {
    var read = JSON.parse(localStorage.getItem("logia-read") || "[]");
    // Kept in the order last read, so "Recently read" (/saved/) can list them newest first.
    var at = read.indexOf(location.pathname);
    if (at >= 0) read.splice(at, 1);
    read.push(location.pathname);
    localStorage.setItem("logia-read", JSON.stringify(read.slice(-2000)));
  } catch (err) { /* storage blocked */ }
  loadComm();
  renderText(); go(state.verse, { initial: true });
  if (m0 && m0[2]) { sheet("half"); showCard(m0[2]); }
  else if (openPinned) showCard(openPinned);
  // A verse asked for in the address (#v14, from "Continue reading" or a
  // link): on a phone, scroll it into the space above the sheet.
  else if (m0 && PHONE.matches) { sheet("half"); keepInView(document.querySelector('.cx-verse[data-v="' + state.verse + '"]')); }
  if (gapAsked) {
    var gapNote = [].filter.call(document.querySelectorAll(".lg-gap"), function (el) { return +el.dataset.a <= +m0[1] && +m0[1] <= +el.dataset.b; })[0];
    if (gapNote) gapNote.scrollIntoView({ block: "center" });
  }

  // Likes for this chapter (public), and the reader's own likes and saves.
  if (Account && works.length) {
    Account.likeCounts(CHAPTER).then(function (counts) { state.counts = counts || {}; if (state.tab === "comm") refresh(); });
    Account.marks().then(function (m) { if (m) { state.marks = m; if (state.tab === "comm") refresh(); } });
  }
  // Listen: the browser's own speech reads the verse, then each voice the
  // panel shows on it (in its era order, within the eras chosen), then goes
  // on to the next verse until the chapter ends or the reader presses Stop.
  // An excerpt already read for an earlier verse is not read again.
  var listen = { on: false, moving: false, run: 0, said: {} };
  function listenFrom(v) { listen.run++; speechSynthesis.cancel(); listenVerse(v, listen.run); }
  function speakable(text) {
    // Short pieces: some browsers stop an utterance after about 15 seconds.
    var out = [];
    flat(text).replace(/\s+/g, " ").trim().split(/(?<=[.;:!?])\s+/).forEach(function (s) {
      while (s.length > 240) {
        var cut = s.lastIndexOf(", ", 240); if (cut < 80) cut = s.lastIndexOf(" ", 240);
        out.push(s.slice(0, cut + 1)); s = s.slice(cut + 1).trim();
      }
      if (!s) return;
      // "Ver." or "16." alone would be read as a sentence of its own.
      if (out.length && out[out.length - 1].length < 40) out[out.length - 1] += " " + s;
      else out.push(s);
    });
    return out;
  }
  function listenVerse(v, run) {
    if (!COMM) { loadComm(); if (commLoad) commLoad.then(function () { if (run === listen.run) listenVerse(v, run); }); return; }
    if (state.tab !== "comm") { state.tab = "comm"; refresh(); }
    var queue = speakable(REF(v) + ". " + verseText(v)).map(function (t) { return { text: t }; });
    ERAS.forEach(function (era) {
      if (!state.eras.has(era)) return;
      works.filter(function (w) { return w.era === era && state.kinds.has(w.kind); }).forEach(function (w) {
        var es = entriesFor(w, v).filter(function (e) { return !listen.said[w.work_id + ":" + e.start + ":" + e.excerpt.length]; });
        if (!es.length) return;
        queue.push({ text: w.author + ", " + w.title + ".", work: w.work_id });
        es.forEach(function (e) {
          listen.said[w.work_id + ":" + e.start + ":" + e.excerpt.length] = 1;
          speakable(e.excerpt).forEach(function (t) { queue.push({ text: t, work: w.work_id }); });
        });
      });
    });
    var lang = document.documentElement.lang || "en";
    var voice = speechSynthesis.getVoices().filter(function (x) { return x.lang && x.lang.indexOf(lang) === 0; })
      .sort(function (a, b) { return (b.localService ? 1 : 0) - (a.localService ? 1 : 0); })[0];
    var i = 0, card = null;
    var mark = function (work) {
      if (card) card.classList.remove("cx-speaking");
      card = work ? document.getElementById("c-" + work) : null;
      if (!card) return;
      card.classList.add("cx-speaking");
      if (card.classList.contains("cx-shut")) { var tg = card.querySelector("[data-toggle]"); if (tg) tg.click(); card = document.getElementById("c-" + work); card.classList.add("cx-speaking"); }
      card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    };
    var next = function () {
      if (run !== listen.run) return;
      if (i >= queue.length) {
        mark(null);
        var at = DATA.verses.indexOf(v);
        if (at >= 0 && at < DATA.verses.length - 1) {
          listen.moving = true; go(DATA.verses[at + 1]); listen.moving = false;
          keepInView(document.querySelector('.cx-verse[data-v="' + state.verse + '"]'));
          listenVerse(state.verse, run);
        } else listenStop();
        return;
      }
      var item = queue[i++];
      if (item.work !== (card && card.id.slice(2))) mark(item.work);
      var u = new SpeechSynthesisUtterance(item.text);
      u.lang = lang; if (voice) u.voice = voice;
      u.onend = next;
      u.onerror = function (ev) { if (ev.error !== "interrupted" && ev.error !== "canceled") next(); };
      speechSynthesis.speak(u);
    };
    next();
  }
  function listenShow() {
    var b = $("#listen");
    b.setAttribute("aria-pressed", listen.on);
    b.querySelector("span").textContent = listen.on ? U.listen_stop : U.listen;
    document.documentElement.classList.toggle("cx-listening", listen.on);
  }
  function listenStop() {
    listen.on = false; listen.run++; listen.said = {};
    speechSynthesis.cancel();
    document.querySelectorAll(".cx-speaking").forEach(function (el) { el.classList.remove("cx-speaking"); });
    listenShow();
  }
  if ("speechSynthesis" in window && $("#listen")) {
    $("#listen").hidden = false;
    $("#listen").addEventListener("click", function () {
      if (listen.on) { listenStop(); return; }
      listen.on = true; listen.said = {}; listenShow(); listenFrom(state.verse);
    });
    window.addEventListener("pagehide", function () { speechSynthesis.cancel(); });
  }
})();
