/* =========================================================
   Kiểm kê → Rack & điện (N5): U đã dùng / khối trống, công suất so với kW dùng được, 4 mức; đặt thiết bị vào rack,
   tìm rack còn chỗ cho một máy mới, máy OME chưa có trong danh sách thiết bị DC.
   Data: api.racks.listRacks / fit (one dict also behind the PDF and the Excel); writes are admin only.
   ========================================================= */
const rkState = { data: null, sel: null, error: null, warn: [], fit: null, fitIn: { u: '2', w: '500' } };
const RK_CAT = { server: 'Máy chủ', storage: 'Lưu trữ', network: 'Mạng', other: 'Khác' };

async function rkLoad() {
  rkState.fit = null;                              // any reload follows a write (or a page visit): the old fit answer is stale
  try { rkState.data = await api.racks.listRacks(); rkState.error = null; } catch (err) { rkState.error = err.message; }
}

async function renderRacksView() {
  const mount = $('#racksMount');
  if (!mount) return;
  rkBind(mount);
  if (!rkState.data) mount.innerHTML = uiLoading();
  await rkLoad();
  const id = new URLSearchParams(location.hash.split('?')[1] || '').get('id');
  if (id) rkState.sel = Number(id);
  rkRender(!!id);
}

const rkRacks = () => rkState.data.racks;
const rkPct = (v) => (v === null || v === undefined ? '—' : `${fmtNum(v, 1)} %`);

function rkPowerBadge(r) {
  if (r.powerStatus === 'none') return uiTag('Chưa khai kW');
  if (r.powerStatus === 'insufficient') return uiTag(`Thiếu ${fmtInt(r.missingPower)} thiết bị`, 'Rack có thiết bị chưa rõ công suất nên chưa chấm mức công suất');
  return '';
}

const rkBar = (pct, label) => `<span class="rk-bar" role="img" aria-label="${esc(`${label}: ${pct === null ? 'chưa đủ dữ liệu' : rkPct(pct)}`)}"><i style="width:${pct === null ? 0 : Math.min(pct, 100).toFixed(1)}%"></i></span>`;

function rkKpis(d) {
  const k = d.kpis;
  return uiKpiStrip([
    { label: 'Rack', valueHtml: `${fmtInt(k.racks)}<small>rack</small>`, subHtml: `${fmtInt(k.freeU)} U trống` },
    { label: 'Rack từ THEO DÕI', valueHtml: `${fmtInt(k.high)}<small>rack</small>`, subHtml: 'Mức U hoặc công suất', status: k.high ? { cls: d.worst, text: UI_LEVELS[d.worst][1] } : null },
    { label: 'Thiết bị chưa đặt rack', valueHtml: `${fmtInt(k.unplaced)}<small>thiết bị</small>`, subHtml: 'Đang dùng, chưa có vị trí' },
    { label: 'Máy OME chưa có trong danh sách DC', valueHtml: `${fmtInt(k.omeMissing)}<small>máy</small>`, subHtml: 'Ghép theo service tag' },
  ]);
}

