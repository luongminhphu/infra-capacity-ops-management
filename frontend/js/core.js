// @ts-check
/* =========================================================
   Infra Capacity Ops Management — Core state & utilities
   ========================================================= */
const appState = {
  hosts: [],            // normalized host objects
  vms: [],               // normalized vm objects
  hostsRaw: [],
  vmsRaw: [],
  view: 'dashboard',
  reportTimestamp: null,
  filters: { cluster: 'all', host: 'all' },
  sort: { table: {}, },
  compliance: { search: '', severity: 'all', type: 'all' },
  hostTableSearch: '',
  vmTableSearch: '',
  vmStatusFilter: 'all',
  vmClusterFilter: 'all',
  policy: { idleDays: 30, cpuWarn: 50, cpuHigh: 80, ramWarn: 50, ramHigh: 80, dsWarn: 80, dsHigh: 90, dsCrit: 95,   // datastore = capacity.build_datastore_rows (80 / 90)
  cpuOvercommitMax: 6, ramOvercommitMax: 1.0, htFactor: 2, includeStorage: false },
  charts: {},
  simHistory: [],
  whatif: { cluster: null, vc: '', tab: 'addHost', drafts: {} },
  validation: { errors: [], warnings: [] }
};

/** @type {(sel: string, root?: ParentNode) => any} */
const $ = (sel, root = document) => root.querySelector(sel);
/** @type {(sel: string, root?: ParentNode) => any[]} */
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const deepClone = (o) => JSON.parse(JSON.stringify(o));
const cleanNum = (v) => { const n = parseFloat(String(v ?? '').replace(/,/g, '').trim()); return isFinite(n) ? n : 0; };
const decimalNum = (v) => cleanNum(String(v ?? '').replace(',', '.'));      // a typed decimal ("0,6"): the comma is not a thousands mark
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, m => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[m]));   // ' too: safe in single-quoted attributes
// Display formatting is vi-VN everywhere: 1.234,5 (decision Q7, audit FE-24). Numbers handed to charts,
// CSS widths and CSV keep plain JS numbers / toFixed — only text shown to people goes through these.
const fmtNum = (v, d = 1) => Number(isFinite(v) ? v : 0).toLocaleString('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d });
const fmtPct = (v) => isFinite(v) ? fmtNum(v, 1) + '\u00a0%' : 'NA';
const fmtInt = (v) => Math.round(isFinite(v) ? v : 0).toLocaleString('vi-VN');
const fmtX = (v, d = 2) => isFinite(v) ? fmtNum(v, d) + 'x' : 'NA';   // overcommit ratio

function formatReportTime(value) {
  if (!value) return '--';
  const d = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(d.getTime())) return '--';
  return uiDateTime(d);
}

/* CSV / JSON import parsing and row normalisation live in import.js (audit FE-29): core.js keeps only the
   capacity / compliance model, status and data loading (CLAUDE.md). */

/* =========================================================
   Capacity calculations: aggregation, overcommit, status
   ========================================================= */

function getStatusForPct(pct, warnT, highT) {
  if (!isFinite(pct)) return { text:'NA', cls:'na' };
  if (pct > 100) return { text:'VƯỢT NGƯỠNG', cls:'crit' };
  if (pct >= highT) return { text:'CẢNH BÁO', cls:'bad' };
  if (pct >= warnT) return { text:'THEO DÕI', cls:'warn' };
  return { text:'AN TOÀN', cls:'ok' };
}

function combineStatus(...statuses) {
  const order = ['crit','bad','warn','ok','na'];
  const clsList = statuses.map(s => s.cls);
  for (const level of order) {
    if (clsList.includes(level)) {
      if (level === 'na' && clsList.some(c => c !== 'na')) continue;
      return { text: { crit:'VƯỢT NGƯỠNG', bad:'CẢNH BÁO', warn:'THEO DÕI', ok:'AN TOÀN', na:'NA' }[level], cls: level };
    }
  }
  return { text:'NA', cls:'na' };
}

/** CPU + RAM % against the fixed 80 / 100 policy thresholds; null → NaN ("NA"). */
function cpuRamStatus(cpu, ram) {
  const x = (v) => (v === null || v === undefined ? NaN : v);
  return combineStatus(getStatusForPct(x(cpu), 80, 100), getStatusForPct(x(ram), 80, 100));
}

/** Apply what-if deltas (host adds/removes, vm adds/resizes) to base hosts/vms for a target cluster. */
function getEffectiveData(overrides) {
  overrides = overrides || {};
  let hosts = deepClone(appState.hosts);
  let vms = deepClone(appState.vms);

  if (overrides.addHosts) hosts = hosts.concat(overrides.addHosts);
  if (overrides.upgradeHosts && overrides.upgradeHosts.length) {
    // In-place hardware upgrade of existing hosts: replace cores / RAM, keep everything else.
    const map = new Map(overrides.upgradeHosts.map(u => [`${u.cluster}||${(u.host || '').toLowerCase()}`, u]));
    hosts = hosts.map(h => {
      const u = map.get(`${h.cluster}||${(h.host || '').toLowerCase()}`);
      if (!u) return h;
      return { ...h, cores: u.cores != null ? u.cores : h.cores, ramGB: u.ramGB != null ? u.ramGB : h.ramGB };
    });
  }
  if (overrides.removeHostNames && overrides.removeHostNames.length) {
    const set = new Set(overrides.removeHostNames.map(n => (n||'').toLowerCase()));
    hosts = hosts.filter(h => !set.has(h.host.toLowerCase()));
  }
  if (overrides.addVms) vms = vms.concat(overrides.addVms);
  if (overrides.removeVmNames && overrides.removeVmNames.length) {
    const set = new Set(overrides.removeVmNames.map(n => (n||'').toLowerCase()));
    vms = vms.filter(v => !set.has(v.vm.toLowerCase()));
  }
  if (overrides.resizeVm) {
    const target = overrides.resizeVm;
    vms = vms.map(v => {
      if (v.vm.toLowerCase() === target.name.toLowerCase() && v.cluster === target.cluster) {
        return { ...v, vcpu: target.vcpu != null ? target.vcpu : v.vcpu, ramGB: target.ramGB != null ? target.ramGB : v.ramGB };
      }
      return v;
    });
  }
  return { hosts, vms };
}

