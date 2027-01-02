# How Keil on Exodus was cut from its sources

`build_keil.py` made `library/comments/keil-exodus/EXO.json`, kept as a
record, like `../jeremiah/`. The two archive.org OCR texts were saved with
`../romans/fetch_scan.py`; the script uses `../romans/garble.py` (the English
vocabulary), `../romans/chunk.py` and `../nine/common.py` (packing, and moving
each entry to the Open Word Bible's verse numbers). Run it from the
repository root. It is not part of the site build or CI. The work's `notes`
in `library/works/` describe in words what it does. Henry and JFB on Exodus
are cut by `../nine/`.
