/* =========================================================
   Bảo mật & tuân thủ → Agent tiêu chuẩn: ma trận VM × agent (HSOC, Sophos, Patch Manager, SDP), miễn trừ, agent không khớp VM.
   Số liệu từ agent-compliance (std_agents/compliance.build) — cùng nguồn với Excel / PDF.
   ========================================================= */
const CMP_CELL = {      // state → [text glyph, word, tone]; also read by the entity cards (entity.js)
  ok: ['✓', 'Đạt', 'ok'], stale: ['◐', 'Mất liên lạc', 'warn'], missing: ['✕', 'Thiếu', 'crit'],
  na: ['–', 'Không áp dụng', 'na'], unknown: ['?', 'Chưa xác định', 'na'], exempt: ['⊘', 'Miễn trừ', 'na'],
};
const CMP_RANK = { missing: 0, stale: 1, unknown: 2, exempt: 3, ok: 4, na: 5 };
const CMP_STATUS = [['', 'Mọi trạng thái'], ['missing', 'Có ô Thiếu'], ['stale', 'Có ô Mất liên lạc'], ['unknown', 'Có ô Chưa xác định'], ['exempt', 'Có miễn trừ']];
const CMP_MATCH = { name_contains: 'Tên chứa', name_prefix: 'Tên bắt đầu bằng', name_exact: 'Tên đúng bằng', os_contains: 'HĐH chứa' };
const CMP_ACTION = { exclude: 'Loại trừ', include: 'Bắt buộc cài' };
const CMP_INCLUDE_WARN = 20;      // an include rule pulling in this many appliance VMs raises a P01 item per VM: say so
const CMP_PAGE = 500, CMP_MAX_PICK = 500;      // the batch API takes at most 500 VMs per call
const cmpState = { tab: 'matrix', q: '', miss: [], st: '', vc: '', cl: '', sys: '', own: '', limit: CMP_PAGE, sel: new Set(), msOpen: '',
  uq: '', ulimit: CMP_PAGE, pick: null, cardsOpen: false, err: '', data: null, ex: null, rules: null, rulesDraft: null, note: '', more: false };
const cmpAgents = () => cmpState.data.stats.filter(s => s.configured);

