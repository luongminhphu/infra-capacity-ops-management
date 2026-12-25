/* Backup → Chẩn đoán lỗi (N0a): why jobs failed on one Vietnam day. Numbers come from backend/app/backup/diagnose.py via
   api.backup.diagnose; this file only renders them (server = the page header's select, day = the box below). */

const BKD_CONF = { matched: 'Bằng chứng đúng chỗ, đúng lúc lỗi', code_only: 'Chỉ khớp mã lỗi', current_only: 'Trạng thái hiện tại, không chắc lúc lỗi' };   // = report_backup_diagnose.CONF_LABEL
const BKD_KIND = { pool: 'Disk pool', volume: 'Volume', trylog: 'Nhật ký job', code: 'Mã lỗi', flex: 'Phần cứng Flex' };
const BKD_MAX_DAYS = 30;

function bkdState() {
  const st = bkState();
  if (!st.diag) st.diag = { day: uiTodayVn(), data: null, error: null, loading: false, seq: 0, ai: {} };
  return st.diag;
}

const bkdJobsTable = (rows, withSchedule) => {
  const head = ['Client', 'IP', 'Policy', ...(withSchedule ? ['Schedule'] : []), 'Mã', 'Kết thúc (giờ VN)'];
  const body = (rows || []).map(s => `<tr><td>${bkClientLink(s.client)}</td><td class="mono">${esc(s.ip || '—')}</td><td>${esc(s.policy || '—')}</td>${withSchedule ? `<td>${esc(s.schedule || '—')}</td>` : ''}
    <td class="num">${esc(String(s.status ?? '—'))}</td><td data-v="${esc(s.endTime || '')}">${bkDate(s.endTime)}</td></tr>`).join('');
  return `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack" data-ui-sort><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead>
    <tbody>${bkCells(body, head) || uiEmptyRow(head.length, 'Không có job mẫu.')}</tbody></table></div>`;
};

function bkdEvidence(e, lastAt) {
  const body = e.kind === 'trylog' ? `<pre class="bkd-log">${esc(e.text)}</pre>` : `<div>${esc(e.text)}</div>`;
  // measured after the last failed job: say by how much, "đúng lúc lỗi" alone overstates it
  const after = e.measuredAt && lastAt ? Math.round((Date.parse(e.measuredAt) - Date.parse(lastAt)) / 6e4) : 0;
  return `<li><div><b>${esc(BKD_KIND[e.kind] || e.kind)}</b> · ${e.measuredAt ? bkDate(e.measuredAt) : 'không có giờ đo'} · ${esc(BKD_CONF[e.confidence] || '')}${after > 0 ? `, đo sau lỗi cuối ${uiDuration(after * 6e4)}` : ''}</div>${body}</li>`;
}

/* Timeline of one cluster: first / last failed job (lane "Job lỗi") + measurements that match the failure time (lane "Bằng chứng").
   Evidence read later ("current_only") is not drawn. The old list stays below as the table. Drawn when the <details> opens, destroyed when it closes. */
function bkdTimeline(d) {
  const f = Date.parse(d.firstAt), l = Date.parse(d.lastAt), timed = d.evidence.filter(e => e.measuredAt);
  const k = timed.filter(e => e.confidence === 'matched').length, later = timed.filter(e => e.confidence === 'current_only').length;
  const note = `${uiNumber(d.jobs)} job lỗi từ ${uiDateTime(d.firstAt, 'short')} đến ${uiDateTime(d.lastAt, 'short')} (cách nhau ${uiDuration(Math.max(6e4, l - f))})${timed.length ? `; ${uiNumber(k)} / ${uiNumber(timed.length)} bằng chứng đo khớp thời điểm lỗi` : ''}.${later ? ` ${uiNumber(later)} bằng chứng đo sau đó (không vẽ).` : ''}`;
  const list = `<ul class="bkd-list">${d.timeline.map(t => `<li>${bkDate(t.at)} — ${esc(t.text)}</li>`).join('')}</ul>`;
  return `<div class="bkd-tl" data-bkd-tl="${esc(d.id)}">${uiTimelineHtml({ table: list, note, read: 'Mỗi điểm là một mốc; dải mờ nối lỗi đầu với lỗi cuối.', legend: ['Bằng chứng'], levels: false, changeTag: false })}</div>`;
}

