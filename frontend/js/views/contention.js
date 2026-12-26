/* =========================================================
   Capacity → Hiệu suất VM (ICO v2 G9c, VP-2): CPU ready / co-stop, balloon, swap, disk latency read with QueryPerf
   (realtime, 15 minutes averaged at each sync), why a VM is slow and what to do. Data: contention/advice.report (levels = Inbox).
   Separate from the overcommit % of the Capacity tab (allocation vs threshold).
   ========================================================= */
const ctnState = { q: '', view: '', sel: '', root: '', days: 7, data: null, charts: [], hm: { metric: 'readyP95', days: 7, data: null, chart: null }, open: { cl: false, hm: false } };
const CTN_HM = { readyP95: 'Chờ CPU p95 (Ready, %)', costopP95: 'Co-stop p95 (%)', contendedPct: 'VM đang chờ CPU (%)' };
const CTN_VIEWS = { slow: 'Đang chậm', short: 'Thiếu tài nguyên', extra: 'Thừa tài nguyên', all: 'Tất cả' };
const CTN_LV = (lv) => uiLevelPill(lv === 'ok' ? 'ok' : lv);
const CTN_TIPS = { 'CPU ready': 'Tỷ lệ thời gian vCPU đã sẵn sàng chạy nhưng phải chờ CPU vật lý của host.',
  'Co-stop': 'Tỷ lệ thời gian một vCPU phải chờ các vCPU khác của cùng VM. Cao khi VM có quá nhiều vCPU: giảm số vCPU.',
  Balloon: 'RAM host thu lại từ VM qua driver VMware Tools: host đang thiếu RAM.', Swap: 'RAM của VM bị đẩy ra đĩa: VM chậm rõ.' };

/* The top-bar scope this page follows: vCenter, plus the cluster / host carried over from the Capacity pages. */
const ctnScope = () => {
  const s = scopeNow();
  return { vc: s.svc === 'import' ? '' : s.svc, cl: s.scl, host: s.sh };
};

/* The report narrowed to that scope (the API has no filter): rows, clusters and the counts of the summary. */
function ctnScoped(d) {
  const sc = ctnScope();
  if (!d || !(sc.vc || sc.cl || sc.host)) return d;
  const keep = (l, hostOf) => l.filter(r => (!sc.vc || r.vcenterKey === sc.vc) && (!sc.cl || r.cluster === sc.cl) && (!sc.host || !hostOf || r[hostOf] === sc.host));
  const vms = keep(d.vms, 'host'), hosts = keep(d.hosts, 'name'), clusters = keep(d.clusters), roots = keep(d.roots || []);
  const hot = (l) => l.filter(r => r.level !== 'ok').length;
  return { ...d, vms, hosts, clusters, roots, others: keep(d.others), summary: { ...d.summary, level: uiWorst('ok', ...[...vms, ...hosts, ...clusters].map(r => r.level)),
    vms: vms.length, hosts: hosts.length, hotVms: hot(vms), badVms: vms.filter(r => r.level === 'bad').length, hotHosts: hot(hosts) } };
}
const ctnN = (v, d = 1) => (v === null || v === undefined ? '—' : uiNumber(v, d));

async function renderContentionView() {
  const mount = $('#contentionMount');
  if (!mount) return;
  ctnBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('q')) { ctnState.q = p.get('q'); ctnState.view = 'all'; }
  if (CTN_VIEWS[p.get('view')]) ctnState.view = p.get('view');
  if (p.has('sel')) ctnState.sel = p.get('sel');
  const keep = uiSheetKeep(mount);
  mount.innerHTML = uiLoading();
  try {
    ctnState.data = await apiShared(api.contention.report, 60000);
    ctnRender(mount, p.has('sel'), keep);
  } catch (err) { mount.innerHTML = uiError(err.message, '', '', 'Không tải được số đo nghẽn tài nguyên'); }
}

/* Reasons that do not restate a figure already shown as the row's main number / in the detail's figures (ready %, disk latency). */
const ctnPct = (t) => String(t).replace(/(\d)%/g, '$1\u00a0%');
const ctnWhyText = (r) => ctnPct(r.reasons.filter(x => !/^(CPU ready|độ trễ disk)/.test(x)).join('; '));
const ctnWhy = (r) => esc(ctnWhyText(r));

/* Rows of a view: hosts have a level only; a VM may be in several groups. */
const ctnIn = (r, view) => view === 'all' || (r.groups ? r.groups.includes(view) : view === 'slow' && r.level !== 'ok');
/* The causes in a line, and what to do: raise, cut, or the first cause's action. */
const ctnCauses = (r) => (r.causes || []).map(c => c.label).join(', ');
/* The row's bold figure is the one behind its main cause, not always CPU ready. */
const ctnFigure = (r) => { const mb = (r.balloonMB || 0) + (r.swappedMB || 0); return ((r.causes || [])[0] || {}).key === 'ram' && mb ? `Thiếu RAM ${uiNumber(mb)}\u00a0MB` : `Chờ CPU ${ctnN(r.readyPct, 2)}\u00a0%`; };
const ctnTodo = (r) => [...(r.causes || []).map(c => c.action), r.cut ? `${r.cut.text}.` : ''].filter(Boolean).join(' ');
const ctnPlanText = (p) => (p ? [...p.steps.map((s, i) => `${i + 1}. ${s.text}${s.off ? ' (cần tắt VM khi làm)' : ''}`), p.note].filter(Boolean).join('\n') : '');

