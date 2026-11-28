"""examkit web UI.   usage: ek ui [work_root] [--port 8765] [--host 127.0.0.1]

Serves examkit/ui/ and a small JSON API over the exam folders inside work_root
(each sub-folder with a config.json is an exam).  Standard library only.
Pipeline steps run as background jobs (the normal `ek` commands) with live logs.
"""
import json, os, re, sys, glob, time, threading, subprocess, mimetypes, shutil, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ENG = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(ENG)
sys.path.insert(0, ENG)
from geom import ek_cmd
UI = os.path.join(KIT, 'ui')
args = sys.argv[1:]
PORT = int(args[args.index('--port') + 1]) if '--port' in args else 8765
HOST = args[args.index('--host') + 1] if '--host' in args else '127.0.0.1'
pos = [a for i, a in enumerate(args) if not a.startswith('--') and (i == 0 or not args[i - 1].startswith('--'))]
ROOT = os.path.abspath(pos[0] if pos else os.environ.get('EXAMKIT_WORK', os.path.join(os.getcwd(), 'WORK')))
os.makedirs(ROOT, exist_ok=True)
PLACEHOLDER = ('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="560" viewBox="0 0 400 560"><rect width="400" height="560" fill="#eef0f4"/>'
               '<text x="200" y="290" font-size="22" text-anchor="middle" fill="#8a93a5" font-family="sans-serif">준비 중…</text></svg>').encode()
STEPS = {'rewarp', 'warp', 'dewarp', 'layout', 'ocr', 'quick', 'build', 'qa', 'auto', 'check', 'fontfit', 'grid'}
JOBS = {}; JLOCK = threading.Lock()
NAME_RE = re.compile(r'^[\w가-힣][\w가-힣 .()\-]{0,60}$')


# ------------------------------------------------------------------ helpers
def exam_dir(name):
    if not NAME_RE.match(name or ''): raise ValueError('bad exam name')
    d = os.path.join(ROOT, name)
    if not os.path.isfile(os.path.join(d, 'config.json')): raise FileNotFoundError(name)
    return d


def safe_path(d, rel):
    p = os.path.realpath(os.path.join(d, rel))
    if not p.startswith(os.path.realpath(d) + os.sep): raise PermissionError(rel)
    return p


def pages(d):
    return sorted(int(m.group(1)) for p in glob.glob(d + '/scan/w*.png') for m in [re.fullmatch(r'w(\d+)\.png', os.path.basename(p))] if m)


def src_files(d):
    return sorted(os.path.basename(p) for p in glob.glob(d + '/src/*') if os.path.isfile(p))


def qa_head(d):
    p = d + '/qa_report.txt'
    return open(p, encoding='utf-8').readline().strip() if os.path.exists(p) else ''


def exam_info(name):
    d = exam_dir(name); cfg = json.load(open(d + '/config.json', encoding='utf-8'))
    pdfs = sorted(glob.glob(d + '/out/*.pdf'), key=os.path.getmtime)
    txt = ''.join(open(p, encoding='utf-8').read() for p in glob.glob(d + '/c/p*.txt'))
    running = [j for j in JOBS.values() if j['exam'] == name and j['code'] is None]
    return dict(name=name, title=cfg.get('title', ''), profile=cfg.get('profile', 'cnu-b4'), src=src_files(d),
                pages=pages(d), pyfiles=sorted(int(m.group(1)) for p in glob.glob(d + '/p[0-9]*.py') for m in [re.fullmatch(r'p(\d+)\.py', os.path.basename(p))] if m),
                pdf=os.path.relpath(pdfs[-1], d) if pdfs else None, qa=qa_head(d),
                todo=dict(ocr=len(re.findall(r'^#.*\bocr=1\b', txt, re.M)), rows=txt.count('«row'), ocrfail=txt.count('«OCR'),
                          pts=txt.count('[?점]')),
                answerpage=any(re.search(r'answer_(key|page)', open(p, encoding='utf-8').read()) for p in glob.glob(d + '/p[0-9]*.py') if re.fullmatch(r'p\d+\.py', os.path.basename(p))),
                rendered=sorted(int(re.findall(r'\d+', os.path.basename(p))[0]) for p in glob.glob(d + '/m[0-9]*.png')),
                dewarped=bool(glob.glob(d + '/scan/w*_raw.png')) or json.load(open(d + '/geom.json')).get('anchor') == 'scan' if os.path.exists(d + '/geom.json') else bool(glob.glob(d + '/scan/w*_raw.png')),
                running=[j['id'] for j in running], mtime=os.path.getmtime(d + '/config.json'))


