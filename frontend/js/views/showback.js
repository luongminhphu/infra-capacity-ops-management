/* =========================================================
   Hệ thống & Owner → Chi phí (showback, ICO v2 G9e): monthly cost of the infrastructure each system / department uses, at the
   internal unit prices of the fiscal year. Data: showback (showback/service.report — same as the PDF / Excel, system dialog
   and Owner portal). Prices: Chi phí admin (server-checked).
   ========================================================= */
const sbState = { year: 0, data: null, by: 'system', flow: null, chart: null };
const sbMoney = (v) => uiMoney(v);
const SB_PARTS = [['cpu', 'CPU'], ['ram', 'RAM'], ['disk', 'Disk'], ['backup', 'Backup'], ['license', 'License']];
const SB_TOP = 15;
const SB_NAMED = 8;      // the largest systems keep their name whatever their share
const SB_MIN_SHARE = 0.03;      // after them, a system under 3 % of the month is one thin line: merged into "Khác"
const SB_UNASSIGNED = 'Chưa gán hệ thống';
const SB_NO_DEPT = 'Chưa có phòng ban';
/* No unit price above 0 for the year: every amount would read 0 đ — shown as a state, not as "free infrastructure". */
const sbUnpriced = (pr) => ![pr.vcpu, pr.ram_gb, pr.backup_gb, pr.win_vm, ...Object.values(pr.disk_gb || {})].some(v => Number(v) > 0);
const SB_PART_NAMES = { cpu: 'vCPU', ram: 'RAM', disk: 'disk', backup: 'backup', license: 'license Windows' };
const SB_NO_PRICE = 'Chưa có đơn giá';
const sbLeftOut = (miss) => (miss.length ? `chưa gồm ${miss.map(p => SB_PART_NAMES[p]).join(', ')}` : '');
/* One money cell of `parts` (keys of a showback group): no price at all → said; part of it → the sum and what is left out. */
function sbPartMoney(g, parts, missing = sbState.data.missing || []) {
  const miss = missing.filter(p => parts.includes(p));
  if (miss.length === parts.length) return `<span class="muted-sub">${SB_NO_PRICE}</span>`;
  return sbMoney(parts.reduce((n, p) => n + g[p], 0)) + (miss.length ? `<span class="muted-sub">${sbLeftOut(miss)}</span>` : '');
}
const sbGap = () => sbLeftOut(sbState.data.missing || []);
const SB_PRICE_ITEMS = [['vcpu', 'vCPU'], ['ram_gb', 'GB RAM'], ['backup_gb', 'GB backup (dung lượng gốc)'], ['win_vm', 'VM Windows (license)']];

