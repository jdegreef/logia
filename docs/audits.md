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
not cite as well. Of 5,714 quoted references, 160 are listed. Many are OCR
digit slips in the printed reference: "Lev. xix. 8" for 19:18 ("Thou shalt
love thy neighbour as thyself"), "Prov. xvi. 19" for 16:18 ("Pride goeth
before destruction"), "2 Pet. iii. 18" for 3:13. Others are the Psalms'
Greek and Hebrew numbering, which a reviewer may find right after all
(docs/references.md).

The reference checker (/review/citations/) now offers these first in each
work, with a note naming the verse the words read like. The answer is still
a person's.

## Boundaries: `boundaries.json`

- `cut`: 618 excerpts end on a letter, in the middle of a sentence. Gregory
  on Job has the most (172), then Godet (71) and Calvin on John (49). Each
  needs a look at its source to see where the sentence goes on.
- `runs_on`: 53 excerpts hold the "Ver. N" heading of a verse outside their
  own, so the next note was copied into them; 40 are in Delitzsch on
  Proverbs.

Fixing these means changing the extraction scripts in `scripts/extract/`
and running them again, a work at a time.

## Verses: `verses.json`

In works that number their notes by verse, 62 excerpts open with a number
outside the verses they are placed on. 35 are Spurgeon's notes on Psalms 15,
29 and 44, each one verse later than its number says. Others are single
notes in Calvin on the Psalms (119:151, 119:174), Lapide on John 10 and 11,
and Chrysostom on John 17:18. Godet's 12 are footnote numbers, not verses,
and can be ignored. An excerpt's id contains its verse and never changes once
published (docs/references.md), so moving one means a new id.

## Duplicates: `duplicates.json`

63 pairs of excerpts have the same words. 62 are across works and are meant:
Calvin's Harmony of the Gospels prints one note for parallel passages, and
Logia shows it under each Gospel. One is copied twice within a work:
Augustine's Tractate on John 20:30–31 also stands on John 21:1.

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

The works' own `rights` fields are not changed by the script; a person
updates them from this list.