def profiles():
    out = []
    for f in sorted(glob.glob(KIT + '/profiles/*.json')):
        j = json.load(open(f, encoding='utf-8')); out.append(dict(name=os.path.basename(f)[:-5], desc=j.get('desc', '')))
    return out


def geom_of(d):
    r = subprocess.run([sys.executable, ENG + '/geom.py'], env=dict(os.environ, EXAM=d), capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else {}


def parse_blocks(path):
    blocks = []; cur = None
    if not os.path.exists(path): return blocks
    for i, line in enumerate(open(path, encoding='utf-8').read().split('\n')):
        if line.startswith('#'):
            p = line[1:].split()
            try: box = [int(v) for v in p[1:5]]
            except Exception: continue
            opts = dict(q.split('=', 1) for q in p[5:] if '=' in q)
            cur = dict(name=p[0], box=box, opts=opts, line=i, n=0, ocr=opts.get('ocr') == '1', todo=0); blocks.append(cur)
        elif cur is not None and line.strip() and not line.startswith('%'):
            cur['n'] += 1; cur['todo'] += ('«row' in line) + ('«OCR' in line) + ('[?점]' in line)
    return blocks


def image(d, kind, n, w):
    """kinds: scan (grey), scanc (colour), render (rendered page mapped to scan coords), raw (straight
    from disk: m{n}.png), dbg, src:<file>, qa_lines, sheet:<file>, out:<file>"""
    import cv2, numpy as np
    if kind == 'scan': p = f'{d}/scan/w{n}.png'
    elif kind == 'scanc': p = f'{d}/scan/wc{n}.png'
    elif kind == 'dbg': p = f'{d}/scan/dbg{n}.jpg'
    elif kind in ('render', 'raw'): p = f'{d}/m{n}.png'
    elif kind == 'qa_lines': p = f'{d}/qa_lines.png'
    elif kind.startswith('src:'): p = safe_path(d, 'src/' + kind[4:])
    elif kind == 'srcpage': p = safe_path(d, next(x['path'] for x in sources(d) if x['n'] == n))
    elif kind.startswith('out:'): p = safe_path(d, 'out/' + kind[4:])
    elif kind.startswith('sheet:'): p = safe_path(d, kind[6:])
    else: raise ValueError(kind)
    if not os.path.exists(p): raise FileNotFoundError(p)
    img = cv2.imread(p, cv2.IMREAD_COLOR)
    if img is None: raise FileNotFoundError(p)
    if kind == 'render':
        g = geom_of(d); K = g.get('K', 1); Y0 = g.get('SF', [0, 0])[1]; PW = g.get('PW', 1980)
        sc = cv2.imread(f'{d}/scan/w{n}.png', 0); SH = sc.shape[0] if sc is not None else g.get('SH', 2800)
        img = cv2.resize(img, (PW, g.get('PH', img.shape[0])))
        img = cv2.warpAffine(img, np.float32([[1, 0, 0], [0, 1 / K, Y0 - Y0 / K]]), (PW, SH), borderValue=(255, 255, 255))
    if w and img.shape[1] > w:
        img = cv2.resize(img, (w, int(img.shape[0] * w / img.shape[1])), interpolation=cv2.INTER_AREA)
    ok, enc = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 86])
    return enc.tobytes()


