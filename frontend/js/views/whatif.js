/* =========================================================
   views/whatif.js — What-if: kịch bản mẫu, thêm / nâng cấp host, thêm VM, lịch sử mô phỏng.
   Reads the capacity model in core.js (buildCapacityModel, buildClusterRows, buildHostRows,
   buildComplianceFindings, …); the maths stays in core.js so it keeps matching capacity.py.
   ========================================================= */

/* =========================================================
   What-if Simulation
   ========================================================= */

const SCENARIO_TEMPLATES = [
  { id:'peakSeason', title:'Mùa cao điểm', desc:'Tăng tải VM 30\u00a0% (vCPU & RAM) để mô phỏng cao điểm kinh doanh.' },
  { id:'drDrill', title:'Diễn tập DR', desc:'Bật toàn bộ VM đang tắt để mô phỏng kích hoạt DR site.' },
  { id:'lostHost', title:'Mất 1 host', desc:'Loại bỏ host lớn nhất khỏi cluster để kiểm tra khả năng chịu lỗi N+1.' },
  { id:'migration', title:'Di chuyển VM', desc:'Di chuyển 30\u00a0% VM từ cluster tải cao nhất sang cluster tải thấp nhất.' },
  { id:'costOpt', title:'Tối ưu chi phí', desc:'Thu hồi toàn bộ VM idle / tắt lâu để giải phóng tài nguyên.' },
  { id:'expansion', title:'Kế hoạch mở rộng', desc:'Thêm 1 host mới (trung bình cấu hình hiện có) vào cluster mục tiêu.' },
  { id:'hostUpgrade', title:'Nâng cấp host', desc:'Nâng cấp tại chỗ toàn bộ host hiện hữu: RAM ×2, CPU cores giữ nguyên (so sánh với phương án mua host mới).' },
  { id:'upgradeAndExpand', title:'Nâng cấp + mở rộng', desc:'Kết hợp: RAM ×2 cho host hiện hữu và thêm 1 host mới (cấu hình bằng host lớn nhất sau nâng cấp).' }
];

// The scenarios work on one (vCenter, cluster) pair: `cluster` below is the cluster name, appState.whatif.vc its vCenter.
function currentWhatifCluster() {
  if (!appState.whatif.cluster) {
    const g = buildClusterGroups()[0];
    if (g) { appState.whatif.cluster = g.name; appState.whatif.vc = g.vcenterKey; }
  }
  return appState.whatif.cluster || null;
}

function inCluster(r, name, vc = appState.whatif.vc || '') {
  return r.cluster === name && (r.vcenterKey || '') === vc;
}

/* A model remembers the rows it was built from, so the N+1 check of a result can rerun it without one host. */
const wiInputs = new WeakMap();
function wiModel(hosts, vms) {
  const m = buildCapacityModel(hosts, vms);
  wiInputs.set(m, { hosts, vms });
  return m;
}

function baseModelForCluster(clusterName) {
  return wiModel(appState.hosts.filter(h => inCluster(h, clusterName)), appState.vms.filter(v => inCluster(v, clusterName)));
}

/* Lose the biggest host (core.js haHeadroomOf, same rule as capacity.evaluate_ha_headroom); one host left = not protected. */
function wiN1(model) {
  const { hosts, vms } = wiInputs.get(model);
  const h = haHeadroomOf(hosts, vms);
  return h.eligible ? { cpuPct: h.cpuPctAfter, ramPct: h.ramPctAfter, ok: h.survives, host: h.largestHost } : { cpuPct: NaN, ramPct: NaN, ok: false, host: null };
}

function modelWithOverrides(clusterName, overrides) {
  const vcenterKey = appState.whatif.vc || '';
  const stamp = (rows) => rows && rows.map(r => ({ vcenterKey, ...r }));      // simulated rows belong to the chosen vCenter
  const eff = getEffectiveData({ ...overrides, addHosts: stamp(overrides.addHosts), addVms: stamp(overrides.addVms) });
  return wiModel(eff.hosts.filter(h => inCluster(h, clusterName)), eff.vms.filter(v => inCluster(v, clusterName)));
}

function deltaBadge(before, after, higherIsWorse = true) {
  const delta = after - before;
  // flat only when the two figures on screen are the same: 0,3x → 0,2x is a change even when the raw gap is tiny
  if (!isFinite(delta) || fmtNum(before, 1) === fmtNum(after, 1)) return `<span class="delta-badge delta-flat">±0</span>`;
  const worse = higherIsWorse ? delta > 0 : delta < 0;
  const shown = Math.sign(delta) * Math.max(0.1, Math.abs(delta));
  return `<span class="delta-badge ${worse ? 'delta-up' : 'delta-down'}">${delta >= 0 ? '+' : ''}${fmtNum(shown, 1)}</span>`;
}

const wiUnit = (v, unit) => unit === '%' ? fmtPct(v) : `${fmtNum(v, 1)}${unit === 'x' ? '×' : unit}`;

function renderCompareBlock(label, before, after, unit, higherIsWorse = true) {
  return `
    <div class="metric-row">
      <span>${esc(label)}</span>
      <span class="mono">${wiUnit(before, unit)} → ${wiUnit(after, unit)} ${deltaBadge(before, after, higherIsWorse)}</span>
    </div>`;
}

function renderSingleBlock(label, value, unit) {
  return `
    <div class="metric-row">
      <span>${esc(label)}</span>
      <span class="mono">${wiUnit(value, unit)}</span>
    </div>`;
}

/* "Mất 1 host" is its own question: the cluster after the loss, one sentence. */
function lossInsight(clusterName, after) {
  const s = cpuRamStatus(after.cpuPct, after.ramPct).cls;
  return `Cluster ${clusterName} mất host lớn nhất: RAM ${fmtPct(after.ramPct)}, CPU ${fmtPct(after.cpuPct)} ngưỡng${s === 'ok' ? ', vẫn chạy được.' : s === 'crit' ? ', không đủ chỗ cho mọi VM.' : ', sát ngưỡng.'}`;
}

