/* Cài đặt: assessment criteria, thresholds, company logo — moved out of app.js (audit FE-29). */

/* ---------- Search box over a long table (users, data sources): hides the rows without the text. Call again after a redraw. ---------- */
function setRowFind(input, table) {
  const apply = () => {
    const q = uiFold(input.value.trim());
    let shown = 0;
    table.querySelectorAll('tbody tr').forEach(tr => { tr.hidden = !!q && !uiFold(tr.textContent).includes(q); shown += tr.hidden ? 0 : 1; });
    const none = input.closest('.set-find').nextElementSibling;
    if (none && none.hasAttribute('data-set-none')) none.hidden = shown > 0;
  };
  input.oninput = apply;
  apply();
}

/* "Lưu" stays grey until its block ([data-guard]) holds an edit that is not saved yet (uiPanelMark enables it). */
function setIdleSave(btn) {
  const panel = btn && btn.closest('[data-guard]');
  if (!panel) return;
  btn.dataset.idleSave = '';
  uiPanelMark(panel);      // a redrawn block: forget the mark of boxes that are gone
}

/* ---------- Assessment criteria (Storage on/off) ---------- */
function setCriteriaStatus(message, kind) { uiSetStatus('#criteriaStatus', message, kind || ''); }

function updateCriteriaSummary() {
  const cb = $('#criteriaStorageToggle');
  if (cb) cb.checked = !!appState.policy.includeStorage;
}

async function handleStorageCriteriaToggle(e) {
  const enabled = !!e.target.checked;
  appState.policy.includeStorage = enabled;
  try { localStorage.setItem('vco.includeStorage', enabled ? '1' : '0'); } catch (err) { /* ignore */ }
  updateCriteriaSummary();
  refreshAll();
  if (!uiIsAdmin()) {
    setCriteriaStatus(`Chỉ áp dụng trên màn hình của bạn. ${ADMIN_ONLY_NOTE}`, '');
    return;
  }
  try {
    await api.settings.updateThresholds({ body: { include_storage: enabled } });
    setCriteriaStatus(enabled ? 'Đã bật đánh giá Storage (đã lưu cho toàn hệ thống).' : 'Đã tắt đánh giá Storage (đã lưu cho toàn hệ thống).', 'ok');
    uiToast(`Đã ${enabled ? 'bật' : 'tắt'} đánh giá Storage cho toàn hệ thống`, { undo: () => {
      const cb = $('#criteriaStorageToggle');
      cb.checked = !enabled;
      return handleStorageCriteriaToggle({ target: cb });
    } });
  } catch (err) {
    setCriteriaStatus(`Áp dụng cục bộ; không lưu được lên server: ${err.message}`, 'error');
    uiToast(`Áp dụng cục bộ; không lưu được lên server: ${err.message}`);
  }
}

function bindCriteriaDropdown() {
  const cb = $('#criteriaStorageToggle');
  if (cb) cb.addEventListener('change', handleStorageCriteriaToggle);
  $('#thresholdFields')?.addEventListener('input', thresholdSync);      // a disabled "Lưu" takes no click: enable it while typing
  updateCriteriaSummary();
}

/* ---------- Thresholds: nothing changes until "Lưu ngưỡng": a trial value must not show on other pages ---------- */
function setThresholdStatus(message, kind) {
  const el = $('#thresholdStatus');
  if (!el) return;
  el.textContent = message || '';
  el.classList.remove('ok', 'error');
  if (kind) el.classList.add(kind);
}

