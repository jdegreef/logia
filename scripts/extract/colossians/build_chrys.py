"""build_chrys.py: cut Chrysostom's Homilies on Colossians (NPNF 1.13, CCEL npnf113.iv.iv.i-xii)
into library/comments/chrysostom-colossians/COL.json, as ../philippians/build_chrys.py cuts the homilies
on Philippians. Run from the repository root.

Each homily opens on the verses of its heading ('Colossians i. 1, 2') and runs to the verse before the
next homily's heading, or to the last verse its own heading names where that is further on. The page of
Homily I opens with the title of the homilies, which is passed over. A paragraph that opens (after its section number, '[2.]') with a verse mark ('Ver. 5.',
'Chap. x. ver. 1.') opens an entry on that verse; a mark whose verse is lower than the one before it, in a
homily that runs into the next chapter, is on the next chapter. A mark may reach into the verses the next
homily's heading names. A paragraph that opens with a quotation (in its first 160 characters) of a later verse of the
homily's passage, matched against the King James text that Henry prints (sources/henry-colossians/,
'passage' paragraphs) by a run of five words or more, also opens an entry on that verse. Anything else
stays on the verse before it. An entry runs to the verse before the next one further on, or covers its
own verse alone when the next entry goes back. Each homily's closing exhortation is left out, from the
first sentence that exhorts the hearers ('Let us ...', not 'let us see' and the like) after the last
placed paragraph and past the first two fifths of the homily; the whole homilies are in library/texts/.
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
sys.path.insert(0, 'scripts')
import ccelparas, chunk, scripture
WORK = 'chrysostom-colossians'
HEAD = re.compile(r'^Homily\s+([IVXLC]+)\.$')
REF = re.compile(r'^(?:Chapter\s+([IVX]+)\.\s+Verses?|Colossians\s+([ivx]+)\.)\s+(\d+)(?:(?:[–-]|, )(\d+))*')
LAST = re.compile(r'(\d+)\D*$')
SECTION = re.compile(r'^\[\d+\.\]\s*')
MARK = re.compile(r'^(?:(?:Chap|C)\.\s+([ivxl]+)\.\s+ver|Ver)\.\s+(\d+)')
HORT = re.compile(r"\b(let us|let each|let every one|let him that|let not us)\b", re.I)
WALK = re.compile(r"\blet us (?:now |then |again |also )?(?:see|look|consider|review|go over|go back|examine|hear|attend|return|"
                  r"read|observe|mark|turn|visit|inquire|ask|learn what|resume|recapitulate|suppose|try|handle|transfer|explain|"
                  r"hold fast|put|bring|test|compare|take|proceed|understand|distinctly understand|endeavou?r|not wonder|come to|give an outline)\b", re.I)
QUOTE = re.compile(r'[“"]([^”"]{12,})')


def words(s):
    return re.sub(r'[^a-z ]', ' ', s.lower()).split()


def kjv():
    """{(ch, v): words} from the KJV passages Henry prints."""
    out = {}
    for f in glob.glob('sources/henry-colossians/*.html'):
        for q in ccelparas.paras(f):
            if q['cls'] != 'passage' or not q['div']: continue
            m = re.match(r'Bible:Col\.(\d+)\.(\d+)', q['div'])
            ch, v = int(m[1]), int(m[2])
            for piece in re.split(r'(?:^|\s)(\d{1,2})\s', ' ' + q['text'] + ' '):
                if not piece: continue
                if piece.isdigit():
                    v = int(piece); continue
                out[(ch, v)] = out.get((ch, v), []) + words(piece)
    return out


def last_verse(ch):
    return json.load(open(f'bible/owb/en/COL.{ch}.json'))['verses'][-1]


def after(cv):
    ch, v = cv
    return (ch, v + 1) if v < last_verse(ch) else (ch + 1, 1)


def quoted_verse(p, lo, hi, text):
    """the verse after lo, up to hi, that the paragraph's opening quotation is from."""
    m = QUOTE.search(p[:160])
    if not m: return None
    qw = words(m[1])[:12]
    best = None
    cv = after(lo)
    while cv <= hi:
        vw = text.get(cv, [])
        n = 0
        for i in range(len(qw)):
            for j in range(len(vw)):
                k = 0
                while i + k < len(qw) and j + k < len(vw) and qw[i + k] == vw[j + k]:
                    k += 1
                n = max(n, k)
        if n >= 5 and (best is None or n > best[1]):
            best = (cv, n)
        cv = after(cv)
    return best[0] if best else None


