/* Sizing máy chủ — kết quả: bảng phương án, nhận định, biểu đồ, TCO (audit FE-28).
   Loaded right after views/sizing.js (state, params, VM table, profiles, run, view bindings). */

/* ---------- Result rendering ---------- */
/* The option's load measured like every capacity page does (core.js, policy overcommit), shown when the scenario ratios differ. */
const szPolicyDiffers = (p) => Number(p.cpu_ratio) !== appState.policy.cpuOvercommitMax || Number(p.ram_ratio) !== appState.policy.ramOvercommitMax;
function szPolicyCell(r, d) {
  const vm = [{ isPoweredOn: true, vcpu: d.vcpuPlanned, ramGB: d.ramPlannedGB, diskProvGB: 0, diskUsedGB: 0 }];
  const load = (n) => {
    if (n < 1) return '—';
    const m = buildCapacityModel(Array.from({ length: n }, () => ({ cores: r.profile.cores, ramGB: r.profile.ramGB })), vm);
    return `${fmtPct(m.cpuPct)} / ${fmtPct(m.ramPct)}`;
  };
  return `${load(r.hostsTotal)}<div class="muted-sub">mất host: ${load(r.hostsTotal - r.redundancy)}</div>`;
}
/* Once a result exists the assumption form folds into one line (CSS keys off #sizingResult); the button reopens it. */
/* The class on the layout frame lets CSS fold the form without :has(). */
function szShowResult(on) {
  $('#sizingResult').classList.toggle('hidden', !on);
  $('.sz-layout').classList.toggle('has-result', on);
}
let szSumBase = '', szSumSig = '';
const szFormSig = () => $$('#szAssump input, #szAssump select').map(e => e.type === 'checkbox' ? e.checked : e.value).join('|');
function szStaleMark() {
  if (szSumBase) $('#szSumText').textContent = szSumBase + (szFormSig() === szSumSig ? '' : ' (đã sửa, chưa tính lại)');
}
function szSummarize(p) {
  const plat = $('#szPlatform option:checked');
  const text = $('#szSumText');
  text.textContent = [plat && plat.textContent, `CPU ${uiNumber(p.cpu_ratio, 1)}x · RAM ${uiNumber(p.ram_ratio, 1)}x`, `dùng tối đa ${uiNumber(p.max_util_pct)}\u00a0%`,
    `tăng trưởng ${uiNumber(p.growth_pct)}\u00a0%`, `N+${p.redundancy}`, p.storage_mode === 'local' ? 'HCI' : 'SAN'].filter(Boolean).join(' · ');
  szSumBase = text.textContent; szSumSig = szFormSig();
}
let szChartsOpen = false;   // the chart fold survives a recalculation (the result is re-rendered each time)
function renderSizingResult(result, payload, scroll = true) {
  const area = $('#sizingResult');
  const d = result.demand;
  const rows = result.results;
  const best = result.recommendedIndex != null ? rows[result.recommendedIndex] : null;
  const p = result.params;
  const anyPrice = rows.some(r => r.budget != null);
  const local = p.storage_mode === 'local';
  const differs = szPolicyDiffers(p);

  const tiles = `
    <div class="kpi-strip sz-kpis">
      <div class="kpi-cell"><div class="kpi-l">Số VM yêu cầu</div><div class="kpi-v">${szNum(d.vmCount)}</div><div class="kpi-s">${payload.vms.length} dòng · TB ${szNum(d.avgVcpu, 1)} vCPU / ${szGB(d.avgRamGB)} / VM</div></div>
      <div class="kpi-cell"><div class="kpi-l">vCPU</div><div class="kpi-v">${szNum(d.vcpu)} <span class="sz-arrow">→</span> ${szNum(d.vcpuPlanned)}</div><div class="kpi-s">sau +${szNum(p.growth_pct)}\u00a0% tăng trưởng · cần ${szNum(d.logicalCpuNeeded)} pCPU logic @ ${p.cpu_ratio}x</div></div>
      <div class="kpi-cell"><div class="kpi-l">RAM</div><div class="kpi-v">${szGB(d.ramGB)} <span class="sz-arrow">→</span> ${szGB(d.ramPlannedGB)}</div><div class="kpi-s">sau tăng trưởng · RAM vật lý cần ${szGB(d.physRamNeededGB)} @ ${p.ram_ratio}x</div></div>
      <div class="kpi-cell"><div class="kpi-l">${local ? 'Lưu trữ cục bộ cần' : 'Dung lượng SAN cần cấp'}</div><div class="kpi-v">${szGB(d.storageNeededGB)}</div><div class="kpi-s">từ ${szGB(d.diskGB)} yêu cầu · +${szNum(p.growth_pct)}\u00a0% tăng trưởng · +${szNum(p.storage_overhead_pct)}\u00a0% overhead${local ? ` · ×${p.storage_protection_factor} bảo vệ` : ''}</div></div>
    </div>`;

  const cmpRows = rows.map(r => {
    const pr = r.profile;
    const failTxt = r.failure.hostsLeft ? `${szNum(r.failure.cpuPct)}\u00a0% / ${szNum(r.failure.ramPct)}\u00a0%` : '—';
    const failPill = r.redundancy === 0 ? uiPill('na', 'N')
      : (!r.failure.ok ? uiPill('bad', 'CẢNH BÁO', `Chưa đạt N+${r.redundancy}`) : (r.failure.atLimit ? uiPill('warn', 'THEO DÕI', `Sát ngưỡng N+${r.redundancy}`) : uiPill('ok', 'AN TOÀN', `Đạt N+${r.redundancy}`)));
    const status = r.suggested ? uiPill('na', 'Tham khảo', 'Phương án tham khảo do hệ thống gợi ý')
      : (szPicked(r) ? uiTag('Đề xuất') : (r.tight ? uiPill('warn', 'THEO DÕI', 'Phương án sát ngưỡng') : `<span class="muted-sub">#${r.rank}</span>`));
    const storageCell = local
      ? `${szGB(r.storage.perHostNeededGB)}/host ${r.storage.ok === false ? uiPill('crit', 'VƯỢT NGƯỠNG', 'Thiếu đĩa') : ''}`
      : '';
    return `
      <tr class="${r.recommended ? 'sz-best' : ''}${r.suggested ? ' sz-suggested' : ''}">
        <td><b>${esc(pr.name)}</b><div class="muted-sub">${esc(pr.sockets)}×${esc(pr.coresPerSocket)}C = ${esc(pr.cores)} cores · ${szGB(pr.ramGB)} RAM${local ? ` · ${szGB(pr.diskGB)} đĩa` : ''}</div></td>
        <td class="num sz-hosts" data-label="Tổng host" data-fold-keep><b>${r.hostsTotal}</b></td>
        <td class="num" data-label="Host theo CPU">${r.hostsForCpu}</td>
        <td class="num" data-label="Host theo RAM">${r.hostsForRam}</td>
        <td class="num" data-label="Dự phòng">+${r.redundancy}</td>
        <td data-label="Yếu tố quyết định">${esc(r.binding)}</td>
        <td class="num" data-label="Tổng cores / RAM">${szNum(r.totals.cores)} / ${szGB(r.totals.ramGB)}</td>
        <td class="num" data-label="vCPU : core">${r.vcpuPerCore == null ? '—' : szNum(r.vcpuPerCore, 2) + ' : 1'}</td>
        <td class="num" data-label="Khi mất host (CPU / RAM)" data-fold-keep><span>${failTxt} ${failPill}</span></td>
        ${differs ? `<td class="num" data-label="% so với chính sách (CPU / RAM)" data-fold-keep><span>${szPolicyCell(r, d)}</span></td>` : ''}
        <td class="num" data-label="Chứa thêm (VM)">${r.spare.extraAvgVms == null ? '—' : (r.spare.extraAvgVms <= 0 ? '0' : '~' + szNum(r.spare.extraAvgVms))}</td>
        ${local ? `<td data-label="Đĩa cục bộ">${storageCell}</td>` : ''}
        ${anyPrice ? `<td class="num" data-label="Ngân sách ước tính">${r.budget == null ? '—' : szMoney(r.budget)}</td>` : ''}
        <td>${status}</td>
      </tr>`;
  }).join('');

  area.innerHTML = `
    <div id="szVerdict" tabindex="-1"></div>
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Kết quả sizing${p.environment ? ` — ${esc(p.environment)}` : ''}</div><p class="panel-sub">Số host vật lý cần cho ${szNum(d.vmCount)} VM theo từng cấu hình ứng viên; phương án đề xuất: ít host nhất → không sát ngưỡng → chi phí thấp nhất → điểm tổng hợp cao nhất. Dòng in nghiêng là phương án tham khảo do hệ thống gợi ý.</p></div></div>
    <div id="szAbsorb"></div>
    ${tiles}
    <div class="sz-section-title">So sánh cấu hình host</div>
    <div class="table-scroll"><table class="data-table sz-compare table-stack" data-fold="2">
      <thead><tr>
        <th>Cấu hình</th><th>Tổng host</th><th title="Số host cần để đáp ứng vCPU ở overcommit mục tiêu và mức dùng tối đa">Host theo CPU</th><th title="Số host cần để đáp ứng RAM">Host theo RAM</th><th>Dự phòng</th><th>Yếu tố quyết định</th>
        <th>Tổng cores / RAM</th><th title="Số vCPU (sau tăng trưởng) trên mỗi core vật lý của cluster">vCPU : core</th><th title="% năng lực mục tiêu đang dùng khi mất đúng số host dự phòng">Khi mất host (CPU / RAM)</th>${differs ? '<th title="% ngưỡng overcommit của chính sách hiện hành, như ở các trang Capacity">% so với chính sách (CPU / RAM)</th>' : ''}<th title="Số VM cỡ trung bình của dự án còn chứa thêm được mà vẫn giữ dự phòng">Chứa thêm (VM)</th>
        ${local ? '<th>Đĩa cục bộ</th>' : ''}${anyPrice ? '<th>Ngân sách ước tính</th>' : ''}<th></th>
      </tr></thead>
      <tbody>${cmpRows}</tbody>
    </table></div>
    ${sizingAdvisoryHtml(result)}
    <details class="sz-charts-fold"><summary>Giả định tính toán (${result.assumptions.length})</summary><div class="sz-assumptions">${result.assumptions.map(esc).join(' ')}</div></details>
  `;
  szShowResult(true);
  szSummarize(p);
  renderSizingAbsorb();
  const fold = $('#szChartsFold');
  if (fold) { fold.open = szChartsOpen; fold.addEventListener('toggle', () => { szChartsOpen = fold.open; }); }
  renderSizingCharts(result);
  if (scroll) {   // jump to the answer and announce it to keyboard / screen-reader users
    const v = $('#szVerdict');
    v.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    v.focus({ preventScroll: true });
  }
}

