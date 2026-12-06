# How the Acts commentaries were cut from their sources

The scripts that made `library/comments/<work>/ACT.json` for henry-acts, jfb-acts,
wesley-acts, calvin-acts and chrysostom-acts, kept as a record, like `../mark/`.
They use the helpers in `../romans/` (`fetch_ccel.py` saved the CCEL pages,
`ccelparas.py` reads them, `chunk.py` packs entries) and are run from the
repository root. They are not part of the site build or CI. Each work's `notes`
in `library/works/` describes in words what its script does.

- `build_henry.py`, `build_jfb.py`, `build_wesley.py`: the Mark scripts with the
  book changed. A range past a chapter's end (CCEL's `Bible:Acts.26.24-Acts.26.44`,
  or the KJV's 19:41, which the Open Word Bible numbers 19:40) ends at the
  chapter's last verse. Brown's notes on Acts have no Mark-style subheadings, so a
  cross-reference such as "(Ac 22:4)" in a note does not move it.
- `build_calvin.py`: the Romans script with the book changed (CCEL calcom36-37).
- `build_chrys.py`: Chrysostom's 55 homilies (NPNF 1.11). They print no verse
  marks, so an entry starts where the translator names a verse after a quotation
  ("(v. 37.)") or where a paragraph opens with a quotation matched against the
  KJV text Henry prints; the closing exhortation is left out.
