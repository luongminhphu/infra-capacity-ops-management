'use strict';
/* Trung tâm dữ liệu → Liên thông (DX-5). Read-only view over api.dcAssets.linkage (dcim_linkage.build): coverage of each link of
   the DC device ledger, the devices missing a link with suggestions, and the running devices that are not in the ledger yet.
   Nothing is recomputed here; fixes open the existing forms (Thiết bị detail, dcForm for a new device). */

const dlState = { data: null, error: null, filter: 'any' };
const DL_CELL = { yes: ['✓', 'Có'], no: ['✗', 'Thiếu'], na: ['—', 'Không áp dụng'], unknown: ['?', 'Chưa đủ dữ liệu'] };

async function dlLoad() {
  try { dlState.data = await api.dcAssets.linkage(); dlState.error = null; } catch (err) { dlState.error = err.message; }
}

async function renderDcimLinkageView() {
  const mount = $('#dcimLinkageMount');
  if (!mount) return;
  dlState.filter = uiHashParams().get('f') || dlState.filter;
  mount.onclick = dlClick;
  mount.onchange = (e) => {
    if (e.target.id === 'dlFilter') { dlState.filter = e.target.value; dlTable(); }
    else if (e.target.dataset.dlPick) dlPickBar();
  };
  mount.innerHTML = uiLoading();
  await dlLoad();
  dlRender();
}

async function dlClick(e) {
  const t = (s) => e.target.closest(s);
  let b;
  if (t('[data-dl-reload]')) { $('#dcimLinkageMount').innerHTML = uiLoading(); await dlLoad(); dlRender(); return; }
  if ((b = t('[data-dl-filter]'))) {      // the list is below the fold: go to it
    dlState.filter = b.dataset.dlFilter; const sel = $('#dlFilter'); if (sel) sel.value = dlState.filter; dlTable();
    const head = $('#dlHead'); head.scrollIntoView({ block: 'start' }); head.focus({ preventScroll: true }); return;
  }
  if (t('[data-dl-xlsx]')) return api.dcAssets.linkageXlsx.download({}, 'ICO_Lien_thong_thiet_bi.xlsx');
  if ((b = t('[data-dl-create]'))) {
    const u = dlState.data.unregistered[Number(b.dataset.dlCreate)];
    await uiRequire('dcassets');
    await dcCreate({ category: dlCategory(u), model: u.model || '', serial: u.serial, deviceId: u.name || '', qty: 1, removed: false },
      async () => { await dlLoad(); dlRender(); });
  }
  if (t('[data-dl-lot]')) {      // the ticked serials go to "Nhận theo lô", filled in
    const picked = dlPicked();
    await uiRequire('dcassets');
    await dcReceive(null, async () => { await dlLoad(); dlRender(); },
      { category: dlCategory(picked[0]), model: picked[0].model || '', rows: picked.map(u => `${u.serial}; ${u.name || ''}`).join('\n') });
  }
}

const dlCategory = (u) => (u.refType === 'storage_controller' ? 'storage' : u.refType === 'zbx_device' ? 'network' : 'server');
const dlPicked = () => $$('[data-dl-pick]:checked').map(c => dlState.data.unregistered[Number(c.dataset.dlPick)]);
/* One lot = one model: say why the button is off instead of letting the form refuse later. */
function dlPickBar() {
  const picked = dlPicked(), mixed = new Set(picked.map(u => `${dlCategory(u)}|${u.model || ''}`)).size > 1;
  $('#dlLot').innerHTML = picked.length ? `<button class="btn btn-primary btn-sm" type="button" data-dl-lot${mixed ? ' disabled' : ''}>Tạo ${fmtInt(picked.length)} thiết bị theo lô</button>
    ${mixed ? '<span class="muted-sub">Một lô chỉ gồm máy cùng model: bỏ bớt dòng khác model.</span>' : ''}`
    : '<span class="muted-sub">Tích nhiều serial cùng model để tạo một lần.</span>';
}

