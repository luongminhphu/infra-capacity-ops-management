/* =========================================================
   Quy hoạch → Mô phỏng sự cố (#/simulate/outage?t=<mục tiêu>&t=…) + Cài đặt → Đối soát & mô phỏng → site & storage unit.
   Số liệu từ outage (outage/service.py) — cùng query cho trang, PDF, Excel. Địa chỉ giữ mục tiêu và giả định để chia sẻ.
   ========================================================= */
const OUT_STATES = [['ha', 'Tự chạy lại (HA)'], ['restore_local', 'Khôi phục tại site'], ['restore_dr', 'Khôi phục sang site dự phòng'],
  ['wait_repair', 'Chờ sửa hạ tầng'], ['lost', 'Mất hẳn']];
const OUT_STATE_TEXT = Object.fromEntries(OUT_STATES);
const OUT_BACKUP_STATES = ['restore_local', 'restore_dr', 'lost'];
const OUT_NUMS = [['haRestartMin', 'HA khởi động lại (phút)', 0, 240, 'any'], ['restoreMBps', 'Tốc độ khôi phục (MB/s)', 1, 10000, 'any'],
  ['streams', 'Luồng song song', 1, 64, 1], ['repairHours', 'Thời gian sửa (giờ)', 1, 2160, 'any']];
const OUT_ASSUMED = { assumedRestorePoints: '{} VM dùng bản sao lưu có vị trí giả định', imagesNoUnitInfo: '{} bản sao lưu không rõ storage unit',
  unitsUnknownLocation: '{} storage unit chưa khai báo vị trí', haUnknown: '{} VM thuộc cluster chưa rõ HA', ambiguousClients: '{} VM trùng client backup' };
const OUT_VM_CAP = 300;
const outState = { targets: [], opts: {}, options: null, data: null, state: '', chart: null, seq: 0 };

const outHours = (min) => uiNumber(uiBlank(min) ? null : min / 60, 1);
const outStopped = (d) => Object.values(d.kpi.vmStates).reduce((a, b) => a + b, 0);
const outStates = () => OUT_STATES.filter(([k]) => outBackup() || !OUT_BACKUP_STATES.includes(k));
const outBackup = () => featureOn('backup');
const outParams = () => {                                  // targets + assumptions of the address
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  const opts = {};
  [...OUT_NUMS.map(n => n[0]), 'rto', 'haUnknown'].forEach(k => { if (q.get(k)) opts[k] = q.get(k); });
  return { targets: q.getAll('t'), opts };
};
const outQuery = (targets, opts) => {
  const q = new URLSearchParams();
  targets.forEach(t => q.append('t', t));
  Object.entries(opts).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) q.set(k, v); });
  return q;
};
const outLink = (target) => `#/simulate/outage?${outQuery([target], {})}`;      // used by what-if and the entity card

