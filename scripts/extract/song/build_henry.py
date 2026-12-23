"""build_henry.py: cut Matthew Henry on the Song of Songs from its CCEL pages (mhc3 Song.ii to
Song.ix, a page a chapter) into library/comments/henry-song/SNG.json. Run from the repository root.

As ../job/build_henry.py does for Job, and ../isaiah/build_henry.py for Isaiah, except that these pages do not name each section's
verses in its Commentary mark: a section's verses are the verse numbers of the Bible text CCEL
prints at its head (its 'passage' paragraphs), from the first to the last."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans')); sys.path.insert(0, 'scripts')
import ccelparas, chunk, scripture
WORK, BOOK = 'henry-song', 'SNG'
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
    return (got[0], got[-1]) if got else None
def english_last(ch):
    """the last verse of a chapter as English Bibles number it: the Open Word Bible's, or the
    highest English verse that versification.json maps into the book (Song 6 has 13 in English, 12 in Hebrew)"""
    eng = [int(r.split('.')[2]) for refs in scripture._load('versification.json')['english'].values()
           for r in refs if r.startswith(f'{BOOK}.{ch}.')]
    return max([scripture.last_verse(BOOK, ch)] + eng)
def files():
    return sorted(glob.glob(f'sources/{WORK}/*.html'), key=lambda f: scripture.roman(f.split('.')[-2].upper()))
units = []
for f in files():
    src = os.path.basename(f)
    ch = scripture.roman(src.split('.')[-2].upper()) - 1
    last = english_last(ch)
    ps = ccelparas.paras(f)
    divs = {}
    for q in ps:
        if q['div'] and q['cls'] == 'passage' and q['text']:
            divs.setdefault(q['div'], []).append(q['text'])
    for q in ps:
        if not q['text'] or not q['div'] or q['cls'] in ('passage', 'h4', 'h3', 'h2', 'intro'):
            continue
        rng = passage_verses(divs.get(q['div'], []), last)
        if not rng:
            raise SystemExit(f'{src} {q["div"]}: no verse numbers in the section\'s Bible text')
        a, b = rng
        sec = (ch, a, b, q['div'])
        prev = units[-1] if units else None
        cur_v = (a, b) if not prev or prev['sec'] != sec else (prev['v1'], prev['v2'])
        mk = None
        for x in VMARK.finditer(q['text'][:160]):
            v1 = int(x[1]); v2 = int(x[2] or x[1])
            if a <= v1 <= v2 <= b:
                mk = (v1, v2); break
        if mk: cur_v = mk
        elif re.match(r'[IVXL]+\.\s', q['text']): cur_v = (a, b)     # a main point naming no verse: on the section
        if prev and prev['sec'] == sec and (prev['v1'], prev['v2']) == cur_v and not mk:
            prev['paras'].append(q['text']); continue
        units.append({'ch': ch, 'v1': cur_v[0], 'v2': cur_v[1], 'heading': heading(q['text']) if mk else '',
                      'paras': [q['text']], 'src': src, 'sec': sec})
# a lead-in ("In this paragraph we have,") joins the point after it, in the same section
joined = []
for u in units:
    if joined and joined[-1]['sec'] == u['sec'] and len(joined[-1]['paras']) == 1 \
            and chunk.wc(joined[-1]['paras'][0]) < 25 and not joined[-1]['heading']:
        lead = joined.pop(); u = dict(u, paras=lead['paras'] + u['paras'])
    joined.append(u)
data = chunk.build(WORK, BOOK, joined)
# Henry numbers the verses as English Bibles do; the Open Word Bible as the Hebrew (Song 6:13 in
# English is SNG.7.1): each entry is set on the Open Word Bible's verses
counts = {}
for e in data['entries']:
    e['start'], e['end'] = scripture.english_span(e['start'], e['end'])
    (c1, v1), (c2, v2) = [tuple(int(x) for x in r.split('.')[1:]) for r in (e['start'], e['end'])]
    if c1 != c2:   # an entry stays in one chapter: the one that holds most of its verses
        if v2 >= scripture.last_verse(BOOK, c1) - v1 + 1:
            c1, v1 = c2, 1
        else:
            c2, v2 = c1, scripture.last_verse(BOOK, c1)
        e['start'], e['end'] = f'{BOOK}.{c1}.{v1}', f'{BOOK}.{c2}.{v2}'
    key = f"{BOOK}.{c1}.{v1}" + ('' if (c1, v1) == (c2, v2) else f"-{v2}")
    e['key'] = key
# a moved entry goes into verse order among the others
data['entries'].sort(key=lambda e: [int(x) for x in e['start'].split('.')[1:]])
for e in data['entries']:
    key = e.pop('key')
    counts[key] = counts.get(key, 0) + 1
    e['id'] = f"{WORK}.{key}.{counts[key]}"
os.makedirs(f'library/comments/{WORK}', exist_ok=True)
chunk.dump(f'library/comments/{WORK}/{BOOK}.json', data)
E = data['entries']
print(len(joined), 'units', len(E), 'entries', sum(len(e['text'].split()) for e in E), 'words', len({e['start'] for e in E}), 'verses')
