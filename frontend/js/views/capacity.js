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
  return `<div class="mini-bar-cell">${uiBullet(pct)}<span class="num">${isFinite(pct) ? fmtPct(pct) : '—'}${extraLabel ? ' · ' + esc(extraLabel) : ''}</span></div>`;
}

/* The heaviest thing in scope: by level, then findings, "lose one host" (N+1), cluster, total. Pure: no DOM (test_ui_capacity_verdict.py). */
function capVerdict({ findings, hosts, ha, clusters, total }) {
  const items = [];
  const named = (label, pct, ram) => `${label}${isFinite(pct) ? ` ${ram} ${fmtPct(pct)}` : ''}`;
  const worstOf = (c) => (c.ramPct >= c.cpuPct || !isFinite(c.cpuPct) ? named(c.label, c.ramPct, 'RAM') : named(c.label, c.cpuPct, 'CPU'));
  const top = (list) => `${worstOf(list[0])}${list.length > 1 ? ` và ${fmtInt(list.length - 1)} cluster khác` : ''}`;
  for (const lv of ['crit', 'bad', 'warn']) {
    const at = findings.filter(f => findingLevel(f) === lv);
    const push = (text) => items.push({ lv, text });
    for (const [type, what, key] of [['host_ram', 'RAM', 'ramPct'], ['host_cpu', 'CPU', 'cpuPct']]) {
      const g = at.filter(f => f.type === type);
      if (!g.length) continue;
      const max = hosts.filter(h => g.some(f => f.entity === h.host && f.vcenterKey === (h.vcenterKey || ''))).sort((a, b) => b[key] - a[key])[0];
      push(`${fmtInt(g.length)} host ${lv === 'crit' ? 'vượt' : 'sát'} ngưỡng ${what}${max ? `, cao nhất ${max.host} ${fmtPct(max[key])}` : ''}`);
    }
    const oc = [...new Set(at.filter(f => /^overcommit_/.test(f.type)).map(f => `${f.cluster}${f.vcenterKey ? ` · ${f.vcenterKey}` : ''}`))];
    if (oc.length) push(`${fmtInt(oc.length)} cluster vượt mức overcommit cấu hình (${oc[0]})`);
    const vm = at.filter(f => f.type === 'vm_off' || f.type === 'vm_idle');
    if (vm.length) push(`${fmtInt(vm.length)} VM tắt hoặc không dùng quá lâu (${vm[0].entity})`);
    const n1 = ha.filter(h => h.level === lv);
    if (n1.length) push(`${fmtInt(n1.length)} cluster ${lv === 'crit' ? 'không chịu được mất 1 host' : 'sát ngưỡng nếu mất 1 host'} (${top(n1)})`);
    const cl = clusters.filter(c => c.level === lv);
    if (cl.length) push(`${fmtInt(cl.length)} cluster ${lv === 'crit' ? 'vượt' : 'sát'} ngưỡng (${top(cl)})`);
    if (total.level === lv) push(`Toàn phạm vi CPU ${fmtPct(total.cpuPct)}, RAM ${fmtPct(total.ramPct)} của ngưỡng overcommit`);
    if (total.dsLevel === lv) push(`Storage đã dùng ${fmtPct(total.dsPct)} dung lượng cấp phát`);
  }
  if (!items.length && total.level === 'na') return { level: 'na', sentence: 'Chưa tính được % overcommit: host trong phạm vi thiếu số CPU hoặc RAM.', points: [] };
  if (!items.length) return { level: 'ok', sentence: `Capacity an toàn: CPU và RAM còn dưới 80 % ngưỡng overcommit${ha.length ? ', kể cả khi mất 1 host' : ''}.`, points: [] };
  return { level: items[0].lv, sentence: `${items[0].text}.`, points: items.slice(1).map(i => `${i.text}.`) };      // one idea in the headline
}

/* One vCenter, one name: "DR · vc1" (cluster labels of core.js) reads "DR · DC1", as in the scope filter. */
const capLabel = (label, vc) => (vc && label.endsWith(` · ${vc}`) ? label.slice(0, -vc.length) + uiVcName(vc) : label);

/* With every vCenter shown, the cluster options are grouped by vCenter. A name two vCenters share stays one option (the filter is by name). */
function capGroupClusters() {
  const sel = $('#filterCluster');
  if (!sel || currentVcenterFilter !== 'all') return;
  const of = new Map();
  appState.hosts.forEach(h => { if (h.cluster) of.set(h.cluster, (of.get(h.cluster) || new Set()).add(h.vcenterKey || '')); });
  const groups = new Map();
  of.forEach((vcs, name) => { const g = vcs.size > 1 ? 'Có ở nhiều vCenter' : uiVcName([...vcs][0]) || 'Khác'; groups.set(g, [...(groups.get(g) || []), name]); });
  if (groups.size < 2 && !groups.has('Có ở nhiều vCenter')) return;
  const value = sel.value;
  sel.innerHTML = sel.options[0].outerHTML + [...groups].sort((a, b) => a[0].localeCompare(b[0])).map(([g, names]) =>
    `<optgroup label="${esc(g)}">${names.sort((a, b) => a.localeCompare(b)).map(n => `<option value="${esc(n)}">${esc(of.get(n).size > 1 ? `${n} (${[...of.get(n)].map(uiVcName).sort().join(' + ')})` : n)}</option>`).join('')}</optgroup>`).join('');
  sel.value = value;
}

/* The list on screen as plain "name<tab>IP" lines: to paste into a mail or a ticket to the owners. */
async function capCopyList(rows, what = 'tên, IP') {
  try { await navigator.clipboard.writeText(rows.map(r => r.filter(Boolean).join('\t')).join('\n')); uiToast(`Đã chép ${fmtInt(rows.length)} dòng (${what}).`); }
  catch (err) { uiToast('Trình duyệt không cho chép. Dùng “Xuất danh sách”.'); }
}

/* The Inbox exit of a verdict whose page counts objects, not jobs: the button says how the two numbers relate (text(n)). Beside the level pill, so the list starts no lower. */
function capInboxLine(box, sources, text) {
  if (typeof homeInboxOpen !== 'function') return;
  homeInboxOpen().then((d) => {
    const items = (d.items || []).filter(i => !i.ack && sources.includes(i.source));
    const v = box.matches('.verdict') ? box : box.querySelector('.verdict');
    if (!items.length || !v || v.querySelector('.verdict-inbox')) return;
    const to = sources.length === 1 ? `source=${sources[0]}` : 'entry=capacity';
    v.querySelector('.verdict-meta').insertAdjacentHTML('beforeend', `<span class="verdict-inbox"><a class="btn btn-ghost btn-sm" href="#/home?${to}">${esc(text(items.length))}${scopeActive() ? ' (toàn tổ chức)' : ''} · Mở Inbox<i data-lucide="arrow-right"></i></a></span>`);
    refreshIcons();
  }).catch(() => { /* optional line */ });
}

