"""OCR draft: fill the «row i y=Y» placeholders of c/p{n}.txt with Tesseract (kor+eng).

usage: ek ocr <dir> [pages..]
* one Tesseract run per page (word boxes, TSV) on the straightened scan, handwriting masks
  whitened; words are assigned to the placeholder rows of each block by position
* leading junk that OCR makes of ①..⑤ is replaced by the next circled number in the block
* every block that received OCR text gets the option  ocr=1  — QA FAILS while any block
  still has it.  Review the block (ek quick + ek check sheets) and delete 'ocr=1'.
Never trust OCR text unchecked: Korean particles, quotes, circled letters and math are
frequently wrong.
"""
import cv2, numpy as np, os, re, sys, subprocess, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rowdet import rows, MASKS

E = os.environ['EXAM']
SCALE = 1.6
CIRC = '①②③④⑤'
PH_RE = re.compile(r'«row (\d+) y=(\d+)»')


def tsv_words(n, box):
    """Tesseract words (absolute scan coords) inside one block region; handwriting masks whitened"""
    x0, x1, y0, y1 = box
    g = cv2.imread(E + f'/scan/w{n}.png', 0).copy()
    for (a, b, c, d) in MASKS.get(n, []): g[int(b):int(d), int(a):int(c)] = 255
    pad = 10; X0, Y0 = max(0, x0 - pad), max(0, y0 - pad)
    crop = g[Y0:y1 + pad, X0:x1 + pad]
    big = cv2.resize(crop, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
    big = cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    p = E + f'/.ocr_tmp.png'; cv2.imwrite(p, big)
    out = subprocess.run(['tesseract', p, '-', '-l', 'kor+eng', '--psm', '6', 'tsv'], capture_output=True, text=True).stdout
    os.remove(p)
    words = []
    for ln in out.splitlines()[1:]:
        f = ln.split('\t')
        if len(f) < 12 or not f[11].strip() or float(f[10]) < 0: continue
        x, y, w, h = (int(v) for v in f[6:10])
        x = (x - 20) / SCALE + X0; y = (y - 20) / SCALE + Y0; w /= SCALE; h /= SCALE
        words.append(dict(x0=x, x1=x + w, yc=y + h / 2, h=h, t=f[11], conf=float(f[10])))
    return words


def join_syllables(t):
    """Tesseract often splits Korean into single syllables ('진 행 한 다'): when most Hangul tokens are
    single syllables, glue runs of 3+ of them (a missing space is quicker to fix than many extra ones)"""
    tok = t.split(' ')
    core = lambda w: re.sub(r'[^가-힣]', '', w)
    hk = [w for w in tok if core(w)]
    if not hk or sum(len(core(w)) == 1 for w in hk) / len(hk) < 0.5: return t
    out, run = [], []
    for w in tok + ['']:
        if len(core(w)) == 1 and re.fullmatch(r'[가-힣][.,?!]?', w): run.append(w); continue
        if run: out += [''.join(run)] if len(run) >= 3 else run; run = []
        if w: out.append(w)
    return ' '.join(out)


def fix_line(t, state):
    t = t.replace('|', '').replace('  ', ' ').strip()
    t = join_syllables(t)
    t = re.sub(r'\s+([,.?!])', r'\1', t)
    m = re.match(r'^(\d{1,2})\s*\.\s*(.*)$', t)
    if m: state['c'] = 0; return f'{m.group(1)}. {m.group(2)}'
    m = re.match(r'^([@©®Ⓒⓒ0O①②③④⑤]{1,2}|\(?[1-5]\))\s+(.*)$', t)
    if m and state.get('choices', True):
        i = state['c']; state['c'] = min(i + 1, 4)
        return f'{CIRC[i]} {m.group(2)}'
    return t


def fill(n):
    path = E + f'/c/p{n}.txt'
    if not os.path.exists(path): print(f'p{n}: no c/p{n}.txt (run ek layout first)'); return
    L = open(path, encoding='utf-8').read().split('\n')
    if not any(PH_RE.search(l) for l in L): print(f'p{n}: no «row» placeholders'); return
    out, blk, state, touched, filled = [], None, {'c': 0}, set(), 0
    for i, l in enumerate(L):
        if l.startswith('#'):
            parts = l[1:].split(); blk = (parts[0], *map(int, parts[1:5])); state = {'c': 0}
            words = tsv_words(n, blk[1:]) if any(PH_RE.search(q) for q in L[i + 1:next((j for j in range(i + 1, len(L)) if L[j].startswith('#')), len(L))]) else []
            out.append(l); continue
        m = PH_RE.search(l)
        if not m or blk is None: out.append(l); continue
        name, x0, x1, y0, y1 = blk; yr = int(m.group(2))
        ws = [w for w in words if abs(w['yc'] - yr) < 16 and w['x0'] >= x0 - 12 and w['x1'] <= x1 + 12]
        ws.sort(key=lambda w: w['x0'])
        if l.rstrip().endswith('»[?점]'):                       # the right-aligned [N점] is a separate label
            ws = [w for w in ws if not re.fullmatch(r'\[?\d점\]?|\[\d|점\]', w['t'])]
        txt = fix_line(' '.join(w['t'] for w in ws), state) if ws else '«OCR 실패 — 직접 입력»'
        out.append(l[:m.start()] + txt + l[m.end():]); touched.add(name); filled += 1
    out = [(l + ' ocr=1') if l.startswith('#') and l[1:].split()[0] in touched and 'ocr=1' not in l else l for l in out]
    open(path, 'w', encoding='utf-8').write('\n'.join(out))
    print(f'p{n}: {filled} rows drafted by OCR in {len(touched)} blocks (marked ocr=1 — review, then remove)')


if __name__ == '__main__':
    if subprocess.run(['which', 'tesseract'], capture_output=True).returncode:
        raise SystemExit('tesseract not installed: run `ek setup`')
    pages = [int(a) for a in sys.argv[1:]] or sorted(int(re.findall(r'p(\d+)\.txt', p)[0]) for p in glob.glob(E + '/c/p*.txt'))
    for n in pages: fill(n)
