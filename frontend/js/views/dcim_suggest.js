'use strict';
/* Trung tâm dữ liệu → Đề xuất (HD, admin): cells of the device ledger ICO can fill (kind, supplier, Zabbix, Dell OME).
   Loaded with dc_assets.js (module dcassets): shares dcState, DC_BE_LABEL and dcBulkWarnings. Every value comes from the server. */

const DCS_MAX = 500, DCS_ROWS = 1000;      // server limit per write · rows drawn
const DCS_SOURCES = { keyword: 'Từ khoá loại', opex: 'Opex', zabbix: 'Zabbix', ome: 'Dell OME' };
const dcsState = { data: null, error: null, field: '', source: '', q: '', dismissed: false, sel: new Set() };

const dcsKey = (x) => `${x.id}|${x.field}|${x.new}`;
const dcsCell = (x) => `${x.id}|${x.field}`;
const dcsCount = (items) => new Set(items.map(dcsCell)).size;
const dcsShown = () => dcsState.data.items.filter(x => (dcsState.dismissed || !x.dismissed)
  && (!dcsState.field || x.field === dcsState.field) && (!dcsState.source || x.sources.includes(dcsState.source))
  && uiMatchWords([x.deviceId, x.assetTag, x.serial].join(' '), dcsState.q));
const dcsDrawn = () => dcsShown().slice(0, DCS_ROWS);
const dcsBulk = () => dcsDrawn().filter(x => x.selectable && !x.dismissed);      // what "Chọn tất cả" may tick
const dcsPicked = () => dcsState.data.items.filter(x => dcsState.sel.has(dcsKey(x)) && !x.dismissed);

async function dcsLoad() {
  try { dcsState.data = await api.dcAssets.listSuggestions(); dcsState.error = null; } catch (err) { dcsState.error = err.message; }
}

async function renderDcimSuggestView() {
  const mount = $('#dcimSuggestMount');
  if (!mount) return;
  if (!uiCanEdit('dcim')) {
    mount.innerHTML = uiError('Đề xuất điền dữ liệu chỉ dành cho quản trị viên ICO.', null, navLink('dc-assets', 'btn btn-secondary btn-sm', 'Mở Thiết bị'), 'Cần quyền quản trị');
    return;
  }
  const p = uiHashParams();      // filters live in the URL: ?field= ?source= ?q= ?dismissed=
  Object.assign(dcsState, { field: p.get('field') || '', source: p.get('source') || '', q: p.get('q') || '', dismissed: p.has('dismissed') });
  dcsState.sel.clear();
  dcsBind(mount);
  mount.innerHTML = uiLoading();
  await dcsLoad();
  dcsRender();
}

/* Reload after a write: the ledger page reads again the next time it is opened. */
async function dcsReload(keepTicks = false) {
  dcState.data = null;
  if (!keepTicks) dcsState.sel.clear();
  await dcsLoad();
  dcsRender();
}