/* Who is on the Inbox item behind a detail pane, and "Nhận việc" (N). find(openItems) → that item; none = no block. */
function capWork(box, find) {
  const head = box && box.querySelector('.ui-dhead');
  if (!head || typeof homeInboxOpen !== 'function') return;
  const slot = Object.assign(document.createElement('div'), { className: 'cap-work' });
  head.after(slot);
  slot.draw = () => homeInboxOpen().then((d) => {
    const i = find((d.items || []).filter(x => !x.ack));
    if (!i) { slot.remove(); return; }
    const who = i.assignee, mine = who && currentUser && who.username === currentUser.username, many = i.objects > 1;
    slot.innerHTML = `<span>${many ? `Việc chung ${fmtInt(i.objects)} đối tượng trong Inbox` : 'Việc trong Inbox'}: <b>${who ? `${esc(mine ? 'bạn' : who.displayName)} đang xử lý` : 'chưa ai nhận'}</b></span>
      ${who || !uiCanEdit('home') ? '' : `<button class="btn btn-primary btn-sm" type="button" data-cap-take="${esc(i.key)}" title="Phím N">${many ? 'Nhận cả nhóm' : 'Nhận việc'}</button>`}
      <a class="link-btn" href="#/home?item=${esc(encodeURIComponent(i.key))}">Mở trong Inbox</a>`;
  }).catch(() => slot.remove());
  slot.draw();
}
/* The Inbox item that points at this very object: its own page + query, else a grouped row holding it. */
function capItemAt(page, query, vc) {
  const vcs = (x) => [x.entity, ...(x.links || []).map(l => l.entity)].filter(n => n && n.vc).map(n => n.vc);      // same name on two vCenters
  const at = (x) => x.page === page && decodeURIComponent(x.query || '') === query && (!vc || !vcs(x).length || vcs(x).includes(vc));
  return (items) => items.find(at) || items.find(i => i.objects > 1 && (i.events || []).some(at));
}
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-cap-take]');
  if (!b) return;
  const slot = b.closest('.cap-work'), key = b.dataset.capTake;
  const give = async (assignee) => {
    await api.home.assignItem({ body: { key, assignee } });
    homeInboxInvalidate();
    if (slot.isConnected) { await slot.draw(); (slot.querySelector('a, button') || slot).focus(); }
  };
  b.disabled = true;
  try { await give(currentUser.username); uiToast('Đã nhận việc.', { undo: () => give(null) }); }
  catch (err) { b.disabled = false; uiFail('Chưa nhận được việc', err, () => b.click()); }
});
document.addEventListener('keydown', (e) => {
  if (String(e.key).toLowerCase() !== 'n' || e.ctrlKey || e.metaKey || e.altKey || e.target.closest('input, select, textarea, [contenteditable], dialog')) return;
  const b = [...document.querySelectorAll('[data-cap-take]')].find(x => x.offsetParent);
  if (b) { e.preventDefault(); b.click(); }
});

/* Findings inside the top-bar scope, without the findings page's own filters. */
function capScopedFindings() {
  const own = appState.compliance;
  appState.compliance = { search: '', severity: 'all', type: 'all' };
  try { return getFilteredCompliance(); } finally { appState.compliance = own; }
}

/* A scope with no host: say so and offer the way back; never a level, never "NA". */
function capEmptyVerdict(label) {
  const sel = $('#vcenterSelect');
  const narrowed = (sel && sel.value !== 'all') || appState.filters.cluster !== 'all' || appState.filters.host !== 'all';
  return uiVerdictBand('na', uiPill('na', 'Chưa đủ dữ liệu'),
    narrowed ? 'Không có host trong phạm vi này.' : 'Chưa có dữ liệu host: chờ lần đồng bộ vCenter đầu tiên.',
    narrowed ? '<p><button class="btn btn-secondary btn-sm" type="button" data-cap-scope-reset>Về mọi vCenter</button></p>' : '', label);
}
document.addEventListener('click', (e) => {
  if (!e.target.closest('[data-cap-scope-reset]')) return;
  appState.filters = { cluster: 'all', host: 'all' };
  const sel = $('#vcenterSelect');
  if (sel.value === 'all') { refreshAll(); return; }
  sel.value = 'all';
  sel.dispatchEvent(new Event('change', { bubbles: true }));      // app.js reloads the data
});

function capHa(h) {      // N+1 row of one cluster -> { label, level, cpuPct, ramPct } after the loss
  const lost = h.survives === false && !(isFinite(h.cpuPctAfter) && isFinite(h.ramPctAfter));     // no capacity left = the worst case
  return { label: h.label, level: lost ? 'crit' : cpuRamStatus(h.cpuPctAfter, h.ramPctAfter).cls, cpuPct: h.cpuPctAfter, ramPct: h.ramPctAfter };
}

/* A cluster (row of evaluateHaHeadroom) that cannot lose one host — the one test behind every "không chịu được mất 1 host". */
function capIsLost(h) { return h.eligible && !h.survives; }

/* One status per cluster: the worse of today and "after losing one host" (table and strip alike). ha = its evaluateHaHeadroom row. */
function capLevel(today, ha) { return ha && ha.eligible ? uiWorst(today, capHa(ha).level) : today; }

const capPct = (v) => (v === Infinity ? 'hết chỗ' : fmtPct(v));

/* "Khi mất 1 host" strip. Per cluster: the worse of CPU / RAM after the loss (today's for a single host; Infinity is the worst,
   NaN is dropped), today's figure, every host on the same metric. Worst first. Pure (test_ui_cap_strip.py). */
function capStrip(rows, ha, hosts) {
  const haOf = new Map(ha.map(h => [clusterKey(h.vcenterKey, h.cluster), h]));
  const hostsOf = new Map();
  hosts.forEach(h => { const k = clusterKey(h.vcenterKey, h.cluster); if (!hostsOf.has(k)) hostsOf.set(k, []); hostsOf.get(k).push(h); });
  const items = rows.map(r => {
    const k = clusterKey(r.vcenterKey, r.name), h = haOf.get(k);
    const now = { CPU: r.model.cpuPct, RAM: r.model.ramPct };
    const after = h && h.eligible ? { CPU: h.cpuPctAfter, RAM: h.ramPctAfter } : null;
    const by = after || now;
    const metric = !Number.isNaN(by.RAM) && (Number.isNaN(by.CPU) || by.RAM >= by.CPU) ? 'RAM' : 'CPU';
    const other = metric === 'RAM' ? 'CPU' : 'RAM', key = metric === 'RAM' ? 'ramPct' : 'cpuPct';
    return { name: r.name, vcenterKey: r.vcenterKey, label: r.label, metric, now: now[metric], after: after ? after[metric] : null,
      otherText: `${other} ${capPct(by[other])}`, hosts: (hostsOf.get(k) || []).map(x => ({ ...x, pct: x[key] })),
      level: capLevel(r.overall.cls, h), lost: !!h && capIsLost(h) };
  });
  const value = (x) => { const v = x.after ?? x.now; return Number.isNaN(v) ? -1 : v; };
  items.sort((a, b) => uiLevelCmp(a.level, b.level) || value(b) - value(a) || 0);
  // the axis holds every finite number up to 200 %; beyond it a mark sits on the edge and the text keeps the real figure
  const top = items.flatMap(x => [x.now, x.after, ...x.hosts.map(o => o.pct)]).filter(Number.isFinite).reduce((a, v) => Math.max(a, v), 0);
  return { axisMax: Math.min(200, Math.max(110, Math.ceil(top / 10) * 10)), items };
}

function capStripTitle(items) {
  const lost = items.filter(x => x.lost);
  if (lost.length) return `${fmtInt(lost.length)} cluster không chịu được mất 1 host, nặng nhất ${lost[0].label} (${lost[0].metric} ${capPct(lost[0].after)})`;
  return items.some(x => x.after !== null) ? 'Mọi cluster chịu được mất 1 host' : 'Không có cluster đủ 2 host để xét mất 1 host';
}

