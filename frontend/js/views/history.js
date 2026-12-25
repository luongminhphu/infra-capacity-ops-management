/* =========================================================
   Snapshot history panel — CPU/RAM change over time per vCenter or
   cluster, with a 3 / 6 / 12-month look-back selector, first-vs-now
   delta summary and (Technical view) the list of VMs added / removed in
   the window. Data comes from api.dashboard.resourceHistory and
   api.dashboard.vmChanges; the same backend functions feed the PDF
   reports so the numbers always agree.

   One panel template is mounted into any container (#execHistoryMount,
   #techHistoryMount) so both perspectives share the exact same logic.
   ========================================================= */

const HISTORY_MONTH_OPTIONS = [3, 6, 12];
/* Days the snapshots really cover. */
const historyDays = (data) => Math.round((Date.parse(data.overall.summary.lastDate) - Date.parse(data.overall.summary.firstDate)) / 864e5) + 1;
const HISTORY_MIN_DAYS = 7;      // fewer days of snapshots: no trend is claimed
// Series colours come from the --chart-s1…8 tokens (chartPalette().series).

const historyState = {
  months: 12,
  group: 'cluster', // one cluster = one project team; vCenter grouping is the secondary view
  loaded: false,
};

(function restoreHistoryPrefs() {
  historyApplyPrefs();
  historyState.loaded = true;
})();

/* Also called after sign-in, once the server copy of the preferences is in (app.js). */
function historyApplyPrefs() {
  if (typeof scopeApplyPrefs === 'function') scopeApplyPrefs();      // saved vCenter scope, before app.js builds the list
  const m = uiPref('historyMonths');
  if (HISTORY_MONTH_OPTIONS.includes(m)) historyState.months = m;
  const g = uiPref('historyGroup');
  if (g === 'vcenter' || g === 'cluster') historyState.group = g;
}

function historyVcenterParam() {
  if (typeof currentVcenterFilter === 'undefined') return 'all';
  return currentVcenterFilter === 'import' ? 'import' : (currentVcenterFilter || 'all');
}

const DELTA_FLAT = 0.05;   // |change| below this reads as zero (shared by fmtDeltaPts + deltaTone)

function fmtDeltaPts(v, unit = ' điểm') {
  if (v === null || v === undefined || !isFinite(v)) return '—';
  if (Math.abs(v) < DELTA_FLAT) return `0${unit}`;   // zero is neutral: no sign
  return `${v > 0 ? '+' : '−'}${fmtNum(Math.abs(v), 1)}${unit}`;
}

function fmtDeltaInt(v) {
  if (v === null || v === undefined || !isFinite(v)) return '—';
  if (v === 0) return '0';
  return `${v > 0 ? '+' : '−'}${fmtInt(Math.abs(v))}`;
}

function deltaTone(v, invert = false) {
  if (v === null || v === undefined || !isFinite(v) || Math.abs(v) < DELTA_FLAT) return 'flat';
  const up = v > 0;
  return (up !== invert) ? 'up' : 'down';
}

function fmtShortDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (isNaN(d.getTime())) return iso;
  return uiDateTime(d, 'date');
}

function historyPanelTemplate(mountId, opts) {
  const monthsBtns = uiViews('data-history-months', historyState.months, HISTORY_MONTH_OPTIONS.map(m => [m, `${m} tháng`]), 'Khoảng thời gian');
  const groupBtns = uiViews('data-history-group', historyState.group, [['cluster', 'Theo cluster'], ['vcenter', 'Theo vCenter']], 'Nhóm theo');
  return `
    <div id="${mountId}Verdict"></div>
    <section class="panel history-panel" id="${mountId}Panel">
      <div class="panel-head">
        <div>
          <div class="panel-title" role="heading" aria-level="2">Biến động tài nguyên CPU/RAM theo thời gian</div>
          <p class="panel-sub" id="${mountId}Sub">So sánh mức sử dụng so với ngưỡng overcommit giữa các snapshot đã lưu — chọn khoảng thời gian và cách nhóm.</p>
        </div>
        <div class="history-controls">
          ${monthsBtns}
          ${groupBtns}
        </div>
      </div>
      <div class="history-body" id="${mountId}Body">
      <div class="history-kpis" id="${mountId}Kpis"></div>
      <div class="table-scroll">
        <table class="data-table history-table" id="${mountId}Table">
          <thead><tr>
            <th>${historyState.group === 'cluster' ? 'Cluster' : 'vCenter'}</th>
            <th>CPU % đầu kỳ → nay</th><th>Δ CPU</th>
            <th>RAM % đầu kỳ → nay</th><th>Δ RAM</th>
            <th>Đỉnh CPU / RAM</th>
            <th>Host</th><th>VM</th>
          </tr></thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="chart-grid history-chart-grid">
        <article class="card chart-card">
          <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">CPU — % ngưỡng overcommit</div><p class="panel-sub">Mỗi đường là một ${historyState.group === 'cluster' ? 'cluster (nhóm dự án)' : 'vCenter'}; đường đứt là tổng của phạm vi đang xem.</p></div></div>
          <div class="chart-wrap"><canvas id="${mountId}ChartCpu"></canvas></div>
        </article>
        <article class="card chart-card">
          <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">RAM — % ngưỡng overcommit</div><p class="panel-sub">Mỗi đường là một ${historyState.group === 'cluster' ? 'cluster (nhóm dự án)' : 'vCenter'}; đường đứt là tổng của phạm vi đang xem.</p></div></div>
          <div class="chart-wrap"><canvas id="${mountId}ChartRam"></canvas></div>
        </article>
      </div>
      <div class="history-insights insight-note" id="${mountId}Insights"></div>
      </div>
      ${opts.showVmChanges ? `
      <div class="history-vm-changes" id="${mountId}VmChanges"></div>` : ''}
    </section>`;
}

