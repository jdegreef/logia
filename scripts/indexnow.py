"""IndexNow: tell Bing (and Yandex, Seznam, Naver) which pages changed in a
deploy, so they fetch them within hours. Bing's index is the one ChatGPT
search and Copilot read from. No account is needed: the key below is public
by design, and the build serves it at /<key>.txt to prove the site is ours.

The build writes /indexnow.json: the commit it was built from, and for each
page in the sitemaps a short digest of its title, description and <main>
(not the header and footer, which change with every asset). When Render
reports a deploy of main live, .github/workflows/indexnow.yml runs

    python3 scripts/indexnow.py submit sent.json

which sends the pages whose digest differs from sent.json (the manifest the
last run sent, kept as a workflow artifact; every page when there is none),
then writes the live manifest to sent.json for the next run.

The job runs on Render's deployment status, not on the push: Render deploys
main only once every check on the commit has passed, so a check that waited
for the deploy would hold the deploy back for good.
"""

import hashlib
import json
import os
import re
import sys
import time
import urllib.request

SITE_URL = "https://logia.faith"
KEY = "fee9a037ef50b35ae81725853a831707"
ENDPOINT = "https://api.indexnow.org/indexnow"
BATCH = 10000                     # the most URLs IndexNow takes in one request


def digest(html):
    """A short digest of what a search engine indexes on a page."""
    head = html.split("</head>", 1)[0]
    keep = re.findall(r"<title>.*?</title>|<meta name=\"description\"[^>]*>", head)
    m = re.search(r"<main\b.*?</main>", html, re.S)
    text = "".join(keep) + (m[0] if m else html)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def manifest(site, paths, commit):
    """{"commit": ..., "pages": {path: digest}} for the pages given."""
    pages = {}
    for p in paths:
        f = os.path.join(site, p.strip("/"), "index.html")
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                pages[p] = digest(fh.read())
    return {"commit": commit, "pages": pages}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "logia-indexnow"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def changed(old, new):
    """The paths whose page is new or different."""
    before = old.get("pages", {})
    return sorted(p for p, d in new["pages"].items() if before.get(p) != d)


def submit(urls):
    for i in range(0, len(urls), BATCH):
        body = json.dumps({"host": SITE_URL.split("//")[1], "key": KEY, "keyLocation": f"{SITE_URL}/{KEY}.txt",
                           "urlList": urls[i:i + BATCH]}).encode()
        req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"IndexNow: sent {len(urls[i:i + BATCH])} URLs, HTTP {r.status}")


# A page of each kind that must answer once a deploy is live.
SMOKE = ("/", "/jhn/3/", "/jhn/3/16/", "/search/", "/readings/", "/commentators/", "/works/", "/favicon.ico")


def smoke():
    """After a deploy: each page in SMOKE answers 200, and the home page
    names the build it came from."""
    bad = []
    for p in SMOKE:
        req = urllib.request.Request(f"{SITE_URL}{p}?t={int(time.time())}", headers={"User-Agent": "logia-indexnow"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 200:
                    bad.append(f"{p} {r.status}")
                elif p == "/" and b'name="logia-build"' not in r.read():
                    bad.append("/ has no logia-build tag")
        except Exception as err:
            bad.append(f"{p} {err}")
    if bad:
        sys.exit("The live site is up but these pages fail: " + "; ".join(bad))
    print(f"Live site checked: {len(SMOKE)} pages answer")


def main():
    cmd, path = sys.argv[1], sys.argv[2]
    if cmd != "submit":
        sys.exit(f"unknown command {cmd}: use submit <manifest last sent>")
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    except FileNotFoundError:                   # the first run: every page is sent
        print(f"no manifest at {path}; every page will be sent")
        old = {}
    want = os.environ.get("DEPLOY_SHA") or os.environ.get("GITHUB_SHA", "")
    new, seen = {}, "nothing (no /indexnow.json)"
    for _ in range(15):                         # Render says it is live; allow the CDN 10 minutes
        try:
            new = fetch(f"{SITE_URL}/indexnow.json?t={int(time.time())}")
            seen = new.get("commit") or "a build with no commit"
        except Exception as err:
            new, seen = {}, f"nothing ({err})"
        # This deploy's build, or a later one if deploys came close together.
        moved = bool(new) and new.get("commit") not in (old.get("commit"), None)
        if new and (not want or new.get("commit") == want or moved):
            break
        time.sleep(40)
    else:
        sys.exit(f"Render reported {want} live, but after 10 minutes logia.faith still serves {seen}. "
                 "Nothing was sent to IndexNow.")
    smoke()
    urls = [SITE_URL + p for p in changed(old, new)]
    if urls:
        submit(urls)
    else:
        print("IndexNow: no page changed")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(new, f)


if __name__ == "__main__":
    main()
