const { chromium } = require(process.env.PW || '/opt/node22/lib/node_modules/playwright');
const GEO = JSON.parse(require('fs').readFileSync(process.env.EXAM + '/geom.json'));
const exe = require('./chrome.js');
(async () => {
  const b = await chromium.launch({ executablePath: exe });
  const p = await b.newPage({ viewport: { width: Math.ceil(GEO.css[0]), height: Math.ceil(GEO.css[1]) }, deviceScaleFactor: GEO.dsf });
  await p.goto('file://' + process.env.EXAM + '/exam.html');
  await p.waitForSelector('body[data-ready]');
  await p.waitForTimeout(300);
  const nums = (process.argv[2] || '').split(',').filter(Boolean);
  const secs = await p.$$('section.page');
  for (let i = 0; i < secs.length; i++) {
    const n = nums[i] || String(i + 1);
    await secs[i].screenshot({ path: process.env.EXAM + `/m${n}.png` });
  }
  const boxes = await p.evaluate((DSF) => {
    const S = DSF; const out = {};
    document.querySelectorAll('section.page').forEach((sec) => {
      const r0 = sec.getBoundingClientRect();
      sec.querySelectorAll('.ln[data-id]').forEach(el => {
        const r = el.getBoundingClientRect();
        const cs = getComputedStyle(el);
        out[el.dataset.id] = { x0: (r.left - r0.left) * S, y0: (r.top - r0.top) * S, x1: (r.right - r0.left) * S, y1: (r.bottom - r0.top) * S,
          j: el.classList.contains('j'), ra: el.classList.contains('ra'), page: [...document.querySelectorAll('section.page')].indexOf(sec) + 1,
          ls: parseFloat(cs.letterSpacing) || 0, ws: parseFloat(cs.wordSpacing) || 0, fs: parseFloat(el.style.fontSize) || 0,
          tf: el.style.transform || '', role: el.dataset.r || '', text: el.textContent };
      });
      const rules = [];
      sec.querySelectorAll('.rc,.hl,.vl').forEach(el => { const r = el.getBoundingClientRect();
        rules.push({ k: el.className.split(' ')[0], x0: (r.left - r0.left) * S, y0: (r.top - r0.top) * S, x1: (r.right - r0.left) * S, y1: (r.bottom - r0.top) * S, notop: el.style.borderTopStyle === 'none' || el.style.borderTop === 'none' }); });
      out['__rules' + ([...document.querySelectorAll('section.page')].indexOf(sec) + 1)] = rules;
    });
    return out;
  }, GEO.dsf);
  require('fs').writeFileSync(process.env.EXAM + '/boxes.json', JSON.stringify(boxes));
  if (process.argv[3]) await p.pdf({ path: process.argv[3], printBackground: true, preferCSSPageSize: true });
  await b.close();
})();
