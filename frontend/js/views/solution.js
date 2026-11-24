/* =========================================================
   Giải pháp & báo giá → Báo giá hãng (docs/design/solution-quotes.md S1).
   Tải quote của hãng (.xlsx: Dell Solutions Configurator, Cisco CCW, HPE…) → lưu ở dạng chuẩn → người kiểm tra sửa
   đầu mục / số lượng / loại chi phí → Xác nhận đã kiểm tra → Excel chuẩn / PDF tóm tắt. Số liệu do backend tính
   (solution/service.py), trang chỉ hiển thị. Quyền theo vai trò Chi phí: xem = Xem, sửa = Biên tập.
   ========================================================= */

const solState = { list: null, open: null, busy: false };
const solCanEdit = () => !!currentUser && (uiIsAdmin() || spendRoleOk('editor'));   // = require_spend("editor") on the API
const solAmount = (v, cur) => uiNumber(v, cur === 'USD' ? 2 : 0, cur === 'USD' ? 2 : 0);   // table cells: the currency is in the header
const solDate = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '—');
const solStatus = (text, tone) => uiSetStatus('#solMsg', text, tone || 'ok');

async function renderSolQuotesView() {
  const mount = $('#solMount');
  if (!mount) return;
  if (solState.open) return solRenderDetail();
  if (!solState.list) {
    mount.innerHTML = uiNote('Đang tải danh sách báo giá…');
    try { solState.list = (await apiRequest('/solution/quotes')).items; } catch (err) { mount.innerHTML = uiNote(err.message, 'crit'); return; }
  }
  const items = solState.list;
  const rows = items.map(q => `<tr data-sol-open="${q.id}" tabindex="0">
      <td><b>${esc(q.title)}</b><div class="muted-sub">${esc([q.distributor, q.createdBy].filter(Boolean).join(' · '))}</div></td>
      <td>${esc(q.vendor || '—')}</td><td>${esc(q.quoteNo || '—')}</td><td>${esc(solDate(q.validUntil))}</td>
      <td class="num">${uiNumber(q.configs)}</td><td class="num">${esc(uiMoney(q.total, q.currency))}</td><td>${uiTag(q.stateLabel)}</td></tr>`).join('');
  mount.innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Báo giá hãng</div>
        <p class="panel-sub">Lưu quote của hãng ở dạng chuẩn: cấu hình, thông số chính, giá list / % giảm / giá net và loại chi phí từng dòng — đầu vào cho phương án giải pháp và TCO.</p></div></div>
      ${solCanEdit() ? `<div class="sol-upload">${uiDropzone('solFile', 'Chọn file quote .xlsx / .pdf', 'Dell Solutions Configurator, Cisco CCW, HPE (One Config / IRIS) hoặc bảng kê thường; PDF cần có lớp chữ (không phải bản scan).', '.xlsx,.pdf')}</div>` : ''}
      <p class="criteria-status" id="solMsg" role="status"></p>
      ${items.length ? `<div class="table-scroll"><table class="data-table sol-list"><thead><tr><th>Báo giá</th><th>Hãng</th><th>Số báo giá</th><th>Hiệu lực đến</th>
        <th class="num">Cấu hình</th><th class="num">Tổng (chưa VAT)</th><th>Trạng thái</th></tr></thead><tbody>${rows}</tbody></table></div>`
        : uiEmpty('Chưa có báo giá hãng nào.')}
    </section>`;
  refreshIcons();
  const file = $('#solFile');
  if (file) file.onchange = () => solUpload(file.files[0]);
  mount.querySelectorAll('[data-sol-open]').forEach(tr => {
    const open = () => solOpen(+tr.dataset.solOpen);
    tr.onclick = open;
    tr.onkeydown = (e) => { if (e.key === 'Enter') open(); };
  });
}

async function solUpload(f) {
  if (!f) return;
  if (!/\.(xlsx|pdf)$/i.test(f.name)) { solStatus('Chỉ nhận file .xlsx hoặc .pdf.', 'error'); return; }
  solStatus('Đang đọc file…');
  const fd = new FormData(); fd.append('file', f);
  try {
    solState.open = await apiRequest('/solution/quotes', { method: 'POST', body: fd });
    solState.list = null;
    renderSolQuotesView();
  } catch (err) { solStatus(err.message, 'error'); }
}

async function solOpen(id) {
  try { solState.open = await apiRequest(`/solution/quotes/${id}`); } catch (err) { uiAlert(err.message); return; }
  renderSolQuotesView();
  window.scrollTo(0, 0);
}

function solRenderDetail() {
  const q = solState.open, cur = q.currency, ro = solCanEdit() ? '' : ' disabled';
  const f = (name, label, val, attrs = '') => `<label class="field"><span>${label}</span><input name="${name}" value="${esc(val || '')}"${attrs}${ro}></label>`;
  // Conclusion first (MASTER §1): what the quote is, then whether it can be used as is.
  const tone = q.findings.length ? 'bad' : q.state === 'checked' ? 'ok' : 'warn';
  const meta = q.findings.length ? `${uiPill('bad', 'CẢNH BÁO')} ${uiNumber(q.findings.length)} điểm cần xem trước khi xác nhận`
    : q.state === 'checked' ? `${uiPill('ok', 'AN TOÀN')} Đã kiểm tra · ${esc(q.checkedBy || '')} · ${esc(uiDateTime(q.checkedAt))}`
    : `${uiPill('warn', 'THEO DÕI')} Chờ kiểm tra: đọc lại đầu mục, số lượng và loại chi phí rồi xác nhận`;
  const headline = `${q.vendor || 'Báo giá hãng'} · ${q.configs.length} cấu hình · ${uiMoney(q.total, cur)} chưa VAT`;
  $('#solMount').innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div>
        <button class="btn btn-ghost btn-sm" type="button" id="solBack"><i data-lucide="arrow-left"></i>Danh sách báo giá</button>
        <div class="panel-title" role="heading" aria-level="2">${esc(q.title)}</div>
        <p class="panel-sub">${esc([q.layoutLabel, q.fileName].filter(Boolean).join(' · '))}</p></div>
        <div class="panel-toolbar">
          <button class="btn btn-ghost btn-sm" type="button" data-sol-dl="export.xlsx"><i data-lucide="file-spreadsheet"></i>Excel chuẩn</button>
          <button class="btn btn-ghost btn-sm" type="button" data-sol-dl="report.pdf"><i data-lucide="file-text"></i>PDF tóm tắt</button>
        </div></div>
      <div class="verdict tone-rule-${tone}"><div class="verdict-meta">${meta}</div><h2>${esc(headline)}</h2>
        ${q.findings.length ? `<ul class="qt-findings sol-findings">${q.findings.map(x => `<li class="warn"><b>${esc(x.label)}</b> <span>${esc(x.message)}</span></li>`).join('')}</ul>` : ''}</div>
      <div class="kpi-strip-wrap">${uiKpiStrip([
        { label: 'Tổng báo giá', value: uiMoney(q.total, cur), sub: q.statedTotal === null ? 'chưa VAT · file không ghi tổng' : `chưa VAT · hãng ghi ${uiMoney(q.statedTotal, cur)}` },
        { label: 'Cấu hình', value: uiNumber(q.configs.length), sub: `${uiNumber(q.configs.reduce((s, c) => s + c.qty, 0))} thiết bị / gói` },
        ...q.byClass.slice(0, 3).map(x => ({ label: x.label, value: uiMoney(x.amount, cur), sub: `${uiNumber(q.total ? x.amount / q.total * 100 : 0, 1)}% tổng` })),
      ])}</div>
      <form id="solHead" class="settings-form sol-head" novalidate>
        ${f('title', 'Tên báo giá', q.title, ' maxlength="200" required')}${f('vendor', 'Hãng', q.vendor, ' maxlength="60"')}
        ${f('distributor', 'Nhà phân phối', q.distributor, ' maxlength="120"')}${f('quoteNo', 'Số báo giá', q.quoteNo, ' maxlength="64"')}
        ${f('quoteDate', 'Ngày báo giá', q.quoteDate, ' type="date"')}${f('validUntil', 'Hiệu lực đến', q.validUntil, ' type="date"')}
        <label class="field sp-span2"><span>Điều khoản</span><input name="note" value="${esc(q.note || '')}" maxlength="1000" placeholder="Giao hàng, thanh toán, bảo hành…"${ro}></label>
      </form>
    </section>
    ${q.configs.map(c => solConfigCard(c, q, ro)).join('')}
    <div class="sim-actions sol-actions">
      ${solCanEdit() ? `<button class="btn btn-primary btn-sm" type="button" id="solSave">Lưu thay đổi</button>
        <button class="btn btn-ghost btn-sm" type="button" id="solConfirm"${q.state === 'checked' ? ' disabled' : ''}>Xác nhận đã kiểm tra</button>
        <span class="src-spacer"></span><button class="btn btn-ghost btn-sm btn-danger" type="button" id="solDelete">Xoá báo giá</button>` : ''}
    </div>
    <p class="criteria-status" id="solMsg" role="status"></p>`;
  refreshIcons();
  solBindDetail();
}

