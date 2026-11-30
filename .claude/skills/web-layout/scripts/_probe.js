const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: +process.argv[3] || 390, height: 900 } });
  await p.goto('http://localhost:8765/'); await p.fill('#loginUsername', 'admin'); await p.fill('#loginPassword', process.env.ICO_PASS); await p.click('#btnLogin'); await p.waitForTimeout(1800);
  await p.goto('http://localhost:8765/#/' + process.argv[2]); await p.waitForTimeout(2500);
  const r = await p.evaluate(process.argv[4] ? new Function('return ' + process.argv[4])() : () => {
    const W = document.documentElement.clientWidth; const out = [];
    document.querySelectorAll('main *').forEach(e => { const r = e.getBoundingClientRect(); if (r.width && r.right > W + 1 && e.offsetParent) out.push(`${e.tagName}.${(e.className||'').toString().slice(0,30)} right=${Math.round(r.right)}`); });
    return out.slice(0, 15);
  });
  console.log(JSON.stringify(r, null, 1));
  if (process.argv[5]) await p.screenshot({ path: process.argv[5], fullPage: true });
  await b.close();
})();
