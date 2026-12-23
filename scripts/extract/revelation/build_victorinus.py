"""build_victorinus.py: cut Victorinus of Pettau's Commentary on the Apocalypse (ANF 7, tr. Robert Ernest
Wallis; CCEL anf07.vi.ii.i-xix, a page a chapter or more) into library/comments/victorinus-revelation/REV.json.
Run from the repository root.

Each page opens with the chapter it is from ('from the fourth chapter.'; the last page is 'from the
twenty-first and twenty-second chapters.', and its one lemma, 16, is on chapter 21). A paragraph that opens
with a numbered lemma ('2. “I know thy works...”]', '1, 2.', '1–6.') opens an entry on those verses; an
unnumbered lemma ('“And anoint thine eyes with eye-salve.”]') and any other paragraph stay with the entry
before them. Paragraphs before a page's first lemma are on verse 1 of its chapter. Lemmas are taken in the
order printed, even where they go back (the thirteenth chapter prints 18 before 11)."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans')); sys.path.insert(0, 'scripts')
import ccelparas, chunk, scripture
WORK = 'victorinus-revelation'
ORD = {w: i + 1 for i, w in enumerate(
    'first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth '
    'fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twenty-first twenty-second'.split())}
HEAD = re.compile(r'^from the ([a-z-]+)(?: and [a-z-]+)? chapters?\.$')
LEMMA = re.compile(r'^(\d+)(?:\s*(?:,|–|-)\s*(\d+))?\.\s*“')
def key(f):
    return scripture.roman(os.path.basename(f).split('.')[-2].upper())
units = []
for f in sorted(glob.glob(f'sources/{WORK}/*.html'), key=key):
    src = os.path.basename(f); ch = None; cur = None
    for q in ccelparas.paras(f):
        t = q['text']
        if not t or q['cls'] == 'Centered':
            continue
        m = HEAD.match(t)
        if m:
            ch = ORD[m[1]]; cur = None; continue
        assert ch, (src, t[:60])
        m = LEMMA.match(t)
        if m:
            v1 = int(m[1]); v2 = int(m[2] or v1)
            cur = {'ch': ch, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [t], 'src': src}
            units.append(cur); continue
        if cur is None:
            cur = {'ch': ch, 'v1': 1, 'v2': 1, 'heading': '', 'paras': [t], 'src': src}
            units.append(cur); continue
        cur['paras'].append(t)
data = chunk.build(WORK, 'REV', units)
data['entries'].sort(key=lambda e: [int(x) for x in e['start'].split('.')[1:]])
counts = {}
for e in data['entries']:
    k = e['start'] + ('' if e['start'] == e['end'] else '-' + e['end'].split('.')[2])
    counts[k] = counts.get(k, 0) + 1
    e['id'] = f"{WORK}.{k}.{counts[k]}"
os.makedirs(f'library/comments/{WORK}', exist_ok=True)
chunk.dump(f'library/comments/{WORK}/REV.json', data)
E_ = data['entries']
print(len(units), 'units', len(E_), 'entries', sum(len(e['text'].split()) for e in E_), 'words')
