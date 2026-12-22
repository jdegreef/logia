"""Fill in each commentator's Wikidata item, English Wikipedia article and the
other English names Wikidata gives them ("Saint Augustine", "John of
Antioch"), through the Wikidata Query Service.

    python3 scripts/fetch_aliases.py          # every commentator
    python3 scripts/fetch_aliases.py calvin   # just these

The same rule as scripts/fetch_wikidata.py: a search for the commentator's
name is accepted only when exactly one result is a human (P31 = Q5) whose
year of death (P570) is the year in library/authors/<id>.json; anything
else is reported and left out. The query service is used because the
Wikidata API refuses repeated requests from shared addresses (HTTP 429).

The names (skos:altLabel, English) are kept in library/identifiers.json
under each author's "aliases", as Wikidata gives them, never typed; the
site shows a few of them and lists them all as schema.org alternateName,
so a search for "St Augustine" or "Saint John Chrysostom" finds the page.
An entry already in the file keeps its item; only its aliases are refreshed.
"""
import glob
import json
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "library", "identifiers.json")
ENDPOINT = "https://query.wikidata.org/sparql"
AGENT = "LogiaBuild/1.0 (https://logia.faith; https://github.com/jdegreef/logia)"
PAUSE = float(os.environ.get("LOGIA_WIKIDATA_PAUSE", "2"))

# One query for every name at once: the service allows few requests a minute.
SEARCH = """SELECT ?name ?item ?death ?article (GROUP_CONCAT(DISTINCT ?alt; SEPARATOR="\\t") AS ?alts) WHERE {
  VALUES ?name { %s }
  SERVICE wikibase:mwapi { bd:serviceParam wikibase:endpoint "www.wikidata.org"; wikibase:api "EntitySearch";
                           mwapi:search ?name; mwapi:language "en". ?item wikibase:apiOutputItem mwapi:item. }
  ?item wdt:P31 wd:Q5; wdt:P570 ?death.
  OPTIONAL { ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>. }
  OPTIONAL { ?item skos:altLabel ?alt. FILTER(LANG(?alt) = "en") }
} GROUP BY ?name ?item ?death ?article"""


def query(sparql):
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": sparql, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/sparql-results+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        rows = json.load(r)["results"]["bindings"]
    time.sleep(PAUSE)
    return rows


def main():
    data = json.load(open(PATH, encoding="utf-8"))
    authors = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "library", "authors", "*.json"))):
        a = json.load(open(p, encoding="utf-8"))
        authors[a["id"]] = a
    want = sys.argv[1:] or sorted(authors)
    rows = query(SEARCH % " ".join(json.dumps(authors[aid]["name"]) for aid in want))
    for aid in want:
        a = authors[aid]
        hits = {}
        for r in rows:
            if r["name"]["value"] == a["name"] and int(r["death"]["value"].lstrip("+")[:4]) == int(a["died"]):
                art = r.get("article", {}).get("value", "")
                hits[r["item"]["value"].rsplit("/", 1)[1]] = (
                    urllib.parse.unquote(art.rsplit("/wiki/", 1)[1]) if "/wiki/" in art else None,
                    [x for x in r.get("alts", {}).get("value", "").split("\t") if x])
        entry = data["authors"].get(aid, {})
        if entry.get("wikidata") and entry["wikidata"] not in hits:
            print(f"{aid}: {entry['wikidata']} was not found again; kept as it was")
            continue
        if not entry.get("wikidata") and len(hits) != 1:
            print(f"{aid}: {len(hits)} people named {a['name']!r} who died in {a['died']}; left out")
            continue
        q = entry.get("wikidata") or next(iter(hits))
        article, names = hits[q]
        entry = {"wikidata": q, "wikipedia": entry.get("wikipedia") or article or None}
        names = sorted(set(names) - {a["name"]})
        if names:
            entry["aliases"] = names
        data["authors"][aid] = entry
        print(f"{aid}: {q}, {len(names)} other names")
    data["authors"] = dict(sorted(data["authors"].items()))
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
