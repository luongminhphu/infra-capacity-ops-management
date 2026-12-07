/* =========================================================
   Chi phí & Hợp đồng IT — Tổng quan chi phí (kế hoạch ngân sách).
   Every number comes from POST /api/spend/reports/budget, the same builder
   as the PDF and the Excel (backend/app/spend/report.py), so the three agree.
   ========================================================= */

const srState = { filters: null, report: null, steps: null, saved: [], error: null, bound: false, msOpen: '' };
const SR_OPEX_ST = [['planned', 'Dự kiến'], ['active', 'Đang hiệu lực'], ['renewed', 'Đã gia hạn'], ['stopped', 'Ngừng']];
const SR_CAPEX_ST = [['draft', 'Nháp'], ['approved', 'Đã duyệt'], ['in_progress', 'Đang triển khai'], ['closed', 'Đã đóng']];

function srDefaultFilters() {
  const cur = spState.meta.currentFiscalYear;
  return { fiscalYears: [cur, cur + 1], kind: 'all', categoryIds: [], vendorIds: [], costCenterIds: [],
    opexStatuses: ['planned', 'active', 'renewed'], capexStatuses: ['approved', 'in_progress', 'closed'],
    expiryFrom: null, expiryTo: null, amountMin: null, amountMax: null };
}

const srShort = (v) => {
  if (v === null || v === undefined) return '—';
  if (v === 0) return '0 đ';
  return Math.abs(v) >= 1e9 ? `${(v / 1e9).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} tỷ đ`
    : `${(v / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} tr đ`;
};

async function srLoad() {
  const years = srState.filters.fiscalYears;
  const steps = apiRequest(`/spend/workflow/summary${years.length === 1 ? `?fy=${encodeURIComponent(years[0])}` : ''}`).catch(() => null);   // absent on an older pod
  try {
    srState.report = await apiRequest('/spend/reports/budget', { method: 'POST', body: JSON.stringify(srState.filters) });
    srState.error = null;
  } catch (err) { srState.error = err.message; }
  srState.steps = await steps;
}

/* "Theo bước": open the Opex / Capex list filtered to one wizard step (same year when the filter has exactly one). */
function srGoStep(kind, key, label) {
  const years = srState.filters.fiscalYears, fy = years.length === 1 ? String(years[0]) : '';
  if (kind === 'opex') { Object.assign(spState.filter, { step: key, fy, status: 'open', page: 1 }); spState.stepLabel = label; }
  else { Object.assign(cpxState.filter, { step: key, fy, status: '' }); cpxState.stepLabel = label; }
  location.hash = `#/budget/${kind}`;
}

