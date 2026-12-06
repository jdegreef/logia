"""build_jfb.py: cut Jamieson-Fausset-Brown (A. R. Fausset) on 1 Corinthians from its CCEL pages
into library/comments/jfb-1corinthians/1CO.json. Run from the repository root."""
import glob, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
WORK, SRC = 'jfb-1corinthians', 'sources/jfb-1corinthians'
NUM = re.compile(r'^(\d+)(?:\s*[-,–]\s*(\d+))?(?:\s*,\s*(\d+))*\.\s')
SUMMARY = re.compile(r'^1Co (\d+):(\d+)(?:\s*[-,]\s*(\d+))?')
SUB = re.compile(r'^(?!\d)[^()]{3,240}?\((?:see )?1Co (\d+):(\d+)(?:\s*[-,]\s*(\d+))?[^()]*\)[.:]')
OTHER = re.compile(r'^(Lu|Mt|Mr|Joh) \d+:\d+(?:-\d+)?:$')
INTRO_OTHER = re.compile(r'^(The third Gospel|Luke adds|Mark adds|Luke here adds|Mark here adds)')
RETURN = re.compile(r'^\(We now return to')

def clamp(units):
    """a range past the chapter's end (as in ../acts/)
    ends at the Open Word Bible chapter's last verse."""
    import json as _j
    for u in units:
        last = _j.load(open(f"bible/owb/en/1CO.{u['ch']}.json"))['verses'][-1]
        u['v2'] = min(u['v2'], last); u['v1'] = min(u['v1'], last)
    return units

def pages():
    def key(p):
        r = p.rsplit('.', 2)[-2]
        v = {'i': 1, 'v': 5, 'x': 10}; n = 0
        for a, b in zip(r, r[1:] + ' '):
            n += -v[a] if v.get(b, 0) > v[a] else v[a]
        return n
    return sorted(glob.glob(f'{SRC}/*.html'), key=key)
log = []
def run():
    units = []; cur = None
    for path in pages():
        src = os.path.basename(path); ch = None; other = False; cur = None; lastv = 0
        for p in ccelparas.paras(path):
            t = p['text']
            m = re.match(r'^CHAPTERS? (\d+)', t)
            if m and p['cls'] == 'Center':
                ch = int(m[1]); continue
            if RETURN.match(t):
                other = False; continue
            if OTHER.match(t) or INTRO_OTHER.search(t) and not SUMMARY.match(t):
                other = True; log.append(('other', src, t[:80])); continue
            m = SUMMARY.match(t)   # a '(1Co 12:2)' in a note is a cross-reference
            if m:
                other = False; ch = int(m[1]); a = int(m[2]); b = int(m[3] or a)
                if re.match(r'^1Co \d+:\d+-\d+:\d+', t):   # a section running into the next chapter
                    b = json.load(open(f'bible/owb/en/1CO.{ch}.json'))['verses'][-1]
                cur = {'ch': ch, 'v1': a, 'v2': b, 'heading': '', 'paras': [t], 'src': src}
                units.append(cur); continue
            m = NUM.match(t)
            if m and not other or (m and other and int(m[1]) > lastv and False):
                nums = [int(x) for x in re.findall(r'\d+', m[0])]
                a, b = nums[0], nums[-1]
                if a < lastv: log.append(('backwards', src, ch, a, lastv, t[:60]))
                lastv = b
                cur = {'ch': ch, 'v1': a, 'v2': b, 'heading': '', 'paras': [t], 'src': src}
                units.append(cur); continue
            if other:
                log.append(('skip-other', src, t[:80])); continue
            if cur is None:
                log.append(('no-unit', src, t[:80])); 
                continue
            cur['paras'].append(t)
    return units
if __name__ == '__main__':
    units = run()
    for l in log: print(*l)
    units = clamp(units)
    data = chunk.build(WORK, "1CO", units)
    chunk.dump(f'library/comments/{WORK}/1CO.json', data)
    print(len(data['entries']), 'entries')
