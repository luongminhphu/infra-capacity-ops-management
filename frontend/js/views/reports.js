/* =========================================================
   Trung tâm báo cáo — every PDF / Excel / CSV export of the app,
   grouped by function (Capacity · Sức khoẻ & cấu hình hạ tầng ·
   Hệ thống & Owner · Quy hoạch & Sizing · License & Inventory · Backup ·
   Chi phí & ngân sách).
   - Each report has its own options ("Tuỳ chọn"), remembered per
     browser; scope (cluster / host) and finding types come from the
     side panel, the logo applies to every PDF.
   - "Chọn nhiều": pick several outputs and export them one after
     another.
   Exports reuse the functions of each page so a report is identical
   wherever it is exported from.
   ========================================================= */

const RPT_GROUP_PREF = 'ico.reports.group';
const RPT_OPTS_PREF = 'ico.reports.opts';
const rptState = { batch: false, picked: new Set(), opts: {} };

function rptSetStatus(msg, isErr) { uiSetStatus('#rptStatus', msg, isErr ? 'error' : '', { hideWhenEmpty: true, scroll: true }); }

/* ---------- options (data-opt="report.field"), remembered in localStorage ---------- */
function rptLoadOpts() {
  try { rptState.opts = JSON.parse(localStorage.getItem(RPT_OPTS_PREF) || '{}') || {}; } catch { rptState.opts = {}; }
}
function rptSaveOpts() { try { localStorage.setItem(RPT_OPTS_PREF, JSON.stringify(rptState.opts)); } catch { /* ignore */ } }

function rptOpt(key, fallback) {
  const el = document.querySelector(`#viewReports [data-opt="${key}"]`);
  if (el) return el.type === 'checkbox' ? el.checked : el.value;
  return key in rptState.opts ? rptState.opts[key] : fallback;
}

function rptApplyOpts() {
  $$('#viewReports [data-opt]').forEach(el => {
    const v = rptState.opts[el.dataset.opt];
    if (v === undefined) return;
    if (el.type === 'checkbox') el.checked = !!v;
    else if (el.tagName === 'SELECT' && ![...el.options].some(o => o.value === String(v))) return;
    else el.value = v;
  });
}

/* Planning defaults come from the Quy hoạch page form until the user changes them here. */
function rptPlanSync(force) {
  const map = { 'plan.horizon': '#planHorizon', 'plan.growth': '#planGrowth', 'plan.lead': '#planLead', 'plan.target': '#planTarget',
                'plan.nodeCores': '#planNodeCores', 'plan.nodeRam': '#planNodeRam' };
  Object.entries(map).forEach(([k, sel]) => {
    const src = $(sel), dst = document.querySelector(`#viewReports [data-opt="${k}"]`);
    if (src && dst && (force || !(k in rptState.opts))) dst.value = src.value;
  });
}

let rptGroup = 'all';
function rptApplyGroup(group) {
  rptGroup = group;
  $$('#rptFilter [data-rpt-group]').forEach(b => b.classList.toggle('active', b.dataset.rptGroup === group));
  rptGroupPick(group);
  $$('#viewReports .rpt-group').forEach(sec => sec.classList.toggle('hidden', group !== 'all' && sec.dataset.rptGroup !== group));
  $('#viewReports .rpt-scope').classList.toggle('hidden', !['all', 'capacity', 'infra'].includes(group));      // cluster / host picks reach only these
  try { localStorage.setItem(RPT_GROUP_PREF, group); } catch { /* ignore */ }
}

/* Phones: the nine group chips are one "Nhóm" select (the same form as the page tabs), built from the visible chips. */
function rptGroupPick(group) {
  const bar = $('#rptFilter');
  if (!bar) return;
  let pick = $('#rptGroupPick');
  if (!pick) {
    bar.insertAdjacentHTML('beforebegin', '<label class="page-tabs-pick rpt-group-pick"><span>Nhóm</span><select id="rptGroupPick" data-rpt-pick></select></label>');
    pick = $('#rptGroupPick');
  }
  pick.innerHTML = [...bar.querySelectorAll('[data-rpt-group]')].filter(b => !b.classList.contains('hidden') && !b.classList.contains('feature-off'))
    .map(b => `<option value="${esc(b.dataset.rptGroup)}"${b.dataset.rptGroup === group ? ' selected' : ''}>${esc(b.textContent.trim())}</option>`).join('');
}

/* ---------- state lines (Sizing data, NetBackup servers, license snapshots) ---------- */
function rptEnsureSizing() {
  if (typeof sizingState !== 'function') return null;
  const st = sizingState();
  // Sizing exports read the Sizing page inputs: render it once (hidden) so they hold the saved values.
  if (!st.bound && typeof renderSizingView === 'function') renderSizingView();
  return st;
}

function rptSizingVmCount() {
  if (typeof sizingState !== 'function') return 0;
  return (sizingState().vms || []).filter(v => Number(v.qty) > 0 && (Number(v.vcpu) > 0 || Number(v.ramGB) > 0)).length;
}