/* "Hạ tầng hiện hữu có hấp thụ được không?" — one row per cluster; the chosen "Cluster đích" is highlighted and gets its own verdict. */
/* One conclusion for the whole result: absorb check + host recommendation, level = worst of readiness and the target cluster. */
function renderSizingVerdict(result, target, canAbsorb, hasClusters) {
  const el = $('#szVerdict');
  if (!el) return;
  const rows = result.results, best = result.recommendedIndex != null ? rows[result.recommendedIndex] : null;
  const rec = result.recommendation || {};
  // A profile that cannot hold the largest VM is never offered as "buy N hosts" (C-123): the backend headline says so.
  const noFit = szNoFit(best);
  const buy = best && !noFit ? `${best.hostsTotal} host ${best.profile.name}` : '';
  const split = buy ? `nếu tách riêng: ${buy}.` : '';
  const ready = (result.analysis || {}).readiness || 'ok';
  // Level = worst of the buy option (readiness) and the chosen / absorbing cluster; a point names where it comes from.
  let level = ready, sentence, points = [];
  if (target && target.cls === 'na') target = null;            // no data for that cluster: speak about the rest
  if (noFit) {
    sentence = rec.headline;
  } else if (target) {
    const fits = target.cls === 'ok' && (!target.n1 || target.n1.ok);
    level = uiWorst(level, target.cls, target.n1 && !target.n1.ok ? uiN1Status(target.n1).cls : 'ok');
    sentence = `Cluster ${target.name} ${fits ? 'hấp thụ được toàn bộ nhu cầu' : SIZING_ABSORB_LABEL[target.cls].toLowerCase()}${target.n1 && !target.n1.ok ? ', mất N+1' : ''}${split ? '; ' + split : '.'}`;
    points = [`CPU ${fmtPct(target.before.cpuPct)} → ${fmtPct(target.after.cpuPct)}, RAM ${fmtPct(target.before.ramPct)} → ${fmtPct(target.after.ramPct)} ngưỡng${target.n1 ? `; khi mất 1 host: CPU ${fmtPct(target.n1.cpuPct)}, RAM ${fmtPct(target.n1.ramPct)}` : ''}.`];
  } else if (canAbsorb.length) {
    sentence = `Có thể đặt vào ${canAbsorb[0].name}${canAbsorb.length > 1 ? ` và ${canAbsorb.length - 1} cluster khác` : ''}${split ? '; ' + split : '.'}`;
    points = [`Dưới 80 % ngưỡng, giữ N+1: ${canAbsorb.map(a => a.name).join(', ')}.`];
  } else if (hasClusters && buy) {
    sentence = `Không cluster nào hấp thụ được mà vẫn an toàn: cần ${buy}.`;
  } else {
    sentence = rec.headline;                                      // no inventory to compare with: the buy recommendation alone
  }
  if (ready !== 'ok' && buy) points.push(`Phương án mua host: ${SZ_READY[ready][2].toLowerCase()}.`);
  if (szPolicyDiffers(result.params)) points.unshift(`Tính theo overcommit CPU ${uiNumber(result.params.cpu_ratio, 1)}x · RAM ${uiNumber(result.params.ram_ratio, 1)}x, khác chính sách (${uiNumber(appState.policy.cpuOvercommitMax, 1)}x · ${uiNumber(appState.policy.ramOvercommitMax, 1)}x); mức của phương án so với chính sách ở bảng cấu hình host.`);
  if (rec.detail) points.push(rec.detail);
  if (rec.why) points.push(rec.why);
  if (result.costBasisNote) points.push(result.costBasisNote);   // why the options were not compared on cost (missing prices)
  const p = result.params;
  el.innerHTML = uiVerdict(level, `Sizing${p.environment ? ' · ' + p.environment : ''} · ${szNum(result.demand.vmCount)} VM`, sentence, points, 'Kết luận sizing');
}

