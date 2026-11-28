/* =========================================================
   Hệ thống & Owner → Chi phí (showback, ICO v2 G9e): monthly cost of the infrastructure each system / department uses, at the
   internal unit prices of the fiscal year. Data: /api/showback (showback/service.report — same as the PDF / Excel, system dialog
   and Owner portal). Prices: Chi phí admin (server-checked).
   ========================================================= */
const sbState = { year: 0, data: null, by: 'system' };
const sbMoney = (v) => uiMoney(v);
const SB_PRICE_ITEMS = [['vcpu', 'vCPU'], ['ram_gb', 'GB RAM'], ['backup_gb', 'GB backup (front-end)'], ['win_vm', 'VM Windows (license)']];

async function renderShowbackView() {
  const mount = $('#showbackMount');
  if (!mount) return;
  sbBind(mount);
  mount.innerHTML = uiLoading();
  try {
    sbState.data = await apiRequest(`/showback${sbState.year ? `?year=${sbState.year}` : ''}`);
    sbState.year = sbState.data.year;
    sbRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

function sbGroupTable(rows, first, bySystem = false) {
  const body = rows.map(g => `<tr><td><b>${bySystem && g.key !== null ? uiSystemLink(g.key, g.label) : esc(g.label)}</b></td><td class="num">${uiNumber(g.vms)}</td><td class="num">${uiNumber(g.vcpu)}</td>
      <td class="num">${uiNumber(g.ramGB)}</td><td class="num">${uiNumber(g.diskGB)}</td><td class="num">${sbMoney(g.cpu + g.ram)}</td>
      <td class="num">${sbMoney(g.disk + g.backup)}</td><td class="num">${sbMoney(g.license)}</td><td class="num"><b>${sbMoney(g.total)}</b></td></tr>`).join('');
  return `<div class="table-scroll"><table class="data-table"><thead><tr><th>${esc(first)}</th><th class="num">VM</th><th class="num">vCPU</th>
      <th class="num">RAM (GB)</th><th class="num">Disk (GB)</th><th class="num">CPU + RAM</th><th class="num">Disk + backup</th><th class="num">License</th>
      <th class="num">Tổng / tháng</th></tr></thead><tbody>${body || uiEmptyRow(9, 'Chưa có VM.')}</tbody></table></div>`;
}

function sbRender(mount) {
  const d = sbState.data, t = d.totals, pr = d.prices, b = d.basis || {}, edit = featureOn('spend') && (uiIsAdmin() || (typeof spCan === 'function' && spCan('admin')));
  const now = new Date().getFullYear();
  const years = [now + 1, now, now - 1, now - 2];
  const by = { system: ['bySystem', 'Hệ thống'], department: ['byDepartment', 'Phòng ban'], cluster: ['byCluster', 'Cluster'] }[sbState.by];
  const inp = (k, v, label) => `<label class="field"><span>${esc(label)} (đ)</span><input data-sb-price="${esc(k)}" value="${esc(v ?? '')}" inputmode="numeric"${edit ? '' : ' disabled'}></label>`;
  const sug = b.suggested || {};
  mount.innerHTML = `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Chi phí hạ tầng theo hệ thống</div>
      <p class="panel-sub">Showback: tài nguyên đang cấp × đơn giá nội bộ của năm tài chính, đồng / tháng, chưa VAT — để owner thấy chi phí, không thu tiền.
        VM tắt chỉ tính disk và backup; license Windows tính cho VM đang bật.</p></div>
      <div class="panel-toolbar"><label class="field"><span>Năm tài chính</span><select data-sb-year>${years.map(y => `<option${y === d.year ? ' selected' : ''}>${y}</option>`).join('')}</select></label>
        <button class="btn btn-secondary btn-sm" type="button" data-sb-dl="pdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-sb-dl="xlsx"><i data-lucide="sheet"></i>Excel</button></div></div>
      ${uiKpiStrip([{ label: 'Tổng / tháng', value: sbMoney(t.total), sub: `${uiNumber(t.vms)} VM` }, { label: 'CPU + RAM', value: sbMoney(t.cpu + t.ram) },
        { label: 'Disk + backup', value: sbMoney(t.disk + t.backup) }, { label: 'License Windows', value: sbMoney(t.license) }])}</section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Phân bổ</div>
      <div class="panel-toolbar"><label class="field"><span>Gom theo</span><select data-sb-by>${[['system', 'Hệ thống'], ['department', 'Phòng ban'], ['cluster', 'Cluster']]
        .map(([v, l]) => `<option value="${v}"${v === sbState.by ? ' selected' : ''}>${l}</option>`).join('')}</select></label></div></div>
      ${sbGroupTable(d[by[0]], by[1], sbState.by === 'system')}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Đơn giá nội bộ năm ${esc(d.year)}</div>
      <p class="panel-sub">Đồng / đơn vị / tháng. ${edit ? 'Lưu là thay toàn bộ đơn giá của năm.' : 'Quản trị Chi phí nhập đơn giá.'} Gợi ý từ chi phí:
        Opex hạ tầng năm ${esc(d.year)} ${sbMoney(b.opexYear)} / 12 + Capex 5 năm ${sbMoney(b.capex5y)} / 60 = ${sbMoney(b.monthly)} / tháng, chia vCPU 50 % · RAM 35 % · disk 15 %
        theo tài nguyên đang cấp → vCPU ${sug.vcpu == null ? '—' : sbMoney(sug.vcpu)}, GB RAM ${sug.ram_gb == null ? '—' : sbMoney(sug.ram_gb)}, GB disk ${sug.disk_gb == null ? '—' : sbMoney(sug.disk_gb)}.</p>
      <div class="form-grid-aligned">${SB_PRICE_ITEMS.map(([k, l]) => inp(k, pr[k], l)).join('')}
        ${inp('disk_gb|', pr.disk_gb[''], 'GB disk (mặc định)')}${d.tiers.map(x => inp(`disk_gb|${x.key}`, pr.disk_gb[x.key], `GB disk ${x.name}`)).join('')}</div>
      ${edit ? '<button class="btn btn-primary btn-sm" type="button" data-sb-save>Lưu đơn giá</button>' : ''}</section>`;
  refreshIcons();
}

function sbBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('change', (e) => {
    const y = e.target.closest('[data-sb-year]');
    if (y) { sbState.year = Number(y.value); renderShowbackView(); return; }
    const b = e.target.closest('[data-sb-by]');
    if (b) { sbState.by = b.value; sbRender(mount); }
  });
  mount.addEventListener('click', async (e) => {
    const dl = e.target.closest('[data-sb-dl]');
    try {
      if (dl) return uiDownload(`${API_BASE}/showback/report.${dl.dataset.sbDl}?year=${sbState.year}`, { method: 'GET' }, `ICO_Showback_${sbState.year}.${dl.dataset.sbDl}`);
      if (e.target.closest('[data-sb-save]')) {
        const body = { disk_gb: {} };
        mount.querySelectorAll('[data-sb-price]').forEach(el => {
          const [k, tier] = el.dataset.sbPrice.split('|');
          const v = el.value.trim();
          if (k === 'disk_gb') body.disk_gb[tier || ''] = v; else body[k] = v;
        });
        sbState.data = await apiRequest(`/showback/prices/${sbState.year}`, { method: 'PUT', body: JSON.stringify(body) });
        sbRender(mount);
      }
    } catch (err) { uiAlert(err.message); }
    return null;
  });
}

/* Hệ thống & Owner → system dialog: monthly cost of that system. */
async function sbIntoSystemDialog(id) {
  try {
    const d = await apiRequest('/showback');
    const g = d.bySystem.find(x => x.key === id);
    const host = $('#spDialogBody .sp-dialog-body');
    if (g && host) host.insertAdjacentHTML('beforeend', `<div class="sp-h">Chi phí hạ tầng (showback, năm ${esc(d.year)})</div>
      <dl class="sp-dl"><div class="sp-dl-item"><dt>Tổng / tháng</dt><dd><b>${sbMoney(g.total)}</b></dd></div>
        <div class="sp-dl-item"><dt>CPU + RAM</dt><dd>${sbMoney(g.cpu + g.ram)}</dd></div><div class="sp-dl-item"><dt>Disk + backup</dt><dd>${sbMoney(g.disk + g.backup)}</dd></div>
        <div class="sp-dl-item"><dt>License</dt><dd>${sbMoney(g.license)}</dd></div></dl>`);
  } catch (err) { /* cost block is optional on this dialog */ }
}

/* ---------- Hệ thống & Owner → Thu hồi tài nguyên (#/owners/reclaim): showback/reclaim.py ---------- */
const rcState = { kind: '' };
async function renderReclaimView() {
  const mount = $('#reclaimMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d;
  try { d = await apiRequest('/showback/reclaim'); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const list = rcState.kind ? d.items.filter(r => r.kind === rcState.kind) : d.items;
  const rows = list.slice(0, 1000).map(r => `<tr><td>${uiTag(r.kindLabel)}${r.code ? `<span class="muted-sub mono">${esc(r.code)}</span>` : ''}</td>
      <td>${uiEntityLink('vm', r.vm, r.vcenterKey, false)}<span class="muted-sub mono">${esc(r.ip || '—')}</span></td>
      <td>${r.system ? `${uiSystemLink(r.system.id, `${r.system.code} ${r.system.name}`)}<span class="muted-sub">${esc(r.system.ownerEmail || 'chưa có owner')}</span>` : '<span class="muted-sub">chưa gán hệ thống</span>'}</td>
      <td class="wrap">${esc(r.reason || '')}${r.vcpuAfter ? ` → ${esc(r.vcpuAfter)} vCPU` : ''}</td><td class="num">${sbMoney(r.saving)}</td></tr>`).join('');
  const sys = d.bySystem.slice(0, 10).map(g => `<tr><td>${uiSystemLink(g.systemId, g.system)}<span class="muted-sub">${esc(g.owner || '')}</span></td>
      <td class="num">${fmtInt(g.count)}</td><td class="num">${sbMoney(g.saving)}</td></tr>`).join('');
  mount.innerHTML = `${d.pricesMissing ? uiNote(`Chưa có đơn giá showback năm ${d.year}: tiền tiết kiệm đang là 0 đ. Nhập đơn giá ở Chi phí theo hệ thống (quyền Chi phí admin).`) : ''}
    ${uiKpiStrip([{ label: 'Tiết kiệm được / tháng', value: sbMoney(d.total.saving), sub: `${fmtInt(d.total.count)} đề xuất · đơn giá năm ${d.year}` },
      ...Object.values(d.byKind).map(k => ({ label: k.label, value: sbMoney(k.saving), sub: `${fmtInt(k.count)} đề xuất` }))])}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Theo hệ thống</div>
      <p class="panel-sub">Gửi owner xác nhận ở kỳ rà soát; VM chưa gán hệ thống cần gán owner trước.</p></div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-rc-dl><i data-lucide="sheet"></i>Excel</button></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Tiết kiệm theo hệ thống"><table class="data-table">
        <thead><tr><th>Hệ thống</th><th class="num">Đề xuất</th><th class="num">Tiết kiệm / tháng</th></tr></thead>
        <tbody>${sys || uiEmptyRow(3, 'Không có đề xuất thu hồi.')}</tbody></table></div></section>
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đề xuất thu hồi</div></div>
      <div class="panel-toolbar"><select id="rcKind" aria-label="Loại đề xuất"><option value="">Mọi loại</option>${Object.entries(d.byKind).map(([k, v]) => `<option value="${k}"${k === rcState.kind ? ' selected' : ''}>${esc(v.label)}</option>`).join('')}</select></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Đề xuất thu hồi"><table class="data-table">
        <thead><tr><th>Đề xuất</th><th>VM</th><th>Hệ thống · owner</th><th>Lý do</th><th class="num">Tiết kiệm / tháng</th></tr></thead>
        <tbody>${rows || uiEmptyRow(5, 'Không có đề xuất.')}</tbody></table></div>
      <p class="muted-sub">VM tắt lâu / không dùng: toàn bộ chi phí VM; vCPU thừa: phần vCPU vượt mức đủ dùng (tối thiểu 2); snapshot cũ hơn 7 ngày: dung lượng × đơn giá disk.</p></section>`;
  $('#rcKind').onchange = (e) => { rcState.kind = e.target.value; renderReclaimView(); };
  mount.querySelector('[data-rc-dl]').onclick = () => uiDownload(`${API_BASE}/showback/reclaim.xlsx`, { method: 'GET' }, 'ICO_Thu_hoi_tai_nguyen.xlsx');
  refreshIcons();
}
