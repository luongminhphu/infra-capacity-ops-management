/* =========================================================
   Chi phí & Hợp đồng IT — Nhà cung cấp (hồ sơ, tên viết tắt) và So sánh báo giá
   (gói 3 báo giá: đọc file, kiểm tra công thức, so sánh, phiếu đánh giá NCC, chọn NCC).
   Parsing, checks, alignment and scores are computed by the backend (spend/quotes.py).
   Vendor columns always use the short name (label) returned by the API.
   ========================================================= */

const qtState = { list: null, current: null, comparison: null, tab: 'quotes', bound: false, error: null };
const vdState = { list: null, q: '', bound: false, error: null, sel: null, profile: null, deep: false };
const QT_STATUS = { draft: ['na', 'Nháp'], comparing: ['warn', 'Đang so sánh'], selected: ['ok', 'Đã chọn NCC'], closed: ['na', 'Đóng'] };
const QT_TABS = ['quotes', 'compare', 'eval', 'decide'];
const QT_STATE = { pending: 'Chưa đọc', extracted: 'Chờ kiểm tra', verified: 'Đã kiểm tra', failed: 'Không đọc được' };   // workflow states: neutral tags (MASTER §3)
const QT_WS = { cabling: 'Cabling (gồm Hub)', network: 'Network', vc: 'Video Conference', other: 'Khác' };
const QT_LINE = { item: 'Hàng', note: 'Chi tiết', discount: 'Chiết khấu', subtotal: 'Cộng', vat: 'VAT', total: 'Tổng' };   // short: the select column is narrow
/* Check results from the backend (spend/quotes.check, spend/renovation): `label` comes with each finding (quotes.FINDING_LABELS). */
function qtFindingsHtml(list, tone) {
  return list.length ? `<ul class="qt-findings">${list.map(x => `<li class="${tone || (x.severity === 'crit' ? 'crit' : 'warn')}"><b>${esc(x.label || x.code)}</b> <span>${esc(x.message)}</span></li>`).join('')}</ul>` : '';
}
const QT_METHOD = { excel: 'đọc Excel', docx: 'đọc Word', pdf: 'đọc PDF', ai: 'đọc bằng AI', manual: 'nhập tay' };
const VD_STATUS = { active: ['ok', 'Đang dùng'], paused: ['warn', 'Tạm ngừng'], blocked: ['bad', 'Không hợp tác'] };
const qtNum = (v, d = 0) => uiNumber(v, d);
const qtRaw = (v) => (v === null || v === undefined) ? '' : String(v);
/* Money typed in an input, read like the backend (parse_number): 1.631.800.000 / 1,631,800,000 / 1631800000 / 1.234,5. */
function qtParseMoney(s) {
  const t = String(s ?? '').replace(/\s/g, '');
  if (!/^-?[\d.,]+$/.test(t)) return null;
  const dot = t.lastIndexOf('.'), com = t.lastIndexOf(',');
  let n;
  if (dot >= 0 && com >= 0) n = dot > com ? t.replace(/,/g, '') : t.replace(/\./g, '').replace(',', '.');
  else {
    const sep = dot >= 0 ? '.' : (com >= 0 ? ',' : '');
    const parts = sep ? t.split(sep) : [t];
    n = parts.length > 1 && parts.slice(1).every(p => p.length === 3) ? parts.join('') : (sep ? t.replace(sep, '.') : t);
  }
  const v = Number(n);
  return Number.isFinite(v) ? v : null;
}
/* Shown grouped vi-VN in inputs (1.631.800.000; decimals 1.234,56), like everywhere else in the app. */
const qtMoneyIn = (v) => (v === null || v === undefined || v === '') ? '' : Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 2 });
function qtMoneyFix(input) {
  const v = qtParseMoney(input.value);
  if (v !== null) input.value = qtMoneyIn(v);
}
const qtVatLabel = (q) => (q.vatRates && q.vatRates.length > 1)
  ? `VAT ${q.vatRates.map(r => r === 0 ? 'KCT' : `${qtNum(r, 2)}\u00a0%`).join(' / ')}`
  : (q.vatPct !== null ? `VAT ${qtNum(q.vatPct, 2)}\u00a0%` : '');

async function qtDownload(download, btn) {
  if (btn) btn.disabled = true;
  try { await download(); }
  catch (err) { uiFail('Chưa tải được file', err, () => qtDownload(download, btn)); } finally { if (btn) btn.disabled = false; }
}

/* =================================================================== Nhà cung cấp */
async function renderVendorsPage() {
  const v = uiHashParams().get('vendor');      // a shared link opens that vendor (phones: the sheet)
  if (v) { vdState.sel = v; vdState.deep = true; }
  try { vdState.list = await api.spendQuotes.listVendorProfiles(); vdState.error = null; }
  catch (err) { vdState.list = []; vdState.error = err.message; }
  vdRender();
  vdBind();
}

const vdLv = (v) => ((VD_STATUS[v.status] || ['na'])[0]);
/* The vendors the search box keeps, in screen order: worst status first (blocked, paused), then the bigger spend. */
function vdSorted() {
  const q = vdState.q.toLowerCase();
  return (vdState.list || []).filter(v => !q || [v.name, v.shortName, ...(v.aliases || []), ...(v.tags || [])].some(x => (x || '').toLowerCase().includes(q)))
    .sort((a, b) => uiLevelCmp(vdLv(a), vdLv(b)) || (b.opexTotal + b.capexTotal) - (a.opexTotal + a.capexTotal));
}
function vdExport(btn) {
  return uiExportList({ btn, filename: 'ICO_Nha_cung_cap', title: 'Nhà cung cấp',
    cols: [{ key: 'name', label: 'Nhà cung cấp' }, { key: 'short', label: 'Tên viết tắt' }, { key: 'tags', label: 'Lĩnh vực' }, { key: 'status', label: 'Trạng thái' },
      { key: 'opex', label: 'Opex (đ)', fmt: 'int' }, { key: 'capex', label: 'Capex (đ)', fmt: 'int' }, { key: 'quotes', label: 'Báo giá', fmt: 'int' }, { key: 'contracts', label: 'Hợp đồng', fmt: 'int' }, { key: 'devices', label: 'Thiết bị DC', fmt: 'int' }],
    rows: vdSorted().map(v => ({ name: v.name, short: v.shortName || '', tags: (v.tags || []).join(', '), status: (VD_STATUS[v.status] || ['', v.statusLabel])[1],
      opex: Number(v.opexTotal) || 0, capex: Number(v.capexTotal) || 0, quotes: v.quotes, contracts: v.contracts, devices: v.devices })),
    notes: [['Tìm', vdState.q.trim()]] });
}

