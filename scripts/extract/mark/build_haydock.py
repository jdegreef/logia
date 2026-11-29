"""build_haydock.py: cut Haydock's notes on Mark from the archive.org transcription into
library/comments/haydock-mark/MRK.json. Run from the repository root."""
import html, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'romans'))
import chunk
WORK = 'haydock-mark'
SRC = 'haydock-catholic-bible-comment-haydock-george-leo-3948.txt'
VER = re.compile(r'^Ver\. (\d+)(?:\s*[-–,&]\s*(?:ver\. )?(\d+))*\.')
# Greek the OCR turned into noise, each left out and marked ' ... ' (found by reading every excerpt
# that a search for OCR noise flagged; never retyped)
GREEK = ['Iletpov,', '(Boavepyes) ', 'OTe eyeveto Katapovas;', '€v o,', '€v o0u', 'IIlpwtov Liwwva,', 'MaydaAa, or Maygdav.', 'OVdSE yap AVOpWIOG EOTLV O KOLWV TA TPOKEWMEVA YIWEOBAL OWHA KAL ALLA YPLOTOV AAA AUTOS O OTAUPWHELC UTEP NuUav yplotos.', 'XY NWA WANPWV EOTNKEV O LEPEUG, TA pNUATA POEyYOLEVOS EKELVA de SUVALLG, KAL N Xapls TOV O EOV EOTL. TOUTO LOU EOTL TO OWLLA, (NOL TOVTO TO pA HETAppLOLLCEL Ta TpOKEWEVA. Kat KaBarEp PWVN EKELVN N AEYOVOA AVEAVEOBE, KAL TANOUVEOVE, Kal TANPWOATE THV yNV, EppeOn HEV amaé, Sta mAaVTOC SE TOV YpOVOU VWETAL EpyW EVSUVALOVGA THY PUOLV THV NUETEPAV IPO TOALSOTOLLAV. OUTW KAL N PVN ALTN amas AEYGELoa, Ka EKaOTHV TPAIECAV EV TALS EKKANOLALG, EF EKELVOU LEYPL ONLEPOV, KaL LEYPL TNS AVTOU TAPOVOLAG, THV BVOLAV aTNpTLOLEVNV EpyaceTac.', 'mapaoKkeun', 'BovAeutns', 'Ev Totc akplPEoTEpOtc TO Kata Mapkov EvayyeAlov Lekpl TOV EPOBOVVTO yap, EXEL TO TEAOC.']
# the transcription's footnote marks ('[1]', and as the OCR reads them '[1', '(31', "'21", '{21', '\\41', '|!')
FOOTNOTE = re.compile(r"\s(?:\[\d+\]\}?|[\[{]\d(?=\s)|[\[{(]\d1(?=\s)|'\d[1\]]|\\\d1|\|[!)]|\d\|(?=—)|!\d!|(?<=gall\.\s)41(?= The Prot))")
used = set()
def clean(p):
    for g in GREEK:
        if g in p:
            used.add(g); p = p.replace(g, ' ... ')
    p = FOOTNOTE.sub('', p)
    p = re.sub(r'\s*(?:\.\.\.\s*)+', ' ... ', p).replace(' ... .', ' ...').strip()
    return ' '.join(p.split())
def paragraphs(text):
    out = []
    for p in re.split(r'\n\s*\n', text):
        p = re.sub(r'(?<=[a-z])-\s*\n\s*(?=[a-z])', '', p.strip())   # a word broken at a line end
        p = ' '.join(html.unescape(p).split())
        if p: out.append(p)
    return out
def run():
    text = open(f'sources/{WORK}/{SRC}', encoding='utf-8').read()
    a = text.find('\nMARK 1 \n'); b = text.find('HOLY GOSPEL OF JESUS CHRIST, \n\n\nACCORDING TO S. LUKE')
    body = text[a:b]
    body = body[:body.rfind('\nLUKE')] if '\nLUKE' in body else body
    units = []; ch = None; cur = None
    for p in paragraphs(body):
        m = re.match(r'^MARK (\d+)$', p)
        if m:
            ch = int(m[1]); cur = None; continue
        m = VER.match(p)
        if m:
            nums = [int(x) for x in re.findall(r'\d+', m[0])]
            if nums[-1] < nums[0]:   # 'Ver. 26-7.'
                nums[-1] = int(str(nums[0])[:-len(str(nums[-1]))] + str(nums[-1]))
            cur = {'ch': ch, 'v1': nums[0], 'v2': nums[-1], 'heading': '', 'paras': [p], 'src': SRC}
            units.append(cur); continue
        if cur is None:
            print('no verse', ch, p[:70]); continue
        prev = cur['paras'][-1]
        if not re.search(r'[.?!:;"”’)\]]$', prev) or re.match(r'^[a-z]', p):
            cur['paras'][-1] = prev + ' ' + p      # a paragraph the transcription broke mid-sentence
        else:
            cur['paras'].append(p)
    return units
if __name__ == '__main__':
    units = run()
    for u in units:
        u['paras'] = [clean(p) for p in u['paras']]
    assert used == set(GREEK), set(GREEK) - used
    data = chunk.build(WORK, 'MRK', units)
    for e in data['entries']:   # a cut that falls after Haydock's own ' ...' is marked once
        e['text'] = re.sub(r'\.\.\. \.\.\.$', '...', e['text'])
    chunk.dump(f'library/comments/{WORK}/MRK.json', data)
    w = [len(e['text'].split()) for e in data['entries']]
    print(len(units), 'notes', len(data['entries']), 'entries', sum(w), 'words, longest', max(w))
