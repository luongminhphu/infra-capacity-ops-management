/* =========================================================
   views/capacity.js — Dashboard kỹ thuật, Compliance, Inventory (host / VM) và các nút xuất của chúng.
   Reads the capacity model in core.js (buildCapacityModel, buildClusterRows, buildHostRows,
   buildComplianceFindings, …); the maths stays in core.js so it keeps matching capacity.py.
   ========================================================= */

/* =========================================================
   Render: Dashboard view (KPIs, charts, cluster table)
   ========================================================= */

function barCellHtml(pct, extraLabel) {
  // Bullet with 80 / 100 % notches (MASTER.md §7); the row's pill carries the status, not the bar color.
  return `<div class="mini-bar-cell">${uiBullet(pct)}<span class="num">${fmtPct(pct)}${extraLabel ? ' · ' + esc(extraLabel) : ''}</span></div>`;
}

function renderCapacityKpis() {
  const hosts = getFilteredHosts();
  const vms = getFilteredVms();
  const model = buildCapacityModel(hosts, vms);
  // CPU%/RAM% đã tính theo overcommit ratio / ngưỡng overcommit (xem buildCapacityModel) nên dùng ngưỡng cố định 80%/100%.
  const cpuStatus = getStatusForPct(model.cpuPct, 80, 100);
  const ramStatus = getStatusForPct(model.ramPct, 80, 100);
  const dsStatus = getStatusForPct(model.storagePct, appState.policy.dsWarn, appState.policy.dsHigh);

  const cards = [
    {
      label: 'CPU so với ngưỡng overcommit', value: `${isFinite(model.cpuPct) ? fmtNum(model.cpuPct, 0) : 'NA'} <span class="mono kpi-unit">%</span>`,
      sub: `Đã cấp ${fmtInt(model.usedVcpu)} vCPU trên ${fmtInt(model.totalLogicalCores)} pCPU logic (${fmtInt(model.totalCores)} core vật lý × HT${fmtNum(model.htFactor,0)}) · Overcommit ${fmtX(model.cpuOvercommit)}`,
      pct: model.cpuPct, status: cpuStatus,
      tip: `pCPU logic = core vật lý × hệ số Hyperthreading (HT${fmtNum(model.htFactor, 0)}). Overcommit = vCPU đã cấp ÷ pCPU logic. Thanh đo % của ngưỡng ${fmtX(appState.policy.cpuOvercommitMax)}: vạch mảnh 80 % bắt đầu THEO DÕI, vạch đậm 100 % là ngưỡng.`
    },
    {
      label: 'RAM so với ngưỡng overcommit', value: `${isFinite(model.ramPct) ? fmtNum(model.ramPct, 0) : 'NA'} <span class="mono kpi-unit">%</span>`,
      sub: `Đã cấp ${fmtNum(model.usedRamGB,0)} trên ${fmtNum(model.totalRamGB,0)} GB · còn ${fmtNum(model.freeRamGB,0)} GB · Overcommit ${fmtX(model.ramOvercommit)}`,
      pct: model.ramPct, status: ramStatus,
      tip: `Overcommit RAM = RAM đã cấp cho VM ÷ RAM vật lý của host. Thanh đo % của ngưỡng ${fmtX(appState.policy.ramOvercommitMax)} (1,0 = không cấp vượt RAM).`
    },
    appState.policy.includeStorage ? {
      label: 'Storage — Đã dùng / Cấp phát', value: `${fmtNum(model.usedStorageGB,0)} / ${fmtNum(model.provStorageGB,0)} <span class="mono kpi-unit">GB</span>`,
      sub: `Còn trống: ${fmtNum(model.freeStorageGB,0)} GB`,
      pct: model.storagePct, status: dsStatus,
      tip: `Đã dùng ÷ dung lượng đã cấp phát. THEO DÕI từ ${fmtNum(appState.policy.dsWarn, 0)}\u00a0%, CẢNH BÁO từ ${fmtNum(appState.policy.dsHigh, 0)}\u00a0%, VƯỢT NGƯỠNG khi quá 100 %.`
    } : {
      label: 'Storage — không đánh giá', value: 'Quản lý ở tầng SAN dùng chung',
      sub: 'Cấp phát thick làm % đã dùng không phản ánh dung lượng thực. Bật lại trong "Tiêu chí đánh giá".',
      pct: null, status: null, muted: true
    },
    {
      label: 'Host / VM', value: `${fmtInt(model.hostCount)} <span class="mono kpi-unit">host</span>`,
      sub: `${fmtInt(model.vmCount)} VM tổng · ${fmtInt(model.poweredOnCount)} bật / ${fmtInt(model.poweredOffCount)} tắt`,
      pct: null, status: null
    }
  ];

  const box = $('#capacityKpis');
  box.className = 'kpi-strip-wrap';
  const kpis = cards.map(c => ({ label: c.label, valueHtml: c.value, sub: c.sub, pct: c.pct, status: c.status, muted: c.muted, tip: c.tip }));
  const worst = combineStatus(cpuStatus, ramStatus, ...(appState.policy.includeStorage ? [dsStatus] : []));
  const sentence = worst.cls === 'ok' ? 'Capacity an toàn: CPU và RAM còn dưới 80 % ngưỡng overcommit.'
    : `Capacity ${worst.text.toLowerCase()}: CPU ${fmtNum(model.cpuPct, 0)}\u00a0%, RAM ${fmtNum(model.ramPct, 0)}\u00a0% của ngưỡng overcommit.`;
  box.innerHTML = uiVerdict(worst.cls, 'Overcommit CPU / RAM trong phạm vi', sentence, [], 'Kết luận capacity')   // host / VM counts: KPI strip
    + uiKpiStrip(kpis);
  // The sidebar "Capacity N" counts open inbox items (resource contention): they raise the verdict, and the line under it
  // repeats the badge's number, so the page never reads AN TOÀN next to a CẢNH BÁO badge.
  // Same numbers as the Nghẽn tab: api.contention.summary (VM + host over threshold, whole organisation). Optional: no data /
  // error -> no cell. One request per minute across re-renders; a newer render wins (gen).
  let hot = 'VM / host';      // names the counts once the contention report is in (either answer may come first)
  const nghen = () => `Overcommit ${worst.text.toLowerCase()}, nhưng toàn tổ chức có ${hot} đang nghẽn tài nguyên (CPU ready, co-stop, độ trễ disk).`;
  const gen = (box.dataset.gen = String(Number(box.dataset.gen || 0) + 1));
  apiShared(api.contention.summary, 60000).catch(err => ({ failed: ![403, 404].includes(err.status) })).then(d => {
    const strip = box.querySelector('.kpi-strip');
    if (d.failed && box.dataset.gen === gen && strip) {      // a missing tile would read as "no contention"
      strip.outerHTML = uiKpiStrip(kpis.concat({ label: 'Nghẽn tài nguyên', value: 'Chưa rõ', subHtml: `Chưa đọc được số đo · <a href="#/capacity/contention">mở trang Hiệu suất VM</a>` }));
      return;
    }
    if (d.failed === false) return;      // not for this account
    if (!d || !(d.vms || d.hosts) || box.dataset.gen !== gen || !strip) return;
    const s = d, lv = s.level;
    if (s.hotVms || s.hotHosts) {
      hot = [s.hotVms && `${fmtInt(s.hotVms)} VM`, s.hotHosts && `${fmtInt(s.hotHosts)} host`].filter(Boolean).join(' và ');
      const h = box.querySelector('.verdict[data-nghen] h2');
      if (h) h.textContent = nghen();
    }
    strip.outerHTML = uiKpiStrip(kpis.concat({
      label: 'Nghẽn tài nguyên', value: fmtInt(s.hotVms + s.hotHosts), sub: `${fmtInt(s.hotVms)} VM · ${fmtInt(s.hotHosts)} host · toàn tổ chức`,
      status: { cls: lv, text: String((UI_LEVELS[lv] || [])[1] || '') } }));
  });
  // Synchronous on purpose: homeVerdictInbox adds its line right after this callback, so the verdict is replaced first.
  if (typeof homeVerdictInbox === 'function') homeVerdictInbox(box, (items) => {
    const worse = items.filter(i => i.source === 'contention' && (UI_LEVEL_RANK[i.level] ?? 9) < (UI_LEVEL_RANK[worst.cls] ?? 9));
    if (!worse.length) return;
    const lv = uiWorst(...worse.map(i => i.level));
    box.querySelector('.verdict').outerHTML = uiVerdict(lv, `Nghẽn tài nguyên ${uiLevelWord(lv)} · overcommit ${worst.text.toLowerCase()}`,
      nghen(), [], 'Kết luận capacity');
    box.querySelector('.verdict').dataset.nghen = '';
    box.querySelector('.verdict-aside').insertAdjacentHTML('beforeend', '<p class="verdict-evidence"><a class="btn btn-ghost btn-sm" href="#/capacity/contention">Xem Hiệu suất VM<i data-lucide="arrow-right"></i></a></p>');
  });
}

