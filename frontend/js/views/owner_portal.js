/* =========================================================
   Cổng Owner (ICO v2 G2c): the whole UI of an owner-scope account (Entra app role ICO.Owner only).
   Separate shell — no menu, no app data: only /api/auth/me, /api/owner/* and sign-out (the server refuses the rest).
   ========================================================= */
const opState = { systems: [], vms: [], system: '' };

function showOwnerShell(user) {
  $('#loginScreen').classList.add('hidden');
  $('#appShell').classList.add('hidden');
  $('#ownerShell').classList.remove('hidden');
  $('#ownerUserLabel').textContent = user.displayName || user.username;
  document.title = 'Cổng Owner — Infra Capacity Ops Management';
  const m = /^#\/owner-review\?c=(\d+)/.exec(location.hash);       // e-mail link already rewritten for the app shell
  if (m) history.replaceState(null, '', `#/owner/review/${m[1]}`);
  ownerShellRoute();
}

/* Monthly infrastructure cost of one of the owner's systems (showback G9e; the server only returns the owner's systems). */
function opCost(id) {
  const sb = opState.showback, g = sb && sb.bySystem.find(x => x.key === id);
  if (!sb) return `—${uiInfo('Không tải được chi phí.', 'Chi phí hạ tầng')}`;
  if (!sb.priced) return `—${uiInfo('Chưa có đơn giá showback.', 'Chi phí hạ tầng')}`;
  return g ? uiMoney(g.total) : '—';
}

/* Verdict of the "Mọi hệ thống" view: what needs the owner's attention across all their systems (GET /owner/overview). */
function opVerdict(o) {
  const meta = `${fmtInt(o.systems)} hệ thống · ${fmtInt(o.on)} / ${fmtInt(o.vms)} VM đang bật`;
  if (o.level === 'ok') return uiVerdict('ok', meta, 'Không có vấn đề đang mở trên hệ thống của bạn.', [], 'Kết luận hệ thống của bạn');
  const parts = [[o.noBackup, 'VM đang bật chưa có backup'], [o.incidents, 'sự cố đang mở']].filter(([n]) => n).map(([n, t]) => `${fmtInt(n)} ${t}`);
  const points = [];
  if (o.noBackupSample.length) points.push(`Chưa có backup: ${o.noBackupSample.map(v => `${v.name} (${v.ip || 'không có IP'})`).join(', ')}${o.noBackup > o.noBackupSample.length ? ' …' : ''}.`);
  points.push('Chọn một hệ thống ở bộ lọc VM để xem tình trạng chi tiết.');
  return uiVerdict(o.level, meta, parts.length ? `${parts.join(', ')}.` : `${fmtInt(o.openEvents)} cảnh báo hạ tầng đang mở trên VM và máy chủ của bạn.`, points, 'Kết luận hệ thống của bạn', opIncidentLinks(o));
}

/* "N sự cố đang mở" → the system's incident list in its Hồ sơ (one system: straight there; several: pick one). Ids come from the
   owner's own overview, so nothing outside the owner's scope is reachable. */
function opIncidentLinks(o) {
  const rows = (o.incidentSystems || []).map(x => ({ ...x, s: opState.systems.find(y => String(y.id) === String(x.id)) })).filter(x => x.s);
  if (!rows.length) return '';
  const btn = (x, t) => `<button type="button" class="btn btn-secondary btn-sm" data-op-incidents="${esc(x.id)}">${esc(t)}</button>`;
  if (rows.length === 1) return btn(rows[0], `Xem ${fmtInt(rows[0].incidents)} sự cố của ${rows[0].s.code}`);
  return `<span class="muted-sub">Sự cố theo hệ thống:</span> ${rows.map(x => btn(x, `${x.s.code} (${fmtInt(x.incidents)})`)).join(' ')}`;
}

