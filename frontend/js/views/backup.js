/* =========================================================
   Backup — Veritas NetBackup monitoring module (read-only REST API).
   Sub-pages: Tổng quan · Client & RPO · Job backup · Độ phủ VM ·
   Storage & policy · Nguồn & ngưỡng. All analysis runs on the backend
   (backend/app/backup/analysis.py); this file renders and edits thresholds.
   Scope: NetBackup server + period selected in the page header.
   ========================================================= */

const BK_TTL_MS = 60 * 1000;
// The 4 MASTER §3 levels (backup has no CẢNH BÁO step): the specific reason is shown under the pill (statusLabel / levelReason).
const BK_STATUS = { ok: UI_LEVELS.ok[1], warn: UI_LEVELS.warn[1], crit: UI_LEVELS.crit[1], na: 'Không hoạt động' };
const BK_SEV = { critical: { cls: 'crit', label: BK_STATUS.crit }, warning: { cls: 'warn', label: BK_STATUS.warn }, info: { cls: 'na', label: UI_LEVELS.info[1] } };
const BK_OUTCOME = { success: { cls: 'ok', label: 'Thành công' }, partial: { cls: 'warn', label: 'Một phần' }, failed: { cls: 'crit', label: 'Lỗi' }, running: { cls: 'na', label: 'Đang chạy' } };
/* Shared by the <select>, the table and the Excel notes. */
const BK_JOB_CAT = [['backup', 'Backup'], ['copy', 'Nhân bản (DR)'], ['restore', 'Restore'], ['all', 'Mọi loại job']];
const BK_COV_STATE = { unprotected: 'Chưa backup', failing: 'Có job nhưng lỗi' };
const BK_READY = Object.fromEntries(['ok', 'warn', 'crit'].map(k => [k, { cls: k, label: BK_STATUS[k] }]));

function bkState() {
  if (!appState.backup) {
    appState.backup = {
      sub: 'overview', server: 'all', days: 7, servers: null, summary: null, jobs: null, thresholds: null,
      loading: false, error: null, bound: false, charts: {},
      clientFilter: { status: 'all', q: '' }, clientSel: null, openCauses: new Set(), openJobs: new Set(), covSel: new Set(), showParents: false, jobFilter: { ...BK_JOB_FILTER }, covFilter: { state: 'unprotected', q: '', vc: 'all', cl: 'all' },
      scope: null, scopeEdit: null, sched: null, schedMsg: '', schedSaved: null, schedDirty: false, nightSel: '', off: { server: null, sel: [], pools: [], nasTB: '', ratio: '1', start: '', growth: '', data: null, error: null, seq: 0 },
      lastKey: null, loadedAt: 0,
    };
  }
  return appState.backup;
}

const bkNum = (v, d = 0) => uiNumber(v, d, d);
const bkPct = (v, d = 1) => (v === null || v === undefined || !isFinite(v)) ? '—' : `${bkNum(v, d)}\u00a0%`;
const bkDate = (iso) => esc(uiDateTime(iso, 'short'));
const bkPill = (cls, label) => uiPill(cls, label);
// One of the 4 levels (never the old free-text label) with the backend's short reason under it ("chạm ngưỡng high-water sau 5 ngày theo catalog").
const bkLevel = (st, reason) => uiPill(st, BK_STATUS[st] || st) + (reason && st !== 'ok' && st !== 'na' ? `<span class="muted-sub">${esc(reason)}</span>` : '');
const bkHours = (h) => (h === null || h === undefined) ? '—' : (h >= 48 ? `${bkNum(h / 24, 1)} ngày` : `${bkNum(h, 0)} giờ`);

/* Which tabs the header's server / period change the numbers of; the bar shows a control only there. */
const BK_SERVER_TABS = ['overview', 'clients', 'jobs', 'diagnose', 'schedule', 'coverage', 'storage', 'size', 'whatif'];
const BK_PERIOD_TABS = ['overview', 'clients', 'jobs', 'schedule', 'storage', 'size'];
const BK_PERIODS = [1, 7, 14, 30, 60, 90];
const bkPeriodText = (d) => d === 1 ? '24 giờ qua' : `${d} ngày qua`;

/* data-label on every cell after the first of each row, so a .table-stack table reads as cards on a phone. */
const bkCells = (rows, head) => rows.replace(/<tr[^>]*>[\s\S]*?<\/tr>/g, (tr) => {
  let i = 0;
  return tr.replace(/<td\b(?![^>]*data-label=)/g, () => { const l = i++ ? head[i - 1] : ''; return l ? `<td data-label="${esc(l)}"` : '<td'; });      // a cell that names itself keeps its label
});


/* On a block the Owner filter does not narrow (jobs, pools: server-wide). */
const bkOrgTag = () => ownerScopeActive() ? ` ${uiTag('Toàn hệ thống')}` : '';
const BK_JOB_FILTER = { outcome: 'failed', category: 'backup', q: '', night: '', pol: '' };      // the failures the verdict counts
const bkCutoff = () => ((bkState().summary || {}).schedule || {}).cutoffHour ?? 12;

/* One filter bar (Tìm · select · export): labelled controls, and a line saying what hides rows with one way out. */
const bkSel = (key, label, options) => `<label class="field"><span>${label}</span><select data-bk-filter="${key}">${options}</select></label>`;
const bkSearch = (key, value, placeholder, cls = '') => `<label class="field ${cls}"><span>Tìm</span><input type="search" data-bk-filter="${key}" maxlength="120" placeholder="${esc(placeholder)}" value="${esc(value)}"></label>`;
const bkBar = (filters, extra, active) => uiPhoneFold(`<div class="ui-listbar bk-listbar">${filters}${extra || ''}</div>`, { active });
const bkFilterLine = (parts, tab) => uiFilterLine(parts, `data-bk-clear="${tab}"`);

/* The last good job and the newest catalog image of a client disagreeing: the restore point may not be what the job history says.
   12 h = a job ending after its image's start; the other way round 36 h = the catalog read once a day. '' when they agree. */
function bkCatalogGap(c) {
  const job = c && c.lastSuccessAt ? Date.parse(c.lastSuccessAt) : null, cat = c && c.catalogAt ? Date.parse(c.catalogAt) : null;
  if (cat === null) return '';
  if (job === null) return `Không có job thành công nào trong kỳ, nhưng catalog có bản ${uiDateTime(c.catalogAt, 'short')}. Kiểm tra trên NetBackup trước khi dựa vào bản này.`;
  if (cat - job > 12 * 36e5) return `Catalog có bản ${uiDateTime(c.catalogAt, 'short')}, mới hơn job thành công gần nhất (${uiDateTime(c.lastSuccessAt, 'short')}). Kiểm tra trên NetBackup trước khi dựa vào bản đó để khôi phục.`;
  if (job - cat > 36 * 36e5) return `Job thành công lúc ${uiDateTime(c.lastSuccessAt, 'short')} nhưng bản mới nhất trong catalog là ${uiDateTime(c.catalogAt, 'short')}. Bản backup đó có thể đã mất hoặc catalog chưa đọc lại.`;
  return '';
}

function bkSetStatus(msg, isErr) { uiSetStatus('#bkStatus', msg, isErr ? 'error' : '', { hideWhenEmpty: true }); }

async function bkLoadServers() {
  const st = bkState();
  // on failure keep servers = null: "no server configured" is not the same as "could not ask"
  try { st.servers = await api.backup.listServers(); st.serversError = null; } catch (err) { st.servers = null; st.serversError = err.message; }
}

/* Undo of a whole-list PUT: only while the server still holds what was just saved, else another admin's change would be lost. */
const bkUndo = (read, saved, put) => {
  const mine = JSON.stringify(saved);
  return async () => {
    if (JSON.stringify(await read()) !== mine) throw new Error('Không hoàn tác: người khác vừa sửa tiếp. Mở lại trang để xem bản mới.');
    await put();
  };
};

/* A server that is gone (old link) is not a filter. */
function bkKnownServer(st) {
  if (st.servers && st.server !== 'all' && !st.servers.some(s => s.key === st.server)) st.server = 'all';
}

async function bkLoad(force) {
  const st = bkState();
  const key = `${st.server}|${st.days}`;
  if (!force && st.summary && st.lastKey === key) return;
  st.loading = true;
  st.error = null;
  renderBackupBody();
  try {
    if (!st.servers || force) await bkLoadServers();
    bkKnownServer(st);
    st.summary = await api.backup.summary({ query: { server: st.server || 'all', days: st.days || 7 } });
    st.lastKey = `${st.server}|${st.days}`;
    st.loadedAt = st.okAt = Date.now();
    st.jobs = null;
    st.error = null;
  } catch (err) {
    st.error = err.message;
  } finally {
    st.loading = false;
  }
}

const bkJobsQuery = (limit) => {
  const st = bkState(), f = st.jobFilter;
  return Object.fromEntries(Object.entries({ server: st.server, days: st.days, outcome: f.outcome === 'all' ? '' : f.outcome, category: f.category, q: f.q, policy: f.pol, night: f.night, limit }).filter(([, v]) => v !== '' && v !== null && v !== undefined));
};

/* Only the list is redrawn while loading, so the search box keeps focus and what is typed. */
async function bkLoadJobs() {
  const st = bkState();
  const seq = st.jobSeq = (st.jobSeq || 0) + 1;
  const draw = () => {
    const el = $('#bkJobsList');
    if (el) { el.innerHTML = bkJobsList(); bkBindJobSort(); refreshIcons(); } else renderBackupBody();
    const xl = $('[data-bk-xlsx="jobs"]');
    if (xl) xl.disabled = !(st.jobs && st.jobs.rows && st.jobs.rows.length);
  };
  st.jobs = { loading: true };
  draw();
  let res;
  try { res = await api.backup.jobs({ query: bkJobsQuery(1000) }); }
  catch (err) { res = { error: err.message }; }
  if (seq !== st.jobSeq) return;
  st.jobs = res;
  draw();
  if (st.sub === 'jobs') bkSyncUrl(st);
}

function bkDestroyCharts() {
  const st = bkState();
  Object.keys(st.charts).forEach(k => { if (st.charts[k]) st.charts[k].destroy(); st.charts[k] = null; });
}

/* ---------- Header: server / period / actions ---------- */
function renderBackupHead() {
  const st = bkState();
  const head = $('#bkHead');
  if (!head) return;
  const status = '<p class="logo-upload-hint hidden" id="bkStatus" role="status" aria-live="polite"></p>';
  if (!BK_SERVER_TABS.includes(st.sub)) { head.innerHTML = status; return; }      // Flex, thresholds: nothing here changes their numbers
  const servers = st.servers || [];
  const opts = [`<option value="all">Tất cả máy chủ (${servers.length})</option>`]
    .concat(servers.map(s => `<option value="${esc(s.key)}">${esc(s.name)}${s.demo ? ' · demo' : ''}</option>`)).join('');
  const chips = servers.map(s => {
    // The sync time already shows in "Dữ liệu cập nhật" above: a working server is a plain name (time in the tooltip);
    // only a failed sync is a status pill.
    if (s.lastStatus === 'error') return `${uiPill('crit', 'VƯỢT NGƯỠNG', `Lỗi: ${s.lastError}${s.warning ? ' · ' + s.warning : ''}`)} <b>${esc(s.name)}</b>`;
    return uiTag(s.lastSyncAt ? s.name : `${s.name} · chưa đồng bộ`, s.lastSyncAt ? `Đồng bộ ${bkDate(s.lastSyncAt)}${s.warning ? ' · ' + s.warning : ''}` : '');
  }).join(' ');
  const exports = st.sub === 'diagnose' || st.sub === 'whatif' ? '' : uiMoreMenu([
    { attr: 'id="bkXlsx"', label: 'Excel' }, { attr: 'id="bkPdfTech"', label: 'PDF kỹ thuật' }, { attr: 'id="bkPdf"', label: 'PDF điều hành' },
  ], 'Báo cáo backup', { text: 'Xuất báo cáo', icon: 'download' });      // Chẩn đoán and Giả định have their own export buttons
  const failed = servers.filter(s => s.lastStatus === 'error');
  const controls = `
    <div class="lic-head-row bk-head">
      <div class="panel-toolbar">
        <select id="bkServer" title="Máy chủ backup" aria-label="Máy chủ backup">${opts}</select>
        ${BK_PERIOD_TABS.includes(st.sub) ? `<select id="bkDays" title="Kỳ thống kê" aria-label="Kỳ thống kê">
          ${BK_PERIODS.map(d => `<option value="${d}" ${d === st.days ? 'selected' : ''}>${bkPeriodText(d)}</option>`).join('')}
        </select>` : ''}
        <span class="bk-chips">${chips || (st.serversError ? uiTag('Không tải được danh sách máy chủ backup', st.serversError) : uiPill('na', 'Chưa cấu hình máy chủ backup'))}</span>
      </div>
      <div class="panel-toolbar">
        ${uiIsAdmin() && st.server !== 'all' && st.sub !== 'diagnose' ? `<button class="btn btn-secondary btn-sm" id="bkSync" type="button"><i data-lucide="refresh-cw"></i>Đồng bộ ${esc(st.server)}</button>` : ''}
        ${exports}
      </div>
    </div>`;
  const where = st.server === 'all' ? '' : st.server, active = (where ? 1 : 0) + (BK_PERIOD_TABS.includes(st.sub) && st.days !== 7 ? 1 : 0);
  // phones: server / period / export behind one button; a failed sync stays in sight
  head.innerHTML = `${uiPhoneFold(controls, { label: 'Phạm vi và xuất', active })}${uiPhone() && failed.length
    ? `<p class="bk-chips">${failed.map(s => `${uiPill('crit', 'VƯỢT NGƯỠNG', `Lỗi đồng bộ: ${s.lastError}`)} <b>${esc(s.name)}</b>`).join(' ')}</p>` : ''}${status}`;
  if ($('#bkServer')) $('#bkServer').value = st.server;
  refreshIcons();
}

function bindBackupHead() {
  const st = bkState();
  const head = $('#bkHead');
  if (!head || st.bound) return;
  st.bound = true;
  head.addEventListener('change', async e => {
    if (e.target.id === 'bkServer') st.server = e.target.value;
    else if (e.target.id === 'bkDays') st.days = Number(e.target.value) || 7;
    else return;
    bkSyncUrl(st);
    if (st.sub === 'diagnose') {      // the diagnosis page loads its own data; the summary reloads when another tab opens
      bkdReset(); st.lastKey = null;
      renderBackupHead(); renderBackupBody();
      return;
    }
    await bkLoad(true);
    renderBackupHead();          // the per-server sync button depends on the chosen server
    renderBackupBody();
  });
  head.addEventListener('click', async e => {
    const btn = e.target.closest('button');
    if (!btn) return;
    if (btn.id === 'bkSync') {
      const orig = btn.innerHTML; btn.disabled = true; btn.textContent = 'Đang đồng bộ...';
      try {
        const res = { results: [await api.backup.syncOne(st.server)].map(r => ({ ...r, ok: true })) };
        const bad = (res.results || []).filter(r => !r.ok);
        bkSetStatus(bad.length ? `Đồng bộ lỗi: ${bad.map(r => `${r.key}: ${r.error}`).join('; ')}` : `Đã đồng bộ backup lúc ${new Date().toLocaleTimeString('vi-VN')} — đọc lại ${res.results.map(r => bkNum(r.jobs ?? 0)).join(' + ')} job của 7 ngày gần nhất.`, bad.length > 0);
        await bkLoad(true);
        renderBackupView();
      } catch (err) { bkSetStatus(`Đồng bộ thất bại: ${err.message}`, true); }
      finally { btn.disabled = false; btn.innerHTML = orig; refreshIcons(); }
    } else if (btn.id === 'bkPdf' || btn.id === 'bkPdfTech' || btn.id === 'bkXlsx') {
      bkSetStatus(btn.id === 'bkXlsx' ? 'Đang tạo Excel…' : 'Đang tạo PDF…');
      try { await bkExport(btn.id !== 'bkXlsx' ? 'pdf' : 'xlsx', { view: btn.id === 'bkPdfTech' ? 'technical' : 'executive' }); bkSetStatus(''); }
      catch (err) { bkSetStatus(`Không xuất được báo cáo: ${err.message}`, true); }
    }
  });
}

/* ---------- Body ---------- */
/* One `fill` horizon of a pool (backup/analysis.fill_eta): "40 ngày · 14/01/2027", else the note; same wording as the PDF / Excel (fill_label). */
function bkFill(f, which = 'Hwm') {
  if (!f) return '—';
  const d = f['daysTo' + which];
  if (d === null || d === undefined) return esc(f.note || '—');
  if (d === 0) return which === 'Hwm' ? 'Đã chạm' : 'Đã đầy';      // "0 ngày" says nothing next to "Không đầy trong 3 năm"
  return `${bkNum(d)} ngày · ${esc(f['date' + which].split('-').reverse().join('/'))}`;
}
/* Days on the first line, the date (or the source) under it: keeps the pool table inside the card. */
function bkFillTwo(f, which, extra) {
  const d = f && f['daysTo' + which];
  if (which === 'Hwm' && d === 0) return bkTwo('Đã chạm', extra);
  if (!f || !d) return bkFill(f, which);
  return bkTwo(`${bkNum(d)} ngày`, [esc(f['date' + which].split('-').reverse().join('/')), extra].filter(Boolean).join(' · '));
}
const bkFillDays = (f, which = 'Hwm') => f && f['daysTo' + which] ? `${bkNum(f['daysTo' + which])} ngày` : bkFill(f, which);
/* "Reaches the stop-writing threshold (N %) after X" for one pool; 0 days = already there. */
const bkHwmPct = (p) => p.highWaterPct === null || p.highWaterPct === undefined ? '' : ` ${bkNum(p.highWaterPct)}\u00a0%`;
const bkFillSource = (f) => f && f.source === 'catalog' ? 'theo catalog, độ tin cậy thấp' : '';

/* The level of a percentage where higher is better: AN TOÀN / THEO DÕI / VƯỢT NGƯỠNG (null = no data, no pill). */
const bkPctLevel = (v, warn, crit) => (v === null || v === undefined) ? null : v < crit ? 'crit' : v < warn ? 'warn' : 'ok';

/* One level for the client topic: the RPO tile and the Client & RPO verdict read it here. */
const bkClientsLevel = (crit, warn, total) => crit ? 'crit' : warn ? 'warn' : total ? 'ok' : null;
/* NetBackup job types in plain words (the raw value only for one not listed). */
const BK_JOB_TYPE = { BACKUP: 'Backup', SNAPSHOT: 'Snapshot', DUPLICATE: 'Nhân bản', DUPLICATION: 'Nhân bản', REPLICATE: 'Sao chép', REPLICATION: 'Sao chép', RESTORE: 'Khôi phục', IMPORT: 'Nhập image', VERIFY: 'Kiểm tra image', DBBACKUP: 'Backup cơ sở dữ liệu' };
const bkJobType = (t) => BK_JOB_TYPE[t] || (t ? t.charAt(0) + t.slice(1).toLowerCase() : '');

