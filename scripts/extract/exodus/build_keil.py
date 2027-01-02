"""build_keil.py: cut Keil on Exodus (Keil and Delitzsch, Biblical Commentary on the Old Testament,
The Pentateuch, tr. James Martin) from two archive.org OCR texts into
library/comments/keil-exodus/EXO.json. Run from the repository root.

Exodus 1-11 close Vol. I (pentateuch01keil); Exodus 12-40 open Vol. II (pentateuch02keiluoft).
- Each page is found by its running head ('CHAP. I. 8-14. 419' or '420 THE SECOND BOOK OF MOSES.');
  the heads, page numbers and signature lines ('PENT. - VOL. II. S') are dropped. On a page, a block
  that starts with a footnote number, and every block after a block that breaks off mid-sentence
  (the body goes on over the page), is a footnote and is left out.
- Keil marks some verses ('Ver. 8.', 'Vers. 11, 12.', 'Vers. 6 sqq.') at the start of a paragraph or of
  a sentence, or after a dash. Each mark opens an excerpt that runs to the next mark. What comes before a section's
  first mark is placed on the section's verses. The chapter is read from the section headings
  ('BONDAGE IN EGYPT. - CHAP. I.', 'Chap. xii. 1-28.') and the running heads.
- The translation numbers the verses as English Bibles do ('Chap. xxii. 1-4 (or ver. 37-chap. xxii. 3)');
  ../nine/common.py sets each entry on the Open Word Bible's (Hebrew) verses.
- The OCR turns Keil's Hebrew (and most of his Greek) into noise: a sentence holding a word that
  looks like noise is left out and marked ' ... ' A word counts as noise if it has odd characters, or is not English
  and the scans print it fewer than three times (a word is read as library/corrections/keil-exodus.json
  corrects it).
"""
import collections
import html
import json
import os
import re
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'nine'))
sys.path.insert(0, 'scripts')
import chunk  # noqa: E402
import common  # noqa: E402
import garble  # noqa: E402
import scripture  # noqa: E402

WORK, BOOK = 'keil-exodus', 'EXO'
SOURCES = [
    ('pentateuch01keil.txt', 'CONTENTS  AND  ARRANGEMENT  OF  THE  BOOK  OF  EXODUS.', None),
    ('pentateuch02keiluoft.txt', 'DELIVERANCE  FROM  EGYPT.', 'CONTENTS  AND  PLAN  OF  LEVITICUS.'),
]
ROMAN = re.compile(r'[XVILTl]{1,7}')
HEAD_EVEN = re.compile(r'^\W{0,3}[\dSOoIlB.]{2,5}\W{0,3}\s+\W{0,2}\s*THE\s+SECOND\s+BOOK\s+OF\s+MOSES\W{0,3}$')
HEAD_ODD = re.compile(r'^\s*CHAP\.?\s+([XVILTl]{1,7})\W\s*(\d+)?.{0,40}$')
SIGN = re.compile(r'^\s*[PT][EF]\s?NT\.?\s*[—-]+\s*VOL\.?.{0,12}$')
SECTION = re.compile(r'[—-]\s*CHAP\.?\s+([XVILT]{1,7})\W')
PARA_CHAP = re.compile(r'^\W{0,3}C?HAP[.,]?\s+([xvilt]{1,7})[.,]\s*(\d+)?(?:\s*[-—–]\s*(\d+))?', re.I)
MARK = re.compile(r'(?:(?<=^)|(?<=—\s)|(?<=—)|(?<=[.;:!?]\s)|(?<=[.;:!?][”"’)]\s))\s*(?:Vers?|Yer|Yers|Ver)\.\s+(\d{1,2})(?:\s*\(\d+\))?'
                  r'(?:\s*[-—–]\s*(\d{1,2})(?:\s*\(\d+\))?|((?:\s*,\s*\d{1,2})+))?(?:\s*(?:sqq|seq|ff)\.?)?\s*[.:]')
FOOT = re.compile(r'^(?:\d{1,2}|[*†‡^])\s+\S')
END = re.compile(r'[.?!:;"”’)\]]\s*$')


def roman(s):
    s = s.upper().replace('T', 'I')
    for cand in (s, s.replace('L', 'I')):
        try:
            n = scripture.roman(cand)
        except Exception:
            continue
        if n and 1 <= n <= 40:
            return n
    return None