function bkdTlDraw(det) {
  const g = bkdState(), d = g.data && g.data.diagnoses.find(x => x.id === det.dataset.id), root = det.querySelector('[data-bkd-tl]');
  if (!d || !root) return;
  const first = d.timeline[0], last = d.timeline[d.timeline.length - 1];
  const pts = [{ t: Date.parse(d.firstAt), lane: 0, level: d.level, tip: `${uiDateTime(d.firstAt, 'short')} — ${first ? first.text : 'Lỗi đầu tiên'}` },
    { t: Date.parse(d.lastAt), lane: 0, level: d.level, tip: `${uiDateTime(d.lastAt, 'short')} — ${last ? last.text : 'Lỗi cuối cùng'}` },
    ...d.evidence.filter(e => e.measuredAt && e.confidence !== 'current_only').map(e => ({ t: Date.parse(e.measuredAt), lane: 1, tip: `${uiDateTime(e.measuredAt, 'short')} — ${BKD_KIND[e.kind] || e.kind}: ${e.text.split('\n')[0]}` }))]
    .filter(x => !isNaN(x.t));
  uiTimelineDraw(root, ['Job lỗi', 'Bằng chứng'], pts, { fit: true, areas: [{ from: Date.parse(d.firstAt), to: Date.parse(d.lastAt), label: 'Từ lỗi đầu đến lỗi cuối' }] });
}

function bkdDeep(d) {
  return `<div class="bkd-deep">
    <div class="sp-h">Việc cần làm</div><p>${esc(d.action)}</p>
    <div class="sp-h">Bằng chứng</div><ul class="bkd-list">${d.evidence.map(e => bkdEvidence(e, d.lastAt)).join('')}</ul>
    <div class="sp-h">Dòng thời gian</div>${bkdTimeline(d)}
    <div class="sp-h">Mã lỗi</div><ul class="bkd-list">${d.codes.map(c => `<li><b>${esc(String(c.code))}</b> — ${esc(c.desc)} · ${uiNumber(c.jobs)} job</li>`).join('')}</ul>
    <div class="sp-h">Job mẫu${d.ownerJobs ? ` (${uiNumber(d.ownerJobs)} của owner đang lọc)` : ''}</div>${bkdJobsTable(d.sampleJobs, true)}
    <div class="bkd-ai"><button class="btn btn-secondary btn-sm hidden" type="button" data-bkd-ai="${esc(d.id)}" data-ai-gate="backup_diagnose"><i data-lucide="sparkles"></i>Phân tích sâu bằng AI</button>
      <div class="bkd-ai-out" id="bkdAi_${esc(d.id)}"></div></div></div>`;
}

function bkdItem(d, open) {
  return `<details class="bkd-item" data-id="${esc(d.id)}"${open ? ' open' : ''}><summary>
    <span class="bkd-head">${uiLevelPill(d.level)}<b class="bkd-cause">${esc(d.cause)}</b>${uiTag(BKD_CONF[d.confidence] || d.confidence)}${d.kind === 'persistent' ? uiTag(`Kéo dài ${uiNumber(d.persistDays)} ngày`) : ''}</span>
    <span class="muted-sub bkd-meta">${esc(d.groupLabel)} · ${esc(d.scope)}</span>
    <span class="muted-sub bkd-meta">${uiNumber(d.jobs)} job · ${uiNumber(d.clients)} client · ${d.baseline ? `thường ngày ${uiNumber(d.baseline, 1, 1)} lỗi` : 'thường ngày không lỗi'} · ${bkDate(d.firstAt)} – ${bkDate(d.lastAt)}</span></summary>${bkdDeep(d)}</details>`;
}

/* Failed jobs per Vietnam day, the baseline window + the viewed day (highlighted). */
function bkdHistory(d) {
  const all = d.history || [], h = all.filter(x => x.failed || x.day === d.day), max = Math.max(1, ...h.map(x => x.failed)), quiet = all.length - h.length;
  const cols = h.map(x => {
    const cur = x.day === d.day, top = x.topGroup;
    return `<li class="bkd-day${cur ? ' is-current' : ''}" title="${esc(`${uiDateTime(x.day, 'date')}: ${x.failed} / ${x.leafJobs} job lỗi · ${x.failedClients} client${top ? ' · ' + top : ''}`)}"${cur ? ' aria-current="date"' : ''}>
      <span class="bkd-day-plot"><span class="bkd-day-n">${uiNumber(x.failed)}</span><span class="bkd-day-bar" style="height:${Math.round(x.failed * 100 / max)}%"></span></span><span class="bkd-day-l">${esc(x.day.slice(8))}/${esc(x.day.slice(5, 7))}</span></li>`;
  }).join('');
  return `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Ngày đang xem và ${uiNumber(all.length - 1)} ngày trước</div>
    <p class="panel-sub">Số job lỗi mỗi ngày; ngày đang xem tô đậm.${quiet ? ` ${uiNumber(quiet)} ngày không có job lỗi được ẩn.` : ''}</p></div></div><ol class="bkd-days">${cols}</ol></section>`;
}

