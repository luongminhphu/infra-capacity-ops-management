/* =========================================================
   Hệ thống & Owner → Chi phí (showback, ICO v2 G9e): monthly cost of the infrastructure each system / department uses, at the
   internal unit prices of the fiscal year. Data: showback (showback/service.report — same as the PDF / Excel, system dialog
   and Owner portal). Prices: Chi phí admin (server-checked).
   ========================================================= */
const sbState = { year: 0, data: null, by: 'system', flow: null, chart: null };
const sbMoney = (v) => uiMoney(v);
const SB_PARTS = [['cpu', 'CPU'], ['ram', 'RAM'], ['disk', 'Disk'], ['backup', 'Backup'], ['license', 'License']];
const SB_TOP = 15;
const SB_MIN_SHARE = 0.03;      // a system under 3 % of the month is one thin line: merged into "Khác"
const SB_UNASSIGNED = 'Chưa gán hệ thống';
const SB_NO_DEPT = 'Chưa có phòng ban';
/* No unit price above 0 for the year: every amount would read 0 đ — shown as a state, not as "free infrastructure". */
const sbUnpriced = (pr) => ![pr.vcpu, pr.ram_gb, pr.backup_gb, pr.win_vm, ...Object.values(pr.disk_gb || {})].some(v => Number(v) > 0);
const SB_PRICE_ITEMS = [['vcpu', 'vCPU'], ['ram_gb', 'GB RAM'], ['backup_gb', 'GB backup (front-end)'], ['win_vm', 'VM Windows (license)']];

