// @ts-check
/* =========================================================
   API wrapper — talks to the FastAPI backend.
   All requests use credentials:'include' so the httpOnly JWT
   session cookie set by /api/auth/login is sent automatically.
   ========================================================= */

const API_BASE = '/api';

/* Query string with a repeated `policy=` parameter (backup NAS what-if). */
function apiQuery(params, policies = []) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => (Array.isArray(v) ? v : [v]).forEach(x => qs.append(k, x)));      // an array repeats the key
  policies.forEach(p => qs.append('policy', p));
  return qs;
}

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/* Every failed call says what happened and what to do next (one place for pages, dialogs and downloads):
   the server's detail when it gave one, otherwise the cause by status; a server fault also carries the request id
   an admin traces in Hệ thống → Nhật ký. */
function apiError(status, detail, res) {
  const rid = res && res.headers.get('X-Request-ID');
  const why = {
    0: 'Không kết nối được máy chủ ICO (mạng, VPN hoặc máy chủ đang khởi động lại). Kiểm tra kết nối rồi thử lại.',
    403: 'Tài khoản của bạn không có quyền với mục này. Cần quyền thì hỏi quản trị viên ICO.',
    404: 'Không tìm thấy dữ liệu này: có thể đã bị xoá hoặc link đã cũ. Mở lại từ menu hoặc tìm bằng Ctrl K.',
    409: 'Dữ liệu vừa được người khác sửa. Tải lại trang rồi làm lại.',
    413: 'File quá lớn. Chọn file nhỏ hơn rồi tải lên lại.',
    429: 'Gửi quá nhiều yêu cầu. Đợi một phút rồi thử lại.',
  }[status] || (status >= 500 ? 'Máy chủ ICO gặp lỗi khi xử lý. Thử lại sau ít phút; lặp lại thì báo quản trị viên.' : `Yêu cầu không hợp lệ (${status}).`);
  const text = typeof detail === 'string' && detail.trim() ? detail.trim() : why;
  return new ApiError(status, status >= 500 && rid ? `${text} Mã yêu cầu: ${rid}.` : text);
}

/* One retry for a read (GET) that met a pod restarting during a deploy (network error, 502 / 504) or a busy pod (503 +
   Retry-After): it is safe to repeat, and the user sees the page instead of an error. Writes are never retried. */
const API_RETRY_STATUS = new Set([502, 503, 504]);

async function apiFetch(url, init) {
  const read = !init.method || init.method === 'GET';
  try {
    const res = await fetch(url, init);
    if (!read || !API_RETRY_STATUS.has(res.status)) return res;
    const wait = Math.min(Number(res.headers.get('Retry-After')) || 1, 5) * 1000;
    await new Promise(r => setTimeout(r, wait));
  } catch (err) {
    if (!read) throw err;
    await new Promise(r => setTimeout(r, 1000));
  }
  return fetch(url, init);
}

