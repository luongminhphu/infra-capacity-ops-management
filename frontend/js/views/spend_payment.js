/* =========================================================
   Chi phí & Hợp đồng IT — thanh toán hợp đồng: các đợt thanh toán và checklist
   hồ sơ của từng đợt (rendered inside the contract dialog, spend_contract.js).
   Rules (required documents before submit, approver marks paid) live in the
   backend (routers/spend_payments.py).
   ========================================================= */

const PAY_STATUS = { pending: ['na', 'Chờ hồ sơ'], submitted: ['warn', 'Đã nộp hồ sơ'], paid: ['ok', 'Đã thanh toán'] };
const payState = { code: null, data: null, open: new Set(), editing: null, plans: new Map() };   // plans: payment id → payment-plan response, loaded once by payBulkHydrate

/* Started by ctOpenDetail in parallel with the contract request; payRender takes it once. */
let payPrefetched = null;
function payPrefetch(code) {
  const p = api.spendPayments.listPayments(code);
  p.catch(() => {});   // the error is reported by payRender
  payPrefetched = { code, p };
}

const payBtn = (attr, label, cls = 'btn-ghost', title = '') => ({ attr: `${attr}${title ? ` title="${esc(title)}"` : ''}`, label, cls });
/* Next step per instalment status (the viewer's role decides button vs "Chờ …"); paid = done. One table, no workflow chain in JS. */
const PAY_STEP = { pending: ['editor', 'Nộp hồ sơ', 'data-pay-submit'], submitted: ['approver', 'Ghi nhận đã thanh toán', 'data-pay-paid'] };
const payHead = (p) => { const st = PAY_STEP[p.status]; return spHead({ next: st && { label: st[1] }, role: st && st[0], doneLabel: (PAY_STATUS[p.status] || ['', p.statusLabel])[1] }); };
/* The one button of the next step: "Bước tiếp: Nộp hồ sơ" (pending) / "Bước tiếp: Ghi nhận đã thanh toán" (submitted); `bare` = the plain step name (a list of instalments). */
function payPrimary(p, cls = 'btn-secondary', bare = false) {
  const st = PAY_STEP[p.status], h = payHead(p);
  return h.primary ? payBtn(`${st[2]}="${esc(p.id)}"`, bare ? esc(st[1]) : h.primary, cls) : '';
}
/* Head line without a button (spHead). */
const payStateText = (p) => payHead(p).state || '';

/* Rare / destructive commands of an instalment (the ⋯ menu): Xoá while pending, Huỷ ghi nhận once paid. */
function payMore(p) {
  return [
    p.status === 'pending' && spCan('editor') && { attr: `data-pay-del="${esc(p.id)}"`, label: 'Xoá', danger: true },
    p.status === 'paid' && spCan('admin') && { attr: `data-pay-unpay="${esc(p.id)}"`, label: 'Huỷ ghi nhận', danger: true },
  ];
}

/* Body of one instalment (checklist, bulk-attach slot, form, actions): shared by the contract dialog (payRender) and the instalment pane.
   `pane` = the primary step button sits in the pane head (payPrimary), not here. */
