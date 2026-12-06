"""build_chrys.py: cut Chrysostom's Homilies on Acts (NPNF 1.11, CCEL npnf111.vi.i-lv) into
library/comments/chrysostom-acts/ACT.json. Run from the repository root.

Each homily opens on the verses of its heading ('Acts III. 1') and runs to the verse before the
next homily's heading. These homilies print no verse marks: Chrysostom goes through his passage,
then goes over it again in a recapitulation, each part opening with a quotation of the text. A
paragraph that opens with a quotation (in its first 160 characters) of a verse of the homily's
passage (earlier or later: the recapitulation goes back to its start), matched against the King James text that Henry prints (sources/henry-acts/, 'passage'
paragraphs) by a run of five words or more (four, if the quotation is long), opens an entry on that verse; so does a sentence
that names another verse of the passage, as the translator marks the quotations ('(v. 37.)', '(ch. xx. 33.)'), the entry then
starting inside the paragraph (at the sentence where the quotation opens), the cut marked ' ... '. Anything else stays on the verse before it. An entry runs to the verse before the next one further on (within its chapter),
or covers its own verse alone when the next entry goes back. Each homily's closing exhortation is left out, from the first sentence that exhorts the
hearers ('Let us ...', not 'let us see' and the like, which walk through the text) after the last paragraph placed by a quotation and past the first two fifths
of the homily; the whole homilies are in library/texts/ (scripts/extract_texts.py).
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
sys.path.insert(0, 'scripts')
import ccelparas, chunk, scripture
WORK = 'chrysostom-acts'
HEAD = re.compile(r'^Homily\s+([IVXLC]+)\.$')
REF = re.compile(r'^Acts\s+([IVXL]+)\.\s+(\d+)')
HORT = re.compile(r"\b(let us|let each|let every one|let him that|let not us)\b", re.I)
# 'let us' that walks through the text, not an exhortation
WALK = re.compile(r"\blet us (?:now |then |again |also )?(?:see|look|consider|review|go over|go back|examine|hear|attend|return|"
                  r"read|observe|mark|turn|visit|inquire|ask|learn what|resume|recapitulate)\b", re.I)
VREF = re.compile(r'\((?:ch\.\s*([ivxl]+)\.\s*(?:v(?:er)?\.\s*)?|v(?:er)?\.\s*)(\d+)')    # '(v. 37.)', '(ch. xx. 33, 34'
QUOTE = re.compile(r'[“"]([^”"]{12,})')


def words(s):
    return re.sub(r'[^a-z ]', ' ', s.lower()).split()


def kjv():
    """{(ch, v): words} from the KJV passages Henry prints."""
    out = {}
    for f in glob.glob('sources/henry-acts/*.html'):
        for q in ccelparas.paras(f):
            if q['cls'] != 'passage' or not q['div']: continue
            m = re.match(r'Bible:Acts\.(\d+)\.(\d+)', q['div'])
            ch, v = int(m[1]), int(m[2])
            for piece in re.split(r'(?:^|\s)(\d{1,2})\s', ' ' + q['text'] + ' '):
                if not piece: continue
                if piece.isdigit():
                    v = int(piece); continue
                out[(ch, v)] = out.get((ch, v), []) + words(piece)
    return out


def last_verse(ch):
    return json.load(open(f'bible/owb/en/ACT.{ch}.json'))['verses'][-1]


def after(cv):
    ch, v = cv
    return (ch, v + 1) if v < last_verse(ch) else (ch + 1, 1)


def quoted_verse(p, lo, hi, text):
    """the verse from lo to hi (inclusive, (ch, v) pairs) that the paragraph's opening quotation is from."""
    m = QUOTE.search(p[:160])
    if not m: return None
    qw = words(m[1])[:12]
    best = None
    cv = lo
    while cv <= hi:
        vw = text.get(cv, [])
        n = 0
        for i in range(len(qw)):
            for j in range(len(vw)):
                k = 0
                while i + k < len(qw) and j + k < len(vw) and qw[i + k] == vw[j + k]:
                    k += 1
                n = max(n, k)
        if (n >= 5 or n == 4 and len(''.join(qw)) >= 16) and (best is None or n > best[1]):
            best = (cv, n)
        cv = after(cv)
    return best[0] if best else None