function rptRenderState() {
  const el = $('#rptSizingState');
  if (el) {
    const n = rptSizingVmCount();
    const st = typeof sizingState === 'function' ? sizingState() : null;
    const env = st && st.params && st.params.environment ? ` · ${st.params.environment}` : '';
    el.innerHTML = n ? `${uiTag('Sẵn sàng')} ${n} dòng VM${esc(env)}${st && st.result ? ' · đã tính' : ' · báo cáo tự tính khi xuất'}`
      : uiPill('na', 'Chưa có dữ liệu') + ' Mở Sizing để nhập danh sách VM.';
    $$('#viewReports [data-report^="sizing-"]').forEach(b => { if (b.dataset.report !== 'sizing-template') b.disabled = !n; });
  }
  const sel = $('#rptBkServer');
  if (sel && typeof bkState === 'function') {
    const servers = bkState().servers || [], failed = bkState().serversError;     // "could not ask" is not "none configured"
    const cur = rptOpt('bk.server', 'all');
    sel.innerHTML = `<option value="all">${failed ? 'Không tải được danh sách máy chủ backup' : `Tất cả máy chủ backup (${servers.length})`}</option>`
      + servers.map(s => `<option value="${esc(s.key)}">${esc(s.name)}${s.demo ? ' · demo' : ''}</option>`).join('');
    sel.value = servers.some(s => s.key === cur) ? cur : 'all';
    const why = servers.length ? '' : failed ? 'Không tải được danh sách máy chủ backup, mở lại trang để thử lại' : 'Chưa cấu hình máy chủ backup';
    $$('#viewReports [data-report^="bk-"]').forEach(b => { b.disabled = !servers.length; b.title = why; });
  }
  rptRenderBatch();
}

async function rptLoadLicSnapshots() {
  const sel = $('#rptLicSnapshot');
  if (!sel || sel.dataset.loaded || typeof api.licensing?.listSnapshots !== 'function') return;
  sel.dataset.loaded = '1';
  try {
    const snaps = await api.licensing.listSnapshots();
    const list = Array.isArray(snaps) ? snaps : (snaps.items || snaps.rows || []);
    sel.innerHTML = '<option value="">Hiện tại (theo phạm vi đang chọn)</option>' + list.map(x => {
      const d = x.createdAt ? uiDateTime(x.createdAt) : '';
      return `<option value="${x.id}">Snapshot #${x.id}${x.title ? ' — ' + esc(x.title) : ''}${d ? ' · ' + d : ''}</option>`;
    }).join('');
    const saved = rptState.opts['lic.snapshot'];
    if (saved && [...sel.options].some(o => o.value === String(saved))) sel.value = saved;
  } catch { sel.dataset.loaded = ''; }
}

/* Review campaigns (owner admin only: reviews API answers 403 to others — the card is hidden then). */
async function rptLoadReviews() {
  const sel = $('#rptReviewCampaign'), card = $('#rptReviewCard');
  if (!sel || sel.dataset.loaded) return;
  const can = uiCanManageOwners();
  card.classList.toggle('hidden', !can);
  if (!can) return;
  sel.dataset.loaded = '1';
  try {
    const items = (await api.ownerReviews.listCampaigns()).items || [];
    sel.innerHTML = items.length ? items.map(c => `<option value="${esc(c.id)}">Kỳ ${esc(c.periodLabel)} · ${c.status === 'closed' ? 'đã đóng' : 'đang mở'}${c.dryRun ? ' · chạy thử' : ''}</option>`).join('')
      : '<option value="">Chưa có kỳ rà soát</option>';
    const saved = rptState.opts['rv.campaign'];
    if (saved && items.some(c => String(c.id) === String(saved))) sel.value = saved;
    $$('#viewReports [data-report^="rv-"]').forEach(b => { b.disabled = !items.length; });
  } catch { sel.dataset.loaded = ''; card.classList.add('hidden'); }
}

// Saved here, not in archive.js: that module loads only when the Kho tab opens (app.js:363 sets the box from the pref).
document.addEventListener('change', (e) => { if (e.target && e.target.id === 'rptArchive') { uiSetPref('reportArchive', e.target.checked); setTimeout(rptVerdictRender, 0); } });

/* One-line conclusion: are exported PDFs being kept, and when the last one (and the last ISO 27001 PDF, for admins) was saved.
   The archive is read once per page open; the toggle only redraws from the saved result. */
let rptArchiveLast = null;
async function rptVerdict() {
  if (!$('#rptVerdict')) return;
  try {
    const q = async (query) => ((await api.reportArchive.listArchive({ query: { ...query, limit: 1 } })).items || [])[0] || null;
    const admin = currentUser && currentUser.isAdmin;
    const [last, iso] = await Promise.all([q({}), admin ? q({ kind: 'compliance' }) : null]);
    rptArchiveLast = { last, iso };
  } catch { rptArchiveLast = null; }
  rptVerdictRender();
}
function rptVerdictRender() {
  const box = $('#rptVerdict');
  if (!box) return;
  if (!rptArchiveLast) { box.innerHTML = ''; return; }
  const { last, iso } = rptArchiveLast, on = reportArchiveOn(), points = [];
  if (currentUser && currentUser.isAdmin) points.push(iso ? `Gói bằng chứng ISO 27001 (PDF) gần nhất lưu ${uiDateTime(iso.createdAt, 'date')}.` : 'Chưa có PDF bằng chứng ISO 27001 trong Kho báo cáo.');
  const state = !on ? 'PDF xuất ra chưa được lưu vào Kho báo cáo (tích ô phía trên để lưu).'
    : last ? `Đang lưu PDF vào Kho báo cáo, bản gần nhất ${uiDateTime(last.createdAt, 'date')}.` : 'Đang lưu PDF vào Kho báo cáo, chưa có bản nào.';
  box.innerHTML = `<p class="note-line">${esc([state, ...points].join(' '))}</p>`;
}

