/* Backup schedule & nightly compliance — moved out of backup.js (audit FE-29). */

/* ---------- Backup schedule & nightly compliance ---------- */
const BK_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const BK_NIGHT = {
  ok: { cls: 'ok', sym: '✓', label: 'Đạt' }, partial: { cls: 'warn', sym: '½', label: 'Một phần' },
  late: { cls: 'warn', sym: 'T', label: 'Trễ' }, wrongtype: { cls: 'warn', sym: 'S', label: 'Sai loại' },
  failed: { cls: 'crit', sym: '✕', label: 'Lỗi' }, missing: { cls: 'crit', sym: '!', label: 'Thiếu' },
  running: { cls: 'na', sym: '…', label: 'Đang chạy' }, pending: { cls: 'na', sym: '·', label: 'Chưa đến lịch' },
};
const bkDaysTxt = (arr) => (arr || []).length === 7 ? 'Hằng ngày' : (arr || []).map(d => BK_DAYS[d]).join(', ') || '—';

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
    const nx = new Date(dt.getTime() + 86400000), p2 = (n) => String(n).padStart(2, '0');
    const span = nx.getMonth() === dt.getMonth() ? `${p2(dt.getDate())}→${p2(nx.getDate())}/${p2(nx.getMonth() + 1)}`
      : `${p2(dt.getDate())}/${p2(dt.getMonth() + 1)}→${p2(nx.getDate())}/${p2(nx.getMonth() + 1)}`;   // = backup/schedule.py night_label
    return `<th class="bk-night-h" title="Đêm từ ${cut}:00 ${d.slice(8, 10)}/${d.slice(5, 7)} đến trước ${cut}:00 hôm sau">${BK_DAYS[wd]}<span class="muted-sub">${span}</span></th>`; }).join('');
  const rows = (sc.rules || []).map(r => {
    // A night with a result is a button: focus / click / hover put the same text as the tooltip on the detail line above the table.
    const cells = r.nights.map(c => {
      if (!c.status) return `<td class="bk-night ${c.expected ? '' : 'off'}" title="${esc(c.detail || 'Không có lịch')}">${c.expected ? '<span class="muted">?</span>' : ''}</td>`;
      const m = BK_NIGHT[c.status];
      const tip = `${c.date} · ${c.expected === 'full' ? 'Full' : c.expected === 'any' ? 'Khung cố định' : 'Incremental'} · ${m.label}${c.detail ? ' — ' + c.detail : ''}`;
      return `<td class="bk-night"><button type="button" class="bk-cell ${m.cls} ${c.expected === 'full' ? 'is-full' : ''}" title="${esc(tip)}" aria-label="${esc(`${r.system}: ${tip}`)}" data-bk-night="${esc(`${r.system} — ${tip}`)}">${m.sym}</button></td>`;
    }).join('');
    const src = `<span class="tag">${r.source === 'netbackup' ? 'Từ policy' : r.source === 'fixed' ? 'Khung cố định' : 'Thủ công'}</span>`;   // a category, not a status
    const pols = (r.source === 'netbackup' || r.source === 'fixed' ? '' : `<span class="muted-sub bk-wrap">${r.policies.length ? esc(r.policies.join(', ')) : '<b class="tone-warn">Chưa gán policy</b>'}</span>`)
      + (r.scheduleNotes || []).map(n => `<span class="muted-sub bk-wrap tone-warn">${esc(n)}</span>`).join('')
      + (r.calendar && Object.keys(r.calendar).length ? `<span class="muted-sub">Lịch theo ngày trong tháng: ${Object.entries(r.calendar).map(([k, c]) => `${k === 'full' ? 'Full' : 'Incr'} ngày ${[...(c.monthDays || []), ...(c.lastDayOfMonth ? ['cuối tháng'] : [])].join(', ') || (c.dates || []).join(', ')}`).join(' · ')}</span>` : '');
    const full = r.source === 'fixed' ? 'Mỗi đêm (không xét Full / Incr)' : r.fullEveryDays ? `Full mỗi ${r.fullEveryDays} ngày` : `Full ${bkDaysTxt(r.fullDays)}`;
    const extra = [r.retentionIssues && r.retentionIssues.length ? `${uiPill('warn', 'THEO DÕI', `Retention lệch: ${r.retentionIssues.join('; ')}`)}` : ''].join('');
    const sched = `${full}<span class="muted-sub">${r.source === 'fixed' ? '' : 'Incr ' + bkDaysTxt(r.incrDays) + ' · '}${esc(r.windowLabel)}${r.retentionDays ? ' · giữ Full ' + r.retentionDays + ' ngày' : ''}</span>`;
    // Below 640 px the schedule, RPO and warnings fold into the first cell so policy + 7 nights + compliance fit the screen.
    return `<tr><td><b>${esc(r.system)}</b> ${src}${pols}
        <details class="bk-sched-det"><summary>Lịch${r.rpoHours ? ` · RPO ${bkNum(r.rpoHours)} giờ` : ''}</summary>${sched}${extra}</details></td>
      <td class="wrap bk-col-sched">${sched}</td>
      ${cells}<td class="num"><b class="tone-${bkPctLevel(r.compliancePct, 95, 80) || 'na'}">${bkPct(r.compliancePct)}</b>
      <span class="muted-sub">${r.counts.ok || 0}/${r.evaluated} đêm</span></td><td class="num bk-col-sched">${r.rpoHours ? bkNum(r.rpoHours) + ' giờ' : '—'}</td><td class="bk-col-sched">${extra}</td></tr>`;
  }).join('');
  const legend = Object.entries(BK_NIGHT).map(([k, m]) => `<span class="bk-legend-item"><span class="bk-cell ${m.cls}">${m.sym}</span>${m.label}${counts[k] ? ` (${counts[k]})` : ''}</span>`).join('')
    + '<span class="bk-legend-item"><span class="bk-cell ok is-full">✓</span>Đêm Full (viền đậm)</span>';
  const unm = (sc.unmappedPolicies || []);
  const pct = sc.compliancePct, lv = bkPctLevel(pct, 95, 80), tone = lv && lv !== 'ok' ? `tone-${lv}` : '';
  const bad = (counts.failed || 0) + (counts.missing || 0);
  const verdict = uiVerdict(lv || 'info', `${nights.length} đêm gần nhất`,
    !lv ? 'Chưa đủ dữ liệu: chưa có đêm nào để đánh giá lịch.'
      : `Tuân thủ lịch ${bkPct(pct)}: ${bkNum(counts.ok || 0)} / ${bkNum(sc.evaluated || 0)} đêm đạt, ${bkNum(bad)} đêm lỗi hoặc không chạy.`, [], 'Kết luận tuân thủ lịch');
  return `
    ${verdict}
    <div class="kpi-strip-wrap">${uiKpiStrip([
      { label: 'Tuân thủ lịch', valueHtml: `<span class="${tone}">${bkPct(pct)}</span>`, sub: `${counts.ok || 0} / ${sc.evaluated || 0} đêm đạt trong ${nights.length} đêm gần nhất` },
      { label: 'Lỗi / thiếu', valueHtml: `<span class="${bad ? 'tone-crit' : ''}">${bkNum(bad)}</span>`, sub: `${counts.failed || 0} đêm có client lỗi · ${counts.missing || 0} đêm không chạy` },
      { label: 'Trễ / sai loại', valueHtml: `<span class="${(counts.late || 0) + (counts.wrongtype || 0) ? 'tone-warn' : ''}">${bkNum((counts.late || 0) + (counts.wrongtype || 0))}</span>`, sub: `Kết thúc sau giờ kết thúc + ${sc.graceMinutes} phút · đêm Full không chạy Full` },
      { label: 'Nguồn lịch', value: bkNum((sc.rules || []).length), sub: `${sc.mode === 'fixed' ? 'Chế độ khung cố định' : 'Chế độ đọc từ NetBackup'} · ${nbN} theo NetBackup · ${fxN} theo khung ${sc.fixedWindow || ''} · ${manN} thủ công / Excel` },
    ])}</div>
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Tuân thủ lịch theo từng đêm</div>
        <p class="panel-sub">Mỗi đêm backup tính từ ${sc.cutoffHour}:00 hôm đó đến trước ${sc.cutoffHour}:00 hôm sau — job chạy qua nửa đêm (20:00 → 04:00) thuộc đêm bắt đầu. Đạt = mọi client có bản backup thành công, đúng loại (Full / Incremental), xong trước giờ kết thúc + ${sc.graceMinutes} phút. Bấm, rê chuột hoặc Tab tới một ô để xem chi tiết ở dòng bên dưới.</p></div></div>
      <div class="bk-legend">${legend}</div>
      <p class="bk-night-detail" id="bkNightDetail" role="status" aria-live="polite">Chọn một ô trong bảng để xem chi tiết đêm đó.</p>
      <div class="table-scroll"><table class="data-table bk-sched-table"><thead><tr><th>Hệ thống / policy</th><th class="bk-col-sched">Lịch</th>${head}<th class="num">Tuân thủ</th><th class="num bk-col-sched">RPO</th><th class="bk-col-sched"></th></tr></thead>
      <tbody>${rows || `<tr><td colspan="${nights.length + 5}" class="empty-note">Chưa có lịch nào — đồng bộ NetBackup (lịch đọc tự động từ policy) hoặc khai báo lịch bên dưới.</td></tr>`}</tbody></table></div>
      ${unm.length ? `<div class="row-count">Policy chưa có lịch (không có schedule Full / Incremental có cửa sổ, hoặc đã tắt tự đọc): ${esc(unm.slice(0, 20).join(', '))}${unm.length > 20 ? '…' : ''}</div>` : ''}
    </section>
    ${bkScheduleEditor()}`;
}