function bkKpis(s) {
  const k = s.kpis, th = s.thresholds, cov = s.coverage;
  // Disk pool that reaches its high-water mark first (the pools without a rate have no date).
  const soon = (s.storage || []).filter(p => p.fill && p.fill.daysToHwm !== null && p.fill.daysToHwm !== undefined)
    .sort((a, b) => a.fill.daysToHwm - b.fill.daysToHwm)[0];
  // Five cells, the number in plain ink and its level as the pill, as on every other page (Capacity, Cấu hình, Nghẽn).
  const cards = [
    ['Tỷ lệ thành công', bkPct(k.successRate), bkPctLevel(k.successRate, th.success_target_pct, th.success_crit_pct),
      `${bkNum(k.failed)} / ${bkNum(k.jobs)} job lỗi · 24 giờ qua ${bkPct(k.successRate24h)} · mục tiêu ${bkNum(th.success_target_pct)}\u00a0%`,
      `Job backup thành công hoặc thành công một phần (mã 0, 1) ÷ mọi job backup đã chạy xong trong ${s.period.days} ngày. Đạt từ ${bkPct(th.success_target_pct, 0)}, VƯỢT NGƯỠNG dưới ${bkPct(th.success_crit_pct, 0)}. Bản sao DR ${bkPct(k.copyRate)} thành công; ${bkNum(k.running)} job đang chạy.`],
    ['Client đạt RPO', bkPct(k.rpoCompliancePct), bkClientsLevel(k.clientsCrit, k.clientsWarn, k.clients),
      `${bkNum(k.clientsCrit)} cần xử lý · ${bkNum(k.clientsWarn)} theo dõi / ${bkNum(k.clients)} client`,
      'RPO: thời gian tối đa được phép mất dữ liệu. Client đạt khi bản backup thành công gần nhất còn trong RPO theo mức quan trọng của hệ thống (Cài đặt → Ngưỡng backup).'],
    ['Độ phủ backup VM', cov.available ? bkPct(cov.pct) : '—', cov.available ? bkPctLevel(cov.pct, 95, 90) : null,
      cov.available ? `${bkNum(cov.unprotected)} VM chưa backup · ${bkNum(cov.failing)} lỗi / ${bkNum(cov.total)} VM đang chạy` : 'Chưa có inventory vCenter để đối chiếu',
      `VM đang bật (trong phạm vi backup, trừ tên loại trừ) có bản backup thành công trong ${bkNum(th.coverage_days)} ngày gần nhất ÷ tổng VM đó. Ghép theo tên VM, hostname hoặc IP.`],
    ['Disk pool cao nhất', bkPct(k.storageMaxPct, 0), k.storageMaxLevel,
      [esc(k.storageMaxName || 'Chưa có dữ liệu storage'), k.storageMaxReason && k.storageMaxLevel !== 'ok' ? esc(k.storageMaxReason) : ''].filter(Boolean).join(' · '),
      `% đã dùng của disk pool đầy nhất. Chạm ngưỡng dừng ghi, NetBackup coi pool là đầy và không ghi job mới vào. Mức lấy theo điều tệ hơn: % dùng (THEO DÕI từ ${bkPct(th.storage_warn_pct, 0)}, VƯỢT NGƯỠNG từ ${bkPct(th.storage_crit_pct, 0)}) hoặc ngày đầy dự báo (dưới ${bkNum(th.storage_days_warn)} ngày / ${bkNum(th.storage_days_warn / 2)} ngày).`],
    // a pool already at its mark is named by the verdict above: the tile is a forecast only
    ...(soon && soon.fill.daysToHwm === 0 ? [] : [['Kho backup đầy sớm nhất', !soon ? '—' : `${bkNum(soon.fill.daysToHwm)} ngày`,
      soon ? soon.status : null,
      soon ? `${esc(soon.name)}${bkFillSource(soon.fill) ? ' · ' + bkFillSource(soon.fill) : ''}` : 'Chưa đủ dữ liệu để ước tính',
      'Disk pool chạm ngưỡng dừng ghi sớm nhất theo tốc độ tăng 30 ngày gần nhất (xu hướng dùng của pool; pool chưa có xu hướng thì ước tính từ dữ liệu mới ghi vào catalog, độ tin cậy thấp).']]),
  ];
  // valueHtml / subHtml: the values above already went through bkPct / bkNum / esc.
  return `<div class="kpi-strip-wrap">${uiKpiStrip(cards.map(([label, valueHtml, lv, subHtml, tip]) => ({ label, valueHtml, tip,
    subHtml: label.startsWith('Độ phủ') ? subHtml : subHtml + bkOrgTag(),
    status: lv ? { cls: lv, text: UI_LEVELS[lv][1] } : undefined })))}</div>`;
}

const BK_FINDING_GROUPS = 5;
/* Findings with the same level, area and recommendation are one row ("4 phát hiện cùng khuyến nghị"): nine red rows saying
   the same thing read as noise. The first BK_FINDING_GROUPS rows show; the rest fold under "Xem thêm". */
function bkFindingsTable(findings) {
  const groups = new Map();
  (findings || []).forEach(f => { const k = `${f.severity}|${f.area}|${f.action}`; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(f); });
  const row = (g) => { const f = g[0]; return `<tr>
    <td>${bkPill(BK_SEV[f.severity].cls, BK_SEV[f.severity].label)}</td><td>${esc(f.area)}</td>
    <td class="wrap">${g.length > 1 ? `<b>${esc(fmtInt(g.length))} phát hiện cùng khuyến nghị</b><span class="muted-sub bk-wrap">${esc(g.map(x => x.title).join(' · '))}</span>`
      : `<b>${esc(f.title)}</b>${f.detail ? `<span class="muted-sub bk-wrap">${esc(f.detail)}</span>` : ''}`}</td>
    <td class="wrap">${esc(f.action)}</td></tr>`; };
  const all = [...groups.values()];
  const table = (rows) => `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-prose" data-ui-sort><thead><tr><th>Mức độ</th><th>Hạng mục</th><th>Phát hiện</th><th>Khuyến nghị</th></tr></thead>
    <tbody>${bkCells(rows, ['Mức độ', 'Hạng mục', 'Phát hiện', 'Khuyến nghị'])}</tbody></table></div>`;
  const rest = all.slice(BK_FINDING_GROUPS);
  return table(all.slice(0, BK_FINDING_GROUPS).map(row).join('') || uiEmptyRow(4, 'Không có phát hiện nào.'))
    + (rest.length ? `<details class="bk-more"><summary>Xem thêm ${esc(fmtInt(rest.length))} nhóm phát hiện</summary>${table(rest.map(row).join(''))}</details>` : '');
}

/* One row per failure cause: level, jobs / clients, the recommendation and links to the clients behind it (topCodes lists the first
   clients per code). The level is the backend finding of that cause (top 3 only), else the same rule (>= 10 jobs = VƯỢT NGƯỠNG). */
function bkFailureRows(s) {
  const sev = new Map((s.findings || []).filter(f => f.area === 'Nguyên nhân lỗi').map(f => [f.entity, f.severity]));
  return (s.failureGroups || []).map(g => {
    const names = [...new Set((s.topCodes || []).filter(c => c.group === g.label).flatMap(c => c.clients))];
    const links = names.slice(0, 3).map(bkClientLink).join(', ') + (g.clientCount > 3 ? ` +${bkNum(g.clientCount - 3)}` : '');
    const k = BK_SEV[sev.get(g.label) || (g.count >= 10 ? 'critical' : 'warning')];
    return `<tr><td>${bkPill(k.cls, k.label)}</td><td class="wrap"><b>${esc(g.label)}</b><span class="muted-sub bk-wrap">${esc(g.action)}</span></td>
      <td class="num">${bkNum(g.count)}</td><td class="num">${bkNum(g.clientCount)}</td><td class="wrap">${links || '—'}</td></tr>`;
  }).join('');
}

/* Conclusion first (MASTER §6): the verdict sentence comes from the backend (backup/analysis.verdict, same as the PDF);
   the rule headline (" · " clauses) becomes the points. Nothing to act on: the first clause is the sentence. */
// Clauses already shown as a KPI cell under the verdict (success rate, client RPO, VM coverage, disk pool): not repeated as points.
const BK_KPI_CLAUSE = /tỷ lệ backup thành công|client đạt rpo|client cần xử lý|chưa được backup|độ phủ|disk pool/i;
function bkVerdict(s, r) {
  const parts = String(s.headline || '').split(' · ').map(x => x.trim()).filter(Boolean);
  const head = s.verdict || parts.shift() || '';
  // Three counts, three units: the tip says how they relate.
  const tip = 'Nhóm vấn đề: các phát hiện cùng hạng mục và cùng khuyến nghị tính một nhóm; lỗi do chính disk pool nêu trong câu không tính lại. Việc mở trong Inbox: mỗi client, job hay VM là một việc riêng nên số này lớn hơn số nhóm.';
  return uiVerdict(r.cls, s.period ? `${s.period.days} ngày qua` : '', `${head.replace(/\.$/, '')}.`,
    [...(s.coverage && s.coverage.scopeActive ? [`Độ phủ VM chỉ tính trong phạm vi ${s.coverage.scopeLabel}; ${bkNum(s.coverage.outOfScope)} VM ngoài phạm vi (kể cả VM tắt).`] : []),
      ...parts.filter(x => !BK_KPI_CLAUSE.test(x)).map(x => x.replace(/\.$/, ''))], 'Kết luận backup').replace('</h2>', `${uiInfo(tip, 'Cách đếm số việc')}</h2>`);
}

/* Same level, policy and reason = one cause (arch01–16: one full pool); three or more clients of it read as one row. */
const BK_CAUSE_MIN = 3;
const bkCauseText = (c) => c.lastStatus > 1 ? c.lastStatusText : c.statusLabel;
function bkCauses(clients) {
  const m = new Map();
  clients.forEach(c => {
    const k = `${c.status}|${c.policies.join(', ')}|${bkCauseText(c)}`;
    if (!m.has(k)) m.set(k, { key: k, status: c.status, title: `${c.policies.join(', ') || 'Không có policy'}: `, cause: bkCauseText(c), items: [] });
    m.get(k).items.push(c);
  });
  return [...m.values()].sort((a, b) => uiLevelCmp(a.status, b.status) || b.items.length - a.items.length);      // worst, then biggest
}
const bkCauseTitle = (g) => `${g.title}${bkNum(g.items.length)} client, ${g.cause}`;

/* Links inside the module keep the chosen backup server (the URL leaves “all” out). */
const bkServerParam = () => { const s = bkState().server; return s && s !== 'all' ? { server: s } : {}; };
const bkClientLink = (n) => n ? `<a class="entity-link" href="${esc(`#/backup/clients?${new URLSearchParams({ client: n, ...bkServerParam() })}`)}" title="Mở client trong Client &amp; RPO">${esc(n)}</a>` : '—';

/* Failed jobs per backup night by cause: the three biggest causes of the period in a fixed order (a cause keeps its colour when the
   period changes little), the rest = "Khác". Pure; {title, series: [{label, data}], totals}. No byGroup (older pod): one "Lỗi" series. */
const bkNightJobs = (d) => d.success + d.partial + d.failed;      // finished jobs; 0 = still running or no data
const BK_GROUP_ORDER = ['client', 'storage', 'snapshot', 'data', 'window', 'config'];
function bkFailView(daily, groups, night) {
  const totals = daily.map(d => d.failed), max = Math.max(0, ...totals), seen = daily.filter(bkNightJobs).length;
  // a night without any job is not a clean night
  if (!max) return { title: seen ? `Không có job lỗi trong ${uiNumber(seen)} đêm có dữ liệu` : 'Chưa có dữ liệu job trong kỳ này', series: [], totals };
  if (daily.some(d => !d.byGroup)) return { title: `Đêm ${night(daily[totals.lastIndexOf(max)].date)} lỗi nhiều nhất: ${uiNumber(max)} job`, series: [{ label: 'Lỗi', data: totals, other: true }], totals };
  const sum = (g) => daily.reduce((n, d) => n + (d.byGroup[g] || 0), 0);
  const label = (g) => (groups.find(x => x.group === g) || {}).short || 'Khác';
  const top = BK_GROUP_ORDER.filter(sum).sort((a, b) => sum(b) - sum(a)).slice(0, 3).sort((a, b) => BK_GROUP_ORDER.indexOf(a) - BK_GROUP_ORDER.indexOf(b));
  const series = top.map(g => ({ label: label(g), data: daily.map(d => d.byGroup[g] || 0) }));
  const rest = daily.map((d, i) => totals[i] - top.reduce((n, g) => n + (d.byGroup[g] || 0), 0));
  if (rest.some(Boolean)) series.push({ label: 'Khác', data: rest, other: true });
  const worst = daily[totals.lastIndexOf(max)], [lead, next] = Object.keys(worst.byGroup).sort((a, b) => worst.byGroup[b] - worst.byGroup[a]);
  const cause = worst.byGroup[lead] === worst.byGroup[next] ? '' : `, ${uiNumber(worst.byGroup[lead])} ${lead === 'other' ? 'chưa rõ nguyên nhân' : `do ${label(lead)}`}`;      // a tie names no cause
  return { title: `Đêm ${night(worst.date)} lỗi nhiều nhất: ${uiNumber(max)} job${cause}`, series, totals };
}

/* Pools closest to trouble first (level, then days to the stop-writing mark); level and reason are the backend's. Every pool that
   needs a look or was not measured is listed, healthy ones only up to `max`. */
const bkPoolBlind = (p) => p.status === 'ok' && p.usedPct == null;      // the backend rates a pool without figures "ok"
function bkPoolRows(pools, max = 4) {
  const days = (p) => bkPoolValue(p, 'hwm'), blind = bkPoolBlind;
  const text = (p) => (blind(p) ? 'chưa có số đo' : (p.status !== 'ok' && p.levelReason)
    || (days(p) > 0 && days(p) < Infinity ? `còn ${uiNumber(days(p))} ngày tới ngưỡng dừng ghi` : (p.fill && p.fill.note) || ''));
  const rows = pools.slice().sort((a, b) => uiLevelCmp(a.status, b.status) || blind(b) - blind(a) || (days(a) === days(b) ? (b.usedPct || 0) - (a.usedPct || 0) : days(a) - days(b)));
  return rows.slice(0, Math.max(max, pools.filter(p => p.status !== 'ok' || blind(p)).length)).map(p => ({ ...p, text: text(p) }));
}
function bkPoolTitle(all, top) {
  if (!top) return 'Disk pool';
  const look = all.filter(p => p.status !== 'ok').length, blind = all.filter(bkPoolBlind).length;
  if (look) return `${look > 1 ? `${fmtInt(look)} / ${fmtInt(all.length)} disk pool cần xem, gấp nhất ` : ''}${[top.name, top.text].filter(Boolean).join(': ')}`;
  return [all.length > blind && `${fmtInt(all.length - blind)} disk pool an toàn`, blind && `${fmtInt(blind)} disk pool chưa có số đo`].filter(Boolean).join(', ');
}
function bkPoolCard(s) {
  const all = s.storage || [], rows = bkPoolRows(all), top = rows[0], at = (v) => Math.max(0, Math.min(100, Number(v) || 0));
  const bar = (p) => `<li><div class="bk-meter-head"><b>${esc(p.name)}</b><span><b class="num">${bkPct(p.usedPct, 0)}</b>${bkHwmPct(p) && ` / ngưỡng${bkHwmPct(p)}`}</span></div>
      <div class="bar bk-meter" aria-hidden="true"><span style="width:${at(p.usedPct)}%"></span>${p.highWaterPct == null ? '' : `<i style="left:${at(p.highWaterPct)}%"></i>`}</div>
      <div class="bk-meter-note">${bkPoolBlind(p) ? '' : uiLevelPill(p.status)}<span class="muted-sub">${esc(p.text)}</span></div></li>`;
  return `<article class="card chart-card">
        <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">${esc(bkPoolTitle(all, top))}</div>
          <p class="panel-sub">% đã dùng của disk pool. Vạch đứng: ngưỡng dừng ghi.</p></div></div>
        ${top ? `<ul class="bk-meters">${rows.map(bar).join('')}</ul>` : uiEmpty('Chưa có dữ liệu disk pool (cần quyền xem Storage).')}
        ${top ? `<a class="inline-link" href="#/backup/storage" data-nav-link="bk-storage">${all.length > rows.length ? `Xem cả ${fmtInt(all.length)} disk pool` : 'Xem lưu trữ backup'}</a>` : ''}
      </article>`;
}

function bkOverview(s) {
  const r = BK_READY[s.readiness];
  const needing = (s.clients || []).filter(c => c.status !== 'ok'), causes = bkCauses(needing);
  const one = (c) => `<tr><td><b>${bkClientLink(c.client)}</b><span class="muted-sub">${esc(c.policies.join(', '))}</span></td><td class="mono">${esc(c.ip || '—')}</td>
    <td>${c.lastSuccessAt ? `${bkDate(c.lastSuccessAt)}<span class="muted-sub">${bkHours(c.hoursSinceSuccess)} trước</span>` : '<span class="muted">Chưa có lần thành công</span>'}</td><td class="wrap">${esc(c.lastStatusText)}</td><td>${bkLevel(c.status, c.statusLabel)}</td></tr>`;
  const many = (g) => `<tr><td class="wrap" colspan="4"><b>${esc(bkCauseTitle(g))}</b> <a class="bk-cause-jobs" href="${esc(bkJobsHref(g.items[0].policies))}">Xem job của ${bkNum(g.items.length)} client</a><details class="bk-cause-more"><summary>Xem ${bkNum(g.items.length)} client và IP</summary><ul>${g.items.map(c => `<li>${bkClientLink(c.client)} <span class="mono">${esc(c.ip || '—')}</span> <span class="muted">${c.lastSuccessAt ? `thành công ${bkDate(c.lastSuccessAt)}` : 'chưa có lần thành công'}</span></li>`).join('')}</ul></details></td><td data-label="Đánh giá">${bkLevel(g.status, g.items.every(c => c.statusLabel === g.items[0].statusLabel) ? g.items[0].statusLabel : BK_STATUS[g.status])}</td></tr>`;
  const shown = causes.slice(0, 8), nShown = shown.reduce((n, g) => n + (g.items.length >= BK_CAUSE_MIN ? g.items.length : 1), 0);
  const crit = shown.map(g => g.items.length >= BK_CAUSE_MIN ? many(g) : g.items.map(one).join('')).join('');
  // findings the cause table and the client table already say are not repeated; the rest stay one click away
  const other = (s.findings || []).filter(f => f.area !== 'Nguyên nhân lỗi' && f.area !== 'Client');
  const chart = `
    <section class="chart-grid exec-chart-grid bk-one">
      <article class="card chart-card">
        <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">Kết quả job backup theo đêm${bkOrgTag()}</div><p class="panel-sub">Mỗi cột là một đêm backup, từ ${bkCutoff()}:00 đến trước ${bkCutoff()}:00 hôm sau. Chẩn đoán lỗi tính theo ngày lịch (0–24 giờ). Không đếm trùng job cha.</p></div></div>
        <div class="chart-wrap chart-wrap-split"><canvas id="bkChartDaily" role="img" aria-label="Số job theo kết quả mỗi ngày"></canvas></div>
        <div class="chart-wrap chart-wrap-mini"><canvas id="bkChartDailyTb" role="img" aria-label="Dung lượng đã backup mỗi ngày (TB)"></canvas></div>
      </article>
    </section>`;
  const causeBox = `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Nguyên nhân lỗi &amp; khuyến nghị${bkOrgTag()}</div><p class="panel-sub">Gom theo đầu mối xử lý, theo các ngưỡng ở trang <a href="#/settings/backup" data-nav-link="bk-config">Ngưỡng backup</a>.</p></div>
        <div class="panel-toolbar"><button class="btn btn-secondary btn-sm hidden" type="button" data-ai-act="backup" data-ai-gate="backup_analysis">AI phân tích lỗi</button></div></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table table-stack" data-fold="2" data-ui-sort><thead><tr><th>Mức</th><th>Nhóm &amp; khuyến nghị</th><th class="num">Job</th><th class="num">Client</th><th data-nosort>Xem client</th></tr></thead>
      <tbody>${bkCells(bkFailureRows(s), ['', '', 'Job', 'Client', 'Xem client']) || uiEmptyRow(5, 'Không có job lỗi trong kỳ.')}</tbody></table></div>
      ${other.length ? `<details class="bk-more"><summary>Phát hiện khác (${esc(fmtInt(other.length))})</summary>${bkFindingsTable(other)}</details>` : ''}
    </section>
    <section class="table-card ai-out" id="bkAiOut" aria-live="polite"></section>`;
  const clientBox = `
    <section class="table-card">
      <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">${fmtInt(needing.length)} client chưa đạt: ${fmtInt(needing.filter(c => c.status === 'crit').length)} vượt ngưỡng, ${fmtInt(needing.filter(c => c.status === 'warn').length)} theo dõi${uiInfo(`Gom theo nguyên nhân: cùng policy, cùng lỗi. Đang hiện ${fmtInt(nShown)} client, còn lại ở trang Client & RPO.`, 'Client chưa đạt')}</div></div>
        <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-nav-link="bk-clients">Xem tất cả client</button></div></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-inline" data-fold="3"><thead><tr><th>Client</th><th>IP</th><th>Thành công gần nhất</th><th>Kết quả lần cuối</th><th>Đánh giá</th></tr></thead>
      <tbody>${bkCells(crit, ['', 'IP', 'Thành công gần nhất', 'Kết quả lần cuối', 'Đánh giá']) || uiEmptyRow(5, 'Mọi client đều đạt.')}</tbody></table></div>
    </section>`;
  const fail = bkFailView(s.daily || [], s.failureGroups || [], bkNightSpan);
  const lead = `
    <section class="chart-grid exec-chart-grid">
      <article class="card chart-card">
        <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">${esc(fail.title)}${bkOrgTag()}</div>
          <p class="panel-sub">Số job lỗi mỗi đêm backup (${bkCutoff()}:00 đến trước ${bkCutoff()}:00 hôm sau), tách theo nguyên nhân. Trang <a href="#/backup/diagnose" data-nav-link="bk-diagnose">Chẩn đoán lỗi</a> tính theo ngày lịch nên số có thể khác.</p></div></div>
        ${fail.series.length ? '<div class="chart-wrap"><canvas id="bkChartFail" role="img" aria-label="Số job lỗi mỗi đêm theo nguyên nhân"></canvas></div>' : ''}
      </article>
      ${bkPoolCard(s)}
    </section>`;
  // every job and the volume per night stay one click away: next to ~190 good jobs a night the failures cannot be read
  const nightly = `<details class="panel bk-chart-fold"><summary>Mọi job và dung lượng theo đêm (${fmtInt((s.daily || []).length)} đêm)</summary>${chart}</details>`;
  return `${bkVerdict(s, r)}${lead}${clientBox}${bkKpis(s)}${causeBox}${nightly}${typeof bkSizeOverview === 'function' ? bkSizeOverview(s) : ''}`;
}

