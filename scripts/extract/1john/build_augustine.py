"""build_augustine.py: cut Augustine's Ten Homilies on the First Epistle of John (NPNF 1.7,
tr. H. Browne, rev. J. H. Myers) from the CCEL pages in sources/augustine-1john/ into
library/comments/augustine-1john/1JN.json. Run from the repository root.

Each homily page is headed by its lesson ('1 John I. 1–II. 11'), printed in full above the
sermon; the lesson is left out. Each numbered section goes on the first verse of the lesson
that its footnotes cite (the
translator's footnotes give the place of each quotation, and CCEL links them: 'iJohn 1:5'); a section with no such mark goes on
with the verse before it, and the homily's first sections, before any mark, on the lesson's
first verse."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
sys.path.insert(0, 'scripts')
import scripture
WORK = 'augustine-1john'
HEAD = re.compile(r'^Homily ([IVX]+)\.$')
LESSON = re.compile(r'^1 John ([IVX]+|\d+)\. (\d+)[–-](?:([IVX]+|\d+)\. )?(\d+)$')
REF = re.compile(r'class="scripRef" id="([^"]+)"[^>]*goBible\(\'nt\',\'iJohn\',\'(\d+)\',\'(\d+)\'')
def num(s):
    return int(s) if s.isdigit() else scripture.roman(s)
def run():
    units = []
    files = sorted(glob.glob(f'sources/{WORK}/*.html'), key=lambda f: scripture.roman(f.split('.')[-2]))
    for path in files:
        name = os.path.basename(path)
        raw = open(path, encoding='utf-8').read()
        ps = [p for p in ccelparas.paras(path) if p['text'] and not p['table']]
        title = next(p['text'] for p in ps if HEAD.match(p['text']))
        lesson = next(p['text'] for p in ps if LESSON.match(p['text']))
        m = LESSON.match(lesson)
        c1, v1 = num(m[1]), int(m[2]); c2, v2 = num(m[3]) if m[3] else c1, int(m[4])
        first, last = (c1, v1), (c2, v2)
        # where each paragraph starts in the page, to find the marks inside it
        starts = [(raw.find(f'id="{p["id"]}"'), p) for p in ps]
        marks = [(r.start(), int(r[2]), int(r[3])) for r in REF.finditer(raw)]
        cur = None
        heading = f'{title} {lesson}'
        for k, (at, p) in enumerate(starts):
            if not re.match(r'\d+\.\s', p['text']):
                if cur and p['cls'] not in ('c37',) and not HEAD.match(p['text']) and p['text'] != lesson:
                    cur['paras'].append(p['text'])
                continue
            end = starts[k + 1][0] if k + 1 < len(starts) else len(raw)
            here = [(c, v) for o, c, v in marks if at <= o < end and first <= (c, v) <= last]
            ch, v = here[0] if here else ((cur['ch'], cur['v1']) if cur else first)
            cur = {'ch': ch, 'v1': v, 'v2': v, 'heading': heading, 'paras': [p['text']], 'src': name}
            units.append(cur)
    return units
if __name__ == '__main__':
    units = run()
    # sections on the same verse in a row, and from one homily, make one unit
    merged = []
    for u in units:
        if merged and (merged[-1]['ch'], merged[-1]['v1'], merged[-1]['src']) == (u['ch'], u['v1'], u['src']):
            merged[-1]['paras'] += u['paras']
        else:
            merged.append(u)
    merged.sort(key=lambda u: (u['ch'], u['v1']))
    data = chunk.build(WORK, '1JN', merged)
    os.makedirs(f'library/comments/{WORK}', exist_ok=True)
    chunk.dump(f'library/comments/{WORK}/1JN.json', data)
    print(len(units), 'sections', len(data['entries']), 'entries', len({e['start'] for e in data['entries']}), 'verses')
