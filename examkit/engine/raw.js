const { chromium } = require(process.env.PW || '/opt/node22/lib/node_modules/playwright');
(async () => {
  const b = await chromium.launch({ executablePath: require('./chrome.js') });
  const p = await b.newPage({ viewport: { width: 972, height: 1376 }, deviceScaleFactor: 1980 / 971.34 });
  await p.goto('file://' + process.env.EXAM + '/exam.html#raw');
  await p.waitForSelector('body[data-ready]');
  await p.waitForTimeout(300);
  const secs = await p.$$('section.page');
  for (let i = 0; i < secs.length; i++) await secs[i].screenshot({ path: process.env.EXAM + `/r${i + 1}.png` });
  const d = await p.evaluate(() => {
    const S = 1980 / 971.34; const out = {};
    document.querySelectorAll('section.page').forEach(sec => {
      const r0 = sec.getBoundingClientRect();
      sec.querySelectorAll('.ln[data-id]').forEach(el => {
        const ch = [];
        const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        let node = tw.nextNode();
        while (node) {
          for (let i = 0; i < node.length; i++) {
            const range = document.createRange();
            range.setStart(node, i); range.setEnd(node, i + 1);
            const rc = range.getBoundingClientRect();
            ch.push([node.data[i], (rc.left - r0.left) * S, (rc.right - r0.left) * S]);
          }
          node = tw.nextNode();
        }
        const R = el.getBoundingClientRect();
        out[el.dataset.id] = { ch: ch, y0: (R.top - r0.top) * S, y1: (R.bottom - r0.top) * S, fs: parseFloat(el.style.fontSize) };
      });
    });
    return out;
  });
  require('fs').writeFileSync(process.env.EXAM + '/chars.json', JSON.stringify(d));
  await b.close();
})();