def run_job(name, step, extra):
    d = exam_dir(name)
    if step not in STEPS: raise ValueError(step)
    jid = f'{int(time.time() * 1000):x}'
    log = d + f'/.ui_job_{jid}.log'
    cmd = ek_cmd(step, d, *[str(a) for a in extra if re.fullmatch(r'[\w.,\-가-힣]+', str(a))])
    if step == 'rewarp':                                   # one page: straighten again (+ dewarp unless flat scan)
        n = str(int(extra[0])); k_, d_ = ek_cmd()[-1].replace(os.sep, '/'), d.replace(os.sep, '/')
        dw = '' if geom_of(d).get('anchor') == 'scan' else f' && "{k_}" dewarp "{d_}" {n}'
        cmd = [ek_cmd()[0] if os.name == 'nt' else 'bash', '-c', f'"{k_}" warp "{d_}" {n}{dw}']
    f = open(log, 'w')
    proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=d)
    job = dict(id=jid, exam=name, step=step, cmd=' '.join(os.path.basename(c) if c.endswith('ek') else c for c in cmd if not c.lower().endswith(('bash', 'bash.exe'))),
               log=log, start=time.time(), end=None, code=None, proc=proc)
    with JLOCK: JOBS[jid] = job

    def wait():
        job['code'] = proc.wait(); job['end'] = time.time(); f.close()
    threading.Thread(target=wait, daemon=True).start()
    return job


def job_view(j, since=0):
    txt = open(j['log'], encoding='utf-8', errors='replace').read() if os.path.exists(j['log']) else ''
    return dict(id=j['id'], exam=j['exam'], step=j['step'], cmd=j['cmd'], start=j['start'], end=j['end'], code=j['code'],
                running=j['code'] is None, log=txt[since:], size=len(txt))


def sources(d):
    """page order exactly like warp.sources(): images + every page of each PDF (rendered by warp)"""
    out = []
    for p in sorted(glob.glob(d + '/src/*')):
        ext = p.lower().rsplit('.', 1)[-1]
        if ext == 'pdf':
            stem = os.path.basename(p)[:-4]
            pages_ = sorted(glob.glob(f'{d}/src/.pdf/{stem}-*.png'), key=lambda q: int(q.rsplit('-', 1)[1][:-4]))
            out += pages_ or [p]
        elif ext in ('jpg', 'jpeg', 'png', 'webp', 'tif', 'tiff', 'bmp'): out.append(p)
    res = []
    for i, p in enumerate(out, 1):
        w = h = None
        try:
            from PIL import Image
            with Image.open(p) as im:
                w, h = im.size
                if (im.getexif() or {}).get(274) in (5, 6, 7, 8): w, h = h, w      # EXIF rotation (cv2 applies it)
        except Exception: pass
        res.append(dict(n=i, path=os.path.relpath(p, d), w=w, h=h, pdf=p.lower().endswith('.pdf')))
    return res


