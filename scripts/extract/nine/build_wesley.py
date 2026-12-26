"""build_wesley.py BOOK: cut Wesley's Explanatory Notes on one epistle from its CCEL pages into
library/comments/wesley-<book>/<BOOK>.json, one excerpt per verse note, whole, as
../colossians/build_wesley.py does. Run from the repository root."""
import glob
import re
import sys
import common
import ccelparas
import chunk
import scripture
BOOK = sys.argv[1]
WORK = f'wesley-{common.BOOKS[BOOK][0]}'
NUM = re.compile(r'^(\d+)((?:\s*[-,]\s*\d+)*)\.\s')


def heading(t):
    m = re.match(r'^\d+(?:\s*[-,]\s*\d+)*\.\s+(.*?)\s+-(?:\s|(?=[A-Z]))', t)
    if not m or re.search(r'[()]|[.:;!?] ', m[1]) or ' -- ' in m[1]:
        return ''
    return m[1]


units = []
for path in sorted(glob.glob(f'sources/{WORK}/*.html'), key=common.roman):
    src = path.split('/')[-1]
    ch = cur = None
    for p in ccelparas.paras(path):
        t = p['text']
        if p['cls'] == 'h3':
            ch, cur = scripture.roman(t.strip().upper()), None
            continue
        m = NUM.match(t)
        nums = [int(x) for x in re.findall(r'\d+', m[0])] if m else []
        listed = p['cls'].startswith('List')
        if m and cur and (listed or nums[0] < cur['v1'] or nums[0] > scripture.last_verse(BOOK, ch)):
            print('point', ch, cur['v1'], t[:60])   # a numbered point inside a note, not a verse
            cur['paras'].append(t)
            continue
        if m:
            cur = {'ch': ch, 'v1': nums[0], 'v2': nums[-1], 'heading': heading(t), 'paras': [t], 'src': src}
            units.append(cur)
            continue
        if cur is None:   # an outline that opens the chapter, on the whole chapter
            cur = {'ch': ch, 'v1': 1, 'v2': scripture.last_verse(BOOK, ch), 'heading': '', 'paras': [t], 'src': src}
            units.append(cur)
            print('outline', ch, t[:60])
            continue
        cur['paras'].append(t)
entries, seen = [], {}
for u in units:   # one excerpt per note, whole: no packing or merging
    start = f"{BOOK}.{u['ch']}.{u['v1']}"
    key = start + (f"-{u['v2']}" if u['v2'] != u['v1'] else '')
    seen[key] = seen.get(key, 0) + 1
    entries.append({'id': f"{WORK}.{key}.{seen[key]}", 'start': start, 'end': f"{BOOK}.{u['ch']}.{u['v2']}",
                    'heading': u['heading'], 'text': '\n\n'.join(u['paras']), 'sources': [u['src']]})
entries.sort(key=lambda e: [int(x) for x in e['start'].split('.')[1:]])
chunk.dump(f'library/comments/{WORK}/{BOOK}.json', {'work': WORK, 'book': BOOK, 'entries': entries})
w = [len(e['text'].split()) for e in entries]
print(WORK, len(entries), 'entries', sum(w), 'words, longest', max(w))
