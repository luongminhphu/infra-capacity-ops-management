/* Report scope filter (cluster / host) for PDF export — moved out of app.js (audit FE-29). */

/* ---------- Report scope filter (cluster/host) for PDF export ---------- */
const SCOPE_PRESET_PATTERNS = {
  production: /prod/i,
  uat: /uat/i,
  dr: /(^|[^a-z])dr([^a-z]|$)|disaster/i,
};
const SCOPE_PRESET_LABELS = { production: 'Production', uat: 'UAT', dr: 'DR' };

function getCheckedValues(selector) {
  return Array.from(document.querySelectorAll(selector)).filter(cb => cb.checked).map(cb => cb.value);
}

function getSelectedPdfClusters() {
  const all = Array.from(document.querySelectorAll('.pdfClusterCb'));
  if (!all.length) return null;
  const checked = all.filter(cb => cb.checked).map(cb => cb.value);
  if (checked.length === all.length) return null; // no filter = every cluster
  return checked;
}

function getSelectedPdfHosts() {
  const toggle = $('#pdfHostNarrowToggle');
  if (!toggle || !toggle.checked) return null; // host narrowing disabled = every host in scope
  const all = Array.from(document.querySelectorAll('.pdfHostCb'));
  if (!all.length) return null;
  return all.filter(cb => cb.checked).map(cb => cb.value);
}

function renderPdfHostList() {
  const container = $('#pdfHostList');
  if (!container) return;
  const clusters = getSelectedPdfClusters();
  const hosts = typeof getHostsForClusters === 'function' ? getHostsForClusters(clusters) : [];
  const prevChecked = new Set(getCheckedValues('.pdfHostCb'));
  const keepPrev = prevChecked.size > 0;
  container.innerHTML = hosts.length
    ? hosts.map(h => `<label class="finding-filter-item"><input type="checkbox" class="pdfHostCb" value="${esc(h)}" ${(!keepPrev || prevChecked.has(h)) ? 'checked' : ''}><span>${esc(h)}</span></label>`).join('')
    : '<div class="scope-empty-note">Không có host trong phạm vi đã chọn</div>';
}

function updateScopeFilterSummary() {
  const summary = $('#scopeFilterSummary');
  if (!summary) return;
  const clusters = getSelectedPdfClusters();
  const hosts = getSelectedPdfHosts();
  const parts = [];
  if (clusters) parts.push(`${clusters.length} cluster`);
  if (hosts) parts.push(`${hosts.length} host`);
  summary.textContent = parts.length ? `Đang giới hạn: ${parts.join(', ')}` : 'Toàn bộ cluster trong vCenter đã chọn';
  summary.classList.toggle('is-narrowed', parts.length > 0);

  const clusterAllCb = $('#pdfClusterAll');
  const clusterBoxes = Array.from(document.querySelectorAll('.pdfClusterCb'));
  if (clusterAllCb) clusterAllCb.checked = clusterBoxes.length > 0 && clusterBoxes.every(cb => cb.checked);

  $$('.scope-quick-btn').forEach(btn => {
    const preset = btn.dataset.scopeQuick;
    if (preset === 'all') {
      btn.classList.toggle('active', clusters === null);
      return;
    }
    const re = SCOPE_PRESET_PATTERNS[preset];
    const matching = clusterBoxes.filter(cb => re.test(cb.value)).map(cb => cb.value).sort();
    const checked = clusterBoxes.filter(cb => cb.checked).map(cb => cb.value).sort();
    btn.classList.toggle('active', matching.length > 0 && JSON.stringify(matching) === JSON.stringify(checked));
  });
}

function populateScopeFilterPresets() {
  const group = $('#scopeQuickGroup');
  if (!group) return;
  const clusters = typeof getClusterList === 'function' ? getClusterList() : [];
  const existing = new Set(['all']);
  Object.keys(SCOPE_PRESET_PATTERNS).forEach(preset => {
    if (clusters.some(c => SCOPE_PRESET_PATTERNS[preset].test(c)) && !group.querySelector(`[data-scope-quick="${preset}"]`)) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'scope-quick-btn';
      btn.dataset.scopeQuick = preset;
      btn.textContent = SCOPE_PRESET_LABELS[preset];
      group.appendChild(btn);
      btn.addEventListener('click', () => applyScopePreset(preset));
    }
    existing.add(preset);
  });
}