/* The page's one conclusion (technical view): the cluster nearest its threshold today, what moved over the period. */
function renderHistoryVerdict(mountId, data) {
  const box = document.getElementById(`${mountId}Verdict`);
  const rows = data.groups.map(g => g.summary).filter(s => s.points);
  if (!box || !rows.length) return;
  const peak = (s) => Math.max(s.last.cpuPct || 0, s.last.ramPct || 0);
  const top = rows.slice().sort((a, b) => peak(b) - peak(a))[0];
  const what = (top.last.ramPct || 0) >= (top.last.cpuPct || 0) ? 'RAM' : 'CPU';
  const d = data.overall.summary.delta || {};
  // today's "lose one host" failures lead: a calm trend must not read as all clear
  const inScope = new Set(getFilteredHosts().map(h => clusterKey(h.vcenterKey, h.cluster)));
  const lost = evaluateHaHeadroom().filter(h => h.eligible && !h.survives && inScope.has(clusterKey(h.vcenterKey, h.cluster)));
  const days = fmtInt(historyDays(data));
  const highest = `Cao nhất: ${top.label} ${what} ${fmtPct(peak(top))} ngưỡng.`;
  const n1 = lost.length ? `${fmtInt(lost.length)} cluster không chịu được mất 1 host (${lost.slice(0, 2).map(h => capLabel(h.label, h.vcenterKey)).join(', ')}${lost.length > 2 ? ', …' : ''})` : '';
  const short = data.pointCount < HISTORY_MIN_DAYS;
  const usable = new Date(Date.parse(data.overall.summary.firstDate) + (HISTORY_MIN_DAYS - 1) * 864e5);
  const wait = `Xu hướng cần ${HISTORY_MIN_DAYS} ngày dữ liệu, mới có ${fmtInt(data.pointCount)}: xem được từ ${uiDateTime(usable, 'date')}.`;
  const level = lost.length ? 'crit' : cpuRamStatus(top.last.cpuPct, top.last.ramPct).cls;
  if (short) {      // no trend is claimed: today's thing to do leads, the date the trend starts follows
    box.innerHTML = n1 ? uiVerdict(level, 'Mức hôm nay', `Hôm nay ${n1}.`, [highest, wait], 'Kết luận xu hướng capacity')
      : uiVerdictBand('na', uiPill('na', 'Chưa đủ dữ liệu'), esc(wait), uiVerdictPoints([highest]), 'Kết luận xu hướng capacity');
  } else {
    // the change over the period leads; today's "lose one host" failure is the thing to do about it
    box.innerHTML = uiVerdict(level, `${days} ngày dữ liệu · mức hôm nay`, `${days} ngày: CPU ${fmtDeltaPts(d.cpuPct)}, RAM ${fmtDeltaPts(d.ramPct)}, VM ${fmtDeltaInt(d.vmCount)}${n1 ? `; hôm nay ${n1}` : ''}.`,
      [highest, ...(data.insights || []).map(t => String(t).replace(/<\/?b>/g, ''))], 'Kết luận xu hướng capacity');
  }
  capInboxLine(box, ['capacity', 'headroom'], (n) => `${fmtInt(n)} việc theo cluster`);
  capNoBreak(box);
}

function historyEmpty(mountId, message, failed) {
  const kpis = document.getElementById(`${mountId}Kpis`);
  if (kpis) kpis.innerHTML = `<div class="history-empty">${failed ? uiError(message) : uiEmpty(message)}</div>`;
  ['Cpu', 'Ram'].forEach(k => destroyChart(`${mountId}${k}`));
  // One line instead of empty charts, an empty table and an empty insight strip (critique 28/11/2026).
  document.querySelectorAll(`#${mountId}Panel .history-chart-grid, #${mountId}Panel .history-insights, #${mountId}Panel .table-scroll, #${mountId}Panel .history-vm-changes`)
    .forEach(el => el.classList.add('hidden'));
}

