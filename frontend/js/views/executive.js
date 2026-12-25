/* =========================================================
   Executive view — management/investment-decision perspective.
   Reuses the exact same capacity engine (buildCapacityModel,
   buildClusterRows, getStatusForPct, combineStatus, chartPalette,
   destroyChart) from core.js so numbers always match the
   Technical view; adds org-wide KPIs, historical trend +
   investment forecast, per-vCenter split, and top-risk clusters.
   ========================================================= */

/** Toggle a canvas + its sibling empty-state note without ever removing the
 *  canvas node, so repeated renders (toggling perspective back and forth)
 *  keep working. `hasData` controls which one is visible. */
function toggleChartEmptyState(canvasId, hasData, emptyMessage) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const wrap = canvas.closest('.chart-wrap');
  let note = wrap.querySelector('.chart-empty-note');
  if (!note) {
    note = document.createElement('div');
    note.className = 'empty-state chart-empty-note hidden';
    wrap.appendChild(note);
  }
  note.textContent = emptyMessage || '';
  canvas.classList.toggle('hidden', !hasData);
  note.classList.toggle('hidden', hasData);
}

function renderExecutiveKpis() {
  const clusters = buildClusterRows();
  const model = buildCapacityModel(appState.hosts, appState.vms);
  const findings = buildComplianceFindings();
  const critCount = findings.filter(f => f.severity === 'critical').length;
  const noHa = new Set(evaluateHaHeadroom().filter(h => h.eligible && !h.survives).map(h => `${h.vcenterKey}|${h.cluster}`));      // same test as the decision "Bổ sung host dự phòng"
  const over = clusters.filter(c => c.overall.cls === 'crit' || c.overall.cls === 'bad'), lost = clusters.filter(c => noHa.has(`${c.vcenterKey}|${c.name}`));
  const overCount = new Set([...over, ...lost]).size;

  const box = $('#execKpis');
  box.className = 'kpi-strip-wrap';
  // the fraction under a % is "used / allowed by the overcommit limit", so the two agree
  const allowed = (total, max) => total * (max || 0);
  box.innerHTML = uiKpiStrip([
    { label: 'CPU so với ngưỡng overcommit', value: isFinite(model.cpuPct) ? `${fmtNum(model.cpuPct, 0)}\u00a0%` : 'NA',
      tip: `vCPU cho phép = ${fmtInt(model.totalCores)} core × Hyper-Threading ${model.htFactor} × ngưỡng overcommit ${uiNumber(appState.policy.cpuOvercommitMax, 2)}.`,
      sub: `${fmtInt(model.usedVcpu)} / ${fmtInt(allowed(model.totalLogicalCores, appState.policy.cpuOvercommitMax))} vCPU cho phép`,
      pct: model.cpuPct, status: getStatusForPct(model.cpuPct, 80, 100) },
    { label: 'RAM so với ngưỡng overcommit', value: isFinite(model.ramPct) ? `${fmtNum(model.ramPct, 0)}\u00a0%` : 'NA',
      tip: `RAM cho phép = ${fmtNum(model.totalRamGB, 0)} GB vật lý × ngưỡng overcommit ${uiNumber(appState.policy.ramOvercommitMax, 2)}.`,
      sub: `${fmtNum(model.usedRamGB, 0)} / ${fmtNum(allowed(model.totalRamGB, appState.policy.ramOvercommitMax), 0)} GB cho phép`, pct: model.ramPct, status: getStatusForPct(model.ramPct, 80, 100) },
    // only lost-a-host clusters: the headline already carries that number
    ...(overCount && !over.length ? [] : [{ label: 'Cluster cần đầu tư / mở rộng', value: String(overCount), unit: `/ ${clusters.length} cluster`,
      sub: overCount ? [`${fmtInt(over.length)} quá tải`, lost.length ? `${fmtInt(lost.length)} không chịu được mất 1 host` : ''].filter(Boolean).join(' · ') : 'Đủ tải và chịu được mất 1 host' }]),
    { label: 'Phát hiện vượt ngưỡng (tuân thủ)', value: String(critCount), unit: `/ ${findings.length} phát hiện`,
      subHtml: critCount ? '<a class="inline-link" href="#/capacity/compliance">Xem trang Phát hiện</a>' : 'Không có mục vượt ngưỡng' },
  ]);
}

