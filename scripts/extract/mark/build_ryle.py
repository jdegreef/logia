"""build_ryle.py: cut Ryle's Expository Thoughts on St. Mark (New York: Carter, 1879) from the
archive.org OCR into library/comments/ryle-mark/MRK.json. Run from the repository root.

Each of Ryle's 76 sections prints the KJV text of its verses and then the exposition. The
exposition is kept whole, paragraph by paragraph, packed by ../romans/chunk.py into entries of
up to about 350 words on the section's verses, like ryle-matthew. Running heads, page numbers,
footnotes and footnote marks are dropped.

This scan's OCR lost the hyphens of words broken at a line end ('watch' / 'fulness'). Two line
pieces are joined only where the joined word occurs elsewhere in the same scan (or in the
1859 Ipswich printing of the same text, archive.org expositorythough00ryleiala, used only as a
word list) at least as often as the two pieces stand side by side in the middle of a line.
"""
import collections, html, os, re, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import chunk
WORK = 'ryle-mark'
SRC = 'expositorythough00ryleuoft.txt'
SECTIONS = [(1, 1, 8), (1, 9, 20), (1, 21, 34), (1, 35, 39), (1, 40, 45),
            (2, 1, 12), (2, 13, 22), (2, 23, 28),
            (3, 1, 12), (3, 13, 21), (3, 22, 30), (3, 31, 35),
            (4, 1, 20), (4, 21, 25), (4, 26, 29), (4, 30, 34), (4, 35, 41),
            (5, 1, 17), (5, 18, 20), (5, 21, 34), (5, 35, 43),
            (6, 1, 6), (6, 7, 13), (6, 14, 29), (6, 30, 34), (6, 35, 46), (6, 47, 56),
            (7, 1, 13), (7, 14, 23), (7, 24, 30), (7, 31, 37),
            (8, 1, 13), (8, 14, 21), (8, 22, 26), (8, 27, 33), (8, 34, 38),
            (9, 1, 13), (9, 14, 29), (9, 30, 37), (9, 38, 50),
            (10, 1, 12), (10, 13, 16), (10, 17, 27), (10, 28, 34), (10, 35, 45), (10, 46, 52),
            (11, 1, 11), (11, 12, 21), (11, 22, 26), (11, 27, 33),
            (12, 1, 12), (12, 13, 17), (12, 18, 27), (12, 28, 34), (12, 35, 44),
            (13, 1, 8), (13, 9, 13), (13, 14, 23), (13, 24, 31), (13, 32, 37),
            (14, 1, 9), (14, 10, 16), (14, 17, 25), (14, 26, 31), (14, 32, 42), (14, 43, 52),
            (14, 53, 65), (14, 66, 72),
            (15, 1, 15), (15, 16, 32), (15, 33, 38), (15, 39, 47),
            (16, 1, 8), (16, 9, 14), (16, 15, 18), (16, 19, 20)]
HEAD = re.compile(r'^M[A-Z]{3,4}:?\s+[IVXLTm.]{1,6}\s+\d{1,2}\s*[—\-^]')       # 'MAEK I. 9—20.'
RUNNING = re.compile(r'^\s*\S{0,6}\s*EXPOS.{0,12}THOUGHTS\W*$|^\s*\S{3,6},?\s+CHAP\.?\s.{0,16}$|^\s*\d{1,3}\s*$')
WORD = re.compile(r"[A-Za-z]+")
FOOT = re.compile(r'^\s*[*†‡]')
TAIL = re.compile(r"([A-Za-z]+)$")
LEAD = re.compile(r"^([a-z]+)")
KNOWN = set()


def vocab(texts):
    """counts of words found in the middle of a line, and of adjacent word pairs."""
    words, pairs = collections.Counter(), collections.Counter()
    for t in texts:
        for line in t.split('\n'):
            ws = line.split()
            inner = ws[1:-1]
            for w in inner:
                m = WORD.fullmatch(w.strip('.,;:!?"\'()'))
                if m: words[m[0].lower()] += 1
            for a, b in zip(ws, ws[1:]):
                if WORD.fullmatch(a) and WORD.fullmatch(b):
                    pairs[(a.lower(), b.lower())] += 1
    return words, pairs


