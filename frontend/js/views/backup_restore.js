/* =========================================================
   Backup → Client & RPO → “Điểm khôi phục & thử policy”: one client's restore points from the NetBackup catalog
   (6-week calendar, long-term points, the images a restore of each day needs) and a what-if: the client's current
   policy against a policy typed here, both on the baseline of its real backups (newest Full size, daily change of
   its Incrementals). Data: dr/clients/{key}, dr/simulate (dr/simulate — pure, nothing stored).
   Calendars come from the server (Việt Nam days); BK_DAYS / bkDaysTxt from backup_schedule.js.
   ========================================================= */
const BK_RP_STATE = { ok: 'Restore được', broken: 'Gãy chuỗi', expired: 'Đã hết hạn', future: 'Chưa chạy' };
const BK_RP_SAME = 'Sửa ít nhất một giả định để so sánh';
const bkRp = { data: null, sim: null, form: null, pick: {}, dlg: null, base: null };

const bkRpDirty = () => !!(bkRp.dlg && bkRp.dlg.el.open && bkRp.form && JSON.stringify(bkRp.form) !== bkRp.base);
const bkRpNum = (v) => Number(String(v).replace(',', '.'));
const bkRpDay = (ymd) => `${ymd.slice(8, 10)}/${ymd.slice(5, 7)}`;          // calendar dates are 'YYYY-MM-DD' (Việt Nam day)
const bkRpKind = (r) => r.kind === 'FULL' ? 'Full' : r.kind === 'INCR' ? 'Incr' : 'Khác';
const bkRpCals = () => ({ real: bkRp.data && bkRp.data.calendar, sim0: bkRp.sim && bkRp.sim.scenarios[0].calendar, sim1: bkRp.sim && bkRp.sim.scenarios[1].calendar });
const bkRpPoints = (cal) => cal === 'real' ? bkRp.data.points : bkRp.sim.scenarios[cal === 'sim0' ? 0 : 1].points;

/* Why the catalog has nothing to restore from, in the client's own numbers. */
function bkRpWhyEmpty(c) {
  if (c && !c.lastSuccessAt) return 'Client này không có lần backup thành công nào trong 35 ngày, nên catalog NetBackup không có bản còn hạn để khôi phục.';
  return `Catalog không có bản còn hạn của client này${c ? ` dù lần backup thành công gần nhất là ${uiDateTime(c.lastSuccessAt, 'short')}` : ''}: bản đó đã hết hạn, hoặc catalog chưa được đọc lại sau lần đồng bộ.`;
}

async function bkRestoreOpen(key, client) {
  const dlg = uiDialog('bkRpDialog', { title: `Điểm khôi phục — ${client}`, className: 'bk-rp-dialog' });
  Object.assign(bkRp, { data: null, sim: null, form: null, pick: {}, dlg, client: ((bkState().summary || {}).clients || []).find(c => c.key === key) });
  dlg.body.innerHTML = uiLoading('Đang đọc catalog NetBackup…');
  dlg.open();
  dlg.el.querySelector('[data-ui-close]').onclick = async () => { if (!bkRpDirty() || await uiConfirmDiscard()) dlg.close(); };
  if (!dlg.el.dataset.bound) {
    dlg.el.addEventListener('cancel', async (e) => { if (!bkRpDirty()) return; e.preventDefault(); if (await uiConfirmDiscard()) dlg.el.close(); });
    dlg.el.dataset.bound = '1';
    dlg.el.addEventListener('click', bkRpClick);
    dlg.el.addEventListener('change', bkRpChange);
    dlg.el.addEventListener('input', (e) => { if (e.target.tagName === 'INPUT') bkRpChange(e); });
  }
  try {
    bkRp.data = await api.dr.client(key);
  } catch (err) {
    dlg.body.innerHTML = uiError(`Không đọc được điểm khôi phục: ${err.message}`);
    return;
  }
  const b = bkRp.data.baseline || {}, cur = (bkRp.data.policies || [])[0];
  const comma = (v) => String(v).replace('.', ',');
  bkRp.form = { sizeGB: comma(b.sizeGB ?? ''), changePct: comma(b.changePct ?? 2), current: cur ? cur.name : '',
    proposal: (cur ? cur.schedules : [{ name: 'full-weekly', type: 'FULL', days: [5], start: '20:00', retentionDays: 42 },
      { name: 'incr-daily', type: 'INCR', days: [0, 1, 2, 3, 4, 6], start: '20:00', retentionDays: 31 }]).map(s => ({ ...s })) };
  bkRp.base = JSON.stringify(bkRp.form);
  bkRpRender();
}

