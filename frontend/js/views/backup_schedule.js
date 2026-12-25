/* Backup schedule & nightly compliance — moved out of backup.js (audit FE-29). */

/* ---------- Backup schedule & nightly compliance ---------- */
const BK_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const BK_NIGHT = {
  ok: { cls: 'ok', sym: '✓', label: 'Đạt' }, partial: { cls: 'warn', sym: '½', label: 'Một phần' },
  late: { cls: 'warn', sym: 'T', label: 'Trễ' }, wrongtype: { cls: 'warn', sym: 'S', label: 'Sai loại' },
  failed: { cls: 'crit', sym: '✕', label: 'Lỗi' }, missing: { cls: 'crit', sym: '!', label: 'Thiếu' },
  running: { cls: 'na', sym: '…', label: 'Đang chạy' }, pending: { cls: 'na', sym: '·', label: 'Chưa đến lịch' },
};
/* "24→25/12": the night that starts on `d` (= backup/schedule.py night_label). */
function bkNightSpan(d) {
  const dt = new Date(d + 'T00:00:00'), nx = new Date(dt.getTime() + 86400000), p2 = (n) => String(n).padStart(2, '0');
  return nx.getMonth() === dt.getMonth() ? `${p2(dt.getDate())}→${p2(nx.getDate())}/${p2(nx.getMonth() + 1)}`
    : `${p2(dt.getDate())}/${p2(dt.getMonth() + 1)}→${p2(nx.getDate())}/${p2(nx.getMonth() + 1)}`;
}
const bkDaysTxt = (arr) => (arr || []).length === 7 ? 'Hằng ngày' : (arr || []).map(d => BK_DAYS[d]).join(', ') || '—';

/* The same policies' job success rate (Lưu trữ backup → Policy) beside the night compliance: two measures, both named. */
function bkPolicyRates(s, r) {
  const list = (s.policies || []).filter(p => r.policies.includes(p.name) && p.successRate !== null && p.successRate !== undefined);
  return list.length ? `<a class="entity-link" href="#/backup/storage" data-nav-link="bk-storage" title="Mở Lưu trữ backup → Policy">${esc(list.map(p => `${list.length > 1 ? p.name + ' ' : ''}${bkPct(p.successRate)}`).join(', '))}</a>` : '—';
}