function srStepsHtml() {
  const st = srState.steps;
  if (!st) return '';
  const col = (kind, title, list) => `<div><h3 class="sr-steps-h">${title}</h3><ul class="sr-steps">${list.map(s => `<li><button class="btn btn-ghost btn-sm sr-step" type="button" data-sr-step="${kind}:${esc(s.key)}" data-label="${esc(s.label)}"${s.count ? '' : ' disabled'}><span>${esc(s.label)}</span><b class="num">${uiNumber(s.count)}</b></button></li>`).join('')}</ul></div>`;
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo bước</div>
    <p class="panel-sub">Số dòng đang dừng ở từng bước. Bấm một bước để mở danh sách đã lọc.</p>
    <div class="sr-steps-grid">${col('opex', 'Opex', st.opex)}${col('capex', 'Capex', st.capex)}</div></section>`;
}

async function srLoadSaved() {
  try { srState.saved = await apiRequest('/spend/reports/filters'); } catch (err) { srState.saved = []; }
}

async function renderSpendOverview() {
  if (!srState.filters) srState.filters = srDefaultFilters();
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
      <button class="btn btn-secondary btn-sm" type="button" data-spend-export="xlsx"><i data-lucide="sheet"></i>Excel</button>
      <button class="btn btn-primary btn-sm" type="button" data-spend-export="pdf"><i data-lucide="file-text"></i>PDF</button>
    </div>
    <details class="sp-more sr-more"${n ? ' open' : ''}><summary>Bộ lọc${n ? ` <span class="n">${n}</span>` : ''}</summary>
      <p class="panel-sub">Khoảng ngày hết hạn chỉ áp dụng cho Opex (Capex bị loại khi có khoảng ngày).</p>
      <div class="sr-grid">
        ${m.categories.length ? srMs('srCat', 'Loại chi phí', m.categories.map(c => [c.id, c.name]), f.categoryIds) : none('loại chi phí')}
        ${m.vendors.length ? srMs('srVen', 'Nhà cung cấp', m.vendors.map(v => [v.id, v.name]), f.vendorIds) : none('nhà cung cấp')}
        ${m.costCenters.length ? srMs('srCc', 'Trung tâm chi phí', m.costCenters.map(c => [c.id, `${c.code} — ${c.name}`]), f.costCenterIds) : none('trung tâm chi phí')}
        <div class="field"><span>Trạng thái Opex</span>${srChecks('opexStatuses', SR_OPEX_ST, f.opexStatuses)}</div>
        <div class="field"><span>Trạng thái Capex</span>${srChecks('capexStatuses', SR_CAPEX_ST, f.capexStatuses)}</div>
        <div class="field"><span>Hết hạn (Opex)</span>
          <input data-date data-sr="expiryFrom" value="${esc(f.expiryFrom || '')}" aria-label="Hết hạn từ ngày">
          <input data-date data-sr="expiryTo" value="${esc(f.expiryTo || '')}" aria-label="Hết hạn đến ngày"></div>
        <div class="field"><span>Số tiền sau VAT (đ)</span>
          <input type="number" min="0" step="1" data-sr="amountMin" value="${esc(f.amountMin ?? '')}" placeholder="Từ" aria-label="Số tiền từ">
          <input type="number" min="0" step="1" data-sr="amountMax" value="${esc(f.amountMax ?? '')}" placeholder="Đến" aria-label="Số tiền đến"></div>
      </div>
      <div class="sim-actions">
        <button class="btn btn-primary btn-sm" type="button" data-sr-apply>Áp dụng</button>
        <button class="btn btn-ghost btn-sm" type="button" data-sr-reset>Đặt lại</button>
        <span class="src-spacer"></span>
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
  return `<span class="sr-bar" aria-hidden="true"><span style="width:${Math.max(0, Math.min(100, Number(pct) || 0))}%"></span></span> ${esc((pct ?? 0).toLocaleString('vi-VN'))}%`;
}

/* Opex expiring within 12 months: total and count. */
function srSoon(r) {
  return r.expiringByQuarter.reduce((a, g) => ({ soon: a.soon + g.total, soonN: a.soonN + g.count }), { soon: 0, soonN: 0 });
}

function srVerdictHtml() {
  const r = srState.report;
  if (!r || srState.error) return '';
  const { soonN } = srSoon(r);
  const points = r.decisions.map(d => `${d.title} (${uiMoney(d.amount)}) → ${d.decision} · ${d.timeframe}`);
  return uiVerdict(soonN ? 'warn' : 'ok', `${r.scopeLabel} · ${uiNumber(r.totals.count)} dòng · trước VAT ${uiMoney(r.totals.net)}`, r.headline,
    points.length ? points : [soonN ? `Quyết định gia hạn / ngừng ${soonN} khoản hết hạn trong 12 tháng.` : 'Không có khoản nào cần quyết định trong phạm vi lọc.']);
}

function srIsFirstTime() {
  const r = srState.report;
  return !!r && !srState.error && r.totals.count === 0 && JSON.stringify(srState.filters) === JSON.stringify(srDefaultFilters());
}

function srBodyHtml() {
  const r = srState.report;
  if (srState.error) return `${uiError(srState.error)}`;
  if (!r) return uiNote('Đang tải…');
  const c = r.compare, x = r.execution && r.execution.totals;     // absent from a pod of the previous release
  const paidByYear = Object.fromEntries(((r.execution && r.execution.byYear) || []).map(y => [y.fiscalYear, y]));
  const { soon, soonN } = srSoon(r);
  const delta = c.next.total === 0 ? 'Chưa có dữ liệu' : c.deltaPct === null ? '—' : `${c.deltaPct > 0 ? '+' : ''}${c.deltaPct.toLocaleString('vi-VN')}%`;
  const maxYear = Math.max(1, ...r.byYear.map(y => y.total));
  const years = r.byYear.map(y => `<div class="sr-year">
      <div class="sr-year-label">FY ${esc(y.fiscalYear)}</div>
      <div class="sr-year-bars" aria-hidden="true">
        <span class="sr-seg sr-opex" style="width:${(y.opex / maxYear * 100).toFixed(2)}%"></span><span class="sr-seg sr-capex" style="width:${(y.capex / maxYear * 100).toFixed(2)}%"></span>
      </div>
      <div class="sr-year-val num">${spMoney(y.total)}<span class="muted-sub">Opex ${srShort(y.opex)} · Capex ${srShort(y.capex)}</span>${paidByYear[y.fiscalYear] ? `<span class="muted-sub">Đã trả ${srShort(paidByYear[y.fiscalYear].paid)} · lịch ${srShort(paidByYear[y.fiscalYear].scheduled)}</span>` : ''}</div></div>`).join('');
  const cats = r.byCategory.map(x => `<tr><td>${esc(x.category)}</td><td class="num">${esc(x.count)}</td><td class="num">${spMoney(x.opex)}</td><td class="num">${spMoney(x.capex)}</td><td class="num"><b>${spMoney(x.total)}</b></td><td>${srBar(x.sharePct)}</td></tr>`).join('');
  const quarters = r.expiringByQuarter.map(g => `<tr class="sr-group"><td colspan="5"><b>${esc(g.label)}</b> · ${esc(g.count)} khoản · ${spMoney(g.total)}</td></tr>` +
    g.items.map(i => `<tr data-sp-goto-row="${esc(i.code)}" class="sp-row" tabindex="0"><td><b>${esc(i.code)}</b></td><td class="wrap">${esc(i.title)}<span class="muted-sub">${esc(i.vendor)}</span></td>
      <td>${spDate(i.endDate)}</td><td>${spPill(i.daysLeft < 0 ? 'crit' : i.daysLeft <= 30 ? 'bad' : i.daysLeft <= 90 ? 'warn' : 'ok', i.daysLeft < 0 ? `Quá ${-i.daysLeft} ngày` : `${i.daysLeft} ngày`)}</td>
      <td class="num">${spMoney(i.amountGross)}</td></tr>`).join('')).join('');
  const fromCapex = r.fromCapex.items.map(i => `<tr data-sp-goto-row="${esc(i.code)}" class="sp-row" tabindex="0"><td><b>${esc(i.code)}</b></td><td class="wrap">${esc(i.title)}</td><td>FY ${esc(i.fiscalYear)}</td><td>${esc(i.capexCode || '—')}</td><td>${spPill(i.status === 'planned' ? 'na' : 'ok', i.statusLabel)}</td><td class="num">${spMoney(i.amountGross)}</td></tr>`).join('');
  const vendors = r.topVendors.map((v, i) => `<tr><td>${i + 1}</td><td>${esc(v.vendor)}</td><td class="num">${esc(v.count)}</td><td class="num">${spMoney(v.opex)}</td><td class="num">${spMoney(v.capex)}</td><td class="num"><b>${spMoney(v.total)}</b></td><td>${srBar(v.sharePct)}</td></tr>`).join('');
  const empty = (n) => uiEmptyRow(n, 'Không có dòng nào theo bộ lọc.');
  return `
    ${uiKpiStrip([
      { label: `FY ${c.current.fiscalYear}`, valueHtml: srShort(c.current.total), sub: `Opex ${srShort(c.current.opex)} · Capex ${srShort(c.current.capex)}` },
      { label: `FY ${c.next.fiscalYear}`, valueHtml: srShort(c.next.total), subHtml: `So với năm nay: <b class="${(c.deltaPct || 0) > 10 ? 'tone-warn' : ''}">${esc(delta)}</b>${c.inFilter ? '' : ' (năm không nằm trong bộ lọc)'}` },
      { label: 'Opex hết hạn trong 12 tháng', valueHtml: srShort(soon), sub: `${soonN} khoản cần quyết định gia hạn / ngừng`, status: uiLevelStatus({ warn: soonN }) || { cls: 'ok', text: UI_LEVELS.ok[1] } },
      { label: 'Opex phát sinh từ Capex', valueHtml: srShort(r.fromCapex.total), sub: `${r.fromCapex.count} khoản gia hạn trong các năm đã lọc`, tip: 'Khoản Opex (thường là gia hạn bảo hành, bảo trì) sinh ra từ một dự án Capex trong các năm đã lọc.' },
      ...(x ? [
        { label: 'Lịch thanh toán hợp đồng', valueHtml: srShort(x.scheduled), sub: `${uiNumber(x.contracts)} hợp đồng · ${uiNumber(x.signed)} đã ký${x.noSchedule ? ` · ${uiNumber(x.noSchedule)} chưa khai đợt` : ''}`,
          tip: 'Tổng các đợt thanh toán đã khai trong hợp đồng (gồm cả hợp đồng chưa ký) của các khoản Opex / dự án Capex thuộc năm tài chính đã lọc.' },
        { label: 'Đã thanh toán', valueHtml: srShort(x.paid), sub: `${x.note && x.level !== 'na' ? `${x.note} · ` : ''}trên ngân sách ${srShort(x.budget)} của các khoản này`,
          status: x.level === 'na' ? null : { cls: x.level, text: UI_LEVELS[x.level][1] },
          tip: 'Tiền đã trả cho các khoản thuộc năm tài chính đã lọc (theo năm của khoản, không theo ngày trả), so với ngân sách đầy đủ của các khoản đó — hợp đồng gắn cả dự án Capex, không theo từng hạng mục.' },
      ] : []),
    ])}
    ${srStepsHtml()}
    <div class="sr-two">
      <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo năm tài chính</div>
        <div class="sr-legend"><span><i class="sr-dot sr-opex"></i>Opex</span><span><i class="sr-dot sr-capex"></i>Capex</span></div>
        ${years || '<p class="empty-note">Không có dữ liệu.</p>'}</section>
      <section class="panel"><div class="panel-title" role="heading" aria-level="2">Nhà cung cấp lớn nhất</div>
        <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>#</th><th>Nhà cung cấp</th><th class="num">Dòng</th><th class="num">Opex</th><th class="num">Capex</th><th class="num">Tổng</th><th>Tỷ trọng</th></tr></thead><tbody>${vendors || empty(7)}</tbody></table></div></section>
    </div>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo loại chi phí</div>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Loại</th><th class="num">Dòng</th><th class="num">Opex</th><th class="num">Capex</th><th class="num">Tổng</th><th>Tỷ trọng</th></tr></thead><tbody>${cats || empty(6)}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Opex hết hạn theo quý tài chính</div>
      <p class="panel-sub">Khoản dự kiến / đang hiệu lực thuộc các năm tài chính đã lọc, hết hạn từ 90 ngày trước đến 12 tháng tới (hoặc theo khoảng ngày đã lọc). Bấm một dòng để mở khoản.</p>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Mã</th><th>Dịch vụ</th><th>Hết hạn</th><th>Còn</th><th class="num">Sau VAT</th></tr></thead><tbody>${quarters || empty(5)}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Opex phát sinh từ Capex</div>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Mã Opex</th><th>Gia hạn</th><th>FY</th><th>Dự án</th><th>Trạng thái</th><th class="num">Sau VAT</th></tr></thead><tbody>${fromCapex || empty(6)}</tbody></table></div></section>
    ${r.rowsTotal > r.rows.length ? `<p class="muted-sub">Màn hình hiển thị số tổng hợp; danh sách đủ ${r.rowsTotal} dòng có trong file Excel.</p>` : ''}`;
}

function srRender() {
  if (srIsFirstTime()) {
    $('#spendMount').innerHTML = `<section class="panel">${uiEmpty('Chưa có Opex / Capex nào để tổng hợp. Nhập từ file Excel đang quản lý hoặc thêm từng khoản.',
      spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-sp-import="opex"><i data-lucide="upload"></i>Nhập Excel</button> <a class="btn btn-secondary btn-sm" href="#/budget/opex">Thêm khoản</a>' : '')}</section>`;
  } else {
    $('#spendMount').innerHTML = `${srVerdictHtml()}${srFiltersHtml()}<div id="srBody">${srBodyHtml()}</div>`;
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
    await uiDownload(`/api/spend/reports/budget.${kind}`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(kind === 'pdf' && typeof reportAiOn === 'function' && reportAiOn() ? { ...filters, ai: true } : filters) },
      `ke-hoach-ngan-sach.${kind}`);
  } catch (err) {
    if ($('#srMsg')) srMsg(err.message); else uiAlert(err.message);
  } finally { if (btn) btn.disabled = false; }
}
// [data-spend-export] clicks are delegated in routes.js (the Reports page works before this file loads).

