/* =========================================================
   Chi phí & Hợp đồng IT — Cải tạo văn phòng (phần IT): Quản lý dự án — dự án IT (quy mô tự đặt, tiền Capex / nhập tay) và cải tạo theo tầng, quy mô, 3 khối
   (Cabling gồm Hub / Network / Video Conference), số liệu theo nhóm chi phí chuẩn,
   so sánh lịch sử theo chỉ số (đ / node, đ / phòng họp VC), nhập file Summarize.
   Every number is computed by the backend (spend/renovation.py).
   ========================================================= */

const rnState = { kind: (() => { try { return localStorage.getItem('ico.rnKind') || 'all'; } catch (err) { return 'all'; } })(), list: null, current: null, history: null, sameTags: false, similar: false, metric: null, mapping: null, bound: false, error: null, q: '', found: null, timer: null };
const RN_WS = { cabling: 'IT Facility — Cabling (gồm Hub)', network: 'IT Network', vc: 'Video Conference' };
const RN_KIND = { estimate: 'Dự toán', awarded: 'Báo giá trúng', actual: 'Thực chi' };
const RN_TYPE = { it: 'Dự án IT', renovation: 'Cải tạo văn phòng' };
const RN_STATUS = { planning: ['na', 'Lập kế hoạch'], executing: ['warn', 'Đang thi công'], closed: ['ok', 'Đã chốt'] };
const RN_KPI = { perNode: 'đ / node', perHead: 'đ / nhân sự', perAp: 'đ / AP', perRoom: 'đ / phòng VC' };
const rnMoney = (v) => (v === null || v === undefined) ? '<span class="muted-sub sr-inline">không có số liệu</span>' : esc(uiNumber(v, 3));
/* Money in an input: grouped like the read-only cells (412.000.000); the backend parses 412.000.000 / 412000000. */
const rnAmtText = (v) => { const t = String(v ?? '').trim(); if (!/^[\d.\s]+$/.test(t)) return t; return Number(t.replace(/[.\s]/g, '')).toLocaleString('vi-VN'); };
const rnPct = (v) => (v === null || v === undefined) ? '—' : `${v > 0 ? '+' : ''}${Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}\u00a0%`;

/* The URL is the only source of the open project (`?code=`, also Inbox / agenda deep links); an unknown code falls back to the list.
   Workbench helpers (qtGoWorkbench, qtShow, qtBackToList) live in spend_quote.js. */
let rnDirty = false;      // typed costs / line groups not saved yet
async function renderRenovationsPage() {
  rnBind();
  destroyChart('rnUnit');
  const code = uiHashParams().get('code');
  if (code) { await rnOpen(code); return; }
  rnState.current = null; rnState.history = null;
  try { rnState.list = await api.spendRenovations.listProjects(); rnState.error = null; }
  catch (err) { rnState.list = []; rnState.error = err.message; }
  rnRenderList();
}

/* Overdue milestones across every project (the type chips do not change the answer). */
function rnVerdict(all) {
  const late = all.filter(p => p.status !== 'closed' && p.nextMilestone && p.nextMilestone.overdue);
  const meta = `${all.length} dự án`, label = 'Kết luận dự án';
  if (late.length) return uiVerdict('bad', meta, `${late.length} dự án quá mốc: ${late[0].code} ${late[0].name} (${late[0].nextMilestone.name}).`, [], label);
  return all.length ? uiVerdict('ok', meta, 'Không dự án nào quá mốc.', [], label) : uiVerdict('info', meta, 'Chưa có dự án.', [], label);
}

