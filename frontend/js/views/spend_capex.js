/* =========================================================
   Chi phí & Hợp đồng IT — trang Capex (dự án đầu tư).
   The renewal dates, fiscal years and amounts of generated Opex are computed by
   the backend (backend/app/spend/capex.py); the form asks /capex/preview instead
   of re-implementing the rules here. Shares spState / helpers with spend.js.
   ========================================================= */

const CPX_DEFAULT = { fy: '', status: 'active', q: '', step: '' };
const cpxState = { all: null, list: null, filter: { ...CPX_DEFAULT }, stepLabel: '', bound: false, error: null, selected: '' };
const CPX_STATUS = { draft: ['na', 'Nháp'], approved: ['ok', 'Đã duyệt'], in_progress: ['ok', 'Đang triển khai'], closed: ['na', 'Đã đóng'] };
// Tabs: 'active' = every status except closed. The API filters one status only, so the status is applied here
// on the full list (also gives the tab counts without a second request). `approved` is only reachable via 'active'.
const CPX_VIEWS = [['active', 'Đang làm'], ['draft', 'Nháp'], ['in_progress', 'Đang triển khai'], ['closed', 'Đã đóng'], ['all', 'Tất cả']];
const cpxIn = (view, p) => view === 'all' || (view === 'active' ? p.status !== 'closed' : p.status === view);
const CPX_ORDER = ['draft', 'in_progress', 'approved', 'closed'];
const CPX_OPEX_STATE = { managed: ['na', 'Tự theo Capex'], confirmed: ['ok', 'Đã xác nhận'], edited: ['warn', 'Đã sửa tay'] };
// Allowed moves and the role they need — mirrors PROJECT_TRANSITIONS in capex.py (the API re-checks).
const CPX_MOVES = {
  draft: [['approved', 'Duyệt dự án', 'approver']],
  approved: [['in_progress', 'Bắt đầu triển khai', 'editor'], ['draft', 'Trả về nháp', 'approver']],
  in_progress: [['closed', 'Đóng dự án', 'editor']],
  closed: [['in_progress', 'Mở lại', 'approver']],
};

async function cpxLoad() {
  const f = cpxState.filter, qs = new URLSearchParams();
  Object.entries(f).forEach(([k, v]) => { if (v && k !== 'status') qs.set(k, v); });
  try { cpxState.all = await api.spendCapex.listProjects({ query: qs }); cpxState.error = null; cpxState.loadedAt = Date.now(); }
  catch (err) { cpxState.error = err.message; if (!cpxState.all) return; }      // the last good list stays on screen
  cpxState.all.sort((a, b) => CPX_ORDER.indexOf(a.status) - CPX_ORDER.indexOf(b.status));      // waiting for approval first, as the verdict says
  cpxState.list = cpxState.all.filter(p => cpxIn(f.status, p));
}

async function renderCapexPage() {
  spFilterLoad('capex', cpxState.filter, CPX_DEFAULT);
  cpxBind();
  await cpxLoad();
  await cpxShow();
}

/* Render the list and open the selected (or first) project in the pane — same list → detail model as Opex / Hợp đồng. */
async function cpxShow() {
  cpxRender();
  await uiShowFirst((cpxState.list || []).map(p => p.code), cpxState.selected, cpxOpenDetail, '#cpxDetail');
}

