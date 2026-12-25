/* =========================================================
   Chi phí & Hợp đồng IT — Hồ sơ chứng từ: tải một file scan PDF tổng, xem ảnh thu nhỏ từng trang, sửa ranh giới
   các tài liệu (AI đề xuất, người duyệt), tách thành file con, gắn vào dự án / hợp đồng / đợt thanh toán / Capex.
   Everything (page ranges, thumbnails, files, suggestions) comes from backend/app/routers/spend_docs.py.
   The checklist of a payment receives a COPY of a document, confirmed line by line here (never automatic).
   ========================================================= */

const dbState = { list: [], q: '', selected: null, cur: null, items: [], error: null, bound: false, timer: null, dirty: false, ai: false };
const DB_STATUS = { uploaded: ['na', 'Mới tải lên'], analyzing: ['warn', 'Đang phân tích'], review: ['warn', 'Chờ duyệt'], split: ['ok', 'Đã tách'], failed: ['bad', 'Phân tích lỗi'] };
const DB_ORDER = ['failed', 'review', 'uploaded', 'analyzing', 'split'];      // needs a person first
const DB_KIND = { project: 'Dự án', contract: 'Hợp đồng', payment: 'Đợt thanh toán', capex: 'Capex', opex: 'Opex' };
const DB_QUERY = { project: 'project_id', contract: 'contract_id', payment: 'payment_id', capex: 'capex_project_id', opex: 'opex_id' };
/* Next step of a bundle by status: [button id, label]; the viewer's role decides button vs "Chờ …". */
const DB_STEPS = { save: ['dbSave', 'Lưu → Chờ duyệt'], split: ['dbSplit', 'Duyệt & tách'], link: ['dbNextLink', 'Liên kết hồ sơ'], retry: ['dbAnalyze', 'Phân tích lại bằng AI'] };
/* The flow a bundle walks through; the detail highlights the current step and makes its next action the primary button. */
const DB_FLOW = ['Tải lên', 'Chia trang & chọn loại', 'Chờ duyệt', 'Đã tách', 'Liên kết'];
/* Categories grouped into 4 colour classes (MASTER §8: 3 series + grey); the label is always written next to the colour. */
const DB_CATS = [['payment_request', 'Đề nghị thanh toán', 1], ['contract', 'Hợp đồng', 1], ['contract_annex', 'Phụ lục hợp đồng', 1],
  ['invoice', 'Hóa đơn', 2], ['quotation', 'Báo giá', 2], ['co', 'CO', 2], ['cq', 'CQ', 2],
  ['warranty_slip', 'Phiếu bảo hành', 3], ['warranty_cert', 'Warranty (hãng)', 3], ['handover', 'Biên bản bàn giao', 3], ['acceptance', 'Chứng nhận dịch vụ / nghiệm thu', 3],
  ['other', 'Khác', 4]];
const dbGroup = (cat) => (DB_CATS.find(c => c[0] === cat) || DB_CATS[11])[2];
const dbListBundles = () => api.spendDocs.listBundles({ query: { limit: 500, q: dbState.q || undefined } });
const dbCanEdit = () => spCan('editor');
const dbEditable = (b) => dbCanEdit() && ['uploaded', 'review', 'split'].includes(b.status);   // the backend's EDITABLE set

/* ---------------------------------------------------------------- list */
async function renderDocsPage(keepCounts) {
  dbBind();
  dbState.cur = null; dbState.dirty = false;      // the pane is redrawn below: nothing unsaved survives
  // the waiting-instalment count only changes with payments, not with the search box: reuse it then
  const [list, pend] = await Promise.allSettled([dbListBundles(),
    keepCounts ? Promise.resolve(dbState.pendingPayments) : api.spendPayments.allPayments({ query: { status: 'open', limit: 1 } }).then(r => (r.global || {}).missingDocs || 0)]);
  if (list.status === 'fulfilled') { dbState.list = dbSort(list.value.items); dbState.error = null; }
  else { dbState.list = []; dbState.error = list.reason.message; }
  dbState.pendingPayments = pend.status === 'fulfilled' ? pend.value : 0;
  const ai = await aiStatus();
  dbState.ai = !!(ai.enabled && ai.tasks.doc_split);
  dbRenderList();
  await uiShowFirst(dbState.list.map(b => b.code), dbState.selected, dbOpen);
}

const dbSort = (items) => items.sort((a, b) => DB_ORDER.indexOf(a.status) - DB_ORDER.indexOf(b.status));

function dbVerdict(list) {
  const pend = dbState.pendingPayments || 0;
  if (!list.length && !pend) return '';
  const wait = list.filter(b => ['review', 'failed', 'uploaded'].includes(b.status));
  const text = [pend && `${esc(pend)} <a class="inline-link" href="#/contracts/payments">đợt thanh toán</a> đang chờ chứng từ bắt buộc.`,
    wait.length ? `${esc(wait.length)} bộ hồ sơ chưa tách xong, đầu tiên ${spRecLink('contracts/docs', wait[0].code)}.` : (!pend && 'Mọi bộ hồ sơ đã được tách thành từng tài liệu.')].filter(Boolean).join(' ');
  return spLinkVerdict(wait.length || pend ? 'warn' : 'ok', `${list.length} bộ hồ sơ`, text, [], 'Kết luận hồ sơ chứng từ');
}

const dbRow = (b) => `<li class="sp-li" role="option" id="db-opt-${esc(b.code)}" data-db-code="${esc(b.code)}" aria-selected="${b.code === dbState.selected}">
      <span class="hm-lv lv-${esc((DB_STATUS[b.status] || ['na'])[0])}" aria-hidden="true"></span>
      <span class="sp-li-t">${esc(b.title)}</span>
      <span class="sp-li-r"><b>${esc((DB_STATUS[b.status] || ['', b.status])[1])}</b>${esc(b.itemCount)} tài liệu · ${esc(b.pageCount)} trang</span>
      <span class="sp-li-m">${esc(b.code)}${(b.links || []).length ? ` · ${esc(b.links.map(l => `${DB_KIND[l.kind]} ${l.code || ''}`.trim()).join(', '))}` : ' · chưa liên kết'}</span></li>`;