function rnRenderList() {
  const all = rnState.list || [];
  const overdue = (p) => (p.status !== 'closed' && p.nextMilestone && p.nextMilestone.overdue ? 1 : 0);
  const shown = applySort(all.filter(p => rnState.kind === 'all' || p.kind === rnState.kind).sort((a, b) => overdue(b) - overdue(a)),
    'rnTable', (p, k) => (k === 'year' ? Number(p.year) : k === 'main' ? Number(p.main) || 0 : p[k] || ''));
  const wsCols = rnState.kind === 'renovation';      // workstream totals only make sense for office renovations
  const chips = uiViews('data-rn-kind', rnState.kind, [['all', 'Tất cả'], ['it', esc(RN_TYPE.it)], ['renovation', esc(RN_TYPE.renovation)]], 'Lọc theo loại');
  const rows = shown.map(p => {
    const it = p.kind === 'it', amt = p.main, lab = p.mainKind ? RN_KIND[p.mainKind] : '';
    const sub = it ? [p.configTags || ''] : [p.nodes ? `${p.nodes} node` : '', p.headcount ? `${p.headcount} NS` : '', p.configTags || ''];
    return `<tr data-rn-code="${esc(p.code)}" class="sp-row" tabindex="0">
      <td class="wrap"><b>${esc(p.code)}</b><span class="muted-sub">${it ? '' : esc(p.floor) + ' · '}${esc(p.name)}${p.isHistorical ? ' · lịch sử' : ''}</span>
        ${sub.filter(Boolean).length ? `<span class="muted-sub">${esc(sub.filter(Boolean).join(' · '))}</span>` : ''}</td>
      <td data-label="Loại">${uiTag(RN_TYPE[p.kind] || p.kind)}</td>
      <td data-label="Năm">${esc(p.year)}</td><td data-label="Trạng thái">${spPill(...(RN_STATUS[p.status] || ['na', p.statusLabel]))}</td>
      <td data-label="Giai đoạn">${uiTag(p.phaseLabel)}${p.nextMilestone ? `<span class="muted-sub">${esc(p.nextMilestone.name)} · ${uiDateTime(p.nextMilestone.dueDate, 'date')}${p.nextMilestone.overdue ? ' · quá hạn' : ''}</span>` : ''}</td>
      ${wsCols ? ['cabling', 'network', 'vc'].map(ws => `<td class="num" data-label="${{ cabling: 'Cabling', network: 'Network', vc: 'VC' }[ws]}">${rnMoney(p.workstreams[ws].total)}<span class="muted-sub">${p.workstreams[ws].kpi !== null ? esc(Number(p.workstreams[ws].kpi).toLocaleString('vi-VN')) + (ws === 'vc' ? ' / phòng' : ' / node') : ''}</span></td>`).join('') : ''}
      <td class="num" data-label="Giá trị chính"><b>${rnMoney(amt)}</b>${lab ? `<span class="muted-sub">${esc(lab)}</span>` : ''}</td></tr>`;
  }).join('');
  $('#spendMount').innerHTML = `
    ${rnState.error ? '' : rnVerdict(all)}
    <section class="table-card">
      <div class="panel-head">
        <div><div class="panel-title" role="heading" aria-level="2">Quản lý dự án</div>
          <p class="panel-sub">IT và cải tạo văn phòng. Dự án IT: quy mô tự đặt, tiền lấy từ Capex hoặc nhập tay, so với dự án IT tương đồng. Cải tạo văn phòng: mỗi tầng một dự án, 3 khối chi phí.</p></div>
      </div>
      ${spToolbar(chips, `
          ${spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-rn-act="new-it"><i data-lucide="plus"></i>Dự án IT mới</button><button class="btn btn-secondary btn-sm" type="button" data-rn-act="new"><i data-lucide="plus"></i>Cải tạo mới</button>' : ''}
          ${uiMoreMenu([{ attr: 'data-rn-act="portfolio"', label: 'Excel danh mục' }, spCan('admin') && { attr: 'data-rn-act="groups"', label: 'Nhóm chi phí' }, spCan('admin') && { attr: 'data-rn-act="import"', label: 'Nhập lịch sử' }])}
      `)}
      ${spSearchRow('rnSearch', `maxlength="80" autocomplete="off" value="${esc(rnState.q)}" placeholder="Dự án, nội dung tài liệu"`, uiXlsxButton('data-rn-act="list-xlsx"', shown.length))}
      <div id="rnSearchOut"></div>
      <div id="rnListBody">
      ${rnState.error ? uiError(rnState.error) : ''}
      ${shown.length ? uiKpiStrip([
        { label: 'Dự án', value: uiNumber(shown.length) },
        { label: 'Đang chạy', value: uiNumber(shown.filter(p => p.status !== 'closed').length), sub: 'Lập kế hoạch hoặc đang thi công' },
        { label: 'Tổng giá trị chính', valueHtml: uiMoney(shown.reduce((t, p) => t + (Number(p.main) || 0), 0)) },
      ]) : ''}
      ${rnState.error && !shown.length ? '' : spTableOrEmpty(`<tr><th data-key="code">Dự án</th><th>Loại</th><th data-key="year">Năm</th><th data-key="statusLabel">Trạng thái</th><th data-key="phaseLabel">Giai đoạn</th>${wsCols ? '<th class="num">Cabling</th><th class="num">Network</th><th class="num">VC</th>' : ''}<th class="num" data-key="main">Giá trị chính (đ)</th></tr>`, rows,
        `Chưa có dự án.${spCan('admin') ? ' Với cải tạo, nạp các tầng đã làm từ file so sánh (sheet “Summarize”).' : ''}`,
        spCan('admin') ? '<button class="btn btn-secondary btn-sm" type="button" data-rn-act="import"><i data-lucide="upload"></i>Nhập lịch sử</button>' : '', 'table-stack', 'rnTable')}
      </div>
    </section>`;
  bindSortableHeaders('rnTable', 'rnTable', rnRenderList);
  highlightSortHeaders('rnTable', 'rnTable');
  rnShowSearch();
  refreshIcons();
}

/* The project list as filtered on screen (type chip; an active search narrows it to the projects found). */
function rnExport(btn) {
  const searching = rnState.q.length >= 2;      // the screen then shows the projects found, of every type
  if (searching && (!rnState.found || rnState.found.error)) return uiAlert('Chờ kết quả tìm rồi xuất lại.');
  const found = searching ? new Set(rnState.found.projects.map(p => p.code)) : null;
  const rows = (rnState.list || []).filter(p => (found ? found.has(p.code) : rnState.kind === 'all' || p.kind === rnState.kind));
  return uiExportList({ btn, filename: 'ICO_Du_an', title: 'Quản lý dự án',
    cols: [['type', 'Loại'], ['code', 'Mã'], ['name', 'Dự án'], ['year', 'Năm'], ['status', 'Trạng thái'], ['phase', 'Giai đoạn'], ['main', 'Giá trị chính (đ)', 'int'], ['mainKind', 'Loại giá trị']],
    rows: rows.map(p => ({ type: RN_TYPE[p.kind] || p.kind, code: p.code, name: `${p.kind === 'it' ? '' : `${p.floor} · `}${p.name}`, year: String(p.year), status: (RN_STATUS[p.status] || [])[1] || p.statusLabel,
      phase: p.phaseLabel, main: p.main, mainKind: p.mainKind ? RN_KIND[p.mainKind] : '' })),
    notes: found ? [['Tìm', rnState.q], ['Ghi chú', 'Chỉ gồm dự án tìm thấy; tài liệu tìm thấy không vào file.']] : [['Loại', rnState.kind === 'all' ? '' : RN_TYPE[rnState.kind]]] });
}

/* Search: debounce 300 ms, min 2 chars; a reply for an older query is dropped. */
function rnMark(d) {
  const t = d.excerpt, [a, b] = d.mark || [0, 0];
  return d.mark ? `${esc(t.slice(0, a))}<mark>${esc(t.slice(a, b))}</mark>${esc(t.slice(b))}` : esc(t);
}
function rnShowSearch() {
  const out = $('#rnSearchOut'), body = $('#rnListBody');
  if (!out || !body) return;
  const on = rnState.q.length >= 2;
  body.hidden = on;
  if (!on || !rnState.found) { out.innerHTML = on ? uiNote('Đang tìm…') : ''; return; }
  if (rnState.found.error) { out.innerHTML = uiError(rnState.found.error); return; }
  const { projects, documents } = rnState.found;
  if (!projects.length && !documents.length) { out.innerHTML = uiEmpty('Không tìm thấy.'); return; }
  const prow = projects.map(p => `<tr data-rn-code="${esc(p.code)}" class="sp-row" tabindex="0"><td>${uiTag(RN_TYPE[p.kind] || p.kind)}</td>
    <td class="wrap"><b>${esc(p.code)}</b><span class="muted-sub">${p.kind === 'it' ? '' : esc(p.floor) + ' · '}${esc(p.name)}</span></td><td>${esc(p.year)}</td></tr>`).join('');
  const drow = documents.map(d => `<tr data-rn-code="${esc(d.projectCode)}" class="sp-row" tabindex="0">
    <td class="wrap"><b>${esc(d.projectCode)}</b><span class="muted-sub">${esc(d.projectName)}</span></td>
    <td class="wrap">${esc(d.title)}<span class="muted-sub">${esc(d.categoryLabel)}${d.bundleCode ? ' · ' + esc(d.bundleCode) : ''} · ${esc(d.fileName)}</span></td>
    <td class="wrap">${rnMark(d)}${d.truncated ? '<span class="muted-sub">Chỉ tìm trong phần đầu file.</span>' : ''}</td></tr>`).join('');
  out.innerHTML = `${projects.length ? `<h3 class="panel-title panel-title-sm">Dự án</h3>${spTableOrEmpty('<tr><th>Loại</th><th>Dự án</th><th>Năm</th></tr>', prow, '')}` : ''}
    ${documents.length ? `<h3 class="panel-title panel-title-sm">Tài liệu</h3>${spTableOrEmpty('<tr><th>Dự án</th><th>Tài liệu</th><th>Đoạn trích</th></tr>', drow, '')}` : ''}`;
}
function rnSearchInput(value) {
  rnState.q = value.trim();
  clearTimeout(rnState.timer);
  rnState.found = null;
  rnShowSearch();
  if (rnState.q.length < 2) return;
  const sent = rnState.q;
  rnState.timer = setTimeout(async () => {
    try {
      const r = await api.spendRenovations.searchProjects({ query: { q: sent } });
      if (rnState.q !== sent) return;
      rnState.found = r;
    } catch (err) { if (rnState.q !== sent) return; rnState.found = { error: err.message }; }
    rnShowSearch();
  }, 300);
}

/* A comparison checkbox redraws the detail and drops typed costs: ask first, a refusal puts the box back. */
async function rnReopen(box, apply) {
  if (rnDirty && !await uiMayLeave()) { box.checked = !box.checked; return; }
  apply();
  return rnOpen(rnState.current.code);
}

function rnBind() {
  if (rnState.bound) return;
  rnState.bound = true;
  const mount = $('#spendMount');
  uiRegisterUnsaved(() => rnDirty && !!$('.rn-amt, [data-rn-line]'), () => { rnDirty = false; });
  mount.addEventListener('click', (e) => {
    if (spState.sub !== 'renovations') return;
    const row = e.target.closest('[data-rn-code]');
    if (row) return qtGoWorkbench({ code: row.dataset.rnCode });
    const quote = e.target.closest('[data-rn-quote]');
    if (quote) { location.hash = `#/procure/quotes?${new URLSearchParams({ code: quote.dataset.rnQuote })}`; return; }
    const act = e.target.closest('[data-rn-act]');
    if (act) return rnAction(act.dataset.rnAct, act);
    const kind = e.target.closest('[data-rn-kind]');
    if (kind) {
      rnState.kind = kind.dataset.rnKind;
      try { localStorage.setItem('ico.rnKind', rnState.kind); } catch (err) { /* private mode */ }
      return rnRenderList();
    }
  });
  mount.addEventListener('change', (e) => {
    if (e.target.matches && e.target.matches('.rn-amt')) { e.target.value = rnAmtText(e.target.value); if (e.isTrusted) rnDirty = true; return; }
    if (e.isTrusted && e.target.matches && e.target.matches('[data-rn-line]')) { rnDirty = true; return; }
    if (spState.sub === 'renovations' && e.target.matches && e.target.matches('[data-rn-same]')) return rnReopen(e.target, () => { rnState.sameTags = e.target.checked; });
    if (spState.sub === 'renovations' && e.target.matches && e.target.matches('[data-rn-similar]')) return rnReopen(e.target, () => { rnState.similar = e.target.checked; });
    if (spState.sub === 'renovations' && e.target.matches && e.target.matches('[data-rn-metric]')) { rnState.metric = e.target.value; return rnDrawChart(); }
    if (spState.sub !== 'renovations' || !e.target.closest('[data-rn-hist]')) return;
    rnReopen(e.target, () => { rnState.history = $$('[data-rn-hist]').filter(x => x.checked).map(x => x.value); });
  });
  mount.addEventListener('input', (e) => {   // dirty from the first keystroke: Back fires before the box's change event
    if (e.isTrusted && e.target.matches('.rn-amt, [data-rn-line]')) rnDirty = true;
    if (e.target.id === 'rnDocQ') rnDocFilter(e.target); else if (e.target.id === 'rnSearch') rnSearchInput(e.target.value);
  });
  mount.addEventListener('keydown', (e) => {
    const row = spState.sub === 'renovations' && e.target.closest('[data-rn-code]');
    if (row && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); qtGoWorkbench({ code: row.dataset.rnCode }); }
  });
}

async function rnOpen(code) {
  if (!rnState.current || rnState.current.code !== code) { rnState.history = null; rnState.sameTags = false; rnState.similar = false; rnState.metric = null; }
  const flags = [rnState.sameTags && 'sameTags=true', rnState.similar && 'similar=true'].filter(Boolean).join('&');
  const qs = flags ? '?' + flags : rnState.history ? `?history=${encodeURIComponent(rnState.history.join(',') || '0')}` : '';
  try {
    rnState.current = await api.spendRenovations.getProject(code, { query: qs });
    rnState.mapping = rnState.current.kind !== 'it' && rnState.current.quoteRequests.length ? await api.spendRenovations.quoteMapping(code) : null;
  } catch (err) { uiAlert(err.message); rnState.current = null; qtReplaceWithList(); return renderRenovationsPage(); }
  rnRenderDetail();
}