async function renderConformView() {
  const mount = $('#conformMount');
  if (!mount) return;
  cmpBind(mount);
  const p = uiHashParams();
  cmpState.tab = ['matrix', 'exempt', 'unmatched'].includes(p.get('tab')) ? p.get('tab') : 'matrix';
  for (const [k, key] of [['q', 'q'], ['st', 'st'], ['vc', 'vc'], ['cl', 'cl'], ['sys', 'sys'], ['own', 'own']]) if (p.has(k)) cmpState[key] = p.get(k);
  if (p.has('miss')) cmpState.miss = p.get('miss').split(',').filter(Boolean);
  mount.innerHTML = uiLoading();
  try {
    cmpState.data = await api.agentCompliance.report();
    cmpState.ex = null; cmpState.rules = null; cmpState.rulesDraft = null;
    cmpState.sel = new Set(cmpState.pick || []);      // VMs ticked on Bảo vệ endpoint arrive selected
    cmpState.pick = null;
    await cmpLoadTab();
    cmpRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

async function cmpLoadTab() {
  cmpState.err = '';
  if (cmpState.tab !== 'exempt') return;
  [cmpState.ex, cmpState.rules] = await Promise.all([api.agentCompliance.exemptions(), api.agentCompliance.applianceRulesGet()]);
  if (!cmpState.rulesDraft) cmpState.rulesDraft = cmpState.rules.rules.map(r => ({ ...r }));
}

/* ---------- Header: source chips, verdict, cards ---------- */
/* Only = the sources that need attention (above the verdict); all of them sit with the per-agent numbers. */
function cmpChips(d, onlyBad) {
  const list = onlyBad ? d.stats.filter(s => s.configured && !s.sourceOk) : d.stats;
  return !list.length ? '' : `<div class="ag-chips">${list.map(s => {
    if (!s.configured) return uiTag(`${s.label}: chưa cấu hình nguồn`);
    return s.sourceOk ? `<span class="ag-chip-ok">${uiTag(`${s.label}: nguồn đồng bộ ổn`)}</span>` : (s.sourceNote ? uiTag(`${s.label}: đang chờ ghép VM, cột chưa xác định`)
      : `<span>${uiLevelPill('bad')} ${esc(s.label)}: nguồn lỗi, cột chưa xác định</span>`);
  }).join('')}</div>`;
}

function cmpCard(s) {
  const head = `<h2>${esc(s.label)} <span class="muted-sub ag-desc">${esc(s.desc)}</span></h2>`;
  if (!s.configured) return `<div class="ag-card">${head}<div class="ag-big">—</div><div class="muted-sub">Chưa có nguồn: không tính %.</div></div>`;
  const w = (n) => (s.den ? (n * 100 / s.den).toFixed(1) : 0);
  const why = !s.sourceOk ? (s.sourceNote ? `${s.sourceNote}.` : 'Nguồn lỗi: chưa xác định.') : !s.den ? 'Chưa có VM trong mẫu số.' : '';
  const rev = s.agentsTotal == null ? '' : `<div class="ag-rev"><div class="muted-sub">${[`${uiNumber(s.agentsTotal)} agent`, `${uiNumber(s.agentsUnmatched)} không khớp VM`,
    s.agentsWorkstation && `${uiNumber(s.agentsWorkstation)} máy trạm`, s.agentsPending && `${uiNumber(s.agentsPending)} chờ ghép`].filter(Boolean).join(' · ')}</div></div>`;
  const sophos = s.code !== 'sophos' || !s.stale ? '' : `<div class="muted-sub">${uiNumber(s.stale)} VM có agent nhưng mất liên lạc không tính là Đạt; <a href="#/security/endpoint" data-nav-link="infra-endpoint">Bảo vệ endpoint</a> vẫn đếm là có agent.</div>`;
  return `<div class="ag-card">${head}
    <div class="ag-big">${s.pct == null ? '—' : `${uiNumber(s.pct, 1)}<small>\u00a0%</small>`}</div>
    <div class="ag-bar" role="img" aria-label="${esc(`${s.label}: ${uiNumber(s.ok)} đạt, ${uiNumber(s.stale)} mất liên lạc trên ${uiNumber(s.den)} VM`)}"><i class="tone-${why ? 'na' : esc(s.level)}" style="width:${w(s.ok)}%"></i><i class="tone-${why ? 'na' : esc(s.level)} stale" style="width:${w(s.stale)}%"></i></div>
    <div class="muted-sub">Đạt ${uiNumber(s.ok)} / ${uiNumber(s.den)} · <b>${uiNumber(s.missing)} thiếu</b> · ${uiNumber(s.stale)} mất liên lạc</div>
    ${why ? `<div class="muted-sub">${esc(why)}</div>` : uiLevelPill(s.level)}${sophos}${rev}</div>`;
}

function cmpCards(d) {
  const on = cmpAgents();
  const sum = (k) => on.reduce((a, s) => a + s[k], 0);
  const out = d.rows.length - d.total.vms;
  return `${cmpChips(d)}<div class="ag-cards">${d.stats.map(cmpCard).join('')}
    <div class="ag-card"><h2>VM không tính ${uiInfo('Ngoài mẫu số của phần trăm: appliance, vCLS, VM mới tạo, ô miễn trừ.', 'VM không tính')}</h2><div class="ag-big">${uiNumber(out)}<small> VM</small></div>
      <div class="muted-sub">Appliance, vCLS, VM mới; ${uiNumber(sum('exempt'))} ô miễn trừ, ${uiNumber(sum('unknown'))} ô chưa xác định.</div></div></div>`;
}

/* ---------- Matrix ---------- */
// Plain text of one matrix cell, shared by the table and the Excel export.
function cmpCellText(c) {
  const [, label] = CMP_CELL[c.state] || CMP_CELL.unknown;
  const sub = cmpCellSub(c);
  return `${label}${c.weak && c.state === 'ok' ? '*' : ''}${sub ? ` · ${sub}` : ''}`;
}

function cmpCellSub(c) {
  const dt = c.detail || {};
  const seen = dt.lastCheckin ? `liên lạc cuối ${uiDateTime(dt.lastCheckin, 'date')}` : '';
  const parts = c.state === 'ok' ? [dt.note, c.weak ? 'ghép theo tên' : '', dt.source, seen]
    : c.state === 'stale' ? [dt.note, seen, dt.source]
    : c.state === 'exempt' ? [dt.reason, dt.expiresOn ? `đến ${uiDateTime(dt.expiresOn, 'date')}` : '']
    : (c.state === 'na' || c.state === 'unknown') ? [dt.reason] : [];
  return parts.filter(Boolean).join(' · ');
}

function cmpCell(c, agent) {
  const [, label, tone] = CMP_CELL[c.state] || CMP_CELL.unknown;
  const full = cmpCellSub(c);
  const sub = c.state === 'ok' || c.state === 'stale' ? (c.detail || {}).note || '' : full;
  return `<td class="ag-c"${c.state === 'missing' ? ' data-fold-keep' : ''} data-label="${esc(agent)}"${full ? ` title="${esc(full)}"` : ''}><span class="ag-cell is-${tone}">${esc(label)}${c.weak && c.state === 'ok' ? '*' : ''}</span>${sub ? `<span class="muted-sub ag-sub">${esc(sub)}</span>` : ''}</td>`;
}

/* Owner as the Hệ thống & Owner page reads it: a system has an owner once it has an owner e-mail. */
const cmpOwnerKey = (r) => r.ownerEmail || (r.system ? '-none' : '-unassigned');
const cmpOwnerText = (r) => (r.ownerEmail ? r.ownerName || r.ownerEmail : r.system ? 'Chưa có owner' : '');

function cmpRows() {
  const s = cmpState, miss = s.miss, q = s.q.trim().toLowerCase(), on = cmpAgents();
  const has = (r, st) => on.some(a => r.cells[a.code].state === st);
  let rows = s.data.rows.filter(r => (!q || `${r.name} ${r.ip || ''}`.toLowerCase().includes(q))
    && (!miss.length || miss.some(c => r.cells[c].state === 'missing'))
    && (!s.st || has(r, s.st)) && (!s.vc || r.vcenterKey === s.vc) && (!s.cl || r.cluster === s.cl) && (!s.sys || (r.system || '') === s.sys)
    && (!s.own || cmpOwnerKey(r) === s.own));
  return applySort(rows, 'cmpMatrix', (r, key) => (key === 'name' ? r.name.toLowerCase() : key === 'system' ? (r.system || '').toLowerCase()
    : key === 'owner' ? cmpOwnerText(r).toLowerCase()
    : key === 'ok' ? r.okCount : CMP_RANK.na - CMP_RANK[r.cells[key].state]));      // descending = the worst cells first
}

function cmpTable(rows) {
  const admin = uiCanEdit('security'), on = cmpAgents(), shown = rows.slice(0, cmpState.limit);
  const sortTh = (key, label, cls = '', extra = '') => `<th class="${cls}" data-key="${key}">${esc(label)}${extra}</th>`;
  const head = `<tr>${admin ? `<th class="ag-pick"><input type="checkbox" data-cmp-all aria-label="Chọn mọi VM đang hiện"${shown.length && shown.every(r => cmpState.sel.has(r.ciId)) ? ' checked' : ''}></th>` : ''}
    ${sortTh('name', 'VM · IP', 'ag-vm')}${sortTh('system', 'Hệ thống · owner')}
    ${on.map(a => sortTh(a.code, a.label, 'ag-c', `<span class="muted-sub ag-sub">${a.pct == null ? 'chưa xác định' : `${uiNumber(a.pct, 1)}\u00a0%`}</span>`)).join('')}${sortTh('ok', 'Đạt', 'ag-c', uiInfo('Số agent đạt trên số agent áp dụng cho VM. Dấu * ở một ô: agent chỉ ghép được theo tên máy.', 'Cột Đạt'))}</tr>`;
  const body = shown.map(r => `<tr${cmpState.sel.has(r.ciId) ? ' class="is-picked"' : ''}>
    ${admin ? `<td class="ag-pick"><input type="checkbox" data-cmp-pick="${r.ciId}" aria-label="Chọn ${esc(r.name)}"${cmpState.sel.has(r.ciId) ? ' checked' : ''}></td>` : ''}
    <td class="ag-vm" data-label="VM"><a class="entity-link" href="${esc(uiEntityHref('ci', r.name, '', r.ciId))}"><strong>${esc(r.name)}</strong></a>${uiVmIp(r.ip)}</td>
    <td class="ag-sys" data-label="Hệ thống">${esc(r.system || 'Chưa gán hệ thống')}${r.ownerEmail ? `<span class="muted-sub ag-sub">${esc(cmpOwnerText(r))}</span>` : cmpOwnerText(r) ? `<span class="ag-sub">${uiTag(cmpOwnerText(r))}</span>` : ''}${r.os ? `<span class="muted-sub ag-sub">${esc(r.os)}</span>` : ''}</td>
    ${on.map(a => cmpCell(r.cells[a.code], a.label)).join('')}
    <td class="ag-c ag-sum" data-label="Đạt">${r.applicable ? `${uiNumber(r.okCount)}/${uiNumber(r.applicable)}` : '—'}</td></tr>`).join('');
  const cols = on.length + 3 + (admin ? 1 : 0);
  return `${admin && shown.length ? `<label class="infra-check sel-all-ph"><input type="checkbox" data-cmp-all${shown.every(r => cmpState.sel.has(r.ciId)) ? ' checked' : ''}> Chọn mọi VM đang hiện</label>` : ''}
    <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Ma trận VM theo agent"><table class="data-table table-stack ag-table" id="cmpMatrix" data-fold="${admin ? 2 : 1}">
      <caption class="sr-only">VM theo agent tiêu chuẩn: đạt, mất liên lạc, thiếu, không áp dụng, chưa xác định, miễn trừ</caption>
      <thead>${head}</thead><tbody>${body || uiNoMatchRow(cols, cmpState.data.rows.length, 'data-cmp-clear', 'VM', 'Chưa có VM nào.')}</tbody></table></div>
    <p class="muted-sub">Đạt*: agent chỉ ghép được theo tên máy, chưa chắc đúng VM. SDP: agent kiểm kê của ServiceDesk Plus.</p>
    <p class="muted-sub">${uiNumber(shown.length)} / ${uiNumber(rows.length)} VM${rows.length > shown.length ? ` · <button class="btn btn-ghost btn-sm" type="button" data-cmp-more>Xem thêm ${uiNumber(CMP_PAGE)}</button>` : ''}</p>`;
}

/* Draw the matrix into #cmpTable and wire the shared sortable headers (the table is rebuilt on every redraw). */
function cmpDrawTable(rows = cmpRows()) {
  const s = cmpState;
  uiSetHashParams({ q: s.q.trim(), st: s.st, vc: s.vc, cl: s.cl, sys: s.sys, own: s.own, miss: s.miss.join(',') });
  $('#cmpTable').innerHTML = cmpTable(rows);
  $('#cmpFilterLine').innerHTML = uiFilterLine([s.q.trim() && `“${s.q.trim()}”`, s.miss.length && `thiếu ${s.miss.map(c => cmpAgents().find(a => a.code === c)?.label || c).join(', ')}`,
    s.st && CMP_STATUS.find(([v]) => v === s.st)?.[1], s.vc, s.cl, s.sys, s.own && `owner ${s.own}`], 'data-cmp-clear');
  uiPhoneRows($('#cmpMatrix'), 10);
  bindSortableHeaders('cmpMatrix', 'cmpMatrix', () => cmpDrawTable());
  highlightSortHeaders('cmpMatrix', 'cmpMatrix');
}

function cmpPickBar() {
  const n = cmpState.sel.size;
  return `<div class="dc-bulk bulk-bar${n ? ' active' : ''}" ${n ? '' : 'hidden'}><span class="sp-pickbar-n"><b>${uiNumber(n)}</b> VM đã chọn</span>
    <button class="btn btn-secondary btn-sm" type="button" data-cmp-act="exempt">Miễn trừ agent…</button>
    <button class="btn btn-secondary btn-sm" type="button" data-cmp-act="appliance">Đánh dấu appliance…</button>
    <button class="btn btn-ghost btn-sm" type="button" data-cmp-act="clear">Bỏ chọn</button></div>`;
}

function cmpMissSelect() {
  return uiMultiSelect('cmpMiss', 'Thiếu agent', cmpAgents().map(a => ({ value: a.code, label: a.label })), cmpState.miss, cmpState.msOpen === 'cmpMiss', 'Mọi VM');
}

function cmpFilters(d) {
  const uniq = (k) => [...new Set(d.rows.map(r => r[k]).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'vi'));
  const opt = (list, cur, all) => `<option value="">${all}</option>${list.map(v => `<option${v === cur ? ' selected' : ''}>${esc(v)}</option>`).join('')}`;
  const vcs = uniq('vcenterKey'), cls = uniq('cluster'), sys = uniq('system');
  const owners = new Map();       // e-mail → label; the first name met wins (owner_name is free text per system)
  d.rows.forEach(r => { if (r.ownerEmail && !owners.has(r.ownerEmail)) owners.set(r.ownerEmail, r.ownerName ? `${r.ownerName} (${r.ownerEmail})` : r.ownerEmail); });
  const ownOpts = [['', 'Mọi owner'], ...[...owners].sort((a, b) => a[1].localeCompare(b[1], 'vi')),
    ['-none', 'Chưa có owner'], ['-unassigned', 'Chưa gán hệ thống']];
  for (const [k, list] of [['vc', vcs], ['cl', cls], ['sys', sys], ['own', ownOpts.map(([v]) => v)]]) {
    if (!list.includes(cmpState[k])) cmpState[k] = '';      // the value left the data (reload, owner filter): never filter by an option not shown
  }
  const more = [cmpState.vc, cmpState.cl, cmpState.sys, cmpState.own].filter(Boolean).length;
  return `${uiListBar({ qAttr: 'id="cmpQ"', q: cmpState.q, placeholder: 'Tên VM hoặc IP', extra: uiPhoneFold(`${cmpMissSelect()}
    ${uiSelectField('cmpSt', 'Trạng thái ô', CMP_STATUS.map(([v, t]) => uiOption(v, t, cmpState.st)).join(''))}
    ${uiMoreMenu([{ attr: 'data-cmp-dl="xlsx"', label: 'Tuân thủ agent (Excel)' }, { attr: 'data-cmp-dl="technical"', label: 'PDF kỹ thuật' }, { attr: 'data-cmp-dl="executive"', label: 'PDF điều hành' },
      { attr: 'data-cmp-list="matrix"', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}
    <details class="ui-listbar-more"${more || cmpState.more ? ' open' : ''}><summary>Lọc thêm${more ? ` (${more})` : ''}</summary><div class="ui-listbar-more-body">
    ${vcs.length > 1 ? `<select id="cmpVc" aria-label="vCenter">${opt(vcs, cmpState.vc, 'Mọi vCenter')}</select>` : ''}
    ${cls.length ? `<select id="cmpCl" aria-label="Cluster">${opt(cls, cmpState.cl, 'Mọi cluster')}</select>` : ''}
    ${sys.length ? `<select id="cmpSys" aria-label="Hệ thống">${opt(sys, cmpState.sys, 'Mọi hệ thống')}</select>` : ''}
    <select id="cmpOwn" aria-label="Owner">${ownOpts.map(([v, t]) => `<option value="${esc(v)}"${v === cmpState.own ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>
    </div></details>`, { active: more + (cmpState.miss.length ? 1 : 0) + (cmpState.st ? 1 : 0) }) })}<div id="cmpFilterLine"></div>`;
}

/* ---------- Exemptions tab ---------- */
function cmpExemptTab() {
  const admin = uiCanEdit('security'), ex = cmpState.ex.items, rules = cmpState.rules, draft = cmpState.rulesDraft;
  const agentName = (c) => (c === 'all' ? 'Tất cả (appliance)' : (cmpState.data.agents.find(a => a.code === c) || {}).label || c);
  const rows = ex.map(e => `<tr><td data-label="VM"><a class="entity-link" href="${esc(uiEntityHref('ci', e.vm, '', e.ciId))}"><strong>${esc(e.vm)}</strong></a>${uiVmIp(e.ip)}</td>
    <td data-label="Agent">${esc(agentName(e.agent))}</td><td class="ag-wrap" data-label="Lý do">${esc(e.reason)}</td><td data-label="Người đặt">${esc(e.createdBy || '—')}</td>
    <td data-label="Hạn">${e.expiresOn ? uiDateTime(e.expiresOn, 'date') : 'Không hạn'}</td>
    <td data-label="Trạng thái">${e.retired ? uiTag('CI đã gỡ') : e.expired ? uiTag('Hết hạn') : uiTag('Còn hạn')}</td>
    ${admin ? `<td class="stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-cmp-del="${e.id}">Xoá</button></td>` : ''}</tr>`).join('');
  const d = rules.defaults, den = rules.vmTotal;       // the matches count the same VMs: active, powered-on, non-template
  const wide = rules.rules.map((r, i) => [r, i]).filter(([r]) => den && (r.matched * 5 > den || (r.action === 'include' && r.matched >= CMP_INCLUDE_WARN)))
    .map(([r, i]) => uiNote(`Quy tắc ${i + 1} ${r.action === 'include' ? 'đưa vào phạm vi' : 'khớp'} ${uiNumber(r.matched)} / ${uiNumber(den)} VM (${uiNumber(r.matched * 100 / den, 1)}\u00a0%) — kiểm lại có quá rộng không`, 'warn')).join('');
  const saved = (r) => rules.rules.find(x => x.action === r.action && x.match === r.match && x.value === r.value && x.reason === r.reason);      // edited / new rows have no count yet
  const ruleRows = draft.map((r, i) => `<tr><td data-label="Hành động"><select data-cmp-rule="${i}" data-f="action" aria-label="Hành động"${admin ? '' : ' disabled'}>${Object.entries(CMP_ACTION).map(([v, t]) => `<option value="${v}"${v === r.action ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></td>
    <td data-label="Loại khớp"><select data-cmp-rule="${i}" data-f="match" aria-label="Loại khớp"${admin ? '' : ' disabled'}>${Object.entries(CMP_MATCH).map(([v, t]) => `<option value="${v}"${v === r.match ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></td>
    <td data-label="Giá trị"><input data-cmp-rule="${i}" data-f="value" required maxlength="100" value="${esc(r.value)}" aria-label="Giá trị"${admin ? '' : ' disabled'}></td>
    <td data-label="Lý do"><input data-cmp-rule="${i}" data-f="reason" required maxlength="80" value="${esc(r.reason)}" aria-label="Lý do"${admin ? '' : ' disabled'}></td>
    <td data-label="Đang khớp">${saved(r) ? `${uiNumber(saved(r).matched)} VM` : '—'}</td>
    ${admin ? `<td class="stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-cmp-rule-del="${i}">Xoá</button></td>` : ''}</tr>`).join('');
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Miễn trừ agent</div>
      <p class="panel-sub">Miễn trừ có lý do nằm ngoài mẫu số. Admin chọn VM ở tab Agent tiêu chuẩn rồi bấm Miễn trừ hoặc Đánh dấu appliance.</p></div></div>
    <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Danh sách miễn trừ"><table class="data-table table-stack" data-ui-sort><thead><tr><th>VM · IP</th><th>Agent</th><th>Lý do</th><th>Người đặt</th><th>Hạn</th><th>Trạng thái</th>${admin ? '<th data-nosort></th>' : ''}</tr></thead>
      <tbody>${rows || uiEmptyRow(admin ? 7 : 6, 'Chưa có miễn trừ nào.')}</tbody></table></div></section>
    <section class="panel" id="cmpRulesBox"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Quy tắc appliance</div>
      <p class="panel-sub">Quy tắc Loại trừ: VM khớp là “Không áp dụng” ở mọi cột. Quy tắc Bắt buộc cài đưa VM về lại phạm vi, thắng cả quy tắc mặc định. Quy tắc mặc định luôn có, không xoá được.</p></div></div>
      <p class="muted-sub ag-default">Mặc định (${esc(d.reason)}): tên chứa ${d.nameWords.map(w => `“${esc(w)}”`).join(', ')}; tên bắt đầu bằng “${esc(d.nameStartsWith)}”; HĐH chứa “${esc(d.osContains)}”. Đang khớp ${uiNumber(d.matched)} VM.</p>${wide}
      <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Quy tắc appliance của admin"><table class="data-table table-stack ag-rules"><thead><tr><th>Hành động</th><th>Loại khớp</th><th>Giá trị</th><th>Lý do</th><th>Đang khớp</th>${admin ? '<th></th>' : ''}</tr></thead>
        <tbody>${ruleRows || uiEmptyRow(admin ? 6 : 5, 'Chưa có quy tắc riêng.')}</tbody></table></div>
      ${admin ? `<div class="sim-actions"><button class="btn btn-secondary btn-sm" type="button" data-cmp-rule-add>Thêm quy tắc</button>
        <button class="btn btn-primary btn-sm" type="button" data-cmp-rule-save>Lưu quy tắc</button></div>` : ''}</section>`;
}

/* ---------- Unmatched agents tab ---------- */
function cmpUnmatchedTab(d) {
  if (cmpState.data.ownerScope) return uiNote('Chỉ xem được khi không lọc theo owner.');
  return `<div class="panel-toolbar infra-toolbar dc-filters ag-filters"><input type="search" id="cmpUq" placeholder="Tìm hostname hoặc IP" value="${esc(cmpState.uq)}" aria-label="Tìm hostname hoặc IP">
    ${uiXlsxButton('data-cmp-list="unmatched"')}</div>
    <div id="cmpUTable">${cmpUnmatchedTable(d)}</div>`;
}

const cmpUnmatchedRows = (d) => {
  const q = cmpState.uq.trim().toLowerCase();
  return d.unmatched.filter(u => !q || `${u.hostname || ''} ${(u.ips || []).join(' ')}`.toLowerCase().includes(q));
};

function cmpUnmatchedTable(d) {
  const label = (c) => (d.agents.find(a => a.code === c) || {}).label || c;
  const rows = cmpUnmatchedRows(d), shown = rows.slice(0, cmpState.ulimit);
  return `<div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Agent không khớp VM"><table class="data-table table-stack" data-ui-sort>
    <caption class="sr-only">Agent không ghép được VM nào</caption>
    <thead><tr><th>Agent</th><th>Nguồn</th><th>Hostname</th><th>IP</th><th>HĐH</th><th>Liên lạc cuối</th><th>Lý do</th><th>Ứng viên</th></tr></thead>
    <tbody>${shown.map(u => `<tr><td data-label="Agent">${esc(label(u.agent))}</td><td data-label="Nguồn">${esc(u.source || '—')}</td><td data-label="Hostname"><strong>${esc(u.hostname || '—')}</strong></td>
      <td class="mono" data-label="IP">${esc((u.ips || []).join(', ') || '—')}</td><td data-label="HĐH">${esc(u.os || '—')}</td><td data-label="Liên lạc cuối">${uiDateTime(u.lastCheckin, 'date')}</td><td data-label="Lý do">${esc(u.reason)}</td>
      <td data-label="Ứng viên">${esc((u.candidates || []).join(', ') || '—')}</td></tr>`).join('') || uiNoMatchRow(8, d.unmatched.length, 'data-cmp-uclear', 'agent', 'Mọi agent đều ghép được với VM.')}</tbody></table></div>
    <p class="muted-sub">${uiNumber(shown.length)} / ${uiNumber(rows.length)} agent không khớp VM${rows.length > shown.length ? ` · <button class="btn btn-ghost btn-sm" type="button" data-cmp-umore>Xem thêm ${uiNumber(CMP_PAGE)}</button>` : ''}.</p>`;
}

/* ---------- Page ---------- */
function cmpRender(mount) {
  const d = cmpState.data, s = cmpState;
  if (!cmpAgents().length) {
    mount.innerHTML = uiEmpty('Chưa cấu hình nguồn agent nào.', uiIsAdmin() ? '<a class="btn btn-secondary btn-sm" href="#/settings/sources">Cài đặt → Nguồn dữ liệu</a>' : '');
    return;
  }
  const tabs = [['matrix', 'Agent tiêu chuẩn'], ['exempt', 'Miễn trừ'], ['unmatched', `Agent không khớp VM${s.data.ownerScope ? '' : ` (${uiNumber(d.unmatched.length)})`}`]];
  const gap = cmpAgents().filter(a => a.sourceOk && a.missing).sort((a, b) => (a.pct ?? 101) - (b.pct ?? 101))[0];      // the weakest agent first
  const verdict = d.total.pct == null ? uiNote(d.conclusion)
    : uiVerdict(d.total.level, `${uiNumber(d.total.full)} / ${uiNumber(d.total.den)} VM đủ agent`, d.conclusion, [], 'Kết luận tuân thủ agent',
      gap ? `<button class="btn btn-primary btn-sm" type="button" data-cmp-gap="${esc(gap.code)}">Xem ${uiNumber(gap.missing)} VM thiếu ${esc(gap.label)}</button>` : '');
  mount.innerHTML = `${cmpChips(d, true)}${verdict}
    <section class="panel">
      <div class="sim-tabbar" role="tablist" aria-label="Tuân thủ agent">${tabs.map(([k, t]) => `<button class="sim-tab${k === s.tab ? ' active' : ''}" type="button" role="tab" aria-selected="${k === s.tab}" data-cmp-tab="${k}">${esc(t)}</button>`).join('')}</div>
      <div id="cmpNote">${s.note ? uiNote(s.note) : ''}</div>
      ${s.tab === 'matrix' ? `${cmpFilters(d)}${uiCanEdit('security') ? cmpPickBar() : ''}<div id="cmpTable"></div>`
        : s.tab === 'exempt' ? (s.err ? uiError(s.err) : cmpExemptTab()) : cmpUnmatchedTab(d)}
    </section>
    <details class="panel ag-more"${s.cardsOpen ? ' open' : ''}><summary class="panel-title">Số theo từng agent (${uiNumber(d.stats.length)})</summary>${cmpCards(d)}</details>`;
  mount.querySelector('.ag-more').addEventListener('toggle', (e) => { cmpState.cardsOpen = e.target.open; });
  s.note = '';
  mount.querySelector('.ui-listbar-more')?.addEventListener('toggle', (e) => { cmpState.more = e.target.open; });
  if (s.tab === 'matrix') cmpDrawTable();
  refreshIcons();
}

async function cmpReload(note) {
  cmpState.note = note || '';
  await renderConformView();
}

/* ---------- Dialogs ---------- */
function cmpDialog(kind) {
  const ids = [...cmpState.sel], on = cmpAgents(), isEx = kind === 'exempt';
  if (ids.length > CMP_MAX_PICK) { $('#cmpNote').innerHTML = uiNote(`Mỗi lần chỉ xử lý tối đa ${uiNumber(CMP_MAX_PICK)} VM — đang chọn ${uiNumber(ids.length)}. Bỏ bớt hoặc lọc hẹp lại.`, 'crit'); return; }
  const byId = new Map(cmpState.data.rows.map(r => [r.ciId, r])), list = ids.slice(0, 10).map(i => byId.get(i)).filter(Boolean);
  const dlg = uiDialog('cmpDlg', { title: isEx ? 'Miễn trừ agent' : 'Đánh dấu appliance', narrow: true });
  const picked = cmpState.data.rows.filter(r => cmpState.sel.has(r.ciId));
  dlg.body.innerHTML = `<form class="ag-form"><p class="muted-sub">${uiNumber(ids.length)} VM đã chọn.${isEx ? '' : ' VM thành “Không áp dụng” ở mọi cột agent.'}</p>
    <ul class="ag-vmlist">${list.map(r => `<li><strong>${esc(r.name)}</strong>${uiVmIp(r.ip)}</li>`).join('')}${ids.length > list.length ? `<li class="muted-sub">và ${uiNumber(ids.length - list.length)} VM khác</li>` : ''}</ul>
    ${isEx ? `<div class="field" role="group" aria-labelledby="cmpAgLbl"><span id="cmpAgLbl">Agent được miễn trừ</span><div class="ag-checks">${on.map(a => `<label class="ms-opt"><input type="checkbox" name="agent" value="${esc(a.code)}" data-name="Agent được miễn trừ"> ${esc(a.label)}</label>`).join('')}</div></div>` : ''}
    <label class="field"><span>Lý do</span><input id="cmpReason" data-field="reason" maxlength="500" required minlength="3"></label>
    <label class="field"><span>Hạn</span><input data-date id="cmpUntil" data-field="expiresOn" ${isEx ? 'required' : 'disabled'}></label>
    <label class="infra-check"><input type="checkbox" id="cmpForever"${isEx ? '' : ' checked'}> Không hạn</label>
    <p class="muted-sub" id="cmpErr" role="alert"></p>
    <div class="src-dialog-actions"><button class="btn btn-ghost btn-sm" type="button" data-cmp-close>Huỷ</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" type="submit">${isEx ? 'Miễn trừ' : 'Đánh dấu'}</button></div></form>`;
  uiDateUpgrade(dlg.body);
  dlg.body.querySelector('[data-cmp-close]').onclick = () => dlg.close();
  const form = dlg.body.querySelector('form');
  form.noValidate = true;
  form.onchange = (e) => {
    const t = e.target;
    if (t.id === 'cmpForever') {      // the date widget follows the carrier's disabled / required
      const until = $('#cmpUntil', dlg.el);
      if (t.checked) until.value = '';
      until.disabled = t.checked; until.required = !t.checked;
      setTimeout(() => uiFormSum(form), 0);      // after the widget cleared its mark
    } else if (t.name === 'agent' && form.querySelector('[name=agent]:checked')) {
      const first = form.querySelector('[name=agent]');
      first.setCustomValidity(''); first.dispatchEvent(new Event('input', { bubbles: true }));
    }
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const err = $('#cmpErr', dlg.el), box = $('#cmpReason', dlg.el), reason = box.value.trim(), expiresOn = $('#cmpUntil', dlg.el).value || null;
    const agents = isEx ? [...dlg.el.querySelectorAll('[name=agent]:checked')].map(x => x.value) : [];
    box.setCustomValidity(box.value && reason.length < 3 ? 'Lý do cần ít nhất 3 ký tự.' : '');
    if (isEx) form.querySelector('[name=agent]').setCustomValidity(agents.length ? '' : 'Chọn ít nhất một agent.');
    if (!uiFormValid(form)) return;
    const btn = dlg.el.querySelector('[type=submit]');
    btn.disabled = true; err.textContent = '';
    try {
      const rows = async () => (await api.agentCompliance.exemptions()).items.filter(x => ids.includes(x.ciId) && (isEx ? agents : ['all']).includes(x.agent));
      const had = (await rows()).length;      // the API overwrites an existing row: undo is offered only when there was none
      if (isEx) await api.agentCompliance.exemptionsBatch({ body: { ciIds: ids, agents, reason, expiresOn } });
      else await api.agentCompliance.appliancesSet({ body: { ciIds: ids, reason, expiresOn } });
      dlg.close();
      await cmpReload();
      const names = isEx ? agents.map(c => on.find(a => a.code === c)?.label || c).join(', ') : '';
      const who = picked.length === 1 ? picked[0].name : `${uiNumber(ids.length)} VM`;
      uiToast(isEx ? `Đã miễn trừ ${names} cho ${who}.` : `Đã đánh dấu ${who} là appliance.`, { undo: !had && (async () => {
        for (const x of await rows()) await api.agentCompliance.exemptionDelete(x.id);
        await cmpReload();
      }) });
    } catch (ex) {      // one transaction: nothing was written, the dialog stays with what was typed
      btn.disabled = false;
      if (!uiFieldError(form, ex)) { err.textContent = `Không lưu được: ${ex.message}`; btn.focus(); }      // the disabled button had dropped the focus to <body>
    }
  };
  dlg.open();
}

async function cmpSaveRules() {
  const rules = cmpState.rulesDraft.map(r => ({ action: r.action || 'exclude', match: r.match, value: r.value.trim(), reason: r.reason.trim() }));
  if (!uiFormValid($('#cmpRulesBox'))) return;
  try {
    await api.agentCompliance.applianceRulesPut({ body: { rules } });
    cmpState.rulesDraft = null;
    await cmpReload();
    uiToast('Đã lưu quy tắc appliance. Áp dụng ở lần dựng sổ CI kế tiếp.');
  } catch (err) { $('#cmpNote').innerHTML = uiNote(err.message, 'crit'); }       // 422: the server says which rule is wrong
}

/* ---------- Excel of the filtered lists ---------- */
function cmpExport(btn) {
  const d = cmpState.data, s = cmpState, label = (c) => (d.agents.find(a => a.code === c) || {}).label || c;
  if (btn.dataset.cmpList === 'unmatched') {
    return uiExportList({ btn, filename: 'ICO_Agent_khong_khop_VM', title: 'Agent không khớp VM',
      cols: [['agent', 'Agent'], ['source', 'Nguồn'], ['hostname', 'Hostname'], ['ip', 'IP'], ['os', 'HĐH'], ['lastCheckin', 'Liên lạc cuối'], ['reason', 'Lý do'], ['candidates', 'Ứng viên']],
      rows: cmpUnmatchedRows(d).map(u => ({ agent: label(u.agent), source: u.source || '', hostname: u.hostname || '', ip: (u.ips || []).join(', '),
        os: u.os || '', lastCheckin: u.lastCheckin ? uiDateTime(u.lastCheckin, 'date') : '', reason: u.reason || '', candidates: (u.candidates || []).join(', ') })),
      notes: [['Tìm hostname hoặc IP', s.uq.trim()]] });
  }
  const on = cmpAgents();
  return uiExportList({ btn, filename: 'ICO_Tuan_thu_agent_VM', title: 'Ma trận VM theo agent',
    cols: [{ key: 'name', label: 'VM' }, { key: 'ip', label: 'IP' }, { key: 'system', label: 'Hệ thống' }, { key: 'owner', label: 'Owner' }, { key: 'os', label: 'HĐH' },
      ...on.map(a => ({ key: a.code, label: a.label })), { key: 'ok', label: 'Đạt' }],
    rows: cmpRows().map(r => ({ name: r.name, ip: r.ip || '', system: r.system || 'Chưa gán', owner: cmpOwnerText(r), os: r.os || '',
      ...Object.fromEntries(on.map(a => [a.code, cmpCellText(r.cells[a.code])])), ok: r.applicable ? `${r.okCount}/${r.applicable}` : '' })),
    notes: [['Tìm VM hoặc IP', s.q.trim()], ['Thiếu agent', s.miss.map(c => label(c)).join(', ')], ['Trạng thái ô', uiSelectText($('#cmpSt'), { skipEmpty: true })],
      ['vCenter', s.vc], ['Cluster', s.cl], ['Hệ thống', s.sys], ['Owner', uiSelectText($('#cmpOwn'), { skipEmpty: true })]] });
}

/* ---------- Events (bound once on the mount) ---------- */
function cmpBind(mount) {
  if (mount.dataset.cmpBound) return;
  mount.dataset.cmpBound = '1';
  const redrawBar = () => { const b = $('.bulk-bar', mount); if (b) b.outerHTML = cmpPickBar(); };
  const redrawTable = () => {       // a new filter: back to the first page, and the selection keeps only the rows still listed
    cmpState.limit = CMP_PAGE;
    const rows = cmpRows(), shown = new Set(rows.map(r => r.ciId));
    cmpState.sel.forEach(id => { if (!shown.has(id)) cmpState.sel.delete(id); });
    cmpDrawTable(rows); redrawBar();
  };
  const full = () => cmpRender(mount);
  mount.addEventListener('click', async (e) => {
    const t = /** @type {HTMLElement} */ (e.target);
    const tab = t.closest('[data-cmp-tab]');
    if (tab) { cmpState.tab = tab.dataset.cmpTab; uiSetHashParams({ tab: cmpState.tab === 'matrix' ? '' : cmpState.tab }); try { await cmpLoadTab(); } catch (err) { cmpState.err = err.message; } return full(); }
    const gap = t.closest('[data-cmp-gap]');
    if (gap) {
      Object.assign(cmpState, { tab: 'matrix', q: '', miss: [gap.dataset.cmpGap], st: '', vc: '', cl: '', sys: '', own: '', limit: CMP_PAGE });
      cmpState.sel.clear();
      uiSetHashParams({ tab: '' });
      full();
      const to = $('#cmpMatrix'); to.scrollIntoView({ block: 'start' }); to.closest('.table-scroll').focus({ preventScroll: true });
      return;
    }
    if (t.closest('[data-cmp-more]')) { cmpState.limit += CMP_PAGE; return cmpDrawTable(); }
    if (t.closest('[data-cmp-clear]')) { Object.assign(cmpState, { q: '', miss: [], st: '', vc: '', cl: '', sys: '', own: '' }); return cmpRender(mount); }
    if (t.closest('[data-cmp-uclear]')) { cmpState.uq = ''; return cmpRender(mount); }
    if (t.closest('[data-cmp-umore]')) { cmpState.ulimit += CMP_PAGE; $('#cmpUTable').innerHTML = cmpUnmatchedTable(cmpState.data); return; }
    const lst = t.closest('[data-cmp-list]');
    if (lst) return cmpExport(lst);
    const dl = t.closest('[data-cmp-dl]');
    if (dl) {
      const f = { xlsx: [api.agentCompliance.reportXlsx, 'ICO_Tuan_thu_agent.xlsx'], technical: [api.agentCompliance.reportTechnical, 'ICO_Tuan_thu_agent_ky_thuat.pdf'],
        executive: [api.agentCompliance.reportExecutive, 'ICO_Tuan_thu_agent_dieu_hanh.pdf'] }[dl.dataset.cmpDl];
      return f[0].download(undefined, f[1]);
    }
    const act = t.closest('[data-cmp-act]');
    if (act) { if (act.dataset.cmpAct === 'clear') { cmpState.sel.clear(); return full(); } return cmpDialog(act.dataset.cmpAct); }
    const del = t.closest('[data-cmp-del]');
    if (del) {
      if (!await uiConfirm('Bỏ miễn trừ này? VM tính lại vào mẫu số ở lần mở trang kế tiếp.', { okLabel: 'Xoá' })) return;
      try { await api.agentCompliance.exemptionDelete(del.dataset.cmpDel); await cmpReload(); uiToast('Đã bỏ miễn trừ.'); } catch (err) { $('#cmpNote').innerHTML = uiNote(err.message, 'crit'); }
      return;
    }
    if (t.closest('[data-cmp-rule-add]')) { cmpState.rulesDraft.push({ action: 'exclude', match: 'name_contains', value: '', reason: '' }); return full(); }
    const rdel = t.closest('[data-cmp-rule-del]');
    if (rdel) { cmpState.rulesDraft.splice(Number(rdel.dataset.cmpRuleDel), 1); return full(); }
    if (t.closest('[data-cmp-rule-save]')) return cmpSaveRules();
  });
  mount.addEventListener('change', (e) => {
    const t = /** @type {HTMLInputElement} */ (e.target);
    if (t.matches('[data-ms-opt]')) { cmpState.miss = uiMultiValues('cmpMiss'); cmpState.msOpen = 'cmpMiss'; $('#cmpMiss').outerHTML = cmpMissSelect(); return redrawTable(); }
    const map = { cmpSt: 'st', cmpVc: 'vc', cmpCl: 'cl', cmpSys: 'sys', cmpOwn: 'own' };
    if (map[t.id]) { cmpState[map[t.id]] = t.value; return redrawTable(); }
    if (t.matches('[data-cmp-all]')) { const rows = cmpRows(); rows.slice(0, cmpState.limit).forEach(r => (t.checked ? cmpState.sel.add(r.ciId) : cmpState.sel.delete(r.ciId))); cmpDrawTable(rows); return redrawBar(); }
    if (t.matches('[data-cmp-pick]')) { t.checked ? cmpState.sel.add(Number(t.dataset.cmpPick)) : cmpState.sel.delete(Number(t.dataset.cmpPick)); t.closest('tr').classList.toggle('is-picked', t.checked); return redrawBar(); }
    if (t.matches('[data-cmp-rule]')) cmpState.rulesDraft[Number(t.dataset.cmpRule)][t.dataset.f] = t.value;
  });
  mount.addEventListener('input', (e) => {
    const t = /** @type {HTMLInputElement} */ (e.target);
    if (t.id === 'cmpQ') { cmpState.q = t.value; clearTimeout(cmpBind.t); cmpBind.t = setTimeout(() => { uiSetHashParams({ q: cmpState.q.trim() }); redrawTable(); }, 250); }
    else if (t.id === 'cmpUq') {
      cmpState.uq = t.value; cmpState.ulimit = CMP_PAGE; clearTimeout(cmpBind.u);
      cmpBind.u = setTimeout(() => { $('#cmpUTable').innerHTML = cmpUnmatchedTable(cmpState.data); }, 250);
    }
    else if (t.matches('[data-cmp-rule]')) cmpState.rulesDraft[Number(t.dataset.cmpRule)][t.dataset.f] = t.value;
  });
  mount.addEventListener('click', (e) => { if (!/** @type {HTMLElement} */ (e.target).closest('[data-ms]')) cmpState.msOpen = ''; });
}
