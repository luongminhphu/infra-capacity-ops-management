/* Cài đặt → Lưu trữ dữ liệu (admin): how long each kind of data is kept; ICO deletes what is older (retention_policy.py). */
const retState = { data: null, alerts: null, timer: null, chart: null };

async function renderRetentionSettings() {
  const mount = $('#retentionMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa thời gian lưu trữ dữ liệu.'); return; }
  mount.innerHTML = uiLoading();
  const [ret, alerts] = await Promise.allSettled([api.retention.getRetention(), api.retention.getAlerts()]);
  if (ret.status === 'rejected') { mount.innerHTML = uiError(ret.reason.message); return; }
  retState.data = ret.value;
  retState.alerts = alerts.status === 'fulfilled' ? alerts.value : { error: alerts.reason.message };
  retRender();
}

const retWill = (it, n) => n === null || n === undefined ? UI_DASH : `${uiNumber(n)}${it.willUnit && it.willUnit !== 'dòng' ? `<span class="muted-sub">${esc(it.willUnit)}</span>` : ''}`;

const retOff = (it) => (it.key === 'snapshots_full' ? 'Không thưa' : 'Không dọn');

function retRowHtml(it) {
  const last = it.lastPurgeAt ? `${esc(uiDateTime(it.lastPurgeAt, 'short'))}${it.lastPurgeCount ? `<span class="muted-sub">xoá ${uiNumber(it.lastPurgeCount)} dòng</span>` : ''}${it.lastPurgeMore ? '<span class="muted-sub">còn dữ liệu, lượt sau dọn tiếp</span>' : ''}` : UI_DASH;
  return `<tr data-ret="${esc(it.key)}">
    <td><b>${esc(it.label)}</b>${it.isoNote ? ` <span title="${esc(it.isoNote)}">${uiTag('ISO: ≥ 12 tháng')}</span>` : ''}${it.note ? `<span class="muted-sub">${esc(it.note)}</span>` : ''}</td>
    <td class="num" data-label="Số dòng">${uiNumber(it.rows)}</td><td class="num" data-label="Dung lượng">${uiBytes(it.sizeBytes)}</td>
    <td data-label="Cũ nhất">${esc(it.oldest ? uiDateTime(it.oldest, 'date') : UI_DASH)}</td>
    <td class="num" data-label="Giữ"><input id="ret-${esc(it.key)}" class="ret-num" aria-label="Giữ ${esc(it.label)} (${esc(it.unit)})" type="number" inputmode="numeric" min="${it.min}" max="${it.max}" step="1" value="${it.value}" data-ret-input
        title="${it.min} – ${it.max} ${esc(it.unit)}${it.custom ? '' : ` · mặc định ${it.default}`}"> <span class="ret-unit">${esc(it.unit)}</span></td>
    <td class="num" data-label="Sẽ xoá ở lần dọn tới" data-ret-will>${it.disabled ? retOff(it) : retWill(it, it.willDelete)}</td><td data-label="Dọn gần nhất">${last}</td></tr>`;
}

/* Two blocks, each with its own Lưu: saving one keeps what is typed in the other. */
function retRender() {
  $('#retentionMount').innerHTML = `<p class="muted-sub">Quá hạn thì ICO tự xoá, mỗi ngày một lần; dữ liệu đã xoá không khôi phục được.
      Giá trị đặt ở đây thắng mặc định lúc triển khai${uiInfo('Mặc định lấy từ biến môi trường, ví dụ SNAPSHOT_RETENTION_MONTHS.', 'Giá trị mặc định')}.
      Tổng dung lượng cơ sở dữ liệu: <b>${uiBytes(retState.data.databaseBytes)}</b>.</p>
    <div id="retTables" data-guard></div><div id="retAlerts"></div>`;
  retRenderTables();
  retRenderAlerts();
}