function renderHistoryKpis(mountId, data, vmChanges) {
  const box = document.getElementById(`${mountId}Kpis`);
  if (!box) return;
  const s = data.overall.summary;
  const d = s.delta || {};
  const card = (label, value, sub, tone) => `
    <article class="card history-kpi ${tone || ''}">
      <div class="history-kpi-label">${esc(label)}</div>
      <div class="history-kpi-value">${value}</div>
      <div class="history-kpi-sub">${sub}</div>
    </article>`;
  const cpuTone = deltaTone(d.cpuPct);
  const ramTone = deltaTone(d.ramPct);
  const vmTone = deltaTone(d.vmCount);
  const hostTone = deltaTone(d.hostCount);
  const range = `${fmtShortDate(s.firstDate)} → ${fmtShortDate(s.lastDate)} · ${s.points} snapshot`;
  const vmSub = vmChanges && vmChanges.available
    ? `<span class="delta ${deltaTone(vmChanges.addedTotals.count)}">${fmtDeltaInt(vmChanges.addedTotals.count)} thêm mới</span> · <span class="delta ${deltaTone(-vmChanges.removedTotals.count)}">${fmtDeltaInt(-vmChanges.removedTotals.count)} loại bỏ</span>`
    : `${fmtInt(s.first.vmCount)} → ${fmtInt(s.last.vmCount)} VM`;
  box.innerHTML = [
    card('CPU % ngưỡng overcommit', `${fmtNum(s.first.cpuPct, 1)}\u00a0% → <strong>${fmtNum(s.last.cpuPct, 1)}\u00a0%</strong>`,
      `<span class="delta ${cpuTone}">${fmtDeltaPts(d.cpuPct)}</span> · ${fmtDeltaInt(d.usedVcpu)} vCPU đang dùng`, cpuTone),
    card('RAM % ngưỡng overcommit', `${fmtNum(s.first.ramPct, 1)}\u00a0% → <strong>${fmtNum(s.last.ramPct, 1)}\u00a0%</strong>`,
      `<span class="delta ${ramTone}">${fmtDeltaPts(d.ramPct)}</span> · ${fmtDeltaInt(d.usedRamGB)} GB đang dùng`, ramTone),
    card('Số VM', `${fmtInt(s.first.vmCount)} → <strong>${fmtInt(s.last.vmCount)}</strong>`,
      `<span class="delta ${vmTone}">${fmtDeltaInt(d.vmCount)}</span> · ${vmSub}`, vmTone),
    card('Số host / năng lực vật lý', `${fmtInt(s.first.hostCount)} → <strong>${fmtInt(s.last.hostCount)}</strong>`,
      `<span class="delta ${hostTone}">${fmtDeltaInt(d.hostCount)} host</span> · ${fmtDeltaInt(d.totalRamGB)} GB RAM vật lý`, hostTone),
  ].join('') + `<div class="history-range muted">${esc(range)}</div>`;
}

function renderHistoryCharts(mountId, data) {
  const colors = chartPalette();
  const dates = data.overall.series.map(p => p.date);
  const byDate = (series, field) => {
    const map = new Map(series.map(p => [p.date, p[field]]));
    return dates.map(dd => (map.has(dd) ? map.get(dd) : null));
  };
  ['Cpu', 'Ram'].forEach((k, idx) => {
    const field = idx === 0 ? 'cpuPct' : 'ramPct';
    const key = `${mountId}${k}`;
    destroyChart(key);
    const canvasId = `${mountId}Chart${k}`;
    if (typeof toggleChartEmptyState === 'function') toggleChartEmptyState(canvasId, true, '');
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const datasets = data.groups.map((g, i) => ({
      label: g.label,
      data: byDate(g.series, field),
      borderColor: chartSeriesColor(i, colors),
      backgroundColor: chartAlpha(chartSeriesColor(i, colors), 0.13),
      borderWidth: i < colors.series.length ? 2 : 1.25,   // groups after the 3rd: grey and thinner (MASTER §8), told apart by dash
      borderDash: i < colors.series.length ? [] : [[8, 3], [2, 3], [10, 3, 2, 3]][i % 3],
      pointRadius: dates.length > 40 ? 0 : 2.5, pointHoverRadius: 4,
      tension: 0.25, spanGaps: true, fill: false,
    }));
    if (data.groups.length !== 1) {
      datasets.push({
        label: data.overall.label || 'Toàn bộ', data: data.overall.series.map(p => p[field]),
        borderColor: colors.text, borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0,
        tension: 0.25, spanGaps: true, fill: false,
      });
    }
    const maxVal = Math.max(100, ...datasets.flatMap(ds => ds.data.filter(v => v !== null)));
    appState.charts[key] = uiChart(canvas, {
      type: 'line',
      data: { labels: dates, datasets },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { labels: { color: colors.text, boxWidth: 12, usePointStyle: true } },
          tooltip: {
            callbacks: {
              title: items => items.length ? fmtShortDate(items[0].label) : '',
              label: item => `${item.dataset.label}: ${item.parsed.y === null ? '—' : fmtPct(item.parsed.y)}`,
            },
          },
          annotationThreshold: { value: 100, color: colors.crit, label: 'Ngưỡng 100\u00a0%' },
        },
        scales: {
          x: {
            ticks: { color: colors.muted, maxTicksLimit: 8, maxRotation: 0, callback: (v, i) => fmtShortDate(dates[i]).slice(0, 5) },
            grid: { color: colors.divider },
          },
          y: {
            min: 0, suggestedMax: Math.min(120, Math.ceil(maxVal / 10) * 10 + 5),
            ticks: { color: colors.muted, callback: v => `${v}\u00a0%` }, grid: { color: colors.divider },
          },
        },
      },
      plugins: [uiThresholdPlugin],
    });
  });
}


