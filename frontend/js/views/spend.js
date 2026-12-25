/* =========================================================
   Chi phí & Hợp đồng IT — trang Opex và Cài đặt → Chi phí & nhắc hạn.
   Every business rule lives in the backend (backend/app/spend/);
   this file renders, edits and calls the commands. Roles are checked
   again by the API — the UI only hides what the user cannot do.
   ========================================================= */

/* Remembered list filters (G-5). The hash is the source of truth (?q=&status=…: survives reload, can be shared); the server keeps the
   last filter of each list page (uiPref listFilter = JSON {page: query}, shape-checked by backend routers/home.py::_clean_list_filter). */
/* Recently opened records (Ctrl K "Gần đây"): uiPref recentSpend = JSON [{type, code, title}], newest first, one per type + code, shape-checked by
   routers/home.py::_clean_recent_spend. type: opex capex contract proposal payment (code = contract code) docbundle item. */
let spRecentTimer = 0;
/* Written 1,5 s after the last call: J / K browsing opens each row through the same path, and only the row the user stops on counts. */
function spRecent(type, code, title) {
  clearTimeout(spRecentTimer);
  spRecentTimer = setTimeout(() => {
    const list = [{ type, code, title: String(title || '').slice(0, 120) }].concat(recentSpendList().filter(x => x.type !== type || x.code !== code)).slice(0, RECENT_SPEND_MAX);
    uiSetPref('recentSpend', JSON.stringify(list));
  }, 1500);
}
const SP_OPEX_HASH = { vendor: 'ven' };
const SP_OPEX_DEFAULT = { fy: '', status: 'open', category: '', vendor: '', costCenter: '', q: '', step: '' };
function spFilterPrefs() {
  try { const o = JSON.parse(uiPref('listFilter', '') || '{}'); return o && typeof o === 'object' ? o : {}; } catch (err) { return {}; }
}
/* Entering a page: a hash with filters (or a ?code= deep link) wins; a bare hash gets the page's last filter, written back with replace. */
function spFilterEnter(page, keys) {
  const p = uiHashParams();
  if (keys.some(k => p.has(k)) || p.has('code')) return p;
  const saved = new URLSearchParams(spFilterPrefs()[page] || '');
  saved.delete('q');      // a search left over from another day would silently hide rows
  uiSetHashParams(Object.fromEntries(keys.map(k => [k, saved.get(k) || ''])));
  return saved;
}
/* `query` = {hashKey: value} for the values that differ from the defaults ('' drops the key). */
function spFilterSync(page, query) {
  uiSetHashParams(query);
  const prefs = spFilterPrefs(), q = new URLSearchParams(Object.entries(query).filter(([k, v]) => v && k !== 'q')).toString().replace(/\*/g, '%2A');
  if (q && q.length <= 300) prefs[page] = q; else delete prefs[page];     // over the server's cap: not remembered
  uiSetPref('listFilter', JSON.stringify(prefs));
}
/* `alias` = {filterKey: hashKey} when the hash key differs (Opex vendor → `ven`: `?vendor=` stays the deep link to a vendor file). */
function spFilterLoad(page, filter, defaults, alias = {}) {
  const p = spFilterEnter(page, Object.keys(defaults).map(k => alias[k] || k));
  Object.keys(defaults).forEach(k => { filter[k] = p.get(alias[k] || k) ?? defaults[k]; });
}
function spFilterSave(page, filter, defaults, alias = {}) {
  spFilterSync(page, Object.fromEntries(Object.keys(defaults).map(k => [alias[k] || k, filter[k] === defaults[k] ? '' : String(filter[k])])));
}
/* "Đang lọc: …" with one button that returns the page to its defaults (handled by the page: data-sp-filter-clear). */
const spFilterChip = (labels) => labels.length
  ? `<div class="sp-step-chip sp-filter-chip"><span>Đang lọc: ${labels.map(esc).join(' · ')}</span><button class="chip-x" type="button" data-sp-filter-clear>Xoá lọc ✕</button></div>` : '';

/* One list toolbar for every Tài chính list: [view group] … [secondary action] [primary action]; the search row sits under it. */
/* Input handler for a .sp-search-row box: debounce 250 ms, run onSearch(trimmed value), then give the box focus back with the caret at the end. */
function spSearchHandler(selector, onSearch) {
  let timer = null;
  return (e) => {
    const el = e.target.closest(selector);
    if (!el) return;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      await onSearch(el.value.trim());
      const box = $(selector); if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
    }, 250);
  };
}
/* The open record lives in the URL (reload, copy link); written only on the record's own page. uiPaneOrDialog gets 'code' as its
   selParam, so closing a phone sheet drops it again. */
function spUrlRecord(sub, code) { if (appState.view === 'spend' && spState.sub === sub) uiSetHashParams({ code }); }
const spRecLink = (page, code) => `<a class="inline-link" href="#/${page}?code=${esc(code)}">${esc(code)}</a>`;
/* uiVerdict whose sentence carries record links: `html` and `actions` are already escaped. */
/* `word` = the fact in finance words ("Quá hạn") instead of the capacity level name. */
function spLinkVerdict(level, meta, html, points, label, actions = '', word = '') {
  const [cls, levelWord] = UI_LEVELS[level] || UI_LEVELS.info;
  return uiVerdictBand(cls, `${word ? spFinTag(level, word) : uiPill(cls, levelWord)}<span>${esc(meta)}</span>`, html,
    uiVerdictPoints(points) + (actions ? `<div class="verdict-decision">${actions}</div>` : ''), label);
}
/* A phone list head keeps the search box and the one primary action; the rest sits in one fold (D3). Desktop is unchanged. */
/* The head of a full-page record (báo giá, dự án, hồ sơ giải pháp): back, title, one primary action, the rest in "Khác". */
function spPageHead({ back, title, sub, primary = '', more = [] }) {
  return `<div class="sp-page-head">${back}<div class="sp-page-row"><div class="sp-page-t"><div class="panel-title" role="heading" aria-level="2">${title}</div>
    <p class="panel-sub">${sub}</p></div><div class="sp-page-act">${primary}${uiMoreMenu(more)}</div></div></div>`;
}
/* A secondary block: folded when it has nothing to show (D2); `n` sits on the title. */
const spFold = (title, n, html, open = n > 0, key = '') => `<details class="sp-fold"${key ? ` data-fold="${esc(key)}"` : ''}${open ? ' open' : ''}><summary>${esc(title)} <span class="n">${n ? uiNumber(n) : 'trống'}</span></summary><div class="sp-fold-body">${html}</div></details>`;
/* The search row of every list: a visible short label "Tìm" (MASTER §6), the input, then `extra` (e.g. the Lọc popover). */
const spSearchRow = (id, attrs, extra = '') => `<div class="sp-search-row"><label class="sp-search-lbl" for="${id}">Tìm</label><input id="${id}" type="search" ${attrs}>${extra}</div>`;
const spToolbar = (views, actions = '') => views || actions ? `<div class="hm-toolbar">${views || '<span class="src-spacer"></span>'}${actions}</div>` : '';

/* A reload failed: the last good figures stay, with their time (R9). */
const spStale = (error, at) => at ? `${error} Đang hiện số liệu lúc ${new Date(at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}.` : error;
/* A record that cannot be opened (unknown ?code=): say so in the pane instead of leaving "Đang mở…". */
/* One token for opening any record: true once a newer open started or the user moved to another page, so a late answer is dropped
   instead of opening over what they look at now. */
function spOpenToken() {
  const seq = ++spState.openSeq, at = `${appState.view}/${spState.sub}`;
  return () => seq !== spState.openSeq || at !== `${appState.view}/${spState.sub}`;
}

function spOpenFailed(paneSel, err) {
  const pane = $(paneSel), missing = err.status === 404;
  const back = missing ? `<a class="btn btn-secondary btn-sm" href="${esc(uiPageHash())}">Về danh sách</a>` : '';
  if (pane && uiWide()) pane.innerHTML = uiError(err.message, '', back, missing ? 'Không tìm thấy' : undefined, missing ? 'missing' : undefined);
  else uiFail('Chưa mở được mục này', err);
}

/* A full-page record that cannot be opened: the same "Không tìm thấy" card as the panes, on its own address (never another record). */
function spPageFailed(err, listHash, listLabel) {
  const missing = err.status === 404;
  $('#spendMount').innerHTML = `<div class="panel">${uiError(err.message, '', `<a class="btn btn-secondary btn-sm" href="${listHash}">${esc(listLabel)}</a>`, missing ? 'Không tìm thấy' : undefined, missing ? 'missing' : undefined)}</div>`;
}

/* Empty list caused by a filter: say which one and offer the way out (first-time guidance stays for an unfiltered list). */
const spFilteredEmpty = (noun, labels, action = '<button class="btn btn-ghost btn-sm" type="button" data-sp-filter-clear>Xoá lọc</button>') =>
  uiEmpty(`Không có ${noun} ${labels.join(' · ')}.`, action);

const spState = {
  sub: 'opex', meta: null, list: null, counts: null, loading: false, error: null, bound: false,
  filter: { ...SP_OPEX_DEFAULT, page: 1 }, stepLabel: '',
  hosts: null, current: null, settings: {}, selected: '', openSeq: 0,
  pick: { on: false, items: new Map(), last: '' },   // bulk edit: code -> { rowVersion, gross }; kept across pages / filters
};
// Deep links: #/budget/opex?code=OPX-2026-0001 (reminder e-mails, inbox, search), ?vendor=<id>.
// The code prefix decides which detail opens; kept before the router rewrites the hash.
const SP_LINK_RE = /[?&](code|vendor)=([A-Za-z0-9-]{1,30})/;
let spPendingLink = (() => { const m = SP_LINK_RE.exec(location.hash || ''); return m ? { kind: m[1], value: m[2] } : null; })();
function spOpenLink(link) {
  if (!link) return;
  const v = link.value;
  if (link.kind === 'vendor') { if (typeof vdOpen === 'function') vdOpen(v); return; }
  if (/^CPX-/.test(v) && typeof cpxOpenDetail === 'function') return cpxOpenDetail(v);
  if (/^HD-/.test(v) && typeof ctOpenDetail === 'function') return ctOpenDetail(v);
  if (/^TT-/.test(v) && typeof ppOpenDetail === 'function') return ppOpenDetail(v);
  if (/^(BG|CTVP|DAIT)-/.test(v)) {      // So sánh báo giá / Quản lý dự án read `?code=` themselves: a ref button elsewhere goes there
    const to = `#/procure/${/^BG-/.test(v) ? 'quotes' : 'renovations'}?code=${v}`;
    if (location.hash !== to && uiHashParams().get('code') !== v) location.hash = to;
    return;
  }
  if (/^HSCT-/.test(v) && typeof dbState !== 'undefined') {
    if (appState.view === 'spend' && spState.sub === 'docs') return dbOpen(v);
    location.hash = `#/contracts/docs?code=${v}`;
    return;
  }
  if (/^OPX-/.test(v) || spState.sub === 'opex') return spOpenDetail(v);      // a bad code on another list: that page says so itself
}
const SP_ROUTE_RE = /^#\/(spend-|budget|procure|contracts|docs)/;
const SP_ITEM_RE = /^#\/(spend-item|budget\/item)/;
if (!SP_ROUTE_RE.test(location.hash || '') || SP_ITEM_RE.test(location.hash || '')) spPendingLink = null;
window.addEventListener('ico:navigated', () => {
  const m = SP_ROUTE_RE.test(location.hash || '') && !SP_ITEM_RE.test(location.hash || '') ? SP_LINK_RE.exec(location.hash || '') : null;
  if (!m) { spPendingLink = null; return; }
  const link = { kind: m[1], value: m[2] };
  // Same page already shown: open now; otherwise after the page renders (renderSpendView).
  if (spState.meta && appState.view === 'spend' && !spState.rendering) spOpenLink(link);
  else spPendingLink = link;
});

const SP_RANK = { none: 0, viewer: 1, editor: 2, approver: 3, admin: 4 };
const spCan = (min) => SP_RANK[(spState.meta && spState.meta.role) || 'none'] >= SP_RANK[min];
const spMoney = (v) => uiMoney(v, 'VND', 3);
/* Same rule as spend/payments.py::share / split: ROUND_HALF_UP on whole đồng, the last part takes the remainder.
   BigInt keeps value x weight exact above 2^53; weights are scaled to hundredths (the form sends 2-decimal percents). */
function spShare(value, w, whole = 100) {
  const a = BigInt(Math.round(w * 100)), b = BigInt(Math.round(whole * 100));
  return Number((2n * BigInt(value) * a + b) / (2n * b));
}
function spSplit(value, weights) {
  const whole = weights.reduce((s, w) => s + w, 0);
  const out = weights.slice(0, -1).map(w => spShare(value, w, whole));
  return [...out, value - out.reduce((s, a) => s + a, 0)];
}
/* What routers/spend_payments.py::_apply stores for an instalment given as a percent: share of the value, except the instalment
   that completes 100 % (every other one has a percent) takes value minus the others' amounts. `others` = [{percent, amount}]
   without the instalment being edited. null = cannot compute; a negative result means the others already exceed the value. */
function spInstalmentAmount(value, percent, others) {
  if (!value || percent === null || !(percent >= 0 && percent <= 100)) return null;
  const h = (x) => Math.round(x * 100);
  return others.length && others.every(x => x.percent !== null) && others.reduce((s, x) => s + h(x.percent), 0) + h(percent) === 10000
    ? value - others.reduce((s, x) => s + x.amount, 0) : spShare(value, percent);
}
/* Status line of the Chi phí settings tab, shared by its panels. */
const spSettingsStatus = (t, ok) => { const el = $('#spSettingsMsg'); if (el) { el.textContent = t || ''; el.className = 'criteria-status' + (t ? (ok ? ' ok' : ' error') : ''); } };
const spDate = (iso) => esc(uiDate(iso));
// API timestamps are UTC (offset attached); a bare one is UTC too. Shown in the viewer's local time.
const spTime = (iso) => {
  if (!iso) return '—';
  const s = String(iso), d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : `${s}Z`);
  return isNaN(d) ? esc(s) : uiDateTime(d);
};
const spPill = (tone, label) => uiPill(tone, label);
/* Payment / vendor states are finance words, not health levels: a neutral tag coloured by tone (never the 4 pill words). */
const spFinTag = (tone, label) => `<span class="tag${tone === 'crit' ? ' tone-crit' : tone === 'bad' ? ' tone-bad' : tone === 'warn' ? ' tone-warn' : ''}">${esc(label)}</span>`;
/* A tick list with a search box and a running total: [{value, label, amount}]. Read with spCheckValues. */
function spCheckList(name, title, items, value = []) {
  return `<div class="field sp-span2 sp-check" data-chk="${esc(name)}"><span class="field-label">${esc(title)}</span>
    <input type="search" data-chk-q data-nodirty placeholder="Tìm mã hoặc tên" aria-label="Tìm: ${esc(title)}">
    <div class="sp-check-list">${items.map(o => `<label class="finding-filter-item" data-t="${esc(`${o.value} ${o.label}`)}"><input type="checkbox" value="${esc(o.value)}" data-amount="${Number(o.amount) || 0}"${value.includes(o.value) ? ' checked' : ''}><span>${esc(o.label)} <b class="num">${spMoney(o.amount)}</b></span></label>`).join('')}</div>
    <p class="muted-sub" data-chk-sum aria-live="polite"></p></div>`;
}
const spCheckValues = (root, name) => Array.from(root.querySelectorAll(`[data-chk="${name}"] input:checked`), i => i.value);
function spCheckBind(root) {
  root.querySelectorAll('[data-chk]').forEach(box => {
    const sum = () => {
      const on = Array.from(box.querySelectorAll('input:checked'));
      box.querySelector('[data-chk-sum]').textContent = `Đã chọn ${on.length} · tổng ${spMoney(on.reduce((t, i) => t + Number(i.dataset.amount), 0))}`;
    };
    box.addEventListener('change', sum);
    box.addEventListener('input', (e) => {
      if (!e.target.matches('[data-chk-q]')) return;
      box.querySelectorAll('[data-t]').forEach(l => { l.hidden = !uiMatchWords(l.dataset.t, e.target.value); });
    });
    sum();
  });
}
/* Workflow state (Nháp, Đã trình, Dự kiến, Ngừng…) is not a health level: a neutral tag, never an AN TOÀN / THEO DÕI glyph (MASTER §3).
   Only a real bad / crit outcome (Không duyệt) keeps its pill. */
