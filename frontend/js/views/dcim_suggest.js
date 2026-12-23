'use strict';
/* Trung tâm dữ liệu → Đề xuất (HD, admin): cells of the device ledger ICO can fill (kind, supplier, Zabbix, Dell OME).
   Loaded with dc_assets.js (module dcassets): shares dcState and dcBulkWarnings. Every value comes from the server. */

const DCS_MAX = 500, DCS_ROWS = 1000;      // server limit per write · rows drawn
const DCS_SOURCES = { keyword: 'Từ khoá loại', opex: 'Opex', zabbix: 'Zabbix', ome: 'Dell OME' };
const dcsState = { data: null, error: null, field: '', source: '', q: '', dismissed: false, sel: new Set() };

const dcsKey = (x) => `${x.id}|${x.field}|${x.new}`;
const dcsCell = (x) => `${x.id}|${x.field}`;
const dcsCount = (items) => new Set(items.map(dcsCell)).size;
const dcsName = (x) => x.deviceId || x.assetTag || x.serial || `#${x.id}`;
const dcsShown = () => dcsState.data.items.filter(x => (dcsState.dismissed || !x.dismissed)
  && (!dcsState.field || x.field === dcsState.field) && (!dcsState.source || x.sources.includes(dcsState.source))
  && (!dcsState.q.trim() || [x.deviceId, x.assetTag, x.serial].join(' ').toLowerCase().includes(dcsState.q.trim().toLowerCase())));
const dcsPicked = () => dcsState.data.items.filter(x => dcsState.sel.has(dcsKey(x)));

async function dcsLoad() {
  try { dcsState.data = await api.dcAssets.listSuggestions(); dcsState.error = null; } catch (err) { dcsState.error = err.message; }
}

async function renderDcimSuggestView() {
  const mount = $('#dcimSuggestMount');
  if (!mount) return;
  if (!uiIsAdmin()) {
    mount.innerHTML = uiError('Đề xuất điền dữ liệu chỉ dành cho quản trị viên ICO.', null, navLink('dc-assets', 'btn btn-secondary btn-sm', 'Mở Thiết bị'), 'Cần quyền quản trị');
    return;
  }
  Object.assign(dcsState, { field: new URLSearchParams(location.hash.split('?')[1] || '').get('field') || '', source: '', q: '', dismissed: false });
  dcsState.sel.clear();
  dcsBind(mount);
  mount.innerHTML = uiLoading();
  await dcsLoad();
  dcsRender();
}

/* Reload after a write: the ledger page reads again the next time it is opened. */
async function dcsReload() {
  dcState.data = null;
  dcsState.sel.clear();
  await dcsLoad();
  dcsRender();
}