function cpxRender() {
  if (cpxState.error && !cpxState.all) { $('#spendMount').innerHTML = `<div class="panel">${uiError(cpxState.error)}</div>`; return; }
  const m = spState.meta, f = cpxState.filter, list = cpxState.list || [], all = cpxState.all || [];
  const total = list.reduce((s, p) => s + p.amountGross, 0), opex = list.reduce((s, p) => s + p.opexGross, 0);
  const filterLabels = [f.status !== CPX_DEFAULT.status && CPX_VIEWS.find(([k]) => k === f.status)[1], f.fy && `FY ${f.fy}`, f.q && `“${f.q}”`, f.step && `Bước: ${cpxState.stepLabel || f.step}`].filter(Boolean);
  const rows = list.map(p => `<li class="sp-li" role="option" id="cpx-opt-${esc(p.code)}" data-cpx-code="${esc(p.code)}" aria-selected="${p.code === cpxState.selected}">
      <span class="hm-lv lv-${esc((CPX_STATUS[p.status] || ['na'])[0])}" aria-hidden="true"></span>
      <span class="sp-li-t">${esc(p.name)}</span>
      <span class="sp-li-r"><b>${spMoney(p.amountGross)}</b>${esc((CPX_STATUS[p.status] || ['', p.statusLabel])[1])}</span>
      <span class="sp-li-m">${esc(p.code)} · FY ${esc(p.fiscalYear)} · đưa vào dùng ${spDate(p.goLiveDate)}</span>
      ${p.step ? `<span class="sp-li-s">${spStepLine(p.step)}</span>` : ''}</li>`).join('');
  const imp = spCan('editor') ? '<button class="btn btn-secondary btn-sm" type="button" data-sp-import="capex"><i data-lucide="upload"></i>Nhập Excel</button>' : '';
  const newBtn = spCan('editor') ? '<button class="btn btn-primary btn-sm" type="button" data-cpx-new><i data-lucide="plus"></i>Thêm dự án</button>' : '';
  $('#spendMount').innerHTML = `
    ${cpxVerdict(all, list, total, opex, f)}
    <h2 class="sr-only">Dự án Capex</h2>
    <section class="hm-split panel sp-split" aria-label="Danh sách dự án Capex">
      <div class="hm-list">
        ${spToolbar(uiViews('data-cpx-view', f.status, CPX_VIEWS.map(([k, t]) => [k, `${esc(t)}${k === 'all' ? '' : ` <span class="n">${all.filter(p => cpxIn(k, p)).length}</span>`}`])), uiPhone() ? newBtn : '')}
        ${rows ? '<button class="skip-link" type="button" data-sp-skip="#cpxList">Tới danh sách</button>' : ''}
        ${spFilterChip(filterLabels)}
        ${spSearchRow('cpxQ', `data-cpx-filter="q" value="${esc(f.q)}" placeholder="Mã hoặc tên dự án"`, uiPhoneFold(`${uiPhone() ? imp : ''}
          <details class="sp-more"${f.fy ? ' open' : ''}><summary>Lọc${f.fy ? ' <span class="n">1</span>' : ''}</summary>
            <div class="sp-filters sp-filters-pop">
              <label class="field"><span>Năm tài chính</span><select data-cpx-filter="fy">${uiOption('', 'Tất cả', f.fy)}${m.fiscalYears.map(y => uiOption(y, `FY ${y}`, f.fy)).join('')}</select></label>
            </div></details>${uiPhone() ? uiXlsxButton('data-cpx-xlsx') : `${uiMoreMenu([{ attr: 'data-cpx-xlsx', label: 'Xuất Excel danh sách' }, spCan('editor') && { attr: 'data-sp-import="capex"', label: 'Nhập Excel' }], 'Thao tác danh sách', { text: 'Danh sách' })}${newBtn}`}`, { active: f.fy ? 1 : 0 }))}
        ${cpxState.error ? uiError(spStale(cpxState.error, cpxState.loadedAt)) : ''}
        ${rows ? `<ul class="hm-rows" id="cpxList" role="listbox" tabindex="0" aria-label="Dự án Capex">${rows}</ul>
          <div class="hm-hint"><span>${list.length} dự án</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>`
          : filterLabels.length || all.length ? spFilteredEmpty('dự án', filterLabels.length ? filterLabels : [CPX_VIEWS[0][1]])
          : uiEmpty(spCan('editor') ? 'Chưa có dự án nào. Bước 1: bấm “Thêm dự án” hoặc “Nhập Excel”. Bước 2: thêm hạng mục kèm số năm bảo hành. Bước 3: duyệt để sinh Opex gia hạn.' : 'Chưa có dự án nào. Quyền chỉnh sửa do quản trị viên cấp.',
            '<button class="btn btn-ghost btn-sm" type="button" data-open-guide>Hướng dẫn</button>')}
      </div>
      <div class="hm-detail sp-detail" id="cpxDetail" aria-live="polite" aria-labelledby="spPaneTitle">${rows ? uiNote('Đang mở…') : uiEmpty('Chọn một dự án ở danh sách bên trái.')}</div>
    </section>`;
  refreshIcons();
}

/* Waiting for approval first. Narrowed by year / search the answer is not about the whole register, so never "AN TOÀN". */
function cpxVerdict(all, list, total, opex, f) {
  const narrowed = f.fy || f.q || f.step, drafts = all.filter(p => p.status === 'draft');
  const inList = list.filter(p => p.status === 'draft').length;
  const meta = `${list.length} dự án theo danh sách đang lọc (${f.fy ? `FY ${f.fy}` : 'mọi năm'}${inList ? `, gồm ${inList} nháp` : ''}) · ${uiMoney(total, 'VND', 3)} sau VAT · Opex gia hạn ${uiMoney(opex, 'VND', 3)}`;
  if (drafts.length) return spLinkVerdict('warn', meta, `Duyệt ${esc(drafts.length)} dự án Capex đang chờ, đầu tiên ${spRecLink('budget/capex', drafts[0].code)}.`, [], 'Kết luận Capex', '', 'Chờ duyệt');
  if (narrowed) return uiVerdict('info', meta, 'Không có dự án chờ duyệt trong phần đang lọc.', [], 'Kết luận Capex');
  return spLinkVerdict('ok', meta, 'Không có dự án chờ duyệt.', [], 'Kết luận Capex', '', 'Không chờ duyệt');
}

