// /tonight/: a whole homily for this evening. /tonight.json lists them
// (tonight_texts in scripts/build_extra.py); the day picks one, the same for
// everyone, from those that fit the time chosen.
(function () {
  "use strict";
  var app = document.getElementById("tonight-app"), T = JSON.parse(app.getAttribute("data-ui")), STEP = +app.getAttribute("data-stride");
  var times = app.querySelector(".lg-tonight-times"), out = app.querySelector(".lg-tonight-out"), more = app.querySelector(".lg-tonight-next");
  var from = app.getAttribute("data-epoch").split("-"), now = new Date();
  var day = Math.round((Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) - Date.UTC(+from[0], +from[1] - 1, +from[2])) / 864e5);
  var texts = [], most = 0, turn = 0;
  function el(tag, cls, text) {
    var x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text != null) x.textContent = text;
    return x;
  }
  function draw() {
    var fit = most ? texts.filter(function (x) { return x.m <= most; }) : texts;
    out.textContent = "";
    more.hidden = fit.length < 2;
    if (!fit.length) { out.append(el("p", "", T.none)); return; }
    // The step shares no factor with the list's length but by chance; a
    // turn more then still moves on, from the next one along.
    var x = fit[((day + turn) * STEP + (fit.length % STEP ? 0 : turn)) % fit.length];
    var card = el("article", "lg-tonight-card lg-era-" + x.e), min = el("p", "lg-tonight-min"), box = el("div"), h = el("h2"), a = el("a", "", x.t), go = el("a", "button", T.read), p = el("p");
    min.append(el("b", "", x.m), " " + T.minutes);
    a.href = go.href = x.h;
    h.append(a);
    p.append(go);
    box.append(h, el("p", "lg-quiet", x.a + " (" + x.d + ") · " + x.r), el("p", "lg-tonight-open", x.o), p);
    card.append(min, box);
    out.append(card);
  }
  fetch("/tonight.json").then(function (r) { return r.json(); }).then(function (d) {
    texts = d;
    times.hidden = false;
    times.addEventListener("click", function (e) {
      var b = e.target.closest("[data-max]");
      if (!b) return;
      most = +b.getAttribute("data-max"); turn = 0;
      times.querySelectorAll("[data-max]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      draw();
    });
    more.addEventListener("click", function () { turn++; draw(); });
    draw();
  }).catch(function () { /* the page's own homily stays */ });
})();