function applyScopePreset(preset) {
  const clusterBoxes = Array.from(document.querySelectorAll('.pdfClusterCb'));
  if (preset === 'all') {
    clusterBoxes.forEach(cb => { cb.checked = true; });
  } else {
    const re = SCOPE_PRESET_PATTERNS[preset];
    clusterBoxes.forEach(cb => { cb.checked = re.test(cb.value); });
  }
  renderPdfHostList();
  updateScopeFilterSummary();
}

function populatePdfScopeFilter() {
  const container = $('#pdfClusterList');
  if (!container) return;
  const clusters = typeof getClusterList === 'function' ? getClusterList() : [];
  const prevChecked = new Set(getCheckedValues('.pdfClusterCb'));
  const keepPrev = prevChecked.size > 0;
  container.innerHTML = clusters.length
    ? clusters.map(c => `<label class="finding-filter-item"><input type="checkbox" class="pdfClusterCb" value="${esc(c)}" ${(!keepPrev || prevChecked.has(c)) ? 'checked' : ''}><span>${esc(c)}</span></label>`).join('')
    : '<div class="scope-empty-note">Chưa có cluster nào</div>';
  populateScopeFilterPresets();
  renderPdfHostList();
  updateScopeFilterSummary();
}

function bindPdfScopeFilterDropdown() {
  const clusterAllCb = $('#pdfClusterAll');
  if (clusterAllCb) {
    clusterAllCb.addEventListener('change', () => {
      document.querySelectorAll('.pdfClusterCb').forEach(cb => { cb.checked = clusterAllCb.checked; });
      renderPdfHostList();
      updateScopeFilterSummary();
    });
  }
  const hostToggle = $('#pdfHostNarrowToggle');
  const hostList = $('#pdfHostList');
  if (hostToggle && hostList) {
    hostToggle.addEventListener('change', () => {
      hostList.classList.toggle('hidden', !hostToggle.checked);
      updateScopeFilterSummary();
    });
  }
  $$('.scope-quick-btn').forEach(btn => btn.addEventListener('click', () => applyScopePreset(btn.dataset.scopeQuick)));
  ['#pdfClusterList', '#pdfHostList'].forEach(sel => {
    const list = $(sel);
    if (!list) return;
    list.addEventListener('change', e => {
      if (e.target.classList.contains('pdfClusterCb')) { renderPdfHostList(); updateScopeFilterSummary(); }
      else if (e.target.classList.contains('pdfHostCb')) { updateScopeFilterSummary(); }
    });
  });
}

function getSelectedPdfFindingTypes() {
  const all = Array.from(document.querySelectorAll('.pdfFindingTypeCb'));
  const checked = all.filter(cb => cb.checked).map(cb => cb.value);
  if (checked.length === all.length) return null; // no filter = every type
  return checked;
}

function updatePdfFindingFilterSummary() {
  const all = Array.from(document.querySelectorAll('.pdfFindingTypeCb'));
  const checkedCount = all.filter(cb => cb.checked).length;
  const summary = $('#pdfFindingFilterSummary');
  if (!summary) return;
  summary.textContent = checkedCount === all.length ? 'Tất cả loại phát hiện' : `Đang chọn ${checkedCount}/${all.length} loại`;
  summary.classList.toggle('is-narrowed', checkedCount !== all.length);
  const allCb = $('#pdfFindingTypeAll');
  if (allCb) allCb.checked = checkedCount === all.length;
}

function bindPdfFindingFilterDropdown() {
  const allCb = $('#pdfFindingTypeAll');
  const typeCbs = Array.from(document.querySelectorAll('.pdfFindingTypeCb'));
  if (allCb) {
    allCb.addEventListener('change', () => {
      typeCbs.forEach(cb => { cb.checked = allCb.checked; });
      updatePdfFindingFilterSummary();
    });
  }
  typeCbs.forEach(cb => cb.addEventListener('change', updatePdfFindingFilterSummary));
  updatePdfFindingFilterSummary();
}

