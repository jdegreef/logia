// A picture of every kind of page, on a phone and a laptop, so a layout that
// a change breaks can be seen before it merges. CI runs it on each pull
// request and keeps the pictures as the run's "screenshots" artifact, with a
// contact sheet (index.html) to look through; it checks nothing itself.
//
//   python3 scripts/build_site.py
//   npm install --no-save playwright@1.49.1 && npx playwright install chromium
//   node scripts/screenshots.js [out folder, default shots/]
//
// It serves site/ itself, as scripts/a11y_audit.js does.

const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const SITE = path.join(__dirname, "..", "site");
const OUT = path.resolve(process.argv[2] || path.join(__dirname, "..", "shots"));
// One page of each template, named for the contact sheet.
const PAGES = [["home", "/"], ["read", "/read/"], ["book", "/jhn/"], ["chapter", "/jhn/3/"], ["chapter-text-only", "/num/1/"],
  ["verse", "/jhn/3/16/"], ["passage", "/jhn/1/1-18/"], ["side-by-side", "/jhn/3/side-by-side/"], ["commentators", "/commentators/"],
  ["commentator", "/commentators/calvin/"], ["works", "/works/"], ["work", "/works/chrysostom/"], ["work-chapter", "/works/calvin/jhn/3/"],
  ["homily", "/works/chrysostom/24/"], ["differ", "/differ/matthew-16-rock/"], ["differ-index", "/differ/"], ["topics", "/topics/"],
  ["topic", "/topics/baptism/"], ["glossary", "/glossary/"], ["creeds", "/creeds/"], ["creed", "/creeds/apostles/"],
  ["readings", "/readings/"], ["search", "/search/?q=grace"], ["explore", "/explore/"], ["most-discussed", "/jhn/most-discussed/"],
  ["who-names-whom", "/who-names-whom/"], ["people", "/people/"], ["person", "/people/arius/"], ["answers", "/answers/"],
  ["answer", "/answers/melchizedek/"], ["plans", "/plans/"], ["quiz", "/quiz/"], ["about", "/about/"], ["open-data", "/open-data/"],
  ["words", "/words/"], ["not-found", "/404.html"]];
const SIZES = [["phone", { width: 390, height: 844 }, 2], ["laptop", { width: 1366, height: 860 }, 1]];
const TALL = 2600;   // the top of a long page is enough to see its layout
const TYPES = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json",
  ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".xml": "application/xml" };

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

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch();
  const rows = [];
  for (const [name, url] of PAGES) {
    const cells = [];
    for (const [size, viewport, scale] of SIZES) {
      const page = await browser.newPage({ viewport, deviceScaleFactor: scale });
      let note = "";
      try {
        const res = await page.goto(base + url, { waitUntil: "load" });
        if (!res || res.status() !== 200) note = `HTTP ${res ? res.status() : "?"}`;
        await page.waitForTimeout(300);
        const height = Math.min(TALL, await page.evaluate(() => document.documentElement.scrollHeight));
        const file = `${name}-${size}.jpg`;
        await page.screenshot({ path: path.join(OUT, file), type: "jpeg", quality: 70, clip: { x: 0, y: 0, width: viewport.width, height } });
        cells.push(`<figure><a href="${file}"><img src="${file}" loading="lazy" alt=""></a><figcaption>${size}${note ? " · " + note : ""}</figcaption></figure>`);
      } catch (err) {
        cells.push(`<figure><figcaption>${size} · failed: ${String(err.message).slice(0, 120)}</figcaption></figure>`);
      }
      await page.close();
    }
    rows.push(`<section><h2>${name} <code>${url}</code></h2>${cells.join("")}</section>`);
    process.stdout.write(".");
  }
  await browser.close();
  server.close();
  fs.writeFileSync(path.join(OUT, "index.html"), `<!doctype html><meta charset="utf-8"><title>Logia screenshots</title>
<style>body{font:14px system-ui;margin:1rem}section{margin:0 0 2rem}figure{display:inline-block;vertical-align:top;margin:0 1rem 0 0}
img{max-height:520px;border:1px solid #ccc}h2{font-size:1rem}</style><h1>Every template, phone and laptop</h1>${rows.join("\n")}`);
  console.log(`\n${PAGES.length * SIZES.length} pictures in ${OUT}`);
})();
