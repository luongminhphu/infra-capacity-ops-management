/* =========================================================
   Sự cố & thay đổi → Kiểm tra trước thay đổi (#/incidents/prechange?t=<host|cluster|datastore:vCenter:tên>&from=&to=).
   Số liệu từ prechange (prechange/service.py); trang không áp bộ lọc owner. Nháp email chỉ tải về, không gửi.
   ========================================================= */
const PC_VERDICT = { stop: 'crit', review: 'warn', ready: 'ok' };
const PC_VM_CAP = 300;
const pcState = { options: null, data: null, seq: 0 };

const pcParams = () => {
  const q = uiHashParams();
  return { t: q.get('t') || '', from: q.get('from') || '', to: q.get('to') || '' };
};
const pcQuery = (extra = {}) => ({ t: pcState.data.target.id, from: pcState.data.from, to: pcState.data.to, ...extra });

/* Type-ahead over a native <datalist>: items [{id, label}] with unique labels; input.dataset.id = the chosen id ('' = none).
   search(q) fetches items from the server as the user types. Also used by the maintenance form (sla.js). */
function ciPickWire(input, items, search) {
  const list = input.list, ids = new Map();
  let t, seq = 0;
  const fill = (xs) => { xs.forEach(x => ids.set(x.label, x.id)); list.innerHTML = xs.map(x => `<option value="${esc(x.label)}"></option>`).join(''); };
  const settle = (note) => {
    input.dataset.id = ids.get(input.value) ?? '';
    input.setCustomValidity(!input.value || input.dataset.id ? '' : note || 'Chọn một mục trong danh sách gợi ý.');
  };
  fill(items);
  settle();
  input.addEventListener('focus', () => input.select());
  input.addEventListener('input', () => {
    settle();
    const q = input.value.trim(), mine = ++seq;
    clearTimeout(t);
    if (!search || input.dataset.id || q.length < 2) return;
    t = setTimeout(async () => {
      try { const xs = await search(q); if (mine === seq) { fill(xs); settle(); } }
      catch (err) { if (mine === seq) settle(`Không tìm được trên máy chủ: ${err.message}`); }
    }, 250);
  });
}

const pcTargetLabel = (o) => `${o.label} · ${o.group}`;

function pcSetTarget(o) {
  const input = $('#pcTarget');
  input.value = pcTargetLabel(o); input.dataset.id = o.id; input.setCustomValidity('');
}

/* Typed text that is not a suggestion: a single match is taken, several are listed as buttons. */
function pcResolveTarget() {
  const input = $('#pcTarget'), q = uiFold(input.value.trim());
  if (!q || input.dataset.id) return;
  const exact = pcState.options.filter(o => uiFold(o.label) === q), hits = exact.length ? exact : pcState.options.filter(o => uiFold(pcTargetLabel(o)).includes(q));
  if (hits.length === 1) pcSetTarget(hits[0]);
  else input.setCustomValidity(hits.length ? `${uiNumber(hits.length)} mục khớp. Bấm một mục bên dưới.` : 'Không tìm thấy mục nào khớp.');
  $('#pcHits').innerHTML = hits.length > 1 ? `${hits.slice(0, 8).map(o => `<button class="btn btn-ghost btn-sm" type="button" data-pc-hit="${esc(o.id)}">${esc(pcTargetLabel(o))}</button>`).join('')}${hits.length > 8 ? `<span class="muted-sub">còn ${uiNumber(hits.length - 8)} mục: gõ thêm để thu hẹp</span>` : ''}` : '';
}