/* ---------- vCenter scope of the top bar: remembered per user; "Chỉ dữ liệu import" only where imported rows are read ---------- */
function scopeApplyPrefs() {
  const link = scopeFromUrl(), v = link ? link.svc || 'all' : uiPref('vcenterScope'), sel = $('#vcenterSelect');      // a shared link wins for this visit; the remembered scope stays as it was
  if (link) appState.filters = { cluster: link.scl || 'all', host: link.sh || 'all' };
  // a placeholder option: refreshVcenterList (app.js) keeps the current value when the real list still has it
  if (v && sel) sel.innerHTML = `<option value="${esc(v)}" selected>${esc(v)}</option>`;
}
/* The scope lives in the address of every page that reads it (svc / scl / sh: names no page uses for its own filters), so a reload, Back or a shared
   link shows the same numbers. The owner filter is personal and is not in the link; its own bar says when it is on. */
const SCOPE_URL = { svc: 'vcenter', scl: 'cluster', sh: 'host' };
function scopeFromUrl() {
  const p = uiHashParams(), v = Object.fromEntries(Object.keys(SCOPE_URL).map(k => [k, p.get(k) || '']));
  return v.svc || v.scl || v.sh ? v : null;
}
const scopeNow = () => ({ svc: currentVcenterFilter === 'all' ? '' : currentVcenterFilter, scl: appState.filters.cluster === 'all' ? '' : appState.filters.cluster, sh: appState.filters.host === 'all' ? '' : appState.filters.host });
const scopePageHas = (kind) => ((NAV_ITEMS[activeNavId] || {}).scope || []).includes(kind);
const scopeActive = () => Object.entries(scopeNow()).some(([k, v]) => v && scopePageHas(SCOPE_URL[k]));
function scopeWriteUrl() {
  if (!appState.reportTimestamp) return;      // nothing loaded yet: the address still holds what to open
  const now = scopeNow();
  uiSetHashParams(Object.fromEntries(Object.entries(now).map(([k, v]) => [k, scopePageHas(SCOPE_URL[k]) ? v : ''])));
  Object.entries({ svc: '#vcenterSelect', scl: '#filterCluster', sh: '#filterHost' }).forEach(([k, s]) => $(s)?.classList.toggle('is-set', !!now[k]));
  $('#btnScopeClear')?.classList.toggle('hidden', !scopeActive());
}
function scopeSet(vc, cluster, host) {
  const sel = $('#vcenterSelect'), reload = vc !== currentVcenterFilter;
  if (![...sel.options].some(o => o.value === vc)) { uiToast(`Đường dẫn chọn vCenter “${vc}” nhưng ICO không còn nguồn này: đang hiện mọi vCenter.`); vc = 'all'; }
  appState.filters = { cluster, host };
  sel.value = vc;
  if (reload) { currentVcenterFilter = vc; apiCacheClear(); loadLiveData(); } else refreshAll();
}
window.addEventListener('ico:navigated', () => {
  if (!appState.reportTimestamp) return;
  const link = scopeFromUrl(), now = scopeNow();
  if (link && Object.keys(now).some(k => scopePageHas(SCOPE_URL[k]) && link[k] !== now[k])) scopeSet(link.svc || 'all', link.scl || 'all', link.sh || 'all');
  else scopeWriteUrl();
});
document.addEventListener('click', (e) => { if (e.target.closest('#btnScopeClear')) { uiSetPref('vcenterScope', 'all'); scopeSet('all', 'all', 'all'); $('#vcenterSelect').focus(); } });
const SCOPE_NO_IMPORT = /^#\/(health|capacity\/contention)\b/;
document.addEventListener('change', (e) => { if (e.target.id === 'vcenterSelect') uiSetPref('vcenterScope', e.target.value); });
window.addEventListener('ico:navigated', () => {
  const opt = document.querySelector('#vcenterSelect option[value="import"]');
  if (opt) opt.hidden = opt.disabled = SCOPE_NO_IMPORT.test(location.hash);
});
/* One line on a page that does not read imported rows while that scope is chosen; '' otherwise. */
const scopeImportNote = () => (currentVcenterFilter === 'import' ? uiNote('Phạm vi “Chỉ dữ liệu import” không áp dụng cho trang này: đang hiện mọi vCenter.') : '');