/* Kế hoạch of one VM (showback/plan.py): what to do, in order, with the money of each step. */
function ctnPlanHtml(p, helps, note) {
  if (!p) return '';
  const money = (s) => (s.saving ? `<span class="muted-sub">tiết kiệm ${uiMoney(s.saving)} / tháng</span>` : s.cost ? `<span class="muted-sub">thêm ${uiMoney(s.cost)} / tháng</span>` : '');
  const n = (k) => p.steps.filter(s => s[k]).length;
  const total = [n('saving') > 1 ? `Tiết kiệm ${uiMoney(p.saving)} mỗi tháng.` : '', n('cost') > 1 ? `Chi phí thêm ${uiMoney(p.cost)} mỗi tháng.` : '', n('off') > 1 ? 'Làm các bước cần tắt VM trong một lần tắt.' : ''].filter(Boolean).join(' ');
  return `<section class="ct-causes"><h3 class="panel-sub">Kế hoạch cho VM này</h3>
    ${p.steps.length ? `<ol class="ct-plan">${p.steps.map(s => `<li>${esc(s.text)}${s.off ? ` ${uiTag('cần tắt VM khi làm')}` : ''}${money(s)}</li>`).join('')}</ol>` : ''}
    ${[total, helps && `Giúp giảm nghẽn: ${helps}.`, note, p.note].filter(Boolean).map(t => `<p class="muted-sub">${esc(t)}</p>`).join('')}
    ${p.saving ? '<a class="link-btn" href="#/owners/reclaim">Mở Dọn rác hệ thống</a>' : ''}</section>`;
}

/* "Vì sao VM chậm?" of one VM: causes with figures and action, then its plan. */
function ctnCausesHtml(r, plan) {
  if (!r.groups) return '';
  const item = (title, tag, text, act, link) => `<li class="home-item"><div class="home-item-main"><b>${esc(title)}</b> ${uiTag(tag)}
      <p class="home-item-detail">${esc(ctnPct(text))}</p>${act ? `<p>${esc(act)}</p>` : ''}${link ? `<a class="link-btn" href="#/${esc(link)}">Mở Dọn rác hệ thống</a>` : ''}</div></li>`;
  const list = r.causes.map(c => item(c.label, c.strength === 'strong' ? 'số đo rõ' : 'có thể', c.evidence, c.action, c.link));
  const slow = r.groups.includes('slow'), miss = r.unmeasured.length ? `Chưa đo được: ${r.unmeasured.join(', ')}.` : '';
  const none = slow && !r.causes.length ? 'Chưa đủ số đo để kết luận.' : '';
  const todo = ctnPlanHtml(plan, r.helps, r.cut && r.cut.note);
  if (!list.length && !none) return todo;
  return `<section class="ct-causes"><h3 class="panel-sub">${slow ? 'Vì sao VM chậm?' : 'Đề xuất'}</h3>${none ? uiNote(none) : ''}
    ${list.length ? `<ul class="home-list">${list.join('')}</ul>` : ''}${miss ? `<p class="muted-sub">${esc(miss)}</p>` : ''}</section>${todo}`;
}

/* One resource pool or host behind many slow VMs (contention/roots): the button narrows the list to its VMs. */
const ctnRootKey = (x) => [x.vcenterKey, x.cluster, x.kind, x.name, x.vms[0]].join('|');          // two pools may have one name
const ctnRoot = (d) => (d.roots || []).find(x => ctnRootKey(x) === ctnState.root);
function ctnRootsHtml(d) {
  if (!(d.roots || []).length) return '';
  return `<section aria-label="Nguyên nhân chung"><h3 class="panel-title">Nguyên nhân chung của nhiều VM</h3><ul class="home-list">${d.roots.map(x => {
    const on = ctnRootKey(x) === ctnState.root;
    return `<li><b>${esc(x.cluster)} · ${esc(uiVcName(x.vcenterKey))}</b>: ${esc(x.text)} ${esc(x.action)}
      <button class="btn btn-ghost btn-sm" type="button" data-ct-root="${esc(ctnRootKey(x))}" aria-pressed="${on}">${on ? 'Bỏ lọc' : `Xem ${fmtInt(x.count)} VM`}</button></li>`; }).join('')}</ul></section>`;
}

function ctnMatch(r) {
  const q = ctnState.q.toLowerCase(), x = ctnRoot(ctnState.data);
  if (x && !(r.vcenterKey === x.vcenterKey && r.kind === 'vm' && x.vms.includes(r.name))) return false;
  return !q || [r.name, r.cluster, r.host, r.ip, r.vcenterKey].some(v => String(v || '').toLowerCase().includes(q));
}

