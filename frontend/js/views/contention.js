/* =========================================================
   Capacity → Nghẽn tài nguyên (ICO v2 G9c): CPU ready / co-stop, balloon, swap, disk latency read with QueryPerf
   (realtime, 15 minutes averaged at each sync). Data: /api/contention (contention/service.report — same as Inbox).
   Separate from the overcommit % of the Capacity tab (allocation vs threshold).
   ========================================================= */
const ctnState = { q: '', data: null, chart: null, hm: { metric: 'readyP95', days: 7, data: null, chart: null } };
const CT_HM = { readyP95: 'CPU ready p95 (%)', costopP95: 'Co-stop p95 (%)', contendedPct: 'VM nghẽn CPU ready (%)' };
const CT_LV = (lv) => uiLevelPill(lv === 'ok' ? 'ok' : lv);
const ctN = (v, d = 1) => (v === null || v === undefined ? '—' : uiNumber(v, d));

async function renderContentionView() {
  const mount = $('#contentionMount');
  if (!mount) return;
  ctBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('q')) ctnState.q = p.get('q');
  mount.innerHTML = uiLoading();
  try {
    ctnState.data = await apiShared('/contention', 60000);
    ctRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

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
  if (top && top.readyPct >= t.ready[0]) points.push(`CPU ready cao nhất ${ctN(top.readyPct)}% ở ${top.name} (${top.ip || 'không có IP'}), cluster ${top.cluster || '—'}.`);
  if (hotCl[0]) points.push(`Cluster ${hotCl[0].cluster}: ${fmtInt(hotCl[0].hot)} / ${fmtInt(hotCl[0].vms)} VM nghẽn (${ctN(hotCl[0].sharePct)}%).`);
  return uiVerdict(lv, meta, parts.length ? `${parts.join(', ')}.` : 'Có balloon, swap hoặc độ trễ disk vượt ngưỡng — xem bảng bên dưới.', points, 'Kết luận nghẽn tài nguyên');
}