function vdRender() {
  const list = vdSorted();
  const noShort = (vdState.list || []).filter(v => !v.shortName).length;
  const anyLv = list.some(v => vdLv(v) !== 'ok');      // every vendor in use: no level column
  const rows = list.map(v => `<li class="hm-row" role="option" id="vd-opt-${esc(v.id)}" data-vd-id="${esc(v.id)}" aria-selected="${uiWide() && String(v.id) === String(vdState.sel)}">
      ${anyLv ? `<span class="hm-lv${vdLv(v) === 'ok' ? '' : ` lv-${esc(vdLv(v))}`}" aria-hidden="true"></span>` : ''}
      <span class="hm-t">${esc(v.shortName || v.name)}</span>
      <span class="hm-r"><b>${spMoney(v.opexTotal + v.capexTotal)}</b>${esc(v.quotes)} báo giá đã nhận · ${esc(v.contracts)} HĐ${v.devices ? ` · ${esc(v.devices)} thiết bị` : ''}</span>
      <span class="hm-m">Opex ${spMoney(v.opexTotal)} · Capex ${spMoney(v.capexTotal)}<span class="muted-sub">${esc([v.shortName ? v.name : '', ...v.tags].filter(Boolean).join(' · '))} ${vdLv(v) === 'ok' ? '' : uiTag((VD_STATUS[v.status] || ['', v.statusLabel])[1])}</span></span></li>`).join('');
  const all = vdState.list || [], total = all.reduce((n, v) => n + v.opexTotal + v.capexTotal, 0), top = all.slice().sort((a, b) => (b.opexTotal + b.capexTotal) - (a.opexTotal + a.capexTotal))[0];
  // a conclusion only when something is judged (a paused / blocked vendor), said in finance words, not the 4 health levels
  const off = all.filter(v => v.status !== 'active'), worst = off.some(v => v.status === 'blocked') ? 'bad' : 'warn';
  const verdict = off.length ? uiVerdictBand(UI_LEVELS[worst][0], `${spFinTag(worst, VD_STATUS[worst === 'bad' ? 'blocked' : 'paused'][1])}<span>${all.length} nhà cung cấp</span>`,
    esc(`${off.length} nhà cung cấp đang tạm ngừng hoặc không hợp tác: ${off.slice(0, 3).map(v => v.shortName || v.name).join(', ')}${off.length > 3 ? '…' : ''}.`),
    uiVerdictPoints([...(top && total ? [`Lớn nhất: ${top.shortName || top.name}, ${spMoney(top.opexTotal + top.capexTotal)}.`] : []), ...(noShort ? [`${noShort} nhà cung cấp chưa có tên viết tắt.`] : [])]), 'Kết luận nhà cung cấp')
    : all.length ? uiVerdictBand('ok', `${spFinTag('ok', 'Đang dùng')}<span>${all.length} nhà cung cấp</span>`,
      esc('Không nhà cung cấp nào tạm ngừng hoặc không hợp tác.'), uiVerdictPoints(noShort ? [`${noShort} nhà cung cấp chưa có tên viết tắt.`] : []), 'Kết luận nhà cung cấp') : '';
  $('#spendMount').innerHTML = `${vdState.error ? uiError(vdState.error) : ''}${uiListPage({ verdict, title: 'Nhà cung cấp',
    sub: 'Tên viết tắt dùng thống nhất trong bảng so sánh, phiếu đánh giá và tờ trình. Tên gọi khác giúp nhận đúng NCC khi tên trên báo giá viết khác.',
    bar: uiListBar({ qAttr: 'data-vd-q', q: vdState.q, placeholder: 'Tên, viết tắt, lĩnh vực', extra: `${uiXlsxButton('data-vd-xlsx')}${spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-vd-new><i data-lucide="plus"></i>Thêm nhà cung cấp</button>' : ''}` }),
    split: `<section class="hm-split cp-split sp-split" aria-label="Nhà cung cấp">
      <div class="hm-list">${rows ? `<ul class="hm-rows${anyLv ? '' : ' no-lv'}" id="vdList" role="listbox" tabindex="0" aria-label="Nhà cung cấp">${rows}</ul>
        <div class="hm-hint"><span>${list.length} nhà cung cấp</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>`
        : uiEmpty(vdState.list && vdState.list.length ? 'Không có nhà cung cấp nào khớp.' : 'Chưa có nhà cung cấp. Bấm Thêm nhà cung cấp, hoặc NCC được tạo khi nhập Opex, Capex, tải lên báo giá.',
          vdState.list && vdState.list.length ? '' : '<a class="btn btn-secondary btn-sm" href="#/budget/opex">Mở Opex</a> <a class="btn btn-secondary btn-sm" href="#/procure/quotes">Mở So sánh báo giá</a>')}</div>
      <div class="hm-detail sp-detail" id="vdDetail" aria-live="polite" aria-labelledby="spPaneTitle">${rows ? uiNote('Đang mở…') : uiEmpty('Chọn một nhà cung cấp ở danh sách bên trái.')}</div>
    </section>` })}`;
  refreshIcons();
  if (!list.length) return;
  const deep = vdState.deep && list.some(v => String(v.id) === String(vdState.sel));
  vdState.deep = false;
  if (deep && !uiWide()) vdOpen(vdState.sel, false, true);      // a link: the phone sheet; wide screens take it from uiShowFirst
  else uiShowFirst(list.map(v => String(v.id)), String(vdState.sel), (id) => vdOpen(id, false, true));
}

function vdBind() {
  if (vdState.bound) return;
  vdState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('input', (e) => {
    if (spState.sub !== 'vendors' || !e.target.closest('[data-vd-q]')) return;
    vdState.q = e.target.value;
    const pos = e.target.selectionStart;
    vdRender();
    const box = $('[data-vd-q]'); if (box) { box.focus(); box.setSelectionRange(pos, pos); }
  });
  mount.addEventListener('click', (e) => {
    if (spState.sub === 'vendors' && spHandleRef(e)) return;
    const xb = spState.sub === 'vendors' && e.target.closest('[data-vd-xlsx]');
    if (xb) return vdExport(xb);
    if (spState.sub === 'vendors' && e.target.closest('[data-vd-new]')) return vdEdit(null);
    const row = spState.sub === 'vendors' && e.target.closest('[data-vd-id]');
    if (row) vdOpen(row.dataset.vdId, false, false);
  });
  mount.addEventListener('keydown', (e) => {
    if (spState.sub !== 'vendors' || !e.target.closest('#vdList')) return;
    uiListKeys(e, 'vdId', String(vdState.sel), (k, focus) => vdOpen(k, focus));
  });
}

/* A vendor profile in the right pane (phones: a sheet); the edit form is a dialog on top. */
async function vdOpen(id, focus, cached) {
  const stale = spOpenToken();
  vdState.sel = id;      // before the request: a slower answer of an earlier row must not replace this one
  let v = cached && vdState.profile && String(vdState.profile.id) === String(id) ? vdState.profile : null;   // typing in the search box re-renders the list: no new request
  if (!v) {
    try { v = await api.spendQuotes.vendorProfile(id); } catch (err) { if (!stale()) uiFail('Chưa mở được hồ sơ nhà cung cấp', err); return; }
    if (stale()) return;
    vdState.profile = v;
  }
  const hist = (title, rows, empty) => `<div class="sp-h">${title}</div>${rows.length ? `<ul class="sp-cc">${rows.join('')}</ul>` : `<p class="muted-sub">${empty}</p>`}`;
  const body = `${uiDl([['Tên đầy đủ', esc(v.name)], ['Tên viết tắt', esc(v.shortName)], ['Tên gọi khác', esc(v.aliases.join(' · '))], ['Mã số thuế', esc(v.taxCode)],
      ['Lĩnh vực', v.tags.map(t => uiTag(t)).join(' ')], ['Địa chỉ', esc(v.address)],
      ['Người liên hệ', esc([v.contactName, v.contactEmail, v.contactPhone].filter(Boolean).join(' · '))], ['Website', esc(v.website)],
      ['Trạng thái', `${spFinTag(...(VD_STATUS[v.status] || ['na', v.statusLabel]))}${v.statusReason ? ` ${esc(v.statusReason)}` : ''}`], ['Ghi chú', esc(v.notes)]])}
    ${hist('Báo giá', v.quotes.map(q => `<li>${spRefLink(q.code)} ${esc(q.title)} · ${q.received === false ? 'đã mời, chưa nhận báo giá' : spMoney(q.total)}${q.won ? ' · ' + uiTag('Được chọn') : ''}${q.evalTotal !== null ? ` · điểm ${esc(qtNum(q.evalTotal, 2))} (${esc(q.evalClass)})` : ''}</li>`), 'Chưa có báo giá.')}
    ${hist('Hợp đồng', v.contracts.map(c => `<li>${spRefLink(c.code)} ${esc(c.title)}</li>`), 'Chưa có hợp đồng.')}
    ${hist('Opex', v.opex.map(o => `<li>${spRefLink(o.code)} ${esc(o.title)} · FY ${esc(o.fiscalYear)} · ${spMoney(o.amountGross)}</li>`), 'Chưa có khoản Opex.')}
    ${hist('Hạng mục Capex', v.capexItems.map(i => `<li>${spRefLink(i.projectCode)} ${esc(i.description)} · ${spMoney(i.amountGross)}</li>`), 'Chưa có hạng mục Capex.')}
    ${hist(`Thiết bị Data Center${v.deviceCount ? ` (${fmtInt(v.deviceCount)})` : ''}`, v.devices.map(x => `<li>${uiDeviceLink(x)}
      ${esc([x.model, x.serial, x.assetTag, x.rackName].filter(Boolean).join(' · '))}</li>`), 'Chưa có thiết bị nào gán nhà cung cấp này.')}
    ${v.deviceCount > v.devices.length ? `<p class="muted-sub">Hiện ${fmtInt(v.devices.length)} / ${fmtInt(v.deviceCount)} thiết bị.</p>` : ''}`;
  uiSelHash({ vendor: String(id) }, true);      // before the sheet's history entry: both entries share one URL, so closing the sheet does not reload the page
  const host = uiPaneOrDialog('#vdDetail', esc(v.label), v.shortName && v.shortName !== v.label ? v.shortName : '', body,
    spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" id="vdEdit"><i data-lucide="pencil"></i>Sửa hồ sơ</button>' : '', '', 'vendor');
  if (host.id === 'spDialogBody') host.onclick = (e) => {      // the phone sheet sits outside #spendMount
    const ref = e.target.closest('[data-sp-ref]');
    if (!ref) return;
    const link = { kind: 'code', value: ref.dataset.spRef }, id = $('#spDialog').dataset.sheetId, pops = !!id && !!history.state && String(history.state.uiSheet) === id;
    // closing pops the sheet's history entry (one popstate): go to the item after it, else it is pushed first and Back lands on the sheet again
    if (pops) window.addEventListener('popstate', () => spOpenLink(link), { once: true });
    spCloseDialog();
    if (!pops) spOpenLink(link);
  };
  uiListSelect('#vdList', 'vdId', String(id), focus);
  spOnce('#vdEdit', async () => vdEdit(v));
}

/* v = null: a new vendor (status starts active; changing it needs the approver role, so it is set later on the profile). */
function vdEdit(v) {
  let isNew = !v;
  if (isNew) v = { name: '', aliases: [], tags: [], status: 'active' };
  const body = `<form id="vdForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field"><span>Tên viết tắt</span><input name="shortName" maxlength="64" value="${esc(v.shortName || '')}" placeholder="Vd: THRAKONE"></label>
      <label class="field"><span>Tên đầy đủ</span><input required name="name" maxlength="255" value="${esc(v.name)}"></label>
      <label class="field sp-span2"><span>Tên gọi khác (mỗi dòng một tên)</span><textarea name="aliases" rows="2">${esc(v.aliases.join('\n'))}</textarea></label>
      <label class="field"><span>Mã số thuế</span><input name="taxCode" maxlength="32" value="${esc(v.taxCode || '')}"></label>
      <label class="field"><span>Lĩnh vực (cách nhau dấu phẩy)</span><input name="tags" maxlength="500" value="${esc(v.tags.join(', '))}" placeholder="Cabling, Network, Video Conference"></label>
      <label class="field sp-span2"><span>Địa chỉ</span><input name="address" maxlength="500" value="${esc(v.address || '')}"></label>
      <label class="field"><span>Người liên hệ</span><input name="contactName" maxlength="128" value="${esc(v.contactName || '')}"></label>
      <label class="field"><span>Email</span><input name="contactEmail" type="email" maxlength="255" value="${esc(v.contactEmail || '')}"></label>
      <label class="field"><span>Điện thoại</span><input name="contactPhone" maxlength="64" value="${esc(v.contactPhone || '')}"></label>
      <label class="field"><span>Website</span><input name="website" maxlength="255" value="${esc(v.website || '')}"></label>
      ${isNew ? '' : `<label class="field"><span>Trạng thái</span><select name="status">${Object.entries(VD_STATUS).map(([k, [, t]]) => uiOption(k, t, v.status)).join('')}</select></label>
      <label class="field"><span>Lý do (khi tạm ngừng / không hợp tác)</span><input name="statusReason" maxlength="500" value="${esc(v.statusReason || '')}"></label>`}
      <label class="field sp-span2"><span>Ghi chú</span><textarea name="notes" rows="2" maxlength="5000">${esc(v.notes || '')}</textarea></label>
    </div></form>`;
  uiPanelDialog(isNew ? 'Thêm nhà cung cấp' : `Nhà cung cấp — ${esc(v.label)}`, body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="vdSave" data-validate>Lưu</button>`);
  spOnce('#vdSave', async () => {
    const fd = Object.fromEntries(new FormData($('#vdForm')).entries());
    const payload = { ...fd, aliases: fd.aliases.split('\n').map(s => s.trim()).filter(Boolean),
      tags: fd.tags.split(',').map(s => s.trim()).filter(Boolean) };
    if (!payload.name.trim()) return spMsg('Nhập tên đầy đủ của nhà cung cấp.');
    const wasNew = isNew;
    try {
      if (isNew) {
        // the same normalised name reuses the existing vendor: open it behind the form instead of overwriting its profile
        const { id } = await api.spend.createVendor({ body: { name: payload.name, taxCode: payload.taxCode } });
        if ((vdState.list || []).some(x => x.id === id)) {
          spMsg('Nhà cung cấp này đã có trong danh sách: mở hồ sơ của nó để sửa.');
          vdState.sel = String(id); vdRender();
          return;
        }
        v = { ...v, id }; isNew = false;      // created: a failed profile save below is retried by Lưu as an edit
      }
      await api.spendQuotes.updateVendorProfile(v.id, { body: payload });
    } catch (err) { spMsg(err.message); return; }
    spCloseDialog();
    vdState.profile = null;      // read before the save
    if (spState.sub !== 'vendors') return;
    try {
      [vdState.list, vdState.profile] = await Promise.all([api.spendQuotes.listVendorProfiles(), api.spendQuotes.vendorProfile(v.id)]);
    } catch (err) { uiFail('Đã lưu, nhưng chưa tải lại được trang', err, () => renderVendorsPage()); return; }
    if (spState.sub !== 'vendors') return;      // left the page while it reloaded
    vdState.sel = String(v.id); vdState.deep = true;      // show the saved profile (phones: its sheet), from the copy just read
    if (!vdSorted().some(x => x.id === v.id)) vdState.q = '';      // the search would hide it
    vdRender();
    spMsg(wasNew ? 'Đã thêm nhà cung cấp.' : 'Đã lưu.', true);
  });
}

/* =================================================================== So sánh báo giá */
/* The URL is the only source of the open package: `?code=` (+ `&tab=`); Back / a shared link / a reload land on the same screen.
   Workbench helpers (also used by spend_renovation.js): open pushes one history entry, "list" pops it when it is the entry below. */
let qtListIdx = null;     // history index of the list entry the open came from; null = the item was not reached from this page's list
const qtListHash = () => location.hash.split('?')[0];
const qtGoWorkbench = (params) => { location.hash = `${qtListHash()}?${new URLSearchParams(params)}`; };
/* Show a record in its workbench: already the open one → open it again in place (data changed), else navigate to it. */
const qtShow = (code, open) => uiHashParams().get('code') === code ? open(code) : qtGoWorkbench({ code });
window.addEventListener('ico:navigated', (e) => {
  const to = new URLSearchParams(e.detail.hash.split('?')[1] || ''), from = e.detail.from || '';
  const fromList = to.has('code') && !from.includes('code=') && from.split('?')[0] === e.detail.hash.split('?')[0];
  qtListIdx = fromList && history.state && history.state.idx != null ? history.state.idx - 1 : null;
});
function qtBackToList() {
  const i = history.state && history.state.idx;
  if (i != null && qtListIdx != null && i === qtListIdx + 1) history.back(); else location.hash = qtListHash();
}
/* Gone / forbidden item: say so and put the list address in its place (no history entry that reopens it). */
function qtReplaceWithList() { uiReplaceHash(qtListHash()); }
let qtDirty = false;      // typed scores / weights / conclusion of the evaluation form
async function renderQuotesPage() {
  qtBind();
  const p = uiHashParams(), code = p.get('code');
  if (code) { qtState.tab = QT_TABS.includes(p.get('tab')) ? p.get('tab') : 'quotes'; await qtOpen(code); return; }
  qtState.current = null;
  try { qtState.list = await api.spendQuotes.listRequests(); qtState.error = null; }
  catch (err) { qtState.list = []; qtState.error = err.message; }
  qtRenderList();
}

