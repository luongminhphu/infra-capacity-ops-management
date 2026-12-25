/* =========================================================
   Chi phí & Hợp đồng IT — Tờ trình (Mẫu A / B) và cấu hình AI, mẫu, người ký.
   The document is built by the backend from the uploaded template
   (spend/proposal_doc.py); AI writing is optional (spend/ai.py).
   ========================================================= */

const ppState = { list: null, selected: null, bound: false, error: null, ai: null, templates: null };
const PP_STATUS = { draft: ['na', 'Nháp'], submitted: ['warn', 'Đã trình'], approved: ['ok', 'Đã duyệt'], rejected: ['crit', 'Không duyệt'] };
/* Next step by proposal status (role who does it, label); approved → only "Tạo hợp đồng" while a contract can still be made. */
const PP_STEPS = { gen: ['editor', 'Soạn file (chỉ dữ liệu)'], submit: ['editor', 'Đánh dấu đã trình'], approve: ['approver', 'Duyệt'], reopen: ['editor', 'Mở lại để sửa'], contract: ['editor', 'Tạo hợp đồng'] };
const ppKey = (p) => `${p.code} ${p.subject} ${p.capexCode || ''}`.toLowerCase();   // text the search box matches
const ppStepKey = (p, canCreate) => ({ draft: p.file ? 'submit' : 'gen', submitted: 'approve', rejected: 'reopen', approved: canCreate ? 'contract' : null })[p.status] || null;
const PP_ORDER = ['submitted', 'draft', 'rejected', 'approved'];      // needs a person first, as the verdict says
const PP_KIND = { A: 'Mẫu A — trình Tổng Giám Đốc', B: 'Mẫu B — trình Ban Mua sắm / COO' };
const PP_SECTION_KIND = { editable: ['ok', 'Soạn nội dung'], locked: ['na', 'Giữ nguyên'], opinion: ['na', 'Để trống'], approval: ['warn', 'Bảng ký'], title: ['na', 'Tiêu đề phụ lục'] };

async function ppLoadCommon() {
  try { [ppState.ai, ppState.templates] = await Promise.all([api.spendProposals.getAi(), api.spendProposals.listTemplates()]); }
  catch (err) { ppState.ai = ppState.ai || { enabled: false }; ppState.templates = ppState.templates || []; }
}

async function ppLoad() {
  try { ppState.list = await api.spendProposals.listProposals(); ppState.error = null; }
  catch (err) { ppState.error = err.message; ppState.list = []; }
}

async function renderProposalsPage() {
  await ppLoad();
  await ppLoadCommon();
  ppRender();
  ppBind();      // before the auto-open: a row that fails to draw must not leave the list dead
  await ppShow();
}

/* Tờ trình as list → detail (pages/danh-sach.md): grouped by status; the detail opens beside the list on wide screens,
   in the dialog otherwise. Same pattern as Hợp đồng (spend_contract.js). */
