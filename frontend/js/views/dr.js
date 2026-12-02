/* =========================================================
   Backup → Khôi phục & DR (ICO v2 G9d): per system (criticality → RPO, immutable copy, last restore drill), VCSA health and
   file-based backup, restore drill log. Data: /api/dr (dr/service.report — same as the PDF / Excel and Inbox).
   Drills: admin (server-checked).
   ========================================================= */
const drState = { q: '', data: null };
const DR_LV = (lv) => (lv === 'na' ? uiTag('không xác định') : uiLevelPill(lv));
const drDate = (iso) => (iso ? String(iso).slice(0, 10).split('-').reverse().join('/') : '—');

async function renderDrView() {
  const mount = $('#drMount');
  if (!mount) return;
  drBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('q')) drState.q = p.get('q');
  mount.innerHTML = uiLoading();
  try {
    drState.data = await apiCached('/dr', { onFresh: apiFreshRedraw(mount, renderDrView) });
    drRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

/* VCSA health words (vSphere appliance: green / yellow / orange / red) as the 4 levels, with the component in Vietnamese. */
const DR_HEALTH = { system: 'Hệ thống', storage: 'Lưu trữ', database: 'Cơ sở dữ liệu', swap: 'Swap', load: 'Tải', mem: 'Bộ nhớ' };
const DR_HEALTH_LV = { green: 'ok', yellow: 'warn', orange: 'warn', red: 'crit' };
function drHealth(h) {
  const items = Object.entries(h || {});
  if (!items.length) return '—';
  const bad = items.filter(([, v]) => DR_HEALTH_LV[v] !== 'ok');
  if (!bad.length) return `${uiLevelPill('ok')}<span class="muted-sub">${items.length} thành phần bình thường</span>`;
  return bad.map(([k, v]) => `<span class="dr-hl">${esc(DR_HEALTH[k] || k)} ${DR_HEALTH_LV[v] ? uiLevelPill(DR_HEALTH_LV[v]) : uiTag(v || 'không rõ')}</span>`).join('');
}
/* Backend reasons ("storage: vàng", "lần backup gần nhất lỗi") start with a capital and name components in Vietnamese. */
const drReason = (r) => { const t = String(r).replace(/^([a-z]+): /, (m, k) => (DR_HEALTH[k] ? `${DR_HEALTH[k]}: ` : m)); return t.charAt(0).toUpperCase() + t.slice(1); };
const drReasons = (list) => esc((list || []).map(drReason).join('; ') || '—');

/* The date control follows the browser locale (mm/dd/yyyy): the helper always states dd/mm/yyyy. */
const drOnHelp = (iso) => iso ? iso.split('-').reverse().join('/') : 'Chưa chọn ngày.';

function drSystemRow(s) {
  return `<tr class="infra-row" tabindex="0" data-dr-sys="${esc(s.id)}"><td>${DR_LV(s.level)}</td>
    <td><b>${esc(s.code)}</b><span class="muted-sub">${esc(s.name)}</span></td>
    <td class="num">${esc(s.criticality)}<span class="muted-sub">RPO ${uiNumber(s.rpoHours)} giờ</span></td>
    <td class="num">${uiNumber(s.protected)} / ${uiNumber(s.vms)}${s.overRpo ? `<span class="muted-sub">${uiNumber(s.overRpo)} quá RPO</span>` : ''}</td>
    <td class="num">${uiNumber(s.immutable)}</td>
    <td>${s.lastDrill ? `${drDate(s.lastDrill.on)}<span class="muted-sub">${esc(s.lastDrill.resultLabel)}${s.lastDrill.rtoMinutes !== null ? ` · RTO ${uiNumber(s.lastDrill.rtoMinutes)} phút` : ''}</span>` : '—'}</td>
    <td class="wrap">${drReasons(s.reasons)}</td></tr>`;
}

/* Verdict: worst level over systems and VCSA; the sentence counts what the KPI strip does not say together. */
function drVerdict(d) {
  const s = d.summary;
  if (!d.systems.length) return uiNote('Chưa có hệ thống mức 1–2 để đánh giá — tạo ở Danh mục → Hệ thống & Owner.');
  const lv = d.systems.concat(d.vcsa).reduce((w, r) => uiWorst(w, r.level), 'ok');
  const meta = `${fmtInt(s.systems)} hệ thống · ${fmtInt(s.critical)} mức 1–2`;
  const overRpo = d.systems.reduce((n, x) => n + (x.overRpo || 0), 0);
  const noBackup = d.systems.reduce((n, x) => n + Math.max(0, x.vms - x.protected), 0);
  const extra = [...(overRpo ? [`${fmtInt(overRpo)} VM quá RPO.`] : []), ...(noBackup ? [`${fmtInt(noBackup)} VM chưa có bản backup.`] : [])];
  if (lv === 'ok') return uiVerdict('ok', meta, 'Diễn tập còn hạn; VM có backup đều có bản immutable.', extra, 'Kết luận khôi phục và DR');
  const parts = [[s.drillDue, 'hệ thống mức 1–2 quá hạn hoặc chưa diễn tập khôi phục'], [s.noImmutable, 'hệ thống thiếu bản immutable'], [s.vcsaIssues, 'VCSA có vấn đề']]
    .filter(([n]) => n).map(([n, t]) => `${fmtInt(n)} ${t}`);
  const worst = d.systems.filter(x => x.level === lv).slice(0, 3).map(x => `${x.code}: ${x.reasons[0] ? drReason(x.reasons[0]) : 'Cần rà soát'}`);
  return uiVerdict(lv, meta, parts.length ? `${parts.join(', ')}.` : 'Có hệ thống chưa đạt RPO hoặc bản khôi phục — xem bảng theo hệ thống.', [...worst, ...extra], 'Kết luận khôi phục và DR');
}

function drRender(mount) {
  const d = drState.data, s = d.summary, admin = uiIsAdmin(), q = drState.q.toLowerCase();
  const systems = d.systems.filter(x => !q || [x.code, x.name].some(v => v.toLowerCase().includes(q)));
  const vcsa = d.vcsa.map(v => `<tr><td>${DR_LV(v.level)}</td><td><b>${esc(v.vcenterKey)}</b><span class="muted-sub">${esc(v.location || '')}</span></td>
      <td>${drHealth(v.health)}</td>
      <td>${v.lastJobAt ? `${uiDateTime(v.lastJobAt, 'short')}<span class="muted-sub">${esc(v.lastJobStatus || '')}</span>` : '—'}</td>
      <td class="wrap">${drReasons(v.reasons)}</td></tr>`).join('');
  const drills = d.drills.map(x => `<tr><td>${drDate(x.on)}</td><td>${uiSystemLink(x.systemId, x.system)}<span class="muted-sub">${esc(x.vm || '')}</span></td>
      <td>${esc(x.performedBy)}</td><td class="num">${x.rtoMinutes === null ? '—' : uiNumber(x.rtoMinutes)}</td><td>${uiTag(x.resultLabel)}</td>
      <td>${esc(x.evidence || '—')}</td><td>${admin ? `<button class="btn btn-ghost btn-sm" type="button" data-dr-del="${esc(x.id)}">Xoá</button>` : ''}</td></tr>`).join('');
  const due = d.systems.filter(x => x.drillDue && x.drillDaysLeft <= 60).sort((a, b) => a.drillDaysLeft - b.drillDaysLeft);
  // Same level as the "Theo hệ thống" table (the worst of drill, immutable copy and RPO); the drill date says why it is listed here.
  const dueRows = due.map(x => `<tr><td>${DR_LV(x.level)}</td>
      <td>${uiSystemLink(x.id, `${x.code} — ${x.name}`)}</td><td class="num">${esc(x.criticality)}</td><td>${x.lastDrill ? drDate(x.lastDrill.on) : 'Chưa diễn tập'}</td>
      <td>${!x.lastDrill ? 'Ngay' : drDate(x.drillDue)}<span class="muted-sub">${!x.lastDrill ? '' : x.drillDaysLeft < 0 ? `quá ${uiNumber(-x.drillDaysLeft)} ngày` : `còn ${uiNumber(x.drillDaysLeft)} ngày`}</span></td></tr>`).join('');
  const sysOpt = d.systems.map(x => `<option value="${esc(x.id)}">${esc(`${x.code} — ${x.name}`)}</option>`).join('');
  mount.innerHTML = `${drVerdict(d)}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Khôi phục &amp; DR</div>
      <p class="panel-sub">RPO theo mức quan trọng của hệ thống (${[1, 2, 3, 4].map(k => `mức ${k}: ${uiNumber(d.rpo[k])} giờ`).join(', ')} — sửa ở Cài đặt → Ngưỡng backup),
        bản backup khôi phục được trong catalog NetBackup 8 ngày gần nhất và bản trên storage immutable (WORM), diễn tập khôi phục (mức 1–2: tối thiểu 12 tháng / lần),
        sức khoẻ và backup của VCSA.</p></div>
      <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-dr-dl="pdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-dr-dl="xlsx"><i data-lucide="sheet"></i>Excel</button></div></div>
      ${uiKpiStrip([{ label: 'Hệ thống mức 1–2', value: uiNumber(s.critical), sub: `${uiNumber(s.systems)} hệ thống` },
        { label: 'Thiếu bản immutable', value: uiNumber(s.noImmutable) }, { label: 'Cần diễn tập', value: uiNumber(s.drillDue) },
        { label: 'VCSA có vấn đề', value: uiNumber(s.vcsaIssues), sub: `${uiNumber(s.catalogClients)} client trong catalog` }])}
      <div class="form-grid-aligned"><label class="field"><span>Tìm hệ thống</span><input type="search" data-dr-q value="${esc(drState.q)}" maxlength="120" placeholder="mã hoặc tên"></label></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Sắp đến hạn diễn tập</div>
      <p class="panel-sub">Hệ thống mức 1–2 có hạn diễn tập (12 tháng sau lần gần nhất) trong 60 ngày tới hoặc đã quá hạn.</p>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Tình trạng</th><th>Hệ thống</th><th class="num">Mức QT</th><th>Diễn tập gần nhất</th><th>Hạn</th></tr></thead>
        <tbody>${dueRows || uiEmptyRow(5, 'Không có hệ thống nào sắp đến hạn diễn tập.')}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo hệ thống</div><p class="panel-sub">Bấm một dòng để xem từng VM.</p>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>Hệ thống</th><th class="num">Mức QT</th><th class="num">VM có backup</th>
        <th class="num">Immutable</th><th>Diễn tập gần nhất</th><th>Lý do</th></tr></thead>
        <tbody>${systems.map(drSystemRow).join('') || uiEmptyRow(7, 'Chưa có hệ thống — tạo ở Danh mục → Hệ thống & Owner.')}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">VCSA — sức khoẻ và backup</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>vCenter</th><th>Sức khoẻ</th><th>Backup gần nhất</th><th>Lý do</th></tr></thead>
        <tbody>${vcsa || uiEmptyRow(5, 'Chưa đọc VCSA nào (mỗi 6 giờ một lần).')}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Sổ diễn tập khôi phục</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Ngày</th><th>Hệ thống · VM</th><th>Người thực hiện</th><th class="num">RTO (phút)</th>
        <th>Kết quả</th><th>Biên bản</th><th></th></tr></thead><tbody>${drills || uiEmptyRow(7, 'Chưa có lần diễn tập nào.')}</tbody></table></div>
      ${admin && d.systems.length ? `<div class="sp-h">Ghi lần diễn tập</div>
        <div class="form-grid-aligned"><label class="field"><span>Hệ thống</span><select id="drSys">${sysOpt}</select></label>
          <label class="field"><span>Ngày</span><input id="drOn" type="date" value="${new Date().toISOString().slice(0, 10)}"><span class="muted-sub field-help" id="drOnHelp">${drOnHelp(new Date().toISOString().slice(0, 10))}</span></label>
          <label class="field"><span>VM khôi phục</span><input id="drVm" maxlength="255"></label>
          <label class="field"><span>Người thực hiện</span><input id="drWho" maxlength="255"></label>
          <label class="field"><span>Bản backup dùng</span><input id="drRef" maxlength="255" placeholder="VD: bản 20/11 copy 2 (WORM)"></label>
          <label class="field"><span>RTO đo được (phút)</span><input id="drRto" inputmode="numeric"></label>
          <label class="field"><span>Kết quả</span><select id="drRes"><option value="ok">Đạt</option><option value="partial">Đạt một phần</option><option value="failed">Không đạt</option></select></label>
          <label class="field"><span>Biên bản</span><input id="drEv" maxlength="500" placeholder="số biên bản / link tài liệu"></label></div>
        <button class="btn btn-primary btn-sm" type="button" data-dr-add>Lưu lần diễn tập</button>` : ''}</section>`;
  refreshIcons();
  drFill();
}

function drSystemDialog(id) {
  const s = drState.data.systems.find(x => String(x.id) === String(id));
  if (!s) return;
  uiPanelDialog(`${esc(s.code)} — ${esc(s.name)}`, drVmTable(s), '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
}

function drVmTable(s) {
  return `<p class="muted-sub">Mức quan trọng ${esc(s.criticality)} · RPO ${uiNumber(s.rpoHours)} giờ${s.reasons.length ? ' · ' + drReasons(s.reasons) : ''}</p>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>VM</th><th>Backup khôi phục được</th><th class="num">Số bản</th><th>Immutable</th></tr></thead>
    <tbody>${s.vmRows.map(v => `<tr><td>${uiEntityLink('vm', v.vm, v.vcenterKey, false)} <span class="muted-sub mono sr-inline">${esc(v.ip || '—')}</span></td>
      <td>${v.lastBackupAt ? `${uiDateTime(v.lastBackupAt, 'short')}<span class="muted-sub">cách đây ${uiNumber(v.hoursSince, 1)} giờ${v.hoursSince > s.rpoHours ? ' — quá RPO' : ''}</span>` : `${uiLevelPill('bad')}<span class="muted-sub">Không có trong catalog</span>`}</td>
      <td class="num">${uiNumber(v.copies)}</td><td>${v.immutable ? uiTag('WORM') : (v.lastBackupAt ? uiPill('warn', 'THEO DÕI', 'Không có bản bất biến') : '—')}</td></tr>`).join('') || uiEmptyRow(4, 'Hệ thống chưa có VM.')}</tbody></table></div>`;
}

/* Hệ thống & Owner → system dialog: the DR block of that system (Backup module on). */
async function drIntoSystemDialog(id) {
  if (!featureOn('backup')) return;
  try {
    const d = await apiRequest('/dr');
    const s = d.systems.find(x => x.id === id);
    const host = $('#spDialogBody .sp-dialog-body');
    if (s && host) host.insertAdjacentHTML('beforeend', `<div class="sp-h">Khôi phục &amp; DR ${DR_LV(s.level)}</div>${drVmTable(s)}`);
  } catch (err) { /* DR block is optional on this dialog */ }
}

/* Drill form defaults from the page data: the member VM with the newest backup. Only fields that are empty or still hold
   the previous default are replaced, so typed text stays. */
function drFill() {
  const sel = $('#drSys');
  if (!sel || !drState.data) return;
  const s = drState.data.systems.find(x => String(x.id) === sel.value);
  const best = ((s && s.vmRows) || []).filter(r => r.lastBackupAt).sort((a, b) => b.lastBackupAt.localeCompare(a.lastBackupAt))[0];
  const val = { drVm: best ? best.vm : '', drRef: best ? `bản ${drDate(best.lastBackupAt)} (${best.copies} copy)` : '' };
  for (const [id, v] of Object.entries(val)) {
    const el = $(`#${id}`);
    if (el && (!el.value || el.value === el.dataset.auto)) { el.value = v; el.dataset.auto = v; }
  }
}

function drBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const redraw = (d) => { drState.data = d; drRender(mount); };
  mount.addEventListener('change', (e) => {
    if (e.target.closest('#drSys')) drFill();
    if (e.target.id === 'drOn') $('#drOnHelp').textContent = drOnHelp(e.target.value);
  });
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-dr-q]')) return;
    drState.q = e.target.value.trim();
    clearTimeout(drBind.t);
    drBind.t = setTimeout(() => { const pos = e.target.selectionStart; drRender(mount); const el = mount.querySelector('[data-dr-q]'); el.focus(); el.setSelectionRange(pos, pos); }, 300);
  });
  const open = (e) => { const r = e.target.closest('[data-dr-sys]'); if (r && !e.target.closest('a')) drSystemDialog(r.dataset.drSys); };
  mount.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(e); });
  mount.addEventListener('click', async (e) => {
    open(e);
    const dl = e.target.closest('[data-dr-dl]');
    try {
      if (dl) return uiDownload(`${API_BASE}/dr/report.${dl.dataset.drDl}`, { method: 'GET' }, `ICO_Khoi_phuc_DR.${dl.dataset.drDl}`);
      if (e.target.closest('[data-dr-add]')) {
        return redraw(await apiRequest('/dr/drills', { method: 'POST', body: JSON.stringify({
          systemId: Number($('#drSys').value), on: $('#drOn').value, vm: $('#drVm').value, performedBy: $('#drWho').value, backupRef: $('#drRef').value,
          rtoMinutes: $('#drRto').value.trim(), result: $('#drRes').value, evidence: $('#drEv').value }) }));
      }
      const del = e.target.closest('[data-dr-del]');
      if (del && await uiConfirm('Xoá lần diễn tập này khỏi sổ?')) return redraw(await apiRequest(`/dr/drills/${encodeURIComponent(del.dataset.drDel)}`, { method: 'DELETE' }));
    } catch (err) { uiAlert(err.message); }
    return null;
  });
}
