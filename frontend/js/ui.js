// @ts-check
/* =========================================================
   ui.js — shared building blocks of the super-app shell
   (docs/design/super-app.md §3): status pill (4 standard
   levels), inline status message, confirm / alert / prompt and
   generic dialogs, empty state, number / money / date formats,
   file downloads. Views must use these instead of their own
   copies (tests/test_frontend_markup.py guards alert / prompt /
   createObjectURL).
   Module helpers (bkPill, licSetStatus, spPill…) delegate here
   so every page looks and behaves the same.
   ========================================================= */

/* Status pill. tone: ok | warn | bad | crit | na (AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG / không áp dụng). */
/* "Đang lọc: … · Bỏ lọc" under a filter bar: what hides rows, with one way out. parts = plain words (falsy = skipped), attr = the page's reset hook. */
const uiFilterLine = (parts, attr) => { const p = parts.filter(Boolean); return p.length ? `<p class="cap-scope-note" role="status">Đang lọc: ${esc(p.join(' · '))} <button class="btn btn-ghost btn-sm" type="button" ${attr}>Bỏ lọc</button></p>` : ''; };

/* vCenter's built-in alarm names, said in Vietnamese; a custom alarm keeps its own name. */
const UI_ALARMS = { 'host hardware power status': 'Nguồn điện của host', 'host hardware fan status': 'Quạt của host', 'host hardware temperature status': 'Nhiệt độ host',
  'host hardware voltage': 'Điện áp host', 'host connection and power state': 'Host mất kết nối', 'host cpu usage': 'CPU host cao', 'host memory usage': 'RAM host cao',
  'datastore usage on disk': 'Datastore sắp đầy', 'virtual machine cpu usage': 'CPU của VM cao', 'virtual machine memory usage': 'RAM của VM cao' };
const uiAlarmName = (name) => UI_ALARMS[String(name).toLowerCase()] || name;

function uiPill(tone, label, title) {
  const t = /^[a-z][a-z0-9-]*$/.test(String(tone || '')) ? tone : 'na';   // ok | warn | bad | crit | na | prio-*
  return `<span class="pill ${t}">${esc(label)}</span>${uiTipFor(label, title)}`;
}

/* An explanation passed to a pill / tag becomes a ⓘ (MASTER §7: no `title` on what cannot take focus); none when it only
   repeats the visible text. */
function uiTipFor(label, title) {
  return title && !String(label).includes(String(title)) ? uiInfo(title, label) : '';
}

/* Step bar. steps: [{label, state: done|current|todo|optional|warn, note}] (spend/workflow.py or any flow). */
function uiFlow(steps, { label = 'Các bước' } = {}) {
  const cls = { done: 'done', current: 'cur', optional: 'opt', warn: 'warn' };
  return `<ol class="ui-flow" aria-label="${esc(label)}">${steps.map(s => {
    const mark = s.state === 'optional' ? ' <small>(tuỳ chọn)</small>' : s.state === 'done' ? '<span class="sr-only"> (xong)</span>' : s.state === 'warn' ? '<span class="sr-only"> (cần chú ý)</span>' : '';
    return `<li class="${cls[s.state] || 'todo'}"${s.state === 'current' ? ' aria-current="step"' : ''}><span>${esc(s.label)}${mark}</span>${s.note ? `<small>${esc(s.note)}</small>` : ''}</li>`;
  }).join('')}</ol>`;
}

/* ---------- List → detail (MASTER §6, audit FE-20): one keyboard model and one pane / dialog for every page ---------- */
const uiWide = () => matchMedia('(min-width: 1024px)').matches;
const uiPhone = () => matchMedia('(max-width: 639px)').matches;
/* Wide screens: open the selected item of a list, else the first. `paneSel` given → skip when the pane already shows that item. */
let uiShowLink = '';      // the ?code= the page was entered with: opened once even when the list lacks it (the opener says "Không tìm thấy"), never swapped for the first row
async function uiShowFirst(codes, selected, open, paneSel) {
  const link = uiShowLink;
  uiShowLink = '';
  const code = codes.includes(selected) || (link && link === selected) ? selected : codes[0];
  if (!uiWide() || !code) return;
  if (paneSel && $(`${paneSel} .ui-dhead .muted-sub`)?.textContent === code) return;
  await open(code);
}
/* The head of every list → detail pane (MASTER §6): title (a heading, level 3 under the page's level-2 panel title), muted sub line
   (vCenter / source / code), the level pill on its own line. title / sub / pillHtml are HTML: escape before passing. */
function uiDetailHead(title, sub, pillHtml, id) {
  return `<div class="ui-dhead"><div class="panel-title" role="heading" aria-level="3"${id ? ` id="${id}"` : ''}>${title}</div>
    ${sub ? `<p class="muted-sub">${sub}</p>` : ''}${pillHtml ? `<p class="ui-dhead-pill">${pillHtml}</p>` : ''}</div>`;
}
/* The one action bar of a detail (buttons and links, sticky at the bottom of a phone sheet); '' when there is none. */
const uiDetailActions = (html) => ((html || '').trim() ? `<div class="hm-d-actions">${html.trim()}</div>` : '');
/* The facts of a detail as a <dl class="sp-dl"> from [label, html] pairs: blank values ('' / null / '—') are left out and named once
   in "Chưa khai: a, b, c" (+ editHtml, e.g. an edit button), so a half-filled record does not read as a wall of dashes. */
function uiDl(pairs, editHtml = '') {
  const has = (v) => v !== null && v !== undefined && !['', '—'].includes(String(v).trim());
  const shown = pairs.filter(p => has(p[1])), missing = pairs.filter(p => !has(p[1])).map(p => esc(p[0]));
  return `<dl class="sp-dl">${shown.map(([t, v]) => `<div class="sp-dl-item"><dt>${t}</dt><dd>${v}</dd></div>`).join('')}</dl>
    ${missing.length ? `<p class="muted-sub">Chưa khai: ${missing.join(', ')}.${editHtml ? ` ${editHtml}` : ''}</p>` : ''}`;
}
/* The frame of every list → detail page (MASTER §6 "Trang danh sách → chi tiết"): verdict sentence first, then ONE card holding the
   title, the filter bar and the split; extra blocks (KPI, charts, tables) come after it. title / sub / bar / split are HTML. */
function uiListPage({ verdict = '', title, sub = '', actions = '', bar = '', split }) {
  return `${verdict}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${title}</div>
    ${sub ? `<p class="panel-sub">${sub}</p>` : ''}</div>${actions ? `<div class="panel-toolbar">${actions}</div>` : ''}</div>${bar}${split}</section>`;
}
/* The filter bar of that card: the search box always has its visible label "Tìm"; a list that has levels gets the "Chỉ mục cần xử lý"
   switch (issuesAttr = its data- attribute); extra = page-specific controls (HTML). */
/* A labelled <select> of a filter bar; options = ready <option> HTML. */
const uiSelectField = (id, label, options, cls = '') => `<label class="field"><span>${label}</span><select id="${id}"${cls ? ` class="${cls}"` : ''}>${options}</select></label>`;
/* A group of view chips, one pressed; items = [[value, ready HTML], …]. */
const uiViews = (attr, current, items, label = 'Chế độ xem') => `<div class="hm-views" role="group" aria-label="${esc(label)}">${items.map(([v, html]) => `<button class="hm-view" type="button" ${attr}="${esc(v)}" aria-pressed="${current === v}">${html}</button>`).join('')}</div>`;
function uiListBar({ qAttr, q = '', placeholder = '', issuesAttr = '', issues = false, extra = '' }) {
  return `<div class="ui-listbar"><label class="field"><span>Tìm</span><input type="search" ${qAttr} value="${esc(q)}" maxlength="120" placeholder="${esc(placeholder)}"></label>
    ${issuesAttr ? `<label class="infra-check"><input type="checkbox" ${issuesAttr}${issues ? ' checked' : ''}> Chỉ mục cần xử lý</label>` : ''}${extra}</div>`;
}
/* Phones: secondary filters, export and refresh sit in one closed "Bộ lọc và thao tác" row, so the list starts on the first screen. Wide
   screens get the HTML as it is. `active` = how many filters are on (shown on the row). Stays open across redraws of the same page. */
const uiFoldsOpen = new Set();
const uiFoldKey = (label) => `${location.hash.split('?')[0]}|${label}`;
function uiPhoneFold(html, { label = 'Bộ lọc và thao tác', active = 0 } = {}) {
  if (!html || !uiPhone()) return html || '';
  return `<details class="ui-fold" data-ui-fold="${esc(label)}"${uiFoldsOpen.has(uiFoldKey(label)) ? ' open' : ''}><summary>${esc(label)}${active ? ` <span class="ui-fold-n">${uiNumber(active)} đang bật</span>` : ''}</summary><div class="ui-fold-body">${html}</div></details>`;
}
document.addEventListener('toggle', (e) => {
  const d = /** @type {HTMLDetailsElement} */ (e.target);
  if (d.isConnected && d.matches('[data-ui-fold]')) uiFoldsOpen[d.open ? 'add' : 'delete'](uiFoldKey(d.dataset.uiFold));
}, true);

/* One action on many rows, one request after the other: every row is tried, a failure does not stop the rest.
   run(item) must throw when it failed; name(item) is what the user calls it. Resolves { done, failed: [item], text } (text for the toast). */
async function uiRunMany(items, run, { verb, noun = 'mục', name, progress }) {
  const done = [], failed = [], why = [];
  for (const it of items) {
    if (progress) progress(done.length + failed.length + 1, items.length);
    try { await run(it); done.push(it); } catch (err) { failed.push(it); why.push(`${name(it)} (${err.message})`); }
  }
  const text = `${verb} ${uiNumber(done.length)} ${noun}.${failed.length ? ` ${uiNumber(failed.length)} ${noun} lỗi, vẫn đang chọn: ${why.slice(0, 3).join('; ')}${why.length > 3 ? '…' : ''}` : ''}`;
  return { done, failed, text };
}
/* Top of a phone sheet: "Về danh sách" (backAttr = the page's own data- hook) and Trước / Sau, which open the previous / next row of the
   list and keep the sheet open (like J / K). Hidden on wide screens. */
function uiSheetBar(backAttr, label = 'Về danh sách') {
  return `<div class="ui-sheet-bar"><button class="btn btn-ghost btn-sm hm-back ui-sheet-back" type="button" ${backAttr}><i data-lucide="arrow-left"></i>${esc(label)}</button>
    <span class="ui-sheet-nav" role="group" aria-label="Chuyển dòng"><button class="btn btn-ghost btn-sm" type="button" data-ui-nav="-1" aria-label="Dòng trước"><i data-lucide="arrow-up"></i>Trước</button>
    <button class="btn btn-ghost btn-sm" type="button" data-ui-nav="1" aria-label="Dòng sau"><i data-lucide="arrow-down"></i>Sau</button></span></div>`;
}
document.addEventListener('click', async (e) => {
  const b = /** @type {Element} */ (e.target).closest('[data-ui-nav]');
  if (!b) return;
  const split = b.closest('.hm-split');
  const lb = split ? split.querySelector('[role="listbox"]') : [...document.querySelectorAll('#mainContent [role="listbox"]')].find(x => /** @type {HTMLElement} */ (x).offsetParent);
  if (!lb) return;
  const rows = [...lb.querySelectorAll('[role="option"]')], i = rows.findIndex(r => r.getAttribute('aria-selected') === 'true');
  const to = /** @type {HTMLElement|undefined} */ (rows[i + Number(/** @type {HTMLElement} */ (b).dataset.uiNav)]);
  if (to && i >= 0 && await uiMayCloseDialog()) to.click();      // typed text in the sheet is asked about, like closing it
});
/* Trước / Sau stay disabled at the first / last row; re-synced whenever the list or its selection changes. */
function uiNavSync() {
  document.querySelectorAll('.ui-sheet-nav').forEach((nav) => {
    const split = nav.closest('.hm-split');
    const lb = split ? split.querySelector('[role="listbox"]') : [...document.querySelectorAll('#mainContent [role="listbox"]')].find(x => /** @type {HTMLElement} */ (x).offsetParent);
    const rows = lb ? [...lb.querySelectorAll('[role="option"]')] : [], i = rows.findIndex(r => r.getAttribute('aria-selected') === 'true');
    // a dialog sheet pages through the list only when it shows the selected row of the page's own list
    const dlg = /** @type {HTMLElement|null} */ (nav.closest('#spDialog'));
    /** @type {HTMLElement} */ (nav).hidden = !lb || i < 0 || (!!dlg && !dlg.dataset.inList);
    nav.querySelectorAll('[data-ui-nav]').forEach((b) => {
      const off = i < 0 || i + Number(/** @type {HTMLElement} */ (b).dataset.uiNav) < 0 || i + Number(/** @type {HTMLElement} */ (b).dataset.uiNav) >= rows.length;
      /** @type {HTMLButtonElement} */ (b).disabled = off; b.setAttribute('aria-disabled', String(off));
    });
  });
}
let uiNavTimer = 0;
new MutationObserver(() => { cancelAnimationFrame(uiNavTimer); uiNavTimer = requestAnimationFrame(() => { uiNavSync(); uiRowFold(); }); })
  .observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['aria-selected'] });
/* Phones: `<table class="table-stack" data-fold="3">` shows the first 3 cells of a row, the rest open with "Xem thêm" (a row of 9
   labelled lines was 200-300 px tall). `td[data-fold-keep]` always shows. Nothing is hidden on wide screens. */
function uiRowFold() {
  if (!matchMedia('(max-width: 599px)').matches) return;      // the width at which .table-stack stacks
  document.querySelectorAll('table.table-stack[data-fold] > tbody > tr:not([data-folded])').forEach((/** @type {HTMLTableRowElement} */ tr) => {
    tr.dataset.folded = '';
    const rest = [...tr.cells].slice(Number(tr.closest('table').dataset.fold)).filter(td => !td.matches('[data-fold-keep], .stack-actions') && td.textContent.trim()
      && !td.querySelector('.pill.warn, .pill.bad, .pill.crit, input, select, textarea, button'));      // a bad level or something to fill in is never folded away
    if (rest.length < 2) return;      // hiding one line saves nothing
    rest.forEach(td => td.classList.add('fold-x'));
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'btn-link fold-btn'; b.dataset.uiFoldRow = ''; b.setAttribute('aria-expanded', 'false');
    b.textContent = 'Xem thêm';
    b.insertAdjacentHTML('beforeend', `<span class="sr-only"> ${esc(tr.cells[0].textContent.trim().slice(0, 60))}</span>`);
    tr.append(Object.assign(document.createElement('td'), { className: 'fold-cell' }));      // last: column indexes (sorting) stay as they were
    tr.lastElementChild.append(b);
  });
}
document.addEventListener('click', (e) => {
  const b = /** @type {Element} */ (e.target).closest('[data-ui-fold-row]');
  if (!b) return;
  e.stopPropagation();
  const open = b.closest('tr').classList.toggle('fold-open');
  b.setAttribute('aria-expanded', String(open)); b.firstChild.nodeValue = open ? 'Thu gọn' : 'Xem thêm';
}, true);
/* pill (HTML, optional): the level / warning words of the head, under the title. A blank code leaves the sub line out. */
function uiPaneOrDialog(paneSel, title, code, body, actions, pill, selParam = '') {
  const pane = $(paneSel);
  if (pane && uiWide()) {
    if (!$('#spDialog').open) $('#spDialogBody').innerHTML = '';
    const render = () => {
      pane.innerHTML = `${uiDetailHead(title, esc(code), pill, 'spPaneTitle')}${uiDetailActions(actions)}
        <p class="src-result" id="spPaneMsg" role="status"></p>
        <div class="sp-dialog-body">${body}</div>`;
      refreshIcons();
    };
    render();
    return pane;
  }
  const dlg = $('#spDialog');            // a sheet like the inbox's: full screen, the same head and sticky action bar as .hm-detail, "Về danh sách", one history entry, Back closes it
  if (!dlg.open) dlg._ret = document.activeElement;
  const sheet = uiSheetMode();            // wide pages without a pane keep the modal (× in its head)
  uiPanelDialog(sheet || !code ? title : `${esc(code)} — ${title}`, body, actions);
  dlg.classList.add('ui-sheet-dlg');
  const mount = $('#spDialogBody');
  if (sheet) {
    mount.querySelector('.src-dialog-head').outerHTML = `${uiSheetBar('data-sp-close')}
      ${uiDetailHead(title, esc(code), pill, 'spDialogTitle')}`;
    mount.querySelector('.src-dialog-actions').outerHTML = uiDetailActions(`<span class="ui-dirty">Có thay đổi chưa lưu</span>${actions || ''}`) || '';
    refreshIcons();
    mount.querySelector('.ui-sheet-back').focus({ preventScroll: true });
  }
  if (!dlg.dataset.sheetId) { dlg.dataset.sheetId = String(++uiHist.sheet); uiPush({ uiSheet: uiHist.sheet }, location.href); }
  if (sheet) dlg.dataset.inList = pane ? '1' : '';
  if (sheet && selParam) dlg.dataset.selParam = selParam;      // selection params (written before this push) are dropped when the sheet closes
  return $('#spDialogBody');
}

/* History bookkeeping, one gate for the whole app. Every entry we create carries `state.idx` (rising; kept by replaceState),
   so "stay" after a Back / Forward / link step goes back with history.go(stable - idx) instead of pushing a copy.
   `stable` = idx of the position last let through (survives several steps while asking), `url` = its hash (restore events carry the same hash: ignored). */
const uiHist = { clearSel: '', idx: (history.state && history.state.idx) || 0, stable: 0, url: location.hash, sheet: (history.state && history.state.uiSheet) || 0, asking: false };
uiHist.stable = uiHist.idx;
if (!history.state || history.state.idx == null) history.replaceState({ ...history.state, idx: uiHist.idx }, '');
function uiPush(state, url, replace) {
  if (replace) history.replaceState({ ...state, idx: uiHist.idx }, '', url);
  else { history.pushState({ ...state, idx: uiHist.idx + 1 }, '', url); uiHist.idx += 1; }
  uiHist.stable = uiHist.idx; uiHist.url = location.hash;
}
const uiRestore = () => { if (uiHist.stable !== uiHist.idx) history.go(uiHist.stable - uiHist.idx); };

/* Below 1024 px a list → detail split opens its detail as a full-screen sheet (MASTER §1.3): focus its back button;
   closing returns focus to the selected row of the list. One mechanism for the inbox and the incident list. */
function uiSheet(split, on) {
  if (!split) return;
  const detail = split.querySelector('.hm-detail');
  if (on && detail && !detail.dataset.dirtyBound) { detail.dataset.dirtyBound = '1'; uiTrackDirty(detail); }
  if (on) uiMarkClean();      // opening, or another row loaded into the open sheet: a fresh detail starts clean
  // typed edits inside the sheet (the single flag uiDirty): ask before any close (button, Esc); popstate asks for the Back gesture
  if (!on && uiDirty) { uiMayLeave().then(ok => { if (ok) uiSheetClean(split); }); return; }
  uiSheetClose(split, on);
}
const uiSheetClean = (split) => { uiMarkClean(); uiSheetClose(split, false); };
function uiSheetClose(split, on) {
  // opening pushes one history entry (same URL: no hashchange, no re-render) tagged with the sheet's id; closing goes back
  // through it, so the phone's Back gesture and the "Về danh sách" button take the same path (popstate below)
  if (on && !split.classList.contains('hm-open')) { split.dataset.sheetId = String(++uiHist.sheet); uiPush({ uiSheet: uiHist.sheet }, location.href); }
  if (!on && history.state && split.dataset.sheetId && String(history.state.uiSheet) === split.dataset.sheetId) { history.back(); return; }
  uiSheetSet(split, on);
}
function uiSheetSet(split, on) {
  split.classList.toggle('hm-open', on);
  const detail = split.querySelector('.hm-detail');
  if (on) {
    // focus the back button; a detail that fills in later (loading → content) replaces it, so take the focus again from the new one
    const go = () => { const b = split.querySelector('.hm-back'); if (b) b.focus({ preventScroll: true }); return !!b; };
    if (!detail) return;
    go();
    const mo = new MutationObserver(() => {
      const a = /** @type {Element} */ (document.activeElement);
      if (!split.classList.contains('hm-open')) mo.disconnect();
      else if (!detail.contains(a) && !a.closest('dialog')) go();
    });
    mo.observe(detail, { childList: true });
    setTimeout(() => mo.disconnect(), 4000);
    return;
  }
  // a phone's list URL carries no selection (data-sel-param="ds,alarm"): Back must land on the list, and a redraw must not reopen the sheet
  if (uiSheetMode() && split.isConnected) uiClearSel(split.dataset.selParam);
  const sel = /** @type {HTMLElement|null} */ (split.querySelector('.hm-row[aria-selected="true"]')), lb = /** @type {HTMLElement|null} */ (split.querySelector('.hm-rows'));
  if (sel) { sel.scrollIntoView({ block: 'center' }); sel.tabIndex = -1; sel.focus({ preventScroll: true }); }
  else if (lb) lb.focus();
}
/* A page that redraws its split (filter, refresh) while a phone sheet is open: call before the redraw, call the result after it
   (the new split must hold the selected row, or pass still = true when its pane shows an item outside the list, D7). Keeps the sheet
   and its history entry; with nothing left to show, closes the entry and drops the selection from the list URL. */
function uiSheetKeep(mount) {
  const o = /** @type {HTMLElement|null} */ (mount.querySelector('.hm-split.hm-open')), id = o && o.dataset.sheetId;
  if (!id || !history.state || String(history.state.uiSheet) !== id) return () => {};
  const selParam = o.dataset.selParam || '';
  return (still = false) => {
    if (!history.state || String(history.state.uiSheet) !== id) return;      // the user stepped back while the page reloaded: nothing to reopen or undo
    const s = /** @type {HTMLElement|null} */ (mount.querySelector('.hm-split'));
    if (s && (still || s.querySelector('.hm-row[aria-selected="true"]'))) { s.dataset.sheetId = id; uiSheetSet(s, true); }
    else { uiHist.clearSel = selParam; history.back(); }      // popstate drops ?id= from the list entry
  };
}
/* Selection of a list → detail page in the hash (?ds=…). One rule on a phone: a page entered with the selection in the URL opens
   its sheet (the page passes open = true); only uiListPick (no parameter) leaves the sheet closed. The hash is written only while a sheet
   is open or being opened (open = a pick by the user), never by a quiet redraw. */
function uiSelHash(params, open) {
  if (uiSheetMode() && !open && !document.querySelector('.hm-split.hm-open')) return;
  uiSetHashParams(params);
}
/* A page entered with a selection in the URL: bring its list → detail split into view once (wide screens; a phone opens the sheet). */
function uiRevealSplit(mount) { if (uiWide()) mount.querySelector('.hm-split')?.scrollIntoView({ block: 'start' }); }
/* Key to show when a list → detail page is drawn: the current one while it is still in the list, else on a wide screen the first
   option (the pane is never left empty beside a list); '' when there is none. A phone never opens a sheet by itself. */
function uiListPick(listSel, keyAttr, cur) {
  const keys = [...document.querySelectorAll(`${listSel} [role="option"]`)].map(o => /** @type {HTMLElement} */ (o).dataset[keyAttr]);
  return keys.includes(String(cur)) ? String(cur) : uiWide() ? keys[0] || '' : '';
}
/* D7: a key in the URL that is not in the (filtered) list → the pane still shows that item, no row is selected and uiListPick is not called on the first draw;
   put this note above the pane. The page handles the click on the element carrying clearAttr (e.g. 'data-xx-clear'); clearAttr '' = the page's own filters are not the cause (shared scope filter): note only. */
function uiOutOfList(clearAttr) {
  return `<div class="ui-out-of-list">${uiNote(clearAttr ? 'Mục này không nằm trong bộ lọc hiện tại.' : 'Mục này nằm ngoài bộ lọc chung đang chọn.')}${clearAttr ? `<button class="btn btn-ghost btn-sm" type="button" ${clearAttr}>Xoá lọc</button>` : ''}</div>`;
}
/* Head of a list → detail page entry (one rule for every page): 'deep' when the URL names another item than the open one (a link from elsewhere), or a link still being drawn
   (st.link stays set until that draw ran, so a render that starts meanwhile stays deep); else 'pick'. force = the link also sets a filter. Writes the key into st[keyField]. */