def join_lines(lines, words, pairs):
    """one paragraph from its lines, joining a word the OCR split at a line end."""
    out = ''
    for line in lines:
        line = line.strip()
        if not out:
            out = line; continue
        if out.endswith('-') and re.match(r'[a-z]', line):           # a hyphen the OCR kept
            out = out[:-1] + line; continue
        a, b = TAIL.search(out), LEAD.match(line)
        if a and b:
            whole = (a[1] + b[1]).lower()
            if words[whole] and words[whole] >= pairs[(a[1].lower(), b[1].lower())]:
                out += line; continue
        out += ' ' + line
    return ' '.join(out.split())


def paragraphs(block, words, pairs):
    lines = block.split('\n')
    keep, infoot = [], False
    for i, l in enumerate(lines):
        if RUNNING.match(l):
            infoot = False; continue
        if FOOT.match(l) and (i == 0 or not lines[i - 1].strip()):
            infoot = True
        if infoot: continue
        ws = [w for w in re.findall(r"[A-Za-z]+", l) if len(w) > 2]
        caps = sum(c.isupper() for c in l) / max(1, sum(c.isalpha() for c in l))
        if len(ws) >= 4 and caps > 0.5 and sum(w.lower() in KNOWN for w in ws) < len(ws) / 4:
            print('noise line left out:', l.strip()); continue      # OCR noise from a smudged line
        keep.append(l)
    paras = []
    for p in re.split(r'\n\s*\n', '\n'.join(keep)):
        ls = [x for x in p.split('\n') if x.strip()]
        if not ls: continue
        if paras and (not re.search(r'[.?!:;"”’)\]]$', paras[-1][-1].strip()) or re.match(r'^[a-z]', ls[0].strip())):
            paras[-1] += ls                      # a paragraph broken by a page turn
        else:
            paras.append(ls)
    out = []
    for ls in paras:
        t = join_lines(ls, words, pairs)
        t = re.sub(r'(?<=[\w.,;:!?’”\'"])\s?[*†‡]+(?=[\s.,;:)"\'”’]|$)', '', t)   # footnote marks
        out.append(t)
    return out


def run():
    text = html.unescape(open(f'sources/{WORK}/{SRC}', encoding='utf-8').read())
    other = '/tmp/claude-ryle/expositorythough00ryleiala.txt'
    if not os.path.exists(other):
        os.makedirs(os.path.dirname(other), exist_ok=True)
        subprocess.run(['curl', '-sSfL', '-o', other,
                        'https://archive.org/download/expositorythough00ryleiala/expositorythough00ryleiala_djvu.txt'], check=True)
    words, pairs = vocab([text, open(other, encoding='utf-8').read()])
    KNOWN.update(w for w, n in words.items() if n > 2)
    lines = text.split('\n')
    heads = [i for i, l in enumerate(lines) if HEAD.match(l) and len(l.strip()) < 30 and 'CHAP' not in l]
    assert len(heads) == len(SECTIONS), (len(heads), len(SECTIONS))
    units = []
    for k, (i, (ch, v1, v2)) in enumerate(zip(heads, SECTIONS)):
        end = heads[k + 1] if k + 1 < len(heads) else len(lines)
        body = lines[i + 1:end]
        # the exposition starts after the KJV text, at the first paragraph after the line of the
        # last verse whose first words hold a word in capitals ('THE Gospel', 'A SHIPWRECK')
        wide = next(j for j, l in enumerate(body) if len(l.strip()) >= 52)   # the exposition's wider lines
        last = max([j for j, l in enumerate(body[:wide]) if (m := re.match(r'^\W*(\d{1,2})\s+[A-Z]', l))
                    and v1 <= int(m[1]) <= v2] or [0])
        start = next(j for j, l in enumerate(body) if j > last and not body[j - 1].strip()
                     and re.match(r'^\S*\s*\S*[A-Z]{2,}', l) and not RUNNING.match(l))
        block = '\n'.join(body[start:])
        if k + 1 == len(heads):
            block = re.split(r'\n\s*(?:THE\s+END|END\s+OF)', block)[0]
        units.append({'ch': ch, 'v1': v1, 'v2': v2, 'heading': '', 'paras': paragraphs(block, words, pairs), 'src': SRC})
    return units


if __name__ == '__main__':
    units = run()
    data = chunk.build(WORK, 'MRK', units)
    chunk.dump(f'library/comments/{WORK}/MRK.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'sections', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
