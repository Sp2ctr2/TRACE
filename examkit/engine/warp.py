"""Straighten phone photos of exam pages onto a fixed 1980x2800 canvas.

Input : $EXAM/src/*.jpg|png (sorted by name = page order)
        optional $EXAM/corners.json  {"3": [[x,y],[x,y],[x,y],[x,y]], ...}
        (TL, TR, BR, BL of the outer page frame, in original photo pixels)
Output: $EXAM/scan/w{n}.png  (normalised grey)   $EXAM/scan/wc{n}.png (colour)
        $EXAM/scan/dbg{n}.jpg (detected frame drawn on the photo)
The outer frame is mapped to x 88..1892, y 70..2362 (the B4 exam template).
"""
import cv2, numpy as np, json, os, sys, glob

E = os.environ['EXAM']
OX, OY, BW, BH = 88, 70, 1804, 2292
PW, PH = 1980, 2800
srcs = sorted(glob.glob(E + '/src/*.jp*g') + glob.glob(E + '/src/*.png'))
manual = json.load(open(E + '/corners.json')) if os.path.exists(E + '/corners.json') else {}
os.makedirs(E + '/scan', exist_ok=True)
only = [int(a) for a in sys.argv[1:]]


def normalise(g):
    bg = cv2.GaussianBlur(cv2.dilate(g, np.ones((25, 25), np.uint8)), (0, 0), 15)
    return np.clip(g.astype(float) / bg * 255, 0, 255).astype(np.uint8)


def auto_corners(norm):
    """outermost long ruled lines -> fitted lines -> 4 intersections"""
    H, W = norm.shape
    b = (norm < 150).astype(np.uint8)
    v = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 60)))
    h = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (60, 1)))
    v = cv2.morphologyEx(v, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 80)))
    h = cv2.morphologyEx(h, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (80, 3)))
    def comps(m, vertical):
        nc, lab, st, _ = cv2.connectedComponentsWithStats(m)
        out = []
        for i in range(1, nc):
            x, y, w, hh, a = st[i]
            if x < 8 or y < 8 or x + w > W - 8 or y + hh > H - 8: continue
            if vertical and hh > 0.3 * H and w < 0.05 * W: out.append(i)
            if not vertical and w > 0.3 * W and hh < 0.05 * H: out.append(i)
        return lab, st, out
    labv, stv, vs = comps(v, True); labh, sth, hs = comps(h, False)
    if len(vs) < 2 or len(hs) < 2: return None
    L = min(vs, key=lambda i: stv[i][0]); R = max(vs, key=lambda i: stv[i][0] + stv[i][2])
    T = min(hs, key=lambda i: sth[i][1]); B = max(hs, key=lambda i: sth[i][1] + sth[i][3])
    def line_fit(lab, i, vertical):
        ys, xs = np.where(lab == i)
        return np.polyfit(ys, xs, 1) if vertical else np.polyfit(xs, ys, 1)
    fL, fR = line_fit(labv, L, True), line_fit(labv, R, True)
    fT, fB = line_fit(labh, T, False), line_fit(labh, B, False)
    def X(fh, fv):
        x = W / 2
        for _ in range(20): y = np.polyval(fh, x); x = np.polyval(fv, y)
        return [x, y]
    return [X(fT, fL), X(fT, fR), X(fB, fR), X(fB, fL)]


def fit(pts, horiz):
    pts = np.array(pts, float)
    for _ in range(3):
        if horiz: p = np.polyfit(pts[:, 0], pts[:, 1], 2); r = pts[:, 1] - np.polyval(p, pts[:, 0])
        else: p = np.polyfit(pts[:, 1], pts[:, 0], 2); r = pts[:, 0] - np.polyval(p, pts[:, 1])
        k = np.abs(r) < max(3, 2.5 * np.median(np.abs(r))); pts = pts[k]
    return p


