/* =========================================================
   Quản lý thông tin → Nhu cầu hạ tầng → Yêu cầu ServiceDesk (ICO v2 G7b): requests read from ServiceDesk Plus,
   the review queue (body table → resource lines), the original body side by side with the result, approve / skip,
   new table labels. Data: api.itsm requests / labels. Decisions and labels: admin only (server-checked).
   The original body is shown in an iframe with sandbox="" (no script, no form, no navigation) from server-cleaned HTML.
   ========================================================= */
const itsmState = { status: 'review', kind: '', q: '', sel: '', link: '', dseq: 0, cur: null, stats: null, projects: null, qual: null, sub: 'requests', year: 0, pv: { status: '', month: '', open: new Set(), data: null }, more: {}, order: [], others: 0 };
const ITSM_FILTERS = ['status', 'kind', 'q'];

const itsmStatusText = (r) => r.parseStatus === 'failed' ? 'Bỏ qua' : r.reviewedAt ? 'Đã duyệt' : r.parseLabel;
const ITSM_STATUS = { review: 'Chờ duyệt', parsed: 'Đọc tự động', reviewed: 'Đã duyệt', failed: 'Bỏ qua', all: 'Tất cả' };

/* The listed requests (all of d.items, not only what is drawn) as an Excel sheet; text = what the list shows. */
async function itsmExport(btn) {
  const d = itsmState.list, kind = d.kinds.find(k => k.key === itsmState.kind);
  await uiExportList({ btn, filename: 'ICO_Yeu_cau_ServiceDesk', title: 'Yêu cầu ServiceDesk',
    cols: [{ key: 'reqId', label: 'Mã phiếu' }, { key: 'subject', label: 'Tiêu đề' }, { key: 'kind', label: 'Loại yêu cầu' }, { key: 'status', label: 'Trạng thái' },
      { key: 'requester', label: 'Người yêu cầu' }, { key: 'createdAt', label: 'Ngày tạo' }],
    rows: d.items.map(r => ({ reqId: r.reqId, subject: r.subject || '', kind: r.kindLabel, status: itsmStatusText(r), requester: r.requester || '', createdAt: uiDateText(r.createdAt) })),
    notes: [['Tìm', itsmState.q], ['Trạng thái', ITSM_STATUS[itsmState.status]], ['Loại yêu cầu', kind && kind.label], d.truncated && ['Giới hạn', `Chỉ gồm ${fmtInt(d.items.length)} yêu cầu mới nhất.`]] });
}

function itsmNum(v) { return v === null || v === undefined ? '' : String(v); }

async function renderItsmView(how) {
  const mount = $('#itsmMount');
  if (!mount) return;
  itsmBind(mount);
  const hp = uiHashParams(), id = hp.get('id') || '';
  if (itsmState.sub === 'requests') for (const k of ITSM_FILTERS) if (hp.has(k)) itsmState[k] = hp.get(k);     // ?status= ?kind= ?q=
  // a redraw under an open phone sheet keeps it (D7)
  if (!how) { how = uiListEntry(itsmState, id); if (how === 'pick' && mount.querySelector('.hm-split.hm-open')) how = 'keep'; }
  else if (id) itsmState.sel = id;
  const keep = uiSheetKeep(mount);
  itsmState.cur = null;
  mount.innerHTML = uiLoading();
  try {
    if (itsmState.sub === 'provision') { await itsmProvRender(mount); return; }
    if (itsmState.sub !== 'requests') { await itsmAnnualRender(mount); return; }
    itsmState.qual = null;      // a full read: the stats and the reader quality change with it
    let list;
    [list, itsmState.stats, itsmState.projects] = await Promise.all([itsmList(), api.itsm.requestStats({ query: { months: 12 } }), api.itsm.projects()]);
    itsmReqRender(mount, how, keep, list);
  } catch (err) { mount.innerHTML = uiError(err.message); keep(); }
}

async function itsmList() {
  const list = await api.itsm.requests({ query: new URLSearchParams(ITSM_FILTERS.filter(k => itsmState[k]).map(k => [k, itsmState[k]])) });
  // nothing under this status: say what the other statuses hold
  list.others = !list.items.length && itsmState.status !== 'all' && itsmState.q
    ? (await api.itsm.requests({ query: new URLSearchParams(['kind', 'q'].filter(k => itsmState[k]).map(k => [k, itsmState[k]]).concat([['status', 'all']])) })).items.length : 0;
  return list;
}

/* A filter changed: read only the list; the stats, projects and reader quality on screen stay. */
async function itsmRefilter(mount, how) {
  const seq = itsmState.lseq = (itsmState.lseq || 0) + 1;
  let list;
  try { list = await itsmList(); }
  catch (err) { if (seq === itsmState.lseq) mount.innerHTML = uiError(err.message); return; }
  if (seq !== itsmState.lseq) return;      // a newer keystroke asked again
  const keep = uiSheetKeep(mount), old = mount.querySelector('#itsmQ'), typing = old && document.activeElement === old;
  const value = old && old.value, pos = old && old.selectionStart;
  itsmReqRender(mount, how, keep, list);
  if (typing) { const q = mount.querySelector('#itsmQ'); q.value = value; q.focus({ preventScroll: true }); q.setSelectionRange(pos, pos); }
}

function itsmFilterSet(mount, key, value) {
  if (itsmState[key] === value) return;
  itsmState[key] = value;
  uiSetHashParams(Object.fromEntries(ITSM_FILTERS.map(k => [k, itsmState[k]])));
  itsmRefilter(mount, 'pick');
}

/* Reader quality (admin): auto-read share, unknown labels, hand-edit rate, per-field precision / recall on the labelled set,
   plus the learned label proposals dialog. Data: api.itsm parser-stats / label-proposals. */
const itsmQPct = (v, ratio = true) => v === null || v === undefined ? '—' : `${uiNumber(ratio ? v * 100 : v, 1)}\u00a0%`;   // API: autoPct / exactPct are 0–100, the rest 0–1
const ITSM_REASON = { learned: (p) => `học từ sửa tay · ${uiNumber(p.requests)} phiếu`, similar: (p) => `gần giống nhãn đã biết · ${uiNumber(p.score, 2)}`, value_type: () => 'theo kiểu giá trị' };

async function itsmQualityHtml() {
  let body, pending;
  try {
    const q = await api.itsm.parserStats();
    const ev = q.eval || {};
    const fields = Object.entries(ev.fields || {}).map(([f, m]) => `<tr><td>${esc((q.fieldLabels || {})[f] || f)}</td><td class="num">${itsmQPct(m.precision)}</td><td class="num">${itsmQPct(m.recall)}</td></tr>`).join('');
    body = `<div class="kpi-strip"><div class="kpi-cell"><div class="kpi-l">Tự đọc (phiếu có bảng)</div><div class="kpi-v">${itsmQPct(q.autoPct, false)}</div></div>
        <div class="kpi-cell"><div class="kpi-l">Đọc được, còn nhãn lạ</div><div class="kpi-v">${uiNumber(q.parsedWithUnknown)}</div></div>
        <div class="kpi-cell"><div class="kpi-l">Phải sửa tay</div><div class="kpi-v">${itsmQPct(q.editRate)}</div></div>
        <div class="kpi-cell"><div class="kpi-l">Phiếu mẫu đã duyệt tay</div><div class="kpi-v">${uiNumber(ev.cases)}<span class="muted-sub">bỏ qua ${uiNumber(ev.skipped)}</span></div></div></div>
      ${fields && ev.cases ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Trường</th><th class="num">Độ chính xác</th><th class="num">Độ phủ</th></tr></thead><tbody>${fields}</tbody></table></div>` : uiNote('Chưa có phiếu đã duyệt để đo theo trường.')}`;
    pending = q.proposalsPending;
  } catch (err) { body = uiNote(`Chưa đọc được số đo chất lượng: ${err.message}`, 'warn'); }
  return itsmFold('quality', 'Chất lượng đọc phiếu', pending ? `${uiNumber(pending)} nhãn chờ duyệt` : '',
    `<p><button class="btn btn-secondary btn-sm" type="button" data-itsm-proposals>Đề xuất nhãn${pending === undefined ? '' : ` (${uiNumber(pending)})`}</button></p>${body}`);
}

function itsmProposalRow(p, fields) {
  const ex = (p.examples || []).slice(0, 3).map(e => `<a href="#/demand?id=${encodeURIComponent(e.requestId)}">#${esc(e.reqId)}</a>: ${(e.values || []).slice(0, 3).map(v => `<span class="mono">${esc(v)}</span>`).join(' · ')}`).join('<br>');
  const reason = (ITSM_REASON[p.reason] || (() => p.reason))(p);
  return `<tr data-prop="${p.id}"><td><input type="checkbox" data-prop-pick aria-label="Chọn nhãn ${esc(p.label)}"></td>
    <td><b>${esc(p.label)}</b><span class="muted-sub">${uiTag(reason)}</span></td>
    <td><select data-prop-tpl aria-label="Mẫu phiếu cho nhãn ${esc(p.label)}"><option value="">Mọi mẫu</option>${p.template ? `<option value="${esc(p.template)}" selected>${esc(p.template)}</option>` : ''}</select></td>
    <td><select data-prop-field aria-label="Trường cho nhãn ${esc(p.label)}">${fields.map(f => `<option value="${esc(f.key)}"${f.key === p.field ? ' selected' : ''}>${esc(f.label)}</option>`).join('')}</select></td>
    <td>${ex || '—'}</td>
    <td><select data-prop-act aria-label="Quyết định cho nhãn ${esc(p.label)}"><option value="approve">Duyệt</option><option value="ignore">Bỏ qua</option><option value="reject">Từ chối</option></select></td></tr>`;
}

async function itsmProposalsDialog() {
  const ui = uiDialog('itsmPropDlg', { title: 'Đề xuất nhãn' });
  ui.body.innerHTML = uiLoading();
  ui.open();
  let d;
  try { d = await api.itsm.labelProposals({ query: { status: 'pending' } }); }
  catch (err) { ui.body.innerHTML = uiError(err.message); return; }
  if (!d.proposals.length) { ui.body.innerHTML = uiEmpty('Chưa có nhãn nào cần duyệt.'); return; }
  ui.body.innerHTML = `<p class="panel-sub">Chỉ nhãn có bằng chứng từ phiếu thật mới được đề xuất; không có gì tự áp dụng. Tick các dòng rồi bấm Áp dụng.</p>
    <div class="table-scroll"><table class="data-table"><thead><tr><th></th><th>Nhãn</th><th>Mẫu phiếu</th><th>Trường</th><th>Ví dụ</th><th>Quyết định</th></tr></thead>
    <tbody>${d.proposals.map(p => itsmProposalRow(p, d.fields)).join('')}</tbody></table></div>
    <div class="sp-pane-actions"><button class="btn btn-primary btn-sm" type="button" data-prop-apply>Áp dụng</button></div><div data-prop-result></div>`;
  ui.body.querySelector('[data-prop-apply]').onclick = async () => {
    const items = [...ui.body.querySelectorAll('tr[data-prop]')].filter(tr => tr.querySelector('[data-prop-pick]').checked).map(tr => ({
      id: Number(tr.dataset.prop), action: tr.querySelector('[data-prop-act]').value, field: tr.querySelector('[data-prop-field]').value, template: tr.querySelector('[data-prop-tpl]').value }));
    const out = ui.body.querySelector('[data-prop-result]');
    if (!items.length) { out.innerHTML = uiNote('Chưa tick dòng nào.'); return; }
    try {
      const r = await api.itsm.decideProposals({ body: { items } });
      out.innerHTML = uiNote(r.queued ? `Đang đọc lại ${uiNumber(r.queued)} phiếu ở nền.`
        : r.reparsed ? `Đã đọc lại ${uiNumber(r.reparsed.requests)} phiếu, ${uiNumber(r.reparsed.changed)} phiếu đổi.` : 'Đã lưu quyết định.');
      const done = new Set(r.processed || []);                 // rows another admin decided meanwhile stay, flagged
      ui.body.querySelectorAll('tr[data-prop]').forEach(tr => {
        if (!tr.querySelector('[data-prop-pick]').checked) return;
        if (done.has(Number(tr.dataset.prop))) tr.remove();
        else tr.querySelector('td:nth-child(2)').insertAdjacentHTML('beforeend', `<span class="muted-sub">${esc('Đã được xử lý bởi người khác')}</span>`);
      });
    } catch (err) { uiFail('Chưa lưu được quyết định nhãn', err); }
  };
}

/* how: 'deep' = entered with ?id= naming another request (keep it, phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = after clearing the filter: keep the open one even outside the list (D7).
   Process status is not a level: the dot is neutral (lv-na) and the word says where the request stands. */
