"""build_calvin.py: cut Calvin on Jeremiah (tr. John Owen, 1850-55) from its CCEL pages, a page a
section (calcom17-calcom21), into library/comments/calvin-jeremiah/JER.json. Run from the repository root.

The pages are cut as ../nine/build_calvin.py cuts Calvin on the epistles: each lemma (the verse number
or the italic words Calvin comments on) opens an entry, with the paragraphs after it, placed by CCEL's
Commentary marks (one page without marks, 34:8-10, by its caption). A lecture's closing remark that
stands outside the marks ('As the clock strikes, I must stop here.') is left out. Pages run in the order
printed, volume by volume. Calvin numbers the verses as English Bibles do; ../nine/common.py sets each entry on the Open Word Bible's (Hebrew) verses."""
import glob
import os
import re
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nine'))
import common  # noqa: E402
import ccelparas  # noqa: E402
import scripture  # noqa: E402
sys.argv = [sys.argv[0], 'JER']
BOOK = 'JER'
WORK = 'calvin-jeremiah'
NUM = re.compile(r'^(\d+)(?:\s*[-–,]\s*(\d+))?\s*\.?\s')


def page_key(path):
    """calcom19.iii.xii.html: (19, [3, 12])"""
    parts = os.path.basename(path)[:-5].split('.')
    return int(parts[0][6:]), [scripture.roman(p.upper()) for p in parts[1:]]


def lead_italic(q):
    """the leading italic run of a paragraph, after an optional bold verse number."""
    out, seen = [], False
    for f, d in q['parts']:
        if not d.strip() and not f:
            continue
        if 'b' in f and not seen and re.fullmatch(r'\s*[\d\s,–-]+\.?\s*', d):
            continue
        if 'i' in f:
            seen = True
            out.append(d)
            continue
        if seen and re.fullmatch(r'[\s.,;:]*', d):
            out.append(d)
            continue
        if not seen and re.fullmatch(r'\s*[\d\s,–-]*\.?\s*', d):
            continue
        break
    return ' '.join(''.join(out).split())


def clean_heading(h):
    h = re.sub(r'^[\d\s,–-]*\.?\s*', '', h)
    h = re.sub(r'[,;:]?\s*(?:etc|&c)\.?\s*$', '', h).strip()
    return h.strip(' .,;:')


units = []
for f in sorted(glob.glob(f'sources/{WORK}/*.html'), key=page_key):
    src = f.split('/')[-1]
    ps = ccelparas.paras(f)
    if not any(q['div'] for q in ps) and sum(1 for q in ps if q['text'] and not q['table']) > 2:   # a page CCEL left without Commentary marks: its caption's first verse
        cap = re.search(r'(\d+):(\d+)', next(q['text'] for q in ps if q['cls'].startswith('TableCaption')))
        print('no marks', src, cap[0])
        for q in ps:
            q['div'] = f'Bible:Jer.{cap[1]}.{cap[2]}'
    for q in ps:
        if q['table'] or not q['text'] or not q['div']:
            continue
        if q['cls'].startswith(('3rdLevel', 'HDG')) or q['cls'] in ('h2', 'h3', 'h4', 'h5'):
            print('left out', src, q['cls'], q['text'][:70])
            continue
        ch, dv = (int(x) for x in q['div'].split('-')[0].split('.')[-2:])
        m = NUM.match(q['text'])
        if m and not dv <= int(m[1]) <= dv + 40:
            m = None
        if m and int(m[1]) != dv:
            print('number', src, q['div'], q['text'][:60])
        h = lead_italic(q)
        starts = not q['cls'].startswith('SCRIPTURE') and (m or (h and q['text'].startswith(h[:10])))
        moved = units and (units[-1]['src'] != src or units[-1]['ch'] != ch or dv > units[-1]['v2'])
        if starts or not units or moved:
            v1 = int(m[1]) if m else dv
            v2 = int(m[2]) if m and m[2] and int(m[2]) >= v1 else v1
            units.append({'ch': ch, 'v1': v1, 'v2': v2, 'heading': clean_heading(h), 'paras': [], 'src': src})
        units[-1]['paras'].append(q['text'])
os.makedirs(f'library/comments/{WORK}', exist_ok=True)
common.save(WORK, BOOK, units)
