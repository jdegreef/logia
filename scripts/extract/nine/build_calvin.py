"""build_calvin.py BOOK: cut Calvin on one book from its CCEL pages (a page a section) into
library/comments/calvin-<book>/<BOOK>.json, as ../colossians/build_calvin.py does.
Run from the repository root."""
import glob
import re
import sys
import common
import ccelparas
BOOK = sys.argv[1]
WORK = f'calvin-{common.BOOKS[BOOK][0]}'
NUM = re.compile(r'^(\d+)(?:\s*[-–,]\s*(\d+))?\s*\.?\s')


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
for f in sorted(glob.glob(f'sources/{WORK}/*.html'), key=lambda f: common.roman_page_key(f, 2)):
    src = f.split('/')[-1]
    for q in ccelparas.paras(f):
        if q['table'] or not q['text'] or not q['div']:
            continue
        if q['cls'].startswith(('3rdLevel', 'HDG')):
            print('left out', src, q['cls'], q['text'][:70])   # the book's closing line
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
common.save(WORK, BOOK, units)