function renderExecutiveTopRisk() {
  const clusters = buildClusterRows()
    .slice()
    .sort((a, b) => Math.max(b.model.cpuPct || 0, b.model.ramPct || 0) - Math.max(a.model.cpuPct || 0, a.model.ramPct || 0))
    .slice(0, 6);

  $('#execTopRisk').innerHTML = uiSmallMultiples(clusters.map(c => { const all = execClusterLevel(c.name, c.vcenterKey); return {
    name: c.label, status: all.lv === 'na' ? null : { cls: all.lv, text: UI_LEVELS[all.lv][1] }, sub: `${c.hosts} host · ${c.vms} VM · ${all.parts}`,
    metrics: [{ label: 'CPU', pct: c.model.cpuPct }, { label: 'RAM', pct: c.model.ramPct }] }; }), { empty: 'Chưa có dữ liệu cluster.' });
}

function renderExecutiveForecastCard(elId, label, forecast, unavailableReason) {
  const el = $(elId);
  if (!forecast) {
    el.classList.remove('risk');
    el.innerHTML = `<h3 class="exec-fc-h">${esc(label)}</h3><p>${esc(unavailableReason || 'Chưa có dữ liệu dự báo.')}</p>`;
    return;
  }
  const isRisk = forecast.daysTo100Pct && forecast.daysTo100Pct <= 180;
  el.classList.toggle('risk', !!isRisk);
  el.innerHTML = `
    <h3 class="exec-fc-h">${esc(label)} — hiện tại ${fmtNum(forecast.currentPct, 0)}\u00a0% công suất vật lý</h3>
    <p>${esc(forecast.insight)}</p>`;
}

/* trendData: the `trend` piece of /dashboard/executive (null when that request failed). */
function renderExecutiveTrendChart(trendData) {
  if (!trendData) trendData = { trend: [], forecast: { available: false, reason: 'Không tải được lịch sử.' } };
  const colors = chartPalette();
  destroyChart('execTrend');

  const trend = trendData.trend || [];
  const labels = trend.map(t => uiDate(t.date).slice(0, 5));      // dd/mm
  const cpuUsedPct = trend.map(t => t.totalLogicalCores ? (t.usedVcpu / t.totalLogicalCores) * 100 : null);
  const ramUsedPct = trend.map(t => t.totalRamGB ? (t.usedRamGB / t.totalRamGB) * 100 : null);

  toggleChartEmptyState('chartExecTrend', labels.length > 1, `Cần ít nhất 2 ngày dữ liệu để vẽ xu hướng; hiện có ${labels.length}. Dữ liệu tích luỹ sau mỗi lần đồng bộ vCenter hoặc import.`);
  if (labels.length > 1) {
    appState.charts.execTrend = uiChart($('#chartExecTrend'), {
      type: 'line',
      data: {
        labels,
        datasets: [
          { label: 'CPU % công suất vật lý', data: cpuUsedPct, borderColor: colors.series[0], backgroundColor: colors.series[0], borderWidth: 2, pointRadius: 2, tension: .25, fill: false },
          { label: 'RAM % công suất vật lý', data: ramUsedPct, borderColor: colors.series[1], backgroundColor: colors.series[1], borderWidth: 2, pointRadius: 2, tension: .25, fill: false },
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: colors.axis, maxRotation: 0 }, grid: { display: false } },
          y: { beginAtZero: true, max: 100, ticks: { color: colors.axis }, grid: { color: colors.grid } },
        },
        plugins: { legend: { labels: { color: colors.text } } },
      }
    });
  }

  const forecast = trendData.forecast || {};
  renderExecutiveForecastCard('#execForecastCpu', 'Dự báo CPU', forecast.cpu, forecast.reason);
  renderExecutiveForecastCard('#execForecastRam', 'Dự báo RAM', forecast.ram, forecast.reason);
}

