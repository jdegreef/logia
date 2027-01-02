# Audits: reading the whole library for mistakes

Two scripts read all of Logia's excerpts and editions and write lists of
places for a person to check to `library/audits/`. They change nothing else:
an entry in a list is a lead, not a verdict, and nothing here marks a
citation reviewed or rejected, or moves an excerpt.

    python3 scripts/audit_library.py   # citations, boundaries, verses, duplicates
    python3 scripts/audit_rights.py    # rights, from Wikidata

Run them again after a book or a batch of corrections is added. Neither is a
CI check, because both read sources outside the repository (the King James
Version and Wikidata). Each run is a snapshot; the counts below are from
December 2026 (main at ed6fe98 plus the corrections in the same change).

## Scan misreadings

Not a list but a change: every word in the 29 scanned works that is not
English (`abont`, `tbe`, `Clirist`, `Avhen`) and turns into one common word
by a known OCR confusion (rn/m, li/h, ii/u, e/c, b/h, Av/W, u/n) was read in
its context. 1,329 became correction pairs in `library/corrections/`
(docs/data.md), across 22 works; Bellarmine on the Psalms (364) and Godet on
Romans (323) had the most. Latin, German and Greek words, names, real English
words (`alley`, `bide`, `stave`) and anything that could be read two ways
were left alone. A form that also occurs inside longer words (`aud` in
`laud`) is corrected only between spaces.

## Citations: `citations.json`

When a reference follows a quotation, the quotation shows which verse was
meant. The script compares the quoted words with the verse the reference
points to and with every verse two chapters either side, in the KJV and the
Open Word Bible (renumbered to the Hebrew where they differ). It lists the
references whose quotation shares a quarter of its words or fewer with the
verse cited and at least six in ten with another verse that the excerpt does
not cite as well. Of 5,713 quoted references, 159 are listed. Many are OCR
digit slips in the printed reference: "Lev. xix. 8" for 19:18 ("Thou shalt
love thy neighbour as thyself"), "Prov. xvi. 19" for 16:18 ("Pride goeth
before destruction"), "2 Pet. iii. 18" for 3:13. Others are the Psalms'
Greek and Hebrew numbering, which a reviewer may find right after all
(docs/references.md).

The reference checker (/review/citations/) now offers these first in each
work, with a note naming the verse the words read like. The answer is still
a person's.

## Boundaries: `boundaries.json`

- `cut`: excerpts of scanned works that end on a letter, in the middle of a
  sentence. The first run found 618, most of them where the scan's page
  break (a running head, a margin note) stopped the copy. 256 were trimmed
  back to the last whole sentence, marked " ..." so the reader sees the gap;
  the dropped words average about 50 letters, and nothing was added. The
  check now leaves out digital works, whose excerpts end where the
  transcription's paragraph or a footnote call ends, and a note whose
  sentence goes on in the next excerpt on the same verse. 67 are left: the
  printed paragraph ends there too.
- `runs_on`: the first run found 53 excerpts holding the "Ver. N" heading of
  a verse outside their own, 40 in Delitzsch on Proverbs. 52 notes were split
  off at that heading into excerpts of their own on the right verse; 5 are
  left, where the heading is a cross-reference.
- OCR read an excerpt's closing "!" as " I" in 29 places (24 in Spurgeon);
  each is a correction pair.

## Verses: `verses.json`

In works that number their notes by verse, the first run found 62 excerpts
opening with a number outside the verses they are placed on. Spurgeon's notes
on Psalms 15, 29 and 44 were each one verse late; they and six single notes
(Calvin on Isaiah 65:1 and Psalms 92:16, 119:152, 119:175, 119:176,
Chrysostom on Galatians 5:19-21, Haydock on Matthew 9:15) were moved to the
verse their number names: 42 in all. An excerpt's id contains its verse and
is never reused (docs/references.md), so a moved excerpt has a new id, with
an index past any used before at that verse.

20 are left on purpose. Godet's are footnote numbers, not verses. The rest
(Calvin on Genesis 33:20, Chrysostom on John 17:18 and 19:25-27 and Romans
2:28, Lapide on John 10 and 11, Ryle on John 1:16) are misprints in the book
itself: the note's words belong to the verse it stands on.

## Duplicates: `duplicates.json`

63 pairs of excerpts had the same words. 62 are across works and are meant:
Calvin's Harmony of the Gospels prints one note for parallel passages, and
Logia shows it under each Gospel. One was copied twice within a work:
Augustine's Tractate on John 20:30–31 also stood on John 21:1; the copy on
21:1 is removed.

## Rights: `rights.json`

Every person each edition names (translators, editors, revisers) is listed
with their Wikidata item in `library/audits/rights-people.json`, matched by
name, description and dates. "Likely" means only the name and plausible
dates fit. Their death years are read from Wikidata, so none is typed. As of
2026, for countries where copyright lasts life + 70 years:

- 46 works are public domain, with everyone named matched;
- 11 are likely public domain, resting on a likely match: William Pringle
  (seven Calvin works), James Anderson (Calvin on the Psalms), Frederic
  Gardiner, Francis Bolton, A. Cusin, William Findlay;
- 31 are still to confirm, because someone is not found (Joseph H. Myers,
  John Gibb, James Innes, James Bryce, Samuel J. Eales, John Pringle, John
  King, J. Walker, J. Sheppard, Gross Alexander, Thomas Randell, James
  Bliss) or the edition leaves someone unnamed (the Catena's and the Oxford
  Chrysostom's translators, the printings of Wesley and Haydock).

Augustine's Sermon on the Mount is the one known exception to "long out of
copyright": its reviser D. S. Schaff died in 1941, so it stays in copyright
until 2042 where the term is life + 100 (Mexico). Every work is public domain
in the US.

The script does not change the works' `rights` fields. They were updated
from this list once, for the 57 public domain and likely works, naming the
death years and, for a likely one, the match still to confirm. The other 31
are unchanged.

## Connections, gaps and Sundays

Two more scripts write leads for people, in the same spirit (January 2027):

    python3 scripts/audit_connections.py   # quotations, scripture, disagreements
    python3 scripts/plan_library.py        # gaps, sundays
    python3 scripts/plan_library.py acquisitions   # asks archive.org

- `quotations.json`: 261 runs of eleven or more words that a later
  commentator shares with an earlier one (the Catena, which is all quotation,
  left out; Scripture in any of five English Bibles left out). Each names
  both places; none is yet linked on the site. Most are Ryle quoting
  Chrysostom and Calvin, and Evans quoting Henry.
- `scripture.json`: 21,009 places where an excerpt quotes ten or more words of
  one verse with no reference printed. `find_refs.py` links those that match
  exactly one verse (11,317 citations, `found: words`); set a row's `status`
  to `rejected` to stop it being linked.
- `disagreements.json`: 598 verses where commentators of different families
  argue (words against Rome, against the Reformers, or on justification,
  the sacraments and the like), best first, leaving out verses already on a
  /differ/ page. Candidates for a new comparison, for a person to read.
- `gaps.json`: each work's share of its book's chapters, lowest first, to
  find works extracted only in part. Calvin on Mark is low by design (his
  Harmony is filed under Matthew and Luke).
- `sundays.json`: the Revised Common Lectionary readings of the next 52
  weeks with few or no voices in Logia, by book: the packets to fill first.
- `acquisitions.json`: for the books with least commentary, public-domain
  (1930 or earlier) archive.org scans whose title names the book, for a
  person to judge before any is added.
