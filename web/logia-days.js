// The church's days: a Sunday's page (the preacher's notes) and /readings/.
// Split from web/logia.js; loaded only by the pages that need it
// (JS_PARTS in scripts/build_site.py).
(function () {
  "use strict";
  var esc = function (s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  };
  var fmt = function (s, vals) { return s.replace(/\{(\w+)\}/g, function (_, k) { return vals[k] !== undefined ? vals[k] : ""; }); };

  // A Sunday's page: a box for the preacher's own notes under each reading,
  // kept on this device (logia-sunday-notes: {"<page>#<reading>": text}) and
  // printed in its place with the handout.
  (function () {
    var page = document.querySelector(".lg-sunday-page[data-notes]");
    if (!page) return;
    var all = {};
    try { all = JSON.parse(localStorage.getItem("logia-sunday-notes") || "{}"); } catch (e) { return; }
    page.querySelectorAll("section.lg-voice[id]").forEach(function (sec) {
      var key = location.pathname + "#" + sec.id, id = "note-" + sec.id, h2 = sec.querySelector("h2");
      var box = document.createElement("div");
      box.className = "lg-sn";
      box.innerHTML = '<label for="' + id + '">' + esc(page.getAttribute("data-notes")) + '</label><textarea id="' + id + '" rows="3"></textarea>' +
        '<p class="lg-quiet">' + esc(page.getAttribute("data-notes-hint")) + '</p><div class="lg-sn-print"></div>';
      var area = box.querySelector("textarea"), print = box.querySelector(".lg-sn-print");
      area.value = all[key] || ""; print.textContent = area.value;
      box.classList.toggle("lg-sn-has", !!area.value.trim());
      // The day's and the reading's names, for the Saved page (web/study.js).
      var nameIt = function () {
        var names = {};
        try { names = JSON.parse(localStorage.getItem("logia-sunday-labels") || "{}"); } catch (e) { /* storage blocked */ }
        names[location.pathname] = page.getAttribute("data-day") || document.title;
        names[key] = (h2 && h2.querySelector("a") ? h2.querySelector("a") : h2 || sec).textContent.trim();
        try { localStorage.setItem("logia-sunday-labels", JSON.stringify(names)); } catch (e) { /* storage blocked */ }
      };
      if (area.value) nameIt();
      area.addEventListener("input", function () {
        var now = {};
        try { now = JSON.parse(localStorage.getItem("logia-sunday-notes") || "{}"); } catch (e) { /* storage blocked */ }
        if (area.value.trim()) now[key] = area.value; else delete now[key];
        try { localStorage.setItem("logia-sunday-notes", JSON.stringify(now)); } catch (e) { /* storage blocked */ }
        nameIt();
        print.textContent = area.value;
        box.classList.toggle("lg-sn-has", !!area.value.trim());
      });
      var after = sec.querySelector(".lg-reading-text, .lg-reading-fold") || h2;
      after.insertAdjacentElement("afterend", box);
    });
  })();

  // /readings/: each day's next date, the next of them named first, and a
  // calendar to show only its readings (kept as logia-calendar). A day the
  // chosen calendar gives no reading for is faded.
  var readings = document.querySelectorAll(".lg-reading[data-dates]");
  if (readings.length) {
    var today = new Date(); today.setHours(0, 0, 0, 0);
    var lang = document.documentElement.lang || undefined, soonest = null;
    readings.forEach(function (li) {
      var next = li.getAttribute("data-dates").split(" ").map(function (d) { var p = d.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); })
        .filter(function (d) { return d >= today; })[0];
      if (!next) return;
      var label = li.querySelector(".lg-reading-date");
      try { label.textContent = next.toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long", year: "numeric" }); label.hidden = false; }
      catch (e) { /* no date formatting */ }
      if (!soonest || next < soonest.date) soonest = { li: li, date: next, text: label.textContent };
    });
    var nextBox = document.querySelector(".lg-reading-next");
    if (soonest && nextBox) {
      var a = soonest.li.querySelector("a");
      nextBox.innerHTML = fmt(esc(nextBox.getAttribute("data-next")), { name: '<a href="' + esc(a.getAttribute("href")) + '">' + esc(a.querySelector("b").textContent) + "</a>", date: esc(soonest.text) });
      nextBox.hidden = false;
      soonest.li.classList.add("lg-reading-soon");
    }
    var calPick = document.querySelector(".lg-cal-pick");
    var setCal = function (cal) {
      calPick.querySelectorAll("[data-cal]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-cal") === cal); });
      readings.forEach(function (li) {
        var has = !cal || li.getAttribute("data-cals").split(" ").indexOf(cal) >= 0;
        li.classList.toggle("lg-reading-off", !has);
        li.querySelectorAll("[data-cal]").forEach(function (x) { x.hidden = !!cal && x.getAttribute("data-cal") !== cal; });
      });
      try { localStorage.setItem("logia-calendar", cal); } catch (e) { /* storage blocked */ }
    };
    if (calPick) {
      calPick.addEventListener("click", function (e) { var b = e.target.closest("[data-cal]"); if (b) setCal(b.getAttribute("data-cal")); });
      var savedCal = ""; try { savedCal = localStorage.getItem("logia-calendar") || ""; } catch (e) { /* storage blocked */ }
      if (savedCal && calPick.querySelector('[data-cal="' + savedCal + '"]')) setCal(savedCal);
    }
  }
})();