function retRenderAlerts() {
  if (retState.chart) { retState.chart.destroy(); retState.chart = null; }
  const a = retState.alerts, items = (a && a.items) || [];
  // unfolded when there is something to act on (or the user had it open)
  const open = $('#retAlerts details')?.open ?? (!a || !!a.error || items.length > 0);
  $('#retAlerts').innerHTML = `<details class="set-group"${open ? ' open' : ''}><summary>Cảnh báo dung lượng CSDL <span class="muted-sub">${a && a.error ? 'không đọc được' : `${uiNumber(items.length)} cảnh báo đang mở`}</span></summary>${retAlertsHtml(a)}</details>`;
  retDrawChart(retState.alerts);
  const form = $('#retAlertForm');
  if (form) { form.oninput = () => { $('#retAlertSave').disabled = !retAlertDirty().length; }; $('#retAlertSave').onclick = retAlertSave; }
}

function retRenderTables() {
  const mount = $('#retTables'), d = retState.data;
  const was = mount.childElementCount ? new Set([...mount.querySelectorAll('details[open]')].map(x => x.dataset.group)) : new Set([d.groups[0]]);
  const groups = d.groups.map(g => `<details class="set-group" data-group="${esc(g)}"${was.has(g) ? ' open' : ''}><summary>${esc(g)} <span class="muted-sub">${uiNumber(d.items.filter(i => i.group === g).length)} mục</span></summary>
      <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="${esc(g)}"><table class="data-table ret-table table-stack">
        <colgroup><col class="ret-c-name"><col><col><col><col class="ret-c-keep"><col><col></colgroup>
        <thead><tr><th>Loại dữ liệu</th><th class="num">Số dòng</th><th class="num">Dung lượng</th><th>Cũ nhất</th><th class="num ret-h-keep">Giữ</th><th class="num">Sẽ xoá ở lần dọn tới</th><th>Dọn gần nhất</th></tr></thead>
        <tbody>${d.items.filter(i => i.group === g).map(retRowHtml).join('')}</tbody></table></div></details>`).join('');
  mount.innerHTML = `${groups}
      <div class="sp-inline set-save"><button class="btn btn-secondary btn-sm" type="button" id="retRun"><i data-lucide="trash-2"></i>Dọn ngay</button>
        <span class="src-spacer"></span><span class="src-result" id="retMsg" role="status"></span>
        <button class="btn btn-primary btn-sm" type="button" id="retSave" disabled>Lưu thay đổi</button></div>`;
  refreshIcons();
  mount.oninput = mount.onchange = (e) => { if (e.target.matches('[data-ret-input]')) retChanged(e.target); };      // change: "Bỏ thay đổi"
  $('#retSave').onclick = retSave;
  $('#retRun').onclick = retRun;
}

/* ---------- Cảnh báo dung lượng CSDL (db_health.py): numbers measured once a day, thresholds editable ---------- */
const RET_ALERT_FIELDS = [
  ['volumeGb', 'Dung lượng volume (GiB)'], ['warnPct', 'Theo dõi (%)'], ['badPct', 'Cảnh báo (%)'],
  ['critPct', 'Vượt ngưỡng (%)'], ['tableGrowthPct', 'Bảng tăng nhanh (%)'], ['tableMinMb', 'Bảng tối thiểu (MB)']];

