/* =========================================================
   Vận hành → Sự cố (ICO v2 G5): incidents from the event store, list → detail (timeline + nhận / giao / đóng),
   monthly MTTA / MTTR, top CIs. Owner filter added by apiRequest. Data: incidents*, ci/<id>/timeline.
   ========================================================= */
const INC_DEFAULT = { status: 'active', level: '', source: '', days: '' };
const incState = { ...INC_DEFAULT, sel: '', stats: null, rows: new Map(), tl: null, tlChart: null };   // stats: 6 months, independent of the filters
// Workflow state of an incident (not a health level: the level glyph carries that) → plain text / neutral tag.
const INC_STATUS = { open: 'Đang mở', acked: 'Đã nhận', resolved: 'Đã đóng' };
// Age filter: one list for the <select> options and the export note.
const INC_DAYS = [['1', '24 giờ qua'], ['7', '7 ngày qua'], ['30', '30 ngày qua'], ['90', '90 ngày qua']];
const incDaysText = (v) => (INC_DAYS.find(([k]) => k === v) || [])[1];
const INC_TRANSITION = { open: 'Mở', worse: 'Nặng hơn', better: 'Nhẹ hơn', clear: 'Hết', ip_on: 'Nhận IP', ip_off: 'Thôi giữ IP' };

/* Minutes → "1 giờ 30 phút" / "45 phút" / "chưa có". */
function incDuration(min) {
  if (min === null || min === undefined) return 'chưa có';
  const h = Math.floor(min / 60), m = Math.round(min % 60);
  return h ? `${uiNumber(h)} giờ${m ? ` ${m} phút` : ''}` : `${m} phút`;
}

/* The listed incidents (ordered like the list) as an Excel sheet. */
async function incExport(btn) {
  const { ordered, sources, truncated } = incState.list, opt = (v, t) => (v ? t : '');
  await uiExportList({ btn, filename: 'ICO_Su_co', title: 'Danh sách sự cố',
    cols: [{ key: 'id', label: 'Mã', fmt: 'int' }, { key: 'title', label: 'Sự cố' }, { key: 'level', label: 'Mức' }, { key: 'status', label: 'Trạng thái' }, { key: 'source', label: 'Nguồn' },
      { key: 'openedAt', label: 'Mở lúc' }, { key: 'events', label: 'Số sự kiện', fmt: 'int' }, { key: 'assignee', label: 'Người xử lý' }, { key: 'ticket', label: 'Phiếu' },
      { key: 'ci', label: 'Đối tượng' }, { key: 'ip', label: 'IP' }, { key: 'flapping', label: 'Chập chờn' }],
    rows: ordered.map(i => ({ id: i.id, title: i.title, level: uiLevelText(i.level), status: INC_STATUS[i.status] || i.status, source: i.sourceLabel, openedAt: uiDateTime(i.openedAt, 'full'),
      events: i.eventCount, assignee: i.assigneeName || i.assignee || '', ticket: i.ticketRef || '', ci: i.ci ? i.ci.name : '', ip: i.ci && i.ci.ip || '', flapping: opt(i.flapping, 'Có') })),
    notes: [['Trạng thái', { active: 'Chưa đóng', open: 'Đang mở', acked: 'Đã nhận', resolved: 'Đã đóng' }[incState.status] || 'Tất cả'],
      ['Mức', uiLevelText(incState.level)], ['Nguồn', incState.source && (sources.find(s => s.key === incState.source) || {}).label],
      ['Mở trong', incDaysText(incState.days)], truncated && ['Giới hạn', `Chỉ gồm ${fmtInt(ordered.length)} sự cố mới nhất.`]] });
}

function incCi(ci) {
  if (!ci) return '<span class="muted-sub">Không gắn CI</span>';
  return `<a href="#/entity?type=ci&id=${encodeURIComponent(ci.id)}">${esc(ci.name)}</a>${ci.ip ? ` <span class="muted-sub sr-inline">(${esc(ci.ip)})</span>` : ''}`;
}

async function renderIncidentsView() {
  const mount = $('#incidentsMount');
  if (!mount) return;
  incBind(mount);
  const hp = uiHashParams(), id = hp.get('id');
  for (const k of Object.keys(INC_DEFAULT)) if (hp.has(k)) incState[k] = hp.get(k) === 'all' ? '' : hp.get(k);     // filters live in the URL: ?status= (all = tất cả) &level=&source=&days=
  if (id) incState.sel = id;             // deep link (inbox "Sự cố #N"): open that incident in the detail pane
  const keep = uiSheetKeep(mount);
  mount.innerHTML = uiLoading();
  try {
    const p = new URLSearchParams(Object.keys(INC_DEFAULT).map(k => [k, incState[k]]).filter(([, v]) => v));
    const [list, stats, tlInc, tlChg] = await Promise.all([api.incidents.incidents({ query: p }), incState.stats || api.incidents.incidentStats({ query: { months: 6 } }),
      api.incidents.incidents({ query: { days: 30 } }).catch(() => null), api.changes.changeLog({ query: { days: 30 } }).catch(() => null)]);   // the timeline is optional
    incState.stats = stats;
    const ordered = [...list.items].sort((a, b) => uiLevelCmp(a.level, b.level));   // stable: newest first inside a level
    incState.rows = new Map(ordered.map(i => [String(i.id), i]));
    incState.list = { ordered, sources: list.sources, truncated: list.truncated };
    if (!id && !ordered.some(i => String(i.id) === String(incState.sel))) incState.sel = ordered.length ? String(ordered[0].id) : '';
    if (incState.tlChart) { incState.tlChart.dispose(); incState.tlChart = null; }
    mount.innerHTML = incListHtml(list, ordered, stats) + incTimelinePanelHtml(tlInc, tlChg);
    const tl = mount.querySelector('#incTimeline');
    if (tl) incState.tlChart = incTimelineDraw(tl, ['Sự cố', 'Thay đổi'], incState.tl.pts);
    refreshIcons();
    keep();
    if (incState.sel) incSelect(incState.sel, false, !!id);
  } catch (err) { mount.innerHTML = uiError(err.message); keep(); }      // nothing left to show: the open sheet's history entry closes
}