function dcsRender() {
  const mount = $('#dcimSuggestMount');
  if (dcsState.error) { mount.innerHTML = uiError(dcsState.error, 'data-dcs-reload'); return; }
  const d = dcsState.data, open = d.items.filter(x => !x.dismissed), cells = dcsCount(open);
  const review = dcsCount(open.filter(x => !x.selectable)), devices = new Set(open.map(x => x.id)).size;
  const fields = [...new Map(d.items.map(x => [x.field, x.label]))];
  if (dcsState.field && !fields.some(([f]) => f === dcsState.field)) fields.push([dcsState.field, DC_BE_LABEL[dcsState.field] || dcsState.field]);
  const runs = d.runs.map(r => `<li><span>${esc(uiDateTime(r.at))} · ${esc(r.user)} · ${fmtInt(r.count)} ô</span>${r.undone ? uiTag('Đã hoàn tác')
    : `<button class="btn btn-secondary btn-sm" type="button" data-dcs-undo="${esc(r.id)}">Hoàn tác</button>`}</li>`).join('');
  mount.innerHTML = `${uiVerdict(cells ? 'warn' : 'ok', `${fmtInt(cells)} ô đề xuất · ${fmtInt(devices)} thiết bị`,
      !cells ? 'Không có ô nào đang chờ duyệt.' : !review ? 'Mọi ô đề xuất đều chọn hàng loạt được.' : review === cells ? `Không đề xuất nào chọn hàng loạt được: ${fmtInt(review)} đề xuất cần xem riêng từng cái.` : `${fmtInt(review)} đề xuất cần xem riêng; ${fmtInt(cells - review)} đề xuất chọn hàng loạt được.`, [], 'Kết luận đề xuất điền dữ liệu')}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Ô ICO có thể điền ${uiInfo('Chưa ghi gì cho tới khi bấm Áp dụng. Ô cần xem riêng không nằm trong Chọn tất cả.', 'Áp dụng đề xuất')}</div></div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-dcs-reload><i data-lucide="refresh-cw"></i>Tải lại</button></div></div>
      <div class="ui-listbar">${uiSelectField('dcsField', 'Trường', uiOption('', `Mọi trường (${fmtInt(cells)})`, dcsState.field)
          + fields.map(([f, t]) => uiOption(f, `${t} (${fmtInt(dcsCount(open.filter(x => x.field === f)))})`, dcsState.field)).join(''))}
        ${uiSelectField('dcsSource', 'Nguồn', uiOption('', 'Mọi nguồn', dcsState.source) + Object.entries(DCS_SOURCES).map(([k, t]) => uiOption(k, t, dcsState.source)).join(''))}
        <label class="field"><span>Tìm</span><input type="search" id="dcsQ" maxlength="120" value="${esc(dcsState.q)}" placeholder="Thiết bị, SN, asset tag"></label>
        <label class="infra-check"><input type="checkbox" id="dcsDismissed"${dcsState.dismissed ? ' checked' : ''}> Hiện mục đã bỏ qua</label>
        <label class="infra-check" id="dcsAllBox"><input type="checkbox" id="dcsAll"> Chọn tất cả</label></div><div class="dc-bulk dcs-bar"><span id="dcsBar" role="status"></span></div>
      <div id="dcsList"></div></section>
    ${d.ownerProposals ? `<p class="muted-sub">${fmtInt(d.ownerProposals)} đề xuất owner đang chờ: ${navLink('set-owners', 'inline-link', 'duyệt ở Cài đặt → Owner')}.</p>` : ''}
    ${runs ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Đã áp dụng trong 24 giờ</div>
      <p class="panel-sub">Hoàn tác chỉ trả lại ô chưa bị sửa tiếp.</p><ul class="dcim-todo">${runs}</ul></section>` : ''}`;
  dcsDraw();
  refreshIcons();
}

/* The list under the filters: redrawn alone so the search box keeps its focus. */
function dcsDraw() {
  if (!$('#viewDcimSuggest').classList.contains('hidden')) uiSetHashParams({ field: dcsState.field, source: dcsState.source, q: dcsState.q.trim(), dismissed: dcsState.dismissed ? '1' : '' });
  const box = $('#dcsList'), shown = dcsShown(), drawn = shown.slice(0, DCS_ROWS), visible = new Set(drawn.filter(x => !x.dismissed).map(dcsKey));
  [...dcsState.sel].forEach(k => { if (!visible.has(k)) dcsState.sel.delete(k); });      // a hidden row is never written
  $('#dcsAllBox').hidden = !shown.length;
  if (!shown.length) {
    $('#dcsBar').innerHTML = '';
    const total = dcsState.data.items.length, reachable = dcsState.dismissed ? total : dcsState.data.items.filter(x => !x.dismissed).length;
    box.innerHTML = reachable ? uiNoMatch(reachable, 'data-dcs-clear', 'đề xuất')
      : uiEmpty(total ? `Không còn ô nào chờ duyệt. ${fmtInt(total)} đề xuất đã bỏ qua, tích "Hiện mục đã bỏ qua" để xem lại.`
        : 'Không có ô nào để đề xuất: sổ thiết bị đã khớp với các nguồn đang đọc được.');
    return;
  }
  const apart = (x) => !x.dismissed && !x.selectable;      // weak or disputed evidence: its own group, after the rest
  const line = (x) => `<tr><td class="wrap">
        <div class="dcs-name">${x.dismissed ? '' : `<input type="checkbox" data-dcs-sel="${esc(dcsKey(x))}" aria-label="${esc(`Chọn ${dcName(x)}: ${x.label} → ${x.newText}`)}">`}<div>${uiDeviceLink(x)}${x.serial && x.serial !== dcName(x) ? `<span class="muted-sub">${esc(x.serial)}</span>` : ''}</div></div></td>
      <td data-label="Trường">${esc(x.label)}</td><td class="wrap" data-label="Đang có">${esc(x.oldText || '—')}</td><td class="wrap" data-label="Đề xuất"><b>${esc(x.newText)}</b></td>
      <td class="wrap" data-label="Nguồn"><div>${esc(x.sourceText)}${x.note ? `<span class="muted-sub">${esc(x.note)}</span>` : ''}${x.dismissed
        ? `<div>${uiTag('Đã bỏ qua')} <button class="btn btn-secondary btn-sm" type="button" data-dcs-restore="${esc(dcsKey(x))}">Đưa lại</button></div>` : ''}</div></td></tr>`;
  const review = drawn.filter(apart);
  const rows = drawn.filter(x => !apart(x)).map(line).join('');
  // its own tbody: sorting a column reorders the normal rows only
  const apartRows = review.length ? `<tbody><tr class="dcs-group"><th colspan="5" scope="colgroup">Xem riêng (${fmtInt(review.length)}): không nằm trong Chọn tất cả, tích từng dòng sau khi kiểm tra</th></tr>${review.map(line).join('')}</tbody>` : '';
  box.innerHTML = `<div class="table-scroll"><table class="data-table table-stack" data-ui-sort><caption class="sr-only">Đề xuất điền dữ liệu thiết bị</caption>
      <thead><tr><th>Thiết bị</th><th>Trường</th><th>Đang có</th><th>Đề xuất</th><th>Nguồn</th></tr></thead><tbody>${rows}</tbody>${apartRows}</table></div>
    ${shown.length > DCS_ROWS ? `<p class="muted-sub">Hiện ${fmtInt(DCS_ROWS)} / ${fmtInt(shown.length)} dòng, lọc để xem phần còn lại.</p>` : ''}`;
  dcsSync();
}

/* Ticks, "Chọn tất cả" and the action buttons follow dcsState.sel. */
function dcsSync(note = '') {
  $$('[data-dcs-sel]').forEach(c => { c.checked = dcsState.sel.has(c.dataset.dcsSel); });
  const all = dcsBulk().slice(0, DCS_MAX), head = $('#dcsAll');
  head.disabled = !all.length;
  head.checked = all.length > 0 && all.every(x => dcsState.sel.has(dcsKey(x)));
  const n = dcsState.sel.size;
  $('#dcsBar').innerHTML = `${n ? `<button class="btn btn-primary btn-sm" type="button" data-dcs-apply>Áp dụng ${fmtInt(n)} ô</button>
    <button class="btn btn-secondary btn-sm" type="button" data-dcs-dismiss>Bỏ qua</button>` : ''}${note ? ` <span class="muted-sub">${esc(note)}</span>` : ''}`;
}

function dcsBind(mount) {
  mount.oninput = (e) => { if (e.target.id === 'dcsQ') { dcsState.q = e.target.value; dcsDraw(); } };
  mount.onchange = (e) => {
    const t = e.target;
    if (t.id === 'dcsField') { dcsState.field = t.value; dcsDraw(); }
    else if (t.id === 'dcsSource') { dcsState.source = t.value; dcsDraw(); }
    else if (t.id === 'dcsDismissed') { dcsState.dismissed = t.checked; dcsDraw(); }
    else if (t.id === 'dcsAll') {
      const all = dcsBulk();
      all.forEach(x => dcsState.sel.delete(dcsKey(x)));                 // rows ticked by hand stay
      const room = DCS_MAX - dcsState.sel.size;
      if (t.checked) all.slice(0, room).forEach(x => dcsState.sel.add(dcsKey(x)));
      dcsSync(t.checked && all.length > room ? `Mỗi lần tối đa ${DCS_MAX} ô: đã chọn ${fmtInt(room)} / ${fmtInt(all.length)} ô đầu.` : '');
    } else if (t.dataset.dcsSel) {
      const key = t.dataset.dcsSel;
      let note = '';
      if (!t.checked) dcsState.sel.delete(key);
      else {
        const x = dcsState.data.items.find(i => dcsKey(i) === key);
        dcsPicked().filter(i => dcsCell(i) === dcsCell(x)).forEach(i => dcsState.sel.delete(dcsKey(i)));      // one value per cell
        if (dcsState.sel.size >= DCS_MAX) note = `Mỗi lần tối đa ${DCS_MAX} ô.`;
        else dcsState.sel.add(key);
      }
      dcsSync(note);
    }
  };
  mount.onclick = async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.hasAttribute('data-dcs-reload')) { mount.innerHTML = uiLoading(); await dcsReload(); }
    else if (b.hasAttribute('data-dcs-clear')) { Object.assign(dcsState, { field: '', source: '', q: '' }); dcsRender(); }
    else if (b.hasAttribute('data-dcs-apply')) await dcsApply(b);
    else if (b.hasAttribute('data-dcs-dismiss')) await dcsDismiss(b, dcsPicked(), false);
    else if (b.dataset.dcsRestore) await dcsDismiss(b, dcsState.data.items.filter(x => dcsKey(x) === b.dataset.dcsRestore), true);
    else if (b.dataset.dcsUndo) await dcsUndo(b, Number(b.dataset.dcsUndo));
  };
}

/* A refused write (409 = the data changed under us) writes nothing: say why, read the list again, keep the ticks that still exist. */
async function dcsFailed(err) {
  if (err.status !== 409) { uiFail('Chưa thực hiện được thay đổi đề xuất', err); return; }
  await dcsReload(true);
  uiAlert(`Chưa ghi gì. ${err.message} Danh sách đề xuất đã được tải lại.`);
}

async function dcsApply(btn) {
  const picked = dcsPicked(), items = picked.map(x => ({ id: x.id, field: x.field, old: x.old, new: x.new }));
  btn.disabled = true;
  let r;
  try { r = await api.dcAssets.applySuggestions({ body: { items, dryRun: true } }); }
  catch (err) { btn.disabled = false; await dcsFailed(err); return; }
  btn.disabled = false;
  const over = picked.filter(x => x.old !== null || !x.selectable);
  const byValue = {};      // "Loại thiết bị: 10 Server · 1 Switch": what is about to be written, not only how many
  picked.forEach(x => { const m = (byValue[x.label] ||= new Map()); m.set(x.newText, (m.get(x.newText) || 0) + 1); });
  const split = Object.entries(byValue).map(([label, m]) => `<li><b>${esc(label)}:</b> ${[...m].sort((a, b) => b[1] - a[1]).map(([v, n]) => `${fmtInt(n)} ${esc(v)}`).join(' · ')}</li>`).join('');
  uiPanelDialog(`Áp dụng ${fmtInt(r.count)} ô`, `<p><b>${fmtInt(r.count)}</b> ô của <b>${fmtInt(r.devices)}</b> thiết bị sẽ được ghi.</p><ul class="en-links">${split}</ul>${dcBulkWarnings(r.warnings)}
    ${over.length ? `<p>${fmtInt(over.length)} ô ghi đè hoặc cần xem riêng:</p><div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Thiết bị</th><th>Trường</th><th>Cũ</th><th>Mới</th></tr></thead><tbody>
      ${over.map(x => `<tr><td>${esc(dcName(x))}</td><td data-label="Trường">${esc(x.label)}</td><td class="wrap" data-label="Cũ">${esc(x.oldText || '—')}</td><td class="wrap" data-label="Mới"><div>${esc(x.newText)}${x.note ? `<span class="muted-sub">${esc(x.note)}</span>` : ''}</div></td></tr>`).join('')}</tbody></table></div>`
      : '<p class="muted-sub">Không ô nào ghi đè giá trị đang có.</p>'}`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="dcsGo">Áp dụng</button>`);
  $('#dcsGo').onclick = async () => {
    $('#dcsGo').disabled = true;
    try {
      const done = await api.dcAssets.applySuggestions({ body: { items, dryRun: false } });
      $('#spDialog').close();
      await dcsReload();
      $('#dcsAll')?.focus();      // the button that opened the dialog is gone with the old list
      uiToast(`Đã ghi ${fmtInt(done.updated)} ô.`, { undo: async () => {
        const r = await api.dcAssets.undoSuggestions({ body: { runId: done.runId } });
        await dcsReload();
        if (r.kept) uiToast(`Đã khôi phục ${fmtInt(r.restored)} ô, giữ nguyên ${fmtInt(r.kept)} ô vì đã sửa tiếp.`);
      } });
    } catch (err) { $('#spDialog').close(); await dcsFailed(err); }
  };
}

async function dcsDismiss(btn, picked, restore) {
  btn.disabled = true;
  try {
    const r = await api.dcAssets.dismissSuggestions({ body: { items: picked.map(x => ({ id: x.id, field: x.field, new: x.new })), restore } });
    await dcsReload();
    uiToast(restore ? 'Đã đưa lại đề xuất.' : `Đã bỏ qua ${fmtInt(r.updated)} đề xuất. Xem lại ở "Hiện mục đã bỏ qua".`);
  } catch (err) { btn.disabled = false; await dcsFailed(err); }
}

async function dcsUndo(btn, runId) {
  if (!await uiConfirm('Hoàn tác lần áp dụng này? Ô đã sửa tiếp sau đó được giữ nguyên.', { okLabel: 'Hoàn tác', danger: false })) return;
  btn.disabled = true;
  try {
    const r = await api.dcAssets.undoSuggestions({ body: { runId } });
    await dcsReload();
    uiToast(`Đã khôi phục ${fmtInt(r.restored)} ô${r.kept ? `, giữ nguyên ${fmtInt(r.kept)} ô vì đã sửa tiếp` : ''}.`);
  } catch (err) { btn.disabled = false; await dcsFailed(err); }
}
