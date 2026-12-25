/* =========================================================
   Chi phí & Hợp đồng IT — trang Hợp đồng: version (một nhánh), so sánh tô màu
   theo bên chỉnh sửa, bản chốt, bản ký, lịch xoá version cũ.
   Comparison and attribution are computed by the backend (spend/contracts.py).
   ========================================================= */

const CT_DEFAULT = { status: '', q: '' };
const ctState = { list: null, filter: { ...CT_DEFAULT }, bound: false, error: null, selected: null, steps: null };
const CT_STATUS = { draft: ['na', 'Nháp'], negotiating: ['warn', 'Đang đàm phán'], final: ['ok', 'Bản chốt'], signed: ['ok', 'Đã ký'] };
/* A green check only when no step is left: "Đã ký" with documents still missing is "theo dõi". */
const ctTone = (c) => { const tone = (CT_STATUS[c.status] || ['na'])[0]; return tone === 'ok' && c.step && c.step.key !== 'done' ? 'warn' : tone; };
const CT_PARTY ={ legal: 'Pháp chế (nội bộ)', finance: 'Finance (nội bộ)', partner: 'Đối tác' };

/* The step counts cover every contract, not the filtered list: loaded with the page and after a change (withSteps), not on a filter. */
async function ctLoad(withSteps = false) {
  const qs = new URLSearchParams();
  Object.entries(ctState.filter).forEach(([k, v]) => { if (v) qs.set(k, v); });
  try {
    const [list, steps] = await Promise.all([api.spendContracts.listContracts({ query: qs }), withSteps ? api.spendContracts.countSteps() : ctState.steps]);
    ctState.list = list; ctState.steps = steps; ctState.error = null;
    ctState.loadedAt = Date.now();
  } catch (err) { ctState.error = err.message; }      // the last good list stays on screen
}

async function renderContractsPage() {
  spFilterLoad('contracts', ctState.filter, CT_DEFAULT);
  await ctLoad(true);
  ctBind();
  await ctShow();
}

function ctPurgeText(c) {
  if (c.purgeDoneAt) return `Đã xoá file phiên bản cũ (${spTime(c.purgeDoneAt)})`;
  if (c.purgeCancelledAt) return `Đã huỷ lịch xoá (${c.purgeCancelledBy || ''})`;
  if (c.purgeDueAt) return `Xoá file phiên bản cũ lúc ${spTime(c.purgeDueAt)}`;
  return '';
}

/* Worst first, the order of the verdict: overdue instalments, waiting to be finalised / signed, other open step, done. */
const CT_GROUPS = ['Có đợt quá hạn', 'Chờ chốt / ký', 'Còn việc ở bước kế', 'Đã xong'];
const ctRank = (c) => c.overdue ? 0 : c.step && ['finalize', 'sign'].includes(c.step.key) ? 1 : c.step && c.step.key !== 'done' ? 2 : 3;
const ctSorted = () => [...(ctState.list || [])].sort((a, b) => ctRank(a) - ctRank(b) || a.code.localeCompare(b.code));

const CT_VIEWS = [['', 'Tất cả'], ['draft', 'Nháp'], ['negotiating', 'Đang đàm phán'], ['final', 'Đã chốt'], ['signed', 'Đã ký']];

/* Hợp đồng as list → detail (pages/danh-sach.md): views by status, grouped draft → negotiating → final → signed;
   the detail (versions, payments, compare, finalize) opens beside the list on wide screens, in the dialog otherwise. */