function payItemHtml(p, code, pane) {
  const edit = spCan('editor') && p.status === 'pending';
  const docs = p.documents.map(x => `<li class="pay-doc">
      <div class="pay-doc-main">
        <label class="finding-filter-item"><input type="checkbox" data-pay-tick="${esc(p.id)}:${esc(x.id)}" ${x.done ? 'checked' : ''}
          ${edit ? '' : 'disabled'}><span>${esc(x.name)}${x.required ? ' ' + uiTag('Bắt buộc') : ''}</span></label>
        <span class="pay-doc-meta">${x.done ? `${esc(x.doneBy || '')} · ${esc(spTime(x.doneAt))}` : (x.file ? 'Chưa xác nhận' : 'Chưa có')}${x.file ? ` · <a href="${esc(api.spend.downloadFile.url(x.file.id))}" download>${esc(x.file.name)}</a>` : ''}</span>
      </div>
      <span class="pay-doc-acts">${x.file && /\.pdf$/i.test(x.file.name) && spCan('editor') ? `<button class="btn btn-ghost btn-sm hidden" type="button" data-ai-gate="invoice_read" data-ai-act="invoice" data-ai-args='${esc(JSON.stringify([code, p.id, x.id]))}' data-ai-out="payAi-${esc(x.id)}">AI đọc hoá đơn</button>` : ''}
      ${edit ? `<label class="btn btn-ghost btn-sm pay-file">Đính kèm<input type="file" class="hidden" accept=".pdf,.docx,.xlsx" data-pay-file="${esc(p.id)}:${esc(x.id)}"></label>` : ''}
      ${edit && !x.file ? `<button class="btn btn-ghost btn-sm" type="button" data-pay-pick="${esc(p.id)}:${esc(x.id)}">Chọn từ hồ sơ</button>` : ''}
      ${edit ? `<button class="btn btn-ghost btn-sm pay-doc-del" type="button" data-pay-deldoc="${esc(p.id)}:${esc(x.id)}" aria-label="Xoá hồ sơ ${esc(x.name)}"><i data-lucide="x"></i></button>` : ''}</span>
      <div class="ai-out pay-ai" id="payAi-${esc(x.id)}" aria-live="polite"></div>
    </li>`).join('');
  const acts = spActionsHtml({
    primary: pane || (p.status === 'pending' && p.reached === false) ? '' : payPrimary(p, 'btn-secondary', true),   // not signed yet: the contract's step leads. One "Bước tiếp:" per head (the contract's), so the list keeps bare names and no state tag
    secondary: [
      p.status === 'pending' && spCan('editor') ? payBtn(`data-pay-edit="${esc(p.id)}"`, 'Sửa', 'btn-secondary') : '',
      p.status === 'pending' && spCan('approver') ? payBtn(`data-pay-legacy="${esc(p.id)}"`, 'Đã trả trước đây', 'btn-ghost', 'Ghi nhận đợt đã trả trước khi dùng ICO, không cần nộp hồ sơ') : '',
      p.status === 'submitted' && spCan('approver') ? payBtn(`data-pay-reopen="${esc(p.id)}"`, 'Trả lại để bổ sung', 'btn-secondary', 'Đưa đợt đã nộp về trạng thái chờ để người lập bổ sung hồ sơ') : '',
    ],
    more: pane ? [] : payMore(p),
  });
  const legacy = payState.editing === `legacy:${p.id}`;
  const paidForm = payState.editing === `paid:${p.id}` || legacy ? `<div class="src-grid pay-paid-form">
      <label class="field"><span>${legacy ? 'Ngày trả' : 'Ngày thanh toán'}</span><input data-date id="payPaidAt"${legacy ? ' required' : ''} value="${legacy ? '' : esc(spState.meta.today)}"></label>
      <label class="field"><span>Số tiền đã trả (đ)</span><input type="number" data-money id="payPaidAmount" min="0" step="1" value="${esc(p.amount)}"></label>
      <label class="field"><span data-tip="UNC là uỷ nhiệm chi: chứng từ ngân hàng xác nhận lệnh chuyển tiền cho nhà cung cấp.">Số uỷ nhiệm chi (UNC)</span><input type="text" id="payRef" maxlength="64"></label>
      <div class="sim-actions sp-span2"><button class="btn btn-primary btn-sm" type="button" data-pay-paid-save="${esc(p.id)}"${legacy ? ' data-legacy="1"' : ''}>Lưu</button>
        <button class="btn btn-ghost btn-sm" type="button" data-pay-paid-cancel>Huỷ</button></div></div>` : '';
  return `
      ${paidForm}
      ${p.requiredMissing.length && p.status === 'pending' ? `<p class="muted-sub bk-wrap">${p.reached === false ? '<span data-tip="Hợp đồng chưa ký và chưa có đợt nào đã nộp hoặc đã trả, nên chưa cần đủ hồ sơ.">Chờ hợp đồng</span> · ' : ''}Còn thiếu: ${esc(p.requiredMissing.join('; '))}</p>` : ''}
      ${p.status === 'paid' && !p.submittedAt && p.requiredMissing.length ? '<p class="muted-sub bk-wrap">Bổ sung chứng từ qua Hồ sơ chứng từ.</p>' : ''}
      ${edit ? `<div class="pay-bulk" data-pay-bulk="${esc(p.id)}"></div>` : ''}
      ${edit ? '' : `<p class="muted-sub">Chỉ sửa checklist khi đợt đang chờ nộp và bạn có quyền chỉnh sửa.</p>`}
      <ul class="pay-docs">${docs || '<li class="muted-sub">Chưa có hồ sơ nào trong checklist.</li>'}</ul>
      ${spCan('editor') && p.status === 'pending' ? `<div class="sp-inline"><input type="text" data-pay-newdoc="${esc(p.id)}" maxlength="255" placeholder="Thêm hồ sơ, vd: Bảo lãnh bảo hành" aria-label="Tên hồ sơ mới">
        <label class="finding-filter-item"><input type="checkbox" data-pay-newreq="${esc(p.id)}" checked><span>Bắt buộc</span></label>
        <button class="btn btn-ghost btn-sm" type="button" data-pay-adddoc="${esc(p.id)}">Thêm</button></div>` : ''}
      ${dbLinkedBlock('payment', p.id)}
      <div class="sim-actions">${acts}</div>`;
}

