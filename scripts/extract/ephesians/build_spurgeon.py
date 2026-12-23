"""build_spurgeon.py: cut C. H. Spurgeon's sermons on texts from Ephesians (The New Park Street
Pulpit and The Metropolitan Tabernacle Pulpit, CCEL spurgeon/sermons03-62) into
library/comments/spurgeon-ephesians/EPH.json. Run from the repository root.

The sermons are the ones CCEL's Index of Scripture Commentary for each volume lists under
Ephesians, one CCEL page each (sources/spurgeon-ephesians/). Each page prints the sermon's title,
its number and date, the text ('"Be you therefore followers of God, as dear children."
Ephesians 5:1.') and the sermon. The whole sermon, from the paragraph after the text to its
last paragraph, is kept, packed by ../romans/chunk.py into entries of up to about 350 words on
the verses of the text; each entry is headed with the sermon's title. The masthead lines (title,
number, date, place) and the text are not repeated in the entries, and what the page prints after
the sermon (the Scripture read before it, Spurgeon's exposition of that reading, the hymns sung,
and his letters to readers) is left out.

The verses are read from the reference after the text ('Ephesians 1:13, 14', 'Ephesians 4:7-12').
CCEL's page for No. 1448 prints 'Ephesians 4:82' after the words of Ephesians 4:32, which are
placed on 4:32. A text that runs on in the same paragraph as the sermon's first words ('The Earnest of
Heaven') is cut there: the sermon starts after the reference.
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk

WORK = 'spurgeon-ephesians'
REF = re.compile(r'Ephesians\s+(\d+):(\d+)(?:\s*(?:[-–]|,\s*)(\d+))*')
MISPRINT = {'sermons24.iv_1.html': (4, 32, 32)}          # 'Ephesians 4:82' after the words of 4:32
MASTHEAD = {'The New Park Street Pulpit', 'The Metropolitan Tabernacle Pulpit'}
AFTER = re.compile(r'^(?:PORTIONS? OF SCRIPTURE READ|EXPOSITION BY|HYMNS? FROM|LETTER FROM|A MESSAGE:)', re.I)
REF_ONLY = re.compile(r'^\W*Ephesians\s+[\d:,\s–-]+\.?\W*$')


def sermon(path):
    ps = [p for p in ccelparas.paras(path) if p['text']]
    name = os.path.basename(path)
    title = next(p['text'] for p in ps if p['text'] not in MASTHEAD)
    if title.isupper() or title == 'Untitled Sermon':     # CCEL's own label, not the printed title
        title = '' if title == 'Untitled Sermon' else title
    number = next((m[1] for p in ps[:8] if (m := re.match(r'^\(No\.\s*(\d+)\)$', p['text']))), None)
    k = next(i for i, p in enumerate(ps) if REF.search(p['text']))
    m = list(REF.finditer(ps[k]['text']))[-1]
    nums = [int(x) for x in re.findall(r'\d+', m[0])]
    ch, v1, v2 = nums[0], nums[1], max(nums[1:])
    if name in MISPRINT:
        ch, v1, v2 = MISPRINT[name]
    body = []
    rest = ps[k]['text'][m.end():].lstrip(' .,;')
    if len(rest) > 200:
        body.append(rest)
    for p in ps[k + 1:]:
        if not body and REF_ONLY.match(p['text']):
            continue
        if AFTER.match(p['text']):
            break
        body.append(p['text'])
    return {'ch': ch, 'v1': v1, 'v2': v2, 'heading': title, 'paras': body, 'src': name, 'no': number}


def run():
    units = [sermon(f) for f in glob.glob(f'sources/{WORK}/*.html')]
    units.sort(key=lambda u: (u['ch'], u['v1'], u['v2'], int(u['no'] or 0), u['src']))
    return units


if __name__ == '__main__':
    units = run()
    for u in units:
        u.pop('no')
    data = chunk.build(WORK, 'EPH', units)
    chunk.dump(f'library/comments/{WORK}/EPH.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'sermons', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
