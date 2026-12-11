/* =========================================================
   Sự cố & thay đổi → Kiểm tra trước thay đổi (#/incidents/prechange?t=<host|cluster|datastore:vCenter:tên>&from=&to=).
   Số liệu từ prechange (prechange/service.py); trang không áp bộ lọc owner. Nháp email chỉ tải về, không gửi.
   ========================================================= */
const PC_VERDICT = { stop: 'crit', review: 'warn', ready: 'ok' };
const PC_BACKUP = { ok: 'Trong RPO', late: 'Quá RPO', none: 'Chưa có bản', ambiguous: 'Không xác định' };
const PC_VM_CAP = 300;
const pcState = { options: null, data: null, owners: null, seq: 0 };

const pcParams = () => {
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  return { t: q.get('t') || '', from: q.get('from') || '', to: q.get('to') || '' };
};
const pcLocal = (iso) => iso ? new Date(new Date(iso).getTime() - new Date().getTimezoneOffset() * 60e3).toISOString().slice(0, 16) : '';
const pcIso = (local) => local ? new Date(local).toISOString() : '';
const pcCanManage = () => uiIsAdmin() || !!(currentUser && currentUser.ownerAdmin);
const pcQuery = (extra = {}) => ({ t: pcState.data.target.id, from: pcState.data.from, to: pcState.data.to, ...extra });

async function renderPrechangeView() {
  const mount = $('#prechangeMount');
  if (!mount) return;
  const seq = ++pcState.seq;
  const p = pcParams();
  mount.innerHTML = uiLoading();
  try { if (!pcState.options) pcState.options = (await api.outage.targets()).items.filter(o => ['host', 'cluster', 'datastore'].includes(o.type)); }
  catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (seq !== pcState.seq) return;
  const options = pcState.options.map(o => `<option value="${esc(o.id)}"${o.id === p.t ? ' selected' : ''}>${esc(`${o.group.split(' · ')[0]} ${o.label} · ${o.group.split(' · ')[1] || ''}`)}</option>`).join('');
  mount.innerHTML = `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Kiểm tra trước thay đổi</div>
      <p class="panel-sub">Trước khi bảo trì host, cluster hoặc datastore: VM nào bị ảnh hưởng, ai là owner, backup còn trong RPO không, có sự cố hoặc cửa sổ bảo trì trùng không.
        Chỉ đọc dữ liệu đã đồng bộ, không tác động hạ tầng.</p></div></div>
      <div class="pc-bar form-grid-aligned">
        <label class="field"><span>Mục tiêu</span><select id="pcTarget"><option value="">Chọn mục tiêu</option>${options}</select></label>
        <label class="field"><span>Từ</span><input id="pcFrom" type="datetime-local" value="${esc(pcLocal(p.from))}"></label>
        <label class="field"><span>Đến</span><input id="pcTo" type="datetime-local" value="${esc(pcLocal(p.to))}"></label>
        <button class="btn btn-primary" type="button" data-pc-run><i data-lucide="list-checks"></i>Kiểm tra</button></div>
      <p class="panel-sub">Để trống khung giờ: 22:00 ngày mai đến 02:00 hôm sau (giờ Việt Nam).</p></section>
    <div id="pcResult">${p.t ? uiLoading('Đang kiểm tra…') : uiEmpty('Chọn một mục tiêu ở trên rồi bấm “Kiểm tra”.')}</div>`;
  refreshIcons();
  if (p.t) pcRun(seq, p);
}

async function pcRun(seq, p) {
  const box = $('#pcResult');
  let d;
  try { d = await api.prechange.check({ query: { t: p.t, from: p.from || undefined, to: p.to || undefined } }); }
  catch (err) { if (seq === pcState.seq && box) box.innerHTML = `<section class="panel">${uiError(err.message, 'data-pc-run', '', 'Không kiểm tra được')}</section>`; return; }
  if (seq !== pcState.seq || !box) return;
  pcState.data = d;
  pcState.owners = d.recipients;
  $('#pcFrom').value = pcLocal(d.from);
  $('#pcTo').value = pcLocal(d.to);
  box.innerHTML = pcResultHtml(d);
  bindSortableHeaders('pcVmTable', 'prechange', pcDrawVms);
  highlightSortHeaders('pcVmTable', 'prechange');
  refreshIcons();
}