async function renderPrechangeView() {
  const mount = $('#prechangeMount');
  if (!mount) return;
  const seq = ++pcState.seq;
  const p = pcParams();
  mount.innerHTML = uiLoading();
  try { if (!pcState.options) pcState.options = (await api.outage.targets()).items.filter(o => ['host', 'cluster', 'datastore'].includes(o.type)).map(o => ({ ...o, group: o.group.replace(/ · (.+)$/, (_, vc) => ` · ${uiVcName(vc)}`) })); }
  catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (seq !== pcState.seq) return;
  const picked = pcState.options.find(o => o.id === p.t);
  const none = uiVerdict('info', 'Chưa kiểm tra', 'Chọn mục tiêu rồi bấm “Kiểm tra” để biết có nên làm thay đổi không.', [], 'Kết luận kiểm tra');
  // no window in the URL: the server's default (22:00 tomorrow, 4 hours, Vietnam time), shown so it can be changed
  const night = new Date(`${uiTodayVn(1)}T22:00:00+07:00`), [from, to] = p.from || p.to ? [p.from, p.to] : [night.toISOString(), new Date(+night + 4 * 36e5).toISOString()];
  const how = 'Trước khi bảo trì host, cluster hoặc datastore: 1) chọn mục tiêu và khung giờ rồi bấm Kiểm tra; 2) đọc Lý do, mở sự cố đang chặn nếu có; 3) báo owner bằng nháp email, rồi mở cửa sổ bảo trì. Chỉ đọc dữ liệu đã đồng bộ, không tác động hạ tầng.';
  mount.innerHTML = `<div id="pcVerdict">${p.t ? '' : none}</div><section class="panel"><h2 class="sr-only">Kiểm tra trước thay đổi</h2>
      <div class="pc-bar form-grid-aligned">
        <label class="field"><span>Mục tiêu ${uiInfo(how, 'Cách kiểm tra trước thay đổi')}</span><input id="pcTarget" list="pcTargetList" autocomplete="off" required placeholder="Gõ tên host, cluster, datastore" value="${picked ? esc(pcTargetLabel(picked)) : ''}"><datalist id="pcTargetList"></datalist></label>
        <label class="field"><span>Từ</span><input id="pcFrom" data-datetime value="${esc(uiLocalInput(from))}"></label>
        <label class="field"><span>Đến</span><input id="pcTo" data-datetime value="${esc(uiLocalInput(to))}"></label>
        <button class="btn btn-primary" type="button" data-pc-run><i data-lucide="list-checks"></i>Kiểm tra</button></div>
      <div class="pc-hits" id="pcHits" role="group" aria-label="Mục khớp"></div>
      <p class="bk-stale-note hidden" id="pcStale" role="status">${uiPill('warn', UI_LEVELS.warn[1])} Kết luận là của mục tiêu cũ, bấm Kiểm tra lại.</p></section>
    <div id="pcResult">${p.t ? uiLoading('Đang kiểm tra…') : ''}</div>`;
  ciPickWire($('#pcTarget'), pcState.options.map(o => ({ id: o.id, label: pcTargetLabel(o) })));
  $('#pcTarget').addEventListener('input', () => { $('#pcHits').innerHTML = ''; });
  mount.querySelector('.pc-bar').addEventListener('input', () => pcStale(p.t && pcState.data));
  mount.querySelector('.pc-bar').onkeydown = (e) => { if (e.key === 'Enter' && e.target.matches('input')) { e.preventDefault(); mount.querySelector('[data-pc-run]').click(); } };
  uiDateAfter($('#pcFrom'), $('#pcTo'));
  $('#pcTo').setAttribute('data-min-msg', 'Kết thúc phải sau giờ bắt đầu.');
  refreshIcons();
  if (p.t) pcRun(seq, p);
}

/* A box was changed after a check: the verdict on screen is about the old target / time until "Kiểm tra" is pressed again. */
function pcStale(shown) {
  const d = pcState.data, on = !!shown && ($('#pcTarget').dataset.id !== d.target.id || $('#pcFrom').value !== uiLocalInput(d.from) || $('#pcTo').value !== uiLocalInput(d.to));
  $('#pcStale').classList.toggle('hidden', !on);
  ['#pcVerdict', '#pcResult'].forEach(s => { const el = $(s); el.classList.toggle('is-stale', on); el.inert = on; });
}

async function pcRun(seq, p) {
  const box = $('#pcResult');
  let d;
  try { d = await api.prechange.check({ query: { t: p.t, from: p.from || undefined, to: p.to || undefined } }); }
  // a refused request (400) fails the same way again: no "Thử lại"
  catch (err) { if (seq === pcState.seq && box) box.innerHTML = `<section class="panel">${uiError(err.message, err.status === 400 ? '' : 'data-pc-run', '', 'Không kiểm tra được')}</section>`; return; }
  if (seq !== pcState.seq || !box) return;
  pcState.data = d;
  $('#pcFrom').value = uiLocalInput(d.from);
  $('#pcTo').value = uiLocalInput(d.to);
  $('#pcVerdict').innerHTML = pcVerdictHtml(d);
  pcStale(d);
  box.innerHTML = pcResultHtml(d);
  bindSortableHeaders('pcVmTable', 'prechange', pcDrawVms);
  highlightSortHeaders('pcVmTable', 'prechange');
  uiPhoneRows($('#pcVmTable'), 10);
  refreshIcons();
}