function bkScheduleEditor() {
  const st = bkState();
  const ed = st.sched;
  if (!ed) {
    return `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lịch thủ công / nhập Excel</div>
      <p class="panel-sub">Mặc định lịch được đọc tự động từ schedule của từng policy NetBackup. Khai báo thủ công khi muốn gom nhiều policy thành một hệ thống, hoặc áp lịch đã duyệt khác với cấu hình NetBackup — lịch thủ công được ưu tiên cho các policy nó bao gồm.</p></div>
      ${uiIsAdmin() ? `<div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-bk-action="sched-open"><i data-lucide="calendar-cog"></i>Quản lý lịch thủ công</button></div>` : `<span class="muted-sub">${ADMIN_ONLY_NOTE}</span>`}</div></section>`;
  }
  const dayBoxes = (i, field, days) => BK_DAYS.map((d, k) => `<label class="bk-day"><input type="checkbox" data-sched="${i}" data-field="${field}" data-day="${k}" ${days.includes(k) ? 'checked' : ''}/>${d}</label>`).join('');
  const rows = ed.rules.map((r, i) => `<tr>
    <td><input type="text" data-sched="${i}" data-field="system" value="${esc(r.system)}" placeholder="Tên hệ thống"/></td>
    <td><input type="text" data-sched="${i}" data-field="policyPatterns" value="${esc(r.policyPatterns || '')}" placeholder="vd P-CORE-EQ-*, VM-EQUITY"/>
      <span class="muted-sub bk-wrap">${(r.policies || []).length ? esc(r.policies.join(', ')) : '<b class="tone-warn">Chưa khớp policy nào</b>'}</span></td>
    <td class="bk-days">${dayBoxes(i, 'fullDays', r.fullDays)}</td><td class="bk-days">${dayBoxes(i, 'incrDays', r.incrDays)}</td>
    <td><input type="text" class="bk-hhmm" data-sched="${i}" data-field="startTime" value="${esc(r.startTime)}" placeholder="20:00" maxlength="5"/></td>
    <td><input type="text" class="bk-hhmm" data-sched="${i}" data-field="endTime" value="${esc(r.endTime)}" placeholder="04:00" maxlength="5"/></td>
    <td><input type="number" min="0" data-sched="${i}" data-field="retentionDays" value="${r.retentionDays ?? ''}" style="width:70px"/></td>
    <td><input type="checkbox" data-sched="${i}" data-field="enabled" ${r.enabled ? 'checked' : ''}/></td>
    <td><button class="btn btn-ghost btn-sm" type="button" data-bk-action="sched-del" data-i="${i}">Xoá</button></td></tr>`).join('');
  return `<section class="table-card">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lịch thủ công / nhập Excel</div>
      <p class="panel-sub">Cột “Policy”: tên policy NetBackup thuộc hệ thống, phân cách bằng dấu phẩy, dùng * cho mẫu tên. Nhập file theo mẫu HSC-Backup-Management (tên hệ thống, Monday…Sunday, Full Backup, Start time / End Time, Retention): hệ thống đã có giữ nguyên phần gán policy.</p></div>
      <div class="panel-toolbar">
        <label class="btn btn-secondary btn-sm"><i data-lucide="upload"></i>Nhập Excel<input type="file" accept=".xlsx" data-bk-action="sched-import" hidden/></label>
        <button class="btn btn-secondary btn-sm" type="button" data-bk-action="sched-add">Thêm hệ thống</button>
        <button class="btn btn-ghost btn-sm" type="button" data-bk-action="sched-close">Đóng</button>
        <button class="btn btn-primary btn-sm" type="button" data-bk-action="sched-save">Lưu lịch</button>
      </div></div>
    ${st.schedMsg ? `<p class="logo-upload-hint">${esc(st.schedMsg)}</p>` : ''}
    <div class="table-scroll"><table class="data-table bk-sched-edit"><thead><tr><th>Hệ thống</th><th>Policy</th><th>Ngày Full</th><th>Ngày Incremental</th><th>Bắt đầu</th><th>Kết thúc</th><th>Giữ Full (ngày)</th><th>Bật</th><th></th></tr></thead>
    <tbody>${rows || uiEmptyRow(9, 'Chưa có lịch thủ công — đang dùng lịch đọc từ NetBackup.')}</tbody></table></div>
    ${ed.unmappedPolicies && ed.unmappedPolicies.length ? `<div class="row-count">Policy chưa thuộc lịch thủ công nào: ${esc(ed.unmappedPolicies.slice(0, 30).join(', '))}</div>` : ''}
  </section>`;
}

async function bkScheduleOpen() {
  const st = bkState();
  try { st.sched = await api.backup.getSchedules(); st.schedMsg = ''; }
  catch (err) { bkSetStatus(`Không tải được lịch: ${err.message}`, true); return; }
  renderBackupBody();
}

function bkScheduleCollect() {
  const st = bkState();
  return st.sched.rules.map(r => ({ system: r.system, policyPatterns: r.policyPatterns || '', fullDays: r.fullDays, incrDays: r.incrDays,
    startTime: r.startTime, endTime: r.endTime, retentionDays: r.retentionDays === '' ? null : r.retentionDays, enabled: r.enabled, note: r.note || null }));
}