/* Right of the verdict sentence: how fast incidents are handled this month and where they cluster (the tables below
   carry the detail). Nothing to say → no points, the band keeps one column. */
function incVerdictPoints(stats, ranked) {
  const m = stats.byMonth[stats.byMonth.length - 1], top = ranked && stats.topCis[0];
  const speed = [m && m.mttaMin != null ? `MTTA ${incDuration(m.mttaMin)}` : '', m && m.mttrMin != null ? `MTTR ${incDuration(m.mttrMin)}` : ''].filter(Boolean);
  return [m && m.incidents ? `Tháng ${m.key.split('-').reverse().join('/')}: ${fmtInt(m.incidents)} sự cố${speed.length ? `, ${speed.join(', ')}` : ''}` : '',
    top ? `Nhiều sự cố nhất: ${top.ci.name} (${fmtInt(top.incidents)})` : ''].filter(Boolean);
}

function incListHtml(list, ordered, stats) {
  const opt = (v, t, cur) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(t)}</option>`;
  const sel = (key, label, opts) => `<label class="field"><span>${esc(label)}</span><select data-inc-filter="${key}">${opts.map(([v, t]) => opt(v, t, incState[key])).join('')}</select></label>`;
  const view = (v, t) => `<button class="hm-view" type="button" data-inc-set="status" data-v="${esc(v)}" aria-pressed="${incState.status === v}">${esc(t)}</button>`;
  const chip = (key, v, t) => `<button class="hm-chip${incState[key] === v ? ' active' : ''}" type="button" data-inc-set="${key}" data-v="${esc(v)}" aria-pressed="${incState[key] === v}">${
    UI_LEVEL_RANK[v] !== undefined && v !== 'ok' ? `<span class="hm-lv lv-${esc(v)}" aria-hidden="true"></span>` : ''}${esc(t)}</button>`;
  // Status as chips (one tap, state visible); level, source and age fold into "Thêm bộ lọc", open when one is set.
  const extra = (incState.level ? 1 : 0) + (incState.source ? 1 : 0) + (incState.days ? 1 : 0);
  const changed = Object.keys(INC_DEFAULT).some(k => incState[k] !== INC_DEFAULT[k]);
  const filters = `<div class="inc-filters">
      <div class="hm-views" role="group" aria-label="Trạng thái">${[['active', 'Chưa đóng'], ['open', 'Đang mở'], ['acked', 'Đã nhận'], ['resolved', 'Đã đóng'], ['', 'Tất cả']].map(([v, t]) => view(v, t)).join('')}</div>
      ${changed ? '<button class="link-btn" type="button" data-inc-reset>Xoá bộ lọc</button>' : ''}
      ${uiXlsxButton(`data-inc-xlsx${ordered.length ? '' : ' disabled'}`)}
    <details class="rpt-opts inc-more"${extra ? ' open' : ''}><summary><i data-lucide="sliders-horizontal"></i>Thêm bộ lọc${extra ? ` (${extra})` : ''}</summary>
      <div class="hm-chips inc-level" role="group" aria-label="Mức">${[['', 'Mọi mức'], ['crit', 'VƯỢT NGƯỠNG'], ['bad', 'CẢNH BÁO'], ['warn', 'THEO DÕI']].map(([v, t]) => chip('level', v, t)).join('')}</div>
      <div class="form-grid-aligned">
      ${sel('source', 'Nguồn', [['', 'Mọi nguồn'], ...list.sources.map(s => [s.key, s.label])])}
      ${sel('days', 'Mở trong', [['', 'Mọi thời gian'], ...INC_DAYS])}</div></details></div>`;
  // Same list as the inbox: grouped by level, one line of facts, the object only when the incident has one.
  const groups = ['crit', 'bad', 'warn'].map(lvl => {
    const g = ordered.filter(i => i.level === lvl);
    if (!g.length) return '';
    return `<li class="hm-group" role="presentation"><span>${esc(UI_GROUP_LABEL[lvl] || lvl)}</span><span>${g.length}</span></li>` + g.map(i => `
      <li class="hm-row" role="option" id="inc-${esc(String(i.id))}" data-inc="${esc(String(i.id))}" aria-selected="${String(i.id) === String(incState.sel)}">
        <span class="hm-lv lv-${esc(i.level)}" aria-hidden="true"></span>
        <span class="hm-t">${esc(i.title)}</span>
        <span class="hm-r">${i.status !== 'open' ? `<b>${esc(INC_STATUS[i.status] || i.status)}</b>` : ''}${esc(uiDateTime(i.openedAt, 'short'))}</span>
        <span class="hm-m">#${esc(String(i.id))} · ${esc(i.sourceLabel)} · ${esc(fmtInt(i.eventCount))} sự kiện${i.assignee ? ` · ${esc(i.assigneeName || i.assignee)}` : ''}${i.ticketRef ? ` · phiếu ${esc(i.ticketRef)}` : ''}${i.ci ? ` · ${esc(i.ci.name)}${i.ci.ip ? ` (${esc(i.ci.ip)})` : ''}` : ''}${i.flapping ? ' · chập chờn' : ''}</span>
        <span class="sr-only">Mức ${esc(uiLevelText(i.level))}</span></li>`).join('');
  }).join('');
  const month = stats.byMonth.map(m => `<tr><td>${esc(m.key.split('-').reverse().join('/'))}</td><td class="num">${uiNumber(m.incidents)}</td>
      <td class="num">${uiNumber(m.crit)}</td><td class="num">${uiNumber(m.open)}</td><td class="num">${esc(incDuration(m.mttaMin))}</td>
      <td class="num">${esc(incDuration(m.mttrMin))}</td></tr>`).join('');
  const bySource = stats.bySource.map(m => `<tr><td>${esc(m.label)}</td><td class="num">${uiNumber(m.incidents)}</td>
      <td class="num">${esc(incDuration(m.mttaMin))}</td><td class="num">${esc(incDuration(m.mttrMin))}</td></tr>`).join('');
  const ranked = stats.topCis.some(t => t.incidents > 1);
  const top = !ranked ? '' : stats.topCis.map(t => `<li>${incCi(t.ci)} <span class="muted-sub sr-inline">${uiNumber(t.incidents)} sự cố</span></li>`).join('');
  const open = list.items.filter(i => i.status !== 'resolved');
  const worstLv = uiWorst('ok', ...open.map(i => i.level));
  const verdict = uiVerdict(worstLv, 'Sự cố chưa đóng', open.length
    ? `${fmtInt(open.length)} sự cố chưa đóng, ${fmtInt(open.filter(i => i.level === worstLv).length)} ở mức ${uiLevelWord(worstLv)}; ${fmtInt(open.filter(i => i.status === 'open').length)} chưa ai nhận.`
    : 'Không có sự cố nào đang mở.', incVerdictPoints(stats, ranked), 'Kết luận sự cố');
  return `${verdict}<section class="panel"><div class="panel-title" role="heading" aria-level="2">Danh sách sự cố</div>
      <p class="panel-sub inc-sub">Sự cố mở khi một đối tượng chuyển sang THEO DÕI trở lên và tự đóng khi mọi sự kiện của nó hết.</p>
      ${filters}
      <div class="hm-split hm-sheet cp-split" data-sel-param="id">
        <div class="hm-list">${groups ? `<ul class="hm-rows" id="incList" role="listbox" tabindex="0" aria-label="Sự cố, sắp theo mức">${groups}</ul>` : uiEmpty('Không có sự cố khớp bộ lọc.')}
          <p class="hm-hint"><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span><span><kbd>N</kbd> nhận</span><span><kbd>E</kbd> đóng</span><span>${esc(fmtInt(ordered.length))} sự cố${list.truncated ? ' (500 mới nhất)' : ''}</span></p></div>
        <div class="hm-detail" id="incDetail" aria-live="polite">${uiEmpty('Chọn một sự cố ở danh sách bên trái.')}</div>
      </div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Thống kê 6 tháng</div>
      <p class="panel-sub">MTTA: từ lúc mở đến lúc có người nhận. MTTR: từ lúc mở đến lúc đóng. Báo cáo tháng trước (sự cố, thay đổi, SLA):
        <button class="link-btn" type="button" data-inc-dl="pdf">PDF</button> · <button class="link-btn" type="button" data-inc-dl="xlsx">Excel</button></p>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Tháng</th><th class="num">Sự cố</th><th class="num">Vượt ngưỡng</th>
      <th class="num">Chưa đóng</th><th class="num">MTTA</th><th class="num">MTTR</th></tr></thead>
      <tbody>${month || uiEmptyRow(6, 'Chưa có sự cố trong 6 tháng.')}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo nguồn</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Nguồn</th><th class="num">Sự cố</th><th class="num">MTTA</th><th class="num">MTTR</th></tr></thead>
      <tbody>${bySource || uiEmptyRow(4, 'Chưa có dữ liệu.')}</tbody></table></div></section>
    ${top ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">10 đối tượng nhiều sự cố nhất</div>
      <ol class="en-links">${top}</ol></section>` : ''}`;
}

