// Two commentators side by side: across a book and across a chapter.
// Split from web/logia.js; loaded only by the pages that need it
// (JS_PARTS in scripts/build_site.py).
(function () {
  "use strict";
  var esc = function (s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  };
  var fmt = function (s, vals) { return s.replace(/\{(\w+)\}/g, function (_, k) { return vals[k] !== undefined ? vals[k] : ""; }); };

  // Two commentators across a book (book_side_page): for the two chosen,
  // each chapter's verses that only one comments on and that both do, with
  // a bar, and a link to read the chapter with the two side by side.
  (function () {
    var holder = document.getElementById("sbk-data");
    if (!holder) return;
    var D = JSON.parse(holder.textContent), U = D.ui;
    var pickA = document.getElementById("sbk-a"), pickB = document.getElementById("sbk-b");
    var body = document.querySelector(".lg-sbk-table tbody"), sum = document.querySelector(".lg-sbk-sum");
    var q = new URLSearchParams(location.search);
    if (q.get("a") && D.works[q.get("a")]) pickA.value = q.get("a");
    if (q.get("b") && D.works[q.get("b")]) pickB.value = q.get("b");
    var draw = function () {
      var a = pickA.value, b = pickB.value, na = D.names[a], nb = D.names[b], all = [0, 0, 0];
      document.querySelector(".lg-sbk-table th.lg-sbk-a").textContent = fmt(U.book_only, { name: na });
      document.querySelector(".lg-sbk-table th.lg-sbk-b").textContent = fmt(U.book_only, { name: nb });
      body.innerHTML = D.chapters.map(function (ch) {
        var x = D.works[a][ch] || "", y = D.works[b][ch] || "", n = [0, 0, 0];
        for (var i = 0; i < Math.max(x.length, y.length); i++) {
          var p = x[i] === "1", r = y[i] === "1";
          if (p && r) n[1]++; else if (p) n[0]++; else if (r) n[2]++;
        }
        all[0] += n[0]; all[1] += n[1]; all[2] += n[2];
        var len = Math.max(x.length, 1);
        var bar = '<span class="lg-sbk-bar" aria-hidden="true"><i class="lg-sbk-ia" style="width:' + (100 * n[0] / len) + '%"></i>' +
          '<i class="lg-sbk-ib2" style="width:' + (100 * n[1] / len) + '%"></i><i class="lg-sbk-ib" style="width:' + (100 * n[2] / len) + '%"></i></span>';
        return "<tr><th scope=\"row\">" + ch + "</th><td>" + n[0] + "</td><td>" + n[1] + bar + "</td><td>" + n[2] + "</td><td>" +
          ((n[0] || n[1] || n[2]) && a !== b ? '<a href="' + esc(D.side[ch]) + "?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b) + '">' + esc(U.open) + "</a>" : "") + "</td></tr>";
      }).join("");
      sum.textContent = fmt(U.book_sum, { both: all[1], a: na, only_a: all[0], b: nb, only_b: all[2] });
      try { history.replaceState(null, "", "?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b)); } catch (e) { /* file: */ }
    };
    pickA.addEventListener("change", draw);
    pickB.addEventListener("change", draw);
    draw();
  })();

  // Two commentators across a chapter (/<book>/<chapter>/side-by-side/):
  // the chapter's commentary file, the reader's own, drawn as rows of
  // verses with the two chosen side by side. ?a=<work>&b=<work> picks them.
  var sideData = document.getElementById("side-data");
  if (sideData) (function () {
    var D = JSON.parse(sideData.textContent), U = D.ui, rowsBox = document.querySelector(".lg-side-rows");
    var pickA = document.getElementById("side-a"), pickB = document.getElementById("side-b");
    var q = new URLSearchParams(location.search);
    [[pickA, q.get("a")], [pickB, q.get("b")]].forEach(function (p) {
      if (p[1] && p[0].querySelector('option[value="' + p[1] + '"]')) p[0].value = p[1];
    });
    var byWork = {};
    var paras = function (text) {
      return text.trim().split(/\n\s*\n/).map(function (x) { return "<p>" + esc(x) + "</p>"; }).join("");
    };
    var cell = function (wid, v) {
      var es = (byWork[wid] || []).filter(function (x) { return +x.start === v; });
      if (!es.length) return "";
      return es.map(function (x) {
        var span = +x.end !== +x.start ? '<p class="lg-quiet">' + esc(fmt(U.verses, { v: x.start + "–" + x.end })) + "</p>" : "";
        return '<div class="lg-side-x">' + span + (x.heading ? '<p class="lg-side-head">' + esc(x.heading) + "</p>" : "") + paras(x.excerpt) + "</div>";
      }).join("");
    };
    var draw = function () {
      var a = pickA.value, b = pickB.value, out = [], gap = [];
      var flush = function () {
        if (gap.length) out.push('<p class="lg-quiet lg-side-gap">' + esc(gap.length === 1 ? fmt(U.gap_verse, { v: gap[0] }) : fmt(U.both_none, { a: gap[0], b: gap[gap.length - 1] })) + "</p>");
        gap = [];
      };
      Object.keys(D.verses).map(Number).sort(function (x, y) { return x - y; }).forEach(function (v) {
        var l = cell(a, v), r = cell(b, v);
        if (!l && !r) { gap.push(v); return; }
        flush();
        out.push('<section class="lg-side-row" id="v' + v + '"><h2 class="lg-side-v"><a href="' + esc(D.reader) + "#v" + v + '">' +
          esc(fmt(U.verse, { v: v })) + "</a></h2><blockquote class=\"lg-side-verse\">" + esc(D.verses[v]) + "</blockquote>" +
          '<div class="lg-side-cols"><div>' + (l || '<p class="lg-quiet">' + esc(U.none) + "</p>") + "</div><div>" +
          (r || '<p class="lg-quiet">' + esc(U.none) + "</p>") + "</div></div></section>");
      });
      flush();
      var nameOf = function (pick) { return pick.options[pick.selectedIndex].textContent; };
      // The chapter's verses as a strip: which each of the two comments on
      // (an excerpt counts on every verse it covers); a verse links to its row.
      var covers = function (wid, v) { return (byWork[wid] || []).some(function (x) { return +x.start <= v && v <= +x.end; }); };
      var shown = {};
      out.forEach(function (h) { var m = /id="v(\d+)"/.exec(h); if (m) shown[m[1]] = true; });
      var strip = Object.keys(D.verses).map(Number).sort(function (x, y) { return x - y; }).map(function (v) {
        var l = covers(a, v), r = covers(b, v), cls = l && r ? "both" : l ? "left" : r ? "right" : "none";
        var row = v;
        while (row > 0 && !shown[row]) row--;
        var label = fmt(U.verse, { v: v }) + ": " + U["strip_" + cls];
        return '<a class="lg-strip-' + cls + '" href="#v' + (row || v) + '" title="' + esc(label) + '" aria-label="' + esc(label) + '">' + v + "</a>";
      }).join("");
      out.unshift('<nav class="lg-side-strip" aria-label="' + esc(U.strip_label) + '">' + strip + "</nav>" +
        '<p class="lg-side-key"><span class="lg-strip-left">' + esc(fmt(U.key_only, { name: nameOf(pickA).split(":")[0] })) + '</span> <span class="lg-strip-right">' +
        esc(fmt(U.key_only, { name: nameOf(pickB).split(":")[0] })) + '</span> <span class="lg-strip-both">' + esc(U.key_both) + "</span></p>");
      out.unshift('<div class="lg-side-cols lg-side-names"><p><b>' + esc(nameOf(pickA)) + "</b></p><p><b>" + esc(nameOf(pickB)) + "</b></p></div>");
      // On a phone the two columns would stack, one whole chapter after the
      // other; instead a switch shows one voice at a time, verse by verse,
      // and a sideways swipe on a row changes voice.
      var show = rowsBox.getAttribute("data-show") || "a";
      out.unshift('<div class="lg-side-switch" role="group" aria-label="' + esc(U.show_label) + '">' +
        '<button type="button" data-show="a" aria-pressed="' + (show === "a") + '">' + esc(nameOf(pickA).split(":")[0]) + "</button>" +
        '<button type="button" data-show="b" aria-pressed="' + (show === "b") + '">' + esc(nameOf(pickB).split(":")[0]) + "</button></div>");
      rowsBox.setAttribute("data-show", show);
      rowsBox.innerHTML = out.join("");
      history.replaceState(null, "", location.pathname + "?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b) + location.hash);
      // The chapters before and after keep the same two.
      document.querySelectorAll("[data-side-turn]").forEach(function (link) {
        link.href = link.getAttribute("href").split("?")[0] + "?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b);
      });
    };
    fetch(D.comm).then(function (r) { return r.json(); }).then(function (c) {
      c.commentaries.forEach(function (w) { byWork[w.work_id] = w.entries; });
      draw();
      pickA.addEventListener("change", draw);
      pickB.addEventListener("change", draw);
      var setShow = function (which) {
        rowsBox.setAttribute("data-show", which);
        rowsBox.querySelectorAll(".lg-side-switch button").forEach(function (x) { x.setAttribute("aria-pressed", x.dataset.show === which); });
      };
      rowsBox.addEventListener("click", function (ev) {
        var bt = ev.target.closest(".lg-side-switch button");
        if (bt) setShow(bt.dataset.show);
      });
      var sx = null, sy = 0;
      rowsBox.addEventListener("touchstart", function (ev) {
        sx = ev.target.closest(".lg-side-cols") ? ev.touches[0].clientX : null; sy = ev.touches[0].clientY;
      }, { passive: true });
      rowsBox.addEventListener("touchend", function (ev) {
        if (sx === null) return;
        var dx = ev.changedTouches[0].clientX - sx, dy = ev.changedTouches[0].clientY - sy;
        sx = null;
        if (Math.abs(dx) > 60 && Math.abs(dx) > 2 * Math.abs(dy)) setShow(dx < 0 ? "b" : "a");
      });
    });
  })();
})();
