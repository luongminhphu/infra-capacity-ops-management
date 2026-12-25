/* =========================================================
   Giải pháp & báo giá → Báo giá hãng (docs/design/solution-quotes.md S1).
   Tải quote của hãng (.xlsx / PDF có kẻ bảng) → lưu ở dạng chuẩn → người kiểm tra sửa đầu mục / số lượng / loại chi phí →
   Xác nhận đã kiểm tra → Excel chuẩn / PDF tóm tắt. Số liệu do backend tính (solution/service.py), trang chỉ hiển thị.
   Quyền theo vai trò Chi phí: xem = Xem, sửa = Biên tập. Mỗi báo giá / hồ sơ có địa chỉ riêng (#/solution/quotes?id=…).
   ========================================================= */

const solState = { list: null, open: null, dirty: false };
const solCanEdit = () => !!currentUser && (uiIsAdmin() || spendRoleOk('editor'));   // = require_spend("editor") on the API
const solAmount = (v, cur) => uiNumber(v, cur === 'USD' ? 2 : 0, cur === 'USD' ? 2 : 0);   // table cells: the currency is in the header
const solDate = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : 'Không ghi');
const solStatus = (text, tone) => uiSetStatus('#solMsg', text, tone || 'ok');
const SOL_QUOTES = '#/solution/quotes', SOL_CASES = '#/solution/cases';

/* ---------- shared: address of the open record, unsaved-change guard ---------- */
function solHashId(base) {
  const h = location.hash;
  if (!h.startsWith(base)) return null;
  const id = parseInt(new URLSearchParams(h.split('?')[1] || '').get('id'), 10);
  return id > 0 ? id : null;
}
/* Edits mark the record dirty: the action bar says so, leaving asks first (in-page back, page close). */
function solTrackDirty(state, mount, barSel, onChange) {
  state.dirty = false;
  const mark = () => {
    if (state.dirty) return;
    state.dirty = true;
    const bar = $(barSel);
    if (bar) bar.classList.add('is-dirty');
  };
  mount.oninput = mark;
  mount.onchange = (e) => { if (e.target.matches('input, select, textarea')) mark(); if (onChange) onChange(e); };   // one handler: the mount outlives re-renders
  return mark;
}
async function solMayLeave(state) {
  if (!state.dirty) return true;
  return uiConfirmDiscard();
}
uiRegisterUnsaved(() => solState.dirty || scState.dirty, () => { solState.dirty = false; scState.dirty = false; });
// Back to a list address (no "?"): the router keeps the page, so the page itself drops the open record.
window.addEventListener('ico:navigated', () => {
  if (location.hash.includes('?')) return;
  if (location.hash.startsWith(SOL_QUOTES) && solState.open) { solState.open = null; solState.list = null; solState.dirty = false; renderSolQuotesView(); }
  if (location.hash.startsWith(SOL_CASES) && scState.open) { scState.open = null; scState.list = null; scState.dirty = false; renderSolCasesView(); }
});
/* Action bar pinned to the bottom of the viewport: unsaved marker + message next to the buttons (they used to sit
   ~4.000 px below the top of a long page). */
function solBar(id, buttons, msgId) {
  return `<div class="sol-bar" id="${id}" role="region" aria-label="Thao tác">
      <span class="sol-dirty">Có thay đổi chưa lưu</span><p class="criteria-status" id="${msgId}" role="status"></p>
      <span class="src-spacer"></span>${buttons}</div>`;
}
/* Search box (+ optional vendor chips) over a list table: filters the rows in place by their text, no re-render. */
function solSearchHtml(id, placeholder, vendors, xlsxAttr) {
  return `<div class="sp-search-row"><label class="sr-only" for="${id}">Tìm</label><input id="${id}" type="search" placeholder="${esc(placeholder)}" data-sol-q>
    ${vendors && vendors.length > 1 ? `<div class="hm-views" role="group" aria-label="Lọc theo hãng">${vendors.map(v => `<button class="hm-view" type="button" data-sol-vendor="${esc(v)}" aria-pressed="false">${esc(v)}</button>`).join('')}</div>` : ''}
    ${uiXlsxButton(xlsxAttr)}</div>`;
}
/* "Xuất Excel" of a list filtered by hiding rows: export the items whose row is still visible (list order = row order). */
function solExport(mount, btn, items, { filename, title, cols, rowOf }) {
  const trs = [...mount.querySelectorAll('table.sol-list tbody tr')];
  const vendor = mount.querySelector('[data-sol-vendor][aria-pressed="true"]');
  return uiExportList({ btn, filename, title, cols, rows: items.filter((_, i) => !trs[i].hidden).map(rowOf),
    notes: [['Tìm', mount.querySelector('[data-sol-q]').value.trim()], ['Hãng', vendor && vendor.dataset.solVendor]] });
}
function solBindSearch(mount) {
  const q = mount.querySelector('[data-sol-q]');
  if (!q) return;
  let vendor = '';
  const apply = () => {
    const t = q.value.trim().toLowerCase();
    mount.querySelectorAll('table.sol-list tbody tr').forEach(tr => { tr.hidden = !!((t && !tr.textContent.toLowerCase().includes(t)) || (vendor && tr.dataset.vendor !== vendor)); });
  };
  q.addEventListener('input', apply);
  mount.querySelectorAll('[data-sol-vendor]').forEach(b => b.addEventListener('click', () => {
    vendor = vendor === b.dataset.solVendor ? '' : b.dataset.solVendor;
    mount.querySelectorAll('[data-sol-vendor]').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.solVendor === vendor)));
    apply();
  }));
}
function solListRows(mount, attr, base) {
  mount.querySelectorAll(`[${attr}]`).forEach(tr => {
    const open = () => { location.hash = `${base}?id=${tr.getAttribute(attr)}`; };
    tr.onclick = open;
    tr.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } };
  });
}