function dbRenderList() {
  const list = dbState.list;
  $('#spendMount').innerHTML = `
    ${dbVerdict(list)}
    <h2 class="sr-only">Danh sách hồ sơ chứng từ</h2>
    <section class="hm-split panel sp-split" aria-label="Hồ sơ chứng từ">
      <div class="hm-list">
        ${spToolbar('', dbCanEdit() ? '<button class="btn btn-primary btn-sm" type="button" data-db-new><i data-lucide="upload"></i>Tải hồ sơ</button>' : '')}
        ${spSearchRow('dbQ', `value="${esc(dbState.q)}" placeholder="Mã hoặc tiêu đề hồ sơ"`, uiXlsxButton('data-db-xlsx'))}
        ${dbState.error ? uiError(dbState.error) : ''}
        ${list.length ? `<ul class="hm-rows" id="dbList" role="listbox" tabindex="0" aria-label="Bộ hồ sơ chứng từ">${list.map(dbRow).join('')}</ul>`
          : uiEmpty(dbCanEdit() ? `Chưa có bộ hồ sơ. Tải một file PDF scan tổng để ${dbState.ai ? 'AI đề xuất cách tách' : 'tự chia bằng cách bấm vạch giữa hai trang'} theo loại tài liệu.` : 'Chưa có bộ hồ sơ.')}
        <div class="hm-hint"><span>${list.length} bộ hồ sơ</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>
      </div>
      <div class="hm-detail sp-detail" id="dbDetail" aria-live="polite" aria-labelledby="spPaneTitle">${list.length ? uiNote('Đang mở…') : uiEmpty('Chọn một bộ hồ sơ ở danh sách bên trái.')}</div>
    </section>`;
  refreshIcons();
}

function dbExport(btn) {
  const list = dbState.list;
  return uiExportList({ btn, filename: 'ICO_Ho_so_chung_tu', title: 'Hồ sơ chứng từ',
    cols: [{ key: 'code', label: 'Mã' }, { key: 'title', label: 'Tiêu đề' }, { key: 'status', label: 'Trạng thái' }, { key: 'items', label: 'Tài liệu', fmt: 'int' }, { key: 'pages', label: 'Trang', fmt: 'int' }, { key: 'links', label: 'Liên kết' }],
    rows: list.map(b => ({ code: b.code, title: b.title, status: (DB_STATUS[b.status] || ['', b.status])[1], items: b.itemCount, pages: b.pageCount,
      links: (b.links || []).length ? b.links.map(l => `${DB_KIND[l.kind]} ${l.code || ''}`.trim()).join(', ') : 'chưa liên kết' })),
    notes: [['Tìm', dbState.q.trim()]] });
}
function dbBind() {
  if (dbState.bound) return;
  dbState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('input', spSearchHandler('#dbQ', async (q) => { dbState.q = q; await renderDocsPage(true); }));
  mount.addEventListener('click', (e) => {
    if (spState.sub !== 'docs') return;
    const xb = e.target.closest('[data-db-xlsx]');
    if (xb) return dbExport(xb);
    const row = e.target.closest('[data-db-code]');
    if (row) return dbOpen(row.dataset.dbCode);
    if (e.target.closest('[data-db-new]')) return dbOpenUpload();
  });
  mount.addEventListener('keydown', (e) => {
    if (spState.sub !== 'docs' || !e.target.closest('#dbList')) return;
    uiListKeys(e, 'dbCode', dbState.selected, (code, focus) => dbOpen(code, focus));
  });
}

/* One document's buttons: name opens the quick view (page images), icon downloads the file. */
function dbFileBtns(code, it, label) {
  const key = `${esc(code)}:${esc(it.id)}`, name = esc(it.file.name);
  return `<button class="btn btn-ghost btn-sm sp-link" type="button" data-db-view="${key}" data-db-pages="${esc(it.pageFrom)}-${esc(it.pageTo)}" data-db-name="${name}" title="Xem nhanh"><i data-lucide="eye"></i>${esc(label || it.file.name)}</button>
    <button class="btn btn-ghost btn-sm" type="button" data-db-dl="${key}" data-db-name="${name}" aria-label="Tải ${name}" title="Tải về"><i data-lucide="download"></i></button>`;
}

const DB_VIEW_MAX = 40;
function dbQuickView(code, id, pages, name) {
  const [from, to] = pages.split('-').map(Number);
  const last = Math.min(to, from + DB_VIEW_MAX - 1);
  const dlg = uiDialog('dbView', { title: name, className: 'db-view-dialog' });
  const imgs = [];
  for (let n = from; n <= last; n += 1) {
    imgs.push(`<figure class="db-view-page"><img loading="lazy" src="${esc(api.spendDocs.pageImage.url(code, n, { size: 'l' }))}" alt="Trang ${n}"><figcaption class="muted-sub">Trang ${n}</figcaption></figure>`);
  }
  dlg.body.innerHTML = `<div class="db-view-bar"><span class="muted-sub">${esc(code)} · trang ${from}${to !== from ? `–${to}` : ''}</span>
      <button class="btn btn-secondary btn-sm" type="button" data-db-dl="${esc(code)}:${esc(id)}" data-db-name="${esc(name)}"><i data-lucide="download"></i>Tải về</button></div>
    ${to > last ? uiNote(`Hiện ${DB_VIEW_MAX} trang đầu; tải file để xem đủ ${to - from + 1} trang.`) : ''}
    <div class="db-view-pages">${imgs.join('')}</div>`;
  refreshIcons();
  dlg.open();
}

