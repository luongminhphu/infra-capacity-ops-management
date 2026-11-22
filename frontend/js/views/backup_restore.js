/* =========================================================
   Backup → Client & RPO → “Điểm khôi phục & giả định”: one client's restore points from the NetBackup catalog
   (6-week calendar, long-term points, the images a restore of each day needs) and a what-if: the client's current
   policy against a policy typed here, both on the baseline of its real backups (newest Full size, daily change of
   its Incrementals). Data: GET /api/dr/clients/{key}, POST /api/dr/simulate (dr/simulate — pure, nothing stored).
   ========================================================= */
const BK_RP_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const BK_RP_STATE = { ok: 'Restore được', broken: 'Gãy chuỗi', expired: 'Đã hết hạn', future: 'Chưa chạy' };
const bkRp = { key: null, client: null, data: null, sim: null, form: null, pick: {} };

const bkRpDay = (iso) => { const d = new Date(iso); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };
const bkRpLocalDate = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const bkRpDate = (iso) => iso ? `${bkRpDay(iso)}/${new Date(iso).getFullYear()}` : null;
const bkRpKind = (r) => r.kind === 'FULL' ? 'Full' : r.kind === 'INCR' ? 'Incr' : 'Khác';

async function bkRestoreOpen(key, client) {
  const dlg = uiDialog('bkRpDialog', { title: `Điểm khôi phục — ${client}`, className: 'bk-rp-dialog' });
  Object.assign(bkRp, { key, client, data: null, sim: null, form: null, pick: {}, dlg });
  dlg.body.innerHTML = uiLoading('Đang đọc catalog NetBackup…');
  dlg.open();
  if (!dlg.el.dataset.bound) {
    dlg.el.dataset.bound = '1';
    dlg.el.addEventListener('click', bkRpClick);
    dlg.el.addEventListener('change', bkRpChange);
  }
  try {
    bkRp.data = await api.bkRestorePoints(key);
  } catch (err) {
    dlg.body.innerHTML = uiError(`Không đọc được điểm khôi phục: ${err.message}`);
    return;
  }
  const d = bkRp.data, b = d.baseline || {};
  const cur = (d.policies || [])[0];
  bkRp.form = { sizeGB: b.sizeGB ?? '', changePct: b.changePct ?? 2, current: cur ? cur.name : '',
    proposal: (cur ? cur.schedules : [{ name: 'full-weekly', type: 'FULL', days: [5], start: '20:00', retentionDays: 42 },
      { name: 'incr-daily', type: 'INCR', days: [0, 1, 2, 3, 4, 6], start: '20:00', retentionDays: 31 }]).map(s => ({ ...s })) };
  bkRpRender();
}

/* Days of the 6 weeks up to today (Monday first) from catalog points — same shape as dr/simulate calendar. */
function bkRpActualDays(points) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const start = new Date(today); start.setDate(today.getDate() - ((today.getDay() + 6) % 7) - 35);
  const by = {};
  points.forEach(p => { (by[bkRpLocalDate(p.at)] ||= []).push({ at: p.at, schedule: p.schedule, kind: p.kind, state: p.restorable ? 'ok' : 'broken' }); });
  return Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); const k = bkRpLocalDate(d);
    return { date: k, runs: (by[k] || []).sort((a, b) => a.at.localeCompare(b.at)) }; });
}

function bkRpCalendar(days, cal) {
  const sel = bkRp.pick[cal];
  return `<div class="bk-rp-cal" role="grid" aria-label="Lịch điểm khôi phục 6 tuần">
    <div class="bk-rp-row" role="row">${BK_RP_DAYS.map(d => `<span class="bk-rp-dow" role="columnheader">${d}</span>`).join('')}</div>
    ${Array.from({ length: days.length / 7 }, (_, w) => `<div class="bk-rp-row" role="row">${days.slice(w * 7, w * 7 + 7).map(d => {
      const label = d.runs.length ? d.runs.map(r => `${bkRpKind(r)} ${r.schedule || ''} — ${BK_RP_STATE[r.state] || ''}`).join('; ') : 'không có bản backup';
      return `<button type="button" role="gridcell" class="bk-rp-day${sel === d.date ? ' on' : ''}" data-rp-cal="${esc(cal)}" data-rp-day="${esc(d.date)}"
        aria-label="${esc(`${bkRpDay(d.date)}: ${label}`)}"${d.runs.some(r => r.state === 'ok' || r.state === 'broken') ? '' : ' data-empty'}>
        <span class="bk-rp-d">${bkRpDay(d.date)}</span>
        ${d.runs.map(r => `<span class="bk-rp-run ${r.kind === 'FULL' ? 'full' : 'incr'} st-${esc(r.state)}">${bkRpKind(r)}<small>${esc(r.schedule || '')}</small></span>`).join('')}
      </button>`; }).join('')}</div>`).join('')}
    <p class="bk-rp-legend"><span class="bk-rp-run full st-ok">Full</span><span class="bk-rp-run incr st-ok">Incr</span>
      <span class="bk-rp-run incr st-broken">Gãy chuỗi</span><span class="bk-rp-run incr st-expired">Đã hết hạn</span><span class="bk-rp-run incr st-future">Chưa chạy</span></p>
  </div>`;
}