/* Failed jobs per client × day (d.heatmap, same units as the 14-day bars). ≤ 480 px: table only. A click opens that day. */
function bkdHeatmap(d) {
  const h = d.heatmap, head = (sub) => `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Client lỗi theo ngày</div>
    <p class="panel-sub">Client nào lỗi lặp lại trong 14 ngày, và ngày đang xem có client mới lỗi không?</p></div></div>${sub}</section>`;
  if (!h || !h.values.length) return head(uiNote('Không có job lỗi trong 14 ngày.'));
  const shown = bkdHmTop(h), rest = h.rows.length - shown.rows.length;
  const { multi } = bkdHmFmt(h), narrow = matchMedia('(max-width: 480px)').matches;
  const rows = shown.rows.map(r => `<tr${r.client === bkdState().client ? ' aria-current="true"' : ''}><td>${bkClientLink(r.client)}${r.new ? ` ${uiTag('mới lỗi')}` : ''}${multi ? `<span class="muted-sub">${esc(r.nbuKey)}</span>` : ''}</td><td class="mono">${esc(r.ip || '—')}</td>
    <td class="num">${uiNumber(r.today)}</td><td class="num">${uiNumber(r.total)}</td></tr>`).join('');
  return head(`${h.todayClients ? `<p class="muted-sub">Ngày đang xem: ${uiNumber(h.todayClients)} client lỗi, ${uiNumber(h.newToday)} client mới lỗi (không lỗi ngày nào khác trong 14 ngày). Client lỗi ngày này xếp đầu.</p>` : ''}${h.scopeNote ? uiNote(h.scopeNote) : ''}${narrow ? '' : '<div class="chart-box" data-bkd-hm role="group" aria-label="Bản đồ nhiệt lỗi backup theo client và ngày"></div>'}
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Client</th><th>IP</th>
      <th class="num">Lỗi ngày đang xem</th><th class="num">Tổng 14 ngày</th></tr></thead><tbody>${bkCells(rows, ['Client', 'IP', 'Lỗi ngày đang xem', 'Tổng 14 ngày'])}</tbody></table></div></details>
    ${rest ? `<div class="multi-row-add"><button class="btn btn-secondary btn-sm" type="button" data-bkd-hm-all>Xem thêm ${uiNumber(rest)} client</button></div>` : ''}
    ${h.otherFailed ? `<p class="muted-sub">Còn ${uiNumber(h.clientsTotal - h.rows.length)} client khác với ${uiNumber(h.otherFailed)} lần lỗi không hiện.</p>` : ''}`);
}

/* The first 10 rows (all after "Xem thêm") in the server's order: failing on the viewed day first. */
function bkdHmTop(h) {
  const who = bkdState().client, at = who ? h.rows.findIndex(r => r.client === who) : -1;
  const n = bkdState().hmAll ? h.rows.length : Math.max(10, at + 1);
  return { ...h, rows: h.rows.slice(0, n), values: h.values.filter(v => v[0] < n) };
}

/* Shared by the table and the chart: several NetBackup servers → label carries the server; dd/mm day label. */
function bkdHmFmt(h) {
  const multi = new Set(h.rows.map(r => r.nbuKey)).size > 1;
  return { multi, dm: (iso) => `${iso.slice(8)}/${iso.slice(5, 7)}`, lbl: (r) => `${multi ? `${r.client} · ${r.nbuKey}` : r.client}${r.new ? ' · mới' : ''}` };
}

/* Open another day (date box or heatmap click): forget the loaded diagnosis, render again. */
function bkdSetDay(day) {
  bkdReset();
  const g = bkdState();
  g.day = day;
  uiSetHashParams({ day: day === uiTodayVn() ? '' : day });      // the day lives in the hash like the other filters (reload / shared link keep it)
  g.lastHash = uiPageHash();
  renderBackupBody();
}