def homilies():
    out = []
    for f in glob.glob(f'sources/{WORK}/*.html'):
        ps = [q['text'] for q in ccelparas.paras(f) if q['text']]
        assert HEAD.match(ps[0]) and REF.match(ps[1]), f
        m = REF.match(ps[1])
        out.append({'n': scripture.roman(HEAD.match(ps[0])[1]), 'start': (scripture.roman(m[1]), int(m[2])),
                    'title': f'{ps[0]} {ps[1]}', 'paras': ps[2:], 'src': os.path.basename(f)})
    out.sort(key=lambda h: h['n'])
    return out


def run():
    text = kjv()
    hs = homilies()
    units, log = [], []
    for k, h in enumerate(hs):
        end = (28, 31) if k + 1 == len(hs) else hs[k + 1]['start']
        if k + 1 < len(hs):      # the verse before the next homily's heading
            ch, v = end
            end = (ch, v - 1) if v > 1 else (ch - 1, last_verse(ch - 1))
        ps = h['paras']
        # every sentence of the homily, with the paragraph it is in
        items = []
        for i, p in enumerate(ps):
            for x in chunk.sentences(p):
                # a reference the sentence splitter broke ('(1 Cor. ix.' / '3.) Let us') stays with its sentence
                if items and items[-1][0] == i and re.match(r'^(?:[\divxl]+\.\)|[a-z])', x):
                    items[-1] = (i, items[-1][1] + ' ' + x)
                else:
                    items.append((i, x))
        places = [None] * len(items)
        places[0] = cur = h['start']
        for k, (i, x) in enumerate(items):
            qv = None
            m = VREF.search(x)
            if m:
                n = int(m[2])
                chs = [scripture.roman(m[1].upper())] if m[1] else [cur[0]] + list(range(cur[0] + 1, end[0] + 1))
                qv = next(((c, n) for c in chs if n <= last_verse(c) and h['start'] <= (c, n) <= end), None)
            if qv is None and k and items[k - 1][0] != i:          # a paragraph opening with a quotation
                qv = quoted_verse(ps[i], h['start'], end, text)
            if qv and qv != cur:
                at = k
                if m:      # the quotation the reference closes may open a sentence or two before it
                    depth = x[:m.start()].count('”') - x[:m.start()].count('“')
                    while depth > 0 and at > 0 and items[at - 1][0] == i and not places[at - 1] and k - at < 4:
                        at -= 1; y = items[at][1]
                        depth -= y.count('“') - y.count('”')
                    if depth > 0: at = k
                places[at] = cur = qv
        last_placed = max(k for k, x in enumerate(places) if x)
        total = sum(len(x.split()) for _, x in items)
        seen, cut = 0, len(items)
        for k, (i, x) in enumerate(items):
            if k > last_placed and seen >= 0.4 * total and HORT.search(re.sub(r'“[^”]*”', '', x)) and not WALK.search(x) \
                    and 'Recapitulation' not in x:
                cut = k; break
            seen += len(x.split())
        kept = sum(len(x.split()) for _, x in items[:cut])
        log.append(f"{h['title']}: kept {kept}/{total} words" + (f"; cut at: {items[cut][1][:80]}" if cut < len(items) else '; NO CUT'))
        hu = []
        for k, (i, x) in enumerate(items[:cut]):
            if places[k] or not hu:
                if hu and k and items[k - 1][0] == i:               # a new entry inside a paragraph
                    hu[-1]['paras'][-1] += ' ...'; x = '... ' + x
                hu.append({'cv': places[k] or h['start'], 'paras': [x], 'last': i})
            elif hu[-1]['last'] == i:
                hu[-1]['paras'][-1] += ' ' + x
            else:
                hu[-1]['paras'].append(x); hu[-1]['last'] = i
        for n, u in enumerate(hu):
            ch, v1 = u['cv']
            # an entry runs to the verse before the next one; when the next goes back (the recapitulation
            # starts the passage again), it runs to the verse before the next entry further on, or to the end
            nxt = next((x['cv'] for x in hu[n + 1:] if x['cv'] > u['cv']), after(end))
            v2 = nxt[1] - 1 if nxt[0] == ch else last_verse(ch)
            if n + 1 < len(hu) and hu[n + 1]['cv'] <= u['cv']: v2 = v1
            units.append({'ch': ch, 'v1': v1, 'v2': v2, 'heading': h['title'], 'paras': u['paras'], 'src': h['src']})
    return units, log


if __name__ == '__main__':
    units, log = run()
    if '-v' in sys.argv: print('\n'.join(log))
    data = chunk.build(WORK, 'ACT', units)
    chunk.dump(f'library/comments/{WORK}/ACT.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'units', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