function bkRpCalendar(days, cal) {
  const sel = bkRp.pick[cal];
  return `<div class="bk-rp-cal" role="grid" aria-label="Lịch điểm khôi phục 6 tuần">
    <div class="bk-rp-row" role="row">${BK_DAYS.map(d => `<span class="bk-rp-dow" role="columnheader">${d}</span>`).join('')}</div>
    ${Array.from({ length: days.length / 7 }, (_, w) => `<div class="bk-rp-row" role="row">${days.slice(w * 7, w * 7 + 7).map(d => {
      const label = d.runs.length ? d.runs.map(r => `${bkRpKind(r)} ${r.schedule || ''} — ${BK_RP_STATE[r.state] || ''}`).join('; ') : 'không có bản backup';
      return `<button type="button" role="gridcell" class="bk-rp-day${sel === d.date ? ' on' : ''}" data-rp-cal="${cal}" data-rp-day="${esc(d.date)}"
        aria-label="${esc(`${bkRpDay(d.date)}: ${label}`)}"${d.runs.some(r => r.state === 'ok' || r.state === 'broken') ? '' : ' data-empty'}>
        <span class="bk-rp-d">${bkRpDay(d.date)}</span>
        ${d.runs.map(r => `<span class="bk-rp-run ${r.kind === 'FULL' ? 'full' : 'incr'} st-${esc(r.state)}">${bkRpKind(r)}<small>${esc(r.schedule || '')}</small></span>`).join('')}
      </button>`; }).join('')}</div>`).join('')}
    <p class="bk-rp-legend"><span class="bk-rp-run full st-ok">Full</span><span class="bk-rp-run incr st-ok">Incr</span>
      <span class="bk-rp-run incr st-broken">Gãy chuỗi</span><span class="bk-rp-run incr st-expired">Đã hết hạn</span><span class="bk-rp-run incr st-future">Chưa chạy</span></p>
  </div>`;
}

/* The images a restore of the picked day needs: the newest point of that day (matched by its run time). */
function bkRpChain(cal) {
  const day = (bkRpCals()[cal] || []).find(d => d.date === bkRp.pick[cal]);
  const run = day && day.runs.filter(r => r.state === 'ok' || r.state === 'broken').pop();
  const p = run && bkRpPoints(cal).find(x => x.at === run.at);
  if (!p && !day) return uiNote('Chọn một ngày trên lịch để xem cần những bản backup nào.');
  if (!p) {
    const end = Date.parse(`${day.date}T23:59:59+07:00`);
    const last = bkRpPoints(cal).filter(x => x.restorable && Date.parse(x.at) <= end).sort((a, b) => Date.parse(b.at) - Date.parse(a.at))[0];
    return uiNote(`Ngày ${uiDate(day.date)} ${day.date > uiTodayVn() ? 'chưa tới, chưa có bản backup' : 'không có bản backup'}. ${last ? `Bản restore được gần nhất trước đó: ${uiDateTime(last.at)} (${last.schedule || last.policy || '—'}).` : 'Trước ngày này không có bản nào còn restore được.'}`);
  }
  const chain = (p.chain || []).map(c => `${bkRpKind(c)} ${uiDateTime(c.at, 'date')} (${uiNumber(c.sizeGB, 1)} GB)`).join(' + ');
  return `${uiLevelPill(p.restorable ? 'ok' : 'crit')} <b>${p.restorable ? 'Restore được' : 'Không restore được'}</b>
    <p><b>${uiDateTime(p.at)}</b> · ${esc(p.policy || '—')} / ${esc(p.schedule || '—')}</p>
    <p>${p.restorable ? `Cần ${p.images} image: ${esc(chain)}. Đọc ${uiNumber(p.readGB, 1)} GB.`
      : 'Một bản trong chuỗi (Full gốc hoặc Incremental trước đó) đã hết hạn, nên không ghép được bản khôi phục.'}</p>
    ${p.expiresAt ? `<p class="muted-sub">Hết hạn ${uiDateTime(p.expiresAt)}</p>` : ''}`;
}