async function renderReportsView() {
  bindReportsView();   // lazy module: DOMContentLoaded is long past (the call is idempotent)
  // One group at a time by default (the whole center is ~30 reports, 4 000 px): the first group this user can see.
  const first = [...document.querySelectorAll('#rptFilter [data-rpt-group]')].find(b => b.dataset.rptGroup !== 'all' && !b.classList.contains('hidden') && !b.classList.contains('feature-off'));
  let group = first ? first.dataset.rptGroup : 'all';
  try { group = localStorage.getItem(RPT_GROUP_PREF) || group; } catch { /* ignore */ }
  rptApplyGroup(group);
  rptIsoPeriods();
  rptApplyOpts();
  rptPlanSync(false);
  if (typeof bkState === 'function' && !bkState().servers && typeof bkLoadServers === 'function') await bkLoadServers();
  rptLoadReviews();
  rptRenderState();
  rptVerdict();
}

/* ---------- export actions ---------- */
function rptVcenter() { return currentVcenterFilter === 'import' ? '__none__' : currentVcenterFilter; }

function rptStorage(key) {
  const v = rptOpt(key, 'setting');
  return v === 'setting' ? !!appState.policy.includeStorage : v === '1';
}

async function rptCapacityPdf(view, prefix, extra) {
  const types = getSelectedPdfFindingTypes(), clusters = getSelectedPdfClusters(), hosts = getSelectedPdfHosts();
  // storage is always sent so the PDF matches what the user sees; clusters / hosts null = no filter, an empty array = "filter to nothing".
  const query = { ...Object.fromEntries(Object.entries(extra || {}).filter(([, v]) => v !== null && v !== undefined && v !== '')),
    view, vcenter: rptVcenter() || 'all', months: Number(rptOpt(`${prefix}.months`, 12)) || 12, storage: rptStorage(`${prefix}.storage`) ? '1' : '0',
    types: types && types.length ? types.join(',') : undefined,
    clusters: clusters ? clusters.join(',') : undefined, hosts: hosts ? hosts.join(',') : undefined,
    ai: (view === 'executive' || view === 'technical') && typeof reportAiOn === 'function' && reportAiOn() ? '1' : undefined };
  await api.reports.exportPdf.download({ query }, `ico_report_${view}_${Date.now()}.pdf`);
}

function rptPlanningParams() {
  const growth = String(rptOpt('plan.growth', '5,10,20')).split(',').map(x => parseFloat(x.trim())).filter(n => isFinite(n) && n >= 0);
  if (!growth.length) throw new Error('Tăng trưởng %/quý không hợp lệ (ví dụ: 5,10,20).');
  const num = (k) => { const v = parseFloat(rptOpt(k, '')); return isFinite(v) ? v : null; };
  return { horizon: rptOpt('plan.horizon', '36'), growth: growth.join(','), node_cores: num('plan.nodeCores'), node_ram: num('plan.nodeRam'),
           lead: num('plan.lead') ?? 3, target: num('plan.target') ?? 80 };
}

async function rptSizingPdf(btn, detail) {
  if (!rptSizingVmCount()) throw new Error('Chưa có danh sách VM cho Sizing — mở trang Sizing máy chủ để nhập.');
  rptEnsureSizing();
  const r = document.querySelector(`input[name="szPdfDetail"][value="${detail}"]`); if (r) r.checked = true;
  const m = document.querySelector(`input[name="szPdfMode"][value="${rptOpt('sizing.mode', 'new')}"]`); if (m) m.checked = true;
  await exportSizingPdf(btn);
}

/* Capacity scope of the side panel (vCenter bar + cluster / host picks) as query parameters; the owner filter is added by uiDownload. */
function rptScopeQuery() {
  const p = new URLSearchParams();
  const vc = rptVcenter();
  if (vc && vc !== 'all') p.set('vcenter', vc);
  const cl = getSelectedPdfClusters(), hs = getSelectedPdfHosts();
  if (Array.isArray(cl) && cl.length) p.set('clusters', cl.join(','));
  if (Array.isArray(hs) && hs.length) p.set('hosts', hs.join(','));
  return p;
}

/* The ISO period is picked, not typed: the last 8 quarters and 3 years ('' = the previous quarter). */
function rptIsoPeriods() {
  const sel = document.querySelector('#viewReports [data-opt="iso.period"]');
  if (!sel || sel.options.length > 1) return;
  const now = new Date(), y = now.getFullYear(), q = y * 4 + Math.floor(now.getMonth() / 3);
  for (let i = 0; i < 8; i++) sel.add(new Option(`Quý ${((q - i) % 4) + 1}/${Math.floor((q - i) / 4)}`, `${Math.floor((q - i) / 4)}-Q${((q - i) % 4) + 1}`));
  for (let i = 0; i < 3; i++) sel.add(new Option(`Cả năm ${y - i}`, String(y - i)));
}

/* Gói bằng chứng ISO 27001: the period picked, else the previous quarter. */
function rptIso(fmt) {
  const now = new Date(), q = Math.floor(now.getMonth() / 3);
  const period = rptOpt('iso.period', '') || (q ? `${now.getFullYear()}-Q${q}` : `${now.getFullYear() - 1}-Q4`);
  return ({ zip: api.evidence.evidenceZip, pdf: api.evidence.evidencePdf })[fmt].download({ query: { period } }, `ICO_Bang_chung_ISO27001_${period}.${fmt}`);
}

