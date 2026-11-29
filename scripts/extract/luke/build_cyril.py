"""Cyril of Alexandria, Commentary upon the Gospel according to S. Luke, tr. R. Payne Smith (Oxford,
1859), from Roger Pearse's transcription (sources/cyril-luke/, saved with fetch_pearse.py).

Each page holds a run of sermons between its second and third <hr>; after that come the footnotes,
which are left out. Within a sermon Cyril quotes the Gospel a verse or a few verses at a time
("4:1-2. <i>But Jesus being full ...</i>"), and what follows, up to the next quotation, is his
comment on those verses. The quotation is the entry's heading (or, when it is longer than a
heading, its first paragraph). Paragraphs between a sermon's heading and its first quotation go
with that quotation. Sermon headings, the translator's notes on his sources ("[From the Syriac,
MS. 12,165.]", printed centred) and the page numbers of the 1859 edition ("|12") are left out; a
paragraph the translator took from another source keeps his mark ("[From Mai.] ...")."""
import glob, html, os, re, sys
ROOT = os.environ.get("LOGIA", "/home/user/logia")
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'extract', 'romans')); sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import chunk, scripture
WORK = 'cyril-luke'
# "4:1-2. ", "14: 15-24. ", "cc. 2:21-24.", "22:39-42,45,46. ", "19:45-48; 20:1-8. ", "(6:24) "
LEMMA = re.compile(r'^\(?(?:cc\.\s*)?(\d+):\s*(\d[\d:,;\s–-]*?)\)?\.?(?:\s+|$)')
SERMON = re.compile(r'^(?:FROM\s+)?(?:THE\s+)?(?:SAME\s+)?SERMONS?\b|^Fragments of sermons\b')
# the translator's and the manuscript's notes, not Cyril's words
EDITORIAL = re.compile(r'^\[[^\]]*\]$|^From the Syriac\b|^[*\s]+$|^-+$|^[*\s]*\[the remainder is lost\][*\s]*$'
                       r'|^This (?:Exposition|Homily)\b.*\bfit to be read\b|^[^a-z]{1,60}$')
CONTINUED = re.compile(r'^(?:THE SAME SUBJECT CONTINUED|UPON THE SAME SUBJECT)\.?$', re.I)
HEADING_WORDS = 25
# The edition misprints a few verse numbers; the words quoted show the verse.
MISPRINTS = {('4:11', 'And all bare Him witness'): (4, 22)}

def text_of(fragment):
    fragment = re.sub(r'<SPAN CLASS=pb>.*?</SPAN>', ' ', fragment, flags=re.S | re.I)      # "|12": a page of 1859
    fragment = re.sub(r'<A HREF="[^"]*#\d+"><SUP>\d+</SUP></A>', '', fragment, flags=re.I)  # a footnote mark
    fragment = re.sub(r'<sup>[a-z]{1,2}</sup>', '', fragment, flags=re.I)                    # a marginal letter
    t = html.unescape(re.sub(r'<[^>]+>', '', fragment))
    return ' '.join(t.split())

def italic_of(fragment):
    m = re.search(r'<i>(.*?)</i>', fragment, re.S | re.I)
    return text_of(m.group(1)) if m else None

def units():
    out, pending = [], []
    for path in sorted(glob.glob(os.path.join(ROOT, 'sources', WORK, 'cyril_on_luke_[01]*_sermons_*.htm'))):
        src = os.path.basename(path)
        s = open(path, encoding='utf-8').read()
        hr = [m.start() for m in re.finditer(r'<hr', s, re.I)]
        body = s[hr[1]:hr[2]]
        cur = None
        for m in re.finditer(r'<(p|h\d)\b([^>]*)>(.*?)</\1>', body, re.S | re.I):
            tag, attrs, inner = m.group(1).lower(), m.group(2), m.group(3)
            t = text_of(inner)
            if tag.startswith('h') or SERMON.match(t):
                cur = None   # a new sermon: what comes before its first quotation goes with that quotation
                continue
            if CONTINUED.match(t):
                cur = out[-1]   # a sermon that goes on with the passage of the one before
                if cur['src'] != src:   # ... on the next page
                    cur = dict(cur, heading='', paras=[], src=src); out.append(cur)
                continue
            if not t or 'align="center"' in attrs.lower() or EDITORIAL.match(t):
                continue
            lm = LEMMA.match(t)
            if lm:
                ch = int(lm.group(1))
                # the verses of the first chapter named; a passage that runs on into the next chapter stays in this one
                first = re.split(r';|\s\d+:', lm.group(2))[0]
                nums = [int(x) for x in re.findall(r'\d+', first)]
                v1, v2 = nums[0], max(nums)
                if re.search(r'[-–]\s*$', first) or re.search(r'[-–]\s*\d+:', lm.group(2)):
                    v2 = scripture.last_verse('LUK', ch)
                quote = italic_of(inner) or ''
                rest = t[lm.end():].strip()
                if not quote and rest:   # a fragment that begins with the verse it is on: "(6:24) ..."
                    pending.append(rest)
                fix = next((cv for (ref, words), cv in MISPRINTS.items()
                            if t.startswith(ref + '.') and quote.startswith(words)), None)
                if fix:
                    ch, v1 = fix; v2 = v1
                prev = next((u for u in reversed(out) if u['ch'] == ch), None)
                if prev and v1 < prev['v1'] and not fix:
                    raise SystemExit(f'{src}: {ch}:{v1} after {ch}:{prev["v1"]}: {t[:60]}')
                long = len(quote.split()) > HEADING_WORDS
                cur = {'ch': ch, 'v1': v1, 'v2': max(v1, v2), 'heading': '' if long else quote,
                       'paras': ([quote] if long else []) + pending, 'src': src}
                pending = []
                out.append(cur)
            elif cur is None:
                pending.append(t)
            else:
                cur['paras'].append(t)
    assert not pending, pending[:1]
    return out

if __name__ == '__main__':
    us = units()
    data = chunk.build(WORK, 'LUK', us)
    chunk.dump(os.path.join(ROOT, 'library', 'comments', WORK, 'LUK.json'), data)
    E = data['entries']
    print(len(us), 'quotations', len(E), 'entries', sum(len(e['text'].split()) for e in E), 'words',
          len({e['start'] for e in E}), 'verses')
