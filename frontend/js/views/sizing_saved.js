/* Sizing máy chủ — kịch bản đã lưu trên máy chủ (backend/app/routers/sizing_scenarios.py).
   Private to the author unless shared (read-only for others). Everything from the server goes through esc(); row / profile ids
   are always generated here, never taken from stored data. Loaded after views/sizing_io.js. */

const SZ_SAVED_MAX_BYTES = 1024 * 1024;
/* { id, name, owner, shared, mine, rowVersion, sig } of the scenario the draft came from; kept with the draft across reloads. */
const SZ_SAVED_KEY = `${SIZING_STORE_KEY}.saved`;
let szSaved = null;
try { szSaved = JSON.parse(localStorage.getItem(SZ_SAVED_KEY) || 'null'); } catch (e) { /* ignore corrupt storage */ }
function szSavedKeep() {
  try { if (szSaved) localStorage.setItem(SZ_SAVED_KEY, JSON.stringify(szSaved)); else localStorage.removeItem(SZ_SAVED_KEY); } catch (e) { /* storage full / disabled */ }
}

/* Draft in the shape the API stores (no row ids; numbers cleaned like the calculation does). */
function sizingDraftData() {
  const st = sizingState();
  const p = sizingPayload();
  const vms = sizingCleanVms(st.vms);
  const { pick_profile: _p, host_override: _h, ...params } = p.params;
  return { vms, params, profiles: p.profiles, doc: { ...st.doc }, report: { ...(st.report || sizingDefaultReport()) } };
}
const szDraftSig = () => JSON.stringify(sizingDraftData());

function szSavedInfo() {
  const el = $('#szSavedInfo');
  if (!el) return;
  if (!szSaved) { el.textContent = 'Bản nháp đang nằm trong trình duyệt này.'; return; }
  const who = szSaved.mine ? 'của bạn' : `của ${szSaved.owner} — chỉ xem, “Lưu kịch bản” sẽ tạo bản mới`;
  el.textContent = `Đang mở “${szSaved.name}” (${who}${szSaved.shared ? ', đang chia sẻ' : ''}).`;
}

function szSavedRemember(r) {
  szSaved = { id: r.id, name: r.name, owner: r.owner, shared: r.shared, mine: r.mine, rowVersion: r.rowVersion, sig: szDraftSig() };
  szSavedKeep();
  szSavedInfo();
}

const szCanWrite = () => !!szSaved && uiCanEdit('simulate') && (szSaved.mine || uiIsAdmin());

async function szSavedWrite(mode, name, shared, status) {
  const data = sizingDraftData();
  if (new Blob([JSON.stringify(data)]).size > SZ_SAVED_MAX_BYTES) {
    uiSetStatus(status, 'Kịch bản quá lớn để lưu (trên 1 MB) — bớt dòng VM hoặc tách kịch bản.', 'error');
    return false;
  }
  try {
    const r = mode === 'overwrite'
      ? await api.sizing.updateScenario(szSaved.id, { body: { rowVersion: szSaved.rowVersion, name, shared, data } })
      : await api.sizing.createScenario({ body: { name, shared, data } });
    szSavedRemember(r);
    uiToast(`Đã lưu kịch bản “${r.name}”.`);
    return true;
  } catch (err) {
    uiSetStatus(status, err.message, 'error');
    return false;
  }
}