/* Bounds of schemas.SettingsUpdate: a value outside them is refused here, never silently clamped. [min, max, integer, label] */
const THRESHOLD_LIMITS = {
  idleThresholdInput: [1, 3650, true, 'Ngưỡng VM idle'], cpuOvercommitInput: [0.1, 100, false, 'Overcommit CPU'],
  htFactorInput: [1, 4, false, 'Hệ số Hyperthreading'], ramOvercommitInput: [0.1, 100, false, 'Overcommit RAM'],
};
/* Checks every threshold field ("1,5" reads as 1.5), marks the bad ones and returns their messages. */
function checkThresholds() {
  return Object.entries(THRESHOLD_LIMITS).map(([id, [min, max, int, label]]) => {
    const el = $(`#${id}`), msg = uiRangeError(el, min, max, label, int);
    if (!msg) el.value = el.value.replace('.', ',');
    el.parentElement.querySelector('.field-error')?.remove();
    if (msg) el.insertAdjacentHTML('afterend', `<small class="field-error" id="${id}Err">${esc(msg)}.</small>`);
    el.setAttribute('aria-describedby', msg ? `${id}Err thresholdStatus` : 'thresholdStatus');
    return msg;
  }).filter(Boolean);
}
const sumThresholds = () => uiFormSum($('#thresholdFields'));
const thresholdSummary = () => `CPU ${uiNumber(appState.policy.cpuOvercommitMax, 2)} · HT ${uiNumber(appState.policy.htFactor, 2)} · RAM ${
  uiNumber(appState.policy.ramOvercommitMax, 2)} · VM idle ${uiNumber(appState.policy.idleDays)} ngày`;
const THRESHOLD_POLICY = { idleThresholdInput: 'idleDays', cpuOvercommitInput: 'cpuOvercommitMax',
  htFactorInput: 'htFactor', ramOvercommitInput: 'ramOvercommitMax' };
const thresholdsDirty = () => Object.entries(THRESHOLD_POLICY).some(([id, key]) => {
  const v = $(`#${id}`)?.value;
  return v !== undefined && decimalNum(v) !== Number(appState.policy[key]);
});

/* Lưu / Bỏ thay đổi are live only when there is something to save or drop (same as the other settings blocks). */
function thresholdSync() {
  const clean = !uiIsAdmin() || !thresholdsDirty();
  ['#btnSaveThresholds', '#btnResetThresholds'].forEach(id => { if ($(id)) $(id).disabled = clean; });
}

/* A field changed: check it and say it is not saved yet. */
function handleThresholdInput() {
  thresholdSync();
  const bad = checkThresholds();
  sumThresholds();
  if (bad.length) { setThresholdStatus('Chưa lưu: sửa ô báo đỏ ở trên.', 'error'); return; }
  setThresholdStatus(thresholdsDirty() ? 'Chưa lưu: số mới chỉ dùng sau khi bấm “Lưu ngưỡng”.' : '', null);
}

/* Back to the system-wide values: drops what was typed. */
async function handleResetThresholds() {
  try { const saved = await api.settings.getCurrentThresholds(); if (saved) applyPolicy(saved); }
  catch (err) { setThresholdStatus(`Chưa đọc được ngưỡng đã lưu: ${err.message}`, 'error'); return; }
  checkThresholds();
  sumThresholds();
  thresholdSync();
  refreshAll();
  setThresholdStatus(`Đang dùng ngưỡng đã lưu: ${thresholdSummary()}.`, 'ok');
}

/* Leaving with unsaved thresholds asks first; "discard" puts the saved values back in the boxes. */
uiRegisterUnsaved(thresholdsDirty, () => {
  if (!thresholdsDirty()) return;
  Object.entries(THRESHOLD_POLICY).forEach(([id, key]) => { $(`#${id}`).value = String(appState.policy[key]).replace('.', ','); });
  checkThresholds();
  sumThresholds();
  thresholdSync();
  setThresholdStatus('', null);
});