/* Object names (esx-01, DR · vc1-…) never break at a hyphen. Text-only nodes: the headline is already escaped. */
function capNoBreak(box) {
  const h = box.querySelector('.verdict h2');
  if (h) h.innerHTML = h.innerHTML.replace(/[^\s<>(),]*-[^\s<>(),]*/g, '<span class="nowrap">$&</span>');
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
      label: 'CPU trung bình toàn phạm vi', value: `${isFinite(model.cpuPct) ? fmtNum(model.cpuPct, 0) : '—'} <span class="mono kpi-unit">%</span>`,
      sub: `Đã cấp ${fmtInt(model.usedVcpu)} vCPU trên ${fmtInt(model.totalLogicalCores)} pCPU logic (${fmtInt(model.totalCores)} core vật lý × HT${fmtNum(model.htFactor,0)}) · Overcommit ${fmtX(model.cpuOvercommit)}`,
      pct: model.cpuPct, status: cpuStatus,
      tip: `pCPU logic = core vật lý × hệ số Hyperthreading (HT${fmtNum(model.htFactor, 0)}). Overcommit = vCPU đã cấp ÷ pCPU logic. Thanh đo % của ngưỡng ${fmtX(appState.policy.cpuOvercommitMax)}: vạch mảnh 80 % bắt đầu THEO DÕI, vạch đậm 100 % là ngưỡng.`
    },
    {
      label: 'RAM trung bình toàn phạm vi', value: `${isFinite(model.ramPct) ? fmtNum(model.ramPct, 0) : '—'} <span class="mono kpi-unit">%</span>`,
      sub: `Đã cấp ${fmtNum(model.usedRamGB,0)} trên ${fmtNum(model.totalRamGB,0)} GB · còn ${fmtNum(model.freeRamGB,0)} GB · Overcommit ${fmtX(model.ramOvercommit)}`,
      pct: model.ramPct, status: ramStatus,
      tip: `Overcommit RAM = RAM đã cấp cho VM ÷ RAM vật lý của host. Thanh đo % của ngưỡng ${fmtX(appState.policy.ramOvercommitMax)} (1,0 = không cấp vượt RAM).`
    },
    appState.policy.includeStorage && {
      label: 'Storage — Đã dùng / Cấp phát', value: `${fmtNum(model.usedStorageGB,0)} / ${fmtNum(model.provStorageGB,0)} <span class="mono kpi-unit">GB</span>`,
      sub: `Còn trống: ${fmtNum(model.freeStorageGB,0)} GB`,
      pct: model.storagePct, status: dsStatus,
      tip: `Đã dùng ÷ dung lượng đã cấp phát. THEO DÕI từ ${fmtNum(appState.policy.dsWarn, 0)}\u00a0%, CẢNH BÁO từ ${fmtNum(appState.policy.dsHigh, 0)}\u00a0%, VƯỢT NGƯỠNG khi quá 100 %.`
    },
    {
      label: 'Host / VM', value: `${fmtInt(model.hostCount)} <span class="mono kpi-unit">host</span>`,
      sub: `${fmtInt(model.vmCount)} VM tổng · ${fmtInt(model.poweredOnCount)} bật / ${fmtInt(model.poweredOffCount)} tắt`,
      pct: null, status: null
    }
  ].filter(Boolean);

  capGroupClusters();
  const box = $('#capacityKpis');
  box.className = 'kpi-strip-wrap';
  // the numbers sit after the cluster table: conclusion, then the list, then the totals
  let strip = $('#capKpiStrip');
  if (!strip) { $('#clusterTable').closest('.panel').insertAdjacentHTML('afterend', '<div class="kpi-strip-wrap" id="capKpiStrip"></div>'); strip = $('#capKpiStrip'); }
  strip.innerHTML = '';
  const gen = (box.dataset.gen = String(Number(box.dataset.gen || 0) + 1));      // a newer render wins over a late answer
  if (!hosts.length) { box.innerHTML = capEmptyVerdict('Kết luận capacity'); return; }
  const kpis = cards.map(c => ({ label: c.label, valueHtml: c.value, sub: c.sub, pct: c.pct, status: c.status, tip: c.tip }));
  const inScope = (name) => appState.filters.cluster === 'all' || name === appState.filters.cluster;
  const oneHost = appState.filters.host !== 'all';      // one host picked: cluster-wide statements do not apply
  const v = capVerdict({
    findings: capScopedFindings(), hosts: buildHostRows(),
    ha: oneHost ? [] : evaluateHaHeadroom().filter(h => h.eligible && inScope(h.cluster)).map(h => capHa({ ...h, label: capLabel(h.label, h.vcenterKey) })),
    clusters: oneHost ? [] : buildClusterRows().filter(r => inScope(r.name)).map(r => ({ label: capLabel(r.label, r.vcenterKey), level: r.overall.cls, cpuPct: r.model.cpuPct, ramPct: r.model.ramPct })),
    total: { level: combineStatus(cpuStatus, ramStatus).cls, cpuPct: model.cpuPct, ramPct: model.ramPct, dsLevel: appState.policy.includeStorage ? dsStatus.cls : '', dsPct: model.storagePct },
  });
  box.innerHTML = (v.level === 'na' ? uiVerdictBand('na', uiPill('na', 'Chưa đủ dữ liệu'), esc(v.sentence), '', 'Kết luận capacity') : uiVerdict(v.level, 'Overcommit CPU / RAM trong phạm vi', v.sentence, v.points, 'Kết luận capacity'));   // host / VM counts: KPI strip
  strip.innerHTML = uiKpiStrip(kpis);
  capOverHosts(box);
  capNoBreak(box);
  const points = box.querySelectorAll('.verdict-aside > ul, .verdict-aside > details');
  if (points.length) {      // the other risks behind one line: the cluster list starts sooner
    points[0].insertAdjacentHTML('beforebegin', `<details class="verdict-more cap-risks"><summary>${fmtInt(v.points.length)} rủi ro khác</summary></details>`);
    box.querySelector('.cap-risks').append(...points);
  }
  if (typeof homeVerdictInbox === 'function') homeVerdictInbox(box);
  capContention(box, gen, v.level);
}

/* The hosts behind the headline, one click each (the findings carry the same set). */
function capOverHosts(box) {
  const over = hostScopeRows().filter(h => h.overall.cls === 'crit');
  const h2 = box.querySelector('.verdict h2');
  if (!h2 || !over.length) return;
  h2.insertAdjacentHTML('afterend', `<p class="cap-over">Host vượt ngưỡng: ${over.slice(0, 2).map(h => uiEntityLink('host', h.host, h.vcenterKey, false)).join('')}${
    over.length > 2 ? `<a class="link-btn" href="#/capacity/compliance?sev=crit">và ${fmtInt(over.length - 2)} host khác</a>` : ''}</p>`);
}

/* VM contention is the second point of the verdict (same figures as the Hiệu suất VM tab). With nothing else to say it carries the
   verdict, so the page never reads AN TOÀN next to a CẢNH BÁO badge. One request per minute across re-renders. */
async function capContention(box, gen, level) {
  const { vc, cl, host: hs } = ctnScope();
  let s;
  try {
    // the summary has no scope: count the rows of the report
    s = vc || cl || hs ? ctnScoped(await apiShared(api.contention.report, 60000)).summary : await apiShared(api.contention.summary, 60000);
  } catch (err) {
    if ([403, 404].includes(err.status)) return;      // not for this account
    s = { failed: true };
  }
  const sec = box.querySelector('.verdict');
  if (box.dataset.gen !== gen || !sec || !(s.failed || s.hotVms || s.hotHosts)) return;
  const link = '<a href="#/capacity/contention">Xem Hiệu suất VM</a>';
  const who = [s.hotVms && `${fmtInt(s.hotVms)} VM`, s.hotHosts && `${fmtInt(s.hotHosts)} host`].filter(Boolean).join(' và ');
  const where = hs ? `host ${hs}` : cl ? `cluster ${cl}` : vc ? `vCenter ${uiVcName(vc)}` : 'toàn tổ chức';
  let line = s.failed ? `Chưa đọc được số đo nghẽn tài nguyên. ${link}.` : esc(`Thêm ${who} đang nghẽn (${where}). `) + `${link}.`;
  if (level === 'ok' && !s.failed) {
    const [cls, word] = UI_LEVELS[s.level] || UI_LEVELS.warn;
    sec.className = `verdict tone-rule-${cls}`;
    sec.querySelector('.verdict-meta').innerHTML = `${uiPill(cls, word)}<span>Nghẽn tài nguyên · overcommit an toàn</span>`;
    sec.querySelector('h2').textContent = `Overcommit an toàn, nhưng ${where} có ${who} đang nghẽn tài nguyên.`;
    line = `CPU ready, co-stop, độ trễ disk. ${link}.`;
  }
  sec.querySelector('.verdict-aside').insertAdjacentHTML('afterbegin', `<p class="verdict-evidence">${line}</p>`);
}

/* Cluster rows of the dashboard: the host filter narrows to that host's cluster, so one page never mixes two scopes. */
function capScopeClusters() {
  const inScope = new Set(getFilteredHosts().map(h => clusterKey(h.vcenterKey, h.cluster)));
  return buildClusterRows().filter(r => appState.filters.cluster === 'all' && appState.filters.host === 'all' ? true : inScope.has(clusterKey(r.vcenterKey, r.name)));
}

