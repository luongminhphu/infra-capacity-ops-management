'use strict';
/* Trung tâm dữ liệu → Tổng quan, Giữ chỗ (DX-1) and Đối tác. Read-only views over the two existing reports: api.racks.listRacks
   (every site, so unplaced / omeMissing are filled) and api.dcAssets.listAssets. Every number comes from the backend's
   kpis / summary — nothing is recomputed here. Edits stay on Sơ đồ & tủ / Thiết bị. */

const dcimState = { racks: null, assets: null, error: null };

async function dcimLoad(withAssets) {
  try {
    [dcimState.racks, dcimState.assets] = await Promise.all([api.racks.listRacks(), withAssets ? api.dcAssets.listAssets() : null]);
    dcimState.error = null;
  } catch (err) { dcimState.error = err.message; }
}

const dcimDate = (iso) => uiVnDate(String(iso).slice(0, 10)) || '—';

async function dcimMount(sel, withAssets, render) {
  const mount = $(sel);
  if (!mount) return;
  mount.onclick = async (e) => {
    if (e.target.closest('[data-dcim-partner-add]')) { dcimAddPartner(); return; }
    if (e.target.closest('[data-dcim-hold-add]')) { dcimHoldForm(null); return; }
    const row = !e.target.closest('a') && e.target.closest('tr[data-partner],tr[data-hold]');
    if (row && uiCanEdit('dcim')) { row.dataset.partner ? dcimEditPartner(Number(row.dataset.partner)) : dcimHoldForm(Number(row.dataset.hold)); return; }
    if (e.target.closest('[data-dcim-reload]')) { mount.innerHTML = uiLoading(); await dcimLoad(withAssets); render(mount); }
  };
  mount.innerHTML = uiLoading();
  await dcimLoad(withAssets);
  render(mount);
}

/* ---------- Tổng quan ---------- */
function renderDcimView() { return dcimMount('#dcimMount', true, dcimOverview); }