/* Phase / milestone commands return the whole detail: show it as is, unless a custom comparison is on (then reload with it). */
async function rnApply(d, detail) {
  if (rnState.history || rnState.sameTags || rnState.similar) return rnOpen(d.code);
  rnState.current = detail;
  rnRenderDetail();
}

function rnEditable() {
  const d = rnState.current;
  return spCan('editor') && d && (d.status !== 'closed' || spCan('approver'));
}

/* Header actions: "Chốt thực chi" is primary only at Nghiệm thu / Bàn giao; Soạn tờ trình needs a linked Capex; Xoá is last and confirmed. */
function rnPhaseLabel(d, key) { const p = d.phases.find(x => x.key === key); return p ? p.label : key; }
function rnToolbar(d, ed, xlsxLabel) {
  const closePrimary = d.phase === 'accept' || d.phase === 'handover';
  const proposal = d.capex
    ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="proposal">Soạn tờ trình</button>'
    : '<button class="btn btn-ghost btn-sm" type="button" disabled data-tip="Gắn Capex để soạn tờ trình" aria-label="Soạn tờ trình — gắn Capex để soạn tờ trình">Soạn tờ trình</button>';
  return `<button class="btn btn-ghost btn-sm" type="button" data-rn-act="xlsx"><i data-lucide="file-spreadsheet"></i>${xlsxLabel}</button>
          <button class="btn btn-secondary btn-sm" type="button" data-rn-act="pdf"><i data-lucide="file-text"></i>Xuất PDF</button>
          ${spCan('editor') ? proposal : ''}
          ${ed ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="edit"><i data-lucide="pencil"></i>Sửa</button>' : ''}
          ${spCan('approver') && d.status !== 'closed' ? `<button class="btn ${closePrimary ? 'btn-primary' : 'btn-secondary'} btn-sm" type="button" data-rn-act="close"><i data-lucide="lock"></i>Chốt thực chi</button>` : ''}
          ${spCan('approver') && d.status === 'closed' && !d.isHistorical ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="reopen"><i data-lucide="rotate-ccw"></i>Mở lại</button>' : ''}
          ${spCan('admin') ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="delete"><i data-lucide="trash-2"></i>Xoá dự án</button>' : ''}`;
}

function rnRenderDetail() {
  rnDirty = false;
  destroyChart('rnUnit');
  if (rnState.current.kind === 'it') return rnRenderItDetail();
  const d = rnState.current, ed = rnEditable();
  const chosen = new Set(d.comparison.cabling.history.map(h => String(h.projectId)));
  const scale = [['Node mạng', d.nodes], ['Nhân sự', d.headcount], ['Phòng hub', d.hubRooms], ['Phòng họp', d.meetingRooms],
    ['Phòng họp có VC', d.vcRooms], ['Access point', d.accessPoints], ['Diện tích (m²)', d.areaM2]];
  $('#spendMount').innerHTML = `
    <section class="panel">
      <div class="panel-head">
        <div><button class="btn btn-ghost btn-sm" type="button" data-rn-act="back"><i data-lucide="arrow-left"></i>Danh sách dự án</button>
          <div class="panel-title" role="heading" aria-level="2">${esc(d.floor)} (${esc(d.year)}) — ${esc(d.name)}</div>
          <p class="panel-sub">${esc(d.code)} · ${spPill(...(RN_STATUS[d.status] || ['na', d.statusLabel]))}${d.isHistorical ? ' ' + uiTag('Lịch sử') : ''}${d.configTags ? ` · cấu hình <b>${esc(d.configTags)}</b>` : ''}${d.capex ? ` · Capex ${esc(d.capex.code)}` : ''}</p>
          <p class="panel-sub">${esc(rnPhaseLabel(d, d.phase))}</p></div>
        <div class="panel-toolbar">
          ${rnToolbar(d, ed, 'Excel (Summarize)')}
        </div>
      </div>
      ${rnProgressBlock(d)}
      ${rnDocsBlock(d)}
      <dl class="sp-dl rn-scale">${scale.map(([l, v]) => `<div class="sp-dl-item"><dt>${l}</dt><dd>${v === null || v === undefined ? '—' : esc(v)}</dd></div>`).join('')}</dl>
      ${d.warnings.map(w => `<p class="criteria-status">${esc(w)}</p>`).join('')}
      <div class="rn-hist"><span class="muted-sub sr-inline">So sánh với:</span>
        ${d.historyAvailable.map(h => `<label class="rn-chip"><input type="checkbox" data-rn-hist value="${esc(h.id)}"${chosen.has(String(h.id)) ? ' checked' : ''}>${esc(h.label)}${h.config ? ` <span class="muted-sub sr-inline">${esc(h.config)}</span>` : ''}</label>`).join('') || '<span class="muted-sub sr-inline">chưa có dự án trước (nhập lịch sử hoặc chốt dự án cũ)</span>'}</div>
      ${rnQuotesBlock(d)}
      ${['cabling', 'network', 'vc'].map(ws => rnBlock(d, ws, ed)).join('')}
      ${ed ? '<div class="sp-inline rn-save"><span class="src-spacer"></span><button class="btn btn-primary btn-sm" type="button" data-rn-act="save-costs">Lưu số liệu</button></div>' : ''}
      ${dbLinkedBlock('project', d.id)}
      <p class="src-result" id="rnMsg" role="status"></p>
    </section>`;
  refreshIcons(); dbHydrate($('#spendMount'));
}