function renderCapStrip() {
  const box = $('#capStripPanel');
  const { axisMax, items } = capStrip(capScopeClusters().map(r => ({ ...r, label: capLabel(r.label, r.vcenterKey) })), evaluateHaHeadroom(), buildHostRows());
  box.classList.toggle('hidden', !items.length);
  if (!items.length) { box.innerHTML = ''; return; }
  const picked = (h) => h.host === appState.filters.host;      // the host of the scope filter
  const ROWS = 5;      // the rest on demand; a cluster that cannot lose a host is always shown
  const at = (v) => (Math.min(v, axisMax) / axisMax) * 100;      // Infinity lands on the edge
  const mark = (cls, v) => (Number.isNaN(v) ? '' : `<i class="${cls}" style="left:${at(v)}%"></i>`);
  const zones = `<b class="dp-zone" style="left:${at(80)}%;right:${100 - at(100)}%"></b><b class="dp-zone over" style="left:${at(100)}%;right:0"></b><b class="dp-line" style="left:${at(100)}%"></b>`;
  const hidden = items.filter((x, i) => i >= ROWS && !x.lost).length;
  const row = (x, i) => {
    const single = x.after === null;
    const seg = single || Number.isNaN(x.now) || Number.isNaN(x.after) ? '' : `<b class="dp-seg" style="left:${at(x.now)}%;width:${Math.max(0, at(x.after) - at(x.now))}%"></b>`;
    const figures = single ? `${capPct(x.now)} · chưa đủ host`
      : `<span class="sr-only">hiện tại </span>${capPct(x.now)} <span aria-hidden="true">→</span><span class="sr-only">, khi mất 1 host </span> ${capPct(x.after)}`;
    return `<li class="dp-row"${i >= ROWS && !x.lost ? ' hidden' : ''}>
      <div class="dp-name">${uiEntityLink('cluster', x.name, x.vcenterKey, false)}<span class="muted-sub">${esc(uiVcName(x.vcenterKey))}</span></div>
      <div class="dp-tr" aria-hidden="true">${zones}${x.hosts.map(h => mark(`dp-host${picked(h) ? ' on' : ''}`, h.pct)).join('')}${seg}${mark('dp-now', x.now)}${single ? '' : mark('dp-after', x.after)}</div>
      <div class="dp-v"><b>${x.metric}</b> <span class="num">${figures}</span><span class="muted-sub">${esc(x.otherText)}</span></div>
      <div class="dp-pill">${uiLevelPill(x.level)}</div>
      <details class="dp-hosts"><summary>${fmtInt(x.hosts.length)} host<span class="sr-only"> của ${esc(x.label)}</span></summary><ul class="hu-list">${
        x.hosts.slice().sort((a, b) => uiLevelCmp(a.overall.cls, b.overall.cls) || (b.pct || 0) - (a.pct || 0)).map(h => `<li><span class="hu-name">${uiEntityLink('host', h.host, h.vcenterKey, false)}${picked(h) ? ` ${uiTag('đang chọn')}` : ''}</span>
          <span class="num">CPU ${fmtPct(h.cpuPct)} · RAM ${fmtPct(h.ramPct)}</span>${uiPill(h.overall.cls, h.overall.text)}</li>`).join('')}</ul></details>
    </li>`;
  };
  box.innerHTML = `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(capStripTitle(items))}</div>
      <p class="panel-sub">Mỗi cluster: CPU hoặc RAM, chỉ số cao hơn khi mất 1 host, tính theo % ngưỡng overcommit.${ownerScopeActive() ? ' Đang lọc theo owner: chỉ tính VM của phạm vi này, số thực tế khi mất 1 host có thể cao hơn.' : ''}</p></div></div>
    <ul class="dp">${items.map(row).join('')}</ul>
    <div class="dp-axis" aria-hidden="true"><div>${[0, 80, 100].map(v => `<span style="left:${at(v)}%">${v}${v === 100 ? '\u00a0%' : ''}</span>`).join('')}</div></div>
    ${hidden ? `<div class="multi-row-add"><button class="btn btn-ghost btn-sm" type="button" data-dp-more>Xem thêm ${fmtInt(hidden)} cluster</button></div>` : ''}
    <p class="dp-key muted-sub"><span><i class="dp-now"></i>Hiện tại</span><span><i class="dp-after"></i>Khi mất 1 host</span><span><i class="dp-host"></i>Từng host</span><span>Nền vàng: 80–100 %, nền đỏ: trên 100 %</span></p>`;
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-dp-more]');
  if (!b) return;
  const box = b.closest('#capStripPanel'), first = box.querySelector('.dp-row[hidden] a, .dp-row[hidden] summary');
  box.querySelectorAll('.dp-row[hidden]').forEach(li => { li.hidden = false; });
  b.parentElement.remove();
  if (first) first.focus();
});

function renderClusterTable() {
  const rows = capScopeClusters();
  const tbody = $('#clusterTable tbody');
  const showStorage = !!appState.policy.includeStorage;
  // Host / VM counts sit under the name and each overcommit ratio under its bar: the status column stays on screen.
  $$('#clusterTable th').filter(th => ['hosts', 'vms', 'cpuOvercommit', 'ramOvercommit'].includes(th.dataset.key)).forEach(th => th.remove());
  $('#clusterTable th[data-key="name"]').dataset.tip = 'Dưới tên: số host và số VM của cluster.';
  $$('#clusterTable th.col-storage').forEach(th => th.classList.toggle('hidden', !showStorage));
  if (!rows.length) { tbody.innerHTML = `<tr><td colspan="6"><div class="empty-note">Không có cluster trong phạm vi này.</div></td></tr>`; return; }

  const ha = new Map(evaluateHaHeadroom().map(h => [clusterKey(h.vcenterKey, h.cluster), h]));
  const reclaim = clusterReclaim();
  const haOf = r => ha.get(clusterKey(r.vcenterKey, r.name));
  const reclaimOf = r => reclaim.get(clusterKey(r.vcenterKey, r.name));
  const levelOf = r => capLevel(r.overall.cls, haOf(r));      // same as the cluster card and the strip
  rows.sort((a, b) => SEVERITY_RANK(levelOf(a)) - SEVERITY_RANK(levelOf(b)) || (b.model.ramPct || 0) - (a.model.ramPct || 0));
  const sorted = applySort(rows, 'clusterTable', (r, key) => {
    switch (key) {
      case 'name': return r.label;
      case 'cpuPct': return r.model.cpuPct;
      case 'ramPct': return r.model.ramPct;
      case 'storagePct': return r.model.storagePct;
      case 'reclaim': { const x = reclaimOf(r); return x ? x.vcpu : 0; }
      case 'status': return SEVERITY_RANK(levelOf(r));
      default: return 0;
    }
  });

  tbody.innerHTML = sorted.map(r => `
    <tr>
      <td><strong>${uiEntityLink('cluster', r.name, r.vcenterKey, false)}</strong>${r.label === r.name ? '' : `<span class="muted">${esc(capLabel(r.label, r.vcenterKey).slice(r.name.length))}</span>`}<span class="muted-sub">${fmtInt(r.hosts)} host · ${fmtInt(r.vms)} VM</span></td>
      <td data-label="CPU %">${barCellHtml(r.model.cpuPct)}${isFinite(r.model.cpuOvercommit) ? `<span class="muted-sub">overcommit ${fmtX(r.model.cpuOvercommit)}</span>` : ''}</td>
      <td data-label="RAM %">${barCellHtml(r.model.ramPct)}${isFinite(r.model.ramOvercommit) ? `<span class="muted-sub">overcommit ${fmtX(r.model.ramOvercommit)}</span>` : ''}</td>
      ${showStorage ? `<td data-label="Storage %">${barCellHtml(r.model.storagePct)}</td>` : ''}
      <td data-label="Thu hồi được">${clusterReclaimHtml(reclaimOf(r), r)}</td>
      <td data-label="Trạng thái"><span>${uiLevelPill(levelOf(r))}${levelOf(r) !== r.overall.cls ? '<span class="muted-sub">khi mất 1 host</span>' : ''}</span></td>
    </tr>
  `).join('');
}

