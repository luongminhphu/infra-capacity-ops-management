/* Đợt thanh toán (Hợp đồng & thanh toán): list → detail of payments; moved out of home.js (audit FE-35).
   Loaded after home.js; opens contract details from the lazy spend module via uiRequire('spend'). */

/* ---------------------------------------------------------------- Hợp đồng & thanh toán → Đợt thanh toán */
/* List → detail (pages/danh-sach.md): payments grouped by due date with a total per group; selecting one opens its own
   pane (checklist, next-step button) beside the list; "Mở hợp đồng" opens the contract. */
const PAY_DEFAULT = { status: 'open' };
const payListState = { ...PAY_DEFAULT, q: '', selected: null, data: null, raw: null, bound: false };
const PAY_VIEWS = [['open', 'Chưa thanh toán'], ['paid', 'Đã thanh toán'], ['all', 'Tất cả']];

/* The group header already says "Chưa có hạn"; a row only adds a real condition. */
const payDue = (p) => p.dueDate || p.dueLabel !== 'Chưa có hạn' ? p.dueLabel || '' : '';

function payBuckets(items) {
  const today = new Date(new Date().toDateString());
  const days = (d) => Math.round((new Date(d) - today) / 86400000);
  const key = (p) => p.status === 'paid' ? 'paid' : !p.dueDate ? 'nodue' : days(p.dueDate) < 0 ? 'overdue' : days(p.dueDate) <= 30 ? 'd30' : days(p.dueDate) <= 90 ? 'd90' : 'later';
  return [['overdue', 'Quá hạn'], ['d30', 'Trong 30 ngày'], ['d90', '31–90 ngày'], ['later', 'Sau 90 ngày'], ['nodue', 'Chưa có hạn'], ['paid', 'Đã thanh toán']]
    .map(([k, label]) => { const g = items.filter(p => key(p) === k); return { label, items: g, sum: g.reduce((t, p) => t + (Number(p.amount) || 0), 0) }; })
    .filter(g => g.items.length);
}

/* One-sentence conclusion above the KPIs (MASTER §1). */
function payVerdict(g, items) {
  const { open, overdue, missingDocs: missing, waitingContract: waiting = 0 } = g;
  const label = 'Kết luận thanh toán';
  const points = [...(missing ? [`${missing} đợt thiếu hồ sơ bắt buộc.`] : []), ...(waiting ? [`${waiting} đợt chờ hợp đồng ký.`] : [])];
  if (!open) return uiNote('Không có đợt nào đang chờ thanh toán.');
  const band = (tone, word, html, pts) => uiVerdictBand(UI_LEVELS[tone][0], `${word ? spFinTag(tone, word) : uiPill(tone, UI_LEVELS[tone][1])}<span>${open} đợt chưa thanh toán</span>`, html, uiVerdictPoints(pts), label);
  const late = items.find(p => p.status !== 'paid' && p.tone === 'crit');   // soonest due first
  if (overdue) return band('crit', '', `${esc(overdue)} đợt quá hạn${late ? `, lâu nhất ${spRecLink('contracts', late.contractCode)} ${esc(payName(late))} (${esc(late.dueLabel.toLowerCase())})` : ''}.`, points);
  if (missing) return band('warn', 'Thiếu hồ sơ', `${missing} đợt thiếu hồ sơ bắt buộc, chưa nộp được.`, waiting ? points.slice(1) : []);
  if (waiting) return band('warn', 'Chờ hợp đồng', `${waiting} đợt chờ hợp đồng ký, chưa nộp được hồ sơ.`, []);
  return band('ok', 'Đúng hạn', 'Không có đợt nào quá hạn hay thiếu hồ sơ.', []);
}

