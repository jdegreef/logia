"""build_calvin.py: cut Calvin on Isaiah (tr. William Pringle, 1850-53) from its CCEL pages, a page
a chapter (calcom13-16), into library/comments/calvin-isaiah/ISA.json. Run from the repository root.

Each page is headed by a table of the chapter's English and Latin text, captioned 'Isaiah Chapter
2:1-22'; the table is left out. Each of Calvin's comments opens with the verse number he prints
('2.' or '5, 6.') and the italic words he comments on; the paragraphs after it go on with it.
Paragraphs before the first number are on the whole chapter. Calvin numbers the verses as English
Bibles do; each entry is set on the Open Word Bible's (Hebrew) verses."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans')); sys.path.insert(0, 'scripts')
import ccelparas, chunk, scripture
WORK = 'calvin-isaiah'
CAP = re.compile(r'(?:Isaiah\s+)?(?:Chapter\s+)?(\d+):(\d+)-(\d+)')
NUM = re.compile(r'^(\d+)(?:\s*[-–,]\s*(\d+))?\s*\.\s')
def lead_italic(q):
    out, seen = [], False
    for f, d in q['parts']:
        if not seen and not d.strip():
            continue
        if 'i' in f:
            seen = True; out.append(d); continue
        if seen and re.fullmatch(r'[\s.,;:]*', d):
            out.append(d); continue
        if not seen and re.fullmatch(r'\s*[\d\s,–-]*\.?\s*', d):
            continue
        break
    return ' '.join(''.join(out).split()).strip(' .,;:')
units = []
for f in glob.glob(f'sources/{WORK}/*.html'):
    src = os.path.basename(f)
    ps = ccelparas.paras(f)
    cap = next(p['text'] for p in ps if p['cls'].startswith('TableCaption'))
    m = CAP.search(cap); ch, last = int(m[1]), int(m[3])
    cur = None
    for q in ps:
        if q['table'] or not q['text'] or q['cls'] in ('h2', 'h3', 'h4', 'h5'):
            continue
        n = NUM.match(q['text'])
        if n and 1 <= int(n[1]) <= last and (not cur or int(n[1]) >= cur['v1']):
            v1 = int(n[1]); v2 = int(n[2] or v1)
            cur = {'ch': ch, 'v1': v1, 'v2': min(max(v2, v1), last), 'heading': lead_italic(q), 'paras': [q['text']], 'src': src}
            units.append(cur); continue
        if cur is None:
            cur = {'ch': ch, 'v1': 1, 'v2': last, 'heading': '', 'paras': [], 'src': src}
            units.append(cur)
        cur['paras'].append(q['text'])
data = chunk.build(WORK, 'ISA', units)
counts = {}
for e in data['entries']:
    e['start'], e['end'] = scripture.english_span(e['start'], e['end'])
    (c1, v1), (c2, v2) = [tuple(int(x) for x in r.split('.')[1:]) for r in (e['start'], e['end'])]
    key = f"ISA.{c1}.{v1}" + ('' if (c1, v1) == (c2, v2) else f"-{v2}" if c1 == c2 else f"-{c2}.{v2}")
    counts[key] = counts.get(key, 0) + 1
    e['id'] = f"{WORK}.{key}.{counts[key]}"
os.makedirs(f'library/comments/{WORK}', exist_ok=True)
chunk.dump(f'library/comments/{WORK}/ISA.json', data)
E = data['entries']
print(len(units), 'units', len(E), 'entries', sum(len(e['text'].split()) for e in E), 'words', len({e['start'] for e in E}), 'verses')