/** Build full capacity model from hosts + vms (optionally filtered/overridden). */
function buildCapacityModel(hosts, vms) {
  const poweredOn = vms.filter(v => v.isPoweredOn);

  const totalCores = hosts.reduce((a, h) => a + h.cores, 0);
  const totalRamGB = hosts.reduce((a, h) => a + h.ramGB, 0);
  const usedVcpu = poweredOn.reduce((a, v) => a + v.vcpu, 0);
  const usedRamGB = poweredOn.reduce((a, v) => a + v.ramGB, 0);
  const provStorageGB = vms.reduce((a, v) => a + v.diskProvGB, 0);
  const usedStorageGB = vms.reduce((a, v) => a + v.diskUsedGB, 0);

  const storagePct = provStorageGB > 0 ? (usedStorageGB / provStorageGB) * 100 : NaN;

  // pCPU logic = CPU cores vật lý × hệ số Hyperthreading (mặc định 2) — khớp cách vCenter tính số pCPU khả dụng cho VM.
  const htFactor = Math.max(1, appState.policy.htFactor || 2);
  const totalLogicalCores = totalCores * htFactor;
  const cpuOvercommit = totalLogicalCores > 0 ? usedVcpu / totalLogicalCores : NaN;
  const ramOvercommit = totalRamGB > 0 ? usedRamGB / totalRamGB : NaN;

  // CPU%/RAM% hiển thị (thanh bar, status) đều tinh theo mức độ đã dùng "chỗ overcommit cho phép":
  // % = (overcommit thực tế / ngưỡng overcommit cấu hình) x 100. Vượt 100% tức overcommit thực tế đã vượt ngưỡng cho phép.
  const cpuOcMax = appState.policy.cpuOvercommitMax;
  const ramOcMax = appState.policy.ramOvercommitMax;
  const cpuPct = (isFinite(cpuOvercommit) && cpuOcMax > 0) ? (cpuOvercommit / cpuOcMax) * 100 : NaN;
  const ramPct = (isFinite(ramOvercommit) && ramOcMax > 0) ? (ramOvercommit / ramOcMax) * 100 : NaN;

  return {
    hostCount: hosts.length,
    vmCount: vms.length,
    poweredOnCount: poweredOn.length,
    poweredOffCount: vms.length - poweredOn.length,
    totalCores, totalLogicalCores, htFactor, totalRamGB, provStorageGB, usedStorageGB,
    usedVcpu, usedRamGB,
    freeCores: Math.max(0, totalCores - usedVcpu),
    freeLogicalCores: Math.max(0, totalLogicalCores - usedVcpu),
    freeRamGB: Math.max(0, totalRamGB - usedRamGB),
    freeStorageGB: Math.max(0, provStorageGB - usedStorageGB),
    cpuPct, ramPct, storagePct,
    cpuOvercommit, ramOvercommit
  };
}

function getFilteredHosts() {
  return appState.hosts.filter(h => {
    if (appState.filters.cluster !== 'all' && h.cluster !== appState.filters.cluster) return false;
    if (appState.filters.host !== 'all' && h.host !== appState.filters.host) return false;
    return true;
  });
}

function getFilteredVms() {
  return appState.vms.filter(v => {
    if (appState.filters.cluster !== 'all' && v.cluster !== appState.filters.cluster) return false;
    if (appState.filters.host !== 'all' && v.host !== appState.filters.host) return false;
    return true;
  });
}

function getClusterList() {
  const set = new Set();
  appState.hosts.forEach(h => set.add(h.cluster));
  appState.vms.forEach(v => set.add(v.cluster));
  return Array.from(set).sort((a, b) => a.localeCompare(b));
}

function getHostList(clusterFilter) {
  const set = new Set();
  appState.hosts.forEach(h => { if (clusterFilter === 'all' || !clusterFilter || h.cluster === clusterFilter) set.add(h.host); });
  return Array.from(set).sort((a, b) => a.localeCompare(b));
}

// clusters === null means "no cluster filter applied" (every host, from any cluster).
// clusters === [] means "filtered down to zero clusters" (no host qualifies).
function getHostsForClusters(clusters) {
  if (clusters === null) return getHostList('all');
  const allowed = new Set(clusters);
  const set = new Set();
  appState.hosts.forEach(h => { if (allowed.has(h.cluster)) set.add(h.host); });
  return Array.from(set).sort((a, b) => a.localeCompare(b));
}

// One pass: [{ vcenterKey, name, hosts, vms }] per (vCenter, cluster) pair, sorted by (name, vcenterKey) by code point
// — same as capacity.py cluster_groups(). Missing vcenterKey -> ''. Same-named clusters on different vCenters never share load.
function buildClusterGroups() {
  const groups = new Map();
  const add = (r, kind) => {
    if (!r.cluster) return;
    const vcenterKey = r.vcenterKey || '';
    const k = `${r.cluster}\u0000${vcenterKey}`;
    if (!groups.has(k)) groups.set(k, { vcenterKey, name: r.cluster, hosts: [], vms: [] });
    groups.get(k)[kind].push(r);
  };
  appState.hosts.forEach(h => add(h, 'hosts'));
  appState.vms.forEach(v => add(v, 'vms'));
  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  return Array.from(groups.values()).sort((a, b) => cmp(a.name, b.name) || cmp(a.vcenterKey, b.vcenterKey));
}

// Display name: the bare name, or "name · vcenterKey" when the name repeats across vCenters.
function clusterLabels(groups) {
  const count = new Map();
  groups.forEach(g => count.set(g.name, (count.get(g.name) || 0) + 1));
  return groups.map(g => (count.get(g.name) > 1 && g.vcenterKey ? `${g.name} · ${g.vcenterKey}` : g.name));
}

