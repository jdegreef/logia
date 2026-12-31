// "More ways to read this verse" on a verse page: weave a catena, move
// through the centuries, write first, show it large, pass the phone, print a
// one-page sheet. web/logia.js fetches this file (and logia-do.css) when one
// is chosen, or when the address carries a woven catena (#weave=…). Its words
// (window.LG_DO) are put before it by scripts/build_site.py, from the catalog.
// Every sentence shown is copied from the page as it is printed there; what a
// reader writes stays in this browser.
(function () {
  "use strict";
  var T = window.LG_DO || {};
  var bar = document.querySelector(".lg-dobar"), ref = bar.getAttribute("data-ref");
  var voices = [].slice.call(document.querySelectorAll("#voices section.lg-voice"));
  var article = document.querySelector("article.lg-verse"), voicesBlock = document.getElementById("voices");
  var verseEl = document.querySelector(".lg-vtext p"), verse = verseEl ? verseEl.textContent.trim() : "";
  var fmt = function (s, o) { return String(s || "").replace(/\{(\w+)\}/g, function (_m, k) { return o[k] != null ? o[k] : ""; }); };
  function el(tag, cls, text) {
    var x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text != null) x.textContent = text;
    return x;
  }
  function button(text, cls, act) {
    var b = el("button", cls || "button ghost", text);
    b.type = "button";
    b.addEventListener("click", act);
    return b;
  }

  // Who speaks: the name, the dates and each excerpt printed whole here.
  var people = voices.map(function (sec) {
    var name = sec.querySelector("h3 a"), meta = sec.querySelector(".lg-vmeta");
    var dates = meta ? meta.textContent.split(" · ")[0].trim() : "", years = dates.match(/\d{3,4}/g) || [];
    return { sec: sec, id: sec.id, name: name ? name.textContent.trim() : sec.id, dates: dates, era: sec.getAttribute("data-era"),
      died: years.length ? +years[years.length - 1] : null };
  });

  // An excerpt's text as sentences. A mark that does not end one (St. Paul,
  // ver. 3, i. 14) is stepped over; a paragraph always ends one.
  var NOT_END = /(?:\b(?:St|Mr|Dr|Rev|vers?|ch|chap|cf|comp|viz|Ps|Gen|Matt?|Rom|Cor|Heb|Isa|i|v|x|l|c|[ivxlc]{2,6})|\b[A-Z]|\b\d+)\.["”’)]*$/;
  function sentences(art) {
    var out = [];
    art.querySelectorAll(".lg-text p").forEach(function (p) {
      var text = p.textContent.replace(/\s+/g, " ").trim(), from = 0, re = /[.?!]["”’)]*\s+(?=["“‘(]?[A-Z])/g, m;
      while ((m = re.exec(text))) {
        var piece = text.slice(from, m.index + m[0].length).trim();
        if (NOT_END.test(piece)) continue;
        out.push(piece);
        from = m.index + m[0].length;
      }
      if (from < text.length) out.push(text.slice(from).trim());
    });
    return out.filter(function (x) { return x.split(" ").length > 2; });
  }
  // A short check of a sentence, carried in a link, so that a text corrected
  // since never shows another sentence than the one chosen.
  function mark(s) {
    var h = 5381;
    for (var i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
    return h.toString(36).slice(-4);
  }

  // The panel the weave, the centuries and Write first open in.
  var panel = el("section", "lg-do-panel"), now = "";
  panel.tabIndex = -1;
  bar.after(panel);
  panel.hidden = true;
  function open(kind, title) {
    shut();
    now = kind;
    panel.textContent = "";
    var h = el("h2", "", title);
    h.id = "do-h";
    panel.setAttribute("aria-labelledby", "do-h");
    panel.append(h, button(T.close, "button ghost lg-do-close", function () { shut(); bar.querySelector("summary").focus(); }));
    panel.hidden = false;
  }
  function shut() {
    if (now === "centuries") people.forEach(function (p) { p.sec.classList.remove("lg-do-later"); });
    if (now === "write") voicesBlock.hidden = false;
    var glance = document.querySelector(".lg-glance");
    if (glance) glance.hidden = false;
    panel.hidden = true;
    now = "";
  }
  function say(where, text) { where.textContent = text; }
  function copy(text, status) {
    var byHand = function () { say(status, T.weave_by_hand + " " + text); };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () { say(status, T.weave_copied); }, byHand);
    else byHand();
  }

  // --- Weave a catena ---------------------------------------------------------
  var held = {};
  function sentencesOf(id) {
    if (!held[id]) {
      var art = document.getElementById(id);
      held[id] = art ? sentences(art) : [];
    }
    return held[id];
  }
  function weave(chosen, note, shared) {
    open("weave", fmt(T.weave_title, { ref: ref }));
    if (shared) panel.append(el("p", "lg-quiet", T.weave_shared));
    panel.append(el("p", "lg-quiet", T.weave_how));
    var out = el("div", "lg-do-woven"), tools = el("p", "lg-do-tools"), status = el("p", "lg-quiet", note || "");
    status.setAttribute("role", "status");
    var asText = function () {
      return ref + "\n" + verse + "\n\n" + chosen.map(function (x) { return x.text + "\n" + x.p.name + " (" + x.p.dates + ")"; }).join("\n\n") +
        "\n\n" + fmt(T.weave_from, { ref: ref }) + ": " + link();
    };
    var link = function () {
      return location.origin + location.pathname + "#weave=" + chosen.map(function (x) { return encodeURIComponent(x.id) + "~" + x.n + "~" + mark(x.text); }).join(",");
    };
    var picks = el("div", "lg-do-picks");
    var draw = function () {
      out.textContent = "";
      if (!chosen.length) out.append(el("p", "lg-quiet", T.weave_empty));
      chosen.forEach(function (x, i) {
        var f = el("figure", "lg-era-" + x.p.era), q = el("blockquote", "", x.text), c = el("figcaption", "", x.p.name + " ");
        c.append(el("span", "", x.p.dates));
        if (i) c.append(button("↑", "lg-do-mini", function () { chosen.splice(i - 1, 0, chosen.splice(i, 1)[0]); draw(); }));
        if (i) c.lastChild.setAttribute("aria-label", T.weave_up + ": " + x.p.name);
        c.append(button("×", "lg-do-mini", function () { chosen.splice(i, 1); draw(); }));
        c.lastChild.setAttribute("aria-label", T.weave_remove + ": " + x.p.name);
        f.append(q, c);
        out.append(f);
      });
      tools.hidden = !chosen.length;
      picks.querySelectorAll("button[data-k]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(chosen.some(function (x) { return x.id + "~" + x.n === b.getAttribute("data-k"); })));
      });
    };
    tools.append(button(T.weave_link, "button", function () { copy(link(), status); }), button(T.weave_copy, "", function () { copy(asText(), status); }),
      button(T.weave_print, "", function () {
        printOnly(chosen.map(function (x) { return { text: x.text, who: x.p.name + " (" + x.p.dates + ")" }; }));
      }),
      button(T.weave_clear, "", function () { chosen = []; say(status, ""); draw(); }));
    people.forEach(function (p) {
      var arts = [].slice.call(p.sec.querySelectorAll("article.lg-excerpt[id]"));
      if (!arts.length) return;
      var d = el("details", "lg-era-" + p.era), s = el("summary", "", p.name + " ");
      s.append(el("span", "", p.dates));
      d.append(s);
      // A voice's sentences are laid out when it is opened: some speak at length.
      d.addEventListener("toggle", function () {
        if (!d.open || d.children.length > 1) return;
        var box = el("div", "lg-do-sentences");
        arts.forEach(function (art) {
          sentencesOf(art.id).forEach(function (text, n) {
            var b = button(text, "", function () {
              var at = chosen.findIndex(function (x) { return x.id === art.id && x.n === n; });
              if (at >= 0) chosen.splice(at, 1); else chosen.push({ id: art.id, n: n, text: text, p: p });
              draw();
            });
            b.setAttribute("data-k", art.id + "~" + n);
            box.append(b);
          });
        });
        d.append(box);
        draw();
      });
      picks.append(d);
    });
    panel.append(out, tools, status, picks);
    draw();
  }
  function fromAddress() {
    var m = location.hash.match(/^#weave=(.+)$/);
    if (!m) return false;
    var chosen = [], missed = 0;
    m[1].split(",").slice(0, 60).forEach(function (part) {
      var x = part.split("~"), id = "";
      try { id = decodeURIComponent(x[0]); } catch (e) { /* a broken link */ }
      var art = id && document.getElementById(id), sec = art && art.closest("section.lg-voice");
      var p = people.filter(function (y) { return y.sec === sec; })[0], text = p && sentencesOf(id)[+x[1]];
      if (text && mark(text) === x[2]) chosen.push({ id: id, n: +x[1], text: text, p: p });
      else missed++;
    });
    weave(chosen, missed ? fmt(T.weave_missing, { n: missed }) : "", true);
    return true;
  }

  // --- Move through the centuries -----------------------------------------------
  function centuries() {
    open("centuries", bar.querySelector('[data-do="centuries"] b').textContent);
    var known = people.filter(function (p) { return p.died; });
    var years = known.map(function (p) { return p.died; }), lo = Math.floor(Math.min.apply(null, years) / 50) * 50, hi = Math.ceil(Math.max.apply(null, years) / 50) * 50;
    var label = el("label", "lg-do-year", T.cent_label + " "), at = el("b", "", hi), range = el("input");
    range.type = "range"; range.min = lo; range.max = hi; range.step = 10; range.value = hi;
    label.append(at, range);
    var line = el("ol", "lg-do-line"), status = el("p", "");
    status.setAttribute("role", "status");
    known.forEach(function (p) {
      var li = el("li", "lg-era-" + p.era), a = el("a", "", p.name);
      a.href = "#" + p.id;
      li.append(a, el("span", "", " " + p.dates));
      line.append(li);
    });
    var draw = function () {
      var y = +range.value, n = 0;
      at.textContent = y;
      known.forEach(function (p, i) {
        var on = p.died <= y;
        if (on) n++;
        p.sec.classList.toggle("lg-do-later", !on);
        line.children[i].classList.toggle("lg-do-notyet", !on);
      });
      say(status, fmt(T.cent_say, { year: y, n: n, all: known.length }));
    };
    range.addEventListener("input", draw);
    panel.append(label, status, line, button(T.cent_all, "", function () { range.value = hi; draw(); }));
    draw();
  }

  // --- Write first ------------------------------------------------------------------
  function write() {
    open("write", T.write_title);
    var key = "logia-first:" + location.pathname, box = el("textarea"), label = el("label", "", fmt(T.write_label, { ref: ref }));
    box.id = "do-write"; box.rows = 6; label.htmlFor = "do-write";
    try { box.value = localStorage.getItem(key) || ""; } catch (e) { /* storage blocked */ }
    box.addEventListener("input", function () {
      try { if (box.value) localStorage.setItem(key, box.value); else localStorage.removeItem(key); } catch (e) { /* storage blocked */ }
    });
    voicesBlock.hidden = true;
    var glance = document.querySelector(".lg-glance");
    if (glance) glance.hidden = true;
    var hidden = el("p", "", T.write_hidden);
    var show = button(T.write_show, "button", function () {
      voicesBlock.hidden = false;
      if (glance) glance.hidden = false;
      hidden.remove(); show.remove();
      voicesBlock.scrollIntoView();
      voicesBlock.focus({ preventScroll: true });
    });
    panel.append(label, box, el("p", "lg-quiet", T.write_kept), hidden, show);
    box.focus();
  }

  // --- Show it large, and Pass the phone -----------------------------------------------
  // What each voice opens with: its first sentences here, up to about sixty
  // words, past any that only repeat the verse it is on.
  function opening(p) {
    var art = p.sec.querySelector("article.lg-excerpt[id]"), text = "";
    if (!art) return "";
    var all = sentencesOf(art.id), from = 0;
    while (from < all.length - 1 && /^(?:\[?\d+[.\]]*\s*)?(?:Vers?\.|Verse|["“‘])/.test(all[from])) from++;
    all.slice(from).some(function (s) {
      if (text && (text + " " + s).split(" ").length > 60) return true;
      text += (text ? " " : "") + s;
      return text.split(" ").length > 25;
    });
    return text.split(" ").length > 110 ? text.split(" ").slice(0, 100).join(" ") + "…" : text;
  }
  function full(slides) {
    var d = el("dialog", "lg-do-full"), i = 0, body = el("div", "lg-do-slide"), step = el("span", "");
    d.setAttribute("aria-label", ref);
    body.setAttribute("aria-live", "polite");
    var prev = button(T.prev, "", function () { go(i - 1); }), next = button(T.next, "button", function () { go(i + 1); });
    var go = function (to) {
      if (to < 0 || to >= slides.length) return;
      i = to;
      var s = slides[i];
      body.textContent = "";
      body.className = "lg-do-slide" + (s.era != null ? " lg-era-" + s.era : "") + (s.text.length > 260 ? " lg-do-long" : "");
      if (s.note) body.append(el("p", "lg-do-note", s.note));
      if (s.text) body.append(el("blockquote", "", s.text));
      if (s.who) body.append(el("p", "lg-do-who", s.who));
      step.textContent = fmt(T.pass_step, { i: i + 1, n: slides.length });
      prev.disabled = !i;
      next.disabled = i === slides.length - 1;
    };
    var foot = el("p", "lg-do-foot");
    foot.append(prev, step, next, button(T.close, "", function () { d.close(); }));
    d.append(body, foot);
    d.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight" || e.key === "PageDown") go(i + 1);
      else if (e.key === "ArrowLeft" || e.key === "PageUp") go(i - 1);
      else return;
      e.preventDefault();
    });
    d.addEventListener("close", function () {
      if (document.fullscreenElement) document.exitFullscreen();
      d.remove();
    });
    document.body.append(d);
    d.showModal();
    if (d.requestFullscreen) d.requestFullscreen().catch(function () { /* the dialog fills the window */ });
    go(0);
    next.focus();
  }
  function slides(note) {
    return people.map(function (p) { return { text: opening(p), who: p.name + ", " + p.dates, era: p.era, note: note }; }).filter(function (x) { return x.text; });
  }
  function large() { full([{ text: verse, who: ref }].concat(slides())); }
  function pass() {
    full([{ text: verse, who: ref, note: T.pass_start }].concat(slides(T.pass_turn), [{ text: "", who: ref, note: T.pass_end }]));
  }

  // --- Print a one-page sheet --------------------------------------------------------------
  function printOnly(quotes) {
    var s = el("div", "lg-do-print"), img = el("img");
    img.src = bar.getAttribute("data-seal"); img.alt = "";
    s.append(img, el("p", "lg-do-print-verse", verse), el("p", "lg-do-print-ref", ref));
    quotes.forEach(function (q) {
      var f = el("figure");
      f.append(el("blockquote", "", q.text), el("figcaption", "", q.who));
      s.append(f);
    });
    s.append(el("p", "lg-do-print-foot", T.sheet_from));
    document.body.append(s);
    document.documentElement.classList.add("lg-do-printing");
    var done = function () {
      document.documentElement.classList.remove("lg-do-printing");
      s.remove();
      window.removeEventListener("afterprint", done);
    };
    window.addEventListener("afterprint", done);
    var go = function () { window.print(); };
    if (img.complete) go(); else { img.onload = go; img.onerror = go; }
  }
  function sheet() {
    // Up to three, as far apart in time as the page has.
    var all = slides(), n = Math.min(3, all.length), picked = [];
    for (var k = 0; k < n; k++) picked.push(all[n === 1 ? 0 : Math.round(k * (all.length - 1) / (n - 1))]);
    printOnly(picked);
  }

  var TOOLS = { weave: function () { weave([], "", false); }, centuries: centuries, write: write, large: large, pass: pass, sheet: sheet };
  window.LogiaDo = function (kind) {
    if (kind === "shared") { if (fromAddress()) panel.scrollIntoView(); return; }
    TOOLS[kind]();
    if (now) {
      panel.scrollIntoView({ block: "nearest" });
      if (now !== "write") panel.focus({ preventScroll: true });
    }
  };
  if (article) window.addEventListener("hashchange", function () { window.LogiaDo("shared"); });
})();
