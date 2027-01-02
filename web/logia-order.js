// /in-order/: four voices on one verse, their names hidden, to be put in the
// order they lived. The verses and sentences come from /in-order.json
// (order_rounds in scripts/build_extra.py), copied from the excerpts.
(function () {
  "use strict";
  var app = document.getElementById("order-app"), T = JSON.parse(app.getAttribute("data-ui"));
  var fmt = function (s, o) { return s.replace(/\{(\w+)\}/g, function (_m, k) { return o[k]; }); };
  var score = { right: 0, played: 0 }, rounds = [], before = -1;
  try { score = JSON.parse(localStorage.getItem("logia-in-order")) || score; } catch (e) { /* storage blocked */ }
  function el(tag, cls, text) {
    var x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text != null) x.textContent = text;
    return x;
  }
  function link(href, text) { var a = el("a", "", text); a.href = href; return a; }
  function round() {
    var at = Math.floor(Math.random() * rounds.length);
    if (at === before) at = (at + 1) % rounds.length;
    before = at;
    var r = rounds[at], order = [0, 1, 2, 3];
    do { order.sort(function () { return Math.random() - .5; }); } while (order.join() === "0,1,2,3");
    app.textContent = "";
    var head = el("div", "lg-order-verse"), status = el("p", "lg-order-said");
    head.append(el("p", "lg-order-ref", r.r), el("blockquote", "", r.t));
    status.setAttribute("role", "status");
    var list = el("ol", "lg-order-list"), items = r.v.map(function (v, i) {
      var li = el("li"), move = el("span", "lg-order-move");
      li.append(el("blockquote", "", v.q));
      [[-1, "↑", T.up], [1, "↓", T.down]].forEach(function (d) {
        var b = el("button", "", d[1]);
        b.type = "button";
        b.setAttribute("aria-label", d[2]);
        b.addEventListener("click", function () {
          var k = order.indexOf(i), to = k + d[0];
          if (to < 0 || to > 3) return;
          order[k] = order[to]; order[to] = i;
          draw();
          if (b.disabled) move.querySelector("button:not(:disabled)").focus(); else b.focus();
          status.textContent = fmt(T.moved, { n: to + 1 });
        });
        move.append(b);
      });
      li.append(move);
      return li;
    });
    var draw = function () {
      order.forEach(function (i, k) {
        list.append(items[i]);
        var b = items[i].querySelectorAll("button");
        b[0].disabled = k === 0;
        b[1].disabled = k === 3;
      });
    };
    var check = el("button", "button", T.check);
    check.type = "button";
    check.addEventListener("click", function () {
      var n = order.filter(function (i, k) { return i === k; }).length;
      var placed = order.map(function (i, k) { return i === k; }), were = order.slice();
      score.played++;
      if (n === 4) score.right++;
      try { localStorage.setItem("logia-in-order", JSON.stringify(score)); } catch (e) { /* storage blocked */ }
      order = [0, 1, 2, 3];
      draw();
      r.v.forEach(function (v, i) {
        items[i].className = "lg-era-" + v.e + (placed[were.indexOf(i)] ? " lg-order-right" : " lg-order-wrong");
        items[i].querySelector(".lg-order-move").remove();
        var who = el("p", "lg-order-who");
        who.append(el("b", "", v.n), " " + v.d + " · ", link(v.h, T.read));
        items[i].append(who);
      });
      status.textContent = n === 4 ? T.all : fmt(T.some, { n: n });
      check.remove();
      var foot = el("p", "lg-order-foot"), next = el("button", "button", T.next);
      next.type = "button";
      next.addEventListener("click", round);
      foot.append(next, link(r.h, fmt(T.every, { ref: r.r })), el("span", "lg-quiet", fmt(T.score, score)));
      app.append(foot);
      list.before(status);
      next.focus({ preventScroll: true });
    });
    app.append(head, el("p", "lg-order-end", T.first), list, el("p", "lg-order-end", T.last), status, check);
    draw();
  }
  app.append(el("p", "lg-quiet", T.loading));
  fetch("/in-order.json").then(function (r) { return r.json(); }).then(function (d) { rounds = d; round(); }).catch(function () {
    app.textContent = "";
    app.append(el("p", "lg-quiet", T.failed));
  });
})();