/* Verdict: VMs / hosts over a threshold, the worst cluster and the highest CPU ready. */
function ctnVerdict(d) {
  const s = d.summary, t = d.thresholds;
  if (!s.vms && !s.hosts) return uiNote('Chưa có số đo nghẽn (chỉ vCenter có số đo) — chờ lần đồng bộ vCenter tới.');
  const lv = s.level;
  const meta = `${fmtInt(s.vms)} VM · ${fmtInt(s.hosts)} host đã đo${s.capturedAt ? ` lúc ${uiDateTime(s.capturedAt, 'short')}` : ''}`;
  if (lv === 'ok') return uiVerdict('ok', meta, 'Không VM hay host nào đang nghẽn.', [], 'Kết luận nghẽn tài nguyên');
  const hotCl = d.clusters.filter(c => c.level !== 'ok').sort((a, b) => b.sharePct - a.sharePct);
  const top = d.vms.filter(r => r.readyPct !== null).sort((a, b) => b.readyPct - a.readyPct)[0];
  const parts = [[s.hotVms, 'VM nghẽn'], [s.hotHosts, 'host nghẽn'], [hotCl.length, 'cluster có nhiều VM nghẽn']].filter(([n]) => n).map(([n, w]) => `${fmtInt(n)} ${w}`);
  const points = [];
  if (top && top.readyPct >= t.ready[0]) points.push(`Chờ CPU (Ready) cao nhất ${ctnN(top.readyPct)}\u00a0% ở ${top.name} (${top.ip || 'không có IP'}).`);
  const twin = hotCl[0] && d.clusters.some(c => c !== hotCl[0] && c.cluster === hotCl[0].cluster);      // same name on another vCenter
  if (hotCl[0]) points.push(`${hotCl[0].cluster}${twin ? ` · ${uiVcName(hotCl[0].vcenterKey)}` : ''}: ${fmtInt(hotCl[0].hot)} / ${fmtInt(hotCl[0].vms)} VM nghẽn.`);
  return uiVerdict(lv, meta, parts.length ? `${parts.join(', ')}.` : 'Có balloon, swap hoặc độ trễ disk vượt ngưỡng — xem bảng bên dưới.', points, 'Kết luận nghẽn tài nguyên');
}

/* What a cut gives back: vCPU, then GB of RAM (the report has no inventory size: read the loaded inventory). */
function ctnFreed(r) {
  const c = r.cut || {}, vm = c.ramAfter && appState.vms.find(v => v.vm === r.name && v.vcenterKey === r.vcenterKey);
  return { vcpu: c.vcpuAfter ? r.vcpu - c.vcpuAfter : 0, ramGB: vm ? vm.ramGB - c.ramAfter : 0 };
}
const ctnFreedText = (f) => [f.vcpu > 0 && `−${uiNumber(f.vcpu)} vCPU`, f.ramGB > 0 && `−${uiNumber(f.ramGB)}\u00a0GB RAM`].filter(Boolean).join(' · ');

/* One list, worst level first, then the main figure (ready % of a VM, latency of a host); a wide screen opens its first row = the worst.
   The screen and the Excel read the same rows. */
function ctnList(d) {
  d = ctnScoped(d);
  const keep1 = (r) => ctnMatch(r) && ctnIn(r, ctnState.view);
  const vms = d.vms.filter(keep1), hosts = d.hosts.filter(keep1);
  const items = [...hosts.map(r => ({ kind: 'host', r, n: r.latencyMs || 0 })), ...vms.map(r => ({ kind: 'vm', r, n: r.readyPct || 0 }))]
    .sort((x, y) => uiLevelCmp(x.r.level, y.r.level) || y.n - x.n);
  if (ctnState.view === 'extra') {      // the biggest cut first, not the worst CPU ready
    const freed = new Map(items.map(i => [i, ctnFreed(i.r)]));
    items.sort((x, y) => freed.get(y).vcpu - freed.get(x).vcpu || freed.get(y).ramGB - freed.get(x).ramGB);
  }
  return { items, vms, hosts };
}

const CTN_XLSX_COLS = [['kind', 'Loại'], ['name', 'Tên'], ['ip', 'IP'], ['level', 'Trạng thái'], ['cluster', 'Cluster'], ['vcenterKey', 'vCenter'], ['readyPct', 'CPU ready (%)', 'num1'],
  ['costopPct', 'Co-stop (%)', 'num1'], ['latencyMs', 'Độ trễ disk (ms)', 'num1'], ['balloonMB', 'Balloon (MB)', 'int'], ['swappedMB', 'Swap (MB)', 'int'], ['vcpu', 'vCPU', 'int'], ['why', 'Lý do'],
  ['limitedPct', 'Bị limit giữ (%)', 'num1'], ['dropPct', 'Gói mạng rớt (%)', 'num1'], ['group', 'Nhóm'], ['cause', 'Nguyên nhân'], ['todo', 'Đề xuất'],
  ['plan', 'Kế hoạch'], ['saving', 'Tiết kiệm / tháng (đ)', 'int']];
async function ctnExport(btn) {
  const rows = ctnList(ctnState.data).items.map(({ kind, r }) => ({ ...r, kind: kind === 'vm' ? 'VM' : 'Host', level: uiLevelText(r.level), vcenterKey: uiVcName(r.vcenterKey), why: ctnWhyText(r),
    group: (r.groups || []).map(g => CTN_VIEWS[g]).join(', '), cause: ctnCauses(r), todo: ctnTodo(r),
    plan: ctnPlanText(r.plan), saving: r.plan ? r.plan.saving : null }));
  await uiExportList({ btn, filename: 'ICO_Hieu_suat_VM', title: 'Hiệu suất VM', cols: CTN_XLSX_COLS, rows,
    notes: [['Tìm', ctnState.q], ['Nguyên nhân chung', (ctnRoot(ctnState.data) || {}).name], ['Nhóm', ctnState.view !== 'all' && CTN_VIEWS[ctnState.view]]] });
}