/* Select an incident: mark the row, keep the deep link, load its detail (timeline, changes before it, impact) into the pane. */
async function incSelect(id, focus, open) {
  incState.sel = String(id);
  uiListSelect('#incList', 'inc', id, focus);
  uiSelHash({ id: String(id) }, open);
  const box = $('#incDetail');
  if (!box) return;
  box.innerHTML = uiLoading();
  const sheet = uiSheetMode() && open;      // phones: a tapped / linked incident takes the screen, like the inbox
  if (sheet) uiSheet(box.closest('.hm-split'), true);
  try {
    // the list row already names the CI: detail and impact load together (a deep link outside the list: one after the other)
    const impact = (ci) => (ci && typeof enImpactText === 'function' ? api.cmdb.ciImpact(ci.id, { query: { direction: 'down' } }).catch(() => null) : null);
    const row = incState.rows.get(String(id));
    const [i, early] = await Promise.all([api.incidents.incident(id), row ? impact(row.ci) : null]);
    const imp = row ? early : await impact(i.ci);
    if (incState.sel !== String(id)) return;      // another row was picked meanwhile
    box.innerHTML = incDetailHtml(i, imp);
    refreshIcons();
    if (sheet) uiSheet(box.closest('.hm-split'), true);
  } catch (err) {
    if (incState.sel !== String(id)) return;
    box.innerHTML = uiError(`${err.message} Link có thể đã cũ: sự cố được giữ 13 tháng.`, '',
      '<button class="btn btn-secondary btn-sm" type="button" data-inc-reset>Về danh sách sự cố</button>', 'Không mở được sự cố này', 'missing');
  }
}

