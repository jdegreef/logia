# How the 1 John commentaries were cut from their sources

The scripts that made `library/comments/<work>/1JN.json`, kept as a record,
like `../matthew/` and `../mark/`. They use the helpers in `../romans/`
(`fetch_ccel.py` saved the CCEL pages, `ccelparas.py` reads them, `chunk.py`
packs entries) and are run from the repository root. They are not part of the
site build or CI. Each work's `notes` in `library/works/` describes in words
what its script does.

- `build_augustine.py`: Augustine's Ten Homilies, each numbered section on
  the first verse of the homily's lesson that its footnotes cite.
- `build_henry.py`: the exposition John Reynolds wrote for Matthew Henry's
  commentary, as `../mark/build_henry.py` cuts Henry on Mark.
- `build_wesley.py`: one excerpt per verse note, whole.
- `build_jfb.py`: Fausset's notes by their verse numbers and the summaries
  that name verses.