function buildInsight(clusterName, before, after, n1) {
  // CPU%/RAM% đã tính theo overcommit ratio / ngưỡng overcommit nên dùng ngưỡng cố định 80%/100%.
  const worstAfter = cpuRamStatus(after.cpuPct, after.ramPct), was = cpuRamStatus(before.cpuPct, before.ramPct);
  const better = was.cls !== worstAfter.cls && uiWorst(was.cls, worstAfter.cls) === was.cls;
  let msg = `Cluster ${clusterName}: `;
  if (n1 && !n1.ok) return msg + (n1.host ? `không chịu được mất 1 host (mất ${n1.host}: RAM ${fmtPct(n1.ramPct)}, CPU ${fmtPct(n1.cpuPct)} ngưỡng). Cần thêm host trước khi triển khai.` : 'chỉ có 1 host, mất host này là mất toàn bộ. Cần thêm host trước khi triển khai.');
  const n1Soft = n1 && uiN1Status(n1).cls !== 'ok';
  if (worstAfter.cls === 'ok' && n1Soft) msg += `đủ sức chứa khi chạy bình thường, nhưng mất 1 host thì RAM ${fmtPct(n1.ramPct)}, CPU ${fmtPct(n1.cpuPct)} ngưỡng.`;
  else if (better) msg += `sau thay đổi từ ${uiLevelWord(was.cls)} về ${uiLevelWord(worstAfter.cls)}${worstAfter.cls === 'ok' ? ', còn dư năng lực.' : '; vẫn cần theo dõi tiếp.'}`;
  else if (worstAfter.cls === 'crit') msg += 'sau thay đổi sẽ VƯỢT NGƯỠNG năng lực — cần bổ sung tài nguyên trước khi triển khai.';
  else if (worstAfter.cls === 'bad') msg += 'sau thay đổi bước vào vùng CẢNH BÁO — nên có kế hoạch mở rộng trong ngắn hạn.';
  else if (worstAfter.cls === 'warn') msg += 'sau thay đổi ở mức THEO DÕI (từ 80 % ngưỡng), cần giám sát sát.';
  else msg += n1 ? 'sau thay đổi vẫn AN TOÀN, kể cả khi mất 1 host.' : 'sau thay đổi vẫn AN TOÀN với số host đang tính.';
  if (n1Soft && worstAfter.cls !== 'ok' && uiWorst(uiN1Status(n1).cls, worstAfter.cls) !== worstAfter.cls) msg += ` Mất 1 host thì lên ${uiLevelWord(uiN1Status(n1).cls)}: RAM ${fmtPct(n1.ramPct)}, CPU ${fmtPct(n1.cpuPct)} ngưỡng.`;
  if (after.cpuPct - before.cpuPct > 15) msg += ' CPU tăng đáng kể, là yếu tố cần ưu tiên theo dõi.';
  if (after.ramPct - before.ramPct > 15) msg += ' RAM tăng đáng kể, là yếu tố cần ưu tiên theo dõi.';
  return msg;
}

/* History lives in this browser tab: a reload keeps it, a row opens its result again. */
const SIM_HISTORY_KEY = 'ico.simHistory';
try { appState.simHistory = JSON.parse(sessionStorage.getItem(SIM_HISTORY_KEY) || '[]'); } catch (e) { appState.simHistory = []; }

const SIM_FORM_KEY = 'ico.simForm';
function wiSaveForm() {
  const w = appState.whatif, d = w.drafts;
  try { sessionStorage.setItem(SIM_FORM_KEY, JSON.stringify({ tab: w.tab, cluster: w.cluster, vc: w.vc, drafts: d }, (k, v) => v instanceof Set ? [...v] : v)); } catch (e) { /* private mode / full */ }
}
function wiRestoreForm() {
  try {
    const s = JSON.parse(sessionStorage.getItem(SIM_FORM_KEY) || 'null');
    if (!s) return;
    if (s.drafts.upgrade && s.drafts.upgrade.selected) s.drafts.upgrade.selected = new Set(s.drafts.upgrade.selected);
    Object.assign(appState.whatif.drafts, s.drafts);
    Object.assign(appState.whatif, { tab: s.tab, cluster: s.cluster, vc: s.vc });
  } catch (e) { /* stale shape: defaults */ }
}
['input', 'change', 'click'].forEach(k => document.addEventListener(k, (e) => { if (e.target.closest && e.target.closest('#viewWhatif')) setTimeout(wiSaveForm); }, true));

/* Enter in a box of a simulation form (here, the projection, licence what-if, outage assumptions) runs it. */
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter' || e.isComposing || !e.target.matches?.('input:not([type="checkbox"])')) return;
  const run = [['#simFormArea', '#simFormArea .btn-primary'], ['#planForm', '#btnPlanPreview'], ['#licBody .sim-form-grid', '[data-lic-action="whatif-run"]'], ['#outAssume', '[data-out-run]']]
    .find(([area]) => e.target.closest(area));
  if (run) { e.preventDefault(); $(run[1])?.click(); }
});

/* A shown result belongs to the cluster and boxes it was computed from (a template ignores the boxes; a history entry is never "stale"). */
let wiSig = null;
const wiSignature = (form) => () => JSON.stringify([appState.whatif.vc || '', appState.whatif.cluster,
  form ? $$('#simFormArea input, #simFormArea select').map(e => e.type === 'checkbox' ? e.checked : e.value) : null]);
function wiMarkStale() {
  if (!$('#simResultArea').classList.contains('hidden')) uiStale($('#simResultArea'), !!wiSig && wiSig.read() !== wiSig.value, wiSig ? wiSig.action : '');
}
['input', 'change', 'click'].forEach(k => document.addEventListener(k, (e) => { if (e.target.closest && e.target.closest('#simFormArea, #whatifClusterSelect')) setTimeout(wiMarkStale); }, true));      // capture: a redraw detaches the clicked button

function showSimResult(html, read, action = 'Chạy mô phỏng') {
  wiSig = read ? { read, value: read(), action } : null;
  const area = $('#simResultArea');
  area.classList.remove('plan-stale');
  area.innerHTML = html;
  area.classList.remove('hidden');
  area.setAttribute('aria-live', 'polite');
  refreshIcons();
  uiFocusDetail(area.querySelector('.verdict h2') || area);
  area.scrollIntoView({ block: 'nearest' });
}

/* Before → after of one cluster; n1b / n1a = the "lose 1 host" check of both sides (null = not shown). */
function wiCompare(before, after, n1b, n1a) {
  const n1Row = (n) => n ? `<div class="metric-row"><span>Khi mất 1 host (N+1)</span><span>${uiN1Pill(n)}</span></div>
        <div class="metric-row"><span>CPU / RAM khi đó</span><span class="mono">${fmtPct(n.cpuPct)} / ${fmtPct(n.ramPct)}</span></div>` : '';
  const stor = appState.policy.includeStorage;
  return `<div class="compare-grid">
      <div class="compare-col">
        <h5>Trước</h5>
        ${renderSingleBlock('CPU %', before.cpuPct, '%')}
        ${renderSingleBlock('RAM %', before.ramPct, '%')}
        ${stor ? renderSingleBlock('Storage %', before.storagePct, '%') : ''}
        ${renderSingleBlock('CPU overcommit', before.cpuOvercommit, 'x')}
        ${renderSingleBlock('RAM overcommit', before.ramOvercommit, 'x')}
        ${n1Row(n1b)}
      </div>
      <div class="compare-arrow">→</div>
      <div class="compare-col">
        <h5>Sau</h5>
        ${renderCompareBlock('CPU %', before.cpuPct, after.cpuPct, '%')}
        ${renderCompareBlock('RAM %', before.ramPct, after.ramPct, '%')}
        ${stor ? renderCompareBlock('Storage %', before.storagePct, after.storagePct, '%') : ''}
        ${renderCompareBlock('CPU overcommit', before.cpuOvercommit, after.cpuOvercommit, 'x')}
        ${renderCompareBlock('RAM overcommit', before.ramOvercommit, after.ramOvercommit, 'x')}
        ${n1Row(n1a)}
      </div>
    </div>`;
}

/* Worse of normal running and "lose 1 host" (the level of the verdict). */
const wiLevel = (after, n1) => { const now = cpuRamStatus(after.cpuPct, after.ramPct).cls; return n1 ? uiWorst(now, uiN1Status(n1).cls) : now; };

