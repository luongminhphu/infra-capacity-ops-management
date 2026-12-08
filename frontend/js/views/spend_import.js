/* =========================================================
   Ngân sách & chi phí — Nhập Excel cho Opex / Capex (backend: spend/importer.py).
   Step 1: choose the file (or download the template) → "Kiểm tra" (nothing is written).
   Step 2: review every row (tạo / bỏ qua vì trùng / lỗi) → "Nhập". The file is sent again on
   commit and checked again by the server, so what is written is what was shown.
   ========================================================= */

const spImp = { kind: null, file: null, preview: null };
const SP_IMP_ACTION = { create: ['ok', 'Tạo mới'], skip: ['na', 'Bỏ qua'], error: ['crit', 'Lỗi'] };
const SP_IMP_LABEL = { opex: 'Opex', capex: 'Capex', contract: 'Hợp đồng & đợt' };
const SP_IMP_UNIT = { opex: 'khoản Opex', capex: 'dự án Capex', contract: 'hợp đồng' };
const SP_IMP_STATUS = { planned: 'Dự kiến', active: 'Đang hiệu lực', renewed: 'Đã gia hạn', stopped: 'Ngừng',
  draft: 'Nháp', approved: 'Đã duyệt', in_progress: 'Đang triển khai', closed: 'Đã đóng' };

function spImpOpen(kind) {
  spImp.kind = kind; spImp.file = null; spImp.preview = null;
  const label = SP_IMP_LABEL[kind];
  const dlg = uiDialog('spImportDlg', { title: `Nhập ${label} từ Excel`, className: 'sp-import-dlg' });
  dlg.body.innerHTML = `
    <ul class="sp-imp-help">${(kind === 'contract' ? [
      'Mỗi dòng là một đợt thanh toán.',
      'Các dòng cùng Mã Opex / Capex và Tên hợp đồng gộp thành một hợp đồng Nháp (bản ký PDF tải sau).',
      'Dòng có Ngày trả được ghi là đã trả trước khi dùng ICO.']
      : kind === 'opex' ? [
      'Dùng file mẫu hoặc file Excel đang theo dõi, có một dòng tiêu đề.',
      'Cột cần có: Loại chi phí, Nội dung dịch vụ, Nhà cung cấp, Ngày bắt đầu, Số tiền.',
      'Tên cột tiếng Việt hoặc tiếng Anh; được có dòng tiêu đề bảng phía trên.',
      'Các kỳ nối tiếp của cùng dịch vụ tự liên kết “Đã gia hạn”.']
      : [
      'Mỗi dòng là một hạng mục; cùng Tên dự án (+ Năm tài chính) gộp thành một dự án.',
      'Ô tên dự án để trống = dự án của dòng trên.',
      'Dự án đã duyệt tự sinh Opex gia hạn cho hạng mục có số năm bảo hành.']).concat(['Dòng đã có trong hệ thống bị bỏ qua, nhập lại cùng file không tạo trùng.']).map(t => `<li>${esc(t)}</li>`).join('')}</ul>
    <div class="sim-actions">
      <button class="btn btn-secondary btn-sm" type="button" data-imp-template><i data-lucide="download"></i>Tải file mẫu</button>
      ${uiDropzone('spImpFile', 'Chọn file .xlsx', 'Chỉ nhận .xlsx', '.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
      <button class="btn btn-primary btn-sm" type="button" data-imp-check disabled title="Chọn file .xlsx trước">Kiểm tra</button>
    </div>
    <p class="criteria-status" id="spImpMsg" role="status"></p>
    <div data-imp-result></div>
    <div data-imp-recent></div>`;
  refreshIcons();
  const body = dlg.body;
  spImpRecent(body);
  body.addEventListener('click', (e) => {
    const u = e.target.closest('[data-imp-undo]');
    if (u) spImpUndo(body, u.dataset.impUndo);
  });
  body.querySelector('[data-imp-template]').onclick = async () => {
    try { await api.spendImport.template.download({ query: { kind } }, `mau-nhap-${kind}.xlsx`); }
    catch (err) { uiSetStatus('#spImpMsg', err.message, 'error'); }
  };
  body.querySelector('#spImpFile').onchange = (e) => {
    spImp.file = e.target.files[0] || null; spImp.preview = null;
    body.querySelector('[data-imp-check]').disabled = !spImp.file;
    body.querySelector('[data-imp-result]').innerHTML = '';
    uiSetStatus('#spImpMsg', '', '');
  };
  body.querySelector('[data-imp-check]').onclick = async (e) => {
    const b = e.currentTarget; b.disabled = true;
    uiSetStatus('#spImpMsg', 'Đang đọc file…', '');
    try {
      const fd = new FormData(); fd.append('file', spImp.file);
      spImp.preview = await api.spendImport.preview({ query: { kind }, body: fd });
      uiSetStatus('#spImpMsg', '', '');
      spImpRender(body);
    } catch (err) { uiSetStatus('#spImpMsg', err.message, 'error'); }
    finally { b.disabled = false; }
  };
  dlg.open();
}