/* byVcenter: { key: { hosts, vms } } from /dashboard/executive (null when that request failed). */
function renderExecutiveByVcenterChart(byVcenter) {
  destroyChart('execByVcenter');
  byVcenter = byVcenter || {};
  const keys = Object.keys(byVcenter);
  if (!keys.length) { $('#execByVcenter').innerHTML = uiEmpty('Chưa có dữ liệu theo vCenter.'); return; }
  $('#execByVcenter').innerHTML = uiSmallMultiples(keys.map(k => {
    const m = buildCapacityModel(byVcenter[k].hosts || [], byVcenter[k].vms || []);
    return { name: k === 'import' ? 'Import thủ công' : k, sub: `${fmtInt(m.hostCount)} host · ${fmtInt(m.vmCount)} VM`,
      status: cpuRamStatus(m.cpuPct, m.ramPct),
      metrics: [{ label: 'CPU', pct: m.cpuPct }, { label: 'RAM', pct: m.ramPct }] };
  }), { legend: false });
}

/* ---- Management brief (headline, key points, recommendations). Fetched from the backend so the capacity wording matches the Executive PDF; the web verdict can be
   worse than the PDF because it also folds in the cluster health scores (health_score.js). Degrades gracefully. ---- */
const PRIORITY_PILL_CLS = { cao: 'prio-cao', tb: 'prio-tb', thap: 'prio-thap', info: 'prio-info' };

function briefPriorityPill(rec) {
  const cls = PRIORITY_PILL_CLS[rec.priority] || 'prio-info';
  return `${uiPill(cls, rec.priority_label || rec.priority || '')}`;
}

let execBriefLast = null;   // re-drawn by hsVerdictNote when the health scores arrive (idempotent)

/* Worst level over every area for the selected scope: cluster / system scores, open events outside any cluster / system
   (VCSA, NetBackup pools, TLS…) and sources that lost connection (error / stale). With one vCenter picked only its clusters count.
   null = no data for the scope; `worse` = pulls the verdict below `capCls`; `parts` = areas at the worst level, for the closing line. */
function execScoreVerdict(capCls) {
  const vc = historyVcenterParam();
  const d = hsState.error ? null : hsState.data;
  const cl = d ? (d.clusters || []).filter(c => vc === 'all' || c.vcenterKey === vc) : [];
  const items = cl.map(x => ({ x, kind: 'cluster' })).concat(d && vc === 'all' ? (d.systems || []).map(x => ({ x, kind: 'hệ thống' })) : []);
  const others = [];
  if (vc === 'all') {
    if (d) (d.outside || []).forEach(o => others.push({ lv: o.level, name: o.label, source: o.source, reason: `${homeCleanTitle(o.sample)}${o.count > 1 ? ` (và ${uiNumber(o.count - 1)} sự kiện khác)` : ''}` }));
    // an owner-scoped report has no infrastructure-wide parts
    // same families as the top-bar chips (summary.families); items only when the summary is missing
    const sc = d && d.ownerScope ? null : (typeof sourceStatusCache !== 'undefined' ? sourceStatusCache : null);
    const lost = (x) => x.state === 'error' || x.state === 'stale';
    const src = !sc ? [] : sc.summary && sc.summary.families ? sc.summary.families.filter(lost) : (sc.items || []).filter(lost);
    if (src.length) others.push({ lv: uiWorst(...src.map(i => i.level)), name: 'Nguồn dữ liệu', reason: `${uiNumber(src.length)} nguồn mất kết nối` });
  }
  if (!cl.length && !others.length) return null;
  const lv = uiWorst(...items.map(i => i.x.level), ...others.map(o => o.lv));
  const at = items.filter(i => i.x.level === lv).sort((a, b) => a.x.score - b.x.score);
  const cap = capCls || 'na';
  const worse = ['warn', 'bad', 'crit'].includes(lv) && lv !== cap && uiWorst(lv, cap) === lv;
  return { lv, at, worse, parts: others.filter(o => o.lv === lv), hasOthers: others.length > 0,
    scored: !!(d && ((d.clusters || []).length || (d.systems || []).length)) };
}