const bkRpChainBox = (cal) => `<div class="bk-rp-chain" id="bkRpChain-${cal}" aria-live="polite">${bkRpChain(cal)}</div>`;

function bkRpLongTerm(rows) {
  if (!rows.length) return '';
  return `<h4>Điểm khôi phục dài hạn</h4><ul class="bk-rp-long">${rows.map(r => `<li><b>${r.month.slice(5)}/${r.month.slice(0, 4)}</b>
    <span>${bkRpKind(r)} ${uiDateTime(r.at, 'date')} · ${uiNumber(r.readGB, 0)} GB</span></li>`).join('')}</ul>`;
}

function bkRpFacts(d) {
  const s = d.summary, b = d.baseline, vm = d.vm;
  const base = !b ? 'Chưa có bản Full nào làm số liệu gốc.'
    : `${b.sizeSource === 'full' ? `Full ${uiNumber(b.sizeGB, 1)} GB ngày ${uiDateTime(b.fullAt, 'date')}` : `dung lượng đã dùng của VM ${uiNumber(b.sizeGB, 1)} GB`} · thay đổi ${b.changePct != null ? `${uiNumber(b.changePct, 2)}\u00a0%/ngày (trung vị ${b.samples} Incr)` : 'chưa rõ'} · nguồn ${b.from === 'jobs' ? 'job backup' : 'catalog'}`;
  return uiKpiStrip([
    { label: 'VM', value: vm ? vm.name : 'Không khớp VM', subHtml: vm ? `<span class="mono">IP ${esc(vm.ip || '—')}</span>` : esc('Client không khớp VM nào trong vCenter') },
    { label: 'Dung lượng VM', value: vm ? uiNumber(vm.usedGB, 1) : '—', unit: 'GB', sub: vm && vm.provGB != null ? `cấp phát ${uiNumber(vm.provGB, 1)} GB` : '' },
    { label: 'Dung lượng backup', value: uiNumber(s.storedGB, 1), unit: 'GB', sub: `Full gần nhất ${uiNumber(s.lastFullGB, 1)} GB · Incr trung bình ${uiNumber(s.avgIncrGB, 1)} GB`,
      tip: 'Tổng dung lượng các image còn hạn của client trong catalog, trước dedup / nén.' },
    { label: 'Điểm khôi phục', value: `${uiNumber(s.restorable)} / ${uiNumber(s.points)}`, sub: s.oldest ? `cũ nhất ${uiDateTime(s.oldest, 'date')}` : '',
      tip: 'Số image còn hạn ghép được thành bản khôi phục / tổng số image còn hạn.' },
    { label: 'Đọc khi restore', value: uiNumber(s.maxReadGB, 1), unit: 'GB', sub: 'trường hợp xấu nhất', tip: 'Full gốc + các Incremental phải đọc để khôi phục điểm cần nhiều image nhất.' },
  ]) + `<p class="bk-rp-base"><b>Số liệu gốc cho giả định:</b> ${esc(base)}</p>`;
}

/* ---------- what-if: schedule editor ---------- */
const bkRpRepeat = (s) => s.monthDay ? 'monthDay' : s.nth ? 'nth' : 'weekly';

