"""common.py: what the scripts beside it share: the books, CCEL's names for them, and
the last step every commentary on them goes through."""
import os
import re
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
sys.path.insert(0, 'scripts')
import chunk
import scripture

# book: (the book in a work's id, CCEL's mark in Henry and Calvin, the abbreviation JFB prints)
BOOKS = {
    'EXO': ('exodus', 'Exod', 'Ex'),
    'JOS': ('joshua', 'Josh', 'Jos'),
    '2CH': ('2chronicles', '2Chr', '2Ch'),
    'JER': ('jeremiah', 'Jer', 'Jer'),
    '2CO': ('2corinthians', '2Cor', '2Co'),
    '1TH': ('1thessalonians', '1Thess', '1Th'),
    '2TI': ('2timothy', '2Tim', '2Ti'),
    'JAS': ('james', 'Jas', 'Jas'),
    '1PE': ('1peter', '1Pet', '1Pe'),
    # added a week later: the books the Sunday readings most lacked
    'NUM': ('numbers', 'Num', 'Nu'),
    'DEU': ('deuteronomy', 'Deut', 'De'),
    '1SA': ('1samuel', '1Sam', '1Sa'),
    '2SA': ('2samuel', '2Sam', '2Sa'),
    '1KI': ('1kings', '1Kgs', '1Ki'),
    'EZK': ('ezekiel', 'Ezek', 'Eze'),
    'AMO': ('amos', 'Amos', 'Am'),
}

# the books added later, so that the rules made for them leave the first nine as they were
SECOND = ('NUM', 'DEU', '1SA', '2SA', '1KI', 'EZK', 'AMO')


def roman(page):
    """the number a CCEL page name ends in ('mhc4.Jer.ii.html': 2)"""
    return scripture.roman(os.path.basename(page).split('.')[-2].upper())


def english_last(book, ch):
    """the last verse of a chapter as English Bibles number it (Exodus 8 has 32 in English, 28 in Hebrew)"""
    data = scripture._load('versification.json')
    refs = [r for v in data['english'].values() for r in v]
    here = [int(r.split('.')[2]) for r in refs if r.startswith(f'{book}.{ch}.')]
    # a chapter whose last verses the Hebrew counts with the next chapter ends before them
    moved = [int(r.split('.')[2]) for r in data['not_in_hebrew'] if r.startswith(f'{book}.{ch}.')]
    own = scripture.last_verse(book, ch)
    if any(h.startswith(f'{book}.{ch}.') and any(not e.startswith(f'{book}.{ch}.') for e in v)
           for h, v in data['english'].items()):   # the Hebrew chapter ends in the next English one
        own = min(int(h.split('.')[2]) for h, v in data['english'].items()
                  if h.startswith(f'{book}.{ch}.') and any(not e.startswith(f'{book}.{ch}.') for e in v)) - 1
    return max([own] + here + moved)


def save(work, book, units):
    """pack the units into entries, set each on the Open Word Bible's (Hebrew) verses, and write them"""
    for u in units:
        last = english_last(book, u['ch'])
        assert 1 <= u['v1'] <= u['v2'], (u['ch'], u['v1'], u['v2'], u['paras'][0][:80])
        u['v1'], u['v2'] = min(u['v1'], last), min(u['v2'], last)
    data = chunk.build(work, book, units)
    for e in data['entries']:
        e['start'], e['end'] = scripture.english_span(e['start'], e['end'])
        (c1, v1), (c2, v2) = (tuple(int(x) for x in r.split('.')[1:]) for r in (e['start'], e['end']))
        if c1 != c2:   # an entry stays in one chapter: the one that holds most of its verses
            if v2 >= scripture.last_verse(book, c1) - v1 + 1:
                c1, v1 = c2, 1
            else:
                c2, v2 = c1, scripture.last_verse(book, c1)
            e['start'], e['end'] = f'{book}.{c1}.{v1}', f'{book}.{c2}.{v2}'
    # a moved entry goes into verse order among the others
    data['entries'].sort(key=lambda e: [int(x) for x in e['start'].split('.')[1:]])
    counts = {}
    for e in data['entries']:
        end = e['end'].split('.')[2]
        key = e['start'] + ('' if e['start'] == e['end'] else f'-{end}')
        counts[key] = counts.get(key, 0) + 1
        e['id'] = f'{work}.{key}.{counts[key]}'
    chunk.dump(f'library/comments/{work}/{book}.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    covered = {(e['start'].split('.')[1], v) for e in data['entries']
               for v in range(int(e['start'].split('.')[2]), int(e['end'].split('.')[2]) + 1)}
    print(work, len(units), 'units', len(w), 'entries', sum(w), 'words, longest', max(w), 'on', len(covered), 'verses')


def roman_page_key(path, parts):
    """sort key: the last `parts` roman numbers of a CCEL page name"""
    return [scripture.roman(p.upper()) for p in re.sub(r'\.html$', '', os.path.basename(path)).split('.')[-parts:]]