function pcCapacityHtml(c) {
  if (!c) return '';
  const cells = [{ label: 'Host còn lại', value: uiNumber(c.remainingHosts), sub: c.droppedHost ? `đã trừ host lớn nhất ${c.droppedHost}` : 'sau khi trừ mục tiêu' }];
  if (c.remainingRamGB != null) cells.push({ label: 'RAM còn lại', value: uiNumber(c.remainingRamGB, 0), unit: 'GB' });
  if (c.cpuPct != null) cells.push({ label: 'CPU / ngưỡng overcommit', value: uiNumber(c.cpuPct, 1), unit: '%' });
  if (c.ramPct != null) cells.push({ label: 'RAM / ngưỡng overcommit', value: uiNumber(c.ramPct, 1), unit: '%' });
  return uiKpiStrip(cells);
}

function pcVmsHtml(d) {
  const sys = Object.fromEntries(d.systems.map(s => [s.id, s]));
  const val = (v, k) => k === 'system' ? (sys[v.system] || {}).name || '' : k === 'power' ? (v.powerOn ? 1 : 0) : v[k] ?? '';
  // unsorted = VMs without a good backup first
  const risk = (v) => (!v.backup || v.backup.state === 'ok' ? 2 : v.backup.state === 'ambiguous' ? 1 : 0);
  const rows = applySort([...d.vms].sort((a, b) => risk(a) - risk(b)), 'prechange', val);
  const shown = rows.slice(0, PC_VM_CAP);
  const th = (k, t) => `<th data-key="${k}">${t}</th>`;
  return `<div class="panel-head"><div class="panel-title" role="heading" aria-level="2">VM bị ảnh hưởng (${uiNumber(rows.length)})</div></div>
    ${d.backup.checked ? '' : uiNote(d.backup.note || 'Chưa kiểm backup.')}
    <div class="table-scroll" role="region" tabindex="0" aria-label="VM bị ảnh hưởng"><table class="data-table table-stack" id="pcVmTable"><thead><tr>
      ${th('vm', 'Tên VM')}${th('ip', 'IP')}${th('system', 'Hệ thống')}${th('host', 'Host')}${th('datastore', 'Datastore')}${th('power', 'Nguồn')}<th>Backup</th></tr></thead>
      <tbody>${shown.map(v => { const s = sys[v.system]; return `<tr><td>${uiEntityLink('vm', v.vm, v.vcenterKey)}</td><td class="mono" data-label="IP">${esc(v.ip || '—')}</td>
        <td data-label="Hệ thống">${s ? uiSystemLink(s.id, s.name) : '—'}</td><td data-label="Host">${esc(v.host || '—')}</td><td data-label="Datastore">${esc(v.datastore || '—')}</td>
        <td data-label="Nguồn">${v.powerOn ? 'Bật' : 'Tắt'}</td><td data-label="Backup">${!v.backup ? '—' : v.backup.state === 'ok' ? uiTag(v.backup.label)
          : `${uiLevelPill(v.backup.state !== 'ambiguous' && (!s || s.criticality <= 2) ? 'bad' : 'warn')} ${uiTag(v.backup.label)}`}</td></tr>`; }).join('') || uiEmptyRow(7, 'Không có VM nào bị ảnh hưởng.')}</tbody></table></div>
    ${rows.length > shown.length ? `<p class="muted-sub">Hiện ${uiNumber(shown.length)} / ${uiNumber(rows.length)} VM — sắp xếp để xem phần còn lại.</p>` : ''}`;
}
function pcDrawVms() { $('#pcVms').innerHTML = pcVmsHtml(pcState.data); refreshIcons(); uiPhoneRows($('#pcVmTable'), 10); }