/* "Hạ tầng hiện hữu có hấp thụ được không?" — one row per cluster; the chosen "Cluster đích" is highlighted and drives the verdict. */
function renderSizingAbsorb() {
  const box = $('#szAbsorb'), result = sizingState().result;
  if (!box || !result) return;
  const absorption = sizingAbsorptionRows(result.demand);
  const st = sizingState();
  const target = absorption.find(a => a.name === st.targetCluster) || null;
  const canAbsorb = absorption.filter(a => a.cls === 'ok' && (!a.n1 || a.n1.ok));
  renderSizingVerdict(result, target, canAbsorb, absorption.length > 0);
  if (!absorption.length) { box.innerHTML = ''; return; }
  const absorbRows = absorption.map(a => `
    <tr${a === target ? ' class="sz-target"' : ''}>
      <td><b>${esc(a.name)}</b><div class="muted-sub">${a.hostCount} host · ${a.before.poweredOnCount} VM bật</div></td>
      <td class="num" data-label="CPU % ngưỡng"><span>${fmtPct(a.before.cpuPct)} → <b>${fmtPct(a.after.cpuPct)}</b></span></td>
      <td class="num" data-label="RAM % ngưỡng"><span>${fmtPct(a.before.ramPct)} → <b>${fmtPct(a.after.ramPct)}</b></span></td>
      <td class="num" data-label="Khi mất 1 host"><span>${a.n1 ? `${fmtPct(a.n1.cpuPct)} / ${fmtPct(a.n1.ramPct)} ${uiN1Pill(a.n1)}` : '—'}</span></td>
      <td data-label="Kết luận" data-fold-keep><span>${a.cls === 'na' ? uiTag(SIZING_ABSORB_LABEL.na) : `${uiLevelPill(a.cls)}<span class="muted-sub">${esc(SIZING_ABSORB_LABEL[a.cls])}</span>`}</span></td>
    </tr>`).join('');
  box.innerHTML = `
    <div class="sz-section-title">Hạ tầng hiện hữu có hấp thụ được không?</div>
    <p class="panel-sub">Giả định đưa toàn bộ nhu cầu (sau tăng trưởng) vào từng cluster đang có; % tính theo ngưỡng overcommit của chính sách hiện hành (${appState.policy.cpuOvercommitMax}x CPU · ${appState.policy.ramOvercommitMax}x RAM).</p>
    <label class="planning-field sz-target-pick">Cluster đích
      <select id="szTargetCluster">${sizingClusterOptions(absorption, 'Chưa chọn — xem tất cả cluster')}</select>
    </label>
    <details class="rpt-opts"${matchMedia('(max-width: 599px)').matches ? '' : ' open'}><summary>Bảng theo cluster (${absorption.length} cluster)</summary>
    <div class="table-scroll"><table class="data-table sz-compare table-stack" data-fold="3">
      <thead><tr><th>Cluster</th><th>CPU % ngưỡng (trước → sau)</th><th>RAM % ngưỡng (trước → sau)</th><th>Khi mất 1 host (CPU / RAM)</th><th>Kết luận</th></tr></thead>
      <tbody>${absorbRows}</tbody>
    </table></div></details>`;
  const sel = $('#szTargetCluster');
  sel.value = target ? target.name : '';
  sel.addEventListener('change', e => setSizingTargetCluster(e.target.value));
}