/* Gói báo giá as a grouped list (pages/danh-sach.md). The package itself is a workbench (tabs, line comparison, score form;
   D6) too wide for a side pane: it takes the full width on its own address. */
function qtRenderList() {
  qtDirty = false;
  const list = qtState.list || [];
  const row = (r) => `<li class="sp-li" role="option" id="qt-opt-${esc(r.code)}" data-qt-code="${esc(r.code)}" aria-selected="false">
      <span class="hm-lv lv-${esc((QT_STATUS[r.status] || ['na'])[0])}" aria-hidden="true"></span>
      <span class="sp-li-t">${esc(r.title)}</span>
      <span class="sp-li-r"><b class="num">${qtCounts(qtReceived(r), r.quotations)}</b>${r.selectedTotal ? spMoney(r.selectedTotal) : esc(spTime(r.updatedAt))}</span>
      <span class="sp-li-m">${esc(r.code)} · ${esc(r.workstreamLabel)} · đã kiểm tra ${esc(r.verified)}${r.selectedVendor ? ` · chọn ${esc(r.selectedVendor)}` : ''}</span>
      <span class="sr-only">${esc((QT_STATUS[r.status] || ['', r.statusLabel])[1])}</span></li>`;
  const groups = ['comparing', 'draft', 'selected', 'closed'].map(k => {
    const g = list.filter(r => r.status === k);
    return g.length ? `<li class="hm-group" role="presentation"><span>${esc(QT_STATUS[k][1])}</span><span>${g.length}</span></li>${g.map(row).join('')}` : '';
  }).join('');
  $('#spendMount').innerHTML = `
    ${qtState.error ? '' : qtVerdict(list)}
    <section class="panel qt-list-panel">
      <div class="panel-toolbar sp-list-act">${uiInfo('Mỗi gói nhận báo giá của nhiều NCC (mặc định 3). Hệ thống đọc file, kiểm tra công thức tiền, so sánh từng hạng mục và lập phiếu đánh giá NCC.', 'So sánh báo giá')}<button class="btn btn-ghost btn-sm" type="button" data-qt-prices><i data-lucide="search"></i>Tra cứu đơn giá</button>${spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-qt-new><i data-lucide="plus"></i>Tạo gói báo giá</button>' : ''}</div>
      <h2 class="sr-only">Danh sách gói báo giá</h2>
      ${qtState.error ? `${uiError(qtState.error)}` : ''}
      ${groups ? `<ul class="hm-rows" id="qtList" role="listbox" tabindex="0" aria-label="Gói báo giá, nhóm theo trạng thái">${groups}</ul>` : qtState.error ? '' : uiEmpty(spCan('editor') ? 'Chưa có gói báo giá. Bấm “Tạo gói báo giá”.' : 'Chưa có gói báo giá.')}
      <p class="hm-hint"><span>${list.length} gói</span>${list.length ? '<span><kbd>J</kbd> <kbd>K</kbd> chuyển · <kbd>Enter</kbd> mở</span>' : ''}</p>
    </section>`;
  refreshIcons();
}

/* The package waiting longest for a vendor choice leads. */
function qtVerdict(list) {
  const wait = list.filter(r => r.status === 'comparing'), short = list.filter(r => ['draft', 'comparing'].includes(r.status) && r.verified < r.minQuotes);
  const meta = `${list.length} gói báo giá`, label = 'Kết luận báo giá';
  const named = (r) => `${spRecLink('procure/quotes', r.code)} ${esc(r.title)}`;
  if (short.length) return spLinkVerdict('warn', meta, `Bổ sung báo giá đã kiểm tra cho ${esc(short.length)} gói, đầu tiên ${named(short[0])} (đã nhận ${esc(qtReceived(short[0]))}, đã kiểm tra ${esc(short[0].verified)}, cần ${esc(short[0].minQuotes)}).`, wait.length ? [`${wait.length} gói đang so sánh, chờ chọn NCC.`] : [], label, '', 'Thiếu báo giá');
  if (wait.length) return spLinkVerdict('warn', meta, `Chọn NCC cho ${esc(wait.length)} gói, đầu tiên ${named(wait[0])}.`, [], label, '', 'Chờ chọn NCC');
  return uiVerdict(list.length ? 'ok' : 'info', meta, list.length ? 'Không có gói nào chờ báo giá hay chờ chọn NCC.' : 'Chưa có gói báo giá.', [], label);
}
/* Quotations with a file or typed lines; an empty placeholder is not "received" (`quotations` on an older pod). */
const qtReceived = (r) => r.received ?? r.quotations;
const qtGot = (d) => d.quotations.filter(q => q.file || q.itemCount).length;      // same rule, from the package itself
/* The two counts always together: suppliers asked, quotations in hand. */
const qtCounts = (got, asked) => `Nhận ${uiNumber(got)} / mời ${uiNumber(asked)} NCC`;

function qtBind() {
  if (qtState.bound) return;
  qtState.bound = true;
  const mount = $('#spendMount');
  uiRegisterUnsaved(() => qtDirty && !!$('#qtCrit'), () => { qtDirty = false; });
  mount.addEventListener('input', (e) => {
    if (spState.sub !== 'quotes' || !e.target.matches('#qtCrit .qt-score, #qtCrit .qt-w, #qtEval [name="conclusion"]')) return;
    if (e.isTrusted) qtDirty = true;
    if (e.target.matches('.qt-score, .qt-w')) uiFieldCheck(e.target);      // out of 1–10 is said while typing, not at save
    e.target.classList.remove('qt-sugg'); e.target.removeAttribute('title');
    qtEvalLive();
  });
  mount.addEventListener('click', async (e) => {
    if (spState.sub !== 'quotes') return;
    if (spHandleRef(e)) return;
    const row = e.target.closest('[data-qt-code]');
    if (row) return qtGoWorkbench({ code: row.dataset.qtCode });
    if (e.target.closest('[data-qt-new]')) return qtOpenForm();
    if (e.target.closest('[data-qt-prices]')) return qtOpenPrices();
    if (e.target.closest('[data-qt-back]')) return qtBackToList();
    const tab = e.target.closest('[data-qt-tab]');
    if (tab) {
      if (tab.dataset.qtTab === qtState.tab || !await uiMayLeave()) return;
      uiClearUnsaved();
      qtState.tab = tab.dataset.qtTab;
      uiSetHashParams({ tab: qtState.tab === 'quotes' ? '' : qtState.tab });
      return qtRenderDetail();
    }
    const act = e.target.closest('[data-qt-act]');
    if (act) return qtAction(act.dataset.qtAct, act.dataset.qid, act);
  });
  mount.addEventListener('keydown', (e) => {
    if (spState.sub !== 'quotes' || !e.target.closest('#qtList')) return;
    const k = e.key.toLowerCase();
    if (k === 'enter' || k === ' ') {
      const sel = $('#qtList [aria-selected="true"]') || $('#qtList [role="option"]');
      if (sel) { e.preventDefault(); qtGoWorkbench({ code: sel.dataset.qtCode }); }
      return;
    }
    uiListKeys(e, 'qtCode', ($('#qtList [aria-selected="true"]') || {}).dataset?.qtCode, (code) => uiListSelect('#qtList', 'qtCode', code, true));
  });
}

/* Prefill of "Nhân bản": the request only; budget links, vendors, quotations, scores and result stay behind. */
function qtCloneOf(r) {
  return { title: uiCloneName(r.title, 255), workstream: r.workstream, description: r.description || '', estimateAmount: r.estimateAmount, minQuotes: r.minQuotes };
}