function itsmReqRender(mount, how, keep, d) {
  if (how === 'deep') itsmState.link = '';
  const { stats, projects } = itsmState;
  itsmState.list = d;
  itsmState.others = d.others;
  const ms = itsmMonthly(stats);
  const rows = d.items.map((r, n) => `<li class="hm-row" role="option" id="itsm-${n}" data-itsm-key="${r.id}" aria-selected="false">
      <span class="hm-lv lv-na" aria-hidden="true"></span><span class="hm-t">${esc(r.subject || '—')}</span>
      <span class="hm-r"><b>${esc(itsmStatusText(r))}</b></span>
      <span class="hm-m">${esc(`#${r.reqId} · ${r.kindLabel} · ${r.requester || '—'}${r.createdAt ? ` · ${itsmWhen(r.createdAt)}` : ''}`)}</span></li>`).join('');
  const bar = uiListBar({ qAttr: 'id="itsmQ" data-itsm-filter="q" aria-label="Tìm yêu cầu"', q: itsmState.q, placeholder: 'Mã phiếu, tiêu đề, người yêu cầu…', extra: `
      <label class="field"><span>Trạng thái</span><select data-itsm-filter="status">${Object.entries(ITSM_STATUS).map(([v, t]) => uiOption(v, t, itsmState.status)).join('')}</select></label>
      <label class="field"><span>Loại yêu cầu</span><select data-itsm-filter="kind">${uiOption('', 'Mọi loại', itsmState.kind)}${d.kinds.map(k => uiOption(k.key, k.label, itsmState.kind)).join('')}</select></label>
      ${uiXlsxButton('data-itsm-xlsx', d.items.length)}` });
  mount.innerHTML = `${uiListPage({ verdict: itsmListVerdict(d.summary, stats), title: 'Yêu cầu từ ServiceDesk',
      sub: 'Bảng tài nguyên trong yêu cầu được đọc tự động. Yêu cầu chưa đọc chắc chắn (chữ tự do, nhãn lạ, AI gợi ý) chờ người duyệt; chỉ yêu cầu đọc tự động hoặc đã duyệt mới vào thống kê.', bar,
      split: `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Yêu cầu"><div class="hm-list">
        ${rows ? `<ul class="hm-rows" id="itsmList" role="listbox" tabindex="0" aria-label="Yêu cầu ServiceDesk">${rows}</ul>` : d.others
          ? uiEmpty(`Không có ở trạng thái “${ITSM_STATUS[itsmState.status]}”. Có ${uiNumber(d.others)} kết quả ở trạng thái khác.`, '<button class="btn btn-secondary btn-sm" type="button" data-itsm-clear>Xem tất cả</button>')
          : uiEmpty('Không có yêu cầu khớp bộ lọc.', itsmState.q || itsmState.kind ? '<button class="btn btn-secondary btn-sm" type="button" data-itsm-clear>Bỏ lọc</button>' : '')}
        <p class="hm-hint"><span>${fmtInt(d.items.length)} yêu cầu${d.truncated ? ' (1.000 mới nhất)' : ''}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="itsmDetail" aria-live="polite">${uiEmpty(rows ? 'Chọn một yêu cầu ở danh sách bên trái.' : 'Đổi từ khoá hoặc bộ lọc để thấy yêu cầu.')}</div></section>` })}
    ${itsmStatsHtml(stats, ms)}${itsmProjectsHtml(projects)}${uiIsAdmin() ? '<div data-itsm-quality></div>' : ''}`;      // admin-only reader quality sits last: loading it never moves the answer above
  refreshIcons();
  itsmDrawChart(ms);
  const qb = mount.querySelector('[data-itsm-quality]');      // slow (scores every approved request): after the list is on screen
  if (qb) {
    if (itsmState.qual) qb.innerHTML = itsmState.qual;
    else itsmQualityHtml().then(h => { itsmState.qual = h; if (qb.isConnected) { qb.innerHTML = h; refreshIcons(); } });
  }
  itsmState.sel = uiListSettle('#itsmList', 'itsmKey', itsmState.sel, how === 'pick', keep);      // D7: an open request outside the list keeps its sheet
  if (itsmState.sel) itsmOpen(itsmState.sel, how === 'deep');
  else if (uiHashParams().get('id')) uiSetHashParams({ id: '' });
}

/* Day and time; the year only when it is not this one (28/12 of last year must not read as recent). */
const itsmWhen = (iso) => uiDateTime(iso, new Date(iso).getFullYear() === new Date().getFullYear() ? 'short' : 'full');

/* Show one request in the pane (phones: the sheet). Always one read (lines, body); a late answer of an older pick is dropped (dseq). */
async function itsmOpen(key, open, focus) {
  const pane = uiPaneOpen({ detail: '#itsmDetail', list: '#itsmList', attr: 'itsmKey', key, params: { id: key }, open, focus, back: 'data-itsm-back' });
  if (!pane) return;
  const { box, out, bar } = pane;
  itsmState.sel = key;
  const seq = ++itsmState.dseq;
  let r = itsmState.cur && String(itsmState.cur.id) === key ? itsmState.cur : null;      // the same request again (a refilter): no new read
  if (!r) box.innerHTML = `${bar}${uiLoading()}`;
  try { r = r || await api.itsm.requestDetail(key); }
  catch (err) {
    if (seq !== itsmState.dseq) return;
    itsmState.sel = '';                               // stale link (request gone / other database): note, no ?id=
    uiSetHashParams({ id: '' });
    box.innerHTML = `${bar}${uiNote(`Không mở được yêu cầu: ${err.message}`, 'warn')}`;
    refreshIcons();
    return;
  }
  if (seq !== itsmState.dseq) return;
  itsmState.cur = r;
  box.innerHTML = `${bar}${out ? uiOutOfList(itsmState.status !== 'all' || itsmState.kind || itsmState.q ? 'data-itsm-clear' : '') : ''}${itsmDetailHtml(r)}`;
  refreshIcons();
}

function itsmListVerdict(s, st) {
  const t = st.total, n = (k) => t[k].requests;
  const pts = [`12 tháng gần nhất: ${uiNumber(n('new_vm'))} yêu cầu cấp mới, ${uiNumber(n('resize'))} nâng cấp, ${uiNumber(n('decommission'))} xoá VM.`];
  return uiVerdict(s.pending ? 'warn' : s.total ? 'ok' : 'na', `${uiNumber(s.total)} yêu cầu mọi thời gian`,
    !s.total ? 'Chưa có yêu cầu nào từ ServiceDesk Plus.' : s.pending ? `${uiNumber(s.pending)} yêu cầu đang chờ duyệt, chưa vào thống kê.` : 'Không có yêu cầu nào chờ duyệt.', pts, 'Kết luận yêu cầu ServiceDesk',
    uiCanEdit('demand') && itsmWaiting().length > 1 ? '<button class="btn btn-secondary btn-sm" type="button" data-itsm-bulk>Duyệt / bỏ qua nhiều yêu cầu</button>' : '');
}

const itsmUnread = (r) => !r.lineCount;      // nothing read from the body: approving it would fail
const itsmWaiting = () => itsmState.list.items.filter(r => !r.reviewedAt && r.parseStatus === 'review');

/* Several waiting requests at once (the listed ones): one request after the other, the failed ones stay ticked (D4). Approve takes the
   lines as read; a person's decision is final, so there is no undo (itsm/process.py). */
function itsmBulkDialog() {
  const rows = itsmWaiting();
  uiPanelDialog('Duyệt / bỏ qua nhiều yêu cầu', `<p class="muted-sub">Duyệt dùng đúng các dòng bộ đọc đã đọc. Phiếu chưa đọc được dòng nào chỉ bỏ qua được ở đây: mở riêng để nhập.</p>
    <div id="itsmBulk">${rows.map(r => `<label class="finding-filter-item" data-bulk="${r.id}"><input type="checkbox" value="${r.id}"><span>#${esc(r.reqId)} · ${esc(r.subject || '—')}<span class="muted-sub">${esc(`${r.kindLabel} · ${r.parseLabel}`)}${itsmUnread(r) ? ` · chưa đọc được dòng nào, <a href="#/demand?id=${r.id}&status=all" data-sp-close>mở để nhập</a>` : ` · độ tin cậy ${uiNumber(r.confidence * 100)}\u00a0%`}</span></span></label>`).join('')}</div>`,
  `<button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><span class="src-spacer"></span>
   <button class="btn btn-secondary btn-sm" type="button" data-bulk-run="skip">Bỏ qua đã chọn</button>
   ${rows.every(itsmUnread) ? `<a class="btn btn-primary btn-sm" href="#/demand?id=${rows[0].id}&status=all" data-sp-close>Mở phiếu #${esc(rows[0].reqId)} để nhập</a>`
    : '<button class="btn btn-primary btn-sm" type="button" data-bulk-run="approve" disabled title="Tích một phiếu đã đọc được dòng tài nguyên">Duyệt đã chọn</button>'}`);
  const buttons = [...$('#spDialog').querySelectorAll('[data-bulk-run]')];
  const approve = $('#spDialog').querySelector('[data-bulk-run="approve"]');
  const canApprove = () => [...$('#itsmBulk').querySelectorAll('input:checked')].some(c => rows.some(r => r.id === Number(c.value) && !itsmUnread(r)));
  $('#itsmBulk').onchange = () => { uiSetStatus($('#spDialogMsg'), ''); if (approve) approve.disabled = !canApprove(); };
  buttons.forEach(btn => { btn.onclick = async () => {
    const action = btn.dataset.bulkRun, verb = action === 'skip' ? 'Bỏ qua' : 'Duyệt';
    const ids = new Set([...$('#itsmBulk').querySelectorAll('input:checked')].map(c => Number(c.value)));
    let picked = rows.filter(r => ids.has(r.id));
    if (!picked.length) { uiSetStatus($('#spDialogMsg'), 'Chưa chọn yêu cầu nào.', 'error'); return; }
    if (action === 'approve') {
      const unread = picked.filter(itsmUnread);
      picked = picked.filter(r => !itsmUnread(r));
      if (!picked.length) { uiSetStatus($('#spDialogMsg'), `Chưa đọc được dòng nào của ${unread.map(r => `#${r.reqId}`).join(', ')}: mở từng phiếu để nhập rồi duyệt.`, 'error'); return; }
    }
    if (!await uiConfirm(`${verb} ${uiNumber(picked.length)} yêu cầu: ${picked.map(r => `#${r.reqId}`).join(', ')}? Muốn đổi sau này, mở từng phiếu và bấm “Sửa lại duyệt”.`, { okLabel: `${verb} ${uiNumber(picked.length)} yêu cầu`, danger: action === 'skip' })) return;
    buttons.forEach(b => { b.disabled = true; });
    const res = await uiRunMany(picked, r => api.itsm.review(r.id, { body: { action } }), { verb: action === 'skip' ? 'Đã bỏ qua' : 'Đã duyệt', noun: 'yêu cầu', name: r => `#${r.reqId}`,
      progress: (n, all) => uiSetStatus($('#spDialogMsg'), `Đang xử lý ${n}/${all}…`, '') });
    buttons.forEach(b => { b.disabled = false; });
    const failed = new Set(res.failed.map(r => r.id));
    picked.filter(r => !failed.has(r.id)).forEach(r => { $(`#itsmBulk [data-bulk="${r.id}"]`).remove(); rows.splice(rows.indexOf(r), 1); });
    if (approve) approve.disabled = !canApprove();
    uiMarkClean();
    if (!failed.size) $('#spDialog').close(); else uiSetStatus($('#spDialogMsg'), res.text, 'error');
    itsmState.cur = null;
    await renderItsmView();
    uiToast(res.text);
    if (!failed.size) $('#itsmList')?.focus({ preventScroll: true });
  }; });
}

const ITSM_KINDS = [['new_vm', 'Cấp phát mới (VM provisioning)'], ['resize', 'Nâng cấp / tinh chỉnh (VM reconfiguration)'],
  ['decommission', 'Xoá VM (VM Decommission)'], ['other', 'Khác']];
const ITSM_NUM_FIELDS = ['vcpu', 'ram_gb', 'disk_gb', 'qty', 'vcpu_before', 'ram_gb_before', 'disk_gb_before'];