/* Verdict of one chosen system, from the Hồ sơ already loaded (no extra call). */
function opSystemVerdict(p, sys) {
  const c = p.counts;
  const parts = [[c.noBackup, 'VM đang bật chưa có backup'], [c.incidents, 'sự cố đang mở'], [c.findings, 'phát hiện đối soát']].filter(([n]) => n).map(([n, t]) => `${fmtInt(n)} ${t}`);
  const meta = `${sys.code} — ${sys.name} · ${fmtInt(c.on)} / ${fmtInt(c.vms)} VM đang bật`;
  const sentence = p.level === 'ok' ? 'Không có vấn đề đang mở trên hệ thống này.' : parts.length ? `${parts.join(', ')}.` : 'Có cảnh báo hạ tầng đang mở trên VM và máy chủ của hệ thống.';
  return uiVerdict(p.level, meta, sentence, [], 'Kết luận hệ thống', c.incidents ? `<button type="button" class="btn btn-secondary btn-sm" data-op-incidents="${esc(sys.id)}">Xem ${fmtInt(c.incidents)} sự cố</button>` : '');
}

function opIncidentsHtml(p) {
  if (!p.incidents.length) return '';
  return `<div class="sp-h" id="opIncidents" tabindex="-1">Sự cố đang mở (${fmtInt(p.counts.incidents)})</div><ul class="home-list">${p.incidents.map(i => `<li class="home-item"><div class="home-item-main">
      <p class="home-item-title">${uiLevelPill(i.level)} ${esc(i.title)}</p>
      <p class="home-item-detail">Mở lúc ${esc(spDateSafe(i.openedAt))} · ${i.status === 'acked' ? 'đã tiếp nhận' : 'chưa xử lý'}</p></div></li>`).join('')}</ul>`;
}