const spStatus = (tone, label) => ['ok', 'warn', 'na'].includes(tone) ? uiTag(label) : spPill(tone, label);

/* Wizard parts shared by the Opex and Capex details (spend/workflow.py gives `workflow` and `refs`; absent on an older pod). */
function spFlowHtml(wf) {
  if (!wf) return '';
  if (wf.terminal) return `<p class="sp-flow-closed"><span aria-hidden="true">✓</span>${esc(wf.label)}</p>`;   // renewed / stopped / closed: no open step
  const cur = wf.steps.findIndex(x => x.state === 'current');   // < 640 px only the current step + "n/N" shows (modules.css)
  const seen = new Set();      // one note ("Hợp đồng ở …" of a renewed line) is said once, not under each of four steps
  const steps = wf.steps.map(x => !x.note ? x : seen.has(x.note) ? { ...x, note: null } : (seen.add(x.note), x));
  return `<div class="sp-flow">${uiFlow(steps, { label: 'Các bước của khoản này' })}<span class="sp-flow-n" aria-hidden="true">${cur < 0 ? wf.steps.length : cur + 1}/${wf.steps.length}</span></div>${wf.note ? uiNote(wf.note, 'warn') : ''}`;
}
/* The next step the viewer may do, else null. */
const spNext = (wf) => (wf && wf.next && spCan(wf.next.role) ? wf.next : null);
const spNextLabel = (nx) => `Bước tiếp: ${esc(nx.label)}`;
const SP_ROLE = { editor: 'người soạn', approver: 'người duyệt', admin: 'quản trị' };
/* The one head of every step flow: { primary } = escaped "Bước tiếp: <step>" button text when the viewer may do `next`; else { state } = plain text
   "Chờ <role>: <step>" (a role outside SP_ROLE reads "người có quyền"), or with no next step `caveat` / "Đã xong — <doneLabel>". `can` overrides spCan(role). */
function spHead({ next, role = next && next.role, can = spCan(role), doneLabel = '', caveat = '' }) {
  if (!next) return caveat ? { state: caveat } : { state: `Đã xong — ${doneLabel}`, done: true };   // done: the state line already names the status, so no second tag beside it
  return can ? { primary: spNextLabel(next) } : { state: `Chờ ${SP_ROLE[role] || 'người có quyền'}: ${next.label}` };
}
/* spHead for an Opex / Capex workflow; `cmd` = { label, role } replaces the wizard step (a command by status). "Đã xong" only when nothing is left:
   a closed line shows its label, an open note or a warned step shows what still needs a look. */
function spWfHead(wf, cmd) {
  if (!wf && !cmd) return {};
  const warn = wf && wf.steps.find(s => s.state === 'warn');
  const caveat = !wf ? '' : wf.terminal ? wf.label : wf.note || (warn ? `Còn việc cần kiểm: ${warn.label}` : '');
  return spHead({ next: cmd || (wf && wf.next), doneLabel: wf ? wf.label : '', caveat });
}
const spStepLine = (st) => st ? (st.index ? `Bước ${st.index}/${st.total} · ${esc(st.label)}` : esc(st.label || 'Hoàn tất')) : '';
/* Instalments above the contract value (`scheduleOver` from the server, đ): the one level (THEO DÕI) and sentence everywhere. */
/* '' when the schedule does not exceed the value; `wrap` puts the message in its element only then. */
const spOverHtml = (o, wrap = (h) => h) => { const amount = Number(o && o.scheduleOver) || 0; return amount > 0 ? wrap(`${uiLevelPill('warn')} Lịch đợt vượt giá trị HĐ ${spMoney(amount)}`) : ''; };
const spRefLink = (c) => `<button class="btn btn-ghost btn-sm sp-link" type="button" data-sp-ref="${esc(c)}">${esc(c)}</button>`;
function spRefsHtml(refs) {
  if (!refs) return '';
  const lk = spRefLink;
  const rows = [
    ...refs.proposals.map(r => `<li>Tờ trình ${lk(r.code)} ${uiTag(r.statusLabel)}${r.imported ? ` ${uiTag('Nhập từ bản cũ')}` : ''}</li>`),
    ...refs.quotes.map(r => `<li>Báo giá ${lk(r.code)} ${esc(r.title)} ${uiTag((typeof QT_STATUS !== 'undefined' && QT_STATUS[r.status] || ['', r.status])[1])}</li>`),
    ...(refs.projects || []).map(r => `<li>Dự án ${lk(r.code)} ${esc(r.name)}</li>`),
    ...refs.planLines.map(r => `<li>Kế hoạch FY ${esc(r.fiscalYear)} · v${esc(r.version)} · ${esc(r.title)}${r.applied ? ` ${uiTag('Đã áp dụng')}` : ''}</li>`),
  ];
  return rows.length ? `<h3 class="sp-h">Liên quan</h3><ul class="sp-files">${rows.join('')}</ul>` : '';
}
/* Ref links, "Tờ trình" / "Báo giá" codes and the next-step button open objects of other pages; shared by both details. */
function spHandleRef(e) {
  const r = e.target.closest('[data-sp-ref]');
  if (!r) return false;
  spOpenLink({ kind: 'code', value: r.dataset.spRef });
  return true;
}
const spOpenWorkspace = (kind, code) => { location.hash = `#/spend-item?${new URLSearchParams({ k: kind, c: code })}`; };
function spRunNext(nx, kind, code, title) {
  if (nx.action === 'ct-new') ctOpenCreate({ kind, code, title: `Hợp đồng ${title}` });
  else if (nx.action === 'pp-new' && typeof ppOpenCreate === 'function') ppOpenCreate(kind === 'capex' ? { capexCode: code, subject: title } : { opexCodes: [code], subject: title });
  else if (nx.action === 'pp-open') spOpenLink({ kind: 'code', value: nx.code });
  else if (nx.action === 'qt-goto') { spCloseDialog(); goPage('spend-quotes'); }
  else if (nx.action === 'ct-goto' && typeof ctOpenDetail === 'function') ctOpenDetail(nx.code, false, true);
}

/* "Hợp đồng & thanh toán" of one Opex item / Capex project (spend/execution.py): paid and payment schedule against the
   budget, its contracts, and "Tạo hợp đồng" (editor; the click is handled by the detail: data-ct-new-for). */
function spExecHtml(ex, contracts = [], extraButtons = '') {
  if (!ex) return extraButtons ? `<div class="sp-inline">${extraButtons}</div>` : '';     // pod of the previous release
  const pct = ex.budget ? Math.min(100, ex.paid * 100 / ex.budget) : 0;
  const list = contracts.length ? `<ul class="sp-files">${contracts.map(c => `<li>${spRefLink(c.code)}
      ${esc(c.title)} ${uiTag(c.statusLabel)}<span class="muted-sub">${c.payments ? `Đã trả ${spMoney(c.paid)} / lịch ${spMoney(c.scheduled)}` : 'Chưa khai đợt thanh toán'}</span></li>`).join('')}</ul>` : '';
  const create = spCan('editor') ? '<button class="btn btn-ghost btn-sm" type="button" data-ct-new-for="1"><i data-lucide="plus"></i>Tạo hợp đồng</button>' : '';
  return `<h3 class="sp-h">Hợp đồng & thanh toán</h3>
    <div class="sp-exec">
      <div class="sp-exec-head">${ex.level === 'na' ? uiTag(ex.note) : ex.level === 'ok' ? uiTag('Chưa vượt ngân sách') : spPill(ex.level, UI_LEVELS[ex.level][1])}${ex.note && ex.level !== 'na' ? `<b>${esc(ex.note)}</b>` : ''}<span>Đã trả <b>${spMoney(ex.paid)}</b> / ngân sách ${spMoney(ex.budget)}</span></div>
      <span class="sr-bar sp-exec-bar" aria-hidden="true"><span style="width:${pct.toFixed(1)}%"></span></span>
      <p class="muted-sub">Lịch thanh toán ${spMoney(ex.scheduled)} · ${uiNumber(ex.contracts)} hợp đồng, ${uiNumber(ex.signed)} đã ký${ex.noSchedule ? ` (${uiNumber(ex.noSchedule)} chưa khai đợt)` : ''}</p>
      ${list}
    </div>
    ${create || extraButtons ? `<div class="sp-inline">${create}${extraButtons}</div>` : ''}`;
}
/* "Nhập dữ liệu cũ" of an Opex item (approver): an old contract with its signed scan + signing date and the instalments
   already paid, entered through the normal APIs one after another (spLegacySave). Shown when the line has no contract
   yet or a contract still has unpaid / unscheduled instalments. */
let spLgSeq = 0;
function spLegacyRow() {
  const n = ++spLgSeq;
  return `<div class="sp-legacy-row" data-n="${n}">
      <label class="field"><span>Số tiền (đ)</span><input type="number" data-money id="lgAmt${n}" min="1" step="1"></label>
      <label class="field"><span>Ngày trả</span><input data-date id="lgAt${n}"></label>
      <label class="field"><span>Số UNC</span><input type="text" id="lgRef${n}" maxlength="64"></label>
      <button class="btn btn-ghost btn-sm" type="button" data-lg-del aria-label="Bỏ dòng"><i data-lucide="x"></i></button></div>`;
}
function spLegacyHtml(it) {
  const cs = it.contracts || [];
  if (!spCan('approver') || (cs.length && !cs.some(c => c.payments === 0 || c.scheduled > c.paid))) return '';
  return `<details class="sp-legacy" id="spLegacy"><summary>Nhập dữ liệu cũ</summary>
    <p class="panel-sub">${cs.length ? 'Khoản đã có hợp đồng: đợt đã trả trước đây của hợp đồng đó ghi ở nút “Đã trả trước đây” trong từng đợt. Form này tạo thêm một hợp đồng cũ.'
      : 'Hợp đồng đã ký và các đợt đã trả trước khi dùng ICO. Hồ sơ chứng từ của đợt bổ sung sau ở Hồ sơ chứng từ.'}</p>
    <div class="src-grid">
      <label class="field sp-span2"><span>Tên hợp đồng</span><input type="text" id="lgTitle" maxlength="255" value="${esc(`Hợp đồng ${it.title}`)}"></label>
      <div class="field"><span class="field-label">PDF đã ký</span>${uiDropzone('lgFile', 'Chọn bản ký (PDF)', 'Không bắt buộc', '.pdf')}</div>
      <label class="field"><span>Ngày ký</span><input data-date id="lgSignedAt"></label>
    </div>
    <h4 class="pp-rec-title">Đợt đã trả</h4>
    <div id="lgRows">${spLegacyRow()}</div>
    <p class="src-result" id="spLgMsg" role="status"></p>
    <div class="sim-actions">
      <button class="btn btn-ghost btn-sm" type="button" data-lg-add><i data-lucide="plus"></i>Thêm đợt</button>
      <span class="src-spacer"></span>
      <button class="btn btn-ghost btn-sm" type="button" data-sp-import="contract"><i data-lucide="upload"></i>Nhập Excel hợp đồng</button>
      <button class="btn btn-ghost btn-sm" type="button" data-lg-proposal><i data-lucide="upload"></i>Nhập tờ trình đã duyệt (PDF)</button>
      <button class="btn btn-primary btn-sm" type="button" data-lg-save>Lưu dữ liệu cũ</button>
    </div></details>`;
}
async function spLegacySave(it, root) {
  const msg = (t, ok) => uiSetStatus('#spLgMsg', t, t ? (ok ? 'ok' : 'error') : '');
  const title = $('#lgTitle').value.trim(), file = $('#lgFile').files[0], signedAt = $('#lgSignedAt').value;
  if (!uiDatesValid(root)) return;
  if (!title) return msg('Nhập tên hợp đồng.');
  if (file && !signedAt) return msg('Nhập ngày ký của bản ký.');
  const rows = $$('#lgRows .sp-legacy-row', root).map(r => {
    const [amt, at, ref] = ['lgAmt', 'lgAt', 'lgRef'].map(k => $(`#${k}${r.dataset.n}`).value.trim());
    return { amt, at, ref };
  }).filter(r => r.amt || r.at || r.ref);
  const bad = rows.findIndex(r => !(Number(r.amt) > 0) || !r.at);
  if (bad >= 0) return msg(`Đợt ${bad + 1}: nhập số tiền và ngày trả.`);
  const btn = $('[data-lg-save]', root); btn.disabled = true;
  let code = null, made = 0;
  try {
    const c = await api.spendContracts.createContract({ body: { title, opexCode: it.code } });
    code = c.code;
    if (file) {
      const fd = new FormData(); fd.append('file', file); fd.append('signedAt', signedAt);
      await api.spendContracts.sign(code, { body: fd });
    }
    for (const [i, r] of rows.entries()) {
      const out = await api.spendPayments.createPayment(code, { body: { title: `Đợt ${i + 1}`, amount: Number(r.amt) } });
      const pid = out.items[out.items.length - 1].id;
      await api.spendPayments.markPaid(code, pid, { body: { legacy: true, paidAt: r.at, paidAmount: Number(r.amt), paymentRef: r.ref } });
      made++;
    }
  } catch (err) {
    btn.disabled = false;
    if (!code) return msg(err.message);
    await spRefresh();
    // the pane was re-rendered: say where it stopped in the contract's dialog, where the rest is done by hand
    if (typeof ctOpenDetail === 'function') await ctOpenDetail(code);
    spMsg(`Đã tạo ${code}${file ? ', bản ký' : ''}${made ? `, ${made} đợt đã trả` : ''}; dừng vì: ${err.message} Làm tiếp ở hợp đồng này.`);
    return;
  }
  await spRefresh();
  if (typeof ctOpenDetail === 'function') ctOpenDetail(code);
}

