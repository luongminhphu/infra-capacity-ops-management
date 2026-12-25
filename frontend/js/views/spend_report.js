/* =========================================================
   Chi phí & Hợp đồng IT — Tổng quan chi phí (kế hoạch ngân sách).
   Every number comes from POST spend/reports/budget, the same builder
   as the PDF and the Excel (backend/app/spend/report.py), so the three agree.
   ========================================================= */

const srState = { filters: null, report: null, steps: null, late: null, saved: [], error: null, bound: false, msOpen: '', cash: null };
const SR_OPEX_ST = [['planned', 'Dự kiến'], ['active', 'Đang hiệu lực'], ['renewed', 'Đã gia hạn'], ['stopped', 'Ngừng']];
const SR_CAPEX_ST = [['draft', 'Nháp'], ['approved', 'Đã duyệt'], ['in_progress', 'Đang triển khai'], ['closed', 'Đã đóng']];

function srDefaultFilters() {
  const cur = spState.meta.currentFiscalYear;
  return { fiscalYears: [cur, cur + 1], kind: 'all', categoryIds: [], vendorIds: [], costCenterIds: [],
    opexStatuses: ['planned', 'active', 'renewed'], capexStatuses: ['approved', 'in_progress', 'closed'],
    expiryFrom: null, expiryTo: null, amountMin: null, amountMax: null };
}

/* Filters live in the hash and are remembered per user (spFilterSync); only values that differ from the defaults are written. */
const SR_URL = [['fiscalYears', 'fy'], ['kind', 'kind'], ['categoryIds', 'cat'], ['vendorIds', 'ven'], ['costCenterIds', 'cc'],
  ['opexStatuses', 'ost'], ['capexStatuses', 'cst'], ['expiryFrom', 'from'], ['expiryTo', 'to'], ['amountMin', 'min'], ['amountMax', 'max']];
const SR_ST_OPTIONS = { opexStatuses: SR_OPEX_ST, capexStatuses: SR_CAPEX_ST };
const srSame = (a, b) => [...a].sort().join() === [...b].sort().join();
function srSave() {
  const d = srDefaultFilters(), f = srState.filters;
  spFilterSync('report', Object.fromEntries(SR_URL.map(([k, key]) => [key,
    Array.isArray(f[k]) ? (srSame(f[k], d[k]) ? '' : f[k].join(',')) : f[k] === d[k] || f[k] === null ? '' : String(f[k])])));
}
function srFromParams(p) {
  const f = srDefaultFilters();
  SR_URL.forEach(([k, key]) => {
    const raw = p.get(key);
    if (!raw) return;
    if (SR_ST_OPTIONS[k]) f[k] = raw.split(',').filter(x => SR_ST_OPTIONS[k].some(([v]) => v === x));
    else if (Array.isArray(f[k])) f[k] = raw.split(',').map(Number).filter(Number.isInteger);
    else if (k === 'kind') f[k] = ['all', 'opex', 'capex'].includes(raw) ? raw : f[k];
    else if (k === 'expiryFrom' || k === 'expiryTo') f[k] = /^\d{4}-\d\d-\d\d$/.test(raw) ? raw : null;
    else f[k] = Number.isFinite(Number(raw)) && Number(raw) >= 0 ? Number(raw) : null;
    if (Array.isArray(f[k]) && !f[k].length) f[k] = srDefaultFilters()[k];
  });
  return f;
}
/* "Đang lọc: …": what differs from the defaults, in words. */
function srFilterLabels(f) {
  const d = srDefaultFilters();
  return [
    !srSame(f.fiscalYears, d.fiscalYears) && `FY ${f.fiscalYears.join(', ')}`,
    f.kind !== d.kind && (f.kind === 'opex' ? 'Chỉ Opex' : 'Chỉ Capex'),
    f.categoryIds.length && `${f.categoryIds.length} loại chi phí`, f.vendorIds.length && `${f.vendorIds.length} nhà cung cấp`,
    f.costCenterIds.length && `${f.costCenterIds.length} trung tâm chi phí`,
    !srSame(f.opexStatuses, d.opexStatuses) && 'Trạng thái Opex', !srSame(f.capexStatuses, d.capexStatuses) && 'Trạng thái Capex',
    (f.expiryFrom || f.expiryTo) && `Hết hạn ${f.expiryFrom ? `từ ${spDate(f.expiryFrom)}` : ''} ${f.expiryTo ? `đến ${spDate(f.expiryTo)}` : ''}`.trim(),
    (f.amountMin !== null || f.amountMax !== null) && 'Khoảng số tiền',
  ].filter(Boolean);
}

const srShort = (v) => {
  if (v === null || v === undefined) return '—';
  if (v === 0) return '0 đ';
  return Math.abs(v) >= 1e9 ? `${(v / 1e9).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} tỷ đ`
    : `${(v / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} tr đ`;
};

async function srLoad() {
  const years = srState.filters.fiscalYears;
  const steps = api.spend.workflowSummary({ query: { fy: years.length === 1 ? years[0] : undefined } }).catch(() => null);   // absent on an older pod
  const late = api.spendContracts.countSteps().then(s => s.overdue).catch(() => null);      // every contract: an overdue instalment is due whatever the year filter
  try {
    srState.report = await api.spendReports.budgetJson({ body: srState.filters });
    srState.error = null;
  } catch (err) { srState.error = err.message; }
  srState.steps = await steps;
  srState.late = await late;
}

/* "Theo bước": open the Opex / Capex list filtered to one wizard step (same year when the filter has exactly one). */
function srGoStep(kind, key, label) {
  const years = srState.filters.fiscalYears, fy = years.length === 1 ? String(years[0]) : '';
  if (kind === 'opex') spState.stepLabel = label; else cpxState.stepLabel = label;
  location.hash = `#/budget/${kind}?${new URLSearchParams(Object.entries({ step: key, fy, ...(kind === 'opex' ? { status: 'open' } : {}) }).filter(([, v]) => v))}`;
}

function srStepsHtml() {
  const st = srState.steps;
  if (!st) return '';
  const col = (kind, title, list) => {
    const live = list.filter(s => s.count), zero = list.filter(s => !s.count);
    return `<div><h3 class="sr-steps-h">${title}</h3><ul class="sr-steps">${live.map(s => `<li><button class="btn btn-ghost btn-sm sr-step" type="button" data-sr-step="${kind}:${esc(s.key)}" data-label="${esc(s.label)}"><span>${esc(s.label)}</span><b class="num">${uiNumber(s.count)}</b></button></li>`).join('')}</ul>
      ${zero.length ? `<p class="muted-sub">${live.length ? '' : 'Không có dòng nào đang dừng ở bước nào. '}${uiNumber(zero.length)} bước không có khoản: ${esc(zero.map(s => s.label).join(', '))}.</p>` : ''}</div>`;
  };
  return spFold('Theo bước', [...st.opex, ...st.capex].reduce((n, s) => n + s.count, 0), `<p class="panel-sub">Số dòng đang dừng ở từng bước. Bấm một bước để mở danh sách đã lọc.</p>
    <div class="sr-steps-grid">${col('opex', 'Opex', st.opex)}${col('capex', 'Capex', st.capex)}</div>`, false, 'steps');
}