/* PDF / Excel pair of one report: the library function of the format asked for. */
const rptFmt = (fmt, pdf, xlsx) => ({ pdf, xlsx })[fmt];

function rptIncidents(ext) {
  const m = rptOpt('incidents.month', '');
  return rptFmt(ext, api.incidents.reportPdf, api.incidents.reportXlsx).download({ query: m ? { month: m } : null }, `ICO_Su_co_SLA${m ? '_' + m : ''}.${ext}`);
}

function rptPrechange(fmt) {
  const t = String(rptOpt('prechange.target', '')).trim();
  if (!t) throw new Error('Nhập mục tiêu (host / cluster / datastore:vCenter:tên) ở tuỳ chọn của thẻ Biên bản kiểm tra trước thay đổi.');
  const card = document.querySelector('#viewReports [data-opt="prechange.from"]').closest('.report-card');
  if (![...card.querySelectorAll('input')].every(i => i.checkValidity())) card.querySelector('details').open = true;      // a bad time is '' in the value
  if (!uiFormValid(card)) throw new Error('Sửa khung giờ ở tuỳ chọn của thẻ Biên bản kiểm tra trước thay đổi.');
  const q = { t };
  [['from', 'prechange.from'], ['to', 'prechange.to']].forEach(([k, o]) => { const v = rptOpt(o, ''); if (v) q[k] = uiIsoFromLocal(v); });
  return rptFmt(fmt, api.prechange.reportPdf, api.prechange.reportXlsx).download({ query: q }, `ICO_Kiem_tra_truoc_thay_doi.${fmt}`);
}

function rptXcQuery() {
  const p = new URLSearchParams();
  if (rptOpt('xc.level', '')) p.set('level', rptOpt('xc.level', ''));
  return p;
}

function rptHwQuery() {
  const p = new URLSearchParams();
  if (rptOpt('hw.status', '')) p.set('status', rptOpt('hw.status', ''));
  if (rptOpt('hw.warranty', '')) p.set('warrantyDays', rptOpt('hw.warranty', ''));
  return p;
}

function rptOutage(fmt) {
  const p = new URLSearchParams();
  String(rptOpt('outage.targets', '')).split('\n').map(x => x.trim()).filter(Boolean).forEach(x => p.append('t', x));
  if (!p.has('t')) throw new Error('Nhập ít nhất một mục tiêu ngừng hoạt động (tuỳ chọn của thẻ Mô phỏng sự cố).');
  return rptFmt(fmt, api.outage.reportPdf, api.outage.reportXlsx).download({ query: p }, `ICO_Mo_phong_su_co.${fmt}`);
}

function rptReview(fmt) {
  const id = rptOpt('rv.campaign', '');
  if (!id) throw new Error('Chưa có kỳ rà soát owner nào.');
  return rptFmt(fmt, api.ownerReviews.reportPdf, api.ownerReviews.reportXlsx).download(id, {}, `ICO_Ra_soat_owner.${fmt}`);
}

/* Nhu cầu hạ tầng (G8): same endpoint as the Tổng kết năm / Kế hoạch năm sau tabs; the year from the card option. */
function rptAnnual(fmt) {
  const y = rptOpt('annual.year', '');
  return rptFmt(fmt, api.itsm.annualPdf, api.itsm.annualXlsx).download({ query: y ? { year: y } : null }, `ICO_Nhu_cau_ha_tang.${fmt}`);
}

/* Đối soát VM cấp mới: same endpoint as the page, month from the card option. */
function rptProvision(fmt) {
  const m = rptOpt('pv.month', '');
  return rptFmt(fmt, api.itsm.provisionPdf, api.itsm.provisionXlsx).download({ query: m ? { month: m } : null }, `ICO_Doi_soat_cap_VM_moi.${fmt}`);
}

function rptShowback(fmt) {
  const y = rptOpt('sb.year', '');
  return rptFmt(fmt, api.showback.reportPdf, api.showback.reportXlsx).download({ query: y ? { year: y } : null }, `ICO_Showback.${fmt}`);
}

async function rptLicense(run, ready) {
  await licLoad(false);
  if (!ready(licState())) throw new Error('Chưa tải được dữ liệu license / inventory (cần đồng bộ vCenter trước).');
  await run();
}

/* NAS what-if scenario of the Backup reports: policy names typed in the card option, comma separated ("<nbuKey>|<name>" also works). */
function rptBkPolicies() {
  return String(rptOpt('bk.policy', '')).split(',').map(x => x.trim()).filter(Boolean).slice(0, 50);
}

function rptBkPdf(appendix, view) {
  return api.backup.reportPdf.download({ query: { server: rptOpt('bk.server', 'all') || 'all', days: Number(rptOpt('bk.days', 7)) || 7, appendix: appendix ? 'true' : 'false', view,
    ai: typeof reportAiOn === 'function' && reportAiOn() ? '1' : undefined, policy: rptBkPolicies() } },
    `ICO_Bao_cao_backup_${view === 'technical' ? 'ky_thuat' : 'dieu_hanh'}.pdf`);
}