function bkSchedule(s) {
  const st = bkState();
  const sc = s.schedule || { rules: [], nights: [] };
  const nights = sc.nights || [];
  const counts = {};
  (sc.rules || []).forEach(r => Object.entries(r.counts || {}).forEach(([k, v]) => { counts[k] = (counts[k] || 0) + v; }));
  const nbN = (sc.rules || []).filter(r => r.source === 'netbackup').length;
  const fxN = (sc.rules || []).filter(r => r.source === 'fixed').length;
  const manN = (sc.rules || []).filter(r => r.source === 'manual').length;
  const cut = sc.cutoffHour ?? 12;
  const head = nights.map(d => { const dt = new Date(d + 'T00:00:00'); const wd = (dt.getDay() + 6) % 7;
    const span = bkNightSpan(d);
    return `<th class="bk-night-h" title="Đêm từ ${cut}:00 ${d.slice(8, 10)}/${d.slice(5, 7)} đến trước ${cut}:00 hôm sau">${BK_DAYS[wd]}<span class="muted-sub">${span}</span><span class="bk-night-d">${d.slice(8, 10)}</span></th>`; }).join('');
  const rows = (sc.rules || []).map(r => {
    // A night with a result is a button: it opens the detail row right under its policy.
    const cells = r.nights.map(c => {
      if (!c.status) return `<td class="bk-night ${c.expected ? '' : 'off'}" title="${esc(c.detail || 'Không có lịch')}">${c.expected ? '<span class="muted">?</span>' : ''}</td>`;
      const m = BK_NIGHT[c.status];
      const n = bkNightClients(c), tip = `${uiDate(c.date)} · ${bkNightKind(c)} · ${m.label}${n ? ` · ${n}` : ''}${c.detail ? ' — ' + c.detail : ''}`, key = bkNightKey(r, c);
      return `<td class="bk-night"><button type="button" class="bk-cell ${m.cls} ${c.expected === 'full' ? 'is-full' : ''}" title="${esc(tip)}" aria-label="${esc(`${r.system}: ${tip}`)}" data-bk-night="${esc(key)}" aria-expanded="${st.nightSel === key}">${m.sym}</button>${n && c.status !== 'ok' ? `<small class="bk-night-n">${esc(n.replace(' client', ''))}</small>` : ''}</td>`;
    }).join('');
    const src = `<span class="tag">${r.source === 'netbackup' ? 'Từ policy' : r.source === 'fixed' ? 'Khung cố định' : 'Thủ công'}</span>`;   // a category, not a status
    const pols = (r.source === 'netbackup' || r.source === 'fixed' ? '' : `<span class="muted-sub bk-wrap">${r.policies.length ? esc(r.policies.join(', ')) : '<b class="tone-warn">Chưa gán policy</b>'}</span>`)
      + (r.scheduleNotes || []).map(n => `<span class="muted-sub bk-wrap tone-warn">${esc(n)}</span>`).join('')
      + (r.calendar && Object.keys(r.calendar).length ? `<span class="muted-sub">Lịch theo ngày trong tháng: ${Object.entries(r.calendar).map(([k, c]) => `${k === 'full' ? 'Full' : 'Tăng dần (Incr)'} ngày ${[...(c.monthDays || []), ...(c.lastDayOfMonth ? ['cuối tháng'] : [])].join(', ') || (c.dates || []).join(', ')}`).join(' · ')}</span>` : '');
    // days are NIGHTS: a start before the cutoff hour is the next calendar morning (the client dialog speaks calendar days)
    const morning = r.startTime && Number(r.startTime.slice(0, 2)) < cut ? ` (${esc(r.startTime)} sáng hôm sau)` : '';
    const full = r.source === 'fixed' ? 'Mỗi đêm (không xét Full / Incr)' : r.fullEveryDays ? `Full mỗi ${r.fullEveryDays} ngày` : `Full đêm ${bkDaysTxt(r.fullDays)}${morning}`;
    const extra = [r.retentionIssues && r.retentionIssues.length ? `${uiPill('warn', 'THEO DÕI', `Retention lệch: ${r.retentionIssues.join('; ')}`)}` : ''].join('');
    const sched = `${full}<span class="muted-sub">${r.source === 'fixed' ? '' : 'Tăng dần (Incr) ' + bkDaysTxt(r.incrDays) + ' · '}${esc(r.windowLabel)}${r.retentionDays ? ' · giữ Full ' + r.retentionDays + ' ngày' : ''}</span>`;
    // Below 640 px the schedule, RPO and warnings fold into the first cell so policy + 7 nights + compliance fit the screen.
    const open = r.nights.find(c => c.status && st.nightSel === bkNightKey(r, c));
    const jobs = r.policies.length ? `<a class="entity-link bk-sched-jobs" href="${esc(bkJobsHref(r.policies))}">Xem job của policy</a>` : '';
    return `<tr><td><b>${esc(r.system)}</b> ${src}${pols}${jobs}
        <details class="bk-sched-det"><summary>Lịch${r.rpoHours ? ` · RPO ${bkNum(r.rpoHours)} giờ` : ''}</summary>${sched}${extra}</details></td>
      <td class="wrap bk-col-sched">${sched}</td>
      ${cells}<td class="num"><b class="tone-${bkPctLevel(r.compliancePct, 95, 80) || 'na'}">${bkPct(r.compliancePct)}</b>
      <span class="muted-sub">${r.counts.ok || 0}/${r.evaluated} đêm</span><span class="muted-sub bk-job-rate">Job đạt ${bkPolicyRates(s, r)}</span></td><td class="num bk-col-sched">${bkPolicyRates(s, r)}</td><td class="num bk-col-sched">${r.rpoHours ? bkNum(r.rpoHours) + ' giờ' : '—'}</td><td class="bk-col-sched">${extra}</td></tr>
      ${open ? `<tr class="bk-night-row"><td colspan="${nights.length + (matchMedia('(max-width:640px)').matches ? 2 : 6)}">${bkNightDetail(r, open, cut, s.clients)}</td></tr>` : ''}`;
  }).join('');
  const legend = Object.entries(BK_NIGHT).map(([k, m]) => `<span class="bk-legend-item"><span class="bk-cell ${m.cls}">${m.sym}</span>${m.label}${counts[k] ? ` (${counts[k]})` : ''}</span>`).join('')
    + '<span class="bk-legend-item"><span class="bk-cell ok is-full">✓</span>Đêm Full (viền đậm)</span>';
  const unm = (sc.unmappedPolicies || []);
  const pct = sc.compliancePct, lv = bkPctLevel(pct, 95, 80);
  const bad = (counts.failed || 0) + (counts.missing || 0);
  const verdict = uiVerdict(lv || 'info', `${nights.length} đêm gần nhất`,
    !lv ? 'Chưa đủ dữ liệu: chưa có đêm nào để đánh giá lịch.'
      : `Tuân thủ lịch ${bkPct(pct)}: ${bkNum(counts.ok || 0)} / ${bkNum(sc.evaluated || 0)} đêm đạt, ${bkNum(bad)} đêm lỗi hoặc không chạy.`, [], 'Kết luận tuân thủ lịch');
  const others = [nbN && `${nbN} từ policy NetBackup`, fxN && `${fxN} theo khung ${sc.fixedWindow || 'cố định'}`, manN && `${manN} khai tay / Excel`].filter(Boolean);
  const kpis = `
    <div class="kpi-strip-wrap">${uiKpiStrip([
      { label: 'Lỗi / thiếu', valueHtml: `<span class="${bad ? 'tone-crit' : ''}">${bkNum(bad)}</span>`, sub: `${counts.failed || 0} đêm có client lỗi · ${counts.missing || 0} đêm không chạy` },
      { label: 'Trễ / sai loại', valueHtml: `<span class="${(counts.late || 0) + (counts.wrongtype || 0) ? 'tone-warn' : ''}">${bkNum((counts.late || 0) + (counts.wrongtype || 0))}</span>`, sub: `Kết thúc sau giờ kết thúc + ${sc.graceMinutes} phút · đêm Full không chạy Full` },
      { label: 'Hệ thống / policy có lịch', value: bkNum((sc.rules || []).length), sub: others.join(' · ') },
    ])}</div>`;
  const table = `
    <section class="table-card">
      <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">Tuân thủ lịch theo từng đêm${uiInfo(`Mỗi đêm backup tính từ ${cut}:00 hôm đó đến trước ${cut}:00 hôm sau, nên job chạy qua nửa đêm (20:00 → 04:00) thuộc đêm bắt đầu. Đạt = mọi client có bản backup thành công, đúng loại (Full / Incremental), xong trước giờ kết thúc + ${sc.graceMinutes} phút. Bấm một ô để xem chi tiết đêm đó.`, 'Cách tính một đêm')}</div></div></div>
      <p class="panel-sub">½ (một phần) = có client xong nhưng còn file không backup được hoặc còn client chưa xong: không tính là đêm đạt. Job đạt đếm từng job, job một phần vẫn tính đạt.</p>
      <div class="table-scroll bk-sched-scroll"><table class="data-table bk-sched-table"><thead><tr><th>Hệ thống / policy</th><th class="bk-col-sched">Lịch</th>${head}<th class="num">Đêm đạt</th><th class="num bk-col-sched">Job đạt</th><th class="num bk-col-sched">RPO</th><th class="bk-col-sched"></th></tr></thead>
      <tbody>${rows || `<tr><td colspan="${nights.length + 6}" class="empty-note">Chưa có lịch nào — đồng bộ NetBackup (lịch đọc tự động từ policy) hoặc khai báo lịch bên dưới.</td></tr>`}</tbody></table></div>
      <div class="bk-legend">${legend}</div>
      ${unm.length ? `<div class="row-count">Policy chưa có lịch (không có schedule Full / Incremental có cửa sổ, hoặc đã tắt tự đọc): ${esc(unm.slice(0, 20).join(', '))}${unm.length > 20 ? '…' : ''}</div>` : ''}
    </section>`;
  return `${verdict}${table}${kpis}
    ${bkScheduleEditor()}`;
}

