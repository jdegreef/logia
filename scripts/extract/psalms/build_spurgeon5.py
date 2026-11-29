"""Spurgeon, The Treasury of David, Volume V (Psalms 111-119), from the archive.org scan
"thetreasuryofdav00spuruoft" (London: Marshall Brothers, 1881; University of Toronto). Only
Spurgeon's own Exposition is taken: each block from "EXPOSITION" to the "EXPLANATORY NOTES AND
QUAINT SAYINGS" that follow it. The other psalms of spurgeon-psalms were extracted earlier; this
adds Psalms 111-119 to library/comments/spurgeon-psalms/PSA.json and leaves the rest as it is.

In a block the King James text of a group of verses is printed first ("2  The works of the
LORD ..."), then Spurgeon's comment on each verse ("2.  "The works of the LORD are great." ...").
A paragraph without a number straight after the verse text is his comment on the whole group and
goes on those verses; a paragraph without a number after a comment goes on with that comment (it
is the same comment broken by a page turn, or its next paragraph). The verse text is not kept.
None of these psalms has a title verse, so the King James numbers are the Open Word Bible's."""
import html, json, os, re, sys
ROOT = os.environ.get("LOGIA", "/home/user/logia")
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'extract', 'romans')); sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import chunk, scanclean, scripture
WORK, SRC = 'spurgeon-psalms', 'thetreasuryofdav00spuruoft.txt'
PSALMS = list(range(111, 120))
HEAD = re.compile(r'^\s*\S{0,5}\s*EXPOSITIONS?\s+OF\s+TH\w\s+PSALM\S*\.?\s*$'             # "2  EXPOSITIONS OF THE PSALMS."
                  r'|^\s*PSALM\s+(?:THE\s+)?(?:ONE\s+)?HUNDRED\s+AND\s+[A-Z]+.{0,40}$'    # "PSALM THE HUNDRED AND ELEVENTH.  3"
                  r'|^\s*VOL\.\s+[vV]\.?\s*\d*\s*$|^\s*[\dIl]{1,3}\s*$')
# "2  The works of the LORD"; the scan has "1 8" for 18, and "^^  98  Thou" beside a drop capital
VERSE_TEXT = re.compile(r'^[^\w\s]{0,4}\s*(\d(?: ?\d){0,2})\s+(?=[A-Z])')
# "2." "1, 2." "5—7." "Verse 24."; the scan has "5?." for 58
COMMENT = re.compile(r'^(?:Verse\s+)?([\d?]{1,3})((?:\s*(?:,|—|–|-|to)\s*\d{1,3})*)\.\s')
BLOCK = re.compile(r'^EXPOSITION(?:\s+OF\s+VERSES\s+(\S+)\s+TO\s+(\d+))?\.\s*$')
END = re.compile(r'^(?:EXPLANATORY\s+NOTES|HINTS\s+TO|(?:SPECIAL\s+)?NOTES\s+ON\b)')   # Psalm 119: "NOTES ON VERSES 9 TO 16"
# The book prints the last two headings of Psalm 119 the wrong way round: Spurgeon's exposition of
# verses 169-176 is headed "NOTES ON VERSES 169 TO 176", and the notes after it "EXPOSITION OF ..."
SWAPPED_BLOCK = re.compile(r'^NOTES\s+ON\s+VERSES\s+169\s+TO\s+176\.\s*$')
SWAPPED_END = re.compile(r'^EXPOSITION\s+OF\s+VERSES\s+169\s+TO\s+176\.\s*$')

def num(s):
    return int(s.replace('i', '1').replace('l', '1').replace('I', '1'))

def blocks(text):
    """(psalm, first verse, last verse, the block's text), in order."""
    lines = text.split('\n'); out = []; ps = iter(PSALMS[:-1]); i = 0
    while i < len(lines):
        m = BLOCK.match(lines[i].strip()) if not SWAPPED_END.match(lines[i].strip()) else None
        if SWAPPED_BLOCK.match(lines[i].strip()):
            j = i + 1
            while not SWAPPED_END.match(lines[j].strip()): j += 1
            out.append((119, 169, 176, '\n'.join(lines[i + 1:j]))); i = j
        elif m:
            if m.group(1):
                cur, a, b = 119, num(m.group(1)), int(m.group(2))   # only Psalm 119 is expounded in parts
            else:
                cur = next(ps); a, b = 1, scripture.last_verse('PSA', cur)
            j = i + 1
            while not END.match(lines[j].strip()): j += 1
            out.append((cur, a, b, '\n'.join(lines[i + 1:j]))); i = j
        i += 1
    return out

def units(ps, a, b, text):
    paras = scanclean.paragraphs(text, head=HEAD, keep=re.compile(VERSE_TEXT.pattern + '|' + COMMENT.pattern))
    out = []; seen = []; last = 'text'    # what the paragraph before was: verse text, group comment or verse comment
    for k, p in enumerate(paras):
        m = COMMENT.match(p)
        n = a if k == 0 else int(VERSE_TEXT.match(p).group(1).replace(' ', '')) if VERSE_TEXT.match(p) and not m else None
        # a verse of the text comes after what was commented on; anything else ("44  The lowest step",
        # an opening quotation mark read as 44) is a line of the comment
        if n is not None and (k == 0 or a <= n <= b and n > max(seen + [o['v2'] for o in out if o['ch'] == ps] or [0])):
            if last != 'text': seen = []
            seen.append(n); last = 'text'; continue
        if m:
            first = m.group(1)
            if '?' in first:   # a figure the scan could not read: the verse after the last comment, if it fits
                guess = str(max([o['v2'] for o in out if not o.get('group')] or [a - 1]) + 1)
                if len(guess) != len(first) or any(c != '?' and c != g for c, g in zip(first, guess)):
                    raise SystemExit(f'Psalm {ps}: cannot read {first!r}: {p[:60]}')
                first = guess
            nums = [int(first)] + [int(x) for x in re.findall(r'\d+', m.group(2))]
            v1, v2 = nums[0], nums[-1]
            if not (a <= v1 <= v2 <= b) or (seen and not (min(seen) <= v1 <= max(seen) + 1)):
                raise SystemExit(f'Psalm {ps}: comment on {v1}-{v2} out of place after {seen}: {p[:60]}')
            out.append({'ch': ps, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [p], 'src': SRC}); last = 'verse'
        elif last == 'text':
            out.append({'ch': ps, 'v1': min(seen), 'v2': max(seen), 'heading': '', 'paras': [p], 'src': SRC, 'group': True}); last = 'group'
        else:
            out[-1]['paras'].append(p)
    return out

if __name__ == '__main__':
    text = html.unescape(open(os.path.join(ROOT, 'sources', WORK, SRC), encoding='utf-8').read())   # archive.org's text view
    us = [u for blk in blocks(text) for u in units(*blk)]
    new = chunk.build(WORK, 'PSA', us)['entries']
    path = os.path.join(ROOT, 'library', 'comments', WORK, 'PSA.json')
    data = json.load(open(path, encoding='utf-8'))
    old = [e for e in data['entries'] if int(e['start'].split('.')[1]) not in PSALMS]
    data['entries'] = sorted(old + new, key=lambda e: int(e['start'].split('.')[1]))   # stable within a psalm
    chunk.dump(path, data)
    for p in PSALMS:
        E = [e for e in new if int(e['start'].split('.')[1]) == p]
        print(p, len(E), 'entries', len({e['start'] for e in E}), 'of', scripture.last_verse('PSA', p), 'verses')
    print(len(new), 'entries,', sum(len(e['text'].split()) for e in new), 'words')
