/* =========================================================
   Kiểm kê → Rack & điện (N5): U đã dùng / khối trống, công suất so với kW dùng được, 4 mức; đặt thiết bị vào rack,
   tìm rack còn chỗ cho một máy mới, máy OME chưa có trong danh sách thiết bị DC.
   Data: api.racks.listRacks / fit (one dict also behind the PDF and the Excel); writes are admin only.
   Site filter (D9) + floor plan of one caged area (D2 / D5): rows x cols grid, each cell one rack.
   ========================================================= */
const rkState = { data: null, sel: null, error: null, warn: [], fit: null, fitIn: { u: '2', w: '500' }, site: null, cage: null, face: 'front' };
const RK_KIND = { patch_panel: 'Patch Panel', odf: 'ODF', cable_mgmt: 'Quản lý cáp', blank: 'Tấm che', shelf: 'Khay', other: 'Khác' };
const RK_FACE = { front: 'Trước', rear: 'Sau', full: 'Cả thân' };
const RK_DEFAULT_FACE = { patch_panel: 'rear', odf: 'rear', cable_mgmt: 'rear', blank: 'front', shelf: 'full', other: 'full' };
const RK_CAT = { server: 'Máy chủ', storage: 'Lưu trữ', network: 'Mạng', other: 'Khác' };

/* rkState.site: '' = every site | 'none' | site id (string). */
const rkQuery = () => (rkState.site ? { site: rkState.site } : {});
function rkSetSite(v) { rkState.site = v; uiSetPref('rackSite', v); rkState.fit = null; }

async function rkLoad() {
  rkState.fit = null;                              // any reload follows a write (or a page visit): the old fit answer is stale
  try {
    let d;
    try { d = await api.racks.listRacks({ query: rkQuery() }); }
    catch (err) { if (err.status !== 422 || !rkState.site || rkState.site === 'none') throw err; rkSetSite(''); d = await api.racks.listRacks(); }      // a deleted site: back to all sites
    rkState.data = d; rkState.error = null;
  } catch (err) { rkState.error = err.message; }
}

async function renderRacksView() {
  const mount = $('#racksMount');
  if (!mount) return;
  rkBind(mount);
  if (rkState.site === null) rkState.site = String(uiPref('rackSite', ''));
  if (!rkState.data) mount.innerHTML = uiLoading();
  await rkLoad();
  const id = new URLSearchParams(location.hash.split('?')[1] || '').get('id');
  if (id) rkState.sel = Number(id);
  if (id && rkState.site && rkState.data && !rkRacks().some(r => r.id === rkState.sel)) { rkState.site = ''; await rkLoad(); }      // a link to a rack outside the saved site: show all sites, keep the pref
  rkRender(!!id);
}

const rkRacks = () => rkState.data.racks;
const rkPct = (v) => (v === null || v === undefined ? '—' : `${fmtNum(v, 1)} %`);

/* tip = false inside a floor cell: the cell is a <button>, an ⓘ button cannot nest in it. */
function rkPowerBadge(r, tip = true) {
  if (r.powerStatus === 'none') return uiTag('Chưa khai kW');
  if (r.powerStatus === 'insufficient') return uiTag(`Thiếu ${fmtInt(r.missingPower)} thiết bị`, tip ? 'Rack có thiết bị chưa rõ công suất nên chưa chấm mức công suất' : undefined);
  return '';
}

const rkBar = (pct, label) => `<span class="rk-bar" role="img" aria-label="${esc(`${label}: ${pct === null ? 'chưa đủ dữ liệu' : rkPct(pct)}`)}"><i style="width:${pct === null ? 0 : Math.min(pct, 100).toFixed(1)}%"></i></span>`;

/* A site filter hides the organisation-wide KPIs. */
const rkCut = (d) => d.site !== null;
function rkKpis(d) {
  const k = d.kpis;
  return uiKpiStrip([
    { label: 'Rack', valueHtml: `${fmtInt(k.racks)}<small>rack</small>`, subHtml: `${fmtInt(k.freeU)} U trống` },
    { label: 'Rack từ THEO DÕI', valueHtml: `${fmtInt(k.high)}<small>rack</small>`, subHtml: 'Mức U hoặc công suất', status: k.high ? { cls: d.worst, text: UI_LEVELS[d.worst][1] } : null },
    ...(rkCut(d) ? [] : [
      { label: 'Thiết bị chưa đặt rack', valueHtml: `${fmtInt(k.unplaced)}<small>thiết bị</small>`, subHtml: 'Đang dùng, chưa có vị trí' },
      { label: 'Máy OME chưa có trong danh sách DC', valueHtml: `${fmtInt(k.omeMissing)}<small>máy</small>`, subHtml: 'Ghép theo service tag' }]),
  ]);
}

const rkCageName = (c) => (rkState.site ? c.name : `${c.siteCode} · ${c.name}`);

/* <option> list of [value, text] pairs, val selected. */
const rkOpts = (pairs, val) => pairs.map(([v, t]) => `<option value="${esc(v)}"${String(v) === String(val ?? '') ? ' selected' : ''}>${esc(t)}</option>`).join('');
const rkSiteOpts = () => rkState.data.sites.map(x => [x.id, `${x.code} · ${x.name}`]);

function rkSiteBar(d, admin) {
  const opts = rkOpts([['', 'Tất cả site'], ...rkSiteOpts(), ['none', 'Chưa gán site']], rkState.site);
  return `<div class="ui-listbar">${uiSelectField('rkSite', 'Site', opts)}${admin ? '<button class="btn btn-secondary btn-sm" type="button" data-rk-sites><i data-lucide="building-2"></i>Site</button>' : ''}</div>`;
}

