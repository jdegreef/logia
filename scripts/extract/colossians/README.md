# How the Colossians commentaries were cut from their sources

The scripts that made `library/comments/<work>/COL.json` for henry-colossians
(William Harris's completion of Henry), calvin-colossians, jfb-colossians,
wesley-colossians and chrysostom-colossians, kept as a record, like
`../philippians/`. They use the helpers in `../romans/` (`fetch_ccel.py` saved
the CCEL pages, `ccelparas.py` reads them, `chunk.py` packs entries) and are
run from the repository root. They are not part of the site build or CI.
Each work's `notes` in `library/works/` describes in words what its script
does.

- `build_henry.py`, `build_jfb.py`, `build_wesley.py`, `build_calvin.py`: the
  Philippians scripts with the book changed (CCEL mhc6 Col, jfb xi.xii,
  notes i.xiii, calcom42 v).
- `build_chrys.py`: Chrysostom's 12 homilies (NPNF 1.13), as the Philippians
  script cuts them, passing over the title that opens the first page.