async function renderOwnerPortal() {
  const mount = $('#ownerMount');
  mount.innerHTML = uiLoading();
  try {
    const q = opState.system ? `?system=${encodeURIComponent(opState.system)}` : '';
    const [sys, vms, rv, sb, ov] = await Promise.all([apiRequest('/owner/systems'), apiRequest(`/owner/vms${q}`), apiRequest('/owner/reviews'),
      apiRequest('/owner/showback').catch(() => null), opState.system ? null : apiRequest('/owner/overview').catch(() => null)]);
    opState.systems = sys.items; opState.vms = vms.items; opState.reviews = rv.items; opState.showback = sb; opState.overview = ov;
    opState.profile = opState.system ? await apiRequest(`/owner/systems/${encodeURIComponent(opState.system)}/profile`).catch(() => null) : null;
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (!opState.systems.length) {
    mount.innerHTML = `<section class="panel">${uiEmpty('Tài khoản của bạn chưa là owner hay người thay thế của hệ thống nào. Liên hệ nhóm hạ tầng nếu đây là nhầm lẫn.')}</section>`;
    return;
  }
  const opt = (v, t) => `<option value="${esc(v)}"${String(v) === String(opState.system) ? ' selected' : ''}>${esc(t)}</option>`;
  const cards = opState.systems.map(s => `<tr><td><b>${esc(s.name)}</b><span class="muted-sub mono">${esc(s.code)}</span></td>
      <td>${esc([s.project, s.department].filter(Boolean).join(' · ') || '—')}</td><td>${uiTag(s.criticalityLabel)}</td>
      <td>${esc(s.envLabel)}</td><td class="num">${fmtInt(s.vmCount)}</td>
      <td class="num">${opCost(s.id)}</td></tr>`).join('');
  const rows = opState.vms.map(v => `<tr><td><b>${esc(v.vm)}</b><span class="muted-sub">${esc(v.vcenterKey)} · ${esc(v.cluster || '—')}</span></td>
      <td class="mono">${esc(v.ip || '—')}</td><td>${esc(v.systemCode)}</td><td>${uiPower(v.powerOn)}</td>
      <td class="num">${esc(uiNumber(v.vcpu))}</td><td class="num">${esc(uiNumber(v.ramGB))}</td></tr>`).join('');
  const reviews = (opState.reviews || []).map(r => `<li class="home-item"><div class="home-item-main">
      <a class="home-item-title" href="#/owner/review/${esc(r.id)}">Rà soát ${esc(r.periodLabel)} — ${fmtInt(r.decided)} / ${fmtInt(r.items)} VM đã xác nhận</a>
      <p class="home-item-detail">${r.status === 'open' ? `Hạn ${esc(spDateSafe(r.dueAt))}` : 'Đã đóng'}</p></div>
      ${r.status === 'open' && r.decided < r.items ? uiPill('warn', 'THEO DÕI', 'Cần xác nhận') : uiTag(r.status === 'open' ? 'Đã xác nhận đủ' : 'Đã đóng')}</li>`).join('');
  const cur = opState.systems.find(s => String(s.id) === String(opState.system));
  mount.innerHTML = `
    <div class="panel-toolbar"><label class="field"><span>Hệ thống</span><select id="opSystem">${opt('', 'Mọi hệ thống của bạn')}${opState.systems.map(s => opt(s.id, `${s.code} — ${s.name}`)).join('')}</select></label></div>
    ${opState.profile && cur ? (opState.profile.counts.vms ? opSystemVerdict(opState.profile, cur) : uiNote('Hệ thống chưa có VM nào được gán.')) : opState.overview ? opVerdict(opState.overview) : ''}
    ${reviews ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Rà soát định kỳ</div><ul class="home-list">${reviews}</ul></section>` : ''}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Hệ thống của bạn (${fmtInt(opState.systems.length)})</div>
      <p class="panel-sub">Hệ thống bạn là owner hoặc người thay thế. Nhóm hạ tầng dùng danh sách này để hỏi bạn xác nhận VM trong đợt rà soát 6 tháng.</p>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Hệ thống"><table class="data-table">
        <thead><tr><th>Hệ thống</th><th>Dự án · phòng ban</th><th>Mức quan trọng</th><th>Môi trường</th><th class="num">VM</th><th class="num">Chi phí hạ tầng / tháng</th></tr></thead>
        <tbody>${cards}</tbody></table></div></section>
    ${opState.profile ? `<section class="panel">${osProfileHtml(opState.profile)}${opIncidentsHtml(opState.profile)}</section>` : ''}
    <section class="table-card"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">VM (${fmtInt(opState.vms.length)})</div>
      </div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="VM"><table class="data-table">
        <thead><tr><th>VM</th><th>IP</th><th>Hệ thống</th><th>Bật / tắt</th><th class="num">vCPU</th><th class="num">RAM (GB)</th></tr></thead>
        <tbody>${rows || uiEmptyRow(6, 'Hệ thống chưa có VM nào được gán.')}</tbody></table></div></section>`;
  $('#opSystem').onchange = (e) => { opState.system = e.target.value; renderOwnerPortal(); };
  mount.querySelectorAll('[data-op-incidents]').forEach(b => b.onclick = () => {
    const id = b.dataset.opIncidents;
    if (String(opState.system) !== id) { opState.system = id; opState.scrollIncidents = true; renderOwnerPortal(); } else opScrollIncidents();
  });
  if (opState.scrollIncidents) { opState.scrollIncidents = false; opScrollIncidents(); }
}
function opScrollIncidents() {
  const el = $('#opIncidents');
  if (el) { el.scrollIntoView({ block: 'start' }); el.focus({ preventScroll: true }); }
}

document.addEventListener('click', async (e) => {
  if (!e.target.closest('#ownerLogout')) return;
  try { const r = await api.logout(); if (r && r.logoutUrl) { location.href = r.logoutUrl; return; } } catch (err) { /* already signed out */ }
  location.reload();
});

/* ---------------------------------------------------------------- Rà soát của owner (G3b): #/owner/review/<id>
   Shared by the owner shell and the full app (an owner may also be a full user). Mobile first: one card per VM. */
const orvState = { mount: null, cid: null, data: null, sel: new Set() };
const ORV_DECISION_HELP = { keep: '', decommission: 'Ngày thu hồi dự kiến', resize: 'vCPU / RAM đề xuất', transfer: 'Email owner mới', not_mine: '' };

function orvFields(prefix, d, it) {
  const sig = (it && it.signals) || {};
  const today = uiTodayVn();
  return `<div class="orv-extra" data-orv-extra="decommission"${d === 'decommission' ? '' : ' hidden'}>
      <label class="field"><span>Ngày thu hồi dự kiến</span><input data-date id="${prefix}Date" min="${today}" value="${esc((it && it.actionDate) || '')}"></label></div>
    <div class="orv-extra orv-two" data-orv-extra="resize"${d === 'resize' ? '' : ' hidden'}>
      <label class="field"><span>vCPU đề xuất</span><input type="number" min="1" step="1" id="${prefix}Vcpu" value="${esc((it && it.newVcpu) || '')}" placeholder="${esc(sig.vcpu || '')}"></label>
      <label class="field"><span>RAM đề xuất (GB)</span><input type="number" min="1" step="1" id="${prefix}Ram" value="${esc((it && it.newRamGB) || '')}" placeholder="${esc(sig.ramGB || '')}"></label></div>
    <div class="orv-extra" data-orv-extra="transfer"${d === 'transfer' ? '' : ' hidden'}>
      <label class="field"><span>Email owner mới</span><input type="email" id="${prefix}To" maxlength="255" value="${esc((it && it.transferTo) || '')}" autocomplete="off"></label></div>
    <label class="field"><span>Ghi chú</span><input id="${prefix}Note" maxlength="500" value="${esc((it && it.note) || '')}"></label>`;
}

function orvPayload(prefix, decision) {
  const v = (id) => { const el = document.getElementById(prefix + id); return el ? el.value.trim() : ''; };
  const num = (id) => (v(id) ? Number(v(id)) : null);
  return { decision, actionDate: v('Date') || null, newVcpu: num('Vcpu'), newRamGB: num('Ram'), transferTo: v('To'), note: v('Note') };
}

async function renderOwnerReview(mount, cid) {
  orvState.mount = mount; orvState.cid = cid; orvState.sel = new Set();
  mount.innerHTML = uiLoading();
  try { orvState.data = await apiRequest(`/owner/reviews/${encodeURIComponent(cid)}`); }
  catch (err) { mount.innerHTML = `<section class="panel">${uiError(err.message)}</section>`; return; }
  orvRender();
}

/* Read-only one-line summary of a decision: date, new size, new owner, note. */
function orvDetail(i, label) {
  const parts = [label[i.decision] || i.decision];
  if (i.decision === 'decommission' && i.actionDate) parts[0] += ` ngày ${spDateSafe(i.actionDate)}`;
  if (i.decision === 'resize') parts[0] += ` còn ${[i.newVcpu ? `${uiNumber(i.newVcpu)} vCPU` : '', i.newRamGB ? `${uiNumber(i.newRamGB)} GB RAM` : ''].filter(Boolean).join(' · ')}`;
  if (i.decision === 'transfer' && i.transferTo) parts[0] += ` cho ${i.transferTo}`;
  if (i.note) parts.push(i.note);
  return parts.join(' — ');
}

function orvRender() {
  const d = orvState.data, mount = orvState.mount, edit = d.editable;
  const opt = (v, t, cur) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`;
  const label = Object.fromEntries(d.decisions.map(x => [x.value, x.label]));
  const done = d.items.filter(i => i.decision).length;
  const cards = d.items.map(i => {
    const s = i.signals || {};
    const p = `orv${i.id}`;
    return `<article class="orv-card${i.flagged ? ' is-flagged' : ''}" data-orv-item="${esc(i.id)}">
      <div class="orv-head">${edit ? `<input type="checkbox" class="orv-pick" data-orv-sel="${esc(i.id)}"${orvState.sel.has(i.id) ? ' checked' : ''} aria-label="Chọn ${esc(i.vm)}">` : ''}
        <div class="orv-title"><b>${esc(i.vm)}</b><span class="muted-sub">IP ${esc(i.ip || '—')} · ${esc(i.systemCode || '—')} · ${esc(i.vcenterKey)}</span></div>
        ${i.decision ? uiTag(label[i.decision] || i.decision) : uiPill('warn', 'THEO DÕI', 'Chưa xác nhận')}</div>
      <p class="orv-meta">${esc(uiNumber(s.vcpu))} vCPU · ${esc(uiNumber(s.ramGB))} GB RAM · ${esc(uiNumber(s.diskProvGB))} GB disk${s.poweredOn === false ? ' · đang tắt' : ''}</p>
      ${i.flagged ? `<p class="orv-reason">${uiTag('Nên rà')} ${esc(i.reasons.join('; '))}</p>` : ''}
      ${edit ? `<div class="orv-form">
        <label class="field"><span>Quyết định</span><select id="${p}Dec" data-orv-dec="${p}">${opt('', '— Chọn —', i.decision || '')}${d.decisions.map(x => opt(x.value, x.label, i.decision || '')).join('')}</select></label>
        ${orvFields(p, i.decision || '', i)}
        <button class="btn btn-primary btn-sm" type="button" data-orv-save="${esc(i.id)}">Lưu</button></div>`
        : (i.decision ? `<p class="muted-sub">${esc(orvDetail(i, label))}</p>` : '')}
    </article>`;
  }).join('');
  mount.innerHTML = `
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Rà soát ${esc(d.periodLabel)}</div>
      <p class="panel-sub">${edit ? `Xác nhận từng VM trước <b>${esc(spDateSafe(d.dueAt))}</b>: còn dùng, thu hồi, giảm cấu hình, chuyển owner hoặc không phải của bạn.`
        : 'Kỳ rà soát đã đóng — quyết định còn thiếu do team hạ tầng xác nhận.'}</p>
      <p class="orv-progress">${uiTag(`${fmtInt(done)} / ${fmtInt(d.items.length)} VM đã xác nhận`)}</p>
      ${edit ? `<div class="orv-bulk" id="orvBulk"></div>` : ''}
      <p class="criteria-status" id="orvMsg" role="status"></p></section>
    <div class="orv-list">${cards || uiEmpty('Không có VM nào trong kỳ này.')}</div>`;
  orvBulkBar();
  orvBind();
  refreshIcons();
}