const RPT_ACTIONS = {
  'cap-exec': { label: 'Báo cáo Vận hành (PDF)', run: () => rptCapacityPdf('executive', 'exec') },
  'cap-tech': { label: 'Báo cáo Kỹ thuật (PDF)', run: () => rptCapacityPdf('technical', 'tech') },
  'inv-hosts': { label: 'Danh sách host (Excel)', run: (btn) => exportInventoryXlsx('hosts', btn) },
  'inv-vms': { label: 'Danh sách VM (Excel)', run: (btn) => exportInventoryXlsx('vms', btn) },
  'cap-csv': { label: 'Dữ liệu tổng hợp (CSV)', run: () => exportCsv() },
  'plan-pdf': { label: 'Quy hoạch tài nguyên (PDF)', run: () => rptCapacityPdf('planning', 'plan', rptPlanningParams()) },
  'sizing-full': { label: 'Sizing — PDF đầy đủ', run: (btn) => rptSizingPdf(btn, 'full') },
  'sizing-brief': { label: 'Sizing — PDF bản đề xuất', run: (btn) => rptSizingPdf(btn, 'brief') },
  'sizing-xlsx': { label: 'Sizing — Excel', run: async (btn) => { rptEnsureSizing(); await exportSizingXlsx(btn); } },
  'sizing-template': { label: 'Mẫu nhập liệu Sizing', run: () => api.sizing.sizingTemplate.download({}, 'ICO_Sizing_mau.xlsx') },
  'lic-pdf': { label: 'Tổng quan license (PDF)', run: async () => {
    const snap = rptOpt('lic.snapshot', '');
    if (snap) return licReportPdf('all', [], Number(snap));
    await licLoad(false);
    const sc = licScope();
    return licReportPdf(sc.vcenter, sc.clusters, null);
  } },
  'lic-assess': { label: 'Đánh giá license (Excel)', run: () => rptLicense(() => licExportAssess(), st => st.assess || st.viewingSnapshot) },
  'lic-hw': { label: 'ESXi & phần cứng (Excel)', run: () => rptLicense(() => licExportHardware(), st => st.inv) },
  'lic-os': { label: 'Hệ điều hành guest (Excel)', run: () => rptLicense(() => licExportOs(), st => st.inv) },
  'as-pdf': { label: 'Tổng hợp tài sản & license (PDF)', run: () => api.licensing.assetSummaryPdf.download({}, 'ICO_Tong_hop_tai_san.pdf') },
  'as-xlsx': { label: 'Tổng hợp tài sản & license (Excel)', run: () => api.licensing.assetSummaryXlsx.download({}, 'ICO_Tong_hop_tai_san.xlsx') },
  'dc-aged-pdf': { label: 'Thiết bị DC dùng từ 5 năm (PDF)', run: () => api.dcAssets.agedPdf.download({}, 'ICO_Thiet_bi_tren_5_nam.pdf') },
  'dc-aged-xlsx': { label: 'Thiết bị DC dùng từ 5 năm (Excel)', run: () => api.dcAssets.agedXlsx.download({}, 'ICO_Thiet_bi_tren_5_nam.xlsx') },
  'dc-linkage-xlsx': { label: 'Liên thông dữ liệu thiết bị DC (Excel)', run: () => api.dcAssets.linkageXlsx.download({}, 'ICO_Lien_thong_thiet_bi.xlsx') },
  'dc-catalog-pdf': { label: 'Danh mục thiết bị: tuổi, bảo hành (PDF)', run: () => api.dcAssets.catalogPdf.download({}, 'ICO_Danh_muc_thiet_bi_tu_rack.pdf') },
  'dc-catalog-xlsx': { label: 'Danh mục thiết bị: tuổi, bảo hành (Excel)', run: () => api.dcAssets.catalogXlsx.download({}, 'ICO_Danh_muc_thiet_bi_tu_rack.xlsx') },
  'racks-pdf': { label: 'Rack & điện: U trống, công suất (PDF)', run: () => api.racks.reportPdf.download({}, 'ICO_Rack_dien.pdf') },
  'racks-xlsx': { label: 'Rack & điện: U trống, công suất (Excel)', run: () => api.racks.reportXlsx.download({}, 'ICO_Rack_dien.xlsx') },
  'racks-elevation-pdf': { label: 'Bản vẽ mặt tủ: mỗi tủ một trang (PDF)', run: () => api.racks.elevationPdf.download({}, 'ICO_Ban_ve_mat_tu.pdf') },
  'bk-exec': { label: 'Báo cáo Backup — Điều hành (PDF)', run: () => rptBkPdf(true, 'executive') },
  'bk-tech': { label: 'Báo cáo Backup — Kỹ thuật (PDF)', run: () => rptBkPdf(!!rptOpt('bk.appendix', true), 'technical') },
  'bk-xlsx': { label: 'Thống kê backup (Excel)', run: () => api.backup.reportXlsx.download({ query: { server: rptOpt('bk.server', 'all') || 'all', days: Number(rptOpt('bk.days', 7)) || 7, policy: rptBkPolicies() } }, 'ICO_Thong_ke_backup.xlsx') },
  'iso-zip': { label: 'Gói bằng chứng ISO 27001 (.zip)', run: () => rptIso('zip') },
  'iso-pdf': { label: 'Tổng hợp bằng chứng ISO 27001 (PDF)', run: () => rptIso('pdf') },
  'monthly-pdf': { label: 'Báo cáo vận hành tháng (PDF)', run: () => {
    const m = rptOpt('monthly.month', '');
    return api.monthlyReport.reportPdf.download({ query: m ? new URLSearchParams({ month: m }) : null }, `ICO_Bao_cao_thang${m ? '_' + m : ''}.pdf`);
  } },
  'inc-pdf': { label: 'Sự cố & SLA tháng (PDF)', run: () => rptIncidents('pdf') },
  'prechange-pdf': { label: 'Biên bản kiểm tra trước thay đổi (PDF)', run: () => rptPrechange('pdf') },
  'prechange-xlsx': { label: 'Biên bản kiểm tra trước thay đổi (Excel)', run: () => rptPrechange('xlsx') },
  'vcaccess-pdf': { label: 'Quyền quản trị vCenter (PDF)', run: () => api.vcaccess.reportPdf.download({}, 'ICO_Quyen_quan_tri_vCenter.pdf') },
  'vcaccess-xlsx': { label: 'Quyền quản trị vCenter (Excel)', run: () => api.vcaccess.reportXlsx.download({}, 'ICO_Quyen_quan_tri_vCenter.xlsx') },
  'ransomware-pdf': { label: 'Sẵn sàng chống ransomware (PDF)', run: () => api.ransomware.reportPdf.download({}, 'ICO_San_sang_ransomware.pdf') },
  'ransomware-xlsx': { label: 'Sẵn sàng chống ransomware (Excel)', run: () => api.ransomware.reportXlsx.download({}, 'ICO_San_sang_ransomware.xlsx') },
  'inc-xlsx': { label: 'Sự cố & SLA tháng (Excel)', run: () => rptIncidents('xlsx') },
  'infra-pdf': { label: 'Sức khoẻ hạ tầng (PDF)', run: () => api.infra.infraReportPdf.download({ query: rptScopeQuery() }, 'suc-khoe-ha-tang.pdf') },
  'infra-xlsx': { label: 'Sức khoẻ hạ tầng (Excel)', run: () => api.infra.infraReportXlsx.download({ query: rptScopeQuery() }, 'suc-khoe-ha-tang.xlsx') },
  'cfg-pdf': { label: 'Baseline cấu hình (PDF)', run: () => api.baseline.reportPdf.download({}, 'ICO_Baseline_cau_hinh.pdf') },
  'cfg-xlsx': { label: 'Baseline cấu hình (Excel)', run: () => api.baseline.reportXlsx.download({}, 'ICO_Baseline_cau_hinh.xlsx') },
  'lc-pdf': { label: 'Vòng đời & bản vá (PDF)', run: () => api.lifecycle.reportPdf.download({}, 'ICO_Vong_doi_bao_mat.pdf') },
  'lc-xlsx': { label: 'Vòng đời & bản vá (Excel)', run: () => api.lifecycle.reportXlsx.download({}, 'ICO_Vong_doi_bao_mat.xlsx') },
  'bk-diag-pdf': { label: 'Chẩn đoán lỗi backup (PDF)', run: () => api.backup.diagnosePdf.download({ query: { server: rptOpt('bk.server', 'all') || 'all' } }, 'ICO_Chan_doan_backup.pdf') },
  'bk-diag-xlsx': { label: 'Chẩn đoán lỗi backup (Excel)', run: () => api.backup.diagnoseXlsx.download({ query: { server: rptOpt('bk.server', 'all') || 'all' } }, 'ICO_Chan_doan_backup.xlsx') },
  'bk-flex-pdf': { label: 'Flex Appliance (PDF)', run: () => api.backup.flexPdf.download({}, 'ICO_Flex_Appliance.pdf') },
  'bk-flex-xlsx': { label: 'Flex Appliance (Excel)', run: () => api.backup.flexXlsx.download({}, 'ICO_Flex_Appliance.xlsx') },
  'dr-pdf': { label: 'Khôi phục & DR (PDF)', run: () => api.dr.reportPdf.download({}, 'ICO_Khoi_phuc_DR.pdf') },
  'dr-xlsx': { label: 'Khôi phục & DR (Excel)', run: () => api.dr.reportXlsx.download({}, 'ICO_Khoi_phuc_DR.xlsx') },
  'outage-pdf': { label: 'Mô phỏng sự cố (PDF)', run: () => rptOutage('pdf') },
  'outage-xlsx': { label: 'Mô phỏng sự cố (Excel)', run: () => rptOutage('xlsx') },
  'sb-pdf': { label: 'Chi phí hạ tầng theo hệ thống (PDF)', run: () => rptShowback('pdf') },
  'sb-xlsx': { label: 'Chi phí hạ tầng theo hệ thống (Excel)', run: () => rptShowback('xlsx') },
  'hw-pdf': { label: 'Phần cứng máy chủ (PDF)', run: () => api.hardware.reportPdf.download({ query: rptHwQuery() }, 'ICO_Suc_khoe_phan_cung.pdf') },
  'hw-xlsx': { label: 'Phần cứng máy chủ (Excel)', run: () => api.hardware.reportXlsx.download({ query: rptHwQuery() }, 'ICO_Suc_khoe_phan_cung.xlsx') },
  'rn-portfolio-xlsx': { label: 'Danh mục dự án (Excel)', run: () => api.spendRenovations.portfolioXlsx.download({ query: { kind: rptOpt('rnp.kind', ''), state: rptOpt('rnp.state', 'all') } }, 'danh-muc-du-an.xlsx') },
  'rc-xlsx': { label: 'Dọn rác hệ thống (Excel)', run: () => api.showback.reclaimXlsx.download({}, 'ICO_Don_rac_he_thong.xlsx') },
  'vp-pdf': { label: 'Kế hoạch tối ưu VM (PDF)', run: () => api.contention.planPdf.download({}, 'ICO_Ke_hoach_toi_uu_VM.pdf') },
  'vp-xlsx': { label: 'Kế hoạch tối ưu VM (Excel)', run: () => api.contention.planXlsx.download({}, 'ICO_Ke_hoach_toi_uu_VM.xlsx') },
  'ep-pdf': { label: 'Bảo vệ endpoint (PDF)', run: () => api.endpoint.reportPdf.download({}, 'ICO_Bao_ve_endpoint.pdf') },
  'ep-xlsx': { label: 'Bảo vệ endpoint (Excel)', run: () => api.endpoint.reportXlsx.download({}, 'ICO_Bao_ve_endpoint.xlsx') },
  'ag-pdf-tech': { label: 'Tuân thủ agent — kỹ thuật (PDF)', run: () => api.agentCompliance.reportTechnical.download({}, 'ICO_Tuan_thu_agent_ky_thuat.pdf') },
  'ag-pdf-exec': { label: 'Tuân thủ agent — điều hành (PDF)', run: () => api.agentCompliance.reportExecutive.download({}, 'ICO_Tuan_thu_agent_dieu_hanh.pdf') },
  'ag-xlsx': { label: 'Tuân thủ agent (Excel)', run: () => api.agentCompliance.reportXlsx.download({}, 'ICO_Tuan_thu_agent.xlsx') },
  'xc-pdf': { label: 'Đối soát dữ liệu hạ tầng (PDF)', run: () => api.correlation.reportPdf.download({ query: rptXcQuery() }, 'ICO_Doi_soat_du_lieu.pdf') },
  'xc-xlsx': { label: 'Đối soát dữ liệu hạ tầng (Excel)', run: () => api.correlation.reportXlsx.download({ query: rptXcQuery() }, 'ICO_Doi_soat_du_lieu.xlsx') },
  'ci-xlsx': { label: 'Sổ CI (Excel)', run: () => {
    const p = new URLSearchParams({ status: rptOpt('ci.status', 'active') });
    if (rptOpt('ci.type', '')) p.set('type', rptOpt('ci.type', ''));
    return api.cmdb.ciExport.download({ query: p }, 'so-ci.xlsx');
  } },
  'sys-pdf': { label: 'VM theo hệ thống (PDF)', run: () => api.owners.reportPdf.download({}, 'vm-theo-he-thong.pdf') },
  'sys-xlsx': { label: 'VM theo hệ thống (Excel)', run: () => api.owners.reportXlsx.download({}, 'vm-theo-he-thong.xlsx') },
  'sys-export': { label: 'Hệ thống & Owner (Excel nhập lại được)', run: () => api.owners.exportXlsx.download({}, 'he-thong-owner.xlsx') },
  'annual-pdf': { label: 'Tổng kết nhu cầu năm & kế hoạch năm sau (PDF)', run: () => rptAnnual('pdf') },
  'provision-pdf': { label: 'Đối soát VM cấp mới (PDF)', run: () => rptProvision('pdf') },
  'provision-xlsx': { label: 'Đối soát VM cấp mới (Excel)', run: () => rptProvision('xlsx') },
  'annual-xlsx': { label: 'Tổng kết nhu cầu năm & kế hoạch năm sau (Excel)', run: () => rptAnnual('xlsx') },
  'rv-pdf': { label: 'Kết quả rà soát owner (PDF)', run: () => rptReview('pdf') },
  'rv-xlsx': { label: 'Kết quả rà soát owner (Excel)', run: () => rptReview('xlsx') },
};

