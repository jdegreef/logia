"""build_jfb.py: cut Jamieson-Fausset-Brown (A. R. Fausset) on the Song of Songs from its CCEL pages
into library/comments/jfb-song/SNG.json, as jfb-job was cut. Run from the repository root.

A note opens with its bold lemma: a verse number ('7.', '5, 6.' or '4-7.') places it on
those verses, and a lemma of words alone goes on the verses of the note before. The summary
that opens a chapter or section ('So 1:1-17.') is on the verses it names. The capital-letter
headings over the parts of the poem ('SECOND SERIES.') are left out."""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
sys.path.insert(0, 'scripts')
import scripture
WORK, BOOK, ABBR = 'jfb-song', 'SNG', 'So'
SRC = f'sources/{WORK}'
NUM = re.compile(r'^(\d+)(?:\s*[-,–]\s*(\d+))?\.\s')
SUMMARY = re.compile(rf'^{ABBR} (\d+):(\d+)(?:\s*-\s*(?:(\d+):)?(\d+))?\s*\.(?:\s|$)')
ROMAN = {'i': 1, 'v': 5, 'x': 10, 'l': 50}
def roman(r):
    n = 0
    for a, b in zip(r, r[1:] + ' '):
        n += -ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
    return n
def english_last(ch):
    """the last verse of a chapter as English Bibles number it (Song 6 has 13 in English, 12 in Hebrew)"""
    eng = [int(r.split('.')[2]) for refs in scripture._load('versification.json')['english'].values()
           for r in refs if r.startswith(f'{BOOK}.{ch}.')]
    return max([scripture.last_verse(BOOK, ch)] + eng)
def run():
    units = []
    for path in sorted(glob.glob(f'{SRC}/*.html'), key=lambda p: roman(p.rsplit('.', 2)[-2])):
        src = os.path.basename(path); ch = None; cur = None
        for p in ccelparas.paras(path):
            t = p['text']
            if not t or p['table']:
                continue
            if not re.search(r'[a-z]', t.split('(')[0]) and len(t.split('(')[0]) > 6 and not t.startswith('CHAPTER'):
                continue   # a heading over the parts of the poem ('SECOND SERIES.'): left out, as CHAPTER is
            m = re.match(r'^CHAPTER (\d+)$', t)
            if m:
                ch = int(m[1]); cur = None; continue
            s = SUMMARY.match(t)
            if s:
                c1 = int(s[1]); v1 = int(s[2]); v2 = int(s[4] or v1)
                if s[3] and int(s[3]) != c1:   # a summary running into the next chapter: on its first chapter's verses
                    v2 = english_last(c1)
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
    data = chunk.build(WORK, BOOK, units)
    # Fausset numbers the verses as English Bibles do; each entry goes on the Open Word Bible's (Hebrew) verses
    counts = {}
    for e in data['entries']:
        e['start'], e['end'] = scripture.english_span(e['start'], e['end'])
        (c1, v1), (c2, v2) = [tuple(int(x) for x in r.split('.')[1:]) for r in (e['start'], e['end'])]
        if c1 != c2:   # an entry stays in one chapter: the one that holds most of its verses
            if v2 >= scripture.last_verse(BOOK, c1) - v1 + 1:
                c1, v1 = c2, 1
            else:
                c2, v2 = c1, scripture.last_verse(BOOK, c1)
            e['start'], e['end'] = f'{BOOK}.{c1}.{v1}', f'{BOOK}.{c2}.{v2}'
        key = f"{BOOK}.{c1}.{v1}" + ('' if (c1, v1) == (c2, v2) else f"-{v2}")
        e['key'] = key
    # a moved entry goes into verse order among the others
    data['entries'].sort(key=lambda e: [int(x) for x in e['start'].split('.')[1:]])
    for e in data['entries']:
        key = e.pop('key')
        counts[key] = counts.get(key, 0) + 1
        e['id'] = f"{WORK}.{key}.{counts[key]}"
    chunk.dump(f'library/comments/{WORK}/{BOOK}.json', data)
    print(len(units), 'units', len(data['entries']), 'entries', len({e['start'] for e in data['entries']}), 'verses')