async function srLoadSaved() {
  try { srState.saved = await api.spendReports.listFilters(); } catch (err) { srState.saved = []; }
}

async function renderSpendOverview() {
  srState.filters = srFromParams(spFilterEnter('report', SR_URL.map(([, key]) => key)));
  await Promise.all([srLoad(), srLoadSaved()]);
  srRender();
  srBind();
}

/* ---------- Filters ---------- */
function srChecks(name, options, selected) {
  return options.map(([v, t]) => `<label class="finding-filter-item"><input type="checkbox" data-sr-check="${name}" value="${esc(v)}" ${selected.includes(v) ? 'checked' : ''}><span>${esc(t)}</span></label>`).join('');
}
const srMs = (id, label, options, selected) => uiMultiSelect(id, label, options.map(([value, text]) => ({ value, label: text })), selected, srState.msOpen === id);

/* Extra filters folded behind "Bộ lọc (n)": n = how many differ from the defaults. */
function srExtraCount(f) {
  const d = srDefaultFilters();
  return ['categoryIds', 'vendorIds', 'costCenterIds'].filter(k => f[k].length).length
    + ['opexStatuses', 'capexStatuses'].filter(k => [...f[k]].sort().join() !== [...d[k]].sort().join()).length
    + ['expiryFrom', 'expiryTo', 'amountMin', 'amountMax'].filter(k => f[k] !== null && f[k] !== '').length;
}

function srFiltersHtml() {
  const m = spState.meta, f = srState.filters, n = srExtraCount(f);
  const years = Array.from(new Set([...m.fiscalYears, m.currentFiscalYear + 2])).sort();
  const none = (what) => `<span class="muted-sub">Chưa có ${what}</span>`;
  return `<section class="panel sr-filters">
    <div class="sr-bar-top">
      ${srMs('srFy', 'Năm tài chính', years.map(y => [y, `FY ${y}`]), f.fiscalYears)}
      <div class="hm-views" role="group" aria-label="Phạm vi">${[['all', 'Opex + Capex'], ['opex', 'Chỉ Opex'], ['capex', 'Chỉ Capex']].map(([v, t]) =>
        `<button class="hm-view" type="button" data-sr-kind="${v}" aria-pressed="${f.kind === v}">${esc(t)}</button>`).join('')}</div>
      <span class="src-spacer"></span>
      <button class="btn btn-secondary btn-sm" type="button" data-spend-export="xlsx"><i data-lucide="sheet"></i>Xuất Excel</button>
      <button class="btn btn-secondary btn-sm" type="button" data-spend-export="pdf"><i data-lucide="file-text"></i>Xuất PDF</button>
    </div>
    ${spFilterChip(srFilterLabels(f))}
    <details class="sp-more sr-more"${n ? ' open' : ''}><summary>Lọc thêm${n ? ` <span class="n">${n}</span>` : ''}</summary>
      <p class="panel-sub">Bộ lọc áp dụng ngay khi đổi. Khoảng ngày hết hạn chỉ áp dụng cho Opex (Capex bị loại khi có khoảng ngày).</p>
      <div class="sr-grid">
        ${m.categories.length ? srMs('srCat', 'Loại chi phí', m.categories.map(c => [c.id, c.name]), f.categoryIds) : none('loại chi phí')}
        ${m.vendors.length ? srMs('srVen', 'Nhà cung cấp', m.vendors.map(v => [v.id, v.name]), f.vendorIds) : none('nhà cung cấp')}
        ${m.costCenters.length ? srMs('srCc', 'Trung tâm chi phí', m.costCenters.map(c => [c.id, `${c.code} — ${c.name}`]), f.costCenterIds) : none('trung tâm chi phí')}
        <div class="field"><span>Trạng thái Opex</span>${srChecks('opexStatuses', SR_OPEX_ST, f.opexStatuses)}</div>
        <div class="field"><span>Trạng thái Capex</span>${srChecks('capexStatuses', SR_CAPEX_ST, f.capexStatuses)}</div>
        <div class="field"><span>Hết hạn (Opex)</span>
          <div class="sr-range">
            <label><span>Từ</span><input data-date data-sr="expiryFrom" value="${esc(f.expiryFrom || '')}"></label>
            <label><span>Đến</span><input data-date data-sr="expiryTo" value="${esc(f.expiryTo || '')}"></label></div></div>
        <div class="field"><span>Số tiền sau VAT (đ)</span>
          <div class="sr-range">
            <label><span>Từ</span><input type="number" data-money min="0" step="1" data-sr="amountMin" value="${esc(f.amountMin ?? '')}"></label>
            <label><span>Đến</span><input type="number" data-money min="0" step="1" data-sr="amountMax" value="${esc(f.amountMax ?? '')}"></label></div></div>
      </div>
      <div class="sim-actions">
        <select data-sr-saved aria-label="Bộ lọc đã lưu"><option value="">Bộ lọc đã lưu…</option>${srState.saved.map(s => `<option value="${esc(s.id)}">${esc(s.name)}${s.shared ? ' (dùng chung)' : ''}${s.mine ? '' : ` — ${esc(s.owner)}`}</option>`).join('')}</select>
        <button class="btn btn-ghost btn-sm" type="button" data-sr-del-saved>Xoá bộ lọc đã chọn</button>
      </div>
      <div class="sim-actions">
        <input type="text" data-sr-name maxlength="100" placeholder="Tên bộ lọc" aria-label="Tên bộ lọc để lưu">
        <label class="finding-filter-item"><input type="checkbox" data-sr-shared><span>Dùng chung</span></label>
        <button class="btn btn-secondary btn-sm" type="button" data-sr-save>Lưu bộ lọc</button>
      </div>
    </details>
    <p class="criteria-status" id="srMsg" role="status"></p>
  </section>`;
}