function dcimOverview(mount) {
  if (dcimState.error) { mount.innerHTML = uiError(dcimState.error, 'data-dcim-reload'); return; }
  const d = dcimState.racks, k = d.kpis, s = dcimState.assets.summary, limit = Math.round(dcimState.assets.limitMonths / 12);
  const assetLv = s.level || 'ok';      // dc_assets.fleet_level: same verdict level as the Thiết bị tab
  const level = uiWorst(d.worst || 'ok', k.hwFaults ? d.hwWorst : 'ok', assetLv);
  const gaps = d.racks.filter(r => r.gap);      // D6: a rack that cannot be graded is not "safe"
  const watch = d.racks.filter(r => r.level !== 'ok' || r.gap || r.hw.faults.length)
    .sort((a, b) => uiLevelCmp(a.level, b.level) || !!b.gap - !!a.gap || b.hw.faults.length - a.hw.faults.length || (b.pctU ?? 0) - (a.pctU ?? 0));
  const todo = [
    k.unplaced && [`${fmtInt(k.unplaced)} thiết bị đang dùng chưa đặt vào tủ`, navLink('assets-racks', 'inline-link', 'Đặt ở Sơ đồ & tủ')],
    k.omeMissing && [`${fmtInt(k.omeMissing)} máy Dell OME chưa có trong danh sách thiết bị`, '<a class="inline-link" href="#/dcim/racks?open=ome">Tạo thiết bị</a>'],
    k.expiring && [`${fmtInt(k.expiring)} chỗ giữ quá hạn hoặc sắp hết hạn`, navLink('dcim-holds', 'inline-link', 'Xem Giữ chỗ')],
    k.powerMissing && [`${fmtInt(k.powerMissing)} thiết bị trên tủ chưa rõ công suất`, navLink('assets-racks', 'inline-link', 'Khai công suất')],
    s.hwNone && [`${fmtInt(s.hwNone)} thiết bị chưa ghép bảo hành phần cứng với Opex`, navLink('dc-assets', 'inline-link', 'Mở Thiết bị')],
  ].filter(Boolean);
  const points = [
    k.high && [d.worst, `${watch[0].name} ${uiLevelWord(watch[0].level)}: ${watch[0].why}${k.high > 1 ? `; ${fmtInt(k.high - 1)} tủ khác cũng cần theo dõi` : ''}.`],
    k.hwFaults && [d.hwWorst, `${fmtInt(k.hwFaults)} máy trên tủ lỗi phần cứng theo Dell OME.`],
    s.ge5 && [uiAgedStatus(s).cls, `${fmtInt(s.ge5)} thiết bị dùng từ ${limit} năm, ${fmtInt(s.crit)} không còn bảo hành phần cứng.`],
    s.warn && ['warn', `${fmtInt(s.warn)} thiết bị sắp đủ ${limit} năm hoặc sắp hết bảo hành / license.`],
    s.noData && ['warn', `${fmtInt(s.noData)} thiết bị chưa có ngày đưa vào dùng, nên chưa đánh giá được vòng đời.`],      // same note as the Thiết bị verdict
  ].filter(Boolean).sort((a, b) => uiLevelCmp(a[0], b[0])).map(p => p[1]);      // worst first: it is the sentence, the rest are points
  const empty = !k.racks && !s.total, lead = level === 'ok' ? null : points.shift();
  const gapText = gaps.length ? `${gaps[0].name} chưa đủ dữ liệu: ${gaps[0].why}${gaps.length > 1 ? `; ${fmtInt(gaps.length - 1)} tủ khác cũng thiếu` : ''}.` : '';
  const unknown = empty || (level === 'ok' && gaps.length);
  if (gapText && !unknown) points.push(gapText);
  const top = k.high ? watch[0] : gaps[0];
  const go = top ? `<a class="btn btn-secondary btn-sm" href="${uiRackHref(top.id)}">Mở tủ ${esc(top.name)}</a>` : '';
  const meta = `${fmtInt(k.racks)} tủ · ${fmtInt(s.total)} thiết bị đang dùng · mọi site`;
  const verdict = unknown
    ? uiVerdictBand('na', `${uiPill('na', 'Chưa đủ dữ liệu')}<span>${esc(meta)}</span>`, esc(empty ? 'Chưa có tủ hay thiết bị nào.' : gapText),
      `${uiVerdictPoints(points)}${go ? `<div class="verdict-decision">${go}</div>` : ''}`, 'Kết luận trung tâm dữ liệu')
    : uiVerdict(level, meta, lead || 'Tủ, phần cứng và vòng đời thiết bị đều trong ngưỡng.', points, 'Kết luận trung tâm dữ liệu', go);
  const kpis = uiKpiStrip([
    { label: 'U đã dùng', valueHtml: `${fmtInt(k.usedU)}<small>/ ${fmtInt(k.totalU)} U</small>`, subHtml: `${k.partners ? `Đối tác dùng ${fmtInt(k.partnerU)} U · ` : ''}${fmtInt(k.freeU)} U trống · ${fmtInt(k.strandedU)} U còn nhưng hết điện` },
    { label: 'Công suất', tip: 'Tổng công suất thiết bị trên mọi tủ: khai tay, không thì số đo qua Dell OME.', valueHtml: `${fmtInt(k.totalW)}<small>W</small>`,
      subHtml: `${k.partners ? `Đối tác ${fmtInt(k.partnerW)} W · ` : ''}${k.powerMissing ? `Thiếu số của ${fmtInt(k.powerMissing)} thiết bị: số thật cao hơn` : 'Đủ số mọi thiết bị'}` },
    { label: 'Nhiệt toả ra', valueHtml: `${fmtInt(k.btuH)}<small>BTU/h</small>`, subHtml: k.powerMissing ? 'Thiếu số như công suất' : 'Từ tổng công suất' },
    uiAgedCell(s, limit),
    { label: 'Bảo hành phần cứng', valueHtml: `${fmtInt(s.hwExpired)}<small>hết hạn</small>`, subHtml: `${fmtInt(s.hwNone)} chưa ghép Opex · ${fmtInt(s.hwActive)} còn hạn` },
    { label: 'Máy lỗi phần cứng trên tủ', tip: 'Máy đã đặt vào tủ mà Dell OME báo linh kiện hỏng, ổ đĩa dự báo hỏng hoặc trạng thái CẢNH BÁO trở lên. Mọi máy OME xem ở tab Máy chủ.',
      valueHtml: `${fmtInt(k.hwFaults)}<small>máy</small>`, subHtml: navLink('hardware', 'inline-link', 'Mở Máy chủ'), status: k.hwFaults ? { cls: d.hwWorst, text: UI_LEVELS[d.hwWorst][1] } : null },
  ]);
  const all = [...watch, ...d.racks.filter(r => !watch.includes(r)).sort((a, b) => Math.max(b.pctU ?? 0, b.pctPower ?? 0) - Math.max(a.pctU ?? 0, a.pctPower ?? 0))];
  const use = (text, pct, r) => `<div class="meter-cell"><span>${text}</span>${pct == null ? '' : uiMeter(pct, [r.warnPct])}</div>`;
  const rackRows = all.slice(0, 12).map(r => `<tr><td><a class="inline-link" href="${uiRackHref(r.id)}">${esc(r.name)}</a><span class="muted-sub">${esc(r.place)}</span></td>
      <td data-label="Mức">${uiPill(r.levelTone, r.levelText)}</td><td data-label="Lý do">${esc(r.why || '—')}</td><td class="num" data-label="U dùng">${use(`${fmtInt(r.usedU)} / ${fmtInt(r.uCount)}`, r.pctU, r)}</td><td class="num" data-label="Công suất">${use(r.pctPower == null ? 'chưa đủ số' : `${fmtNum(r.pctPower, 1)} %`, r.pctPower, r)}</td>
      <td data-label="Máy lỗi phần cứng">${r.hw.faults.length ? `<div>${uiLevelPill(uiWorst('ok', ...r.hw.faults.map(f => f.level)))}<span class="muted-sub">${esc(r.hw.faults.map(f => `${f.name} ${f.uText}`).join(', '))}</span></div>` : '—'}</td></tr>`).join('');
  mount.innerHTML = `${verdict}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">${watch.length ? `${fmtInt(watch.length)} / ${fmtInt(d.racks.length)} tủ cần chú ý` : 'Mức dùng từng tủ'}</div>
      <p class="panel-sub">Tủ cần chú ý (từ mức theo dõi, chưa đủ dữ liệu, hoặc có máy lỗi phần cứng) đứng trước. Vạch đứng: ngưỡng theo dõi của tủ; điện hai nhánh tính theo nhánh nặng nhất.</p>
      ${rackRows ? `<div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Tủ</th><th>Mức</th><th>Lý do</th><th class="num">U dùng</th><th class="num">Công suất</th><th>Máy lỗi phần cứng</th></tr></thead>
        <tbody>${rackRows}</tbody></table></div>${all.length > 12 ? `<p class="muted-sub">Còn ${fmtInt(all.length - 12)} tủ — ${navLink('assets-racks', 'inline-link', 'xem Sơ đồ & tủ')}.</p>` : ''}`
        : uiEmpty('Chưa có tủ nào.')}</section>
    ${kpis}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Việc cần làm</div>
      ${todo.length ? `<ul class="dcim-todo">${todo.map(([t, a]) => `<li><span>${esc(t)}</span>${a}</li>`).join('')}</ul>` : uiEmpty('Không có việc tồn đọng.')}</section>`;
  refreshIcons();
}