async function payRender(code) {
  const mount = $('#ctPayments');
  if (!mount) return;
  if (payState.code !== code) { payState.code = code; payState.open = new Set(); payState.editing = null; }
  const pre = payPrefetched && payPrefetched.code === code ? payPrefetched.p : null;
  payPrefetched = null;
  try { payState.data = await (pre || api.spendPayments.listPayments(code)); }
  catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  const d = payState.data;
  d.items.forEach(p => payState.plans.delete(p.id));
  const diff = d.differenceFromValue;
  const rows = d.items.map(p => {
    const open = payState.open.has(p.id);
    const progress = p.docsTotal ? Math.round(p.docsDone * 100 / p.docsTotal) : 0;
    return `<div class="pay-item ${open ? 'open' : ''}">
      <div class="pay-row" data-pay-toggle="${esc(p.id)}" tabindex="0" role="button" aria-expanded="${open}">
        <div><b>Đợt ${esc(p.seq)}</b>${payRest(p) ? ` · ${esc(payRest(p))}` : ''}<span class="muted-sub">${p.condition ? esc(p.condition) : ''}${p.note ? ` · ${esc(p.note)}` : ''}</span></div>
        <div class="num">${spMoney(p.amount)}${p.percent !== null ? `<span class="muted-sub">${esc(p.percent)}\u00a0% giá trị</span>` : ''}</div>
        <div>${p.status === 'paid' ? '' : spFinTag(p.tone, p.dueLabel)}${p.dueDate ? `<span class="muted-sub">Hạn ${spDate(p.dueDate)}</span>` : ''}</div>
        <div><span class="sr-bar" aria-hidden="true"><span style="width:${progress}%"></span></span> ${esc(p.docsDone)}/${esc(p.docsTotal)} hồ sơ</div>
        <div>${spStatus(...(PAY_STATUS[p.status] || ['na', p.statusLabel]))}${p.status === 'paid' && !p.submittedAt ? ` ${uiTag('Nhập dữ liệu cũ')}` : ''}${p.status === 'paid' ? `<span class="muted-sub">${spDate(p.paidAt)} · ${spMoney(p.paidAmount)}${p.paymentRef ? ` · ${esc(p.paymentRef)}` : ''}</span>` : ''}</div>
      </div>
      <div class="pay-body">${payItemHtml(p, code)}</div></div>`;
  }).join('');
  const editP = payState.editing && payState.editing.startsWith('edit:') ? d.items.find(x => `edit:${x.id}` === payState.editing) : null;
  const form = spCan('editor') && (payState.editing === 'new' || editP) ? `<div class="pay-form">
      <div class="src-grid">
        <label class="field sp-span2"><span>Nội dung đợt *</span><input type="text" id="payTitle" data-field="title" maxlength="255" value="${esc(editP ? editP.title : '')}" placeholder="Vd: Tạm ứng 30 % khi ký hợp đồng"></label>
        <label class="field"><span>% giá trị hợp đồng</span><input type="number" id="payPct" data-field="percent" min="0" max="100" step="0.01" value="${esc(editP && editP.percent !== null ? editP.percent : '')}"><small class="muted-sub" id="payPctHint" hidden></small></label>
        <label class="field"><span>Hoặc số tiền (đ, sau VAT)</span><input type="number" data-money id="payAmount" data-field="amount" min="0" max="${CT_MAX_MONEY}" step="1" value="${esc(editP ? editP.amount : '')}" placeholder="Tự tính theo %"></label>
        <label class="field"><span>Hạn thanh toán</span><input data-date id="payDue" data-field="dueDate" value="${esc(editP && editP.dueDate ? editP.dueDate : '')}"></label>
        <label class="field"><span>Điều kiện</span><input type="text" id="payCond" maxlength="500" value="${esc(editP ? editP.condition || '' : '')}" placeholder="Vd: sau khi nghiệm thu"></label>
        <label class="field sp-span2"><span>Ghi chú</span><input type="text" id="payNote" maxlength="2000" value="${esc(editP ? editP.note || '' : '')}"></label>
      </div>
      <p class="pay-total" id="payTotal" aria-live="polite"></p>
      ${editP ? '' : '<p class="panel-sub">Checklist hồ sơ được tạo sẵn theo danh sách mặc định (Cài đặt), sửa được sau.</p>'}
      <div class="sim-actions"><button class="btn btn-primary btn-sm" type="button" id="paySave" data-edit="${esc(editP ? editP.id : '')}">${editP ? 'Lưu đợt' : 'Thêm đợt'}</button>
        <button class="btn btn-ghost btn-sm" type="button" id="payCancel">Huỷ</button></div></div>` : '';
  mount.innerHTML = `
    <div class="pay-summary">
      <span>Giá trị tham chiếu: <b>${spMoney(d.contractValue)}</b></span>
      <span>Tổng các đợt: <b>${spMoney(d.plannedTotal)}</b></span>
      <span data-tip="Tổng tiền các đợt đã ghi nhận thanh toán. “Còn lại” = giá trị hợp đồng trừ số này; hợp đồng chưa có giá trị thì “Còn theo lịch” = tổng các đợt trừ số này. Lịch thanh toán là danh sách các đợt dự kiến trả.">Đã thanh toán: <b class="tone-ok">${spMoney(d.paidTotal)}</b></span>
      <span>${!d.contractValue ? `Còn theo lịch: <b>${spMoney(d.remaining)}</b>` : d.paidTotal > d.contractValue ? `Trả vượt: <b class="tone-crit">${spMoney(d.paidTotal - d.contractValue)}</b>` : `Còn lại: <b>${spMoney(d.contractValue - d.paidTotal)}</b>`}</span>
      ${d.overdue ? `<span>${spFinTag('crit', `${d.overdue} đợt quá hạn`)}</span>` : ''}
    </div>
    ${spOverHtml(d, (h) => `<p class="bk-wrap">${h}</p>`) || (diff ? `<p class="muted-sub bk-wrap">Tổng các đợt nhỏ hơn giá trị Opex / Capex ${spMoney(Math.abs(diff))}.</p>` : '')}
    ${rows || `<p class="muted-sub">Chưa có đợt thanh toán. Hợp đồng đã ký thì lập lịch theo mẫu, rồi nộp hồ sơ từng đợt và ghi nhận thanh toán.</p>${spCan('editor') ? '<button class="btn btn-secondary btn-sm" type="button" data-ct-plan="1">Lập lịch theo mẫu</button>' : ''}`}
    ${form}
    ${spCan('editor') && !form ? '<button class="btn btn-ghost btn-sm" type="button" id="payNew"><i data-lucide="plus"></i>Thêm đợt thanh toán</button>' : ''}`;
  refreshIcons();
  if (form) payFormSync();
  payTrackDirty(mount);
  dbHydrate(mount.querySelectorAll('.pay-item.open'));
  payBulkHydrate(mount.querySelectorAll('.pay-item.open'));
  if (typeof aiGate === 'function') aiGate(mount);
  payBind(code, mount, () => payRender(code));
}