async function renderPaymentsPage(keepPane, reuse, want = '') {      // want: the ?p= the page was entered with, honoured once
  const mount = $('#spendMount');
  if (!keepPane) {      // entered from the menu: always "Chưa thanh toán" — a remembered "Đã thanh toán" hid what is due
    payListState.kept = null;
    payListState.status = uiHashParams().get('status') || PAY_DEFAULT.status;
    payListState.selected = want || payListState.selected;
  }
  if (!(reuse && payListState.raw)) {   // a search keystroke re-filters the last load
    try { payListState.raw = await api.spendPayments.allPayments({ query: { status: payListState.status } }); }
    catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  }
  const d = { ...payListState.raw };
  const q = payListState.q.trim().toLowerCase();
  if (q) d.items = d.items.filter(p => [p.contractCode, p.contractTitle, p.title, payName(p), p.vendor].some(v => (v || '').toLowerCase().includes(q)));   // client side, like the other lists
  payListState.data = d;
  const pid = (p) => `${p.contractCode}:${p.seq}`;
  const kept = payListState.kept;      // just changed here: stays listed and selected although the view would drop it
  if (kept && pid(kept) === payListState.selected && !d.items.some(p => pid(p) === payListState.selected)) d.items = [...d.items, kept];
  if (!d.items.some(p => pid(p) === payListState.selected)) payListState.selected = d.items.length && !want ? pid(d.items[0]) : null;      // a linked instalment is never swapped for another one
  const row = (p) => `<li class="sp-li" role="option" id="pay-opt-${esc(pid(p).replace(/[^\w-]/g, '_'))}" data-pay-pick="${esc(pid(p))}" aria-selected="${pid(p) === payListState.selected}">
      <span class="hm-lv lv-${esc(p.status === 'paid' ? 'ok' : p.tone)}" aria-hidden="true"></span>
      <span class="sp-li-t">${esc(payName(p))}</span>
      <span class="sp-li-r"><b class="num">${uiMoney(p.status === 'paid' ? p.paidAmount ?? p.amount : p.amount, 'VND', 3)}</b>${p.status === 'paid' ? `Đã trả ${esc(uiDate(p.paidAt))}` : esc(payDue(p))}</span>
      <span class="sp-li-m">${esc(p.contractCode)} · ${esc(p.vendor || 'chưa có nhà cung cấp')}</span>
      <span class="sp-li-s">${p.dueDate ? `hạn ${esc(uiDate(p.dueDate))} · ` : ''}hồ sơ ${esc(p.docsDone)}/${esc(p.docsTotal)}${p.status === 'pending' && p.requiredMissing.length && p.reached === false ? ` · Chờ hợp đồng${p.nextStep ? `: ${esc(p.nextStep)}` : ''}` : ''}</span>
      ${spOverHtml(p, (h) => `<span class="sp-li-s">${h}</span>`)}
      <span class="sr-only">${esc(p.statusLabel)}; ${esc(payDue(p))}</span></li>`;
  const groups = payBuckets(d.items).map(g => `<li class="hm-group" role="presentation"><span>${esc(g.label)}</span><span class="num">${uiMoney(g.sum, 'VND', 3)}</span></li>${g.items.map(row).join('')}`).join('');
  const g = d.global || { open: 0, overdue: 0, missingDocs: 0, openTotal: d.openTotal || 0 };
  const { open, overdue, missingDocs: missing } = g;
  const payViewLabel = PAY_VIEWS.find(([k]) => k === payListState.status)?.[1] || payListState.status;
  const kpis = `<div class="kpi-strip-wrap">${uiKpiStrip([
      { label: 'Chưa thanh toán', tip: 'Tổng tiền các đợt chưa ghi nhận thanh toán, gồm cả đợt quá hạn. Đợt đã trả không tính.', valueHtml: uiMoney(g.openTotal, 'VND', 3), sub: `${open} đợt chưa thanh toán` },
      { label: 'Quá hạn', valueHtml: `<span class="${overdue ? 'tone-crit' : ''}">${overdue}</span>`, unit: 'đợt', sub: 'Đã qua hạn thanh toán, chưa ghi nhận' },
      { label: 'Thiếu hồ sơ bắt buộc', tip: 'Đợt chưa trả mà checklist còn mục bắt buộc chưa có tài liệu. “Chờ hợp đồng” nghĩa là hợp đồng chưa ký và chưa có đợt nào đã nộp hoặc đã trả, nên chưa cần đủ hồ sơ.', valueHtml: `<span class="${missing ? 'tone-warn' : ''}">${missing}</span>`, unit: 'đợt', sub: 'Đợt đã đến bước thanh toán' },
    ])}</div>`;
  const batch = spCan('approver') && payBatchable().length > 1 ? '<button class="btn btn-secondary btn-sm" type="button" data-pay-batch><i data-lucide="check"></i>Ghi nhận nhiều đợt</button>' : '';
  const keepNode = keepPane ? $('#ctDetail') : null;      // the node itself: typed values and its handlers survive a redraw
  mount.innerHTML = `
    ${payVerdict(g, payListState.raw.items)}
    ${uiPhone() ? '' : kpis}
    <h2 class="sr-only">Danh sách đợt thanh toán</h2>
    <section class="hm-split panel sp-split" aria-label="Danh sách đợt thanh toán">
      <div class="hm-list">
        ${spToolbar(uiViews('data-paylist', payListState.status, PAY_VIEWS.map(([k, t]) => [k, esc(t)])), uiPhone() ? '' : batch)}
        ${spSearchRow('payQ', `value="${esc(payListState.q)}" placeholder="Mã hợp đồng, tên đợt, nhà cung cấp"`, uiPhoneFold(`${uiPhone() ? batch : ''}${uiXlsxButton('data-pay-xlsx')}`))}
        ${spFilterChip(payListState.status === PAY_DEFAULT.status || payListState.status === 'all' ? [] : [payViewLabel])}
        ${groups ? `<ul class="hm-rows" id="payList" role="listbox" tabindex="0" aria-label="Đợt thanh toán, nhóm theo hạn">${groups}</ul>` : q || payListState.status !== 'all' ? spFilteredEmpty('đợt', [q && `khớp “${q}”`, payListState.status !== 'all' && payViewLabel.toLowerCase()].filter(Boolean), q ? undefined : '<button class="btn btn-ghost btn-sm" type="button" data-paylist="all">Xem tất cả</button>') : uiEmpty('Không có đợt thanh toán nào. Bước 1: ký hợp đồng. Bước 2: lập lịch thanh toán trong', navLink('spend-contracts', 'inline-link', 'chi tiết hợp đồng') + '. Bước 3: đợt hiện ở đây để nộp hồ sơ và ghi nhận thanh toán.')}
        <div class="hm-hint"><span>${d.items.length} đợt · sớm nhất trước</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>
      </div>
      <div class="hm-detail sp-detail" id="ctDetail" aria-live="polite" aria-labelledby="spPaneTitle">${want && !payListState.selected ? uiError(`Đợt ${want} không có trong danh sách “${payViewLabel}”. Đợt có thể đã thanh toán, hoặc đường dẫn sai.`, '', '<button class="btn btn-secondary btn-sm" type="button" data-paylist="all">Xem tất cả</button>', 'Không tìm thấy', 'missing') : d.items.length ? uiNote('Đang mở…') : uiEmpty('Chưa có đợt nào để chọn.', navLink('spend-contracts', 'btn btn-secondary btn-sm', 'Mở Hợp đồng để thêm đợt'))}</div>
    </section>${uiPhone() ? kpis : ''}`;
  if (keepNode) $('#ctDetail').replaceWith(keepNode);
  refreshIcons();
  payBindList();
  if (!keepPane && payListState.selected && (uiWide() || want === payListState.selected)) payOpenPick(payListState.selected);
}

