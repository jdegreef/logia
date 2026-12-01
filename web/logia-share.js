// Pictures to share (1200 x 630), drawn on a canvas from the page as it
// stands: the verse of the day (home) and a topic.
// Split from web/logia.js; loaded only by the pages that need it
// (JS_PARTS in scripts/build_site.py).
(function () {
  "use strict";
  var fmt = function (s, vals) { return s.replace(/\{(\w+)\}/g, function (_, k) { return vals[k] !== undefined ? vals[k] : ""; }); };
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

  // The verse of the day as a picture to share (1200 x 630): the verse, the
  // first words of its three voices with their names, and logia.faith,
  // drawn from the card as it stands; shared where the device can, else saved.
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-votd-image]");
    if (!b) return;
    var panel = b.closest(".lg-votd-panel"), c = document.createElement("canvas");
    c.width = 1200; c.height = 630;
    var x = c.getContext("2d"), serif = getComputedStyle(document.documentElement).getPropertyValue("--serif").trim() || "Georgia, serif";
    var lines = function (text, width, max) {
      var out = [], line = "";
      text.split(/\s+/).forEach(function (w) {
        var t = line ? line + " " + w : w;
        if (x.measureText(t).width > width && line) { out.push(line); line = w; } else line = t;
      });
      if (line) out.push(line);
      if (out.length > max) { out = out.slice(0, max); out[max - 1] = out[max - 1].replace(/\s*\S*$/, "") + " …"; }
      return out;
    };
    x.fillStyle = "#f9f4ea"; x.fillRect(0, 0, 1200, 630);
    x.fillStyle = "#9c6f1e"; x.fillRect(0, 0, 1200, 10);
    x.fillStyle = "#2b2318"; x.font = "34px " + serif;
    var verse = lines(panel.querySelector(".votd-text").textContent.trim(), 1040, 3);
    verse.forEach(function (l, i) { x.fillText(l, 80, 90 + i * 46); });
    var y = 90 + verse.length * 46 + 4;
    x.font = "600 24px system-ui, sans-serif"; x.fillStyle = "#9c6f1e";
    x.fillText(panel.querySelector(".votd-ref").textContent.trim(), 80, y);
    [].slice.call(panel.querySelectorAll(".lg-vv > li")).slice(0, 3).forEach(function (li, i) {
      var left = 80 + i * 360, top = y + 64;
      var who = li.querySelector(".lg-vv-who b").textContent.trim();
      // Each voice under a small seal of their initials, as on the site.
      var ini = who.split(/\s+/).filter(function (w) { return /^[A-Z]/.test(w); }).slice(0, 2).map(function (w) { return w[0]; }).join("");
      x.beginPath(); x.arc(left + 18, top - 8, 20, 0, 2 * Math.PI); x.fillStyle = "#9c6f1e"; x.fill();
      x.beginPath(); x.arc(left + 18, top - 8, 16, 0, 2 * Math.PI); x.strokeStyle = "#f9f4ea"; x.lineWidth = 1.5; x.stroke();
      x.fillStyle = "#f9f4ea"; x.font = "600 15px " + serif; x.textAlign = "center"; x.fillText(ini, left + 18, top - 3); x.textAlign = "left";
      x.fillStyle = "#2b2318"; x.font = "600 24px " + serif;
      x.fillText(who, left + 48, top);
      x.font = "21px " + serif; x.fillStyle = "#4a4034";
      lines(li.querySelector(".lg-vv-text").textContent.trim(), 320, 7).forEach(function (l, j) { x.fillText(l, left, top + 38 + j * 30); });
    });
    x.font = "24px system-ui, sans-serif"; x.fillStyle = "#6f6350";
    x.fillText("logia.faith", 1120 - x.measureText("logia.faith").width, 600);
    x.font = "28px " + serif; x.fillStyle = "#9c6f1e";
    x.fillText("\u2767", 1120 - x.measureText("logia.faith").width - 40, 601);
    var ref = panel.querySelector(".votd-ref");
    c.toBlob(function (blob) {
      if (!blob) return;
      var name = "logia-" + ref.textContent.trim().replace(/[^A-Za-z0-9]+/g, "-").toLowerCase() + ".png";
      var file = window.File ? new File([blob], name, { type: "image/png" }) : null;
      if (file && navigator.canShare && navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file], url: ref.href }).catch(function () {});
        return;
      }
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
      say(b.getAttribute("data-votd-image"));
    }, "image/png");
  });

  // A topic as a picture to share (1200 x 630): its title, its passages
  // with their references, and the voices heard on them, from the page.
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-topic-image]");
    if (!b) return;
    var c = document.createElement("canvas"); c.width = 1200; c.height = 630;
    var x = c.getContext("2d"), serif = getComputedStyle(document.documentElement).getPropertyValue("--serif").trim() || "Georgia, serif";
    var fit = function (text, width) {
      while (x.measureText(text).width > width && text.length > 4) text = text.replace(/\s*\S+$/, "") + "…";
      return text;
    };
    x.fillStyle = "#f9f4ea"; x.fillRect(0, 0, 1200, 630);
    x.fillStyle = "#9c6f1e"; x.fillRect(0, 0, 1200, 10);
    x.fillStyle = "#2b2318"; x.font = "600 52px " + serif;
    var title = document.querySelector("h1").textContent.trim();
    x.fillText(fit(title, 1040), 80, 110);
    var items = [].slice.call(document.querySelectorAll("#items section.lg-voice")).slice(0, 6);
    items.forEach(function (sec, i) {
      var y = 180 + i * 52, h3 = sec.querySelector("h3"), ref = sec.querySelector(".lg-vmeta");
      x.font = "600 22px system-ui, sans-serif"; x.fillStyle = "#9c6f1e";
      x.fillText(String(i + 1), 80, y);
      x.font = "28px " + serif; x.fillStyle = "#2b2318";
      var label = h3 ? h3.textContent.replace(/^\s*\d+\s*/, "").trim() : "";
      x.fillText(fit(label, 640), 116, y);
      x.font = "22px system-ui, sans-serif"; x.fillStyle = "#6f6350";
      if (ref) x.fillText(fit(ref.textContent.trim(), 330), 790, y);
    });
    x.font = "21px " + serif; x.fillStyle = "#4a4034";
    var heard = fmt(b.getAttribute("data-heard"), { names: b.getAttribute("data-names") }), line = "", lines = [];
    heard.split(/\s+/).forEach(function (w) {
      var t = line ? line + " " + w : w;
      if (x.measureText(t).width > 860 && line) { lines.push(line); line = w; } else line = t;
    });
    if (line) lines.push(line);
    lines.slice(0, 2).forEach(function (l, i) { x.fillText(l, 80, 530 + i * 30); });
    x.font = "24px system-ui, sans-serif"; x.fillStyle = "#6f6350";
    x.fillText("logia.faith", 1120 - x.measureText("logia.faith").width, 600);
    c.toBlob(function (blob) {
      if (!blob) return;
      var name = "logia-" + location.pathname.replace(/^\/|\/$/g, "").replace(/[^a-z0-9]+/gi, "-") + ".png";
      var file = window.File ? new File([blob], name, { type: "image/png" }) : null;
      if (file && navigator.canShare && navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file], url: location.href }).catch(function () {});
        return;
      }
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
      say(b.getAttribute("data-topic-image"));
    }, "image/png");
  });

  // A Sunday's page as a picture to share (1200 x 630): the day, its date
  // and year, its readings, and the voices heard on them, from the page.
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-sunday-image]");
    if (!b) return;
    var c = document.createElement("canvas"); c.width = 1200; c.height = 630;
    var x = c.getContext("2d"), serif = getComputedStyle(document.documentElement).getPropertyValue("--serif").trim() || "Georgia, serif";
    var fit = function (text, width) {
      while (x.measureText(text).width > width && text.length > 4) text = text.replace(/\s*\S+$/, "") + "…";
      return text;
    };
    // The season's colour along the top, as the page shows it.
    var band = getComputedStyle(document.querySelector(".lg-sunday-page")).getPropertyValue("--cy").trim() || "#9c6f1e";
    x.fillStyle = "#f9f4ea"; x.fillRect(0, 0, 1200, 630);
    x.fillStyle = band; x.fillRect(0, 0, 1200, 10);
    x.font = "600 22px system-ui, sans-serif"; x.fillStyle = "#9c6f1e";
    x.fillText(fit(b.getAttribute("data-when"), 1040), 80, 70);
    x.fillStyle = "#2b2318"; x.font = "600 48px " + serif;
    x.fillText(fit(document.querySelector("h1").textContent.trim(), 1040), 80, 132);
    var rows = [].slice.call(document.querySelectorAll(".lg-sunday-page section.lg-voice")).slice(0, 6);
    rows.forEach(function (sec, i) {
      var y = 200 + i * 50, label = sec.querySelector(".label"), h2 = sec.querySelector("h2 a") || sec.querySelector("h2");
      x.font = "600 18px system-ui, sans-serif"; x.fillStyle = "#6f6350";
      x.fillText(fit(label ? label.textContent.trim().toUpperCase() : "", 170), 80, y);
      x.font = "30px " + serif; x.fillStyle = "#2b2318";
      x.fillText(fit(h2 ? h2.textContent.trim() : "", 840), 260, y);
    });
    x.font = "21px " + serif; x.fillStyle = "#4a4034";
    var heard = fmt(b.getAttribute("data-heard"), { names: b.getAttribute("data-names") }), line = "", lines = [];
    heard.split(/\s+/).forEach(function (w) {
      var t = line ? line + " " + w : w;
      if (x.measureText(t).width > 860 && line) { lines.push(line); line = w; } else line = t;
    });
    if (line) lines.push(line);
    lines.slice(0, 2).forEach(function (l, i) { x.fillText(l, 80, 530 + i * 30); });
    x.font = "24px system-ui, sans-serif"; x.fillStyle = "#6f6350";
    x.fillText("logia.faith", 1120 - x.measureText("logia.faith").width, 600);
    c.toBlob(function (blob) {
      if (!blob) return;
      var name = "logia-" + location.pathname.replace(/^\/|\/$/g, "").replace(/[^a-z0-9]+/gi, "-") + ".png";
      var file = window.File ? new File([blob], name, { type: "image/png" }) : null;
      if (file && navigator.canShare && navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file], url: location.href }).catch(function () {});
        return;
      }
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
      say(b.getAttribute("data-sunday-image"));
    }, "image/png");
  });
})();