function rnRenderItDetail() {
  rnDirty = false;
  const d = rnState.current, ed = rnEditable(), m = d.money, cmp = d.compare;
  const src = m.source === 'capex' && d.capex ? `Từ Capex ${d.capex.code}` : 'Nhập tay';
  const card = (k) => `<div class="sp-dl-item"><dt>${RN_KIND[k]}</dt><dd><b>${rnMoney(m[k])}</b><span class="muted-sub">${esc(src)}</span></dd></div>`;
  const metrics = cmp.metrics.map(x => `<tr><td class="wrap">${esc(x.name)}</td><td class="num">${esc(uiNumber(x.value, 3))}</td><td class="num">${rnMoney(x.unit)}<span class="muted-sub">đ / đơn vị</span></td>
      <td class="num">${x.median === null || x.median === undefined ? '—' : esc(uiNumber(x.median, 3))}</td>
      <td class="num">${x.deviationPct === null || x.deviationPct === undefined ? '—' : x.exceeds == null ? uiTag(rnPct(x.deviationPct)) : spPill(x.exceeds ? 'warn' : 'ok', rnPct(x.deviationPct))}</td>
      <td class="num">${esc(x.peers.length)}${x.excludedBySize > 0 ? `<span class="muted-sub">loại ${esc(x.excludedBySize)}</span>` : ''}</td></tr>`).join('');
  const lead = cmp.metrics.reduce((a, x) => Math.abs(x.deviationPct || 0) > Math.abs(a.deviationPct || 0) ? x : a, cmp.metrics[0] || {});
  if (!cmp.metrics.some(x => x.name === rnState.metric)) rnState.metric = lead.name;
  $('#spendMount').innerHTML = `
    <section class="panel">
      <div class="panel-head">
        <div><button class="btn btn-ghost btn-sm" type="button" data-rn-act="back"><i data-lucide="arrow-left"></i>Danh sách dự án</button>
          <div class="panel-title" role="heading" aria-level="2">${esc(d.name)} (${esc(d.year)})</div>
          <p class="panel-sub">${esc(d.code)} · ${uiTag(RN_TYPE.it)} · ${spPill(...(RN_STATUS[d.status] || ['na', d.statusLabel]))}${d.configTags ? ` · cấu hình <b>${esc(d.configTags)}</b>` : ''}${d.capex ? ` · Capex ${esc(d.capex.code)} — ${esc(d.capex.name)}` : ''}</p>
          <p class="panel-sub">${esc(rnPhaseLabel(d, d.phase))}${m.estimate != null ? ` · dự toán ${rnMoney(m.estimate)}` : ''}${m.actual != null ? ` · thực chi ${rnMoney(m.actual)}` : ''}</p></div>
        <div class="panel-toolbar">
          ${rnToolbar(d, ed, 'Excel')}
        </div>
      </div>
      ${rnProgressBlock(d)}
      ${rnDocsBlock(d)}
      <div class="sp-h">Tiền</div>
      <dl class="sp-dl rn-money">${['estimate', 'awarded', 'actual'].map(card).join('')}</dl>
      ${m.vatMixed ? uiNote('Dự toán Capex chưa VAT, thực chi sau VAT.', 'warn') : ''}
      ${m.awardedPartial ? uiNote(`Báo giá trúng chưa đủ: chưa tính được gói ${esc((m.awardedMissing || []).join(', '))} (thiếu dòng hàng hoặc tỷ giá).`, 'warn') : ''}
      <div class="sp-h">So sánh với dự án IT tương đồng</div>
      <div class="rn-hist"><label class="rn-chip"><input type="checkbox" data-rn-same${rnState.sameTags ? ' checked' : ''}>Chỉ dự án cùng thẻ cấu hình</label>
        <label class="rn-chip"><input type="checkbox" data-rn-similar${rnState.similar ? ' checked' : ''}>Chỉ dự án quy mô tương đồng (±${esc(Math.round(cmp.band * 100))}\u00a0%)</label>
        <span class="muted-sub sr-inline">${cmp.compared} dự án để so${cmp.kind ? ` (theo ${esc(RN_KIND[cmp.kind] || cmp.kind)})` : ''} · ngưỡng ±${esc(Math.round(cmp.threshold * 100))}\u00a0%${cmp.excludedByTags > 0 ? ` · loại ${esc(cmp.excludedByTags)} dự án khác thẻ` : ''}${cmp.excludedBySizeTotal > 0 ? ` · loại ${esc(cmp.excludedBySizeTotal)} dự án khác quy mô` : ''}</span></div>
      ${metrics ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Chỉ số</th><th class="num">Giá trị</th><th class="num">Đơn giá hiện tại</th><th class="num">Trung vị</th><th class="num">Chênh</th><th class="num">Số dự án so</th></tr></thead><tbody>${metrics}</tbody></table></div>`
        : uiNote(cmp.excludedBySizeTotal > 0 || cmp.excludedByTags > 0 ? 'Bộ lọc đã loại hết dự án để so. Bỏ bớt bộ lọc để xem.' : 'Chưa đủ dự án IT cùng chỉ số quy mô để so sánh (cần ≥ 2 dự án có giá trị cho cùng chỉ số).')}
      ${metrics ? `<label class="field rn-metric"><span>Chỉ số</span><select data-rn-metric>${cmp.metrics.map(x => `<option value="${esc(x.name)}"${x.name === rnState.metric ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>
        <div class="rn-chart" id="rnChartBox"><canvas id="rnChart" role="img" aria-label="Đơn giá theo dự án, so với trung vị"></canvas></div><p class="muted-sub" id="rnChartNote"></p>` : ''}
      <div class="sp-h">Quy mô</div>
      ${d.scale.length ? `<dl class="sp-dl rn-scale">${d.scale.map(x => `<div class="sp-dl-item"><dt>${esc(x.name)}</dt><dd>${esc(uiNumber(x.value, 3))}</dd></div>`).join('')}</dl>` : uiNote('Chưa khai báo quy mô.')}
      ${d.notes ? `<p class="panel-sub">${esc(d.notes)}</p>` : ''}
      ${d.quoteRequests.length ? `<div class="sp-h">Gói báo giá</div><ul class="sp-cc">${d.quoteRequests.map(r => `<li><button class="btn btn-ghost btn-sm sp-link" type="button" data-rn-quote="${esc(r.code)}">${esc(r.code)}</button> ${esc(r.title)} · ${esc(r.status)}</li>`).join('')}</ul>` : ''}
      ${dbLinkedBlock('project', d.id)}
      <p class="src-result" id="rnMsg" role="status"></p>
    </section>`;
  refreshIcons(); dbHydrate($('#spendMount'));
  if (metrics) rnDrawChart();
}

/* One horizontal bar chart of the unit price for the chosen metric: this project + the 12 peers nearest the median. */
function rnDrawChart() {
  const d = rnState.current, x = d.compare.metrics.find(m => m.name === rnState.metric);
  destroyChart('rnUnit');
  if (!x) return;
  const MAX = 12, med = x.median;
  const all = x.peers.filter(p => p.unit !== null && p.unit !== undefined);
  const peers = all.slice().sort((a, b) => Math.abs(a.unit - med) - Math.abs(b.unit - med)).slice(0, MAX);
  const k0 = d.compare.kind, rows = peers.map(p => ({ label: p.kind === k0 ? p.code : `${p.code} (${RN_KIND[p.kind] || p.kind})`, p, own: false }));
  if (x.unit !== null && x.unit !== undefined) rows.push({ label: `${d.code} · dự án này`, p: { name: d.name, unit: x.unit, value: x.value, kind: k0 }, own: true });
  rows.sort((a, b) => a.p.unit - b.p.unit);
  $('#rnChartBox').hidden = rows.length < 2;
  if (rows.length < 2) { $('#rnChartNote').textContent = ''; return; }
  $('#rnChartBox').style.height = Math.max(160, 28 * rows.length + 60) + 'px';
  $('#rnChartNote').textContent = all.length > MAX ? `Hiện ${MAX} / ${all.length} dự án gần trung vị nhất` : '';
  const colors = chartPalette();
  appState.charts.rnUnit = uiChart($('#rnChart'), {
    type: 'bar',
    data: { labels: rows.map(r => r.label), datasets: [{ label: 'Đơn giá (đ / đơn vị)', data: rows.map(r => r.p.unit), backgroundColor: rows.map(r => r.own ? colors.series[0] : colors.other), borderRadius: 3 }] },
    options: Object.assign(uiChartBase(colors, { indexAxis: 'y',
      scales: { x: { beginAtZero: true, ticks: { color: colors.axis, maxRotation: 0, autoSkipPadding: 12, callback: (v) => uiNumber(v, 0) }, grid: { color: colors.grid } },
                y: { ticks: { color: colors.text, autoSkip: false }, grid: { display: false } } } }), {
      plugins: { legend: { display: false },
        tooltip: { callbacks: { title: (it) => rows[it[0].dataIndex].p.name, label: (it) => { const r = rows[it.dataIndex].p; return [`Đơn giá: ${uiNumber(r.unit, 0)} đ`, `${x.name}: ${uiNumber(r.value, 3)}`, RN_KIND[r.kind]].filter(Boolean); } } },
        annotationThreshold: med === null || med === undefined ? undefined : { axis: 'x', lines: [{ value: med, label: 'Trung vị', color: colors.axis }] } } }),
    plugins: [uiThresholdPlugin]
  });
}

/* Tài liệu: uploaded one by one (quotes, contracts, acceptance / handover minutes, CO / CQ with serials) plus the current documents of linked
   Hồ sơ chứng từ (read-only here). Categories are the ones of Hồ sơ chứng từ (DB_CATS); filter runs in the browser (serials like `identity.norm_serial`). */
const RN_DOC_FILTER_MIN = 10;
function rnDocRow(d, x) {
  const edit = x.source === 'upload' && d.canEditDocs;
  const serials = x.serials.length ? `<span class="muted-sub">Serial: ${x.serials.map(esc).join(', ')}</span>` : '';
  const from = x.source === 'bundle' ? `<button class="btn btn-ghost btn-sm sp-link" type="button" data-db-goto="${esc(x.bundleCode)}">${esc(x.bundleCode)}</button>` : 'Tải lên';
  const file = x.source === 'upload'
    ? `<button class="btn btn-ghost btn-sm sp-link" type="button" data-rn-act="doc-dl" data-rn-arg="${esc(x.id)}">${esc(x.fileName || 'Tải về')}</button>` : esc(x.fileName || 'Chưa tách thành file');
  return `<tr><td>${uiTag(x.categoryLabel)}</td><td class="wrap">${esc(x.title || x.fileName || '—')}${x.docNumber ? `<span class="muted-sub">Số ${esc(x.docNumber)}</span>` : ''}${serials}</td>
    <td>${x.issuedOn ? uiDateTime(x.issuedOn, 'date') : '—'}</td><td class="wrap">${esc(x.vendor || '—')}</td><td class="num">${rnMoney(x.amount)}</td>
    <td class="wrap">${file}<span class="muted-sub">${from}</span></td>
    <td>${edit ? `<button class="btn btn-ghost btn-sm" type="button" data-rn-act="doc-edit" data-rn-arg="${esc(x.id)}">Sửa</button>
      <button class="btn btn-ghost btn-sm" type="button" data-rn-act="doc-del" data-rn-arg="${esc(x.id)}">Xoá</button>` : ''}</td></tr>`;
}

function rnDocTable(d, items) {
  return spTableOrEmpty('<tr><th>Loại</th><th>Tài liệu</th><th>Ngày</th><th>Nhà cung cấp</th><th class="num">Số tiền</th><th>File</th><th></th></tr>',
    items.map(x => rnDocRow(d, x)).join(''), 'Chưa có tài liệu nào.');
}

function rnDocsBlock(d) {
  if (d.isHistorical) return '';
  const docs = d.documents || [];
  const filter = docs.length > RN_DOC_FILTER_MIN
    ? `<label class="field rn-doc-q"><span>Lọc theo serial hoặc tên</span><input type="search" id="rnDocQ" maxlength="80" autocomplete="off"></label>` : '';
  return `<div class="sp-h">Tài liệu</div>
    ${filter}<div id="rnDocList">${rnDocTable(d, docs)}</div>
    ${d.canEditDocs ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="doc-add"><i data-lucide="plus"></i>Thêm tài liệu</button>' : ''}`;
}

function rnDocFilter(input) {
  const d = rnState.current, box = $('#rnDocList');
  if (!d || !box) return;
  const q = input.value.trim(), needle = uiFold(q), key = q.toUpperCase().replace(/[^A-Z0-9]/g, '');
  const hit = (x) => [x.title, x.docNumber, x.vendor, x.fileName].some(t => uiFold(t).includes(needle)) || (key && x.serialKeys.some(k => k.includes(key)));
  box.innerHTML = rnDocTable(d, q ? d.documents.filter(hit) : d.documents);
}

function rnOpenDoc(d, x) {
  const v = x || { category: 'acceptance', serials: [] };
  const cats = DB_CATS.map(([k, l]) => uiOption(k, l, v.category)).join('');
  const vendors = ((spState.meta && spState.meta.vendors) || []).filter(n => n.active).map(n => n.shortName || n.name);   // meta is loaded once by the Chi phí page
  uiPanelDialog(x ? 'Sửa tài liệu' : 'Thêm tài liệu', `<form id="docForm" class="sp-form" novalidate>
      ${x ? '' : uiDropzone('docFile', 'Chọn file tài liệu', 'PDF, .docx, .xlsx — ảnh hãy scan thành PDF', '.pdf,.docx,.xlsx')}
      <div class="src-grid">
        <label class="field"><span>Loại</span><select id="docCat">${cats}</select></label>
        <label class="field"><span>Tiêu đề</span><input id="docTitle" maxlength="255" value="${esc(v.title || '')}"></label>
        <label class="field"><span>Số tài liệu</span><input id="docNo" maxlength="100" value="${esc(v.docNumber || '')}"></label>
        <label class="field"><span>Ngày</span><input data-date id="docDate" value="${esc(v.issuedOn || '')}"></label>
        <label class="field"><span>Nhà cung cấp</span><input id="docVendor" list="docVendorList" maxlength="255" value="${esc(v.vendor || '')}">
          <datalist id="docVendorList">${vendors.map(n => `<option value="${esc(n)}"></option>`).join('')}</datalist></label>
        <label class="field"><span>Số tiền (đ)</span><input id="docAmt" inputmode="numeric" value="${esc(v.amount === null || v.amount === undefined ? '' : rnAmtText(v.amount))}"></label>
        <label class="field sp-span2"><span>Serial (CO / CQ)</span><textarea id="docSerials" rows="3" placeholder="Mỗi dòng một serial, hoặc cách nhau bằng dấu phẩy">${esc(v.serials.join('\n'))}</textarea></label>
      </div></form>`, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="docSave" data-validate>${x ? 'Lưu' : 'Tải lên'}</button>`);
  spOnce('#docSave', async () => {
    const f = { category: $('#docCat').value, title: $('#docTitle').value.trim(), docNumber: $('#docNo').value.trim(), issuedOn: $('#docDate').value,
      vendor: $('#docVendor').value.trim(), amount: $('#docAmt').value.trim(), serials: $('#docSerials').value };
    try {
      let opts;
      if (x) opts = { body: f };
      else {
        const file = $('#docFile').files[0];
        if (!file) throw new Error('Chọn file tài liệu.');
        const fd = new FormData(); fd.append('file', file);
        Object.entries(f).forEach(([k, val]) => fd.append(k, val));
        opts = { body: fd };
      }
      const detail = await (x ? api.spendRenovations.updateDocument(d.code, x.id, opts) : api.spendRenovations.addDocument(d.code, opts));
      $('#spDialog').close(); await rnApply(d, detail);
    } catch (err) { spMsg(err.message); }
  });
}

/* Tiến độ: phase strip, milestones, document checklist — names, gates and per-milestone rights come from the backend
   (`phases`, `canTick`, `canEdit`). Closing / reopening stay the header buttons. */
function rnProgressBlock(d) {
  if (d.isHistorical) return '';
  const ed = spCan('editor') && d.status !== 'closed';
  const gated = new Set(d.phases.filter(x => x.gated).map(x => x.key));
  const gateOk = (...ph) => spCan('approver') || !ph.some(x => gated.has(x));
  const strip = d.phases.map(({ key, label }) => {
    const cur = key === d.phase, can = ed && key !== 'closed' && !cur && gateOk(d.phase, key);
    const inner = cur ? `<span aria-hidden="true">●</span> ${esc(label)}<span class="sr-inline"> (hiện tại)</span>` : esc(label);
    return `<li class="rn-phase${cur ? ' is-current' : ''}"${cur ? ' aria-current="step"' : ''}>${can
      ? `<button class="btn btn-ghost btn-sm" type="button" data-rn-act="phase" data-rn-arg="${key}">${inner}</button>` : inner}</li>`;
  }).join('');
  const rows = d.milestones.map(m => {
    const st = m.doneAt ? spPill('ok', 'Xong') : m.overdue ? spPill('crit', 'Quá hạn') : spPill('na', 'Chưa xong');
    return `<tr><td class="wrap">${esc(m.name)}${m.note ? `<span class="muted-sub">${esc(m.note)}</span>` : ''}</td><td>${uiTag(m.phaseLabel)}</td>
      <td>${uiDateTime(m.dueDate, 'date')}</td><td>${st}${m.doneAt ? `<span class="muted-sub">${uiDateTime(m.doneAt, 'date')} · ${esc(m.doneBy || '')}</span>` : ''}</td>
      <td>${m.canTick ? `<button class="btn btn-ghost btn-sm" type="button" data-rn-act="ms-done" data-rn-arg="${esc(m.id)}">${m.doneAt ? 'Bỏ xong' : 'Xong'}</button>` : ''}${m.canEdit ? `
        <button class="btn btn-ghost btn-sm" type="button" data-rn-act="ms-edit" data-rn-arg="${esc(m.id)}">Sửa</button>
        <button class="btn btn-ghost btn-sm" type="button" data-rn-act="ms-del" data-rn-arg="${esc(m.id)}">Xoá</button>` : ''}</td></tr>`;
  }).join('');
  const phaseName = Object.fromEntries(d.phases.map(x => [x.key, x.label]));
  const checks = d.checklist.map(c => `<li>${c.done ? spPill('ok', 'Có') : spPill('na', 'Chưa có')} ${esc(c.label)} <span class="muted-sub sr-inline">${esc(phaseName[c.phase])}</span></li>`).join('');
  return `<div class="sp-h">Tiến độ</div>
    <ol class="rn-phases" aria-label="Giai đoạn dự án">${strip}</ol>
    ${spTableOrEmpty('<tr><th>Mốc</th><th>Giai đoạn</th><th>Hạn</th><th>Trạng thái</th><th></th></tr>', rows, 'Chưa có mốc nào.')}
    ${ed ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="ms-add"><i data-lucide="plus"></i>Thêm mốc</button>' : ''}
    ${checks ? `<div class="sp-h">Tài liệu theo giai đoạn</div><ul class="sp-cc">${checks}</ul><p class="muted-sub">“Có” = có trong tài liệu dự án, hồ sơ chứng từ, báo giá hoặc hợp đồng liên kết.</p>` : ''}`;
}

function rnOpenMilestone(d, m) {
  const v = m || { phase: d.phase === 'closed' ? 'init' : d.phase };
  const opts = d.phases.filter(x => x.key !== 'closed').map(x => uiOption(x.key, x.label, v.phase)).join('');
  uiPanelDialog(m ? 'Sửa mốc' : 'Thêm mốc', `<form id="msForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Tên mốc</span><input required id="msName" maxlength="255" value="${esc(v.name || '')}"></label>
      <label class="field"><span>Giai đoạn</span><select id="msPhase">${opts}</select></label>
      <label class="field"><span>Hạn</span><input required data-date id="msDue" value="${esc(v.dueDate || '')}"></label>
      <label class="field sp-span2"><span>Ghi chú</span><textarea id="msNote" rows="2" maxlength="2000">${esc(v.note || '')}</textarea></label>
    </div></form>`, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="msSave" data-validate>${m ? 'Lưu' : 'Thêm'}</button>`);
  spOnce('#msSave', async () => {
    const body = { name: $('#msName').value.trim(), phase: $('#msPhase').value, dueDate: $('#msDue').value, note: $('#msNote').value.trim() || null };
    try {
      const detail = await (m ? api.spendRenovations.updateMilestone(d.code, m.id, { body }) : api.spendRenovations.addMilestone(d.code, { body }));
      $('#spDialog').close(); await rnApply(d, detail);
    } catch (err) { spMsg(err.message); }
  });
}

function rnQuotesBlock(d) {
  const m = rnState.mapping;
  const reqs = d.quoteRequests.map(r => `<li><button class="btn btn-ghost btn-sm sp-link" type="button" data-rn-quote="${esc(r.code)}">${esc(r.code)}</button>
      ${esc(RN_WS[r.workstream] || r.workstream)} — ${esc(r.title)} · ${r.selectedVendor ? `chọn <b>${esc(r.selectedVendor)}</b> ${spMoney(r.selectedSubtotal)}` : 'chưa chọn NCC'}</li>`).join('');
  const groupsOf = (ws) => d.groups[ws].filter(g => g.active);
  const unmatched = m && m.unmatched.length ? `<div class="sp-h">Dòng báo giá chưa gắn nhóm chi phí</div>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Gói</th><th>Dòng</th><th class="num">Thành tiền</th><th>Nhóm</th></tr></thead><tbody>
    ${m.unmatched.map(u => `<tr><td>${esc(u.request)}</td><td class="wrap">${esc(u.description)}${u.model ? `<span class="muted-sub">${esc(u.model)}</span>` : ''}</td><td class="num">${rnMoney(u.amount)}</td>
      <td><select data-rn-line="${esc(u.lineId)}"${rnEditable() ? '' : ' disabled title="Chỉ người có quyền chỉnh sửa mới gắn nhóm"'}><option value="">— chọn —</option>${groupsOf(u.workstream).map(g => uiOption(g.id, g.name, '')).join('')}</select></td></tr>`).join('')}
    </tbody></table></div>` : '';
  return `<div class="sp-h">Gói báo giá của dự án</div>
    ${reqs ? `<ul class="sp-cc">${reqs}</ul>` : uiNote('Chưa có gói nào — tạo ở trang So sánh báo giá và chọn dự án này.')}
    ${unmatched}
    ${rnEditable() && d.status !== 'closed' && d.quoteRequests.some(r => r.selectedVendor) ? '<button class="btn btn-ghost btn-sm" type="button" data-rn-act="pull"><i data-lucide="download"></i>Lấy báo giá trúng từ NCC được chọn</button>' : ''}`;
}

function rnBlock(d, ws, ed) {
  const c = d.comparison[ws], hist = c.history, main = c.mainKpi;
  const groups = d.groups[ws].filter(g => g.active || d.costs[String(g.id)]);
  const kinds = ['estimate', 'awarded', 'actual'];
  const canActual = spCan('approver') || d.isHistorical;
  const rows = groups.map(g => {
    const v = d.costs[String(g.id)] || {}, r = c.rows.find(x => x.groupId === g.id) || { history: [] };
    const cells = kinds.map(k => ed && (k !== 'actual' || canActual)
      ? `<td class="num in" data-label="${esc(RN_KIND[k])}"><input class="rn-amt" inputmode="numeric" aria-label="${esc(RN_KIND[k])} — ${esc(g.name)}" data-g="${esc(g.id)}" data-k="${k}" value="${v[k] ? esc(rnAmtText(v[k].amount)) : ''}"${v[k] && v[k].source !== 'manual' ? ` title="${esc(v[k].note || v[k].source)}"` : ''}></td>`
      : `<td class="num" data-label="${esc(RN_KIND[k])}">${v[k] ? rnMoney(v[k].amount) : '—'}</td>`).join('');
    const dev = r.deviationPct;
    return `<tr><td class="wrap">${esc(g.name)}</td>${cells}${hist.map((h, i) => `<td class="num" data-label="${esc(h.label)}">${r.history[i] !== null && r.history[i] !== undefined ? rnMoney(r.history[i]) : '—'}</td>`).join('')}
      <td class="num" data-label="So trung vị">${dev !== null && dev !== undefined ? spPill(Math.abs(dev) > 15 ? 'warn' : 'ok', rnPct(dev)) : '—'}</td></tr>`;
  }).join('');
  // Footer: one value per column, '—' when there is no figure (was one 3-column cell with two "không có số liệu").
  const kpiOf = (v) => v !== null && v !== undefined ? esc(Number(v).toLocaleString('vi-VN')) : '—';
  const totalOf = (v) => v !== null && v !== undefined ? esc(uiNumber(v, 3)) : '—';
  const kpiRow = `<tr class="qt-foot"><td><b>Tổng</b>${c.kinds.length ? `<span class="muted-sub">${esc(c.kinds.map(k => RN_KIND[k]).join(' + '))}</span>` : ''}</td>
      <td colspan="3" class="num"><b>${totalOf(c.total)}</b></td>
      ${hist.map(h => `<td class="num" data-label="${esc(h.label)}"><b>${totalOf(h.total)}</b></td>`).join('')}
      <td class="num" data-label="So trung vị">${c.deviationPct !== null ? `<b>${esc(rnPct(c.deviationPct))}</b>` : '—'}</td></tr>
    <tr class="qt-foot"><td>Suất chi phí <span class="muted-sub sr-inline">(${esc(RN_KPI[main])})</span></td>
      <td colspan="3" class="num">${kpiOf(c.kpi[main])}</td>
      ${hist.map(h => `<td class="num" data-label="${esc(h.label)}">${kpiOf(h.kpi[main])}</td>`).join('')}
      <td class="num" data-label="So trung vị">${c.deviationPct !== null ? `<span class="muted-sub sr-inline">trung vị</span> ${kpiOf(c.median)}` : '—'}</td></tr>`;
  return `<div class="rn-block">
    <div class="sp-h">${esc(RN_WS[ws])}</div>
    ${c.alerts.map(a => `<p class="criteria-status${a.level === 'crit' ? ' error' : ''}">${esc(a.message)}</p>`).join('')}
    <div class="table-scroll table-scroll-flat"><table class="data-table rn-table tbl-inputs table-stack" style="--tbl-first:260px;--tbl-col:136px;--tbl-n:${4 + hist.length}">
      <colgroup><col>${'<col class="c-num">'.repeat(4 + hist.length)}</colgroup>
      <thead><tr><th>Nhóm chi phí</th>${kinds.map(k => `<th class="num">${RN_KIND[k]}</th>`).join('')}
        ${hist.map(h => `<th class="num">${esc(h.label)}${h.config ? `<span class="muted-sub">${esc(h.config)}${h.sameConfig ? '' : ' · khác cấu hình'}</span>` : ''}</th>`).join('')}<th class="num">So trung vị</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="${5 + hist.length}" class="empty-note">Chưa có nhóm chi phí.</td></tr>`}</tbody>
      <tfoot>${kpiRow}</tfoot>
    </table></div></div>`;
}

function rnMsg(text, ok) {
  const el = $('#rnMsg');
  if (!el) { if (text && !ok) uiAlert(text); return; }
  el.classList.add('src-result');
  uiSetStatus(el, text, text ? (ok ? 'ok' : 'error') : '');
}

async function rnAction(act, btn) {
  if (act === 'list-xlsx') return rnExport(btn);
  if (act === 'portfolio') return qtDownload(() => api.spendRenovations.portfolioXlsx.download({ query: rnState.kind === 'all' ? undefined : { kind: rnState.kind } }, 'danh-muc-du-an.xlsx'), btn);
  const d = rnState.current;
  const run = async (fn, ok, direct) => {      // direct: fn returns the new detail (phase / milestone commands)
    if (rnDirty && !await uiMayLeave()) return;      // the redraw below would drop typed costs
    btn.disabled = true;
    try { const r = await fn(); await (direct ? rnApply(d, r) : rnOpen(d.code)); if (ok) rnMsg(ok, true); } catch (err) { rnMsg(err.message); } finally { btn.disabled = false; }
  };
  if (act === 'back') return qtBackToList();
  if (act === 'new') return rnOpenForm();
  if (act === 'new-it') return rnOpenItForm();
  if (act === 'edit') return d.kind === 'it' ? rnOpenItForm(d) : rnOpenForm(d);
  if (act === 'import') return rnOpenImport();
  if (act === 'groups') return rnOpenGroups();
  const arg = btn.dataset.rnArg, ms = d.milestones && d.milestones.find(x => String(x.id) === arg);
  if (act === 'proposal') {
    if (!d.capex) return;
    await uiRequire('spend');
    return ppOpenCreate({ capexCode: d.capex.code, subject: d.name });
  }
  if (act === 'phase') {
    if (!await uiConfirm(`Đổi giai đoạn từ “${rnPhaseLabel(d, d.phase)}” sang “${rnPhaseLabel(d, arg)}”?`, { okLabel: 'Đổi giai đoạn' })) return;
    return run(() => api.spendRenovations.setPhase(d.code, { body: { phase: arg } }), 'Đã đổi giai đoạn.', true);
  }
  if (act === 'ms-add') return rnOpenMilestone(d);
  if (act === 'ms-edit') return ms && rnOpenMilestone(d, ms);
  if (act === 'ms-done' && ms) return run(() => api.spendRenovations.updateMilestone(d.code, ms.id, { body: { done: !ms.doneAt } }), '', true);
  if (act === 'ms-del' && ms) {
    if (!await uiConfirm(`Xoá mốc “${ms.name}”?`, { okLabel: 'Xoá mốc' })) return;
    return run(() => api.spendRenovations.deleteMilestone(d.code, ms.id), '', true);
  }
  const doc = d.documents && d.documents.find(x => String(x.id) === arg && x.source === 'upload');
  if (act === 'doc-add') return rnOpenDoc(d);
  if (act === 'doc-edit') return doc && rnOpenDoc(d, doc);
  if (act === 'doc-dl' && doc) return qtDownload(() => api.spendRenovations.downloadDocument.download(d.code, doc.id, {}, doc.fileName || 'tai-lieu'), btn);
  if (act === 'doc-del' && doc) {
    if (!await uiConfirm(`Xoá tài liệu “${doc.title || doc.fileName}”? File cũng bị xoá.`, { okLabel: 'Xoá tài liệu' })) return;
    return run(() => api.spendRenovations.deleteDocument(d.code, doc.id), 'Đã xoá tài liệu.', true);
  }
  if (act === 'xlsx') return qtDownload(() => api.spendRenovations.exportXlsx.download(d.code, {}, `${d.kind === 'it' ? d.code : 'cai-tao-' + d.floor}.xlsx`), btn);
  if (act === 'pdf') return qtDownload(() => api.spendRenovations.exportPdf.download(d.code, {}, `${d.kind === 'it' ? d.code : 'cai-tao-' + d.floor}.pdf`), btn);
  if (act === 'pull') return run(() => api.spendRenovations.pullQuotes(d.code), 'Đã lấy báo giá trúng theo nhóm chi phí.');
  if (act === 'close') {
    if (!await uiConfirm('Chốt thực chi? Nhóm chưa có thực chi sẽ lấy theo báo giá trúng; dự án trở thành dữ liệu lịch sử cho các tầng sau.', { okLabel: 'Chốt thực chi' })) return;
    return run(() => api.spendRenovations.closeProject(d.code), 'Đã chốt.');
  }
  if (act === 'reopen') return run(() => api.spendRenovations.reopenProject(d.code));
  if (act === 'delete') {
    if (!await uiConfirm(`Xoá dự án ${d.code} và toàn bộ số liệu? Không hoàn tác được.`, { okLabel: 'Xoá dự án' })) return;
    try { await api.spendRenovations.deleteProject(d.code); rnState.current = null; qtReplaceWithList(); renderRenovationsPage(); } catch (err) { rnMsg(err.message); }
    return;
  }
  if (act === 'save-costs') {
    const costs = $$('.rn-amt').map(i => ({ groupId: Number(i.dataset.g), kind: i.dataset.k, amount: i.value.trim() || null }));
    const lines = $$('[data-rn-line]').filter(s => s.value);
    return run(async () => {
      for (const s of lines) await api.spendRenovations.setLineGroup(d.code, { body: { lineId: Number(s.dataset.rnLine), groupId: Number(s.value) } });
      await api.spendRenovations.saveCosts(d.code, { body: { costs } });
    }, 'Đã lưu.');
  }
}

async function rnOpenForm(p) {
  const v = p || { year: new Date().getFullYear() };
  const lists = await spCodeLists(['capex']);
  const n = (name, label, val) => `<label class="field"><span>${label}</span><input name="${name}" type="number" min="0" value="${esc(val ?? '')}"></label>`;
  const body = `<form id="rnForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Tên dự án</span><input required name="name" maxlength="255" value="${esc(v.name || '')}" placeholder="Vd: Cải tạo văn phòng tầng 9"></label>
      <label class="field"><span>Tầng</span><input required name="floor" maxlength="32" value="${esc(v.floor || '')}" placeholder="FL9"></label>
      <label class="field"><span>Năm</span><input required name="year" type="number" min="2000" max="2100" value="${esc(v.year || '')}"></label>
      ${n('nodes', 'Số node mạng', v.nodes)}${n('headcount', 'Số nhân sự (NS)', v.headcount)}
      ${n('meetingRooms', 'Số phòng họp', v.meetingRooms)}${n('vcRooms', 'Phòng họp có VC', v.vcRooms)}
      ${n('hubRooms', 'Số phòng hub', v.hubRooms)}${n('accessPoints', 'Số access point', v.accessPoints)}
      ${n('areaM2', 'Diện tích (m²)', v.areaM2)}
      <label class="field"><span>Cấu hình (cách nhau dấu phẩy)</span><input name="configTags" maxlength="255" value="${esc(v.configTags || '')}" placeholder="10G, Wifi7"></label>
      ${spCodePicker({ id: 'rnCapexCode', name: 'capexCode', label: 'Dự án Capex', options: lists.capex, value: v.capex && v.capex.code })}
      <label class="field sp-span2"><span>Ghi chú</span><textarea name="notes" rows="2" maxlength="5000">${esc(v.notes || '')}</textarea></label>
    </div></form><p class="muted-sub">Quy mô dùng để tính chi phí / node và / phòng họp VC; cấu hình dùng để chỉ so với các tầng cùng loại.</p>`;
  uiPanelDialog(p ? `Sửa ${esc(p.code)}` : 'Tạo dự án cải tạo', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="rnSave" data-validate>${p ? 'Lưu' : 'Tạo'}</button>`);
  spCodeInit($('#rnForm'));
  spOnce('#rnSave', async () => {
    const fd = Object.fromEntries(new FormData($('#rnForm')).entries());
    if (p) { fd.rowVersion = p.rowVersion; fd.isHistorical = p.isHistorical; }
    try {
      const d = await (p ? api.spendRenovations.updateProject(p.code, { body: fd }) : api.spendRenovations.createProject({ body: fd }));
      $('#spDialog').close(); await qtShow(d.code, rnOpen);
    } catch (err) { spMsg(err.message); }
  });
}