function orvBulkBar() {
  const bar = $('#orvBulk');
  if (!bar) return;
  const n = orvState.sel.size, d = orvState.data;
  const opt = (v, t) => `<option value="${esc(v)}">${esc(t)}</option>`;
  bar.innerHTML = `<label class="infra-check"><input type="checkbox" id="orvAll"${n && n === d.items.length ? ' checked' : ''}> Chọn tất cả (${fmtInt(d.items.length)})</label>
    ${n ? `<div class="orv-form"><label class="field"><span>Quyết định cho ${fmtInt(n)} VM</span><select id="orvBDec" data-orv-dec="orvB">${opt('', '— Chọn —')}${d.decisions.map(x => opt(x.value, x.label)).join('')}</select></label>
      ${orvFields('orvB', '', null)}<button class="btn btn-primary btn-sm" type="button" id="orvBSave">Áp dụng cho ${fmtInt(n)} VM</button></div>` : ''}`;
}

async function orvSave(ids, prefix) {
  const dec = $(`#${prefix}Dec`).value;
  if (!dec) { uiSetStatus('#orvMsg', 'Chọn quyết định trước.', 'error'); return; }
  if (!uiDatesValid(document.getElementById(`${prefix}Date`)?.closest('.field')?.parentElement)) return;
  try {
    await apiRequest(`/owner/reviews/${encodeURIComponent(orvState.cid)}/items`, { method: 'PUT', body: JSON.stringify({ itemIds: ids, ...orvPayload(prefix, dec) }) });
    orvState.data = await apiRequest(`/owner/reviews/${encodeURIComponent(orvState.cid)}`);
    orvState.sel = new Set();
    orvRender();
    uiSetStatus('#orvMsg', `Đã lưu ${fmtInt(ids.length)} VM.`, 'ok');
  } catch (err) { uiSetStatus('#orvMsg', err.message, 'error'); }
}

