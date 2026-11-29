"""build_chrysostom.py: cut Chrysostom's Commentary on Galatians (NPNF 1.13, the Oxford
translation revised by Gross Alexander) from its CCEL pages, a page a chapter, into
library/comments/chrysostom-galatians/GAL.json. Run from the repository root.

The commentary runs verse by verse: a heading 'Verse 1–3' opens a passage, printed with its
text, and a paragraph that opens 'Ver. 4.' opens a comment on that verse. Every paragraph is
kept, in the order printed, on the verses of the heading or mark before it."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
sys.path.insert(0, 'scripts')
import scripture
WORK, SRC = 'chrysostom-galatians', 'sources/chrysostom-galatians'
CHAP = re.compile(r'^Chapter ([IVX]+)\.$')
VERSE = re.compile(r'^Verses? (\d+)(?:\s*[–-]\s*(\d+))?\.?$')
VER = re.compile(r'^Ver(?:s)?\. (\d+)(?:\s*[–,-]\s*(\d+))?\.')
def run():
    units = []
    pages = sorted(glob.glob(f'{SRC}/*.html'), key=lambda p: scripture.roman(p.rsplit('.', 2)[-2]))
    for path in pages:
        src = os.path.basename(path); ch = None; cur = None
        for p in ccelparas.paras(path):
            t = p['text']
            if not t or p['table']:
                continue
            m = CHAP.match(t)
            if m:
                ch = scripture.roman(m[1]); cur = None; continue
            if ch is None:
                continue                      # the title lines
            m = VERSE.match(t) or VER.match(t)
            if m:
                v1 = int(m[1]); v2 = int(m[2] or v1)
                cur = {'ch': ch, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [] if VERSE.match(t) else [t], 'src': src}
                units.append(cur); continue
            if cur is None:
                raise SystemExit(f'a paragraph before any verse: {src} {t[:60]}')
            cur['paras'].append(t)
    return [u for u in units if u['paras']]
if __name__ == '__main__':
    units = run()
    data = chunk.build(WORK, 'GAL', units)
    os.makedirs(f'library/comments/{WORK}', exist_ok=True)
    chunk.dump(f'library/comments/{WORK}/GAL.json', data)
    print(len(units), 'units', len(data['entries']), 'entries', len({e['start'] for e in data['entries']}), 'verses')
