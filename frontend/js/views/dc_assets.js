/* =========================================================
   Tài sản → Thiết bị Data Center: danh sách nhập từ Excel, tuổi theo chính sách Green (≥ 5 năm),
   bảo hành phần cứng / license – firmware ghép theo số serial với Opex.
   Data: assets/dc (list), assets/dc/import/preview|commit (admin).
   ========================================================= */
const DC_F0 = { q: '', cat: '', kind: '', age: '', level: '', onlyIssues: false, showRemoved: false };      // list filters, also what a clone clears
const DC_URL = ['q', 'cat', 'kind', 'age', 'level', 'issues', 'removed'];      // list filters kept in the hash
const DC_URL_KEY = { issues: 'onlyIssues', removed: 'showRemoved' };
const dcOnPage = () => !$('#viewDcAssets')?.classList.contains('hidden');
function dcSyncUrl() {
  if (dcOnPage()) uiSetHashParams(Object.fromEntries(DC_URL.map(k => { const v = dcState[DC_URL_KEY[k] || k]; return [k, v === true ? '1' : v || '']; })));
}
const dcState = { data: null, kinds: null, warranty: null, wCase: '', error: null, ...DC_F0, file: null, sel: new Set(), cur: null };
/* [code, name] pairs; keep: a device's current code stays selectable even when the catalogue lost it (e.g. after a restore). */
const dcCats = (keep) => {
  const c = dcState.kinds && dcState.kinds.categories;
  const list = c ? c.map(x => [x.code, x.name]) : [];
  if (keep && !list.some(([k]) => k === keep)) list.push([keep, keep]);
  return list;
};
const dcCatName = (code) => (dcCats().find(([c]) => c === code) || [0, code])[1];
const dcKinds = () => (dcState.kinds && dcState.kinds.kinds) || [];
const dcInp = (id, label, val, extra = '') => `<label class="field"><span>${esc(label)}</span><input id="${id}" value="${esc(val ?? '')}" ${extra}></label>`;
const dcOpt = (v, t, cur) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`;
const DC_AGE = { le3: '≤ 3 năm', '3to5': '3 – 5 năm', ge5: '≥ 5 năm', unknown: 'Chưa có ngày' };
const DC_REASONS = { budget: 'Vượt ngân sách', good: 'Thiết bị còn tốt', support: 'Hãng còn hỗ trợ', project: 'Chờ dự án / chuyển đổi khác', other: 'Lý do khác' };
const DC_SPEND_RANK = { none: 0, viewer: 1, editor: 2, approver: 3, admin: 4 };
/* Lifecycle decisions: admin or a spend editor (budget planners). */
const dcCanDecide = () => uiCanEdit('dcim') || (typeof currentUser !== 'undefined' && currentUser && (DC_SPEND_RANK[currentUser.spendRole] || 0) >= 2);
const DC_COV = { active: ['ok', 'AN TOÀN', 'Còn hiệu lực'], planned: ['warn', 'THEO DÕI', 'Chưa bắt đầu'], expired: ['bad', 'CẢNH BÁO', 'Đã hết hạn'], none: ['', 'Chưa ghép', 'Chưa ghép'] };

async function dcLoad() {
  try {
    [dcState.data, dcState.warranty, dcState.kinds] = await Promise.all([api.dcAssets.listAssets(), api.dcAssets.warrantyCheck().catch(() => null),
      api.dcAssets.listKinds().catch(() => null)]);
    // DX-9: supplier picker (form / bulk edit are admin-only); the list comes only with Chi phí access
    dcState.vendors = uiCanEdit('dcim') && dcState.data.vendors || null;
    dcState.error = null;
  } catch (err) { dcState.error = err.message; }
}

async function renderDcAssetsView() {
  const mount = $('#dcAssetsMount');
  if (!mount) return;
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (DC_URL.some(k => q.has(k))) {      // a reload or a deep link (?cat= ?level=): the URL is the whole filter
    Object.assign(dcState, DC_F0);
    DC_URL.filter(k => q.has(k)).forEach(k => { const at = DC_URL_KEY[k] || k; dcState[at] = typeof DC_F0[at] === 'boolean' ? q.get(k) !== '0' : q.get(k); });
  }
  if (q.get('warranty')) dcState.wCase = q.get('warranty');
  if (q.get('id')) dcState.cur = Number(q.get('id'));
  dcBind();
  if (!dcState.data) { mount.innerHTML = uiLoading(); await dcLoad(); }
  dcRender(!!q.get('id'));
}

/* DX-1: the rack slot (text from racks.text.slot_text), linked to the rack on Trung tâm dữ liệu → Sơ đồ & tủ. */
const dcRackText = (a) => (a.rackId ? `<a class="inline-link" href="${uiRackHref(a.rackId)}">${esc(a.rackText)}</a>` : '');

function dcKpis(s, d) {
  const limit = Math.round(d.limitMonths / 12);
  const active = s.total || 0;
  return uiKpiStrip([
    { label: 'Thiết bị đang dùng', valueHtml: `${fmtInt(active)}<small>thiết bị</small>`, subHtml: `${fmtInt(s.removed - (s.transferred || 0))} đã thanh lý${s.transferred ? ` · ${fmtInt(s.transferred)} luân chuyển HN` : ''} · ${fmtInt(s.linked)} có hợp đồng ghép SN` },
    uiAgedCell(s, limit),
    { label: '3 – 5 năm', valueHtml: `${fmtInt(s['3to5'])}<small>thiết bị</small>`, subHtml: `${fmtInt(s.warn)} sắp đủ ${limit} năm hoặc hết bảo hành / license`,
      status: s.warn ? { cls: 'warn', text: 'THEO DÕI' } : null },
    { label: '≤ 3 năm', valueHtml: `${fmtInt(s.le3)}<small>thiết bị</small>`, subHtml: s.unknown ? `${fmtInt(s.unknown)} thiết bị chưa có ngày đưa vào dùng` : 'Trong vòng đời' },
    { label: 'Bảo hành phần cứng', valueHtml: `${fmtInt(s.hwActive)}<small>/ ${fmtInt(s.hwActive + s.hwExpired + s.hwNone)}</small>`,
      subHtml: `${fmtInt(s.hwExpired)} hết hạn · ${fmtInt(s.hwNone)} chưa ghép Opex${s.noCover ? ` · ${fmtInt(s.noCover)} không mua bảo hành` : ''}` },
  ].filter(Boolean));
}

/* One sentence: the worst of what the KPI strip counts. */
function dcVerdict(s, d, w) {
  const limit = Math.round(d.limitMonths / 12), total = s.total || 0;
  const unk = s.noData || 0, lv = s.level || 'ok';      // level: dc_assets.fleet_level (also Trung tâm dữ liệu → Tổng quan)
  const noDate = unk ? `${fmtInt(unk)} thiết bị chưa có ngày đưa vào dùng, nên chưa đánh giá được vòng đời.` : '';
  const text = !(s.ge5 || s.warn) ? (lv === 'ok' ? `Không thiết bị nào dùng từ ${limit} năm hoặc sắp hết bảo hành.` : '')
    : `${fmtInt(s.ge5)} thiết bị dùng từ ${limit} năm${s.crit ? `, ${fmtInt(s.crit)} không còn bảo hành phần cứng` : ''}${s.warn ? `; ${fmtInt(s.warn)} sắp đủ ${limit} năm hoặc hết bảo hành` : ''}.`;
  const war = w && w.configured && w.items.length ? dcWarrantySummary(w) : null;
  const top = war ? uiWorst(lv, war.worst) : lv, raised = top !== lv;      // never milder than the Dell ↔ Opex findings below
  const need = war ? `${fmtInt(war.n)} máy chủ cần đối chiếu bảo hành Dell` : '';
  return uiVerdict(top, `${fmtInt(total)} thiết bị đang dùng`, [raised ? `${need} (mức ${uiLevelWord(war.worst)}).` : '', text, noDate].filter(Boolean).join(' '),
    war && !raised ? [`${need}.`] : [], 'Kết luận thiết bị Data Center',
    `${unk && uiCanEdit('dcim') ? `<button class="btn btn-primary btn-sm" type="button" data-dc-fill-date>Điền ngày cho ${fmtInt(unk)} thiết bị</button> ` : ''}${war ? '<button class="link-btn" type="button" data-scroll-to="dcWarranty">Xem đối chiếu bảo hành</button>' : ''}`);
}

function dcCov(c, d) {
  const [tone, word, text] = DC_COV[c.state] || DC_COV.none;
  const date = c.endDate ? `đến ${dcDate(c.endDate)}` : '';
  const ref = d.opexDetail && c.code ? `<a href="${esc(dcLink('spend-opex', 'code=' + encodeURIComponent(c.code)))}">${esc(c.code)}</a>` : '';
  return `${tone ? uiPill(tone, word, text) : `<span class="muted-sub">${esc(text)}</span>`}${date || ref ? `<span class="muted-sub">${[ref, esc(date)].filter(Boolean).join(' · ')}</span>` : ''}`;
}

const dcDate = (iso) => iso ? iso.split('-').reverse().join('/') : '—';
const dcLink = (page, query) => (typeof homeLink === 'function' ? homeLink(page, query) : `#/${page}?${query}`);

function dcFiltered(items) {
  const q = dcState.q.trim().toLowerCase();
  return items.filter(a => (dcState.showRemoved || !a.removed)
    && (!dcState.cat || a.category === dcState.cat)
    && (!dcState.kind || (dcState.kind === '-' ? !a.kind : a.kind === dcState.kind))
    && (!dcState.age || a.ageBucket === dcState.age)
    && (!dcState.level || !a.component && (dcState.level === 'nodata' ? a.noData : a.level === dcState.level && !a.noData))      // no data is its own group, never "AN TOÀN"
    && (!dcState.onlyIssues || a.level !== 'ok')
    && (!q || [a.deviceId, a.serial, a.assetTag, a.assetTagPrev, a.kind, a.kindName, a.brand, a.vendorName, a.model, a.business, a.location, a.env].join(' ').toLowerCase().includes(q)));
}

/* Status word of a device in the list. */
const dcStatusText = (a) => (a.removed ? (a.disposedOn ? `${a.exitKind === 'transfer' ? 'Luân chuyển HN' : 'Thanh lý'} ${dcDate(a.disposedOn)}` : 'Đã thanh lý') : a.noData ? 'Chưa đủ dữ liệu' : a.levelText);
/* The devices on screen for a file: ids + the filter in words, every value comes from the server. The list is read again first, so the
   filter and the file see the same data; a failed read leaves the page as it was. */
