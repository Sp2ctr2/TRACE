"""Which font did the original use?  usage: ek fontfit <dir> [font ...]

For every candidate font the whole exam is rendered with that font forced on all body text,
then opt2 fits letter/word spacing per line against the scan and reports the glyph-profile
correlation (place.json 'sc').  The font whose glyph shapes line up best wins, per block.
Candidates default to all registered aliases (build.FONTS).  Build intermediates are restored.
Writes fontfit.json and prints suggested `font=` options for c/p{n}.txt blocks.
"""
import os, sys, json, re, glob, shutil, subprocess
import numpy as np

E = os.environ['EXAM']; ENG = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ENG)
from build import FONTS

cands = sys.argv[1:] or list(FONTS)
bak = E + '/.fontfit_bak'; os.makedirs(bak, exist_ok=True)
saved = [p for p in ['place.json', 'chars.json', 'exam.html', 'meta.json'] + [os.path.basename(q) for q in glob.glob(E + '/r[0-9]*.png')]
         if os.path.exists(E + '/' + p)]
for p in saved: shutil.copy(E + '/' + p, bak + '/' + p)


def block_of(k):
    pg, rest = k.split(':', 1)
    b = rest.rsplit('.', 1)[0] if '.' in rest else re.sub(r'\d+$', '', rest)
    return f'{pg}:{b}'


def current_fonts():
    cur = {}
    for f in glob.glob(E + '/c/p*.txt'):
        n = re.findall(r'p(\d+)\.txt', f)[0]
        for line in open(f, encoding='utf-8'):
            if line.startswith('#'):
                parts = line[1:].split(); opts = dict(p.split('=', 1) for p in parts[5:] if '=' in p)
                cur[f'{n}:{parts[0]}'] = opts.get('font', 'body')
    return cur


res = {}
try:
    for f in cands:
        env = dict(os.environ, FONT_OVERRIDE=f, OPT2_LSMIN='-3', PYTHONPATH=ENG + ':' + E)
        subprocess.run([sys.executable, ENG + '/all.py'], env=env, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(['node', ENG + '/raw.js'], env=env, check=True)
        subprocess.run([sys.executable, ENG + '/opt2.py'], env=env, check=True, stdout=subprocess.DEVNULL)
        P = json.load(open(E + '/place.json')); meta = json.load(open(E + '/meta.json'))
        for k, v in P.items():
            if meta.get(k, {}).get('kind') in ('n', 'j'):
                res.setdefault(block_of(k), {}).setdefault(f, []).append(v['sc'])
        print(f'  {f:11s} median line score {np.median([v["sc"] for k, v in P.items()]):.3f}', flush=True)
finally:
    for p in saved: shutil.copy(bak + '/' + p, E + '/' + p)
    shutil.rmtree(bak, ignore_errors=True)

cur = current_fonts()
MARGIN = float(os.environ.get('FONTFIT_MARGIN', 0.02))
table = {}
print('\nblock        lines  ' + ' '.join(f'{c[:9]:>9s}' for c in cands) + '   best      (now)')
for b in sorted(res, key=lambda s: (int(s.split(':')[0]), s)):
    sc = {f: float(np.median(v)) for f, v in res[b].items()}
    best = max(sc, key=sc.get); n = len(next(iter(res[b].values())))
    now = cur.get(b, '?'); nowf = 'batang' if now == 'body' else now
    if nowf in sc and sc[best] - sc[nowf] < MARGIN: best = nowf          # not clearly better: keep
    table[b] = dict(scores=sc, best=best, lines=n, now=cur.get(b, '?'))
    mark = '' if cur.get(b) in (best, None) or (cur.get(b) == 'body' and best == 'batang') else '  <-'
    print(f'{b:12s} {n:5d}  ' + ' '.join(f'{sc.get(c, 0):9.3f}' for c in cands) + f'   {best:9s} ({cur.get(b, "?")}){mark}')
allsc = {f: float(np.median([s for b in res for s in res[b].get(f, [])])) for f in cands}
print('\noverall:', ', '.join(f'{f} {v:.3f}' for f, v in sorted(allsc.items(), key=lambda q: -q[1])))
json.dump(dict(blocks=table, overall=allsc), open(E + '/fontfit.json', 'w'), ensure_ascii=False, indent=1)