function renderClusterTable() {
  const rows = buildClusterRows().filter(r => appState.filters.cluster === 'all' || r.name === appState.filters.cluster);
  const tbody = $('#clusterTable tbody');
  const showStorage = !!appState.policy.includeStorage;
  $$('#clusterTable th.col-storage').forEach(th => th.classList.toggle('hidden', !showStorage));
  $('#clusterTableSub').textContent = (showStorage ? 'Chi tiết capacity, usage và overcommit từng cluster; CPU / RAM / Storage theo % ngưỡng.'
    : 'Chi tiết capacity, usage và overcommit từng cluster; CPU / RAM theo % ngưỡng overcommit. Storage không đánh giá (SAN dùng chung).')
    + ' Vạch mảnh = 80 % (bắt đầu THEO DÕI), vạch đậm = 100 % (ngưỡng).';
  if (!rows.length) { tbody.innerHTML = `<tr><td colspan="11"><div class="empty-note">Chưa có dữ liệu cluster.</div></td></tr>`; return; }

  const ha = new Map(evaluateHaHeadroom().map(h => [clusterKey(h.vcenterKey, h.cluster), h]));
  const reclaim = clusterReclaim();
  const haOf = r => ha.get(clusterKey(r.vcenterKey, r.name));
  const reclaimOf = r => reclaim.get(clusterKey(r.vcenterKey, r.name));
  const sorted = applySort(rows, 'clusterTable', (r, key) => {
    switch (key) {
      case 'name': return r.label;
      case 'hosts': return r.hosts;
      case 'vms': return r.vms;
      case 'cpuPct': return r.model.cpuPct;
      case 'ramPct': return r.model.ramPct;
      case 'storagePct': return r.model.storagePct;
      case 'cpuOvercommit': return r.model.cpuOvercommit;
      case 'ramOvercommit': return r.model.ramOvercommit;
      case 'n1': { const h = haOf(r); if (!h || !h.eligible) return NaN; const v = Math.max(h.cpuPctAfter, h.ramPctAfter); return isFinite(v) ? v : 1e9; }   // no capacity left sorts as the worst
      case 'reclaim': { const x = reclaimOf(r); return x ? x.vcpu : 0; }
      case 'status': return SEVERITY_RANK(r.overall.cls);
      default: return 0;
    }
  });

  const showReclaimLink = navItemVisible('systems-reclaim');
  tbody.innerHTML = sorted.map(r => `
    <tr>
      <td><strong>${uiEntityLink('cluster', r.name, r.vcenterKey, false)}</strong>${r.label === r.name ? '' : `<span class="muted">${esc(r.label.slice(r.name.length))}</span>`}</td>
      <td data-label="Host">${r.hosts}</td>
      <td data-label="VM">${r.vms}</td>
      <td data-label="CPU %">${barCellHtml(r.model.cpuPct)}</td>
      <td data-label="RAM %">${barCellHtml(r.model.ramPct)}</td>
      ${showStorage ? `<td data-label="Storage %">${barCellHtml(r.model.storagePct)}</td>` : ''}
      <td class="mono" data-label="CPU overcommit">${fmtX(r.model.cpuOvercommit)}</td>
      <td class="mono" data-label="RAM overcommit">${fmtX(r.model.ramOvercommit)}</td>
      <td data-label="Mất 1 host (N+1)">${clusterN1Html(haOf(r))}</td>
      <td data-label="Thu hồi được">${clusterReclaimHtml(reclaimOf(r), showReclaimLink)}</td>
      <td data-label="Trạng thái"><span>${uiPill(r.overall.cls, r.overall.text)}${(h => h && h.eligible && !h.survives && uiWorst('crit', r.overall.cls) !== r.overall.cls ? '<span class="muted-sub">chưa tính mất 1 host</span>' : '')(haOf(r))}</span></td>
    </tr>
  `).join('');
}

