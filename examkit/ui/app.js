'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const api = async (path, opt = {}) => {
  const r = await fetch('/api/' + path, opt);
  const ct = r.headers.get('content-type') || '';
  const body = ct.includes('json') ? await r.json() : await r.text();
  if (!r.ok) throw new Error((body && body.error) || r.statusText);
  return body;
};
const J = (m, o) => ({ method: m, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(o) });
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

const S = { exams: [], cur: null, info: null, tab: 'src', page: 1, view: 'scan', zoom: 'fit', file: 'text', blocks: [],
  geom: null, dirty: false, sel: null, job: null, bust: Date.now(), profiles: [], tool: 'view', pyText: '', sources: [], outSel: 0 };
const STEPS = [
  { step: 'warp', label: '펴기', done: (i) => i.pages.length > 0 },
  { step: 'dewarp', label: '물결 보정', done: (i) => i.dewarped },
  { step: 'layout', label: '레이아웃', done: (i) => i.pyfiles.length > 0 },
  { step: 'ocr', label: 'OCR 초안', done: (i) => i.pyfiles.length > 0 && !i.todo.rows },
  { step: 'quick', label: '미리보기', done: (i) => i.rendered.length > 0 },
  { step: 'build', label: '빌드·QA', done: (i) => !!i.pdf && i.qa.startsWith('QA PASS') },
];

function toast(msg, bad) {
  const t = $('#toast'); t.textContent = msg; t.className = 'toast on' + (bad ? ' bad' : '');
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.className = 'toast'), bad ? 5200 : 2600);
}
const img = (kind, n, w) => `/api/exams/${encodeURIComponent(S.cur)}/img?kind=${encodeURIComponent(kind)}&n=${n}&w=${w}&t=${S.bust}`;
const fileUrl = (p, dl) => `/api/exams/${encodeURIComponent(S.cur)}/file?path=${encodeURIComponent(p)}${dl ? '&dl=1' : ''}&t=${S.bust}`;

/* ---------------------------------------------------------------- exams */
async function loadExams(select) {
  const r = await api('exams'); S.exams = r.exams;
  $('#rootInfo').textContent = '작업 폴더: ' + r.root;
  if (select) S.cur = select;
  if (!S.cur && S.exams.length) S.cur = localStorage.getItem('ek.cur') || S.exams[0].name;
  if (S.cur && !S.exams.find((e) => e.name === S.cur)) S.cur = S.exams[0]?.name || null;
  renderExamList();
  $('#emptyState').classList.toggle('on', !S.cur);
  if (S.cur) await selectExam(S.cur, true);
}
function statusChips(e) {
  const c = [];
  if (e.qa) c.push(e.qa.startsWith('QA PASS') ? '<span class="chip ok">QA 통과</span>' : '<span class="chip bad">QA 실패</span>');
  if (e.todo.ocr) c.push(`<span class="chip warn">OCR 검수 ${e.todo.ocr}</span>`);
  if (e.todo.rows + e.todo.ocrfail) c.push(`<span class="chip warn">미입력 ${e.todo.rows + e.todo.ocrfail}</span>`);
  if (e.pdf) c.push('<span class="chip acc">PDF</span>');
  if (e.running.length) c.push('<span class="chip acc">작업 중…</span>');
  return c.join('');
}
function renderExamList() {
  $('#examList').innerHTML = S.exams.map((e) => `
    <li data-n="${esc(e.name)}" class="${e.name === S.cur ? 'on' : ''}">
      <div class="nm" title="${esc(e.title)}">${esc(e.title || e.name)}</div><div class="fd">${esc(e.name)}</div>
      <div class="meta"><span class="chip">${esc(e.profile)}</span><span class="chip">${e.pages.length || e.src.length}쪽</span>${statusChips(e)}</div>
    </li>`).join('') || '<li class="muted" style="cursor:default">아직 시험이 없습니다</li>';
  $$('#examList li[data-n]').forEach((li) => (li.onclick = () => selectExam(li.dataset.n)));
}
async function selectExam(name, keepPage) {
  if (S.dirty && !confirm('저장하지 않은 편집이 있습니다. 버리고 이동할까요?')) return;
  S.dirty = false; S.cur = name; localStorage.setItem('ek.cur', name);
  S.info = await api('exams/' + encodeURIComponent(name));
  S.geom = await api(`exams/${encodeURIComponent(name)}/geom`).catch(() => null);
  S.sources = await api(`exams/${encodeURIComponent(name)}/sources`).catch(() => []);
  if (!keepPage || !S.info.pages.includes(S.page)) S.page = S.info.pages[0] || S.info.pyfiles[0] || 1;
  $('#emptyState').classList.remove('on');
  renderExamList(); renderHead(); renderPipeline(); await renderTab();
}
function renderHead() {
  const i = S.info; if (!i) return;
  const p = S.profiles.find((x) => x.name === i.profile);
  $('#examHead').innerHTML = `<span class="t">${esc(i.title || i.name)}</span>
    <span class="chip" title="${esc(p?.desc || '')}">${esc(i.profile)}</span>${statusChips(i)}`;
  const ocr = i.todo.ocr + i.todo.rows + i.todo.ocrfail;
  $('[data-tab=edit]').innerHTML = '편집' + (ocr ? `<span class="badge">${ocr}</span>` : '');
}
function renderPipeline() {
  const i = S.info; const run = S.job && S.job.running ? S.job.step : null;
  $('#pipeline').innerHTML = STEPS.map((s, k) => `${k ? '<span class="sep"></span>' : ''}
    <button class="step ${i && s.done(i) ? 'done' : ''} ${run === s.step ? 'run' : ''}" data-step="${s.step}" ${!i || run ? 'disabled' : ''}
      title="ek ${s.step}"><span class="n">${i && s.done(i) && run !== s.step ? '✓' : k + 1}</span><span class="lbl">${s.label}</span></button>`).join('')
    + `<button class="step auto ${run === 'auto' ? 'run' : ''}" data-step="auto" ${!i || run ? 'disabled' : ''} title="ek auto: 필요한 단계를 순서대로">★ 자동</button>`;
  $$('#pipeline .step').forEach((b) => (b.onclick = () => runStep(b.dataset.step)));
}