def blocks(text):
    """the page blocks in order: ('head', chapter or None) or ('para', text)"""
    out, page = [], []

    def flush():
        broke = False
        for b in page:
            if FOOT.match(b) or broke:
                broke = True
                continue
            out.append(('para', b))
            if not END.search(b):
                broke = True
        page.clear()
    raw = re.split(r'\n\s*\n', text)
    for r in raw:
        lines = [x for x in r.split('\n') if x.strip()]
        keep = []
        for ln in lines:
            m = HEAD_ODD.match(ln)
            if HEAD_EVEN.match(ln) or (m and len(ln) < 60) or SIGN.match(ln):
                if keep:
                    page.append(' '.join(' '.join(keep).split()))
                    keep = []
                flush()
                if m:
                    m2 = re.search(r'[-—]\s*([XVILTl]{1,7})\.?\s*\d', ln)
                    c1 = roman(m[1])
                    c2 = roman(m2[1]) if m2 else None
                    out.append(('head', (c1, int(m[2]) if m[2] else 1, c2 if c2 and c1 and c2 > c1 else c1)))
                else:
                    out.append(('head', None))
                continue
            if re.fullmatch(r'\s*\S{1,3}\s*', ln):
                continue
            keep.append(ln)
        if keep:
            t = re.sub(r'-\s*\n\s*', '', '\n'.join(keep))
            page.append(' '.join(t.split()))
    flush()
    return out


def join(bs):
    """(kind, text, goes on from the block before over a page turn)"""
    paras, last_open = [], False
    for kind, b in bs:
        if kind == 'head':
            paras.append(('head', b, False))
            continue
        paras.append(('para', b, last_open))
        last_open = not END.search(b)
    return paras


SEEN = collections.Counter(w for f, _, _ in SOURCES for w in re.findall(r"[A-Za-z]+", open(f'sources/{WORK}/{f}', encoding='utf-8').read()))
FIXES = [(c['from'], c['to']) for c in json.load(open(f'library/corrections/{WORK}.json'))['corrections']]
ABBREV = re.compile(r'(?:[A-Za-z]{1,4}\.){1,3}')


def ok_token(t):
    if t in ('§', '=', '/') or re.fullmatch(r"o['’]clock\W*", t):
        return True
    w = t.strip('.,;:!?()[]{}\'’‘"“”—–-')
    w = re.sub(r"(?:['’]s|s['’])$", lambda m: m[0][:-2] if m[0][0] in "'’" else 's', w)
    if ABBREV.fullmatch(t.strip('(){},;:')) or re.fullmatch(r'\d+(?:st|nd|rd|th)', w):
        return True
    if '-' in w and all(ok_token(x) for x in w.split('-') if x):
        return True
    if re.fullmatch(r'[A-Z][a-z]{3,}', w) and not garble.rare_pair(w):
        return True
    if not w or re.fullmatch(r'[\d.,;:()\-—–]+[ab]?', w) or re.fullmatch(r'[ivxlc]+', w, re.I):
        return True
    if re.fullmatch(r"[A-Za-z][a-z]+(?:[-'’][A-Za-z]+)*", w) and (garble.english(w) or garble.english(w.lower())):
        return True
    # a word that is not English: only if the scans print it, as here, three times or more
    return not garble.noise(w) and SEEN[w] >= 3


SENT_END = re.compile(r'(?<=[.!?])([”’"\')\]]*)\s+(?=[“‘"\'(\[]?[A-Z])')


def sentences(p):
    """sentences, not cut after an abbreviation, a roman number or a single letter"""
    out, last = [], 0
    for m in SENT_END.finditer(p):
        w = re.search(r'(\w+)\.$', p[last:m.start()])
        if w and (w[1].lower() in chunk.ABBR or len(w[1]) == 1 or re.fullmatch(r'[ivxlc]+', w[1], re.I)):
            continue
        out.append(p[last:m.end(1)])
        last = m.end()
    out.append(p[last:])
    return [x for x in out if x.strip()]


def fixed(s):
    for a, b in FIXES:
        s = s.replace(a, b)
    return s


def clean(p):
    p = re.sub(r'(?<![A-Za-z])\^+|\^+(?![A-Za-z])', '', p)   # the OCR's reading of a footnote mark or a quote
    out = []
    for s in sentences(p):
        if all(ok_token(t) for t in fixed(s).split()):
            out.append(s)
        elif not out or out[-1] != '...':
            out.append('...')
    t = ' '.join(out)
    t = re.sub(r'(?:\s*\.\.\.)+', ' ...', t).strip()
    if t.startswith('...'):
        t = t[3:].strip()
        t = '... ' + t if t else ''
    return t


