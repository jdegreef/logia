"""build_henry.py BOOK: cut Matthew Henry (or the minister who completed his Exposition) on one book from
its CCEL pages into library/comments/henry-<book>/<BOOK>.json, as ../colossians/build_henry.py and
../job/build_henry.py do. Run from the repository root.

A section's verses are those of its CCEL mark ('Bible:2Cor.1.3-2Cor.1.6'); Jeremiah's pages do not name
them there, so they are the verse numbers of the Bible text printed at the section's head."""
import glob
import re
import sys
import common
import ccelparas
import chunk
BOOK = sys.argv[1]
NAME, MARK, _ = common.BOOKS[BOOK]
WORK = f'henry-{NAME}'
DIV = re.compile(rf'Bible:{MARK}\.(\d+)\.(\d+)(?:-{MARK}\.(\d+)\.(\d+))?$')
VMARK = re.compile(r'(?<![A-Za-z]\. )(?<!ch\. )(?<!chap\. )\b(?:v|ver|vv)\.\s*(\d+)(?:\s*(?:-|–|,| to )\s*(\d+))?')
ENUM = re.compile(r'^(?:[IVXL]+\.|\d+\.|\(\d+\.\)|\[\d+\.\]|\d+\.\)|[a-z]\.)\s+')
NUMS = re.compile(r'(?:^|(?<=[.;:,?!’”)\]] )|(?<=[a-z] ))(\d{1,2}) (?=[A-Z‘“(]|[a-z])')


def heading(text):
    t = ENUM.sub('', text)
    m = re.match(r'(.{3,90}?)(?=\s*\(v\.|\s*,\s*v\.|\s*;\s*v\.|[:.;!?]|\s+v\.\s*\d|—)', t)
    h = m[1].strip(' ,') if m else ''
    return h if len(h.split()) <= 14 else ''


def passage_verses(texts, last):
    """the first and last verse numbers printed in a section's Bible text: numbers that go up by one."""
    got = []
    for t in texts:
        for m in NUMS.finditer(t):
            n = int(m[1])
            if (not got and n <= last) or (got and n == got[-1] + 1):
                got.append(n)
    return got[0], got[-1]


units = []
for f in sorted(glob.glob(f'sources/{WORK}/*.html'), key=common.roman):
    src = f.split('/')[-1]
    page_ch = common.roman(f) - 1
    ps = ccelparas.paras(f)
    texts = {}
    for q in ps:
        if q['div'] and q['cls'] == 'passage' and q['text']:
            texts.setdefault(q['div'], []).append(q['text'])
    for q in ps:
        if not q['text'] or not q['div'] or q['cls'] in ('passage', 'h4', 'h3', 'h2', 'intro'):
            continue
        m = DIV.match(q['div'])
        if m:
            ch, a = int(m[1]), int(m[2])
            assert int(m[3] or ch) == ch, (src, q['div'])
            if ch != page_ch:   # CCEL marks the sections of 2 Chronicles 28 and after a chapter low; the verses are right
                assert BOOK == '2CH' and page_ch >= 28 and ch == page_ch - 1, (src, q['div'])
                ch = page_ch
            b = int(m[4] or a)
        else:
            assert not q['div'].startswith('Bible:'), (src, q['div'])
            ch = page_ch
            a, b = passage_verses(texts[q['div']], common.english_last(BOOK, ch))
        sec = (ch, a, b, q['div'])
        prev = units[-1] if units else None
        cur_v = (a, b) if not prev or prev['sec'] != sec else (prev['v1'], prev['v2'])
        mk = None
        for x in VMARK.finditer(q['text'][:160]):
            v1, v2 = int(x[1]), int(x[2] or x[1])
            if a <= v1 <= v2 <= b:
                mk = (v1, v2)
                break
        if not mk and BOOK in common.SECOND and re.match(r'[IVXL]+\.\s', q['text']):
            # a main point that names one verse, further on, is on that verse (2 Samuel 18:33, David's lament)
            named = {(int(x[1]), int(x[2] or x[1])) for x in VMARK.finditer(q['text'])}
            if len(named) == 1 and all(a <= v1 <= v2 <= b for v1, v2 in named):
                mk = named.pop()
        if mk:
            cur_v = mk
        elif re.match(r'[IVXL]+\.\s', q['text']):
            cur_v = (a, b)     # a main point naming no verse: on the section
        if prev and prev['sec'] == sec and (prev['v1'], prev['v2']) == cur_v and not mk:
            prev['paras'].append(q['text'])
            continue
        units.append({'ch': ch, 'v1': cur_v[0], 'v2': cur_v[1], 'heading': heading(q['text']) if mk else '',
                      'paras': [q['text']], 'src': src, 'sec': sec})
# a lead-in ("In this paragraph we have,") joins the point after it, in the same section
joined = []
for u in units:
    if joined and joined[-1]['sec'] == u['sec'] and len(joined[-1]['paras']) == 1 \
            and chunk.wc(joined[-1]['paras'][0]) < 25 and not joined[-1]['heading']:
        lead = joined.pop()
        u = dict(u, paras=lead['paras'] + u['paras'])
    joined.append(u)
common.save(WORK, BOOK, joined)