/* ---------- Đối tác ---------- */
async function renderDcimPartnersView() { await dcimMount('#dcimPartnersMount', false, dcimPartners); }

function dcimPartners(mount) {
  if (dcimState.error) { mount.innerHTML = uiError(dcimState.error, 'data-dcim-reload'); return; }
  const k = dcimState.racks.kpis;
  const rows = dcimState.racks.racks.flatMap(r => r.devices.filter(x => x.kind === 'partner').map(x => ({ ...x, rack: r })))
    .sort((a, b) => (a.partner || '').localeCompare(b.partner || '', 'vi') || a.rack.name.localeCompare(b.rack.name, 'vi') || a.uStart - b.uStart)
    .map(x => `<tr data-partner="${esc(x.itemId)}"><td>${dcimEditName(x.partner, `Sửa thiết bị đối tác ${x.partner} ${x.label || ''}`)}</td><td data-label="Thiết bị">${esc(x.label || '—')}${x.notes ? `<span class="muted-sub">${esc(x.notes)}</span>` : ''}</td>
      <td data-label="Tủ"><a class="inline-link" href="${uiRackHref(x.rack.id)}">${esc(x.rack.name)}</a><span class="muted-sub">${esc(x.rack.place)}</span></td>
      <td data-label="U">${esc(x.uText)}</td><td class="num" data-label="Công suất (W)">${x.declaredW == null ? uiTag('Chưa ghi') : fmtInt(x.powerW)}</td>
      <td data-label="Nhánh">${esc({ AB: 'A+B' }[x.feed] || x.feed || '—')}</td><td class="num" data-label="Khối lượng (kg)">${x.weightKg == null ? '—' : fmtInt(x.weightKg)}</td></tr>`).join('');
  const over = dcimState.racks.racks.filter(r => r.powerLevel && r.powerLevel !== 'ok' && r.devices.some(x => x.kind === 'partner')).sort((a, b) => uiLevelCmp(a.powerLevel, b.powerLevel));      // recorded watts are no use if the rack cannot carry them
  mount.innerHTML = `${uiVerdict(!k.partners ? 'na' : over.length ? uiWorst(over[0].powerLevel, k.partnerNoPower ? 'warn' : 'ok') : k.partnerNoPower ? 'warn' : 'ok', `${fmtInt(k.partners)} thiết bị đối tác · mọi site`,
      !k.partners ? 'Chưa có thiết bị đối tác nào trong tủ.' : over.length ? `${over[0].name} ${uiLevelWord(over[0].powerLevel)} về điện (${uiNumber(over[0].pctPower)} %)${over.length > 1 ? ` và ${fmtInt(over.length - 1)} tủ khác` : ''}.` : k.partnerNoPower ? `${fmtInt(k.partnerNoPower)} thiết bị chưa ghi công suất, đang tính 0 W.` : 'Mọi thiết bị đối tác đã ghi công suất.',
      k.partners ? [`Chiếm ${fmtInt(k.partnerU)} U, ${fmtInt(k.partnerW)} W trong tủ.`] : [], 'Kết luận thiết bị đối tác')}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Thiết bị đối tác trên các tủ</div>
      <p class="panel-sub">Máy của bên thứ ba, không tính vào danh mục tài sản của tổ chức.${uiCanEdit('dcim') ? ' Bấm dòng để sửa hoặc xoá.' : ''}</p></div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-dcim-reload><i data-lucide="refresh-cw"></i>Tải lại</button>
        ${uiCanEdit('dcim') ? '<button class="btn btn-primary btn-sm" type="button" data-dcim-partner-add><i data-lucide="plus"></i>Thêm thiết bị đối tác</button>' : ''}</div></div>
      ${rows ? `<div class="table-scroll"><table class="data-table table-stack dcim-cards" data-ui-sort><thead><tr><th>Đối tác</th><th>Thiết bị</th><th>Tủ</th><th>U</th><th class="num">Công suất (W)</th><th>Nhánh</th><th class="num">Khối lượng (kg)</th></tr></thead>
        <tbody>${rows}</tbody></table></div>` : uiEmpty('Chưa có thiết bị đối tác.')}</section>`;
  refreshIcons();
}