function ctRender() {
  if (ctState.error && !ctState.list) { $('#spendMount').innerHTML = `<div class="panel">${uiError(ctState.error)}</div>`; return; }
  const f = ctState.filter, list = ctState.list || [];
  const filtered = [f.status && CT_VIEWS.find(([v]) => v === f.status)[1], f.q && `“${f.q}”`].filter(Boolean);
  const row = (c) => `<li class="sp-li" role="option" id="ct-opt-${esc(c.code)}" data-ct-code="${esc(c.code)}" aria-selected="${c.code === ctState.selected}">
      <span class="hm-lv lv-${esc(c.overdue ? 'crit' : c.value && c.paid > c.value ? 'warn' : ctTone(c))}" aria-hidden="true"></span>
      <span class="sp-li-t">${esc(c.title)}</span>
      <span class="sp-li-r"><b>${c.step && c.step.key === 'upload' ? 'chưa có bản' : c.currentVersion ? `v${esc(c.currentVersion)}` : esc((CT_STATUS[c.status] || ['', c.statusLabel])[1])}</b>${esc(spTime(c.updatedAt))}</span>
      <span class="sp-li-m">${esc(c.code)} · ${esc((CT_STATUS[c.status] || ['', c.statusLabel])[1])} · ${esc(c.vendorName || 'chưa có nhà cung cấp')}</span>
      <span class="sp-li-s">${c.step && c.step.key !== 'done' ? spStepLine(c.step) : `Đã trả ${uiMoney(c.paid)}`}${ctPurgeText(c) ? ` · ${esc(ctPurgeText(c))}` : ''}</span>
      ${spOverHtml(c, (h) => `<span class="sp-li-s">${h}</span>`)}
      ${c.overdue ? `<span class="sp-li-s tone-crit">${esc(c.overdue)} đợt quá hạn</span>` : ''}</li>`;
  const sorted = ctSorted();
  const groups = CT_GROUPS.map((label, k) => {
    const g = sorted.filter(c => ctRank(c) === k);
    return g.length ? `<li class="hm-group" role="presentation"><span>${label}</span><span>${g.length}</span></li>${g.map(row).join('')}` : '';
  }).join('');
  $('#spendMount').innerHTML = `
    ${ctVerdict()}
    <h2 class="sr-only">Danh sách hợp đồng</h2>
    <section class="hm-split panel sp-split" aria-label="Danh sách hợp đồng">
      <div class="hm-list">
        ${spToolbar(uiViews('data-ct-view', f.status, CT_VIEWS.map(([v, t]) => [v, esc(t)])), uiPhone() ? ctNewBtn(false) : '')}
        ${list.length ? '<button class="skip-link" type="button" data-sp-skip="#ctList">Tới danh sách</button>' : ''}
        ${spSearchRow('ctQ', `data-ct-filter="q" value="${esc(f.q)}" placeholder="Mã hoặc tên hợp đồng"`, uiPhone() ? uiPhoneFold(`${ctImportBtn()}${uiXlsxButton('data-ct-xlsx')}`)
          : `${uiMoreMenu([{ attr: 'data-ct-xlsx', label: 'Xuất Excel danh sách' }, spCan('approver') && { attr: 'data-sp-import="contract"', label: 'Nhập Excel' }], 'Thao tác danh sách', { text: 'Danh sách' })}${ctNewBtn(false)}`)}
        ${ctState.error ? uiError(spStale(ctState.error, ctState.loadedAt)) : ''}
        ${groups ? `<ul class="hm-rows" id="ctList" role="listbox" tabindex="0" aria-label="Hợp đồng, nhóm theo trạng thái">${groups}</ul>`
          : filtered.length ? spFilteredEmpty('hợp đồng', filtered)
          : uiEmpty(spCan('editor') ? 'Chưa có hợp đồng khớp bộ lọc. Bước 1: bấm “Thêm hợp đồng” hoặc tạo từ một khoản Opex. Bước 2: tải phiên bản đầu, chốt bản và ghi bản ký. Bước 3: lập lịch các đợt thanh toán.' : 'Chưa có hợp đồng khớp bộ lọc. Quyền chỉnh sửa do quản trị viên cấp.',
            '<button class="btn btn-ghost btn-sm" type="button" data-open-guide>Hướng dẫn</button>')}
        <div class="hm-hint"><span>${list.length} hợp đồng</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>
      </div>
      <div class="hm-detail sp-detail" id="ctDetail" aria-live="polite" aria-labelledby="spPaneTitle">${list.length ? uiNote('Đang mở…') : filtered.length ? uiEmpty('Chọn một hợp đồng ở danh sách bên trái.') : ctFirstRun()}</div>
    </section>`;
  refreshIcons();
}

/* One-sentence conclusion above the KPIs: which step the contracts wait at, counted over all contracts (MASTER §1). */
const CT_WAIT = { upload: 'chưa có bản v1', finalize: 'chờ chốt bản', sign: 'chờ bản ký', schedule: 'đã ký chưa khai đợt', submit: 'đợt chờ nộp hồ sơ', pay: 'đợt chờ ghi nhận thanh toán' };
function ctVerdict() {
  const st = ctState.steps;
  if (!st || !st.total) return '';
  const c = st.counts, meta = `${st.total} hợp đồng`;
  const over = st.scheduleOver || 0, overText = 'lịch đợt vượt giá trị HĐ';
  const points = [...Object.entries(CT_WAIT).filter(([k]) => c[k]).map(([k, t]) => `${c[k]} ${t}`), ...(over ? [`${over} ${overText}`] : [])];
  const late = st.overdue;
  if (late && late.count) return spLinkVerdict('crit', meta, `Trả ${esc(late.count)} đợt quá hạn, ${esc(spMoney(late.amount))}, ở ${late.codes.slice(0, 3).map(x => spRecLink('contracts', x)).join(', ')}${late.codes.length > 3 ? '…' : ''}.`, points, 'Kết luận hợp đồng', '', 'Quá hạn');
  const first = ctSorted().find(x => ctRank(x) === 1);
  if (c.sign + c.finalize) return spLinkVerdict('bad', meta, `${esc(c.sign + c.finalize)} hợp đồng chờ chốt / ký${first ? `, mở đầu ${spRecLink('contracts', first.code)}` : ''}.`, points, 'Kết luận hợp đồng', '', 'Chờ chốt / ký');
  if (points.length) {
    const work = c.upload + c.schedule + c.submit + c.pay;
    return uiVerdict('warn', meta, work ? `${work} hợp đồng còn việc ở bước kế${over ? `, ${over} có ${overText}` : ''}.` : `${over} hợp đồng có ${overText}.`, points, 'Kết luận hợp đồng');
  }
  return uiVerdict('ok', meta, 'Mọi hợp đồng đã xong các bước.', [], 'Kết luận hợp đồng');
}