function dcsRender() {
  const mount = $('#dcimSuggestMount');
  if (dcsState.error) { mount.innerHTML = uiError(dcsState.error, 'data-dcs-reload'); return; }
  const d = dcsState.data, open = d.items.filter(x => !x.dismissed), cells = dcsCount(open);
  const review = dcsCount(open.filter(x => !x.selectable)), devices = new Set(open.map(x => x.id)).size;
  const fields = [...new Map(d.items.map(x => [x.field, x.label]))];
  if (dcsState.field && !fields.some(([f]) => f === dcsState.field)) fields.push([dcsState.field, dcsState.field === 'kind' ? 'Loại thiết bị' : dcsState.field]);
  const opt = (v, t, cur) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`;
  const runs = d.runs.map(r => `<li><span>${esc(uiDateTime(r.at))} · ${esc(r.user)} · ${fmtInt(r.count)} ô</span>${r.undone ? uiTag('Đã hoàn tác')
    : `<button class="btn btn-secondary btn-sm" type="button" data-dcs-undo="${esc(r.id)}">Hoàn tác</button>`}</li>`).join('');
  mount.innerHTML = `${uiVerdict(cells ? 'warn' : 'ok', `${fmtInt(cells)} ô đề xuất · ${fmtInt(devices)} thiết bị`,
      !cells ? 'Không có ô nào đang chờ duyệt.' : review ? `${fmtInt(review)} ô cần xem riêng trước khi ghi.` : 'Mọi ô đề xuất đều chọn hàng loạt được.', [], 'Kết luận đề xuất điền dữ liệu')}
    ${d.ownerProposals ? `<p class="muted-sub">${fmtInt(d.ownerProposals)} đề xuất owner đang chờ: ${navLink('set-owners', 'inline-link', 'duyệt ở Cài đặt → Owner')}.</p>` : ''}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Ô ICO có thể điền</div>
      <p class="panel-sub">Chưa ghi gì cho tới khi bấm Áp dụng. Ô cần xem riêng không nằm trong Chọn tất cả.</p></div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-dcs-reload><i data-lucide="refresh-cw"></i>Tải lại</button></div></div>
      <div class="ui-listbar">${uiSelectField('dcsField', 'Trường', opt('', `Mọi trường (${fmtInt(cells)})`, dcsState.field)
          + fields.map(([f, t]) => opt(f, `${t} (${fmtInt(dcsCount(open.filter(x => x.field === f)))})`, dcsState.field)).join(''))}
        ${uiSelectField('dcsSource', 'Nguồn', opt('', 'Mọi nguồn', dcsState.source) + Object.entries(DCS_SOURCES).map(([k, t]) => opt(k, t, dcsState.source)).join(''))}
        <label class="field"><span>Tìm</span><input type="search" id="dcsQ" maxlength="120" value="${esc(dcsState.q)}" placeholder="Thiết bị, SN, asset tag"></label>
        <label class="infra-check"><input type="checkbox" id="dcsDismissed"${dcsState.dismissed ? ' checked' : ''}> Hiện mục đã bỏ qua</label></div>
      <div id="dcsList"></div></section>
    ${runs ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Đã áp dụng trong 24 giờ</div>
      <p class="panel-sub">Hoàn tác chỉ trả lại ô chưa bị sửa tiếp.</p><ul class="dcim-todo">${runs}</ul></section>` : ''}`;
  dcsDraw();
  refreshIcons();
}

/* The list under the filters: redrawn alone so the search box keeps its focus. */
function dcsDraw() {
  const box = $('#dcsList'), shown = dcsShown(), visible = new Set(shown.map(dcsKey));
  [...dcsState.sel].forEach(k => { if (!visible.has(k)) dcsState.sel.delete(k); });      // a hidden row is never written
  if (!shown.length) {
    box.innerHTML = dcsState.data.items.length ? uiNoMatch(dcsState.data.items.length, 'data-dcs-clear', 'đề xuất')
      : uiEmpty('Không có ô nào để đề xuất: sổ thiết bị đã khớp với các nguồn đang đọc được.');
    return;
  }
  const rows = shown.slice(0, DCS_ROWS).map(x => `<tr><td class="wrap">
        <div class="dcs-name">${x.dismissed ? '' : `<input type="checkbox" data-dcs-sel="${esc(dcsKey(x))}" aria-label="${esc(`Chọn ${dcsName(x)}: ${x.label} → ${x.newText}`)}">`}<div><a class="inline-link" href="#/dcim/devices?id=${Number(x.id)}">${esc(dcsName(x))}</a>${x.serial && x.serial !== dcsName(x) ? `<span class="muted-sub">${esc(x.serial)}</span>` : ''}</div></div></td>
      <td data-label="Trường">${esc(x.label)}</td><td class="wrap" data-label="Đang có">${esc(x.oldText || '—')}</td><td class="wrap" data-label="Đề xuất"><b>${esc(x.newText)}</b></td>
      <td class="wrap" data-label="Nguồn"><div>${esc(x.sourceText)}${x.note ? `<span class="muted-sub">${esc(x.note)}</span>` : ''}${x.dismissed
        ? `<div>${uiTag('Đã bỏ qua')} <button class="btn btn-secondary btn-sm" type="button" data-dcs-restore="${esc(dcsKey(x))}">Đưa lại</button></div>` : ''}</div></td></tr>`).join('');
  box.innerHTML = `<div class="dc-bulk"><label class="infra-check"><input type="checkbox" id="dcsAll"> Chọn tất cả</label><span id="dcsBar" role="status"></span></div>
    <div class="table-scroll"><table class="data-table table-stack"><caption class="sr-only">Đề xuất điền dữ liệu thiết bị</caption>
      <thead><tr><th>Thiết bị</th><th>Trường</th><th>Đang có</th><th>Đề xuất</th><th>Nguồn</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${shown.length > DCS_ROWS ? `<p class="muted-sub">Hiện ${fmtInt(DCS_ROWS)} / ${fmtInt(shown.length)} dòng, lọc để xem phần còn lại.</p>` : ''}`;
  dcsSync();
}

/* Ticks, "Chọn tất cả" and the action buttons follow dcsState.sel. */
function dcsSync(note = '') {
  $$('[data-dcs-sel]').forEach(c => { c.checked = dcsState.sel.has(c.dataset.dcsSel); });
  const all = dcsShown().filter(x => x.selectable && !x.dismissed).slice(0, DCS_MAX), head = $('#dcsAll');
  head.disabled = !all.length;
  head.checked = all.length > 0 && all.every(x => dcsState.sel.has(dcsKey(x)));
  const n = dcsState.sel.size;
  $('#dcsBar').innerHTML = `${n ? `<button class="btn btn-primary btn-sm" type="button" data-dcs-apply>Áp dụng ${fmtInt(n)} ô</button>
    <button class="btn btn-secondary btn-sm" type="button" data-dcs-dismiss>Bỏ qua</button>` : ''} <span class="muted-sub">${esc(note)}</span>`;
}

function dcsBind(mount) {
  mount.oninput = (e) => { if (e.target.id === 'dcsQ') { dcsState.q = e.target.value; dcsDraw(); } };
  mount.onchange = (e) => {
    const t = e.target;
    if (t.id === 'dcsField') { dcsState.field = t.value; dcsDraw(); }
    else if (t.id === 'dcsSource') { dcsState.source = t.value; dcsDraw(); }
    else if (t.id === 'dcsDismissed') { dcsState.dismissed = t.checked; dcsDraw(); }
    else if (t.id === 'dcsAll') {
      const all = dcsShown().filter(x => x.selectable && !x.dismissed);
      dcsState.sel.clear();
      if (t.checked) all.slice(0, DCS_MAX).forEach(x => dcsState.sel.add(dcsKey(x)));
      dcsSync(t.checked && all.length > DCS_MAX ? `Mỗi lần tối đa ${DCS_MAX} ô: đã chọn ${DCS_MAX} / ${fmtInt(all.length)} ô đầu.` : '');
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

/* A refused write (409 = the data changed under us) writes nothing: say why and read the list again. */
async function dcsFailed(err) {
  if (err.status !== 409) { uiAlert(err.message); return; }
  await dcsReload();
  uiAlert(`Chưa ghi gì. ${err.message} Danh sách đề xuất đã được tải lại.`);
}

async function dcsApply(btn) {
  const picked = dcsPicked(), items = picked.map(x => ({ id: x.id, field: x.field, old: x.old, new: x.new }));
  btn.disabled = true;
  let r;
  try { r = await api.dcAssets.applySuggestions({ body: { items, dryRun: true } }); }
  catch (err) { btn.disabled = false; await dcsFailed(err); return; }
  btn.disabled = false;
  const over = picked.filter(x => x.old !== null);
  uiPanelDialog(`Áp dụng ${fmtInt(r.count)} ô`, `<p><b>${fmtInt(r.count)}</b> ô của <b>${fmtInt(r.devices)}</b> thiết bị sẽ được ghi.</p>${dcBulkWarnings(r.warnings)}
    ${over.length ? `<p>${fmtInt(over.length)} ô ghi đè giá trị đang có:</p><div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Thiết bị</th><th>Trường</th><th>Cũ</th><th>Mới</th></tr></thead><tbody>
      ${over.map(x => `<tr><td>${esc(dcsName(x))}</td><td data-label="Trường">${esc(x.label)}</td><td class="wrap" data-label="Cũ">${esc(x.oldText)}</td><td class="wrap" data-label="Mới">${esc(x.newText)}</td></tr>`).join('')}</tbody></table></div>`
      : '<p class="muted-sub">Không ô nào ghi đè giá trị đang có.</p>'}`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="dcsGo">Áp dụng</button>`);
  $('#dcsGo').onclick = async () => {
    $('#dcsGo').disabled = true;
    try {
      const done = await api.dcAssets.applySuggestions({ body: { items, dryRun: false } });
      $('#spDialog').close();
      await dcsReload();
      uiToast(`Đã ghi ${fmtInt(done.updated)} ô.`);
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