const SP_CYCLES = [['yearly', 'Hằng năm'], ['quarterly', 'Hằng quý'], ['monthly', 'Hằng tháng'], ['one_time', 'Một lần']];
const SP_STATUS_FILTER = [['open', 'Đang mở'], ['expiring', 'Sắp hết hạn'], ['overdue', 'Quá hạn'],
  ['planned', 'Dự kiến'], ['active', 'Đang hiệu lực'], ['renewed', 'Đã gia hạn'], ['stopped', 'Ngừng'], ['all', 'Tất cả']];
const SP_GROUPS = { hw_warranty: 'Bảo hành phần cứng', license: 'License', dc_maintenance: 'Bảo trì DC', outsourced: 'Thuê ngoài', other: 'Khác' };

async function spLoadMeta(force) {
  if (spState.meta && !force) return;
  spState.meta = await api.spend.meta();
}

const spOpexQuery = (page, size) => {
  const f = spState.filter, qs = new URLSearchParams({ page, size });
  ['fy', 'status', 'category', 'vendor', 'costCenter', 'q', 'step'].forEach(k => { if (f[k] !== '' && f[k] !== null) qs.set(k, f[k]); });
  return qs;
};
async function spLoadList() {
  spState.loading = true;
  try {
    // one request: the list carries the whole-register expiring / overdue counters (audit API-04)
    const list = await api.spend.listOpex({ query: spOpexQuery(spState.filter.page, 50) });
    spState.list = list;
    spState.counts = list.counts || { expiring: 0, overdue: 0 };
    spState.error = null;
    spState.loadedAt = Date.now();
  } catch (err) { spState.error = err.message; }
  spState.loading = false;
}

async function renderSpendView() {
  spState.rendering = true;
  try { await spRenderSpendSub(); } finally { spState.rendering = false; }
  if (spPendingLink && spState.meta) { const l = spPendingLink; spPendingLink = null; spOpenLink(l); }
}

async function spRenderSpendSub() {
  const mount = $('#spendMount');
  if (!mount) return;
  // every Chi phí tab shows the same loading state while its data comes (several showed nothing)
  mount.innerHTML = uiLoading();
  try {
    await spLoadMeta();
  } catch (err) {
    mount.innerHTML = `<div class="panel">${uiError(err.message)}</div>`;
    return;
  }
  const want = uiHashParams().get('code') || '';
  spState.selected = uiShowLink = want;
  if (typeof cpxState !== 'undefined') cpxState.selected = want;
  if (typeof ctState !== 'undefined') ctState.selected = want;
  if (typeof ppState !== 'undefined') ppState.selected = want;
  if (typeof dbState !== 'undefined') dbState.selected = want;
  if (spState.sub === 'capex' && typeof renderCapexPage === 'function') { await renderCapexPage(); return; }
  if (spState.sub === 'plan' && typeof renderPlanPage === 'function') { await renderPlanPage(); return; }
  if (spState.sub === 'overview' && typeof renderSpendOverview === 'function') { await renderSpendOverview(); return; }
  if (spState.sub === 'contracts' && typeof renderContractsPage === 'function') { await renderContractsPage(); return; }
  if (spState.sub === 'proposals' && typeof renderProposalsPage === 'function') { await renderProposalsPage(); return; }
  if (spState.sub === 'vendors' && typeof renderVendorsPage === 'function') { await renderVendorsPage(); return; }
  if (spState.sub === 'quotes' && typeof renderQuotesPage === 'function') { await renderQuotesPage(); return; }
  if (spState.sub === 'quote-layouts' && typeof renderQuoteLayoutsPage === 'function') { await renderQuoteLayoutsPage(); return; }
  if (spState.sub === 'renovations' && typeof renderRenovationsPage === 'function') { await renderRenovationsPage(); return; }
  if (spState.sub === 'docs' && typeof renderDocsPage === 'function') { await renderDocsPage(); return; }
  if (spState.sub === 'item' && typeof renderWorkspacePage === 'function') { await renderWorkspacePage(); return; }
  if (spState.sub === 'payments' && typeof renderPaymentsPage === 'function') { await renderPaymentsPage(false, false, uiHashParams().get('p') || ''); return; }
  spFilterLoad('opex', spState.filter, SP_OPEX_DEFAULT, SP_OPEX_HASH);
  spState.filter.page = 1;
  await spLoadList();
  spRenderPage();
  spBindPage();
}

/* Opex list → detail (design-system/ico/pages/danh-sach.md): the same uiPaneOrDialog / uiListKeys model as Hợp đồng and Tờ trình
   (ui.js, audit FE-20 / FE-25). The pane exists only here, on wide screens; elsewhere the detail opens in the dialog. */

/* A table, or — with no rows — one empty state outside the scroll area, so its sentence is never clipped at 390 px. */
const spTableOrEmpty = (head, rows, emptyText, action, cls = '', id = '') => rows
  ? `<div class="table-scroll"><table class="data-table sp-table ${cls}"${id ? ` id="${id}"` : ''}><thead>${head}</thead><tbody>${rows}</tbody></table></div>` : uiEmpty(emptyText, action);

const SP_CLOSED = ['renewed', 'stopped'];   // the server refuses bulk edits of these
const SP_PICK_MAX = 100;
const SP_VIEWS = [['open', 'Đang mở'], ['expiring', 'Sắp hết hạn'], ['overdue', 'Quá hạn'], ['all', 'Tất cả']];

/* Time left of a running line; any other line, and one that has not started, shows its label. */
const spLeft = (it) => it.status !== 'active' || it.notStarted ? it.displayLabel : it.daysLeft < 0 ? `quá ${-it.daysLeft} ngày` : it.daysLeft === 0 ? 'hết hạn hôm nay' : `còn ${it.daysLeft} ngày`;

/* Time buckets of the page's items (server order: by end date). Money per bucket = sum of the rows shown. */
function spBuckets(items) {
  const order = [['overdue', 'Quá hạn'], ['d30', 'Trong 30 ngày'], ['d90', '31–90 ngày'], ['later', 'Sau 90 ngày'], ['other', 'Dự kiến / đã gia hạn / ngừng']];
  const key = (it) => it.status !== 'active' ? 'other' : it.daysLeft < 0 ? 'overdue' : it.daysLeft <= 30 ? 'd30' : it.daysLeft <= 90 ? 'd90' : 'later';
  return order.map(([k, label]) => { const g = items.filter(it => key(it) === k); return { k, label, items: g, sum: g.reduce((t, it) => t + (Number(it.amountGross) || 0), 0) }; })
    .filter(g => g.items.length);
}

/* Sentence, level and name all come from the whole-register counters, so a filter or search never changes the verdict. */
function spVerdict(l, c, maxDays) {
  const fy = spState.filter.fy;
  const meta = `${l.total} khoản theo danh sách đang lọc (${fy ? `FY ${fy}` : 'mọi năm'}) · ${spMoney(l.sumGross)} sau VAT (trước VAT ${spMoney(l.sumNet)})`;
  const named = (it, when) => it ? `, ${when} ${spRecLink('budget/opex', it.code)} (${it.daysLeft < 0 ? `quá ${-it.daysLeft} ngày` : it.daysLeft === 0 ? 'hôm nay' : `còn ${it.daysLeft} ngày`})` : '';
  if (c.overdue) return spLinkVerdict('crit', meta, `Gia hạn hoặc ngừng ${esc(c.overdue)} khoản Opex quá hạn${named(c.overdueFirst, 'lâu nhất')}.`, [], 'Kết luận Opex', '', 'Quá hạn');
  if (c.expiring) {
    const it = c.expiringFirst;
    return spLinkVerdict(it && it.tone !== 'ok' ? it.tone : 'warn', meta, `${esc(c.expiring)} khoản Opex hết hạn trong ${esc(maxDays)} ngày${named(it, 'sớm nhất')}.`, [], 'Kết luận Opex', '', 'Sắp hết hạn');
  }
  return spLinkVerdict('ok', meta, `Không có khoản quá hạn hay sắp hết hạn trong ${esc(maxDays)} ngày.`, [], 'Kết luận Opex', '', 'Còn hạn');
}

function spRenderPage() {
  if (spState.error && !spState.list) { $('#spendMount').innerHTML = `<div class="panel">${uiError(spState.error)}</div>`; return; }
  const m = spState.meta, f = spState.filter, l = spState.list || { items: [], total: 0, sumGross: 0 }, c = spState.counts || {};
  const maxDays = Math.max(...m.settings.reminderDays);
  const pages = Math.max(1, Math.ceil(l.total / 50));
  const row = (it) => `<li class="sp-li" role="option" id="sp-opt-${esc(it.code)}" data-sp-code="${esc(it.code)}" aria-selected="${it.code === spState.selected}">
      <span class="hm-lv lv-${it.notStarted && it.tone === 'ok' ? 'na' : esc(it.tone)}" aria-hidden="true"></span>
      <span class="sp-li-t">${spCan('editor') && !SP_CLOSED.includes(it.status) ? `<input type="checkbox" class="sp-pick" tabindex="-1" data-sp-pick aria-label="Chọn ${esc(it.code)}"> ` : ''}${esc(it.title)}</span>
      <span class="sp-li-r"><b class="num">${spMoney(it.amountGross)}</b>${esc(spLeft(it))}</span>
      <span class="sp-li-m">${esc(it.code)} · ${esc(it.vendorName || 'chưa có NCC')}</span>
      <span class="sp-li-s">${it.step ? `${spStepLine(it.step)} · ` : ''}hết ${spDate(it.endDate)}</span>
      <span class="sr-only">${esc(it.displayLabel)}</span></li>`;
  const groups = spBuckets(l.items).map(g => `<li class="hm-group" role="presentation"><span>${esc(g.label)}</span><span class="num">${spMoney(g.sum)}</span></li>${g.items.map(row).join('')}`).join('');
  const named = (list, v, text) => { const x = list.find(o => String(o.id) === v); return x ? text(x) : v; };
  const statusLabel = f.status !== 'all' && (SP_STATUS_FILTER.find(([v]) => v === f.status) || ['', f.status])[1];
  const otherLabels = [
    f.fy && `FY ${f.fy}`, f.category && named(m.categories, f.category, x => x.name), f.vendor && named(m.vendors, f.vendor, x => x.name),
    f.costCenter && named(m.costCenters, f.costCenter, x => `${x.code} — ${x.name}`), f.q && `“${f.q}”`, f.step && `Bước: ${spState.stepLabel || f.step}`,
  ].filter(Boolean);
  const filterLabels = f.status !== SP_OPEX_DEFAULT.status && statusLabel ? [statusLabel, ...otherLabels] : otherLabels;   // chip: only what differs from the default
  const emptyLabels = [statusLabel && statusLabel.toLowerCase(), ...otherLabels].filter(Boolean);
  const extraFilters = [f.fy, f.category, f.vendor, f.costCenter].filter(v => v !== '' && v !== null).length + (SP_VIEWS.some(([v]) => v === f.status) ? 0 : 1);
  const newBtn = spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-sp-new><i data-lucide="plus"></i>Thêm khoản</button>' : '';
  const more = uiMoreMenu([spCan('editor') && { attr: `data-sp-pick-mode aria-pressed="${spState.pick.on}"`, label: 'Chọn nhiều' },
    { attr: 'data-sp-xlsx', label: 'Xuất Excel danh sách' }, spCan('editor') && { attr: 'data-sp-import="opex"', label: 'Nhập Excel' }], 'Thao tác danh sách', { text: 'Danh sách' });
  $('#spendMount').innerHTML = `
    ${spVerdict(l, c, maxDays)}
    <p class="src-result" id="spListMsg" role="status"></p>
    <h2 class="sr-only">Danh sách Opex</h2>
    <section class="hm-split panel sp-split" aria-label="Danh sách Opex">
      <div class="hm-list">
        ${spToolbar(uiViews('data-sp-view', f.status, SP_VIEWS.map(([v, t]) => [v, `${esc(t)}${v === 'expiring' && c.expiring ? ` <span class="n">${esc(c.expiring)}</span>` : v === 'overdue' && c.overdue ? ` <span class="n">${esc(c.overdue)}</span>` : ''}`])),
          uiPhone() ? newBtn : '')}
        ${spCan('editor') ? `<div class="sp-pickbar" id="spPickBar" role="region" aria-label="Khoản Opex đã chọn" hidden>
          <span class="sp-pickbar-n"><b class="num" id="spPickN" aria-live="polite"></b> khoản · tổng <b class="num" id="spPickSum"></b></span>
          <button class="btn btn-secondary btn-sm" type="button" data-sp-xlsx="picked">Xuất đã chọn</button>
          <button class="btn btn-secondary btn-sm" type="button" data-sp-pick-act="owner">Đổi người phụ trách</button>
          <button class="btn btn-secondary btn-sm" type="button" data-sp-pick-act="cc">Đổi trung tâm chi phí</button>
          <button class="btn btn-ghost btn-sm" type="button" data-sp-pick-act="clear">Bỏ chọn</button></div>` : ''}
        ${spFilterChip(filterLabels)}
        ${groups ? '<button class="skip-link" type="button" data-sp-skip="#spList">Tới danh sách</button>' : ''}
        ${spSearchRow('spQ', `data-sp-filter="q" value="${esc(f.q)}" placeholder="Mã, dịch vụ, NCC, serial…"`, uiPhoneFold(`${uiPhone() ? more : ''}
          <details class="sp-more"${extraFilters ? ' open' : ''}><summary>Lọc${extraFilters ? ` <span class="n">${extraFilters}</span>` : ''}</summary>
            <div class="sp-filters sp-filters-pop">
              <label class="field"><span>Năm tài chính</span><select data-sp-filter="fy">${uiOption('', 'Tất cả', f.fy)}${m.fiscalYears.map(y => uiOption(y, `FY ${y}`, f.fy)).join('')}</select></label>
              <label class="field"><span data-tip="Đang mở gồm khoản Dự kiến và Đang hiệu lực (chưa gia hạn, chưa ngừng).">Trạng thái</span><select data-sp-filter="status">${SP_STATUS_FILTER.map(([v, t]) => uiOption(v, t, f.status)).join('')}</select></label>
              <label class="field"><span>Loại chi phí</span><select data-sp-filter="category">${uiOption('', 'Tất cả', f.category)}${m.categories.map(x => uiOption(x.id, x.name, f.category)).join('')}</select></label>
              <label class="field"><span>Nhà cung cấp</span><select data-sp-filter="vendor">${uiOption('', 'Tất cả', f.vendor)}${m.vendors.map(x => uiOption(x.id, x.name, f.vendor)).join('')}</select></label>
              <label class="field"><span>Trung tâm chi phí</span><select data-sp-filter="costCenter">${uiOption('', 'Tất cả', f.costCenter)}${m.costCenters.map(x => uiOption(x.id, `${x.code} — ${x.name}`, f.costCenter)).join('')}</select></label>
            </div></details>${uiPhone() ? '' : `${more}${newBtn}`}`, { active: extraFilters }))}
        ${spState.error ? uiError(spStale(spState.error, spState.loadedAt)) : ''}
        ${groups ? `<ul class="hm-rows" id="spList" role="listbox" tabindex="0" aria-label="Khoản Opex, sắp theo ngày hết hạn"${spState.pick.on ? ' class="is-pick"' : ''}>${groups}</ul>`
          : emptyLabels.length ? spFilteredEmpty('khoản', emptyLabels, filterLabels.length ? undefined : '<button class="btn btn-ghost btn-sm" type="button" data-sp-view="all">Xem tất cả</button>')
          : uiEmpty(spCan('editor') ? 'Chưa có khoản nào khớp bộ lọc. Bước 1: bấm “Thêm khoản” hoặc “Nhập Excel”. Bước 2: chọn khoản ở danh sách để xem, gia hạn hoặc ngừng. Bước 3: theo dõi mục Sắp hết hạn.' : 'Chưa có khoản nào khớp bộ lọc. Quyền chỉnh sửa do quản trị viên cấp.',
            '<button class="btn btn-ghost btn-sm" type="button" data-open-guide>Hướng dẫn</button>')}
        <div class="hm-hint sp-pager"><span>${esc(l.total)} khoản · trang ${esc(f.page)}/${esc(pages)}</span>
          ${pages > 1 ? `<button class="btn btn-ghost btn-sm" type="button" data-sp-page="${f.page - 1}" ${f.page <= 1 ? 'disabled' : ''}>Trước</button>
          <button class="btn btn-ghost btn-sm" type="button" data-sp-page="${f.page + 1}" ${f.page >= pages ? 'disabled' : ''}>Sau</button>` : ''}
          ${l.total ? '<span><kbd>J</kbd> <kbd>K</kbd> chuyển</span>' : ''}</div>
      </div>
      <div class="hm-detail sp-detail" id="spDetail" aria-live="polite" aria-labelledby="spPaneTitle">${l.items.length ? uiNote('Đang mở…') : uiEmpty(l.items.length ? 'Chọn một khoản ở danh sách bên trái.' : 'Không có khoản nào để xem.')}</div>
    </section>`;
  refreshIcons();
  spPickSync(l.items);
  // a deep link (?code=) is opened by renderSpendView: do not race it with the first row
  if (!(spPendingLink && spPendingLink.kind === 'code' && !/^(CPX|HD|TT|BG|CTVP|DAIT)-/.test(spPendingLink.value))) return uiShowFirst(l.items.map(it => it.code), spState.selected, spOpenDetail, '#spDetail');
  uiShowLink = '';
}