/* Draw the heatmap chart into the freshly rendered page (no-op when the table-only layout is shown). */
function bkdHeatDraw() {
  const g = bkdState(), d = g.data, el = document.querySelector('[data-bkd-hm]'), charts = bkState().charts;
  if (charts.hm) { charts.hm.destroy(); charts.hm = null; }      // bkDestroyCharts() destroys it when the page is left
  if (!d || !d.heatmap || !el) return;
  const h = bkdHmTop(d.heatmap), { dm, lbl } = bkdHmFmt(d.heatmap), last = h.days.length - 1, max = Math.max(1, ...h.values.map(v => v[2]));
  el.style.height = `${90 + h.rows.length * 22}px`;      // ≤ 30 rows: every client keeps a readable label
  charts.hm = uiEChart(el, (p) => ({
    grid: { left: 236, right: 16, top: 8, bottom: 32 },      // fixed label column: containLabel + truncate clips long names on the left
    tooltip: { position: 'top' },
    tipText: (x) => `${lbl(h.rows[x.value[1]])}\nIP: ${h.rows[x.value[1]].ip || '—'}\n${dm(h.days[x.value[0]])}: ${uiNumber(x.value[2])} lỗi`,
    xAxis: { type: 'category', data: h.days.map(dm), splitArea: { show: false }, axisLine: { lineStyle: { color: p.axis } },
      axisLabel: { color: p.muted, formatter: (v, i) => i === last ? `{b|${v}}` : v, rich: { b: { fontWeight: 700, color: p.text } } } },
    yAxis: { type: 'category', data: h.rows.map(lbl), inverse: true, axisLabel: { color: p.muted, interval: 0, formatter: (v) => v.length > 32 ? `${v.slice(0, 15)}…${v.slice(-16)}` : v }, axisLine: { lineStyle: { color: p.axis } } },
    visualMap: { show: false, min: 0, max, dimension: 2, inRange: { color: p.seq } },
    series: [{ type: 'heatmap', cursor: 'pointer', itemStyle: { borderColor: p.bg, borderWidth: 1 },
      data: h.values.map(([i, j, n]) => ({ value: [j, i, n], ...(j === last ? { itemStyle: { borderColor: p.text, borderWidth: 2 } } : {}) })) }],
  }), (e) => {
    const day = e.value && h.days[e.value[0]];
    if (day && day !== g.day && day >= uiTodayVn(-BKD_MAX_DAYS)) bkdSetDay(day);
  });
}

function bkdBody(d) {
  const t = d.totals, sc = d.scattered;
  const who = bkdState().client, mine = (x) => !!who && x.sampleJobs.some(j => j.client === who);
  const hit = who && d.heatmap && d.heatmap.rows.find(r => r.client === who), cluster = d.diagnoses.find(mine);
  const note = who ? uiNote(`Đang xem cho client ${who}: ${hit && hit.today ? `${uiNumber(hit.today)} job lỗi ngày này` : 'không có job lỗi trong ngày này (hoặc ngoài nhóm client lỗi nhiều nhất)'}${cluster ? `, thuộc cụm “${cluster.cause}” (đã mở bên dưới)` : ''}.`) : '';
  const diag = d.diagnoses.length ? d.diagnoses.map((x, i) => bkdItem(x, cluster ? mine(x) : i === 0 && !uiPhone())).join('')
    : (t.failed ? uiNote('Không có cụm lỗi bất thường — xem mục lỗi rải rác bên dưới.') : uiEmpty(t.leafJobs ? 'Không có job lỗi trong ngày' : 'Không có dữ liệu job trong ngày này. Chọn ngày khác, hoặc kiểm nguồn NetBackup đã đồng bộ chưa.'));
  const scat = sc.jobs ? `<p class="muted-sub">${uiNumber(sc.jobs)} job · ${uiNumber(sc.clients)} client — ${sc.byGroup.map(g => `${esc(g.label)} ${uiNumber(g.jobs)}`).join(' · ')}</p>
    <details class="bkd-item"><summary><span class="bkd-head"><b>Job mẫu lỗi rải rác</b></span></summary><div class="bkd-deep">${bkdJobsTable(sc.sampleJobs, false)}</div></details>` : uiNote('Không có lỗi rải rác.');
  const list = `<section class="table-card"><div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2">Chẩn đoán${uiInfo('Cụm lỗi: nhiều hơn hẳn mức thường ngày (trung bình 14 ngày trước) hoặc nhiều client lỗi cùng lúc. Bấm một dòng để xem bằng chứng và job mẫu. Job cha không tính.', 'Cách tìm cụm lỗi')}</div>
      <p class="panel-sub">${uiNumber(t.failed)} / ${uiNumber(t.leafJobs)} job lỗi · ${uiNumber(t.failedClients)} client lỗi</p></div>${bkdToolbar(bkdState())}</div>${diag}</section>`;
  return `${d.ownerScope ? uiNote(`${d.ownerScope}${d.scopeNote ? ` · ${d.scopeNote}` : ''}`) : ''}
    ${note}
    ${list}
    ${bkdHistory(d)}
    ${bkdHeatmap(d)}
    <section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lỗi rải rác</div>
      <p class="panel-sub">Lỗi không thành cụm: có thể là sự cố riêng của từng client.</p></div></div>${scat}</section>`;
}