function renderHistoryTable(mountId, data) {
  const tbody = document.querySelector(`#${mountId}Table tbody`);
  if (!tbody) return;
  const rows = data.groups.map(g => g.summary).filter(s => s.points);
  if (data.groups.length !== 1) rows.push({ ...data.overall.summary, label: data.overall.label || 'Toàn bộ', isTotal: true });
  tbody.innerHTML = rows.map(s => {
    const d = s.delta || {};
    return `<tr class="${s.isTotal ? 'history-total-row' : ''}">
      <td><strong>${esc(s.label)}</strong></td>
      <td>${fmtNum(s.first.cpuPct, 1)}\u00a0% → <strong>${fmtNum(s.last.cpuPct, 1)}\u00a0%</strong></td>
      <td><span class="delta ${deltaTone(d.cpuPct)}">${fmtDeltaPts(d.cpuPct)}</span></td>
      <td>${fmtNum(s.first.ramPct, 1)}\u00a0% → <strong>${fmtNum(s.last.ramPct, 1)}\u00a0%</strong></td>
      <td><span class="delta ${deltaTone(d.ramPct)}">${fmtDeltaPts(d.ramPct)}</span></td>
      <td>${fmtNum(s.peakCpuPct, 0)}\u00a0% / ${fmtNum(s.peakRamPct, 0)}\u00a0%</td>
      <td>${fmtInt(s.first.hostCount)} → ${fmtInt(s.last.hostCount)} <span class="delta ${deltaTone(d.hostCount)}">(${fmtDeltaInt(d.hostCount)})</span></td>
      <td>${fmtInt(s.first.vmCount)} → ${fmtInt(s.last.vmCount)} <span class="delta ${deltaTone(d.vmCount)}">(${fmtDeltaInt(d.vmCount)})</span></td>
    </tr>`;
  }).join('') || `<tr><td colspan="8" class="muted">Chưa có dữ liệu.</td></tr>`;
}

