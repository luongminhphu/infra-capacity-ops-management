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
      ${solCanEdit() ? `<div class="sol-upload">${uiDropzone('solFile', 'Chọn file quote .xlsx', 'Dell Solutions Configurator, Cisco CCW, HPE (One Config / IRIS) hoặc bảng kê thường.', '.xlsx')}</div>` : ''}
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
  if (!/\.xlsx$/i.test(f.name)) { solStatus('Chỉ nhận file .xlsx.', 'error'); return; }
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
        { label: 'Tổng báo giá', value: uiMoney(q.total, cur), sub: 'chưa VAT' },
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