/* `other` = the second cluster of a move ({name, before, after}); `clusterName` is then the worse one. */
function renderSimResult(clusterName, before, after, extraRows, title, template, lossScenario, other) {
  if (clusterName === appState.whatif.cluster) {      // show "name · vCenter" when the name repeats
    const g = buildClusterGroups(), i = g.findIndex(x => inCluster({ cluster: x.name, vcenterKey: x.vcenterKey }, clusterName));
    if (i >= 0) clusterName = clusterLabels(g)[i];
  }
  // the "lose 1 host" template already shows that loss: no second one on top
  const n1a = lossScenario ? null : wiN1(after), n1b = n1a && wiN1(before);
  const o1a = other && wiN1(other.after), o1b = other && wiN1(other.before);
  const points = other ? [`Cluster ${other.name}: RAM ${fmtPct(other.before.ramPct)} → ${fmtPct(other.after.ramPct)}, CPU ${fmtPct(other.before.cpuPct)} → ${fmtPct(other.after.cpuPct)} ngưỡng (${uiLevelWord(wiLevel(other.after, o1a))}).`] : [];
  const head = (name) => other ? `<h3 class="wi-cluster">Cluster ${esc(name)}</h3>` : '';
  const html = `
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(title)}</div><p class="panel-sub">So sánh trước và sau thay đổi của ${other ? 'cluster cho và cluster nhận' : `cluster ${esc(clusterName)}`}.${template ? ' Kịch bản mẫu, không dùng ô nhập phía trên.' : ''}</p></div>
      ${template ? '<div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-wi-close>Bỏ kịch bản</button></div>' : ''}</div>
    ${uiVerdict(wiLevel(after, n1a), 'Sau thay đổi', lossScenario ? lossInsight(clusterName, after) : buildInsight(clusterName, before, after, n1a), points, 'Kết luận mô phỏng')}
    ${head(clusterName)}${wiCompare(before, after, n1b, n1a)}
    ${other ? head(other.name) + wiCompare(other.before, other.after, o1b, o1a) : ''}
    ${extraRows || ''}
  `;
  showSimResult(html, wiSignature(!template), template ? 'kịch bản mẫu' : 'Chạy mô phỏng');

  appState.simHistory.unshift({ title, cluster: clusterName, time: new Date().toISOString(), before, after, html });
  appState.simHistory = appState.simHistory.slice(0, 12);
  renderSimHistory();
}

document.addEventListener('click', (e) => {
  if (!e.target.closest || !e.target.closest('[data-wi-close]')) return;
  $('#simResultArea').classList.add('hidden'); wiSig = null;
  $('#simTabs [aria-pressed="true"]')?.focus();
});

/* The two newest runs side by side (history is newest first). */
function compareLastSims() {
  const [b, a] = appState.simHistory;
  const rows = [['CPU % ngưỡng', (m) => fmtPct(m.cpuPct)], ['RAM % ngưỡng', (m) => fmtPct(m.ramPct)], ['CPU overcommit', (m) => wiUnit(m.cpuOvercommit, 'x')], ['RAM overcommit', (m) => wiUnit(m.ramOvercommit, 'x')]];
  showSimResult(`<div class="panel-title" role="heading" aria-level="2">So sánh 2 lần gần nhất</div>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Sau thay đổi</th><th>${esc(a.title)} · ${esc(a.cluster)}</th><th>${esc(b.title)} · ${esc(b.cluster)}</th></tr></thead>
    <tbody>${rows.map(([l, f]) => `<tr><th scope="row">${l}</th><td class="num">${f(a.after)}</td><td class="num">${f(b.after)}</td></tr>`).join('')}</tbody></table></div>`);
}

function renderSimHistory() {
  const list = $('#simHistoryList'), clear = $('#btnClearSimHistory');
  if (clear) clear.hidden = !appState.simHistory.length;      // nothing to clear
  try { sessionStorage.setItem(SIM_HISTORY_KEY, JSON.stringify(appState.simHistory)); } catch (e) { /* private mode / full */ }
  if (!appState.simHistory.length) { list.innerHTML = `<div class="empty-note">Chưa có lần mô phỏng nào.</div>`; return; }
  list.innerHTML = appState.simHistory.map((h, i) => `
    <button class="sim-log-item" type="button" data-sim-log="${i}">
      <strong>${esc(h.title)}</strong> · ${esc(h.cluster)}<br>
      CPU ${fmtPct(h.before.cpuPct)} → ${fmtPct(h.after.cpuPct)} · RAM ${fmtPct(h.before.ramPct)} → ${fmtPct(h.after.ramPct)}
      <span class="wi-time">${formatReportTime(h.time)}</span>
    </button>
  `).join('') + (appState.simHistory.length > 1 ? '<button class="btn btn-secondary btn-sm btn-block" type="button" id="wiCompare">So sánh 2 lần gần nhất</button>' : '');
  if ($('#wiCompare')) $('#wiCompare').onclick = compareLastSims;
  $$('#simHistoryList [data-sim-log]').forEach(b => b.onclick = () => {
    const h = appState.simHistory[Number(b.dataset.simLog)];
    showSimResult(`<p class="panel-sub">Kết quả đã chạy lúc ${esc(formatReportTime(h.time))}, không tính lại theo dữ liệu hiện tại.</p>${h.html}`);
  });
}

/* ---------- Multi-row Add Host ---------- */
function ensureHostRows(cluster) {
  const d = appState.whatif.drafts;
  if (!d.addHostRows || !d.addHostRows.length) {
    d.addHostRows = [{ id: 1, name: 'NEW-HOST-01', cores: 32, ramGB: 256 }];
    d.addHostSeq = 1;
  }
}

function renderAddHostForm(cluster, area, opts) {
  opts = opts || {};
  const rows = appState.whatif.drafts.addHostRows;
  area.innerHTML = `
    <div class="multi-row-list" id="addHostRowsList">
      ${rows.map(r => `
        <div class="multi-row-item" data-row-id="${r.id}">
          <div class="sim-form-grid">
            <label class="field"><span>Tên host mới</span><input class="rowName" value="${esc(r.name)}"></label>
            <label class="field"><span>CPU cores</span><input type="number" required min="1" max="1024" step="1" class="rowCores" value="${r.cores}"></label>
            <label class="field"><span>RAM GB</span><input type="number" required min="1" max="65536" step="1" class="rowRam" value="${r.ramGB}"></label>
          </div>
          <button class="btn btn-secondary btn-sm icon-btn btn-remove-row" type="button" title="Xoá host này" ${rows.length <= 1 ? 'disabled' : ''}>✕</button>
        </div>
      `).join('')}
    </div>
    <div class="multi-row-add"><button class="btn btn-secondary btn-sm" id="btnAddHostRow" type="button">+ Thêm host</button></div>
    ${opts.embedded ? '' : `<div class="sim-actions"><button class="btn btn-primary" id="btnRunAddHost" type="button">Chạy mô phỏng (${rows.length} host)</button></div>`}
  `;

  const syncRowsFromDom = () => {
    const items = $$('#addHostRowsList .multi-row-item');
    rows.forEach((r, i) => {
      const el = items[i];
      if (!el) return;
      r.name = el.querySelector('.rowName').value.trim() || `NEW-HOST-${i+1}`;
      r.cores = cleanNum(el.querySelector('.rowCores').value);
      r.ramGB = cleanNum(el.querySelector('.rowRam').value);
    });
  };

  appState.whatif.drafts.syncAddHostRows = syncRowsFromDom;
  $('#addHostRowsList').oninput = syncRowsFromDom;

  $$('#addHostRowsList .btn-remove-row').forEach((btn, i) => {
    btn.onclick = () => {
      syncRowsFromDom();
      rows.splice(i, 1);
      renderAddHostForm(cluster, area, opts);
    };
  });

  $('#btnAddHostRow').onclick = () => {
    syncRowsFromDom();
    appState.whatif.drafts.addHostSeq += 1;
    const n = appState.whatif.drafts.addHostSeq;
    rows.push({ id: n, name: `NEW-HOST-0${n}`, cores: 32, ramGB: 256 });
    renderAddHostForm(cluster, area, opts);
  };

  if (opts.embedded) return;
  $('#btnRunAddHost').onclick = () => {
    if (!uiFormValid(area)) return;
    syncRowsFromDom();
    const addHosts = rows.map(r => ({ cluster, host: r.name || 'NEW-HOST', cores: cleanNum(r.cores), ramGB: cleanNum(r.ramGB) }));
    const before = baseModelForCluster(cluster);
    const after = modelWithOverrides(cluster, { addHosts });
    const totalCores = addHosts.reduce((a,h)=>a+h.cores,0), totalRam = addHosts.reduce((a,h)=>a+h.ramGB,0);
    const extra = addHosts.length > 1
      ? `<p class="panel-sub wi-note">Thêm ${addHosts.length} host mới: tổng +${fmtInt(totalCores)} cores, +${fmtNum(totalRam,0)} GB RAM.</p>`
      : '';
    renderSimResult(cluster, before, after, extra, addHosts.length > 1 ? `Thêm host (${addHosts.length} host)` : 'Thêm host');
  };
}