async function qtOpenForm(r, prefill, from) {
  const [lists, renov] = await Promise.all([spCodeLists(), api.spendRenovations.listProjects().catch(() => [])]);   // suggestions only
  const p = r || prefill || { workstream: 'cabling', minQuotes: 3 };
  const body = `<form id="qtForm" class="sp-form" novalidate>
    ${from ? `<p class="insight-box">Đã chép tên gói, khối, mô tả, dự toán và số báo giá tối thiểu của <b>${esc(from.code)}</b>. Không chép ngân sách gắn kèm, nhà cung cấp, báo giá, điểm đánh giá và kết luận.</p>` : ''}
    <div class="src-grid">
      <label class="field sp-span2"><span>Tên gói</span><input required name="title" maxlength="255" value="${esc(p.title || '')}" placeholder="Vd: Thi công hạ tầng cáp FL9"></label>
      <label class="field"><span>Khối</span><select name="workstream">${Object.entries(QT_WS).map(([k, t]) => uiOption(k, t, p.workstream)).join('')}</select></label>
      <label class="field"><span>Số báo giá tối thiểu</span><input name="minQuotes" type="number" min="1" max="10" value="${esc(p.minQuotes || 3)}"></label>
      <label class="field"><span>Dự toán trước VAT (đ)</span><input name="estimateAmount" inputmode="numeric" value="${esc(qtRaw(p.estimateAmount))}"></label>
      ${spCodePicker({ id: 'qtLink', name: 'linkCode', label: 'Dự án Capex / khoản Opex', value: (p.capex && p.capex.code) || p.opexCode || '',
        options: [...lists.capex, ...lists.opex] })}
      <label class="field"><span>Dự án cải tạo văn phòng</span><select name="renovationCode">${uiOption('', '— không —', (p.renovation && p.renovation.code) || '')}${renov.filter(x => !x.isHistorical).map(x => uiOption(x.code, `${x.floor ? `${x.floor} (${x.year})` : x.year} — ${x.name}`, (p.renovation && p.renovation.code) || '')).join('')}</select></label>
      <label class="field sp-span2"><span>Mô tả / phạm vi</span><textarea name="description" rows="3" maxlength="5000">${esc(p.description || '')}</textarea></label>
    </div></form>
    ${r ? '' : '<p class="muted-sub">Phiếu đánh giá được tạo sẵn: khung tiêu chuẩn 70\u00a0% (6 tiêu chí) và khung mở rộng 30\u00a0% theo khối — sửa được ở tab Đánh giá.</p>'}`;
  uiPanelDialog(r ? `Sửa gói ${esc(r.code)}` : from ? `Nhân bản từ ${esc(from.code)}` : 'Tạo gói báo giá', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="qtSave" data-validate>${r ? 'Lưu' : 'Tạo'}</button>`);
  spCodeInit($('#qtForm'));
  if (from) uiSelectName($('#qtForm [name="title"]'));
  spOnce('#qtSave', async () => {
    const fd = Object.fromEntries(new FormData($('#qtForm')).entries());
    const kind = spCodeKind(fd.linkCode);
    if (fd.linkCode && !kind) { uiFieldError($('#qtForm'), { field: 'linkCode', message: 'Chọn mã Capex (CPX-…) hoặc Opex (OPX-…).' }); return; }      // sent empty, it would drop the saved link
    Object.assign(fd, { capexCode: kind === 'capex' ? fd.linkCode : '', opexCode: kind === 'opex' ? fd.linkCode : '' });
    delete fd.linkCode;
    try {
      const d = await (r ? api.spendQuotes.updateRequest(r.code, { body: fd }) : api.spendQuotes.createRequest({ body: fd }));
      uiMarkClean();      // saved: the move to the package must not ask about the form's edits
      $('#spDialog').close();
      await qtShow(d.code, qtOpen);
    } catch (err) { spMsg(err.message); }
  });
}

async function qtOpen(code) {
  const stale = spOpenToken();
  try {
    const [d, c] = await Promise.all([api.spendQuotes.getRequest(code), api.spendQuotes.getComparison(code)]);
    if (stale()) return;
    qtState.current = d; qtState.comparison = c;
  } catch (err) { if (stale()) return; qtState.current = null; return spPageFailed(err, '#/procure/quotes', 'Danh sách gói báo giá'); }
  qtRenderDetail();
}

function qtLocked() { const d = qtState.current; return !d || d.status === 'selected' || d.status === 'closed'; }

/* The one next step of a package, from its state only (never from the open tab): a jump to the tab that does it, or the step itself. */
function qtPrimary(d) {
  const verified = d.quotations.filter(q => q.state === 'verified').length, withFile = qtGot(d);
  const [tab, label] = d.status === 'selected' ? ['decide', 'Bước tiếp: tờ trình, Capex, hợp đồng'] : qtLocked() ? ['', '']
    : withFile < d.minQuotes ? ['quotes', `Bước tiếp: tải file báo giá (nhận ${withFile}, cần ít nhất ${d.minQuotes})`]
    : verified < Math.min(d.minQuotes, d.quotations.length) ? ['quotes', 'Bước tiếp: kiểm tra báo giá'] : ['decide', 'Bước tiếp: chọn nhà cung cấp'];
  if (!tab || !spCan('editor')) return '';
  if (tab !== qtState.tab) return `<button class="btn btn-primary btn-sm" type="button" data-qt-tab="${tab}">${label}</button>`;
  return tab === 'quotes' ? `<button class="btn btn-primary btn-sm" type="button" data-qt-act="step">${label}</button>` : '';      // the other tabs have their own button
}

function qtRenderDetail() {
  qtDirty = false;
  const d = qtState.current;
  const tabs = [['quotes', `Báo giá (nhận ${qtGot(d)} / mời ${d.quotations.length})`], ['compare', 'So sánh'], ['eval', 'Đánh giá NCC'], ['decide', 'Kết luận']];
  const body = { quotes: qtTabQuotes, compare: qtTabCompare, eval: qtTabEval, decide: qtTabDecide }[qtState.tab] || qtTabQuotes;
  const help = { quotes: 'Tải file báo giá của từng NCC (hoặc nhập tay), rồi mở từng báo giá và bấm “Xác nhận đã kiểm tra”.',
    compare: 'So đơn giá từng hạng mục giữa các NCC. Dòng chưa khớp đúng hàng thì ghép tay; ô rẻ nhất được đánh dấu.',
    eval: 'Chấm điểm NCC theo tiêu chí. Riêng điểm giá được gợi ý từ tổng báo giá; điểm khác do bạn nhập rồi lưu.',
    decide: 'Ghi NCC được chọn và lý do, rồi xuất phiếu đánh giá hoặc lập tờ trình.' }[qtState.tab];
  $('#spendMount').innerHTML = `
    <section class="panel">
      ${spPageHead({
        back: '<button class="btn btn-ghost btn-sm" type="button" data-qt-back><i data-lucide="arrow-left"></i>Danh sách gói</button>',
        title: `${esc(d.code)} — ${esc(d.title)}`,
        sub: `${esc(d.workstreamLabel)} · dự toán ${spMoney(d.estimateAmount)}${d.capex ? ` · Capex ${esc(d.capex.code)}` : ''}${d.opexCode ? ` · Opex <button class="btn btn-ghost btn-sm sp-link" type="button" data-sp-ref="${esc(d.opexCode)}">${esc(d.opexCode)}</button>` : ''}${d.renovation ? ` · cải tạo ${esc(d.renovation.floor)} (${esc(d.renovation.code)})` : ''} · ${uiTag((QT_STATUS[d.status] || ['', d.statusLabel])[1])}`,
        primary: qtPrimary(d),
        more: [spCan('editor') && !qtLocked() && { attr: 'data-qt-act="edit"', label: 'Sửa gói' }, spCan('editor') && { attr: 'data-qt-act="clone"', label: 'Nhân bản' },
          spCan('admin') && !qtLocked() && { attr: 'data-qt-act="delete"', label: 'Xoá', danger: true }] })}
      ${spCapexAssetsLine(d.capexAssets)}
      ${d.warnings.map(w => `<p class="criteria-status">${esc(w)}</p>`).join('')}
      <div class="sim-tabbar" role="tablist">${tabs.map(([k, t]) => `<button class="sim-tab${qtState.tab === k ? ' active' : ''}" type="button" role="tab" aria-selected="${qtState.tab === k}" data-qt-tab="${k}">${esc(t)}</button>`).join('')}</div>${uiInfo(help, 'Bước này làm gì')}
      <div id="qtTabBody">${body(d)}</div>
    </section>`;
  refreshIcons();
  if (qtState.tab === 'eval' && $('#qtCrit')) qtEvalLive();     // totals include the pre-filled suggestions
}

function qtTabQuotes(d) {
  const canEdit = spCan('editor') && !qtLocked();
  const cards = d.quotations.map(q => {
    const crit = q.findings.filter(f => f.severity === 'crit').length;
    const pdf = q.file && /\.pdf$/i.test(q.file.name);
    return `<div class="qt-card">
      <div class="qt-card-head"><b>${esc(q.vendorLabel)}</b>${q.vendorHasShortName ? '' : ' <span class="muted-sub sr-inline">chưa có tên viết tắt</span>'}
        ${uiTag(!q.file && !q.itemCount ? 'Đã mời, chưa nhận' : !q.file && q.state === 'pending' ? 'Chưa có file' : QT_STATE[q.state] || q.stateLabel)}</div>
      <dl class="sp-dl">
        <div class="sp-dl-item"><dt>Trước VAT (cộng dòng)</dt><dd>${spMoney(q.subtotalVnd)}</dd></div>
        <div class="sp-dl-item"><dt>Tổng NCC ghi</dt><dd>${spMoney(q.totalVnd)}${qtVatLabel(q) ? ` <span class="muted-sub sr-inline">${esc(qtVatLabel(q))}</span>` : ''}</dd></div>
        <div class="sp-dl-item"><dt>Dòng hàng</dt><dd>${esc(q.itemCount)}${q.method ? ` <span class="muted-sub sr-inline">${esc(QT_METHOD[q.method] || q.method)}</span>` : ''}</dd></div>
        <div class="sp-dl-item"><dt>File</dt><dd>${q.file ? `<a href="${esc(api.spend.downloadFile.url(q.file.id))}" download>${esc(q.file.name)}</a>` : '—'}</dd></div>
      </dl>
      ${q.message ? `<p class="muted-sub">${esc(q.message)}</p>` : ''}
      ${q.findings.length ? qtFindingsHtml(q.findings)
        : (q.itemCount ? '<p class="qt-ok">Không phát hiện sai lệch công thức.</p>' : '')}
      <div class="sp-inline">
        ${canEdit && !q.file && !q.itemCount ? `<button class="btn btn-secondary btn-sm" type="button" data-qt-act="attach" data-qid="${esc(q.id)}"><i data-lucide="upload"></i>Tải file</button>` : ''}
        <button class="btn btn-ghost btn-sm" type="button" data-qt-act="lines" data-qid="${esc(q.id)}"><i data-lucide="table"></i>${canEdit ? 'Xem / sửa báo giá' : 'Xem báo giá'}</button>
        ${canEdit && q.file && (!pdf || q.method === 'pdf') ? `<button class="btn btn-ghost btn-sm" type="button" data-qt-act="extract" data-qid="${esc(q.id)}"><i data-lucide="refresh-cw"></i>Đọc lại file</button>` : ''}
        ${canEdit && pdf && q.method !== 'pdf' ? `<button class="btn btn-ghost btn-sm" type="button" data-qt-act="extract" data-qid="${esc(q.id)}"${d.aiEnabled ? '' : ' disabled title="AI chưa bật (Cài đặt → AI)"'}><i data-lucide="sparkles"></i>Đọc PDF bằng AI</button>` : ''}
        ${canEdit && q.state === 'extracted' ? `<button class="btn btn-primary btn-sm" type="button" data-qt-act="verify" data-qid="${esc(q.id)}"><i data-lucide="check"></i>Xác nhận đã kiểm tra${crit ? ' (giữ lỗi của NCC)' : ''}</button>` : ''}
        ${canEdit ? `<button class="btn btn-ghost btn-sm" type="button" data-qt-act="remove" data-qid="${esc(q.id)}"><i data-lucide="trash-2"></i>Xoá</button>` : ''}
      </div></div>`;
  }).join('');
  const vendors = (spState.meta && spState.meta.vendors || []).filter(v => v.active);
  const upload = canEdit ? `<div class="ct-upload"><div class="sp-h">Thêm báo giá</div>
      ${uiDropzone('qtFile', 'Chọn file báo giá', 'Excel, Word hoặc PDF', '.xlsx,.docx,.pdf')}
      <div class="sp-inline qt-up"><label class="field"><span>Nhà cung cấp</span><input type="text" id="qtVendor" list="qtVendorList" maxlength="255" required placeholder="Tên, viết tắt hoặc tên khác"></label>
        <button class="btn btn-secondary btn-sm" type="button" data-qt-act="upload"><i data-lucide="upload"></i>Tải lên</button>
        <button class="btn btn-ghost btn-sm" type="button" data-qt-act="manual" title="Thêm báo giá không có file, rồi nhập từng dòng"><i data-lucide="pencil"></i>Nhập tay</button></div>
      <p class="muted-sub">Excel / Word và PDF xuất từ Excel / Word được đọc ngay. PDF scan: bấm “Đọc PDF bằng AI” (chỉ khi quản trị đã bật AI) hoặc nhập dòng bằng tay. Mọi số đọc được phải được người kiểm tra trước khi chọn NCC.</p>
      <datalist id="qtVendorList">${vendors.map(v => `<option value="${esc(v.shortName || v.name)}">${esc(v.name)}</option>`).join('')}</datalist></div>` : '';
  return `${cards ? `<p class="muted-sub">Đọc báo giá: đối chiếu số trên từng thẻ với file gốc, sửa dòng lệch, rồi bấm “Xác nhận đã kiểm tra”. Chỉ báo giá đã xác nhận mới chọn được NCC.</p><div class="qt-cards">${cards}</div>` : '<p class="empty-note">Chưa có báo giá.</p>'}${upload}<p class="src-result" id="qtMsg" role="status"></p>`;
}

function qtTabCompare(d) {
  const c = qtState.comparison;
  if (!c || !c.columns.length || !c.rows.length) return uiEmpty('Chưa có giá để so sánh.',
    spCan('editor') && !qtLocked() ? '<button class="btn btn-secondary btn-sm" type="button" data-qt-tab="quotes"><i data-lucide="upload"></i>Tải báo giá lên</button>' : '');
  const cols = c.columns;
  const head = cols.map(x => `<th class="num" colspan="2">${esc(x.label)}<span class="muted-sub">${uiTag(QT_STATE[x.state] || x.state)}</span></th>`).join('');
  const sub = cols.map(() => '<th class="num">Đơn giá</th><th class="num">Thành tiền</th>').join('');
  const rows = c.rows.map((r, i) => `<tr><td>${i + 1}</td><td class="wrap">${esc(r.description)}${r.spreadPct ? `<span class="muted-sub">chênh ${esc(qtNum(r.spreadPct, 1))}\u00a0%</span>` : ''}</td><td>${esc(r.unit || '')}</td>
      ${cols.map(x => { const cell = r.cells[String(x.quotationId)]; const lo = r.minQuotation === String(x.quotationId) && cols.length > 1 && r.spreadPct;
        return cell ? `<td class="num">${qtNum(cell.unitPriceVnd)}<span class="muted-sub">SL ${esc(qtNum(cell.qty, 3))}</span></td><td class="num${lo ? ' qt-min' : ''}">${qtNum(cell.amountVnd)}</td>` : '<td class="num">—</td><td class="num qt-missing">không có</td>'; }).join('')}</tr>`).join('');
  const foot = (label, key, fmt) => `<tr class="qt-foot"><td></td><td><b>${label}</b></td><td></td>${cols.map(x => `<td></td><td class="num"><b>${fmt(x[key], x)}</b></td>`).join('')}</tr>`;
  return `${qtAiBlock(d)}<div class="sp-inline qt-bar"><span class="muted-sub">${esc(c.commonRows)}/${esc(c.rows.length)} hạng mục có ở mọi báo giá. Ô xanh: thấp nhất trong hàng.</span>
      <span class="src-spacer"></span><button class="btn btn-secondary btn-sm" type="button" data-qt-act="xlsx-compare"><i data-lucide="file-spreadsheet"></i>Xuất Excel so sánh</button></div>
    <div class="table-scroll"><table class="data-table qt-matrix">
      <thead><tr><th rowspan="2">#</th><th rowspan="2">Hạng mục</th><th rowspan="2">ĐVT</th>${head}</tr><tr>${sub}</tr></thead>
      <tbody>${rows}</tbody>
      <tfoot>${foot('Trước VAT', 'subtotalVnd', v => qtNum(v))}
        ${foot('Hạng mục chung', 'commonTotalVnd', v => qtNum(v))}
        ${foot('Tổng NCC ghi', 'totalVnd', v => qtNum(v))}
        ${foot('Xếp hạng', 'rank', (v, x) => v ? `#${v}${x.diffPct ? ` (+${qtNum(x.diffPct, 1)}\u00a0%)` : ''}` : '—')}
        ${foot('Lỗi công thức', 'critFindings', v => v ? `${v} lỗi` : '0')}</tfoot>
    </table></div>
    <div class="sp-h">Điều kiện thương mại</div>
    <div class="table-scroll"><table class="data-table"><thead><tr><th></th>${cols.map(x => `<th>${esc(x.label)}</th>`).join('')}</tr></thead><tbody>
      ${[['Hiệu lực', 'validUntil', spDate], ['Giao hàng', 'deliveryTerms'], ['Bảo hành', 'warrantyTerms'], ['Thanh toán', 'paymentTerms']].map(([l, k, f]) =>
        `<tr><td><b>${l}</b></td>${cols.map(x => `<td class="wrap">${esc(f ? f(x[k]) : (x[k] || '—'))}</td>`).join('')}</tr>`).join('')}
    </tbody></table></div>`;
}

function qtTabEval(d) {
  const ev = d.evaluation, cols = ev.columns, ro = !(spCan('editor') && !qtLocked()) ? ' disabled' : '';
  if (!cols.length) return '<p class="empty-note">Thêm báo giá trước khi đánh giá NCC.</p>';
  const sgAll = ev.suggestion || {}, sg = sgAll.scores || {};
  // only the price criterion is pre-filled (it comes from the quoted totals); every other score stays blank until a person gives it
  const isPrice = (c) => (sgAll.priceCriteria || []).includes(c.id);
  const anySug = !ro && ev.criteria.some(c => isPrice(c) && cols.some(x => (c.scores[String(x.quotationId)] ?? null) === null && sg[String(c.id)] && sg[String(c.id)][String(x.quotationId)] !== undefined));
  const conclusion = ev.conclusion || '';
  const pickLabel = (cols.find(x => x.quotationId === sgAll.pick) || {}).label;
  const crit = (sec) => ev.criteria.filter(c => c.section === sec).map(c => `<tr data-crit data-sec="${sec}">
      <td data-label="Tiêu chí"><input type="text" class="qt-crit-name" aria-label="Tiêu chí" value="${esc(c.name)}" maxlength="255"${ro}></td>
      <td class="num in" data-label="Tỷ trọng (%)"><input type="number" class="qt-w" aria-label="Tỷ trọng (%) — ${esc(c.name)}" min="1" max="70" step="0.5" value="${esc(Math.round(c.weight * 1000) / 10)}"${ro}></td>
      ${cols.map(x => { const q = String(x.quotationId), saved = c.scores[q], sug = sg[String(c.id)] && sg[String(c.id)][q];
        const useSug = isPrice(c) && (saved === null || saved === undefined) && sug !== undefined && !ro;
        return `<td class="num in" data-label="${esc(x.label)}"><input type="number" class="qt-score${useSug ? ' qt-sugg' : ''}" aria-label="${esc(x.label)} — ${esc(c.name)}" min="1" max="10" step="0.05" data-q="${esc(q)}" data-cid="${esc(c.id)}" value="${esc(qtRaw(useSug ? sug : saved))}"${useSug ? ' title="Điểm gợi ý — sửa được, lưu khi bấm Lưu đánh giá"' : ''}${ro}></td>`; }).join('')}
      ${ro ? '' : '<td class="act"><button class="btn btn-ghost btn-sm icon-btn" type="button" data-qt-act="crit-del" aria-label="Bỏ tiêu chí"><i data-lucide="x"></i></button></td>'}</tr>`).join('');
  const sec = (s, label) => `<tr class="qt-sec"><td colspan="${2 + cols.length + (ro ? 0 : 1)}"><b>${label}</b>${ro || s === 'A' ? '' : ' <button class="btn btn-ghost btn-sm" type="button" data-qt-act="crit-add">+ tiêu chí</button>'}</td></tr>`;
  const hint = Object.keys(ev.priceScoreHint).length ? `Gợi ý điểm Giá thành (rẻ nhất 10, mỗi 5\u00a0% cao hơn trừ 1): ${cols.map(x => `${esc(x.label)} ${esc(qtNum(ev.priceScoreHint[String(x.quotationId)], 1))}`).join(' · ')}` : '';
  return `<form id="qtEval" class="sp-form" novalidate><div class="src-grid">
      <label class="field"><span>Bộ phận đánh giá</span><input name="department" maxlength="64" value="${esc(ev.department || '')}"${ro}></label>
      <label class="field"><span>Ngày đánh giá</span><input name="date" data-date value="${esc(ev.date || '')}"${ro}></label>
      <label class="field sp-span2"><span>Loại hình sản phẩm, dịch vụ</span><input name="service" maxlength="255" value="${esc(ev.service || '')}"${ro}></label>
      <label class="field sp-span2"><span>Kết luận ghi trên phiếu</span><input name="conclusion" maxlength="255" value="${esc(conclusion)}" placeholder="Đề xuất chọn …"${ro}></label>
      <label class="field"><span>Người thực hiện đánh giá</span><input name="evaluator" maxlength="128" value="${esc(ev.evaluator || '')}"${ro}></label>
      <label class="field"><span>Trưởng Bộ phận phê duyệt</span><input name="approver" maxlength="128" value="${esc(ev.approver || '')}"${ro}></label>
    </div></form>
    <div class="table-scroll" id="qtGrid"><table class="data-table table-stack qt-eval tbl-inputs" style="--tbl-first:280px;--tbl-col:112px;--tbl-n:${cols.length + 1};--tbl-act:${ro ? 0 : 48}px">
      <colgroup><col><col class="c-num">${cols.map(() => '<col class="c-num">').join('')}${ro ? '' : '<col class="c-act">'}</colgroup>
      <thead><tr><th>Tiêu chí đánh giá</th><th class="num">Tỷ trọng (%)</th>${cols.map(x => `<th class="num" title="${esc(x.label)}">${esc(x.label)}</th>`).join('')}${ro ? '' : '<th></th>'}</tr></thead>
      <tbody id="qtCrit">${sec('A', 'A. Khung đánh giá tiêu chuẩn — 70\u00a0%')}${crit('A')}${sec('B', 'B. Khung đánh giá mở rộng — 30\u00a0% (2–4 tiêu chí)')}${crit('B')}</tbody>
      <tfoot><tr class="qt-foot"><td><b>Tổng điểm</b></td><td></td>${cols.map(x => `<td class="num" data-label="${esc(x.label)}"><b data-qt-total="${esc(x.quotationId)}">${esc(qtNum(ev.totals[String(x.quotationId)], 2))}</b></td>`).join('')}${ro ? '' : '<td></td>'}</tr>
        <tr class="qt-foot"><td><b>Loại đánh giá</b></td><td></td>${cols.map(x => `<td class="num" data-label="${esc(x.label)}"><b data-qt-class="${esc(x.quotationId)}">${esc(ev.classes[String(x.quotationId)] || '—')}</b></td>`).join('')}${ro ? '' : '<td></td>'}</tr></tfoot>
    </table></div>
    ${anySug ? `<p class="note-line qt-sugg-note">${uiTag('Gợi ý')}<span>Ô in nghiêng là điểm <b>Giá thành</b> gợi ý theo giá (rẻ nhất 10, mỗi 5\u00a0% cao hơn trừ 1)${pickLabel ? ` — <b>${esc(pickLabel)}</b> giá tốt nhất` : ''}. Tiêu chí khác tự chấm; sửa rồi bấm <b>Lưu đánh giá</b>.</span></p>` : ''}
    <p class="muted-sub">Thang điểm 1–10. Chấm đủ mọi ô của một NCC mới có tổng điểm và xếp loại (≥ 8 A · ≥ 7 B · ≥ 6 C · dưới 6 Không đạt). ${anySug ? '' : hint}</p>
    <div class="sp-inline"><span class="src-spacer"></span>
      ${ro || !sgAll.pick ? '' : '<button class="btn btn-ghost btn-sm" type="button" data-qt-act="eval-suggest" title="Điền lại điểm Giá thành theo giá và câu kết luận đề xuất NCC giá tốt nhất"><i data-lucide="sparkles"></i>Gợi ý lại theo giá</button>'}
      <button class="btn btn-secondary btn-sm" type="button" data-qt-act="xlsx-eval"><i data-lucide="file-spreadsheet"></i>Xuất phiếu đánh giá (Excel)</button>
      ${ro ? '' : '<button class="btn btn-primary btn-sm" type="button" data-qt-act="eval-save">Lưu đánh giá</button>'}</div>
    <p class="src-result" id="qtMsg" role="status"></p>`;
}

/* Live total / class of the evaluation table, same formula as quotes.weighted_total / classify on the server. */
const qtClassOf = (t) => t === null ? '—' : t >= 8 ? 'A' : t >= 7 ? 'B' : t >= 6 ? 'C' : 'Không đạt';
function qtEvalLive() {
  const rows = $$('#qtCrit [data-crit]');
  $$('[data-qt-total]').forEach(el => {
    const q = el.dataset.qtTotal;
    let sum = 0, ok = rows.length > 0;
    rows.forEach(tr => {
      const w = Number(tr.querySelector('.qt-w').value) / 100, inp = tr.querySelector(`.qt-score[data-q="${q}"]`);
      if (!inp || inp.value === '') { ok = false; return; }
      sum += w * Number(inp.value);
    });
    const t = ok ? Math.round(sum * 100) / 100 : null;
    el.textContent = t === null ? '—' : qtNum(t, 2);
    const c = $(`[data-qt-class="${q}"]`); if (c) c.textContent = qtClassOf(t);
  });
}

/* "Gợi ý lại theo giá": price criterion from the current prices, conclusion = cheapest vendor. Other scores stay. */
function qtEvalApplySuggestion(d) {
  const sg = (d.evaluation.suggestion || {});
  (sg.priceCriteria || []).forEach(cid => {
    $$(`#qtCrit .qt-score[data-cid="${cid}"]`).forEach(inp => {
      const v = sg.scores[String(cid)] && sg.scores[String(cid)][inp.dataset.q];
      if (v !== undefined) { inp.value = v; inp.classList.add('qt-sugg'); }
    });
  });
  const concl = $('#qtEval [name="conclusion"]');
  if (concl && sg.conclusion) { concl.value = sg.conclusion; concl.classList.add('qt-sugg'); }
  qtDirty = true;
  qtEvalLive();
  qtMsg('Đã điền gợi ý theo giá — kiểm tra rồi bấm Lưu đánh giá.', true);
}