const bkNightKind = (c) => c.expected === 'full' ? 'Full' : c.expected === 'any' ? 'Khung cố định' : 'Incremental';
/* "81/87 client": clients that finished cleanly out of those that ran that night ('' when the night has no jobs). */
const bkNightClients = (c) => c.clients ? `${bkNum(c.clients - c.failedClients.length - c.partialClients.length)}/${bkNum(c.clients)} client` : '';
const bkNightKey = (r, c) => `${r.system}|${c.date}`;

/* Jobs filtered to the policies of a schedule row (and one night). The server filters both. */
function bkJobsHref(policies, night) {
  return `#/backup/jobs?${new URLSearchParams({ outcome: 'all', pol: policies.join(','), ...(night ? { night } : {}), ...bkServerParam() })}`;
}

function bkNightDetail(r, c, cut, clients) {
  const m = BK_NIGHT[c.status];
  const ips = new Map((clients || []).map(x => [x.client, x.ip]));
  const names = (label, list) => (list || []).length ? `<p><b>${label}:</b></p><ul class="bk-night-clients">${list.map(n => `<li>${bkClientLink(n)} <span class="mono muted">${esc(ips.get(n) || '—')}</span></li>`).join('')}</ul>` : '';
  return `<div class="bk-night-box" role="region" aria-label="${esc(`${r.system}, đêm ${uiDate(c.date)}`)}">
    <p><b>${esc(r.system)}</b> · đêm ${uiDate(c.date)} (từ ${cut}:00) · ${bkNightKind(c)} · ${uiPill(m.cls, m.label)}</p>
    ${c.clients ? `<p>${esc(bkNightClients(c))} đạt trong đêm này.</p>` : ''}${c.detail && !(c.failedClients || []).length ? `<p>${esc(c.detail)}</p>` : ''}${names('Client lỗi', c.failedClients)}${names('Client một phần', c.partialClients)}
    ${r.policies.length && c.jobs ? `<p><a href="${esc(bkJobsHref(r.policies, c.date))}">Xem job đêm này</a></p>` : ''}</div>`;
}