// After losing one host: "CPU x % · RAM y %" + level pill (same bands as the cluster row); one host / no data -> tag.
function clusterN1Html(h) {
  if (!h || !h.eligible) return `<div class="cl-n1"><span>—</span>${uiTag('chưa đủ host')}</div>`;
  // no capacity left after the loss (Infinity) reads as "na" in getStatusForPct: it is the worst case
  const st = h.survives === false && !(isFinite(h.cpuPctAfter) && isFinite(h.ramPctAfter)) ? { cls: 'crit', text: 'VƯỢT NGƯỠNG' }
    : cpuRamStatus(h.cpuPctAfter, h.ramPctAfter);
  return `<div class="cl-n1"><span class="mono"><span class="nowrap">CPU ${fmtPct(h.cpuPctAfter)}</span> · <span class="nowrap">RAM ${fmtPct(h.ramPctAfter)}</span></span>${uiPill(st.cls, st.text)}</div>`;
}

function clusterReclaimHtml(x, link) {
  const text = x && [[x.vms, 'VM'], [x.vcpu, 'vCPU'], [Math.round(x.ramGB), 'GB']].filter(([n]) => n > 0).map(([n, u]) => `${fmtInt(n)} ${u}`).join(' · ');
  if (!text) return '—';
  const html = text.split(' · ').map(p => `<span class="nowrap">${esc(p)}</span>`).join(' · ');      // wraps between figures only
  return link ? `<button class="link-btn" type="button" data-nav-link="systems-reclaim">${html}</button>` : `<span>${html}</span>`;
}

function SEVERITY_RANK(cls) { return { crit:0, bad:1, warn:2, ok:3, na:4 }[cls] ?? 5; }

function renderDashboardCharts() {
  const colors = chartPalette();
  const hostRows = buildHostRows().sort((a,b) => Math.max(b.cpuPct||0,b.ramPct||0) - Math.max(a.cpuPct||0,a.ramPct||0)).slice(0, 10);
  const dsRows = buildDatastoreRows().slice(0, 10);

  ['hostUtil','datastore'].forEach(destroyChart);
  const showStorage = !!appState.policy.includeStorage;
  const dsCard = $('#datastoreChartCard');
  const dsGrid = $('#datastoreChartGrid');
  if (dsCard) dsCard.classList.toggle('hidden', !showStorage);
  if (dsGrid) dsGrid.classList.toggle('storage-off', !showStorage);
  const series = colors.series;
  // ≤ 480 px: the list below replaces the canvas (long host names do not fit a bar chart that narrow)
  const wrap = $('#chartHostUtil').parentElement;
  let list = wrap.parentElement.querySelector(':scope > .hu-list');     // not nextElementSibling: the chart's "Xem bảng" box sits right after wrap
  if (!list) { list = document.createElement('ul'); list.className = 'hu-list'; wrap.after(list); }
  list.innerHTML = hostRows.map(h => { const m = h.overall || {}; return `<li><span class="hu-name">${uiEntityLink('host', h.host, h.vcenterKey, false)}</span>
    <span class="num">CPU ${fmtPct(h.cpuPct)} · RAM ${fmtPct(h.ramPct)}</span>${uiPill(m.cls, m.text)}</li>`; }).join('');
  appState.charts.hostUtil = uiChart($('#chartHostUtil'), {
    type: 'bar',
    data: {
      labels: hostRows.map(h => h.host),
      datasets: [
        { label:'CPU % ngưỡng', data: hostRows.map(h => Number((h.cpuPct||0).toFixed(1))), backgroundColor: series[0], borderRadius: 3, barPercentage: .8 },
        { label:'RAM % ngưỡng', data: hostRows.map(h => Number((h.ramPct||0).toFixed(1))), backgroundColor: series[1], borderRadius: 3, barPercentage: .8 }
      ]
    },
    options: Object.assign(uiChartBase(colors, { indexAxis:'y',
      onClick: (_, els) => { const h = els.length && hostRows[els[0].index]; if (h) location.hash = uiEntityHref('host', h.host, h.vcenterKey); },
      onHover: (e, els) => { e.native.target.style.cursor = els.length ? 'pointer' : ''; },
      scales: { x: { beginAtZero:true, suggestedMax: 100, ticks:{color:colors.axis}, grid:{color:colors.grid} },
                // reserve room for full host names (they were clipped on the left)
                y: { ticks:{color:colors.text, autoSkip:false}, grid:{display:false}, afterFit: (sc) => { sc.width = Math.max(sc.width, 190); } } } }), {
      // the bars are % of the overcommit threshold: mark THEO DÕI (80 %) and the threshold itself (100 %), as the cluster bullets do
      plugins: { legend: { labels: { color: colors.text, boxWidth: 12, boxHeight: 12 } },
        annotationThreshold: { axis: 'x', lines: [{ value: 80, label: '80 %', color: colors.axis }, { value: 100, label: 'Ngưỡng', color: chartPalette().crit }] } } }),
    plugins: [uiThresholdPlugin]
  });

  // Powered on / off: a single labelled bar instead of a neon status-green donut (power state is not a status).
  const vms = getFilteredVms();
  const onCount = vms.filter(v => v.isPoweredOn).length;
  const offCount = vms.length - onCount;
  const onPct = vms.length ? onCount / vms.length * 100 : 0;
  $('#powerStateBox').innerHTML = vms.length ? `
    <div class="split-bar" role="img" aria-label="${esc(`${onCount} VM bật, ${offCount} VM tắt`)}"><i style="width:${onPct.toFixed(2)}%"></i></div>
    <dl class="split-legend"><div><dt><span class="sw s1"></span>Đang bật</dt><dd class="num">${fmtInt(onCount)} <small>${fmtNum(onPct, 0)}\u00a0%</small></dd></div>
      <div><dt><span class="sw s4"></span>Đang tắt</dt><dd class="num">${fmtInt(offCount)} <small>${fmtNum(100 - onPct, 0)}\u00a0%</small></dd></div></dl>
    <p class="sm-legend">${fmtInt(vms.length)} VM trong phạm vi. VM tắt không tính vào CPU / RAM.</p>` : uiEmpty('Chưa có VM trong phạm vi.');

  if (showStorage) appState.charts.datastore = uiChart($('#chartDatastore'), {
    type: 'bar',
    data: {
      labels: dsRows.map(d => d.name),
      datasets: [
        { label:'Provisioned GB', data: dsRows.map(d => Number(d.provGB.toFixed(1))), backgroundColor: colors.other, borderRadius: 3 },
        { label:'Used GB', data: dsRows.map(d => Number(d.usedGB.toFixed(1))), backgroundColor: colors.series[0], borderRadius: 3 }
      ]
    },
    options: { maintainAspectRatio:false, plugins:{legend:{labels:{color:colors.text}}}, scales:{ x:{ticks:{color:colors.muted},grid:{color:colors.divider}}, y:{beginAtZero:true,ticks:{color:colors.muted},grid:{color:colors.divider}} } }
  });

}
/* =========================================================
   Render: Compliance & Inventory views
   ========================================================= */