/* Contract value, amount of the instalment being typed (null = none yet) and the total of all instalments with it. */
function payFormState() {
  const d = payState.data, edit = $('#paySave').dataset.edit, others = d.items.filter(x => String(x.id) !== edit);
  const p = $('#payPct').value === '' ? null : Number($('#payPct').value);
  const amount = $('#payAmount').value === '' ? spInstalmentAmount(d.contractValue, p, others) : Number($('#payAmount').value);
  return { value: d.contractValue, amount, total: others.reduce((s, x) => s + x.amount, 0) + (Number.isInteger(amount) && amount >= 0 ? amount : 0) };
}

/* Instalment form: % and amount are one value. Typing one empties the other; the amount box then shows what the server will store
   (shared/money.share, and the instalment that completes 100 % takes the remainder, routers/spend_payments.py::_apply).
   `fromBox` = the box just typed in. Under the form: the total of all instalments against the contract value. */
function payFormSync(fromBox) {
  const pct = $('#payPct'), amt = $('#payAmount');
  if (fromBox === pct && pct.value !== '') amt.value = '';        // a changed % replaces the stored amount by the computed one
  if (fromBox === amt && amt.value !== '') pct.value = '';
  const { value, amount, total } = payFormState();
  const over = amount !== null && amount < 0;      // the other instalments already exceed the contract value
  uiMoneyAuto(amt, amt.value === '' ? amount : null);
  const hint = $('#payPctHint');
  hint.hidden = !(amt.value !== '' && value && Number.isInteger(Number(amt.value)));
  if (!hint.hidden) hint.textContent = `≈ ${uiNumber(Number(amt.value) * 100 / value, 2)}\u00a0% giá trị hợp đồng`;
  if (fromBox) uiFieldCheck(fromBox);
  const left = value ? value - total : null;
  $('#payTotal').innerHTML = `Tổng các đợt sau khi lưu: <b>${spMoney(total)}</b>${value ? ` · Giá trị HĐ: <b>${spMoney(value)}</b> · Còn lại: <b>${spMoney(left)}</b>` : ''}${over ? ` ${uiPill('bad', 'CẢNH BÁO')} các đợt khác đã vượt giá trị HĐ — nhập số tiền hoặc giảm %` : left < 0 ? ` ${spOverHtml({ scheduleOver: -left })}` : ''}`;
}

