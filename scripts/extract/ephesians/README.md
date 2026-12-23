# How the Ephesians commentaries were cut from their sources

The scripts that made `library/comments/<work>/EPH.json` for henry-ephesians
(Samuel Rosewell's completion of Henry), calvin-ephesians, jfb-ephesians,
wesley-ephesians, chrysostom-ephesians and spurgeon-ephesians, kept as a record, like
`../1corinthians/`. They use the helpers in `../romans/` (`fetch_ccel.py`
saved the CCEL pages, `ccelparas.py` reads them, `chunk.py` packs entries) and
are run from the repository root. They are not part of the site build or CI.
Each work's `notes` in `library/works/` describes in words what its script
does.

- `build_henry.py`, `build_jfb.py`, `build_wesley.py`: the 1 Corinthians
  scripts with the book changed (CCEL mhc6 Eph, jfb xi.x, notes i.xi).
- `build_calvin.py`: the 1 Corinthians script reading CCEL calcom41 iv, a
  page a section, in order of chapter and section.
- `build_chrys.py`: Chrysostom's 24 homilies (NPNF 1.13), as the 1 Corinthians
  script cuts them. Their headings read 'Chapter I. Verses 1–2' or
  'Ephesians iv. 4–7', and several homilies open on the same verse, so a
  homily runs at least to the last verse its own heading names.
- `build_spurgeon.py`: Spurgeon's 65 sermons on texts from Ephesians (CCEL
  spurgeon/sermons03-62, the pages each volume's Index of Scripture
  Commentary lists under Ephesians), each sermon whole on the verses of its
  text.
