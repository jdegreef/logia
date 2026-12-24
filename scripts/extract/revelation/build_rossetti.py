"""build_rossetti.py: cut Christina G. Rossetti's The Face of the Deep: a Devotional Commentary
on the Apocalypse (London: SPCK, second edition, 1893) from the archive.org OCR into
library/comments/rossetti-revelation/REV.json. Run from the repository root.

Each chapter prints the KJV text of one or more verses, numbered, and then her comment on
them: prose, prayers and poems. The comment is kept whole, paragraph by paragraph, packed by
../romans/chunk.py into entries of up to about 350 words on the verses printed above it. The
KJV text is left out: a printed verse runs from its number for as many words as the verse has
in the KJV, to the end of that line. Running heads and page numbers are dropped. The poems'
lines are joined like prose, as in the other works (an excerpt has no line breaks).

This scan's OCR lost the hyphens of words broken at a line end ('sacri' / 'ficing'); the two
pieces are joined only where the joined word occurs elsewhere in the scan at least as often as
the two pieces stand side by side (../mark/build_ryle.py).

The commentary ends with 22:21; her closing note and the two poems after it ('For Each',
'For All') are not on a verse and are left out.
"""
import html, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'mark'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import chunk
import build_ryle
import audit_library

WORK = 'rossetti-revelation'
SRC = 'thefaceofthedeep00rossuoft.txt'
CHAPTER = re.compile(r'^CHAPTER\s+[IVXL]+\.?\s*$')
RUNNING = re.compile(r'^\s*[\w ]{0,6}\s*THE\s+FACE\s+OF\s+THE\s+DEEP\.?\s*\S{0,4}\s*$|^\s*\d{1,3}\s*$'
                     r'|^\s*[A-Z](?:\s+[A-Z]){0,2}\s*\d?\s*$')         # running head, page number, signature ('D D')
VERSE = re.compile(r'^(\d{1,2})\.\s+\S')
WORD = re.compile(r"[A-Za-z]+")
CLOSE = 'If  I  have  been  overbold'


def kjv_rev():
    audit_library.kjv()                     # downloads and checks the pinned KJV if needed
    data = json.load(open(audit_library.KJV_CACHE, encoding='utf-8-sig'))
    return data[-1]['chapters']


def words(s):
    return [w.lower() for w in WORD.findall(s)]


def misread(line, verse):
    """a verse whose number the OCR misread ('21  But unto you' for '24.'): a short token of
    digits or letters like them, then the verse's own first five words."""
    m = re.match(r'^\s*[\dIil|]{1,3}[.,(:;]{0,2}\s+(.*)', line)
    return bool(m) and len(words(verse)) >= 5 and words(m[1])[:5] == words(verse)[:5]


def verse_end(lines, i, end, verse):
    """the line after a printed verse that starts at line i: of the lines about as many words
    on that end with the verse's last word (or its end after a broken word, 'rection'), the one
    nearest the verse's count of words; failing that, the line where that count is reached."""
    need, last = len(words(verse)), words(verse)[-1]
    got, fallback, best = 0, None, []
    while i < end and got <= need + 4:
        if not RUNNING.match(lines[i]):
            got += len(words(lines[i]))
        i += 1
        ws = words(lines[i - 1])
        if fallback is None and got >= need - 1:
            fallback = i
        if got >= need - 3 and ws and len(ws[-1]) > 1 and last.endswith(ws[-1]):
            best.append((abs(got - need), i))
    return min(best)[1] if best else fallback


def paragraphs(lines, vocab, pairs):
    keep = [l for l in lines if not RUNNING.match(l)]
    paras = []
    for p in re.split(r'\n\s*\n', '\n'.join(keep)):
        ls = [x for x in p.split('\n') if x.strip()]
        if not ls: continue
        if paras and (not re.search(r'[.?!:;"”’)\]\-—]$', paras[-1][-1].strip()) or re.match(r'^[a-z]', ls[0].strip())):
            paras[-1] += ls                      # a paragraph broken by a page turn or a poem's indent
        else:
            paras.append(ls)
    return [build_ryle.join_lines(ls, vocab, pairs) for ls in paras]


def run():
    text = html.unescape(open(f'sources/{WORK}/{SRC}', encoding='utf-8').read())
    text = text[:text.index(CLOSE)]
    vocab, pairs = build_ryle.vocab([text])
    kjv = kjv_rev()
    lines = text.split('\n')
    heads = [i for i, l in enumerate(lines) if CHAPTER.match(l.strip())]
    assert len(heads) == 22, len(heads)
    units = []
    for ch, h in enumerate(heads, 1):
        end = heads[ch] if ch < 22 else len(lines)
        verses = kjv[ch - 1]
        i, want = h + 1, 1
        group, comment = [], []
        def flush():
            if group and comment:
                paras = paragraphs(comment, vocab, pairs)
                if paras:
                    units.append({'ch': ch, 'v1': group[0], 'v2': group[-1], 'heading': '', 'paras': paras, 'src': SRC})
            elif group:
                sys.exit(f'{ch}:{group}: no comment')
        while i < end:
            line = lines[i]
            m = VERSE.match(line.strip())
            if want <= len(verses) and (
                    m and int(m[1]) == want and len(set(words(line)[:4]) & set(words(verses[want - 1])[:6])) >= 2
                    or misread(line, verses[want - 1])):
                if comment:
                    flush(); group, comment = [], []
                i = verse_end(lines, i, end, verses[want - 1])
                group.append(want); want += 1
                continue
            if group:
                comment.append(line)
            elif line.strip() and not RUNNING.match(line):
                sys.exit(f'{ch}: text before the first verse: {line!r}')
            i += 1
        flush()
        assert want == len(verses) + 1, (ch, want, len(verses))
    return units


if __name__ == '__main__':
    units = run()
    data = chunk.build(WORK, 'REV', units)
    chunk.dump(f'library/comments/{WORK}/REV.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'units', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