function retAlertsHtml(a) {
  if (!a || a.error) return uiError(a ? a.error : 'Không đọc được.');
  const st = a.settings;
  const level = a.level;   // same ladder as the Inbox item (db_health._level)
  const volSrc = st.volumeGb !== null ? 'đặt ở đây' : 'theo cấu hình triển khai';
  const kpis = a.measuredAt ? uiKpiStrip([
    { label: 'Đang dùng', value: uiBytes(a.totalBytes), sub: `Đo ${uiDateTime(a.measuredAt, 'short')}` },
    { label: 'Dung lượng volume', value: a.volumeBytes ? uiBytes(a.volumeBytes) : UI_DASH, sub: a.volumeBytes ? volSrc : 'Chưa khai' },
    { label: 'Mức dùng', valueHtml: a.pct === null ? UI_DASH : `${uiNumber(a.pct, 1)}\u00a0%`, subHtml: level ? uiLevelPill(level) : 'Cần khai dung lượng volume' }]) : '';
  const tables = a.tables.length ? `<div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="Bảng lớn nhất"><table class="data-table table-stack">
      <thead><tr><th>Bảng lớn nhất</th><th class="num">Dung lượng</th><th class="num">Dòng chết</th></tr></thead>
      <tbody>${a.tables.map(t => `<tr><td>${esc(t.name)}</td><td class="num" data-label="Dung lượng">${uiBytes(t.bytes)}</td><td class="num" data-label="Dòng chết">${uiNumber(t.deadPct, 1)}\u00a0%</td></tr>`).join('')}</tbody></table></div>` : '';
  const items = a.items.length ? `<ul class="ret-alert-list">${a.items.map(i => `<li>${uiLevelPill(i.level)} <b>${esc(i.title)}</b>${i.detail ? `<span class="muted-sub">${esc(i.detail)}</span>` : ''}</li>`).join('')}</ul>` : uiNote('Không có cảnh báo.');
  const fields = RET_ALERT_FIELDS.map(([k, label]) => `<label class="field"><span>${esc(label)}</span>
      <input id="retAl-${k}" type="number" inputmode="decimal" min="0" step="any" data-al="${k}" value="${st[k] === null ? '' : st[k]}"
        ${k === 'volumeGb' ? `placeholder="${a.envVolumeGb ? `${esc(String(a.envVolumeGb))} (mặc định)` : 'GiB'}"` : ''}></label>`).join('');
  return `<div data-guard>
    ${a.measuredAt ? kpis : uiNote('Chưa có số đo. ICO đo một lần mỗi ngày trên PostgreSQL.')}
    ${a.history.length >= 2 ? '<div class="infra-chart"><canvas id="retDbChart" aria-label="Dung lượng CSDL 90 ngày"></canvas></div>' : ''}
    ${tables}
    <div class="sp-h">Cảnh báo đang mở</div>${items}
    <div class="sp-h">Ngưỡng cảnh báo</div>
    <div class="form-grid-aligned ret-alert-form" id="retAlertForm">${fields}</div>
    <p class="muted-sub">Xoá dữ liệu không làm file CSDL nhỏ lại ngay; cần dọn lại thủ công${uiInfo('Chạy VACUUM FULL hoặc pg_repack trên PostgreSQL, xem hướng dẫn.', 'Thu nhỏ file CSDL')}.
      Ô dung lượng volume để trống thì theo mặc định lúc triển khai${uiInfo('Biến môi trường DB_VOLUME_GB.', 'Dung lượng volume mặc định')}.</p>
    <div class="sp-inline set-save"><span class="src-spacer"></span><span class="src-result" id="retAlertMsg" role="status"></span>
      <button class="btn btn-primary btn-sm" type="button" id="retAlertSave" disabled>Lưu ngưỡng</button></div></div>`;
}