function bkRpSchedRow(s, i) {
  const rep = bkRpRepeat(s);
  const when = rep === 'weekly'
    ? `<span class="bk-rp-days">${BK_DAYS.map((d, k) => `<label><input type="checkbox" data-rp-f="day" data-i="${i}" value="${k}" ${(s.days || []).includes(k) ? 'checked' : ''}>${d}</label>`).join('')}</span>`
    : rep === 'monthDay'
      ? `<input type="number" min="1" max="31" data-rp-f="monthDay" data-i="${i}" value="${esc(s.monthDay ?? 1)}" aria-label="Ngày trong tháng">`
      : `<select data-rp-f="nth" data-i="${i}" aria-label="Tuần trong tháng">${[1, 2, 3, 4, 5].map(n => `<option value="${n}" ${s.nth === n ? 'selected' : ''}>Tuần ${n}</option>`).join('')}</select>
         <select data-rp-f="weekday" data-i="${i}" aria-label="Thứ">${BK_DAYS.map((d, k) => `<option value="${k}" ${s.weekday === k ? 'selected' : ''}>${d}</option>`).join('')}</select>`;
  return `<tr>
    <td data-l="Schedule"><input type="text" data-rp-f="name" data-i="${i}" value="${esc(s.name)}" aria-label="Tên schedule" maxlength="64"></td>
    <td data-l="Loại"><select data-rp-f="type" data-i="${i}" aria-label="Loại"><option value="FULL" ${s.type === 'FULL' ? 'selected' : ''}>Full</option>
      <option value="INCR" ${s.type === 'INCR' && !s.cumulative ? 'selected' : ''}>Differential</option>
      <option value="CUMUL" ${s.type === 'INCR' && s.cumulative ? 'selected' : ''}>Cumulative</option></select></td>
    <td data-l="Lặp"><select data-rp-f="repeat" data-i="${i}" aria-label="Lặp"><option value="weekly" ${rep === 'weekly' ? 'selected' : ''}>Theo thứ</option>
      <option value="monthDay" ${rep === 'monthDay' ? 'selected' : ''}>Ngày trong tháng</option><option value="nth" ${rep === 'nth' ? 'selected' : ''}>Thứ của tuần N</option></select></td>
    <td data-l="Ngày chạy">${when}</td>
    <td data-l="Giờ"><input ${UI_TIME_ATTRS} data-rp-f="start" data-i="${i}" value="${esc(s.start)}" aria-label="Giờ bắt đầu"></td>
    <td data-l="Giữ (ngày)"><input type="number" min="1" max="3660" data-rp-f="retentionDays" data-i="${i}" value="${esc(s.retentionDays)}" aria-label="Giữ (ngày)"></td>
    <td><button type="button" class="btn btn-ghost btn-sm" data-rp-act="del" data-i="${i}" aria-label="Xoá schedule ${esc(s.name)}"><i data-lucide="trash-2"></i></button></td></tr>`;
}

function bkRpSchedText(s) {
  const when = s.monthDay ? `ngày ${s.monthDay} hằng tháng` : s.nth ? `${BK_DAYS[s.weekday]} tuần ${s.nth} hằng tháng` : bkDaysTxt(s.days);
  // these days are calendar days; the schedule compliance tab counts nights, so say which night an early start belongs to
  const early = !s.monthDay && !s.nth && Number(String(s.start).slice(0, 2)) < bkCutoff() && (s.days || []).length < 7;
  const night = early ? ` (đêm ${bkDaysTxt(s.days.map(d => (d + 6) % 7))})` : '';
  return `${s.name}: ${s.type === 'FULL' ? 'Full' : s.cumulative ? 'Cumulative' : 'Incr'} ${when} ${s.start}${night}, giữ ${s.retentionDays} ngày`;
}

function bkRpForm() {
  const f = bkRp.form, pols = bkRp.data.policies || [];
  const cur = pols.find(p => p.name === f.current);
  return `<div class="bk-rp-inputs">
      <label class="field"><span>Dung lượng Full (GB)</span><input type="text" inputmode="decimal" data-rp-f="sizeGB" value="${esc(f.sizeGB)}"></label>
      <label class="field"><span>Thay đổi mỗi ngày (%)</span><input type="text" inputmode="decimal" data-rp-f="changePct" value="${esc(f.changePct)}"></label>
      <label class="field"><span>Policy hiện tại</span><select data-rp-f="current">${pols.length ? pols.map(p => `<option ${p.name === f.current ? 'selected' : ''}>${esc(p.name)}</option>`).join('') : '<option value="">Không có</option>'}</select></label>
    </div>
    ${cur ? `<p class="bk-rp-cur"><b>Hiện tại:</b> ${cur.schedules.map(s => esc(bkRpSchedText(s))).join(' · ') || 'không có schedule đọc được'}</p>` : ''}
    <div class="table-wrap"><table class="data-table bk-rp-sched"><caption class="sr-only">Schedule của policy giả định</caption>
      <thead><tr><th>Schedule</th><th>Loại</th><th>Lặp</th><th>Ngày chạy</th><th>Giờ</th><th>Giữ (ngày)</th><th><span class="sr-only">Xoá</span></th></tr></thead>
      <tbody>${f.proposal.map(bkRpSchedRow).join('')}</tbody></table></div>`;
}