/* deep: a ?id= link opens the rack (phones: the sheet). */
function rkRender(deep) {
  const mount = $('#racksMount');
  if (!mount) return;
  const keep = uiSheetKeep(mount);
  if (rkState.error) { mount.innerHTML = uiError(rkState.error, 'data-rk-reload'); return; }
  const d = rkState.data, admin = uiIsAdmin();
  const racks = rkRacks().slice().sort((a, b) => (UI_LEVEL_RANK[a.level] ?? 9) - (UI_LEVEL_RANK[b.level] ?? 9) || (b.pctU ?? 0) - (a.pctU ?? 0));      // worst first: the wide screen opens it
  if (!racks.some(r => r.id === rkState.sel)) rkState.sel = racks.length && uiWide() ? racks[0].id : null;
  const rows = racks.map(r => `<li class="hm-row" role="option" id="rk-${r.id}" data-rk="${r.id}" aria-selected="${r.id === rkState.sel}">
      <span class="hm-lv lv-${esc(r.level)}" aria-hidden="true"></span>
      <span class="hm-t">${esc(r.name)}</span><span class="hm-r"><b>${esc(UI_LEVELS[r.level][1])}</b></span>
      <span class="hm-m">${r.location ? `${esc(r.location)}` : ''}
        <span class="rk-line"><span>U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}</span>${rkBar(r.pctU, 'U đã dùng')}</span>
        <span class="rk-line"><span>Điện ${r.pctPower === null ? '' : rkPct(r.pctPower)}</span>${rkBar(r.pctPower, 'Công suất')}${rkPowerBadge(r)}</span></span></li>`).join('');
  const k = d.kpis, verdict = racks.length ? uiVerdict(d.worst, `${fmtInt(k.racks)} rack · ${fmtInt(k.freeU)} U trống`,
    k.high ? `${fmtInt(k.high)} rack ở mức theo dõi trở lên (U hoặc công suất).` : 'Mọi rack còn trong ngưỡng U và công suất.',
    [...(k.unplaced ? [`${fmtInt(k.unplaced)} thiết bị đang dùng chưa có vị trí rack.`] : []), ...(k.omeMissing ? [`${fmtInt(k.omeMissing)} máy Dell OME chưa có trong danh sách thiết bị DC.`] : [])], 'Kết luận rack và điện') : '';
  mount.innerHTML = `${uiListPage({ verdict, title: 'Rack &amp; điện', sub: 'Vị trí và công suất khai tay do quản trị viên nhập; số đo công suất đọc qua Dell OME. Mức: U dùng, công suất so với kW dùng được.',
      actions: `${admin ? '<button class="btn btn-secondary btn-sm" type="button" data-rk-add><i data-lucide="plus"></i>Thêm rack</button>' : ''}
        <button class="btn btn-secondary btn-sm" type="button" data-rk-dl="reportPdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-rk-dl="reportXlsx"><i data-lucide="sheet"></i>Excel</button>
        <button class="btn btn-ghost btn-sm" type="button" data-rk-reload><i data-lucide="refresh-cw"></i>Tải lại</button>`,
      split: `<section class="hm-split hm-sheet cp-split rk-split" data-sel-param="id" aria-label="Danh sách rack">
      <div class="hm-list">${rows ? `<ul class="hm-rows" id="rkList" role="listbox" tabindex="0" aria-label="Rack">${rows}</ul>`
        : uiEmpty(admin ? 'Chưa có rack. Bấm “Thêm rack” để khai rack đầu tiên.' : 'Chưa có rack. Quản trị viên khai rack trước.')}
        <p class="hm-hint"><span>${fmtInt(racks.length)} rack</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
      <div class="hm-detail" id="rkDetail" aria-live="polite">${rows ? uiEmpty('Chọn một rack ở danh sách bên trái.') : ''}</div>
    </section>` })}
    ${rkKpis(d)}${rkFitHtml()}${rkOmeHtml(d, admin)}`;
  refreshIcons();
  keep();
  if (rkState.sel !== null) { rkDetail(deep); if (deep && uiSheetMode()) uiSheet(mount.querySelector('.hm-split'), true); }
}

