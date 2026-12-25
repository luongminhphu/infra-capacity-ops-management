/* Cài đặt → Sao lưu & khôi phục (admin): export / restore of the configuration file, spend attachment packs, VM relink.
   The file passphrase lives only in input values and the closure below; it is never stored (no localStorage / uiPref). */
let cbFile = null;
const CB_MIN_PASS = 12;
const CB_TABLES = { system_members: 'VM gán vào hệ thống', std_agent_exemption: 'Miễn trừ agent', maint_window: 'Cửa sổ bảo trì' };

function renderBackupSettings() {
  const mount = $('#cfgBackupMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote(ADMIN_ONLY_NOTE); return; }
  cbFile = null;
  mount.innerHTML = `
    <div class="sp-h">Xuất cấu hình</div>
    <p class="muted-sub cb-note">Bí mật (mật khẩu nguồn, webhook, mật khẩu người dùng) được mã hoá bằng mật khẩu file. <b>Phần còn lại (hợp đồng, số tiền, email…) ở dạng đọc được</b> — cất file như tài liệu mật.
      Không gồm: nguồn khai bằng biến môi trường, passkey và API token (tạo lại), dữ liệu đồng bộ (tự đọc lại từ nguồn). Mất mật khẩu file là không khôi phục được.</p>
    <div class="src-grid">
      <label class="field"><span>Mật khẩu file (từ ${CB_MIN_PASS} ký tự)</span><input type="password" id="cbPass1" autocomplete="new-password" aria-describedby="cbPass1H"><span class="field-error" id="cbPass1H" role="status"></span></label>
      <label class="field"><span>Nhập lại mật khẩu file</span><input type="password" id="cbPass2" autocomplete="new-password" aria-describedby="cbPass2H"><span class="field-error" id="cbPass2H" role="status"></span></label></div>
    <div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="button" id="cbExport" disabled><i data-lucide="download"></i>Tải file cấu hình</button></div>
    <span class="src-result" id="cbExportMsg" role="status"></span>

    <div class="sp-h">Gói file đính kèm</div>
    <p class="muted-sub cb-note">File đính kèm của Chi phí không nằm trong file cấu hình; tải theo từng gói để cất cùng.</p>
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" id="cbPlan">Lấy danh sách gói</button></div>
    <div id="cbPlanOut"></div>

    <div class="sp-h">Khôi phục</div>
    <p class="muted-sub cb-note">Làm lần lượt 3 bước trên bản cài mới. Sau khi xong, thay đổi có hiệu lực trong ≤ 1 phút; đăng nhập lại nếu quyền của bạn thay đổi.</p>
    <div class="sim-step-title">Bước 1 — Khôi phục cấu hình</div>
    ${uiDropzone('cbFile', 'Chọn file cấu hình', 'File .zip đã xuất ở bản cũ', '.zip,application/zip')}
    <div class="src-grid cb-pass"><label class="field"><span>Mật khẩu file</span><input type="password" id="cbRestorePass" autocomplete="off"></label></div>
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" id="cbPreview" disabled>Xem trước</button></div>
    <div id="cbPreviewOut" role="status"></div>

    <div class="sim-step-title">Bước 2 — Nạp gói file đính kèm</div>
    ${uiDropzone('cbParts', 'Chọn các gói đính kèm', 'Chọn nhiều file .zip; nạp lần lượt từng gói', '.zip,application/zip')}
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" id="cbLoadParts" disabled>Nạp gói</button></div>
    <div id="cbPartsOut" role="status"></div>

    <div class="sim-step-title">Bước 3 — Gán lại VM</div>
    <p class="muted-sub cb-note">Chạy sau khi vòng đồng bộ đầu tiên xong (ICO đã thấy VM). Dùng file cấu hình và mật khẩu ở bước 1. Chạy lại nhiều lần vẫn an toàn.</p>
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" id="cbRelink" disabled>Gán lại VM</button></div>
    <div id="cbRelinkOut" role="status"></div>`;
  refreshIcons();
  cbBind();
}

const cbPass = () => $('#cbRestorePass').value;
/* A new attempt starts clean: the last try's "sai mật khẩu" under the file box would read as this one's. */
const cbClearFail = () => $$('#cfgBackupMount .dz-fail').forEach(el => el.remove());
/* The export button stays locked until both boxes are good; each box says what it still lacks. */
function cbSyncExport() {
  const a = $('#cbPass1').value, b = $('#cbPass2').value, short = CB_MIN_PASS - a.length, differ = !!b && a !== b;
  $('#cbPass1H').textContent = a && short > 0 ? `Còn thiếu ${uiNumber(short)} ký tự.` : '';
  $('#cbPass2H').textContent = differ ? 'Hai mật khẩu chưa khớp.' : '';
  $('#cbPass2').setAttribute('aria-invalid', String(differ));
  $('#cbExport').disabled = short > 0 || a !== b;
}

function cbBind() {
  const syncRestore = () => {
    const ok = !!cbFile && !!cbPass();
    $('#cbPreview').disabled = !ok; $('#cbRelink').disabled = !ok;
  };
  ['cbPass1', 'cbPass2'].forEach(id => { $('#' + id).oninput = () => { cbSyncExport(); uiSetStatus('#cbExportMsg', '', ''); }; });
  $('#cbRestorePass').oninput = syncRestore;
  $('#cbFile').onchange = (e) => { cbFile = e.target.files[0] || null; $('#cbPreviewOut').innerHTML = ''; syncRestore(); };
  $('#cbParts').onchange = (e) => { $('#cbLoadParts').disabled = !e.target.files.length; };
  $('#cbExport').onclick = cbExport;
  $('#cbPlan').onclick = cbPlan;
  $('#cbPreview').onclick = cbPreview;
  $('#cbLoadParts').onclick = cbLoadParts;
  $('#cbRelink').onclick = cbRelink;
}

/* Export / restore need a recent sign-in (HTTP 428): Face ID, else the current password, else a fresh Microsoft sign-in. */
async function cbWithReauth(fn) {
  try { return await fn(); }
  catch (err) {
    if (err.status !== 428) throw err;
    const me = await api.auth.myPasskeys();
    if (!me.local) throw new Error('Đăng nhập lại bằng Microsoft rồi thử lại trong 10 phút.');
    if (me.items.length) await pkReauth(true);
    else if (me.hasPassword) {
      const p = uiPrompt('Nhập mật khẩu hiện tại để xác nhận', '', { okLabel: 'Xác nhận' });
      $('#uiPromptInput').type = 'password';
      const pw = await p;
      if (!pw) throw new Error('Cần xác nhận lại danh tính để tiếp tục.');
      await api.auth.reauthPassword({ body: { password: pw } });
    } else throw new Error('Tài khoản này chưa có passkey hoặc mật khẩu để xác nhận lại. Đăng nhập lại rồi thử lại.');
    return fn();
  }
}

async function cbExport() {
  const btn = $('#cbExport'), msg = '#cbExportMsg';
  btn.disabled = true; uiSetStatus(msg, 'Đang tạo file…', '');
  try {
    await cbWithReauth(() => api.configBackup.exportConfig.download({ body: { passphrase: $('#cbPass1').value } }, 'ico-config.zip'));
    uiSetStatus(msg, 'Đã tải file cấu hình. Cất file và mật khẩu ở hai nơi riêng.', 'ok');
    $('#cbPass1').value = ''; $('#cbPass2').value = '';
  } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  cbSyncExport();
}

async function cbPlan() {
  const out = $('#cbPlanOut');
  out.innerHTML = uiLoading();
  try {
    const { parts } = await api.configBackup.attachmentPlan();
    if (!parts.length) { out.innerHTML = uiEmpty('Chưa có file đính kèm nào.'); return; }
    out.innerHTML = `<div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Gói file đính kèm"><table class="data-table table-stack">
      <thead><tr><th class="num">Gói</th><th class="num">Số file</th><th class="num">Dung lượng</th><th></th></tr></thead><tbody>
      ${parts.map(p => `<tr><td class="num" data-label="Gói">${uiNumber(p.part)}</td><td class="num" data-label="Số file">${uiNumber(p.files)}</td><td class="num" data-label="Dung lượng">${uiBytes(p.bytes)}</td>
        <td><button class="btn btn-secondary btn-sm" type="button" data-cb-part="${p.part}" data-first="${p.firstId}" data-last="${p.lastId}"><i data-lucide="download"></i>Tải gói ${p.part}</button></td></tr>`).join('')}</tbody></table></div>`;
    refreshIcons();
    out.onclick = async (e) => {
      const b = e.target.closest('[data-cb-part]');
      if (!b) return;
      b.disabled = true;
      try { await api.configBackup.attachmentPart.download(Number(b.dataset.cbPart), { query: { first: b.dataset.first, last: b.dataset.last } }, `ico-attachments-${b.dataset.cbPart}.zip`); }
      catch (err) { uiFail(`Chưa tải được gói ${b.dataset.cbPart}`, err, () => b.click()); }
      b.disabled = false;
    };
  } catch (err) { out.innerHTML = uiError(err.message, 'id="cbPlanRetry"'); $('#cbPlanRetry').onclick = cbPlan; }
}

const cbForm = (file, extra = {}) => {
  const fd = new FormData();
  fd.append('file', file);
  Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
  return fd;
};

async function cbPreview() {
  const out = $('#cbPreviewOut');
  cbClearFail();
  out.innerHTML = uiLoading();
  try {
    const d = await api.configBackup.restorePreview({ body: cbForm(cbFile, { passphrase: cbPass() }) });
    const warn = (d.warnings || []).length ? `<div class="cb-warn" role="alert">${uiTag('Lưu ý')}<ul>${d.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>` : '';
    out.innerHTML = `${warn}<p class="muted-sub">File xuất lúc ${esc(uiDateTime(d.exportedAt, 'short'))} · phiên bản ${esc(d.appVersion || UI_DASH)}.</p>
      <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Nhóm cấu hình"><table class="data-table table-stack">
      <thead><tr><th>Nhóm</th><th class="num">Dòng trong file</th><th class="num">Hiện có ở đích</th></tr></thead><tbody>
      ${d.groups.map(g => `<tr><td data-label="Nhóm">${esc(g.label)}</td><td class="num" data-label="Dòng trong file">${uiNumber(g.rows)}</td><td class="num" data-label="Hiện có ở đích">${uiNumber(g.targetRows)}</td></tr>`).join('')}</tbody></table></div>
      ${d.targetHasData ? '<label class="cb-check"><input type="checkbox" id="cbOverwrite"> <span>Tôi hiểu sẽ ghi đè dữ liệu hiện có</span></label>' : ''}
      <div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="button" id="cbRestore"${d.targetHasData ? ' disabled' : ''}>Khôi phục</button></div>
      <span class="src-result" id="cbRestoreMsg" role="status"></span>`;
    const ow = $('#cbOverwrite');
    if (ow) ow.onchange = () => { $('#cbRestore').disabled = !ow.checked; };
    $('#cbRestore').onclick = () => cbRestore(!!(ow && ow.checked));
  } catch (err) { out.innerHTML = ''; uiDropzoneFail($('#cbFile'), err.message, cbPreview); }
}

async function cbRestore(overwrite) {
  if (!await uiConfirm('Khôi phục cấu hình từ file này? Các nhóm có trong file sẽ được ghi đè.', { okLabel: 'Khôi phục' })) return;
  const btn = $('#cbRestore'), msg = '#cbRestoreMsg';
  btn.disabled = true; uiSetStatus(msg, 'Đang khôi phục…', '');
  try {
    await cbWithReauth(() => api.configBackup.restoreApply({ body: cbForm(cbFile, { passphrase: cbPass(), overwrite: overwrite ? 'true' : 'false' }) }));
    uiSetStatus(msg, 'Đã khôi phục. Thay đổi có hiệu lực trong ≤ 1 phút; đăng nhập lại nếu quyền thay đổi. Làm tiếp bước 2 và 3.', 'ok');
  } catch (err) { uiSetStatus(msg, err.message, 'error'); btn.disabled = false; }
}

async function cbLoadParts() {
  const files = [...$('#cbParts').files], out = $('#cbPartsOut'), btn = $('#cbLoadParts');
  btn.disabled = true; out.innerHTML = '';
  const rows = [];
  for (const f of files) {
    let cell;
    try {
      const r = await api.configBackup.restoreAttachments({ body: cbForm(f) });
      cell = `${uiTag(r.failed ? 'Có lỗi' : 'Đã nạp')} đã nạp ${uiNumber(r.stored)} · đã có ${uiNumber(r.already)} · bỏ qua ${uiNumber(r.skipped)} · lỗi ${uiNumber(r.failed)}`;
    } catch (err) { cell = `${uiTag('Lỗi')} ${esc(err.message)}`; }
    rows.push(`<tr><td data-label="File">${esc(f.name)}</td><td class="wrap" data-label="Kết quả">${cell}</td></tr>`);
    out.innerHTML = `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>File</th><th>Kết quả</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  }
  btn.disabled = false;
}

async function cbRelink() {
  const out = $('#cbRelinkOut'), btn = $('#cbRelink');
  cbClearFail();
  btn.disabled = true; out.innerHTML = uiLoading();
  try {
    const r = await api.configBackup.restoreRelink({ body: cbForm(cbFile, { passphrase: cbPass() }) });
    const samples = (r.samples || []).length ? `<div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Mẫu không khớp"><table class="data-table table-stack">
      <thead><tr><th>Tên</th><th>Loại</th><th>Bảng</th><th>Lý do</th></tr></thead><tbody>${r.samples.map(s => `<tr><td data-label="Tên">${esc(s.name || UI_DASH)}</td><td data-label="Loại">${esc(s.type || UI_DASH)}</td><td data-label="Bảng">${esc(CB_TABLES[s.table] || s.table || UI_DASH)}</td><td data-label="Lý do">${esc(s.reason || UI_DASH)}</td></tr>`).join('')}</tbody></table></div>` : '';
    const m = r.matched || {};
    const matched = Object.entries(m).map(([k, v]) => `<tr><td data-label="Bảng">${esc(CB_TABLES[k] || k)}</td><td class="num" data-label="Số khớp">${uiNumber(v)}</td></tr>`).join('');
    out.innerHTML = `<p class="muted-sub">Đã xét ${uiNumber(r.ciCount)} đối tượng đang có; không khớp ${uiNumber(r.unmatched)}${r.kept ? `; giữ nguyên ${uiNumber(r.kept)} gán tay đã có ở hệ thống khác` : ''}.</p>
      ${matched ? `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Bảng</th><th class="num">Số khớp</th></tr></thead><tbody>${matched}</tbody></table></div>` : ''}
      ${r.unmatched ? `<p class="muted-sub">Mẫu không khớp (tối đa vài dòng):</p>${samples}` : ''}`;
  } catch (err) { out.innerHTML = ''; uiDropzoneFail($('#cbFile'), err.message, cbRelink); }
  btn.disabled = false;
}
