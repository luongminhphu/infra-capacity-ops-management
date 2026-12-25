/* =========================================================
   app.js — bootstrap: auth gate, icon rail + sub-menu navigation
   grouped by workflow, top bar (page title, global scope, sync), report
   centre, settings page and live-data loading glue.
   Everything else (capacity model, tables, charts, what-if)
   lives in core.js / views/*.js.
   ========================================================= */

let currentVcenterFilter = 'all';
let vcentersCache = [];


const PAGE_ROUTE = {};      // page id -> { entry, group, path, tab }
const PATH_PAGE = {};       // 'backup/jobs' -> 'bk-jobs'
MENU.forEach(g => g.entries.forEach(en => en.tabs.forEach(([id, slug, tab]) => {
  const base = en.base || en.key, path = slug ? `${base}/${slug}` : base;
  PAGE_ROUTE[id] = { entry: en, group: g, path, tab };
  PATH_PAGE[path] = id;
})));
const DEFAULT_PAGE = 'home';
const NAV_ITEMS = {};
PAGES.forEach(it => { NAV_ITEMS[it.id] = it; });
let activeNavId = DEFAULT_PAGE;

/* Modules switched off in Settings → Tính năng disappear from the menu, routes and report centre. */
let appFeatures = {};
let currentUser = null;
const featureOn = (f) => !f || appFeatures[f] !== false;
/* Pages of the Chi phí & Hợp đồng module also need a spend role (the API checks it again). */
const SPEND_RANK = { none: 0, viewer: 1, editor: 2, approver: 3, admin: 4 };
const spendRoleOk = (min) => !min || !currentUser || (SPEND_RANK[(currentUser && currentUser.spendRole) || 'none'] || 0) >= SPEND_RANK[min];
const navItemVisible = (id) => !!NAV_ITEMS[id] && featureOn(NAV_ITEMS[id].feature) && spendRoleOk(NAV_ITEMS[id].spendRole) && (!NAV_ITEMS[id].admin || !currentUser || uiIsAdmin())
  && uiCan(NAV_ITEMS[id].area, NAV_ITEMS[id].min);

/* Buttons that only lead to a page this user cannot open are not drawn, wherever a view puts them (one stylesheet, rebuilt with the rights). */
const closedPages = new CSSStyleSheet();
function hideClosedPages() {
  const rules = Object.entries(PAGE_ROUTE).filter(([id]) => !navItemVisible(id)).flatMap(([id, r]) =>
    [`button[data-nav-link="${id}"]`, `.btn[data-nav-link="${id}"]`, `.btn[href="#/${r.path}"]`, `.btn[href^="#/${r.path}?"]`]);
  closedPages.replaceSync(rules.length ? `${rules.join(',')}{display:none!important}` : '');
  if (!document.adoptedStyleSheets.includes(closedPages)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, closedPages];
  $$('[data-edit-area]').forEach(el => el.classList.toggle('hidden', !uiCanEdit(el.dataset.editArea)));
}

function applyFeatures(features) {
  appFeatures = features || {};
  hideClosedPages();
  renderNav();
  // Report centre: hide groups whose modules are all off.
  const groupOn = { backup: featureOn('backup'), planning: featureOn('sizing') || featureOn('planning'),
    spend: featureOn('spend') && spendRoleOk('viewer') && !!currentUser, compliance: true };
  Object.entries(groupOn).forEach(([g, on]) => {
    $$(`[data-rpt-group="${g}"]`).forEach(el => el.classList.toggle('feature-off', !on));
  });
  // Shortcuts to pages (Mở trang, report of one record) follow the page's own module / role switch.
  $$('#viewReports [data-nav-link]').forEach(el => el.classList.toggle('hidden', !navItemVisible(el.dataset.navLink)));
  // Files the role may not export (exports list) go away; a card, then a group, with nothing left goes with them.
  if (rptAllowed) {
    $$('#viewReports [data-report]').forEach(b => b.classList.toggle('hidden', !rptAllowed.has(b.dataset.report)));
    $$('#viewReports .report-card').forEach(c => c.classList.toggle('feature-off', !c.querySelector('.report-card-actions .btn:not(.hidden)')));
    $$('#viewReports .rpt-group').forEach(g => {
      if (!g.querySelector('.report-card:not(.feature-off)')) $$(`[data-rpt-group="${g.dataset.rptGroup}"]`).forEach(el => el.classList.add('feature-off'));
    });
  }
  if (!navItemVisible(currentNavId())) {
    uiReplaceHash('#/home');
    applyInitialRoute();
  }
  syncNavState();
}

let rptAllowed = null;      // buttons of Trung tâm báo cáo this user may press; null = all (an administrator, who also switches modules on)
async function loadFeatures() {
  if (uiIsAdmin()) rptAllowed = null;
  else try { rptAllowed = new Set((await api.exports.listExports()).items.flatMap(e => e.center)); }
  catch (err) { rptAllowed = new Set(); }
  try { const r = await api.appConfig.listFeatures(); applyFeatures(r.features); }
  catch (err) { applyFeatures({}); }
}

function refreshIcons() {
  if (window.lucide && typeof lucide.createIcons === 'function') {
    try { lucide.createIcons(); } catch (err) { /* ignore */ }
  }
}

const entryTabs = (en) => en.tabs.map(t => t[0]).filter(id => navItemVisible(id));

/* Navigation: the rail lists the MENU groups, the sub-menu lists the entries of the open group (a group with one entry,
   Trang chủ, lists that entry's tabs). Both are real links: data-nav-link + href = the page's path. */
const groupEntries = (g) => g.entries.filter(en => entryTabs(en).length);
const groupName = (g) => g.label || g.entries[0].label;
const groupHome = (g) => entryTabs(groupEntries(g)[0])[0];            // a click on a group opens its first page
const entryLink = (en, extra = '') => navLink(entryTabs(en)[0], 'nav-item', `<i data-lucide="${en.icon}"></i><span>${esc(en.label)}</span>`, ` data-entry="${en.key}"${extra}`);
const navLink = (id, cls, html, extra = '') => `<a class="${cls}" href="#/${PAGE_ROUTE[id].path}" data-nav-link="${id}"${extra}>${html}</a>`;
/* Only a group without a label (Trang chủ) shows its pages as the sub-menu; the others show them as in-page tabs. */
const isTabsMode = (g) => !g.label && groupEntries(g).length === 1;
let navGroup = MENU[0];                                               // group whose sub-menu is open
let navEntry = '';                                                    // entry lit in it ('' = none: object card without a source page)

function renderRail() {
  const groups = MENU.filter(g => groupEntries(g).length), sys = groups.filter(g => g.domain === 'system');
  const item = (g, cls) => navLink(groupHome(g), `rail-item ${cls}`.trim(), `<i data-lucide="${g.icon}"></i><span class="rail-label">${esc(groupName(g))}</span>`, ` data-group="${MENU.indexOf(g)}"`);
  $('#railList').innerHTML = groups.filter(g => !sys.includes(g)).map(g => item(g, '')).join('') + '<span class="rail-gap"></span>'
    + sys.map(g => item(g, 'rail-sys')).join('')
    + '<button type="button" class="rail-item rail-more" id="btnMore" aria-haspopup="dialog"><i data-lucide="ellipsis"></i><span class="rail-label">Thêm</span></button>';
  $('#moreNav').innerHTML = entryLinks(sys.flatMap(groupEntries));
}

/* Entry links in menu order; the entries of one family (`parent`: Cài đặt) sit under its name. */
const entryLinks = (es, extra = () => '') => es.map((en, i) => `${en.parent && (es[i - 1] || {}).parent !== en.parent ? `<span class="nav-sub-label">${esc(en.parent)}</span>` : ''}${entryLink(en, extra(en))}`).join('');