function incEventsHtml(events, link) {
  if (!events.length) return uiEmpty('Chưa có sự kiện.');
  return `<ul class="home-list">${events.map(e => `<li class="home-item"><div class="home-item-main">
      ${e.level ? uiLevelPill(e.level) : uiTag('Hết')} <b>${esc(INC_TRANSITION[e.transition] || e.transition)}</b> · ${esc(e.title)}${link && e.incidentId ? ` <a href="#/incidents?id=${esc(String(e.incidentId))}">Sự cố #${esc(String(e.incidentId))}</a>` : ''}
      <p class="home-item-detail">${esc(uiDateTime(e.at, 'short'))} · ${esc(e.sourceLabel)}${e.detail ? `: ${esc(e.detail)}` : ''}</p></div></li>`).join('')}</ul>`;
}

/* Timeline (ECharts, U-05): lanes on a time axis, point = one hour of one lane (count when several), shape = MASTER §3 glyph of the worst level.
   pts: [{ t (ms), lane (index), level, tip (plain text), href }]. The axis is the last 30 days up to now (older points widen it,
   nothing reaches into the future). ≤ 480 px the chart is skipped: the table below is the view. */
const INC_TL_SYMBOL = { ok: 'circle', warn: 'path://M0,50 Q50,0 100,50 Q50,100 0,50 Z M50,30 A20,20 0 1,0 50,70 A20,20 0 1,0 50,30 Z',   // eye
  bad: 'triangle', crit: 'path://M30,5 L70,5 L95,30 L95,70 L70,95 L30,95 L5,70 L5,30 Z' };   // octagon
const INC_TL_MAX = 400, INC_TL_DAYS = 30, INC_TL_TIP_LINES = 6;
function incTimelineLegend() {
  return `<div class="inc-tl-legend" aria-label="Chú giải">${['ok', 'warn', 'bad', 'crit'].map(uiLevelPill).join('')}${uiTag('Thay đổi / không mức')}</div>`;
}
function incTimelineHtml(tableHtml, note) {
  const narrow = matchMedia('(max-width: 480px)').matches;
  return `${narrow ? '' : `<div data-inc-tl-box><div class="inc-tl" data-inc-tl role="group" aria-label="Timeline"></div>${incTimelineLegend()}</div>`}${note ? `<p class="muted-sub">${esc(note)}</p>` : ''}
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary>${tableHtml}</details>`;
}

/* Points of the same lane and hour become one marker (worst level, count, tooltip lists them). */
function incTimelineBuckets(pts) {
  const m = new Map();
  for (const x of pts) {
    const k = `${x.lane}|${Math.floor(x.t / 36e5)}`, b = m.get(k);
    if (b) b.items.push(x); else m.set(k, { lane: x.lane, items: [x], t: Math.floor(x.t / 36e5) * 36e5 + 18e5 });
  }
  return [...m.values()].map(b => {
    const level = uiWorst('', ...b.items.map(x => x.level).filter(Boolean));
    const n = b.items.length, lines = b.items.slice(0, INC_TL_TIP_LINES).map(x => x.tip);
    return { t: n === 1 ? b.items[0].t : b.t, lane: b.lane, level, n, href: n === 1 ? b.items[0].href : '',
      tip: n === 1 ? lines[0] : `${n} mục (${uiDateTime(b.t, 'short')} + 1 giờ)\n${lines.join('\n')}${n > lines.length ? `\n… và ${n - lines.length} mục khác (xem bảng)` : ''}` };
  });
}

function incTimelineDraw(root, lanes, pts) {
  const el = root.querySelector('[data-inc-tl]');
  if (!el || !pts.length) { if (el) el.closest('[data-inc-tl-box]').remove(); return null; }
  el.style.height = `${96 + lanes.length * 44}px`;
  const now = Date.now(), max = now, min = Math.min(now - INC_TL_DAYS * 864e5, ...pts.map(x => x.t));
  const day = (v) => new Date(v).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit' });
  const data = incTimelineBuckets(pts.filter(x => x.t <= max));
  return uiEChart(el, (p) => {
    const color = { ok: p.ok, warn: p.warn, bad: p.bad, crit: p.crit };
    return {
      grid: { left: 8, right: 16, top: 12, bottom: 28, containLabel: true },
      tooltip: { trigger: 'item' },
      tipText: (x) => x.data.tip,
      xAxis: { type: 'time', min, max, axisLabel: { color: p.muted, formatter: day }, axisLine: { lineStyle: { color: p.axis } }, splitLine: { lineStyle: { color: p.grid } } },
      yAxis: { type: 'category', data: lanes, inverse: true, axisLabel: { color: p.muted }, axisLine: { lineStyle: { color: p.axis } }, splitLine: { show: true, lineStyle: { color: p.grid } } },
      series: [{ type: 'scatter', cursor: 'pointer', labelLayout: { hideOverlap: true }, data: data.map(x => ({ value: [x.t, x.lane], tip: x.tip, href: x.href,
        symbol: INC_TL_SYMBOL[x.level] || 'circle', symbolSize: x.n > 1 ? 18 : 13,
        label: { show: x.n > 1, position: 'top', formatter: String(x.n), color: p.text, fontSize: 11 },
        itemStyle: { color: color[x.level] || p.series[0], borderColor: p.text, borderWidth: 1 } })) }],
    };
  }, (e) => { if (e.data && e.data.href) location.hash = e.data.href; });
}