/* Client & RPO as list → detail (pages/danh-sach.md): grouped by assessment, worst first; the detail pane
   holds what the 11-column table spread across a row. Same rows / filters / thresholds as before. */
const BK_CL_ORDER = { crit: 0, warn: 1, ok: 2, na: 3 };
/* The clients the list shows: filtered, grouped by level (the same array feeds the list and the Excel export). */
function bkClientsListed(clients, f) {
  const q = f.q.trim().toLowerCase();
  return clients.filter(c => (f.status === 'all' || c.status === f.status) && (!q || `${c.client} ${c.ip || ''} ${c.policies.join(' ')}`.toLowerCase().includes(q)))
    .sort((a, b) => (BK_CL_ORDER[a.status] ?? 9) - (BK_CL_ORDER[b.status] ?? 9));   // stable: keeps server order inside a group
}

async function bkExportClients(btn) {
  const st = bkState(), f = st.clientFilter, list = bkClientsListed(st.summary.clients || [], f);
  await uiExportList({ btn, filename: 'ICO_Backup_client_RPO', title: 'Client & RPO',
    cols: [{ key: 'client', label: 'Client' }, { key: 'ip', label: 'IP' }, { key: 'status', label: 'Đánh giá' }, { key: 'statusLabel', label: 'Tình trạng' }, { key: 'policies', label: 'Policy' },
      { key: 'lastSuccessAt', label: 'Thành công gần nhất' }, { key: 'hours', label: 'Đã qua (giờ)', fmt: 'num1' }, { key: 'fail', label: 'Lỗi liên tiếp', fmt: 'int' }],
    rows: list.map(c => ({ client: c.client, ip: c.ip || '', status: BK_STATUS[c.status] || '', statusLabel: c.statusLabel || '', policies: c.policies.join(', '),
      lastSuccessAt: c.lastSuccessAt ? uiDateTime(c.lastSuccessAt, 'full') : 'Chưa có', hours: c.lastSuccessAt ? c.hoursSinceSuccess : '', fail: c.consecutiveFail || 0 })),
    notes: [['Đánh giá', f.status !== 'all' && BK_STATUS[f.status]], ['Tìm', f.q.trim()], ['Máy chủ backup', st.server !== 'all' && st.server]] });
}

/* All jobs of the current filter (one call, API max 5.000); the screen holds 1.000. */
async function bkExportJobs(btn) {
  const st = bkState(), f = st.jobFilter;
  const code = (r) => `${r.status !== null && r.status !== undefined ? `${r.status} · ` : ''}${r.statusText || ''}`;
  await uiExportList({ btn, filename: 'ICO_Backup_job', title: 'Job backup',
    cols: [{ key: 'jobId', label: 'Job ID' }, { key: 'jobType', label: 'Loại' }, { key: 'client', label: 'Client' }, { key: 'ip', label: 'IP' }, { key: 'policy', label: 'Policy / lịch' },
      { key: 'start', label: 'Bắt đầu' }, { key: 'minutes', label: 'Thời lượng (phút)', fmt: 'int' }, { key: 'gb', label: 'GB', fmt: 'num1' }, { key: 'outcome', label: 'Kết quả' }, { key: 'code', label: 'Mã · mô tả' }],
    rows: async () => {
      const j = st.jobs.rows.length < st.jobs.total ? await api.backup.jobs({ query: bkJobsQuery(5000) }) : st.jobs;
      return { rows: j.rows.map(r => ({ jobId: String(r.jobId), jobType: bkJobType(r.jobType),client: r.clientName || '', ip: r.ip || '', policy: [r.policyName, r.scheduleLabel].filter(Boolean).join(' · '),
        start: uiDateText(r.startTime), minutes: r.elapsedSec ? Math.round(r.elapsedSec / 60) : '', gb: (r.kbytes || 0) / 1048576, outcome: BK_OUTCOME[r.outcome].label, code: code(r) })),
        notes: [j.rows.length < j.total && ['Giới hạn', `Chỉ gồm ${bkNum(j.rows.length)} / ${bkNum(j.total)} job.`]] };
    },
    notes: [['Kết quả', f.outcome !== 'all' && (BK_OUTCOME[f.outcome] || {}).label], ['Loại job', f.category !== 'all' && (BK_JOB_CAT.find(([k]) => k === f.category) || [])[1]], ['Tìm', f.q.trim()],
      ['Máy chủ backup', st.server !== 'all' && st.server], ['Số ngày', !f.night && st.days], ['Đêm', f.night && uiDate(f.night)], ['Policy', f.pol]] });
}

function bkClients(s) {
  const st = bkState(), f = st.clientFilter;
  // The selection is the client NAME (audit FE-20): an array index pointed at another client after a filter / reload.
  const all = (s.clients || []).map((c, i) => ({ ...c, _i: i }));
  const list = bkClientsListed(all, f);
  const cnt = (k) => all.filter(c => k === 'all' || c.status === k).length;
  // a linked client opens its cause group; otherwise the first row on screen is picked
  const causes = f.q.trim() ? [] : bkCauses(list.filter(c => c.status === 'crit' || c.status === 'warn')).filter(g => g.items.length >= BK_CAUSE_MIN);
  const hidden = new Set(causes.filter(g => !st.openCauses.has(g.key)).flatMap(g => g.items.map(c => c.client)));
  if (st.deepSel && hidden.has(st.clientSel)) st.openCauses.add(causes.find(g => g.items.some(c => c.client === st.clientSel)).key);
  else if (!list.some(c => c.client === st.clientSel) || hidden.has(st.clientSel)) st.clientSel = (bkCauses(list).flatMap(g => g.items).find(c => !hidden.has(c.client)) || {}).client || null;
  const groups = ['crit', 'warn', 'ok', 'na'].map(k => {
    const g = list.filter(c => c.status === k);
    if (!g.length) return '';
    const row = (c) => `
      <li class="hm-row" role="option" id="bkc-${c._i}" data-bk-client="${esc(c.client)}" aria-selected="${c.client === st.clientSel}">
        <span class="hm-lv lv-${esc(c.status)}" aria-hidden="true"></span>
        <span class="hm-t">${esc(c.client)}</span>
        <span class="hm-r">${c.lastSuccessAt ? `<b>${bkHours(c.hoursSinceSuccess)}</b>${c.consecutiveFail ? `${c.consecutiveFail} lần lỗi liền` : 'từ lần thành công'}` : `<b>Chưa có lần thành công</b>${c.consecutiveFail ? `${c.consecutiveFail} lần lỗi liền` : ''}`}</span>
        <span class="hm-m">IP ${esc(c.ip || '—')} · ${esc(c.statusLabel)} · ${esc(c.policies.join(', ') || '—')}</span>
        <span class="sr-only">${esc(BK_STATUS[c.status] || '')}</span></li>`;
    const grouped = k !== 'ok' && k !== 'na' && !f.q.trim();
    return `<li class="hm-group" role="presentation"><span>${esc(BK_STATUS[k])}</span><span>${g.length}</span></li>` + (grouped ? bkCauses(g) : [{ items: g }]).map(cg => {
      if (!grouped || cg.items.length < BK_CAUSE_MIN) return cg.items.map(row).join('');
      const open = st.openCauses.has(cg.key);
      return `<li class="bk-cause" role="presentation"><button type="button" class="bk-cause-btn" data-bk-cause="${esc(cg.key)}" aria-expanded="${open}"><i data-lucide="chevron-down"></i><span>${esc(bkCauseTitle(cg))}</span></button></li>${open ? cg.items.map(row).join('') : ''}`;
    }).join('');
  }).join('');
  const sel = list.find(c => c.client === st.clientSel);
  const crit = cnt('crit'), warn = cnt('warn');
  const filtering = [...(f.status !== 'all' ? [`Đánh giá ${BK_STATUS[f.status]}`] : []), ...(f.q.trim() ? [`Tìm “${f.q.trim()}” (${bkNum(list.length)} client)`] : [])];      // a search kept from an earlier visit is said, with a way out
  const verdict = uiVerdict(bkClientsLevel(crit, warn, all.length) || 'info', s.period ? `${s.period.days} ngày qua` : '',
    !all.length ? 'Chưa có client nào trong kỳ để đánh giá RPO.'
      : crit || warn ? `${bkNum(crit)} client cần xử lý và ${bkNum(warn)} client cần theo dõi trên ${bkNum(all.length)} client.` : `Cả ${bkNum(all.length)} client không có client nào cần xử lý hay theo dõi.`,
    [], 'Kết luận client và RPO');
  return `
    ${verdict}
    <section class="table-card">
      <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">Client &amp; RPO${uiInfo(`RPO mục tiêu: VM thuộc hệ thống theo mức quan trọng (Cài đặt → Ngưỡng backup), client khác theo lịch backup hoặc ngưỡng chung ${bkNum(s.thresholds.rpo_hours)} giờ. Nghiêm trọng khi quá RPO thêm ${bkNum(Math.max(0, s.thresholds.rpo_crit_hours - s.thresholds.rpo_hours))} giờ hoặc lỗi liên tiếp từ ${s.thresholds.consecutive_fail} lần. Tab Khôi phục & DR đo theo bản khôi phục được trong catalog.`, 'Cách đánh giá RPO')}</div></div></div>
      ${bkBar(bkSearch('clientQ', f.q, 'Client, IP hoặc policy') + bkSel('clientStatus', 'Đánh giá', ['all', 'crit', 'warn', 'ok'].map(k => `<option value="${k}" ${f.status === k ? 'selected' : ''}>${k === 'all' ? 'Tất cả' : BK_STATUS[k]} (${cnt(k)})</option>`).join('')), uiXlsxButton('data-bk-xlsx="clients"', list.length), filtering.length)}
      ${bkFilterLine(filtering, 'clients')}
      <div class="hm-split hm-sheet cp-split" data-sel-param="sel">
        <div class="hm-list"><ul class="hm-rows" id="bkClientList" role="listbox" tabindex="0" aria-label="Client backup, nhóm theo đánh giá"${sel ? ` aria-activedescendant="bkc-${sel._i}"` : ''}>${groups || `<li role="presentation">${(all.length ? uiNoMatch(all.length, 'data-bk-clear="clients"', 'client') : uiEmpty('Không có client phù hợp.'))}</li>`}</ul>
          <p class="hm-hint"><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span><span>${list.length} / ${all.length} client</span></p></div>
        <div class="hm-detail" id="bkClientDetail" aria-live="polite">${bkClientDetail(sel)}</div>
      </div>
    </section>`;
}

/* A failing client: what went wrong comes first (its jobs, the day's diagnosis); otherwise the restore points. */
/* The diagnosis of the day the client last ran (Việt Nam calendar day, as the diagnosis counts), with the client marked. */
function bkDiagnoseHref(c) {
  const day = c.lastJobAt ? new Date(Date.parse(c.lastJobAt) + 7 * 36e5).toISOString().slice(0, 10) : '';
  return `#/backup/diagnose?${new URLSearchParams({ client: c.client, ...(day && day >= uiTodayVn(-BKD_MAX_DAYS) ? { day } : {}), ...bkServerParam() })}`;
}

function bkClientActions(c) {
  const failing = c.consecutiveFail > 0;
  const btn = (action, icon, label, main, extra = '') => `<button class="btn btn-${main ? 'primary' : 'secondary'} btn-sm" type="button" data-bk-action="${action}"${extra} data-client="${esc(c.client)}"><i data-lucide="${icon}"></i>${label}</button>`;
  const restore = btn('client-restore', 'history', 'Điểm khôi phục &amp; thử policy', !failing, ` data-key="${esc(c.key)}"`);
  const jobs = btn('client-jobs', 'list-checks', 'Xem job của client', failing);
  return failing ? `${jobs}<a class="btn btn-secondary btn-sm" href="${esc(bkDiagnoseHref(c))}"><i data-lucide="siren"></i>Chẩn đoán lỗi</a>${restore}` : restore + jobs;
}

function bkClientDetail(c) {
  if (!c) return uiEmpty('Chọn một client ở danh sách bên trái.');
  const code = c.lastStatus !== null && c.lastStatus !== undefined ? `<code>${esc(String(c.lastStatus))}</code> · ` : '';
  const fact = (l, v) => `<div><dt>${l}</dt><dd>${v}</dd></div>`;
  return `
    ${uiSheetBar('data-bk-back', 'Về danh sách client')}
    ${uiDetailHead(esc(c.client), '', bkLevel(c.status, c.statusLabel))}
    <div class="hm-d-meta"><span class="mono">IP ${esc(c.ip || '—')}</span><span>${esc(c.policyTypes.join(', ') || '—')}</span><span>${esc(c.policies.join(', ') || '—')}</span></div>
    ${c.note ? `<div class="hm-d-sec"><h4>Tình trạng</h4><p>${esc(c.note)}</p></div>` : ''}
    <div class="hm-d-sec"><h4>Kết quả job gần nhất</h4><p>${code}${esc(c.lastStatusText || '—')}</p></div>
    ${c.action ? `<div class="hm-d-sec"><h4>Việc cần làm</h4><p>${esc(c.action)}</p></div>` : ''}
    ${bkCatalogGap(c) ? `<div class="hm-d-sec"><h4>Job và catalog không khớp</h4><p>${uiPill('warn', UI_LEVELS.warn[1])} ${esc(bkCatalogGap(c))}</p></div>` : ''}
    <dl class="bk-facts">
      ${fact('Job gần nhất', bkDate(c.lastJobAt))}
      ${fact('Thành công gần nhất', bkDate(c.lastSuccessAt))}
      ${fact('Đã qua (RPO)', bkHours(c.hoursSinceSuccess))}
      ${fact('RPO mục tiêu', `${bkNum(c.rpoHours)} giờ · ${esc(c.rpoLabel || '')}`)}
      ${fact('Lỗi liên tiếp', c.consecutiveFail ? String(c.consecutiveFail) : '—')}
      ${fact('Job trong kỳ', `${bkNum(c.jobs)} · lỗi ${bkNum(c.failed)}`)}
      ${fact('Dung lượng', `${bkNum(c.tb, 2)} TB`)}
    </dl>
    <div class="hm-d-actions">${bkClientActions(c)}</div>`;
}

function bkClientSelect(name, focus) {
  const st = bkState();
  st.clientSel = name;
  const list = $('#bkClientList');
  if (!list) return;
  uiListSelect('#bkClientList', 'bkClient', name, focus);
  const all = st.summary.clients || [];
  const i = all.findIndex(c => c.client === name);
  $('#bkClientDetail').innerHTML = bkClientDetail(i >= 0 ? { ...all[i], _i: i } : null);
  refreshIcons();
  uiSelHash({ sel: name, client: '' }, !focus);
  st.lastQuery = uiPageHash();      // our own write is not a new deep link (as bkSyncUrl)
  if (focus) list.focus();
  else if (uiSheetMode()) uiSheet(list.closest('.hm-split'), true);
}

/* Job list: a table from 640 px up, one card per job below it (result + error code visible without scrolling). */
function bkJobsList() {
  const j = bkState().jobs;
  if (!j || j.loading) return uiNote('Đang tải job…');
  if (j.error) return uiError(`Không tải được danh sách job: ${j.error}`);
  const code = (r) => `${r.status !== null && r.status !== undefined ? `<b>${r.status}</b> · ` : ''}${esc(r.statusText)}`;
  const fj = bkState().jobFilter, total = (bkState().summary && bkState().summary.kpis.jobs) || 0;
  const none = total && (fj.outcome !== 'all' || fj.category !== 'all' || fj.q || fj.night || fj.pol) ? uiNoMatch(total, 'data-bk-clear="jobs"', 'job') : uiEmpty('Không có job phù hợp.');
  // parent jobs (VMware / multistream) are not counted by the verdict or the KPIs, so they stay off the list unless asked for
  const parentIds = new Set(j.rows.filter(r => r.parentJobId).map(r => `${r.nbuKey}|${r.parentJobId}`));
  const isParent = (r) => parentIds.has(`${r.nbuKey}|${r.jobId}`), nParents = j.rows.filter(isParent).length;
  const sorted = applySort(bkState().showParents ? j.rows : j.rows.filter(r => !isParent(r)), 'bkJobs', (r, k) => k === 'outcome' ? BK_OUTCOME[r.outcome].label : (k === 'jobId' || k === 'status' || k === 'elapsedSec' || k === 'kbytes') ? (r[k] ?? -1) : String(r[k] || ''));
  const tr = (r, cls = '') => `<tr${cls}>
      <td>${esc(String(r.jobId))}${r.parentJobId ? `<span class="muted-sub">cha ${esc(String(r.parentJobId))}</span>` : ''}</td><td>${esc(bkJobType(r.jobType))}</td>
      <td>${bkClientLink(r.clientName)}</td><td class="mono">${esc(r.ip || '—')}</td><td>${esc(r.policyName || '—')}<span class="muted-sub">${esc(r.scheduleLabel || '')}</span></td>
      <td>${bkDate(r.startTime)}</td><td class="num">${r.elapsedSec ? bkNum(r.elapsedSec / 60, 0) + ' ph' : '—'}</td><td class="num">${bkNum((r.kbytes || 0) / 1048576, 2)}</td>
      <td>${bkPill(BK_OUTCOME[r.outcome].cls, BK_OUTCOME[r.outcome].label)}</td>
      <td class="wrap">${code(r)}${r.group ? `<span class="muted-sub">${esc(r.group)}</span>` : ''}</td></tr>`;
  const card = (r) => `<li class="bk-job-card">
      <div class="bk-job-top">${bkPill(BK_OUTCOME[r.outcome].cls, BK_OUTCOME[r.outcome].label)}<span>${bkClientLink(r.clientName)}</span><span class="mono">${esc(r.ip || '—')}</span></div>
      <p class="bk-job-err">${code(r)}${r.group ? `<span class="muted-sub">${esc(r.group)}</span>` : ''}</p>
      <p class="muted-sub">${esc(r.policyName || '—')}${r.jobType ? ` · ${esc(bkJobType(r.jobType))}` : ''}${r.scheduleLabel ? ` · ${esc(r.scheduleLabel)}` : ''}</p>
      <p class="muted-sub">${bkDate(r.startTime)} · ${r.elapsedSec ? bkNum(r.elapsedSec / 60, 0) + ' ph' : '—'} · ${bkNum((r.kbytes || 0) / 1048576, 2)} GB · job ${esc(String(r.jobId))}</p></li>`;
  // the same failure of one policy (16 × code 129) is one row that opens; its place is that of its first job in the sort
  const items = bkJobGroups(sorted), open = bkState().openJobs;
  const rows = items.map(g => {
    if (!g.key) return tr(g.jobs[0]);
    const r = g.jobs[0], n = g.jobs.length, clients = new Set(g.jobs.map(x => x.clientName)).size, on = open.has(g.key);
    return `<tr class="bk-job-group"><td colspan="2"><button type="button" class="btn btn-secondary btn-sm" data-bk-jobgroup="${esc(g.key)}" aria-expanded="${on}">${on ? 'Thu gọn' : 'Mở'} ${bkNum(n)} job</button></td>
      <td colspan="2"><b>${bkNum(clients)} client</b></td><td>${esc(r.policyName || '—')}</td><td>${bkDate(r.startTime)}</td><td class="num">—</td>
      <td class="num">${bkNum(g.jobs.reduce((t, x) => t + (x.kbytes || 0), 0) / 1048576, 2)}</td><td>${bkPill(BK_OUTCOME[r.outcome].cls, BK_OUTCOME[r.outcome].label)}</td><td class="wrap">${code(r)}</td></tr>`
      + (on ? g.jobs.map(x => tr(x, ' class="bk-job-member"')).join('') : '');
  }).join('');
  const cards = items.map(g => {
    if (!g.key) return card(g.jobs[0]);
    const r = g.jobs[0];
    return `<li class="bk-job-card"><div class="bk-job-top">${bkPill(BK_OUTCOME[r.outcome].cls, BK_OUTCOME[r.outcome].label)}<b>${esc(r.policyName || '—')}: ${bkNum(g.jobs.length)} job</b></div><p class="bk-job-err">${code(r)}</p>
      <details class="hm-ev-more"${open.has(g.key) ? ' open' : ''}><summary>Xem ${bkNum(g.jobs.length)} job và IP</summary><ul>${g.jobs.map(card).join('')}</ul></details></li>`;
  }), first = 20;      // phone: the rest on demand, 100 cards are 19 screens
  const head = [['jobId', 'Job ID'], ['jobType', 'Loại'], ['clientName', 'Client'], ['ip', 'IP'], ['policyName', 'Policy / lịch'], ['startTime', 'Bắt đầu'], ['elapsedSec', 'Thời lượng', 'num'], ['kbytes', 'GB', 'num'], ['outcome', 'Kết quả'], ['status', 'Mã · mô tả']]
    .map(([k, l, c]) => `<th data-key="${k}"${c ? ` class="${c}"` : ''}>${l}</th>`).join('');
  const narrow = bkFilterLine([fj.q && `Tìm “${fj.q}”`, fj.night && `Đêm ${uiDate(fj.night)} (từ ${bkCutoff()}:00)`, fj.pol && `Policy ${fj.pol}`,
    fj.outcome !== 'failed' && `Kết quả ${fj.outcome === 'all' ? 'mọi loại' : BK_OUTCOME[fj.outcome].label}`, fj.category !== 'backup' && (BK_JOB_CAT.find(([k]) => k === fj.category) || [])[1]]
    .filter(Boolean).concat(fj.q || fj.night || fj.pol ? [`${bkNum(sorted.length)} dòng (kết luận phía trên tính mọi job trong kỳ)`] : []), 'narrow');
  // a failed parent whose failed children are not in the list cannot be told apart here: under the verdict's own filter, name the difference
  const failed = (bkState().summary || {}).kpis?.failed, plain = fj.outcome === 'failed' && fj.category === 'backup' && !fj.q && !fj.night && !fj.pol && j.rows.length >= j.total;
  const extra = plain && failed !== undefined && sorted.length > failed ? `${bkNum(sorted.length)} dòng: ${bkNum(failed)} job lỗi (số ở kết luận) và ${bkNum(sorted.length - failed)} job cha lỗi dù job con không lỗi.` : '';
  const count = `${j.rows.length < j.total ? `Hiển thị ${bkNum(sorted.length)} / ${bkNum(j.total)} job (gồm job cha).` : extra || `${bkNum(sorted.length)} job.`}${nParents
    ? ` <button class="btn btn-ghost btn-sm" type="button" data-bk-parents aria-pressed="${bkState().showParents}">${bkState().showParents ? 'Ẩn' : 'Hiện thêm'} ${bkNum(nParents)} job cha (không tính vào số lỗi)</button>` : ''}`;
  return `${narrow}<div class="table-scroll bk-job-table"><table class="data-table" id="bkJobsTable"><thead><tr>${head}</tr></thead>
      <tbody>${rows || `<tr><td colspan="10">${none}</td></tr>`}</tbody></table></div>
    <div class="bk-job-cards"><ul aria-label="Job backup">${cards.slice(0, first).join('') || `<li>${none}</li>`}</ul>${cards.length > first
      ? `<details class="hm-ev-more"><summary>Xem thêm ${uiNumber(cards.length - first)} dòng</summary><ul>${cards.slice(first).join('')}</ul></details>` : ''}</div>
    <div class="row-count">${count} Nút Xuất danh sách ở thanh lọc tải đủ các job đang lọc.${j.rows.length < j.total ? ' Sắp cột chỉ sắp trong các job đang hiện.' : ''}</div>
    ${bkProbeBox()}`;
}