function renderHistoryVmChanges(mountId, changes, days) {
  const box = document.getElementById(`${mountId}VmChanges`);
  if (!box) return;
  if (!changes || !changes.available) {
    box.innerHTML = `<div class="empty-state">Chưa đủ snapshot trong khoảng thời gian này để so sánh danh sách VM (cần ít nhất 2 lần đồng bộ).</div>`;
    return;
  }
  const hVm = (name, vc) => uiEntityLink('vm', name, vc === 'import' ? '' : vc);   // rows of an imported snapshot have no vCenter
  const powerPill = (r) => uiTag(UI_POWER_LABEL[r.powerState] || r.powerState || '—');
  const aiBar = `<div class="sim-actions hidden" data-ai-gate="vm_changes"><button class="btn btn-secondary btn-sm" type="button" data-ai-act="vm-changes" data-ai-mount="${esc(mountId)}">AI tóm tắt biến động</button></div>
    <div id="${esc(mountId)}AiChanges" class="ai-out" aria-live="polite"></div>`;
  const vmRow = (r, dateField, dateLabel, gone) => `<tr>
      <td>${gone ? esc(r.vm) : hVm(r.vm, r.vcenterKey)}</td><td class="mono">${esc(r.ipAddress || '—')}</td><td>${esc(r.vcenterLabel)}</td><td>${uiEntityLink('cluster', r.cluster, r.vcenterKey, false)}</td>
      <td>${esc(r.host || '—')}</td><td>${powerPill(r)}</td>
      <td>${fmtInt(r.vcpu)}</td><td>${fmtNum(r.ramGB, 0)}</td><td title="${esc(dateLabel)}">${fmtShortDate(r[dateField])}</td>
    </tr>`;
  // Rows arrive sorted by cluster; insert one header row per cluster (project team).
  const groupedRows = (rows, rowFn, colspan) => {
    const out = [];
    let cur = Symbol('none');
    rows.forEach(r => {
      if (r.cluster !== cur) {
        cur = r.cluster;
        const n = rows.filter(x => x.cluster === cur).length;
        out.push(`<tr class="group-row"><td colspan="${colspan}"><strong>Cluster ${esc(cur || '—')}</strong> · ${n} VM</td></tr>`);
      }
      out.push(rowFn(r));
    });
    return out.join('');
  };
  const card = (title, sub, count, tone, headers, bodyHtml) => (!count ? '' : `
    <article class="card history-vm-card${tone === 'resized' ? ' resized' : ''}">
      <div class="panel-head">
        <div><div class="panel-title" role="heading" aria-level="2">${esc(title)} ${uiTag(`${count} VM`)}</div><p class="panel-sub">${esc(sub)}</p></div>
      </div>
      <div class="table-scroll history-vm-scroll">
        <table class="data-table">
          <thead><tr>${headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead>
          <tbody>${bodyHtml}</tbody>
        </table>
      </div>
    </article>`);
  const vmTable = (title, sub, rows, dateField, dateLabel, tone) => card(title, sub, rows.length, tone,
    ['VM', 'IP', 'vCenter', 'Cluster', 'Host', 'Trạng thái', 'vCPU', 'RAM (GB)', dateLabel],
    rows.length ? groupedRows(rows, r => vmRow(r, dateField, dateLabel, tone === 'removed'), 9) : '');

  const a = changes.addedTotals, r = changes.removedTotals;
  const mv = changes.movedTotals || { count: 0, cluster: 0, host: 0, vcpu: 0, ramGB: 0 };
  const rs = changes.resizedTotals || { count: 0, deltaVcpu: 0, deltaRamGB: 0, up: 0, down: 0 };
  const rn = changes.renamedTotals || { vms: 0, clusters: 0, hosts: 0 };
  const excluded = changes.excludedFalsePositives || 0;
  const net = (v) => `<span class="delta ${deltaTone(v)}">${fmtDeltaInt(v)}</span>`;
  const signed = (v, unit) => { const n = Number(v) || 0; return `<span class="delta ${deltaTone(n)}">${fmtDeltaInt(n)}${unit ? ` ${unit}` : ''}</span>`; };
  const clusterCell = (b) => `<strong>${esc(b.cluster)}</strong>${b.renamedFrom ? `<div class="muted-sub">trước: ${esc(b.renamedFrom)}</div>` : ''}`;
  const summaryRows = (changes.clusterSummary || []).map(b => `<tr>
      <td>${clusterCell(b)}</td><td>${esc(b.vcenterLabel)}</td><td>${fmtInt(b.baselineVmCount)} → ${fmtInt(b.currentVmCount)}</td><td>${net(b.netVm)}</td>
      <td><span class="delta ${deltaTone(b.added)}">${fmtDeltaInt(b.added)}</span> <span class="muted">(${fmtInt(b.addedVcpu)} vCPU · ${fmtInt(b.addedRamGB)} GB)</span></td>
      <td><span class="delta ${deltaTone(-b.removed)}">${fmtDeltaInt(-b.removed)}</span> <span class="muted">(${fmtInt(b.removedVcpu)} vCPU · ${fmtInt(b.removedRamGB)} GB)</span></td>
      <td class="muted">${fmtInt(b.movedIn)} / ${fmtInt(b.movedOut)}</td>
      <td class="muted">${fmtInt(b.renamed)}</td>
      <td>${fmtInt(b.resized)} <span class="muted">(${signed(b.resizedVcpuDelta, 'vCPU')} · ${signed(b.resizedRamDelta, 'GB')})</span></td></tr>`).join('');
  const hostRows = (changes.hostSummary || []).map(b => `<tr>
      <td>${b.host && b.host !== '—' ? uiEntityLink('host', b.host, b.vcenterKey === 'import' ? '' : b.vcenterKey) : '<strong>—</strong>'}</td><td>${esc(b.cluster)}</td><td>${fmtInt(b.baselineVmCount)} → ${fmtInt(b.currentVmCount)}</td><td>${net(b.netVm)}</td>
      <td><span class="delta ${deltaTone(b.added)}">${fmtDeltaInt(b.added)}</span> <span class="muted">(${fmtInt(b.addedVcpu)} vCPU · ${fmtInt(b.addedRamGB)} GB)</span></td>
      <td><span class="delta ${deltaTone(-b.removed)}">${fmtDeltaInt(-b.removed)}</span> <span class="muted">(${fmtInt(b.removedVcpu)} vCPU · ${fmtInt(b.removedRamGB)} GB)</span></td>
      <td class="muted">${fmtInt(b.movedIn)} / ${fmtInt(b.movedOut)}</td></tr>`).join('');

  const identityNote = changes.identity === 'uuid'
    ? 'Định danh VM theo instanceUuid của vCenter (ổn định khi rename/migrate).'
    : 'Chưa có instanceUuid trong snapshot — định danh theo tên VM; VM đổi tên được nhận diện theo cluster + IP + vCPU + RAM.';
  const excludedParts = [];
  if (mv.count) excludedParts.push(`${fmtInt(mv.count)} VM di chuyển (${fmtInt(mv.cluster)} giữa cluster · ${fmtInt(mv.host)} giữa host)`);
  if (rn.vms) excludedParts.push(`${fmtInt(rn.vms)} VM đổi tên`);
  if (rn.clusters || rn.hosts) excludedParts.push(`${fmtInt(rn.clusters)} cluster / ${fmtInt(rn.hosts)} host đổi tên`);
  const excludedNote = excluded
    ? ` Đã loại <strong>${fmtInt(excluded)}</strong> trường hợp không làm thay đổi tài nguyên khỏi thêm mới/loại bỏ: ${excludedParts.join(', ')}.`
    : ' Không phát hiện trường hợp di chuyển/đổi tên nào cần loại trừ.';
  const resizedNote = rs.count
    ? ` ${fmtInt(rs.count)} VM đổi cấu hình vCPU/RAM (${fmtInt(rs.up)} tăng · ${fmtInt(rs.down)} giảm · tổng ${signed(rs.deltaVcpu, 'vCPU')} · ${signed(rs.deltaRamGB, 'GB RAM')}) được tách riêng.`
    : '';
  const renamedList = [...(changes.renamedClusters || []).map(x => `Cluster ${esc(x.from)} → ${esc(x.to)} (${esc(x.vcenterLabel)}; trùng ${fmtNum((x.overlap || 0) * 100, 0)}\u00a0% ${x.matchedBy === 'host' ? 'host' : 'VM'})`),
    ...(changes.renamedHosts || []).map(x => `Host ${esc(x.from)} → ${esc(x.to)} (${esc(x.vcenterLabel)}${x.cluster ? ` · ${esc(x.cluster)}` : ''}; trùng ${fmtNum((x.overlap || 0) * 100, 0)}\u00a0% VM)`)];
  const renamedBox = renamedList.length
    ? `<div class="history-vm-note muted"><strong>Đổi tên cluster/host trong kỳ</strong> — số liệu đầu kỳ đã gộp về tên hiện tại, không tính là loại bỏ/thêm mới: ${renamedList.join('; ')}.</div>`
    : '';

  const movedRow = (m) => `<tr>
      <td>${hVm(m.vm, m.vcenterKey)}</td><td class="mono">${esc(m.ipAddress || '—')}</td><td>${esc(m.vcenterLabel)}</td><td>${m.kind === 'cluster' ? 'Giữa cluster' : 'Giữa host (vMotion)'}</td>
      <td>${m.kind === 'cluster' ? `${esc(m.fromCluster)} → ${esc(m.toCluster)}` : esc(m.cluster || '—')}</td>
      <td>${esc(m.fromHost || '—')} → ${esc(m.toHost || '—')}</td><td>${powerPill(m)}</td><td>${fmtInt(m.vcpu)}</td><td>${fmtNum(m.ramGB, 0)}</td>
    </tr>`;
  const renamedRow = (x) => `<tr>
      <td class="muted">${esc(x.fromName)}</td><td>${hVm(x.toName, x.vcenterKey)}</td><td class="mono">${esc(x.ipAddress || '—')}</td><td>${esc(x.vcenterLabel)}</td><td>${uiEntityLink('cluster', x.cluster, x.vcenterKey, false)}</td>
      <td>${esc(x.host || '—')}</td><td>${fmtInt(x.vcpu)}</td><td>${fmtNum(x.ramGB, 0)}</td>
      <td class="muted">${x.matchedBy === 'uuid' ? 'cùng instanceUuid' : `cùng cluster + IP${x.ipAddress ? ` (${esc(x.ipAddress)})` : ''} + vCPU + RAM`}</td>
    </tr>`;
  const resizedRow = (x) => `<tr>
      <td>${hVm(x.vm, x.vcenterKey)}</td><td class="mono">${esc(x.ipAddress || '—')}</td><td>${esc(x.vcenterLabel)}</td><td>${uiEntityLink('cluster', x.cluster, x.vcenterKey, false)}</td><td>${esc(x.host || '—')}</td><td>${powerPill(x)}</td>
      <td>${fmtInt(x.vcpuBefore)} → ${fmtInt(x.vcpuAfter)} ${signed(x.deltaVcpu)}</td>
      <td>${fmtNum(x.ramBefore, 0)} → ${fmtNum(x.ramAfter, 0)} ${signed(x.deltaRamGB)}</td>
    </tr>`;
  const moved = changes.moved || [], renamedVms = changes.renamedVms || [], resized = changes.resized || [];

  if (![changes.added, changes.removed, moved, renamedVms, resized].some(x => (x || []).length)) {
    box.innerHTML = `${uiNote(`Không có VM thêm, bớt, chuyển, đổi tên hay đổi cấu hình trong ${days && days < changes.months * 28 ? `${fmtInt(days)} ngày có dữ liệu` : `${changes.months} tháng gần nhất`}.`)}${renamedBox}`;
    return;
  }
  box.innerHTML = `
    <div class="history-vm-summary">
      Trong ${days && days < changes.months * 28 ? `${fmtInt(days)} ngày có dữ liệu` : `${changes.months} tháng gần nhất`}: <span class="delta ${deltaTone(a.count)}">${fmtDeltaInt(a.count)} VM thêm mới</span> (${fmtInt(a.vcpu)} vCPU · ${fmtInt(a.ramGB)} GB RAM) và
      <span class="delta ${deltaTone(-r.count)}">${fmtDeltaInt(-r.count)} VM loại bỏ</span> (${fmtInt(r.vcpu)} vCPU · ${fmtInt(r.ramGB)} GB RAM), đối chiếu định danh VM trên toàn vCenter.${excludedNote}${resizedNote}
      <span class="muted">${esc(identityNote)} Cùng danh sách này được đưa vào Phụ lục C của Báo cáo Kỹ thuật.</span>
    </div>
    ${aiBar}
    ${renamedBox}
    <div class="table-scroll">
      <table class="data-table history-table">
        <thead><tr><th>Cluster</th><th>vCenter</th><th>VM đầu kỳ → nay</th><th>Chênh lệch</th><th>Thêm mới</th><th>Loại bỏ</th><th>Chuyển vào / ra</th><th>Đổi tên VM</th><th>Đổi cấu hình</th></tr></thead>
        <tbody>${summaryRows || '<tr><td colspan="9" class="muted">Không có cluster nào trong phạm vi.</td></tr>'}</tbody>
      </table>
    </div>
    ${hostRows ? `<div class="table-scroll" style="margin-top:var(--space-3)">
      <table class="data-table history-table">
        <thead><tr><th>Host (phạm vi đã chọn)</th><th>Cluster</th><th>VM đầu kỳ → nay</th><th>Chênh lệch</th><th>Thêm mới</th><th>Loại bỏ</th><th>Chuyển vào / ra</th></tr></thead>
        <tbody>${hostRows}</tbody>
      </table>
    </div>` : ''}
    <div class="history-vm-grid">
      ${vmTable('VM thêm mới', 'Định danh VM có trong snapshot mới nhất nhưng chưa có ở bất kỳ cluster/host nào của vCenter tại đầu kỳ.', changes.added, 'firstSeen', 'Xuất hiện từ', 'added')}
      ${vmTable('VM đã loại bỏ', 'Định danh VM có ở snapshot đầu kỳ nhưng không còn ở bất kỳ cluster/host nào của vCenter hiện nay.', changes.removed, 'lastSeen', 'Thấy lần cuối', 'removed')}
    </div>
    <div class="history-vm-grid">
      ${card('VM di chuyển', `Không tính là thêm mới / loại bỏ. vMotion giữa host hoặc migrate giữa cluster (${fmtInt(mv.vcpu)} vCPU · ${fmtInt(mv.ramGB)} GB RAM); di chuyển giữa host chỉ liệt kê khi lọc theo host.`, moved.length, 'moved',
        ['VM', 'IP', 'vCenter', 'Loại', 'Cluster (từ → đến)', 'Host (từ → đến)', 'Trạng thái', 'vCPU', 'RAM (GB)'], moved.length ? groupedRows(moved, movedRow, 9) : '')}
      ${card('VM đổi tên', 'Không tính là thêm mới / loại bỏ. Cùng một VM nhưng tên khác giữa đầu kỳ và nay.', renamedVms.length, 'renamed',
        ['Tên cũ', 'Tên mới', 'IP', 'vCenter', 'Cluster', 'Host', 'vCPU', 'RAM (GB)', 'Căn cứ'], renamedVms.length ? groupedRows(renamedVms, renamedRow, 9) : '')}
    </div>
    ${card('VM đổi cấu hình vCPU/RAM', `Tách riêng vì có làm thay đổi tài nguyên đã cấp: ${fmtInt(rs.up)} tăng · ${fmtInt(rs.down)} giảm · tổng ${fmtDeltaInt(rs.deltaVcpu)} vCPU · ${fmtDeltaInt(rs.deltaRamGB)} GB RAM.`, resized.length, 'resized',
      ['VM', 'IP', 'vCenter', 'Cluster', 'Host', 'Trạng thái', 'vCPU (đầu kỳ → nay)', 'RAM GB (đầu kỳ → nay)'], resized.length ? groupedRows(resized, resizedRow, 8) : '')}`;
}

