// ICO workbench audit (P1c-3e): So sánh báo giá + Quản lý dự án keep a full-width page (D6) on their own address.
// Per page and width: (a) a row opens `?code=` | (b) Back = list, not the item | (c) deep link `?code=` (+ `&tab=eval` for quotes) after a reload
// | (d) quotes only: a typed score + Back asks first, "Huỷ" stays with the score kept.
// Setup: seed_spend.py leaves the quote packages without quotations; (d) needs one package with >= 1 quotation (add a manual one:
// POST /api/spend/quotes/<code>/quotations with form vendorName).
// usage: ICO_URL=http://localhost:8765 ICO_PASS=... node .claude/skills/web-layout/scripts/workbench_audit.js   (demo seeded with seed_spend.py)
const { chromium } = require('playwright');
const BASE = process.env.ICO_URL || 'http://localhost:8765';
const PASS = process.env.ICO_PASS;
if (!PASS) { console.error('set ICO_PASS'); process.exit(2); }
const PAGES = [
  { name: 'quotes', list: '#/procure/quotes', row: '[data-qt-code]', attr: 'qtCode', tabs: true },
  { name: 'renovations', list: '#/procure/renovations', row: '[data-rn-code]', attr: 'rnCode', tabs: false },
];
(async () => {
  const b = await chromium.launch();
  const rows = [];
  const rec = (w, pg, id, ok, note = '') => rows.push([w, pg, id, ok ? 'pass' : 'FAIL', note]);
  for (const w of [1440, 390]) {
    const p = await (await b.newContext({ viewport: { width: w, height: 800 } })).newPage();
    await p.goto(BASE + '/');
    await p.fill('#loginUsername', 'admin'); await p.fill('#loginPassword', PASS); await p.click('#btnLogin');
    await p.waitForSelector('#loginUsername', { state: 'hidden', timeout: 30000 });
    const hash = () => p.evaluate(() => location.hash);
    for (const pg of PAGES) {
      const enter = async (h) => { await p.goto(BASE + '/' + h); await p.reload(); await p.waitForTimeout(2500); };
      await enter(pg.list);
      const codes = await p.$$eval(pg.row, (els, a) => els.map(e => e.dataset[a]), pg.attr);
      if (!codes.length) { rec(w, pg.name, 'rows', false, 'no data: run seed_spend.py'); continue; }
      // (a)
      await p.click(pg.row); await p.waitForTimeout(1500);
      const h1 = await hash();
      rec(w, pg.name, 'a open', /[?&]code=/.test(h1), h1);
      // (b)
      await p.goBack(); await p.waitForTimeout(1500);
      const h2 = await hash(), onList = (await p.locator(pg.row).count()) > 0;
      rec(w, pg.name, 'b back', !/code=/.test(h2) && onList, `${h2} list=${onList}`);
      // (c)
      const code = codes[0], tab = pg.tabs ? '&tab=eval' : '';
      await enter(`${pg.list}?code=${code}${tab}`);
      const title = await p.locator('.panel-title').first().innerText().catch(() => '');
      const text = await p.locator('#spendMount').innerText();
      const tabOk = !pg.tabs || (await p.locator('[data-qt-tab].active').innerText().catch(() => '')).includes('Đánh giá');
      rec(w, pg.name, 'c deep', text.includes(code) && tabOk, `${title.slice(0, 40)} tab=${tabOk}`);
      if (!pg.tabs) continue;
      // (d) first package with an editable score
      let found = null;
      for (const c of codes) {
        await enter(`${pg.list}?code=${c}&tab=eval`);
        if (await p.locator('#qtCrit .qt-score:not([disabled])').count()) { found = c; break; }
      }
      if (!found) { rec(w, pg.name, 'd dirty', false, 'no editable evaluation'); continue; }
      await enter(pg.list);                                  // an entry below the package, so Back has somewhere to go
      await p.click(`[data-qt-code="${found}"]`); await p.waitForTimeout(1200);
      await p.click('[data-qt-tab="eval"]'); await p.waitForTimeout(800);
      const inp = p.locator('#qtCrit .qt-score:not([disabled])').first();
      await inp.click(); await inp.press('Control+a'); await p.keyboard.type('7'); await p.waitForTimeout(300);
      await p.goBack(); await p.waitForTimeout(1000);
      const asked = (await p.locator('#uiConfirm[open]').count()) > 0;
      if (asked) { await p.click('#uiConfirm button[value=no]'); await p.waitForTimeout(800); }
      const h3 = await hash(), kept = await p.locator('#qtCrit .qt-score:not([disabled])').first().inputValue().catch(() => '');
      rec(w, pg.name, 'd dirty', asked && h3.includes(`code=${found}`) && kept === '7', `asked=${asked} ${h3} score=${kept}`);
    }
    await p.context().close();
  }
  await b.close();
  console.log('width | page | case | result | note');
  rows.forEach(r => console.log(r.join(' | ')));
  process.exit(rows.some(r => r[3] === 'FAIL') ? 1 : 0);
})();