/* deep: a ?sel= link opens the detail (phones: the sheet); keep: puts back a sheet that was open before the redraw. */
function ctnRender(mount, deep, keep) {
  const all = ctnState.data, d = ctnScoped(all), s = d.summary, t = d.thresholds;
  const sc = ctnScope(), vc = sc.vc;
  const row = (kind, r, i, right, meta) => `<li class="hm-row" role="option" id="ct-r-${i}" data-ct-open="${esc(`${kind}|${r.vcenterKey}|${r.name}`)}" aria-selected="${ctnState.sel === `${kind}|${r.vcenterKey}|${r.name}`}">
      <span class="hm-lv lv-${esc(r.level)}" aria-hidden="true"></span><span class="hm-t">${uiTag(kind === 'vm' ? 'VM' : 'Host')} ${esc(r.name)}${kind === 'vm' ? ` ${uiVmIp(r.ip)}` : ''}</span>
      <span class="hm-r"><b>${right}</b><span class="sr-only"> ${esc(uiLevelText(r.level))}</span></span><span class="hm-m">${meta}${ctnWhy(r) ? `<span class="muted-sub">${ctnWhy(r)}</span>` : ''}</span></li>`;
  if (!ctnState.view) ctnState.view = Object.keys(CTN_VIEWS).find(v => [...d.vms, ...d.hosts].some(r => ctnIn(r, v))) || 'all';
  if (location.hash.startsWith('#/capacity/contention')) uiSetHashParams({ view: ctnState.view, q: ctnState.q });
  const { items, vms, hosts } = ctnList(d);
  const views = uiViews('data-ct-view', ctnState.view, Object.entries(CTN_VIEWS).map(([v, l]) => [v, `${l} ${uiNumber([...d.vms, ...d.hosts].filter(r => ctnIn(r, v)).length)}`]), 'Nhóm');
  const todo = (r) => [ctnCauses(r), r.cut ? r.cut.text : ''].filter(Boolean).join(' · ');
  const lead = (r, facts) => (todo(r) ? `${esc(todo(r))}<span class="muted-sub">${facts}</span>` : facts);      // the cause first
  const shown = items.slice(0, 200).map(({ kind, r }, i) => kind === 'host'
    ? row('host', r, i, `${ctnN(r.latencyMs)} ms`, lead(r, `${esc(r.cluster || '—')} · balloon ${ctnN(r.balloonMB, 0)} MB`))
    : row('vm', r, i, (ctnState.view === 'extra' && ctnFreedText(ctnFreed(r))) || ctnFigure(r), lead(r, `${esc(r.cluster || '—')} · ${uiNumber(r.vcpu)} vCPU · độ trễ ${ctnN(r.latencyMs)} ms`))).join('');
  const clList = applySort(d.clusters.filter(c => !ctnState.q || c.cluster.toLowerCase().includes(ctnState.q.toLowerCase())), 'ctnCl',
    (c, k) => ({ level: -UI_LEVEL_RANK[c.level], cluster: c.cluster, hot: c.hot, share: c.sharePct, ready: c.readyAvg }[k]));
  const clRows = clList.map(c => `<tr>
      <td>${CTN_LV(c.level)}</td><td>${uiEntityLink('cluster', c.cluster, c.vcenterKey)}<span class="muted-sub">${esc(uiVcName(c.vcenterKey))}</span></td>
      <td class="num">${uiNumber(c.hot)} / ${uiNumber(c.vms)}</td><td class="num">${uiNumber(c.sharePct, 1)}\u00a0%</td><td class="num">${uiNumber(c.readyAvg, 2)}\u00a0%</td></tr>`).join('');
  const rule = `CPU ready ≥ ${uiNumber(t.ready[0])}\u00a0% theo dõi, ≥ ${uiNumber(t.ready[1])}\u00a0% cảnh báo; co-stop ≥ ${uiNumber(t.costop[0])}\u00a0%; độ trễ disk ≥ ${uiNumber(t.latency[0])} / ${uiNumber(t.latency[1])} ms; balloon / swap kéo dài ≥ ${uiNumber(t.sustained)} lần đồng bộ; cluster có ≥ ${uiNumber(t.clusterSharePct)}\u00a0% VM nghẽn là cảnh báo. Trung bình 15 phút của mỗi lần đồng bộ vCenter (chỉ đọc), khác % ngưỡng overcommit ở tab Tổng quan. ${CTN_TIPS['CPU ready']}`;
  const hostVm = uiListPage({ verdict: ctnVerdict(d), title: (ctnState.view === 'extra' ? 'VM thừa tài nguyên, thu lại nhiều nhất trước' : 'Host và VM, nghẽn nhiều nhất trước') + uiInfo(rule, 'Ngưỡng đánh giá'),
    bar: uiListBar({ qAttr: 'data-ct-q', q: ctnState.q, placeholder: 'VM, IP, host, cluster',
      extra: `${views}${uiMoreMenu([{ label: 'Danh sách đang lọc (Excel)', attr: `data-ct-xlsx${items.length ? '' : ' disabled'}` }, { label: `Kế hoạch tối ưu${vc ? ', mọi vCenter' : ''} (PDF)`, attr: 'data-ct-plan="Pdf"' },
        { label: `Kế hoạch tối ưu${vc ? ', mọi vCenter' : ''} (Excel)`, attr: 'data-ct-plan="Xlsx"' }], 'Xuất danh sách và kế hoạch', { text: 'Xuất báo cáo', icon: 'download' })}` })
      + ctnRootsHtml(d) + (vc ? '' : scopeImportNote())
      + (d.others.length ? `<p class="muted-sub">Còn ${uiNumber(d.others.length)} VM có việc cần làm nhưng không có số đo nghẽn (đang tắt hoặc chưa đo): xem bản Kế hoạch hoặc <a href="#/owners/reclaim">Dọn rác hệ thống</a>.</p>` : ''),
    split: shown ? `<section class="hm-split hm-sheet cp-split" data-sel-param="sel" aria-label="Host và VM nghẽn"><div class="hm-list"><ul class="hm-rows" id="ctnList" role="listbox" tabindex="0" aria-label="Host và VM">${shown}</ul>
        <p class="hm-hint"><span>${uiNumber(hosts.length)} host · ${uiNumber(Math.min(vms.length, items.length))} VM${items.length > 200 ? ` · hiện 200 / ${uiNumber(items.length)} dòng, lọc thêm để xem phần còn lại` : ''}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="ctnDetail" aria-live="polite">${uiEmpty('Chọn một host hoặc VM ở danh sách bên trái.')}</div></section>`
      : d.vms.length + d.hosts.length ? uiNoMatch(d.vms.length + d.hosts.length, 'data-ct-clear', 'VM hay host') : uiEmpty('Chưa có số đo trong phạm vi này.') });
  mount.innerHTML = `${hostVm}
    <details class="panel" data-ct-fold="cl"${ctnState.open.cl ? ' open' : ''}><summary class="panel-title">Theo cluster</summary>
      <div class="table-scroll"><table class="data-table" id="ctnClTable"><thead><tr><th data-key="level">Mức</th><th data-key="cluster">Cluster</th><th class="num" data-key="hot">VM nghẽn</th><th class="num" data-key="share">Tỷ lệ</th><th class="num" data-key="ready">Chờ CPU TB (Ready)</th></tr></thead>
        <tbody>${clRows || uiNoMatchRow(5, d.clusters.length, 'data-ct-clear', 'cluster', 'Chưa có số đo.')}</tbody></table></div></details>
    ${ctnHmShell()}`;
  bindSortableHeaders('ctnClTable', 'ctnCl', () => ctnRender(mount));
  highlightSortHeaders('ctnClTable', 'ctnCl');
  mount.querySelectorAll('[data-ct-fold]').forEach(el => el.addEventListener('toggle', () => {
    ctnState.open[el.dataset.ctFold] = el.open;
    if (el.open && el.dataset.ctFold === 'hm') ctnHmLoad(mount);      // a chart drawn in a closed block has no size
  }));
  refreshIcons();
  const hot = [s.hotVms && `${fmtInt(s.hotVms)} VM`, s.hotHosts && `${fmtInt(s.hotHosts)} host`].filter(Boolean).join(' và ');
  if (hot) capInboxLine(mount, ['contention'], (n) => `${hot} đang nghẽn, gộp trong ${fmtInt(n)} việc`);
  if (ctnState.open.hm) ctnHmLoad(mount);
  if ($('#ctnList')) {      // a re-render (search, heatmap click) keeps the open detail; a wide screen opens the first row when nothing is picked
    if (!deep) ctnState.sel = uiListPick('#ctnList', 'ctOpen', ctnState.sel);      // a linked row outside the list still opens
    if (keep) keep();
    if (ctnState.sel) ctnSelect(ctnState.sel, !!deep);
    if (deep) uiRevealSplit(mount);
    uiPhoneRows($('#ctnList'), 10);
  }
}