const ctImportBtn = () => (spCan('approver') ? '<button class="btn btn-secondary btn-sm" type="button" data-sp-import="contract" title="Đổ hợp đồng và đợt thanh toán từ file Excel"><i data-lucide="upload"></i>Nhập Excel</button>' : '');
const ctNewBtn = (withImport = true) => (withImport ? ctImportBtn() : '')
  + (spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-ct-new><i data-lucide="plus"></i>Thêm hợp đồng</button>' : '');

/* First-run guide in the empty detail pane (instead of "chọn bên trái" with nothing to choose). */
function ctFirstRun() {
  const steps = ['Tạo hợp đồng từ khoản Opex / dự án Capex.', 'Tải lên phiên bản đầu tiên (.docx).', 'Đặt các đợt thanh toán trong chi tiết hợp đồng.'];
  return `<div class="empty-state"><b>Bắt đầu với hợp đồng đầu tiên</b><ol>${steps.map(t => `<li>${esc(t)}</li>`).join('')}</ol>
    ${ctNewBtn() || '<span>Cần quyền biên tập để tạo hợp đồng.</span>'}</div>`;
}

/* Render the list and open the selected (or first) contract in the pane. */
async function ctShow() {
  ctRender();
  await uiShowFirst(ctSorted().map(c => c.code), ctState.selected, ctOpenDetail);
}

function ctExport(btn) {
  const f = ctState.filter, list = ctSorted();   // same order as the screen
  return uiExportList({ btn, filename: 'ICO_Hop_dong', title: 'Hợp đồng',
    cols: [{ key: 'code', label: 'Mã' }, { key: 'title', label: 'Hợp đồng' }, { key: 'status', label: 'Trạng thái' }, { key: 'version', label: 'Phiên bản' }, { key: 'vendor', label: 'Nhà cung cấp' },
      { key: 'link', label: 'Khoản / dự án' }, { key: 'value', label: 'Giá trị (đ)', fmt: 'int' }, { key: 'paid', label: 'Đã trả (đ)', fmt: 'int' }, { key: 'budget', label: 'Ngân sách (đ)', fmt: 'int' }, { key: 'updated', label: 'Cập nhật' }],
    rows: list.map(c => ({ code: c.code, title: c.title, status: (CT_STATUS[c.status] || ['', c.statusLabel])[1], version: c.currentVersion ? `v${c.currentVersion}` : '', vendor: c.vendorName || '',
      link: `${c.linkKind === 'opex' ? 'Opex' : 'Capex'} ${c.linkCode || ''}`.trim(), value: c.value ?? '', paid: c.paid ?? 0, budget: c.linkBudget ?? '', updated: spTime(c.updatedAt) })),
    notes: [['Trạng thái', f.status && (CT_VIEWS.find(([v]) => v === f.status) || [])[1]], ['Tìm', f.q]] });
}
function ctBind() {
  if (ctState.bound) return;
  ctState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('change', async (e) => {
    const el = e.target.closest('[data-ct-filter]');
    if (!el || el.dataset.ctFilter === 'q') return;
    ctState.filter[el.dataset.ctFilter] = el.value; await ctApply();
  });
  mount.addEventListener('input', spSearchHandler('[data-ct-filter="q"]', async (q) => { ctState.filter.q = q; await ctApply(); }));
  mount.addEventListener('click', async (e) => {
    if (spState.sub !== 'contracts') return;
    if (e.target.closest('[data-sp-filter-clear]')) { Object.assign(ctState.filter, CT_DEFAULT); return ctApply(); }
    const skip = e.target.closest('[data-sp-skip]');
    if (skip) return $(skip.dataset.spSkip)?.focus();
    const view = e.target.closest('[data-ct-view]');
    if (view) { if (!await uiMayCloseDialog()) return; uiMarkClean(); payState.editing = null; ctState.filter.status = view.dataset.ctView; return ctApply(); }
    const xb = e.target.closest('[data-ct-xlsx]');
    if (xb) return ctExport(xb);
    const row = e.target.closest('[data-ct-code]');
    if (row) return ctPick(row.dataset.ctCode);
    if (e.target.closest('[data-ct-new]')) return ctOpenCreate();
  });
  mount.addEventListener('keydown', (e) => {
    if (spState.sub !== 'contracts' || !e.target.closest('#ctList')) return;
    uiListKeys(e, 'ctCode', ctState.selected, ctPick);
  });
}

const ctApply = async () => { spFilterSave('contracts', ctState.filter, CT_DEFAULT); await ctLoad(); await ctShow(); };
/* Another row: typed payment data in the open one is asked about first. */
async function ctPick(code, focus) {
  if (code !== ctState.selected) {
    if (!await uiMayCloseDialog()) return;
    uiMarkClean(); payState.editing = null;
  }
  return ctOpenDetail(code, focus);
}

async function ctRefresh() {
  if (appState.view === 'spend' && spState.sub === 'contracts') { await ctLoad(true); ctRender(); }
  else if (appState.view === 'spend' && spState.sub === 'payments' && typeof renderPaymentsPage === 'function') await renderPaymentsPage(true);
}

/* ---------- Create ---------- */
async function ctOpenCreate(prefill) {
  const lists = await spCodeLists();
  const p = prefill || {};
  const body = `<form id="ctForm" class="sp-form" novalidate><div class="src-grid">
      <label class="field sp-span2"><span>Tên hợp đồng</span><input required name="title" maxlength="255" value="${esc(p.title || '')}" placeholder="Vd: Hợp đồng gia hạn bảo hành Dell 2027"></label>
      ${spCodePicker({ id: 'ctCode', name: 'code', field: 'opexCode capexCode', label: 'Khoản Opex / Dự án Capex', required: true, options: [...lists.opex, ...lists.capex], value: p.code })}
      <label class="field"><span>Nhà cung cấp</span><input name="vendorName" list="spVendorList" maxlength="255" placeholder="Mặc định theo khoản; bắt buộc nếu khoản chưa có"></label>
      <label class="field sp-span2"><span>Ghi chú</span><textarea name="note" rows="2" maxlength="5000"></textarea></label>
    </div>
    ${p.proposalCode ? `<input type="hidden" name="proposalCode" value="${esc(p.proposalCode)}">` : ''}
    <datalist id="spVendorList">${spState.meta.vendors.filter(x => x.active).map(x => `<option value="${esc(x.name)}"></option>`).join('')}</datalist>
  </form>`;
  uiPanelDialog('Thêm hợp đồng', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="ctSave" data-validate>Tạo</button>`);
  spCodeInit($('#ctForm'));
  spOnce('#ctSave', async () => {
    const fd = Object.fromEntries(new FormData($('#ctForm')).entries());
    const payload = { title: fd.title, note: fd.note, vendorName: fd.vendorName || undefined, proposalCode: fd.proposalCode || undefined };
    payload[($('#ctCode').dataset.kind || p.kind) === 'capex' ? 'capexCode' : 'opexCode'] = fd.code;
    try { const c = await api.spendContracts.createContract({ body: payload }); $('#spDialog').close(); ctState.selected = c.code; await ctRefresh(); ctOpenDetail(c.code); }
    catch (err) { spMsg(err, false, null, { form: $('#ctForm') }); }
  });
}

/* ---------- Detail ---------- */
async function ctOpenDetail(code, focus, toStep) {
  const stale = spOpenToken();
  let c;
  // Payments start loading together with the contract, not after it rendered (audit API-06): one round trip.
  if (typeof payPrefetch === 'function') payPrefetch(code);
  try { await spLoadMeta(); c = await api.spendContracts.getContract(code); }
  catch (err) { if (!stale()) spOpenFailed('#ctDetail', err); return; }
  if (stale()) return;
  spRecent('contract', c.code, c.title);
  const open = ['draft', 'negotiating'].includes(c.status);
  const dl = (label, value) => `<div class="sp-dl-item"><dt>${label}</dt><dd>${value}</dd></div>`;
  const linkBtn = spRefLink(c.linkCode);
  const timeline = c.versions.map(v => `<li class="ct-tl-item ct-party-${esc(v.party)}">
      <span class="ct-tl-dot" aria-hidden="true"></span>
      <div class="ct-tl-body">
        <div><b>v${esc(v.versionNo)}</b> · <span class="ct-party-tag">${esc(v.partyLabel)}</span>${v.isFinal ? ` ${spPill('ok', 'Bản chốt')}` : ''}</div>
        <div class="muted-sub sr-inline">${esc(v.uploadedBy)} · ${esc(spTime(v.uploadedAt))}</div>
        ${v.note ? `<div class="ct-tl-note">${esc(v.note)}</div>` : ''}
        <div>${v.file && !v.file.purged ? `<a href="${esc(api.spend.downloadFile.url(v.file.id))}" download>${esc(v.file.name)}</a> <span class="muted-sub sr-inline">${fmtInt(v.file.sizeBytes / 1024)} KB</span>`
          : `<span class="muted-sub sr-inline">File đã xoá theo chính sách lưu trữ (còn giữ thông tin kiểm toán)</span>`}</div>
      </div></li>`).join('');
  const comparable = c.versions.filter(v => v.hasText).map(v => v.versionNo).sort((a, b) => a - b);
  const vOpts = (sel) => comparable.map(n => uiOption(n, `v${n}`, sel)).join('');
  const compare = comparable.length >= 2 ? `<div class="sp-inline ct-compare-bar">
      <label class="field"><span>Từ</span><select id="ctFrom">${vOpts(comparable[comparable.length - 2])}</select></label>
      <label class="field"><span>Đến</span><select id="ctTo">${vOpts(comparable[comparable.length - 1])}</select></label>
      <button class="btn btn-secondary btn-sm" type="button" id="ctCompare">So sánh</button>
      <button class="btn btn-secondary btn-sm hidden" type="button" data-ai-act="contract-diff" data-ai-gate="contract_diff" data-ai-code="${esc(c.code)}">AI tóm tắt thay đổi</button></div>
      <div id="ctAiDiff" class="ai-out" aria-live="polite"></div>
      <div id="ctDiff"></div>` : '<p class="muted-sub">Cần ít nhất hai phiên bản còn nội dung để so sánh.</p>';
  const upload = open && spCan('editor') ? `<div class="ct-upload" id="ctUploadBlock">
      <h3 class="sp-h">Tải lên phiên bản mới (v${c.currentVersion + 1})</h3>
      <p class="panel-sub">Phải dựa trên bản mới nhất (v${c.currentVersion || 0}). Nếu ai đó đã tải lên bản mới hơn, hệ thống sẽ từ chối và yêu cầu tải bản mới về sửa tiếp.</p>
      <div class="src-grid">
        <div class="sp-span2">${uiDropzone('ctFile', 'Chọn file .docx', 'Bắt buộc · bản Word của phiên bản mới', '.docx')}</div>
        <label class="field"><span>Bên chỉnh sửa</span><select required id="ctParty">${Object.entries(CT_PARTY).map(([k, t]) => uiOption(k, t, 'legal')).join('')}</select></label>
        <label class="field"><span>Ghi chú</span><input type="text" id="ctNote" maxlength="1000" placeholder="Vd: giảm giá còn 95 triệu"></label>
      </div>
      <button class="btn ${c.step && c.step.key === 'upload' ? 'btn-primary' : 'btn-secondary'} btn-sm" type="button" id="ctUpload" data-validate data-base="${esc(c.currentVersion)}">Tải lên v${c.currentVersion + 1}</button></div>` : '';
  const finalize = open && spCan('approver') && c.currentVersion ? `<div class="sp-inline" id="ctFinalBlock"><label class="field"><span data-tip="Bản chốt là phiên bản hai bên đã thống nhất. Sau khi chốt không nhận phiên bản mới; file các phiên bản khác bị xoá sau thời gian chờ.">Phiên bản chốt</span><select id="ctFinalV">${c.versions.map(v => uiOption(v.versionNo, `v${v.versionNo} · ${v.partyLabel}`, c.currentVersion)).join('')}</select></label>
      <button class="btn btn-primary btn-sm" type="button" id="ctFinalize" data-validate>Chốt bản</button></div>` : '';
  // An old contract with no Word version may be archived straight from its signed scan (skips negotiation / finalizing).
  const direct = open && !c.currentVersion;
  const signForm = (c.status === 'final' || direct) && spCan('approver') ? `<div id="ctSignBlock">${direct ? '<p class="panel-sub">Hợp đồng cũ đã ký: tải thẳng bản ký PDF để lưu trữ, bỏ qua các bước review bản Word. Hợp đồng chuyển sang “Đã ký”.</p>' : ''}
      <label class="field ct-signed-at"><span>Ngày ký</span><input data-date id="ctSignedAt" value="${esc(spState.meta.today)}"></label>
      ${uiDropzone('ctSigned', 'Chọn bản ký (bản quét PDF)', 'Tải lên ngay khi chọn file', '.pdf')}</div>` : '';
  const purge = c.purgeDueAt ? `<div class="insight-box">${esc(ctPurgeText(c))}. Chỉ giữ bản chốt${c.signedFile ? ' và bản ký' : ''}; thông tin phiên bản và nhật ký vẫn giữ.
      ${spCan('admin') && !c.purgeDoneAt ? (c.purgeCancelledAt ? '<button class="btn btn-ghost btn-sm" type="button" id="ctPurgeResume">Bật lại lịch xoá</button>'
        : '<button class="btn btn-ghost btn-sm" type="button" id="ctPurgeCancel">Huỷ lịch xoá</button>') : ''}</div>` : '';
  const rel = c.related;
  const lineLabel = c.linkKind === 'opex' ? 'Opex' : 'Capex';
  // Liên quan: parent line, tờ trình (opens the proposal), quote package (code + title only, no link)
  const related = rel ? `<h3 class="sp-h">Liên quan</h3><ul class="sp-files">
      <li>${lineLabel} ${linkBtn} <span class="muted-sub">${esc(c.linkTitle || '')}</span></li>
      ${rel.proposals.map(r => `<li>Tờ trình ${spRefLink(r.code)} ${esc(r.subject)} ${uiTag(r.statusLabel)}</li>`).join('')}
      ${rel.quotes.map(r => `<li>Gói báo giá ${esc(r.code)} · ${esc(r.title)}</li>`).join('')}</ul>` : '';
  const st = c.step, nx = st && st.key !== 'done' && spCan(st.role) ? st : null;
  const head = st ? spHead({ next: st.key === 'done' ? null : st, doneLabel: c.statusLabel }) : {};
  const negotiate = c.status === 'draft' && spCan('editor') && c.currentVersion;
  const valueDd = `${c.value == null ? '—' : spMoney(c.value)}${c.valueSource ? `<span class="muted-sub">${esc(c.valueSource)}</span>` : ''}
     `;
  const body = `
    ${head.done ? '' : `<div class="sp-detail-head">${spStatus(...(CT_STATUS[c.status] || ['na', c.statusLabel]))}</div>`}
    ${ctFlow(c, linkBtn)}
    <dl class="sp-dl">
      ${rel ? '' : dl('Gắn với', `${lineLabel} ${linkBtn}<span class="muted-sub">${esc(c.linkTitle || '')}</span>`)}
      ${dl('Giá trị', valueDd)}
      ${dl('Nhà cung cấp', esc(c.vendorName || '—'))}
      ${dl('Phiên bản hiện tại', c.currentVersion ? `v${esc(c.currentVersion)}` : '—')}
      ${dl(`Bản chốt${uiInfo('Phiên bản hai bên đã thống nhất, chưa ký. Sau khi chốt không thêm phiên bản mới.', 'Bản chốt')}`, c.finalVersion ? `v${esc(c.finalVersion)} · ${esc(c.finalizedBy)} · ${esc(spTime(c.finalizedAt))}` : '—')}
      ${dl(`Bản ký${uiInfo('Bản quét PDF hợp đồng đã ký. Có bản ký thì mới sang đợt thanh toán.', 'Bản ký')}`, c.signedFile ? `<a href="${esc(api.spend.downloadFile.url(c.signedFile.id))}" download>${esc(c.signedFile.name)}</a><span class="muted-sub">${esc(c.signedBy)} · ${esc(spTime(c.signedAt))}</span>` : '—')}
      ${dl('Tạo', `${esc(c.createdBy)} · ${esc(spTime(c.createdAt))}`)}
    </dl>
    ${c.note ? `<p class="sp-desc">${esc(c.note)}</p>` : ''}
    ${purge}
    <h3 class="sp-h">Thanh toán</h3>
    <div id="ctPayments">${uiLoading('Đang tải…')}</div>
    ${direct && signForm ? `<h3 class="sp-h">Lưu trữ hợp đồng đã ký</h3>${signForm}` : ''}
    ${upload}
    ${related}
    ${dbLinkedBlock('contract', c.id)}
    <h3 class="sp-h">Lịch sử phiên bản</h3>
    <p class="panel-sub">Mỗi lần tải lên tạo một phiên bản mới, không sửa được.</p>
    ${timeline ? `<ol class="ct-timeline">${timeline}</ol>` : '<p class="muted-sub">Chưa có phiên bản nào.</p>'}
    <h3 class="sp-h">So sánh phiên bản</h3>
    <div class="ct-legend">${Object.entries(CT_PARTY).map(([k, t]) => `<span class="ct-party-${esc(k)}"><i class="ct-swatch"></i>${esc(t)}</span>`).join('')}</div>
    ${compare}
    ${finalize || (signForm && !direct) ? `<div id="ctCloseBlock"><h3 class="sp-h">Chốt &amp; ký</h3>${finalize}${direct ? '' : signForm}</div>` : ''}`;
  const actions = spActionsHtml({
    primary: head.primary ? spBtn('id="ctNext"', head.primary, 'btn-primary') : '',
    state: head.state,
    secondary: [
      negotiate && spBtn('id="ctNegotiate"', 'Chuyển sang đàm phán'),
      spCan('approver') && spBtn('id="ctValueEdit"', 'Sửa giá trị'),
    ],
    more: [spCan('approver') && c.valueOverridden && { attr: 'id="ctValueReset"', label: 'Đặt lại theo ngân sách' },
      spCan('admin') && open && { attr: 'id="ctDelete"', label: 'Xoá', danger: true }] });
  ctState.selected = c.code;
  spUrlRecord('contracts', c.code);
  const host = uiPaneOrDialog('#ctDetail', esc(c.title), c.code, body, actions, undefined, 'code');
  uiListSelect('#ctList', 'ctCode', c.code, focus);
  if (typeof payRender === 'function') {
    const at = uiHashParams(), pay = at.get('code') === c.code ? Number(at.get('pay')) : 0;      // ?pay= (lịch hạn, Inbox): that instalment opens
    if (pay) { payState.code = c.code; payState.open = new Set([pay]); payState.editing = null; uiSetHashParams({ pay: null }); }      // used once: a redraw keeps what is open
    payRender(c.code).then(() => { if (pay) $(`[data-pay-toggle="${pay}"]`)?.focus(); });
  }
  dbHydrate(host);
  const reopen = async () => { await ctRefresh(); await ctOpenDetail(c.code); };
  const post = (fn, payload) => fn(c.code, { body: payload || {} });
  // opened over an Opex / Capex pane: the dialog closes first so the object shows behind it, not under it
  host.onclick = (e) => {
    if (e.target.closest('[data-sp-ref]')) { spCloseDialog(); return spHandleRef(e); }
    if (e.target.closest('[data-ct-plan]')) return ctPlanDialog(c, reopen);
  };
  spOnce('#ctNext', () => ctGoStep(c, reopen));
  if (toStep && c.step && c.step.key !== 'done' && spCan(c.step.role)) setTimeout(() => ctGoStep(c, reopen));
  spOnce('#ctValueEdit', () => ctValueDialog(c, reopen));
  spOnce('#ctValueReset', async () => {
    try { await api.spendContracts.setValue(c.code, { body: { value: null } }); await reopen(); spMsg('Đã đặt giá trị theo ngân sách.', true); } catch (err) { spMsg(err.message); }
  });
  spOnce('#ctUpload', async () => {
    const file = $('#ctFile').files[0];
    if (!file) { spMsg('Chọn file .docx.'); return; }
    const fd = new FormData();
    fd.append('file', file); fd.append('editorParty', $('#ctParty').value);
    fd.append('baseVersion', $('#ctUpload').dataset.base); fd.append('note', $('#ctNote').value);
    try { await api.spendContracts.uploadVersion(c.code, { body: fd }); await reopen(); spMsg('Đã tải lên phiên bản mới.', true); }
    catch (err) { spMsg(err.message); }
  });
  if (typeof aiGate === 'function') aiGate(host);
  spOnce('#ctCompare', async () => {
    try {
      const d = await api.spendContracts.diffVersions(c.code, { query: { from: $('#ctFrom').value, to: $('#ctTo').value } });
      $('#ctDiff').innerHTML = ctDiffHtml(d);
    } catch (err) { spMsg(err.message); }
  });
  spOnce('#ctFinalize', async () => {
    if (!await uiConfirm('Chốt bản? Sau khi chốt không nhận phiên bản mới; file các phiên bản khác sẽ bị xoá sau thời gian chờ.', { okLabel: 'Chốt bản' })) return;
    try { const v = Number($('#ctFinalV').value); await post(api.spendContracts.finalize, { versionNo: v }); await reopen(); spMsg(`Đã chốt bản v${v} ${c.code}`, true); } catch (err) { spMsg(err.message); }
  });
  spOnce('#ctNegotiate', async () => { try { await post(api.spendContracts.startNegotiation); await reopen(); spMsg(`Đã chuyển ${c.code} sang đàm phán`, true); } catch (err) { spMsg(err.message); } });
  spOnce('#ctPurgeCancel', async () => { try { await post(api.spendContracts.cancelPurge); await reopen(); spMsg('Đã huỷ lịch xoá.', true); } catch (err) { spMsg(err.message); } });
  spOnce('#ctPurgeResume', async () => { try { await post(api.spendContracts.resumePurge); await reopen(); spMsg('Đã bật lại lịch xoá.', true); } catch (err) { spMsg(err.message); } });
  spOnce('#ctDelete', async () => {
    if (!await uiConfirm(`Xoá vĩnh viễn ${c.code} và toàn bộ file phiên bản? Thao tác được ghi nhật ký.`, { okLabel: 'Xoá vĩnh viễn' })) return;
    try {
      await api.spendContracts.deleteContract(c.code);
      spCloseDialog();
      ctState.selected = null;
      if (appState.view === 'spend' && spState.sub === 'contracts') { await ctLoad(true); await ctShow(); } else await ctRefresh();
    }
    catch (err) { spMsg(err.message); }
  });
  const signed = $('#ctSigned');
  const sendSigned = async () => {
    const f = signed.files[0];
    if (!f) return;
    if (!uiDatesValid(host)) { signed.value = ''; return; }
    const fd = new FormData(); fd.append('file', f);
    if ($('#ctSignedAt').value) fd.append('signedAt', $('#ctSignedAt').value);
    try { await api.spendContracts.sign(c.code, { body: fd }); await reopen(); spMsg('Đã cập nhật bản ký — hợp đồng chuyển sang “Đã ký”.', true); }
    catch (err) { uiDropzoneFail(signed, err.message, sendSigned); }     // the file stays chosen
  };
  if (signed) signed.onchange = sendSigned;
}

/* A Capex-generated contract shows its own steps (contract → instalments → documents) and a link to the project, not the project's 9-step bar. */
const CT_OWN_STEPS = ['contract', 'schedule', 'payment', 'docs', 'done'];
function ctFlow(c, linkBtn) {
  if (!c.flow) return '';
  if (c.linkKind !== 'capex') return spFlowHtml(c.flow);
  return `<p class="panel-sub">Các bước của hợp đồng này. Tiến độ cả dự án ở ${linkBtn}.</p>${spFlowHtml({ ...c.flow, steps: c.flow.steps.filter(s => CT_OWN_STEPS.includes(s.key)) })}`;
}

/* ---------- Next step / value / schedule template ---------- */
/* The primary button: jump to the block that does the step (the schedule step opens the template dialog). */
async function ctGoStep(c, reopen) {
  const k = c.step.key;
  if (k === 'schedule') return ctPlanDialog(c, reopen);
  const id = c.step.paymentId;
  if ((k === 'submit' || k === 'pay') && id) {
    payState.open.add(id);
    if (k === 'pay') payState.editing = `paid:${id}`;      // the step is a form: open it, not only scroll to the row
    await payRender(c.code);
    const el = k === 'pay' ? $('.pay-paid-form input:not([type=hidden])') : $(`[data-pay-submit="${id}"]`) || $(`[data-pay-toggle="${id}"]`);
    uiGoTo(el);
    return;
  }
  const block = { upload: '#ctUploadBlock', finalize: '#ctFinalBlock', sign: '#ctSignBlock' }[k] || '#ctPayments';
  const el = $(`${block} select, ${block} input:not([type=hidden]), ${block} button:not(.info-tip)`);
  if (el) { $(block).scrollIntoView({ block: 'center' }); el.focus({ preventScroll: true }); }
  else uiFocusForm(`${block} input, ${block} select, ${block} button`);
}

const CT_MAX_MONEY = 999999999999999;   // spend/service.py::_money

function ctValueDialog(c, reopen) {
  uiPanelDialog(`Giá trị ${esc(c.code)}`, `<form class="sp-form" novalidate><div class="src-grid">
      <label class="field"><span>Giá trị hợp đồng (đ, sau VAT)</span><input type="number" data-money id="ctValue" data-field="value" min="1" step="1" value="${esc(c.valueOverridden ? c.value : '')}" placeholder="Theo ngân sách"${!c.valueOverridden && c.value ? ` data-auto="${esc(c.value)}"` : ''}></label>
      <label class="field"><span>Nguồn giá trị</span><input type="text" id="ctValueNote" maxlength="255" value="${esc(c.valueOverridden ? c.valueSource || '' : '')}" placeholder="Vd: Theo bản ký ngày 05/12"></label></div></form>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="ctValueSave" data-validate>Lưu</button>`);
  spOnce('#ctValueSave', async () => {
    const err = uiRangeError($('#ctValue'), 1, CT_MAX_MONEY, 'Giá trị', true);
    if (err) { spMsg(err); return; }
    try { await api.spendContracts.setValue(c.code, { body: { value: Number($('#ctValue').value), note: $('#ctValueNote').value } }); $('#spDialog').close(); await reopen(); spMsg(`Đã lưu giá trị ${c.code}.`, true); }
    catch (err) { spMsg(err, false, null, { form: $('#ctValue').form }); }
  });
}

/* "Lập lịch theo mẫu": one click to a payment schedule; amounts shown here are a preview, the backend computes the real ones. */
function ctPlanDialog(c, reopen) {
  const ref = c.value, canCycle = c.linkKind === 'opex';
  const tpl = [['full', 'Một đợt (100\u00a0%)'], ['split', 'Chia theo tỷ lệ'], ...(canCycle ? [['cycle', 'Theo kỳ thanh toán của Opex']] : [])];
  uiPanelDialog(`Lập lịch theo mẫu · ${esc(c.code)}`, `<form class="sp-form" novalidate><div class="src-grid">
      <label class="field"><span>Mẫu</span><select id="ctPlanTpl">${tpl.map(([k, t]) => uiOption(k, t, 'full')).join('')}</select></label>
      <label class="field hidden" id="ctPlanPartsF"><span>Tỷ lệ các đợt (tổng 100)</span><input type="text" id="ctPlanParts" value="30/70" placeholder="30/70"></label>
      ${ref ? '' : '<label class="field"><span>Giá trị hợp đồng (đ)</span><input type="number" data-money id="ctPlanValue" min="1" step="1"></label>'}</div>
      <p class="panel-sub" id="ctPlanPreview"></p>
      <p class="panel-sub hidden" id="ctPlanCycleNote">Các kỳ đã qua sẽ hiện quá hạn — đánh dấu đã trả nếu đã thanh toán trước khi dùng ICO.</p></form>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="ctPlanSave" data-validate>Tạo lịch</button>`);
  const parts = () => $('#ctPlanParts').value.split('/').map(x => Number(x.trim()));
  const partsOk = () => { const p = parts(); return p.length >= 2 && p.length <= 12 && p.every(x => Number.isInteger(x) && x > 0) && p.reduce((a, b) => a + b, 0) === 100; };
  const sync = () => {
    const t = $('#ctPlanTpl').value, v = ref ?? (Number($('#ctPlanValue') ? $('#ctPlanValue').value : 0) || null);
    $('#ctPlanPartsF').classList.toggle('hidden', t !== 'split');
    $('#ctPlanCycleNote').classList.toggle('hidden', t !== 'cycle');
    const amounts = Number.isInteger(v) && v > 0 && partsOk() ? spSplit(v, parts()) : [];
    let txt = v ? `Giá trị chia: ${uiMoney(v)}.` : 'Nhập giá trị hợp đồng để chia đợt.';
    if (t === 'full') txt += ' 1 đợt.';
    else if (t === 'split') txt += partsOk() ? ` ${parts().length} đợt: ${parts().map((x, i) => `${x}\u00a0%${amounts.length ? ` = ${uiMoney(amounts[i])}` : ''}`).join(' · ')}.` : ' Tỷ lệ phải là 2–12 số nguyên dương, tổng 100.';
    else txt += ' Số đợt theo số kỳ của khoản Opex.';
    $('#ctPlanPreview').textContent = txt;
  };
  ['ctPlanTpl', 'ctPlanParts', 'ctPlanValue'].forEach(id => { const el = $('#' + id); if (el) el.addEventListener('input', sync); });
  sync();
  spOnce('#ctPlanSave', async () => {
    const t = $('#ctPlanTpl').value, body = { template: t };
    if (t === 'split') { if (!partsOk()) { spMsg('Tỷ lệ phải là 2–12 số nguyên dương, tổng 100 (vd 30/70).'); return; } body.parts = parts(); }
    if (!ref) { const err = uiRangeError($('#ctPlanValue'), 1, CT_MAX_MONEY, 'Giá trị hợp đồng', true); if (err) { spMsg(err); return; } body.value = Number($('#ctPlanValue').value); }
    try { await api.spendPayments.planPayments(c.code, { body }); $('#spDialog').close(); await reopen(); }
    catch (err) { spMsg(err.message); }
  });
}

/* ---------- Diff rendering ---------- */
function ctDiffHtml(d) {
  const tag = (b) => `<span class="ct-who">v${esc(b.version)} · ${esc(CT_PARTY[b.party] || b.party)}</span>`;
  const parts = d.blocks.map(b => {
    if (b.op === 'equal') {
      const ps = b.paragraphs;
      const show = ps.length <= 4 ? ps : [ps[0], null, ps[ps.length - 1]];
      return show.map(p => p === null ? `<div class="ct-skip">… ${ps.length - 2} đoạn không đổi …</div>` : `<p class="ct-eq">${esc(p)}</p>`).join('');
    }
    if (b.op === 'insert') return `<div class="ct-chg ct-party-${esc(b.party)}">${tag(b)}<ins>${esc(b.text)}</ins></div>`;
    if (b.op === 'delete') return `<div class="ct-chg ct-party-${esc(b.party)}">${tag(b)}<del>${esc(b.text)}</del></div>`;
    return `<div class="ct-chg ct-party-${esc(b.party)}">${tag(b)}<span>${b.words.map(w =>
      w.op === 'equal' ? esc(w.text) : w.op === 'insert' ? `<ins>${esc(w.text)}</ins>` : `<del>${esc(w.text)}</del>`).join('')}</span></div>`;
  }).join('');
  const counts = Object.entries(d.changesByParty).filter(([, n]) => n).map(([k, n]) => `${esc(CT_PARTY[k])}: ${esc(n)}`).join(' · ');
  return `<p class="panel-sub">v${esc(d.from)} → v${esc(d.to)} · ${counts || 'không có thay đổi'}. Gạch ngang: bị xoá; gạch chân: thêm mới; màu theo bên đã sửa.</p>
    <div class="ct-diff">${parts || '<p class="muted-sub">Hai phiên bản giống nhau.</p>'}</div>`;
}