function srReadFilters() {
  const f = srDefaultFilters();
  const mount = $('#spendMount');
  f.fiscalYears = uiMultiValues('srFy').map(Number);
  if (!f.fiscalYears.length) f.fiscalYears = srDefaultFilters().fiscalYears;
  [['srCat', 'categoryIds'], ['srVen', 'vendorIds'], ['srCc', 'costCenterIds']].forEach(([id, k]) => { f[k] = uiMultiValues(id).map(Number); });
  f.kind = srState.filters.kind;
  ['opexStatuses', 'capexStatuses'].forEach(k => {
    f[k] = Array.from(mount.querySelectorAll(`[data-sr-check="${k}"]:checked`)).map(i => i.value);
    if (!f[k].length) f[k] = srDefaultFilters()[k];
  });
  ['expiryFrom', 'expiryTo'].forEach(k => { f[k] = mount.querySelector(`[data-sr="${k}"]`).value || null; });
  ['amountMin', 'amountMax'].forEach(k => { const v = mount.querySelector(`[data-sr="${k}"]`).value; f[k] = v === '' ? null : Number(v); });
  return f;
}

/* ---------- Report body ---------- */
function srBar(pct) {
  return `<span class="sr-bar" aria-hidden="true"><span style="width:${Math.max(0, Math.min(100, Number(pct) || 0))}%"></span></span> ${esc((pct ?? 0).toLocaleString('vi-VN'))}\u00a0%`;
}

/* Worst server level of the expiring Opex (spend/service.py::expiry_tone). */
function srStatus(r) {
  const by = {};
  r.expiringByQuarter.forEach(g => g.items.forEach(i => { by[i.tone] = (by[i.tone] || 0) + 1; }));
  return uiLevelStatus(by) || { cls: 'ok', text: UI_LEVELS.ok[1] };
}

/* The headline is the decision due (server order: overdue first, then expiring soon); the recorded totals and the compare follow. */
function srVerdictHtml() {
  const r = srState.report;
  if (!r || srState.error) return '';
  const status = srStatus(r);
  const head = (d) => `${d.title} (${srShort(d.amount)})`;
  const say = (d) => `${head(d)} → ${d.decision} · ${d.timeframe}`;
  const [top, ...rest] = r.decisions;
  const due = r.totals.count > 0 && top && top.cls !== 'warn';      // the decisions cover every year: an empty year does not lead with them
  const late = srState.late && srState.late.count ? srState.late : null;
  // The budget totals lead the points: a manager must see them without scrolling past the due list.
  const c = r.compare;
  const points = [`FY ${c.current.fiscalYear}: ${srShort(c.current.total)} · FY ${c.next.fiscalYear} đã ghi nhận: ${srShort(c.next.total)}`,
    ...(due ? [late ? `${head(top)}: ${top.decision}` : `${top.decision} · ${top.timeframe}`, ...rest.map(say)] : r.decisions.map(say))];
  const plan = '<a class="inline-link" href="#/budget/plan">Kế hoạch năm sau</a>';
  if (late) return spLinkVerdict('crit', r.scopeLabel,
    `${esc(uiNumber(late.count))} đợt thanh toán quá hạn, ${esc(spMoney(late.amount))}, ở ${late.codes.slice(0, 3).map(x => spRecLink('contracts', x)).join(', ')}${late.codes.length > 3 ? '…' : ''}.`,
    points, 'Kết luận chi phí', `<a class="inline-link" href="#/contracts/payments">Đợt quá hạn</a> · ${plan}`, 'Quá hạn');
  return spLinkVerdict(status.cls, r.scopeLabel,
    esc(due ? `Cần quyết định: ${head(top)}.` : `${r.totals.count ? 'Không có khoản nào quá hạn hay sắp hết hạn.' : 'Chưa ghi nhận khoản nào trong phạm vi này.'} Đã ghi nhận ${srShort(r.totals.total)} sau VAT.`),
    points, 'Kết luận chi phí', plan, { crit: 'Quá hạn', bad: 'Sắp hết hạn', warn: 'Sắp hết hạn', ok: 'Còn hạn' }[status.cls]);
}

function srIsFirstTime() {
  const r = srState.report;
  return !!r && !srState.error && r.totals.count === 0 && JSON.stringify(srState.filters) === JSON.stringify(srDefaultFilters());
}

/* ---------- Charts of the overview (MASTER §8) ---------- */
/* Year block as a bullet: bar = budget (Opex + Capex), tick = payment schedule, dark fill = paid. Newer fields are optional (older pod). */
function srYearsHtml(r) {
  // paid / schedule are whole items (server adds them to byYear only when itemScope is true); a vendor / category / amount filter shrinks only the budget bar
  const scoped = !!(r.execution && r.execution.itemScope);
  const ex = (y) => scoped && y.paid !== undefined ? y : null;
  const scale = Math.max(1, ...r.byYear.flatMap(y => [y.total, ex(y) ? ex(y).scheduled : 0, ex(y) ? ex(y).paid : 0]));
  const w = (v) => (v / scale * 100).toFixed(2);
  const idle = r.byYear.filter(y => !y.total && !(ex(y) && (ex(y).scheduled || ex(y).paid)));   // nothing to draw: one line instead of a blank bar
  const rows = r.byYear.filter(y => !idle.includes(y)).map(y => {
    const e = ex(y);
    const alt = `FY ${y.fiscalYear}: ngân sách ${uiMoney(y.total)}${e ? `, lịch thanh toán ${uiMoney(e.scheduled)}, đã trả ${uiMoney(e.paid)}` : ''}`;
    return `<div class="sr-year">
      <div class="sr-year-label">FY ${esc(y.fiscalYear)}</div>
      <div class="sr-bullet" role="img" aria-label="${esc(alt)}">
        <div class="sr-year-bars"><span class="sr-seg sr-opex" style="width:${w(y.opex)}%"></span><span class="sr-seg sr-capex" style="width:${w(y.capex)}%"></span></div>
        ${e ? `<span class="sr-paid" style="width:${w(e.paid)}%"></span>${e.scheduled ? `<span class="sr-sched" style="left:${w(e.scheduled)}%"></span>` : ''}` : ''}
      </div>
      <div class="sr-year-val num">${spMoney(y.total)}<span class="muted-sub">Opex ${srShort(y.opex)} · Capex ${srShort(y.capex)}</span>${e ? `<span class="muted-sub">Đã trả ${srShort(e.paid)} · lịch ${srShort(e.scheduled)}</span>` : ''}</div></div>`;
  }).join('');
  const hasEx = r.byYear.some(ex);
  return `<div class="sr-legend"><span><i class="sr-dot sr-opex"></i>Ngân sách Opex</span><span><i class="sr-dot sr-capex"></i>Ngân sách Capex</span>${hasEx ? '<span><i class="sr-key sr-key-sched"></i>Lịch thanh toán</span><span><i class="sr-key sr-key-paid"></i>Đã trả</span>' : ''}</div>
    ${hasEx ? '<p class="panel-sub">Đã trả / lịch: phân theo phần năm của khoản.</p>' : ''}
    ${r.execution && r.execution.itemScope === false ? '<p class="panel-sub">Đang lọc theo loại / NCC / số tiền: thanh chỉ còn ngân sách, vì đã trả và lịch tính theo cả khoản.</p>' : ''}
    ${rows || '<p class="empty-note">Không có dữ liệu.</p>'}
    ${idle.length && rows ? `<p class="muted-sub">${esc(idle.map(y => `FY ${y.fiscalYear}`).join(', '))}: chưa có khoản nào.</p>` : ''}`;
}