/* The title without a leading "Đợt N" (the number is shown on its own); "Đợt N" plus the rest as the name. */
const payRest = (p) => (p.title || '').trim().replace(/^đợt\s*\d+\s*[–—:·-]?\s*/i, '');
const payName = (p) => payRest(p) ? `Đợt ${p.seq} · ${payRest(p)}` : `Đợt ${p.seq}`;

/* Open the instalment's own pane (or dialog): head with contract + amount / due / status, checklist, next-step button. */
async function payOpenPick(key, focus) {
  const p = (payListState.data && payListState.data.items || []).find(x => `${x.contractCode}:${x.seq}` === key);
  if (!p) return;
  if (key !== payListState.selected) {      // another row: typed payment data is asked about, then the half-filled form is closed
    if (!await uiMayCloseDialog()) return;
    uiMarkClean(); payState.editing = null;
  }
  payListState.selected = key;
  uiListSelect('#payList', 'payPick', key, focus);
  uiRequire('spend').then(() => payShowItem(p)).then(() => uiListSelect('#payList', 'payPick', key, focus), (err) => uiAlert(err.message));
}

async function payShowItem(row) {
  const code = row.contractCode;
  const d = await api.spendPayments.listPayments(code);
  const it = d.items.find(x => x.id === row.id);
  if (!it) throw new Error('Đợt thanh toán không còn tồn tại.');
  spRecent('payment', code, `${payName(row)} · ${row.contractTitle || code}`);
  Object.assign(payState, { code, data: d, open: new Set([it.id]), editing: payState.code === code ? payState.editing : null });
  payState.plans.delete(it.id);
  const lead = `<p class="pay-pane-lead">${spRefLink(code)} ${esc(row.contractTitle || '')}${row.vendor ? ` · ${esc(row.vendor)}` : ''}</p>
    <div class="pay-summary"><span>Số tiền: <b>${spMoney(it.amount)}</b></span>
      ${it.status === 'paid' ? `<span>Đã trả: <b>${spMoney(it.paidAmount ?? it.amount)}</b> ngày ${spDate(it.paidAt)}${it.paymentRef ? ` · ${esc(it.paymentRef)}` : ''}${it.paidAmount !== null && it.paidAmount !== it.amount ? ` ${uiTag('Khác số tiền đợt')}` : ''}</span>` : ''}
      <span>${it.status === 'paid' ? '' : spFinTag(it.tone, it.dueLabel)}${it.dueDate ? ` Hạn ${spDate(it.dueDate)}` : ''}</span>
      ${spOverHtml(row, (h) => `<span>${h}</span>`)}
      ${payHead(it).done ? '' : `<span>${spStatus(...(PAY_STATUS[it.status] || ['na', it.statusLabel]))}</span>`}</div>`;
  // a contract not yet signed: the step is the contract's (row.nextStep), not "Nộp hồ sơ"
  const waiting = it.status === 'pending' && it.reached === false;
  const actions = spActionsHtml({
    primary: waiting ? { attr: 'data-pay-contract="1"', label: `Mở hợp đồng${row.nextStep ? `: ${esc(row.nextStep)}` : ''}`, cls: 'btn-primary' } : payPrimary(it, 'btn-primary'),
    state: waiting ? '' : payStateText(it), secondary: waiting ? [] : [{ attr: 'data-pay-contract="1"', label: 'Mở hợp đồng' }], more: payMore(it) });
  if (appState.view === 'spend' && spState.sub === 'payments') uiSetHashParams({ p: `${code}:${row.seq}` });
  const host = uiPaneOrDialog('#ctDetail', esc(payName(row)), code, `${lead}<div class="pay-item open"><div class="pay-body">${payItemHtml(it, code, true)}</div></div>`, actions, undefined, 'p');
  dbHydrate(host); payBulkHydrate(host.querySelectorAll('.pay-item'));
  payTrackDirty(host);
  if (typeof aiGate === 'function') aiGate(host);
  // a change redraws the list first (it replaces #ctDetail), then this pane again
  payBind(code, host, async () => {
    const fresh = (await api.spendPayments.listPayments(code)).items.find(x => x.id === row.id);
    payListState.kept = fresh ? { ...row, ...fresh, contractCode: code } : null;
    await renderPaymentsPage(true);
    if (fresh) return payShowItem(payListState.kept);
    payOpenPick(payListState.selected);
  });
  const inner = host.onclick;
  host.onclick = (e) => {
    if (e.target.closest('[data-sp-ref]')) { spCloseDialog(); return spHandleRef(e); }
    if (e.target.closest('[data-pay-contract]')) return ctOpenDetail(code);
    return inner(e);
  };
}