function ppRender() {
  if (ppState.error) { $('#spendMount').innerHTML = `<div class="panel">${uiError(ppState.error)}</div>`; return; }      // a failed load is not an empty register
  const list = ppState.list || [];
  const row = (p) => {
    const [tone, label] = PP_STATUS[p.status] || ['na', p.statusLabel];
    const link = p.capexCode ? `Capex ${p.capexCode}` : (p.opexCount ? `${p.opexCount} khoản Opex` : '');
    return `<li class="sp-li" role="option" id="pp-opt-${esc(p.code)}" data-pp-code="${esc(p.code)}" data-pp-q="${esc(ppKey(p))}" aria-selected="${p.code === ppState.selected}">
      <span class="hm-lv lv-${esc(tone)}" aria-hidden="true"></span>
      <span class="sp-li-t">${esc(p.subject)}</span>
      <span class="sp-li-r"><b>${esc(label)}</b>${esc(spTime(p.updatedAt))}</span>
      <span class="sp-li-m">${esc(p.code)} · Mẫu ${esc(p.kind)}${link ? ` · ${esc(link)}` : ''}</span>
      <span class="sp-li-s">${p.hasFile ? (p.aiProvider === 'anthropic' ? 'AI soạn' : 'Điền theo mẫu') : 'Chưa soạn file'}${p.quoteCode ? ` · So sánh ${esc(p.quoteCode)}` : ''}</span>
      <span class="sr-only">${esc(label)}</span></li>`;
  };
  const groups = PP_ORDER.map(k => {
    const g = list.filter(p => p.status === k);
    return g.length ? `<li class="hm-group" role="presentation"><span>${esc(PP_STATUS[k][1])}</span><span>${g.length}</span></li>${g.map(row).join('')}` : '';
  }).join('');
  const noTpl = !ppState.templates.some(t => t.active);
  const newBtn = spCan('editor') ? `<button class="btn btn-primary btn-sm" type="button" data-pp-new ${noTpl ? 'disabled title="Chưa có mẫu tờ trình đang dùng — thêm mẫu ở Cài đặt"' : ''}><i data-lucide="plus"></i>Soạn tờ trình</button>` : '';
  const importBtn = spCan('approver') ? '<button class="btn btn-secondary btn-sm" type="button" data-pp-import title="Nhập tờ trình đã duyệt từ bản PDF đã ký"><i data-lucide="upload"></i>Nhập tờ trình đã duyệt</button>' : '';
  $('#spendMount').innerHTML = `
    ${ppVerdict(list)}
    ${noTpl ? `<div class="insight-box">Chưa có mẫu tờ trình. ${spCan('admin') ? `Tải Mẫu A / Mẫu B (.docx) ở ${navLink('set-spend', 'inline-link', 'Cài đặt → Chi phí &amp; nhắc hạn')}, mục Tờ trình &amp; AI.` : 'Quản trị viên tải Mẫu A / Mẫu B (.docx) trong Cài đặt.'}</div>` : ''}
    <h2 class="sr-only">Danh sách tờ trình</h2>
    <section class="hm-split panel sp-split" aria-label="Danh sách tờ trình">
      <div class="hm-list">
        ${spToolbar('', uiInfo(`Tờ trình soạn từ mẫu .docx của công ty cho một dự án Capex hoặc một / nhiều khoản Opex. ${ppState.ai.enabled ? 'AI đang bật: nội dung từng mục được soạn sẵn để bạn chỉnh tiếp.' : 'AI đang tắt: file chỉ điền các trường dữ liệu và bảng chi phí.'}`, 'Tờ trình') + importBtn + newBtn)}
        ${spSearchRow('ppQ', 'data-pp-q-input placeholder="Mã, tiêu đề, mã khoản…"', uiXlsxButton('data-pp-xlsx'))}
        ${groups ? `<ul class="hm-rows" id="ppList" role="listbox" tabindex="0" aria-label="Tờ trình, nhóm theo trạng thái">${groups}</ul>`
          : uiEmpty('Chưa có tờ trình. Tờ trình soạn từ một dự án Capex, khoản Opex hoặc gói so sánh báo giá.',
            spCan('editor') && !noTpl ? '' : '<a class="btn btn-secondary btn-sm" href="#/procure/quotes">Mở So sánh báo giá</a>')}
        <div class="hm-hint"><span>${list.length} tờ trình</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>
      </div>
      <div class="hm-detail sp-detail" id="ppDetail" aria-live="polite" aria-labelledby="spPaneTitle">${list.length ? uiNote('Đang mở…') : uiEmpty('Chưa có tờ trình để chọn.')}</div>
    </section>`;
  refreshIcons();
}

/* Waiting for approval leads, then drafts not submitted yet; counted over the whole list, not the search. */
function ppVerdict(list) {
  const wait = list.filter(p => p.status === 'submitted'), drafts = list.filter(p => p.status === 'draft'), label = 'Kết luận tờ trình';
  const meta = `${list.length} tờ trình`, more = (n) => n ? [`${n} bản nháp chưa trình.`] : [];
  const named = (p) => `${spRecLink('procure/proposals', p.code)} ${esc(p.subject)}`;
  if (wait.length) return spLinkVerdict('warn', meta, `Duyệt ${esc(wait.length)} tờ trình đang chờ: ${named(wait[0])}.`, more(drafts.length), label, '', 'Chờ duyệt');
  if (drafts.length) return spLinkVerdict('warn', meta, `Trình ${esc(drafts.length)} tờ trình còn nháp: ${named(drafts[0])}.`, [], label, '', 'Chưa trình');
  return list.length ? uiVerdict('ok', meta, 'Không tờ trình nào chờ xử lý.', [], label) : uiVerdict('info', meta, 'Chưa có tờ trình.', [], label);
}

/* Render the list and open the selected (or first) tờ trình in the pane. */
async function ppShow() {
  const order = PP_ORDER.flatMap(k => (ppState.list || []).filter(p => p.status === k).map(p => p.code));   // list order = group order
  await uiShowFirst(order, ppState.selected, ppOpenDetail);
}