async function renderShowbackView() {
  const mount = $('#showbackMount');
  if (!mount) return;
  sbBind(mount);
  mount.innerHTML = uiLoading();
  try {
    sbState.data = await api.showback.report({ query: { year: sbState.year || undefined } });
    sbState.year = sbState.data.year;
    sbRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

function sbGroupTable(rows, first, bySystem = false) {
  const name = (g) => (bySystem && g.key === null ? SB_UNASSIGNED : sbState.by === 'department' && g.key === 'Chưa có owner' ? SB_NO_DEPT : g.label);      // calc.NO_SYSTEM
  const cell = (label, v) => `<td class="num" data-label="${label}">${v}</td>`;
  const body = rows.map(g => `<tr><td><b>${bySystem && g.key !== null ? uiSystemLink(g.key, g.label) : esc(name(g))}</b></td>${cell('VM', uiNumber(g.vms))}${cell('vCPU', uiNumber(g.vcpu))}
      ${cell('RAM (GB)', uiNumber(g.ramGB))}${cell('Disk (GB)', uiNumber(g.diskGB))}${cell('CPU + RAM', sbMoney(g.cpu + g.ram))}
      ${cell('Disk + backup', sbMoney(g.disk + g.backup))}${cell('License', sbMoney(g.license))}${cell('Tổng / tháng', `<b>${sbMoney(g.total)}</b>`)}</tr>`).join('');
  return `<div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>${esc(first)}</th><th class="num">VM</th><th class="num">vCPU</th>
      <th class="num">RAM (GB)</th><th class="num">Disk (GB)</th><th class="num">CPU + RAM</th><th class="num">Disk + backup</th><th class="num">License</th>
      <th class="num">Tổng / tháng</th></tr></thead><tbody>${body || uiEmptyRow(9, 'Chưa có VM.')}</tbody></table></div>`;
}

/* Flow part → system → department from the VM costs of the report (sums only, no new pricing). Systems beyond the top SB_TOP or
   under SB_MIN_SHARE are one "Khác" node (not when there is only one such system). Returns {nodes: {id: label}, links: [[from, to, v]], rows: [[part, system, dept, v]]}. */
function sbFlow(d) {
  const sys = new Map();
  for (const v of d.vms) {
    const k = v.system ? v.system.id : 'none', g = sys.get(k) || { label: v.system ? `${v.system.code} — ${v.system.name}` : SB_UNASSIGNED, dept: (v.system && v.system.department) || SB_NO_DEPT, cost: {}, total: 0 };
    for (const [p] of SB_PARTS) g.cost[p] = (g.cost[p] || 0) + v.cost[p];
    g.total += v.cost.total;
    sys.set(k, g);
  }
  const real = [...sys].filter(([k]) => k !== 'none').sort((a, b) => b[1].total - a[1].total);
  const floor = SB_MIN_SHARE * [...sys.values()].reduce((n, g) => n + g.total, 0);
  let big = real.slice(0, SB_TOP).filter(([, g]) => g.total >= floor);
  if (real.length - big.length === 1) big = real;
  const keep = new Set(big.map(([k]) => k));
  const cut = real.length - keep.size;
  const nodes = {}, tri = new Map();
  for (const [k, g] of sys) {
    const sid = k === 'none' || keep.has(k) ? `s:${k}` : 's:other', label = sid === 's:other' ? `Khác (${cut} hệ thống)` : g.label;
    nodes[sid] = label; nodes[`d:${g.dept}`] = g.dept;
    for (const [p, pl] of SB_PARTS) {
      if (!g.cost[p]) continue;
      nodes[`p:${p}`] = pl;
      const key = JSON.stringify([p, sid, g.dept]);   // names may hold any character
      tri.set(key, (tri.get(key) || 0) + g.cost[p]);
    }
  }
  const links = new Map(), add = (a, b, v) => { const k = JSON.stringify([a, b]); links.set(k, (links.get(k) || 0) + v); };
  const rows = [...tri].map(([key, v]) => {
    const [p, sid, dept] = JSON.parse(key);
    add(`p:${p}`, sid, v); add(sid, `d:${dept}`, v);
    return [nodes[`p:${p}`], nodes[sid], dept, v];
  });
  return { nodes, links: [...links].map(([k, v]) => [...JSON.parse(k), v]), rows };
}

function sbFlowHtml(f) {
  const narrow = matchMedia('(max-width: 480px)').matches;
  const body = f.rows.map(r => `<tr><td>${esc(r[0])}</td><td data-label="Hệ thống">${esc(r[1])}</td><td data-label="Phòng ban">${esc(r[2])}</td><td class="num" data-label="Số tiền">${sbMoney(r[3])}</td></tr>`).join('');
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Dòng chi phí</div>
    <p class="panel-sub">Thành phần → hệ thống → phòng ban, đồng / tháng. Bấm một hệ thống để mở chi tiết.</p>
    ${narrow || !f.rows.length ? '' : '<div class="sb-flow" data-sb-flow role="group" aria-label="Dòng chi phí"></div>'}
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>Thành phần</th><th>Hệ thống</th>
      <th>Phòng ban</th><th class="num">Số tiền / tháng</th></tr></thead><tbody>${body || uiEmptyRow(4, 'Chưa có chi phí.')}</tbody></table></div></details></section>`;
}

function sbFlowDraw(mount, f, total) {
  if (sbState.chart) { sbState.chart.dispose(); sbState.chart = null; }
  const el = mount.querySelector('[data-sb-flow]');
  if (!el) return;
  const ids = Object.keys(f.nodes), col = (id) => ({ p: 0, s: 1, d: 2 })[id[0]];
  const maxCol = Math.max(...[0, 1, 2].map(c => ids.filter(i => col(i) === c).length));
  el.style.height = `${Math.min(640, 140 + maxCol * 30)}px`;
  const pct = (v) => `${uiNumber(total ? v * 100 / total : 0, 1)}\u00a0%`;
  sbState.chart = uiEChart(el, (p) => ({
    tooltip: { trigger: 'item' },
    tipText: (x) => (x.dataType === 'edge'
      ? `${f.nodes[x.data.source]} → ${f.nodes[x.data.target]}\n${sbMoney(x.data.value)} · ${pct(x.data.value)}`
      : `${f.nodes[x.data.name]}\n${sbMoney(x.value)} · ${pct(x.value)}`),
    series: [{ type: 'sankey', left: 8, right: 130, top: 8, bottom: 8, nodeGap: 10, nodeWidth: 14, emphasis: { focus: 'adjacency' },
      label: { color: p.text, formatter: (x) => f.nodes[x.name] },
      lineStyle: { color: 'gradient', opacity: 0.35, curveness: 0.5 },
      data: ids.map(id => ({ name: id, cursor: id[0] === 's' && /^s:\d+$/.test(id) ? 'pointer' : 'default', itemStyle: { color: chartSeriesColor(col(id) === 0 ? ids.filter(i => col(i) === 0).indexOf(id) : col(id), p) } })),
      links: f.links.map(([source, target, value]) => ({ source, target, value })) }],
  }), (e) => { const m = e.dataType === 'node' && /^s:(\d+)$/.exec(e.name); if (m) location.hash = `#/systems?id=${m[1]}`; });
}

function sbRender(mount) {
  const d = sbState.data, t = d.totals, pr = d.prices, b = d.basis || {}, edit = featureOn('spend') && (uiIsAdmin() || (typeof spCan === 'function' && spCan('admin')));
  sbState.flow = sbFlow(d);
  const now = new Date().getFullYear();
  const years = [now + 1, now, now - 1, now - 2];
  const by = { system: ['bySystem', 'Hệ thống'], department: ['byDepartment', 'Phòng ban'], cluster: ['byCluster', 'Cluster'] }[sbState.by];
  const saved = new Set(pr.saved || []);
  const inp = (k, v, label) => `<label class="field"><span>${esc(label)} (đ)</span><input data-sb-price="${esc(k)}" data-money type="number" min="0" max="1000000000000" step="1"
    value="${saved.has(k) ? esc(v) : ''}" placeholder="${k.startsWith('disk_gb|') && k !== 'disk_gb|' && !saved.has(k) ? 'Theo GB disk mặc định' : v ? `Mặc định ${uiNumber(v)}` : 'Chưa nhập'}"${edit ? '' : ' disabled'}></label>`;
  const sug = b.suggested || {}, unpriced = sbUnpriced(pr);
  const none = (d.bySystem.find(x => x.key === null) || {}).total || 0, top = d.bySystem.find(x => x.key !== null);
  const sbPricedVerdict = () => uiVerdict(none ? 'warn' : 'ok', `Năm tài chính ${d.year} · ${uiNumber(t.vms)} VM`,
    none ? `${sbMoney(none)} mỗi tháng (${uiNumber(t.total ? none * 100 / t.total : 0)}\u00a0%) chưa gán hệ thống nào.`
      : `Mọi chi phí đã gán hệ thống; tốn nhất: ${top ? `${top.label} (${sbMoney(top.total)} mỗi tháng)` : '—'}.`, [], 'Kết luận chi phí',
    none ? '<a class="btn btn-secondary btn-sm" href="#/owners/unowned" data-nav-link="systems-unowned">Gán VM vào hệ thống</a>' : '');
  const verdict = unpriced ? uiVerdict('info', `Chưa có đơn giá · năm tài chính ${d.year} · ${uiNumber(t.vms)} VM`,
    `Chưa có đơn giá năm ${d.year}, nên chưa tính được chi phí hạ tầng.`, [], 'Kết luận chi phí',
    edit ? '<button class="btn btn-primary btn-sm" type="button" data-sb-focus>Nhập đơn giá</button>' : '<p class="muted-sub">Liên hệ quản trị Chi phí để nhập đơn giá nội bộ của năm này.</p>') : sbPricedVerdict();
  const priced = unpriced ? '' : `${uiKpiStrip([{ label: 'Tổng / tháng', value: sbMoney(t.total), sub: `${uiNumber(t.vms)} VM` }, { label: 'CPU + RAM', value: sbMoney(t.cpu + t.ram) },
        { label: 'Disk + backup', value: sbMoney(t.disk + t.backup) }, { label: 'License Windows', value: sbMoney(t.license) }])}`;
  const pricedAfter = unpriced ? '' : `${sbFlowHtml(sbState.flow)}
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Phân bổ</div>
      <div class="panel-toolbar"><label class="field"><span>Gom theo</span><select data-sb-by>${[['system', 'Hệ thống'], ['department', 'Phòng ban'], ['cluster', 'Cluster']]
        .map(([v, l]) => `<option value="${v}"${v === sbState.by ? ' selected' : ''}>${l}</option>`).join('')}</select></label></div></div>
      ${sbGroupTable(d[by[0]], by[1], sbState.by === 'system')}</section>`;
  mount.innerHTML = `${verdict}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Chi phí hạ tầng theo hệ thống</div>
      <p class="panel-sub">Showback: tài nguyên đang cấp × đơn giá nội bộ của năm tài chính, đồng / tháng, chưa VAT — để owner thấy chi phí, không thu tiền.
        VM tắt chỉ tính disk và backup; license Windows tính cho VM đang bật.</p></div>
      <div class="panel-toolbar"><label class="field"><span>Năm tài chính</span><select data-sb-year>${years.map(y => `<option${y === d.year ? ' selected' : ''}>${y}</option>`).join('')}</select></label>
        ${uiMoreMenu([{ attr: 'data-sb-dl="pdf"', label: 'Showback (PDF)' }, { attr: 'data-sb-dl="xlsx"', label: 'Showback (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}</div></div>
      ${priced}</section>
    ${pricedAfter}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Đơn giá nội bộ năm ${esc(d.year)}</div>
      <p class="panel-sub">Đồng / đơn vị / tháng. ${edit ? 'Lưu là thay toàn bộ đơn giá của năm.' : 'Chỉ quản trị Chi phí được nhập đơn giá.'} ${b.monthly > 0 ? `Gợi ý từ chi phí:
        Opex hạ tầng năm ${esc(d.year)} ${sbMoney(b.opexYear)} / 12 + Capex 5 năm ${sbMoney(b.capex5y)} / 60 = ${sbMoney(b.monthly)} / tháng, chia vCPU 50 % · RAM 35 % · disk 15 %
        theo tài nguyên đang cấp → vCPU ${sug.vcpu == null ? '—' : sbMoney(sug.vcpu)}, GB RAM ${sug.ram_gb == null ? '—' : sbMoney(sug.ram_gb)}, GB disk ${sug.disk_gb == null ? '—' : sbMoney(sug.disk_gb)}.` : 'Chưa có Opex hạ tầng để gợi ý đơn giá.'}</p>
      <form id="sbPriceForm" novalidate><div class="form-grid-aligned">${SB_PRICE_ITEMS.map(([k, l]) => inp(k, pr[k], l)).join('')}
        ${inp('disk_gb|', pr.disk_gb[''], 'GB disk (mặc định)')}${d.tiers.map(x => inp(`disk_gb|${x.key}`, pr.disk_gb[x.key], `GB disk · ${x.name}`)).join('')}</div>
      ${edit ? `<div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="submit">Lưu đơn giá</button>
        ${[sug.vcpu, sug.ram_gb, sug.disk_gb].some(v => v != null) ? '<button class="btn btn-secondary btn-sm" type="button" data-sb-suggest>Dùng giá gợi ý</button>' : ''}</div>
      <p class="muted-sub" id="sbPriceStatus" role="status"></p>` : ''}</form></section>`;
  if (unpriced) { sbState.chart?.dispose(); sbState.chart = null; } else sbFlowDraw(mount, sbState.flow, t.total);
  refreshIcons();
}

function sbBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('change', (e) => {
    const y = e.target.closest('[data-sb-year]');
    if (y) { sbState.year = Number(y.value); renderShowbackView(); return; }
    const b = e.target.closest('[data-sb-by]');
    if (b) { sbState.by = b.value; sbRender(mount); }
  });
  mount.addEventListener('submit', (e) => { e.preventDefault(); sbSave(mount, e.target); });
  mount.addEventListener('click', (e) => {
    const dl = e.target.closest('[data-sb-dl]');
    if (dl) ({ pdf: api.showback.reportPdf, xlsx: api.showback.reportXlsx })[dl.dataset.sbDl].download({ query: { year: sbState.year } }, `ICO_Showback_${sbState.year}.${dl.dataset.sbDl}`).catch(err => uiToast(err.message));
    if (e.target.closest('[data-sb-focus]')) uiFocusForm('[data-sb-price]', mount);
    if (e.target.closest('[data-sb-suggest]')) {      // fills the three suggested prices; the user still presses Lưu
      const sug = sbState.data.basis?.suggested || {};
      for (const [k, v] of [['vcpu', sug.vcpu], ['ram_gb', sug.ram_gb], ['disk_gb|', sug.disk_gb]]) {
        const el = mount.querySelector(`[data-sb-price="${k}"]`);
        if (el && v != null) { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }
      }
      uiSetStatus('#sbPriceStatus', 'Đã điền giá gợi ý, bấm Lưu đơn giá để áp dụng.');
    }
  });
}

async function sbSave(mount, form) {
  if (!uiFormValid(form)) return;
  const body = { disk_gb: {} }, inputs = [...form.querySelectorAll('[data-sb-price]')];
  const changed = inputs.filter(el => el.defaultValue !== '' && el.value.trim() !== el.defaultValue);   // only saved prices render a value
  const name = (el) => `“${el.closest('label').querySelector('span').textContent.replace(/ \(đ\)$/, '')}”`;
  const cleared = changed.filter(el => el.value.trim() === ''), edited = changed.filter(el => el.value.trim() !== '');
  const parts = [edited.length ? `Đổi đơn giá đã lưu: ${edited.map(name).join(', ')}.` : '', cleared.length ? `Xoá đơn giá đã lưu (ô để trống): ${cleared.map(name).join(', ')}.` : ''].filter(Boolean);
  if (parts.length && !(await uiConfirm(`Ghi đè đơn giá năm ${sbState.year}? ${parts.join(' ')}`, { okLabel: cleared.length && !edited.length ? 'Xoá giá' : 'Ghi đè' }))) return;
  inputs.forEach(el => {
    const [k, tier] = el.dataset.sbPrice.split('|');
    const v = el.value.trim();
    if (k === 'disk_gb') body.disk_gb[tier || ''] = v; else body[k] = v;
  });
  try {
    sbState.data = await api.showback.savePrices(sbState.year, { body });
    sbRender(mount);
    mount.querySelector('[data-sb-price]')?.focus();
    uiToast(`Đã lưu đơn giá năm ${sbState.year}.`);
  } catch (err) { if (!uiFieldError(form, err)) uiSetStatus('#sbPriceStatus', err.message, 'error'); }
}

/* Hệ thống & Owner → system pane: monthly cost of system `id` from a showback report `d` ('' when it is not in it). */
function sbSystemHtml(d, id) {
  const g = d.bySystem.find(x => x.key === id);
  return g ? `<div class="sp-h" role="heading" aria-level="4">Chi phí hạ tầng (showback, năm ${esc(d.year)})</div>
      <dl class="sp-dl"><div class="sp-dl-item"><dt>Tổng / tháng</dt><dd><b>${sbMoney(g.total)}</b></dd></div>
        <div class="sp-dl-item"><dt>CPU + RAM</dt><dd>${sbMoney(g.cpu + g.ram)}</dd></div><div class="sp-dl-item"><dt>Disk + backup</dt><dd>${sbMoney(g.disk + g.backup)}</dd></div>
        <div class="sp-dl-item"><dt>License</dt><dd>${sbMoney(g.license)}</dd></div></dl>` : '';
}

/* ---------- Hệ thống & Owner → Dọn rác hệ thống (#/owners/reclaim): showback/reclaim.py ---------- */
/* What to do first, per kind of the biggest group. */
const RC_NEXT = { decommission: 'Xác nhận với owner rồi thu hồi VM tắt lâu.', idle: 'Xác nhận với owner rồi thu hồi VM không dùng.',
  rightsize: 'Thống nhất với owner rồi giảm vCPU thừa.', rightsize_ram: 'Thống nhất với owner rồi giảm RAM thừa.', snapshot: 'Xác nhận rồi xoá snapshot cũ trên vCenter.',
  empty_datastore: 'Kiểm replica, content library, ISO rồi mới gỡ datastore.', orphan_vmdk: 'Đối chiếu đường dẫn file trên vCenter trước khi xoá VMDK.',
  orphan_snapshot: 'Đối chiếu đường dẫn file trên vCenter trước khi xoá file delta.', unregistered_vm: 'Hỏi chủ cũ trước khi xoá thư mục VM chưa đăng ký.',
  idle_license: 'Rà soát license chưa dùng trước kỳ gia hạn.' };
/* Groups in the order to work through them: most money first, without prices the most items. The verdict and the table share it. */
function rcKindOrder(d, noPrice) {
  const size = (k) => (noPrice ? k.count : k.saving || 0);
  return Object.entries(d.byKind).filter(([, k]) => k.count).sort((a, b) => size(b[1]) - size(a[1]) || b[1].count - a[1].count);
}
function rcVerdict(d, noPrice) {
  const priceLink = '<a href="#/owners/showback" data-nav-link="systems-showback">Nhập đơn giá ở Chi phí theo hệ thống</a> (quyền Chi phí admin)';
  if (!d.total.count) return uiVerdict('ok', `Đơn giá năm ${d.year}`, 'Không có đề xuất dọn rác.', [], 'Kết luận dọn rác', d.pricesMissing ? priceLink : '');
  const [top, g] = rcKindOrder(d, noPrice)[0];
  const money = noPrice ? `chưa có đơn giá showback năm ${d.year} nên chưa tính được tiền` : `tiết kiệm được ${sbMoney(d.total.saving)} mỗi tháng`;
  return uiVerdict('warn', `Đơn giá năm ${d.year}`, `${fmtInt(d.total.count)} đề xuất dọn rác, ${money}.`,
    [`Nhóm lớn nhất: ${g.label} (${fmtInt(g.count)} đề xuất${noPrice || !g.saving ? '' : `, ${sbMoney(g.saving)} mỗi tháng`}).`, `Làm trước: ${RC_NEXT[top] || 'xác nhận với owner.'}`],
    'Kết luận dọn rác', d.pricesMissing ? priceLink : '');
}
const rcState = { kind: '', scanning: false, scanMsg: '', scanKind: '' };
function rcPaintScan() {
  const b = $('#rcScanNow');
  if (!b) return;
  b.disabled = rcState.scanning;
  uiSetStatus($('#rcScanMsg'), rcState.scanMsg, rcState.scanKind);
}
/* "Quét ngay": one datastore per vCenter in the background; the state lives here because the page redraws meanwhile. */
async function rcScanNow() {
  const show = (scanning, scanMsg, scanKind = '') => { Object.assign(rcState, { scanning, scanMsg, scanKind }); rcPaintScan(); };
  show(true, 'Đang quét một datastore mỗi vCenter, có thể mất vài phút. Có thể rời trang.');
  try {
    const run = await api.showback.scanDatastores();
    const { run: r } = await uiFollowRun(() => api.showback.scanRun(run.runId), run.deadlineSeconds,
      'Lượt quét chưa báo xong sau thời gian chờ. Tải lại trang sau ít phút để xem kết quả.');
    const n = r.counters || {};
    if (r.status === 'skipped') { show(false, 'Đang có lượt quét khác chạy. Chờ vài phút rồi bấm lại.'); return; }
    if (r.status !== 'ok') show(false, 'Lượt quét bị lỗi. Xem log của ICO.', 'error');
    else if (n.errors) show(false, `Đã quét ${fmtInt(n.scanned)} datastore, ${fmtInt(n.errors)} vCenter lỗi. Lý do ở cột Ghi chú.`, 'error');
    else if (n.scanned) show(false, `Đã quét ${fmtInt(n.scanned)} datastore, thấy ${fmtInt(n.findings)} nhóm file nghi mồ côi (hiện ở danh sách sau 2 lượt quét).`, 'ok');
    else show(false, 'Chưa có datastore nào đến hạn quét. Lý do (nếu có) ở cột Ghi chú.');
  } catch (err) { show(false, err.message, 'error'); return; }
  if ($('#rcScanNow')) await renderReclaimView();
}
// Đã dọn: the last 12 months, two figures never added together (confirmed / could not be checked)
function rcCleanedHtml(c) {
  const line = (t) => `${fmtInt(t.count)} việc, đã xác nhận <strong>${sbMoney(t.saving)}</strong> mỗi tháng${t.savingUnsure ? `, chưa kiểm được ${sbMoney(t.savingUnsure)}` : ''}${t.unsureCount ? `, ${fmtInt(t.unsureCount)} VM rời danh sách chưa có gì xác nhận` : ''}${t.fileGb ? `, file mồ côi ${fmtNum(t.fileGb, 1)} GB` : ''}${t.reverted ? `, ${fmtInt(t.reverted)} việc đã quay lại` : ''}`;
  const rows = c.items.slice(0, 200).map(r => {
    const back = r.state === 'reverted';
    return `<tr><td>${uiTag(r.kindLabel)}<span class="muted-sub">${uiDateTime(r.doneAt)}</span></td>
      <td${r.object === 'file' ? ' class="wrap"' : ''}><span${r.object === 'file' ? ' class="mono rc-path"' : ''}>${esc(r.name)}</span><span class="muted-sub mono">${esc(r.object ? r.vcenterKey : r.ip || '—')}</span></td>
      <td>${r.system ? uiSystemLink(r.systemId, r.system) : `<span class="muted-sub">${r.object ? 'hạ tầng' : 'chưa gán hệ thống'}</span>`}</td>
      <td class="wrap">${esc(r.status)}<span class="muted-sub">${esc(r.evidence || '')}${r.doneBy ? ` · ${esc(r.doneBy)}` : ''}</span>${r.effect ? `${r.effect.level === 'bad' ? uiLevelPill('bad') : ''}<span class="muted-sub">${esc(r.effect.text)}</span>` : ''}</td>
      <td class="num">${r.object ? `${fmtNum(r.sizeGb || 0, 1)} GB` : back ? '—' : sbMoney(r.saving)}</td><td class="num">${r.savingUnsure && !back ? sbMoney(r.savingUnsure) : '—'}</td></tr>`;
  }).join('');
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đã dọn</div>
      <p class="panel-sub">Tháng này: ${line(c.month)}.<br>12 tháng: ${line(c.year)}.</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Đã dọn trong 12 tháng"><table class="data-table">
        <thead><tr><th>Việc</th><th>Đối tượng</th><th>Hệ thống</th><th>Kết luận</th><th class="num">Đã xác nhận / tháng</th><th class="num">Chưa kiểm được</th></tr></thead>
        <tbody>${rows || uiEmptyRow(6, 'Chưa ghi nhận việc dọn nào. ICO so đề xuất với hạ tầng mỗi ngày và kết luận sau 3 ngày.')}</tbody></table></div>
      ${c.items.length > 200 ? uiNote(`Đang hiện 200 / ${fmtInt(c.items.length)} việc mới nhất, tải Excel để xem đủ.`) : ''}
      <p class="muted-sub">Mức tiền mỗi tháng theo đơn giá showback nội bộ, không phải tiền mặt. vCenter ghi giống nhau khi xoá VM và khi chỉ gỡ đăng ký, nên tiền đĩa chỉ được xác nhận khi lượt quét datastore không còn thấy file của VM.</p></section>`;
}
// vCPU cuts that wait (contention/hold.py): the CPU figures of these VMs may be lower than what they need
function rcHeldHtml(held) {
  if (!held.length) return '';
  const rows = held.slice(0, 200).map(r => `<tr><td>${uiEntityLink('vm', r.vm, r.vcenterKey, false)}<span class="muted-sub mono">${esc(r.ip || '—')}</span></td>
      <td>${r.system ? uiSystemLink(r.system.id, `${r.system.code} ${r.system.name}`) : '<span class="muted-sub">chưa gán hệ thống</span>'}</td>
      <td class="num">${fmtInt(r.vcpu)}</td><td class="wrap">${esc(r.reason)}</td></tr>`).join('');
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Chưa xét giảm vCPU</div>
      <p class="panel-sub">${fmtInt(held.length)} VM đang bị giữ lại nên mức CPU đo được có thể thấp hơn nhu cầu thật. Xử lý lý do trước, ICO xét lại sau 7 ngày.</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="VM chưa xét giảm vCPU"><table class="data-table">
        <thead><tr><th>VM</th><th>Hệ thống</th><th class="num">vCPU</th><th>Lý do</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${held.length > 200 ? uiNote(`Đang hiện 200 / ${fmtInt(held.length)} VM, tải Excel để xem đủ.`) : ''}</section>`;
}
async function renderReclaimView() {
  const mount = $('#reclaimMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d;
  try { d = await api.showback.reclaim(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const noPrice = d.pricesMissing && !d.total.saving;      // a year with only backup / Windows prices still has money to show
  const order = rcKindOrder(d, noPrice).map(([k]) => k);
  const helped = d.items.filter(r => r.helps).length;
  const list = rcState.kind === 'helps' ? d.items.filter(r => r.helps) : rcState.kind ? d.items.filter(r => r.kind === rcState.kind) : noPrice ? [...d.items].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind)) : d.items;
  const rcSystem = (r) => (r.system ? `${r.system.code} ${r.system.name}` : r.object ? 'hạ tầng' : 'chưa gán hệ thống');
  const rows = list.slice(0, 1000).map(r => { const ds = r.object === 'datastore'; return `<tr><td class="rc-kind">${uiTag(r.kindLabel)}${r.code ? `<span class="muted-sub mono">${esc(r.code)}</span>` : ''}</td>
      <td data-label="Đối tượng">${ds ? `${uiDsLink(r.vm)}<span class="muted-sub">datastore · ${esc(r.vcenterKey || '')}</span>`
        : r.object ? `<span${r.object === 'file' ? ' class="mono rc-path"' : ''}>${esc(r.vm)}</span><span class="muted-sub">${r.object === 'license' ? 'license vSphere' : esc(r.object)} · ${esc(r.vcenterKey || '')}</span>`
        : `${uiEntityLink('vm', r.vm, r.vcenterKey, false)}<span class="muted-sub mono">${esc(r.ip || '—')}</span>`}</td>
      <td data-label="Hệ thống · owner">${r.system ? `${uiSystemLink(r.system.id, `${r.system.code} ${r.system.name}`)}<span class="muted-sub">${esc(r.system.ownerEmail || 'chưa có owner')}</span>` : `<span class="muted-sub">${rcSystem(r)}</span>`}</td>
      <td class="wrap rc-why" data-label="Lý do">${esc(r.reason || '')}${r.vcpuAfter ? ` → ${esc(r.vcpuAfter)} vCPU` : ''}${r.helps ? `<span class="muted-sub">Giúp giảm nghẽn: ${esc(r.helps)}</span>` : ''}</td>${noPrice ? '' : `<td class="num" data-label="Tiết kiệm / tháng">${r.object ? '—' : sbMoney(r.saving)}</td>`}</tr>`; }).join('');
  const sys = d.bySystem.slice(0, 10).map(g => `<tr><td>${uiSystemLink(g.systemId, g.system)}<span class="muted-sub">${esc(g.owner || '')}</span></td>
      <td class="num">${fmtInt(g.count)}</td>${noPrice ? '' : `<td class="num">${sbMoney(g.saving)}</td>`}</tr>`).join('');
  const infraOnly = d.items.filter(r => r.object).length;
  const fileKinds = Object.values(d.byKind).filter(k => k.object === 'file');
  const files = { count: fileKinds.reduce((n, k) => n + k.count, 0), gb: fileKinds.reduce((n, k) => n + k.sizeGb, 0) };
  const scan = (d.scan || []).map(c => `<tr><td>${esc(c.name || c.key)}</td><td class="num">${fmtInt(c.ok)}</td><td class="num">${fmtInt(c.error)}</td>
      <td class="num">${fmtInt(c.skipped)}</td><td class="num">${fmtInt(c.noPermission)}</td><td class="num">${fmtInt(c.skippedDirs)}</td><td>${uiDateTime(c.lastScanAt)}</td><td class="wrap">${esc(c.note || '')}</td></tr>`).join('');
  const ch = d.cpuHistory || {};
  const waiting = [ch.collecting && `${fmtInt(ch.collecting)} VM từ 4 vCPU đang tích luỹ số đo CPU (cần ${ch.minDays} ngày, đồng bộ mỗi giờ)`,
    ch.missing && `${fmtInt(ch.missing)} VM chưa có số đo CPU`].filter(Boolean);
  const denied = (d.scan || []).filter(c => c.noPermission);
  const calc = 'VM tắt lâu / không dùng: toàn bộ chi phí VM; vCPU thừa: phần vCPU vượt mức đủ dùng, theo CPU đo trong 30 ngày (mỗi lần giảm tối đa một nửa); snapshot cũ hơn 7 ngày: dung lượng × đơn giá disk; datastore không còn VM: chỉ là ứng viên, không gắn tiền — kiểm replica, content library, ISO trước khi gỡ; file mồ côi (VMDK, delta snapshot, thư mục VM chưa đăng ký): ICO chỉ liệt kê, không xoá; cỡ là tối đa với đĩa thin; chỉ hiện sau 2 lượt quét liên tiếp.';
  const filtered = uiNoMatchRow(noPrice ? 4 : 5, d.items.length, 'data-rc-clear', 'đề xuất', 'Không có đề xuất.');
  const scanOpen = denied.length > 0 || (d.scan || []).some(c => c.error);
  mount.innerHTML = `${rcVerdict(d, noPrice)}
    ${uiKpiStrip([noPrice ? { label: 'Đề xuất', value: fmtInt(d.total.count), sub: 'chưa có đơn giá để tính tiền' }
      : { label: 'Tiết kiệm được / tháng', value: sbMoney(d.total.saving), sub: `${fmtInt(d.total.count)} đề xuất · đơn giá năm ${d.year}` },
      ...Object.values(d.byKind).filter(k => k.object !== 'file' && k.count).map(k => k.object ? { label: k.label, value: fmtInt(k.count), sub: 'ứng viên · không gắn tiền' }
        : noPrice ? { label: k.label, value: fmtInt(k.count), sub: 'đề xuất' } : { label: k.label, value: sbMoney(k.saving), sub: `${fmtInt(k.count)} đề xuất` }),
      ...(files.count ? [{ label: 'File mồ côi', value: fmtInt(files.count), sub: `ứng viên · tối đa ${fmtNum(files.gb, 1)} GB · không gắn tiền` }] : [])])}
    ${Array.isArray(d.scan) && !d.scan.length ? uiNote('Chưa bật quét file datastore — bật ở Cài đặt → Nguồn dữ liệu, cần quyền Datastore.Browse.') : ''}
    ${waiting.length ? uiNote(`${waiting.join('; ')}. Chưa xét giảm vCPU cho các VM này.`) : ''}
    ${denied.length ? uiNote(`Chưa quét được datastore ở ${denied.map(x => x.name || x.key).join(', ')}: thiếu quyền. Chi tiết ở bảng Quét datastore bên dưới.`, 'warn') : ''}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đề xuất dọn rác${uiInfo(calc, 'Cách tính đề xuất')}</div></div>
      <div class="panel-toolbar"><select id="rcKind" aria-label="Loại đề xuất"><option value="">Mọi loại</option>${helped || rcState.kind === 'helps' ? `<option value="helps"${rcState.kind === 'helps' ? ' selected' : ''}>Giúp giảm nghẽn (${fmtInt(helped)})</option>` : ''}${Object.entries(d.byKind).map(([k, v]) => `<option value="${k}"${k === rcState.kind ? ' selected' : ''}>${esc(v.label)}</option>`).join('')}</select>
        ${uiMoreMenu([{ attr: 'data-rc-dl', label: 'Toàn bộ đề xuất (Excel)' }, list.length && { attr: 'data-rc-xlsx', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}</div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Đề xuất dọn rác"><table class="data-table table-stack rc-table">
        <thead><tr><th>Đề xuất</th><th>Đối tượng</th><th>Hệ thống · owner</th><th>Lý do</th>${noPrice ? '' : '<th class="num">Tiết kiệm / tháng</th>'}</tr></thead>
        <tbody>${rows || filtered}</tbody></table></div>
      ${list.length > 1000 ? uiNote(`Đang hiện 1.000 / ${fmtInt(list.length)} dòng lớn nhất — tải Excel để xem đủ.`) : ''}</section>
    ${rcHeldHtml(d.held)}
    ${rcCleanedHtml(d.cleaned)}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Theo hệ thống</div>
      <p class="panel-sub">Gửi owner xác nhận ở kỳ rà soát; VM chưa gán hệ thống cần gán owner trước.${infraOnly ? ` ${fmtInt(infraOnly)} đề xuất về datastore, file hoặc license không thuộc hệ thống nào nên không nằm ở bảng này.` : ''}</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Tiết kiệm theo hệ thống"><table class="data-table">
        <thead><tr><th>Hệ thống</th><th class="num">Đề xuất</th>${noPrice ? '' : '<th class="num">Tiết kiệm / tháng</th>'}</tr></thead>
        <tbody>${sys || uiEmptyRow(noPrice ? 2 : 3, 'Không có đề xuất thu hồi.')}</tbody></table></div></section>
    ${scan ? `<details class="panel"${scanOpen || rcState.scanning || rcState.scanMsg ? ' open' : ''}><summary class="panel-title">Quét datastore</summary><div class="panel-head"><div>
      <p class="panel-sub">Mỗi vòng quét một datastore mỗi vCenter; file chỉ hiện sau 2 lượt quét liên tiếp. Thư mục bỏ qua: có đĩa nhưng có dấu hiệu máy khác đang dùng (file mới, swap, khoá).</p>
      <p class="muted-sub" id="rcScanMsg" role="status"></p></div>
      ${uiIsAdmin() ? `<div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" id="rcScanNow"><i data-lucide="scan-search"></i>Quét ngay</button></div>` : ''}</div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Quét datastore"><table class="data-table">
        <thead><tr><th>vCenter</th><th class="num">Đã quét</th><th class="num">Lỗi</th><th class="num">Bỏ qua</th><th class="num">Thiếu quyền</th><th class="num">Thư mục bỏ qua</th><th>Lần quét gần nhất</th><th>Ghi chú</th></tr></thead>
        <tbody>${scan}</tbody></table></div></details>` : ''}`;
  mount.querySelectorAll('.rc-table, [aria-label="Đã dọn trong 12 tháng"] table').forEach(t => uiPhoneRows(t));
  if ($('#rcScanNow')) $('#rcScanNow').onclick = rcScanNow;
  if (mount.querySelector('[data-rc-clear]')) mount.querySelector('[data-rc-clear]').onclick = () => { rcState.kind = ''; renderReclaimView(); };
  rcPaintScan();
  if (!rcState.scanning) rcState.scanMsg = '';      // a result is shown once, not again hours later
  $('#rcKind').onchange = (e) => { rcState.kind = e.target.value; renderReclaimView(); };
  mount.querySelector('[data-rc-dl]').onclick = () => api.showback.reclaimXlsx.download(undefined, 'ICO_Don_rac_he_thong.xlsx');
  const xl = mount.querySelector('[data-rc-xlsx]');
  if (xl) xl.onclick = () => uiExportList({ btn: xl, filename: 'ICO_De_xuat_don_rac', title: 'Đề xuất dọn rác',
    cols: [{ key: 'kind', label: 'Đề xuất' }, { key: 'vm', label: 'Đối tượng' }, { key: 'ip', label: 'IP' }, { key: 'system', label: 'Hệ thống' }, { key: 'owner', label: 'Owner' },
      { key: 'reason', label: 'Lý do' }, { key: 'saving', label: 'Tiết kiệm / tháng (đ)', fmt: 'int' }, { key: 'helps', label: 'Giúp giảm nghẽn' }],
    rows: list.map(r => ({ kind: r.kindLabel, vm: r.vm, ip: r.ip || '', system: rcSystem(r),
      owner: r.system ? r.system.ownerEmail || 'chưa có owner' : '', reason: `${r.reason || ''}${r.vcpuAfter ? ` → ${r.vcpuAfter} vCPU` : ''}`, saving: r.saving, helps: r.helps || '' })),
    notes: [['Loại đề xuất', rcState.kind === 'helps' ? 'Giúp giảm nghẽn' : rcState.kind && d.byKind[rcState.kind]?.label]] });
  refreshIcons();
}
