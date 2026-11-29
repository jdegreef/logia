"""build_augustine_mount.py: cut Augustine's Our Lord's Sermon on the Mount (NPNF 1.6, tr.
William Findlay, rev. D. S. Schaff) from its CCEL pages into
library/comments/augustine-sermon-mount/MAT.json. Run from the repository root.

Augustine goes through Matthew 5-7 in order, quoting each saying before he expounds it. Each
numbered section goes on the verse of the sermon whose words it quotes first: a quotation is
matched by its words against each verse of the King James Version (CCEL's text, saved in
sources/augustine-sermon-mount/), whose words the translator follows, in the book's chapters (Book I: chapter 5; Book II: chapters 6 and 7), taking the first verse,
from four verses before the section before to eight after it, where at least six in ten of
the quotation's words are in the verse or of the verse's words in the quotation (all of them, for a quotation of fewer than four). A
section whose quotations match no verse goes on the verse the translator's footnotes cite in
the sermon, where they cite one, or else on the verse before it."""
import glob, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
WORK, SRC = 'augustine-sermon-mount', 'sources/augustine-sermon-mount'
REF = re.compile(r'class="scripRef" id="([^"]+)"[^>]*goBible\(\'nt\',\'Matt\',\'(\d+)\',\'(\d+)\'')
QUOTE = re.compile(r'“([^”]{8,})”')
STOP = set("""a an and the of to in is are be he his him it that for not shall which who they them their
ye you your yours unto upon with by on as but or so if this these those was were have hath has will
from at no nor all one any what whosoever whoever there then than i me my we us our also do does did
shalt thou thee thy""".split())
def words(s):
    s = re.sub(r'\{\{[^|}]*\|([^}]*)\}\}', r'\1', s)
    return {w[:6] for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP and len(w) > 2}
def verses(ch):
    """{(ch, v): words} of the King James Version of Matthew's chapter, from CCEL's page:
    Augustine's translator quotes in its words."""
    raw = open(f'{SRC}/kjv.Matt.{ch}.html', encoding='utf-8').read()
    out = {}
    cuts = [(m.start(), int(m[1])) for m in re.finditer(rf'<span class="scripture" id="Matt\.{ch}\.(\d+)"', raw)]
    for k, (at, v) in enumerate(cuts):
        end = cuts[k + 1][0] if k + 1 < len(cuts) else len(raw)
        text = re.sub(r'<sup class="verse">\d+</sup>', ' ', raw[at:end])
        out[(ch, v)] = words(re.sub(r'<[^>]+>', ' ', text))
    return out
def score(q, vw):
    # how much of the quotation is in the verse, or of the verse in the quotation (one that runs on)
    w = words(q)
    return max(len(w & vw) / len(w), len(w & vw) / len(vw)) if w and vw else 0
def run():
    units = []
    for book, chs in (('ii', (5,)), ('iii', (6, 7))):
        vs = {}
        for c in chs:
            vs.update(verses(c))
        order = sorted(vs)
        files = sorted(glob.glob(f'{SRC}/npnf106.v.{book}.*.html'), key=lambda f: roman(f.rsplit('.', 2)[-2]))
        pos = 0; cur = None
        for path in files:
            name = os.path.basename(path); raw = open(path, encoding='utf-8').read()
            ps = [p for p in ccelparas.paras(path) if p['text'] and not p['table']]
            starts = [(raw.find(f'id="{p["id"]}"'), p) for p in ps]
            marks = [(r.start(), int(r[2]), int(r[3])) for r in REF.finditer(raw)]
            for k, (at, p) in enumerate(starts):
                t = p['text']
                if not re.match(r'\d+\.\s', t):
                    if cur and not re.match(r'^Chapter [IVXL]+\.$', t):
                        cur['paras'].append(t)
                    continue
                end = starts[k + 1][0] if k + 1 < len(starts) else len(raw)
                cited = [(c, v) for o, c, v in marks if at <= o < end and (c, v) in vs and order.index((c, v)) >= pos]
                best = None
                for q in [q for q in QUOTE.findall(t) if len(words(q)) >= 2][:4]:
                    need = 0.6 if len(words(q)) >= 4 else 1
                    near = [i for i in range(max(pos - 4, 0), min(pos + 9, len(order))) if score(q, vs[order[i]]) >= need]
                    if near:
                        best = near[0]; break
                if best is None and cited:
                    best = order.index(cited[0])
                if best is not None:
                    pos = best
                ch, v = order[pos]
                cur = {'ch': ch, 'v1': v, 'v2': v, 'heading': '', 'paras': [t], 'src': name}
                units.append(cur)
    return units
ROMAN = {'i': 1, 'v': 5, 'x': 10, 'l': 50}
def roman(r):
    n = 0
    for a, b in zip(r, r[1:] + ' '):
        n += -ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
    return n
if __name__ == '__main__':
    units = run()
    merged = []
    for u in units:
        if merged and (merged[-1]['ch'], merged[-1]['v1'], merged[-1]['src']) == (u['ch'], u['v1'], u['src']):
            merged[-1]['paras'] += u['paras']
        else:
            merged.append(u)
    data = chunk.build(WORK, 'MAT', merged)
    os.makedirs(f'library/comments/{WORK}', exist_ok=True)
    chunk.dump(f'library/comments/{WORK}/MAT.json', data)
    print(len(units), 'sections', len(data['entries']), 'entries', len({e['start'] for e in data['entries']}), 'verses')
    for u in units:
        print(u['ch'], u['v1'], u['paras'][0][:90])