async function rptRun(btn) {
  const action = RPT_ACTIONS[btn.dataset.report];
  if (!action) return;
  const label = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = 'Đang tạo…';
  let name;
  try { name = await action.run(btn); }
  finally { btn.disabled = false; btn.innerHTML = label; refreshIcons(); }
  if (reportArchiveOn()) await rptVerdict();      // the line "gần nhất" names the copy just saved
  return name;      // the file name, when the action is a plain download
}

/* A failed export says so on its own card, where the eyes are, with the way to try again. */
function rptCardError(btn, text) {
  const card = btn.closest('.report-card');
  card.querySelector('.rpt-err')?.remove();
  if (!text) return;
  card.insertAdjacentHTML('beforeend', `<div class="rpt-err field-error" role="alert"><span>${esc(text)}</span><button class="btn btn-secondary btn-sm" type="button">Thử lại</button></div>`);
  const row = card.querySelector('.rpt-err');
  row.querySelector('button').onclick = () => btn.click();
  row.scrollIntoView({ block: 'nearest' });
}

/* "Tìm báo cáo": every group is searched while something is typed, then the chosen group comes back. */
function rptFind() {
  const words = uiFold($('#rptFind').value).split(/\s+/).filter(Boolean);
  let found = 0;
  if (!words.length) rptApplyGroup(rptGroup);
  $$('#viewReports .rpt-group').forEach(sec => {
    let any = false;
    sec.querySelectorAll('.report-card').forEach(card => {
      const text = uiFold(`${card.querySelector('.report-card-title').textContent} ${card.querySelector('.report-card-desc')?.textContent || ''}`);
      const hit = words.every(w => text.includes(w));
      card.classList.toggle('rpt-miss', !hit);
      if (hit && rptCardOn(card)) { any = true; found += 1; }
    });
    if (words.length) sec.classList.toggle('hidden', !any);
  });
  // a search looks through every group: the chips say so
  const shown = words.length ? 'all' : rptGroup;
  $$('#rptFilter [data-rpt-group]').forEach(b => b.classList.toggle('active', b.dataset.rptGroup === shown));
  rptGroupPick(shown);
  if (words.length) $('#viewReports .rpt-scope').classList.remove('hidden');
  $('#rptFindMsg').textContent = words.length ? (found ? `${found} báo cáo khớp.` : 'Không báo cáo nào khớp.') : '';
}