async function handleSaveThresholds(e) {
  const btn = e.currentTarget;
  const bad = checkThresholds();
  sumThresholds();
  if (bad.length) { setThresholdStatus('Chưa lưu: sửa ô báo đỏ ở trên.', 'error'); $('#thresholdFields [aria-invalid="true"]').focus(); return; }
  if (!thresholdsDirty()) { setThresholdStatus(`Không có thay đổi để lưu: ${thresholdSummary()}.`, 'ok'); return; }
  const next = Object.fromEntries(Object.entries(THRESHOLD_POLICY).map(([id, key]) => [key, decimalNum($(`#${id}`).value)]));
  const text = [['cpuOvercommitMax', 'CPU'], ['htFactor', 'HT'], ['ramOvercommitMax', 'RAM'], ['idleDays', 'VM idle (ngày)']]
    .filter(([k]) => next[k] !== Number(appState.policy[k]))
    .map(([k, label]) => `${label} ${uiNumber(appState.policy[k], 2)} → ${uiNumber(next[k], 2)}`).join(' · ');
  // system-wide: every dashboard, alert and PDF moves with it
  if (!await uiConfirm(`Đổi ngưỡng cho toàn hệ thống: ${text}? Mọi trang, cảnh báo và báo cáo PDF sẽ dùng ngưỡng mới.`,
    { okLabel: 'Lưu cho toàn hệ thống', danger: false })) return;
  btn.disabled = true;
  setThresholdStatus('Đang lưu...', null);
  const was = Object.fromEntries(Object.values(THRESHOLD_POLICY).map(k => [k, Number(appState.policy[k])]));
  const send = async (v) => {
    await api.settings.updateThresholds({ body: {
      idle_days: v.idleDays,
      cpu_overcommit_max: v.cpuOvercommitMax,
      ram_overcommit_max: v.ramOvercommitMax,
      ht_factor: v.htFactor,
    } });
    applyPolicy(v);
    refreshAll();
    thresholdSync();
  };
  try {
    await send(next);
    uiToast('Đã đổi ngưỡng cho toàn hệ thống', { undo: async () => {
      await send(was);
      setThresholdStatus(`Đã trả lại ngưỡng cũ: ${thresholdSummary()}.`, 'ok');
    } });
    setThresholdStatus(`Đã lưu cho toàn hệ thống lúc ${new Date().toLocaleTimeString('vi-VN', { hour12: false })}: ${thresholdSummary()}.`, 'ok');
  } catch (err) {
    setThresholdStatus(`Chưa lưu: ${err.message}`, 'error');
  }
  thresholdSync();
}

/* ---------- Company logo upload (embedded on PDF report covers) ---------- */
function setLogoStatus(message, kind) {
  const el = $('#logoUploadStatus');
  if (!el) return;
  el.textContent = message || '';
  el.classList.remove('ok', 'error');
  if (kind) el.classList.add(kind);
}

function renderLogoPreview(dataUrl) {
  const img = $('#logoUploadImg');
  const emptyLabel = $('#logoUploadEmptyLabel');
  if (!img || !emptyLabel) return;
  const rm = $('#btnRemoveLogo');
  if (rm) rm.hidden = !dataUrl;
  if (dataUrl) {
    img.src = dataUrl;
    img.classList.remove('hidden');
    emptyLabel.classList.add('hidden');
  } else {
    img.removeAttribute('src');
    img.classList.add('hidden');
    emptyLabel.classList.remove('hidden');
  }
}

async function loadCompanyLogo() {
  try {
    const res = await api.settings.getLogo();
    renderLogoPreview(res && res.dataUrl ? res.dataUrl : null);
  } catch (err) {
    renderLogoPreview(null);
  }
}

const MAX_LOGO_UPLOAD_BYTES = 2 * 1024 * 1024;

async function handleLogoFileSelected(e) {
  const file = e.target.files && e.target.files[0];
  e.target.value = '';
  if (!file) return;
  if (file.size > MAX_LOGO_UPLOAD_BYTES) {
    setLogoStatus('Kích thước logo vượt quá 2MB cho phép.', 'error');
    return;
  }
  setLogoStatus('Đang tải logo lên...', null);
  try {
    const dataUrl = await uiFileDataUrl(file);
    const res = await api.settings.uploadLogo({ body: { data_url: dataUrl, filename: file.name } });
    renderLogoPreview(res && res.dataUrl ? res.dataUrl : dataUrl);
    setLogoStatus('Đã lưu logo. Logo sẽ xuất hiện trên báo cáo PDF tiếp theo.', 'ok');
  } catch (err) {
    setLogoStatus(`Tải logo thất bại: ${err.message}`, 'error');
  }
}