/* The images a restore of the picked day needs (newest point of that day). */
function bkRpChain(points, cal) {
  const day = bkRp.pick[cal];
  const p = day && points.filter(x => bkRpLocalDate(x.at) === day).sort((a, b) => b.at.localeCompare(a.at))[0];
  if (!p) return uiNote('Chọn một ngày trên lịch để xem cần những bản backup nào.');
  const chain = p.chain.map(c => `${bkRpKind(c)} ${bkRpDay(c.at)} (${uiNumber(c.sizeGB, 1)} GB)`).join(' + ');
  return `<div class="bk-rp-chain">${uiPill(p.restorable ? 'ok' : 'crit', p.restorable ? 'Restore được' : 'Không restore được')}
    <p><b>${uiDateTime(p.at)}</b> · ${esc(p.policy || '—')} / ${esc(p.schedule || '—')}</p>
    <p>${p.restorable ? `Cần ${p.images} image: ${esc(chain)}. Đọc ${uiNumber(p.readGB, 1)} GB.`
      : 'Một bản trong chuỗi (Full gốc hoặc Incremental trước đó) đã hết hạn, nên không ghép được bản khôi phục.'}</p>
    ${p.expiresAt ? `<p class="muted-sub">Hết hạn ${uiDateTime(p.expiresAt)}</p>` : ''}</div>`;
}

/* Long-term points: the newest restorable point of each month before the 6-week calendar. */
function bkRpLongTerm(points, days) {
  const first = days[0].date, by = {};
  points.filter(p => p.restorable && bkRpLocalDate(p.at) < first).forEach(p => { const m = bkRpLocalDate(p.at).slice(0, 7); if (!by[m] || by[m].at < p.at) by[m] = p; });
  const months = Object.keys(by).sort().reverse();
  if (!months.length) return '';
  return `<h4>Điểm khôi phục dài hạn</h4><ul class="bk-rp-long">${months.map(m => `<li><b>${m.slice(5)}/${m.slice(0, 4)}</b><span>${bkRpKind(by[m])} ${bkRpDay(by[m].at)} · ${uiNumber(by[m].readGB, 0)} GB</span></li>`).join('')}</ul>`;
}

function bkRpFacts(d) {
  const s = d.summary, b = d.baseline, vm = d.vm;
  const base = !b ? 'Chưa có bản Full nào để làm baseline.'
    : `${b.sizeSource === 'full' ? `Full ${uiNumber(b.sizeGB, 1)} GB ngày ${bkRpDate(b.fullAt)}` : `dung lượng đã dùng của VM ${uiNumber(b.sizeGB, 1)} GB`} · thay đổi ${b.changePct != null ? `${uiNumber(b.changePct, 2)} %/ngày (trung vị ${b.samples} Incr)` : 'chưa rõ'} · nguồn ${b.from === 'jobs' ? 'job backup' : 'catalog'}`;
  return uiKpiStrip([
    { label: 'VM', value: vm ? vm.name : 'Không khớp VM', subHtml: vm ? `<span class="mono">IP ${esc(vm.ip || '—')}</span>` : esc('Client không khớp VM nào trong vCenter') },
    { label: 'Dung lượng VM', value: vm ? uiNumber(vm.usedGB, 1) : '—', unit: 'GB', sub: vm && vm.provGB != null ? `cấp phát ${uiNumber(vm.provGB, 1)} GB` : '' },
    { label: 'Dung lượng backup', value: uiNumber(s.storedGB, 1), unit: 'GB', sub: `Full gần nhất ${uiNumber(s.lastFullGB, 1)} GB · Incr TB ${uiNumber(s.avgIncrGB, 1)} GB`,
      tip: 'Tổng dung lượng các image còn hạn của client trong catalog, trước dedup / nén.' },
    { label: 'Điểm khôi phục', value: `${uiNumber(s.restorable)} / ${uiNumber(s.points)}`, sub: s.oldest ? `cũ nhất ${bkRpDate(s.oldest)}` : '',
      tip: 'Số image còn hạn ghép được thành bản khôi phục / tổng số image còn hạn.' },
    { label: 'Đọc khi restore', value: uiNumber(s.maxReadGB, 1), unit: 'GB', sub: 'trường hợp xấu nhất', tip: 'Full gốc + các Incremental phải đọc để khôi phục điểm cần nhiều image nhất.' },
  ]) + `<p class="bk-rp-base"><b>Baseline cho giả định:</b> ${esc(base)}</p>`;
}