def homilies():
    out = []
    for f in glob.glob(f'sources/{WORK}/*.html'):
        ps = [q['text'] for q in ccelparas.paras(f) if q['text']]
        ps = ps[next(i for i, p in enumerate(ps) if HEAD.match(p)):]   # the title before Homily I
        assert HEAD.match(ps[0]) and REF.match(ps[1]), f
        m = REF.match(ps[1])
        ch = scripture.roman((m[1] or m[2]).upper())
        last = int(LAST.search(ps[1])[1])   # the last verse the heading names ('iv. 32 and v. 1, 2': 5:2)
        last_ch = ch + 1 if re.search(r' and [ivx]+\. ', ps[1]) else ch
        out.append({'n': scripture.roman(HEAD.match(ps[0])[1]), 'start': (ch, int(m[3])), 'own_end': (last_ch, last),
                    'title': f'{ps[0]} {ps[1]}', 'paras': ps[2:], 'src': os.path.basename(f)})
    out.sort(key=lambda h: h['n'])
    return out


def run():
    text = kjv()
    hs = homilies()
    units, log = [], []
    for k, h in enumerate(hs):
        end = (4, last_verse(4)) if k + 1 == len(hs) else hs[k + 1]['start']
        if k + 1 < len(hs):
            ch, v = end
            end = (ch, v - 1) if v > 1 else (ch - 1, last_verse(ch - 1))
            end = max(end, h['own_end'])
        nxt_start = after(end)
        reach = max(nxt_start, hs[k + 1]['own_end']) if k + 1 < len(hs) else end
        ps = h['paras']
        places = [None] * len(ps)
        cur = h['start']
        for i, p in enumerate(ps):
            body = SECTION.sub('', p)
            qv = None
            m = MARK.match(body)
            if m:
                n = int(m[2])
                ch = scripture.roman(m[1].upper()) if m[1] else cur[0]
                if not m[1] and n < cur[1] and ch < end[0]:
                    ch += 1
                    log.append(f"{h['title']}: 'Ver. {n}' after ver. {cur[1]}, read as {ch}:{n}")
                qv = (ch, n)
                if not (h['start'] <= qv <= reach):   # a mark may reach into the verses the next homily's heading names
                    log.append(f"{h['title']}: mark {qv} outside {h['start']}-{end}: {body[:60]}")
                    qv = None
            else:
                qv = quoted_verse(body, cur, end, text)
            if qv:
                places[i] = cur = qv
        placed = [i for i, x in enumerate(places) if x]
        last_placed = placed[-1] if placed else 0
        # the closing exhortation
        total = sum(len(p.split()) for p in ps)
        seen, cut = 0, None
        for i, p in enumerate(ps):
            ss = chunk.sentences(p)
            for j, x in enumerate(ss):
                if i > last_placed and seen >= 0.4 * total and HORT.search(re.sub(r'“[^”]*”', '', x)) and not WALK.search(x) \
                        and 'saith he' not in x:
                    cut = (i, j); break
                seen += len(x.split())
            if cut: break
        if cut:
            i, j = cut
            ss = chunk.sentences(ps[i])
            kept_ps = ps[:i] + ([' '.join(ss[:j])] if j else [])
            log.append(f"{h['title']}: kept {sum(len(p.split()) for p in kept_ps)}/{total}; cut at: {ss[j][:80]}")
        else:
            kept_ps = ps
            log.append(f"{h['title']}: NO CUT")
        hu = []
        for i, p in enumerate(kept_ps):
            if places[i] or not hu:
                hu.append({'cv': places[i] or h['start'], 'paras': [p]})
            else:
                hu[-1]['paras'].append(p)
        for n, u in enumerate(hu):
            ch, v1 = u['cv']
            nxt = next((x['cv'] for x in hu[n + 1:] if x['cv'] > u['cv']), after(max(end, u['cv'])))
            v2 = nxt[1] - 1 if nxt[0] == ch else last_verse(ch)
            if n + 1 < len(hu) and hu[n + 1]['cv'] <= u['cv']: v2 = v1
            units.append({'ch': ch, 'v1': v1, 'v2': max(v1, v2), 'heading': h['title'], 'paras': u['paras'], 'src': h['src']})
    return units, log


if __name__ == '__main__':
    units, log = run()
    if '-v' in sys.argv: print('\n'.join(log))
    data = chunk.build(WORK, 'COL', units)
    chunk.dump(f'library/comments/{WORK}/COL.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'units', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
