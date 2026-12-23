# How the Philippians commentaries were cut from their sources

The scripts that made `library/comments/<work>/PHP.json` for henry-philippians
(William Harris's completion of Henry), calvin-philippians, jfb-philippians,
wesley-philippians and chrysostom-philippians, kept as a record, like
`../ephesians/`. They use the helpers in `../romans/` (`fetch_ccel.py` saved
the CCEL pages, `ccelparas.py` reads them, `chunk.py` packs entries) and are
run from the repository root. They are not part of the site build or CI.
Each work's `notes` in `library/works/` describes in words what its script
does.

- `build_henry.py`, `build_jfb.py`, `build_wesley.py`, `build_calvin.py`: the
  Ephesians scripts with the book changed (CCEL mhc6 Phi, jfb xi.xi,
  notes i.xii, calcom42 iv).
- `build_chrys.py`: Chrysostom's 15 homilies (NPNF 1.13), as the Ephesians
  script cuts them, except that a verse mark may reach into the verses the
  next homily's heading names.