/* ---------- Compliance ---------- */
const FINDING_LABEL = Object.fromEntries(Object.keys(FINDING_ORDER).map(k => [k, UI_LEVELS[k][1]]));   // web uses the 4-level words; info is a neutral tag

/* Info rows are hidden unless asked for; the list and the KPI strip share this rule. */
function cpVisibleRows(all) {
  const askedInfo = appState.compliance.severity === 'info' || all.every(r => r.severity === 'info');   // filtering for them shows them
  return all.filter(r => cpState.showInfo || askedInfo || r.severity !== 'info');
}

function renderComplianceKpis() {
  const findings = buildComplianceFindings();
  const crit = findings.filter(f => f.severity === 'critical').length;
  const bad = findings.filter(f => findingLevel(f) === 'bad').length, warn = findings.filter(f => findingLevel(f) === 'warn').length;
  const info = findings.filter(f => f.severity === 'info').length;
  const byType = {};
  findings.forEach(f => byType[f.type] = (byType[f.type]||0) + 1);

  const reviewTypes = ['vm_idle', 'vm_off', 'vm_overprovision'];
  const review = reviewTypes.reduce((n, t) => n + (byType[t] || 0), 0);
  const isReviewInfo = f => reviewTypes.includes(f.type) && f.severity === 'info';
  const infoHidden = findings.filter(isReviewInfo).length - cpVisibleRows(findings).filter(isReviewInfo).length;   // list hides info rows by default

  const box = $('#complianceKpis');
  box.className = 'kpi-strip-wrap';
  const lv = crit ? 'crit' : bad ? 'bad' : warn ? 'warn' : 'ok';
  $('#complianceVerdict').innerHTML = uiVerdict(lv, `${fmtInt(findings.length)} phát hiện`, crit || bad || warn ? `${crit} phát hiện vượt ngưỡng, ${bad ? `${bad} cảnh báo, ` : ''}${warn} cần theo dõi.` : 'Không có phát hiện vượt ngưỡng hay cần theo dõi.', [], 'Kết luận phát hiện capacity');
  box.innerHTML = uiKpiStrip([
    { label: 'Tổng phát hiện', value: fmtInt(findings.length), sub: `Vượt ngưỡng ${crit} · ${bad ? `Cảnh báo ${bad} · ` : ''}Theo dõi ${warn} · Thông tin ${info}` },
    { label: 'Host CPU / RAM vượt ngưỡng', value: String((byType.host_cpu || 0) + (byType.host_ram || 0)), sub: 'Mức dùng của host vượt ngưỡng cấu hình' },
    { label: 'Cluster vượt ngưỡng overcommit', value: String((byType.overcommit_cpu || 0) + (byType.overcommit_ram || 0)), sub: 'vCPU:pCPU hoặc vRAM:pRAM vượt ngưỡng' },
    { label: 'VM cần rà soát', value: String(review), sub: infoHidden ? `${fmtInt(review - infoHidden)} hiển thị · ${fmtInt(infoHidden)} mức thông tin ẩn (bật ở danh sách)` : 'Idle lâu, tắt lâu hoặc cấp dư vCPU' },
  ]);
}

const cpState = { selected: '', deep: '', bound: false, rows: [], showInfo: false };
const cpPill = (f) => f.severity === 'info' ? uiTag(FINDING_LABEL.info) : uiLevelPill(findingLevel(f));

/* Findings as a list grouped by severity → detail pane / phone sheet (pages/danh-sach.md). Same rows / filters as before
   (getFilteredCompliance); the detail shows the recommendation and links to the host / VM card. A redraw (data, filters) never writes
   the hash or opens a sheet by itself: only a pick by the user (cpOpen(…, true)) or a deep link (cpState.deep) does. */