const cpxApply = async () => { spFilterSave('capex', cpxState.filter, CPX_DEFAULT); await cpxLoad(); await cpxShow(); };
function cpxExport(btn) {
  const f = cpxState.filter, list = cpxState.list || [];
  return uiExportList({ btn, filename: 'ICO_Chi_phi_Capex', title: 'Dự án Capex',
    cols: [{ key: 'code', label: 'Mã' }, { key: 'name', label: 'Dự án' }, { key: 'fy', label: 'Năm tài chính' }, { key: 'goLive', label: 'Ngày đưa vào dùng' }, { key: 'status', label: 'Trạng thái' },
      { key: 'items', label: 'Hạng mục', fmt: 'int' }, { key: 'amount', label: 'Giá trị sau VAT (đ)', fmt: 'int' }, { key: 'opexN', label: 'Khoản Opex', fmt: 'int' },
      { key: 'opex', label: 'Opex gia hạn (đ)', fmt: 'int' }, { key: 'owner', label: 'Người phụ trách' }],
    rows: list.map(p => ({ code: p.code, name: p.name, fy: `FY ${p.fiscalYear}`, goLive: p.goLiveDate ? spDate(p.goLiveDate) : '', status: (CPX_STATUS[p.status] || ['', p.statusLabel])[1],
      items: p.itemCount, amount: Number(p.amountGross) || 0, opexN: p.opexCount || 0, opex: Number(p.opexGross) || 0, owner: p.ownerName || '' })),
    notes: [['Trạng thái', f.status !== 'all' && (CPX_VIEWS.find(([k]) => k === f.status) || [])[1]], ['Năm tài chính', f.fy && `FY ${f.fy}`], ['Tìm', f.q], ['Bước', f.step && (cpxState.stepLabel || f.step)]] });
}
function cpxBind() {
  if (cpxState.bound) return;
  cpxState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('change', async (e) => {
    const el = e.target.closest('[data-cpx-filter]');
    if (!el || el.dataset.cpxFilter === 'q') return;
    cpxState.filter[el.dataset.cpxFilter] = el.value;
    await cpxApply();
  });
  mount.addEventListener('input', spSearchHandler('[data-cpx-filter="q"]', async (q) => { cpxState.filter.q = q; await cpxApply(); }));
  mount.addEventListener('click', (e) => {
    if (spState.sub === 'capex' && e.target.closest('[data-sp-filter-clear]')) { Object.assign(cpxState.filter, CPX_DEFAULT); cpxState.stepLabel = ''; return cpxApply(); }
    const skip = e.target.closest('[data-sp-skip]');
    if (skip) return $(skip.dataset.spSkip)?.focus();
    const view = e.target.closest('[data-cpx-view]');
    if (view) {   // the status is filtered client-side on `all`: no request
      cpxState.filter.status = view.dataset.cpxView; spFilterSave('capex', cpxState.filter, CPX_DEFAULT);
      cpxState.list = (cpxState.all || []).filter(p => cpxIn(cpxState.filter.status, p));
      return cpxShow();
    }
    const xb = e.target.closest('[data-cpx-xlsx]');
    if (xb) return cpxExport(xb);
    const row = e.target.closest('[data-cpx-code]');
    if (row) return cpxOpenDetail(row.dataset.cpxCode);
    if (e.target.closest('[data-cpx-new]')) return cpxOpenForm(null);
  });
  mount.addEventListener('keydown', (e) => {
    if (spState.sub !== 'capex' || !e.target.closest('#cpxList')) return;
    uiListKeys(e, 'cpxCode', cpxState.selected, (code, focus) => cpxOpenDetail(code, focus));
  });
}

async function cpxRefresh({ open } = {}) {
  const inCapex = appState.view === 'spend' && spState.sub === 'capex';
  if (inCapex) {
    await Promise.all([spLoadMeta(true), cpxLoad()]);
    if (open) cpxState.selected = open;
    await cpxShow();
  } else {
    await spLoadMeta(true);
    if (appState.view === 'spend') spRefresh();
  }
  if (open && !(inCapex && uiWide() && (cpxState.list || []).some(p => p.code === open))) await cpxOpenDetail(open);
}

function cpxPlanCell(it) {
  if (!it.plan) return `<span class="muted-sub bk-wrap">${esc(it.noPlanReason || '—')}</span>`;
  return `${spDate(it.plan.startDate)} · FY ${esc(it.plan.fiscalYear)}<span class="muted-sub">${spMoney(it.plan.amountGross)}${it.effectivePct !== null ? ` (${esc(it.effectivePct)}\u00a0% giá trị)` : ' (nhập tay)'}</span>`;
}

