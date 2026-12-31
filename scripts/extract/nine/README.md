# How the commentaries on nine books were cut from their sources

The scripts that made `library/comments/<work>/<BOOK>.json` for 2 Corinthians,
1 Peter, Jeremiah, Exodus, 2 Timothy, 1 Thessalonians, Joshua, James and
2 Chronicles, and later for Numbers, Deuteronomy, 1 and 2 Samuel, 1 Kings,
Ezekiel and Amos (Henry and Jamieson-Fausset-Brown only), kept as a record,
like `../colossians/`. Unlike the scripts
beside them, each takes the book as its argument:

    python3 scripts/extract/nine/build_henry.py JER

They use the helpers in `../romans/` (`fetch_ccel.py` saves CCEL pages in this
form, `ccelparas.py` reads them, `chunk.py` packs entries) and are run from
the repository root. They are not part of the site build or CI. Each work's
`notes` in `library/works/` describes in words what its script does.

- `common.py`: the books and their names in CCEL's marks and in JFB, and
  the last step: packing, and moving each entry from English to the Open Word
  Bible's (Hebrew) verse numbers (they differ in many Old Testament books).
- `build_henry.py`: Henry, or the minister who completed his Exposition, on
  all of them.
- `build_jfb.py`: Jamieson or Fausset on all of them.
- `build_wesley.py`: Wesley on the five epistles.
- `build_calvin.py`: Calvin on the five epistles and Joshua.
- `build_chrys.py`: Chrysostom's homilies on 2 Corinthians, 1 Thessalonians
  and 2 Timothy.
