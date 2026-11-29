# How the Isaiah commentaries were cut from their sources

The scripts that made `library/comments/<work>/ISA.json`, kept as a record,
like `../mark/`. They use the helpers in `../romans/` (`fetch_ccel.py` saved
the CCEL pages, `ccelparas.py` reads them, `chunk.py` packs entries) and are
run from the repository root. They are not part of the site build or CI.
Each work's `notes` in `library/works/` describes in words what its script
does.

- `build_henry.py`: Henry's exposition as `../mark/build_henry.py` cuts it,
  each section on the verses of the Bible text printed at its head, and
  each entry moved from English to the Open Word Bible's (Hebrew) verse
  numbers.
- `build_jfb.py`: Fausset's notes as `../1john/build_jfb.py` cuts them, moved
  to the Open Word Bible's verse numbers.
- `build_calvin.py`: Calvin's comments by the verse numbers he prints, a
  page a chapter.
