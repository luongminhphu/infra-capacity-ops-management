/* =========================================================
   AI nâng cao (super app SA6): A7 nhận định sizing · A8 tóm tắt thay đổi hợp đồng ·
   A9 đọc hoá đơn (đối chiếu do hệ thống làm) · A10 Hỏi ICO · Kho báo cáo PDF.
   ========================================================= */

const AI_RISK = { high: ['crit', 'VƯỢT NGƯỠNG', 'Rủi ro cao'], medium: ['warn', 'THEO DÕI', 'Rủi ro trung bình'], low: ['na', 'Rủi ro thấp'] };   // an AI opinion never reads as AN TOÀN
const AI_CHECK = { ok: ['ok', 'AN TOÀN', 'Khớp'], bad: ['crit', 'VƯỢT NGƯỠNG', 'Lệch'], warn: ['warn', 'THEO DÕI', 'Cần xem'], na: ['na', 'Không đối chiếu'] };

/* ---------------------------------------------------------------- A7 Sizing */
async function aiSizingNarrative(btn) {
  await aiRunInto(btn, $('#sizingAiOut'), async () => {
    const payload = sizingExistingPayload();
    if (!payload.vms.length) return uiEmpty('Danh sách VM trống — nhập VM rồi bấm Tính sizing trước.');
    const s = await apiRequest('/sizing/ai-narrative', { method: 'POST', body: JSON.stringify(payload) });
    if (s.empty) return uiEmpty(s.headline);
    return `<div class="home-ai">
      <div class="home-brief-head"><span class="eyebrow">Nhận định sizing (AI)</span>${aiNote(s.cached)}</div>
      <p class="home-brief-text">${esc(s.headline)}</p>
      ${s.narrative.map(p => `<p>${esc(p)}</p>`).join('')}
      ${s.risks.length ? `<div class="sp-h">Rủi ro</div><ul class="home-list">${s.risks.map(r => `<li class="home-item"><div class="home-item-main">${uiPill(...(AI_LEVEL[r.level] || AI_LEVEL.info))} ${esc(r.text)}</div></li>`).join('')}</ul>` : ''}
      ${s.questions.length ? `<div class="sp-h">Câu hỏi cần làm rõ với khách hàng</div><ol class="home-ai-dec">${s.questions.map(q => `<li>${esc(q)}</li>`).join('')}</ol>` : ''}
      ${s.customerSummary ? `<div class="sp-h">Đoạn gửi khách hàng</div><blockquote class="ai-quote">${esc(s.customerSummary)}</blockquote>
        <button class="btn btn-ghost btn-sm" type="button" data-ai-copy="${esc(s.customerSummary)}">Chép đoạn này</button>` : ''}</div>`;
  });
}

/* ---------------------------------------------------------------- A8 Hợp đồng */
async function aiContractDiff(btn) {
  const code = btn.dataset.aiCode;
  const q = new URLSearchParams({ from: $('#ctFrom').value, to: $('#ctTo').value });
  await aiRunInto(btn, $('#ctAiDiff'), async () => {
    const s = await apiRequest(`/spend/contracts/${encodeURIComponent(code)}/diff/ai?${q}`, { method: 'POST' });
    if (s.empty) return uiEmpty(s.headline);
    const party = (typeof CT_PARTY !== 'undefined' && CT_PARTY) || {};
    return `<div class="home-ai">
      <div class="home-brief-head"><span class="eyebrow">Tóm tắt thay đổi v${esc(q.get('from'))} → v${esc(q.get('to'))} (AI)</span>${aiNote(s.cached)}</div>
      <p class="home-brief-text">${esc(s.headline)}</p>
      ${s.changes.length ? `<div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Rủi ro với bên mua</th><th>Điều khoản</th><th>Thay đổi</th><th>Bên sửa</th></tr></thead><tbody>
        ${s.changes.map(c => `<tr><td>${uiPill(...(AI_RISK[c.risk] || AI_RISK.low))}</td><td>${esc(c.topicLabel)}</td>
          <td class="wrap"><b>${esc(c.summary)}</b><span class="muted-sub bk-wrap">${esc(c.why)}</span></td><td>${esc(party[c.party] || c.party || '—')} · v${esc(c.version)}</td></tr>`).join('')}</tbody></table></div>` : ''}
      ${s.watch.length ? `<div class="sp-h">Cần đàm phán lại</div><ol class="home-ai-dec">${s.watch.map(x => `<li>${esc(x)}</li>`).join('')}</ol>` : ''}
      ${s.truncated ? '<p class="muted-sub">Chỉ 60 thay đổi đầu được gửi cho AI — xem đủ ở bảng so sánh bên dưới.</p>' : ''}</div>`;
  });
}

/* ---------------------------------------------------------------- A9 Hoá đơn */
async function aiInvoiceRead(btn) {
  await aiRunInto(btn, document.getElementById(btn.dataset.aiOut), async () => {
    const r = await apiRequest(btn.dataset.aiUrl, { method: 'POST' });
    const inv = r.invoice;
    const val = (v) => (typeof v === 'number' ? uiMoney(v, 'VND', 3) : esc(v ?? '—'));
    return `<div class="home-ai">
      <div class="home-brief-head"><span class="eyebrow">Đối chiếu hoá đơn ${esc(inv.invoiceSerial || '')} ${esc(inv.invoiceNo || '')}</span>
        <span class="muted-sub sr-inline">AI đọc hoá đơn${inv.cached ? ' · dùng lại' : ''}; hệ thống đối chiếu — tick hồ sơ sau khi kiểm tra</span></div>
      <p>${(r.ok ? uiPill('ok', 'AN TOÀN', 'Không thấy lệch') : uiPill('warn', 'THEO DÕI', 'Có điểm cần xem'))} ${esc(inv.sellerName || '')} · MST ${esc(inv.sellerTaxCode || '—')} · ngày ${esc(inv.invoiceDate || '—')}</p>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Kiểm tra</th><th>Trên hoá đơn</th><th>Hệ thống</th><th>Kết quả</th></tr></thead><tbody>
        ${r.checks.map(c => `<tr><td>${esc(c.label)}</td><td class="num">${val(c.invoice)}</td><td class="num">${val(c.expected)}</td>
          <td>${uiPill(...(AI_CHECK[c.status] || AI_CHECK.na))}<span class="muted-sub">${esc(c.note)}</span></td></tr>`).join('')}</tbody></table></div></div>`;
  });
}