async function renderSolQuotesView() {
  await uiRequire('spend');      // spPageHead
  const mount = $('#solMount');
  if (!mount) return;
  const id = solHashId(SOL_QUOTES);
  if (id && (!solState.open || solState.open.id !== id)) {
    mount.innerHTML = uiNote('Đang mở báo giá…');
    try { solState.open = await api.solution.getQuote(id); } catch (err) { mount.innerHTML = uiNote(err.message, 'crit'); return; }
  }
  if (!id) solState.open = null;
  if (solState.open) return solRenderDetail();
  if (!solState.list) {
    mount.innerHTML = uiNote('Đang tải danh sách báo giá…');
    try { solState.list = (await api.solution.listQuotes()).items; } catch (err) { mount.innerHTML = uiNote(err.message, 'crit'); return; }
  }
  const items = solState.list;
  const vendors = [...new Set(items.map(q => q.vendor).filter(Boolean))];
  const rows = items.map(q => `<tr data-sol-open="${q.id}" data-vendor="${esc(q.vendor || '')}" tabindex="0" role="link" aria-label="Mở báo giá ${esc(q.title)}">
      <td><b>${esc(q.title)}</b><div class="muted-sub">${esc([q.distributor, q.createdBy].filter(Boolean).join(' · '))}</div></td>
      <td data-label="Hãng">${esc(q.vendor || '—')}</td><td data-label="Số báo giá">${esc(q.quoteNo || '—')}</td><td data-label="Hiệu lực đến">${esc(solDate(q.validUntil))}</td>
      <td class="num" data-label="Cấu hình">${uiNumber(q.configs)}</td><td class="num" data-label="Tổng (chưa VAT)">${esc(uiMoney(q.total, q.currency))}</td><td data-label="Trạng thái">${uiTag(q.stateLabel)}</td></tr>`).join('');
  mount.innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Báo giá hãng</div>
        <p class="panel-sub">Lưu báo giá của hãng ở dạng chuẩn: cấu hình, thông số, giá list / % giảm / net và loại chi phí từng dòng — đầu vào cho phương án và TCO.</p></div></div>
      ${solCanEdit() ? `<div class="sol-upload">${uiDropzone('solFile', 'Chọn file báo giá .xlsx / .pdf', 'Dell Solutions Configurator, Cisco CCW, HPE (One Config / IRIS) hoặc bảng kê thường; PDF cần có kẻ bảng (không phải bản quét).', '.xlsx,.pdf')}</div>` : ''}
      <p class="criteria-status" id="solMsg" role="status"></p>
      ${items.length > 1 ? solSearchHtml('solQ', 'Tên, hãng hoặc số báo giá', vendors, 'data-sol-xlsx') : ''}
      ${items.length ? `<div class="table-scroll"><table class="data-table sol-list table-stack"><thead><tr><th>Báo giá</th><th>Hãng</th><th>Số báo giá</th><th>Hiệu lực đến</th>
        <th class="num">Cấu hình</th><th class="num">Tổng (chưa VAT)</th><th>Trạng thái</th></tr></thead><tbody>${rows}</tbody></table></div>`
        : uiEmpty(solCanEdit() ? 'Chưa có báo giá hãng nào. Chọn file báo giá ở trên để tải lên báo giá đầu tiên.' : 'Chưa có báo giá hãng nào.')}
    </section>`;
  refreshIcons();
  solBindSearch(mount);
  const xq = mount.querySelector('[data-sol-xlsx]');
  if (xq) xq.onclick = () => solExport(mount, xq, items, { filename: 'ICO_Bao_gia_hang', title: 'Báo giá hãng',
    cols: [{ key: 'title', label: 'Báo giá' }, { key: 'vendor', label: 'Hãng' }, { key: 'distributor', label: 'Nhà phân phối' }, { key: 'quoteNo', label: 'Số báo giá' }, { key: 'valid', label: 'Hiệu lực đến' },
      { key: 'configs', label: 'Cấu hình', fmt: 'int' }, { key: 'total', label: 'Tổng chưa VAT' }, { key: 'currency', label: 'Tiền tệ' }, { key: 'state', label: 'Trạng thái' }],
    rowOf: (q) => ({ title: q.title, vendor: q.vendor || '', distributor: q.distributor || '', quoteNo: q.quoteNo || '', valid: solDate(q.validUntil), configs: q.configs, total: Number(q.total) || 0,
      currency: q.currency || '', state: q.stateLabel }) });
  const file = $('#solFile');
  if (file) file.onchange = () => solUpload(file.files[0]);
  solListRows(mount, 'data-sol-open', SOL_QUOTES);
}

async function solUpload(f) {
  if (!f) return;
  if (!/\.(xlsx|pdf)$/i.test(f.name)) { solStatus('Chỉ nhận file .xlsx hoặc .pdf.', 'error'); return; }
  solStatus('Đang đọc file…');
  const fd = new FormData(); fd.append('file', f);
  try {
    solState.open = await api.solution.upload({ body: fd });
    solState.list = null;
    location.hash = `${SOL_QUOTES}?id=${solState.open.id}`;
  } catch (err) { solStatus(err.message, 'error'); }
}

function solRenderDetail() {
  const q = solState.open, cur = q.currency, ro = solCanEdit() ? '' : ' disabled';
  const f = (name, label, val, attrs = '') => `<label class="field"><span>${label}</span><input name="${name}" value="${esc(val || '')}"${attrs}${ro}></label>`;
  // Conclusion first (MASTER §1): what the quote is, then whether it can be used as is.
  const tone = q.findings.length ? 'bad' : q.state === 'checked' ? 'info' : 'warn';      // a checked quote is a workflow state, not health
  const meta = q.findings.length ? `${uiPill('bad', 'CẢNH BÁO')} ${uiNumber(q.findings.length)} điểm cần xem trước khi xác nhận`
    : q.state === 'checked' ? `${uiTag('Đã kiểm tra')} ${esc(q.checkedBy || '')} · ${esc(uiDateTime(q.checkedAt))}`
    : `${uiPill('warn', 'THEO DÕI')} Chờ kiểm tra: đọc lại đầu mục, số lượng và loại chi phí rồi xác nhận`;
  const headline = `${q.vendor || 'Báo giá hãng'} · ${q.configs.length} cấu hình · ${uiMoney(q.total, cur)} chưa VAT`;
  const mount = $('#solMount');
  mount.innerHTML = `
    <section class="table-card">
      ${spPageHead({
        back: '<button class="btn btn-ghost btn-sm" type="button" id="solBack"><i data-lucide="arrow-left"></i>Danh sách báo giá</button>',
        title: esc(q.title), sub: esc([q.layoutLabel, q.fileName].filter(Boolean).join(' · ')),
        primary: q.state === 'checked' || !solCanEdit() ? '<button class="btn btn-primary btn-sm" type="button" data-sol-dl="export.xlsx">Xuất Excel chuẩn</button>' : '',
        more: [!(q.state === 'checked' || !solCanEdit()) && { attr: 'data-sol-dl="export.xlsx"', label: 'Xuất Excel chuẩn' }, { attr: 'data-sol-dl="report.pdf"', label: 'Xuất PDF tóm tắt' },
          solCanEdit() && { attr: 'id="solDelete"', label: 'Xoá báo giá', danger: true }] })}
      ${uiVerdictBand(tone, meta, esc(headline),
        q.findings.length ? `<ul class="qt-findings sol-findings">${q.findings.map(x => `<li class="warn"><b>${esc(x.label)}</b> <span>${esc(x.message)}</span></li>`).join('')}</ul>` : '', 'Kết luận báo giá')}
      <div class="kpi-strip-wrap">${uiKpiStrip([
        { label: 'Tổng báo giá', value: uiMoney(q.total, cur), sub: q.statedTotal === null ? 'chưa VAT · file không ghi tổng' : `chưa VAT · hãng ghi ${uiMoney(q.statedTotal, cur)}` },
        { label: 'Cấu hình', value: uiNumber(q.configs.length), sub: `${uiNumber(q.configs.reduce((s, c) => s + c.qty, 0))} thiết bị / gói` },
        ...q.byClass.slice(0, 3).map(x => ({ label: x.label, value: uiMoney(x.amount, cur), sub: `${uiNumber(q.total ? x.amount / q.total * 100 : 0, 1)}\u00a0% tổng` })),
      ])}</div>
      <form id="solHead" class="settings-form sol-head" novalidate>
        ${f('title', 'Tên báo giá', q.title, ' maxlength="200" required')}${f('vendor', 'Hãng', q.vendor, ' maxlength="60"')}
        ${f('distributor', 'Nhà phân phối', q.distributor, ' maxlength="120"')}${f('quoteNo', 'Số báo giá', q.quoteNo, ' maxlength="64"')}
        ${f('quoteDate', 'Ngày báo giá', q.quoteDate, ' data-date')}${f('validUntil', 'Hiệu lực đến', q.validUntil, ' data-date')}
        <label class="field sp-span2"><span>Điều khoản</span><input name="note" value="${esc(q.note || '')}" maxlength="1000" placeholder="Giao hàng, thanh toán, bảo hành…"${ro}></label>
      </form>
    </section>
    ${q.configs.map(c => solConfigCard(c, q, ro)).join('')}
    ${solBar('solBar', solCanEdit() ? `<button class="btn btn-ghost btn-sm" type="button" id="solSave">Lưu thay đổi</button>
        <button class="btn btn-primary btn-sm" type="button" id="solConfirm"${q.state === 'checked' ? ' disabled' : ''}>Xác nhận đã kiểm tra</button>` : '', 'solMsg')}`;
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
      <label class="field bom-title-f"><span>Tên cấu hình</span><input class="bom-title" name="title" value="${esc(c.title)}" maxlength="200"${ro}></label>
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
        ${list ? `<td class="num">${solAmount(it.listPrice, cur)}</td><td class="num">${it.discountPct === null ? '—' : `${uiNumber(it.discountPct, 1)}\u00a0%`}</td>` : ''}
        <td class="num">${solAmount(it.price, cur)}</td><td class="num">${solAmount(it.total, cur)}</td>
        <td><select name="costClass" aria-label="Loại chi phí — ${esc(it.pn || it.desc.slice(0, 40))}"${ro}>${opt(q.costClasses, it.costClass)}</select></td>
        <td class="num"><input name="termMonths" type="number" min="1" max="120" inputmode="numeric" value="${esc(it.termMonths ?? '')}" aria-label="Số tháng — ${esc(it.pn || it.desc.slice(0, 40))}"${ro}></td></tr>`).join('')}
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
  $('#solBack').onclick = async () => { if (await solMayLeave(solState)) { solState.dirty = false; location.hash = SOL_QUOTES; } };
  $$('[data-sol-dl]').forEach(b => { b.onclick = async () => {
    if (solState.dirty) { solStatus('File xuất theo bản đã lưu — lưu trước để có thay đổi mới.', 'error'); return; }
    b.disabled = true;
    try { const ext = b.dataset.solDl.split('.')[1]; await ({ xlsx: api.solution.exportXlsx, pdf: api.solution.exportPdf })[ext].download(q.id, {}, `bao-gia-hang.${ext}`); }
    catch (err) { solStatus(err.message, 'error'); }
    finally { b.disabled = false; }
  }; });
  if (!solCanEdit()) return;
  solTrackDirty(solState, $('#solMount'), '#solBar');
  const valid = () => {
    const bad = $$('#solMount [name="termMonths"]').find(el => el.value !== '' && uiRangeError(el, 1, 120, 'Số tháng', true));
    if (bad) { solStatus(uiRangeError(bad, 1, 120, 'Số tháng', true), 'error'); bad.focus(); }
    return !bad;
  };
  const save = () => api.solution.updateQuote(q.id, { body: solCollect() });
  const act = async (btn, fn, done) => {
    if (!valid() || !uiDatesValid($('#solMount'))) return;
    btn.disabled = true;
    try { solState.open = await fn(); solState.dirty = false; renderSolQuotesView(); solStatus(done); }
    catch (err) { solStatus(err.message, 'error'); btn.disabled = false; }
  };
  $('#solSave').onclick = (e) => act(e.currentTarget, save, 'Đã lưu. Báo giá chuyển về “Chờ kiểm tra”.');
  // Confirming with unsaved edits saves them first, then confirms the saved version (the edits used to be dropped).
  $('#solConfirm').onclick = (e) => act(e.currentTarget, async () => {
    const v = solState.dirty ? (await save()).rowVersion : q.rowVersion;
    return api.solution.confirmQuote(q.id, { body: { rowVersion: v } });
  }, solState.dirty ? 'Đã lưu thay đổi và xác nhận đã kiểm tra.' : 'Đã xác nhận đã kiểm tra.');
  $('#solDelete').onclick = async () => {
    if (!(await uiConfirm(`Xoá báo giá “${q.title}”? Không hoàn tác được.`, { okLabel: 'Xoá', danger: true }))) return;
    try { await api.solution.deleteQuote(q.id); solState.dirty = false; solState.list = null; location.hash = SOL_QUOTES; }
    catch (err) { solStatus(err.message, 'error'); }
  };
}

