/* =========================================================
   License & Inventory — Inventory & License Assessment module.
   Sub-views: ESXi & phần cứng · Phân loại OS · License assessment ·
   What-if license · Snapshot. All math runs on the backend
   (backend/app/licensing/*); this file only renders and edits inputs
   (OS overrides, rule versions, entitlements, what-if scenarios).
   Scope follows the global vCenter / cluster filters.
   ========================================================= */

const licPutOverride = (o) => api.licensing.upsertOverride({ body: Object.fromEntries(['vcenterKey', 'instanceUuid', 'vm', 'category', 'osVersion', 'osEdition', 'note'].map(k => [k, o[k] ?? null])) });
const LIC_CATEGORY_LABEL = { windows_server: 'Windows Server', windows_client: 'Windows Client', linux: 'Linux', appliance: 'Appliance', other_unknown: 'Chưa rõ' };
const LIC_CONF_LABEL = { confirmed: 'Đã xác nhận', high: 'Cao', medium: 'Trung bình', low: 'Thấp', none: 'Không có' };
const LIC_SOURCE_LABEL = { manual: 'Ghi đè thủ công', tools: 'VMware Tools', config: 'Cấu hình VM', name: 'Tên VM', none: '—' };
const LIC_STATUS = {
  ok: { cls: 'ok', word: 'AN TOÀN', label: 'Đủ license' }, shortfall: { cls: 'crit', word: 'VƯỢT NGƯỠNG', label: 'Thiếu hụt' },
  insufficient_data: { cls: 'warn', word: 'THEO DÕI', label: 'Chưa đủ dữ liệu' }, no_entitlement: { cls: 'na', label: 'Chưa kết luận' },
};
const LIC_KIND_LABEL = { owned: 'Đang sở hữu', none: 'Chưa có (chưa mua)' };
const LIC_RULE_STATUS = { needs_verification: 'Chưa xác minh', verified: 'Đã xác minh', retired: 'Ngừng dùng' };
const LIC_SCENARIOS = [
  { type: 'add_host', label: 'Thêm host' }, { type: 'remove_host', label: 'Giảm host' }, { type: 'resize_host', label: 'Nâng cấp host' },
  { type: 'add_vms', label: 'Thêm VM' }, { type: 'move_vms', label: 'Chuyển workload' },
];

function licState() {
  if (!appState.licensing) {
    appState.licensing = {
      sub: 'hardware', inv: null, assess: null, rules: null, ents: null, snaps: null, bound: false, loading: false,
      clusters: null, scopeClusters: licLoadScopePref(),
      filters: { category: 'all', confidence: 'all', source: 'all', q: '' },
      hwOpen: {}, editing: null, ruleEditing: null,
      whatif: { type: 'remove_host', form: {}, result: null, busy: false },
      viewingSnapshot: null, lastScopeKey: null, folds: {}, sel: new Set(),
    };
  }
  return appState.licensing;
}

const licMoney = (v, cur) => uiMoney(v, cur && cur !== 'mixed' ? cur : '', 0);
/* D6: nothing entered is unknown, not a shortage (display only: the engine result, and its hash, stay as they are). */
const LIC_NOT_DECLARED = 'Chưa khai';
const licNoEnt = (o) => o?.status === 'no_entitlement';
const licShortText = (o, v) => licNoEnt(o) ? LIC_NOT_DECLARED : v;
const licPill = (status) => { const s = LIC_STATUS[status] || { cls: 'na', label: status || '—' }; return s.word ? uiPill(s.cls, s.word, s.label) : uiTag(s.label); };
const licRulePill = (status) => uiTag(LIC_RULE_STATUS[status] || status);
const licDate = (iso) => uiDateTime(iso);
const licBool = (v) => v === true ? 'Bật' : v === false ? 'Tắt' : '—';
const licRange = (a, b) => (a === b || b === null || b === undefined) ? szNum(a) : `${szNum(a)} – ${szNum(b)}`;

/* Purchase scope: a set of "vcenterKey::cluster" keys chosen in the License tab
   (persisted per browser) so a first buying round can cover only some
   production clusters. The global cluster filter, when set, narrows further. */
const LIC_SCOPE_PREF = 'vco.lic.scopeClusters';
function licLoadScopePref() { try { const v = JSON.parse(localStorage.getItem(LIC_SCOPE_PREF) || '[]'); return Array.isArray(v) ? v : []; } catch { return []; } }
function licSaveScopePref(arr) { try { localStorage.setItem(LIC_SCOPE_PREF, JSON.stringify(arr || [])); } catch { /* ignore */ } }

function licKeyLabel(k) { const [vc, cl] = String(k).split('::'); return cl ? `${cl} (${vc})` : k; }

/* Thông số host / HĐH guest are inventory pages: the page scope bar alone narrows them; the cluster chips belong to a license purchase. */
const licInventoryTab = () => ['hardware', 'os'].includes(licState().sub);

function licScope() {
  const st = licState();
  const vc = (typeof currentVcenterFilter !== 'undefined' && currentVcenterFilter && currentVcenterFilter !== 'import') ? currentVcenterFilter : 'all';
  // only keep selected keys that exist in the current vCenter scope
  const avail = new Set((st.clusters || []).map(c => c.key));
  const clusters = licInventoryTab() ? [] : (st.scopeClusters || []).filter(k => !st.clusters || avail.has(k));
  return { vcenter: vc, clusters };      // clusters are picked on the page (several at once), not in the bar on top
}