function uiListEntry(st, id, keyField = 'sel', force = false) {
  const how = id && (force || id !== st[keyField] || st.link === id) ? 'deep' : 'pick';
  if (how === 'deep') st.link = id;
  if (id) st[keyField] = id;
  return how;
}
/* Tail of a list → detail redraw: choose the key (pick = keep or first on a wide screen), mark its row, hand the phone sheet back
   (still = the key is outside the list, D7). Returns the key to open; '' = nothing to show. */
function uiListSettle(listSel, keyAttr, cur, pick, keep) {
  const key = pick ? uiListPick(listSel, keyAttr, cur) : String(cur || '');
  uiListSelect(listSel, keyAttr, key);
  keep(!!key && !document.querySelector(`${listSel} [role="option"][aria-selected="true"]`));
  return key;
}
/* Head of a list → detail open: mark the row, write the selection to the URL, open the phone sheet. Returns {box, out, bar} or null when the page is gone.
   opt = { detail, list, attr, key, params, open, focus, back } (selectors / data attribute names / the back button attribute). */
function uiPaneOpen(opt) {
  const box = $(opt.detail);
  if (!box) return null;
  uiListSelect(opt.list, opt.attr, opt.key, opt.focus);
  uiSelHash(opt.params, opt.open);
  const split = box.closest('.hm-split'), out = !split.querySelector('.hm-row[aria-selected="true"]');
  if (uiSheetMode() && opt.open) uiSheet(split, true);
  return { box, out, bar: uiSheetBar(opt.back) };
}
/* Debounced search box: redraw after 300 ms, then give the rebuilt input (same id) its focus and caret back. holder keeps the timer. */
function uiSearchRedraw(holder, input, redraw) {
  const id = input.id;
  clearTimeout(holder.t);
  holder.t = setTimeout(() => { const pos = input.selectionStart; redraw(); const el = document.getElementById(id); if (el) { el.focus(); el.setSelectionRange(pos, pos); } }, 300);
}
document.addEventListener('keydown', (e) => {     // list keys typed on the page go to the visible list (the hint row promises it)
  if (e.ctrlKey || e.metaKey || e.altKey || !/^[jkehn]$/i.test(e.key)) return;
  // the page title holds the focus after a menu click; isTrusted: never react to the event sent on below
  const at = /** @type {HTMLElement} */ (e.target), pane = /^[jk]$/i.test(e.key) && uiWide() && !at.matches('input,select,textarea,[role="listbox"] *') && at.closest('.hm-split > .hm-detail');      // J / K go on from a button of the detail
  if (!e.isTrusted || !pane && ![document.body, document.documentElement, $('#pageTitle')].includes(at)) return;
  const lb = pane ? pane.parentElement.querySelector('[role="listbox"]') : [.../** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('#mainContent [role="listbox"]'))].find(x => x.offsetParent);
  if (!lb || document.querySelector('dialog[open]')) return;
  e.preventDefault();
  lb.focus();
  lb.dispatchEvent(new KeyboardEvent('keydown', { key: e.key, bubbles: true, cancelable: true }));
});
document.addEventListener('keydown', (e) => {     // Esc closes a phone sheet, for every list → detail page
  if (e.key !== 'Escape') return;
  const t = /** @type {Element} */ (e.target);
  const open = t.closest && t.closest('.hm-split.hm-open');
  if (open) { e.preventDefault(); uiSheet(open, false); }
});
window.addEventListener('popstate', async (e) => {
  const st = e.state, sid = st && st.uiSheet != null ? String(st.uiSheet) : '';
  if (st && st.idx != null) uiHist.idx = st.idx;
  if (uiHist.clearSel) { uiClearSel(uiHist.clearSel); uiHist.clearSel = ''; }      // a phone dialog sheet closed by a button: its entry is gone, drop its selection
  const open = /** @type {HTMLElement|null} */ (document.querySelector('.hm-split.hm-open'));
  if (open && open.dataset.sheetId !== sid) {
    // a dialog (a form opened from the sheet) is on top: Back closes it, the sheet stays
    const top = /** @type {HTMLDialogElement|undefined} */ ([...document.querySelectorAll('dialog[open]')].find(d => !(d.id === 'spDialog' && /** @type {HTMLElement} */ (d).dataset.sheetId)));
    if (top && location.hash === uiHist.url) {
      uiHist.asking = true;
      const ok = await uiMayCloseDialog();
      uiHist.asking = false;
      if (ok) top.close();
      uiRestore();
      return;
    }
    if (uiDirty && location.hash === uiHist.url) {
      uiHist.asking = true;
      const ok = await uiConfirmDiscard();
      uiHist.asking = false;
      if (!ok) { uiRestore(); return; }
      uiMarkClean();
    }
    // a link in the sheet to another page / item: just drop the sheet; clearing the selection would rewrite the NEW hash
    // (and the hashchange would then think it is our own restore and never navigate)
    if (uiSameSans(location.hash, uiHist.url, open.dataset.selParam)) uiSheetSet(open, false);
    else open.classList.remove('hm-open');
  }
  // phone Finance detail (#spDialog) shares the mechanism; a step that also changes the page is asked by the hashchange handler
  const dlg = $('#spDialog');
  if (dlg && dlg.open && dlg.dataset.sheetId && dlg.dataset.sheetId !== sid && uiSameSans(location.hash, uiHist.url, dlg.dataset.selParam)) {
    if (uiDirty) {
      uiHist.asking = true;                 // the hashchange of the same step must not ask / restore a second time
      const ok = await uiConfirmDiscard();
      uiHist.asking = false;
      if (!ok) { uiRestore(); return; }
    }
    uiClearUnsaved(); delete dlg.dataset.sheetId; uiClearSel(dlg.dataset.selParam); dlg.close();
  }
  if (!uiHist.asking && location.hash === uiHist.url) uiHist.stable = uiHist.idx;     // a sheet step: accepted
});
const UI_SHEET_MQ = matchMedia('(max-width:1023px)');
const uiSheetMode = () => UI_SHEET_MQ.matches;

/* Cross-fade a DOM swap (View Transitions) unless unsupported or reduced motion; resolves once the swap has run. */
function uiViewSwap(swap) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) { swap(); return Promise.resolve(); }
  const t = document.startViewTransition(swap);
  t.ready.catch(() => {});          // a newer swap mid-transition skips this one: not an error
  return t.updateCallbackDone;
}

/* Vietnamese labels for vCenter power state / VMware Tools status (mirrored by backend routers/export.py). */
const UI_POWER_LABEL = { 'Powered On': 'Bật', 'Powered Off': 'Tắt', Suspended: 'Tạm dừng' };
const UI_TOOLS_LABEL = { guestToolsRunning: 'Đang chạy', guestToolsNotRunning: 'Không chạy', guestToolsExecutingScripts: 'Đang chạy script', guestToolsNotInstalled: 'Chưa cài' };
/* IP next to a VM name (rule 9): muted mono, dash when empty. */
const uiVmIp = (/** @type {string | null | undefined} */ ip) => `<span class="muted-sub mono sr-inline">${esc(ip || '—')}</span>`;
const UI_GROUP_LABEL = { crit: 'VƯỢT NGƯỠNG', bad: 'CẢNH BÁO', warn: 'THEO DÕI', task: 'Chờ xử lý', info: 'Thông tin' };
/* Level order (worst first) and the worst of several levels — the frontend twin of backend shared/levels.py. */
const UI_LEVEL_RANK = { crit: 0, bad: 1, warn: 2, ok: 3, na: 4 };
const uiLevelCmp = (a, b) => (UI_LEVEL_RANK[a] ?? 9) - (UI_LEVEL_RANK[b] ?? 9);      // Array.sort comparator: worst first
const uiWorst = (...levels) => levels.reduce((a, b) => ((UI_LEVEL_RANK[b] ?? 9) < (UI_LEVEL_RANK[a] ?? 9) ? b : a));
/* Rewrite the hash (selection / tab) without a history step and without dropping the sheet's history state. */
const uiReplaceHash = (hash) => { history.replaceState(history.state, '', hash); uiHist.url = location.hash; };
/* Page filters live in the hash (?q=&level=…): read on entry with uiHashParams, write back with uiSetHashParams (empty value drops the key). */
const uiHashParams = () => new URLSearchParams(location.hash.split('?')[1] || '');
/* The address without the scope (scope_filter.js): what a page compares to tell a new deep link from its own or the scope's write. */
const uiPageHash = () => location.hash.replace(/([?&])(?:svc|scl|sh)=[^&]*/g, '$1').replace(/&{2,}/g, '&').replace(/\?&/, '?').replace(/[?&]$/, '');
function uiSetHashParams(obj) {
  const [path, qs] = location.hash.split('?');
  const p = new URLSearchParams(qs || '');
  for (const [k, v] of Object.entries(obj)) { if (v) p.set(k, v); else p.delete(k); }
  const s = p.toString();
  uiReplaceHash(path + (s ? `?${s}` : ''));
}

/* Two hashes that differ only in the selection parameters (Trước / Sau rewrote the open sheet's URL, not the entry below it). */
function uiSameSans(a, b, csv) {
  const strip = (h) => { const [p, q] = h.split('?'), ps = new URLSearchParams(q || ''); (csv || '').split(',').forEach(k => ps.delete(k)); return `${p}?${ps}`; };
  return a === b || (!!csv && strip(a) === strip(b));
}
/* Drop the selection parameters ("ds,alarm") from the hash. */
const uiClearSel = (csv) => { if (csv) uiSetHashParams(Object.fromEntries(csv.split(',').map(k => [k, '']))); };

/* Effective theme ('light' | 'dark') — set on <html> by js/theme-init.js; the only reader of the attribute besides the observers. */
function uiTheme() { return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'; }

/* The theme button names the saved choice (Theo hệ thống / Sáng / Tối) and what a click does next. */
function uiThemeToggleState() {
  const b = $('#themeToggle');
  if (!b) return;
  const c = icoTheme.choice();
  const now = c === 'system' ? `Giao diện theo hệ thống (đang ${uiTheme() === 'dark' ? 'tối' : 'sáng'})` : c === 'light' ? 'Giao diện sáng' : 'Giao diện tối';
  b.setAttribute('aria-label', `${now}. Bấm để đổi sang ${{ system: 'theo hệ thống', light: 'sáng', dark: 'tối' }[icoTheme.next()]}`);
  b.title = b.getAttribute('aria-label');
  const sheet = $('#moreThemeLabel'); if (sheet) sheet.textContent = `${now.replace('Giao diện', 'Giao diện:')} — bấm để đổi`;
}
document.addEventListener('DOMContentLoaded', uiThemeToggleState);
document.addEventListener('ico-theme', uiThemeToggleState);   // the saved choice changed (the effective theme may not have)
// The effective theme changed (a choice, or the OS while on "system"): charts read their palette from CSS variables, so draw them again.
new MutationObserver(() => {
  uiThemeToggleState();
  if (typeof renderActiveView === 'function' && typeof currentUser !== 'undefined' && currentUser) renderActiveView();
}).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

/* `data-commit` on a <select> that saves at once: moving with the arrow keys only picks; the value is sent on Enter or on leaving the box
   (a mouse choice still saves right away). Held 'change' events never reach the page's own handler. */
document.addEventListener('keydown', (e) => {
  const s = /** @type {any} */ (e.target);
  if (!s.matches?.('select[data-commit]')) return;
  if (e.key === 'Enter' && s._held) { e.preventDefault(); uiCommitSelect(s); } else if (e.key === 'Escape' && s._held) { e.stopPropagation(); s.value = s._was; s._held = false; }
  else { s._keys = !e.altKey && !['Enter', ' ', 'Tab', 'Escape'].includes(e.key); if (s._keys && !s._held) s._was = s.value; }
}, true);
document.addEventListener('pointerdown', (e) => { const s = /** @type {any} */ (e.target); if (s.matches?.('select[data-commit]')) s._keys = false; }, true);
document.addEventListener('change', (e) => { const s = /** @type {any} */ (e.target); if (!s.matches?.('select[data-commit]')) return; if (s._keys) e.stopImmediatePropagation(); s._held = s._keys; }, true);
document.addEventListener('focusout', (e) => { const s = /** @type {any} */ (e.target); if (s.matches?.('select[data-commit]') && s._held) uiCommitSelect(s); }, true);
function uiCommitSelect(s) { const same = s.value === s._was; s._held = s._keys = false; if (!same) s.dispatchEvent(new Event('change', { bubbles: true })); }

/* Phones: the whole left edge of a row is its checkbox, not the 24 px box. One capture listener for every list (`.hm-row.has-pick`). */
function uiPickEdge(e) {
  const row = e.target.closest('.hm-row.has-pick'), box = row && row.querySelector('.hm-pick');
  if (!box || e.target === box || !uiPhone() || e.clientX - row.getBoundingClientRect().left >= 48) return;
  e.preventDefault(); e.stopPropagation();
  box.click();
}
document.addEventListener('click', uiPickEdge, true);
/* The vCenter's name for its key (objects of two vCenters can share a name). */
const uiVcName = (key) => (vcentersCache.find(v => v.key === key) || {}).name || key;

/* Keyboard for a list → detail listbox (one model for every page, MASTER §6): J / K / ↑ ↓ / Home / End move,
   Enter / Space open the current item. `open(key, focus)` renders the detail; `onEnter(key)` (optional) replaces
   what Enter does — e.g. move focus into the detail pane with uiFocusDetail. */
function uiListKeys(e, keyAttr, current, open, onEnter) {
  const box = e.target.matches('[role="option"] input[type="checkbox"]');
  if (e.ctrlKey || e.metaKey || e.altKey || (box ? /^( |Enter)$/.test(e.key) : /^(INPUT|SELECT|TEXTAREA|BUTTON|A)$/.test(e.target.tagName))) return;     // a field / link inside a row keeps its own keys; J / K still move from a row's tick box
  const lb = e.currentTarget === e.target ? e.target : e.target.closest('[role="listbox"]');
  if (!lb) return;
  const keys = [...lb.querySelectorAll('[role="option"]')].map(o => o.dataset[keyAttr]);
  const i = keys.indexOf(current), k = e.key.toLowerCase();
  let next = null;
  if (k === 'arrowdown' || k === 'j') next = keys[Math.min(i + 1, keys.length - 1)];
  else if (k === 'arrowup' || k === 'k') next = keys[Math.max(i - 1, 0)];
  else if (k === 'home') next = keys[0];
  else if (k === 'end') next = keys[keys.length - 1];
  else if (k === 'enter' || k === ' ') {
    if (onEnter && current) { e.preventDefault(); onEnter(current); return; }
    const pane = k === 'enter' && current && uiWide() && lb.closest('.hm-split')?.querySelector('.hm-detail');
    if (pane) { e.preventDefault(); uiFocusDetail(pane); return; }      // the row is open already: go into its detail
    next = current || keys[0];
  }
  if (!next) return;
  e.preventDefault();
  open(next, true);
}

/* Move keyboard focus into a detail pane (Enter on a list row) and bring it into view on small screens. */
function uiFocusDetail(sel) {
  const d = typeof sel === 'string' ? $(sel) : sel;
  if (!d) return;
  if (!d.hasAttribute('tabindex')) d.setAttribute('tabindex', '-1');
  d.focus({ preventScroll: true });
  d.scrollIntoView({ block: 'nearest' });
}

/* Mark the selected option of a listbox (aria-selected + aria-activedescendant). */
function uiListSelect(listSel, keyAttr, key, focus) {
  const lb = $(listSel);
  if (!lb) return;
  const prev = lb.querySelector('[role="option"][aria-selected="true"]');
  if (prev && prev.dataset[keyAttr] !== String(key)) uiMarkClean();     // another detail: edits of the old one are gone
  /** @type {any} */ let sel = null;
  lb.querySelectorAll('[role="option"]').forEach(o => { const on = o.dataset[keyAttr] === String(key); o.setAttribute('aria-selected', String(on)); if (on) sel = o; });
  if (sel) {
    lb.setAttribute('aria-activedescendant', sel.id);
    if (focus) { sel.tabIndex = -1; sel.focus(); }     // the row itself takes keyboard focus (J / K move it, screen readers announce it)
    else {
      const box = [lb, lb.parentElement].find(x => x && x.scrollHeight > x.clientHeight + 1);
      if (box) { const r = sel.getBoundingClientRect(), bx = box.getBoundingClientRect(); if (r.top < bx.top || r.bottom > bx.bottom) box.scrollTop += r.top - bx.top - 8; }
    }
  } else lb.removeAttribute('aria-activedescendant');
  if (focus && !sel) lb.focus();
}


/* Name pre-filled in a "Nhân bản" form: the source name cut so that, with the suffix, it still fits the box's maxlength. */
function uiCloneName(name, max) {
  const suffix = ' (bản sao)';
  return String(name || '').slice(0, max - suffix.length).trimEnd() + suffix;
}

/* Name box of a clone form: ready to be typed over. */
function uiSelectName(el) { if (el) { el.focus(); el.select(); } }

/* The shared panel dialog (#spDialog in index.html): title is trusted HTML built by the caller (escape data!). */
function uiPanelDialog(title, body, actions) {
  const dlg = $('#spDialog');
  dlg.classList.remove('ui-sheet-dlg');           // a plain form opened from inside a sheet is a normal modal on top
  const host = $('#spDialogBody');
  host.onclick = host.onchange = host.oninput = host.onkeydown = dlg.onclose = null;      // the previous form's handlers must not act on this one
  host.innerHTML = `
    <div class="src-dialog-head"><div class="panel-title" role="heading" aria-level="2" id="spDialogTitle">${title}</div>
      <button class="btn btn-ghost btn-sm" type="button" data-sp-close aria-label="Đóng"><i data-lucide="x"></i></button></div>
    <div class="sp-dialog-body">${body}</div>
    <p class="src-result" id="spDialogMsg" role="status"></p>
    <div class="src-dialog-actions"><span class="ui-dirty">Có thay đổi chưa lưu</span>${actions || ''}</div>`;
  if (!dlg.open) {
    dlg.showModal();
    // a form starts in its first box, not on ×; on touch that would open the keyboard over it
    if (matchMedia('(pointer:fine)').matches) /** @type {HTMLElement | null} */ (dlg.querySelector('.sp-dialog-body :is(input:not([type="hidden"],[type="file"]), select, textarea):not(:disabled)'))?.focus({ preventScroll: true });
  }
  refreshIcons();
  uiDirty = false; dlg.classList.remove('is-dirty');
  if (!dlg.dataset.bound) {
    dlg.dataset.bound = '1';
    uiTrackDirty(dlg);
    // Esc / × / Huỷ ask first when the user typed something; closing by code (after a save) never asks
    dlg.addEventListener('click', async (e) => { if (e.target.closest('[data-sp-close]') && await uiMayCloseDialog()) dlg.close(); });
    dlg.addEventListener('cancel', async (e) => { if (!uiDirty) return; e.preventDefault(); if (await uiMayCloseDialog()) dlg.close(); });
    dlg.addEventListener('close', () => {
      const wasSheet = dlg.classList.contains('ui-sheet-dlg');      // a form dialog closing must not steal the focus
      uiDirty = false; dlg.classList.remove('is-dirty', 'ui-sheet-dlg');
      const back = dlg._ret && dlg._ret.isConnected ? dlg._ret : document.querySelector('.sp-split [role="option"][aria-selected="true"]');
      dlg._ret = null;
      const id = dlg.dataset.sheetId;       // closed by code or a button: step back through the entry the phone detail pushed
      if (back && wasSheet) { back.tabIndex = -1; back.focus({ preventScroll: true }); }       // a closed sheet hands the focus back to its row
      if (id) {
        uiClearUnsaved(); delete dlg.dataset.sheetId;
        if (history.state && String(history.state.uiSheet) === id) { uiHist.clearSel = dlg.dataset.selParam || ''; history.back(); }
      }
      delete dlg.dataset.selParam; delete dlg.dataset.inList;
    });
  }
}

/* Unsaved-change guard shared by every form (solution.js keeps its own copy). A real user edit (isTrusted: code filling a
   form never counts; search boxes do not count) inside `root` sets the flag and `.is-dirty` on root, which shows ".ui-dirty". */
let uiDirty = false;
const UI_NON_FIELD = '[type="search"], [data-ms-find]';      // boxes that are not form data: no dirty flag, no validation
/* A real edit of a form box by the user? Code filling a form never counts, except the events our own widgets raise for a user action (date carrier, dropzone). */
function uiIsEdit(e) {
  const t = /** @type {Element} */ (e.target);
  return !!t.matches && t.matches('input, select, textarea') && !t.matches(UI_NON_FIELD) && !t.closest('[data-nodirty]') && t.isConnected
    && (e.isTrusted || t.matches('input[data-date-on], input[type="file"]'));
}
function uiTrackDirty(root) {
  const mark = (e) => { if (uiIsEdit(e)) { uiDirty = true; root.classList.add('is-dirty'); } };
  root.addEventListener('input', mark, true); root.addEventListener('change', mark, true);      // capture: a date's text box keeps its typing to itself
}
/* A result belongs to the inputs it was computed from: once they differ, dim it, say so and lock its export / push buttons until rerun. */
function uiStale(result, stale, action, locks = []) {
  if (!result) return;
  result.classList.toggle('plan-stale', stale);
  const note = result.querySelector(':scope > .plan-stale-note');
  if (stale && !note) result.insertAdjacentHTML('afterbegin', `<div class="plan-stale-note" role="status">${uiNote(`Giả định đã đổi: bấm “${action}” để tính lại. Kết quả bên dưới là của giả định cũ.`, 'warn')}</div>`);
  else if (!stale && note) note.remove();
  locks.forEach(b => {      // only unlock what this helper locked
    if (!b) return;
    if (stale && !b.disabled) { b.disabled = true; b.dataset.staleLock = '1'; }
    else if (!stale && b.dataset.staleLock) { b.disabled = false; delete b.dataset.staleLock; }
  });
}
/* A click edit (cut a page, drop a link) raises no input event: mark the phone detail dialog dirty by hand. */
function uiMarkDirty(root) {
  const dlg = root && root.closest && root.closest('#spDialog');
  if (dlg) { uiDirty = true; dlg.classList.add('is-dirty'); }
}
/* After a save done in place (the dialog stays open): forget the edits so Esc / × do not ask. */
function uiMarkClean() {
  uiDirty = false;
  document.querySelectorAll('#spDialog.is-dirty, .hm-detail.is-dirty').forEach(el => el.classList.remove('is-dirty'));
}
/* "Is anything unsaved": the dialog form (uiDirty) plus pages that register their own state (spend_docs, solution). */
const uiUnsaved = [];
const uiRegisterUnsaved = (isDirty, clear) => uiUnsaved.push({ isDirty, clear });
const uiHasUnsaved = () => uiDirty || uiUnsaved.some(u => u.isDirty());
function uiClearUnsaved() { uiMarkClean(); uiUnsaved.forEach(u => u.clear && u.clear()); }
const uiConfirmDiscard = () => uiConfirm('Có thay đổi chưa lưu. Bỏ các thay đổi này?', { okLabel: 'Bỏ thay đổi', cancelLabel: 'Tiếp tục sửa' });
/* Settings blocks with their own "Lưu" on the page ([data-guard]): an edit not saved yet shows a mark beside the button and asks before
   leaving. Forgotten when the block is drawn again, when its status line says saved (uiPanelSaved), or when the user discards. */
const uiPanelEdits = new Set();
function uiBoxChanged(/** @type {any} */ el) {
  if (el.matches('[type="checkbox"], [type="radio"]')) return el.checked !== el.defaultChecked;
  if (el.matches('select')) return el.selectedIndex !== Math.max(0, [...el.options].findIndex(o => o.defaultSelected));
  return el.value !== el.defaultValue;
}
function uiPanelMark(panel) {
  const on = [...uiPanelEdits].some(el => panel.contains(el)), btn = panel.querySelector('.btn-primary:not([data-nav-link])');
  if (on && btn && !panel.querySelector('.ui-dirty')) btn.insertAdjacentHTML('beforebegin', '<span class="ui-dirty"><span role="status">Có thay đổi chưa lưu</span><button class="btn btn-ghost btn-sm" type="button" data-ui-revert>Bỏ thay đổi</button></span>');
  if (!on) panel.querySelector('.ui-dirty')?.remove();
  panel.classList.toggle('is-dirty', on);
  panel.querySelectorAll('[data-idle-save]').forEach(b => { b.disabled = !on; });
}
/* An edit made by a click (a row added or removed) raises no input event; it cannot be taken back box by box, so "Bỏ thay đổi" goes. */
function uiPanelTouched(el) { const panel = el.closest('[data-guard]'); uiPanelEdits.add(el); uiPanelMark(panel); panel.querySelector('[data-ui-revert]')?.remove(); }
function uiBoxRevert(/** @type {any} */ el) {
  if (el.matches('[type="radio"]')) (el.form || document).querySelectorAll(`[type="radio"][name="${CSS.escape(el.name)}"]`).forEach(r => { r.checked = r.defaultChecked; });
  else if (el.matches('[type="checkbox"]')) el.checked = el.defaultChecked;
  else if (el.matches('select')) el.selectedIndex = Math.max(0, [...el.options].findIndex(o => o.defaultSelected));
  else el.value = el.defaultValue;
}
document.addEventListener('click', (e) => {
  const b = /** @type {Element} */ (e.target).closest('[data-ui-revert]'), panel = b && b.closest('[data-guard]');
  if (!panel) return;
  const back = [...uiPanelEdits].filter(el => panel.contains(el));
  back.forEach(el => { uiBoxRevert(el); uiPanelEdits.delete(el); });
  uiPanelMark(panel);
  back.forEach(el => el.dispatchEvent(new Event('change', { bubbles: true })));      // what the page shows from the boxes follows
  /** @type {HTMLElement} */ (back[0])?.focus({ preventScroll: true });
  uiToast('Đã bỏ các thay đổi chưa lưu.');
});
function uiPanelSaved(el) {      // the values on screen are the saved ones now
  const panel = el.closest('[data-guard]');
  if (!panel) return;
  [...uiPanelEdits].filter(x => panel.contains(x)).forEach((/** @type {any} */ x) => {
    if (x.matches('[type="checkbox"], [type="radio"]')) x.defaultChecked = x.checked;
    else if (x.matches('select')) [...x.options].forEach(o => { o.defaultSelected = o.selected; });
    else x.defaultValue = x.value;
    uiPanelEdits.delete(x);
  });
  uiPanelMark(panel);
}
['input', 'change'].forEach(type => document.addEventListener(type, (e) => {
  const el = /** @type {Element} */ (e.target), panel = el.closest && el.closest('[data-guard]');
  if (!panel || !uiIsEdit(e)) return;
  uiPanelEdits[uiBoxChanged(el) ? 'add' : 'delete'](el);
  uiPanelMark(panel);
}));
uiRegisterUnsaved(() => [...uiPanelEdits].some(el => el.isConnected), () => {
  uiPanelEdits.forEach(uiBoxRevert);      // discarded: the boxes go back to the saved values
  uiPanelEdits.clear();
  document.querySelectorAll('[data-guard].is-dirty').forEach(uiPanelMark);
});
const uiMayCloseDialog = async () => !uiDirty || uiConfirmDiscard();
async function uiMayLeave() { return !uiHasUnsaved() || uiConfirmDiscard(); }
function uiCloseDialogs() {
  document.querySelectorAll('dialog[open]').forEach(d => { delete /** @type {HTMLElement} */ (d).dataset.sheetId; d.close(); });
}
window.addEventListener('beforeunload', (e) => { if (uiHasUnsaved()) { e.preventDefault(); e.returnValue = ''; } });
/* A calendar, menu or help bubble is open: Esc is for it, not for the form or pane around it. */
function uiPopOpen() { try { return !!document.querySelector(':popover-open'); } catch { return false; } }
document.addEventListener('keydown', (e) => {               // Esc in a detail pane hands focus back to the selected row of its list
  if (e.key !== 'Escape') return;
  const t = /** @type {Element} */ (e.target);
  if (e.defaultPrevented || !uiWide() || uiPopOpen() || document.querySelector('dialog[open], .ui-more-btn[aria-expanded="true"]')) return;
  const pane = t.closest && t.closest('.hm-detail');
  const row = pane && pane.closest('.hm-split')?.querySelector('[role="listbox"] [role="option"][aria-selected="true"]');
  if (row) { e.preventDefault(); /** @type {HTMLElement} */ (row.closest('[role="listbox"]')).focus(); }
});

/* Bring something into view and put the keyboard on it (or on `on` inside it). */
function uiGoTo(el, block = 'center', on = el) { el?.scrollIntoView({ block }); on?.focus({ preventScroll: true }); }
function uiGoToFold(d) { if (d) { d.open = true; uiGoTo(d, 'start', d.querySelector('summary')); } }
/* A button disabled while it worked dropped the focus to the page: put it back. */
function uiRefocus(el) { if (document.activeElement === document.body && el && !el.disabled) el.focus({ preventScroll: true }); }

/* The control in use went away with a redraw: the keyboard goes on from the list, not from the top of the page (a sheet keeps its own focus). */
function uiFocusList(sel) {
  if (document.activeElement === document.body && !uiSheetMode()) $(sel)?.focus();
}

/* Phones (≤ 640 px): a long table or list shows its first 20 rows (more when the selected one is further down); "Xem thêm 20" reveals the next ones and moves focus to the first
   of them. Desktop is unchanged. */
function uiPhoneRows(table, step = 20) {
  if (!table) return;
  const after = table.closest('.table-scroll') || table;
  if (after.nextElementSibling?.classList.contains('ph-more')) after.nextElementSibling.remove();      // redrawn table: one button only
  if (!matchMedia('(max-width: 640px)').matches) return;
  const rows = [...(table.tBodies ? table.tBodies[0].rows : table.children)];
  const shown = Math.max(step, rows.findIndex(r => r.getAttribute('aria-selected') === 'true') + 1);
  if (rows.length <= shown) return;
  rows.slice(shown).forEach(r => { r.hidden = true; });
  const btn = Object.assign(document.createElement('button'), { type: 'button', className: 'btn btn-secondary btn-sm ph-more' });
  const label = (n) => { btn.textContent = `Xem thêm ${Math.min(step, n)}`; };
  label(rows.length - shown);
  btn.onclick = () => {
    const hidden = rows.filter(r => r.hidden), next = hidden.slice(0, step);
    next.forEach(r => { r.hidden = false; });
    let to = next[0].querySelector('a, button, input');
    if (!to) { to = next[0]; to.tabIndex = -1; }
    to.focus();
    if (hidden.length > next.length) label(hidden.length - next.length); else btn.remove();
  };
  after.after(btn);
}

/* "⋯" menu for rare / destructive commands. items = [{ attr, label, danger, title }]; `attr` is a ready attribute string
   (id="…" / data-…) so existing handlers keep working. `label` is not escaped: pass fixed text only, never user data. Falsy items are skipped; no items → ''. */
function uiMoreMenu(items, label = 'Thêm thao tác', { text = 'Khác', icon = 'ellipsis' } = {}) {      // text: shown on the button; label: what the menu holds, for screen readers and the tooltip
  const list = (items || []).filter(Boolean);
  if (!list.length) return '';
  return `<span class="ui-more"><button class="btn btn-secondary btn-sm ui-more-btn" type="button" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(`${text}: ${label}`)}" title="${esc(label)}"><i data-lucide="${icon}"></i>${esc(text)}<i data-lucide="chevron-down"></i></button>
    <span class="ui-more-list" role="menu" hidden>${list.map(i => `<button class="ui-more-item${i.danger ? ' btn-danger' : ''}" type="button" role="menuitem" ${i.attr || ''}${i.title ? ` title="${esc(i.title)}"` : ''}>${i.label}</button>`).join('')}</span></span>`;
}
(function bindUiMoreMenus() {
  const closeAll = (except) => document.querySelectorAll('.ui-more-btn[aria-expanded="true"]').forEach(b => {
    if (b.closest('.ui-more') === except) return;
    b.setAttribute('aria-expanded', 'false'); b.nextElementSibling.hidden = true;
  });
  const items = (wrap) => Array.from(wrap.querySelectorAll('[role="menuitem"]'));
  const open = (btn, at) => {
    const wrap = btn.closest('.ui-more');
    closeAll(wrap);
    btn.setAttribute('aria-expanded', 'true'); btn.nextElementSibling.hidden = false;
    // flip to the right edge / above the button when the menu would run past the viewport (sticky bar of a phone sheet)
    wrap.classList.remove('ui-more-end', 'ui-more-up');
    const r = btn.nextElementSibling.getBoundingClientRect(), de = document.documentElement;
    const clip = wrap.closest('.hm-detail');      // a detail pane scrolls on its own: its edge clips the menu before the viewport does
    wrap.classList.toggle('ui-more-end', r.right > Math.min(de.clientWidth, clip ? clip.getBoundingClientRect().right : Infinity)); wrap.classList.toggle('ui-more-up', r.bottom > de.clientHeight);
    // a table that scrolls cuts off whatever leaves it: pin the menu to the window there (a scroll closes it)
    if (wrap.closest('.table-scroll')) {
      const b = btn.getBoundingClientRect(), top = b.bottom + r.height + 4 > de.clientHeight ? Math.max(8, b.top - r.height - 4) : b.bottom + 4;
      btn.nextElementSibling.style.cssText = `position:fixed;inset:${top}px auto auto ${Math.max(8, Math.min(b.left, de.clientWidth - r.width - 8))}px`;
    }
    const its = items(wrap); if (its.length) its[at < 0 ? its.length - 1 : 0].focus();
  };
  document.addEventListener('click', (e) => {
    const btn = e.target.closest && e.target.closest('.ui-more-btn');
    if (btn) { if (btn.getAttribute('aria-expanded') === 'true') closeAll(); else open(btn, 0); return; }
    closeAll();
  });
  document.addEventListener('scroll', () => {
    const b = document.querySelector('.table-scroll .ui-more-btn[aria-expanded="true"]');
    if (!b) return;
    if (b.parentElement.contains(document.activeElement)) b.focus({ preventScroll: true });
    closeAll();
  }, true);
  // before the item's own handler: a dialog it opens gives the focus back to the menu button, not to an item that is hidden by then
  document.addEventListener('click', (e) => {
    const it = e.target.closest && e.target.closest('.ui-more-item');
    if (it) it.closest('.ui-more').querySelector('.ui-more-btn').focus({ preventScroll: true });
  }, true);
  document.addEventListener('keydown', (e) => {
    const wrap = e.target.closest && e.target.closest('.ui-more');
    if (!wrap) return;
    const btn = wrap.querySelector('.ui-more-btn'), expanded = btn.getAttribute('aria-expanded') === 'true';
    if (e.target === btn && !expanded && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); return open(btn, e.key === 'ArrowUp' ? -1 : 0); }
    if (!expanded) return;
    const its = items(wrap), i = its.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); closeAll(); btn.focus(); }
    else if (e.key === 'Tab') closeAll();
    else if (e.key === 'ArrowDown') { e.preventDefault(); its[(i + 1) % its.length].focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); its[(i - 1 + its.length) % its.length].focus(); }
    else if (e.key === 'Home') { e.preventDefault(); its[0].focus(); }
    else if (e.key === 'End') { e.preventDefault(); its[its.length - 1].focus(); }
  }, true);      // capture: Esc closes the menu only, never the sheet under it
})();