function bkRpCompare() {
  const [a, b] = bkRp.sim.scenarios, real = bkRp.data.summary;
  // delta = after (b) − before (a), signed, for numeric rows only
  const delta = (k, d) => {
    const [u, v] = [a.summary[k], b.summary[k]];
    if (u == null || v == null) return '—';
    const x = Number((v - u).toFixed(d));   // round first: no "+0,0" / "-0,0"
    return Number.isFinite(x) ? `${x > 0 ? '+' : ''}${uiNumber(x, d)}` : '—';
  };
  const row = (label, f, tip, dk) => `<tr><th scope="row">${esc(label)}${tip ? uiInfo(tip, label) : ''}</th>
    <td class="num">${f(real, true) ?? '—'}</td><td class="num">${f(a.summary) ?? '—'}</td><td class="num">${f(b.summary) ?? '—'}</td>
    <td class="num">${dk ? delta(dk[0], dk[1]) : '—'}</td></tr>`;
  const n = (k, d = 0) => (s) => uiNumber(s[k], d);
  const simOnly = (f) => (s, isReal) => isReal ? null : f(s);
  return `<div class="table-wrap"><table class="data-table bk-rp-cmp"><caption class="sr-only">So sánh policy hiện tại và giả định</caption>
    <thead><tr><th>Tiêu chí</th><th>Thực tế (catalog)</th><th>${esc(a.name)} (mô phỏng)</th><th>${esc(b.name)}</th><th>Δ (sau − trước)</th></tr></thead><tbody>
    ${row('Điểm khôi phục còn hạn', n('points'), null, ['points', 0])}
    ${row('Restore được', n('restorable'), null, ['restorable', 0])}
    ${row('Gãy chuỗi', n('broken'), 'Incremental còn hạn nhưng Full gốc hoặc Incremental trước nó đã hết hạn.', ['broken', 0])}
    ${row('Điểm trong 31 ngày', n('pointsLastMonth'), null, ['pointsLastMonth', 0])}
    ${row('Điểm cũ nhất restore được', (s) => s.oldestRestorable ? uiDateTime(s.oldestRestorable, 'date') : null)}
    ${row('RPO tối đa (giờ)', n('rpoHours', 1), 'Khoảng cách lớn nhất giữa hai điểm restore được trong 31 ngày gần nhất.', ['rpoHours', 1])}
    ${row('Đọc khi restore – tốt nhất (GB)', n('minReadGB', 1), null, ['minReadGB', 1])}
    ${row('Đọc khi restore – xấu nhất (GB)', n('maxReadGB', 1), null, ['maxReadGB', 1])}
    ${row('Dung lượng lưu (GB)', n('storedGB', 1), 'Tổng image còn hạn khi đã ổn định, chưa tính dedup / nén.', ['storedGB', 1])}
    ${row('Ghi mỗi năm (GB)', simOnly(n('writtenPerYearGB', 1)), null, ['writtenPerYearGB', 1])}
    ${row('Full / Incr mỗi năm', simOnly((s) => `${uiNumber(s.fullsPerYear)} / ${uiNumber(s.incrementalsPerYear)}`))}
    </tbody></table></div>
    <div class="bk-rp-two">${[a, b].map((s, i) => `<div><h4>${esc(s.name)}</h4>${bkRpCalendar(s.calendar, `sim${i}`)}${bkRpChainBox(`sim${i}`)}</div>`).join('')}</div>`;
}

