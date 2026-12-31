// The commentators: a commentator's page (tabs, chapters) and the
// commentators page with its timeline.
// Split from web/logia.js; loaded only by the pages that need it
// (JS_PARTS in scripts/build_site.py).
(function () {
  "use strict";
  // What a control did, said to a screen reader (as in web/logia.js).
  var say = function (text) {
    var el = document.getElementById("lg-say");
    if (!el) {
      el = document.createElement("p");
      el.id = "lg-say"; el.className = "sr-only"; el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.textContent = "";
    setTimeout(function () { el.textContent = text; }, 60);
  };

  // A commentator's page: "By verse" and "By homily" as tabs (both show,
  // one after the other, without script), and a box that goes to a verse
  // ("3:16", "Romans 5:8"): it opens the chapter and marks the row.
  document.querySelectorAll(".lg-tabs").forEach(function (bar) {
    var tabs = [].slice.call(bar.querySelectorAll("[role=tab]"));
    var show = function (tab) {
      tabs.forEach(function (x) {
        var on = x === tab;
        x.setAttribute("aria-selected", on ? "true" : "false");
        x.tabIndex = on ? 0 : -1;
        document.getElementById(x.getAttribute("aria-controls")).hidden = !on;
      });
    };
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { show(tab); });
      tab.addEventListener("keydown", function (ev) {
        var d = ev.key === "ArrowRight" ? 1 : ev.key === "ArrowLeft" ? -1 : 0;
        if (!d) return;
        var next = tabs[(i + d + tabs.length) % tabs.length];
        show(next); next.focus();
      });
    });
    bar.hidden = false;
    bar.parentNode.classList.add("lg-tabbed");
    show(tabs.filter(function (x) { return x.getAttribute("aria-selected") === "true"; })[0] || tabs[0]);
  });
  // The commentators page: book chips, era buttons (in the bar over the
  // cards and on the timeline's bands) and a name box that narrow the cards
  // together, dim the other lives on the timeline, and put the chosen book
  // first on each card, with a quotation from that book.
  document.querySelectorAll(".lg-cmtcards").forEach(function (section) {
    var pick = document.querySelector(".lg-pick"), bar = section.querySelector(".lg-findbar");
    var cards = [].slice.call(section.querySelectorAll("li.lg-cmt"));
    var rows = [].slice.call(document.querySelectorAll(".lg-tl-row[data-author]"));
    var chips = pick ? [].slice.call(pick.querySelectorAll("button[data-book]")) : [];
    var eraButtons = [].slice.call(document.querySelectorAll(".lg-findbar-eras button, .lg-tl-era[data-era]"));
    var input = bar && bar.querySelector("input"), select = bar && bar.querySelector("select");
    var count = bar && bar.querySelector(".lg-findbar-count"), reset = bar && bar.querySelector(".lg-findbar-reset");
    var none = section.querySelector(".lg-findnone");
    var state = { book: "", era: "", q: "" };
    var fold = function (s) { return s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); };
    // Each card's coverage rows in their first order, to put back.
    cards.forEach(function (li) {
      li._covs = [].slice.call(li.querySelectorAll(".lg-cov")).map(function (c) { return [c, c.parentNode, c.nextSibling]; });
    });
    var bookFirst = function (li) {
      li._covs.slice().reverse().forEach(function (x) { x[1].insertBefore(x[0], x[2] && x[2].parentNode === x[1] ? x[2] : null); });
      li._covs.forEach(function (x) { x[0].classList.remove("lg-cov-on"); });
      var lead = li.querySelector('.lg-pq[data-book="' + state.book + '"]');
      [].forEach.call(li.querySelectorAll(".lg-pq"), function (q) {
        q.hidden = state.book && lead ? q !== lead : q.getAttribute("data-book") !== "";
      });
      if (!state.book) return;
      var row = li.querySelector('.lg-cov[data-book="' + state.book + '"]'), list = li.querySelector(".lg-covs");
      if (row && list) { list.insertBefore(row, list.firstChild); row.classList.add("lg-cov-on"); }
    };
    var apply = function () {
      var shown = {}, n = 0, q = fold(state.q.trim());
      cards.forEach(function (li) {
        var on = (!state.book || li.getAttribute("data-books").split(" ").indexOf(state.book) >= 0) &&
          (state.era === "" || li.getAttribute("data-era") === state.era) &&
          (!q || fold(li.getAttribute("data-names")).indexOf(q) >= 0);
        li.hidden = !on;
        if (on) { shown[li.getAttribute("data-author")] = true; n++; }
        bookFirst(li);
      });
      rows.forEach(function (row) { row.classList.toggle("lg-tl-dim", !shown[row.getAttribute("data-author")]); });
      chips.forEach(function (x) { x.setAttribute("aria-pressed", String(x.getAttribute("data-book") === state.book)); });
      eraButtons.forEach(function (x) { x.setAttribute("aria-pressed", String(x.getAttribute("data-era") === state.era)); });
      if (select) select.value = state.book;
      var any = state.book || state.era !== "" || q;
      if (count) count.textContent = any ? count.getAttribute("data-of").replace("{n}", n).replace("{total}", cards.length) : "";
      if (reset) reset.hidden = !any;
      if (none) none.hidden = n > 0;
    };
    chips.forEach(function (chip) {
      chip.addEventListener("click", function () { state.book = chip.getAttribute("data-book"); apply(); });
    });
    eraButtons.forEach(function (b) {
      if (b.tagName === "A") b.setAttribute("role", "button");
      b.addEventListener("click", function (ev) {
        ev.preventDefault();
        var era = b.getAttribute("data-era");
        state.era = state.era === era ? "" : era;
        apply();
        if (b.tagName === "A" && state.era !== "") section.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
    if (input) input.addEventListener("input", function () { state.q = input.value; apply(); });
    if (select) select.addEventListener("change", function () { state.book = select.value; apply(); });
    if (reset) reset.addEventListener("click", function () {
      state = { book: "", era: "", q: "" }; if (input) input.value = ""; apply();
    });
    if (pick) pick.hidden = false;
    if (bar) bar.hidden = false;
    // On a phone each card shows its name and a line; a tap opens the rest.
    section.classList.add("lg-compact");
    cards.forEach(function (li) {
      var more = li.querySelector(".lg-card-more");
      if (!more) return;
      more.hidden = false;
      more.addEventListener("click", function () {
        var open = li.classList.toggle("lg-open");
        more.setAttribute("aria-expanded", String(open));
      });
    });
    // A link to an era's first card opens it and shows it.
    var openFromHash = function () {
      var li = location.hash && document.getElementById(location.hash.slice(1));
      if (li && li.classList.contains("lg-cmt")) {
        li.classList.add("lg-open");
        var m = li.querySelector(".lg-card-more"); if (m) m.setAttribute("aria-expanded", "true");
      }
    };
    window.addEventListener("hashchange", openFromHash); openFromHash();
  });

  // The timeline: on a page with an era strip, the chart waits behind a
  // button on a phone; and pointing at a life shows who else was alive then.
  document.querySelectorAll(".lg-tl").forEach(function (fig) {
    var toggle = fig.querySelector(".lg-tl-toggle");
    if (toggle) {
      var showText = toggle.textContent, hideText = fig.getAttribute("data-hide") || showText;
      fig.classList.add("lg-tl-folded");
      toggle.hidden = false;
      toggle.addEventListener("click", function () {
        var folded = fig.classList.toggle("lg-tl-folded");
        toggle.setAttribute("aria-expanded", String(!folded));
        toggle.textContent = folded ? showText : hideText;
      });
    }
    var rows = [].slice.call(fig.querySelectorAll(".lg-tl-row[data-born]"));
    var span = fig.querySelector(".lg-tl-span"), say = fig.querySelector(".lg-tl-alive");
    var wide = window.matchMedia("(min-width: 601px)");
    if (!span || !say || !rows.length) return;
    var clear = function () {
      span.hidden = true; say.textContent = "";
      rows.forEach(function (r) { r.classList.remove("lg-tl-far"); });
    };
    var point = function (row) {
      if (!wide.matches) return;
      var b = +row.getAttribute("data-born"), d = +row.getAttribute("data-died"), names = [];
      var life = row.querySelector(".lg-tl-life");
      rows.forEach(function (r) {
        var on = r === row || (+r.getAttribute("data-born") < d && +r.getAttribute("data-died") > b);
        r.classList.toggle("lg-tl-far", !on);
        if (on && r !== row) names.push(r.querySelector(".lg-tl-name b").textContent);
      });
      span.style.setProperty("--l", life.style.getPropertyValue("--l"));
      span.style.setProperty("--w", life.style.getPropertyValue("--w"));
      span.hidden = false;
      var name = row.querySelector(".lg-tl-name b").textContent;
      say.textContent = names.length
        ? fig.getAttribute("data-alive").replace("{name}", name).replace("{names}", names.join(", "))
        : fig.getAttribute("data-alive-none").replace("{name}", name);
    };
    rows.forEach(function (row) {
      var life = row.querySelector(".lg-tl-life");
      life.addEventListener("mouseenter", function () { point(row); });
      life.addEventListener("focus", function () { point(row); });
      life.addEventListener("mouseleave", clear);
      life.addEventListener("blur", clear);
    });
  });
  // A long verse-by-verse list keeps each closed chapter's rows in a file
  // of its own (excerpt_list in scripts/build_site.py, data-src): fetched
  // the first time the chapter opens, however it is opened.

  // A commentator's chapters: a switch that opens or closes them all, the map
  // of chapters marking those open, and "next chapter" closing the one left.
  document.querySelectorAll(".lg-ch-all").forEach(function (btn) {
    var root = btn.closest("[role=tabpanel]") || btn.closest(".lg-block") || document;
    var chs = [].slice.call(root.querySelectorAll("details.lg-ch"));
    var cells = {};
    [].forEach.call(root.querySelectorAll(".lg-chnav-cells a"), function (a) { cells[a.getAttribute("href").slice(1)] = a; });
    var sync = function () {
      var open = 0;
      chs.forEach(function (d) { if (d.open) open++; if (cells[d.id]) cells[d.id].classList.toggle("lg-on", d.open); });
      var all = open === chs.length;
      btn.textContent = btn.getAttribute(all ? "data-close" : "data-open");
      btn.setAttribute("aria-pressed", String(all));
    };
    chs.forEach(function (d) { d.addEventListener("toggle", sync); });
    btn.addEventListener("click", function () {
      var all = chs.every(function (d) { return d.open; });
      if (!all) chs.forEach(unfold);
      chs.forEach(function (d) { d.open = !all; });
    });
    // The steps to the chapters either side close this one and open that,
    // those fetched with a chapter as well as those in the page.
    root.addEventListener("click", function (e) {
      var a = e.target.closest(".lg-ch-steps a");
      if (!a) return;
      var d = a.closest("details"), next = document.getElementById(a.getAttribute("href").split("#")[1]);
      if (d) d.open = false;
      if (next) next.open = true;
    });
    btn.hidden = false;
    sync();
  });

  // Follow a commentator: the ids are kept on this device (logia-follow),
  // and the home page shows a line of each one's a day.
  document.querySelectorAll("[data-follow]").forEach(function (b) {
    var id = b.getAttribute("data-follow"), ids = [];
    var read = function () { try { ids = JSON.parse(localStorage.getItem("logia-follow") || "[]"); } catch (e) { ids = []; } };
    var draw = function () {
      var on = ids.indexOf(id) >= 0;
      b.setAttribute("aria-pressed", String(on));
      b.textContent = b.getAttribute(on ? "data-on" : "data-off");
    };
    read(); draw();
    b.hidden = false;
    b.addEventListener("click", function () {
      read();
      var at = ids.indexOf(id);
      if (at >= 0) ids.splice(at, 1); else ids.push(id);
      try { localStorage.setItem("logia-follow", JSON.stringify(ids)); } catch (e) { return; }
      draw();
    });
  });
})();