/* Event of the CI timeline / incident row → timeline point. */
const incEventPoint = (e, lane) => ({ t: Date.parse(e.at), lane, level: e.level, href: e.incidentId ? `#/incidents?id=${e.incidentId}` : '',
  tip: `${INC_TRANSITION[e.transition] || e.transition}: ${e.title}\n${uiDateTime(e.at, 'short')} · ${e.sourceLabel}` });
const incChangePoint = (c, lane) => { const obj = c.object || (c.ci && c.ci.name) || ''; return ({ t: Date.parse(c.at), lane, level: '', href: c.ci ? `#/entity?type=ci&id=${encodeURIComponent(c.ci.id)}` : '',
  obj, title: `${c.kindLabel}${c.message ? `: ${c.message}` : ''}`,
  tip: `${c.kindLabel}: ${obj || 'không rõ'}\n${uiDateTime(c.at, 'short')} · ${c.user || 'hệ thống'}${c.message ? `\n${c.message}` : ''}` }); };

/* The chart as a real table: one row per plotted item (incidents and changes), newest first. */
function incTimelineTable(pts) {
  const link = (x, text) => x.href ? `<a href="${esc(x.href)}">${esc(text)}</a>` : esc(text);
  return `<div class="table-scroll" role="region" tabindex="0" aria-label="Timeline dạng bảng"><table class="data-table inc-tl-table"><thead><tr><th>Thời điểm</th><th>Mức</th><th>Đối tượng</th><th>Tiêu đề</th></tr></thead>
    <tbody>${pts.slice(0, INC_TL_MAX).map(x => `<tr><td>${esc(uiDateTime(x.t, 'short'))}</td><td>${x.level ? uiLevelPill(x.level) : uiTag('Thay đổi')}</td><td>${esc(x.obj || UI_DASH)}</td><td>${link(x, x.title)}</td></tr>`).join('')}${pts.length > INC_TL_MAX ? `<tr><td colspan="4" class="muted-sub">… và ${fmtInt(pts.length - INC_TL_MAX)} mục khác</td></tr>` : ''}</tbody></table></div>`;
}

/* 30 days of incidents + changes on the incidents page; null when either list is unavailable. */
function incTimelinePanelHtml(incs, chg) {
  if (!incs || !chg) return '';
  const inc = incs.items.filter(i => i.openedAt).map(i => { const title = `Sự cố #${i.id}: ${i.title}`; return { t: Date.parse(i.openedAt), lane: 0, level: i.level, href: `#/incidents?id=${i.id}`,
    obj: i.ci ? i.ci.name : '', title, tip: `${title}\n${uiDateTime(i.openedAt, 'short')} · ${i.sourceLabel}` }; });
  const cg = chg.items.filter(c => c.at).map(c => incChangePoint(c, 1));
  const all = [...inc, ...cg].sort((a, b) => b.t - a.t), cut = all.length > INC_TL_MAX;
  incState.tl = { pts: all.slice(0, INC_TL_MAX) };
  return `<section class="panel" id="incTimeline"><div class="panel-title" role="heading" aria-level="2">Timeline 30 ngày</div>
    <p class="panel-sub">Sự cố và thay đổi toàn hệ thống. Bấm một điểm để mở sự cố hoặc đối tượng; số trên điểm là số mục trong cùng giờ.</p>
    ${incTimelineHtml(incTimelineTable(all), cut ? `Chỉ vẽ ${fmtInt(INC_TL_MAX)} điểm mới nhất trên ${fmtInt(all.length)}; bảng có đủ.` : '')}</section>`;
}

// Pick from the people who can use the app (name only), like the Inbox "Ai xử lý" select; '' = unassign.
async function incPickAssignee(id, current, currentName) {
  let people;
  try { people = await api.incidents.incidentAssignees(id); } catch (e) { uiAlert(e.message); return null; }
  // the current assignee may have left the list (account disabled): keep it selectable so a submit does not clear it
  if (current && !people.some(p => p.username === current)) people.push({ username: current, displayName: `${currentName || current} (không còn trong danh sách)` });
  const dlg = uiDialog('incAssign', { title: 'Giao sự cố', narrow: true });
  dlg.body.innerHTML = `<form method="dialog"><label class="field"><span>Người xử lý</span><select id="incAssignSel">
      <option value="">— Chưa giao —</option>${people.map(p => `<option value="${esc(p.username)}"${p.username === current ? ' selected' : ''}>${esc(p.displayName)}</option>`).join('')}</select></label>
    <div class="src-dialog-actions"><button class="btn btn-ghost btn-sm" value="no" type="button" data-prompt="no">Huỷ</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" value="yes" type="submit">Giao việc</button></div></form>`;
  dlg.body.querySelectorAll('[data-prompt]').forEach(b => { b.onclick = () => dlg.el.close('no'); });
  return new Promise(resolve => {
    dlg.el.addEventListener('close', () => resolve(dlg.el.returnValue === 'yes' ? $('#incAssignSel', dlg.el).value : null), { once: true });
    dlg.el.returnValue = '';
    dlg.el.showModal();
  });
}