function qtTabDecide(d) {
  const sel = d.quotations.find(q => q.id === d.selectedQuotationId);
  const verified = d.quotations.filter(q => q.state === 'verified');
  const ev = d.evaluation;
  if (sel) {
    return `<dl class="sp-dl">
        <div class="sp-dl-item"><dt>NCC được chọn</dt><dd><b>${esc(sel.vendorLabel)}</b> — ${esc(sel.vendorName || '')}</dd></div>
        <div class="sp-dl-item"><dt>Giá trị</dt><dd>${spMoney(sel.subtotalVnd)} trước VAT · ${spMoney(sel.totalVnd)} sau VAT</dd></div>
        <div class="sp-dl-item"><dt>Điểm đánh giá</dt><dd>${esc(qtNum(ev.totals[String(sel.id)], 2))} (${esc(ev.classes[String(sel.id)] || '—')})</dd></div>
        <div class="sp-dl-item"><dt>Người chọn</dt><dd>${esc(d.selectedBy || '')} · ${esc(spTime(d.selectedAt))}</dd></div>
      </dl>${d.selectionReason ? `<p class="sp-desc">${esc(d.selectionReason)}</p>` : ''}
      <div class="sp-h">Bước tiếp theo</div>
      <div class="sp-inline">
        ${d.capex ? `${uiTag(`Capex ${d.capex.code}`)}` : (spCan('editor') ? '<button class="btn btn-ghost btn-sm" type="button" data-qt-act="to-capex"><i data-lucide="package-plus"></i>Tạo dự án Capex</button>' : '')}
        ${d.contracts.length ? d.contracts.map(c => `${uiTag(`HĐ ${c.code}`)}`).join(' ') : (spCan('editor') && d.capex ? '<button class="btn btn-ghost btn-sm" type="button" data-qt-act="to-contract"><i data-lucide="scroll-text"></i>Tạo hợp đồng</button>' : '')}
        ${spCan('editor') ? '<button class="btn btn-ghost btn-sm" type="button" data-qt-act="to-proposal"><i data-lucide="file-text"></i>Soạn tờ trình so sánh NCC (Mẫu B)</button>' : ''}
        <span class="src-spacer"></span>
        ${spCan('approver') ? '<button class="btn btn-ghost btn-sm" type="button" data-qt-act="reopen"><i data-lucide="rotate-ccw"></i>Mở lại để sửa</button>' : ''}
      </div>
      <p class="muted-sub">Tờ trình Mẫu B lấy bảng so sánh, phiếu đánh giá, lý do lựa chọn, tóm tắt khác biệt (nếu có) và so sánh lịch sử cải tạo (nếu gói gắn dự án cải tạo).</p>
      <p class="src-result" id="qtMsg" role="status"></p>`;
  }
  const opts = d.quotations.map(q => `<label class="qt-choice"><input type="radio" name="qtPick" value="${esc(q.id)}"${q.state === 'verified' ? '' : ' disabled'}>
      <b>${esc(q.vendorLabel)}</b> · ${spMoney(q.subtotalVnd)} trước VAT · điểm ${esc(qtNum(ev.totals[String(q.id)], 2))} ${esc(ev.classes[String(q.id)] || '')}
      ${q.state === 'verified' ? '' : '<span class="muted-sub sr-inline">chưa kiểm tra</span>'}</label>`).join('');
  return `<p class="panel-sub">Đã kiểm tra ${esc(verified.length)}/${esc(d.minQuotes)} báo giá. Chỉ chọn được báo giá đã kiểm tra; ít hơn ${esc(d.minQuotes)} báo giá thì phải ghi lý do.</p>
    <div class="qt-choices">${opts || '<p class="empty-note">Chưa có báo giá.</p>'}</div>
    <label class="field sp-span2"><span>Lý do lựa chọn</span><textarea id="qtReason" rows="3" maxlength="5000" placeholder="Vd: giá thấp nhất, điểm đánh giá cao nhất; hoặc lý do chỉ có 1–2 báo giá"></textarea></label>
    ${spCan('approver') ? `<button class="btn btn-primary btn-sm" type="button" data-qt-act="select"${verified.length ? '' : ' disabled aria-describedby="qtPickWhy"'}><i data-lucide="badge-check"></i>Chọn nhà cung cấp</button>` : '<p class="muted-sub">Cần quyền Duyệt để chọn nhà cung cấp.</p>'}
    ${verified.length ? '' : `<p class="muted-sub" id="qtPickWhy">Chưa chọn được vì chưa có báo giá nào đã kiểm tra. <button class="btn btn-ghost btn-sm sp-link" type="button" data-qt-tab="quotes">${d.quotations.length ? 'Mở Báo giá để kiểm tra' : 'Thêm báo giá'}</button></p>`}
    <p class="src-result" id="qtMsg" role="status"></p>`;
}