/* =========================================================
   Giải pháp & báo giá → Phương án giải pháp (S2 / S3): nhu cầu VM + giả định sizing chung, phương án A / B / C mỗi phương án
   gắn báo giá hãng và cấu hình host, kiểm đủ / thiếu bằng engine sizing, TCO (solution/cases.py, tco.py). Trang chỉ hiển thị
   số backend trả về; mọi thay đổi gửi một lần bằng nút Lưu & tính lại.
   Thứ tự đọc (critique 24/11/2026): kết luận → so sánh + biểu đồ → phương án (thu gọn, bấm để sửa) → nhu cầu & giả định.
   ========================================================= */
const scState = { list: null, open: null, dirty: false };
const SC_LEVEL = { ok: 'AN TOÀN', warn: 'THEO DÕI', bad: 'CẢNH BÁO' };
const SC_LABELS = 'ABCD';
const SC_PARAMS = [['cpu_ratio', 'vCPU : luồng CPU', 0.1, 20], ['ht_factor', 'Luồng / core (HT)', 1, 4], ['ram_ratio', 'vRAM : RAM', 0.1, 4],
  ['max_util_pct', 'Dùng tối đa (%)', 10, 100], ['growth_pct', 'Dự phòng nhu cầu (%)', 0, 500], ['redundancy', 'Host dự phòng (N+x)', 0, 4, true],
  ['min_hosts', 'Số host tối thiểu', 1, 64, true], ['annual_growth_pct', 'Tăng trưởng / năm (%)', 0, 300]];
