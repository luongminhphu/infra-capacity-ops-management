/* =========================================================
   Kiểm kê → Rack & điện (N5): U đã dùng / khối trống, công suất so với kW dùng được, 4 mức; đặt thiết bị vào rack,
   tìm rack còn chỗ cho một máy mới, máy OME chưa có trong danh sách thiết bị DC.
   Data: api.racks.listRacks / fit (one dict also behind the PDF and the Excel); writes are admin only.
   Site filter (D9) + floor plan of one caged area (D2 / D5): rows x cols grid, each cell one rack.
   ========================================================= */
const rkState = { data: null, sel: null, error: null, warn: [], fit: null, types: null, fitIn: { u: '2', w: '500', kg: '' }, site: null, cage: null, face: 'front', lens: null, ov: null, ovErr: null, ovBusy: false, ovGen: 0, open: {} };      // open: folded blocks the user opened
const RK_KIND = { patch_panel: 'Patch Panel', odf: 'ODF', cable_mgmt: 'Quản lý cáp', blank: 'Tấm che', shelf: 'Khay', pdu: 'PDU', disk_shelf: 'Diskshelf', partner: 'Thiết bị đối tác', other: 'Khác' };
const RK_FACE = { front: 'Trước', rear: 'Sau', full: 'Cả thân' };
const RK_DEFAULT_FACE = { patch_panel: 'rear', odf: 'rear', cable_mgmt: 'rear', blank: 'front', shelf: 'full', pdu: 'rear', disk_shelf: 'full', partner: 'full', other: 'full' };
const RK_FEED = [['', 'Chưa khai'], ['A', 'A'], ['B', 'B'], ['AB', 'A+B']];
const RK_FEED_MODE = [['2n', '2N — mỗi nhánh gánh được cả tủ'], ['shared', 'Cộng tải — chia đều các nhánh']];
const RK_RED = { ok: 'Đủ dự phòng', overload: 'Mất một nhánh sẽ quá tải' };
/* DX-4 floor-plan overlay: one cell line per lens; age / warranty / incidents / owner come from api.racks.rackOverlay (loaded on demand). */
const RK_LENS = [['all', 'Tổng'], ['u', 'U'], ['power', 'Điện'], ['age', 'Tuổi'], ['warranty', 'Bảo hành'], ['incidents', 'Sự cố'], ['owner', 'Owner']];
const rkLenses = () => RK_LENS.filter(([k]) => uiCan({ incidents: 'incidents', owner: 'owners' }[k]));      // lenses the role may see
const RK_LENS_NOTE = {
  all: 'Mức tủ = tệ nhất của U, công suất và tải trọng.',
  u: 'Mức theo U đã dùng so với ngưỡng của tủ.',
  power: 'Mức theo công suất so với kW dùng được của tủ.',
  age: 'Mức theo luật tuổi của trang Thiết bị (hạn dùng, quyết định dùng tiếp / thay); số là máy già nhất và số máy đã đủ hạn.',
  warranty: 'Số máy theo bảo hành phần cứng (hợp đồng Opex ghép theo serial); mức = mức xấu nhất của các máy chưa còn bảo hành ở trang Thiết bị. Máy có quyết định không mua bảo hành không tính.',
  incidents: 'Sự cố và sự kiện đang mở trên thiết bị, máy chủ, mảng storage và host ESXi của tủ (không tính cảnh báo riêng của VM).',
  owner: 'Hệ thống có VM chạy trên máy chủ (qua máy chủ) hoặc lưu trên mảng storage (qua lưu trữ) của tủ; mức 1 là quan trọng nhất.',
};
const RK_IMPORT = { place: 'Đặt mới', move: 'Dời', same: 'Không đổi', skipped: 'Bỏ qua' };

/* rkState.site: '' = every site | 'none' | site id (string). */
const rkQuery = () => (rkState.site ? { site: rkState.site } : {});
function rkSetSite(v) { rkState.site = v; uiSetPref('rackSite', v); rkState.fit = null; }

async function rkLoad() {
  rkState.types = null;                            // templates may have changed (dialog closed / saved)
  rkState.fit = null;                              // any reload follows a write (or a page visit): the old fit answer is stale
  rkState.ov = null; rkState.ovErr = null; rkState.ovGen++;      // the overlay follows the fresh data (rkRender loads it again)
  try {
    let d;
    try { d = await api.racks.listRacks({ query: rkQuery() }); }
    catch (err) { if (err.status !== 422 || !rkState.site || rkState.site === 'none') throw err; rkSetSite(''); d = await api.racks.listRacks(); }      // a deleted site: back to all sites
    // shortcut: an older pod during a rollout sends no hw (DX-3 Gate 2 F3); drop once every pod runs DX-3
    d.racks.forEach(r => { r.hw = r.hw || { faults: [] }; });
    rkState.data = d; rkState.error = null;
  } catch (err) { rkState.error = err.message; }
}

async function renderRacksView() {
  const mount = $('#racksMount');
  if (!mount) return;
  rkBind(mount);
  if (rkState.site === null) rkState.site = String(uiPref('rackSite', ''));
  if (rkState.lens === null) { const lens = uiPref('rackLens', 'all'); rkState.lens = rkLenses().some(([k]) => k === lens) ? lens : 'all'; }
  if (!rkState.data) mount.innerHTML = uiLoading();
  await rkLoad();
  const q = new URLSearchParams(location.hash.split('?')[1] || ''), id = q.get('id'), open = q.get('open');
  if (id) rkState.sel = Number(id);
  if (rkState.site && id && rkState.data && !rkRacks().some(r => r.id === rkState.sel)) { rkState.site = ''; await rkLoad(); }      // a link to a rack outside the saved site: show all sites, keep the pref
  rkRender(!!id);
  if (open) { rkOpenFold(open); uiSetHashParams({ open: '' }); }      // once: a redraw must not scroll back to it
}

const rkRacks = () => rkState.data.racks;
const rkRackOpts = () => rkRacks().map(r => [r.id, `${r.siteCode ? `${r.siteCode} · ` : ''}${r.name} (${fmtInt(r.uCount)} U)`]);
const rkDate = (iso) => uiVnDate(String(iso).slice(0, 10)) || '—';
/* Same normalisation as the backend's shared/text.norm_text: a device model matches a template by this key. */
const rkNorm = (s) => String(s || '').normalize('NFD').replace(/đ/g, 'd').replace(/Đ/g, 'D').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
const rkPct = (v) => (v === null || v === undefined ? '—' : `${fmtNum(v, 1)} %`);

/* tip = false inside a floor cell: the cell is a <button>, an ⓘ button cannot nest in it. */
function rkPowerBadge(r, tip = true) {
  if (r.powerStatus === 'none') return uiTag('Chưa khai kW');
  if (r.powerStatus === 'insufficient') return uiTag(`Thiếu ${fmtInt(r.missingPower)} thiết bị`, tip ? 'Tủ rack có thiết bị chưa rõ công suất nên chưa chấm mức công suất' : undefined);
  return '';
}

const rkBar = (pct, label) => `<span class="rk-bar" role="img" aria-label="${esc(`${label}: ${pct === null ? 'chưa đủ dữ liệu' : rkPct(pct)}`)}"><i style="width:${pct === null ? 0 : Math.min(pct, 100).toFixed(1)}%"></i></span>`;

/* DX-3: Dell OME health, kept apart from the U / power level. Only bad / crit devices are counted (firmware behind the
   baseline alone is THEO DÕI and shows in the rack table only). */
const rkHwCount = (r) => (r.hw.faults.length ? `<span class="rk-hw"><i data-lucide="cpu" aria-hidden="true"></i><span>${fmtInt(r.hw.faults.length)} máy lỗi phần cứng</span></span>` : '');

/* A site filter hides the organisation-wide KPIs. */
const rkCut = (d) => d.site !== null;
/* Problem-only strip (DESIGN.md): "Rack" always, every other cell only when it has something to act on; the rack level is the verdict. */
function rkKpis(d) {
  const k = d.kpis;
  const hwNames = d.racks.flatMap(r => r.hw.faults.map(f => `${f.name} (${r.name} ${f.uText})`)).slice(0, 3).join(', ') + (k.hwFaults > 3 ? '…' : '');
  return uiKpiStrip([
    { label: 'Tủ rack', valueHtml: `${fmtInt(k.racks)}<small>tủ</small>`, subHtml: `${fmtInt(k.freeU)} U trống` },
    ...(rkCut(d) ? [] : [
      k.unplaced && { label: 'Thiết bị chưa đặt vào tủ', valueHtml: `${fmtInt(k.unplaced)}<small>thiết bị</small>`, subHtml: 'Đang dùng, chưa có vị trí' },
      k.omeMissing && { label: 'Máy OME chưa có trong danh sách DC', valueHtml: `${fmtInt(k.omeMissing)}<small>máy</small>`, subHtml: 'Ghép theo service tag · <button class="link-btn" type="button" data-rk-open="ome">Xem danh sách</button>' }]),
    k.hwFaults && { label: 'Máy lỗi phần cứng', tip: 'Máy có trên tủ mà Dell OME báo linh kiện hỏng, ổ đĩa dự báo hỏng hoặc trạng thái CẢNH BÁO trở lên. Không tính vào mức U / điện của tủ.',
      valueHtml: `${fmtInt(k.hwFaults)}<small>máy</small>`, subHtml: `${esc(hwNames)}<br>${d.hwAt ? `Theo OME lúc ${esc(uiDateTime(d.hwAt))}` : 'Chưa đọc được OME'}`, status: { cls: d.hwWorst, text: UI_LEVELS[d.hwWorst][1] } },
    k.strandedW && { label: 'Điện còn nhưng hết U', tip: 'Điện còn dùng được nhưng tủ hết U liền. Đã trừ chỗ giữ còn hạn.', valueHtml: `${fmtInt(k.strandedW)}<small>W</small>`, subHtml: 'Chưa dùng được cho máy mới' },
    k.strandedU && { label: 'U còn nhưng hết điện', tip: 'U còn trống nhưng tủ hết điện. Đã trừ chỗ giữ còn hạn.', valueHtml: `${fmtInt(k.strandedU)}<small>U</small>`, subHtml: 'Chưa dùng được cho máy mới' },
    k.expiring && { label: 'Chỗ giữ quá / sắp hết hạn', valueHtml: `${fmtInt(k.expiring)}<small>chỗ</small>`, subHtml: `${fmtInt(k.reservations)} chỗ còn hạn` },
  ].filter(Boolean));
}

const rkCageName = (c) => (rkState.site ? c.name : `${c.siteCode} · ${c.name}`);

/* <option> list of [value, text] pairs, val selected. */
const rkOpts = (pairs, val) => pairs.map(([v, t]) => uiOption(v, t, val ?? '')).join('');
const rkSiteOpts = () => rkState.data.sites.map(x => [x.id, `${x.code} · ${x.name}`]);

function rkSiteBar(d, admin) {
  const opts = rkOpts([['', 'Tất cả site'], ...rkSiteOpts(), ['none', 'Chưa gán site']], rkState.site);
  return `<div class="ui-listbar">${uiSelectField('rkSite', 'Site', opts)}${admin ? '<button class="btn btn-secondary btn-sm" type="button" data-rk-sites><i data-lucide="building-2"></i>Quản lý site</button>' : ''}</div>`;
}

const rkOverlayLens = (lens) => ['age', 'warranty', 'incidents', 'owner'].includes(lens);
/* Overlay data of the current site, or null (not loaded yet / failed / a lens that needs none). */
const rkOverlayOf = (lens) => (rkOverlayLens(lens) ? rkState.ov : null);

/* Called by rkRender: loads the overlay once per rkLoad (which clears it); a reply that crossed a newer rkLoad is dropped. */
async function rkLoadOverlay() {
  if (!rkOverlayLens(rkState.lens) || rkState.ov || rkState.ovErr || rkState.ovBusy) return;
  const gen = rkState.ovGen;
  rkState.ovBusy = true;
  let ov = null, err = null;
  try { ov = await api.racks.rackOverlay({ query: rkQuery() }); } catch (e) { err = e.message; }
  rkState.ovBusy = false;
  if (gen !== rkState.ovGen) return rkLoadOverlay();
  rkState.ov = ov; rkState.ovErr = err;
  if ($('#racksMount')) rkRender(false);
}

const rkLvPill = (lv) => (UI_LEVELS[lv] ? uiLevelPill(lv) : uiPill('na', '—'));
/* The rack's own mark: levelText / levelTone / why come from the backend, the same words as the PDF and the Excel. */
const rkRackPill = (r) => uiPill(r.levelTone, r.levelText);
const rkULine = (r) => `<span class="rk-line"><span>U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}</span>${rkBar(r.pctU, 'U đã dùng')}</span>`;
const rkPowerLine = (r) => `<span class="rk-line">${r.powerStatus === 'ok' ? `<span>${fmtInt(r.totalW)} W · ${rkPct(r.pctPower)}</span>${rkBar(r.pctPower, 'Công suất')}` : rkPowerBadge(r, false)}</span>`;