function renderComplianceTable() {
  const root = $('#viewCompliance'), list = $('#complianceList');
  if (!list) return;
  const keep = uiSheetKeep(root);
  const all = getFilteredCompliance();
  cpInfoToggle(all.filter(r => r.severity === 'info').length);
  const rows = cpVisibleRows(all).sort((a, b) => FINDING_ORDER[findingLevel(a)] - FINDING_ORDER[findingLevel(b)] || String(a.cluster).localeCompare(String(b.cluster)) || String(a.entity).localeCompare(String(b.entity)));
  $('#complianceRowCount').textContent = `${rows.length} phát hiện`;
  cpState.rows = rows;
  $('#btnExportComplianceXlsx').disabled = !rows.length;
  const deep = cpState.deep;
  cpState.deep = '';
  const groups = Object.keys(FINDING_ORDER).map(sev => {
    const g = rows.filter(r => findingLevel(r) === sev);
    if (!g.length) return '';
    return `<li class="hm-group" role="presentation"><span>${esc(FINDING_LABEL[sev])}</span><span>${g.length}</span></li>` + g.map(f => `
      <li class="hm-row" role="option" id="cp-${esc(f.code)}" data-cp="${esc(f.code)}" aria-selected="false">
        <span class="hm-lv lv-${UI_LEVELS[findingLevel(f)][0]}" aria-hidden="true"></span>
        <span class="hm-t">${esc(f.entity)}</span>
        <span class="hm-r"><b>${esc(FINDING_LABEL[findingLevel(f)])}</b></span>
        <span class="hm-m"><code>${esc(f.code)}</code> · ${esc(f.typeLabel)}${f.ip ? ' · IP ' + esc(f.ip) : ''} · ${esc(f.cluster || '—')}${f.vcenterKey ? ' · ' + esc(f.vcenterKey) : ''}</span></li>`).join('');
  }).join('');
  const total = groups ? 0 : buildComplianceFindings().length;
  list.innerHTML = groups || `<li role="presentation">${total ? uiNoMatch(total, 'data-cap-clear="finding"', 'phát hiện') : uiEmpty('Không có phát hiện nào.')}</li>`;
  // deep link: that finding even when the filters hide it (D7, its sheet stays); else keep the open one while listed, else the first on a wide screen
  cpState.selected = uiListSettle('#complianceList', 'cp', deep || cpState.selected, !deep, keep);
  cpOpen(cpState.selected, !!deep);
}

/* "Thông tin" findings are noise next to real ones: hidden until asked for (in memory only — uiPref keys are a server whitelist). */
function cpInfoToggle(n) {
  const split = $('#complianceSplit');
  let lb = $('#cpInfoToggle');
  if (!lb && split) {
    split.insertAdjacentHTML('beforebegin', '<label class="cp-info-toggle" id="cpInfoToggle"><input type="checkbox"> <span></span></label>');
    lb = $('#cpInfoToggle');
    lb.querySelector('input').addEventListener('change', (e) => { cpState.showInfo = e.target.checked; renderComplianceTable(); renderComplianceKpis(); });
  }
  if (!lb) return;
  lb.classList.toggle('hidden', !n);
  lb.querySelector('input').checked = cpState.showInfo;
  lb.querySelector('span').textContent = `Hiện cả mục thông tin (${n})`;
}

/* Does the page's own filter (search / severity / type / hidden info rows) exclude this finding? Else the shared cluster / host filter does: no "Xoá lọc" button. */
function cpPageOut(f) {
  const P = appState.compliance, q = P.search.trim().toLowerCase();
  return (P.severity !== 'all' && findingLevel(f) !== P.severity) || (P.type !== 'all' && f.type !== P.type)
    || (!!q && !(`${f.code} ${f.entity} ${f.cluster} ${f.typeLabel} ${f.ip || ''}`).toLowerCase().includes(q))
    || (f.severity === 'info' && !cpState.showInfo && P.severity !== 'info');
}

/* Show one finding in the pane (phones: the sheet). Looked up in all findings, so a deep link the filters hide still shows. */
function cpOpen(code, open, focus) {
  const f = code ? buildComplianceFindings().find(r => r.code === code) : null;
  cpState.selected = f ? code : '';
  if (!f) {
    const box = $('#complianceDetail');
    if (!box) return;
    uiListSelect('#complianceList', 'cp', '', focus);
    if (code) uiSetHashParams({ code: '' });      // a code that does not exist: drop it from the URL
    box.innerHTML = uiEmpty(code ? `Không có phát hiện mã ${code}.` : 'Chọn một phát hiện ở danh sách bên trái.');
    return;
  }
  const pane = uiPaneOpen({ detail: '#complianceDetail', list: '#complianceList', attr: 'cp', key: code, params: { code }, open, focus, back: 'data-cp-back' });
  if (!pane) return;
  const { box, out, bar } = pane;
  const isHost = /^host_/.test(f.type), isVm = /^vm_/.test(f.type);
  const link = (type, label, icon) => `<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref(type, f.entity, f.vcenterKey))}"><i data-lucide="${icon}"></i>${label}</a>`;
  const actions = isHost ? link('host', 'Mở thẻ host', 'server') + `<a class="btn btn-secondary btn-sm" href="#/incidents/prechange?t=${esc(encodeURIComponent(`host:${f.vcenterKey}:${f.entity}`))}">Kiểm tra trước thay đổi</a>`
    : isVm ? link('vm', 'Mở thẻ VM', 'monitor') : '';
  box.innerHTML = `${bar}${out ? uiOutOfList(cpPageOut(f) ? 'data-cp-clear' : '') : ''}
    ${uiDetailHead(esc(`${f.typeLabel}: ${f.entity}`), esc(['Mã ' + f.code, f.cluster || '—', f.vcenterKey].filter(Boolean).join(' · ')), cpPill(f))}
    ${uiDetailActions(actions)}
    ${uiDl([['IP', isVm ? `<span class="mono">${esc(f.ip || '—')}</span>` : ''], ['Cluster', esc(f.cluster || '—')], ['vCenter', esc(f.vcenterKey || '')]])}
    <div class="sp-h" role="heading" aria-level="4">Nên làm gì</div><p>${esc(f.recommendation)}</p>
    <div class="sp-h" role="heading" aria-level="4">Chỉ số</div><p class="mono">${esc(f.metric)}</p>
    <p class="muted-sub">Mã đối soát giống nhau trên web, PDF Vận hành và PDF Kỹ thuật — dùng để tra ngược từ báo cáo.</p>`;
  refreshIcons();
}

/* Excel of the findings exactly as listed (filters, hidden info rows, order). */
const CP_XLSX_COLS = [['code', 'Mã đối soát'], ['severity', 'Mức'], ['typeLabel', 'Loại kiểm tra'], ['entity', 'Đối tượng'], ['ip', 'IP'], ['cluster', 'Cluster'],
  ['vcenterKey', 'vCenter'], ['metric', 'Chỉ số'], ['recommendation', 'Nên làm gì']];