function orvBind() {
  const mount = orvState.mount;
  mount.onchange = (e) => {
    const t = e.target;
    if (t.dataset.orvDec) {                 // show the fields of the chosen decision
      const box = t.closest('.orv-form');
      box.querySelectorAll('[data-orv-extra]').forEach(x => { x.hidden = x.dataset.orvExtra !== t.value; });
      return;
    }
    if (t.dataset.orvSel) { const id = Number(t.dataset.orvSel); if (t.checked) orvState.sel.add(id); else orvState.sel.delete(id); orvBulkBar(); return; }
    if (t.id === 'orvAll') { orvState.sel = new Set(t.checked ? orvState.data.items.map(i => i.id) : []); $$('[data-orv-sel]').forEach(c => { c.checked = t.checked; }); orvBulkBar(); }
  };
  mount.onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.orvSave) orvSave([Number(b.dataset.orvSave)], `orv${b.dataset.orvSave}`);
    else if (b.id === 'orvBSave') orvSave([...orvState.sel], 'orvB');
  };
}

/* Owner shell routing: #/owner/review/<id> opens the review, anything else the portal home. */
function ownerShellRoute() {
  const m = /^#\/owner\/review\/(\d+)/.exec(location.hash);
  if (m) renderOwnerReview($('#ownerMount'), Number(m[1])); else renderOwnerPortal();
}
window.addEventListener('hashchange', () => { if ($('#ownerShell') && !$('#ownerShell').classList.contains('hidden')) ownerShellRoute(); });