/* ---------- Detail ---------- */
async function cpxOpenDetail(code, focus) {
  const stale = spOpenToken();
  let p;
  try { await spLoadMeta(); p = await api.spendCapex.getProject(code); }
  catch (err) { if (!stale()) spOpenFailed('#cpxDetail', err); return; }
  if (stale()) return;
  spRecent('capex', p.code, p.name);
  if ($('#cpxDetail') && uiWide()) spCloseDialog();   // the pane takes over
  const canConfirm = spCan('approver');
  const nx = spNext(p.workflow);
  const itemRows = p.items.map(it => {
    const o = it.opex;
    const st = o ? CPX_OPEX_STATE[o.state] : null;
    const opexCell = o ? `${spRefLink(o.code)}
        ${spPill(st[0], st[1])}${o.differsFromPlan ? ` ${spPill('bad', 'Lệch kế hoạch')}` : ''}<span class="muted-sub">${spMoney(o.amountGross)} · FY ${esc(o.fiscalYear)}</span>`
      : (p.generating && it.plan ? '<span class="muted-sub">Chưa sinh</span>' : '—');
    const box = canConfirm && o && o.state === 'managed'
      ? `<input type="checkbox" data-cpx-pick="${esc(o.code)}" aria-label="Chọn ${esc(o.code)} để xác nhận">` : '';
    return `<tr><td class="stack-actions">${box}</td>
      <td class="wrap" data-label="Hạng mục">${esc(it.description)}<span class="muted-sub">${esc(it.categoryName || '')} · ${esc(it.vendorName || 'chưa có NCC')}</span>
        <span class="muted-sub">${it.coverageYears ? `Đi kèm ${esc(it.coverageYears)} năm` : 'Không có thời hạn đi kèm'} · từ ${spDate(it.startDate || p.goLiveDate)}</span></td>
      <td class="num" data-label="Giá trị sau VAT">${spMoney(it.amountGross)}</td>
      <td data-label="Gia hạn dự kiến">${cpxPlanCell(it)}</td><td data-label="Opex">${opexCell}</td></tr>`;
  }).join('');
  const orphans = p.orphanOpex.length ? `<h3 class="sp-h">Opex của dự án không còn gắn hạng mục</h3>
    <p class="panel-sub">Hạng mục đã bị xoá sau khi khoản Opex được xác nhận hoặc sửa tay — xem lại và ngừng nếu không còn cần.</p>
    <ul class="sp-files">${p.orphanOpex.map(o => `<li>${spRefLink(o.code)} ${esc(o.title)} <span class="muted-sub">FY ${esc(o.fiscalYear)} · ${spMoney(o.amountGross)}</span></li>`).join('')}</ul>` : '';
  const dl = (label, value) => `<div class="sp-dl-item"><dt>${label}</dt><dd>${value}</dd></div>`;
  const body = `
    ${spFlowHtml(p.workflow)}
    ${p.generating ? `<div class="sp-detail-head">${spStatus(...(CPX_STATUS[p.status] || ['na', p.statusLabel]))}</div>` : '<div class="insight-box"><strong>Dự án nháp.</strong> Cột “Gia hạn dự kiến” là bản xem trước; Opex chỉ được sinh khi người có quyền Duyệt duyệt dự án.</div>'}
    <dl class="sp-dl">
      ${dl('Năm tài chính', `FY ${esc(p.fiscalYear)}`)}
      ${dl('Ngày đưa vào dùng' + uiInfo('Còn gọi là go-live. Thời hạn bảo hành và kỳ Opex gia hạn tính từ ngày này.', 'Ngày đưa vào dùng'), spDate(p.goLiveDate))}
      ${dl('Giá trị trước VAT', spMoney(p.amountNet))}
      ${dl('Giá trị sau VAT', `<b>${spMoney(p.amountGross)}</b>`)}
      ${dl('Trung tâm chi phí', esc(p.costCenterName || '—'))}
      ${dl('Người phụ trách', esc(p.ownerName || '—'))}
      ${dl('Cập nhật', `${esc(p.updatedBy || p.createdBy)} · ${esc(spTime(p.updatedAt || p.createdAt))}`)}
    </dl>
    ${p.description ? `<p class="sp-desc">${esc(p.description)}</p>` : ''}
    <h3 class="sp-h">Hạng mục và Opex gia hạn${uiInfo('Tạo khoản Opex gia hạn: khi duyệt dự án, mỗi hạng mục có số năm bảo hành sinh một khoản Opex cho kỳ sau bảo hành, số tiền = % gia hạn × giá trị hạng mục.', 'Opex gia hạn')}</h3>
    <div class="table-scroll table-scroll-flat"><table class="data-table table-stack table-stack-prose cpx-items">
      <thead><tr><th>${canConfirm && p.items.some(i => i.opex && i.opex.state === 'managed') ? 'Chọn' : ''}</th><th>Hạng mục</th><th class="num">Giá trị sau VAT</th><th>Gia hạn dự kiến</th><th>Opex</th></tr></thead>
      <tbody>${itemRows || uiEmptyRow(5, 'Chưa có hạng mục.')}</tbody></table></div>
    <p class="panel-sub">Cột Opex: “Tự theo Capex” = khoản tự cập nhật khi sửa dự án. Đã xác nhận hoặc sửa tay thì không bị ghi đè — nếu kế hoạch đổi sẽ hiện “Lệch kế hoạch”.</p>
    ${orphans}
    ${cpxAssetsHtml(p)}
    ${spRefsHtml(p.refs)}
    ${spExecHtml(p.execution, p.contracts, spCan('approver') ? '<button class="btn btn-ghost btn-sm" type="button" data-pp-import-for="1"><i data-lucide="upload"></i>Nhập tờ trình đã duyệt (PDF)</button>' : '')}
    ${dbLinkedBlock('capex', p.id)}`;
  const moves = (CPX_MOVES[p.status] || []).filter(([, , role]) => spCan(role));
  // closing and confirming Opex are occasional: in ⋯ unless the step bar names no other action
  const rare = [
    ...moves.filter(([to]) => to === 'closed').map(([to, label]) => ({ attr: `data-cpx-move="${esc(to)}"`, label })),
    canConfirm && p.items.some(i => i.opex && i.opex.state === 'managed') && { attr: 'id="cpxConfirm"', label: 'Xác nhận Opex đã chọn' },
  ].filter(Boolean);
  // no wizard step left: the status command (approved → Bắt đầu triển khai) is the step
  const startMove = !(p.workflow && p.workflow.next) && p.status === 'approved' ? CPX_MOVES.approved[0] : null;
  const head = spWfHead(p.workflow, startMove && { label: startMove[1], role: startMove[2] });
  const headMove = startMove ? startMove[0] : nx && nx.action === 'cpx-approve' ? 'approved' : null;   // the step is itself a status move
  const actions = spActionsHtml({
    primary: head.primary ? spBtn(headMove ? `data-cpx-move="${headMove}"` : 'id="cpxNext"', head.primary, 'btn-primary') : '',
    state: head.state,
    secondary: [
      ...moves.filter(([to]) => to !== 'closed' && !(head.primary && to === headMove)).map(([to, label]) => spBtn(`data-cpx-move="${esc(to)}"`, label)),
      spCan('editor') && !(nx && /^pp-(new|open)$/.test(nx.action)) ? spBtn('id="cpxProposal"', 'Soạn tờ trình') : '',
      spCan('editor') && p.status !== 'closed' ? spBtn('id="cpxEdit"', 'Sửa') : '',
      spBtn('id="cpxWorkspace"', 'Mở hồ sơ khoản chi'),
    ],
    more: [...rare, spCan('editor') && { attr: 'id="cpxClone"', label: 'Nhân bản' }, spCan('admin') && { attr: 'id="cpxDelete"', label: 'Xoá', danger: true }] });
  cpxState.selected = p.code;
  spUrlRecord('capex', p.code);
  const host = uiPaneOrDialog('#cpxDetail', esc(p.name), p.code, body, actions, undefined, 'code');
  uiListSelect('#cpxList', 'cpxCode', p.code, focus);
  dbHydrate(host);
  host.onclick = async (e) => {
    if (spHandleRef(e)) return;
    if (e.target.closest('[data-ct-new-for]')) return ctOpenCreate({ kind: 'capex', code: p.code, title: `Hợp đồng ${p.name}` });
    if (e.target.closest('[data-pp-import-for]') && typeof ppOpenImport === 'function') return ppOpenImport({ capexCode: p.code, subject: p.name });
    const mv = e.target.closest('[data-cpx-move]');
    if (mv) {
      if (mv.dataset.cpxMove === 'approved' && !await uiConfirm(cpxApproveText(p), { okLabel: 'Duyệt dự án', danger: false })) return;
      if (mv.dataset.cpxMove === 'draft' && !await uiConfirm('Trả về nháp sẽ xoá các Opex dự kiến chưa xác nhận của dự án. Tiếp tục?', { okLabel: 'Trả về nháp' })) return;
      mv.disabled = true;
      try {
        const r = await api.spendCapex.changeStatus(p.code, { body: { status: mv.dataset.cpxMove } });
        await cpxRefresh({ open: p.code });
        const to = mv.dataset.cpxMove, back = { approved: 'draft', closed: 'in_progress' }[to];
        const head = { approved: `Đã duyệt ${p.code}`, closed: `Đã đóng ${p.code}`, draft: `Đã trả ${p.code} về nháp`, in_progress: `Đã chuyển ${p.code} sang “Đang triển khai”` }[to];
        const undo = back && spCan('approver') && { run: async () => {
          const u = await api.spendCapex.changeStatus(p.code, { body: { status: back } });
          await cpxRefresh({ open: p.code });
          return cpxReconcileText(u.reconcile, `Đã hoàn tác: ${p.code} về “${{ draft: 'Nháp', in_progress: 'Đang triển khai' }[back]}”`);
        } };
        cpxReconcileMsg(r.reconcile, head, { undo });
      } catch (err) { spMsg(err.message); mv.disabled = false; }
    }
  };
  spOnce('#cpxEdit', async () => cpxOpenForm(p));
  spOnce('#cpxClone', async () => cpxOpenForm(null, cpxCloneOf(p, spState.meta), p));
  host.querySelectorAll('[data-cpx-asset-add]').forEach(btn => { btn.onclick = () => cpxAssetPick(p, btn.dataset.cpxAssetAdd); });
  host.querySelectorAll('[data-cpx-asset-rm]').forEach(btn => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await api.spendCapex.setAssets(p.code, { body: { role: btn.dataset.role, add: [], remove: [Number(btn.dataset.cpxAssetRm)] } });
        await cpxRefresh({ open: p.code });
      } catch (err) { spMsg(err.message); btn.disabled = false; }
    };
  });
  spOnce('#cpxReceive', async () => {
    try { await uiRequire('dcassets'); await dcReceive(p, () => cpxRefresh({ open: p.code })); } catch (err) { spMsg(err.message); }
  });
  spOnce('#cpxWorkspace', async () => spOpenWorkspace('capex', p.code));
  spOnce('#cpxNext', async () => spRunNext(nx, 'capex', p.code, p.name));
  spOnce('#cpxProposal', async () => { if (typeof ppOpenCreate === 'function') ppOpenCreate({ capexCode: p.code, subject: p.name }); });
  spOnce('#cpxConfirm', async () => {
    const codes = $$('[data-cpx-pick]:checked').map(b => b.dataset.cpxPick);
    if (!codes.length) { spMsg('Chọn ít nhất một khoản Opex “Tự theo Capex”.'); return; }
    try {
      await api.spendCapex.confirmOpex(p.code, { body: { codes } });
      await cpxRefresh({ open: p.code }); spMsg(`Đã xác nhận ${codes.length} khoản.`, true);
    } catch (err) { spMsg(err.message); }
  });
  spOnce('#cpxDelete', async () => {
    if (!await uiConfirm(`Xoá vĩnh viễn ${p.code}? Các Opex dự kiến chưa xác nhận của dự án cũng bị xoá.`, { okLabel: 'Xoá vĩnh viễn' })) return;
    try {
      await api.spendCapex.deleteProject(p.code);
      spCloseDialog();
      cpxState.selected = '';
      await cpxRefresh();
    }
    catch (err) { spMsg(err.message); }
  });
}