function renderLicScopeBar() {
  const st = licState();
  const bar = $('#licScopeBar');
  if (!bar) return;
  const list = st.clusters || [];
  if (!list.length) { bar.innerHTML = ''; return; }
  const sc = licScope();
  const sel = new Set(sc.clusters);
  const all = sel.size === 0;
  const chips = list.map(c => {
    const on = all || sel.has(c.key);
    return `<button type="button" class="lic-chip${on ? ' on' : ''}" data-lic-scope="${esc(c.key)}" title="${esc(c.vcenterKey || 'import')} · ${c.hostCount} host · ${szNum(c.physicalCores)} core · ${c.vmCount} VM">${esc(c.cluster)} <span class="lic-chip-sub">${esc(c.vcenterKey || 'import')} · ${c.hostCount} host · ${szNum(c.physicalCores)} core</span></button>`;
  }).join('');
  const inScope = all ? list.length : list.filter(c => sel.has(c.key)).length;
  const note = all ? `Đang tính cho toàn bộ ${list.length} cluster. Bấm vào cluster để giới hạn phạm vi mua license (ví dụ chỉ production trước).`
    : `Phạm vi mua đợt này: <b>${inScope}/${list.length} cluster</b> — ${list.length - inScope} cluster còn lại chưa tính license; báo cáo và snapshot ghi rõ phạm vi này.`;
  // One line by default (the 6+ chips used to fill two rows above the result); <details> opens the picker.
  const summary = all ? `Tất cả ${list.length} cluster` : `${inScope} / ${list.length} cluster`;
  const wasOpen = !!(bar.querySelector('details') || {}).open;
  bar.innerHTML = `<details class="lic-scope"${wasOpen || !all ? ' open' : ''}>
    <summary><span class="lic-scope-label">Phạm vi cluster</span><b>${summary}</b><span class="lic-scope-hint">Đổi</span></summary>
    <div class="lic-scope-body"><button type="button" class="lic-chip${all ? ' on' : ''}" data-lic-scope="__all__">Tất cả</button>${chips}
    <p class="lic-scope-note${!all ? ' partial' : ''}">${note}</p></div></details>`;
}

function licSetStatus(msg, isError = false) { uiSetStatus('#licStatus', msg, isError ? 'error' : '', { hideWhenEmpty: true }); }

/* Scope query shared by the inventory / assess / PDF calls. */
const licQuery = (vcenter, clusters) => ({ vcenter: vcenter || 'all', clusters: clusters && clusters.length ? clusters.join(',') : undefined });
const licReportPdf = (vcenter, clusters, snapshotId) => api.licensing.reportPdf.download({ query: { ...licQuery(vcenter, clusters), snapshot: snapshotId || undefined } }, 'ICO_License_executive_summary.pdf');
const licDownloadXlsx = (payload) => api.exportFiles.exportXlsx.download({ body: payload }, `${payload.filename || 'export'}.xlsx`);

/* ---------- Data loading ---------- */
async function licLoad(force = false) {
  const st = licState();
  const vc0 = licScope().vcenter;
  if (force || !st.clusters || st.clustersVc !== vc0) {
    try { st.clusters = await api.licensing.clustersList({query: {vcenter: vc0 || 'all'}}); st.clustersVc = vc0; } catch (e) { st.clusters = st.clusters || []; }
  }
  const sc = licScope();
  const key = `${sc.vcenter}|${sc.clusters.join(',')}`;
  renderLicScopeBar();
  st.loadingKey = key;      // the newest scope asked for: an older answer that arrives later is dropped
  if (!force && st.inv && st.lastScopeKey === key) { st.loading = false; licSetStatus(''); return; }
  st.loading = true;
  licSetStatus('Đang tải kiểm kê và tính toán license…');
  try {
    // ESXi / Hệ điều hành belong to Tài sản: with the License module off only the inventory is loaded.
    const licOn = featureOn('license');
    const [inv, assess, rules, ents, snaps, vsphere] = await Promise.all([
      api.licensing.inventory({query: licQuery(sc.vcenter, sc.clusters)}), licOn ? api.licensing.assessLive({query: licQuery(sc.vcenter, sc.clusters)}) : null,
      licOn ? api.licensing.listRules() : [], licOn ? api.licensing.listEntitlements() : { items: [] }, licOn ? api.licensing.listSnapshots() : [],
      licOn ? api.licensing.vsphereLicenses({query: sc.vcenter && sc.vcenter !== 'all' ? {vcenter: sc.vcenter} : {}}).catch(() => null) : null,
    ]);
    if (st.loadingKey !== key) return;
    st.inv = inv; st.assess = assess; st.vsphere = vsphere; st.rules = rules; st.ents = ents.items; st.entMeta = ents; st.snaps = snaps;
    st.lastScopeKey = key; st.loadError = null;
    licSetStatus('');
  } catch (e) {
    if (st.loadingKey === key && st.inv && st.lastScopeKey === key) {      // same scope: the figures on screen stay, only the refresh failed
      licSetStatus('');
      uiFail('Chưa tải lại được, đang giữ số liệu cũ', e, async () => { await licLoad(true); renderLicBody(); });
    }
    else if (st.loadingKey === key) { st.loadError = e.message; st.inv = null; st.assess = null; st.lastScopeKey = null; licSetStatus(''); }
  } finally {
    if (st.loadingKey === key) st.loading = false;
  }
}