/* Typed text in the instalment forms is asked about before a row change, Huỷ or Esc. */
function payTrackDirty(root) { root.querySelectorAll('.pay-paid-form, .pay-form').forEach(uiTrackDirty); }

/* Confirmation before recording money that differs from the instalment, or that takes the contract past its value
   (never blocked: appendices / fees happen). `d` = listPayments answer, `rows` = [{p: instalment, amount}]; '' = nothing to ask. */
function payPaidWarning(d, rows) {
  const lines = rows.filter(r => r.amount !== r.p.amount).map(({ p, amount }) => `Đợt ${p.seq}: số tiền đợt ${uiMoney(p.amount)}, đang ghi ${uiMoney(amount)} (chênh ${amount > p.amount ? '+' : '−'}${uiMoney(Math.abs(amount - p.amount))}).`);
  const over = d.contractValue ? d.paidTotal + rows.reduce((s, r) => s + r.amount, 0) - d.contractValue : 0;
  if (over > 0) lines.push(`${d.contractCode}: tổng đã trả sẽ vượt giá trị ${d.valueOverridden ? 'hợp đồng' : 'tham chiếu (ngân sách)'} ${uiMoney(over)}.`);
  return lines.join(' ');
}

/* `mount` = element whose clicks are handled; `reload` redraws it after a change (the contract dialog, or the instalment pane). */
function payBind(code, mount, reload) {
  // `done` = confirmation shown after the redraw; `undo` = inverse command (only when the role allows it)
  const run = async (fn, done, undo) => { try { await fn(); uiMarkClean(); await reload(); if (done) spMsg(done, true, null, { undo }); } catch (err) { spMsg(err, false, null, { form: mount }); } };
  const cancelPaid = async () => { if (!await uiMayCloseDialog()) return; uiMarkClean(); payState.editing = null; await reload(); };
  const seq = (id) => (payState.data.items.find(x => String(x.id) === String(id)) || {}).seq;
  const ids = (v) => v.split(':');
  mount.onclick = async (e) => {
    const t = (s) => e.target.closest(s);
    let b;
    if (t('#payNew')) { payState.editing = 'new'; return reload(); }
    if (t('#payCancel')) { payState.editing = null; return reload(); }
    if ((b = t('#paySave'))) {
      if (!uiFormValid($('.pay-form')) || !uiDatesValid(mount)) return;
      const body = { title: $('#payTitle').value, percent: $('#payPct').value === '' ? null : Number($('#payPct').value),
        amount: $('#payAmount').value === '' ? null : Number($('#payAmount').value), dueDate: $('#payDue').value || null,
        condition: $('#payCond').value, note: $('#payNote').value };
      const edit = b.dataset.edit;
      const { value, total } = payFormState();
      if (value && total > value && !await uiConfirm(`Tổng các đợt sau khi lưu vượt giá trị HĐ ${spMoney(total - value)}. Vẫn lưu?`, { okLabel: 'Vẫn lưu' })) return;
      if (edit) body.rowVersion = payState.data.items.find(x => String(x.id) === edit).rowVersion;
      return run(async () => {
        await (edit ? api.spendPayments.updatePayment(code, edit, { body }) : api.spendPayments.createPayment(code, { body }));
        payState.editing = null;
      });
    }
    if ((b = t('[data-pay-edit]'))) { payState.editing = `edit:${b.dataset.payEdit}`; return reload(); }
    if ((b = t('[data-pay-del]')) && await uiConfirm('Xoá đợt thanh toán này cùng checklist hồ sơ?', { okLabel: 'Xoá đợt thanh toán' })) return run(() => api.spendPayments.deletePayment(code, b.dataset.payDel));
    if ((b = t('[data-pay-submit]'))) {
      const id = b.dataset.paySubmit, n = seq(id);
      return run(() => api.spendPayments.submitPayment(code, id), `Đã nộp hồ sơ đợt ${n}`,
        spCan('approver') && { run: async () => { await api.spendPayments.reopenPayment(code, id); await reload(); } });
    }
    if ((b = t('[data-pay-reopen]'))) { const n = seq(b.dataset.payReopen); return run(() => api.spendPayments.reopenPayment(code, b.dataset.payReopen), `Đã trả lại đợt ${n} để bổ sung`); }
    if ((b = t('[data-pay-unpay]'))) {
      const id = b.dataset.payUnpay, n = seq(id);
      if (await uiConfirm(`Huỷ ghi nhận thanh toán đợt ${n} của ${code}? Đợt trở lại chưa thanh toán.`, { okLabel: 'Huỷ ghi nhận', cancelLabel: 'Giữ lại' })) return run(() => api.spendPayments.undoPaid(code, id), `Đã huỷ ghi nhận đợt ${n}`);
      return;
    }
    if ((b = t('[data-pay-legacy]'))) { payState.editing = `legacy:${b.dataset.payLegacy}`; payState.open.add(Number(b.dataset.payLegacy)); return reload(); }
    if ((b = t('[data-pay-paid]'))) {
      payState.editing = `paid:${b.dataset.payPaid}`; payState.open.add(Number(b.dataset.payPaid));
      await reload();
      // the form sits right under the action bar: show it and put the cursor in its first box
      const form = document.querySelector('.pay-paid-form');
      if (form) { form.scrollIntoView({ block: 'nearest' }); form.querySelector('input:not([type=hidden])').focus(); }
      return;
    }
    if (t('[data-pay-paid-cancel]')) return cancelPaid();
    if ((b = t('[data-pay-paid-save]'))) {
      if (!uiFormValid(b.closest('.pay-paid-form'))) return;
      const legacy = !!b.dataset.legacy;
      const id = b.dataset.payPaidSave, n = seq(id);
      const inst = payState.data.items.find(x => String(x.id) === id);
      const warn = payPaidWarning(payState.data, [{ p: inst, amount: $('#payPaidAmount').value === '' ? inst.amount : Number($('#payPaidAmount').value) }]);
      if (warn && !await uiConfirm(`${warn} Vẫn ghi nhận?`, { okLabel: 'Vẫn ghi nhận' })) return;
      return run(async () => {
        await api.spendPayments.markPaid(code, id, { body: {
          ...(legacy ? { legacy: true } : {}), paidAt: $('#payPaidAt').value, paidAmount: $('#payPaidAmount').value === '' ? null : Number($('#payPaidAmount').value), paymentRef: $('#payRef').value } });
        payState.editing = null;
      }, `Đã ghi nhận thanh toán đợt ${n}`, spCan('admin') && { run: async () => {
        await api.spendPayments.undoPaid(code, id); await reload();      // undoing what was just recorded asks nothing again
        return `Đã huỷ ghi nhận đợt ${n}`;
      } });
    }
    if ((b = t('[data-pay-adddoc]'))) {
      const id = b.dataset.payAdddoc;
      const name = mount.querySelector(`[data-pay-newdoc="${id}"]`).value.trim();
      if (!name) return;
      return run(() => api.spendPayments.addDocument(code, id, { body: { name, required: mount.querySelector(`[data-pay-newreq="${id}"]`).checked } }), `Đã thêm hồ sơ “${name}”`);
    }
    if ((b = t('[data-pay-bulk-open]'))) { const id = Number(b.dataset.payBulkOpen); return payBulkDialog(code, id, reload, payState.plans.get(id)); }
    if ((b = t('[data-pay-pick]'))) { const [p, x] = b.dataset.payPick.split(':').map(Number); return payPick(p, x, reload); }
    if ((b = t('[data-pay-deldoc]'))) {
      const [p, x] = ids(b.dataset.payDeldoc);
      const pay = payState.data.items.find(i => String(i.id) === p), doc = pay.documents.find(d => String(d.id) === x);
      if (doc.required && !await uiConfirm(`Xoá hồ sơ bắt buộc “${doc.name}” khỏi checklist đợt ${pay.seq}?${doc.file ? ' File đính kèm bị xoá, không hoàn tác được.' : ''}`, { okLabel: 'Xoá hồ sơ' })) return;
      // an attached file is deleted with the line, so only a line without one can be put back as it was
      return run(() => api.spendPayments.deleteDocument(code, p, x), `Đã xoá hồ sơ “${doc.name}”`, !doc.file && !doc.done && { run: async () => {      // a ticked line would come back under another name and time
        const after = await api.spendPayments.addDocument(code, p, { body: { name: doc.name, required: doc.required } });
        const back = after.items.find(i => String(i.id) === p).documents.filter(d => d.name === doc.name).pop();
        if (doc.note) await api.spendPayments.tickDocument(code, p, back.id, { body: { done: false, note: doc.note } });
        await reload();
      } });
    }
    if (t('input, label, a, button')) return;
    if ((b = t('[data-pay-toggle]'))) {
      const id = Number(b.dataset.payToggle);
      if (payState.open.has(id)) payState.open.delete(id); else payState.open.add(id);
      b.closest('.pay-item').classList.toggle('open');
      b.setAttribute('aria-expanded', payState.open.has(id));
      if (payState.open.has(id)) { dbHydrate(b.closest('.pay-item')); payBulkHydrate([b.closest('.pay-item')]); }
    }
  };
  mount.oninput = (e) => { if (e.target.matches('#payPct, #payAmount')) payFormSync(e.target); };
  mount.onkeydown = (e) => {
    if (e.key === 'Escape' && !e.defaultPrevented && e.target.closest('.pay-paid-form')) { e.preventDefault(); e.stopPropagation(); return cancelPaid(); }
    const b = e.target.closest('[data-pay-toggle]');
    if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); b.click(); }
  };
  mount.onchange = (e) => {
    let b;
    if ((b = e.target.closest('[data-pay-tick]'))) {
      const [p, x] = ids(b.dataset.payTick);
      return run(() => api.spendPayments.tickDocument(code, p, x, { body: { done: b.checked } }));
    }
    if ((b = e.target.closest('[data-pay-file]')) && b.files[0]) {
      const [p, x] = ids(b.dataset.payFile);
      const fd = new FormData(); fd.append('file', b.files[0]);
      return run(() => api.spendPayments.attachDocumentFile(code, p, x, { body: fd }));
    }
  };
}