/* ---------- Multi-row Add VM ---------- */
function ensureVmRows(cluster) {
  const d = appState.whatif.drafts;
  if (!d.addVmRows || !d.addVmRows.length) {
    d.addVmRows = [{ id: 1, count: 5, vcpu: 4, ramGB: 16, diskGB: 100 }];
    d.addVmSeq = 1;
  }
}

function renderAddVmForm(cluster, area) {
  const rows = appState.whatif.drafts.addVmRows;
  area.innerHTML = `
    <div class="multi-row-list" id="addVmRowsList">
      ${rows.map(r => `
        <div class="multi-row-item" data-row-id="${r.id}">
          <div class="sim-form-grid">
            <label class="field"><span>Số lượng VM</span><input type="number" required min="1" max="1000" step="1" class="rowCount" value="${r.count}"></label>
            <label class="field"><span>vCPU / VM</span><input type="number" required min="1" max="1024" step="1" class="rowVcpu" value="${r.vcpu}"></label>
            <label class="field"><span>RAM GB / VM</span><input type="number" required min="1" max="65536" step="1" class="rowRam" value="${r.ramGB}"></label>
            <label class="field"><span>Disk GB / VM</span><input type="number" required min="0" max="1000000" step="1" class="rowDisk" value="${r.diskGB}"></label>
          </div>
          <button class="btn btn-secondary btn-sm icon-btn btn-remove-row" type="button" title="Xoá nhóm VM này" ${rows.length <= 1 ? 'disabled' : ''}>✕</button>
        </div>
      `).join('')}
    </div>
    <div class="multi-row-add"><button class="btn btn-secondary btn-sm" id="btnAddVmRow" type="button">+ Thêm nhóm VM</button></div>
    <div class="sim-actions"><button class="btn btn-primary" id="btnRunAddVm" type="button">Chạy mô phỏng</button></div>
  `;

  const syncRowsFromDom = () => {
    const items = $$('#addVmRowsList .multi-row-item');
    rows.forEach((r, i) => {
      const el = items[i];
      if (!el) return;
      r.count = cleanNum(el.querySelector('.rowCount').value);
      r.vcpu = cleanNum(el.querySelector('.rowVcpu').value);
      r.ramGB = cleanNum(el.querySelector('.rowRam').value);
      r.diskGB = cleanNum(el.querySelector('.rowDisk').value);
    });
  };

  $('#addVmRowsList').oninput = syncRowsFromDom;

  $$('#addVmRowsList .btn-remove-row').forEach((btn, i) => {
    btn.onclick = () => {
      syncRowsFromDom();
      rows.splice(i, 1);
      renderAddVmForm(cluster, area);
    };
  });

  $('#btnAddVmRow').onclick = () => {
    syncRowsFromDom();
    appState.whatif.drafts.addVmSeq += 1;
    const n = appState.whatif.drafts.addVmSeq;
    rows.push({ id: n, count: 3, vcpu: 2, ramGB: 8, diskGB: 50 });
    renderAddVmForm(cluster, area);
  };

  $('#btnRunAddVm').onclick = () => {
    if (!uiFormValid(area)) return;
    syncRowsFromDom();
    let seq = 0;
    const addVms = [];
    rows.forEach((r, gi) => {
      const count = Math.max(1, Math.round(cleanNum(r.count)) || 1);
      const vcpu = cleanNum(r.vcpu), ram = cleanNum(r.ramGB), disk = cleanNum(r.diskGB);
      for (let i = 0; i < count; i++) {
        seq += 1;
        addVms.push({ cluster, host:'', vm:`SIM-VM-${gi+1}-${seq}`, powerState:'Powered On', isPoweredOn:true, ipAddress:'', vcpu, ramGB:ram, diskProvGB:disk, diskUsedGB:disk*0.5, datastore:'UNKNOWN', lastActivityDays:0, powerOffDays:null });
      }
    });
    const before = baseModelForCluster(cluster);
    const after = modelWithOverrides(cluster, { addVms });
    const totalVcpu = addVms.reduce((a,v)=>a+v.vcpu,0), totalRam = addVms.reduce((a,v)=>a+v.ramGB,0);
    const groupSummary = rows.map(r => `${Math.round(r.count)}× (${fmtNum(r.vcpu,0)} vCPU/${fmtNum(r.ramGB,0)}GB)`).join(', ');
    const extra = `<p class="panel-sub wi-note">Thêm ${addVms.length} VM mới từ ${rows.length} nhóm [${esc(groupSummary)}], tổng +${fmtInt(totalVcpu)} vCPU, +${fmtNum(totalRam,0)} GB RAM.</p>`;
    renderSimResult(cluster, before, after, extra, rows.length > 1 ? `Thêm VM (${rows.length} nhóm, ${addVms.length} VM)` : 'Thêm VM');
  };
}

/* ---------- Upgrade existing hosts (CPU / RAM in place) ---------- */
function ensureUpgradeDraft(cluster) {
  const d = appState.whatif.drafts;
  d.upgrade = d.upgrade || { cpuMode: 'keep', cpuVal: 48, ramMode: 'set', ramVal: 512 };
  if (d.upgrade.cluster !== cluster || d.upgrade.vc !== appState.whatif.vc) Object.assign(d.upgrade, { cluster, vc: appState.whatif.vc, selected: null });      // the rule stays; the ticked hosts belong to one cluster
}

/** Apply a CPU/RAM change rule to a host; returns the upgraded {cores, ramGB}. */
function applyUpgradeRule(h, u) {
  const calc = (cur, mode, val) => {
    const v = cleanNum(val);
    if (mode === 'set') return isFinite(v) && v > 0 ? v : cur;
    if (mode === 'add') return cur + (isFinite(v) ? v : 0);
    if (mode === 'pct') return cur * (1 + (isFinite(v) ? v : 0) / 100);
    return cur;
  };
  return { cores: Math.max(1, Math.round(calc(h.cores, u.cpuMode, u.cpuVal))), ramGB: Math.max(1, Math.round(calc(h.ramGB, u.ramMode, u.ramVal))) };
}