// Shared by the blocks on the Opex / Capex / contract / payment / project details: bound when this module loads,
// not when the Documents page first renders, so a detail opened directly still downloads.
document.addEventListener('click', async (e) => {
  const view = e.target.closest('[data-db-view]');
  if (view) {
    const [code, id] = view.dataset.dbView.split(':');
    return dbQuickView(code, id, view.dataset.dbPages, view.dataset.dbName || code);
  }
  const dl = e.target.closest('[data-db-dl]');
  if (dl) {
    const [code, id] = dl.dataset.dbDl.split(':');
    try { await api.spendDocs.downloadItem.download(code, id, {}, dl.dataset.dbName || 'chung-tu.pdf'); } catch (err) { uiFail('Chưa tải được tài liệu', err); }
    return;
  }
  const go = e.target.closest('[data-db-goto]');
  if (go) location.hash = `#/contracts/docs?code=${encodeURIComponent(go.dataset.dbGoto)}`;
});

/* ---------------------------------------------------------------- links picker (shared by the upload dialog and the detail) */
async function dbLinkTargets(kind, contractCode) {
  if (kind === 'project') return (await api.spendRenovations.listProjects()).map(p => ({ id: p.id, label: `${p.code} — ${p.name}` }));
  if (kind === 'contract') return (await api.spendContracts.listContracts()).map(c => ({ id: c.id, code: c.code, label: `${c.code} — ${c.title}` }));
  if (kind === 'capex') return (await api.spendCapex.listProjects()).map(c => ({ id: c.id, label: `${c.code} — ${c.name}` }));
  // shortcut: open items only (planned + active, first 200 by end date); an older Opex is linked from a search later if ever needed
  if (kind === 'opex') return (await api.spend.listOpex({ query: { status: 'open', size: 200 } })).items.map(o => ({ id: o.id, label: `${o.code} — ${o.title}` }));
  const d = await api.spendPayments.listPayments(contractCode);
  return d.items.map(p => ({ id: p.id, label: `${contractCode} · đợt ${p.seq} — ${p.title}` }));
}

const dbLinkKey = (ls) => ls.map(l => `${l.kind}:${l.id}`).sort().join();
const dbLinksDirty = () => !!dbState.cur && dbLinkKey(dbState.links || []) !== dbLinkKey(dbState.cur.links);
const dbIsDirty = () => !!dbState.cur && !!$('#dbQ') && (dbState.dirty || dbLinksDirty());
uiRegisterUnsaved(dbIsDirty, () => { dbState.dirty = false; dbState.cur = null; });

/* Chips of chosen links + kind / target selects. `chosen` is the array the caller reads back (mutated in place).
   A target is added only by the "Thêm" button; `unsaved()` (optional) tells whether to show "Chưa lưu" next to the chips. */
function dbLinkPicker(root, chosen, unsaved) {
  const chips = () => {
    root.querySelector('[data-db-chips]').innerHTML = `<ul class="db-chips">${chosen.map((l, i) => `<li class="db-chip">${uiTag(DB_KIND[l.kind])}<span>${esc(l.label || `#${l.id}`)}</span>
        ${dbCanEdit() ? `<button class="btn btn-ghost btn-sm" type="button" data-db-unlink="${i}" aria-label="Bỏ liên kết ${esc(l.label || l.id)}"><i data-lucide="x"></i></button>` : ''}</li>`).join('') || '<li class="muted-sub">Chưa liên kết.</li>'}</ul>
      ${unsaved && unsaved() ? '<span class="field-help">Chưa lưu</span>' : ''}`;
    refreshIcons();
  };
  const draw = () => {
    root.innerHTML = `<div data-db-chips></div>
      ${dbCanEdit() ? `<div class="db-link-add"><label class="field"><span>Liên kết với</span><select data-db-kind>${Object.entries(DB_KIND).map(([k, v]) => uiOption(k, v, 'project')).join('')}</select></label>
        <label class="field hidden" data-db-ct-wrap><span>Hợp đồng</span><select data-db-ct></select></label>
        <label class="field"><span>Đối tượng</span><select data-db-target><option value="">Đang tải…</option></select></label>
        <button class="btn btn-secondary btn-sm" type="button" data-db-addlink>Thêm</button></div>` : ''}`;
    chips();
    if (dbCanEdit()) load();
  };
  const sel = (s) => root.querySelector(s);
  const fill = (el, opts, empty) => { el.innerHTML = opts.length ? `<option value="">— Chọn —</option>${opts.map(o => uiOption(o.id, o.label, '')).join('')}` : `<option value="">${esc(empty)}</option>`; };
  const load = async () => {
    const kind = sel('[data-db-kind]').value, wrap = sel('[data-db-ct-wrap]'), tgt = sel('[data-db-target]');
    wrap.classList.toggle('hidden', kind !== 'payment');
    tgt.innerHTML = '<option value="">Đang tải…</option>';
    try {
      if (kind === 'payment') {
        const cts = await dbLinkTargets('contract'), ct = sel('[data-db-ct]');
        if (!ct.options.length || ct.dataset.loaded !== '1') { ct.innerHTML = cts.map(c => uiOption(c.code, c.label, '')).join(''); ct.dataset.loaded = '1'; }
        if (!ct.value) { fill(tgt, [], 'Chưa có hợp đồng'); return; }
        fill(tgt, await dbLinkTargets('payment', ct.value), 'Hợp đồng chưa có đợt thanh toán');
      } else fill(tgt, await dbLinkTargets(kind), 'Chưa có đối tượng nào');
    } catch (err) { fill(tgt, [], err.message); }
  };
  root.onchange = (e) => { if (e.target.matches('[data-db-kind], [data-db-ct]')) load(); };
  root.onclick = (e) => {
    const rm = e.target.closest('[data-db-unlink]');
    if (rm) { chosen.splice(Number(rm.dataset.dbUnlink), 1); uiMarkDirty(root); chips(); return; }
    if (!e.target.closest('[data-db-addlink]')) return;
    const kind = sel('[data-db-kind]').value, tgt = sel('[data-db-target]'), id = Number(tgt.value);
    if (!id || chosen.some(l => l.kind === kind && l.id === id)) return;
    chosen.push({ kind, id, label: tgt.options[tgt.selectedIndex].textContent });
    uiMarkDirty(root); chips(); tgt.value = ''; tgt.focus();
  };
  draw();
}