/* Pick a split document of Hồ sơ chứng từ (linked to the payment / contract / Opex / Capex) into one checklist line. */
async function payPick(paymentId, lineId, reload) {
  let d;
  try { d = await api.spendDocs.forPayment(paymentId); } catch (err) { return spMsg(err.message); }
  const line = d.lines.find(l => l.id === lineId);
  const items = [...d.items].sort((a, b) => Number(b.matchDocumentIds.includes(lineId)) - Number(a.matchDocumentIds.includes(lineId)));
  const dlg = uiDialog('payPickDlg', { title: `Chọn từ hồ sơ${line ? ` · ${line.name}` : ''}`, className: 'pay-pick-dialog' });
  dlg.body.innerHTML = items.length ? `<ul class="pay-pick-list">${items.map(i => `<li class="pay-pick-item">
      <div><b>${esc(i.title || i.categoryLabel)}</b>${i.matchDocumentIds.includes(lineId) ? ' ' + uiTag('Khớp loại') : ''}
        <span class="muted-sub">${esc(i.categoryLabel)} · ${esc(i.bundleCode)}</span></div>
      ${dbFileBtns(i.bundleCode, { id: i.itemId, pageFrom: i.pageFrom, pageTo: i.pageTo, file: { name: i.fileName || i.title || i.bundleCode } })}
      <button class="btn btn-secondary btn-sm" type="button" data-pick="${esc(i.bundleCode)}:${esc(i.itemId)}">Gắn vào dòng này</button></li>`).join('')}</ul>`
    : uiEmpty('Chưa có tài liệu nào. Gắn hồ sơ vào hợp đồng / khoản Opex ở Hồ sơ chứng từ, rồi tách file.');
  refreshIcons();
  dlg.body.onclick = async (e) => {
    const b = e.target.closest('[data-pick]');
    if (!b) return;
    const [bundle, itemId] = b.dataset.pick.split(':');
    try {
      await api.spendDocs.attachToPayment(bundle, { body: { itemId: Number(itemId), documentId: lineId } });
      dlg.close();
      await reload();
    } catch (err) { spMsg(err.message); }
  };
  dlg.open();
}