const dcimEditName = (text, label) => (uiCanEdit('dcim') ? `<button class="link-btn" type="button" aria-label="${esc(label)}"><b>${esc(text)}</b></button>` : `<b>${esc(text)}</b>`);

/* The dialogs of Sơ đồ & tủ work on rkState: hand them the racks read here. */
async function dcimUseRacks() {
  try { await uiRequire('racks'); } catch (err) { uiFail('Chưa mở được biểu mẫu', err, dcimUseRacks); return false; }
  rkState.data = dcimState.racks;
  if (!rkRacks().length) { uiAlert('Chưa có tủ rack nào. Thêm tủ trước.'); return false; }
  rkState.sel ??= rkRacks()[0].id;
  return true;
}
/* After a write: read again, redraw this page, mark and focus the row. */
async function dcimRedraw(sel, render, rowSel) {
  rkState.data = null;      // Sơ đồ & tủ reads again on its next visit
  await dcimLoad(false);
  const mount = $(sel);
  render(mount);
  const row = rowSel && mount.querySelector(rowSel);
  if (row) { row.classList.add('is-new'); row.tabIndex = -1; row.focus(); row.scrollIntoView({ block: 'center' }); }
  else mount.querySelector('[data-dcim-hold-add], [data-dcim-partner-add]')?.focus({ preventScroll: true });      // the deleted row took the focus with it
}
const dcimPartnerSaved = (res) => dcimRedraw('#dcimPartnersMount', dcimPartners, res.id && `[data-partner="${res.id}"]`);

