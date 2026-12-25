/* Quy hoạch tài nguyên: on-screen result and "Tạo Capex từ quy hoạch"; moved out of home.js (audit FE-35). */

/* ---------------------------------------------------------------- Quy hoạch tài nguyên: kết quả trên màn hình */
/* A result belongs to the assumptions it was computed from: once a box differs, dim it and lock PDF / Capex until rerun. */
const planSig = () => [...$$('#planForm input, #planForm select')].map(el => el.value.trim()).join('|');

function planMarkStale() {
  const out = $('#planningResult');
  uiStale(out, !!planState.sig && planSig() !== planState.sig, 'Xem kết quả',
    [$('#btnExportPdfPlan'), $('#btnExportPdfPlanQuick'), ...out.querySelectorAll('[data-plan-capex]')]);
}
['input', 'change'].forEach(k => document.addEventListener(k, (e) => { if (e.target.closest && e.target.closest('#planForm')) planMarkStale(); }));

async function runPlanningPreview(btn) {
  const out = $('#planningResult');
  if (!out) return;
  // every wrong box is marked at once (growth is a list, so it brings its own message)
  const growth = $('#planGrowth'), parts = growth.value.split(',').map(s => s.trim() === '' ? NaN : Number(s));
  growth.setCustomValidity(parts.length > 3 || parts.some(n => !(n >= 0 && n <= 100)) ? 'Nhập 1–3 số từ 0 đến 100, cách nhau bằng dấu phẩy (ví dụ 5,10,20).' : '');
  growth.oninput = () => growth.setCustomValidity('');
  if (!uiFormValid($('#planForm'))) { out.innerHTML = ''; return; }
  const params = getPlanningParams();
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== null && v !== '').map(([k, v]) => [k, String(v)]));
  if (typeof currentVcenterFilter !== 'undefined' && currentVcenterFilter) qs.set('vcenter', currentVcenterFilter);
  if (btn) btn.disabled = true;
  const sig = planSig();
  planState.sig = null;
  uiStale(out, false, '', [$('#btnExportPdfPlan'), $('#btnExportPdfPlanQuick')]);
  out.innerHTML = uiNote('Đang tính…');
  try {
    // the budget figure (requests + organic growth), shown next to this trend figure; optional: a failure just leaves it out
    const [d, budget] = await Promise.all([api.reports.planningResult({query: qs}), api.itsm.annualView({query: {}}).then(a => ({ year: a.planYear, nodes: a.forecast.totals.nodes, partial: a.forecast.organicMeasured === false }), () => null)]);
    const recs = (d.recommendations && d.recommendations.recommendations) || [];
    const recList = (list) => `<ul class="home-list">${list.map(r => `<li class="home-item"><div class="home-item-main">${uiTag(r.timeframe === 'Ngay' ? 'Trong quý này' : r.timeframe || '—')}
        <b>${esc(r.title)}</b><p class="home-item-detail">${esc(r.decision)}</p></div></li>`).join('')}</ul>`;
    const canCapex = featureOn('spend') && spendRoleOk('editor');
    const sc = d.scenarios;
    const base = sc[d.baseIndex] || sc[0] || {};
    const method = `Giả định tăng ${uiNumber(base.growthPct, 1)}\u00a0%/quý (kịch bản cơ sở) trong ${uiNumber(d.params.horizonMonths)} tháng, không dựa trên yêu cầu thật. Dự báo từ yêu cầu thật của năm sau (tăng tự nhiên đo được + nhu cầu đã biết − thu hồi) ở Nhu cầu hạ tầng → Nhu cầu năm sau; hai số khác phương pháp nên không bằng nhau. Quy hoạch chấm từng cluster và chừa sẵn N+1 nên chặt hơn mức hiện tại ở trang Capacity / Điều hành (toàn tổ chức so với ngưỡng overcommit).`;
    out.innerHTML = `
      ${planVerdict(d, base)}
      <div class="plan-budget">${budget ? `<span>Số dùng cho ngân sách năm ${esc(budget.year)}: <b>${uiNumber(budget.nodes)} host</b> (toàn tổ chức${budget.partial ? ', chưa gồm tăng tự nhiên vì chưa đủ dữ liệu' : ''}).</span>` : '<span>Số xin ngân sách lấy từ yêu cầu thật của năm sau.</span>'}
        ${navLink('itsm-plan', 'btn btn-primary btn-sm', 'Mở Nhu cầu năm sau')}${uiInfo(method, 'Cách tính')}</div>
      ${recs.length ? `<details class="rpt-opts"><summary>Việc cần làm nếu kịch bản xảy ra (${uiNumber(recs.length)})</summary>${recList(recs)}</details>` : ''}
      <div class="sp-h">Theo kịch bản tăng trưởng</div>
      <div class="table-scroll"><table class="data-table table-stack" data-ui-sort data-fold="3"><thead><tr><th>Kịch bản</th><th class="num">Host cần thêm</th><th class="num">+ cores</th><th class="num">+ RAM (GB)</th><th>Cần từ</th><th>Đặt hàng</th></tr></thead><tbody>
      ${d.totals.map((t, i) => `<tr><td>${esc(sc[i].label || `${sc[i].growthPct}\u00a0%/quý`)}${i === d.baseIndex && !/cơ sở/i.test(sc[i].label || '') ? ' ' + uiTag('cơ sở') : ''}</td>
        <td class="num" data-label="Host cần thêm">${uiNumber(t.finalNodes)}</td><td class="num" data-label="+ cores">${uiNumber(t.addCores)}</td><td class="num" data-label="+ RAM (GB)">${uiNumber(t.addRamGB)}</td>
        <td data-label="Cần từ" data-fold-keep>${esc(t.firstNeedLabel === 'Ngay' ? 'Ngay trong quý này' : t.firstNeedLabel || '—')}</td><td data-label="Đặt hàng" data-fold-keep>${esc(planOrderCell(t.orderByLabel))}</td></tr>`).join('')}</tbody></table></div>
      <div class="sp-h">Theo cluster (kịch bản cơ sở)</div>
      <div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Cluster</th><th class="num">Host</th><th class="num">CPU</th><th class="num">RAM</th><th class="num">Host cần thêm</th><th>Cấu hình host</th><th>Cần từ</th><th>Đặt hàng</th></tr></thead><tbody>
      ${d.clusters.map((c, i) => `<tr><td><b>${esc(c.label)}</b></td><td class="num" data-label="Host">${uiNumber(c.hosts)}</td>
        <td class="num" data-label="CPU">${c.cpuPct === null ? '—' : uiNumber(c.cpuPct)}\u00a0%</td><td class="num" data-label="RAM">${c.ramPct === null ? '—' : uiNumber(c.ramPct)}\u00a0%</td>
        <td class="num" data-label="Host cần thêm">${uiNumber(c.nodes)}</td><td data-label="Cấu hình host">${uiNumber(c.nodeSpec.cores)} cores / ${uiNumber(c.nodeSpec.ramGB)} GB</td>
        <td data-label="Cần từ">${esc(c.firstNeedLabel === 'Ngay' ? 'Ngay trong quý này' : c.firstNeedLabel || '—')}</td><td data-label="Đặt hàng">${esc(planOrderCell(c.orderByLabel))}</td></tr>`).join('')}</tbody></table></div>
      ${canCapex && d.clusters.some(c => c.nodes > 0) ? `<details class="rpt-opts"><summary>Ngoại lệ: tạo Capex nháp theo kịch bản giả định</summary>
        <p class="muted-sub">Chỉ dùng khi phải đặt hàng trước lúc có số Nhu cầu năm sau.</p>
        <div class="sim-actions">${d.clusters.map((c, i) => c.nodes > 0 ? `<button class="btn btn-secondary btn-sm" type="button" data-plan-capex="${i}">Capex nháp: ${esc(c.label)}</button>` : '').join('')}</div></details>` : ''}`;
    planState.result = d;
    planState.sig = sig;
    planMarkStale();      // the boxes may have changed while the server was computing
    uiFocusDetail(out.querySelector('.verdict h2'));
    out.querySelector('.verdict').scrollIntoView({ block: 'nearest' });
    out.onclick = (e) => { const b = e.target.closest('[data-plan-capex]'); if (b) planOpenCapex(d.clusters[Number(b.dataset.planCapex)]); };
  } catch (err) { out.innerHTML = uiError(err.message, '', '', 'Chưa tính được dự phóng'); }
  finally { if (btn) btn.disabled = false; }
}