async function renderOutageView() {
  const mount = $('#outageMount');
  if (!mount) return;
  // back from another page through the menu (an address without targets): the last run of this visit, not an empty page
  if (outState.last && !outParams().targets.length) history.replaceState(null, '', outState.last);
  const seq = ++outState.seq;
  const p = outParams();
  outState.targets = p.targets;
  outState.opts = p.opts;
  outState.state = uiHashParams().get('state') || '';
  mount.innerHTML = uiLoading();
  try { if (!outState.options) outState.options = (await api.outage.targets()).items; }
  catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (seq !== outState.seq) return;
  mount.innerHTML = `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Mô phỏng sự cố</div>
      <p class="panel-sub">Chọn thứ ngừng hoạt động (site, cluster, host, datastore, mảng storage): VM nào dừng, bao lâu chạy lại, hệ thống nào vượt RTO.
        Chỉ đọc dữ liệu đã đồng bộ, không tác động hạ tầng.</p></div></div>
      <div class="out-bar">${outTargetSelect()}
        <button class="btn btn-primary" type="button" data-out-run${p.targets.length ? '' : ' disabled'}><i data-lucide="play"></i>Chạy mô phỏng</button>
        <span class="src-spacer"></span>
        <button class="btn btn-secondary btn-sm" type="button" data-out-dl="pdf" disabled><i data-lucide="file-text"></i>Xuất PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-out-dl="xlsx" disabled><i data-lucide="sheet"></i>Xuất Excel</button></div>
      <details class="out-assume" id="outAssume"><summary><i data-lucide="sliders-horizontal"></i>Giả định <span class="muted-sub" id="outSum">${esc(outAssumeText(p.opts))}</span></summary>
        <div class="form-grid-aligned out-grid">${OUT_NUMS.map(([k, label, min, max, step]) => `<label class="field"><span>${esc(label)}</span>
          <input type="number" min="${min}" max="${max}" step="${step}" data-out-opt="${k}" value="${esc(p.opts[k] || '')}" placeholder="${k === 'restoreMBps' ? 'tự suy' : ''}"></label>`).join('')}
          <label class="field"><span>RTO mức 1–4 (giờ)</span><input data-out-opt="rto" maxlength="40" pattern="[0-9.,\\s]*" value="${esc(p.opts.rto || '')}" placeholder="4,8,24,72"></label>
          <label class="field"><span>Cluster chưa rõ HA</span><select data-out-opt="haUnknown">${[['', 'Theo dữ liệu'], ['assume_on', 'Coi là bật HA'], ['assume_off', 'Coi là tắt HA']]
            .map(([v, t]) => `<option value="${v}"${p.opts.haUnknown === v ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label></div>
        <p class="panel-sub" id="outUsed">Để trống để dùng giá trị mặc định; giá trị thực dùng hiện sau khi chạy.</p></details></section>
    <div id="outResult">${p.targets.length ? uiLoading('Đang mô phỏng…') : uiEmpty('Chọn một hay nhiều mục tiêu ở trên rồi bấm “Chạy mô phỏng”.')}</div>`;
  refreshIcons();
  if (p.targets.length) outRun(seq);
}

/* What the closed panel says: the assumptions changed from the defaults (or the ones the run used). */
const outAssumeText = (opts, used) => used ? `HA ${uiNumber(used.haRestartMin, 1)} phút · khôi phục ${uiNumber(used.restoreMBps, 1)} MB/s · ${uiNumber(used.streams)} luồng · sửa ${uiNumber(used.repairHours, 1)} giờ`
  : Object.keys(opts).length ? `${uiNumber(Object.keys(opts).length)} giá trị đã đổi` : 'giá trị mặc định';

function outTargetSelect() {
  const known = new Set(outState.options.map(o => o.id));
  const options = outState.options.map(o => ({ value: o.id, label: o.type === 'site' || o.type === 'vcenter' || o.type === 'array'
    ? `${o.group}: ${o.label}` : `${o.group.split(' · ')[0]} ${o.label} · ${o.group.split(' · ')[1] || ''}` }));
  return uiMultiSelect('outTargets', 'Mục tiêu', options, outState.targets.filter(t => known.has(t)), false, 'Chưa chọn');
}

function outCurrent() {
  const opts = {};
  $$('#outageMount [data-out-opt]').forEach(el => { if (el.value.trim()) opts[el.dataset.outOpt] = el.value.trim(); });
  return { targets: uiMultiValues('outTargets'), opts };
}

async function outRun(seq = outState.seq) {
  const box = $('#outResult');
  const { targets, opts } = outState;
  const dl = (on) => $$('#outageMount [data-out-dl]').forEach(b => { b.disabled = !on; delete b.dataset.staleLock; });
  dl(false);
  outState.sig = null;
  uiStale(box, false);
  let d;
  try { d = await api.outage.simulate({ query: outQuery(targets, opts) }); }
  catch (err) { if (seq === outState.seq && box) box.innerHTML = `<section class="panel">${uiError(err.message, 'data-out-run', '', 'Không chạy được mô phỏng')}</section>`; return; }
  if (seq !== outState.seq || !box) return;
  outState.data = d;
  dl(true);
  const u = $('#outUsed');
  if (u) u.textContent = `Đang dùng: HA ${uiNumber(d.params.haRestartMin, 1)} phút · khôi phục ${uiNumber(d.params.restoreMBps, 1)} MB/s (${d.params.restoreMBpsSource}) · ${uiNumber(d.params.streams)} luồng · `
    + `sửa phần cứng ${uiNumber(d.params.repairHours, 1)} giờ · RTO ${d.params.rto} giờ.`;
  $('#outSum').textContent = outAssumeText(opts, d.params);
  OUT_NUMS.forEach(([k]) => { const el = $(`#outageMount [data-out-opt="${k}"]`); if (el && !uiBlank(d.params[k])) el.placeholder = uiNumber(d.params[k], 1); });      // the default shows in the empty box
  box.innerHTML = outResultHtml(d);
  outDrawChart(d);
  refreshIcons();
  outState.sig = String(outQuery(targets, opts));
  if (location.hash.startsWith('#/simulate/outage?')) outState.last = location.hash;
  outMarkStale();
}

function outMarkStale() {
  if (!outState.sig) return;
  const cur = outCurrent();
  uiStale($('#outResult'), String(outQuery(cur.targets, cur.opts)) !== outState.sig, 'Chạy mô phỏng', $$('#outageMount [data-out-dl]'));
}
document.addEventListener('input', (e) => { if (e.target.closest && e.target.closest('#outageMount [data-out-opt]')) outMarkStale(); });

const outLevel = (d) => uiWorst('ok', ...d.systems.map(s => s.level).filter(Boolean));
function outHeadline(d) {
  const k = d.kpi;
  const over = d.systems.filter(s => s.overRto && s.systemId != null).length;
  const noOwner = d.systems.some(s => s.overRto && s.systemId == null);
  const back = d.vms.filter(v => v.state !== 'lost');      // lost VMs never come back: no "toàn bộ"
  const main = !(outBackup() && k.lostVms) ? `Mất ${uiNumber(k.recoveryHours, 1)} giờ để chạy lại toàn bộ`
    : `${back.length ? `Sau ${uiNumber(Math.max(...back.map(v => v.downHours)), 1)} giờ chỉ chạy lại được ${uiNumber(back.length)} / ${uiNumber(d.vms.length)} VM` : 'Không VM nào chạy lại được'}; ${uiNumber(k.lostVms)} VM mất hẳn dữ liệu`;
  const rto = over ? `${uiNumber(over)} hệ thống vượt RTO` : noOwner ? 'Nhóm VM chưa có owner vượt RTO' : '';      // a "0 vượt" reads as good news
  return `${main}.${rto ? ` ${rto}${over && noOwner ? ', cả nhóm VM chưa có owner' : ''}.` : ''}`;
}

function outNotes(d) {
  const a = d.kpi.assumptions || {};
  const lines = (outBackup() ? Object.entries(OUT_ASSUMED).filter(([k]) => a[k]).map(([k, t]) => t.replace('{}', uiNumber(a[k]))) : [])
    .concat(d.assumptions, d.warnings);
  if (!outBackup()) lines.push('Module Backup đang tắt: kết quả khôi phục từ backup không hiển thị.');
  return lines.length ? `<ul class="out-notes">${lines.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : '';
}

function outFlow(d) {
  const st = d.kpi.vmStates;
  const total = outStopped(d);
  const dead = [[d.deadHosts.length, 'host'], [d.deadDatastores.length, 'datastore'], [d.deadArrays.length, 'mảng storage'], [d.deadUnits.length, 'storage unit']]
    .filter(([n]) => n).map(([n, w]) => `<li><b class="num">${uiNumber(n)}</b> ${w}</li>`).join('');
  const branches = outStates().map(([k, t]) => `<li class="out-br out-br-${k}">
      <span class="out-br-bar" style="--w:${total ? Math.max(2, Math.round(100 * st[k] / total)) : 0}%" aria-hidden="true"></span>
      <b class="num">${uiNumber(st[k])}</b><span>${esc(t)}</span></li>`).join('');
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Chuỗi đổ</div>
    <p class="panel-sub">Mục tiêu ngừng → hạ tầng bên dưới ngừng theo → VM dừng và cách từng VM chạy lại.</p>
    <div class="out-flow">
      <div class="out-box"><div class="eyebrow">Mục tiêu</div><ul>${d.targets.map(t => `<li>${esc(outTargetLabel(t))}</li>`).join('')}</ul></div>
      <span class="out-arrow" aria-hidden="true"><i data-lucide="arrow-right"></i></span>
      <div class="out-box"><div class="eyebrow">Hạ tầng ngừng</div><ul>${dead || '<li class="muted-sub">Không có thiết bị nào</li>'}</ul></div>
      <span class="out-arrow" aria-hidden="true"><i data-lucide="arrow-right"></i></span>
      <div class="out-box out-box-wide"><div class="eyebrow">VM ngừng: <b class="num">${uiNumber(total)}</b> / ${uiNumber(d.coverage.poweredOnVms)} VM đang bật</div><ul class="out-branches">${branches}</ul></div>
    </div></section>`;
}

const OUT_TYPE = { host: 'Host', cluster: 'Cluster', datastore: 'Datastore', array: 'Mảng', vcenter: 'vCenter', site: 'Site' };
function outTargetLabel(t) {
  const [type, ...rest] = t.split(':');
  const hit = (outState.options || []).find(o => o.id === t);
  if (hit) return `${OUT_TYPE[type] || type} ${hit.label}${['host', 'cluster', 'datastore'].includes(type) ? ` (${rest[0]})` : ''}`;
  return t;
}

function outResultHtml(d) {
  const k = d.kpi, st = k.vmStates, lv = outLevel(d);
  const cells = [{ label: 'VM ngừng', value: uiNumber(outStopped(d)), sub: `${uiNumber(d.coverage.poweredOnVms)} VM đang bật` },
    { label: 'HA tự chạy lại', value: uiNumber(st.ha) }];
  if (outBackup()) cells.push({ label: 'Khôi phục từ backup', value: uiNumber(st.restore_local + st.restore_dr), sub: 'tại site hoặc site dự phòng' });
  cells.push({ label: 'Chờ sửa hạ tầng', value: uiNumber(st.wait_repair) });
  if (outBackup()) cells.push({ label: 'Mất hẳn', value: uiNumber(st.lost), sub: 'không có bản sao lưu' });
  // VMs stopped but nothing priced: 0 đ would read as "free", say there is no price instead
  const unpriced = !k.totalCost && outStopped(d) > 0;
  cells.push({ label: 'Chi phí hạ tầng ước tính', value: unpriced ? '—' : uiMoney(k.totalCost),
    ...(unpriced ? { subHtml: `Chưa có đơn giá. ${navLink('systems-showback', 'inline-link', 'Xem đơn giá')}` }
      : { sub: k.costMissing ? `${uiNumber(k.costMissing)} VM chưa có đơn giá` : 'showback, không phải thiệt hại' }) },
    { label: 'Hệ thống vỡ SLA', value: uiNumber(k.slaBreached), sub: 'trong tháng' });
  const sysRows = d.systems.map(s => `<tr><td><b>${esc(s.system)}</b></td><td class="num">${esc(s.criticality ?? '—')}</td><td class="num">${uiNumber(s.vms)}</td>
      <td class="num">${uiNumber(s.recoveryHours, 1)}</td>${outBackup() ? `<td class="num">${s.dataLossHours === null ? 'mất hẳn' : uiNumber(s.dataLossHours, 1)}</td>` : ''}
      <td>${s.level ? uiLevelPill(s.level) : '—'}</td><td>${esc(s.reasons.join('; ') || '—')}</td>
      <td class="num">${uiBlank(s.drillRtoMin) ? '—' : `${outHours(s.drillRtoMin)} giờ`}</td></tr>`).join('');
  const scen = d.scenario.map(s => `<tr><td class="num">${esc(s.step)}</td><td>${esc(s.task)}</td><td>${esc(s.target)}</td>
      <td class="num">${outHours(s.startMin)}</td><td class="num">${outHours(s.doneMin)}</td><td>${esc(s.note || '—')}</td></tr>`).join('');
  const only = [['VM tắt, đĩa trên datastore hỏng', d.dataOnly], ['VM bật, chưa rõ datastore', d.unknownDatastore]].filter(([, a]) => a.length);
  return `${d.ownerScope ? uiNote(`Phạm vi: ${d.ownerScope}`) : ''}
    ${uiVerdict(lv, 'Kết luận', outHeadline(d), [], 'Kết luận mô phỏng')}
    ${uiKpiStrip(cells)}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Giả định và lưu ý</div>
      <p class="panel-sub">Dữ liệu vCenter lúc ${esc(uiDateTime(d.dataAt, 'short'))}${d.dataOldestAt !== d.dataAt ? ` (cũ nhất ${esc(uiDateTime(d.dataOldestAt, 'short'))})` : ''}.
        VM bật có hệ thống / có backup: ${uiNumber(d.coverage.withSystem)} / ${uiNumber(d.coverage.withBackup)} trên ${uiNumber(d.coverage.poweredOnVms)}.</p>${outNotes(d)}</section>
    ${outFlow(d)}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">% VM đã chạy lại theo thời gian</div>
      <p class="panel-sub">Vạch đứt: RTO của hệ thống mức 1 và 2${st.wait_repair || st.lost ? '; thời gian chờ sửa hạ tầng' : ''}.</p>
      <div class="infra-chart"><canvas id="outChart" role="img" aria-label="Biểu đồ bậc thang phần trăm VM đã chạy lại theo giờ"></canvas></div>
      <details class="chart-table"><summary>Xem bảng</summary><div class="table-scroll table-scroll-flat"><table class="data-table"><caption class="sr-only">% VM đã chạy lại theo giờ</caption>
        <thead><tr><th>Giờ sau sự cố</th><th class="num">% VM đã chạy lại</th></tr></thead><tbody id="outChartRows"></tbody></table></div></details></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo hệ thống</div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Theo hệ thống"><table class="data-table" data-ui-sort><thead><tr><th>Hệ thống</th><th class="num">Mức quan trọng</th><th class="num">VM</th>
        <th class="num">Chạy lại sau (giờ)</th>${outBackup() ? '<th class="num">Mất dữ liệu (giờ)</th>' : ''}<th>Kết luận</th><th>Lý do</th><th class="num">Diễn tập (RTO đo)</th></tr></thead>
        <tbody>${sysRows || uiEmptyRow(8, 'Không có hệ thống nào bị ảnh hưởng.')}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Kịch bản phục hồi</div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Kịch bản phục hồi"><table class="data-table"><thead><tr><th class="num">Bước</th><th>Việc</th><th>Mục tiêu</th>
        <th class="num">Bắt đầu (giờ)</th><th class="num">Xong (giờ)</th><th>Ghi chú</th></tr></thead><tbody>${scen || uiEmptyRow(6, 'Không có bước nào.')}</tbody></table></div></section>
    <section class="panel" id="outVms">${outVmsHtml(d)}</section>
    ${only.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Dữ liệu tắt</div>
      <p class="panel-sub">Không tính vào thời gian chạy lại.</p>${only.map(([t, a]) => `<h3 class="out-h">${esc(t)} (${uiNumber(a.length)})</h3>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>VM</th><th>IP</th><th>vCenter</th><th>Hệ thống</th></tr></thead><tbody>${a.map(v => `<tr>
        <td>${esc(v.vm)}</td><td class="mono">${esc(v.ip || '—')}</td><td>${esc(v.vcenterKey)}</td><td>${esc(v.system || '—')}</td></tr>`).join('')}</tbody></table></div>`).join('')}</section>` : ''}`;
}

function outVmsHtml(d) {
  const states = outStates();
  const rows = d.vms.filter(v => states.some(([k]) => k === v.state) && (!outState.state || v.state === outState.state));
  const shown = rows.slice(0, OUT_VM_CAP);
  return `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">VM bị ảnh hưởng (${uiNumber(rows.length)})</div></div>
    <div class="panel-toolbar"><label class="field"><span>Trạng thái</span><select data-out-state><option value="">Tất cả</option>${states.map(([k, t]) =>
      `<option value="${k}"${outState.state === k ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label></div></div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="VM bị ảnh hưởng"><table class="data-table" data-ui-sort><thead><tr><th>VM</th><th>IP</th><th>Hệ thống</th><th>Trạng thái</th>
      <th>Lý do</th><th>Đích</th><th class="num">Chạy lại sau (giờ)</th>${outBackup() ? '<th class="num">Mất dữ liệu (giờ)</th>' : ''}</tr></thead><tbody>${shown.map(v => `<tr>
      <td>${uiEntityLink('vm', v.vm, v.vcenterKey || '')}</td><td class="mono">${esc(v.ip || '—')}</td><td>${esc(v.system || '—')}</td><td>${uiTag(OUT_STATE_TEXT[v.state] || v.state)}</td>
      <td>${esc(v.reason || '—')}</td><td>${esc(v.target ? `${v.target.cluster} · ${v.target.dsName}` : '—')}</td><td class="num">${outHours(v.doneMin)}</td>
      ${outBackup() ? `<td class="num">${v.lostData ? 'mất hẳn' : uiNumber(v.dataLossHours, 1)}</td>` : ''}</tr>`).join('')
      || uiEmptyRow(8, 'Không có VM khớp.')}</tbody></table></div>
    ${rows.length > shown.length ? `<p class="muted-sub">Hiện ${uiNumber(shown.length)} / ${uiNumber(rows.length)} VM — lọc theo trạng thái hoặc tải Excel để xem đủ.</p>` : ''}`;
}

function outDrawChart(d) {
  if (outState.chart) { outState.chart.destroy(); outState.chart = null; }
  const total = outStopped(d);
  const canvas = $('#outChart');
  if (!canvas || !total) { if (canvas) { canvas.closest('.panel').querySelector('.chart-table').remove(); canvas.parentElement.innerHTML = uiNote('Không có VM nào dừng.'); } return; }
  const pal = chartPalette();
  const rto = String(d.params.rto).split(',').map(x => parseFloat(x));
  const repair = d.kpi.vmStates.wait_repair || d.kpi.vmStates.lost ? d.params.repairHours : 0;
  const pts = d.timeline.map(t => ({ x: t.minute / 60, y: 100 * t.running / total }));
  $('#outChartRows').innerHTML = pts.slice(0, 400).map(p => `<tr><th scope="row">${uiNumber(p.x, 1)} giờ</th><td class="num">${uiNumber(p.y, 0)}\u00a0%</td></tr>`).join('');
  const xmax = Math.max(pts[pts.length - 1].x, rto[0] || 0, rto[1] || 0, repair) * 1.05 || 1;
  pts.push({ x: xmax, y: pts[pts.length - 1].y });
  const mark = (label, x, color) => ({ label, data: [{ x, y: 0 }, { x, y: 100 }], borderColor: color, borderDash: [5, 4], borderWidth: 1.5, pointRadius: 0 });
  const sets = [{ label: '% VM đã chạy lại', data: pts, stepped: 'before', borderColor: pal.primary, backgroundColor: pal.primary, borderWidth: 2, pointRadius: 2 }];
  [1, 2].forEach((c, i) => { if (rto[i]) sets.push(mark(`RTO mức ${c}: ${uiNumber(rto[i], 1)} giờ`, rto[i], pal.bad)); });
  if (repair) sets.push(mark(`Chờ sửa: ${uiNumber(repair, 1)} giờ`, repair, pal.faint));
  outState.chart = uiChart(canvas, { type: 'line', data: { datasets: sets }, options: {
    responsive: true, maintainAspectRatio: false, parsing: false, interaction: { mode: 'nearest', intersect: false },
    scales: { x: { type: 'linear', min: 0, max: xmax, title: { display: true, text: 'Giờ sau sự cố', color: pal.axis }, ticks: { color: pal.axis }, grid: { color: pal.grid } },
              y: { min: 0, max: 100, ticks: { color: pal.axis, callback: (v) => `${v}\u00a0%` }, grid: { color: pal.grid } } },
    plugins: { icoDataTable: false, legend: { labels: { color: pal.text } },
      tooltip: { callbacks: { label: (c) => c.datasetIndex === 0 ? `${uiNumber(c.parsed.y, 0)}\u00a0% sau ${uiNumber(c.parsed.x, 1)} giờ` : c.dataset.label } } } } });
}

/* ---- events: one delegated handler on the mount (bound once) ---- */
document.addEventListener('click', (e) => {
  const mount = $('#outageMount');
  if (!mount || !mount.contains(e.target)) return;
  if (e.target.closest('[data-out-run]')) {
    const cur = outCurrent();
    if (!cur.targets.length) { $('#outResult').innerHTML = uiEmpty('Chọn ít nhất một mục tiêu ở trên rồi bấm “Chạy mô phỏng”.'); return; }
    const hash = `#/simulate/outage?${outQuery(cur.targets, cur.opts)}`;
    if (location.hash === hash) renderOutageView(); else location.hash = hash;      // the address change re-renders and runs
    return;
  }
  const dl = e.target.closest('[data-out-dl]');
  if (dl) ({ pdf: api.outage.reportPdf, xlsx: api.outage.reportXlsx })[dl.dataset.outDl].download({ query: outQuery(outState.targets, outState.opts) }, `ICO_Mo_phong_su_co.${dl.dataset.outDl}`).catch(err => uiFail('Chưa tải được báo cáo mô phỏng', err, () => dl.click()));
});
document.addEventListener('change', (e) => {
  const run = e.target.closest && e.target.closest('#outTargets') && $('#outageMount [data-out-run]');
  if (run) { run.disabled = !uiMultiValues('outTargets').length; }
  if (run || e.target.closest && e.target.closest('#outageMount [data-out-opt]')) outMarkStale();
  const sel = e.target.closest && e.target.closest('[data-out-state]');
  if (!sel || !outState.data) return;
  outState.state = sel.value;
  uiSetHashParams({ state: sel.value });
  outState.last = location.hash;
  $('#outVms').innerHTML = outVmsHtml(outState.data);
  refreshIcons();
});

/* ---------------------------------------------------------------- Cài đặt → Cảnh báo → site & storage unit (admin) */
const OUT_LOC = [['', 'Chưa khai'], ['site', 'Tại site'], ['array', 'Trên mảng storage'], ['offsite', 'Ngoài site']];
async function renderOutageSettings() {
  const mount = $('#outageConfigMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa cấu hình mô phỏng sự cố.'); return; }
  mount.innerHTML = uiLoading();
  let cfg;
  try { cfg = await api.outage.getConfig(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const vcOpts = cfg.vcenters.map(v => ({ value: v.key, label: v.name || v.key }));
  const siteRow = (s, i) => `<tr data-oc-site><td data-label="Tên site"><input data-oc-name required maxlength="64" data-name="Tên site" value="${esc(s.name)}" aria-label="Tên site"></td>
      <td data-label="vCenter">${uiMultiSelect(`ocVc${i}`, 'vCenter', vcOpts, s.vcenters, false, 'Chọn vCenter')}</td>
      <td data-label="Site dự phòng"><select data-oc-dr data-val="${esc(s.drSite || '')}" aria-label="Site dự phòng"></select></td>
      <td><button class="btn btn-ghost btn-sm" type="button" data-oc-del>Xoá</button></td></tr>`;
  const sites = [...new Set([...cfg.sites.map(s => s.name), ...cfg.vcenters.map(v => v.site)])];
  const unitRow = (u) => `<tr data-oc-unit="${esc(u.id)}"><td>${esc((cfg.netbackups.find(n => n.key === u.nbuKey) || {}).name || u.nbuKey)}</td><td>${esc(u.name)}</td>
      <td data-label="Vị trí"><select data-oc-loc aria-label="Vị trí ${esc(u.name)}">${OUT_LOC.map(([v, t]) => `<option value="${v}"${(u.location || '') === v ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></td>
      <td data-label="Site / mảng"><select data-oc-where aria-label="Site hoặc mảng ${esc(u.name)}"></select></td>
      <td><button class="btn btn-secondary btn-sm" type="button" data-oc-unit-save>Lưu</button></td></tr>`;
  mount.innerHTML = `<div data-guard><h3 class="out-h">Site</h3>
    <p class="panel-sub">Gom vCenter thành site (một vCenter không khai là một site riêng) và chọn site dự phòng để mô phỏng khôi phục sang site khác.</p>
    <div class="table-scroll"><table class="data-table table-stack oc-table"><thead><tr><th>Tên site</th><th>vCenter thành viên</th><th>Site dự phòng</th><th></th></tr></thead>
      <tbody id="ocSites">${cfg.sites.map(siteRow).join('')}</tbody></table></div>
    <div class="sp-inline"><button class="btn btn-ghost btn-sm" type="button" id="ocAddSite">Thêm site</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" type="button" id="ocSaveSites">Lưu site</button></div><p class="src-result" id="ocSiteMsg" role="status"></p></div>
    <h3 class="out-h">Vị trí storage unit NetBackup</h3>
    <p class="panel-sub">Cho biết bản sao lưu nằm ở đâu để biết khôi phục tại site, sang site dự phòng hay mất cùng mảng.</p>
    <div class="table-scroll"><table class="data-table table-stack oc-table"><thead><tr><th>NetBackup</th><th>Storage unit</th><th>Vị trí</th><th>Site / mảng</th><th></th></tr></thead>
      <tbody>${cfg.units.map(unitRow).join('') || uiEmptyRow(5, 'Chưa đồng bộ storage unit nào từ NetBackup.')}</tbody></table></div><p class="src-result" id="ocUnitMsg" role="status"></p>`;
  const fillDr = () => {                                    // site names in the table now = the DR choices
    const names = $$('#ocSites [data-oc-name]').map(i => i.value.trim()).filter(Boolean);
    $$('#ocSites [data-oc-dr]').forEach(s => {
      const cur = s.value || s.dataset.val;
      s.innerHTML = `<option value="">Không có</option>${names.map(n => `<option value="${esc(n)}"${n === cur ? ' selected' : ''}>${esc(n)}</option>`).join('')}`;
    });
  };
  const fillWhere = (tr) => {
    const loc = tr.querySelector('[data-oc-loc]').value, sel = tr.querySelector('[data-oc-where]');
    const u = cfg.units.find(x => String(x.id) === tr.dataset.ocUnit);
    const cur = loc === 'site' ? u.site : u.arraySourceKey;
    const opts = loc === 'site' ? sites.map(s => [s, s]) : loc === 'array' ? cfg.arrays.map(a => [a.sourceKey, a.name]) : [];
    sel.disabled = !opts.length;
    sel.innerHTML = opts.length ? opts.map(([v, t]) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`).join('') : '<option value="">—</option>';
  };
  fillDr();
  mount.querySelectorAll('[data-oc-unit]').forEach(fillWhere);
  mount.oninput = (e) => { if (e.target.matches('[data-oc-name]')) fillDr(); };
  mount.onchange = (e) => { const tr = e.target.closest('[data-oc-unit]'); if (tr && e.target.matches('[data-oc-loc]')) fillWhere(tr); };
  mount.onclick = async (e) => {
    if (e.target.closest('#ocAddSite')) {
      $('#ocSites').insertAdjacentHTML('beforeend', siteRow({ name: '', vcenters: [], drSite: '' }, Date.now()));
      fillDr(); uiPanelTouched($('#ocSites'));
    } else if (e.target.closest('[data-oc-del]')) {
      const tr = e.target.closest('tr'), next = tr.nextElementSibling, name = tr.querySelector('[data-oc-name]').value.trim();
      const uses = name ? cfg.units.filter(u => u.site === name).length : 0;
      tr.remove(); fillDr(); uiPanelTouched($('#ocSites'));
      uiToast(`Đã bỏ site ${name || 'chưa đặt tên'} khỏi bảng${uses ? `; ${fmtInt(uses)} storage unit đang trỏ tới site này` : ''}. Bấm Lưu site để áp dụng.`,
        { undo: () => { $('#ocSites').insertBefore(tr, next && next.isConnected ? next : null); fillDr(); } });
    }
    else if (e.target.closest('#ocSaveSites')) {
      $$('#ocSites [data-oc-name]').forEach(i => { i.value = i.value.trim(); });
      uiSetStatus($('#ocSiteMsg'), '', '');
      if (!uiFormValid($('#ocSites').closest('[data-guard]'))) return;
      const body = { sites: $$('#ocSites [data-oc-site]').map(tr => ({ name: tr.querySelector('[data-oc-name]').value.trim(),
        vcenters: uiMultiValues(tr.querySelector('[data-ms]').id), drSite: tr.querySelector('[data-oc-dr]').value || null })) };
      try {
        const r = await api.outage.putSites({ body });
        outState.options = null;
        uiSetStatus($('#ocSiteMsg'), r.warnings.length ? `Đã lưu. ${r.warnings.join(' ')}` : 'Đã lưu.', r.warnings.length ? '' : 'ok');
        uiPanelSaved($('#ocSiteMsg'));      // saved, with or without warnings
      } catch (err) { uiSetStatus($('#ocSiteMsg'), err.message, 'error'); }
    } else if (e.target.closest('[data-oc-unit-save]')) {
      const tr = e.target.closest('[data-oc-unit]'), loc = tr.querySelector('[data-oc-loc]').value, w = tr.querySelector('[data-oc-where]').value;
      const body = { location: loc || null, site: loc === 'site' ? w : null, arraySourceKey: loc === 'array' ? w : null };
      try {
        await api.outage.putUnit(tr.dataset.ocUnit, { body });
        uiSetStatus($('#ocUnitMsg'), 'Đã lưu storage unit.', 'ok');
      } catch (err) { uiSetStatus($('#ocUnitMsg'), err.message, 'error'); }
    }
  };
  refreshIcons();
}