/* What approving writes, said before it is written (same weight as approving a tờ trình). */
function cpxApproveText(p) {
  const gen = p.items.filter(it => it.plan), total = gen.reduce((s, it) => s + (Number(it.plan.amountGross) || 0), 0);
  const open = (p.refs?.proposals || []).filter(r => r.status !== 'approved' && r.status !== 'rejected');
  return [`Duyệt ${p.code} “${p.name}”, giá trị ${spMoney(p.amountGross)} sau VAT?`,
    gen.length ? `Sẽ tạo ${uiNumber(gen.length)} khoản Opex gia hạn dự kiến, tổng ${spMoney(total)}.` : 'Không sinh khoản Opex nào.',
    ...open.map(r => `Tờ trình ${r.code} còn ở trạng thái “${r.statusLabel}”.`),
    'Hoàn tác được bằng nút “Hoàn tác” ngay sau đó.'].join(' ');
}

function cpxReconcileText(r, head) {
  const parts = [];
  if (r?.created.length) parts.push(`sinh ${r.created.length} Opex`);
  if (r?.updated.length) parts.push(`cập nhật ${r.updated.length}`);
  if (r?.removed.length) parts.push(`xoá ${r.removed.length}`);
  if (r?.kept.length) parts.push(`giữ nguyên ${r.kept.length} khoản đã xác nhận / sửa tay`);
  return `${head}${parts.length ? ` · Opex dự kiến: ${parts.join(', ')}.` : ''}`;
}
const cpxReconcileMsg = (r, head, opts) => spMsg(cpxReconcileText(r, head), true, null, opts);

