# How Calvin on Jeremiah was cut from its sources

`build_calvin.py` made `library/comments/calvin-jeremiah/JER.json`, kept as a
record, like `../isaiah/`. The CCEL pages (calcom17-calcom21, a page a printed
section) were saved with `../romans/fetch_ccel.py`; the script reads them with
`../romans/ccelparas.py` and packs and places the entries with
`../nine/common.py`. Run it from the repository root. It is not part of the
site build or CI. The work's `notes` in `library/works/` describe in words
what it does. Henry and JFB on Jeremiah are cut by `../nine/`.