/* Heatmap of Opex expiring by category group x month (quarter past 18 months). Cells shaded by share of the largest cell
   (--chart-seq-1…5, ink per level in CSS); a plain table, so it reads with a screen reader. At <= 480 px the transposed copy shows. */
function srExpiryHtml(m) {
  if (!m || !m.rows || !m.rows.length) return '';
  const cols = m.columns, rows = m.rows, quarterly = m.granularity === 'quarter';
  const max = Math.max(1, ...rows.flatMap(g => g.cells.map(c => c.total)));
  const level = (v) => Math.min(5, Math.max(1, Math.ceil(5 * v / max)));      // share of the largest cell: the largest is always the darkest
  const cell = (c, g, col) => c.total > 0
    ? `<td class="num sr-hm sr-hm-${level(c.total)}" title="${esc(`${g} · ${col}: ${c.count} khoản · ${uiMoney(c.total)}`)}">${srShort(c.total).replace(/\sđ$/, '')}</td>` : '<td class="sr-hm"></td>';
  const sum = (c) => `<td class="num"><b>${c.total > 0 ? srShort(c.total).replace(/\sđ$/, '') : ''}</b></td>`;
  const qLabel = (k) => { const [fy, q] = String(k).split('-'); return `${q}/FY ${fy}`; };
  const head = [];       // wide table: two header tiers (fiscal quarter over month) unless the columns already are quarters
  for (let i = 0; i < cols.length;) {
    const c = cols[i];
    if (quarterly || !c.quarterKey) { head.push(`<th class="num"${quarterly ? '' : ' rowspan="2"'} scope="col">${esc(c.label)}</th>`); i++; continue; }
    let n = 0;
    while (i + n < cols.length && cols[i + n].quarterKey === c.quarterKey) n++;
    head.push(`<th class="num sr-hm-q" colspan="${n}" scope="colgroup">${esc(qLabel(c.quarterKey))}</th>`);
    i += n;
  }
  const months = quarterly ? '' : `<tr>${cols.filter(c => c.quarterKey).map(c => `<th class="num" scope="col">${esc(c.label)}</th>`).join('')}</tr>`;
  const wide = `<table class="data-table sr-hm-wide"><thead><tr><th${quarterly ? '' : ' rowspan="2"'} scope="col">Nhóm</th>${head.join('')}<th class="num"${quarterly ? '' : ' rowspan="2"'} scope="col">Tổng</th></tr>${months}</thead>
    <tbody>${rows.map(g => `<tr><th scope="row">${esc(g.label)}</th>${g.cells.map((c, i) => cell(c, g.label, cols[i].label)).join('')}${sum(g)}</tr>`).join('')}
    <tr class="sr-group"><th scope="row">Tổng</th>${m.totals.cells.map(sum).join('')}${sum(m.totals)}</tr></tbody></table>`;
  const tall = `<table class="data-table sr-hm-tall"><thead><tr><th scope="col">Thời điểm</th>${rows.map(g => `<th class="num" scope="col">${esc(g.label)}</th>`).join('')}<th class="num" scope="col">Tổng</th></tr></thead>
    <tbody>${cols.map((c, i) => m.totals.cells[i].total > 0 ? `<tr><th scope="row">${esc(c.label)}</th>${rows.map(g => cell(g.cells[i], g.label, c.label)).join('')}${sum(m.totals.cells[i])}</tr>` : '').join('')}
    <tr class="sr-group"><th scope="row">Tổng</th>${rows.map(sum).join('')}${sum(m.totals)}</tr></tbody></table>`;
  const scale = [1, 2, 3, 4, 5].map(n => `<i class="sr-hm-sw sr-hm-${n}"></i>`).join('');
  return spFold(`Opex hết hạn theo ${quarterly ? 'quý' : 'tháng'}`, rows.length, `<p class="panel-sub">Tổng tiền sau VAT (đồng) của khoản dự kiến / đang hiệu lực, theo loại và tháng hết hạn${quarterly ? ' (gộp theo quý vì cửa sổ dài hơn 18 tháng)' : ''}. Màu ô theo thang Ít → Nhiều ở chú giải; ô trống là không có khoản.</p>
    <div class="sr-legend"><span class="sr-hm-scale">Ít ${scale} Nhiều</span></div>
    <div class="table-scroll table-scroll-flat sr-hm-box">${wide}${tall}</div>`, false, 'heat');
}

/* Cash flow by month: paid (paid_at) + still scheduled (due_date), signed vs unsigned contracts. Too little of the budget has a payment
   schedule to draw a trustworthy picture below SR_CASH_MIN_PCT: say what to do instead. */
const SR_CASH_MIN_PCT = 20;
function srCashHtml(cf, noContract) {
  if (!cf || !cf.coverage) return '';
  const cov = cf.coverage, pct = Math.min(100, cov.pct || 0);   // pct can exceed 100 when the schedule is above the budget
  const wrap = (html) => spFold('Dòng tiền theo tháng', cov.itemsWithSchedule, html, false, 'cash');
  if (pct < SR_CASH_MIN_PCT || !cf.columns.some(c => c.paid || c.dueSigned || c.dueUnsigned)) {
    return wrap(`${uiEmpty(`Mới ${uiNumber(cov.itemsWithSchedule)} / ${uiNumber(cov.items)} khoản / dự án có lịch thanh toán (phủ ${uiNumber(pct, 1)}\u00a0% ngân sách), chưa đủ để vẽ dòng tiền. `
      + `Khai đợt thanh toán trong hợp đồng của từng khoản${noContract ? `; ${uiNumber(noContract)} khoản chưa có hợp đồng` : ''}.`)}`);
  }
  return wrap(`<p class="panel-sub">Theo lịch thanh toán đã khai: ${uiNumber(cov.itemsWithSchedule)} / ${uiNumber(cov.items)} khoản / dự án, phủ ${uiNumber(pct, 1)}\u00a0% ngân sách · theo ngày trả / ngày hạn của từng đợt.${cf.granularity === 'quarter' ? '' : ' Dải nền nhạt: tháng đã qua, phần còn lịch là đã quá hạn chưa trả.'}</p>
    <div class="sr-cash"><canvas id="srCash" role="img" aria-label="Dòng tiền theo tháng: đã trả, còn lịch của hợp đồng đã ký và chưa ký"></canvas></div>`);
}