// Memo keyed on the data arrays (replaced on every load) + policy JSON; callers must not mutate the result.
const _memo = { key: null, ref: null, vms: null, clusters: null, findings: null, ha: null, reclaim: null };
function _memoFor() {
  const key = JSON.stringify(appState.policy);
  if (_memo.ref !== appState.hosts || _memo.vms !== appState.vms || _memo.key !== key) {
    Object.assign(_memo, { ref: appState.hosts, vms: appState.vms, key, clusters: null, findings: null, ha: null, reclaim: null });
  }
  return _memo;
}

function buildClusterRows() {
  const m = _memoFor();
  return m.clusters || (m.clusters = _buildClusterRows());
}

// Lose-the-biggest-host check for one cluster (hosts, vms) — same as capacity.evaluate_ha_headroom: CPU against losing the
// host with most cores, RAM against the host with most RAM. Fewer than 2 hosts -> { eligible: false }.
function haHeadroomOf(hosts, vms) {
  if (hosts.length < 2) return { eligible: false, hosts: hosts.length };
  const P = appState.policy;
  const htFactor = Math.max(1, P.htFactor || 2);
  const cores = h => h.cores || 0, ram = h => h.ramGB || 0;
  const biggest = (pick) => hosts.reduce((a, x) => (pick(x) > pick(a) ? x : a), hosts[0]);   // first maximum, like Python max()
  const bigCpu = biggest(cores), bigRam = biggest(ram);
  const remainingLogical = (hosts.reduce((a, h) => a + cores(h), 0) - cores(bigCpu)) * htFactor;
  const remainingRam = hosts.reduce((a, h) => a + ram(h), 0) - ram(bigRam);
  const model = buildCapacityModel(hosts, vms);
  const cpuOcAfter = remainingLogical > 0 ? model.usedVcpu / remainingLogical : Infinity;
  const ramOcAfter = remainingRam > 0 ? model.usedRamGB / remainingRam : Infinity;
  const cpuPctAfter = P.cpuOvercommitMax > 0 ? (cpuOcAfter / P.cpuOvercommitMax) * 100 : NaN;
  const ramPctAfter = P.ramOvercommitMax > 0 ? (ramOcAfter / P.ramOvercommitMax) * 100 : NaN;
  return {
    eligible: true, hosts: hosts.length,
    largestHost: (!isFinite(ramPctAfter) || (isFinite(cpuPctAfter) && cpuPctAfter >= ramPctAfter) ? bigCpu : bigRam).host,
    overNow: [model.cpuPct, model.ramPct].some(v => isFinite(v) && v > 100),
    cpuPctAfter, ramPctAfter,
    survives: isFinite(cpuPctAfter) && isFinite(ramPctAfter) && cpuPctAfter <= 100 && ramPctAfter <= 100,
  };
}

// One row per (vCenter, cluster), same order as buildClusterRows(); memoised.
function evaluateHaHeadroom() {
  const m = _memoFor();
  if (m.ha) return m.ha;
  const groups = buildClusterGroups(), labels = clusterLabels(groups);
  return (m.ha = groups.map((g, i) => ({ cluster: g.name, vcenterKey: g.vcenterKey, label: labels[i], ...haHeadroomOf(g.hosts, g.vms) })));
}

function clusterKey(vcenterKey, name) { return `${vcenterKey || ''}\u0000${name}`; }

// Mirrors capacity.right_vcpu: vCPU a VM needs when at least 2 fewer than it has, else null.
function rightVcpu(v) {
  const vcpu = Math.trunc(v.vcpu || 0), known = [v.cpuBusyPct, v.cpuPeakPct, v.cpuDays].every(Number.isFinite);
  if (!v.isPoweredOn || vcpu < 4 || !known || v.cpuDays < 14 || v.cpuHold) return null;
  let n = Math.max(Math.ceil(vcpu / 2), Math.ceil(vcpu * v.cpuBusyPct / 70), Math.ceil(vcpu * v.cpuPeakPct / 100));
  n += n % 2;
  return n <= vcpu - 2 ? n : null;
}

// Reference-only reclaim per cluster from the compliance findings: whole off / idle VMs plus vCPU above the right size
// (rightVcpu). Map clusterKey -> { vcpu, ramGB, vms }.
function clusterReclaim() {
  const m = _memoFor();
  if (m.reclaim) return m.reclaim;
  const vmOf = new Map();
  appState.vms.forEach(v => { const k = `${v.vcenterKey || ''}\u0000${v.vm}`; if (!vmOf.has(k)) vmOf.set(k, v); });
  const out = new Map(), seen = new Set();
  const bucket = f => { const k = clusterKey(f.vcenterKey, f.cluster); if (!out.has(k)) out.set(k, { vcpu: 0, ramGB: 0, vms: 0 }); return out.get(k); };
  const fs = buildComplianceFindings();
  for (const pass of [['vm_off', 'vm_idle'], ['vm_overprovision']]) {   // a VM reclaimed whole is not counted again for vCPU
    for (const f of fs) {
      if (!pass.includes(f.type)) continue;
      const vk = `${f.vcenterKey || ''}\u0000${f.entity}`, v = vmOf.get(vk);
      if (!v || seen.has(vk)) continue;
      let vcpu = v.vcpu, ramGB = v.ramGB;
      if (f.type === 'vm_overprovision') {
        vcpu = Math.max(0, v.vcpu - f.vcpuAfter);
        ramGB = 0;
      }
      const b = bucket(f);
      b.vcpu += vcpu; b.ramGB += ramGB; b.vms += 1; seen.add(vk);
    }
  }
  return (m.reclaim = out);
}