async function renderShowbackView() {
  const mount = $('#showbackMount');
  if (!mount) return;
  sbBind(mount);
  const q = uiHashParams();
  if (q.has('year')) sbState.year = Number(q.get('year')) || 0;
  if (q.has('by')) sbState.by = ['system', 'department', 'cluster'].includes(q.get('by')) ? q.get('by') : 'system';
  mount.innerHTML = uiLoading();
  try {
    sbState.data = await api.showback.report({ query: { year: sbState.year || undefined } });
    sbState.year = sbState.data.year;
    sbRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

function sbGroupTable(rows, first, bySystem = false) {
  const cell = (label, v) => `<td class="num" data-label="${label}">${v}</td>`;
  const sorted = applySort(rows, 'sbGroup', (g, k) => ({ name: String(g.label).toLowerCase(), vms: g.vms, vcpu: g.vcpu, ram: g.ramGB, disk: g.diskGB,
    cr: g.cpu + g.ram, db: g.disk + g.backup, lic: g.license, total: g.total })[k]);
  const body = sorted.map(g => `<tr><td><b>${bySystem && g.key !== null ? uiSystemLink(g.key, g.label) : esc(g.label)}</b></td>${cell('VM', uiNumber(g.vms))}${cell('vCPU', uiNumber(g.vcpu))}
      ${cell('RAM (GB)', uiNumber(g.ramGB))}${cell('Disk (GB)', uiNumber(g.diskGB))}${cell('CPU + RAM', sbPartMoney(g, ['cpu', 'ram']))}
      ${cell('Disk + backup', sbPartMoney(g, ['disk', 'backup']))}${cell('License', sbPartMoney(g, ['license']))}${cell('Tổng / tháng', `<b>${sbMoney(g.total)}</b>${sbGap() ? `<span class="muted-sub" title="${esc(sbGap())}">thiếu đơn giá</span>` : ''}`)}</tr>`).join('');
  const th = (k, t, num = ' class="num"') => `<th data-key="${k}"${num}>${t}</th>`;
  return `<div class="table-scroll"><table class="data-table table-stack" id="sbGroup"><thead><tr>${th('name', esc(first), '')}${th('vms', 'VM')}${th('vcpu', 'vCPU')}
      ${th('ram', 'RAM (GB)')}${th('disk', 'Disk (GB)')}${th('cr', 'CPU + RAM')}${th('db', 'Disk + backup')}${th('lic', 'License')}${th('total', 'Tổng / tháng')}</tr></thead><tbody>${body || uiEmptyRow(9, 'Chưa có VM.')}</tbody></table></div>`;
}

/* Flow part → system → department from the VM costs of the report (sums only, no new pricing). Systems beyond the top SB_TOP, or
   after the first SB_NAMED and under SB_MIN_SHARE, are one "Khác" node (not when there is only one such system). Returns {nodes: {id: label}, links: [[from, to, v]], rows: [[part, system, dept, v]]}. */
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
  let big = real.slice(0, SB_TOP).filter(([, g], i) => i < SB_NAMED || g.total >= floor);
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
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Thành phần</th><th>Hệ thống</th>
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
      data: ids.map(id => ({ name: id, cursor: id[0] === 's' && /^s:\d+$/.test(id) ? 'pointer' : 'default', itemStyle: { color: col(id) === 0 ? chartSeriesColor(ids.filter(i => col(i) === 0).indexOf(id), p) : p.faint } })),      // colour = cost component only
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
      : `Mọi chi phí đã gán hệ thống; tốn nhất: ${top ? `${top.label} (${sbMoney(top.total)} mỗi tháng)` : '—'}.`,
    sbGap() ? [`Số tiền ${sbGap()}: chưa có đơn giá.`] : [], 'Kết luận chi phí',
    none ? '<a class="btn btn-secondary btn-sm" href="#/owners/unowned" data-nav-link="systems-unowned">Gán VM vào hệ thống</a>' : '');
  const verdict = unpriced ? uiVerdict('info', `Chưa có đơn giá · năm tài chính ${d.year} · ${uiNumber(t.vms)} VM`,
    `Chưa có đơn giá năm ${d.year}, nên chưa tính được chi phí hạ tầng.`, [], 'Kết luận chi phí',
    edit ? '<button class="btn btn-primary btn-sm" type="button" data-sb-focus>Nhập đơn giá</button>' : '<p class="muted-sub">Liên hệ quản trị Chi phí để nhập đơn giá nội bộ của năm này.</p>') : sbPricedVerdict();
  const kpi = (label, parts) => ({ label, valueHtml: sbPartMoney(t, parts) });
  const priced = unpriced ? '' : `${uiKpiStrip([{ label: 'Tổng / tháng', value: sbMoney(t.total), sub: [`${uiNumber(t.vms)} VM`, sbGap()].filter(Boolean).join(' · ') },
        kpi('CPU + RAM', ['cpu', 'ram']), kpi('Disk + backup', ['disk', 'backup']), kpi('License Windows', ['license'])])}`;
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
      <p class="panel-sub">Đồng / đơn vị / tháng. ${edit ? 'Lưu là thay toàn bộ đơn giá của năm.' : 'Chỉ quản trị Chi phí được nhập đơn giá.'} ${b.monthly > 0 || !d.basis ? '' : 'Chưa có Opex hạ tầng để gợi ý đơn giá.'}</p>
      ${b.monthly > 0 ? `<details class="chart-table"><summary>Giá gợi ý tính thế nào</summary><dl class="sp-dl">
        <div class="sp-dl-item"><dt>Opex hạ tầng năm ${esc(d.year)} / 12</dt><dd>${sbMoney(b.opexYear)} / 12</dd></div>
        <div class="sp-dl-item"><dt>Capex 5 năm / 60</dt><dd>${sbMoney(b.capex5y)} / 60</dd></div>
        <div class="sp-dl-item"><dt>Chi phí hạ tầng / tháng</dt><dd><b>${sbMoney(b.monthly)}</b></dd></div>
        <div class="sp-dl-item"><dt>Chia theo tài nguyên đang cấp</dt><dd>vCPU 50\u00a0%, RAM 35\u00a0%, disk 15\u00a0%</dd></div>
        <div class="sp-dl-item"><dt>Giá gợi ý</dt><dd>vCPU ${sug.vcpu == null ? '—' : sbMoney(sug.vcpu)} · GB RAM ${sug.ram_gb == null ? '—' : sbMoney(sug.ram_gb)} · GB disk ${sug.disk_gb == null ? '—' : sbMoney(sug.disk_gb)}</dd></div></dl></details>` : ''}
      <form id="sbPriceForm" data-guard novalidate><div class="form-grid-aligned">${SB_PRICE_ITEMS.map(([k, l]) => inp(k, pr[k], l)).join('')}
        ${inp('disk_gb|', pr.disk_gb[''], 'GB disk (mặc định)')}${d.tiers.map(x => inp(`disk_gb|${x.key}`, pr.disk_gb[x.key], `GB disk · ${x.name}`)).join('')}</div>
      ${edit ? `<div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="submit">Lưu đơn giá</button>
        ${[sug.vcpu, sug.ram_gb, sug.disk_gb].some(v => v != null) ? '<button class="btn btn-secondary btn-sm" type="button" data-sb-suggest>Dùng giá gợi ý</button>' : ''}</div>
      <p class="muted-sub" id="sbPriceStatus" role="status"></p>` : ''}</form></section>`;
  if (unpriced) { sbState.chart?.dispose(); sbState.chart = null; } else sbFlowDraw(mount, sbState.flow, t.total);
  uiSetHashParams({ year: String(d.year), by: sbState.by === 'system' ? '' : sbState.by });
  bindSortableHeaders('sbGroup', 'sbGroup', () => sbRedraw(mount));
  highlightSortHeaders('sbGroup', 'sbGroup');
  refreshIcons();
}

/* A redraw of the page keeps what is typed in the price boxes (sorting, grouping). */
function sbRedraw(mount) {
  const typed = [...mount.querySelectorAll('[data-sb-price]')].filter(el => el.value !== el.defaultValue).map(el => [el.dataset.sbPrice, el.value]);
  sbRender(mount);
  typed.forEach(([k, v]) => { const el = mount.querySelector(`[data-sb-price="${k}"]`); el.value = v; uiPanelTouched(el); });
}

function sbBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('change', async (e) => {
    const y = e.target.closest('[data-sb-year]');
    if (y) {      // typed prices belong to the year on screen
      if (!await uiMayLeave()) { y.value = String(sbState.year); return; }
      uiClearUnsaved(); sbState.year = Number(y.value); uiSetHashParams({ year: y.value }); renderShowbackView(); return;
    }
    const b = e.target.closest('[data-sb-by]');
    if (b) { sbState.by = b.value; sbRedraw(mount); }
  });
  mount.addEventListener('submit', (e) => { e.preventDefault(); sbSave(mount, e.target); });
  mount.addEventListener('click', (e) => {
    const dl = e.target.closest('[data-sb-dl]');
    if (dl) ({ pdf: api.showback.reportPdf, xlsx: api.showback.reportXlsx })[dl.dataset.sbDl].download({ query: { year: sbState.year } }, `ICO_Showback_${sbState.year}.${dl.dataset.sbDl}`).catch(err => uiFail('Chưa tải được báo cáo showback', err));
    if (e.target.closest('[data-sb-focus]')) uiFocusForm('[data-sb-price]', mount);
    if (e.target.closest('[data-sb-suggest]')) {      // fills the three suggested prices; the user still presses Lưu
      const sug = sbState.data.basis?.suggested || {};
      for (const [k, v] of [['vcpu', sug.vcpu], ['ram_gb', sug.ram_gb], ['disk_gb|', sug.disk_gb]]) {
        const el = mount.querySelector(`[data-sb-price="${k}"]`);
        if (el && v != null) { el.value = v; uiPanelTouched(el); el.dispatchEvent(new Event('input', { bubbles: true })); }
      }
      uiSetStatus('#sbPriceStatus', 'Đã điền giá gợi ý, bấm Lưu đơn giá để áp dụng.');
    }
  });
}

async function sbSave(mount, form) {
  uiSetStatus('#sbPriceStatus', '');      // an older refusal does not speak for this attempt
  if (!uiFormValid(form)) return;
  const body = { disk_gb: {} }, inputs = [...form.querySelectorAll('[data-sb-price]')];
  const changed = inputs.filter(el => el.defaultValue !== '' && el.value.trim() !== el.defaultValue);   // only saved prices render a value
  const name = (el) => `“${el.closest('label').querySelector('span').textContent.replace(/ \(đ\)$/, '')}”`;
  const cleared = changed.filter(el => el.value.trim() === ''), edited = changed.filter(el => el.value.trim() !== '');
  if (!cleared.length && !inputs.some(el => el.value.trim() !== el.defaultValue)) {      // nothing typed: saving would claim a change that is not one
    uiSetStatus('#sbPriceStatus', inputs.some(el => el.value.trim()) ? 'Đơn giá không đổi, chưa có gì để lưu.' : 'Chưa nhập đơn giá nào để lưu.', 'error');
    inputs.find(el => !el.disabled)?.focus();
    return;
  }
  const parts = [edited.length ? `Đổi đơn giá đã lưu: ${edited.map(name).join(', ')}.` : '', cleared.length ? `Xoá đơn giá đã lưu (ô để trống): ${cleared.map(name).join(', ')}.` : ''].filter(Boolean);
  if (parts.length && !(await uiConfirm(`Ghi đè đơn giá năm ${sbState.year}? ${parts.join(' ')}`, { okLabel: cleared.length && !edited.length ? 'Xoá giá' : 'Ghi đè' }))) return;
  inputs.forEach(el => {
    const [k, tier] = el.dataset.sbPrice.split('|');
    const v = el.value.trim();
    if (k === 'disk_gb') body.disk_gb[tier || ''] = v; else body[k] = v;
  });
  const year = sbState.year, before = { disk_gb: {} };      // the saved prices as the boxes rendered them: saving these again is the undo
  inputs.forEach(el => { const [k, tier] = el.dataset.sbPrice.split('|'); if (k === 'disk_gb') before.disk_gb[tier || ''] = el.defaultValue; else before[k] = el.defaultValue; });
  const shown = new Set(inputs.map(el => el.dataset.sbPrice)), exact = (sbState.data.prices.saved || []).every(k => shown.has(k));      // a saved price with no box could not be put back
  const toVerdict = () => { const v = mount.querySelector('.verdict'); if (!v) return; v.tabIndex = -1; v.scrollIntoView({ block: 'start' }); v.focus({ preventScroll: true }); };
  try {
    sbState.data = await api.showback.savePrices(year, { body });
    uiPanelSaved(form);
    sbRender(mount);
    toVerdict();
    uiToast(`Đã lưu đơn giá năm ${year}.`, { undo: exact && (async () => {
      sbState.data = await api.showback.savePrices(year, { body: before });
      sbRender(mount);
      toVerdict();
    }) });
  } catch (err) { if (!uiFieldError(form, err)) uiSetStatus('#sbPriceStatus', err.message, 'error'); }
}

/* Hệ thống & Owner → system pane: monthly cost of system `id` from a showback report `d` ('' when it is not in it). */
function sbSystemHtml(d, id) {
  const g = d.bySystem.find(x => x.key === id);
  if (!g) return '';
  const miss = d.missing || [], part = (parts) => sbPartMoney(g, parts, miss);
  const gap = miss.length ? ` <span class="muted-sub">${sbLeftOut(miss)}</span>` : '';
  return `<div class="sp-h" role="heading" aria-level="4">Chi phí hạ tầng (showback, năm ${esc(d.year)})</div>
      <dl class="sp-dl"><div class="sp-dl-item"><dt>Tổng / tháng</dt><dd><b>${sbMoney(g.total)}</b>${gap}</dd></div>
        <div class="sp-dl-item"><dt>CPU + RAM</dt><dd>${part(['cpu', 'ram'])}</dd></div><div class="sp-dl-item"><dt>Disk + backup</dt><dd>${part(['disk', 'backup'])}</dd></div>
        <div class="sp-dl-item"><dt>License</dt><dd>${part(['license'])}</dd></div></dl>`;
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
  const held = d.unpricedCuts ? [`${fmtInt(d.unpricedCuts)} đề xuất giảm vCPU / RAM chưa hiện trong danh sách vì chưa có đơn giá.`] : [];
  if (!d.total.count) return uiVerdict(held.length ? 'info' : 'ok', `Đơn giá năm ${d.year}`, held.length ? 'Chưa có đề xuất nào tính được tiền.' : 'Không có đề xuất dọn rác.', held, 'Kết luận dọn rác', d.pricesMissing || held.length ? priceLink : '');
  const [top, g] = rcKindOrder(d, noPrice)[0];
  const money = noPrice ? `chưa tính được tiền vì chưa có đơn giá ${d.year}` : `tiết kiệm được ${sbMoney(d.total.saving)} mỗi tháng`;
  const next = (RC_NEXT[top] || 'Xác nhận với owner.').replace(/\.$/, '');
  return uiVerdict('warn', `Đơn giá năm ${d.year}`, `${fmtInt(d.total.count)} đề xuất dọn rác, ${money}. Làm trước: ${next.charAt(0).toLowerCase()}${next.slice(1)} (${fmtInt(g.count)} đề xuất${noPrice || !g.saving ? '' : `, ${sbMoney(g.saving)} mỗi tháng`}).`,
    held, 'Kết luận dọn rác', d.pricesMissing || held.length ? priceLink : '');
}
const rcState = { kind: '', q: '', data: null, sel: new Set(), scanning: false, scanMsg: '', scanKind: '' };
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
  } catch (err) { show(false, `Chưa quét được datastore: ${err.message}`, 'error'); return; }
  if ($('#rcScanNow')) await renderReclaimView();
}
// Đã dọn: the last 12 months, two figures never added together (confirmed / could not be checked)
function rcCleanedHtml(c) {
  const line = (t) => `${fmtInt(t.count)} việc, đã xác nhận <strong>${sbMoney(t.saving)}</strong> mỗi tháng${t.savingUnsure ? `, chưa kiểm được ${sbMoney(t.savingUnsure)}` : ''}${t.unsureCount ? `, ${fmtInt(t.unsureCount)} VM rời danh sách chưa có gì xác nhận` : ''}${t.fileGb ? `, file mồ côi ${fmtNum(t.fileGb, 1)} GB` : ''}${t.reverted ? `, ${fmtInt(t.reverted)} việc đã quay lại` : ''}`;
  const rows = c.items.slice(0, 200).map(r => {
    const back = r.state === 'reverted';
    return `<tr><td>${uiTag(r.kindLabel)}<span class="muted-sub">${uiDateTime(r.doneAt)}</span></td>
      <td data-label="Đối tượng"${r.object === 'file' ? ' class="wrap"' : ''}><span${r.object === 'file' ? ' class="mono rc-path"' : ''}>${esc(r.name)}</span><span class="muted-sub mono">${esc(r.object ? r.vcenterKey : r.ip || '—')}</span></td>
      <td data-label="Hệ thống">${r.system ? uiSystemLink(r.systemId, r.system) : `<span class="muted-sub">${r.object ? 'hạ tầng' : 'chưa gán hệ thống'}</span>`}</td>
      <td class="wrap" data-label="Kết luận">${esc(r.status)}<span class="muted-sub">${esc(r.evidence || '')}${r.doneBy ? ` · ${esc(r.doneBy)}` : ''}</span>${r.effect ? `${r.effect.level === 'bad' ? uiLevelPill('bad') : ''}<span class="muted-sub">${esc(r.effect.text)}</span>` : ''}</td>
      <td class="num" data-label="Đã xác nhận / tháng">${r.object ? `${fmtNum(r.sizeGb || 0, 1)} GB` : back ? '—' : sbMoney(r.saving)}</td><td class="num" data-label="Chưa kiểm được">${r.savingUnsure && !back ? sbMoney(r.savingUnsure) : '—'}</td></tr>`;
  }).join('');
  return `<details class="panel" data-rc-fold="cleaned"><summary class="panel-title">Đã dọn (${fmtInt(c.items.length)})</summary><div class="panel-head"><div>
      <p class="panel-sub">Tháng này: ${line(c.month)}.<br>12 tháng: ${line(c.year)}.</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Đã dọn trong 12 tháng"><table class="data-table table-stack" data-ui-sort>
        <thead><tr><th>Việc</th><th>Đối tượng</th><th>Hệ thống</th><th>Kết luận</th><th class="num">Đã xác nhận / tháng</th><th class="num">Chưa kiểm được</th></tr></thead>
        <tbody>${rows || uiEmptyRow(6, 'Chưa ghi nhận việc dọn nào. ICO so đề xuất với hạ tầng mỗi ngày và kết luận sau 3 ngày.')}</tbody></table></div>
      ${c.items.length > 200 ? uiNote(`Đang hiện 200 / ${fmtInt(c.items.length)} việc mới nhất, tải Excel để xem đủ.`) : ''}
      <p class="muted-sub">Mức tiền mỗi tháng theo đơn giá showback nội bộ, không phải tiền mặt. vCenter ghi giống nhau khi xoá VM và khi chỉ gỡ đăng ký, nên tiền đĩa chỉ được xác nhận khi lượt quét datastore không còn thấy file của VM.</p></details>`;
}
// vCPU cuts that wait (contention/hold.py): the CPU figures of these VMs may be lower than what they need
function rcHeldHtml(held) {
  if (!held.length) return '';
  const rows = held.slice(0, 200).map(r => `<tr><td>${uiEntityLink('vm', r.vm, r.vcenterKey, false)}<span class="muted-sub mono">${esc(r.ip || '—')}</span></td>
      <td data-label="Hệ thống">${r.system ? uiSystemLink(r.system.id, `${r.system.code} ${r.system.name}`) : '<span class="muted-sub">chưa gán hệ thống</span>'}</td>
      <td class="num" data-label="vCPU">${fmtInt(r.vcpu)}</td><td class="wrap" data-label="Lý do">${esc(r.reason)}</td></tr>`).join('');
  return `<details class="panel" data-rc-fold="held"><summary class="panel-title">Chưa xét giảm vCPU (${fmtInt(held.length)} VM)</summary><div class="panel-head"><div>
      <p class="panel-sub">${fmtInt(held.length)} VM đang bị giữ lại nên mức CPU đo được có thể thấp hơn nhu cầu thật. Xử lý lý do trước, ICO xét lại sau 7 ngày.</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="VM chưa xét giảm vCPU"><table class="data-table table-stack rc-held" data-ui-sort>
        <thead><tr><th>VM</th><th>Hệ thống</th><th class="num">vCPU</th><th>Lý do</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${held.length > 200 ? uiNote(`Đang hiện 200 / ${fmtInt(held.length)} VM, tải Excel để xem đủ.`) : ''}</details>`;
}
const hsHref = (r) => `#/simulate?${new URLSearchParams({ vc: r.vcenterKey, cluster: r.cluster })}`;
/* What the number stands on, also under the simulation of the same clean-up (whatif.js). */
const hsBasis = (r) => `Tối đa, sau khi làm hết ${fmtInt(r.removeVms.length + r.resizeVms.length)} đề xuất trên VM đang bật${r.today ? `; không cần dọn đã bớt được ${fmtInt(r.today)}` : ''}. Bỏ host khác thì số có thể nhỏ hơn.${
  r.licenceCores ? ` License VMware giảm ${fmtInt(r.licenceCores)} core, chỉ ở kỳ gia hạn.` : ''}`;
/* Hosts the clean-up would free (showback/host_saving.report); null = the owner filter is on. */
function rcHostsHtml(h) {
  if (!h || !(h.rows.length + h.unsure.length)) return '';
  const rows = h.rows.map(r => `<tr><td>${esc(r.cluster)}<span class="muted-sub">${esc(r.vcenterKey)}</span></td><td class="num" data-label="Bớt được">${fmtInt(r.after)} / ${fmtInt(r.hosts)} host</td>
      <td class="wrap" data-label="Host bỏ"><div>${esc(r.removeHosts.join(', '))}<span class="muted-sub">${esc(hsBasis(r))}</span></div></td>
      <td class="num" data-label="CPU · RAM sau khi bớt">${fmtPct(r.cpuPct)} · ${fmtPct(r.ramPct)}</td><td>${navItemVisible('whatif') ? `<a href="${esc(hsHref(r))}">Mô phỏng<span class="sr-only"> ${esc(r.cluster)}</span></a>` : ''}</td></tr>`).join('');
  const unsure = h.unsure.length ? `<p class="muted-sub">Chưa kết luận được: ${esc(h.unsure.map(r => `${r.cluster} (${r.vcenterKey}): ${r.why}`).join('; '))}.</p>` : '';
  const total = h.rows.reduce((n, r) => n + r.after - r.today, 0);
  const how = 'Phần host còn lại phải đủ chỗ trong 12 tháng tới theo mức tăng ICO đo được: dùng tối đa 80 % lúc bình thường và 100 % khi mất host lớn nhất, xét cả tài nguyên cấp phát lẫn tải thật cao nhất đọc được trong 30 ngày (VM tắt tạm vẫn tính). Host có VM không chuyển đi được thì giữ lại. Trước khi gỡ host, kiểm lại phần HA admission control đang giữ.';
  return `<details class="panel" data-rc-fold="hosts"><summary class="panel-title">Dọn xong bớt thêm được host (${total ? `tối đa ${fmtInt(total)}` : 'chưa có'})</summary><div class="panel-head"><div>
      <p class="panel-sub">${esc(how)}</p></div></div>
      ${rows ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Host bớt được sau khi dọn"><table class="data-table table-stack" data-ui-sort>
        <thead><tr><th>Cluster</th><th class="num">Bớt được</th><th>Host bỏ</th><th class="num">CPU · RAM sau khi bớt (% ngưỡng)</th><th>Kiểm tra</th></tr></thead><tbody>${rows}</tbody></table></div>` : ''}${unsure}</details>`;
}
async function renderReclaimView() {
  const mount = $('#reclaimMount');
  if (!mount) return;
  const q = uiHashParams();
  if (q.has('kind')) rcState.kind = q.get('kind');
  if (q.has('q')) rcState.q = q.get('q');
  mount.innerHTML = uiLoading();
  try { rcState.data = await api.showback.reclaim(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  rcState.sel.clear();
  rcDraw(mount);
}
const rcSystem = (r) => (r.system ? `${r.system.code} ${r.system.name}` : r.object ? 'hạ tầng' : 'chưa gán hệ thống');
const rcRowName = (r) => `${r.vm} (${r.ip || 'không có IP'})`;
function rcBulkBar() {
  const bar = $('#rcBulk');
  if (!bar) return;
  const n = rcState.sel.size;
  bar.classList.toggle('active', n > 0);
  bar.innerHTML = n ? `<span><b>${fmtInt(n)}</b> VM đã chọn</span><button class="btn btn-primary btn-sm" type="button" data-rc-assign>Gán hệ thống</button>
      <button class="btn btn-ghost btn-sm" type="button" data-rc-desel>Bỏ chọn</button>`
    : '';
}
function rcDraw(mount) {
  const d = rcState.data;
  uiSetHashParams({ kind: rcState.kind, q: rcState.q.trim() });
  const noPrice = d.pricesMissing && !d.total.saving;      // a year with only backup / Windows prices still has money to show
  const order = rcKindOrder(d, noPrice).map(([k]) => k);
  const helped = d.items.filter(r => r.helps).length;
  const byKind = rcState.kind === 'helps' ? d.items.filter(r => r.helps) : rcState.kind ? d.items.filter(r => r.kind === rcState.kind) : noPrice ? [...d.items].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind)) : d.items;
  const find = rcState.q.trim().toLowerCase();
  const list = applySort(byKind.filter(r => !find || [r.vm, r.ip, r.vcenterKey, r.kindLabel, rcSystem(r), r.system && r.system.ownerEmail, r.reason].some(x => String(x || '').toLowerCase().includes(find))),
    'rcItems', (r, k) => ({ kind: r.kindLabel, object: String(r.vm).toLowerCase(), system: rcSystem(r).toLowerCase(), why: r.reason || '', saving: r.saving || 0 })[k]);
  const pickable = uiCanManageOwners() && d.items.some(r => r.ciId);
  const shownIds = list.slice(0, 1000).filter(r => r.ciId).map(r => r.ciId);
  const pick = (r) => (pickable ? `<td class="dc-pick rc-pick">${r.ciId ? `<input type="checkbox" data-rc-sel="${r.ciId}"${rcState.sel.has(r.ciId) ? ' checked' : ''} aria-label="${esc(`Chọn ${r.vm}`)}">` : ''}</td>` : '');
  const rows = list.slice(0, 1000).map(r => { const ds = r.object === 'datastore'; return `<tr>${pick(r)}<td class="rc-kind">${uiTag(r.kindLabel)}${r.code ? `<span class="muted-sub mono">${esc(r.code)}</span>` : ''}</td>
      <td class="rc-obj" data-label="Đối tượng">${ds ? `${uiDsLink(r.vm)}<span class="muted-sub">datastore · ${esc(r.vcenterKey || '')}</span>`
        : r.object ? `<span${r.object === 'file' ? ' class="mono rc-path"' : ''}>${esc(r.vm)}</span><span class="muted-sub">${r.object === 'license' ? 'license vSphere' : esc(r.object)} · ${esc(r.vcenterKey || '')}</span>`
        : `${uiEntityLink('vm', r.vm, r.vcenterKey, false)}<span class="muted-sub mono">${esc(r.ip || '—')}</span>`}</td>
      <td data-label="Hệ thống · owner">${r.system ? `${uiSystemLink(r.system.id, `${r.system.code} ${r.system.name}`)}<span class="muted-sub">${esc(r.system.ownerEmail || 'chưa có owner')}</span>` : `<span class="muted-sub">${rcSystem(r)}</span>`}</td>
      <td class="wrap rc-why" data-label="Lý do">${esc(r.reason || '')}${r.vcpuAfter ? ` → ${esc(r.vcpuAfter)} vCPU` : ''}${r.helps ? `<span class="muted-sub">Giúp giảm nghẽn: ${esc(r.helps)}</span>` : ''}</td>${noPrice ? '' : `<td class="num" data-label="Tiết kiệm / tháng">${r.object ? '—' : sbMoney(r.saving)}</td>`}</tr>`; }).join('');
  const sys = d.bySystem.slice(0, 10).map(g => `<tr><td>${uiSystemLink(g.systemId, g.system)}<span class="muted-sub">${esc(g.owner || '')}</span></td>
      <td class="num" data-label="Đề xuất">${fmtInt(g.count)}</td>${noPrice ? '' : `<td class="num" data-label="Tiết kiệm / tháng">${sbMoney(g.saving)}</td>`}</tr>`).join('');
  const infraOnly = d.items.filter(r => r.object).length;
  const fileKinds = Object.values(d.byKind).filter(k => k.object === 'file');
  const files = { count: fileKinds.reduce((n, k) => n + k.count, 0), gb: fileKinds.reduce((n, k) => n + k.sizeGb, 0) };
  const scan = (d.scan || []).map(c => `<tr><td>${esc(c.name || c.key)}</td><td class="num">${fmtInt(c.ok)}</td><td class="num">${fmtInt(c.error)}</td>
      <td class="num">${fmtInt(c.skipped)}</td><td class="num">${fmtInt(c.noPermission)}</td><td class="num">${fmtInt(c.skippedDirs)}</td><td>${uiDateTime(c.lastScanAt)}</td><td class="wrap">${esc(c.note || '')}</td></tr>`).join('');
  const ch = d.cpuHistory || {};
  const waiting = [ch.collecting && `${fmtInt(ch.collecting)} VM từ 4 vCPU đang tích luỹ số đo CPU (cần ${ch.minDays} ngày, đồng bộ mỗi giờ)`,
    ch.missing && `${fmtInt(ch.missing)} VM chưa có số đo CPU`].filter(Boolean);
  const denied = (d.scan || []).filter(c => c.noPermission);
  const calc = 'VM tắt lâu / không dùng: toàn bộ chi phí VM; vCPU thừa: phần vCPU vượt mức đủ dùng, theo CPU đo trong 30 ngày (mỗi lần giảm tối đa một nửa); snapshot cũ hơn 7 ngày: dung lượng × đơn giá disk; datastore không còn VM: chỉ là ứng viên, không gắn tiền — kiểm replica, content library, ISO trước khi gỡ. Đánh dấu VM để gán hệ thống, owner sẽ nhận đề xuất ở kỳ rà soát; file mồ côi (VMDK, delta snapshot, thư mục VM chưa đăng ký): ICO chỉ liệt kê, không xoá; cỡ là tối đa với đĩa thin; chỉ hiện sau 2 lượt quét liên tiếp.';
  const cols = (noPrice ? 4 : 5) + (pickable ? 1 : 0);
  const filtered = uiNoMatchRow(cols, d.items.length, 'data-rc-clear', 'đề xuất', 'Không có đề xuất.');
  const sth = (k, t, cls = '') => `<th data-key="${k}"${cls}>${t}</th>`;
  const scanOpen = denied.length > 0 || (d.scan || []).some(c => c.error);
  const opened = [...mount.querySelectorAll('details[data-rc-fold][open]')].map(x => x.dataset.rcFold);      // a redraw (filter, sort) keeps what was opened
  const kinds = [['', 'Mọi loại'], ...(helped || rcState.kind === 'helps' ? [['helps', `Giúp giảm nghẽn (${fmtInt(helped)})`]] : []), ...Object.entries(d.byKind).map(([k, v]) => [k, v.label])];
  mount.innerHTML = `${rcVerdict(d, noPrice)}
    ${denied.length ? uiNote(`Chưa quét được datastore ở ${denied.map(x => x.name || x.key).join(', ')}: thiếu quyền. Chi tiết ở bảng Quét datastore bên dưới.`, 'warn') : ''}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đề xuất dọn rác${uiInfo(calc, 'Cách tính đề xuất')}</div></div>
      </div>
      ${uiListBar({ qAttr: 'id="rcQ"', q: rcState.q, placeholder: 'VM, IP, hệ thống, lý do', extra: uiPhoneFold(`${uiSelectField('rcKind', 'Loại đề xuất', kinds.map(([v, t]) => uiOption(v, t, rcState.kind)).join(''))}
        ${uiMoreMenu([{ attr: 'data-rc-dl', label: 'Toàn bộ đề xuất (Excel)' }, list.length && { attr: 'data-rc-xlsx', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}`, { active: rcState.kind ? 1 : 0 }) })}
      ${uiFilterLine([rcState.q.trim() && `“${rcState.q.trim()}”`, rcState.kind && kinds.find(([v]) => v === rcState.kind)?.[1]], 'data-rc-clear')}
      ${pickable ? '<div class="dc-bulk bulk-bar" id="rcBulk" role="status"></div>' : ''}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Đề xuất dọn rác"><table class="data-table table-stack rc-table" id="rcItems">
        <thead><tr>${pickable ? `<th class="dc-pick"><input type="checkbox" data-rc-all aria-label="Chọn mọi VM đang hiện"${shownIds.length && shownIds.every(x => rcState.sel.has(x)) ? ' checked' : ''}></th>` : ''}${sth('kind', 'Đề xuất')}${sth('object', 'Đối tượng')}${sth('system', 'Hệ thống · owner')}${sth('why', 'Lý do')}${noPrice ? '' : sth('saving', 'Tiết kiệm / tháng', ' class="num"')}</tr></thead>
        <tbody>${rows || filtered}</tbody></table></div>
      ${list.length > 1000 ? uiNote(`Đang hiện 1.000 / ${fmtInt(list.length)} dòng lớn nhất. Tải Excel để xem đủ.`) : ''}
      ${Array.isArray(d.scan) && !d.scan.length ? '<p class="muted-sub">Chưa bật quét file datastore: bật ở Cài đặt → Nguồn dữ liệu, cần quyền Datastore.Browse.</p>' : ''}
      ${waiting.length ? `<p class="muted-sub">${esc(waiting.join('; '))}. Chưa xét giảm vCPU cho các VM này.</p>` : ''}</section>
    ${uiKpiStrip([noPrice ? { label: 'Đề xuất', value: fmtInt(d.total.count), sub: 'chưa có đơn giá để tính tiền' }
      : { label: 'Tiết kiệm được / tháng', value: sbMoney(d.total.saving), sub: `${fmtInt(d.total.count)} đề xuất · đơn giá năm ${d.year}` },
      ...Object.values(d.byKind).filter(k => k.object !== 'file' && k.count).map(k => k.object ? { label: k.label, value: fmtInt(k.count), sub: 'ứng viên · không gắn tiền' }
        : noPrice ? { label: k.label, value: fmtInt(k.count), sub: 'đề xuất' } : { label: k.label, value: sbMoney(k.saving), sub: `${fmtInt(k.count)} đề xuất` }),
      ...(files.count ? [{ label: 'File mồ côi', value: fmtInt(files.count), sub: `ứng viên · tối đa ${fmtNum(files.gb, 1)} GB · không gắn tiền` }] : [])])}
    ${rcHostsHtml(d.hostSaving)}
    ${rcHeldHtml(d.held)}
    ${rcCleanedHtml(d.cleaned)}
    <details class="panel" data-rc-fold="systems"><summary class="panel-title">Theo hệ thống (${fmtInt(d.bySystem.length)})</summary><div class="panel-head"><div>
      <p class="panel-sub">Gửi owner xác nhận ở kỳ rà soát; VM chưa gán hệ thống cần gán owner trước.${infraOnly ? ` ${fmtInt(infraOnly)} đề xuất về datastore, file hoặc license không thuộc hệ thống nào nên không nằm ở bảng này.` : ''}</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Tiết kiệm theo hệ thống"><table class="data-table table-stack" data-ui-sort>
        <thead><tr><th>Hệ thống</th><th class="num">Đề xuất</th>${noPrice ? '' : '<th class="num">Tiết kiệm / tháng</th>'}</tr></thead>
        <tbody>${sys || uiEmptyRow(noPrice ? 2 : 3, 'Không có đề xuất thu hồi.')}</tbody></table></div></details>
    ${scan ? `<details class="panel"${scanOpen || rcState.scanning || rcState.scanMsg ? ' open' : ''}><summary class="panel-title">Quét datastore</summary><div class="panel-head"><div>
      <p class="panel-sub">Mỗi vòng quét một datastore mỗi vCenter; file chỉ hiện sau 2 lượt quét liên tiếp. Thư mục bỏ qua: có đĩa nhưng có dấu hiệu máy khác đang dùng (file mới, swap, khoá).</p>
      <p class="muted-sub" id="rcScanMsg" role="status"></p></div>
      ${uiIsAdmin() ? `<div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" id="rcScanNow"><i data-lucide="scan-search"></i>Quét ngay</button></div>` : ''}</div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Quét datastore"><table class="data-table" data-ui-sort>
        <thead><tr><th>vCenter</th><th class="num">Đã quét</th><th class="num">Lỗi</th><th class="num">Bỏ qua</th><th class="num">Thiếu quyền</th><th class="num">Thư mục bỏ qua</th><th>Lần quét gần nhất</th><th>Ghi chú</th></tr></thead>
        <tbody>${scan}</tbody></table></div></details>` : ''}`;
  opened.forEach(k => mount.querySelector(`details[data-rc-fold="${k}"]`)?.setAttribute('open', ''));
  mount.querySelectorAll('.rc-table, .rc-held, [aria-label="Đã dọn trong 12 tháng"] table').forEach(t => uiPhoneRows(t));
  if ($('#rcScanNow')) $('#rcScanNow').onclick = rcScanNow;
  bindSortableHeaders('rcItems', 'rcItems', () => rcDraw(mount));
  highlightSortHeaders('rcItems', 'rcItems');
  rcBulkBar();
  mount.querySelectorAll('[data-rc-clear]').forEach(b => { b.onclick = () => { rcState.kind = ''; rcState.q = ''; rcDraw(mount); }; });
  $('#rcQ').oninput = (e) => { rcState.q = e.target.value; uiSearchRedraw(rcState, e.target, () => rcDraw(mount)); };
  const table = $('#rcItems');
  table.onchange = (e) => {
    const all = e.target.closest('[data-rc-all]'), one = e.target.closest('[data-rc-sel]');
    if (all) table.querySelectorAll('[data-rc-sel]').forEach(c => { c.checked = all.checked; });
    else if (!one) return;
    (all ? [...table.querySelectorAll('[data-rc-sel]')] : [one]).forEach(c => { const id = Number(c.dataset.rcSel); if (c.checked) rcState.sel.add(id); else rcState.sel.delete(id); });
    rcBulkBar();
  };
  const bulk = $('#rcBulk');
  if (bulk) bulk.onclick = (e) => {
    if (e.target.closest('[data-rc-desel]')) { rcState.sel.clear(); rcDraw(mount); return; }
    if (!e.target.closest('[data-rc-assign]')) return;
    const ids = [...rcState.sel];
    osAssignDialog(ids, `${fmtInt(ids.length)} VM`, async () => {
      rcState.sel.clear(); await renderReclaimView(); $(`[data-rc-sel="${ids[0]}"]`)?.focus();
    }, { names: ids.map(id => rcRowName(d.items.find(r => r.ciId === id))) });
  };
  rcPaintScan();
  if (!rcState.scanning) rcState.scanMsg = '';      // a result is shown once, not again hours later
  $('#rcKind').onchange = (e) => { rcState.kind = e.target.value; rcDraw(mount); };
  mount.querySelector('[data-rc-dl]').onclick = () => api.showback.reclaimXlsx.download(undefined, 'ICO_Don_rac_he_thong.xlsx');
  const xl = mount.querySelector('[data-rc-xlsx]');
  if (xl) xl.onclick = () => uiExportList({ btn: xl, filename: 'ICO_De_xuat_don_rac', title: 'Đề xuất dọn rác',
    cols: [{ key: 'kind', label: 'Đề xuất' }, { key: 'vm', label: 'Đối tượng' }, { key: 'ip', label: 'IP' }, { key: 'system', label: 'Hệ thống' }, { key: 'owner', label: 'Owner' },
      { key: 'reason', label: 'Lý do' }, { key: 'saving', label: 'Tiết kiệm / tháng (đ)', fmt: 'int' }, { key: 'helps', label: 'Giúp giảm nghẽn' }],
    rows: list.map(r => ({ kind: r.kindLabel, vm: r.vm, ip: r.ip || '', system: rcSystem(r),
      owner: r.system ? r.system.ownerEmail || 'chưa có owner' : '', reason: `${r.reason || ''}${r.vcpuAfter ? ` → ${r.vcpuAfter} vCPU` : ''}`, saving: r.saving, helps: r.helps || '' })),
    notes: [['Loại đề xuất', rcState.kind === 'helps' ? 'Giúp giảm nghẽn' : rcState.kind && d.byKind[rcState.kind]?.label], ['Tìm', rcState.q.trim()]] });
  refreshIcons();
}