for n, path in enumerate(srcs, 1):
    if only and n not in only: continue
    col = cv2.imread(path); g = cv2.cvtColor(col, cv2.COLOR_BGR2GRAY); norm = normalise(g)
    b = (norm < 150).astype(np.uint8)
    v = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 25)))
    h = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 1)))
    C = manual.get(str(n)) or auto_corners(norm)
    if C is None:
        print(f'page {n}: frame not found -> add corners for "{n}" to corners.json'); continue
    C = [tuple(map(float, c)) for c in C]

    def track(a, bb, mask, horiz):
        """follow the frame line from corner a to corner bb; returns callable f(t-coord)"""
        n_ = int(abs((bb[0] - a[0]) if horiz else (bb[1] - a[1])) / 6)
        ts = np.linspace(0, 1, n_)
        pos = a[1] if horiz else a[0]
        pts = []; win = 28
        for t in ts:
            x = a[0] + (bb[0] - a[0]) * t; y = a[1] + (bb[1] - a[1]) * t
            exp_ = (pos if pts else (y if horiz else x)) * 0.7 + ((y if horiz else x)) * 0.3
            if horiz:
                xi = int(x); lo = int(exp_ - win); hi = int(exp_ + win)
                col = mask[max(0, lo):hi, max(0, xi - 3):xi + 4].max(1); idx = np.where(col)[0] + max(0, lo)
            else:
                yi = int(y); lo = int(exp_ - win); hi = int(exp_ + win)
                col = mask[max(0, yi - 3):yi + 4, max(0, lo):hi].max(0); idx = np.where(col)[0] + max(0, lo)
            if len(idx):
                # group into runs, take run centre nearest to expectation
                runs = np.split(idx, np.where(np.diff(idx) > 2)[0] + 1)
                cs = [r.mean() for r in runs]
                c = min(cs, key=lambda v: abs(v - exp_))
                if abs(c - exp_) <= win:
                    pos = c; pts.append(((x if horiz else c), (c if horiz else y)))
                    win = 14
        if len(pts) < 20: return None
        P_ = np.array(pts)
        k = 0 if horiz else 1
        o = np.argsort(P_[:, k]); P_ = P_[o]
        v = P_[:, 1 - k].copy()
        med = np.array([np.median(v[max(0, i - 6):i + 7]) for i in range(len(v))])
        keep = np.abs(v - med) < 4; P_ = P_[keep]
        u_, v_ = P_[:, k], P_[:, 1 - k]
        sm = np.array([np.mean(v_[max(0, i - 3):i + 4]) for i in range(len(v_))])
        def f(q, u_=u_, sm=sm):
            q = np.atleast_1d(np.asarray(q, float)); r = np.interp(q, u_, sm)
            lo, hi = q < u_[0], q > u_[-1]
            if lo.any(): s0 = (sm[min(15, len(sm) - 1)] - sm[0]) / max(1e-6, u_[min(15, len(u_) - 1)] - u_[0]); r[lo] = sm[0] + s0 * (q[lo] - u_[0])
            if hi.any(): s1 = (sm[-1] - sm[-16]) / max(1e-6, u_[-1] - u_[-16]); r[hi] = sm[-1] + s1 * (q[hi] - u_[-1])
            return r
        return f

    T = track(C[0], C[1], h, 1); B = track(C[3], C[2], h, 1); L = track(C[0], C[3], v, 0); R = track(C[1], C[2], v, 0)
    if any(q is None for q in (T, B, L, R)):
        print(f'page {n}: edge tracking failed -> check corners.json'); continue

    def inter(H_, V_, x, y):
        for _ in range(30): x = V_(y)[0]; y = H_(x)[0]
        return np.array([x, y])
    TL = inter(T, L, *C[0]); TR = inter(T, R, *C[1]); BR = inter(B, R, *C[2]); BL = inter(B, L, *C[3])
    xx, yy = np.meshgrid(np.arange(PW, dtype=float), np.arange(PH, dtype=float))
    u = ((xx - OX) / BW).ravel(); w = ((yy - OY) / BH).ravel()
    tx = TL[0] + u * (TR[0] - TL[0]); Tp = np.stack([tx, T(tx)])
    bx = BL[0] + u * (BR[0] - BL[0]); Bp = np.stack([bx, B(bx)])
    ly = TL[1] + w * (BL[1] - TL[1]); Lp = np.stack([L(ly), ly])
    ry = TR[1] + w * (BR[1] - TR[1]); Rp = np.stack([R(ry), ry])
    P = lambda q: np.array(q)[:, None]
    S = (1 - w) * Tp + w * Bp + (1 - u) * Lp + u * Rp - ((1 - u) * (1 - w) * P(TL) + u * (1 - w) * P(TR) + (1 - u) * w * P(BL) + u * w * P(BR))
    mx = S[0].reshape(PH, PW).astype(np.float32); my = S[1].reshape(PH, PW).astype(np.float32)
    cv2.imwrite(E + f'/scan/w{n}.png', cv2.remap(norm, mx, my, cv2.INTER_CUBIC, borderValue=255))
    cv2.imwrite(E + f'/scan/wc{n}.png', cv2.remap(col, mx, my, cv2.INTER_CUBIC, borderValue=(255, 255, 255)))
    vis = col.copy()
    for q in (TL, TR, BR, BL): cv2.circle(vis, (int(q[0]), int(q[1])), 25, (0, 0, 255), 6)
    cv2.imwrite(E + f'/scan/dbg{n}.jpg', cv2.resize(vis, None, fx=.25, fy=.25))
    print(f'page {n}: ok', np.round([TL, TR, BR, BL]).astype(int).tolist(), '(manual)' if str(n) in manual else '(auto)')