function payExport(btn) {
  const items = payBuckets((payListState.data && payListState.data.items) || []).flatMap(g => g.items);   // same grouping as the screen
  return uiExportList({ btn, filename: 'ICO_Dot_thanh_toan', title: 'Đợt thanh toán',
    cols: [{ key: 'contract', label: 'Mã hợp đồng' }, { key: 'contractTitle', label: 'Hợp đồng' }, { key: 'name', label: 'Đợt' }, { key: 'vendor', label: 'Nhà cung cấp' },
      { key: 'due', label: 'Hạn' }, { key: 'dueLabel', label: 'Tình trạng hạn' }, { key: 'status', label: 'Trạng thái' }, { key: 'amount', label: 'Số tiền (đ)', fmt: 'int' }, { key: 'docs', label: 'Hồ sơ' }],
    rows: items.map(p => ({ contract: p.contractCode, contractTitle: p.contractTitle || '', name: payName(p), vendor: p.vendor || '', due: p.dueDate ? uiDate(p.dueDate) : '',
      dueLabel: payDue(p), status: p.statusLabel, amount: Number(p.amount) || 0, docs: `${p.docsDone}/${p.docsTotal}` })),
    notes: [['Trạng thái', payListState.status !== 'all' && (PAY_VIEWS.find(([k]) => k === payListState.status) || ['', payListState.status])[1]], ['Tìm', payListState.q.trim()]] });
}
/* Several submitted instalments paid on one day: the same "mark paid" command for each, so each still passes the document check. */
const payBatchable = () => ((payListState.raw && payListState.raw.items) || []).filter(p => p.status === 'submitted');
function payBatchDialog() {
  const list = payBatchable();
  uiPanelDialog('Ghi nhận nhiều đợt đã thanh toán', `<form id="payBatchForm" class="sp-form" novalidate><div class="src-grid">
      ${spCheckList('pays', 'Đợt đã nộp hồ sơ', list.map(p => ({ value: String(p.id), label: `${p.contractCode} · ${payName(p)}`, amount: p.amount })))}
      <label class="field"><span>Ngày thanh toán</span><input data-date name="paidAt" required value="${esc(spState.meta.today)}"></label>
      <label class="field"><span data-tip="UNC là uỷ nhiệm chi: chứng từ ngân hàng xác nhận lệnh chuyển tiền.">Số uỷ nhiệm chi (UNC)</span><input name="paymentRef" maxlength="64"></label>
    </div><p class="panel-sub">Mỗi đợt ghi đúng số tiền của đợt.</p></form>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
     <button class="btn btn-primary btn-sm" type="button" id="payBatchSave">Ghi nhận</button>`);
  const form = $('#payBatchForm');
  spCheckBind(form);
  spOnce('#payBatchSave', async () => {
    if (!uiFormValid(form)) return;
    const picked = list.filter(p => spCheckValues(form, 'pays').includes(String(p.id)));
    if (!picked.length) return spMsg('Chọn ít nhất một đợt.');
    const body = { paidAt: form.paidAt.value, paymentRef: form.paymentRef.value }, done = [], failed = [];
    // the batch writes each instalment's own amount: only "past the contract value" can apply
    const warns = await Promise.all([...new Set(picked.map(p => p.contractCode))].map(async code => payPaidWarning(
      await api.spendPayments.listPayments(code), picked.filter(p => p.contractCode === code).map(p => ({ p, amount: p.amount })))));
    const warn = warns.filter(Boolean).join(' ');
    if (warn && !await uiConfirm(`${warn} Vẫn ghi nhận?`, { okLabel: 'Vẫn ghi nhận' })) return;
    for (const p of picked) {
      try { await api.spendPayments.markPaid(p.contractCode, p.id, { body }); done.push(p); }
      catch (err) { failed.push(`${p.contractCode} ${payName(p)}: ${err.message}`); }
    }
    payListState.kept = null;
    await renderPaymentsPage();
    const bad = failed.length ? `Không ghi được: ${failed.join('; ')}` : '';
    if (!done.length) return spMsg(bad);
    spCloseDialog();      // what was written keeps its undo; the others are still in the list
    uiToast(`Đã ghi nhận ${done.length} đợt thanh toán${bad ? `. ${bad}` : ''}`, spCan('admin') ? { undo: async () => {
      for (const p of done) await api.spendPayments.undoPaid(p.contractCode, p.id);
      await renderPaymentsPage();
    } } : {});
  });
}

