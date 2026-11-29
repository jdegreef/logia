// The header's budget: on a sample of pages and widths, the bar stays one
// row of its usual height with nothing cut off or spilling past its edge,
// the brand looks the same on every page at a width (it once lost its name
// on book pages only), and the header's HTML does not keep growing.
//
//   python3 scripts/build_site.py
//   npm install --no-save playwright@1.49.1 && npx playwright install chromium
//   node scripts/header_budget.js
//
// It serves site/ itself, so nothing else need be running.

const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const SITE = path.join(__dirname, "..", "site");
// Home, a book, a chapter, a verse, the longest book name on the site, a
// commentator and About. The long chapter is also loaded with the "back"
// pill showing (web/logia.js), the widest the bar gets.
const PAGES = ["/", "/rom/", "/jhn/3/", "/jhn/3/16/", "LONGEST", "/commentators/calvin/", "/about/"];
const WIDTHS = [390, 768, 941, 1024, 1100, 1180, 1181, 1259, 1260, 1280, 1440, 1512];
// Most pixels the bar may be tall (phones' bar is shorter), and most bytes
// of HTML in <header class="site"> on any page.
const MOST_HEIGHT = 66;
const MOST_BYTES = 27000;
const TYPES = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json",
  ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2", ".xml": "application/xml", ".txt": "text/plain" };

function serve() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const p = decodeURIComponent(req.url.split("?")[0]);
      let file = path.join(SITE, p);
      if (p.endsWith("/")) file = path.join(file, "index.html");
      if (!file.startsWith(SITE) || !fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
      res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
      fs.createReadStream(file).pipe(res);
    });
    server.listen(0, "127.0.0.1", () => resolve(server));
  });
}

// The chapter page whose book has the longest name, with its last chapter
// (the widest number): from the header's own book list.
function longest() {
  const html = fs.readFileSync(path.join(SITE, "jhn", "3", "index.html"), "utf8");
  const m = /<script type="application\/json" id="nav-data">([\s\S]*?)<\/script>/.exec(html);
  const books = JSON.parse(m[1].replace(/<\\\//g, "</")).books;
  let best = null;
  for (const [code, b] of Object.entries(books)) {
    const p = `/${code.toLowerCase()}/${b.n}/`;
    if (!fs.existsSync(path.join(SITE, p, "index.html"))) continue;
    if (!best || b.name.length > best.name.length) best = { p, name: b.name, n: b.n };
  }
  return best;
}

(async () => {
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}`;
  const long = longest();
  const pages = PAGES.map((p) => (p === "LONGEST" ? long.p : p)).filter((p) => fs.existsSync(path.join(SITE, p, "index.html")));
  const browser = await chromium.launch();
  let failed = 0;
  const fail = (msg) => { failed++; console.log("FAIL " + msg); };

  for (const p of pages) {
    const html = fs.readFileSync(path.join(SITE, p, "index.html"), "utf8");
    const head = /<header class="site"[\s\S]*?<\/header>/.exec(html);
    const bytes = head ? Buffer.byteLength(head[0]) : 0;
    if (bytes > MOST_BYTES) fail(`${p}: header ${bytes} bytes (budget ${MOST_BYTES})`);
  }

  for (const width of WIDTHS) {
    const ctx = await browser.newContext({ viewport: { width, height: 800 } });
    await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
    const brands = {};
    for (const p of pages) {
      const page = await ctx.newPage();
      if (p === long.p) {
        // As if the reader had followed a reference here from the longest
        // book's first chapter.
        await page.addInitScript((back) => {
          try { sessionStorage.setItem("logia-back", JSON.stringify(back)); } catch (e) { /* none */ }
        }, { from: p.replace(/\d+\/$/, "1/#v1"), label: `${long.name} ${long.n}:1`, hops: 0 });
      }
      await page.goto(base + p, { waitUntil: "load" });
      await page.waitForTimeout(200);
      const r = await page.evaluate(() => {
        const header = document.querySelector("header.site"), bar = header.querySelector(".bar");
        const box = bar.getBoundingClientRect();
        const shown = [...bar.querySelectorAll(".brand, .lg-where, .lg-back, .nav-list > li, .tools > *")]
          .filter((el) => el.offsetParent !== null && getComputedStyle(el).position !== "absolute" && el.getBoundingClientRect().width > 0);
        const out = shown.filter((el) => {
          const b = el.getBoundingClientRect();
          return b.left < box.left - 1 || b.right > box.right + 1 || b.top < box.top - 1 || b.bottom > box.bottom + 1;
        }).map((el) => el.className || el.tagName);
        const name = header.querySelector(".brand-name");
        return {
          height: Math.round(header.getBoundingClientRect().height),
          out,
          wide: document.documentElement.scrollWidth > document.documentElement.clientWidth,
          brand: name && getComputedStyle(name).display !== "none",
          back: !!header.querySelector(".lg-back"),
        };
      });
      const why = [];
      if (r.height > MOST_HEIGHT) why.push(`bar ${r.height}px tall (budget ${MOST_HEIGHT}px)`);
      if (r.out.length) why.push(`outside the bar: ${r.out.join(", ")}`);
      if (r.wide) why.push("the page scrolls sideways");
      if (p === long.p && width > 640 && !r.back) why.push("the back pill did not show");
      if (why.length) fail(`${width}px ${p}: ${why.join("; ")}`);
      else console.log(`ok   ${width}px ${p}: bar ${r.height}px${r.back ? ", with the back pill" : ""}`);
      brands[p] = r.brand;
      await page.close();
    }
    // Above phone widths, the brand shows its name on every page or none.
    const seen = new Set(Object.values(brands));
    if (width > 640 && seen.size > 1) {
      fail(`${width}px: the brand's name shows on some pages and not others: ` +
        Object.entries(brands).map(([p, on]) => `${p} ${on ? "shown" : "hidden"}`).join(", "));
    }
    await ctx.close();
  }
  await browser.close();
  server.close();
  if (failed) {
    console.error(`${failed} check(s) over the header's budget`);
    process.exit(1);
  }
})();