/* ---------------------------------------------------------------- jobs */
async function runStep(step, args = []) {
  if (!S.cur) return;
  if (S.dirty) await save();
  if (step === 'layout' && S.info.pyfiles.length && !confirm('이미 있는 쪽은 건너뜁니다. (전부 다시 만들려면 터미널에서 ek layout --force)\n계속할까요?')) return;
  try {
    const j = await api(`exams/${encodeURIComponent(S.cur)}/run`, J('POST', { step, args }));
    S.job = j; showLog(j, true); renderPipeline(); poll(j.id, 0);
  } catch (e) { toast(e.message, true); }
}
async function poll(id, since) {
  let j;
  try { j = await api(`jobs/${id}?since=${since}`); } catch (e) { return; }
  const body = $('#logBody'); if (since === 0) body.textContent = '';
  body.textContent += j.log; body.scrollTop = body.scrollHeight;
  S.job = j; showLog(j);
  if (j.running) return setTimeout(() => poll(id, j.size), 700);
  renderPipeline();
  const ok = j.code === 0;
  const msg = { 0: '완료', 2: '검수가 필요합니다 (편집 탭)', 1: '실패 — 기록을 확인하세요', 3: '일부 쪽 펴기 실패 — 모서리 지정 필요' }[j.code] ?? `종료 코드 ${j.code}`;
  toast(`${stepLabel(j.step)}: ${msg}`, !ok && j.code !== 2);
  S.bust = Date.now();
  await loadExams(S.cur);
}
const stepLabel = (s) => (STEPS.find((x) => x.step === s) || { label: { auto: '자동', rewarp: '다시 펴기', qa: 'QA', check: '대조 시트', fontfit: '글꼴 맞추기' }[s] || s }).label;
function showLog(j, open) {
  $('#logDot').className = 'dot ' + (j.running ? 'run' : j.code === 0 ? 'ok' : j.code === 2 ? 'run' : 'bad');
  $('#logTitle').textContent = `${stepLabel(j.step)} ${j.running ? '진행 중…' : j.code === 0 ? '완료' : '종료 (' + j.code + ')'}`;
  const sec = ((j.end || Date.now() / 1000) - j.start).toFixed(0);
  $('#logMeta').textContent = `${j.exam} · ${sec}초 · ${j.cmd}`;
  if (open) setLog(true);
}

/* ---------------------------------------------------------------- tabs */
async function renderTab() {
  $$('#tabs button').forEach((b) => b.classList.toggle('on', b.dataset.tab === S.tab));
  $$('.panel').forEach((p) => p.classList.toggle('on', p.id === 'tab-' + S.tab));
  if (!S.cur) return;
  if (S.tab === 'src') renderSrc();
  if (S.tab === 'edit') await renderEdit();
  if (S.tab === 'qa') await renderQA();
  if (S.tab === 'out') await renderOut();
  if (S.tab === 'cfg') await renderCfg();
}
$$('#tabs button').forEach((b) => (b.onclick = () => { S.tab = b.dataset.tab; localStorage.setItem('ek.tab', S.tab); renderTab(); }));