function incDetailHtml(i, imp) {
  const tk = '<button class="btn btn-secondary btn-sm" type="button" data-inc-act="ticket">Số phiếu SDP</button>';
  const act = i.status === 'resolved' ? `<div class="hm-d-actions">${tk}</div>` : `<div class="hm-d-actions">
      ${i.status === 'open' ? '<button class="btn btn-primary btn-sm" type="button" data-inc-act="ack">Nhận xử lý <kbd>N</kbd></button>' : ''}
      <button class="btn ${i.status === 'open' ? 'btn-secondary' : 'btn-primary'} btn-sm" type="button" data-inc-act="resolve"><i data-lucide="check"></i>Đóng sự cố <kbd>E</kbd></button>
      <button class="btn btn-secondary btn-sm" type="button" data-inc-act="assign">Giao việc</button>${tk}</div>`;
  const facts = [['Trạng thái', uiTag(INC_STATUS[i.status] || i.status)], ...(i.ci ? [['Đối tượng', incCi(i.ci)]] : []), ...(i.root ? [['Gốc sự cố', incCi(i.root)]] : []),
    ['Nhận', i.ackedAt ? `${esc(uiDateTime(i.ackedAt, 'short'))} · ${esc(i.ackedBy || '')}` : 'chưa ai nhận'], ...(i.assignee ? [['Người xử lý', esc(i.assigneeName || i.assignee)]] : []),
    ...(i.resolvedAt ? [['Đóng', `${esc(uiDateTime(i.resolvedAt, 'short'))} · ${esc(i.resolvedBy === 'system' ? 'tự động (mọi sự kiện đã hết)' : i.resolvedBy || '')}`]] : []),
    ...(i.ticketRef ? [['Phiếu SDP', i.ticketUrl ? `<a href="${esc(i.ticketUrl)}" target="_blank" rel="noopener noreferrer">${esc(i.ticketRef)}</a>` : esc(i.ticketRef)]] : []),
    ...(i.flapping ? [['Chập chờn', 'Có: mở / đóng nhiều lần trong 6 giờ']] : []), ...(i.note ? [['Ghi chú', esc(i.note)]] : [])];
  return `${uiSheetBar('data-inc-back', 'Về danh sách sự cố')}
    <div class="hm-d-top">${uiLevelPill(i.level)}<h3>${esc(i.title)}</h3></div>
    <div class="hm-d-meta"><span>Sự cố #${esc(String(i.id))}</span><span>${esc(i.sourceLabel)}</span><span>Mở ${esc(uiDateTime(i.openedAt, 'short'))}</span></div>
    ${act}
    <dl class="sp-dl">${facts.map(([k, v]) => `<div class="sp-dl-item"><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>
    ${imp ? `<div class="hm-d-sec"><h4>Tác động</h4><p>${esc(enImpactText(imp))}</p></div>` : ''}
    <div class="hm-d-sec"><h4>Diễn biến</h4>${incEventsHtml(i.events)}</div>
    <div class="hm-d-sec"><h4>Thay đổi trong 24 giờ trước sự cố</h4><p class="muted-sub">Event vCenter trên các đối tượng của sự cố: ai đổi gì ngay trước khi lỗi.</p>${chgListHtml(i.changesBefore || [])}</div>`;
}

function incBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const reload = () => {
    uiSetHashParams({ id: '', ...Object.fromEntries(Object.keys(INC_DEFAULT).map(k => [k, incState[k] === INC_DEFAULT[k] ? '' : incState[k] || 'all'])) });
    renderIncidentsView();
  };
  mount.addEventListener('change', (e) => {
    const f = e.target.closest('[data-inc-filter]');
    if (f) { incState[f.dataset.incFilter] = f.value; reload(); }
  });
  mount.addEventListener('click', async (e) => {
    let b;
    if ((b = e.target.closest('[data-inc-set]'))) { incState[b.dataset.incSet] = b.dataset.v; reload(); return; }
    if ((b = e.target.closest('[data-inc-xlsx]'))) { incExport(b); return; }
    if ((b = e.target.closest('[data-inc-dl]'))) { ({ pdf: api.incidents.reportPdf, xlsx: api.incidents.reportXlsx })[b.dataset.incDl].download(undefined, `ICO_Su_co_SLA.${b.dataset.incDl}`); return; }
    if (e.target.closest('[data-inc-reset]')) { Object.assign(incState, INC_DEFAULT); reload(); return; }
    if (e.target.closest('[data-inc-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const a = e.target.closest('[data-inc-act]');
    if (a) {
      const id = incState.sel, action = a.dataset.incAct;
      let body = {};
      if (action === 'assign') {
        const who = await (() => { const r = incState.rows.get(String(id)) || {}; return incPickAssignee(id, r.assignee, r.assigneeName); })();
        if (who === null) return;
        body = { assignee: who };
      } else if (action === 'ticket') {
        const ref = await uiPrompt(`Số phiếu ServiceDesk của sự cố #${id} (chữ, số, # . _ - ; để trống = xoá).`, (incState.rows.get(String(id)) || {}).ticketRef || '', { okLabel: 'Lưu' });
        if (ref === null) return;
        body = { note: ref };
      } else if (action === 'resolve') {
        const note = await uiPrompt(`Đóng sự cố #${id} cho mọi người? Ghi nguyên nhân / cách xử lý (có thể để trống).`, '', { okLabel: 'Đóng sự cố' });
        if (note === null) return;
        body = { note };
      }
      try {
        await api.incidents.incidentAction(id, action, { body });
        if (action === 'ack' || action === 'resolve') incState.stats = null;        // MTTA / MTTR move on ack and resolve
        renderIncidentsView();
      }
      catch (err) { uiAlert(err.message); }
      return;
    }
    const row = e.target.closest('[data-inc]');
    if (row && !e.target.closest('a')) incSelect(row.dataset.inc, false, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#incList')) return;
    // E closes, N picks up the selected incident: the same keys and order as the inbox (E = xong)
    const act = !e.ctrlKey && !e.metaKey && !e.altKey && { e: 'resolve', n: 'ack' }[e.key.toLowerCase()];
    const btn = act && $(`#incDetail [data-inc-act="${act}"]`);
    if (btn) { e.preventDefault(); btn.click(); return; }
    uiListKeys(e, 'inc', incState.sel, incSelect, () => uiFocusDetail('#incDetail'));
  });
}