/* One overall level per cluster: capacity, "lose one host" and the health score, the same parts as the verdict above. */
function execClusterLevel(name, vc) {
  const cap = buildClusterRows().find(r => r.name === name && r.vcenterKey === vc);
  const n1 = evaluateHaHeadroom().find(h => h.eligible && h.cluster === name && h.vcenterKey === vc);
  const score = ((hsState.data || {}).clusters || []).find(x => x.name === name && x.vcenterKey === vc);
  const parts = [score && score.level, cap && cap.overall.cls, n1 && capHa(n1).level].filter(Boolean);
  return { lv: parts.length ? uiWorst(...parts) : 'na', parts: [score && `theo điểm: ${uiLevelWord(score.level)}`, cap && `overcommit: ${uiLevelWord(cap.overall.cls)}`,
    n1 && capHa(n1).level === 'crit' && 'không chịu được mất 1 host'].filter(Boolean).join(' · ') };
}

/* The objects behind the worst level, heaviest first: clusters / systems by score, then what no score counts.
   {name, kind, reason (plain text), link (HTML)} */
function execWorstItems(sv) {
  const lone = (i) => i.page === 'infra-snap';      // one VM's old snapshot never leads over a cluster or a service
  const scored = sv.at.map(({ x, kind }) => {
    const issues = [...x.components].sort((a, b) => b.deduction - a.deduction).flatMap(c => c.issues.map(i => ({ ...i, area: c.label })));
    const lv = uiWorst(...issues.map(i => i.level)), at = issues.filter(i => i.level === lv), top = at.find(i => !lone(i)) || at[0];
    const reason = top ? `${top.area}: ${homeCleanTitle(top.title)}` : hsTop(x);
    const minor = !!top && lone(top);
    if (kind === 'cluster') return { minor, name: `${x.name} (${x.vcenterKey})`, kind: `Cluster · ${x.vcenterKey}`, reason, link: uiEntityLink('cluster', x.name, x.vcenterKey) };
    return { minor, name: x.name, kind: 'Hệ thống', reason, link: uiSystemLink(x.id, `${x.code} ${x.name}`) };
  }).sort((a, b) => a.minor - b.minor);
  return scored.concat(sv.parts.map(p => {
    const href = p.source ? `#/incidents?source=${encodeURIComponent(p.source)}` : uiIsAdmin() ? '#/settings/sources' : '';
    return { name: p.name, kind: p.source ? 'Hạ tầng khác' : 'Kết nối', reason: p.reason, link: href ? `<a class="entity-link" href="${esc(href)}"><strong>${esc(p.name)}</strong></a>` : `<strong>${esc(p.name)}</strong>` };
  }));
}

/* Clusters that cannot lose one host come first, with their figures: the decision asks to buy for exactly these. */
function execLostItems(lost) {
  return lost.map(h => ({ name: `${h.cluster} (${h.vcenterKey})`, kind: `Cluster · ${h.vcenterKey}`, lost: true,
    reason: `Mất 1 host thì các host còn lại dùng CPU ${execPct(h.cpuPct)}, RAM ${execPct(h.ramPct)} so với ngưỡng`, link: uiEntityLink('cluster', h.cluster, h.vcenterKey) }));
}
const execPct = (v) => (isFinite(v) ? `${fmtNum(v, 0)}\u00a0%` : 'hết chỗ');
const EXEC_N1_HELP = 'N+1: khi một host hỏng hay bảo trì, các host còn lại của cluster phải đủ chỗ cho mọi VM. Không đủ thì cluster không chịu được mất 1 host.';

/* [headline, line below] (plain text): the headline is the decision alone, the count and the worst object with its figures follow.
   cap = capacity level including "lose one host", lost = clusters that cannot. */