/* The conclusion of the day, above the card (not inside it). */
function bkdVerdict(d) {
  if (!d) return '';
  const t = d.totals, top = d.diagnoses[0];
  const sentence = top ? `${top.cause}: ${uiNumber(top.jobs)} job của ${uiNumber(top.clients)} client lỗi (tổng ${uiNumber(t.failed)} / ${uiNumber(t.leafJobs)} job lỗi)` : d.headline.split(': ')[0];
  // no data: not good news; offer the nearest day that has jobs
  const other = !t.leafJobs && ([...(d.history || [])].reverse().find(x => x.leafJobs)?.day || (d.firstDay > d.day ? d.firstDay : ''));
  return uiVerdict(!t.leafJobs ? 'info' : !t.failed ? 'ok' : uiWorst(d.diagnoses.length || d.scattered.jobs ? 'warn' : 'ok', ...d.diagnoses.map(x => x.level)), '', `${sentence}.`,
    d.diagnoses.slice(1).map(x => `${x.cause}: ${uiNumber(x.jobs)} job${x.kind === 'persistent' ? `, kéo dài ${uiNumber(x.persistDays)} ngày` : ''}`), 'Kết luận chẩn đoán',
    other && other >= uiTodayVn(-BKD_MAX_DAYS) ? `<button class="btn btn-secondary btn-sm" type="button" data-bkd-day="${esc(other)}">Xem ngày ${uiDate(other)} (có dữ liệu job)</button>` : '');
}

function bkdToolbar(g) {
  return `<div class="bkd-bar"><label class="field"><span>Ngày lịch (0–24 giờ)</span><input id="bkdDay" data-date value="${esc(g.day)}" min="${uiTodayVn(-BKD_MAX_DAYS)}" max="${uiTodayVn()}"></label>
    ${uiMoreMenu([{ attr: 'data-bkd-dl="xlsx"', label: 'Excel' }, { attr: 'data-bkd-dl="pdf"', label: 'PDF' }], 'Báo cáo chẩn đoán', { text: 'Xuất báo cáo', icon: 'download' })}</div>`;
}

function bkDiagnose() {
  const g = bkdState();
  if (g.lastHash !== uiPageHash()) {      // a link, reload or pasted URL: take the day and the client from the hash
    g.lastHash = uiPageHash();
    g.client = uiHashParams().get('client') || '';
    const q = uiHashParams().get('day');
    if (/^\d{4}-\d\d-\d\d$/.test(q || '') && q !== g.day && q >= uiTodayVn(-BKD_MAX_DAYS) && q <= uiTodayVn()) { bkdReset(); g.day = q; }
  }
  if (!g.data && !g.error && !g.loading) bkdLoad(); else if (g.data) queueMicrotask(bkdHeatDraw);   // cached data: the chart is drawn once the HTML is in
  return `<div id="bkdVerdict">${bkdVerdict(g.data)}</div><section class="table-card bkd-wrap"><div id="bkdOut">${g.error ? bkdToolbar(g) + uiError(g.error, 'data-bkd-retry') : g.data ? bkdBody(g.data) : uiLoading('Đang chẩn đoán…')}</div></section>`;
}

/* Forget the loaded diagnosis (server or day changed, retry); the next render fetches again. */
function bkdReset() { const g = bkdState(); g.seq++; g.data = null; g.error = null; g.loading = false; }

