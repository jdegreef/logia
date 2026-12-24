# How the Revelation commentaries were cut from their sources

The scripts that made `library/comments/<work>/REV.json` for henry-revelation
(William Tong's completion of Henry), jfb-revelation, wesley-revelation,
victorinus-revelation and rossetti-revelation, kept as a record, like `../philippians/`. They use the
helpers in `../romans/` (`fetch_ccel.py` saved the CCEL pages, `ccelparas.py`
reads them, `chunk.py` packs entries) and are run from the repository root.
They are not part of the site build or CI. Each work's `notes` in
`library/works/` describes in words what its script does.

- `build_henry.py`, `build_jfb.py`: the Philippians scripts with the book
  changed (CCEL mhc6 Rev, jfb xi.xxvii).
- `build_wesley.py`: the Philippians script, except that Wesley's long notes
  (13:1 runs to about 3,700 words) are packed into entries of about 350 words.
- `build_victorinus.py`: Victorinus of Pettau (ANF 7), each numbered lemma on
  its verse, a page a chapter.
- `build_rossetti.py`: Christina Rossetti's The Face of the Deep (SPCK,
  1893), from the archive.org OCR saved by `../romans/fetch_scan.py`. The
  printed KJV verses are found by their numbers and measured against the
  KJV's words (the KJV file `scripts/audit_library.py` pins); the comment
  after them is on those verses.