function pcListHtml(title, items, row, first = 5) {
  if (!items.length) return '';
  const list = (xs) => `<ul class="pc-list">${xs.map(row).join('')}</ul>`, rest = items.slice(first);
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">${esc(title)} (${uiNumber(items.length)})</div>
    ${list(items.slice(0, first))}${rest.length ? `<details class="rpt-opts"><summary>Thêm ${uiNumber(rest.length)} mục</summary>${list(rest)}</details>` : ''}</section>`;
}

function pcRecipientsHtml(d) {
  const owners = d.recipients;
  const nr = d.noRecipient;
  const manage = uiCanManageOwners();
  const rows = owners.map(o => `<tr><td><b>${esc(o.name || o.email)}</b><span class="muted-sub">${esc(o.email)}</span></td>
      <td>${esc(o.cc.join(', ') || '—')}</td><td>${esc(o.systems.map(s => s.code).join(', '))}</td><td class="num">${uiNumber(o.vms.length)}</td>
      ${manage ? `<td><button class="btn btn-ghost btn-sm" type="button" data-pc-eml="${esc(o.email)}">Nháp .eml</button></td>` : ''}</tr>`).join('');
  const missing = nr.vms || nr.systems ? uiNote(`Thiếu người nhận: ${[nr.vms && `${uiNumber(nr.vms)} VM chưa gắn hệ thống nên không có owner`, nr.systems && `${uiNumber(nr.systems)} hệ thống chưa có email owner`].filter(Boolean).join('; ')}.`, 'warn') : '';
  if (!owners.length) return missing ? `<section class="panel"><h2 class="panel-title">Người nhận thông báo</h2>${missing}</section>` : '';
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Người nhận thông báo</div>
      <p class="panel-sub">Nháp email chỉ tải về (không gửi); sửa và gửi từ hộp thư của bạn.</p></div>
      </div>
    ${missing}
    <div class="table-scroll" role="region" tabindex="0" aria-label="Người nhận thông báo"><table class="data-table" data-ui-sort><thead><tr><th>Owner</th><th>Cc</th><th>Hệ thống</th><th class="num">Số VM</th>${manage ? '<th data-nosort></th>' : ''}</tr></thead>
      <tbody>${rows}</tbody></table></div></section>`;
}

/* The next step sits with the verdict: tell the owners, mute the alerts. */
const pcIncLink = (id, title) => (id ? `<a class="inline-link" href="#/incidents?id=${encodeURIComponent(id)}">${esc(title)}</a>` : esc(title));
function pcStepsHtml(d) {
  const mail = uiCanManageOwners() && d.recipients.length ? '<button class="btn btn-secondary btn-sm" type="button" data-pc-eml=""><i data-lucide="mail"></i>Tải nháp email owner (.zip)</button>' : '';
  const win = !d.ownWindow && uiCanManageOwners() && d.target.ciId && featureOn('sla') ? `<button class="btn btn-${d.verdict.code === 'stop' ? 'secondary' : 'primary'} btn-sm" type="button" data-pc-window><i data-lucide="wrench"></i>Mở cửa sổ bảo trì</button>` : '';
  // a blocked change leads to what blocks it, not to opening the window
  const block = d.verdict.code !== 'stop' ? null : d.reasons.find(r => r.level === 'crit' && r.incidentId);
  const lead = d.verdict.code !== 'stop' ? '' : block ? `<a class="btn btn-primary btn-sm" href="#/incidents?id=${encodeURIComponent(block.incidentId)}">Xem sự cố chặn #${esc(block.incidentId)}</a>`
    : '<button class="btn btn-primary btn-sm" type="button" data-pc-retarget>Đổi mục tiêu hoặc khung giờ</button>';
  return `${lead}${win}${mail}${uiMoreMenu([{ attr: 'data-pc-report="pdf"', label: 'PDF' }, { attr: 'data-pc-report="xlsx"', label: 'Excel' }], 'Xuất kết quả kiểm tra', { text: 'Xuất báo cáo', icon: 'file-text' })}`;
}