async function dcShown() {
  dcState.data = await api.dcAssets.listAssets();
  const sel = (id) => uiSelectText($(id), { skipEmpty: true });
  const filters = [['Tìm', dcState.q.trim()], ['Nhóm', sel('#dcCat')], ['Loại', sel('#dcKind')], ['Trạng thái', sel('#dcLevel')], ['Tuổi', sel('#dcAge')],
    ['Chỉ mục cần xử lý', dcState.onlyIssues && 'có']].filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`);
  const ids = dcFiltered(dcState.data.items).map(a => a.id);
  dcRender();
  return { ids, filters };
}
async function dcExport() {
  if (dcState.exporting) return;
  dcState.exporting = true;
  try {
    const { ids, filters } = await dcShown();
    if (!ids.length) { uiAlert('Không còn thiết bị khớp bộ lọc.'); return; }
    filters.push(`Thiết bị đã thanh lý, luân chuyển: ${dcState.showRemoved ? 'có hiện' : 'không gồm'}`);
    await api.dcAssets.listXlsx.download({ body: { ids, filters: filters.join(' · ') } }, 'ICO_Danh_sach_thiet_bi.xlsx');
  } catch (err) { uiFail('Chưa xuất được Excel', err, dcExport); }
  finally { dcState.exporting = false; }
}

const dcAddButtons = (admin) => (admin ? `<button class="btn btn-secondary btn-sm" type="button" data-dc-add><i data-lucide="plus"></i>Thêm thiết bị</button>
        <button class="btn btn-secondary btn-sm" type="button" data-dc-receive><i data-lucide="package-plus"></i>Nhận theo lô</button>
        <button class="btn btn-secondary btn-sm" type="button" data-dc-import><i data-lucide="upload"></i>Nhập Excel</button>` : '');

/* openSheet: a deep link (?id=) opens the detail as a sheet on phones. */
function dcRender(openSheet) {
  const mount = $('#dcAssetsMount');
  if (!mount) return;
  if (dcState.error) { mount.innerHTML = uiError(dcState.error); return; }
  const d = dcState.data;
  const admin = uiCanEdit('dcim');
  const head = `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Thiết bị Data Center</div>
      <p class="panel-sub">Nhập từ Excel. Tuổi tính từ ngày đưa vào dùng; bảo hành ghép theo serial với Opex.</p></div>
      <div class="panel-toolbar infra-toolbar">${dcAddButtons(admin)}${uiMoreMenu([admin && { attr: 'data-dc-kinds', label: 'Loại & mã tài sản' }, { attr: 'data-dc-reload', label: 'Tải lại' }])}</div></div>`;
  if (!d.items.length) {
    const omeN = dcState.warranty && dcState.warranty.items ? dcState.warranty.items.length : 0;
    const how = admin ? 'bấm “Nhập Excel” để nạp danh sách tài sản Data Center hoặc “Thêm thiết bị” để nhập tay' : 'quản trị viên nhập danh sách từ Excel hoặc nhập tay';
    mount.innerHTML = `<section class="panel">${head}${omeN
      ? uiNote(`Sổ thiết bị chưa nhập; dưới đây là ${fmtInt(omeN)} máy chủ đọc từ Dell OME. Để có sổ đầy đủ, ${how}.`)
      : uiEmpty(`Chưa có thiết bị — ${how}.`)}</section>
      ${dcWarrantyHtml(dcState.warranty, true)}`;
    refreshIcons();
    return;
  }
  dcSyncUrl();
  const list = dcFiltered(d.items);
  const pick = dcCanDecide();
  const ids = new Set(d.items.map(a => a.id));
  [...dcState.sel].forEach(id => { if (!ids.has(id)) dcState.sel.delete(id); });      // after a reload / delete
  const shown = list.slice(0, 1000);
  dcState.shown = shown.map(a => a.id);
  const rows = shown.map(a => `<li class="hm-row${pick ? ' has-pick' : ''}" role="option" id="dc-${esc(a.id)}" data-dc-id="${esc(a.id)}" aria-selected="${a.id === dcState.cur}">
      <span class="hm-lv lv-${a.removed || a.noData ? 'na' : esc(a.level)}" aria-hidden="true"></span>${pick ? `<input type="checkbox" class="hm-pick" tabindex="-1" data-dc-sel="${esc(a.id)}"${dcState.sel.has(a.id) ? ' checked' : ''} aria-label="Chọn ${esc(a.deviceId || a.serial || '')}">` : ''}
      <span class="hm-t">${a.host && typeof uiEntityLink === 'function' ? uiEntityLink('host', a.host, a.vcenterKey) : esc(a.deviceId || '—')}</span>
      <span class="hm-r"><b>${esc(dcStatusText(a))}</b>${esc(a.ageText)}</span>
      <span class="hm-m">${uiDeviceIcon(a.draw)} ${esc([[a.brand, a.model].filter(Boolean).join(' '), a.serial, a.kindName || a.kind, a.business || a.categoryLabel, a.env, a.location].filter(Boolean).join(' · '))}</span></li>`).join('');
  const allOn = shown.length > 0 && shown.every(a => dcState.sel.has(a.id));
  const keep = uiSheetKeep(mount);
  const limitY = Math.round(d.limitMonths / 12), warnY = Math.round(d.warnMonths / 12);
  const more = `<details class="ui-listbar-more"${dcState.kind || dcState.age || dcState.showRemoved ? ' open' : ''}><summary>Lọc thêm</summary><div class="ui-listbar-more-body">
      ${uiSelectField('dcKind', 'Loại thiết bị', `${dcOpt('', 'Mọi loại', dcState.kind)}${dcKinds().map(k => dcOpt(k.code, k.name, dcState.kind)).join('')}${dcOpt('-', 'Chưa phân loại', dcState.kind)}`)}
      ${uiSelectField('dcAge', 'Tuổi thiết bị', `${dcOpt('', 'Mọi độ tuổi', dcState.age)}${Object.entries(DC_AGE).map(([k, t]) => dcOpt(k, t, dcState.age)).join('')}`)}
      <label class="infra-check"><input type="checkbox" id="dcRemoved"${dcState.showRemoved ? ' checked' : ''}> Hiện thiết bị đã thanh lý / luân chuyển</label></div></details>`;
  const bar = uiListBar({ qAttr: 'id="dcQ"', q: dcState.q, placeholder: 'Tên, SN, asset tag, model…', issuesAttr: 'id="dcIssues"', issues: dcState.onlyIssues,
    extra: uiPhoneFold(`${uiSelectField('dcCat', 'Nhóm thiết bị', `${dcOpt('', 'Mọi nhóm', dcState.cat)}${dcCats(dcState.cat).map(([c, t]) => dcOpt(c, t, dcState.cat)).join('')}`)}
      ${uiSelectField('dcLevel', 'Trạng thái', `${dcOpt('', 'Mọi trạng thái', dcState.level)}${dcOpt('crit', 'VƯỢT NGƯỠNG', dcState.level)}${dcOpt('bad', 'CẢNH BÁO', dcState.level)}${dcOpt('warn', 'THEO DÕI', dcState.level)}${dcOpt('ok', 'AN TOÀN', dcState.level)}${dcOpt('nodata', 'Chưa đủ dữ liệu', dcState.level)}`)}${more}`, { label: 'Bộ lọc', active: [dcState.cat, dcState.level, dcState.kind, dcState.age, dcState.showRemoved].filter(Boolean).length }) });
  const rule = `Ngưỡng: dùng từ ${limitY} năm CẢNH BÁO (không còn bảo hành phần cứng: VƯỢT NGƯỠNG), từ ${warnY} năm THEO DÕI. Thiết bị đủ ${limitY} năm trong năm kế hoạch được gợi ý ở Ngân sách → Ngân sách năm sau → “Thay thế thiết bị” (Capex). Bảo hành / license: Opex có số serial trùng${d.opexDetail ? '' : ' (chi tiết hợp đồng cần quyền xem Chi phí)'}.`;
  const split = `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Thiết bị Data Center"><div class="hm-list">
        ${pick ? `<div class="hm-bulk"><label><input type="checkbox" id="dcSelAll"${allOn ? ' checked' : ''}> Chọn tất cả đang hiện</label></div><div class="dc-bulk" id="dcBulk" role="status"></div>` : ''}
        ${rows ? `<ul class="hm-rows" id="dcList" role="listbox" tabindex="0" aria-label="Thiết bị Data Center">${rows}</ul>` : uiNoMatch(d.items.length, 'data-dc-clear', 'thiết bị')}
        <p class="hm-hint"><span>${fmtInt(list.length)} / ${fmtInt(d.items.length)} thiết bị${list.length > 1000 ? ' (hiện 1.000 dòng đầu)' : ''} ${uiInfo(rule, 'Ngưỡng tuổi và bảo hành')}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển${pick ? ' · <kbd>Space</kbd> chọn' : ''}</span></p></div>
        <div class="hm-detail" id="dcDetail" aria-live="polite">${uiEmpty('Chọn một thiết bị ở danh sách bên trái.')}</div></section>`;
  mount.innerHTML = `${uiListPage({ verdict: dcVerdict(d.summary, d, dcState.warranty), title: `Danh sách thiết bị ${uiInfo('Nhập từ Excel. Tuổi tính từ ngày đưa vào dùng; bảo hành ghép theo serial với Opex.', 'Danh sách thiết bị')}`,
      actions: uiPhoneFold(`${dcAddButtons(admin)}
        ${uiMoreMenu([{ attr: 'data-dc-report="catalogPdf"', label: 'Danh mục thiết bị: tuổi, bảo hành (PDF)', title: 'Danh mục thiết bị theo loại và bản vẽ từng tủ rack' },
          { attr: 'data-dc-report="catalogXlsx"', label: 'Danh mục thiết bị: tuổi, bảo hành (Excel)', title: 'Danh mục thiết bị theo loại và bản vẽ từng tủ rack' },
          { attr: 'data-dc-report="agedPdf"', label: `Thiết bị từ ${limitY} năm (PDF)`, title: 'Đánh giá và đề xuất thay thế' },
          { attr: 'data-dc-report="agedXlsx"', label: `Thiết bị từ ${limitY} năm (Excel)`, title: 'Đánh giá và đề xuất thay thế' },
          { attr: 'data-dc-xlsx', label: `Danh sách đang lọc (Excel)` },
          { attr: 'data-dc-inventory', label: 'Biên bản kiểm kê (PDF, Excel)', title: 'Các thiết bị đang lọc, để điền tay và ký ba bên ITD, ADM, FAD' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}
        ${uiMoreMenu([admin && { attr: 'data-dc-kinds', label: 'Loại & mã tài sản' }, admin && { attr: 'data-dc-suggest', label: 'Đề xuất điền dữ liệu' },
          d.summary.ge5 && { attr: 'data-dc-mail', label: 'Soạn email trình', title: `Hiện trạng, đề xuất và thiết bị dùng từ ${limitY} năm` }, { attr: 'data-dc-reload', label: 'Tải lại' }])}`, { label: 'Thao tác' }), bar, split })}
    ${dcKpis(d.summary, d)}
    ${dcWarrantyHtml(dcState.warranty)}`;
  uiPhoneRows(mount.querySelector('.dc-wtable'), 5);
  dcBulkBar();
  refreshIcons();
  if ($('#dcList')) {      // a redraw keeps the open detail; a wide screen opens the first row when nothing is picked
    if (!openSheet) { const k = uiListPick('#dcList', 'dcId', dcState.cur); dcState.cur = k ? Number(k) : null; }
    keep();
    if (dcState.cur !== null && dcState.shown.includes(dcState.cur)) dcSelect(dcState.cur, !!openSheet);
  }
}

/* Selection bar: how many devices are ticked (across filters) and the bulk decision. */
function dcBulkBar() {
  const bar = $('#dcBulk');
  if (!bar) return;
  const n = dcState.sel.size;
  bar.innerHTML = n ? `<span><b>${fmtInt(n)}</b> thiết bị đã chọn</span>
      <button class="btn btn-primary btn-sm" type="button" data-dc-bulk>Cập nhật quyết định</button>
      ${uiCanEdit('dcim') ? '<button class="btn btn-secondary btn-sm" type="button" data-dc-edit>Sửa hàng loạt</button>' : ''}
      <button class="btn btn-ghost btn-sm" type="button" data-dc-clear>Bỏ chọn</button>`
    : '';
  bar.classList.toggle('active', n > 0);
  const all = $('#dcSelAll');
  if (all) {
    const shown = dcState.shown || [];
    const on = shown.filter(id => dcState.sel.has(id)).length;
    all.checked = shown.length > 0 && on === shown.length;
    all.indeterminate = on > 0 && on < shown.length;
  }
}

function dcBulkDecision() {
  const ids = [...dcState.sel];
  if (!ids.length) return;
  const items = dcState.data.items.filter(a => dcState.sel.has(a.id));
  const names = items.slice(0, 4).map(a => a.deviceId || a.serial).join(', ') + (items.length > 4 ? ` và ${items.length - 4} thiết bị khác` : '');
  dcDecisionForm({ title: `Quyết định — ${fmtInt(ids.length)} thiết bị`, subtitle: names, base: { ids }, current: null,
    onDone: async () => { dcState.sel.clear(); await dcLoad(); dcRender(); } });
}

/* Bulk edit (admin): switch on the fields to change, preview old → new per device, then apply. Same rules as the server (dc_assets.BULK_COLS). */
const DC_BE_LABEL = { category: 'Nhóm', business: 'Chức năng', env: 'Môi trường', bizType: 'Khối', brand: 'Hãng', vendorId: 'Nhà cung cấp', kind: 'Loại thiết bị',
  siteId: 'Địa điểm (Site)', acquiredOn: 'Ngày đưa vào dùng', location: 'Ghi chú vị trí', notes: 'Ghi chú' };
const DC_BE_ROWS = 300;
const dcFieldText = (f, v) => v === null || v === undefined || v === '' ? '—'
  : f === 'siteId' ? ((((dcState.kinds || {}).sites || []).find(x => x.id === v) || {}).name || v)
  : f === 'vendorId' ? dcVendorName(v)
  : f === 'kind' ? ((dcKinds().find(x => x.code === v) || {}).name || v)
  : f === 'category' ? dcCatName(v) : f === 'acquiredOn' ? dcDate(v) : f === 'removed' ? 'Đã thanh lý' : v;
/* Side effects of writing ledger cells (server `bulk_warnings`); also the confirm box of Đề xuất (dcim_suggest.js). */
function dcBulkWarnings(w) {
  return [[w.plan, 'đang / sắp vào Kế hoạch năm sau đổi Nhóm / Chức năng / Ngày: dòng kế hoạch đã nhập tiền có thể thành “cũ” khi làm mới.'],
    [w.rackSite, 'đã đặt vào tủ rack: site hiệu lực vẫn theo tủ.'],
    [w.cmdbGroup, 'đổi nhóm máy chủ / lưu trữ: liên kết sổ CI đổi ở lượt dựng sau.'],
    [w.recode, 'có asset tag: lần Đổi mã toàn bộ sau có thể đề xuất mã mới.'],
    [w.component, 'là thành phần: tuổi vẫn tính theo thiết bị cha.']]
    .filter(([c]) => c > 0).map(([c, t]) => uiNote(`${fmtInt(c)} thiết bị ${t}`, 'warn')).join('');
}

function dcBulkEdit(first) {
  const ids = [...dcState.sel];
  if (!ids.length) return;
  const all = dcState.data.items, items = all.filter(a => dcState.sel.has(a.id));
  const visible = new Set(dcFiltered(all).map(a => a.id));
  const hidden = items.filter(a => !visible.has(a.id)).length;
  const names = items.slice(0, 4).map(dcName).join(', ') + (items.length > 4 ? ` và ${items.length - 4} thiết bị khác` : '');
  const kindList = dcKinds(), siteList = (dcState.kinds && dcState.kinds.sites) || [];
  const on = (k) => `<span><input type="checkbox" data-be-on="${k}" aria-label="Đổi ${esc(DC_BE_LABEL[k])}"> ${esc(DC_BE_LABEL[k])}</span>`;
  const inp = (k, extra = '') => `<label class="field">${on(k)}<input id="dcb_${k}" disabled ${extra}></label>`;
  const sel = (k, options) => `<label class="field">${on(k)}<select id="dcb_${k}" disabled>${options}</select></label>`;
  uiPanelDialog(`Sửa hàng loạt — ${fmtInt(ids.length)} thiết bị`, `
    <p class="muted-sub">${esc(names)}${hidden ? ` · ${fmtInt(hidden)} thiết bị đang bị bộ lọc ẩn` : ''}</p>
    <div id="dcbForm">
      <div class="form-grid-aligned dc-form">
        ${sel('category', dcOpt('', '— Chọn nhóm —') + dcCats().map(([c, t]) => dcOpt(c, t)).join(''))}
        ${inp('business', 'maxlength="128"')}
        ${inp('env', 'maxlength="16" list="dcEnvList"')}
        ${inp('bizType', 'maxlength="32"')}
        ${inp('brand', 'maxlength="64"')}
        ${dcState.vendors ? sel('vendorId', dcVendorOpts(null)) : ''}
        ${dcState.kinds ? sel('kind', dcOpt('', '— Chưa phân loại —') + kindList.map(k => dcOpt(k.code, k.name)).join('')) : ''}
        ${dcState.kinds ? sel('siteId', dcOpt('', '— Theo tủ rack / vị trí —') + siteList.map(x => dcOpt(x.id, `${x.code} — ${x.name}`)).join('')) : ''}
        ${inp('acquiredOn', 'data-date')}
        ${inp('location', 'maxlength="128"')}
        <label class="field sp-span2">${on('notes')}<span class="dc-tag-row"><input id="dcb_notes" maxlength="500" disabled>
          <select id="dcbMode" disabled aria-label="Cách ghi chú"><option value="append">Thêm vào cuối</option><option value="replace">Thay toàn bộ</option></select></span></label>
      </div>
      <datalist id="dcEnvList"><option value="PROD"><option value="BETA"><option value="UAT"><option value="DEV"></datalist>
      <p class="muted-sub dc-form-help">Chỉ trường đã bật mới đổi; bật mà để trống là xoá giá trị (trừ Nhóm và Ngày). Thiết bị đến từ Excel: lần nhập sau ghi đè Nhóm, Chức năng, Môi trường, Khối, Hãng, Ngày, Vị trí, Ghi chú. Không sửa hàng loạt tên, SN, asset tag, số lượng, tình trạng, model, thiết bị cha.</p>
    </div>
    <div id="dcbPrev" class="hidden"></div>`,
  `<span class="src-spacer"></span><span id="dcbAct1"><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
     <button class="btn btn-primary btn-sm" type="button" id="dcbPreview">Xem trước</button></span>
   <span id="dcbAct2" class="hidden"><button class="btn btn-ghost btn-sm" type="button" id="dcbBack">Quay lại</button>
     <button class="btn btn-primary btn-sm" type="button" id="dcbApply">Áp dụng</button></span>`);
  const msg = $('#spDialogMsg'), form = $('#dcbForm'), prev = $('#dcbPrev');
  if (first) queueMicrotask(() => {
    $(`[data-be-on="${first}"]`, form).click();
    const el = $(`#dcb_${first}`).closest('.field');
    el.scrollIntoView({ block: 'center' });
    setTimeout(() => (el.querySelector('input:not([type=checkbox]):not([type=hidden]), select') || el).focus(), 50);      // the visible date box is enabled a tick after its hidden one
  });
  $$('[data-be-on]', form).forEach(c => {
    c.onchange = () => {
      const k = c.dataset.beOn;
      $(`#dcb_${k}`).disabled = !c.checked;
      if (k === 'notes') $('#dcbMode').disabled = !c.checked;
    };
  });
  const show = (preview) => {
    form.classList.toggle('hidden', preview); prev.classList.toggle('hidden', !preview);
    $('#dcbAct1').classList.toggle('hidden', preview); $('#dcbAct2').classList.toggle('hidden', !preview);
    uiSetStatus(msg, '');
  };
  const body = (dryRun) => {
    const fields = {};
    $$('[data-be-on]', form).forEach(c => {
      if (!c.checked) return;
      const k = c.dataset.beOn, v = $(`#dcb_${k}`).value.trim();
      fields[k] = k === 'siteId' || k === 'vendorId' ? (v ? Number(v) : null) : v;
    });
    return { ids, fields, notesMode: $('#dcbMode').value, dryRun };
  };
  let expected = 0;
  $('#dcbPreview').onclick = async () => {
    const b = body(true);
    if (!Object.keys(b.fields).length) { uiSetStatus(msg, 'Bật ít nhất một trường cần sửa.', 'error'); return; }
    if (!uiDatesValid(form)) return;
    $('#dcbPreview').disabled = true;
    try {
      const r = await api.dcAssets.bulkUpdate({ body: b });
      const w = r.warnings || {}, n = r.changes.length;
      expected = n;
      const warn = dcBulkWarnings(w);
      const rows = r.changes.flatMap(d => Object.entries(d.changes).map(([f, [o, nw]]) => ({ d, f, o, nw })));
      prev.innerHTML = `<p><b>${fmtInt(n)}</b> thiết bị sẽ đổi, ${fmtInt(r.unchanged)} không đổi${r.missing ? `, ${fmtInt(r.missing)} không còn` : ''}.</p>${warn}
        ${rows.length ? `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Thiết bị</th><th>Trường</th><th>Cũ</th><th>Mới</th></tr></thead><tbody>
        ${rows.slice(0, DC_BE_ROWS).map(x => `<tr><td>${esc(dcName(x.d))}${x.d.removed ? ` ${uiTag('Đã thanh lý')}` : ''}</td><td data-label="Trường">${esc(DC_BE_LABEL[x.f] || x.f)}</td>
          <td class="wrap" data-label="Cũ">${esc(dcFieldText(x.f, x.o))}</td><td class="wrap" data-label="Mới">${esc(dcFieldText(x.f, x.nw))}</td></tr>`).join('')}</tbody></table></div>
        ${rows.length > DC_BE_ROWS ? `<p class="muted-sub">… và ${fmtInt(rows.length - DC_BE_ROWS)} dòng nữa</p>` : ''}` : ''}`;
      $('#dcbApply').disabled = !n;
      show(true);
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
    $('#dcbPreview').disabled = false;
  };
  $('#dcbBack').onclick = () => show(false);
  $('#dcbApply').onclick = async () => {
    $('#dcbApply').disabled = true;
    try {
      const r = await api.dcAssets.bulkUpdate({ body: body(false) });
      $('#spDialog').close();
      dcState.sel.clear(); await dcLoad(); dcRender();
      const odd = r.updated !== expected;
      if (odd) uiSetStatus('#dcBulk', `Đã sửa ${fmtInt(r.updated)} thiết bị. Bản xem trước là ${fmtInt(expected)}: dữ liệu vừa đổi ở nơi khác.`);
      // the old values go back in one call per field and value; an empty date cannot be put back by a bulk edit, and a list that changed meanwhile is not ours to undo
      const back = new Map();
      r.changes.forEach(d => Object.entries(d.changes).forEach(([f, [old]]) => { const k = JSON.stringify([f, old ?? null]); back.set(k, [...(back.get(k) || []), d.id]); }));
      const undoable = !odd && ![...back.keys()].some(k => k === '["acquiredOn",null]');
      uiToast(`Đã sửa ${fmtInt(r.updated)} thiết bị.`, undoable ? { undo: async () => {
        try { for (const [k, list] of back) { const [f, old] = JSON.parse(k); await api.dcAssets.bulkUpdate({ body: { ids: list, fields: { [f]: old }, notesMode: 'replace', dryRun: false } }); } }
        finally { await dcLoad(); dcRender(); }
      } } : {});
    } catch (err) { uiSetStatus(msg, err.message, 'error'); $('#dcbApply').disabled = false; }
  };
}