function execHeadline(items, lv, cap, decisions, lost) {
  const d = decisions.length ? decisions[0].decision.replace(/[.\s]+$/, '') : '';
  const lead = d ? `Cần duyệt: ${d.charAt(0).toLowerCase()}${d.slice(1)}${decisions.length > 1 ? ` và ${uiNumber(decisions.length - 1)} đề xuất khác` : ''}`
    : lost ? `${uiNumber(lost)} cluster không chịu được mất 1 host` : '';
  const n1 = items[0] && items[0].lost;
  const worst = items.length ? `${uiNumber(items.length)} mục ${uiLevelWord(lv)}, nặng nhất ${items[0].name}${n1 ? ` (mất 1 host: CPU ${execPct(items[0].cpu)}, RAM ${execPct(items[0].ram)} so với ngưỡng)` : ''}`
    : lead ? '' : cap === 'na' ? 'Chưa đủ dữ liệu capacity' : `Capacity ${uiLevelWord(cap)}`;
  const sentence = (t) => (t ? `${t.charAt(0).toUpperCase()}${t.slice(1)}.` : '');
  return lead ? [sentence(lead), sentence(worst)] : [sentence(worst), ''];
}

function execOverList(items, head) {
  if (!items.length) return '';
  const rows = (list) => `<ul class="exec-over">${list.map(i => `<li><span>${i.link} <span class="muted-sub sr-inline">${esc(i.kind)}</span></span><span class="exec-over-why">${esc(i.reason)}</span></li>`).join('')}</ul>`;
  return `<h3 class="exec-over-h">${esc(head)}${items.some(i => i.lost) ? uiInfo(EXEC_N1_HELP, 'Mất 1 host (N+1)') : ''}</h3>${rows(items.slice(0, 3))}${items.length > 3
    ? `<details class="verdict-more"><summary>Xem thêm ${uiNumber(items.length - 3)} mục</summary>${rows(items.slice(3))}</details>` : ''}`;
}