function dlCell(state, title) {
  const [g, word] = DL_CELL[state] || DL_CELL.unknown;
  return `<td class="dl-cell dl-${esc(state)}" data-label="${esc(title || '')}" title="${esc(title ? `${title}: ${word}` : word)}"><span><span aria-hidden="true">${g}</span> <span class="sr-only dl-word">${esc(word)}</span></span></td>`;
}

function dlRender() {
  const mount = $('#dcimLinkageMount');
  if (!mount) return;
  if (dlState.error) { mount.innerHTML = uiError(dlState.error, 'data-dl-reload'); return; }
  const d = dlState.data;
  const top = d.topMissing.map(m => `${m.label}: thiếu ${fmtInt(m.missing)}`);
  const verdict = uiVerdictBand('info', `<span>${fmtInt(d.total)} dòng thiết bị đang dùng · mọi site</span>`,
    esc(d.verdict),
    uiVerdictPoints(top.length ? [`Thiếu nhiều nhất — ${top.join(' · ')}.`, ...d.notes] : d.notes), 'Kết luận liên thông');
  const cover = d.coverage.map(c => {
    const miss = c.applicable - c.yes;
    return `<tr><th scope="row">${esc(c.label)}</th><td class="num" data-label="Có / áp dụng">${fmtInt(c.yes)} / ${fmtInt(c.applicable)}</td>
      <td class="dl-bar" data-label="Độ phủ">${c.pct == null ? '—' : `<span><span class="bar dl-meter" aria-hidden="true"><span style="width:${Math.min(100, Math.max(0, c.pct))}%"></span></span><span class="num">${fmtNum(c.pct, 1)}\u00a0%</span></span>`}</td>
      <td class="num" data-label="Thiếu">${miss ? `<button class="btn btn-ghost btn-sm" type="button" data-dl-filter="${esc(c.key)}">Thiếu ${fmtInt(miss)}</button>` : '—'}</td></tr>`;
  }).join('');
  mount.innerHTML = `${verdict}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Độ phủ từng liên kết</div>
      <p class="panel-sub">Chỉ đếm dòng mà liên kết áp dụng (vd Dell OME chỉ cho máy chủ Dell). Opex bảo hành chỉ người xem Chi phí thấy và không tính vào “đủ”.</p>
      <div class="table-scroll"><table class="data-table dl-cover" data-ui-sort><thead><tr><th>Liên kết</th><th class="num">Có / áp dụng</th><th>Độ phủ</th><th class="num">Thiếu</th></tr></thead>
        <tbody>${cover}</tbody></table></div></section>
    <section class="panel"><div class="panel-title" id="dlHead" tabindex="-1" role="heading" aria-level="2">Thiết bị thiếu liên kết <span class="muted-sub sr-inline" id="dlCount" role="status"></span></div>
      <div class="toolbar dl-toolbar"><label class="field"><span>Lọc</span><select id="dlFilter">
        <option value="any">Thiếu bất kỳ</option>${d.coverage.map(c => `<option value="${esc(c.key)}">Thiếu ${esc(c.label)}</option>`).join('')}</select></label>
        ${uiXlsxButton('data-dl-xlsx')}</div>
      <div id="dlTable"></div></section>
    ${dlUnregistered(d)}`;
  if (dlState.filter !== 'any' && !d.columns.includes(dlState.filter)) dlState.filter = 'any';
  $('#dlFilter').value = dlState.filter;
  dlTable();
  if ($('#dlLot')) dlPickBar();
  uiPhoneRows(mount.querySelector('[data-dl-new]'), 8);
  refreshIcons();
}