/* ---------------------------------------------------------------- upload */
/* link: {opexId | capexId, label} pre-links the new bundle (the create call already takes `links`). */
function dbOpenUpload({ link } = {}) {
  const chosen = [];
  if (link) chosen.push(link.opexId ? { kind: 'opex', id: link.opexId, label: link.label } : { kind: 'capex', id: link.capexId, label: link.label });
  uiPanelDialog('Tải hồ sơ chứng từ', `<form id="dbUpForm" class="sp-form" novalidate><div class="src-grid">
      <div class="sp-span2">${uiDropzone('dbFile', 'Chọn file PDF scan', 'PDF, tối đa 20 MB, 100 trang', '.pdf,application/pdf')}</div>
      <label class="field sp-span2"><span>Tiêu đề</span><input name="title" maxlength="255" placeholder="Mặc định theo tên file"></label>
      <div class="sp-span2"><div class="sp-h">Liên kết</div><div id="dbUpLinks"></div></div>
    </div></form>
    <p class="muted-sub">${esc(DB_NOTE)}</p>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="dbUpSave" data-validate>Tải lên</button>`);
  dbLinkPicker($('#dbUpLinks'), chosen);
  spOnce('#dbUpSave', async () => {
    const file = $('#dbFile').files[0];
    if (!file) { spMsg('Chọn file PDF.'); return; }
    const fd = new FormData();
    fd.append('file', file);
    const title = $('#dbUpForm [name="title"]').value.trim();
    if (title) fd.append('title', title);
    if (chosen.length) fd.append('links', JSON.stringify(chosen.map(({ kind, id }) => ({ kind, id }))));
    const send = async () => {
    try {
      const b = await api.spendDocs.createBundle({ body: fd });
      $('#spDialog').close(); dbState.selected = b.code; dbState.q = '';
      if (link) return goPage('spend-docs');          // opened from a detail: continue in Hồ sơ chứng từ
      await renderDocsPage();
      if (!matchMedia('(min-width: 1024px)').matches) await dbOpen(b.code);
    } catch (err) { if ([413, 415, 422].includes(err.status)) uiDropzoneFail($('#dbFile'), err.message, send); else spMsg(err.message); }
    };
    return send();
  });
}

/* ---------------------------------------------------------------- detail */
const DB_NOTE = 'Bản gốc được giữ; tách có thể làm mất chữ ký số trên hoá đơn điện tử.';
const dbAmountText = (v) => (v === null || v === undefined || v === '') ? '' : Number(v).toLocaleString('vi-VN');
const dbCopy = (it) => ({ ...it, serials: [...(it.serials || [])] });
const dbBlank = (pageFrom, pageTo) => ({ category: 'other', pageFrom, pageTo, title: '', docNumber: '', issuedOn: '', vendor: '', amount: null, serials: [], confidence: 'manual', source: 'manual', file: null });

async function dbOpen(code, focus) {
  clearTimeout(dbState.timer);
  if (dbIsDirty() && !await uiConfirm('Bỏ thay đổi chưa lưu?', { okLabel: 'Bỏ thay đổi', cancelLabel: 'Tiếp tục sửa' })) return;
  const stale = spOpenToken();
  let b;
  try { await spLoadMeta(); b = await api.spendDocs.bundleDetail(code); }
  catch (err) { if (stale()) return; dbState.selected = code; spOpenFailed('#dbDetail', err); return; }
  if (stale()) return;
  dbState.selected = code;
  spRecent('docbundle', code, b.title);
  dbShow(b, focus);
  if (b.status === 'analyzing') dbPoll(code);
}

/* Re-read an analyzing bundle every 3 s; an unsaved form is never redrawn under the user. */
function dbPoll(code) {
  dbState.timer = setTimeout(() => {
    if (dbState.selected !== code || appState.view !== 'spend' || spState.sub !== 'docs') return;
    if (dbIsDirty()) dbPoll(code); else dbOpen(code);
  }, 3000);
}