async function rnOpenItForm(p) {
  const v = p || { year: new Date().getFullYear(), scale: [] };
  let capex = [];
  try { capex = await api.spendCapex.listProjects(); } catch (err) { /* list stays empty; manual money still works */ }
  const cur = p && p.capex ? p.capex.code : '';
  const scaleRow = (x = {}) => `<div class="rn-scale-row"><input class="rn-sname" maxlength="40" aria-label="Tên chỉ số" placeholder="Vd: Số node" value="${esc(x.name || '')}">
    <input class="rn-sval" inputmode="decimal" aria-label="Giá trị" placeholder="Giá trị" value="${x.value === undefined ? '' : esc(x.value)}">
    <button class="btn btn-ghost btn-sm" type="button" data-rn-sdel aria-label="Xoá chỉ số"><i data-lucide="x"></i></button></div>`;
  const amt = (k, label, val) => `<label class="field"><span>${label}</span><input class="rn-amt" name="${k}" inputmode="numeric" value="${val === null || val === undefined ? '' : esc(rnAmtText(val))}"></label>`;
  const body = `<form id="rnForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Tên dự án</span><input required name="name" maxlength="255" value="${esc(v.name || '')}"></label>
      <label class="field"><span>Năm</span><input required name="year" type="number" min="2000" max="2100" value="${esc(v.year || '')}"></label>
      <label class="field sp-span2"><span>Dự án Capex</span><select name="capexCode" id="rnCapex"><option value="">— Không gắn (nhập tay) —</option>${capex.map(c => uiOption(c.code, `${c.code} — ${c.name}`, cur)).join('')}</select></label>
      <div class="rn-manual sp-span2" id="rnManual"><div class="src-grid">${amt('manualEstimate', 'Dự toán (đ)', v.manualEstimate)}${amt('manualAwarded', 'Báo giá trúng (đ)', v.manualAwarded)}${amt('manualActual', 'Thực chi (đ)', v.manualActual)}</div></div>
      <label class="field sp-span2"><span>Thẻ cấu hình (cách nhau dấu phẩy)</span><input name="configTags" maxlength="255" value="${esc(v.configTags || '')}" placeholder="10G, Wifi7"></label>
      <div class="sp-span2"><div class="sp-h">Quy mô (tối đa 20 chỉ số)</div><div id="rnScale">${((v.scale && v.scale.length) ? v.scale : [{}]).map(scaleRow).join('')}</div>
        <button class="btn btn-ghost btn-sm" type="button" id="rnScaleAdd">+ Thêm chỉ số</button></div>
      <label class="field sp-span2"><span>Ghi chú</span><textarea name="notes" rows="2" maxlength="5000">${esc(v.notes || '')}</textarea></label>
    </div></form><p class="muted-sub">Gắn Capex thì tiền lấy từ Capex, thanh toán và báo giá; ô nhập tay chỉ dùng khi không gắn.</p>`;
  uiPanelDialog(p ? `Sửa ${esc(p.code)}` : 'Dự án IT mới', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="rnSave" data-validate>${p ? 'Lưu' : 'Tạo'}</button>`);
  const sync = () => { $('#rnManual').hidden = !!$('#rnCapex').value; };
  sync(); refreshIcons();
  $('#rnCapex').addEventListener('change', sync);
  $('#rnScaleAdd').addEventListener('click', () => {
    if ($$('.rn-scale-row').length >= 20) return spMsg('Tối đa 20 chỉ số.');
    $('#rnScale').insertAdjacentHTML('beforeend', scaleRow()); refreshIcons();
  });
  $('#rnScale').addEventListener('click', (e) => { const b = e.target.closest('[data-rn-sdel]'); if (b) b.closest('.rn-scale-row').remove(); });
  spOnce('#rnSave', async () => {
    const fd = Object.fromEntries(new FormData($('#rnForm')).entries());
    fd.scale = $$('.rn-scale-row').map(r => ({ name: r.querySelector('.rn-sname').value.trim(), value: r.querySelector('.rn-sval').value.trim().replace(',', '.') }))
      .filter(x => x.name || x.value).map(x => ({ name: x.name, value: x.value === '' ? null : Number(x.value) }));
    // The backend wants numbers for money; the inputs show 412.000.000.
    ['manualEstimate', 'manualAwarded', 'manualActual'].forEach(k => {
      if (fd.capexCode) delete fd[k]; else fd[k] = fd[k].trim() === '' ? null : Number(fd[k].replace(/[.\s]/g, ''));
    });
    if (p) fd.rowVersion = p.rowVersion; else fd.kind = 'it';
    try {
      const d = await (p ? api.spendRenovations.updateProject(p.code, { body: fd }) : api.spendRenovations.createProject({ body: fd }));
      $('#spDialog').close(); await qtShow(d.code, rnOpen);
    } catch (err) { spMsg(err.message); }
  });
}

async function rnOpenImport() {
  uiPanelDialog('Nhập lịch sử từ file so sánh (Summarize)', `
    <p class="panel-sub">Chọn file Excel theo bố cục đang dùng (khối I / II / III, bảng “SO SÁNH CHI PHÍ … FL6 - FL12 - FL3”). Hệ thống đọc các cột tầng, quy mô trong tiêu đề cột (“(62 nodes) - 24 NS”, “(10G &amp; Wifi7)”) và số theo nhóm chi phí; xem trước rồi mới lưu.</p>
    ${uiDropzone('rnFile', 'Chọn file Excel so sánh', '.xlsx', '.xlsx')}
    <div class="sp-inline"><button class="btn btn-ghost btn-sm" type="button" id="rnPreview">Xem trước</button></div>
    <div id="rnPrev"></div>`, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
    <button class="btn btn-primary btn-sm" type="button" id="rnApply" data-validate disabled title="Bấm Xem trước để chọn dự án trước">Lưu các dự án đã chọn</button>`);
  $('#spDialog').classList.add('qt-wide');
  $('#spDialog').addEventListener('close', () => $('#spDialog').classList.remove('qt-wide'), { once: true });
  const send = async (apply) => {
    const f = $('#rnFile').files[0];
    if (!f) throw new Error('Chọn file .xlsx.');
    const fd = new FormData(); fd.append('file', f); if (apply) fd.append('apply', JSON.stringify(apply));
    return api.spendRenovations.importSummarize({ body: fd });
  };
  spOnce('#rnPreview', async () => {
    try {
      const r = await send(null);
      const year = new Date().getFullYear();
      $('#rnPrev').innerHTML = `${r.message ? `${uiError(r.message)}` : ''}
        ${r.findings.length ? `<div class="sp-h">Phát hiện trong file</div>${qtFindingsHtml(r.findings, 'warn')}` : ''}
        <div class="table-scroll"><table class="data-table"><thead><tr><th>Nhập</th><th>Tầng</th><th>Năm *</th><th>Loại số liệu</th><th>Quy mô / cấu hình</th><th class="num">Cabling</th><th class="num">Network</th><th class="num">VC</th></tr></thead><tbody>
        ${r.projects.map(p => `<tr data-rn-imp="${esc(p.floor)}"><td><input type="checkbox" class="rn-inc" checked></td><td><b>${esc(p.floor)}</b>${p.existing.length ? `<span class="muted-sub">đã có: ${esc(p.existing.map(e => e.year).join(', '))}</span>` : ''}</td>
          <td><input type="number" class="rn-year" min="2000" max="2100" value="${esc((p.existing[0] && p.existing[0].year) || year - 1)}"></td>
          <td><select class="rn-kind">${uiOption('actual', 'Thực chi', 'actual')}${uiOption('awarded', 'Báo giá trúng', '')}${uiOption('estimate', 'Dự toán', '')}</select></td>
          <td class="wrap">${esc([p.nodes ? `${p.nodes} node` : '', p.headcount ? `${p.headcount} NS` : '', p.vcRooms ? `${p.vcRooms} phòng VC` : '', p.configTags || ''].filter(Boolean).join(' · ') || '—')}</td>
          ${['cabling', 'network', 'vc'].map(ws => `<td class="num" data-label="${{ cabling: 'Cabling', network: 'Network', vc: 'VC' }[ws]}">${p.blocks[ws] ? rnMoney(p.blocks[ws].total) : '—'}</td>`).join('')}</tr>`).join('')}
        </tbody></table></div>
        <p class="muted-sub">Mỗi dòng của file được ghép vào nhóm chi phí chuẩn; nhãn chưa có sẽ tạo nhóm mới. Nhập lại cùng tầng / năm sẽ cập nhật số liệu.</p>`;
      $('#rnApply').disabled = !r.projects.length;
    } catch (err) { spMsg(err.message); }
  });
  spOnce('#rnApply', async () => {
    const projects = $$('[data-rn-imp]').map(tr => ({ floor: tr.dataset.rnImp, include: tr.querySelector('.rn-inc').checked,
      year: Number(tr.querySelector('.rn-year').value), kind: tr.querySelector('.rn-kind').value }));
    try {
      const r = await send({ projects });
      spMsg(`Đã tạo ${r.created.length}, cập nhật ${r.updated.length} dự án.`, true);
      if (!rnState.current) { rnState.list = await api.spendRenovations.listProjects(); rnRenderList(); }
    } catch (err) { spMsg(err.message); }
  });
}