/* File pickers as a drop zone (no native "Choose File" button, which is English and unstyled):
   <label class="dropzone" data-ui-drop="<idle text>"> wraps an sr-only file input. One document-level
   binding shows the chosen file name and accepts drag & drop; the page keeps its own change handler. */
function uiDropzone(id, title, sub, accept, extraCls = '', fileName = '') {
  return `<label class="dropzone dropzone-sm ${extraCls}" data-ui-drop="${esc(title)}">
      <input type="file" id="${esc(id)}" accept="${esc(accept)}" class="sr-only">
      <i data-lucide="upload" aria-hidden="true"></i>
      <span class="dz-main">${fileName ? `<b>${esc(fileName)}</b> — chọn file khác` : `<b>${esc(title)}</b> hoặc kéo thả vào đây`}</span>
      ${sub ? `<span class="dz-sub">${esc(sub)}</span>` : ''}</label>`;
}
/* An upload that failed: keep the chosen file in the box, say why under the drop zone with "Thử lại" (`retry()` sends it again). */
function uiDropzoneFail(/** @type {HTMLInputElement} */ input, /** @type {string} */ message, /** @type {() => unknown} */ retry) {
  const zone = input.closest('.dropzone');
  if (!zone) return;
  zone.nextElementSibling?.matches('.dz-fail') && zone.nextElementSibling.remove();
  const row = document.createElement('div');
  row.className = 'dz-fail field-error'; row.setAttribute('role', 'alert');
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'btn btn-secondary btn-sm'; b.textContent = 'Thử lại';
  b.onclick = () => { row.remove(); retry(); };
  row.append(`${message} `, b);
  zone.after(row);
  input.addEventListener('change', () => row.remove(), { once: true });
}
(function bindUiDropzones() {
  const zoneOf = (e) => e.target && e.target.closest ? e.target.closest('.dropzone[data-ui-drop]') : null;
  document.addEventListener('change', (e) => {
    const i = e.target;
    if (!(i instanceof HTMLInputElement) || i.type !== 'file') return;
    const z = /** @type {HTMLElement|null} */ (i.closest('.dropzone[data-ui-drop]')), m = z && z.querySelector('.dz-main');
    if (m) m.innerHTML = i.files && i.files.length ? `<b>${esc(i.files[0].name)}</b> — chọn file khác` : `<b>${esc(z.dataset.uiDrop)}</b> hoặc kéo thả vào đây`;
  });
  ['dragenter', 'dragover'].forEach(t => document.addEventListener(t, (e) => { const z = zoneOf(e); if (z) { e.preventDefault(); z.classList.add('over'); } }));
  ['dragleave', 'drop'].forEach(t => document.addEventListener(t, (e) => { const z = zoneOf(e); if (z) z.classList.remove('over'); }));
  document.addEventListener('drop', (e) => {
    const z = zoneOf(e);
    if (!z) return;
    e.preventDefault();
    const i = z.querySelector('input[type="file"]');
    if (!i || !e.dataTransfer || !e.dataTransfer.files.length) return;
    i.files = e.dataTransfer.files;
    i.dispatchEvent(new Event('change', { bubbles: true }));
  });
})();

/* Neutral label (kind, origin, "Lịch sử", "Demo"…): no status glyph, never one of the 4 levels. */
function uiTag(label, title) {
  return `<span class="tag">${esc(label)}</span>${uiTipFor(label, title)}`;
}
/* Device type icon from the sprite; `draw` comes from the backend (dc_assets.draw_kind, or the kind of a passive item). Decorative:
   the type is always written next to it. */
const UI_DEVICE_ICONS = ['server', 'network', 'router', 'storage', 'lb', 'firewall', 'other'];
const uiDeviceIcon = (draw) => `<svg class="ui-dev-ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="img/devices.svg#ic-${UI_DEVICE_ICONS.includes(draw) ? draw : 'passive'}"/></svg>`;
/* Power state of a VM is a fact, not a health level: a neutral tag, never an AN TOÀN / NA pill (MASTER §3). */
const uiPower = (on) => uiTag(on ? 'Bật' : 'Tắt');
/* vCenter runtime.connectionState, in the operator's words. */
const UI_HOST_STATE = { connected: 'Đã kết nối', disconnected: 'Mất kết nối', notResponding: 'Không phản hồi' };

/* Shared configuration (capacity thresholds, report logo, backup scope / schedules / thresholds,
   license rules and entitlements) is admin-only; the API enforces it, the UI only hides the controls. */
const ADMIN_ONLY_NOTE = 'Chỉ quản trị viên được sửa.';
function uiIsAdmin() { return !!(typeof currentUser !== 'undefined' && currentUser && currentUser.isAdmin); }
/* Role matrix (Cài đặt → Người dùng & quyền): currentUser.areas = { area: none | view | edit } from the sign-in reply; administrators
   have every area on "edit". The API decides, these only hide what it would refuse. */
const ACCESS_LEVELS = ['none', 'view', 'edit'];
const uiCan = (area, min = 'view') => {
  if (!area || typeof currentUser === 'undefined' || !currentUser) return true;
  if (area.all) return area.all.every(a => uiCan(a, min));
  if (Array.isArray(area)) return area.some(a => uiCan(a, min));
  return ACCESS_LEVELS.indexOf((currentUser.areas || {})[area] || 'none') >= ACCESS_LEVELS.indexOf(min);
};
/* The role leaves out some feature area: a page-wide verdict then only speaks for what the user may see. */
const uiPartialRole = () => Object.entries((currentUser && currentUser.areas) || {}).some(([a, l]) => l === 'none' && a !== 'audit' && a !== 'settings');
const uiCanEdit = (area) => !!(typeof currentUser !== 'undefined' && currentUser) && uiCan(area, 'edit');
/* Who may write systems / owners: "Thao tác" on Hệ thống và Owner (the "owner admin" flag counts as that). */
function uiCanManageOwners() { return uiCanEdit('owners'); }
/* Maintenance windows: "Thao tác" on Thay đổi, or the owner-admin flag (access.can_manage_windows). */
function uiCanManageWindows() { return uiCanEdit('change') || !!(currentUser && currentUser.ownerAdmin); }
/* `input[data-datetime]` value (browser time) <-> ISO instant. */
const uiLocalInput = (iso) => iso ? new Date(new Date(iso).getTime() - new Date().getTimezoneOffset() * 60e3).toISOString().slice(0, 16) : '';
const uiIsoFromLocal = (v) => v ? new Date(v).toISOString() : '';

/* Preview of an e-mail draft {to, cc, subject, html}: headers + body in a sandboxed frame (no script, no same-origin access). */
function uiMailPreview(box, title, p) {
  box.innerHTML = `<div class="sp-h">${esc(title)}</div>
    <dl class="os-mail-head"><dt>Đến</dt><dd>${esc([].concat(p.to).join(', ') || '—')}</dd><dt>CC</dt><dd>${esc(p.cc.join(', ') || '—')}</dd><dt>Tiêu đề</dt><dd>${esc(p.subject)}</dd></dl>
    <iframe class="os-mail-frame" title="Nội dung email" sandbox=""></iframe>`;
  box.querySelector('iframe').srcdoc = p.html;
}

/* Inline status line under a form / toolbar. kind: '' | 'ok' | 'error'. Empty message hides it. */
function uiSetStatus(target, msg, kind, opts = {}) {
  const el = typeof target === 'string' ? $(target) : target;
  if (!el) return;
  el.textContent = msg || '';
  if (opts.hideWhenEmpty) el.classList.toggle('hidden', !msg);
  el.classList.toggle('tone-crit', kind === 'error');
  el.classList.toggle('error', kind === 'error');
  el.classList.toggle('ok', kind === 'ok');
  if (kind === 'ok' && opts.saved !== false) {      // saved: false = the message is not about a save
    uiPanelSaved(el);
    const r = el.getBoundingClientRect();      // the sticky save bar goes back under a long form: say it where the user is
    if (msg && el.closest('[data-guard]') && (r.top < 0 || r.bottom > innerHeight)) uiToast(msg);
  }
  if (msg && opts.scroll) el.scrollIntoView({ block: 'nearest' });
}

/* Short confirmation of something just done, 8 s (longer while the pointer or the focus is on it), with an optional "Hoàn tác". One at a time.
   It lives in <body>: close a modal dialog before calling, the backdrop covers it and makes the button inert.
   `undo` must throw when it did not undo. "Đã hoàn tác" (`undone`, '' = the button is not an undo) is shown unless `undo` said something itself. */
let uiToastTimer = null, uiToastCount = 0, uiToastAt = 0;
window.addEventListener('ico:navigated', (/** @type {any} */ e) => {      // an old page's message does not follow to the next one (a message raised with the move stays)
  const t = document.getElementById('uiToast');
  const page = (h) => h.split('?')[0];      // closing a phone sheet (Back) stays on the page: its "Hoàn tác" stays too
  if (t && Date.now() - uiToastAt > 1000 && page(e.detail.from || '') !== page(location.hash)) t.hidden = true;
});
function uiToast(text, { undo, undoLabel = 'Hoàn tác', undone = 'Đã hoàn tác.' } = {}) {
  uiToastCount++; uiToastAt = Date.now();
  const at = /** @type {HTMLElement} */ (document.activeElement);      // where the page put the focus after the action
  let t = document.getElementById('uiToast');
  if (!t) { t = document.createElement('div'); t.id = 'uiToast'; t.className = 'hm-toast'; t.setAttribute('role', 'status'); document.body.appendChild(t);
    ['pointerenter', 'focusin'].forEach(k => t.addEventListener(k, () => clearTimeout(uiToastTimer)));
    ['pointerleave', 'focusout'].forEach(k => t.addEventListener(k, uiToastHide)); }
  t.innerHTML = `<span>${esc(text)}</span>${undo ? `<button class="btn btn-secondary btn-sm" type="button">${esc(undoLabel)}</button>` : ''}`;
  t.hidden = false;
  if (undo) t.querySelector('button').onclick = async () => {
    t.hidden = true;
    const n = uiToastCount;
    try { await undo(); } catch (err) { uiToast(err.message); return; }
    if (n === uiToastCount && undone) uiToast(undone);
    // the button that had the focus is gone: when `undo` did not place it, go back to where the action left it, else the page title
    if (document.activeElement !== document.body || document.querySelector('dialog[open]')) return;
    const to = (at !== document.body && at.isConnected ? at : at.id && document.getElementById(at.id)) || $('#pageTitle');
    if (to && !to.hasAttribute('tabindex') && !to.matches('a[href], button, input, select, textarea')) to.tabIndex = -1;
    to?.focus({ preventScroll: true });
  };
  uiToastHide();
}
function uiToastHide() {
  clearTimeout(uiToastTimer);
  uiToastTimer = setTimeout(() => { document.getElementById('uiToast').hidden = true; }, 8000);
}

/* Confirm dialog (replaces window.confirm). Resolves true / false. Works on top of another open dialog. */
function uiConfirm(message, opts = {}) {
  let dlg = $('#uiConfirm');
  if (!dlg) {
    dlg = document.createElement('dialog');
    dlg.id = 'uiConfirm';
    dlg.className = 'src-dialog ui-confirm';
    dlg.setAttribute('aria-labelledby', 'uiConfirmText');
    document.body.appendChild(dlg);
  }
  const safe = !opts.single && opts.danger !== false;      // a destructive question starts on Huỷ: Enter twice must not delete
  dlg.innerHTML = `<form method="dialog">
      ${opts.title ? `<h2 class="panel-title ui-confirm-title">${esc(opts.title)}</h2>` : ''}<p class="ui-confirm-text" id="uiConfirmText"></p>
      <div class="src-dialog-actions"><span class="src-spacer"></span>
        ${opts.single ? '' : `<button class="btn btn-ghost btn-sm" value="no" type="submit"${safe ? ' autofocus' : ''}>${esc(opts.cancelLabel || 'Huỷ')}</button>`}
        <button class="btn ${opts.danger === false ? 'btn-primary' : 'btn-secondary btn-danger'} btn-sm" value="yes" type="submit"${safe ? '' : ' autofocus'}>${esc(opts.okLabel || 'Đồng ý')}</button>
      </div></form>`;
  $('#uiConfirmText', dlg).textContent = message;
  return new Promise(resolve => {
    dlg.addEventListener('close', () => resolve(dlg.returnValue === 'yes'), { once: true });
    dlg.returnValue = '';
    dlg.showModal();
  });
}

/* Message box with a single OK (replaces window.alert). */
function uiAlert(message, opts = {}) {
  return uiConfirm(message, { okLabel: opts.okLabel || 'Đóng', danger: false, single: true });
}

/* A write that failed: says WHAT failed (`title`, e.g. "Chưa ẩn được việc này"), why, and offers "Thử lại" (`retry`) in the same box. */
async function uiFail(title, err, retry) {
  const why = (err && err.message) || String(err || '');
  if (!retry) return uiConfirm(why, { title, okLabel: 'Đóng', danger: false, single: true });
  if (await uiConfirm(why, { title, okLabel: 'Thử lại', cancelLabel: 'Đóng', danger: false })) await retry();
}

/* One-line text input (replaces window.prompt). Resolves the text (Enter or the primary button), null when cancelled
   (Huỷ, Esc, ×), or false for opts.altLabel — a second way on that is not a cancel (e.g. "Chỉ đánh dấu xong"). */