/* Mark the row, keep the deep link, show the device in the pane (phones: a sheet when open). */
function dcSelect(id, open, focus) {
  const d = dcState.data, a = d.items.find(x => x.id === id), box = $('#dcDetail');
  if (!a || !box) return;
  dcState.cur = id;
  uiListSelect('#dcList', 'dcId', id, focus);
  uiSelHash({ id: String(id) }, open);
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
  box.innerHTML = `${uiSheetBar('data-dc-back')}
    ${uiDetailHead(esc(a.deviceId || a.serial || 'Thiết bị'), esc([a.categoryLabel, [a.brand, a.model].filter(Boolean).join(' '), a.serial].filter(Boolean).join(' · ')),
      `${a.removed || a.component ? uiTag(a.levelText) : a.noData ? uiTag('Chưa đủ dữ liệu') : uiPill(a.level, a.levelText)}${a.reasons.length ? ` <span class="muted-sub">${esc(a.reasons.join(' · '))}</span>` : ''}`)}
    ${uiDetailActions(`${dcCanDecide() ? '<button class="btn btn-secondary btn-sm" type="button" id="dcDecide">Quyết định</button>' : ''}
      ${uiCanEdit('dcim') ? `<button class="btn btn-${d.summary.noData ? 'secondary' : 'primary'} btn-sm" type="button" id="dcEdit"><i data-lucide="pencil"></i>Sửa</button><button class="btn btn-secondary btn-sm" type="button" id="dcClone"><i data-lucide="copy"></i>Nhân bản</button>` + (a.assetTagPrev ? '<button class="btn btn-secondary btn-sm" type="button" id="dcClearPrev">Xoá mã cũ</button>' : '') + '<button class="btn btn-ghost btn-sm btn-danger" type="button" id="dcDel">Xoá thiết bị</button>' : ''}`)}
    ${uiDl([['Loại thiết bị', dcKindText(a)], ['Nhóm · chức năng', esc([a.categoryLabel, a.business, a.env, a.bizType].filter(Boolean).join(' · '))], ['Hãng · model', esc([a.brand, a.model].filter(Boolean).join(' '))],
      ['SN · asset tag', esc([a.serial, a.assetTag, a.assetTagPrev ? `mã cũ ${a.assetTagPrev}` : ''].filter(Boolean).join(' · '))], ['Ghi chú vị trí', esc(a.location)], ['Vị trí trong tủ', dcRackText(a)], ['Địa điểm (Site)', a.siteCode ? esc(a.siteCode + ({ rack: ' (theo tủ rack)', location: ' (theo vị trí)' }[a.siteFrom] || '')) : ''],
      ['Đưa vào dùng', esc([a.acquiredOn ? dcDate(a.acquiredOn) : '', a.ageText, a.limitDate ? `đủ ${Math.round(d.limitMonths / 12)} năm ${dcDate(a.limitDate)}` : ''].filter(Boolean).join(' · '))],
      ...(d.opexDetail ? [['Nhà cung cấp', dcVendorText(a)]] : []),
      ['Quyết định vòng đời', dcDecisionText(a.decision)], ['Bảo hành phần cứng', dcCov(a.hw, d)], ['License / firmware', dcCov(a.license, d)],
      ...dcFamilyRows(a, d.items), ...dcSwapRows(a),
      ['Nguồn', esc(`${a.manual ? 'Nhập tay' : `Excel · sheet ${a.sheet}`}${a.updatedBy ? ` · ${a.updatedBy}` : ''}`)], ['Ghi chú', esc(a.notes)]])}
    ${dcPartsTable(a, d.items)}
    <div id="dcProfile" aria-live="polite">${uiLoading('Đang tải hồ sơ 360°…')}</div>`;
  refreshIcons();
  dcProfileLoad(a.id);
  const dec = $('#dcDecide');
  if (dec) dec.onclick = () => dcDecisionForm({ title: `Quyết định — ${a.deviceId || a.serial}`, base: { ids: [a.id] }, current: a.decision,
    onDone: async () => { await dcLoad(); dcRender(); } });
  const edit = $('#dcEdit');
  if (edit) edit.onclick = () => dcForm(a);
  const clone = $('#dcClone');
  if (clone) clone.onclick = () => dcForm(null, dcCloneOf(a), a);
  const clr = $('#dcClearPrev');
  if (clr) clr.onclick = async () => {
    if (!await uiConfirm(`Xoá mã cũ ${a.assetTagPrev} của ${a.deviceId || a.serial}? Mã cũ sẽ mất và không tìm thiết bị theo mã đó được nữa.`, { danger: true, okLabel: 'Xoá mã cũ' })) return;
    try { await api.dcAssets.clearPrevTag(a.id); await dcLoad(); dcRender(); dcSelect(a.id); } catch (err) { uiFail('Chưa xoá được mã cũ', err); }
  };
  const del = $('#dcDel');
  if (del) del.onclick = async () => {
    if (!await uiConfirm(`Xoá thiết bị ${a.deviceId || a.serial}? Vị trí trong tủ, quyết định vòng đời và ghi chú của nó mất theo; chỉ hoàn tác được ngay trên thông báo sau khi xoá. Lần nhập Excel sau sẽ thêm lại nếu còn trong file.`, { danger: true, okLabel: 'Xoá thiết bị' })) return;
    try {
      await api.dcAssets.deleteAsset(a.id);
      uiToast(`Đã xoá thiết bị ${a.deviceId || a.serial}.`, { undone: `Đã khôi phục thiết bị ${a.deviceId || a.serial}.`,
        undo: async () => { await api.dcAssets.restoreAsset(a.id); await dcLoad(); dcRender(); dcSelect(a.id); } });
      dcState.cur = null; uiSetHashParams({ id: '' });
      const split = box.closest('.hm-split');
      if (split.classList.contains('hm-open')) uiSheet(split, false);
      await dcLoad(); dcRender();
    } catch (err) { uiFail('Chưa xoá được thiết bị', err); }
  };
}

/* Hồ sơ 360° (DX-2): what the device carries, hardware, open events, cost. Dropped when another device was picked meanwhile. */
async function dcProfileLoad(id) {
  let p;
  try { p = await api.dcAssets.deviceProfile(id); } catch (err) { p = { error: err.message }; }
  const box = $('#dcProfile');
  if (!box || dcState.cur !== id) return;
  box.innerHTML = p.error ? uiError(p.error) : dcProfileHtml(p);
  if (!p.error) dcMeasuredBind(p.measured, id);
  refreshIcons();
}

const DC_GRP = { hw_warranty: 'Bảo hành phần cứng', license: 'License', other: 'Khác' };   // money.totals keys

function dcProfileHtml(p) {
  const h = (t) => `<div class="sp-h" role="heading" aria-level="4">${esc(t)}</div>`;
  const k = p.kpi;
  const targets = p.targets.map(t => esc(t.name)).join(', ');
  const carry = p.reason ? uiNote(p.reason) : `
    <p class="muted-sub">Ghép trong sổ CI: ${targets}${p.via === 'parent' ? ' (theo thiết bị cha)' : ''}${p.ownerScope ? ` · ${esc(p.ownerScope)}${p.hiddenVms ? `, ẩn ${fmtInt(p.hiddenVms)} VM` : ''}` : ''}</p>
    ${uiKpiStrip([
      { label: 'Host', valueHtml: fmtInt(p.hosts.length), subHtml: p.hosts.some(x => x.weak) ? 'Có host ghép theo tên, chưa chắc chắn' : p.hosts.map(x => esc(x.name)).slice(0, 3).join(', ') || '—' },
      { label: 'VM đang bật', valueHtml: `${fmtInt(k.vmsOn)}<small>/ ${fmtInt(k.vms)}</small>`, subHtml: p.counts.datastore ? `${fmtInt(p.counts.datastore)} datastore` : 'VM chạy trên thiết bị' },
      ...(k.systems == null ? [] : [{ label: 'Hệ thống', valueHtml: fmtInt(k.systems), subHtml: 'Theo VM đã gán hệ thống' }]),
      ...(!uiCan('backup') ? [] : [{ label: 'VM bật chưa có client backup', valueHtml: k.noBackupOn == null ? '—' : fmtInt(k.noBackupOn),
        subHtml: p.backupTracked ? 'Theo client NetBackup trong policy' : 'Chưa có nguồn NetBackup',
        status: k.noBackupOn ? { cls: 'bad', text: 'CẢNH BÁO' } : null }]),
    ])}
    ${p.truncated ? uiNote('Thiết bị gánh quá nhiều đối tượng: số dưới đây chỉ tính phần đã duyệt (tối đa 5.000).', 'warn') : ''}
    ${!p.hosts.length && !k.vms && !p.counts.datastore ? uiNote('Sổ CI chưa thấy host ảo hoá hay VM nào chạy trên thiết bị này (máy chạy trực tiếp HĐH hoặc chưa đồng bộ).') : ''}
    ${p.systems.length ? `${h('Hệ thống & owner')}<div class="table-scroll"><table class="data-table"><caption class="sr-only">Hệ thống chạy trên thiết bị</caption>
      <thead><tr><th>Hệ thống</th><th>Mức quan trọng</th><th>Owner</th><th class="num">VM</th></tr></thead>
      <tbody>${p.systems.map(s => `<tr><td>${uiSystemLink(s.id, `${s.code} · ${s.name}`)}</td><td>${fmtInt(s.criticality)}</td><td class="wrap">${esc(s.ownerEmail || '—')}</td><td class="num">${fmtInt(s.vms)}</td></tr>`).join('')}</tbody></table></div>` : ''}
    ${p.vmRows.length ? `${h(`VM (${fmtInt(p.vmTotal)})`)}<div class="table-scroll"><table class="data-table"><caption class="sr-only">VM trên thiết bị</caption>
      <thead><tr><th>VM</th><th>IP</th>${uiCan('owners') ? '<th>Hệ thống</th>' : ''}${uiCan('backup') ? '<th>Client backup</th>' : ''}</tr></thead>
      <tbody>${p.vmRows.map(v => `<tr><td>${uiEntityLink('vm', v.name, v.vcenterKey, false)}${v.powerOn ? '' : '<span class="muted-sub">Tắt</span>'}</td>
        <td class="mono">${esc(v.ip || '—')}</td>${!uiCan('owners') ? '' : `<td>${v.system ? uiSystemLink(v.system.id, v.system.code) : '—'}</td>`}
        ${!uiCan('backup') ? '' : `<td>${v.backup == null ? '—' : v.backup ? 'Có' : (v.powerOn ? `${uiLevelPill('bad')}<span class="muted-sub">Chưa có</span>` : 'Chưa có')}</td>`}</tr>`).join('')}</tbody></table></div>
      ${p.vmTotal > p.vmRows.length ? uiNote(`Hiện ${fmtInt(p.vmRows.length)} / ${fmtInt(p.vmTotal)} VM (VM bật trước).`) : ''}` : ''}`;
  const hw = p.hardware ? `${uiLevelPill(p.hardware.level)} <a href="${esc(uiHwHref(p.hardware))}">${esc(p.hardware.name || p.hardware.model || 'Máy chủ')}</a>
      ${p.hardware.reasons && p.hardware.reasons.length ? `<span class="muted-sub">${esc(p.hardware.reasons.join(' · '))}</span>` : ''}`
    : uiNote('Không có nguồn Dell OME khớp SN của thiết bị.');
  const ev = p.events;
  const evRow = (r, inc) => `<li>${uiLevelPill(r.level)} ${inc ? `<a href="#/incidents?id=${esc(String(r.id))}">Sự cố #${esc(String(r.id))}</a> · ` : ''}${esc(r.title)}<span class="muted-sub">${esc([r.sourceLabel, r.ciName].filter(Boolean).join(' · '))}</span></li>`;
  const events = !ev ? '' : ev.incidentTotal + ev.eventTotal ? `<ul class="dc-prof-ev">${ev.incidents.map(r => evRow(r, true)).join('')}${ev.events.map(r => evRow(r, false)).join('')}</ul>
      ${ev.incidentTotal > ev.incidents.length || ev.eventTotal > ev.events.length ? uiNote(`Còn ${fmtInt(ev.incidentTotal - ev.incidents.length)} sự cố và ${fmtInt(ev.eventTotal - ev.events.length)} sự kiện khác.`) : ''}`
    : uiNote('Không có sự kiện hay sự cố đang mở.');
  const m = p.money;
  const money = !m ? uiNote(p.opexCount ? `Có ${fmtInt(p.opexCount)} Opex ghép theo SN — cần quyền xem Chi phí để xem chi tiết.` : 'Chưa có Opex nào khai báo SN này.')
    : !m.items.length ? uiNote('Chưa có Opex nào khai báo SN này — thêm SN vào mục “Thiết bị” của Opex bảo hành / license.')
    : `<p><strong>${uiMoney(m.total)}</strong> / năm <span class="muted-sub">${Object.entries(m.totals).filter(([, v]) => v).map(([g, v]) => `${esc(DC_GRP[g])} ${uiMoney(v)}`).join(' · ') || 'Không có khoản đang hiệu lực hôm nay'}</span></p>
      <div class="table-scroll"><table class="data-table"><caption class="sr-only">Opex ghép theo SN</caption>
      <thead><tr><th>Opex</th><th>Nội dung</th><th>Kỳ</th><th class="num">đ / năm</th><th class="num">Phần thiết bị</th></tr></thead>
      <tbody>${m.items.map(o => `<tr><td><a href="${esc(dcLink('spend-opex', 'code=' + encodeURIComponent(o.code)))}">${esc(o.code)}</a><span class="muted-sub">${esc(o.category || o.grpLabel)}</span></td>
        <td class="wrap">${esc(o.title)}<span class="muted-sub">${esc([o.vendor, o.contractRef ? `HĐ ${o.contractRef}` : ''].filter(Boolean).join(' · '))}</span></td><td>${dcDate(o.start)} – ${dcDate(o.end)}${o.counted ? '' : `<span class="muted-sub">Không tính (${o.status === 'planned' ? 'dự kiến' : o.status === 'stopped' ? 'đã ngừng' : 'chưa / hết hiệu lực'})</span>`}</td>
        <td class="num">${uiMoney(o.perYear)}</td><td class="num">${uiMoney(o.share)}<span class="muted-sub">÷ ${fmtInt(o.devices)} thiết bị</span></td></tr>`).join('')}</tbody></table></div>
      ${uiNote('Ước tính: giá trị sau VAT quy về một năm (kỳ dưới một năm giữ nguyên), chia đều cho số SN trên khoản; theo SN của chính thiết bị (chưa gồm thành phần), chưa gồm giá mua (Capex).')}`;
  return `${h('Hồ sơ 360° — đang gánh')}${carry}${h('Phần cứng')}<p>${hw}</p>${dcMeasuredHtml(p.measured, h)}${ev ? h('Sự kiện & sự cố đang mở') + events : ''}${h('Chi phí')}${money}${dcLifeHtml(p.lifecycle, h)}`;
}

