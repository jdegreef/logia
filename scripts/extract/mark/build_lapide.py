"""build_lapide.py: cut Cornelius a Lapide's notes on Mark (The Great Commentary, tr. Mossman, Vol. III,
London: John Hodges, 1876) from the archive.org OCR into library/comments/lapide-mark/MRK.json.
Run from the repository root.

Lapide on Mark is brief (he refers the reader to his Matthew). Each note opens with a mark
('Ver. 25.', 'Vers. 2, 3.') or, often, with no mark and only the lemma, the Douay words of the
verse it is on, in italics the OCR loses. A paragraph is taken for a new note when its first words
are the Douay words of a later verse of the chapter (the Douay text of Mark from Project
Gutenberg, ebook 1581, is used only for this matching); otherwise it continues the note before it.
A verse mark the OCR garbled ('Ver. ;^2^.') is read from the lemma the same way. The Douay numbers
Mark 9 one less than the KJV (its 8:39 is the KJV's 9:1); those verses are moved to the KJV numbers
the Open Word Bible uses.

Every paragraph of a note is kept, packed by ../romans/chunk.py into entries of up to about 350
words. Running heads, page numbers, the translator's footnotes and their marks are dropped. Greek
and Hebrew the OCR turned to noise is listed in GREEK and each is replaced by ' ... ' (never retyped).
"""
import html, os, re, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import chunk
WORK = 'lapide-mark'
SRC = 'greatcommentaryo03lapi.txt'
DOUAY_URL = 'https://www.gutenberg.org/cache/epub/1581/pg1581.txt'
DOUAY = '/tmp/claude-lapide/pg1581.txt'
# Greek the OCR turned into noise, each left out and marked ' ... ' (found by reading every
# paragraph a search for OCR noise flagged; never retyped)
GREEK = [
    'h^dWu^',
    'mi^a^6/Livc(',
    '^jje/wv',
    ('(Gr. on) the time', '(Gr. ... ) the time'),
    ('For the Hebrew uses 3, beth', 'For the Hebrew uses ... beth'),
    ('The Gr. subjoins tu, which', 'The Gr. subjoins ... which'),
    '6 ay/o.-',
    'irrerl/irie;',
    "ff'Tapcirrw",
    "on g'Su 0 ^Xiog",
    'xa.) -jr^ut hvv^ov',
    'ci-oXiaai',
    "u'roKTeJvai",
    'ffuXXuTrou/Ajyo;',
    'cpoffxapripfi',
    'ftdenya;',
    'T/)wroi/ D/.aw;',
    '^f!?',
    '^X!}',
    'vy^ifSpe/zirri;',
    ("Thus, for y.apd'ia the Greek poets say xpahln, xpurepoi for xaprtpoi) for icD/)ov the Latins say nervus ; for (i-pTra^, rapax ; for ^o/J'/x;, forma.", ' ... '),
    'uKpa.',
    '£^effr»j',
    'xarati-om;',
    'ora» hi i:upabu 6 KupvC;',
    ('For the Hebrews use 2 as a preposition', 'For the Hebrews use ... as a preposition'),
    'tfTExoyAarwsa',
    'o^T^aac',
    'tfTrexouXarwj',
    't\\jyii.f',
    '^iOTui',
    'iWnui',
    'fioyikd>.w',
    'aXaXoi',
    'xaXwj',
    't^ovSemSfi',
    "h':raaa^e>",
    '\'■a^"} i-e-i',
    "aXs ci.va.'kov",
    'Itfa/x- /SoDuro',
    'xaraxusievovffiv avTuv',
    '0/ Soxounrc?',
    'riiifi',
    'i<f){iTeoaet',
    'viro\\7)mv',
    "X^jvo's",
    '0/ xanadlotTif',
    "<l>u'kuTr€/v",
    'vTiCfis^i/uLva-e',
    '^/ffr/x^s',
    'xaraXo^a',
    'iToifiov^',
    'ixda/i^eiaOai xai u.hri[Loy€v',
    'uPfSa 0 -^arfip',
    'ayS/?',
    '1:0.7^0',
    '-rar^o',
    'irare^',
    "a^/3a 0 '!:a.rn»",
    'aff</)aXw;',
    "■s-cf/^oXo/oi'",
    "Irci^ i'kw £»c).a<e",
    'H^QJ',
    'sx^raff/;',
    'Uffreiov',
]
# Verse marks that do not name the Douay verse their lemma is in: (chapter, mark as read) -> Douay verse.
# 'In this adulterous generation' is 8:38; 'And be despised' 9:11; 'And presently all the people
# seeing Jesus' 9:14 (Lapide numbers the rest of chapter 9 as the Douay does).
FIX = {(8, '34'): 38, (9, '12'): 11, (9, '15'): 14}
HEAD = re.compile(r'^\s*\S{1,4}\s+\S{1,2}\s+MARK,?\s+C\.?\s*\S+\.?\s*$'                 # '366  S.   MARK,   C.   I.'
                  r'|^\s*[A-Z][A-Z\'’,.\-\\]*(?:\s+[A-Z][A-Z\'’,.\-\\]*)*\s+[\dOIlU]{2,3}(?: \d)?\s*$'  # 'VALUE  OF   RELICS.  393'
                  r'|^\s*\d{1,3}\s*$|^\s*VOL\.\s+III\.?\s*$|^\s*S\S?\s+MARK,?\s+C\.?\s*\S+\.?\s+\d{3}\s*$')
