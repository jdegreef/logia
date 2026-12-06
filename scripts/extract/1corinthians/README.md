# How the 1 Corinthians commentaries were cut from their sources

The scripts that made `library/comments/<work>/1CO.json` for henry-1corinthians
(Simon Browne's completion of Henry), calvin-1corinthians, jfb-1corinthians,
wesley-1corinthians and chrysostom-1corinthians, kept as a record, like `../acts/`.
They use the helpers in `../romans/` (`fetch_ccel.py` saved the CCEL pages,
`ccelparas.py` reads them, `chunk.py` packs entries) and are run from the
repository root. They are not part of the site build or CI. Each work's `notes`
in `library/works/` describes in words what its script does.

- `build_henry.py`, `build_jfb.py`, `build_wesley.py`, `build_calvin.py`: the Acts
  scripts with the book changed (CCEL mhc6 iCor, jfb xi.vii, notes i.viii, and
  calcom39-40, where Calvin's 1 Corinthians 15-16 open the second volume).
- `build_chrys.py`: Chrysostom's 44 homilies (NPNF 1.12). Unlike the homilies on
  Acts they print verse marks ('Ver. 5.', 'Chap. x. ver. 1.', 'C. vi. ver. 1.'),
  which open entries; a paragraph that opens with a quotation of a later verse,
  matched against the King James text Henry prints, does too.

CCEL marks every bare reference on Henry's 1 Corinthians 11 and 12 (pages
mhc6.iCor.xii and xiii) as Romans; `MISMARKED` in `scripts/find_refs.py` reads
them as 1 Corinthians.