/* Full app: same page as a view (#/owner-review?c=<id>); the e-mail link #/owner/review/<id> is rewritten to it. */
function renderOwnerReviewView() {
  const c = new URLSearchParams((location.hash.split('?')[1]) || '').get('c');
  const mount = $('#ownerReviewMount');
  if (!mount) return;
  if (!/^\d+$/.test(c || '')) { renderOwnerReviewList(mount); return; }
  renderOwnerReview(mount, Number(c));
}
(function rewriteReviewLink() {
  const m = /^#\/owner\/review\/(\d+)/.exec(location.hash);
  if (m) history.replaceState(null, '', `#/owner-review?c=${m[1]}`);
}());

/* #/owner-review without c=: the open review periods of the caller, or a way back to the portal. */
async function renderOwnerReviewList(mount) {
  mount.innerHTML = uiLoading();
  let items = [];
  try { items = ((await apiRequest('/owner/reviews')).items || []).filter(r => r.status === 'open'); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  mount.innerHTML = items.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Kỳ rà soát đang mở</div><ul class="home-list">${items.map(r => `<li class="home-item"><div class="home-item-main">
      <a class="home-item-title" href="#/owner-review?c=${esc(r.id)}">Rà soát ${esc(r.periodLabel)} — ${fmtInt(r.decided)} / ${fmtInt(r.items)} VM đã xác nhận</a>
      <p class="home-item-detail">Hạn ${esc(spDateSafe(r.dueAt))}</p></div></li>`).join('')}</ul></section>`
    : `<section class="panel">${uiEmpty('Hiện không có kỳ rà soát nào đang mở cho bạn.', '<a class="btn btn-secondary btn-sm" href="#/">Về trang chủ</a>')}</section>`;
}