/* The link lands on exactly these VMs: the findings list of this cluster (same conditions as Dọn rác hệ thống, rightVcpu included). */
function clusterReclaimHtml(x, r) {
  const text = x && [[x.vms, 'VM'], [x.vcpu, 'vCPU'], [Math.round(x.ramGB), 'GB']].filter(([n]) => n > 0).map(([n, u]) => `${fmtInt(n)} ${u}`).join(' · ');
  if (!text) return '—';
  const html = text.split(' · ').map(p => `<span class="nowrap">${esc(p)}</span>`).join(' · ');      // wraps between figures only
  return `<a class="link-btn" href="#/capacity/compliance?type=reclaim&amp;info=1&amp;cl=${esc(encodeURIComponent(`${r.vcenterKey}|${r.name}`))}">${html}</a>`;
}

function SEVERITY_RANK(cls) { return { crit:0, bad:1, warn:2, ok:3, na:4 }[cls] ?? 5; }

function renderDashboardCharts() {
  renderCapStrip();
  const colors = chartPalette();
  const dsRows = buildDatastoreRows().slice(0, 10);

  destroyChart('datastore');
  const showStorage = !!appState.policy.includeStorage;
  const dsCard = $('#datastoreChartCard');
  const dsGrid = $('#datastoreChartGrid');
  if (dsCard) dsCard.classList.toggle('hidden', !showStorage);
  if (dsGrid) dsGrid.classList.toggle('storage-off', !showStorage);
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
  const findings = capScopedFindings();
  const lost = cpLost();
  const crit = findings.filter(f => f.severity === 'critical').length + lost.length;
  const bad = findings.filter(f => findingLevel(f) === 'bad').length, warn = findings.filter(f => findingLevel(f) === 'warn').length;
  const byType = {};
  findings.forEach(f => byType[f.type] = (byType[f.type]||0) + 1);

  const reviewTypes = ['vm_idle', 'vm_off', 'vm_overprovision'];
  const review = reviewTypes.reduce((n, t) => n + (byType[t] || 0), 0);
  const isReviewInfo = f => reviewTypes.includes(f.type) && f.severity === 'info';
  const infoHidden = findings.filter(isReviewInfo).length - cpVisibleRows(findings).filter(isReviewInfo).length;   // list hides info rows by default

  const box = $('#complianceKpis');
  box.className = 'kpi-strip-wrap';
  const lv = crit ? 'crit' : bad ? 'bad' : warn ? 'warn' : 'ok';
  if (!getFilteredHosts().length) { $('#complianceVerdict').innerHTML = capEmptyVerdict('Kết luận phát hiện capacity'); box.innerHTML = ''; return; }
  const pct = cpPcts();
  const top = cpSort(findings.filter(f => f.severity !== 'info'), pct)[0];
  const topPct = top && pct(top);
  const lostText = lost.length ? `${fmtInt(lost.length)} cluster không chịu được mất 1 host: ${lost.map(h => capLabel(h.label, h.vcenterKey)).join(', ')}.` : '';
  // over / near the limit, per KPI card: the headline number is what is over, the rest is named beside it
  const split = (a, b) => {
    const of = findings.filter(f => f.type === a || f.type === b), over = of.filter(f => findingLevel(f) === 'crit').length;
    return { value: String(over), rest: [['bad', 'cảnh báo'], ['warn', 'theo dõi']].map(([l, w]) => { const n = of.filter(f => findingLevel(f) === l).length; return n ? ` · +${fmtInt(n)} ${w}` : ''; }).join('') };
  };
  const hostOver = split('host_cpu', 'host_ram'), clOver = split('overcommit_cpu', 'overcommit_ram');
  const info = findings.filter(f => f.severity === 'info').length;
  const sentence = top ? `Xử lý trước ${isFinite(topPct) ? `${top.entity}: ${/ram$/.test(top.type) ? 'RAM' : 'CPU'} ${fmtPct(topPct)} ngưỡng` : `${top.entity}: ${top.typeLabel}`}.`
    : lost.length ? lostText : 'Không có phát hiện vượt ngưỡng hay cần theo dõi.';
  $('#complianceVerdict').innerHTML = uiVerdict(lost.length ? 'crit' : lv, `${fmtInt(findings.length + lost.length - info)} phát hiện cần xử lý`, sentence,
    [top && lostText].filter(Boolean), 'Kết luận phát hiện capacity');
  capNoBreak($('#complianceVerdict'));
  const overHosts = new Set(findings.filter(f => /^host_/.test(f.type) && findingLevel(f) === 'crit').map(f => `${f.vcenterKey}|${f.entity}`)).size;
  capInboxLine($('#complianceVerdict'), ['capacity', 'headroom'], (n) => (overHosts ? `${fmtInt(overHosts)} host vượt ngưỡng gộp trong ${fmtInt(n)} việc` : `${fmtInt(n)} việc theo cluster`));
  capGroupClusters();
  box.innerHTML = uiKpiStrip([
    { label: 'Host CPU / RAM vượt ngưỡng', value: hostOver.value, sub: `Mức dùng của host vượt ngưỡng cấu hình${hostOver.rest}` },
    { label: 'Cluster vượt ngưỡng overcommit', value: clOver.value, sub: `vCPU:pCPU hoặc vRAM:pRAM vượt ngưỡng${clOver.rest}` },
    { label: 'Cluster không chịu mất 1 host', value: String(lost.length), subHtml: lost.length ? lost.map(h => uiEntityLink('cluster', h.cluster, h.vcenterKey, false) + (h.label === h.cluster ? '' : ` <span class="muted">${esc(capLabel(h.label, h.vcenterKey).slice(h.cluster.length))}</span>`)).join(', ') : 'Mọi cluster đủ 2 host đều chịu được' },
    { label: 'VM cần rà soát', value: String(review), sub: infoHidden ? `${fmtInt(review - infoHidden)} hiển thị · ${fmtInt(infoHidden)} mức thông tin ẩn (bật ở danh sách)` : 'Idle lâu, tắt lâu hoặc cấp dư vCPU' },
  ]);
}

const cpState = { selected: '', deep: '', bound: false, rows: [], showInfo: false, cl: '', hash: '' };      // cl = "vcenter|cluster" from a link
const CP_RECLAIM = ['vm_off', 'vm_idle', 'vm_overprovision'];      // "Thu hồi được" of the cluster table

/* getFilteredCompliance plus the two filters only links set: type "reclaim" and one cluster of one vCenter. */
function cpFiltered() {
  const P = appState.compliance, type = P.type;
  if (type === 'reclaim') P.type = 'all';
  let rows = getFilteredCompliance();
  P.type = type;
  if (type === 'reclaim') rows = rows.filter(f => CP_RECLAIM.includes(f.type));
  const q = P.search.trim().toLowerCase();
  if ((P.type === 'all' || P.type === 'n1') && (P.severity === 'all' || P.severity === 'crit'))      // core.js filtered its own rows by P; same here
    rows = rows.concat(cpN1().filter(f => !q || `${f.entity} ${f.typeLabel}`.toLowerCase().includes(q)));
  return cpState.cl ? rows.filter(f => `${f.vcenterKey}|${f.cluster}` === cpState.cl) : rows;
}