/* One "Cluster đích" for the result and the PDF's "Cluster tiếp nhận": choosing it in either place updates the other. */
function setSizingTargetCluster(name) {
  sizingState().targetCluster = name || '';
  const pdf = $('#szPdfCluster');
  if (pdf && pdf.value !== sizingState().targetCluster) pdf.value = sizingState().targetCluster;
  renderSizingAbsorb();
}

/* ---------- Advisory: findings, charts, roadmap ---------- */
const SZ_SEV = { critical: ['crit', 'VƯỢT NGƯỠNG'], warning: ['warn', 'THEO DÕI'], ok: ['ok', 'AN TOÀN'] };   // MASTER §3; info = neutral tag
const szSevPill = (sev) => (SZ_SEV[sev] ? uiPill(...SZ_SEV[sev]) : uiTag('Lưu ý'));
const SZ_READY = { ok: ['ok', 'AN TOÀN', 'Sẵn sàng triển khai'], warn: ['warn', 'THEO DÕI', 'Triển khai được · cần lưu ý'], crit: ['crit', 'VƯỢT NGƯỠNG', 'Cần xử lý rủi ro trước'] };
const szMoneyShort = (v) => {
  if (v === null || v === undefined || !isFinite(v)) return '—';
  if (Math.abs(v) >= 1e9) return `${(v / 1e9).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} tỷ`;
  if (Math.abs(v) >= 1e6) return `${(v / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 0 })} tr`;
  return Number(v).toLocaleString('vi-VN');
};

function sizingCapacitySegments(best, d, p) {
  const n = best.hostsTotal, red = best.redundancy, nFail = best.failure.hostsLeft;
  const util = Math.max(0.05, Math.min(1, p.max_util_pct / 100));
  const ph = best.perHost, prof = best.profile;
  const mk = (total, usableHost, req, planned) => [
    ['Yêu cầu dự án', req], ['Dự phòng tăng trưởng', planned - req], ['Còn trống', Math.max(0, usableHost * nFail * util - planned)],
    [`Vùng an toàn ${100 - p.max_util_pct}\u00a0%`, usableHost * nFail * (1 - util)], [`Dự phòng N+${red}`, usableHost * red], ['Hypervisor', Math.max(0, total - usableHost * n)],
  ];
  return {
    cpu: mk(prof.cores * Math.max(1, p.ht_factor) * p.cpu_ratio * n, ph.logicalCpu * p.cpu_ratio, d.vcpu, d.vcpuPlanned),
    ram: mk(prof.ramGB * p.ram_ratio * n, ph.usableRamGB * p.ram_ratio, d.ramGB, d.ramPlannedGB),
  };
}