/* Budget against what was paid and what is still scheduled, from the instalments of the cash flow (whole items, every year of the
   filter). Pure; null = nothing trustworthy to draw (older pod, or a schedule covering too little). `points` = running total per
   column: `paid` up to the column of today, where it is everything paid (also what has no date or a date typed ahead); then `plan` adds
   the unpaid instalments (overdue ones land right after today, those past the axis or without a date at the end). So the two lines
   end at "Đã trả" and at paid + everything scheduled, the steps of the waterfall. */
function srPlanView(ex) {
  const cf = ex && ex.cashflow, budget = ex ? ex.totals.budget : 0;
  if (!cf || !cf.current || !budget || !((cf.coverage || {}).pct >= SR_CASH_MIN_PCT)) return null;
  const sum = (k) => cf.columns.reduce((n, c) => n + c[k], 0);
  const paid = sum('paid'), signed = sum('dueSigned'), unsigned = sum('dueUnsigned'), used = paid + signed + unsigned, rest = budget - used;
  const col = (k) => cf.columns.find(c => c.key === k), axis = cf.columns.filter(c => !['before', 'after', 'none'].includes(c.key)), before = col('before');
  if (cf.current === 'before' || before.paid || before.dueSigned || before.dueUnsigned) axis.unshift(before);
  if (cf.current === 'after') axis.push(col('after'));      // years gone by: the solid line runs on to today
  const cur = axis.findIndex(c => c.key === cf.current);
  let acc = 0, due = 0, late = 0;      // late = unpaid instalments due before the column of today
  const points = axis.map((c, i) => {
    acc += c.paid; due += c.dueSigned + c.dueUnsigned;
    if (i < cur) late += c.dueSigned + c.dueUnsigned;
    return { label: c.label, paid: i < cur ? acc : i === cur ? paid : null, plan: i < cur ? null : i === cur ? paid : paid + due };
  });
  if (points[points.length - 1].plan !== used) points.push({ label: 'Hết lịch', paid: null, plan: used });
  const over = ex.scheduleOverLines || [];
  if (used === paid) points.forEach(p => { p.plan = null; });      // nothing left to pay
  const pct = (v) => uiNumber(v * 100 / budget, 0);
  return { budget, used, points, late,
    // the filter's years hold only a part of a multi-year item; one line over its budget is hidden by the headroom of the others
    wider: (ex.byYear || []).reduce((n, y) => n + y.budget, 0) !== budget,
    netted: rest >= 0 && over.length ? `${uiNumber(over.length)} khoản có lịch vượt ngân sách ${srShort(over.reduce((n, l) => n + l.over, 0))} đã bù trừ ở đây.` : '',
    title: rest < 0 ? `Đã trả và còn lịch ${srShort(used)}, vượt ngân sách ${srShort(-rest)}` : `Đã trả và còn lịch ${srShort(used)} trên ngân sách ${srShort(budget)}`,
    split: rest < 0 ? `Đã trả ${pct(paid)} % ngân sách, lịch còn lại vượt ${srShort(-rest)}` : `Đã trả ${pct(paid)} % ngân sách, ${pct(rest)} % chưa có lịch`,
    steps: [['Ngân sách', 0, budget], ['Đã trả', budget - paid, budget], ['Còn lịch, đã ký', budget - paid - signed, budget - paid],
      ['Còn lịch, chưa ký', rest, rest + unsigned], [rest < 0 ? 'Vượt ngân sách' : 'Chưa có lịch', Math.min(0, rest), Math.max(0, rest)]]
      .map(([label, lo, hi]) => ({ label, lo, hi, value: hi - lo })) };
}

function srPlanHtml(r) {
  const v = srPlanView(r.execution);
  if (!v) return '';
  const cov = r.execution.cashflow.coverage;
  const scope = r.execution.itemScope === false ? ' Đang lọc theo loại / NCC / số tiền: tiền ở đây vẫn tính theo cả khoản.' : v.wider ? ' Tính cả khoản nên gồm phần ngoài năm đã lọc.' : '';
  return `<section class="chart-grid exec-chart-grid">
    <article class="card chart-card"><div class="panel-title" role="heading" aria-level="2">${esc(v.title)}</div>
      <p class="panel-sub">Luỹ kế sau VAT của ${uiNumber(cov.items)} khoản / dự án thuộc ${esc(r.scopeLabel)}. Nét liền: đã trả; nét đứt: cộng các đợt còn lịch${v.late ? `, gồm ${esc(srShort(v.late))} quá hạn từ kỳ trước` : ''}. Đợt đã trả tính theo số trả thực.${scope}</p>
      <div class="chart-wrap"><canvas id="srPlanLine" role="img" aria-label="Luỹ kế đã trả và còn lịch so với ngân sách (đồng)"></canvas></div></article>
    <article class="card chart-card"><div class="panel-title" role="heading" aria-level="2">${esc(v.split)}</div>
      <p class="panel-sub">Trừ dần từ ngân sách của các khoản này; đã ký / chưa ký là của hợp đồng. "Chưa có lịch" chưa phải tiền dư: ${uiNumber(cov.items - cov.itemsWithSchedule)} khoản chưa khai đợt thanh toán. ${esc(v.netted)}</p>
      <div class="chart-wrap"><canvas id="srPlanFall" role="img" aria-label="Ngân sách chia theo đã trả, còn lịch và chưa có lịch (đồng)"></canvas></div></article>
  </section>`;
}

