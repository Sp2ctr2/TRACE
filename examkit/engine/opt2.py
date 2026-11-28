"""Find, per line, letter-spacing, word-spacing and absolute left x that make the
rendered glyph columns coincide with the original scan's glyph columns.
Uses raw (ls=0, ws=0) render r*.png + chars.json. Writes place.json."""
import cv2, numpy as np, json, os, sys
from geom import K, Y0, PW, PH, SH
R = os.environ['EXAM'] + '/scan/'
W = os.environ['EXAM']
meta = json.load(open(W + '/meta.json')); chars = json.load(open(W + '/chars.json'))
SIG = 2.5
_g = np.exp(-0.5 * (np.arange(-10, 11) / SIG) ** 2); _g /= _g.sum()
def blur(x): return np.convolve(x, _g, 'same')
O = {}; RW = {}
def orig(n):
    if n not in O:
        o = cv2.imread(R + f'w{n}.png', 0); b = (o < 115).astype(np.uint8)
        v = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 45)))
        h = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (120, 1)))
        O[n] = __import__('rowdet').apply_masks((b & (1 - cv2.dilate(v | h, np.ones((5, 5), np.uint8)))).astype(np.float32), n)
    return O[n]
def raw(n):
    if n not in RW:
        m = cv2.resize(cv2.imread(W + f'/r{n}.png', 0), (PW, PH)); b = (m < 140).astype(np.uint8)
        h = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (120, 1)))
        RW[n] = (b & (1 - cv2.dilate(h, np.ones((5, 5), np.uint8)))).astype(np.float32)
    return RW[n]

def evaluate(slices, base, idx, spb, ls, ws, ob, lo, hi):
    pos = base + idx * ls + spb * ws
    if (np.diff(pos) < -40).any(): return (-9, 0)
    pos = pos - min(0, pos.min())
    L = int(np.ceil(max(pos[i] + len(sl) for i, sl in enumerate(slices)) + 2))
    tp = np.zeros(L, np.float32)
    for i, sl in enumerate(slices):
        p = int(round(pos[i])); tp[p:p + len(sl)] += sl
    tp = blur(tp)
    # place template at every shift s in [lo,hi]; similarity over the whole window
    best = (-9, 0)
    nt = np.sqrt((tp * tp).sum()) + 1e-9; no = np.sqrt((ob * ob).sum()) + 1e-9
    full = np.correlate(ob, tp, 'valid') if len(ob) >= L else None
    if full is None: return best
    for s in range(max(0, lo), min(len(full) - 1, hi) + 1):
        sc = full[s] / (nt * no)
        if sc > best[0]: best = (float(sc), s)
    return best

out = {}
TGT_ = json.load(open(W + '/targets.json')) if os.path.exists(W + '/targets.json') else {}
keys = [k for k in meta if k in chars and meta[k]['kind'] in ('j', 'n', 'L')]
if len(sys.argv) > 1: keys = [k for k in keys if k.startswith(sys.argv[1])]
for key in keys:
    mt = meta[key]; n = mt['n']; cd = chars[key]; ch = cd['ch']
    if mt['kind'] == 'L':
        # template only for the text part (exclude point label rendered separately)
        pass
    if len(ch) < 3: continue
    rw = raw(n); y0, y1 = int(cd['y0']), int(cd['y1'])
    prof = rw[y0:y1, :].sum(0)
    lefts = np.array([c[1] for c in ch]); rights = np.array([c[2] for c in ch])
    isp = np.array([c[0] in '  ' for c in ch]); spb = np.concatenate([[0], np.cumsum(isp)[:-1]])
    idx = np.arange(len(ch)); base = lefts - lefts[0]
    slices = []
    for i in range(len(ch)):
        a = int(round(lefts[i])); b = int(round(rights[i])) if i == len(ch) - 1 else int(round(lefts[i + 1]))
        slices.append(prof[a:max(b, a + 1)].copy())
    # original window: the whole row extent inside the column (+margin)
    y = mt['y']; wl = int(mt['x0']) - 30; wr = int(mt['x1']) + 30
    if mt['kind'] == 'L': wr = int(TGT_.get(key + 'p', {}).get('pr', mt['r'] + 60) - 84)
    ob = blur(orig(n)[int(y - 15):int(y + 15), max(0, wl):min(PW, wr)].sum(0))
    exp = int(mt['l']) - max(0, wl)
    lo, hi = exp - 40, exp + 40
    nsp = int(isp.sum())
    best = (-9, 0, 0, 0)
    ls_c = np.arange(float(os.environ.get('OPT2_LSMIN', -0.5)), 8.01, 0.5); ws_c = np.arange(-2, 40.1, 2.0) if nsp else np.array([0.0])
    for ls in ls_c:
        for ws in ws_c:
            sc, s = evaluate(slices, base, idx, spb, ls, ws, ob, lo, hi)
            if sc > best[0]: best = (sc, ls, ws, s)
    _, bl, bw, _ = best
    for ls in np.arange(bl - 0.5, bl + 0.51, 0.125):
        for ws in (np.arange(bw - 2, bw + 2.01, 0.5) if nsp else [0.0]):
            sc, s = evaluate(slices, base, idx, spb, ls, ws, ob, lo, hi)
            if sc > best[0]: best = (sc, ls, ws, s)
    sc, ls, ws, s = best
    out[key] = dict(x=float(max(0, wl) + s), ls=float(round(ls, 3)), ws=float(round(ws, 3)), sc=round(float(sc), 3))
old = json.load(open(W + '/place.json')) if os.path.exists(W + '/place.json') and len(sys.argv) > 1 else {}
old.update(out)
json.dump(old, open(W + '/place.json', 'w'))
s = np.array([v['sc'] for v in out.values()])
print('lines', len(s), 'score pct', np.round(np.percentile(s, [5, 10, 25, 50]), 3))