function szSaveDialog() {
  const st = sizingState();
  if (!st.vms.length) { uiToast('Chưa có VM nào để lưu. Thêm VM trước.'); return; }
  const d = uiDialog('szSaveDlg', { title: 'Lưu kịch bản Sizing', narrow: true });
  const over = szCanWrite();
  d.body.innerHTML = `<form class="ui-prompt-form" id="szSaveForm">
      <label class="field"><span>Tên kịch bản</span><input id="szSaveName" maxlength="120" required></label>
      <label class="sz-check"><input type="checkbox" id="szSaveShared"> Chia sẻ cho mọi người dùng app (chỉ đọc)</label>
      <p class="logo-upload-hint">Bản chia sẻ gồm danh sách VM, đơn giá host / license và tên khách hàng. Người khác mở được, muốn sửa thì phải “Lưu thành bản mới”.</p>
      <p class="src-result" id="szSaveMsg" role="status"></p>
      <div class="src-dialog-actions"><span class="src-spacer"></span>
        <button class="btn btn-ghost btn-sm" type="button" data-ui-close2>Huỷ</button>
        ${over ? '<button class="btn btn-secondary btn-sm" type="submit" value="overwrite">Ghi đè bản này</button>' : ''}
        <button class="btn btn-primary btn-sm" type="submit" value="new">Lưu thành bản mới</button></div></form>`;
  $('#szSaveName', d.el).value = (over ? szSaved.name : (st.params.environment || '').trim() || 'Kịch bản Sizing').slice(0, 120);
  $('#szSaveShared', d.el).checked = over && szSaved.shared;
  d.body.querySelector('[data-ui-close2]').onclick = () => d.close();
  $('#szSaveForm', d.el).onsubmit = async (e) => {
    e.preventDefault();
    const name = $('#szSaveName', d.el).value.trim();
    if (!name) { uiSetStatus('#szSaveMsg', 'Cần nhập tên kịch bản.', 'error'); return; }
    const btns = d.body.querySelectorAll('button[type=submit]');
    btns.forEach(b => { b.disabled = true; });
    const ok = await szSavedWrite(e.submitter && e.submitter.value === 'overwrite' ? 'overwrite' : 'new', name, $('#szSaveShared', d.el).checked, '#szSaveMsg');
    btns.forEach(b => { b.disabled = false; });
    if (ok) d.close();
  };
  d.open();
  $('#szSaveName', d.el).focus();
}

async function szSavedApply(id) {
  const st = sizingState();
  if (szDraftSig() !== (szSaved && szSaved.sig) && st.vms.length &&
      !await uiConfirm('Bản nháp hiện tại chưa được lưu và sẽ bị thay bằng kịch bản đã chọn. Tiếp tục mở?', { okLabel: 'Mở kịch bản', danger: false })) return false;
  const r = await api.sizing.getScenario(id);
  const d = r.data || {};
  const hadResult = !!st.result;
  st.vms = sizingTableRows(d.vms);
  st.profiles = (d.profiles || []).map(p => ({ id: nextSizingId(), name: p.name, sockets: p.sockets, coresPerSocket: p.coresPerSocket, ramGB: p.ramGB, diskGB: p.diskGB || 0, unitPrice: p.unitPrice == null ? null : p.unitPrice }));
  if (!st.profiles.length) st.profiles = deepClone(SIZING_DEFAULT_PROFILES).map(p => ({ ...p, id: nextSizingId() }));
  st.params = { ...SIZING_DEFAULT_PARAMS, ...(d.params || {}) };
  st.params.advisory = { ...SIZING_DEFAULT_ADVISORY, ...(st.params.advisory || {}) };
  st.doc = { ...SIZING_DEFAULT_DOC, ...(d.doc || {}) };
  st.report = { ...sizingDefaultReport(), ...(d.report || {}) };
  st.result = null; st.ran = false;
  szShowResult(false); $('#sizingAdjust').classList.add('hidden');
  persistSizing();
  renderSizingView();
  szSavedRemember(r);
  if (hadResult && st.vms.some(v => v.qty > 0)) runSizing(null, false);
  return true;
}

async function szOpenDialog() {
  const d = uiDialog('szOpenDlg', { title: 'Mở kịch bản Sizing', className: 'sz-open-dlg' });
  d.body.innerHTML = '<p class="muted">Đang tải…</p>';
  d.open();
  const paint = async () => {
    let items;
    try { items = (await api.sizing.listScenarios()).items || []; }
    catch (err) { d.body.innerHTML = `<p class="src-result error">${esc(err.message)}</p>`; return; }
    d.body.innerHTML = items.length ? `<div class="table-scroll"><table class="data-table"><thead><tr>
        <th>Tên</th><th>Người tạo</th><th class="num">Số dòng VM</th><th>Cập nhật</th><th>Chia sẻ</th><th></th></tr></thead><tbody>${items.map(r => `<tr>
        <td>${esc(r.name)}</td><td>${esc(r.owner)}${r.mine ? ' (bạn)' : ''}</td><td class="num">${uiNumber(r.vmCount)}</td>
        <td>${esc(uiDateTime(r.updatedAt))}</td><td>${r.shared ? uiTag('Chia sẻ') : ''}</td>
        <td class="sz-open-actions"><button class="btn btn-secondary btn-sm" type="button" data-sz-open="${Number(r.id)}">Mở</button>
          <button class="btn btn-ghost btn-sm" type="button" data-sz-dup="${Number(r.id)}">Nhân bản</button>
          ${uiCanEdit('simulate') && (r.mine || uiIsAdmin()) ? `<button class="btn btn-ghost btn-sm btn-danger" type="button" data-sz-del="${Number(r.id)}" data-name="${esc(r.name)}">Xoá</button>` : ''}</td></tr>`).join('')}</tbody></table></div>
      <p class="src-result" id="szOpenMsg" role="status"></p>`
      : '<div class="empty-note">Chưa có kịch bản nào được lưu hoặc chia sẻ.</div><p class="src-result" id="szOpenMsg" role="status"></p>';
  };
  d.body.onclick = async (e) => {
    const b = e.target.closest('button[data-sz-open],button[data-sz-dup],button[data-sz-del]');
    if (!b) return;
    try {
      if (b.dataset.szOpen) { if (await szSavedApply(b.dataset.szOpen)) d.close(); }
      else if (b.dataset.szDup) {
        const r = await api.sizing.getScenario(b.dataset.szDup);
        await api.sizing.createScenario({ body: { name: uiCloneName(r.name, 120), shared: false, data: r.data } });
        await paint();
      } else if (await uiConfirm(`Xoá kịch bản “${b.dataset.name}”?`, { okLabel: 'Xoá kịch bản' })) {
        await api.sizing.deleteScenario(b.dataset.szDel);
        if (szSaved && String(szSaved.id) === b.dataset.szDel) { szSaved = null; szSavedKeep(); szSavedInfo(); }
        await paint();
      }
    } catch (err) { uiSetStatus('#szOpenMsg', err.message, 'error'); }
  };
  await paint();
}