function srDrawPlan() {
  const line = $('#srPlanLine'), fall = $('#srPlanFall');
  if (!line) return;
  const v = srPlanView(srState.report.execution);
  const axes = (c, max) => ({ x: { ticks: { color: c.axis, maxRotation: 0, autoSkipPadding: 12 }, grid: { display: false } },
    y: { beginAtZero: true, suggestedMax: max, ticks: { color: c.axis, maxTicksLimit: 6, callback: (n) => srShort(n) }, grid: { color: c.grid } } });
  const base = { responsive: true, maintainAspectRatio: false, animation: false };
  const now = v.points.reduce((k, p, i) => (p.paid === null ? k : i), 0);
  const set = (label, data, color, extra) => ({ label, data: v.points.map(data), borderColor: color, backgroundColor: color, borderWidth: 2, borderDash: [], pointHitRadius: 8,
    pointRadius: (t) => (t.dataIndex === now ? 4 : 0), ...extra });
  srState.plan = [uiChart(line, () => { const c = chartPalette(); return {
    type: 'line',
    data: { labels: v.points.map(p => p.label), datasets: [
      set('Đã trả', p => p.paid, c.series[0], { fill: true, backgroundColor: chartAlpha(c.series[0], .12), pointBackgroundColor: c.series[0] }),
      ...(v.points.some(p => p.plan !== null) ? [set('Đã trả + còn lịch', p => p.plan, c.series[0], { borderDash: [6, 4], pointRadius: (t) => (t.dataIndex === v.points.length - 1 ? 4 : 0) })] : []),
      set('Ngân sách', () => v.budget, c.text, { pointRadius: 0, borderWidth: 1.5 })] },
    options: { ...base, interaction: { mode: 'index', intersect: false }, scales: axes(c, v.budget * 1.1),
      plugins: { legend: { position: 'bottom', labels: { color: c.text, usePointStyle: false, boxWidth: 28, boxHeight: 0 } }, tooltip: { callbacks: { label: (t) => `${t.dataset.label}: ${spMoney(t.parsed.y)}` } } } },
  }; }),
  uiChart(fall, () => { const c = chartPalette(); return {
    type: 'bar', plugins: [uiBarLabels(v.steps.map(x => srShort(x.value).replace(/\sđ$/, '')), c.text)],
    data: { labels: v.steps.map(x => x.label.split(/, | (?=lịch$|ngân sách$)/)), datasets: [{ label: 'Số tiền (đồng)', data: v.steps.map(x => [x.lo, x.hi]), tableData: v.steps.map(x => x.value),
      backgroundColor: [c.other, c.seq[3], c.seq[2], c.seq[1], c.deep], maxBarThickness: 56 }] },
    options: { ...base, layout: { padding: { top: 18 } },      // every step carries its value: no y scale to read
      scales: { x: { ticks: { color: c.axis, autoSkip: false, maxRotation: 0, font: { size: 11 } }, grid: { display: false } }, y: { display: false } },
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (t) => spMoney(v.steps[t.dataIndex].value) } } } },
  }; })];
}

function srDrawCash() {
  const el = $('#srCash'), cf = srState.report && srState.report.execution && srState.report.execution.cashflow;
  if (!el || !cf) return;
  // "Trước" / "Sau" / "Chưa có hạn" stay at the ends, but only when something sits there
  const cols = cf.columns.filter(x => !['before', 'after', 'none'].includes(x.key) || x.paid || x.dueSigned || x.dueUnsigned);
  const ym = uiTodayVn().slice(0, 7);
  const past = (i) => cols[i].key === 'before' || (/^\d{4}-\d\d$/.test(cols[i].key) && cols[i].key < ym);   // quarters have no single month: never marked
  const overdueBand = (c) => ({ id: 'srOverdue', beforeDatasetsDraw(ch) {
    const { ctx, chartArea: a, scales: { x } } = ch, step = a.width / cols.length;
    ctx.save(); ctx.fillStyle = c.grid; ctx.globalAlpha = 0.45;      // past months: neutral, not a warning level
    cols.forEach((_, i) => { if (past(i)) ctx.fillRect(x.getPixelForValue(i) - step / 2, a.top, step, a.height); });
    ctx.restore();
  } });
  const set = (label, key, color) => ({ label, data: cols.map(x => x[key]), backgroundColor: color, stack: 'cash' });
  srState.cash = uiChart(el, () => { const c = chartPalette(); return {   // rebuilt on theme change, so the palette is read per draw
    type: 'bar', plugins: [overdueBand(c)],
    data: { labels: cols.map(x => x.label), datasets: [
      set('Đã trả', 'paid', c.series[0]), set('Còn lịch — HĐ đã ký', 'dueSigned', c.series[1]), set('Còn lịch — HĐ chưa ký', 'dueUnsigned', c.series[2])] },
    options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { labels: { color: c.text, boxWidth: 10 } },
        tooltip: { callbacks: { label: (t) => `${t.dataset.label}${t.datasetIndex > 0 && t.parsed.y && past(t.dataIndex) ? ' (đã quá hạn)' : ''}: ${spMoney(t.parsed.y)}`, footer: (ts) => `Tổng: ${spMoney(ts.reduce((a, t) => a + t.parsed.y, 0))}` } } },
      scales: { x: { stacked: true, ticks: { color: c.axis }, grid: { display: false } },
        y: { stacked: true, beginAtZero: true, ticks: { color: c.axis, maxTicksLimit: 6, callback: (v) => srShort(v) }, grid: { color: c.grid } } } },
  }; });
}

/* Lines whose payment schedule exceeds their budget: named, with a link to each (same level / words as the contract pages). */
function srOverHtml(lines) {
  if (!lines.length) return '';
  const item = (l) => `${l.kind === 'opex' ? 'Opex' : 'Capex'} ${spRefLink(l.code)} (+${spMoney(l.over)})`;
  return `<p class="panel-sub bk-wrap">${uiLevelPill('warn')} Lịch thanh toán hợp đồng vượt ngân sách: ${lines.slice(0, 3).map(item).join(', ')}${lines.length > 3 ? ` và ${lines.length - 3} khoản khác` : ''}.</p>`;
}

