# How Cyril of Alexandria on Luke was cut from its source

`build_cyril.py` made `library/comments/cyril-luke/LUK.json` from Roger
Pearse's transcription of R. Payne Smith's translation (1859). The pages were
saved whole with
`fetch_pearse.py cyril-luke https://www.ccel.org/ccel/pearse/morefathers/files/ <page>...`.
The script uses `../romans/chunk.py` to pack entries and is run from the
repository root. It is not part of the site build or CI. The work's `notes`
in `library/works/cyril-luke.json` describe in words what it does.

`build_wesley.py` made `library/comments/wesley-luke/LUK.json` from the
CCEL pages of Wesley's Explanatory Notes (notes i.iv), saved with
`../romans/fetch_ccel.py`: the Colossians script with the book changed, and
the note on 16:1, which CCEL prints without its number, placed on 16:1.