/* One button on top of an open pending checklist: "Gắn N tài liệu đã tách" when the split documents of linked bundles fit empty lines.
   One payment-plan request per opened payment (not per list); a mount already filled is not loaded twice. */
function payBulkHydrate(items) {
  [...items].forEach(async (item) => {
    const el = item.querySelector('[data-pay-bulk]:not([data-done])');
    if (!el) return;
    el.dataset.done = '1';
    try {
      const plan = await api.spendDocs.paymentPlan(el.dataset.payBulk), n = plan.pairs.length;
      payState.plans.set(Number(el.dataset.payBulk), plan);
      if (n) el.innerHTML = `<button class="btn btn-secondary btn-sm" type="button" data-pay-bulk-open="${esc(el.dataset.payBulk)}"><i data-lucide="link"></i>Gắn ${esc(n)} tài liệu đã tách</button>`;
      refreshIcons();
    } catch (err) { /* only a hint: the per-line "Chọn từ hồ sơ" still works */ }
  });
}

/* Confirm dialog shared by the checklist and Hồ sơ chứng từ: tick the pairs to copy into the checklist; never ticks "đã có".
   `plan` = the payment-plan response when the caller already has it (the checklist button), else loaded here. */
async function payBulkDialog(contractCode, paymentId, reload, plan) {
  let d = plan;
  if (!d) { try { d = await api.spendDocs.paymentPlan(paymentId); } catch (err) { return spMsg(err.message); } }
  const dlg = uiDialog('payBulkDlg', { title: `Gắn tài liệu đã tách · đợt ${d.payment.seq}`, className: 'pay-pick-dialog' });
  const names = (list) => list.map(x => esc(x.title || x.categoryLabel || x.fileName || x.bundle)).join(', ');
  const pairs = d.pairs.map((x, i) => `<li class="pay-pick-item"><label class="finding-filter-item"><input type="checkbox" data-bulk="${i}" checked>
      <span><b>${esc(x.title || x.categoryLabel)}</b> (${esc(x.categoryLabel)}) → ${esc(x.documentName)}<span class="muted-sub">${esc(x.bundle)}</span></span></label></li>`).join('');
  dlg.body.innerHTML = `${uiNote('Sau khi gắn, kiểm từng chứng từ rồi đánh dấu “đã có”; hệ thống không tự đánh dấu.')}
    <ul class="pay-pick-list">${pairs}</ul>
    ${d.unmatched.length ? `<p class="muted-sub bk-wrap">Không có dòng khớp: ${names(d.unmatched)}.</p>` : ''}
    ${(d.attached || []).length ? `<p class="muted-sub bk-wrap">Đã gắn trước đó: ${names(d.attached)}.</p>` : ''}
    <div class="sim-actions"><span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-ui-close>Huỷ</button>
      <button class="btn btn-primary btn-sm" type="button" id="payBulkOk">Gắn tài liệu đã chọn</button></div>`;
  dlg.body.querySelector('[data-ui-close]').onclick = dlg.close;
  dlg.body.onclick = async (e) => {
    if (!e.target.closest('#payBulkOk')) return;
    const chosen = [...dlg.body.querySelectorAll('[data-bulk]:checked')].map(c => d.pairs[Number(c.dataset.bulk)]);
    if (!chosen.length) return spMsg('Chọn ít nhất một tài liệu.');
    try {
      await api.spendPayments.attachItems(contractCode, paymentId, { body: { pairs: chosen.map(x => ({ bundle: x.bundle, itemId: x.itemId, documentId: x.documentId })) } });
      payState.plans.delete(paymentId);
      dlg.close();
      await reload();
    } catch (err) { spMsg(err.message); }
  };
  dlg.open();
}