$('#btnSzSave').addEventListener('click', szSaveDialog);
$('#btnSzOpen').addEventListener('click', szOpenDialog);

/* Hồ sơ giải pháp from the open scenario: carries the VM list + sizing assumptions only (no host profiles). */
function szToCaseDialog() {
  const st = sizingState();
  const { vms, params } = sizingPayload();
  if (!vms.length) { uiAlert('Chưa có dòng VM nào để đưa vào hồ sơ.'); return; }
  const d = uiDialog('szCaseDlg', { title: 'Tạo hồ sơ giải pháp', narrow: true });
  d.body.innerHTML = `<form class="ui-prompt-form" id="szCaseForm">
      <label class="field"><span>Tên hồ sơ</span><input id="szCaseName" maxlength="200" required></label>
      <label class="field"><span>Khách hàng</span><input id="szCaseCustomer" maxlength="200"></label>
      <p class="logo-upload-hint">Hồ sơ chỉ mang danh sách VM và giả định sizing; cấu hình host chọn lại trong hồ sơ.</p>
      <p class="src-result" id="szCaseMsg" role="status"></p>
      <div class="src-dialog-actions"><span class="src-spacer"></span>
        <button class="btn btn-ghost btn-sm" type="button" data-ui-close2>Huỷ</button>
        <button class="btn btn-primary btn-sm" type="submit">Tạo hồ sơ</button></div></form>`;
  $('#szCaseName', d.el).value = ((szSaved && szSaved.name) || (st.params.environment || '').trim() || 'Hồ sơ từ Sizing').slice(0, 200);
  $('#szCaseCustomer', d.el).value = String((st.doc && st.doc.customerName) || '').slice(0, 200);
  d.body.querySelector('[data-ui-close2]').onclick = () => d.close();
  $('#szCaseForm', d.el).onsubmit = async (e) => {
    e.preventDefault();
    const btn = e.submitter;
    btn.disabled = true;
    try {
      const r = await api.solution.createCase({ body: { name: $('#szCaseName', d.el).value.trim(), customer: $('#szCaseCustomer', d.el).value.trim(), vms, params } });
      $('#szCaseMsg', d.el).innerHTML = `Đã tạo hồ sơ. <a href="#/solution/cases?id=${Number(r.id)}">Mở hồ sơ</a>`;
      $('#szCaseMsg', d.el).className = 'src-result ok';
      btn.classList.add('hidden');
    } catch (err) {
      uiSetStatus('#szCaseMsg', err.status === 403 ? 'Bạn không có quyền tạo hồ sơ giải pháp.' : err.message, 'error');
      btn.disabled = false;
    }
  };
  d.open();
  $('#szCaseName', d.el).focus();
}

$('#btnSzToCase').addEventListener('click', szToCaseDialog);
/* Shown only with the BOM module and Chi phí editor rights (the server checks both again); called by renderSizingVmTable. */
function szCaseBtnSync() {
  $('#btnSzToCase').classList.toggle('hidden', !(featureOn('bom') && spendRoleOk('editor') && sizingState().vms.length));
}