function dbShow(b, focus) {
  dbState.cur = b;
  // a bundle with no items yet (just uploaded, AI off) starts as one document over every page, so the cuts have something to split
  dbState.items = b.items.length ? b.items.map(dbCopy) : [dbBlank(1, b.pageCount)];
  dbState.dirty = false;
  const ed = dbEditable(b), analyzing = b.status === 'analyzing';
  const [tone, label] = DB_STATUS[b.status] || ['na', b.status];
  // flow step 0..4 and which button carries the next action (MASTER: one primary action per pane)
  const step = analyzing ? 1 : { uploaded: 1, failed: 1, review: 2, split: b.links.length ? DB_FLOW.length : 3 }[b.status] ?? 1;      // split + linked: every step done
  const key = analyzing ? null : b.status === 'failed' ? 'retry' : ({ 1: 'save', 2: 'split', 3: 'link' })[step];
  const flow = uiFlow(DB_FLOW.map((label, i) => ({ label, state: i < step ? 'done' : i === step ? 'current' : 'todo' })), { label: 'Các bước xử lý hồ sơ' });
  const btn = (attr, text, cls = 'btn-secondary', icon = '') => ({ attr, cls, label: `${icon ? `<i data-lucide="${icon}"></i>` : ''}${text}` });
  const body = `
    ${flow}
    <div class="sp-detail-head">${spStatus(tone, label)}${uiTag(`${b.pageCount} trang`)}${b.splitAt ? `<span class="muted-sub">Tách lúc ${esc(spTime(b.splitAt))}</span>` : ''}</div>
    ${dbCanEdit() ? `<label class="field db-title"><span>Tiêu đề hồ sơ</span><input id="dbTitle" maxlength="255" value="${esc(b.title)}" placeholder="Nhà cung cấp - Opex / Capex / Dự án - Nội dung"></label>` : ''}
    ${uiNote(DB_NOTE)}
    ${analyzing ? uiLoading('AI đang phân tích — trang tự cập nhật khi xong…') : ''}
    ${b.analyzeNote ? `<p class="muted-sub">${esc(b.analyzeNote)}</p>` : ''}
    ${b.status === 'failed' ? uiNote('Phân tích bị lỗi hoặc quá thời gian. Bấm “Phân tích lại bằng AI” để chạy lại, hoặc tự chia tài liệu bằng cách bấm vạch giữa hai trang.', 'warn') : ''}
    <h3 class="sp-h">Các trang</h3>
    <p class="panel-sub">Bấm ảnh để phóng to; bấm vạch giữa hai trang để cắt hoặc nối. Màu và nhãn phía trên cho biết loại tài liệu.</p>
    <div id="dbPages"></div>
    <h3 class="sp-h">Tài liệu</h3>
    <div id="dbItems"></div>
    ${dbHistoryHtml(b)}
    <h3 class="sp-h">Liên kết</h3>
    <div id="dbLinks"></div>
    ${b.status === 'split' && b.links.some(l => l.kind === 'payment') ? '<h3 class="sp-h">Gắn vào hồ sơ đợt thanh toán</h3><div id="dbSuggest"></div>' : ''}
    ${b.status === 'split' && dbCanEdit() && b.links.some(l => l.code && ['contract', 'payment', 'opex', 'capex'].includes(l.kind)) ? '<div id="dbPending"></div>' : ''}`;
  const can = key === 'retry' ? dbCanEdit() && b.aiEnabled : !!(key && ed);
  const head = analyzing ? { state: 'Chờ AI: phân tích xong' }
    : key === 'retry' && dbCanEdit() && !b.aiEnabled ? { state: 'Chờ quản trị: Bật AI cho Hồ sơ chứng từ' }
    : spHead({ next: key && { label: DB_STEPS[key][1] }, role: 'editor', can, doneLabel: 'Đã tách và liên kết' });
  const actions = spActionsHtml({
    primary: head.primary ? btn(`id="${DB_STEPS[key][0]}"${key === 'link' ? '' : ' data-validate'}`, head.primary, 'btn-primary', key === 'link' ? 'link' : '') : '',
    state: head.state,
    secondary: [
      dbCanEdit() && key !== 'save' ? btn('id="dbSave" data-validate', 'Lưu') : '',
      ed && key !== 'split' ? btn('id="dbSplit" data-validate', b.status === 'split' ? 'Tách lại' : 'Tách') : '',
      dbCanEdit() && b.aiEnabled && ['uploaded', 'review', 'failed'].includes(b.status) && key !== 'retry' ? btn('id="dbAnalyze" data-validate', 'Phân tích bằng AI') : '',
      btn('id="dbOriginal"', 'Tải bản gốc', 'btn-ghost', 'download'),
    ],
    more: [
      dbCanEdit() && analyzing && { attr: 'id="dbCancel"', label: 'Huỷ phân tích' },
      spCan('admin') && { attr: 'id="dbDelete"', label: 'Xoá', danger: true },
    ] });
  spUrlRecord('docs', b.code);
  const host = uiPaneOrDialog('#dbDetail', esc(b.title), b.code, body, actions, undefined, 'code');
  uiListSelect('#dbList', 'dbCode', b.code, focus);
  dbDraw();
  dbLinkPicker($('#dbLinks'), dbState.links = b.links.map(l => ({ kind: l.kind, id: l.id, label: l.label })), dbLinksDirty);
  if (b.status === 'split' && b.links.some(l => l.kind === 'payment')) dbLoadSuggest(b);
  if ($('#dbPending')) dbLoadPending(b);
  if (!b.aiEnabled && ed && b.status !== 'split') $('#dbPages').insertAdjacentHTML('beforebegin', uiNote('AI chưa bật cho Hồ sơ chứng từ (Cài đặt → AI & MCP). Chia tài liệu bằng cách bấm vạch giữa hai trang.'));
  host.onclick = (e) => dbDetailClick(e, b);
  const touch = (e) => { if (!e.target.closest('#dbLinks')) dbState.dirty = true; };   // link picker has its own unsaved check
  host.onchange = touch;
  host.oninput = touch;
  spOnce('#dbOriginal', async () => { try { await api.spendDocs.downloadOriginal.download(b.code, {}, b.file.name); } catch (err) { spMsg(err.message); } });
  spOnce('#dbAnalyze', () => dbAnalyze(b));
  spOnce('#dbCancel', async () => {
    try { dbShow({ ...await api.spendDocs.cancelAnalyze(b.code), aiEnabled: b.aiEnabled }); await dbReloadList(); spMsg('Đã huỷ phân tích.', true); }
    catch (err) { spMsg(err.message); }
  });
  spOnce('#dbSave', async () => { if (await dbSave(b)) spMsg('Đã lưu.', true); });
  spOnce('#dbSplit', () => dbSplit(b));
  spOnce('#dbNextLink', () => { const k = host.querySelector('#dbLinks [data-db-kind]'); k?.scrollIntoView({ block: 'center' }); k?.focus(); });
  spOnce('#dbDelete', async () => {
    if (!await uiConfirm(`Xoá bộ hồ sơ ${b.code}, các tài liệu đã tách và ảnh thu nhỏ? Bản sao đã gắn vào hồ sơ đợt thanh toán được giữ.`, { okLabel: 'Xoá bộ hồ sơ' })) return;
    try {
      await api.spendDocs.deleteBundle(b.code);
      spCloseDialog();
      dbState.selected = null; await renderDocsPage();
    } catch (err) { spMsg(err.message); }
  });
}