function uiPrompt(message, defaultValue = '', opts = {}) {
  const dlg = uiDialog('uiPrompt', { title: opts.title || '', narrow: true });
  dlg.el.setAttribute('aria-labelledby', 'uiPromptLabel');      // the question is the name, with or without a title
  dlg.body.innerHTML = `<form method="dialog" class="ui-prompt-form">${opts.note ? `<p class="panel-sub">${esc(opts.note)}</p>` : ''}<label class="field"><span id="uiPromptLabel"></span>
      ${opts.multiline ? `<textarea id="uiPromptInput" data-field="answer" rows="4" maxlength="${Number(opts.maxLength) || 500}"></textarea>` : `<input id="uiPromptInput" data-field="answer" maxlength="${Number(opts.maxLength) || 500}">`}</label>
      <div class="src-dialog-actions">
        <button class="btn btn-ghost btn-sm" value="no" type="button" data-prompt="no">Huỷ</button><span class="src-spacer"></span>
        ${opts.altLabel ? `<button class="btn btn-secondary btn-sm" value="alt" type="button" data-prompt="alt">${esc(opts.altLabel)}</button>` : ''}
        <button class="btn btn-primary btn-sm" value="yes" type="submit">${esc(opts.okLabel || 'Đồng ý')}</button></div></form>`;
  $('#uiPromptLabel', dlg.el).textContent = message;
  const input = $('#uiPromptInput', dlg.el);
  input.value = defaultValue || '';
  // Enter submits the form with its only submit button (the primary); Huỷ / the other choice close with their own value
  // `required` = message when the answer is empty; with a second choice it guards that choice only (the primary stays optional)
  const lacks = (how) => how === (opts.altLabel ? 'alt' : 'yes') && opts.required && !input.value.trim()
    && uiFieldError(dlg.body, { field: 'answer', message: opts.required });
  $('form', dlg.body).onsubmit = (e) => { if (lacks('yes')) e.preventDefault(); };
  const leave = async (how) => {      // a typed text is not dropped by one Esc
    if (lacks(how)) return;
    if (how !== 'alt' && opts.multiline && input.value.trim() !== (defaultValue || '').trim()
      && !await uiConfirm('Bỏ nội dung vừa nhập?', { okLabel: 'Bỏ nội dung', cancelLabel: 'Tiếp tục sửa' })) return;
    dlg.el.close(how);
  };
  dlg.body.querySelectorAll('[data-prompt]').forEach((/** @type {HTMLElement} */ b) => { b.onclick = () => leave(b.dataset.prompt); });
  dlg.el.oncancel = (e) => { e.preventDefault(); leave('no'); };
  dlg.el.querySelector('[data-ui-close]')?.addEventListener('click', (e) => { e.stopImmediatePropagation(); leave('no'); }, true);
  return new Promise(resolve => {
    dlg.el.addEventListener('close', () => {
      const v = dlg.el.returnValue;
      resolve(v === 'yes' ? input.value : v === 'alt' ? false : null);
    }, { once: true });
    dlg.el.returnValue = '';
    dlg.el.showModal();
    input.focus(); input.select();
  });
}

/* Generic modal dialog with the standard head (title + close). Returns { el, body }; the caller fills
   body and calls el.showModal() (or dlg.open()). Re-uses the element with the same id. */
function uiDialog(id, opts = {}) {
  /** @type {any} */ let el = document.getElementById(id);
  if (!el) {
    el = document.createElement('dialog');
    el.id = id;
    document.body.appendChild(el);
  }
  el.className = `src-dialog${opts.className ? ' ' + opts.className : ''}${opts.narrow ? ' ui-dialog-narrow' : ''}`;
  el.setAttribute('aria-labelledby', `${id}Title`);
  el.innerHTML = `${opts.title ? `<div class="src-dialog-head"><h3 id="${esc(id)}Title"></h3>
      <button class="btn btn-ghost btn-sm" type="button" data-ui-close aria-label="Đóng"><i data-lucide="x"></i></button></div>` : ''}
    <div class="ui-dialog-body"></div>`;
  if (opts.title) { $(`#${id}Title`, el).textContent = opts.title; el.querySelector('[data-ui-close]').onclick = () => el.close(); }
  if (typeof refreshIcons === 'function') refreshIcons();
  return { el, body: el.querySelector('.ui-dialog-body'), open: () => { if (!el.open) el.showModal(); }, close: () => el.close() };
}

/* ---------- Numbers, money, dates (vi-VN) ---------- */
const UI_DASH = '—';
const uiBlank = (v) => v === null || v === undefined || v === '' || (typeof v === 'number' && !isFinite(v));

/* uiNumber(1234.5, 1) → "1.234,5". digits = max fraction digits; minDigits = fixed digits. */
/* Time of day as text, 24 h ("23:00"): <input type="time"> follows the browser language and shows "11:00 PM". The value
   keeps the HH:MM the backend checks (alert_rules _HHMM, backup/schedule.parse_hhmm). */
const UI_TIME_ATTRS = 'type="text" inputmode="numeric" maxlength="5" pattern="([01][0-9]|2[0-3]):[0-5][0-9]" placeholder="23:00"';

/* A number field checked where it sits: marks it aria-invalid (red border, MASTER §6) and returns the message, or ''.
   "1,5" reads as 1.5 and is written back normalised. */
function uiRangeError(el, min, max, label, int = false) {
  const raw = String(el.value).trim().replace(',', '.'), n = Number(raw);
  const ok = raw !== '' && isFinite(n) && n >= min && n <= max && (!int || Number.isInteger(n));
  el.setAttribute('aria-invalid', String(!ok));
  if (ok) { el.value = raw; return ''; }
  return `${label} phải là ${int ? 'số nguyên ' : 'số '}từ ${uiNumber(min, 1)} đến ${uiNumber(max, 1)}`;
}

function uiNumber(v, digits = 0, minDigits = 0) {
  if (uiBlank(v) || !isFinite(Number(v))) return UI_DASH;
  return Number(v).toLocaleString('vi-VN', { maximumFractionDigits: Math.max(digits, minDigits), minimumFractionDigits: minDigits });
}

/* Inline SVG sparkline. Null / NaN entries keep their x slot but draw nothing; < 2 valid points -> dash.
   Scale = min..max of the series unless opts.min / opts.max fix it (e.g. 0..100 for a score). */
function uiSpark(values, { label = '', w = 90, h = 22, digits = 1, unit = '', min, max } = {}) {
  const pts = (values || []).map((v, i) => [i, v == null ? NaN : Number(v)]).filter(p => isFinite(p[1]));
  if (pts.length < 2) return '<span class="muted-sub">—</span>';
  const ys = pts.map(p => p[1]), lo = min ?? Math.min(...ys), hi = max ?? Math.max(...ys);
  const n = Math.max(1, values.length - 1), pad = 2;
  const X = (i) => pad + i / n * (w - 2 * pad);
  const Y = (v) => hi === lo ? h / 2 : h - pad - (v - lo) / (hi - lo) * (h - 2 * pad);
  const line = pts.map(p => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' ');
  const last = pts[pts.length - 1], u = unit ? ' ' + unit : '';
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}: ${uiNumber(ys[0], digits)}${esc(u)} → ${uiNumber(last[1], digits)}${esc(u)}">
    <polyline points="${line}" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="${X(last[0]).toFixed(1)}" cy="${Y(last[1]).toFixed(1)}" r="2" fill="currentColor"/></svg>`;
}

/* Used bar (.bk-meter): `pct` of `max` filled, one tick per threshold in `marks`. null = no number: the empty rail, never 0 said as a value.
   Decoration only: the figures and the level stand beside it. */
function uiMeter(pct, marks = [], max = 100) {
  const at = (v) => (max > 0 ? Math.max(0, Math.min(100, Number(v) / max * 100)) : 0);
  return `<div class="bar bk-meter" aria-hidden="true">${pct == null ? '' : `<span style="width:${at(pct)}%"></span>`}${marks.filter(v => v != null).map(v => `<i style="left:${at(v)}%"></i>`).join('')}</div>`;
}

/* Track of one "today → later" strip row (.dp): ring = now, dot = later, over the 80–100 % and > 100 % bands of the overcommit threshold.
   later null = single mark; NaN is not drawn, Infinity lands on the edge. extra = [[class, value]], line = the decision line. */
function uiDpTrack(axisMax, now, later, { extra = [], line = 100 } = {}) {
  const at = (v) => (Math.min(v, axisMax) / axisMax) * 100;
  const mark = (cls, v) => (Number.isNaN(v) ? '' : `<i class="${cls}" style="left:${at(v)}%"></i>`);
  const seg = later === null || Number.isNaN(now) || Number.isNaN(later) ? '' : `<b class="dp-seg" style="left:${at(Math.min(now, later))}%;width:${Math.abs(at(later) - at(now))}%"></b>`;
  return `<div class="dp-tr" aria-hidden="true"><b class="dp-zone" style="left:${at(80)}%;right:${100 - at(100)}%"></b><b class="dp-zone over" style="left:${at(100)}%;right:0"></b><b class="dp-line" style="left:${at(line)}%"></b>${
    extra.map(([c, v]) => mark(c, v)).join('')}${seg}${mark('dp-now', now)}${later === null ? '' : mark('dp-after', later)}</div>`;
}
/* End of that scale: every finite value up to 200 %, at least 110; beyond it a mark sits on the edge and the text keeps the real figure. */
const uiDpMax = (vals) => Math.min(200, Math.max(110, Math.ceil(vals.filter(Number.isFinite).reduce((a, v) => Math.max(a, v), 0) / 10) * 10));
/* The scale under the strip: 0, the given marks, and % on the last. */
const uiDpAxis = (axisMax, marks) => `<div class="dp-axis" aria-hidden="true"><div>${[0, ...marks].map((v, i) => `<span style="left:${(v / axisMax) * 100}%">${uiNumber(v)}${i === marks.length ? '\u00a0%' : ''}</span>`).join('')}</div></div>`;

/* Heat table (.hs-matrix): column heads with a short form for phones, and the 5-step key. */
const uiHeatHead = (cols, short) => cols.map(c => `<th role="columnheader" scope="col"><span class="hs-full">${esc(c.label)}</span><span class="hs-short">${esc(short[c.key] || c.label)}</span></th>`).join('');
const uiHeatKey = (from, to, extra = '') => `<p class="hs-key muted-sub">${from} ${[1, 2, 3, 4, 5].map(n => `<i class="hs-${n}" aria-hidden="true"></i>`).join('')} ${to}${extra}</p>`;

/* Byte size in the largest unit that keeps the value below 1.024: "1,5 MB"; blank → dash. */
function uiBytes(n) {
  if (uiBlank(n)) return UI_DASH;
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0, v = Number(n) || 0;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${uiNumber(v, i ? 1 : 0)} ${u[i]}`;
}

/* Money: VND → "1.234.567 đ", USD → "1.234,50 USD", any other code → "1.234 EUR", '' → no unit. */
function uiMoney(v, currency = 'VND', digits) {
  if (uiBlank(v) || !isFinite(Number(v))) return UI_DASH;
  const cur = currency || '';
  const d = digits !== undefined ? digits : (cur === 'USD' ? 2 : 0);
  const n = uiNumber(v, d, cur === 'USD' ? d : 0);
  if (cur === 'VND') return `${n} đ`;
  return cur && cur !== 'mixed' ? `${n} ${esc(cur)}` : n;
}

/* The one web date format: "15/11/2026 09:30" (full), "15/11 09:30" (short) or "15/11/2026" (date), always Vietnam time (UTC+7, no DST):
   labels, reports and the server say "giờ Việt Nam", whatever the clock of the browser.
   Built by hand: vi-VN toLocaleString differs by browser ("09:30 15-11", "09:30:00 15/11/2026"). Accepts a Date.
   Unparsable input is returned as escaped text. */
function uiDateTime(iso, style = 'full') {
  if (!iso) return UI_DASH;
  const s = String(iso), bare = /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(s);      // no zone = UTC as the database stores it, not the browser's own time
  const d = new Date(+new Date(bare ? `${s.replace(' ', 'T')}Z` : iso) + 7 * 36e5);
  if (isNaN(+d)) return esc(s);                    // never hand raw input back into HTML (FE-41)
  const p = (n) => String(n).padStart(2, '0'), dm = `${p(d.getUTCDate())}/${p(d.getUTCMonth() + 1)}`, hm = `${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
  if (style === 'date') return `${dm}/${d.getUTCFullYear()}`;
  return style === 'short' ? `${dm} ${hm}` : `${dm}/${d.getUTCFullYear()} ${hm}`;
}
/* The date part of an ISO value as dd/mm/yyyy, as stored (no time-zone shift); '—' when empty. Not escaped. */
const uiDate = (iso) => (iso ? String(iso).slice(0, 10).split('-').reverse().join('/') : '—');
/* Reporting periods of ISO 27001: [[value, label]] of the last 8 quarters (current first) and 3 years. */
function uiIsoPeriods(now = new Date()) {
  const y = now.getFullYear(), q = y * 4 + Math.floor(now.getMonth() / 3);
  return [...Array.from({ length: 8 }, (_, i) => [`${Math.floor((q - i) / 4)}-Q${((q - i) % 4) + 1}`, `Quý ${((q - i) % 4) + 1}/${Math.floor((q - i) / 4)}`]),
    ...[y, y - 1, y - 2].map(v => [String(v), `Cả năm ${v}`])];
}
const uiIsoExport = (fmt, period) => (fmt === 'report' ? api.evidence.periodReport.download({ query: { period } }, `ICO_Bao_cao_ISO27001_${period}.pdf`)
  : ({ zip: api.evidence.evidenceZip, pdf: api.evidence.evidencePdf })[fmt].download({ query: { period } }, `ICO_Bang_chung_ISO27001_${period}.${fmt}`));
/* Address that opens the "Ghi điểm khắc phục" form filled in (read by isoActions). */
const uiIsoFixHref = (preset) => `#/iso/actions?${new URLSearchParams({ new: 1, ...preset })}`;
/* Runs `save` for the open dialog: closes it when done, else shows why at the field or in the status line. */
async function uiDialogRun(btn, save, form) {
  btn.disabled = true;
  try { await save(); $('#spDialog').close(); }
  catch (err) { if (!form || !uiFieldError(form, err)) uiSetStatus('#spDialogMsg', err.message, 'error'); } finally { btn.disabled = false; }
}
function uiDialogSubmit(selector, bodyOf, save) {
  const form = $(selector);
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    if (uiFormValid(form)) uiDialogRun($(`#spDialog [type="submit"]`), () => save(bodyOf(new FormData(form))), form);
  });
}
/* One <option>, selected when value and current read the same as text. */
const uiOption = (value, label, current) => `<option value="${esc(value)}"${String(value) === String(current) ? ' selected' : ''}>${esc(label)}</option>`;
/* An image file the user picked, as a data: URL. */
const uiFileDataUrl = (file) => new Promise((resolve, reject) => {
  const r = new FileReader();
  r.onload = () => resolve(r.result);
  r.onerror = () => reject(new Error('Không đọc được tệp ảnh.'));
  r.readAsDataURL(file);
});
/* A length of time in ms as "2 ngày 3 giờ" / "5 giờ 10 phút" / "7 phút"; null or negative gives ''. */
function uiDuration(ms) {
  if (ms === null || ms === undefined || !(ms >= 0)) return '';
  const m = Math.round(ms / 6e4), h = Math.floor(m / 60), day = Math.floor(h / 24);
  return day >= 2 ? `${uiNumber(day)} ngày${h % 24 ? ` ${h % 24} giờ` : ''}` : h ? `${uiNumber(h)} giờ${m % 60 ? ` ${m % 60} phút` : ''}` : `${m} phút`;
}
/* Shared by several modules (Trang chủ, AI, Passkey…): kept under the old name. */
const spTimeSafe = (iso) => uiDateTime(iso);

/* The 4 standard levels (+ info) as [pill tone, label] — same words on every page and report. */
/* One request per path shared by callers asking within ttlMs; a failed request is dropped so the next caller retries. */
const uiSharedReqs = new Map();
function apiShared(fn, ttlMs) {   // fn = a no-argument library call, e.g. api.contention.report; keyed by the function
  const hit = uiSharedReqs.get(fn);
  if (hit && Date.now() - hit.at <= ttlMs) return hit.p;
  const entry = { at: Date.now(), p: fn() };
  uiSharedReqs.set(fn, entry);
  entry.p.catch(() => { if (uiSharedReqs.get(fn) === entry) uiSharedReqs.delete(fn); });
  return entry.p;
}
const UI_LEVELS = { crit: ['crit', 'VƯỢT NGƯỠNG'], bad: ['bad', 'CẢNH BÁO'], warn: ['warn', 'THEO DÕI'], ok: ['ok', 'AN TOÀN'], info: ['na', 'Thông tin'] };   // MASTER §3 words
const uiLevelWord = (lv) => String((UI_LEVELS[lv] || [])[1] || '').toLowerCase();   // 'vượt ngưỡng' for running text
/* Hash link to one server of the Máy chủ page ({sourceKey, deviceId} of an OME device). */
const uiRackHref = (id) => `#/dcim/racks?id=${Number(id)}`;      // DX-1: a rack on Trung tâm dữ liệu → Sơ đồ & tủ
/* A device on Trung tâm dữ liệu → Thiết bị, named like racks/service._name. */
const uiDeviceLink = (x) => `<a class="inline-link" href="#/dcim/devices?id=${Number(x.id)}">${esc(x.deviceId || x.assetTag || x.serial || `#${x.id}`)}</a>`;
const uiHwHref = (o) => `#/hardware?s=${encodeURIComponent(o.sourceKey)}&d=${encodeURIComponent(o.deviceId)}`;
const uiLevelPill = (level) => uiPill(...(UI_LEVELS[level] || UI_LEVELS.info));
/* Level word under the figure of a list row (a glyph alone is not a label): visible off ok, screen-reader text on ok, nothing for na. */
const uiRowLevel = (level) => (level === 'ok' ? '<span class="sr-only">AN TOÀN</span>' : UI_LEVELS[level] ? esc(UI_LEVELS[level][1]) : '');
/* One reason {level, text} as a list item (pre-change check, upgrade plan); `unknown` = a check that could not run. */
function uiReasonItem(r) {
  const pill = r.level === 'unknown' ? uiPill('na', 'Không kiểm được') : r.level === 'info' ? uiTag('Thông tin') : uiLevelPill(r.level);
  return `<li class="pc-reason">${pill}<span>${esc(r.text)}</span></li>`;
}
/* Worst level with a count in a {crit, bad, warn} block as {cls, text}; undefined when clean. */
const uiLevelStatus = (byLevel) => {
  const lv = ['crit', 'bad', 'warn'].find(k => byLevel[k]);
  return lv ? { cls: lv, text: UI_LEVELS[lv][1] } : undefined;
};
/* Scroll a form control into view and focus it (verdict "enter data" actions). */
function uiFocusForm(sel, root = document) {
  const f = root.querySelector(sel);
  f?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  f?.focus();
}
/* "Khi mất 1 host" level: same thresholds as the Mô phỏng capacity tab (core.js cpuRamStatus); a failed N+1 is at least CẢNH BÁO. */
function uiN1Status(n1) {
  const st = cpuRamStatus(n1.cpuPct, n1.ramPct);
  if (n1.ok) return st;
  const cls = uiWorst(st.cls, 'bad');
  return { cls, text: UI_LEVELS[cls][1] };
}
function uiN1Pill(n1) {
  const st = uiN1Status(n1);
  return uiPill(st.cls, st.text, n1.ok ? 'Đạt N+1' : 'Không đạt N+1');
}

/* ---------- Files ---------- */
function uiSaveBlob(blob, filename) {
  const href = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = href; a.download = filename || 'download';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 2000);
  if (!document.querySelector('dialog:modal')) uiToast(`Đã tải xuống ${a.download}.`);      // the browser's own download mark is easy to miss
}

/* "Lưu vào kho" (Trung tâm báo cáo): every export asks the server to keep a copy; the server archives
   only what backend/app/exports.py marks archivable. */
function reportArchiveOn() { return uiPref('reportArchive', false) === true; }

/* ---------- Per-user preferences, kept on the server (/me/prefs) ----------
   Theme, history range / grouping, AI summary and archive toggles follow the user across browsers.
   localStorage mirrors them (theme is applied before sign-in, no flash) and holds the old values once,
   which are sent up the first time the server has none. */
const UI_PREF_KEYS = { theme: 'vco.theme', historyMonths: 'vco.historyMonths', historyGroup: 'vco.historyGroupV2',
  reportAi: 'vco.reportAi', reportArchive: 'vco.reportArchive', ownerScope: 'ico.ownerScope', rackSite: 'ico.rackSite' };   // ownerScope: JSON text
// Keys without a local mirror (listFilter: JSON of the last list filters) live on the server only.
const uiPrefs = { data: {}, loaded: false, loading: null, timer: null, pending: {} };
function uiPrefLocal(key) {
  if (!UI_PREF_KEYS[key]) return undefined;
  try {
    const raw = localStorage.getItem(UI_PREF_KEYS[key]);
    if (raw === null) return undefined;
    if (key === 'reportAi' || key === 'reportArchive') return raw === '1';
    if (key === 'historyMonths') return parseInt(raw, 10);
    return raw;
  } catch (err) { return undefined; }
}
function uiPref(key, fallback) {
  const v = key in uiPrefs.data ? uiPrefs.data[key] : uiPrefLocal(key);
  return v === undefined || v === null || Number.isNaN(v) ? fallback : v;
}
/* A preference kept as JSON text holding a list (recentSpend, recentEntity, pinnedPages, dcPasteCols). */
function uiPrefList(key) {
  try { const l = JSON.parse(uiPref(key, '') || '[]'); return Array.isArray(l) ? l : []; } catch (err) { return []; }
}
function uiSetPref(key, value) {
  uiPrefs.data[key] = value;
  if (UI_PREF_KEYS[key]) { try { localStorage.setItem(UI_PREF_KEYS[key], typeof value === 'boolean' ? (value ? '1' : '0') : String(value)); } catch (err) { /* private mode */ } }
  uiPrefs.pending[key] = value;
  clearTimeout(uiPrefs.timer);
  uiPrefs.timer = setTimeout(uiFlushPrefs, 400);
}
function uiFlushPrefs() {
  const body = uiPrefs.pending;
  uiPrefs.pending = {};
  if (!Object.keys(body).length || typeof api !== 'object') return;
  api.home.putPrefs({ body }).catch(() => { /* preference only */ });
}
/* After sign-in: read the server copy; values only this browser knows are sent up once. */
function uiLoadPrefs() {
  if (!uiPrefs.loading) uiPrefs.loading = uiReadPrefs().finally(() => { if (!uiPrefs.loaded) uiPrefs.loading = null; });
  return uiPrefs.loading;
}
async function uiReadPrefs() {
  let got;
  try { got = (await api.home.getPrefs()) || {}; } catch (err) { return uiPrefs.data; }
  uiPrefs.data = { ...got, ...uiPrefs.data };   // a toggle clicked while loading wins
  uiPrefs.loaded = true;
  Object.keys(UI_PREF_KEYS).forEach((k) => {
    if (!(k in uiPrefs.data)) {
      const v = uiPrefLocal(k);
      if (v !== undefined && !Number.isNaN(v)) uiPrefs.pending[k] = v;
    }
    else { try { const v = uiPrefs.data[k]; localStorage.setItem(UI_PREF_KEYS[k], typeof v === 'boolean' ? (v ? '1' : '0') : String(v)); } catch (err) { /* ignore */ } }
  });
  if (Object.keys(uiPrefs.pending).length) { Object.assign(uiPrefs.data, uiPrefs.pending); uiFlushPrefs(); }
  return uiPrefs.data;
}
/* Sign-out: the next user starts from their own server copy. */
function uiResetPrefs() { uiPrefs.data = {}; uiPrefs.loaded = false; uiPrefs.loading = null; }

/* "Xuất Excel" of a list exactly as it is filtered on screen (endpoint "Bảng đang xem", api.exportFiles.exportXlsx): sheet 1 = rows
   (plain text / numbers, same text as the screen; a VM list keeps its own IP column), sheet 2 "Ghi chú" = list name, row count, Owner
   filter, notes [[label, value]…] (filters, cut-off; empty / false entries dropped) and export time.
   cols = [{key, label, fmt?}] or [key, label, fmt?]; rows may be an async function (a list that must fetch more first) returning the
   rows, or {rows, notes}. Always pass btn: it is locked while this runs; a failure is shown with uiAlert. */