/* "Xuất Excel" of the filtered Opex list: one request with the server's largest page (200), rows in the on-screen (bucket) order. */
async function spOpexExport(btn) {
  const f = spState.filter, m = spState.meta;
  const named = (list, v, text) => { const x = list.find(o => String(o.id) === v); return x ? text(x) : v; };
  await uiExportList({ btn, filename: 'ICO_Chi_phi_Opex', title: 'Opex',
    cols: [{ key: 'code', label: 'Mã' }, { key: 'title', label: 'Khoản' }, { key: 'vendor', label: 'Nhà cung cấp' }, { key: 'contracts', label: 'Hợp đồng' },
      { key: 'end', label: 'Ngày kết thúc' }, { key: 'left', label: 'Thời hạn' }, { key: 'amount', label: 'Giá trị sau VAT (đ)', fmt: 'int' }, { key: 'owner', label: 'Người phụ trách' }],
    rows: async () => {
      const picked = btn.dataset.spXlsx === 'picked';      // the ticked items themselves: some may be outside the filter on screen
      const l = picked ? { items: [...spState.pick.items.values()].map(x => x.it) } : await api.spend.listOpex({ query: spOpexQuery(1, 200) });
      const items = spBuckets(l.items).flatMap(g => g.items);
      return { rows: items.map(it => ({ code: it.code, title: it.title, vendor: it.vendorName || '', contracts: it.contracts.map(c => c.code).join(', '), end: it.endDate ? spDate(it.endDate) : '',
        left: spLeft(it), amount: Number(it.amountGross) || 0, owner: it.ownerName || '' })), notes: [picked ? ['Phạm vi', `${items.length} khoản đã chọn`] : l.total > items.length && ['Giới hạn', `Chỉ gồm ${items.length} / ${l.total} dòng.`]] };
    },
    notes: btn.dataset.spXlsx === 'picked' ? [] : [['Trạng thái', (SP_STATUS_FILTER.find(([v]) => v === f.status) || ['', f.status])[1]], ['Năm tài chính', f.fy && `FY ${f.fy}`],
      ['Loại chi phí', f.category && named(m.categories, f.category, x => x.name)], ['Nhà cung cấp', f.vendor && named(m.vendors, f.vendor, x => x.name)],
      ['Trung tâm chi phí', f.costCenter && named(m.costCenters, f.costCenter, x => `${x.code} — ${x.name}`)], ['Tìm', f.q], ['Bước', f.step && (spState.stepLabel || f.step)]] });
}

function spBindPage() {
  const mount = $('#spendMount');
  if (spState.bound) return;
  spState.bound = true;
  const apply = async () => { spState.filter.page = 1; spFilterSave('opex', spState.filter, SP_OPEX_DEFAULT, SP_OPEX_HASH); await spLoadList(); spRenderPage(); };
  mount.addEventListener('change', async (e) => {
    const el = e.target.closest('[data-sp-filter]');
    if (!el || el.dataset.spFilter === 'q') return;
    spState.filter[el.dataset.spFilter] = el.value;
    await apply();
  });
  mount.addEventListener('input', spSearchHandler('[data-sp-filter="q"]', async (q) => { spState.filter.q = q; await apply(); }));
  mount.addEventListener('click', async (e) => {
    const view = e.target.closest('[data-sp-view]');
    if (view) { spState.filter.status = view.dataset.spView; return apply(); }
    const skip = e.target.closest('[data-sp-skip]');
    if (skip) return $(skip.dataset.spSkip)?.focus();
    if (spState.sub === 'opex' && e.target.closest('[data-sp-filter-clear]')) { Object.assign(spState.filter, SP_OPEX_DEFAULT); spState.stepLabel = ''; return apply(); }
    const xb = e.target.closest('[data-sp-xlsx]');
    if (xb && spState.sub === 'opex') return spOpexExport(xb);
    if (e.target.closest('[data-sp-pick-mode]')) return spPickMode(!spState.pick.on);
    const act = e.target.closest('[data-sp-pick-act]');
    if (act) return spPickAct(act.dataset.spPickAct);
    const row = e.target.closest('[data-sp-code]');
    if (row && spState.pick.on && row.querySelector('[data-sp-pick]')) return spPickToggle(row.dataset.spCode, e.shiftKey);
    if (row) return spOpenDetail(row.dataset.spCode);
    if (e.target.closest('[data-sp-new]')) return spOpenForm(null);
    const pg = e.target.closest('[data-sp-page]');
    if (pg && !pg.disabled) { spState.filter.page = Number(pg.dataset.spPage); await spLoadList(); spRenderPage(); }
  });
  mount.addEventListener('keydown', (e) => {
    if (spState.sub !== 'opex') return;
    if (e.key === 'Escape' && spState.pick.on) return spPickMode(false);
    if (!e.target.closest('#spList')) return;
    if (e.key.toLowerCase() === 'x' && spState.pick.on && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const code = (e.target.closest('[data-sp-code]') || {}).dataset?.spCode || spState.selected;
      if (code && $(`#spList [data-sp-code="${CSS.escape(code)}"] [data-sp-pick]`)) { e.preventDefault(); spPickToggle(code, false); }
      return;
    }
    uiListKeys(e, 'spCode', spState.selected, (code, focus) => spOpenDetail(code, focus));
  });
}

/* ---------- Bulk edit (D4): pick lines, change owner / cost centre once ---------- */
const spPickRows = () => $$('#spList [data-sp-code]').filter(r => r.querySelector('[data-sp-pick]')).map(r => r.dataset.spCode);

/* Repaint boxes + bar from spState.pick; rows of this page refresh the kept rowVersion / amount (or drop a line that is no longer editable). */
const spPickEntry = (it) => ({ it, rowVersion: it.rowVersion, gross: Number(it.amountGross) || 0 });
function spPickSync(items) {
  const P = spState.pick;
  (items || []).forEach(it => {
    if (!P.items.has(it.code)) return;
    if (SP_CLOSED.includes(it.status)) P.items.delete(it.code); else P.items.set(it.code, spPickEntry(it));
  });
  $$('#spList [data-sp-code]').forEach(r => {
    const on = P.items.has(r.dataset.spCode), box = r.querySelector('[data-sp-pick]');
    r.classList.toggle('is-picked', on);
    if (box) box.checked = on;
  });
  const bar = $('#spPickBar');
  if (!bar) return;
  bar.hidden = !P.on || !P.items.size;
  $('#spPickN').textContent = P.items.size;
  $('#spPickSum').textContent = spMoney([...P.items.values()].reduce((t, x) => t + x.gross, 0));
}

function spPickMode(on) {
  const P = spState.pick;
  P.on = on;
  if (!on) { P.items.clear(); P.last = ''; }
  const list = $('#spList'), btn = $('[data-sp-pick-mode]');
  if (list) list.classList.toggle('is-pick', on);
  if (btn) btn.setAttribute('aria-pressed', String(on));
  spPickSync();
}

function spPickToggle(code, range) {
  const P = spState.pick, rows = spPickRows();
  const byCode = new Map(((spState.list || {}).items || []).map(i => [i.code, i]));
  if (!byCode.has(code)) return;
  let codes = [code];
  const a = rows.indexOf(P.last), b = rows.indexOf(code);
  if (range && a >= 0 && b >= 0) codes = rows.slice(Math.min(a, b), Math.max(a, b) + 1);
  const turnOn = range ? true : !P.items.has(code);
  for (const c of codes) {
    if (!turnOn) { P.items.delete(c); continue; }
    if (!P.items.has(c) && P.items.size >= SP_PICK_MAX) { spMsg(`Chỉ chọn tối đa ${SP_PICK_MAX} khoản mỗi lần.`, false, null, { target: '#spListMsg' }); break; }
    P.items.set(c, spPickEntry(byCode.get(c)));
  }
  P.last = code;
  spPickSync();
}

function spPickAct(act) {
  if (act === 'clear') return spPickMode(false);
  const m = spState.meta, n = spState.pick.items.size;
  const isOwner = act === 'owner';
  const body = `<p class="panel-sub">Áp dụng cho ${esc(n)} khoản đã chọn. Số tiền, ngày và trạng thái giữ nguyên.</p>
    <form id="spBulkForm" class="sp-form" novalidate>${isOwner ? `
      <label class="field"><span>Người phụ trách</span><input name="ownerName" required maxlength="128"></label>
      <label class="field"><span>Email người phụ trách</span><input type="email" name="ownerEmail" maxlength="255"></label>` : `
      <label class="field"><span>Trung tâm chi phí</span><select name="costCenterId">${uiOption('', '— Không —', '')}${m.costCenters.filter(c => c.active).map(c => uiOption(c.id, `${c.code} — ${c.name}`, '')).join('')}</select></label>`}
    </form>`;
  uiPanelDialog(isOwner ? 'Đổi người phụ trách' : 'Đổi trung tâm chi phí', body,
    `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
     <button class="btn btn-primary btn-sm" type="button" id="spBulkSave" data-validate>Áp dụng</button>`);
  const form = $('#spBulkForm');
  spOnce('#spBulkSave', async () => {
    const set = isOwner ? { ownerName: form.ownerName.value.trim(), ownerEmail: form.ownerEmail.value.trim() || null }
      : { costCenterId: form.costCenterId.value === '' ? null : Number(form.costCenterId.value) };
    const items = [...spState.pick.items].map(([code, x]) => ({ code, rowVersion: x.rowVersion }));
    try {
      const r = await api.spend.bulkUpdateOpex({ body: { items, set } });
      spCloseDialog();
      spPickMode(false);
      await spRefresh();
      spListNotice(`Đã cập nhật ${r.updated} khoản.`);
    } catch (err) {
      spMsg(err, false, null, { form });
      if (err.status === 409 || err.status === 404) await spRefresh();     // fresh rowVersion; the pick stays
    }
  });
}

/* `open` = code to show afterwards: the page opens `selected` itself on a wide screen (once); narrow / dialog / off-page opens it here. */
async function spRefresh({ open } = {}) {
  await Promise.all([spLoadMeta(true), spLoadList()]);
  if (open) spState.selected = open;
  const onPage = appState.view === 'spend';
  if (onPage) await spRenderPage();
  if (open && !(onPage && uiWide() && ((spState.list || {}).items || []).some(i => i.code === open))) await spOpenDetail(open);
}

/* ---------- Dialog shell ---------- */
/* `text` may be an ApiError. A lost optimistic lock (409 "người khác sửa") keeps the typed data on screen and offers
   "Mở bản mới nhất" (`reopen` loads the current record after uiMayLeave); the form is never closed or marked clean. */
function spMsg(text, ok, reopen, opts) {
  if (opts && opts.form && uiFieldError(opts.form, text)) return;   // a server error naming a field lands on that field
  const dlg = $('#spDialog');
  const el = (opts && opts.target && $(opts.target)) || (dlg && dlg.open && $('#spDialogMsg')) || $('#spPaneMsg');      // the pane has its own line: an error of a dialog must not land behind it
  if (!el) return;
  const stale = text instanceof Error && text.status === 409 && /người khác sửa/.test(text.message) && reopen;
  if (stale) text = (opts && opts.stale) || 'Khoản này vừa được người khác sửa. Dữ liệu bạn nhập vẫn còn — chép phần cần giữ rồi mở bản mới.';
  else if (text instanceof Error) text = text.message;
  if (ok) uiMarkClean();
  el.classList.add('src-result');
  uiSetStatus(el, text, text ? (ok ? 'ok' : 'error') : '');
  if (ok) spKeepFocus(el);
  const undo = ok && opts && opts.undo;
  if (!stale && !undo) return;
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'btn btn-secondary btn-sm';
  if (undo) {
    // `undo.run` calls the inverse command and redraws (it may return the confirmation text); a lost lock offers `undo.reopen`.
    b.textContent = 'Hoàn tác';
    b.onclick = async () => {
      b.disabled = true;
      try { const r = await undo.run(); if (r === false) { b.disabled = false; return; } spMsg(typeof r === 'string' ? r : 'Đã hoàn tác', true, null, { target: opts.target }); }
      catch (err) { b.disabled = false; spMsg(err, false, undo.reopen, { target: opts.target, stale: 'Không hoàn tác được: khoản vừa được người khác sửa tiếp. Mở bản mới nhất để xem lại.' }); }
    };
  } else {
    b.textContent = 'Mở bản mới nhất';
    b.onclick = async () => { if (await uiMayLeave()) { b.disabled = true; try { await reopen(); } catch (err) { b.disabled = false; spMsg(err.message); } } };
  }
  el.append(undo ? ' · ' : ' ', b);
}
/* A redraw after a saved action removes the button that had the focus: put it on the pane's next step (else its title),
   never on <body>. */
