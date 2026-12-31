// Home: the church year's banner, the book cards, Continue reading and the
// verse of the day.
// Split from web/logia.js; loaded only by the pages that need it
// (JS_PARTS in scripts/build_site.py).
(function () {
  "use strict";
  var esc = function (s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  };
  var fmt = function (s, vals) { return s.replace(/\{(\w+)\}/g, function (_, k) { return vals[k] !== undefined ? vals[k] : ""; }); };

  // Home: the church year's banner. Each .lg-season-banner[data-season] (never <html data-season>, the season logia.js sets) lists the spans
  // ("YYYY-MM-DD:YYYY-MM-DD", the last date the day itself) it shows in; of
  // those that hold today, the one whose day comes soonest is shown.
  (function () {
    var now = new Date(), best = null, bestDay = "";
    var today = now.getFullYear() + "-" + ("0" + (now.getMonth() + 1)).slice(-2) + "-" + ("0" + now.getDate()).slice(-2);
    document.querySelectorAll(".lg-season-banner[data-season]").forEach(function (el) {
      el.hidden = true;
      el.getAttribute("data-season").split(",").forEach(function (span) {
        var ab = span.split(":");
        if (today >= ab[0] && today <= ab[1] && (!best || ab[1] < bestDay)) { best = el; bestDay = ab[1]; }
      });
    });
    if (best) best.hidden = false;
    // Before Christmas, the Advent candles: one for each Sunday that has come.
    var wreath = best && best.querySelector("[data-advent]");
    if (wreath) {
      // The Christmas banner's day is Christmas; a Sunday's names it.
      var xmas = (wreath.getAttribute("data-xmas") || bestDay).split("-"), d = new Date(+xmas[0], +xmas[1] - 1, +xmas[2]);
      d.setDate(d.getDate() - (d.getDay() || 7) - 21);
      var lit = 0, html = "";
      for (var k = 0; k < 4; k++) {
        var s = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 7 * k);
        var on = s <= now;
        if (on) lit = k + 1;
        html += '<i class="' + (k === 2 ? "lg-rose " : "") + (on ? "lg-lit" : "") + '"></i>';
      }
      if (lit) {
        wreath.innerHTML = '<span class="lg-candles" aria-hidden="true">' + html + '</span>' +
          '<span class="lg-advent-week">' + wreath.getAttribute("data-advent").replace("{n}", lit) + '</span>';
        wreath.hidden = false;
      }
    }
  })();

  // Home: on each book's card, the chapters read on this device
  // (logia-read) ticked on its line, and a link on to the last one read.
  (function () {
    var cards = document.querySelectorAll(".lg-bookcard[data-book]");
    if (!cards.length) return;
    var read = [];
    try { read = JSON.parse(localStorage.getItem("logia-read") || "[]"); } catch (e) { /* storage blocked */ }
    var holder = document.querySelector("[data-continue-in]");
    cards.forEach(function (card) {
      var pre = card.getAttribute("data-book"), cells = card.querySelectorAll(".lg-bookcard-heat i"), last = null;
      read.forEach(function (h) {
        var m = h.indexOf(pre) === 0 && h.slice(pre.length).match(/^(\d+)\/$/);
        if (!m) return;
        last = h;
        if (cells[+m[1] - 1]) cells[+m[1] - 1].classList.add("lg-was-read");
      });
      if (last && holder) {
        var go = card.querySelector(".lg-bookcard-go"), a = document.createElement("a");
        a.className = "lg-bookcard-cont"; a.href = last;
        a.textContent = fmt(holder.getAttribute("data-continue-in"), { book: card.getAttribute("data-name") });
        go.insertBefore(a, go.firstChild);
      }
    });
  })();

  // Home: Continue reading. The last verse read (logia-last, kept by
  // web/reader.js), then up to four other chapters read lately (logia-read).
  var cont = document.querySelector(".lg-continue");
  if (cont) {
    var lastAt = null, readList = [];
    try {
      lastAt = JSON.parse(localStorage.getItem("logia-last") || "null");
      readList = JSON.parse(localStorage.getItem("logia-read") || "[]");
    } catch (e) { /* storage blocked */ }
    if (lastAt && lastAt.href && lastAt.href.charAt(0) === "/") {
      // A returning reader: Continue leads, and the three ways in for
      // newcomers step back behind the books.
      var doors = document.querySelector(".lg-doors"), books = document.getElementById("h-read");
      if (doors && books) books.closest("section").after(doors);
      var names = JSON.parse(cont.getAttribute("data-books"));
      var main = cont.querySelector(".lg-continue-main");
      main.href = lastAt.href;
      main.querySelector("b").textContent = lastAt.voice ? fmt(cont.getAttribute("data-with"), { ref: lastAt.ref, name: lastAt.voice }) : lastAt.ref;
      var here = lastAt.href.split("#")[0], seen = {}, items = [];
      readList.slice().reverse().forEach(function (h) {
        var m = h.match(/^\/([a-z0-9]{3})\/(\d+)\/$/);
        if (!m || h === here || seen[h] || !names[m[1]] || items.length >= 4) return;
        seen[h] = true;
        items.push('<li><a href="' + esc(h) + '">' + esc(fmt(cont.getAttribute("data-chapter"), { book: names[m[1]], chapter: m[2] })) + "</a></li>");
      });
      if (items.length) {
        var recent = cont.querySelector(".lg-continue-recent");
        recent.querySelector("ul").innerHTML = items.join("");
        recent.hidden = false;
      }
      cont.hidden = false;
    }
    // What's new since the last visit (scripts/build_site.py, home_since):
    // works added after the day of the visit before this one.
    var since = cont.querySelector(".lg-since"), today = new Date().toISOString().slice(0, 10), prev = null;
    try {
      prev = localStorage.getItem("logia-visit");
      if (prev !== today) {
        localStorage.setItem("logia-visit-prev", prev || "");
        localStorage.setItem("logia-visit", today);
      } else prev = localStorage.getItem("logia-visit-prev");
    } catch (e) { /* storage blocked */ }
    if (since && prev && !cont.hidden) {
      var n = 0;
      JSON.parse(since.getAttribute("data-added")).forEach(function (d) { if (d[0] > prev) n += d[1]; });
      if (n) {
        since.querySelector("a").textContent = n === 1 ? since.getAttribute("data-one") : fmt(since.getAttribute("data-many"), { n: n });
        since.hidden = false;
      }
    }
  }

  // Home: the verse of the day. The page holds the day it was built on; the
  // reader's own day is fetched from /votd/<n>.html when it differs.
  var votd = document.querySelector("[data-votd]");
  if (votd) {
    var now = new Date(), epoch = votd.getAttribute("data-votd-epoch").split("-");
    var days = Math.floor((Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - Date.UTC(+epoch[0], +epoch[1] - 1, +epoch[2])) / 864e5);
    var n = +votd.getAttribute("data-votd-n"), want = ((days % n) + n) % n;
    var dateLabel = votd.querySelector(".lg-votd-date");
    try {
      dateLabel.textContent = "· " + now.toLocaleDateString(document.documentElement.lang || undefined, { weekday: "long", day: "numeric", month: "long" });
      dateLabel.hidden = false;
    } catch (e) { /* no date formatting */ }
    if (want !== +votd.getAttribute("data-votd")) {
      // Hold the card's place and fade the reader's day in, so the page
      // below does not jump and the built day's verse does not flash.
      votd.style.minHeight = votd.offsetHeight + "px";
      votd.classList.add("lg-votd-wait");
      var done = function () { votd.classList.remove("lg-votd-wait"); };
      var late = setTimeout(done, 1500);
      fetch("/votd/" + want + ".html").then(function (r) { return r.ok ? r.text() : null; }).then(function (html) {
        clearTimeout(late);
        if (html) {
          var panel = votd.querySelector(".lg-votd-panel");
          if (panel) panel.outerHTML = html;
          votd.setAttribute("data-votd", want);
        }
        requestAnimationFrame(done);
      }).catch(done);
    }
  }

  // Home: a book card's chapter cell names itself when pointed at.
  document.addEventListener("mouseover", function (e) {
    var cell = e.target.closest && e.target.closest(".lg-bookcard-heat i");
    if (!cell || cell.title) return;
    var card = cell.closest(".lg-bookcard");
    var ch = [].indexOf.call(cell.parentNode.children, cell) + 1;
    cell.title = fmt(card.getAttribute("data-heat-label"), { ch: ch, n: Number(cell.getAttribute("data-n")).toLocaleString("en") });
  });

  // Home: a line a day from each commentator followed on this device
  // (web/logia-people.js), copied from their excerpts (/follow/<id>.json).
  var following = document.querySelector(".lg-following");
  if (following) {
    var ids = [];
    try { ids = JSON.parse(localStorage.getItem("logia-follow") || "[]"); } catch (e) { /* storage blocked */ }
    var at = following.getAttribute("data-epoch").split("-"), d0 = new Date();
    var dayN = Math.round((Date.UTC(d0.getFullYear(), d0.getMonth(), d0.getDate()) - Date.UTC(+at[0], +at[1] - 1, +at[2])) / 864e5);
    Promise.all(ids.filter(function (x) { return /^[a-z0-9-]+$/.test(x); }).slice(0, 12).map(function (id) {
      return fetch("/follow/" + id + ".json").then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
        return d && { id: id, d: d, q: d.quotes[dayN % d.quotes.length] };
      }).catch(function () { return null; });
    })).then(function (rows) {
      rows = rows.filter(Boolean);
      following.querySelector("ul").innerHTML = rows.map(function (x) {
        return '<li class="lg-era-' + x.d.era + '"><p class="lg-following-q">' + (/^["“'‘]/.test(x.q.q) ? esc(x.q.q) : "“" + esc(x.q.q) + "”") + '</p><p><a href="/commentators/' + esc(x.id) + '/"><b>' + esc(x.d.name) +
          '</b></a> <a class="lg-quiet" href="' + esc(x.q.href) + '">' + esc(x.q.ref) + "</a></p></li>";
      }).join("");
      following.hidden = !rows.length;
    });
  }
})();