function _buildClusterRows() {
  const groups = buildClusterGroups();
  const labels = clusterLabels(groups);
  return groups.map(({ vcenterKey, name, hosts, vms }, i) => {
    const model = buildCapacityModel(hosts, vms);
    // CPU%/RAM% đã được tính theo overcommit ratio / ngưỡng overcommit (xem buildCapacityModel) nên dùng ngưỡng cố định 80%/100% để đánh giá: <80% AN TOÀN, 80-100% THEO DÕI, >100% nghĩa là đã vượt ngưỡng overcommit cấu hình.
    const cpuStatus = getStatusForPct(model.cpuPct, 80, 100);
    const ramStatus = getStatusForPct(model.ramPct, 80, 100);
    const dsStatus = getStatusForPct(model.storagePct, appState.policy.dsWarn, appState.policy.dsHigh);
    // Status tổng chỉ dựa trên CPU/RAM (đã gắn overcommit) — không tính storage (dùng shared SAN, không thuộc phạm vi compliance).
    const overall = combineStatus(cpuStatus, ramStatus);
    return { name, vcenterKey, label: labels[i], hosts: hosts.length, vms: vms.length, model, cpuStatus, ramStatus, dsStatus, overall };
  });
}

function buildHostRows() {
  const onHost = new Map();                 // one pass over the VMs (was hosts × VMs), same order inside a host — capacity.py
  for (const v of appState.vms) {
    if (!v.isPoweredOn) continue;
    const k = `${v.host}\u0000${v.cluster}`;
    if (!onHost.has(k)) onHost.set(k, []);
    onHost.get(k).push(v);
  }
  return appState.hosts.map(h => {
    const vmsOnHost = onHost.get(`${h.host}\u0000${h.cluster}`) || [];
    const vcpuUsed = vmsOnHost.reduce((a, v) => a + v.vcpu, 0);
    const ramUsedGB = vmsOnHost.reduce((a, v) => a + v.ramGB, 0);
    // Overcommit ratio cấp host (vCPU:pCPU logic, vRAM:pRAM) - giống cách tính cấp cluster, pCPU logic = cores × hệ số Hyperthreading.
    const htFactor = Math.max(1, appState.policy.htFactor || 2);
    const logicalCores = h.cores * htFactor;
    const cpuOvercommit = logicalCores > 0 ? vcpuUsed / logicalCores : NaN;
    const ramOvercommit = h.ramGB > 0 ? ramUsedGB / h.ramGB : NaN;
    const cpuAllocPct = logicalCores > 0 ? (vcpuUsed / logicalCores) * 100 : NaN;
    const ramAllocPct = h.ramGB > 0 ? (ramUsedGB / h.ramGB) * 100 : NaN;
    // CPU%/RAM% hiển thị = (overcommit thực tế cấp host / ngưỡng overcommit cấu hình) x 100 — nhất quán với cấp cluster.
    const cpuOcMax = appState.policy.cpuOvercommitMax;
    const ramOcMax = appState.policy.ramOvercommitMax;
    const cpuPct = (isFinite(cpuOvercommit) && cpuOcMax > 0) ? (cpuOvercommit / cpuOcMax) * 100 : NaN;
    const ramPct = (isFinite(ramOvercommit) && ramOcMax > 0) ? (ramOvercommit / ramOcMax) * 100 : NaN;
    const cpuStatus = getStatusForPct(cpuPct, 80, 100);
    const ramStatus = getStatusForPct(ramPct, 80, 100);
    const overall = combineStatus(cpuStatus, ramStatus);
    return { ...h, vcpuUsed, ramUsedGB, cpuAllocPct, ramAllocPct, cpuOvercommit, ramOvercommit, cpuPct, ramPct, vmCount: vmsOnHost.length, cpuStatus, ramStatus, overall };
  });
}

function buildDatastoreRows() {
  const map = new Map();
  appState.vms.forEach(v => {
    const key = v.datastore || 'UNKNOWN';
    if (!map.has(key)) map.set(key, { name: key, provGB: 0, usedGB: 0, vmCount: 0 });
    const d = map.get(key);
    d.provGB += v.diskProvGB;
    d.usedGB += v.diskUsedGB;
    d.vmCount += 1;
  });
  return Array.from(map.values()).map(d => {
    const pct = d.provGB > 0 ? (d.usedGB / d.provGB) * 100 : NaN;
    return { ...d, pct, status: getStatusForPct(pct, appState.policy.dsWarn, appState.policy.dsHigh) };
  }).sort((a, b) => (isFinite(b.pct) ? b.pct : -Infinity) - (isFinite(a.pct) ? a.pct : -Infinity) || 0);
}
/* =========================================================
   Compliance checks
   ========================================================= */

const FINDING_PREFIX = {
  host_cpu: 'HCPU', host_ram: 'HRAM', overcommit_cpu: 'CCPU', overcommit_ram: 'CRAM',
  vm_idle: 'IDLE', vm_off: 'POFF', vm_overprovision: 'OVP'
};

// Mã đối soát — must match backend/app/capacity.py finding_code() (FNV-1a 32-bit
// over "type|vcenterKey|cluster|entity", 5 uppercase hex chars) so PDF and web agree.
// vcenterKey disambiguates identical host/VM names and same-named clusters across vCenters
// (cluster findings carry the cluster's vcenterKey since the (vCenter, cluster) grouping — CCPU / CRAM codes changed once).
function findingCode(type, cluster, entity, vcenterKey) {
  const bytes = new TextEncoder().encode(`${type}|${vcenterKey || ''}|${cluster || ''}|${entity || ''}`);
  let h = 0x811c9dc5;
  for (const b of bytes) { h ^= b; h = Math.imul(h, 0x01000193) >>> 0; }
  return `${FINDING_PREFIX[type] || 'FND'}-${h.toString(16).toUpperCase().padStart(8, '0').slice(0, 5)}`;
}

function buildComplianceFindings() {
  const m = _memoFor();
  return m.findings || (m.findings = _buildComplianceFindings());
}

