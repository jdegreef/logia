"""fetch_pearse.py WORK URLBASE NAME... : save each page of Roger Pearse's "Early Church Fathers -
Additional Texts" (mirrored on CCEL under pearse/morefathers/files/) whole, as served, under
sources/WORK/NAME, and add manifest rows. Pearse puts his transcriptions in the public domain."""
import hashlib, json, os, subprocess, sys, time
ROOT = os.environ.get("LOGIA", "/home/user/logia")
work, base, names = sys.argv[1], sys.argv[2], sys.argv[3:]
man_path = os.path.join(ROOT, "sources", "manifest.json")
man = json.load(open(man_path, encoding="utf-8"))
os.makedirs(os.path.join(ROOT, "sources", work), exist_ok=True)
for name in names:
    url, rel = f"{base}{name}", f"sources/{work}/{name}"
    for attempt in range(4):
        r = subprocess.run(["curl", "-sSf", url], capture_output=True)
        if r.returncode == 0 and r.stdout:
            break
        time.sleep(2 ** attempt)
    else:
        sys.exit(f"failed {url}")
    open(os.path.join(ROOT, rel), "wb").write(r.stdout)
    row = {"path": rel, "work": work, "url": url, "retrieved": time.strftime("%Y-%m-%d"), "kind": "digital",
           "download_sha256": hashlib.sha256(r.stdout).hexdigest(),
           "extract": "The whole page, as served."}
    man["files"] = [f for f in man["files"] if f["path"] != rel] + [row]
    print(rel, len(r.stdout))
open(man_path, "w", encoding="utf-8").write(json.dumps(man, ensure_ascii=False, indent=1))