/* One sentence: the decision, then what decides it. */
function pcHeadline(decision, r) {
  if (!r) return `${decision}: không thấy trở ngại trong dữ liệu đã đồng bộ.`;
  if (r.title && (r.level === 'crit' || r.kind === 'target')) return `${decision}: ${r.kind === 'target' ? 'mục tiêu' : 'đối tượng bị ảnh hưởng'} đang có sự cố “${r.title}”.`;
  return `${decision}: ${r.text.replace(/ %/g, '\u00a0%')}`;
}

/* A reason that stands for one incident shows the incident's own level (never a second level for it), links it and says what it
   does to the decision. */
function pcReasonItem(r) {
  if (!r.own) return uiReasonItem(r);
  const text = pcIncLink(r.incidentId, r.title);
  return `<li class="pc-reason">${uiLevelPill(r.own)}<span>${text}<span class="muted-sub">${esc(r.level === 'crit' ? 'Chặn thay đổi' : r.kind === 'target' ? 'Trên chính mục tiêu, không chặn' : 'Trên host nhận VM, không chặn')}</span></span></li>`;
}

function pcVerdictHtml(d) {
  const tone = PC_VERDICT[d.verdict.code] || 'warn';
  const t = d.target;
  const meta = `${uiPill(tone, d.verdict.text)}<span>${esc(`${t.typeText} ${t.name} · ${uiDateTime(d.from, 'short')} → ${uiDateTime(d.to, 'short')}`)}</span>`;
  const attn = d.reasons.filter(r => r.level !== 'ok' && r.level !== 'info');      // the server sorts worst first
  const w = d.ownWindow;
  const decision = { stop: 'Không nên làm', review: 'Cần xem lại', ready: 'Có thể làm' }[d.verdict.code] || d.verdict.text;
  return uiVerdictBand(tone, meta, esc(pcHeadline(decision, attn[0])),
    uiVerdictPoints([`${uiNumber(d.vms.length)} VM bị ảnh hưởng, ${uiNumber(attn.length)} điểm cần chú ý`, w && `Đã có cửa sổ bảo trì: ${w.title}, ${uiDateTime(w.startsAt, 'short')} → ${uiDateTime(w.endsAt, 'short')}`].filter(Boolean))
    + `<div class="verdict-decision">${pcStepsHtml(d)}</div>`, 'Kết luận kiểm tra');
}

