/* =========================================================
   Capacity → Nghẽn tài nguyên (ICO v2 G9c): CPU ready / co-stop, balloon, swap, disk latency read with QueryPerf
   (realtime, 15 minutes averaged at each sync). Data: contention (contention/service.report — same as Inbox).
   Separate from the overcommit % of the Capacity tab (allocation vs threshold).
   ========================================================= */
const ctnState = { q: '', issues: false, sel: '', days: 7, data: null, chart: null, hm: { metric: 'readyP95', days: 7, data: null, chart: null } };
const CT_HM = { readyP95: 'CPU ready p95 (%)', costopP95: 'Co-stop p95 (%)', contendedPct: 'VM nghẽn CPU ready (%)' };
const CT_LV = (lv) => uiLevelPill(lv === 'ok' ? 'ok' : lv);
const ctN = (v, d = 1) => (v === null || v === undefined ? '—' : uiNumber(v, d));

async function renderContentionView() {
  const mount = $('#contentionMount');
  if (!mount) return;
  ctBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('q')) ctnState.q = p.get('q');
  if (p.has('sel')) ctnState.sel = p.get('sel');
  const keep = uiSheetKeep(mount);
  mount.innerHTML = uiLoading();
  try {
    ctnState.data = await apiShared(api.contention.report, 60000);
    ctRender(mount, p.has('sel'), keep);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

/* Reasons that do not restate a figure already shown as the row's main number / in the detail's figures (ready %, disk latency). */
const ctWhyText = (r) => r.reasons.filter(x => !/^(CPU ready|độ trễ disk)/.test(x)).join('; ');
const ctWhy = (r) => esc(ctWhyText(r));

function ctMatch(r) {
  const q = ctnState.q.toLowerCase();
  return !q || [r.name, r.cluster, r.host, r.ip, r.vcenterKey].some(v => String(v || '').toLowerCase().includes(q));
}

/* Verdict: VMs / hosts over a threshold, the worst cluster and the highest CPU ready. */
function ctVerdict(d) {
  const s = d.summary, t = d.thresholds;
  if (!s.vms && !s.hosts) return uiNote('Chưa có số đo nghẽn (chỉ vCenter có số đo) — chờ lần đồng bộ vCenter tới.');
  const lv = s.level;
  const meta = `${fmtInt(s.vms)} VM · ${fmtInt(s.hosts)} host đã đo`;
  if (lv === 'ok') return uiVerdict('ok', meta, 'Không VM hay host nào đang nghẽn.', [], 'Kết luận nghẽn tài nguyên');
  const hotCl = d.clusters.filter(c => c.level !== 'ok').sort((a, b) => b.sharePct - a.sharePct);
  const top = d.vms.filter(r => r.readyPct !== null).sort((a, b) => b.readyPct - a.readyPct)[0];
  const parts = [[s.hotVms, 'VM nghẽn'], [s.hotHosts, 'host nghẽn'], [hotCl.length, 'cluster có nhiều VM nghẽn']].filter(([n]) => n).map(([n, w]) => `${fmtInt(n)} ${w}`);
  const points = [];
  if (top && top.readyPct >= t.ready[0]) points.push(`CPU ready cao nhất ${ctN(top.readyPct)}\u00a0% ở ${top.name} (${top.ip || 'không có IP'}), cluster ${top.cluster || '—'}.`);
  if (hotCl[0]) points.push(`Cluster ${hotCl[0].cluster}: ${fmtInt(hotCl[0].hot)} / ${fmtInt(hotCl[0].vms)} VM nghẽn (${ctN(hotCl[0].sharePct)}\u00a0%).`);
  return uiVerdict(lv, meta, parts.length ? `${parts.join(', ')}.` : 'Có balloon, swap hoặc độ trễ disk vượt ngưỡng — xem bảng bên dưới.', points, 'Kết luận nghẽn tài nguyên');
}

/* One list, worst level first, then the main figure (ready % of a VM, latency of a host); a wide screen opens its first row = the worst.
   The screen and the Excel read the same rows. */
function ctList(d) {
  const keep1 = (r) => ctMatch(r) && (!ctnState.issues || r.level !== 'ok');
  const vms = d.vms.filter(keep1), hosts = d.hosts.filter(keep1);
  const items = [...hosts.map(r => ({ kind: 'host', r, n: r.latencyMs || 0 })), ...vms.map(r => ({ kind: 'vm', r, n: r.readyPct || 0 }))]
    .sort((x, y) => uiLevelCmp(x.r.level, y.r.level) || y.n - x.n);
  return { items, vms, hosts };
}

const CT_XLSX_COLS = [['kind', 'Loại'], ['name', 'Tên'], ['ip', 'IP'], ['level', 'Trạng thái'], ['cluster', 'Cluster'], ['vcenterKey', 'vCenter'], ['readyPct', 'CPU ready (%)', 'num1'],
  ['costopPct', 'Co-stop (%)', 'num1'], ['latencyMs', 'Độ trễ disk (ms)', 'num1'], ['balloonMB', 'Balloon (MB)', 'int'], ['swappedMB', 'Swap (MB)', 'int'], ['vcpu', 'vCPU', 'int'], ['why', 'Lý do']];
async function ctExport(btn) {
  const rows = ctList(ctnState.data).items.map(({ kind, r }) => ({ ...r, kind: kind === 'vm' ? 'VM' : 'Host', level: uiLevelText(r.level), why: ctWhyText(r) }));
  await uiExportList({ btn, filename: 'ICO_Nghen_tai_nguyen', title: 'Nghẽn tài nguyên', cols: CT_XLSX_COLS, rows,
    notes: [['Tìm', ctnState.q], ['Chỉ mục cần xử lý', ctnState.issues && 'Có']] });
}

/* deep: a ?sel= link opens the detail (phones: the sheet); keep: puts back a sheet that was open before the redraw. */
function ctRender(mount, deep, keep) {
  const d = ctnState.data, s = d.summary, t = d.thresholds;
  const row = (kind, r, i, right, meta) => `<li class="hm-row" role="option" id="ct-r-${i}" data-ct-open="${esc(`${kind}|${r.vcenterKey}|${r.name}`)}" aria-selected="${ctnState.sel === `${kind}|${r.vcenterKey}|${r.name}`}">
      <span class="hm-lv lv-${esc(r.level)}" aria-hidden="true"></span><span class="hm-t">${uiTag(kind === 'vm' ? 'VM' : 'Host')} ${esc(r.name)}${kind === 'vm' ? ` ${uiVmIp(r.ip)}` : ''}</span>
      <span class="hm-r"><b>${right}</b>${uiRowLevel(r.level)}</span><span class="hm-m">${meta}${ctWhy(r) ? `<span class="muted-sub">${ctWhy(r)}</span>` : ''}</span></li>`;
  const { items, vms, hosts } = ctList(d);
  const shown = items.slice(0, 200).map(({ kind, r }, i) => kind === 'host'
    ? row('host', r, i, `${ctN(r.latencyMs)} ms`, `${esc(r.cluster || '—')} · balloon ${ctN(r.balloonMB, 0)} MB`)
    : row('vm', r, i, `Ready ${ctN(r.readyPct, 2)}\u00a0%`, `${esc(r.cluster || '—')} · ${uiNumber(r.vcpu)} vCPU · độ trễ ${ctN(r.latencyMs)} ms`)).join('');
  const clRows = d.clusters.filter(c => !ctnState.q || c.cluster.toLowerCase().includes(ctnState.q.toLowerCase())).map(c => `<tr>
      <td>${CT_LV(c.level)}</td><td>${uiEntityLink('cluster', c.cluster, c.vcenterKey)}<span class="muted-sub">${esc(c.vcenterKey)}</span></td>
      <td class="num">${uiNumber(c.hot)} / ${uiNumber(c.vms)}</td><td class="num">${uiNumber(c.sharePct, 1)}\u00a0%</td><td class="num">${uiNumber(c.readyAvg, 2)}\u00a0%</td></tr>`).join('');
  const hostVm = uiListPage({ verdict: ctVerdict(d), title: 'Host và VM, nghẽn nhiều nhất trước', sub: 'Bấm một dòng để xem số đo hiện tại và xu hướng 7 / 30 ngày.',
    bar: uiListBar({ qAttr: 'data-ct-q', q: ctnState.q, placeholder: 'VM, IP, host, cluster', issuesAttr: 'data-ct-issues', issues: ctnState.issues,
      extra: uiXlsxButton('data-ct-xlsx', items.length) }),
    split: shown ? `<section class="hm-split hm-sheet cp-split" data-sel-param="sel" aria-label="Host và VM nghẽn"><div class="hm-list"><ul class="hm-rows" id="ctList" role="listbox" tabindex="0" aria-label="Host và VM">${shown}</ul>
        <p class="hm-hint"><span>${uiNumber(hosts.length)} host · ${uiNumber(Math.min(vms.length, items.length))} VM${items.length > 200 ? ` · hiện 200 / ${uiNumber(items.length)} dòng, lọc thêm để xem phần còn lại` : ''}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="ctnDetail" aria-live="polite">${uiEmpty('Chọn một host hoặc VM ở danh sách bên trái.')}</div></section>` : uiEmpty('Không có VM hay host khớp.') });
  mount.innerHTML = `${hostVm}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Tổng quan nghẽn</div>
      <p class="panel-sub">Trung bình 15 phút gần nhất của mỗi lần đồng bộ vCenter (chỉ đọc).</p></div></div>
      ${uiKpiStrip([{ label: 'VM nghẽn', value: uiNumber(s.hotVms), sub: `${uiNumber(s.badVms)} mức cảnh báo · ${uiNumber(s.vms)} VM đã đo` },
        { label: 'Host nghẽn', value: uiNumber(s.hotHosts), sub: `${uiNumber(s.hosts)} host đã đo` },
        { label: 'Cluster cảnh báo', value: uiNumber(d.clusters.filter(c => c.level !== 'ok').length), sub: `${uiNumber(d.clusters.length)} cluster` },
        { label: 'Đo lúc', value: s.capturedAt ? uiDateTime(s.capturedAt, 'short') : '—' }])}
      <details class="chart-table"><summary>Ngưỡng đánh giá</summary>
        <p class="muted-sub">CPU ready ≥ ${uiNumber(t.ready[0])}\u00a0% theo dõi, ≥ ${uiNumber(t.ready[1])}\u00a0% cảnh báo; co-stop${uiInfo('Tỷ lệ thời gian một vCPU phải chờ các vCPU khác của cùng VM. Cao khi VM có quá nhiều vCPU: giảm số vCPU.', 'Co-stop')} ≥ ${uiNumber(t.costop[0])}\u00a0%; độ trễ disk ≥ ${uiNumber(t.latency[0])} / ${uiNumber(t.latency[1])} ms;
          balloon / swap kéo dài ≥ ${uiNumber(t.sustained)} lần đồng bộ; cluster có ≥ ${uiNumber(t.clusterSharePct)}\u00a0% VM nghẽn là cảnh báo. Khác % ngưỡng overcommit ở tab Capacity.</p></details></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo cluster</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>Cluster</th><th class="num">VM nghẽn</th><th class="num">Tỷ lệ</th><th class="num">CPU ready TB</th></tr></thead>
        <tbody>${clRows || uiEmptyRow(5, 'Chưa có số đo.')}</tbody></table></div></section>
    ${ctHmShell()}`;
  refreshIcons();
  ctHmLoad(mount);
  if ($('#ctList')) {      // a re-render (search, heatmap click) keeps the open detail; a wide screen opens the first row when nothing is picked
    if (!deep) ctnState.sel = uiListPick('#ctList', 'ctOpen', ctnState.sel);      // a linked row outside the list still opens
    if (keep) keep();
    if (ctnState.sel) ctSelect(ctnState.sel, !!deep);
    if (deep) uiRevealSplit(mount);
    uiPhoneRows($('#ctList'));
  }
}

/* Heatmap cluster × time from contention/heatmap (metrics kind "cluster", written at each sync). */
function ctHmShell() {
  const h = ctnState.hm, sel = (list, cur, attr) => `<select ${attr}>${list.map(([v, l]) => `<option value="${v}"${String(v) === String(cur) ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
  return `<section class="panel" data-ct-hm><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Bản đồ nhiệt</div>
      <p class="panel-sub">Mỗi hàng một cluster, mỗi cột một giờ (khoảng dài hơn thì theo ngày). Ô có ▲ chạm ngưỡng theo dõi; bấm một ô để lọc bảng VM theo cluster đó.</p></div>
      <div class="panel-toolbar"><label class="field"><span>Chỉ số</span>${sel(Object.entries(CT_HM), h.metric, 'data-ct-hm-metric')}</label>
        <label class="field"><span>Khoảng</span>${sel([[1, '1 ngày'], [7, '7 ngày'], [30, '30 ngày']], h.days, 'data-ct-hm-days')}</label></div></div>
    <div data-ct-hm-body>${uiLoading()}</div></section>`;
}

async function ctHmLoad(mount) {
  const h = ctnState.hm, body = mount.querySelector('[data-ct-hm-body]');
  if (!body) return;
  if (!h.data || h.data.metric !== h.metric || h.data.days !== h.days) {
    body.innerHTML = uiLoading();
    try { h.data = { ...await api.contention.heatmap({ query: { metric: h.metric, days: h.days } }), days: h.days }; }
    catch (err) { h.data = null; body.innerHTML = uiError(err.message); return; }
  }
  ctHmDraw(body, h.data);
}

function ctHmDraw(body, d) {
  const h = ctnState.hm;
  if (h.chart) { h.chart.dispose(); h.chart = null; }
  if (!d.values.length) { body.innerHTML = uiNote('Chưa có số đo theo cluster cho khoảng này (cần ít nhất một lần đồng bộ vCenter có số đo).'); return; }
  const narrow = matchMedia('(max-width: 480px)').matches, { warn, bad } = d.thresholds, unit = d.unit;
  const when = (iso) => uiDateTime(iso, 'short');
  const lbl = (c) => `${c.name} · ${c.vcenter}`;
  const stats = d.clusters.map((c, i) => {
    const v = d.values.filter(x => x[0] === i).map(x => x[2]);
    return { c, avg: v.length ? v.reduce((a, b) => a + b, 0) / v.length : null, max: v.length ? Math.max(...v) : null, over: v.filter(x => x >= warn).length, n: v.length };
  });
  const rows = stats.map(x => `<tr><td>${esc(x.c.name)}<span class="muted-sub">${esc(x.c.vcenter)}</span></td><td class="num">${ctN(x.avg, 2)}${x.avg === null ? '' : unit}</td>
      <td class="num">${ctN(x.max, 2)}${x.max === null ? '' : unit}</td><td class="num">${uiNumber(x.over)} / ${uiNumber(x.n)}</td></tr>`).join('');
  const few = d.hours.length < 2;
  body.innerHTML = `${few ? uiNote('Cần ít nhất 2 lần đo để vẽ xu hướng.') : narrow ? '' : '<div class="chart-box" data-ct-hm-chart role="group" aria-label="Bản đồ nhiệt nghẽn theo cluster"></div>'}
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table"><thead><tr><th>Cluster</th>
      <th class="num">Trung bình</th><th class="num">Lớn nhất</th><th class="num" data-tip="Số điểm đo chạm ngưỡng theo dõi (${esc(uiNumber(warn))}${esc(unit)}) trên tổng số điểm.">Điểm vượt ngưỡng</th></tr></thead>
      <tbody>${rows}</tbody></table></div></details>`;
  const el = body.querySelector('[data-ct-hm-chart]');
  if (!el) return;
  el.style.height = `${Math.min(520, 110 + d.clusters.length * 30)}px`;
  const max = Math.max(bad * 1.5, ...d.values.map(x => x[2]));
  h.chart = uiEChart(el, (p) => ({
    grid: { left: 8, right: 16, top: 8, bottom: 56, containLabel: true },
    tooltip: { position: 'top' },
    tipText: (x) => `${lbl(d.clusters[x.value[1]])}\n${when(d.hours[x.value[0]])}\n${CT_HM[d.metric]}: ${uiNumber(x.value[2], 2)}${unit}`,
    xAxis: { type: 'category', data: d.hours.map(when), axisLabel: { color: p.muted, hideOverlap: true }, axisLine: { lineStyle: { color: p.axis } }, splitArea: { show: false } },
    yAxis: { type: 'category', data: d.clusters.map(lbl), inverse: true, axisLabel: { color: p.muted }, axisLine: { lineStyle: { color: p.axis } } },
    visualMap: { show: false, min: 0, max, dimension: 2, inRange: { color: p.seq } },
    series: [{ type: 'heatmap', cursor: 'pointer', itemStyle: { borderColor: p.bg, borderWidth: 1 },
      data: d.values.map(([i, j, v]) => ({ value: [j, i, v], ...(v >= warn ? { label: { show: true, formatter: '▲', color: p.text, textBorderColor: p.bg, textBorderWidth: 2 } } : {}) })) }],
  }), (e) => {
    if (!e.value) return;
    ctnState.q = d.clusters[e.value[1]].name;
    ctRender($('#contentionMount'));
  });
}

/* Select a VM / host row (key = kind|vcenter|name): mark it, keep the deep link, load the trend into the pane (phones: a sheet). */
async function ctSelect(key, open, focus) {
  ctnState.sel = key;
  uiListSelect('#ctList', 'ctOpen', key, focus);
  uiSelHash({ sel: key }, open);
  const box = $('#ctnDetail');
  if (!box) return;
  const [kind, vc, ...rest] = key.split('|'), name = rest.join('|'), days = ctnState.days;
  const r = (kind === 'vm' ? ctnState.data.vms : ctnState.data.hosts).find(x => x.vcenterKey === vc && x.name === name);
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
  const unit = (v, u, d = 1) => (v === null || v === undefined ? 'chưa đo' : `${uiNumber(v, d)} ${u}`);
  const dl = (t, v) => `<div class="sp-dl-item"><dt>${t}</dt><dd>${v}</dd></div>`;
  const now = !r ? '' : `<dl class="sp-dl ct-now">${kind === 'vm'
    ? `${dl('CPU ready', unit(r.readyPct, '%', 2))}${dl('Co-stop', unit(r.costopPct, '%', 2))}${dl('Độ trễ disk', unit(r.latencyMs, 'ms'))}
       ${dl('Balloon', unit(r.balloonMB, 'MB', 0))}${dl('Swap', unit(r.swappedMB, 'MB', 0))}${dl('vCPU', uiNumber(r.vcpu))}`
    : `${dl('Độ trễ disk', unit(r.latencyMs, 'ms'))}${dl('Balloon', unit(r.balloonMB, 'MB', 0))}`}</dl>`;
  const pick = (n) => (n < 2 ? '' : `<div class="form-grid-aligned"><label class="field"><span>Khoảng</span><select data-nodirty data-ct-days>
      ${[7, 30].map(d => `<option value="${d}"${d === days ? ' selected' : ''}>${d} ngày</option>`).join('')}</select></label></div>`);
  const body = (h, n) => `${uiSheetBar('data-ct-back')}
    ${uiDetailHead(`${kind === 'vm' ? 'VM' : 'Host'} ${esc(name)}`, `${esc(r ? r.cluster || '—' : '—')} · ${esc(vc)}${kind === 'vm' && r ? ` · ${uiVmIp(r.ip)}` : ''}`,
      r ? `${CT_LV(r.level)}${ctWhy(r) ? ` <span class="muted-sub">${ctWhy(r)}</span>` : ''}` : '')}
    ${uiDetailActions(`<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref(kind, name, vc))}">Mở thẻ ${kind === 'vm' ? 'VM' : 'host'}</a>`)}
    ${now}${pick(n)}${h}`;
  box.innerHTML = body(uiLoading(), 0);
  let h;
  try { h = await api.contention.history({ query: { kind, name, vc, days } }); }
  catch (err) { if (ctnState.sel === key) box.innerHTML = body(uiError(err.message), 0); return; }
  if (ctnState.sel !== key || ctnState.days !== days) return;      // another row / range was picked meanwhile
  const keys = Object.keys(h);
  const n = keys.length ? h[keys[0]].length : 0;
  box.innerHTML = body(n < 2 ? uiNote(`Chưa đủ số đo để vẽ xu hướng: mới có ${n} lần đọc, cần ít nhất 2. Biểu đồ hiện sau lần đồng bộ vCenter kế tiếp.`)
    : '<div class="infra-chart"><canvas id="ctChart" aria-label="Xu hướng nghẽn tài nguyên"></canvas></div>', n);
  refreshIcons();
  if (n < 2) return;
  if (ctnState.chart) { ctnState.chart.destroy(); ctnState.chart = null; }
  const pal = chartPalette();
  const label = { readyPct: 'CPU ready (%)', costopPct: 'Co-stop (%)', latencyMs: 'Độ trễ disk (ms)', balloonMB: 'Balloon (MB)' };
  ctnState.chart = uiChart($('#ctChart'), {
    type: 'line',
    data: { labels: h[keys[0]].map(p => uiDateTime(p[0], 'short')),
      datasets: keys.map((k, i) => ({ label: label[k] || k, data: h[k].map(p => p[1]), borderColor: chartSeriesColor(i), backgroundColor: chartSeriesColor(i),
        pointRadius: 0, tension: 0.2, yAxisID: k === 'latencyMs' || k === 'balloonMB' ? 'y1' : 'y' })) },
    options: { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
      scales: { y: { beginAtZero: true, position: 'left', ticks: { color: pal.axis }, grid: { color: pal.grid } },
                y1: { beginAtZero: true, position: 'right', ticks: { color: pal.axis }, grid: { display: false } },
                x: { ticks: { color: pal.axis, maxTicksLimit: 8 }, grid: { display: false } } },
      plugins: { legend: { labels: { color: pal.text } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${uiNumber(c.parsed.y, 2)}` } } } },
  });
}

function ctBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-ct-q]')) return;
    ctnState.q = e.target.value.trim();
    clearTimeout(ctBind.t);
    ctBind.t = setTimeout(() => { const pos = e.target.selectionStart; ctRender(mount); const el = mount.querySelector('[data-ct-q]'); el.focus(); el.setSelectionRange(pos, pos); }, 300);
  });
  mount.addEventListener('change', (e) => {
    if (e.target.closest('[data-ct-issues]')) { ctnState.issues = e.target.checked; ctRender(mount); return; }
    const m = e.target.closest('[data-ct-hm-metric]'), n = e.target.closest('[data-ct-hm-days]');
    if (!m && !n) return;
    if (m) ctnState.hm.metric = m.value; else ctnState.hm.days = Number(n.value);
    ctHmLoad(mount);
    mount.querySelectorAll('[data-ct-hm-metric]').forEach(x => { x.value = ctnState.hm.metric; });
  });
  mount.addEventListener('change', (e) => {
    if (!e.target.closest('[data-ct-days]')) return;
    ctnState.days = Number(e.target.value);
    ctSelect(ctnState.sel, false);
  });
  mount.addEventListener('click', (e) => {
    const xl = e.target.closest('[data-ct-xlsx]');
    if (xl) { ctExport(xl); return; }
    if (e.target.closest('[data-ct-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const row = e.target.closest('[data-ct-open]');
    if (row && !e.target.closest('a')) ctSelect(row.dataset.ctOpen, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#ctList')) return;
    uiListKeys(e, 'ctOpen', ctnState.sel, (k) => ctSelect(k, false, true), () => uiFocusDetail('#ctnDetail'));
  });
}

/* Entity cards (VM / host): the latest figures. */
function enContentionHtml(r) {
  if (!r) return '';
  const vm = r.kind === 'vm';
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Nghẽn tài nguyên ${CT_LV(r.level)}</div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-nav-link="cap-contention">Nghẽn tài nguyên</button></div></div>
    ${enDl([...(vm ? [['CPU ready', `${ctN(r.readyPct, 2)}\u00a0%`], ['Co-stop', `${ctN(r.costopPct, 2)}\u00a0%`], ['Swap', `${ctN(r.swappedMB, 0)} MB`]] : []),
      ['Balloon', `${ctN(r.balloonMB, 0)} MB`], ['Độ trễ disk', `${ctN(r.latencyMs)} ms`]])}
    ${r.reasons.length ? `<p class="muted-sub">${esc(r.reasons.join('; '))}</p>` : ''}</section>`;
}