/* ---------- what-if: schedule editor ---------- */
function bkRpRepeat(s) { return s.monthDay ? 'monthDay' : s.nth ? 'nth' : 'weekly'; }

function bkRpSchedRow(s, i) {
  const rep = bkRpRepeat(s);
  const when = rep === 'weekly'
    ? `<span class="bk-rp-days">${BK_RP_DAYS.map((d, k) => `<label><input type="checkbox" data-rp-f="day" data-i="${i}" value="${k}" ${(s.days || []).includes(k) ? 'checked' : ''}>${d}</label>`).join('')}</span>`
    : rep === 'monthDay'
      ? `<input type="number" min="1" max="31" data-rp-f="monthDay" data-i="${i}" value="${esc(s.monthDay ?? 1)}" aria-label="Ngày trong tháng">`
      : `<select data-rp-f="nth" data-i="${i}" aria-label="Tuần trong tháng">${[1, 2, 3, 4, 5].map(n => `<option value="${n}" ${s.nth === n ? 'selected' : ''}>Tuần ${n}</option>`).join('')}</select>
         <select data-rp-f="weekday" data-i="${i}" aria-label="Thứ">${BK_RP_DAYS.map((d, k) => `<option value="${k}" ${s.weekday === k ? 'selected' : ''}>${d}</option>`).join('')}</select>`;
  return `<tr>
    <td data-l="Schedule"><input type="text" data-rp-f="name" data-i="${i}" value="${esc(s.name)}" aria-label="Tên schedule" maxlength="64"></td>
    <td data-l="Loại"><select data-rp-f="type" data-i="${i}" aria-label="Loại"><option value="FULL" ${s.type === 'FULL' ? 'selected' : ''}>Full</option>
      <option value="INCR" ${s.type === 'INCR' && !s.cumulative ? 'selected' : ''}>Differential</option>
      <option value="CUMUL" ${s.type === 'INCR' && s.cumulative ? 'selected' : ''}>Cumulative</option></select></td>
    <td data-l="Lặp"><select data-rp-f="repeat" data-i="${i}" aria-label="Lặp"><option value="weekly" ${rep === 'weekly' ? 'selected' : ''}>Theo thứ</option>
      <option value="monthDay" ${rep === 'monthDay' ? 'selected' : ''}>Ngày trong tháng</option><option value="nth" ${rep === 'nth' ? 'selected' : ''}>Thứ của tuần N</option></select></td>
    <td data-l="Ngày chạy">${when}</td>
    <td data-l="Giờ"><input type="time" data-rp-f="start" data-i="${i}" value="${esc(s.start)}" aria-label="Giờ bắt đầu"></td>
    <td data-l="Giữ (ngày)"><input type="number" min="1" max="3660" data-rp-f="retentionDays" data-i="${i}" value="${esc(s.retentionDays)}" aria-label="Giữ (ngày)"></td>
    <td><button type="button" class="btn btn-ghost btn-sm" data-rp-act="del" data-i="${i}" aria-label="Xoá schedule ${esc(s.name)}"><i data-lucide="trash-2"></i></button></td></tr>`;
}