function pcResultHtml(d) {
  const evRow = (e) => `<li class="pc-reason">${uiLevelPill(e.level)}<span>${pcIncLink(e.incidentId || e.id, e.title)}<span class="muted-sub">${esc(uiDateTime(e.openedAt, 'short'))}</span></span></li>`;
  const winRow = (w) => `<li class="pc-reason">${uiTag('Cửa sổ khác')}<span>${esc(w.title)}<span class="muted-sub">${esc(uiDateTime(w.startsAt, 'short'))} → ${esc(uiDateTime(w.endsAt, 'short'))}</span></span></li>`;
  const calm = (r) => r.level === 'ok' || r.level === 'info', attn = d.reasons.filter(r => !calm(r)), rest = d.reasons.filter(calm);
  const reasons = (xs) => `<ul class="pc-reasons">${xs.map(pcReasonItem).join('')}</ul>`;
  const checked = [!d.events.length && 'không có sự cố hoặc sự kiện đang mở', !d.windows.length && 'không có cửa sổ bảo trì trùng giờ', !d.recipients.length && !d.noRecipient.vms && !d.noRecipient.systems && 'không có owner cần báo'].filter(Boolean);
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Lý do</div>
      ${attn.length ? reasons(attn) : '<p class="muted-sub">Không có lưu ý nào.</p>'}${rest.length ? `<details class="rpt-opts"><summary>Đã kiểm, không đáng ngại (${uiNumber(rest.length)})</summary>${reasons(rest)}</details>` : ''}</section>
    <p class="muted-sub">Số liệu tính đến ${d.dataAt ? esc(uiDateTime(d.dataAt, 'short')) : 'chưa rõ'}. ${esc(d.ownerScopeNote)} ${esc(d.limitNote)}</p>
    ${pcCapacityHtml(d.capacity)}
    <section class="panel" id="pcVms">${pcVmsHtml(d)}</section>
    ${d.events.length ? `<details class="panel"><summary class="panel-title">Toàn bộ sự cố và sự kiện đang mở (${uiNumber(d.events.length)})</summary>
      <ul class="pc-list">${[...d.events].sort((a, b) => uiLevelCmp(a.level, b.level)).map(evRow).join('')}</ul></details>` : ''}
    ${pcListHtml('Cửa sổ bảo trì trùng khung giờ', d.windows, winRow)}
    ${pcRecipientsHtml(d)}
    ${checked.length ? `<p class="muted-sub">Đã kiểm: ${checked.join('; ')}.</p>` : ''}`;
}

/* ---- events: one delegated handler (bound once) ---- */
document.addEventListener('click', async (e) => {
  const mount = $('#prechangeMount');
  if (!mount || !mount.contains(e.target)) return;
  const hit = e.target.closest('[data-pc-hit]');
  if (hit) {
    pcSetTarget(pcState.options.find(o => o.id === hit.dataset.pcHit));
    $('#pcHits').innerHTML = '';
    mount.querySelector('[data-pc-run]').click();
    return;
  }
  if (e.target.closest('[data-pc-run]')) {
    const bar = mount.querySelector('.pc-bar');
    pcResolveTarget();
    const to = $('#pcTo'), same = to.value && to.value === $('#pcFrom').value;
    if (same) $('#pcTo-txt').setCustomValidity(to.getAttribute('data-min-msg'));
    if (!uiFormValid(bar)) return;
    const t = $('#pcTarget').dataset.id;
    const q = new URLSearchParams({ t });
    [['from', '#pcFrom'], ['to', '#pcTo']].forEach(([k, sel]) => { const v = uiIsoFromLocal($(sel).value); if (v) q.set(k, v); });
    const hash = `#/incidents/prechange?${q}`;
    if (location.hash === hash) renderPrechangeView(); else location.hash = hash;
    return;
  }
  if (e.target.closest('[data-pc-retarget]')) { $('#pcTarget').focus(); return; }
  const rep = e.target.closest('[data-pc-report]');
  if (rep && pcState.data) {
    const fmt = rep.dataset.pcReport;
    ({ pdf: api.prechange.reportPdf, xlsx: api.prechange.reportXlsx })[fmt].download({ query: pcQuery() }, `ICO_Kiem_tra_truoc_thay_doi.${fmt}`).catch(err => uiFail('Chưa tải được báo cáo kiểm tra', err, () => rep.click()));
    return;
  }
  const eml = e.target.closest('[data-pc-eml]');
  if (eml && pcState.data) {
    const owner = eml.dataset.pcEml;
    api.prechange.mailDraftsDownload.download({ query: pcQuery(owner ? { owner } : {}) }, owner ? 'thong-bao-bao-tri.eml' : 'thong-bao-bao-tri.zip').catch(err => uiFail('Chưa tải được nháp email', err, () => eml.click()));
    return;
  }
  if (e.target.closest('[data-pc-window]') && pcState.data) {
    const d = pcState.data;
    try { await uiRequire('sla'); } catch (err) { uiFail('Chưa mở được cửa sổ bảo trì', err); return; }      // mwSlaMonths lives in the lazily loaded sla.js
    const months = mwSlaMonths([[d.from, d.to]]);
    const title = await uiPrompt(`${d.verdict.code === 'stop' ? 'Kết luận kiểm tra là Không nên làm. ' : ''}Cảnh báo của ${uiNumber(d.muteCount.hosts)} host / ${uiNumber(d.muteCount.vms)} VM sẽ được giữ im trong khung giờ này. ${months.length ? ` Khung giờ đã bắt đầu: SLA tháng ${months.join(', ')} sẽ tính lại.` : ''} Tên cửa sổ bảo trì:`, `Bảo trì ${d.target.name}`, { title: 'Mở cửa sổ bảo trì' });
    if (!title) return;
    try {
      const made = await api.sla.createWindow({ body: { title, scope: 'ci', scopeId: d.target.ciId, startsAt: d.from, endsAt: d.to, note: 'Tạo từ Kiểm tra trước thay đổi' } });
      uiToast(`Đã mở cửa sổ bảo trì ${title}.`, { undo: async () => { await api.sla.deleteWindow(made.id); renderPrechangeView(); } });
      renderPrechangeView();
    } catch (err) { uiFail('Chưa mở được cửa sổ bảo trì', err); }
  }
});