function pcReason(r) {
  const pill = r.level === 'unknown' ? uiPill('na', 'Không kiểm được') : r.level === 'info' ? uiTag('Thông tin') : uiLevelPill(r.level);
  return `<li class="pc-reason">${pill}<span>${esc(r.text)}</span></li>`;
}

function pcCapacityHtml(c) {
  if (!c) return '';
  const cells = [{ label: 'Host còn lại', value: uiNumber(c.remainingHosts), sub: c.droppedHost ? `đã trừ host lớn nhất ${c.droppedHost}` : 'sau khi trừ mục tiêu' }];
  if (c.remainingRamGB != null) cells.push({ label: 'RAM còn lại', value: uiNumber(c.remainingRamGB, 0), unit: 'GB' });
  if (c.cpuPct != null) cells.push({ label: 'CPU / ngưỡng overcommit', value: uiNumber(c.cpuPct, 1), unit: '%' });
  if (c.ramPct != null) cells.push({ label: 'RAM / ngưỡng overcommit', value: uiNumber(c.ramPct, 1), unit: '%' });
  return uiKpiStrip(cells);
}

function pcBackupCell(d, v) {
  if (!d.backup.checked || !v.powerOn) return '—';
  const b = (d.backup.items || []).find(i => i.vm === v.vm && i.vcenterKey === v.vcenterKey);
  return b && PC_BACKUP[b.state] ? uiTag(PC_BACKUP[b.state]) : '—';
}

function pcVmsHtml(d) {
  const sys = Object.fromEntries(d.systems.map(s => [s.id, s]));
  const val = (v, k) => k === 'system' ? (sys[v.system] || {}).name || '' : k === 'power' ? (v.powerOn ? 1 : 0) : v[k] ?? '';
  const rows = applySort(d.vms, 'prechange', val);
  const shown = rows.slice(0, PC_VM_CAP);
  const th = (k, t) => `<th data-key="${k}">${t}</th>`;
  return `<div class="panel-head"><div class="panel-title" role="heading" aria-level="2">VM bị ảnh hưởng (${uiNumber(rows.length)})</div></div>
    ${d.backup.checked ? '' : uiNote(d.backup.note || 'Chưa kiểm backup.')}
    <div class="table-scroll" role="region" tabindex="0" aria-label="VM bị ảnh hưởng"><table class="data-table" id="pcVmTable"><thead><tr>
      ${th('vm', 'Tên VM')}${th('ip', 'IP')}${th('system', 'Hệ thống')}${th('host', 'Host')}${th('datastore', 'Datastore')}${th('power', 'Nguồn')}<th>Backup</th></tr></thead>
      <tbody>${shown.map(v => { const s = sys[v.system]; return `<tr><td>${uiEntityLink('vm', v.vm, v.vcenterKey)}</td><td class="mono">${esc(v.ip || '—')}</td>
        <td>${s ? uiSystemLink(s.id, s.name) : '—'}</td><td>${esc(v.host || '—')}</td><td>${esc(v.datastore || '—')}</td>
        <td>${v.powerOn ? 'Bật' : 'Tắt'}</td><td>${pcBackupCell(d, v)}</td></tr>`; }).join('') || uiEmptyRow(7, 'Không có VM nào bị ảnh hưởng.')}</tbody></table></div>
    ${rows.length > shown.length ? `<p class="muted-sub">Hiện ${uiNumber(shown.length)} / ${uiNumber(rows.length)} VM — sắp xếp để xem phần còn lại.</p>` : ''}`;
}
function pcDrawVms() { $('#pcVms').innerHTML = pcVmsHtml(pcState.data); refreshIcons(); }