function cpExport(btn) {
  const sel = (id) => uiSelectText($(id), { skipEmpty: true });
  return uiExportList({ btn, filename: 'ICO_Phat_hien_compliance', title: 'Phát hiện tuân thủ', cols: CP_XLSX_COLS,
    rows: cpState.rows.map(f => ({ ...f, severity: FINDING_LABEL[findingLevel(f)] })),
    notes: [['Tìm', $('#complianceSearch').value.trim()], ['Mức độ', sel('#complianceSeverityFilter')], ['Loại kiểm tra', sel('#complianceTypeFilter')]] });
}

function cpBind() {
  const list = $('#complianceList');
  if (!list || cpState.bound) return;
  cpState.bound = true;
  $('#btnExportComplianceXlsx').onclick = (e) => cpExport(e.currentTarget);
  list.addEventListener('click', (e) => { const o = e.target.closest('[data-cp]'); if (o) cpOpen(o.dataset.cp, true); });
  list.addEventListener('keydown', (e) => uiListKeys(e, 'cp', cpState.selected, (c) => cpOpen(c, false, true), () => uiFocusDetail('#complianceDetail')));
  $('#complianceDetail').addEventListener('click', (e) => {
    if (e.target.closest('[data-cp-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (!e.target.closest('[data-cp-clear]')) return;      // the open finding stays; the page filters go
    const f = buildComplianceFindings().find(r => r.code === cpState.selected);
    Object.assign(appState.compliance, { search: '', severity: 'all', type: 'all' });
    $('#complianceSearch').value = ''; $('#complianceSeverityFilter').value = 'all'; $('#complianceTypeFilter').value = 'all';
    if (f && f.severity === 'info') cpState.showInfo = true;
    cpState.deep = cpState.selected;
    renderComplianceTable();
    renderComplianceKpis();
  });
}

function renderComplianceView() {
  cpBind();
  const code = uiHashParams().get('code') || '';      // ?code=<mã đối soát> (PDF tra ngược, link sâu)
  const deep = code && code !== cpState.selected ? code : '';      // deep only for a finding other than the open one (a redraw by the global filters is not a link)
  cpState.deep = deep;
  renderComplianceKpis();
  renderComplianceTable();
  if (deep) uiRevealSplit($('#viewCompliance'));
}

/* "Xoá bộ lọc" of an emptied list (data-cap-clear = finding | host | vm): that list's own filters and the top-bar cluster (it narrows the same rows). */
document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-cap-clear]');
  if (!btn) return;
  const reset = (...ids) => ids.forEach(id => { const el = $(id); if (el) el.value = el.tagName === 'SELECT' ? 'all' : ''; });
  if (btn.dataset.capClear === 'host') { appState.hostTableSearch = ''; reset('#hostSearch'); }
  else if (btn.dataset.capClear === 'vm') { Object.assign(appState, { vmTableSearch: '', vmClusterFilter: 'all', vmStatusFilter: 'all' }); reset('#vmSearch', '#vmClusterFilter', '#vmStatusFilter'); }
  else { Object.assign(appState.compliance, { search: '', severity: 'all', type: 'all' }); reset('#complianceSearch', '#complianceSeverityFilter', '#complianceTypeFilter'); }
  reset('#filterCluster');
  $('#filterCluster').dispatchEvent(new Event('change', { bubbles: true }));   // core.js resets the host and redraws every view
});

/* ---------- Inventory: Host table ---------- */
// Rows exactly as the Host table shows them (global filter + search + sort);
// shared by the renderer and the Excel export so "what you see is what you get".
function getHostTableRows() {
  const rows = buildHostRows().filter(h => {
    if (appState.filters.cluster !== 'all' && h.cluster !== appState.filters.cluster) return false;
    if (appState.filters.host !== 'all' && h.host !== appState.filters.host) return false;
    if (appState.hostTableSearch.trim()) {
      const q = appState.hostTableSearch.trim().toLowerCase();
      if (!(h.host + ' ' + h.cluster).toLowerCase().includes(q)) return false;
    }
    return true;
  });
  rows.sort((a, b) => uiLevelCmp(a.overall.cls, b.overall.cls) || Math.max(b.cpuPct, b.ramPct) - Math.max(a.cpuPct, a.ramPct));      // worst first until a header is clicked
  return applySort(rows, 'hostTable', (r, key) => r[key]);
}

/* Heaviest host under the page scope (the search box does not change the conclusion). */
function renderInventoryVerdict() {
  const box = $('#invVerdict');
  const rows = buildHostRows().filter(h => (appState.filters.cluster === 'all' || h.cluster === appState.filters.cluster)
    && (appState.filters.host === 'all' || h.host === appState.filters.host));
  if (!rows.length) { box.innerHTML = ''; return; }
  const peak = (h) => (h.ramPct >= h.cpuPct ? ['RAM', h.ramPct] : ['CPU', h.cpuPct]);
  rows.sort((a, b) => uiLevelCmp(a.overall.cls, b.overall.cls) || peak(b)[1] - peak(a)[1]);
  const worst = rows[0], lv = worst.overall.cls, meta = `${fmtInt(rows.length)} host`;
  const [what, pct] = peak(worst), more = rows.filter(h => h.overall.cls !== 'ok').length - 1;
  const text = lv === 'ok' ? `Mọi host đều trong ngưỡng CPU và RAM; cao nhất là ${worst.host} (${what} ${fmtNum(pct, 1)}\u00a0% ngưỡng).`
    : `${worst.host} ${what} ở ${fmtNum(pct, 1)}\u00a0% ngưỡng overcommit.${more ? ` Còn ${fmtInt(more)} host khác từ THEO DÕI trở lên.` : ''}`;
  box.innerHTML = uiVerdict(lv, meta, text, [], 'Kết luận host');
}