function ppExport(btn) {
  const q = ($('#ppQ').value || '').trim().toLowerCase();       // the list hides rows client-side: filter the same way
  const list = PP_ORDER.flatMap(k => (ppState.list || []).filter(p => p.status === k && (!q || ppKey(p).includes(q))));
  return uiExportList({ btn, filename: 'ICO_To_trinh', title: 'Tờ trình',
    cols: [{ key: 'code', label: 'Mã' }, { key: 'subject', label: 'Tiêu đề' }, { key: 'status', label: 'Trạng thái' }, { key: 'kind', label: 'Mẫu' }, { key: 'link', label: 'Khoản / dự án' },
      { key: 'quote', label: 'So sánh báo giá' }, { key: 'file', label: 'File' }, { key: 'updated', label: 'Cập nhật' }],
    rows: list.map(p => ({ code: p.code, subject: p.subject, status: (PP_STATUS[p.status] || ['', p.statusLabel])[1], kind: `Mẫu ${p.kind}`,
      link: p.capexCode ? `Capex ${p.capexCode}` : (p.opexCount ? `${p.opexCount} khoản Opex` : ''), quote: p.quoteCode || '',
      file: p.hasFile ? (p.aiProvider === 'anthropic' ? 'AI soạn' : 'Điền theo mẫu') : 'Chưa soạn file', updated: spTime(p.updatedAt) })),
    notes: [['Tìm', q]] });
}
function ppBind() {
  if (ppState.bound) return;
  ppState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('click', (e) => {
    if (!(appState.view === 'spend' && spState.sub === 'proposals')) return;
    const xb = e.target.closest('[data-pp-xlsx]');
    if (xb) return ppExport(xb);
    const row = e.target.closest('[data-pp-code]');
    if (row) return ppOpenDetail(row.dataset.ppCode);
    if (e.target.closest('[data-pp-import]')) return ppOpenImport();
    if (e.target.closest('[data-pp-new]')) return ppOpenCreate();
  });
  mount.addEventListener('input', (e) => {
    const box = e.target.closest('[data-pp-q-input]');
    if (!box) return;
    const q = box.value.trim().toLowerCase();
    let shown = 0, head = null, n = 0;
    const flush = () => { if (head) { head.hidden = !n; shown += n; } };
    $('#ppList').querySelectorAll(':scope > li').forEach(li => {
      if (li.classList.contains('hm-group')) { flush(); head = li; n = 0; return; }
      li.hidden = !!q && !li.dataset.ppQ.includes(q);
      if (!li.hidden) n++;
    });
    flush();
  });
  mount.addEventListener('keydown', (e) => {
    if (!(appState.view === 'spend' && spState.sub === 'proposals') || !e.target.closest('#ppList')) return;
    uiListKeys(e, 'ppCode', ppState.selected, (code, focus) => ppOpenDetail(code, null, focus));
  });
}

async function ppRefresh() { if (appState.view === 'spend' && spState.sub === 'proposals') { await ppLoad(); ppRender(); } }