/* Floor plan: one cage as a rows x cols grid, axes are plain numbers in the margin (D2). */
function rkFloorHtml(d, admin) {
  if (!d.cages.length && !admin) return '';
  if (!d.cages.some(c => c.id === rkState.cage)) rkState.cage = d.cages.length ? d.cages[0].id : null;
  const c = d.cages.find(x => x.id === rkState.cage);
  const head = `<div class="rk-floor-head"><div class="panel-title" role="heading" aria-level="2">Sơ đồ khu vực</div>
      ${c ? `${uiSelectField('rkCage', 'Khu vực', rkOpts(d.cages.map(x => [x.id, rkCageName(x)]), c.id))}` : ''}
      ${admin ? `<span class="rk-actions"><button class="btn btn-secondary btn-sm" type="button" data-rk-cage-add><i data-lucide="plus"></i>Thêm khu vực</button>
        ${c ? `<button class="btn btn-secondary btn-sm" type="button" data-rk-cage-edit><i data-lucide="pencil"></i>Sửa khu vực</button>
        <button class="btn btn-ghost btn-sm" type="button" data-rk-cage-del><i data-lucide="trash-2"></i>Xoá khu vực</button>` : ''}</span>` : ''}</div>`;
  if (!c) return `<section class="panel rk-floor" aria-label="Sơ đồ khu vực">${head}${uiEmpty('Chưa có khu vực. Thêm khu vực để vẽ lưới hàng × cột và gán tủ vào ô.')}</section>`;
  const at = new Map(rkRacks().filter(r => r.cageId === c.id).map(r => [`${r.gridRow},${r.gridCol}`, r]));
  const cells = [`<span class="rk-axis" aria-hidden="true"></span>`, ...Array.from({ length: c.cols }, (_, i) => `<span class="rk-axis" aria-hidden="true">${i + 1}</span>`)];
  for (let row = 1; row <= c.rows; row++) {
    cells.push(`<span class="rk-axis" aria-hidden="true">${row}</span>`);
    for (let col = 1; col <= c.cols; col++) {
      const r = at.get(`${row},${col}`), pos = `Hàng ${row}, Cột ${col}`;
      if (r) {
        const lv = UI_LEVELS[r.level][1], power = r.powerStatus === 'ok' ? `${fmtInt(r.totalW)} W · ${rkPct(r.pctPower)}` : '';
        cells.push(`<button class="rk-cell" type="button" data-rk-cell="${r.id}" aria-label="${esc(`Tủ ${r.name}, ${pos}, mức ${lv}, U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}, điện ${r.powerStatus === 'ok' ? rkPct(r.pctPower) : 'chưa đủ dữ liệu'}`)}">
          <b class="rk-cell-t">${esc(r.name)}</b>${uiPill(r.level, lv)}
          <span class="rk-line"><span>U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}</span>${rkBar(r.pctU, 'U đã dùng')}</span>
          <span class="rk-line">${power ? `<span>${power}</span>${rkBar(r.pctPower, 'Công suất')}` : rkPowerBadge(r, false)}</span></button>`);
      } else if (admin) cells.push(`<button class="rk-cell is-empty" type="button" data-rk-slot="${row},${col}" aria-label="${esc(`${pos} trống, gán tủ`)}">+ Gán tủ</button>`);
      else cells.push(`<div class="rk-cell is-empty" role="img" aria-label="${esc(`${pos} trống`)}"></div>`);
    }
  }
  const loose = rkRacks().filter(r => !r.cageId);
  return `<section class="panel rk-floor" aria-label="Sơ đồ khu vực">${head}
    <p class="panel-sub">${esc(c.room || 'Chưa ghi phòng')} · ${fmtInt(c.placed)}/${fmtInt(c.rows * c.cols)} vị trí đã gán</p>
    <div class="rk-floor-scroll" role="region" tabindex="0" aria-label="${esc(`Sơ đồ ${c.name}, ${c.rows} hàng × ${c.cols} cột`)}">
      <div class="rk-floor-grid" style="grid-template-columns:2rem repeat(${c.cols},132px)">${cells.join('')}</div></div>
    ${loose.length ? `<p class="muted-sub rk-loose">Chưa gán ô: ${loose.map(r => `<button class="btn btn-ghost btn-sm" type="button" data-rk-cell="${r.id}">${esc(r.name)}</button>`).join(' ')}</p>` : ''}</section>`;
}

/* deep: a ?id= link opens the rack (phones: the sheet). */
function rkRender(deep) {
  const mount = $('#racksMount');
  if (!mount) return;
  const keep = uiSheetKeep(mount), floorX = (mount.querySelector('.rk-floor-scroll') || {}).scrollLeft || 0;
  if (rkState.error) { mount.innerHTML = uiError(rkState.error, 'data-rk-reload'); keep(); return; }
  const d = rkState.data, admin = uiIsAdmin();
  const racks = rkRacks().slice().sort((a, b) => uiLevelCmp(a.level, b.level) || (b.pctU ?? 0) - (a.pctU ?? 0));      // worst first: the wide screen opens it
  if (!racks.some(r => r.id === rkState.sel)) rkState.sel = racks.length && uiWide() ? racks[0].id : null;
  const rows = racks.map(r => `<li class="hm-row" role="option" id="rk-${r.id}" data-rk="${r.id}" aria-selected="${r.id === rkState.sel}">
      <span class="hm-lv lv-${esc(r.level)}" aria-hidden="true"></span>
      <span class="hm-t">${esc(r.name)}</span><span class="hm-r"><b>${esc(UI_LEVELS[r.level][1])}</b></span>
      <span class="hm-m">${esc(r.place)}
        <span class="rk-line"><span>U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}</span>${rkBar(r.pctU, 'U đã dùng')}</span>
        <span class="rk-line"><span>Điện ${r.pctPower === null ? '' : rkPct(r.pctPower)}</span>${rkBar(r.pctPower, 'Công suất')}${rkPowerBadge(r)}</span></span></li>`).join('');
  const k = d.kpis, verdict = racks.length ? uiVerdict(d.worst, `${fmtInt(k.racks)} rack · ${fmtInt(k.freeU)} U trống`,
    k.high ? `${fmtInt(k.high)} rack ở mức theo dõi trở lên (U hoặc công suất).` : 'Mọi rack còn trong ngưỡng U và công suất.',
    rkCut(d) ? [] : [...(k.unplaced ? [`${fmtInt(k.unplaced)} thiết bị đang dùng chưa có vị trí rack.`] : []), ...(k.omeMissing ? [`${fmtInt(k.omeMissing)} máy Dell OME chưa có trong danh sách thiết bị DC.`] : [])], 'Kết luận rack và điện') : '';
  mount.innerHTML = `${uiListPage({ verdict, title: 'Rack &amp; điện', sub: 'Vị trí và công suất khai tay do quản trị viên nhập; số đo công suất đọc qua Dell OME. Mức: U dùng, công suất so với kW dùng được.',
      bar: rkSiteBar(d, admin),
      actions: `${admin ? '<button class="btn btn-secondary btn-sm" type="button" data-rk-add><i data-lucide="plus"></i>Thêm rack</button>' : ''}
        <button class="btn btn-secondary btn-sm" type="button" data-rk-dl="reportPdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-rk-dl="reportXlsx"><i data-lucide="sheet"></i>Excel</button>
        <button class="btn btn-ghost btn-sm" type="button" data-rk-reload><i data-lucide="refresh-cw"></i>Tải lại</button>`,
      split: `${rkFloorHtml(d, admin)}<section class="hm-split hm-sheet cp-split rk-split" data-sel-param="id" aria-label="Danh sách rack">
      <div class="hm-list">${rows ? `<ul class="hm-rows" id="rkList" role="listbox" tabindex="0" aria-label="Rack">${rows}</ul>`
        : uiEmpty(admin ? 'Chưa có rack. Bấm “Thêm rack” để khai rack đầu tiên.' : 'Chưa có rack. Quản trị viên khai rack trước.')}
        <p class="hm-hint"><span>${fmtInt(racks.length)} rack</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
      <div class="hm-detail" id="rkDetail" aria-live="polite">${rows ? uiEmpty('Chọn một rack ở danh sách bên trái.') : ''}</div>
    </section>` })}
    ${rkKpis(d)}${rkFitHtml()}${rkCut(d) ? uiNote('Thiết bị chưa đặt rack và máy OME thiếu không thuộc site nào — chọn Tất cả site để xem.') : rkOmeHtml(d, admin)}`;
  refreshIcons();
  const fs = mount.querySelector('.rk-floor-scroll');
  if (fs) fs.scrollLeft = floorX;
  keep();
  if (rkState.sel !== null) { rkDetail(deep); if (deep && uiSheetMode()) uiSheet(mount.querySelector('.hm-split'), true); }
}