/* Pages the user pinned (pref pinnedPages = JSON list of page ids): first in the sub-menu and in the empty Ctrl K box. */
const PINNED_PAGES_MAX = 12;      // = routers/home.py PINNED_PAGES_MAX
const pinnedPages = () => uiPrefList('pinnedPages').filter(id => Object.hasOwn(PAGE_ROUTE, id) && navItemVisible(id));
const pinName = (id) => { const r = PAGE_ROUTE[id]; return r.path === (r.entry.base || r.entry.key) && !r.entry.parent ? r.entry.label : r.tab; };   // "Tổng quan" alone says nothing
const pageName = (id) => { const r = PAGE_ROUTE[id]; return r.entry.tabs.length > 1 ? `${r.entry.parent || r.entry.label} › ${r.tab}` : r.entry.label; };
function renderPin() {
  const b = $('#btnPin'), on = pinnedPages().includes(activeNavId);
  $('#pageTools').hidden = !PAGE_ROUTE[activeNavId] && activeNavId !== 'entity';
  b.hidden = $('#btnSaveView').hidden = !PAGE_ROUTE[activeNavId];      // an object card has its guide, but cannot be pinned
  b.setAttribute('aria-pressed', String(on));
  b.title = on ? 'Bỏ ghim trang này' : 'Ghim trang này lên đầu menu';
}
/* A page kept with its filters (pref savedViews = [{name, hash}]): the address already holds the filters, so a saved view is a named link. */
const SAVED_VIEWS_MAX = 8;      // = routers/home.py SAVED_VIEWS_MAX
const savedViews = () => uiPrefList('savedViews').filter(v => v && v.hash && navItemVisible(PATH_PAGE[v.hash.slice(2).split('?')[0]]));
function putViews(list) { uiSetPref('savedViews', JSON.stringify(list)); redrawPins(); }
async function saveView() {
  const all = uiPrefList('savedViews'), hash = location.hash;
  if (!hash.includes('?')) { uiToast('Chưa có bộ lọc nào để lưu: chọn bộ lọc hoặc phạm vi trước. Muốn giữ cả trang thì bấm Ghim.'); return; }
  if (hash.length > 260 || hash.length - hash.indexOf('?') > 201) { uiToast('Bộ lọc này quá dài để lưu: bớt điều kiện hoặc bỏ mục đang mở.'); return; }      // same limit as _VIEW_HASH on the server
  if (all.length >= SAVED_VIEWS_MAX) { uiToast(`Chỉ lưu được ${SAVED_VIEWS_MAX} bộ lọc. Xoá một bộ lọc trước.`); return; }
  const name = await uiPrompt('Tên bộ lọc', `${pageName(activeNavId)}`.slice(0, 60), { title: 'Lưu bộ lọc của trang này', okLabel: 'Lưu', maxLength: 60, note: 'Bộ lọc và phạm vi đang chọn hiện ở đầu menu và trong Ctrl K. Bộ lọc owner không đi kèm.' });
  if (!name || !name.trim()) return;
  putViews([...all, { name: name.trim(), hash }]);
  uiToast(`Đã lưu bộ lọc “${name.trim()}”.`, { undo: () => putViews(all) });
}
function dropView(hash) {
  const all = uiPrefList('savedViews'), v = all.find(x => x.hash === hash);
  if (!v) return;
  putViews(all.filter(x => x !== v));
  uiToast(`Đã xoá bộ lọc “${v.name}”.`, { undo: () => putViews(all) });
}
const savedHtml = () => (savedViews().length ? `<div class="nav-pins" role="group" aria-label="Bộ lọc đã lưu"><span class="nav-sub-label" aria-hidden="true">Bộ lọc đã lưu</span>${savedViews().map(v =>
  `<span class="nav-saved"><a class="nav-item nav-pin" href="${esc(v.hash)}"><i data-lucide="filter"></i><span>${esc(v.name)}</span></a><button class="btn btn-ghost btn-sm" type="button" data-view-drop="${esc(v.hash)}" aria-label="Xoá bộ lọc ${esc(v.name)}"><i data-lucide="x"></i></button></span>`).join('')}</div>` : '');
function redrawPins() { renderSubNav(); markNav(); renderPin(); }
function togglePin() {
  const id = activeNavId, on = pinnedPages().includes(id), all = uiPrefList('pinnedPages');      // all: keeps pins of modules switched off for now
  if (!on && all.length >= PINNED_PAGES_MAX) { uiToast(`Chỉ ghim được ${PINNED_PAGES_MAX} trang. Bỏ ghim một trang trước.`); return; }
  const save = (list) => { uiSetPref('pinnedPages', JSON.stringify(list)); redrawPins(); };
  save(on ? all.filter(x => x !== id) : [...all, id]);
  uiToast(on ? 'Đã bỏ ghim trang.' : 'Đã ghim trang lên đầu menu.', { undo: () => save(all) });
}
const pinnedHtml = () => {
  const ids = pinnedPages();
  return ids.length ? `<div class="nav-pins" role="group" aria-label="Trang đã ghim"><span class="nav-sub-label" aria-hidden="true">Đã ghim</span>${
    ids.map(id => navLink(id, 'nav-item nav-pin', `<i data-lucide="pin"></i><span>${esc(pinName(id))}</span>`, ` title="${esc(pageName(id))}"`)).join('')}</div>` : '';
};

function renderSubNav() {
  const g = navGroup, es = groupEntries(g), tabsMode = isTabsMode(g);
  $('#subNavTitle').textContent = groupName(g);
  $('#subNav').setAttribute('aria-label', groupName(g));
  $('#mainNav').innerHTML = pinnedHtml() + savedHtml() + (tabsMode
    ? entryTabs(es[0]).map((id, i) => navLink(id, 'nav-item', `<i data-lucide="${NAV_ITEMS[id].icon}"></i><span>${esc(PAGE_ROUTE[id].tab)}</span>`, i ? '' : ` data-entry="${es[0].key}"`)).join('')
    : entryLinks(es, en => ` title="${esc(en.tabs.map(t => t[2]).join(' · '))}"`));
  if (typeof homeApplyBadges === 'function') homeApplyBadges();
  refreshIcons();
}

function renderNav() {
  if (!$('#railList')) return;
  renderRail();
  renderSubNav();
  markNav();
}

/* Light the rail group + sub-menu entry of the current place (object cards light Kiểm kê: navMarkEntry). */
function markNav() {
  const tabsMode = isTabsMode(navGroup);
  const on = (el, yes, cur = 'page') => { el.classList.toggle('active', yes); if (yes) el.setAttribute('aria-current', cur); else el.removeAttribute('aria-current'); };
  $$('#rail .rail-item[data-group]').forEach(b => on(b, !!navEntry && +b.dataset.group === MENU.indexOf(navGroup), 'true'));
  const more = $('#btnMore'); if (more) on(more, !!navEntry && navGroup.domain === 'system', 'true');
  $$('#mainNav .nav-item:not(.nav-pin)').forEach(b => on(b, tabsMode ? b.dataset.navLink === activeNavId : !!navEntry && b.dataset.entry === navEntry));
  uiRevealInNav($('#mainNav .nav-item.active'));
}

function navPlace(group, entry) {
  const changed = group !== navGroup;
  navGroup = group; navEntry = entry;
  if (changed) renderSubNav();
  markNav();
}
/* entity.js: a card has no menu entry of its own, it lights Kiểm kê. */
function navMarkEntry(entryKey) {
  const g = MENU.find(x => x.entries.some(en => en.key === entryKey));
  if (g) navPlace(g, entryKey);
}

/* entity.js: top bar of an object card, "Kiểm kê / <kind>" + the object's name. */
function navEntityTitle(kindLabel, name) {
  const g = $('#pageGroup');
  g.textContent = `Kiểm kê / ${kindLabel}`; g.hidden = false;
  $('#pageTitle').textContent = name;
  document.title = `${name} — ${kindLabel} — Infra Capacity Ops Management`;
}

/* Which nav entry is current — derived from state so views that change
   state themselves (e.g. "Xem snapshot" switching to the assessment) stay in sync. */
function currentNavId() {
  const v = VIEWS[appState.view];
  if (v && v.sub) {
    const sub = v.sub.get();
    const hit = PAGES.find(it => it.view === appState.view && it.sub === sub);
    return hit ? hit.id : v.sub.fallback;
  }
  const hit = PAGES.find(it => it.view === appState.view);
  return hit ? hit.id : DEFAULT_PAGE;
}