async function handleRemoveLogo() {
  const was = $('#logoUploadImg').getAttribute('src');
  setLogoStatus('Đang xoá logo...', null);
  try {
    await api.settings.deleteLogo();
    renderLogoPreview(null);
    setLogoStatus('Đã xoá logo công ty.', 'ok');
    uiToast('Đã xoá logo báo cáo PDF', was ? { undo: async () => {
      await api.settings.uploadLogo({ body: { data_url: was, filename: 'logo' } });
      renderLogoPreview(was);
      setLogoStatus('Đã trả lại logo công ty.', 'ok');
    } } : {});
  } catch (err) {
    setLogoStatus(`Xoá logo thất bại: ${err.message}`, 'error');
  }
}

/* Non-admins keep the on-screen storage what-if, but cannot change thresholds or the logo. */
function applySharedConfigGates() {
  const admin = uiIsAdmin();
  const syncNow = $('#btnSyncNow');      // manual vCenter / NetBackup sync: admins only (decision 16/11)
  if (syncNow) syncNow.classList.toggle('hidden', !admin);
  Object.keys(THRESHOLD_LIMITS).forEach(id => { $(`#${id}`).disabled = !admin; });
  const saveThr = $('#btnSaveThresholds');
  if (saveThr) {
    saveThr.title = admin ? '' : ADMIN_ONLY_NOTE;
    if (!admin) setThresholdStatus(ADMIN_ONLY_NOTE, null);
    else if (($('#thresholdStatus') || {}).textContent?.startsWith(ADMIN_ONLY_NOTE)) setThresholdStatus('', null);
    thresholdSync();
  }
  const pick = $('#logoUploadInput')?.closest('.dropzone');
  if (pick) pick.classList.toggle('hidden', !admin);
  const removeBtn = $('#btnRemoveLogo');
  if (removeBtn) removeBtn.classList.toggle('hidden', !admin);
  if (!admin) setLogoStatus(ADMIN_ONLY_NOTE, null);
  else if (($('#logoUploadStatus') || {}).textContent === ADMIN_ONLY_NOTE) setLogoStatus('', null);
}

function bindLogoUploadDropdown() {
  const input = $('#logoUploadInput');
  const removeBtn = $('#btnRemoveLogo');
  if (input) input.addEventListener('change', handleLogoFileSelected);
  if (removeBtn) removeBtn.addEventListener('click', handleRemoveLogo);
}

/* PDF of the dashboard views. `includeStorage` is always sent when known so the PDF matches the screen; `clusters` / `hosts`:
   null = no filter (param omitted), an array (even empty) = explicit scope; `extra` = report-specific values, empty ones skipped. */
function exportPdfReport(view, vcenter, types, clusters, hosts, includeStorage, months, extra) {
  const query = { view, vcenter: vcenter || 'all' };
  Object.entries(extra || {}).forEach(([k, v]) => { if (v !== null && v !== undefined && v !== '') query[k] = String(v); });
  if (months) query.months = String(months);
  if (includeStorage !== null && includeStorage !== undefined) query.storage = includeStorage ? '1' : '0';
  if (types && types.length) query.types = types.join(',');
  if (clusters !== null && clusters !== undefined) query.clusters = clusters.join(',');
  if (hosts !== null && hosts !== undefined) query.hosts = hosts.join(',');
  if ((view === 'executive' || view === 'technical') && typeof reportAiOn === 'function' && reportAiOn()) query.ai = '1';
  return api.reports.exportPdf.download({ query }, `ico_report_${view}_${Date.now()}.pdf`);
}