/* ---------------------------------------------------------------- A10 Hỏi ICO */
const askLog = [];
function askDialog() {
  let dlg = $('#askDlg');
  if (!dlg) {
    const ui = uiDialog('askDlg', { title: 'Hỏi ICO', className: 'ask-dlg' });
    dlg = ui.el;
    ui.body.innerHTML = `
      <p class="muted-sub">Hỏi bằng tiếng Việt, vd “VM nào của cluster PRD chưa có backup 3 ngày?”, “Cluster nào sắp vượt ngưỡng RAM?”.
        ICO chỉ đọc dữ liệu bạn được xem; tên host / IP / VM được che trước khi gửi AI.</p>
      <div class="ask-log" id="askLog" aria-live="polite"></div>
      <form class="ask-form" id="askForm"><input type="text" id="askInput" maxlength="500" autocomplete="off" placeholder="Nhập câu hỏi…" aria-label="Câu hỏi">
        <button class="btn btn-primary btn-sm" type="submit" id="askSend">Hỏi</button></form>`;
    $('#askForm', dlg).onsubmit = async (e) => {
      e.preventDefault();
      const input = $('#askInput', dlg), btn = $('#askSend', dlg);
      const q = input.value.trim();
      if (q.length < 3) return;
      btn.disabled = true;
      askLog.push({ q, pending: true });
      askRender();
      try {
        const r = await apiRequest('/ai/ask', { method: 'POST', body: JSON.stringify({ question: q }) });
        Object.assign(askLog[askLog.length - 1], { pending: false, answer: r.answer, links: r.links, runId: r.runId });
        input.value = '';
      } catch (err) { Object.assign(askLog[askLog.length - 1], { pending: false, error: err.message }); }
      finally { btn.disabled = false; askRender(); input.focus(); }
    };
    dlg.addEventListener('click', (e) => {
      if (e.target.closest('.entity-link')) { dlg.close(); return; }
      const fb = e.target.closest('[data-ask-fb]');
      if (fb) askFeedback(Number(fb.dataset.askRun), fb.dataset.askFb);
    });
    refreshIcons();
  }
  askRender();
  dlg.showModal();
  $('#askInput', dlg).focus();
}

/* 👍 / 👎 on an answer (review C3): stored on the ai_runs row of this answer; clicking the chosen one again clears it. */
function askFeedbackHtml(x) {
  if (!x.runId) return '';
  const btn = (v, icon, label) => `<button class="btn btn-ghost btn-sm${x.feedback === v ? ' is-active' : ''}" type="button" data-ask-fb="${v}"
    data-ask-run="${esc(x.runId)}" aria-pressed="${x.feedback === v}" aria-label="${label}" title="${label}"><i data-lucide="${icon}"></i></button>`;
  return `<div class="ask-feedback">${btn('up', 'thumbs-up', 'Câu trả lời hữu ích')}${btn('down', 'thumbs-down', 'Câu trả lời chưa đúng')}</div>`;
}

async function askFeedback(runId, value) {
  const x = askLog.find(i => i.runId === runId);
  if (!x) return;
  const next = x.feedback === value ? null : value;
  try {
    await apiRequest(`/ai/ask/${runId}/feedback`, { method: 'POST', body: JSON.stringify({ value: next }) });
    x.feedback = next;
    askRender();
  } catch (err) { uiAlert(err.message); }
}

function askRender() {
  const log = $('#askLog');
  if (!log) return;
  log.innerHTML = askLog.slice(-10).map(x => `<div class="ask-q">${esc(x.q)}</div>
    <div class="ask-a">${x.pending ? '<span class="muted-sub">ICO đang tra cứu…</span>'
      : x.error ? `<span class="criteria-status error">${esc(x.error)}</span>`
      : `${esc(x.answer).replace(/\n/g, '<br>')}${(x.links || []).length ? `<div class="ask-links">${x.links.map(l => uiEntityLink(l.type, l.name, l.vcenterKey, false)).join(' · ')}</div>` : ''}${askFeedbackHtml(x)}`}</div>`).join('')
    || uiEmpty('Chưa có câu hỏi.');
  refreshIcons();
  log.scrollTop = log.scrollHeight;
}

/* ---------------------------------------------------------------- handlers */
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-ai-act]');
  if (b) {
    const act = b.dataset.aiAct;
    if (act === 'sizing') aiSizingNarrative(b);
    else if (act === 'contract-diff') aiContractDiff(b);
    else if (act === 'invoice') aiInvoiceRead(b);
    return;
  }
  const c = e.target.closest('[data-ai-copy]');
  if (c) {
    navigator.clipboard?.writeText(c.dataset.aiCopy).then(() => { c.textContent = 'Đã chép'; }).catch(() => {});
    return;
  }
  if (e.target.closest('#btnAsk')) askDialog();
});