/* ---------- Create ---------- */
async function ppOpenCreate(prefill) {
  await spLoadMeta();
  await ppLoadCommon();
  const pre = prefill || {};
  let opex = [], capexList = [];
  try { [opex, capexList] = await Promise.all([api.spend.listOpex({ query: { status: 'all', size: 200 } }), api.spendCapex.listProjects()]); opex = opex.items; }
  catch (err) { /* suggestions only */ }
  const tplOpts = (kind) => ppState.templates.filter(t => t.active && t.kind === kind).map(t => uiOption(t.id, t.name, '')).join('');
  const linkKind = pre.capexCode ? 'capex' : 'opex';
  const body = `<form id="ppForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field"><span>Loại mẫu</span><select required name="kind">${uiOption('A', PP_KIND.A, pre.kind || 'A')}${uiOption('B', PP_KIND.B, pre.kind)}</select></label>
      <label class="field"><span>Mẫu</span><select required name="templateId" id="ppTpl">${tplOpts(pre.kind || 'A')}</select></label>
      <label class="field sp-span2"><span>Về việc</span><input required name="subject" maxlength="255" value="${esc(pre.subject || '')}" placeholder="Vd: Gia hạn bảo hành 04 máy chủ Dell R750 cụm PROD năm 2027"></label>
      <label class="field"><span>Đề xuất bởi</span><input name="department" maxlength="128" value="${esc(spState.meta.settings.proposalDepartment || '')}"></label>
      <label class="field"><span>Gắn với</span><select required name="linkKind" id="ppLinkKind">${uiOption('opex', 'Khoản Opex', linkKind)}${uiOption('capex', 'Dự án Capex', linkKind)}</select></label>
      <div class="sp-span2 pp-opex">${spCheckList('opexCodes', 'Khoản Opex', opex.map(o => ({ value: o.code, label: `${o.code} — ${o.title}`, amount: o.amountGross })), pre.opexCodes || [])}</div>
      <label class="field sp-span2 pp-capex"><span>Dự án Capex</span><select name="capexCode">${uiOption('', '— Chọn —', pre.capexCode || '')}${capexList.map(c => uiOption(c.code, `${c.code} — ${c.name}`, pre.capexCode)).join('')}</select></label>
      <label class="field sp-span2"><span>Bối cảnh, lý do, phương án đã cân nhắc (AI dùng để viết)</span><textarea name="contextNote" rows="5" maxlength="8000" placeholder="Vd: thiết bị hết bảo hành 31/12/2026, đang chạy hệ thống giao dịch; đã hỏi giá 2 nhà cung cấp…"></textarea></label>
    </div>
    <p class="panel-sub">${ppState.ai.enabled ? 'Khi bấm “Soạn bằng AI”, dữ liệu các khoản đã chọn và phần bối cảnh được gửi tới Anthropic. Không ghi mật khẩu hay thông tin cá nhân vào bối cảnh.' : 'AI đang tắt: chỉ điền các trường dữ liệu vào mẫu.'}</p></form>`;
  uiPanelDialog('Soạn tờ trình', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="ppCreate" data-validate>Tạo</button>`);
  const form = $('#ppForm');
  spCheckBind(form);
  const sync = () => {
    const k = form.linkKind.value;
    form.querySelector('.pp-opex').classList.toggle('hidden', k !== 'opex');
    form.querySelector('.pp-capex').classList.toggle('hidden', k !== 'capex');
  };
  form.linkKind.onchange = sync; sync();
  form.kind.onchange = () => { $('#ppTpl').innerHTML = tplOpts(form.kind.value) || '<option value="">(chưa có mẫu loại này)</option>'; };
  spOnce('#ppCreate', async () => {
    const payload = { kind: form.kind.value, templateId: Number(form.templateId.value) || null, subject: form.subject.value.trim(),
      department: form.department.value.trim(), contextNote: form.contextNote.value };
    if (form.linkKind.value === 'capex') payload.capexCode = form.capexCode.value;
    else payload.opexCodes = spCheckValues(form, 'opexCodes');
    try { const p = await api.spendProposals.createProposal({ body: payload }); $('#spDialog').close(); ppState.selected = p.code; await ppRefresh(); ppOpenDetail(p.code); }
    catch (err) { spMsg(err.message); }
  });
}

/* ---------- Import an approved tờ trình from its signed PDF (old data; approver) ---------- */
async function ppOpenImport(prefill) {
  await spLoadMeta();
  const lists = await spCodeLists();
  const pre = prefill || {};
  const body = `<form id="ppImpForm" class="sp-form" novalidate><div class="src-grid">
      <div class="field sp-span2"><span class="field-label">File PDF đã ký *</span>${uiDropzone('ppImpFile', 'Chọn file .pdf', 'Bản quét tờ trình đã duyệt', '.pdf')}</div>
      <label class="field"><span>Loại mẫu</span><select required name="kind">${uiOption('A', PP_KIND.A, pre.kind || 'A')}${uiOption('B', PP_KIND.B, pre.kind)}</select></label>
      <label class="field"><span>Ngày duyệt</span><input required data-date name="approvedAt" id="ppImpAt"></label>
      <label class="field sp-span2"><span>Về việc</span><input required name="subject" maxlength="255" value="${esc(pre.subject || '')}"></label>
      ${spCodePicker({ id: 'ppImpOpex', name: 'opexCodes', label: 'Khoản Opex', options: lists.opex, multiple: true, value: pre.opexCodes })}
      ${spCodePicker({ id: 'ppImpCapex', name: 'capexCode', label: 'Dự án Capex', options: lists.capex, value: pre.capexCode })}
    </div>
    <p class="panel-sub">Tờ trình được ghi là đã duyệt, gắn với khoản Opex hoặc dự án Capex; chỉ chọn một trong hai.</p></form>`;
  uiPanelDialog('Nhập tờ trình đã duyệt', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="ppImpSave" data-validate>Nhập</button>`);
  spCodeInit($('#ppImpForm'));
  spOnce('#ppImpSave', async () => {
    const f = $('#ppImpFile').files[0], form = $('#ppImpForm');
    if (!f) return spMsg('Chọn file PDF.');
    if (!form.approvedAt.value) return spMsg('Nhập ngày duyệt.');
    const fd = new FormData(form);
    fd.set('file', f);
    ['opexCodes', 'capexCode'].forEach(k => { if (!String(fd.get(k) || '').trim()) fd.delete(k); });
    try { const p = await api.spendProposals.importApproved({ body: fd }); $('#spDialog').close(); ppState.selected = p.code; await ppRefresh(); ppOpenDetail(p.code, 'Đã nhập tờ trình đã duyệt.'); }
    catch (err) {      // the server names the unknown code, not the field: put it on its box
      if (/dự án Capex/i.test(err.message)) err.field = 'capexCode';
      spMsg(err, false, null, { form });
    }
  });
}

/* ---------- Detail ---------- */
async function ppOpenDetail(code, note, focus) {
  const stale = spOpenToken();
  let p;
  try { await spLoadMeta(); await ppLoadCommon(); p = await api.spendProposals.getProposal(code); }
  catch (err) { if (!stale()) spOpenFailed('#ppDetail', err); return; }
  if (stale()) return;
  try { ppDrawDetail(p, note, focus); }
  catch (err) {      // one broken record shows an error card; the list stays usable
    console.error(err);
    ppState.selected = p.code;
    spOpenFailed('#ppDetail', new Error(`Không hiển thị được ${p.code}. Chọn tờ trình khác hoặc báo quản trị viên.`));
  }
}

