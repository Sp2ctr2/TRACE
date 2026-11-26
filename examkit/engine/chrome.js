const fs = require('fs'), path = require('path');
const base = '/opt/pw-browsers';
let found = null;
for (const d of fs.existsSync(base) ? fs.readdirSync(base).filter(d => /^chromium-\d+$/.test(d)).sort().reverse() : []) {
  for (const sub of ['chrome-linux64/chrome', 'chrome-linux/chrome']) {
    const p = path.join(base, d, sub); if (fs.existsSync(p)) { found = p; break; }
  }
  if (found) break;
}
module.exports = process.env.CHROME || found;