function retDrawChart(a) {
  const el = $('#retDbChart');
  if (!el || !a || !a.history || a.history.length < 2) return;
  const gb = (b) => b / 1073741824, limit = a.volumeBytes ? gb(a.volumeBytes) * a.settings.critPct / 100 : null;
  retState.chart = uiChart(el, () => {
    const pal = chartPalette();
    const data = a.history.map(p => gb(p.bytes));
    const sets = [{ label: 'Đã dùng (GB)', data, borderColor: pal.series[0], backgroundColor: pal.series[0], pointRadius: 0, tension: 0.2 }];
    if (limit) sets.push({ label: `Ngưỡng vượt ${uiNumber(a.settings.critPct)}\u00a0% (GB)`, data: data.map(() => limit), borderColor: pal.crit, backgroundColor: pal.crit, pointRadius: 0, borderDash: [6, 4] });
    return { type: 'line', data: { labels: a.history.map(p => uiDateTime(p.at, 'short')), datasets: sets },
      options: { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
        scales: { y: { beginAtZero: true, ticks: { color: pal.axis, callback: (v) => uiNumber(v, 1) }, grid: { color: pal.grid } },
                  x: { ticks: { color: pal.axis, maxTicksLimit: 8 }, grid: { display: false } } },
        plugins: { legend: { labels: { color: pal.text } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${uiNumber(c.parsed.y, 2)}` } } } } };
  });
}

/* Only fields that differ from the saved value are sent; an empty volume box = null = follow DB_VOLUME_GB. */
const retAlertDirty = () => $$('[data-al]').filter(i => (i.value === '' ? null : Number(i.value)) !== retState.alerts.settings[i.dataset.al]);

async function retAlertSave() {
  if (!uiFormValid($('#retAlerts'))) return;
  const body = {};
  retAlertDirty().forEach(i => { body[i.dataset.al] = i.value === '' ? null : Number(i.value); });
  try {
    await api.retention.updateAlerts({ body });
    retState.alerts = await api.retention.getAlerts();   // only the alerts block changed: skip the retention scans
    retRenderAlerts();
    uiSetStatus('#retAlertMsg', 'Đã lưu ngưỡng.', 'ok');
  } catch (err) { uiSetStatus('#retAlertMsg', err.message, 'error'); }
}

const retItem = (input) => retState.data.items.find(x => x.key === input.closest('tr').dataset.ret);
const retDirty = () => $$('[data-ret-input]').filter(i => Number(i.value) !== retItem(i).value);

/* Show how many rows the trial value would delete (debounced; nothing is saved). */
function retChanged(input) {
  $('#retSave').disabled = !retDirty().length;
  input.closest('tr').toggleAttribute('data-changed', Number(input.value) !== retItem(input).value);      // phone: shows what would be deleted
  clearTimeout(retState.timer);
  retState.timer = setTimeout(async () => {
    const it = retItem(input), v = Number(input.value), will = input.closest('tr').querySelector('[data-ret-will]');
    const bad = input.value === '' || !Number.isInteger(v) || v < it.min || v > it.max;
    input.setAttribute('aria-invalid', String(bad));
    if (bad) { will.textContent = `Từ ${uiNumber(it.min)} đến ${uiNumber(it.max)} ${it.unit}`; return; }
    if (v <= 0) { will.textContent = retOff(it); return; }
    try {
      const r = await api.retention.preview({ query: { key: it.key, value: v } });
      if (r.willDelete === null) will.textContent = r.note; else will.innerHTML = retWill(it, r.willDelete);
    } catch (err) { will.textContent = err.message; }
  }, 400);
}

async function retSave() {
  const dirty = retDirty(), msg = '#retMsg';
  if (!uiFormValid($('#retTables'))) {
    $$('#retTables [aria-invalid="true"]').forEach(i => { i.closest('details').open = true; });      // every bad box in view, not just the first
    $('#retTables [aria-invalid="true"]')?.scrollIntoView({ block: 'center' });      // clear of the save bar and the phone tab bar
    return;
  }
  const values = {};
  dirty.forEach(i => { values[retItem(i).key] = Number(i.value); });
  const send = (confirm) => api.retention.updateRetention({ body: { values, confirm } });
  try {
    try { await send(false); } catch (err) {
      if (err.status !== 409 || !await uiConfirm(`${err.message} Không khôi phục được.`, { okLabel: 'Xoá và lưu' })) throw err;
      await send(true);
    }
    retState.data = await api.retention.getRetention();
    retRenderTables();
    uiSetStatus(msg, 'Đã lưu. Lần dọn tới áp dụng giá trị mới.', 'ok');
  } catch (err) { uiSetStatus(msg, err.message, 'error'); }
}

async function retRun() {
  if (!await uiMayLeave()) return;
  if (!await uiConfirm('Dọn ngay mọi loại dữ liệu quá hạn? Dữ liệu đã xoá không khôi phục được.', { okLabel: 'Dọn ngay' })) return;
  const btn = $('#retRun'), msg = '#retMsg';
  btn.disabled = true;
  try {
    const { runId } = await api.retention.runNow();
    uiSetStatus(msg, 'Đang dọn…', '');
    const st = await uiFollowRun(() => api.retention.runStatus(runId), 600, 'Vẫn đang dọn; xem lại sau ít phút.');
    const ok = st.run.status === 'ok';
    await renderRetentionSettings();
    uiSetStatus(msg, ok ? 'Đã dọn xong.' : (st.run.error || 'Không dọn được: đang chạy ở nơi khác hoặc lỗi, xem Nhật ký.'), ok ? 'ok' : 'error');
    return;
  } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  btn.disabled = false;
}