function sizingAdvisoryHtml(result) {
  const a = result.analysis;
  if (!a) return '';
  const best = result.recommendedIndex != null ? result.results[result.recommendedIndex] : null;
  const wl = a.workload;
  const anyCost = result.results.some(r => r.advisory && r.advisory.costs && r.advisory.costs.tco);
  const [rcls, , rtxt] = SZ_READY[a.readiness] || SZ_READY.ok;
  const fc = a.findingCounts || {};
  const costTiles = best && best.advisory.costs.tco ? `
      <div class="kpi-cell"><div class="kpi-l">TCO ${best.advisory.costs.years} năm (đề xuất)</div><div class="kpi-v">${szMoneyShort(best.advisory.costs.tco)}</div><div class="kpi-s">phần cứng ${szMoneyShort(best.advisory.costs.hardware)} · bảo hành ${szMoneyShort(best.advisory.costs.warranty)} · license ${szMoneyShort(best.advisory.costs.license)}</div></div>
      <div class="kpi-cell"><div class="kpi-l">Chi phí / VM / tháng</div><div class="kpi-v">${szMoneyShort(best.advisory.costs.perVmMonth)}</div><div class="kpi-s">/ VM: ${szMoneyShort(best.advisory.costs.perVm)} · / vCPU: ${szMoneyShort(best.advisory.costs.perVcpu)}</div></div>` : '';
  const insightTiles = best ? `
    <div class="kpi-strip sz-kpis">
      <div class="kpi-cell"><div class="kpi-l">Đặc tính workload</div><div class="kpi-v">${szNum(wl.ramPerVcpu, 1)} GB/vCPU</div><div class="kpi-s">${esc(wl.characterLabel)}</div></div>
      <div class="kpi-cell"><div class="kpi-l">Dư địa tăng trưởng thêm</div><div class="kpi-v">${best.advisory.runway.extraGrowthPct == null ? '—' : '+' + szNum(Math.max(0, best.advisory.runway.extraGrowthPct)) + '\u00a0%'}</div><div class="kpi-s">ngoài +${szNum(result.params.growth_pct)}\u00a0% đã dự phòng, vẫn giữ N+${best.redundancy}</div></div>
      <div class="kpi-cell"><div class="kpi-l">License theo core</div><div class="kpi-v">${szNum(best.advisory.license.coresTotal)} core</div><div class="kpi-s">${szNum(best.advisory.license.coresPerHost)}/host${best.advisory.license.paddedCores ? ` · ${szNum(best.advisory.license.paddedCores)} core trả thừa` : ''}</div></div>
      <div class="kpi-cell"><div class="kpi-l">Cần mở rộng</div><div class="kpi-v">${a.projection && a.projection.expandYear != null ? 'Năm ' + a.projection.expandYear : 'Không'}</div><div class="kpi-s">trong ${a.projection ? a.projection.years : '—'} năm · tăng ${szNum(result.params.annual_growth_pct)}\u00a0%/năm</div></div>
      ${costTiles}
    </div>` : '';

  const findings = (a.findings || []).map(f => {
    return `<div class="sz-finding ${f.severity}"><div>${szSevPill(f.severity)}<div class="sz-f-area">${esc(f.area)}</div></div>
      <div><div class="sz-f-title">${esc(f.title)}</div><div class="sz-f-detail">${esc(f.detail)}</div></div>
      <div><b>Khuyến nghị:</b> ${esc(f.action)}</div></div>`;
  }).join('');
  const steps = (a.nextSteps || []).map(st => `<div class="sz-step"><span class="muted-sub">${esc(st.when)}</span><b>${esc(st.phase)}</b>${esc(st.what)}</div>`).join('');
  const sensOpts = [['growth', 'Dự phòng tăng trưởng'], ['cpuRatio', 'Overcommit CPU mục tiêu'], ['maxUtil', 'Mức dùng tối đa / host']]
    .map(([k, l]) => `<option value="${k}" ${sizingState().sensKey === k ? 'selected' : ''}>${l}</option>`).join('');

  return `
    <div class="sz-section-title">Phân tích tư vấn</div>
    <div class="sz-readiness">${uiLevelPill(rcls)}<span class="muted-sub">${esc(rtxt)} · ${fc.critical || 0} vượt ngưỡng · ${fc.warning || 0} theo dõi · ${fc.info || 0} lưu ý · ${fc.ok || 0} đạt</span></div>
    ${insightTiles}
    <details class="sz-charts-fold" id="szChartsFold"><summary>Biểu đồ phân tích chi tiết</summary>
    <div class="sz-chart-grid three">
      <div class="sz-chart"><div class="sz-chart-title">Phân bố kích thước VM</div><div class="sz-chart-sub">Số VM theo nhóm T-shirt size.</div><div class="chart-wrap"><canvas id="szChartSizes"></canvas></div></div>
      <div class="sz-chart"><div class="sz-chart-title">Nhóm VM chiếm tài nguyên lớn nhất</div><div class="sz-chart-sub">% tổng vCPU / RAM của dự án; ${wl.paretoLines} nhóm chiếm 80\u00a0% RAM.</div><div class="chart-wrap"><canvas id="szChartTop"></canvas></div></div>
      <div class="sz-chart"><div class="sz-chart-title">Từ yêu cầu đến năng lực lắp đặt</div><div class="sz-chart-sub">RAM (GB): yêu cầu → tăng trưởng → headroom → lắp đặt.</div><div class="chart-wrap"><canvas id="szChartWaterfall"></canvas></div></div>
    </div>
    <div class="sz-chart-grid">
      <div class="sz-chart"><div class="sz-chart-title">Số host theo từng ràng buộc</div><div class="sz-chart-sub">Host cần theo CPU, theo RAM và tổng gồm N+x cho mỗi cấu hình.</div><div class="chart-wrap"><canvas id="szChartHosts"></canvas></div></div>
      <div class="sz-chart"><div class="sz-chart-title">Bảng điểm đa tiêu chí</div><div class="sz-chart-sub">0–100, cao = tốt; tối đa 3 cấu hình, đề xuất đứng trước.</div><div class="chart-wrap sz-scores"><canvas id="szChartScores"></canvas></div>${sizingScoreTable(result)}</div>
    </div>
    ${best ? `<div class="sz-chart-grid">
      <div class="sz-chart"><div class="sz-chart-title">Phân bổ năng lực cluster đề xuất</div><div class="sz-chart-sub">${esc(best.profile.name)} × ${best.hostsTotal}: năng lực ở overcommit mục tiêu được dùng vào đâu.</div><div class="chart-wrap"><canvas id="szChartAlloc"></canvas></div></div>
      <div class="sz-chart"><div class="sz-chart-title">Dự báo nhu cầu host theo năm</div><div class="sz-chart-sub">Tăng trưởng ${szNum(result.params.annual_growth_pct)}\u00a0%/năm; đường đứt = số host đề xuất lắp đặt.</div><div class="chart-wrap"><canvas id="szChartProjection"></canvas></div></div>
    </div>
    <div class="sz-chart-grid">
      <div class="sz-chart"><div class="panel-head panel-head-tight"><div><div class="sz-chart-title">Phân tích độ nhạy</div><div class="sz-chart-sub">Số host của từng cấu hình khi một giả định thay đổi.</div></div>
        <select id="szSensKey" class="btn-sm">${sensOpts}</select></div><div class="chart-wrap"><canvas id="szChartSens"></canvas></div></div>
      ${anyCost ? `<div class="sz-chart"><div class="sz-chart-title">TCO ${best.advisory.costs.years} năm theo phương án</div><div class="sz-chart-sub">Phần cứng + gia hạn bảo hành + license.</div><div class="chart-wrap"><canvas id="szChartCost"></canvas></div></div>`
        : `<div class="sz-chart"><div class="sz-chart-title">Chi phí</div><div class="sz-chart-sub">Nhập đơn giá host và/hoặc đơn giá license / core để xem TCO, chi phí / VM / tháng và so sánh chi phí giữa các phương án.</div></div>`}
    </div>` : ''}
    </details>
    ${sizingTcoHtml(best)}
    <details class="sz-charts-fold"><summary>Rủi ro &amp; khuyến nghị (${(a.findings || []).length})</summary>
    <div class="sz-findings">${findings || uiNote('Không có nhận định.')}</div></details>
    ${steps ? `<details class="sz-charts-fold"><summary>Lộ trình triển khai đề xuất (${a.nextSteps.length})</summary><div class="sz-steps">${steps}</div></details>` : ''}`;
}