function rkDetail(open) {
  const r = rkRacks().find(x => x.id === rkState.sel), box = $('#rkDetail');
  if (!r || !box) return;
  uiListSelect('#rkList', 'rk', r.id, false);
  uiSelHash({ id: String(r.id) }, open);
  document.querySelectorAll('[data-rk-cell]').forEach(b => (Number(b.dataset.rkCell) === r.id ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')));
  const admin = uiIsAdmin();
  const where = r.place === '—' ? '' : r.place;
  const free = r.freeBlocks.length ? r.freeBlocks.map(b => b.size > 1 ? `U${b.from}–${b.to}` : `U${b.from}`).join(', ') : 'không còn';
  const kw = r.powerKw ? `${fmtNum(r.powerKw, 1)} kW` : 'chưa khai';
  const power = r.powerStatus === 'ok'
    ? { valueHtml: `${fmtInt(r.totalW)}<small>W</small>`, subHtml: `${rkPct(r.pctPower)} của ${esc(kw)} dùng được`, status: { cls: r.powerLevel, text: UI_LEVELS[r.powerLevel][1] } }
    : { valueHtml: `${fmtInt(r.totalW)}<small>W</small>`, subHtml: r.powerStatus === 'none' ? 'Chưa khai kW dùng được' : `Thiếu số của ${fmtInt(r.missingPower)} thiết bị: chưa chấm mức` };
  const devs = [...r.devices].sort((a, b) => (a.uStart || 0) - (b.uStart || 0));
  const trs = devs.map(x => `<tr><td><b>${esc(x.name)}</b>${x.note ? `<span class="muted-sub">${esc(x.note)}</span>` : ''}</td><td>${esc(x.passive ? RK_KIND[x.kind] || x.kind : RK_CAT[x.category] || x.category || '—')}</td>
      <td>${esc(RK_FACE[x.face] || '—')}</td><td class="num">${esc(x.uText)}</td><td class="num">${x.uHeight == null ? '—' : fmtInt(x.uHeight)}</td>
      <td class="num">${x.powerW == null ? '—' : fmtInt(x.powerW)}<span class="muted-sub">${esc(x.powerSourceText)}</span></td>
      <td class="num">${x.passive ? '—' : ['currentW', 'avgW', 'peakW'].map(f => x[f] == null ? '—' : fmtInt(x[f])).join(' / ')}</td>
      ${admin ? `<td><button class="btn btn-ghost btn-sm" type="button" data-rk-edit="${esc(x.uid)}" aria-label="${esc(`Sửa vị trí ${x.name}`)}"><i data-lucide="pencil"></i></button></td>` : ''}</tr>`).join('');
  box.innerHTML = `${uiSheetBar('data-rk-back', 'Về danh sách rack')}
    <div class="rk-head"><div><h3 class="rk-name">${esc(r.name)}</h3><p class="muted-sub">${esc([where, r.cageId && r.location, r.notes].filter(Boolean).join(' · ') || 'Chưa ghi vị trí')}</p></div>
      <div class="rk-actions">${uiPill(r.level, UI_LEVELS[r.level][1])}${admin ? `<button class="btn btn-secondary btn-sm" type="button" data-rk-place-in="${r.id}"><i data-lucide="plus"></i>Đặt thiết bị</button>
        <button class="btn btn-secondary btn-sm" type="button" data-rk-item-add="${r.id}"><i data-lucide="package-plus"></i>Thêm thiết bị thụ động</button>
        <button class="btn btn-secondary btn-sm" type="button" data-rk-edit-rack="${r.id}"><i data-lucide="pencil"></i>Sửa rack</button>
        ${r.cageId ? `<button class="btn btn-ghost btn-sm" type="button" data-rk-unslot="${r.id}"><i data-lucide="log-out"></i>Bỏ khỏi ô</button>` : ''}
        <button class="btn btn-ghost btn-sm" type="button" data-rk-del="${r.id}"><i data-lucide="trash-2"></i>Xoá rack</button>` : ''}</div></div>
    ${rkState.warn.length ? uiNote(rkState.warn.join(' '), 'warn') : ''}
    ${uiKpiStrip([
      { label: 'U đã dùng', valueHtml: `${fmtInt(r.usedU)}<small>/ ${fmtInt(r.uCount)} U</small>`, subHtml: `${rkPct(r.pctU)} · còn ${fmtInt(r.uCount - r.usedU)} U · Trước ${fmtInt(r.usedUFront)} U · Sau ${fmtInt(r.usedURear)} U`, status: r.uLevel !== 'ok' ? { cls: r.uLevel, text: UI_LEVELS[r.uLevel][1] } : null },
      { label: 'Khối trống lớn nhất', tip: 'U trống ở cả mặt trước và mặt sau. U chỉ có thiết bị thụ động một mặt không tính là trống. Tấm che không chiếm U.', valueHtml: `${fmtInt(r.largestFree)}<small>U liền</small>`, subHtml: `Khối trống: ${free}` },
      { label: 'Công suất', tip: 'Tổng công suất từng thiết bị: số khai tay nếu có, không thì số đo qua OME (đỉnh nếu cửa sổ đo ≤ 35 ngày, ngoài ra trung bình).', ...power },
      { label: 'Trần định mức PSU', tip: 'Cộng định mức nguồn của các máy. Chỉ để tham khảo: không dùng để chấm mức.', valueHtml: `${fmtInt(r.ratedSum)}<small>W</small>`, subHtml: 'Chỉ tham khảo' },
    ])}
    ${r.errors.length ? `<div class="rk-errors" role="alert"><b>Lỗi vị trí</b><ul>${r.errors.map(e => `<li>${esc(e.text)}</li>`).join('')}</ul></div>` : ''}
    ${r.needsSplit.length ? uiNote(`${fmtInt(r.needsSplit.length)} dòng có số lượng > 1 — tách dòng để đặt rack: ${r.needsSplit.map(x => `${x.name} (${x.qty})`).join(', ')}.`, 'warn') : ''}
    <div class="rk-body"><div id="rkDiagramBox">${rkDiagram(r, admin)}</div>
      <div class="table-scroll"><table class="data-table rk-table"><thead><tr><th>Thiết bị</th><th>Loại</th><th>Mặt</th><th class="num">U</th><th class="num">Cao (U)</th><th class="num">Công suất (W)</th>
        <th class="num">Hiện tại / TB / đỉnh (W)</th>${admin ? '<th><span class="sr-only">Sửa</span></th>' : ''}</tr></thead>
        <tbody>${trs || uiEmptyRow(admin ? 8 : 7, 'Chưa đặt thiết bị.')}</tbody></table></div></div>`;
  refreshIcons();
}

/* U1 at the bottom: row = uCount - u + 1. Free U are separate cells (number shown, dimmed); a device is one block spanning its U.
   Only the face in rkState.face is drawn (plus "full" bodies); a blank panel is shown but does not take the U (D14). */
function rkDiagram(r, admin) {
  const n = r.uCount, face = rkState.face, occupied = new Set(), items = [], flat = [];
  const bad = new Set(r.errors.flatMap(e => e.deviceIds || (e.deviceId ? [e.deviceId] : [])));
  r.devices.forEach(d => {
    if (d.uStart == null || d.uHeight == null) return;
    if (d.uHeight === 0) { flat.push(d); return; }
    if (d.face !== face && d.face !== 'full') return;
    const from = Math.max(d.uStart, 1), to = Math.min(d.uStart + d.uHeight - 1, n);
    if (to < from) return;
    if (d.kind !== 'blank') for (let u = from; u <= to; u++) occupied.add(u);
    items.push({ d, from, to });
  });
  // overlapping devices (a position error) get side-by-side columns so both stay visible and clickable
  let cl = null, cols = 1;
  items.sort((a, b) => a.from - b.from || a.to - b.to).forEach(it => {
    if (!cl || it.from > cl.end) cl = { end: it.to, ends: [] };
    let c = cl.ends.findIndex(e => e < it.from);
    if (c < 0) { c = cl.ends.length; cl.ends.push(it.to); } else cl.ends[c] = it.to;
    cl.end = Math.max(cl.end, it.to);
    it.col = c; it.cl = cl; cols = Math.max(cols, cl.ends.length);
  });
  const tag = admin ? 'button type="button"' : 'div';
  const blocks = items.map(({ d, from, to, col, cl: g }) => {
    const cls = [bad.has(d.uid) && 'is-err', d.passive && 'is-passive', d.kind === 'blank' && 'is-blank', face === 'rear' && d.face === 'full' && 'is-body'].filter(Boolean).join(' ');
    const kind = d.passive && RK_KIND[d.kind] !== d.name ? RK_KIND[d.kind] : '';
    const right = d.passive ? '' : d.face === 'full' && face === 'rear' ? 'thân máy' : d.powerW == null ? '' : `${fmtInt(d.powerW)} W`;
    return `<${tag} class="rk-blk${cls ? ` ${cls}` : ''}" style="grid-row:${n - to + 1} / span ${to - from + 1};grid-column:${col + 1} / ${col === g.ends.length - 1 ? -1 : col + 2}" title="${esc(`${d.name} · ${d.uText}`)}"${admin ? ` data-rk-edit="${esc(d.uid)}"` : ''}>
      ${bad.has(d.uid) ? '<span class="hm-lv lv-crit" aria-hidden="true"></span><span class="sr-only">Lỗi vị trí: </span>' : ''}<span class="rk-blk-t">${esc(d.name)}${kind ? ` <small>${esc(kind)}</small>` : ''}</span><span class="rk-blk-w">${esc(right)}</span></${admin ? 'button' : 'div'}>`;
  });
  const cells = [];
  for (let u = 1; u <= n; u++) if (!occupied.has(u)) cells.push(`<div class="rk-free" style="grid-row:${n - u + 1}"></div>`);
  const ruler = Array.from({ length: n }, (_, i) => `<span class="rk-un" style="grid-row:${i + 1}">${n - i}</span>`).join('');
  const sw = ['front', 'rear'].map(f => `<button class="btn btn-secondary btn-sm" type="button" data-rk-face="${f}" aria-pressed="${f === face}">Mặt ${f === 'front' ? 'trước' : 'sau'}</button>`).join('');
  return `<div class="rk-face" role="group" aria-label="Mặt tủ đang xem">${sw}</div>
    <div class="rk-diagram" role="group" aria-label="${esc(`Sơ đồ rack ${r.name}, mặt ${face === 'front' ? 'trước' : 'sau'}, U1 ở dưới`)}"><div class="rk-ruler" style="grid-template-rows:repeat(${n},var(--rk-u))" aria-hidden="true">${ruler}</div>
    <div class="rk-grid" style="grid-template-rows:repeat(${n},var(--rk-u));grid-template-columns:repeat(${cols},minmax(0,1fr))">${cells.join('')}${blocks.join('')}</div></div>
    ${flat.length ? `<p class="muted-sub rk-flat">Không chiếm U: ${flat.map(d => esc(d.name)).join(', ')}</p>` : ''}`;
}

function rkFitHtml() {
  const f = rkState.fit, i = rkState.fitIn;
  const item = (x, extra) => `<li><b>${esc(x.name)}</b>${!rkState.site && x.siteCode ? ` · ${esc(x.siteCode)}` : ''}${x.location ? ` · ${esc(x.location)}` : ''} · ${fmtInt(x.largestFree)} U trống liền<span class="muted-sub">${extra}</span></li>`;
  const group = (title, list, fn) => `<div class="rk-fit-g"><h4>${title} <span class="muted-sub sr-inline">${fmtInt(list.length)} rack</span></h4>${list.length ? `<ul>${list.map(fn).join('')}</ul>` : '<p class="muted-sub">Không có.</p>'}</div>`;
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Tìm chỗ đặt máy</div>
    <p class="panel-sub">Máy cần n U liền nhau và w W: rack nào còn chỗ mà công suất sau khi thêm vẫn dưới 90 %.</p>
    <form class="rk-fit" data-rk-fit data-nodirty><label class="field"><span>Số U</span><input id="rkU" type="number" min="1" max="60" step="1" inputmode="numeric" value="${esc(i.u)}"></label>
      <label class="field"><span>Công suất (W)</span><input id="rkW" type="number" min="1" max="20000" step="1" inputmode="numeric" value="${esc(i.w)}"></label>
      <button class="btn btn-primary btn-sm" type="submit">Tìm rack</button></form>
    <p class="src-result" id="rkFitMsg" role="status"></p>
    ${f ? `<div class="rk-fit-out">${group('Phù hợp', f.fit, x => item(x, `Còn ${fmtInt(x.headroomW)} W sau khi thêm`))}
      ${group('Thiếu dữ liệu công suất', f.unknownPower, x => item(x, esc(x.reason)))}
      ${group('Sửa vị trí trước', f.fixFirst, x => item(x, esc(x.errors.join('; '))))}</div>` : ''}</section>`;
}

function rkOmeHtml(d, admin) {
  const unplaced = Object.values(d.unplaced).reduce((s, n) => s + n, 0);
  const rows = d.omeMissing.map((m, i) => `<tr><td><b>${esc(m.name || '—')}</b></td><td class="mono">${esc(m.serviceTag || '—')}</td><td>${esc(m.model || '—')}</td>
      <td class="mono">${esc(m.idracIp || '—')}</td>${admin ? `<td>${m.removedAssetId ? `<span class="muted-sub">Đã thanh lý trong danh sách DC</span> ${navLink('dc-assets', 'inline-link', 'Mở Thiết bị Data Center')}` : `<button class="btn btn-secondary btn-sm" type="button" data-rk-create="${i}">Tạo thiết bị</button>`}</td>` : ''}</tr>`).join('');
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Máy OME chưa có trong danh sách thiết bị DC</div>
    <p class="panel-sub">Máy chủ Dell đọc từ OME nhưng service tag chưa có trong danh sách thiết bị Data Center nên chưa đặt được vào rack.</p>
    ${rows ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Máy</th><th>Service tag</th><th>Model</th><th>iDRAC</th>${admin ? '<th><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead><tbody>${rows}</tbody></table></div>`
      : uiEmpty('Mọi máy OME đã có trong danh sách thiết bị DC.')}
    ${d.omeNoTag ? `<p class="muted-sub">${fmtInt(d.omeNoTag)} máy OME chưa có service tag hợp lệ nên không ghép được.</p>` : ''}
    <p class="muted-sub rk-unplaced">${fmtInt(unplaced)} thiết bị đang dùng chưa đặt rack. ${navLink('dc-assets', 'inline-link', 'Mở Thiết bị Data Center')}</p></section>`;
}

/* ---------- dialogs (short forms only) ---------- */
function rkField(id, label, val, extra = '', hint = '') {
  return `<label class="field"><span>${esc(label)}</span><input id="${id}" value="${esc(val ?? '')}" ${extra}>${hint ? `<span class="muted-sub">${esc(hint)}</span>` : ''}</label>`;
}

const rkSelect = (id, label, opts, val, extra = '', hint = '') => `<label class="field"><span>${esc(label)}</span><select id="${id}" ${extra}>${rkOpts(opts, val)}</select>${hint ? `<span class="muted-sub">${esc(hint)}</span>` : ''}</label>`;
const rkReload = async () => { await rkLoad(); rkRender(); };
/* Reload and redraw after a write; the dialog closes first. */
async function rkDone() { $('#spDialog').close(); await rkReload(); }
/* A page-level write (no dialog): failure text in an alert. */
async function rkAct(fn) { try { await fn(); await rkReload(); } catch (err) { uiAlert(err.message); } }

/* prefill: a new rack from an empty floor cell {siteId, cageId, gridRow, gridCol}. */
function rkRackForm(r, prefill = {}) {
  const inCage = !!(r && r.cageId);
  const site = r ? r.siteId : prefill.siteId;
  uiPanelDialog(r ? `Sửa rack — ${esc(r.name)}` : 'Thêm rack', `<div class="form-grid-aligned">
      ${rkField('rkfName', 'Tên rack', r && r.name, 'maxlength="64" required')}
      ${rkSelect('rkfSite', 'Site', [['', 'Chưa gán site'], ...rkSiteOpts()], site, inCage || prefill.cageId ? 'disabled' : '',
        inCage ? `Theo khu vực ${r.cageName} — bỏ khỏi ô để đổi site.` : prefill.cageId ? 'Theo site của khu vực.' : '')}
      ${rkField('rkfLoc', 'Phòng / vị trí', r && r.location, 'maxlength="128" placeholder="vd: DC · Phòng 2 · Hàng A"')}
      ${rkField('rkfU', 'Số U', r ? r.uCount : 42, 'type="number" min="1" max="60" step="1"')}
      ${rkField('rkfKw', 'Công suất dùng được (kW)', r && r.powerKw, 'type="number" min="0" max="1000" step="0.1"', 'Cấp 2N thì nhập một nhánh. Để trống nếu chưa biết.')}
      ${rkField('rkfWarn', 'Ngưỡng theo dõi (%)', r ? r.warnPct : 80, 'type="number" min="50" max="95" step="1"')}
      ${rkField('rkfNotes', 'Ghi chú', r && r.notes, 'maxlength="500"')}</div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="rkfSave">${r ? 'Lưu' : 'Thêm'}</button>`);
  $('#rkfSave').onclick = async () => {
    const g = (id) => $(id).value.trim();
    const body = { name: g('#rkfName'), location: g('#rkfLoc'), uCount: g('#rkfU'), powerKw: g('#rkfKw'), warnPct: g('#rkfWarn'), notes: g('#rkfNotes') };
    if (prefill.cageId) Object.assign(body, { siteId: prefill.siteId, cageId: prefill.cageId, gridRow: prefill.gridRow, gridCol: prefill.gridCol });
    else if (!inCage) body.siteId = $('#rkfSite').value || null;           // in a cage the site follows the area: not sent
    rkTry(async () => {
      const res = await (r ? api.racks.updateRack(r.id, { body }) : api.racks.createRack({ body }));
      rkState.warn = res.warnings || [];
      if (!r) rkState.sel = res.id;
    });
  };
}

/* Run one save / delete inside a dialog: failure text goes to the dialog message line. */
async function rkTry(fn) {
  try { await fn(); await rkDone(); } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
}

/* Site manager (admin): code / name / racks, edit, delete, add. */
function rkSitesDialog(edit) {
  const sites = rkState.data.sites, e = edit && sites.find(x => x.id === edit);
  const trs = sites.map(x => `<tr><td><b>${esc(x.code)}</b></td><td>${esc(x.name)}${x.notes ? `<span class="muted-sub">${esc(x.notes)}</span>` : ''}</td><td class="num">${fmtInt(x.racks)}</td>
      <td><button class="btn btn-ghost btn-sm" type="button" data-rk-site-edit="${x.id}" aria-label="${esc(`Sửa site ${x.code}`)}"><i data-lucide="pencil"></i></button>
      <button class="btn btn-ghost btn-sm" type="button" data-rk-site-del="${x.id}" aria-label="${esc(`Xoá site ${x.code}`)}"><i data-lucide="trash-2"></i></button></td></tr>`).join('');
  uiPanelDialog('Quản lý site', `<div class="table-scroll"><table class="data-table"><thead><tr><th>Mã</th><th>Tên</th><th class="num">Số tủ</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody>${trs || uiEmptyRow(4, 'Chưa có site.')}</tbody></table></div>
    <div class="form-grid-aligned">${rkField('rksCode', 'Mã', e && e.code, 'maxlength="16" required')}${rkField('rksName', 'Tên', e && e.name, 'maxlength="128" required')}
      ${rkField('rksNotes', 'Ghi chú', e && e.notes, 'maxlength="500"')}</div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
   <button class="btn btn-primary btn-sm" type="button" id="rksSave">${e ? 'Lưu site' : 'Thêm site'}</button>`);
  refreshIcons();
  $('#spDialogBody').onclick = async (ev) => {
    const b = ev.target.closest('[data-rk-site-edit],[data-rk-site-del]');
    if (!b) return;
    if (b.dataset.rkSiteEdit) return rkSitesDialog(Number(b.dataset.rkSiteEdit));
    const x = sites.find(y => y.id === Number(b.dataset.rkSiteDel));
    if (!await uiConfirm(`Xoá site ${x.code}?`, { okLabel: 'Xoá site' })) return;
    rkTry(() => api.racks.deleteSite(x.id));
  };
  $('#rksSave').onclick = () => {
    const g = (id) => $(id).value.trim();
    const body = { code: g('#rksCode'), name: g('#rksName'), notes: g('#rksNotes') };
    rkTry(() => (e ? api.racks.updateSite(e.id, { body }) : api.racks.createSite({ body })));
  };
}

/* Cage form: c = the cage to edit, null = new. */
function rkCageForm(c) {
  if (!rkState.data.sites.length) { uiAlert('Thêm site trước (nút Site), rồi mới thêm được khu vực.'); return; }
  uiPanelDialog(c ? `Sửa khu vực — ${esc(c.name)}` : 'Thêm khu vực', `<div class="form-grid-aligned">
      ${rkSelect('rkcSite', 'Site', rkSiteOpts(), c ? c.siteId : (rkState.site !== 'none' && rkState.site) || rkState.data.sites[0].id)}
      ${rkField('rkcName', 'Tên', c && c.name, 'maxlength="64" required')}
      ${rkField('rkcRoom', 'Phòng', c && c.room, 'maxlength="64"')}
      ${rkField('rkcRows', 'Số hàng', c ? c.rows : 4, 'type="number" min="1" max="20" step="1"')}
      ${rkField('rkcCols', 'Số cột', c ? c.cols : 6, 'type="number" min="1" max="30" step="1"')}
      ${rkField('rkcNotes', 'Ghi chú', c && c.notes, 'maxlength="500"')}</div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="rkcSave">${c ? 'Lưu' : 'Thêm'}</button>`);
  $('#rkcSave').onclick = () => {
    const g = (id) => $(id).value.trim();
    const body = { siteId: g('#rkcSite'), name: g('#rkcName'), room: g('#rkcRoom'), rows: g('#rkcRows'), cols: g('#rkcCols'), notes: g('#rkcNotes') };
    rkTry(async () => { const res = await (c ? api.racks.updateCage(c.id, { body }) : api.racks.createCage({ body })); rkState.cage = res.id; });
  };
}

/* Empty cell (admin): put a rack without a cell there, or create one. */
function rkSlotDialog(cage, row, col) {
  const free = rkRacks().filter(r => !r.cageId).sort((a, b) => (a.siteId === cage.siteId ? 0 : 1) - (b.siteId === cage.siteId ? 0 : 1) || a.name.localeCompare(b.name));
  const opts = free.map(r => `<option value="${r.id}">${esc(r.name + (r.siteId !== cage.siteId ? ' (site khác)' : ''))}</option>`).join('');
  uiPanelDialog(`Gán tủ vào Hàng ${row} · Cột ${col}`, free.length ? `<div class="form-grid-aligned"><label class="field sp-span2"><span>Tủ</span><select id="rksRack">${opts}</select></label></div>`
      : uiEmpty('Mọi tủ đã có ô. Thêm rack mới vào ô này.'),
  `<button class="btn btn-secondary btn-sm" type="button" id="rksNew"><i data-lucide="plus"></i>Thêm rack mới</button><span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   ${free.length ? '<button class="btn btn-primary btn-sm" type="button" id="rksSave">Gán</button>' : ''}`);
  refreshIcons();
  $('#rksNew').onclick = () => rkRackForm(null, { siteId: cage.siteId, cageId: cage.id, gridRow: row, gridCol: col });
  if (free.length) $('#rksSave').onclick = async () => {
    const id = Number($('#rksRack').value), r = free.find(x => x.id === id);
    if (r.siteId !== cage.siteId && !await uiConfirm(`Tủ ${r.name} sẽ chuyển sang site ${cage.siteCode} theo khu vực ${cage.name}. Tiếp tục?`, { okLabel: 'Gán và đổi site' })) return;
    rkTry(async () => { await api.racks.updateRack(id, { body: { cageId: cage.id, gridRow: row, gridCol: col } }); rkState.sel = id; });
  };
}

/* Place / move one device. `dev` = a device of a rack payload (edit) or null (pick one of the unplaced list). */
async function rkPlaceForm(dev, rackId) {
  let options = '';
  if (!dev) {
    const placed = new Set(rkRacks().flatMap(r => r.devices.filter(x => !x.passive).map(x => x.id)));
    try { const list = await api.dcAssets.listAssets(); options = list.items.filter(a => !a.removed && (a.qty || 1) === 1 && !placed.has(a.id)).map(a => `<option value="${esc(a.id)}">${esc([a.deviceId || a.serial || a.assetTag || `#${a.id}`, a.model].filter(Boolean).join(' · '))}</option>`).join(''); }
    catch (err) { uiAlert(err.message); return; }
    if (!options) { uiAlert('Mọi thiết bị đang dùng trong danh sách Data Center đã có rack (hoặc có số lượng > 1 cần tách dòng).'); return; }
  }
  const rackOpts = rkRacks().map(r => `<option value="${r.id}"${r.id === rackId ? ' selected' : ''}>${esc(r.name)} (${fmtInt(r.uCount)} U)</option>`).join('');
  const declared = dev ? dev.declaredW : null;
  uiPanelDialog(dev ? `Vị trí — ${esc(dev.name)}` : 'Đặt thiết bị vào rack', `<div class="form-grid-aligned">
      ${dev ? '' : `<label class="field sp-span2"><span>Thiết bị</span><select id="rkpDev">${options}</select></label>`}
      <label class="field"><span>Rack</span><select id="rkpRack">${rackOpts}</select></label>
      ${rkField('rkpStart', 'U bắt đầu', dev && dev.uStart, 'type="number" min="1" step="1"')}
      ${rkField('rkpH', 'Chiều cao (U)', dev ? dev.uHeight : 1, 'type="number" min="0" max="20" step="1"', '0 U cho PDU / thiết bị không chiếm U.')}
      ${rkSelect('rkpFace', 'Mặt', Object.entries(RK_FACE), dev ? dev.face : 'full')}
      ${rkField('rkpW', 'Công suất khai (W)', declared, 'type="number" min="0" max="100000" step="1"', 'Để trống nếu muốn dùng số đo qua OME.')}</div>`,
  `${dev ? '<button class="btn btn-ghost btn-sm" type="button" id="rkpClear">Bỏ khỏi rack</button>' : ''}<span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="rkpSave">Lưu</button>`);
  const send = (body) => rkTry(async () => {
    const res = await api.racks.place(dev ? dev.id : Number($('#rkpDev').value), { body });
    rkState.warn = res.warnings || [];
  });
  $('#rkpSave').onclick = () => {
    const w = $('#rkpW').value.trim();
    const body = { rackId: Number($('#rkpRack').value), uStart: $('#rkpStart').value, uHeight: $('#rkpH').value, face: $('#rkpFace').value };
    if (!dev || w !== String(declared ?? '')) body.powerW = w === '' ? null : Number(w);      // editing: only a changed box overwrites the declared power; picking from the list: always sent (empty = null)
    return send(body);
  };
  if (dev) $('#rkpClear').onclick = () => send({ rackId: null });
}

/* Passive item (patch panel, ODF, blank…): it = the row of r.devices (edit) or null (new in rackId). */
function rkItemForm(rackId, it) {
  uiPanelDialog(it ? `Sửa thiết bị thụ động — ${esc(it.name)}` : 'Thêm thiết bị thụ động', `<div class="form-grid-aligned">
      ${rkSelect('rkiKind', 'Loại', Object.entries(RK_KIND), it ? it.kind : 'patch_panel')}
      ${rkField('rkiLabel', 'Nhãn', it && it.label, 'maxlength="64"')}
      ${rkField('rkiStart', 'U bắt đầu', it && it.uStart, 'type="number" min="1" step="1"')}
      ${rkField('rkiH', 'Cao (U)', it ? it.uHeight : 1, 'type="number" min="0" max="10" step="1"', '0 U: gắn hông, không chiếm U.')}
      ${rkSelect('rkiFace', 'Mặt', Object.entries(RK_FACE), it ? it.face : RK_DEFAULT_FACE.patch_panel)}
      ${rkField('rkiNotes', 'Ghi chú', it && it.notes, 'maxlength="500"')}</div>
    <p class="muted-sub" id="rkiHint"></p>`,
  `${it ? '<button class="btn btn-ghost btn-sm" type="button" id="rkiDel"><i data-lucide="trash-2"></i>Xoá</button>' : ''}<span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="rkiSave">Lưu</button>`);
  refreshIcons();
  const hint = () => { $('#rkiHint').textContent = $('#rkiKind').value === 'shelf' ? 'Thiết bị đặt trên khay khai ở U phía trên khay.' : ''; };
  hint();
  $('#rkiKind').onchange = () => { if (!it) $('#rkiFace').value = RK_DEFAULT_FACE[$('#rkiKind').value]; hint(); };
  $('#rkiSave').onclick = () => {
    const g = (id) => $(id).value.trim();
    const body = { kind: $('#rkiKind').value, label: g('#rkiLabel'), uStart: g('#rkiStart'), uHeight: g('#rkiH'), face: $('#rkiFace').value, notes: g('#rkiNotes') };
    rkTry(async () => {
      const res = await (it ? api.racks.updateItem(it.itemId, { body }) : api.racks.createItem(rackId, { body }));
      rkState.warn = res.warnings || [];
    });
  };
  if (it) $('#rkiDel').onclick = async () => {
    if (!await uiConfirm(`Xoá thiết bị thụ động ${it.name}?`, { okLabel: 'Xoá' })) return;
    rkTry(() => api.racks.deleteItem(it.itemId));
  };
}

async function rkRunFit() {
  const u = Number($('#rkU').value), w = Number($('#rkW').value);
  rkState.fitIn = { u: String($('#rkU').value), w: String($('#rkW').value) };
  if (!(u >= 1 && u <= 60) || !(w >= 1 && w <= 20000)) { uiSetStatus('#rkFitMsg', 'Số U từ 1 đến 60, công suất từ 1 đến 20.000 W.', 'error'); return; }
  try { rkState.fit = await api.racks.fit({ query: { u, w, ...rkQuery() } }); } catch (err) { uiSetStatus('#rkFitMsg', err.message, 'error'); return; }
  const host = $('#rkFitMsg').closest('section');
  host.outerHTML = rkFitHtml();
  refreshIcons();
}

function rkBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const reload = async () => { mount.innerHTML = uiLoading(); await rkLoad(); rkRender(); };
  mount.addEventListener('submit', (e) => { if (e.target.closest('[data-rk-fit]')) { e.preventDefault(); rkRunFit(); } });
  mount.addEventListener('click', async (e) => {
    const t = (sel) => e.target.closest(sel);
    let b;
    if (t('[data-rk-reload]')) { rkState.warn = []; return reload(); }
    if ((b = t('[data-rk-dl]'))) { api.racks[b.dataset.rkDl].download({ query: rkQuery() }); return; }
    if (t('[data-rk-back]')) { uiSheet(t('.hm-split'), false); return; }
    if (t('[data-rk-add]')) { rkRackForm(null, { siteId: rkState.site && rkState.site !== 'none' ? Number(rkState.site) : null }); return; }
    if (t('[data-rk-sites]')) { rkSitesDialog(); return; }
    const cage = rkState.data?.cages.find(c => c.id === rkState.cage);
    if (t('[data-rk-cage-add]')) { rkCageForm(null); return; }
    if (t('[data-rk-cage-edit]')) { rkCageForm(cage); return; }
    if (t('[data-rk-cage-del]')) {
      if (await uiConfirm(`Xoá khu vực ${cage.name}? Các tủ trong khu vực giữ nguyên, chỉ bỏ vị trí ô.`, { okLabel: 'Xoá khu vực' })) {
        await rkAct(() => api.racks.deleteCage(cage.id));
      }
      return;
    }
    if ((b = t('[data-rk-slot]'))) { const [row, col] = b.dataset.rkSlot.split(',').map(Number); rkSlotDialog(cage, row, col); return; }
    if ((b = t('[data-rk-unslot]'))) {
      return rkAct(() => api.racks.updateRack(Number(b.dataset.rkUnslot), { body: { cageId: null } }));
    }
    if ((b = t('[data-rk-edit-rack]'))) { rkRackForm(rkRacks().find(r => r.id === Number(b.dataset.rkEditRack))); return; }
    if ((b = t('[data-rk-place-in]'))) { rkPlaceForm(null, Number(b.dataset.rkPlaceIn)); return; }
    if ((b = t('[data-rk-item-add]'))) { rkItemForm(Number(b.dataset.rkItemAdd), null); return; }
    if ((b = t('[data-rk-face]'))) {
      rkState.face = b.dataset.rkFace;
      const r = rkRacks().find(x => x.id === rkState.sel), box = $('#rkDiagramBox');
      if (r && box) { box.innerHTML = rkDiagram(r, uiIsAdmin()); $(`[data-rk-face="${rkState.face}"]`)?.focus(); }
      return;
    }
    if ((b = t('[data-rk-edit]'))) {
      const r = rkRacks().find(x => x.id === rkState.sel), dev = r && r.devices.find(x => x.uid === b.dataset.rkEdit);
      if (dev) (dev.passive ? rkItemForm(r.id, dev) : rkPlaceForm({ ...dev, rackId: r.id }, r.id));
      return;
    }
    if ((b = t('[data-rk-del]'))) {
      const r = rkRacks().find(x => x.id === Number(b.dataset.rkDel));
      if (!await uiConfirm(`Xoá rack ${r.name}? Thiết bị trong rack mất vị trí, công suất khai tay vẫn giữ. Thiết bị thụ động trong tủ bị xoá.`, { okLabel: 'Xoá rack' })) return;
      return rkAct(async () => { await api.racks.deleteRack(r.id); rkState.sel = null; rkState.warn = []; });
    }
    if ((b = t('[data-rk-create]'))) {
      const m = rkState.data.omeMissing[Number(b.dataset.rkCreate)];
      await uiRequire('dcassets');
      dcForm(null, { category: 'server', brand: 'Dell', model: m.model, serial: m.serviceTag, deviceId: m.name, qty: 1, removed: false });
      $('#spDialog').addEventListener('close', () => reload(), { once: true });
      return;
    }
    const row = t('[data-rk],[data-rk-cell]');
    if (row && !t('a')) {
      rkState.sel = Number(row.dataset.rk || row.dataset.rkCell); rkState.warn = [];
      rkDetail(true);
      if (uiSheetMode()) uiSheet($('#racksMount .hm-split'), true);
    }
  });
  mount.addEventListener('change', async (e) => {
    const id = e.target.id;
    if (id === 'rkSite') { rkSetSite(e.target.value); await rkLoad(); }
    else if (id === 'rkCage') rkState.cage = Number(e.target.value);
    else return;
    rkRender();
    $(`#${id}`)?.focus();                              // the page is redrawn: keep the keyboard on the select
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#rkList')) return;
    uiListKeys(e, 'rk', String(rkState.sel), (k) => { rkState.sel = Number(k); rkState.warn = []; rkDetail(); uiListSelect('#rkList', 'rk', k, true); }, () => uiFocusDetail('#rkDetail'));
  });
}