function rkDetail(open) {
  const r = rkRacks().find(x => x.id === rkState.sel), box = $('#rkDetail');
  if (!r || !box) return;
  uiListSelect('#rkList', 'rk', r.id, false);
  uiSelHash({ id: String(r.id) }, open);
  const admin = uiIsAdmin();
  const free = r.freeBlocks.length ? r.freeBlocks.map(b => b.size > 1 ? `U${b.from}–${b.to}` : `U${b.from}`).join(', ') : 'không còn';
  const kw = r.powerKw ? `${fmtNum(r.powerKw, 1)} kW` : 'chưa khai';
  const power = r.powerStatus === 'ok'
    ? { valueHtml: `${fmtInt(r.totalW)}<small>W</small>`, subHtml: `${rkPct(r.pctPower)} của ${esc(kw)} dùng được`, status: { cls: r.powerLevel, text: UI_LEVELS[r.powerLevel][1] } }
    : { valueHtml: `${fmtInt(r.totalW)}<small>W</small>`, subHtml: r.powerStatus === 'none' ? 'Chưa khai kW dùng được' : `Thiếu số của ${fmtInt(r.missingPower)} thiết bị: chưa chấm mức` };
  const devs = [...r.devices].sort((a, b) => (a.uStart || 0) - (b.uStart || 0));
  const trs = devs.map(x => `<tr><td><b>${esc(x.name)}</b>${x.note ? `<span class="muted-sub">${esc(x.note)}</span>` : ''}</td><td>${esc(RK_CAT[x.category] || x.category || '—')}</td>
      <td class="num">${esc(x.uText)}</td><td class="num">${x.uHeight == null ? '—' : fmtInt(x.uHeight)}</td>
      <td class="num">${x.powerW == null ? '—' : fmtInt(x.powerW)}<span class="muted-sub">${esc(x.powerSourceText)}</span></td>
      <td class="num">${['currentW', 'avgW', 'peakW'].map(f => x[f] == null ? '—' : fmtInt(x[f])).join(' / ')}</td>
      ${admin ? `<td><button class="btn btn-ghost btn-sm" type="button" data-rk-edit="${x.id}" aria-label="${esc(`Sửa vị trí ${x.name}`)}"><i data-lucide="pencil"></i></button></td>` : ''}</tr>`).join('');
  box.innerHTML = `${uiSheetBar('data-rk-back', 'Về danh sách rack')}
    <div class="rk-head"><div><h3 class="rk-name">${esc(r.name)}</h3><p class="muted-sub">${esc([r.location, r.notes].filter(Boolean).join(' · ') || 'Chưa ghi vị trí')}</p></div>
      <div class="rk-actions">${uiPill(r.level, UI_LEVELS[r.level][1])}${admin ? `<button class="btn btn-secondary btn-sm" type="button" data-rk-place-in="${r.id}"><i data-lucide="plus"></i>Đặt thiết bị</button>
        <button class="btn btn-secondary btn-sm" type="button" data-rk-edit-rack="${r.id}"><i data-lucide="pencil"></i>Sửa rack</button>
        <button class="btn btn-ghost btn-sm" type="button" data-rk-del="${r.id}"><i data-lucide="trash-2"></i>Xoá rack</button>` : ''}</div></div>
    ${rkState.warn.length ? uiNote(rkState.warn.join(' '), 'warn') : ''}
    ${uiKpiStrip([
      { label: 'U đã dùng', valueHtml: `${fmtInt(r.usedU)}<small>/ ${fmtInt(r.uCount)} U</small>`, subHtml: `${rkPct(r.pctU)} · còn ${fmtInt(r.uCount - r.usedU)} U`, status: r.uLevel !== 'ok' ? { cls: r.uLevel, text: UI_LEVELS[r.uLevel][1] } : null },
      { label: 'Khối trống lớn nhất', valueHtml: `${fmtInt(r.largestFree)}<small>U liền</small>`, subHtml: `Khối trống: ${free}` },
      { label: 'Công suất', tip: 'Tổng công suất từng thiết bị: số khai tay nếu có, không thì số đo qua OME (đỉnh nếu cửa sổ đo ≤ 35 ngày, ngoài ra trung bình).', ...power },
      { label: 'Trần định mức PSU', tip: 'Cộng định mức nguồn của các máy. Chỉ để tham khảo: không dùng để chấm mức.', valueHtml: `${fmtInt(r.ratedSum)}<small>W</small>`, subHtml: 'Chỉ tham khảo' },
    ])}
    ${r.errors.length ? `<div class="rk-errors" role="alert"><b>Lỗi vị trí</b><ul>${r.errors.map(e => `<li>${esc(e.text)}</li>`).join('')}</ul></div>` : ''}
    ${r.needsSplit.length ? uiNote(`${fmtInt(r.needsSplit.length)} dòng có số lượng > 1 — tách dòng để đặt rack: ${r.needsSplit.map(x => `${x.name} (${x.qty})`).join(', ')}.`, 'warn') : ''}
    <div class="rk-body"><div>${rkDiagram(r, admin)}</div>
      <div class="table-scroll"><table class="data-table rk-table"><thead><tr><th>Thiết bị</th><th>Loại</th><th class="num">U</th><th class="num">Cao (U)</th><th class="num">Công suất (W)</th>
        <th class="num">Hiện tại / TB / đỉnh (W)</th>${admin ? '<th><span class="sr-only">Sửa</span></th>' : ''}</tr></thead>
        <tbody>${trs || uiEmptyRow(admin ? 7 : 6, 'Chưa đặt thiết bị.')}</tbody></table></div></div>`;
  refreshIcons();
}