CHAPTER = re.compile(r'^CHAPTER\s+[IVXL]+')
VER = re.compile(r'^\W{0,2}Vers?\.?\s+((?:[\dIlT]{1,2}(?:\s\d)?)(?:\s*[,&\-–]\s*[\dIlT]{1,2})*|\S{1,7}?)[.,]\s+')
END = re.compile(r'[.?!:;"”’)\]]\s*$')


def douay():
    if not os.path.exists(DOUAY):
        os.makedirs(os.path.dirname(DOUAY), exist_ok=True)
        subprocess.run(['curl', '-sSfL', '-o', DOUAY, DOUAY_URL], check=True)
    t = open(DOUAY, encoding='utf-8-sig').read()
    a = t.index('Mark Chapter 1\n'); b = t.index('ACCORDING TO ST. LUKE', a)
    verses = {}
    for m in re.finditer(r'(\d+):(\d+)\. (.*?)(?=\n\s*\n)', t[a:b], re.S):
        verses[(int(m[1]), int(m[2]))] = ' '.join(m[3].split())
    return verses


def same(a, b):
    """a word of the OCR and a word of the Douay text: equal, or one letter misread ('woinan')."""
    if a == b: return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1: return False
    if len(a) == len(b): return sum(x != y for x, y in zip(a, b)) <= 1
    s, l = sorted((a, b), key=len)
    return any(l[:i] + l[i + 1:] == s for i in range(len(l)))


def words(s):
    return [w for w in re.sub(r'[^a-z ]', '', re.sub(r'[\-—]', ' ', s.lower())).split() if w]


def lemma_verse(p, ch, lo, hi, verses, score=False):
    """the verse in ch, from lo to hi, whose Douay words p opens with (3 or more words in a row,
    found at the start of p or after one word; 4 or more after up to three), or None."""
    pw = words(' '.join(p.split()[:14]))
    best = None
    for v in range(lo, hi + 1):
        vw = verses.get((ch, v))
        if not vw: continue
        vw = words(vw)
        for off in (0, 1, 2, 3):
            n = 0
            for i in range(len(vw)):
                k = 0
                while off + k < len(pw) and i + k < len(vw) and same(pw[off + k], vw[i + k]):
                    k += 1
                n = max(n, k)
            need = 3 if off <= 1 and sum(len(w) for w in pw[off:off + 3]) >= 12 else 4
            if n >= need and (best is None or n > best[1]):
                best = (v, n)
    if score: return best or (None, 0)
    return best[0] if best else None


def mark_verses(s):
    """the verses of a mark's number ('2, 3', '1 6', 'I', '2T'), or None if unreadable."""
    s = s.replace('I', '1').replace('l', '1').replace('T', '1').replace(' ', '')
    nums = [int(x) for x in re.findall(r'\d+', s)]
    if not nums or not re.fullmatch(r'[\d,\-–&]+', s): return None
    return nums[0], nums[-1]


def lines_of(text):
    lines = text.split('\n')
    out, infoot = [], False
    for i, l in enumerate(lines):
        if HEAD.match(l):
            infoot = False; out.append(''); continue
        if re.match(r'^\s*[*†‡]\s', l) and (i == 0 or not lines[i - 1].strip()):
            infoot = True
        if infoot: continue
        out.append(l)
    return out