function solConfigCard(c, q, ro) {
  const cur = q.currency, opt = (list, val) => list.map(x => `<option value="${esc(x.key)}"${x.key === val ? ' selected' : ''}>${esc(x.label)}</option>`).join('');
  const shown = c.items.filter(it => !it.empty);
  const list = shown.some(it => it.listPrice !== null);
  const sum = c.summary.filter(s => s[0] !== 'Model' && s[0] !== 'Số lượng');
  return `<section class="table-card sol-config" data-sol-cfg="${c.id}">
    <div class="bom-config-head">
      <input class="bom-title" name="title" value="${esc(c.title)}" maxlength="200" aria-label="Tên cấu hình"${ro}>
      <label class="field bom-mini"><span>Đầu mục</span><select name="category"${ro}>${opt(q.categories, c.category)}</select></label>
      <label class="field bom-mini"><span>Số lượng</span><input type="number" name="qty" min="1" max="100000" value="${esc(c.qty)}"${ro}></label>
      ${c.priceBasis !== 'per_unit' && c.qty > 1 ? `<label class="field bom-mini"><span>SL linh kiện ghi theo</span><select name="qtyMode"${ro}>
        <option value="per_unit"${c.qtyMode === 'per_unit' ? ' selected' : ''}>mỗi thiết bị</option><option value="total"${c.qtyMode === 'total' ? ' selected' : ''}>tổng tất cả thiết bị</option></select></label>` : ''}
      <div class="bom-total">${esc(uiMoney(c.total, cur))}</div>
    </div>
    ${sum.length ? `<table class="data-table bom-summary"><tbody>${sum.map(s => `<tr><th scope="row">${esc(s[0])}</th><td>${esc(s[1])}</td></tr>`).join('')}</tbody></table>` : ''}
    <div class="table-scroll"><table class="data-table sol-lines"><thead><tr><th>P/N</th><th>Mô tả</th><th class="num">SL</th>
      ${list ? `<th class="num">Giá list (${cur})</th><th class="num">% giảm</th>` : ''}<th class="num">${list ? 'Đơn giá net' : 'Đơn giá'} (${cur})</th><th class="num">Thành tiền (${cur})</th>
      <th>Loại chi phí</th><th class="num">Số tháng</th></tr></thead><tbody>
      ${shown.map(it => `<tr data-sol-line="${it.id}"${it.isModel ? ' class="bom-model"' : ''}>
        <td>${esc(it.pn)}</td><td class="wrap">${esc(it.desc)}</td><td class="num">${uiNumber(it.qty, 3)}</td>
        ${list ? `<td class="num">${solAmount(it.listPrice, cur)}</td><td class="num">${it.discountPct === null ? '—' : `${uiNumber(it.discountPct, 1)}%`}</td>` : ''}
        <td class="num">${solAmount(it.price, cur)}</td><td class="num">${solAmount(it.total, cur)}</td>
        <td><select name="costClass" aria-label="Loại chi phí"${ro}>${opt(q.costClasses, it.costClass)}</select></td>
        <td class="num"><input name="termMonths" type="number" min="1" max="120" inputmode="numeric" value="${esc(it.termMonths ?? '')}" aria-label="Số tháng"${ro}></td></tr>`).join('')}
    </tbody></table></div>
    ${c.items.length > shown.length ? `<p class="muted-sub">Ẩn ${uiNumber(c.items.length - shown.length)} dòng giá 0 (“No …”, Factory Integrated).</p>` : ''}
  </section>`;
}