/* U1 at the bottom: row = uCount - u + 1. Free U are separate cells (number shown, dimmed); a device is one block spanning its U. */
function rkDiagram(r, admin) {
  const n = r.uCount, occupied = new Set(), items = [], flat = [];
  const bad = new Set(r.errors.flatMap(e => e.deviceIds || (e.deviceId ? [e.deviceId] : [])));
  r.devices.forEach(d => {
    if (d.uStart == null || d.uHeight == null) return;
    if (d.uHeight === 0) { flat.push(d); return; }
    const from = Math.max(d.uStart, 1), to = Math.min(d.uStart + d.uHeight - 1, n);
    if (to < from) return;
    for (let u = from; u <= to; u++) occupied.add(u);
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
  const blocks = items.map(({ d, from, to, col, cl: g }) => `<${tag} class="rk-blk${bad.has(d.id) ? ' is-err' : ''}" style="grid-row:${n - to + 1} / span ${to - from + 1};grid-column:${col + 1} / ${col === g.ends.length - 1 ? -1 : col + 2}" title="${esc(`${d.name} · ${d.uText}`)}"${admin ? ` data-rk-edit="${d.id}"` : ''}>
      ${bad.has(d.id) ? '<span class="hm-lv lv-crit" aria-hidden="true"></span><span class="sr-only">Lỗi vị trí: </span>' : ''}<span class="rk-blk-t">${esc(d.name)}</span><span class="rk-blk-w">${d.powerW == null ? '' : `${fmtInt(d.powerW)} W`}</span></${admin ? 'button' : 'div'}>`);
  const cells = [];
  for (let u = 1; u <= n; u++) if (!occupied.has(u)) cells.push(`<div class="rk-free" style="grid-row:${n - u + 1}"></div>`);
  const ruler = Array.from({ length: n }, (_, i) => `<span class="rk-un" style="grid-row:${i + 1}">${n - i}</span>`).join('');
  return `<div class="rk-diagram" role="group" aria-label="${esc(`Sơ đồ rack ${r.name}, U1 ở dưới`)}"><div class="rk-ruler" style="grid-template-rows:repeat(${n},var(--rk-u))" aria-hidden="true">${ruler}</div>
    <div class="rk-grid" style="grid-template-rows:repeat(${n},var(--rk-u));grid-template-columns:repeat(${cols},minmax(0,1fr))">${cells.join('')}${blocks.join('')}</div></div>
    ${flat.length ? `<p class="muted-sub rk-flat">Không chiếm U: ${flat.map(d => esc(d.name)).join(', ')}</p>` : ''}`;
}

function rkFitHtml() {
  const f = rkState.fit, i = rkState.fitIn;
  const item = (x, extra) => `<li><b>${esc(x.name)}</b>${x.location ? ` · ${esc(x.location)}` : ''} · ${fmtInt(x.largestFree)} U trống liền<span class="muted-sub">${extra}</span></li>`;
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

function rkRackForm(r) {
  uiPanelDialog(r ? `Sửa rack — ${esc(r.name)}` : 'Thêm rack', `<div class="form-grid-aligned">
      ${rkField('rkfName', 'Tên rack', r && r.name, 'maxlength="64" required')}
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
    $('#rkfSave').disabled = true;
    try {
      const res = await (r ? api.racks.updateRack(r.id, { body }) : api.racks.createRack({ body }));
      rkState.warn = res.warnings || [];
      if (!r) rkState.sel = res.id;
      $('#spDialog').close();
      await rkLoad(); rkRender();
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#rkfSave').disabled = false; }
  };
}

/* Place / move one device. `dev` = a device of a rack payload (edit) or null (pick one of the unplaced list). */
async function rkPlaceForm(dev, rackId) {
  let options = '';
  if (!dev) {
    const placed = new Set(rkRacks().flatMap(r => r.devices.map(x => x.id)));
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
      ${rkField('rkpW', 'Công suất khai (W)', declared, 'type="number" min="0" max="100000" step="1"', 'Để trống nếu muốn dùng số đo qua OME.')}</div>`,
  `${dev ? '<button class="btn btn-ghost btn-sm" type="button" id="rkpClear">Bỏ khỏi rack</button>' : ''}<span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="rkpSave">Lưu</button>`);
  const send = async (body) => {
    const id = dev ? dev.id : Number($('#rkpDev').value);
    try {
      const res = await api.racks.place(id, { body });
      rkState.warn = res.warnings || [];
      $('#spDialog').close();
      await rkLoad(); rkRender();
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
  $('#rkpSave').onclick = () => {
    const w = $('#rkpW').value.trim();
    const body = { rackId: Number($('#rkpRack').value), uStart: $('#rkpStart').value, uHeight: $('#rkpH').value };
    if (!dev || w !== String(declared ?? '')) body.powerW = w === '' ? null : Number(w);      // editing: only a changed box overwrites the declared power; picking from the list: always sent (empty = null)
    return send(body);
  };
  if (dev) $('#rkpClear').onclick = () => send({ rackId: null });
}

async function rkRunFit() {
  const u = Number($('#rkU').value), w = Number($('#rkW').value);
  rkState.fitIn = { u: String($('#rkU').value), w: String($('#rkW').value) };
  if (!(u >= 1 && u <= 60) || !(w >= 1 && w <= 20000)) { uiSetStatus('#rkFitMsg', 'Số U từ 1 đến 60, công suất từ 1 đến 20.000 W.', 'error'); return; }
  try { rkState.fit = await api.racks.fit({ query: { u, w } }); } catch (err) { uiSetStatus('#rkFitMsg', err.message, 'error'); return; }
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
    if ((b = t('[data-rk-dl]'))) { api.racks[b.dataset.rkDl].download({}); return; }
    if (t('[data-rk-back]')) { uiSheet(t('.hm-split'), false); return; }
    if (t('[data-rk-add]')) { rkRackForm(null); return; }
    if ((b = t('[data-rk-edit-rack]'))) { rkRackForm(rkRacks().find(r => r.id === Number(b.dataset.rkEditRack))); return; }
    if ((b = t('[data-rk-place-in]'))) { rkPlaceForm(null, Number(b.dataset.rkPlaceIn)); return; }
    if ((b = t('[data-rk-edit]'))) {
      const r = rkRacks().find(x => x.id === rkState.sel), dev = r && r.devices.find(x => x.id === Number(b.dataset.rkEdit));
      if (dev) rkPlaceForm({ ...dev, rackId: r.id }, r.id);
      return;
    }
    if ((b = t('[data-rk-del]'))) {
      const r = rkRacks().find(x => x.id === Number(b.dataset.rkDel));
      if (!await uiConfirm(`Xoá rack ${r.name}? Thiết bị trong rack mất vị trí, công suất khai tay vẫn giữ.`, { okLabel: 'Xoá rack' })) return;
      try { await api.racks.deleteRack(r.id); rkState.sel = null; rkState.warn = []; await rkLoad(); rkRender(); } catch (err) { uiAlert(err.message); }
      return;
    }
    if ((b = t('[data-rk-create]'))) {
      const m = rkState.data.omeMissing[Number(b.dataset.rkCreate)];
      await uiRequire('dcassets');
      dcForm(null, { category: 'server', brand: 'Dell', model: m.model, serial: m.serviceTag, deviceId: m.name, qty: 1, removed: false });
      $('#spDialog').addEventListener('close', () => reload(), { once: true });
      return;
    }
    const row = t('[data-rk]');
    if (row && !t('a')) {
      rkState.sel = Number(row.dataset.rk); rkState.warn = [];
      rkDetail(true);
      if (uiSheetMode()) uiSheet($('#racksMount .hm-split'), true);
    }
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#rkList')) return;
    uiListKeys(e, 'rk', String(rkState.sel), (k) => { rkState.sel = Number(k); rkState.warn = []; rkDetail(); uiListSelect('#rkList', 'rk', k, true); }, () => uiFocusDetail('#rkDetail'));
  });
}
