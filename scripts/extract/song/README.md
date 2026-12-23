# How the Song of Songs commentaries were cut from their sources

The scripts that made `library/comments/<work>/SNG.json`, kept as a record,
like `../job/`. They use the helpers in `../romans/` (`fetch_ccel.py` saved
the CCEL pages, `ccelparas.py` reads them, `chunk.py` packs entries) and are
run from the repository root. They are not part of the site build or CI.
Each work's `notes` in `library/works/` describes in words what its script
does.

- `build_henry.py`: Henry's exposition as `../job/build_henry.py` cuts it,
  each section on the verses of the Bible text printed at its head, and
  each entry moved from English to the Open Word Bible's (Hebrew) verse
  numbers (English 6:13 is 7:1).
- `build_jfb.py`: Fausset's notes as `../job/build_jfb.py` cuts them,
  moved to the Open Word Bible's verse numbers.
