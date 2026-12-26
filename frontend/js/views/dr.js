/* =========================================================
   Backup → Khôi phục & DR (ICO v2 G9d): per system (criticality → RPO, immutable copy, last restore drill), VCSA health and
   file-based backup, restore drill log. Data: dr (dr/service.report — same as the PDF / Excel and Inbox).
   Drills: admin (server-checked).
   ========================================================= */
const drState = { q: '', issues: false, sel: '', data: null };
const DR_LV = (lv) => (lv === 'na' ? uiTag('không xác định') : uiLevelPill(lv));

async function renderDrView() {
  const mount = $('#drMount');
  if (!mount) return;
  drBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('q')) drState.q = p.get('q');
  if (p.has('sys')) drState.sel = p.get('sys');
  if (p.has('issues')) drState.issues = true;
  const keep = uiSheetKeep(mount);
  mount.innerHTML = uiLoading();
  try {
    drState.data = await api.dr.report({ cache: { onFresh: apiFreshRedraw(mount, renderDrView) } });
    drRender(mount, p.has('sys'), keep);
  } catch (err) { mount.innerHTML = uiError(err.message, 'data-dr-retry', '', 'Không tải được Khôi phục & DR'); }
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
/* Backend reasons ("storage: vàng", "lần backup gần nhất lỗi") as sentences with Vietnamese component names. */
const drReason = (r) => { const t = String(r).replace(/^([a-z]+): (đỏ|cam|vàng)$/, (m, k, c) => (DR_HEALTH[k] ? `thành phần ${DR_HEALTH[k]} của VCSA đang báo ${c}` : m)); return t.charAt(0).toUpperCase() + t.slice(1); };
const drReasons = (list) => esc((list || []).map(drReason).join('; ') || '—');

/* VMs whose last good job and newest catalog image disagree (same check as Client & RPO); only VMs with an image are compared. */
const drGaps = (s) => (s.vmRows || []).filter(drGap);
/* No good job in the last 30 days is a late backup (RPO), not a mismatch. */
function drGap(v) { return !v.lastSuccessAt ? '' : bkCatalogGap({ lastSuccessAt: v.lastSuccessAt, catalogAt: v.lastBackupAt }); }

function drSystemRow(s, i) {
  return `<li class="hm-row" role="option" id="dr-r-${i}" data-dr-sys="${esc(s.id)}" aria-selected="${drState.sel === String(s.id)}">
    <span class="hm-lv lv-${esc(s.level)}" aria-hidden="true"></span><span class="hm-t">${esc(s.code)} <span class="muted-sub">${esc(s.name)}</span></span>
    <span class="hm-r"><b>Quan trọng mức ${esc(s.criticality)}</b>RPO ${uiNumber(s.rpoHours)} giờ${s.level === 'ok' ? uiRowLevel('ok') : ` · ${uiRowLevel(s.level)}`}</span>
    <span class="hm-m">${uiNumber(s.protected)} / ${uiNumber(s.vms)} VM có backup${s.overRpo ? ` · ${uiNumber(s.overRpo)} quá RPO` : ''}${drGaps(s).length ? ` · ${uiNumber(drGaps(s).length)} lệch job và catalog` : ''}
      <span class="muted-sub">${s.lastDrill ? `Diễn tập ${uiDate(s.lastDrill.on)} (${esc(s.lastDrill.resultLabel)})` : 'Chưa diễn tập'}${s.reasons.length ? ` · ${esc(drReason(s.reasons[0]))}${s.reasons.length > 1 ? ` (+${uiNumber(s.reasons.length - 1)})` : ''}` : ''}</span></span></li>`;
}

