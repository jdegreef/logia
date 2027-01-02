// Measure the search box (web/logia.js) against tests/search/queries.json:
// how often the first suggestion leads where it should, by kind of query.
// Reads the built site's /search.json, so run scripts/build_site.py first.
//
//     node scripts/search_eval.js            // the score, and what missed
//     node scripts/search_eval.js --check    // exit 1 below docs/search-eval.json's floor
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const root = path.join(__dirname, "..");
const data = fs.readFileSync(path.join(root, "site", "search.json"), "utf8");
const holder = { textContent: data };
const sandbox = {
  window: {}, console, setTimeout, URLSearchParams,
  document: { getElementById: (id) => (id === "search-data" ? holder : null), querySelectorAll: () => [], querySelector: () => null,
              addEventListener: () => {}, body: { appendChild: () => {} }, createElement: () => ({ setAttribute() {} }) },
  location: { pathname: "/", search: "", hash: "" }, localStorage: { getItem: () => null, setItem: () => {} },
  addEventListener: () => {}, fetch: () => new Promise(() => {}), matchMedia: () => ({ matches: false }),
};
sandbox.window = sandbox;
vm.createContext(sandbox);
sandbox.navigator = { userAgent: "node" };
try {
  vm.runInContext(fs.readFileSync(path.join(root, "web", "logia.js"), "utf8"), sandbox);
} catch (err) {
  // The rest of the page script needs a browser; the search is set up first.
  if (!sandbox.LogiaSearch) throw err;
}
const S = sandbox.LogiaSearch;
const set = JSON.parse(fs.readFileSync(path.join(root, "tests", "search", "queries.json"), "utf8")).queries;
const by = {}, missed = [];
let hit = 0;
for (const x of set) {
  const got = S.suggest(x.q);
  const first = got[0] ? got[0].href : "";
  const ok = first === x.href;
  by[x.kind] = by[x.kind] || [0, 0];
  by[x.kind][1]++;
  if (ok) { hit++; by[x.kind][0]++; } else missed.push(`${x.kind}: ${JSON.stringify(x.q)} -> ${first || "(nothing)"}, not ${x.href}`);
}
const score = hit / set.length;
console.log(`${hit} of ${set.length} queries lead first where they should (${(100 * score).toFixed(1)}%)`);
for (const k of Object.keys(by).sort()) console.log(`  ${k}: ${by[k][0]}/${by[k][1]}`);
const floorFile = path.join(root, "docs", "search-eval.json");
if (process.argv.includes("--check")) {
  const floor = JSON.parse(fs.readFileSync(floorFile, "utf8")).floor;
  if (score < floor) {
    missed.slice(0, 40).forEach((m) => console.log("  " + m));
    console.log(`below the floor of ${(100 * floor).toFixed(1)}% in docs/search-eval.json`);
    process.exit(1);
  }
} else {
  missed.slice(0, 80).forEach((m) => console.log("  " + m));
}