function syncNavState() {
  if (routeMissing) return;                       // the "Không có trang này" page keeps its title and address
  activeNavId = currentNavId();
  const item = NAV_ITEMS[activeNavId];
  const route = PAGE_ROUTE[activeNavId];
  document.body.dataset.domain = route ? (route.group.domain || '') : '';   // CSS: finance / system pages drop the ops freshness line
  navPlace(route ? route.group : navGroup, route ? route.entry.key : '');   // a page outside the menu keeps the group it was opened from
  // the heading names the open tab; "Tổng quan" and one-tab entries are named by their entry, under its domain
  const whole = !!route && (route.entry.tabs.length < 2 || route.tab === 'Tổng quan');
  const groupEl = $('#pageGroup');
  if (groupEl) { groupEl.textContent = route ? route.entry.parent || (whole ? route.group.label : route.entry.label) : ''; groupEl.hidden = !groupEl.textContent; }
  const title = route ? (whole ? route.entry.label : route.tab) : item.title;
  const titleEl = $('#pageTitle'); if (titleEl) titleEl.textContent = title;
  const info = $('#pageInfo'); if (info) info.innerHTML = item.desc ? uiInfo(item.desc, title) : '';   // the page sentence, on demand
  const name = route ? route.entry.label : item.title;
  document.title = `${route && route.entry.tabs.length > 1 ? `${route.tab} — ${name}` : name}${route && route.entry.parent ? ` — ${route.entry.parent}` : ''} — Infra Capacity Ops Management`;
  renderPageTabs(route);
  renderPin();
  updateScopeControls(item);
  const want = `#/${route ? route.path : activeNavId}`;
  const keep = (location.hash.match(/\?.*$/) || [''])[0];     // ?code=… links of reminders stay usable
  if (location.hash.replace(/\?.*$/, '') !== want) uiReplaceHash(want + keep);
}

/* In-page tabs of the current menu entry (hidden when the entry has a single page): links in a <nav>, the open one
   aria-current="page" (they change the page, so they are not ARIA tabs). */