/* ---------- Create / edit ---------- */
function cpxItemRow(m, it = {}) {
  const cats = m.categories.filter(c => c.active || c.id === it.categoryId);
  return `<div class="cpx-item" data-item-id="${esc(it.id || '')}">
    <div class="cpx-item-grid">
      <label class="field"><span>Loại</span><select required data-i="categoryId">${uiOption('', '— Chọn —', it.categoryId || '')}${cats.map(c => uiOption(c.id, `${c.name}${c.renewalPct !== null ? ` (${c.renewalPct}\u00a0%)` : ''}`, it.categoryId)).join('')}</select></label>
      <label class="field cpx-span2"><span>Mô tả hạng mục</span><input required type="text" data-i="description" maxlength="255" value="${esc(it.description || '')}" placeholder="Vd: 4 máy chủ Dell R760"></label>
      <label class="field"><span>Nhà cung cấp</span><input type="text" data-i="vendorName" list="spVendorList" maxlength="255" value="${esc(it.vendorName || '')}"></label>
      <label class="field"><span data-tip="Chỉ để ghi nhận: số tiền là thành tiền của cả hạng mục, không nhân với số lượng.">Số lượng</span><input type="number" data-i="quantity" min="1" step="1" value="${esc(it.quantity ?? 1)}"></label>
      <label class="field"><span>Thành tiền trước VAT (đ)</span><input required type="number" data-money data-i="amountNet" min="0" step="1" value="${esc(it.amountNet ?? '')}"></label>
      <label class="field"><span>VAT (%)</span><input type="number" data-i="vatPct" min="0" max="100" step="0.01" value="${esc(it.vatPct ?? 10)}"></label>
      <label class="field"><span>Bảo hành / license (năm)</span><input type="number" data-i="coverageYears" min="0" max="10" step="1" value="${esc(it.coverageYears ?? 0)}"></label>
      <label class="field"><span data-tip="Để trống = ngày đưa vào dùng của dự án.">Bắt đầu bảo hành</span><input data-date data-i="startDate" value="${esc(it.startDate || '')}"></label>
      <label class="field"><span>% gia hạn</span><input type="number" data-i="renewalPct" min="0" max="100" step="0.01" value="${esc(it.renewalPct ?? '')}" placeholder="Theo loại"></label>
      <label class="field"><span>Hoặc số tiền gia hạn (đ)</span><input type="number" data-money data-i="renewalAmount" min="0" step="1" value="${esc(it.renewalAmount ?? '')}" placeholder="Tự tính"></label>
    </div>
    <div class="cpx-item-foot"><span class="muted-sub bk-wrap" data-i-preview></span>
      <button class="btn btn-ghost btn-sm btn-danger" type="button" data-cpx-item-del>Bỏ hạng mục</button></div>
  </div>`;
}

function cpxCollect(p) {
  const form = $('#cpxForm');
  const v = (n) => form.querySelector(`[name="${n}"]`).value.trim();
  const out = { name: v('name'), fiscalYear: v('fiscalYear') ? Number(v('fiscalYear')) : null, goLiveDate: v('goLiveDate') || null,
    costCenterId: v('costCenterId') ? Number(v('costCenterId')) : null, ownerName: v('ownerName'), description: v('description') };
  out.items = $$('#cpxItems .cpx-item').map(row => {
    const g = (k) => row.querySelector(`[data-i="${k}"]`).value.trim();
    const num = (k) => (g(k) === '' ? null : Number(g(k)));
    const item = { categoryId: num('categoryId'), description: g('description'), vendorName: g('vendorName'), quantity: num('quantity'), amountNet: num('amountNet'),
      vatPct: num('vatPct'), coverageYears: num('coverageYears') || 0, startDate: g('startDate') || null,
      renewalPct: num('renewalPct'), renewalAmount: num('renewalAmount') };
    if (row.dataset.itemId) item.id = Number(row.dataset.itemId);
    return item;
  });
  if (p) out.rowVersion = p.rowVersion;
  return out;
}

/* The project part of cpxCollect, rebuilt from a loaded project (edit undo). Items go back only while the item set is unchanged:
   a removed item cannot be re-sent by id. */
function cpxBodyOf(p, withItems) {
  const out = { name: p.name, fiscalYear: p.fiscalYear || null, goLiveDate: p.goLiveDate || null, costCenterId: p.costCenterId || null,
    ownerName: p.ownerName || '', description: p.description || '' };
  if (withItems) out.items = p.items.map(i => ({ id: i.id, categoryId: i.categoryId, description: i.description, vendorName: i.vendorName || '',
    quantity: i.quantity, amountNet: i.amountNet, vatPct: i.vatPct, coverageYears: i.coverageYears || 0, startDate: i.startDate || null,
    renewalPct: i.renewalPct ?? null, renewalAmount: i.renewalAmount ?? null }));
  return out;
}