/* Earlier splits (superseded items): closed by default, files still downloadable. */
function dbHistoryHtml(b) {
  const h = b.history || [];
  if (!h.length) return '';
  const lines = h.map(i => `<li>${uiTag((DB_CATS.find(c => c[0] === i.category) || [0, i.category])[1])}
      <span>Trang ${esc(i.pageFrom)}${i.pageTo !== i.pageFrom ? `–${esc(i.pageTo)}` : ''} · ${esc(i.title || '(không tiêu đề)')}</span>
      <span class="muted-sub">thay lúc ${esc(spTime(i.supersededAt))}</span>
      ${i.file ? dbFileBtns(b.code, i) : ''}</li>`).join('');
  return `<details class="db-history"><summary>Các lần tách trước (${h.length})</summary><ul class="sp-files">${lines}</ul></details>`;
}

/* Refresh the rows (status, counts, links) without redrawing the open detail pane. */
async function dbReloadList() {
  try { dbState.list = dbSort((await dbListBundles()).items); } catch (err) { return; }
  const lb = $('#dbList');
  if (lb) { lb.innerHTML = dbState.list.map(dbRow).join(''); uiListSelect('#dbList', 'dbCode', dbState.selected); }
  const old = $('#spendMount .verdict');      // the conclusion counts the same rows
  if (old) old.outerHTML = dbVerdict(dbState.list);
}