async function apiRequest(path, options = {}) {
  if (typeof ownerScopeApply === 'function') path = ownerScopeApply(path);     // owner filter on scoped pages (G2c)
  let res;
  try {
    res = await apiFetch(API_BASE + path, {
      credentials: 'include',
      headers: options.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch (err) { throw apiError(0); }

  // A refused login is a 401 too: let it fall through so the server's reason (wrong password, passkey only…) is shown.
  if (res.status === 401 && path !== '/auth/login') {
    // Session expired or not authenticated — bounce back to login screen.
    if (window.onApiUnauthorized) window.onApiUnauthorized();
    throw new ApiError(401, 'Phiên đăng nhập đã hết hạn.');
  }

  let data = null;
  const text = await res.text();
  if (text) {
    try { data = JSON.parse(text); } catch { data = text; }
  }

  if (!res.ok) throw apiError(res.status, data && data.detail, res);
  if (options.method && options.method !== 'GET' && !API_CACHE_KEEP.test(path.split('?')[0])) apiCacheClear();   // a write may change any page's data
  return data;
}

/* Stale-while-revalidate for the heavy read-only pages: an answer younger than `ttl` s is returned at once and, when older
   than 15 s, refreshed in the background (`onFresh(data)` only if it differs, ignoring time fields). The key is the path
   after the owner filter. Cleared by every successful write (except prefs / simulate / AI), vCenter or owner change, sync,
   login and logout. A failed background call drops the entry. */
const API_CACHE_KEEP = /^\/(me\/prefs|dr\/simulate|ai\/.*)$/;
const API_CACHE_TIME_KEYS = new Set(['computedAt', 'checkedAt', 'hoursSince', 'startedAt', 'generatedAt', 'generated_at', 'now', 'updatedAt']);
const apiCache = new Map();
let apiCacheGen = 0;
function apiCacheClear() { apiCache.clear(); apiCacheGen++; }
const apiStable = (d) => JSON.stringify(d, (k, v) => (API_CACHE_TIME_KEYS.has(k) ? undefined : v));

/** @param {string} path @param {{ ttl?: number, onFresh?: Function, fresh?: boolean }} [opts] */
async function apiCached(path, { ttl = 60, onFresh, fresh = false } = {}) {
  const key = typeof ownerScopeApply === 'function' ? ownerScopeApply(path) : path;
  const hit = apiCache.get(key);
  const age = hit ? (Date.now() - hit.at) / 1000 : Infinity;
  const load = async () => {
    const gen = apiCacheGen;
    const data = await apiRequest(path);
    if (gen === apiCacheGen) apiCache.set(key, { data, at: Date.now(), sig: apiStable(data) });
    return data;
  };
  if (fresh || age > ttl) return load();
  if (age > 15 && !hit.busy) {
    hit.busy = true;
    load().then(d => { if (onFresh && apiStable(d) !== hit.sig) onFresh(d); })
      .catch(() => { if (apiCache.get(key) === hit) apiCache.delete(key); });
  }
  return hit.data;
}

/* onFresh for a page: redraw only while the same route is open and nothing is being edited; otherwise offer a button. */
function apiFreshRedraw(mount, redraw) {
  const route = () => location.hash.split('?')[0];          // page filters live in the query part: same page, still redraw
  const hash = route();
  return () => {
    const a = document.activeElement;
    const busy = document.querySelector('dialog[open]') || (a && mount.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName));
    if (!mount.isConnected || route() !== hash) return;
    if (!busy) { const y = window.scrollY; Promise.resolve(redraw()).then(() => window.scrollTo(0, y)); return; }
    if (mount.querySelector('[data-api-fresh]')) return;
    mount.insertAdjacentHTML('afterbegin', `<div class="empty-note" data-api-fresh>Có số liệu mới — <button class="btn btn-ghost btn-sm" type="button">Làm mới</button></div>`);
    mount.querySelector('[data-api-fresh] button').onclick = () => redraw();
  };
}

const api = {
  login: (username, password) => apiRequest('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  logout: () => apiRequest('/auth/logout', { method: 'POST' }),
  me: () => apiRequest('/auth/me'),
  authConfig: () => apiRequest('/auth/config'),

  listVcenters: () => apiRequest('/vcenters'),
  syncVcenter: (key) => apiRequest(`/vcenters/${encodeURIComponent(key)}/sync`, { method: 'POST' }),

  getLatestData: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return apiRequest(`/data/latest${qs ? '?' + qs : ''}`);
  },

  getTrend: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return apiRequest(`/dashboard/trend${qs ? '?' + qs : ''}`);
  },

  getComplianceFindings: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return apiRequest(`/compliance/findings${qs ? '?' + qs : ''}`);
  },

  importData: (payload) => apiRequest('/import', { method: 'POST', body: JSON.stringify(payload) }),

  getSettings: () => apiRequest('/settings'),
  updateSettings: (payload) => apiRequest('/settings', { method: 'PUT', body: JSON.stringify(payload) }),

  /* PDF report is a binary download, not JSON — bypasses apiRequest and
     streams the response straight into a file-save via an object URL. */
  downloadPdfReport: async (view, vcenter, types, clusters, hosts, includeStorage, months, extra) => {
    const params = { view, vcenter: vcenter || 'all' };
    // Report-specific extras (e.g. planning assumptions); skip empty values.
    if (extra) Object.entries(extra).forEach(([k, v]) => { if (v !== null && v !== undefined && v !== '') params[k] = String(v); });
    // Snapshot-history window (3/6/12 months) for the trend section + VM appendix.
    if (months) params.months = String(months);
    // Storage criteria toggle: always sent explicitly so the PDF matches what
    // the user currently sees on the dashboard (backend falls back to the
    // persisted setting only when this param is omitted).
    if (includeStorage !== null && includeStorage !== undefined) params.storage = includeStorage ? '1' : '0';
    if (types && types.length) params.types = types.join(',');
    // clusters/hosts: null means "no filter" (omit param entirely). A non-null
    // array means the user explicitly scoped the export, so send the param even
    // when empty (0 items selected) so the backend can tell "filter to nothing"
    // apart from "no filter at all".
    if (clusters !== null && clusters !== undefined) params.clusters = clusters.join(',');
    if (hosts !== null && hosts !== undefined) params.hosts = hosts.join(',');
    if ((view === 'executive' || view === 'technical') && typeof reportAiOn === 'function' && reportAiOn()) params.ai = '1';
    const qs = new URLSearchParams(params).toString();
    await uiDownload(`${API_BASE}/reports/pdf?${qs}`, {}, `ico_report_${view}_${Date.now()}.pdf`);
  },

  // Excel export of the rows currently shown in an Inventory table.
  // payload: { filename, sheets: [{ name, columns: [{key,label,fmt}], rows }] }
  downloadXlsx: (payload) => uiDownload(`${API_BASE}/export/xlsx`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }, `${payload.filename || 'export'}.xlsx`),

  // `clusters`: null/undefined = every cluster; array = only those clusters (project-team scope).
  getResourceHistory: (vcenter, months, group, clusters) => {
    const params = { vcenter: vcenter || 'all', months: String(months || 12), group: group || 'cluster' };
    if (Array.isArray(clusters)) params.clusters = clusters.join(',');
    return apiRequest(`/dashboard/history?${new URLSearchParams(params).toString()}`);
  },
  getVmChanges: (vcenter, months, clusters, hosts) => {
    const params = { vcenter: vcenter || 'all', months: String(months || 12) };
    if (Array.isArray(clusters)) params.clusters = clusters.join(',');
    if (Array.isArray(hosts)) params.hosts = hosts.join(',');
    return apiRequest(`/dashboard/vm-changes?${new URLSearchParams(params).toString()}`);
  },

  // Executive page in one request (trend, byVcenter, brief, history, vmChanges) — audit API-02.
  getExecutiveOverview: (params = {}) => apiRequest(`/dashboard/executive?${new URLSearchParams(params).toString()}`),

  getManagementBrief: (vcenter, includeStorage) => {
    const qs = new URLSearchParams({ vcenter: vcenter || 'all', storage: includeStorage ? '1' : '0' }).toString();
    return apiRequest(`/reports/brief?${qs}`);
  },

  // Host sizing from a requested-VM list
  getSizingDefaults: () => apiRequest('/sizing/defaults'),
  calcSizing: (payload) => apiRequest('/sizing/calc', { method: 'POST', body: JSON.stringify(payload) }),
  importSizingFile: (file) => { const fd = new FormData(); fd.append('file', file, file.name); return apiRequest('/sizing/import', { method: 'POST', body: fd }); },
  listSizingScenarios: () => apiRequest('/sizing/scenarios'),
  getSizingScenario: (id) => apiRequest(`/sizing/scenarios/${Number(id)}`),
  createSizingScenario: (body) => apiRequest('/sizing/scenarios', { method: 'POST', body: JSON.stringify(body) }),
  updateSizingScenario: (id, body) => apiRequest(`/sizing/scenarios/${Number(id)}`, { method: 'PUT', body: JSON.stringify(body) }),
  createSolutionCase: (body) => apiRequest('/solution/cases', { method: 'POST', body: JSON.stringify(body) }),
  deleteSizingScenario: (id) => apiRequest(`/sizing/scenarios/${Number(id)}`, { method: 'DELETE' }),
  downloadSizingTemplate: () => api._downloadBlob(`${API_BASE}/sizing/template`, { method: 'GET' }, 'ICO_Sizing_mau.xlsx'),
  downloadSizingPdf: (payload) => api._downloadBlob(`${API_BASE}/sizing/pdf`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }, 'ICO_De_xuat_cau_hinh_may_chu.pdf'),
  downloadSizingXlsx: (payload) => api._downloadBlob(`${API_BASE}/sizing/export`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }, 'ICO_Sizing.xlsx'),

  _downloadBlob: (url, options, fallbackName) => uiDownload(url, options, fallbackName),   // old name kept for callers


  // ---- Inventory & License Assessment ----
  _licQs: (vcenter, cluster, clusters) => new URLSearchParams({ vcenter: vcenter || 'all', ...(cluster && cluster !== 'all' ? { cluster } : {}), ...(clusters && clusters.length ? { clusters: clusters.join(',') } : {}) }),
  licClusters: (vcenter) => apiRequest(`/licensing/clusters?${new URLSearchParams({ vcenter: vcenter || 'all' })}`),
  licInventory: (vcenter, cluster, clusters) => apiRequest(`/licensing/inventory?${api._licQs(vcenter, cluster, clusters)}`),
  licAssess: (vcenter, cluster, clusters) => apiRequest(`/licensing/assess?${api._licQs(vcenter, cluster, clusters)}`),
  licReportPdf: (vcenter, cluster, clusters, snapshotId) => { const qs = api._licQs(vcenter, cluster, clusters); if (snapshotId) qs.set('snapshot', snapshotId); return api._downloadBlob(`${API_BASE}/licensing/report/pdf?${qs}`, { method: 'GET' }, 'ICO_License_executive_summary.pdf'); },
  licRules: () => apiRequest('/licensing/rules'),
  licRuleVersion: (id, payload) => apiRequest(`/licensing/rules/${id}/versions`, { method: 'POST', body: JSON.stringify(payload) }),
  licRuleActivate: (id) => apiRequest(`/licensing/rules/${id}/activate`, { method: 'POST' }),
  licRuleDeactivate: (id) => apiRequest(`/licensing/rules/${id}/deactivate`, { method: 'POST' }),
  licRuleVerify: (id, note) => apiRequest(`/licensing/rules/${id}/verify`, { method: 'POST', body: JSON.stringify({ note }) }),
  licEntitlements: () => apiRequest('/licensing/entitlements'),
  licEntitlementCreate: (payload) => apiRequest('/licensing/entitlements', { method: 'POST', body: JSON.stringify(payload) }),
  licEntitlementUpdate: (id, payload) => apiRequest(`/licensing/entitlements/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  licEntitlementDelete: (id) => apiRequest(`/licensing/entitlements/${id}`, { method: 'DELETE' }),
  licOverrides: () => apiRequest('/licensing/overrides'),
  licOverrideSave: (payload) => apiRequest('/licensing/overrides', { method: 'PUT', body: JSON.stringify(payload) }),
  licOverrideDelete: (id) => apiRequest(`/licensing/overrides/${id}`, { method: 'DELETE' }),
  licSnapshots: () => apiRequest('/licensing/assessments'),
  licSnapshotCreate: (payload) => apiRequest('/licensing/assessments', { method: 'POST', body: JSON.stringify(payload) }),
  licSnapshotGet: (id) => apiRequest(`/licensing/assessments/${id}`),
  licSnapshotRecompute: (id) => apiRequest(`/licensing/assessments/${id}/recompute`, { method: 'POST' }),
  licSnapshotDelete: (id) => apiRequest(`/licensing/assessments/${id}`, { method: 'DELETE' }),
  licWhatif: (payload) => apiRequest('/licensing/whatif', { method: 'POST', body: JSON.stringify(payload) }),

  // ---- Backup (NetBackup) ----
  bkServers: () => apiRequest('/backup/servers'),
  bkSync: (key) => apiRequest(`/backup/servers/${encodeURIComponent(key)}/sync`, { method: 'POST' }),
  bkSyncAll: () => apiRequest('/backup/sync-all', { method: 'POST' }),
  bkSummary: (server, days) => apiRequest(`/backup/summary?${new URLSearchParams({ server: server || 'all', days: days || 7 })}`),
  bkJobs: (params) => { const qs = new URLSearchParams(); Object.entries(params || {}).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) qs.set(k, v); }); return apiRequest(`/backup/jobs?${qs}`); },
  bkScope: () => apiRequest('/backup/scope'),
  bkScopeSave: (rules) => apiRequest('/backup/scope', { method: 'PUT', body: JSON.stringify({ rules }) }),
  bkSchedules: () => apiRequest('/backup/schedules'),
  bkSchedulesSave: (rules) => apiRequest('/backup/schedules', { method: 'PUT', body: JSON.stringify({ rules }) }),
  bkSchedulesImport: (file) => { const fd = new FormData(); fd.append('file', file); return apiRequest('/backup/schedules/import', { method: 'POST', body: fd }); },
  bkRestorePoints: (key) => apiRequest(`/dr/clients/${encodeURIComponent(key)}`),
  bkSimulate: (body) => apiRequest('/dr/simulate', { method: 'POST', body: JSON.stringify(body) }),
  bkThresholds: () => apiRequest('/backup/thresholds'),
  bkThresholdsSave: (payload) => apiRequest('/backup/thresholds', { method: 'PUT', body: JSON.stringify(payload) }),
  /* `policies` = NAS what-if scenario ("<nbuKey>|<name>" or a bare name), repeated `policy=` */
  bkReportPdf: (server, days, appendix = true, view = 'executive', policies = [], extra = {}) => api._downloadBlob(`${API_BASE}/backup/report/pdf?${apiQuery({ server: server || 'all', days: days || 7, appendix: appendix ? 'true' : 'false', view, ...(typeof reportAiOn === 'function' && reportAiOn() ? { ai: '1' } : {}), ...extra }, policies)}`, { method: 'GET' }, `ICO_Bao_cao_backup_${view === 'technical' ? 'ky_thuat' : 'dieu_hanh'}.pdf`),
  bkReportXlsx: (server, days, policies = [], extra = {}) => api._downloadBlob(`${API_BASE}/backup/report/xlsx?${apiQuery({ server: server || 'all', days: days || 7, ...extra }, policies)}`, { method: 'GET' }, 'ICO_Thong_ke_backup.xlsx'),

  getLogo: () => apiRequest('/settings/logo'),
  saveLogo: (dataUrl, filename) => apiRequest('/settings/logo', { method: 'PUT', body: JSON.stringify({ data_url: dataUrl, filename }) }),
  deleteLogo: () => apiRequest('/settings/logo', { method: 'DELETE' }),
};