function getPlanningParams() {
  const box = $('#planGrowth'), growthRaw = box.value.split(',').map(s => s.trim() === '' ? NaN : Number(s));
  const badGrowth = growthRaw.length > 3 || growthRaw.some(n => !isFinite(n) || n < 0 || n > 100);      // every part must be a number: "5,abc" is not read as 5
  box.setAttribute('aria-invalid', String(badGrowth));
  if (badGrowth) { box.focus(); throw new Error('Tăng trưởng %/quý: nhập 1–3 số từ 0 đến 100, cách nhau bằng dấu phẩy (ví dụ 5,10,20).'); }
  const num = (sel) => { const v = parseFloat($(sel).value); return isFinite(v) ? v : null; };
  return {
    horizon: $('#planHorizon').value,
    growth: growthRaw.join(','),
    node_cores: num('#planNodeCores'),
    node_ram: num('#planNodeRam'),
    lead: num('#planLead') ?? 3,
    target: num('#planTarget') ?? 80,
  };
}

async function handleExportPdf(view, btn) {
  const originalLabel = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = 'Đang tạo PDF...';
  try {
    const vcenterParam = currentVcenterFilter === 'import' ? '__none__' : currentVcenterFilter;
    const findingTypes = getSelectedPdfFindingTypes();
    const clusters = getSelectedPdfClusters();
    const hosts = getSelectedPdfHosts();
    const months = (typeof historyState !== 'undefined' && historyState.months) ? historyState.months : 12;
    const extra = view === 'planning' ? getPlanningParams() : null;
    await exportPdfReport(view, vcenterParam, findingTypes, clusters, hosts, !!appState.policy.includeStorage, months, extra);
  } catch (err) {
    showValidationBanner([`Không thể xuất báo cáo PDF: ${err.message}`], []);
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalLabel;
  }
}

/* License executive summary from the report centre — same scope rules as the License pages. */
async function handleExportLicSummaryPdf(btn) {
  const originalLabel = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = 'Đang tạo PDF...';
  try {
    if (typeof licLoad === 'function') await licLoad(false);
    const sc = licScope();
    await licReportPdf(sc.vcenter, sc.clusters, null);
  } catch (err) {
    showValidationBanner([`Không thể xuất báo cáo license: ${err.message}`], []);
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalLabel;
  }
}