function ppDrawDetail(p, note, focus) {
  spRecent('proposal', p.code, p.subject);
  const draft = p.status === 'draft';
  const dl = (label, value) => `<div class="sp-dl-item"><dt>${label}</dt><dd>${value}</dd></div>`;
  const linked = p.capex
    ? `Capex ${spRefLink(p.capex.code)}<span class="muted-sub">${esc(p.capex.name)}</span>${spCapexAssetsLine(p.capexAssets)}`
    : `<ul class="sp-files">${p.opex.map(o => `<li>${spRefLink(o.code)} ${esc(o.title)} <span class="muted-sub sr-inline">${esc(spMoney(o.amountGross))}</span></li>`).join('')}</ul>`
  const linkedQuote = p.quote ? `<p>So sánh báo giá <b>${esc(p.quote.code)}</b> — ${esc(p.quote.title)}</p>` : '';
  const contracts = p.contracts.length ? `<ul class="sp-files">${p.contracts.map(c => `<li>${spRefLink(c.code)} ${esc(c.title)}
      ${spCan('editor') ? `<button class="btn btn-ghost btn-sm btn-danger" type="button" data-pp-unlink="${esc(c.code)}">Bỏ liên kết</button>` : ''}</li>`).join('')}</ul>` : '<p class="muted-sub">Chưa gắn hợp đồng.</p>';
  const file = p.file
    ? `<a href="${esc(api.spend.downloadFile.url(p.file.id))}" download>${esc(p.file.name)}</a><span class="muted-sub">${p.imported ? 'Bản PDF đã ký' : `${p.aiProvider === 'anthropic' ? `AI (${esc(p.aiModel || '')})` : 'Điền theo mẫu'} · ${esc(p.generatedBy || '')} · ${esc(spTime(p.generatedAt))}`}</span>`
    : '<span class="muted-sub">Chưa soạn file.</span>';
  // Approved, one Opex / one Capex, no contract yet (p.canCreateContract): the backend fills vendor / value from the chosen quote
  const line = p.capex ? { kind: 'capex', code: p.capex.code, title: p.capex.name } : p.opex.length === 1 ? { kind: 'opex', code: p.opex[0].code, title: p.opex[0].title } : null;
  const canCreate = p.canCreateContract && line;
  const edit = draft && spCan('editor') ? `<details class="sp-history"><summary>Sửa nội dung yêu cầu</summary>
      <div class="src-grid">
        <label class="field sp-span2"><span>Về việc</span><input required type="text" id="ppSubject" maxlength="255" value="${esc(p.subject)}"></label>
        <label class="field"><span>Đề xuất bởi</span><input type="text" id="ppDept" maxlength="128" value="${esc(p.department || '')}"></label>
        <label class="field sp-span2"><span>Bối cảnh (AI dùng để viết)</span><textarea id="ppNote" rows="4" maxlength="8000">${esc(p.contextNote || '')}</textarea></label>
      </div><button class="btn btn-secondary btn-sm" type="button" id="ppSaveEdit" data-validate>Lưu</button></details>` : '';
  const body = `
    <div class="sp-detail-head">${spStatus(...(PP_STATUS[p.status] || ['na', p.statusLabel]))} ${uiTag(p.kindLabel)}${p.imported ? ` ${uiTag('Nhập từ PDF')}` : ''}</div>
    <dl class="sp-dl">
      ${dl('Về việc', esc(p.subject))}
      ${dl('Đề xuất bởi', esc(p.department || '—'))}
      ${dl('Mẫu', `${esc(p.template ? p.template.name : '—')}${p.template && !p.template.active ? ' ' + uiPill('na', 'Đã tắt') : ''}`)}
      ${dl('File tờ trình', file)}
      ${dl('Tạo', `${esc(p.createdBy)} · ${esc(spTime(p.createdAt))}`)}
      ${p.approvedAt ? dl('Duyệt', `${esc(p.approvedBy || '')} · ${spDate(p.approvedAt)}`) : ''}
    </dl>
    ${p.rejectReason ? uiNote(`${p.status === 'rejected' ? 'Lý do không duyệt' : 'Lần trước không duyệt vì'}: ${p.rejectReason}`, 'warn') : ''}
    ${p.contextNote ? `<p class="sp-desc">${esc(p.contextNote)}</p>` : ''}
    <h3 class="sp-h">Gắn với</h3>${linkedQuote}${p.capex || p.opex.length ? linked : ""}
    <h3 class="sp-h">Hợp đồng liên quan</h3>${contracts}
    ${spCan('editor') ? `<div class="sp-inline cp-inline">${spCodePicker({ id: 'ppContract', name: 'contractCode', label: 'Hợp đồng', options: [] })}<button class="btn btn-secondary btn-sm" type="button" id="ppLink">Gắn hợp đồng</button></div>` : ''}
    ${edit}`;
  const key = ppStepKey(p, canCreate), [role, label] = key ? PP_STEPS[key] : [];
  const head = spHead({ next: key && { label: key === 'gen' && ppState.ai.enabled ? 'Soạn bằng AI' : label }, role, doneLabel: (PP_STATUS[p.status] || ['', p.statusLabel])[1] });
  const attr = { gen: `data-pp-gen="${ppState.ai.enabled ? 1 : 0}"`, contract: 'id="ppCreateContract"' }[key] || `data-pp-cmd="${key}"`;
  const gens = draft && spCan('editor') ? [...(ppState.ai.enabled ? [['1', p.file ? 'Soạn lại bằng AI' : 'Soạn bằng AI']] : []),
    ['0', p.file ? 'Soạn lại file (chỉ dữ liệu)' : 'Soạn file (chỉ dữ liệu)']] : [];
  const genBtn = ([g, text]) => ({ ...spBtn(`data-pp-gen="${g}"`, text), after: g === '0' ? uiInfo('Chỉ điền các trường dữ liệu và bảng chi phí vào mẫu .docx, không nhờ AI viết nội dung. Bạn tự chỉnh phần lời văn trong file.', 'Soạn file chỉ dữ liệu') : '' });
  const actions = spActionsHtml({
    primary: head.primary ? spBtn(attr, head.primary, 'btn-primary') : '',
    state: head.state,
    secondary: [
      p.status === 'submitted' && spCan('approver') ? spBtn('data-pp-cmd="reject"', 'Không duyệt') : '',
      ...gens.slice(key === 'gen' ? 1 : 0).map(genBtn),
    ],
    more: [spCan('admin') && (p.status !== 'approved' || p.imported) && { attr: 'id="ppDelete"', label: 'Xoá', danger: true }] });
  ppState.selected = p.code;
  spUrlRecord('proposals', p.code);
  const host = uiPaneOrDialog('#ppDetail', esc(p.subject), p.code, body, actions, undefined, 'code');
  uiListSelect('#ppList', 'ppCode', p.code, focus);
  if (note) spMsg(note, true);      // same confirmation line (and focus) as every other saved action
  const reopen = async (msg) => { await ppRefresh(); await ppOpenDetail(p.code, msg); };
  host.onclick = spHandleRef;
  spOnce('#ppCreateContract', () => ctOpenCreate({ ...line, title: `Hợp đồng ${line.title}`.slice(0, 255), proposalCode: p.code }));
  host.querySelectorAll('[data-pp-gen]').forEach(b => b.onclick = async () => {
    const useAi = b.dataset.ppGen === '1';
    host.querySelectorAll('[data-pp-gen]').forEach(x => { x.disabled = true; });
    spMsg(useAi ? 'AI đang soạn nội dung theo mẫu — có thể mất 1–2 phút…' : 'Đang tạo file…', true);
    try {
      const r = await api.spendProposals.generate(p.code, { body: { useAi } });
      await reopen(r.warning || (useAi ? 'AI đã soạn xong — tải file về để kiểm tra và chỉnh tiếp trước khi trình.' : 'Đã tạo file.'));
    } catch (err) { spMsg(err.message); host.querySelectorAll('[data-pp-gen]').forEach(x => { x.disabled = false; }); }
  });
  host.querySelectorAll('[data-pp-cmd]').forEach(b => b.onclick = async () => {
    const cmd = b.dataset.ppCmd;
    const sum = p.opex.reduce((s, o) => s + (Number(o.amountGross) || 0), 0);
    if (cmd === 'approve' && !await uiConfirm(`Duyệt tờ trình ${p.code} “${p.subject}”${sum ? `, gắn ${uiNumber(p.opex.length)} khoản Opex tổng ${spMoney(sum)} sau VAT` : ''}${p.capex?.amountGross ? `, dự án ${p.capex.code} ${spMoney(p.capex.amountGross)} sau VAT` : ''}? Không tạo khoản mới. Tên bạn và ngày duyệt được ghi lại, không hoàn tác được.`, { okLabel: 'Duyệt', danger: false })) return;
    let reason = null;
    if (cmd === 'reject') {
      reason = await uiPrompt('Lý do không duyệt', '', { title: `Không duyệt tờ trình ${p.code}`, note: `“${p.subject}”. Người lập thấy lý do này, mở lại để sửa rồi trình lại từ đầu.`, okLabel: 'Không duyệt',
        multiline: true, maxLength: 500, required: 'Ghi lý do để người lập biết cần sửa gì.' });
      if (reason === null) return;
    }
    try { await api.spendProposals.changeStatus(p.code, cmd, { body: reason === null ? {} : { reason } }); await reopen({ submit: 'Đã đánh dấu đã trình.', approve: 'Đã duyệt tờ trình.', reject: 'Đã ghi không duyệt.', reopen: 'Đã mở lại để sửa.' }[cmd]); }
    catch (err) { spMsg(err.message); }
  });
  host.querySelectorAll('[data-pp-unlink]').forEach(b => b.onclick = async () => {
    try { await api.spendProposals.unlinkContract(p.code, b.dataset.ppUnlink); await reopen(); }
    catch (err) { spMsg(err.message); }
  });
  if ($('#ppContract')) api.spendContracts.listContracts().then(list => spCodeFill(host, list.map(c => ({ code: c.code, title: c.title, status: c.statusLabel })))).catch(() => {});
  spOnce('#ppLink', async () => {
    try { await api.spendProposals.linkContract(p.code, { body: { contractCode: $('#ppContract').value } }); await reopen(); }
    catch (err) { spMsg(err.message); }
  });
  spOnce('#ppSaveEdit', async () => {
    try { await api.spendProposals.updateProposal(p.code, { body: { subject: $('#ppSubject').value, department: $('#ppDept').value, contextNote: $('#ppNote').value } }); await reopen('Đã lưu — bấm soạn lại để cập nhật file.'); }
    catch (err) { spMsg(err.message); }
  });
  spOnce('#ppDelete', async () => {
    if (!await uiConfirm(`Xoá ${p.code} và file tờ trình? Thao tác được ghi nhật ký.`, { okLabel: 'Xoá tờ trình' })) return;
    try {
      await api.spendProposals.deleteProposal(p.code);
      spCloseDialog();
      ppState.selected = null; await ppRefresh(); await ppShow();
    }
    catch (err) { spMsg(err.message); }
  });
}