/* Prefill of "Nhân bản": items without id or cover start date; go-live, fiscal year, status and devices stay behind. */
function cpxCloneOf(p, meta) {
  const { items, ...body } = cpxBodyOf(p, true);
  return { ...body, name: uiCloneName(p.name, 255), fiscalYear: null, goLiveDate: null, costCenterId: spActiveId(meta.costCenters, p.costCenterId),
    items: items.map(({ id, startDate, ...i }) => ({ ...i, categoryId: spActiveId(meta.categories, i.categoryId) })) };
}

async function cpxOpenForm(p, prefill, from) {
  const m = spState.meta, v = p || prefill || { items: [] };
  const body = `<form id="cpxForm" class="sp-form" novalidate>
    ${from ? `<p class="insight-box">Đã chép tên, mô tả, trung tâm chi phí, người phụ trách và các hạng mục của <b>${esc(from.code)}</b>. Không chép ngày đưa vào dùng, năm tài chính, ngày bắt đầu bảo hành và thiết bị — nhập ngày đưa vào dùng hoặc năm tài chính trước khi lưu.</p>` : ''}
    <div class="src-grid">
      <label class="field sp-span2"><span>Tên dự án</span><input required name="name" maxlength="255" value="${esc(v.name || '')}" placeholder="Vd: Mở rộng cụm PROD 2026"></label>
      <label class="field"><span data-tip="Ngày đưa vào dùng. Năm tài chính và kỳ bảo hành tính từ ngày này.">Ngày đưa vào dùng</span><input data-date name="goLiveDate" value="${esc(v.goLiveDate || '')}"></label>
      <label class="field"><span data-tip="FY: kỳ ngân sách 12 tháng. Để trống = tự tính từ ngày đưa vào dùng.">Năm tài chính</span><input type="number" name="fiscalYear" min="2000" max="2100" value="${esc(v.fiscalYear || '')}" placeholder="Tự tính từ ngày dùng"></label>
      <label class="field"><span>Trung tâm chi phí</span><select name="costCenterId">${uiOption('', '—', v.costCenterId || '')}${m.costCenters.filter(c => c.active || c.id === v.costCenterId).map(c => uiOption(c.id, `${c.code} — ${c.name}`, v.costCenterId)).join('')}</select></label>
      <label class="field"><span>Người phụ trách</span><input name="ownerName" maxlength="128" value="${esc(v.ownerName || '')}"></label>
      <label class="field sp-span2"><span>Mô tả</span><textarea name="description" rows="2" maxlength="5000">${esc(v.description || '')}</textarea></label>
    </div>
    <h3 class="sp-h">Hạng mục</h3>
    <p class="panel-sub">Gia hạn bắt đầu ngày sau khi hết thời hạn đi kèm; số tiền = % gia hạn × giá trị trước VAT (hoặc số nhập tay). Bấm “Xem trước Opex” để kiểm tra trước khi lưu.</p>
    <div id="cpxItems">${(v.items.length ? v.items : [{}]).map(it => cpxItemRow(m, it)).join('')}</div>
    <div class="sim-actions"><button class="btn btn-ghost btn-sm" type="button" id="cpxItemAdd"><i data-lucide="plus"></i>Thêm hạng mục</button>
      <button class="btn btn-secondary btn-sm" type="button" id="cpxPreview">Xem trước Opex</button></div>
    <datalist id="spVendorList">${m.vendors.filter(x => x.active).map(x => `<option value="${esc(x.name)}"></option>`).join('')}</datalist>
  </form>`;
  uiPanelDialog(p ? `Sửa ${esc(p.code)}` : from ? `Nhân bản từ ${esc(from.code)}` : 'Thêm dự án Capex', body,
    `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
     <button class="btn btn-primary btn-sm" type="button" id="cpxSave" data-validate>Lưu</button>`);
  if (from) uiSelectName($('#cpxForm [name="name"]'));
  $('#cpxItemAdd').onclick = () => { $('#cpxItems').insertAdjacentHTML('beforeend', cpxItemRow(m)); refreshIcons(); };
  $('#cpxItems').onclick = (e) => { const b = e.target.closest('[data-cpx-item-del]'); if (b) b.closest('.cpx-item').remove(); };
  spOnce('#cpxPreview', async () => {
    try {
      const r = await api.spendCapex.preview({ body: cpxCollect(null) });
      const rows = $$('#cpxItems .cpx-item');
      r.items.forEach(x => {
        const el = rows[x.index] && rows[x.index].querySelector('[data-i-preview]');
        if (!el) return;
        el.textContent = x.plan
          ? `→ Opex gia hạn từ ${spDate(x.plan.startDate)} đến ${spDate(x.plan.endDate)}, FY ${x.plan.fiscalYear}: ${spMoney(x.plan.amountNet)} trước VAT, ${spMoney(x.plan.amountGross)} sau VAT${x.effectivePct !== null ? ` (${x.effectivePct}\u00a0%)` : ''}`
          : `→ Không sinh Opex: ${x.noPlanReason}`;
      });
      spMsg('');
    } catch (err) { spMsg(err.message); }
  });
  spOnce('#cpxSave', async () => {
    try {
      const saved = await (p ? api.spendCapex.updateProject(p.code, { body: cpxCollect(p) }) : api.spendCapex.createProject({ body: cpxCollect(p) }));
      spCloseDialog();
      await cpxRefresh({ open: saved.code });
      let undo, head = `Đã lưu ${saved.code}`;
      if (p) {
        const same = saved.items.length === p.items.length && saved.items.every(i => p.items.some(o => o.id === i.id));
        if (!same) head += ' (Hoàn tác không khôi phục hạng mục đã thêm / bỏ)';
        const old = cpxBodyOf(p, same);
        undo = { reopen: () => cpxOpenDetail(saved.code), run: async () => {
          await api.spendCapex.updateProject(saved.code, { body: { ...old, rowVersion: saved.rowVersion } });
          await cpxRefresh({ open: saved.code });
        } };
      }
      cpxReconcileMsg(saved.reconcile, head, { undo });
    } catch (err) { spMsg(err, false, null, { form: $('#cpxForm') }); }
  });
}