/* One floor cell for a lens: {html, label} (label = the screen-reader text after the rack name). */
function rkLensCell(r, lens, ov) {
  if (lens === 'all') {
    return { html: `${rkRackPill(r)}${rkULine(r)}${rkPowerLine(r)}${rkHwCount(r)}`,
      label: `mức ${r.levelText}${r.why ? ` (${r.why})` : ''}, U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}, điện ${r.powerStatus === 'ok' ? rkPct(r.pctPower) : 'chưa đủ dữ liệu'}${r.hw.faults.length ? `, ${r.hw.faults.length} máy lỗi phần cứng` : ''}` };
  }
  if (lens === 'u') return { html: `${rkLvPill(r.uLevel)}${rkULine(r)}`, label: `U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}` };
  if (lens === 'power') {
    if (r.powerStatus !== 'ok') return { html: rkPowerLine(r), label: 'công suất chưa đủ dữ liệu' };
    return { html: `${rkLvPill(r.powerLevel)}${rkPowerLine(r)}`, label: `công suất ${rkPct(r.pctPower)}` };
  }
  const o = ov && ov.racks[String(r.id)];
  if (!o) return { html: '<span class="muted-sub">—</span>', label: rkState.ovErr ? 'chưa có dữ liệu' : 'đang tải' };
  const cut = ov.truncated ? { html: uiTag('Chưa đủ dữ liệu'), label: 'chưa đủ dữ liệu, đồ thị quá lớn' } : null;      // a zero after a cut walk is no verdict
  if (lens === 'age') {
    const a = o.age;
    if (!a.n) return { html: '<span class="muted-sub">Chưa có thiết bị</span>', label: 'chưa có thiết bị' };
    const t = `Già nhất ${a.maxAgeText}`;
    return { html: `${a.level ? rkLvPill(a.level) : uiTag('Chưa đủ dữ liệu')}<span>${esc(t)}</span><span class="muted-sub">${fmtInt(a.over)}/${fmtInt(a.n)} máy đủ hạn${a.noDate ? ` · ${fmtInt(a.noDate)} thiếu ngày` : ''}</span>`,
      label: `${t}, ${a.over} máy đủ hạn` };
  }
  if (lens === 'warranty') {
    const w = o.warranty;
    if (!w.n) return { html: '<span class="muted-sub">Chưa có thiết bị</span>', label: 'chưa có thiết bị' };
    const t = `Còn ${fmtInt(w.active)}/${fmtInt(w.n)}`;
    return { html: `${w.level ? rkLvPill(w.level) : uiTag('Chưa đủ dữ liệu')}<span>${esc(t)}</span><span class="muted-sub">${[w.expired ? `${fmtInt(w.expired)} hết` : '', w.none ? `${fmtInt(w.none)} chưa ghép` : '', w.planned ? `${fmtInt(w.planned)} chưa bắt đầu` : ''].filter(Boolean).join(' · ') || 'Đủ bảo hành'}</span>`,
      label: `bảo hành còn ${w.active} trên ${w.n}, ${w.expired} hết, ${w.none} chưa ghép` };
  }
  if (lens === 'incidents') {
    const i = o.incidents;
    if (!i.count) return cut || { html: `${rkLvPill('ok')}<span class="muted-sub">Không sự cố mở</span>`, label: 'không có sự cố mở' };
    return { html: `${rkLvPill(i.level)}<span>${fmtInt(i.incidents)} sự cố · ${fmtInt(i.events)} sự kiện</span>`,
      label: `${i.incidents} sự cố, ${i.events} sự kiện đang mở` };
  }
  const w = o.owner;
  if (!w.top.length) return cut || { html: `<span class="muted-sub">${w.vms ? `${fmtInt(w.vms)} VM chưa gán hệ thống` : 'Không gánh VM'}</span>`, label: w.vms ? `${w.vms} VM chưa gán hệ thống` : 'không gánh VM' };
  const top = w.top[0];
  return { html: `${uiTag(top.criticalityLabel || `Mức ${top.criticality}`)}<span class="rk-own">${esc(top.code)} · ${esc(top.name)}</span>
      <span class="muted-sub">${fmtInt(w.systemsServer)} qua máy chủ · ${fmtInt(w.systemsStorage)} qua lưu trữ${w.weakSystems ? ` · ${fmtInt(w.weakSystems)} chưa chắc` : ''}</span>`,
    label: `${w.systems} hệ thống, quan trọng nhất ${top.code} ${top.criticalityLabel || top.criticality}` };
}

/* Floor plan: one cage as a rows x cols grid, axes are plain numbers in the margin (D2). */
function rkFloorHtml(d, admin) {
  if (!d.cages.length && !admin) return '';
  const c = d.cages.find(x => x.id === rkState.cage);
  const pick = d.cages.length ? uiSelectField('rkCage', 'Khu vực', rkOpts(d.cages.map(x => [x.id, rkCageName(x)]), rkState.cage)) : '';
  const head = `<div class="rk-floor-head">${pick}
      ${admin ? (c ? uiMoreMenu([{ attr: 'data-rk-cage-add', label: 'Thêm khu vực' }, { attr: 'data-rk-cage-edit', label: 'Sửa khu vực' }, { attr: 'data-rk-cage-del', label: 'Xoá khu vực', danger: true }], 'Thao tác khu vực', { text: 'Khu vực' })
        : '<button class="btn btn-secondary btn-sm" type="button" data-rk-cage-add><i data-lucide="plus"></i>Thêm khu vực</button>') : ''}</div>`;
  if (!c) return `<section class="rk-floor" aria-label="Sơ đồ khu vực">${head}${uiEmpty('Chưa có khu vực. Thêm khu vực để vẽ lưới hàng × cột và gán tủ vào ô.')}</section>`;
  const lens = rkState.lens, ov = rkOverlayOf(lens);
  const at = new Map(rkRacks().filter(r => r.cageId === c.id).map(r => [`${r.gridRow},${r.gridCol}`, r]));
  const cells = [`<span class="rk-axis" aria-hidden="true"></span>`, ...Array.from({ length: c.cols }, (_, i) => `<span class="rk-axis" aria-hidden="true">${i + 1}</span>`)];
  for (let row = 1; row <= c.rows; row++) {
    cells.push(`<span class="rk-axis" aria-hidden="true">${row}</span>`);
    for (let col = 1; col <= c.cols; col++) {
      const r = at.get(`${row},${col}`), pos = `Hàng ${row}, Cột ${col}`;
      if (r) {
        const cell = rkLensCell(r, lens, ov);
        cells.push(`<button class="rk-cell" type="button" data-rk-cell="${r.id}" aria-label="${esc(`Tủ ${r.name}, ${pos}, ${cell.label}`)}">
          <b class="rk-cell-t">${esc(r.name)}</b>${cell.html}</button>`);
      } else if (admin) cells.push(`<button class="rk-cell is-empty" type="button" data-rk-slot="${row},${col}" aria-label="${esc(`${pos} trống, gán tủ`)}" title="Gán tủ">+</button>`);
      else cells.push(`<div class="rk-cell is-empty" role="img" aria-label="${esc(`${pos} trống`)}"></div>`);
    }
  }
  const loose = rkRacks().filter(r => !r.cageId);
  const lensBar = `<div class="hm-views rk-face rk-lens" role="group" aria-label="Lớp phủ sơ đồ">${rkLenses().map(([k, t]) => `<button class="hm-view" type="button" data-rk-lens="${k}" aria-pressed="${k === lens}">${t}</button>`).join('')}</div>`;
  const ovNote = RK_LENS_NOTE[lens] + (rkOverlayLens(lens) && ownerScopeActive() ? ' Số theo toàn tổ chức, không áp bộ lọc Owner.' : '')
    + (ov && ov.truncated ? ' Đồ thị quá lớn, số có thể thiếu.' : '');
  const ovState = !rkOverlayLens(lens) || ov ? '' : rkState.ovErr ? uiError(rkState.ovErr, 'data-rk-lens-retry', '', 'Không tải được lớp phủ') : uiLoading();
  return `<section class="rk-floor" aria-label="Sơ đồ khu vực">${head}
    <p class="panel-sub">${esc(c.room || 'Chưa ghi phòng')} · ${fmtInt(c.placed)}/${fmtInt(c.rows * c.cols)} vị trí đã gán</p>
    ${lensBar}<p class="muted-sub rk-lens-note">${esc(ovNote)}</p>${ovState}
    <div class="rk-floor-scroll" role="region" tabindex="0" aria-label="${esc(`Sơ đồ ${c.name}, ${c.rows} hàng × ${c.cols} cột`)}">
      <div class="rk-floor-grid" style="grid-template-columns:2rem repeat(${c.cols},132px)">${cells.join('')}</div></div>
    ${loose.length ? `<p class="muted-sub rk-loose">Chưa gán ô: ${loose.map(r => `<button class="btn btn-ghost btn-sm" type="button" data-rk-cell="${r.id}">${esc(r.name)}</button>`).join(' ')}</p>` : ''}</section>`;
}

/* The verdict names the worst rack and why (D1); green with a rack that cannot be graded is "Chưa đủ dữ liệu", never AN TOÀN (D6). */
function rkVerdict(d, racks) {
  const k = d.kpis, gaps = racks.filter(r => r.gap), meta = `${fmtInt(k.racks)} tủ rack · ${fmtInt(k.freeU)} U trống`;
  const top = k.high ? racks[0] : gaps[0];
  if (!top) return uiVerdict(d.worst, meta, 'Mọi tủ rack còn trong ngưỡng U và công suất.', [], 'Kết luận tủ rack và điện');
  const points = [k.high > 1 && `Còn ${fmtInt(k.high - 1)} tủ khác ở mức theo dõi trở lên.`,
    k.high && gaps.length && `${fmtInt(gaps.length)} tủ chưa đủ dữ liệu để đánh giá.`, !k.high && gaps.length > 1 && `Còn ${fmtInt(gaps.length - 1)} tủ khác cũng thiếu dữ liệu.`].filter(Boolean);
  const link = `<a class="btn btn-primary btn-sm" href="${uiRackHref(top.id)}" data-rk-go="${top.id}">Mở tủ ${esc(top.name)}</a>`;
  if (k.high) return uiVerdict(d.worst, meta, `${top.name} ${uiLevelWord(top.level)}: ${top.why}.`, points, 'Kết luận tủ rack và điện', link);
  return uiVerdictBand('na', `${uiPill('na', top.levelText)}<span>${esc(meta)}</span>`, esc(`${top.name} chưa đủ dữ liệu: ${top.why}.`),
    `${uiVerdictPoints(points)}<div class="verdict-decision">${link}</div>`, 'Kết luận tủ rack và điện');
}