/* =========================================================
   Cài đặt → Tờ trình (admin)
   ========================================================= */
async function ppRenderAdmin(mount) {
  let aiCfg, templates, recipients;
  try {
    [aiCfg, templates, recipients] = await Promise.all([api.spendProposals.getAi(), api.spendProposals.listTemplates(), api.spendProposals.listRecipients()]);
  } catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  const tplRows = templates.map(t => `<tr>
      <td><b>${esc(t.name)}</b><span class="muted-sub">${esc(t.kindLabel)}</span></td>
      <td class="wrap">${t.outline.sections.map(s => `${spFinTag(...(PP_SECTION_KIND[s.kind] || ['na', s.kind]))} ${esc(s.heading)}`).join('<br>')}</td>
      <td><a href="${esc(api.spend.downloadFile.url(t.fileId))}" download>Tải mẫu</a><span class="muted-sub">${esc(t.uploadedBy)} · ${esc(spTime(t.uploadedAt))}</span></td>
      <td><label class="switch" title="Dùng mẫu này"><input type="checkbox" role="switch" data-tpl-active="${esc(t.id)}" ${t.active ? 'checked' : ''} aria-label="Dùng ${esc(t.name)}"><span class="slider"></span></label></td>
      <td>${t.usedBy ? `<span class="muted-sub">${esc(t.usedBy)} tờ trình</span>` : `<button class="btn btn-ghost btn-sm btn-danger" type="button" data-tpl-del="${esc(t.id)}">Xoá</button>`}</td></tr>`).join('');
  const recEditor = (kind) => {
    const items = recipients.items.filter(r => r.kind === kind);
    return `<div class="pp-rec" data-rec-kind="${kind}"><h5 class="pp-rec-title">${esc(PP_KIND[kind])}</h5>
      <div class="pp-rec-rows">${(items.length ? items : [{}]).map(r => ppRecRow(recipients.roles, r)).join('')}</div>
      <div class="sim-actions"><button class="btn btn-ghost btn-sm" type="button" data-rec-add="${kind}"><i data-lucide="plus"></i>Thêm người</button>
        <button class="btn btn-secondary btn-sm" type="button" data-rec-save="${kind}">Lưu người ký ${kind}</button></div></div>`;
  };
  mount.innerHTML = `
    <h3 class="sp-h">Tờ trình &amp; AI <span class="badge-admin">Admin</span></h3>
    <div class="sp-settings-grid">
      <div>
        <h4 class="pp-rec-title">AI soạn tờ trình</h4>
        <p class="panel-sub">Trạng thái: <b>${aiCfg.enabled ? 'AI đang bật' : 'AI đang tắt'}</b>. Cấu hình nhà cung cấp, API key, công tắc từng tác vụ và hạn mức chi phí nằm ở
          <a href="#/settings/ai" data-nav-link="set-ai">Cài đặt → AI &amp; MCP</a> (dùng chung cho mọi tính năng AI).</p>
      </div>
      <div>
        <h4 class="pp-rec-title">Tải mẫu tờ trình (.docx)</h4>
        <div class="settings-form">
          <label class="field"><span>Loại</span><select id="tplKind">${uiOption('A', PP_KIND.A, 'A')}${uiOption('B', PP_KIND.B, '')}</select></label>
          <label class="field"><span>Tên mẫu</span><input type="text" id="tplName" maxlength="128" placeholder="Vd: Mẫu A — trình TGĐ 2026"></label>
          <div class="field sp-span2"><span class="field-label">File mẫu</span>${uiDropzone('tplFile', 'Chọn file .docx', 'Word (.docx)', '.docx')}</div>
        </div>
        <p class="panel-sub">Mẫu cần các tiêu đề mục đánh số (1., 2., …) như tờ trình hiện có; phụ lục bắt đầu bằng “Phụ lục …”. Hệ thống tự nhận mục nào soạn nội dung, mục nào giữ nguyên (xung đột lợi ích), mục để trống (Ý kiến …) và bảng ký.</p>
        <div class="sim-actions"><button class="btn btn-primary btn-sm" type="button" id="tplUpload" data-validate>Tải mẫu lên</button></div>
      </div>
    </div>
    <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Mẫu</th><th>Các mục nhận diện được</th><th>File</th><th>Dùng</th><th></th></tr></thead>
      <tbody>${tplRows || uiEmptyRow(5, 'Chưa có mẫu.')}</tbody></table></div>
    <h4 class="pp-rec-title">Người ký / người nhận theo loại mẫu</h4>
    <p class="panel-sub">Điền vào bảng ký theo đúng thứ tự vai trò trong mẫu; người “Phê duyệt” đầu tiên được ghi vào “Trình đến” và “Kính gửi”. Để trống thì giữ nguyên tên trong mẫu.</p>
    <div class="sp-settings-grid">${recEditor('A')}${recEditor('B')}</div>`;
  refreshIcons();
  const rerender = () => ppRenderAdmin(mount);
  spOnce('#tplUpload', async () => {
    const f = $('#tplFile').files[0];
    if (!f) { spSettingsStatus('Chọn file .docx.'); return; }
    const fd = new FormData(); fd.append('file', f); fd.append('kind', $('#tplKind').value); fd.append('name', $('#tplName').value || f.name);
    try { const t = await api.spendProposals.uploadTemplate({ body: fd }); spSettingsStatus(`Đã tải mẫu — nhận diện ${t.outline.sections.length} mục.`, true); rerender(); }
    catch (err) { spSettingsStatus(err.message); }
  });
  mount.onclick = async (e) => {
    const t = (s) => e.target.closest(s);
    let b;
    try {
      if ((b = t('[data-tpl-del]')) && await uiConfirm('Xoá mẫu này?', { okLabel: 'Xoá mẫu' })) { await api.spendProposals.deleteTemplate(b.dataset.tplDel); return rerender(); }
      if ((b = t('[data-rec-add]'))) { mount.querySelector(`[data-rec-kind="${b.dataset.recAdd}"] .pp-rec-rows`).insertAdjacentHTML('beforeend', ppRecRow(recipients.roles, {})); return refreshIcons(); }
      if ((b = t('[data-rec-del]'))) { b.closest('.pp-rec-row').remove(); return; }
      if ((b = t('[data-rec-save]'))) {
        const kind = b.dataset.recSave;
        const items = Array.from(mount.querySelectorAll(`[data-rec-kind="${kind}"] .pp-rec-row`)).map(r => ({
          role: r.querySelector('[data-r="role"]').value, salutation: r.querySelector('[data-r="salutation"]').value.trim(),
          name: r.querySelector('[data-r="name"]').value.trim(), title: r.querySelector('[data-r="title"]').value.trim() })).filter(x => x.name || x.title);
        await api.spendProposals.replaceRecipients(kind, { body: { items } });
        spSettingsStatus(`Đã lưu người ký mẫu ${kind}.`, true);
      }
    } catch (err) { spSettingsStatus(err.message); }
  };
  mount.onchange = async (e) => {
    const s = e.target.closest('[data-tpl-active]');
    if (!s) return;
    const on = s.checked, save = (active) => api.spendProposals.updateTemplate(s.dataset.tplActive, { body: { active } });
    try {
      await save(on); spSettingsStatus(on ? 'Đã bật mẫu.' : 'Đã tắt mẫu.', true);
      uiToast(on ? 'Đã bật mẫu tờ trình' : 'Đã tắt mẫu tờ trình', { undo: async () => { await save(!on); s.checked = !on; } });
    } catch (err) { s.checked = !on; spSettingsStatus(err.message); }
  };
}

function ppRecRow(roles, r) {
  return `<div class="pp-rec-row">
    <select data-r="role" aria-label="Vai trò">${roles.map(x => uiOption(x.value, x.label, r.role || 'de_xuat')).join('')}</select>
    <input type="text" data-r="salutation" maxlength="16" placeholder="Anh / Chị" value="${esc(r.salutation || '')}" aria-label="Xưng hô">
    <input type="text" data-r="name" maxlength="128" placeholder="Họ và tên" value="${esc(r.name || '')}" aria-label="Họ và tên">
    <input type="text" data-r="title" maxlength="255" placeholder="Chức vụ" value="${esc(r.title || '')}" aria-label="Chức vụ">
    <button class="btn btn-ghost btn-sm" type="button" data-rec-del aria-label="Bỏ dòng"><i data-lucide="x"></i></button></div>`;
}