async function rnOpenGroups() {
  let g;
  try { g = await api.spendRenovations.listGroups(); } catch (err) { uiAlert(err.message); return; }
  const row = (x = {}) => `<tr data-grp="${esc(x.id || '')}"><td><input class="rn-gname" maxlength="255" value="${esc(x.name || '')}"></td>
    <td><input class="rn-galias" value="${esc((x.aliases || []).join('; '))}" placeholder="từ khoá trên báo giá, cách nhau ;"></td>
    <td><input type="checkbox" class="rn-gactive"${x.active === false ? '' : ' checked'}></td></tr>`;
  const body = ['cabling', 'network', 'vc'].map(ws => `<div class="sp-h">${esc(RN_WS[ws])}</div>
    <div class="table-scroll"><table class="data-table qt-lines"><thead><tr><th>Nhóm chi phí</th><th>Tên gọi khác (để ghép dòng báo giá)</th><th>Dùng</th></tr></thead>
    <tbody data-grp-ws="${ws}">${g[ws].map(row).join('')}</tbody></table></div>
    <button class="btn btn-ghost btn-sm" type="button" data-grp-add="${ws}">+ Thêm nhóm</button>`).join('');
  uiPanelDialog('Nhóm chi phí chuẩn', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
    <button class="btn btn-primary btn-sm" type="button" id="grpSave" data-validate>Lưu</button>`);
  $('#spDialogBody').onclick = (e) => {
    const add = e.target.closest('[data-grp-add]');
    if (add) $(`[data-grp-ws="${add.dataset.grpAdd}"]`).insertAdjacentHTML('beforeend', row());
  };
  spOnce('#grpSave', async () => {
    const payload = {};
    ['cabling', 'network', 'vc'].forEach(ws => {
      payload[ws] = $$(`[data-grp-ws="${ws}"] tr`).filter(tr => tr.querySelector('.rn-gname').value.trim()).map(tr => ({
        id: tr.dataset.grp ? Number(tr.dataset.grp) : null, name: tr.querySelector('.rn-gname').value.trim(),
        aliases: tr.querySelector('.rn-galias').value.split(';').map(s => s.trim()).filter(Boolean), active: tr.querySelector('.rn-gactive').checked }));
    });
    try { await api.spendRenovations.saveGroups({ body: payload }); spMsg('Đã lưu.', true); }
    catch (err) { spMsg(err.message); }
  });
}