function spKeepFocus(el) {
  const at = document.activeElement;
  if (at !== document.body && at?.isConnected) return;
  const box = el.closest('.sp-detail, #spDialog, .hm-detail, .table-card, .panel');
  const to = box && (box.querySelector('.btn-primary:not(:disabled)') || box.querySelector('[role="heading"]'));
  if (!to) return;
  if (!to.matches('button, a[href], input, select, textarea')) to.tabIndex = -1;
  to.focus({ preventScroll: true });
}
/* `text` of the delete confirmation + its undo goes above the list (selector `#spListMsg`): it outlives the closed detail and shows on an empty list. */
const spListNotice = (text, undo) => spMsg(text, true, null, { undo, target: '#spListMsg' });
const SP_MAX_BUTTONS = 4;
/* Head of every Finance detail pane / dialog (D16): ([primary] | state) [secondary…] [⋯ more]. A primary / secondary entry is { attr, label, cls, after? } (`after` = HTML next to the button, which then stays out of ⋯); `state` = plain text ("Chờ …" / "Đã xong — …", spHead) shown as a neutral tag when there is no primary;
   `more` = [{ attr, label, danger, title }] for rare / destructive commands (Xoá, Ngừng, Huỷ…); labels are fixed strings, not user data. */
const spBtn = (attr, label, cls = 'btn-secondary') => ({ attr, label, cls });
function spActionsHtml({ primary = '', state = '', secondary = [], more = [] }) {
  const b = (x) => `<button class="btn ${x.cls || 'btn-secondary'} btn-sm" type="button" ${x.attr}>${x.label}</button>${x.after || ''}`;
  // at most SP_MAX_BUTTONS buttons (⋯ included): the last plain buttons move into the ⋯ menu with the same attributes
  const item = (x) => !x.after && { attr: x.attr, label: x.label };
  let list = secondary.filter(Boolean), extra = [];
  const room = SP_MAX_BUTTONS - (primary ? 1 : 0);
  if (list.length + (more.some(Boolean) ? 1 : 0) > room) {
    const cut = list.slice(room - 1).map(item);
    if (cut.every(Boolean)) { extra = cut; list = list.slice(0, room - 1); }
  }
  return `<div class="sp-actions">${primary ? b(primary) : state ? uiTag(state) : ''}${list.map(b).join('')}${uiMoreMenu([...extra, ...more])}</div>`;
}
/* spCodePicker: pick an Opex / Capex / contract by typing a code or a name (combobox + listbox).
   options [{code, title, status, kind}]; the real value sits in a hidden input named `name` (comma-joined when multiple),
   the visible box carries data-field so uiFieldError lands on it. A well-formed typed code is accepted; other text raises a field error. */
const SP_CODE_RE = /^[A-Za-z]{2,4}-\d{4}-\d+$/;
const spCodeKind = (c) => ({ OPX: 'opex', CPX: 'capex' })[String(c || '').split('-')[0].toUpperCase()] || '';
const spCodeOptionHtml = (id, o, i, remote) => `<li role="option" id="${esc(id)}-o${i}" data-code="${esc(o.code)}" data-title="${esc(o.title)}" data-kind="${esc(o.kind || '')}" data-q="${esc(uiFold(`${o.code} ${o.title}`))}"${remote ? ' data-remote' : ''} aria-selected="false">
    <b>${esc(o.code)}</b> · ${esc(o.title)}${o.status ? ` · <span class="muted-sub">${esc(o.status)}</span>` : ''}</li>`;
function spCodeOptionsHtml(id, options) {
  return (options.map((o, i) => spCodeOptionHtml(id, o, i)).join('') || '<li class="muted-sub">Không có lựa chọn.</li>')
    + '<li class="cp-empty muted-sub" data-cp-empty hidden>Không tìm thấy</li><li class="cp-empty muted-sub" data-cp-status hidden></li>';
}
function spCodePicker({ id, name, field, label, options, multiple = false, value = [], span2 = false, required = false }) {
  const vals = [].concat(value || []).filter(Boolean);
  return `<div class="field cp-field${span2 ? ' sp-span2' : ''}"><span class="field-label" id="${esc(id)}-l">${esc(label)}</span>
    <div class="cp" data-cp${multiple ? ' data-multiple' : ''}>
      ${multiple ? '<div class="cp-chips" data-cp-chips></div>' : ''}
      <input type="text" class="cp-input" data-cp-input data-nodirty role="combobox" aria-expanded="false" aria-controls="${esc(id)}-lb" aria-autocomplete="list" aria-labelledby="${esc(id)}-l"${required ? ' required' : ''}
        autocomplete="off" placeholder="Gõ mã hoặc tên để tìm" data-field="${esc(field || name)}">
      <input type="hidden" id="${esc(id)}" name="${esc(name)}" value="${esc(vals.join(','))}">
      <ul class="cp-list" role="listbox" id="${esc(id)}-lb" aria-labelledby="${esc(id)}-l" ${multiple ? 'aria-multiselectable="true" ' : ''}hidden>${spCodeOptionsHtml(id, options)}</ul>
    </div></div>`;
}
const spCodeVals = (cp) => cp.querySelector('input[type=hidden]').value.split(',').filter(Boolean);
/* Draw the visible state (chips or the chosen label) from the hidden value; user = a human edit, so raise input + change + dirty. */
function spCodeSet(cp, codes, user) {
  const hid = cp.querySelector('input[type=hidden]'), box = cp.querySelector('[data-cp-input]');
  const li = (c) => Array.from(cp.querySelectorAll('[data-code]')).find(x => x.dataset.code === c);
  const multi = cp.hasAttribute('data-multiple');
  codes = multi ? Array.from(new Set(codes)) : codes.slice(0, 1);
  const before = hid.value;
  hid.value = codes.join(',');
  cp.querySelectorAll('[role=option]').forEach(x => x.setAttribute('aria-selected', String(codes.includes(x.dataset.code))));
  hid.dataset.kind = (li(codes[0]) || { dataset: {} }).dataset.kind || spCodeKind(codes[0]);
  if (multi) {
    const chips = cp.querySelector('[data-cp-chips]'); chips.textContent = '';
    codes.forEach(c => {
      const chip = document.createElement('span'); chip.className = 'cp-chip'; const o = li(c); chip.append(o ? `${c} · ${o.dataset.title}` : c);
      const x = document.createElement('button'); x.type = 'button'; x.className = 'cp-x'; x.dataset.cpDel = c; x.textContent = '×'; x.setAttribute('aria-label', `Bỏ ${c}`);
      chip.append(x); chips.append(chip);
    });
    box.value = '';
  } else {
    const o = li(codes[0]);
    box.value = codes.length ? (o ? `${codes[0]} · ${o.dataset.title}` : codes[0]) : '';
  }
  if (user && before !== hid.value) {
    hid.dispatchEvent(new Event('input', { bubbles: true }));
    hid.dispatchEvent(new Event('change', { bubbles: true }));
    uiMarkDirty(cp);                                   // our own events are untrusted: tell the dirty guard by hand
  }
}
const spCodeInit = (root) => root.querySelectorAll('[data-cp]').forEach(cp => spCodeSet(cp, spCodeVals(cp)));
/* Replace the options of a picker already in the page (a list that loads after render), then redraw its value. */
function spCodeFill(root, options) {
  const cp = root.querySelector('[data-cp]'); if (!cp) return;
  const box = cp.querySelector('[data-cp-input]'), typing = document.activeElement === box, keep = box.value;
  cp.querySelector('.cp-list').innerHTML = spCodeOptionsHtml(cp.querySelector('input[type=hidden]').id, options);
  spCodeSet(cp, spCodeVals(cp));
  if (typing) { box.value = keep; spCodeFilter(cp, box.dataset.q || ''); }       // keep what the user is typing
}
function spCodeFilter(cp, q) {
  const f = uiFold(q.trim()), opts = Array.from(cp.querySelectorAll('[role=option]'));
  opts.forEach(x => { x.hidden = !!f && !x.dataset.remote && !x.dataset.q.includes(f); });   // a server hit matched by the server: keep it
  const vis = opts.filter(x => !x.hidden), none = cp.querySelector('[data-cp-empty]');
  if (none) none.hidden = !!vis.length || !opts.length;
  return vis;
}
/* A list cut at the load ceiling (spCodeLists sets SP_CUT) is completed by the server: debounce, ask `q`, merge hits that are not in the list yet. */
const SP_CUT = { opex: false, capex: false }, SP_REMOTE_SIZE = 20;
function spCodeRemote(cp, q) {
  clearTimeout(cp._remoteTimer);
  const f = uiFold(q.trim()), status = cp.querySelector('[data-cp-status]');
  const kinds = Array.from(new Set(Array.from(cp.querySelectorAll('[role=option]')).map(x => x.dataset.kind))).filter(k => SP_CUT[k]);
  const drop = () => cp.querySelectorAll('[data-remote]').forEach(x => { if (x.getAttribute('aria-selected') === 'true') delete x.dataset.remote; else x.remove(); });
  const say = (t) => { if (status) { status.textContent = t; status.hidden = !t; } };
  const mine = cp._remoteSeq = (cp._remoteSeq || 0) + 1;
  if (!kinds.length) return;
  if (f.length < 2) { drop(); say(''); return; }
  say('Đang tìm…');
  cp._remoteTimer = setTimeout(async () => {
    try {
      const found = await Promise.all(kinds.map(async (k) => k === 'opex'
        ? (await api.spend.listOpex({ query: { q: q.trim(), status: 'all', size: SP_REMOTE_SIZE } })).items.map(x => ({ code: x.code, title: x.title, status: x.statusLabel, kind: 'opex' }))
        : (await api.spendCapex.listProjects({ query: { q: q.trim() } })).slice(0, SP_REMOTE_SIZE).map(x => ({ code: x.code, title: x.name, status: x.statusLabel, kind: 'capex' }))));
      if (mine !== cp._remoteSeq) return;                // a newer keystroke owns the list
      drop(); say('');
      const have = new Set(Array.from(cp.querySelectorAll('[data-code]')).map(x => x.dataset.code));
      const id = cp.querySelector('input[type=hidden]').id, all = cp.querySelectorAll('[role=option]').length;
      const fresh = found.flat().filter(o => !have.has(o.code));
      cp.querySelector('[data-cp-empty]').insertAdjacentHTML('beforebegin', fresh.map((o, i) => spCodeOptionHtml(id, o, all + i, true)).join(''));
      spCodeFilter(cp, cp.querySelector('[data-cp-input]').dataset.q || '');
    } catch (err) { if (mine === cp._remoteSeq) say('Không tìm được trên máy chủ.'); }
  }, 250);
}
function spCodeOpen(cp, open) {
  const box = cp.querySelector('[data-cp-input]');
  cp.querySelector('.cp-list').hidden = !open;
  box.setAttribute('aria-expanded', String(open));
  if (!open) { box.removeAttribute('aria-activedescendant'); cp.querySelectorAll('.is-active').forEach(x => x.classList.remove('is-active')); }
}
function spCodeMove(cp, dir) {
  const box = cp.querySelector('[data-cp-input]'), vis = spCodeFilter(cp, box.dataset.q || '');
  if (!vis.length) return;
  const cur = vis.findIndex(x => x.classList.contains('is-active'));
  vis.forEach(x => x.classList.remove('is-active'));
  const n = vis[cur < 0 ? (dir > 0 ? 0 : vis.length - 1) : (cur + dir + vis.length) % vis.length];
  n.classList.add('is-active'); n.scrollIntoView({ block: 'nearest' });
  box.setAttribute('aria-activedescendant', n.id);
}
function spCodeClearBad(box) {
  delete box.dataset.bad; box.setCustomValidity(''); uiFieldCheck(box);
}
/* Choose from the list; in a multi picker a chosen code is toggled off. */
function spCodePick(cp, code) {
  const multi = cp.hasAttribute('data-multiple'), cur = spCodeVals(cp), box = cp.querySelector('[data-cp-input]');
  cp.querySelectorAll('[data-remote]').forEach(x => { if (x.dataset.code === code) delete x.dataset.remote; });   // a chosen hit stays in the list
  spCodeSet(cp, multi ? (cur.includes(code) ? cur.filter(c => c !== code) : [...cur, code]) : [code], true);
  box.dataset.q = ''; delete box.dataset.typed; spCodeClearBad(box);
  spCodeFilter(cp, ''); spCodeOpen(cp, multi);
}
/* Leaving the box never loses what was typed: a list item or a well-formed code (OPX-2026-12) is accepted as is
   (the server judges it), anything else stays in the box with a field error. */
function spCodeCommit(cp) {
  const box = cp.querySelector('[data-cp-input]'), multi = cp.hasAttribute('data-multiple');
  if (box.dataset.typed) {
    const toks = (multi ? box.value.split(/[,;\s]+/) : [box.value.trim()]).filter(Boolean), hits = [], bad = [];
    const opts = Array.from(cp.querySelectorAll('[data-code]'));
    toks.forEach(t => {
      const o = opts.find(x => x.dataset.code.toLowerCase() === t.toLowerCase());
      if (o) hits.push(o.dataset.code); else if (SP_CODE_RE.test(t)) hits.push(t.toUpperCase()); else bad.push(t);
    });
    delete box.dataset.typed; box.dataset.q = '';
    if (!bad.length) { spCodeSet(cp, multi ? [...spCodeVals(cp), ...hits] : hits, true); spCodeClearBad(box); }
    else {
      if (multi) spCodeSet(cp, [...spCodeVals(cp), ...hits], true);
      box.value = bad.join(', ');
      box.dataset.bad = '1'; box.setCustomValidity('Chọn một mục trong danh sách hoặc gõ đúng mã'); uiFieldCheck(box);
    }
  } else if (!box.dataset.bad) spCodeSet(cp, spCodeVals(cp));       // redraw the label of the real value
  spCodeOpen(cp, false);
}
document.addEventListener('input', (e) => {
  const box = e.target.closest && e.target.closest('[data-cp-input]'); if (!box) return;
  const cp = box.closest('[data-cp]');
  box.dataset.q = box.value; box.dataset.typed = '1'; delete box.dataset.bad; box.setCustomValidity('');
  spCodeFilter(cp, box.value); spCodeOpen(cp, true); spCodeRemote(cp, box.value);
}, true);                                              // capture: lift our message before the form's own re-check runs
document.addEventListener('focusin', (e) => {
  const box = e.target.closest && e.target.closest('[data-cp-input]'); if (!box) return;
  box.dataset.q = '';                                  // no auto-open: a focus from code (field error) must not cover the message
  if (!box.dataset.bad && !box.closest('[data-cp]').hasAttribute('data-multiple')) box.select();
});
document.addEventListener('focusout', (e) => {
  const cp = e.target.closest && e.target.closest('[data-cp]'); if (!cp || cp.contains(e.relatedTarget)) return;
  spCodeCommit(cp);
});
document.addEventListener('keydown', (e) => {
  const box = e.target.closest && e.target.closest('[data-cp-input]'); if (!box) return;
  const cp = box.closest('[data-cp]'), open = !cp.querySelector('.cp-list').hidden;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!open) { spCodeFilter(cp, box.dataset.q || ''); spCodeOpen(cp, true); }
    spCodeMove(cp, e.key === 'ArrowDown' ? 1 : -1);
  } else if (e.key === 'Enter') {
    e.preventDefault();
    const act = cp.querySelector('.is-active:not([hidden])'), vis = spCodeFilter(cp, box.dataset.q || '');
    if (act) spCodePick(cp, act.dataset.code);
    else if (vis.length === 1 && box.value.trim() && box.dataset.typed) spCodePick(cp, vis[0].dataset.code);
    else spCodeCommit(cp);
  } else if (e.key === 'Tab') {
    const act = open && cp.querySelector('.is-active:not([hidden])');
    if (act) spCodePick(cp, act.dataset.code);         // focus moves on; the highlighted item is the choice
  } else if (e.key === 'Escape' && open) { e.preventDefault(); e.stopPropagation(); spCodeOpen(cp, false); }
  else if (e.key === 'Backspace' && !box.value && cp.hasAttribute('data-multiple') && spCodeVals(cp).length) spCodeSet(cp, spCodeVals(cp).slice(0, -1), true);
}, true);
document.addEventListener('mousedown', (e) => { if (e.target.closest && e.target.closest('.cp-list')) e.preventDefault(); });   // keep focus in the box
document.addEventListener('click', (e) => {
  const o = e.target.closest && e.target.closest('.cp-list [data-code]');
  if (o) return spCodePick(o.closest('[data-cp]'), o.dataset.code);
  const x = e.target.closest && e.target.closest('[data-cp-del]');
  if (x) { const cp = x.closest('[data-cp]'); spCodeSet(cp, spCodeVals(cp).filter(c => c !== x.dataset.cpDel), true); return; }
  const box = e.target.closest && e.target.closest('[data-cp-input]');
  if (box) { const cp = box.closest('[data-cp]'); spCodeFilter(cp, box.dataset.q || ''); spCodeOpen(cp, true); }
});
/* Opex / Capex lists for the pickers (only the kinds asked for); a failed load leaves them empty: the box still takes a typed code. */
async function spCodeLists(kinds = ['opex', 'capex']) {
  const out = { opex: [], capex: [] };
  try {
    const [o, c] = await Promise.all([
      kinds.includes('opex') ? api.spend.listOpex({ query: { status: 'all', size: 200 } }) : { items: [] },
      kinds.includes('capex') ? api.spendCapex.listProjects() : [],
    ]);
    SP_CUT.opex = o.total > o.items.length; SP_CUT.capex = c.length >= 500;   // 500 = the capex list ceiling (routers/spend_capex.py)
    out.opex = o.items.map(x => ({ code: x.code, title: x.title, status: x.statusLabel, kind: 'opex' }));
    out.capex = c.map(x => ({ code: x.code, title: x.name, status: x.statusLabel, kind: 'capex' }));
  } catch (err) { /* empty lists */ }
  return out;
}