/* The recommended profile, unless its hosts cannot hold the largest VM in one NUMA node (same rule as the "Đề xuất" tag of the table). */
const szNoFit = (r) => !!r?.advisory?.numa?.noFit?.length;
const szPicked = (r) => r.recommended && !szNoFit(r);
/* Profiles with a score, the recommended one first, then by rank. */
const szScored = (rows) => rows.filter(r => r.advisory && r.advisory.scores).sort((x, y) => szPicked(y) - szPicked(x) || (x.rank || 99) - (y.rank || 99));
const szScoreName = (r) => `${r.profile.name}${szPicked(r) ? ' ★' : ''} (${szNum(r.advisory.scoreTotal)})`;
/* Every scored profile × criterion (the chart shows the first 3). */
function sizingScoreTable(result) {
  const axes = result.analysis.scoreAxes || [], rows = szScored(result.results);
  return !rows.length ? '' : `<details class="chart-table"><summary>Xem bảng (${rows.length} cấu hình)</summary><div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th scope="col">Cấu hình</th>${
    axes.map(x => `<th scope="col" class="num">${esc(x.label)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr><th scope="row">${esc(szScoreName(r))}</th>${
    axes.map(x => `<td class="num">${szNum(+r.advisory.scores[x.key].toFixed(0))}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
}

function sizingTcoHtml(best) {
  const c = best && best.advisory && best.advisory.costs;
  if (!c || !c.tco || !c.yearly || !c.yearly.length) return '';
  const m = v => (v == null ? '—' : szMoneyShort(v));
  const z = v => (v == null ? uiTag('chưa nhập') : (v ? szMoneyShort(v) : '<span class="sz-muted">–</span>'));
  const ys = c.yearly;
  const head = `<tr><th>Thành phần</th>${ys.map(y => `<th>Năm ${y.year}</th>`).join('')}<th class="sum">Tổng ${c.years} năm</th></tr>`;
  const row = (label, cells, total, cls = '') => `<tr class="${cls}"><td>${label}</td>${cells.join('')}<td class="sum">${total}</td></tr>`;
  const rows = [
    row('Phần cứng', ys.map(y => `<td>${y.hardware == null ? '—' : z(y.hardware)}</td>`), m(c.hardware)),
    row('License', ys.map(y => `<td>${y.license == null ? '—' : z(y.license)}</td>`), m(c.license)),
    row(`Dịch vụ bảo hành HW<div class="muted-sub">${c.warrantyIncludedYears} năm đầu đã gồm trong giá HW</div>`,
      ys.map(y => `<td>${y.inWarranty ? '<span class="sz-muted">Đã gồm</span>' : z(y.warranty)}</td>`), m(c.warranty || 0)),
    row('Tổng theo năm', ys.map(y => `<td>${m(y.total)}</td>`), m(c.tco), 'total'),
    row('<span class="muted-sub">Lũy kế</span>', ys.map(y => `<td><span class="sz-muted">${m(y.cumulative)}</span></td>`), '', 'cum'),
  ].join('');
  const miss = (c.warrantyMissingYears || []).length
    ? `<p class="logo-upload-hint">Chưa nhập chi phí gia hạn bảo hành năm ${c.warrantyMissingYears.join(', ')} — nhập ở nhóm “Tư vấn &amp; chi phí” để TCO đầy đủ.</p>` : '';
  return `<details class="sz-charts-fold"><summary>Chi phí &amp; TCO ${c.years} năm — phương án đề xuất</summary>
    <div class="sz-chart-grid sz-tco-grid">
      <div class="sz-chart"><div class="sz-chart-title">Chi phí theo năm và lũy kế</div>
        <div class="sz-chart-sub">Năm 1 mua phần cứng (gồm bảo hành ${c.warrantyIncludedYears} năm); các năm sau: gia hạn bảo hành + license.</div>
        <div class="chart-wrap"><canvas id="szChartTcoYear"></canvas></div></div>
      <div class="sz-chart"><div class="sz-chart-title">Bảng TCO theo năm</div>
        <div class="table-scroll"><table class="sz-tco-table"><thead>${head}</thead><tbody>${rows}</tbody></table></div>${miss}</div>
    </div></details>`;
}

function renderSizingCharts(result) {
  ['szSizes', 'szTop', 'szWaterfall', 'szHosts', 'szScores', 'szAlloc', 'szProjection', 'szSens', 'szCost', 'szTcoYear'].forEach(destroyChart);
  if (!result.analysis) return;
  const c = chartPalette();
  const a = result.analysis;
  const d = result.demand;
  const p = result.params;
  const best = result.recommendedIndex != null ? result.results[result.recommendedIndex] : null;
  const rows = result.results.slice().sort((x, y) => (x.rank || 99) - (y.rank || 99));
  const scales = (extra = {}) => ({ x: { ticks: { color: c.muted }, grid: { color: c.divider }, ...(extra.x || {}) }, y: { beginAtZero: true, ticks: { color: c.muted }, grid: { color: c.divider }, ...(extra.y || {}) } });
  const legend = { labels: { color: c.text, boxWidth: 12 } };
  const mk = (key, id, cfg) => { const el = document.getElementById(id); if (el) appState.charts[key] = uiChart(el, cfg); };

  const buckets = a.workload.sizeBuckets.filter(b => b.count);
  mk('szSizes', 'szChartSizes', { type: 'bar', plugins: [uiBarLabels(buckets.map(b => uiNumber(b.count)), c.text)],
    data: { labels: buckets.map(b => b.label), datasets: [{ label: 'Số VM', data: buckets.map(b => b.count), backgroundColor: c.series[0], borderRadius: 3, maxBarThickness: 28 }] },
    options: { indexAxis: 'y', maintainAspectRatio: false, layout: { padding: { right: 32 } }, plugins: { legend: { display: false } }, scales: scales({ x: { beginAtZero: true, ticks: { color: c.muted, precision: 0 } }, y: { ticks: { color: c.text }, grid: { display: false } } }) } });

  const top = a.workload.topGroups.slice(0, 8);
  mk('szTop', 'szChartTop', { type: 'bar',
    data: { labels: top.map(g => g.name), datasets: [
      { label: '% vCPU', data: top.map(g => +g.vcpuShare.toFixed(1)), backgroundColor: c.series[0], borderRadius: 3 },
      { label: '% RAM', data: top.map(g => +g.ramShare.toFixed(1)), backgroundColor: c.series[1], borderRadius: 3 }] },
    options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend }, scales: scales({ x: { ticks: { color: c.muted, callback: v => v + '\u00a0%' } } }) } });

  // Floating-bar waterfall (RAM)
  const steps = a.waterfall.ram;
  let prev = 0;
  const wfData = steps.map((st, i) => { const last = i === steps.length - 1; const v = (i === 0 || last) ? [0, st.value] : [Math.min(prev, st.value), Math.max(prev, st.value)]; prev = st.value; return v; });
  mk('szWaterfall', 'szChartWaterfall', { type: 'bar',
    data: { labels: steps.map(st => st.label), datasets: [{ label: 'GB RAM', data: wfData, borderRadius: 3,
      backgroundColor: steps.map((_, i) => i === 0 ? c.series[0] : i === steps.length - 1 ? c.deep : c.series[1]) }] },   // start · added steps · total — no status colour (MASTER §8)
    options: { maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => { const [lo, hi] = ctx.raw; const i = ctx.dataIndex; return (i === 0 || i === steps.length - 1) ? `${szGB(hi)}` : `+${szGB(hi - lo)} → ${szGB(steps[i].value)}`; } } } }, scales: scales() } });

  mk('szHosts', 'szChartHosts', { type: 'bar',
    data: { labels: rows.map(r => r.profile.name), datasets: [
      { label: 'Theo CPU', data: rows.map(r => r.hostsForCpu), backgroundColor: c.series[0], borderRadius: 4 },
      { label: 'Theo RAM', data: rows.map(r => r.hostsForRam), backgroundColor: c.series[1], borderRadius: 4 },
      { label: 'Tổng (gồm N+x)', data: rows.map(r => r.hostsTotal), backgroundColor: c.other, borderRadius: 4 }] },
    options: { maintainAspectRatio: false, plugins: { legend }, scales: scales({ y: { ticks: { color: c.muted, precision: 0 } } }) } });

  const axes = a.scoreAxes || [];
  mk('szScores', 'szChartScores', { type: 'bar',
    data: { labels: axes.map(x => x.label), datasets: szScored(rows).slice(0, 3).map((r, i) => ({ label: szScoreName(r), data: axes.map(x => +r.advisory.scores[x.key].toFixed(0)),
      backgroundColor: chartSeriesColor(i, c), borderRadius: 3 })) },
    options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { ...legend, position: 'bottom' }, icoDataTable: false },      // the table beside it lists every profile
      scales: scales({ x: { min: 0, max: 100, ticks: { color: c.muted, stepSize: 25 } }, y: { ticks: { color: c.text }, grid: { display: false } } }) } });

  if (best) {
    const seg = sizingCapacitySegments(best, d, p);
    // Parts of one whole: demand (2 tones of s1), free room (s2), reserves in grey tones — 3 hues max (MASTER §8).
    const segColors = [c.series[0], c.seq[1], c.series[1], c.other, chartAlpha(c.other, 0.6), chartAlpha(c.other, 0.3)];
    const pct = (arr) => { const t = arr.reduce((s, x) => s + Math.max(0, x[1]), 0) || 1; return arr.map(x => +(Math.max(0, x[1]) / t * 100).toFixed(1)); };
    const cpuPct = pct(seg.cpu), ramPct = pct(seg.ram);
    mk('szAlloc', 'szChartAlloc', { type: 'bar',
      data: { labels: ['CPU', 'RAM'], datasets: seg.cpu.map((s, i) => ({ label: s[0], data: [cpuPct[i], ramPct[i]], backgroundColor: segColors[i] })) },
      options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { ...legend, position: 'bottom' }, tooltip: { callbacks: { label: ctx => `${ctx.dataset.label}: ${ctx.raw}\u00a0%` } } },
        scales: { x: { stacked: true, max: 100, ticks: { color: c.muted, callback: v => v + '\u00a0%' }, grid: { color: c.divider } }, y: { stacked: true, ticks: { color: c.text }, grid: { display: false } } } } });

    const pr = a.projection;
    if (pr) {
      mk('szProjection', 'szChartProjection', { type: 'bar',
        data: { labels: pr.points.map(pt => pt.year === 0 ? 'Hiện tại' : `Năm ${pt.year}`), datasets: [
          { type: 'line', label: `Đã lắp (${pr.installed})`, data: pr.points.map(() => pr.installed), borderColor: c.other, borderDash: [6, 4], pointRadius: 0, borderWidth: 2 },
          // red only where the data IS a status: the year needs more hosts than installed
          { label: 'Host cần', data: pr.points.map(pt => pt.hosts), backgroundColor: pr.points.map(pt => pt.hosts > pr.installed ? c.crit : c.series[0]), borderRadius: 4 }] },
        options: { maintainAspectRatio: false, plugins: { legend, tooltip: { callbacks: { afterLabel: ctx => ctx.datasetIndex === 1 ? `Tải +${szNum(pr.points[ctx.dataIndex].growthPct)}\u00a0% so với hiện tại` : '' } } },
          scales: scales({ y: { ticks: { color: c.muted, precision: 0 } } }) } });
    }

    const drawSens = () => {
      destroyChart('szSens');
      const key = sizingState().sensKey || 'growth';
      const sw = a.sensitivity && a.sensitivity[key];
      if (!sw) return;
      const fmt = key === 'cpuRatio' ? (x => `${x}x`) : (x => `${x}\u00a0%`);
      mk('szSens', 'szChartSens', { type: 'line',
        data: { labels: sw.x.map(fmt), datasets: sw.series.map((s, i) => ({ label: s.name, data: s.hosts, borderColor: chartSeriesColor(i, c), backgroundColor: chartSeriesColor(i, c), borderWidth: i < c.series.length ? 2 : 1.25, stepped: false, tension: 0, pointRadius: sw.x.map(x => x === sw.current ? 5 : 2.5) })) },
        options: { maintainAspectRatio: false, plugins: { legend, tooltip: { callbacks: { title: items => `${items[0].label}${sw.x[items[0].dataIndex] === sw.current ? ' (hiện tại)' : ''}` } } },
          scales: scales({ y: { ticks: { color: c.muted, precision: 0 }, title: { display: true, text: 'host', color: c.muted } } }) } });
    };
    drawSens();
    const sel = $('#szSensKey');
    if (sel) sel.addEventListener('change', () => { sizingState().sensKey = sel.value; drawSens(); });

    const anyHw = rows.some(r => !r.suggested && r.advisory.costs.hardware != null);
    const costRows = rows.filter(r => r.advisory.costs.tco && !(anyHw && r.advisory.costs.hardware == null));
    if (costRows.length) {
      mk('szCost', 'szChartCost', { type: 'bar',
        data: { labels: costRows.map(r => r.profile.name + (r.recommended ? ' ★' : '')), datasets: [
          { label: 'Phần cứng', data: costRows.map(r => r.advisory.costs.hardware || 0), backgroundColor: c.series[0], borderRadius: 3 },
          { label: 'Gia hạn bảo hành', data: costRows.map(r => r.advisory.costs.warranty || 0), backgroundColor: c.series[2], borderRadius: 3 },
          { label: `License ${costRows[0].advisory.costs.years} năm`, data: costRows.map(r => r.advisory.costs.license || 0), backgroundColor: c.series[1], borderRadius: 3 }] },
        options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend, tooltip: { callbacks: { label: ctx => `${ctx.dataset.label}: ${szMoney(ctx.raw)}`, footer: items => `TCO: ${szMoney(costRows[items[0].dataIndex].advisory.costs.tco)}` } } },
          scales: { x: { stacked: true, ticks: { color: c.muted, callback: v => szMoneyShort(v) }, grid: { color: c.divider } }, y: { stacked: true, ticks: { color: c.text }, grid: { display: false } } } } });
    }
    const bc = best.advisory.costs;
    if (bc && bc.tco && bc.yearly && bc.yearly.length) {
      const ys = bc.yearly;
      mk('szTcoYear', 'szChartTcoYear', { type: 'bar',
        data: { labels: ys.map(y => `Năm ${y.year}`), datasets: [
          { label: 'Phần cứng', data: ys.map(y => y.hardware || 0), backgroundColor: c.series[0], stack: 's' },
          { label: 'License', data: ys.map(y => y.license || 0), backgroundColor: c.series[1], stack: 's' },
          { label: 'Dịch vụ bảo hành HW', data: ys.map(y => y.warranty || 0), backgroundColor: c.series[2], stack: 's' }] },
        // one Y axis (MASTER §8): the running total moves from a 2nd axis to the tooltip footer
        options: { maintainAspectRatio: false, plugins: { legend, tooltip: { callbacks: { label: ctx => `${ctx.dataset.label}: ${szMoney(ctx.raw)}`,
          footer: items => `Lũy kế đến năm ${ys[items[0].dataIndex].year}: ${szMoney(ys[items[0].dataIndex].cumulative)}` } } },
          scales: { x: { stacked: true, ticks: { color: c.muted }, grid: { display: false } },
            y: { stacked: true, beginAtZero: true, ticks: { color: c.muted, callback: v => szMoneyShort(v) }, grid: { color: c.divider } } } } });
    }
  }
}