function solCollect() {
  const q = solState.open, head = new FormData($('#solHead'));
  const body = { rowVersion: q.rowVersion };
  ['title', 'vendor', 'distributor', 'quoteNo', 'quoteDate', 'validUntil', 'note'].forEach(k => { body[k] = String(head.get(k) || '').trim(); });
  body.configs = $$('[data-sol-cfg]').map(sec => {
    const v = (n) => { const el = sec.querySelector(`.bom-config-head [name="${n}"]`); return el ? el.value : undefined; };
    return { id: +sec.dataset.solCfg, title: v('title'), category: v('category'), qty: parseInt(v('qty'), 10) || 1, qtyMode: v('qtyMode'),
      items: $$('[data-sol-line]', sec).map(tr => {
        const t = tr.querySelector('[name="termMonths"]').value;
        return { id: +tr.dataset.solLine, costClass: tr.querySelector('[name="costClass"]').value, termMonths: t === '' ? null : parseInt(t, 10) };
      }) };
  });
  return body;
}

function solBindDetail() {
  const q = solState.open;
  $('#solBack').onclick = () => { solState.open = null; solState.list = null; renderSolQuotesView(); };
  $$('[data-sol-dl]').forEach(b => { b.onclick = async () => {
    b.disabled = true;
    try { await uiDownload(`${API_BASE}/solution/quotes/${q.id}/${b.dataset.solDl}`, {}, `bao-gia-hang.${b.dataset.solDl.split('.')[1]}`); }
    catch (err) { solStatus(err.message, 'error'); }
    finally { b.disabled = false; }
  }; });
  if (!solCanEdit()) return;
  const act = async (btn, fn, done) => {
    btn.disabled = true;
    try { solState.open = await fn(); renderSolQuotesView(); solStatus(done); }
    catch (err) { solStatus(err.message, 'error'); btn.disabled = false; }
  };
  $('#solSave').onclick = (e) => {
    const bad = $$('#solMount [name="termMonths"]').find(el => el.value !== '' && uiRangeError(el, 1, 120, 'Số tháng', true));
    if (bad) { solStatus(uiRangeError(bad, 1, 120, 'Số tháng', true), 'error'); bad.focus(); return; }
    act(e.currentTarget, () => apiRequest(`/solution/quotes/${q.id}`, { method: 'PUT', body: JSON.stringify(solCollect()) }), 'Đã lưu. Báo giá chuyển về “Chờ kiểm tra”.');
  };
  $('#solConfirm').onclick = (e) => act(e.currentTarget, () => apiRequest(`/solution/quotes/${q.id}/confirm`, { method: 'POST', body: JSON.stringify({ rowVersion: q.rowVersion }) }),
    'Đã xác nhận đã kiểm tra.');
  $('#solDelete').onclick = async () => {
    if (!(await uiConfirm(`Xoá báo giá “${q.title}”? Không hoàn tác được.`, { okLabel: 'Xoá', danger: true }))) return;
    try { await apiRequest(`/solution/quotes/${q.id}`, { method: 'DELETE' }); solState.open = null; solState.list = null; renderSolQuotesView(); }
    catch (err) { solStatus(err.message, 'error'); }
  };
}

/* =========================================================
   Giải pháp & báo giá → Phương án giải pháp (S2): nhu cầu VM + giả định sizing chung, phương án A / B / C mỗi phương án
   gắn báo giá hãng và cấu hình host, kiểm đủ / thiếu bằng engine sizing (solution/cases.py). Trang chỉ hiển thị số
   backend trả về; mọi thay đổi gửi một lần bằng nút Lưu & tính lại.
   ========================================================= */
const scState = { list: null, open: null };
const SC_LEVEL = { ok: 'AN TOÀN', warn: 'THEO DÕI', bad: 'CẢNH BÁO' };
const SC_PARAMS = [['cpu_ratio', 'vCPU : luồng CPU', 0.1, 20], ['ht_factor', 'Luồng / core (HT)', 1, 4], ['ram_ratio', 'vRAM : RAM', 0.1, 4],
  ['max_util_pct', 'Dùng tối đa (%)', 10, 100], ['growth_pct', 'Dự phòng nhu cầu (%)', 0, 500], ['redundancy', 'Host dự phòng (N+x)', 0, 4, true],
  ['min_hosts', 'Số host tối thiểu', 1, 64, true], ['annual_growth_pct', 'Tăng trưởng / năm (%)', 0, 300]];
const scStatus = (text, tone) => uiSetStatus('#scMsg', text, tone || 'ok');