def add(unit, text, cont):
    """a paragraph, or the rest of one that goes on over a page turn"""
    if cont and unit['paras']:
        unit['paras'][-1] += ' ' + text
    else:
        unit['paras'].append(text)


units = []
log = []
for fname, a_mark, b_mark in SOURCES:
    src = f'sources/{WORK}/{fname}'
    text = html.unescape(open(src, encoding='utf-8').read())
    a = text.find(a_mark)
    b = text.find(b_mark) if b_mark else len(text)
    paras = join(blocks(text[a:b]))
    ch = 0 if fname.startswith('pentateuch01') else 12
    lastv, cur = 0, None
    # the chapters each paragraph's page can hold: from the head before it to the head after it
    near, prev = [], None
    for kind, p, _ in paras:
        if kind == 'head' and p and p[0]:
            prev = p
        near.append([prev, None])
    nxt = None
    for i in range(len(paras) - 1, -1, -1):
        kind, p, _ = paras[i]
        if kind == 'head' and p and p[0]:
            nxt = p
        near[i][1] = nxt
    pending = None
    for i, (kind, p, cont) in enumerate(paras):
        if kind == 'head':
            if p and p[0] and ch < p[0] <= ch + 2:
                pending = p   # the page's main chapter; its first lines may still end the one before
            continue
        sec = SECTION.search(p[:160]) if p.isupper() or len(p) < 160 else None
        pc = PARA_CHAP.match(p)
        if sec or pc:
            n = roman((sec or pc)[1])
            if n and n >= ch:
                ch = n
                v1 = int(pc[2]) if pc and pc[2] else 1
                v2 = int(pc[3]) if pc and pc[3] else common.english_last(BOOK, ch)
                cur = {'ch': ch, 'v1': v1, 'v2': max(v1, min(v2, common.english_last(BOOK, ch))), 'heading': '', 'paras': [], 'src': fname}
                units.append(cur)
                lastv = 0
            if sec:   # a heading line: nothing of it goes in an excerpt
                continue
        if ch == 0:
            continue
        pieces, pos = [], 0
        for m in MARK.finditer(p):
            pieces.append((p[pos:m.start()], None))
            pos = m.start()
            pieces.append((None, m))
        rest = []
        first = cont
        for seg, m in pieces + [(p[pos:], None)]:
            if m is None:
                if seg is not None and seg.strip():
                    rest.append(seg.strip())
                continue
            # the text up to this mark belongs to what was open
            if rest and cur:
                add(cur, ' '.join(rest).rstrip(' —-'), first)
            rest, first = [], False
            v1 = int(m[1])
            v2 = int(m[2]) if m[2] else (max(int(x) for x in re.findall(r'\d+', m[3])) if m[3] else v1)
            last = common.english_last(BOOK, ch)
            if pending:
                if v1 >= lastv and v1 > pending[1] + 3 and v1 <= last:
                    log.append(f'still {ch}:{v1} under head {pending}')
                else:
                    log.append(f'head moves to {pending} at {ch}:{lastv} by {v1}')
                    ch, lastv, last = pending[0], 0, common.english_last(BOOK, pending[0])
                pending = None
            before, after = near[i]
            if v1 < lastv - 3 and ch < 40 and ((before and before[2] > ch) or (after and after[0] > ch)):
                log.append(f'new chapter {ch + 1} by verse {v1} after {lastv}')
                ch += 1
                last = common.english_last(BOOK, ch)
            elif v1 < lastv:
                log.append(f'back {ch}:{v1} after {lastv}: {p[m.start():m.start() + 50]}')
            if not 1 <= v1 <= last:
                log.append(f'mark out of place {ch}:{v1} after {lastv}: {p[m.start():m.start() + 50]}')
                continue
            lastv = v1
            cur = {'ch': ch, 'v1': v1, 'v2': max(v1, min(v2, last)), 'heading': '', 'paras': [], 'src': fname}
            units.append(cur)
        if rest and cur:
            add(cur, ' '.join(rest), first)
for u in units:
    u['paras'] = [c for c in (clean(x) for x in u['paras']) if len(MARK.sub('', c).replace('...', '').split()) >= 6]
units = [u for u in units if sum(len(x.split()) for x in u['paras']) >= 12]   # a section's title alone is left out
open('/tmp/keil-exodus.log', 'w').write('\n'.join(log))
os.makedirs(f'library/comments/{WORK}', exist_ok=True)
common.save(WORK, BOOK, units)