function itsmDetailHtml(r) {
  const admin = uiCanEdit('demand'), decided = !!r.reviewedAt, skipped = r.parseStatus === 'failed';
  const table = r.lines.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Tài nguyên đọc được"><table class="data-table"><thead><tr>${r.fields.map(f => `<th>${esc(f.label)}</th>`).join('')}</tr></thead>
      <tbody>${r.lines.map(ln => `<tr>${r.fields.map(f => `<td>${esc(itsmNum(ln[f.key]) || '—')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : uiEmpty(itsmNoLines(r));
  const labels = r.unknownLabels.length ? `<div class="panel-sub">Nhãn chưa biết trong bảng — gán vào trường chuẩn để lần sau đọc tự động:</div>
      <ul class="en-links">${r.unknownLabels.map(l => `<li>${uiTag(l)}${uiIsAdmin() ? ` <span data-nodirty><select data-commit data-itsm-label="${esc(l)}" aria-label="Trường chuẩn cho nhãn ${esc(l)}">
        <option value="">— chọn trường —</option>${r.labelFields.map(f => `<option value="${esc(f.key)}">${esc(f.label)}</option>`).join('')}</select></span>` : ''}</li>`).join('')}</ul>` : '';
  const conf = r.confidence !== null && r.confidence !== undefined ? ` <span class="muted-sub sr-inline">độ tin cậy ${uiNumber(r.confidence * 100)}\u00a0%</span>` : '';
  const dl = r.project === null ? '' : uiDl([['Dự án', esc(r.project)], ['Hệ thống', r.system ? `${esc(r.system.name)} <span class="muted-sub mono">${esc(r.system.code)}</span>` : uiPill('warn', 'THEO DÕI', 'Chưa khớp hệ thống')],
    ['VM', r.vms.length ? r.vms.map(v => `${uiEntityLink('vm', v.vm, v.vcenterKey, false)} <span class="muted-sub mono sr-inline">${esc(v.ip || '—')}</span>${v.match === 'weak' ? ' ' + uiTag('tên ngắn') : ''}${v.retired ? ' ' + uiTag('đã gỡ') : ''}`).join(', ') : '—']]);
  const acts = (r.sdpUrl ? `<a class="btn btn-ghost btn-sm" href="${esc(r.sdpUrl)}" target="_blank" rel="noopener noreferrer">Mở trên ServiceDesk</a>` : '')
    + (admin ? `<button class="btn ${decided ? 'btn-secondary' : 'btn-primary'} btn-sm" type="button" data-itsm-review>${decided ? 'Sửa lại duyệt' : 'Duyệt…'}</button>${skipped ? '' : '<button class="btn btn-secondary btn-sm" type="button" data-itsm-skip>Bỏ qua</button>'}` : '');
  return `${uiDetailHead(esc(r.subject || '—'), esc(`#${r.reqId} · ${r.template || '—'} · ${[r.requester, r.requesterEmail, r.department, r.status].filter(Boolean).join(' · ')}`),
      `${uiTag(r.reviewedAt ? `${skipped ? 'Bỏ qua' : 'Đã duyệt'} bởi ${r.reviewedBy}` : r.parseLabel)}${conf}`)}
    ${uiDetailActions(acts)}
    ${dl}
    <div class="sp-h" role="heading" aria-level="4">Tài nguyên đọc được ${uiTag(r.kindLabel)}</div>
    ${table}${labels}
    <div class="sp-h" role="heading" aria-level="4">Nội dung gốc</div>
    <iframe class="itsm-body" sandbox="" title="Nội dung gốc của yêu cầu" srcdoc="${esc(`<style>body{font:14px/1.5 system-ui,sans-serif}</style>${r.bodyHtml || '<p>(trống)</p>'}`)}"></iframe>`;
}

/* Review form (admin): the request text on one side, one block per VM on the other. A request already decided opens with what
   is stored ("Sửa lại duyệt"). The server checks the same rules per kind (process.check_lines). */
const ITSM_MAIN_FIELDS = ['vm_name', 'qty', 'vcpu_before', 'vcpu', 'ram_gb_before', 'ram_gb', 'disk_gb_before', 'disk_gb', 'project', 'env', 'os'];
const ITSM_BEFORE_LABEL = { vcpu_before: 'vCPU As-is', ram_gb_before: 'RAM (GB) As-is', disk_gb_before: 'Disk (GB) As-is' };

function itsmVmBlock(r, ln, i) {
  const labels = Object.fromEntries(r.fields.map(f => [f.key, f.label.replace(' to-be', '')]));
  const resize = r.kind === 'resize';
  const field = (k) => {
    const before = k.endsWith('_before'), v = k === 'qty' && (ln.qty === undefined || ln.qty === null) ? 1 : ln[k];
    const label = before ? ITSM_BEFORE_LABEL[k] : labels[k] || k;
    return `<label class="field"${before && !resize ? ' hidden' : ''}${before ? ' data-itsm-before' : ''}><span>${esc(label)}</span>
      <input data-i="${k}" value="${esc(itsmNum(v))}"${ITSM_NUM_FIELDS.includes(k) ? ' inputmode="decimal"' : ''}></label>`;
  };
  const rest = r.fields.map(f => f.key).filter(k => !ITSM_MAIN_FIELDS.includes(k));
  return `<fieldset class="itsm-rv-vm" data-item-id="${i}"><legend>VM ${i + 1}</legend>
    <div class="itsm-rv-grid">${ITSM_MAIN_FIELDS.map(field).join('')}</div>
    <details><summary>Thông tin khác</summary><div class="itsm-rv-grid">${rest.map(field).join('')}</div></details>
    ${i ? '<button class="btn btn-ghost btn-sm" type="button" data-itsm-delline>Bỏ VM này</button>' : ''}</fieldset>`;
}

/* Which boxes are required follows the chosen kind. */
function itsmKindRules(form) {
  const kind = $('#itsmKind').value;
  form.querySelectorAll('[data-itsm-before]').forEach(f => { f.hidden = kind !== 'resize'; });
  form.querySelectorAll('[data-i="vcpu"], [data-i="ram_gb"]').forEach(el => { el.required = kind === 'new_vm'; });
  form.querySelectorAll('[data-i="qty"]').forEach(el => { el.required = kind === 'new_vm'; });
}

/* Numbers in a plain-text request ("2 VM … 8 vCPU, 8GB RAM, ổ 200GB"), read as per VM. All or nothing: a quantity stated twice, or a
   total ("tổng 64GB RAM"), means the text is not one VM shape, and a wrong prefill costs more than an empty box. */
function itsmGuess(text) {
  const t = String(text || '').normalize('NFC'), S = '[ \\t\\u00a0]*', N = '(?<![\\d.,/-])(\\d+)', E = '(?![\\p{L}\\d])';
  if (/(?<!\p{L})(?:tổng|tong|total|cộng)(?!\p{L})|\d\s*[x×*]\s*\d/iu.test(t)) return {};      // a total, or "2 x 100GB"
  const all = (...forms) => forms.flatMap(f => [...t.matchAll(new RegExp(f, 'giu'))]);
  const DISK = '(?:ổ cứng|ổ đĩa|ổ|disk|HDD|SSD)', found = {
    qty: all(`(?<![\\d.,/-])(\\d{1,3})${S}(?:VM|máy ảo)${E}`), vcpu: all(`${N}${S}v ?CPU${E}`, `(?<!\\p{L})v ?CPU${S}:${S}(\\d+)(?![\\d.,-])`),
    ram_gb: all(`${N}${S}GB${S}RAM${E}`, `(?<!\\p{L})RAM${S}:?${S}(\\d+)${S}GB${E}`),
    disk_gb: all(`${N}${S}GB${S}${DISK}${E}`, `(?<!\\p{L}|\\d${S})${DISK}${S}:?${S}(\\d+)${S}GB${E}`) };
  // "8GB RAM 200GB": a number between two labels fits both forms, so it is counted twice and dropped with the rest
  if (Object.values(found).some(m => m.length > 1)) return {};
  return Object.fromEntries(Object.entries(found).filter(([, m]) => m.length).map(([k, m]) => [k, m[0][1]]));
}
/* The request's text with one line per block, so a number never joins the label of the next line. */
const itsmText = (html) => new DOMParser().parseFromString(html.replace(/<(?=\/?(?:p|div|li|tr|td|th|br|h\d|table|ul|ol)\b)/gi, '\n<'), 'text/html').body.textContent;

/* Project (a name already seen in other requests, or “dự án X”), environment and OS written in the text; each only when unambiguous. */
function itsmGuessWords(text, projects) {
  const t = String(text || '').normalize('NFC'), one = (re) => { const m = new Set([...t.matchAll(re)].map(x => x[1])); return m.size === 1 ? [...m][0] : ''; };
  const known = projects.filter(p => t.toLowerCase().includes(p.toLowerCase()));
  return Object.fromEntries(Object.entries({
    project: known.length === 1 ? known[0] : one(/dự án\s+([A-Z][\w-]*(?:[ \t]+[A-Z][\w-]*)*)/gu),
    env: one(/\b(PROD|UAT|DEV|TEST|STAGING|DR)\b/g),
    os: one(/\b((?:Ubuntu|RHEL|CentOS|Rocky Linux|Oracle Linux|Windows Server)\s*\d+(?:\.\d+)?)/g) }).filter(([, v]) => v));
}
/* Numbers the text suggests for a request the reader found no line in (new VM only). */
const itsmSuggest = (r) => {
  if (r.lines.length || r.kind !== 'new_vm' || !r.bodyHtml) return {};
  const text = itsmText(r.bodyHtml);
  return { ...itsmGuess(text), ...itsmGuessWords(text, (itsmState.projects?.projects || []).map(p => p.project)) };
};
function itsmNoLines(r) {
  const g = itsmSuggest(r), parts = [['qty', 'VM'], ['vcpu', 'vCPU'], ['ram_gb', 'GB RAM'], ['disk_gb', 'GB disk']].filter(([k]) => g[k]).map(([k, u]) => `${g[k]} ${u}`);
  return parts.length ? `Chưa đọc được dòng nào. Gợi ý từ nội dung, cần kiểm: ${parts.join(' · ')} (mỗi VM).` : 'Chưa đọc được dòng nào. Bấm “Duyệt…” để nhập theo nội dung gốc.';
}

function itsmReviewDialog(r) {
  const guess = itsmSuggest(r);
  const lines = r.lines.length ? r.lines : [guess];
  uiPanelDialog(`${r.reviewedAt ? 'Sửa lại duyệt' : 'Duyệt'} yêu cầu #${esc(r.reqId)}`, `<p class="muted-sub">${esc(r.subject || '')}</p>
    <div class="itsm-rv">
      <iframe class="itsm-body" sandbox="" title="Nội dung gốc của yêu cầu" srcdoc="${esc(`<style>body{font:14px/1.5 system-ui,sans-serif}</style>${r.bodyHtml || '<p>(trống)</p>'}`)}"></iframe>
      <form id="itsmForm" novalidate>
        <label class="field"><span>Loại yêu cầu</span><select id="itsmKind">${ITSM_KINDS.map(([v, t]) => `<option value="${v}"${v === r.kind ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
        ${Object.keys(guess).length ? uiNote('Số trong các ô được đọc từ nội dung (hiểu là mỗi VM): kiểm lại trước khi duyệt.', 'warn') : ''}
        <div id="itsmVms">${lines.map((ln, i) => itsmVmBlock(r, ln, i)).join('')}</div>
        <button class="btn btn-ghost btn-sm" type="button" data-itsm-addline>Thêm VM</button>
      </form>
    </div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="itsmApprove">${r.reviewedAt ? 'Lưu duyệt' : 'Duyệt'}</button>`);
  const dlg = $('#spDialog'), body = $('#spDialogBody'), form = $('#itsmForm');
  dlg.classList.add('itsm-review-dlg');
  dlg.addEventListener('close', () => dlg.classList.remove('itsm-review-dlg'), { once: true });
  itsmKindRules(form);
  $('#itsmKind').onchange = () => itsmKindRules(form);
  body.onclick = (e) => {
    const box = $('#itsmVms'), del = e.target.closest('[data-itsm-delline]');
    if (del) {
      const row = del.closest('fieldset'), prev = row.previousElementSibling;
      row.remove();
      [...box.children].forEach((f, i) => { f.dataset.itemId = i; f.querySelector('legend').textContent = `VM ${i + 1}`; });
      prev.querySelector('input').focus();
      return;
    }
    if (!e.target.closest('[data-itsm-addline]')) return;
    box.insertAdjacentHTML('beforeend', itsmVmBlock(r, {}, box.children.length));
    itsmKindRules(form);
    box.lastElementChild.querySelector('input').focus();
  };
  $('#itsmApprove').onclick = () => {
    const kind = $('#itsmKind').value, lines = itsmLines(form);
    const first = form.querySelector('[data-i="vm_name"]'), toBe = form.querySelector('[data-i="vcpu"]');
    const anyRow = lines.some(ln => Object.entries(ln).some(([k, v]) => k !== 'qty' && v));
    first.setCustomValidity(anyRow ? '' : 'VM 1 đang trống: nhập ít nhất một ô (ví dụ vCPU, RAM).');
    const toBeMsg = kind === 'resize' && anyRow && !lines.some(ln => ln.vcpu || ln.ram_gb || ln.disk_gb) ? 'Cần ít nhất một giá trị To-be (vCPU, RAM hoặc Disk).' : '';
    form.querySelectorAll('input[inputmode="decimal"]').forEach(el => {
      const v = el.value.trim();
      el.setCustomValidity(el === toBe && toBeMsg ? toBeMsg : v && !(Number(v.replace(',', '.')) > 0) ? 'Nhập số lớn hơn 0.' : '');
    });
    form.oninput = () => { first.setCustomValidity(''); toBe.setCustomValidity(''); form.querySelectorAll('input[inputmode="decimal"]').forEach(el => el.setCustomValidity('')); };
    if (!uiFormValid(form)) return;
    itsmDecide(r, { action: 'approve', lines, kind }, true);
  };
}

/* Send the decision; ok → close the form, say so and go to the next request waiting (a revised one stays open). */
async function itsmDecide(r, body, inDialog) {
  const btn = inDialog ? $('#itsmApprove') : null;
  const items = itsmState.list.items, at = items.findIndex(x => x.id === r.id);
  const next = r.reviewedAt ? null : [...items.slice(at + 1), ...items.slice(0, at)].find(x => !x.reviewedAt && x.parseStatus === 'review');
  if (btn) btn.disabled = true;
  try { await api.itsm.review(r.id, { body }); }
  catch (err) {
    if (!inDialog) { uiFail('Chưa lưu được quyết định', err, () => itsmDecide(r, body, inDialog)); return; }
    if (!uiFieldError($('#itsmForm'), err)) uiSetStatus($('#spDialogMsg'), err.message, 'error');
    return;
  } finally { if (btn) btn.disabled = false; }
  if (inDialog) $('#spDialog').close();
  itsmState.cur = null;
  uiSetHashParams({ id: String(next ? next.id : r.id) });     // the redraw reads ?id=
  await renderItsmView('deep');      // phones: the sheet opens on that request
  uiToast(`${body.action === 'skip' ? 'Đã bỏ qua' : 'Đã duyệt'} yêu cầu #${r.reqId}.`,
    { undo: () => { location.hash = `#/demand?id=${r.id}&status=all`; }, undoLabel: 'Mở phiếu', undone: '' });
  $('#itsmList')?.focus({ preventScroll: true });
}

function itsmLines(form) {
  return [...form.querySelectorAll('[data-item-id]')].map(block => Object.fromEntries([...block.querySelectorAll('[data-i]')]
    .map(el => [el.dataset.i, ITSM_NUM_FIELDS.includes(el.dataset.i) ? el.value.trim().replace(',', '.') : el.value.trim()])));
}

function itsmBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('change', async (e) => {
    const yr = e.target.closest('[data-itsm-year]');
    if (yr) {
      if (!await uiMayLeave()) { yr.value = String(itsmState.year); return; }
      uiMarkClean(); itsmState.year = Number(yr.value); renderItsmView(); return;
    }
    const pm0 = e.target.closest('[data-pv-month]');
    if (pm0) { itsmState.pv.month = pm0.value; uiSetHashParams({ month: pm0.value }); renderItsmView(); return; }
    const f = e.target.closest('[data-itsm-filter]');
    if (f) { itsmFilterSet(mount, f.dataset.itsmFilter, f.value.trim()); return; }
    const pm = e.target.closest('[data-itsm-project]');
    if (pm) {
      const project = pm.dataset.itsmProject, was = itsmState.projects?.projects.find(p => p.project === project);
      const save = async (systemId) => {
        await api.itsm.mapProject({ body: { project, systemId } });
        await renderItsmView();
        document.querySelector(`[data-itsm-project="${CSS.escape(project)}"]`)?.focus();
      };
      if (!pm.value && was && was.system && was.how !== 'mapped') {
        pm.value = String(was.system.id);
        uiToast(`Dự án “${project}” khớp tự động theo mã / tên hệ thống nên không bỏ gán được. Muốn đổi thì chọn hệ thống khác.`);
        return;
      }
      try {
        await save(pm.value ? Number(pm.value) : null);
        const back = !pm.value && itsmState.projects?.projects.find(p => p.project === project)?.system;
        // only a person's own mapping can come back as it was; an automatic match returns by itself once the mapping is gone
        uiToast(pm.value ? `Đã gán dự án “${project}” cho ${pm.selectedOptions[0].text}.` : `Đã bỏ gán dự án “${project}”.${back ? ` Dự án nay khớp tự động với ${back.name || back.code}.` : ''}`, { undo: () => save(was && was.system && was.how === 'mapped' ? was.system.id : null) });
      } catch (err) { uiFail('Chưa lưu được gán dự án', err); }
      return;
    }
    const l = e.target.closest('[data-itsm-label]');
    if (l && l.value) {
      try { await api.itsm.addLabel({ body: { label: l.dataset.itsmLabel, field: l.value } }); renderItsmView(); }
      catch (err) { uiFail('Chưa lưu được nhãn cột', err); }
    }
  });
  const search = (e) => {
    const q = e.target.closest('#itsmQ');
    if (q && !e.isComposing) uiSearchRedraw(itsmState, q, () => itsmFilterSet(mount, 'q', q.value.trim()));
  };
  mount.addEventListener('toggle', (e) => { const k = e.target.dataset?.itsmMore; if (k) itsmState.more[k] = e.target.open; }, true);
  mount.addEventListener('input', search);
  mount.addEventListener('compositionend', search);
  mount.addEventListener('click', async (e) => {
    if (itsmState.sub === 'provision') { itsmProvClick(e, mount); return; }
    if (itsmState.sub !== 'requests') {
      try { await itsmAnnualClick(e, mount); } catch (err) { uiFail('Chưa thực hiện được thao tác kế hoạch', err); }
      return;
    }
    const xl = e.target.closest('[data-itsm-xlsx]');
    if (xl) { itsmExport(xl); return; }
    if (e.target.closest('[data-itsm-proposals]')) { itsmProposalsDialog(); return; }
    if (e.target.closest('[data-itsm-bulk]')) { itsmBulkDialog(); return; }
    if (e.target.closest('[data-itsm-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (e.target.closest('[data-itsm-clear]')) {      // the open request stays; the filter goes (all statuses, so it is listed)
      Object.assign(itsmState, { status: 'all', kind: '', q: itsmState.others ? itsmState.q : '' });
      uiSetHashParams(Object.fromEntries(ITSM_FILTERS.map(k => [k, itsmState[k]])));
      itsmRefilter(mount, 'keep');
      return;
    }
    if (e.target.closest('[data-itsm-review]')) { itsmReviewDialog(itsmState.cur); return; }
    if (e.target.closest('[data-itsm-skip]')) {
      if (await uiConfirm('Bỏ qua yêu cầu này? Yêu cầu sẽ không vào thống kê. Muốn lấy lại thì mở lại và bấm “Sửa lại duyệt”.', { okLabel: 'Bỏ qua' })) itsmDecide(itsmState.cur, { action: 'skip' }, false);
      return;
    }
    const apply = e.target.closest('[data-itsm-apply]');
    if (apply) {
      const project = apply.dataset.itsmApply;
      try {
        await api.itsm.mapProject({ body: { project, systemId: Number(apply.dataset.system) } });
        await renderItsmView();
        document.querySelector(`[data-itsm-project="${CSS.escape(project)}"]`)?.focus();
        uiToast(`Đã gán dự án “${project}”.`, { undo: async () => { await api.itsm.mapProject({ body: { project, systemId: null } }); await renderItsmView(); } });
      } catch (err) { uiFail('Chưa gán được hệ thống cho dự án', err); }
      return;
    }
    const row = e.target.closest('[data-itsm-key]');
    if (row && !e.target.closest('a')) itsmOpen(row.dataset.itsmKey, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#itsmList')) { uiListKeys(e, 'itsmKey', itsmState.sel, (k) => itsmOpen(k, false, true), () => uiFocusDetail('#itsmDetail')); return; }
    const row = e.target.closest('[data-pv-req]');
    if (row && e.key === 'Enter') row.click();
  });
}

/* Secondary blocks of the requests page are folded so the queue is the one thing to work on. */
const itsmFold = (key, title, note, body, cls = '') => `<details class="panel itsm-more ${cls}" data-itsm-more="${key}"${itsmState.more[key] ? ' open' : ''}>
  <summary><span class="panel-title" role="heading" aria-level="2">${title}</span> <span class="muted-sub">${note}</span></summary>${body}</details>`;

/* Project named in the requests → business system (G7c). Exact code / name matches are automatic; the rest get close
   suggestions and an admin confirms (saved and reused). Matched new-VM requests feed the owner source "itsm". */
function itsmProjectsHtml(d) {
  if (!d.projects.length) return '';
  const how = { mapped: 'đã xác nhận', exact: 'khớp chính xác' };
  if (!itsmState.order.length) itsmState.order = d.projects.map(p => p.project);      // a save must not move rows under the cursor
  const at = (p) => (itsmState.order.indexOf(p.project) + 1) || Infinity;
  const list = [...d.projects].sort((a, b) => at(a) - at(b));
  const pick = (p) => {
    const sugg = new Set(p.suggestions.map(s => s.systemId));
    const opts = [...p.suggestions.map(s => ({ id: s.systemId, code: s.code, name: s.name, hint: ` (gần đúng ${uiNumber(s.score * 100)}\u00a0%)` })),
      ...d.systems.filter(s => !sugg.has(s.id)).map(s => ({ ...s, hint: '' }))];
    return `<select data-commit data-itsm-project="${esc(p.project)}" aria-label="Hệ thống cho dự án ${esc(p.project)}"><option value="">— chưa gán —</option>${opts.map(s =>
      `<option value="${s.id}"${p.system && p.system.id === s.id ? ' selected' : ''}>${esc(`${s.code} — ${s.name}${s.hint}`)}</option>`).join('')}</select>`;
  };
  const rows = list.map(p => `<tr><td><b>${esc(p.project)}</b><span class="muted-sub">${uiNumber(p.requests)} yêu cầu</span></td>
      <td data-label="Hệ thống">${uiCanEdit('demand') ? pick(p) : (p.system ? esc(`${p.system.code} — ${p.system.name}`) : '—')}</td>
      <td data-label="Ghép">${p.system ? uiTag(how[p.how]) : p.suggestions.length ? itsmSuggestCell(p) : uiPill('na', 'Chưa khớp')}</td></tr>`).join('');
  const open = list.filter(p => !p.system), sugg = open.filter(p => p.suggestions.length).length;
  return itsmFold('projects', 'Dự án → hệ thống', `${uiNumber(open.length)} dự án chưa gán${sugg ? `, ${uiNumber(sugg)} có gợi ý` : ''}`, `
      <p class="panel-sub">Dự án trùng mã / tên hệ thống được ghép tự động. Dự án khác chọn hệ thống một lần, các yêu cầu sau dùng lại. VM tạo theo yêu cầu đã ghép hệ thống được gán owner tự động (ưu tiên thấp nhất, không đè gán tay).</p>
      <div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Dự án</th><th>Hệ thống</th><th>Ghép</th></tr></thead><tbody>${rows}</tbody></table></div>`);
}

function itsmSuggestCell(p) {
  const s = p.suggestions[0];
  return `<span class="muted-sub">Gợi ý ${esc(s.code)} (${uiNumber(s.score * 100)}\u00a0%)</span>${uiCanEdit('demand') ? `<button class="btn btn-secondary btn-sm" type="button" data-itsm-apply="${esc(p.project)}" data-system="${s.systemId}" aria-label="Áp dụng gợi ý ${esc(s.code)} cho dự án ${esc(p.project)}">Áp dụng</button>` : ''}`;
}

/* One year of VM provisioning / reconfiguration / decommission (counted requests only: read automatically or reviewed). */
const ITSM_KINDS3 = [['new_vm', 'Cấp phát mới', 'VM provisioning'], ['resize', 'Nâng cấp / tinh chỉnh', 'VM reconfiguration'],
  ['decommission', 'Xoá VM', 'VM Decommission']];

/* A reconfiguration counts the change To-be − As-is: shown with its sign (+ added, − reduced). */
const itsmSigned = (v) => `${v > 0 ? '+' : ''}${uiNumber(v)}`;

function itsmRes(b, signed) {
  const n = signed ? itsmSigned : uiNumber;
  return `${n(b.vcpu)} vCPU · ${n(b.ramGB)} GB RAM · ${n(b.diskGB)} GB disk`;
}

function itsmKindCell(b, kind) {
  if (!b || !b.requests) return '<td class="num">—</td>';
  return `<td class="num"><b>${uiNumber(b.vms)} VM</b><span class="muted-sub">${uiNumber(b.requests)} yêu cầu · ${itsmRes(b, kind === 'resize')}</span></td>`;
}

/* byMonth only holds months that have requests: fill the 12 months from `since` to the current month with zeros. */
function itsmMonths(since) {
  const out = [], cur = uiTodayVn().slice(0, 7);
  let [y, m] = since.split('-').map(Number), k = `${y}-${String(m).padStart(2, '0')}`;
  while (k <= cur) {
    out.push(k);
    if (++m > 12) { m = 1; y++; }
    k = `${y}-${String(m).padStart(2, '0')}`;
  }
  return out;
}

/* The 12 month keys + stats by month, built once for the table and the chart. */
const itsmMonthly = (s) => ({ months: itsmMonths(s.since), by: Object.fromEntries(s.byMonth.map(m => [m.month, m])) });

let itsmChart = null;
function itsmDrawChart({ months, by }) {
  if (itsmChart) { itsmChart.destroy(); itsmChart = null; }
  const canvas = $('#itsmChart');
  if (!canvas) return;
  itsmChart = uiChart(canvas, () => {
    const pal = chartPalette();
    return { type: 'bar',
      data: { labels: months.map(k => k.split('-').reverse().join('/')),
        datasets: ITSM_KINDS3.map(([k, label], i) => ({ label, data: months.map(mo => (by[mo] && by[mo][k] ? by[mo][k].vms : 0)), backgroundColor: chartSeriesColor(i, pal) })) },
      options: uiChartBase(pal, {
        scales: { x: { ticks: { color: pal.axis }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: pal.axis, precision: 0 }, grid: { color: pal.grid } } },
        plugins: { icoDataTable: false, legend: { labels: { color: pal.text } },
          tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${uiNumber(c.parsed.y)} VM` } } } }) };
  });
}

function itsmStatsHtml(s, { months, by }) {
  const t = s.total;
  const kpis = ITSM_KINDS3.map(([k, label, tpl]) => `<div class="kpi-cell"><div class="kpi-l">${esc(label)}</div>
      <div class="kpi-v">${uiNumber(t[k].vms)} VM</div><div class="kpi-s">${uiNumber(t[k].requests)} yêu cầu ${esc(tpl)} · ${k === 'resize' ? 'thay đổi ' : k === 'decommission' ? 'thu hồi ' : ''}${itsmRes(t[k], k === 'resize')}</div></div>`).join('');
  const rows = !s.byMonth.length ? '' : months.slice().reverse().map(mo => `<tr><td>${esc(mo.split('-').reverse().join('/'))}</td>${ITSM_KINDS3.map(([k]) => itsmKindCell((by[mo] || {})[k], k)).join('')}</tr>`).join('');
  const pending = ITSM_KINDS3.reduce((a, [k]) => a + (s.pendingReview[k] || 0), 0);
  return itsmFold('stats', 'Thống kê 12 tháng', 'tạo mới, nâng cấp, xoá VM', `
      <p class="panel-sub">Từ ${esc(s.since.split('-').reverse().join('/'))}. VM và tài nguyên = tổng các dòng × số lượng: cấp phát mới là tài nguyên tạo ra,
        nâng cấp là phần thay đổi (cấu hình mới − cấu hình cũ; dấu − là giảm), xoá VM là tài nguyên thu hồi.${t.resize.noAsIs ? ` ${uiNumber(t.resize.noAsIs)} dòng nâng cấp thiếu bảng As-is chưa tính được phần thay đổi.` : ''}
        Chỉ tính yêu cầu đọc tự động hoặc đã duyệt${pending ? ` — còn ${uiNumber(pending)} yêu cầu chờ duyệt chưa tính` : ''}.</p>
      <div class="kpi-strip">${kpis}</div>
      ${!rows ? uiNote('Chưa có yêu cầu trong 12 tháng.') : `<div class="infra-chart"><canvas id="itsmChart" role="img" aria-label="Số VM cấp mới, nâng cấp, xoá theo tháng"></canvas></div>
      <details class="chart-table"><summary>Xem bảng</summary>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Tháng</th>${ITSM_KINDS3.map(([, l]) => `<th class="num">${esc(l)}</th>`).join('')}</tr></thead>
      <tbody>${rows}</tbody></table></div></details>`}`);
}

/* =========================================================
   Tổng kết năm + Kế hoạch năm sau (ICO v2 G8). One call api.itsm.annualView({query: {year}}) gives both tabs (itsm/annual.build — the
   same numbers as the PDF / Excel). Inputs (projects of next year, factor, standard host): admin; “Đưa vào Kế hoạch ngân
   sách”: spend editor (server-checked) — one Capex line per year, updated on every push.
   ========================================================= */
const itsmGB = (v) => `${uiNumber(v)} GB`;
const itsmDelta = (v, sign) => `${v > 0 ? sign : ''}${uiNumber(v)}`;
const itsmPct = (v) => (v === null || v === undefined ? '—' : `${uiNumber(v)}\u00a0%`);
const itsmRatio = (v) => (v === null || v === undefined ? '—' : `${uiNumber(v * 100)}\u00a0%`);
const ITSM_KNOWN_SRC = { approved: 'Yêu cầu đã duyệt, chưa cấp', manual: 'Dự án năm sau' };

async function itsmAnnualRender(mount) {
  const d = await api.itsm.annualView({ query: { year: itsmState.year || undefined } });
  itsmState.year = d.year;
  itsmState.annual = d;
  if (itsmState.sub !== 'annual') { itsmPlanDraw(mount, d); return; }
  mount.innerHTML = itsmYearBar(d) + itsmAnnualHtml(d);
  refreshIcons();
}

/* The plan page. Assumptions edited but not saved: the numbers above are dimmed, pushing to the budget is locked, leaving asks. */
function itsmPlanDraw(mount, d) {
  uiMarkClean();
  itsmState.annual = d;
  mount.innerHTML = itsmYearBar(d) + itsmPlanHtml(d);
  refreshIcons();
  itsmStdStatus(mount);
  const box = mount.querySelector('[data-itsm-assume]');
  uiTrackDirty(box);
  ['input', 'change'].forEach(k => box.addEventListener(k, () => uiStale(mount.querySelector('[data-itsm-result]'), uiDirty, 'Lưu và tính lại', $$('#itsmMount [data-itsm-push]'))));
}

const ITSM_STD_WARN = { changed: 'Giá trong báo giá nguồn đã đổi so với lúc chép — chọn lại cấu hình để cập nhật.',
  missing: 'Cấu hình nguồn không còn dùng được' };

/* Warn when the copied standard host no longer matches its source quote (price changed / quote deleted or unchecked). */
async function itsmStdStatus(mount) {
  const box = mount.querySelector('[data-itsm-std-warn]');
  if (!box || !itsmState.annual.inputs.params.standardConfig) return;
  try {
    const r = await api.itsm.annualStandardStatus(itsmState.annual.planYear);
    if (r.state === 'changed') box.textContent = r.unitPriceNow == null ? ITSM_STD_WARN.changed : `${ITSM_STD_WARN.changed} Giá hiện tại: ${uiMoney(r.unitPriceNow)} / host.`;
    else if (r.state === 'missing') box.textContent = `${ITSM_STD_WARN.missing}: ${r.message}`;
  } catch (err) { /* the warning is optional */ }
}

async function itsmStdDialog(mount) {
  const y = itsmState.annual.planYear;
  const { items } = await api.itsm.annualStandardOptions(y);
  const ui = uiDialog('itsmStdDlg', { title: 'Cấu hình chuẩn từ báo giá' });
  if (!items.length) {
    ui.body.innerHTML = uiNote('Chưa có cấu hình máy chủ nào trong báo giá đã kiểm tra có đủ socket, core và RAM. Kiểm tra báo giá ở Giải pháp & báo giá → Báo giá hãng.');
    ui.open();
    return;
  }
  ui.body.innerHTML = `<div class="table-scroll"><table class="data-table"><thead><tr><th></th><th>Cấu hình</th><th>NCC · mã báo giá</th><th class="num">CPU / RAM</th><th class="num">Giá một máy</th></tr></thead><tbody>
      ${items.map((o, i) => `<tr><td><input type="radio" name="itsmStd" value="${o.configId}" data-cur="${esc(o.currency)}" aria-label="Chọn ${esc(o.title)}"${i ? '' : ' checked'}></td>
        <td>${esc(o.title)}<span class="muted-sub">${esc(o.quoteTitle)}</span></td><td>${esc(o.vendor || '—')} · ${esc(o.quoteCode)}</td>
        <td class="num">${uiNumber(o.sockets)} × ${uiNumber(o.coresPerSocket)} core · ${uiNumber(o.ramGB)} GB</td><td class="num">${uiMoney(o.unitPriceQuote, o.currency)}</td></tr>`).join('')}</tbody></table></div>
    <div class="form-grid-aligned"><label class="field"><span>Tỷ giá USD / VND</span><input data-itsm-std-fx inputmode="decimal" placeholder="26000"></label></div>
    <p class="panel-sub">Đơn giá host không gồm dòng license / thuê bao. Tỷ giá chỉ cần khi báo giá bằng USD và được lưu kèm ngày chọn.</p>
    <div class="sp-pane-actions"><button class="btn btn-primary btn-sm" type="button" data-itsm-std-apply>Áp dụng</button></div>`;
  const fx = ui.body.querySelector('[data-itsm-std-fx]');
  const sync = () => { const r = ui.body.querySelector('input[name="itsmStd"]:checked'); fx.disabled = !r || r.dataset.cur !== 'USD'; };
  ui.body.addEventListener('change', sync);
  sync();
  ui.body.querySelector('[data-itsm-std-apply]').onclick = async () => {
    const r = ui.body.querySelector('input[name="itsmStd"]:checked');
    try {
      const d = await api.itsm.annualStandardConfig(y, { body: { configId: Number(r.value), fxRate: fx.value.trim() } });
      ui.close();
      itsmPlanDraw(mount, d);
    } catch (err) { uiFail('Chưa áp dụng được cấu hình chuẩn', err); }
  };
  ui.open();
}

function itsmYearBar(d) {
  const now = new Date().getFullYear();
  const years = Array.from({ length: 6 }, (_, i) => now - i);
  return `<section class="panel itsm-year"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${itsmState.sub === 'annual'
      ? `Tổng kết nhu cầu năm ${esc(d.year)}` : `Kế hoạch hạ tầng ảo hoá năm ${esc(d.planYear)}`}</div>
      <p class="panel-sub">${itsmState.sub === 'annual' ? 'Yêu cầu đọc tự động hoặc đã duyệt: VM cấp mới và phần thay đổi của nâng cấp.'
        : `Từ dữ liệu đến hôm nay: tăng tự nhiên 12 tháng + nhu cầu đã biết − thu hồi đã cam kết, theo host chuẩn với N+1.`}</p></div>
      ${uiPhoneFold(`<div class="panel-toolbar"><label class="field"><span>Năm dữ liệu</span><select data-itsm-year>${years.map(y => `<option value="${y}"${y === d.year ? ' selected' : ''}>${y}</option>`).join('')}</select></label>
        <button class="btn btn-secondary btn-sm" type="button" data-itsm-dl="pdf"><i data-lucide="file-text"></i>Xuất PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-itsm-dl="xlsx"><i data-lucide="sheet"></i>Xuất Excel</button></div>`, { label: `Năm ${d.year} · xuất báo cáo` })}</div></section>`;
}

function itsmGroupTable(title, rows) {
  const body = rows.map(r => `<tr><td>${esc(r.key)}</td><td class="num">${uiNumber(r.requests)}</td><td class="num">${uiNumber(r.vms)}</td>
      <td class="num">${uiNumber(r.vcpu)}</td><td class="num">${uiNumber(r.ramGB)}</td><td class="num">${uiNumber(r.diskGB)}</td></tr>`).join('');
  return `<div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr><th>${esc(title)}</th><th class="num">Yêu cầu</th><th class="num">VM</th>
      <th class="num">vCPU</th><th class="num">RAM (GB)</th><th class="num">Disk (GB)</th></tr></thead>
      <tbody>${body || uiEmptyRow(6, 'Chưa có yêu cầu.')}</tbody></table></div>`;
}

function itsmAnnualVerdict(d) {
  const t = d.summary.totals, f = d.fulfilment.overall;
  const measured = f && f.vms && (f.ratioVcpu !== null || f.ratioRamGB !== null);
  const pts = [measured ? `${uiNumber(f.vms)} VM tạo theo yêu cầu; dùng thật / xin: vCPU ${itsmRatio(f.ratioVcpu)}, RAM ${itsmRatio(f.ratioRamGB)}.` : 'Chưa VM nào theo yêu cầu đủ 90 ngày lịch sử, nên chưa so dùng thật / xin (hệ số năm sau mặc định 1).',
    ...(t.medianDays === null ? [] : [`Xử lý trung vị ${uiNumber(t.medianDays, 1)} ngày.`])];
  return uiVerdict('info', `Năm ${d.year}`, t.requests ? `${uiNumber(t.requests)} yêu cầu xin thêm ${uiNumber(t.vcpu)} vCPU, ${itsmGB(t.ramGB)} RAM, ${itsmGB(t.diskGB)} disk cho ${uiNumber(t.vms)} VM mới.`
    : `Năm ${d.year} chưa có yêu cầu nào vào thống kê.`, pts, 'Kết luận tổng kết năm');
}

function itsmAnnualHtml(d) {
  const t = d.summary.totals, f = d.fulfilment;
  const frow = (x, name) => `<tr><td>${esc(name)}</td><td class="num">${uiNumber(x.vms)}</td>
      <td class="num">${uiNumber(x.reqVcpu)} / ${uiNumber(x.reqRamGB)}</td><td class="num">${uiNumber(x.provVcpu)} / ${uiNumber(x.provRamGB)}</td>
      <td class="num">${uiNumber(x.used90Vcpu, 1)} / ${uiNumber(x.used90RamGB, 1)}<span class="muted-sub">${uiNumber(x.vms90)} VM</span></td>
      <td class="num">${uiNumber(x.used180Vcpu, 1)} / ${uiNumber(x.used180RamGB, 1)}<span class="muted-sub">${uiNumber(x.vms180)} VM</span></td>
      <td class="num">${itsmRatio(x.ratioVcpu)} · ${itsmRatio(x.ratioRamGB)}</td></tr>`;
  return itsmAnnualVerdict(d) + `<section class="panel itsm-annual"><p class="panel-sub">Cấp phát mới + nâng cấp (chỉ phần tăng thêm so với cấu hình cũ); xoá VM không tính.</p>
      <div class="sr-two"><div>${itsmGroupTable('Quý', d.summary.byQuarter)}</div><div>${itsmGroupTable('Phòng ban', d.summary.byDepartment)}</div></div>
      <div class="sr-two"><div>${itsmGroupTable('Dự án', d.summary.byProject)}</div><div>${itsmGroupTable('Môi trường', d.summary.byEnv)}</div></div></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Xin, cấp và dùng thật</div>
      <p class="panel-sub">VM tạo theo yêu cầu (khớp chắc). Dùng = cấu hình × % sử dụng trung bình 7 ngày từ ngày 90 / 180. Tỷ lệ dùng / xin tính ở mốc dài nhất đã đo; hệ số áp vào nhu cầu năm sau tối đa 100\u00a0%.</p>
      <div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr><th>Phòng ban</th><th class="num">VM</th><th class="num">Xin vCPU / RAM</th>
        <th class="num">Cấp vCPU / RAM</th><th class="num">Dùng 90 ngày</th><th class="num">Dùng 180 ngày</th><th class="num">Dùng / xin vCPU · RAM</th></tr></thead>
      <tbody>${f.departments.map(x => frow(x, x.department)).join('') || uiEmptyRow(7, 'Chưa có VM tạo theo yêu cầu trong năm.')}</tbody>${f.departments.length ? `<tfoot>${frow(f.overall, 'Toàn bộ')}</tfoot>` : ''}</table></div></section>`;
}

/* A host line without a unit price would put 0 đ in next year's budget: ask for the price instead of offering the push. */
function itsmPushBtn(d) {
  if (!featureOn('spend') || Number(d.planYear) < new Date().getFullYear()) return '';      // a past year's budget is not planned again
  if (d.forecast.totals.nodes > 0 && d.forecast.node.unitPrice === null) return uiCanEdit('demand') ? '<button class="btn btn-primary btn-sm" type="button" data-itsm-price>Nhập đơn giá host</button>' : '';
  return '<button class="btn btn-primary btn-sm" type="button" data-itsm-push>Đưa vào Kế hoạch ngân sách</button>';
}
function itsmPlanVerdict(d) {
  const fc = d.forecast, t = fc.totals, n = fc.node;
  const top = fc.clusters.filter(c => c.nodes > 0).sort((a, b) => b.nodes - a.nodes)[0];
  if (fc.organicMeasured === false) return uiVerdictBand('na', `${uiPill('na', 'Chưa đủ dữ liệu')}<span>Kế hoạch năm ${esc(d.planYear)}</span>`,
    esc(`${t.nodes ? `Cần thêm ${uiNumber(t.nodes)} host ${n.name}` : 'Chưa cần thêm host'}; chưa tính tăng tự nhiên vì thiếu 30 ngày lịch sử.`), itsmPushBtn(d), 'Kết luận kế hoạch năm sau');
  return uiVerdict(t.nodes ? 'warn' : 'ok', `Số dùng cho ngân sách · yêu cầu thật + tăng tự nhiên 12 tháng · kế hoạch năm ${d.planYear}`,
    t.nodes ? `Năm ${d.planYear} cần thêm ${uiNumber(t.nodes)} host ${n.name}${top ? `, nhiều nhất cho ${top.name} (CPU ${itsmPct(top.cpuPct)}, RAM ${itsmPct(top.ramPct)} ngưỡng)` : ''}; ${t.amount === null ? 'chưa có đơn giá host nên chưa tính ngân sách' : `ngân sách ${uiMoney(t.amount)} (chưa VAT)`}.`
      : `Năm ${d.planYear} không cần thêm host với các giả định hiện tại.`, [], 'Kết luận kế hoạch năm sau', itsmPushBtn(d));
}

/* "Now → after 12 months" strip of the plan (pure). Per cluster the resource that is heavier after 12 months, in % of the overcommit threshold; most hosts to
   add first (the order of the verdict), then the fullest; a cluster without capacity (null) comes last and draws nothing. */
function itsmStrip(fc) {
  const n = (v) => (v === null || v === undefined ? NaN : v);
  const items = fc.clusters.map(c => {
    const after = { CPU: n(c.cpuPct), RAM: n(c.ramPct) }, now = { CPU: n(c.cpuPctNow), RAM: n(c.ramPctNow) };
    const metric = Number.isNaN(after.CPU) || after.RAM >= after.CPU ? 'RAM' : 'CPU', other = metric === 'RAM' ? 'CPU' : 'RAM';
    return { c, metric, now: now[metric], after: after[metric], other, otherAfter: after[other], grown: c.organic.observedVcpu != null };
  });
  const v = (x) => (Number.isNaN(x.after) ? -1 : x.after);
  items.sort((a, b) => b.c.nodes - a.c.nodes || v(b) - v(a));
  return { axisMax: uiDpMax(items.flatMap(x => [x.now, x.after])), items };
}

function itsmPlanHtml(d) {
  const fc = d.forecast, t = fc.totals, n = fc.node, p = d.inputs.params, admin = uiCanEdit('demand');
  const clusterOpts = (name, vc) => fc.clusters.map(c => `<option value="${esc(c.cluster)}" data-vc="${esc(c.vcenterKey)}"${name && c.cluster === name && (c.vcenterKey === (vc || '') || !vc && fc.clusters.filter(x => x.cluster === name).length === 1) ? ' selected' : ''}>${esc(c.name)}</option>`).join('');
  const pctCell = (c, b) => { const st = cpuRamStatus(c, b);
    return `${itsmPct(c)} / ${itsmPct(b)}${st.cls === 'na' ? '' : `<span class="muted-sub">${uiPill(st.cls, st.text)}</span>`}`; };
  const unmatched = '<span class="muted-sub">chưa khớp cluster — chọn lại</span>';
  // hosts needed although both resources sit under the target: only the N+1 rule asks for them
  const why = (c) => c.nodes > 0 && c.cpuPct <= fc.targetPct && c.ramPct <= fc.targetPct ? 'để còn chịu được mất 1 host (N+1)' : c.binding;
  const change = (net, used) => net === null || used === null ? '—' : itsmDelta(net - used, '+');
  const rows = fc.clusters.map(c => `<tr><td><b>${esc(c.name)}</b><span class="muted-sub">${uiNumber(c.hosts)} host</span></td>
      <td class="num" data-label="Hiện tại (vCPU / GB RAM)">${uiNumber(c.usedVcpu)} / ${uiNumber(c.usedRamGB)}</td>
      <td class="num" data-label="Thay đổi"><span>${change(c.netVcpu, c.usedVcpu)} / ${change(c.netRamGB, c.usedRamGB)}
        ${[['tự nhiên', c.organicVcpu, c.organicRamGB, '+'], ['đã biết', c.knownVcpu, c.knownRamGB, '+'], ['thu hồi', c.reclaimVcpu, c.reclaimRamGB, '−']]
          .filter(([, v, r]) => v || r).map(([t, v, r, s]) => `<span class="muted-sub">${t} ${itsmDelta(v, s)} / ${itsmDelta(r, s)}</span>`).join('')}
        <span class="muted-sub">${uiNumber(c.organic.spanDays)} ngày lịch sử</span></span></td>
      <td class="num" data-label="Sau 12 tháng (vCPU / GB RAM)"><b>${uiNumber(c.netVcpu)} / ${uiNumber(c.netRamGB)}</b></td><td class="num" data-label="% ngưỡng CPU / RAM"><span>${pctCell(c.cpuPct, c.ramPct)}</span></td>
      <td class="num" data-label="Host thêm"><span><b>${uiNumber(c.nodes)}</b><span class="muted-sub itsm-why">${esc(why(c))}</span></span></td><td class="num" data-label="Sau bổ sung"><span>${pctCell(c.cpuPctAfter, c.ramPctAfter)}</span></td></tr>`).join('');
  const strip = itsmStrip(fc), pct = (v) => itsmPct(Number.isNaN(v) ? null : v);
  const stripRow = (x) => `<li class="dp-row"><div class="dp-name">${esc(x.c.name)}<span class="muted-sub">${uiNumber(x.c.hosts)} host${x.grown ? '' : ' · chưa tính tăng tự nhiên'}</span></div>
      ${uiDpTrack(strip.axisMax, x.now, x.after, { line: fc.targetPct })}
      <div class="dp-v"><b>${x.metric}</b> <span class="num"><span class="sr-only">hiện tại </span>${pct(x.now)} <span aria-hidden="true">→</span><span class="sr-only">, sau 12 tháng </span> ${pct(x.after)}</span><span class="muted-sub">${x.other} ${pct(x.otherAfter)}</span></div>
      <div class="dp-pill"><b>${x.c.nodes ? `+${uiNumber(x.c.nodes)} host` : Number.isNaN(x.after) ? 'Chưa đủ số' : 'Không thêm host'}</b>${x.c.nodes ? `<span class="muted-sub">${esc(why(x.c))}</span>` : ''}</div></li>`;
  const stripHtml = !strip.items.length ? '' : `<ul class="dp dp-plan">${strip.items.map(stripRow).join('')}</ul>${uiDpAxis(strip.axisMax, fc.targetPct > 90 ? [fc.targetPct] : [fc.targetPct, 100])}
      <p class="dp-key muted-sub"><span><i class="dp-now"></i>Hiện tại</span><span><i class="dp-after"></i>Sau 12 tháng</span><span>Vạch đứng: mục tiêu ${uiNumber(fc.targetPct)} % ngưỡng overcommit</span><span>Nền vàng: 80–100 %, nền đỏ: trên 100 %</span></p>`;
  const num = (k, v, label, extra = '') => `<label class="field"><span>${label}</span><input data-itsm-param="${k}" value="${esc(v === null || v === undefined ? '' : k.endsWith('Core') || k === 'unitPrice' ? uiNumber(v) : v)}" inputmode="decimal"${admin ? '' : ' disabled'}${extra}></label>`;
  const params = `<div class="form-grid-aligned">
      ${num('sockets', p.sockets, 'Socket / host')}${num('coresPerSocket', p.coresPerSocket, 'Core / socket')}${num('ramGB', p.ramGB, 'RAM / host (GB)')}
      ${num('unitPrice', p.unitPrice, `Đơn giá host (đ) ${uiInfo('Nếu giá host đã gồm license OEM thì để trống đơn giá license.', 'Đơn giá host')}`, ' aria-label="Đơn giá host (đ)"')}${num('targetPct', p.targetPct, 'Mục tiêu % ngưỡng')}
      ${num('vmwarePricePerCore', p.vmwarePricePerCore, 'Đơn giá VMware (đ / core)')}${num('windowsPricePerCore', p.windowsPricePerCore, 'Đơn giá Windows (đ / core)')}
      <label class="field"><span>Cluster mặc định</span><select data-itsm-param="defaultCluster"${admin ? '' : ' disabled'}><option value="">Cluster lớn nhất</option>${clusterOpts(p.defaultCluster, p.defaultClusterVc)}</select>${fc.defaultClusterUnmatched ? unmatched : ''}</label>
      <label class="finding-filter-item"><input type="checkbox" data-itsm-param="windowsDatacenter"${p.windowsDatacenter ? ' checked' : ''}${admin ? '' : ' disabled'}><span>Tính Windows Server Datacenter</span></label>
      <label class="finding-filter-item"><input type="checkbox" data-itsm-param="useFactor"${p.useFactor ? ' checked' : ''}${admin ? '' : ' disabled'}><span>Nhân hệ số dùng thật / xin</span></label></div>`;
  const sc = p.standardConfig;
  const stdLine = `<p class="panel-sub">${sc ? `Theo cấu hình chuẩn ${esc(sc.title)} (${esc(sc.quoteCode)})${sc.fxRate ? `, tỷ giá ${uiNumber(sc.fxRate)} chép ngày ${esc(sc.fxDate)}` : ''}.` : 'Chưa lấy cấu hình chuẩn từ báo giá; có thể nhập tay.'}
      <span class="tone-warn" data-itsm-std-warn role="status"></span></p>${admin ? '<div class="sp-pane-actions"><button class="btn btn-ghost btn-sm" type="button" data-itsm-std>Lấy cấu hình chuẩn từ báo giá</button></div>' : ''}`;
  const cell = (r, i, k, label, numeric) => admin
    ? `<input data-itsm-proj="${i}|${k}" value="${esc(r[k] === null || r[k] === undefined ? '' : r[k])}" aria-label="${label} dòng ${i + 1}"${numeric ? ' inputmode="decimal"' : ''}>`
    : esc(r[k] === null || r[k] === undefined ? '—' : String(r[k]));
  const clusterCell = (r, i) => admin ? `<select data-itsm-proj="${i}|cluster" aria-label="Cluster dòng ${i + 1}"><option value="">Mặc định</option>${clusterOpts(r.cluster, r.vcenterKey)}</select>` : esc(r.cluster || 'Mặc định');
  const projects = [...d.inputs.projects, ...(admin ? [{}] : [])];
  const td = (label, html) => `<td data-label="${label}">${html}</td>`;
  const projRows = projects.map((r, i) => `<tr>${td('Dự án', cell(r, i, 'name', 'Dự án'))}${td('Phòng ban', cell(r, i, 'department', 'Phòng ban'))}${td('Cluster', clusterCell(r, i))}
      ${td('Số VM', cell(r, i, 'vms', 'Số VM', true))}${td('vCPU (tổng)', cell(r, i, 'vcpu', 'vCPU', true))}${td('RAM (GB, tổng)', cell(r, i, 'ramGB', 'RAM', true))}${td('Disk (GB, tổng)', cell(r, i, 'diskGB', 'Disk', true))}
      ${admin ? `<td class="stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-itsm-delproj aria-label="Xoá dự án dòng ${i + 1}">Xoá</button></td>` : ''}</tr>`).join('');
  const known = fc.known.map(k => `<tr><td>${esc(k.label)}</td><td>${uiTag(ITSM_KNOWN_SRC[k.source] || k.source)}</td><td>${esc(k.department || '—')}</td><td>${esc(k.cluster || '—')}${k.clusterUnmatched ? unmatched : ''}</td>
      <td class="num">${uiNumber(k.vcpu)} × ${uiNumber(k.factorVcpu, 2)} = ${uiNumber(k.vcpuNet, 1)}</td><td class="num">${uiNumber(k.ramGB)} × ${uiNumber(k.factorRamGB, 2)} = ${uiNumber(k.ramGBNet, 1)}</td></tr>`).join('');
  const recl = fc.reclaims.map(x => `<tr><td>${esc(x.label)}</td><td>${uiTag(x.decision === 'decommission' ? 'Thu hồi' : 'Giảm cấu hình')}</td><td>${esc(x.systemCode || '—')}</td>
      <td>${esc(x.cluster)}</td><td class="num">${uiNumber(x.vcpu)}</td><td class="num">${uiNumber(x.ramGB)}</td></tr>`).join('');
  const pushed = d.inputs.pushedAt ? `Đã đưa vào Kế hoạch ngân sách lúc ${esc(uiDateTime(d.inputs.pushedAt, 'short'))} bởi ${esc(d.inputs.pushedBy || '—')}: ${uiNumber(d.inputs.pushed.nodes)} host · ${uiMoney(d.inputs.pushed.amount)}. ${featureOn('spend') ? navLink('spend-plan', 'inline-link', 'Mở Kế hoạch ngân sách') : ''}` : 'Chưa đưa vào Kế hoạch ngân sách.';
  const lic = fc.license;
  const licPart = (name, cores, amount) => `${name} ${uiNumber(cores)} core${amount === null ? ' (chưa nhập đơn giá)' : ` = ${uiMoney(amount)}`}`;
  const licenseLine = `License cho host mới: ${[licPart('VMware', lic.vmwareCores, lic.vmwareAmount), ...(lic.windowsCores === null ? [] : [licPart('Windows Datacenter', lic.windowsCores, lic.windowsAmount)])].join(' · ')}${lic.amount === null ? '' : ` · tổng ${uiMoney(lic.amount)} (chưa VAT)`}. Chưa trừ quyền sử dụng đang dư.`;
  return `<div data-itsm-result>` + itsmPlanVerdict(d) + `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Nhu cầu ròng theo cluster ${uiInfo(`Ròng = hiện tại + tăng tự nhiên + nhu cầu đã biết − thu hồi (vCPU / RAM GB). % là phần của ngưỡng overcommit; host thêm đạt mục tiêu ${uiNumber(fc.targetPct)} % và N+1. Số host này có thể khác trang Dự phóng tăng trưởng, vốn chỉ ngoại suy xu hướng sử dụng từng cluster.`, 'Cách tính')}</div>
      ${stripHtml}
      <details class="chart-table"${strip.items.length ? '' : ' open'}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table table-stack itsm-clusters" data-ui-sort data-fold="3"><thead><tr><th>Cluster</th><th class="num">Hiện tại (vCPU / GB RAM)</th><th class="num">Thay đổi</th>
        <th class="num">Sau 12 tháng (vCPU / GB RAM)</th><th class="num">% ngưỡng CPU / RAM</th><th class="num">Host thêm</th><th class="num">Sau bổ sung</th></tr></thead>
      <tbody>${rows || uiEmptyRow(7, 'Chưa có dữ liệu host.')}</tbody></table></div></details></section>
    <section class="panel"><div class="kpi-strip">
      <div class="kpi-cell"><div class="kpi-l">Ngân sách (chưa VAT)</div><div class="kpi-v">${t.amount === null ? '—' : uiMoney(t.amount)}</div><div class="kpi-s">${n.unitPrice === null ? 'chưa nhập đơn giá' : `${uiMoney(n.unitPrice)} / host`}</div></div>
      <div class="kpi-cell"><div class="kpi-l">vCPU sau 12 tháng</div><div class="kpi-v">${uiNumber(t.netVcpu)}</div><div class="kpi-s">hiện tại ${uiNumber(t.usedVcpu)}</div></div>
      <div class="kpi-cell"><div class="kpi-l">RAM sau 12 tháng</div><div class="kpi-v">${itsmGB(t.netRamGB)}</div><div class="kpi-s">hiện tại ${itsmGB(t.usedRamGB)}</div></div></div>
      <p class="panel-sub">${navLink('planning', 'inline-link', 'So với Dự phóng tăng trưởng')}</p>
      <p class="panel-sub">${licenseLine}</p>
      <p class="panel-sub">${pushed}</p></section></div>
    <section class="panel" data-itsm-assume><div class="panel-title" role="heading" aria-level="2">Giả định</div>${stdLine}${params}
      <div class="panel-title itsm-sec" role="heading" aria-level="3">Dự án năm ${esc(d.planYear)}</div>
      <p class="panel-sub">Số VM, vCPU, RAM và Disk là tổng của cả dự án.</p>
      <div class="table-scroll"><table class="data-table itsm-proj table-stack"><thead><tr><th>Dự án</th><th>Phòng ban</th><th>Cluster</th><th>Số VM</th><th>vCPU</th><th>RAM (GB)</th><th>Disk (GB)</th>${admin ? '<th><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead>
        <tbody>${projRows || uiEmptyRow(7, 'Chưa có dự án.')}</tbody></table></div>
      ${admin ? `<div class="sp-pane-actions itsm-save-bar"><span>Kết quả đang hiện: <b class="num">${uiNumber(t.nodes)}</b> host</span><button class="btn btn-ghost btn-sm" type="button" data-itsm-addproj>Thêm dòng</button>
        <button class="btn btn-primary btn-sm" type="button" data-itsm-save>Lưu và tính lại</button></div><p class="src-result" data-itsm-msg role="alert"></p>` : ''}</section>
    ${itsmFold('known', 'Nhu cầu đã biết và thu hồi', `${uiNumber(fc.known.length)} nhu cầu, ${uiNumber(fc.reclaims.length)} VM thu hồi`, `
      <div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr><th>Nhu cầu</th><th>Nguồn</th><th>Phòng ban</th><th>Cluster</th><th class="num">vCPU × hệ số</th><th class="num">RAM × hệ số</th></tr></thead>
        <tbody>${known || uiEmptyRow(6, 'Không có.')}</tbody></table></div>
      <div class="panel-title itsm-sec" role="heading" aria-level="3">Thu hồi đã cam kết (rà soát owner)</div>
      <div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr><th>VM</th><th>Quyết định</th><th>Hệ thống</th><th>Cluster</th><th class="num">vCPU</th><th class="num">RAM (GB)</th></tr></thead>
        <tbody>${recl || uiEmptyRow(6, 'Không có.')}</tbody></table></div>`)}`;
}

/* Same ranges as the server (itsm/annual.clean_inputs), so every wrong box is marked at once. Only a price may stay empty: the server would put the default back without a word. */
const ITSM_RANGE = { sockets: [1, 8], coresPerSocket: [1, 256], ramGB: [16, 65536], targetPct: [50, 100],
  unitPrice: [0, 1e13], vmwarePricePerCore: [0, 1e13], windowsPricePerCore: [0, 1e13] };

function itsmPlanCheck(sec) {
  sec.querySelectorAll('input[data-itsm-param]:not([type="checkbox"])').forEach(el => {
    const [lo, hi] = ITSM_RANGE[el.dataset.itsmParam], v = el.value.replace(/\s/g, '');
    const n = /^\d[\d.,]*$/.test(v) ? Number(v.replace(/[.,](?=\d{3}(\D|$))/g, '').replace(',', '.')) : NaN;      // 1.500.000 and 1,5
    el.setCustomValidity((!v && lo === 0) || (n >= lo && n <= hi) ? '' : `Nhập số từ ${uiNumber(lo)} đến ${uiNumber(hi)}.`);
    el.oninput = () => el.setCustomValidity('');
  });
  // a row with anything typed in it needs a name and the three sizes the forecast adds up (the server drops it, or counts 0, without a word)
  sec.querySelectorAll('[data-itsm-proj$="|name"]').forEach(name => {
    const row = name.closest('tr'), box = (k) => row.querySelector(`[data-itsm-proj$="|${k}"]`);
    const used = [...row.querySelectorAll('input, select')].some(el => el.value.trim());
    [['name', 'Nhập tên dự án, hoặc xoá dòng này.', (v) => v], ['vms', 'Nhập số VM lớn hơn 0.', (v) => /[1-9]/.test(v)],
      ['vcpu', 'Nhập tổng vCPU lớn hơn 0.', (v) => /[1-9]/.test(v)], ['ramGB', 'Nhập tổng RAM (GB) lớn hơn 0.', (v) => /[1-9]/.test(v)]].forEach(([k, msg, ok]) => {
      const el = box(k);
      el.setCustomValidity(used && !ok(el.value.trim()) ? msg : '');
      el.oninput = () => el.setCustomValidity('');
    });
  });
  return uiFormValid(sec);
}

function itsmPlanBody(mount) {
  const params = {};
  mount.querySelectorAll('[data-itsm-param]').forEach(el => {
    params[el.dataset.itsmParam] = el.type === 'checkbox' ? el.checked : el.value.trim().replace(/[.\s](?=\d{3}(\D|$))/g, '');      // 250.000.000 as typed
  });
  const std = itsmState.annual.inputs.params.standardConfig;
  if (std) params.standardConfig = std;              // keep it across saves (the server drops unknown keys otherwise)
  const dc = mount.querySelector('select[data-itsm-param="defaultCluster"]');
  params.defaultClusterVc = dc && dc.value ? dc.selectedOptions[0].dataset.vc || '' : '';
  const rows = [];
  mount.querySelectorAll('[data-itsm-proj]').forEach(el => {
    const [i, k] = el.dataset.itsmProj.split('|');
    rows[i] = rows[i] || {};
    rows[i][k] = el.value.trim();
    if (k === 'cluster') rows[i].vcenterKey = el.value ? el.selectedOptions[0].dataset.vc || '' : '';
  });
  return { params, projects: rows.filter(r => r && Object.values(r).some(v => v)) };
}

/* Confirm before writing the budget lines. */
function itsmPushConfirm(d) {
  const y = d.planYear, fc = d.forecast, noLic = fc.license.amount === null;
  uiPanelDialog('Đưa vào Kế hoạch ngân sách', `<p>Ghi vào Kế hoạch ngân sách năm ${esc(y)} (chưa VAT): <b>${uiNumber(fc.totals.nodes)} host</b> · hạ tầng <b>${uiMoney(fc.totals.amount || 0)}</b>${noLic ? '' : ` · license <b>${uiMoney(fc.license.amount)}</b>`}.</p>
    ${noLic ? '<p class="muted-sub">Chưa có đơn giá license nên không tạo dòng License cho host mới.</p>' : ''}`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="itsmPushOk">Tạo dòng Capex</button>`);
  const dlg = $('#spDialog');
  return new Promise((resolve) => {
    let ok = false;
    $('#itsmPushOk').onclick = () => { ok = true; dlg.close(); };
    $('#spDialogBody').onclick = null;
    dlg.addEventListener('close', () => resolve(ok), { once: true });
  });
}

async function itsmAnnualClick(e, mount) {
  const dl = e.target.closest('[data-itsm-dl]');
  if (dl) {
    const fmt = dl.dataset.itsmDl;
    return ({ pdf: api.itsm.annualPdf, xlsx: api.itsm.annualXlsx })[fmt].download({ query: { year: itsmState.year } }, `ICO_Nhu_cau_ha_tang.${fmt}`);
  }
  if (e.target.closest('[data-itsm-addproj]')) {
    const tb = e.target.closest('section').querySelector('tbody');
    const i = tb.querySelectorAll('tr').length;
    const tpl = tb.querySelector('tr:last-child');
    tb.insertAdjacentHTML('beforeend', tpl.outerHTML.replaceAll(/data-itsm-proj="\d+\|/g, `data-itsm-proj="${i}|`).replaceAll(/(<input[^>]*?) value="[^"]*"/g, '$1'));
    return null;
  }
  const del = e.target.closest('[data-itsm-delproj]');
  if (del) {
    const tb = del.closest('tbody'), row = del.closest('tr');
    if (tb.rows.length > 1) row.remove(); else row.querySelectorAll('input, select').forEach(el => { el.value = ''; });
    [...tb.rows].forEach((tr, i) => tr.querySelectorAll('[data-itsm-proj]').forEach(el => {
      el.dataset.itsmProj = `${i}|${el.dataset.itsmProj.split('|')[1]}`;
      el.setAttribute('aria-label', el.getAttribute('aria-label').replace(/\d+$/, String(i + 1)));
    }));
    tb.dispatchEvent(new Event('input', { bubbles: true }));
    tb.rows[Math.min(row.sectionRowIndex < 0 ? tb.rows.length - 1 : row.sectionRowIndex, tb.rows.length - 1)].querySelector('input')?.focus();
    return null;
  }
  if (e.target.closest('[data-itsm-price]')) {
    const box = mount.querySelector('[data-itsm-param="unitPrice"]');
    box.scrollIntoView({ block: 'center' });
    box.focus({ preventScroll: true });
    return null;
  }
  if (e.target.closest('[data-itsm-save]')) {
    const sec = e.target.closest('section');
    if (!itsmPlanCheck(sec)) return null;
    let d;
    try { d = await api.itsm.annualInputs(itsmState.annual.planYear, { body: itsmPlanBody(mount) }); }
    catch (err) { uiSetStatus(sec.querySelector('[data-itsm-msg]'), err.message, 'error'); return null; }
    itsmPlanDraw(mount, d);
    const hosts = d.forecast.totals.nodes;
    uiToast(`Đã lưu giả định năm ${d.planYear}: ${uiNumber(d.inputs.projects.length)} dự án, ${hosts ? `cần thêm ${uiNumber(hosts)} host` : 'không cần thêm host'}.`);
    return null;
  }
  if (e.target.closest('[data-itsm-std]')) { if (await uiMayLeave()) await itsmStdDialog(mount); return null; }
  if (e.target.closest('[data-itsm-push]')) {
    const d = await api.itsm.annualView({ query: { year: itsmState.year } });      // what the server will write is read just before asking
    itsmPlanDraw(mount, d);
    const y = d.planYear;
    if (!await itsmPushConfirm(d)) return null;
    const r = await api.itsm.annualToBudget(y);
    const lic = r.snapshot.license && r.snapshot.license.amount !== null ? ` · license ${uiMoney(r.snapshot.license.amount)}` : '';
    uiToast(r.plan ? `Đã cập nhật ${r.plan.label}: ${uiNumber(r.snapshot.nodes)} host · ${uiMoney(r.snapshot.amount)}${lic}`
      : `Đã lưu ${uiNumber(r.snapshot.nodes)} host · ${uiMoney(r.snapshot.amount)}${lic}. Năm ${y} chưa có kế hoạch ngân sách nháp, dòng sẽ có khi tạo kế hoạch`,
      { undo: () => { location.hash = homeLink('spend-plan'); }, undoLabel: 'Mở Kế hoạch ngân sách', undone: '' });
    renderItsmView();
  }
  return null;
}

/* Đối soát cấp mới (G7d): new-VM requests against the VM that was built. Data: api.itsm.provision (one source for the page,
   the VM card, PDF and Excel). A status maps to a MASTER level; "retired" is a fact, so a neutral tag. */
const ITSM_PV_LEVEL = { ok: 'ok', wait: 'warn', processing: 'warn', unlinked: 'warn', nodata: 'warn', diff: 'bad', missing: 'bad' };
const ITSM_PV_POINT = { ok: 'Đạt', diff: 'Lệch', wait: 'Chờ', nodata: 'Thiếu dữ liệu', na: 'Không áp dụng' };
const ITSM_PV_POINT_TONE = { ok: 'ok', diff: 'bad', wait: 'warn', nodata: 'warn' };
const ITSM_PV_NAMES = { vcpu: 'vCPU', ramGB: 'RAM (GB)', diskGB: 'Disk (GB)', ip: 'IP', subnet: 'Subnet', os: 'HĐH', backup: 'Backup', monitoring: 'Giám sát', owner: 'Hệ thống' };
const ITSM_PV_ORDER = ['missing', 'diff', 'unlinked', 'nodata', 'processing', 'wait', 'ok', 'retired'];      // heaviest first

// MASTER §3: the pill carries the level word, the request status stays as plain text next to it.
const itsmPvStatus = (st, label) => (st === 'retired' || !ITSM_PV_LEVEL[st] ? uiTag(label)
  : `${uiPill(...UI_LEVELS[ITSM_PV_LEVEL[st]])} <span class="muted-sub pv-label">${esc(label)}</span>`);
const itsmPvShow = (v) => (Array.isArray(v) ? v.join(', ') : v === null || v === undefined || v === '' ? '—' : String(v));

function itsmPvPoint(k, pt) {
  const label = ITSM_PV_POINT[pt.state] || pt.state, tone = ITSM_PV_POINT_TONE[pt.state];
  const tip = `${label} — ${ITSM_PV_NAMES[k] || k}: phiếu ${itsmPvShow(pt.expected)} → thực tế ${itsmPvShow(pt.actual)}${pt.actualNow !== undefined && pt.actualNow !== null ? ` (hiện nay ${itsmPvShow(pt.actualNow)})` : ''}${pt.note ? ` · ${pt.note}` : ''}`;
  return `<li><span class="muted-sub">${esc(ITSM_PV_NAMES[k] || k)}</span><span class="pv-pt">${tone ? uiPill(...UI_LEVELS[tone], tip) : uiTag(label, tip)}</span></li>`;
}

/* The points of one line: all of them (page) or only those that differ (VM card). */
function itsmPvPoints(points, onlyDiff) {
  const keys = Object.keys(points || {}).filter(k => !onlyDiff || points[k].state === 'diff');
  return keys.length ? `<ul class="pv-points">${keys.map(k => itsmPvPoint(k, points[k])).join('')}</ul>` : '<span class="muted-sub">—</span>';
}

function itsmPvLines(r) {
  const rows = r.lines.map(l => `<tr><td><b>${l.ciId ? `<a class="entity-link" href="#/entity?type=ci&id=${l.ciId}">${esc(l.vmName || '—')}</a>` : esc(l.vmName || '—')}</b><span class="muted-sub">${esc(l.ip || l.requestedIp || 'chưa có IP')}</span></td>
      <td data-label="Trạng thái"><span>${itsmPvStatus(l.status, l.statusLabel)}</span></td>
      <td data-label="Cơ sở chấm">${l.basis === 'handover' ? uiTag('lúc bàn giao') : l.basis === 'latest' ? uiTag('mới nhất') : '—'}${l.capturedAt ? `<span class="muted-sub">${esc(itsmWhen(l.capturedAt))}</span>` : ''}</td>
      <td class="stack-actions">${itsmPvPoints(l.points)}</td></tr>`).join('');
  return `<div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>VM · IP</th><th>Trạng thái</th><th>Cơ sở chấm</th><th>Điểm kiểm</th></tr></thead>
      <tbody>${rows || uiEmptyRow(4, 'Phiếu chưa có dòng VM.')}</tbody></table></div>
      <p><a class="btn btn-secondary btn-sm" href="#/demand?id=${r.id}&status=all">Mở yêu cầu và nội dung gốc</a></p>`;
}

const itsmPvRank = (r) => ITSM_PV_ORDER.indexOf(r.status);
const itsmPvSortValue = (r, key) => (key === 'status' ? -itsmPvRank(r) : key === 'req' ? r.reqId : key === 'project' ? r.project || '' : Date.parse(r.resolvedAt) || 0);

/* "Xin X → cấp Y" of the differing sizes, right on the row. */
function itsmPvGap(r) {
  const gaps = r.lines.flatMap(l => ['vcpu', 'ramGB', 'diskGB'].filter(k => l.points?.[k]?.state === 'diff')
    .map(k => `${ITSM_PV_NAMES[k]}: xin ${itsmPvShow(l.points[k].expected)} → cấp ${itsmPvShow(l.points[k].actual)}`));
  return gaps.length ? `<span class="muted-sub">${esc(gaps.join(' · '))}</span>` : '';
}

function itsmPvVerdict(d) {
  const s = d.summary, bad = (s.diff || 0) + (s.missing || 0), soft = (s.unlinked || 0) + (s.nodata || 0) + (s.processing || 0);
  const worst = d.requests.filter(r => r.status === 'missing' || r.status === 'diff').sort((a, b) => itsmPvRank(a) - itsmPvRank(b))[0];
  return uiVerdict(bad ? 'bad' : soft ? 'warn' : d.requests.length ? 'ok' : 'na', `${uiNumber(d.requests.length)} phiếu cấp VM đã đóng`,
    bad ? `${uiNumber(bad)} phiếu lệch cấu hình hoặc chưa thấy VM thật${worst ? `, ví dụ #${worst.reqId}` : ''}.`
      : soft ? `${uiNumber(soft)} phiếu chưa đủ dữ liệu để đối soát; không có phiếu lệch.` : d.requests.length ? 'Mọi phiếu cấp VM đã đóng khớp VM thật.' : 'Chưa có phiếu cấp VM nào đã đóng để đối soát.',
    [], 'Kết luận đối soát cấp mới');
}

function itsmPvMonths(cur) {
  const d = new Date(), out = [];
  for (let i = 0; i < 12; i++) { out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`); d.setMonth(d.getMonth() - 1, 1); }
  if (cur && !out.includes(cur)) out.push(cur);
  return `<option value="">Mọi tháng</option>${out.map(m => `<option value="${esc(m)}"${m === cur ? ' selected' : ''}>${esc(m.split('-').reverse().join('/'))}</option>`).join('')}`;
}

function itsmPvHtml(d) {
  const pv = itsmState.pv, on = new Set(pv.status ? pv.status.split(',') : []);
  const cards = ITSM_PV_ORDER.filter(k => d.statusLabels[k] && (d.summary[k] || on.has(k))).map(k => `<button class="hm-view" type="button"
      aria-pressed="${on.has(k)}" data-pv-status="${k}">${esc(d.statusLabels[k])} <b class="num">${uiNumber(d.summary[k] || 0)}</b></button>`).join('');
  const sort = appState.sort.table.itsmPv || (appState.sort.table.itsmPv = { key: 'status', dir: 'desc' });
  const listed = on.size ? d.requests.filter(r => on.has(r.status)) : d.requests;      // the tiles filter the table only: counts and verdict stay
  const byStatus = sort.key === 'status';
  let group = null;
  const rows = applySort(listed, 'itsmPv', itsmPvSortValue).map(r => {
    const head = byStatus && r.status !== group ? `<tr class="pv-group"><th colspan="4" scope="colgroup">${itsmPvStatus(r.status, r.statusLabel)} <span class="muted-sub">${uiNumber(d.summary[r.status] || 0)} phiếu</span></th></tr>` : '';
    group = r.status;
    const open = pv.open.has(r.id);
    const code = r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">#${esc(r.reqId)}</a>` : `#${esc(r.reqId)}`;
    return `${head}<tr class="infra-row" tabindex="0" aria-expanded="${open}" data-pv-req="${r.id}"><td>${code}<span class="muted-sub">${esc(r.subject || '')}</span></td>
        <td data-label="Dự án · hệ thống"><span>${esc(r.project || '—')}<span class="muted-sub">${esc(r.system || 'chưa gán hệ thống')}</span></span></td>
        <td data-label="Đóng lúc">${r.resolvedAt ? esc(itsmWhen(r.resolvedAt)) : '—'}</td><td data-label="Trạng thái"><span>${byStatus ? `<span class="sr-only">${esc(r.statusLabel)}</span>${itsmPvGap(r) || '<span aria-hidden="true">—</span>'}` : `${itsmPvStatus(r.status, r.statusLabel)}${itsmPvGap(r)}`}</span></td></tr>`
      + (open ? `<tr><td colspan="4">${itsmPvLines(r)}</td></tr>` : '');
  }).join('');
  const q = new URLSearchParams(Object.entries({ status: pv.status, month: pv.month }).filter(([, v]) => v)).toString();
  const tools = uiPhoneFold(`<div class="panel-toolbar itsm-pv-tools"><label class="field"><span>Tháng đóng phiếu</span><select data-pv-month>${itsmPvMonths(pv.month)}</select></label>
        <button class="btn btn-secondary btn-sm" type="button" data-pv-dl="pdf" data-q="${esc(q)}"><i data-lucide="file-text"></i>Xuất PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-pv-dl="xlsx" data-q="${esc(q)}"><i data-lucide="sheet"></i>Xuất Excel</button></div>`, { active: pv.month ? 1 : 0 });
  return itsmPvVerdict(d) + `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đối soát VM cấp mới ${uiInfo('Phiếu cấp VM đã đóng so với VM thực tế: cấu hình, IP, subnet, HĐH, backup, giám sát, hệ thống. Chấm theo lần đồng bộ đầu tiên sau khi đóng phiếu (bàn giao); chưa có thì lấy mới nhất. Lệch có chủ ý: bấm Bỏ qua ở Kiểm kê → Đối soát dữ liệu (quy tắc X07).', 'Cách đối soát')}</div></div>${tools}</div>
      <div class="hm-views itsm-pv-chips" role="group" aria-label="Lọc theo trạng thái">${cards}</div>
      ${on.size ? `<p><button class="btn btn-ghost btn-sm" type="button" data-pv-clear>Bỏ lọc (đang xem ${uiNumber(listed.length)} / ${uiNumber(d.requests.length)} phiếu)</button></p>` : ''}
      <div class="table-scroll"><table class="data-table table-stack" id="itsmPvTable" data-fold="3"><thead><tr><th data-key="req">Phiếu ServiceDesk</th><th data-key="project">Dự án · hệ thống</th><th data-key="date">Đóng lúc</th><th data-key="status">Trạng thái</th></tr></thead>
      <tbody>${rows || uiEmptyRow(4, 'Không có phiếu khớp bộ lọc.')}</tbody></table></div></section>`;
}

function itsmPvDraw(mount) {
  mount.innerHTML = itsmPvHtml(itsmState.pv.data);
  bindSortableHeaders('itsmPvTable', 'itsmPv', () => itsmPvDraw(mount));
  highlightSortHeaders('itsmPvTable', 'itsmPv');
  refreshIcons();
}

async function itsmProvRender(mount) {
  const pv = itsmState.pv, hp = uiHashParams();
  if (hp.has('status')) pv.status = hp.get('status');
  if (hp.has('month')) pv.month = /^\d{4}-(0[1-9]|1[0-2])$/.test(hp.get('month')) ? hp.get('month') : '';
  uiSetHashParams({ status: pv.status, month: pv.month });
  // every status of the month: the status tiles filter on the page
  pv.data = await api.itsm.provision({ query: new URLSearchParams(pv.month ? { month: pv.month } : {}) });
  itsmPvDraw(mount);
}

function itsmProvClick(e, mount) {
  const pv = itsmState.pv;
  const dl = e.target.closest('[data-pv-dl]');
  if (dl) { ({ pdf: api.itsm.provisionPdf, xlsx: api.itsm.provisionXlsx })[dl.dataset.pvDl].download({ query: dl.dataset.q }, `ICO_Doi_soat_cap_VM_moi.${dl.dataset.pvDl}`); return; }
  const card = e.target.closest('[data-pv-status]');
  if (card || e.target.closest('[data-pv-clear]')) {
    const on = new Set(card && pv.status ? pv.status.split(',') : []);
    if (card && !on.delete(card.dataset.pvStatus)) on.add(card.dataset.pvStatus);
    pv.status = [...on].join(',');
    uiSetHashParams({ status: pv.status });
    itsmPvDraw(mount);
    mount.querySelector(card ? `[data-pv-status="${card.dataset.pvStatus}"]` : '[data-pv-status]')?.focus({ preventScroll: true });
    return;
  }
  const row = e.target.closest('[data-pv-req]');
  if (row && !e.target.closest('a')) {
    const id = Number(row.dataset.pvReq);
    if (!pv.open.delete(id)) pv.open.add(id);
    itsmPvDraw(mount);
    mount.querySelector(`[data-pv-req="${id}"]`)?.focus({ preventScroll: true });
  }
}
