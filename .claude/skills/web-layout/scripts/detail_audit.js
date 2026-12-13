// ICO list -> detail audit (P1c): wide = right pane (row click keeps list scroll, no dialog); phone = full-screen sheet,
// Back closes it and asks first when a field in it was edited.
// usage: ICO_PASS=... node .claude/skills/web-layout/scripts/detail_audit.js [--shots dir]
// Needs a running demo (run_demo.sh) and Playwright. Exit code 1 when a check fails.
const { chromium } = require('playwright');
const BASE = process.env.ICO_URL || 'http://localhost:8765';
const PASS = process.env.ICO_PASS;
if (!PASS) { console.error('set ICO_PASS'); process.exit(2); }
const shots = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null;
// page, row selector, detail selector of the right pane (wide)
const PAGES = [
  ['#/', '#homeMount .hm-row', '#homeMount .hm-detail'],
  ['#/incidents', '#incList .hm-row', '#incDetail'],
  ['#/assets/racks', '#rkList .hm-row', '#racksMount .hm-detail'],
  ['#/backup/clients', '#bkClientList .hm-row', '#bkClientDetail'],
  ['#/budget/opex', '.sp-split [role="option"]', '.sp-detail'],
  ['#/contracts', '.sp-split [role="option"]', '.sp-detail'],
  ['#/contracts/payments', '.sp-split [role="option"]', '.sp-detail'],
];
const ROW_SCROLL = (sel) => `(() => { const r = document.querySelector(${JSON.stringify(sel)}); let e = r && r.parentElement; while (e && e.scrollHeight <= e.clientHeight + 1) e = e.parentElement; return e ? e.scrollTop : 0; })()`;
(async () => {
  const b = await chromium.launch();
  const res = [];
  const open = async (w) => {
    const p = await (await b.newContext({ viewport: { width: w, height: 800 } })).newPage();
    await p.goto(BASE + '/');
    await p.fill('#loginUsername', 'admin'); await p.fill('#loginPassword', PASS); await p.click('#btnLogin');
    await p.waitForSelector('#loginUsername', { state: 'hidden', timeout: 30000 });
    return p;
  };
  const wide = await open(1440), phone = await open(390);
  const only = process.argv.includes('--only') ? process.argv[process.argv.indexOf('--only') + 1].split(',') : null;
  for (const [hash, row, det] of PAGES) {
    if (only && !only.includes(hash)) continue;
    const r = { page: hash, a: '-', b: '-', c: '-' };
    try {
      await wide.goto(BASE + '/' + hash); await wide.waitForTimeout(2500);
      const rows = wide.locator(row);
      if (await rows.count() < 2) throw new Error('<2 rows');
      await rows.nth(1).scrollIntoViewIfNeeded();      // Playwright's own scroll must not count
      const before = await wide.evaluate(ROW_SCROLL(row));
      const txt0 = await wide.locator(det).first().innerText();
      await rows.nth(1).click(); await wide.waitForTimeout(1200);
      const txt1 = await wide.locator(det).first().innerText();
      const after = await wide.evaluate(ROW_SCROLL(row));
      const dlg = await wide.locator('dialog[open]').count();
      r.a = txt0 !== txt1 && before === after && !dlg ? 'pass' : `FAIL(changed=${txt0 !== txt1} scroll ${before}->${after} dlg=${dlg})`;
    } catch (e) { r.a = 'FAIL ' + e.message.split('\n')[0]; }
    try {
      await phone.goto(BASE + '/' + hash); await phone.waitForTimeout(2500);
      await phone.locator(row).first().click(); await phone.waitForTimeout(1200);
      const m = await phone.evaluate(() => {
        const o = document.querySelector('.hm-split.hm-open .hm-detail'), d = document.querySelector('#spDialog.ui-sheet-dlg[open]');
        const e = o || d; if (!e) return null; const w = e.getBoundingClientRect();
        return { w: Math.round(w.width), h: Math.round(w.height) };
      });
      if (shots && (hash.endsWith('opex') || hash.endsWith('clients'))) await phone.screenshot({ path: `${shots}/sheet-${hash.replace(/[^a-z]/g, '')}-390.png` });
      if (!m || m.w < 390) throw new Error('no full-width sheet ' + JSON.stringify(m));
      // (c) edit a field when the sheet has one, then Back must ask
      const inp = phone.locator('.hm-split.hm-open .hm-detail input[type=text]:visible, .hm-split.hm-open .hm-detail textarea:visible, #spDialog.ui-sheet-dlg input[type=text]:visible, #spDialog.ui-sheet-dlg textarea:visible').first();
      if (await inp.count()) {
        await inp.click(); await phone.keyboard.type('x'); await phone.goBack(); await phone.waitForTimeout(800);
        const asked = await phone.locator('#uiConfirm[open]').count() > 0;
        if (asked) { await phone.click('#uiConfirm button[value=no]'); await phone.waitForTimeout(800); }
        const kept = await phone.locator('.hm-split.hm-open, #spDialog[open]').count() > 0;     // Huỷ keeps the sheet
        r.c = asked && kept ? 'pass' : `FAIL(asked=${asked} kept=${kept})`;
        if (asked && kept) { await phone.goBack(); await phone.waitForTimeout(800); if (await phone.locator('#uiConfirm[open]').count()) { await phone.click('#uiConfirm button[value=yes]'); await phone.waitForTimeout(800); } }
      } else { r.c = 'n/a'; await phone.goBack(); await phone.waitForTimeout(800); }
      const still = await phone.locator('.hm-split.hm-open, #spDialog[open]').count();
      r.b = !still ? 'pass' : `FAIL(open=${still} url=${phone.url()})`;
    } catch (e) { r.b = 'FAIL ' + e.message.split('\n').slice(0, 6).join(' / '); }
    res.push(r);
  }
  await b.close();
  console.log('page'.padEnd(24), 'wide', 'phone-sheet', 'phone-dirty');
  for (const r of res) console.log(r.page.padEnd(24), r.a, '|', r.b, '|', r.c);
  process.exit(res.some(r => [r.a, r.b, r.c].some(x => x.startsWith('FAIL'))) ? 1 : 0);
})();