function _buildComplianceFindings() {
  const findings = [];
  const P = appState.policy;
  const overAmount = (used, limit, physical) => fmtInt(Math.max(1, Math.ceil(used - limit * physical - 1e-9)));     // capacity.py::_over

  // 1. Host CPU/RAM vượt ngưỡng overcommit (CPU%/RAM% = overcommit thực tế / ngưỡng overcommit cấu hình x 100)
  buildHostRows().forEach(h => {
    if (isFinite(h.cpuPct) && h.cpuPct >= 80) {
      findings.push({
        severity: h.cpuPct > 100 ? 'critical' : 'warning', level: h.cpuStatus.cls,     // level: the same word as the host card (100 % = CẢNH BÁO)
        type: 'host_cpu',
        typeLabel: 'Host CPU sát / vượt ngưỡng',
        entity: h.host, cluster: h.cluster, vcenterKey: h.vcenterKey || '',
        metric: `CPU overcommit ${fmtNum(h.cpuOvercommit,2)}x (ngưỡng ${fmtNum(P.cpuOvercommitMax,1)}x) — ${fmtInt(h.vcpuUsed)}/${fmtInt(h.cores * (P.htFactor||2))} pCPU logic (${fmtInt(h.cores)} core vật lý × HT${fmtNum(P.htFactor||2,0)}), ${fmtPct(h.cpuPct)} ngưỡng`,
        recommendation: h.cpuPct > 100 ? `Cần dời ít nhất ${overAmount(h.vcpuUsed, P.cpuOvercommitMax, h.cores * Math.max(1, P.htFactor || 2))} vCPU khỏi host (hoặc bổ sung host) để về dưới ngưỡng.` : 'Overcommit CPU đã sát ngưỡng — cân nhắc vMotion VM sang host khác hoặc lên kế hoạch bổ sung năng lực CPU.'
      });
    }
    if (isFinite(h.ramPct) && h.ramPct >= 80) {
      findings.push({
        severity: h.ramPct > 100 ? 'critical' : 'warning', level: h.ramStatus.cls,     // level: the same word as the host card (100 % = CẢNH BÁO)
        type: 'host_ram',
        typeLabel: 'Host RAM sát / vượt ngưỡng',
        entity: h.host, cluster: h.cluster, vcenterKey: h.vcenterKey || '',
        metric: `RAM overcommit ${fmtNum(h.ramOvercommit,2)}x (ngưỡng ${fmtNum(P.ramOvercommitMax,1)}x) — ${fmtNum(h.ramUsedGB)}/${fmtNum(h.ramGB)} GB, ${fmtPct(h.ramPct)} ngưỡng`,
        recommendation: h.ramPct > 100 ? `Cần dời ít nhất ${overAmount(h.ramUsedGB, P.ramOvercommitMax, h.ramGB)} GB RAM khỏi host (hoặc bổ sung RAM) để về dưới ngưỡng.` : 'Overcommit RAM đã sát ngưỡng — theo dõi sát, cân nhắc bổ sung RAM hoặc cân bằng lại workload.'
      });
    }
  });

  // 2. Overcommit ratio vượt ngưỡng ở cấp cluster (vCPU:pCPU, vRAM:pRAM)
  buildClusterRows().forEach(c => {
    const cpuOc = c.model.cpuOvercommit;
    if (isFinite(cpuOc) && cpuOc > P.cpuOvercommitMax) {
      findings.push({
        severity: cpuOc > P.cpuOvercommitMax * 1.25 ? 'critical' : 'warning',
        type: 'overcommit_cpu',
        typeLabel: 'Overcommit ratio vượt ngưỡng (CPU)',
        entity: c.name, cluster: c.name, vcenterKey: c.vcenterKey,
        metric: `CPU overcommit ${fmtX(cpuOc)} (ngưỡng ${fmtNum(P.cpuOvercommitMax,1)}x)`,
        recommendation: `Giảm ít nhất ${overAmount(c.model.usedVcpu, P.cpuOvercommitMax, c.model.totalLogicalCores)} vCPU cấp cho VM, hoặc bổ sung host, để cluster về dưới ngưỡng.`
      });
    }
    const ramOc = c.model.ramOvercommit;
    if (isFinite(ramOc) && ramOc > P.ramOvercommitMax) {
      findings.push({
        severity: ramOc > P.ramOvercommitMax * 1.25 ? 'critical' : 'warning',
        type: 'overcommit_ram',
        typeLabel: 'Overcommit ratio vượt ngưỡng (RAM)',
        entity: c.name, cluster: c.name, vcenterKey: c.vcenterKey,
        metric: `RAM overcommit ${fmtX(ramOc)} (ngưỡng ${fmtNum(P.ramOvercommitMax,1)}x)`,
        recommendation: `Giảm ít nhất ${overAmount(c.model.usedRamGB, P.ramOvercommitMax, c.model.totalRamGB)} GB RAM cấp cho VM, hoặc bổ sung RAM, để cluster về dưới ngưỡng.`
      });
    }
  });

  // 3. VM idle lâu / tắt lâu / over-provision CPU — chỉ tập trung compliance resource CPU/RAM,
  // bỏ kiểm tra storage/datastore vì hạ tầng dùng shared SAN storage.
  appState.vms.forEach(v => {
    if (v.isPoweredOn && isFinite(v.lastActivityDays) && v.lastActivityDays >= P.idleDays) {
      findings.push({
        severity: v.lastActivityDays >= P.idleDays * 2 ? 'critical' : 'warning',
        type: 'vm_idle',
        typeLabel: 'VM idle lâu',
        entity: v.vm, cluster: v.cluster, vcenterKey: v.vcenterKey || '', ip: v.ipAddress || '', host: v.host || '',
        metric: `Không hoạt động ${fmtInt(v.lastActivityDays)} ngày`,
        recommendation: 'Xác nhận với owner; cân nhắc decommission hoặc thu hồi tài nguyên nếu không còn dùng.'
      });
    }
    if (!v.isPoweredOn && isFinite(v.powerOffDays) && v.powerOffDays >= P.idleDays) {
      findings.push({
        severity: v.powerOffDays >= P.idleDays * 3 ? 'critical' : 'warning',
        type: 'vm_off',
        typeLabel: 'VM tắt lâu',
        entity: v.vm, cluster: v.cluster, vcenterKey: v.vcenterKey || '', ip: v.ipAddress || '', host: v.host || '',
        metric: `Đã tắt ${fmtInt(v.powerOffDays)} ngày`,
        recommendation: 'VM tắt lâu ngày vẫn giữ reservation vCPU/RAM — cân nhắc decommission để thu hồi tài nguyên.'
      });
    }
    const after = rightVcpu(v);
    if (after) {
      findings.push({
        severity: 'info',
        type: 'vm_overprovision',
        typeLabel: 'VM cấp dư vCPU',
        entity: v.vm, cluster: v.cluster, vcenterKey: v.vcenterKey || '', ip: v.ipAddress || '', host: v.host || '',
        metric: `${fmtInt(v.vcpu)} vCPU cấp phát, lúc bận nhất trong ngày dùng ${fmtPct(v.cpuBusyPct)} (cao nhất ${fmtPct(v.cpuPeakPct)}, đo ${fmtInt(v.cpuDays)} ngày)`,
        recommendation: `Đủ dùng với ${after} vCPU: thống nhất với owner, kiểm tra VM không bị đặt CPU limit rồi giảm vCPU.`, vcpuAfter: after
      });
    }
  });

  findings.forEach(f => { f.code = findingCode(f.type, f.cluster, f.entity, f.vcenterKey); });
  return findings;
}