function ctRender(mount) {
  const d = ctnState.data, s = d.summary, t = d.thresholds;
  const vms = d.vms.filter(ctMatch);
  const vmRows = vms.slice(0, 200).map(r => `<tr class="infra-row" tabindex="0" data-ct-open="vm|${esc(r.vcenterKey)}|${esc(r.name)}" data-ct-ip="${esc(r.ip || '')}">
      <td>${CT_LV(r.level)}</td><td>${uiEntityLink('vm', r.name, r.vcenterKey)} ${uiVmIp(r.ip)}
        <span class="muted-sub">${esc(r.cluster || '—')} · ${uiNumber(r.vcpu)} vCPU</span></td>
      <td class="num">${ctN(r.readyPct, 2)}</td><td class="num">${ctN(r.costopPct, 2)}</td><td class="num">${ctN(r.balloonMB, 0)}</td>
      <td class="num">${ctN(r.swappedMB, 0)}</td><td class="num">${ctN(r.latencyMs)}</td><td class="wrap">${esc(r.reasons.join('; '))}</td></tr>`).join('');
  const hostRows = d.hosts.filter(ctMatch).map(r => `<tr class="infra-row" tabindex="0" data-ct-open="host|${esc(r.vcenterKey)}|${esc(r.name)}">
      <td>${CT_LV(r.level)}</td><td>${uiEntityLink('host', r.name, r.vcenterKey)}<span class="muted-sub">${esc(r.cluster || '—')}</span></td>
      <td class="num">${ctN(r.latencyMs)}</td><td class="num">${ctN(r.balloonMB, 0)}</td><td class="wrap">${esc(r.reasons.join('; '))}</td></tr>`).join('');
  const clRows = d.clusters.filter(c => !ctnState.q || c.cluster.toLowerCase().includes(ctnState.q.toLowerCase())).map(c => `<tr>
      <td>${CT_LV(c.level)}</td><td>${uiEntityLink('cluster', c.cluster, c.vcenterKey)}<span class="muted-sub">${esc(c.vcenterKey)}</span></td>
      <td class="num">${uiNumber(c.hot)} / ${uiNumber(c.vms)}</td><td class="num">${uiNumber(c.sharePct, 1)}%</td><td class="num">${uiNumber(c.readyAvg, 2)}%</td></tr>`).join('');
  mount.innerHTML = `${ctVerdict(d)}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Nghẽn tài nguyên</div>
      <p class="panel-sub">Đọc từ vCenter mỗi lần đồng bộ (trung bình 15 phút gần nhất, chỉ đọc). Ngưỡng: CPU ready ≥ ${uiNumber(t.ready[0])}% theo dõi, ≥ ${uiNumber(t.ready[1])}% cảnh báo;
        co-stop ≥ ${uiNumber(t.costop[0])}%; độ trễ disk ≥ ${uiNumber(t.latency[0])} / ${uiNumber(t.latency[1])} ms; balloon / swap kéo dài ≥ ${uiNumber(t.sustained)} lần đồng bộ;
        cluster có ≥ ${uiNumber(t.clusterSharePct)}% VM nghẽn là cảnh báo. Khác % ngưỡng overcommit ở tab Capacity (cấp phát).</p></div></div>
      ${uiKpiStrip([{ label: 'VM nghẽn', value: uiNumber(s.hotVms), sub: `${uiNumber(s.badVms)} mức cảnh báo · ${uiNumber(s.vms)} VM đã đo` },
        { label: 'Host nghẽn', value: uiNumber(s.hotHosts), sub: `${uiNumber(s.hosts)} host đã đo` },
        { label: 'Cluster cảnh báo', value: uiNumber(d.clusters.filter(c => c.level !== 'ok').length), sub: `${uiNumber(d.clusters.length)} cluster` },
        { label: 'Đo lúc', value: s.capturedAt ? uiDateTime(s.capturedAt, 'short') : '—' }])}
      <div class="form-grid-aligned"><label class="field"><span>Tìm</span><input type="search" data-ct-q value="${esc(ctnState.q)}" maxlength="120" placeholder="VM, IP, host, cluster"></label></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo cluster</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>Cluster</th><th class="num">VM nghẽn</th><th class="num">Tỷ lệ</th><th class="num">CPU ready TB</th></tr></thead>
        <tbody>${clRows || uiEmptyRow(5, 'Chưa có số đo.')}</tbody></table></div></section>
    ${ctHmShell()}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">VM (nghẽn nhiều nhất trước)</div>
      <p class="panel-sub">Bấm một dòng để xem xu hướng 7 / 30 ngày.</p>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>VM</th><th class="num" data-tip="Phần trăm thời gian VM sẵn sàng chạy nhưng phải chờ CPU vật lý của host.">Ready %</th>
        <th class="num" data-tip="Phần trăm thời gian VM nhiều vCPU phải dừng một số vCPU để chờ các vCPU còn lại được xếp lịch.">Co-stop %</th>
        <th class="num" data-tip="RAM driver balloon trong VM đang trả lại cho host khi host thiếu RAM.">Balloon MB</th>
        <th class="num" data-tip="RAM của VM bị host đẩy ra đĩa: chậm hơn balloon nhiều lần.">Swap MB</th>
        <th class="num" data-tip="Thời gian trung bình một lệnh đọc / ghi đĩa chờ được xử lý.">Độ trễ ms</th><th>Lý do</th></tr></thead>
        <tbody>${vmRows || uiEmptyRow(8, 'Không có VM khớp.')}</tbody></table></div>
      ${vms.length > 200 ? `<p class="muted-sub">Hiện 200 / ${uiNumber(vms.length)} VM — lọc thêm để xem phần còn lại.</p>` : ''}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Host</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>Host</th><th class="num">Độ trễ ms</th><th class="num">Balloon MB</th><th>Lý do</th></tr></thead>
        <tbody>${hostRows || uiEmptyRow(5, 'Không có host khớp.')}</tbody></table></div></section>`;
  refreshIcons();
  ctHmLoad(mount);
}

/* Heatmap cluster × time from /api/contention/heatmap (metrics kind "cluster", written at each sync). */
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
    try { h.data = { ...await apiRequest(`/contention/heatmap?${new URLSearchParams({ metric: h.metric, days: h.days })}`), days: h.days }; }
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
  body.innerHTML = `${few ? uiNote('Cần ít nhất 2 lần đo để vẽ xu hướng.') : narrow ? '' : '<div class="ct-hm" data-ct-hm-chart role="group" aria-label="Bản đồ nhiệt nghẽn theo cluster"></div>'}
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table"><thead><tr><th>Cluster</th>
      <th class="num">Trung bình</th><th class="num">Lớn nhất</th><th class="num" data-tip="Số điểm đo chạm ngưỡng theo dõi (${esc(uiNumber(warn))}${esc(unit)}) trên tổng số điểm.">Điểm vượt ngưỡng</th></tr></thead>
      <tbody>${rows}</tbody></table></div></details>`;
  const el = body.querySelector('[data-ct-hm-chart]');
  if (!el) return;
  el.style.height = `${Math.min(520, 110 + d.clusters.length * 30)}px`;
  const max = Math.max(bad * 1.5, ...d.values.map(x => x[2]));
  const bg = getComputedStyle(document.documentElement).getPropertyValue('--bg-elevated').trim();
  h.chart = uiEChart(el, (p) => ({
    grid: { left: 8, right: 16, top: 8, bottom: 56, containLabel: true },
    tooltip: { position: 'top' },
    tipText: (x) => `${lbl(d.clusters[x.value[1]])}\n${when(d.hours[x.value[0]])}\n${CT_HM[d.metric]}: ${uiNumber(x.value[2], 2)}${unit}`,
    xAxis: { type: 'category', data: d.hours.map(when), axisLabel: { color: p.muted, hideOverlap: true }, axisLine: { lineStyle: { color: p.axis } }, splitArea: { show: false } },
    yAxis: { type: 'category', data: d.clusters.map(lbl), inverse: true, axisLabel: { color: p.muted }, axisLine: { lineStyle: { color: p.axis } } },
    visualMap: { show: false, min: 0, max, dimension: 2, inRange: { color: p.seq } },
    series: [{ type: 'heatmap', cursor: 'pointer', itemStyle: { borderColor: bg, borderWidth: 1 },
      data: d.values.map(([i, j, v]) => ({ value: [j, i, v], ...(v >= warn ? { label: { show: true, formatter: '▲', color: p.text, textBorderColor: bg, textBorderWidth: 2 } } : {}) })) }],
  }), (e) => {
    if (!e.value) return;
    ctnState.q = d.clusters[e.value[1]].name;
    ctRender($('#contentionMount'));
  });
}