async function bkdLoad() {
  const g = bkdState(), st = bkState(), seq = ++g.seq;
  g.data = null; g.error = null; g.loading = true;
  const out = $('#bkdOut'); if (out) { out.innerHTML = uiLoading('Đang chẩn đoán…'); $('#bkdVerdict').innerHTML = ''; }
  let res = null, err = null;
  try { res = await api.backup.diagnose({ query: { server: st.server || 'all', day: g.day } }); } catch (e) { err = e.message; }
  if (seq !== g.seq) return;
  g.loading = false; g.data = res; g.error = err;
  const el = $('#bkdOut');
  if (!el) return;
  el.innerHTML = err ? uiError(err, 'data-bkd-retry') : bkdBody(res);
  $('#bkdVerdict').innerHTML = err ? '' : bkdVerdict(res);
  refreshIcons();
  bkdHeatDraw();
  aiGate(el);
}

async function bkdAi(btn) {
  const g = bkdState(), st = bkState(), id = btn.dataset.bkdAi, out = $(`#bkdAi_${CSS.escape(id)}`);
  await aiRunInto(btn, out, async () => {
    let r;
    try { r = await api.backup.diagnoseAi(id, { query: { server: st.server || 'all', day: g.day } }); }
    catch (e) { if (e.status === 409) return `${uiNote('Tác vụ đang tắt — bật ở Cài đặt → AI & MCP')}<a href="#/settings/ai" data-nav-link="set-ai">Mở Cài đặt → AI &amp; MCP</a>`; throw e; }
    return `<div class="home-ai"><div class="home-brief-head"><span class="eyebrow">AI đề xuất — kiểm chứng trước khi làm</span>${aiNote(r.cached)}</div>
      <p class="home-brief-text">${esc(r.summary)}</p>
      ${r.likelyCauses.length ? `<div class="sp-h">Nguyên nhân khả dĩ</div><ul class="bkd-list">${r.likelyCauses.map(c => `<li><b>${esc(c.cause)}</b> ${uiTag('Tin cậy ' + (AI_CONF[c.confidence] || c.confidence))}<span class="muted-sub bk-wrap">${esc(c.why)}</span></li>`).join('')}</ul>` : ''}
      ${aiListHtml('Cần kiểm tra', r.checks)}${aiListHtml('Cách xử lý', r.fix)}${aiListHtml('Chưa rõ', r.unknowns)}</div>`;
  });
}

function bindBackupDiagnose() {
  const body = $('#bkBody');
  if (!body || body.dataset.bkdBound) return;
  body.dataset.bkdBound = '1';
  body.addEventListener('toggle', e => {      // toggle does not bubble: capture it
    const det = e.target.closest && e.target.closest('details.bkd-item[data-id]');
    if (!det) return;
    if (det.open) bkdTlDraw(det); else { const box = det.querySelector('[data-ui-tl]'); if (box && box._uiChart) box._uiChart.destroy(); }
  }, true);
  body.addEventListener('change', e => {
    if (e.target.id !== 'bkdDay' || !e.target.value) return;
    bkdSetDay(e.target.value);
  });
  body.addEventListener('click', async e => {
    const ai = e.target.closest('[data-bkd-ai]'), dl = e.target.closest('[data-bkd-dl]');
    if (ai) return bkdAi(ai);
    if (e.target.closest('[data-bkd-hm-all]')) {
      bkdState().hmAll = true;
      $('#bkdOut').innerHTML = bkdBody(bkdState().data);
      bkdHeatDraw(); refreshIcons(); aiGate($('#bkdOut'));
      $('#bkdOut .chart-table > summary')?.focus();
      return null;
    }
    const to = e.target.closest('[data-bkd-day]');
    if (to) return bkdSetDay(to.dataset.bkdDay);
    if (e.target.closest('[data-bkd-retry]')) { bkdReset(); return renderBackupBody(); }
    if (!dl) return;
    const g = bkdState(), st = bkState(), pdf = dl.dataset.bkdDl === 'pdf', fn = pdf ? api.backup.diagnosePdf : api.backup.diagnoseXlsx;
    dl.disabled = true;
    try { await fn.download({ query: { server: st.server || 'all', day: g.day } }, `ICO_Chan_doan_backup_${g.day}.${pdf ? 'pdf' : 'xlsx'}`); }
    catch (err) { bkSetStatus(`Không xuất được báo cáo: ${err.message}`, true); }
    finally { dl.disabled = false; }
  });
}