def paragraphs(lines):
    paras = []
    lines = [('\n' + l) if VER.match(l) else l for l in lines]          # a mark always starts a note
    for p in re.split(r'\n\s*\n', '\n'.join(lines)):
        p = re.sub(r'(?<=[a-z])-\s*\n\s*(?=[a-z])', '', p.strip())      # a word broken at a line end
        p = ' '.join(p.split())
        if not p: continue
        if paras and not VER.match(p) and (not END.search(paras[-1]) or re.match(r'^[a-z]', p)):
            paras[-1] += ' ' + p; continue                                 # broken by a page turn
        paras.append(p)
    return paras


def clean(p, used):
    for g in GREEK:
        old, new = g if isinstance(g, tuple) else (g, ' ... ')
        if old in p:
            used.add(g); p = p.replace(old, new)
    p = re.sub(r'(?<=[\w.,;:!?’”\'")])\s?[*†‡]+(?=[\s.,;:)"\'”’]|$)', '', p)   # footnote marks
    p = re.sub(r'\s*(?:\.\.\.\s*)+', ' ... ', p).replace(' ... .', ' ...').strip()
    return ' '.join(p.split())


def run():
    text = html.unescape(open(f'sources/{WORK}/{SRC}', encoding='utf-8').read())
    verses = douay()
    nverses = {c: max(v for (cc, v) in verses if cc == c) for c in range(1, 17)}
    lines = lines_of(text)
    starts = [i for i, l in enumerate(lines) if CHAPTER.match(l)]
    assert len(starts) == 16, len(starts)
    end = next(i for i, l in enumerate(lines) if i > starts[-1] and re.match(r'^\s*END\s+OF\s+VOL', l))
    units, log = [], []
    for ch, a in enumerate(starts, 1):
        b = starts[ch] if ch < 16 else end
        paras = paragraphs(lines[a + 1:b])
        # the chapter's summary of contents comes first: it names verse numbers before its clauses
        while paras and not VER.match(paras[0]) and (len(re.findall(r'(?:^|\s)\S?[\dIl]{1,2}\s+[A-Za-z]', paras[0])) >= 2
                                                    or len(paras[0]) < 6):
            paras.pop(0)
        cur = None
        for p in paras:
            m = VER.match(p)
            if m:
                vv = (FIX[(ch, m[1])],) * 2 if (ch, m[1]) in FIX else mark_verses(m[1])
                lv = lemma_verse(p[m.end():], ch, 1, nverses[ch], verses)
                if vv is None or vv[0] > nverses[ch] or (cur and vv[0] < cur['v1']):
                    if lv is None:
                        log.append(f'unplaced mark {ch}: {p[:70]}'); vv = (cur['v1'], cur['v2']) if cur else (1, 1)
                    else:
                        log.append(f'mark read from lemma {ch}:{lv}: {p[:50]}'); vv = (lv, lv)
                cur = {'ch': ch, 'v1': vv[0], 'v2': vv[1], 'heading': '', 'paras': [p], 'src': SRC}
                units.append(cur); continue
            lo = cur['v2'] + 1 if cur else 1
            lv = lemma_verse(p, ch, lo, nverses[ch], verses)
            if lv is not None:
                log.append(f'lemma {ch}:{lv}: {p[:60]}')
                cur = {'ch': ch, 'v1': lv, 'v2': lv, 'heading': '', 'paras': [p], 'src': SRC}
                units.append(cur); continue
            if cur is None:
                log.append(f'no verse {ch}: {p[:70]}'); continue
            cur['paras'].append(p)
    for u in units:      # the Douay (Vulgate) numbers Mark 9 one less than the KJV: Douay 8:39 is 9:1
        if u['ch'] == 8 and u['v1'] == 39: u['ch'], u['v1'], u['v2'] = 9, 1, 1
        elif u['ch'] == 9: u['v1'] += 1; u['v2'] += 1
    return units, log


if __name__ == '__main__':
    units, log = run()
    used = set()
    for u in units:
        u['paras'] = [clean(p, used) for p in u['paras']]
    assert used == set(GREEK), set(GREEK) - used
    if '-v' in sys.argv:
        print('\n'.join(log))
    data = chunk.build(WORK, 'MRK', units)
    chunk.dump(f'library/comments/{WORK}/MRK.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'notes', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