const planState = { result: null, sig: null };

/* orderByLabel is "Ngay" (already short) or a quarter. */
const planOrderCell = (label) => !label ? '—' : label === 'Ngay' ? 'Ngay trong quý này' : `Trước ${label}`;
const planOrderText = (label) => !label ? 'đặt hàng: —' : label === 'Ngay' ? 'đặt hàng ngay trong quý này' : `đặt hàng trước ${label}`;

/* Conclusion of the trend projection; the same shape as the request-based plan (Nhu cầu năm sau) so the two read as two bases. */
function planVerdict(d, base) {
  const t = d.totals[d.baseIndex] || d.totals[0] || {};
  const months = uiNumber(d.params.horizonMonths), growth = `Nếu tăng ${uiNumber(base.growthPct, 1)}\u00a0%/quý`;
  const meta = `Kịch bản giả định, không phải số ngân sách · theo xu hướng sử dụng · ${months} tháng`;
  const now = d.clusters.filter(c => c.nodes > 0 && c.orderByLabel === 'Ngay').map(c => c.label);
  const points = !t.finalNodes ? [] : [now.length ? `Nếu kịch bản đúng thì phải đặt hàng ngay cho ${now.join(', ')}; kiểm lại ở Nhu cầu năm sau trước khi đặt.`
    : `Chưa có cluster nào phải đặt hàng ngay; ${planOrderText(t.orderByLabel)}${t.firstNeedLabel && t.firstNeedLabel !== 'Ngay' ? ` để chạy từ ${t.firstNeedLabel}` : ''}.`];
  return uiVerdict(t.finalNodes ? (now.length ? 'bad' : 'warn') : 'ok', meta,
    t.finalNodes ? `${growth}: cần bổ sung ${uiNumber(t.finalNodes)} host trong ${months} tháng.` : `${growth}: chưa cần bổ sung host trong ${months} tháng.`,
    points, 'Kết luận dự phóng');
}

