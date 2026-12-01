// The creeds: two side by side, and a short creed's "Recite".
// Split from web/logia.js; loaded only by the pages that need it
// (JS_PARTS in scripts/build_site.py).
(function () {
  "use strict";
  // Two creeds side by side (/creeds/compare/): each is printed whole in a
  // hidden template; the two pickers copy the chosen ones into the columns.
  // ?a=<id> picks the left one (a creed page's "Compare" button).
  var cc = document.querySelector(".lg-cc");
  if (cc) {
    var ccShow = function () {
      ["a", "b"].forEach(function (k) {
        var id = document.getElementById("cc-" + k).value;
        var src = cc.querySelector('.lg-cc-doc[data-doc="' + id + '"]');
        var slot = cc.querySelector('[data-slot="' + k + '"]');
        slot.innerHTML = src ? src.innerHTML : "";
      });
    };
    var ccA = new URLSearchParams(location.search).get("a");
    var pickA = document.getElementById("cc-a"), pickB = document.getElementById("cc-b");
    if (ccA && pickA.querySelector('option[value="' + ccA + '"]')) {
      pickA.value = ccA;
      if (pickB.value === ccA) pickB.selectedIndex = pickB.selectedIndex ? 0 : 1;
    }
    pickA.addEventListener("change", ccShow);
    pickB.addEventListener("change", ccShow);
    ccShow();
  }

  // A short creed's "Recite": its articles one at a time, in large type
  // (a dialog; the arrow keys and the buttons move through them).
  var recite = document.querySelector("[data-recite]");
  var rd = document.querySelector(".lg-recite");
  if (recite && rd && rd.showModal) {
    var arts = Array.prototype.slice.call(document.querySelectorAll(".lg-creed-body .lg-creed-sec"));
    var at = 0;
    var rText = rd.querySelector(".lg-recite-text"), rN = rd.querySelector(".lg-recite-n");
    var rPrev = rd.querySelector("[data-recite-prev]"), rNext = rd.querySelector("[data-recite-next]");
    var rShow = function () {
      var sec = arts[at];
      var label = sec.querySelector(".lg-creed-label");
      rText.innerHTML = (label ? "<p class=\"lg-recite-label\">" + label.textContent + "</p>" : "") +
        sec.querySelector(".lg-text").innerHTML;
      rN.textContent = (at + 1) + " / " + arts.length;
      rPrev.disabled = at === 0;
      rNext.disabled = at === arts.length - 1;
    };
    var rGo = function (d) { at = Math.max(0, Math.min(arts.length - 1, at + d)); rShow(); };
    if (arts.length) {
      recite.hidden = false;
      recite.addEventListener("click", function () { at = 0; rShow(); rd.showModal(); });
      rPrev.addEventListener("click", function () { rGo(-1); });
      rNext.addEventListener("click", function () { rGo(1); });
      rd.querySelector("[data-recite-close]").addEventListener("click", function () { rd.close(); });
      rd.addEventListener("keydown", function (ev) {
        if (ev.key === "ArrowRight") { rGo(1); ev.preventDefault(); }
        if (ev.key === "ArrowLeft") { rGo(-1); ev.preventDefault(); }
      });
    }
  }
})();