function renderHostTable() {
  const rows = getHostTableRows();
  const tbody = $('#hostTable tbody');
  $('#hostRowCount').textContent = `${fmtInt(rows.length)} host`;
  if (!rows.length) { tbody.innerHTML = uiNoMatchRow(7, appState.hosts.length, 'data-cap-clear="host"', 'host', 'Chưa có host nào.'); return; }

  tbody.innerHTML = rows.map(h => `
    <tr>
      <td><div>${uiEntityLink('host', h.host, h.vcenterKey)}<span class="muted-sub">${uiEntityLink('cluster', h.cluster, h.vcenterKey, false)}</span></div></td>
      <td data-label="Trạng thái">${uiPill(h.overall.cls, h.overall.text)}</td>
      <td data-label="RAM % ngưỡng">${barCellHtml(h.ramPct)}</td>
      <td data-label="CPU % ngưỡng">${barCellHtml(h.cpuPct)}</td>
      <td class="mono" data-label="Số VM">${h.vmCount}</td>
      <td class="mono" data-label="RAM dùng / GB">${fmtNum(h.ramUsedGB,0)} / ${fmtNum(h.ramGB,0)}</td>
      <td class="mono" data-label="vCPU / core">${fmtInt(h.vcpuUsed)} / ${fmtInt(h.cores)}</td>
    </tr>
  `).join('');
  uiPhoneRows($('#hostTable'), 8);
}

/* ---------- Inventory: VM table ---------- */
function getVmTableRows() {
  const rows = getFilteredVms().filter(v => {
    if (appState.vmClusterFilter !== 'all' && v.cluster !== appState.vmClusterFilter) return false;
    if (appState.vmStatusFilter === 'on' && !v.isPoweredOn) return false;
    if (appState.vmStatusFilter === 'off' && v.isPoweredOn) return false;
    if (appState.vmTableSearch.trim()) {
      const q = appState.vmTableSearch.trim().toLowerCase();
      if (!(v.vm + ' ' + v.ipAddress + ' ' + v.cluster + ' ' + v.host).toLowerCase().includes(q)) return false;
    }
    return true;
  }).map(v => ({ ...v, diskUsedPct: v.diskProvGB > 0 ? (v.diskUsedGB / v.diskProvGB) * 100 : NaN }));
  return applySort(rows, 'vmTable', (r, key) => r[key]);
}

// Cluster dropdown of the VM table: clusters visible under the global
// vCenter/cluster filter; keeps the current choice when still valid.
function syncVmClusterFilterOptions() {
  const sel = $('#vmClusterFilter');
  if (!sel) return;
  const clusters = Array.from(new Set(getFilteredVms().map(v => v.cluster).filter(Boolean).map(String))).sort((a, b) => a.localeCompare(b));
  if (!clusters.includes(appState.vmClusterFilter)) appState.vmClusterFilter = 'all';
  sel.innerHTML = `<option value="all">Mọi cluster (${clusters.length})</option>` +
    clusters.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
  sel.value = appState.vmClusterFilter;
}

function renderVmTable() {
  const rows = getVmTableRows();
  const tbody = $('#vmTable tbody');
  $('#vmRowCount').textContent = `${fmtInt(rows.length)} VM`;
  if (!rows.length) { tbody.innerHTML = uiNoMatchRow(12, appState.vms.length, 'data-cap-clear="vm"', 'VM', 'Chưa có VM nào.'); return; }

  tbody.innerHTML = rows.map(v => `
    <tr>
      <td>${uiEntityLink('vm', v.vm, v.vcenterKey)}</td>
      <td class="mono">${esc(v.ipAddress || '-')}</td>
      <td>${uiEntityLink('cluster', v.cluster, v.vcenterKey, false)}</td>
      <td>${esc(v.host || '-')}</td>
      <td><span class="tag${v.isPoweredOn ? ' tag-on' : ''}">${esc(v.isPoweredOn ? 'Đang bật' : 'Đang tắt')}</span></td>
      <td class="mono">${fmtInt(v.vcpu)}</td>
      <td class="mono">${fmtNum(v.ramGB,0)}</td>
      <td class="mono">${fmtNum(v.diskProvGB,0)}</td>
      <td class="mono">${fmtNum(v.diskUsedGB,0)}</td>
      <td>${barCellHtml(v.diskUsedPct)}</td>
      <td class="mono">${v.isPoweredOn && isFinite(v.lastActivityDays) ? fmtInt(v.lastActivityDays) : '-'}</td>
      <td class="mono">${!v.isPoweredOn && isFinite(v.powerOffDays) ? fmtInt(v.powerOffDays) : '-'}</td>
    </tr>
  `).join('');
}

let capLastQuery = '';
function renderInventoryView() {
  const q = uiHashParams().get('q');     // ?q= seeds both search boxes once per hash (deep links); no q = unchanged
  if (q && capLastQuery !== location.hash) {
    capLastQuery = location.hash;
    appState.hostTableSearch = appState.vmTableSearch = q;
    $('#hostSearch').value = $('#vmSearch').value = q;
  }
  syncVmClusterFilterOptions();
  renderInventoryVerdict();
  renderHostTable();
  renderVmTable();
  bindSortableHeaders('hostTable', 'hostTable', renderHostTable);
  bindSortableHeaders('vmTable', 'vmTable', renderVmTable);
  highlightSortHeaders('hostTable', 'hostTable');
  highlightSortHeaders('vmTable', 'vmTable');
}

/* ---------- Export Excel (Inventory tables, as displayed) ---------- */
function num(v, digits) {
  if (v === null || v === undefined || !isFinite(v)) return null;
  return digits === undefined ? v : Number(Number(v).toFixed(digits));
}

