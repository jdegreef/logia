# How the Galatians commentaries were cut from their sources

The scripts that made `library/comments/<work>/GAL.json` for calvin-galatians
and chrysostom-galatians, kept as a record, like `../mark/`. They use the
helpers in `../romans/` (`fetch_ccel.py` saved the CCEL pages, `ccelparas.py`
reads them, `chunk.py` packs entries) and are run from the repository root.
They are not part of the site build or CI. Each work's `notes` in
`library/works/` describes in words what its script does.

- `build_calvin.py`: `../romans/build_calvin.py` with the book changed.
- `build_chrysostom.py`: the commentary by its 'Verse' headings and 'Ver.'
  marks.
- `build_henry.py`, `build_jfb.py`, `build_wesley.py`: the Colossians
  scripts with the book changed (CCEL mhc6 Gal, jfb xi.ix, notes i.x; JFB
  writes "Ga" for Galatians). Henry's Galatians is Joshua Bayes's
  completion.