function renderExecutiveBriefCard(brief) {
  const card = $('#execBrief');
  if (!card) return;
  execBriefLast = brief;
  if (!brief || !brief.available) {
    card.className = 'card exec-brief-card';
    card.innerHTML = `<div class="empty-state">${esc((brief && brief.message) || 'Chưa có dữ liệu để tổng hợp nhận định. Hãy đồng bộ vCenter hoặc import dữ liệu trước.')}</div>`;
    return;
  }
  const open = card.querySelector('.exec-cap')?.open ? ' open' : '';
  const capDetail = (extra, lost = 0) => `<details class="verdict-more exec-cap"${open}><summary>Chi tiết capacity</summary>${uiVerdictPoints((brief.points || []).map(p =>
      (lost ? p.replace(/^Capacity: AN TOÀN\./, `Tổng tải an toàn, ${uiNumber(lost)} cluster không chịu được mất 1 host.`) : p)))}
      <p class="verdict-score">${extra}Nhu cầu mua thêm từng cluster: ${navLink('planning', 'link-btn', 'Dự phóng tăng trưởng')}.</p></details>`;
  // D3: no verdict before the health scores are in; a failed read says so and never reads as AN TOÀN
  if (hsState.error || !hsState.data) {
    card.className = 'verdict tone-rule-na';
    card.innerHTML = `<div class="verdict-main"><div class="verdict-meta">${uiPill('na', hsState.error ? 'Chưa rõ' : 'Đang tính…')}<span>Kết luận chung · ${esc(brief.scope || '')}</span></div>
      <h2>${hsState.error ? 'Chưa rõ: chưa đọc được điểm sức khoẻ' : 'Đang tính điểm sức khoẻ…'}</h2>
      ${hsState.error ? `${['crit', 'bad', 'warn'].includes(brief.health_cls) ? `<p class="verdict-decision">Riêng capacity đang ở mức ${esc(brief.health_word || '')}: ${esc(brief.headline || '')} ${esc(brief.decision_line || '')}</p>` : ''}
        <p><button class="btn btn-secondary btn-sm" type="button" data-hs-retry>Thử lại</button></p>` : ''}${capDetail('')}</div>`;
    return;
  }
  // capacity includes "lose one host", from the same rows as the Capacity page
  const rows = evaluateHaHeadroom().filter(h => h.eligible), ha = rows.map(capHa);
  const lostRows = rows.map((h, i) => ({ ...h, cpuPct: ha[i].cpuPct, ramPct: ha[i].ramPct })).filter((h, i) => ha[i].level === 'crit')
    .sort((a, b) => Math.max(b.cpuPct || 0, b.ramPct || 0) - Math.max(a.cpuPct || 0, a.ramPct || 0));
  const lost = lostRows.length;
  const cap = ha.length ? uiWorst(UI_LEVELS[brief.health_cls] ? brief.health_cls : 'info', ...ha.map(h => h.level)) : UI_LEVELS[brief.health_cls] ? brief.health_cls : 'na';
  const sv = execScoreVerdict(cap);
  const bad = sv?.worse;
  const cls = bad ? sv.lv : cap;
  const word = cls === 'na' ? brief.health_word || '' : UI_LEVELS[cls][1];
  const label = !sv ? 'Kết luận capacity' : sv.scored ? `Kết luận chung (capacity + điểm sức khoẻ${sv.hasOthers ? ' + hạ tầng khác' : ''})` : 'Kết luận chung (capacity + hạ tầng khác)';
  const storageNote = brief.include_storage ? '' : '<span>Storage không đánh giá (SAN dùng chung)</span>';
  // Name the objects when the health scores are at least as bad as capacity; else capacity's own sentence stands.
  const scored = sv && ['crit', 'bad', 'warn'].includes(sv.lv) && uiWorst(sv.lv, cap) === sv.lv ? execWorstItems(sv) : [];
  const first = execLostItems(lostRows).map((x, i) => ({ ...x, cpu: lostRows[i].cpuPct, ram: lostRows[i].ramPct }));
  const items = first.length ? first.concat(scored.filter(x => !first.some(f => f.name === x.name))) : scored;
  const lvShown = first.length ? uiWorst('crit', ...(sv ? [sv.lv] : [])) : sv && sv.lv;
  const decisions = (brief.recommendations || []).filter(r => r.needsDecision && r.decision);
  const noBuy = items.length && lvShown === 'crit' && !decisions.length;
  // one decision is already the headline
  const decision = noBuy ? `Không có khoản mua cần duyệt. ${uiNumber(items.length)} mục cần đơn vị vận hành xử lý.` : decisions.length === 1 ? '' : brief.decision_line;
  const [head, below] = items.length || decisions.length || (lost && cap !== brief.health_cls) ? execHeadline(items, lvShown, cap, decisions, lost) : [brief.headline, ''];
  const nowrap = (t) => (items.length ? esc(t).replace(esc(items[0].name), (n) => `<span class="nowrap">${n}</span>`) : esc(t));
  card.className = `verdict tone-rule-${cls}`;
  card.innerHTML = `<div class="verdict-main"><div class="verdict-meta">${uiPill(cls, word)}<span>${label} · ${esc(brief.scope || '')}</span>${storageNote}</div>
    <h2>${nowrap(head)}</h2>
    ${below ? `<p class="verdict-decision">${nowrap(below)}</p>` : ''}
    ${decision ?`<p class="verdict-decision">${esc(decision)}</p>` : ''}
    ${decisions.length ? '<p class="verdict-decision"><button class="btn btn-primary btn-sm" type="button" data-nav-link="planning">Xem số host cần bổ sung</button></p>' : ''}
    ${items.length ? execOverList(items, first.length ? 'Cần xử lý' : `Đang ${uiLevelWord(lvShown)}`) : ''}
    ${capDetail(`${bad ? 'Báo cáo PDF Điều hành chỉ xét capacity. ' : ''}${items.length ? '<button class="link-btn" type="button" data-scroll-to="execScoreMount">Xem bảng Điểm sức khoẻ</button>. ' : ''}`, lost)}</div>`;
}