/* Close the Finance dialog when it is open (a pane or another page takes over). */
function spCloseDialog() { const d = $('#spDialog'); if (d && d.open) d.close(); }
function spOnce(selector, handler) {
  const el = $(selector);
  if (el) el.onclick = async (e) => {
    e.preventDefault();
    // a form button (data-validate) stops on a bad field / mistyped date before any request; a typed-wrong date reads as '' in the carrier
    const scope = el.closest('dialog, form, section, .panel, [data-guard]');      // [data-guard]: one block of a page with several saves
    if (el.hasAttribute('data-validate') && !uiFormValid(scope)) return;
    el.disabled = true; try { await handler(e); } finally { el.disabled = false; }
  };
}

/* ---------- Detail ---------- */
async function spOpenDetail(code, focus) {
  const stale = spOpenToken();
  let it;
  try {
    await spLoadMeta();
    it = await api.spend.getOpex(code);
  } catch (err) { if (!stale()) spOpenFailed('#spDetail', err); return; }
  if (stale()) return;
  spRecent('opex', it.code, it.title);
  spState.current = it;
  const dl = (label, value) => `<div class="sp-dl-item"><dt>${label}</dt><dd>${value}</dd></div>`;
  const link = (c) => c ? spRefLink(c) : '—';
  const editable = !['renewed', 'stopped'].includes(it.status);
  const assets = it.assets.length ? `<div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Serial</th><th>Mô tả</th><th>Host vCenter</th></tr></thead><tbody>
      ${it.assets.map(a => `<tr><td>${esc(a.serial)}</td><td class="wrap">${esc(a.description || '')}</td><td>${a.hostName ? `${esc(a.hostName)}<span class="muted-sub">${esc(a.vcenterKey || '')}</span>` : '—'}</td></tr>`).join('')}
    </tbody></table></div>` : '<p class="muted-sub">Chưa gắn thiết bị.</p>';
  const filesHtml = `<ul class="sp-files">${it.attachments.map(f => `<li>
      <a href="${esc(api.spend.downloadFile.url(f.id))}" download>${esc(f.name)}</a>
      <span class="muted-sub">${fmtInt(f.sizeBytes / 1024)} KB · ${esc(f.uploadedBy)} · ${esc(spTime(f.uploadedAt))}</span>
      ${spCan('editor') ? `<button class="btn btn-ghost btn-sm btn-danger" type="button" data-sp-detach="${esc(f.id)}">Xoá</button>` : ''}</li>`).join('') || '<li class="muted-sub">Chưa có file.</li>'}</ul>
    ${spCan('editor') ? `<div data-nodirty>${uiDropzone('spAttach', 'Thêm file đính kèm', 'PDF, .docx hoặc .xlsx', '.pdf,.docx,.xlsx')}</div>` : ''}`;
  // planned: confirming is the step (the approver's primary); the wizard step it hides stays reachable below
  const cmd = it.status === 'planned' ? { label: 'Xác nhận', role: 'approver' } : null;
  const nx = spNext(it.workflow), headNx = cmd ? null : nx, head = spWfHead(it.workflow, cmd);
  const canMute = spCan('editor') && it.status === 'active' && (!it.muted || it.muted.by);
  const body = `
    ${spFlowHtml(it.workflow)}
    ${it.muted ? uiNote(agMutedText(it.muted, it.endDate)) : ''}
    ${it.status === 'active' && !it.notStarted ? `<div class="sp-detail-head">${spPill(it.tone, `${it.displayLabel} · ${it.daysLeft < 0 ? `quá ${-it.daysLeft} ngày` : it.daysLeft === 0 ? 'hôm nay' : `còn ${it.daysLeft} ngày`}`)}</div>`
      : !it.notStarted && (head.done || it.workflow && it.workflow.terminal) ? '' : `<div class="sp-detail-head">${spStatus(it.notStarted && it.tone === 'ok' ? 'na' : it.tone, it.displayLabel)}</div>`}
    <dl class="sp-dl">
      ${dl('Loại chi phí', esc(it.categoryName || '—'))}
      ${dl('Nhà cung cấp', esc(it.vendorName || '—'))}
      ${dl('Hiệu lực', `${spDate(it.startDate)} – ${spDate(it.endDate)}`)}
      ${dl('Chu kỳ / FY', `${esc(it.billingCycleLabel)} · FY ${esc(it.fiscalYear)}`)}
      ${dl('Trước VAT', spMoney(it.amountNet))}
      ${dl('Sau VAT', `<b>${spMoney(it.amountGross)}</b> <span class="muted-sub">${(it.periods || []).length ? `${it.periods.length} kỳ VAT` : `VAT ${esc(it.vatPct)}\u00a0%`}</span>`)}
      ${dl('Hợp đồng', it.contracts.length ? it.contracts.map(c => spRefLink(c.code)).join(' ')
        : it.contractRef ? `${esc(it.contractRef)} ${uiTag('Dữ liệu cũ')}` : '<span class="muted-sub">Chưa có hợp đồng</span>')}
      ${it.poRef ? dl('PO', esc(it.poRef)) : ''}
      ${dl('Trung tâm chi phí', esc(it.costCenterName || '—'))}
      ${dl('Người phụ trách', `${esc(it.ownerName)}${it.ownerEmail ? `<span class="muted-sub">${esc(it.ownerEmail)}</span>` : ''}`)}
      ${dl('Nguồn gốc', `${esc(it.originLabel)}${it.renewedFromCode ? ` từ ${link(it.renewedFromCode)}` : ''}${it.capexProjectCode ? ` — dự án ${spRefLink(it.capexProjectCode)}` : ''}${it.managedByCapex ? '<span class="muted-sub">Tự cập nhật theo Capex cho tới khi được xác nhận hoặc sửa tay</span>' : ''}`)}
      ${it.renewedToCode ? dl('Đã gia hạn sang', link(it.renewedToCode)) : ''}
      ${it.stopReason ? dl('Lý do ngừng', esc(it.stopReason)) : ''}
      ${it.confirmedBy ? dl('Xác nhận', `${esc(it.confirmedBy)} · ${esc(spTime(it.confirmedAt))}`) : ''}
      ${dl('Cập nhật', `${esc(it.updatedBy || it.createdBy)} · ${esc(spTime(it.updatedAt || it.createdAt))}`)}
    </dl>
    ${it.description ? `<p class="sp-desc">${esc(it.description)}</p>` : ''}
    ${spExecHtml(it.execution, it.contracts, spCan('editor') && !(headNx && /^pp-(new|open)$/.test(headNx.action)) ? '<button class="btn btn-ghost btn-sm" type="button" data-pp-new-for="1"><i data-lucide="file-text"></i>Soạn tờ trình</button>' : '')}
    ${spRefsHtml(it.refs)}
    ${spLegacyHtml(it)}
    ${dbLinkedBlock('opex', it.id)}
    ${spCan('editor') ? '<div class="sp-inline"><button class="btn btn-ghost btn-sm" type="button" data-sp-upload-docs="1"><i data-lucide="upload"></i>Tải hồ sơ cho mục này</button></div>' : ''}
    ${(it.periods || []).length ? `<h3 class="sp-h">Kỳ VAT</h3>${spPeriodsTable(it.periods)}${it.periodsMismatch ? uiNote('Tổng khoản khác tổng các kỳ — mở Sửa và lưu lại để tính lại.', 'warn') : ''}` : ''}
    <h3 class="sp-h">Thiết bị liên quan</h3>${assets}
    <h3 class="sp-h">File đính kèm</h3>${filesHtml}
    <details class="sp-history" id="spHistory"><summary>Lịch sử thay đổi</summary><div class="muted-sub">Đang tải…</div></details>`;
  const renewIsStep = nx && nx.action === 'renew';
  const actions = spActionsHtml({
    primary: head.primary ? spBtn(cmd ? 'id="spConfirm"' : renewIsStep ? 'id="spRenew"' : 'id="spNext"', head.primary, 'btn-primary') : '',
    state: head.state,
    secondary: [
      cmd && nx && !/^pp-(new|open)$/.test(nx.action) ? spBtn('id="spNext"', esc(nx.label)) : '',
      spCan('editor') && it.status === 'active' && !renewIsStep ? spBtn('id="spRenew"', 'Gia hạn') : '',
      spCan('approver') && it.status === 'stopped' ? spBtn('id="spReactivate"', 'Kích hoạt lại') : '',
      spCan('editor') && editable ? spBtn('id="spEdit"', 'Sửa') : '',
      spBtn('id="spWorkspace"', 'Mở hồ sơ khoản chi'),
    ],
    more: [
      spCan('editor') && ['planned', 'active'].includes(it.status) && { attr: 'id="spStop"', label: 'Ngừng' },
      canMute && { attr: 'id="spMute"', label: it.muted ? 'Nhắc lại' : 'Bỏ qua nhắc' },
      spCan('editor') && { attr: 'id="spClone"', label: 'Nhân bản' },
      spCan('admin') && { attr: 'id="spDelete"', label: 'Xoá', danger: true },
    ] });
  // beside the list (wide screens) the dialog of another object is closed first; its stale copy is cleared by uiPaneOrDialog
  if ($('#spDetail') && uiWide()) spCloseDialog();
  spState.selected = it.code;
  spUrlRecord('opex', it.code);
  const body$ = uiPaneOrDialog('#spDetail', esc(it.title), it.code, body, actions, undefined, 'code');
  uiListSelect('#spList', 'spCode', it.code, focus);
  dbHydrate(body$);
  body$.onclick = async (e) => {
    if (spHandleRef(e)) return;
    if (e.target.closest('[data-lg-add]')) { $('#lgRows').insertAdjacentHTML('beforeend', spLegacyRow()); return refreshIcons(); }
    const lgDel = e.target.closest('[data-lg-del]');
    if (lgDel) { if ($$('#lgRows .sp-legacy-row').length > 1) lgDel.closest('.sp-legacy-row').remove(); return; }
    if (e.target.closest('[data-lg-save]')) return spLegacySave(it, body$);
    if (e.target.closest('[data-lg-proposal]') && typeof ppOpenImport === 'function') return ppOpenImport({ opexCodes: [it.code], subject: it.title });
    if (e.target.closest('[data-sp-upload-docs]')) return dbOpenUpload({ link: { opexId: it.id, label: `${it.code} — ${it.title}` } });
    if (e.target.closest('[data-pp-new-for]') && typeof ppOpenCreate === 'function') return ppOpenCreate({ opexCodes: [it.code], subject: it.title });
    if (e.target.closest('[data-ct-new-for]')) return ctOpenCreate({ kind: 'opex', code: it.code, title: `Hợp đồng ${it.title}` });
    const del = e.target.closest('[data-sp-detach]');
    if (del && await uiConfirm('Xoá file đính kèm này?', { okLabel: 'Xoá file' })) {
      try { await api.spend.deleteAttachment(it.code, del.dataset.spDetach); spOpenDetail(it.code); }
      catch (err) { spMsg(err.message); }
    }
  };
  const fileInput = $('#spAttach');
  const upload = async () => {
    const file = fileInput.files[0];
    if (!file) return;
    const fd = new FormData(); fd.append('file', file);
    spMsg('Đang tải lên…', true);
    try { await api.spend.uploadAttachment(it.code, { body: fd }); spOpenDetail(it.code); }
    catch (err) { spMsg(''); uiDropzoneFail(fileInput, err.message, upload); }     // the file stays chosen
  };
  if (fileInput) fileInput.onchange = upload;
  $('#spHistory').addEventListener('toggle', async (e) => {
    if (!e.target.open || e.target.dataset.loaded) return;
    e.target.dataset.loaded = '1';
    try {
      const h = await api.spend.opexHistory(it.code);
      e.target.querySelector('div').outerHTML = `<ul class="sp-history-list">${h.map(r => `<li><b>${esc(spActionLabel(r.action))}</b> · ${esc(r.username)} · ${esc(spTime(r.at))}${spChanges(r.detail)}</li>`).join('') || '<li>Chưa có thay đổi.</li>'}</ul>`;
    } catch (err) { e.target.querySelector('div').textContent = err.message; }
  });
  const command = (fn, done) => async () => {
    try { await fn(it.code, { body: {} }); await spRefresh({ open: it.code }); spMsg(`${done} ${it.code}`, true); }
    catch (err) { spMsg(err.message); }
  };
  spOnce('#spConfirm', command(api.spend.confirmOpex, 'Đã xác nhận'));
  spOnce('#spReactivate', command(api.spend.reactivateOpex, 'Đã kích hoạt lại'));
  spOnce('#spStop', async () => spOpenStop(it));
  spOnce('#spEdit', async () => spOpenForm(it));
  spOnce('#spMute', async () => {
    const on = !it.muted;
    const reason = on ? await agAskReason(it.code) : '';
    if (reason === null) return;
    try { await api.home.muteRenewal({ body: { source: 'opex', ref: String(it.id), muted: on, reason: reason || undefined } }); await spOpenDetail(it.code); spMsg(`${on ? 'Đã bỏ qua nhắc' : 'Đã bật nhắc lại'} ${it.code}`, true); }
    catch (err) { spMsg(err.message); }
  });
  spOnce('#spClone', async () => spOpenForm(null, spCloneOf(it, spState.meta), it));
  spOnce('#spRenew', async () => spOpenRenew(it));
  spOnce('#spWorkspace', async () => spOpenWorkspace('opex', it.code));
  spOnce('#spNext', async () => spRunNext(nx, 'opex', it.code, it.title));
  spOnce('#spDelete', async () => {
    const limits = it.origin !== 'capex' && ['planned', 'active'].includes(it.status)
      ? 'Sau khi xoá có nút Hoàn tác: tạo lại khoản với mã mới, không khôi phục file đính kèm.' : 'Không hoàn tác được.';
    if (!await uiConfirm(`Xoá vĩnh viễn ${it.code} “${it.title}”? ${limits} Thao tác được ghi nhật ký. Nếu chỉ không dùng nữa, hãy chọn “Ngừng”.`, { okLabel: 'Xoá vĩnh viễn' })) return;
    try { await api.spend.deleteOpex(it.code); }
    catch (err) { spMsg(err.message); return; }
    const dlg = $('#spDialog');
    if (dlg.open) dlg.close();
    await spRefresh();
    // D20: re-create from the copy held here; new code, no files, no renewal link. Only a plain manual line in planned / active
    // comes back as it was: a Capex-generated or stopped / renewed line would return in a different state.
    if (it.origin === 'capex' || !['planned', 'active'].includes(it.status)) { spListNotice(`Đã xoá ${it.code}`); return; }
    const note = ['Nhắc hạn có thể được gửi lại.', it.renewedFromCode && 'Liên kết gia hạn không được đặt lại.'].filter(Boolean).join(' ');
    let created = null;     // set once the new line exists: a failed redraw must not allow a second create
    const run = async () => {
      if (!created) created = await api.spend.createOpex({ body: spOpexBody(it, true) });
      try { await spRefresh({ open: created.code }); } catch (err) { /* created; the list refreshes on the next action */ }
      return `Đã tạo lại thành ${created.code}. File đính kèm không khôi phục. ${note}`;
    };
    spListNotice(`Đã xoá ${it.code}`, { run });
  });
}