/* DX-6: devices the project replaces (old) and the devices bought with it (new). */
const CPX_ROLES = { replaced: ['Thiết bị được thay', 'Chưa gắn thiết bị cũ nào. Áp dụng Kế hoạch năm sau (dòng “Thay thế thiết bị”) tự gắn; ngoài ra thêm tay.'],
  new: ['Thiết bị mua mới', 'Chưa gắn thiết bị mới. Máy đã có trong Thiết bị Data Center thì bấm Thêm; máy vừa giao thì quản trị viên bấm Nhận theo lô.'] };

function cpxAssetsHtml(p) {
  const edit = spCan('editor') && p.status !== 'closed';
  const block = (role) => {
    const rows = (p.assets || {})[role] || [], [title, empty] = CPX_ROLES[role];
    const body = rows.map(a => `<tr><td data-label="Thiết bị">${uiDeviceLink(a)}<span class="muted-sub">${esc([a.model, a.serial ? `SN ${a.serial}` : ''].filter(Boolean).join(' · '))}</span></td>
      <td data-label="Vị trí">${a.rackText ? `<a class="inline-link" href="${uiRackHref(a.rackId)}">${esc(a.rackText)}</a>` : '—'}</td>
      <td data-label="Tuổi">${esc(a.ageText || '—')}${a.removed ? '<span class="muted-sub">Đã thanh lý</span>' : ''}</td>
      <td class="stack-actions">${edit ? `<button class="btn btn-ghost btn-sm" type="button" data-cpx-asset-rm="${esc(String(a.id))}" data-role="${role}" aria-label="Gỡ ${esc(a.deviceId || '')}">Gỡ</button>` : ''}</td></tr>`).join('');
    return `<h3 class="sp-h">${title} (${fmtInt(rows.length)})${edit ? ` <button class="btn btn-ghost btn-sm" type="button" data-cpx-asset-add="${role}"><i data-lucide="plus"></i>Thêm</button>${role === 'new' && uiCanEdit('dcim') ? '<button class="btn btn-ghost btn-sm" type="button" id="cpxReceive"><i data-lucide="package-plus"></i>Nhận theo lô</button>' : ''}` : ''}</h3>
      ${rows.length ? `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><caption class="sr-only">${title}</caption>
        <thead><tr><th>Thiết bị</th><th>Vị trí</th><th>Tuổi</th><th></th></tr></thead><tbody>${body}</tbody></table></div>` : `<p class="panel-sub">${empty}</p>`}`;
  };
  return block('replaced') + block('new');
}

async function cpxAssetPick(p, role) {
  let items;
  try { items = (await api.dcAssets.listAssets()).items.filter(a => !a.component); } catch (err) { spMsg(err.message); return; }
  const taken = new Set(Object.values(p.assets || {}).flat().map(a => a.id));
  const pool = items.filter(a => !taken.has(a.id));
  const label = (a) => [a.deviceId, a.model, a.serial ? `SN ${a.serial}` : '', a.removed ? 'đã thanh lý' : ''].filter(Boolean).join(' · ');
  const chosen = new Set();
  const list = (q) => {
    const k = q.trim().toLowerCase();
    const hit = pool.filter(a => !k || label(a).toLowerCase().includes(k)).slice(0, 200);
    return hit.map(a => `<li><label class="ms-opt"><input type="checkbox" value="${esc(String(a.id))}" data-cpx-pick-dev${chosen.has(a.id) ? ' checked' : ''}><span class="ms-opt-label">${esc(label(a))}</span></label></li>`).join('')
      || '<li class="muted-sub">Không có thiết bị khớp.</li>';
  };
  uiPanelDialog(esc(`${CPX_ROLES[role][0]} — ${p.code}`), `
    <label class="field"><span>Tìm thiết bị</span><input type="search" id="cpxPickFind" placeholder="Mã, model hoặc SN"></label>
    <ul class="ms-list" id="cpxPickList">${list('')}</ul>
    <p class="panel-sub">Hiện tối đa 200 thiết bị khớp; thiết bị đã gắn với dự án không hiện.</p>`,
    '<button class="btn btn-primary" type="button" id="cpxPickSave">Thêm thiết bị đã chọn</button>');
  $('#cpxPickList').onchange = (e) => {
    const b = e.target.closest('[data-cpx-pick-dev]');
    if (b) { if (b.checked) chosen.add(Number(b.value)); else chosen.delete(Number(b.value)); }
  };
  $('#cpxPickFind').oninput = (e) => { $('#cpxPickList').innerHTML = list(e.target.value); };
  $('#cpxPickSave').onclick = async () => {
    if (!chosen.size) { $('#spDialogMsg').textContent = 'Chọn ít nhất một thiết bị.'; return; }
    try {
      await api.spendCapex.setAssets(p.code, { body: { role, add: [...chosen], remove: [] } });
      spCloseDialog();
      await cpxRefresh({ open: p.code });
      spMsg(`Đã thêm ${chosen.size} thiết bị.`, true);
    } catch (err) { $('#spDialogMsg').textContent = err.message; }
  };
}