function renderExecutiveRecommendations(brief) {
  const box = $('#execRecommendations');
  const panel = $('#execRecommendationsPanel');
  if (!box) return;
  const recs = [...((brief && brief.available && brief.recommendations) || [])].sort((a, b) => !!b.needsDecision - !!a.needsDecision);      // stable: decisions first
  panel.classList.toggle('hidden', !recs.length);
  const several = recs.filter(x => x.needsDecision).length > 1;
  box.innerHTML = `<div class="rec-grid-web">${recs.map((r, i) => `
    <article class="rec-card-web">
      <div class="rec-head"><span class="rec-num">${i + 1}</span><div class="rec-title">${esc(r.title)}</div></div>
      <div class="rec-meta">${briefPriorityPill(r)}${uiTag(r.timeframe || '')}</div>
      ${r.needsDecision && several ? `<div class="rec-block"><span class="rec-label">Cần quyết định</span><strong>${esc(r.decision)}</strong></div>` : ''}
      <div class="rec-block"><span class="rec-label">Đề xuất thực hiện</span>${esc(r.action)}</div>
      <details class="rec-refs"><summary>Tình hình và rủi ro</summary>
        <div class="rec-block"><span class="rec-label">Tình hình</span>${esc(r.meaning)}</div>
        <div class="rec-block"><span class="rec-label">Ảnh hưởng nếu chưa xử lý</span>${esc(r.impact)}</div></details>
      ${recRefsHtml(r)}
    </article>`).join('')}</div>`;
}

/* "Đối soát" — ticket-style finding codes so each recommendation can be traced
   to concrete rows in the Compliance tab (same codes as both PDF reports). */
function recRefsHtml(r) {
  const refs = r.refs || {};
  const items = refs.items || [];
  const note = r.refNote || '';
  if (!items.length && !note) return '';
  const more = (refs.total || 0) - items.length;
  const chips = items.map(it => `<span class="ref-item"><button type="button" class="ref-code" data-code="${esc(it.code)}" title="Mở trang Phát hiện và lọc theo mã này">${esc(it.code)}</button> ${esc(it.entity)}${it.vcenterKey ? ` (${esc(it.vcenterKey)})` : ''}${refs.compact ? '' : `<span class="ref-metric"> — ${esc(it.metric || it.typeLabel || '')}</span>`}</span>`).join('');
  const moreHtml = more > 0 ? `<span class="ref-item muted">+${more} mã khác — xem trang Phát hiện</span>` : '';
  return `<details class="rec-refs"><summary>Mã đối soát</summary>${chips}${moreHtml}${note ? `<div class="ref-note">${esc(note)}</div>` : ''}</details>`;
}

document.addEventListener('click', async (e) => {
  const btn = e.target.closest('.ref-code[data-code]');
  if (!btn) return;
  // Open the Compliance page and pre-fill the search box with the reconciliation code.
  if (!await goPage('compliance')) return;
  const search = $('#complianceSearch');
  if (search) { search.value = btn.dataset.code; search.dispatchEvent(new Event('input', { bubbles: true })); search.scrollIntoView({ block: 'center' }); }
});

function renderExecutiveBrief(brief) {
  renderExecutiveBriefCard(brief);
  renderExecutiveRecommendations(brief);
}

/* One request for the whole page (audit API-02): /dashboard/executive returns trend, byVcenter,
   brief, history and vmChanges, built server-side by the same functions as the single endpoints.
   The brief scope rule ('import' -> 'all') is applied server-side. */
async function renderExecutiveView() {
  renderHealthScores();
  renderExecutiveKpis();
  renderExecutiveTopRisk();
  let d = null, error = null;
  try {
    d = await api.dashboard.executiveOverview({ query: {
      vcenter: historyVcenterParam(), storage: appState.policy.includeStorage ? '1' : '0',
      months: historyState.months, group: historyState.group, days: 90 } });
  } catch (err) {
    error = err.message || String(err);
  }
  renderExecutiveTrendChart(d && d.trend);
  // the trend and forecast ignore both filters; the KPIs above do not
  $('#execPhysicalScope').textContent = historyVcenterParam() !== 'all' || (d && d.ownerScope) ? ' Biểu đồ và dự báo tính trên toàn bộ vCenter, không theo bộ lọc đang chọn.' : '';
  renderExecutiveByVcenterChart(d && d.byVcenter);
  renderExecutiveBrief(d ? d.brief : { available: false, message: `Không tải được nhận định: ${error}` });
  await renderHistoryPanel('execHistoryMount', { showVmChanges: false },
    d ? { history: d.history, vmChanges: d.vmChanges } : { error });
}