async function renderSolCasesView() {
  const mount = $('#scMount');
  if (!mount) return;
  if (scState.open) return scRenderDetail();
  if (!scState.list) {
    mount.innerHTML = uiNote('Đang tải danh sách hồ sơ…');
    try { scState.list = (await apiRequest('/solution/cases')).items; } catch (err) { mount.innerHTML = uiNote(err.message, 'crit'); return; }
  }
  const items = scState.list;
  mount.innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Phương án giải pháp</div>
        <p class="panel-sub">Một hồ sơ = một nhu cầu VM và bộ giả định sizing; mỗi phương án A / B / C gắn báo giá hãng và cấu hình host, hệ thống tính đủ / thiếu host, N+x và năm phải mở rộng.</p></div></div>
      ${solCanEdit() ? `<form id="scNew" class="settings-form sc-new" novalidate>
        <label class="field"><span>Tên hồ sơ</span><input name="name" maxlength="200" required></label>
        <label class="field"><span>Khách hàng / dự án</span><input name="customer" maxlength="200"></label>
        <div class="sc-new-act"><button class="btn btn-primary btn-sm" type="submit"><i data-lucide="plus"></i>Tạo hồ sơ</button></div></form>` : ''}
      <p class="criteria-status" id="scMsg" role="status"></p>
      ${items.length ? `<div class="table-scroll"><table class="data-table sol-list"><thead><tr><th>Hồ sơ</th><th>Khách hàng / dự án</th>
        <th class="num">Số VM</th><th class="num">Phương án</th><th>Cập nhật</th></tr></thead><tbody>
        ${items.map(c => `<tr data-sc-open="${c.id}" tabindex="0"><td><b>${esc(c.name)}</b><div class="muted-sub">${esc(c.createdBy || '')}</div></td>
          <td>${esc(c.customer || '—')}</td><td class="num">${uiNumber(c.vmCount)}</td><td class="num">${uiNumber(c.options)}</td>
          <td>${esc(uiDateTime(c.updatedAt))}</td></tr>`).join('')}</tbody></table></div>` : uiEmpty('Chưa có hồ sơ giải pháp nào.')}
    </section>`;
  refreshIcons();
  const form = $('#scNew');
  if (form) form.onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    if (!String(fd.get('name') || '').trim()) { scStatus('Cần tên hồ sơ.', 'error'); form.name.focus(); return; }
    try { scState.open = await apiRequest('/solution/cases', { method: 'POST', body: JSON.stringify({ name: fd.get('name'), customer: fd.get('customer') }) }); scState.list = null; renderSolCasesView(); }
    catch (err) { scStatus(err.message, 'error'); }
  };
  mount.querySelectorAll('[data-sc-open]').forEach(tr => {
    const open = async () => {
      try { scState.open = await apiRequest(`/solution/cases/${tr.dataset.scOpen}`); } catch (err) { uiAlert(err.message); return; }
      renderSolCasesView(); window.scrollTo(0, 0);
    };
    tr.onclick = open;
    tr.onkeydown = (e) => { if (e.key === 'Enter') open(); };
  });
}

function scPct(v) { return v === null || v === undefined ? '—' : `${uiNumber(v, 1)}%`; }
const scVnd = (v) => (v === null || v === undefined ? '—' : uiMoney(v, 'VND'));
/* Year the option needs more hosts; 0 = already short today. */
function scExpand(k) { return k.expandYear === null ? null : k.expandYear === 0 ? 'Thiếu ngay hiện tại' : `Năm thứ ${uiNumber(k.expandYear)}`; }
/* Hosts of the option, and the quote's own count when the person typed another one (the quote price is for that count). */
function scHosts(k, o) { return `${uiNumber(k.hosts)}${o.fromQuote.hosts && o.fromQuote.hosts !== k.hosts ? ` (báo giá ${uiNumber(o.fromQuote.hosts)})` : ''}`; }

function scRenderDetail() {
  const c = scState.open, ro = solCanEdit() ? '' : ' disabled', d = c.demand, years = c.params.tco_years;
  // The case is judged by its best option: one option that fits is enough to answer the customer.
  const lv = c.options.map(o => (o.check ? o.check.level : 'bad'));
  const worst = lv.includes('ok') ? 'ok' : lv.includes('warn') ? 'warn' : 'bad';
  const ok = c.options.filter(o => o.check && o.check.level === 'ok').map(o => o.label);
  const headline = !c.options.length ? 'Chưa có phương án — thêm phương án A / B / C và gắn báo giá hãng.'
    : c.compare.best ? c.compare.text
    : ok.length ? `Phương án ${ok.join(', ')} đủ cho ${years} năm, kể cả N+${c.params.redundancy}. ${c.compare.text}`
    : `Chưa phương án nào đủ cho ${years} năm.`;
  const vmRow = (v = {}) => `<tr data-sc-vm><td><input name="name" value="${esc(v.name || '')}" maxlength="120" aria-label="Tên VM"${ro}></td>
    ${['qty', 'vcpu', 'ramGB', 'diskGB'].map(k => `<td class="num"><input name="${k}" type="number" min="0" step="any" value="${esc(v[k] ?? '')}" aria-label="${k}"${ro}></td>`).join('')}
    <td><input name="note" value="${esc(v.note || '')}" maxlength="200" aria-label="Ghi chú"${ro}></td>
    ${ro ? '' : '<td><button class="btn btn-ghost btn-sm" type="button" data-sc-vm-del aria-label="Xoá dòng"><i data-lucide="x"></i></button></td>'}</tr>`;
  $('#scMount').innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div>
        <button class="btn btn-ghost btn-sm" type="button" id="scBack"><i data-lucide="arrow-left"></i>Danh sách hồ sơ</button>
        <div class="panel-title" role="heading" aria-level="2">${esc(c.name)}</div>
        <p class="panel-sub">${esc([c.customer, `${uiNumber(d.vmCount)} VM`, `${years} năm`].filter(Boolean).join(' · '))}</p></div>
        <div class="panel-toolbar">
          <button class="btn btn-ghost btn-sm" type="button" data-sc-dl="report.pdf"><i data-lucide="file-text"></i>PDF so sánh &amp; TCO</button>
          <button class="btn btn-ghost btn-sm" type="button" data-sc-dl="report.xlsx"><i data-lucide="file-spreadsheet"></i>Excel</button>
        </div></div>
      <div class="verdict tone-rule-${worst}"><div class="verdict-meta">${uiPill(worst, SC_LEVEL[worst])} Kiểm tra năng lực từng phương án</div><h2>${esc(headline)}</h2>
        ${c.options.length ? `<ul class="verdict-points">${c.options.map(o => `<li><b>${esc(o.label)}${o.name ? ` · ${esc(o.name)}` : ''}</b>: ${esc(o.verdict)}</li>`).join('')}</ul>` : ''}</div>
      <form id="scHead" class="settings-form sol-head" novalidate>
        <label class="field"><span>Tên hồ sơ</span><input name="name" value="${esc(c.name)}" maxlength="200"${ro}></label>
        <label class="field"><span>Khách hàng / dự án</span><input name="customer" value="${esc(c.customer || '')}" maxlength="200"${ro}></label>
        <label class="field"><span>Ghi chú</span><input name="note" value="${esc(c.note || '')}" maxlength="1000"${ro}></label>
        <label class="field"><span>Tỷ giá (VND / USD)</span><input name="fxUsdVnd" type="number" min="1" max="1000000" step="1" value="${esc(c.fxUsdVnd ?? '')}"${ro}></label>
      </form>
    </section>
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Nhu cầu VM</div>
        <p class="panel-sub">Nhập tay hoặc tải file Excel / CSV (cột Tên, SL, vCPU, RAM, Disk — cùng mẫu với trang Sizing).</p></div></div>
      <div class="kpi-strip-wrap">${uiKpiStrip([
        { label: 'VM', value: uiNumber(d.vmCount) }, { label: 'vCPU', value: uiNumber(d.vcpu), sub: `kế hoạch ${uiNumber(d.vcpuPlanned)}` },
        { label: 'RAM', value: `${uiNumber(d.ramGB)} GB`, sub: `kế hoạch ${uiNumber(d.ramPlannedGB)} GB` },
        { label: 'Disk', value: `${uiNumber(d.diskGB)} GB`, sub: `cần ${uiNumber(d.storageNeededGB)} GB kể cả dự phòng` }])}</div>
      <div class="table-scroll"><table class="data-table sc-vms"><thead><tr><th>Tên VM</th><th class="num">SL</th><th class="num">vCPU</th><th class="num">RAM (GB)</th>
        <th class="num">Disk (GB)</th><th>Ghi chú</th>${ro ? '' : '<th></th>'}</tr></thead><tbody id="scVms">${c.vms.map(vmRow).join('')}</tbody></table></div>
      ${ro ? '' : `<div class="qt-table-tools"><button class="btn btn-ghost btn-sm" type="button" id="scVmAdd"><i data-lucide="plus"></i>Thêm dòng</button></div>
        ${uiDropzone('scVmFile', 'Tải danh sách VM (.xlsx / .csv)', 'Thay toàn bộ danh sách ở trên sau khi đọc.', '.xlsx,.csv')}`}
      <details class="lic-scope sc-params"><summary><span>Giả định sizing</span><span class="muted-sub">${esc(SC_PARAMS.map(([k, l]) => `${l} ${uiNumber(c.params[k], 1)}`).slice(0, 4).join(' · '))}</span></summary>
        <form id="scParams" class="settings-form sc-param-grid" novalidate>
          ${SC_PARAMS.map(([k, l, , , int]) => `<label class="field"><span>${esc(l)}</span><input name="${k}" type="number" step="${int ? 1 : 'any'}" value="${esc(c.params[k])}"${ro}></label>`).join('')}
          <label class="field"><span>Kỳ đánh giá (năm)</span><select name="tco_years"${ro}>${[3, 5].map(y => `<option value="${y}"${y === years ? ' selected' : ''}>${y} năm</option>`).join('')}</select></label>
        </form>
        <p class="muted-sub">Phần dành cho hypervisor mỗi host theo nền tảng của từng phương án (vd Nutanix CVM 4 core / 48 GB).</p></details>
    </section>
    <div id="scOpts">${c.options.map(o => scOptionCard(o, c, ro)).join('')}</div>
    ${!ro && c.options.length < 4 ? '<button class="btn btn-ghost btn-sm sc-add" type="button" id="scOptAdd"><i data-lucide="plus"></i>Thêm phương án</button>' : ''}
    ${c.options.length > 1 ? scCompare(c) : ''}
    <div class="sim-actions sol-actions">
      ${ro ? '' : `<button class="btn btn-primary btn-sm" type="button" id="scSave">Lưu &amp; tính lại</button>
        <span class="src-spacer"></span><button class="btn btn-ghost btn-sm btn-danger" type="button" id="scDelete">Xoá hồ sơ</button>`}
    </div>
    <p class="criteria-status" id="scMsg" role="status"></p>`;
  refreshIcons();
  scBind(vmRow);
}

