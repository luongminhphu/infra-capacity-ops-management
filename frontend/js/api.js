// @ts-check
/* =========================================================
   API wrapper — talks to the FastAPI backend.
   All requests use credentials:'include' so the httpOnly JWT
   session cookie set by /api/auth/login is sent automatically.
   ========================================================= */

const API_BASE = '/api';


class ApiError extends Error {
  /** @param {number} status @param {string} message @param {string} [field] API key of the form box the server refused */
  constructor(status, message, field) {
    super(message);
    this.status = status;
    this.field = field;
  }
}

/* Every failed call says what happened and what to do next (one place for pages, dialogs and downloads):
   the server's detail when it gave one, otherwise the cause by status; a server fault also carries the request id
   an admin traces in Hệ thống → Nhật ký. */
function apiError(status, detail, res, field) {
  const rid = res && res.headers.get('X-Request-ID');
  const why = {
    0: 'Không kết nối được máy chủ ICO (mạng, VPN hoặc máy chủ đang khởi động lại). Kiểm tra kết nối rồi thử lại.',
    403: 'Tài khoản của bạn không có quyền với mục này. Cần quyền thì hỏi quản trị viên ICO.',
    404: 'Không tìm thấy dữ liệu này: có thể đã bị xoá hoặc link đã cũ. Mở lại từ menu hoặc tìm bằng Ctrl K.',
    409: 'Dữ liệu vừa được người khác sửa. Tải lại trang rồi làm lại.',
    413: 'File quá lớn. Chọn file nhỏ hơn rồi tải lên lại.',
    429: 'Gửi quá nhiều yêu cầu. Đợi một phút rồi thử lại.',
  }[status] || (status >= 500 ? 'Máy chủ ICO gặp lỗi khi xử lý. Thử lại sau ít phút; lặp lại thì báo quản trị viên.' : `Yêu cầu không hợp lệ (${status}).`);
  const said = typeof detail === 'string' && !/^internal server error$/i.test(detail.trim()) ? detail.trim() : '';
  const code = status < 500 ? '' : rid ? ` Mã yêu cầu: ${rid}.` : ` Mã lỗi: HTTP ${status} lúc ${new Date().toLocaleTimeString('vi-VN')}.`;      // answered by the proxy: no request id
  const text = !said ? why : status === 500 ? `${said.replace(/[.\s]+$/, '')}. Thử lại sau ít phút; lặp lại thì báo quản trị viên.` : said;
  return new ApiError(status, text + code, typeof field === 'string' ? field : undefined);
}

/* One retry for a read (GET) that met a pod restarting during a deploy (network error, 502 / 504) or a busy pod (503 +
   Retry-After): it is safe to repeat, and the user sees the page instead of an error. Writes are never retried. */
const API_RETRY_STATUS = new Set([502, 503, 504]);

/* Whether the last call reached the server; a change is announced ("ico:net") so the top bar never shows old source counts as live. */
let apiOnline = true;
function apiNet(on) {
  if (on === apiOnline) return;
  apiOnline = on;
  window.dispatchEvent(new Event('ico:net'));
}

async function apiFetch(url, init) {
  try { const res = await apiFetchRetry(url, init); apiNet(true); return res; }
  catch (err) { if (err.name !== 'AbortError') apiNet(false); throw err; }
}

async function apiFetchRetry(url, init) {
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

let apiBusyCount = 0, apiFailCount = 0;      // GETs in flight / failed so far: what a "Tải lại" button waits for
async function apiRequest(path, options = {}) {
  apiBusyCount++;
  try { return await apiSend(path, options); }
  catch (err) { apiFailCount++; throw err; }
  finally { apiBusyCount--; }
}
async function apiSend(path, options) {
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

  if (!res.ok) throw apiError(res.status, data && data.detail, res, data && data.field);
  if (options.method && options.method !== 'GET' && !API_CACHE_KEEP.test(path.split('?')[0])) apiCacheClear();   // a write may change any page's data
  if (options.method && options.method !== 'GET' && /^\/(spend|doc-bundles)/.test(path) && typeof homeInboxInvalidate === 'function') homeInboxInvalidate();   // menu badges
  return data;
}

/* Stale-while-revalidate for the heavy read-only pages: an answer younger than `ttl` s is returned at once and, when older
   than 15 s, refreshed in the background (`onFresh(data)` only if it differs, ignoring time fields). The key is the path
   after the owner filter. Cleared by every successful write (except prefs / simulate / AI), vCenter or owner change, sync,
   login and logout. A failed background call drops the entry. */
const API_CACHE_KEEP = /^\/(me\/prefs|dr\/simulate|usage\/nav|ai\/.*)$/;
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
    const busy = document.querySelector('dialog[open]') || mount.querySelector('.hm-split.hm-open') || (a && mount.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName));
    if (!mount.isConnected || route() !== hash) return;
    if (!busy) { const y = window.scrollY; Promise.resolve(redraw()).then(() => window.scrollTo(0, y)); return; }
    if (mount.querySelector('[data-api-fresh]')) return;
    mount.insertAdjacentHTML('afterbegin', `<div class="empty-note" data-api-fresh>Có số liệu mới — <button class="btn btn-ghost btn-sm" type="button">Làm mới</button></div>`);
    mount.querySelector('[data-api-fresh] button').onclick = () => redraw();
  };
}

/* Namespaces (api.<group>.<fn>) are attached by the generated js/api_client.js. */
const api = {};