function spImpIssues(r) {
  const parts = [...(r.errors || []).map(t => `<span class="tone-crit">${esc(t)}</span>`), ...(r.warnings || []).map(t => `<span class="tone-warn">${esc(t)}</span>`)];
  if (r.skipReason) parts.unshift(esc(r.skipReason));
  return parts.join('<br>');
}

function spImpRender(body) {
  const pv = spImp.preview, s = pv.summary, kind = spImp.kind;
  const head = `<div class="sp-imp-sum">
      <span>Sheet “${esc(pv.sheet)}”, tiêu đề dòng ${esc(pv.headerRow)} · nhận ${esc(Object.keys(pv.columns).length)} cột</span>
      ${spPill('ok', `${s.create} ${kind === 'opex' ? 'dòng' : kind === 'capex' ? 'dự án' : 'hợp đồng'} tạo mới`)} ${s.skip ? spPill('na', `${s.skip} bỏ qua`) : ''} ${s.error ? spPill('crit', `${s.error} lỗi`) : ''}
      ${kind === 'contract' ? ` ${esc(s.payments)} đợt · ${esc(s.paid)} đã trả · tổng đã trả ${spMoney(s.amountPaid)}`
      : kind === 'opex' ? `${s.renewedLinks ? spPill('ok', `${s.renewedLinks} liên kết gia hạn`) : ''} · tổng sau VAT ${spMoney(s.amountGross)}` : ` · ${esc(s.items)} hạng mục${s.orphans ? ` · ${esc(s.orphans)} dòng không có tên dự án` : ''}`}
    </div>`;
  let table;
  if (kind === 'contract') {
    table = `<table class="data-table"><thead><tr><th></th><th>Hợp đồng</th><th>Gắn với</th><th class="num">Đợt</th><th class="num">Đã trả</th><th>Ghi chú</th></tr></thead><tbody>
      ${pv.contracts.map(c => `<tr><td>${spPill(...SP_IMP_ACTION[c.action])}</td><td class="wrap">${esc(c.title || '—')}<span class="muted-sub">dòng ${esc(c.row)}${c.vendorName ? ` · ${esc(c.vendorName)}` : ''}</span></td>
        <td>${esc(c.line || '—')}</td><td class="num">${esc(c.payments.length)}</td><td class="num">${esc(c.payments.filter(p => p.paidAt).length)}</td>
        <td class="wrap">${c.action === 'create' ? esc(c.reason || '') : (c.errors || []).map(t => `<span class="tone-crit">${esc(t)}</span>`).join('<br>') || esc(c.reason || '')}</td></tr>`).join('')}</tbody></table>`;
  } else if (kind === 'opex') {
    table = `<table class="data-table"><thead><tr><th>Dòng</th><th></th><th>Nội dung</th><th>Nhà cung cấp</th><th>Thời hạn</th><th class="num">Trước VAT</th><th>Trạng thái</th><th>Ghi chú</th></tr></thead><tbody>
      ${pv.rows.map(r => `<tr><td class="num">${esc(r.row)}</td><td>${spPill(...SP_IMP_ACTION[r.action])}</td>
        <td class="wrap">${esc(r.title || '—')}<span class="muted-sub">${esc(r.categoryName || '')}</span></td><td class="wrap">${esc(r.vendorName || '—')}</td>
        <td>${spDate(r.startDate)} – ${spDate(r.endDate)}</td><td class="num">${spMoney(r.amountNet)}</td>
        <td>${esc(SP_IMP_STATUS[r.status] || '—')}${r.predecessorRow ? `<span class="muted-sub">tiếp nối dòng ${esc(r.predecessorRow)}</span>` : ''}</td>
        <td class="wrap">${spImpIssues(r)}</td></tr>`).join('')}</tbody></table>`;
  } else {
    table = `<table class="data-table"><thead><tr><th></th><th>Dự án</th><th>FY</th><th>Trạng thái</th><th class="num">Hạng mục</th><th class="num">Trước VAT</th><th>Ghi chú</th></tr></thead><tbody>
      ${pv.projects.map(p => `<tr><td>${spPill(...SP_IMP_ACTION[p.action])}</td><td class="wrap">${esc(p.name)}<span class="muted-sub">dòng ${esc(p.rows.map(r => r.row).join(', '))}</span></td>
        <td>${esc(p.fiscalYear || '—')}</td><td>${esc(SP_IMP_STATUS[p.status] || '—')}</td><td class="num">${esc(p.rows.length)}</td><td class="num">${spMoney(p.amountNet)}</td>
        <td class="wrap">${spImpIssues(p)}${p.rows.filter(r => r.errors.length).map(r => `<br><span class="tone-crit">Dòng ${esc(r.row)}: ${esc(r.errors.join('; '))}</span>`).join('')}</td></tr>`).join('')}</tbody></table>`;
  }
  const n = s.create;
  const mapped = Object.entries(pv.headers || {}).filter(([f]) => pv.columns[f]);
  const mapHtml = mapped.length ? `<details class="sp-imp-map"><summary>Cột trong file → hiểu là</summary><div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Cột trong file</th><th>Hiểu là</th></tr></thead><tbody>
      ${mapped.map(([f, h]) => `<tr><td class="wrap">${esc(h)}</td><td>${esc(pv.columns[f])}</td></tr>`).join('')}</tbody></table></div></details>` : '';
  body.querySelector('[data-imp-result]').innerHTML = `${head}${mapHtml}<div class="table-scroll sp-imp-table">${table}</div>
    <div class="sim-actions">
      ${s.error ? `<label class="finding-filter-item"><input type="checkbox" data-imp-skip><span>Chỉ nhập ${n} ${kind === 'opex' ? 'dòng' : kind === 'capex' ? 'dự án' : 'hợp đồng'} hợp lệ, bỏ qua dòng lỗi</span></label>` : ''}
      <span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" type="button" data-imp-commit ${n && !s.error ? '' : `disabled title="${n ? 'Tick “Chỉ nhập … hợp lệ” để bỏ qua dòng lỗi' : 'Không có dòng hợp lệ để nhập'}"`}>Nhập ${n} ${SP_IMP_UNIT[kind]}</button>
    </div>`;
  const skip = body.querySelector('[data-imp-skip]'), go = body.querySelector('[data-imp-commit]');
  if (skip) skip.onchange = () => { go.disabled = !(skip.checked && n); };
  go.onclick = async () => {
    go.disabled = true;
    uiSetStatus('#spImpMsg', 'Đang nhập…', '');
    try {
      const fd = new FormData(); fd.append('file', spImp.file);
      const r = await api.spendImport.commit({ query: { kind, skipErrors: skip && skip.checked ? 'true' : 'false' }, body: fd });
      body.querySelector('[data-imp-result]').innerHTML = `<div class="insight-box"><strong>Đã nhập ${esc(r.created.length)} ${SP_IMP_UNIT[kind]}.</strong>
        ${r.created.length ? `<span class="muted-sub">${esc(r.created.slice(0, 30).join(', '))}${r.created.length > 30 ? '…' : ''}</span>` : ''}
        ${r.batch && r.created.length ? `<div class="sim-actions"><button class="btn btn-secondary btn-sm" type="button" data-imp-undo="${esc(r.batch)}">Hoàn tác lần nhập</button></div>` : ''}</div>`;
      uiSetStatus('#spImpMsg', '', '');
      spImpReload();
      spImpRecent(body);
    } catch (err) { uiSetStatus('#spImpMsg', err.message, 'error'); go.disabled = false; }
  };
}