/* ZX-3: switch / firewall numbers read by Zabbix, next to the ledger; admin may copy chosen fields into the ledger (preview first). */
const DC_MATCH = { serial: 'ghép theo SN', name: 'ghép theo tên' };
function dcMeasuredHtml(M, h) {
  if (!M) return '';
  const dev = (d) => {
    const bad = d.components.filter(c => c.level !== 'ok');
    const pt = d.ports, speeds = Object.entries(pt.bySpeed || {}).map(([k, v]) => `${esc(k)}: ${fmtInt(v)}`).join(' · ');
    const sn = d.serials.map(x => `${esc(x.serial)}${x.member != null ? ` (thành viên ${fmtInt(x.member)})` : ''}`).join(', ');
    return `<li>${d.level ? uiLevelPill(d.level) : uiTag(d.stale ? 'Số đo cũ' : 'Không rõ')} <strong>${esc(d.host || d.hostid)}</strong> ${uiTag(DC_MATCH[d.matchedBy] || 'ghép')}
      <span class="muted-sub">${esc([d.model, d.firmware, d.vendor].filter(Boolean).join(' · ') || 'Chưa đọc model / firmware')}</span>
      ${sn ? `<span class="muted-sub">SN: ${sn}</span>` : ''}
      ${pt.total ? `<span class="muted-sub">${fmtInt(pt.up)} / ${fmtInt(pt.total)} cổng up${speeds ? ` · ${speeds}` : ''}</span>` : ''}
      ${bad.length ? `<span class="muted-sub">Chưa ổn: ${bad.map(c => `${esc(c.name)} (${esc(c.text)})`).join(', ')}</span>` : ''}
      <span class="muted-sub">${esc(d.sourceName)} · đọc lúc ${uiDateTime(d.measuredAt)}${d.stale ? ' — số đo cũ quá 24 giờ' : ''}</span></li>`;
  };
  const props = M.proposals.length ? `<div class="table-scroll table-scroll-flat"><table class="data-table"><caption class="sr-only">Sổ và số đo</caption>
      <thead><tr><th>Trường</th><th>Sổ</th><th>Đo được</th></tr></thead><tbody>${M.proposals.map(x =>
      `<tr><td>${esc(x.label)}</td><td class="wrap">${esc(x.old || '—')}</td><td class="wrap">${esc(x.new)}</td></tr>`).join('')}</tbody></table></div>
      ${M.canApply ? '<button class="btn btn-sm" type="button" id="dcMeasApply">Cập nhật từ số đo</button>' : ''}` : uiNote('Không có trường nào cập nhật tự động được từ số đo.');
  return `${h('Thông số đo được (Zabbix)')}<ul class="dc-prof-ev">${M.devices.map(dev).join('')}</ul>${props}`;
}

function dcMeasuredBind(M, id) {
  const btn = $('#dcMeasApply');
  if (!btn || !M) return;
  btn.onclick = () => {
    const dlg = uiDialog('dcMeasDlg', { title: 'Cập nhật từ số đo', narrow: true });
    dlg.body.innerHTML = `<p class="muted-sub">Chọn trường cần ghi vào sổ thiết bị.</p>
      <div class="dc-meas-opts">${M.proposals.map(x => `<label class="infra-check"><input type="checkbox" data-f="${esc(x.field)}" checked> ${esc(x.label)}: ${esc(x.old || '—')} → <strong>${esc(x.new)}</strong></label>`).join('')}</div>
      <p id="dcMeasMsg" class="muted-sub" role="status"></p>
      <div class="src-dialog-actions"><span class="src-spacer"></span><button class="btn btn-ghost" type="button" data-ui-close2>Huỷ</button><button class="btn" type="button" id="dcMeasGo">Áp dụng</button></div>`;
    dlg.body.querySelector('[data-ui-close2]').onclick = () => dlg.close();
    $('#dcMeasGo', dlg.el).onclick = async () => {
      const fields = [...dlg.body.querySelectorAll('input[data-f]:checked')].map(i => i.dataset.f);
      if (!fields.length) { uiSetStatus('#dcMeasMsg', 'Chọn ít nhất một trường.', 'error'); return; }
      const expect = Object.fromEntries(M.proposals.filter(x => fields.includes(x.field)).map(x => [x.field, x.new]));
      const go = $('#dcMeasGo', dlg.el);
      go.disabled = true;
      try {
        await api.dcAssets.applyMeasured(id, { body: { fields, expect } });
        dlg.close();
        await dcLoad(); dcRender(); dcSelect(id);
      } catch (err) { uiSetStatus('#dcMeasMsg', err.message, 'error'); go.disabled = false; }
    };
    dlg.open();
  };
}

/* DX-6: replacement chain — plan line → Capex → new device. Codes and money only come with the Chi phí permission. */
function dcLifeHtml(L, h) {
  if (!L) return '';
  const swap = [L.replacedBy.length ? `Đã có máy thay: ${dcDevLinks(L.replacedBy)}.` : '', L.replaces.length ? `Thay cho: ${dcDevLinks(L.replaces)}.` : ''].filter(Boolean).join(' ');
  if (!L.plans && !L.capex) {
    const flags = [L.inPlan ? 'có trong kế hoạch thay thế' : '', L.hasCapex ? 'đã có dự án Capex' : ''].filter(Boolean);
    if (!swap && !flags.length) return '';
    return `${h('Vòng đời & thay thế')}<p>${swap}${flags.length ? ` <span class="muted-sub">Thiết bị ${esc(flags.join(', '))} — cần quyền xem Chi phí để xem chi tiết.</span>` : ''}</p>`;
  }
  if (!swap && !L.plans.length && !L.capex.length) return '';
  const plans = L.plans.map(x => `<li>${esc(x.code)} ${uiTag(x.statusLabel)} ${esc(x.title)}<span class="muted-sub">${uiMoney(x.amountGross)} cho cả dòng, ${fmtInt(x.deviceCount)} thiết bị${x.appliedCode ? ` · đã tạo ${esc(x.appliedCode)}` : ''}</span></li>`).join('');
  const capex = L.capex.map(x => `<li><a href="${esc(dcLink('spend-capex', 'code=' + encodeURIComponent(x.code)))}">${esc(x.code)}</a> ${uiTag(x.statusLabel)} ${esc(x.name)}
      <span class="muted-sub">${uiMoney(x.amountGross)} cả dự án · thay ${fmtInt(x.deviceCount)} thiết bị · ${fmtInt(x.quoteCount)} yêu cầu báo giá · ${fmtInt(x.contractCount)} hợp đồng</span></li>`).join('');
  return `${h('Vòng đời & thay thế')}${swap ? `<p>${swap}</p>` : ''}
    ${plans ? `<p class="muted-sub">Kế hoạch năm sau (bản mới nhất mỗi năm)</p><ul class="dc-prof-ev">${plans}</ul>` : ''}
    ${capex ? `<p class="muted-sub">Dự án Capex</p><ul class="dc-prof-ev">${capex}</ul>` : ''}`;
}

/* "Switch (SW · NET)"; an unassigned device shows the suggestion when there is one. */
function dcKindText(a) {
  if (a.kind) return esc(a.kindName ? `${a.kindName} (${[a.kind, a.kindGroup].filter(Boolean).join(' · ')})` : a.kind);
  const sg = dcKinds().find(k => k.code === a.suggestedKind);
  return `<span class="muted-sub">Chưa phân loại${sg ? ` — gợi ý: ${esc(sg.name)}` : ''}</span>`;
}

function dcDecisionText(x) {
  if (!x) return '<span class="muted-sub">Chưa quyết định</span>';
  if (x.decision === 'dispose' || x.decision === 'transfer') return `${uiTag(x.label)} ${esc([`ngày ${dcDate(x.until)}`, x.wipeLabel ? [x.wipeLabel.toLowerCase(), x.wipedOn && dcDate(x.wipedOn), x.wipeRef].filter(Boolean).join(' ') : x.decision === 'dispose' && 'chưa ghi xoá dữ liệu', x.note].filter(Boolean).join(' · '))}<span class="muted-sub">${esc(x.by || '')}</span>`;
  const bits = [x.reasonLabel, x.until ? `xem lại ${dcDate(x.until)}` : '', x.note].filter(Boolean);
  return `${uiTag(x.label)}${bits.length ? ` ${esc(bits.join(' · '))}` : ''}<span class="muted-sub">${esc(x.by || '')}</span>`;
}

const DC_DECIDE_HELP = {
  extend: 'Rời dòng Capex “Thay thế thiết bị”; bảo hành được gia hạn ở Opex (dòng “Gia hạn”, hoặc “Dùng tiếp thiết bị” khi chưa có Opex bảo hành).',
  nocover: 'Dùng tiếp có chủ đích: không cảnh báo tuổi / thiếu bảo hành và không vào kế hoạch cho tới ngày xem lại.',
  replace: 'Thiết bị đủ 5 năm nằm trong dòng Capex “Thay thế thiết bị” của Kế hoạch năm sau.',
  dispose: 'Thiết bị chuyển sang “Đã thanh lý” từ ngày thanh lý, rời cảnh báo và kế hoạch.',
  transfer: 'Như thanh lý nhưng ghi là đã chuyển cho Hà Nội.',
  none: 'Bỏ quyết định đang có, đưa thiết bị lại vào dùng.',
};

/* Thay thế (Capex) or Dùng tiếp (renew in Opex) for one device or a whole plan line. Shared with Kế hoạch năm sau:
   base = { ids } or { groupOf, fiscalYear }; onDone runs after the decision is saved. */
const DC_WIPES = { overwrite: 'Ghi đè dữ liệu', degauss: 'Khử từ', destroy: 'Phá huỷ ổ đĩa', none: 'Không có ổ lưu dữ liệu' };      // dc_assets.WIPES