function bkRpWhatIf() {
  const f = bkRp.form, pols = bkRp.data.policies || [];
  const cur = pols.find(p => p.name === f.current);
  return `<section class="bk-rp-sec"><h3>Giả định policy mới</h3>
    <p class="muted-sub">Cả hai policy chạy trên cùng baseline lấy từ backup thật của client. Sửa dung lượng hoặc tỷ lệ thay đổi nếu muốn thử mức khác.</p>
    <div class="form-grid bk-rp-inputs">
      <label class="field"><span>Dung lượng Full (GB)</span><input type="number" min="1" step="0.1" data-rp-f="sizeGB" value="${esc(f.sizeGB)}"></label>
      <label class="field"><span>Thay đổi mỗi ngày (%)</span><input type="number" min="0" max="100" step="0.1" data-rp-f="changePct" value="${esc(f.changePct)}"></label>
      <label class="field"><span>Policy hiện tại</span><select data-rp-f="current">${pols.length ? pols.map(p => `<option ${p.name === f.current ? 'selected' : ''}>${esc(p.name)}</option>`).join('') : '<option value="">Không có</option>'}</select></label>
    </div>
    ${cur ? `<p class="bk-rp-cur"><b>Hiện tại:</b> ${cur.schedules.map(s => esc(bkRpSchedText(s))).join(' · ') || 'không có schedule đọc được'}</p>` : ''}
    <div class="table-wrap"><table class="data-table bk-rp-sched"><caption class="sr-only">Schedule của policy giả định</caption>
      <thead><tr><th>Schedule</th><th>Loại</th><th>Lặp</th><th>Ngày chạy</th><th>Giờ</th><th>Giữ (ngày)</th><th><span class="sr-only">Xoá</span></th></tr></thead>
      <tbody>${f.proposal.map(bkRpSchedRow).join('')}</tbody></table></div>
    <div class="hm-d-actions"><button type="button" class="btn btn-secondary btn-sm" data-rp-act="add"><i data-lucide="plus"></i>Thêm schedule</button>
      <button type="button" class="btn btn-primary btn-sm" data-rp-act="run"><i data-lucide="play"></i>So sánh</button></div>
    <p class="src-result" id="bkRpMsg" role="status"></p>
    <div id="bkRpResult">${bkRp.sim ? bkRpCompare() : ''}</div></section>`;
}

function bkRpSchedText(s) {
  const when = s.monthDay ? `ngày ${s.monthDay} hằng tháng` : s.nth ? `${BK_RP_DAYS[s.weekday]} tuần ${s.nth} hằng tháng` : (s.days || []).map(d => BK_RP_DAYS[d]).join(', ');
  return `${s.name}: ${s.type === 'FULL' ? 'Full' : s.cumulative ? 'Cumulative' : 'Incr'} ${when} ${s.start}, giữ ${s.retentionDays} ngày`;
}

function bkRpCompare() {
  const [a, b] = bkRp.sim.scenarios, real = bkRp.data.summary;
  const row = (label, f, digits = 0, tip) => `<tr><th scope="row">${esc(label)}${tip ? uiInfo(tip, label) : ''}</th>
    <td class="num">${f(real, 'real') ?? '—'}</td><td class="num">${f(a.summary) ?? '—'}</td><td class="num">${f(b.summary) ?? '—'}</td></tr>`;
  const n = (k, d = 0) => (s) => uiNumber(s[k], d);
  const days = (s) => bkRpDate(s.oldestRestorable);
  return `<div class="table-wrap"><table class="data-table bk-rp-cmp"><caption class="sr-only">So sánh policy hiện tại và giả định</caption>
    <thead><tr><th>Tiêu chí</th><th>Thực tế (catalog)</th><th>${esc(a.name)} (mô phỏng)</th><th>${esc(b.name)}</th></tr></thead><tbody>
    ${row('Điểm khôi phục còn hạn', n('points'))}
    ${row('Restore được', n('restorable'))}
    ${row('Gãy chuỗi', n('broken'), 0, 'Incremental còn hạn nhưng Full gốc hoặc Incremental trước nó đã hết hạn.')}
    ${row('Điểm trong 31 ngày', n('pointsLastMonth'))}
    ${row('Điểm cũ nhất restore được', days)}
    ${row('RPO tối đa (giờ)', n('rpoHours', 1), 1, 'Khoảng cách lớn nhất giữa hai điểm restore được trong 31 ngày gần nhất.')}
    ${row('Đọc khi restore – tốt nhất (GB)', n('minReadGB', 1))}
    ${row('Đọc khi restore – xấu nhất (GB)', n('maxReadGB', 1))}
    ${row('Dung lượng lưu (GB)', n('storedGB', 1), 1, 'Tổng image còn hạn khi đã ổn định, chưa tính dedup / nén.')}
    ${row('Ghi mỗi năm (GB)', (s, r) => r ? null : uiNumber(s.writtenPerYearGB, 1))}
    ${row('Full / Incr mỗi năm', (s, r) => r ? null : `${uiNumber(s.fullsPerYear)} / ${uiNumber(s.incrementalsPerYear)}`)}
    </tbody></table></div>
    <div class="bk-rp-two">${[a, b].map((s, i) => `<div><h4>${esc(s.name)}</h4>${bkRpCalendar(s.calendar, `sim${i}`)}${bkRpChain(s.points, `sim${i}`)}</div>`).join('')}</div>`;
}

