"""build_calvin.py: cut Calvin's Harmony of the Evangelists on Mark from the CCEL section pages
already saved for calvin-matthew and calvin-luke into library/comments/calvin-mark/MRK.json.
Run from the repository root.

Each section page is headed by the passages it expounds ('MATTHEW 3:1-6; MARK 1:1-6; LUKE
3:1-6'); the sections that name Mark are used. In a section headed first by Mark, Calvin's
general comment, before his first verse mark, is on the section's verses of Mark (in the
others it is in calvin-matthew or calvin-luke and not repeated); a bare number before any
mark is in the Gospel the heading names first; a bold mark naming Mark ('Mark 5:34.') opens
a comment on that verse, and a bare number after it ('36.') goes on in Mark; a mark naming
Matthew or Luke turns to that Gospel, and what follows it is left to calvin-matthew or
calvin-luke. The Gospel text printed in columns above each section is left out."""
import glob, json, os, re, shutil, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import ccelparas, chunk
WORK = 'calvin-mark'
HEAD = re.compile(r'MARK (\d+):(\d+)(?:-(?:(\d+):)?(\d+))?')
MARK = re.compile(r'^(Matthew|Mark|Luke|John) (\d+):(\d+)\.?')
BARE = re.compile(r'^(\d+)\.\s?$')
FIRST = re.compile(r'^(MATTHEW|MARK|LUKE|JOHN)\b', re.I)
def lemma_of(parts):
    # the italic words printed straight after the bold verse mark, as Calvin's lemma
    for i, (fm, d) in enumerate(parts):
        if 'b' not in fm:
            if 'i' in fm:
                return d.strip().rstrip('.,;:').strip()
            return ''
    return ''
def sections():
    seen = {}
    for d in ('calvin-matthew', 'calvin-luke'):
        for f in glob.glob(f'sources/{d}/*.html'):
            seen.setdefault(os.path.basename(f), f)
    return seen
def run():
    units = []
    srcs = sections()
    for name, path in sorted(srcs.items()):
        ps = ccelparas.paras(path)
        head = next((p['text'] for p in ps if p['cls'].startswith('HDG')), '')
        m = HEAD.search(head.upper())
        if not m:
            continue
        c1, v1 = int(m[1]), int(m[2]); c2 = int(m[3] or c1); v2 = int(m[4] or v1)
        if c2 != c1:   # a section running into the next chapter: its first chapter's verses
            v2 = json.load(open(f'bible/owb/en/MRK.{c1}.json'))['verses'][-1]
        gospel, cur = 'general', None
        for p in ps:
            if p['table'] or p['cls'].startswith('HDG') or p['cls'] == 'Super' or not p['text']:
                continue
            bold = ''.join(d for fm, d in p['parts'] if 'b' in fm).strip()
            italic = lemma_of(p['parts'])
            mk = MARK.match(bold)
            if mk:
                gospel = mk[1]
                if gospel == 'Mark':
                    ch, v = int(mk[2]), int(mk[3])
                    cur = {'ch': ch, 'v1': v, 'v2': v, 'heading': italic, 'paras': [p['text']], 'src': name}
                    units.append(cur)
                if gospel != 'Mark':
                    cur = None
                continue
            bare = BARE.match(bold)
            if bare and gospel == 'general':
                # a bare number before any mark is in the first Gospel the heading names
                gospel = FIRST.match(head.strip())[1].capitalize()
                cur = {'ch': c1} if gospel == 'Mark' else None
            if bare and gospel == 'Mark' and cur:
                v = int(bare[1])
                cur = {'ch': cur['ch'], 'v1': v, 'v2': v, 'heading': italic, 'paras': [p['text']], 'src': name}
                units.append(cur); continue
            if gospel == 'general':
                if not head.strip().upper().startswith('MARK'):
                    continue   # headed first by Matthew or Luke: that work holds the general comment
                if cur is None or cur.get('general') != name:
                    cur = {'ch': c1, 'v1': v1, 'v2': v2, 'heading': '', 'paras': [], 'src': name, 'general': name}
                    units.append(cur)
                cur['paras'].append(p['text']); continue
            if gospel == 'Mark' and cur:
                cur['paras'].append(p['text'])
    return [u for u in units if u['paras']]
if __name__ == '__main__':
    units = run()
    for u in units:
        u.pop('general', None)
    units.sort(key=lambda u: (u['ch'], u['v1'], u['v2']))
    data = chunk.build(WORK, 'MRK', units)
    os.makedirs(f'library/comments/{WORK}', exist_ok=True)
    chunk.dump(f'library/comments/{WORK}/MRK.json', data)
    # each entry's source page is saved under sources/calvin-mark/ too, as verify_sources reads a work's own folder
    os.makedirs(f'sources/{WORK}', exist_ok=True)
    srcs = sections()
    for name in sorted({e['sources'][0] for e in data['entries']}):
        shutil.copy(srcs[name], f'sources/{WORK}/{name}')
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'units', len(data['entries']), 'entries', sum(w), 'words')