function dcDecisionForm({ title, subtitle, base, current, defaultUntil, onDone }) {
  const cur = current || {};
  const today = uiTodayVn();
  const opt = (v, t, c) => `<option value="${esc(v)}"${v === (c || '') ? ' selected' : ''}>${esc(t)}</option>`;
  uiPanelDialog(esc(title), `
    ${subtitle ? `<p class="dc-form-help"><b>${esc(subtitle)}</b></p>` : ''}
    <p class="muted-sub dc-form-help" id="dcdWhat" role="status"></p>
    <div class="form-grid-aligned dc-form">
      <label class="field"><span>Quyết định</span><select id="dcdDecision">${[['extend', 'Dùng tiếp, gia hạn Opex'], ['nocover', 'Dùng tiếp, không mua bảo hành'], ['replace', 'Thay thế (Capex)'], ['dispose', 'Thanh lý'], ['transfer', 'Luân chuyển cho HN'], ['none', 'Chưa quyết định']].map(([k, t]) => opt(k, t, cur.decision || 'extend')).join('')}</select></label>
      <label class="field"><span>Lý do</span><select id="dcdReason" data-field="reason">${opt('', '— Chọn —', cur.reason)}${Object.entries(DC_REASONS).map(([k, t]) => opt(k, t, cur.reason)).join('')}</select></label>
      <label class="field"><span id="dcdUntilLbl">Dùng tiếp đến</span><input id="dcdUntil" data-date value="${esc(cur.until || defaultUntil || '')}"></label>
      <label class="field sp-span2"><span>Ghi chú</span><input id="dcdNote" maxlength="500" value="${esc(cur.note || '')}" placeholder="vd: dời sang FY sau, hãng còn hỗ trợ đến 2028"></label>
    </div>
    <div class="form-grid-aligned dc-form" id="dcdWipe">
      <label class="field"><span>Xoá dữ liệu</span><select id="dcdWipeHow" data-field="wipeMethod">${opt('', 'Chưa ghi', cur.wipeMethod)}${Object.entries(DC_WIPES).map(([k, t]) => opt(k, t, cur.wipeMethod)).join('')}</select></label>
      <label class="field"><span>Ngày xoá</span><input id="dcdWipedOn" data-date max="${today}" value="${esc(cur.wipedOn || '')}"></label>
      <label class="field"><span>Biên bản xoá</span><input id="dcdWipeRef" maxlength="255" value="${esc(cur.wipeRef || '')}" placeholder="Số biên bản hoặc link"></label>
    </div>
    <p class="muted-sub dc-form-help" id="dcdUntilHelp">Để trống “Dùng tiếp đến” = dùng tiếp cho tới khi đổi quyết định. Nếu ngày này nằm trong năm kế hoạch,
      thiết bị quay lại dòng Thay thế từ ngày hôm sau.</p>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="dcdSave">Lưu quyết định</button>`);
  const sync = () => {
    $('#dcdWhat').textContent = DC_DECIDE_HELP[$('#dcdDecision').value] || '';
    const v = $('#dcdDecision').value, ext = ['extend', 'nocover'].includes(v), disp = v === 'dispose' || v === 'transfer';
    $('#dcdReason').disabled = !ext; $('#dcdReason').required = ext; $('#dcdUntil').disabled = !(ext || disp);
    $('#dcdUntilLbl').textContent = v === 'transfer' ? 'Ngày luân chuyển' : disp ? 'Ngày thanh lý' : 'Dùng tiếp đến';
    $('#dcdUntilHelp').classList.toggle('hidden', !ext);
    if (disp && !$('#dcdUntil').value) $('#dcdUntil').value = today;
    const wiped = !['', 'none'].includes($('#dcdWipeHow').value);
    $('#dcdWipe').classList.toggle('hidden', !disp);
    ['#dcdWipedOn', '#dcdWipeRef'].forEach(s => { $(s).disabled = !(disp && wiped); $(s).required = disp && wiped; });
  };
  $('#dcdDecision').onchange = $('#dcdWipeHow').onchange = sync; sync();
  $('#dcdSave').onclick = async () => {
    if (!uiDatesValid($('#spDialogBody')) || !uiFormValid($('#spDialogBody'))) return;
    const pick = $('#dcdDecision').value;
    const exit = pick === 'dispose' || pick === 'transfer';
    if (exit && !(await uiConfirm(`${pick === 'transfer' ? 'Luân chuyển cho HN' : 'Thanh lý'} ${base.ids ? `${fmtInt(base.ids.length)} thiết bị` : 'các thiết bị của dòng này'}? Thiết bị rời cảnh báo và kế hoạch.`, { okLabel: pick === 'transfer' ? 'Luân chuyển' : 'Thanh lý' }))) return;
    const body = { ...base, decision: pick === 'none' ? null : pick, reason: exit ? null : ($('#dcdReason').value || null),
      until: $('#dcdUntil').value || null, note: $('#dcdNote').value.trim(),
      ...(exit && (current || $('#dcdWipeHow').value) ? { wipeMethod: $('#dcdWipeHow').value || null, wipedOn: $('#dcdWipedOn').value || null, wipeRef: $('#dcdWipeRef').value.trim() } : {}) };
    $('#dcdSave').disabled = true;
    try {
      await api.dcAssets.decide({ body });
      $('#spDialog').close();
      uiToast(`Đã lưu quyết định ${title.replace(/^Quyết định — /, 'cho ')}.`);
      if (onDone) await onDone();
    } catch (err) { if (!uiFieldError($('#spDialogBody'), err)) uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#dcdSave').disabled = false; }
  };
}

/* RD-7: one-level device family (storage chassis + controllers + disk shelves). */
const dcName = (x) => x.deviceId || x.assetTag || x.serial || `#${x.id}`;      // same order as racks/service._name
/* DX-6: old ↔ new devices linked through a Capex project (no project code here). */
const dcDevLinks = (list) => list.map(uiDeviceLink).join(', ');
function dcSwapRows(a) {
  return [...((a.replacedBy || []).length ? [['Đã có máy thay', dcDevLinks(a.replacedBy)]] : []),
    ...((a.replaces || []).length ? [['Thay cho thiết bị', dcDevLinks(a.replaces)]] : [])];
}

function dcFamilyRows(a, items) {
  if (!a.parentId) return [];
  const p = items.find(x => x.id === a.parentId);
  return [['Thuộc thiết bị', esc([p ? dcName(p) : `#${a.parentId}`, a.slot].filter(Boolean).join(' · ')) +
    (a.component ? '<span class="muted-sub">Thành phần trong: không tính riêng tuổi, bảo hành, U và điện — xem thiết bị cha.</span>' : '')]];
}
function dcPartsTable(a, items) {
  const kids = items.filter(x => x.parentId === a.id);
  if (!kids.length) return '';
  return `<div class="sp-h" role="heading" aria-level="4">Thành phần (${fmtInt(kids.length)})</div>
    <div class="table-scroll"><table class="data-table"><caption class="sr-only">Thành phần của thiết bị</caption>
    <thead><tr><th>Thiết bị</th><th>Vị trí trong thiết bị</th><th>SN</th><th>Loại</th></tr></thead>
    <tbody>${kids.map(k => `<tr><td>${esc(dcName(k))}${k.removed ? '<span class="muted-sub">Đã thanh lý</span>' : ''}</td><td>${esc(k.slot || '—')}</td><td>${esc(k.serial || '—')}</td>
      <td>${k.component ? 'Thành phần trong' : 'Thiết bị riêng'}</td></tr>`).join('')}</tbody></table></div>`;
}

/* Fields a clone keeps: never the identity (name / SN / tag), slot, notes, decision, Opex or rack place; one unit, in use. */
const dcCloneOf = (a) => ({ category: a.category, kind: a.kind, business: a.business, env: a.env, bizType: a.bizType, brand: a.brand, model: a.model,
  acquiredOn: a.acquiredOn, location: a.location, siteId: a.siteId, vendorId: a.vendorId, qty: 1, removed: false,
  parentId: dcState.data.items.some(x => x.id === a.parentId && !x.removed) ? a.parentId : null });      // a decommissioned parent is refused on create

/* Draft e-mail to management about the devices past the age limit: preview, then an .eml to open in Outlook. ICO sends nothing. */
function dcMailDialog() {
  uiPanelDialog('Email trình thay thiết bị', `
    <p class="muted-sub os-mail-intro">ICO không tự gửi: tải file .eml, mở bằng Outlook, xem lại rồi gửi. Báo cáo PDF và danh sách Excel được đính kèm sẵn, không có mã hợp đồng Opex.</p>
    <div class="form-grid-aligned sp-form-2 dc-form" data-nodirty>
      <label class="field"><span>Người nhận</span><input id="dcmTo" autocomplete="off" placeholder="email, cách nhau bằng dấu phẩy"></label>
      <label class="field"><span>CC</span><input id="dcmCc" autocomplete="off" placeholder="email, cách nhau bằng dấu phẩy"></label>
      <label class="field"><span>Kính gửi</span><input id="dcmName" maxlength="120" placeholder="Ban lãnh đạo"></label>
      <label class="field"><span>Hạn xin ý kiến</span><input id="dcmDue" data-date></label>
      <label class="field sp-span2"><span>Kinh phí dự kiến</span><input id="dcmBudget" maxlength="200" placeholder="Bỏ trống thì email không nhắc tới"></label>
      <label class="field sp-span2"><span>Ghi chú</span><textarea id="dcmNote" rows="3" maxlength="2000"></textarea></label>
    </div>
    <div id="dcmPreview"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
   <button class="btn btn-secondary btn-sm" type="button" id="dcmShow"><i data-lucide="eye"></i>Xem trước</button>
   <button class="btn btn-primary btn-sm" type="button" id="dcmGet"><i data-lucide="download"></i>Tải .eml</button>`);
  const msg = $('#spDialogMsg');
  const emails = id => $(id).value.split(/[\s,;]+/).filter(Boolean);
  const run = (btn, busy, fn) => async () => {
    btn.disabled = true;
    uiSetStatus(msg, busy);
    try { uiSetStatus(msg, ...await fn({ body: { to: emails('#dcmTo'), cc: emails('#dcmCc'), name: $('#dcmName').value, due: $('#dcmDue').value,
      budget: $('#dcmBudget').value, note: $('#dcmNote').value } })); }
    catch (err) { uiSetStatus(msg, err.message, 'error'); }
    btn.disabled = false;
  };
  $('#dcmShow').onclick = run($('#dcmShow'), 'Đang dựng bản nháp…', async (o) => {
    const p = await api.dcAssets.agedMailPreview(o);
    uiMailPreview($('#dcmPreview'), 'Xem trước', p);
    $('#dcmPreview').scrollIntoView({ block: 'nearest' });
    return [''];
  });
  $('#dcmGet').onclick = run($('#dcmGet'), 'Đang tạo file…', async (o) => {
    const n = await api.dcAssets.agedMail.download(o, 'trinh-thay-thiet-bi.eml');
    return [`Đã tải ${n}. Mở bằng Outlook, xem lại rồi gửi.`, 'ok'];
  });
}

/* Inventory record (KK): the devices on screen as a form to print, fill in and sign. ICO keeps no result of the count. */
function dcInventoryDialog() {
  const list = dcFiltered(dcState.data.items).filter(a => !a.removed), live = dcState.data.items.filter(a => !a.removed).length;
  if (!list.length) { uiAlert('Không có thiết bị đang dùng nào khớp bộ lọc.'); return; }
  const inner = list.filter(a => a.component).length;
  uiPanelDialog('Biên bản kiểm kê', `
    <p class="muted-sub os-mail-intro">Gồm ${fmtInt(list.length)} dòng đang lọc${inner ? `, có ${fmtInt(inner)} thành phần trong` : ''}${list.length < live ? `, trên ${fmtInt(live)} dòng đang dùng của sổ. Bỏ bộ lọc ở trang này nếu cần kiểm kê toàn bộ` : ', là toàn bộ sổ đang dùng'}. Có khung ký ITD, ADM, FAD.</p>
    <div class="form-grid-aligned sp-form-2 dc-form" data-nodirty>
      <label class="field"><span>Kỳ kiểm kê</span><input id="dciPeriod" maxlength="120" autocomplete="off" placeholder="Cuối năm ${new Date().getFullYear()}"></label>
      <label class="field"><span>Ngày kiểm kê</span><input id="dciDate" data-date></label>
    </div>
    <p class="muted-sub">Ô bỏ trống sẽ in dòng chấm để điền tay.</p>
    <p class="muted-sub" id="dciLogo"></p>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
   <button class="btn btn-secondary btn-sm" type="button" data-dci="Xlsx"><i data-lucide="sheet"></i>Tải Excel</button>
   <button class="btn btn-primary btn-sm" type="button" data-dci="Pdf"><i data-lucide="file-text"></i>Tải PDF</button>`);
  const host = $('#spDialogBody'), msg = $('#spDialogMsg'), logoNote = $('#dciLogo');
  api.settings.getLogo().then(({ dataUrl }) => {
    logoNote.textContent = !dataUrl ? 'Chưa có logo công ty nên góc trái để trống. Quản trị viên tải logo ở Cài đặt → Thương hiệu.'
      : dataUrl.startsWith('data:image/svg') ? 'Logo đang là SVG nên chỉ hiện trên PDF. Cần logo trên Excel thì tải bản PNG ở Cài đặt → Thương hiệu.' : '';
  }).catch(() => { });      // only a hint: the export itself still says what went wrong
  const buttons = host.querySelectorAll('[data-dci]');
  buttons.forEach((/** @type {HTMLButtonElement} */ b) => {
    b.onclick = async () => {
      if (!uiDatesValid(host)) return;
      buttons.forEach((/** @type {HTMLButtonElement} */ x) => { x.disabled = true; });
      uiSetStatus(msg, 'Đang tạo file…');
      try {
        const { ids, filters } = await dcShown();
        const body = { ids, filters: filters.join(' · '), period: $('#dciPeriod').value, date: $('#dciDate').value };
        const n = await api.dcAssets[`inventoryForm${b.dataset.dci}`].download({ body }, `Bien_ban_kiem_ke_DC.${b.dataset.dci.toLowerCase()}`);
        uiSetStatus(msg, `Đã tải ${n}.`, 'ok');
      } catch (err) { uiSetStatus(msg, err.message, 'error'); }
      buttons.forEach((/** @type {HTMLButtonElement} */ x) => { x.disabled = false; });
    };
  });
}

/* "Tạo thiết bị" from another page (Sơ đồ & tủ, Liên thông): dcForm reads groups, kinds, sites and parents from this page's
   state, so load it first; onClose runs when the dialog closes (saved or not). */
async function dcCreate(prefill, onClose) {
  if (!dcState.data) await dcLoad();
  dcForm(null, prefill);
  if (onClose) $('#spDialog').addEventListener('close', onClose, { once: true });
}

/* The fields that a single device (dcForm) and a lot (dcReceive) both ask: field HTML by name, ids = prefix + name; dcFieldValues reads them. */
function dcFields(px, v, blankSite) {
  const opt = (val, t, cur) => uiOption(val, t, cur ?? '');
  const kinds = dcKinds(), sites = (dcState.kinds && dcState.kinds.sites) || [];
  return {
    cat: uiSelectField(`${px}Cat`, 'Nhóm', dcCats(v.category).map(([c, t]) => opt(c, t, v.category)).join('')),
    kind: uiSelectField(`${px}Kind`, 'Loại thiết bị', `${opt('', '— Chưa phân loại —', v.kind)}${kinds.map(k => opt(k.code, k.name, v.kind)).join('')}${v.kind && !kinds.some(k => k.code === v.kind) ? opt(v.kind, v.kind, v.kind) : ''}`),
    brand: dcInp(`${px}Brand`, 'Hãng', v.brand, 'maxlength="64"'),
    vendor: dcState.vendors ? uiSelectField(`${px}Vendor`, 'Nhà cung cấp', dcVendorOpts(v.vendorId)) : '',
    site: uiSelectField(`${px}Site`, 'Địa điểm (Site)', `${opt('', blankSite, v.siteId)}${sites.map(x => opt(x.id, `${x.code} — ${x.name}`, v.siteId)).join('')}`),
    loc: dcInp(`${px}Loc`, 'Ghi chú vị trí', v.location, 'maxlength="128" placeholder="DC / DR / AB TOWER"'),
    date: dcInp(`${px}Date`, 'Ngày đưa vào dùng', v.acquiredOn, 'data-date'),
    biz: dcInp(`${px}Biz`, 'Chức năng', v.business, 'maxlength="128" placeholder="vd: ONE CLUSTER"'),
    env: `${dcInp(`${px}Env`, 'Môi trường', v.env, 'maxlength="16" placeholder="PROD / UAT / DEV" list="dcEnvList"')}<datalist id="dcEnvList"><option value="PROD"><option value="BETA"><option value="UAT"><option value="DEV"></datalist>`,
    type: dcInp(`${px}Type`, 'Khối', v.bizType, 'maxlength="32" placeholder="TRADING / ENT"'),
  };
}
function dcFieldValues(px) {
  const g = (n) => $(`#${px}${n}`).value.trim();
  return { category: g('Cat'), brand: g('Brand'), model: g('Model'), acquiredOn: g('Date') || null, location: g('Loc'), business: g('Biz'), env: g('Env'), bizType: g('Type'), notes: g('Notes'),
    ...(dcState.kinds ? { kind: g('Kind'), siteId: g('Site') ? Number(g('Site')) : null } : {}),      // catalogue not loaded: leave both as saved
    ...($(`#${px}Vendor`) ? { vendorId: g('Vendor') ? Number(g('Vendor')) : null } : {}) };
}

/* NB: receive a lot of one model (admin): shared fields once + pasted serials → preview → create all or none.
   project ({code, name}): opened from that Capex project, the only choice then; onDone: that page reloads itself. */
const DC_RECV_HEAD = /^(sn|s\/n|serial.*|số serial.*)$/i;
function dcReceiveRows(text) {
  const rows = text.split(/\r?\n/).map(l => l.split(/[\t;]/).map(c => c.trim())).filter(c => c.some(Boolean));
  if (rows.length && DC_RECV_HEAD.test(rows[0][0])) rows.shift();       // header row copied along from Excel
  return rows.map(([serial, deviceId = '', assetTag = '']) => ({ serial, deviceId, assetTag }));
}

async function dcReceive(project = null, onDone = null, preset = {}) {
  if (!dcState.data) await dcLoad();
  if (dcState.error) { uiAlert(dcState.error); return; }
  let projects = project ? [project] : [];
  if (!project && dcState.vendors) {       // supplier list present = this admin sees Chi phí
    try { projects = (await api.spendCapex.listProjects()).filter(p => p.status !== 'closed'); } catch (err) { uiFail('Chưa tải được dự án Capex', err); return; }
  }
  const kindList = dcKinds(), f = dcFields('dcr', { category: preset.category || 'server', brand: preset.brand }, '— Theo ghi chú vị trí —');
  uiPanelDialog('Nhận thiết bị theo lô', `
    <p class="dc-form-help">Một lô gồm các máy cùng model. Nhập thông tin chung một lần, dán danh sách serial, xem trước rồi tạo.</p>
    <div class="form-grid-aligned dc-form" id="dcrForm">
      ${projects.length ? `<label class="field dc-recv-wide"><span>Dự án Capex</span><select id="dcrCapex">${project ? '' : dcOpt('', '— Không gắn —', '')}${projects.map(p => dcOpt(p.code, `${p.code} — ${p.name}`, '')).join('')}</select></label>
      <div class="dc-recv-wide dc-recv-hint hidden" id="dcrHint"></div>` : ''}
      ${f.kind}${f.cat}${f.brand}
      ${dcInp('dcrModel', 'Model', preset.model || '', 'maxlength="128" required list="dcrModels"')}
      ${f.vendor}${f.date}${f.site}${f.loc}${f.env}${f.biz}${f.type}
      ${dcInp('dcrNotes', 'Ghi chú', '', 'maxlength="500"')}
      <label class="field dc-recv-wide"><span>Danh sách serial</span><textarea id="dcrRows" rows="7" class="mono" required spellcheck="false" autocomplete="off" placeholder="ABC1234&#10;ABC1235; esx-prod-05&#10;ABC1236; esx-prod-06; TS-SVR-0106">${esc(preset.rows || '')}</textarea>
        <span class="field-help">Mỗi dòng một máy: SN, tên, asset tag, cách nhau bằng Tab (dán từ Excel) hoặc dấu chấm phẩy. Tên trống thì lấy SN. Tối đa 200 dòng.</span></label>
    </div>
    <datalist id="dcrModels"></datalist>
    <label class="infra-check"><input type="checkbox" id="dcrGen" checked> Sinh mã tài sản cho dòng chưa có asset tag</label>
    <div id="dcrPreview"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-secondary btn-sm" type="button" id="dcrPrev">Xem trước</button>
   <button class="btn btn-primary btn-sm" type="button" id="dcrSave" disabled>Tạo thiết bị</button>`);
  const body = $('#spDialogBody'), msg = $('#spDialogMsg'), save = $('#dcrSave');
  const g = (id) => ($(id) ? $(id).value.trim() : '');
  let plan = null, seq = 0;       // plan = the previewed request, sent back unchanged; seq drops answers that arrive after an edit
  const stale = () => { seq++; plan = null; save.disabled = true; save.textContent = 'Tạo thiết bị'; $('#dcrPreview').innerHTML = ''; uiSetStatus(msg, ''); };
  $('#dcrForm').addEventListener('input', stale);
  $('#dcrForm').addEventListener('change', stale);
  $('#dcrGen').onchange = stale;
  $('#dcrKind').onchange = () => { const k = kindList.find(x => x.code === $('#dcrKind').value); if (k && k.category) $('#dcrCat').value = k.category; };

  const auto = {};               // value this form filled in by itself: replaced by the next project, never what the user typed
  const fill = (id, v) => { const el = $(id); if (el && (!el.value || el.value === auto[id]) && el.value !== (v || '')) { el.value = v || ''; auto[id] = el.value; stale(); } };
  const prefill = async () => {
    const code = g('#dcrCapex'), hint = $('#dcrHint');
    let d = { lines: [], replaced: [] };
    if (code) try { d = await api.spendCapex.receiveDefaults(code); } catch (err) { uiSetStatus(msg, err.message, 'error'); return; }
    if (code !== g('#dcrCapex')) return;                    // another project was picked meanwhile
    const models = [...new Set(d.lines.map(l => l.model).filter(Boolean))];
    fill('#dcrVendor', d.vendorId ? String(d.vendorId) : '');
    const day = d.goLiveDate && d.goLiveDate <= uiTodayVn(365) ? d.goLiveDate : '';      // the server refuses a date further ahead
    fill('#dcrDate', day);
    fill('#dcrModel', models.length === 1 ? models[0] : '');
    $('#dcrModels').innerHTML = models.map(m => `<option value="${esc(m)}"></option>`).join('');
    const facts = [day && `Ngày đưa vào dùng lấy theo go-live của dự án (${dcDate(day)}); sửa nếu máy vào dùng ngày khác.`,
      d.lines.length && `Báo giá đã chốt: ${d.lines.slice(0, 6).map(l => `${l.qty == null ? '' : `${fmtInt(l.qty)} × `}${l.model || l.description || '—'}`).join('; ')}${d.lines.length > 6 ? `; và ${fmtInt(d.lines.length - 6)} dòng khác` : ''}.`,
      d.replaced.length && `Thay cho ${fmtInt(d.replaced.length)} máy: ${d.replaced.slice(0, 6).map(r => r.deviceId || r.model || `#${r.id}`).join(', ')}${d.replaced.length > 6 ? '…' : ''}.`,
      d.newCount && `Đã nhận ${fmtInt(d.newCount)} máy cho dự án này.`].filter(Boolean);
    hint.innerHTML = facts.map(t => `<p class="muted-sub">${esc(t)}</p>`).join('');
    hint.classList.toggle('hidden', !facts.length);
  };
  if ($('#dcrCapex')) { $('#dcrCapex').onchange = prefill; if (project) await prefill(); }

  $('#dcrPrev').onclick = async () => {
    if (!uiFormValid(body)) return;
    const rows = dcReceiveRows($('#dcrRows').value);
    stale();
    const mine = seq, code = g('#dcrCapex');
    const req = { common: dcFieldValues('dcr'), ...(code ? { capexCode: code } : {}) };
    uiSetStatus(msg, 'Đang kiểm tra…');
    try {
      const p = await api.dcAssets.receive({ body: { ...req, rows, genTag: $('#dcrGen').checked, dryRun: true } });
      if (mine !== seq) return;
      $('#dcrPreview').innerHTML = dcReceiveHtml(p);
      $('#dcrPreview').scrollIntoView({ block: 'nearest' });
      const n = p.rows.length;
      uiSetStatus(msg, p.errors ? `${fmtInt(p.errors)} / ${fmtInt(n)} dòng lỗi. Sửa danh sách rồi xem trước lại.` : `Sẵn sàng tạo ${fmtInt(n)} thiết bị${p.capex ? `, gắn vào ${p.capex.code}` : ''}.`, p.errors ? 'error' : 'ok', { saved: false });
      if (p.errors) return;
      // the codes shown are the codes saved: one taken meanwhile is an error, not a silent other code
      plan = { ...req, rows: p.rows.map(r => ({ serial: r.serial, deviceId: r.deviceId, assetTag: r.assetTag })), genTag: false, dryRun: false };
      save.textContent = `Tạo ${fmtInt(n)} thiết bị`;
      save.disabled = false;
    } catch (err) { if (mine === seq) uiSetStatus(msg, err.message, 'error'); }
  };
  save.onclick = async () => {
    if (!plan) return;
    save.disabled = true;
    let r;
    try { r = await api.dcAssets.receive({ body: plan }); }
    catch (err) { stale(); uiSetStatus(msg, `${err.message} Bấm Xem trước để kiểm tra lại.`, 'error'); return; }
    $('#spDialog').close();
    uiToast(`Đã tạo ${fmtInt(r.created)} thiết bị${r.capexCode ? `, gắn vào ${r.capexCode}` : ''}.`);
    try {
      if (onDone) { dcState.data = null; await onDone(); return; }      // Thiết bị reloads when it is opened
      await dcLoad(); dcRender(); uiReturnFocus('[data-dc-receive]');
    } catch (err) { uiFail('Đã tạo thiết bị nhưng chưa tải lại được danh sách', err); }
  };
}

function dcReceiveHtml(p) {
  return `<div class="table-scroll table-scroll-flat dc-preview" role="region" tabindex="0" aria-label="Xem trước lô"><table class="data-table table-stack">
      <caption class="sr-only">Xem trước thiết bị sẽ tạo</caption>
      <thead><tr><th>Dòng</th><th>SN</th><th>Tên thiết bị</th><th>Asset tag</th><th>Kết quả</th></tr></thead>
      <tbody>${p.rows.map((r, i) => `<tr><td>${fmtInt(i + 1)}</td><td class="mono" data-label="SN">${esc(r.serial || '—')}</td><td class="wrap" data-label="Tên thiết bị">${esc(r.deviceId || '—')}</td>
        <td class="mono" data-label="Asset tag">${esc(r.assetTag || '—')}</td><td class="wrap" data-label="Kết quả">${r.status === 'error' ? `<b>Lỗi:</b> ${esc(r.messages.join(' '))}` : 'Sẽ tạo'}${r.warnings.length ? `<span class="muted-sub">${esc(r.warnings.join(' '))}</span>` : ''}</td></tr>`).join('')}</tbody></table></div>`;
}

/* DX-9 supplier (spend_vendors), not the manufacturer (Hãng). Inactive vendors stay listed only when already assigned. */
const dcVendorName = (id) => ((dcState.vendors || []).find(x => x.id === id) || {}).name || (id ? `#${id}` : '—');
function dcVendorOpts(cur) {
  const list = (dcState.vendors || []).filter(x => x.active || x.id === cur);
  return `<option value="">— Chưa gán —</option>${list.map(x => `<option value="${esc(x.id)}"${x.id === cur ? ' selected' : ''}>${esc(x.shortName ? `${x.shortName} — ${x.name}` : x.name)}</option>`).join('')}`;
}
function dcVendorText(a) {
  return [a.vendorId ? `<a class="inline-link" href="#/procure?vendor=${esc(a.vendorId)}">${esc(a.vendorName || `#${a.vendorId}`)}</a>`
    : a.suggestedVendor ? '' : '<span class="muted-sub">Chưa gán</span>',
  a.suggestedVendor ? `<span class="muted-sub">Gợi ý theo Opex đang hiệu lực: ${esc(a.suggestedVendor.name || '')}</span>` : '',
  a.vendorMismatch ? `<span class="muted-sub">${uiTag('Lệch Opex')} Hợp đồng Opex đang hiệu lực thuộc ${esc(a.vendorMismatch)}.</span>` : ''].filter(Boolean).join(' ');
}
/* Add / edit one device by hand (admin). Same fields as a row of the Excel list.
   prefill: fields for a new device (no id), e.g. an OME server not yet in the list; from: the device being cloned. */
function dcForm(a, prefill, from) {
  const blank = !a && !prefill, v = a || prefill || { category: 'server', qty: 1, removed: false };
  const opt = (val, t, cur) => uiOption(val, t, cur ?? '');
  const items = (dcState.data && dcState.data.items) || [];
  const kindList = dcKinds(), siteList = (dcState.kinds && dcState.kinds.sites) || [], f = dcFields('dcf', v, '— Theo tủ rack / vị trí —');
  const hasKids = !!a && items.some(x => x.parentId === a.id);
  const parents = items.filter(x => (!x.removed && !x.parentId && (!a || x.id !== a.id)) || x.id === v.parentId).sort((x, y) => dcName(x).localeCompare(dcName(y)));
  uiPanelDialog(a ? `Sửa thiết bị — ${esc(a.deviceId || a.serial || '')}` : from ? `Nhân bản từ ${esc(dcName(from))}` : 'Thêm thiết bị Data Center', `
    ${from ? `<p class="dc-form-help">Đã chép thông tin của <b>${esc(dcName(from))}</b>, kể cả ngày đưa vào dùng — sửa ngày nếu là máy mới mua. Nhập tên, SN / asset tag${from.slot ? ', vị trí trong thiết bị' : ''} rồi bấm Thêm.
      Không chép quyết định vòng đời, vị trí trong tủ rack và thành phần.</p>` : ''}
    ${a ? '' : `<div class="dc-form dc-paste">
      <label class="field"><span>Dán serial hoặc dòng Excel</span><textarea id="dcfPaste" rows="2" class="mono" spellcheck="false" autocomplete="off" maxlength="20000"></textarea></label>
      <button class="btn btn-secondary" type="button" id="dcfLookup">Tra cứu</button>
      <div class="dc-paste-out" id="dcfFound" aria-live="polite"><p class="muted-sub">ICO điền ô còn trống từ dòng dán và các nguồn đã đồng bộ. Dán kèm dòng tiêu đề để ICO biết thứ tự cột.</p></div></div>`}
    <div class="form-grid-aligned dc-form">
      <div class="form-sec" role="heading" aria-level="3">Thiết bị</div>
      ${dcInp('dcfId', 'Tên thiết bị (ID)', v.deviceId, 'maxlength="255" required')}
      ${f.cat}${f.kind}${f.brand}
      ${dcInp('dcfModel', 'Model', v.model, 'maxlength="128"')}
      ${f.vendor}
      <div class="form-sec" role="heading" aria-level="3">Mã nhận diện <span class="muted-sub">Cần ít nhất một: SN hoặc asset tag</span></div>
      ${dcInp('dcfSn', 'Số serial (SN)', v.serial, 'maxlength="128" autocomplete="off" aria-describedby="dcfDup"')}
      <label class="field"><span>Asset tag</span><span class="dc-tag-row"><input id="dcfTag" value="${esc(v.assetTag ?? '')}" maxlength="64" autocomplete="off">
        <button class="btn btn-secondary btn-sm" type="button" id="dcfGen">Sinh mã</button></span></label>
      <div class="form-sec" role="heading" aria-level="3">Nơi đặt</div>
      ${f.site}${f.loc}
      <label class="field"><span>Thuộc thiết bị</span><select id="dcfParent"${hasKids ? ' disabled' : ''}>${opt('', '— Không —', v.parentId)}${parents.map(x => opt(x.id, [dcName(x), x.model].filter(Boolean).join(' · '), v.parentId)).join('')}</select></label>
      ${dcInp('dcfSlot', 'Vị trí trong thiết bị', v.slot, 'maxlength="32" placeholder="vd: Controller A"')}
      <div class="form-sec" role="heading" aria-level="3">Sử dụng</div>
      ${f.date}
      <label class="field"><span>Tình trạng</span><select id="dcfRemoved">${opt('0', 'Đang dùng', v.removed ? '1' : '0')}${opt('1', 'Đã thanh lý', v.removed ? '1' : '0')}</select></label>
      ${dcInp('dcfQty', 'Số lượng', v.qty, 'type="number" min="1" step="1"')}
      ${f.biz}${f.env}${f.type}
      <label class="field sp-span2"><span>Ghi chú</span><input id="dcfNotes" maxlength="500" value="${esc(v.notes || '')}"></label>
    </div>
    <p class="muted-sub dc-form-help" id="dcfDup" role="status"></p>
    <p class="muted-sub dc-form-help hidden" id="dcfGenNote"></p>
    <p class="muted-sub dc-form-help">${hasKids ? 'Thiết bị đang có thành phần nên không thuộc thiết bị khác. ' : ''}Controller: chọn thiết bị cha + ghi vị trí trong thiết bị, không đặt vào tủ rack. Disk shelf: chọn thiết bị cha, đặt vào tủ như thiết bị thường. Bảo hành / license tự ghép khi SN này có trong mục “Thiết bị” của một Opex.</p>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="dcfSave">${a ? 'Lưu' : 'Thêm'}</button>`);
  const sn = $('#dcfSn'), tag = $('#dcfTag');
  [sn, tag].forEach(el => el.addEventListener('input', () => { [sn, tag].forEach(x => { x.setCustomValidity(''); if (x.getAttribute('aria-invalid')) uiFieldCheck(x); }); }));
  /* Serial is the join key of warranty, OME and reconciliation: say who already has it, save only on purpose. */
  const holder = () => {
    const s = sn.value.trim().toUpperCase();
    return s && !(a && s === String(a.serial || '').toUpperCase()) ? items.find(x => (!a || x.id !== a.id) && String(x.serial || '').toUpperCase() === s) : null;
  };
  const showDup = () => {
    const x = holder();
    $('#dcfDup').innerHTML = x ? `${uiTag('Trùng SN')} SN đã có ở <b>${esc(dcName(x))}</b>${x.removed ? ' (đã thanh lý)' : ''}. <a class="inline-link" href="#/dcim/devices?id=${Number(x.id)}">Mở thiết bị đó</a>` : '';
  };
  sn.addEventListener('input', showDup);
  $('#spDialogBody').addEventListener('change', showDup);      // the paste lookup fills the box without an input event
  $('#dcfSave').onclick = async () => {
    [sn, tag].forEach(x => x.setCustomValidity(sn.value.trim() || tag.value.trim() ? '' : 'Nhập SN hoặc asset tag (cần ít nhất một).'));
    if (!uiFormValid($('#spDialogBody'))) return;
    const twin = holder();
    if (twin && !await uiConfirm(`SN ${sn.value.trim()} đã có ở ${dcName(twin)}. Vẫn lưu thành hai dòng cùng SN?`, { okLabel: 'Vẫn lưu' })) return;
    const g = (id) => $(id).value.trim();
    const body = { ...dcFieldValues('dcf'), deviceId: g('#dcfId'), serial: g('#dcfSn'), assetTag: g('#dcfTag'),
      qty: Number(g('#dcfQty') || 1), removed: g('#dcfRemoved') === '1', slot: g('#dcfSlot'),
      ...(hasKids || !items.length ? {} : { parentId: $('#dcfParent').value ? Number($('#dcfParent').value) : null }) };
    $('#dcfSave').disabled = true;
    try {
      const saved = await (a ? api.dcAssets.updateAsset(a.id, { body }) : api.dcAssets.createAsset({ body }));
      $('#spDialog').close();
      const name = body.deviceId || body.serial || body.assetTag;
      uiToast(a ? `Đã lưu thiết bị ${name}.` : `Đã thêm thiết bị ${name}.`, a ? {} : { undo: async () => {
        await api.dcAssets.deleteAsset(saved.id); dcState.cur = null; await dcLoad();
        if (dcOnPage()) { uiSetHashParams({ id: '' }); dcRender(); }
      } });
      await dcLoad();
      if (!dcOnPage()) return;      // opened from another page (rack, capex): its URL and focus are its own
      const opener = a ? '#dcEdit' : from ? '#dcClone' : '[data-dc-add]';
      if (a) { dcRender(); uiReturnFocus(opener); return; }
      dcState.cur = saved.id;      // show the new device, clearing the filters (e.g. a search for the source's name) that would hide it
      const item = dcState.data.items.find(x => x.id === saved.id);
      if (item && !dcFiltered([item]).length) Object.assign(dcState, DC_F0, { showRemoved: dcState.showRemoved || item.removed });
      dcRender(true);
      $(`#dc-${saved.id}`)?.scrollIntoView({ block: 'nearest' });
      uiReturnFocus(opener);
    } catch (err) { if (!uiFieldError($('#spDialogBody'), err)) uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#dcfSave').disabled = false; }
  };
  if (!a) dcPasteWire(blank);
  if (from) $('#dcfId').focus();
  $('#dcfKind').onchange = () => {      // a new device takes the group of its kind; an edited one keeps what the admin set
    const k = kindList.find(x => x.code === $('#dcfKind').value);
    if (!a && k && k.category) $('#dcfCat').value = k.category;
  };
  $('#dcfGen').onclick = async () => {
    const g = (id) => $(id).value.trim(), note = $('#dcfGenNote'), site = siteList.find(x => String(x.id) === g('#dcfSite'));
    note.classList.add('hidden');
    uiSetStatus($('#spDialogMsg'), '');
    try {
      const r = await api.dcAssets.makeAssetCode({ body: { id: a ? a.id : undefined, kind: g('#dcfKind'), serial: g('#dcfSn'), acquiredOn: g('#dcfDate') || null,
        location: g('#dcfLoc'), siteCode: site ? site.code : '' } });
      if (r.code) {
        $('#dcfTag').value = r.code;
        const why = [r.siteFrom === 'rack' && site && site.code !== r.site ? `Địa điểm lấy theo tủ rack (${r.site}), không theo ô Site.` : '',
          r.suffixed ? 'Đã thêm hậu tố vì trùng với mã tài sản khác.' : ''].filter(Boolean).join(' ');
        if (why) { note.textContent = why; note.classList.remove('hidden'); }
        return;
      }
      uiSetStatus($('#spDialogMsg'), `Thiếu: ${r.missing.join(', ')}${r.missing.includes('địa điểm (Site)') ? ' — chọn Địa điểm (Site) rồi sinh lại' : ''}`, 'error');
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
}

/* DD: paste one serial / one Excel row → fill the cells that are empty or that the previous paste filled; a cell the admin typed
   (or the clone copied) stays and the difference is listed. blank = the form opened empty, so its defaults may be replaced. */
const DC_PASTE = { deviceId: 'Id', category: 'Cat', kind: 'Kind', brand: 'Brand', model: 'Model', vendorId: 'Vendor', serial: 'Sn', assetTag: 'Tag', location: 'Loc',
  acquiredOn: 'Date', removed: 'Removed', qty: 'Qty', business: 'Biz', env: 'Env', bizType: 'Type', notes: 'Notes' };      // field → #dcf… id
const DC_PASTE_LABEL = { ...DC_BE_LABEL, deviceId: 'Tên thiết bị', model: 'Model', serial: 'Số serial', assetTag: 'Asset tag', removed: 'Tình trạng', qty: 'Số lượng' };
function dcPasteWire(blank) {
  const box = $('#dcfPaste'), out = $('#dcfFound'), auto = blank ? { category: 'server', qty: '1', removed: '0' } : {}, base = { ...auto };
  const el = (f) => $(`#dcf${DC_PASTE[f]}`), form = $('#spDialogBody');
  let seq = 0;
  const run = async () => {
    const text = box.value, mine = ++seq;
    if (!text.trim()) { box.focus(); return; }
    out.innerHTML = '<p class="muted-sub">Đang tra…</p>';
    let r, bad = '';                                          // refused: the cells of the previous paste are cleared all the same
    try { r = await api.dcAssets.lookupPaste({ body: { text, columns: uiPrefList('dcPasteCols') } }); }
    catch (err) { r = { values: {}, from: {}, others: [] }; bad = err.message; }
    if (mine !== seq || !form.contains(box)) return;           // pasted again, or the dialog now shows something else
    const sn = $('#dcfSn').value.trim(), pasted = String(r.values.serial || '');
    if (sn && pasted && sn !== auto.serial && sn.toUpperCase() !== pasted.toUpperCase()) {      // never mix two machines in one form
      r = { values: {}, from: {}, others: [] }; bad = `Ô Số serial đang là ${sn}, khác SN vừa dán (${pasted}). Xoá ô đó rồi bấm Tra cứu.`;
    }
    if (r.columns) uiSetPref('dcPasteCols', JSON.stringify(r.columns));
    const by = {}, kept = r.others.map(o => ({ ...o }));
    Object.keys(DC_PASTE).forEach(f => {
      const e = el(f), v = f === 'removed' ? (r.values.removed ? '1' : '') : String(r.values[f] ?? '');
      if (!e) return;
      if (e.value && e.value !== auto[f]) {
        if (v && v !== e.value) kept.push({ field: f, value: r.values[f], source: r.from[f] });
        return;
      }
      e.value = v || base[f] || '';
      auto[f] = e.value;
      if (v && e.value === v) (by[r.from[f]] ||= []).push(DC_PASTE_LABEL[f]);
    });
    ['#dcfSn', '#dcfTag', '#dcfId'].forEach(id => { $(id).setCustomValidity(''); if ($(id).getAttribute('aria-invalid')) uiFieldCheck($(id)); });
    out.innerHTML = bad ? `<p role="alert"><b>${esc(bad)}</b></p>` : dcPasteHtml(r, by, kept);
    const forget = $('#dcfForget');
    if (forget) forget.onclick = () => { uiSetPref('dcPasteCols', ''); forget.closest('p').textContent = 'Đã quên thứ tự cột. Lần sau dán kèm dòng tiêu đề.'; };
  };
  box.addEventListener('paste', (ev) => { ev.preventDefault(); box.value = ev.clipboardData.getData('text/plain'); run(); });      // replaces the last paste
  $('#dcfLookup').onclick = run;
}
function dcPasteHtml(r, by, kept) {
  if (r.holder) return `<p role="alert"><b>SN đã có trong sổ: ${esc(r.holder.name)}${r.holder.removed ? ' (đã thanh lý)' : ''}.</b> Không điền gì để tránh tạo hai dòng cho một máy. Mở thiết bị đó để sửa.</p>`;
  const line = (s) => `<li>${esc(s.source)}: ${esc([s.label, s.model, s.ip].filter(Boolean).join(' · '))}${s.fresh ? '' : ` <span class="muted-sub">(thấy lần cuối ${esc(uiDateTime(s.lastSeen))}, không dùng để điền)</span>`}</li>`;
  const filled = Object.entries(by).map(([src, fs]) => `<li><b>${esc(src)}</b>: ${esc(fs.join(', '))}</li>`).join('');
  return [filled ? `<p>Đã điền, kiểm tra lại trước khi bấm Thêm:</p><ul>${filled}</ul>` : '<p>Không có ô nào được điền thêm.</p>',
    r.readBy === 'remembered' ? '<p>Đọc theo thứ tự cột của lần dán trước. Nếu sai ô, <button class="btn btn-ghost btn-sm" type="button" id="dcfForget">quên thứ tự cột</button> rồi dán kèm dòng tiêu đề.</p>' : '',
    kept.length ? `<p>Giá trị khác, chưa dùng:</p><ul>${kept.map(o => `<li>${esc(DC_PASTE_LABEL[o.field])}: ${esc(o.source)} ghi <b>${esc(dcFieldText(o.field, o.value))}</b></li>`).join('')}</ul>` : '',
    r.seen.length ? `<details><summary>SN này có ở ${fmtInt(r.seen.length)} nơi</summary><ul>${r.seen.map(line).join('')}</ul></details>`
      : r.values.serial ? '<p class="muted-sub">Chưa nguồn nào biết SN này. Máy mới lắp có thể cần chờ lần đồng bộ kế tiếp.</p>' : '',
    ...r.notes.map(n => `<p class="muted-sub">${esc(n)}</p>`)].join('');
}

/* Device-type catalogue + asset-code rule (admin). Closing the dialog is enough: every action that changes devices reloads the page itself. */
async function dcKindsDialog(data = null) {
  let d = data;
  try { d ||= await api.dcAssets.listKinds(); } catch (err) { uiFail('Chưa tải được loại thiết bị', err); return; }
  dcState.kinds = d;
  const used = {}, catUsed = {};
  let prevN = 0;
  ((dcState.data && dcState.data.items) || []).forEach(a => {
    if (a.kind) used[a.kind] = (used[a.kind] || 0) + 1;
    catUsed[a.category] = (catUsed[a.category] || 0) + 1;
    if (a.assetTagPrev) prevN++;
  });
  const cats = d.categories || [];
  const catRows = cats.map(c => `<tr><td class="mono">${esc(c.code)}</td><td><b>${esc(c.name)}</b></td><td>${c.builtin ? uiTag('Dựng sẵn') : ''}</td><td class="num">${fmtInt(catUsed[c.code] || 0)}</td>
      <td>${c.builtin ? '' : `<button class="btn btn-ghost btn-sm" type="button" data-dcg-edit="${esc(c.code)}" aria-label="${esc(`Sửa nhóm ${c.name}`)}"><i data-lucide="pencil"></i></button>
      <button class="btn btn-ghost btn-sm" type="button" data-dcg-del="${esc(c.code)}" aria-label="${esc(`Xoá nhóm ${c.name}`)}"><i data-lucide="trash-2"></i></button>`}</td></tr>`).join('');
  const rows = d.kinds.map(k => `<tr><td class="mono">${esc(k.code)}</td><td><b>${esc(k.name)}</b></td><td class="mono">${esc(k.grp)}</td><td>${esc(dcCatName(k.category))}</td>
      <td class="wrap">${esc(k.keywords.join(', ') || '—')}</td><td class="num">${fmtInt(used[k.code] || 0)}</td>
      <td><button class="btn btn-ghost btn-sm" type="button" data-dck-edit="${esc(k.code)}" aria-label="${esc(`Sửa loại ${k.name}`)}"><i data-lucide="pencil"></i></button>
      <button class="btn btn-ghost btn-sm" type="button" data-dck-del="${esc(k.code)}" aria-label="${esc(`Xoá loại ${k.name}`)}"><i data-lucide="trash-2"></i></button></td></tr>`).join('');
  uiPanelDialog('Loại thiết bị & mã tài sản', `
    <div class="sp-h" role="heading" aria-level="4">Loại thiết bị (${fmtInt(d.kinds.length)})</div>
    <div class="table-scroll"><table class="data-table"><caption class="sr-only">Danh mục loại thiết bị</caption>
      <thead><tr><th>Mã</th><th>Tên</th><th>Nhóm mã</th><th>Nhóm thiết bị</th><th>Từ khoá</th><th class="num">Thiết bị</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody>${rows || uiEmptyRow(7, 'Chưa có loại.')}</tbody></table></div>
    <p><button class="btn btn-secondary btn-sm" type="button" id="dckNew"><i data-lucide="plus"></i>Thêm loại</button>
      <a class="btn btn-secondary btn-sm" href="#/dcim/suggestions?field=kind" data-sp-close>Xem đề xuất</a></p>
    <div class="sp-h" role="heading" aria-level="4">Nhóm thiết bị (${fmtInt(cats.length)})</div>
    <div class="table-scroll"><table class="data-table"><caption class="sr-only">Danh mục nhóm thiết bị</caption>
      <thead><tr><th>Mã</th><th>Tên</th><th><span class="sr-only">Loại nhóm</span></th><th class="num">Thiết bị</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody>${catRows || uiEmptyRow(5, 'Chưa có nhóm.')}</tbody></table></div>
    <p><button class="btn btn-secondary btn-sm" type="button" id="dcgNew"><i data-lucide="plus"></i>Thêm nhóm</button></p>
    <div class="sp-h" role="heading" aria-level="4">Quy tắc mã tài sản</div>
    <div class="form-grid-aligned dc-form"><label class="field sp-span2"><span>Mẫu mã</span><input id="dckTpl" class="mono" maxlength="255" value="${esc(d.template)}" autocomplete="off"></label></div>
    <ul class="dc-tokens">${d.tokens.map(t => `<li><code>${esc(t.token)}</code> ${esc(t.text)}</li>`).join('')}</ul>
    <p><button class="btn btn-secondary btn-sm" type="button" id="dckPrev">Xem trước</button>
      <button class="btn btn-primary btn-sm" type="button" id="dckSave">Lưu mẫu</button>
      <button class="btn btn-ghost btn-sm" type="button" id="dckDefault">Về mặc định</button>
      <button class="btn btn-secondary btn-sm" type="button" id="dckRecode">Đổi mã toàn bộ</button>${prevN ? `
      <button class="btn btn-ghost btn-sm btn-danger" type="button" id="dckClearPrev">Xoá mọi mã cũ</button>` : ''}</p>
    <div id="dckOut" aria-live="polite"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>`);
  refreshIcons();
  const msg = $('#spDialogMsg'), out = $('#dckOut'), tpl = () => $('#dckTpl').value.trim();
  const fail = (err) => uiSetStatus(msg, err.message, 'error');
  const reload = async () => { await dcLoad(); dcRender(); await dcKindsDialog(dcState.kinds); };
  const table = (head, body) => `<div class="table-scroll dc-preview"><table class="data-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  $('#dckNew').onclick = () => dcKindForm(null);
  $('#dcgNew').onclick = () => dcCatForm(null);
  const clr = $('#dckClearPrev');
  if (clr) clr.onclick = async () => {
    if (!await uiConfirm(`Xoá mã cũ của ${fmtInt(prevN)} thiết bị? Mã cũ sẽ mất và không tìm thiết bị theo mã đó được nữa.`, { danger: true, okLabel: 'Xoá mọi mã cũ' })) return;
    try { const r = await api.dcAssets.clearPrevTags(); await reload(); uiAlert(`Đã xoá mã cũ của ${fmtInt(r.cleared)} thiết bị.`); } catch (err) { fail(err); }
  };
  $('#dckSave').onclick = () => api.dcAssets.saveCodeRule({ body: { template: tpl() } }).then(() => dcKindsDialog(), fail);
  $('#dckDefault').onclick = () => api.dcAssets.saveCodeRule({ body: { template: '' } }).then(() => dcKindsDialog(), fail);
  $('#dckPrev').onclick = async () => {
    const a = dcState.data.items.find(x => !x.removed && x.kind && x.serial);      // first device with enough data
    if (!a) { uiSetStatus(msg, 'Chưa có thiết bị nào có đủ loại và SN để xem trước.', 'error'); return; }
    try {
      const r = await api.dcAssets.makeAssetCode({ body: { id: a.id, kind: a.kind, serial: a.serial, acquiredOn: a.acquiredOn, template: tpl() } });
      out.innerHTML = `<div class="empty-note">${r.code ? `${esc(dcName(a))} → <b class="mono">${esc(r.code)}</b>` : `${esc(dcName(a))}: thiếu ${esc(r.missing.join(', '))}.`}</div>`;
      uiSetStatus(msg, '');
    } catch (err) { fail(err); }
  };
  $('#dckRecode').onclick = async () => {
    try {
      const p = await api.dcAssets.recodeAssets({ body: { dryRun: true } });
      out.innerHTML = `<p>Mẫu <code>${esc(p.template)}</code>: <b>${fmtInt(p.total)}</b> thiết bị đổi mã · ${fmtInt(p.same)} giữ nguyên · ${fmtInt(p.totalSkipped)} bỏ qua.</p>
        ${p.changes.length ? table('<th>Thiết bị</th><th>Mã hiện tại</th><th>Mã mới</th>', p.changes.map(c => `<tr><td>${esc(c.deviceId || c.serial || `#${c.id}`)}</td><td class="mono">${esc(c.old || '—')}</td><td class="mono">${esc(c.new)}</td></tr>`).join('')) : ''}
        ${p.skipped.length ? `<details class="dc-issues"><summary>Bỏ qua (${fmtInt(p.totalSkipped)})</summary><p class="muted-sub">${esc(Object.entries(p.skipped.reduce((m, x) => (m[x.reason] = (m[x.reason] || 0) + 1, m), {})).map(([r, n]) => `${r}: ${fmtInt(n)}`).join(' · '))}</p><ul>${p.skipped.map(x => `<li>${esc(x.deviceId || `#${x.id}`)}: ${esc(x.reason)}</li>`).join('')}</ul></details>` : ''}
        ${p.total ? '<p><button class="btn btn-primary btn-sm" type="button" id="dckRecodeOk">Áp dụng</button></p>' : ''}`;
      const ok = $('#dckRecodeOk');
      if (ok) ok.onclick = async () => {
        if (!await uiConfirm(`Đổi mã ${fmtInt(p.total)} thiết bị? Nhãn đã dán cần in lại; mã cũ được giữ ở cột Mã cũ.`, { danger: true, okLabel: 'Đổi mã' })) return;
        try { await api.dcAssets.recodeAssets({ body: { dryRun: false, expect: p.total } }); await reload(); } catch (err) { fail(err); }
      };
    } catch (err) { fail(err); }
  };
  $('#spDialogBody').onclick = async (ev) => {
    const g = ev.target.closest('[data-dcg-edit],[data-dcg-del]');
    if (g) {
      const c = cats.find(x => x.code === (g.dataset.dcgEdit || g.dataset.dcgDel));
      if (g.dataset.dcgEdit) return dcCatForm(c);
      if (await uiConfirm(`Xoá nhóm ${c.name}?`, { okLabel: 'Xoá nhóm' })) api.dcAssets.removeCategory(c.code).then(reload, fail);
      return;
    }
    const b = ev.target.closest('[data-dck-edit],[data-dck-del]');
    if (!b) return;
    const k = d.kinds.find(x => x.code === (b.dataset.dckEdit || b.dataset.dckDel));
    if (b.dataset.dckEdit) return dcKindForm(k);
    if (await uiConfirm(`Xoá loại ${k.name}?`, { okLabel: 'Xoá loại' })) api.dcAssets.removeKind(k.code).then(() => dcKindsDialog(), fail);
  };
}

/* c = the category to edit (code is fixed), null = new. */
function dcCatForm(c) {
  uiPanelDialog(c ? `Sửa nhóm — ${esc(c.name)}` : 'Thêm nhóm thiết bị', `<div class="form-grid-aligned dc-form">
      ${dcInp('dcgCode', 'Mã nhóm', c && c.code, `maxlength="16" required autocomplete="off" placeholder="vd: lab"${c ? ' disabled' : ''}`)}
      ${dcInp('dcgName', 'Tên nhóm', c && c.name, 'maxlength="64" required')}</div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" id="dcgBack">Quay lại</button><button class="btn btn-primary btn-sm" type="button" id="dcgOk">${c ? 'Lưu' : 'Thêm'}</button>`);
  $('#dcgBack').onclick = () => dcKindsDialog();
  $('#dcgOk').onclick = async () => {
    const code = $('#dcgCode').value.trim(), name = $('#dcgName').value.trim();
    try { await (c ? api.dcAssets.updateCategory(c.code, { body: { name } }) : api.dcAssets.createCategory({ body: { code, name } })); await dcLoad(); dcRender(); await dcKindsDialog(dcState.kinds); }
    catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
}

/* k = the kind to edit (code is fixed), null = new. */
function dcKindForm(k) {
  uiPanelDialog(k ? `Sửa loại — ${esc(k.name)}` : 'Thêm loại thiết bị', `<div class="form-grid-aligned dc-form">
      ${dcInp('dckCode', 'Mã loại', k && k.code, `maxlength="8" required${k ? ' disabled' : ''}`)}
      ${dcInp('dckName', 'Tên loại', k && k.name, 'maxlength="64" required')}
      ${dcInp('dckGrp', 'Nhóm mã', k && k.grp, 'maxlength="8" required list="dckGrpList"')}
      <label class="field"><span>Nhóm thiết bị</span><select id="dckCat">${dcCats(k && k.category).map(([c, t]) => dcOpt(c, t, k ? k.category : 'server')).join('')}</select></label>
      ${dcInp('dckKw', 'Từ khoá nhận loại', k && k.keywords.join(', '), 'maxlength="255" placeholder="vd: switch, nexus"')}</div>
    <datalist id="dckGrpList"><option value="SYS"><option value="NET"><option value="SEC"></datalist>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" id="dckBack">Quay lại</button><button class="btn btn-primary btn-sm" type="button" id="dckOk">${k ? 'Lưu' : 'Thêm'}</button>`);
  $('#dckBack').onclick = () => dcKindsDialog();
  $('#dckOk').onclick = async () => {
    const g = (id) => $(id).value.trim();
    const body = { code: g('#dckCode'), name: g('#dckName'), grp: g('#dckGrp'), category: $('#dckCat').value, keywords: g('#dckKw') };
    try { await (k ? api.dcAssets.updateKind(k.code, { body }) : api.dcAssets.createKind({ body })); await dcKindsDialog(); }
    catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
}

function dcImportDialog() {
  dcState.file = null;
  uiPanelDialog('Nhập thiết bị Data Center từ Excel', `
    <p class="muted-sub">Mỗi sheet một nhóm (vd DC-Server, DC-Storage, DC-Network). Dòng tiêu đề có cột SN và các cột ID, BRAND, MODEL,
      ASSET TAG, ACQUISITION DATE, LOCATION, BUSINESS FUNCTION, Env. Ô chức năng gộp được điền xuống; nhóm “REMOVED” = đã thanh lý.
      Cột tuổi trong file được tính lại theo ngày đưa vào dùng.</p>
    ${uiDropzone('dcFile', 'Chọn file .xlsx', 'Tối đa 10 MB', '.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    <label class="infra-check"><input type="checkbox" id="dcMarkMissing"> Đánh dấu đã thanh lý các thiết bị có trong ICO nhưng không có trong file</label>
    <div id="dcPreview"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-secondary btn-sm" type="button" id="dcPrev" disabled>Kiểm tra</button>
   <button class="btn btn-primary btn-sm" type="button" id="dcCommit" disabled>Nhập</button>`);
  const msg = $('#spDialogMsg');
  $('#dcFile').addEventListener('change', (e) => { dcState.file = e.target.files[0] || null; $('#dcPrev').disabled = !dcState.file; $('#dcCommit').disabled = true; $('#dcPreview').innerHTML = ''; });
  $('#dcPrev').onclick = async () => {
    const fd = new FormData(); fd.append('file', dcState.file);
    uiSetStatus(msg, 'Đang đọc file…');
    try {
      const p = await api.dcAssets.preview({ body: fd });
      $('#dcPreview').innerHTML = dcPreviewHtml(p);
      uiSetStatus(msg, p.counts.rows ? `Sẵn sàng nhập ${fmtInt(p.counts.rows)} dòng.` : 'Không có dòng hợp lệ.', p.counts.rows ? 'ok' : 'error');
      $('#dcCommit').disabled = !p.counts.rows;
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  };
  $('#dcCommit').onclick = async () => {
    const fd = new FormData(); fd.append('file', dcState.file);
    $('#dcCommit').disabled = true;
    try {
      const r = await api.dcAssets.commit({ query: { markMissing: $('#dcMarkMissing').checked }, body: fd });
      $('#spDialog').close();
      await dcLoad(); dcRender();
      uiAlert(`Đã nhập: ${fmtInt(r.new)} mới, ${fmtInt(r.update)} cập nhật, ${fmtInt(r.same)} không đổi${r.removed ? `, ${fmtInt(r.removed)} đánh dấu đã thanh lý` : ''}${r.errors ? `; ${fmtInt(r.errors)} dòng lỗi bị bỏ qua` : ''}.`);
    } catch (err) { uiSetStatus(msg, err.message, 'error'); $('#dcCommit').disabled = false; }
  };
}

function dcPreviewHtml(p) {
  const c = p.counts;
  const act = { new: uiTag('Mới'), update: uiTag('Cập nhật'), same: '<span class="muted-sub">Không đổi</span>' };
  const list = (title, arr, fn) => arr.length ? `<details class="dc-issues"><summary>${esc(title)} (${fmtInt(arr.length)})</summary><ul>${arr.map(x => `<li>${fn(x)}</li>`).join('')}</ul></details>` : '';
  return `<dl class="sp-dl">
      <div class="sp-dl-item"><dt>Sheet</dt><dd>${p.sheets.map(s => `${esc(s.name)} (${fmtInt(s.rows)})`).join(' · ')}</dd></div>
      <div class="sp-dl-item"><dt>Kết quả</dt><dd>${fmtInt(c.new)} mới · ${fmtInt(c.update)} cập nhật · ${fmtInt(c.same)} không đổi · ${fmtInt(c.errors)} lỗi
        ${c.missing ? ` · ${fmtInt(c.missing)} thiết bị trong ICO không có trong file` : ''}</dd></div></dl>
    ${list('Dòng lỗi (bỏ qua)', p.errors, e => `${esc(e.sheet)} dòng ${esc(e.row)} ${esc(e.deviceId || e.serial || '')}: ${esc(e.errors.join('; '))}`)}
    ${list('Asset tag trùng giữa các thiết bị (ghép theo SN + ID)', p.duplicateTags, d => `${esc(d.assetTag)}: ${esc(d.rows.join(', '))}`)}
    ${list('SN trùng giữa các dòng (kiểm tra lại file)', p.duplicateSerials, d => `${esc(d.serial)}: ${esc(d.rows.join(', '))}`)}
    <div class="table-scroll dc-preview" role="region" tabindex="0" aria-label="Xem trước"><table class="data-table">
      <caption class="sr-only">Xem trước dữ liệu nhập</caption>
      <thead><tr><th>Dòng</th><th>Thiết bị</th><th>SN · asset tag</th><th>Đưa vào dùng</th><th>Thay đổi</th></tr></thead>
      <tbody>${p.rows.filter(r => r.action !== 'same').slice(0, 100).map(r => `<tr><td>${esc(r.sheet)} · ${esc(r.row)}</td>
        <td>${esc(r.deviceId || '—')}<span class="muted-sub">${esc([r.brand, r.model].filter(Boolean).join(' '))}${r.removed ? ' · đã thanh lý' : ''}</span></td>
        <td class="mono">${esc(r.serial || '—')}<span class="muted-sub">${esc(r.assetTag || '')}</span></td>
        <td>${dcDate(r.acquiredOn)}</td><td>${act[r.action]}</td></tr>`).join('') || uiEmptyRow(5, 'Không có thay đổi so với dữ liệu hiện có.')}</tbody></table></div>`;
}

function dcBind() {
  const mount = $('#dcAssetsMount');
  if (!mount || mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('click', (e) => {
    if (e.target.closest('[data-dc-clear]')) { Object.assign(dcState, DC_F0); dcRender(); uiReturnFocus('#dcQ'); }
  });
  mount.addEventListener('input', (e) => {
    if (e.target.id === 'dcQ') { dcState.q = e.target.value; const pos = e.target.selectionStart; dcRender(); const i = $('#dcQ'); i.focus(); i.setSelectionRange(pos, pos); }
  });
  mount.addEventListener('change', (e) => {
    const id = e.target.id;
    if (id === 'dcCat') dcState.cat = e.target.value;
    else if (id === 'dcKind') dcState.kind = e.target.value;
    else if (id === 'dcAge') dcState.age = e.target.value;
    else if (id === 'dcLevel') dcState.level = e.target.value;
    else if (id === 'dcIssues') dcState.onlyIssues = e.target.checked;
    else if (id === 'dcRemoved') dcState.showRemoved = e.target.checked;
    else if (id === 'dcWCase') dcState.wCase = e.target.value;
    else if (id === 'dcSelAll') {
      (dcState.shown || []).forEach(x => (e.target.checked ? dcState.sel.add(x) : dcState.sel.delete(x)));
      $$('[data-dc-sel]').forEach(c => { c.checked = e.target.checked; });
      dcBulkBar(); return;
    } else if (e.target.dataset.dcSel) {
      const x = Number(e.target.dataset.dcSel);
      if (e.target.checked) dcState.sel.add(x); else dcState.sel.delete(x);
      dcBulkBar(); return;
    } else return;
    dcRender();
  });
  mount.addEventListener('click', async (e) => {
    const xl = e.target.closest('[data-dc-xlsx], [data-dc-wxlsx]');
    if (xl) { await (xl.hasAttribute('data-dc-xlsx') ? dcExport() : dcWarrantyExport(xl)); return; }
    const report = e.target.closest('[data-dc-report]');
    if (report) { api.dcAssets[report.dataset.dcReport].download(); return; }
    if (e.target.closest('[data-dc-reload]')) { mount.innerHTML = uiLoading(); await dcLoad(); dcRender(); return; }
    if (e.target.closest('[data-dc-import]')) { dcImportDialog(); return; }
    if (e.target.closest('[data-dc-add]')) { dcForm(null); return; }
    if (e.target.closest('[data-dc-receive]')) { dcReceive(); return; }
    if (e.target.closest('[data-dc-mail]')) { dcMailDialog(); return; }
    if (e.target.closest('[data-dc-inventory]')) { dcInventoryDialog(); return; }
    if (e.target.closest('[data-dc-kinds]')) { dcKindsDialog(); return; }
    if (e.target.closest('[data-dc-suggest]')) { location.hash = '#/dcim/suggestions'; return; }
    if (e.target.closest('[data-dc-bulk]')) { dcBulkDecision(); return; }
    if (e.target.closest('[data-dc-edit]')) { dcBulkEdit(); return; }
    if (e.target.closest('[data-dc-fill-date]')) {      // the verdict's next step: pick exactly the devices it counts
      dcState.sel = new Set(dcState.data.items.filter(a => a.noData && !a.removed && !a.component).map(a => a.id));
      dcRender(); dcBulkEdit('acquiredOn'); return;
    }
    if (e.target.closest('[data-dc-clear]')) { dcState.sel.clear(); $$('[data-dc-sel]').forEach(c => { c.checked = false; }); dcBulkBar(); return; }
    if (e.target.closest('[data-dc-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const row = e.target.closest('[data-dc-id]');
    if (row && !e.target.closest('a, button, input')) dcSelect(Number(row.dataset.dcId), true);
  });
  mount.addEventListener('keydown', (e) => {
    if (e.key === ' ' && e.target.id === 'dcList') { e.preventDefault(); $(`[data-dc-sel="${dcState.cur}"]`)?.click(); return; }
    if (e.target.closest('#dcList')) uiListKeys(e, 'dcId', String(dcState.cur), (k) => dcSelect(Number(k), false, true), () => uiFocusDetail('#dcDetail'));
  });
}

/* Dell warranty (OME) ↔ Opex reconciliation (G4b): one row per server with a finding, filter by case. */
const DC_WCASE_SHORT = { no_opex: 'Chưa có Opex', opex_before_dell: 'Opex hết trước Dell', dell_expired_opex_active: 'Dell hết, Opex còn', expired_critical: 'Hết BH, VM quan trọng' };
/* Worst level, count per level and count per reason of the warranty findings (one conclusion instead of N identical level pills). */
function dcWarrantySummary(w) {
  const by = (f) => w.items.reduce((m, i) => { m[f(i)] = (m[f(i)] || 0) + 1; return m; }, {});
  const lv = by(i => i.level), cs = by(i => i.case);
  return { n: w.items.length, worst: uiWorst('warn', ...w.items.map(i => i.level)),
    counts: ['crit', 'bad', 'warn'].filter(l => lv[l]).map(l => `${fmtInt(lv[l])} ${UI_LEVELS[l][1]}`).join(' · '),
    reasons: w.cases.filter(c => cs[c.case]).map(c => `${fmtInt(cs[c.case])} máy: ${c.label}`) };
}
/* solo (empty device list): the warranty block is the page's only conclusion; else one line in the panel head. */
function dcWarrantyLead(w, solo) {
  if (!w.items.length) return '';
  const s = dcWarrantySummary(w), text = `${fmtInt(s.n)} máy chủ cần đối chiếu bảo hành (${s.counts})`;
  return solo ? uiVerdict(s.worst, 'Bảo hành Dell ↔ Opex', `${text}.`, s.reasons, 'Kết luận bảo hành')
    : `<p class="dc-wline">${uiLevelPill(s.worst)} ${esc(`${text} — ${s.reasons.join(' · ')}.`)}</p>`;
}

const dcWarrantyList = (w) => w.items.filter(i => !dcState.wCase || i.case === dcState.wCase);
async function dcWarrantyExport(btn) {
  const cols = [['code', 'Mã đối soát'], ['host', 'Máy chủ'], ['name', 'Tên OME'], ['serviceTag', 'Service tag'], ['model', 'Model'], ['dellEnd', 'Bảo hành Dell đến'], ['dellService', 'Gói dịch vụ Dell'],
    ['opex', 'Opex bảo hành'], ['systems', 'Hệ thống mức 1–2'], ['vms', 'VM đang chạy', 'int'], ['caseLabel', 'Chênh lệch'], ['level', 'Mức']];
  const rows = dcWarrantyList(dcState.warranty).map(i => ({ ...i, host: i.host || i.name, dellEnd: i.dellEnd ? dcDate(i.dellEnd) : '',
    opex: i.opex ? [i.opex.code || (DC_COV[i.opex.state] || DC_COV.none)[2], i.opex.title, i.opex.end ? `hết ${dcDate(i.opex.end)}` : ''].filter(Boolean).join(' · ') : 'Chưa có Opex',
    systems: i.systems.map(x => `${x.code} (mức ${x.criticality})`).join(', '), level: uiLevelText(i.level) }));
  await uiExportList({ btn, filename: 'ICO_Bao_hanh_Dell_Opex', title: 'Bảo hành Dell - Opex', cols, rows,
    notes: [['Loại chênh lệch', uiSelectText($('#dcWCase'), { skipEmpty: true })]] });
}

function dcWarrantyHtml(w, solo) {
  if (!w || !w.configured) return '';
  const lead = dcWarrantyLead(w, solo);
  const count = (c) => w.items.filter(i => i.case === c).length;
  const list = dcWarrantyList(w);
  const opex = (o) => !o ? '<span class="muted-sub">Chưa có Opex</span>'
    : `${o.code ? `<span class="mono">${esc(o.code)}</span>` : esc(DC_COV[o.state] ? DC_COV[o.state][2] : o.state)}<span class="muted-sub">${o.title ? esc(o.title) + ' · ' : ''}hết ${dcDate(o.end)}</span>`;
  const rows = list.slice(0, 500).map(i => `<tr>
      <td class="mono">${esc(i.code)}</td>
      <td data-label="Máy chủ"><a class="entity-link" href="${esc(uiEntityHref('server', i.serviceTag))}"><strong>${esc(i.host || i.name)}</strong></a><span class="muted-sub">${esc([i.host ? i.name : '', i.serviceTag, i.model].filter(Boolean).join(' · '))}</span></td>
      <td data-label="Bảo hành Dell đến">${dcDate(i.dellEnd)}<span class="muted-sub">${esc(i.dellService || '')}</span></td>
      <td data-label="Opex bảo hành">${opex(i.opex)}</td>
      <td data-label="Hệ thống mức 1–2">${i.systems.length ? esc(i.systems.map(x => `${x.code} (mức ${x.criticality})`).join(', ')) + `<span class="muted-sub">${fmtInt(i.vms)} VM đang chạy</span>` : '—'}</td>
      <td data-label="Chênh lệch">${esc(i.caseLabel)}</td><td data-label="Mức">${uiLevelPill(i.level)}</td></tr>`).join('');
  return `${solo ? lead : ''}<section class="panel" id="dcWarranty">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Bảo hành Dell ↔ Opex</div>
      <p class="panel-sub">Máy chủ Dell trong OpenManage Enterprise, ghép service tag với danh sách SN của Opex bảo hành phần cứng.
        Cập nhật bảo hành: ${w.warrantyAt ? uiDateTime(w.warrantyAt, 'short') : 'chưa đọc'}.</p></div>
      <div class="panel-toolbar infra-toolbar"><select id="dcWCase" class="dc-wcase" aria-label="Loại chênh lệch">${dcOpt('', `Mọi loại (${fmtInt(w.items.length)})`, dcState.wCase)}${w.cases.map(c => dcOpt(c.case, `${DC_WCASE_SHORT[c.case] || c.label} (${fmtInt(count(c.case))})`, dcState.wCase)).join('')}</select>
        ${uiXlsxButton('data-dc-wxlsx', list.length)}</div></div>
    ${solo ? '' : lead}
    ${w.items.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Đối chiếu bảo hành Dell và Opex"><table class="data-table infra-table table-stack dc-wtable">
      <caption class="sr-only">Đối chiếu bảo hành Dell và Opex</caption>
      <thead><tr><th>Mã đối soát</th><th>Máy chủ</th><th>Bảo hành Dell đến</th><th>Opex bảo hành</th><th>Hệ thống mức 1–2</th><th>Chênh lệch</th><th>Mức</th></tr></thead>
      <tbody>${rows || uiEmptyRow(7, 'Không có máy chủ thuộc loại này.')}</tbody></table></div>
      <p class="muted-sub">${fmtInt(list.length)} máy chủ${list.length > 500 ? ' (hiện 500 dòng đầu)' : ''}. Máy hết bảo hành chưa có Opex gia hạn được gợi ý ở Ngân sách → Ngân sách năm sau → “Bảo hành Dell”.${w.opexDetail ? '' : ' Mã Opex cần quyền xem Chi phí.'}</p>`
      : uiNote('Không có chênh lệch giữa bảo hành Dell và Opex.')}
  </section>`;
}