/* Verdict: worst level over systems and VCSA; the sentence counts what the KPI strip does not say together. */
function drVerdict(d) {
  const s = d.summary;
  if (!d.systems.length) return uiNote('Chưa có hệ thống mức 1–2 để đánh giá — tạo ở Tài sản & Tuân thủ → Hệ thống & Owner.');
  const lv = d.systems.concat(d.vcsa).reduce((w, r) => uiWorst(w, r.level), 'ok');
  const meta = `${fmtInt(s.systems)} hệ thống · ${fmtInt(s.critical)} mức 1–2`;
  const overRpo = d.systems.reduce((n, x) => n + (x.overRpo || 0), 0);
  const noBackup = d.systems.reduce((n, x) => n + Math.max(0, x.vms - x.protected), 0);
  const gaps = d.systems.reduce((n, x) => n + drGaps(x).length, 0);
  const extra = [...(gaps ? [`${fmtInt(gaps)} VM có job và catalog không khớp: kiểm tra trên NetBackup trước khi dựa vào bản đó để khôi phục.`] : []), ...(overRpo ? [`${fmtInt(overRpo)} VM quá RPO.`] : []), ...(noBackup ? [`${fmtInt(noBackup)} VM chưa có bản backup.`] : [])];
  if (lv === 'ok') return uiVerdict('ok', meta, 'Diễn tập còn hạn; VM có backup đều có bản immutable.', extra, 'Kết luận khôi phục và DR');
  const parts = [[s.drillDue, 'hệ thống mức 1–2 cần diễn tập khôi phục (quá hạn, không đạt hoặc chưa có)'], [s.noImmutable, 'hệ thống thiếu bản immutable'], [s.vcsaIssues, 'VCSA có vấn đề']]
    .filter(([n]) => n).map(([n, t]) => `${fmtInt(n)} ${t}`);
  const worst = d.systems.filter(x => x.level === lv).slice(0, 3).map(x => `${x.code}: ${x.reasons[0] ? drReason(x.reasons[0]) : 'Cần rà soát'}`);
  return uiVerdict(lv, meta, parts.length ? `${parts.join(', ')}.` : 'Có hệ thống chưa đạt RPO hoặc bản khôi phục — xem bảng theo hệ thống.', [...worst, ...extra], 'Kết luận khôi phục và DR');
}

/* The systems the list shows: filtered, worst first (the wide screen opens it). */
function drListed() {
  const q = drState.q.toLowerCase();
  const hit = (x) => [x.code, x.name, ...(x.vmRows || []).flatMap(v => [v.vm, v.ip])].some(v => String(v || '').toLowerCase().includes(q));
  return drState.data.systems.filter(x => (!q || hit(x)) && (!drState.issues || x.level !== 'ok'))
    .sort((a, b) => uiLevelCmp(a.level, b.level) || a.criticality - b.criticality);
}

async function drExportList(btn) {
  await uiExportList({ btn, filename: 'ICO_Khoi_phuc_DR_he_thong', title: 'Khôi phục & DR theo hệ thống',
    cols: [{ key: 'code', label: 'Mã hệ thống' }, { key: 'name', label: 'Tên hệ thống' }, { key: 'criticality', label: 'Mức quan trọng', fmt: 'int' }, { key: 'rpo', label: 'RPO (giờ)', fmt: 'num1' },
      { key: 'level', label: 'Trạng thái' }, { key: 'vms', label: 'VM', fmt: 'int' }, { key: 'protected', label: 'VM có backup', fmt: 'int' }, { key: 'overRpo', label: 'VM quá RPO', fmt: 'int' },
      { key: 'drill', label: 'Diễn tập gần nhất' }, { key: 'reasons', label: 'Lý do' }],
    rows: drListed().map(x => ({ code: x.code, name: x.name, criticality: x.criticality, rpo: x.rpoHours, level: uiLevelText(x.level), vms: x.vms, protected: x.protected, overRpo: x.overRpo || 0,
      drill: x.lastDrill ? `${uiDate(x.lastDrill.on)} (${x.lastDrill.resultLabel})` : 'Chưa diễn tập', reasons: x.reasons.map(drReason).join('; ') })),
    notes: [['Tìm', drState.q], ['Chỉ mục cần xử lý', drState.issues && 'Có']] });
}