function bindHistoryControls(mountId, opts) {
  const panel = document.getElementById(`${mountId}Panel`);
  if (!panel || panel.dataset.bound) return;
  panel.dataset.bound = '1';
  panel.addEventListener('click', async (e) => {
    const mBtn = e.target.closest('[data-history-months]');
    const gBtn = e.target.closest('[data-history-group]');
    if (!mBtn && !gBtn) return;
    if (mBtn) historyState.months = parseInt(mBtn.dataset.historyMonths, 10);
    if (gBtn) historyState.group = gBtn.dataset.historyGroup;
    uiSetPref('historyMonths', historyState.months);
    uiSetPref('historyGroup', historyState.group);
    // Re-render every mounted panel so Executive and Technical stay in sync.
    await Promise.all(Object.keys(historyMounts).map(id => renderHistoryPanel(id, historyMounts[id])));
  });
}

const historyMounts = {};

// Technical Dashboard follows the page's cluster filter so the history panel
// shows the same project-team scope as the tables above it. Executive View has
// no cluster filter and always shows every cluster in the vCenter scope.
function historyClustersParam(opts) {
  if (!opts || !opts.followClusterFilter) return null;
  const c = appState && appState.filters ? appState.filters.cluster : 'all';
  return c && c !== 'all' ? [c] : null;
}