const uiXlsxButton = (attr, hasRows = true) => `<button class="btn btn-secondary btn-sm" type="button" title="Tải các dòng đang lọc (Excel)" ${attr}${hasRows ? '' : ' disabled'}><i data-lucide="sheet"></i>Xuất danh sách</button>`;
/* Text of a level ('ok' / 'warn' / 'bad' / 'crit') as on screen, '' when unknown. */
const uiLevelText = (lv) => (UI_LEVELS[lv] || [])[1] || '';
/* Shown text of the chosen option of a <select> ('' when none) — for the "Ghi chú" sheet of an export. */
const uiSelectText = (el, { skipEmpty = false } = {}) => (!el || !el.selectedOptions || !el.selectedOptions[0] || (skipEmpty && (!el.value || el.value === 'all')) ? '' : el.selectedOptions[0].textContent.trim());
/* Date-time text as on screen, '' when empty — for export rows. */
const uiDateText = (iso, style = 'full') => (iso ? uiDateTime(iso, style) : '');
async function uiExportList({ btn = null, filename, title, cols, rows, notes = [] }) {
  const was = btn ? btn.disabled : false;       // a redraw meanwhile may have set it: keep that
  if (btn) btn.disabled = true;
  try {
    if (typeof rows === 'function') {
      const got = await rows();
      if (Array.isArray(got)) rows = got; else { rows = got.rows; notes = [...notes, ...(got.notes || [])]; }
    }
    const owner = typeof ownerScopeSummary === 'function' ? ownerScopeSummary() : '';      // the screen already follows it: say so
    const info = [['Danh sách', title], ['Số dòng', rows.length], ['Bộ lọc Owner', owner],
      ...notes.filter(n => n && n[1] !== false && !uiBlank(n[1]) && String(n[1]).trim() !== ''),
      ['Xuất lúc', uiDateTime(new Date().toISOString(), 'full')]].filter(([, v]) => v !== '').map(([k, v]) => ({ k, v }));
    const columns = cols.map(c => (Array.isArray(c) ? { key: c[0], label: c[1], fmt: c[2] || null } : { key: c.key, label: c.label, fmt: c.fmt || null }));
    await api.exportFiles.exportXlsx.download({ body: { filename, sheets: [
      { name: title, columns, rows },
      { name: 'Ghi chú', columns: [{ key: 'k', label: 'Mục' }, { key: 'v', label: 'Giá trị' }], rows: info }] } }, `${filename}.xlsx`);
  } catch (err) { uiAlert(`Không xuất được Excel: ${err.message}`); }
  finally { if (btn) btn.disabled = was; }
}

/* Download what an API endpoint returns (PDF / Excel / CSV). Throws ApiError with the server's detail. */
async function uiDownload(url, options = {}, fallbackName = 'download') {
  if (typeof ownerScopeApply === 'function') url = ownerScopeApply(url);       // PDF / Excel follow the owner filter
  const headers = new Headers(options.headers || undefined);
  if (reportArchiveOn()) headers.set('X-ICO-Archive', '1');
  let res;
  try { res = await fetch(url, { credentials: 'include', ...options, headers }); } catch (err) { throw apiError(0); }
  if (res.status === 401) {
    if (window.onApiUnauthorized) window.onApiUnauthorized();
    throw new ApiError(401, 'Phiên đăng nhập đã hết hạn.');
  }
  if (!res.ok) {
    let detail = '';
    try { const data = await res.json(); if (data && data.detail) detail = data.detail; } catch (err) { /* not JSON */ }
    throw apiError(res.status, detail, res);
  }
  const cd = res.headers.get('Content-Disposition') || '';
  const utf = /filename\*=UTF-8''([^;]+)/i.exec(cd);
  const plain = /filename="?([^";]+)"?/i.exec(cd);
  let name = fallbackName;
  try { name = utf ? decodeURIComponent(utf[1]) : (plain ? plain[1] : fallbackName); } catch (err) { name = plain ? plain[1] : fallbackName; }
  uiSaveBlob(await res.blob(), name);
  return name;
}

/* Empty / loading states — one look everywhere (text is escaped; `action` is trusted HTML). */
function uiEmpty(text, action) {
  return `<div class="empty-state">${esc(text)}${action ? `<div class="empty-act">${action}</div>` : ''}</div>`;
}
/* A list its own filters emptied: how many rows there are and the way back (attr = the caller's handler attribute). */
const uiNoMatch = (total, attr, noun = 'dòng') => uiEmpty(`Không có ${noun} khớp bộ lọc (0 / ${uiNumber(total)}).`,
  `<button class="btn btn-secondary btn-sm" type="button" ${attr}>Xoá bộ lọc</button>`);
/* One-line note inside a panel (đang tải, chưa có dữ liệu…); tone = crit / warn for errors. */
function uiNote(text, tone) {
  return `<div class="empty-note${tone ? ` tone-${tone}` : ''}">${esc(text)}</div>`;
}
/* Loading / error states shared by every page (FE-22 / FE-31): one look, announced to screen readers.
   uiError keeps the server message (already written for users) and can offer one retry action. */
function uiLoading(text = 'Đang tải…') {
  return `<div class="ui-loading" role="status" aria-busy="true"><span class="sr-only">${esc(text)}</span><span class="sk" aria-hidden="true"></span><span class="sk" aria-hidden="true"></span><span class="sk" aria-hidden="true"></span></div>`;
}
/* An error block: glyph + title + the cause (readable without colour, MASTER §3) + a way on. actions: trusted HTML (buttons /
   links built by the caller); without retry / actions it offers a reload, so an error is never a dead end. */
function uiError(text, retryAttr, actions, title = 'Không hiển thị được nội dung này', kind = 'error') {   // kind 'missing': not found
  const retry = retryAttr ? `<button class="btn btn-secondary btn-sm" type="button" ${retryAttr}>Thử lại</button>`
    : actions ? '' : '<button class="btn btn-secondary btn-sm" type="button" data-ui-reload>Thử lại</button>';
  return `<div class="ui-error${kind === 'missing' ? ' ui-missing' : ''}" role="alert"><p class="ui-error-t">${esc(title)}</p><p class="ui-error-why">${esc(text)}</p>
    <p class="ui-error-act">${retry}${actions || ''}</p></div>`;
}
document.addEventListener('click', (e) => { if (/** @type {Element} */ (e.target).closest('[data-ui-reload]')) location.reload(); });
/* A long read-only list (`rows` = <li> strings): the first `n`, the rest behind one line. */
function uiListFold(rows, noun, n = 10) {
  const list = (r) => `<ul class="home-list">${r.join('')}</ul>`;
  return list(rows.slice(0, n)) + (rows.length > n ? `<details class="hm-ev-more"><summary>Xem thêm ${uiNumber(rows.length - n)} ${esc(noun)}</summary>${list(rows.slice(n))}</details>` : '');
}
/* Empty table body: one full-width row. */
function uiEmptyRow(colspan, text) {
  return `<tr><td colspan="${Number(colspan) || 1}" class="empty-note">${esc(text)}</td></tr>`;
}

/* Table body whose filters hide every one of `total` rows; no rows at all → uiEmptyRow(text). */
function uiNoMatchRow(colspan, total, attr, noun, text) {
  return total ? `<tr><td colspan="${Number(colspan) || 1}">${uiNoMatch(total, attr, noun)}</td></tr>` : uiEmptyRow(colspan, text);
}
/* A redraw that replaces the focused element drops the focus to <body>. When the page has not placed it anywhere, it goes to the same control
   of the same object (id, or the full set of data-* values), else to the region that held it; never to the neighbour row's button. */
let uiFocusWas = null;
document.addEventListener('focusin', (e) => {
  const el = /** @type {HTMLElement} */ (e.target);
  if (!el.closest || !el.closest('#mainContent') || el.closest('dialog')) { uiFocusWas = null; return; }
  const data = el.getAttributeNames().filter(a => a.startsWith('data-'));
  const own = el.id ? `#${CSS.escape(el.id)}` : data.some(a => el.getAttribute(a)) ? el.tagName + data.map(a => `[${a}="${CSS.escape(el.getAttribute(a))}"]`).join('') : '';
  const up = []; for (let p = el.parentElement; p && p.id !== 'mainContent'; p = p.parentElement) if (p.id) up.push(p.id);
  // rows that share the selector: with one row left it would be the neighbour's control
  uiFocusWas = { el, own: own && document.querySelectorAll(own).length === 1 ? own : '', up, page: location.hash.split('?')[0], until: 0 };
});
document.addEventListener('pointerdown', () => { uiFocusWas = null; }, true);
new MutationObserver(() => {
  const w = uiFocusWas;
  if (!w || w.el.isConnected || w.until) return;
  w.until = Date.now() + 3000;                       // content may come back after a request
  const same = () => {
    const hit = w.own ? [...document.querySelectorAll(w.own)].filter(x => x.getClientRects().length && !x.disabled) : [];
    return hit.length === 1 ? hit[0] : null;
  };
  const place = () => {
    if (uiFocusWas !== w || document.activeElement !== document.body || document.querySelector('dialog[open]') || w.page !== location.hash.split('?')[0]) return;
    let to = same();
    if (!to && Date.now() < w.until && document.querySelector('#mainContent [aria-busy="true"]')) { setTimeout(place, 120); return; }
    const sheet = uiSheetMode() && document.querySelector('.hm-split.hm-open .hm-detail');      // phone: never behind the open sheet
    if (sheet && !sheet.contains(to)) to = sheet.querySelector('.hm-back, button:not([disabled]), a[href]');
    if (!to) {
      to = w.up.map(id => document.getElementById(id)).find(x => x && x.getClientRects().length) || $('#pageTitle');
      if (to && !to.hasAttribute('tabindex')) { to.tabIndex = -1; to.classList.add('ui-focus-region'); }
    }
    if (to) to.focus({ preventScroll: true });
  };
  setTimeout(place, 60);                             // after the page's own focus handling
}).observe(document.documentElement, { childList: true, subtree: true });
/* A button that locks itself while its question is open cannot take the focus back when the dialog closes: give it back once it is enabled again. */
let uiOpener = null;
document.addEventListener('click', (e) => { const b = e.target.closest && e.target.closest('button'); if (b && !b.closest('#uiConfirm')) uiOpener = b; }, true);
document.addEventListener('close', () => {
  const b = uiOpener, until = Date.now() + 8000;
  const back = () => {
    if (!b || b !== uiOpener || !b.isConnected || document.activeElement !== document.body || document.querySelector('dialog[open]')) return;
    if (!b.disabled) b.focus({ preventScroll: true }); else if (Date.now() < until) setTimeout(back, 120);
  };
  setTimeout(back, 60);
}, true);
/* After a dialog's opener was redrawn the focus is on <body>: give it to the new opener, else the page title. */
function uiReturnFocus(sel) {
  const at = document.activeElement;
  if (at && at !== document.body && at.offsetParent) return;
  const to = $(sel), el = to && to.offsetParent ? to : $('#pageTitle');
  if (el !== to) el.tabIndex = -1;
  el.focus({ preventScroll: true });
}

/* Link to the page of one object (thẻ Host / VM). */
function uiEntityHref(type, name, vcenterKey, id) {
  const q = new URLSearchParams({ type, name: name || '' });
  if (vcenterKey) q.set('vc', vcenterKey);
  if (id) q.set('id', id);                      // datastore cards are addressed by CI id
  return `#/entity?${q}`;
}
function uiEntityLink(type, name, vcenterKey, strong = true) {
  if (!name) return '—';
  if ((type === 'cluster' && !vcenterKey) || !uiCan(['inventory', 'capacity'])) return esc(name);   // a cluster is only unique per vCenter
  const label = strong ? `<strong>${esc(name)}</strong>` : esc(name);
  return `<a class="entity-link" href="${esc(uiEntityHref(type, name, vcenterKey))}" title="Mở trang ${{ host: 'host', cluster: 'cluster' }[type] || 'VM'}">${label}</a>`;
}

/* System name → its detail pane (#/systems?id=N). The owner portal has no such page: plain text there. */
function uiSystemLink(id, label) {
  if (!label) return '—';
  if (!id || !uiCan('owners') || (typeof currentUser !== 'undefined' && currentUser && currentUser.accessScope === 'owner')) return esc(label);
  return `<a class="entity-link" href="#/systems?id=${encodeURIComponent(id)}" title="Mở hệ thống">${esc(label)}</a>`;
}

/* Datastore with no CI id at hand (alarm, volume, VM card): the datastore page, filtered by name. */
function uiDsLink(name) {
  if (!uiCan('capacity')) return esc(name || '—');
  return name ? `<a class="entity-link" href="#/health/datastores?q=${encodeURIComponent(name)}" title="Mở trang datastore">${esc(name)}</a>` : '—';
}

/* ---------- Charts: colours from the tokens (css/tokens.css), one Chart instance per key ---------- */
function chartPalette() {
  const cs = getComputedStyle(document.documentElement);
  const g = (name) => cs.getPropertyValue(name).trim();
  return { text:g('--text-primary'), muted:g('--text-secondary'), divider:g('--border-subtle'), primary:g('--brand'), accent:g('--accent'), ok:g('--status-ok'), warn:g('--status-warn'), bad:g('--status-bad'), crit:g('--status-crit'), faint:g('--text-tertiary'), bg:g('--bg-elevated'),
    // MASTER §8 (FE-06): at most 3 categorical series colours + `other` grey ("Khác" / total / not emphasised).
    // More categories → chartSeriesColor(i) greys out everything after the third. `seq` = one hue, light → dark,
    // only for ordered buckets (sizes, steps), never for unrelated categories.
    series: [1, 2, 3].map(i => g(`--chart-s${i}`)), other: g('--chart-s4'), deep: g('--chart-deep'),
    seq: [1, 2, 3, 4, 5].map(i => g(`--chart-seq-${i}`)),
    // MASTER.md §Biểu đồ: grid / axis ink and threshold bands (80–100 % THEO DÕI, > 100 % VƯỢT NGƯỠNG).
    grid: g('--chart-grid'), axis: g('--chart-axis'), bandWarn: g('--chart-band-warn'), bandBad: g('--chart-band-bad') };
}

/* Colour of the i-th categorical series: s1–s3, then grey (emphasise the first three, MASTER §8). */
function chartSeriesColor(i, palette) {
  const c = palette || chartPalette();
  return i < c.series.length ? c.series[i] : c.other;
}

/* Same colour at alpha a (0–1) for fills; works for #rgb / #rrggbb / rgb() tokens (replaces `color + '22'`). */
function chartAlpha(color, a) {
  const s = String(color || '').trim();
  let r, g, b;
  const hex = s.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (hex) {
    const h = hex[1].length === 3 ? hex[1].split('').map(x => x + x).join('') : hex[1];
    [r, g, b] = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16));
  } else {
    const m = s.match(/rgba?\(([^)]+)\)/i);
    if (!m) return s;
    [r, g, b] = m[1].split(',').map(x => parseFloat(x));
  }
  return `rgba(${r}, ${g}, ${b}, ${a})`;
}

/* Chart.js is a lazy vendor module (routes.js MODULES.chart). uiChart(canvas, config) is the only place that calls
   `new Chart`: it returns a handle at once (destroy() works before the library has loaded) and draws when ready.
   `config` may be a function: it is called for every draw and again on 'ico-theme', so palette colours follow the theme. */
let uiChartInit = false;
function uiChart(el, config) {
  const onTheme = () => { if (el && !el.isConnected) h.destroy(); else make(); };
  const h = { chart: null, dead: false, destroy() { this.dead = true; document.removeEventListener('ico-theme', onTheme); if (this.chart) { this.chart.destroy(); this.chart = null; } } };
  const make = () => {
    if (h.dead || !el || !el.isConnected) return;
    if (!uiChartInit) {
      uiChartInit = true;
      // product font instead of Chart.js' Helvetica default; vi-VN ticks / tooltips (1.234,5)
      Chart.defaults.font.family = '"Inter Variable", Inter, "Noto Sans", system-ui, sans-serif';
      Chart.defaults.locale = 'vi-VN';
      Chart.register(uiChartTablePlugin, uiSeriesStylePlugin);
    }
    const old = Chart.getChart(el);
    if (old) old.destroy();
    h.chart = new Chart(el, typeof config === 'function' ? config() : config);
  };
  if (typeof config === 'function') document.addEventListener('ico-theme', onTheme);
  if (typeof Chart !== 'undefined') make(); else uiRequire('chart').then(make, (e) => uiAlert(e.message));
  return h;
}

/* ECharts (timeline / sankey / heatmap — MASTER §8 exception) is a lazy vendor module (routes.js MODULES.echarts); this is the
   only place that calls `echarts.init`. build(palette) returns an option; `tipText(params)` (plain text, \n = new line) replaces any
   HTML formatter, so tooltips are always escaped. Redraws on theme change, resizes with the box, animation off for reduced motion.
   Returns a handle at once; destroy() works before the library has loaded (dispose() is its alias). A new chart on an element that
   already has one replaces it, and every chart whose element left the page is destroyed whenever a new one is made. */
const uiECharts = new Set();
function uiEChart(el, build, onClick) {
  for (const o of uiECharts) if (!o.el.isConnected) o.destroy();
  if (el._uiChart) el._uiChart.destroy();
  const h = { el, chart: null, dead: false, ro: null, mo: null,
    draw() {
      if (!h.chart) return;
      if (!el.isConnected) { h.destroy(); return; }   // page left without destroy(): drop observers
      const p = chartPalette(), o = build(p), tip = o.tipText;
      delete o.tipText;
      h.chart.setOption({ aria: { enabled: true }, animation: !matchMedia('(prefers-reduced-motion: reduce)').matches,
        textStyle: { color: p.text, fontFamily: '"Inter Variable", Inter, "Noto Sans", system-ui, sans-serif' },
        ...o, ...(tip ? { tooltip: { confine: true, backgroundColor: p.bg,
          borderColor: p.divider, textStyle: { color: p.text }, ...o.tooltip, formatter: (x) => esc(tip(x)).replace(/\n/g, '<br>') } } : {}) }, true);
    },
    dispose() { this.destroy(); },
    destroy() { this.dead = true; uiECharts.delete(this); if (el._uiChart === this) el._uiChart = null; if (this.ro) this.ro.disconnect(); if (this.mo) this.mo.disconnect(); if (this.chart) { this.chart.dispose(); this.chart = null; } } };
  const make = () => {
    if (h.dead || !el || !el.isConnected) return;
    h.chart = echarts.init(el, null, { renderer: 'svg' });
    if (onClick) h.chart.on('click', onClick);
    h.ro = new ResizeObserver(() => { if (h.chart) h.chart.resize(); });
    h.ro.observe(el);
    h.mo = new MutationObserver(() => h.draw());
    h.mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    h.draw();
  };
  el._uiChart = h; uiECharts.add(h);
  if (typeof echarts !== 'undefined') make(); else uiRequire('echarts').then(make, (e) => uiAlert(e.message));
  return h;
}

/* Timeline (ECharts): lanes on a time axis, point = one bucket of one lane (count when several), shape = MASTER §3 glyph of the worst level.
   pts: [{ t (ms), lane (index), level, tip (plain text), href, obj, title, ip, n (count the point stands for, default 1) }]. Default axis = last 30 days up to now (older points widen it);
   opts.min / max (ms) set it, so future points can show; opts.fit = the points ± 10 %; opts.bucket (ms) replaces the automatic size (points are then grouped by floor(t / bucket)); opts.describedBy = id read by the chart when there is no <details> table. Bucket = 10 min (axis ≤ 2 days), 1 hour (≤ 45 days), else 1 day.
   The chart is drawn only when the box is ≥ 480 px wide and the points fall on ≥ 3 distinct times; otherwise the table below is the view. */
const UI_TL_SYMBOL = { ok: 'circle', warn: 'path://M0,50 Q50,0 100,50 Q50,100 0,50 Z M50,30 A20,20 0 1,0 50,70 A20,20 0 1,0 50,30 Z',   // eye
  bad: 'triangle', crit: 'path://M30,5 L70,5 L95,30 L95,70 L70,95 L30,95 L5,70 L5,30 Z' };   // octagon
let uiTlSeq = 0;
const UI_TL_MAX = 400, UI_TL_DAYS = 30, UI_TL_TIP_LINES = 6, UI_TL_MIN_WIDTH = 480;
/* opts: table (HTML of the real table, '' = the page's own list is the table), note (muted line under the chart, stays when the chart is not drawn),
   read (how-to-read line, inside the box so it goes with the chart), legend (extra tags), levels (4 level pills), changeTag (the "no level" tag). */
function uiTimelineHtml({ table = '', note = '', read = '', legend = [], levels = true, changeTag = true } = {}) {
  const tags = `${levels ? `${['ok', 'warn', 'bad', 'crit'].map(uiLevelPill).join('')}${changeTag ? uiTag('Thay đổi / không mức') : ''}` : ''}${legend.map(t => uiTag(t)).join('')}`;
  return `<div data-ui-tl-box><div class="ui-tl" data-ui-tl role="group" aria-label="Timeline"></div>
    <div class="ui-tl-legend" aria-label="Chú giải">${tags}<span data-ui-tl-now>${uiTag('┆ Bây giờ')}</span></div>${read ? `<p class="muted-sub">${esc(read)}</p>` : ''}</div>${note ? `<p class="muted-sub">${esc(note)}</p>` : ''}
    ${table ? `<details class="chart-table"><summary>Xem bảng</summary>${table}</details>` : ''}`;
}

/* Bucket size (ms, tip label) by axis length. */
function uiTimelineBucket(span) {
  return span <= 2 * 864e5 ? 6e5 : span <= 45 * 864e5 ? 36e5 : 864e5;
}
const uiTimelineLabel = (size) => size === 864e5 ? 'cả ngày' : `+ ${uiDuration(size)}`;

/* Points of the same lane and bucket become one marker (worst level, count, tooltip lists them). */
const UI_VN_OFFSET = 7 * 36e5;   // day buckets = Vietnam days (UTC+7, no DST), same as the server
function uiTimelineBuckets(pts, size) {
  const m = new Map(), off = size === 864e5 ? UI_VN_OFFSET : 0, start = (t) => Math.floor((t + off) / size) * size - off;
  for (const x of pts) {
    const s = start(x.t), k = `${x.lane}|${s}`, b = m.get(k);
    if (b) b.items.push(x); else m.set(k, { lane: x.lane, items: [x], s, t: s + size / 2 });
  }
  return [...m.values()].map(b => {
    const level = uiWorst('', ...b.items.map(x => x.level).filter(Boolean));
    const n = b.items.reduce((s, x) => s + (x.n || 1), 0), followed = b.items.reduce((s, x) => s + (x.followed || 0), 0), one = b.items.length === 1, lines = b.items.slice(0, UI_TL_TIP_LINES).map(x => x.tip);
    return { t: one ? b.items[0].t : b.t, s: b.s, lane: b.lane, level, n, followed, href: one ? b.items[0].href : '', raw: one ? b.items[0] : null,
      tip: one ? lines[0] : `${n} mục (${uiDateTime(b.s, size === 864e5 ? 'date' : 'short')} ${uiTimelineLabel(size)})\n${lines.join('\n')}${b.items.length > lines.length ? `\n… và ${b.items.length - lines.length} mục khác (xem bảng)` : ''}` };
  });
}