/* ---------- Binding ---------- */
// Redrawing the body drops the open OS-override editor: ask first when a note was typed.
async function licLeaveEditor() {
  const st = licState();
  if (!st.editing) return true;
  if (!await uiMayLeave()) return false;
  uiMarkClean(); st.editing = null;
  return true;
}
function bindLicensingView() {
  const st = licState();
  if (st.bound) return;
  st.bound = true;
  // Sub-pages (hardware / os / assess / whatif / snapshots) are chosen from the
  // sidebar; the router sets st.sub before calling renderLicensingView().
  $('#btnLicRefresh').addEventListener('click', async () => { if (!await licLeaveEditor()) return; await licLoad(true); renderLicBody(); });
  $('#licScopeBar').addEventListener('click', async (e) => {
    const chip = e.target.closest('[data-lic-scope]');
    if (!chip || chip.classList.contains('disabled') || !await licLeaveEditor()) return;
    const k = chip.dataset.licScope;
    const all = (st.clusters || []).map(c => c.key);
    if (k === '__all__') st.scopeClusters = [];
    else {
      let cur = st.scopeClusters.length ? st.scopeClusters.filter(x => all.includes(x)) : all.slice();
      cur = cur.includes(k) ? cur.filter(x => x !== k) : [...cur, k];
      if (!cur.length) { licSetStatus('Cần ít nhất một cluster trong phạm vi.', true); return; }
      st.scopeClusters = cur.length === all.length ? [] : cur;
    }
    licSaveScopePref(st.scopeClusters);
    st.whatif.result = null;
    await licLoad(false); renderLicBody();
  });
  // Delegated actions inside the body
  $('#licBody').addEventListener('click', onLicBodyClick);
  // category cells act as toggle buttons: Enter / Space like a click
  $('#licBody').addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-lic-cat]')) { e.preventDefault(); onLicBodyClick(e); } });
  $('#licBody').addEventListener('change', onLicBodyChange);
  ['input', 'change'].forEach(k => $('#licBody').addEventListener(k, licMarkStale));
  $('#licBody').addEventListener('toggle', (e) => { const k = e.target.dataset?.licFold; if (k) st.folds[k] = e.target.open; }, true);
  $('#licBody').addEventListener('input', (e) => {
    if (e.target.id === 'licOsSearch') { st.filters.q = e.target.value; renderLicOsTable(); }
  });
}

async function renderLicensingView() {
  bindLicensingView();
  licSetStatus('');      // a message belongs to the sub-page it was raised on
  await licLoad(false);
  await licLoadSnapshot();
  renderLicBody();
}
/* #/license/snapshots?id=N shows that snapshot: Back and reload keep it. */
async function licLoadSnapshot() {
  const st = licState();
  const id = st.sub === 'snapshots' ? Number(uiHashParams().get('id')) : 0;
  st.viewingSnapshot = null; st.snapError = null;
  if (id) try { st.viewingSnapshot = await api.licensing.getSnapshot(id); } catch (e) { st.snapError = e.message; }
}
window.renderLicensingView = renderLicensingView;

function renderLicBody() {
  const st = licState();
  const body = $('#licBody');
  $('#viewLicensing').classList.toggle('lic-inventory', licInventoryTab());
  const needsAssess = !['hardware', 'os'].includes(st.sub);
  if (st.loadError || st.snapError) {
    body.innerHTML = st.loadError ? uiError(`Không tải được dữ liệu license: ${st.loadError}`, 'data-lic-action="reload"')
      : uiError(st.snapError, '', '<a class="btn btn-secondary btn-sm" href="#/license/snapshots">Về danh sách ảnh chụp</a>', 'Không mở được ảnh chụp');
    return;
  }
  if (!st.inv || (needsAssess && !st.assess)) { body.innerHTML = `<div class="empty-note">${st.loading ? 'Đang tải dữ liệu…' : 'Chưa có dữ liệu inventory. Hãy đồng bộ vCenter hoặc import dữ liệu trước.'}</div>`; return; }
  if (st.sub === 'hardware') body.innerHTML = renderLicHardware();
  else if (st.sub === 'os') { body.innerHTML = renderLicOs(); renderLicOsTable(); if (typeof aiGate === 'function') aiGate(body); }
  else if (st.sub === 'assess') body.innerHTML = renderLicAssess();
  else if (st.sub === 'whatif') body.innerHTML = renderLicWhatif();
  else if (st.sub === 'snapshots') body.innerHTML = st.viewingSnapshot ? renderLicAssess() : renderLicSnapshots();
  refreshIcons();
}

/* =========================================================
   Actions
   ========================================================= */
