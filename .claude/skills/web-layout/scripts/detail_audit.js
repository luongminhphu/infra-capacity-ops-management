// ICO list -> detail audit (P1c): wide = right pane (row click keeps list scroll, no dialog); phone = full-screen sheet,
// Back closes it and asks first when a field in it was edited.
// Columns: wide (pane + scroll + hash) | phone-sheet | phone-dirty (c) | immediate-save (d) | keys (J twice = two rows, a row is selected on entry)
// | back (Back + redraw: sheet stays closed, URL back to the list) | deep (a link with the selection opens the sheet on a phone)
// | outside (i) = a deep link to an item that is not in the list (PAGES[5] = outHash; '-' without it): wide = the pane has content, no row selected, `.ui-out-of-list` shown; phone = the sheet opens
// | (j) = rollout only: Đánh dấu… inside the phone sheet keeps the sheet open; (i) also clicks Xoá lọc in the sheet (sheet stays, history grows by at most 1)
// | frame (h) = the one list -> detail frame (MASTER §6): a verdict before the split, every search box has a visible label, the row opened on entry has the
//   worst level of the list, on a phone the Back button is under half the sheet width and Trước / Sau are there.
// SKIP(no data) = the demo has fewer than 2 rows for this page (seed it: run_demo.sh + seed_spend.py), never a silent pass.
// usage: ICO_PASS=... node .claude/skills/web-layout/scripts/detail_audit.js [--shots dir]
// Needs a running demo (run_demo.sh) and Playwright. Exit code 1 when a check fails.
const { chromium } = require('playwright');
const BASE = process.env.ICO_URL || 'http://localhost:8765';
const PASS = process.env.ICO_PASS;
if (!PASS) { console.error('set ICO_PASS'); process.exit(2); }
const shots = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null;
// page, row selector, detail selector of the right pane (wide), hash parameter that must carry the selection (null = page writes none),
// 5th = list keys / default selection / Back / deep link are checked (false: the Finance lists still to do; their sheet is #spDialog)
// 6th (optional) = outHash, a deep link to an item outside the default list filter (needs seed_demo.py data)
const PAGES = [
  ['#/', '#homeMount .hm-row', '#homeMount .hm-detail', 'item', true],
  ['#/incidents', '#incList .hm-row', '#incDetail', 'id', true],
  ['#/assets/racks', '#rkList .hm-row', '#racksMount .hm-detail', 'id', true],
  ['#/backup/clients', '#bkClientList .hm-row', '#bkClientDetail', 'sel', true],
  ['#/health', '#infraList .hm-row', '#infraDetail', 'ds', true],
  ['#/health/alarms', '#infraList .hm-row', '#infraDetail', 'alarm', true],
  ['#/capacity/contention', '#ctList .hm-row', '#ctDetail', 'sel', true],
  ['#/capacity/compliance', '#complianceList .hm-row', '#complianceDetail', 'code', true, '#/capacity/compliance?code=OVP-A7D2A'],
  ['#/backup/appliance', '#bkaIssueList .hm-row', '#bkaIssueDetail', 'i', true],
  ['#/backup/dr', '#drList .hm-row', '#drDetail', 'sys', true],
  ['#/assets/dc', '#dcList .hm-row', '#dcDetail', 'id', true],
  ['#/assets/xcheck?tab=findings', '#xcList .hm-row', '#xcDetail', 'code', true],
  ['#/budget/plan', '#bpList .hm-row', '.sp-detail', 'line', true],
  ['#/procure', '#vdList .hm-row', '.sp-detail', 'vendor', true],
  ['#/health/servers', '#hwList .hm-row', '#hwDetail', 's', true, '#/health/servers?status=crit&s=ome-demo&d=96311'],
  ['#/security/ransomware', '#rwList .hm-row', '#rwDetail', 'id', true, '#/security/ransomware?q=core&id=2'],
  ['#/incidents/rollout', '#roList .hm-row', '#roDetail', 'id', true],
  ['#/incidents/changes', '#chgList .hm-row', '#chgDetail', 'sel', true],
  ['#/systems', '#osList .hm-row', '#osDetail', 'id', true, '#/systems?id=5'],
  ['#/demand', '#itsmList .hm-row', '#itsmDetail', 'id', true, '#/demand?id=59'],
  ['#/budget/opex', '.sp-split [role="option"]', '.sp-detail', null, false],
  ['#/contracts', '.sp-split [role="option"]', '.sp-detail', null, false],
  ['#/contracts/payments', '.sp-split [role="option"]', '.sp-detail', null, false],
];
// the nearest scrollable ancestor of the list rows (null when the list does not scroll)
const SCROLLER = (sel) => `(() => { const r = document.querySelector(${JSON.stringify(sel)}); let e = r && r.parentElement; while (e && e.scrollHeight <= e.clientHeight + 1) e = e.parentElement; return e && e !== document.documentElement && e !== document.body ? e : null; })()`;
// a fresh page state (the SPA keeps what an earlier visit selected): enter the hash, reload, wait for the list
const enter = async (p, hash, row) => { await p.goto(BASE + '/' + hash); await p.reload(); await p.waitForSelector(row, { timeout: 8000 }).catch(() => {}); await p.waitForTimeout(1500); };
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
  for (const [hash, row, det, selParam, full, outHash] of PAGES) {
    if (only && !only.includes(hash)) continue;
    const r = { page: hash, a: '-', b: '-', c: '-', d: '-', e: '-', f: '-', g: '-', h: '-', i: '-', j: '-', k: '-' };
    let deepHash = '';
    const hf = [];      // failures of the frame check (h)
    let sauSkip = false;
    if (full) try {      // (e) a row is selected on entry; J pressed twice moves two rows (the key goes to the focused row, not only to the list)
      await enter(wide, hash, row);
      const n = await wide.locator(row).count();
      if (n < 2) r.e = 'SKIP(no data)';
      else {
        const idx = () => wide.evaluate((rs) => [...document.querySelector(rs).closest('[role=listbox]').querySelectorAll('[role=option]')].findIndex(o => o.getAttribute('aria-selected') === 'true'), row);
        const i0 = await idx();
        await wide.evaluate((rs) => document.querySelector(rs).closest('[role=listbox]').focus(), row);
        const steps = Math.min(2, n - 1 - i0);      // a list of two rows (the demo's Flex issues) can only step once
        for (let k = 0; k < steps; k++) { await wide.keyboard.press('j'); await wide.waitForTimeout(900); }
        const i2 = await idx();
        r.e = i0 >= 0 && steps > 0 && i2 === i0 + steps ? `pass${steps < 2 ? '(1 step, 2 rows)' : ''}` : `FAIL(start=${i0} rows=${n} after${steps}J=${i2})`;
      }
    } catch (e) { r.e = 'FAIL ' + e.message.split('\n')[0]; }
    if (full) try {      // (h) frame on a wide screen: verdict first, labelled search, the worst row is the open one
      await enter(wide, hash, row);
      const m = await wide.evaluate((rs) => {
        const first = document.querySelector(rs); if (!first) return null;
        const split = first.closest('.hm-split, .sp-split'), v = document.querySelector('#mainContent .verdict');
        const labelled = [...document.querySelectorAll('#mainContent input[type=search]')].filter(i => i.offsetParent).every(i => {
          const l = i.closest('label'); if (!l) return false;
          return [...l.childNodes].some(n => n !== i && (n.nodeType === 3 ? n.textContent.trim() : n.nodeType === 1 && !n.classList.contains('sr-only') && !n.contains(i) && n.textContent.trim()));
        });
        const rank = (o) => { const g = o.querySelector('.hm-lv'); const c = g && [...g.classList].find(x => /^lv-/.test(x)); return c ? { crit: 0, bad: 1, warn: 2, ok: 3, na: 4 }[c.slice(3)] ?? 9 : null; };
        const opts = [...first.closest('[role=listbox]').querySelectorAll('[role=option]')], ranks = opts.map(rank).filter(x => x !== null);
        const sel = opts.find(o => o.getAttribute('aria-selected') === 'true');
        return { verdict: !!(split && v && (v.compareDocumentPosition(split) & Node.DOCUMENT_POSITION_FOLLOWING)), labelled,
          worst: !ranks.length || (sel && rank(sel) === Math.min(...ranks)), hasSel: !!sel };
      }, row);
      if (!m) hf.push('no list');
      else { if (!m.verdict) hf.push('no verdict before the split'); if (!m.labelled) hf.push('search without a visible label'); if (!m.hasSel) hf.push('no row selected on entry'); else if (!m.worst) hf.push('the open row is not the worst'); }
    } catch (e) { hf.push(e.message.split('\n')[0]); }
    if (outHash) try {      // (i) deep link to an item outside the list: wide shows it with no row selected; phone opens the sheet
      await wide.goto(BASE + '/' + outHash); await wide.reload(); await wide.waitForSelector(row, { timeout: 8000 }).catch(() => {}); await wide.waitForTimeout(2500);
      const m = await wide.evaluate((d) => ({ text: ((document.querySelector(d) || {}).innerText || '').trim().length, sel: document.querySelectorAll('.hm-row[aria-selected="true"]').length, note: document.querySelectorAll('.ui-out-of-list').length }), det);
      await phone.goto('about:blank'); await phone.goto(BASE + '/' + outHash); await phone.waitForTimeout(3500);      // a fresh load: a hash step out of a page with an open sheet races the reload (the sheet's Back lands first)
      const sheet = await sheetOpen(phone);
      r.i = m.text > 0 && !m.sel && m.note && sheet ? 'pass' : `FAIL(text=${m.text} selected=${m.sel} note=${m.note} sheet=${sheet})`;
      if (r.i === 'pass') {      // "Xoá lọc" inside the sheet: the sheet stays open and the click adds at most one history entry
        const clear = phone.locator('.hm-split.hm-open .ui-out-of-list button');
        const shared = (await phone.locator('.hm-split.hm-open .ui-out-of-list').innerText()).includes('bộ lọc chung');      // the shared filter hides it: a note, no button
        if (!(await clear.count())) { if (!shared) r.i = 'FAIL(no Xoá lọc button and no shared-filter note in the sheet)'; }
        else {
          const h0 = await phone.evaluate(() => history.length);
          await clear.first().click(); await phone.waitForTimeout(2500);
          const open2 = await sheetOpen(phone), h1 = await phone.evaluate(() => history.length);
          if (!open2 || h1 - h0 > 1) r.i = `FAIL(Xoá lọc: sheet=${open2} history +${h1 - h0})`;
        }
      }
    } catch (e) { r.i = 'FAIL ' + e.message.split('\n')[0]; }
    if (outHash) try {      // (k) warm: the page was shown, the user went elsewhere in the app and follows the link: that item, no row selected (not the first row)
      await enter(wide, hash, row);
      await wide.evaluate(() => { location.hash = '#/'; }); await wide.waitForTimeout(2000);
      await wide.evaluate((h) => { location.hash = h; }, outHash.replace(/^#/, '')); await wide.waitForTimeout(3500);
      const m = await wide.evaluate((d) => ({ text: ((document.querySelector(d) || {}).innerText || '').trim().length, sel: document.querySelectorAll('.hm-row[aria-selected="true"]').length, note: document.querySelectorAll('.ui-out-of-list').length }), det);
      r.k = m.text > 0 && !m.sel && m.note ? 'pass' : `FAIL(warm link: text=${m.text} selected=${m.sel} note=${m.note})`;
    } catch (e) { r.k = 'FAIL ' + e.message.split('\n')[0]; }
    if (hash === '#/capacity/compliance') try {      // (k2) the shared cluster filter changes while a finding is open: the first row is selected, no stale "Xoá lọc"
      await enter(wide, outHash, row);
      const n = await wide.evaluate(() => { const o = [...document.querySelectorAll('#filterCluster option')].filter(x => x.value !== 'all'); return o.length; });
      if (!n) r.k = 'SKIP(no cluster option)';
      else {
        let ok = false, last = '';
        for (let i = 1; i <= n && !ok; i++) {
          await wide.selectOption('#filterCluster', { index: i }); await wide.waitForTimeout(2500);
          const m = await wide.evaluate(() => ({ rows: document.querySelectorAll('#complianceList .hm-row').length, sel: document.querySelectorAll('.hm-row[aria-selected="true"]').length, note: document.querySelectorAll('.ui-out-of-list').length }));
          last = JSON.stringify(m);
          if (m.rows) ok = m.sel === 1 && !m.note;
          if (m.rows) break;
        }
        r.k = (r.k === 'pass' || r.k === '-') && ok ? 'pass' : `FAIL(${r.k} cluster filter: ${last})`;
        await wide.selectOption('#filterCluster', 'all'); await wide.waitForTimeout(1500);
      }
    } catch (e) { r.k = 'FAIL ' + e.message.split('\n')[0]; }
    if (hash === '#/incidents/rollout') try {      // (j) a save-now control inside the sheet (Đánh dấu…): the sheet stays open after the save redraws the page
      await enter(phone, hash, row);
      await phone.locator(row).first().click(); await phone.waitForTimeout(1200);
      const mark = phone.locator('.hm-split.hm-open select[data-ro-mark]').first();
      if (!(await mark.count())) r.j = 'FAIL(no Đánh dấu select: seed an active plan)';
      else {
        await mark.focus(); await phone.keyboard.press('ArrowDown');
        await phone.waitForSelector('#uiPrompt[open]', { timeout: 4000 });
        await phone.click('#uiPrompt button[value=yes]'); await phone.waitForTimeout(3000);
        const st = await phone.evaluate(() => history.state && history.state.uiSheet);
        r.j = (await sheetOpen(phone)) && st ? 'pass' : `FAIL(sheet closed after the mark: open=${await sheetOpen(phone)} uiSheet=${st})`;
      }
    } catch (e) { r.j = 'FAIL ' + e.message.split('\n')[0]; }
    try {
      await enter(wide, hash, row);
      const rows = wide.locator(row);
      if (await rows.count() < 2) throw Object.assign(new Error('<2 rows'), { skip: true });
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
      deepHash = await wide.evaluate(() => location.hash);
      const hashOk = !selParam || new RegExp('[?&]' + selParam + '=').test(deepHash);
      r.a = txt0 !== txt1 && before === after && !dlg && hashOk ? 'pass' : `FAIL(changed=${txt0 !== txt1} scroll ${before}->${after} dlg=${dlg} hash=${hashOk})`;
      if (!scrollable) r.a += '(no-scroll)';
    } catch (e) { r.a = e.skip ? 'SKIP(no data)' : 'FAIL ' + e.message.split('\n')[0]; }
    try {
      await enter(phone, hash, row);
      if (!(await phone.locator(row).count())) { r.b = 'SKIP(no data)'; res.push(r); continue; }
      await phone.locator(row).first().click(); await phone.waitForTimeout(1200);
      const m = await phone.evaluate(() => {
        const o = document.querySelector('.hm-split.hm-open .hm-detail'), d = document.querySelector('#spDialog.ui-sheet-dlg[open]');
        const e = o || d; if (!e) return null; const w = e.getBoundingClientRect();
        return { w: Math.round(w.width), h: Math.round(w.height) };
      });
      if (shots && (hash.endsWith('opex') || hash.endsWith('clients'))) await phone.screenshot({ path: `${shots}/sheet-${hash.replace(/[^a-z]/g, '')}-390.png` });
      if (!m || m.w < 390 || m.h < 800) throw new Error('no full-screen sheet ' + JSON.stringify(m));
      if (full) {      // (h) on a phone: Back is not stretched, Trước / Sau keep the sheet open
        const nb = await phone.evaluate(() => {
          const sh = document.querySelector('.hm-split.hm-open .hm-detail, #spDialog.ui-sheet-dlg[open]'), b = sh && sh.querySelector('.hm-back'), nav = sh ? [...sh.querySelectorAll('[data-ui-nav]')].filter(x => x.offsetParent) : [];
          return { back: b ? b.getBoundingClientRect().width / sh.getBoundingClientRect().width : null, nav: nav.length };
        });
        if (nb.back === null || nb.back > 0.5) hf.push(`back button ${nb.back === null ? 'missing' : Math.round(nb.back * 100) + '% of the sheet'}`);
        if (nb.nav !== 2) hf.push('no Trước / Sau in the sheet');
        else {
          const key = () => phone.evaluate(() => (document.querySelector('.hm-split.hm-open [role=option][aria-selected=true], #mainContent [role=option][aria-selected=true]') || {}).id || '');
          const k0 = await key();
          if ((await phone.locator(row).count()) < 2) sauSkip = true;      // one row: Sau is disabled, which is right
          else { await phone.locator('[data-ui-nav="1"]:visible').click(); await phone.waitForTimeout(1200);
            if (!(await sheetOpen(phone)) || (await key()) === k0) hf.push('Sau did not move to the next row with the sheet open'); }
        }
      }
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
      const keepEl = await phone.evaluate((sel) => { const e = document.querySelector(sel); window.__rowEl = e; window.__sy = scrollY; window.__dlgSheet = !!document.querySelector('#spDialog.ui-sheet-dlg[open]'); return !!e; }, row);
      await closeSheet(phone).catch(() => {});
      if (full && keepEl) {      // closing the sheet must not redraw the page (the list DOM is the same); a #spDialog sheet must not move its scroll either (a split sheet scrolls to its row on purpose)
        const same = await phone.evaluate(() => ({ connected: !!window.__rowEl && window.__rowEl.isConnected, dy: window.__dlgSheet ? Math.abs(scrollY - window.__sy) : 0 }));
        if (!same.connected || same.dy > 2) hf.push(`closing the sheet redrew the page (connected=${same.connected} scroll moved ${same.dy}px)`);
      }
      const still = await sheetOpen(phone);
      const st = await phone.evaluate(() => history.state && history.state.uiSheet);
      r.b = !still && !st ? 'pass' : `FAIL(open=${still} uiSheet=${st} url=${phone.url()})`;
      if (full && selParam) {      // (f) open, Back, redraw (what a filter / vCenter change / refresh does): the sheet stays closed and the URL is the list again
        const has = new RegExp('[?&]' + selParam + '=');
        await phone.locator(row).first().click(); await phone.waitForTimeout(1000);
        await closeSheet(phone).catch(() => {});
        const h1 = await phone.evaluate(() => location.hash);
        await phone.evaluate(() => renderActiveView()); await phone.waitForTimeout(2500);
        const open2 = await sheetOpen(phone), h2 = await phone.evaluate(() => location.hash);
        r.f = !open2 && !has.test(h1) && !has.test(h2) ? 'pass' : `FAIL(open=${open2} afterBack=${h1} afterRedraw=${h2})`;
        // (g) a link that carries the selection (the hash the wide page wrote) opens the sheet when the page is entered on a phone
        if (deepHash && has.test(deepHash)) {
          await phone.goto(BASE + '/' + deepHash); await phone.reload(); await phone.waitForTimeout(3500);
          const open3 = await sheetOpen(phone);
          r.g = open3 ? 'pass' : `FAIL(no sheet for ${deepHash})`;
          // the same link followed inside the running app (from the home page, no reload): the sheet must open as well
          await phone.goto(BASE + (hash === '#/' ? '/#/incidents' : '/#/')); await phone.reload(); await phone.waitForTimeout(2500);
          await phone.evaluate((h) => { location.hash = h; }, deepHash.replace(/^#/, ''));
          await phone.waitForTimeout(3500);
          if (r.g === 'pass' && !(await sheetOpen(phone))) r.g = `FAIL(no sheet after in-app link ${deepHash})`;
        } else r.g = 'FAIL no deep hash';
      }
    } catch (e) { r.b = 'FAIL ' + e.message.split('\n').slice(0, 6).join(' / '); }
    if (full) r.h = hf.length ? `FAIL(${hf.join('; ')})` : sauSkip ? 'SKIP(1 row: Sau disabled)' : 'pass';
    res.push(r);
  }
  await b.close();
  console.log('page'.padEnd(30), 'wide | phone-sheet | dirty (c) | immediate-save (d) | keys (e) | back (f) | deep link (g) | frame (h) | outside list + Xoá lọc (i) | save-now in sheet (j) | warm link / shared filter (k)');
  for (const r of res) console.log(r.page.padEnd(30), r.a, '|', r.b, '|', r.c, '|', r.d, '|', r.e, '|', r.f, '|', r.g, '|', r.h, '|', r.i, '|', r.j, '|', r.k);
  const skips = res.filter(r => Object.values(r).some(x => String(x).startsWith('SKIP'))).map(r => r.page);
  if (skips.length) console.log('SKIP(no data):', skips.join(', '));
  const ranC = res.filter(r => r.c === 'pass').length;
  console.log(`pages: ${res.length}, dirty check (c) ran on ${ranC}`);
  if (!res.length) { console.error('--only matched no page'); process.exit(1); }
  process.exit(res.some(r => [r.a, r.b, r.c, r.d, r.e, r.f, r.g, r.h, r.i, r.j, r.k].some(x => x.startsWith('FAIL'))) || (!only && ranC === 0) ? 1 : 0);
})();