function pcListHtml(title, items, row) {
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">${esc(title)}</div>
    ${items.length ? `<ul class="pc-list">${items.map(row).join('')}</ul>` : uiEmpty('Không có.')}</section>`;
}

function pcRecipientsHtml(d) {
  const owners = pcState.owners;
  const nr = d.noRecipient;
  const manage = pcCanManage();
  const rows = (owners || []).map(o => `<tr><td><b>${esc(o.name || o.email)}</b><span class="muted-sub">${esc(o.email)}</span></td>
      <td>${esc(o.cc.join(', ') || '—')}</td><td>${esc(o.systems.map(s => s.code).join(', '))}</td><td class="num">${uiNumber(o.vms.length)}</td>
      ${manage ? `<td><button class="btn btn-ghost btn-sm" type="button" data-pc-eml="${esc(o.email)}">Nháp .eml</button></td>` : ''}</tr>`).join('');
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Người nhận thông báo</div>
      <p class="panel-sub">Nháp email chỉ tải về (không gửi); sửa và gửi từ hộp thư của bạn.</p></div>
      ${manage && owners && owners.length ? '<div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-pc-eml=""><i data-lucide="mail"></i>Tải nháp email (.zip)</button></div>' : ''}</div>
    ${nr.vms || nr.systems ? uiNote(`${uiNumber(nr.vms)} VM / ${uiNumber(nr.systems)} hệ thống không có người nhận.`, 'warn') : ''}
    <div class="table-scroll" role="region" tabindex="0" aria-label="Người nhận thông báo"><table class="data-table"><thead><tr><th>Owner</th><th>Cc</th><th>Hệ thống</th><th class="num">Số VM</th>${manage ? '<th></th>' : ''}</tr></thead>
      <tbody>${rows || uiEmptyRow(manage ? 5 : 4, owners ? 'Không có owner nào để gửi.' : 'Không đọc được danh sách người nhận.')}</tbody></table></div></section>`;
}