function renderPageTabs(route) {
  const bar = $('#pageTabs');
  if (!bar) return;
  const tabs = route ? route.entry.tabs.filter(([id]) => navItemVisible(id)) : [];
  bar.classList.toggle('hidden', tabs.length < 2 || isTabsMode(route.group));   // Trang chủ: the sub-menu already lists these pages
  const tab = ([id, , label]) => { const on = id === activeNavId;
    return `<button class="sim-tab${on ? ' active' : ''}" type="button"${on ? ' aria-current="page"' : ''} data-nav-link="${id}">${esc(label)}</button>`; };
  // phones, from 3 tabs up: one "Mục" select instead of the row of tabs (CSS shows one or the other)
  bar.classList.toggle('page-tabs-many', tabs.length > 2);
  bar.innerHTML = (tabs.length > 2 ? `<label class="page-tabs-pick"><span>Mục</span><select data-page-pick>${
    tabs.map(([id, , t]) => `<option value="${esc(id)}"${id === activeNavId ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>` : '') + tabs.map(tab).join('');
  if (typeof homeApplyBadges === 'function') homeApplyBadges();
}
document.addEventListener('change', (e) => { if (e.target.matches('[data-page-pick]')) goPage(e.target.value); });
/* G then a letter opens a page (within 1.5 s). Only pages the user can see are listed and answer. */
const GO_KEYS = { h: 'home', c: 'dashboard', k: 'infra-ds', b: 'bk-overview', i: 'incidents', q: 'whatif', a: 'inventory', d: 'dcim-overview', o: 'systems', t: 'infra-config',
  f: 'spend-overview', r: 'reports', s: 'settings' };
let goKeyAt = 0;
window.addEventListener('keydown', (e) => {       // capture: before the list keys (J / K / E / H / N), which must not see the second letter
  if (!e.isTrusted || e.ctrlKey || e.metaKey || e.altKey || !currentUser || document.querySelector('dialog[open]')) return;
  const at = /** @type {HTMLElement} */ (e.target);
  if (![document.body, document.documentElement, $('#pageTitle')].includes(at) && !(at.closest && at.closest('[role="listbox"], button, a, summary'))) return;
  const k = e.key.toLowerCase(), armed = Date.now() - goKeyAt < 1500;
  goKeyAt = 0;
  if (armed && /^[a-z]$/.test(k)) {       // an unknown letter is swallowed too: G E must not close the selected row
    e.preventDefault(); e.stopImmediatePropagation();
    if (GO_KEYS[k] && navItemVisible(GO_KEYS[k])) goPage(GO_KEYS[k]);
  } else if (k === 'g' && !e.repeat && !e.shiftKey) goKeyAt = Date.now();
}, true);
function showShortcuts() {
  const row = ([k, t]) => `<div class="sp-dl-item"><dt>${k.split(' ').map(x => `<kbd>${esc(x)}</kbd>`).join(' ')}</dt><dd>${esc(t)}</dd></div>`;
  uiPanelDialog('Phím tắt', `<dl class="sp-dl kb-sheet">${[['Ctrl K', 'Tìm host, VM, datastore, serial'], ['J K', 'Chuyển dòng trong danh sách (cũng ↑ ↓, Home, End)'],
    ['Enter', 'Vào khung chi tiết'], ['E', 'Inbox: đánh dấu xong · Sự cố: đóng (có Hoàn tác)'], ['H', 'Inbox: ẩn 7 ngày'], ['N', 'Inbox: nhận việc · Sự cố: nhận xử lý'],
    ['Esc', 'Đóng hộp thoại / chi tiết'], ['?', 'Mở bảng này']].map(row).join('')}</dl>
    <h3 class="kb-h">Mở nhanh một trang: bấm G rồi bấm chữ</h3>
    <dl class="sp-dl kb-sheet">${Object.entries(GO_KEYS).filter(([, id]) => navItemVisible(id)).map(([k, id]) => row([`G ${k.toUpperCase()}`, PAGE_ROUTE[id].entry.parent || PAGE_ROUTE[id].entry.label])).join('')}</dl>`,
    '<button class="btn btn-secondary btn-sm" type="button" data-open-guide><i data-lucide="book-open"></i>Hướng dẫn sử dụng</button><span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
}
document.addEventListener('keydown', (e) => {
  if (e.key !== '?' || e.ctrlKey || e.metaKey || e.altKey || e.target.closest('input, textarea, select, [contenteditable="true"]')) return;
  if ($('#spDialog').open) return;
  e.preventDefault();
  showShortcuts();
});
document.addEventListener('click', (e) => {
  if (e.target.closest('#btnShortcuts')) showShortcuts();
  else if (e.target.closest('#btnPin')) togglePin();
  else if (e.target.closest('#btnSaveView')) saveView();
  else if (e.target.closest('[data-view-drop]')) dropView(e.target.closest('[data-view-drop]').dataset.viewDrop);
  else if (e.target.closest('#btnGuide, [data-open-guide]')) showGuide();
});

/* In-app guide (docs/huong-dan-su-dung.md, written for users): Markdown → escaped HTML. Blocks: # headings, paragraphs
   (lines joined), - / 1. lists (indented lines continue the item); inline **bold**, *italic*, `code`; a link whose target starts with "#/" opens a page
   of the app, any other link keeps its text only. */
let guideMarkdown = null;
function guideHtml(md) {
  const inline = (t) => esc(t).replace(/\[([^\]]+)\]\((#\/[a-z0-9\/-]+)\)/g, '<a class="inline-link" href="$2">$1</a>').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\*([^*\s][^*]*)\*/g, '<i>$1</i>').replace(/`([^`]+)`/g, '<code>$1</code>');
  const out = [];
  let para = [], list = null, item = null;      // list: 'ul' | 'ol'; item: lines of the open list item
  const flushItem = () => { if (item) { out.push(`<li>${inline(item.join(' '))}</li>`); item = null; } };
  const flush = () => {
    if (para.length) { out.push(`<p>${inline(para.join(' '))}</p>`); para = []; }
    flushItem();
    if (list) { out.push(`</${list}>`); list = null; }
  };
  md.split('\n').forEach(line => {
    const h = /^(#{1,4})\s+(.*)$/.exec(line), li = /^([-*]|\d+\.)\s+(.*)$/.exec(line);
    if (!line.trim()) { if (!list) flush(); return; }
    if (h) { flush(); const lv = Math.min(4, h[1].length + 1); out.push(`<h${lv} class="guide-h">${inline(h[2])}</h${lv}>`); return; }
    if (li) {
      const kind = /\d/.test(li[1]) ? 'ol' : 'ul';
      if (para.length || list !== kind) flush();
      if (!list) { out.push(`<${kind}>`); list = kind; }
      flushItem(); item = [li[2]]; return;
    }
    if (item && /^\s/.test(line)) { item.push(line.trim()); return; }
    if (list) flush();
    para.push(line.trim());
  });
  flush();
  return out.join('');
}
/* Table of contents and search: each "##" heading with its blocks is one section; a query keeps the blocks that contain
   every word (a list keeps only its matching items) and drops the sections without any. */
function guideSections(box) {
  const guide = box.querySelector('.guide'), toc = box.querySelector('.guide-toc'), secs = [];
  [...guide.children].forEach(el => {
    if (el.matches('h3')) secs.push({ head: el, blocks: [] });
    else if (secs.length) secs[secs.length - 1].blocks.push(...(el.matches('ul, ol') ? el.children : [el]));
  });
  toc.innerHTML = secs.map((s, i) => `<button type="button" class="link-btn" data-guide-to="${i}">${esc(s.head.textContent)}</button>`).join('');
  toc.onclick = (e) => { const b = e.target.closest('[data-guide-to]'); if (b) secs[+b.dataset.guideTo].head.scrollIntoView({ block: 'start' }); };
  box.querySelector('#guideQ').oninput = (e) => {
    const q = e.target.value.trim();
    let n = 0;
    secs.forEach((s, i) => {
      const title = q && uiMatchWords(s.head.textContent, q), hits = s.blocks.filter(b => !b.matches('.guide-h') && uiMatchWords(b.textContent, q));
      s.blocks.forEach(b => { b.hidden = !!q && !title && !hits.includes(b); });
      s.head.hidden = toc.children[i].hidden = !!q && !title && !hits.length;
      n += hits.length;
    });
    box.querySelector('#guideCount').textContent = !q ? '' : n ? `${fmtInt(n)} đoạn khớp` : `Không có đoạn nào chứa “${q}”. Thử từ ngắn hơn.`;
    guide.scrollTop = 0;
  };
}
/* Under each menu entry's heading: its tabs with what they answer (the menu's own descriptions), so every page can be found here. */
function guideTabs(guide) {
  const heads = [...guide.querySelectorAll('h3')];
  MENU.forEach(g => g.entries.forEach(en => {
    const head = heads.find(h => h.textContent === en.label), tabs = en.tabs.filter(([id]) => navItemVisible(id));
    if (!head || tabs.length < 2) return;
    head.insertAdjacentHTML('afterend', `<ul class="guide-tabs">${tabs.map(([id, , label]) => `<li><a href="#/${esc(PAGE_ROUTE[id].path)}" data-sp-close${
      id === activeNavId ? ' aria-current="page"' : ''}>${esc(label)}</a>: ${esc(NAV_ITEMS[id].desc || NAV_ITEMS[id].title)}</li>`).join('')}</ul>`);
  }));
}
/* Every "Tải lại" button: busy until the requests its click started are answered, then says when the page was read. */
document.addEventListener('click', async (e) => {
  const b = e.target.closest('button');
  if (!b || b.textContent.trim() !== 'Tải lại' || b.closest('dialog, .ui-error')) return;
  const page = location.hash.split('?')[0], fails = apiFailCount;
  await new Promise(r => setTimeout(r, 0));      // the page's own handler starts first
  if (!apiBusyCount) return;
  b.disabled = true; b.setAttribute('aria-busy', 'true');
  const until = Date.now() + 30000;      // a long unrelated call (AI) must not keep the button
  while (apiBusyCount && Date.now() < until) await new Promise(r => setTimeout(r, 100));
  b.disabled = false; b.removeAttribute('aria-busy');
  if (!apiBusyCount && page === location.hash.split('?')[0] && fails === apiFailCount) uiToast(`Đã đọc lại lúc ${new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}.`);
}, true);
async function showGuide() {
  uiPanelDialog('Hướng dẫn sử dụng', uiLoading(), '<button class="btn btn-secondary btn-sm" type="button" data-sp-close>Đóng</button>');
  const box = $('#spDialogBody .sp-dialog-body');
  try {
    guideMarkdown = guideMarkdown || (await api.home.helpGuide()).markdown;
    box.innerHTML = `<div class="guide-wrap"><div class="guide-side"><label class="field"><span>Tìm trong hướng dẫn</span><input type="search" id="guideQ" autocomplete="off" placeholder="vd: thu hồi, RPO, ghim"></label>
        <p class="muted-sub" id="guideCount" role="status"></p><nav class="guide-toc" aria-label="Mục lục"></nav></div><div class="guide">${guideHtml(guideMarkdown)}</div></div>`;
    guideTabs(box.querySelector('.guide'));
    guideSections(box);
    // each "##" section is titled like a menu entry (test_home.py keeps them in step): open the current page's one
    const route = PAGE_ROUTE[activeNavId], want = route ? route.entry.label : (NAV_ITEMS[activeNavId] || {}).label;   // pages outside MENU (Hồ sơ khoản chi) use their own label
    const hit = want && [...box.querySelectorAll('.guide-h')].find(h => h.textContent === want);
    const tab = box.querySelector('.guide-tabs [aria-current]');
    if (hit) hit.scrollIntoView({ block: 'start' });
    if (tab && tab.getBoundingClientRect().bottom > box.getBoundingClientRect().bottom) tab.scrollIntoView({ block: 'center' });
  } catch (err) { box.innerHTML = uiError(err.message); }
}

/* Show only the global filters that apply to the current page. */
function updateScopeControls(item) {
  const scope = new Set(item.scope || []);
  $$('#topbarScope [data-scope]').forEach(el => el.classList.toggle('hidden', !scope.has(el.dataset.scope)));
  const bar = $('#topbarScope');
  if (bar) bar.classList.toggle('hidden', scope.size === 0);
  const lbl = bar && bar.querySelector('.scope-label');        // "Phạm vi" next to an Owner button alone read as a broken filter
  const slim = !!bar && ![...bar.querySelectorAll('select[data-scope]')].some(el => !el.classList.contains('hidden'));
  if (lbl) lbl.classList.toggle('hidden', slim);
  if (bar) bar.classList.toggle('is-slim', slim);      // the Owner button alone shares the tabs' row
  if (typeof ownerScopeRenderControls === 'function') queueMicrotask(ownerScopeRenderControls);      // the Owner line follows the page
}

function applyPageState(item) {
  appState.view = item.view;
  appState.perspective = item.view === 'executive' ? 'executive' : 'technical';
  const v = VIEWS[item.view];
  if (v && v.sub) v.sub.set(item.sub);
}

/* Usage counter (K1d): one POST per page change — from page, to page, how (rail / subnav / tab / link / search / history / direct /
   search_none). No user, no typed text; never for the owner portal; hidden pages are not counted. Fire and forget. */
let lastCountedPage = '';
let pendingVia = null;                       // set just before a code-driven `location.hash = …` (Ctrl K entity hit)
const setPendingVia = (via) => { pendingVia = { via, at: Date.now() }; };
const takePendingVia = () => { const p = pendingVia; pendingVia = null; return p && Date.now() - p.at < 1500 ? p.via : null; };
function countNav(to, via) {
  if (!currentUser || currentUser.accessScope === 'owner' || !navItemVisible(to)) return;
  const from = via === 'direct' ? '' : lastCountedPage;
  lastCountedPage = to;
  Promise.resolve(api.usage.nav({ body: { from, to, via } })).catch(() => {});
}
function navigateTo(id, via = 'link') {
  routeMissing = null;
  const pid = navItemVisible(id) ? id : DEFAULT_PAGE, item = NAV_ITEMS[pid];
  if (navItemVisible(id) && id !== lastCountedPage) countNav(id, via);   // not for ?query re-renders of the same page
  applyPageState(item);
  syncViewSections();
  renderActiveView();
  const main = $('#mainContent');
  if (main) window.scrollTo({ top: 0, behavior: 'auto' });
  // keyboard / screen reader: land on the new page's title, unless focus is already on something visible in the page
  const at = document.activeElement;
  if (!at || at === document.body || !at.offsetParent || at.closest('#rail, #subNav, dialog')) { const h = $('#pageTitle'); h.tabIndex = -1; h.focus({ preventScroll: true }); }
}

/* The one door for a page change the user asks for (menu, tab, Ctrl K, code link): asks before dropping unsaved edits, closes
   open dialogs, pushes one history entry (a phone detail's entry is replaced) without the old page's ?query. Resolves false if refused; `onAccept` runs only when it is not. */
async function goPage(id, onAccept, via = 'link') {
  if (!await uiMayLeave()) return false;
  const to = PAGE_ROUTE[id] && `#/${PAGE_ROUTE[id].path}`, from = uiHist.url;
  uiClearUnsaved(); uiCloseDialogs();
  if (onAccept) onAccept();                  // e.g. select the record the page opens on
  document.querySelectorAll('.hm-split.hm-open').forEach(el => el.classList.remove('hm-open'));
  if (to && to !== location.hash) uiPush(null, to, !!(history.state && history.state.uiSheet));
  navigateTo(id, via);
  uiHist.url = location.hash;
  uiNavigated(from);
  return true;
}
/* Raised once the router let a page change through; views listen to this, not to hashchange (which fires before the answer to "unsaved?"). */
const uiNavigated = (from) => window.dispatchEvent(new CustomEvent('ico:navigated', { detail: { hash: location.hash, from } }));

/* #/backup/jobs (new path) or #/bk-jobs (old page id, kept working). */
function navIdFromHash() {
  const m = /^#\/([a-z0-9/-]+)/.exec(location.hash || '');
  if (!m) return null;
  const raw = m[1].replace(/\/+$/, '');
  const id = PATH_PAGE[raw] || PATH_ALIASES[raw] || (NAV_ITEMS[raw] ? raw : null);
  return id && navItemVisible(id) ? id : null;
}

/* Apply the hash route to state without rendering (used before the first data load). */
/* Unknown or switched-off page: a "Không có trang này" page (the link stays in the address bar), never a silent fallback.
   routeMissing keeps it up through the renders that follow a direct load (data arrives later); navigateTo clears it. */
let routeMissing = null;
function routeUnknown(asked) {
  const m = /^#\/([^?]+)/.exec(asked || '');
  if (!m || !m[1] || m[1] === 'home') return;
  routeMissing = asked;
  $$('.view-section').forEach(sec => sec.classList.add('hidden'));
  const sec = $('#viewNotFound');
  sec.innerHTML = uiError(`Đường dẫn “/${m[1]}” không có trong ICO, hoặc tính năng của nó đang tắt, hoặc vai trò của bạn không được xem. Link cũ trong email / bookmark có thể đã đổi.`, '',
    `<a class="btn btn-primary btn-sm" href="#/home">Về Trang chủ</a>
     <button class="btn btn-secondary btn-sm" type="button" data-nf-find>Tìm trang (Ctrl K)</button>`, 'Không có trang này', 'missing');
  sec.querySelector('[data-nf-find]').onclick = () => openPalette();
  sec.classList.remove('hidden');
  ['#pageTabs', '#topbarScope'].forEach(s => { const el = $(s); if (el) el.classList.add('hidden'); });
  $('#pageTitle').textContent = 'Không có trang này';
  $('#pageGroup').hidden = true;
  $('#pageInfo').innerHTML = '';
  $('#pageTools').hidden = true;
  navPlace(MENU[0], '');
  document.title = 'Không có trang này — Infra Capacity Ops Management';
  activeNavId = '';                       // any menu entry, the previous page included, navigates again
  uiReplaceHash(asked);
}
function applyInitialRoute() {
  const id = navIdFromHash() || DEFAULT_PAGE;
  if (!navIdFromHash()) { const asked = location.hash; setTimeout(() => routeUnknown(asked), 0); }
  applyPageState(NAV_ITEMS[id]);
  syncViewSections();
}

function bindNavigation() {
  renderNav();
  const sheet = /** @type {HTMLDialogElement} */ ($('#moreSheet'));
  // The sheet's own padding also targets the <dialog>: only a click outside its box is the backdrop.
  const sheetBox = (e) => { const r = sheet.getBoundingClientRect(); return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom; };
  // Close the account popover before the item's own handler runs, so focus returns to #btnAccount when that handler's dialog closes.
  document.addEventListener('click', e => {
    const pop = /** @type {any} */ ($('#acctMenu'));
    if (pop.hidePopover && /** @type {Element} */ (e.target).closest('#acctMenu button')) pop.hidePopover();
  }, true);
  document.addEventListener('click', e => {
    const t = /** @type {Element} */ (e.target), link = t.closest('[data-nav-link]');
    if (link && link.tagName === 'A' && (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)) return;   // new tab / window: leave it to the browser
    if (link) {
      e.preventDefault(); if (sheet.open) sheet.close();
      const via = link.classList.contains('sim-tab') ? 'tab' : link.closest('#rail') ? 'rail' : link.closest('#subNav') ? 'subnav' : 'link';
      const href = link.getAttribute('href') || '';
      if (href.startsWith('#/') && href.includes('?')) location.hash = href;      // goPage opens the page without its query (the record / filter)
      else goPage(/** @type {HTMLElement} */ (link).dataset.navLink, undefined, via);
    }
    else if (t.closest('#btnMore')) { $('#moreUser').textContent = $('#currentUserLabel').textContent; sheet.showModal(); }
    else if (t === sheet && !sheetBox(e) || t.closest('[data-more-close]')) sheet.close();
    else {
      const proxy = /** @type {HTMLElement|null} */ (t.closest('[data-proxy]'));
      if (proxy) { sheet.close(); /** @type {HTMLElement} */ ($(proxy.dataset.proxy)).click(); }
    }
  });
  // Back / Forward / link / `location.hash =`: popstate (ui.js) has already noted the step; here the page change is decided
  document.addEventListener('click', (e) => {
    const t = /** @type {Element} */ (e.target), again = /** @type {HTMLElement|null} */ (t.closest('[data-banner-retry]'));
    if (again) $(again.dataset.bannerRetry).click();
    else if (t.closest('[data-banner-close]')) showValidationBanner([], []);
  });
  window.addEventListener('ico:navigated', (/** @type {any} */ e) => {      // a result banner belongs to the page it appeared on
    if (e.detail.from.split('?')[0] !== location.hash.split('?')[0]) showValidationBanner([], []);
  });
  window.addEventListener('hashchange', async () => {
    const pending = takePendingVia();
    if (location.hash === uiHist.url) return;                       // our own "stay" restore
    const unnumbered = !history.state || history.state.idx == null;
    const via = pending || (unnumbered ? 'link' : 'history');       // a plain <a href> in a page vs Back / Forward
    if (unnumbered) {                                               // a plain link, `location.hash =` or an old entry without idx
      history.replaceState({ ...history.state, idx: uiHist.idx + 1 }, '');
      uiHist.idx += 1;
    }
    if (uiHist.asking) return;                                      // quick extra steps while asking: the answer decides for all
    const from = uiHist.url;
    // a new address is a new page: a dialog left open would sit over the wrong page (critique 23/11/2026);
    // unsaved edits ask first, and "stay" returns to the entry we were on
    if (document.querySelector('dialog[open]') || uiHasUnsaved()) {
      uiHist.asking = true;
      const ok = await uiMayLeave();
      uiHist.asking = false;
      if (!ok) {
        // an entry we never numbered has no known direction: keep the page shown and rewrite that entry to its address
        if (unnumbered) { history.replaceState({ ...history.state, idx: uiHist.stable }, '', uiHist.url); uiHist.idx = uiHist.stable; }
        else uiRestore();
        return;
      }
      if (location.hash === from) { uiHist.stable = uiHist.idx; return; }
    }
    uiClearUnsaved(); uiCloseDialogs();
    uiHist.url = location.hash; uiHist.stable = uiHist.idx;
    const id = navIdFromHash();
    // entity / hardware / any ?query deep link: same page, other object; leaving one (#/demand?id=1 → #/demand) renders the list again
    // (uiSetHashParams uses replaceState, so filter edits never reach this handler)
    if (id && (routeMissing || id !== activeNavId || id === 'entity' || id === 'hardware' || location.hash.includes('?') || from.includes('?'))) navigateTo(id, via);
    else if (!id) { const asked = location.hash; syncNavState(); routeUnknown(asked); }   // unknown / switched-off page: keep the current one, say so
    uiNavigated(from);
  });
}

/* Server copy of the user's preferences (ui.js uiLoadPrefs): theme, history range, report toggles. */
async function applyUserPrefs() {
  await uiLoadPrefs();
  const theme = uiPref('theme');
  if (theme) icoTheme.set(theme);   // ui.js refreshes the toggle on its 'ico-theme' event
  if (typeof historyApplyPrefs === 'function') historyApplyPrefs();
  redrawPins();
  ['rptAi', 'rptArchive'].forEach((id) => { const cb = document.getElementById(id); if (cb) cb.checked = uiPref(id === 'rptAi' ? 'reportAi' : 'reportArchive', false) === true; });
}

/* ---------- Screen switching ---------- */
function showLoginScreen() {
  $('#loginScreen').classList.remove('hidden');
  $('#appShell').classList.add('hidden');
  appState.simHistory = [];      // the next person at this tab does not see it
  try { sessionStorage.removeItem('ico.simHistory'); } catch (err) { /* private mode */ }
  const os = $('#ownerShell'); if (os) os.classList.add('hidden');
}
function showAppShell() {
  $('#loginScreen').classList.add('hidden');
  $('#appShell').classList.remove('hidden');
}
window.onApiUnauthorized = () => { apiCacheClear(); showLoginScreen(); };

/* ---------- Login ---------- */
async function finishLogin(user) {
  try { sessionStorage.removeItem('ico.autoTried'); } catch (err) { /* ignore */ }
  apiCacheClear();
  currentUser = user;
  if (user.accessScope === 'owner') { showOwnerShell(user); refreshIcons(); return; }   // owner portal only (G2c)
  $('#currentUserLabel').textContent = user.displayName || user.username;
  showAppShell();
  await initAppData();
}

async function handleLoginSubmit(e) {
  e.preventDefault();
  const btn = $('#btnLogin');
  const username = $('#loginUsername').value.trim();
  const password = $('#loginPassword').value;
  const say = (text, box) => { $('#loginError').textContent = text; btn.before($('#loginError')); box.setAttribute('aria-invalid', 'true'); box.focus(); };      // next to the fields, not above the other ways to sign in
  $('#loginError').textContent = '';
  [$('#loginUsername'), $('#loginPassword')].forEach(x => x.removeAttribute('aria-invalid'));
  if (!username) { say('Nhập tên đăng nhập.', $('#loginUsername')); return; }
  if (!password) { say('Nhập mật khẩu.', $('#loginPassword')); return; }
  btn.disabled = true;
  btn.textContent = 'Đang đăng nhập...';
  try {
    await finishLogin(await api.auth.login({ body: { username, password } }));
  } catch (err) {
    btn.disabled = false;
    say(`${String(err.message || 'Đăng nhập thất bại').replace(/\.$/, '')}.${err.status === 401 ? ' Kiểm tra Caps Lock và bộ gõ tiếng Việt; quên mật khẩu thì nhờ quản trị viên ICO đặt lại.' : ''}`, $('#loginPassword'));
  } finally {
    btn.disabled = false;
    btn.textContent = 'Đăng nhập';
  }
}

async function handleLogout() {
  uiFlushPrefs();
  uiResetPrefs();
  try { sessionStorage.setItem('ico.noAuto', '1'); } catch (err) { /* stay on the login page after sign-out */ }
  let res = null;
  try { res = await api.auth.logout(); } catch (err) { /* ignore */ }
  if (res && res.logoutUrl) { window.location.href = res.logoutUrl; return; }  // also end the Microsoft session
  showLoginScreen();
}

/* ---------- Login options (local password / Microsoft Entra ID) ---------- */
async function setupLoginOptions() {
  // Invite link: /#passkey_invite=<token> — the fragment never reaches the server; drop it from the address bar now.
  const inv = /^#passkey_invite=([A-Za-z0-9_-]{20,200})$/.exec(window.location.hash || '');
  if (inv) { window.pkInviteToken = inv[1]; history.replaceState(history.state, '', window.location.pathname + window.location.search); }
  loadLoginBranding();
  const params = new URLSearchParams(window.location.search);
  const loginError = params.get('login_error');
  if (loginError) {
    $('#loginError').textContent = loginError;
    params.delete('login_error');
    const q = params.toString();
    history.replaceState(history.state, '', window.location.pathname + (q ? '?' + q : '') + window.location.hash);
  }
  let cfg = { local: true, entra: false };
  try { cfg = await api.auth.authConfig(); } catch (err) { /* keep local login */ }
  const entraBtn = $('#btnLoginEntra');
  const local = $('#localLoginFields');
  if (cfg.entra) {
    const next = window.location.pathname + window.location.search + window.location.hash;
    entraBtn.href = '/api/auth/oidc/login?next=' + encodeURIComponent(next);
    if (cfg.entraLabel) $('#btnLoginEntraLabel').textContent = cfg.entraLabel;
    entraBtn.classList.remove('hidden');
    const hint = $('#loginEntraHint'); if (hint && (cfg.passkey || cfg.password)) hint.classList.remove('hidden');
  }
  const showLocal = () => {
    local.classList.remove('hidden');
    $('#btnShowLocalLogin').classList.add('hidden');
    if (cfg.entra) $('#loginDivider').classList.remove('hidden');
    $('#loginUsername').required = true; $('#loginPassword').required = true;
  };
  if (typeof setupPasskeyLogin === 'function') setupPasskeyLogin(cfg, params);
  let autoTried = false;
  try { autoTried = !!sessionStorage.getItem('ico.noAuto') || !!sessionStorage.getItem('ico.autoTried'); } catch (err) { autoTried = true; }
  if (cfg.entraAuto && cfg.entra && !loginError && !window.pkInviteToken && !autoTried) {
    // One automatic hop per browser tab: if the session does not stick (cookie refused), the page stays here.
    try { sessionStorage.setItem('ico.autoTried', '1'); } catch (err) { /* no storage: no auto hop */ }
    window.location.href = entraBtn.href; return;                // seamless SSO behind App Proxy
  }
  if ((cfg.local && cfg.password !== false) || (!cfg.entra && !cfg.passkey)) {
    showLocal();
  } else if (cfg.local && cfg.password === false) {
    local.classList.add('hidden');
    $('#loginUsername').required = false; $('#loginPassword').required = false;
    if (cfg.passkey && !cfg.entra) $('#loginDivider').classList.add('hidden');
  } else {
    local.classList.add('hidden');
    $('#loginUsername').required = false; $('#loginPassword').required = false;
    if (cfg.breakglass) {
      const alt = $('#btnShowLocalLogin');
      alt.classList.remove('hidden');
      alt.addEventListener('click', () => { showLocal(); $('#loginUsername').focus(); }, { once: true });
    }
  }
}

/* ---------- vCenter top bar ---------- */
/* Top bar: one chip per source family that is not ok (error / stale / never) + the always-present total chip;
   a click lists every source with its last sync (GET /sources/status). */
let sourceStatusCache = null;
const SRC_STATE_CLS = { ok: 'ok', error: 'error', stale: 'stale', never: '' };

let sourceStatusLoading = false;
async function refreshSourceStatus() {
  sourceStatusLoading = true;
  try { sourceStatusCache = await api.sources.sourcesStatus(); }
  catch (err) { console.error('Không tải được trạng thái nguồn', err); return; }
  finally { sourceStatusLoading = false; }
  renderSourceStatusChips();
  if (typeof hsVerdictNote === 'function') hsVerdictNote();   // Điều hành verdict folds in lost sources
}

window.addEventListener('ico:net', () => { if (apiOnline && sourceStatusCache && !sourceStatusLoading) refreshSourceStatus(); else renderSourceStatusChips(); });
window.addEventListener('offline', () => apiNet(false));
window.addEventListener('online', () => { if (sourceStatusCache) refreshSourceStatus(); });      // its answer sets apiNet(true)

function renderSourceStatusChips() {
  const row = $('#vcenterStatusRow');
  if (!row) return;
  if (!row.dataset.bound) {
    row.dataset.bound = '1';
    row.addEventListener('click', async e => {
      const retry = e.target.closest('[data-src-retry]'), b = e.target.closest('[data-src-family]');
      if (retry) { retry.disabled = true; retry.lastChild.textContent = 'Đang thử lại…'; await refreshSourceStatus(); renderSourceStatusChips(); }
      else if (b) openSourceStatusDialog(b.dataset.srcFamily);
    });
  }
  if (!apiOnline) {      // the counts are from before the connection was lost: no green chip
    row.innerHTML = '<button type="button" class="vcenter-chip error" data-src-retry title="Số liệu trên trang là của lần tải trước. Bấm để thử lại."><span class="dot"></span>Mất kết nối máy chủ, thử lại</button>';
    return;
  }
  if (!sourceStatusCache) { row.innerHTML = ''; return; }
  const s = sourceStatusCache.summary;
  if (!s.total) { row.innerHTML = '<span class="vcenter-chip"><span class="dot"></span>Chưa có nguồn dữ liệu</span>'; return; }
  const chip = (f) => {
    const text = `${f.label}: ${f.ok}/${f.total} nguồn kết nối tốt`;
    return `<button type="button" class="vcenter-chip src-chip ${SRC_STATE_CLS[f.state]}" data-src-family="${esc(f.family)}" title="${esc(text)}" aria-label="${esc(text)}">
      <span class="dot"></span><span class="vc-name">${esc(f.label)}</span><span class="src-count">${fmtInt(f.ok)}/${fmtInt(f.total)}</span></button>`;
  };
  const allText = `Nguồn dữ liệu: ${s.ok}/${s.total} kết nối tốt`;
  // Only families that need attention (max 3, rest folded into "+k"); the total chip is always there and opens every family.
  const bad = s.families.filter(f => f.state !== 'ok');
  const more = bad.length - 3;
  row.innerHTML = bad.slice(0, 3).map(chip).join('') +
    (more > 0 ? `<button type="button" class="vcenter-chip src-chip src-chip-more error" data-src-family="" title="${esc(`Còn ${more} nhóm nguồn cần xem`)}" aria-label="${esc(`Còn ${more} nhóm nguồn cần xem`)}">+${fmtInt(more)}</button>` : '') +
    `<button type="button" class="vcenter-chip src-chip src-chip-all ${SRC_STATE_CLS[s.state]}" data-src-family="" title="${esc(allText)}" aria-label="${esc(allText)}">
      <span class="dot"></span><span class="vc-name">Nguồn dữ liệu</span><span class="src-count">${fmtInt(s.ok)}/${fmtInt(s.total)}</span></button>`;
}

function sourceStatusRowsHtml(items) {
  return items.map(i => `<li class="src-status-item">
      <div class="src-status-main"><span><b>${esc(i.name)}</b>${i.demo ? ' ' + uiTag('Demo') : ''}</span><span class="muted-sub">${esc(i.kindLabel)} · ${esc(i.key)}</span></div>
      <div class="src-status-state">${uiPill(i.level, i.stateText)}<span class="muted-sub">${i.lastSyncAt ? `Đồng bộ ${esc(uiDateTime(i.lastSyncAt, 'short'))}` : 'Chưa đồng bộ lần nào'}${i.state === 'error' && i.lastOkAt ? ` · tốt lần cuối ${esc(uiDateTime(i.lastOkAt, 'short'))}` : ''}</span></div>
      ${i.error ? `<p class="src-status-error">${esc(i.error)}</p>` : ''}</li>`).join('');
}

function openSourceStatusDialog(family) {
  const d = sourceStatusCache;
  if (!d) return;
  const groups = d.summary.families.filter(f => !family || f.family === family);
  const body = groups.map(f => `<div class="sp-h">${esc(f.label)} · ${fmtInt(f.ok)}/${fmtInt(f.total)} kết nối tốt</div>
      <ul class="src-status-list">${sourceStatusRowsHtml(d.items.filter(i => i.family === f.family))}</ul>`).join('') +
    `<p class="muted-sub">Theo lần đồng bộ gần nhất. Dữ liệu cũ: không đồng bộ được quá ${esc(String(d.staleHours).replace('.', ','))} giờ.</p>`;
  const admin = uiIsAdmin();
  uiPanelDialog(family ? `Nguồn ${esc((groups[0] || {}).label || '')}` : 'Trạng thái nguồn dữ liệu', body,
    `${admin ? '<a class="btn btn-ghost btn-sm" href="#/settings/sources" data-sp-close>Cài đặt nguồn</a>' : ''}<span class="src-spacer"></span>
     <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
     ${admin ? '<button class="btn btn-primary btn-sm" type="button" id="srcSyncAllDlg"><i data-lucide="refresh-cw"></i>Đồng bộ ngay</button>' : ''}`);
  const b = $('#srcSyncAllDlg');
  if (b) b.onclick = async () => {
    b.disabled = true;
    uiSetStatus($('#spDialogMsg'), 'Đang đọc mọi nguồn…');
    try {
      const r = await syncAllSources();
      uiSetStatus($('#spDialogMsg'), r.message, r.failed ? 'error' : '');
      openSourceStatusDialog(family);
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); b.disabled = false; }
  };
}

/* "Đồng bộ ngay": started in the background (202 + runId), then followed every 2 s until its job runs are written —
   a long sync no longer holds one HTTP request open past the App Proxy timeout. */
async function syncAllSources() {
  const start = await api.sources.syncAllSources({ query: { background: 1 } });
  const r = await uiFollowRun(() => api.sources.syncRunStatus(start.runId), start.deadlineSeconds * 2 + 60,
    'Đồng bộ chưa xong sau thời gian chờ — xem trạng thái nguồn sau ít phút.');
  apiCacheClear();
  sourceStatusCache = { ...(sourceStatusCache || {}), summary: r.summary, items: r.items };
  renderSourceStatusChips();
  const failed = r.results.filter(x => !x.ok);
  const names = failed.map(x => `${x.key}${x.error ? ` (${x.error})` : ''}`);
  return { failed: failed.length, message: failed.length
    ? `Đồng bộ ${r.results.length - failed.length}/${r.results.length} nguồn; lỗi: ${names.join('; ')}`
    : `Đã đồng bộ ${r.results.length} nguồn lúc ${uiDateTime(new Date())}.` };
}

async function refreshVcenterList() {
  try {
    vcentersCache = await api.vcenters.listVcenters();
    const sel = $('#vcenterSelect');
    const prev = sel.value || 'all';
    sel.innerHTML = `<option value="all">Tất cả vCenter</option>` +
      vcentersCache.map(v => `<option value="${esc(v.key)}">${esc(v.name)}${v.demo ? ' (DEMO)' : ''}</option>`).join('') +
      `<option value="import">Chỉ dữ liệu import</option>`;
    sel.value = [...sel.options].some(o => o.value === prev) ? prev : 'all';
    currentVcenterFilter = sel.value;
    renderSourceStatusChips();
    refreshSourceStatus();
  } catch (err) {
    console.error('Không tải được danh sách vCenter', err);
  }
}

/* ---------- Live data loading (replaces/augments file-import flow) ---------- */
async function loadLiveData() {
  if (!uiCan(['capacity', 'inventory', 'simulate'])) { refreshAll(); return; }      // the role sees no host / VM list: the API would refuse it
  try {
    const includeImport = currentVcenterFilter !== 'import' ? true : true;
    const vcenterParam = currentVcenterFilter === 'import' ? 'none' : currentVcenterFilter;
    const params = { vcenter: vcenterParam === 'none' ? 'all' : vcenterParam, include_import: includeImport };
    if (currentVcenterFilter === 'import') {
      // "Chỉ dữ liệu import" — ask for a scope that matches no live vCenter key
      // so only the manual-import snapshot comes back.
      params.vcenter = '__none__';
    }
    const data = await api.data.latestData({ query: params });
    appState.hostsRaw = [];
    appState.vmsRaw = [];
    appState.hosts = data.hosts || [];
    appState.vms = data.vms || [];
    appState.reportTimestamp = new Date().toISOString();
    appState.validation = { errors: [], warnings: [] };
    // Where the numbers come from is information, not a warning: one short line, the per-source times on
    // demand (MASTER.md, trang-chu.md; was a 2-line sentence on phones).
    showValidationBanner([], []);
    renderSourceMeta(data.runMeta || []);
    if (typeof ownerScopeSetServerLabel === 'function') ownerScopeSetServerLabel(data.ownerScope);
    refreshAll(); // renders whichever page is active, including Điều hành
  } catch (err) {
    console.error('Không tải được dữ liệu vCenter', err);
    showValidationBanner([`Không tải được dữ liệu từ server: ${err.message}`], []);
  }
}

/* Called after a manual CSV/JSON import so it is also persisted server-side
   and therefore feeds the Executive trend history alongside live polls. */
async function persistImportIfReady() {
  if (!appState.hosts.length && !appState.vms.length) return;
  if (!uiIsAdmin()) return;            // import feeds the shared dashboard: admins only; others see it locally
  try {
    await api.imports.importData({ body: { hosts: appState.hosts, vms: appState.vms, label: 'manual-import' } });
    await refreshVcenterList();
  } catch (err) {
    console.warn('Không lưu được dữ liệu import lên server (dữ liệu vẫn hiển thị cục bộ):', err.message);
  }
}

/* ---------- Bootstrap ---------- */
/* Saved thresholds (API) → the policy in use and the boxes of Cài đặt → Tiêu chí & ngưỡng. */
function applyPolicy(policy) {
  appState.policy.idleDays = policy.idle_days ?? policy.idleDays ?? appState.policy.idleDays;
  appState.policy.cpuOvercommitMax = policy.cpu_overcommit_max ?? policy.cpuOvercommitMax ?? appState.policy.cpuOvercommitMax;
  appState.policy.ramOvercommitMax = policy.ram_overcommit_max ?? policy.ramOvercommitMax ?? appState.policy.ramOvercommitMax;
  appState.policy.htFactor = policy.ht_factor ?? policy.htFactor ?? appState.policy.htFactor;
  if (policy.include_storage !== undefined || policy.includeStorage !== undefined) {
    appState.policy.includeStorage = !!(policy.include_storage ?? policy.includeStorage);
  }
  $('#idleThresholdInput').value = appState.policy.idleDays;
  $('#cpuOvercommitInput').value = String(appState.policy.cpuOvercommitMax).replace('.', ',');
  $('#ramOvercommitInput').value = String(appState.policy.ramOvercommitMax).replace('.', ',');
  $('#htFactorInput').value = String(appState.policy.htFactor).replace('.', ',');
}

async function initAppData() {
  applyInitialRoute();
  lastCountedPage = '';                                  // a new session (also after logging in again) counts its first page
  const first = navIdFromHash(); if (first || !location.hash.replace(/^#\/?/, '')) countNav(first || DEFAULT_PAGE, 'direct');
  await Promise.all([loadFeatures(), applyUserPrefs()]);
  if (typeof ownerScopeLoad === 'function') ownerScopeLoad();     // owner filter remembered per user (before data loads)
  if (typeof initAdminSettings === 'function') initAdminSettings(currentUser);
  applySharedConfigGates();
  if (typeof homeRefreshBadges === 'function') homeRefreshBadges();   // menu counts (MASTER.md §6)
  try {
    const policy = await api.settings.getCurrentThresholds();
    if (policy) applyPolicy(policy);
  } catch (err) {
    // Server unreachable — fall back to the last locally chosen criteria.
    try { const v = localStorage.getItem('vco.includeStorage'); if (v !== null) appState.policy.includeStorage = v === '1'; } catch (e) { /* ignore */ }
  }
  updateCriteriaSummary();

  await refreshVcenterList();
  await loadLiveData();
  await loadCompanyLogo();
}

function bindTopBarInteractions() {
  $('#loginForm').addEventListener('submit', handleLoginSubmit);
  $('#btnLogout').addEventListener('click', handleLogout);
  $('#btnSyncNow').addEventListener('click', handleSyncNow);
  const searchBtn = $('#btnSearch'); if (searchBtn) searchBtn.addEventListener('click', () => openPalette());
  [['#btnExportPdfExec', 'executive'], ['#btnExportPdfTech', 'technical'], ['#btnExportPdfPlan', 'planning']].forEach(([sel, view]) => {
    const b = $(sel); if (b) b.addEventListener('click', e => handleExportPdf(view, e.currentTarget));
  });
  const planPreview = $('#btnPlanPreview');
  if (planPreview) planPreview.addEventListener('click', e => runPlanningPreview(e.currentTarget));
  const planQuick = $('#btnExportPdfPlanQuick');
  if (planQuick) planQuick.addEventListener('click', e => handleExportPdf('planning', e.currentTarget));
  const licSummary = $('#btnExportPdfLicSummary');
  if (licSummary) licSummary.addEventListener('click', e => handleExportLicSummaryPdf(e.currentTarget));
  $('#btnResetThresholds').addEventListener('click', handleResetThresholds);
  const saveThr = $('#btnSaveThresholds');
  if (saveThr) saveThr.addEventListener('click', handleSaveThresholds);
  Object.keys(THRESHOLD_LIMITS).forEach(id => $(`#${id}`).addEventListener('change', handleThresholdInput));
  // a corrected box drops its message while typing, not on leaving it: "Lưu ngưỡng" must not move under the click
  $('#thresholdFields')?.addEventListener('input', (e) => { if (e.target.getAttribute('aria-invalid') === 'true') handleThresholdInput(); });
  bindPdfFindingFilterDropdown();
  bindPdfScopeFilterDropdown();
  bindLogoUploadDropdown();
  bindCriteriaDropdown();
  $('#vcenterSelect').addEventListener('change', e => {
    currentVcenterFilter = e.target.value;
    apiCacheClear();
    loadLiveData();
  });
}

async function bootstrap() {
  bindNavigation();
  bindGlobalInteractions();
  bindTopBarInteractions();
  applyInitialRoute();   // keep the page from the URL (#/settings…) across reloads
  syncNavState();
  refreshIcons();
  try {
    const user = await api.auth.me();
    currentUser = user;
    if (user.accessScope === 'owner') { showOwnerShell(user); refreshIcons(); return; }  // owner portal only (G2c)
    $('#currentUserLabel').textContent = user.displayName || user.username;
    showAppShell();
    await initAppData();
  } catch (err) {
    showLoginScreen();
  }
}

setupLoginOptions();
bootstrap();


/* ---------- Data source line ("Cập nhật …") ---------- */
function renderSourceMeta(runMeta) {
  const banner = $('#validationBanner');
  if (!banner || !runMeta.length) return;
  const name = r => (r.vcenterKey === 'import' ? 'import thủ công' : r.vcenterKey);
  const when = r => (r.finishedAt ? new Date(r.finishedAt) : null);
  const times = runMeta.map(when).filter(Boolean);
  const oldest = times.length ? new Date(Math.min(...times)) : null;      // the stalest source is the one that matters
  const short = d => uiDateTime(d, 'short');
  const summary = oldest
    ? `Dữ liệu cập nhật ${short(oldest)}${runMeta.length > 1 ? ` · ${runMeta.length} nguồn kiểm kê` : ` · ${name(runMeta[0])}`}`
    : 'Dữ liệu: chưa rõ giờ cập nhật';
  const detail = runMeta.map(r => `${name(r)} (${when(r) ? uiDateTime(when(r)) : 'chưa rõ giờ'})`).join(', ');
  banner.classList.add('show', 'info');
  banner.classList.remove('error', 'warn', 'ok');
  banner.innerHTML = `<details class="src-meta"><summary>${esc(summary)}</summary><span>${esc(detail)}</span></details>`;
}

/* ---------- Scope toggle on phones ---------- */
function updateScopeToggle() {
  const box = $('#topbarScope'), txt = $('#scopeToggleText');
  if (!box || !txt) return;
  // selects the current page uses (the others carry .hidden); "Tất cả …" adds nothing to the summary
  const used = [...box.querySelectorAll('select')].filter(sel => !sel.classList.contains('hidden'));
  const btn = $('#scopeToggle');
  if (btn && btn.classList.contains('hidden') !== !used.length) btn.classList.toggle('hidden', !used.length);   // page without scope: no button
  const parts = used
    .map(sel => (sel.options[sel.selectedIndex] || {}).text || '').filter(t => t && !/^Tất cả/.test(t));
  const next = parts.length ? `Phạm vi: ${parts.join(' · ')}` : 'Phạm vi: tất cả';
  if (txt.textContent !== next) txt.textContent = next;      // unchanged text: no DOM write, so the observer below settles
}
document.addEventListener('DOMContentLoaded', () => {
  const box = $('#topbarScope'), btn = $('#scopeToggle');
  if (btn && box) {
    btn.addEventListener('click', () => {
      const open = !box.classList.contains('is-open');
      box.classList.toggle('is-open', open);
      btn.setAttribute('aria-expanded', String(open));
      if (open) { const first = box.querySelector('select:not(.hidden)'); if (first) first.focus(); }
    });
    box.addEventListener('change', updateScopeToggle);
    new MutationObserver(updateScopeToggle).observe(box, { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] });
    updateScopeToggle();
  }
  const tabs = $('#pageTabs');
  if (tabs) {
    const mark = () => tabs.classList.toggle('at-end', tabs.scrollLeft + tabs.clientWidth >= tabs.scrollWidth - 4);
    // Centre the open tab in the bar (a no-op unless the bar scrolls sideways; never scrolls the page).
    const reveal = () => {
      const a = tabs.querySelector('.sim-tab.active');
      if (a) tabs.scrollLeft = a.offsetLeft - (tabs.clientWidth - a.offsetWidth) / 2;
      mark();
    };
    tabs.addEventListener('scroll', mark, { passive: true });
    new MutationObserver(reveal).observe(tabs, { childList: true });
    reveal();
  }
});
