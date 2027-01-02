# How Wesley on Hebrews was cut from its source

`build_wesley.py` made `library/comments/wesley-hebrews/HEB.json` from the
CCEL pages of Wesley's Explanatory Notes (notes i.xx), saved with
`../romans/fetch_ccel.py`: `../colossians/build_wesley.py` with the book
changed. It uses the helpers in `../romans/`, is run from the repository
root and is not part of the site build or CI. (The earlier Hebrews works
were cut before these records were kept.)