/* source */
function renderSrc() {
  const i = S.info;
  $('#srcCount').textContent = i.src.length ? `${i.src.length}개` : '';
  $('#srcThumbs').innerHTML = i.src.map((f) => `<div class="thumb click" data-full="${esc(img('src:' + f, 1, 1600))}">
      <img loading="lazy" src="${esc(f.toLowerCase().endsWith('.pdf') ? '' : img('src:' + f, 1, 360))}" alt="">
      <div class="cap"><span title="${esc(f)}">${esc(f)}</span></div><button class="x" data-f="${esc(f)}" title="삭제">×</button></div>`).join('')
    || '<div class="muted">아직 올린 파일이 없습니다.</div>';
  $$('#srcThumbs img').forEach((im) => { if (!im.getAttribute('src')) { im.replaceWith(Object.assign(document.createElement('div'), { className: 'pdfph', innerHTML: '<div style="aspect-ratio:.72;display:grid;place-items:center;font-weight:800;color:var(--muted)">PDF</div>' })); } });
  $('#scanCount').textContent = i.pages.length ? `${i.pages.length}쪽` : '';
  const ar = S.geom ? `${S.geom.PW}/${S.geom.SH}` : '.707';
  const srcN = S.sources.length ? S.sources.map((s) => s.n) : i.pages;
  const tried = i.pages.length > 0;
  $('#scanThumbs').innerHTML = srcN.map((n) => i.pages.includes(n)
    ? `<div class="thumb click page" style="--ar:${ar}" data-full="${esc(img('scanc', n, 1600))}">
      <img loading="lazy" src="${esc(img('scanc', n, 360))}" alt=""><div class="cap"><span>${n}쪽</span><span class="acts"><a class="link small" data-corner="${n}">모서리</a><a class="link small" data-edit="${n}">편집 →</a></span></div></div>`
    : `<div class="thumb"><div class="fail">${tried ? n + '쪽 펴기 실패<br><span class="small">모서리를 직접 찍어 주세요</span>' : n + '쪽<br><span class="small muted">아직 펴지 않음</span>'}</div>
      <div class="cap"><span>${n}쪽</span><a class="link small" data-corner="${n}">모서리 지정</a></div></div>`).join('')
    || '<div class="muted">사진을 올리고 ① 펴기를 실행하면 여기에 나타납니다.</div>';
  $$('[data-corner]').forEach((a) => (a.onclick = (e) => { e.stopPropagation(); openCorners(+a.dataset.corner); }));
  $$('.thumb .x').forEach((b) => (b.onclick = async (e) => {
    e.stopPropagation(); if (!confirm(b.dataset.f + ' 을(를) 지울까요?')) return;
    await api(`exams/${encodeURIComponent(S.cur)}/src/${encodeURIComponent(b.dataset.f)}`, { method: 'DELETE' }); await loadExams(S.cur);
  }));
  $$('[data-edit]').forEach((a) => (a.onclick = (e) => { e.stopPropagation(); S.page = +a.dataset.edit; S.tab = 'edit'; renderTab(); }));
  $$('.thumb.click').forEach((t) => (t.onclick = () => lightbox(t.dataset.full)));
}
function lightbox(src) {
  const d = Object.assign(document.createElement('div'), { className: 'lightbox' });
  d.innerHTML = `<img src="${esc(src)}" alt="">`; d.onclick = () => d.remove(); document.body.append(d);
}
async function upload(files) {
  if (!S.cur) return toast('먼저 시험을 만들거나 고르세요', true);
  let n = 0;
  for (const f of files) {
    try {
      await fetch(`/api/exams/${encodeURIComponent(S.cur)}/upload`, { method: 'POST', headers: { 'X-Filename': encodeURIComponent(f.name) }, body: f })
        .then(async (r) => { if (!r.ok) throw new Error((await r.json()).error); });
      n++;
    } catch (e) { toast(`${f.name}: ${e.message}`, true); }
  }
  if (n) toast(`${n}개 파일을 올렸습니다`);
  S.bust = Date.now(); await loadExams(S.cur);
}
const drop = $('#dropSrc');
['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('hot'); }));
['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('hot'); }));
drop.addEventListener('drop', (e) => upload([...e.dataTransfer.files]));
$('#fileSrc').onchange = (e) => upload([...e.target.files]);

/* ---------------------------------------------------------------- edit */
async function renderEdit() {
  const i = S.info; const pages = [...new Set([...i.pages, ...i.pyfiles])].sort((a, b) => a - b);
  const flags = await pageFlags(pages);
  $('#pagePills').innerHTML = pages.map((n) => `<button data-p="${n}" class="${n === S.page ? 'on' : ''} ${flags[n] ? 'flag' : ''}" title="${flags[n] ? '검수할 블록 있음' : ''}">${n}</button>`).join('')
    || '<span class="muted">쪽이 없습니다 — 먼저 펴기/레이아웃</span>';
  $$('#pagePills button').forEach((b) => (b.onclick = async () => {
    if (S.dirty && !confirm('저장하지 않은 편집이 있습니다. 버릴까요?')) return;
    S.dirty = false; S.page = +b.dataset.p; S.sel = null; renderEdit();
  }));
  await loadFile(); drawStage();
}
async function pageFlags(pages) {
  const out = {};
  await Promise.all(pages.map(async (n) => {
    try { const r = await api(`exams/${encodeURIComponent(S.cur)}/text/${n}`); out[n] = r.blocks.some((b) => b.ocr || b.todo); } catch (e) { /* */ }
  }));
  return out;
}
async function loadFile() {
  const r = await api(`exams/${encodeURIComponent(S.cur)}/${S.file}/${S.page}`);
  $('#code').value = r.text; S.dirty = false; setSaved();
  if (S.file === 'text') S.blocks = r.blocks; else S.blocks = (await api(`exams/${encodeURIComponent(S.cur)}/text/${S.page}`)).blocks;
  S.pyText = S.file === 'page' ? r.text : (await api(`exams/${encodeURIComponent(S.cur)}/page/${S.page}`).catch(() => ({ text: '' }))).text;
  renderBlocks();
}
function renderBlocks() {
  $('#blockList').innerHTML = S.blocks.map((b, k) => `<span class="blk ${b.ocr ? 'ocr' : ''} ${S.sel === k ? 'on' : ''}" data-k="${k}" title="${b.box.join(' ')} · ${b.n}줄">
      <b>${esc(b.name)}</b><span class="muted">${b.n}줄</span>${b.opts.font ? `<span class="chip">${esc(b.opts.font)}</span>` : ''}
      ${b.todo ? `<span class="chip warn">미입력 ${b.todo}</span>` : ''}
      ${b.ocr ? `<button class="rv" data-b="${esc(b.name)}" title="원본과 대조했으면 누르세요 (ocr=1 삭제)">검수 완료</button>` : '<span class="ok">✓</span>'}</span>`).join('')
    || '<span class="muted small">블록이 없습니다 (레이아웃 단계에서 만들어집니다)</span>';
  $$('.blk').forEach((el) => (el.onclick = (e) => { if (e.target.classList.contains('rv')) return; selectBlock(+el.dataset.k, true); }));
  $$('.blk .rv').forEach((b) => (b.onclick = async () => {
    if (S.dirty) await save();
    const r = await api(`exams/${encodeURIComponent(S.cur)}/review`, J('POST', { n: S.page, block: b.dataset.b }));
    if (S.file === 'text') $('#code').value = r.text;
    S.blocks = r.blocks; renderBlocks(); drawStage(); toast(`${b.dataset.b} 검수 완료`);
    S.info = await api('exams/' + encodeURIComponent(S.cur)); renderHead(); renderExamList();
  }));
}
function selectBlock(k, scroll) {
  S.sel = k; renderBlocks(); drawStage();
  if (scroll && S.file === 'text') {
    const ta = $('#code'); const lines = ta.value.split('\n'); const ln = S.blocks[k].line;
    const pos = lines.slice(0, ln).join('\n').length + (ln ? 1 : 0);
    ta.focus(); ta.setSelectionRange(pos, pos + lines[ln].length);
    ta.scrollTop = Math.max(0, ln * parseFloat(getComputedStyle(ta).lineHeight) - 60);
  }
  if (scroll) { const r = $('#stage rect.sel'); if (r) r.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
}
function drawStage() {
  const i = S.info; const n = S.page; const st = $('#stage'); const vw = $('#viewer');
  if (!i.pages.includes(n)) { st.style.width = 'auto'; st.innerHTML = '<div class="nodata">이 쪽의 펴진 이미지가 없습니다</div>'; return; }
  const PW = S.geom?.PW || 1980, SH = S.geom?.SH || 2800;
  const split = S.view === 'split';
  document.querySelector('.edit-grid').classList.toggle('wide', split);
  const fitW = (split ? (vw.clientWidth - 38) / 2 : vw.clientWidth - 28);
  const fitH = (vw.clientHeight - 16) * PW / SH;                         // width at which the whole page fits
  const w = Math.max(120, Math.round(S.zoom === 'page' ? Math.min(fitW, fitH) : fitW * (S.zoom === 'fit' ? 1 : +S.zoom)));
  const rendered = i.rendered.includes(n);
  const q = Math.min(2000, Math.round(w * (window.devicePixelRatio || 1)));
  const marks = () => {
    if (!$('#showBlocks').checked) return '';
    let s = '';
    for (const m of S.pyText.matchAll(/mask\(\s*\d+\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/g)) s += `<rect class="mk" x="${m[1]}" y="${m[2]}" width="${m[3] - m[1]}" height="${m[4] - m[2]}"></rect>`;
    for (const m of S.pyText.matchAll(/(?:rect|bogi)\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/g)) s += `<rect class="bx" x="${m[1]}" y="${m[2]}" width="${m[3] - m[1]}" height="${m[4] - m[2]}"></rect>`;
    return s;
  };
  const svg = () => `<svg viewBox="0 0 ${PW} ${SH}" preserveAspectRatio="none">${marks()}${$('#showBlocks').checked ? S.blocks.map((b, k) => {
    const [x0, x1, y0, y1] = b.box;
    return `<rect class="${b.ocr ? 'ocr' : ''} ${S.sel === k ? 'sel' : ''}" data-k="${k}" x="${x0}" y="${y0}" width="${x1 - x0}" height="${y1 - y0}" rx="6"></rect>
      <text class="${b.ocr ? 'ocr' : ''}" x="${x0 + 8}" y="${y0 + 34}">${esc(b.name)}</text>`;
  }).join('') : ''}</svg>`;
  const pg = (kind, label, withSvg, top) => `<div class="pg ${withSvg ? 'left' : ''}" style=""width:${w}px;aspect-ratio:${PW}/${SH}"><span class="lbl">${label}</span>
      <img src="${img(kind, n, q)}" alt="">${top || ''}${withSvg ? svg() : ''}</div>`;
  const norender = '<div class="nodata" style="position:absolute;inset:0;display:grid;place-items:center;color:#556">미리보기를 아직 만들지 않았습니다</div>';
  if (S.view === 'scan') st.innerHTML = pg('scanc', '원본', true);
  else if (S.view === 'render') st.innerHTML = rendered ? pg('render', '결과', true) : pg('scanc', '원본 (결과 없음)', true, norender);
  else if (S.view === 'overlay') st.innerHTML = pg('scanc', '겹쳐보기', true, rendered ? `<img class="top" src="${img('render', n, q)}" style="opacity:${$('#opacity').value / 100}" alt="">` : norender);
  else st.innerHTML = `<div class="split">${pg('scanc', '원본', true)}${rendered ? pg('render', '결과', false) : pg('scanc', '결과 없음', false, norender)}</div>`;
  st.style.width = (split ? w * 2 + 10 : w) + 'px';
  $('#opacityCtl').style.display = S.view === 'overlay' ? '' : 'none';
  $$('#stage rect[data-k]').forEach((r) => (r.onclick = () => selectBlock(+r.dataset.k, true)));
  st.classList.toggle('drawing', S.tool !== 'view');
  wireDraw(PW, SH);
}
function wireDraw(PW, SH) {
  const pgEl = $('#stage .pg.left'); if (!pgEl) return;
  const toScan = (e) => { const r = pgEl.getBoundingClientRect(); return [Math.round((e.clientX - r.left) / r.width * PW), Math.round((e.clientY - r.top) / r.height * SH)]; };
  pgEl.onmousemove = (e) => { const [x, y] = toScan(e); $('#coord').textContent = `x ${x} · y ${y}`; };
  pgEl.onmouseleave = () => ($('#coord').textContent = '');
  pgEl.onmousedown = (e) => {
    if (S.tool === 'view' || e.button !== 0) return;
    e.preventDefault(); const a = toScan(e); const svg = pgEl.querySelector('svg');
    const r = document.createElementNS('http://www.w3.org/2000/svg', 'rect'); r.setAttribute('class', 'draw'); svg.append(r);
    const move = (ev) => { const b = toScan(ev); r.setAttribute('x', Math.min(a[0], b[0])); r.setAttribute('y', Math.min(a[1], b[1]));
      r.setAttribute('width', Math.abs(b[0] - a[0])); r.setAttribute('height', Math.abs(b[1] - a[1])); };
    const up = async (ev) => {
      window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up);
      const b = toScan(ev); const box = [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
      if (box[2] - box[0] < 8 || box[3] - box[1] < 8) { r.remove(); return; }
      try {
        if (S.dirty) await save();
        const res = await api(`exams/${encodeURIComponent(S.cur)}/insert`, J('POST', { n: S.page, kind: S.tool, box }));
        toast({ mask: '손글씨 가림 추가', rect: '박스 추가', block: '텍스트 블록 추가' }[S.tool] + ': ' + res.msg);
        await loadFile(); drawStage();
      } catch (err) { r.remove(); toast(err.message, true); }
    };
    window.addEventListener('mousemove', move); window.addEventListener('mouseup', up);
  };
}
$$('#toolSeg button').forEach((b) => (b.onclick = () => { S.tool = b.dataset.t; $$('#toolSeg button').forEach((x) => x.classList.toggle('on', x === b)); if (S.view === 'render') { S.view = 'scan'; $$('#viewMode button').forEach((x) => x.classList.toggle('on', x.dataset.v === 'scan')); } drawStage(); }));
$$('#viewMode button').forEach((b) => (b.onclick = () => { S.view = b.dataset.v; $$('#viewMode button').forEach((x) => x.classList.toggle('on', x === b)); drawStage(); }));
$$('#zoomSeg button').forEach((b) => (b.onclick = () => { S.zoom = b.dataset.z; $$('#zoomSeg button').forEach((x) => x.classList.toggle('on', x === b)); drawStage(); }));
$$('#fileSeg button').forEach((b) => (b.onclick = async () => {
  if (S.dirty) await save();
  S.file = b.dataset.f; $$('#fileSeg button').forEach((x) => x.classList.toggle('on', x === b)); await loadFile();
}));
$('#opacity').oninput = () => { const t = $('#stage img.top'); if (t) t.style.opacity = $('#opacity').value / 100; };
$('#showBlocks').onchange = drawStage;
window.addEventListener('resize', () => { if (S.tab === 'edit' && S.cur) drawStage(); });
$('#code').addEventListener('input', () => { S.dirty = true; setSaved(); });
$('#code').addEventListener('click', () => {
  if (S.file !== 'text') return;
  const ta = $('#code'); const ln = ta.value.slice(0, ta.selectionStart).split('\n').length - 1;
  let k = -1; S.blocks.forEach((b, i) => { if (b.line <= ln) k = i; });
  if (k >= 0 && k !== S.sel) { S.sel = k; renderBlocks(); drawStage(); }
});
function setSaved() { $('#saveState').textContent = S.dirty ? '● 저장 안 됨' : '저장됨'; $('#saveState').style.color = S.dirty ? 'var(--warn)' : ''; }
async function save() {
  if (!S.cur) return;
  const r = await api(`exams/${encodeURIComponent(S.cur)}/${S.file}/${S.page}`, J('PUT', { text: $('#code').value }));
  S.dirty = false; setSaved();
  if (S.file === 'text') { S.blocks = r.blocks; renderBlocks(); drawStage(); }
  toast(`${S.file === 'text' ? 'c/p' + S.page + '.txt' : 'p' + S.page + '.py'} 저장`);
}
$('#saveBtn').onclick = () => save().catch((e) => toast(e.message, true));
$('#previewBtn').onclick = async () => { try { await save(); S.view = 'overlay'; $$('#viewMode button').forEach((x) => x.classList.toggle('on', x.dataset.v === 'overlay')); runStep('quick'); } catch (e) { toast(e.message, true); } };
document.addEventListener('keydown', (e) => { if ((e.ctrlKey || e.metaKey) && e.key === 's' && S.tab === 'edit') { e.preventDefault(); save().catch((x) => toast(x.message, true)); } });
window.addEventListener('beforeunload', (e) => { if (S.dirty) { e.preventDefault(); e.returnValue = ''; } });

/* ---------------------------------------------------------------- QA */
async function renderQA() {
  const r = await api(`exams/${encodeURIComponent(S.cur)}/qa`);
  const h = $('#qaHead');
  if (!r.head) { h.className = 'qa-head none'; h.textContent = '아직 QA를 실행하지 않았습니다 — 빌드(⑥) 또는 QA 다시 실행'; }
  else {
    const ok = r.head.startsWith('QA PASS'); h.className = 'qa-head ' + (ok ? 'ok' : 'bad');
    const m = r.head.match(/fail (\d+), warn (\d+)/);
    h.innerHTML = `${ok ? '✓ 통과' : '✕ 실패'} <span class="muted small" style="font-weight:400">실패 ${m ? m[1] : '?'} · 경고 ${m ? m[2] : '?'}</span>`;
  }
  const todo = [];
  for (const n of [...new Set([...S.info.pages, ...S.info.pyfiles])]) {
    const t = await api(`exams/${encodeURIComponent(S.cur)}/text/${n}`).catch(() => null);
    for (const b of t?.blocks || []) {
      if (b.ocr) todo.push([n, b.name, 'OCR 초안 — 원본과 대조 후 검수 완료']);
      if (b.todo) todo.push([n, b.name, `미입력 ${b.todo}줄 («row»/«OCR»/[?점])`]);
    }
  }
  $('#todoList').innerHTML = todo.map(([n, b, msg]) => `<li><b>${n}쪽 ${esc(b)}</b><span>${esc(msg)}</span><a class="link small" data-go="${n}|${esc(b)}">고치러 가기 →</a></li>`).join('');
  $$('#todoList [data-go]').forEach((x) => (x.onclick = async () => {
    const [n, b] = x.dataset.go.split('|'); S.page = +n; S.tab = 'edit'; await renderTab();
    const k = S.blocks.findIndex((q) => q.name === b); if (k >= 0) selectBlock(k, true);
  }));
  $('#qaItems').innerHTML = r.items.map((x) => `<li><span class="lv ${esc(x.level)}">${esc(x.level)}</span><span>${esc(x.text)}</span></li>`).join('');
  $('#qaLinesTitle').style.display = r.lines ? '' : 'none';
  $('#qaLines').innerHTML = r.lines ? `<img src="${img('qa_lines', 1, 1400)}" alt="">` : '';
  $('#fontfit').innerHTML = r.fontfit ? fontfitTable(r.fontfit) : '';
  $('#sheetTitle').style.display = r.sheets.length ? '' : 'none';
  $('#sheets').innerHTML = r.sheets.map((f) => `<div class="thumb click" data-full="${esc(img('sheet:' + f, 1, 1800))}"><img src="${esc(img('sheet:' + f, 1, 640))}" style="aspect-ratio:auto;object-fit:contain" alt=""><div class="cap"><span>${esc(f)}</span></div></div>`).join('');
  $$('#sheets .thumb').forEach((t) => (t.onclick = () => lightbox(t.dataset.full)));
}
$$('[data-run]').forEach((b) => (b.onclick = () => runStep(b.dataset.run)));
function fontfitTable(ff) {
  const fonts = Object.keys(ff.overall).sort((a, b) => ff.overall[b] - ff.overall[a]);
  const norm = (v) => (v === 'body' ? 'batang' : v);
  const rows = Object.entries(ff.blocks).map(([blk, v]) => {
    const chg = v.best !== norm(v.now);
    return `<tr class="${chg ? 'chg' : ''}"><td>${esc(blk)}</td><td>${v.lines}</td>${fonts.map((f) => `<td class="${f === v.best ? 'best' : ''}">${(v.scores[f] ?? 0).toFixed(3)}</td>`).join('')}<td>${esc(norm(v.now))}</td><td>${chg ? '→ ' + esc(v.best) : '유지'}</td></tr>`;
  }).join('');
  const nchg = Object.values(ff.blocks).filter((v) => v.best !== norm(v.now)).length;
  return `<h3>글꼴 맞추기 결과 <span class="muted small">원본 글자 모양과의 일치도 (높을수록 비슷) · 바꾸기 제안 ${nchg}곳 — 확대해서 확인 후 블록에 font= 적용</span></h3>
    <div class="ffwrap"><table class="ff"><tr><th>블록</th><th>줄</th>${fonts.map((f) => `<th>${esc(f)}</th>`).join('')}<th>현재</th><th>제안</th></tr>${rows}</table></div>`;
}

/* ---------------------------------------------------------------- output */
async function renderOut() {
  const r = await api(`exams/${encodeURIComponent(S.cur)}/outputs`);
  const pdf = r.pdf[r.pdf.length - 1];
  $('#outBar').innerHTML = pdf ? `<b>${esc(pdf.replace(/^out\//, ''))}</b>
      <a class="btn primary" href="${esc(fileUrl(pdf, 1))}">PDF 내려받기</a>
      <a class="btn" href="${esc(fileUrl(pdf))}" target="_blank" rel="noopener">새 창에서 열기</a>
      <span class="muted small">JPG ${r.jpg.length}장 (아래 그림을 누르면 크게)</span>`
    : '<span class="muted">아직 PDF가 없습니다 — ⑥ 빌드·QA 또는 ★ 자동</span>';
  if (S.outSel >= r.jpg.length) S.outSel = 0;
  const show = () => {
    const f = r.jpg[S.outSel];
    $('#outView').innerHTML = f ? `<img src="${esc(img('out:' + f, 1, 1500))}" alt="${esc(f)}">` : '<div class="nodata">JPG가 없습니다</div>';
    $$('#jpgThumbs .thumb').forEach((t, k) => t.classList.toggle('on', k === S.outSel));
  };
  $('#jpgThumbs').innerHTML = r.jpg.map((f, k) => `<div class="thumb page" data-k="${k}"><img loading="lazy" src="${esc(img('out:' + f, 1, 300))}" alt="">
      <div class="cap"><span>${esc(f.replace(/^.*-(\d+)\.jpg$/, '$1쪽'))}</span><a class="link small" href="${esc(fileUrl('out/' + f, 1))}" onclick="event.stopPropagation()">받기</a></div></div>`).join('');
  $$('#jpgThumbs .thumb').forEach((t) => (t.onclick = () => { S.outSel = +t.dataset.k; show(); }));
  show();
}

/* ---------------------------------------------------------------- config */
const csvParse = (s) => (s.match(/"[^"]*"|[^,\s]+/g) || []).map((t) => (t.startsWith('"') ? t.slice(1, -1) : isNaN(+t) ? t : +t));
const csvShow = (a) => (a || []).map((x) => (typeof x === 'number' ? x : `"${x}"`)).join(', ');
async function renderCfg() {
  const c = await api(`exams/${encodeURIComponent(S.cur)}/config`); S.cfg = c;
  const f = $('#cfgForm');
  $('#cfgProfile').innerHTML = S.profiles.map((p) => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join('');
  f.title.value = c.title || ''; f.school.value = c.school || ''; f.profile.value = c.profile || 'cnu-b4';
  f.answers.value = csvShow(c.answers); f.points.value = (c.points || []).join(', '); f.answer_style.value = c.answer_style || 'digit';
  f.essay.value = (c.essay || []).map((e) => '## ' + e.title + '\n' + e.lines.join('\n')).join('\n');
  f.essay_points.value = c.essay_points ?? ''; f.answerpage.checked = !!S.info.answerpage;
  $('#profileDesc').textContent = S.profiles.find((p) => p.name === f.profile.value)?.desc || '';
  $('#cfgRaw').value = prettyJSON(c);
}
$('#cfgProfile').onchange = (e) => ($('#profileDesc').textContent = S.profiles.find((p) => p.name === e.target.value)?.desc || '');
$('#cfgForm').onsubmit = async (e) => {
  e.preventDefault(); const f = e.target; const c = { ...S.cfg };
  c.title = f.title.value; c.school = f.school.value; c.profile = f.profile.value;
  c.answers = csvParse(f.answers.value); c.points = csvParse(f.points.value).filter((x) => typeof x === 'number'); c.answer_style = f.answer_style.value;
  c.essay = []; for (const ln of f.essay.value.split('\n')) { if (ln.startsWith('## ')) c.essay.push({ title: ln.slice(3).trim(), lines: [] }); else if (ln.trim() && c.essay.length) c.essay[c.essay.length - 1].lines.push(ln.replace(/\s+$/, '')); }
  c.essay_points = f.essay_points.value === '' ? 0 : +f.essay_points.value;
  if (f.answerpage.checked !== !!S.info.answerpage) {
    const r = await api(`exams/${encodeURIComponent(S.cur)}/answerpage`, J('POST', { on: f.answerpage.checked })); toast(r.msg);
  }
  if (c.points.length && c.answers.length && c.points.length !== c.answers.length) toast(`정답 ${c.answers.length}개, 배점 ${c.points.length}개 — 개수가 다릅니다`, true);
  await api(`exams/${encodeURIComponent(S.cur)}/config`, J('PUT', c)); $('#cfgState').textContent = '저장됨 ' + new Date().toLocaleTimeString();
  await loadExams(S.cur);
};
$('#cfgRawSave').onclick = async () => {
  let c; try { c = JSON.parse($('#cfgRaw').value); } catch (e) { return toast('JSON 문법 오류: ' + e.message, true); }
  await api(`exams/${encodeURIComponent(S.cur)}/config`, J('PUT', c)); toast('config.json 저장'); await loadExams(S.cur);
};

function prettyJSON(o) {
  /* arrays of numbers/strings on one line, everything else indented */
  return JSON.stringify(o, null, 2).replace(/\[\s*([^\[\]{}]*?)\s*\]/gs, (m, inner) => '[' + inner.split(/,\s*/).join(', ') + ']');
}

/* ---------------------------------------------------------------- corners */
async function openCorners(n) {
  const src = S.sources.find((s) => s.n === n);
  if (!src || !src.w) return toast('원본 쪽 이미지를 찾을 수 없습니다 (PDF는 먼저 펴기를 한 번 실행)', true);
  const all = await api(`exams/${encodeURIComponent(S.cur)}/corners`);
  let pts = (all[String(n)] || []).map((p) => p.slice());
  const names = ['왼쪽 위', '오른쪽 위', '오른쪽 아래', '왼쪽 아래'];
  const anchor = S.geom?.anchor === 'paper' ? '종이' : '인쇄된 테두리';
  $('#cornerTitle').textContent = `${n}쪽 모서리 지정`;
  const stage = $('#cornerStage');
  stage.innerHTML = `<div class="wrap"><img src="${img('srcpage', n, 1600)}" alt=""><svg viewBox="0 0 ${src.w} ${src.h}" preserveAspectRatio="none"></svg></div>`;
  const svg = stage.querySelector('svg'); const wrap = stage.querySelector('.wrap');
  const draw = () => {
    const rr = Math.max(src.w, src.h) / 150;
    svg.innerHTML = (pts.length > 1 ? `<polygon points="${pts.map((p) => p.join(',')).join(' ')}"></polygon>` : '')
      + pts.map((p, k) => `<circle data-k="${k}" cx="${p[0]}" cy="${p[1]}" r="${rr}"></circle><text x="${p[0] + rr * 1.4}" y="${p[1] - rr * 1.2}" style="font-size:${rr * 2.2}px">${k + 1}</text>`).join('');
    $('#cornerHint').textContent = pts.length < 4 ? `${anchor}의 ${names[pts.length]} 모서리를 클릭하세요 (${pts.length}/4)` : '점을 끌어서 미세 조정 · 확대하려면 브라우저 확대(Ctrl +)';
    $('#cornerSave').disabled = pts.length !== 4;
  };
  const toSrc = (e) => { const r = wrap.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * src.w, (e.clientY - r.top) / r.height * src.h]; };
  let drag = -1;
  wrap.onmousedown = (e) => {
    const k = e.target.dataset?.k; e.preventDefault();
    if (k !== undefined) { drag = +k; return; }
    if (pts.length < 4) { pts.push(toSrc(e)); draw(); }
  };
  window.onmousemove = (e) => { if (drag >= 0) { pts[drag] = toSrc(e); draw(); } };
  window.onmouseup = () => (drag = -1);
  $('#cornerReset').onclick = () => { pts = []; draw(); };
  $('#cornerCancel').onclick = () => $('#cornerDlg').close();
  $('#cornerAuto').onclick = async () => { await api(`exams/${encodeURIComponent(S.cur)}/corners`, J('PUT', { n, pts: null })); $('#cornerDlg').close(); toast(`${n}쪽: 자동 인식으로 되돌림 — 다시 펴는 중`); runStep('rewarp', [n]); };
  $('#cornerSave').onclick = async () => {
    await api(`exams/${encodeURIComponent(S.cur)}/corners`, J('PUT', { n, pts })); $('#cornerDlg').close();
    toast(`${n}쪽 모서리 저장 — 다시 펴는 중`); runStep('rewarp', [n]);
  };
  draw(); $('#cornerDlg').showModal();
}
$('#cornerDlg').addEventListener('close', () => { window.onmousemove = null; window.onmouseup = null; });

/* ---------------------------------------------------------------- new exam */
function openNew() {
  const d = $('#newDlg'); const f = $('#newForm'); f.reset();
  $('#newProfile').innerHTML = S.profiles.map((p) => `<option value="${esc(p.name)}" ${p.name === 'a4-2col' ? 'selected' : ''}>${esc(p.name)}</option>`).join('');
  $('#newProfileDesc').textContent = S.profiles.find((p) => p.name === 'a4-2col')?.desc || '';
  d.showModal();
}
$('#newProfile').onchange = (e) => ($('#newProfileDesc').textContent = S.profiles.find((p) => p.name === e.target.value)?.desc || '');
$('#newExamBtn').onclick = openNew; $('#emptyNew').onclick = openNew;
$('#newDlg').addEventListener('close', async () => {
  if ($('#newDlg').returnValue !== 'ok') return;
  const f = $('#newForm');
  try {
    const e = await api('exams', J('POST', { name: f.name.value.trim(), title: f.title.value.trim(), profile: f.profile.value }));
    toast('새 시험을 만들었습니다 — 사진/PDF를 올리세요'); S.tab = 'src'; await loadExams(e.name);
  } catch (err) { toast(err.message, true); }
});

function setLog(on) {
  $('#log').classList.toggle('open', on); document.body.classList.toggle('logopen', on);
  if (S.tab === 'edit' && S.cur) requestAnimationFrame(drawStage);
}
$('#logHead').onclick = () => setLog(!$('#log').classList.contains('open'));

/* ---------------------------------------------------------------- boot */
(async function boot() {
  S.profiles = await api('profiles');
  S.tab = localStorage.getItem('ek.tab') || 'src';
  const qs = new URLSearchParams(location.search);
  if (qs.get('exam')) S.cur = qs.get('exam');
  if (qs.get('tab')) S.tab = qs.get('tab');
  if (qs.get('page')) S.page = +qs.get('page');
  if (qs.get('view')) S.view = qs.get('view');
  $$('#viewMode button').forEach((x) => x.classList.toggle('on', x.dataset.v === S.view));
  await loadExams(S.cur);
  const jobs = await api('jobs'); const live = jobs.find((j) => j.running && j.exam === S.cur);
  if (live) { S.job = live; showLog(live, true); renderPipeline(); poll(live.id, 0); }
})().catch((e) => toast(e.message, true));