async function dcimEditPartner(itemId) {
  if (!await dcimUseRacks()) return;
  for (const r of rkRacks()) {
    const it = r.devices.find(x => x.itemId === itemId);
    if (it) { rkItemForm(r.id, it, it.kind, dcimPartnerSaved); return; }
  }
}
async function dcimHoldForm(id) {
  if (!await dcimUseRacks()) return;
  const r = rkRacks().find(x => x.reservations.some(h => h.id === id)), h = r && r.reservations.find(x => x.id === id);
  rkResForm(h ? r.id : null, h || null, { onSaved: () => dcimRedraw('#dcimHoldsMount', dcimHolds, h && `[data-hold="${h.id}"]`) });
}

/* The dialog of Sơ đồ & tủ, opened here; after saving the table is read again and the new row is marked. */
async function dcimAddPartner() {
  if (await dcimUseRacks()) rkItemForm(null, null, 'partner', dcimPartnerSaved);
}

/* ---------- Giữ chỗ ---------- */
async function renderDcimHoldsView() { await dcimMount('#dcimHoldsMount', false, dcimHolds); }

function dcimHolds(mount) {
  if (dcimState.error) { mount.innerHTML = uiError(dcimState.error, 'data-dcim-reload'); return; }
  const holds = dcimState.racks.racks.flatMap(r => r.reservations.map(h => ({ ...h, rack: r })))
    .sort((a, b) => Number(b.active) - Number(a.active) || String(a.until).localeCompare(String(b.until)));
  const k = dcimState.racks.kpis;
  const state = (h) => `${uiTag(h.active ? 'Còn hạn' : 'Hết hạn')}${h.overlapsDevice ? ` ${uiTag('Chồng thiết bị')}` : ''}`;      // as the rack pane
  const rows = holds.map(h => `<tr data-hold="${Number(h.id)}"><td><a class="inline-link" href="${uiRackHref(h.rack.id)}">${esc(h.rack.name)}</a><span class="muted-sub">${esc(h.rack.place)}</span></td>
      <td data-label="Dự án">${dcimEditName(h.project, `Sửa chỗ giữ ${h.project}`)}${h.holder ? `<span class="muted-sub">${esc(h.holder)}</span>` : ''}${h.notes ? `<span class="muted-sub">${esc(h.notes)}</span>` : ''}</td>
      <td data-label="U · mặt">${esc(h.uText)}</td><td class="num" data-label="Công suất (W)">${h.powerW == null ? '—' : fmtInt(h.powerW)}</td><td class="num" data-label="Khối lượng (kg)">${h.weightKg == null ? '—' : fmtInt(h.weightKg)}</td>
      <td data-label="Hạn giữ">${esc(dcimDate(h.until))}</td><td data-label="Trạng thái">${state(h)}</td></tr>`).join('');
  const clash = holds.filter(h => h.active && h.overlapsDevice).length, late = k.expiring ? `${fmtInt(k.expiring)} chỗ giữ quá hạn hoặc sắp hết hạn: gia hạn hoặc xoá.` : '';
  mount.innerHTML = `${uiVerdict(clash ? 'bad' : late ? 'warn' : 'ok', `${fmtInt(k.reservations)} chỗ giữ còn hạn · mọi site`,
      clash ? `${fmtInt(clash)} chỗ giữ chồng lên U đang có thiết bị: đổi U hoặc xoá.` : late || 'Không có chỗ giữ quá hạn hoặc sắp hết hạn.', clash && late ? [late] : [], 'Kết luận giữ chỗ')}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Chỗ giữ trên các tủ</div>
      <p class="panel-sub">U / điện giữ cho dự án sắp lắp.${uiCanEdit('dcim') ? ' Bấm dòng để sửa hoặc xoá.' : ''}</p></div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-dcim-reload><i data-lucide="refresh-cw"></i>Tải lại</button>
        ${uiCanEdit('dcim') ? '<button class="btn btn-primary btn-sm" type="button" data-dcim-hold-add><i data-lucide="plus"></i>Giữ chỗ mới</button>' : ''}</div></div>
      ${rows ? `<div class="table-scroll"><table class="data-table table-stack dcim-cards" data-ui-sort><thead><tr><th>Tủ</th><th>Dự án</th><th>U · mặt</th><th class="num">Công suất (W)</th><th class="num">Khối lượng (kg)</th><th>Hạn giữ</th><th>Trạng thái</th></tr></thead>
        <tbody>${rows}</tbody></table></div>` : uiEmpty(uiCanEdit('dcim') ? 'Chưa có chỗ giữ. Bấm “Giữ chỗ mới”.' : 'Chưa có chỗ giữ.')}</section>`;
  refreshIcons();
}