const UI_TL_LABEL_PX = 52;      // one mark label ("Bây giờ") with its gap
function uiTimelineDraw(root, lanes, pts, opts = {}) {
  const el = root.querySelector('[data-ui-tl]');
  if (!el) return null;
  const now = Date.now(), ts0 = pts.map(x => x.t);
  let min = opts.min ?? Math.min(now - UI_TL_DAYS * 864e5, ...ts0), max = opts.max ?? now;
  if (opts.fit && ts0.length) {   // axis = the points + 10 % (at least one bucket) on both sides
    const lo0 = Math.min(...ts0), hi0 = Math.max(...ts0), pad = Math.max((hi0 - lo0) * 0.1, opts.bucket || uiTimelineBucket(hi0 - lo0));
    min = lo0 - pad; max = hi0 + pad;
  }
  const size = opts.bucket || uiTimelineBucket(max - min);
  const data = uiTimelineBuckets(pts.filter(x => x.t >= min && x.t <= max), size);
  for (const x of data) x.t = Math.min(max, Math.max(min, x.t));   // a bucket centre past the axis end would be clipped away
  if (!el.clientWidth && el.isConnected) {   // inside a hidden tab: decide (chart or table) once it is shown
    for (const o of uiECharts) if (!o.el.isConnected) o.destroy();
    if (el._uiChart) el._uiChart.destroy();
    const ro = new ResizeObserver(() => { if (el.clientWidth) { h.destroy(); uiTimelineDraw(root, lanes, pts, opts); } });
    const h = { el, destroy() { ro.disconnect(); uiECharts.delete(h); if (el._uiChart === h) el._uiChart = null; }, dispose() { h.destroy(); } };
    ro.observe(el);
    uiECharts.add(h);
    el._uiChart = h;
    return h;
  }
  const table = root.querySelector('details.chart-table');
  if (el.clientWidth < UI_TL_MIN_WIDTH || new Set(data.map(x => x.s)).size < 3) {   // too narrow / too few times: the table is the view
    el.closest('[data-ui-tl-box]').remove();
    if (table) table.open = true;
    return null;
  }
  if (table && !table.id) table.id = `ui-tl-table-${++uiTlSeq}`;
  const desc = table ? table.id : opts.describedBy;
  if (desc) el.setAttribute('aria-describedby', desc);
  const showNow = now >= min && now <= max;
  // points packed into a small part of the axis (e.g. a new install, one busy hour): open zoomed on them, the slider still shows the whole axis
  const ts = data.map(x => x.t), lo = Math.min(...ts), hi = Math.max(...ts, showNow ? now : -Infinity), pad = Math.max((hi - lo) * 0.1, size);
  const zoom = hi - lo < (max - min) / 4 ? { startValue: Math.max(min, lo - pad), endValue: Math.min(max, hi + pad) } : {};
  root.querySelector('[data-ui-tl-now]').hidden = !showNow;
  el.style.height = `${126 + lanes.length * 44}px`;
  const symbol = opts.symbol || ((x) => UI_TL_SYMBOL[x.level] || 'circle');
  return uiEChart(el, (p) => {
    const color = { ok: p.ok, warn: p.warn, bad: p.bad, crit: p.crit };
    const lines = [...(opts.marks || []), ...(showNow ? [{ t: now, label: 'Bây giờ' }] : [])].filter(m => m.t >= min && m.t <= max).sort((a, b) => a.t - b.t);
    // marks closer than a label is wide share one label ("Mở · Nhận"): every line stays, the texts never overlap
    const pxMs = ((zoom.endValue ?? max) - (zoom.startValue ?? min)) / Math.max(1, el.clientWidth - 120);
    lines.forEach((m, i) => {
      const head = lines.slice(0, i).findLast(x => x.text);
      if (head && (m.t - head.t) / pxMs < UI_TL_LABEL_PX * head.k) { head.text += ` · ${m.label}`; head.k++; m.text = ''; } else { m.text = m.label; m.k = 1; }
    });
    return {
      grid: { left: 8, right: 36, top: 28, bottom: 58, containLabel: true },
      // dense hours stay readable: wheel / pinch zoom on the chart + a slider under the axis
      dataZoom: [{ type: 'inside', filterMode: 'none', ...zoom }, { type: 'slider', filterMode: 'none', ...zoom, height: 16, bottom: 6, showDetail: false, borderColor: p.divider, textStyle: { color: p.muted } }],
      tooltip: { trigger: 'item' },
      tipText: (x) => x.data.tip,
      xAxis: { type: 'time', min, max, axisLabel: { color: p.muted, hideOverlap: true,   // ECharts picks the level from the zoom: hours inside a day, the year once the axis crosses one
        formatter: { year: '{yyyy}', month: '{MM}/{yyyy}', day: max - min > 300 * 864e5 ? '{dd}/{MM}/{yyyy}' : '{dd}/{MM}', hour: '{HH}:{mm}', minute: '{HH}:{mm}', second: '{HH}:{mm}', millisecond: '{HH}:{mm}' } }, axisLine: { lineStyle: { color: p.axis } }, splitLine: { lineStyle: { color: p.grid } } },
      yAxis: { type: 'category', data: lanes, inverse: true, axisLabel: { color: p.muted }, axisLine: { lineStyle: { color: p.axis } }, splitLine: { show: true, lineStyle: { color: p.grid } } },
      series: [{ type: 'scatter', cursor: 'pointer', labelLayout: { hideOverlap: true },
        markLine: lines.length ? { silent: true, symbol: 'none', lineStyle: { color: p.muted, type: 'dashed' }, label: { color: p.muted, fontSize: 11, position: 'start' },
          data: lines.map(m => ({ xAxis: m.t, label: { formatter: m.text, show: !!m.text } })) } : undefined,
        markArea: opts.areas && opts.areas.length ? { silent: true, itemStyle: { color: chartAlpha(p.muted, 0.1) }, label: { color: p.muted, fontSize: 11, position: 'insideBottom' },
          data: opts.areas.map(a => [{ xAxis: a.from, name: a.label || '' }, { xAxis: a.to }]) } : undefined,
        data: data.map(x => ({ value: [x.t, x.lane], tip: x.tip, href: x.href,
          symbol: symbol(x.raw || x), symbolSize: x.n > 1 ? 18 : 13,
          label: { show: x.n > 1, position: 'top', formatter: String(x.n), color: p.text, fontSize: 11 },
          itemStyle: { color: color[x.level] || p.series[0], borderColor: p.text, borderWidth: 1 } })) }],
    };
  }, (e) => { if (e.data && e.data.href) location.hash = e.data.href; });
}

/* The chart as a real table: one row per item, newest first. */
function uiTimelineTable(pts) {
  const ip = pts.some(x => x.ip);      // no row has one (incidents only): no empty column
  const link = (x, text) => x.href ? `<a href="${esc(x.href)}">${esc(text)}</a>` : esc(text);
  return `<div class="table-scroll" role="region" tabindex="0" aria-label="Timeline dạng bảng"><table class="data-table ui-tl-table"><thead><tr><th>Thời điểm</th><th>Mức</th><th>Đối tượng</th>${ip ? '<th>IP</th>' : ''}<th>Tiêu đề</th></tr></thead>
    <tbody>${pts.slice(0, UI_TL_MAX).map(x => `<tr><td>${esc(uiDateTime(x.t, 'short'))}</td><td>${x.level ? uiLevelPill(x.level) : uiTag('Thay đổi')}</td><td>${esc(x.obj || UI_DASH)}</td>${ip ? `<td class="mono">${esc(x.ip || UI_DASH)}</td>` : ''}<td>${link(x, x.title)}</td></tr>`).join('')}${pts.length > UI_TL_MAX ? `<tr><td colspan="${ip ? 5 : 4}" class="muted-sub">… và ${fmtInt(pts.length - UI_TL_MAX)} mục khác</td></tr>` : ''}</tbody></table></div>`;
}

function destroyChart(key) {
  if (appState.charts[key]) { appState.charts[key].destroy(); appState.charts[key] = null; }
}

/* ---------- Sortable tables (state in appState.sort.table) ---------- */
function applySort(rows, tableKey, valueFn) {
  const s = appState.sort.table[tableKey];
  if (!s) return rows;
  const sorted = [...rows].sort((a, b) => {
    const av = valueFn(a, s.key), bv = valueFn(b, s.key);
    if (typeof av === 'string' || typeof bv === 'string') return String(av).localeCompare(String(bv)) * (s.dir === 'asc' ? 1 : -1);
    const an = isFinite(av) ? av : -Infinity, bn = isFinite(bv) ? bv : -Infinity;
    return (an - bn) * (s.dir === 'asc' ? 1 : -1);
  });
  return sorted;
}

function bindSortableHeaders(tableId, tableKey, renderFn) {
  $$(`#${tableId} th[data-key]`).forEach(th => {
    th.onclick = (e) => {
      if (e.target.closest('button:not(.th-sort)')) return;   // ⓘ inside the header explains, it does not sort
      const key = th.dataset.key;
      const current = appState.sort.table[tableKey];
      let dir = 'desc';
      if (current && current.key === key) dir = current.dir === 'desc' ? 'asc' : 'desc';
      appState.sort.table[tableKey] = { key, dir };
      renderFn();
      highlightSortHeaders(tableId, tableKey);
      const again = $(`#${tableId} th[data-key="${key}"] .th-sort`);   // the table was rebuilt: keep the keyboard where it was
      if (again && e.detail === 0) again.focus();
    };
    if (!th.querySelector('.th-sort')) {   // a real button names the column and takes Enter / Space (ⓘ stays outside it)
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'th-sort';
      while (th.firstChild && !(th.firstChild.nodeType === 1 && /** @type {Element} */ (th.firstChild).matches('.info-tip, .info-tip-pop'))) b.append(th.firstChild);
      th.prepend(b);
    }
  });
}

/* Any read-only list table: `data-ui-sort` on the <table> makes its headers sort the rows on screen (text, vi-VN numbers, dd/mm/yyyy;
   `data-v` on a cell gives the raw value, `data-nosort` on a header leaves it out). Two columns' worth of state lives in the DOM:
   shortcut: a redraw goes back to the server order; keep the choice per table when a page redraws often. */
function uiSortUpgrade(root) {
  root.querySelectorAll('table[data-ui-sort]:not([data-sorted-ready])').forEach(t => {
    t.dataset.sortedReady = '1';
    t.querySelectorAll('thead tr:last-child > th:not([data-nosort])').forEach((/** @type {HTMLElement} */ th) => {
      if (!th.textContent.trim() || th.querySelector('.th-sort, input') || th.colSpan > 1) return;
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'th-sort'; b.dataset.uiSortCol = '';
      while (th.firstChild && !(th.firstChild.nodeType === 1 && /** @type {Element} */ (th.firstChild).matches('.info-tip, .info-tip-pop'))) b.append(th.firstChild);
      th.prepend(b);
    });
  });
}
function uiSortValue(/** @type {HTMLElement} */ td) {
  if (!td) return null;
  if (td.dataset.v !== undefined) return td.dataset.v === '' ? null : isNaN(Number(td.dataset.v)) ? td.dataset.v : Number(td.dataset.v);
  const t = td.textContent.trim(), d = /^(\d{2})\/(\d{2})(?:\/(\d{4}))?(?:\s+(\d{2}):(\d{2}))?(?![\d/])/.exec(t);
  if (!t || t === '—') return null;
  if (d) {      // "25/12 08:00" has no year: the one that is not more than half a year ahead
    const at = (y) => +new Date(y, +d[2] - 1, +d[1], +(d[4] || 0), +(d[5] || 0)), y = new Date().getFullYear();
    return d[3] ? at(+d[3]) : at(y) - Date.now() > 183 * 864e5 ? at(y - 1) : at(y);
  }
  const n = /^[+\-−]?[\d.]+(,\d+)?(?=$|[\s\u00a0%])/.exec(t);
  return n ? Number(n[0].replace(/\./g, '').replace(',', '.').replace('−', '-')) : t;
}
document.addEventListener('click', (e) => {
  const b = /** @type {Element} */ (e.target).closest('[data-ui-sort-col]');
  if (!b) return;
  const th = /** @type {HTMLTableCellElement} */ (b.closest('th')), body = th.closest('table').tBodies[0];
  const asc = th.getAttribute('aria-sort') === 'descending' || (!th.hasAttribute('aria-sort') && !th.classList.contains('num'));
  th.parentElement.querySelectorAll('th').forEach(x => { x.removeAttribute('aria-sort'); x.classList.remove('sorted', 'sorted-asc'); });
  th.setAttribute('aria-sort', asc ? 'ascending' : 'descending'); th.classList.add(asc ? 'sorted-asc' : 'sorted');
  const col = th.cellIndex, key = new Map([...body.rows].map(r => [r, uiSortValue(/** @type {HTMLElement} */ (r.cells[col]))]));
  [...body.rows].sort((x, y) => {
    const a = key.get(x), c = key.get(y);
    if (a === null || c === null) return (a === null ? 1 : 0) - (c === null ? 1 : 0);      // blanks last both ways
    return (typeof a === 'number' && typeof c === 'number' ? a - c : String(a).localeCompare(String(c), 'vi', { numeric: true })) * (asc ? 1 : -1);
  }).forEach(r => body.append(r));
});

function highlightSortHeaders(tableId, tableKey) {
  const s = appState.sort.table[tableKey];
  $$(`#${tableId} th[data-key]`).forEach(th => {
    th.classList.remove('sorted', 'sorted-asc');
    th.removeAttribute('aria-sort');
    if (s && th.dataset.key === s.key) { th.classList.add(s.dir === 'desc' ? 'sorted' : 'sorted-asc'); th.setAttribute('aria-sort', s.dir === 'desc' ? 'descending' : 'ascending'); }
  });
}

/* ---------- Data marks (MASTER.md §7–8) ----------
   uiBullet: % of the overcommit limit as a bar with notches at 80 % (THEO DÕI) and 100 % (limit).
   The fill is the series color, never a status color: the status is said by the pill next to it.
   Scale 0–120 % so an overrun is visible past the 100 % notch. */
function uiBullet(pct, label) {
  const ok = isFinite(pct);
  const w = ok ? Math.max(0, Math.min(pct, 120)) / 1.2 : 0;
  const text = ok ? `${fmtNum(pct, 1)}\u00a0%` : 'NA';
  return `<span class="bullet${ok && pct > 100 ? ' over' : ''}" role="img" aria-label="${esc(`${label ? `${label}: ` : ''}${text} ngưỡng`)}"><i style="width:${w.toFixed(2)}%"></i></span>`;
}

/* uiVerdict: conclusion first (MASTER §1.2, §6) — level pill + scope line, one sentence, optional points. */
/* A verdict carries at most 3 points; the rest fold under "Thêm N ý" (MASTER §1.2: one conclusion, not a report). */
function uiVerdictPoints(points) {
  if (!points || !points.length) return '';
  const li = (p) => `<li>${esc(p)}</li>`;
  return `<ul class="verdict-points">${points.slice(0, 3).map(li).join('')}</ul>${points.length > 3
    ? `<details class="verdict-more"><summary>Thêm ${points.length - 3} ý</summary><ul class="verdict-points">${points.slice(3).map(li).join('')}</ul></details>` : ''}`;
}

/* Verdict band (MASTER §1): main = status + one sentence; aside = the evidence the KPI strip does not show and the next step.
   Two columns from 1360 px — the band used to stop at 44ch and leave up to 940 px empty on the right (critique 25/11/2026);
   stacked below. HTML arguments are already escaped by the caller. The aside stays empty (no whitespace) when there is
   nothing to put in it, so the band keeps one column. */
function uiVerdictInner(metaHtml, h2Html, asideHtml) {
  return `<div class="verdict-main"><div class="verdict-meta">${metaHtml}</div><h2>${h2Html}</h2></div><div class="verdict-aside">${asideHtml || ''}</div>`;
}
function uiVerdictBand(cls, metaHtml, h2Html, asideHtml, label) {
  return `<section class="verdict tone-rule-${esc(cls)}" aria-label="${esc(label || 'Kết luận')}">${uiVerdictInner(metaHtml, h2Html, asideHtml)}</section>`;
}
function uiVerdict(level, meta, sentence, points, label, actionsHtml = '') {
  const [cls, word] = UI_LEVELS[level] || UI_LEVELS.info;
  return uiVerdictBand(cls, `${uiPill(cls, word)}${meta ? `<span>${esc(meta)}</span>` : ''}`, esc(sentence),
    uiVerdictPoints(points) + (actionsHtml ? `<div class="verdict-decision">${actionsHtml}</div>` : ''), label);
}

/* Devices in use past the age limit (dc_assets summary): one level on Trung tâm dữ liệu → Tổng quan and → Thiết bị. */
/* No device with an in-service date = no conclusion (never AN TOÀN): a neutral pill. */
const uiAgedStatus = (s) => {
  if (!s.ge5 && !s.crit && s.total && s.unknown >= s.total) return { cls: 'na', text: 'Chưa đủ dữ liệu' };
  const [cls, text] = UI_LEVELS[s.crit ? 'crit' : s.ge5 ? 'bad' : 'ok']; return { cls, text };
};
/* "Dùng từ N năm" cell (Thiết bị, Tổng quan DC): no date at all = no number and no AN TOÀN pill. */
function uiAgedCell(s, limit) {
  const status = uiAgedStatus(s), none = status.cls === 'na';
  return { label: `Dùng từ ${limit} năm`, valueHtml: none ? '—' : `${fmtInt(s.ge5)}<small>thiết bị</small>`, status,
    subHtml: none ? `${fmtInt(s.unknown)} thiết bị chưa có ngày` : `${fmtInt(s.crit)} không còn bảo hành phần cứng${s.unknown ? ` · ${fmtInt(s.unknown)} thiết bị chưa có ngày` : ''}` };
}

/* uiKpiStrip: one joined band of KPIs (label, value, small unit, sub, optional bullet + status pill). */
function uiKpiStrip(items) {
  return `<div class="kpi-strip" data-n="${items.length}">${items.map(k => `<div class="kpi-cell${k.muted ? ' muted' : ''}${k.status && /^(warn|bad|crit)$/.test(k.status.cls) ? ` is-${k.status.cls}` : ''}">
      <div class="kpi-l">${k.tip ? k.label.split(' ').map((w, i, a) => i < a.length - 1 ? esc(w) : `<span class="nowrap">${esc(w)}${uiInfo(k.tip, k.label)}</span>`).join(' ') : esc(k.label)}</div>
      <div class="kpi-v">${k.valueHtml !== undefined ? k.valueHtml : esc(k.value)}${k.unit ? `<small>${esc(k.unit)}</small>` : ''}</div>
      ${k.subHtml !== undefined ? `<div class="kpi-s">${k.subHtml}</div>` : k.sub ? `<div class="kpi-s">${esc(k.sub)}</div>` : ''}
      ${k.pct !== undefined && k.pct !== null ? `<div class="kpi-b">${uiBullet(k.pct, k.label)}${k.status ? uiPill(k.status.cls, k.status.text) : ''}</div>`
        : k.status ? `<div class="kpi-st">${uiPill(k.status.cls, k.status.text)}</div>` : ''}
    </div>`).join('')}</div>`;
}

/* uiSmallMultiples: one cell per entity (cluster / vCenter) with CPU / RAM (/ Storage) bullets. */
function uiSmallMultiples(rows, opts = {}) {
  if (!rows.length) return uiEmpty(opts.empty || 'Chưa có dữ liệu.');
  return `<div class="sm-grid">${rows.map(r => `<article class="sm-cell">
      <h3 class="sm-h"><span class="sm-name">${r.nameHtml || esc(r.name)}</span>${r.status ? uiPill(r.status.cls, r.status.text) : ''}</h3>
      ${r.metrics.map(m => `<div class="sm-row"><span>${esc(m.label)}</span>${uiBullet(m.pct, `${r.name} ${m.label}`)}<b class="num">${isFinite(m.pct) ? `${fmtNum(m.pct, 1)} %` : 'NA'}</b></div>`).join('')}
      ${r.sub ? `<p class="sm-sub">${esc(r.sub)}</p>` : ''}</article>`).join('')}</div>
    ${opts.legend === false ? '' : '<p class="sm-legend">% của ngưỡng overcommit. Vạch mảnh = 80 % (bắt đầu THEO DÕI), vạch đậm = 100 % (ngưỡng).</p>'}`;
}

/* Common Chart.js scales / legend in design tokens (grid, axis ink, product font). */
/* Chart.js plugin: dashed threshold lines with a label. options.plugins.annotationThreshold =
   { value, label, color } or { axis: 'x' | 'y', lines: [{ value, label, color }] } (axis 'x' = vertical lines, horizontal bars). */
const uiThresholdPlugin = {
  id: 'annotationThreshold',
  afterDraw(chart, _args, opts) {
    if (!opts) return;
    const lines = opts.lines || (opts.value === undefined ? [] : [opts]);
    const axis = opts.axis || 'y', sc = chart.scales[axis], area = chart.chartArea, ctx = chart.ctx;
    if (!sc) return;
    lines.forEach(l => {
      if (l.value > sc.max) return;
      const px = sc.getPixelForValue(l.value), color = l.color || chartPalette().crit;
      ctx.save();
      ctx.setLineDash([5, 4]); ctx.strokeStyle = color; ctx.lineWidth = 1.2; ctx.beginPath();
      if (axis === 'x') { ctx.moveTo(px, area.top); ctx.lineTo(px, area.bottom); } else { ctx.moveTo(area.left, px); ctx.lineTo(area.right, px); }
      ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = color; ctx.font = '600 10px sans-serif';
      if (axis === 'x') {     // label right of the line, or left of it when it would leave the plot
        const right = px + 4 + ctx.measureText(l.label || '').width <= area.right;
        ctx.textAlign = right ? 'left' : 'right'; ctx.fillText(l.label || '', right ? px + 4 : px - 4, area.top + 10);
      }
      else { ctx.textAlign = 'right'; ctx.fillText(l.label || '', area.right - 4, px - 4); }
      ctx.restore();
    });
  },
};

/* Scroll the menu (not the page) so the open entry is visible: down the column, or across the strip (< 1024 px: centred). */
function uiRevealInNav(item) {
  const nav = item && item.closest('#mainNav');
  if (!nav) return;
  if (nav.scrollWidth > nav.clientWidth) { nav.scrollLeft = item.offsetLeft - (nav.clientWidth - item.offsetWidth) / 2; return; }
  const r = item.getBoundingClientRect(), n = nav.getBoundingClientRect();
  if (r.bottom > n.bottom) nav.scrollTop += r.bottom - n.bottom + 8;
  else if (r.top < n.top) nav.scrollTop -= n.top - r.top + 8;
}

function uiChartBase(colors, extra = {}) {
  return Object.assign({ maintainAspectRatio: false, responsive: true,
    plugins: { legend: { labels: { color: colors.text, boxWidth: 12, boxHeight: 12 } } },
    scales: { x: { ticks: { color: colors.axis || colors.muted }, grid: { color: colors.grid || colors.divider } },
              y: { beginAtZero: true, ticks: { color: colors.axis || colors.muted }, grid: { color: colors.grid || colors.divider } } } }, extra);
}


/* ---------- Accessible names for generated form controls (ui-ux-pro-max review, WCAG 1.3.1 / 4.1.2) ----------
   Many tables and toolbars are built from template strings with placeholder-only inputs. Give every visible
   control without a label an aria-label from, in order: its column header, its placeholder, the short text just
   before it. Runs after DOM changes (batched per frame); never overrides a real <label>, aria-label or title. */
const uiAutoLabelSeen = new WeakSet();   // each control is named once: re-scanning every control on every DOM change grew with the session (perf audit 01/12)
function uiAutoLabel(root) {
  (root || document).querySelectorAll('input:not([type=hidden]):not([type=file]), select, textarea').forEach(el => {
    if (uiAutoLabelSeen.has(el)) return;
    uiAutoLabelSeen.add(el);
    if ((el.labels && el.labels.length) || el.hasAttribute('aria-label') || el.hasAttribute('aria-labelledby') || el.title) return;
    let name = '';
    const cell = el.closest('td');
    if (cell) {
      const table = cell.closest('table');
      const head = table && table.tHead && table.tHead.rows[0];
      let col = 0;
      for (const c of cell.parentElement.cells) { if (c === cell) break; col += c.colSpan || 1; }
      if (head) { let i = 0; for (const th of head.cells) { if (col >= i && col < i + (th.colSpan || 1)) { name = th.textContent; break; } i += th.colSpan || 1; } }
    }
    if (!name) {   // <div class="field"><label>Tên</label><input></div>: the label is not tied to the control
      const field = el.closest('.field');
      const lab = field && field.querySelector(':scope > label, :scope > span');
      if (lab && !lab.contains(el)) name = [...lab.childNodes].filter(n => !(/** @type {Element} */ (n)).matches?.('.info-tip, .info-tip-pop')).map(n => n.textContent).join('');
    }
    if (!name) name = el.getAttribute('placeholder') || '';
    if (!name) { const prev = el.previousElementSibling; if (prev && /^(SPAN|B|STRONG|SMALL|LABEL)$/.test(prev.tagName)) name = prev.textContent; }
    name = name.replace(/\s+/g, ' ').trim();
    if (name) el.setAttribute('aria-label', name.slice(0, 80));
  });
}
/* A table wrapper that actually scrolls must be reachable by keyboard (WCAG 2.1.1, MASTER §7): give it focus, the region
   role and a name (its caption, else the panel title) unless the view already did. Wrappers that fit need no tab stop. */