function srBodyHtml() {
  const r = srState.report;
  if (srState.error) return `${uiError(srState.error)}`;
  if (!r) return uiNote('Đang tải…');
  const c = r.compare, x = r.execution && r.execution.totals;     // absent from a pod of the previous release
  const overLines = (r.execution && r.execution.scheduleOverLines) || [];
  const delta = c.next.total === 0 ? 'Chưa có dữ liệu' : c.deltaText;
  const hasCapex = r.totals.capex > 0;   // no Capex in the block → no Capex column (and no "Capex 0 đ" line per row when stacked)
  const mc = (v, label) => `<td class="num${v ? '' : ' is-zero'}" data-label="${label}">${spMoney(v)}</td>`;   // is-zero: hidden in the stacked (< 600 px) card
  const cx = (v) => hasCapex ? mc(v, 'Capex') : '';
  const ox = (v) => hasCapex ? mc(v, 'Opex') : '';   // Opex = Tổng when there is no Capex: one column says it
  const cxHead = hasCapex ? '<th class="num">Opex</th><th class="num">Capex</th>' : '';
  const cats = r.byCategory.map(x => `<tr><td>${esc(x.category)}</td><td class="num" data-label="Dòng">${esc(x.count)}</td>${ox(x.opex)}${cx(x.capex)}<td class="num" data-label="Tổng"><b>${spMoney(x.total)}</b></td><td data-label="Tỷ trọng">${srBar(x.sharePct)}</td></tr>`).join('');
  const quarters = r.expiringByQuarter.map(g => `<tr class="sr-group"><td colspan="5"><b>${esc(g.label)}</b> · ${esc(g.count)} khoản · ${spMoney(g.total)}</td></tr>` +
    g.items.map(i => `<tr data-sp-goto-row="${esc(i.code)}" class="sp-row" tabindex="0"><td><b>${esc(i.code)}</b></td><td class="wrap" data-label="Dịch vụ"><div>${esc(i.title)}<span class="muted-sub">${esc(i.vendor)}</span></div></td>
      <td data-label="Hết hạn">${spDate(i.endDate)}</td><td data-label="Còn">${spPill(i.tone, i.daysLeft < 0 ? `Quá ${-i.daysLeft} ngày` : `${i.daysLeft} ngày`)}</td>
      <td class="num" data-label="Sau VAT">${spMoney(i.amountGross)}</td></tr>`).join('')).join('');
  const fromCapex = r.fromCapex.items.map(i => `<tr data-sp-goto-row="${esc(i.code)}" class="sp-row" tabindex="0"><td><b>${esc(i.code)}</b></td><td class="wrap" data-label="Gia hạn">${esc(i.title)}</td><td data-label="FY">FY ${esc(i.fiscalYear)}</td><td data-label="Dự án">${esc(i.capexCode || '—')}</td><td data-label="Trạng thái">${spStatus(i.status === 'planned' || i.notStarted ? 'na' : 'ok', i.statusLabel)}</td><td class="num" data-label="Sau VAT">${spMoney(i.amountGross)}${i.split ? '<span class="muted-sub">phần năm</span>' : ''}</td></tr>`).join('');
  const vendors = r.topVendors.map((v, i) => `<tr><td class="wrap">${i + 1}. ${esc(v.vendor)}<span class="muted-sub">${esc(v.count)} dòng${hasCapex ? ` · Opex ${srShort(v.opex)} · Capex ${srShort(v.capex)}` : ''}</span></td><td class="num" data-label="Tổng"><b>${spMoney(v.total)}</b></td><td data-label="Tỷ trọng">${srBar(v.sharePct)}</td></tr>`).join('');
  const vo = r.vendorsOther, shareOf = (v) => r.totals.total ? v * 100 / r.totals.total : 0;
  const vendorExtra = (label, total) => `<tr class="sr-other"><td>${esc(label)}</td><td class="num" data-label="Tổng"><b>${spMoney(total)}</b></td><td data-label="Tỷ trọng">${srBar(shareOf(total))}</td></tr>`;
  const vendorMore = vo ? (vo.vendors > 0 ? vendorExtra(`Khác (${uiNumber(vo.vendors)} NCC)`, vo.total - vo.unassigned) : '') + (vo.unassigned > 0 ? vendorExtra('Chưa gán NCC', vo.unassigned) : '') : '';
  const empty = (n) => uiEmptyRow(n, 'Không có dòng nào theo bộ lọc.');
  const expiring = r.expiringByQuarter.reduce((n, g) => n + g.count, 0);
  return `
    ${quarters ? `<section class="panel sr-due"><div class="panel-title" role="heading" aria-level="2">Khoản quá hạn và sắp hết hạn (${uiNumber(expiring)}) ${uiInfo('Khoản dự kiến / đang hiệu lực, hết hạn từ 90 ngày trước đến 12 tháng tới (hoặc theo khoảng ngày đã lọc). Bấm một dòng để mở khoản.', 'Khoản nào có trong danh sách')}</div>
      <div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Mã</th><th>Dịch vụ</th><th>Hết hạn</th><th>Còn</th><th class="num">Sau VAT</th></tr></thead><tbody>${quarters}</tbody></table></div></section>` : ''}
    ${uiKpiStrip([
      { label: `FY ${c.current.fiscalYear}`, valueHtml: srShort(c.current.total), sub: `Opex ${srShort(c.current.opex)} · Capex ${srShort(c.current.capex)}` },
      { label: `FY ${c.next.fiscalYear} · đã ghi nhận`, valueHtml: srShort(c.next.total), subHtml: `So với năm nay: <b class="${(c.deltaOpexPct || 0) > 10 ? 'tone-warn' : ''}">${esc(delta)}</b>${c.inFilter ? '' : ' (năm không nằm trong bộ lọc)'}<br><a class="inline-link" href="#/budget/plan">Xem kế hoạch</a>` },
      ...(r.fromCapex.count ? [{ label: 'Opex phát sinh từ Capex', valueHtml: srShort(r.fromCapex.total), sub: `${r.fromCapex.count} khoản gia hạn trong các năm đã lọc`, tip: 'Khoản Opex (thường là gia hạn bảo hành, bảo trì) sinh ra từ một dự án Capex trong các năm đã lọc.' }] : []),
      ...(x ? [
        { label: 'Lịch thanh toán hợp đồng', valueHtml: srShort(x.scheduled), sub: `${uiNumber(x.contracts)} hợp đồng · ${uiNumber(x.signed)} đã ký${x.noSchedule ? ` · ${uiNumber(x.noSchedule)} chưa khai đợt` : ''}`,
          status: overLines.length ? { cls: 'warn', text: UI_LEVELS.warn[1] } : null,
          tip: 'Tổng các đợt thanh toán đã khai trong hợp đồng (gồm cả hợp đồng chưa ký) của các khoản Opex / dự án Capex thuộc năm tài chính đã lọc.' },
        { label: 'Đã thanh toán', valueHtml: srShort(x.paid), sub: `${x.note && x.level !== 'na' && x.level !== 'warn' ? `${x.note} · ` : ''}trên ngân sách ${srShort(x.budget)} của các khoản này`,
          status: ['bad', 'crit'].includes(x.level) ? { cls: x.level, text: UI_LEVELS[x.level][1] } : null,   // within budget says nothing about overdue instalments; a schedule over budget belongs to the schedule cell
          tip: 'Tiền đã trả cho các khoản thuộc năm tài chính đã lọc (phân theo phần năm của khoản), so với ngân sách đầy đủ của các khoản đó — hợp đồng gắn cả dự án Capex, không theo từng hạng mục.' },
      ] : []),
    ])}
    ${srOverHtml(overLines)}
    ${srPlanHtml(r)}
    ${srStepsHtml()}
    ${spFold('Theo năm tài chính và nhà cung cấp', r.topVendors.length, `<div class="sr-two">
      <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo năm tài chính</div>
        ${srYearsHtml(r)}</section>
      <section class="panel"><div class="panel-title" role="heading" aria-level="2">Nhà cung cấp lớn nhất</div>
        ${r.top3SharePct !== undefined && r.topVendors.length ? `<p class="panel-sub">3 nhà cung cấp lớn nhất chiếm ${uiNumber(r.top3SharePct, 1)}\u00a0% tổng.</p>` : ''}
        <div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-inline"><thead><tr><th>Nhà cung cấp</th><th class="num">Tổng</th><th>Tỷ trọng</th></tr></thead><tbody>${vendors || vendorMore ? vendors + vendorMore : empty(3)}</tbody></table></div></section>
    </div>`, true, 'years')}
    ${srCashHtml(r.execution && r.execution.cashflow, x && x.noContract)}
    ${spFold('Theo loại chi phí', r.byCategory.length, `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-inline"><thead><tr><th>Loại</th><th class="num">Dòng</th>${cxHead}<th class="num">Tổng</th><th>Tỷ trọng</th></tr></thead><tbody>${cats || empty(4 + 2 * hasCapex)}</tbody></table></div>`, false, 'cats')}
    ${srExpiryHtml(r.expiryMatrix)}
    ${fromCapex ? spFold('Opex phát sinh từ Capex', r.fromCapex.items.length, `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Mã Opex</th><th>Gia hạn</th><th>FY</th><th>Dự án</th><th>Trạng thái</th><th class="num">Sau VAT</th></tr></thead><tbody>${fromCapex}</tbody></table></div>`, false, 'capex') : ''}
    ${r.rowsTotal > r.rows.length ? `<p class="muted-sub">Màn hình hiển thị số tổng hợp; danh sách đủ ${r.rowsTotal} dòng có trong file Excel.</p>` : ''}`;
}

function srRender() {
  (srState.plan || []).forEach(h => h.destroy()); srState.plan = null;
  if (srState.cash) { srState.cash.destroy(); srState.cash = null; }
  if (srIsFirstTime()) {
    $('#spendMount').innerHTML = `<section class="panel">${uiEmpty('Chưa có Opex / Capex nào để tổng hợp. Nhập từ file Excel đang quản lý hoặc thêm từng khoản.',
      spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-sp-import="opex"><i data-lucide="upload"></i>Nhập Excel</button> <a class="btn btn-secondary btn-sm" href="#/budget/opex">Thêm khoản</a>' : '')}</section>`;
  } else {
    const open = $$('#srBody details[data-fold][open]').map(d => d.dataset.fold);      // a filter change keeps the blocks in use open
    $('#spendMount').innerHTML = `${srVerdictHtml()}${uiPhoneFold(srFiltersHtml(), { active: srFilterLabels(srState.filters).length })}<div id="srBody">${srBodyHtml()}</div>`;
    open.forEach(k => { const d = $(`#srBody details[data-fold="${k}"]`); if (d) d.open = true; });
    srDrawPlan();
    srDrawCash();
  }
  refreshIcons();
}

function srMsg(text, ok) {
  const el = $('#srMsg');
  if (!el) return;
  el.classList.add('criteria-status');
  uiSetStatus(el, text, text ? (ok ? 'ok' : 'error') : '');
}

/* ---------- Export (also used by the report centre) ---------- */
async function spendExport(kind, btn) {
  const filters = (appState.view === 'spend' && spState.sub === 'overview' && $('#srFy')) ? srReadFilters() : {};
  if (btn) btn.disabled = true;
  try {
    await ({ pdf: api.spendReports.budgetPdfPost, xlsx: api.spendReports.budgetXlsxPost })[kind].download(
      { body: kind === 'pdf' && typeof reportAiOn === 'function' && reportAiOn() ? { ...filters, ai: true } : filters },
      `ke-hoach-ngan-sach.${kind}`);
  } catch (err) {
    if ($('#srMsg')) srMsg(err.message); else uiFail('Chưa xuất được báo cáo ngân sách', err, () => spendExport(kind, btn));
  } finally { if (btn) btn.disabled = false; }
}
// [data-spend-export] clicks are delegated in routes.js (the Reports page works before this file loads).

async function srApply() { srSave(); await srLoad(); srRender(); }

function srBind() {
  if (srState.bound) return;
  srState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('click', async (e) => {
    if (!(appState.view === 'spend' && spState.sub === 'overview')) return;
    const t = (s) => e.target.closest(s);
    if (t('[data-sr-kind]')) {
      srState.filters = { ...srReadFilters(), kind: t('[data-sr-kind]').dataset.srKind };
      await srApply();
    } else if (t('[data-sp-filter-clear]')) {
      srState.filters = srDefaultFilters(); await srApply();
    } else if (t('[data-sr-save]')) {
      const name = mount.querySelector('[data-sr-name]').value.trim();
      if (!name) { srMsg('Nhập tên bộ lọc.'); return; }
      try {
        await api.spendReports.saveFilter({ body: { name, filters: srReadFilters(),
          shared: mount.querySelector('[data-sr-shared]').checked } });
        await srLoadSaved(); srState.filters = srReadFilters(); srSave(); srRender(); srMsg(`Đã lưu bộ lọc “${name}”.`, true);
      } catch (err) { srMsg(err.message); }
    } else if (t('[data-sr-del-saved]')) {
      const id = mount.querySelector('[data-sr-saved]').value;
      if (!id) { srMsg('Chọn một bộ lọc đã lưu.'); return; }
      try { await api.spendReports.deleteFilter(id); await srLoadSaved(); srRender(); srMsg('Đã xoá bộ lọc.', true); }
      catch (err) { srMsg(err.message); }
    } else if (t('[data-sr-step]')) {
      const b = t('[data-sr-step]'), [kind, key] = b.dataset.srStep.split(':');
      srGoStep(kind, key, b.dataset.label);
    } else if (t('[data-sp-ref]')) {
      spHandleRef(e);
    } else {
      const row = t('[data-sp-goto-row]');
      if (row) location.hash = `#/budget/opex?code=${encodeURIComponent(row.dataset.spGotoRow)}`;
    }
  });
  mount.addEventListener('change', async (e) => {
    const ms = e.target.closest('#srFy, #srCat, #srVen, #srCc');   // every filter box applies at once; keep an open menu open
    if (ms || e.target.closest('[data-sr-check], [data-sr]')) {
      srState.filters = srReadFilters(); srState.msOpen = ms ? ms.id : '';
      await srApply(); srState.msOpen = '';
      return;
    }
    const sel = e.target.closest('[data-sr-saved]');
    if (!sel || !sel.value) return;
    const s = srState.saved.find(x => String(x.id) === sel.value);
    if (!s) return;
    srState.filters = { ...srDefaultFilters(), ...s.filters };
    await srApply();
    const again = $('[data-sr-saved]'); if (again) again.value = String(s.id);
    srMsg(`Đang dùng bộ lọc “${s.name}”.`, true);
  });
  mount.addEventListener('keydown', (e) => {
    const row = e.target.closest('[data-sp-goto-row]');
    if (row && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); location.hash = `#/budget/opex?code=${encodeURIComponent(row.dataset.spGotoRow)}`; }
  });
}