/* Filters <-> URL, so a filtered list can be sent to someone. */
function cpReadHash() {
  const h = uiHashParams();
  if (location.hash === cpState.hash) return;
  if (!['sev', 'type', 'q', 'info', 'cl'].some(k => h.has(k))) {      // a plain link keeps the own filters, not the cluster a “Thu hồi được” link brought
    if (cpState.cl) { cpState.cl = ''; appState.compliance.type = $('#complianceTypeFilter').value = 'all'; }
    return;
  }
  cpState.hash = location.hash;
  Object.assign(appState.compliance, { severity: h.get('sev') || 'all', type: h.get('type') || 'all', search: h.get('q') || '' });
  cpState.showInfo = h.get('info') === '1';
  cpState.cl = h.get('cl') || '';
  $('#complianceSearch').value = appState.compliance.search;
  $('#complianceSeverityFilter').value = appState.compliance.severity;
  $('#complianceTypeFilter').value = appState.compliance.type;
}
function cpWriteHash() {
  if (location.hash.split('?')[0] !== '#/capacity/compliance') return;
  const P = appState.compliance;
  uiSetHashParams({ q: P.search.trim(), sev: P.severity === 'all' ? '' : P.severity, type: P.type === 'all' ? '' : P.type, info: cpState.showInfo ? '1' : '', cl: cpState.cl });
  cpState.hash = location.hash;
}
/* % of the threshold behind a host / cluster finding (VM findings have none), from the same rows the capacity pages show. */
function cpPcts() {
  const m = new Map();
  buildHostRows().forEach(h => { m.set(`host_cpu|${h.vcenterKey || ''}|${h.host}`, h.cpuPct); m.set(`host_ram|${h.vcenterKey || ''}|${h.host}`, h.ramPct); });
  buildClusterRows().forEach(c => { m.set(`overcommit_cpu|${c.vcenterKey}|${c.name}`, c.model.cpuPct); m.set(`overcommit_ram|${c.vcenterKey}|${c.name}`, c.model.ramPct); });
  return (f) => m.get(`${f.type}|${f.vcenterKey}|${f.entity}`);
}
/* Level, then how far over, then cluster / name: the first row is the one the verdict names. */
const cpSort = (rows, pct) => rows.slice().sort((a, b) => FINDING_ORDER[findingLevel(a)] - FINDING_ORDER[findingLevel(b)] || (pct(b) || 0) - (pct(a) || 0)
  || String(a.cluster).localeCompare(String(b.cluster)) || String(a.entity).localeCompare(String(b.entity)));
/* Clusters that cannot lose one host, inside the top-bar scope (shown here, not a finding: no code). */
function cpLost() {
  if (appState.filters.host !== 'all') return [];
  return evaluateHaHeadroom().filter(h => capIsLost(h) && (appState.filters.cluster === 'all' || h.cluster === appState.filters.cluster));
}
/* "Cannot lose one host" as rows of the list (kind n1). Not a core.js finding: no reconciliation code, not in the PDF. */
function cpN1() {
  return cpLost().map(h => ({ type: 'n1', typeLabel: 'Cluster không chịu được mất 1 host', severity: 'critical', entity: capLabel(h.label, h.vcenterKey), cluster: h.cluster,
    vcenterKey: h.vcenterKey || '', ip: '', cpuAfter: h.cpuPctAfter, ramAfter: h.ramPctAfter, code: `N1-${h.vcenterKey || ''}-${h.cluster}`.replace(/\s+/g, '_'),
    metric: `Sau khi mất host lớn nhất: CPU ${fmtPct(h.cpuPctAfter)} · RAM ${fmtPct(h.ramPctAfter)} của ngưỡng overcommit`,
    recommendation: 'Thêm host, hoặc dời / giảm VM để các host còn lại đủ sức chứa khi mất host lớn nhất.' }));
}
const cpCode = (f) => (f.type === 'n1' ? '' : f.code);
/* The row figure of an N+1 row: the worse of the two after losing the largest host. */
const cpAfter = (f) => { const ram = f.ramAfter >= f.cpuAfter, v = ram ? f.ramAfter : f.cpuAfter; return isFinite(v) ? `${ram ? 'RAM' : 'CPU'} ${fmtPct(v)}` : 'Hết chỗ'; };
const cpFind = (code) => [...buildComplianceFindings(), ...cpN1()].find(r => r.code === code);
const cpPill = (f) => f.severity === 'info' ? uiTag(FINDING_LABEL.info) : uiLevelPill(findingLevel(f));

/* Findings as a list grouped by severity → detail pane / phone sheet (pages/danh-sach.md). Same rows / filters as before
   (getFilteredCompliance); the detail shows the recommendation and links to the host / VM card. A redraw (data, filters) never writes
   the hash or opens a sheet by itself: only a pick by the user (cpOpen(…, true)) or a deep link (cpState.deep) does. */
function renderComplianceTable() {
  const root = $('#viewCompliance'), list = $('#complianceList');
  if (!list) return;
  const keep = uiSheetKeep(root);
  cpWriteHash();
  const all = cpFiltered();
  cpFilterLine();
  cpInfoToggle(all.filter(r => r.severity === 'info').length);
  const pct = cpPcts();
  const rows = cpSort(cpVisibleRows(all), pct);
  $('#complianceRowCount').textContent = `${rows.length} phát hiện`;
  cpState.rows = rows;
  $('#btnExportComplianceXlsx').disabled = $('#btnCopyCompliance').disabled = !rows.length;
  const deep = cpState.deep;
  cpState.deep = '';
  const groups = Object.keys(FINDING_ORDER).map(sev => {
    const g = rows.filter(r => findingLevel(r) === sev);
    if (!g.length) return '';
    return `<li class="hm-group" role="presentation"><span>${esc(FINDING_LABEL[sev])}</span><span>${g.length}</span></li>` + g.map(f => `
      <li class="hm-row" role="option" id="cp-${esc(f.code)}" data-cp="${esc(f.code)}" aria-selected="false">
        <span class="hm-lv lv-${UI_LEVELS[findingLevel(f)][0]}" aria-hidden="true"></span>
        <span class="hm-t">${esc(f.entity)}</span>
        <span class="hm-r">${isFinite(pct(f)) ? `<b>${fmtPct(pct(f))}</b>` : f.type === 'n1' ? `<b>${cpAfter(f)}</b>` : `<b>${esc(FINDING_LABEL[findingLevel(f)])}</b>`}</span>
        <span class="hm-m">${esc(f.typeLabel)}${f.ip ? ' · IP ' + esc(f.ip) : ''} · ${esc(f.cluster || '—')}${f.vcenterKey ? ' · ' + esc(uiVcName(f.vcenterKey)) : ''}</span></li>`).join('');
  }).join('');
  const total = groups ? 0 : capScopedFindings().length + cpLost().length;      // the same total as the verdict
  // the level filter alone hides matches: say how many, one press shows them (it must not read as "none found")
  const sev = appState.compliance.severity;
  let hidden = 0;
  if (total && sev !== 'all') { appState.compliance.severity = 'all'; hidden = cpFiltered().length; appState.compliance.severity = sev; }
  list.innerHTML = groups || `<li role="presentation">${hidden ? uiEmpty(`Không có phát hiện ở mức đang lọc; ${fmtInt(hidden)} kết quả ở mức khác.`, '<button class="btn btn-secondary btn-sm" type="button" data-cp-allsev>Hiện mọi mức</button>') : total ? uiNoMatch(total, 'data-cap-clear="finding"', 'phát hiện') : uiEmpty('Không có phát hiện nào.')}</li>`;
  // deep link: that finding even when the filters hide it (D7, its sheet stays); else keep the open one while listed, else the first on a wide screen
  cpState.selected = uiListSettle('#complianceList', 'cp', deep || cpState.selected, !deep, keep);
  cpOpen(cpState.selected, !!deep);
  if (!rows.length && !deep) $('#complianceDetail').innerHTML = uiEmpty('Không có phát hiện nào để mở.');
}

/* "Thông tin" findings are noise next to real ones: hidden until asked for (in memory only — uiPref keys are a server whitelist). */
function cpInfoToggle(n) {
  const split = $('#complianceSplit');
  let lb = $('#cpInfoToggle');
  if (!lb && split) {
    $('#viewCompliance .panel-head>div').insertAdjacentHTML('beforeend', '<label class="cp-info-toggle" id="cpInfoToggle"><input type="checkbox"> <span></span></label>');
    lb = $('#cpInfoToggle');
    lb.querySelector('input').addEventListener('change', (e) => { cpState.showInfo = e.target.checked; renderComplianceTable(); renderComplianceKpis(); });
  }
  if (!lb) return;
  lb.classList.toggle('hidden', !n);
  lb.querySelector('input').checked = cpState.showInfo;
  lb.querySelector('span').textContent = `Hiện cả mục thông tin (${n})`;
}