/** Per-host before→after table, totals, equivalent-new-host comparison and N+1 check after the upgrade. */
function buildUpgradeExtra(cluster, hosts, upgradeHosts, addHosts) {
  addHosts = addHosts || [];
  const byName = new Map(upgradeHosts.map(u => [u.host, u]));
  const changed = hosts.filter(h => byName.has(h.host));
  const dCores = changed.reduce((a, h) => a + (byName.get(h.host).cores - h.cores), 0);
  const dRam = changed.reduce((a, h) => a + (byName.get(h.host).ramGB - h.ramGB), 0);
  const avgCores = hosts.length ? hosts.reduce((a, h) => a + h.cores, 0) / hosts.length : 0;
  const avgRam = hosts.length ? hosts.reduce((a, h) => a + h.ramGB, 0) / hosts.length : 0;
  const eqCpu = avgCores > 0 ? dCores / avgCores : 0, eqRam = avgRam > 0 ? dRam / avgRam : 0;

  // N+1 after the change (new hosts included)
  const n1 = wiN1(modelWithOverrides(cluster, { upgradeHosts, addHosts }));
  const addCores = addHosts.reduce((a, h) => a + h.cores, 0), addRam = addHosts.reduce((a, h) => a + h.ramGB, 0);
  const addRows = addHosts.map(h => `<tr><td><strong>${esc(h.host)}</strong> ${uiTag('mới')}</td>
      <td class="mono">— → <strong>${fmtInt(h.cores)}</strong></td><td class="mono">— → <strong>${fmtNum(h.ramGB, 0)}</strong> GB</td>
      <td class="mono">+${fmtInt(h.cores)}</td><td class="mono">+${fmtNum(h.ramGB, 0)} GB</td></tr>`).join('');
  const combinedLine = addHosts.length
    ? `Kết hợp: nâng cấp ${changed.length} host (${dCores >= 0 ? '+' : ''}${fmtInt(dCores)} cores, ${dRam >= 0 ? '+' : ''}${fmtNum(dRam, 0)} GB) + thêm ${addHosts.length} host mới (+${fmtInt(addCores)} cores, +${fmtNum(addRam, 0)} GB)
       = <strong>tổng ${dCores + addCores >= 0 ? '+' : ''}${fmtInt(dCores + addCores)} cores, ${dRam + addRam >= 0 ? '+' : ''}${fmtNum(dRam + addRam, 0)} GB RAM</strong>; số host ${hosts.length} → ${hosts.length + addHosts.length}. `
    : '';

  const rows = changed.map(h => {
    const u = byName.get(h.host);
    const cc = u.cores !== h.cores, rc = u.ramGB !== h.ramGB;
    return `<tr><td>${uiEntityLink('host', h.host, h.vcenterKey)}</td>
      <td class="mono">${fmtInt(h.cores)} → ${cc ? `<strong>${fmtInt(u.cores)}</strong>` : fmtInt(u.cores)}</td>
      <td class="mono">${fmtNum(h.ramGB, 0)} → ${rc ? `<strong>${fmtNum(u.ramGB, 0)}</strong>` : fmtNum(u.ramGB, 0)} GB</td>
      <td class="mono">${cc ? (u.cores > h.cores ? '+' : '') + fmtInt(u.cores - h.cores) : '—'}</td>
      <td class="mono">${rc ? (u.ramGB > h.ramGB ? '+' : '') + fmtNum(u.ramGB - h.ramGB, 0) + ' GB' : '—'}</td></tr>`;
  }).join('');
  return `
    <div class="table-wrap wi-scroll">
      <table class="data-table">
        <thead><tr><th>Host</th><th>CPU cores</th><th>RAM</th><th>Thêm cores</th><th>Thêm RAM</th></tr></thead>
        <tbody>${rows}${addRows}</tbody>
      </table>
    </div>
    <p class="panel-sub wi-note">${combinedLine}Nâng cấp <strong>${changed.length}/${hosts.length}</strong> host hiện hữu: <strong>${dCores >= 0 ? '+' : ''}${fmtInt(dCores)} cores</strong>, <strong>${dRam >= 0 ? '+' : ''}${fmtNum(dRam, 0)} GB RAM</strong>
      — tương đương ${fmtNum(eqCpu, 1)} host (CPU) / ${fmtNum(eqRam, 1)} host (RAM) so với host trung bình hiện có (${fmtInt(avgCores)} cores / ${fmtInt(avgRam)} GB).
      N+1 sau thay đổi (mất ${n1.host ? esc(n1.host) : 'host lớn nhất'}): ${uiN1Pill(n1)}
      (CPU ${fmtPct(n1.cpuPct)} · RAM ${fmtPct(n1.ramPct)}). ${addHosts.length ? 'Host mới làm tăng số host nên cải thiện dự phòng N+1; phần nâng cấp tại chỗ chỉ tăng năng lực.' : 'Nâng cấp tại chỗ không thêm host: kết quả N+1 ở trên chỉ đổi nhờ mỗi host có thêm năng lực.'} Cần xác nhận slot DIMM / socket CPU còn trống và downtime bảo trì từng host.</p>`;
}

/* Limits of the "value" box of an upgrade rule: a target is positive; a step or % may also go down. */
const upgLimits = (mode, max) => mode === 'keep' ? 'type="number" disabled'
  : `type="number" required step="1" min="${mode === 'set' ? 1 : mode === 'add' ? -max : -90}" max="${mode === 'pct' ? 1000 : max}"`;