const findingLevel = (f) => f.level || { critical: 'crit', warning: 'warn', info: 'info' }[f.severity];
const FINDING_ORDER = { crit: 0, bad: 1, warn: 2, info: 3 };

function getFilteredCompliance() {
  const P = appState.compliance;
  let findings = buildComplianceFindings();

  // apply cluster/host global filters
  findings = findings.filter(f => {
    if (appState.filters.cluster !== 'all' && f.cluster !== '—' && f.cluster !== appState.filters.cluster) return false;
    const hf = appState.filters.host;
    if (hf !== 'all') {   // host filter: host findings by host, VM findings by the VM's host, cluster findings if the cluster holds it
      if (/^host_/.test(f.type)) return f.entity === hf;
      if (/^vm_/.test(f.type)) return f.host === hf;
      return appState.hosts.some(h => h.host === hf && h.cluster === f.cluster && (h.vcenterKey || '') === (f.vcenterKey || ''));
    }
    return true;
  });

  if (P.severity !== 'all') findings = findings.filter(f => findingLevel(f) === P.severity);
  if (P.type !== 'all') findings = findings.filter(f => f.type === P.type);
  if (P.search.trim()) {
    const q = P.search.trim().toLowerCase();
    findings = findings.filter(f => (f.code + ' ' + f.entity + ' ' + f.cluster + ' ' + f.typeLabel + ' ' + (f.ip || '')).toLowerCase().includes(q));
  }

  findings.sort((a, b) => FINDING_ORDER[findingLevel(a)] - FINDING_ORDER[findingLevel(b)]);
  return findings;
}
/* =========================================================
   Sample data, validation banner, export CSV/HTML
   ========================================================= */

function daysAgoISO(days) { return new Date(Date.now() - days * 86400000).toISOString(); }

function loadSampleData() {
  appState.hostsRaw = [
    { Cluster:'Cluster-Prod-A', Host:'esx-a-01', 'CPUs':'64', 'Memory GB':'512', 'CPU Usage %':'62', 'Memory Usage %':'70' },
    { Cluster:'Cluster-Prod-A', Host:'esx-a-02', 'CPUs':'64', 'Memory GB':'512', 'CPU Usage %':'58', 'Memory Usage %':'65' },
    { Cluster:'Cluster-Prod-A', Host:'esx-a-03', 'CPUs':'64', 'Memory GB':'512', 'CPU Usage %':'91', 'Memory Usage %':'88' },
    { Cluster:'Cluster-Prod-B', Host:'esx-b-01', 'CPUs':'48', 'Memory GB':'384', 'CPU Usage %':'35', 'Memory Usage %':'40' },
    { Cluster:'Cluster-Prod-B', Host:'esx-b-02', 'CPUs':'48', 'Memory GB':'384', 'CPU Usage %':'28', 'Memory Usage %':'33' },
    { Cluster:'Cluster-DR', Host:'esx-dr-01', 'CPUs':'32', 'Memory GB':'256', 'CPU Usage %':'12', 'Memory Usage %':'15' },
    { Cluster:'Cluster-DR', Host:'esx-dr-02', 'CPUs':'32', 'Memory GB':'256', 'CPU Usage %':'10', 'Memory Usage %':'14' }
  ];

  appState.vmsRaw = [
    { Cluster:'Cluster-Prod-A', Host:'esx-a-01', Name:'app-web-01', 'Power State':'Powered On', 'CPUs':'8', 'Memory GB':'16', 'Provisioned GB':'300', 'Used GB':'210', 'IP Address':'10.0.0.11', Datastore:'DS-A1', 'CPU Usage %':'45', 'Last Activity': daysAgoISO(2) },
    { Cluster:'Cluster-Prod-A', Host:'esx-a-02', Name:'db-core-01', 'Power State':'Powered On', 'CPUs':'16', 'Memory GB':'64', 'Provisioned GB':'800', 'Used GB':'620', 'IP Address':'10.0.0.12', Datastore:'DS-A1', 'CPU Usage %':'70', 'Last Activity': daysAgoISO(1) },
    { Cluster:'Cluster-Prod-A', Host:'esx-a-03', Name:'app-web-02', 'Power State':'Powered On', 'CPUs':'8', 'Memory GB':'16', 'Provisioned GB':'250', 'Used GB':'90', 'IP Address':'10.0.0.13', Datastore:'DS-A2', 'CPU Usage %':'8', 'Last Activity': daysAgoISO(45) },
    { Cluster:'Cluster-Prod-A', Host:'esx-a-03', Name:'legacy-svc-01', 'Power State':'Powered Off', 'CPUs':'4', 'Memory GB':'8', 'Provisioned GB':'150', 'Used GB':'60', 'IP Address':'10.0.0.14', Datastore:'DS-A2', 'Power Off Date': daysAgoISO(120) },
    { Cluster:'Cluster-Prod-A', Host:'esx-a-01', Name:'batch-job-01', 'Power State':'Powered On', 'CPUs':'12', 'Memory GB':'32', 'Provisioned GB':'400', 'Used GB':'110', 'IP Address':'10.0.0.15', Datastore:'DS-A1', 'CPU Usage %':'6', 'Last Activity': daysAgoISO(60) },
    { Cluster:'Cluster-Prod-B', Host:'esx-b-01', Name:'app-b-01', 'Power State':'Powered On', 'CPUs':'12', 'Memory GB':'32', 'Provisioned GB':'250', 'Used GB':'160', 'IP Address':'10.0.1.11', Datastore:'DS-B1', 'CPU Usage %':'38', 'Last Activity': daysAgoISO(0) },
    { Cluster:'Cluster-Prod-B', Host:'esx-b-02', Name:'db-b-01', 'Power State':'Powered On', 'CPUs':'12', 'Memory GB':'48', 'Provisioned GB':'400', 'Used GB':'380', 'IP Address':'10.0.1.12', Datastore:'DS-B1', 'CPU Usage %':'55', 'Last Activity': daysAgoISO(1) },
    { Cluster:'Cluster-Prod-B', Host:'esx-b-01', Name:'cache-b-01', 'Power State':'Powered Off', 'CPUs':'4', 'Memory GB':'16', 'Provisioned GB':'80', 'Used GB':'40', 'IP Address':'10.0.1.13', Datastore:'DS-B2', 'Power Off Date': daysAgoISO(15) },
    { Cluster:'Cluster-DR', Host:'esx-dr-01', Name:'dr-standby-01', 'Power State':'Powered Off', 'CPUs':'8', 'Memory GB':'32', 'Provisioned GB':'300', 'Used GB':'150', 'IP Address':'10.0.2.11', Datastore:'DS-DR1', 'Power Off Date': daysAgoISO(200) },
    { Cluster:'Cluster-DR', Host:'esx-dr-02', Name:'dr-standby-02', 'Power State':'Powered Off', 'CPUs':'8', 'Memory GB':'32', 'Provisioned GB':'300', 'Used GB':'140', 'IP Address':'10.0.2.12', Datastore:'DS-DR1', 'Power Off Date': daysAgoISO(200) }
  ];

  appState.reportTimestamp = new Date().toISOString();
  rebuildFromRaw();
  refreshAll();
}

