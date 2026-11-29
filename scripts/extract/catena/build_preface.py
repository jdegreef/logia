"""The Advertisement and Preface of the Oxford Catena Aurea (Vol. I, St. Matthew, 1841), from the
archive.org scan catenaaureacomme00thomuoft (University of Toronto), saved with
scripts/extract/romans/fetch_scan.py. The Preface is Mark Pattison's, signed for the editors by
J. H. Newman ("J. H. N."); it explains how the Catena was made and what its labels mean.

Running heads ("iv  PREFACE."), the sheet signatures ("VOL. i. b", "b 2") and the footnotes at
the foot of a page are left out; so are the footnote letters in the text ("Cramer b"). A word the
OCR broke at a line end without its hyphen ("pre / served") is joined when the joined word is
common in Logia's other excerpts and the two halves are not. The scan's other misreadings
("writh", "fewr") are kept; library/prefaces/catena.json corrects them at build time."""
import collections, glob, html, json, os, re
ROOT = os.environ.get("LOGIA", "/home/user/logia")
SRC = 'catenaaureacomme00thomuoft.txt'
URL = 'https://archive.org/details/catenaaureacomme00thomuoft'
HEAD = re.compile(r'^\s*(?:[ivxl]+\s+)?PREFACE[.,]?\s*(?:[ivxl]+)?\s*$|^\s*VOL\.\s+i\.\s+\S+\s*$|^\s*[a-z]\s+\d\s*$')
FOOTNOTE = re.compile(r'^[a-c]\s{1,3}[A-Z]')
# footnote letters printed after a word: (the text as the scan reads, without the letter)
MARKERS = [(r'(?<=Fabri- \n)ciusa\b', 'cius'), (r'(?<=Cramer) b\b', ''), (r'(?<=language) b(?=\.)', '')]
END = re.compile(r'[.?!:;"”’\')\]]\s*$')


def vocab():
    words, pairs = collections.Counter(), collections.Counter()
    for p in glob.glob(os.path.join(ROOT, 'library', 'comments', '*', '*.json')):
        for e in json.load(open(p, encoding='utf-8'))['entries']:
            low = [w.lower() for w in re.findall(r'[A-Za-z]+', e['text'])]
            words.update(low)
            pairs.update(zip(low, low[1:]))
    return words, pairs


def joins(x, y, W, B):
    """Is "x / y" at a line end one word the OCR split?"""
    x, y = x.lower(), y.lower()
    return W[x + y] >= 3 and (W[x] < 3 or W[y] < 3 or W[x + y] > 3 * B[(x, y)])


def paragraphs(lines, W, B):
    paras, cur, skip, blank = [], '', False, 0
    for ln in lines + ['']:
        if skip:                       # a footnote runs to the foot of its page
            blank = blank + 1 if not ln.strip() else 0
            if blank >= 2: skip = False
            continue
        if HEAD.match(ln): continue
        if not ln.strip():
            blank += 1
            if cur: paras.append(cur); cur = ''
            continue
        if FOOTNOTE.match(ln) and blank and not cur:
            skip, blank = True, 0; continue
        blank = 0
        ln = ' '.join(ln.split())
        if not cur: cur = ln; continue
        a, b = re.search(r'(\S+)$', cur)[1], re.match(r'(\S+)', ln)[1]
        if a.endswith('-') and re.match(r'[a-z]', b):
            cur = cur[:-1] + ln
        elif re.fullmatch(r'[A-Za-z]+', a) and re.match(r'[a-z]+', b) and joins(a, re.match(r'[a-z]+', b)[0], W, B):
            cur += ln
        else:
            cur += ' ' + ln
    # a paragraph broken by a page turn goes on
    out = []
    for p in paras:
        if out and out[-1].endswith('-') and re.match(r'[a-z]', p):
            out[-1] = out[-1][:-1] + p
        elif out and (not END.search(out[-1]) or re.match(r'[a-z]', p)):
            out[-1] += ' ' + p
        else:
            out.append(p)
    return out


def main():
    text = html.unescape(open(os.path.join(ROOT, 'sources', 'catena', SRC), encoding='utf-8').read())
    a = text.index('ADVERTISEMENT.'); p = text.index('PREFACE.', a); z = text.index('J.  H.  N.', p)
    for old, new in MARKERS:
        text, n = re.subn(old, new, text)
        assert n == 1, old
    a = text.index('ADVERTISEMENT.'); p = text.index('PREFACE.', a); z = text.index('J.  H.  N.', p)
    W, B = vocab()
    adv = paragraphs(text[a + len('ADVERTISEMENT.'):p].split('\n'), W, B)
    pre = paragraphs(text[p + len('PREFACE.'):z].split('\n'), W, B)
    path = os.path.join(ROOT, 'library', 'prefaces', 'catena.json')
    old = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    doc = {
        'id': 'catena',
        'works': ['catena-matthew', 'catena-mark', 'catena-luke', 'catena'],
        'title': 'Advertisement and Preface to the Catena Aurea',
        'by': 'Mark Pattison, for the editors (signed J. H. N.)',
        'edition': 'Catena Aurea, Vol. I, Part I: St. Matthew (Oxford: John Henry Parker, 1841)', 'year': 1841,
        'source': SRC, 'source_url': URL,
        'sections': [{'heading': 'Advertisement', 'paragraphs': adv},
                     {'heading': 'Preface', 'paragraphs': pre, 'signed': 'J. H. N.'}],
        'corrections': old.get('corrections', []),
        'status': 'ai_draft',
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write(json.dumps(doc, ensure_ascii=False, indent=1) + '\n')
    print(len(adv), 'paragraphs of the Advertisement,', len(pre), 'of the Preface,',
          sum(len(x.split()) for x in adv + pre), 'words')


if __name__ == '__main__':
    main()