/* Jobs with the same policy, outcome and code: three or more read as one group (key set), the rest stay single rows. */
function bkJobGroups(rows) {
  const m = new Map(), keyOf = (r) => (r.outcome === 'failed' || r.outcome === 'partial' ? `${r.nbuKey}|${r.policyName}|${r.status}|${r.outcome}` : `${r.nbuKey}|${r.jobId}`);
  rows.forEach(r => {
    const k = keyOf(r);
    if (!m.has(k)) m.set(k, []);
    m.get(k).push(r);
  });
  // singles keep the place the sorted column gave them; a group stands where its first job does
  return rows.flatMap(r => { const jobs = m.get(keyOf(r)); return jobs.length < 3 ? [{ jobs: [r] }] : jobs[0] === r ? [{ key: keyOf(r), jobs }] : []; });
}

/* Jobs tab conclusion: the failure count and the largest cause of the period (server + days of the header, not the list filters). */
function bkJobsVerdict(s) {
  const k = s.kpis, g = (s.failureGroups || [])[0];
  return uiVerdict(!k.jobs ? 'info' : bkPctLevel(k.successRate, s.thresholds.success_target_pct, s.thresholds.success_crit_pct) || 'info', `${s.period.days} ngày qua`,
    !k.jobs ? 'Chưa đủ dữ liệu: không có job backup nào trong kỳ.' : !k.failed ? `Không có job lỗi trong ${bkNum(k.jobs)} job.`
      : `${bkNum(k.failed)} / ${bkNum(k.jobs)} job lỗi${g ? `; nhiều nhất do ${g.label.toLowerCase()} (${bkNum(g.count)} job, ${bkNum(g.clientCount)} client)` : ''}.`, [], 'Kết luận job backup');
}

function bkBindJobSort() {
  bindSortableHeaders('bkJobsTable', 'bkJobs', () => { $('#bkJobsList').innerHTML = bkJobsList(); bkBindJobSort(); refreshIcons(); });
  highlightSortHeaders('bkJobsTable', 'bkJobs');
}

/* A job ID searched but not in ICO: an admin asks NetBackup directly (read-only) why. */
function bkProbeBox() {
  const st = bkState(), q = String(st.jobFilter.q || '').trim();
  if (!uiIsAdmin() || !/^\d{1,12}$/.test(q) || (st.jobs.rows || []).length) return '';
  return `<div class="bk-probe" id="bkProbe"><button class="btn btn-secondary btn-sm" type="button" data-bk-action="probe-job" data-job="${esc(q)}"><i data-lucide="search"></i>Tra job ${esc(q)} trên NetBackup</button>
    <div id="bkProbeOut" role="status" aria-live="polite"></div></div>`;
}

/* Plain-language verdict of one probe answer (backup/collector.probe_job). */
function bkProbeVerdict(name, r) {
  const d = r.direct;
  const head = d ? `NetBackup trả job ${esc(String(d.jobId))}: ${esc(d.policyName || '—')} · ${esc(d.scheduleName || '—')} · ${esc(d.clientName || '—')} · bắt đầu ${bkDate(d.startTime)} (API: ${esc(r.rawStartTime || '—')}) · mã ${esc(String(d.status ?? '—'))}.`
    : `NetBackup không trả job này${r.directError ? `: ${esc(r.directError)}` : '.'}`;
  const why = !d ? 'Tài khoản API của ICO không thấy job — kiểm tra quyền View job trong RBAC role của tài khoản này (policy / client của job).'
    : r.inIco ? 'ICO đã lưu job này.'
    : r.listError ? `Danh sách job lỗi: ${esc(r.listError)}`
    : r.inSyncFilter ? 'Danh sách job có trả job này nhưng ICO chưa lưu — bấm Đồng bộ ngay rồi tra lại; còn thiếu thì báo lại kết quả này.'
    : 'Danh sách job (bộ lọc thời gian mà ICO dùng khi đồng bộ) KHÔNG trả job này dù gọi trực tiếp thì có — báo lại kết quả này để sửa bộ lọc.';
  const page = r.firstPage ? `<br><span class="muted-sub">Trang đầu danh sách: ${bkNum(r.firstPage.items)} job · phân trang NetBackup: <span class="mono">${esc(JSON.stringify(r.firstPage.pagination ?? null))}</span></span>` : '';
  const runs = (r.recentSyncs || []).slice(0, 3).map(x => `${bkDate(x.startedAt)} · ${x.status === 'ok' ? 'thành công' : 'lỗi'} · ${bkNum(x.jobs ?? 0)} job${x.message ? ' · ' + esc(x.message) : ''}`);
  return `<p><b>${esc(name)}</b> — ${head}<br>${why}${page}${runs.length ? `<br><span class="muted-sub">Đồng bộ gần nhất: ${runs.join(' | ')}</span>` : ''}</p>`;
}

function bkJobs() {
  const st = bkState(), f = st.jobFilter;
  return `
    <section class="table-card">
      <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">Job backup${uiInfo(`Job của ${st.server === 'all' ? 'mọi máy chủ backup' : `máy chủ ${st.server}`} trong ${f.night ? `đêm ${uiDate(f.night)}` : bkPeriodText(st.days)}, lưu theo mỗi lần đồng bộ. Đổi ở thanh Máy chủ / Kỳ phía trên.`, 'Phạm vi danh sách job')}</div></div>
        </div>
      ${bkBar(bkSearch('jobQ', f.q, 'Client, IP, policy, mã lỗi, job ID', 'bk-job-q') + bkSel('jobOutcome', 'Kết quả', [['all', 'Mọi kết quả'], ...['failed', 'partial', 'success', 'running'].map(k => [k, BK_OUTCOME[k].label])].map(([k, l]) => `<option value="${k}" ${f.outcome === k ? 'selected' : ''}>${l}</option>`).join(''))
        + bkSel('jobCategory', 'Loại job', BK_JOB_CAT.map(([k, l]) => `<option value="${k}" ${f.category === k ? 'selected' : ''}>${l}</option>`).join('')),
        uiXlsxButton('data-bk-xlsx="jobs"', !!(bkState().jobs && bkState().jobs.rows && bkState().jobs.rows.length)), [f.q, f.outcome !== 'failed', f.category !== 'backup'].filter(Boolean).length)}
      <div id="bkJobsList">${bkJobsList()}</div>
    </section>`;
}

const bkCovKey = (v) => `${v.vcenterKey || ''}|${v.vm}`;
/* The VMs the name rule leaves out stay in sight: which, the word that hid them, who added it, and the way back. */
function bkExcludedBox(cov) {
  const list = cov.excludedVms || [];
  if (!list.length) return '';
  return `<section class="table-card"><details class="bk-more"><summary>${bkNum(list.length)} VM loại trừ theo tên</summary>
    <p class="panel-sub">VM có tên chứa từ khoá loại trừ không được đếm hay cảnh báo. Danh sách từ khoá sửa ở trang <a href="#/settings/backup" data-nav-link="bk-config">Ngưỡng backup</a>.</p>
    <div class="table-scroll table-scroll-flat"><table class="data-table table-stack" data-ui-sort data-fold="3"><thead><tr><th>VM</th><th>IP</th><th>Từ khoá</th><th>Thêm bởi</th><th data-nosort><span class="sr-only">Thao tác</span></th></tr></thead>
    <tbody>${bkCells(list.map(v => `<tr><td>${uiEntityLink('vm', v.vm, v.vcenterKey)}</td><td class="mono">${esc(v.ip || '—')}</td><td>${esc(v.word)}</td><td>${v.by ? `${esc(v.by)}<span class="muted-sub">${bkDate(v.at)}</span>` : '<span class="muted">Mặc định hoặc không còn nhật ký</span>'}</td>
      <td class="stack-actions">${uiCanEdit('backup') ? `<button class="btn btn-secondary btn-sm" type="button" data-bk-include="${esc(v.word)}">Bỏ loại trừ<span class="sr-only"> ${esc(v.vm)}</span></button>` : ''}</td></tr>`).join(''), ['', 'IP', 'Từ khoá', 'Thêm bởi', ''])}</tbody></table></div></details></section>`;
}

/* VM needing a backup check: the list as filtered on screen (the same array feeds the table and the Excel export). */
function bkCovListed(cov, f) {
  const q = f.q.trim().toLowerCase();
  const pass = (v) => (f.vc === 'all' || (v.vcenterKey || 'import') === f.vc) && (f.cl === 'all' || v.cluster === f.cl);
  const vms = (f.state === 'unprotected' ? cov.unprotectedVms : f.state === 'failing' ? cov.failingVms : cov.unprotectedVms.concat(cov.failingVms))
    .filter(v => pass(v) && (!q || `${v.vm} ${v.cluster} ${v.host || ''} ${v.ip || ''}`.toLowerCase().includes(q)));
  return { vms, pass };
}

async function bkExportCoverage(btn) {
  const st = bkState(), f = st.covFilter, { vms } = bkCovListed(st.summary.coverage, f);
  await uiExportList({ btn, filename: 'ICO_Backup_do_phu_VM', title: 'VM cần xác nhận backup',
    cols: [{ key: 'vm', label: 'VM' }, { key: 'ip', label: 'IP' }, { key: 'vc', label: 'vCenter' }, { key: 'cluster', label: 'Cluster' }, { key: 'host', label: 'Host' },
      { key: 'vcpu', label: 'vCPU', fmt: 'int' }, { key: 'ram', label: 'RAM (GB)', fmt: 'num1' }, { key: 'disk', label: 'Disk (GB)', fmt: 'num1' }, { key: 'state', label: 'Tình trạng' }],
    rows: vms.map(v => ({ vm: v.vm, ip: v.ip || '', vc: v.vcenterKey || '', cluster: v.cluster || '', host: v.host || '', vcpu: v.vcpu, ram: v.ramGB, disk: v.diskGB,
      state: BK_COV_STATE[v.state] })),
    notes: [['Tình trạng', BK_COV_STATE[f.state]], ['vCenter', f.vc !== 'all' && f.vc], ['Cluster', f.cl !== 'all' && f.cl], ['Tìm', f.q.trim()]] });
}

function bkCoverage(s) {
  const cov = s.coverage;
  if (!cov.available) return `${bkScopePanel(cov)}<section class="table-card"><div class="empty-note">Chưa có inventory vCenter để đối chiếu. Bấm “Đồng bộ ngay” (vCenter) — trang này tự cập nhật sau khi đồng bộ xong.</div></section>`;
  const f = bkState().covFilter;
  const { vms, pass } = bkCovListed(cov, f);
  const vcOpts = [...new Set(cov.byCluster.map(c => c.vcenterKey))].sort();
  const clOpts = [...new Set(cov.byCluster.filter(c => f.vc === 'all' || c.vcenterKey === f.vc).map(c => c.cluster))].sort();
  const byCl = cov.byCluster.filter(c => pass({ vcenterKey: c.vcenterKey, cluster: c.cluster })).map(c => `<tr><td>${esc(c.vcenterKey)}</td><td><b>${esc(c.cluster)}</b></td><td class="num">${c.total}</td><td class="num">${c.protected}</td>
    <td class="num">${c.failing || 0}</td><td class="num">${c.unprotected ? `<b class="tone-crit">${c.unprotected}</b>` : 0}</td><td class="num">${bkPct(c.pct)}</td></tr>`).join('');
  const all = f.state === 'all';   // one state chosen = the column would repeat the filter
  const total = cov.unprotectedVms.length + cov.failingVms.length;
  const admin = uiCanEdit('backup'), owners = uiCanManageOwners(), tick = admin || owners, cols = 5 + (all ? 1 : 0) + (tick ? 1 : 0);
  const sel = bkState().covSel;
  const names = new Set(vms.map(v => bkCovKey(v)));
  [...sel].forEach(k => { if (!names.has(k)) sel.delete(k); });      // a row no longer listed is not acted on
  const rows = applySort(vms, 'bkCov', (v, k) => k === 'owner' ? `${(v.system || {}).code || ''} ${(v.system || {}).ownerEmail || ''}` : String(v[k] || '')).map(v => `<tr>${tick ? `<td class="bk-cov-tick"><input type="checkbox" data-bk-covsel="${esc(bkCovKey(v))}" aria-label="Chọn ${esc(v.vm)}" ${sel.has(bkCovKey(v)) ? 'checked' : ''}></td>` : ''}<td>${uiEntityLink('vm', v.vm, v.vcenterKey)}</td><td>${esc(v.ip || '—')}</td>
    <td class="wrap">${v.system ? `${uiSystemLink(v.system.id, `${v.system.code} — ${v.system.name}`)}<span class="muted-sub">${esc(v.system.ownerEmail || 'chưa có owner')}</span>` : owners && v.ciId ? `<button class="btn btn-secondary btn-sm" type="button" data-bk-assign="${esc(bkCovKey(v))}">Gán hệ thống<span class="sr-only"> cho ${esc(v.vm)}</span></button>` : '<span class="muted">Chưa gán hệ thống</span>'}</td>
    <td>${uiEntityLink('cluster', v.cluster, v.vcenterKey, false)}<span class="muted-sub">${esc(v.vcenterKey || '')}</span></td><td>${esc(v.host || '—')}</td>
    ${all ? `<td>${v.state === 'unprotected' ? bkPill('crit', BK_COV_STATE.unprotected) : bkPill('warn', BK_COV_STATE.failing)}</td>` : ''}</tr>`).join('');
  // desktop: "select all" sits in the table head and the bar appears with a selection; a phone has no table head
  const selAll = `<input type="checkbox" data-bk-covall aria-label="Chọn tất cả ${bkNum(vms.length)} VM đang hiện" ${sel.size && sel.size === vms.length ? 'checked' : ''}>`;
  const bulk = tick && vms.length && (sel.size || uiPhone()) ? `<div class="panel-toolbar bk-cov-bulk">${uiPhone() ? `<label class="infra-check">${selAll} Chọn tất cả ${bkNum(vms.length)} VM đang hiện</label>` : ''}
      <span role="status">${sel.size ? `Đã chọn ${bkNum(sel.size)} VM` : ''}</span>
      ${owners ? `<button class="btn btn-secondary btn-sm" type="button" data-bk-bulk="assign" ${sel.size ? '' : 'disabled'}>Gán hệ thống</button>` : ''}
      ${admin ? `<button class="btn btn-secondary btn-sm" type="button" data-bk-bulk="exclude" ${sel.size ? '' : 'disabled'}>Loại trừ</button>` : ''}</div>` : '';
  const excluded = `Không tính ${bkNum(cov.poweredOff)} VM tắt, ${bkNum(cov.excluded)} VM loại trừ theo tên${cov.scopeActive ? `, ${bkNum(cov.outOfScope)} VM ngoài phạm vi (kể cả VM tắt)` : ''}. Có backup: ${bkNum(cov.protected)} VM thành công trong ${s.thresholds.coverage_days} ngày.`;
  const filt = bkSel('covVc', 'vCenter', `<option value="all">Mọi vCenter</option>${vcOpts.map(x => `<option value="${esc(x)}" ${f.vc === x ? 'selected' : ''}>${esc(uiVcName(x))}</option>`).join('')}`)
    + bkSel('covCl', 'Cluster', `<option value="all">Mọi cluster</option>${clOpts.map(x => `<option value="${esc(x)}" ${f.cl === x ? 'selected' : ''}>${esc(x)}</option>`).join('')}`);
  const filtering = [...(f.q.trim() ? [`Tìm “${f.q.trim()}”`] : []), ...(f.vc !== 'all' ? [`vCenter ${uiVcName(f.vc)}`] : []), ...(f.cl !== 'all' ? [`Cluster ${f.cl}`] : []), ...(f.state !== 'unprotected' ? [f.state === 'all' ? 'Cả hai trạng thái' : BK_COV_STATE[f.state]] : [])];
  const covVerdict = uiVerdict(bkPctLevel(cov.pct, 95, 90) || 'info', `${s.thresholds.coverage_days} ngày gần nhất (đổi ở Ngưỡng backup)`,
    cov.pct === null || cov.pct === undefined ? 'Chưa đủ dữ liệu: không có VM đang chạy nào để đối chiếu.'
      : `Độ phủ VM ${bkPct(cov.pct)}${cov.scopeActive ? ` trong phạm vi ${cov.scopeLabel}` : ''}: ${bkNum(cov.unprotected)} VM chưa backup${cov.failing ? `, ${bkNum(cov.failing)} VM có job nhưng lỗi,` : ''} trên ${bkNum(cov.total)} VM đang chạy${cov.scopeActive ? `; ${bkNum(cov.outOfScope)} VM ngoài phạm vi (kể cả VM tắt) không được đếm` : ''}.`,
    total > 1 ? [`Inbox gộp ${bkNum(total)} VM này thành một việc: xử lý từng VM ở danh sách dưới.`] : [], 'Kết luận độ phủ VM');
  const vmList = `
    <section class="table-card">
      <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">VM cần xác nhận backup${uiInfo(`Xác nhận với System Owner: bổ sung vào policy / query VMware, hoặc Loại trừ (thêm tên vào từ khoá loại trừ ở trang Ngưỡng backup). Lọc vCenter / cluster áp cho cả bảng theo cluster bên dưới. ${excluded}`, 'Cách xử lý VM chưa backup')}</div></div>
        </div>
      ${bkBar(bkSearch('covQ', f.q, 'VM, host hoặc IP') + filt + bkSel('covState', 'Trạng thái backup', [...Object.entries(BK_COV_STATE), ['all', 'Cả hai']].map(([kk, l]) => `<option value="${kk}" ${f.state === kk ? 'selected' : ''}>${l}</option>`).join('')), uiXlsxButton('data-bk-xlsx="coverage"', vms.length), filtering.length)}
      ${bkFilterLine(filtering, 'coverage')}
      ${bulk}
      <div class="table-scroll"><table class="data-table table-stack table-stack-inline" id="bkCovTable" data-ph="15" data-fold="${tick ? 4 : 3}"><thead><tr>${tick ? `<th class="bk-cov-tick">${uiPhone() ? '<span class="sr-only">Chọn</span>' : selAll}</th>` : ''}${bkSortHead([['vm', 'VM'], ['ip', 'IP'], ['owner', 'Hệ thống · Owner'], ['cluster', 'Cluster'], ['host', 'Host'], ...(all ? [['state', 'Tình trạng']] : [])])}</tr></thead>
      <tbody>${bkCells(rows, [...(tick ? ['', ''] : ['']), 'IP', 'Hệ thống · Owner', 'Cluster', 'Host', ...(all ? ['Tình trạng'] : [])]) || (total && (f.q.trim() || f.vc !== 'all' || f.cl !== 'all' || f.state === 'failing')
        ? `<tr><td colspan="${cols}">${uiNoMatch(total, 'data-bk-clear="coverage"', 'VM')}</td></tr>` : uiEmptyRow(cols, 'Không có VM nào.'))}</tbody></table></div>
      <div class="row-count">${vms.length} VM</div>
    </section>
    ${bkExcludedBox(cov)}`;
  return `${covVerdict}${vmList}
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Độ phủ theo cluster</div><p class="panel-sub">Đối chiếu VM ${cov.scopeActive ? 'trong phạm vi cần backup' : 'trong inventory vCenter'} với client NetBackup theo tên VM, hostname guest hoặc IP.</p></div>
        </div>
      <div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-inline" data-ui-sort><thead><tr><th>vCenter</th><th>Cluster</th><th class="num">VM</th><th class="num">Có backup</th><th class="num">Lỗi</th><th class="num">Chưa backup</th><th class="num">Độ phủ</th></tr></thead><tbody>${bkCells(byCl, ['', 'Cluster', 'VM', 'Có backup', 'Lỗi', 'Chưa backup', 'Độ phủ'])}</tbody></table></div>
    </section>
    ${bkScopePanel(cov)}`;
}

