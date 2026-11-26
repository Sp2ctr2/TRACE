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
    v = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 50)))
    h = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (50, 1)))
    C = manual.get(str(n)) or auto_corners(norm)
    if C is None:
        print(f'page {n}: frame not found -> add corners for "{n}" to corners.json'); continue
    C = [tuple(map(float, c)) for c in C]

    def side(a, bb, mask, horiz):
        pts = []
        for t in np.linspace(0.08, 0.92, 60):
            x = a[0] + (bb[0] - a[0]) * t; y = a[1] + (bb[1] - a[1]) * t
            if horiz:
                xi = int(x); y0 = int(y - 45); ys = np.where(mask[max(0, y0):int(y + 45), xi])[0]
                if len(ys): pts.append((xi, ys[np.argmin(abs(ys + max(0, y0) - y))] + max(0, y0)))
            else:
                yi = int(y); x0 = int(x - 45); xs = np.where(mask[yi, max(0, x0):int(x + 45)])[0]
                if len(xs): pts.append((xs[np.argmin(abs(xs + max(0, x0) - x))] + max(0, x0), yi))
        return fit(pts, horiz) if len(pts) >= 10 else None

    T = side(C[0], C[1], h, 1); B = side(C[3], C[2], h, 1); L = side(C[0], C[3], v, 0); R = side(C[1], C[2], v, 0)
    if any(q is None for q in (T, B, L, R)):
        print(f'page {n}: edge fit failed -> check corners.json'); continue

    def inter(H_, V_, x, y):
        for _ in range(30): x = np.polyval(V_, y); y = np.polyval(H_, x)
        return np.array([x, y])
    TL = inter(T, L, *C[0]); TR = inter(T, R, *C[1]); BR = inter(B, R, *C[2]); BL = inter(B, L, *C[3])
    xx, yy = np.meshgrid(np.arange(PW, dtype=float), np.arange(PH, dtype=float))
    u = ((xx - OX) / BW).ravel(); w = ((yy - OY) / BH).ravel()
    tx = TL[0] + u * (TR[0] - TL[0]); Tp = np.stack([tx, np.polyval(T, tx)])
    bx = BL[0] + u * (BR[0] - BL[0]); Bp = np.stack([bx, np.polyval(B, bx)])
    ly = TL[1] + w * (BL[1] - TL[1]); Lp = np.stack([np.polyval(L, ly), ly])
    ry = TR[1] + w * (BR[1] - TR[1]); Rp = np.stack([np.polyval(R, ry), ry])
    P = lambda q: np.array(q)[:, None]
    S = (1 - w) * Tp + w * Bp + (1 - u) * Lp + u * Rp - ((1 - u) * (1 - w) * P(TL) + u * (1 - w) * P(TR) + (1 - u) * w * P(BL) + u * w * P(BR))
    mx = S[0].reshape(PH, PW).astype(np.float32); my = S[1].reshape(PH, PW).astype(np.float32)
    cv2.imwrite(E + f'/scan/w{n}.png', cv2.remap(norm, mx, my, cv2.INTER_CUBIC, borderValue=255))
    cv2.imwrite(E + f'/scan/wc{n}.png', cv2.remap(col, mx, my, cv2.INTER_CUBIC, borderValue=(255, 255, 255)))
    vis = col.copy()
    for q in (TL, TR, BR, BL): cv2.circle(vis, (int(q[0]), int(q[1])), 25, (0, 0, 255), 6)
    cv2.imwrite(E + f'/scan/dbg{n}.jpg', cv2.resize(vis, None, fx=.25, fy=.25))
    print(f'page {n}: ok', np.round([TL, TR, BR, BL]).astype(int).tolist(), '(manual)' if str(n) in manual else '(auto)')