async function handleSyncNow() {
  const btn = $('#btnSyncNow');
  const originalLabel = btn.innerHTML;
  btn.disabled = true;
  // one vCenter only where the page shows the picker: the choice is remembered, elsewhere it is not visible
  const all = currentVcenterFilter === 'all' || currentVcenterFilter === 'import' || !NAV_ITEMS[activeNavId]?.scope?.includes('vcenter'), n = ((sourceStatusCache || {}).items || []).length;
  btn.textContent = all && n ? `Đang đồng bộ ${fmtInt(n)} nguồn…` : 'Đang đồng bộ…';
  try {
    let res = null;
    if (all) {
      res = await syncAllSources();             // every source: vCenter, backup, storage, Dell OME
    } else {
      await api.vcenters.syncOne(currentVcenterFilter);
    }
    await refreshVcenterList();
    await loadLiveData();
    if (res && res.failed) showValidationBanner([res.message], [], [], { title: 'Đồng bộ chưa xong', retry: '#btnSyncNow' });
    else { showValidationBanner([], []); uiToast(res ? res.message : `Đã đồng bộ vCenter ${currentVcenterFilter} lúc ${uiDateTime(new Date())}.`); }
    if (typeof bkInvalidate === 'function') bkInvalidate();
    if (typeof renderHardwareView === 'function' && /^#\/hardware/.test(location.hash)) renderHardwareView();
  } catch (err) {
    showValidationBanner([err.message], [], [], { title: 'Đồng bộ thất bại', retry: '#btnSyncNow' });
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalLabel;
    uiRefocus(btn);      // disabling dropped it
  }
}

/* ---------- Document register: code, version and classification printed on every report ---------- */
async function renderDocumentSettings() {
  const mount = $('#documentsMount');
  if (!mount || !uiIsAdmin()) return;
  if (!mount.childElementCount) mount.innerHTML = uiLoading();
  let out;
  try { out = await api.settings.listDocuments(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const find = $('#docFind')?.value || '';
  mount.innerHTML = `<label class="field set-find"><span class="sr-only">Tìm tài liệu</span><input type="search" id="docFind" placeholder="Tìm tài liệu (tên hoặc mã)" autocomplete="off" value="${esc(find)}"></label>
    <p class="muted-sub" data-set-none hidden>Không có tài liệu nào khớp.</p>
    <div class="table-scroll"><table class="data-table table-stack" id="docTable" data-ui-sort><thead><tr><th>Báo cáo</th><th>Mã tài liệu</th><th>Phiên bản</th><th>Phân loại</th><th>Ô ký</th><th data-nosort><span class="sr-only">Thao tác</span></th></tr></thead><tbody>
    ${out.items.filter(d => d.reportKey).map(d => `<tr><td><b>${esc(d.title)}</b></td><td data-label="Mã tài liệu"><span class="mono">${esc(d.code || '—')}</span></td><td data-label="Phiên bản">${esc(d.version)}</td>
      <td data-label="Phân loại">${esc(out.classifications[d.classification])}</td>
      <td data-label="Ô ký">${esc((d.signers || []).join(' · ') || '—')}</td>
      <td class="stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-doc-edit="${esc(d.reportKey)}" aria-label="Sửa ${esc(d.title)}">Sửa</button></td></tr>`).join('')}
    </tbody></table></div>`;
  setRowFind($('#docFind'), $('#docTable'));
  mount.querySelectorAll('[data-doc-edit]').forEach(b => { b.onclick = () => documentDialog(out.items.find(d => d.reportKey === b.dataset.docEdit), out); });
}

function documentDialog(d, reg) {
  const dlg = uiDialog('docDlg', { title: d.title, narrow: true });
  const legend = (o) => Object.entries(o).map(([k, v]) => `${k} = ${v}`).join(' · ');
  dlg.body.innerHTML = `<form class="ag-form">
    <label class="field"><span>Mã tài liệu</span><input name="code" maxlength="40" class="mono" value="${esc(d.code || '')}" aria-describedby="docCodeHint"></label>
    <p class="muted-sub" id="docCodeHint">Quy tắc của ICO: ITD-Loại-Lĩnh vực-Số. ${esc(legend(reg.kinds))}. ${esc(legend(reg.areas))}. Để trống thì báo cáo in dòng chấm để điền tay.</p>
    <label class="field"><span>Phiên bản</span><input name="version" required maxlength="11" value="${esc(d.version)}" placeholder="1.0"></label>
    <label class="field"><span>Phân loại</span><select name="classification">${Object.entries(reg.classifications).map(([k, v]) => uiOption(k, v, d.classification)).join('')}</select></label>
    ${d.signers ? `<label class="field"><span>Ô ký ở cuối PDF</span><textarea name="signers" rows="4" aria-describedby="docSignHint">${esc(d.signers.join('\n'))}</textarea></label>
    <p class="muted-sub" id="docSignHint">Mỗi dòng một vai trò, tối đa 4. Để trống thì không in ô ký.</p>` : ''}
    <p class="muted-sub" id="docErr" role="alert"></p>
    <div class="src-dialog-actions"><button class="btn btn-ghost btn-sm" type="button" data-doc-close>Huỷ</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" type="submit">Lưu</button></div></form>`;
  const form = dlg.body.querySelector('form');
  form.noValidate = true;
  dlg.body.querySelector('[data-doc-close]').onclick = () => dlg.close();
  const save = async (v) => { await api.settings.updateDocument(d.reportKey, { body: v }); await renderDocumentSettings(); };
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!uiFormValid(form)) return;
    const btn = form.querySelector('[type=submit]');
    btn.disabled = true;
    uiSetStatus('#docErr', '');
    try {
      const v = Object.fromEntries(new FormData(form));
      await save(d.signers ? { ...v, signers: v.signers.split('\n') } : v);
      dlg.close();
      uiToast(`Đã lưu ${d.title}`, { undo: () => save({ code: d.code, version: d.version, classification: d.classification, signers: d.signers }) });
      $(`[data-doc-edit="${CSS.escape(d.reportKey)}"]`)?.focus({ preventScroll: true });
    } catch (err) { btn.disabled = false; uiSetStatus('#docErr', err.message, 'error'); }
  };
  dlg.open();
}