/* "Lần nhập gần đây của tôi (24 giờ)": undo stays reachable after the dialog is closed. Only Opex / Capex
   batches exist (the server returns none for contracts). */
async function spImpRecent(body) {
  const box = body.querySelector('[data-imp-recent]');
  try {
    const { batches } = await api.spendImport.batches();
    box.innerHTML = batches.length ? `<h3 class="panel-sub">Lần nhập gần đây của tôi (24 giờ)</h3>
      <ul class="sp-imp-recent">${batches.map(b => `<li><span>${esc(SP_IMP_LABEL[b.kind])} · ${uiDateTime(b.at)} · ${esc(b.count)} mục còn
        <span class="muted-sub">${esc(b.codes.join(', '))}${b.count > b.codes.length ? '…' : ''}</span></span>
        <button class="btn btn-secondary btn-sm" type="button" data-imp-undo="${esc(b.batch)}">Hoàn tác</button></li>`).join('')}</ul>` : '';
  } catch (err) { box.innerHTML = ''; }
}

async function spImpUndo(body, batch) {
  if (!await uiConfirm('Hoàn tác lần nhập này? Mục chưa ai sửa hoặc gắn hồ sơ / hợp đồng sẽ bị xoá; mục đã đụng được giữ lại kèm lý do. '
    + 'Mã đã cấp không dùng lại; nhà cung cấp tạo mới được giữ.', { okLabel: 'Hoàn tác' })) return;
  try {
    const r = await api.spendImport.undo({ body: { batch } });
    body.querySelector('[data-imp-result]').innerHTML = `<div class="insight-box"><strong>Đã xoá ${esc(r.deleted.length)} · Giữ lại ${esc(r.kept.length)}</strong>
      ${r.kept.length ? `<ul>${r.kept.map(k => `<li>${esc(k.code)}: ${esc(k.reason)}</li>`).join('')}</ul>` : ''}</div>`;
    uiSetStatus('#spImpMsg', '', '');
    spImpReload();
    spImpRecent(body);
  } catch (err) { uiSetStatus('#spImpMsg', err.message, 'error'); }
}

async function spImpReload() {
  try {
    await spLoadMeta(true);              // new vendors
    if (spState.sub === 'capex' && typeof renderCapexPage === 'function') await renderCapexPage();
    else if (spState.sub === 'opex') { await spLoadList(); spRenderPage(); }
    else if (spState.sub === 'contracts' && typeof ctRefresh === 'function') await ctRefresh();
  } catch (err) { /* the list refreshes on the next visit */ }
}

document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-sp-import]');
  if (b) { e.preventDefault(); spImpOpen(b.dataset.spImport); }
});