function bkRpRender() {
  const d = bkRp.data;
  const tab = (k, l) => `<button type="button" class="btn btn-sm ${k === 'real' ? 'btn-primary' : 'btn-secondary'}" data-rp-act="tab" data-tab="${k}" aria-pressed="${k === 'real'}">${l}</button>`;
  const newest = d.points.reduce((m, p) => (p.at > m ? p.at : m), ''), gap = bkCatalogGap({ lastSuccessAt: bkRp.client && bkRp.client.lastSuccessAt, catalogAt: newest || null });
  bkRp.dlg.body.innerHTML = `${gap ? uiNote(gap, 'warn') : ''}${d.points.length ? bkRpFacts(d) : `<p class="bk-rp-base"><b>${esc(d.vm ? d.vm.name : bkRp.client ? bkRp.client.client : '')}</b> ${d.vm ? `<span class="mono">IP ${esc(d.vm.ip || '—')}</span>` : ''}</p>`}
    <div class="bk-rp-tabs" role="group" aria-label="Phần của hộp thoại">${tab('real', 'Điểm khôi phục')}${tab('sim', 'Thử policy mới')}</div>
    <section class="bk-rp-sec" data-rp-pane="real"><h3>Điểm khôi phục hiện có</h3>
      ${d.points.length ? `<div class="bk-rp-two"><div>${bkRpCalendar(d.calendar, 'real')}</div><div>${bkRpChainBox('real')}${bkRpLongTerm(d.longTerm || [])}</div></div>`
        : uiEmpty(bkRpWhyEmpty(bkRp.client))}
      ${d.capturedAt && d.points.length ? `<p class="muted-sub">Catalog cập nhật lúc ${uiDateTime(d.capturedAt)}.</p>` : ''}</section>
    <section class="bk-rp-sec" data-rp-pane="sim" hidden><h3>Thử policy mới</h3>
      <p class="muted-sub">Cả hai policy chạy trên cùng số liệu gốc lấy từ backup thật của client. Sửa dung lượng, tỷ lệ thay đổi hoặc schedule bên dưới rồi bấm So sánh (nút bật khi có thay đổi).</p>
      <div id="bkRpForm">${bkRpForm()}</div>
      <div class="hm-d-actions"><button type="button" class="btn btn-secondary btn-sm" data-rp-act="add"><i data-lucide="plus"></i>Thêm schedule</button>
        <button type="button" class="btn btn-primary btn-sm" data-rp-act="run" disabled title="${BK_RP_SAME}"><i data-lucide="play"></i>So sánh</button></div>
      <p class="src-result" id="bkRpMsg" role="status"></p>
      <p class="bk-stale-note hidden" id="bkRpStale" role="status">${uiPill('warn', UI_LEVELS.warn[1])} Giả định đã đổi, bấm So sánh lại.</p>
      <div id="bkRpResult"></div></section>`;
  refreshIcons();
  bkRpSyncRun();
}

/* Compare is locked until the form differs from the opening baseline. */
function bkRpSyncRun() {
  const btn = $('[data-rp-act="run"]', bkRp.dlg.el), same = JSON.stringify(bkRp.form) === bkRp.base;
  if (bkRp.sim) {      // inputs changed since the comparison: dim it
    const stale = bkRp.simSig !== JSON.stringify(bkRp.form);
    $('#bkRpResult', bkRp.dlg.el).classList.toggle('is-stale', stale);
    $('#bkRpStale', bkRp.dlg.el).classList.toggle('hidden', !stale);
  }
  btn.disabled = same;
  btn.title = same ? BK_RP_SAME : '';
  if (same && !bkRp.sim) uiSetStatus('#bkRpMsg', BK_RP_SAME);
  else if (!same && $('#bkRpMsg', bkRp.dlg.el).textContent === BK_RP_SAME) uiSetStatus('#bkRpMsg', '');
}

/* Re-render only one part of the dialog. */
function bkRpPart(sel, html) { const el = $(sel, bkRp.dlg.el); el.innerHTML = html; refreshIcons(); }