/* ---------- multi-select ---------- */
function rptRenderBatch() {
  const bar = $('#rptBatch');
  if (!bar) return;
  bar.classList.toggle('is-on', rptState.batch);
  $('#viewReports').classList.toggle('rpt-batch-mode', rptState.batch);
  const t = bar.querySelector('[data-rpt-batch="toggle"]');
  if (t) t.classList.toggle('btn-primary', rptState.batch);
  $$('#viewReports [data-report]').forEach(b => {
    const on = rptState.picked.has(b.dataset.report);
    b.classList.toggle('rpt-picked', on);
    if (rptState.batch) b.setAttribute('aria-pressed', String(on)); else b.removeAttribute('aria-pressed');
  });
  $('#rptBatchHint')?.classList.toggle('hidden', !rptState.batch);
  const c = $('#rptBatchCount');
  if (c) c.textContent = `Đã chọn ${rptState.picked.size}`;
  const run = bar.querySelector('[data-rpt-batch="run"]'), n = rptState.picked.size;
  if (run) {
    run.disabled = !n;
    run.innerHTML = `<i data-lucide="download"></i>${n ? `Xuất ${n} báo cáo đã chọn` : 'Xuất báo cáo đã chọn'}`;
    refreshIcons();
  }
}

async function rptRunBatch() {
  const keys = $$('#viewReports [data-report]').map(b => b.dataset.report).filter((k, i, arr) => rptState.picked.has(k) && arr.indexOf(k) === i);
  if (!keys.length) { rptSetStatus('Chưa chọn báo cáo nào — bấm vào các nút PDF / Excel / CSV để chọn.', true); return; }
  const done = [], failed = [];
  for (const k of keys) {
    const btn = document.querySelector(`#viewReports [data-report="${k}"]`);
    rptSetStatus(`Đang xuất ${done.length + failed.length + 1}/${keys.length}: ${RPT_ACTIONS[k].label}…`);
    try { await rptRun(btn); done.push(RPT_ACTIONS[k].label); }
    catch (err) { failed.push(`${RPT_ACTIONS[k].label}: ${err.message || err}`); }
    await new Promise(r => setTimeout(r, 400));   // let the browser start each download
  }
  rptSetStatus(`Đã xuất ${done.length}/${keys.length} báo cáo.${failed.length ? ' Lỗi — ' + failed.join(' · ') : ''}`
    + (keys.length > 1 ? ' Nếu trình duyệt hỏi “cho phép tải nhiều tệp”, hãy chọn Cho phép.' : ''), failed.length > 0);
}