function onLicBodyChange(e) {
  const st = licState();
  const f = e.target.dataset.licFilter;
  if (f) { st.filters[f] = e.target.value; renderLicOsTable(); return; }
  if (e.target.id === 'lwCluster') {
    const f = $('#licWhatifErr'); if (f) uiSetStatus(f, '');
    const spec = licClusterSpec(st.inv.hosts, e.target.value);
    [['lwCores', 'cores'], ['lwSockets', 'sockets'], ['lwRam', 'ramGB']].forEach(([id, k]) => { const el = $(`#${id}`); if (el && el.placeholder) el.placeholder = spec[k] ? `hiện ${szNum(spec[k])}` : ''; });
  }
  if (e.target.dataset.licEntproduct) {
    const m = $('#licEntMetric'); if (m) m.innerHTML = licMetricOptions(st.entMeta, e.target.value, m.value);
    document.querySelectorAll('#licEntForm [data-lic-scopefield]').forEach(f => { f.hidden = licOrgWide(e.target.value); if (f.hidden) f.querySelector('select').value = ''; });
  }
  if (e.target.dataset.licEntkind) {
    const none = e.target.value === 'none';
    const qty = $('#licEntQty'); if (qty) { qty.disabled = none; if (none) qty.value = 0; }
    const lbl = qty?.closest('.field')?.querySelector('label'); if (lbl) lbl.textContent = none ? 'Số lượng (chưa có = 0)' : 'Số lượng';
  }
}