function uiScrollRegions(root) {
  root.querySelectorAll('.table-scroll:not([tabindex])').forEach(el => {
    if (el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1) return;
    el.tabIndex = 0;
    el.setAttribute('role', 'region');
    if (!el.hasAttribute('aria-label') && !el.hasAttribute('aria-labelledby')) {
      const cap = el.querySelector('caption'), panel = el.closest('.panel'), title = panel && panel.querySelector('.panel-title');
      el.setAttribute('aria-label', ((cap || title || {}).textContent || 'Bảng').replace(/\s+/g, ' ').trim().slice(0, 80));
    }
  });
}
(function () {
  let queued = false;
  const run = () => { queued = false; uiAutoLabel(document); uiTipUpgrade(document); uiScrollRegions(document); uiSortUpgrade(document); };
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(run); } };
  const start = () => {
    run();
    new MutationObserver(later).observe(document.body, { childList: true, subtree: true });
    window.addEventListener('resize', later);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();


/* ---------- Ô ngày dd/mm/yyyy (infra-ops core/ui/date-input.tsx) ----------
   Markup stays `<input id="x" data-date value="yyyy-mm-dd" min max required>`; uiDateUpgrade turns the input itself into
   the hidden carrier (same element, same id / name / listeners): its `.value` is always ISO or "" — every `$('#x').value`
   and FormData keeps working — and puts a text box (dd/mm/yyyy, also d/m/yyyy, - or . ) + a calendar popover before it.
   Why not the native date input: it follows the browser locale (mm/dd/yyyy on English systems) and `showPicker()` on a
   hidden native input cannot be keyboard-driven or positioned. The calendar is a native popover inside the field, so it
   works inside a modal <dialog> (a body-level popover would be inert there).
   `data-datetime` = the same box with a 24 h time: dd/mm/yyyy hh:mm on screen, "yyyy-mm-ddThh:mm" (browser time) in `.value`. */
const UI_DATE_SEL = 'input[data-date], input[data-datetime]';
const UI_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;
const uiVnDate = (iso) => { const m = UI_DAY.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : ''; };
const uiIsoDay = (y, m, d) => { const t = new Date(Date.UTC(y, m, d)); return t.toISOString().slice(0, 10); };
const uiTodayVn = (offsetDays = 0) => new Date(Date.now() + offsetDays * 864e5).toLocaleDateString('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' });
/* "05/12/2026", "5-12-2026", "05122026" → ISO; undefined = not shaped like a date, null = shaped but not a real day. */
function uiParseVnDate(text) {
  const m = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(String(text).trim().replace(/^(\d{2})(\d{2})(\d{4})$/, '$1/$2/$3'));
  if (!m) return undefined;
  const [d, mo, y] = [+m[1], +m[2], +m[3]];
  const t = new Date(Date.UTC(y, mo - 1, d));
  return t.getUTCFullYear() === y && t.getUTCMonth() === mo - 1 && t.getUTCDate() === d ? uiIsoDay(y, mo - 1, d) : null;
}
/* "05/12/2026 22:00", "051220262200" → "2026-12-05T22:00"; undefined / null as above. */
function uiParseVnDateTime(text) {
  const m = /^(\S+?)[\sT]+(\d{1,2})[:.hg]?(\d{2})$/.exec(String(text).trim().replace(/^(\d{8})(\d{2})(\d{2})$/, '$1 $2:$3'));
  const day = m && uiParseVnDate(m[1]);
  if (!day) return m ? day : undefined;
  return +m[2] < 24 && +m[3] < 60 ? `${day}T${m[2].padStart(2, '0')}:${m[3]}` : undefined;
}
/* Message for a typed value ('' = fine); `iso` is the parse result. */
function uiDateProblem(text, iso, min, max, required, minMsg, withTime) {
  if (!text.trim()) return required ? (withTime ? 'Cần nhập ngày giờ.' : 'Cần nhập ngày.') : '';
  if (iso === undefined) return withTime ? 'Nhập ngày giờ dạng dd/mm/yyyy hh:mm, ví dụ 05/12/2026 22:00.' : 'Nhập ngày dạng dd/mm/yyyy.';
  if (iso === null) return 'Ngày này không có trong lịch.';
  const at = (v) => [uiVnDate(v.slice(0, 10)), v.slice(11, 16)].filter(Boolean).join(' ');
  if (min && iso < min) return minMsg || `Không sớm hơn ${at(min)}.`;
  if (max && iso > max) return `Không muộn hơn ${at(max)}.`;
  return '';
}
const UI_CAL_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>';
/* Fixed-position popover next to its button, measured (offsetWidth / Height) and kept inside the viewport.
   'above-center': above the button when it fits (ⓘ: the value it explains sits below), else below; 'below-end': under the
   button, right edges aligned (calendar). */
function uiAnchorPopover(btn, pop, mode) {
  const r = btn.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight, gap = mode === 'below-end' ? 4 : 6;
  const left = mode === 'below-end' ? r.right - w : r.left + r.width / 2 - w / 2;
  const top = mode === 'above-center' && r.top - gap - h >= 8 ? r.top - gap - h : r.bottom + gap;
  pop.style.left = `${Math.max(8, Math.min(left, innerWidth - w - 8))}px`;
  pop.style.top = `${Math.max(8, Math.min(top, innerHeight - h - 8))}px`;
}
let uiDateSeq = 0;
const uiValueDesc = /** @type {{get: () => string, set: (v: string) => void}} */ (/** @type {unknown} */ (Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')));

function uiDateUpgrade(root) {
  const top = root || document;
  [...(top.matches?.(UI_DATE_SEL) ? [top] : []), ...top.querySelectorAll(UI_DATE_SEL)].filter(e => !e.hasAttribute('data-date-on')).forEach(el => {
    el.setAttribute('data-date-on', '');
    const dt = el.hasAttribute('data-datetime'), len = dt ? 16 : 10;
    const text = (v) => (v ? uiVnDate(v.slice(0, 10)) + (dt ? ` ${v.slice(11, 16)}` : '') : '');
    const n = ++uiDateSeq, popId = `ui-cal-${n}`, errId = `ui-date-err-${n}`;
    const raw = () => uiValueDesc.get.call(el);
    const attr = (k) => el.getAttribute(k) || '';
    const day = (v) => (UI_DAY.test(String(v).slice(0, 10)) && (!dt || /T\d\d:\d\d/.test(String(v).slice(10, 16))) ? String(v).slice(0, len) : '');   // anything else is dropped
    if (raw() !== day(raw())) uiValueDesc.set.call(el, day(raw()));
    let sent = raw();                                    // last value the old handlers were told about
    const labels = el.labels ? [...el.labels] : [];     // hidden inputs have none, so read them first
    el.type = 'hidden';
    const txt = document.createElement('input');
    txt.type = 'text'; txt.className = el.className; txt.placeholder = dt ? 'dd/mm/yyyy hh:mm' : 'dd/mm/yyyy'; txt.maxLength = len;
    txt.inputMode = 'numeric'; txt.autocomplete = 'off';
    txt.setAttribute('aria-describedby', errId);
    ['aria-label', 'title'].forEach(k => { if (el.hasAttribute(k)) txt.setAttribute(k, el.getAttribute(k)); });
    if (el.id) { txt.id = `${el.id}-txt`; labels.forEach(l => { if (l.htmlFor) l.setAttribute('for', txt.id); }); }
    const err = document.createElement('small');     // a <small>, like a plain box's message: form rules that colour `.field span` must not reach it
    err.className = 'field-error'; err.id = errId; err.hidden = true;
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'date-btn'; btn.setAttribute('popovertarget', popId);
    btn.setAttribute('aria-label', 'Chọn ngày trên lịch'); btn.innerHTML = UI_CAL_SVG;
    const pop = document.createElement('div');
    pop.id = popId; pop.className = 'date-cal'; pop.setAttribute('popover', ''); pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Chọn ngày');
    const wrap = document.createElement('span');
    wrap.className = 'date-field'; wrap.append(txt, btn, err, pop);   // the message lives inside: a form grid counts a field's rows
    el.before(wrap);

    let touched = false;
    const show = (msg) => {
      // leaving the box by pressing a button: a line opening under it now would move the button away from the pointer and lose the click
      if (touched && msg && err.hidden && uiPointerHeld) { document.addEventListener('pointerup', () => setTimeout(() => show(txt.validationMessage)), { once: true }); return; }
      err.hidden = !(touched && msg); err.textContent = msg;
      if (touched && msg) txt.setAttribute('aria-invalid', 'true'); else txt.removeAttribute('aria-invalid');
    };
    /* Read the text, keep the carrier in step, tell the old handlers when it changed. mode 'keep': a value set by code (or
       the initial one) is shown and judged but never cleared, nothing fired. 'type': typing — an unfinished text is not
       announced as a clear. Default: fire. */
    const commit = (mode = 'fire') => {
      const keep = mode === 'keep';
      const iso = (dt ? uiParseVnDateTime : uiParseVnDate)(txt.value);
      const msg = (el.required && !txt.value.trim() && uiFieldNeed(txt)) || uiDateProblem(txt.value, iso, attr('min'), attr('max'), el.required, attr('data-min-msg'), dt);
      const next = !msg && iso ? iso : '';
      txt.setCustomValidity(msg);
      show(msg);
      if (!keep && next !== raw()) uiValueDesc.set.call(el, next);
      if (!keep && !(mode === 'type' && !raw()) && raw() !== sent) {
        sent = raw();
        el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true }));
      }
    };
    /* disabled / readOnly / required set after render (the carrier keeps the attributes) follow onto the text box + button. */
    const sync = () => {
      txt.disabled = el.disabled; txt.readOnly = el.readOnly; txt.required = el.required; btn.disabled = el.disabled || el.readOnly;
      commit('keep');
    };
    new MutationObserver(sync).observe(el, { attributes: true, attributeFilter: ['disabled', 'readonly', 'required', 'min', 'max'] });
    txt.value = text(raw());
    Object.defineProperty(el, 'value', {      // code that sets `.value` (defaults, clears) moves the text box too
      configurable: true, get: () => raw(),
      set: (v) => { uiValueDesc.set.call(el, day(v)); sent = raw(); txt.value = text(raw()); commit('keep'); },
    });
    txt.addEventListener('beforeinput', (e) => { if (e.inputType === 'insertText' && /[^\d\s/:.-]/.test(e.data || '')) e.preventDefault(); });      // a paste is kept and judged
    txt.addEventListener('input', (e) => { e.stopPropagation(); commit('type'); });
    txt.addEventListener('change', (e) => { e.stopPropagation(); touched = true; if (raw()) txt.value = text(raw()); commit(); });
    txt.addEventListener('blur', () => { touched = true; commit(); });
    txt.addEventListener('invalid', () => { touched = true; show(txt.validationMessage); });
    sync();

    /* Calendar: arrows ±1 / ±7 days, PageUp / PageDown ±1 month, Enter / click picks, Esc closes (native popover). */
    let focus = '';
    const pick = (d) => {
      const iso = d && dt ? `${d}T${raw().slice(11, 16) || '00:00'}` : d;      // a new day keeps the time already typed
      uiValueDesc.set.call(el, iso); txt.value = text(iso); touched = true; commit(); pop.hidePopover();
      if (iso && dt) { txt.focus(); txt.setSelectionRange(11, 16); }           // next thing to type: the time
    };
    const draw = (keepGo) => {
      const [y, m] = focus.split('-').map(Number);
      const min = attr('min').slice(0, 10), max = attr('max').slice(0, 10), today = uiTodayVn(), cur = raw().slice(0, 10);
      const lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7;      // Monday first
      const days = Array.from({ length: 42 }, (_, i) => uiIsoDay(y, m - 1, 1 - lead + i));
      pop.innerHTML = `<div class="date-cal-h"><button type="button" data-go="-1" aria-label="Tháng trước">‹</button>
        <b aria-live="polite">Tháng ${m}/${y}</b><button type="button" data-go="1" aria-label="Tháng sau">›</button></div>
        <div class="date-cal-g" role="grid" aria-label="Tháng ${m} năm ${y}"><div role="row">${['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'].map(w => `<span role="columnheader">${w}</span>`).join('')}</div>
        ${[0, 7, 14, 21, 28, 35].map(r => `<div role="row">${days.slice(r, r + 7).map(d => `<button type="button" role="gridcell" data-d="${d}" tabindex="${d === focus ? 0 : -1}"${d === cur ? ' aria-selected="true"' : ''}${d === today ? ' class="is-today"' : ''}${(min && d < min) || (max && d > max) ? ' disabled' : ''}${+d.slice(5, 7) !== m ? ' data-out' : ''} aria-label="${uiVnDate(d)}">${+d.slice(8)}</button>`).join('')}</div>`).join('')}</div>
        <div class="date-cal-f"><button type="button" data-today>Hôm nay</button>${el.required ? '' : '<button type="button" data-clear>Xoá</button>'}</div>`;
      uiAnchorPopover(btn, pop, 'below-end');
      const cell = /** @type {HTMLButtonElement | null} */ (pop.querySelector(`[data-d="${focus}"]`));
      if (keepGo) /** @type {HTMLElement} */ (pop.querySelector(`[data-go="${keepGo}"]`)).focus();
      else if (cell && !cell.disabled) cell.focus(); else /** @type {HTMLElement} */ (pop.querySelector('[data-go="1"]')).focus();
    };
    const shift = (d, days, months) => {
      const [y, m, dd] = d.split('-').map(Number);
      if (!months) return uiIsoDay(y, m - 1, dd + days);
      return uiIsoDay(y, m - 1 + months, Math.min(dd, new Date(Date.UTC(y, m + months, 0)).getUTCDate()));
    };
    const clampDay = (d) => { const lo = attr('min').slice(0, 10), hi = attr('max').slice(0, 10); return lo && d < lo ? lo : hi && d > hi ? hi : d; };
    pop.addEventListener('beforetoggle', (e) => {
      if (/** @type {ToggleEvent} */ (e).newState !== 'open') return;
      focus = raw().slice(0, 10) || uiTodayVn();
    });
    pop.addEventListener('toggle', (e) => { if (/** @type {ToggleEvent} */ (e).newState === 'open') draw(); });
    pop.addEventListener('click', (e) => {
      const t = /** @type {Element} */ (e.target).closest('button');
      e.preventDefault();   // the popover sits inside the field's <label>: a click here must not re-aim at the text box
      if (!t || t.disabled) return;
      if (t.dataset.d) pick(t.dataset.d);
      else if (t.dataset.go) { focus = clampDay(shift(focus, 0, +t.dataset.go)); draw(t.dataset.go); }
      else if ('today' in t.dataset) pick(uiTodayVn());
      else if ('clear' in t.dataset) pick('');
    });
    pop.addEventListener('keydown', (e) => {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [-7, 0], ArrowDown: [7, 0], PageUp: [0, -1], PageDown: [0, 1] }[e.key];
      if (!step || !/** @type {Element} */ (e.target).closest('[data-d]')) return;
      e.preventDefault(); focus = clampDay(shift(focus, step[0], step[1])); draw();
    });
  });
}
new MutationObserver((list) => list.forEach(r => r.addedNodes.forEach(n => {
  if (n.nodeType !== 1) return;
  const el = /** @type {Element} */ (n);
  if (el.firstElementChild || el.matches(UI_DATE_SEL)) { uiDateUpgrade(el); uiMoneyHints(el); }
})))
  .observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener('DOMContentLoaded', () => { uiDateUpgrade(document); uiMoneyHints(document); });

const uiMoneyHintOf = (/** @type {HTMLInputElement} */ el) => (el.dataset.moneyHint ? document.getElementById(el.dataset.moneyHint) : null);
/* Money box (`<input type="number" data-money>`): a live line below it, "= 1.250.000.000 đ · ≈ 1,25 tỷ đ", so a zero is not
   typed too many or too few. Display only: the box value and its listeners are untouched. */
function uiMoneyHint(/** @type {HTMLInputElement} */ el) {
  let h = uiMoneyHintOf(el);
  if (!h) {
    h = document.createElement('small');
    h.className = 'field-help money-hint';
    h.id = el.dataset.moneyHint = `ui-money-${++uiDateSeq}`;
    el.setAttribute('aria-describedby', `${h.id} ${el.getAttribute('aria-describedby') || ''}`.trim());
    // a form grid counts three rows per field (label, box, help): a field with its own help line keeps the amount inside it
    const help = el.parentElement && el.parentElement.querySelector(':scope > .field-help');
    if (help) help.prepend(h); else el.after(h);
  }
  const n = Number(el.value);
  const bad = el.validity.badInput || (el.value !== '' && (!Number.isInteger(n) || n < 0))   // VND is whole: '1.250000' is a mistyped thousands dot;
  const auto = el.value === '' ? Number(el.dataset.auto) : NaN;   // empty box with a computed figure (data-auto): the one hint shows it
  h.hidden = !bad && el.value === '' && !(auto >= 0);
  h.classList.toggle('is-bad', bad);
  if (bad) h.textContent = n < 0 ? 'Nhập số từ 0 trở lên' : 'Số tiền không hợp lệ';
  else if (auto >= 0) h.textContent = `Tự tính: ${uiMoney(auto)}`;
  else if (!h.hidden) h.textContent = `= ${uiMoney(n)}` + (n >= 1e9 ? ` · ≈ ${uiNumber(n / 1e9, 2)} tỷ đ` : n >= 1e6 ? ` · ≈ ${uiNumber(n / 1e6, 2)} triệu đ` : '');
}
/* Set / clear the computed figure of a money box whose value may be left empty (placeholder stays a plain word). */
function uiMoneyAuto(/** @type {HTMLInputElement} */ el, /** @type {number|null} */ n) {
  if (n === null || n === undefined || !(n >= 0)) delete el.dataset.auto; else el.dataset.auto = String(n);
  uiMoneyHint(el);
}
function uiMoneyHints(/** @type {Element|Document} */ root) {
  root.querySelectorAll('input[data-money]').forEach(el => uiMoneyHint(/** @type {HTMLInputElement} */ (el)));
  if (root instanceof HTMLInputElement && root.matches('input[data-money]')) uiMoneyHint(root);
}
document.addEventListener('input', (e) => {
  const t = /** @type {Element} */ (e.target);
  if (uiIsMoney(t)) uiMoneyHint(/** @type {HTMLInputElement} */ (t));
});
/* An amount copied from Excel, a quote or a mail ("1.200.000.000 đ", "1,200,000.00") as digits; null when it is not one whole amount.
   VND has no 3-digit decimals, so a group of three after a dot or a comma is always thousands. */
function uiMoneyParse(text) {
  const t = String(text || '').replace(/[\s\u00a0\u202f]|₫|đồng|vnđ|vnd|đ/gi, '');
  const m = /^(\d+|\d{1,3}(?:\.\d{3})+|\d{1,3}(?:,\d{3})+)(?:[.,]0{1,2})?$/.exec(t);
  return m ? m[1].replace(/\D/g, '').replace(/^0+(?=\d)/, '') : null;
}
document.addEventListener('paste', (e) => {
  const t = /** @type {HTMLInputElement} */ (e.target);
  if (!uiIsMoney(t) || t.readOnly || t.disabled) return;
  const raw = (e.clipboardData?.getData('text') || '').trim(), n = uiMoneyParse(raw);
  if (!raw || /^\d+$/.test(raw)) return;      // plain digits: the browser pastes them at the caret
  e.preventDefault();
  if (n !== null) { t.value = n; t.dispatchEvent(new Event('input', { bubbles: true })); t.dispatchEvent(new Event('change', { bubbles: true })); return; }
  uiMoneyHint(t);
  const h = uiMoneyHintOf(t);
  h.hidden = false; h.classList.add('is-bad');
  h.textContent = `Không đọc được số tiền “${raw.slice(0, 40)}”. Nhập số nguyên, vd 1200000000.`;
});
/* Typed by hand: "1.200.000" is written by habit, so a dot or comma is dropped and the line below shows the grouped amount. What follows the last one
   must be three digits, else it was a decimal part ("1.200.000,00") that would now be read as 100 times the amount. */
const UI_MONEY_DIGITS = 'Chỉ nhập chữ số, vd 100000000 cho 100 triệu đồng.';
const UI_MONEY_WHOLE = 'Nhập số tiền nguyên, không có phần thập phân.';
const uiIsMoney = (/** @type {any} */ t) => !!t.matches && t.matches('input[data-money]');
const uiMoneyTail = (/** @type {HTMLInputElement} */ t) => !t.value || !t.dataset.sepAt || t.value.length - Number(t.dataset.sepAt) === 3;
document.addEventListener('beforeinput', (e) => {
  const t = /** @type {HTMLInputElement} */ (e.target);
  if (!uiIsMoney(t)) return;
  if (!e.data || e.inputType !== 'insertText') { delete t.dataset.sepAt; return; }
  const letter = /^\p{L}$/u.test(e.data);      // "100tr", "2 tỷ": the letters would vanish and leave 100 đ
  if (!letter && !/^[.,\s+]$/.test(e.data)) return;
  e.preventDefault();
  if (/[.,]/.test(e.data) && t.value) { t.dataset.sepAt = String(t.value.length); t.setCustomValidity(UI_MONEY_WHOLE); }
  if (letter) {      // only said: the digits already typed stay valid, the next key brings the amount line back
    const h = uiMoneyHintOf(t);
    if (h) { h.hidden = false; h.classList.add('is-bad'); h.textContent = UI_MONEY_DIGITS; }
  }
});
document.addEventListener('input', (e) => {
  const t = /** @type {HTMLInputElement} */ (e.target);
  if (!uiIsMoney(t)) return;
  if (!(e instanceof InputEvent)) delete t.dataset.sepAt;      // filled by a paste or a button, not typed
  if (t.dataset.sepAt && t.value.length <= Number(t.dataset.sepAt)) delete t.dataset.sepAt;   // the content was replaced (select all + type)
  if (t.dataset.sepAt || t.validity.customError) t.setCustomValidity(uiMoneyTail(t) ? '' : UI_MONEY_WHOLE);
});
document.addEventListener('focusout', (e) => {
  const t = /** @type {HTMLInputElement} */ (e.target);
  if (uiIsMoney(t) && !uiMoneyTail(t)) { const h = uiMoneyHintOf(t); h.hidden = false; h.classList.add('is-bad'); h.textContent = `${t.validationMessage} Đang là ${uiMoney(Number(t.value))}.`; }
});
/* End date must not precede the start date: the end box gets `min` = start and one message under itself. */
function uiDateAfter(/** @type {HTMLInputElement} */ start, /** @type {HTMLInputElement} */ end) {
  end.setAttribute('data-min-msg', 'Ngày kết thúc phải sau ngày bắt đầu.');
  const sync = () => { if (start.value) end.setAttribute('min', start.value); else end.removeAttribute('min'); };
  start.addEventListener('input', sync); sync();
  start.addEventListener('change', () => { sync(); if (end.value) queueMicrotask(() => end.previousElementSibling?.querySelector('input')?.checkValidity()); });      // after the end box has read the new `min`: its message shows now, not on save
}
/* Save handlers call this first: a date typed wrong is '' in the carrier, so without it the form would save a blank.
   Focuses and reports the first bad box; true = every date box in `root` is fine. */
function uiDatesValid(root) {
  for (const t of (root || document).querySelectorAll('input[data-date-on]')) {
    const box = /** @type {HTMLInputElement | null} */ (t.previousElementSibling?.querySelector('input'));
    if (box && !box.disabled && !box.checkValidity()) { box.focus(); box.reportValidity(); return false; }
  }
  return true;
}

let uiPointerHeld = false;
document.addEventListener('pointerdown', () => { uiPointerHeld = true; }, true);
['pointerup', 'pointercancel'].forEach(t => document.addEventListener(t, () => { uiPointerHeld = false; }, true));
/* Inline form validation on the browser's own constraint API (required / min / max / pattern / type), in Vietnamese.
   `uiFormValid(root)` for a save handler: marks every bad box (aria-invalid + .field-error under it), focuses the first, false = stop.
   After the first call the same root re-checks a box on focusout (and on input while it shows an error). */