function dlTable() {
  const box = $('#dlTable');
  if (!box) return;
  const d = dlState.data, f = dlState.filter, cols = d.columns;
  if (!$('#viewDcimLinkage').classList.contains('hidden')) uiSetHashParams({ f: f === 'any' ? '' : f });
  const rows = d.rows.filter(r => f === 'any' || r.links[f] === 'no');
  $('#dlCount').textContent = `${fmtInt(rows.length)} thiết bị`;
  if (!rows.length) { box.innerHTML = uiEmpty(f === 'any' ? 'Mọi dòng thiết bị đã đủ liên kết.' : 'Không có thiết bị thiếu liên kết này.'); return; }
  const label = Object.fromEntries(d.coverage.map(c => [c.key, c.label]));
  const owner = (o) => o.state === 'unknown' ? 'Chưa đủ dữ liệu' : o.vms ? `${fmtInt(o.vmsWithSystem)}/${fmtInt(o.vms)} VM có hệ thống${o.systems.length ? ` · ${o.systems.join(', ')}${o.systemsTotal > o.systems.length ? '…' : ''}` : ''}` : '';
  box.innerHTML = `<p class="muted-sub">${Object.values(DL_CELL).map(([g, w]) => `${g} ${esc(w.toLowerCase())}`).join(' · ')}</p><div class="table-scroll"><table class="data-table dl-table table-stack" data-ui-sort><thead><tr><th>Thiết bị</th><th>Gợi ý</th>${cols.map(k => `<th class="dl-cell">${esc(label[k] || k)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(r => { const own = owner(r.owner); return `<tr><td class="wrap"><a class="inline-link" href="#/dcim/devices?id=${Number(r.id)}">${esc(r.name || r.serial || `#${r.id}`)}</a>
        <span class="muted-sub">${esc([r.categoryLabel, r.brand, r.model, r.serial ? `SN ${r.serial}` : '', r.qty > 1 ? `SL ${r.qty}` : '', r.site, r.rack].filter(Boolean).join(' · '))}</span>
        ${own ? `<span class="muted-sub">${esc(own)}</span>` : ''}${r.opexCode ? `<span class="muted-sub">Opex ${esc(r.opexCode)}</span>` : ''}</td>
      <td class="wrap" data-label="Gợi ý">${r.suggestions.length ? `<ul class="dl-tips">${r.suggestions.map(s => `<li>${esc(s)}</li>`).join('')}</ul>` : '—'}</td>
      ${cols.map(k => dlCell(r.links[k], label[k])).join('')}</tr>`; }).join('')}</tbody></table></div>
    <p class="muted-sub">${fmtInt(rows.length)} dòng. Bấm tên thiết bị để mở và sửa ở trang Thiết bị.</p>`;
  uiPhoneRows(box.querySelector('table'), 5);
}

function dlUnregistered(d) {
  const admin = uiIsAdmin();
  // the "Tạo thiết bị" button already says "add it to the register": keep only the other hints
  const tip = (u) => (admin && u.refType !== 'storage_controller' ? '' : u.hint);
  const tips = d.unregistered.some(tip);
  const body = !d.s01Enabled ? uiNote('Quy tắc đối soát S01 đang tắt — bật ở Cài đặt → Đối soát & mô phỏng để thấy danh sách này.')
    : !d.unregistered.length ? uiEmpty('Mọi thiết bị đang chạy đã có trong danh mục.')
    : `<div class="table-scroll"><table class="data-table table-stack" data-dl-new data-ui-sort><thead><tr><th>Serial</th><th>Tên / model</th>${tips ? '<th>Gợi ý</th>' : ''}${admin ? '<th data-nosort><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead>
      <tbody>${d.unregistered.map((u, i) => `<tr><td class="mono">${admin ? `<label class="dl-pick"><input type="checkbox" data-dl-pick="${i}"> ${esc(u.serial)}</label>` : esc(u.serial)}</td><td data-label="Tên / model">${esc([u.name, u.model].filter(Boolean).join(' · ') || '—')}</td>
        ${tips ? `<td${tip(u) ? ' data-label="Gợi ý"' : ''}>${esc(tip(u))}</td>` : ''}${admin ? `<td class="stack-actions"><button class="btn btn-secondary btn-sm" type="button" data-dl-create="${i}">Tạo thiết bị</button></td>` : ''}</tr>`).join('')}</tbody></table></div>`;
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Đang chạy nhưng chưa có trong danh mục</div>
    <p class="panel-sub">Serial thấy ở vCenter / OME / storage mà danh mục thiết bị chưa có (đối soát ${xcRuleLink('S01')}).</p>${admin && d.s01Enabled && d.unregistered.length ? '<div class="dc-bulk" id="dlLot" role="status"></div>' : ''}${body}</section>`;
}