const BK_LV_RANK = (st) => UI_LEVEL_RANK[st] ?? 9;
/* Sortable headers of the two tables: [key, label, class]; the key is read from the row by bkPoolValue / bkPolicyValue. */
const bkSortHead = (cols) => cols.map(([k, l, c]) => `<th data-key="${k}"${c ? ` class="${c}"` : ''}>${l}</th>`).join('');
const bkPoolValue = (p, k) => k === 'name' ? p.name : k === 'status' ? BK_LV_RANK(p.status) : k === 'hwm' ? (p.fill && p.fill.daysToHwm !== null && p.fill.daysToHwm !== undefined ? p.fill.daysToHwm : Infinity)
  : k === 'full' ? (p.fill && p.fill.daysToFull !== null && p.fill.daysToFull !== undefined ? p.fill.daysToFull : Infinity) : (p[k] ?? -1);
const bkPolicyValue = (p, k) => k === 'nights' ? (bkNightRule(bkState().summary, p.name)?.compliancePct ?? -1) : k === 'status' ? BK_LV_RANK(p.status) : ['name', 'policyType', 'storage', 'schedules'].includes(k) ? String(p[k] || '') : k === 'lastRunAt' ? String(p.lastRunAt || '') : (p[k] ?? -1);
function bkBindStorageSort() {
  for (const id of ['bkPools', 'bkPolicies']) {
    bindSortableHeaders(id, id, renderBackupBody);
    highlightSortHeaders(id, id);
  }
}

/* The schedule rule that covers a policy, and its nights met: a measure of its own beside the job success rate. */
const bkNightRule = (s, name) => ((s.schedule || {}).rules || []).find(r => (r.policies || []).includes(name));
function bkNights(s, name) {
  const r = bkNightRule(s, name);
  return r && r.evaluated ? `${bkPct(r.compliancePct)}<span class="muted-sub">${bkNum(r.counts.ok || 0)}/${bkNum(r.evaluated)} đêm</span>` : '—';
}

function bkStorage(s) {
  const pools = applySort(s.storage || [], 'bkPools', bkPoolValue).map(p => `<tr><td><b>${esc(p.name)}</b><span class="muted-sub">${esc([p.nbuKey, p.type, p.state].filter(Boolean).join(' · '))}</span></td><td data-label="Đánh giá">${bkLevel(p.status, p.levelReason)}</td>
    <td class="num wrap" data-label="Ngày tới ngưỡng dừng ghi">${bkFillTwo(p.fill, 'Hwm', p.fill && p.fill.daysToHwm === 0 ? `ngưỡng${bkHwmPct(p)} trên pool` : bkFillSource(p.fill) && 'catalog')}</td>
    <td class="num" data-label="Đã dùng / tổng (TB)">${bkNum(p.usedTB, 1)} / ${bkNum(p.totalTB, 1)}<span class="muted-sub">còn ${bkNum(p.freeTB, 1)}</span></td>
    <td class="bk-pool-pct" data-label="% dùng"><div class="bar"><span style="width:${Math.min(100, p.usedPct || 0)}%;background:var(--chart-s1)"></span></div><div class="bar-label"><span>${bkPct(p.usedPct)}</span><span>Ngưỡng dừng ghi${bkHwmPct(p) || ' —'}</span></div></td>
    <td class="num" data-label="TB/ngày">${p.growthTBPerDay !== null && p.growthTBPerDay !== undefined ? (p.growthTBPerDay >= 0 ? '+' : '') + bkNum(p.growthTBPerDay, 2) : '—'}</td>
    <td class="num wrap" data-label="Đầy (100 %) sau">${bkFillTwo(p.fill, 'Full')}</td></tr>`).join('');
  const pols = applySort(s.policies || [], 'bkPolicies', bkPolicyValue).map(p => `<tr><td><b><a class="entity-link" href="${esc(bkJobsHref([p.name]))}" title="Xem job của policy">${esc(p.name)}</a></b><span class="muted-sub">${esc([p.policyType, p.nbuKey, p.active === false ? 'đang tắt' : ''].filter(Boolean).join(' · '))}</span></td>
    <td class="num" data-label="Client">${bkNum(p.clients)}</td><td data-label="Storage">${esc(p.storage || '—')}</td>
    <td class="wrap" data-label="Lịch (retention)">${esc(p.schedules || '—')}</td><td data-label="Chạy gần nhất">${bkDate(p.lastRunAt)}</td><td class="num" data-label="Job">${bkNum(p.jobs)}</td>
    <td class="num" data-label="Lỗi">${p.failed ? `<b class="tone-crit">${bkNum(p.failed)}</b>` : 0}</td><td class="num" data-label="Một phần">${p.partial ? `<b class="tone-warn">${bkNum(p.partial)}</b>` : 0}</td>
    <td class="num" data-label="Job đạt">${bkPct(p.successRate)}</td><td class="num" data-label="Đêm đạt">${bkNights(s, p.name)}</td><td data-label="Đánh giá job">${bkLevel(p.status, p.statusLabel)}</td></tr>`).join('');
  // the pool levels the backend computed; no threshold of its own
  const all = s.storage || [], worstLv = all.length ? uiWorst(...all.map(p => p.status)) : 'info', at = all.filter(p => p.status === worstLv);
  const verdict = uiVerdict(worstLv, 'Disk pool', !all.length ? 'Chưa đủ dữ liệu: chưa đọc được disk pool nào.'
    : worstLv === 'ok' ? `${bkNum(all.length)} disk pool đều an toàn.`
      : `${bkNum(at.length)} / ${bkNum(all.length)} disk pool ${uiLevelWord(worstLv) || 'cần xem'}: ${at.slice(0, 3).map(p => `${p.name}${p.levelReason ? ` (${p.levelReason})` : ''}`).join(', ')}.`, [], 'Kết luận lưu trữ backup');
  return `
    ${verdict}
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Disk pool</div><p class="panel-sub">THEO DÕI từ ${bkNum(s.thresholds.storage_warn_pct)}\u00a0%, VƯỢT NGƯỠNG từ ${bkNum(s.thresholds.storage_crit_pct)}\u00a0% hoặc khi dự kiến chạm ngưỡng dừng ghi${uiInfo('Mức % đặt trên disk pool: chạm mức này, NetBackup coi pool là đầy và không ghi job mới vào.', 'Ngưỡng dừng ghi')} trong ${s.thresholds.storage_days_warn} ngày theo xu hướng 30 ngày.</p></div></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-inline bk-pools" id="bkPools"><thead><tr>${bkSortHead([['name', 'Disk pool'], ['status', 'Đánh giá pool'], ['hwm', 'Ngày tới ngưỡng dừng ghi', 'num'], ['usedTB', 'Đã dùng / tổng (TB)', 'num'], ['usedPct', '% dùng'], ['growthTBPerDay', 'TB/ngày', 'num'], ['full', 'Đầy (100 %) sau', 'num']])}</tr></thead>
      <tbody>${pools || uiEmptyRow(7, 'Chưa có dữ liệu disk pool (cần quyền xem Storage).')}</tbody></table></div>
      <div class="chart-wrap" style="margin-top:var(--space-4);min-height:240px;"><canvas id="bkChartStorage" role="img" aria-label="Dung lượng đã dùng của từng disk pool"></canvas></div>
    </section>
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Policy backup${uiInfo('Policy đang bật mà không có job trong 48 giờ được đánh giá “Không chạy”. Số client của policy VMware lấy theo VM thực tế được backup. “Job đạt” là tỷ lệ job, tính cả job một phần (mã 1); “Đêm đạt” là tỷ lệ đêm mọi client xong trọn vẹn đúng lịch, nên cùng một policy có thể 100 % job mà 0 % đêm.', 'Policy backup')}</div>
        <p class="panel-sub">Chi tiết từng đêm ở <a href="#/backup/schedule" data-nav-link="bk-schedule">Tuân thủ lịch</a>. Kho giảm bao nhiêu khi chuyển policy ra NAS: <a href="#/backup/whatif" data-nav-link="bk-whatif">mở tab Giả định</a>.</p></div></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-inline" id="bkPolicies" data-ph="15"><thead><tr>${bkSortHead([['name', 'Policy'], ['clients', 'Client', 'num'], ['storage', 'Storage'], ['schedules', 'Lịch (retention)'], ['lastRunAt', 'Chạy gần nhất'], ['jobs', 'Job', 'num'], ['failed', 'Lỗi', 'num'], ['partial', 'Một phần', 'num'], ['successRate', 'Job đạt', 'num'], ['nights', 'Đêm đạt', 'num'], ['status', 'Đánh giá job']])}</tr></thead>
      <tbody>${pols || uiEmptyRow(11, 'Chưa có dữ liệu policy (cần quyền xem Policy).')}</tbody></table></div>
    </section>`;
}

/* ---------- Storage: giả định chuyển policy ra NAS (GET backup/offload, mọi số do backend tính) ---------- */
const bkTb = (v, d = 1) => (v === null || v === undefined) ? '—' : `${bkNum(v, d)} TB`;
const bkRange = (lo, hi, d = 1) => (lo === null || lo === undefined) ? '—' : (lo === hi ? bkTb(lo, d) : `${bkNum(lo, d)}–${bkNum(hi, d)} TB`);
const bkRatio = (lo, hi) => (lo === null || lo === undefined) ? '—' : `${lo === hi ? bkNum(lo, 1) : `${bkNum(lo, 1)}–${bkNum(hi, 1)}`}:1`;
const bkPctRange = (lo, hi) => (lo === null || lo === undefined) ? '—' : (lo === hi ? bkPct(lo) : `${bkNum(lo, 1)}–${bkNum(hi, 1)}\u00a0%`);
const bkTwo = (a, b) => `${a}<span class="muted-sub">${b}</span>`;

const bkOffNum = (v) => v === '' || v === null || v === undefined ? '' : String(v).replace(',', '.');
/* Query of the scenario typed in the form (blank = not sent): shared by the page and the PDF / Excel exports. */
function bkOffQuery(o) {
  const q = { pool: o.pools, nasTB: bkOffNum(o.nasTB), nasRatio: bkOffNum(o.ratio), start: o.start, growthPct: bkOffNum(o.growth) };
  return Object.fromEntries(Object.entries(q).filter(([, v]) => (Array.isArray(v) ? v.length : v !== '' && v !== null)));
}
/* PDF / Excel of the backup report; `extra` is the what-if scenario (bkOffQuery), `policies` the policies it moves. */
function bkExport(fmt, { view = 'executive', policies = [], extra = {} } = {}) {
  const st = bkState(), query = { server: st.server || 'all', days: st.days || 7, ...extra, policy: policies };
  if (fmt === 'xlsx') return api.backup.reportXlsx.download({ query }, 'ICO_Thong_ke_backup.xlsx');
  Object.assign(query, { appendix: uiPref('bk.appendix', true) ? 'true' : 'false', view, ...(typeof reportAiOn === 'function' && reportAiOn() ? { ai: '1' } : {}) });
  return api.backup.reportPdf.download({ query }, `ICO_Bao_cao_backup_${view === 'technical' ? 'ky_thuat' : 'dieu_hanh'}.pdf`);
}
function bkImportSchedules(file) {
  const fd = new FormData(); fd.append('file', file);
  return api.backup.importSchedules({ body: fd });
}
function bkOffReadForm() {
  const o = bkState().off, v = (id) => ($(id) || {}).value;
  o.sel = uiMultiValues('bkOffPol'); o.pools = uiMultiValues('bkOffPool');
  o.nasTB = v('#bkOffNas') ?? o.nasTB; o.ratio = v('#bkOffRatio') ?? o.ratio; o.start = v('#bkOffStart') ?? o.start; o.growth = v('#bkOffGrowth') ?? o.growth;
}

/* The scenario in the URL, so a reload or a pasted link keeps what was typed. */
const BK_OFF_URL = [['pol', 'sel', []], ['pool', 'pools', []], ['nas', 'nasTB', ''], ['ratio', 'ratio', '1'], ['start', 'start', ''], ['growth', 'growth', '']];
function bkOffSyncUrl() {
  const o = bkState().off;
  uiSetHashParams(Object.fromEntries(BK_OFF_URL.map(([k, f, d]) => [k, Array.isArray(d) ? o[f].join(',') : o[f] === d ? '' : o[f]])));
  bkState().lastQuery = uiPageHash();
}

async function bkOffLoad() {
  const st = bkState(), o = st.off;
  if (o.server !== st.server) { Object.assign(o, { server: st.server, sel: [], pools: [], data: null }); }
  const seq = ++o.seq, sig = bkOffSig(o);
  try {
    const d = await api.backup.offload({ query: { server: st.server || 'all', ...bkOffQuery(o), policy: o.sel } });
    if (seq !== o.seq) return;
    o.data = d; o.error = null; o.computed = sig;
  } catch (err) {
    if (seq !== o.seq) return;
    if (o.data && $('#bkOffForm')) { uiSetStatus('#bkOffMsg', `Không tính được: ${err.message}`, 'error'); bkOffStaleSync(); return; }      // keep what was typed
    o.error = err.message;
  }
  const el = $('#bkOffload');
  if (!el) return;
  const onRun = document.activeElement && document.activeElement.matches('[data-bk-off-run]');
  el.innerHTML = bkOffHtml(); refreshIcons();
  bkOffStaleSync();
  if (onRun) $('[data-bk-off-run]')?.focus();
}

/* "Tính": every wrong box marked at once (policy included), then ask the server. */
function bkOffRun() {
  bkOffReadForm();
  const o = bkState().off, form = $('#bkOffForm'), pol = $('#bkOffPol summary'), noPol = !o.sel.length;
  $('#bkOffPolErr').hidden = !noPol;
  if (noPol) { pol.setAttribute('aria-invalid', 'true'); pol.setAttribute('aria-labelledby', 'bkOffPolLbl'); }
  else { pol.removeAttribute('aria-invalid'); pol.removeAttribute('aria-labelledby'); }
  // say what is expected, not just "Tối thiểu 0"
  form.querySelectorAll('input[type="number"]').forEach(i => {
    i.setCustomValidity('');
    if (i.validity.rangeUnderflow || i.validity.rangeOverflow) i.setCustomValidity(`Nhập số ${i.max ? `từ ${uiNumber(i.min)} đến ${uiNumber(i.max)}` : `từ ${uiNumber(i.min)} trở lên`}, hoặc để trống.`);
    i.addEventListener('input', () => i.setCustomValidity(''), { once: true });
  });
  const ok = uiFormValid(form);
  if (noPol && !form.querySelector('input[aria-invalid="true"]')) pol.focus();
  if (!ok || noPol) return;
  uiSetStatus('#bkOffMsg', '');
  bkOffLoad();
}

function bkOffForm(d) {
  const o = bkState().off;
  const today = uiTodayVn(), maxStart = new Date(Date.parse(`${today}T00:00:00Z`) + 365 * 864e5).toISOString().slice(0, 10);
  const polOpts = (d ? d.policies.slice().sort((a, b) => !!a.noCatalog - !!b.noCatalog) : []).map(p => ({ value: p.key, label: p.noCatalog ? `${p.name} (chưa có dữ liệu catalog)` : p.name, count: p.logicTB }));
  const poolOpts = (d ? d.pools : []).map(p => ({ value: `${p.nbuKey}|${p.name}`, label: p.name, count: p.asIs.logicTB }));
  const num = (id, label, val, attrs, help) => `<label class="field" for="${id}"><span>${label}</span><input id="${id}" type="number" inputmode="decimal" step="any" value="${esc(val)}" ${attrs}>
    <span class="muted-sub field-help">${help}</span></label>`;
  return `<form id="bkOffForm" novalidate><div class="bk-off-form form-grid-aligned">
    <div class="field bk-off-req"><span id="bkOffPolLbl">Policy chuyển ra NAS</span>${uiMultiSelect('bkOffPol', 'Policy', polOpts, o.sel, false, 'Chưa chọn')}<span class="muted-sub field-help">Số cạnh tên: TB trước dedup còn hạn.<span class="field-error" id="bkOffPolErr" role="alert" hidden>Chọn ít nhất một policy.</span></span></div>
    <div class="field"><span id="bkOffPoolLbl">Disk pool chuyển đi</span>${uiMultiSelect('bkOffPool', 'Disk pool', poolOpts, o.pools, false, 'Tự động theo policy')}<span class="muted-sub field-help">Chỉ trừ dữ liệu ở pool được chọn.</span></div>
    ${num('bkOffNas', 'Dung lượng NAS dự kiến (TB)', o.nasTB, 'min="0" placeholder="Không nhập"', 'Để trống thì chỉ tính NAS cần.')}
    ${num('bkOffRatio', 'Tỷ lệ dedup NAS', o.ratio, 'min="1" max="20"', '4 nghĩa là 4:1; 1 = không dedup.')}
    <label class="field" for="bkOffStart"><span>Ngày bắt đầu chuyển</span><input id="bkOffStart" data-date value="${esc(o.start)}" min="${today}" max="${maxStart}"><span class="muted-sub field-help">Trống = hôm nay.</span></label>
    ${num('bkOffGrowth', 'Tăng trưởng dữ liệu (%/năm)', o.growth, 'min="-50" max="200" placeholder="Theo xu hướng"', 'Để trống thì theo xu hướng của kho.')}
  </div>
  <div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="submit" data-bk-off-run><i data-lucide="calculator"></i>Tính</button>
    <button class="btn btn-secondary btn-sm" type="button" data-bk-off-export="pdf"${d && d.total ? '' : ' disabled title="Tính trước rồi mới xuất được"'}><i data-lucide="file-text"></i>Xuất PDF kỹ thuật</button>
    <button class="btn btn-secondary btn-sm" type="button" data-bk-off-export="xlsx"${d && d.total ? '' : ' disabled title="Tính trước rồi mới xuất được"'}><i data-lucide="sheet"></i>Xuất Excel</button>
    <span class="src-result" id="bkOffMsg" role="alert"></span></div></form>`;
}

