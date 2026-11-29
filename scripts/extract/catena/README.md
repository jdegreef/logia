# The Catena Aurea's front matter

`build_preface.py` copies the Advertisement and the Preface of the Oxford Catena
Aurea (Vol. I, St. Matthew, 1841; the Preface is Mark Pattison's, signed for the
editors by J. H. Newman) from the archive.org scan `catenaaureacomme00thomuoft` into
`library/prefaces/catena.json`. The site shows it at `/works/catena-matthew/preface/`,
linked from each Catena work page.

    python3 scripts/extract/romans/fetch_scan.py catena catenaaureacomme00thomuoft "ADVERTISEMENT." "J.  H.  N."
    python3 scripts/extract/catena/build_preface.py

The script keeps the file's `corrections` (pairs applied in order at build time, for
the scan's plain misreadings) when it runs again. The List of Authors that follows
the Preface is not copied: the scan prints it in brackets and columns that its OCR
runs together.