function qtMsg(text, ok) {
  const el = $('#qtMsg');
  if (!el) { if (text && !ok) uiAlert(text); return; }
  el.classList.add('src-result');
  uiSetStatus(el, text, text ? (ok ? 'ok' : 'error') : '');
}

function qtReadEval() {
  const fd = Object.fromEntries(new FormData($('#qtEval')).entries());
  fd.criteria = $$('#qtCrit [data-crit]').map(tr => {
    const scores = {};
    tr.querySelectorAll('.qt-score').forEach(i => { if (i.value !== '') scores[i.dataset.q] = i.value; });
    return { section: tr.dataset.sec, name: tr.querySelector('.qt-crit-name').value, weight: String(Number(tr.querySelector('.qt-w').value) / 100), scores };
  });
  return fd;
}

/* A typed name that is no vendor's name / short name but sits inside one ("Dell" → "Công ty TNHH Dell…"): that vendor, else null. */
function qtNearVendor(typed) {
  const list = (spState.meta && spState.meta.vendors || []).filter(v => v.active), t = uiFold(typed);
  const names = (v) => [v.name, v.shortName, ...(v.aliases || [])].filter(Boolean).map(uiFold);
  if (t.length < 3 || list.some(v => names(v).includes(t))) return null;
  const hit = list.filter(v => names(v).some(n => n.includes(t)));
  return hit.length === 1 ? hit[0] : null;
}

async function qtAction(act, qid, btn) {
  const d = qtState.current, code = d.code;
  const run = async (fn, okText) => {
    btn.disabled = true;
    try { await fn(); await qtOpen(code); if (okText) qtMsg(okText, true); }
    catch (err) { qtMsg(err.message); } finally { btn.disabled = false; }
  };
  if (act === 'edit') return qtOpenForm(d);
  if (act === 'clone') return qtOpenForm(null, qtCloneOf(d), d);
  if (act === 'delete') {
    if (!await uiConfirm(`Xoá gói ${code} và mọi báo giá, file đính kèm?`, { okLabel: 'Xoá gói' })) return;
    try { await api.spendQuotes.deleteRequest(code); qtState.current = null; qtReplaceWithList(); renderQuotesPage(); uiToast(`Đã xoá gói ${code}`); } catch (err) { uiFail(`Chưa xoá được gói ${code}`, err); }
    return;
  }
  if (act === 'step') {
    const el = $('#qtTabBody [data-qt-act="verify"]') || $('#qtVendor');
    el?.scrollIntoView({ block: 'center' });
    return el?.focus({ preventScroll: true });
  }
  if (act === 'upload' || act === 'manual') {
    const file = act === 'upload' ? $('#qtFile').files[0] : null;
    let vendor = $('#qtVendor').value.trim();
    $('#qtVendor').value = vendor;
    if (!uiFormValid($('.qt-up'))) return;
    if (act === 'upload' && !file) return qtMsg('Chọn file báo giá rồi bấm “Tải lên”. Không có file thì bấm “Nhập tay”.');
    const near = qtNearVendor(vendor);
    if (near) {
      const use = near.shortName || near.name;
      if (!await uiConfirm(`“${vendor}” chưa có trong danh mục. Dùng nhà cung cấp đã có “${near.name}”? Không phải thì bấm Huỷ: ICO thêm báo giá với tên đã gõ.`, { okLabel: `Dùng ${use}`, danger: false })) vendor = use;
    }
    const fd = new FormData(); fd.append('vendorName', vendor); if (file) fd.append('file', file);
    return run(() => api.spendQuotes.addQuotation(code, { body: fd }), file ? 'Đã thêm báo giá.' : 'Đã thêm báo giá trống: bấm “Xem / sửa báo giá” để nhập dòng.');
  }
  if (act === 'attach') {      // the vendor is known: only the file is asked for
    const q = d.quotations.find(x => String(x.id) === String(qid)), box = Object.assign(document.createElement('input'), { type: 'file', accept: '.xlsx,.docx,.pdf' });
    box.onchange = () => {
      const fd = new FormData(); fd.append('vendorId', q.vendorId); fd.append('file', box.files[0]);
      run(() => api.spendQuotes.addQuotation(code, { body: fd }), 'Đã thêm file báo giá.');
    };
    return box.click();
  }
  if (act === 'extract') return run(() => api.spendQuotes.extractQuotation(code, qid), 'Đã đọc lại — kiểm tra từng dòng với file gốc.');
  if (act === 'verify') {
    const q = d.quotations.find(x => String(x.id) === String(qid));
    return run(() => api.spendQuotes.verifyQuotation(code, qid, { body: { rowVersion: q && q.rowVersion } }), 'Đã đánh dấu kiểm tra.');
  }
  if (act === 'remove') {
    if (!await uiConfirm('Xoá báo giá này và file đính kèm?', { okLabel: 'Xoá báo giá' })) return;
    return run(() => api.spendQuotes.deleteQuotation(code, qid));
  }
  if (act === 'lines') return qtOpenLines(qid);
  if (act === 'xlsx-compare') return qtDownload(() => api.spendQuotes.exportComparison.download(code, {}, `so-sanh-bao-gia-${code}.xlsx`), btn);
  if (act === 'xlsx-eval') return qtDownload(() => api.spendQuotes.exportEvaluation.download(code, {}, `evaluation-form-${code}.xlsx`), btn);
  if (act === 'crit-add') {
    const rows = $$('#qtCrit [data-crit][data-sec="B"]');
    if (rows.length >= 4) { qtMsg('Khung mở rộng tối đa 04 tiêu chí.'); return; }
    const tpl = rows[rows.length - 1].cloneNode(true);
    // new criterion: weight 0 and no score, for the person to set
    tpl.querySelectorAll('input').forEach(i => {
      i.value = i.classList.contains('qt-w') ? '0' : '';
      i.classList.remove('qt-sugg');
      delete i.dataset.cid;
    });
    rows[rows.length - 1].after(tpl);
    qtDirty = true;
    return;
  }
  if (act === 'crit-del') { btn.closest('tr').remove(); qtDirty = true; return; }
  if (act === 'eval-suggest') return qtEvalApplySuggestion(d);
  if (act === 'eval-save') return uiFormValid($('#qtGrid')) && run(() => api.spendQuotes.saveEvaluation(code, { body: qtReadEval() }), 'Đã lưu đánh giá.');
  if (act === 'select') {
    const pick = $('input[name="qtPick"]:checked');
    if (!pick) { qtMsg('Chọn một báo giá đã kiểm tra.'); return; }
    return run(() => api.spendQuotes.selectVendor(code, { body: { quotationId: Number(pick.value), reason: $('#qtReason').value } }), 'Đã chọn nhà cung cấp.');
  }
  if (act === 'ai-summary') return run(() => api.spendQuotes.aiSummary(code), 'AI đã tóm tắt khác biệt — đọc và đối chiếu trước khi dùng.');
  if (act === 'to-capex') return qtOpenToCapex(d);
  if (act === 'to-contract') return run(async () => { const r = await api.spendQuotes.createContractFromQuote(code); qtMsg(`Đã tạo hợp đồng ${r.contractCode}.`, true); }, 'Đã tạo hợp đồng.');
  if (act === 'to-proposal') return qtOpenToProposal(d);
  if (act === 'reopen') {
    if (!await uiConfirm('Mở lại gói để sửa? Lựa chọn NCC hiện tại sẽ bị huỷ.', { okLabel: 'Mở lại gói' })) return;
    return run(() => api.spendQuotes.reopenRequest(code));
  }
}

/* ---------- Line editor ---------- */
function qtLineRow(l = {}, ro = '') {
  return `<tr data-line>
    <td><select class="ql-type"${ro}>${Object.entries(QT_LINE).map(([k, t]) => uiOption(k, t, l.lineType || 'item')).join('')}</select></td>
    <td><input class="ql-desc" maxlength="2000" value="${esc(l.description || '')}"${ro}></td>
    <td><input class="ql-model" maxlength="255" value="${esc(l.model || '')}"${ro}></td>
    <td><input class="ql-unit" maxlength="32" value="${esc(l.unit || '')}"${ro}></td>
    <td><input class="ql-qty num" inputmode="decimal" value="${esc(qtRaw(l.qty))}"${ro}></td>
    <td><input class="ql-price num qt-money" inputmode="decimal" value="${esc(qtMoneyIn(l.unitPrice))}"${ro}></td>
    <td><input class="ql-amount num qt-money" inputmode="decimal" value="${esc(qtMoneyIn(l.amount))}"${ro}></td>
    <td class="ql-adv"><input class="ql-vat num" inputmode="decimal" value="${esc(qtRaw(l.vatPct))}" placeholder="theo BG" title="Thuế suất dòng: 8, 10… KCT = 0; để trống = VAT % của báo giá"${ro}></td>
    <td><input class="ql-vatamt num qt-money" inputmode="decimal" value="${esc(qtMoneyIn(l.vatAmount))}"${ro}></td>
    <td class="ql-adv"><input class="ql-sets num" inputmode="decimal" value="${esc(qtRaw(l.sets))}" placeholder="1" title="Dòng là chi tiết cho 1 phòng / bộ của một gói tính N lần: nhập N"${ro}></td>
    ${ro ? '' : '<td><button class="btn btn-ghost btn-sm" type="button" data-ql-del aria-label="Xoá dòng"><i data-lucide="x"></i></button></td>'}</tr>`;
}