/* Heatmap cluster × time from contention/heatmap (metrics kind "cluster", written at each sync). */
function ctnHmShell() {
  const h = ctnState.hm, sel = (list, cur, attr) => `<select ${attr}>${list.map(([v, l]) => `<option value="${v}"${String(v) === String(cur) ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
  return `<details class="panel" data-ct-hm data-ct-fold="hm"${ctnState.open.hm ? ' open' : ''}><summary class="panel-title">Bản đồ nhiệt</summary><div class="panel-head"><div>
      <p class="panel-sub">Mỗi hàng một cluster, mỗi cột một giờ (khoảng dài hơn thì theo ngày). Ô có ▲ chạm ngưỡng theo dõi; bấm một ô để lọc bảng VM theo cluster đó.</p></div>
      <div class="panel-toolbar"><label class="field"><span>Chỉ số</span>${sel(Object.entries(CTN_HM), h.metric, 'data-ct-hm-metric')}</label>
        <label class="field"><span>Khoảng</span>${sel([[1, '1 ngày'], [7, '7 ngày'], [30, '30 ngày']], h.days, 'data-ct-hm-days')}</label></div></div>
    <div data-ct-hm-body>${ctnState.open.hm ? uiLoading() : ''}</div></details>`;
}

async function ctnHmLoad(mount) {
  const h = ctnState.hm, body = mount.querySelector('[data-ct-hm-body]');
  if (!body) return;
  if (!h.data || h.data.metric !== h.metric || h.data.days !== h.days) {
    body.innerHTML = uiLoading();
    try { h.data = { ...await api.contention.heatmap({ query: { metric: h.metric, days: h.days } }), days: h.days }; }
    catch (err) { h.data = null; body.innerHTML = uiError(err.message); return; }
  }
  ctnHmDraw(body, ctnHmScoped(h.data));
}
function ctnHmScoped(d) {
  const { vc, cl } = ctnScope();
  if (!vc && !cl) return d;
  const at = new Map();
  const clusters = d.clusters.filter((c, i) => (!vc || c.vcenter === vc) && (!cl || c.name === cl) && at.set(i, at.size));
  return { ...d, clusters, values: d.values.filter(x => at.has(x[0])).map(([i, j, v]) => [at.get(i), j, v]) };
}

function ctnHmDraw(body, d) {
  const h = ctnState.hm;
  if (h.chart) { h.chart.dispose(); h.chart = null; }
  if (!d.values.length) { body.innerHTML = uiNote('Chưa có số đo theo cluster cho khoảng này (cần ít nhất một lần đồng bộ vCenter có số đo).'); return; }
  const narrow = matchMedia('(max-width: 480px)').matches, { warn, bad } = d.thresholds, unit = d.unit;
  const when = (iso) => uiDateTime(iso, 'short');
  const lbl = (c) => `${c.name} · ${uiVcName(c.vcenter)}`;
  const stats = d.clusters.map((c, i) => {
    const v = d.values.filter(x => x[0] === i).map(x => x[2]);
    return { c, avg: v.length ? v.reduce((a, b) => a + b, 0) / v.length : null, max: v.length ? Math.max(...v) : null, over: v.filter(x => x >= warn).length, n: v.length };
  });
  const rows = stats.map(x => `<tr><td>${esc(x.c.name)}<span class="muted-sub">${esc(uiVcName(x.c.vcenter))}</span></td><td class="num">${ctnN(x.avg, 2)}${x.avg === null ? '' : unit}</td>
      <td class="num">${ctnN(x.max, 2)}${x.max === null ? '' : unit}</td><td class="num">${uiNumber(x.over)} / ${uiNumber(x.n)}</td></tr>`).join('');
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
    grid: { left: 8, right: 16, top: 8, bottom: 72, containLabel: true },
    tooltip: { position: 'top' },
    tipText: (x) => `${lbl(d.clusters[x.value[1]])}\n${when(d.hours[x.value[0]])}\n${CTN_HM[d.metric]}: ${uiNumber(x.value[2], 2)}${unit}`,
    xAxis: { type: 'category', data: d.hours.map(when), axisLabel: { color: p.muted, hideOverlap: true }, axisLine: { lineStyle: { color: p.axis } }, splitArea: { show: false } },
    yAxis: { type: 'category', data: d.clusters.map(lbl), inverse: true, axisLabel: { color: p.muted }, axisLine: { lineStyle: { color: p.axis } } },
    visualMap: { min: 0, max, dimension: 2, inRange: { color: p.seq }, orient: 'horizontal', left: 'center', bottom: 4, itemHeight: 140,
      text: [`${uiNumber(max, 1)}${unit}`, `0${unit}`], textStyle: { color: p.muted } },
    series: [{ type: 'heatmap', cursor: 'pointer', itemStyle: { borderColor: p.bg, borderWidth: 1 },
      data: d.values.map(([i, j, v]) => ({ value: [j, i, v], ...(v >= warn || d.hours.length <= 12 ? { label: { show: true, formatter: `${v >= warn ? '▲ ' : ''}${d.hours.length <= 12 ? uiNumber(v, 1) : ''}`.trim(), color: '#fff', textBorderColor: '#0b1b33', textBorderWidth: 3 } } : {}) })) }],
  }), (e) => {
    if (!e.value) return;
    Object.assign(ctnState, { q: d.clusters[e.value[1]].name, view: 'all' });
    ctnRender($('#contentionMount'));
  });
}

