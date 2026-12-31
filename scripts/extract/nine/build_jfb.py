"""build_jfb.py BOOK: cut Jamieson-Fausset-Brown on one book from its CCEL pages into
library/comments/jfb-<book>/<BOOK>.json, as ../job/build_jfb.py does. Run from the repository root.

A note opens with its bold lemma: a verse number ('7.', '5, 6.' or '4-7.') places it on those verses, and
a lemma of words alone goes on the verses of the note before. The summary that opens a chapter or section
('Ex 2:1-10. Birth and Preservation of Moses.') is on the verses it names. Capital-letter headings are left out."""
import glob
import re
import sys
import common
import ccelparas
BOOK = sys.argv[1]
NAME, _, ABBR = common.BOOKS[BOOK]
WORK = f'jfb-{NAME}'
NUM = re.compile(r'^(\d+)(?:\s*[-,–]\s*(\d+))?(?:\s*,\s*(\d+))*\.\s')
SUMMARY = re.compile(rf'^{ABBR}\.? (\d+):(\d+)(?:\s*[-,]\s*(?:(\d+):)?(\d+))?\s*\.(?:\s|$)')
units = []
for path in sorted(glob.glob(f'sources/{WORK}/*.html'), key=common.roman):
    src = path.split('/')[-1]
    ch = cur = None
    for p in ccelparas.paras(path):
        t = p['text']
        if not t:
            continue
        if p['table']:
            if re.fullmatch(r't\d', p['cls']) and cur:   # lines of a poem quoted inside a note; other tables are left out
                cur['paras'].append(t)
            continue
        m = re.match(r'^CHAPTERS? (\d+)', t)
        if m and p['cls'] == 'Center':
            ch, cur = int(m[1]), None
            continue
        head = t.split('(')[0]
        if not re.search(r'[a-z]', head) and len(re.findall(r'[A-Z]', head)) > 4:
            print('left out', src, t[:70])
            continue
        s, n = SUMMARY.match(t), NUM.match(t)
        if s:
            c1, v1, v2 = int(s[1]), int(s[2]), int(s[4] or s[2])
            if s[3] and int(s[3]) != c1:   # a summary running into the next chapter: on its first chapter's verses
                v2 = common.english_last(BOOK, c1)
            if c1 != ch:
                print('chapter', src, ch, t[:70])
            cur = {'ch': c1, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [t], 'src': src}
            units.append(cur)
            continue
        if n:
            nums = [int(x) for x in re.findall(r'\d+', n[0])]
            v1, v2 = nums[0], nums[-1]
            if v2 < v1 or v1 > common.english_last(BOOK, ch) + 1:   # 2 Corinthians 13 has one more in the KJV
                raise SystemExit(f'not a verse: {src} {t[:70]}')
            if cur and v1 < cur['v1'] and not SUMMARY.match(cur['paras'][0]):
                print('backwards', src, cur['v1'], t[:70])
            if cur and (cur['ch'], cur['v1'], cur['v2']) == (ch, v1, v2) and not SUMMARY.match(cur['paras'][0]):
                cur['paras'].append(t)
                continue
            cur = {'ch': ch, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [t], 'src': src}
            units.append(cur)
            continue
        if cur is None:
            raise SystemExit(f'a note before any verse: {src} {t[:60]}')
        cur['paras'].append(t)
common.save(WORK, BOOK, units)