def insert_code(d, n, kind, box):
    """drawing tools: mask / rect -> p{n}.py (before place_all), block -> c/p{n}.txt with detected rows"""
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    if x1 - x0 < 8 or y1 - y0 < 8: raise ValueError('너무 작은 영역')
    if kind in ('mask', 'rect'):
        p = d + f'/p{n}.py'
        if not os.path.exists(p): raise FileNotFoundError(f'p{n}.py (레이아웃 단계 먼저)')
        L = open(p, encoding='utf-8').read().split('\n')
        line = f'    s += mask({n}, {x0}, {y0}, {x1}, {y1})' if kind == 'mask' else f'    s += rect({x0}, {y0}, {x1}, {y1}, 2.5)'
        k = next((i for i, l in enumerate(L) if 'place_all(' in l), None)
        if k is None: raise ValueError('p.py에 place_all 줄이 없음')
        shutil.copy(p, p + '.bak'); L.insert(k, line); open(p, 'w', encoding='utf-8').write('\n'.join(L))
        return line.strip()
    if kind == 'block':
        code = ('import json,sys;from rowdet import rows;'
                f'print(json.dumps([[int(r["y"]),r["l"],r["r"]] for r in rows({n},{x0},{x1},{y0},{y1})]))')
        r = subprocess.run([sys.executable, '-c', code], env=dict(os.environ, EXAM=d, PYTHONPATH=ENG), capture_output=True, text=True)
        rs = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
        p = d + f'/c/p{n}.txt'; os.makedirs(d + '/c', exist_ok=True)
        old = open(p, encoding='utf-8').read() if os.path.exists(p) else ''
        names = set(re.findall(r'^#(\S+)', old, re.M)); k = 1
        while f'B{k}' in names: k += 1
        head = f'#B{k} {x0} {x1} {y0} {y1}'
        body = [f'«row {i} y={y}»' for i, (y, l, r_) in enumerate(rs)] or ['«row 0 y=%d»' % ((y0 + y1) // 2)]
        if os.path.exists(p): shutil.copy(p, p + '.bak')
        open(p, 'w', encoding='utf-8').write(old.rstrip('\n') + ('\n' if old else '') + '\n'.join([head] + body) + '\n')
        return f'{head}  ({len(rs)}줄 감지)'
    raise ValueError(kind)


# ------------------------------------------------------------------ HTTP
class H(BaseHTTPRequestHandler):
    server_version = 'examkit-ui'

    def log_message(self, *a): pass

    def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def json_body(self):
        b = self.body(); return json.loads(b) if b else {}

    def route(self, method):
        u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        parts = [urllib.parse.unquote(p) for p in u.path.strip('/').split('/') if p]
        try:
            return self.dispatch(method, parts, q)
        except FileNotFoundError as e: self.send(404, dict(error=f'없음: {e}'))
        except (ValueError, PermissionError, KeyError) as e: self.send(400, dict(error=str(e)))
        except Exception as e:  # pragma: no cover
            import traceback; traceback.print_exc(); self.send(500, dict(error=repr(e)))

    def do_GET(self): self.route('GET')
    def do_POST(self): self.route('POST')
    def do_PUT(self): self.route('PUT')
    def do_DELETE(self): self.route('DELETE')

    def static(self, rel):
        p = os.path.realpath(os.path.join(UI, rel or 'index.html'))
        if not p.startswith(os.path.realpath(UI)) or not os.path.isfile(p): raise FileNotFoundError(rel)
        self.send(200, open(p, 'rb').read(), (mimetypes.guess_type(p)[0] or 'application/octet-stream') + ('; charset=utf-8' if p.endswith(('.html', '.js', '.css')) else ''))

    def dispatch(self, m, P, q):
        if not P or P[0] != 'api':
            if P[:1] == ['vendor']:                                   # fonts for the UI
                p = os.path.realpath(os.path.join(KIT, *P))
                if not p.startswith(os.path.realpath(KIT + '/vendor')) or not os.path.isfile(p): raise FileNotFoundError('/'.join(P))
                return self.send(200, open(p, 'rb').read(), mimetypes.guess_type(p)[0] or 'application/octet-stream', {'Cache-Control': 'max-age=86400'})
            return self.static('/'.join(P))
        P = P[1:]
        if P == ['profiles']: return self.send(200, profiles())
        if P == ['jobs']: return self.send(200, [job_view(j, 10 ** 9) for j in sorted(JOBS.values(), key=lambda j: -j['start'])][:30])
        if len(P) == 2 and P[0] == 'jobs': return self.send(200, job_view(JOBS[P[1]], int(q.get('since', 0))))
        if P == ['exams'] and m == 'GET':
            out = []
            for c in sorted(glob.glob(ROOT + '/*/config.json'), key=os.path.getmtime, reverse=True):
                try: out.append(exam_info(os.path.basename(os.path.dirname(c))))
                except Exception: pass
            return self.send(200, dict(root=ROOT, exams=out))
        if P == ['exams'] and m == 'POST':
            j = self.json_body(); name = j.get('name', '').strip()
            if not NAME_RE.match(name): raise ValueError('이름은 한글/영문/숫자/-/_/공백, 60자 이내')
            d = os.path.join(ROOT, name)
            if os.path.exists(d + '/config.json'): raise ValueError('이미 있는 이름')
            r = subprocess.run(ek_cmd('new', d, j.get('profile') or 'a4-2col'), capture_output=True, text=True)
            if r.returncode: raise ValueError(r.stdout + r.stderr)
            if j.get('title'):
                c = json.load(open(d + '/config.json', encoding='utf-8')); c['title'] = j['title']
                json.dump(c, open(d + '/config.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            return self.send(200, exam_info(name))
        if not P or P[0] != 'exams' or len(P) < 2: raise FileNotFoundError('/'.join(P))
        name = P[1]; d = exam_dir(name); R = P[2:]
        if not R: return self.send(200, exam_info(name))
        k = R[0]
        if k == 'upload' and m == 'POST':
            fn = os.path.basename(urllib.parse.unquote(self.headers.get('X-Filename', '')))
            if not re.fullmatch(r'[\w가-힣 .()\-]+\.(jpe?g|png|webp|tiff?|bmp|pdf)', fn, re.I): raise ValueError('지원 형식: jpg png webp tif bmp pdf')
            os.makedirs(d + '/src', exist_ok=True)
            open(d + '/src/' + fn, 'wb').write(self.body()); return self.send(200, dict(ok=True, src=src_files(d)))
        if k == 'src' and m == 'DELETE':
            p = safe_path(d, 'src/' + R[1]); os.remove(p); return self.send(200, dict(ok=True, src=src_files(d)))
        if k == 'run' and m == 'POST':
            j = self.json_body(); job = run_job(name, j.get('step'), j.get('args', []))
            return self.send(200, job_view(job))
        if k == 'img':
            try: return self.send(200, image(d, q.get('kind', 'scan'), int(q.get('n', 1)), int(q.get('w', 0) or 0)), 'image/jpeg')
            except FileNotFoundError:          # being rewritten by a running job, or not made yet: placeholder, not an error
                return self.send(200, PLACEHOLDER, 'image/svg+xml', {'X-Missing': '1'})
        if k == 'file':
            p = safe_path(d, q['path'])
            if not re.search(r'\.(pdf|jpe?g|png|txt|json)$', p, re.I): raise PermissionError(q['path'])
            ct = mimetypes.guess_type(p)[0] or 'application/octet-stream'
            dl = {'Content-Disposition': "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(p))} if q.get('dl') else {}
            return self.send(200, open(p, 'rb').read(), ct, dl)
        if k == 'geom': return self.send(200, geom_of(d))
        if k == 'sources': return self.send(200, sources(d))
        if k == 'corners':
            p = d + '/corners.json'
            if m == 'GET': return self.send(200, json.load(open(p)) if os.path.exists(p) else {})
            if m == 'PUT':
                j = self.json_body(); c = json.load(open(p)) if os.path.exists(p) else {}
                pts = j.get('pts')
                if pts is None: c.pop(str(int(j['n'])), None)
                else:
                    if len(pts) != 4 or not all(len(q) == 2 for q in pts): raise ValueError('모서리 4개 필요')
                    c[str(int(j['n']))] = [[round(float(a)), round(float(b))] for a, b in pts]
                json.dump(c, open(p, 'w')); return self.send(200, c)
        if k == 'answerpage' and m == 'POST':                          # add / park the answer-key page
            pys = [int(mm.group(1)) for p in glob.glob(d + '/p[0-9]*.py') for mm in [re.fullmatch(r'p(\d+)\.py', os.path.basename(p))] if mm]
            ans = [n for n in pys if re.search(r'answer_(key|page)', open(f'{d}/p{n}.py', encoding='utf-8').read())]
            if self.json_body().get('on', True):
                if ans: return self.send(200, dict(ok=True, page=ans[0], msg='이미 있음'))
                n = max(pages(d) + pys + [0]) + 1
                open(f'{d}/p{n}.py', 'w', encoding='utf-8').write('from answers import answer_key\ndef page(): return answer_key()\n')
                return self.send(200, dict(ok=True, page=n, msg=f'p{n}.py 정답 쪽 추가'))
            for n in ans: os.replace(f'{d}/p{n}.py', f'{d}/p{n}.py.off')       # parked, not deleted
            return self.send(200, dict(ok=True, page=None, msg='정답 쪽 빼기 (p.py.off 로 보관)'))
        if k == 'insert' and m == 'POST':
            j = self.json_body(); msg = insert_code(d, int(j['n']), j['kind'], j['box'])
            return self.send(200, dict(ok=True, msg=msg))
        if k in ('text', 'page') and len(R) == 2:
            n = int(R[1]); p = d + (f'/c/p{n}.txt' if k == 'text' else f'/p{n}.py')
            if m == 'GET':
                return self.send(200, dict(n=n, text=open(p, encoding='utf-8').read() if os.path.exists(p) else '',
                                           blocks=parse_blocks(d + f'/c/p{n}.txt') if k == 'text' else []))
            if m == 'PUT':
                os.makedirs(os.path.dirname(p), exist_ok=True)
                t = self.json_body()['text']
                if os.path.exists(p): shutil.copy(p, p + '.bak')
                open(p, 'w', encoding='utf-8').write(t)
                return self.send(200, dict(ok=True, blocks=parse_blocks(d + f'/c/p{n}.txt') if k == 'text' else []))
        if k == 'review' and m == 'POST':                              # mark an OCR block as reviewed
            j = self.json_body(); n = int(j['n']); p = d + f'/c/p{n}.txt'
            L = open(p, encoding='utf-8').read().split('\n'); hit = 0
            for i, l in enumerate(L):
                if l.startswith('#') and l[1:].split()[:1] == [j['block']]:
                    L[i] = re.sub(r'\s+ocr=1\b', '', l); hit += 1
            if not hit: raise ValueError('블록 없음')
            open(p, 'w', encoding='utf-8').write('\n'.join(L))
            return self.send(200, dict(ok=True, blocks=parse_blocks(p), text='\n'.join(L)))
        if k == 'config':
            p = d + '/config.json'
            if m == 'GET': return self.send(200, json.load(open(p, encoding='utf-8')))
            if m == 'PUT':
                c = self.json_body()
                if not isinstance(c, dict): raise ValueError('JSON 객체가 아님')
                json.dump(c, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); return self.send(200, dict(ok=True))
        if k == 'qa':
            p = d + '/qa_report.txt'
            lines = open(p, encoding='utf-8').read().strip().split('\n') if os.path.exists(p) else []
            return self.send(200, dict(head=lines[0] if lines else '', items=[dict(level=l.split()[0], text=l.split(None, 1)[1] if ' ' in l else '')
                                                                               for l in lines[1:] if l.strip()],
                                        lines=os.path.exists(d + '/qa_lines.png'),
                                        sheets=sorted(os.path.basename(p) for p in glob.glob(d + '/sheet*.png')),
                                        fontfit=json.load(open(d + '/fontfit.json', encoding='utf-8')) if os.path.exists(d + '/fontfit.json') else None))
        if k == 'outputs':
            return self.send(200, dict(pdf=[os.path.relpath(p, d) for p in sorted(glob.glob(d + '/out/*.pdf'))],
                                        jpg=[os.path.basename(p) for p in sorted(glob.glob(d + '/out/*.jpg'), key=lambda s: [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', s)])]))
        raise FileNotFoundError('/'.join(P))


if __name__ == '__main__':
    srv = ThreadingHTTPServer((HOST, PORT), H)
    print(f'examkit UI: http://{HOST}:{PORT}/   (work root {ROOT})', flush=True)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