const VB_CLOSE = '<button class="btn icon-btn vb-close" type="button" data-banner-close aria-label="Đóng thông báo" title="Đóng">×</button>';
/* opts.title names what failed; opts.retry = selector of the button that starts it again. The banner leaves with the page (app.js). */
function showValidationBanner(errors, warnings, info = [], opts = {}) {
  const banner = $('#validationBanner');
  if (!errors.length && !warnings.length && !info.length) { banner.classList.remove('show', 'error', 'warn', 'info'); banner.innerHTML = ''; return; }
  banner.classList.add('show');
  banner.classList.toggle('error', errors.length > 0);
  banner.classList.toggle('warn', errors.length === 0 && warnings.length > 0);
  banner.classList.toggle('info', !errors.length && !warnings.length);
  if (!errors.length && !warnings.length) { banner.innerHTML = info.map(i => `<span>${esc(i)}</span>`).join(' '); return; }
  let html = '';
  if (errors.length === 1) html += `<strong>${esc(opts.title || 'Chưa thực hiện được')}:</strong> ${esc(errors[0])}`;
  else if (errors.length) html += `<strong>${errors.length} lỗi dữ liệu:</strong><ul>${errors.slice(0,8).map(e => `<li>${esc(e)}</li>`).join('')}</ul>`;
  if (warnings.length) html += `<strong>${warnings.length} cảnh báo:</strong><ul>${warnings.slice(0,8).map(w => `<li>${esc(w)}</li>`).join('')}</ul>`;
  if (opts.retry) html += ` <button class="btn btn-secondary btn-sm" type="button" data-banner-retry="${esc(opts.retry)}">Thử lại</button>`;
  banner.innerHTML = VB_CLOSE + html;
}

function rebuildFromRaw() {
  appState.policy.idleDays = Math.max(1, cleanNum($('#idleThresholdInput').value) || 30);
  appState.policy.cpuOvercommitMax = Math.max(0.1, decimalNum($('#cpuOvercommitInput').value) || 6);
  appState.policy.ramOvercommitMax = Math.max(0.1, decimalNum($('#ramOvercommitInput').value) || 1.0);
  appState.policy.htFactor = Math.max(1, decimalNum($('#htFactorInput').value) || 2);
  // No raw rows staged (data came from a live vCenter sync or was already
  // loaded from the server via data/latest) — nothing to re-parse.
  // Keep the already-normalized appState.hosts/vms as-is; only the policy
  // thresholds above changed, and every render function reads those live.
  if (!appState.hostsRaw.length && !appState.vmsRaw.length) return;
  const { hosts, vms, errors, warnings } = normalizeAndValidate(appState.hostsRaw, appState.vmsRaw);
  appState.hosts = hosts;
  appState.vms = vms;
  appState.validation = { errors, warnings };
  showValidationBanner(errors, warnings);
}

async function loadFileInput(input, target) {
  const file = input.files && input.files[0];
  if (!file) return;
  try {
    const text = await readFile(file);
    let rows = parseInputText(text, file.name);
    // SA5 / A4: unfamiliar layout → saved mapping, or ask the user (AI can pre-fill) before parsing.
    if (typeof importMapRows === 'function') rows = await importMapRows(rows, target === 'hostsRaw' ? 'hosts' : 'vms', file.name);
    appState[target] = rows;
    appState.reportTimestamp = new Date().toISOString();
    rebuildFromRaw();
    refreshAll();
    if (typeof persistImportIfReady === 'function') persistImportIfReady();
  } catch (err) {
    showValidationBanner([`Không thể đọc file "${file.name}": ${err.message}`], []);
  }
}