let uiFieldSeq = 0;
/* The field's own label, without its star or unit. */
function uiFieldName(/** @type {HTMLInputElement} */ el) {
  if (el.dataset.name) return el.dataset.name;      // a box of a group: the group's name
  const lb = (el.labels && el.labels[0]) || el.closest('label') || document.getElementById(el.getAttribute('aria-labelledby') || ''), src = lb && (lb.querySelector(':scope > span') || lb);
  return src ? [...src.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').replace(/\s*(\*|\(.*\))\s*$/, '').trim() : '';
}
/* "Nhập ngày bắt đầu." from that name ('' = no label). */
function uiFieldNeed(/** @type {HTMLInputElement} */ el) {
  const name = uiFieldName(el);
  return name ? `${el.matches('select, [role=combobox]') ? 'Chọn' : 'Nhập'} ${/^\p{Lu}\p{Ll}/u.test(name) ? name[0].toLowerCase() + name.slice(1) : name}.` : '';
}
function uiFieldMessage(/** @type {HTMLInputElement} */ el) {
  const v = el.validity;
  if (v.customError) return el.validationMessage;
  if (v.valueMissing) {
    return uiFieldNeed(el) || (el.matches('select') ? 'Cần chọn một mục.' : 'Bắt buộc nhập.');
  }
  if (v.typeMismatch) return el.type === 'email' ? 'Email không hợp lệ.' : 'Giá trị không đúng định dạng.';
  if (v.patternMismatch) return el.dataset.patternMsg || 'Giá trị không đúng định dạng.';
  if (v.rangeUnderflow) return `Tối thiểu ${el.min}.`;
  if (v.rangeOverflow) return `Tối đa ${el.max}.`;
  if (v.stepMismatch) return el.step === '1' ? 'Chỉ nhập số nguyên.' : 'Giá trị không hợp lệ.';
  if (v.tooShort) return `Tối thiểu ${el.minLength} ký tự.`;
  if (v.tooLong) return `Tối đa ${el.maxLength} ký tự.`;
  return 'Giá trị không hợp lệ.';
}
function uiFieldCheck(/** @type {HTMLInputElement} */ el) {
  const moneyBad = !!uiMoneyHintOf(el)?.classList.contains('is-bad');   // the money hint already says it
  const bad = el.willValidate && !el.checkValidity();
  if (bad) el.setAttribute('aria-invalid', 'true'); else el.removeAttribute('aria-invalid');
  const own = el.closest('.date-field')?.querySelector('.field-error');      // a date box already owns its message line
  if (own) { own.textContent = bad ? uiFieldMessage(el) : ''; own.toggleAttribute('hidden', !bad); return bad; }
  if (!el.id) el.id = `ui-f-${++uiFieldSeq}`;
  const host = el.closest('.field') || el.parentElement;
  const errId = `${el.id}-err`;
  if (bad && moneyBad) { host.querySelector(`[id="${errId}"]`)?.remove(); return true; }
  let err = /** @type {HTMLElement|null} */ (host.querySelector(`[id="${errId}"]`));
  const ids = (el.getAttribute('aria-describedby') || '').split(' ').filter(x => x && x !== errId);
  if (!bad) { err?.remove(); if (ids.length) el.setAttribute('aria-describedby', ids.join(' ')); else el.removeAttribute('aria-describedby'); return false; }
  if (!err) { err = document.createElement('small'); err.id = errId; err.className = 'field-error'; host.append(err); }
  err.textContent = uiFieldMessage(el);
  el.setAttribute('aria-describedby', [...ids, errId].join(' '));
  return true;
}
/* A box the server refused (`err.field` = API key, see ApiError): finds it by [name="key"] or [data-field~="key"] (boxes read
   by id), `items.<row>.<key>` = box [data-i="key"] of the row-th [data-item-id]. Shows the message under it like uiFormValid,
   focuses it and keeps it until the user types again (a date box clears on its own typing). false = no such box: the caller
   shows the message in the dialog strip as before. */
function uiFieldError(/** @type {Element} */ form, /** @type {{ field?: string, message: string }} */ err) {
  const key = err && err.field;
  if (!key) return false;
  const row = /^items\.(\d+)\.(.+)$/.exec(key);
  let el = row ? form.querySelectorAll('[data-item-id]')[+row[1]]?.querySelector(`[data-i="${CSS.escape(row[2])}"]`)
    : form.querySelector(`[name="${CSS.escape(key)}"], [data-field~="${CSS.escape(key)}"]`);
  if (!el) return false;
  const date = el.matches('[data-date-on]');
  if (date) el = /** @type {HTMLInputElement} */ (el.previousElementSibling?.querySelector('input'));      // the visible text box
  if (!(el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement)) return false;
  const box = /** @type {HTMLInputElement} */ (el);
  const line = date ? box.closest('.date-field')?.querySelector('.field-error') : null;    // a date box owns its message line
  box.setCustomValidity(err.message);
  box.setAttribute('data-srv-err', '');                 // uiFormValid lifts it at the start of the next save
  const frame = (form.closest('dialog') || form.parentElement)?.querySelector('.src-result');
  if (frame) uiSetStatus(frame, '', '');                // the error now sits on the box, not in the frame
  if (line) { line.textContent = err.message; line.removeAttribute('hidden'); box.setAttribute('aria-invalid', 'true'); }
  else uiFieldCheck(box);
  form.addEventListener('input', () => {                // any edit in the form lifts the server's verdict (it may have depended on another box)
    if (box.validationMessage !== err.message) return;    // a client check replaced it: leave that one alone
    box.setCustomValidity(''); box.removeAttribute('data-srv-err');
    if (line) { if (line.textContent === err.message) { line.textContent = ''; line.setAttribute('hidden', ''); box.removeAttribute('aria-invalid'); } }
    else uiFieldCheck(box);
    uiFormSum(form);
  }, { once: true });
  uiFormSum(form);
  el.closest('details:not([open])')?.setAttribute('open', '');
  el.focus();
  return true;
}
/* Takes one box's mark and message away (out of view, or its dialog closed): nobody can fix it where it is. */
function uiFieldUnmark(/** @type {HTMLInputElement} */ el) {
  if (el.hasAttribute('data-srv-err')) { el.setCustomValidity(''); el.removeAttribute('data-srv-err'); }
  el.removeAttribute('aria-invalid');
  el.closest('.date-field')?.querySelector('.field-error')?.setAttribute('hidden', '');
  if (!el.id) return;
  (el.closest('.field') || el.parentElement)?.querySelector(`[id="${el.id}-err"]`)?.remove();
  const ids = (el.getAttribute('aria-describedby') || '').split(' ').filter(x => x && x !== `${el.id}-err`);
  if (ids.length) el.setAttribute('aria-describedby', ids.join(' ')); else el.removeAttribute('aria-describedby');
}
document.addEventListener('close', (e) => {      // a dialog that stays in the page would reopen under the last visit's errors
  const d = /** @type {Element} */ (e.target);
  d.querySelectorAll('[aria-invalid="true"]').forEach(uiFieldUnmark);
  d.querySelector('.form-errors')?.remove();
}, true);
function uiFormValid(/** @type {Element} */ root) {
  root.querySelectorAll('[data-srv-err]').forEach(b => { /** @type {HTMLInputElement} */ (b).setCustomValidity(''); b.removeAttribute('data-srv-err'); });   // the server judges again
  const NON_BOX = `${UI_NON_FIELD}, [type="hidden"], [data-date-on]`;
  const boxes = () => /** @type {HTMLInputElement[]} */ ([...root.querySelectorAll('input, select, textarea')]
    .filter(e => !e.matches(NON_BOX) && !e.closest('.hidden, [hidden]')));      // a box out of view cannot be fixed by the user: the server judges it
  if (!root.hasAttribute('data-fv')) {
    root.setAttribute('data-fv', '');
    root.addEventListener('focusout', (e) => { const t = /** @type {HTMLInputElement} */ (e.target), to = /** @type {Element|null} */ (/** @type {FocusEvent} */ (e).relatedTarget);
      // a new message on the way to a button would move the button from under the pointer: the button checks by itself
      if (to?.matches('button') && t.getAttribute?.('aria-invalid') !== 'true') return;
      if (t.matches('input, select, textarea') && !t.matches(NON_BOX)) { uiFieldCheck(t); if (root.querySelector('.form-errors')) uiFormSum(root); } });
    // capture: before the box's own live rule, which puts its message back when still wrong (a money box: its rule sits on document, after this one)
    root.addEventListener('input', (e) => { const t = /** @type {HTMLInputElement} */ (e.target); if (t.getAttribute?.('aria-invalid') === 'true' && t.validity?.customError && !t.hasAttribute('data-srv-err') && !uiIsMoney(t)) t.setCustomValidity(''); }, true);
    root.addEventListener('input', (e) => { const t = /** @type {HTMLInputElement} */ (e.target); if (t.getAttribute?.('aria-invalid') === 'true') { uiFieldCheck(t); uiFormSum(root); } });
  }
  const seen = boxes(), bad = seen.filter(uiFieldCheck);
  root.querySelectorAll(':is(input, select, textarea)[aria-invalid="true"]').forEach(b => { if (!seen.includes(/** @type {HTMLInputElement} */ (b))) uiFieldUnmark(/** @type {HTMLInputElement} */ (b)); });
  if (bad[0]) { bad[0].closest('details:not([open])')?.setAttribute('open', ''); bad[0].focus(); }
  uiFormSum(root);
  return !bad.length;
}
/* A form without its own check (`novalidate` + uiFormValid): the same inline messages instead of the browser's bubble, which speaks the
   browser's language. Enter submits through the default button's click, so both ways pass here. */
document.addEventListener('click', (e) => {
  const b = /** @type {HTMLButtonElement|null} */ (/** @type {Element} */ (e.target).closest?.('button, input[type="submit"]'));
  if (b && b.type === 'submit' && b.form && !b.form.noValidate) { b.form.noValidate = true; b.form.setAttribute('data-ui-valid', ''); }
}, true);
document.addEventListener('submit', (e) => {
  const f = /** @type {HTMLFormElement} */ (e.target), b = /** @type {HTMLButtonElement|null} */ (e.submitter);
  if (!f.matches('[data-ui-valid]') || (b && (b.formNoValidate || b.value === 'no')) || uiFormValid(f)) return;
  e.preventDefault(); e.stopImmediatePropagation();
}, true);
/* "Còn N ô cần sửa" at the top of the form, always the same place, for one box or many, found here or by the server; goes with the last one.
   Each name jumps to its box; past FORM_SUM_MAX the red marks speak for themselves. */
const FORM_SUM_MAX = 5;
function uiFormSum(/** @type {Element} */ root) {
  const bad = /** @type {HTMLInputElement[]} */ ([...root.querySelectorAll('[aria-invalid="true"]')]), n = bad.length;
  let sum = root.querySelector('.form-errors');
  if (!n) { sum?.remove(); return; }
  // inside the scrolling body of a dialog: above it, the extra line would push the footer with "Lưu" out of the window
  if (!sum) { (root.querySelector('.sp-dialog-body') || root).insertAdjacentHTML('afterbegin', '<p class="form-errors" role="alert"></p>'); sum = root.querySelector('.form-errors'); }
  const text = `Còn ${uiNumber(n)} ô cần sửa: `, names = bad.slice(0, FORM_SUM_MAX).map(b => uiFieldName(b) || b.getAttribute('aria-label') || 'ô đánh dấu đỏ');
  if (sum.getAttribute('data-sum') === `${text}${names.join()}`) return;      // same boxes: a rewrite would be read out again
  sum.setAttribute('data-sum', `${text}${names.join()}`);
  sum.innerHTML = `${esc(text)}${names.map((t, i) => `<span class="nowrap"><button class="link-btn" type="button" data-bad="${i}">${esc(t)}</button>${i < names.length - 1 ? ',' : ''}</span>`).join(' ')}${n > FORM_SUM_MAX ? ` và ${uiNumber(n - FORM_SUM_MAX)} ô khác` : ''}.`;
  /** @type {HTMLElement} */ (sum).onclick = (e) => {
    const b = /** @type {Element} */ (e.target).closest('[data-bad]'), box = b && /** @type {HTMLInputElement[]} */ ([...root.querySelectorAll('[aria-invalid="true"]')])[+b.getAttribute('data-bad')];      // read now: a list form may have redrawn its rows
    if (box) { box.closest('details:not([open])')?.setAttribute('open', ''); box.focus(); box.scrollIntoView({ block: 'center' }); }
  };
}

/* ---------- Contextual help: toggletip ⓘ (MASTER §7 “Trợ giúp ngữ cảnh”) ----------
   A real button next to a metric, column or field; opens on click, tap or Enter / Space, closes on Esc, a click
   outside or scroll (native popover="auto"). Works on touch and keyboard, unlike `title`. `uiInfo(text, label)` for
   generated markup; `data-tip="…"` on any element (static HTML too) appends the same button. Text only, escaped. */
let uiTipSeq = 0;
// lucide "info", inline: a template rendered by a view that never calls lucide.createIcons() still shows it.
const UI_INFO_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>';
function uiInfo(text, label) {
  const id = `ui-tip-${++uiTipSeq}`;
  const name = String(label || '').replace(/\s+/g, ' ').trim();
  return `<button type="button" class="info-tip" popovertarget="${id}" aria-label="${esc(name ? `Giải thích: ${name}` : 'Giải thích')}">`
    + `${UI_INFO_SVG}</button><span class="info-tip-pop" id="${id}" popover role="note">${esc(text)}</span>`;
}
/* The ⓘ button inside a <label> would become the label's control: tie the label to its box and name the box by the label text. */
function uiTipKeepLabel(/** @type {Element} */ el) {
  const label = el.closest('label');
  if (!label || label.htmlFor) return;
  const boxes = /** @type {NodeListOf<HTMLInputElement>} */ (label.querySelectorAll('input:not([type=hidden]), select, textarea'));
  if (boxes.length !== 1) return;
  const box = boxes[0], name = (el.textContent || '').replace(/\s+/g, ' ').trim();   // before the ⓘ and its popover are inside
  if (!box.id) box.id = `ui-fld-${++uiTipSeq}`;
  label.htmlFor = box.id;
  if (name && !box.hasAttribute('aria-labelledby') && !box.hasAttribute('aria-label')) box.setAttribute('aria-label', name);
}
function uiTipUpgrade(root) {
  (root || document).querySelectorAll('[data-tip]:not([data-tip-on])').forEach(el => {
    el.setAttribute('data-tip-on', '');
    el.removeAttribute('title');                       // one explanation, reachable by everyone
    uiTipKeepLabel(el);
    el.insertAdjacentHTML('beforeend', uiInfo(el.dataset.tip, el.dataset.tipLabel || el.textContent));
  });
}
(function () {
  let open = null;      // the tip on screen (popover="auto": at most one)
  document.addEventListener('toggle', (e) => {
    const pop = e.target;
    if (!(pop instanceof HTMLElement) || !pop.classList.contains('info-tip-pop')) return;
    if (/** @type {ToggleEvent} */ (e).newState !== 'open') { if (open === pop) open = null; return; }
    open = pop;
    const btn = document.querySelector(`[popovertarget="${pop.id}"]`);
    if (!btn) return;
    uiAnchorPopover(btn, pop, 'above-center');
  }, true);
  // Fixed position: a scrolled page would leave the tip behind, so close it.
  window.addEventListener('scroll', () => { if (open) open.hidePopover(); }, { capture: true, passive: true });
})();


/* ---------- "Xem bảng" under every chart (MASTER §8; ui-ux-pro-max chart A11y Fallback) ----------
   One Chart.js plugin for all charts: after each update it (re)builds a collapsed <details> with the
   chart's own labels × datasets, so the numbers are readable without the picture (screen readers,
   colour blindness, copy / paste). Text only (textContent), never HTML from the data. A chart can opt
   out with options.plugins.icoDataTable = false (e.g. sparklines whose numbers are printed beside). */
function uiChartTableFormat(v) {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'object') v = v.y !== undefined ? v.y : (v.r !== undefined ? v.r : v.x);
  const n = Number(v);
  return isFinite(n) ? n.toLocaleString('vi-VN', { maximumFractionDigits: 2 }) : String(v);
}
const uiChartTablePlugin = {
  id: 'icoDataTable',
  afterUpdate(chart, _args, opts) {
    if (opts === false || (opts && opts.enabled === false)) return;
    const canvas = chart.canvas;
    const host = canvas && canvas.parentElement;
    if (!host || !host.parentElement) return;
    const sets = (chart.data.datasets || []).filter(d => !d.hidden && Array.isArray(d.data));
    const labels = chart.data.labels || [];
    let box = host.nextElementSibling;
    if (!box || !box.classList.contains('chart-table')) {
      box = document.createElement('details');
      box.className = 'chart-table';
      box.innerHTML = '<summary>Xem bảng</summary><div class="table-scroll table-scroll-flat"><table class="data-table"><caption class="sr-only"></caption><thead></thead><tbody></tbody></table></div>';
      host.insertAdjacentElement('afterend', box);
    }
    box.dataset.icoAuto = '';          // only a table this plugin fills is removed on destroy (outage.js keeps its own)
    if (!sets.length) { box.hidden = true; return; }
    box.hidden = false;
    const title = (chart.options.plugins && chart.options.plugins.title && chart.options.plugins.title.text) || canvas.getAttribute('aria-label') || 'Dữ liệu biểu đồ';
    box.querySelector('caption').textContent = String(title);
    const thead = box.querySelector('thead'), tbody = box.querySelector('tbody');
    thead.textContent = ''; tbody.textContent = '';
    const hr = document.createElement('tr');
    for (const h of ['', ...sets.map(d => d.label || '')]) { const th = document.createElement('th'); th.textContent = h; th.scope = 'col'; hr.appendChild(th); }
    thead.appendChild(hr);
    const rows = Math.max(labels.length, ...sets.map(d => d.data.length));
    for (let i = 0; i < Math.min(rows, 400); i++) {
      const tr = document.createElement('tr');
      const th = document.createElement('th'); th.scope = 'row';
      th.textContent = Array.isArray(labels[i]) ? labels[i].join(' ') : (labels[i] ?? String(i + 1));
      tr.appendChild(th);
      for (const d of sets) { const td = document.createElement('td'); td.className = 'num'; td.textContent = uiChartTableFormat((d.tableData || d.data)[i]); tr.appendChild(td); }
      tbody.appendChild(tr);
    }
  },
  afterDestroy(chart) {
    const host = chart.canvas && chart.canvas.parentElement;
    const box = host && host.nextElementSibling;
    if (box && box.classList.contains('chart-table') && 'icoAuto' in box.dataset) box.remove();
  },
};
/* Per-chart plugin: texts[i] above the highest bar of column i (stack total, waterfall step). */
const uiBarLabels = (texts, color) => ({
  id: 'icoBarLabels',
  afterDatasetsDraw(chart) {
    const { ctx } = chart, metas = chart.getSortedVisibleDatasetMetas();
    if (metas.length < chart.data.datasets.length) return;      // a series switched off in the legend: the totals no longer fit
    ctx.save();
    ctx.font = `600 12px ${Chart.defaults.font.family}`; ctx.fillStyle = color;
    const flat = chart.options.indexAxis === 'y';
    ctx.textAlign = flat ? 'left' : 'center'; ctx.textBaseline = flat ? 'middle' : 'bottom';
    texts.forEach((t, i) => {
      const bars = metas.map(m => m.data[i]).filter(Boolean);
      if (t && bars.length && flat) ctx.fillText(t, Math.max(...bars.flatMap(b => [b.x, b.base])) + 6, bars[0].y);
      else if (t && bars.length) ctx.fillText(t, bars[0].x, Math.min(...bars.flatMap(b => [b.y, b.base])) - 4);
    });
    ctx.restore();
  },
});

/* Line series told apart by line style and point shape too, not hue alone (validation 16/11, ui-ux-pro-max
   chart rule "distinct colors + distinct line styles"). Only for charts with >= 2 line series; a dataset
   that sets its own borderDash (threshold / total lines) keeps it, and then the others vary by point shape. */
const UI_SERIES_DASH = [[], [6, 4], [2, 3], [8, 3, 2, 3]];
const UI_SERIES_POINT = ['circle', 'rectRot', 'triangle', 'rect'];
const uiSeriesStylePlugin = {
  id: 'icoSeriesStyle',
  beforeUpdate(chart) {
    const isLine = d => (d.type || chart.config.type) === 'line';
    const sets = (chart.data.datasets || []).filter(isLine);
    const series = sets.filter(d => d._icoStyled || d.borderDash === undefined);
    if (series.length < 2) return;
    // a chart that already uses a dashed line to mean something ("tổng", "ngưỡng") keeps dashes for that:
    // its other series differ by point shape only
    const authorDash = sets.some(d => !d._icoStyled && Array.isArray(d.borderDash) && d.borderDash.length);
    series.forEach((d, i) => {
      d._icoStyled = true;
      if (!authorDash) d.borderDash = UI_SERIES_DASH[i % UI_SERIES_DASH.length];
      d.pointStyle = UI_SERIES_POINT[i % UI_SERIES_POINT.length];
    });
  },
};

/* uiMultiSelect: filter with several values (details + checkbox list). options [{value, label, count}], selected = array.
   The summary shows "Tất cả" / the chosen labels / first + "+n" (chips never clipped — MASTER §6, ui-ux-pro-max
   "Chip Collection Reflow"). Change events bubble from the checkboxes; read the values with uiMultiValues(id). */
const uiMsText = (names, emptyText) => (!names.length ? emptyText : names.length <= 2 ? names.join(', ') : `${names[0]} +${names.length - 1}`);
function uiMultiSelect(id, label, options, selected = [], open = false, emptyText = 'Tất cả') {
  const sel = new Set(selected.map(String));
  const chosen = options.filter(o => sel.has(String(o.value)));
  const text = uiMsText(chosen.map(o => o.label), emptyText);
  const items = options.map((o, i) => `<li><label class="ms-opt"><input type="checkbox" data-ms-opt value="${esc(o.value)}"${sel.has(String(o.value)) ? ' checked' : ''}>
      <span class="ms-opt-label">${esc(o.label)}</span>${o.count !== undefined ? `<span class="ms-count">${esc(uiNumber(o.count))}</span>` : ''}</label></li>`).join('');
  return `<details class="ms${chosen.length ? ' has-value' : ''}" id="${esc(id)}" data-ms${open ? ' open' : ''}>
    <summary class="ms-sum"><span class="ms-label">${esc(label)}:</span> <span class="ms-val" data-empty="${esc(emptyText)}">${esc(text)}</span></summary>
    <div class="ms-pop" role="group" aria-label="${esc(label)}">
      ${options.length > 8 ? `<input type="search" class="ms-find" data-ms-find placeholder="Tìm ${esc(label.toLowerCase())}…" aria-label="Tìm trong danh sách ${esc(label)}">` : ''}
      <ul class="ms-list">${items || '<li class="muted-sub">Không có lựa chọn.</li>'}</ul>
      ${chosen.length ? '<button class="btn btn-ghost btn-sm" type="button" data-ms-clear>Bỏ chọn</button>' : ''}
    </div></details>`;
}
function uiMultiValues(id) {
  return $$(`#${id} [data-ms-opt]`).filter(x => x.checked).map(x => x.value);
}
document.addEventListener('change', (e) => {                // the closed menu names what is ticked, also where the page is not redrawn
  const t = /** @type {HTMLElement} */ (e.target);
  if (!t.matches || !t.matches('[data-ms-opt]')) return;
  const ms = t.closest('.ms'), val = /** @type {HTMLElement} */ (ms.querySelector('.ms-val'));
  val.textContent = uiMsText([...ms.querySelectorAll('[data-ms-opt]:checked')].map(x => x.closest('.ms-opt').querySelector('.ms-opt-label').textContent), val.dataset.empty);
  ms.classList.toggle('has-value', !!ms.querySelector('[data-ms-opt]:checked'));
});
document.addEventListener('input', (e) => {                 // in-menu search: hide options that do not match
  const t = /** @type {HTMLInputElement} */ (e.target);
  if (!t.matches || !t.matches('[data-ms-find]')) return;
  const q = t.value.trim().toLowerCase();
  t.closest('.ms').querySelectorAll('.ms-list li').forEach((/** @type {HTMLElement} */ li) => { li.hidden = q && !li.textContent.toLowerCase().includes(q); });
});
document.addEventListener('click', (e) => {                 // one menu open at a time; click outside closes it
  /** @type {NodeListOf<HTMLDetailsElement>} */ (document.querySelectorAll('details.ms[open]')).forEach(d => { if (!d.contains(/** @type {Node} */ (e.target))) d.open = false; });
});
document.addEventListener('keydown', (e) => {               // Esc closes an open menu and gives focus back to its button
  if (e.key !== 'Escape') return;
  const d = /** @type {HTMLDetailsElement|null} */ (document.querySelector('details.ms[open]'));
  if (!d) return;
  d.open = false;
  const s = d.querySelector('summary'); if (s) s.focus();
  e.stopPropagation();
}, true);

/* Case- and accent-insensitive text for matching ("Hợp đồng" ~ "hop dong"); lower first: "Đ" is not a combining mark. */
const uiFold = (t) => String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
/* Every word of q appears somewhere in text (any order), accents ignored. */
const uiMatchWords = (text, q) => { const t = uiFold(text); return uiFold(q).split(/\s+/).every(w => !w || t.includes(w)); };

/* Follow a background run (202 + runId) every 2 s until its status says done; gives up after `seconds` (the pod may be gone).
   A few failed polls in a row are tolerated: another web pod may be restarting. */
async function uiFollowRun(poll, seconds, lateMessage) {
  const until = Date.now() + seconds * 1000;
  for (let misses = 0; ;) {
    await new Promise(ok => setTimeout(ok, 2000));
    try {
      const r = await poll();
      if (r.done) return r;
      misses = 0;
    } catch (err) { if (++misses >= 5) throw err; }
    if (Date.now() > until) throw new Error(lateMessage);
  }
}