function bindReportsView() {
  const view = $('#viewReports');
  if (!view || view.dataset.rptBound) return;
  view.dataset.rptBound = '1';
  rptLoadOpts();
  view.addEventListener('change', e => { if (e.target.matches('[data-rpt-pick]')) rptApplyGroup(e.target.value); });
  view.addEventListener('input', e => { if (e.target.id === 'rptFind') rptFind(); });
  view.addEventListener('click', async e => {
    const chip = e.target.closest('#rptFilter [data-rpt-group]');
    if (chip) { $('#rptFind').value = ''; rptGroup = chip.dataset.rptGroup; rptFind(); return; }
    const sync = e.target.closest('[data-rpt-plan-sync]');
    if (sync) {
      rptPlanSync(true);
      $$('#viewReports [data-opt^="plan."]').forEach(el => { rptState.opts[el.dataset.opt] = el.value; });
      rptSaveOpts();
      return;
    }
    const bb = e.target.closest('[data-rpt-batch]');
    if (bb) {
      const a = bb.dataset.rptBatch;
      if (a === 'toggle') { rptState.batch = !rptState.batch; if (!rptState.batch) rptState.picked.clear(); }
      else if (a === 'clear') rptState.picked.clear();
      else if (a === 'run') { bb.disabled = true; try { await rptRunBatch(); } finally { bb.disabled = !rptState.picked.size; } }
      rptRenderBatch();
      return;
    }
    const btn = e.target.closest('[data-report]');
    if (!btn || btn.disabled) return;
    if (rptState.batch) {
      const k = btn.dataset.report;
      rptState.picked.has(k) ? rptState.picked.delete(k) : rptState.picked.add(k);
      rptRenderBatch();
      return;
    }
    rptSetStatus('');
    rptCardError(btn, '');
    try {
      await rptRun(btn);
    } catch (err) { rptCardError(btn, `Không xuất được ${RPT_ACTIONS[btn.dataset.report]?.label || 'báo cáo'}: ${err.message || err}`); }
    rptRenderState();
    uiRefocus(btn);      // disabling it dropped the focus
  });
  const remember = e => {
    const el = e.target.closest('[data-opt]');
    if (!el) return;
    rptState.opts[el.dataset.opt] = el.type === 'checkbox' ? el.checked : el.value;
    rptSaveOpts();
  };
  view.addEventListener('change', remember);
  view.addEventListener('input', remember);
  view.addEventListener('toggle', e => { if (e.target.matches('[data-rpt-lic-opts]') && e.target.open) rptLoadLicSnapshots(); }, true);
}