/* deep: a ?sys= link opens the detail (phones: the sheet); keep: puts back a sheet that was open before the redraw. */
function drRender(mount, deep, keep) {
  uiSetHashParams({ q: drState.q, issues: drState.issues ? '1' : '' });
  const d = drState.data, s = d.summary, admin = uiCanEdit('backup'), systems = drListed();
  const vcsa = d.vcsa.map(v => `<tr><td>${DR_LV(v.level)}</td><td><b>${esc(v.vcenterKey)}</b><span class="muted-sub">${esc(v.location || '')}</span></td>
      <td>${drHealth(v.health)}</td>
      <td>${v.lastJobAt ? `${uiDateTime(v.lastJobAt, 'short')}<span class="muted-sub">${esc({ SUCCEEDED: 'Thành công', FAILED: 'Lỗi', INPROGRESS: 'Đang chạy' }[v.lastJobStatus] || v.lastJobStatus || '')}</span>` : '—'}</td>
      <td class="wrap">${drReasons(v.reasons)}</td></tr>`).join('');
  const drills = d.drills.map(x => `<tr><td data-v="${esc(x.on)}">${uiDate(x.on)}</td><td><div>${uiSystemLink(x.systemId, x.system)}<span class="muted-sub">${esc(x.vm || '')}</span></div></td>
      <td>${esc(x.performedBy)}</td><td class="num">${x.rtoMinutes === null ? '—' : uiNumber(x.rtoMinutes)}</td><td>${uiTag(x.resultLabel)}</td>
      <td>${esc(x.evidence || '—')}</td><td class="stack-actions">${admin ? `<button class="btn btn-secondary btn-sm" type="button" data-dr-edit="${esc(x.id)}" aria-label="Sửa diễn tập ${esc(x.system)} ngày ${uiDate(x.on)}">Sửa</button><button class="btn btn-secondary btn-sm" type="button" data-dr-del="${esc(x.id)}" aria-label="Xoá diễn tập ${esc(x.system)} ngày ${uiDate(x.on)}">Xoá</button>` : ''}</td></tr>`).join('');
  const due = d.systems.filter(x => x.drillDue && x.drillDaysLeft <= 60).sort((a, b) => a.drillDaysLeft - b.drillDaysLeft);
  // Same level as the "Theo hệ thống" table (the worst of drill, immutable copy and RPO); the drill date says why it is listed here.
  const dueRows = due.map(x => `<tr><td>${DR_LV(x.level)}</td>
      <td>${uiSystemLink(x.id, `${x.code} — ${x.name}`)}</td><td class="num">${esc(x.criticality)}</td><td>${x.lastDrill ? uiDate(x.lastDrill.on) : 'Chưa diễn tập'}</td>
      <td data-v="${esc(x.lastDrill ? x.drillDue : '0')}">${!x.lastDrill || x.lastDrill.result === 'failed' ? 'Ngay' : uiDate(x.drillDue)}<span class="muted-sub">${!x.lastDrill ? '' : x.lastDrill.result === 'failed' ? 'lần gần nhất không đạt' : x.drillDaysLeft < 0 ? `quá ${uiNumber(-x.drillDaysLeft)} ngày` : `còn ${uiNumber(x.drillDaysLeft)} ngày`}</span></td></tr>`).join('');
  mount.innerHTML = `${uiListPage({ verdict: drVerdict(d), title: 'Theo hệ thống', sub: 'Bấm một dòng để xem từng VM: backup gần nhất và bản immutable.',
      actions: uiMoreMenu([{ attr: 'data-dr-dl="pdf"', label: 'PDF' }, { attr: 'data-dr-dl="xlsx"', label: 'Excel' }], 'Báo cáo Khôi phục & DR', { text: 'Xuất báo cáo', icon: 'download' }),
      bar: uiListBar({ qAttr: 'data-dr-q', q: drState.q, placeholder: 'Hệ thống, VM hoặc IP', issuesAttr:'data-dr-issues', issues: drState.issues, extra: uiXlsxButton('data-dr-xlsx', systems.length) }),
      split: systems.length ? `<section class="hm-split hm-sheet cp-split" data-sel-param="sys" aria-label="Hệ thống"><div class="hm-list"><ul class="hm-rows" id="drList" role="listbox" tabindex="0" aria-label="Hệ thống">${systems.map(drSystemRow).join('')}</ul>
        <p class="hm-hint"><span>${uiNumber(systems.length)} hệ thống</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="drDetail" aria-live="polite">${uiEmpty('Chọn một hệ thống ở danh sách bên trái.')}</div></section>`
        : d.systems.length ? uiNoMatch(d.systems.length, 'data-dr-clear', 'hệ thống') : uiEmpty('Chưa có hệ thống — tạo ở Tài sản & Tuân thủ → Hệ thống & Owner.') })}
    <details class="chart-table"><summary>Cách tính</summary><p class="muted-sub">RPO theo mức quan trọng (${[1, 2, 3, 4].map(k => `mức ${k}: ${uiNumber(d.rpo[k])} giờ`).join(', ')}; sửa ở Cài đặt → Ngưỡng backup).
        Bản khôi phục được lấy từ catalog NetBackup 8 ngày gần nhất (${uiNumber(s.catalogClients)} client), so với job thành công gần nhất trong 30 ngày; diễn tập mức 1–2 tối thiểu 12 tháng / lần.</p></details>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Sắp đến hạn diễn tập</div>
      <p class="panel-sub">Hệ thống mức 1–2 có hạn diễn tập trong 60 ngày tới, đã quá hạn hoặc lần gần nhất không đạt.</p>
      <div class="table-scroll"><table class="data-table table-stack" data-ui-sort data-fold="3"><thead><tr><th>Tình trạng</th><th>Hệ thống</th><th class="num">Mức quan trọng</th><th>Diễn tập gần nhất</th><th>Hạn</th></tr></thead>
        <tbody>${bkCells(dueRows, ['', 'Hệ thống', 'Mức quan trọng', 'Diễn tập gần nhất', 'Hạn']) || uiEmptyRow(5, 'Không có hệ thống nào sắp đến hạn diễn tập.')}</tbody></table></div></section>
    ${drDisksHtml(d.disks)}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">VCSA — sức khoẻ và backup${uiInfo('VCSA (vCenter Server Appliance) là máy ảo chạy vCenter. Mất VCSA thì không quản trị được cluster, nên cần bản backup file-based mới.', 'VCSA')}</div>
      <div class="table-scroll"><table class="data-table table-stack table-stack-prose" data-ui-sort data-fold="3"><thead><tr><th>Mức</th><th>vCenter</th><th>Sức khoẻ</th><th>Backup gần nhất</th><th>Lý do</th></tr></thead>
        <tbody>${bkCells(vcsa, ['', 'vCenter', 'Sức khoẻ', 'Backup gần nhất', 'Lý do']) || uiEmptyRow(5, 'Chưa đọc VCSA nào (mỗi 6 giờ một lần).')}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Sổ diễn tập khôi phục</div>
      <div class="table-scroll" id="drLog"><table class="data-table table-stack" data-ui-sort data-fold="3"><thead><tr><th>Ngày</th><th>Hệ thống · VM</th><th>Người thực hiện</th><th class="num">RTO (phút)</th>
        <th>Kết quả</th><th>Biên bản</th><th data-nosort></th></tr></thead><tbody>${bkCells(drills, ['', 'Hệ thống · VM', 'Người thực hiện', 'RTO (phút)', 'Kết quả', 'Biên bản', '']) || uiEmptyRow(7, 'Chưa có lần diễn tập nào.')}</tbody></table></div>
</section>`;
  refreshIcons();
  if ($('#drList')) {      // a re-render (search, drill saved) keeps the open detail; a wide screen opens the first row when nothing is picked
    if (!deep) drState.sel = uiListPick('#drList', 'drSys', drState.sel);
    if (keep) keep();
    if (drState.sel) drSelect(drState.sel, !!deep);
    if (deep) uiRevealSplit(mount);
  }
}