/* The inputs a result was computed from: when the form differs, the result on screen is stale. */
const bkOffSig = (o) => JSON.stringify([o.sel, bkOffQuery(o)]);
function bkOffStaleSync() {
  const o = bkState().off, box = $('#bkOffResult');
  if (!box) return;
  const stale = !!(o.data && o.data.total) && o.computed !== bkOffSig(o);
  box.classList.toggle('is-stale', stale);
  $('#bkOffVerdict').style.opacity = stale ? '.6' : '';
  $('#bkOffStale').classList.toggle('hidden', !stale);
  // exports only what is on screen: nothing calculated, or inputs changed since = no file
  $$('[data-bk-off-export]').forEach(b => { b.disabled = stale || !(o.data && o.data.total); b.title = b.disabled ? 'Bấm Tính để xuất đúng giả định đang nhập' : ''; });
}

/* Why the policy list is empty or weak: said in numbers of the catalog instead of a bare "Không có lựa chọn". */
function bkOffCatalogNote(d) {
  const c = d.catalog, why = [];
  if (!c.images) why.push('Catalog có 0 bản backup còn hạn — kiểm tra quyền đọc catalog của tài khoản NetBackup.');
  else if (!c.live) why.push(`Catalog có ${bkNum(c.images, 0)} bản backup nhưng không bản nào còn hạn.`);
  else {
    if (!c.unitsKnown) why.push('NetBackup không trả storage unit của bản sao → không gắn được disk pool.');
    else if (!c.poolsKnown) why.push('Chưa biết storage unit nào thuộc disk pool nào → không gắn được disk pool.');
    else if (!c.livePooled) why.push('Không bản backup còn hạn nào nằm trên disk pool đã biết.');
    if ((c.unmappedUnits || []).length) why.push(`Storage unit chưa gắn được disk pool: ${c.unmappedUnits.map(u => `${u.unit} — ${bkNum(u.images, 0)} bản, ${bkNum(u.logicTB)} TB`).join('; ')}. Số liệu của các bản này không tính vào disk pool nào.`);
    if (c.unitsFromJobs) why.push(`NetBackup không trả storage unit của ${bkNum(c.unitsFromJobs, 0)} bản backup → lấy storage unit mà job backup của policy ghi vào (60 ngày gần nhất), không có thì lấy storage khai trong policy hoặc disk pool duy nhất của máy chủ — độ tin cậy thấp hơn.`);
  }
  if (!d.policies.length) why.push('Chưa đọc được policy nào từ NetBackup.');
  return why.length ? uiNote(`${why.join(' ')}${c.readAt ? ` Catalog đọc lúc ${uiDateTime(c.readAt, 'short')}.` : ''}`) : '';
}

function bkWhatif() { return `<div id="bkOffload">${bkOffHtml()}</div>`; }

function bkOffHtml() {
  const o = bkState().off, d = o.data;
  const page = (body, v) => `<div id="bkOffVerdict">${v || uiVerdict('info', 'Giả định', 'Chưa có kết quả: chọn policy rồi bấm Tính để biết NAS cần bao nhiêu và kho backup chính giảm bao nhiêu.', [], 'Kết luận giả định')}</div><section class="table-card">${body}</section>`;
  const head = `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Giả định chuyển policy ra NAS${uiInfo('Dedup: NetBackup chỉ lưu một lần các khối dữ liệu trùng nhau. "Trước dedup" là dung lượng logic của bản backup, "sau dedup" là chỗ thật chiếm trên đĩa.', 'Dedup')}</div>
    <p class="panel-sub">Ước tính từ các bản backup còn hạn trong catalog; chỉ tính toán, không lưu và không thay đổi gì trên NetBackup. Kho storage dùng chung nên số liệu không lọc theo owner.</p></div></div>
    <details class="chart-table"><summary>Cách làm</summary><ol class="muted-sub bk-howto"><li>Chọn policy muốn chuyển; disk pool để Tự động nếu không chắc.</li><li>Nhập dung lượng NAS để biết Đủ hay Thiếu (để trống thì chỉ tính NAS cần), tỷ lệ dedup 1 là không dedup.</li><li>Bấm Tính. Đổi bất kỳ ô nào thì kết quả mờ đi cho tới khi bấm Tính lại.</li></ol></details>`;
  const tool = bkOffForm(d);
  if (o.error) return page(head + tool + uiError(`Không tính được giả định: ${o.error}`));
  if (!d) return page(head + tool + uiNote('Đang tải…'));
  const cat = bkOffCatalogNote(d);
  if (!d.total) return page(head + tool + cat + uiNote('Chọn một hoặc nhiều policy để xem kho backup chính giảm bao nhiêu và NAS cần bao nhiêu.'));
  const warn = d.coverageWarn ? `<div class="insight-box"><strong>Số liệu chưa đủ tin cậy:</strong> catalog chỉ gắn được ${bkPct(d.coveragePct)} dung lượng backup còn hạn với disk pool (dưới ${bkNum(d.minCoveragePct, 0)}\u00a0%). Phần còn lại nằm trên tape, cloud hoặc storage unit chưa biết disk pool nên không được tính.</div>` : '';
  const row = (p) => `<td class="num">${bkTb(p.beforeTB)}</td><td class="num">${bkRange(p.afterLowTB, p.afterHighTB)}</td><td class="num">${bkPctRange(p.reductionPctLow, p.reductionPctHigh)}</td><td class="num">${bkRatio(p.dedupRatioLow, p.dedupRatioHigh)}</td>`;
  const chosen = d.policies.filter(p => p.selected);
  const pols = chosen.map(p => `<tr><td><b>${esc(p.name)}</b><span class="muted-sub">${esc(p.nbuKey)}</span></td>${row(p)}</tr>`).join('')
    + `<tr><td><b>Tổng</b>${chosen.some(p => p.noCatalog) ? '<span class="muted-sub">chưa gồm policy không có dữ liệu</span>' : ''}</td>${row(d.total)}</tr>`;
  const pools = d.pools.filter(p => p.selected).map(p => {
    const a = p.asIs, s = p.selected, t = p.toBe;
    const line = (label, before, after) => `<tr><th scope="row">${label}</th><td class="num wrap">${before}</td><td class="num wrap">${after}</td></tr>`;
    const dd = (v) => v === null || v === undefined ? '—' : (v > 365 ? '> 1 năm' : bkNum(v));
    const days = t.daysToFullLow === null || t.daysToFullLow === undefined ? '—' : (dd(t.daysToFullLow) === dd(t.daysToFullHigh) ? dd(t.daysToFullLow) : `${dd(t.daysToFullLow)} – ${dd(t.daysToFullHigh)}`);
    const full = t.fillLow ? (t.fillLow.daysToFull === t.fillHigh.daysToFull ? bkFillDays(t.fillLow, 'Full') : `${bkFillDays(t.fillLow, 'Full')} – ${bkFillDays(t.fillHigh, 'Full')}`) : '—';
    return `<div class="table-scroll table-scroll-flat"><table class="data-table bk-off-pool"><caption><b>${esc(p.name)}</b> <span class="muted-sub">${esc(p.nbuKey)} · ${esc(p.type || '—')}${p.dedup ? ' · có dedup' : ''} · chuyển ra NAS ${bkTb(s.logicTB)} trước dedup (${bkPct(s.logicSharePct)} pool), ${bkRange(s.physicalLowTB, s.physicalHighTB)} sau dedup, giảm ${bkPctRange(s.usedReductionPctLow, s.usedReductionPctHigh)} đang dùng</span></caption>
      <thead><tr><th>Chỉ tiêu</th><th class="num">Trước</th><th class="num">Sau khi chuyển</th></tr></thead><tbody>
      ${line('Mức', bkLevel(a.status, a.levelReason), bkLevel(t.status, t.levelReason))}
      ${line('Trước dedup', bkTb(a.logicTB), bkTb(t.logicTB))}
      ${line('Sau dedup (đang dùng)', bkTb(a.usedTB), bkRange(t.usedLowTB, t.usedHighTB))}
      ${line('% dùng', bkPct(a.usedPct), bkPctRange(t.usedPctLow, t.usedPctHigh))}
      ${line('Ngày tới ngưỡng dừng ghi', bkFillDays(a.fill), days)}
      ${line('Ngày tới đầy 100\u00a0%', `${bkFillDays(a.fill, 'Full')}${bkFillSource(a.fill) ? ' · theo catalog' : ''}`, full)}
      ${line('Tăng TB/ngày', bkNum(a.growthTBPerDay, 2), t.growthKnown ? bkNum(t.growthTBPerDay, 2) : 'chưa đủ lịch sử hoặc không tăng')}
      </tbody></table></div>`;
  }).join('');
  const rel = d.released.map(r => `<tr><td>${esc(r.label)}</td><td class="num">${bkTb(r.logicTB)}</td><td class="num">${bkRange(r.physicalLowTB, r.physicalHighTB)}</td></tr>`).join('');
  const n = d.nas;
  const t = d.total, wide = t.reductionPctLow !== t.reductionPctHigh;
  const gap = chosen.filter(p => p.noCatalog).map(p => p.name).join(', ');      // no backup in the catalog: the totals leave these out
  // Verdict first: what the NAS must hold, whether it does, and how much the main store drops — then the inputs and the tables.
  const verdict = uiVerdict(n.fits === undefined ? 'info' : !n.fits ? 'crit' : gap ? 'warn' : 'ok', 'Giả định',
    `NAS cần ${gap ? 'ít nhất ' : ''}${bkTb(n.needTB)} (gồm tăng trưởng 12 tháng${gap ? `, chưa gồm ${gap}` : ''})${n.fits === undefined ? '' : n.fits ? `; NAS ${bkTb(n.capacityTB)} đủ` : `; NAS ${bkTb(n.capacityTB)} thiếu ${bkTb(n.shortTB)}`}; kho backup chính giảm ${bkRange(t.afterLowTB, t.afterHighTB)}.`,
    [`Tỷ lệ dedup NAS ${bkNum(n.ratio, 1)}:1.`,
      ...(n.fits === undefined ? [] : [`Với dữ liệu hiện tại, NAS ${n.freeTB < 0 ? `thiếu ${bkTb(-n.freeTB)}` : `còn trống ${bkTb(n.freeTB)}`} (dùng ${bkPct(n.usedPct)}); NAS đầy 100\u00a0%: ${bkFillDays(n.fill, 'Full')}.`]),
      ...(n.fits === undefined ? [] : [`Sau 12 tháng, NAS ${n.capacityTB - n.needTB < 0 ? `thiếu ${bkTb(n.needTB - n.capacityTB)}` : `còn trống ${bkTb(n.capacityTB - n.needTB)}`}.`]),
      `Giảm${t.poolUsedTB ? ` ${bkPctRange(t.usedReductionPctLow, t.usedReductionPctHigh)} dung lượng đang dùng,` : ''} sau khi các bản của policy (${bkTb(t.beforeTB)} trước dedup) hết hạn.`,
      ...(wide ? ['Cận dưới theo tỷ lệ dedup trung bình của pool, cận trên theo tỷ lệ dedup NAS đã nhập.'] : [])], 'Kết luận giả định');
  const empty = gap ? uiNote(`Chưa có bản backup nào của ${gap} trong catalog nên không tính được dung lượng của policy đó.`) : '';
  return page(head + tool + cat + empty + `<p class="bk-stale-note hidden" id="bkOffStale" role="status">${uiPill('warn', UI_LEVELS.warn[1])} Giả định đã đổi, bấm Tính lại.</p><div id="bkOffResult">` + warn + `
    <div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Policy chọn</th><th class="num">Trước dedup</th><th class="num">Sau dedup (ước tính)</th><th class="num">Tiết kiệm nhờ dedup</th><th class="num">Tỷ lệ dedup</th></tr></thead><tbody>${bkCells(pols, ['', 'Trước dedup', 'Sau dedup', 'Tiết kiệm nhờ dedup', 'Tỷ lệ dedup'])}</tbody></table></div>
    ${pools || uiNote('Các policy chọn không có backup nào trên disk pool đã chọn.')}
    <p class="panel-sub">Chỉ backup mới ghi sang NAS từ ngày bắt đầu; dung lượng cũ chỉ trả lại khi bản backup hết hạn (bản sao không có ngày hết hạn không bao giờ được trả). “Sau khi chuyển” là mức sau khi mọi bản của policy đã hết hạn.</p>
    <div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Dung lượng trả lại kho chính theo thời gian</th><th class="num">Trước dedup</th><th class="num">Sau dedup</th></tr></thead><tbody>${bkCells(`${rel}
      <tr><td>Không bao giờ hết hạn</td><td class="num">${bkTb(d.neverLogicTB)}</td><td class="num">—</td></tr>`, ['', 'Trước dedup', 'Sau dedup'])}</tbody></table></div>
    <p class="panel-sub">Chi tiết NAS: ${bkTb(n.beforeTB)} trước dedup (${bkRange(n.afterLowTB, n.afterHighTB)} nếu NAS dedup như kho chính) = ${bkTb(n.logicNowTB)} đang có + ${bkTb(n.growth12mLogicTB)} tăng thêm trước dedup, tăng ${bkNum(n.growthTBPerDay, 2)} TB/ngày. Bằng ${bkPctRange(n.pctOfPoolsLow, n.pctOfPoolsHigh)} tổng dung lượng ${bkTb(n.poolsTotalTB, 0)} của các disk pool liên quan.</p></div>`, verdict);
}

const BK_TH_GROUPS = [
  ['Tỷ lệ thành công & job', ['success_target_pct', 'success_crit_pct', 'consecutive_fail', 'long_running_hours', 'queued_hours']],
  ['RPO & độ phủ', ['rpo_hours', 'rpo_crit_hours', 'rpo_by_criticality', 'coverage_days', 'coverage_exclude']],
  ['Disk pool', ['storage_warn_pct', 'storage_crit_pct', 'storage_days_warn']],
  ['Lịch & cửa sổ đêm', ['schedule_mode', 'fixed_window_start', 'fixed_window_end', 'schedule_grace_minutes', 'backup_day_cutoff_hour', 'window_end_hour']],
];
/* Low must not exceed high (same pairs as the server). */
const BK_TH_ORDER = [['success_crit_pct', 'success_target_pct'], ['rpo_hours', 'rpo_crit_hours'], ['storage_warn_pct', 'storage_crit_pct']];
const BK_SCHEDULE_MODE = { netbackup: 'Lịch của policy NetBackup', fixed: 'Khung cố định' };

function bkThField(t, m, lock) {
  const v = t.values[m.key], d = t.defaults[m.key], id = `bkTh_${m.key}`;
  const attrs = `id="${id}" data-bk-th="${m.key}" data-field="${m.key}" aria-describedby="bkThH_${m.key}" ${lock}`;
  let input;
  if (m.key === 'schedule_mode') input = `<select ${attrs}>${Object.entries(BK_SCHEDULE_MODE).map(([k, l]) => uiOption(k, l, v)).join('')}</select>`;
  else if (m.key.startsWith('fixed_window')) input = `<input ${attrs} ${UI_TIME_ATTRS} required value="${esc(v)}"/>`;
  else if (typeof d === 'string') input = `<input ${attrs} type="text" maxlength="255" value="${esc(v)}"/>`;
  else input = `<input ${attrs} type="number" required min="${m.min}" max="${m.max}" step="${Number.isInteger(d) && !/_(pct|hours)$/.test(m.key) ? 1 : 'any'}" value="${esc(String(v))}"/>`;
  if (m.key === 'rpo_by_criticality') return bkRpoField(m, v, d, lock);
  return `<div class="field"><label for="${id}">${esc(m.label)}${m.unit ? ` (${esc(m.unit)})` : ''}</label>${input}
    <span class="muted-sub field-help" id="bkThH_${m.key}">${m.hint ? `${esc(m.hint)} ` : ''}Mặc định: ${esc(m.key === 'schedule_mode' ? BK_SCHEDULE_MODE[d] : String(d))}</span></div>`;
}

/* Four numbers instead of one "24,24,48,168" string; the API still gets the string (bkThSave joins them). */
function bkRpoField(m, v, d, lock) {
  const inputs = String(v).split(',').map((x, i) => `<label class="field"><span>Mức ${i + 1}</span><input id="bkThRpo${i + 1}" type="number" required min="1" max="2160" step="any" data-bk-th="${m.key}"${i ? '' : ` data-field="${m.key}"`} aria-describedby="bkThH_${m.key}" value="${esc(x.trim())}" ${lock}/></label>`).join('');
  return `<div class="field bk-rpo" role="group" aria-labelledby="bkThRpoT"><span class="bk-rpo-title" id="bkThRpoT">${esc(m.label)} (${esc(m.unit)})</span><div class="bk-rpo-grid">${inputs}</div>
    <span class="muted-sub field-help" id="bkThH_${m.key}">Mức 1 là hệ thống quan trọng nhất; VM chưa thuộc hệ thống dùng RPO mục tiêu. Mặc định: ${esc(String(d).split(',').join(' · '))}</span></div>`;
}

function bkThForm(t, lock) {
  const by = Object.fromEntries(t.meta.map(m => [m.key, m]));
  const rest = t.meta.map(m => m.key).filter(k => !BK_TH_GROUPS.some(([, keys]) => keys.includes(k)));
  return BK_TH_GROUPS.concat(rest.length ? [['Khác', rest]] : []).map(([title, keys]) => `<h3 class="sp-h">${title}</h3>
    <div class="bk-th-grid form-grid-aligned">${keys.filter(k => by[k]).map(k => bkThField(t, by[k], lock)).join('')}</div>`).join('');
}

/* Save / restore defaults of the shared thresholds: checked, confirmed, then drawn from what the server stored. */
async function bkThSave(reset) {
  const st = bkState(), panel = $('#bkThPanel');
  const boxes = [...panel.querySelectorAll('[data-bk-th]')], old = { ...st.thresholds.values }, payload = {};
  if (!reset) {
    const clear = () => boxes.forEach(b => b.setCustomValidity(''));
    clear();
    BK_TH_ORDER.forEach(([low, high]) => {
      const a = $(`#bkTh_${low}`), z = $(`#bkTh_${high}`);
      if (a.value === '' || z.value === '' || Number(a.value) <= Number(z.value)) return;
      const [bad, other, sign] = a.value !== a.defaultValue && z.value === z.defaultValue ? [a, z, '≤'] : [z, a, '≥'];     // blame the box just edited
      bad.setCustomValidity(`Phải ${sign} “${uiFieldName(other)}” (${other.value}).`);
    });
    panel.addEventListener('input', clear, { once: true });
    if (!uiFormValid(panel)) return;
  }
  boxes.forEach(b => {
    const key = b.dataset.bkTh, def = st.thresholds.defaults[key];
    const v = reset ? def : key === 'rpo_by_criticality' ? boxes.filter(x => x.dataset.bkTh === key).map(x => Number(x.value)).join(',')
      : typeof def === 'string' ? b.value.trim() : Number(b.value);
    if (String(v) !== String(old[key])) payload[key] = v;
  });
  const keys = Object.keys(payload);
  if (!keys.length) {
    if (reset) { renderBackupBody(); $('#bkThReset')?.focus(); }      // drop what was typed: the boxes show the stored defaults
    uiSetStatus('#bkThMsg', reset ? 'Đang dùng đúng mặc định.' : 'Không có thay đổi để lưu.', '');
    return;
  }
  const label = (k) => st.thresholds.meta.find(m => m.key === k).label;
  const list = keys.map(k => `${label(k)} ${old[k]} → ${payload[k]}`).join('; ');
  if (!await uiConfirm(`${reset ? 'Đưa về mặc định' : 'Đổi ngưỡng'} cho mọi người dùng: ${list}. Trang Backup và báo cáo sẽ dùng ngưỡng mới.`,
    { danger: false, okLabel: reset ? 'Về mặc định' : 'Lưu ngưỡng' })) return;
  const btn = $(reset ? '#bkThReset' : '#bkThSave');
  btn.disabled = true;
  const put = async (body) => {
    st.thresholds = await api.backup.putThresholds({ body });
    await bkLoad(true);
    renderBackupBody();
  };
  try {
    await put(payload);
    uiSetStatus('#bkThMsg', `Đã lưu ${keys.length} ngưỡng.`, 'ok');
    $(reset ? '#bkThReset' : '#bkThSave')?.focus();
    if (reset) uiToast('Đã đưa ngưỡng backup về mặc định', { undo: async () => {
      try {
        await put(Object.fromEntries(keys.map(k => [k, old[k]])));
        uiSetStatus('#bkThMsg', 'Đã khôi phục ngưỡng cũ.', 'ok');
      } catch (err) {      // stored before the limits existed
        uiSetStatus('#bkThMsg', `Không khôi phục được ngưỡng cũ: ${err.message}`, 'error');
        throw new Error('Không hoàn tác được.');
      }
    } });
  } catch (err) {
    if (!uiFieldError(panel, err)) uiSetStatus('#bkThMsg', `Không lưu được: ${err.message}`, 'error');
  } finally { btn.disabled = false; }
}

