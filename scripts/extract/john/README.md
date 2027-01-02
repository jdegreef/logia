# How the John commentaries were cut from their sources

The scripts that made `library/comments/<work>/JHN.json`, kept as a record,
like `../colossians/`. They use the helpers in `../romans/` (`fetch_ccel.py`
saved the CCEL pages, `ccelparas.py` reads them, `chunk.py` packs entries)
and are run from the repository root. They are not part of the site build or
CI. Each work's `notes` in `library/works/` describes in words what its
script does. (The earlier John works were cut before these records were
kept.)

- `build_jfb.py`: David Brown's part of Jamieson-Fausset-Brown, the
  Colossians script with the book changed (CCEL jfb xi.iv; JFB writes "Joh").
