"""build_jfb.py: cut Jamieson-Fausset-Brown (A. R. Fausset) on 1 John from its CCEL pages
into library/comments/jfb-1john/1JN.json, as jfb-hebrews was cut. Run from the repository root.

A note opens with its bold lemma: a verse number ('7.', '5, 6.' or '4-7.') places it on
those verses, and a lemma of words alone goes on the verses of the note before. The summary
that opens a chapter or section ('1Jo 1:1-10.') is on the verses it names."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
WORK, SRC = 'jfb-1john', 'sources/jfb-1john'
NUM = re.compile(r'^(\d+)(?:\s*[-,–]\s*(\d+))?\.\s')
SUMMARY = re.compile(r'^1Jo (\d+):(\d+)(?:\s*-\s*(?:(\d+):)?(\d+))?\.\s')
ROMAN = {'i': 1, 'v': 5, 'x': 10}
def roman(r):
    n = 0
    for a, b in zip(r, r[1:] + ' '):
        n += -ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
    return n
def run():
    units = []
    for path in sorted(glob.glob(f'{SRC}/*.html'), key=lambda p: roman(p.rsplit('.', 2)[-2])):
        src = os.path.basename(path); ch = None; cur = None
        for p in ccelparas.paras(path):
            t = p['text']
            if not t or p['table']:
                continue
            m = re.match(r'^CHAPTER (\d+)$', t)
            if m:
                ch = int(m[1]); cur = None; continue
            s = SUMMARY.match(t)
            if s:
                c1 = int(s[1]); v1 = int(s[2]); v2 = int(s[4] or v1)
                if s[3] and int(s[3]) != c1:
                    raise SystemExit(f'summary across chapters: {t[:60]}')
                cur = {'ch': c1, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [t], 'src': src}
                units.append(cur); continue
            n = NUM.match(t)
            if n:
                v1 = int(n[1]); v2 = int(n[2] or v1)
                if cur and (cur['ch'], cur['v1'], cur['v2']) == (ch, v1, v2) and not SUMMARY.match(cur['paras'][0]):
                    cur['paras'].append(t); continue
                cur = {'ch': ch, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [t], 'src': src}
                units.append(cur); continue
            if cur is None:
                raise SystemExit(f'a note before any verse: {src} {t[:60]}')
            cur['paras'].append(t)
    return units
if __name__ == '__main__':
    units = run()
    data = chunk.build(WORK, '1JN', units)
    chunk.dump(f'library/comments/{WORK}/1JN.json', data)
    print(len(units), 'units', len(data['entries']), 'entries', len({e['start'] for e in data['entries']}), 'verses')