function bkConfig() {
  const st = bkState();
  const servers = (st.servers || []).map(s => `<tr><td><b>${esc(s.name)}</b><span class="muted-sub">${esc(s.key)}</span></td><td>${esc(s.host)}:${s.port}</td>
    <td>${s.demo ? bkPill('na', 'Demo') : (s.auth === 'apikey' ? 'API key' : s.auth === 'login' ? 'Tài khoản (login)' : bkPill('crit', 'Thiếu thông tin'))}</td><td>${esc(s.apiVersion)}</td>
    <td>${s.lastSyncAt ? bkDate(s.lastSyncAt) : '—'}</td>
    <td class="wrap">${s.lastStatus === 'error' ? bkPill('crit', 'Lỗi') + `<span class="muted-sub bk-wrap">${esc(s.lastError)}</span>` : s.lastStatus === 'ok' ? bkPill('ok', 'OK') + (s.warning ? `<span class="muted-sub bk-wrap">${esc(s.warning)}</span>` : '') : bkPill('na', 'Chưa đồng bộ')}</td>
    <td><button class="btn btn-secondary btn-sm" type="button" data-bk-sync="${esc(s.key)}">Đồng bộ</button></td></tr>`).join('');
  const t = st.thresholds;
  const admin = uiCanEdit('backup');
  const lock = admin ? '' : 'disabled';
  const form = t ? bkThForm(t, lock) : uiNote('Đang tải…');
  return `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Máy chủ backup</div><p class="panel-sub">Thêm / sửa máy chủ, thông tin đăng nhập và API key ở <a href="#/settings/sources" data-nav-link="set-sources">Cài đặt → Nguồn dữ liệu</a>${uiInfo('Khai báo bằng biến môi trường NETBACKUP_i_* (API key: NETBACKUP_i_API_KEY) vẫn được hỗ trợ.', 'Biến môi trường')}. Tự động đồng bộ cùng chu kỳ vCenter.</p></div></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Server</th><th>Địa chỉ</th><th>Xác thực</th><th>API</th><th>Đồng bộ gần nhất</th><th>Trạng thái</th><th></th></tr></thead>
      <tbody>${servers || uiEmptyRow(7, 'Chưa có máy chủ backup. Thêm ở Cài đặt → Nguồn dữ liệu (bật DEMO để chạy thử).')}</tbody></table></div>
      <div class="insight-box"><strong>Tài khoản chỉ đọc:</strong> tạo user dịch vụ trên NetBackup (ví dụ <code>svc_nbu_ro</code>), gán RBAC role tuỳ chỉnh chỉ có quyền <b>View</b> cho Jobs, Policies (NetBackup policies), Storage (disk pools / storage units) — không cấp quyền thao tác. Ưu tiên cấp <b>API key</b> cho user này (NetBackup 9.x trở lên); app chỉ gọi các API GET. Chi tiết ở nút Hướng dẫn trên thanh trên.</div>
    </section>
    <section class="table-card" id="bkThPanel" data-guard>
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Ngưỡng giám sát backup</div><p class="panel-sub">Áp dụng cho trang Backup, báo cáo PDF và Excel. Lưu trên server, dùng chung cho mọi người dùng.</p></div></div>
      ${form}
      ${admin ? `<div class="sp-inline set-save"><span class="src-spacer"></span><span class="src-result" id="bkThMsg" role="status"></span>
        <button class="btn btn-ghost btn-sm" type="button" id="bkThReset" data-bk-action="th-reset">Về mặc định</button>
        <button class="btn btn-primary btn-sm" type="button" id="bkThSave" data-bk-action="th-save">Lưu ngưỡng</button></div>` : `<p class="muted-sub">${ADMIN_ONLY_NOTE}</p>`}
    </section>`;
}

function renderBackupBody() {
  const st = bkState();
  const body = $('#bkBody');
  if (!body) return;
  bkDestroyCharts();
  const loadErr = st.serversError ? `Không tải được danh sách máy chủ backup: ${st.serversError}` : st.error && st.sub !== 'config' && !(st.summary && st.lastKey === `${st.server}|${st.days}`) ? `Không tải được dữ liệu backup: ${st.error}` : '';
  if (loadErr && st.sub !== 'appliance') { body.innerHTML = `<section class="table-card">${uiError(loadErr, 'data-bk-retry')}</section>`; return; }
  if (st.sub === 'config') { body.innerHTML = bkConfig(); refreshIcons(); return; }
  if (st.sub === 'diagnose') {
    body.innerHTML = (st.servers || []).length ? bkDiagnose() : uiEmpty('Chưa có máy chủ backup.');
    refreshIcons(); aiGate(body);
    return;
  }
  if (st.sub === 'appliance') { body.innerHTML = bkApplianceHtml(); refreshIcons(); return; }
  if (st.loading && !st.summary) { body.innerHTML = uiNote('Đang tải dữ liệu backup…'); return; }
  const s = st.summary;
  if (!s) { body.innerHTML = uiNote('Đang tải dữ liệu backup…'); return; }
  if (!(st.servers || []).length) {
    body.innerHTML = `<section class="table-card"><div class="empty-state">Chưa có máy chủ backup. Thêm máy chủ ở <a href="#/settings/sources" data-nav-link="set-sources">Cài đặt → Nguồn dữ liệu</a> (bật DEMO để chạy thử).</div></section>`;
    return;
  }
  const html = { overview: bkOverview, clients: bkClients, coverage: bkCoverage, storage: bkStorage, whatif: bkWhatif, schedule: bkSchedule, size: bkSizePage }[st.sub];
  const keep = uiSheetKeep(body);      // a re-render (bkInvalidate) must not orphan the sheet's history entry
  body.innerHTML = st.sub === 'jobs' ? bkJobsVerdict(s) + bkJobs() : html(s);
  if (st.error) body.insertAdjacentHTML('afterbegin', `<div class="cap-scope-note">${uiNote(`Không tải lại được: ${st.error}. Đang hiện số liệu lúc ${uiDateTime(new Date(st.okAt).toISOString(), 'short')}.`, 'warn')}<button class="btn btn-secondary btn-sm" type="button" data-bk-retry>Thử lại</button></div>`);
  keep();
  const split = st.deepSel && body.querySelector('.hm-split');
  if (split) { st.deepSel = false; if (uiSheetMode()) uiSheet(split, true); }
  bkSyncUrl(st);
  body.querySelectorAll('input[data-tri="some"]').forEach(i => { i.indeterminate = true; });
  refreshIcons();
  if (st.sub === 'overview') { bkChartFail(s); bkChartDaily(s); if (typeof aiGate === 'function') aiGate(body); if (typeof homeVerdictInbox === 'function') homeVerdictInbox(body); }
  if (st.sub === 'clients') uiPhoneRows($('#bkClientList'));
  body.querySelectorAll('table.table-stack-inline[data-ph]').forEach(t => uiPhoneRows(t, Number(t.dataset.ph)));
  if (st.sub === 'coverage') { bindSortableHeaders('bkCovTable', 'bkCov', renderBackupBody); highlightSortHeaders('bkCovTable', 'bkCov'); }
  if (st.sub === 'storage') bkChartStorage(s);
  if (st.sub === 'whatif') bkOffLoad();
  if (st.sub === 'size') bkSizeBind(s);
  if (st.sub === 'jobs' && !st.jobs) bkLoadJobs();
  else if (st.sub === 'jobs') bkBindJobSort();
  if (st.sub === 'storage') bkBindStorageSort();
}

/* A night with no finished job says so under its date: still running (the last one) or no data. */
const bkNightLabels = (daily) => daily.map((d, i) => (bkNightJobs(d) ? bkNightSpan(d.date) : [bkNightSpan(d.date), i === daily.length - 1 ? 'đang chạy' : 'không có job']));
function bkChartFail(s) {
  const el = $('#bkChartFail'); if (!el) return;
  const v = bkFailView(s.daily, s.failureGroups || [], bkNightSpan), dense = s.daily.length > 14, max = Math.max(...v.totals);
  bkState().charts.fail = uiChart(el, () => {
    const c = chartPalette();
    return {
      type: 'bar', plugins: [uiBarLabels(v.totals.map(n => (n && (!dense || n === max) ? uiNumber(n) : '')), c.text)],
      data: { labels: bkNightLabels(s.daily), datasets: v.series.map((x, i) => { const color = x.other ? c.other : c.series[i];
        return { label: x.label, data: x.data, backgroundColor: color, borderColor: c.bg, borderWidth: { top: 1 }, maxBarThickness: 48, stack: 'f' }; }) },
      options: { responsive: true, maintainAspectRatio: false, animation: false, layout: { padding: { top: 18 } }, interaction: { mode: 'index', intersect: false },
        plugins: { legend: { position: 'bottom', labels: { color: c.text, boxWidth: 10 } },
          tooltip: { callbacks: { footer: (t) => { const d = s.daily[t[0].dataIndex]; return `${uiNumber(d.failed)} lỗi / ${uiNumber(bkNightJobs(d))} job · ${uiNumber(d.partial)} thành công một phần`; } } } },
        scales: { x: { stacked: true, ticks: { color: c.axis }, grid: { display: false } },
          y: { stacked: true, beginAtZero: true, ticks: { color: c.axis, precision: 0, maxTicksLimit: 6 }, grid: { color: c.grid } } } },
    };
  });
}

function bkChartDaily(s) {
  const el = $('#bkChartDaily'); if (!el) return;
  const fold = el.closest('details');
  if (fold && !fold.open) { fold.addEventListener('toggle', () => bkChartDaily(s), { once: true }); return; }
  const c = chartPalette();
  // the last night is still running when nothing finished in it yet: say so instead of an empty column
  const idle = (d, i) => i === s.daily.length - 1 && !bkNightJobs(d);
  const labels = bkNightLabels(s.daily);
  // Outcomes ARE statuses, so status colors are right here; TB moves to its own chart below the same x axis
  // (MASTER.md §8: one y axis per chart — the old version had job count and TB on two axes).
  bkState().charts.daily = uiChart(el, {
    type: 'bar',
    data: { labels, datasets: [
      { label: 'Thành công', data: s.daily.map(d => d.success), backgroundColor: c.ok, stack: 'j' },
      { label: 'Một phần', data: s.daily.map(d => d.partial), backgroundColor: c.warn, stack: 'j' },
      { label: 'Lỗi', data: s.daily.map(d => d.failed), backgroundColor: c.crit, stack: 'j' },
    ] },
    options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { labels: { color: c.text, boxWidth: 10 } } },
      scales: { x: { stacked: true, ticks: { color: c.axis }, grid: { display: false } },
        y: { stacked: true, beginAtZero: true, ticks: { color: c.axis }, grid: { color: c.grid }, title: { display: true, text: 'Số job', color: c.axis } } } },
  });
  const tb = $('#bkChartDailyTb'); if (!tb) return;
  bkState().charts.dailyTb = uiChart(tb, {
    type: 'line',
    data: { labels, datasets: [{ label: 'Dữ liệu đã backup (TB)', data: s.daily.map((d, i) => idle(d, i) ? null : d.tb), borderColor: c.series[0], backgroundColor: c.series[0], pointRadius: 2, borderWidth: 2, tension: .25 }] },
    options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { display: false }, title: { display: true, text: 'Dữ liệu đã backup (TB)', color: c.axis, align: 'start', font: { weight: 500 } } },
      scales: { x: { ticks: { color: c.axis }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: c.axis, maxTicksLimit: 4 }, grid: { color: c.grid } } } },
  });
}

/* One dotted line per stop-write mark: the pool's own colour, muted when several pools share the mark. */
function bkStopLines(s, tr, colors, c) {
  const marks = new Map();
  tr.series.forEach((x, i) => {
    const p = (s.storage || []).find(q => q.name === x.name);
    if (p && p.highWaterPct != null) marks.set(p.highWaterPct, [...(marks.get(p.highWaterPct) || []), i]);
  });
  return [...marks].map(([pct, idx]) => ({ label: `Dừng ghi ${bkNum(pct)}\u00a0% (${idx.map(i => tr.series[i].name).join(', ')})`, data: tr.dates.map(() => pct),
    borderColor: idx.length === 1 ? colors[idx[0] % colors.length] : c.muted, borderDash: [2, 3], pointRadius: 0, borderWidth: 1.5 }));
}

function bkChartStorage(s) {
  const el = $('#bkChartStorage'); const tr = s.storageTrend;
  if (!el || !tr || tr.dates.length < 2) return;
  const c = chartPalette();
  const colors = c.series;   /* validated HSC series; never status colors for pools; the limit line is ink */
  bkState().charts.storage = uiChart(el, {
    type: 'line',
    data: { labels: tr.dates.map(d => `${d.slice(8, 10)}/${d.slice(5, 7)}`), datasets: tr.series.map((x, i) => ({ label: x.name, data: x.values, borderColor: colors[i % colors.length], backgroundColor: colors[i % colors.length], pointRadius: 0, tension: .2, spanGaps: true }))
      .concat([{ label: `VƯỢT NGƯỠNG ${s.thresholds.storage_crit_pct}\u00a0%`, data: tr.dates.map(() => s.thresholds.storage_crit_pct), borderColor: c.text, borderDash: [5, 4], pointRadius: 0, borderWidth: 1.5 }],
        bkStopLines(s, tr, colors, c)) },
    options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { labels: { color: c.muted, boxWidth: 10 } }, title: { display: true, text: 'Mức dùng disk pool 30 ngày (%)', color: c.muted } },
      scales: { x: { ticks: { color: c.muted, maxTicksLimit: 10 }, grid: { display: false } }, y: { min: 0, max: 100, ticks: { color: c.muted }, grid: { color: c.divider } } } },
  });
}