/* ---------- Settings: default checklist (admin) ---------- */
async function payRenderDefaults(mount) {
  if (!mount) return;
  let items;
  try { items = await api.spendPayments.listDefaults(); } catch (err) { mount.innerHTML = ''; return; }
  const row = (x = {}) => `<div class="pp-rec-row pay-def-row">
      <input type="text" data-d="name" maxlength="255" value="${esc(x.name || '')}" placeholder="Tên hồ sơ" aria-label="Tên hồ sơ">
      <label class="finding-filter-item"><input type="checkbox" data-d="required" ${x.required !== false ? 'checked' : ''}><span>Bắt buộc</span></label>
      <label class="finding-filter-item"><input type="checkbox" data-d="active" ${x.active !== false ? 'checked' : ''}><span>Dùng</span></label>
      <button class="btn btn-ghost btn-sm" type="button" data-def-del aria-label="Bỏ dòng"><i data-lucide="x"></i></button></div>`;
  mount.innerHTML = `<h4 class="pp-rec-title">Checklist hồ sơ thanh toán mặc định</h4>
    <p class="panel-sub">Tự thêm vào mỗi đợt thanh toán mới; hồ sơ “Bắt buộc” phải tick đủ mới nộp hồ sơ được. Sửa ở đây không đổi các đợt đã tạo.</p>
    <div id="payDefRows">${items.map(row).join('')}</div>
    <div class="sim-actions"><button class="btn btn-ghost btn-sm" type="button" id="payDefAdd"><i data-lucide="plus"></i>Thêm hồ sơ</button>
      <button class="btn btn-secondary btn-sm" type="button" id="payDefSave">Lưu checklist mặc định</button></div>`;
  refreshIcons();
  mount.onclick = async (e) => {
    if (e.target.closest('#payDefAdd')) { $('#payDefRows').insertAdjacentHTML('beforeend', row()); refreshIcons(); return; }
    const del = e.target.closest('[data-def-del]');
    if (del) { del.closest('.pay-def-row').remove(); return; }
    if (e.target.closest('#payDefSave')) {
      const body = { items: $$('#payDefRows .pay-def-row').map(r => ({ name: r.querySelector('[data-d="name"]').value.trim(),
        required: r.querySelector('[data-d="required"]').checked, active: r.querySelector('[data-d="active"]').checked })).filter(x => x.name) };
      try { await api.spendPayments.replaceDefaults({ body }); spSettingsStatus('Đã lưu checklist mặc định.', true); }
      catch (err) { spSettingsStatus(err.message); }
    }
  };
}