async function ctOpen(kind, vc, name, days = 7, ip = '') {
  const body = (h) => `<div class="form-grid-aligned"><label class="field"><span>Khoảng</span><select data-ct-days="${esc(kind)}|${esc(vc)}|${esc(name)}">
      ${[7, 30].map(n => `<option value="${n}"${n === days ? ' selected' : ''}>${n} ngày</option>`).join('')}</select></label></div>${h}`;
  uiPanelDialog(`${kind === 'vm' ? 'VM' : 'Host'} ${esc(name)}${kind === 'vm' ? ` ${uiVmIp(ip)}` : ''}`, body(uiLoading()), '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
  let h;
  try { h = await apiRequest(`/contention/history?${new URLSearchParams({ kind, name, vc, days })}`); }
  catch (err) { $('#spDialogBody .sp-dialog-body').innerHTML = uiError(err.message); return; }
  const keys = Object.keys(h);
  const n = keys.length ? h[keys[0]].length : 0;
  $('#spDialogBody .sp-dialog-body').innerHTML = body(n < 2 ? uiNote(`Chưa đủ số đo để vẽ xu hướng: mới có ${n} lần đọc, cần ít nhất 2. Biểu đồ hiện sau lần đồng bộ vCenter kế tiếp.`)
    : '<div class="infra-chart"><canvas id="ctChart" aria-label="Xu hướng nghẽn tài nguyên"></canvas></div>');
  $('#spDialogBody').onchange = (e) => {
    const sel = e.target.closest('[data-ct-days]');
    if (sel) { const [k, v, nm] = sel.dataset.ctDays.split('|'); ctOpen(k, v, nm, Number(sel.value), ip); }
  };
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
    const m = e.target.closest('[data-ct-hm-metric]'), n = e.target.closest('[data-ct-hm-days]');
    if (!m && !n) return;
    if (m) ctnState.hm.metric = m.value; else ctnState.hm.days = Number(n.value);
    ctHmLoad(mount);
    mount.querySelectorAll('[data-ct-hm-metric]').forEach(x => { x.value = ctnState.hm.metric; });
  });
  const open = (e) => {
    if (e.target.closest('a')) return;
    const row = e.target.closest('[data-ct-open]');
    if (row) { const [k, vc, ...name] = row.dataset.ctOpen.split('|'); ctOpen(k, vc, name.join('|'), 7, row.dataset.ctIp || ''); }
  };
  mount.addEventListener('click', open);
  mount.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(e); });
}

/* Entity cards (VM / host): the latest figures. */
function enContentionHtml(r) {
  if (!r) return '';
  const vm = r.kind === 'vm';
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Nghẽn tài nguyên ${CT_LV(r.level)}</div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-nav-link="cap-contention">Nghẽn tài nguyên</button></div></div>
    ${enDl([...(vm ? [['CPU ready', `${ctN(r.readyPct, 2)}%`], ['Co-stop', `${ctN(r.costopPct, 2)}%`], ['Swap', `${ctN(r.swappedMB, 0)} MB`]] : []),
      ['Balloon', `${ctN(r.balloonMB, 0)} MB`], ['Độ trễ disk', `${ctN(r.latencyMs)} ms`]])}
    ${r.reasons.length ? `<p class="muted-sub">${esc(r.reasons.join('; '))}</p>` : ''}</section>`;
}