/* deep: a ?id= link opens the rack (phones: the sheet). */
function rkRender(deep) {
  const mount = $('#racksMount');
  if (!mount) return;
  const keep = uiSheetKeep(mount), floorX = (mount.querySelector('.rk-floor-scroll') || {}).scrollLeft || 0;
  if (rkState.error) { mount.innerHTML = uiError(rkState.error, 'data-rk-reload'); keep(); return; }
  const d = rkState.data, admin = uiCanEdit('dcim');
  if (!d.cages.some(c => c.id === rkState.cage)) rkState.cage = d.cages.length ? d.cages[0].id : null;
  const racks = rkRacks().slice().sort((a, b) => uiLevelCmp(a.level, b.level) || !!b.gap - !!a.gap || (b.pctU ?? 0) - (a.pctU ?? 0));      // worst first: the wide screen opens it
  if (!racks.some(r => r.id === rkState.sel)) rkState.sel = racks.length && uiWide() ? racks[0].id : null;
  const rows = racks.map(r => `<li class="hm-row" role="option" id="rk-${r.id}" data-rk="${r.id}" aria-selected="${r.id === rkState.sel}">
      <span class="hm-lv lv-${esc(r.levelTone)}" aria-hidden="true"></span>
      <span class="hm-t">${esc(r.name)}</span><span class="hm-r"><b>${esc(r.levelText)}</b></span>
      <span class="hm-m">${r.why ? `<span class="rk-why">${esc(r.why)}</span>` : ''}${esc(r.place)}
        <span class="rk-line"><span>U ${fmtInt(r.usedU)}/${fmtInt(r.uCount)}</span>${rkBar(r.pctU, 'U đã dùng')}</span>
        <span class="rk-line"><span>Điện ${r.pctPower === null ? '' : rkPct(r.pctPower)}</span>${rkBar(r.pctPower, 'Công suất')}${rkPowerBadge(r)}</span>${rkHwCount(r)}</span></li>`).join('');
  const verdict = racks.length ? rkVerdict(d, racks) : '';
  mount.innerHTML = `${uiListPage({ verdict, title: 'Sơ đồ &amp; tủ', sub: 'Vị trí và công suất khai tay do quản trị viên nhập; số đo công suất đọc qua Dell OME. Mức: U dùng, công suất so với kW dùng được.',
      bar: uiPhoneFold(rkSiteBar(d, admin), { label: 'Bộ lọc', active: rkState.site ? 1 : 0 }),
      actions: uiPhoneFold(`${admin ? '<button class="btn btn-secondary btn-sm" type="button" data-rk-add><i data-lucide="plus"></i>Thêm tủ rack</button>' : ''}
        ${uiMoreMenu([{ attr: 'data-rk-dl="reportPdf"', label: 'Rack & điện: U trống, công suất (PDF)' }, { attr: 'data-rk-dl="reportXlsx"', label: 'Rack & điện: U trống, công suất (Excel)' },
          { attr: 'data-rk-dl="elevationPdf"', label: 'Bản vẽ mặt tủ: mỗi tủ một trang (PDF)' },
          { attr: 'data-rk-dl="catalogPdf"', label: 'Danh mục thiết bị: tuổi, bảo hành (PDF)' }, { attr: 'data-rk-dl="catalogXlsx"', label: 'Danh mục thiết bị: tuổi, bảo hành (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}
        ${uiMoreMenu([admin && { attr: 'data-rk-types', label: 'Mẫu thiết bị theo model' }, admin && { attr: 'data-rk-import', label: 'Nhập vị trí thiết bị từ Excel' },
          { attr: 'data-rk-reload', label: 'Tải lại' }])}`, { label: 'Thao tác' }),
      split: `<section class="hm-split hm-sheet cp-split rk-split" data-sel-param="id" aria-label="Danh sách tủ rack">
      <div class="hm-list">${rows ? `<ul class="hm-rows" id="rkList" role="listbox" tabindex="0" aria-label="Tủ rack">${rows}</ul>`
        : uiEmpty(admin ? 'Chưa có tủ rack. Bấm “Thêm tủ rack” để khai tủ đầu tiên.' : 'Chưa có tủ rack. Quản trị viên khai tủ trước.')}
        <p class="hm-hint"><span>${fmtInt(racks.length)} tủ</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
      <div class="hm-detail" id="rkDetail" aria-live="polite">${rows ? uiEmpty('Chọn một tủ rack ở danh sách bên trái.') : ''}</div>
    </section>` })}
    ${rkKpis(d)}
    ${d.cages.length || admin ? rkFold('floor', 'Sơ đồ khu vực', `${fmtInt(d.cages.length)} khu vực`, rkFloorHtml(d, admin)) : ''}${rkFitHtml()}${rkCut(d) ? uiNote('Thiết bị chưa đặt vào tủ rack và máy OME thiếu không thuộc site nào — chọn Tất cả site để xem.') : rkOmeHtml(d, admin)}`;
  refreshIcons();
  const fs = mount.querySelector('.rk-floor-scroll');
  if (fs) fs.scrollLeft = floorX;
  keep();
  if (rkState.sel !== null) { rkDetail(deep); if (deep && uiSheetMode()) uiSheet(mount.querySelector('.hm-split'), true); }
  rkLoadOverlay();                                 // no-op unless an overlay lens waits for data
}

const rkAllPlaced = () => !!rkState.data.unplaced && !Object.values(rkState.data.unplaced).some(Boolean);

function rkDetail(open) {
  const r = rkRacks().find(x => x.id === rkState.sel), box = $('#rkDetail');
  if (!r || !box) return;
  uiListSelect('#rkList', 'rk', r.id, false);
  uiSelHash({ id: String(r.id) }, open);
  document.querySelectorAll('[data-rk-cell]').forEach(b => (Number(b.dataset.rkCell) === r.id ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')));
  const admin = uiCanEdit('dcim');
  const where = r.place === '—' ? '' : r.place;
  const free = r.freeBlocks.length ? r.freeBlocks.map(b => b.size > 1 ? `U${b.from}–${b.to}` : `U${b.from}`).join(', ') : 'không còn';
  const kw = r.powerKw ? `${fmtNum(r.powerKw, 1)} kW` : 'chưa khai';
  const power = r.powerStatus === 'ok'
    ? { valueHtml: `${fmtInt(r.totalW)}<small>W</small>`, subHtml: `${rkPct(r.pctPower)} của ${esc(kw)} dùng được`, status: { cls: r.powerLevel, text: UI_LEVELS[r.powerLevel][1] } }
    : { valueHtml: `${fmtInt(r.totalW)}<small>W</small>`, subHtml: r.powerStatus === 'none' ? 'Chưa khai kW dùng được' : `Thiếu số của ${fmtInt(r.missingPower)} thiết bị: chưa chấm mức` };
  const devs = [...r.devices].sort((a, b) => (a.uStart || 0) - (b.uStart || 0));
  const trs = devs.map(x => `<tr><td><b>${x.passive ? esc(x.name) : `<a class="inline-link" href="#/dcim/devices?id=${Number(x.id)}">${esc(x.name)}</a>`}</b>${x.note ? `<span class="muted-sub">${esc(x.note)}</span>` : ''}${x.feedNote ? `<span class="muted-sub">${esc(x.feedNote)}</span>` : ''}</td><td>${uiDeviceIcon(x.draw)} ${esc(x.passive ? RK_KIND[x.kind] || x.kind : x.categoryLabel || x.category || '—')}</td>
      <td>${esc(RK_FACE[x.face] || '—')}</td><td class="num">${esc(x.uText)}</td><td class="num">${x.uHeight == null ? '—' : fmtInt(x.uHeight)}</td>
      <td class="num">${x.powerW == null ? '—' : fmtInt(x.powerW)}<span class="muted-sub">${esc(x.powerSourceText)}</span></td>
      <td class="num">${x.passive ? '—' : ['currentW', 'avgW', 'peakW'].map(f => x[f] == null ? '—' : fmtInt(x[f])).join(' / ')}</td>
      <td class="rk-hw-cell">${x.hw ? `<a href="${esc(uiHwHref(x.hw))}">${uiLevelPill(x.hw.level)}</a>${x.hw.reasons.length ? `<span class="muted-sub">${esc(x.hw.reasons.join('; '))}</span>` : ''}${x.hw.alerts ? `<span class="muted-sub">${fmtInt(x.hw.alerts)} cảnh báo OME trong 7 ngày</span>` : ''}` : '—'}</td>
      ${admin ? `<td><button class="btn btn-ghost btn-sm" type="button" data-rk-edit="${esc(x.uid)}" aria-label="${esc(`Sửa vị trí ${x.name}`)}"><i data-lucide="pencil"></i></button></td>` : ''}</tr>`).join('');
  box.innerHTML = `${uiSheetBar('data-rk-back', 'Về danh sách tủ')}
    <div class="rk-head">${uiDetailHead(esc(r.name), `${esc([where, r.cageId && r.location, r.notes].filter(Boolean).join(' · ') || 'Chưa ghi vị trí')}${r.check ? `<br>Kiểm kê ${esc(uiDateTime(r.check.at))}: thấy ${fmtInt(r.check.found)}/${fmtInt(r.check.total)}${r.check.extra ? `, ${fmtInt(r.check.extra)} lạ` : ''}` : ''}`, rkRackPill(r))}
      <div class="rk-actions"><button class="btn btn-secondary btn-sm" type="button" data-rk-elev="${r.id}"><i data-lucide="file-text"></i>Bản vẽ tủ này (PDF)</button>${admin ? `<button class="btn btn-secondary btn-sm" type="button" data-rk-check="${r.id}"><i data-lucide="scan-barcode"></i>Kiểm kê</button><button class="btn btn-secondary btn-sm" type="button" data-rk-place-in="${r.id}"${rkAllPlaced() ? ' disabled aria-describedby="rkPlaceWhy"' : ''}><i data-lucide="plus"></i>Đặt thiết bị</button>
        ${uiMoreMenu([{ attr: `data-rk-item-add="${r.id}"`, label: 'Thêm thiết bị thụ động' }, { attr: `data-rk-partner-add="${r.id}"`, label: 'Thêm thiết bị đối tác' }, { attr: `data-rk-edit-rack="${r.id}"`, label: 'Sửa tủ rack' }, { attr: `data-rk-clone="${r.id}"`, label: 'Nhân bản tủ rack' },
          r.cageId && { attr: `data-rk-unslot="${r.id}"`, label: 'Bỏ khỏi ô' }, { attr: `data-rk-del="${r.id}"`, label: 'Xoá tủ rack', danger: true }], 'Thao tác tủ rack')}` : ''}</div></div>
    ${r.why && !r.errors.length ? `<p class="rk-mark">${esc(r.why)}</p>` : ''}
    ${admin && rkAllPlaced() ? `<p class="muted-sub" id="rkPlaceWhy">Không đặt thêm được: mọi thiết bị đã có tủ. ${navLink('dc-assets', 'inline-link', 'Thêm thiết bị ở trang Thiết bị')}.</p>` : ''}
    ${rkState.warn.length ? uiNote(rkState.warn.join(' '), 'warn') : ''}
    ${r.hw.faults.length ? uiNote(`Lỗi phần cứng (Dell OME): ${r.hw.faults.map(f => `${f.name} ${f.uText}${f.reasons.length ? ` — ${f.reasons[0]}` : ''}`).join('; ')}.`, 'warn') : ''}
    ${r.errors.length ? `<div class="rk-errors" role="alert"><b>Lỗi vị trí</b><ul>${r.errors.map(e => { const id = (e.deviceIds || [e.deviceId])[0], onPic = r.devices.some(x => x.uid === id && x.uStart && x.uHeight > 0); const fix = admin ? (e.deviceIds || [e.deviceId]).map(uid => r.devices.find(x => x.uid === uid)).filter(Boolean).map(x => `<button class="btn btn-secondary btn-sm" type="button" data-rk-edit="${esc(x.uid)}">Sửa vị trí ${esc(x.name)}</button>`).join('') : '';
      return `<li>${onPic ? `<button class="link-btn" type="button" data-rk-find="${esc(id)}">${esc(e.text)}</button>` : esc(e.text)}${fix ? `<span class="rk-fix">${fix}</span>` : ''}</li>`; }).join('')}</ul></div>` : ''}
    <div class="rk-body"><div id="rkDiagramBox">${rkDiagram(r, admin)}</div>
      <div class="table-scroll"><table class="data-table rk-table"><thead><tr><th>Thiết bị</th><th>Loại</th><th>Mặt</th><th class="num">U</th><th class="num">Cao (U)</th><th class="num">Công suất (W)</th>
        <th class="num">Hiện tại / TB / đỉnh (W)</th><th>Phần cứng (OME)</th>${admin ? '<th><span class="sr-only">Sửa</span></th>' : ''}</tr></thead>
        <tbody>${trs || uiEmptyRow(admin ? 9 : 8, 'Chưa đặt thiết bị.')}</tbody></table></div></div>
    ${uiKpiStrip([
      { label: 'U đã dùng', valueHtml: `${fmtInt(r.usedU)}<small>/ ${fmtInt(r.uCount)} U</small>`, subHtml: `${rkPct(r.pctU)} · còn ${fmtInt(r.uCount - r.usedU)} U · Trước ${fmtInt(r.usedUFront)} U · Sau ${fmtInt(r.usedURear)} U`, status: r.uLevel !== 'ok' && !r.errors.length ? { cls: r.uLevel, text: UI_LEVELS[r.uLevel][1] } : null },
      { label: 'Khối trống lớn nhất', tip: 'U trống ở cả mặt trước và mặt sau. U chỉ có thiết bị thụ động một mặt không tính là trống. Tấm che không chiếm U.', valueHtml: `${fmtInt(r.largestFree)}<small>U liền</small>`, subHtml: `Khối trống: ${free}` },
      { label: 'Công suất', tip: 'Tổng công suất từng thiết bị: số khai tay nếu có, không thì số đo qua OME (đỉnh nếu cửa sổ đo ≤ 35 ngày, ngoài ra trung bình).', ...power },
      r.ratedSum > 0 && { label: 'Trần định mức PSU', tip: 'Cộng định mức nguồn của các máy. Chỉ để tham khảo: không dùng để chấm mức.', valueHtml: `${fmtInt(r.ratedSum)}<small>W</small>`, subHtml: 'Chỉ tham khảo' },
    ].filter(Boolean))}
    ${rkFeedsHtml(r)}
    ${uiKpiStrip([
      { label: 'Điện còn dùng được', tip: 'Công suất một thiết bị A+B nữa còn thêm được dưới 90 %, tính theo nhánh chặt nhất và đã trừ chỗ giữ còn hạn.', valueHtml: r.freeW === null ? '—' : `${r.freeW < 0 ? 'Vượt ' : ''}${fmtInt(Math.abs(r.freeW))}<small>W</small>`,
        subHtml: r.freeW === null ? 'Chưa đủ dữ liệu công suất' : r.freeW < 0 ? 'Tải đã quá ngưỡng 90 % sau chỗ giữ' : [r.strandedW ? `Điện còn nhưng hết U liền: ${fmtInt(r.strandedW)} W` : '', r.strandedU ? `U còn nhưng hết điện: ${fmtInt(r.strandedU)} U` : ''].filter(Boolean).join(' · ') || 'Dưới 90 % sau chỗ giữ' },
      { label: 'Nhiệt toả ra', valueHtml: `${fmtInt(r.btuH)}<small>BTU/h</small>`, subHtml: r.btuMissing ? `Thiếu số của ${fmtInt(r.btuMissing)} thiết bị` : 'Từ tổng công suất' },
      { label: 'Tải sàn', valueHtml: `${fmtNum(r.weightKg, 1)}<small>kg</small>`, status: r.kgLevel ? { cls: r.kgLevel, text: UI_LEVELS[r.kgLevel][1] } : null,
        subHtml: !r.maxKg ? 'Chưa khai tải sàn tối đa' : r.missingWeight ? `Thiếu số của ${fmtInt(r.missingWeight)} thiết bị` : `${rkPct(r.pctKg)} của ${fmtInt(r.maxKg)} kg` },
    ])}
    ${r.needsSplit.length ? uiNote(`${fmtInt(r.needsSplit.length)} dòng có số lượng > 1 — tách dòng để đặt vào tủ rack: ${r.needsSplit.map(x => `${x.name} (${x.qty})`).join(', ')}.`, 'warn') : ''}
    ${rkResHtml(r, admin)}`;
  refreshIcons();
}

/* One row per power branch (usable kW, load, share, level) + the A/B redundancy verdict. Numbers come from the backend as they are. */
function rkFeedsHtml(r) {
  if (!r.feedsOut.length) return '';
  const red = r.redundancy, trs = r.feedsOut.map(f => `<tr><td><b>Nhánh ${esc(f.name)}</b></td><td class="num">${fmtNum(f.kw, 1)}</td><td class="num">${fmtInt(f.loadW)}</td>
      <td class="num">${rkPct(f.pct)}</td><td>${f.level ? uiPill(f.level, UI_LEVELS[f.level][1]) : uiTag('Chưa đủ dữ liệu')}</td></tr>`).join('');
  const verdict = !red ? '' : !RK_RED[red.status] ? uiTag('Chưa đủ dữ liệu') : `${uiPill(red.status === 'ok' ? 'ok' : 'bad', UI_LEVELS[red.status === 'ok' ? 'ok' : 'bad'][1])} <span class="muted-sub">${RK_RED[red.status]}</span>`;
  const loss = red ? Object.entries(red.loss).filter(([, v]) => v.pct !== null).map(([n, v]) => `Mất nhánh ${esc(n)}: nhánh còn lại gánh ${fmtInt(v.loadW)} W / ${fmtNum(v.kwLeft, 1)} kW (${rkPct(v.pct)})`) : [];
  const notes = [r.feedUnknown ? `${fmtInt(r.feedUnknown)} thiết bị chưa khai nhánh (tính vào cả hai nhánh)` : '', red && red.singleFeed.length ? `Chỉ nối một nhánh: ${red.singleFeed.map(esc).join(', ')}` : '', ...loss].filter(Boolean);
  return `<section class="rk-feeds" aria-label="Nhánh điện"><h4 class="rk-sec">Nhánh điện${verdict ? ` ${verdict}` : ''}</h4>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Nhánh</th><th class="num">Dùng được (kW)</th><th class="num">Tải (W)</th><th class="num">Mức dùng</th><th>Mức</th></tr></thead><tbody>${trs}</tbody></table></div>
    ${notes.length ? `<ul class="muted-sub rk-notes">${notes.map(n => `<li>${n}</li>`).join('')}</ul>` : ''}</section>`;
}


function rkResHtml(r, admin) {
  if (!r.reservations.length && !admin) return '';
  const trs = r.reservations.map(h => `<tr><td><b>${esc(h.project)}</b>${h.holder ? `<span class="muted-sub">${esc(h.holder)}</span>` : ''}${h.notes ? `<span class="muted-sub">${esc(h.notes)}</span>` : ''}</td>
      <td>${esc(h.uText)}</td><td class="num">${h.powerW == null ? '—' : fmtInt(h.powerW)}</td><td class="num">${h.weightKg == null ? '—' : fmtInt(h.weightKg)}</td><td>${esc(rkDate(h.until))}</td>
      <td>${uiTag(h.active ? 'Còn hạn' : 'Hết hạn')}${h.overlapsDevice ? ` ${uiTag('Chồng thiết bị')}` : ''}</td>
      ${admin ? `<td><button class="btn btn-ghost btn-sm" type="button" data-rk-res-edit="${h.id}" aria-label="${esc(`Sửa chỗ giữ ${h.project}`)}"><i data-lucide="pencil"></i></button></td>` : ''}</tr>`).join('');
  return `<section class="rk-res" aria-label="Chỗ giữ"><div class="rk-res-head"><h4 class="rk-sec">Chỗ giữ</h4>${admin ? `<button class="btn btn-secondary btn-sm" type="button" data-rk-res-add="${r.id}"><i data-lucide="plus"></i>Giữ chỗ</button>` : ''}</div>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Dự án</th><th>U</th><th class="num">Công suất (W)</th><th class="num">Khối lượng (kg)</th><th>Hạn</th><th>Trạng thái</th>${admin ? '<th><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead>
      <tbody>${trs || uiEmptyRow(admin ? 7 : 6, 'Chưa có chỗ giữ.')}</tbody></table></div></section>`;
}

/* Face plates of the sprite, same choice as backend/app/racks/draw.py::tiles: one plate of exactly its height (4 to 6 U), else stacked
   4 U, 2 U, then 1 U plates, a type without a plate is drawn as `other`, a full-depth body seen from the rear gets the rear plates. */
const RK_PLATE2 = ['server', 'storage', 'network', 'router', 'lb', 'firewall', 'other'];      // the types with a 2 U plate; also the report types
const RK_PLATE1 = ['blank', 'patch_panel', 'odf', 'cable_mgmt', 'shelf', 'pdu'];
const RK_PLATE_TALL = ['server', 'storage', 'network', 'rear', 'rear_net'], RK_TALL_U = [4, 5, 6];
const RK_NET = ['network', 'router', 'lb', 'firewall'];
function rkArt(draw, span, rear) {
  const base = rear ? (RK_NET.includes(draw) ? 'rear_net' : 'rear') : RK_PLATE2.includes(draw) || RK_PLATE1.includes(draw) ? draw : 'other';
  const sizes = [];
  for (const k of [span, 4, 2, 1]) {
    if (k > 2 && !(RK_TALL_U.includes(k) && RK_PLATE_TALL.includes(base)) || k === 2 && !RK_PLATE2.includes(base) && base !== 'rear') continue;
    for (; span >= k; span -= k) sizes.push(k);
  }
  const plates = sizes.map(k => `<svg viewBox="0 0 480 ${44 * k}" preserveAspectRatio="none" focusable="false" style="height:calc(var(--rk-u)*${k})"><use href="img/devices.svg#f-${base}-${k}"/></svg>`);
  return `<span class="rk-art rk-t-${RK_PLATE2.includes(draw) ? draw : 'other'}" aria-hidden="true">${plates.join('')}</span>`;
}

/* U1 at the bottom: row = uCount - u + 1. A device is one row spanning its U: face plates in the frame, name / model / W beside it.
   Only the face in rkState.face is drawn (plus "full" bodies); a blank panel is shown but does not take the U (D14). */
const RK_FOLD_U = 6;
function rkDiagram(r, admin) {
  // the empty U above the highest thing in the rack (either face) are folded into one line, so the drawing starts at the equipment
  const used = Math.max(0, ...r.devices.filter(d => d.uStart != null && d.uHeight > 0).map(d => d.uStart + d.uHeight - 1),
    ...r.reservations.filter(h => h.active && h.uHeight > 0).map(h => h.uStart + h.uHeight - 1));
  const empty = r.uCount - used, top = used && empty >= RK_FOLD_U, n = top && !rkState.tall ? used : r.uCount, face = rkState.face, items = [], flat = [];
  const faulty = new Set(r.hw.faults.map(f => f.uid));
  const bad = new Set(r.errors.flatMap(e => e.deviceIds || (e.deviceId ? [e.deviceId] : [])));
  r.devices.forEach(d => {
    if (d.uStart == null || d.uHeight == null) return;
    if (d.uHeight === 0) { flat.push(d); return; }
    if (d.face !== face && d.face !== 'full') return;
    const from = Math.max(d.uStart, 1), to = Math.min(d.uStart + d.uHeight - 1, n);
    if (to >= from) items.push({ d, from, to });
  });
  // overlapping devices (a position error) get side-by-side label columns, no picture, so both stay visible and clickable
  let cl = null, cols = 1;
  const clusters = [];
  items.sort((a, b) => a.from - b.from || a.to - b.to).forEach(it => {
    if (!cl || it.from > cl.end) { cl = { start: it.from, end: it.to, ends: [], items: [] }; clusters.push(cl); }
    cl.items.push(it);
    let c = cl.ends.findIndex(e => e < it.from);
    if (c < 0) { c = cl.ends.length; cl.ends.push(it.to); } else cl.ends[c] = it.to;
    cl.end = Math.max(cl.end, it.to);
    it.col = c; it.cl = cl; cols = Math.max(cols, cl.ends.length);
  });
  const tag = admin ? 'button type="button"' : 'div';
  const rowAt = (from, to) => `grid-row:${n - to + 1} / span ${to - from + 1}`;
  const blocks = items.map(({ d, from, to, col, cl: g }) => {
    const shared = g.ends.length > 1, body = face === 'rear' && d.face === 'full' && !(d.passive && d.draw === d.kind), hwBad = faulty.has(d.uid);
    const cls = [bad.has(d.uid) && 'is-err', d.kind === 'blank' && 'is-blank', to > from && 'is-tall', shared && 'is-shared'].filter(Boolean).join(' ');
    const sub = d.passive ? (d.label && d.label !== RK_KIND[d.kind] ? RK_KIND[d.kind] || '' : '') : d.model || '';
    const right = d.powerSource === 'passive' ? '' : body ? 'thân máy' : d.powerW == null ? '' : `${fmtInt(d.powerW)} W`;
    return `<${tag} class="rk-dv${cls ? ` ${cls}` : ''}" style="${rowAt(from, to)}${shared ? `;grid-column:${col + 2} / ${col === g.ends.length - 1 ? -1 : col + 3}` : ''}" title="${esc([`${d.name} · ${d.uText}`, hwBad ? `Phần cứng ${UI_LEVELS[d.hw.level][1]}: ${d.hw.reasons[0] || ''}` : ''].filter(Boolean).join('\n'))}" data-rk-uid="${esc(d.uid)}"${admin ? ` data-rk-edit="${esc(d.uid)}"` : ' tabindex="-1"'}>
      ${shared ? '' : rkArt(d.draw, to - from + 1, body)}<span class="rk-lb rk-t-${RK_PLATE2.includes(d.draw) ? d.draw : 'none'}">${bad.has(d.uid) ? '<span class="hm-lv lv-crit" aria-hidden="true"></span><span class="sr-only">Lỗi vị trí: </span>' : ''}${hwBad ? `<i class="rk-blk-hw lv-${esc(d.hw.level)}" data-lucide="cpu" aria-hidden="true"></i><span class="sr-only">${esc(`Phần cứng ${UI_LEVELS[d.hw.level][1]}: `)}</span>` : ''}${uiDeviceIcon(d.draw)}<span class="rk-tx"><b>${esc(d.name)}</b> <small>${esc(sub)}</small></span> <span class="rk-w">${esc(right)}</span></span></${admin ? 'button' : 'div'}>`;
  });
  // the picture column of an overlap is hatched over every U taken, the U both claim carry the mark: never drawn as free
  const clashes = clusters.filter(g => g.ends.length > 1).map(g => {
    const hit = [];
    for (let u = g.start; u <= g.end; u++) {
      if (g.items.filter(i => i.from <= u && u <= i.to).length < 2) continue;
      if (hit.length && hit[hit.length - 1][1] === u - 1) hit[hit.length - 1][1] = u; else hit.push([u, u]);
    }
    return `<span class="rk-clash" aria-hidden="true" style="${rowAt(g.start, g.end)}"></span>${hit.map(([a, b]) => `<span class="rk-clash is-hit" style="${rowAt(a, b)}"><b>Chồng U${a}${b > a ? `–${b}` : ''}</b></span>`).join('')}`;
  });
  // a still-valid hold is a dashed block under the devices: it never blocks a click; a 0 U hold (power only) has nothing to draw
  const holds = r.reservations.filter(h => h.active && h.uHeight > 0 && (h.face === face || h.face === 'full')).map(h => {
    const from = Math.max(h.uStart, 1), to = Math.min(h.uStart + h.uHeight - 1, n);
    return to < from ? '' : `<div class="rk-dv is-hold${to > from ? ' is-tall' : ''}" style="${rowAt(from, to)}" title="${esc(`Giữ chỗ: ${h.project} · đến ${rkDate(h.until)}`)}"><span class="rk-art" aria-hidden="true"></span><span class="rk-lb"><span class="rk-tx"><b>${esc(`Giữ chỗ: ${h.project}`)}</b> <small>${esc(`đến ${rkDate(h.until)}`)}</small></span></span></div>`;
  });
  const ruler = Array.from({ length: n }, (_, i) => `<span class="rk-un" style="grid-row:${i + 1}">${n - i}</span>`).join('');
  const sw = ['front', 'rear'].map(f => `<button class="hm-view" type="button" data-rk-face="${f}" aria-pressed="${f === face}">Mặt ${f === 'front' ? 'trước' : 'sau'}</button>`).join('');
  return `<div class="hm-views rk-face" role="group" aria-label="Mặt tủ đang xem">${sw}</div>
    ${top ? `<button class="btn btn-ghost btn-sm rk-empty" type="button" data-rk-tall aria-expanded="${!!rkState.tall}">U${used + 1}–U${r.uCount} trống (${empty} U): ${rkState.tall ? 'thu gọn' : 'hiện'}</button>` : ''}
    <div class="rk-diagram" role="group" aria-label="${esc(`Sơ đồ tủ rack ${r.name}, mặt ${face === 'front' ? 'trước' : 'sau'}, U1 ở dưới`)}"><div class="rk-ruler" style="grid-template-rows:repeat(${n},var(--rk-u))" aria-hidden="true">${ruler}</div>
    <div class="rk-grid" style="grid-template-rows:repeat(${n},var(--rk-u));grid-template-columns:var(--rk-art) repeat(${cols},minmax(0,1fr))">${holds.join('')}${clashes.join('')}${blocks.join('')}</div></div>
    ${flat.length ? `<p class="muted-sub rk-flat">Không chiếm U: ${flat.map(d => esc(d.name)).join(', ')}</p>` : ''}${clusters.filter(g => g.ends.length > 1).map(g =>
      `<p class="muted-sub rk-flat">Chồng chỗ U${g.start}${g.end > g.start ? `–${g.end}` : ''}: ${g.items.map(i => esc(`${i.d.name} (${i.d.uText})`)).join(', ')}</p>`).join('')}`;
}

function rkFitHtml() {
  const f = rkState.fit, i = rkState.fitIn;
  const go = (x) => `<a class="inline-link" href="${uiRackHref(x.rackId)}" data-rk-go="${Number(x.rackId)}"><b>${esc(x.name)}</b></a>`;
  const acts = (x) => (uiCanEdit('dcim') ? `<span class="rk-fix">${rkAllPlaced() ? '' : `<button class="btn btn-secondary btn-sm" type="button" data-rk-fit-place="${Number(x.rackId)}" aria-label="${esc(`Đặt thiết bị vào ${x.name}`)}">Đặt thiết bị</button>`}
      <button class="btn btn-secondary btn-sm" type="button" data-rk-fit-hold="${Number(x.rackId)}" aria-label="${esc(`Giữ chỗ ở ${x.name}`)}">Giữ chỗ</button></span>` : '');
  const item = (x, extra, act = '') => `<li>${go(x)}${!rkState.site && x.siteCode ? ` · ${esc(x.siteCode)}` : ''}${x.location ? ` · ${esc(x.location)}` : ''} · ${fmtInt(x.largestFree)} U trống liền<span class="muted-sub">${extra}</span>${act}</li>`;
  const group = (title, list, fn) => `<div class="rk-fit-g"><h4>${title} <span class="muted-sub sr-inline">${fmtInt(list.length)} tủ</span></h4>${list.length ? `<ul>${list.map(fn).join('')}</ul>` : '<p class="muted-sub">Không có.</p>'}</div>`;
  return rkFold('fit', 'Tìm chỗ đặt máy', f ? `${fmtInt(f.fit.length)} tủ phù hợp` : `${fmtInt(rkRacks().length)} tủ`, `
    <p class="panel-sub">Nhập chiều cao và công suất của máy mới: tủ rack nào còn đủ U liền nhau mà công suất sau khi thêm vẫn dưới 90 %.</p>
    <form class="rk-fit" data-rk-fit data-nodirty><label class="field"><span>Số U</span><input id="rkU" type="number" min="1" max="60" step="1" inputmode="numeric" value="${esc(i.u)}"></label>
      <label class="field"><span>Công suất (W)</span><input id="rkW" type="number" min="1" max="20000" step="1" inputmode="numeric" value="${esc(i.w)}"></label>
      <label class="field"><span>Khối lượng (kg)</span><input id="rkKg" type="number" min="0" max="5000" step="0.1" inputmode="decimal" value="${esc(i.kg)}"></label>
      <button class="btn btn-primary btn-sm" type="submit">Tìm tủ rack</button></form>
    <p class="src-result" id="rkFitMsg" role="status"></p>
    ${f ? `<div class="rk-fit-out">${group('Phù hợp', f.fit, x => item(x, `Còn ${fmtInt(x.headroomW)} W sau khi thêm${x.note ? ` · ${esc(x.note)}` : ''}`, acts(x)))}
      ${group('Thiếu dữ liệu công suất', f.unknownPower, x => item(x, esc(x.reason), acts(x)))}
      ${group('Sửa vị trí trước', f.fixFirst, x => item(x, esc(x.errors.join('; '))))}
      ${group('Không đạt', f.rejected, x => `<li>${go(x)}${!rkState.site && x.siteCode ? ` · ${esc(x.siteCode)}` : ''}<span class="muted-sub">${esc(x.reason)}</span></li>`)}</div>` : ''}`);
}

/* OME machines a lot can create, by model. */
const rkLots = (missing) => missing.reduce((o, m) => { if (!m.removedAssetId && m.serviceTag && m.model) (o[m.model] ||= []).push(m); return o; }, {});
function rkOmeHtml(d, admin) {
  const unplaced = Object.values(d.unplaced).reduce((s, n) => s + n, 0);
  const rows = d.omeMissing.map((m, i) => `<tr><td><b>${esc(m.name || '—')}</b></td><td class="mono" data-label="Service tag">${esc(m.serviceTag || '—')}</td><td data-label="Model">${esc(m.model || '—')}</td>
      <td class="mono" data-label="iDRAC">${esc(m.idracIp || '—')}</td>${admin ? `<td class="stack-actions">${m.removedAssetId ? `<span class="muted-sub">Đã thanh lý trong danh sách DC</span> ${navLink('dc-assets', 'inline-link', 'Mở Thiết bị')}` : `<button class="btn btn-secondary btn-sm" type="button" data-rk-create="${i}">Tạo thiết bị</button>`}</td>` : ''}</tr>`).join('');
  const lots = Object.entries(rkLots(d.omeMissing)).filter(([, l]) => l.length > 1);
  const lotBar = admin && lots.length ? `<div class="dc-bulk"><span class="muted-sub">Tạo theo lô, cùng model:</span>${lots.map(([model, l]) => `<button class="btn btn-secondary btn-sm" type="button" data-rk-lot="${esc(model)}">${esc(model)} (${fmtInt(l.length)} máy)</button>`).join('')}</div>` : '';
  return rkFold('ome', 'Máy OME chưa có trong danh sách thiết bị DC', `${fmtInt(d.omeMissing.length)} máy`, `
    <p class="panel-sub">Máy chủ Dell đọc từ OME nhưng service tag chưa có trong danh sách thiết bị Data Center nên chưa đặt được vào tủ rack.</p>
    ${lotBar}${rows ? `<div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>Máy</th><th>Service tag</th><th>Model</th><th>iDRAC</th>${admin ? '<th><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead><tbody>${rows}</tbody></table></div>`
      : uiEmpty('Mọi máy OME đã có trong danh sách thiết bị DC.')}
    ${d.omeNoTag ? `<p class="muted-sub">${fmtInt(d.omeNoTag)} máy OME chưa có service tag hợp lệ nên không ghép được.</p>` : ''}
    <p class="muted-sub rk-unplaced">${fmtInt(unplaced)} thiết bị đang dùng chưa đặt vào tủ rack. ${navLink('dc-assets', 'inline-link', 'Mở Thiết bị')}</p>`);
}

/* Start values of "Đặt thiết bị" / "Giữ chỗ" from a finder result: the first free block (holds counted) tall enough. */
function rkFitPrefill(rackId) {
  const i = rkState.fitIn, r = rkRacks().find(x => x.id === rackId);
  const u = Number(i.u), block = r && r.freeBlocksAfter.find(b => b.size >= u);
  return { uStart: block ? block.from : null, uHeight: u, powerW: Number(i.w), weightKg: i.kg === '' ? null : Number(i.kg) };
}

/* A block folded until asked for; its open state survives a redraw (rkBind listens to toggle). */
const rkFold = (key, title, count, body) => `<details class="panel rk-fold" data-rk-fold="${key}"${rkState.open[key] ? ' open' : ''}>
  <summary><span class="panel-title" role="heading" aria-level="2">${title}</span> <span class="muted-sub">${count}</span></summary>${body}</details>`;
function rkOpenFold(key) {
  const box = $(`#racksMount [data-rk-fold="${CSS.escape(key)}"]`);
  rkState.open[key] = true;
  uiGoToFold(box);
}

/* ---------- dialogs (short forms only) ---------- */
function rkField(id, label, val, extra = '', hint = '') {
  return `<label class="field"><span>${esc(label)}</span><input id="${id}" value="${esc(val ?? '')}" ${extra}>${hint ? `<span class="field-help">${esc(hint)}</span>` : ''}</label>`;
}

const rkSelect = (id, label, opts, val, extra = '', hint = '') => `<label class="field"><span>${esc(label)}</span><select id="${id}" ${extra}>${rkOpts(opts, val)}</select>${hint ? `<span class="field-help">${esc(hint)}</span>` : ''}</label>`;
const rkReload = async () => {
  if (typeof dcState !== 'undefined') dcState.data = null;      // after a write here: Thiết bị (cached per session) shows the rack slot
  await rkLoad(); rkRender();
};
/* Reload and redraw after a write; the dialog closes first. */
async function rkDone() { $('#spDialog').close(); await rkReload(); }
/* A page-level write (no dialog): failure text in an alert. */
async function rkAct(fn) { try { await fn(); await rkReload(); } catch (err) { uiFail('Chưa lưu được thay đổi ở Sơ đồ & tủ', err); } }

/* What "Nhân bản" carries into the add form: no cage slot, no devices; passive items are copied by the server (cloneFrom). */
const rkCloneOf = (r) => ({ name: uiCloneName(r.name, 64), siteId: r.siteId, location: r.location, uCount: r.uCount, powerKw: r.powerKw,
  warnPct: r.warnPct, maxKg: r.maxKg, notes: r.notes, feedMode: r.feedMode, feeds: r.feeds });

/* r = the rack being edited, or null to add: `prefill` then holds the start values (empty floor cell {siteId, cageId, gridRow, gridCol}, or rkCloneOf(from)). */
function rkRackForm(r, prefill = {}, from = null) {
  const inCage = !!(r && r.cageId);
  const v = r || prefill, feedOf = (n) => (v.feeds || []).find(f => f.name === n);
  const items = from ? from.devices.filter(x => x.passive && x.kind !== 'partner') : [];
  const note = from ? `<p class="insight-box">Đã chép khai báo và nhánh điện của <b>${esc(from.name)}</b>. Không chép: thiết bị, thiết bị đối tác, giữ chỗ, ô trên sơ đồ.</p>${items.length
    ? `<label class="infra-check"><input type="checkbox" id="rkfItems" checked> Chép ${fmtInt(items.length)} thiết bị thụ động (${esc([...new Set(items.map(x => RK_KIND[x.kind] || x.kind))].join(', '))})</label>` : ''}` : '';
  uiPanelDialog(r ? `Sửa tủ rack — ${esc(r.name)}` : from ? `Nhân bản từ ${esc(from.name)}` : 'Thêm tủ rack', `${note}<div class="form-grid-aligned">
      ${rkField('rkfName', 'Tên tủ rack', v.name, 'maxlength="64" required')}
      ${rkSelect('rkfSite', 'Site', [['', 'Chưa gán site'], ...rkSiteOpts()], v.siteId, inCage || prefill.cageId ? 'disabled' : '',
        inCage ? `Theo khu vực ${r.cageName} — bỏ khỏi ô để đổi site.` : prefill.cageId ? 'Theo site của khu vực.' : '')}
      ${rkField('rkfLoc', 'Phòng / vị trí', v.location, 'maxlength="128" placeholder="vd: DC · Phòng 2 · Hàng A"')}
      ${rkField('rkfU', 'Số U', v.uCount ?? 42, 'type="number" min="1" max="60" step="1" required')}
      <label class="field"><span>Công suất dùng được (kW)</span><input id="rkfKw" type="number" min="0.1" max="1000" step="any" value="${esc(v.powerKw ?? '')}"><span class="muted-sub" id="rkfKwHint"></span></label>
      ${rkField('rkfWarn', 'Ngưỡng theo dõi (%)', v.warnPct ?? 80, 'type="number" min="50" max="95" step="1" required')}
      ${rkField('rkfKg', 'Tải sàn tối đa (kg)', v.maxKg, 'type="number" min="1" max="5000" step="1"')}
      ${rkField('rkfNotes', 'Ghi chú', v.notes, 'maxlength="500"')}</div>
    <details class="rk-feed-box"${v.feeds && v.feeds.length ? ' open' : ''}><summary class="rk-sec">Nhánh điện</summary>
    <div class="form-grid-aligned">
      <label class="field sp-span2"><span>Kiểu nhánh</span><select id="rkfMode">${rkOpts(RK_FEED_MODE, v.feedMode || '2n')}</select></label></div>
    ${['A', 'B'].map(n => rkFeedRow(n, feedOf(n))).join('')}</details>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="rkfSave">${r ? 'Lưu' : 'Thêm'}</button>`);
  const feedOn = () => ['A', 'B'].some(n => $(`#rkfCb${n}`).value.trim());
  const sync = () => {                                 // with branches the backend derives kW from them: the hand-typed box is locked
    const on = feedOn();
    $('#rkfKw').disabled = on;
    $('#rkfKwHint').textContent = on ? 'kW tính từ nhánh' : 'Để trống nếu chưa biết, hoặc khai nhánh điện bên dưới.';
  };
  sync();
  if (from) uiSelectName($('#rkfName'));
  ['A', 'B'].forEach(n => {
    $(`#rkfCb${n}`).addEventListener('input', sync);
    $(`#rkfP${n}`).addEventListener('change', () => {  // 3 phase takes the line voltage (400 V), not 230 V
      const v = $(`#rkfV${n}`), three = $(`#rkfP${n}`).value === '3';
      if (three && Number(v.value) < 300) v.value = 400;
      else if (!three && Number(v.value) >= 300) v.value = 230;
    });
  });
  ['A', 'B'].forEach(n => ['V', 'D'].forEach(k => $(`#rkf${k}${n}`).addEventListener('input', (e) => e.target.setCustomValidity(''))));
  $('#rkfSave').onclick = async () => {
    const g = (id) => $(id).value.trim();
    ['A', 'B'].forEach(n => {                        // as racks/service._feeds: only a branch with a breaker is judged
      const on = !!g(`#rkfCb${n}`), three = $(`#rkfP${n}`).value === '3';
      $(`#rkfD${n}`).setCustomValidity(on && !g(`#rkfD${n}`) ? 'Nhập hệ số dùng, ví dụ 80.' : '');
      $(`#rkfV${n}`).setCustomValidity(on && three && Number(g(`#rkfV${n}`) || 400) < 300 ? 'Nhánh 3 pha nhập điện áp dây, ví dụ 400.' : '');
    });
    if (!uiFormValid($('#spDialogBody'))) return;
    const feeds = ['A', 'B'].filter(n => g(`#rkfCb${n}`)).map(n => ({ name: n, breakerA: g(`#rkfCb${n}`), volts: g(`#rkfV${n}`), phases: Number($(`#rkfP${n}`).value), deratePct: g(`#rkfD${n}`), notes: feedOf(n)?.notes }));
    const body = { name: g('#rkfName'), location: g('#rkfLoc'), uCount: g('#rkfU'), powerKw: feeds.length ? '' : g('#rkfKw'), warnPct: g('#rkfWarn'), notes: g('#rkfNotes'),
      feedMode: $('#rkfMode').value, maxKg: g('#rkfKg'), feeds };
    if (prefill.cageId) Object.assign(body, { siteId: prefill.siteId, cageId: prefill.cageId, gridRow: prefill.gridRow, gridCol: prefill.gridCol });
    else if (!inCage) body.siteId = $('#rkfSite').value || null;           // in a cage the site follows the area: not sent
    if (from) Object.assign(body, { cloneFrom: from.id, cloneItems: !!$('#rkfItems')?.checked });
    rkTry(async () => {
      const res = await (r ? api.racks.updateRack(r.id, { body }) : api.racks.createRack({ body }));
      rkState.warn = res.warnings || [];
      if (!r) rkState.sel = res.id;
      uiToast(`Đã lưu tủ rack ${body.name}.${from ? ` Đã chép ${fmtInt(res.copiedItems)} thiết bị thụ động.` : ''}`);
    }, r || from ? '#rkDetail .ui-more-btn' : '[data-rk-add]');
  };
}

/* One branch (A / B) of the rack form: empty CB = the rack has no such branch. */
function rkFeedRow(n, f) {
  const ph = f ? f.phases : 1;
  return `<div class="rk-feed-row"><b>Nhánh ${n}</b></div><div class="form-grid-aligned">
      ${rkField(`rkfCb${n}`, 'CB (A)', f && f.breakerA, 'type="number" min="1" max="400" step="1"')}
      ${rkField(`rkfV${n}`, 'Điện áp dây (V)', f ? f.volts : 230, 'type="number" min="100" max="480" step="1"')}
      ${rkSelect(`rkfP${n}`, 'Số pha', [[1, '1 pha'], [3, '3 pha']], ph)}
      ${rkField(`rkfD${n}`, 'Hệ số dùng (%)', f ? f.deratePct : 80, 'type="number" min="50" max="100" step="1"')}</div>`;
}

/* Run one save / delete inside a dialog: failure text goes to the dialog message line. */
async function rkTry(fn, opener, done = rkDone) {
  const btns = $$('#spDialog .btn-primary, #spDialog button[id$="Save"]');      // "Vẫn lưu" is a secondary button
  btns.forEach(b => { b.disabled = true; });           // a second click while the first is in flight would add twice
  try { await fn(); await done(); if (opener) uiReturnFocus(opener); } catch (err) { if (!uiFieldError($('#spDialogBody'), err)) uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  finally { btns.forEach(b => { b.disabled = false; }); }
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
  const opts = (free.length && free[0].siteId !== cage.siteId ? '<option value="">Chọn tủ (đang ở site khác)</option>' : '') + free.map(r => `<option value="${r.id}">${esc(r.name + (r.siteId !== cage.siteId ? ' (site khác)' : ''))}</option>`).join('');
  uiPanelDialog(`Gán tủ vào Hàng ${row} · Cột ${col}`, free.length ? `<div class="form-grid-aligned"><label class="field sp-span2"><span>Tủ</span><select id="rksRack" required>${opts}</select></label></div>`
      : uiEmpty('Mọi tủ đã có ô. Thêm tủ rack mới vào ô này.'),
  `<button class="btn btn-secondary btn-sm" type="button" id="rksNew"><i data-lucide="plus"></i>Thêm tủ rack mới</button><span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   ${free.length ? '<button class="btn btn-primary btn-sm" type="button" id="rksSave">Gán</button>' : ''}`);
  refreshIcons();
  $('#rksNew').onclick = () => rkRackForm(null, { siteId: cage.siteId, cageId: cage.id, gridRow: row, gridCol: col });
  if (free.length) $('#rksSave').onclick = async () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    const id = Number($('#rksRack').value), r = free.find(x => x.id === id);
    if (r.siteId !== cage.siteId && !await uiConfirm(`Tủ ${r.name} sẽ chuyển sang site ${cage.siteCode} theo khu vực ${cage.name}. Tiếp tục?`, { okLabel: 'Gán và đổi site' })) return;
    rkTry(async () => { await api.racks.updateRack(id, { body: { cageId: cage.id, gridRow: row, gridCol: col } }); rkState.sel = id; });
  };
}

/* Devices to offer for a rack of site `site` (none = every site): `rows`, plus two counts of what is left out: `unknown` = no site declared
   (listed only with withUnknown), `office` = office devices and access points, which never go into a rack. A suggested kind counts for network devices only: "AP" in a server name means application. */
function rkPlaceable(items, site, withUnknown) {
  const isOffice = a => a.category === 'office' || (a.kind || (a.category === 'network' && a.suggestedKind)) === 'AP';
  const here = a => !site || a.siteCode === site;
  const free = items.filter(a => !a.removed && !a.component && (a.qty || 1) === 1 && !a.rackId);
  const fit = free.filter(a => !isOffice(a));
  return { rows: fit.filter(a => here(a) || (withUnknown && !a.siteCode)), unknown: site ? fit.filter(a => !a.siteCode).length : 0,
    office: free.filter(a => isOffice(a) && here(a)).length };
}

/* Before saving a position: what it would sit on (same rule as calc.faces_clash; the server only warns afterwards), whether it leaves the
   rack, and the free blocks instead (one press fills "U bắt đầu"). A clash turns the save button into a deliberate, secondary "Vẫn lưu".
   ids.hold: the form is a hold — two still-valid holds may not share U (the server refuses), so that is an error on the box. */
function rkClashCheck(ids, rackId, self) {
  const r = rkRacks().find(x => x.id === rackId()), note = $(ids.note), save = $(ids.save), start = $(ids.start);
  const s = Number(start.value), h = Number($(ids.h).value), face = $(ids.face).value;
  let overW = false, overKg = false;
  start.setCustomValidity('');
  start.required = h > 0;
  const end = s + h - 1, on = (x) => s >= 1 && h > 0 && x.uStart && x.uHeight > 0 && x.uStart <= end && x.uStart + x.uHeight - 1 >= s
    && (face === 'full' || (x.face || 'full') === 'full' || face === (x.face || 'full'));
  const at = r ? r.devices.filter(x => x.uid !== self() && on(x)) : [], hit = at.filter(x => x.kind !== 'blank'), blanks = at.filter(x => x.kind === 'blank');      // a blank plate comes out when the machine goes in
  const held = r ? r.reservations.find(x => x.active && `r${x.id}` !== self() && on(x)) : null;
  if (held && ids.hold) start.setCustomValidity(`Chồng U với chỗ giữ của dự án ${held.project} (${held.uText}).`);
  if (r && s >= 1 && h > 0 && end > r.uCount) start.setCustomValidity(`Vượt tủ ${r.name} (${r.uCount} U): U cuối là ${end}.`);
  const own = r && self() ? r.reservations.find(x => x.active && `r${x.id}` === self()) || r.devices.find(x => x.uid === self()) : null;      // editing: its own watts are already counted
  const watts = Number($(ids.w).value);
  if (r && r.freeW != null) overW = watts > 0 && watts > r.freeW + Number(own?.powerW || 0);      // no watts typed: this entry adds nothing
  if (r && r.maxKg && ids.kg) overKg = Number($(ids.kg).value) > 0 && Number($(ids.kg).value) > r.maxKg - r.weightKg + Number(own?.weightKg || 0);
  if (start.getAttribute('aria-invalid')) { uiFieldCheck(start); uiFormSum($('#spDialogBody')); }
  const blocks = r && h > 0 ? r.freeBlocksAfter.filter(b => b.size >= h) : [];
  const chips = blocks.map(b => `<button class="btn btn-secondary btn-sm" type="button" data-rk-u="${b.from}">${b.size > 1 ? `U${b.from}–${b.to}` : `U${b.from}`}</button>`).join('');
  const room = !r ? '' : [r.freeW == null ? (Number($(ids.w).value) ? 'Tủ chưa khai đủ điện nên chưa kiểm được công suất.' : '') : r.freeW < 0 ? `Tủ đang vượt điện ${fmtInt(-r.freeW)} W.` : `Điện còn dùng được ${fmtInt(r.freeW)} W.`,
    ids.kg && r.maxKg ? `Tải sàn còn ${fmtNum(r.maxKg - r.weightKg, 1)} kg.` : ''].filter(Boolean).join(' ');
  const html = `${overW ? `<p>${uiTag('Vượt điện')} Công suất lớn hơn phần điện còn dùng được của tủ.</p>` : ''}${overKg ? `<p>${uiTag('Vượt tải sàn')} Khối lượng lớn hơn phần tải sàn còn lại của tủ.</p>` : ''}${blanks.length ? `<p>Có tấm che ${esc(blanks.map(x => x.uText).join(', '))} ở chỗ này: tháo ra khi lắp máy.</p>` : ''}${hit.length ? `<p>${uiTag('Chồng U')} Trùng chỗ với ${hit.map(x => `<b>${esc(x.name)}</b> (${esc(x.uText)})`).join(', ')}.</p>` : ''}${held && !ids.hold ? `<p>${uiTag('Đang giữ chỗ')} ${esc(held.uText)} đang giữ cho dự án <b>${esc(held.project)}</b>.</p>` : ''}
    ${h > 0 && r ? `<p class="rk-free">Khối trống đủ chỗ: ${chips || 'không còn khối đủ cao.'}</p>` : ''}${room ? `<p>${esc(room)}</p>` : ''}`;
  if (note.rkHtml !== html) { note.innerHTML = html; note.rkHtml = html; }      // unchanged: keep the buttons, a click on one also blurs (and changes) the box before it
  save.textContent = hit.length ? 'Vẫn lưu (chồng U)' : held && !ids.hold ? 'Vẫn lưu (đang giữ chỗ)' : overW ? 'Vẫn lưu (vượt điện)' : overKg ? 'Vẫn lưu (vượt tải sàn)' : 'Lưu';
  const plain = !hit.length && !overW && !overKg && !(held && !ids.hold);
  save.classList.toggle('btn-primary', plain);
  save.classList.toggle('btn-secondary', !plain);
}
function rkClashWire(ids, rackId, self) {
  const run = () => rkClashCheck(ids, rackId, self), body = $('#spDialogBody .sp-dialog-body');
  ['input', 'change'].forEach(t => body.addEventListener(t, run));
  $(ids.note).addEventListener('click', (e) => {
    const b = e.target.closest('[data-rk-u]');
    if (!b) return;
    const box = $(ids.start);
    box.value = b.dataset.rkU; ['input', 'change'].forEach(t => box.dispatchEvent(new Event(t, { bubbles: true }))); box.focus();
  });
  run();
}

/* Place / move one device. `dev` = a device of a rack payload (edit) or null (pick one of the unplaced list). */
async function rkPlaceForm(dev, rackId, prefill = {}) {
  let items = [];
  if (!dev) {
    try { items = (await api.dcAssets.listAssets()).items; }
    catch (err) { uiFail('Chưa tải được danh sách thiết bị', err); return; }
    if (!rkPlaceable(items, null).rows.length) { uiAlert('Không còn thiết bị nào để đặt: mọi thiết bị đang dùng đã có tủ rack, có số lượng > 1 cần tách dòng, hoặc là thiết bị Văn phòng / WiFi.'); return; }
  }
  const declared = dev ? dev.declaredW : null;
  try { rkState.types ??= (await api.racks.listTypes()).types; } catch (err) { /* templates only prefill: the form works without them */ }
  const types = rkState.types || [];
  uiPanelDialog(dev ? `Vị trí — ${esc(dev.name)}` : 'Đặt thiết bị vào tủ rack', `<div class="form-grid-aligned">
      ${dev ? '' : `<div class="field sp-span2"><label for="rkpDev">Thiết bị</label><select id="rkpDev" aria-describedby="rkpNote"></select>
        <div><p class="muted-sub" id="rkpNote" role="status"></p><label class="infra-check" id="rkpUnkBox"><input type="checkbox" id="rkpUnk"> <span></span></label></div></div>`}
      ${rkSelect('rkpRack', 'Tủ rack', rkRackOpts(), rackId)}
      ${rkField('rkpStart', 'U bắt đầu', dev ? dev.uStart : prefill.uStart, 'type="number" min="1" step="1"')}
      ${rkField('rkpH', 'Chiều cao (U)', dev ? dev.uHeight : prefill.uHeight ?? 1, 'type="number" min="0" max="20" step="1"', '0 U cho PDU / thiết bị không chiếm U.')}
      <div class="muted-sub sp-span2" id="rkpClash" role="status"></div>
      ${rkSelect('rkpFace', 'Mặt', Object.entries(RK_FACE), dev ? dev.face : 'full')}
      ${rkSelect('rkpFeed', 'Nhánh', RK_FEED, dev ? dev.feed || '' : '')}
      ${rkField('rkpW', 'Công suất khai (W)', dev ? declared : prefill.powerW, 'type="number" min="0" max="100000" step="1"', 'Để trống nếu muốn dùng số đo qua OME.')}</div>
    <p class="muted-sub" id="rkpTpl"></p>`,
  `${dev ? '<button class="btn btn-ghost btn-sm" type="button" id="rkpClear">Bỏ khỏi tủ rack</button>' : ''}<span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="rkpSave">Lưu</button>`);
  const applyTpl = () => {                              // a device whose model has a template: height / face come from it
    const model = rkNorm((dev || items.find(a => a.id === Number($('#rkpDev').value)))?.model), t = types.find(x => rkNorm(x.model) === model);
    if (!t && !dev && $('#rkpTpl').textContent) { $('#rkpH').value = 1; $('#rkpFace').value = 'full'; }      // drop what the previous device's template filled
    $('#rkpTpl').textContent = t ? `Theo mẫu ${t.model}` : '';
    if (t && !(dev && dev.uHeight != null) && !prefill.uHeight) { $('#rkpH').value = t.uHeight; $('#rkpFace').value = t.face; }
  };
  const onDev = () => { $('#rkpSave').disabled = !$('#rkpDev').value; applyTpl(); };
  const fillDev = () => {                               // the list follows the site of the chosen rack; a device no longer in it must be picked again
    const site = rkRacks().find(r => r.id === Number($('#rkpRack').value))?.siteCode, was = $('#rkpDev').value;
    const { rows, unknown, office } = rkPlaceable(items, site, $('#rkpUnk').checked);
    $('#rkpDev').innerHTML = rkOpts([['', 'Chọn thiết bị'], ...rows.map(a => [a.id, [a.deviceId || a.serial || a.assetTag || `#${a.id}`, a.model, site && !a.siteCode && 'chưa khai địa điểm'].filter(Boolean).join(' · ')])], was);
    $('#rkpDev').disabled = !rows.length;
    $('#rkpNote').textContent = (!site ? 'Tủ chưa gắn site nên danh sách có thiết bị của mọi site.'
      : rows.length ? `Thiết bị thuộc site ${site}${$('#rkpUnk').checked && unknown ? ' và thiết bị chưa khai địa điểm' : ''}.` : `Không có thiết bị chưa đặt tủ nào thuộc site ${site}. Khai Địa điểm (Site) ở trang Thiết bị.`)
      + (office ? ` Không gồm ${fmtInt(office)} thiết bị Văn phòng / WiFi.` : '');
    $('#rkpUnkBox').hidden = !unknown;
    $('#rkpUnkBox span').textContent = `Hiện thêm ${fmtInt(unknown)} thiết bị chưa khai địa điểm`;
    if ($('#rkpDev').value !== was) onDev();           // same device after a rack change: what was typed stays
  };
  if (dev) applyTpl();
  else {
    fillDev();
    onDev();
    $('#rkpDev').onchange = onDev;
    $('#rkpRack').onchange = $('#rkpUnk').onchange = fillDev;
  }
  rkClashWire({ note: '#rkpClash', save: '#rkpSave', start: '#rkpStart', h: '#rkpH', face: '#rkpFace', w: '#rkpW' }, () => Number($('#rkpRack').value),
    () => (dev ? dev.uid : `a${$('#rkpDev').value}`));
  const send = (body) => {
    const id = dev ? dev.id : Number($('#rkpDev').value), was = dev ? null : items.find(a => a.id === id);
    const name = dev ? dev.name : was.deviceId || was.serial || was.assetTag || `#${id}`;
    // where it was before: a device from the unplaced list goes back there, keeping its own declared power
    const back = dev ? { rackId: dev.rackId, uStart: dev.uStart, uHeight: dev.uHeight, face: dev.face || 'full', feed: dev.feed || null, powerW: dev.declaredW }
      : { rackId: null, powerW: was.powerW };
    return rkTry(async () => {
      const res = await api.racks.place(id, { body });
      rkState.warn = res.warnings || [];
      saved = body.rackId == null ? `Đã bỏ ${name} khỏi tủ rack.` : `Đã lưu vị trí ${name}.`;
    }).then(() => {
      if (!saved || $('#spDialog').open) return;
      const undo = back.rackId === null || (back.rackId && back.uStart != null && back.uHeight != null)      // undefined = opened by the rack check, which does not know the old place
        ? async () => { await api.racks.place(id, { body: back }); rkState.warn = []; await rkReload(); } : undefined;
      uiToast(saved, { undo });
      saved = '';
    });
  };
  let saved = '';
  $('#rkpSave').onclick = () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    const w = $('#rkpW').value.trim();
    const body = { rackId: Number($('#rkpRack').value), uStart: $('#rkpStart').value, uHeight: $('#rkpH').value, face: $('#rkpFace').value, feed: $('#rkpFeed').value || null };
    if (!dev || w !== String(declared ?? '')) body.powerW = w === '' ? null : Number(w);      // editing: only a changed box overwrites the declared power; picking from the list: always sent (empty = null)
    return send(body);
  };
  if (dev) $('#rkpClear').onclick = () => send({ rackId: null });
}

/* Passive item (patch panel, ODF, blank…) or a third-party device: it = the row of r.devices (edit) or null (new in rackId; null = ask for the rack). */
function rkItemForm(rackId, it, kind = it ? it.kind : 'patch_panel', onSaved = null) {      // onSaved(res, warnings): a page other than Sơ đồ & tủ reloads itself
  const what = kind === 'partner' ? 'thiết bị đối tác' : 'thiết bị thụ động';
  uiPanelDialog(it ? `Sửa ${what} — ${esc(it.name)}` : `Thêm ${what}`, `<div class="form-grid-aligned">
      ${rackId ? '' : rkSelect('rkiRack', 'Tủ rack', rkRackOpts(), rkState.sel)}
      ${rkSelect('rkiKind', 'Loại', Object.entries(RK_KIND), kind)}
      ${rkField('rkiPartner', 'Đối tác', it && it.partner, 'maxlength="128"')}
      ${rkField('rkiLabel', 'Nhãn', it && it.label, 'maxlength="64"')}
      ${rkField('rkiStart', 'U bắt đầu', it && it.uStart, 'type="number" min="1" step="1"')}
      ${rkField('rkiH', 'Cao (U)', it ? it.uHeight : 1, 'type="number" min="0" max="10" step="1"', '0 U: gắn hông, không chiếm U.')}
      <p class="muted-sub sp-span2" id="rkiClash" role="status"></p>
      ${rkSelect('rkiFace', 'Mặt', Object.entries(RK_FACE), it ? it.face : RK_DEFAULT_FACE[kind])}
      ${rkField('rkiW', 'Công suất (W)', it && it.declaredW, 'type="number" min="0" max="100000" step="1"', 'Để trống: không dùng nguồn, tính 0 W.')}
      ${rkSelect('rkiFeed', 'Nhánh', RK_FEED, (it && it.feed) || '')}
      ${rkField('rkiKg', 'Khối lượng (kg)', it && it.weightKg, 'type="number" min="0" max="2000" step="1"', 'Để trống: không tính vào tải sàn.')}
      ${rkField('rkiNotes', 'Ghi chú', it && it.notes, 'maxlength="500"')}</div>
    <p class="muted-sub" id="rkiHint"></p>`,
  `${it ? '<button class="btn btn-ghost btn-sm" type="button" id="rkiDel"><i data-lucide="trash-2"></i>Xoá</button>' : ''}<span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="rkiSave">Lưu</button>`);
  refreshIcons();
  const hint = () => {
    const partner = $('#rkiKind').value === 'partner';
    $('#rkiPartner').closest('.field').hidden = !partner;
    $('#rkiPartner').required = partner;
    $('#rkiStart').required = Number($('#rkiH').value) > 0;      // the server refuses a U item without its first U
    $('#rkiHint').textContent = { shelf: 'Thiết bị đặt trên khay khai ở U phía trên khay.',
      pdu: 'Điện của máy cắm vào thanh nguồn đã tính ở từng máy: chỉ ghi phần tiêu thụ chưa khai ở đâu, không ghi công suất định mức của thanh. Thanh nguồn đã có ở Thiết bị Data Center thì không khai lại ở đây.',
      partner: 'Máy của bên thứ ba đặt trong tủ: chiếm U và cộng điện, không vào danh mục tài sản của tổ chức. Máy đã khai ở Thiết bị Data Center thì xoá ở đó trước.',
      disk_shelf: 'Diskshelf đã đặt vào tủ ở Thiết bị Data Center thì không khai lại ở đây.' }[$('#rkiKind').value] || '';
  };
  hint();
  $('#rkiH').addEventListener('input', hint);
  $('#rkiKind').onchange = () => { if (!it) $('#rkiFace').value = RK_DEFAULT_FACE[$('#rkiKind').value]; hint(); };
  rkClashWire({ note: '#rkiClash', save: '#rkiSave', start: '#rkiStart', h: '#rkiH', face: '#rkiFace', w: '#rkiW', kg: '#rkiKg' }, () => rackId || Number($('#rkiRack').value), () => (it ? `i${it.itemId}` : ''));
  $('#rkiSave').onclick = async () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    const g = (id) => $(id).value.trim();
    const rack = rackId || Number($('#rkiRack').value);
    const body = { kind: $('#rkiKind').value, partner: g('#rkiPartner'), label: g('#rkiLabel'), uStart: g('#rkiStart'), uHeight: g('#rkiH'), face: $('#rkiFace').value, notes: g('#rkiNotes'),
      powerW: g('#rkiW'), feed: $('#rkiFeed').value || null, weightKg: g('#rkiKg') };
    let res = null;
    await rkTry(async () => {
      res = await (it ? api.racks.updateItem(it.itemId, { body }) : api.racks.createItem(rack, { body }));
      rkState.sel = rack;
      rkState.warn = res.warnings || [];
    }, null, onSaved ? async () => { $('#spDialog').close(); await onSaved(res); } : rkDone);
    if (res && !$('#spDialog').open) uiToast([`Đã ${it ? 'lưu' : 'thêm'} ${what} ${body.partner && body.kind === 'partner' ? body.partner : body.label || RK_KIND[body.kind]}.`, ...(onSaved ? res.warnings || [] : [])].join(' '),
      it ? {} : { undo: async () => { await api.racks.deleteItem(res.id); rkState.warn = []; if (onSaved) await onSaved({}); else await rkReload(); } });
    if (!rackId && !onSaved && uiSheetMode() && !$('#spDialog').open) rkRender(true);      // phone: open the rack sheet, the overlap warning is there
  };
  if (it) $('#rkiDel').onclick = async () => {
    if (!await uiConfirm(`Xoá ${what} ${it.name}?`, { okLabel: 'Xoá thiết bị' })) return;
    await rkTry(() => api.racks.deleteItem(it.itemId), null, onSaved ? async () => { $('#spDialog').close(); await onSaved({}); } : rkDone);
    if ($('#spDialog').open) return;
    const back = { kind: it.kind, partner: it.partner || '', label: it.label || '', uStart: it.uStart, uHeight: it.uHeight, face: it.face || 'full', notes: it.notes || '', powerW: it.declaredW ?? '', feed: it.feed || null, weightKg: it.weightKg ?? '' };
    uiToast(`Đã xoá ${what} ${it.name}.`, { undo: async () => { await api.racks.createItem(rackId, { body: back }); if (onSaved) await onSaved({}); else await rkReload(); } });
  };
}

/* Hold of U / power / floor load for a project: h = the reservation to edit, null = new in rackId. */
/* Which box a refused hold is about (the server answers with one sentence). */
const rkHoldField = (msg) => [[/dự án của|^Thiếu tên dự án/, 'rkvProj'], [/Hạn giữ/, 'rkvUntil'], [/Công suất/, 'rkvW'], [/Khối lượng/, 'rkvKg'], [/Chiều cao/, 'rkvH'], [/U bắt đầu|Chồng U|vượt rack/i, 'rkvStart']]
  .find(([re]) => re.test(msg))?.[1];
function rkResForm(rackId, h, { prefill = {}, onSaved = null } = {}) {      // rackId null: ask for the rack; onSaved: a page other than Sơ đồ & tủ reloads itself
  const rack = rkRacks().find(x => x.id === (h ? h.rackId : rackId));
  const v = h || prefill, done = onSaved ? async () => { $('#spDialog').close(); await onSaved(); } : rkDone;
  uiPanelDialog(h ? `Sửa chỗ giữ — ${esc(h.project)}` : rack ? `Giữ chỗ — ${esc(rack.name)}` : 'Giữ chỗ mới', `<div class="form-grid-aligned">
      ${h || rack ? '' : rkSelect('rkvRack', 'Tủ rack', rkRackOpts(), rkState.sel)}
      ${rkField('rkvProj', 'Dự án', h && h.project, 'maxlength="128" required data-field="rkvProj"')}
      ${rkField('rkvHolder', 'Người giữ', h && h.holder, 'maxlength="128"')}
      ${rkField('rkvStart', 'U bắt đầu', v.uStart, 'type="number" min="1" step="1" data-field="rkvStart"')}
      ${rkField('rkvH', 'Số U', v.uHeight ?? 1, 'type="number" min="0" max="20" step="1" data-field="rkvH"', '0 = chỉ giữ điện.')}
      ${rkSelect('rkvFace', 'Mặt', Object.entries(RK_FACE), h ? h.face : 'full')}
      <div class="muted-sub sp-span2" id="rkvClash" role="status"></div>
      ${rkField('rkvW', 'Công suất giữ (W)', v.powerW, 'type="number" min="0" max="100000" step="1" data-field="rkvW"')}
      ${rkField('rkvKg', 'Khối lượng (kg)', v.weightKg, 'type="number" min="0" max="5000" step="1" data-field="rkvKg"')}
      <label class="field"><span>Hạn giữ</span><input id="rkvUntil" data-date required${h ? '' : ` min="${uiTodayVn()}" data-min-msg="Hạn giữ phải từ hôm nay."`} data-field="rkvUntil" value="${esc(h ? String(h.until).slice(0, 10) : uiTodayVn(30))}"></label>
      ${rkField('rkvNotes', 'Ghi chú', h && h.notes, 'maxlength="500"')}</div>`,
  `${h ? '<button class="btn btn-ghost btn-sm" type="button" id="rkvDel"><i data-lucide="trash-2"></i>Xoá</button>' : ''}<span class="src-spacer"></span>
   <button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="rkvSave">Lưu</button>`);
  const holdRack = () => (h ? h.rackId : rackId || Number($('#rkvRack').value));
  rkClashWire({ hold: true, note: '#rkvClash', save: '#rkvSave', start: '#rkvStart', h: '#rkvH', face: '#rkvFace', w: '#rkvW', kg: '#rkvKg' }, holdRack, () => (h ? `r${h.id}` : ''));
  $('#rkvSave').onclick = async () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    const target = rackId || (h && h.rackId) || Number($('#rkvRack').value);
    const g = (id) => $(id).value.trim();
    const body = { project: g('#rkvProj'), holder: g('#rkvHolder'), uStart: g('#rkvStart'), uHeight: g('#rkvH'), face: $('#rkvFace').value,
      powerW: g('#rkvW'), weightKg: g('#rkvKg'), until: g('#rkvUntil'), notes: g('#rkvNotes') };
    let res = null;
    await rkTry(async () => {
      try { res = await (h ? api.racks.updateReservation(h.id, { body }) : api.racks.createReservation(target, { body })); }
      catch (err) { err.field = rkHoldField(err.message); throw err; }
      rkState.warn = res.warnings || [];
    }, null, done);
    if (res && !$('#spDialog').open) uiToast([`Đã ${h ? 'lưu' : 'thêm'} chỗ giữ ${body.project}.`, ...(onSaved ? res.warnings || [] : [])].join(' '),
      h ? {} : { undo: async () => { await api.racks.deleteReservation(res.id); rkState.warn = []; if (onSaved) await onSaved(); else await rkReload(); } });
  };
  if (h) $('#rkvDel').onclick = async () => {
    if (!await uiConfirm(`Xoá chỗ giữ của dự án ${h.project}?`, { okLabel: 'Xoá chỗ giữ' })) return;
    await rkTry(() => api.racks.deleteReservation(h.id), null, done);
    if ($('#spDialog').open) return;
    const back = { project: h.project, holder: h.holder || '', uStart: h.uStart ?? '', uHeight: h.uHeight, face: h.face, powerW: h.powerW ?? '', weightKg: h.weightKg ?? '', until: String(h.until).slice(0, 10), notes: h.notes || '' };
    uiToast(`Đã xoá chỗ giữ ${h.project}.`, h.active ? { undo: async () => { await api.racks.createReservation(h.rackId, { body: back }); if (onSaved) await onSaved(); else await rkReload(); } } : {});      // an expired hold cannot be created again
  };
}

/* Device templates (admin): tab "types" = the library, tab "sugg" = models of listed devices that have no template yet.
   The page reloads once when the dialog closes (a template changes kg and rated W of the racks). */
async function rkTypesDialog(tab = 'types', data = null) {
  let d = data;
  try { d ||= await api.racks.listTypes(); } catch (err) { uiFail('Chưa tải được mẫu thiết bị', err); return; }
  rkState.types = d.types;
  const dlg = $('#spDialog'), first = !dlg.open;
  const rows = tab === 'types'
    ? d.types.map(t => `<tr><td>${esc(t.brand || '—')}</td><td><b>${esc(t.model)}</b></td><td class="num">${fmtInt(t.uHeight)}</td><td>${esc(RK_FACE[t.face] || '—')}</td>
        <td class="num">${t.ratedW == null ? '—' : fmtInt(t.ratedW)}</td><td class="num">${t.weightKg == null ? '—' : fmtNum(t.weightKg, 1)}</td><td class="num">${fmtInt(t.assets)}</td>
        <td><button class="btn btn-ghost btn-sm" type="button" data-rk-type-edit="${t.id}" aria-label="${esc(`Sửa mẫu ${t.model}`)}"><i data-lucide="pencil"></i></button>
        <button class="btn btn-ghost btn-sm" type="button" data-rk-type-del="${t.id}" aria-label="${esc(`Xoá mẫu ${t.model}`)}"><i data-lucide="trash-2"></i></button></td></tr>`).join('')
    : d.suggestions.map((x, i) => `<tr><td><b>${esc(x.model)}</b>${x.brand ? `<span class="muted-sub">${esc(x.brand)}</span>` : ''}</td><td class="num">${fmtInt(x.assets)}</td>
        <td class="num">${x.uHint == null ? '—' : fmtInt(x.uHint)}</td><td class="num">${x.ratedW == null ? '—' : fmtInt(x.ratedW)}</td>
        <td><button class="btn btn-secondary btn-sm" type="button" data-rk-type-new="${i}">Tạo mẫu</button></td></tr>`).join('');
  const head = tab === 'types' ? '<th>Hãng</th><th>Model</th><th class="num">Cao (U)</th><th>Mặt</th><th class="num">W định mức một PSU</th><th class="num">Khối lượng (kg)</th><th class="num">Thiết bị</th><th><span class="sr-only">Thao tác</span></th>'
    : '<th>Model</th><th class="num">Thiết bị</th><th class="num">U gợi ý</th><th class="num">W đọc từ OME</th><th><span class="sr-only">Thao tác</span></th>';
  const tabs = [['types', `Mẫu (${fmtInt(d.types.length)})`], ['sugg', `Model chưa có mẫu (${fmtInt(d.suggestions.length)})`]]
    .map(([k, t]) => `<button class="hm-view" type="button" data-rk-types-tab="${k}" aria-pressed="${k === tab}">${esc(t)}</button>`).join('');
  uiPanelDialog('Mẫu thiết bị theo model', `<div class="hm-views rk-face" role="group" aria-label="Nhóm mẫu">${tabs}</div>
    <div class="table-scroll"><table class="data-table"><thead><tr>${head}</tr></thead><tbody>${rows || uiEmptyRow(tab === 'types' ? 8 : 5, tab === 'types' ? 'Chưa có mẫu.' : 'Mọi model đã có mẫu.')}</tbody></table></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>${tab === 'types' ? '<button class="btn btn-primary btn-sm" type="button" id="rkyNew"><i data-lucide="plus"></i>Thêm mẫu</button>' : ''}`);
  if (first) dlg.addEventListener('close', rkReload, { once: true });
  const save = async (fn) => { try { await fn(); await rkTypesDialog(tab); } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); } };
  if (tab === 'types') $('#rkyNew').onclick = () => rkTypeForm(null, tab);
  $('#spDialogBody').onclick = async (ev) => {
    const b = ev.target.closest('[data-rk-types-tab],[data-rk-type-edit],[data-rk-type-del],[data-rk-type-new]');
    if (!b) return;
    if (b.dataset.rkTypesTab) return rkTypesDialog(b.dataset.rkTypesTab, d);
    if (b.dataset.rkTypeNew) { const x = d.suggestions[Number(b.dataset.rkTypeNew)]; return rkTypeForm({ brand: x.brand, model: x.model, uHeight: x.uHint ?? 1, ratedW: x.ratedW, face: 'full' }, tab, true); }
    const t = d.types.find(y => y.id === Number(b.dataset.rkTypeEdit || b.dataset.rkTypeDel));
    if (b.dataset.rkTypeEdit) return rkTypeForm(t, tab);
    if (await uiConfirm(`Xoá mẫu ${t.model}?`, { okLabel: 'Xoá mẫu' })) save(() => api.racks.deleteType(t.id));
  };
}

/* t = the template to edit; fresh = t only prefills a new one (from a suggestion). */
function rkTypeForm(t, tab, fresh = false) {
  const edit = t && !fresh;
  uiPanelDialog(edit ? `Sửa mẫu — ${esc(t.model)}` : 'Thêm mẫu thiết bị', `<div class="form-grid-aligned">
      ${rkField('rkyBrand', 'Hãng', t && t.brand, 'maxlength="64"')}
      ${rkField('rkyModel', 'Model', t && t.model, 'maxlength="128" required')}
      ${rkField('rkyH', 'Cao (U)', t ? t.uHeight : 1, 'type="number" min="0" max="20" step="1"', '0 U cho PDU / thiết bị không chiếm U.')}
      ${rkSelect('rkyFace', 'Mặt', Object.entries(RK_FACE), t ? t.face : 'full')}
      ${rkField('rkyW', 'W định mức một PSU', t && t.ratedW, 'type="number" min="0" max="100000" step="1"')}
      ${rkField('rkyKg', 'Khối lượng (kg)', t && t.weightKg, 'type="number" min="0" max="2000" step="0.1"')}
      ${rkField('rkyNotes', 'Ghi chú', t && t.notes, 'maxlength="500"')}</div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" id="rkyBack">Quay lại</button><button class="btn btn-primary btn-sm" type="button" id="rkySave">${edit ? 'Lưu' : 'Thêm'}</button>`);
  $('#rkyBack').onclick = () => rkTypesDialog(tab);
  $('#rkySave').onclick = async () => {
    const g = (id) => $(id).value.trim();
    const body = { brand: g('#rkyBrand'), model: g('#rkyModel'), uHeight: g('#rkyH'), face: $('#rkyFace').value, ratedW: g('#rkyW'), weightKg: g('#rkyKg'), notes: g('#rkyNotes') };
    try { await (edit ? api.racks.updateType(t.id, { body }) : api.racks.createType({ body })); await rkTypesDialog(tab); }
    catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
}

/* Bulk placement from Excel (admin): preview never writes, "Ghi" sends the same file + flag again. */
function rkImportDialog() {
  let file = null;
  uiPanelDialog('Nhập vị trí thiết bị từ Excel', `<p class="muted-sub">Điền tủ (cột Rack) và U bắt đầu cho từng thiết bị trong file mẫu; dòng để trống cột Rack bị bỏ qua.</p>
    <p><button class="btn btn-secondary btn-sm" type="button" id="rkxTpl"><i data-lucide="download"></i>Tải file mẫu</button></p>
    ${uiDropzone('rkxFile', 'Chọn file .xlsx', 'Tối đa 5 MB', '.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    <label class="infra-check"><input type="checkbox" id="rkxMove"> Cho phép dời thiết bị đã có vị trí</label>
    <div id="rkxOut"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-secondary btn-sm" type="button" id="rkxPrev" disabled>Xem trước</button><button class="btn btn-primary btn-sm" type="button" id="rkxSave" disabled>Ghi</button>`);
  const msg = $('#spDialogMsg'), reset = () => { $('#rkxSave').disabled = true; $('#rkxOut').innerHTML = ''; };
  const send = () => { const fd = new FormData(); fd.append('file', file); return { query: { allowMove: $('#rkxMove').checked }, body: fd }; };
  $('#rkxTpl').onclick = () => api.racks.importTemplate.download();
  $('#rkxFile').addEventListener('change', (e) => { file = e.target.files[0] || null; $('#rkxPrev').disabled = !file; reset(); });
  $('#rkxMove').addEventListener('change', reset);
  $('#rkxPrev').onclick = async () => {
    uiSetStatus(msg, 'Đang đọc file…');
    try {
      const p = await api.racks.importPreview(send()), c = p.counts;
      $('#rkxOut').innerHTML = rkImportHtml(p);
      $('#rkxSave').disabled = !(c.place + c.move);
      uiSetStatus(msg, c.place + c.move ? `Sẵn sàng ghi ${fmtInt(c.place + c.move)} thiết bị.` : 'Không có dòng nào ghi được.', c.place + c.move ? 'ok' : 'error');
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  };
  $('#rkxSave').onclick = async () => {
    $('#rkxSave').disabled = true;
    try {
      const r = await api.racks.importCommit(send()), c = r.counts;
      $('#spDialog').close();
      await rkReload();
      uiAlert(`Đã ghi: ${fmtInt(c.place)} đặt mới, ${fmtInt(c.move)} dời, ${fmtInt(c.same)} không đổi${c.error ? `; ${fmtInt(c.error)} dòng lỗi bị bỏ qua` : ''}.`);
    } catch (err) { uiSetStatus(msg, err.message, 'error'); $('#rkxSave').disabled = false; }
  };
}

function rkImportHtml(p) {
  const c = p.counts;
  const trs = p.rows.map(x => {
    const note = [x.status === 'move' && x.fromText ? `Từ ${x.fromText}` : '', x.reason, ...x.warnings].filter(Boolean);
    return `<tr><td class="num">${fmtInt(x.row)}</td><td><b>${esc(x.device || '—')}</b></td><td>${esc(x.rack || '—')}</td><td class="num">${esc(x.uText || '—')}</td><td>${esc(RK_FACE[x.face] || x.face || '—')}</td>
      <td>${x.status === 'error' ? uiTag('Lỗi') : uiTag(RK_IMPORT[x.status] || x.status)}</td><td>${note.map(esc).join('<br>') || '—'}</td></tr>`;
  }).join('');
  return `<p class="muted-sub">${fmtInt(c.place)} đặt mới · ${fmtInt(c.move)} dời · ${fmtInt(c.same)} không đổi · ${fmtInt(c.skipped)} bỏ qua dời · ${fmtInt(c.error)} lỗi${c.warn ? ` · ${fmtInt(c.warn)} có cảnh báo` : ''}</p>
    <div class="table-scroll"><table class="data-table"><thead><tr><th class="num">Dòng</th><th>Thiết bị</th><th>Tủ</th><th class="num">U</th><th>Mặt</th><th>Trạng thái</th><th>Ghi chú</th></tr></thead><tbody>${trs || uiEmptyRow(7, 'File không có dòng nào.')}</tbody></table></div>`;
}

async function rkRunFit() {
  const u = Number($('#rkU').value), w = Number($('#rkW').value), kgRaw = $('#rkKg').value.trim(), kg = kgRaw === '' ? undefined : Number(kgRaw);
  rkState.fitIn = { u: String($('#rkU').value), w: String($('#rkW').value), kg: kgRaw };
  if (!(u >= 1 && u <= 60) || !(w >= 1 && w <= 20000) || (kg !== undefined && !(kg >= 0 && kg <= 5000))) { uiSetStatus('#rkFitMsg', 'Số U từ 1 đến 60, công suất từ 1 đến 20.000 W, khối lượng từ 0 đến 5.000 kg.', 'error'); return; }
  try { rkState.fit = await api.racks.fit({ query: { u, w, kg, ...rkQuery() } }); } catch (err) { uiSetStatus('#rkFitMsg', err.message, 'error'); return; }
  const host = $('#rkFitMsg').closest('details');
  host.outerHTML = rkFitHtml();
  refreshIcons();
}

function rkBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const reload = async () => { mount.innerHTML = uiLoading(); await rkLoad(); rkRender(); };
  mount.addEventListener('toggle', (e) => { const key = e.target.dataset.rkFold; if (key) rkState.open[key] = e.target.open; }, true);
  mount.addEventListener('submit', (e) => { if (e.target.closest('[data-rk-fit]')) { e.preventDefault(); rkRunFit(); } });
  mount.addEventListener('click', async (e) => {
    const t = (sel) => e.target.closest(sel);
    let b;
    if (t('[data-rk-reload]')) { rkState.warn = []; return reload(); }
    if ((b = t('[data-rk-open]'))) { rkOpenFold(b.dataset.rkOpen); return; }
    if ((b = t('[data-rk-elev]'))) { api.racks.elevationPdf.download({ query: { rack: b.dataset.rkElev, ...rkQuery() } }, `ban-ve-${b.dataset.rkElev}.pdf`); return; }
    if ((b = t('[data-rk-dl]'))) { (b.dataset.rkDl.startsWith('catalog') ? api.dcAssets : api.racks)[b.dataset.rkDl].download({ query: rkQuery() }); return; }
    if ((b = t('[data-rk-go]'))) {      // verdict / finder → that rack, here (no reload)
      e.preventDefault(); rkState.sel = Number(b.dataset.rkGo); rkState.warn = []; rkDetail(true);
      if (uiSheetMode()) uiSheet($('#racksMount .hm-split'), true); else uiFocusDetail('#rkDetail');
      return;
    }
    if ((b = t('[data-rk-fit-place]'))) { rkPlaceForm(null, Number(b.dataset.rkFitPlace), rkFitPrefill(Number(b.dataset.rkFitPlace))); return; }
    if ((b = t('[data-rk-fit-hold]'))) { const id = Number(b.dataset.rkFitHold); rkResForm(id, null, { prefill: rkFitPrefill(id) }); return; }
    if (t('[data-rk-back]')) { uiSheet(t('.hm-split'), false); return; }
    if (t('[data-rk-add]')) { rkRackForm(null, { siteId: rkState.site && rkState.site !== 'none' ? Number(rkState.site) : null }); return; }
    if (t('[data-rk-sites]')) { rkSitesDialog(); return; }
    if (t('[data-rk-types]')) { rkTypesDialog(); return; }
    if (t('[data-rk-import]')) { rkImportDialog(); return; }
    if ((b = t('[data-rk-res-add]'))) { rkResForm(Number(b.dataset.rkResAdd), null); return; }
    if ((b = t('[data-rk-res-edit]'))) {
      const r = rkRacks().find(x => x.id === rkState.sel), h = r && r.reservations.find(x => x.id === Number(b.dataset.rkResEdit));
      if (h) rkResForm(r.id, h);
      return;
    }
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
    if ((b = t('[data-rk-check]'))) { rcOpen(rkRacks().find(r => r.id === Number(b.dataset.rkCheck))); return; }
    if ((b = t('[data-rk-clone]'))) { const src = rkRacks().find(r => r.id === Number(b.dataset.rkClone)); rkRackForm(null, rkCloneOf(src), src); return; }
    if ((b = t('[data-rk-place-in]'))) { rkPlaceForm(null, Number(b.dataset.rkPlaceIn)); return; }
    if ((b = t('[data-rk-partner-add]'))) { rkItemForm(Number(b.dataset.rkPartnerAdd), null, 'partner'); return; }
    if ((b = t('[data-rk-item-add]'))) { rkItemForm(Number(b.dataset.rkItemAdd), null); return; }
    if ((b = t('[data-rk-lens]'))) {
      rkState.lens = b.dataset.rkLens; uiSetPref('rackLens', rkState.lens);
      rkRender(false); $(`[data-rk-lens="${rkState.lens}"]`)?.focus(); return;
    }
    if (t('[data-rk-lens-retry]')) { rkState.ovErr = null; rkRender(false); return; }
    if (t('[data-rk-tall]')) {
      rkState.tall = !rkState.tall;
      const r = rkRacks().find(x => x.id === rkState.sel);
      if (r) { $('#rkDiagramBox').innerHTML = rkDiagram(r, uiCanEdit('dcim')); refreshIcons(); $('[data-rk-tall]')?.focus(); }
      return;
    }
    if ((b = t('[data-rk-face]'))) {
      rkState.face = b.dataset.rkFace;
      const r = rkRacks().find(x => x.id === rkState.sel), box = $('#rkDiagramBox');
      if (r && box) { box.innerHTML = rkDiagram(r, uiCanEdit('dcim')); refreshIcons(); $(`[data-rk-face="${rkState.face}"]`)?.focus(); }
      return;
    }
    if ((b = t('[data-rk-find]'))) {      // a position error → its device on the diagram, on the face that shows it
      const id = b.dataset.rkFind, r = rkRacks().find(x => x.id === rkState.sel), d = r && r.devices.find(x => x.uid === id);
      if (d && ['front', 'rear'].includes(d.face) && d.face !== rkState.face) { rkState.face = d.face; $('#rkDiagramBox').innerHTML = rkDiagram(r, uiCanEdit('dcim')); refreshIcons(); }
      const at = document.querySelector(`[data-rk-uid="${CSS.escape(id)}"]`);
      uiGoTo(at);
      return;
    }
    if ((b = t('[data-rk-edit]'))) {
      const r = rkRacks().find(x => x.id === rkState.sel), dev = r && r.devices.find(x => x.uid === b.dataset.rkEdit);
      if (dev) (dev.passive ? rkItemForm(r.id, dev) : rkPlaceForm({ ...dev, rackId: r.id }, r.id));
      return;
    }
    if ((b = t('[data-rk-del]'))) {
      const r = rkRacks().find(x => x.id === Number(b.dataset.rkDel));
      if (!await uiConfirm(`Xoá tủ rack ${r.name}? Thiết bị trong tủ mất vị trí, công suất khai tay vẫn giữ. Thiết bị thụ động trong tủ bị xoá.`, { okLabel: 'Xoá tủ rack' })) return;
      return rkAct(async () => { await api.racks.deleteRack(r.id); rkState.sel = null; rkState.warn = []; });
    }
    if ((b = t('[data-rk-lot]'))) {
      const model = b.dataset.rkLot, list = rkLots(rkState.data.omeMissing)[model] || [];
      await uiRequire('dcassets');
      await dcReceive(null, () => reload(), { category: 'server', brand: 'Dell', model, rows: list.map(m => `${m.serviceTag}; ${(m.name || '').replace(/[;\t\r\n]+/g, ' ')}`).join('\n') });
      return;
    }
    if ((b = t('[data-rk-create]'))) {
      const m = rkState.data.omeMissing[Number(b.dataset.rkCreate)];
      await uiRequire('dcassets');
      await dcCreate({ category: 'server', brand: 'Dell', model: m.model, serial: m.serviceTag, deviceId: m.name, qty: 1, removed: false }, () => reload());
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