/* One reading of the table (backend spend/quote_layout.py): what it adds up to and how many printed totals it lands on. */
function qtLayoutText(c) {
  const fit = !c.printed ? `cộng ${uiNumber(c.subtotal)}` : c.matched === c.printed ? 'khớp NCC'
    : `khớp ${c.matched}/${c.printed} · cộng ${uiNumber(c.subtotal)}`;
  return `${c.label} · ${fit}${c.missing ? ` · ${c.missing} dòng thiếu số` : ''}`;
}

/* Reconciliation bar (dialog footer): the rows as edited against the vendor's printed subtotal. Same rules as the backend:
   a line counts amount (or SL × đơn giá) × số bộ (quotes.line_total); a line missing SL, đơn giá or thành tiền is a MISSING
   finding, so the bar only says "khớp" when no line lacks a number. */
function qtLinesLive() {
  const el = $('#qlLive');
  if (!el) return;
  let sum = 0, missing = 0;
  $$('#qlBody [data-line]').forEach(tr => {
    if (tr.querySelector('.ql-type').value !== 'item') return;
    const v = (c) => qtParseMoney(tr.querySelector(c).value);
    const qty = v('.ql-qty'), price = v('.ql-price'), amount = v('.ql-amount');
    if (qty === null || price === null || amount === null) missing += 1;
    const base = amount ?? (qty !== null && price !== null ? qty * price : null);
    if (base !== null) sum += base * (v('.ql-sets') ?? 1);
  });
  const stated = qtParseMoney($('#qlForm [name="statedSubtotal"]').value);
  const gap = stated === null ? 0 : Math.abs(stated - sum);
  const slack = ($('#qlForm [name="currency"]').value.trim().toUpperCase() || 'VND') === 'VND' ? 1000 : 1;   // = quotes.check() rounding slack
  const [tone, head] = missing ? ['bad', `${uiNumber(missing)} dòng hàng thiếu số lượng, đơn giá hoặc thành tiền`]
    : stated === null ? ['na', 'NCC không ghi Trước VAT — chưa đối chiếu được']
    : gap > slack ? ['crit', `Lệch ${uiNumber(gap)} so với Trước VAT NCC ghi`]
    : ['ok', 'Khớp Trước VAT NCC ghi'];
  el.dataset.tone = tone;
  el.innerHTML = `<b>${esc(head)}</b><span>Cộng dòng hàng ${uiNumber(sum)}${stated === null ? '' : ` · NCC ghi ${uiNumber(stated)}`}</span>`;
}

async function qtOpenLines(qid, q) {
  const code = qtState.current.code;
  if (!q) try { q = await api.spendQuotes.getQuotation(code, qid); } catch (err) { uiFail('Chưa mở được báo giá', err, () => qtOpenLines(qid)); return; }
  const ro = !(spCan('editor') && !qtLocked()) ? ' disabled' : '';
  const bad = new Set(q.findings.filter(f => f.lineId).map(f => f.lineId));
  const adv = (q.lines || []).some(l => l.vatPct !== null || l.sets !== null);    // VAT % / Số bộ columns only when used
  const f = (name, label, val, attrs = '') => `<label class="field"><span>${label}</span><input name="${name}" value="${esc(/qt-money/.test(attrs) ? qtMoneyIn(val) : qtRaw(val))}"${attrs}${ro}></label>`;
  const brief = [q.quoteNo, q.statedSubtotal !== null ? `Trước VAT ${uiNumber(q.statedSubtotal)}` : '', q.statedTotal !== null ? `Tổng ${uiNumber(q.statedTotal)}` : '']
    .filter(Boolean).join(' · ');
  const layout = !q.layout ? '' : ro ? `<p class="qt-recon-layout">Cách hiểu bảng: ${esc(q.layout.label)}</p>`
    : `<div class="qt-recon-layout"><span><label for="qlLayout">Cách hiểu bảng</label>
        ${uiInfo('Đọc lại các dòng đã chép theo kiểu bảng khác (giá trên dòng nhóm, gói × N, bỏ dòng cộng nhóm…), không gọi lại AI. Mỗi cách ghi cộng ra bao nhiêu và khớp mấy số NCC ghi.', 'Cách hiểu bảng')}</span>
        <select id="qlLayout">${q.layout.candidates.map(c =>
        `<option value="${esc(c.layout)}"${c.layout === q.layout.current ? ' selected' : ''}>${esc(qtLayoutText(c))}</option>`).join('')}</select></div>`;
  const body = `<details class="qt-info"${q.statedSubtotal === null ? ' open' : ''}><summary><span>Thông tin báo giá</span>${brief ? `<span class="muted-sub">${esc(brief)}</span>` : ''}</summary>
    <form id="qlForm" class="sp-form" novalidate><div class="src-grid qt-head-grid">
      ${f('quoteNo', 'Số báo giá', q.quoteNo, ' maxlength="64"')}${f('quoteDate', 'Ngày báo giá', q.quoteDate, ' data-date')}
      ${f('validUntil', 'Hiệu lực đến', q.validUntil, ' data-date')}${f('currency', 'Tiền tệ', q.currency, ' maxlength="3"')}
      ${f('fxRate', 'Tỷ giá (nếu ngoại tệ)', q.fxRate, ' inputmode="decimal" class="qt-money"')}${f('vatPct', 'VAT (%)', q.vatPct, ' inputmode="decimal"')}
      ${f('statedSubtotal', 'Trước VAT — NCC ghi', q.statedSubtotal, ' inputmode="decimal" class="qt-money"')}${f('statedDiscount', 'Chiết khấu — NCC ghi', q.statedDiscount, ' inputmode="decimal" class="qt-money"')}
      ${f('statedVat', 'VAT — NCC ghi', q.statedVat, ' inputmode="decimal" class="qt-money"')}${f('statedTotal', 'Tổng — NCC ghi', q.statedTotal, ' inputmode="decimal" class="qt-money"')}
      ${f('deliveryTerms', 'Giao hàng', q.deliveryTerms, ' maxlength="500"')}${f('warrantyTerms', 'Bảo hành', q.warrantyTerms, ' maxlength="500"')}
      ${f('paymentTerms', 'Thanh toán', q.paymentTerms, ' maxlength="500"')}
    </div></form></details>
    ${qtFindingsHtml(q.findings)}
    <div class="table-scroll"><table class="data-table qt-lines${adv ? ' qt-adv' : ''}"><thead><tr><th>Loại</th><th>Mô tả</th><th>Model</th><th>ĐVT</th><th class="num">SL</th><th class="num">Đơn giá</th><th class="num">Thành tiền</th><th class="num ql-adv">VAT %</th><th class="num">Thuế GTGT</th><th class="num ql-adv">Số bộ</th>${ro ? '' : '<th></th>'}</tr></thead>
      <tbody id="qlBody">${(q.lines || []).map(l => qtLineRow(l, ro).replace('<tr data-line>', `<tr data-line${bad.has(l.id) ? ' class="qt-bad"' : ''}>`)).join('')}</tbody></table></div>
    <div class="qt-table-tools">${ro ? '' : '<button class="btn btn-ghost btn-sm" type="button" id="qlAdd"><i data-lucide="plus"></i>Thêm dòng</button>'}
      <label class="infra-check"><input type="checkbox" id="qlAdv"${adv ? ' checked' : ''}> Cột VAT % và Số bộ</label></div>
    <p class="muted-sub">Sửa cho khớp file gốc của NCC — không “sửa hộ” lỗi tính toán của NCC; lỗi đó cần NCC xác nhận lại. Lưu sẽ bỏ dấu “Đã kiểm tra”.</p>`;
  uiPanelDialog(`Báo giá — ${esc(q.vendorLabel)}`, body, `<div class="qt-recon" id="qlLive" role="status"></div>${layout}
    <span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
    ${ro ? '' : '<button class="btn btn-primary btn-sm" type="button" id="qlSave" data-validate>Lưu &amp; kiểm tra lại</button>'}`);
  $('#spDialog').classList.add('qt-wide');
  $('#spDialog').addEventListener('close', () => $('#spDialog').classList.remove('qt-wide'), { once: true });
  $('#spDialogBody').onchange = async (e) => {
    if (e.target.matches('input.qt-money')) qtMoneyFix(e.target);
    if (e.target.id === 'qlAdv') { $('#spDialogBody .qt-lines').classList.toggle('qt-adv', e.target.checked); return; }
    if (e.target.id === 'qlLayout') {
      try {
        const next = await api.spendQuotes.setLayout(code, qid, { body: { layout: e.target.value, rowVersion: q.rowVersion } });
        $('#spDialog').close();
        await qtOpen(code);
        qtOpenLines(qid, next);   // the POST answers with the re-read quotation
      } catch (err) { spMsg(err.message); }
      return;
    }
    qtLinesLive();
  };
  $('#spDialogBody').oninput = qtLinesLive;
  $('#spDialogBody').onclick = (e) => {
    if (e.target.closest('#qlAdd')) { $('#qlBody').insertAdjacentHTML('beforeend', qtLineRow()); refreshIcons(); }
    const del = e.target.closest('[data-ql-del]');
    if (del) { del.closest('tr').remove(); qtLinesLive(); }
  };
  qtLinesLive();
  spOnce('#qlSave', async () => {
    const payload = { ...Object.fromEntries(new FormData($('#qlForm')).entries()), rowVersion: q.rowVersion };
    payload.lines = $$('#qlBody [data-line]').map(tr => ({
      lineType: tr.querySelector('.ql-type').value, description: tr.querySelector('.ql-desc').value, model: tr.querySelector('.ql-model').value,
      unit: tr.querySelector('.ql-unit').value, qty: tr.querySelector('.ql-qty').value, unitPrice: tr.querySelector('.ql-price').value,
      amount: tr.querySelector('.ql-amount').value, vatPct: tr.querySelector('.ql-vat').value.trim(),
      vatAmount: tr.querySelector('.ql-vatamt').value, sets: tr.querySelector('.ql-sets').value.trim() })).filter(l => l.description.trim());
    try {
      await api.spendQuotes.updateQuotation(code, qid, { body: payload });
      $('#spDialog').close();
      await qtOpen(code);
    } catch (err) { spMsg(err.message); }
  });
}