const SP_ACTIONS = { create: 'Tạo', update: 'Sửa', renew: 'Gia hạn', stop: 'Ngừng', confirm: 'Xác nhận', reactivate: 'Kích hoạt lại',
  attach: 'Thêm file', detach: 'Xoá file', delete: 'Xoá' };
function spActionLabel(a) { return SP_ACTIONS[String(a).split('.').pop()] || a; }
function spChanges(detail) {
  try {
    const d = JSON.parse(detail || '{}');
    if (d.changes && Object.keys(d.changes).length) {
      return `<span class="muted-sub bk-wrap">${Object.entries(d.changes).map(([k, [a, b]]) => `${esc(k)}: ${esc(a)} → ${esc(b)}`).join(' · ')}</span>`;
    }
    if (d.newCode) return `<span class="muted-sub">→ ${esc(d.newCode)}</span>`;
    if (d.file) return `<span class="muted-sub">${esc(d.file)}</span>`;
    if (d.reason) return `<span class="muted-sub">${esc(d.reason)}</span>`;
  } catch (err) { /* ignore */ }
  return '';
}

/* A typed name that is no vendor yet: say it will be created, and name the close ones (accents and "Công ty TNHH" ignored). */
const SP_NAME_FILLER = new Set(['cong', 'ty', 'cty', 'tnhh', 'cp', 'co', 'phan', 'ltd', 'company', 'viet', 'nam']);
const spNameKey = (s) => uiFold(s).replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();
function spVendorNote(typed, vendors) {
  const t = spNameKey(typed);
  if (!t) return '';
  const names = (v) => [v.name, v.shortName, ...(v.aliases || [])].filter(Boolean).map(spNameKey);
  if (vendors.some(v => names(v).includes(t))) return '';
  const words = t.split(' ').filter(w => w.length > 1 && !SP_NAME_FILLER.has(w));
  const near = vendors.filter(v => names(v).some(n => words.some(w => n.split(' ').includes(w)))).slice(0, 3);
  return `Sẽ tạo nhà cung cấp mới “${typed.trim()}”.${near.length ? ` Gần giống: ${near.map(v => v.name).join('; ')}.` : ''}`;
}
document.addEventListener('input', (e) => {
  const t = /** @type {HTMLInputElement} */ (e.target);
  if (!t.matches?.('input[list="spVendorList"]')) return;
  let help = t.parentElement.querySelector('.sp-vendor-note');
  if (!help) { help = Object.assign(document.createElement('span'), { className: 'field-help sp-vendor-note' }); help.setAttribute('role', 'status'); t.after(help); }
  help.textContent = spVendorNote(t.value, spState.meta?.vendors || []);
});

/* ---------- Create / edit ---------- */
async function spLoadHosts() {
  if (spState.hosts) return spState.hosts;
  try { spState.hosts = await api.spend.knownHosts(); } catch (err) { spState.hosts = []; }
  return spState.hosts;
}

function spAssetRow(a = {}) {
  return `<div class="sp-asset-row">
    <input type="text" data-a="serial" placeholder="Serial *" maxlength="128" value="${esc(a.serial || '')}" aria-label="Serial">
    <input type="text" data-a="description" placeholder="Mô tả (model, vị trí…)" maxlength="255" value="${esc(a.description || '')}" aria-label="Mô tả thiết bị">
    <input type="text" data-a="hostName" list="spHostList" placeholder="Host vCenter (tuỳ chọn)" maxlength="255" value="${esc(a.hostName || '')}" aria-label="Host vCenter">
    <button class="btn btn-ghost btn-sm" type="button" data-sp-asset-del aria-label="Bỏ thiết bị"><i data-lucide="x"></i></button></div>`;
}

/* VAT periods (NS-2): read-only table of the detail, editable rows of the form, payload shape of the API. */
const spPeriodBody = (p) => ({ startDate: p.startDate, endDate: p.endDate, amountNet: Number(p.amountNet), vatPct: Number(p.vatPct), amountVat: Number(p.amountVat) });
function spPeriodsTable(ps) {
  const sum = (k) => ps.reduce((a, p) => a + Number(p[k]), 0);
  return `<div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Kỳ</th><th>FY</th><th class="num">Trước VAT</th><th class="num">VAT</th><th class="num">Sau VAT</th></tr></thead><tbody>
    ${ps.map(p => `<tr><td>${spDate(p.startDate)} – ${spDate(p.endDate)}</td><td>${esc(p.fiscalYear ?? '')}</td><td class="num">${spMoney(p.amountNet)}</td>
      <td class="num">${spMoney(p.amountVat)}<span class="muted-sub">${uiNumber(p.vatPct, 2)}\u00a0%</span></td><td class="num">${spMoney(p.amountGross ?? p.amountNet + p.amountVat)}</td></tr>`).join('')}
    <tr><th>Tổng</th><td></td><td class="num"><b>${spMoney(sum('amountNet'))}</b></td><td class="num"><b>${spMoney(sum('amountVat'))}</b></td><td class="num"><b>${spMoney(sum('amountNet') + sum('amountVat'))}</b></td></tr>
  </tbody></table></div>`;
}
function spPeriodsEditor(ps) {
  return `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack sp-period-table"><colgroup><col><col><col><col class="sp-period-pct"><col></colgroup><thead><tr><th>Từ ngày</th><th>Đến ngày</th><th>Trước VAT (đ)</th><th>VAT (%)</th><th>Tiền VAT (đ)</th></tr></thead><tbody>
    ${ps.map((p, i) => `<tr data-pi="${i}">
      <td data-label="Từ ngày"><input data-date data-pk="startDate" value="${esc(p.startDate)}" aria-label="Kỳ ${i + 1}: từ ngày"></td>
      <td data-label="Đến ngày"><input data-date data-pk="endDate" value="${esc(p.endDate)}" aria-label="Kỳ ${i + 1}: đến ngày"></td>
      <td data-label="Trước VAT (đ)"><input type="number" data-money data-pk="amountNet" min="0" step="1" value="${esc(p.amountNet)}" aria-label="Kỳ ${i + 1}: trước VAT"></td>
      <td data-label="VAT (%)"><input type="number" data-pk="vatPct" min="0" max="100" step="0.01" value="${esc(p.vatPct)}" aria-label="Kỳ ${i + 1}: thuế suất"></td>
      <td data-label="Tiền VAT (đ)"><input type="number" data-money data-pk="amountVat" min="0" step="1" value="${esc(p.amountVat)}" aria-label="Kỳ ${i + 1}: tiền VAT"></td></tr>`).join('')}
  </tbody></table></div>`;
}

/* The payload spOpenForm sends, rebuilt from a loaded record: edit undo (PUT, no contractRef once a contract is attached) and
   delete undo (POST, creating = true: no code / files / links, status limited to what create accepts). */
function spOpexBody(it, creating) {
  const b = { categoryId: it.categoryId, vendorName: it.vendorName, title: it.title, description: it.description || '',
    startDate: it.startDate, endDate: it.endDate, billingCycle: it.billingCycle, fiscalYear: it.fiscalYear, amountNet: it.amountNet,
    vatPct: Number(it.vatPct), amountGross: it.amountGross, poRef: it.poRef || '', ownerName: it.ownerName, ownerEmail: it.ownerEmail || '',
    assets: (it.assets || []).map(a => ({ serial: a.serial, description: a.description || '', hostName: a.hostName || '', vcenterKey: a.vcenterKey || undefined })) };
  if (it.costCenterId) b.costCenterId = it.costCenterId;
  if (it.periods) b.periods = it.periods.map(spPeriodBody);     // [] on a loaded detail: undo removes periods added since
  if (creating) { b.contractRef = it.contractRef || ''; b.status = it.status === 'planned' ? 'planned' : 'active'; }
  else if (!(it.contracts || []).length) b.contractRef = it.contractRef || '';
  return b;
}

/* A clone never points at a category / cost center that is no longer in use. */
function spActiveId(list, id) {
  return list.some(x => x.id === id && x.active) ? id : null;
}

/* Prefill of "Nhân bản": a new planned line. Dates, fiscal year, VAT periods, gross, references, devices, contracts and files stay behind. */
function spCloneOf(it, meta) {
  const periods = it.periods || [];
  return { categoryId: spActiveId(meta.categories, it.categoryId), title: uiCloneName(it.title, 255), description: it.description || '',
    vendorName: it.vendorName || '', billingCycle: it.billingCycle,
    amountNet: periods.length ? periods.reduce((a, p) => a + Number(p.amountNet), 0) : it.amountNet,
    vatPct: Number(periods.length ? periods[periods.length - 1].vatPct : it.vatPct),
    costCenterId: spActiveId(meta.costCenters, it.costCenterId), ownerName: it.ownerName || '', ownerEmail: it.ownerEmail || '', status: 'planned' };
}