function srBind() {
  if (srState.bound) return;
  srState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('click', async (e) => {
    if (!(appState.view === 'spend' && spState.sub === 'overview')) return;
    const t = (s) => e.target.closest(s);
    if (t('[data-sr-apply]')) {
      srState.filters = srReadFilters();
      await srLoad(); srRender();
    } else if (t('[data-sr-kind]')) {
      srState.filters = { ...srReadFilters(), kind: t('[data-sr-kind]').dataset.srKind };
      await srLoad(); srRender();
    } else if (t('[data-sr-reset]')) {
      srState.filters = srDefaultFilters(); await srLoad(); srRender();
    } else if (t('[data-sr-save]')) {
      const name = mount.querySelector('[data-sr-name]').value.trim();
      if (!name) { srMsg('Nhập tên bộ lọc.'); return; }
      try {
        await apiRequest('/spend/reports/filters', { method: 'POST', body: JSON.stringify({ name, filters: srReadFilters(),
          shared: mount.querySelector('[data-sr-shared]').checked }) });
        await srLoadSaved(); srState.filters = srReadFilters(); srRender(); srMsg(`Đã lưu bộ lọc “${name}”.`, true);
      } catch (err) { srMsg(err.message); }
    } else if (t('[data-sr-del-saved]')) {
      const id = mount.querySelector('[data-sr-saved]').value;
      if (!id) { srMsg('Chọn một bộ lọc đã lưu.'); return; }
      try { await apiRequest(`/spend/reports/filters/${encodeURIComponent(id)}`, { method: 'DELETE' }); await srLoadSaved(); srRender(); srMsg('Đã xoá bộ lọc.', true); }
      catch (err) { srMsg(err.message); }
    } else if (t('[data-sr-step]')) {
      const b = t('[data-sr-step]'), [kind, key] = b.dataset.srStep.split(':');
      srGoStep(kind, key, b.dataset.label);
    } else {
      const row = t('[data-sp-goto-row]');
      if (row) spOpenDetail(row.dataset.spGotoRow);
    }
  });
  mount.addEventListener('change', async (e) => {
    if (e.target.closest('#srFy')) {                  // the year list applies at once; keep its menu open
      srState.filters = srReadFilters(); srState.msOpen = 'srFy';
      await srLoad(); srRender(); srState.msOpen = '';
      return;
    }
    const sel = e.target.closest('[data-sr-saved]');
    if (!sel || !sel.value) return;
    const s = srState.saved.find(x => String(x.id) === sel.value);
    if (!s) return;
    srState.filters = { ...srDefaultFilters(), ...s.filters };
    await srLoad(); srRender();
    const again = $('[data-sr-saved]'); if (again) again.value = String(s.id);
    srMsg(`Đang dùng bộ lọc “${s.name}”.`, true);
  });
  mount.addEventListener('keydown', (e) => {
    const row = e.target.closest('[data-sp-goto-row]');
    if (row && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); spOpenDetail(row.dataset.spGotoRow); }
  });
}