/* Quy hoạch → Capex nháp: n host of the base scenario for one cluster (price per node optional). */
async function planOpenCapex(c) {
  if (!c) return;
  let meta;
  try { await uiRequire('spend'); meta = await spLoadMeta(); meta = spState.meta; } catch (err) { uiFail('Chưa mở được form Capex nháp', err, () => planOpenCapex(c)); return; }
  const year = Number((/(\d{4})/.exec(c.orderByLabel || '') || [])[1]) || meta.currentFiscalYear;
  const cats = meta.categories.filter(x => x.active);
  const body = `<form id="pcForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Tên dự án</span><input name="name" maxlength="255" value="${esc(`Bổ sung ${c.nodes} host cluster ${c.label}`)}"></label>
      <label class="field"><span>Năm tài chính</span><input name="fiscalYear" type="number" min="2000" max="2100" value="${esc(year)}"></label>
      <label class="field"><span>Loại chi phí</span><select required name="categoryId">${uiOption('', '— Chọn —', '')}${cats.map(x => uiOption(x.id, x.name, '')).join('')}</select></label>
      <label class="field"><span>Đơn giá 1 host trước VAT (đ, để trống nếu chưa có)</span><input name="price" inputmode="numeric"></label>
    </div></form>
    ${uiNote('Đây là kịch bản giả định theo tăng trưởng đã nhập. Số dùng cho Kế hoạch ngân sách lấy ở Nhu cầu hạ tầng → Nhu cầu năm sau.', 'warn')}
    <p class="muted-sub">Theo kịch bản cơ sở: ${esc(c.nodes)} host ${esc(c.nodeSpec.cores)} cores / ${esc(c.nodeSpec.ramGB)} GB, cần vận hành từ ${esc(c.firstNeedLabel === 'Ngay' ? 'quý này' : c.firstNeedLabel || '—')}, ${esc(planOrderText(c.orderByLabel))}. Dự án tạo ở trạng thái nháp; bổ sung NCC, bảo hành và báo giá trong Capex (hoặc qua So sánh báo giá).</p>`;
  uiPanelDialog('Tạo Capex nháp từ quy hoạch', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="pcSave" data-validate>Tạo Capex</button>`);
  spOnce('#pcSave', async () => {
    const fd = Object.fromEntries(new FormData($('#pcForm')).entries());
    if (!fd.categoryId) { spMsg('Chọn loại chi phí.'); return; }
    const price = Number(String(fd.price || '0').replace(/[^0-9]/g, '')) || 0;
    const payload = { name: fd.name, fiscalYear: Number(fd.fiscalYear),
      description: `Từ Quy hoạch tài nguyên: cluster ${c.label}, ${c.nodes} host (${c.nodeSpec.cores} cores / ${c.nodeSpec.ramGB} GB), cần từ ${c.firstNeedLabel || '—'}, ${planOrderText(c.orderByLabel)}.`,
      items: [{ categoryId: Number(fd.categoryId), description: `${c.nodes} host máy chủ ${c.nodeSpec.cores} cores / ${c.nodeSpec.ramGB} GB — cluster ${c.label}`.slice(0, 255),
        quantity: c.nodes, amountNet: price * c.nodes, vatPct: 10, coverageYears: 0 }] };
    try {
      const p = await api.spendCapex.createProject({body: payload});
      $('#spDialog').close();
      location.hash = homeLink('spend-capex', `code=${p.code}`);
    } catch (err) { spMsg(err.message); }
  });
}