/* =========================================================
   Filters, view switching, bindings, refreshAll, init
   ========================================================= */

function populateFilterSelects() {
  const clusterSel = $('#filterCluster');
  const hostSel = $('#filterHost');
  const clusters = getClusterList();

  const prevCluster = appState.filters.cluster;
  clusterSel.innerHTML = `<option value="all">Tất cả cluster</option>` + clusters.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
  appState.filters.cluster = clusters.includes(prevCluster) ? prevCluster : 'all';
  clusterSel.value = appState.filters.cluster;

  const hosts = getHostList(appState.filters.cluster);
  const prevHost = appState.filters.host;
  hostSel.innerHTML = `<option value="all">Tất cả host</option>` + hosts.map(h => `<option value="${esc(h)}">${esc(h)}</option>`).join('');
  appState.filters.host = hosts.includes(prevHost) ? prevHost : 'all';
  hostSel.value = appState.filters.host;

  $('#dataFootprint').textContent = `${fmtInt(getFilteredHosts().length)} host · ${fmtInt(getFilteredVms().length)} VM`;      // same scope as the page

  if (typeof populatePdfScopeFilter === 'function') populatePdfScopeFilter();
}

function syncViewSections() {
  if (typeof routeMissing === 'string') return;         // the "Không có trang này" page stays until the next navigation
  $$('.view-section').forEach(sec => sec.classList.add('hidden'));
  const view = VIEWS[appState.view] || VIEWS.dashboard;
  const target = $(view.section);
  if (target) target.classList.remove('hidden');
  // Settings: one tab of panels at a time (Cài đặt → Tiêu chí & ngưỡng / Nguồn dữ liệu / …).
  const sub = appState.settingsSub || 'criteria';
  $$('#viewSettings [data-set-tab]').forEach(el => el.classList.toggle('set-off', el.dataset.setTab !== sub));
  if (appState.view === 'settings' && VIEWS.settings.tabRender[sub]) VIEWS.settings.tabRender[sub]();
  document.body.dataset.view = appState.view;
  if (typeof syncNavState === 'function') syncNavState();
  // AI buttons outside page renderers (Hỏi ICO in the top bar, Sizing): show when their task is on.
  if (typeof aiGate === 'function' && currentUser) { aiGate(document.querySelector('.topbar')); aiGate($('#viewSizing')); }
}

function renderActiveView() {
  renderView(appState.view);               // routes.js: how each view renders (+ lazy module)
}

function refreshAll() {
  populateFilterSelects();
  syncViewSections();
  renderActiveView();
}

function bindGlobalInteractions() {
  $('#hostFile').addEventListener('change', e => loadFileInput(e.target, 'hostsRaw'));
  $('#vmFile').addEventListener('change', e => loadFileInput(e.target, 'vmsRaw'));
  $('#btnLoadSample').addEventListener('click', loadSampleData);
  const csvBtn = $('#btnExportCsv'); if (csvBtn) csvBtn.addEventListener('click', exportCsv);

  $('#btnResetAll').addEventListener('click', () => {
    appState.hostsRaw = []; appState.vmsRaw = []; appState.hosts = []; appState.vms = [];
    appState.reportTimestamp = null; appState.filters = { cluster:'all', host:'all' };
    appState.simHistory = []; showValidationBanner([], []);
    refreshAll();
  });


  $('#filterCluster').addEventListener('change', e => {
    appState.filters.cluster = e.target.value;
    appState.filters.host = 'all';
    refreshAll();
  });
  $('#filterHost').addEventListener('change', e => { appState.filters.host = e.target.value; refreshAll(); });

  $('#themeToggle').addEventListener('click', () => {
    const next = icoTheme.next();
    icoTheme.set(next);
    uiSetPref('theme', next);
  });

  $('#complianceSearch').addEventListener('input', e => { appState.compliance.search = e.target.value; renderComplianceTable(); renderComplianceKpis(); });
  $('#complianceSeverityFilter').addEventListener('change', e => { appState.compliance.severity = e.target.value; renderComplianceTable(); });
  $('#complianceTypeFilter').addEventListener('change', e => { appState.compliance.type = e.target.value; renderComplianceTable(); });

  $('#hostSearch').addEventListener('input', e => { appState.hostTableSearch = e.target.value; renderHostTable(); });
  $('#vmSearch').addEventListener('input', e => { appState.vmTableSearch = e.target.value; renderVmTable(); });
  $('#vmStatusFilter').addEventListener('change', e => { appState.vmStatusFilter = e.target.value; renderVmTable(); });
  $('#vmClusterFilter').addEventListener('change', e => { appState.vmClusterFilter = e.target.value; renderVmTable(); });
  ['#btnExportHostsXlsx', '#btnExportHostsXlsx2'].forEach(sel => { const b = $(sel); if (b) b.addEventListener('click', e => exportInventoryXlsx('hosts', e.currentTarget)); });
  ['#btnExportVmsXlsx', '#btnExportVmsXlsx2'].forEach(sel => { const b = $(sel); if (b) b.addEventListener('click', e => exportInventoryXlsx('vms', e.currentTarget)); });

  $('#whatifClusterSelect').addEventListener('change', e => { const i = e.target.value.indexOf('|'); appState.whatif.vc = e.target.value.slice(0, i); appState.whatif.cluster = e.target.value.slice(i + 1); renderSimForm(); });
  $$('#simTabs [data-sim]').forEach(btn => btn.addEventListener('click', () => {
    appState.whatif.tab = btn.dataset.sim;
    $('#simResultArea').classList.add('hidden');
    renderSimForm();
  }));
  $('#btnClearSimHistory').addEventListener('click', () => {
    const old = appState.simHistory;
    appState.simHistory = []; renderSimHistory();
    uiToast('Đã xoá lịch sử mô phỏng', { undo: () => { appState.simHistory = old.concat(appState.simHistory).slice(0, 12); renderSimHistory(); } });
  });
}