/* Thumbnails grid + item forms from dbState.items (kept in sync by dbRead before every structural edit). */
function dbDraw() {
  const b = dbState.cur, items = dbState.items, ed = dbEditable(b);
  const segOf = (n) => items.findIndex(it => it.pageFrom <= n && n <= it.pageTo);
  const url = (n, size) => api.spendDocs.pageImage.url(b.code, n, { size });
  let grid = '';
  for (let n = 1; n <= b.pageCount; n++) {
    const i = segOf(n), it = items[i], first = it && it.pageFrom === n;
    grid += `<div class="db-tile db-g${dbGroup(it && it.category)}">
        ${first ? ((lab) => `<span class="db-lab" title="${lab}">${lab}</span>`)(esc(`#${i + 1} ${(DB_CATS.find(c => c[0] === it.category) || [0, it.category])[1]}`)) : '<span class="db-lab">&nbsp;</span>'}
        <button type="button" class="db-thumb" data-db-zoom="${n}" aria-label="Phóng to trang ${n}"><img src="${esc(url(n, 's'))}" alt="Trang ${n}" loading="lazy" width="160"></button>
        <span class="db-pg">Trang ${n}</span></div>`;
    if (n < b.pageCount) {
      const cut = it && it.pageTo === n;
      grid += ed ? `<button type="button" class="db-cut${cut ? ' on' : ''}" data-db-cut="${n}" aria-pressed="${cut}" aria-label="${cut ? 'Nối' : 'Cắt giữa'} trang ${n} và ${n + 1}">${cut ? '<i data-lucide="link"></i>' : '<i data-lucide="scissors"></i>'}</button>` : `<span class="db-cut${cut ? ' on' : ''}" aria-hidden="true"></span>`;
    }
  }
  $('#dbPages').innerHTML = `<div class="db-grid">${grid}</div>`;
  const cats = (v) => DB_CATS.map(([k, l]) => uiOption(k, l, v)).join('');
  $('#dbItems').innerHTML = (ed ? '' : '<p class="muted-sub">Chỉ xem: bạn không có quyền sửa hồ sơ này.</p>') + items.map((it, i) => `<fieldset class="db-item db-g${dbGroup(it.category)}" data-i="${i}"${ed ? '' : ' disabled'}>
      <legend>#${i + 1} · Trang ${esc(it.pageFrom)}${it.pageTo !== it.pageFrom ? `–${esc(it.pageTo)}` : ''}${it.source === 'ai' ? ` ${uiTag('AI đề xuất')}` : ''}${it.source === 'ai' && it.confidence ? ` ${uiTag(`Độ tin cậy ${({ high: 'cao', medium: 'vừa', low: 'thấp' })[it.confidence] || it.confidence}`)}` : ''}</legend>
      <div class="src-grid">
        <label class="field"><span>Loại tài liệu</span><select data-f="category">${cats(it.category)}</select></label>
        <label class="field"><span>Tiêu đề</span><input data-f="title" maxlength="255" value="${esc(it.title || '')}"></label>
        <label class="field"><span>Số tài liệu</span><input data-f="docNumber" maxlength="100" value="${esc(it.docNumber || '')}"></label>
        <label class="field"><span>Ngày tài liệu</span><input data-date data-f="issuedOn" id="dbDate${i}" value="${esc(it.issuedOn || '')}"></label>
        <label class="field"><span>Nhà cung cấp</span><input data-f="vendor" maxlength="255" value="${esc(it.vendor || '')}"></label>
        <label class="field"><span>Số tiền (đ) — AI đọc, chưa đối chiếu</span><input data-f="amount" inputmode="numeric" value="${esc(dbAmountText(it.amount))}"></label>
        <label class="field sp-span2"><span>Serial (cách nhau dấu phẩy)</span><input data-f="serials" value="${esc((it.serials || []).join(', '))}"></label>
      </div>
      ${it.file ? `<div class="db-file">${dbFileBtns(b.code, it)}
        <span class="muted-sub">${esc(uiNumber((it.file.sizeBytes || 0) / 1024, 0))} KB${b.status !== 'split' ? ' · tách lại để cập nhật file' : ''}</span></div>` : ''}
    </fieldset>`).join('');
  refreshIcons();
  uiDateUpgrade($('#dbItems'));
}

/* Form values → dbState.items (before any redraw or request). */
function dbRead() {
  $$('#dbItems .db-item').forEach(fs => {
    const it = dbState.items[Number(fs.dataset.i)], f = (k) => fs.querySelector(`[data-f="${k}"]`).value.trim();
    it.category = f('category'); it.title = f('title'); it.docNumber = f('docNumber'); it.issuedOn = f('issuedOn'); it.vendor = f('vendor');
    it.amount = f('amount') || null;               // text as typed ("412.000.000"): the server parses vi-VN numbers
    it.serials = f('serials').split(',').map(s => s.trim()).filter(Boolean);
  });
}

function dbCut(n) {
  dbRead();
  const items = dbState.items, i = items.findIndex(it => it.pageFrom <= n && n <= it.pageTo);
  if (i < 0) return;
  if (items[i].pageTo === n) {                        // boundary exists → join with the next document
    items[i].pageTo = items[i + 1].pageTo; items.splice(i + 1, 1);
  } else {
    items.splice(i + 1, 0, dbBlank(n + 1, items[i].pageTo));
    items[i].pageTo = n;
  }
  dbState.dirty = true; uiMarkDirty($('#dbPages'));
  dbDraw();
}

function dbDetailClick(e, b) {
  const z = e.target.closest('[data-db-zoom]');
  if (z) {
    const n = z.dataset.dbZoom, dlg = uiDialog('dbZoom', { title: `${b.title} — trang ${n}` });
    dlg.body.innerHTML = `<img class="db-zoom" src="${esc(api.spendDocs.pageImage.url(b.code, n, { size: 'l' }))}" alt="Trang ${esc(n)}">`;
    return dlg.open();
  }
  const c = e.target.closest('[data-db-cut]');
  if (c) return dbCut(Number(c.dataset.dbCut));
}

/* Items as the server stores them; amount reduced to digits so "412.000.000" equals 412000000. */
const dbItemsPayload = (list) => list.map(it => ({ category: it.category, pageFrom: it.pageFrom, pageTo: it.pageTo, title: it.title || null, docNumber: it.docNumber || null,
  issuedOn: it.issuedOn || null, vendor: it.vendor || null, amount: it.amount, serials: it.serials || [], confidence: it.confidence, source: it.source }));
const dbItemsKey = (list) => JSON.stringify(dbItemsPayload(list).map(i => ({ ...i, amount: String(i.amount ?? '').replace(/\D/g, '') })));

async function dbSave(b) {
  dbRead();
  const title = ($('#dbTitle') || {}).value?.trim();
  if (title !== undefined && title !== dbState.cur.title) {   // first: each PUT bumps rowVersion, the next one sends the new value
    if (!title) { spMsg('Tiêu đề hồ sơ không được để trống.'); return false; }
    try {
      const r = await api.spendDocs.putTitle(b.code, { body: { title, rowVersion: dbState.cur.rowVersion } });
      dbState.cur = { ...dbState.cur, rowVersion: r.rowVersion, title: r.title };
    } catch (err) { spMsg(err.message); return false; }
  }
  const linksChanged = dbLinksDirty();
  if (linksChanged) {                                // links first: it bumps rowVersion, which the items PUT needs
    try {
      const r = await api.spendDocs.putLinks(b.code, { body: { links: dbState.links.map(({ kind, id }) => ({ kind, id })), rowVersion: dbState.cur.rowVersion } });
      dbState.cur = { ...dbState.cur, rowVersion: r.rowVersion, links: r.links };
    } catch (err) { spMsg(err.message); return false; }
  }
  if (!dbEditable(dbState.cur) || dbItemsKey(dbState.items) === dbItemsKey(dbState.cur.items)) {
    dbShow({ ...dbState.cur, aiEnabled: b.aiEnabled }); await dbReloadList(); return true;
  }
  try {
    const r = await api.spendDocs.putItems(b.code, { body: { items: dbItemsPayload(dbState.items), rowVersion: dbState.cur.rowVersion } });
    dbShow({ ...r, aiEnabled: b.aiEnabled }); await dbReloadList(); return true;
  } catch (err) {
    spMsg(linksChanged ? `Đã lưu liên kết; tài liệu chưa lưu: ${err.message}` : err.message);
    if (linksChanged) await dbReloadList();
    return false;
  }
}

async function dbSplit(b) {
  if (b.status === 'split' && !await uiConfirm('Tách lại? File con cũ được giữ trong lịch sử; bản sao đã gắn vào hồ sơ đợt thanh toán không đổi.', { okLabel: 'Tách lại' })) return;
  if (!await dbSave(b)) return;
  try {
    const r = await api.spendDocs.split(b.code, { body: { rowVersion: dbState.cur.rowVersion } });
    dbShow({ ...r, aiEnabled: b.aiEnabled }); await dbReloadList(); spMsg(r.created ? `Đã tạo ${r.created} file mới (${r.files} file hiện hành).` : 'Không có thay đổi: các file hiện hành đã khớp khoảng trang và loại.', true);
  } catch (err) { spMsg(err.message); }
}

async function dbAnalyze(b) {
  if (b.status === 'review' && dbState.items.some(it => it.source === 'ai') && !await uiConfirm('Phân tích lại sẽ thay các tài liệu AI đã đề xuất; tài liệu bạn tự thêm được giữ. Tiếp tục?', { okLabel: 'Phân tích lại' })) return;
  if (dbState.dirty && !await dbSave(b)) return;
  try { await api.spendDocs.analyze(b.code); await dbOpen(b.code); } catch (err) { spMsg(err.message); }
}

/* ---------------------------------------------------------------- payment checklist (copy + confirm, one line at a time) */
async function dbLoadSuggest(b) {
  const mount = $('#dbSuggest');
  if (!mount) return;
  const pays = b.links.filter(l => l.kind === 'payment');
  const blocks = await Promise.all(pays.map(async (l) => {
    try { return dbSuggestHtml(b, l, await api.spendDocs.paymentSuggest(b.code, { query: { payment_id: l.id } })); }
    catch (err) { return uiError(err.message); }
  }));
  mount.innerHTML = blocks.join('');
  mount.onclick = async (e) => {
    const ok = e.target.closest('[data-db-attach]');
    if (!ok) return;
    const row = ok.closest('[data-db-sug]'), documentId = Number(row.querySelector('select').value);
    if (!documentId) { spMsg('Chọn dòng hồ sơ của đợt thanh toán.'); return; }
    ok.disabled = true;
    try { await api.spendDocs.attachToPayment(b.code, { body: { itemId: Number(row.dataset.dbSug), documentId } }); spMsg('Đã gắn bản sao vào hồ sơ đợt thanh toán.', true); await dbLoadSuggest(b); }
    catch (err) { spMsg(err.message); ok.disabled = false; }
  };
}

/* Pending payments of the contracts linked to this bundle (directly, by payment, or through its Opex / Capex): one "Gắn vào đợt N" each. */
async function dbLoadPending(b) {
  const mount = $('#dbPending');
  if (!mount) return;
  try {
    // the payments endpoint ANDs its filters, so each link source is its own request (usually one)
    const codes = b.links.filter(l => l.code && ['contract', 'payment'].includes(l.kind)).map(l => l.code);
    const queries = [...(codes.length ? [{ contract: codes.join(',') }] : []),
      ...b.links.filter(l => l.code && ['opex', 'capex'].includes(l.kind)).map(l => ({ [l.kind]: l.code }))];
    const found = new Map();   // by payment id: two links can lead to the same instalment
    (await Promise.all(queries.map(q => api.spendPayments.allPayments({ query: { status: 'open', ...q } })))).forEach(r => r.items.forEach(p => found.set(p.id, p)));
    const rows = [...found.values()].filter(p => p.status === 'pending').map(p => `<li class="db-sug"><span class="db-sug-t"><b>${spRefLink(p.contractCode)} · đợt ${esc(p.seq)}</b><span class="muted-sub">${esc(p.title)}${p.reached === false ? ' · chưa đến bước thanh toán' : ''}</span></span>
        <button class="btn btn-secondary btn-sm" type="button" data-db-bulk="${esc(p.contractCode)}:${esc(p.id)}">Gắn vào đợt ${esc(p.seq)}</button></li>`);
    mount.innerHTML = rows.length ? `<h3 class="sp-h">Đợt chưa nộp hồ sơ</h3><ul class="db-sugs">${rows.join('')}</ul>` : '';
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  mount.onclick = (e) => {
    if (spHandleRef(e)) return;
    const x = e.target.closest('[data-db-bulk]');
    if (x) { const [code, id] = x.dataset.dbBulk.split(':'); payBulkDialog(code, Number(id), () => (dbState.dirty ? dbLoadPending(b) : dbOpen(b.code))); }   // attach may add a contract link + bump rowVersion
  };
}

function dbSuggestHtml(b, link, d) {
  const free = d.lines.filter(x => !x.hasFile);
  const pending = d.payment.status === 'pending';
  const rows = d.suggestions.map(s => `<li class="db-sug" data-db-sug="${esc(s.itemId)}">
      <span class="db-sug-t"><b>${esc(s.title || s.categoryLabel)}</b><span class="muted-sub">${esc(s.categoryLabel)}</span></span>
      ${pending && dbCanEdit() ? `<label class="field"><span>Dòng hồ sơ</span><select><option value="">— Chọn —</option>${free.map(x => uiOption(x.id, x.name + (x.required ? ' (bắt buộc)' : ''), s.documentId)).join('')}</select></label>
        <button class="btn btn-secondary btn-sm" type="button" data-db-attach>Xác nhận gắn</button>` : ''}</li>`).join('');
  return `<div class="db-pay"><div class="sp-h">${esc(link.label || `Đợt ${d.payment.seq}`)}</div>
    ${pending ? '<p class="muted-sub">Gợi ý theo tên loại tài liệu; bản sao chỉ được gắn khi bạn xác nhận từng dòng.</p>' : uiNote('Đợt này không còn ở trạng thái chờ hồ sơ nên không gắn thêm được.')}
    ${rows ? `<ul class="db-sugs">${rows}</ul>` : '<p class="muted-sub">Chưa có tài liệu đã tách.</p>'}</div>`;
}

/* ---------------------------------------------------------------- block on project / contract / payment / Capex details */
function dbLinkedBlock(kind, id) {
  return `<h3 class="sp-h">Hồ sơ chứng từ</h3><div class="db-linked" data-db-kind="${esc(kind)}" data-db-id="${esc(id)}">${uiLoading('Đang tải…')}</div>`;
}

/* root: an element or a NodeList; a block already filled is not loaded twice. */
async function dbHydrate(root) {
  const roots = root instanceof Element ? [root] : [...root];
  await Promise.all(roots.flatMap(r => [...r.querySelectorAll('.db-linked:not([data-db-done])')]).map(async (el) => {
    el.dataset.dbDone = '1';
    try {
      const list = (await api.spendDocs.listBundles({ query: { [DB_QUERY[el.dataset.dbKind]]: el.dataset.dbId, limit: 10 } })).items;
      const bundles = await Promise.all(list.map(x => api.spendDocs.bundleDetail(x.code)));
      el.innerHTML = bundles.map(b => `<div class="db-linked-b"><button class="btn btn-ghost btn-sm sp-link" type="button" data-db-goto="${esc(b.code)}">${esc(b.code)}</button>
          ${esc(b.title)} ${spStatus(...(DB_STATUS[b.status] || ['na', b.status]))}
          <ul class="sp-files">${b.items.filter(i => i.file).map(i => `<li>${uiTag((DB_CATS.find(c => c[0] === i.category) || [0, i.category])[1])}
            ${dbFileBtns(b.code, i, i.title || i.file.name)}</li>`).join('')
            || '<li class="muted-sub">Chưa tách thành file.</li>'}</ul></div>`).join('') || '<p class="muted-sub">Chưa có hồ sơ chứng từ liên kết.</p>';
    } catch (err) { el.innerHTML = uiError(err.message); }
  }));
}