const SC_VM_COLS = [['qty', 'SL'], ['vcpu', 'vCPU'], ['ramGB', 'RAM (GB)'], ['diskGB', 'Disk (GB)']];
const scStatus = (text, tone) => uiSetStatus('#scMsg', text, tone || 'ok');

async function renderSolCasesView() {
  await uiRequire('spend');      // spPageHead
  const mount = $('#scMount');
  if (!mount) return;
  const id = solHashId(SOL_CASES);
  if (id && (!scState.open || scState.open.id !== id)) {
    mount.innerHTML = uiNote('Đang mở hồ sơ…');
    try { scState.open = await api.solution.getCase(id); } catch (err) { mount.innerHTML = uiNote(err.message, 'crit'); return; }
  }
  if (!id) scState.open = null;
  if (scState.open) return scRenderDetail();
  if (!scState.list) {
    mount.innerHTML = uiNote('Đang tải danh sách hồ sơ…');
    try { scState.list = (await api.solution.listCases()).items; } catch (err) { mount.innerHTML = uiNote(err.message, 'crit'); return; }
  }
  const items = scState.list;
  let quoteCount = 0;
  if (!items.length) {   // the quote count is only a hint in the empty state
    try { quoteCount = (solState.list || (await api.solution.listQuotes()).items).length; } catch (err) { /* hint only */ }
  }
  mount.innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Phương án giải pháp</div>
        <p class="panel-sub">Một hồ sơ = một nhu cầu VM và bộ giả định sizing; mỗi phương án A / B / C gắn báo giá hãng, hệ thống tính đủ / thiếu host, storage và TCO.</p></div></div>
      ${solCanEdit() ? `<form id="scNew" class="settings-form sc-new" novalidate>
        <label class="field"><span>Tên hồ sơ</span><input name="name" maxlength="200" required></label>
        <label class="field"><span>Khách hàng / dự án</span><input name="customer" maxlength="200"></label>
        <div class="sc-new-act"><button class="btn btn-primary btn-sm" type="submit"><i data-lucide="plus"></i>Tạo hồ sơ</button></div></form>` : ''}
      <p class="criteria-status" id="scMsg" role="status"></p>
      ${items.length > 1 ? solSearchHtml('scQ', 'Tên hồ sơ hoặc khách hàng', null, 'data-sc-xlsx') : ''}
      ${items.length ? `<div class="table-scroll"><table class="data-table sol-list table-stack"><thead><tr><th>Hồ sơ</th><th>Khách hàng / dự án</th>
        <th class="num">Số VM</th><th class="num">Phương án</th><th>Cập nhật</th></tr></thead><tbody>
        ${items.map(c => `<tr data-sc-open="${c.id}" tabindex="0" role="link" aria-label="Mở hồ sơ ${esc(c.name)}"><td><b>${esc(c.name)}</b><div class="muted-sub">${esc(c.createdBy || '')}</div></td>
          <td data-label="Khách hàng / dự án">${esc(c.customer || '—')}</td><td class="num" data-label="Số VM">${uiNumber(c.vmCount)}</td><td class="num" data-label="Phương án">${uiNumber(c.options)}</td>
          <td data-label="Cập nhật">${esc(uiDateTime(c.updatedAt))}</td></tr>`).join('')}</tbody></table></div>` : uiEmpty(`Chưa có hồ sơ giải pháp nào. Nhập tên hồ sơ rồi bấm “Tạo hồ sơ”. ${quoteCount ? `Đang có ${uiNumber(quoteCount)} báo giá hãng để gắn vào phương án.` : 'Cần ít nhất một báo giá hãng để gắn vào phương án.'}`,
        quoteCount ? '' : `<a class="inline-link" href="${SOL_QUOTES}">Tải báo giá hãng</a>`)}
    </section>`;
  refreshIcons();
  solBindSearch(mount);
  const xc = mount.querySelector('[data-sc-xlsx]');
  if (xc) xc.onclick = () => solExport(mount, xc, items, { filename: 'ICO_Phuong_an_giai_phap', title: 'Phương án giải pháp',
    cols: [{ key: 'name', label: 'Hồ sơ' }, { key: 'customer', label: 'Khách hàng / dự án' }, { key: 'vms', label: 'Số VM', fmt: 'int' }, { key: 'options', label: 'Phương án', fmt: 'int' }, { key: 'updated', label: 'Cập nhật' }],
    rowOf: (c) => ({ name: c.name, customer: c.customer || '', vms: c.vmCount, options: c.options, updated: uiDateTime(c.updatedAt) }) });
  const form = $('#scNew');
  if (form) form.onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    form.elements.namedItem('name').value = String(fd.get('name') || '').trim(); fd.set('name', String(fd.get('name') || '').trim());
    if (!uiFormValid(form)) return;
    try {
      scState.open = await api.solution.createCase({ body: { name: fd.get('name'), customer: fd.get('customer') } });
      scState.list = null;
      scState.focusNew = true;
      location.hash = `${SOL_CASES}?id=${scState.open.id}`;
    } catch (err) { scStatus(err.message, 'error'); }
  };
  solListRows(mount, 'data-sc-open', SOL_CASES);
}

function scPct(v) { return v === null || v === undefined ? '—' : `${uiNumber(v, 1)}\u00a0%`; }
const scVnd = (v) => (v === null || v === undefined ? '—' : uiMoney(v, 'VND'));
const scTy = (v) => (Math.abs(v) >= 1e9 ? `${uiNumber(Math.abs(v) / 1e9, 2)} tỷ` : `${uiNumber(Math.abs(v) / 1e6, 1)} tr`);
/* Year the option needs more hosts; 0 = already short today. */
function scExpand(k) { return k.expandYear === null ? null : k.expandYear === 0 ? 'Thiếu ngay hiện tại' : `Năm thứ ${uiNumber(k.expandYear)}`; }
/* Hosts of the option, and the quote's own count when the person typed another one (the quote price is for that count). */
function scHosts(k, o) { return `${uiNumber(k.hosts)}${o.fromQuote.hosts && o.fromQuote.hosts !== k.hosts ? ` (báo giá ${uiNumber(o.fromQuote.hosts)})` : ''}`; }

function scRenderDetail() {
  const c = scState.open, ro = solCanEdit() ? '' : ' disabled', years = c.params.tco_years, cmp = c.compare;
  // The case is judged by its best option: one option that fits is enough to answer the customer.
  const lv = c.options.map(o => (o.check ? o.check.level : 'bad'));
  const tone = !c.options.length ? 'info' : lv.includes('ok') ? 'ok' : lv.includes('warn') ? 'warn' : 'bad';
  const noVm = !c.vms.length;      // step 1 first: options sized on no demand say nothing
  const headline = !c.options.length ? (noVm ? 'Chưa có nhu cầu VM — nhập VM trước, rồi thêm phương án.' : 'Chưa có phương án — thêm phương án A / B / C và gắn báo giá hãng.') : cmp.headline;
  $('#scMount').innerHTML = `
    <section class="table-card">
      ${spPageHead({
        back: '<button class="btn btn-ghost btn-sm" type="button" id="scBack"><i data-lucide="arrow-left"></i>Danh sách hồ sơ</button>',
        title: esc(c.name), sub: esc([c.customer, `${uiNumber(c.demand.vmCount)} VM`, `${years} năm`].filter(Boolean).join(' · ')),
        more: [{ attr: 'data-sc-dl="report.pdf"', label: 'Xuất PDF so sánh &amp; TCO' }, { attr: 'data-sc-dl="report.xlsx"', label: 'Xuất Excel' }, !ro && { attr: 'id="scDelete"', label: 'Xoá hồ sơ', danger: true }] })}
      ${uiVerdictBand(tone, `${tone === 'info' ? uiTag('Chưa đánh giá') : uiPill(tone, SC_LEVEL[tone])}<span>${uiNumber(cmp.able)} / ${uiNumber(cmp.total)} phương án đủ cả ${uiNumber(years)} năm</span>`, esc(headline),
        `${cmp.detail ? `<p class="verdict-decision">${esc(cmp.detail)}</p>` : ''}${!c.options.length && !ro ? `<p class="verdict-decision">Bước 1: nhập nhu cầu VM. Bước 2: thêm phương án. Bước 3: bấm Lưu &amp; tính lại.</p><div class="verdict-decision">${noVm ? '<button class="btn btn-primary btn-sm" type="button" id="scVmStart"><i data-lucide="plus"></i>Nhập nhu cầu VM</button> ' : ''}<button class="btn ${noVm ? 'btn-secondary' : 'btn-primary'} btn-sm" type="button" id="scOptAdd"><i data-lucide="plus"></i>Thêm phương án</button></div>` : ''}${c.options.length ? `<ul class="verdict-points">${c.options.map(o => `<li><b>${esc(o.label)}${o.name ? ` · ${esc(o.name)}` : ''}</b>: ${esc(o.verdict)}</li>`).join('')}</ul>` : ''}`,
        'Kết luận hồ sơ')}
      ${c.options.length ? scCompare(c) : ''}
    </section>
    <div id="scOpts">${c.options.map(o => scOptionCard(o, c, ro)).join('')}</div>
    ${!ro && c.options.length && c.options.length < 4 ? '<button class="btn btn-secondary btn-sm sc-add" type="button" id="scOptAdd"><i data-lucide="plus"></i>Thêm phương án</button>' : ''}
    ${scDemand(c, ro)}
    ${solBar('scBar', ro ? '' : `<button class="btn ${c.options.length ? 'btn-primary' : 'btn-secondary'} btn-sm" type="button" id="scSave">Lưu &amp; tính lại</button>`, 'scMsg')}`;
  refreshIcons();
  scBind();
  if (scState.focusNew) { scState.focusNew = false; ($('#scVmStart') || $('#scOptAdd'))?.focus(); }      // the new case: not <body>
}

function scVmRow(v = {}, ro = '') {
  const name = v.name || 'dòng mới';
  return `<tr data-sc-vm><td><input name="name" value="${esc(v.name || '')}" maxlength="120" aria-label="Tên VM"${ro}></td>
    ${SC_VM_COLS.map(([k, l]) => `<td class="num"><input name="${k}" type="number" min="0" step="any" value="${esc(v[k] ?? '')}" aria-label="${esc(l)} — ${esc(name)}"${ro}></td>`).join('')}
    <td><input name="note" value="${esc(v.note || '')}" maxlength="200" aria-label="Ghi chú — ${esc(name)}"${ro}></td>
    ${ro ? '' : `<td><button class="btn btn-ghost btn-sm sc-icon-btn" type="button" data-sc-vm-del aria-label="Xoá dòng ${esc(name)}"><i data-lucide="x"></i></button></td>`}</tr>`;
}

/* Inputs of the whole case — read once, edited rarely: after the options. */
function scDemand(c, ro) {
  const d = c.demand;
  return `<section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Nhu cầu &amp; giả định</div>
        <p class="panel-sub">Chung cho mọi phương án. Danh sách VM nhập tay hoặc tải file Excel / CSV cùng mẫu trang Sizing (Tên, SL, vCPU, RAM, Disk).</p></div></div>
      <form id="scHead" class="settings-form sc-head" novalidate>
        <label class="field"><span>Tên hồ sơ</span><input name="name" value="${esc(c.name)}" maxlength="200"${ro}></label>
        <label class="field"><span>Khách hàng / dự án</span><input name="customer" value="${esc(c.customer || '')}" maxlength="200"${ro}></label>
        <label class="field"><span>Tỷ giá (VND / USD)</span><input name="fxUsdVnd" type="number" min="1" max="1000000" step="1" value="${esc(c.fxUsdVnd ?? '')}"${ro}></label>
        <label class="field"><span>Ghi chú</span><input name="note" value="${esc(c.note || '')}" maxlength="1000"${ro}></label>
      </form>
      <div class="kpi-strip-wrap">${uiKpiStrip([
        { label: 'VM', value: uiNumber(d.vmCount) }, { label: 'vCPU', value: uiNumber(d.vcpu), sub: `kế hoạch ${uiNumber(d.vcpuPlanned)}` },
        { label: 'RAM', value: `${uiNumber(d.ramGB)} GB`, sub: `kế hoạch ${uiNumber(d.ramPlannedGB)} GB` },
        { label: 'Disk', value: `${uiNumber(d.diskGB)} GB`, sub: `cần ${uiNumber(d.storageNeededGB)} GB kể cả dự phòng` }])}</div>
      <div class="table-scroll"><table class="data-table sc-vms"><thead><tr><th>Tên VM</th>${SC_VM_COLS.map(([, l]) => `<th class="num">${esc(l)}</th>`).join('')}
        <th>Ghi chú</th>${ro ? '' : '<th></th>'}</tr></thead><tbody id="scVms">${c.vms.map(v => scVmRow(v, ro)).join('')}</tbody></table></div>
      ${c.vms.length ? '' : '<p class="muted-sub">Chưa có VM nào. Bấm “Thêm dòng” hoặc tải danh sách VM.</p>'}
      ${ro ? '' : `<div class="qt-table-tools"><button class="btn btn-ghost btn-sm" type="button" id="scVmAdd"><i data-lucide="plus"></i>Thêm dòng</button></div>
        ${uiDropzone('scVmFile', 'Tải danh sách VM (.xlsx / .csv)', 'Thay toàn bộ danh sách ở trên sau khi đọc.', '.xlsx,.csv')}`}
      <details class="lic-scope sc-params"><summary><span>Giả định sizing</span><span class="muted-sub">${esc(`Overcommit vCPU ${uiNumber(c.params.cpu_ratio, 1)}:1 · HT ×${uiNumber(c.params.ht_factor, 1)} · dùng tối đa ${uiNumber(c.params.max_util_pct)}\u00a0% · N+${uiNumber(c.params.redundancy)} · tăng ${uiNumber(c.params.annual_growth_pct)}\u00a0% / năm`)}</span></summary>
        <form id="scParams" class="settings-form sc-param-grid" novalidate>
          ${SC_PARAMS.map(([k, l, , , int]) => `<label class="field"><span>${esc(l)}</span><input name="${k}" type="number" step="${int ? 1 : 'any'}" value="${esc(c.params[k])}"${ro}></label>`).join('')}
          <label class="field"><span>Kỳ đánh giá (năm)</span><select name="tco_years"${ro}>${[3, 5].map(y => `<option value="${y}"${y === c.params.tco_years ? ' selected' : ''}>${y} năm</option>`).join('')}</select></label>
        </form>
        <p class="muted-sub">Phần dành cho hypervisor mỗi host theo nền tảng của từng phương án (vd Nutanix CVM 4 core / 48 GB).</p></details>
    </section>`;
}

/* One option: a summary row (level, hosts, TCO, verdict) that opens to its form and capacity check. Options without a
   result (new, incomplete) open by default. */
function scOptionCard(o, c, ro) {
  const k = o.check, q = new Set(o.quoteIds || []), st = o.storage, cost = o.costs || { hvMode: 'quote' }, t = o.tco || {};
  const unit = o.licenseUnit === 'socket' ? 'socket' : 'core';
  const servers = c.serverChoices.filter(s => q.has(s.quoteId));
  const fq = o.fromQuote || {}, cfg = c.serverChoices.find(s => s.id === o.hostConfigId);
  const num = (name, label, val, ph, max) => `<label class="field"><span>${label}</span><input name="${name}" type="number" min="1" max="${max}" step="1" value="${esc(val ?? '')}" placeholder="${esc(ph ?? '')}"${ro}></label>`;
  const hostTxt = k ? `${uiNumber(k.hosts)} host / cần ${uiNumber(k.hostsNeeded)}` : '';
  return `<details class="table-card sc-option" data-sc-opt="${o.id || ''}"${k ? '' : ' open'}>
    <summary class="sc-opt-sum"><span class="sc-opt-label">Phương án ${esc(o.label || '')}</span>${o.name ? `<span class="sc-opt-name">${esc(o.name)}</span>` : ''}
      ${k ? uiPill(k.level, SC_LEVEL[k.level]) : uiTag('Chưa tính')}
      <span class="sc-opt-fig">${esc(hostTxt)}</span><span class="sc-opt-fig">${t.tco == null ? '' : `TCO ${esc(scTy(t.tco))}`}</span>
      <span class="sc-opt-verdict">${esc(o.verdict || 'Lưu để tính.')}</span></summary>
    <div class="sc-opt-body">
    <div class="settings-form sc-opt-grid">
      <label class="field"><span>Tên phương án</span><input name="name" value="${esc(o.name || '')}" maxlength="200"${ro}></label>
      <label class="field"><span>Nền tảng</span><select name="platform"${ro}>${c.platforms.map(p => `<option value="${p.key}"${p.key === (o.platform || 'vmware') ? ' selected' : ''}>${esc(p.label)}</option>`).join('')}</select></label>
      <label class="field"><span>Cấu hình host (từ báo giá)</span><select name="hostConfigId"${ro}><option value="">— nhập tay bên dưới —</option>
        ${servers.map(s => `<option value="${s.id}"${s.id === o.hostConfigId ? ' selected' : ''}>${esc(s.title)} · ${uiNumber(s.qty)} máy</option>`).join('')}</select></label>
      ${num('sockets', 'Socket / host', o.set && o.set.sockets, fq.sockets, 8)}
      ${num('coresPerSocket', 'Core / socket', o.set && o.set.coresPerSocket, fq.coresPerSocket, 256)}
      ${num('ramGB', 'RAM / host (GB)', o.set && o.set.ramGB, fq.ramGB, 65536)}
      ${num('hosts', 'Số host', o.set && o.set.hosts, fq.hosts, 500)}
      ${c.params.storage_mode === 'local' ? '' : `<label class="field"><span>Storage dùng được (TB)</span><input name="usableTB" type="number" min="0" step="any"
        value="${esc(o.set && o.set.usableTB != null ? o.set.usableTB : '')}" placeholder="${st && st.rawGB ? `thô ${uiNumber(st.rawGB / 1000, 1)}` : ''}"${ro}></label>`}
    </div>
    ${cfg && (fq.sockets || fq.ramGB || fq.hosts) ? `<p class="sc-from">${uiTag('Từ báo giá')} ${esc(cfg.title)}: ${esc([fq.sockets && fq.coresPerSocket ? `${fq.sockets} socket × ${fq.coresPerSocket} core` : '',
      fq.ramGB ? `${uiNumber(fq.ramGB)} GB RAM` : '', fq.hosts ? `${uiNumber(fq.hosts)} máy` : ''].filter(Boolean).join(' · '))}. Ô để trống dùng giá trị này; nhập số để ghi đè.</p>` : ''}
    <div class="settings-form sc-opt-grid sc-cost-grid">
      <label class="field"><span>License hypervisor</span><select name="hvMode"${ro}>${[['quote', 'Đã có trong báo giá'], ['per_core', `Tính theo ${unit} / năm`], ['none', 'Không tính']]
        .map(([k2, l]) => `<option value="${k2}"${k2 === cost.hvMode ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="field" data-sc-show="per_core"${cost.hvMode === 'per_core' ? '' : ' hidden'}><span>Giá license / ${unit} / năm (VND)</span><input name="hvPrice" type="number" min="0" step="any" value="${esc(cost.hvPrice ?? '')}"${ro}></label>
      <label class="infra-check sc-win"><input type="checkbox" name="windows"${cost.windows ? ' checked' : ''}${ro}> Tính Windows Server Datacenter cho mọi host</label>
      <label class="field" data-sc-show="windows"${cost.windows ? '' : ' hidden'}><span>Giá pack 2 core Windows DC (VND)</span><input name="winPackPrice" type="number" min="0" step="any" value="${esc(cost.winPackPrice ?? '')}"${ro}></label>
    </div>
    <fieldset class="sc-quotes"><legend>Báo giá hãng của phương án</legend>
      ${c.quoteChoices.length ? c.quoteChoices.map(x => `<label class="infra-check"><input type="checkbox" name="quote" value="${x.id}"${q.has(x.id) ? ' checked' : ''}${ro}>
        ${esc(x.title)} <span class="muted-sub">${esc(x.vendor || '')} · ${esc(uiMoney(x.total, x.currency))}</span> ${uiTag(x.stateLabel)}</label>`).join('')
        : uiNote('Chưa có báo giá hãng — tải ở tab Báo giá hãng.')}</fieldset>
    ${k ? `<div class="table-scroll"><table class="data-table sc-check"><tbody>
      <tr><th scope="row">Số host</th><td>${scHosts(k, o)} · cần ${uiNumber(k.hostsNeeded)} (N+${o.redundancy}, giới hạn bởi ${esc(k.binding)})</td></tr>
      <tr><th scope="row">Mức dùng</th><td>CPU ${scPct(k.cpuPct)} · RAM ${scPct(k.ramPct)}</td></tr>
      <tr><th scope="row">Mất ${uiNumber(o.redundancy)} host</th><td>${k.failure.ok ? 'Gánh được' : 'Không gánh được'}: CPU ${scPct(k.failure.cpuPct)} · RAM ${scPct(k.failure.ramPct)} trên ${uiNumber(k.failure.hostsLeft)} host còn lại</td></tr>
      <tr><th scope="row">Tăng trưởng ${uiNumber(o.growth, 1)}\u00a0% / năm</th><td>${k.expandYear === null ? `Đủ tới hết năm thứ ${uiNumber(k.projection ? k.projection.years : 0)}` : k.expandYear === 0 ? 'Thiếu ngay hiện tại' : `Cần thêm host từ năm thứ ${uiNumber(k.expandYear)}`}
        ${k.projection ? `<span class="muted-sub"> · host cần theo năm: ${k.projection.points.map(p => uiNumber(p.hosts)).join(' → ')}</span>` : ''}</td></tr>
      ${st ? `<tr><th scope="row">Storage</th><td>cần ${uiNumber(st.neededGB / 1000, 1)} TB · ${st.haveGB ? `có ${uiNumber(st.haveGB / 1000, 1)} TB${st.ok === false ? ' — thiếu' : ''}`
        : st.mode === 'local' ? 'báo giá không ghi ổ đĩa host' : `chưa nhập dung lượng dùng được${st.rawGB ? ` (báo giá: thô ${uiNumber(st.rawGB / 1000, 1)} TB)` : ''}`}</td></tr>` : ''}
      <tr><th scope="row">TCO ${uiNumber(c.years)} năm</th><td>${t.tco === null || t.tco === undefined ? esc(t.missing || '—')
        : `<b>${esc(scVnd(t.tco))}</b> · một lần ${esc(scVnd(t.capex))} · năm cuối ${esc(scVnd(t.recurring))}${t.scale && t.scale !== 1 ? ` · máy chủ × ${uiNumber(t.scale, 2)} theo số host` : ''}${t.windowsPacks ? ` · Windows ${uiNumber(t.windowsPacks)} pack` : ''}${t.license && t.license.yearlyCost ? ` · license ${uiNumber(t.license.coresTotal)} ${esc(t.license.unit)} / năm` : ''}`}</td></tr>
    </tbody></table></div>` : ''}
    ${ro ? '' : '<div class="sc-opt-tools"><button class="btn btn-ghost btn-sm btn-danger" type="button" data-sc-opt-del>Bỏ phương án</button></div>'}
    </div>
  </details>`;
}

function scCompare(c) {
  const best = c.compare.best;
  const cell = (o, f) => `<td>${o.check ? f(o.check, o) : '—'}</td>`;
  const quoteCell = (o) => {
    const base = o.quotes.map(x => esc(uiMoney(x.total, x.currency))).join('<br>') || '—';
    return `<td>${base}${o.tco.scale && o.tco.scale !== 1 ? `<div class="muted-sub">máy chủ × ${uiNumber(o.tco.scale, 2)} (${uiNumber(o.host.hosts)} host)</div>` : ''}</td>`;
  };
  const gap = (o) => {
    if (o.label === best) return uiTag('Phương án chọn');
    const v = (c.compare.byLabel[o.label] || {}).vsBest;
    return v === null || v === undefined ? '—' : `${v < 0 ? 'Rẻ hơn' : 'Đắt hơn'} ${esc(scTy(v))}`;
  };
  const rows = [['Kết luận', o => `<td>${o.check ? uiPill(o.check.level, SC_LEVEL[o.check.level]) : '—'}</td>`],
    [`TCO ${c.years} năm`, o => `<td>${o.tco.tco == null ? esc(o.tco.missing || '—') : `<b>${esc(scVnd(o.tco.tco))}</b>`}</td>`],
    [best ? `Chênh với ${best}` : 'Chênh lệch', o => `<td>${gap(o)}</td>`],
    ['TCO / VM / tháng', o => `<td>${esc(scVnd((c.compare.byLabel[o.label] || {}).perVmMonth))}</td>`],
    ['Chi phí một lần', o => `<td>${esc(scVnd(o.tco.capex))}</td>`],
    ['Báo giá gốc (chưa VAT)', quoteCell],
    ['Nền tảng', o => `<td>${esc(o.platformLabel)}</td>`],
    ['Cấu hình host', o => `<td>${o.host.sockets && o.host.coresPerSocket && o.host.ramGB ? esc(`${o.host.sockets}×${o.host.coresPerSocket}C / ${uiNumber(o.host.ramGB)} GB`) : '—'}</td>`],
    ['Số host / cần', o => cell(o, k => `${scHosts(k, o)} / ${uiNumber(k.hostsNeeded)}`)],
    ['Mức dùng CPU · RAM', o => cell(o, k => `${scPct(k.cpuPct)} · ${scPct(k.ramPct)}`)],
    [`Mất ${c.params.redundancy} host`, o => cell(o, k => (k.failure.ok ? 'Gánh được' : 'Không gánh được'))],
    ['Phải mở rộng', o => cell(o, k => scExpand(k) || 'Không trong kỳ')]];
  return `<div class="sc-compare-wrap">
    ${c.options.some(o => o.tco.yearly) ? `<div class="sc-chart-title">Chi phí luỹ kế theo năm</div>
      <div class="chart-wrap sc-chart"><canvas id="scTcoChart" aria-label="Chi phí luỹ kế theo năm (VND)"></canvas></div>` : ''}
    <div class="table-scroll"><table class="data-table sc-compare"><thead><tr><th></th>${c.options.map(o => `<th>${esc(o.label)}${o.name ? ` · ${esc(o.name)}` : ''}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(([l, f]) => `<tr><th scope="row">${esc(l)}</th>${c.options.map(f).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="muted-sub">TCO bằng VND: báo giá (máy chủ theo số host, USD theo tỷ giá hồ sơ), gia hạn hỗ trợ / subscription sau khi hết kỳ, license;
      không gồm điện, rack, vận hành. Chỉ phương án đủ cả kỳ mới được chọn.</p></div>`;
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

function scBind() {
  const c = scState.open, mount = $('#scMount');
  $('#scBack').onclick = async () => { if (await solMayLeave(scState)) { scState.dirty = false; location.hash = SOL_CASES; } };
  $$('[data-sc-dl]').forEach(b => { b.onclick = async () => {
    if (scState.dirty) { scStatus('File xuất theo bản đã lưu — bấm Lưu & tính lại trước.', 'error'); return; }
    b.disabled = true;
    try { const ext = b.dataset.scDl.split('.')[1]; await ({ pdf: api.solution.casePdf, xlsx: api.solution.caseXlsx })[ext].download(c.id, {}, `phuong-an-tco.${ext}`); }
    catch (err) { scStatus(err.message, 'error'); }
    finally { b.disabled = false; }
  }; });
  scChart(c);
  if (!solCanEdit()) return;
  const mark = solTrackDirty(scState, mount, '#scBar', scOnChange);
  $('#scVmAdd').onclick = () => { $('#scVms').insertAdjacentHTML('beforeend', scVmRow()); refreshIcons(); mark(); $('#scVms tr:last-child input').focus(); };
  if ($('#scVmStart')) $('#scVmStart').onclick = () => $('#scVmAdd').click();
  mount.onclick = async (e) => {
    const del = e.target.closest('[data-sc-vm-del]');
    if (del) { const tr = del.closest('tr'), next = tr.nextElementSibling || tr.previousElementSibling; tr.remove(); mark(); (next ? next.querySelector('input') : $('#scVmAdd')).focus(); }
    const od = e.target.closest('[data-sc-opt-del]');
    if (od) {
      const sec = od.closest('[data-sc-opt]'), label = sec.querySelector('.sc-opt-label').textContent;
      if (!(await uiConfirm(`Bỏ ${label}? Phương án mất khi bấm Lưu & tính lại; tải lại trang để giữ.`, { okLabel: 'Bỏ phương án', danger: true }))) return;
      sec.remove(); mark(); scStatus(`Đã bỏ ${label} — bấm Lưu & tính lại để áp dụng.`); $('#scSave').focus();
    }
  };
  function scOnChange(e) {
    const sec = e.target.closest('[data-sc-opt]');
    if (!sec) return;
    // License / Windows prices only when they are counted; ticking a quote refreshes the host-configuration choices.
    if (e.target.name === 'hvMode') sec.querySelector('[data-sc-show="per_core"]').hidden = e.target.value !== 'per_core';
    if (e.target.name === 'windows') sec.querySelector('[data-sc-show="windows"]').hidden = !e.target.checked;
    if (e.target.name !== 'quote') return;
    const sel = sec.querySelector('[name="hostConfigId"]'), ids = new Set($$('[name="quote"]:checked', sec).map(x => +x.value)), cur = sel.value;
    sel.innerHTML = '<option value="">— nhập tay bên dưới —</option>' + c.serverChoices.filter(s => ids.has(s.quoteId))
      .map(s => `<option value="${s.id}"${String(s.id) === cur ? ' selected' : ''}>${esc(s.title)} · ${uiNumber(s.qty)} máy</option>`).join('');
  }
  const add = $('#scOptAdd');
  if (add) add.onclick = () => {
    const n = $$('#scOpts [data-sc-opt]').length;
    if (n >= 4) return;
    $('#scOpts').insertAdjacentHTML('beforeend', scOptionCard({ label: SC_LABELS[n], quoteIds: [], verdict: 'Lưu để tính.' }, c, ''));
    refreshIcons(); mark();
    $('#scOpts [data-sc-opt]:last-child [name="name"]').focus();
  };
  $('#scVmFile').onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData(); fd.append('file', f);
    try {
      const r = await api.solution.importVms({ body: fd });
      if (!r.rows.length) { scStatus(r.warnings.join(' ') || 'File không có dòng VM hợp lệ.', 'error'); return; }
      $('#scVms').innerHTML = r.rows.map(v => scVmRow(v)).join(''); refreshIcons(); mark();
      scStatus(`Đã đọc ${uiNumber(r.rows.length)} dòng VM${r.warnings.length ? ` — ${r.warnings.join(' ')}` : ''}. Bấm Lưu & tính lại.`);
    } catch (err) { scStatus(err.message, 'error'); }
  };
  $('#scSave').onclick = async (e) => {
    const bad = SC_PARAMS.map(([k, l, lo, hi, int]) => [$(`#scParams [name="${k}"]`), uiRangeError($(`#scParams [name="${k}"]`), lo, hi, l, int)]).find(([, m]) => m);
    if (bad) { $('#scParams').closest('details').open = true; scStatus(bad[1], 'error'); bad[0].focus(); return; }
    const b = e.currentTarget; b.disabled = true;
    try {
      scState.open = await api.solution.updateCase(c.id, { body: scCollect() });
      scState.dirty = false; renderSolCasesView(); scStatus('Đã lưu và tính lại.'); window.scrollTo(0, 0);
    } catch (err) { scStatus(err.message, 'error'); b.disabled = false; }
  };
  $('#scDelete').onclick = async () => {
    if (!(await uiConfirm(`Xoá hồ sơ “${c.name}”? Không hoàn tác được.`, { okLabel: 'Xoá', danger: true }))) return;
    try { await api.solution.deleteCase(c.id); scState.dirty = false; scState.list = null; location.hash = SOL_CASES; }
    catch (err) { scStatus(err.message, 'error'); }
  };
}

/* Cumulative cost per year, one line per priced option (≤ 3 colours + grey, MASTER §8; "Xem bảng" added by uiChartTablePlugin). */
function scChart(c) {
  const el = $('#scTcoChart');
  if (appState.charts.scTco) { appState.charts.scTco.destroy(); appState.charts.scTco = null; }
  if (!el) return;
  const pal = chartPalette(), priced = c.options.filter(o => o.tco.yearly);
  appState.charts.scTco = uiChart(el, { type: 'line',
    data: { labels: Array.from({ length: c.years }, (_, i) => `Năm ${i + 1}`),
      datasets: priced.map((o, i) => ({ label: `${o.label}${o.name ? ` · ${o.name}` : ''}`, data: o.tco.yearly.map(y => Math.round(y.cumulative)),
        borderColor: chartSeriesColor(i, pal), backgroundColor: chartSeriesColor(i, pal), tension: 0, borderWidth: o.label === c.compare.best ? 3 : 2 })) },
    options: uiChartBase(pal, { plugins: { legend: { labels: { color: pal.text, boxWidth: 12 } },
      tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${uiMoney(ctx.parsed.y, 'VND')}` } } },
      scales: { x: { ticks: { color: pal.axis }, grid: { color: pal.grid } },
        y: { beginAtZero: true, ticks: { color: pal.axis, callback: (v) => `${uiNumber(v / 1e9, 1)} tỷ` }, grid: { color: pal.grid } } } }) });
}