function renderUpgradeHostForm(cluster, area, opts) {
  opts = opts || {};
  ensureUpgradeDraft(cluster);
  const u = appState.whatif.drafts.upgrade;
  const hosts = appState.hosts.filter(h => inCluster(h, cluster)).sort((a, b) => a.host.localeCompare(b.host));
  if (!hosts.length) { area.innerHTML = `<div class="empty-note">Cluster không có host nào.</div>`; return; }
  if (!u.selected) u.selected = new Set(hosts.map(h => h.host));
  const modeOpts = (cur, unitSet, unitAdd) => `
    <option value="keep" ${cur === 'keep' ? 'selected' : ''}>Giữ nguyên</option>
    <option value="set" ${cur === 'set' ? 'selected' : ''}>Đặt thành (${unitSet})</option>
    <option value="add" ${cur === 'add' ? 'selected' : ''}>Cộng thêm (${unitAdd})</option>
    <option value="pct" ${cur === 'pct' ? 'selected' : ''}>Tăng theo %</option>`;
  const preview = hosts.map(h => {
    const sel = u.selected.has(h.host);
    const after = sel ? applyUpgradeRule(h, u) : { cores: h.cores, ramGB: h.ramGB };
    return `<tr>
      <td><input type="checkbox" class="upgHostChk" data-host="${esc(h.host)}" ${sel ? 'checked' : ''}></td>
      <td>${uiEntityLink('host', h.host, h.vcenterKey)}</td>
      <td class="mono">${fmtInt(h.cores)}${sel && after.cores !== h.cores ? ` → <strong>${fmtInt(after.cores)}</strong>` : ''}</td>
      <td class="mono">${fmtNum(h.ramGB, 0)}${sel && after.ramGB !== h.ramGB ? ` → <strong>${fmtNum(after.ramGB, 0)}</strong>` : ''} GB</td>
      <td class="mono">${fmtInt(appState.vms.filter(v => inCluster(v, cluster) && v.host === h.host && v.isPoweredOn).length)}</td>
    </tr>`;
  }).join('');
  area.innerHTML = `
    ${opts.embedded ? '' : `<p class="panel-sub">Mô phỏng nâng cấp tại chỗ (thêm DIMM / đổi CPU) cho các host đang chọn trong cluster ${esc(cluster)}. Quy tắc áp dụng cho từng host được tick.</p>`}
    <div class="sim-form-grid">
      <label class="field"><span>CPU cores</span><select id="upgCpuMode">${modeOpts(u.cpuMode, 'cores/host', 'cores/host')}</select></label>
      <label class="field"><span>Giá trị CPU</span><input id="upgCpuVal" ${upgLimits(u.cpuMode, 1024)} value="${esc(u.cpuVal)}"></label>
      <label class="field"><span>RAM</span><select id="upgRamMode">${modeOpts(u.ramMode, 'GB/host', 'GB/host')}</select></label>
      <label class="field"><span>Giá trị RAM</span><input id="upgRamVal" ${upgLimits(u.ramMode, 65536)} value="${esc(u.ramVal)}"></label>
    </div>
    <div class="table-wrap wi-scroll wi-scroll-tall">
      <table class="data-table">
        <thead><tr><th><input type="checkbox" id="upgSelectAll" ${u.selected.size === hosts.length ? 'checked' : ''} title="Chọn tất cả"></th><th>Host</th><th>CPU cores (→ sau)</th><th>RAM (→ sau)</th><th>VM bật</th></tr></thead>
        <tbody>${preview}</tbody>
      </table>
    </div>
    ${opts.embedded ? '' : `<div class="sim-actions"><button class="btn btn-primary" id="btnRunUpgrade" type="button" ${u.selected.size ? '' : 'disabled'}>Chạy mô phỏng (${u.selected.size} host)</button></div><p class="src-result" id="wiMsg" role="status"></p>`}
  `;
  const sync = () => {
    u.cpuMode = $('#upgCpuMode').value; u.cpuVal = $('#upgCpuVal').value;
    u.ramMode = $('#upgRamMode').value; u.ramVal = $('#upgRamVal').value;
  };
  appState.whatif.drafts.syncUpgrade = sync;
  $('#upgCpuVal').oninput = sync; $('#upgRamVal').oninput = sync;
  const rerender = () => { sync(); renderUpgradeHostForm(cluster, area, opts); };
  $('#upgCpuMode').onchange = rerender; $('#upgRamMode').onchange = rerender;
  $('#upgCpuVal').onchange = rerender; $('#upgRamVal').onchange = rerender;
  $$('.upgHostChk').forEach(chk => chk.onchange = () => { sync(); if (chk.checked) u.selected.add(chk.dataset.host); else u.selected.delete(chk.dataset.host); renderUpgradeHostForm(cluster, area, opts); });
  $('#upgSelectAll').onchange = (e) => { sync(); u.selected = new Set(e.target.checked ? hosts.map(h => h.host) : []); renderUpgradeHostForm(cluster, area, opts); };
  if (opts.embedded) return;
  $('#btnRunUpgrade').onclick = () => {
    if (!uiFormValid(area)) return;
    sync();
    const { upgradeHosts, changed } = collectUpgradeHosts(cluster, hosts, u);
    uiSetStatus('#wiMsg', changed.length ? '' : 'Chưa có thay đổi cấu hình nào: chọn "Đặt thành", "Cộng thêm" hoặc "Tăng theo %" cho CPU hoặc RAM.', 'error');
    if (!changed.length) return;
    const before = baseModelForCluster(cluster);
    const after = modelWithOverrides(cluster, { upgradeHosts });
    renderSimResult(cluster, before, after, buildUpgradeExtra(cluster, hosts, upgradeHosts), `Nâng cấp host (${changed.length} host)`);
  };
}

/** Upgrade rows for the selected hosts of a cluster + the subset that actually changes. */
function collectUpgradeHosts(cluster, hosts, u) {
  const targets = hosts.filter(h => u.selected && u.selected.has(h.host));
  const upgradeHosts = targets.map(h => ({ cluster, host: h.host, ...applyUpgradeRule(h, u) }));
  const changed = upgradeHosts.filter((x, i) => x.cores !== targets[i].cores || x.ramGB !== targets[i].ramGB);
  return { upgradeHosts, changed };
}

/* ---------- Combined: upgrade existing hosts + add new hosts ---------- */
function renderUpgradeAndAddForm(cluster, area) {
  ensureUpgradeDraft(cluster);
  ensureHostRows(cluster);
  const hosts = appState.hosts.filter(h => inCluster(h, cluster)).sort((a, b) => a.host.localeCompare(b.host));
  if (!hosts.length) { area.innerHTML = `<div class="empty-note">Cluster không có host nào.</div>`; return; }
  area.innerHTML = `
    <p class="panel-sub">Kịch bản kết hợp cho cluster ${esc(cluster)}: nâng cấp tại chỗ các host đang tick <em>và</em> bổ sung host mới. Kết quả tính chung một lần, kể cả kiểm tra N+1.</p>
    <h5 class="sim-step-title">1 · Nâng cấp host hiện hữu (CPU, RAM)</h5>
    <div id="combUpgradeBlock"></div>
    <h5 class="sim-step-title">2 · Bổ sung host mới</h5>
    <div id="combAddBlock"></div>
    <div class="sim-actions"><button class="btn btn-primary" id="btnRunCombined" type="button">Chạy mô phỏng kết hợp</button></div><p class="src-result" id="wiMsg" role="status"></p>
  `;
  renderUpgradeHostForm(cluster, $('#combUpgradeBlock'), { embedded: true });
  renderAddHostForm(cluster, $('#combAddBlock'), { embedded: true });
  $('#btnRunCombined').onclick = () => {
    const d = appState.whatif.drafts;
    if (!uiFormValid(area)) return;
    if (d.syncUpgrade) d.syncUpgrade();
    if (d.syncAddHostRows) d.syncAddHostRows();
    const { upgradeHosts, changed } = collectUpgradeHosts(cluster, hosts, d.upgrade);
    const addHosts = d.addHostRows
      .map(r => ({ cluster, host: r.name || 'NEW-HOST', cores: cleanNum(r.cores), ramGB: cleanNum(r.ramGB) }));      // the form check guarantees positive numbers
    const before = baseModelForCluster(cluster);
    const after = modelWithOverrides(cluster, { upgradeHosts, addHosts });
    const title = `Nâng cấp + thêm host (nâng cấp ${changed.length} · thêm ${addHosts.length})`;
    renderSimResult(cluster, before, after, buildUpgradeExtra(cluster, hosts, upgradeHosts, addHosts), title);
  };
}