async function bkRpRun() {
  const f = bkRp.form, cur = (bkRp.data.policies || []).find(p => p.name === f.current);
  if (!cur) { uiSetStatus('#bkRpMsg', 'Client chưa có policy hiện tại để so sánh.', 'error'); return; }
  const size = $('[data-rp-f="sizeGB"]', bkRp.dlg.el), change = $('[data-rp-f="changePct"]', bkRp.dlg.el);
  const bad = [uiRangeError(size, 0.1, 1000000, 'Dung lượng Full (GB)'), uiRangeError(change, 0, 100, 'Thay đổi mỗi ngày (%)')].filter(Boolean);
  [size, change].forEach(x => { x.value = x.value.replace('.', ','); });
  if (bad.length) {
    const why = !bkRp.data.baseline && size.getAttribute('aria-invalid') === 'true' ? ' — client chưa có bản Full làm số liệu gốc, nhập dung lượng ước tính.' : '.';
    uiSetStatus('#bkRpMsg', bad.join('; ') + why, 'error');
    $('[aria-invalid="true"]', bkRp.dlg.el).focus();
    return;
  }
  uiSetStatus('#bkRpMsg', 'Đang mô phỏng…');
  const sig = JSON.stringify(f);
  try {
    bkRp.sim = await api.dr.simulatePolicies({ body: { sizeGB: bkRpNum(f.sizeGB), changePct: bkRpNum(f.changePct),
      scenarios: [{ name: cur.name, schedules: cur.schedules }, { name: 'Giả định', schedules: f.proposal }] } });
    bkRp.pick.sim0 = bkRp.pick.sim1 = null;
    bkRp.simSig = sig;
    bkRpPart('#bkRpResult', bkRpCompare());
    bkRpSyncRun();
    uiSetStatus('#bkRpMsg', '');
    const out = $('#bkRpResult', bkRp.dlg.el);
    out.tabIndex = -1; out.focus({ preventScroll: true }); out.scrollIntoView({ block: 'start' });
  } catch (err) { uiSetStatus('#bkRpMsg', err.message, 'error'); }
}

function bkRpClick(e) {
  const day = e.target.closest('[data-rp-day]');
  if (day) {
    const cal = day.dataset.rpCal;
    bkRp.pick[cal] = day.dataset.rpDay;
    bkRp.dlg.el.querySelectorAll(`[data-rp-cal="${cal}"]`).forEach(b => b.classList.toggle('on', b === day));
    bkRpPart(`#bkRpChain-${cal}`, bkRpChain(cal));
    return;
  }
  const a = e.target.closest('[data-rp-act]');
  if (!a) return;
  const f = bkRp.form;
  if (a.dataset.rpAct === 'tab') {
    bkRp.dlg.el.querySelectorAll('[data-rp-pane]').forEach(x => { x.hidden = x.dataset.rpPane !== a.dataset.tab; });
    bkRp.dlg.el.querySelectorAll('[data-rp-act="tab"]').forEach(x => {
      const on = x === a;
      x.setAttribute('aria-pressed', String(on)); x.classList.toggle('btn-primary', on); x.classList.toggle('btn-secondary', !on);
    });
    return;
  }
  if (a.dataset.rpAct === 'run') { bkRpRun(); return; }
  if (a.dataset.rpAct === 'add') f.proposal.push({ name: `schedule-${f.proposal.length + 1}`, type: 'INCR', days: [0, 1, 2, 3, 4], start: '20:00', retentionDays: 14 });
  else if (a.dataset.rpAct === 'del') f.proposal.splice(Number(a.dataset.i), 1);
  bkRpPart('#bkRpForm', bkRpForm());
  bkRpSyncRun();
}

function bkRpChange(e) {
  const t = e.target, k = t.dataset.rpF, f = bkRp.form;
  if (!k) return;
  bkRpEdit(t, k, f);
  bkRpSyncRun();
}

function bkRpEdit(t, k, f) {
  if (k === 'sizeGB' || k === 'changePct') { f[k] = t.value; return; }
  if (k === 'current') { f.current = t.value; bkRpPart('#bkRpForm', bkRpForm()); return; }
  const s = f.proposal[Number(t.dataset.i)];
  if (k === 'day') s.days = [...t.closest('.bk-rp-days').querySelectorAll('input:checked')].map(x => Number(x.value));
  else if (k === 'type') { s.type = t.value === 'FULL' ? 'FULL' : 'INCR'; s.cumulative = t.value === 'CUMUL'; }
  else if (k === 'repeat') {
    s.monthDay = t.value === 'monthDay' ? (s.monthDay || 1) : null;
    s.nth = t.value === 'nth' ? (s.nth || 1) : null;
    s.weekday = t.value === 'nth' ? (s.weekday ?? 5) : null;
    if (t.value === 'weekly' && !(s.days || []).length) s.days = [5];
    bkRpPart('#bkRpForm', bkRpForm());
  } else if (k === 'monthDay' || k === 'nth' || k === 'weekday' || k === 'retentionDays') s[k] = Number(t.value);
  else s[k] = t.value;
}