/* "Đang lọc: … · Bỏ lọc": every filter of this list, also one a link brought or one kept from an earlier visit. */
function cpFilterLine() {
  let line = $('#cpFilterLine');
  const P = appState.compliance, [vc, name] = cpState.cl.split('|');
  const on = [P.search.trim() && `“${P.search.trim()}”`, P.severity !== 'all' && uiSelectText($('#complianceSeverityFilter')),
    P.type !== 'all' && uiSelectText($('#complianceTypeFilter')), cpState.cl && `cluster ${name} · ${uiVcName(vc)}`].filter(Boolean);
  if (!on.length) { if (line) line.remove(); return; }
  if (!line) {
    $('#complianceSplit').insertAdjacentHTML('beforebegin', '<p class="cap-scope-note" id="cpFilterLine"></p>');
    line = $('#cpFilterLine');
    line.addEventListener('click', (e) => { if (e.target.closest('button')) { cpClearFilters(); renderComplianceTable(); renderComplianceKpis(); $('#complianceSearch').focus(); } });
  }
  line.innerHTML = `Đang lọc: ${esc(on.join(', '))} <button class="btn btn-ghost btn-sm" type="button">Bỏ lọc</button>`;
}
function cpClearFilters() {
  Object.assign(appState.compliance, { search: '', severity: 'all', type: 'all' });
  cpState.cl = '';
  $('#complianceSearch').value = ''; $('#complianceSeverityFilter').value = 'all'; $('#complianceTypeFilter').value = 'all';
}

/* Does the page's own filter (search / severity / type / hidden info rows) exclude this finding? Else the shared cluster / host filter does: no "Xoá lọc" button. */
function cpPageOut(f) {
  const P = appState.compliance, q = P.search.trim().toLowerCase();
  return (P.severity !== 'all' && findingLevel(f) !== P.severity) || (P.type !== 'all' && (P.type === 'reclaim' ? !CP_RECLAIM.includes(f.type) : f.type !== P.type))
    || (!!cpState.cl && `${f.vcenterKey}|${f.cluster}` !== cpState.cl)
    || (!!q && !(`${f.code} ${f.entity} ${f.cluster} ${f.typeLabel} ${f.ip || ''}`).toLowerCase().includes(q))
    || (f.severity === 'info' && !cpState.showInfo && P.severity !== 'info');
}

/* Show one finding in the pane (phones: the sheet). Looked up in all findings, so a deep link the filters hide still shows. */
function cpOpen(code, open, focus) {
  const f = code ? cpFind(code) : null;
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
    : isVm ? link('vm', 'Mở thẻ VM', 'monitor') : f.type === 'n1' ? `<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref('cluster', f.cluster, f.vcenterKey))}"><i data-lucide="server"></i>Mở thẻ cluster</a>` : '';
  box.innerHTML = `${bar}${out ? uiOutOfList(cpPageOut(f) ? 'data-cp-clear' : '') : ''}
    ${uiDetailHead(esc(`${f.typeLabel}: ${f.entity}`), esc([cpCode(f) && 'Mã ' + f.code, f.cluster || '—', f.vcenterKey && uiVcName(f.vcenterKey)].filter(Boolean).join(' · ')), cpPill(f))}
    ${uiDetailActions(actions)}
    ${uiDl([...(isVm ? [['IP', `<span class="mono">${esc(f.ip || '—')}</span>`]] : []), ['Cluster', esc(f.cluster || '—')], ['vCenter', esc(f.vcenterKey ? uiVcName(f.vcenterKey) : '')]])}
    <div class="sp-h" role="heading" aria-level="4">Nên làm gì</div><p>${esc(f.recommendation)}</p>
    ${cpBigVms(f)}
    <div class="sp-h" role="heading" aria-level="4">Chỉ số</div><p class="mono">${esc(f.metric)}</p>
    ${cpCode(f) ? '<p class="muted-sub">Mã đối soát giống nhau trên web, PDF Vận hành và PDF Kỹ thuật — dùng để tra ngược từ báo cáo.</p>' : ''}`;
  refreshIcons();
  if (!isVm) {      // Inbox holds these per cluster
    const label = (buildClusterRows().find(c => c.vcenterKey === f.vcenterKey && c.name === f.cluster) || {}).label || f.cluster;
    capWork(box, (items) => ['headroom', 'capacity'].map(src => items.find(i => i.source === src && i.title.startsWith(`Cluster ${label}:`))).find(Boolean));
  }
}

/* A host or cluster over its limit: the biggest running VMs on it, by the resource that is over, are the first to look at moving. */
function cpBigVms(f) {
  if (!/^(host|overcommit)_/.test(f.type)) return '';
  const ram = /ram$/.test(f.type), size = (v) => (ram ? v.ramGB : v.vcpu);
  const vms = appState.vms.filter(v => v.isPoweredOn && (v.vcenterKey || '') === f.vcenterKey && v.cluster === f.cluster && (!/^host_/.test(f.type) || v.host === f.entity))
    .sort((a, b) => size(b) - size(a)).slice(0, 3);
  if (!vms.length) return '';
  return `<div class="sp-h" role="heading" aria-level="4">VM lớn nhất, xem xét dời hoặc giảm trước</div><ul class="infra-reasons">${vms.map(v =>
    `<li>${uiEntityLink('vm', v.vm, v.vcenterKey, false)} ${uiVmIp(v.ipAddress)} · ${fmtInt(size(v))}\u00a0${ram ? 'GB RAM' : 'vCPU'}</li>`).join('')}</ul>`;
}

/* Excel of the findings exactly as listed (filters, hidden info rows, order). */
const CP_XLSX_COLS = [['code', 'Mã đối soát'], ['severity', 'Mức'], ['typeLabel', 'Loại kiểm tra'], ['entity', 'Đối tượng'], ['ip', 'IP'], ['cluster', 'Cluster'],
  ['vcenterKey', 'vCenter'], ['metric', 'Chỉ số'], ['recommendation', 'Nên làm gì']];
function cpExport(btn) {
  const sel = (id) => uiSelectText($(id), { skipEmpty: true });
  return uiExportList({ btn, filename: 'ICO_Phat_hien_compliance', title: 'Phát hiện tuân thủ', cols: CP_XLSX_COLS,
    rows: cpState.rows.map(f => ({ ...f, code: cpCode(f), severity: FINDING_LABEL[findingLevel(f)], vcenterKey: f.vcenterKey ? uiVcName(f.vcenterKey) : '' })),
    notes: [['Tìm', $('#complianceSearch').value.trim()], ['Mức độ', sel('#complianceSeverityFilter')], ['Loại kiểm tra', sel('#complianceTypeFilter')]] });
}