function bindBackupBody() {
  const body = $('#bkBody');
  if (!body || body.dataset.bound) return;
  body.dataset.bound = '1';
  const st = bkState();
  let qTimer = null;
  body.addEventListener('submit', e => { if (e.target.id === 'bkOffForm') { e.preventDefault(); bkOffRun(); } });
  const offEdit = (e) => {
    if (!e.target.closest?.('#bkOffForm')) return;
    bkOffReadForm();
    bkOffSyncUrl();
    if (bkState().off.sel.length) { $('#bkOffPolErr').hidden = true; $('#bkOffPol summary').removeAttribute('aria-invalid'); }
    bkOffStaleSync();
  };
  body.addEventListener('input', offEdit);
  body.addEventListener('change', offEdit);
  body.addEventListener('input', e => {
    if (e.target.matches('[data-sc-q]') && st.scopeEdit) {
      st.scopeEdit.q = e.target.value;
      clearTimeout(qTimer);
      qTimer = setTimeout(bkScopeRerender, 200);
      return;
    }
    const k = e.target.dataset.bkFilter;
    if (k === 'jobQ') { st.jobFilter.q = e.target.value; clearTimeout(qTimer); qTimer = setTimeout(bkLoadJobs, 350); return; }
    if (!k || !['clientQ', 'covQ'].includes(k)) return;
    if (k === 'clientQ') st.clientFilter.q = e.target.value; else st.covFilter.q = e.target.value;
    clearTimeout(qTimer);
    qTimer = setTimeout(() => {
      const pos = e.target.selectionStart;
      renderBackupBody();
      const inp = body.querySelector(`[data-bk-filter="${k}"]`);
      if (inp) { inp.focus(); try { inp.setSelectionRange(pos, pos); } catch { /* ignore */ } }
    }, 250);
  });
  body.addEventListener('change', async e => {
    const t = e.target;
    if (t.dataset.sched !== undefined && st.sched) {
      const r = st.sched.rules[Number(t.dataset.sched)];
      const f = t.dataset.field;
      st.schedDirty = true;
      if (f === 'fullDays' || f === 'incrDays') {
        const k = Number(t.dataset.day);
        r[f] = t.checked ? [...new Set([...r[f], k])].sort() : r[f].filter(x => x !== k);
        if (t.checked) { const other = f === 'fullDays' ? 'incrDays' : 'fullDays'; r[other] = r[other].filter(x => x !== k); renderBackupBody(); }
      } else if (f === 'enabled') r.enabled = t.checked;
      else if (f === 'retentionDays') r.retentionDays = t.value === '' ? '' : Number(t.value);
      else r[f] = t.value;
      return;
    }
    if (t.dataset.bkAction === 'sched-import' && t.files && t.files[0]) {
      if (st.schedDirty && !await uiConfirm('Nhập Excel sẽ ghi đè các thay đổi chưa lưu. Tiếp tục?', { okLabel: 'Nhập và bỏ thay đổi' })) { t.value = ''; return; }
      try {
        st.sched = await bkImportSchedules(t.files[0]);      // the server saves what it read
        st.schedSaved = bkScheduleCollect(); st.schedDirty = false;
        st.schedMsg = `Đã nhập ${st.sched.imported.length} hệ thống: ${st.sched.imported.join(', ')}. Gán policy cho từng hệ thống rồi bấm Lưu lịch.`;
        await bkLoad(true);
      } catch (err) { st.schedMsg = `Nhập thất bại: ${err.message}`; }
      renderBackupBody();
      return;
    }
    if (st.scopeEdit && (t.matches('[data-sc-mode]') || t.matches('[data-sc-vc]') || t.matches('[data-sc-cl]') || t.matches('[data-sc-host]'))) {
      if (t.matches('[data-sc-mode]')) st.scopeEdit.mode = t.value;
      else if (t.dataset.scVc) bkScopeSetMany(bkScopeKeysOf(t.dataset.scVc), t.checked);
      else if (t.dataset.scCl) { const [vc, cl] = t.dataset.scCl.split(BK_SEP); bkScopeSetMany(bkScopeKeysOf(vc, cl), t.checked); }
      else bkScopeSetMany([t.dataset.scHost], t.checked);
      bkScopeRerender();
      return;
    }
    if (t.dataset.bkCovsel !== undefined || t.dataset.bkCovall !== undefined) {
      if (t.dataset.bkCovall !== undefined) bkCovListed(st.summary.coverage, st.covFilter).vms.forEach(v => st.covSel[t.checked ? 'add' : 'delete'](bkCovKey(v)));
      else st.covSel[t.checked ? 'add' : 'delete'](t.dataset.bkCovsel);
      const sel = t.dataset.bkCovsel !== undefined ? `[data-bk-covsel="${CSS.escape(t.dataset.bkCovsel)}"]` : '[data-bk-covall]';
      renderBackupBody();
      body.querySelector(sel)?.focus();
      return;
    }
    const k = t.dataset.bkFilter;
    if (k === 'covVc') { st.covFilter.vc = t.value; st.covFilter.cl = 'all'; renderBackupBody(); return; }
    if (k === 'covCl') { st.covFilter.cl = t.value; renderBackupBody(); return; }
    if (k === 'clientStatus') { st.clientFilter.status = e.target.value; renderBackupBody(); }
    else if (k === 'covState') { st.covFilter.state = e.target.value; renderBackupBody(); }
    else if (k === 'jobOutcome') { st.jobFilter.outcome = e.target.value; bkLoadJobs(); }
    else if (k === 'jobCategory') { st.jobFilter.category = e.target.value; bkLoadJobs(); }
  });
  body.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.dataset.bkFilter === 'jobQ') { st.jobFilter.q = e.target.value; clearTimeout(qTimer); bkLoadJobs(); return; }
    if (!e.target.closest('#bkClientList')) return;
    const step = { arrowdown: 'next', j: 'next', arrowup: 'previous', k: 'previous' }[e.key.toLowerCase()];
    const sel = step && !e.ctrlKey && !e.metaKey && $('#bkClientList [role="option"][aria-selected="true"]');
    for (let n = sel && sel[`${step}ElementSibling`]; n && n.getAttribute('role') !== 'option'; n = n[`${step}ElementSibling`]) {
      const btn = n.querySelector('[data-bk-cause][aria-expanded="false"]');
      if (!btn) continue;
      e.preventDefault();
      st.openCauses.add(btn.dataset.bkCause);
      renderBackupBody();
      const rows = [...body.querySelectorAll('#bkClientList [role="option"]')], i = rows.findIndex(r => r.dataset.bkClient === st.clientSel);
      const to = rows[i + (step === 'next' ? 1 : -1)];
      if (to) bkClientSelect(to.dataset.bkClient, true);
      return;
    }
    uiListKeys(e, 'bkClient', st.clientSel, bkClientSelect, () => uiFocusDetail('#bkClientDetail'));   // J / K / ↑↓ / Home / End / Enter, same as every list
  });
  body.addEventListener('click', async e => {
    const ex = e.target.closest('[data-bk-off-export]');
    if (ex) {
      bkOffReadForm();
      const orig = ex.innerHTML; ex.disabled = true; ex.textContent = 'Đang tạo...';
      try { await bkExport(ex.dataset.bkOffExport === 'xlsx' ? 'xlsx' : 'pdf', { view: 'technical', policies: st.off.sel, extra: bkOffQuery(st.off) }); }
      catch (err) { bkSetStatus(`Không xuất được báo cáo: ${err.message}`, true); }
      finally { ex.disabled = false; ex.innerHTML = orig; refreshIcons(); }
      return;
    }
    const tg = e.target.closest('[data-sc-toggle]');
    if (tg && st.scopeEdit) {
      const o = st.scopeEdit.open;
      o.has(tg.dataset.scToggle) ? o.delete(tg.dataset.scToggle) : o.add(tg.dataset.scToggle);
      bkScopeRerender();
      return;
    }
    const cell = e.target.closest('[data-bk-night]');
    if (cell) {
      const key = cell.dataset.bkNight;
      st.nightSel = st.nightSel === key ? '' : key;
      renderBackupBody();
      body.querySelector(`[data-bk-night="${CSS.escape(key)}"]`)?.focus();
      return;
    }
    const inc = e.target.closest('[data-bk-include]');
    if (inc) { await bkInclude(inc.dataset.bkInclude); return; }
    const one = e.target.closest('[data-bk-assign]'), many = e.target.closest('[data-bk-bulk]');
    if (one || many) {
      const keys = one ? new Set([one.dataset.bkAssign]) : st.covSel;
      const vms = [...st.summary.coverage.unprotectedVms, ...st.summary.coverage.failingVms].filter(v => keys.has(bkCovKey(v)));
      if (many && many.dataset.bkBulk === 'exclude') { await bkExclude(vms.map(v => v.vm)); return; }
      const ids = vms.map(v => v.ciId).filter(Boolean);
      if (!ids.length) { uiFail('Chưa gán được hệ thống', new Error('VM đã chọn chưa có trong sổ CI. Đồng bộ lại rồi thử.')); return; }
      osAssignDialog(ids, ids.length === 1 ? vms[0].vm : `${bkNum(ids.length)} VM`, async () => { st.covSel.clear(); await bkLoad(true); renderBackupBody(); }, { names: vms.map(v => v.vm) });
      return;
    }
    const clr = e.target.closest('[data-bk-clear]');
    if (clr) {
      const tab = clr.dataset.bkClear;
      if (tab === 'clients') st.clientFilter = { status: 'all', q: '' };
      else if (tab === 'coverage') st.covFilter = { state: 'all', q: '', vc: 'all', cl: 'all' };
      else if (tab === 'narrow') { st.jobFilter = { ...BK_JOB_FILTER }; st.jobs = null; }      // "Bỏ lọc": back to the failures the verdict counts
      else { st.jobFilter = { outcome: 'all', category: 'all', q: '', night: '', pol: '' }; st.jobs = null; }
      renderBackupBody();
      return;
    }
    if (e.target.closest('[data-bk-retry]')) { await bkLoad(true); bkdReset(); renderBackupView(); return; }
    if (e.target.closest('[data-bk-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const xl = e.target.closest('[data-bk-xlsx]');
    if (xl) { ({ jobs: bkExportJobs, clients: bkExportClients, coverage: bkExportCoverage })[xl.dataset.bkXlsx](xl); return; }
    const cl = e.target.closest('[data-bk-client]');
    if (cl) { bkClientSelect(cl.dataset.bkClient); return; }
    const cause = e.target.closest('[data-bk-cause]');
    if (cause) {
      const k = cause.dataset.bkCause;
      st.openCauses[st.openCauses.has(k) ? 'delete' : 'add'](k);
      renderBackupBody();
      body.querySelector(`[data-bk-cause="${CSS.escape(k)}"]`)?.focus();
      return;
    }
    const jg = e.target.closest('[data-bk-jobgroup]');
    if (jg) {
      const k = jg.dataset.bkJobgroup;
      st.openJobs[st.openJobs.has(k) ? 'delete' : 'add'](k);
      $('#bkJobsList').innerHTML = bkJobsList(); bkBindJobSort(); refreshIcons();
      body.querySelector(`[data-bk-jobgroup="${CSS.escape(k)}"]`)?.focus();
      return;
    }
    if (e.target.closest('[data-bk-parents]')) {
      st.showParents = !st.showParents;
      $('#bkJobsList').innerHTML = bkJobsList(); bkBindJobSort(); refreshIcons();
      $('[data-bk-parents]')?.focus();
      return;
    }
    const a = e.target.closest('[data-bk-action]');
    if (a && a.dataset.bkAction === 'probe-job') {
      const out = $('#bkProbeOut'), servers = (bkState().servers || []).filter(x => bkState().server === 'all' || x.key === bkState().server);
      a.disabled = true; out.innerHTML = uiNote('Đang hỏi NetBackup…');
      const parts = await Promise.all(servers.map(x => api.backup.probeJob(x.key, a.dataset.job)
        .then(r => bkProbeVerdict(x.name || x.key, r)).catch(err => `<p><b>${esc(x.name || x.key)}</b> — ${esc(err.message)}</p>`)));
      out.innerHTML = parts.join('') || uiNote('Chưa cấu hình máy chủ backup.');
      a.disabled = false;
      return;
    }
    const syncBtn = e.target.closest('[data-bk-sync]');
    if (syncBtn) {
      syncBtn.disabled = true; syncBtn.textContent = 'Đang đồng bộ...';
      try { await api.backup.syncOne(syncBtn.dataset.bkSync); bkSetStatus(`Đã đồng bộ ${syncBtn.dataset.bkSync}.`); }
      catch (err) { bkSetStatus(`Đồng bộ ${syncBtn.dataset.bkSync} thất bại: ${err.message}`, true); }
      await bkLoad(true); renderBackupView();
      return;
    }
    if (!a) return;
    const act = a.dataset.bkAction;
    if (act === 'sched-open') { await bkScheduleOpen(); return; }
    if (act === 'sched-close') {
      if (st.schedDirty && !await uiConfirm('Lịch thủ công có thay đổi chưa lưu. Đóng và bỏ các thay đổi?', { okLabel: 'Bỏ thay đổi' })) return;
      st.sched = null; st.schedDirty = false; renderBackupBody(); $('[data-bk-action="sched-open"]')?.focus(); return;
    }
    if (act === 'sched-add') { st.schedDirty = true; st.sched.rules.push({ system: '', policyPatterns: '', fullDays: [4], incrDays: [0, 1, 2, 3, 5, 6], startTime: '20:00', endTime: '04:00', retentionDays: 14, enabled: true, policies: [] }); renderBackupBody(); return; }
    if (act === 'sched-del') { st.schedDirty = true; st.sched.rules.splice(Number(a.dataset.i), 1); renderBackupBody(); return; }
    if (act === 'sched-save') {
      if (!uiFormValid($('#bkSchedForm'))) return;
      const before = st.schedSaved;
      a.disabled = true;
      try {
        await bkScheduleSave(bkScheduleCollect());
        uiToast('Đã lưu lịch thủ công', { undo: bkUndo(async () => bkScheduleCollect((await api.backup.getSchedules()).rules), st.schedSaved, () => bkScheduleSave(before)) });
        $('[data-bk-action="sched-save"]')?.focus();
      } catch (err) { uiSetStatus('#bkSchedMsg', `Không lưu được: ${err.message}`, 'error'); a.disabled = false; }
      return;
    }
    if (act === 'scope-edit') {
      try { st.scope = await api.backup.getScope(); } catch (err) { bkSetStatus(`Không tải được phạm vi: ${err.message}`, true); return; }
      bkScopeStartEdit(); st.scopeEdit.base = bkScopeSig(st.scopeEdit); renderBackupBody(); bkScopeRerender(); $('#bkBody [data-sc-mode]:checked')?.focus(); return;
    }
    if (act === 'scope-cancel') {
      if (bkScopeDirty() && !await uiConfirmDiscard()) return;
      st.scopeEdit = null; renderBackupBody(); $('[data-bk-action="scope-edit"]')?.focus(); return;
    }
    if (act === 'scope-clear') { st.scopeEdit.checked.clear(); bkScopeRerender(); return; }
    if (act === 'scope-select-visible') {
      const q = st.scopeEdit.q.trim().toLowerCase();
      (st.scope.tree || []).forEach(v => v.clusters.forEach(c => {
        if (!q || `${v.vcenterKey} ${v.name} ${c.name}`.toLowerCase().includes(q)) bkScopeSetMany(bkScopeKeysOf(v.vcenterKey, c.name), true);
      }));
      bkScopeRerender(); return;
    }
    if (act === 'scope-save') {
      const rules = bkScopeRules();
      if (st.scopeEdit.mode === 'selected' && !rules.length) {
        uiSetStatus('#bkScopeMsg', 'Chưa chọn vCenter / cluster / host nào cho phạm vi backup.', 'error');
        const box = $('#bkScopeEditor [data-sc-vc]'); if (box) box.focus();
        return;
      }
      let now;
      try { now = await api.backup.getScope(); } catch (err) { uiSetStatus('#bkScopeMsg', `Không đọc được phạm vi hiện tại: ${err.message}`, 'error'); return; }
      const before = now.rules, p = bkScopePreview(now, st.summary.coverage, rules);
      if (bkScopeSig(st.scopeEdit) === st.scopeEdit.base) {      // nothing changed: no question to answer
        st.scopeEdit = null; renderBackupBody(); uiToast('Phạm vi không đổi.'); $('[data-bk-action="scope-edit"]')?.focus(); return;
      }
      const msg = `${bkNum(p.before)} → ${bkNum(p.after)} VM được đếm, ${bkNum(p.lost)} VM thiếu backup sẽ không còn được đếm.${ownerScopeActive() ? ' Số VM thiếu tính theo bộ lọc Owner đang chọn.' : ''} Lưu phạm vi?`;
      if (!await uiConfirm(msg, { okLabel: 'Lưu phạm vi' })) return;
      a.disabled = true;
      try {
        await bkScopeSave(rules);
        uiToast(rules.length ? `Đã lưu phạm vi cần backup: ${st.scope.label}` : 'Đã lưu: tính độ phủ trên toàn bộ hệ thống', { undo: bkUndo(async () => (await api.backup.getScope()).rules, st.scope.rules, () => bkScopeSave(before)) });
      } catch (err) { uiSetStatus('#bkScopeMsg', `Không lưu được phạm vi: ${err.message}`, 'error'); a.disabled = false; }
      return;
    }
    if (act === 'client-restore') { bkRestoreOpen(a.dataset.key, a.dataset.client); return; }
    if (act === 'client-jobs') {
      st.jobFilter = { outcome: 'all', category: 'all', q: a.dataset.client || '', night: '', pol: '' };
      st.jobs = null;
      location.hash = '#/backup/jobs';
      return;
    }
    if (a.dataset.bkAction === 'th-save' || a.dataset.bkAction === 'th-reset') await bkThSave(a.dataset.bkAction === 'th-reset');
  });
}

/* "Loại trừ": add the VM names to coverage_exclude (a substring list shared by everyone, 255 characters), with Undo. */
const bkExcludeWords = async () => ((await api.backup.getThresholds()).values.coverage_exclude || '').split(',').map(x => x.trim()).filter(Boolean);
async function bkPutExclude(list) {
  const st = bkState();
  st.thresholds = await api.backup.putThresholds({ body: { coverage_exclude: list.join(',') } });
  await bkLoad(true);
  renderBackupBody();
}

async function bkExclude(names) {
  const st = bkState(), what = names.length === 1 ? names[0] : `${bkNum(names.length)} VM`;
  try {
    if (names.some(n => n.includes(','))) throw new Error('Tên VM có dấu phẩy: thêm phần tên không có dấu phẩy ở Ngưỡng backup.');
    const c = st.summary.coverage, low = names.map(n => n.toLowerCase());
    const hit = [...c.unprotectedVms, ...c.failingVms].filter(v => low.some(n => v.vm.toLowerCase().includes(n))).length;
    const list = await bkExcludeWords(), next = [...list, ...names.filter(n => !list.includes(n))];
    if (next.join(',').length > 255) throw new Error('Danh sách loại trừ vượt 255 ký tự: chọn ít VM hơn hoặc dùng một phần tên chung ở Ngưỡng backup.');
    if (!await uiConfirm(`Loại ${what} khỏi độ phủ backup cho mọi người dùng? Mọi VM có tên chứa các chuỗi này (${bkNum(hit)} VM trong danh sách, kể cả VM đang có backup) không còn được đếm hay cảnh báo.`, { okLabel: 'Loại trừ', danger: false })) return;
    st.covSel.clear();
    await bkPutExclude(next);
    uiToast(`Đã loại trừ ${what}`, { undo: async () => {      // only these names: others may have edited the list
      const now = await bkExcludeWords();
      names.forEach(n => { const i = now.lastIndexOf(n); if (i >= 0) now.splice(i, 1); });
      await bkPutExclude(now);
    } });
    $('[data-bk-filter="covQ"]')?.focus();
  } catch (err) { uiFail(`Chưa loại trừ được ${what}`, err); }
}

async function bkInclude(word) {
  try {
    const list = await bkExcludeWords(), covered = (bkState().summary.coverage.excludedVms || []).filter(v => v.word === word).length;
    if (!await uiConfirm(`Bỏ loại trừ “${word}”? ${bkNum(covered)} VM được đếm và cảnh báo trở lại.`, { okLabel: 'Bỏ loại trừ', danger: false })) return;
    await bkPutExclude(list.filter(x => x.toLowerCase() !== word));
    uiToast(`Đã bỏ loại trừ ${word}`, { undo: async () => { const now = await bkExcludeWords(); await bkPutExclude([...now, ...list.filter(x => x.toLowerCase() === word && !now.includes(x))]); } });
  } catch (err) { uiFail(`Chưa bỏ loại trừ được ${word}`, err); }
}

/* Unsaved work of this module (scope tree, manual schedule, what-if policy): asked about on Huỷ, tab change and reload. */
const bkScopeSig = (ed) => JSON.stringify([ed.mode, [...ed.checked].sort()]);
const bkScopeDirty = () => { const ed = appState.backup && appState.backup.scopeEdit; return !!ed && bkScopeSig(ed) !== ed.base; };
uiRegisterUnsaved(() => !!appState.backup && (appState.backup.schedDirty || bkScopeDirty() || bkRpDirty()),
  () => { const st = appState.backup; if (!st) return; if (st.schedDirty) { st.sched = null; st.schedDirty = false; } if (bkScopeDirty()) st.scopeEdit = null; });

async function renderBackupView() {
  const st = bkState();
  bkTakeQuery(st);
  if (!st.servers) await bkLoadServers();
  renderBackupHead();
  bindBackupHead();
  bindBackupBody();
  bindBackupDiagnose();
  bindBackupAppliance();
  if (st.sub === 'appliance') {
    const body = $('#bkBody');
    bkaState().keep = body && body.querySelector('#bkaIssueList') ? uiSheetKeep(body) : null;      // the reload empties the page: keep the open sheet across it
    bkaReset(); bkaTakeQuery(); renderBackupBody();
    return;
  }
  if (st.sub === 'diagnose') { renderBackupBody(); return; }
  if (st.sub === 'config') {
    if (!st.thresholds) { try { st.thresholds = await api.backup.getThresholds(); } catch (err) { bkSetStatus(err.message, true); } }
    renderBackupBody();
    return;
  }
  // Reload when the data is older than BK_TTL_MS or was invalidated (vCenter / NetBackup sync,
  // scheduler poll): coverage depends on the vCenter inventory, which changes outside this page.
  const stale = !st.summary || st.lastKey !== `${st.server}|${st.days}` || (Date.now() - (st.loadedAt || 0)) > BK_TTL_MS;
  if (stale) { renderBackupBody(); await bkLoad(true); }
  renderBackupBody();
}

/* Filters in the URL, per tab: [param, state group, field, default]; server / period of the header go with them. Read in bkTakeQuery,
   written back (non-default only) by bkSyncUrl, so a reload or a pasted link keeps the view. */
const BK_URL = {
  clients: [['status', 'clientFilter', 'status', 'all'], ['cq', 'clientFilter', 'q', '']],
  coverage: [['state', 'covFilter', 'state', 'unprotected'], ['cq', 'covFilter', 'q', ''], ['vc', 'covFilter', 'vc', 'all'], ['cl', 'covFilter', 'cl', 'all']],
  jobs: [['outcome', 'jobFilter', 'outcome', 'failed'], ['category', 'jobFilter', 'category', 'backup'], ['q', 'jobFilter', 'q', ''], ['night', 'jobFilter', 'night', ''], ['pol', 'jobFilter', 'pol', '']],
};
function bkSyncUrl(st) {
  const m = BK_URL[st.sub] || [];
  if (!BK_SERVER_TABS.includes(st.sub)) return;
  uiSetHashParams({ client: '', server: st.server === 'all' ? '' : st.server, days: BK_PERIOD_TABS.includes(st.sub) && st.days !== 7 ? String(st.days) : '',
    ...Object.fromEntries(m.map(([k, g, f, d]) => [k, st[g][f] === d ? '' : st[g][f]])) });
  st.lastQuery = uiPageHash();      // our own write is not a new deep link
}

/* Deep links from the inbox (once per hash): ?client=<name> selects the client, ?q= searches every job (all outcomes);
   the filters of BK_URL (?status= ?cq= ?state= ?vc= ?cl= ?outcome= ?category=) restore the tab's filters. */
function bkTakeQuery(st) {
  const raw = location.hash.split('?')[1] || '';
  if (!raw || st.lastQuery === uiPageHash()) return;
  st.lastQuery = uiPageHash();
  const q = new URLSearchParams(raw);
  st.server = q.get('server') || 'all';      // the URL leaves “all” out (bkSyncUrl)
  bkKnownServer(st);
  if (BK_PERIODS.includes(Number(q.get('days')))) st.days = Number(q.get('days'));
  const m = BK_URL[st.sub] || [];
  if (m.some(([k]) => q.has(k))) for (const [, g, f, d] of m) st[g][f] = d;      // the URL holds what differs from the default
  for (const [k, g, f] of m) if (q.has(k)) st[g][f] = q.get(k);
  if (st.sub === 'jobs' && BK_URL.jobs.some(([k]) => q.has(k))) st.jobs = null;
  if (st.sub === 'whatif' && BK_OFF_URL.some(([k]) => q.has(k))) {
    for (const [k, f, d] of BK_OFF_URL) st.off[f] = Array.isArray(d) ? (q.get(k) || '').split(',').filter(Boolean) : q.get(k) ?? d;
    Object.assign(st.off, { server: st.server, data: null });      // same server: bkOffLoad must not clear the choice
  }
  if (st.sub === 'clients' && q.get('sel')) {      // a link names its client: a search left from an earlier visit must not hide it
    st.clientSel = q.get('sel');
    if (!m.some(([k]) => q.has(k))) for (const [, g, f, d] of m) st[g][f] = d;
  }
  if (st.sub === 'clients' && q.get('client')) { st.clientFilter = { ...st.clientFilter, status: 'all', q: q.get('client') }; st.clientSel = q.get('client'); }
  st.deepSel = st.sub === 'clients' && !!(q.get('sel') || q.get('client'));      // a link to a client opens its sheet on a phone, once
  if (q.get('q')) { st.jobFilter = { ...st.jobFilter, q: q.get('q') }; st.jobs = null; }
}

/* Called after a vCenter sync elsewhere in the app: the next visit (or the current page) reloads. */
function bkInvalidate() {
  if (!appState.backup) return;
  const st = bkState();
  st.loadedAt = 0;
  st.scope = null;
  if (appState.view === 'backup') renderBackupView();
}