function scOptionCard(o, c, ro) {
  const k = o.check, q = new Set(o.quoteIds || []), st = o.storage, cost = o.costs || { hvMode: 'quote' }, t = o.tco || {};
  const unit = o.licenseUnit === 'socket' ? 'socket' : 'core';
  const servers = c.serverChoices.filter(s => q.has(s.quoteId));
  const num = (name, label, val, ph, max) => `<label class="field"><span>${label}</span><input name="${name}" type="number" min="1" max="${max}" step="1" value="${esc(val ?? '')}" placeholder="${esc(ph ?? '')}"${ro}></label>`;
  return `<section class="table-card sc-option" data-sc-opt="${o.id || ''}">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Phương án ${esc(o.label || '')}</div>
      ${k ? `<p class="panel-sub">${uiPill(k.level, SC_LEVEL[k.level])} ${esc(o.verdict)}</p>` : `<p class="panel-sub">${esc(o.verdict || 'Lưu để tính.')}</p>`}</div>
      ${ro ? '' : '<div class="panel-toolbar"><button class="btn btn-ghost btn-sm btn-danger" type="button" data-sc-opt-del>Bỏ phương án</button></div>'}</div>
    <div class="settings-form sc-opt-grid">
      <label class="field"><span>Tên phương án</span><input name="name" value="${esc(o.name || '')}" maxlength="200"${ro}></label>
      <label class="field"><span>Nền tảng</span><select name="platform"${ro}>${c.platforms.map(p => `<option value="${p.key}"${p.key === (o.platform || 'vmware') ? ' selected' : ''}>${esc(p.label)}</option>`).join('')}</select></label>
      <label class="field"><span>Cấu hình host (từ báo giá)</span><select name="hostConfigId"${ro}><option value="">— nhập tay bên dưới —</option>
        ${servers.map(s => `<option value="${s.id}"${s.id === o.hostConfigId ? ' selected' : ''}>${esc(s.title)} · ${uiNumber(s.qty)} máy</option>`).join('')}</select></label>
      ${num('sockets', 'Socket / host', o.set && o.set.sockets, o.fromQuote && o.fromQuote.sockets, 8)}
      ${num('coresPerSocket', 'Core / socket', o.set && o.set.coresPerSocket, o.fromQuote && o.fromQuote.coresPerSocket, 256)}
      ${num('ramGB', 'RAM / host (GB)', o.set && o.set.ramGB, o.fromQuote && o.fromQuote.ramGB, 65536)}
      ${num('hosts', 'Số host', o.set && o.set.hosts, o.fromQuote && o.fromQuote.hosts, 500)}
      ${c.params.storage_mode === 'local' ? '' : `<label class="field"><span>Storage dùng được (TB)</span><input name="usableTB" type="number" min="0" step="any"
        value="${esc(o.set && o.set.usableTB != null ? o.set.usableTB : '')}" placeholder="${st && st.rawGB ? `thô ${uiNumber(st.rawGB / 1000, 1)}` : ''}"${ro}></label>`}
      <label class="field"><span>License hypervisor</span><select name="hvMode"${ro}>${[['quote', 'Đã có trong báo giá'], ['per_core', `Tính theo ${unit} / năm`], ['none', 'Không tính']]
        .map(([k2, l]) => `<option value="${k2}"${k2 === cost.hvMode ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="field"><span>Giá license / ${unit} / năm (VND)</span><input name="hvPrice" type="number" min="0" step="any" value="${esc(cost.hvPrice ?? '')}"${ro}></label>
      <label class="field"><span>Giá pack 2 core Windows DC (VND)</span><input name="winPackPrice" type="number" min="0" step="any" value="${esc(cost.winPackPrice ?? '')}"${ro}></label>
      <label class="infra-check sc-win"><input type="checkbox" name="windows"${cost.windows ? ' checked' : ''}${ro}> Tính Windows Server Datacenter cho mọi host</label>
    </div>
    <fieldset class="sc-quotes"><legend>Báo giá hãng của phương án</legend>
      ${c.quoteChoices.length ? c.quoteChoices.map(x => `<label class="infra-check"><input type="checkbox" name="quote" value="${x.id}"${q.has(x.id) ? ' checked' : ''}${ro}>
        ${esc(x.title)} <span class="muted-sub">${esc(x.vendor || '')} · ${esc(uiMoney(x.total, x.currency))}</span> ${uiTag(x.stateLabel)}</label>`).join('')
        : uiNote('Chưa có báo giá hãng — tải ở tab Báo giá hãng.')}</fieldset>
    ${k ? `<div class="table-scroll"><table class="data-table sc-check"><tbody>
      <tr><th scope="row">Số host</th><td>${scHosts(k, o)} · cần ${uiNumber(k.hostsNeeded)} (N+${o.redundancy}, giới hạn bởi ${esc(k.binding)})</td></tr>
      <tr><th scope="row">Mức dùng</th><td>CPU ${scPct(k.cpuPct)} · RAM ${scPct(k.ramPct)}</td></tr>
      <tr><th scope="row">Mất ${uiNumber(o.redundancy)} host</th><td>${k.failure.ok ? 'Gánh được' : 'Không gánh được'}: CPU ${scPct(k.failure.cpuPct)} · RAM ${scPct(k.failure.ramPct)} trên ${uiNumber(k.failure.hostsLeft)} host còn lại</td></tr>
      <tr><th scope="row">Tăng trưởng ${uiNumber(o.growth, 1)}% / năm</th><td>${k.expandYear === null ? `Đủ tới hết năm thứ ${uiNumber(k.projection ? k.projection.years : 0)}` : k.expandYear === 0 ? 'Thiếu ngay hiện tại' : `Cần thêm host từ năm thứ ${uiNumber(k.expandYear)}`}
        ${k.projection ? `<span class="muted-sub"> · host cần theo năm: ${k.projection.points.map(p => uiNumber(p.hosts)).join(' → ')}</span>` : ''}</td></tr>
      ${st ? `<tr><th scope="row">Storage</th><td>cần ${uiNumber(st.neededGB / 1000, 1)} TB · ${st.haveGB ? `có ${uiNumber(st.haveGB / 1000, 1)} TB${st.ok === false ? ' — thiếu' : ''}`
        : st.mode === 'local' ? 'báo giá không ghi ổ đĩa host' : `chưa nhập dung lượng dùng được${st.rawGB ? ` (báo giá: thô ${uiNumber(st.rawGB / 1000, 1)} TB)` : ''}`}</td></tr>` : ''}
      <tr><th scope="row">TCO ${uiNumber(c.years)} năm</th><td>${t.tco === null || t.tco === undefined ? esc(t.missing || '—')
        : `<b>${esc(scVnd(t.tco))}</b> · một lần ${esc(scVnd(t.capex))} · năm cuối ${esc(scVnd(t.recurring))}${t.scale && t.scale !== 1 ? ` · máy chủ × ${uiNumber(t.scale, 2)} theo số host` : ''}${t.windowsPacks ? ` · Windows ${uiNumber(t.windowsPacks)} pack` : ''}${t.license && t.license.yearlyCost ? ` · license ${uiNumber(t.license.coresTotal)} ${esc(t.license.unit)} / năm` : ''}`}</td></tr>
    </tbody></table></div>` : ''}
  </section>`;
}

function scCompare(c) {
  const cell = (o, f) => `<td>${o.check ? f(o.check, o) : '—'}</td>`;
  const rows = [['Nền tảng', o => `<td>${esc(o.platformLabel)}</td>`],
    ['Cấu hình host', o => `<td>${o.host.sockets && o.host.coresPerSocket && o.host.ramGB ? esc(`${o.host.sockets}×${o.host.coresPerSocket}C / ${uiNumber(o.host.ramGB)} GB`) : '—'}</td>`],
    ['Số host / cần', o => cell(o, k => `${scHosts(k, o)} / ${uiNumber(k.hostsNeeded)}`)],
    ['Tổng core · RAM', o => cell(o, k => `${uiNumber(k.cores)} core · ${uiNumber(k.ramGB)} GB`)],
    ['Mức dùng CPU · RAM', o => cell(o, k => `${scPct(k.cpuPct)} · ${scPct(k.ramPct)}`)],
    [`Mất ${c.params.redundancy} host`, o => cell(o, k => (k.failure.ok ? 'Gánh được' : 'Không gánh được'))],
    ['Phải mở rộng', o => cell(o, k => scExpand(k) || 'Không trong kỳ')],
    ['Kết luận', o => `<td>${o.check ? uiPill(o.check.level, SC_LEVEL[o.check.level]) : '—'}</td>`],
    ['Báo giá (chưa VAT)', o => `<td>${o.quotes.map(x => esc(uiMoney(x.total, x.currency))).join('<br>') || '—'}</td>`],
    ['Chi phí một lần', o => `<td>${esc(scVnd(o.tco.capex))}</td>`],
    [`TCO ${c.years} năm`, o => `<td>${o.tco.tco == null ? esc(o.tco.missing || '—') : `<b>${esc(scVnd(o.tco.tco))}</b>`}</td>`],
    ['TCO / VM / tháng', o => `<td>${esc(scVnd((c.compare.byLabel[o.label] || {}).perVmMonth))}</td>`],
    ['So với phương án chọn', o => `<td>${o.label === c.compare.best ? uiTag('Phương án chọn') : scPct((c.compare.byLabel[o.label] || {}).vsBestPct)}</td>`]];
  return `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">So sánh phương án</div>
      <p class="panel-sub">Năng lực theo engine sizing. TCO bằng VND: báo giá (máy chủ theo số host, USD theo tỷ giá hồ sơ), gia hạn hỗ trợ / subscription
        sau khi hết kỳ, license; không gồm điện, rack, vận hành. Chỉ phương án đủ cả kỳ mới được chọn.</p></div></div>
    ${c.options.some(o => o.tco.yearly) ? '<div class="chart-wrap sc-chart"><canvas id="scTcoChart" aria-label="Chi phí luỹ kế theo năm (VND)"></canvas></div>' : ''}
    <div class="table-scroll"><table class="data-table sc-compare"><thead><tr><th></th>${c.options.map(o => `<th>${esc(o.label)}${o.name ? ` · ${esc(o.name)}` : ''}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(([l, f]) => `<tr><th scope="row">${esc(l)}</th>${c.options.map(f).join('')}</tr>`).join('')}</tbody></table></div></section>`;
}

function scCollect() {
  const c = scState.open, head = new FormData($('#scHead')), pf = new FormData($('#scParams'));
  const n = (v) => (v === '' || v === null ? null : Number(v));
  const params = { ...c.params };
  SC_PARAMS.forEach(([k]) => { params[k] = n(pf.get(k)); });
  params.tco_years = Number(pf.get('tco_years'));
  return { rowVersion: c.rowVersion, name: head.get('name'), customer: head.get('customer'), note: head.get('note'), params,
    fxUsdVnd: head.get('fxUsdVnd') === '' ? null : parseInt(head.get('fxUsdVnd'), 10),
    vms: $$('#scVms [data-sc-vm]').map(tr => {
      const v = (k) => tr.querySelector(`[name="${k}"]`).value;
      return { name: v('name').trim(), qty: n(v('qty')) ?? 1, vcpu: n(v('vcpu')) ?? 0, ramGB: n(v('ramGB')) ?? 0, diskGB: n(v('diskGB')) ?? 0, note: v('note').trim() };
    }).filter(v => v.name || v.vcpu || v.ramGB),
    options: $$('#scOpts [data-sc-opt]').map(sec => {
      const v = (k) => sec.querySelector(`[name="${k}"]`).value;
      const int = (k) => (v(k) === '' ? null : parseInt(v(k), 10));
      return { id: sec.dataset.scOpt ? +sec.dataset.scOpt : undefined, name: v('name'), platform: v('platform'),
        hostConfigId: v('hostConfigId') ? +v('hostConfigId') : null, sockets: int('sockets'), coresPerSocket: int('coresPerSocket'),
        ramGB: int('ramGB'), hosts: int('hosts'), quoteIds: $$('[name="quote"]:checked', sec).map(x => +x.value),
        usableTB: sec.querySelector('[name="usableTB"]') ? n(v('usableTB')) : null,
        costs: { hvMode: v('hvMode'), hvPrice: n(v('hvPrice')), windows: sec.querySelector('[name="windows"]').checked, winPackPrice: n(v('winPackPrice')) } };
    }) };
}

function scBind(vmRow) {
  const c = scState.open;
  $('#scBack').onclick = () => { scState.open = null; scState.list = null; renderSolCasesView(); };
  $$('[data-sc-dl]').forEach(b => { b.onclick = async () => {
    b.disabled = true;
    try { await uiDownload(`${API_BASE}/solution/cases/${c.id}/${b.dataset.scDl}`, {}, `phuong-an-tco.${b.dataset.scDl.split('.')[1]}`); }
    catch (err) { scStatus(err.message, 'error'); }
    finally { b.disabled = false; }
  }; });
  scChart(c);
  if (!solCanEdit()) return;
  const mount = $('#scMount');
  $('#scVmAdd').onclick = () => { $('#scVms').insertAdjacentHTML('beforeend', vmRow()); refreshIcons(); };
  mount.onclick = (e) => {
    const del = e.target.closest('[data-sc-vm-del]');
    if (del) del.closest('tr').remove();
    const od = e.target.closest('[data-sc-opt-del]');
    if (od) od.closest('[data-sc-opt]').remove();
  };
  // Ticking a quote refreshes the host-configuration choices of that option (no round trip).
  mount.onchange = (e) => {
    if (e.target.name !== 'quote') return;
    const sec = e.target.closest('[data-sc-opt]'), sel = sec.querySelector('[name="hostConfigId"]');
    const ids = new Set($$('[name="quote"]:checked', sec).map(x => +x.value)), cur = sel.value;
    sel.innerHTML = '<option value="">— nhập tay bên dưới —</option>' + c.serverChoices.filter(s => ids.has(s.quoteId))
      .map(s => `<option value="${s.id}"${String(s.id) === cur ? ' selected' : ''}>${esc(s.title)} · ${uiNumber(s.qty)} máy</option>`).join('');
  };
  const add = $('#scOptAdd');
  if (add) add.onclick = () => {
    if ($$('#scOpts [data-sc-opt]').length >= 4) return;
    $('#scOpts').insertAdjacentHTML('beforeend', scOptionCard({ label: 'mới', quoteIds: [], verdict: 'Lưu để tính.' }, c, ''));
    refreshIcons();
  };
  $('#scVmFile').onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData(); fd.append('file', f);
    try {
      const r = await apiRequest('/solution/cases/vms/import', { method: 'POST', body: fd });
      if (!r.rows.length) { scStatus(r.warnings.join(' ') || 'File không có dòng VM hợp lệ.', 'error'); return; }
      $('#scVms').innerHTML = r.rows.map(vmRow).join(''); refreshIcons();
      scStatus(`Đã đọc ${uiNumber(r.rows.length)} dòng VM${r.warnings.length ? ` — ${r.warnings.join(' ')}` : ''}. Bấm Lưu & tính lại.`);
    } catch (err) { scStatus(err.message, 'error'); }
  };
  $('#scSave').onclick = async (e) => {
    const bad = SC_PARAMS.map(([k, l, lo, hi, int]) => [$(`#scParams [name="${k}"]`), l, lo, hi, int])
      .map(([el, l, lo, hi, int]) => [el, uiRangeError(el, lo, hi, l, int)]).find(([, m]) => m);
    if (bad) { $('#scParams').closest('details').open = true; scStatus(bad[1], 'error'); bad[0].focus(); return; }
    const b = e.currentTarget; b.disabled = true;
    try { scState.open = await apiRequest(`/solution/cases/${c.id}`, { method: 'PUT', body: JSON.stringify(scCollect()) }); renderSolCasesView(); scStatus('Đã lưu và tính lại.'); }
    catch (err) { scStatus(err.message, 'error'); b.disabled = false; }
  };
  $('#scDelete').onclick = async () => {
    if (!(await uiConfirm(`Xoá hồ sơ “${c.name}”? Không hoàn tác được.`, { okLabel: 'Xoá', danger: true }))) return;
    try { await apiRequest(`/solution/cases/${c.id}`, { method: 'DELETE' }); scState.open = null; scState.list = null; renderSolCasesView(); }
    catch (err) { scStatus(err.message, 'error'); }
  };
}

/* Cumulative cost per year, one line per priced option (≤ 3 colours + grey, MASTER §8; "Xem bảng" added by uiChartTablePlugin). */
function scChart(c) {
  const el = $('#scTcoChart');
  if (appState.charts.scTco) { appState.charts.scTco.destroy(); appState.charts.scTco = null; }
  if (!el || typeof Chart === 'undefined') return;
  const pal = chartPalette(), priced = c.options.filter(o => o.tco.yearly);
  appState.charts.scTco = new Chart(el, { type: 'line',
    data: { labels: Array.from({ length: c.years }, (_, i) => `Năm ${i + 1}`),
      datasets: priced.map((o, i) => ({ label: `${o.label}${o.name ? ` · ${o.name}` : ''}`, data: o.tco.yearly.map(y => Math.round(y.cumulative)),
        borderColor: chartSeriesColor(i, pal), backgroundColor: chartSeriesColor(i, pal), tension: 0, borderWidth: o.label === c.compare.best ? 3 : 2 })) },
    options: uiChartBase(pal, { plugins: { legend: { labels: { color: pal.text, boxWidth: 12 } },
      tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${uiMoney(ctx.parsed.y, 'VND')}` } } },
      scales: { x: { ticks: { color: pal.axis }, grid: { color: pal.grid } },
        y: { beginAtZero: true, ticks: { color: pal.axis, callback: (v) => `${uiNumber(v / 1e9, 1)} tỷ` }, grid: { color: pal.grid } } } }) });
}
