// ICO page-switch performance audit: per route, time from hash change to a settled page (no /api in flight and no DOM
// mutation for 300 ms), /api request count / total / slowest ms, extra JS KB, long tasks, console errors.
// usage: ICO_PASS=... node .claude/skills/web-layout/scripts/perf_audit.js [--pages home,infra/datastores] [--out file.json] [--json]
// Pass 1 = cold (empty apiCached, lazy scripts not loaded yet), pass 2 = warm (same page, cache filled). Needs a running demo (run_demo.sh).
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const ALL = (() => {
  const src = fs.readFileSync(path.join(__dirname, '../../../../frontend/js/routes.js'), 'utf8');
  const menu = new Function(`${src.slice(src.indexOf('const MENU = ['), src.indexOf('/* Paths of tabs that moved'))}; return MENU;`)();
  return menu.flatMap(g => g.entries.flatMap(e => e.tabs.map(([, sub]) => (sub ? `${e.key}/${sub}` : e.key))));
})();
if (process.argv.includes('--help')) { console.log(fs.readFileSync(__filename, 'utf8').split('\n').slice(0, 4).join('\n')); process.exit(0); }
const arg = (name, def) => { const i = process.argv.indexOf(`--${name}`); return i > 0 ? process.argv[i + 1] : def; };
const BASE = process.env.ICO_URL || 'http://localhost:8765';
const PASS = process.env.ICO_PASS;
if (!PASS) { console.error('set ICO_PASS (and ICO_USER / ICO_URL if not admin @ localhost:8765)'); process.exit(2); }
const pages = arg('pages', '') ? arg('pages').split(',') : ALL;
const SETTLE = 300, TIMEOUT = 20000;

(async () => {
  const b = await chromium.launch();
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  let pend = 0, cur = null;
  const open = new Map();
  p.on('request', r => { if (r.url().includes('/api/')) { pend++; open.set(r, Date.now()); } });
  const done = (r) => {
    if (!open.has(r)) return;
    pend--; const ms = Date.now() - open.get(r); open.delete(r);
    if (!cur) return; const t = r.timing(), u = new URL(r.url()); // ttfb = server wait, not inflated by a busy main thread
    cur.api.push({ url: u.pathname + u.search, ms, ttfb: t.responseStart > 0 ? Math.round(t.responseStart) : null });
  };
  p.on('requestfinished', done); p.on('requestfailed', done);
  p.on('response', async r => {
    if (!cur || r.request().resourceType() !== 'script') return;
    const n = Number(r.headers()['content-length']) || (await r.body().catch(() => Buffer.alloc(0))).length;
    cur.jsKB += n / 1024;
  });
  p.on('console', m => { if (cur && m.type() === 'error') cur.errors.push(m.text().slice(0, 160)); });
  p.on('pageerror', e => { if (cur) cur.errors.push(String(e.message).slice(0, 160)); });
  await p.goto(BASE + '/');
  await p.fill('#loginUsername', process.env.ICO_USER || 'admin'); await p.fill('#loginPassword', PASS); await p.click('#btnLogin');
  await p.waitForTimeout(2500);
  await p.evaluate(() => {
    window.__last = performance.now(); window.__lt = 0;
    new MutationObserver(() => { window.__last = performance.now(); }).observe(document.body, { subtree: true, childList: true, characterData: true });
    new PerformanceObserver(l => l.getEntries().forEach(e => { window.__lt += e.duration; })).observe({ entryTypes: ['longtask'] });
  });
  const visit = async (pg) => {
    cur = { api: [], jsKB: 0, errors: [] };
    await p.evaluate(() => { window.__lt = 0; });
    const t0 = Date.now();
    await p.evaluate(h => { location.hash = h; }, `#/${pg}`);
    await p.waitForTimeout(50);
    let ms = TIMEOUT, timedOut = true;
    while (Date.now() - t0 < TIMEOUT) {
      const quiet = await p.evaluate(() => performance.now() - window.__last);
      if (pend <= 0 && quiet >= SETTLE) { ms = Date.now() - t0 - SETTLE; timedOut = false; break; }
      await p.waitForTimeout(40);
    }
    const lt = await p.evaluate(() => Math.round(window.__lt));
    const apis = cur.api.map(a => a.ms);
    const r = { ms: Math.max(ms, 0), timedOut, apiN: apis.length, apiTotal: apis.reduce((a, c) => a + c, 0), apiMax: Math.max(0, ...apis),
      slowest: cur.api.slice().sort((a, c) => (c.ttfb || 0) - (a.ttfb || 0)).slice(0, 3), apis: cur.api, jsKB: Math.round(cur.jsKB), longTask: lt, errors: [...new Set(cur.errors)] };
    cur = null; return r;
  };
  const res = {};
  for (const pass of ['cold', 'warm']) {
    for (const pg of pages) {
      await p.evaluate(() => { location.hash = '#/home'; }); await p.waitForTimeout(600);
      (res[pg] = res[pg] || {})[pass] = await visit(pg);
    }
  }
  await b.close();
  const out = arg('out', null);
  if (out) fs.writeFileSync(out, JSON.stringify(res, null, 1));
  if (process.argv.includes('--json')) { console.log(JSON.stringify(res, null, 1)); return; }
  for (const pass of ['cold', 'warm']) {
    console.log(`\n== ${pass}: top 20 chậm nhất ==\nroute                          ms  api  apiΣ  apiMax  jsKB  longtask  lỗi`);
    Object.entries(res).sort((a, c) => c[1][pass].ms - a[1][pass].ms).slice(0, 20).forEach(([k, v]) => {
      const r = v[pass];
      console.log(`${k.padEnd(28)} ${String(r.ms).padStart(5)} ${String(r.apiN).padStart(4)} ${String(r.apiTotal).padStart(5)} ${String(r.apiMax).padStart(7)} ${String(r.jsKB).padStart(5)} ${String(r.longTask).padStart(8)}  ${r.errors.length}${r.timedOut ? ' TIMEOUT' : ''}`);
    });
  }
})();