async function onLicBodyClick(e) {
  const st = licState();
  const wtype = e.target.closest('[data-lic-wtype]');
  if (wtype) { st.whatif.type = wtype.dataset.licWtype; st.whatif.result = null; renderLicBody(); return; }
  const catCard = e.target.closest('[data-lic-cat]');
  if (catCard) { if (!await licLeaveEditor()) return; st.filters.category = st.filters.category === catCard.dataset.licCat ? 'all' : catCard.dataset.licCat; renderLicBody(); return; }
  const tog = e.target.closest('[data-hw-toggle]');
  if (tog) { const k = tog.dataset.hwToggle; st.hwOpen[k] = !st.hwOpen[k]; renderLicBody(); $(`[data-hw-toggle="${CSS.escape(k)}"] .lic-toggle`)?.focus(); return; }
  const btn = e.target.closest('[data-lic-action]');
  if (!btn) return;
  const act = btn.dataset.licAction;
  const id = btn.dataset.id ? Number(btn.dataset.id) : null;
  try {
    if (act === 'reload') { if (!await licLeaveEditor()) return; await licLoad(true); renderLicBody(); }
    else if (act === 'hw-expand') { st.inv.hosts.forEach(h => { st.hwOpen[`${h.vcenterKey || 'import'}||${h.cluster || '—'}`] = true; }); renderLicBody(); }
    else if (act === 'hw-collapse') { st.hwOpen = {}; renderLicBody(); }
    else if (act === 'export-hw') await licExportHardware();
    else if (act === 'export-os') await licExportOs();
    else if (act === 'export-assess') await licExportAssess();
    else if (act.startsWith('export-vs-')) await licExportVsphere(btn, act.slice(10));
    else if (act === 'export-pdf') {
      const sc = licScope();
      licSetStatus('Đang tạo PDF executive summary…');
      await licReportPdf(sc.vcenter, sc.clusters, st.viewingSnapshot ? st.viewingSnapshot.id : null);
      licSetStatus('Đã xuất PDF executive summary.');
    }
    else if (act === 'snap-pdf') { licSetStatus(`Đang tạo PDF từ snapshot #${id}…`); await licReportPdf('all', [], id); licSetStatus(`Đã xuất PDF snapshot #${id}.`); }
    else if (act === 'export-whatif') await licExportWhatif();
    else if (act.startsWith('override') && act !== 'override-save' && uiDirty && !await uiConfirmDiscard()) return;      // a typed note is evidence: ask before another VM / close drops it
    else if (act === 'override') { const vm = st.inv.vms[Number(btn.dataset.idx)]; st.overrides = await api.licensing.listOverrides(); st.editing = vm; renderLicOverrideEditor(vm); $('#licOvCat').focus({ preventScroll: true }); }
    else if (act === 'goto-cluster') { const row = $('#licBody tr[data-off]'); if (row) { row.scrollIntoView({ block: 'center' }); row.querySelector('button').focus({ preventScroll: true }); } }
    else if (act === 'override-cancel') { const vm = st.editing; st.editing = null; renderLicOverrideEditor(null); licFocusRow(vm); }
    else if (act === 'override-save') {
      const vm = st.editing;
      if (!licOverrideValid(vm)) return;
      const old = st.overrides?.find(x => x.vcenterKey === (vm.vcenterKey || null) && ((vm.instanceUuid && x.instanceUuid === vm.instanceUuid) || (!x.instanceUuid && x.vm === vm.vm)));
      const saved = await licPutOverride({ vcenterKey: vm.vcenterKey || null, instanceUuid: vm.instanceUuid || null, vm: vm.vm, category: $('#licOvCat').value, osVersion: $('#licOvVer').value.trim() || null, osEdition: $('#licOvEd').value.trim() || null, note: $('#licOvNote').value.trim() || null });
      uiMarkClean(); st.editing = null; await licLoad(true); renderLicBody(); licFocusRow(vm); uiToast(`Đã lưu ghi đè HĐH cho ${vm.vm}`, { undo: async () => { await (old && old.id === saved.id ? licPutOverride(old) : api.licensing.deleteOverride(saved.id)); await licLoad(true); renderLicBody(); } });
    }
    else if (act === 'override-delete') { const old = st.overrides?.find(x => x.id === id); await api.licensing.deleteOverride(id); uiMarkClean(); st.editing = null; await licLoad(true); renderLicBody(); uiToast('Đã xoá ghi đè HĐH', old && { undo: async () => { await licPutOverride(old); await licLoad(true); renderLicBody(); } }); }
    else if (act === 'ent-open') licEntDialog(id);
    else if (act === 'goto-vsphere') { const d = $('#licBody [data-lic-fold="vsphere"]'); uiGoToFold(d); }
    else if (act === 'ent-delete') {
      const x = st.ents.find(e => e.id === id);
      if (!await uiConfirm(`Xoá quyền sử dụng “${x.label}”? Đánh giá thiếu / dư sẽ tính lại.`, { title: 'Xoá quyền sử dụng', okLabel: 'Xoá' })) return;
      await api.licensing.deleteEntitlement(id); await licLoad(true); renderLicBody();
      uiToast(`Đã xoá quyền sử dụng ${x.label}`, { undo: async () => {
        const body = Object.fromEntries(['product', 'kind', 'metric', 'quantity', 'unitPrice', 'currency', 'hasSa', 'scopeVcenter', 'scopeCluster', 'validTo', 'note'].map(k => [k, x[k]]));
        await api.licensing.createEntitlement({ body }); await licLoad(true); renderLicBody();
      } });
    }
    else if (act === 'rule-edit') { st.ruleEditing = st.rules.find(r => r.id === id); renderLicBody(); $('#licRuleParams')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
    else if (act === 'rule-cancel') { st.ruleEditing = null; renderLicBody(); }
    else if (act === 'rule-save') {
      let params;
      const box = btn.closest('.lic-editor'), area = $('#licRuleParams');
      area.setCustomValidity('');
      try { params = JSON.parse(area.value); } catch (err) { area.setCustomValidity(`JSON không hợp lệ: ${err.message}`); }
      area.oninput = () => area.setCustomValidity('');
      if (!uiFormValid(box)) return;
      await api.licensing.newRuleVersion(id, {body: { params, name: $('#licRuleName').value.trim() || null, sourceUrl: $('#licRuleUrl').value.trim() || null, sourceNote: $('#licRuleNote').value.trim() || null, activate: btn.dataset.activate === '1' }});
      st.ruleEditing = null; await licLoad(true); renderLicBody(); uiToast('Đã tạo phiên bản quy tắc mới');
    }
    else if (act === 'rule-activate') { await api.licensing.activateRule(id); await licLoad(true); renderLicBody(); }
    else if (act === 'rule-deactivate') { if (!await uiConfirm('Tắt quy tắc này? Đánh giá sẽ báo thiếu quy tắc cho tới khi kích hoạt phiên bản khác.', { okLabel: 'Tắt quy tắc' })) return; await api.licensing.deactivateRule(id); await licLoad(true); renderLicBody(); }
    else if (act === 'rule-verify') {
      const note = await uiPrompt('Ghi chú xác minh (tài liệu đã đối chiếu, ngày, người):', `Đối chiếu tài liệu nguồn ngày ${uiDateTime(new Date(), 'date')}`, { okLabel: 'Xác minh' });
      if (note === null) return;
      await api.licensing.verifyRule(id, {body: {note}}); await licLoad(true); renderLicBody(); uiToast('Đã ghi nhận xác minh quy tắc');
    }
    else if (act === 'whatif-run') await licRunWhatif();
    else if (act === 'snap-save') {
      const sc = licScope();
      const title = $('#licSnapTitle')?.value.trim() || null;
      const s = await api.licensing.createSnapshot({body: { vcenter: sc.vcenter, clusters: sc.clusters.length ? sc.clusters : null, title }});
      st.snaps = await api.licensing.listSnapshots();
      if (st.sub === 'snapshots') { renderLicBody(); $('#licSnapTitle')?.focus({ preventScroll: true }); }
      uiToast(s.unchanged ? `Không đổi so với ảnh chụp #${s.id}, không lưu thêm. Đặt tiêu đề nếu vẫn muốn lưu.` : `Đã lưu ảnh chụp #${s.id}`);
    }
    else if (act === 'snap-recompute') { const r = await api.licensing.recomputeSnapshot(id); const el = $(`#licRecomp${id}`); if (el) el.innerHTML = r.reproducible ? ' ' + uiPill('ok', 'AN TOÀN', 'Tái lập đúng') : ` ${uiPill('crit', 'VƯỢT NGƯỠNG', `Khác: ${r.recomputedHash}`)}`; }
    else if (act === 'snap-delete') { if (!await uiConfirm(`Xoá ảnh chụp #${id}? Đầu vào và kết quả đã lưu của ảnh chụp này mất hẳn.`, { title: 'Xoá ảnh chụp', okLabel: 'Xoá ảnh chụp' })) return; await api.licensing.deleteSnapshot(id); st.snaps = await api.licensing.listSnapshots(); renderLicBody(); }
  } catch (err) {
    uiFail('Chưa thực hiện được thao tác license', err);
  }
}

/* The what-if result and its Excel belong to the boxes it was run with. */
const licWhatifSig = () => JSON.stringify([licScope(), licState().whatif.type, ...$$('#licBody .sim-form-grid input, #licBody .sim-form-grid select').map(e => e.value)]);
function licMarkStale() {
  const w = licState().whatif;
  if (licState().sub !== 'whatif' || !w.result || !w.sig) return;
  uiStale($('#licBody .sim-result'), licWhatifSig() !== w.sig, 'Chạy kịch bản', [$('#licBody [data-lic-action="export-whatif"]')]);
}
async function licRunWhatif() {
  const st = licState();
  const w = st.whatif;
  const fail = (msg) => uiSetStatus('#licWhatifErr', msg, 'error');
  const split = (v) => { const [vc, cl] = String(v || '').split('||'); return { vc: vc || null, cl }; };
  const num = (id) => { const el = $(`#${id}`); if (!el || el.value === '') return null; const n = Number(el.value); return isFinite(n) ? n : null; };
  const src = split($('#lwCluster')?.value);
  const count = $('#lwCount');
  if (w.type === 'remove_host' && count) {
    const n = st.inv.hosts.filter(h => (h.vcenterKey || '') === (src.vc || '') && h.cluster === src.cl).length;
    count.setCustomValidity(Number(count.value) > n - 1 ? `Cluster ${src.cl} có ${n} host: ${n > 1 ? `giảm tối đa ${n - 1}` : 'không giảm được'}.` : '');
    count.oninput = () => count.setCustomValidity('');
  }
  if (!uiFormValid($('#licBody .sim-form-grid'))) return;
  const scenario = { type: w.type, vcenterKey: src.vc, cluster: src.cl };
  w.form = { cluster: $('#lwCluster')?.value, target: $('#lwTarget')?.value, count: num('lwCount'), cores: num('lwCores'), sockets: num('lwSockets'), ramGB: num('lwRam'), vcpu: num('lwVcpu'), category: $('#lwCat')?.value };
  if (w.form.count) scenario.count = w.form.count;
  if (w.form.cores) scenario.cores = w.form.cores;
  if (w.form.sockets) scenario.sockets = w.form.sockets;
  if (w.form.ramGB) scenario.ramGB = w.form.ramGB;
  if (w.form.vcpu) scenario.vcpu = w.form.vcpu;
  if (w.form.category) scenario.category = w.form.category;
  if (w.type === 'move_vms') {
    const dst = split($('#lwTarget')?.value);
    scenario.sourceCluster = src.cl; scenario.targetCluster = dst.cl; scenario.targetVcenterKey = dst.vc;
    if (dst.cl === src.cl && dst.vc === src.vc) { fail('Cluster đích phải khác cluster nguồn.'); return; }
  }
  if (w.type === 'resize_host' && !scenario.cores && !scenario.sockets && !scenario.ramGB) { fail('Nhập ít nhất một thông số mới (core, socket hoặc RAM).'); return; }
  w.busy = true; renderLicBody();
  let error = '';
  try {
    const sc = licScope();
    w.sig = licWhatifSig();
    w.result = await api.licensing.whatif({body: { vcenter: sc.vcenter, clusters: sc.clusters.length ? sc.clusters : null, scenario }});
  } catch (e) {
    w.result = null; error = `Không chạy được kịch bản: ${e.message}`;
  } finally { w.busy = false; renderLicBody(); }
  if (error) { fail(error); return; }
  uiFocusDetail('#licBody .sim-result .verdict h2');
  $('#licBody .sim-result')?.scrollIntoView({ block: 'start' });
}

/* ---------- Exports (generic server-side xlsx) ---------- */
function licScopeSlug() { const sc = licScope(); return `${sc.vcenter}${sc.clusters.length ? '_' + sc.clusters.map(k => k.split('::')[1]).slice(0, 3).join('_') : ''}`.replace(/[^A-Za-z0-9_-]+/g, '_'); }

async function licExportHardware() {
  const st = licState();
  const cols = [['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['host', 'Host'], ['vendor', 'Vendor'], ['model', 'Model'], ['esxiVersion', 'Hypervisor'], ['esxiBuild', 'Build'], ['cpuModel', 'CPU model'], ['sockets', 'CPU socket'], ['cores', 'Core vật lý'], ['threads', 'Luồng logic'], ['ramGB', 'RAM GB'], ['vmCount', 'Số VM'], ['clusterHa', 'HA'], ['clusterDrs', 'DRS'], ['wsLicensableCores', 'WS licensable core'], ['vmwareCores', 'VMware core'], ['flags', 'Giả định']].map(([key, label]) => ({ key, label }));
  const rows = st.inv.hosts.map(h => ({ ...h, clusterHa: licBool(h.clusterHa), clusterDrs: licBool(h.clusterDrs), flags: (h.flags || []).join(', ') }));
  await licDownloadXlsx({ filename: `ICO_ESXi_inventory_${licScopeSlug()}`, sheets: [{ name: 'ESXi hosts', columns: cols, rows }] });
}

async function licExportOs() {
  const rows = licFilteredVms().map(v => ({ vcenterKey: v.vcenterKey, cluster: v.cluster, host: v.host, vm: v.vm, ipAddress: v.ipAddress || '', hostname: v.os.evidence?.guestHostname || '', power: v.isPoweredOn ? 'Bật' : 'Tắt', vcpu: v.vcpu, ramGB: v.ramGB, category: v.os.categoryLabel, osVersion: v.os.osVersion || '', osEdition: v.os.osEdition || '', source: LIC_SOURCE_LABEL[v.os.source] || v.os.source, confidence: LIC_CONF_LABEL[v.os.confidence] || v.os.confidence, guestId: v.os.evidence?.guestId || '', guestFullName: v.os.evidence?.guestFullName || '', toolsGuestFullName: v.os.evidence?.toolsGuestFullName || '', toolsStatus: UI_TOOLS_LABEL[v.os.evidence?.toolsStatus] || v.os.evidence?.toolsStatus || '', note: v.os.note || '' }));
  const cols = [['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['host', 'Host'], ['vm', 'VM'], ['ipAddress', 'IP'], ['hostname', 'Hostname (guest)'], ['power', 'Trạng thái'], ['vcpu', 'vCPU'], ['ramGB', 'RAM GB'], ['category', 'Phân loại'], ['osVersion', 'Phiên bản HĐH'], ['osEdition', 'Ấn bản'], ['source', 'Nguồn'], ['confidence', 'Độ tin cậy'], ['guestId', 'guestId'], ['guestFullName', 'Cấu hình VM'], ['toolsGuestFullName', 'VMware Tools'], ['toolsStatus', 'Trạng thái Tools'], ['note', 'Ghi chú']].map(([key, label]) => ({ key, label }));
  await licDownloadXlsx({ filename: `ICO_VM_OS_inventory_${licScopeSlug()}`, sheets: [{ name: 'VM OS', columns: cols, rows }] });
}

async function licExportAssess() {
  const st = licState();
  const a = st.viewingSnapshot ? st.viewingSnapshot.result : st.assess;
  const ws = a.windowsServer, vm = a.vmware;
  const summary = [
    { k: 'Kết luận chung', v: LIC_STATUS[a.overallStatus]?.label || a.overallStatus },
    { k: 'Phạm vi', v: `${(a.scope.vcenterKeys || ['Tất cả vCenter']).join(', ')}${a.scope.clusters ? ' · ' + a.scope.clusters.join(', ') : ' · tất cả cluster'}` },
    ...(a.scope.partial ? [{ k: 'Cluster ngoài phạm vi (chưa tính)', v: (a.scope.excludedClusterKeys || []).map(k => k.split('::')[1]).join(', ') }] : []),
    { k: 'Thời điểm tính', v: a.generatedAt || '' }, { k: 'Hash kết quả', v: a.resultHash || '' },
    { k: 'Rule Windows Server', v: a.rules.windows_server ? `${a.rules.windows_server.name} v${a.rules.windows_server.version} (${a.rules.windows_server.status})` : '—' },
    { k: 'Rule VMware', v: a.rules.vmware ? `${a.rules.vmware.name} v${a.rules.vmware.version} (${a.rules.vmware.status})` : '—' },
    { k: 'VMware core nhu cầu', v: vm.demandCores }, { k: 'VMware core quyền sử dụng', v: licShortText(vm, vm.entitledCores) }, { k: 'VMware core thiếu', v: licShortText(vm, vm.shortfallCores) },
    { k: 'WS Standard core nhu cầu', v: `${ws.standard.demandCores}${ws.standard.demandCoresMax !== ws.standard.demandCores ? ' – ' + ws.standard.demandCoresMax : ''}` }, { k: 'WS Standard quyền sử dụng', v: licShortText(ws.standard, ws.standard.entitledCores) }, { k: 'WS Standard thiếu', v: licShortText(ws.standard, ws.standard.shortfallCores) },
    { k: 'WS Datacenter core nhu cầu', v: ws.datacenter.demandCores }, { k: 'WS Datacenter quyền sử dụng', v: licShortText(ws.datacenter, ws.datacenter.entitledCores) }, { k: 'WS Datacenter thiếu', v: licShortText(ws.datacenter, ws.datacenter.shortfallCores) },
    ...[['Standard', ws.standard], ['Datacenter', ws.datacenter], ['VMware', vm]].filter(([, o]) => o.cost).map(([l, o]) => ({ k: `Chi phí bù thiếu ${l}`, v: licShortText(o, o.cost.shortfallCost) })),
    ...ws.formula.map((x, i) => ({ k: `Công thức WS ${i + 1}`, v: x })), ...vm.formula.map((x, i) => ({ k: `Công thức VMware ${i + 1}`, v: x })),
    ...ws.assumptions.map((x, i) => ({ k: `Giả định WS ${i + 1}`, v: licVi(x) })), ...vm.assumptions.map((x, i) => ({ k: `Giả định VMware ${i + 1}`, v: licVi(x) })),
    ...[...ws.dataGaps, ...vm.dataGaps].map((x, i) => ({ k: `Thiếu dữ liệu ${i + 1}`, v: licVi(x) })),
  ];
  const clusters = a.clusters.map(c => ({ vcenterKey: c.vcenterKey, cluster: c.cluster, hostCount: c.hostCount, sockets: c.sockets, physicalCores: c.physicalCores, wsLicensableCores: c.wsLicensableCores, ha: licBool(c.ha), drs: licBool(c.drs), wsVms: c.wsVms, wsVmsLowConfidence: c.wsVmsLowConfidence, unknownVms: c.unknownVms, stdSets: c.standard.sets, stdCores: c.standard.cores, stdCoresMax: c.standard.coresMax, dcCores: c.datacenter.cores, vmwareCores: c.vmwareCores, recommended: c.recommendedEdition || '' }));
  const ccols = [['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['hostCount', 'Host'], ['sockets', 'Socket'], ['physicalCores', 'Core vật lý'], ['wsLicensableCores', 'WS licensable core'], ['ha', 'HA'], ['drs', 'DRS'], ['wsVms', 'VM Windows Server'], ['wsVmsLowConfidence', 'WS confidence thấp'], ['unknownVms', 'VM chưa rõ'], ['stdSets', 'Bộ Standard/host'], ['stdCores', 'WS Standard core'], ['stdCoresMax', 'WS Standard core tối đa'], ['dcCores', 'WS Datacenter core'], ['vmwareCores', 'VMware core'], ['recommended', 'Edition ít core hơn']].map(([key, label]) => ({ key, label }));
  const hcols = [['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['host', 'Host'], ['model', 'Model'], ['esxiVersion', 'Hypervisor'], ['sockets', 'Socket'], ['cores', 'Core vật lý'], ['threads', 'Luồng logic'], ['wsLicensableCores', 'WS licensable core'], ['vmwareCores', 'VMware core'], ['wsVmsOnHost', 'WS VM trên host'], ['vmCount', 'VM']].map(([key, label]) => ({ key, label }));
  const ents = (a.entitlementsUsed || []).map(e => ({ product: e.label || e.product, kind: LIC_KIND_LABEL[e.kind || 'owned'], metric: e.metric, quantity: e.quantity, unitPrice: e.unitPrice, currency: e.currency, hasSa: licBool(e.hasSa), scope: `${e.scopeVcenter || 'Tất cả'} / ${e.scopeCluster || 'Tất cả'}`, note: e.note || '' }));
  const ecols = [['product', 'Sản phẩm'], ['kind', 'Tình trạng'], ['metric', 'Đơn vị'], ['quantity', 'Số lượng'], ['unitPrice', 'Đơn giá'], ['currency', 'Tiền tệ'], ['hasSa', 'SA'], ['scope', 'Phạm vi'], ['note', 'Ghi chú']].map(([key, label]) => ({ key, label }));
  await licDownloadXlsx({ filename: `ICO_License_assessment_${licScopeSlug()}${st.viewingSnapshot ? '_snapshot' + st.viewingSnapshot.id : ''}`, sheets: [
    { name: 'Tóm tắt', columns: [{ key: 'k', label: 'Chỉ tiêu' }, { key: 'v', label: 'Giá trị' }], rows: summary },
    { name: 'Theo cluster', columns: ccols, rows: clusters }, { name: 'Theo host', columns: hcols, rows: a.hosts }, { name: 'Quyền sử dụng', columns: ecols, rows: ents },
  ] });
}

async function licExportWhatif() {
  const r = licState().whatif.result; if (!r) return;
  const rows = Object.entries(r.delta).filter(([, x]) => x && x.before !== null && x.before !== undefined).map(([k, x]) => licWhatifUndeclared(r, k)
    ? { k, before: LIC_NOT_DECLARED, after: LIC_NOT_DECLARED, delta: '' } : { k, before: x.before, after: x.after, delta: x.delta });
  const cap = r.capacityAfter.map((a, i) => ({ cluster: a.cluster, hostsBefore: r.capacityBefore[i].hosts, hostsAfter: a.hosts, cpuBefore: r.capacityBefore[i].cpuPct, cpuAfter: a.cpuPct, ramBefore: r.capacityBefore[i].ramPct, ramAfter: a.ramPct, haBefore: r.capacityBefore[i].haSurvives, haAfter: a.haSurvives }));
  await licDownloadXlsx({ filename: `ICO_License_whatif_${licScopeSlug()}`, sheets: [
    { name: 'Kịch bản', columns: [{ key: 'k', label: 'Mục' }, { key: 'v', label: 'Giá trị' }], rows: [{ k: 'Mô tả', v: r.description }, { k: 'Kết luận capacity', v: r.capacityVerdict }, { k: 'Đề xuất được', v: r.recommendable ? 'Có' : 'Không' }, ...r.insights.map((x, i) => ({ k: `Insight ${i + 1}`, v: x }))] },
    { name: 'License delta', columns: [{ key: 'k', label: 'Chỉ số' }, { key: 'before', label: 'Trước' }, { key: 'after', label: 'Sau' }, { key: 'delta', label: 'Chênh lệch' }], rows },
    { name: 'Capacity', columns: [{ key: 'cluster', label: 'Cluster' }, { key: 'hostsBefore', label: 'Host trước' }, { key: 'hostsAfter', label: 'Host sau' }, { key: 'cpuBefore', label: 'CPU % trước' }, { key: 'cpuAfter', label: 'CPU % sau' }, { key: 'ramBefore', label: 'RAM % trước' }, { key: 'ramAfter', label: 'RAM % sau' }, { key: 'haBefore', label: 'N+1 trước' }, { key: 'haAfter', label: 'N+1 sau' }], rows: cap },
  ] });
}

/* Engine texts stay as computed (they are hashed for snapshot reproducibility); worded for people here — same pairs as
   licensing/assess.py::DISPLAY_TEXT. */
const LIC_VI = [['(needs_verification)', ''], ['confidence medium/low', 'độ tin cậy trung bình / thấp'],
  ['override thủ công', 'ghi đè thủ công'], ['nhập entitlement', 'nhập quyền sử dụng'],
  ['core entitlement VCF/VVF/vSphere', 'core VCF/VVF/vSphere đã có'], ['core entitlement', 'core đã có'],
  ['kết luận compliance', 'kết luận đủ hay thiếu'], ['hoặc override.', 'hoặc ghi đè thủ công.'], ["Rule '", "Quy tắc '"]];
function licVi(text) {
  let t = String(text || '');
  for (const [a, b] of LIC_VI) t = t.split(a).join(b);
  return t.replace(/  /g, ' ').replace(/ \./g, '.');
}