/* =========================================================
   Vận hành → Nhật ký thay đổi (ICO v2 G6): vCenter events (ai · gì · khi nào) + snapshot changes no event explains.
   Data: changes?kind=&user=&q=&days= (owner filter added by apiRequest), ci/<id>/changes.
   ========================================================= */
const chgState = { kind: '', user: '', q: '', days: '7', ci: '' };
let chgList = null;      // last result, kept out of chgState (that object builds the query + hash)

/* One change row: object (+ IP for VMs, rule 9), what, who, when. Shared by the page, the entity card and the incident page. */
function chgRowHtml(c) {
  const obj = c.ci ? `<a href="#/entity?type=ci&id=${encodeURIComponent(c.ci.id)}">${esc(c.object || c.ci.name)}</a>` : esc(c.object || 'không rõ');
  return `<tr><td>${c.at ? esc(uiDateTime(c.at, 'short')) : uiTag('snapshot')}</td><td>${uiTag(c.kindLabel)}</td>
    <td>${obj}${c.vcenterKey ? `<span class="muted-sub">${esc(c.vcenterKey)}</span>` : ''}</td><td class="mono">${c.ip ? esc(c.ip) : '<span class="muted-sub">chưa có</span>'}</td>
    <td>${esc(c.user || (c.source === 'snapshot' ? 'không rõ (so sánh snapshot)' : 'hệ thống'))}</td>
    <td>${esc(c.message || '')}</td></tr>`;
}

function chgListHtml(items) {
  if (!items.length) return uiEmpty('Chưa có thay đổi.');
  return `<div class="table-scroll"><table class="data-table"><thead><tr><th>Lúc</th><th>Thay đổi</th><th>Đối tượng</th><th>IP</th>
    <th>Người thực hiện</th><th>Chi tiết</th></tr></thead><tbody>${items.map(chgRowHtml).join('')}</tbody></table></div>`;
}

function chgFailTable(title, head, rows) {
  const pct = (r) => (r.pct == null ? UI_DASH : `${uiNumber(r.pct, 1)} %`);
  return `<div><div class="muted-sub"><b>${esc(title)}</b></div><div class="table-scroll" role="region" tabindex="0" aria-label="${esc(title)}">
    <table class="data-table"><thead><tr><th>${esc(head)}</th><th class="num">Thay đổi</th><th class="num">Gây sự cố</th><th class="num">Tỷ lệ</th></tr></thead>
    <tbody>${rows.map(r => `<tr><td>${esc(r.name)}</td><td class="num">${uiNumber(r.changes)}</td><td class="num">${uiNumber(r.failed)}</td><td class="num">${pct(r)}</td></tr>`).join('')
      || `<tr><td colspan="4">${UI_DASH}</td></tr>`}</tbody></table></div></div>`;
}

function chgFailHtml(f) {
  if (!f) return '';
  const t = f.total, max = Math.max(1, ...f.byHour.map(h => h.changes));
  const hours = f.byHour.map(h => `<div class="chg-hour" title="${esc(`${h.hour} giờ: ${h.changes} thay đổi, ${h.failed} gây sự cố`)}">
    <span class="chg-bar" style="height:${Math.round(h.changes * 100 / max)}%"><i style="height:${h.changes ? Math.round(h.failed * 100 / h.changes) : 0}%"></i></span><small>${h.hour}</small></div>`).join('');
  return `<details class="panel"><summary class="panel-title">Thay đổi dẫn tới sự cố — ${uiNumber(t.failed)} / ${uiNumber(t.changes)} trong 12 tháng</summary>
    <p class="panel-sub">Thao tác có người thực hiện được tính là gây sự cố khi nó là thao tác gần nhất trên cùng đối tượng trước một sự cố mở trong ${uiNumber(f.windowHours)} giờ (không tính DRS / HA, không lan sang host / cluster, chưa tính ${uiNumber(f.windowHours)} giờ gần nhất).</p>
    ${uiKpiStrip([{ label: 'Thay đổi 12 tháng', value: uiNumber(t.changes) }, { label: 'Gây sự cố', value: uiNumber(t.failed) },
      { label: 'Tỷ lệ', value: t.pct == null ? UI_DASH : uiNumber(t.pct, 1), unit: t.pct == null ? '' : '%' }])}
    <div class="chg-fail-grid">
      ${chgFailTable('Theo tháng', 'Tháng', f.byMonth.filter(r => r.changes).map(r => ({ ...r, name: `${r.month.slice(5)}/${r.month.slice(0, 4)}` })))}
      ${chgFailTable('Theo loại thay đổi', 'Loại', f.byKind.map(r => ({ ...r, name: r.label })))}
      ${chgFailTable('Theo cluster (10 cao nhất)', 'Cluster', f.byCluster.map(r => ({ ...r, name: r.cluster })))}
    </div>
    <div class="muted-sub"><b>Theo giờ trong ngày (giờ Việt Nam)</b> — chiều cao = số thay đổi, phần đậm = gây sự cố</div>
    <div class="chg-hours" role="img" aria-label="Số thay đổi theo giờ trong ngày">${hours}</div></details>`;
}