/* ---------- Individual sim forms ---------- */
function renderSimForm() {
  const tab = appState.whatif.tab;
  const area = $('#simFormArea');
  const cluster = currentWhatifCluster();
  $$('#simTabs [data-sim]').forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.sim === tab)));
  if (!cluster) { area.innerHTML = `<div class="empty-note">Cần import dữ liệu trước khi mô phỏng.</div>`; return; }

  if (tab === 'addHost') {
    ensureHostRows(cluster);
    renderAddHostForm(cluster, area);
  } else if (tab === 'upgradeHost') {
    renderUpgradeHostForm(cluster, area);
  } else if (tab === 'upgradeAndAdd') {
    renderUpgradeAndAddForm(cluster, area);
  } else if (tab === 'addVm') {
    ensureVmRows(cluster);
    renderAddVmForm(cluster, area);
  } else if (tab === 'resizeVm') {
    const vmOptions = appState.vms.filter(v => inCluster(v, cluster)).map(v => `<option value="${esc(v.vm)}">${esc(`${v.vm} · ${v.ipAddress || 'chưa có IP'} · ${fmtInt(v.vcpu)} vCPU / ${fmtNum(v.ramGB, 0)} GB`)}</option>`).join('');
    area.innerHTML = `
      <div class="sim-form-grid">
        <label class="field wi-vm"><span>Chọn VM (hiện tại: vCPU / RAM)</span><select id="simResizeVmName">${vmOptions || '<option value="">Không có VM</option>'}</select></label>
        <label class="field"><span>vCPU mới</span><input type="number" required min="1" max="1024" step="1" id="simResizeVcpu" value="${esc((appState.whatif.drafts.resize || {}).vcpu ?? 8)}"></label>
        <label class="field"><span>RAM GB mới</span><input type="number" required min="1" max="65536" step="1" id="simResizeRam" value="${esc((appState.whatif.drafts.resize || {}).ram ?? 32)}"></label>
      </div>
      <div class="sim-actions"><button class="btn btn-primary" id="btnRunResize" type="button">Chạy mô phỏng</button></div>
    `;
    area.querySelector('.sim-form-grid').oninput = () => { appState.whatif.drafts.resize = { vcpu: $('#simResizeVcpu').value, ram: $('#simResizeRam').value }; };
    $('#btnRunResize').onclick = () => {
      const name = $('#simResizeVmName').value;
      if (!name || !uiFormValid(area)) return;
      const before = baseModelForCluster(cluster);
      const after = modelWithOverrides(cluster, { resizeVm: { cluster, name, vcpu: cleanNum($('#simResizeVcpu').value), ramGB: cleanNum($('#simResizeRam').value) } });
      renderSimResult(cluster, before, after, '', `Đổi cấu hình VM — ${esc(name)}`);
    };
  } else if (tab === 'decommission') {
    const idleVms = appState.vms.filter(v => inCluster(v, cluster) && ((v.isPoweredOn && isFinite(v.lastActivityDays) && v.lastActivityDays >= appState.policy.idleDays) || (!v.isPoweredOn && isFinite(v.powerOffDays) && v.powerOffDays >= appState.policy.idleDays)));
    area.innerHTML = `
      <p class="panel-sub">Tìm thấy <strong>${idleVms.length}</strong> VM idle/tắt lâu (≥ ${appState.policy.idleDays} ngày) trong cluster ${esc(cluster)}.</p>
      <div class="sim-actions"><button class="btn btn-primary" id="btnRunDecom" type="button" ${idleVms.length ? '' : 'disabled'}>Mô phỏng thu hồi VM idle</button></div>
    `;
    $('#btnRunDecom').onclick = () => {
      const before = baseModelForCluster(cluster);
      const after = modelWithOverrides(cluster, { removeVmNames: idleVms.map(v => v.vm) });
      renderSimResult(cluster, before, after, `<p class="panel-sub wi-note">Giải phóng ${fmtNum(idleVms.reduce((a,v)=>a+v.diskProvGB,0),0)} GB storage provisioned.</p>`, 'Thu hồi VM idle');
    };
  }
}