async function exportInventoryXlsx(kind, btn) {
  const originalLabel = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = 'Đang tạo Excel...';
  try {
    const scope = [
      currentVcenterFilter && currentVcenterFilter !== 'all' ? `vCenter ${currentVcenterFilter}` : 'Toàn bộ vCenter',
      appState.filters.cluster !== 'all' ? `cluster ${appState.filters.cluster}` : null,
    ].filter(Boolean).join(' · ');
    let payload;
    if (kind === 'hosts') {
      const rows = getHostTableRows().map(h => ({
        cluster: h.cluster, host: h.host, cores: num(h.cores), ramGB: num(h.ramGB, 1), vcpuUsed: num(h.vcpuUsed),
        cpuPct: num(h.cpuPct, 1), ramUsedGB: num(h.ramUsedGB, 1), ramPct: num(h.ramPct, 1),
        cpuOvercommit: num(h.cpuOvercommit, 2), ramOvercommit: num(h.ramOvercommit, 2), vmCount: num(h.vmCount), status: h.overall.text,
      }));
      payload = { filename: 'ico_hosts', sheets: [{ name: 'Hosts', rows, columns: [
        { key: 'cluster', label: 'Cluster' }, { key: 'host', label: 'Host' }, { key: 'cores', label: 'CPU Cores', fmt: 'int' },
        { key: 'ramGB', label: 'RAM GB', fmt: 'num1' }, { key: 'vcpuUsed', label: 'vCPU dùng', fmt: 'int' },
        { key: 'cpuPct', label: 'CPU % (theo overcommit)', fmt: 'pct' }, { key: 'ramUsedGB', label: 'RAM dùng GB', fmt: 'num1' },
        { key: 'ramPct', label: 'RAM % (theo overcommit)', fmt: 'pct' }, { key: 'cpuOvercommit', label: 'CPU overcommit (x)' },
        { key: 'ramOvercommit', label: 'RAM overcommit (x)' }, { key: 'vmCount', label: 'Số VM', fmt: 'int' }, { key: 'status', label: 'Status' },
      ] }] };
    } else {
      const rows = getVmTableRows().map(v => ({
        cluster: v.cluster, host: v.host || '', vm: v.vm, powerState: UI_POWER_LABEL[v.powerState] || v.powerState, ipAddress: v.ipAddress || '',
        vcpu: num(v.vcpu), ramGB: num(v.ramGB, 1), diskProvGB: num(v.diskProvGB, 1), diskUsedGB: num(v.diskUsedGB, 1),
        diskUsedPct: num(v.diskUsedPct, 1), datastore: v.datastore || '',
        lastActivityDays: v.isPoweredOn ? num(v.lastActivityDays) : null,
        powerOffDays: !v.isPoweredOn ? num(v.powerOffDays) : null,
      }));
      payload = { filename: 'ico_vms', sheets: [{ name: 'VMs', rows, columns: [
        { key: 'cluster', label: 'Cluster' }, { key: 'host', label: 'Host' }, { key: 'vm', label: 'VM' }, { key: 'powerState', label: 'Trạng thái nguồn' },
        { key: 'ipAddress', label: 'IP' }, { key: 'vcpu', label: 'vCPU', fmt: 'int' }, { key: 'ramGB', label: 'RAM GB', fmt: 'num1' },
        { key: 'diskProvGB', label: 'Disk Prov GB', fmt: 'num1' }, { key: 'diskUsedGB', label: 'Disk Used GB', fmt: 'num1' },
        { key: 'diskUsedPct', label: 'Disk Used %', fmt: 'pct' }, { key: 'datastore', label: 'Datastore' },
        { key: 'lastActivityDays', label: 'Không hoạt động (ngày)', fmt: 'int' }, { key: 'powerOffDays', label: 'Tắt (ngày)', fmt: 'int' },
      ] }] };
    }
    payload.sheets.push({ name: 'Phạm vi', columns: [{ key: 'k', label: 'Thông tin' }, { key: 'v', label: 'Giá trị' }], rows: [
      { k: 'Phạm vi', v: scope },
      { k: 'Số dòng', v: payload.sheets[0].rows.length },
      { k: 'Bộ lọc bảng', v: kind === 'hosts'
          ? (appState.hostTableSearch.trim() ? `tìm "${appState.hostTableSearch.trim()}"` : 'không')
          : [appState.vmClusterFilter !== 'all' ? `cluster ${appState.vmClusterFilter}` : null,
             appState.vmStatusFilter !== 'all' ? `power ${appState.vmStatusFilter}` : null,
             appState.vmTableSearch.trim() ? `tìm "${appState.vmTableSearch.trim()}"` : null].filter(Boolean).join(' · ') || 'không' },
      { k: 'Xuất lúc', v: new Date().toLocaleString('vi-VN') },
    ] });
    await api.exportFiles.exportXlsx.download({ body: payload }, `${payload.filename || 'export'}.xlsx`);
  } catch (err) {
    showValidationBanner([`Không thể xuất Excel: ${err.message}`], []);
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalLabel;
  }
}

/* ---------- Export CSV ---------- */
function csvEscape(v) {
  const s = String(v ?? '');
  if (/[",\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
  return s;
}

function downloadBlob(filename, content, mime) {
  uiSaveBlob(new Blob([content], { type: mime }), filename);
}

function exportCsv() {
  const hostRows = buildHostRows();
  const vmRows = getFilteredVms();
  const compliance = buildComplianceFindings();

  const sections = [];

  sections.push('=== HOSTS ===');
  sections.push(['Cluster','Host','CPU Cores','RAM GB','vCPU Used','CPU % (overcommit)','RAM Used GB','RAM % (overcommit)','VM Count','Status'].join(','));
  hostRows.forEach(h => sections.push([h.cluster,h.host,h.cores,h.ramGB,h.vcpuUsed,(h.cpuPct||0).toFixed(1),h.ramUsedGB.toFixed(1),(h.ramPct||0).toFixed(1),h.vmCount,h.overall.text].map(csvEscape).join(',')));

  sections.push('');
  sections.push('=== VMS ===');
  sections.push(['Cluster','Host','VM','Trạng thái nguồn','IP','vCPU','RAM (GB)','Disk cấp (GB)','Disk dùng (GB)','Không hoạt động (ngày)','Tắt (ngày)'].join(','));
  vmRows.forEach(v => sections.push([v.cluster,v.host,v.vm,UI_POWER_LABEL[v.powerState] || v.powerState,v.ipAddress,v.vcpu,v.ramGB,v.diskProvGB.toFixed(1),v.diskUsedGB.toFixed(1),v.lastActivityDays ?? '',v.powerOffDays ?? ''].map(csvEscape).join(',')));

  sections.push('');
  sections.push('=== COMPLIANCE FINDINGS ===');
  sections.push(['Code','Severity','Type','Entity','IP','Cluster','Metric','Recommendation'].join(','));
  compliance.forEach(f => sections.push([f.code,f.severity,f.typeLabel,f.entity,f.ip || '',f.cluster,f.metric.replaceAll('\u00a0', ''),f.recommendation].map(csvEscape).join(',')));

  downloadBlob(`ico-capacity-export-${Date.now()}.csv`, sections.join('\n'), 'text/csv;charset=utf-8');
}