function pcWindowHtml(d) {
  const w = d.ownWindow;
  if (w) return `<section class="panel">${uiNote(`Đã có cửa sổ bảo trì cho thay đổi này: ${w.title}, ${uiDateTime(w.startsAt, 'short')} → ${uiDateTime(w.endsAt, 'short')}.`)}</section>`;
  if (!pcCanManage() || !d.target.ciId || !featureOn('sla')) return '';
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Cửa sổ bảo trì</div>
      <p class="panel-sub">Trong khung giờ này, cảnh báo của ${uiNumber(d.muteCount.hosts)} host / ${uiNumber(d.muteCount.vms)} VM trong phạm vi được giữ im và không tính vào SLA.</p></div>
      <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-pc-window><i data-lucide="wrench"></i>Mở cửa sổ bảo trì</button></div></div></section>`;
}

function pcResultHtml(d) {
  const tone = PC_VERDICT[d.verdict.code] || 'warn';
  const t = d.target;
  const meta = `${uiPill(tone, d.verdict.text)}<span>${esc(`${{ host: 'Host', cluster: 'Cluster', datastore: 'Datastore' }[t.type]} ${t.name} · ${uiDateTime(d.from, 'short')} → ${uiDateTime(d.to, 'short')}`)}</span>`;
  const evRow = (e) => `<li class="pc-reason">${uiLevelPill(e.level)}<span>${esc(e.title)}<span class="muted-sub">${esc(uiDateTime(e.openedAt, 'short'))}</span></span></li>`;
  const winRow = (w) => `<li class="pc-reason">${uiTag('Cửa sổ khác')}<span>${esc(w.title)}<span class="muted-sub">${esc(uiDateTime(w.startsAt, 'short'))} → ${esc(uiDateTime(w.endsAt, 'short'))}</span></span></li>`;
  const attn = d.reasons.filter(r => r.level !== 'ok' && r.level !== 'info').length;
  const files = '<button class="btn btn-secondary btn-sm" type="button" data-pc-report="pdf"><i data-lucide="file-text"></i>PDF</button><button class="btn btn-secondary btn-sm" type="button" data-pc-report="xlsx"><i data-lucide="sheet"></i>Excel</button>';
  return `${uiVerdictBand(tone, meta, esc(`${uiNumber(d.vms.length)} VM bị ảnh hưởng, ${uiNumber(attn)} điểm cần chú ý`), files, 'Kết luận kiểm tra')}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Lý do</div>
      <ul class="pc-reasons">${d.reasons.map(pcReason).join('') || '<li class="muted-sub">Không có lưu ý nào.</li>'}</ul></section>
    <p class="muted-sub">Số liệu tính đến ${d.dataAt ? esc(uiDateTime(d.dataAt, 'short')) : 'chưa rõ'}. ${esc(d.ownerScopeNote)} ${esc(d.limitNote)}</p>
    ${pcCapacityHtml(d.capacity)}
    <section class="panel" id="pcVms">${pcVmsHtml(d)}</section>
    ${pcListHtml('Sự cố và sự kiện đang mở', d.events, evRow)}
    ${pcListHtml('Cửa sổ bảo trì trùng khung giờ', d.windows, winRow)}
    ${pcRecipientsHtml(d)}
    ${pcWindowHtml(d)}`;
}

/* ---- events: one delegated handler (bound once) ---- */
document.addEventListener('click', async (e) => {
  const mount = $('#prechangeMount');
  if (!mount || !mount.contains(e.target)) return;
  if (e.target.closest('[data-pc-run]')) {
    const t = $('#pcTarget').value;
    if (!t) { $('#pcResult').innerHTML = uiEmpty('Chọn một mục tiêu ở trên rồi bấm “Kiểm tra”.'); return; }
    const q = new URLSearchParams({ t });
    [['from', '#pcFrom'], ['to', '#pcTo']].forEach(([k, sel]) => { const v = pcIso($(sel).value); if (v) q.set(k, v); });
    const hash = `#/incidents/prechange?${q}`;
    if (location.hash === hash) renderPrechangeView(); else location.hash = hash;
    return;
  }
  const rep = e.target.closest('[data-pc-report]');
  if (rep && pcState.data) {
    const fmt = rep.dataset.pcReport;
    ({ pdf: api.prechange.reportPdf, xlsx: api.prechange.reportXlsx })[fmt].download({ query: pcQuery() }, `ICO_Kiem_tra_truoc_thay_doi.${fmt}`).catch(err => uiAlert(err.message));
    return;
  }
  const eml = e.target.closest('[data-pc-eml]');
  if (eml && pcState.data) {
    const owner = eml.dataset.pcEml;
    api.prechange.mailDraftsDownload.download({ query: pcQuery(owner ? { owner } : {}) }, owner ? 'thong-bao-bao-tri.eml' : 'thong-bao-bao-tri.zip').catch(err => uiAlert(err.message));
    return;
  }
  if (e.target.closest('[data-pc-window]') && pcState.data) {
    const d = pcState.data;
    const title = await uiPrompt(`Cảnh báo của ${uiNumber(d.muteCount.hosts)} host / ${uiNumber(d.muteCount.vms)} VM sẽ được giữ im trong khung giờ này. Tên cửa sổ bảo trì:`, `Bảo trì ${d.target.name}`, { title: 'Mở cửa sổ bảo trì' });
    if (!title) return;
    try {
      await api.sla.createWindow({ body: { title, scope: 'ci', scopeId: d.target.ciId, startsAt: d.from, endsAt: d.to, note: 'Tạo từ Kiểm tra trước thay đổi' } });
      renderPrechangeView();
    } catch (err) { uiAlert(err.message); }
  }
});
