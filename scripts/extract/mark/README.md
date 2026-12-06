# How the Mark commentaries were cut from their sources

The scripts that made `library/comments/<work>/MRK.json` for henry-mark,
wesley-mark, jfb-mark, haydock-mark, calvin-mark, ryle-mark and lapide-mark, kept as a record, like `../matthew/`. They are the
Matthew and Romans scripts with the book changed, use the helpers in
`../romans/` (`fetch_ccel.py` saved the CCEL pages, `ccelparas.py` reads them,
`chunk.py` packs entries) and are run from the repository root. They are not
part of the site build or CI. Each work's `notes` in `library/works/`
describes in words what its script does.

- `build_henry.py`: Henry's exposition by the sections CCEL marks
  (`Bible:Mark.1.1-Mark.1.8`), each point on the verse it names.
- `build_wesley.py`: one excerpt per verse note, whole.
- `build_jfb.py`: Brown's notes by their verse numbers and the section
  summaries that name verses; his notes on John and Luke inside Mark are left
  out.
- `build_haydock.py`: one excerpt per `Ver.` note, up to about 350 words;
  the garbled Greek it leaves out is listed in `GREEK`. The source is the
  same archive.org transcription as Matthew's, saved from its `/download/`
  text (Mark with a 2,000-character margin).
- `build_calvin.py`: Calvin's Harmony from the section pages already saved
  for calvin-matthew and calvin-luke; the pages it uses are copied to
  `sources/calvin-mark/`.
- `build_ryle.py`: Ryle's Expository Thoughts on St. Mark (Carter, 1879) from the
  archive.org OCR, each of his 76 sections whole on its verses, like ryle-matthew;
  pieces of a word the OCR split at a line end (it lost the hyphens) are joined only
  where the joined word occurs elsewhere in the scan.
- `build_lapide.py`: Lapide's notes on Mark (Mossman, Vol. III) from the archive.org
  OCR; unmarked notes are placed by matching their lemma against the Douay text, and
  chapter 9 is moved from the Douay numbers to the KJV's. The garbled Greek and Hebrew
  it leaves out are listed in `GREEK`.