function bkScheduleEditor() {
  const st = bkState();
  const ed = st.sched;
  if (!ed) {
    return `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lịch thủ công / nhập Excel</div>
      <p class="panel-sub">Mặc định lịch được đọc tự động từ schedule của từng policy NetBackup. Khai báo thủ công khi muốn gom nhiều policy thành một hệ thống, hoặc áp lịch đã duyệt khác với cấu hình NetBackup — lịch thủ công được ưu tiên cho các policy nó bao gồm.</p></div>
      ${uiCanEdit('backup') ? `<div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-bk-action="sched-open"><i data-lucide="calendar-cog"></i>Quản lý lịch thủ công</button></div>` : `<span class="muted-sub">${ADMIN_ONLY_NOTE}</span>`}</div></section>`;
  }
  const dayBoxes = (i, field, days) => BK_DAYS.map((d, k) => `<label class="bk-day"><input type="checkbox" data-sched="${i}" data-field="${field}" data-day="${k}" ${days.includes(k) ? 'checked' : ''}/>${d}</label>`).join('');
  const rows = ed.rules.map((r, i) => `<tr>
    <td><input type="text" data-sched="${i}" data-field="system" value="${esc(r.system)}" placeholder="Tên hệ thống" aria-label="Tên hệ thống" required/></td>
    <td data-label="Policy"><input type="text" aria-label="Policy" data-sched="${i}" data-field="policyPatterns" value="${esc(r.policyPatterns || '')}" placeholder="vd P-CORE-EQ-*, VM-EQUITY"/>
      <span class="muted-sub bk-wrap">${(r.policies || []).length ? esc(r.policies.join(', ')) : '<b class="tone-warn">Chưa khớp policy nào</b>'}</span></td>
    <td class="bk-days" data-label="Ngày Full">${dayBoxes(i, 'fullDays', r.fullDays)}</td><td class="bk-days" data-label="Ngày Incr">${dayBoxes(i, 'incrDays', r.incrDays)}</td>
    <td data-label="Bắt đầu"><input ${UI_TIME_ATTRS} class="bk-hhmm" data-sched="${i}" data-field="startTime" value="${esc(r.startTime)}" aria-label="Giờ bắt đầu" required/></td>
    <td data-label="Kết thúc"><input ${UI_TIME_ATTRS} class="bk-hhmm" data-sched="${i}" data-field="endTime" value="${esc(r.endTime)}" aria-label="Giờ kết thúc" required/></td>
    <td data-label="Giữ Full (ngày)"><input type="number" min="0" step="1" data-sched="${i}" data-field="retentionDays" value="${r.retentionDays ?? ''}" class="bk-ret" aria-label="Giữ Full (ngày)"/></td>
    <td data-label="Bật"><input type="checkbox" data-sched="${i}" data-field="enabled" aria-label="Bật lịch" ${r.enabled ? 'checked' : ''}/></td>
    <td class="stack-actions"><button class="btn btn-secondary btn-sm" type="button" data-bk-action="sched-del" data-i="${i}" aria-label="Xoá ${esc(r.system || 'dòng này')}">Xoá</button></td></tr>`).join('');
  return `<section class="table-card">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lịch thủ công / nhập Excel</div>
      <p class="panel-sub">Cột “Policy”: tên policy NetBackup thuộc hệ thống, phân cách bằng dấu phẩy, dùng * cho mẫu tên. Nhập Excel: file có cột tên hệ thống, Monday…Sunday, Full Backup, Start time / End Time, Retention. Hệ thống đã có giữ nguyên phần gán policy.</p></div>
      <div class="panel-toolbar">
        <label class="btn btn-secondary btn-sm"><i data-lucide="upload"></i>Nhập Excel<input type="file" accept=".xlsx" data-bk-action="sched-import" hidden/></label>
        <button class="btn btn-secondary btn-sm" type="button" data-bk-action="sched-add">Thêm hệ thống</button>
        <button class="btn btn-ghost btn-sm" type="button" data-bk-action="sched-close">Đóng</button>
        <button class="btn btn-primary btn-sm" type="button" data-bk-action="sched-save">Lưu lịch</button>
      </div></div>
    <p class="src-result${/thất bại/.test(st.schedMsg) ? ' tone-crit' : ''}" id="bkSchedMsg" role="status">${esc(st.schedMsg || '')}</p>
    <form id="bkSchedForm" novalidate onsubmit="return false"><div class="table-scroll"><table class="data-table table-stack bk-sched-edit"><thead><tr><th>Hệ thống</th><th>Policy</th><th>Ngày Full</th><th>Ngày Incremental</th><th>Bắt đầu</th><th>Kết thúc</th><th>Giữ Full (ngày)</th><th>Bật</th><th></th></tr></thead>
    <tbody>${rows || uiEmptyRow(9, 'Chưa có lịch thủ công — đang dùng lịch đọc từ NetBackup.')}</tbody></table></div></form>
    ${ed.unmappedPolicies && ed.unmappedPolicies.length ? `<div class="row-count">Policy chưa thuộc lịch thủ công nào: ${esc(ed.unmappedPolicies.slice(0, 30).join(', '))}</div>` : ''}
  </section>`;
}

async function bkScheduleOpen() {
  const st = bkState();
  try { st.sched = await api.backup.getSchedules(); st.schedMsg = ''; st.schedSaved = bkScheduleCollect(); st.schedDirty = false; }
  catch (err) { bkSetStatus(`Không tải được lịch: ${err.message}`, true); return; }
  renderBackupBody();
  $('#bkSchedForm input, [data-bk-action="sched-add"]')?.focus();
}

/* Save the draft (or put `rules` back). */
async function bkScheduleSave(rules) {
  const st = bkState();
  st.sched = await api.backup.putSchedules({ body: { rules } });
  st.schedSaved = bkScheduleCollect(); st.schedDirty = false; st.schedMsg = '';
  await bkLoad(true);
  renderBackupBody();
}

function bkScheduleCollect(rules = bkState().sched.rules) {
  return rules.map(r => ({ system: r.system, policyPatterns: r.policyPatterns || '', fullDays: r.fullDays, incrDays: r.incrDays,
    startTime: r.startTime, endTime: r.endTime, retentionDays: r.retentionDays === '' ? null : r.retentionDays, enabled: r.enabled, note: r.note || null }));
}