async function renderChangesView() {
  const mount = $('#changesMount');
  if (!mount) return;
  chgBind(mount);
  const hp = uiHashParams();
  for (const k of ['q', 'kind', 'user', 'days', 'ci']) if (hp.has(k) && (k !== 'ci' || /^\d+$/.test(hp.get(k)))) chgState[k] = hp.get(k);     // ?q=<tên đối tượng> · kind · user · days
  mount.innerHTML = uiLoading();
  try {
    const [d, fail] = await Promise.all([api.changes.changeLog({ query: new URLSearchParams(Object.entries(chgState).filter(([, v]) => v)) }),
      api.changes.changeFailure().catch(() => null)]);       // the failure panel is optional: no panel when it fails
    const opt = (v, t, cur) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(t)}</option>`;
    chgList = d;
    mount.innerHTML = `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Nhật ký thay đổi</div>
      <p class="panel-sub">Đọc từ event vCenter (chỉ đọc). Người thực hiện là tài khoản vCenter; DRS / HA ghi là hệ thống.</p>
      <div class="form-grid-aligned">
        <label class="field"><span>Thay đổi</span><select data-chg-filter="kind">${opt('', 'Mọi loại', chgState.kind)}${d.kinds.map(k => opt(k.key, k.label, chgState.kind)).join('')}</select></label>
        <label class="field"><span>Người thực hiện</span><select data-chg-filter="user">${opt('', 'Mọi người', chgState.user)}${d.users.map(u => opt(u, u, chgState.user)).join('')}</select></label>
        <label class="field"><span>Thời gian</span><select data-chg-filter="days">${INC_DAYS.map(([v, t]) => opt(v, t, chgState.days)).join('')}</select></label>
        <label class="field"><span>Tìm đối tượng</span><input type="search" data-chg-filter="q" value="${esc(chgState.q)}" maxlength="80"></label>
      </div>
      <div class="panel-toolbar">${uiXlsxButton(`data-chg-xlsx${d.items.length ? '' : ' disabled'}`)}</div>
      ${chgState.ci ? `<p class="muted-sub">Đang lọc theo CI #${esc(chgState.ci)} · <button class="btn btn-ghost btn-sm" type="button" data-chg-clear-ci>Bỏ lọc</button></p>` : ''}
      ${chgListHtml(d.items)}${d.truncated ? '<p class="muted-sub">Chỉ hiện 1.000 thay đổi mới nhất — thu hẹp bộ lọc.</p>' : ''}</section>
    ${d.snapshot.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Chỉ thấy qua so sánh snapshot</div>
      <p class="panel-sub">VM thêm / bớt / đổi cấu hình giữa hai lần đồng bộ mà không có event tương ứng (event đã quá hạn lưu của vCenter hoặc chưa đọc).</p>
      ${chgListHtml(d.snapshot)}</section>` : ''}${chgFailHtml(fail)}`;
    refreshIcons();
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

/* Same cells as chgRowHtml, as text; a VM row keeps its IP column. */
async function chgExport(btn) {
  const d = chgList;
  await uiExportList({ btn, filename: 'ICO_Nhat_ky_thay_doi', title: 'Nhật ký thay đổi',
    cols: [{ key: 'at', label: 'Lúc' }, { key: 'kind', label: 'Thay đổi' }, { key: 'object', label: 'Đối tượng' }, { key: 'vcenter', label: 'vCenter' }, { key: 'ip', label: 'IP' },
      { key: 'user', label: 'Người thực hiện' }, { key: 'message', label: 'Chi tiết' }],
    rows: d.items.map(c => ({ at: c.at ? uiDateTime(c.at, 'full') : 'snapshot', kind: c.kindLabel, object: c.object || (c.ci && c.ci.name) || 'không rõ', vcenter: c.vcenterKey || '', ip: c.ip || '',
      user: c.user || (c.source === 'snapshot' ? 'không rõ (so sánh snapshot)' : 'hệ thống'), message: c.message || '' })),
    notes: [['Thay đổi', chgState.kind && (d.kinds.find(k => k.key === chgState.kind) || {}).label], ['Người thực hiện', chgState.user], ['Thời gian', incDaysText(chgState.days)],
      ['Tìm đối tượng', chgState.q], ['Mã CI', chgState.ci], d.truncated && ['Giới hạn', `Chỉ gồm ${fmtInt(d.items.length)} thay đổi mới nhất.`]] });
}

function chgBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('change', (e) => {
    const f = e.target.closest('[data-chg-filter]');
    if (f) { chgState[f.dataset.chgFilter] = f.value.trim(); uiSetHashParams(chgState); renderChangesView(); }
  });
  mount.addEventListener('click', (e) => {
    const xl = e.target.closest('[data-chg-xlsx]');
    if (xl) { chgExport(xl); return; }
    if (e.target.closest('[data-chg-clear-ci]')) { chgState.ci = ''; uiSetHashParams(chgState); renderChangesView(); }
  });
}