function bkRpRender() {
  const d = bkRp.data, days = bkRpActualDays(d.points);
  bkRp.dlg.body.innerHTML = `${bkRpFacts(d)}
    <section class="bk-rp-sec"><h3>Điểm khôi phục hiện có</h3>
      ${d.points.length ? `<div class="bk-rp-two"><div>${bkRpCalendar(days, 'real')}</div><div>${bkRpChain(d.points, 'real')}${bkRpLongTerm(d.points, days)}</div></div>`
        : uiEmpty('Catalog chưa có image còn hạn của client này (catalog đọc lại mỗi 6 giờ).')}
      ${d.capturedAt ? `<p class="muted-sub">Catalog đọc lúc ${uiDateTime(d.capturedAt)}.</p>` : ''}</section>
    ${bkRpWhatIf()}`;
  refreshIcons();
}

function bkRpSchedules(list) {
  return list.map(s => ({ name: s.name, type: s.type, cumulative: !!s.cumulative, start: s.start, retentionDays: Number(s.retentionDays),
    days: s.monthDay || s.nth ? [] : s.days, monthDay: s.monthDay || null, nth: s.nth || null, weekday: s.nth ? s.weekday : null }));
}

async function bkRpRun() {
  const f = bkRp.form, cur = (bkRp.data.policies || []).find(p => p.name === f.current);
  if (!cur) { uiSetStatus('#bkRpMsg', 'Client chưa có policy hiện tại để so sánh.', 'error'); return; }
  uiSetStatus('#bkRpMsg', 'Đang mô phỏng…');
  try {
    bkRp.sim = await api.bkSimulate({ sizeGB: Number(f.sizeGB), changePct: Number(f.changePct),
      scenarios: [{ name: cur.name, schedules: bkRpSchedules(cur.schedules) }, { name: 'Giả định', schedules: bkRpSchedules(f.proposal) }] });
    bkRp.pick.sim0 = bkRp.pick.sim1 = null;
    $('#bkRpResult').innerHTML = bkRpCompare();
    uiSetStatus('#bkRpMsg', '');
    refreshIcons();
  } catch (err) { uiSetStatus('#bkRpMsg', err.message, 'error'); }
}

function bkRpClick(e) {
  const day = e.target.closest('[data-rp-day]');
  if (day) {
    const cal = day.dataset.rpCal;
    bkRp.pick[cal] = day.dataset.rpDay;
    if (cal === 'real') bkRpRender();
    else { $('#bkRpResult').innerHTML = bkRpCompare(); refreshIcons(); }
    $(`[data-rp-cal="${cal}"][data-rp-day="${day.dataset.rpDay}"]`, bkRp.dlg.el)?.focus();
    return;
  }
  const a = e.target.closest('[data-rp-act]');
  if (!a) return;
  const f = bkRp.form;
  if (a.dataset.rpAct === 'add') f.proposal.push({ name: `schedule-${f.proposal.length + 1}`, type: 'INCR', days: [0, 1, 2, 3, 4], start: '20:00', retentionDays: 14 });
  else if (a.dataset.rpAct === 'del') f.proposal.splice(Number(a.dataset.i), 1);
  else if (a.dataset.rpAct === 'run') { bkRpRun(); return; }
  bkRpRender();
}

function bkRpChange(e) {
  const t = e.target, k = t.dataset.rpF, f = bkRp.form;
  if (!k) return;
  if (k === 'sizeGB' || k === 'changePct' || k === 'current') { f[k] = t.value; if (k === 'current') bkRpRender(); return; }
  const s = f.proposal[Number(t.dataset.i)];
  if (k === 'day') s.days = [...t.closest('.bk-rp-days').querySelectorAll('input:checked')].map(x => Number(x.value));
  else if (k === 'type') { s.type = t.value === 'FULL' ? 'FULL' : 'INCR'; s.cumulative = t.value === 'CUMUL'; }
  else if (k === 'repeat') {
    s.monthDay = t.value === 'monthDay' ? (s.monthDay || 1) : null;
    s.nth = t.value === 'nth' ? (s.nth || 1) : null;
    s.weekday = t.value === 'nth' ? (s.weekday ?? 5) : null;
    if (t.value === 'weekly' && !(s.days || []).length) s.days = [5];
    bkRpRender();
  } else if (k === 'monthDay' || k === 'nth' || k === 'weekday' || k === 'retentionDays') s[k] = Number(t.value);
  else s[k] = t.value;
}
