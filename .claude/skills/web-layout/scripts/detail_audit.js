// ICO list -> detail audit (P1c): wide = right pane (row click keeps list scroll, no dialog); phone = full-screen sheet,
// Back closes it and asks first when a field in it was edited.
// usage: ICO_PASS=... node .claude/skills/web-layout/scripts/detail_audit.js [--shots dir]
// Needs a running demo (run_demo.sh) and Playwright. Exit code 1 when a check fails.
const { chromium } = require('playwright');
const BASE = process.env.ICO_URL || 'http://localhost:8765';
const PASS = process.env.ICO_PASS;
if (!PASS) { console.error('set ICO_PASS'); process.exit(2); }
const shots = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null;
// page, row selector, detail selector of the right pane (wide), hash parameter that must carry the selection (null = page writes none)
const PAGES = [
  ['#/', '#homeMount .hm-row', '#homeMount .hm-detail', 'item'],
  ['#/incidents', '#incList .hm-row', '#incDetail', 'id'],
  ['#/assets/racks', '#rkList .hm-row', '#racksMount .hm-detail', 'id'],
  ['#/backup/clients', '#bkClientList .hm-row', '#bkClientDetail', 'sel'],
  ['#/health', '#infraList .hm-row', '#infraDetail', 'ds'],
  ['#/health/alarms', '#infraList .hm-row', '#infraDetail', 'alarm'],
  ['#/capacity/contention', '#ctList .hm-row', '#ctDetail', 'sel'],
  ['#/backup/appliance', '#bkaIssueList .hm-row', '#bkaIssueDetail', 'i'],
  ['#/backup/dr', '#drList .hm-row', '#drDetail', 'sys'],
  ['#/assets/dc', '#dcList .hm-row', '#dcDetail', 'id'],
  ['#/assets/xcheck?tab=findings', '#xcList .hm-row', '#xcDetail', 'code'],
  ['#/budget/plan', '#bpList .hm-row', '.sp-detail'],
  ['#/procure', '#vdList .hm-row', '.sp-detail'],
  ['#/budget/opex', '.sp-split [role="option"]', '.sp-detail'],
  ['#/contracts', '.sp-split [role="option"]', '.sp-detail'],
  ['#/contracts/payments', '.sp-split [role="option"]', '.sp-detail'],
];
// the nearest scrollable ancestor of the list rows (null when the list does not scroll)
const SCROLLER = (sel) => `(() => { const r = document.querySelector(${JSON.stringify(sel)}); let e = r && r.parentElement; while (e && e.scrollHeight <= e.clientHeight + 1) e = e.parentElement; return e && e !== document.documentElement && e !== document.body ? e : null; })()`;
const FIELD = 'input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=search]):not([type=hidden]):not([data-nodirty]):visible, textarea:not([data-nodirty]):visible, select:not([data-nodirty]):visible';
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
  const sheetOpen = (p) => p.locator('.hm-split.hm-open, #spDialog[open]').count();
  const confirmAsked = async (p) => { await p.waitForTimeout(800); return (await p.locator('#uiConfirm[open]').count()) > 0; };
  const closeSheet = async (p) => {      // leave through Back, accepting a discard question
    await p.goBack(); await p.waitForTimeout(800);
    if (await p.locator('#uiConfirm[open]').count()) { await p.click('#uiConfirm button[value=yes]'); await p.waitForTimeout(800); }
  };
  for (const [hash, row, det, selParam] of PAGES) {
    if (only && !only.includes(hash)) continue;
    const r = { page: hash, a: '-', b: '-', c: '-', d: '-' };
    try {
      await wide.goto(BASE + '/' + hash); await wide.waitForTimeout(2500);
      const rows = wide.locator(row);
      if (await rows.count() < 2) throw new Error('<2 rows');
      const sc = await wide.evaluateHandle(SCROLLER(row));
      const scrollable = !!sc.asElement();
      if (scrollable) await sc.evaluate(e => { e.scrollTop = Math.min(120, e.scrollHeight - e.clientHeight); });
      else await rows.first().scrollIntoViewIfNeeded();      // the list lies low on a long page: bring it into view (the page scroll is not what is measured)
      await wide.waitForTimeout(200);
      const before = scrollable ? await sc.evaluate(e => e.scrollTop) : 0;
      if (scrollable && before <= 0) throw new Error('list did not scroll');
      // a row that is visible right now (Playwright must not scroll for us), not the first one
      const idx = await rows.evaluateAll((els, scr) => els.findIndex((e, i) => { const q = e.getBoundingClientRect(), c = scr ? scr.getBoundingClientRect() : { top: 0, bottom: innerHeight }; return i > 0 && q.top >= c.top + 4 && q.bottom <= c.bottom - 4; }), scrollable ? sc : null);
      if (idx < 0) throw new Error('no visible row after scroll');
      const txt0 = await wide.locator(det).first().innerText();
      await rows.nth(idx).click(); await wide.waitForTimeout(1200);
      const txt1 = await wide.locator(det).first().innerText();
      const after = scrollable ? await sc.evaluate(e => e.scrollTop) : 0;
      const dlg = await wide.locator('dialog[open]').count();
      const hashOk = !selParam || new RegExp('[?&]' + selParam + '=').test(await wide.evaluate(() => location.hash));
      r.a = txt0 !== txt1 && before === after && !dlg && hashOk ? 'pass' : `FAIL(changed=${txt0 !== txt1} scroll ${before}->${after} dlg=${dlg} hash=${hashOk})`;
      if (!scrollable) r.a += '(no-scroll)';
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
      if (!m || m.w < 390 || m.h < 800) throw new Error('no full-screen sheet ' + JSON.stringify(m));
      // (c) edit a form field of the sheet (not data-nodirty) when it has one, then Back must ask and Huỷ keeps the sheet
      await phone.evaluate(() => document.querySelectorAll('.hm-split.hm-open .hm-detail details, #spDialog.ui-sheet-dlg details').forEach(d => { d.open = true; }));     // forms often sit in a collapsed section
      const inp = phone.locator(`.hm-split.hm-open .hm-detail :is(${FIELD.replace(/:visible/g, '')}), #spDialog.ui-sheet-dlg :is(${FIELD.replace(/:visible/g, '')})`).filter({ visible: true }).first();
      if (await inp.count()) {
        const tag = await inp.evaluate(e => e.tagName);
        if (tag === 'SELECT') { await inp.focus(); await phone.keyboard.press('ArrowDown'); }     // keys, not selectOption: dirty tracking ignores untrusted events
        else { await inp.click(); await phone.keyboard.type('x'); }
        await phone.goBack();
        const asked = await confirmAsked(phone);
        if (asked) { await phone.click('#uiConfirm button[value=no]'); await phone.waitForTimeout(800); }
        const kept = (await sheetOpen(phone)) > 0;
        r.c = asked && kept ? 'pass' : `FAIL(asked=${asked} kept=${kept})`;
      } else r.c = 'n/a';
      // (d) an immediate-save control (data-nodirty) must not ask on Back; Inbox: the "Ai xử lý" select
      if (hash === '#/') {
        if (await sheetOpen(phone) === 0) { await phone.locator(row).first().click(); await phone.waitForTimeout(1000); }
        const load = phone.locator('.hm-split.hm-open [data-home-load-people]');
        if (await load.count()) { await load.click(); await phone.waitForTimeout(1500); }
        const sel = phone.locator('.hm-split.hm-open [data-home-assign]');
        if (await sel.count()) {
          await sel.focus(); await phone.keyboard.press(await sel.evaluate(e => e.selectedIndex === e.options.length - 1 ? 'ArrowUp' : 'ArrowDown'));
          const flagged = await phone.evaluate(() => uiDirty);      // read before the save re-renders the detail (a re-render would hide a wrong flag)
          await phone.waitForTimeout(1500);
          await phone.goBack(); const asked = await confirmAsked(phone);
          r.d = !flagged && !asked && !(await sheetOpen(phone)) ? 'pass' : `FAIL(flagged=${flagged} asked=${asked})`;
          if (asked) await phone.click('#uiConfirm button[value=yes]');
        } else r.d = 'FAIL no assign select';
      }
      await closeSheet(phone).catch(() => {});
      const still = await sheetOpen(phone);
      const st = await phone.evaluate(() => history.state && history.state.uiSheet);
      r.b = !still && !st ? 'pass' : `FAIL(open=${still} uiSheet=${st} url=${phone.url()})`;
    } catch (e) { r.b = 'FAIL ' + e.message.split('\n').slice(0, 6).join(' / '); }
    res.push(r);
  }
  await b.close();
  console.log('page'.padEnd(24), 'wide | phone-sheet | phone-dirty (c) | immediate-save (d)');
  for (const r of res) console.log(r.page.padEnd(24), r.a, '|', r.b, '|', r.c, '|', r.d);
  const ranC = res.filter(r => r.c === 'pass').length;
  console.log(`pages: ${res.length}, dirty check (c) ran on ${ranC}`);
  if (!res.length) { console.error('--only matched no page'); process.exit(1); }
  process.exit(res.some(r => [r.a, r.b, r.c, r.d].some(x => x.startsWith('FAIL'))) || (!only && ranC === 0) ? 1 : 0);
})();
