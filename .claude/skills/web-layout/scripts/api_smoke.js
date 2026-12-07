// ICO API smoke: records every /api request the app sends when each page opens (demo mode), to compare before / after a frontend API refactor.
// usage: node api_smoke.js <url> <passFile> <out.json> [width]      (user: ICO_USER, default admin)
//        node api_smoke.js --diff a.json b.json                      (set diff, new JS errors, new >= 400)
// Pages come from MENU in frontend/js/routes.js (every menu tab = every hash route). Owner pass is not covered:
// owner scope comes only from Entra sign-in (auth_entra.access_scope_for), local accounts cannot be given it through the admin API.
const fs = require('fs');
const path = require('path');

// Replace id-like path segments so two runs compare: numbers, OPX-/HD-/HSCT-… codes, uuids.
const norm = (p) => p.split('/').map(s => (/^\d+$/.test(s) || /^(OPX|HD|HSCT|[A-Z]{2,6})-[\w-]*\d[\w-]*$/.test(s) || /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f-]{12,}$/i.test(s)) ? '{id}' : s).join('/');
// Time-like query keys are noise.
const NOISE = new Set(['_', 't', 'ts']);
const sortedQuery = (sp) => [...sp.entries()].filter(([k]) => !NOISE.has(k)).sort((a, b) => (a[0] + '=' + a[1]).localeCompare(b[0] + '=' + b[1])).map(([k, v]) => `${k}=${v}`).join('&');

if (process.argv[2] === '--diff') {
  const [a, b] = process.argv.slice(3).map(f => JSON.parse(fs.readFileSync(f, 'utf8')));
  const sa = new Set(a.set), sb = new Set(b.set);
  const only = (x, y) => [...x].filter(v => !y.has(v));
  console.log('only in a:'); only(sa, sb).forEach(v => console.log('  ' + v));
  console.log('only in b:'); only(sb, sa).forEach(v => console.log('  ' + v));
  const errs = (o) => new Set(Object.entries(o.pages).flatMap(([h, p]) => p.errors.map(e => `${h} ${e}`)));
  const bad = (o) => new Set(Object.entries(o.pages).flatMap(([h, p]) => p.requests.filter(r => r[3] >= 400).map(r => `${h} ${r[3]} ${r[0]} ${norm(r[1])}?${r[2]}`)));
  console.log('new JS errors in b:'); only(errs(b), errs(a)).forEach(v => console.log('  ' + v));
  console.log('new >= 400 in b:'); only(bad(b), bad(a)).forEach(v => console.log('  ' + v));
  process.exit(0);
}

const [BASE, passFile, outFile, widthArg] = process.argv.slice(2);
if (!BASE || !passFile || !outFile) { console.error('usage: node api_smoke.js <url> <passFile> <out.json> [width]'); process.exit(2); }
const { chromium } = require('playwright');
const PASS = fs.readFileSync(passFile, 'utf8').trim();
const USER = process.env.ICO_USER || 'admin';

const src = fs.readFileSync(path.join(__dirname, '../../../../frontend/js/routes.js'), 'utf8');
const menu = new Function(`${src.slice(src.indexOf('const MENU = ['), src.indexOf('/* Paths of tabs that moved'))}; return MENU;`)();
const HASHES = [...new Set(menu.flatMap(g => g.entries.flatMap(e => e.tabs.map(([, sub]) => `#/${e.key}${sub ? '/' + sub : ''}`))))];

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: Number(widthArg) || 1440, height: 900 } });
  const page = await ctx.newPage();
  let cur = null;
  const pages = {};
  const slot = (h) => (pages[h] = pages[h] || { requests: [], errors: [] });
  page.on('response', (r) => {
    const u = new URL(r.url());
    if (cur && u.pathname.startsWith('/api/')) slot(cur).requests.push([r.request().method(), u.pathname, sortedQuery(u.searchParams), r.status()]);
  });
  page.on('pageerror', (e) => cur && slot(cur).errors.push('pageerror: ' + String(e.message).slice(0, 200)));
  page.on('console', (m) => { if (m.type() === 'error' && cur && !/Failed to load resource/.test(m.text())) slot(cur).errors.push('console: ' + m.text().slice(0, 200)); });

  await page.goto(BASE);
  await page.fill('#loginUsername', USER);
  await page.fill('#loginPassword', PASS);
  await page.click('#btnLogin');
  await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});

  for (const h of HASHES) {
    await page.keyboard.press('Escape').catch(() => {});
    cur = h; slot(h);
    await page.evaluate((x) => { location.hash = x; }, h);
    await page.waitForLoadState('networkidle', { timeout: 4000 }).catch(() => {});
    await page.waitForTimeout(500);
    await page.waitForLoadState('networkidle', { timeout: 4000 }).catch(() => {});
  }
  await browser.close();

  const set = new Set();
  for (const p of Object.values(pages)) for (const [m, pth, q] of p.requests) set.add(`${m} ${norm(pth)}${q ? '?' + q : ''}`);
  fs.writeFileSync(outFile, JSON.stringify({ pages, set: [...set].sort() }, null, 1));
  const codes = {};
  Object.values(pages).forEach(p => p.requests.forEach(r => { codes[r[3]] = (codes[r[3]] || 0) + 1; }));
  console.log(`pages=${HASHES.length} set=${set.size} statuses=${JSON.stringify(codes)}`);
  Object.entries(pages).filter(([, p]) => p.errors.length).forEach(([h, p]) => console.log(`errors ${h}: ${p.errors.length}`));
})();