function runScenarioTemplate(id) {
  const cluster = currentWhatifCluster();
  if (!cluster) return;
  const before = baseModelForCluster(cluster);
  let after, title, extra = '';

  if (id === 'peakSeason') {
    const vms = appState.vms.filter(v => inCluster(v, cluster) && v.isPoweredOn);
    const addVms = vms.map(v => ({ ...v, vm: 'PEAK-' + v.vm, vcpu: Math.round(v.vcpu * 0.3), ramGB: v.ramGB * 0.3, diskProvGB: 0, diskUsedGB: 0 }));
    after = modelWithOverrides(cluster, { addVms });
    title = 'Kịch bản: Mùa cao điểm (+30\u00a0% tải)';
  } else if (id === 'drDrill') {
    const offVms = appState.vms.filter(v => inCluster(v, cluster) && !v.isPoweredOn);
    const eff = getEffectiveData({});
    eff.vms = eff.vms.map(v => (inCluster(v, cluster) && !v.isPoweredOn) ? { ...v, isPoweredOn: true, powerState: 'Powered On' } : v);
    after = wiModel(eff.hosts.filter(h => inCluster(h, cluster)), eff.vms.filter(v => inCluster(v, cluster)));
    title = 'Kịch bản: Diễn tập DR (bật toàn bộ VM tắt)';
    extra = `<p class="panel-sub wi-note">Kích hoạt ${offVms.length} VM đang tắt.</p>`;
  } else if (id === 'lostHost') {
    const hosts = appState.hosts.filter(h => inCluster(h, cluster));
    if (!hosts.length) return;
    // Same rule as capacity.evaluate_ha_headroom: CPU against losing the host with most cores, RAM against the one with most
    // RAM; the scenario shown is the loss that binds (the higher of the two percentages).
    const bigCpu = [...hosts].sort((a, b) => b.cores - a.cores || b.ramGB - a.ramGB)[0];
    const bigRam = [...hosts].sort((a, b) => b.ramGB - a.ramGB || b.cores - a.cores)[0];
    const worstPct = (m) => Math.max(isFinite(m.cpuPct) ? m.cpuPct : Infinity, isFinite(m.ramPct) ? m.ramPct : Infinity);
    const losses = [...new Set([bigCpu, bigRam])].map(h => ({ h, m: modelWithOverrides(cluster, { removeHostNames: [h.host] }) }));
    const { h: biggest, m: worst } = losses.reduce((a, b) => worstPct(b.m) > worstPct(a.m) ? b : a);
    after = worst;
    title = `Kịch bản: Mất 1 host (${esc(biggest.host)})`;
    extra = `<p class="panel-sub wi-note">Kiểm tra N+1: cluster có chịu được mất host lớn nhất (${fmtInt(biggest.cores)} cores, ${fmtNum(biggest.ramGB,0)} GB) không. <a class="entity-link" href="${esc(outLink(`host:${biggest.vcenterKey}:${biggest.host}`))}">Xem chuỗi đổ đầy đủ</a></p>`;
  } else if (id === 'migration') {
    const rows = buildClusterRows();
    const sortedByCpu = [...rows].sort((a,b) => (b.model.cpuPct||0) - (a.model.cpuPct||0));
    const highest = sortedByCpu[0], lowest = sortedByCpu[sortedByCpu.length - 1];
    if (!highest || !lowest || highest === lowest) return;
    const same = (r, row) => inCluster(r, row.name, row.vcenterKey);
    const vmsToMove = appState.vms.filter(v => same(v, highest));
    const moveCount = Math.max(1, Math.round(vmsToMove.length * 0.3));
    const moving = new Set(vmsToMove.slice(0, moveCount).map(v => v.vm));
    const eff = getEffectiveData({});
    eff.vms = eff.vms.map(v => (same(v, highest) && moving.has(v.vm)) ? { ...v, cluster: lowest.name, vcenterKey: lowest.vcenterKey } : v);
    // donor and receiver: the receiver is where the risk usually lies, the verdict takes the worse of the two
    const side = (row) => ({ name: row.label, before: wiModel(appState.hosts.filter(h => same(h, row)), appState.vms.filter(v => same(v, row))),
      after: wiModel(eff.hosts.filter(h => same(h, row)), eff.vms.filter(v => same(v, row))) });
    const from = side(highest), to = side(lowest);
    const bad = (s) => wiLevel(s.after, wiN1(s.after));
    const [main, second] = uiWorst(bad(to), bad(from)) === bad(to) ? [to, from] : [from, to];
    title = `Kịch bản: di chuyển VM ${esc(highest.label)} → ${esc(lowest.label)}`;
    extra = `<p class="panel-sub wi-note">Di chuyển ${moveCount} VM từ cluster tải cao nhất (${esc(highest.label)}) sang cluster tải thấp nhất (${esc(lowest.label)}).</p>`;
    renderSimResult(main.name, main.before, main.after, extra, title, true, false, second);
    return;
  } else if (id === 'costOpt') {
    const P = appState.policy;
    const idleVms = appState.vms.filter(v => inCluster(v, cluster) && ((v.isPoweredOn && isFinite(v.lastActivityDays) && v.lastActivityDays >= P.idleDays) || (!v.isPoweredOn && isFinite(v.powerOffDays) && v.powerOffDays >= P.idleDays)));
    after = modelWithOverrides(cluster, { removeVmNames: idleVms.map(v => v.vm) });
    title = 'Kịch bản: Tối ưu chi phí (thu hồi VM idle / tắt)';
    extra = `<p class="panel-sub wi-note">Loại bỏ ${idleVms.length} VM idle/tắt lâu, giải phóng ${fmtNum(idleVms.reduce((a,v)=>a+v.diskProvGB,0),0)} GB storage.</p>`;
  } else if (id === 'expansion') {
    const hosts = appState.hosts.filter(h => inCluster(h, cluster));
    const avgCores = hosts.length ? hosts.reduce((a,h)=>a+h.cores,0)/hosts.length : 32;
    const avgRam = hosts.length ? hosts.reduce((a,h)=>a+h.ramGB,0)/hosts.length : 256;
    after = modelWithOverrides(cluster, { addHosts: [{ cluster, host: 'EXPANSION-HOST', cores: Math.round(avgCores), ramGB: Math.round(avgRam) }] });
    title = 'Kịch bản: Kế hoạch mở rộng (+1 host trung bình)';
    extra = `<p class="panel-sub wi-note">Host mới: ${fmtInt(avgCores)} cores, ${fmtInt(avgRam)} GB RAM (trung bình hosts hiện có).</p>`;
  } else if (id === 'hostUpgrade') {
    const hosts = appState.hosts.filter(h => inCluster(h, cluster));
    if (!hosts.length) return;
    const upgradeHosts = hosts.map(h => ({ cluster, host: h.host, cores: h.cores, ramGB: h.ramGB * 2 }));
    after = modelWithOverrides(cluster, { upgradeHosts });
    title = 'Kịch bản: Nâng cấp host (RAM ×2 toàn bộ host)';
    extra = buildUpgradeExtra(cluster, hosts, upgradeHosts);
  } else if (id === 'upgradeAndExpand') {
    const hosts = appState.hosts.filter(h => inCluster(h, cluster));
    if (!hosts.length) return;
    const upgradeHosts = hosts.map(h => ({ cluster, host: h.host, cores: h.cores, ramGB: h.ramGB * 2 }));
    const maxCores = Math.max(...hosts.map(h => h.cores)), maxRam = Math.max(...upgradeHosts.map(h => h.ramGB));
    const addHosts = [{ cluster, host: 'EXPANSION-HOST', cores: maxCores, ramGB: maxRam }];
    after = modelWithOverrides(cluster, { upgradeHosts, addHosts });
    title = 'Kịch bản: Nâng cấp + mở rộng (RAM ×2 + 1 host mới)';
    extra = buildUpgradeExtra(cluster, hosts, upgradeHosts, addHosts);
  }

  renderSimResult(cluster, before, after, extra, title, true, id === 'lostHost');
}

function renderScenarioTemplates() {
  $('#scenarioTemplates').innerHTML = SCENARIO_TEMPLATES.map(t => `
    <button class="scenario-btn" type="button" data-scenario="${t.id}">
      <div class="t">${esc(t.title)}</div>
      <div class="d">${esc(t.desc)}</div>
    </button>
  `).join('');
  $$('#scenarioTemplates [data-scenario]').forEach(btn => btn.onclick = () => runScenarioTemplate(btn.dataset.scenario));
}

function renderWhatifClusterSelect() {
  const sel = $('#whatifClusterSelect');
  const groups = buildClusterGroups();
  if (!groups.length) { sel.innerHTML = `<option value="">Không có cluster</option>`; return; }
  const labels = clusterLabels(groups);
  const val = (g) => `${g.vcenterKey}|${g.name}`;
  sel.innerHTML = groups.map((g, i) => `<option value="${esc(val(g))}">${esc(labels[i])}</option>`).join('');
  const cur = groups.find(g => g.name === appState.whatif.cluster && g.vcenterKey === (appState.whatif.vc || '')) || groups[0];
  appState.whatif.cluster = cur.name; appState.whatif.vc = cur.vcenterKey;
  sel.value = val(cur);
}

/* "Mô phỏng" of a cluster on Dọn rác hệ thống (?vc=&cluster=): every proposal done and the freed hosts gone, once. */
async function wiHostSaving(vc, cluster) {
  uiSetHashParams({ vc: '', cluster: '' });      // a redraw must not run it again
  let row;
  try { row = (((rcState.data || await api.showback.reclaim()).hostSaving || {}).rows || []).find(r => r.vcenterKey === vc && r.cluster === cluster); } catch (err) { uiToast(err.message); return; }
  const here = new Set(appState.hosts.filter(h => inCluster(h, cluster, vc)).map(h => h.host));
  if (!row || !row.removeHosts.every(h => here.has(h))) { uiToast(`Không mô phỏng được cluster ${cluster}: dữ liệu đang xem không có cluster này hoặc đề xuất đã đổi.`); return; }
  Object.assign(appState.whatif, { vc, cluster });
  renderWhatifClusterSelect();
  renderSimForm();
  const off = new Set(row.removeHosts), gone = new Set(row.removeVms), size = new Map(row.resizeVms.map(r => [r.vm, r])), eff = getEffectiveData({});
  const after = wiModel(eff.hosts.filter(h => inCluster(h, cluster) && !off.has(h.host)),
    eff.vms.filter(v => inCluster(v, cluster) && !gone.has(v.vm)).map(v => ({ ...v, ...size.get(v.vm) })));
  renderSimResult(cluster, baseModelForCluster(cluster), after, `<p class="panel-sub wi-note">Bỏ host ${esc(row.removeHosts.join(', '))}. ${esc(hsBasis(row))}</p>`, `Dọn rác rồi bớt ${fmtInt(row.after)} host`, true);
}

let wiRestored = false;
function renderWhatifView() {
  if (!wiRestored) { wiRestored = true; wiRestoreForm(); }
  renderScenarioTemplates();
  renderWhatifClusterSelect();
  renderSimForm();
  renderSimHistory();
  const q = uiHashParams();
  if (q.get('cluster')) wiHostSaving(q.get('vc') || '', q.get('cluster'));
}