/* ---------- Mẫu báo giá đã học (Giải pháp & báo giá): vendor + table shape → layout, unaided-read rate ---------- */
async function renderQuoteLayoutsPage() {
  const mount = $('#spendMount');
  let d;
  try { d = await api.spendQuotes.listQuoteLayouts(); } catch (err) { mount.innerHTML = `<div class="panel">${uiError(err.message)}</div>`; return; }
  const s = d.stats, canEdit = spCan('editor');
  const rate = s.total ? `${uiNumber(s.auto)} / ${uiNumber(s.total)} (${uiNumber(s.rate * 100)}\u00a0%)` : '—';
  const methods = Object.entries(s.byMethod).map(([m, t]) => `${esc(QT_METHOD[m] || m)} ${uiNumber(t.auto)} / ${uiNumber(t.total)}`).join(' · ');
  const rows = d.items.map(x => `<tr><td><b>${esc(x.vendorLabel)}</b></td><td class="wrap">${esc(x.shape)}</td><td class="wrap">${esc(x.label)}</td>
      <td>${esc(uiDateTime(x.updatedAt, 'date'))}<span class="muted-sub">${esc(x.updatedBy || '')}</span></td>
      ${canEdit ? `<td><button class="btn btn-ghost btn-sm" type="button" data-ql-forget="${esc(x.id)}" aria-label="Quên mẫu của ${esc(x.vendorLabel)}"><i data-lucide="eraser"></i>Quên</button></td>` : ''}</tr>`).join('');
  mount.innerHTML = `
    <section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Mẫu báo giá đã học</div>
        <p class="panel-sub">Mỗi lần báo giá được bấm “Xác nhận đã kiểm tra” và khớp Trước VAT, cách hiểu bảng được ghi nhớ cho NCC + dạng bảng; báo giá sau cùng dạng được đọc theo cách đó trước.</p></div></div>
      ${s.total ? `<dl class="sp-dl"><div class="sp-dl-item"><dt>${uiInfo('Báo giá đã kiểm tra và tự khớp, không phải sửa tay.', 'Tỷ lệ tự khớp')}Tỷ lệ tự khớp</dt><dd>${rate}</dd></div>
        ${methods ? `<div class="sp-dl-item"><dt>Theo cách đọc</dt><dd>${methods}</dd></div>` : ''}</dl>` : ''}
      ${spTableOrEmpty(`<tr><th>Nhà cung cấp</th><th>Dạng bảng</th><th>Cách hiểu đã học</th><th>Cập nhật</th>${canEdit ? '<th></th>' : ''}</tr>`, rows,
        'Chưa học mẫu nào. Mẫu được ghi nhớ khi một báo giá đọc từ file được bấm “Xác nhận đã kiểm tra”.', '<a class="btn btn-secondary btn-sm" href="#/procure/quotes">Mở So sánh báo giá</a>')}
    </section>`;
  refreshIcons();
  mount.onclick = async (e) => {
    const b = e.target.closest('[data-ql-forget]');
    if (!b || !(await uiConfirm('Quên mẫu này? Báo giá sau của NCC sẽ được đọc lại từ đầu.', { okLabel: 'Quên mẫu' }))) return;
    try { await api.spendQuotes.forgetQuoteLayout(b.dataset.qlForget); await renderQuoteLayoutsPage(); uiToast('Đã quên mẫu'); }
    catch (err) { uiFail('Chưa quên được mẫu', err); }
  };
}

/* ---------- V3: AI differences, unit price history, follow-up ---------- */
function qtAiBlock(d) {
  const s = d.aiSummary;
  const can = spCan('editor') && d.quotations.length >= 2;
  const btn = can ? `<button class="btn btn-ghost btn-sm" type="button" data-qt-act="ai-summary"${d.aiEnabled ? '' : ' disabled title="AI chưa bật (Cài đặt → Tờ trình & AI)"'}><i data-lucide="sparkles"></i>${s ? 'Phân tích lại' : 'AI: tóm tắt khác biệt nội dung'}</button>` : '';
  if (!s) return can ? `<div class="qt-ai"><div class="sp-inline"><span class="muted-sub">AI đọc dòng hàng, model, số lượng và điều khoản của từng NCC để chỉ ra khác biệt về nội dung / cấu hình (giá do hệ thống tính).</span><span class="src-spacer"></span>${btn}</div></div>` : '';
  const list = (title, items) => items.length ? `<div class="sp-h">${title}</div><ul class="sp-cc">${items.map(x => `<li>${x}</li>`).join('')}</ul>` : '';
  return `<div class="qt-ai">
    <div class="sp-inline"><b>Khác biệt nội dung (AI)</b><span class="muted-sub sr-inline">${esc(s.by || '')} · ${esc(spTime(s.at))} — cần đối chiếu với báo giá gốc</span><span class="src-spacer"></span>${btn}</div>
    ${s.summary ? `<p class="sp-desc">${esc(s.summary)}</p>` : ''}
    ${list('Khác biệt', s.differences.map(x => `<b>${esc(x.topic)}</b>${x.vendors.length ? ` <span class="muted-sub sr-inline">${esc(x.vendors.join(', '))}</span>` : ''} — ${esc(x.detail)}`))}
    ${list('Rủi ro nếu chọn giá thấp nhất mà chưa làm rõ', s.risks.map(esc))}
    ${list('Câu hỏi gửi NCC', s.questions.map(esc))}
  </div>`;
}

async function qtOpenPrices() {
  uiPanelDialog('Tra cứu đơn giá theo mặt hàng', `
    <p class="panel-sub">Tìm theo model hoặc tên hàng trong các báo giá <b>đã kiểm tra</b>; đơn giá quy đổi VND, trước VAT.</p>
    <div class="sp-inline"><input type="text" id="qpQ" data-nodirty maxlength="80" placeholder="Vd: C9300-48T, Meraki, cáp Cat6A"><button class="btn btn-primary btn-sm" type="button" id="qpGo">Tìm</button></div>
    <div id="qpOut"></div>`, `${uiXlsxButton('id="qpXlsx" disabled')}<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>`);
  $('#spDialog').classList.add('qt-wide');
  let last = null, lastQ = '';      // the result on screen and the text that found it (the box may change after)
  $('#spDialog').addEventListener('close', () => $('#spDialog').classList.remove('qt-wide'), { once: true });
  const go = async () => {
    try {
      const r = await api.spendQuotes.priceHistory({ query: { q: $('#qpQ').value.trim() } });
      const stats = r.byModel.filter(m => m.model !== '—').map(m => `<tr><td><b>${esc(m.model)}</b></td><td>${m.years.map(y => `${esc(y.year)}: ${esc(qtNum(y.min))} – <b>${esc(qtNum(y.median))}</b> – ${esc(qtNum(y.max))} <span class="muted-sub sr-inline">(${esc(y.count)} báo giá)</span>`).join('<br>')}</td></tr>`).join('');
      $('#qpOut').innerHTML = `${stats ? `<div class="sp-h">Theo model và năm (thấp nhất – trung vị – cao nhất)</div><div class="table-scroll"><table class="data-table"><tbody>${stats}</tbody></table></div>` : ''}
        <div class="sp-h">Chi tiết (${esc(r.items.length)}${r.truncated ? '+' : ''} dòng)</div>
        <div class="table-scroll"><table class="data-table"><thead><tr><th>Ngày</th><th>NCC</th><th>Gói</th><th>Hàng</th><th class="num">SL</th><th class="num">Đơn giá (VND)</th></tr></thead><tbody>
        ${r.items.map(i => `<tr><td>${esc(spDate(i.date))}</td><td>${esc(i.vendor)}${i.selected ? ' ' + uiTag('chọn') : ''}</td><td>${esc(i.request)}<span class="muted-sub">${esc(i.requestTitle)}</span></td>
          <td class="wrap">${esc(i.description)}${i.model ? `<span class="muted-sub">${esc(i.model)}</span>` : ''}</td><td class="num">${esc(qtNum(i.qty, 3))} ${esc(i.unit || '')}</td><td class="num">${esc(qtNum(i.unitPriceVnd))}</td></tr>`).join('') || uiEmptyRow(6, 'Không có dòng nào.')}
        </tbody></table></div>`;
      last = r; lastQ = $('#qpQ').value.trim(); $('#qpXlsx').disabled = !r.items.length;
      spMsg('');
    } catch (err) { spMsg(err.message); }
  };
  $('#qpXlsx').onclick = (e) => uiExportList({ btn: e.currentTarget, filename: 'ICO_Tra_cuu_don_gia', title: 'Tra cứu đơn giá',
    cols: [{ key: 'date', label: 'Ngày' }, { key: 'vendor', label: 'NCC' }, { key: 'request', label: 'Gói' }, { key: 'requestTitle', label: 'Tên gói' }, { key: 'description', label: 'Hàng' },
      { key: 'model', label: 'Model' }, { key: 'qty', label: 'SL', fmt: 'num1' }, { key: 'unit', label: 'Đơn vị' }, { key: 'price', label: 'Đơn giá (VND)', fmt: 'int' }],
    rows: last.items.map(i => ({ date: spDate(i.date), vendor: `${i.vendor}${i.selected ? ' (chọn)' : ''}`, request: i.request, requestTitle: i.requestTitle, description: i.description,
      model: i.model || '', qty: Number(i.qty) || 0, unit: i.unit || '', price: Math.round(Number(i.unitPriceVnd)) || 0 })),
    notes: [['Tìm', lastQ], last.truncated && ['Giới hạn', `Chỉ gồm ${last.items.length} dòng đầu (còn nữa).`]] });
  spOnce('#qpGo', go);
  $('#qpQ').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); go(); } });
  $('#qpQ').focus();
}

function qtOpenToCapex(d) {
  const cats = (spState.meta.categories || []).filter(c => c.active);
  const sel = d.quotations.find(q => q.id === d.selectedQuotationId);
  const body = `<form id="qcForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Tên dự án</span><input name="name" maxlength="255" value="${esc(d.title)}"></label>
      <label class="field"><span>Loại chi phí</span><select required name="categoryId">${uiOption('', '— Chọn —', '')}${cats.map(c => uiOption(c.id, c.name, '')).join('')}</select></label>
      <label class="field"><span>Hạng mục</span><select name="mode">${uiOption('total', `1 hạng mục tổng (${sel ? spMoney(sel.subtotalVnd) : ''})`, 'total')}${uiOption('lines', `Mỗi dòng báo giá một hạng mục (${sel ? sel.itemCount : 0} dòng)`, '')}</select></label>
      <label class="field"><span>Bảo hành / license (năm)</span><input name="coverageYears" type="number" min="0" max="10" value="0"></label>
      <label class="field"><span>Bắt đầu bảo hành</span><input name="startDate" data-date></label>
    </div></form><p class="muted-sub">NCC: <b>${esc(sel ? sel.vendorLabel : '')}</b>, VAT theo báo giá. Có số năm bảo hành thì Capex tự sinh Opex gia hạn dự kiến.</p>`;
  uiPanelDialog('Tạo dự án Capex từ báo giá được chọn', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="qcSave" data-validate>Tạo Capex</button>`);
  spOnce('#qcSave', async () => {
    const fd = Object.fromEntries(new FormData($('#qcForm')).entries());
    if (!fd.categoryId) { spMsg('Chọn loại chi phí.'); return; }
    if (!fd.startDate) delete fd.startDate;
    try { const r = await api.spendQuotes.createCapexFromQuote(d.code, { body: fd }); $('#spDialog').close(); await qtOpen(d.code); qtMsg(`Đã tạo dự án ${r.capexCode}.`, true); }
    catch (err) { spMsg(err.message); }
  });
}

async function qtOpenToProposal(d) {
  let tpls = [];
  try { tpls = (await api.spendProposals.listTemplates()).filter(t => t.active && t.kind === 'B'); } catch (err) { /* shown below */ }
  if (!tpls.length) { qtMsg('Chưa có mẫu tờ trình Mẫu B đang dùng — admin tải mẫu ở Cài đặt → Tờ trình & AI.'); return; }
  const sel = d.quotations.find(q => q.id === d.selectedQuotationId);
  uiPanelDialog('Soạn tờ trình Mẫu B từ gói báo giá', `<form id="qpForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Về việc</span><input required name="subject" maxlength="255" value="${esc(`Đề xuất lựa chọn nhà cung cấp — ${d.title}`)}"></label>
      <label class="field"><span>Mẫu</span><select name="templateId">${tpls.map(t => uiOption(t.id, t.name, tpls[0].id)).join('')}</select></label>
      <label class="field sp-span2"><span>Bối cảnh cho AI</span><textarea name="contextNote" rows="3" placeholder="Tuỳ chọn" maxlength="8000">${esc(sel ? `Đề xuất chọn ${sel.vendorLabel}. ${d.selectionReason || ''}` : '')}</textarea></label>
    </div></form>`, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="qpSave" data-validate>Tạo tờ trình</button>`);
  spOnce('#qpSave', async () => {
    const fd = Object.fromEntries(new FormData($('#qpForm')).entries());
    try {
      const p = await api.spendProposals.createProposal({ body: { ...fd, kind: 'B', templateId: Number(fd.templateId), quoteCode: d.code } });
      $('#spDialog').close();
      location.hash = '#/spend-proposals';
      setTimeout(() => { if (typeof ppOpenDetail === 'function') ppOpenDetail(p.code); }, 400);
    } catch (err) { spMsg(err.message); }
  });
}
