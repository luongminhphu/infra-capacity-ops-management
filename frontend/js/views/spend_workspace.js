/* =========================================================
   Hồ sơ khoản chi (#/spend-item?k=opex|capex&c=<mã>) — the whole chain of one Opex item / Capex project:
   line -> proposal -> quote -> contract -> instalments -> documents. All numbers and states come from
   api.spend.getWorkspace (backend/app/spend/workspace.py); this file only renders and navigates.
   ========================================================= */

const WS_STATE = { done: 'Xong', current: 'Bước hiện tại', todo: 'Chưa tới', optional: 'Tuỳ chọn' };
const WS_EMPTY = {
  proposal: 'Chưa có tờ trình. Soạn tờ trình để trình duyệt khoản này.',
  quote: 'Chưa có gói báo giá gắn với khoản này. Gắn gói ở trang So sánh báo giá.',
  contract: 'Chưa có hợp đồng. Tạo hợp đồng khi tờ trình đã được duyệt.',
  payments: 'Chưa có đợt thanh toán. Khai lịch thanh toán trong hợp đồng.',
  docs: 'Chưa có hồ sơ chứng từ liên kết. Tải hồ sơ ở Hồ sơ chứng từ rồi gắn vào khoản này.',
};
const wsState = { data: null, bound: false };

function wsParams() {
  const q = uiHashParams(), code = q.get('c') || q.get('code') || '';      // ?code= : old budget/item links
  return { kind: q.get('k') === 'capex' || /^CPX-/.test(code) ? 'capex' : 'opex', code };
}

const WS_UNIT = { proposal: 'tờ trình', quote: 'gói', contract: 'hợp đồng', payments: 'đợt', docs: 'bộ' };
// The stepper is one-way (data after the current step shows as "todo"), so a block that already holds records says so instead of "Chưa tới"
function wsStateHtml(b, terminal) {
  const n = (b.items || []).length;
  if (b.state === 'todo' && n) return uiTag(`Đã có ${uiNumber(n)} ${WS_UNIT[b.key]}`);
  if (terminal && b.state === 'todo') return '';     // closed line: an empty block is neither "xong" nor "chưa tới"
  return b.state === 'warn' ? uiPill('warn', 'THEO DÕI') : uiTag(WS_STATE[b.state] || b.state);
}

function wsItemHtml(key, it, hasBtn) {
  if (key === 'proposal') return `<li>${spRefLink(it.code)} ${uiTag(it.statusLabel)}</li>`;
  if (key === 'quote') return `<li>${spRefLink(it.code)} ${uiTag((typeof QT_STATUS !== 'undefined' && QT_STATUS[it.status] || ['', it.status])[1])}</li>`;
  if (key === 'contract') {
    const st = typeof CT_STATUS !== 'undefined' && CT_STATUS[it.status];
    return `<li>${spRefLink(it.code)} ${esc(it.title)} ${st ? uiTag(st[1]) : ''}
      <b class="num">${spMoney(it.value)}</b>${it.valueOverridden ? '' : ' <span class="muted-sub">theo ngân sách</span>'}
      ${hasBtn ? '' : `<span class="muted-sub">Bước tiếp: ${esc(it.step.label)}</span>`}</li>`;   // the block's own button is that step
  }
  if (key === 'payments') {
    const wait = it.status === 'pending' && it.requiredMissing.length;
    return `<li>${spRefLink(it.contractCode)} ${esc(payName(it))} <b class="num">${spMoney(it.amount)}</b>
      ${spPill(it.tone, it.dueLabel)}${it.dueDate ? `<span class="muted-sub">Hạn ${spDate(it.dueDate)}</span>` : ''}
      ${wait ? `<span class="muted-sub">${it.reached === false ? 'Chờ hợp đồng · ' : ''}Còn thiếu: ${esc(it.requiredMissing.join('; '))}</span>` : ''}</li>`;
  }
  const st = typeof DB_STATUS !== 'undefined' && DB_STATUS[it.status];
  return `<li>${spRefLink(it.code)} ${esc(it.title)} ${st ? uiTag(st[1]) : ''}</li>`;
}

// An empty block is one line; the action is the block's own `next` button, else a fixed one (quote: text only, no action)
const WS_QUICK = { proposal: ['pp-new', 'Soạn tờ trình', 'editor'], contract: ['ct-new', 'Tạo hợp đồng', 'editor'], docs: ['docs', 'Tải hồ sơ chứng từ', 'editor'] };
function wsEmptyHtml(b, nx, terminal) {
  const go = WS_QUICK[b.key];
  const btn = !nx && !terminal && go && spCan(go[2]) ? `<button class="btn btn-secondary btn-sm" type="button" data-ws-quick="${esc(go[0])}">${esc(go[1])}</button>` : '';
  return `<p class="ws-empty muted-sub">${esc(WS_EMPTY[b.key])}${btn}</p>`;
}

