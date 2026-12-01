// Progress on reading plans, kept in this browser only (localStorage
// "logia-plans"), like notes and study sheets; nothing is sent anywhere.
//
// - A plan's page (/advent/, /jhn/lent/, /jhn/plan/) holds its days
//   (<script id="plan-data">, plan_data in scripts/build_site.py). Start puts
//   the plan here, with its start date; the page then marks each day done,
//   today and later, and each day can be ticked by hand.
// - Reading a day's page to its end marks it read: a card at the end of the
//   page says so and offers the next day. On a chapter with no plan the
//   card says how much of the book has been read, and goes on.
// - /plans/ shows "Day 8 of 21" on a plan the reader follows, the home page
//   a card for today's reading, a book's page a bar for its chapters read,
//   and /saved/ ("Your Logia") every plan.
// - No streaks: a reader two or more days behind is offered to read both
//   today or, on a plan of their own dates, to move it back.
// - A book plan can start on any date, with a calendar made for that date,
//   and a link that carries the date (#from=2027-01-04) for a group.
//
// The words come from the catalog (study.ui, <script id="study-text">).
(function () {
  "use strict";
  var T = {};
  try { T = JSON.parse((document.getElementById("study-text") || {}).textContent || "{}"); } catch (e) { T = {}; }
  var KEY = "logia-plans";
  var esc = function (s) {
    return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; });
  };
  var fmt = function (s, o) { return String(s || "").replace(/\{(\w+)\}/g, function (_m, k) { return o[k] != null ? o[k] : ""; }); };
  function all() {
    try { var v = JSON.parse(localStorage.getItem(KEY) || "{}"); return v && typeof v === "object" ? v : {}; } catch (e) { return {}; }
  }
  function save(plans) { try { localStorage.setItem(KEY, JSON.stringify(plans)); return true; } catch (e) { return false; } }

  // Dates as the reader's own calendar days, "YYYY-MM-DD".
  function iso(d) {
    return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
  }
  function parse(s) { var p = String(s).split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function addDays(s, n) { var d = parse(s); d.setDate(d.getDate() + n); return iso(d); }
  function between(a, b) { return Math.round((parse(b) - parse(a)) / 864e5); }
  var TODAY = iso(new Date());
  function dateLabel(s) {
    try { return parse(s).toLocaleDateString(document.documentElement.lang || undefined, { weekday: "long", day: "numeric", month: "long" }); }
    catch (e) { return s; }
  }

  // A plan's state: which day is today's (0-based, may be before the
  // first or past the last), which days are done, which comes next.
  function dayDate(p, i) { return p.dated ? p.days[i].d : addDays(p.start, i); }
  function todayIndex(p) {
    if (!p.dated) return between(p.start, TODAY);
    for (var i = 0; i < p.days.length; i++) if (p.days[i].d >= TODAY) return p.days[i].d === TODAY ? i : i - 0.5;
    return p.days.length;
  }
  function doneCount(p) { return p.days.filter(function (_d, i) { return p.done[i]; }).length; }
  function nextIndex(p) { for (var i = 0; i < p.days.length; i++) if (!p.done[i]) return i; return -1; }
  function behind(p) {
    var t = Math.floor(todayIndex(p)), n = nextIndex(p);
    return n < 0 || t < 0 ? 0 : Math.max(0, Math.min(t, p.days.length - 1) - n);
  }
  function finished(p) { return nextIndex(p) < 0; }
  function bar(p) {
    var pct = Math.round(doneCount(p) / p.days.length * 100);
    return '<span class="lg-pp-bar" role="img" aria-label="' + esc(fmt(T.plan_pct, { n: pct })) + '"><i style="width:' + pct + '%"></i></span>';
  }
  // "Day 8 of 21": the day to read next (or today's, when the reader is ahead).
  function dayOf(p) {
    var n = nextIndex(p);
    return n < 0 ? T.plan_finished : fmt(T.plan_day_of, { n: n + 1, total: p.days.length });
  }
  function active() {
    var plans = all();
    return Object.keys(plans).map(function (k) { plans[k].id = k; return plans[k]; })
      .sort(function (a, b) { return (b.at || "").localeCompare(a.at || ""); });
  }
  function update(id, fn) {
    var plans = all();
    if (!plans[id]) return null;
    fn(plans[id]);
    plans[id].at = new Date().toISOString();
    save(plans);
    return plans[id];
  }

  // The calendar for a plan started on the reader's own date: one all-day
  // event a day, made here and saved as a file.
  function icsFor(p) {
    var lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Logia//logia.faith//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:" + p.t];
    p.days.forEach(function (d, i) {
      var day = dayDate(p, i), next = addDays(day, 1);
      lines.push("BEGIN:VEVENT", "UID:" + p.id + "-" + day + "@logia.faith", "DTSTAMP:20260101T000000Z",
        "DTSTART;VALUE=DATE:" + day.replace(/-/g, ""), "DTEND;VALUE=DATE:" + next.replace(/-/g, ""),
        "SUMMARY:" + fmt(T.plan_ics_day, { plan: p.t, n: i + 1, ref: d.l }).replace(/[,;]/g, "\\$&"),
        "URL:" + location.origin + d.h, "TRANSP:TRANSPARENT", "END:VEVENT");
    });
    lines.push("END:VCALENDAR");
    return lines.join("\r\n") + "\r\n";
  }

  // A plan's own page ------------------------------------------------------------
  var dataEl = document.getElementById("plan-data"), tools = document.getElementById("plan-tools");
  if (dataEl && tools) (function () {
    var data = JSON.parse(dataEl.textContent);
    var items = [].slice.call(document.querySelectorAll(".lg-plan-days > li"));
    var group = (location.hash.match(/^#from=(\d{4}-\d\d-\d\d)$/) || [])[1];
    function start(on) {
      var plans = all();
      plans[data.id] = {
        t: data.title, u: data.url, dated: !!data.dated, start: data.dated ? data.days[0].date : on, done: {}, read: {},
        days: data.days.map(function (d) { return { l: d.label, h: d.href, p: d.paths, d: d.date }; }), at: new Date().toISOString()
      };
      save(plans);
      draw();
    }
    function draw() {
      var p = all()[data.id];
      tools.hidden = false;
      if (!p) {
        if (data.dated) {
          tools.innerHTML = '<p class="lg-pp-row"><button type="button" class="button" data-start>' + esc(T.plan_follow) + "</button> " +
            '<span class="lg-quiet">' + esc(T.plan_kept) + "</span></p>";
        } else {
          tools.innerHTML = (group ? '<p class="lg-pp-group">' + esc(fmt(T.plan_group_note, { date: dateLabel(group) })) + "</p>" : "") +
            '<p class="lg-pp-row"><button type="button" class="button" data-start>' + esc(group ? fmt(T.plan_start_on, { date: dateLabel(group) }) : T.plan_start_today) + "</button> " +
            '<label class="lg-pp-date">' + esc(T.plan_or_on) + ' <input type="date" id="plan-start-date" value="' + esc(group || TODAY) + '"></label></p>' +
            '<p class="lg-quiet">' + esc(T.plan_kept) + "</p>";
        }
      } else {
        var n = nextIndex(p), late = behind(p), next = n >= 0 ? p.days[n] : null;
        var h = '<div class="lg-pp-head"><p class="lg-pp-kick">' + esc(T.plan_yours) + '</p><p class="lg-pp-day"><b>' + esc(dayOf(p)) + "</b>" +
          (next ? ' <span class="lg-quiet">' + esc(next.l) + "</span>" : "") + "</p>" + bar(p) + "</div>";
        if (finished(p)) h += finishedHtml(p);
        else {
          h += '<p class="lg-pp-row"><a class="button" href="' + esc(next.h) + '">' + esc(n === 0 && !doneCount(p) ? T.plan_begin : T.plan_continue) + "</a>";
          if (!p.dated) h += ' <button type="button" class="button ghost" data-ics>' + esc(T.plan_calendar) + "</button>" +
            ' <button type="button" class="button ghost" data-group>' + esc(T.plan_group) + "</button>";
          h += "</p>";
          if (late) h += behindHtml(p, late);
          if (!p.dated && between(TODAY, p.start) > 0) h += '<p class="lg-quiet">' + esc(fmt(T.plan_starts, { date: dateLabel(p.start) })) + "</p>";
        }
        h += '<p class="lg-pp-small"><span class="lg-quiet">' + esc(T.plan_kept) + '</span> <button type="button" class="lg-linkish" data-stop>' + esc(T.plan_stop) + "</button></p>" +
          '<p class="lg-quiet" role="status" data-say></p>';
        tools.innerHTML = h;
      }
      items.forEach(function (li, i) {
        var tick = li.querySelector(".lg-pp-tick");
        li.classList.remove("lg-pp-done", "lg-pp-today");
        if (!p) { if (tick) tick.remove(); return; }
        if (p.done[i]) li.classList.add("lg-pp-done");
        if (Math.floor(todayIndex(p)) === i) li.classList.add("lg-pp-today");
        if (!tick) {
          tick = document.createElement("button");
          tick.type = "button"; tick.className = "lg-pp-tick"; tick.setAttribute("data-tick", i);
          li.insertBefore(tick, li.firstChild);
        }
        tick.setAttribute("aria-pressed", !!p.done[i]);
        tick.setAttribute("aria-label", fmt(p.done[i] ? T.plan_untick : T.plan_tick, { n: i + 1 }));
        tick.textContent = p.done[i] ? "✓" : "";
      });
    }
    tools.addEventListener("click", function (e) {
      if (e.target.closest("[data-start]")) {
        var input = document.getElementById("plan-start-date");
        start(input && /^\d{4}-\d\d-\d\d$/.test(input.value) ? input.value : TODAY);
      } else if (e.target.closest("[data-stop]")) {
        var plans = all(); delete plans[data.id]; save(plans); draw();
      } else if (e.target.closest("[data-ics]")) {
        var p = all()[data.id], a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([icsFor(p)], { type: "text/calendar" }));
        a.download = data.url.replace(/\W+/g, "-").replace(/^-|-$/g, "") + ".ics";
        document.body.appendChild(a); a.click(); a.remove();
      } else if (e.target.closest("[data-group]")) {
        var link = location.origin + data.url + "#from=" + all()[data.id].start, say = tools.querySelector("[data-say]");
        var shown = function () { say.textContent = fmt(T.plan_group_copied, { link: link }); };
        if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(link).then(shown, function () { say.textContent = link; });
        else say.textContent = link;
      } else behindClick(e, data.id, draw);
    });
    document.querySelector(".lg-plan-days").addEventListener("click", function (e) {
      var b = e.target.closest("[data-tick]");
      if (!b) return;
      var i = +b.getAttribute("data-tick");
      update(data.id, function (p) { if (p.done[i]) delete p.done[i]; else p.done[i] = true; });
      draw();
    });
    draw();
  })();

  // "Two days behind": read both today, or (on a plan of the reader's own
  // dates) move the plan back. Nothing more is said.
  function behindHtml(p, late) {
    return '<div class="lg-pp-behind"><p>' + esc(fmt(late === 1 ? T.plan_behind_one : T.plan_behind, { n: late })) + "</p><p>" +
      '<a class="button ghost" href="' + esc(p.days[nextIndex(p)].h) + '">' + esc(fmt(T.plan_catch_up, { n: late + 1 })) + "</a>" +
      (p.dated ? "" : ' <button type="button" class="button ghost" data-shift="' + late + '">' + esc(fmt(late === 1 ? T.plan_move_one : T.plan_move, { n: late })) + "</button>") +
      "</p></div>";
  }
  function behindClick(e, id, redraw) {
    var b = e.target.closest("[data-shift]");
    if (!b) return;
    update(id, function (p) { p.start = addDays(p.start, +b.getAttribute("data-shift")); });
    redraw();
  }
  // A finished plan: what was read, and two plans to go on with.
  function finishedHtml(p) {
    var chapters = {};
    p.days.forEach(function (d) { (d.p || []).forEach(function (x) { chapters[x] = 1; }); });
    var heard = [];
    try { heard = Object.keys(JSON.parse(localStorage.getItem("logia-heard") || "{}")); } catch (e) { /* storage blocked */ }
    var books = {}, works = {};
    p.days.forEach(function (d) { (d.p || []).forEach(function (x) { var m = x.match(/^\/([a-z0-9]+)\//); if (m) books[m[1].toUpperCase()] = 1; }); });
    heard.forEach(function (k) { var m = k.split("."); if (books[m[1]]) works[m[0]] = 1; });
    var nWorks = Object.keys(works).length;
    return '<div class="lg-pp-finished"><p class="lg-pp-kick">' + esc(T.plan_done_kick) + "</p><p><b>" + esc(fmt(T.plan_done_heading, { plan: p.t })) + "</b></p>" +
      '<p class="lg-quiet">' + esc(fmt(T.plan_done_facts, { days: p.days.length, pages: Object.keys(chapters).length })) +
      (nWorks ? " " + esc(fmt(T.plan_done_voices, { n: nWorks })) : "") + "</p>" +
      '<p><a class="button ghost" href="/plans/">' + esc(T.plan_more) + "</a></p></div>";
  }

  // /plans/: progress on the plans the reader follows --------------------------------
  document.querySelectorAll(".lg-plan-card[data-plan]").forEach(function (card) {
    var p = all()[card.getAttribute("data-plan")];
    if (!p) return;
    p.id = card.getAttribute("data-plan");
    card.classList.add("lg-pp-mine");
    var kick = card.querySelector(".lg-plan-kicker");
    if (kick) kick.textContent = T.plan_yours + " · " + kick.textContent;
    var go = card.querySelector(".lg-plan-go .button"), n = nextIndex(p);
    var prog = document.createElement("div");
    prog.className = "lg-pp-card";
    prog.innerHTML = '<p class="lg-pp-day"><b>' + esc(dayOf(p)) + "</b>" + (n >= 0 ? ' <span class="lg-quiet">' + esc(p.days[n].l) + "</span>" : "") + "</p>" + bar(p);
    card.insertBefore(prog, card.querySelector(".lg-plan-go"));
    if (go && n >= 0) { go.href = p.days[n].h; go.textContent = T.plan_continue; }
  });

  // Home: today's reading, above everything a returning reader comes back to.
  var homeAnchor = document.querySelector(".lg-continue") || document.querySelector("[data-votd]");
  if (homeAnchor && location.pathname === "/") {
    var mine = active().filter(function (p) { return !finished(p); });
    if (mine.length) {
      var p = mine[0], n = nextIndex(p), d = p.days[n];
      var box = document.createElement("section");
      box.className = "lg-pp-home";
      box.setAttribute("aria-label", T.plan_today_label);
      box.innerHTML = '<p class="lg-pp-kick">' + esc(T.plan_continue) + " · " + esc(p.t) + '</p><p class="lg-pp-day"><a href="' + esc(d.h) + '"><b>' +
        esc(fmt(T.plan_day_n, { n: n + 1 })) + " · " + esc(d.l) + "</b></a>" + '<span class="lg-quiet">' + doneCount(p) + "/" + p.days.length + "</span></p>" + bar(p) +
        (behind(p) ? '<p class="lg-quiet">' + esc(fmt(behind(p) === 1 ? T.plan_behind_one : T.plan_behind, { n: behind(p) })) + "</p>" : "") +
        (mine.length > 1 ? '<p class="lg-quiet"><a href="/saved/#plans">' + esc(fmt(T.plan_others, { n: mine.length - 1 })) + "</a></p>" : "");
      homeAnchor.parentNode.insertBefore(box, homeAnchor);
    }
  }

  // A book's page: a bar under "You've read 6 of 21 chapters."
  document.querySelectorAll("[data-read-count][data-total]").forEach(function (el) {
    if (el.hidden) return;
    var n = +(el.textContent.match(/\d+/) || [0])[0], total = +el.getAttribute("data-total");
    if (!n || !total) return;
    var b = document.createElement("span");
    b.className = "lg-pp-bar lg-pp-book";
    b.innerHTML = '<i style="width:' + Math.min(100, Math.round(n / total * 100)) + '%"></i>';
    el.appendChild(b);
  });

  // The end of a page a plan reads: mark it read once the reader gets here,
  // then say so and offer the next day. A chapter with no plan says how much
  // of its book has been read.
  var here = location.pathname, endSlot = document.getElementById("plan-end");
  function endBox() {
    if (endSlot) return endSlot;
    var main = document.getElementById("main"), turns = main && main.querySelectorAll("nav.lg-turns");
    if (!main) return null;
    var box = document.createElement("div");
    box.className = "lg-plan-end";
    if (turns && turns.length) turns[turns.length - 1].parentNode.insertBefore(box, turns[turns.length - 1]);
    else main.appendChild(box);
    return box;
  }
  var match = null;
  active().some(function (p) {
    for (var i = 0; i < p.days.length; i++) {
      if (!p.done[i] && (p.days[i].p || []).indexOf(here) >= 0) { match = { p: p, i: i }; return true; }
    }
    return false;
  });
  if (match || endSlot) (function () {
    var box = endBox();
    if (!box) return;
    function drawPlan() {
      var p = all()[match.p.id];
      if (!p) return;
      p.id = match.p.id;
      var i = match.i, day = p.days[i], read = (p.read[i] || []).length, need = (day.p || []).length;
      var h;
      if (p.done[i]) {
        var n = nextIndex(p);
        h = '<p class="lg-pp-row"><span class="lg-pp-ok" aria-hidden="true">✓</span> <b>' + esc(fmt(T.plan_day_done, { n: i + 1 })) + "</b> " +
          '<span class="lg-quiet">· ' + esc(p.t) + '</span> <button type="button" class="lg-linkish" data-undo>' + esc(T.plan_undo) + "</button></p>" + bar(p);
        if (finished(p)) h += finishedHtml(p);
        else h += '<p class="lg-pp-row"><span>' + esc(fmt(dayDate(p, n) > TODAY ? T.plan_next_on : T.plan_next, { n: n + 1, ref: p.days[n].l, date: dateLabel(dayDate(p, n)) })) + "</span> " +
          '<a class="button" href="' + esc(p.days[n].h) + '">' + esc(dayDate(p, n) > TODAY ? T.plan_read_ahead : T.plan_read_next) + "</a></p>";
      } else {
        h = '<p class="lg-pp-row"><b>' + esc(fmt(T.plan_day_n, { n: i + 1 })) + "</b> " + '<span class="lg-quiet">· ' + esc(p.t) + " · " +
          esc(fmt(T.plan_pages_left, { n: read, total: need })) + "</span></p>" + bar(p);
      }
      box.innerHTML = '<div class="lg-pp-endcard">' + h + "</div>";
      box.hidden = false;
    }
    function drawBook() {
      var read = [];
      try { read = JSON.parse(localStorage.getItem("logia-read") || "[]"); } catch (e) { /* storage blocked */ }
      var prefix = box.getAttribute("data-prefix"), total = +box.getAttribute("data-chapters");
      var n = read.filter(function (h) { return h.indexOf(prefix) === 0 && /^\/[a-z0-9]+\/\d+\/$/.test(h); }).length;
      var next = document.querySelector('.cx-turns a[rel="next"]');
      if (!n || !total) return;
      box.innerHTML = '<div class="lg-pp-endcard"><p class="lg-pp-row"><span>' + esc(fmt(T.plan_book_read, { n: n, total: total, book: box.getAttribute("data-book") })) + "</span>" +
        (next ? ' <a class="button ghost" href="' + esc(next.getAttribute("href")) + '">' + esc(next.textContent.replace(/\s+/g, " ").trim().replace(/^.*→\s*/, "")) + " →</a>" : "") +
        "</p>" + '<span class="lg-pp-bar"><i style="width:' + Math.min(100, Math.round(n / total * 100)) + '%"></i></span>' +
        '<p class="lg-quiet"><a href="/plans/">' + esc(T.plan_find) + "</a></p></div>";
      box.hidden = false;
    }
    if (!match) { drawBook(); return; }
    drawPlan();
    var mark = function () {
      update(match.p.id, function (p) {
        var r = p.read[match.i] || [];
        if (r.indexOf(here) < 0) r.push(here);
        p.read[match.i] = r;
        if ((p.days[match.i].p || []).every(function (x) { return r.indexOf(x) >= 0; })) p.done[match.i] = true;
      });
      drawPlan();
    };
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (es, obs) {
        if (!es.some(function (en) { return en.isIntersecting; })) return;
        obs.disconnect(); mark();
      }).observe(box);
    }
    box.addEventListener("click", function (e) {
      if (e.target.closest("[data-undo]")) {
        update(match.p.id, function (p) { delete p.done[match.i]; p.read[match.i] = []; });
        drawPlan();
      }
    });
  })();

  // /saved/ ("Your Logia"): every plan, with its progress.
  var planList = document.querySelector('[data-study="plans"]');
  if (planList) {
    var drawList = function () {
      var ps = active();
      planList.innerHTML = "<h2>" + esc(T.plans_heading) + "</h2>" + (ps.length ? '<ul class="lg-pp-list">' + ps.map(function (p) {
        var n = nextIndex(p);
        return '<li><p class="lg-pp-day"><a href="' + esc(p.u) + '"><b>' + esc(p.t) + "</b></a> " + '<span class="lg-quiet">' + esc(dayOf(p)) + "</span></p>" + bar(p) +
          (n >= 0 ? '<p><a href="' + esc(p.days[n].h) + '">' + esc(fmt(T.plan_day_n, { n: n + 1 })) + " · " + esc(p.days[n].l) + "</a></p>" : "") +
          (behind(p) ? behindHtml(p, behind(p)).replace('class="lg-pp-behind"', 'class="lg-pp-behind" data-plan="' + esc(p.id) + '"') : "") + "</li>";
      }).join("") + "</ul>" : '<p class="lg-quiet">' + esc(T.plans_none) + ' <a href="/plans/">' + esc(T.plan_find) + "</a></p>");
      document.dispatchEvent(new CustomEvent("logia:mine"));
    };
    drawList();
    planList.addEventListener("click", function (e) {
      var holder = e.target.closest("[data-plan]");
      if (holder) behindClick(e, holder.getAttribute("data-plan"), drawList);
    });
  }
  // /saved/ ("Your Logia"): highlights, sheets and the books kept for
  // offline, then a count on each tab.
  function stored(key, empty) {
    try { var v = JSON.parse(localStorage.getItem(key) || "null"); return v == null ? empty : v; } catch (e) { return empty; }
  }
  var hlList = document.querySelector('[data-study="highlights"]');
  if (hlList) {
    var names = JSON.parse(hlList.getAttribute("data-names") || "{}"), hls = stored("logia-highlights", {});
    var ids = Object.keys(hls).filter(function (id) { return (hls[id] || []).length; });
    hlList.innerHTML = "<h2>" + esc(T.hl_heading) + "</h2>" + (ids.length ? '<ul class="lg-recent lg-saved-hl">' + ids.map(function (id) {
      var p = id.split("."), book = (names.books || {})[p[1]] || p[1], who = (names.works || {})[p[0]] || p[0];
      return '<li><a href="/' + esc(p[1].toLowerCase()) + "/" + esc(p[2]) + "/#v" + esc(p[3]) + "-" + esc(p[0]) + '">' +
        esc(fmt(T.hl_row, { who: who, ref: book + " " + p[2] + ":" + p[3] })) + '</a> <span class="lg-quiet">' + esc(fmt(T.hl_n, { n: hls[id].length })) + "</span></li>";
    }).join("") + "</ul>" : '<p class="lg-quiet">' + esc(T.hl_none) + "</p>");
  }
  var sheetList = document.querySelector('[data-study="sheets"]');
  if (sheetList) {
    var sh = stored("logia.sheets", { sheets: [] }).sheets || [];
    sheetList.innerHTML = "<h2>" + esc(T.sheets_heading) + "</h2>" + (sh.length ? '<ul class="lg-recent">' + sh.map(function (x) {
      return '<li><a href="/sheets/">' + esc(x.title || T.untitled) + '</a> <span class="lg-quiet">' + esc(fmt(T.sheet_n, { n: (x.items || []).length })) + "</span></li>";
    }).join("") + "</ul>" : '<p class="lg-quiet">' + esc(T.sheets_none) + ' <a href="/sheets/">' + esc(T.sheets_how) + "</a></p>");
  }
  var keptList = document.querySelector('[data-study="offline"]');
  var keptCount = 0;
  function drawKept() {
    if (!keptList || !("caches" in window)) return Promise.resolve();
    return caches.open("logia-kept").then(function (c) {
      return c.keys().then(function (keys) {
        var books = {};
        return Promise.all(keys.map(function (k) {
          var path = new URL(k.url).pathname, m = path.match(/^\/([a-z0-9]{3})\/\d+\/$/) || path.match(/^\/(?:comm|panel)\/([0-9A-Z]{3})\./);
          if (!m) return null;
          var b = m[1].toLowerCase(), row = books[b] = books[b] || { keys: [], chapters: 0, bytes: 0 };
          row.keys.push(k);
          if (/\/\d+\/$/.test(path)) row.chapters++;
          return c.match(k).then(function (res) { return res ? res.blob() : null; }).then(function (bl) { if (bl) row.bytes += bl.size; });
        })).then(function () { return { cache: c, books: books }; });
      });
    }).then(function (got) {
      var names = JSON.parse((hlList && hlList.getAttribute("data-names")) || "{}").books || {};
      var bs = Object.keys(got.books).filter(function (b) { return got.books[b].chapters; });
      keptCount = bs.length;
      keptList.hidden = !bs.length;
      keptList.innerHTML = "<h2>" + esc(T.kept_heading) + '</h2><ul class="lg-recent lg-saved-kept">' + bs.map(function (b) {
        var r = got.books[b];
        return '<li><a href="/' + esc(b) + '/">' + esc(names[b.toUpperCase()] || b) + '</a> <span class="lg-quiet">' +
          esc(fmt(T.kept_row, { n: r.chapters, mb: (r.bytes / 1048576).toFixed(1) })) + '</span> <button type="button" class="lg-linkish" data-unkeep-book="' + esc(b) + '">' +
          esc(T.kept_remove) + "</button></li>";
      }).join("") + "</ul>";
      keptList.onclick = function (e) {
        var btn = e.target.closest("[data-unkeep-book]");
        if (!btn) return;
        Promise.all(got.books[btn.getAttribute("data-unkeep-book")].keys.map(function (k) { return got.cache.delete(k); })).then(drawKept).then(counts);
      };
    }).catch(function () { /* no cache here */ });
  }
  function counts() {
    var n = {
      plans: active().length, notes: Object.keys(stored("logia-notes", {})).length + Object.keys(stored("logia-sunday-notes", {})).length,
      highlights: Object.keys(stored("logia-highlights", {})).length, sheets: (stored("logia.sheets", { sheets: [] }).sheets || []).length,
      recent: stored("logia-recent", []).length, searches: stored("logia-searches", []).length, offline: keptCount
    };
    document.querySelectorAll(".lg-saved-tabs [data-count]").forEach(function (a) {
      var k = a.getAttribute("data-count"), x = n[k];
      if (k === "offline") a.hidden = !keptCount;
      a.querySelector(".lg-saved-n").textContent = x ? " " + x : "";
    });
  }
  if (document.querySelector(".lg-saved-tabs")) { counts(); drawKept().then(counts); }

  window.LogiaPlans = { all: active, count: function () { return active().length; } };
})();