/* One chart of the trend pane (pure). series = {key: [[time, value]]}, keys = the lines of one unit, warn = {key: watch threshold}. Returns the lines with 2+
   points on one time axis, and flat = [[key, lowest, highest]] when every one of them stays under its threshold and moves by at most a tenth of it (without a
   threshold: only when all zero), and its latest reading in `now` agrees: averages may hide the peak the level is about; null when no line can be drawn. */
function ctnTrend(series, keys, warn, now = {}) {
  const lines = keys.filter(k => (series[k] || []).length > 1);
  if (!lines.length) return null;
  const range = lines.map(k => { const v = series[k].map(p => p[1]); return [k, Math.min(...v), Math.max(...v)]; });
  const flat = range.every(([k, lo, hi]) => (warn[k] ? Math.max(hi, now[k] ?? 0) < warn[k] && hi - lo <= warn[k] / 10 : hi === 0 && !now[k]));
  const times = [...new Set(lines.flatMap(k => series[k].map(p => p[0])))].sort();
  return { times, lines: lines.map(k => { const at = new Map(series[k]); return { key: k, data: times.map(t => at.get(t) ?? null) }; }), flat: flat ? range : null };
}

/* Select a VM / host row (key = kind|vcenter|name): mark it, keep the deep link, load the trend into the pane (phones: a sheet). */
async function ctnSelect(key, open, focus) {
  ctnState.sel = key;
  uiListSelect('#ctnList', 'ctOpen', key, focus);
  uiSelHash({ sel: key }, open);
  const box = $('#ctnDetail');
  if (!box) return;
  const [kind, vc, ...rest] = key.split('|'), name = rest.join('|'), days = ctnState.days;
  const r = (kind === 'vm' ? ctnState.data.vms : ctnState.data.hosts).find(x => x.vcenterKey === vc && x.name === name);
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
  const unit = (v, u, d = 1) => (v === null || v === undefined ? 'chưa đo' : `${uiNumber(v, d)} ${u}`);
  const dl = (t, v) => `<div class="sp-dl-item"><dt>${t}${CTN_TIPS[t] ? uiInfo(CTN_TIPS[t], t) : ''}</dt><dd>${v}</dd></div>`;
  const figures = !r ? [] : kind === 'vm'
    ? [['CPU ready', r.readyPct, '%', 2, true], ['Co-stop', r.costopPct, '%', 2, true], ['Độ trễ disk', r.latencyMs, 'ms', 1, true], ['vCPU', r.vcpu, '', 0, true],
      ['Balloon', r.balloonMB, 'MB', 0], ['Swap', r.swappedMB, 'MB', 0], ['Bị CPU limit giữ lại', r.limitedPct, '%', 2], ['Gói mạng rớt', r.dropPct, '%', 2],
      ['RAM đang hoạt động', r.activeMB === null ? null : r.activeMB / 1024, 'GB', 1]]
    : [['CPU host', r.cpuPct, '%', 0, true], ['Độ trễ disk', r.latencyMs, 'ms', 1, true], ['Balloon', r.balloonMB, 'MB', 0, true]];
  const list = (rows) => `<dl class="sp-dl ct-now">${rows.map(([t, v, u, d]) => dl(t, u ? unit(v, u, d) : uiNumber(v))).join('')}</dl>`;
  const quiet = figures.filter(f => !f[4] && !f[1]);      // zero or not measured: one line, opened on demand
  const now = !r ? '' : list(figures.filter(f => !quiet.includes(f)))
    + (quiet.length ? `<details class="chart-table"><summary>${uiNumber(quiet.length)} số đo bằng 0 hoặc chưa đo</summary>${list(quiet)}</details>` : '');
  const pick = (n) => (n < 2 ? '' : `<div class="form-grid-aligned"><label class="field"><span>Khoảng</span><select data-nodirty data-ct-days>
      ${[7, 30].map(d => `<option value="${d}"${d === days ? ' selected' : ''}>${d} ngày</option>`).join('')}</select></label></div>`);
  const body = (h, n) => `${uiSheetBar('data-ct-back')}
    ${uiDetailHead(`${kind === 'vm' ? 'VM' : 'Host'} ${esc(name)}`, `${esc(r ? r.cluster || '—' : '—')} · ${esc(uiVcName(vc))}${kind === 'vm' && r ? ` · ${uiVmIp(r.ip)}` : ''}`,
      r ? `${CTN_LV(r.level)}${ctnWhy(r) ? ` <span class="muted-sub">${ctnWhy(r)}</span>` : ''}` : '')}
    ${uiDetailActions(`<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref(kind, name, vc))}">Mở thẻ ${kind === 'vm' ? 'VM' : 'host'}</a>`)}
    ${r ? ctnCausesHtml(r, r.plan) : ''}${now}${pick(n)}${h}`;
  const show = (chart, n) => {
    box.innerHTML = body(chart, n);
    capWork(box, (items) => items.find(i => i.source === 'contention' && (decodeURIComponent(i.query) === `q=${name}`
      || (i.events || []).some(ev => ev.entity && ev.entity.name === name && ev.entity.vc === vc))));
  };
  show(uiLoading(), 0);
  let h;
  try { h = await api.contention.history({ query: { kind, name, vc, days } }); }
  catch (err) { if (ctnState.sel === key) show(uiError(err.message), 0); return; }
  if (ctnState.sel !== key || ctnState.days !== days) return;      // another row / range was picked meanwhile
  const keys = Object.keys(h), n = Math.max(0, ...keys.map(k => h[k].length)), t = ctnState.data.thresholds;
  const label = { readyPct: 'CPU ready (%)', costopPct: 'Co-stop (%)', latencyMs: 'Độ trễ disk (ms)', balloonMB: 'Balloon (MB)' };
  const warn = { readyPct: t.ready[0], costopPct: t.costop[0], latencyMs: t.latency[0] };
  const groups = [['readyPct', 'costopPct'], ['latencyMs'], ['balloonMB']].map(g => ctnTrend(h, g, warn, r)).filter(Boolean);      // one unit, one axis
  const none = keys.filter(k => h[k].length < 2);
  const canvas = (g, i) => `<div class="infra-chart"><canvas data-ct-chart="${i}" aria-label="Xu hướng ${esc(g.lines.map(l => label[l.key]).join(', '))}"></canvas></div>`;
  const flatText = (g) => g.flat.map(([k, lo, hi]) => { const a = uiNumber(lo, 2), b = uiNumber(hi, 2); return `${label[k]} ${a === b ? a : `${a}–${b}`}`; }).join(' · ');
  show(n < 2 ? uiNote(`Chưa đủ số đo để vẽ xu hướng: mới có ${n} lần đọc, cần ít nhất 2. Biểu đồ hiện sau lần đồng bộ vCenter kế tiếp.`)
    : groups.map((g, i) => (g.flat ? `<details class="ct-flat"><summary>Gần như không đổi (trung bình theo mốc): ${esc(flatText(g))}</summary>${canvas(g, i)}</details>` : canvas(g, i))).join('')
      + (none.length ? `<p class="muted-sub">Chưa đủ số đo: ${esc(none.map(k => label[k]).join(', '))}.</p>` : ''), n);
  refreshIcons();
  if (n < 2) return;
  ctnState.charts.forEach(c => c.destroy());
  const pal = chartPalette();
  ctnState.charts = groups.map((g, gi) => uiChart(box.querySelector(`[data-ct-chart="${gi}"]`), {
    type: 'line',
    data: { labels: g.times.map(x => uiDateTime(x, 'short')),
      datasets: g.lines.map((l, i) => ({ label: label[l.key], data: l.data, spanGaps: true, borderColor: chartSeriesColor(i), backgroundColor: chartSeriesColor(i), pointRadius: 0, tension: 0.2 })) },
    options: { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
      scales: { y: { beginAtZero: true, ticks: { color: pal.axis }, grid: { color: pal.grid } }, x: { ticks: { color: pal.axis, maxTicksLimit: 8 }, grid: { display: false } } },
      plugins: { legend: { labels: { color: pal.text } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${uiNumber(c.parsed.y, 2)}` } } } },
  }));
}

function ctnBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-ct-q]')) return;
    ctnState.q = e.target.value.trim();
    clearTimeout(ctnBind.t);
    ctnBind.t = setTimeout(() => { const pos = e.target.selectionStart; ctnRender(mount); const el = mount.querySelector('[data-ct-q]'); el.focus(); el.setSelectionRange(pos, pos); }, 300);
  });
  mount.addEventListener('change', (e) => {
    const m = e.target.closest('[data-ct-hm-metric]'), n = e.target.closest('[data-ct-hm-days]');
    if (!m && !n) return;
    if (m) ctnState.hm.metric = m.value; else ctnState.hm.days = Number(n.value);
    ctnHmLoad(mount);
    mount.querySelectorAll('[data-ct-hm-metric]').forEach(x => { x.value = ctnState.hm.metric; });
  });
  mount.addEventListener('change', (e) => {
    if (!e.target.closest('[data-ct-days]')) return;
    ctnState.days = Number(e.target.value);
    ctnSelect(ctnState.sel, false);
  });
  mount.addEventListener('click', (e) => {
    const xl = e.target.closest('[data-ct-xlsx]');
    if (xl) { ctnExport(xl); return; }
    const pl = e.target.closest('[data-ct-plan]');
    if (pl) { api.contention[`plan${pl.dataset.ctPlan}`].download({}, `ICO_Ke_hoach_toi_uu_VM.${pl.dataset.ctPlan.toLowerCase()}`); return; }
    const view = e.target.closest('[data-ct-view]');
    if (view) { ctnState.view = view.dataset.ctView; ctnState.sel = ''; ctnRender(mount); mount.querySelector(`[data-ct-view="${ctnState.view}"]`).focus(); return; }
    const root = e.target.closest('[data-ct-root]');
    if (root) {
      const key = root.dataset.ctRoot;
      Object.assign(ctnState, { root: ctnState.root === key ? '' : key, view: 'all', q: '', sel: '' });
      ctnRender(mount);
      [...mount.querySelectorAll('[data-ct-root]')].find(b => b.dataset.ctRoot === key).focus();
      return;
    }
    if (e.target.closest('[data-ct-clear]')) { Object.assign(ctnState, { q: '', view: 'all', root: '' }); ctnRender(mount); return; }
    if (e.target.closest('[data-ct-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const row = e.target.closest('[data-ct-open]');
    if (row && !e.target.closest('a')) ctnSelect(row.dataset.ctOpen, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#ctnList')) return;
    uiListKeys(e, 'ctOpen', ctnState.sel, (k) => ctnSelect(k, false, true), () => uiFocusDetail('#ctnDetail'));
  });
}

/* Entity cards (VM / host): the latest figures. */
function enContentionHtml(r, plan) {
  if (!r) return plan ? enPanel('', ctnPlanHtml(plan)) : '';
  const vm = r.kind === 'vm';
  Object.assign(EN_TIPS, CTN_TIPS);      // ⓘ beside the same figures on the VM / host card
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Hiệu suất ${CTN_LV(r.level)}</div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-nav-link="cap-contention">Hiệu suất VM</button></div></div>
    ${enDl([...(vm ? [['CPU ready', `${ctnN(r.readyPct, 2)}\u00a0%`], ['Co-stop', `${ctnN(r.costopPct, 2)}\u00a0%`], ['Swap', `${ctnN(r.swappedMB, 0)} MB`]] : []),
      ['Balloon', `${ctnN(r.balloonMB, 0)} MB`], ['Độ trễ disk', `${ctnN(r.latencyMs)} ms`]])}
    ${r.reasons.length ? `<p class="muted-sub">${esc(r.reasons.join('; '))}</p>` : ''}${ctnCausesHtml(r, plan)}</section>`;
}