function wsBlockHtml(b, d) {
  const w = d.workflow, nx = b.next && spCan(b.next.role) ? b.next : null;                          // `next` only on the block that owns the wizard's current step
  const btn = nx ? `<button class="btn btn-primary btn-sm" type="button" data-ws-next="${esc(b.key)}">${esc(nx.label)}</button>` : '';
  const from = b.inheritedFrom ? `<span class="muted-sub">Hợp đồng ở ${spRefLink(b.inheritedFrom)}</span>` : '';
  let body;
  if (b.key === 'line') {
    const s = b.summary;
    body = `<p class="ws-line">Ngân sách <b class="num">${spMoney(s.budget)}</b> · ${uiNumber(s.contracts)} hợp đồng · lịch thanh toán <b class="num">${spMoney(s.scheduled)}</b></p>`;
  } else if (b.items.length) body = `<ul class="sp-files ws-items">${b.items.map(it => wsItemHtml(b.key, it, !!nx)).join('')}</ul>`;
  else if (b.key === 'contract' && d.inheritedContract) body = uiEmpty(`Hợp đồng của khoản này nằm ở ${d.inheritedContract}.`, spRefLink(d.inheritedContract));
  else body = wsEmptyHtml(b, nx, w.terminal);
  return `<section class="panel ws-block" aria-labelledby="ws-h-${esc(b.key)}">
    <div class="ws-block-head"><h3 id="ws-h-${esc(b.key)}">${esc(b.label)}</h3>${wsStateHtml(b, w.terminal)}${from}<span class="src-spacer"></span>${btn}</div>
    ${b.note ? `<p class="muted-sub ws-note">${esc(b.note)}</p>` : ''}${body}</section>`;
}

function wsRunNext(d, key) {
  const nx = d.blocks.find(b => b.key === key).next;
  // renew / cpx-approve have their button on the line's own detail: open it
  if (nx.action === 'renew' || nx.action === 'cpx-approve') spOpenLink({ kind: 'code', value: d.code });
  else spRunNext(nx, d.kind, d.code, d.title);
}

async function renderWorkspacePage() {
  const mount = $('#spendMount'), { kind, code } = wsParams();
  navMarkEntry('budget');
  if (!code) { mount.innerHTML = uiEmpty('Chưa chọn khoản chi. Mở một khoản ở Opex hoặc Capex rồi bấm “Mở hồ sơ khoản chi”.'); return; }
  let d;
  try { d = await api.spend.getWorkspace(kind, code); }
  catch (err) { mount.innerHTML = `<div class="panel">${uiError(err.message)}</div>`; return; }
  wsState.data = d;
  spRecent('item', d.code, d.title);
  const w = d.workflow;
  mount.innerHTML = `
    <nav class="en-crumbs" aria-label="Đường dẫn"><a href="#/budget">Ngân sách</a><span aria-hidden="true">/</span><a href="#/budget/${kind}">${kind === 'capex' ? 'Capex' : 'Opex'}</a><span aria-hidden="true">/</span><span aria-current="page">${esc(d.code)}</span></nav>
    <section class="panel ws-head">
      <h2 class="ws-title">${esc(d.title)} <span class="muted-sub">${esc(d.code)}</span></h2>
      <p class="ws-sub">FY ${esc(d.fiscalYear)} · ${spMoney(d.budget)} · ${esc(d.vendor || 'chưa có NCC')} · ${esc(d.owner || 'chưa có owner')}</p>
      ${spFlowHtml(w)}
    </section>
    ${d.blocks.map(b => wsBlockHtml(b, d)).join('')}`;
  refreshIcons();
  if (wsState.bound) return;
  wsState.bound = true;
  mount.addEventListener('click', (e) => {
    if (!wsState.data || spState.sub !== 'item' || spHandleRef(e)) return;
    const nx = e.target.closest('[data-ws-next]');
    if (nx) return wsRunNext(wsState.data, nx.dataset.wsNext);
    const qk = e.target.closest('[data-ws-quick]');
    if (!qk) return;
    const d = wsState.data;
    if (qk.dataset.wsQuick === 'docs') goPage('spend-docs');
    else spRunNext({ action: qk.dataset.wsQuick }, d.kind, d.code, d.title);
  });
  // a dialog opened from here (new contract, proposal…) may have changed the chain: reload when it closes
  $('#spDialog').addEventListener('close', () => { if (appState.view === 'spend' && spState.sub === 'item') renderWorkspacePage(); });
}