async function spOpenForm(it, prefill, from) {
  const m = spState.meta, v = it || prefill || { billingCycle: 'yearly', vatPct: 10, status: 'active', assets: [] };
  const hosts = await spLoadHosts();
  const cats = m.categories.filter(c => c.active || c.id === v.categoryId);
  const body = `<form id="spForm" class="sp-form" novalidate>
    ${from ? `<p class="insight-box">Đã chép loại chi phí, nội dung, mô tả, nhà cung cấp, chu kỳ, số tiền trước VAT, VAT, trung tâm chi phí và người phụ trách của <b>${esc(from.code)}</b>. Không chép ngày, năm tài chính, kỳ VAT, số hợp đồng ngoài, PO, thiết bị, hợp đồng và file. Cùng hợp đồng, kỳ tiếp theo thì dùng Gia hạn.${(from.periods || []).length ? ' Khoản gốc có nhiều kỳ VAT: số tiền là tổng các kỳ, VAT lấy của kỳ cuối — tách kỳ lại nếu cần.' : ''}</p>` : ''}
    <div class="src-grid">
      <label class="field"><span>Loại chi phí</span><select name="categoryId" required>${uiOption('', '— Chọn —', v.categoryId || '')}${cats.map(c => uiOption(c.id, c.name, v.categoryId)).join('')}</select></label>
      <label class="field"><span id="spVendorLbl">Nhà cung cấp</span><input name="vendorName" list="spVendorList" maxlength="255" value="${esc(v.vendorName || '')}" placeholder="Gõ tên — tên mới sẽ được thêm"></label>
      <label class="field sp-span2"><span>Nội dung dịch vụ</span><input name="title" required maxlength="255" value="${esc(v.title || '')}" placeholder="Vd: Gia hạn bảo hành 4 máy chủ Dell R750 cụm PROD"></label>
      <label class="field"><span>Ngày bắt đầu</span><input data-date name="startDate" required value="${esc(v.startDate || '')}"></label>
      <label class="field"><span>Ngày kết thúc</span><input data-date name="endDate" required value="${esc(v.endDate || '')}"></label>
      <label class="field"><span>Chu kỳ</span><select name="billingCycle">${SP_CYCLES.map(([a, b]) => uiOption(a, b, v.billingCycle)).join('')}</select></label>
      <label class="field"><span>Năm tài chính</span><input type="number" name="fiscalYear" min="2000" max="2100" value="${esc(v.fiscalYear || '')}" placeholder="Tự tính từ ngày bắt đầu"></label>
      <label class="field"><span>Số tiền trước VAT (đ)</span><input type="number" data-money name="amountNet" min="0" step="1" required value="${esc(v.amountNet ?? '')}"></label>
      <label class="field"><span>VAT (%)</span><input type="number" name="vatPct" min="0" max="100" step="0.01" value="${esc(v.vatPct ?? 10)}"></label>
      <label class="field"><span>Số tiền sau VAT (đ)</span><input type="number" data-money name="amountGross" min="0" step="1" value="${it ? esc(v.amountGross) : ''}" placeholder="Tự tính"></label>
      <label class="field"><span>Trung tâm chi phí</span><select name="costCenterId">${uiOption('', '—', v.costCenterId || '')}${m.costCenters.filter(c => c.active || c.id === v.costCenterId).map(c => uiOption(c.id, `${c.code} — ${c.name}`, v.costCenterId)).join('')}</select></label>
      ${(v.contracts || []).length ? '' : `<label class="field"><span data-tip="Số hợp đồng ghi tay khi hợp đồng chưa được tạo trong hệ thống.">Số hợp đồng ngoài</span><input name="contractRef" maxlength="64" value="${esc(v.contractRef || '')}"></label>`}
      <label class="field"><span data-tip="PO (Purchase Order) là đơn đặt hàng gửi nhà cung cấp; dùng mã này để đối chiếu hoá đơn.">Mã PO</span><input name="poRef" maxlength="64" value="${esc(v.poRef || '')}"></label>
      <label class="field"><span>Người phụ trách</span><input name="ownerName" required maxlength="128" value="${esc(v.ownerName || '')}"></label>
      <label class="field"><span>Email người phụ trách</span><input type="email" name="ownerEmail" maxlength="255" value="${esc(v.ownerEmail || '')}" placeholder="Nhận email nhắc nếu kênh email bật tuỳ chọn này"></label>
      ${it ? '' : `<label class="field"><span>Trạng thái</span><select name="status">${uiOption('active', 'Đang hiệu lực', v.status)}${uiOption('planned', 'Dự kiến (kế hoạch)', v.status)}</select></label>`}
      <label class="field sp-span2"><span>Mô tả</span><textarea name="description" rows="2" maxlength="5000">${esc(v.description || '')}</textarea></label>
    </div>
    <h3 class="sp-h">Kỳ VAT</h3>
    <p class="panel-sub">Thuế suất đổi giữa kỳ hoặc khoản vắt qua năm tài chính: tách kỳ rồi sửa theo số trên báo giá. Có kỳ thì tổng khoản = tổng các kỳ.</p>
    <div id="spPeriods"></div>
    <div class="sim-actions"><button class="btn btn-ghost btn-sm" type="button" id="spPeriodSplit"><i data-lucide="scissors"></i>Tách theo năm tài chính / thuế suất</button>
      <button class="btn btn-ghost btn-sm" type="button" id="spPeriodClear">Bỏ tách kỳ</button></div>
    <h3 class="sp-h">Thiết bị liên quan</h3>
    <div id="spAssets">${(v.assets || []).map(spAssetRow).join('')}</div>
    <button class="btn btn-ghost btn-sm" type="button" id="spAssetAdd"><i data-lucide="plus"></i>Thêm thiết bị</button>
    <datalist id="spVendorList">${m.vendors.filter(x => x.active).map(x => `<option value="${esc(x.name)}"></option>`).join('')}</datalist>
    <datalist id="spHostList">${hosts.map(h => `<option value="${esc(h.hostName)}">${esc([h.vcenterKey, h.cluster, h.vendor, h.model].filter(Boolean).join(' · '))}</option>`).join('')}</datalist>
  </form>`;
  uiPanelDialog(it ? `Sửa ${esc(it.code)}` : from ? `Nhân bản từ ${esc(from.code)}` : 'Thêm khoản Opex', body,
    `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
     <button class="btn btn-primary btn-sm" type="button" id="spSave" data-validate>Lưu</button>`);
  const form = $('#spForm');
  if (from) uiSelectName(form.querySelector('[name="title"]'));
  const grossHint = () => {         // one figure: the hint under the box (a bad net leaves no old figure behind)
    const net = Number(form.amountNet.value), vat = Number(form.vatPct.value || 0);
    const ok = form.amountNet.value !== '' && net >= 0;
    uiMoneyAuto(form.amountGross, ok ? Math.round(net * (100 + vat) / 100) : null);
    if (form.amountNet.value && !ok) form.amountGross.value = '';
  };
  form.amountNet.addEventListener('input', grossHint); form.vatPct.addEventListener('input', grossHint); grossHint();
  uiDateAfter(form.startDate, form.endDate);
  // vendor is required once the item is active; a planned (budget) item may not know it yet
  const vendorRule = () => {
    const need = (form.status ? form.status.value : v.status) === 'active';
    form.vendorName.required = need;
    $('#spVendorLbl').textContent = 'Nhà cung cấp';
  };
  if (form.status) form.status.addEventListener('change', vendorRule);
  vendorRule();
  let periods = (v.periods || []).map(spPeriodBody);
  const sumPeriods = () => {
    if (periods.length) {
      const net = periods.reduce((a, p) => a + p.amountNet, 0), tax = periods.reduce((a, p) => a + p.amountVat, 0);
      form.amountNet.value = net; form.amountGross.value = net + tax;
    }
  };
  const drawPeriods = () => {
    $('#spPeriods').innerHTML = periods.length ? spPeriodsEditor(periods) : '';
    $('#spPeriods').querySelectorAll('[data-pi]').forEach(row => uiDateAfter(row.querySelector('[data-pk="startDate"]'), row.querySelector('[data-pk="endDate"]')));
    $('#spPeriodClear').hidden = !periods.length;
    [form.amountNet, form.vatPct, form.amountGross].forEach(i => { i.readOnly = periods.length > 0; });
    sumPeriods();
  };
  $('#spPeriods').addEventListener('change', (e) => {
    const row = e.target.closest('[data-pi]'); if (!row) return;
    const p = periods[Number(row.dataset.pi)], k = e.target.dataset.pk, val = e.target.value.trim();
    if (!k) return;                     // the visible text box of a date field: its carrier fires the change
    if (k === 'amountNet' || k === 'vatPct') {
      p[k] = Number(val || 0); p.amountVat = Math.round(p.amountNet * p.vatPct / 100);
      row.querySelector('[data-pk="amountVat"]').value = p.amountVat;
    } else if (k === 'amountVat') p.amountVat = Number(val || 0);
    else p[k] = val;
    sumPeriods();                       // no redraw: Tab keeps moving through the row
  });
  $('#spPeriodSplit').onclick = async () => {
    try {
      const r = await api.spend.suggestOpexPeriods({ body: { startDate: form.startDate.value, endDate: form.endDate.value,
        amountNet: Number(form.amountNet.value || 0),
        vatPct: periods.length ? periods[periods.length - 1].vatPct : Number(form.vatPct.value || 0) } });   // not the average
      periods = r.periods.map(spPeriodBody); drawPeriods();
    } catch (err) { spMsg(err, false, null, { form }); }
  };
  $('#spPeriodClear').onclick = () => {   // back to one rate: the last period's, after-VAT recomputed
    const last = periods[periods.length - 1]; periods = []; drawPeriods();
    if (last) form.vatPct.value = last.vatPct;
    form.amountGross.value = ''; grossHint();
  };
  drawPeriods();
  $('#spAssetAdd').onclick = () => { $('#spAssets').insertAdjacentHTML('beforeend', spAssetRow()); refreshIcons(); };
  $('#spAssets').onclick = (e) => { const b = e.target.closest('[data-sp-asset-del]'); if (b) b.parentElement.remove(); };
  spOnce('#spSave', async () => {
    const fd = new FormData(form), p = {};
    for (const [k, val] of fd.entries()) p[k] = typeof val === 'string' ? val.trim() : val;
    ['amountNet', 'amountGross', 'vatPct', 'fiscalYear', 'categoryId', 'costCenterId'].forEach(k => {
      if (p[k] === '' || p[k] === undefined) delete p[k]; else p[k] = Number(p[k]);
    });
    p.assets = $$('#spAssets .sp-asset-row').map(r => {
      const a = {}; r.querySelectorAll('[data-a]').forEach(i => { a[i.dataset.a] = i.value.trim(); });
      const h = (spState.hosts || []).find(x => x.hostName === a.hostName);
      if (h) a.vcenterKey = h.vcenterKey;
      return a;
    }).filter(a => a.serial || a.description || a.hostName);
    if (p.assets.some(a => !a.serial)) { spMsg('Mỗi thiết bị cần có serial.'); return; }
    p.periods = periods;
    if (it) p.rowVersion = it.rowVersion;
    const old = it && spOpexBody(it, false);
    try {
      const saved = await (it ? api.spend.updateOpex(it.code, { body: p }) : api.spend.createOpex({ body: p }));
      await spRefresh({ open: saved.code });
      if (!it) await spToastHidden(saved.code);
      const reopen = () => spOpenDetail(saved.code);
      const undo = it && !it.managedByCapex && { reopen, run: async () => {
        await api.spend.updateOpex(saved.code, { body: { ...old, rowVersion: saved.rowVersion } });
        await spRefresh({ open: saved.code });
      } };
      spMsg(`Đã lưu ${saved.code}`, true, null, { undo });
    } catch (err) { spMsg(err, false, it && (async () => spOpenForm(await api.spend.getOpex(it.code))), { form }); }
  });
}

/* A new line the current filter / search leaves out of the list: say so, with the way back. */
async function spToastHidden(code) {
  const f = spState.filter;
  if (appState.view !== 'spend' || spState.sub !== 'opex' || !Object.keys(SP_OPEX_DEFAULT).some(k => f[k] !== SP_OPEX_DEFAULT[k])) return;
  let l;
  try { l = await api.spend.listOpex({ query: spOpexQuery(1, 200) }); } catch (err) { return; }
  if (l.items.some(x => x.code === code) || l.total > l.items.length) return;
  uiToast(`Đã lưu ${code}, nhưng bộ lọc đang ẩn khoản này`, { undoLabel: 'Xoá lọc', undone: '', undo: async () => {
    Object.assign(spState.filter, SP_OPEX_DEFAULT, { page: 1 }); spState.stepLabel = '';
    spFilterSave('opex', spState.filter, SP_OPEX_DEFAULT, SP_OPEX_HASH);
    await spRefresh({ open: code });
  } });
}

/* ---------- Renew / stop ---------- */
function spAddDays(iso, n) { const d = new Date(`${iso}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }

function spOpenRenew(it) {
  const start = spAddDays(it.endDate, 1);
  const span = Math.round((new Date(`${it.endDate}T00:00:00Z`) - new Date(`${it.startDate}T00:00:00Z`)) / 86400000);
  const end = it.renewEndDate || spAddDays(start, span);        // server: month / year terms stay on the calendar
  const body = `<p class="panel-sub">Khoản ${esc(it.code)} chuyển sang “Đã gia hạn” và dừng nhắc; một khoản mới được tạo cho kỳ tiếp theo (mã mới theo năm tài chính của ngày bắt đầu).</p>
    <form id="spRenewForm" class="sp-form src-grid" novalidate>
      <label class="field"><span>Ngày bắt đầu kỳ mới</span><input data-date name="startDate" required value="${esc(start)}"></label>
      <label class="field"><span>Ngày kết thúc kỳ mới</span><input data-date name="endDate" required value="${esc(end)}"></label>
      <label class="field"><span>Số tiền trước VAT (đ)</span><input type="number" data-money name="amountNet" required min="0" step="1" value="${esc(it.amountNet)}" aria-describedby="spRenewDiff"><span class="field-help" id="spRenewDiff" aria-live="polite"></span></label>
      ${(it.periods || []).length ? `<label class="field"><span>VAT (%)</span><input type="text" value="Theo lịch thuế suất" readonly aria-describedby="spRenewVatH"><span class="field-help" id="spRenewVatH">Kỳ mới tự tách theo lịch; sửa ở khoản mới.</span></label>`
        : `<label class="field"><span>VAT (%)</span><input type="number" name="vatPct" min="0" max="100" step="0.01" value="${esc(it.vatPct)}"></label>`}
      <label class="field"><span>Mã hợp đồng mới</span><input name="contractRef" maxlength="64" value="${esc(it.contractRef || '')}"></label>
      <label class="field"><span data-tip="PO (Purchase Order) là đơn đặt hàng gửi nhà cung cấp; kỳ gia hạn thường có PO mới.">Mã PO mới</span><input name="poRef" maxlength="64" value=""></label>
      <label class="field"><span>Trạng thái khoản mới</span><select name="status" aria-describedby="spRenewStatusH">${uiOption('active', 'Đang hiệu lực (đã ký)', 'active')}${uiOption('planned', 'Dự kiến (chưa ký)', '')}</select><span class="field-help" id="spRenewStatusH" aria-live="polite"></span></label>
    </form>`;
  uiPanelDialog(`Gia hạn ${esc(it.code)}`, body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="spRenewSave" data-validate>Gia hạn</button>`);
  const rf = $('#spRenewForm'); uiDateAfter(rf.startDate, rf.endDate);
  const diff = () => {      // old → new price beside the box, before anything is written
    const v = rf.amountNet.value === '' ? null : Number(rf.amountNet.value), was = Number(it.amountNet);
    $('#spRenewDiff').textContent = `Kỳ cũ ${spMoney(was)} → kỳ mới ${v === null ? 'chưa nhập' : spMoney(v)}${v !== null && was && v !== was ? ` (${v > was ? '+' : ''}${uiNumber((v - was) * 100 / was, 1)}\u00a0%)` : ''}`;
  };
  rf.addEventListener('input', diff); diff();
  const statusHint = () => {      // the choice writes a signed commitment or a plan; neither can be taken back once saved
    $('#spRenewStatusH').textContent = rf.status.value === 'active' ? `Đã ký: ${it.code} dừng nhắc ngay, không hoàn tác được. Chưa ký thì chọn “Dự kiến”.` : 'Chưa ký: khoản mới chờ người duyệt xác nhận.';
  };
  rf.status.addEventListener('change', statusHint); statusHint();
  setTimeout(() => uiFocusForm('input:not([type="hidden"])', rf));
  spOnce('#spRenewSave', async () => {
    const p = Object.fromEntries(new FormData($('#spRenewForm')).entries());
    const amounts = ['amountNet', 'vatPct'];        // sent even when emptied: the server refuses instead of keeping the old price
    amounts.forEach(k => { if (p[k]) p[k] = Number(p[k]); });
    Object.keys(p).forEach(k => { if (p[k] === '' && !amounts.includes(k)) delete p[k]; });
    try {
      const n = await api.spend.renewOpex(it.code, { body: p });
      await spRefresh({ open: n.code });
      spMsg(`Đã tạo khoản gia hạn ${n.code}`, true);
    } catch (err) { spMsg(err, false, () => spOpenDetail(it.code), { form: rf }); }
  });
}

function spOpenStop(it) {
  uiPanelDialog(`Ngừng ${esc(it.code)}`, `<p class="panel-sub">Khoản bị ngừng sẽ không còn được nhắc hạn. Người có quyền Duyệt có thể kích hoạt lại.</p>
    <label class="field"><span>Lý do ngừng</span><textarea required id="spStopReason" rows="3" maxlength="500" placeholder="Vd: thiết bị đã thanh lý, chuyển sang nhà cung cấp khác…"></textarea></label>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-secondary btn-sm btn-danger" type="button" id="spStopSave" data-validate>Ngừng</button>`);
  spOnce('#spStopSave', async () => {
    try {
      await api.spend.stopOpex(it.code, { body: { reason: $('#spStopReason').value } });
      await spRefresh({ open: it.code });
      const undo = spCan('approver') && { run: async () => { await api.spend.reactivateOpex(it.code, { body: {} }); await spRefresh({ open: it.code }); } };
      spMsg(`Đã ngừng ${it.code}`, true, null, { undo });
    } catch (err) { spMsg(err, false, () => spOpenDetail(it.code)); }
  });
}


/* DX-6: "Thay cho N thiết bị · mua mới M thiết bị" of the Capex a quote / proposal belongs to ('' when none). */
function spCapexAssetsLine(ca) {
  if (!ca || !(ca.replaced.length || ca.new.length)) return '';
  const devs = (list) => list.slice(0, 5).map(uiDeviceLink).join(', ')
    + (list.length > 5 ? ` +${fmtInt(list.length - 5)}` : '');
  const parts = [ca.replaced.length && `Thay cho ${fmtInt(ca.replaced.length)} thiết bị: ${devs(ca.replaced)}`,
    ca.new.length && `mua mới ${fmtInt(ca.new.length)} thiết bị: ${devs(ca.new)}`].filter(Boolean);
  return `<p class="panel-sub">${parts.join(' · ')}</p>`;
}