function payBindList() {
  const mount = $('#spendMount');
  const onSearch = spSearchHandler('#payQ', async (q) => { payListState.q = q; payListState.kept = null; await renderPaymentsPage(true, true); });
  mount.oninput = (e) => { if (spState.sub === 'payments') onSearch(e); };
  mount.onclick = async (e) => {
    if (spState.sub !== 'payments') return;
    if (e.target.closest('[data-paylist], [data-sp-filter-clear]')) {
      if (!await uiMayCloseDialog()) return;
      uiMarkClean(); payState.editing = null;
    }
    const f = e.target.closest('[data-paylist]');
    if (f) { payListState.status = f.dataset.paylist; spFilterSave('payments', payListState, PAY_DEFAULT); return renderPaymentsPage(); }
    if (e.target.closest('[data-sp-filter-clear]')) { payListState.status = PAY_DEFAULT.status; payListState.q = ''; spFilterSave('payments', payListState, PAY_DEFAULT); return renderPaymentsPage(); }
    const xb = e.target.closest('[data-pay-xlsx]');
    if (xb) return payExport(xb);
    if (e.target.closest('[data-pay-batch]')) return uiRequire('spend').then(payBatchDialog);
    const row = e.target.closest('[data-pay-pick]');
    if (row) payOpenPick(row.dataset.payPick);
  };
  mount.onkeydown = (e) => {
    if (spState.sub !== 'payments' || !e.target.closest('#payList')) return;
    uiListKeys(e, 'payPick', payListState.selected, payOpenPick);
  };
}