/* Disks a VMware backup leaves out (dr/disks.py): no level on purpose, an application may back them up under another name. */
function drDisksHtml(d) {
  if (!d) return '';                          // answer of a pod from before this block, during a rollout
  const cols = ['', 'Hệ thống', 'Đĩa', 'GB', 'Policy', 'Kết luận'];
  const rows = d.rows.map(r => `<tr><td><div>${uiEntityLink('vm', r.vm, r.vcenterKey, false)}<span class="muted-sub mono">${esc(r.ip || '—')}</span></div></td>
      <td>${r.systemId ? uiSystemLink(r.systemId, r.system) : '—'}</td><td>${r.disks.map(x => `<div>${esc(x.name)} ${uiTag(x.why)}</div>`).join('')}</td>
      <td class="num" data-v="${esc(r.gb)}">${uiNumber(r.gb, 0)}</td><td class="wrap">${esc(r.policies.join(', ') || '—')}</td>
      <td class="wrap"><div>${uiTag(r.stateLabel)}<span class="muted-sub">${esc(r.note)}</span></div></td></tr>`).join('');
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Đĩa không nằm trong backup VMware</div>
      <p class="panel-sub">${esc(d.note)}</p>
      <div class="table-scroll"><table class="data-table table-stack table-stack-prose" data-ui-sort data-fold="3"><thead><tr><th>VM</th><th>Hệ thống</th><th>Đĩa</th><th class="num">GB</th><th>Policy</th><th>Kết luận</th></tr></thead>
        <tbody>${bkCells(rows, cols) || uiEmptyRow(6, 'Không thấy VM nào có đĩa nằm ngoài backup VMware.')}</tbody></table></div></section>`;
}

/* Select a system row: mark it, keep the deep link, show its VMs in the pane (phones: a full-screen sheet). */
function drSelect(id, open, focus) {
  drState.sel = String(id);
  uiListSelect('#drList', 'drSys', id, focus);
  uiSelHash({ sys: String(id) }, open);
  const s = drState.data.systems.find(x => String(x.id) === String(id)), box = $('#drDetail');
  if (!box) return;
  box.innerHTML = `${uiSheetBar('data-dr-back')}${s
    ? `${uiDetailHead(`${esc(s.code)} — ${esc(s.name)}`, `Quan trọng mức ${esc(s.criticality)} · RPO ${uiNumber(s.rpoHours)} giờ`,
        `${DR_LV(s.level)}${s.reasons.length ? ` <span class="muted-sub">${drReasons(s.reasons)}</span>` : ''}`)}${uiCanEdit('backup') ? `<p><button class="btn btn-primary btn-sm" type="button" data-dr-new="${esc(s.id)}"><i data-lucide="plus"></i>Ghi lần diễn tập</button></p>` : ''}${drVmTable(s, false)}` : uiNote('Hệ thống này không còn trong danh sách.')}`;
  refreshIcons();
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
}

/* lead: the system dialog has no head above the table, so the criticality / RPO line goes with it; the pane's head already says it. */
function drVmTable(s, lead = true) {
  return `${lead ? `<p class="muted-sub">Quan trọng mức ${esc(s.criticality)} · RPO ${uiNumber(s.rpoHours)} giờ${s.reasons.length ? ' · ' + drReasons(s.reasons) : ''}</p>` : ''}
    <div class="table-scroll"><table class="data-table"><thead><tr><th>VM</th><th>Backup · immutable${uiInfo('Immutable (WORM): bản backup không sửa, không xoá được trước khi hết hạn, kể cả bằng tài khoản quản trị. Cần để khôi phục sau ransomware.', 'Immutable')}</th></tr></thead>
    <tbody>${s.vmRows.map(v => `<tr><td>${uiEntityLink('vm', v.vm, v.vcenterKey, false)}<span class="muted-sub mono">${esc(v.ip || '—')}</span></td>
      <td>${v.lastBackupAt ? `${uiDateTime(v.lastBackupAt, 'short')}<span class="muted-sub">cách đây ${uiNumber(v.hoursSince, 1)} giờ · ${uiNumber(v.copies)} bản${v.hoursSince > s.rpoHours ? ' — quá RPO' : ''}</span>` : `${uiLevelPill('bad')}<span class="muted-sub">Không có trong catalog</span>`}
        ${v.immutable ? uiTag('WORM') : (v.lastBackupAt ? uiPill('warn', 'THEO DÕI', 'Không có bản bất biến') : '')}${drGap(v) ? `<span class="muted-sub">${uiPill('warn', UI_LEVELS.warn[1])} Job và catalog không khớp: ${esc(drGap(v))}</span>` : ''}</td></tr>`).join('') || uiEmptyRow(2, 'Hệ thống chưa có VM.')}</tbody></table></div>`;
}

/* Hệ thống & Owner → system pane: the DR block of system `id` from a DR report `d` ('' when it is not in it). */
function drSystemHtml(d, id) {
  const s = d.systems.find(x => x.id === id);
  return s ? `<div class="sp-h" role="heading" aria-level="4">Khôi phục &amp; DR ${DR_LV(s.level)}</div>${drVmTable(s)}` : '';
}

const drRefOf = (r) => (r && r.lastBackupAt ? `bản ${uiDate(r.lastBackupAt)} (${r.copies} copy)` : '');

/* Drill form of system `s`, in a dialog; VM and backup default to the member VM with the newest backup. `old` = correct that record. */
function drDrillForm(mount, s, old) {
  const best = old ? (s.vmRows || []).find(r => r.vm === old.vm) : (s.vmRows || []).filter(r => r.lastBackupAt).sort((a, b) => b.lastBackupAt.localeCompare(a.lastBackupAt))[0];
  const title = old ? 'Sửa lần diễn tập' : 'Ghi lần diễn tập';
  uiPanelDialog(`${title} — ${esc(s.code)}`, `<form id="drForm" novalidate>
    <p class="muted-sub">${esc(s.name)}</p>
    <div class="form-grid-aligned dr-form">
      <label class="field"><span>Ngày</span><input id="drOn" data-date required value="${uiTodayVn()}" max="${uiTodayVn()}"></label>
      <label class="field"><span>Người thực hiện</span><input id="drWho" name="performedBy" maxlength="255" required></label>
      <label class="field"><span>VM khôi phục</span><select id="drVm" name="vm"><option value="">Không ghi VM</option>${[...new Set((s.vmRows || []).map(r => r.vm))].sort().map(v => `<option value="${esc(v)}"${best && v === best.vm ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></label>
      <label class="field"><span>Bản backup dùng</span><input id="drRef" maxlength="255" value="${esc(drRefOf(best))}" placeholder="VD: bản 20/11 copy 2 (WORM)"></label>
      <label class="field"><span>RTO đo được (phút)</span><input id="drRto" type="number" inputmode="numeric" min="0" max="43200" step="1"></label>
      <label class="field"><span>Kết quả</span><select id="drRes" required><option value="">Chọn kết quả</option><option value="ok">Đạt</option><option value="partial">Đạt một phần</option><option value="failed">Không đạt</option></select></label>
      <label class="field"><span>Biên bản</span><input id="drEv" maxlength="500" placeholder="số biên bản / link tài liệu"></label>
    </div></form>`, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="drForm">${old ? 'Lưu thay đổi' : 'Lưu lần diễn tập'}</button>`);
  const form = $('#drForm');
  if (old) {
    const set = (id, v) => { const el = $(id); el.value = v ?? ''; if (el.tagName === 'SELECT' && v && el.value !== v) { el.add(new Option(v, v)); el.value = v; } };
    set('#drWho', old.performedBy); set('#drVm', old.vm); set('#drRef', old.backupRef); set('#drRto', old.rtoMinutes); set('#drRes', old.result); set('#drEv', old.evidence);
    $('#drOn').value = old.on; $('#drOn').dispatchEvent(new Event('change', { bubbles: true }));
  }
  $('#drWho').focus();
  $('#drVm').addEventListener('change', () => { $('#drRef').value = drRefOf((s.vmRows || []).find(r => r.vm === $('#drVm').value)); });
  // a pass needs a measured RTO and minutes; a pass recorded without them keeps its gaps while its day stays (the server decides the same way)
  const proof = () => {
    const asWas = old?.result === 'ok' && $('#drOn').value === old.on;
    for (const [el, had] of [[$('#drRto'), old?.rtoMinutes], [$('#drEv'), old?.evidence]]) {
      el.required = $('#drRes').value === 'ok' && !(asWas && !had);
      if (el.type === 'number') el.min = el.required ? '1' : '0';
      if (el.getAttribute('aria-invalid') === 'true') uiFieldCheck(el);
    }
  };
  $('#drRes').addEventListener('change', proof); $('#drOn').addEventListener('change', proof); proof();
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!uiFormValid(form)) return;
    const btn = $('#spDialog [type="submit"]');
    btn.disabled = true;
    try {
      const body = { systemId: s.id, on: $('#drOn').value, vm: $('#drVm').value, performedBy: $('#drWho').value, backupRef: $('#drRef').value,
        rtoMinutes: $('#drRto').value.trim(), result: $('#drRes').value, evidence: $('#drEv').value, note: old?.note || '' };
      const d = old ? await api.dr.editDrill(old.id, { body }) : await api.dr.addDrill({ body });
      $('#spDialog').close();
      drState.data = d; drRender(mount); drFocusNew(mount, s.id);
      uiToast(old ? `Đã sửa diễn tập ${s.code}` : `Đã ghi diễn tập ${s.code}`, { undo: async () => {
        drState.data = old ? await api.dr.restoreDrill(old.id) : await api.dr.deleteDrill(d.addedId); drRender(mount); drFocusNew(mount, s.id);
      } });
    } catch (err) {
      if (!uiFieldError(form, err)) uiSetStatus('#spDialogMsg', err.message, 'error');
    } finally { btn.disabled = false; }
  });
}
const drFocusNew = (mount, id) => (mount.querySelector(`[data-dr-new="${id}"]`) || mount.querySelector('#drList'))?.focus();

function drBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const redraw = (d) => { drState.data = d; drRender(mount); };
  mount.addEventListener('change', (e) => {
    if (e.target.closest('[data-dr-issues]')) { drState.issues = e.target.checked; drRender(mount); }
  });
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-dr-q]')) return;
    drState.q = e.target.value.trim();
    clearTimeout(drBind.t);
    drBind.t = setTimeout(() => { const pos = e.target.selectionStart; drRender(mount); const el = mount.querySelector('[data-dr-q]'); el.focus(); el.setSelectionRange(pos, pos); }, 300);
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#drList')) uiListKeys(e, 'drSys', drState.sel, (k) => drSelect(k, false, true), () => uiFocusDetail('#drDetail'));
  });
  mount.addEventListener('click', async (e) => {
    if (e.target.closest('[data-dr-retry]')) { renderDrView(); return; }
    if (e.target.closest('[data-dr-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const sys = e.target.closest('[data-dr-sys]');
    if (sys && !e.target.closest('a')) drSelect(sys.dataset.drSys, true);
    const dl = e.target.closest('[data-dr-dl]'), xl = e.target.closest('[data-dr-xlsx]');
    if (xl) { drExportList(xl); return; }
    const add = e.target.closest('[data-dr-new]');
    if (add) { drDrillForm(mount, drState.data.systems.find(x => String(x.id) === add.dataset.drNew)); return; }
    if (e.target.closest('[data-dr-clear]')) { drState.q = ''; drState.issues = false; drRender(mount); mount.querySelector('[data-dr-q]')?.focus(); return; }
    const del = e.target.closest('[data-dr-del]'), edit = e.target.closest('[data-dr-edit]');
    if (edit) {
      const x = drState.data.drills.find(r => String(r.id) === edit.dataset.drEdit), s = drState.data.systems.find(y => y.id === x.systemId);
      if (s) drDrillForm(mount, s, x); else uiFail('Chưa sửa được lần diễn tập', new Error('Hệ thống của lần diễn tập này không còn hoạt động hoặc ngoài bộ lọc Owner.'));
      return;
    }
    try {
      if (dl) return ({ pdf: api.dr.reportPdf, xlsx: api.dr.reportXlsx })[dl.dataset.drDl].download(undefined, `ICO_Khoi_phuc_DR.${dl.dataset.drDl}`);
      if (del) {
        const x = drState.data.drills.find(r => String(r.id) === del.dataset.drDel);
        if (!await uiConfirm(`Xoá lần diễn tập ${x.system} ngày ${uiDate(x.on)} (VM ${x.vm || 'không ghi'}, ${x.resultLabel}, người thực hiện ${x.performedBy}) khỏi sổ? Đây là bằng chứng diễn tập; ghi sai thì bấm Sửa.`, { title: 'Xoá bằng chứng diễn tập', okLabel: 'Xoá lần diễn tập' })) return null;
        redraw(await api.dr.deleteDrill(del.dataset.drDel));
        uiToast(`Đã xoá lần diễn tập ${x.system} ngày ${uiDate(x.on)}`, { undo: async () => redraw(await api.dr.restoreDrill(x.id)) });
        const log = mount.querySelector('#drLog'); if (log) { log.tabIndex = -1; log.focus(); }
      }
    } catch (err) { uiFail(dl ? 'Chưa tải được báo cáo' : 'Chưa xoá được lần diễn tập', err); }
    return null;
  });
}