// Host filter only narrows the VM added/removed lists (CPU/RAM series are per cluster).
function historyHostsParam(opts) {
  if (!opts || !opts.followClusterFilter) return null;
  const hst = appState && appState.filters ? appState.filters.host : 'all';
  return hst && hst !== 'all' ? [hst] : null;
}

/* preload (optional, used once, not kept in historyMounts): { history, vmChanges } already fetched
   for the current historyState by an aggregate endpoint (Executive: /dashboard/executive), or
   { error } when that request failed. Month / group buttons re-render without it and fetch. */
async function renderHistoryPanel(mountId, opts = {}, preload = null) {
  const mount = document.getElementById(mountId);
  if (!mount) return;
  historyMounts[mountId] = opts;
  ['Cpu', 'Ram'].forEach(k => destroyChart(`${mountId}${k}`));
  mount.innerHTML = historyPanelTemplate(mountId, opts);
  bindHistoryControls(mountId, opts);

  let data = null, changes = null;
  const clusters = historyClustersParam(opts);
  const hosts = historyHostsParam(opts);
  if (preload && preload.error !== undefined) {
    historyEmpty(mountId, `Không tải được lịch sử snapshot: ${preload.error}`, true);
    return;
  }
  if (preload) {
    data = preload.history;
    changes = preload.vmChanges;
  } else {
    try {
      const vcenter = historyVcenterParam();
      const jobs = [api.dashboard.resourceHistory({ query: { vcenter: vcenter || 'all', months: historyState.months || 12, group: historyState.group || 'cluster', clusters: Array.isArray(clusters) ? clusters.join(',') : undefined } })];
      jobs.push(api.dashboard.vmChanges({ query: { vcenter: vcenter || 'all', months: historyState.months || 12, clusters: Array.isArray(clusters) ? clusters.join(',') : undefined, hosts: Array.isArray(hosts) ? hosts.join(',') : undefined } }));
      [data, changes] = await Promise.all(jobs);
    } catch (err) {
      historyEmpty(mountId, `Không tải được lịch sử snapshot: ${err.message || err}`, true);
      return;
    }
  }
  const sub = document.getElementById(`${mountId}Sub`);
  if (sub) {
    const scope = (clusters ? ` · Cluster: ${clusters.join(', ')}` : '') + (hosts ? ` · Host (chỉ áp dụng cho VM thêm/bỏ): ${hosts.join(', ')}` : '');
    sub.textContent = `${data.pointCount} ngày có snapshot trong ${historyState.months} tháng đã chọn${scope} · % tính theo ngưỡng overcommit hiện tại (CPU ${uiNumber(appState.policy.cpuOvercommitMax, 2)}x, RAM ${uiNumber(appState.policy.ramOvercommitMax, 2)}x).`;
  }
  if (data.pointCount < HISTORY_MIN_DAYS) {      // a longer look-back would show the same few days
    mount.querySelector('[data-history-months]')?.closest('.hm-views').classList.add('hidden');      // hidden until a longer look-back shows something else
  }
  if (!data.available) {
    historyEmpty(mountId, data.pointCount === 1
      ? 'Chưa đủ lịch sử để vẽ xu hướng: mới có 1 ngày snapshot. Cần snapshot của ít nhất 2 ngày khác nhau; polling tự động mỗi ngày một lần nên xu hướng đầu tiên xuất hiện sau ngày đồng bộ kế tiếp.'
      : 'Chưa có snapshot nào trong khoảng này. Hãy đồng bộ vCenter hoặc chờ polling tự động; cần ít nhất 2 ngày có snapshot thì xu hướng mới xuất hiện.');
    // Two syncs on the same day: the VM list can compare them, but only show it when something changed.
    const ch = changes && changes.available ? changes : null;
    const changed = ch && ['added', 'removed', 'moved', 'renamed', 'resized'].some(k => (ch[k] || []).length);
    if (opts.showVmChanges && changed) {
      renderHistoryVmChanges(mountId, changes, 1);
      const box = document.getElementById(`${mountId}VmChanges`);
      if (box) box.classList.remove('hidden');
    }
    return;
  }
  renderHistoryKpis(mountId, data, changes);
  renderHistoryCharts(mountId, data);
  if (opts.showVmChanges) renderHistoryVerdict(mountId, data);
  const ins = document.getElementById(`${mountId}Insights`);
  if (ins && !opts.showVmChanges) {      // the technical view says these in its verdict
    // Backend-generated sentences (trusted HTML: only <b> tags around numbers/labels, labels escaped server-side).
    // Backend sentences carry only <b>…</b> around numbers / labels: escape everything, then restore that tag (FE-40).
    ins.innerHTML = (data.insights || []).map(t => `<div>${esc(t).replace(/&lt;(\/?)b&gt;/g, '<$1b>')}</div>`).join('');
    ins.classList.toggle('hidden', !(data.insights || []).length);
  } else if (ins) ins.classList.add('hidden');
  renderHistoryTable(mountId, data);
  const delta = data.overall.summary.delta || {};
  if (['cpuPct', 'ramPct', 'vmCount', 'hostCount'].every(k => Math.abs(delta[k] || 0) < DELTA_FLAT)
    && data.groups.every(g => Math.abs((g.summary.delta || {}).cpuPct || 0) < DELTA_FLAT && Math.abs((g.summary.delta || {}).ramPct || 0) < DELTA_FLAT)) {
    const body = document.getElementById(`${mountId}Body`);
    const fold = Object.assign(document.createElement('details'), { className: 'chart-table' });
    fold.innerHTML = `<summary>Không đổi trong kỳ: 4 chỉ số, ${fmtInt(data.groups.length)} ${historyState.group === 'cluster' ? 'cluster' : 'vCenter'}, 2 biểu đồ</summary>`;
    body.replaceWith(fold);
    fold.append(body);
  }
  if (opts.showVmChanges) { renderHistoryVmChanges(mountId, changes, historyDays(data)); if (typeof aiGate === 'function') aiGate(document.getElementById(`${mountId}VmChanges`)); }
}