function cpBind() {
  const list = $('#complianceList');
  if (!list || cpState.bound) return;
  cpState.bound = true;
  $('#complianceTypeFilter').insertAdjacentHTML('beforeend', '<option value="n1">Cluster không chịu mất 1 host</option>');
  const bar = $('#complianceSeverityFilter').parentElement;
  [['#complianceSeverityFilter', 'Mức độ'], ['#complianceTypeFilter', 'Loại kiểm tra']].forEach(([id, text]) => {
    const sel = $(id), field = Object.assign(document.createElement('label'), { className: 'field' });
    field.innerHTML = `<span>${text}</span>`;
    sel.replaceWith(field);
    field.append(sel);
  });
  if (uiPhone()) {
    const rest = [...bar.children].slice(1);
    bar.insertAdjacentHTML('beforeend', uiPhoneFold('<i></i>'));
    bar.querySelector('.ui-fold-body').replaceChildren(...rest);
  }
  $('#btnExportComplianceXlsx').onclick = (e) => cpExport(e.currentTarget);
  $('#btnCopyCompliance').onclick = () => capCopyList(cpState.rows.map(f => [f.entity, f.ip]));
  $('#btnCpThresholds').onclick = async () => {
    const P = appState.policy;
    if (await uiConfirm(`Overcommit CPU tối đa ${fmtX(P.cpuOvercommitMax)}, RAM tối đa ${fmtX(P.ramOvercommitMax)}. Từ 80 % ngưỡng là THEO DÕI, quá 100 % là vượt ngưỡng.${P.includeStorage ? ` Storage: theo dõi từ ${fmtNum(P.dsWarn, 0)} %, cảnh báo từ ${fmtNum(P.dsHigh, 0)} %.` : ''}`,
      { title: 'Ngưỡng đang dùng', okLabel: 'Sửa ở Cài đặt', cancelLabel: 'Đóng', danger: false })) goPage('settings');
  };
  list.addEventListener('click', (e) => {
    if (e.target.closest('[data-cp-allsev]')) { cpState.showInfo = true; const s = $('#complianceSeverityFilter'); s.value = 'all'; s.dispatchEvent(new Event('change', { bubbles: true })); s.focus(); return; }
    const o = e.target.closest('[data-cp]'); if (o) cpOpen(o.dataset.cp, true);
  });
  list.addEventListener('keydown', (e) => uiListKeys(e, 'cp', cpState.selected, (c) => cpOpen(c, false, true), () => uiFocusDetail('#complianceDetail')));
  $('#complianceDetail').addEventListener('click', (e) => {
    if (e.target.closest('[data-cp-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (!e.target.closest('[data-cp-clear]')) return;      // the open finding stays; the page filters go
    const f = cpFind(cpState.selected);
    cpClearFilters();
    if (f && f.severity === 'info') cpState.showInfo = true;
    cpState.deep = cpState.selected;
    renderComplianceTable();
    renderComplianceKpis();
  });
}

function renderComplianceView() {
  cpBind();
  cpReadHash();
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
  else { cpState.cl = ''; Object.assign(appState.compliance, { search: '', severity: 'all', type: 'all' }); reset('#complianceSearch', '#complianceSeverityFilter', '#complianceTypeFilter'); }
  reset('#filterCluster');
  $('#filterCluster').dispatchEvent(new Event('change', { bubbles: true }));   // core.js resets the host and redraws every view
});

/* ---------- Inventory: Host table ---------- */
// Rows exactly as the Host table shows them (global filter + search + sort);
// shared by the renderer and the Excel export so "what you see is what you get".
/* Hosts under the page scope, worst first. */
function hostScopeRows() {
  return buildHostRows().filter(h => (appState.filters.cluster === 'all' || h.cluster === appState.filters.cluster)
    && (appState.filters.host === 'all' || h.host === appState.filters.host))
    .sort((a, b) => uiLevelCmp(a.overall.cls, b.overall.cls) || Math.max(b.cpuPct, b.ramPct) - Math.max(a.cpuPct, a.ramPct));
}

function getHostTableRows() {
  const q = appState.hostTableSearch.trim().toLowerCase();
  const rows = hostScopeRows().filter(h => !q || `${h.host} ${h.cluster}`.toLowerCase().includes(q));      // worst first until a header is clicked
  return applySort(rows, 'hostTable', (r, key) => r[key]);
}

/* Heaviest host under the page scope (the search box does not change the conclusion). */
function renderInventoryVerdict() {
  capGroupClusters();
  const box = $('#invVerdict');
  const rows = hostScopeRows();
  if (!rows.length) { box.innerHTML = ''; return; }
  const peak = (h) => (h.ramPct >= h.cpuPct ? ['RAM', h.ramPct] : ['CPU', h.cpuPct]);
  const worst = rows[0], lv = worst.overall.cls, meta = `${fmtInt(rows.length)} host`;
  const [what, pct] = peak(worst), more = rows.filter(h => h.overall.cls !== 'ok').length - 1;
  const text = lv === 'ok' ? `Mọi host đều trong ngưỡng CPU và RAM; cao nhất là ${worst.host} (${what} ${fmtNum(pct, 1)}\u00a0% ngưỡng).`
    : `${worst.host} ${what} ở ${fmtNum(pct, 1)}\u00a0% ngưỡng overcommit.${more ? ` Còn ${fmtInt(more)} host khác từ THEO DÕI trở lên.` : ''}`;
  box.innerHTML = uiVerdict(lv, meta, text, [], 'Kết luận host');
}

function renderHostTable() {
  const rows = getHostTableRows();
  capSyncUrl();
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

/* Related figures share a cell so the whole row fits at 1440 px (IP under the VM name, rule 9). */
const CAP_VM_COLS = [['vm', 'VM · IP'], ['cluster', 'Cluster · host'], ['powerState', 'Trạng thái nguồn'], ['vcpu', 'vCPU · RAM'], ['diskUsedPct', 'Disk dùng / cấp'], ['lastActivityDays', 'Idle / tắt (ngày)']];
function renderVmTable() {
  const head = $('#vmTable thead tr');
  if (head.cells.length !== CAP_VM_COLS.length) head.innerHTML = CAP_VM_COLS.map(([k, l]) => `<th data-key="${k}">${l}</th>`).join('');
  const rows = getVmTableRows();
  capSyncUrl();
  const tbody = $('#vmTable tbody');
  $('#vmRowCount').textContent = `${fmtInt(rows.length)} VM`;
  if (!rows.length) { tbody.innerHTML = uiNoMatchRow(6, appState.vms.length, 'data-cap-clear="vm"', 'VM', 'Chưa có VM nào.'); return; }

  tbody.innerHTML = rows.map(v => `
    <tr>
      <td>${uiEntityLink('vm', v.vm, v.vcenterKey)}<span class="muted-sub mono">${esc(v.ipAddress || '—')}</span></td>
      <td data-label="Cluster · host"><div>${uiEntityLink('cluster', v.cluster, v.vcenterKey, false)}<span class="muted-sub">${esc(v.host || '—')}</span></div></td>
      <td data-label="Trạng thái nguồn"><span class="tag${v.isPoweredOn ? ' tag-on' : ''}">${v.isPoweredOn ? 'Đang bật' : 'Đang tắt'}</span></td>
      <td class="mono" data-label="vCPU · RAM"><div>${fmtInt(v.vcpu)} vCPU<span class="muted-sub">${fmtNum(v.ramGB,0)}\u00a0GB</span></div></td>
      <td data-label="Disk dùng / cấp"><div>${barCellHtml(v.diskUsedPct)}<span class="muted-sub">${fmtNum(v.diskUsedGB,0)} / ${fmtNum(v.diskProvGB,0)}\u00a0GB</span></div></td>
      <td class="mono" data-label="Idle / tắt">${v.isPoweredOn ? (isFinite(v.lastActivityDays) ? `Idle ${fmtInt(v.lastActivityDays)}` : '—') : (isFinite(v.powerOffDays) ? `Tắt ${fmtInt(v.powerOffDays)}` : '—')}</td>
    </tr>
  `).join('');
  uiPhoneRows($('#vmTable'), 10);
}

const CAP_URL = [['hq', 'hostTableSearch', '#hostSearch', ''], ['vq', 'vmTableSearch', '#vmSearch', ''], ['vcl', 'vmClusterFilter', '#vmClusterFilter', 'all'], ['vst', 'vmStatusFilter', '#vmStatusFilter', 'all']];
function capSyncUrl() {
  if ($('#viewInventory').classList.contains('hidden') || !appState.vms.length) return;      // nothing loaded yet: the URL still holds what to restore
  uiSetHashParams(Object.fromEntries(CAP_URL.map(([p, k, , none]) => [p, appState[k] === none ? '' : appState[k]])));
}
let capLastQuery = '';
function renderInventoryView() {
  const q = uiHashParams().get('q');     // ?q= seeds both search boxes once per hash (deep links); no q = unchanged
  if (q && capLastQuery !== uiPageHash()) {
    capLastQuery = uiPageHash();
    appState.hostTableSearch = appState.vmTableSearch = q;
    $('#hostSearch').value = $('#vmSearch').value = q;
  }
  const params = uiHashParams();
  CAP_URL.forEach(([p, k]) => { if (params.has(p)) appState[k] = params.get(p); });
  if (appState.vms.length) syncVmClusterFilterOptions();
  CAP_URL.forEach(([, k, el]) => { $(el).value = appState[k]; });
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
