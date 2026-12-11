/* =========================================================
   Cấu hình & bản vá → Kế hoạch nâng cấp (#/security/rollout, chi tiết ?id=N).
   Số liệu từ rollout (rollout/service.py); trang không áp bộ lọc owner. ICO chỉ lập lịch và theo dõi, không thực thi nâng cấp.
   ========================================================= */
const RO_SCOPES = { esxi: 'ESXi', firmware: 'Firmware Dell', both: 'ESXi và firmware' };
const RO_STATUS = { draft: 'Nháp', active: 'Đang thực hiện', closed: 'Đã đóng' };
const RO_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];   // 0 = Monday, like the API
const RO_MARKS = { planned: 'Đang chờ', skipped: 'Bỏ qua', failed: 'Lỗi' };
const roState = { seq: 0, preview: null, parallel: {}, lines: null };

const roDay = (iso) => String(iso || '').split('-').reverse().join('/');
const roSpan = (a, b) => `${uiDateTime(a, 'short')} → ${uiDateTime(b, 'short')}`;
// Consecutive time slots with the same capacity verdict collapse into one line.
function roCapacity(cells) {
  const runs = [];
  for (const c of cells) {
    const html = c.reasons.length ? `<ul class="pc-reasons">${c.reasons.map(roReason).join('')}</ul>` : `${uiLevelPill('ok')}<span>Đủ sức chứa</span>`;
    const last = runs[runs.length - 1];
    if (last && last.html === html) last.to = c.startsAt; else runs.push({ from: c.startsAt, to: c.startsAt, html });
  }
  return runs.map(r => `<li class="pc-reason"><span>${esc(uiDateTime(r.from, 'short'))}${r.to !== r.from ? ` – ${esc(uiDateTime(r.to, 'short'))}` : ''}</span>${r.html}</li>`).join('');
}
const roReason = (r) => `<li class="pc-reason">${r.level === 'info' ? uiTag('Thông tin') : uiLevelPill(r.level)}<span>${esc(r.text)}</span></li>`;

/* Derived item state → [pill, label]. Pending / skipped are plain facts (tag); the rest carry a level. */
function roStatePill(state) {
  const lv = { done: 'ok', unconfirmed: 'warn', failed: 'bad' }[state];
  const word = { done: 'Đã xong', unconfirmed: 'Chưa xác nhận', failed: 'Lỗi', pending: 'Đang chờ', skipped: 'Bỏ qua' }[state] || state;
  return lv ? `${uiLevelPill(lv)} ${uiTag(word)}` : uiTag(word);
}

function roBar(p) {
  const pct = p.total ? Math.round(100 * p.done / p.total) : 0;
  return `<div class="ro-prog"><div class="ro-bar" role="img" aria-label="Đã xong ${p.done} / ${p.total} host"><span style="width:${pct}%"></span></div>
    <span>${uiNumber(p.done)} / ${uiNumber(p.total)}</span></div>`;
}

async function renderRolloutView() {
  const mount = $('#rolloutMount');
  if (!mount) return;
  const seq = ++roState.seq;
  const id = Number(uiHashParams().get('id')) || 0;
  mount.innerHTML = uiLoading();
  try {
    const html = id ? roDetailHtml(await api.rollout.planDetail(id)) : await roListHtml();
    if (seq !== roState.seq) return;
    mount.innerHTML = html;
  } catch (err) { if (seq === roState.seq) mount.innerHTML = uiError(err.message, 'data-ro-reload'); return; }
  uiDateUpgrade(mount);
  refreshIcons();
}

/* ---------------- list + form ---------------- */
async function roListHtml() {
  const d = await api.rollout.listPlans();
  const rows = d.items.map(p => {
    const t = p.progress;
    return `<tr><td><a href="#/security/rollout?id=${p.id}"><strong>${esc(p.title)}</strong></a></td><td>${esc(RO_SCOPES[p.scope] || p.scope)}</td>
      <td>${uiTag(RO_STATUS[p.status] || p.status)}</td><td class="num">${uiNumber(t.total)}</td><td>${roBar(t)}</td>
      <td>${p.firstAt ? esc(roSpan(p.firstAt, p.lastAt)) : UI_DASH}</td><td>${esc(p.createdBy || '—')}</td></tr>`;
  }).join('');
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Kế hoạch nâng cấp theo đợt</div>
      <p class="panel-sub">Xếp host cần vá ESXi hoặc nâng firmware thành các đợt theo cluster, vẫn giữ đủ sức chứa. ICO không thực thi nâng cấp — chỉ lập lịch và theo dõi.
        Tiến độ tự cập nhật theo lần đồng bộ; số liệu không áp bộ lọc owner.</p></div>
      ${uiIsAdmin() ? '<div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="button" data-ro-new><i data-lucide="plus"></i>Lập kế hoạch</button></div>' : ''}</div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Danh sách kế hoạch nâng cấp"><table class="data-table"><thead><tr>
        <th>Kế hoạch</th><th>Phạm vi</th><th>Trạng thái</th><th class="num">Số host</th><th>Đã xong</th><th>Thời gian</th><th>Người tạo</th></tr></thead>
        <tbody>${rows || uiEmptyRow(7, uiIsAdmin() ? 'Chưa có kế hoạch. Bấm “Lập kế hoạch” để xem trước các đợt.' : 'Chưa có kế hoạch nào.')}</tbody></table></div></section>
    <div id="roForm"></div>`;
}

async function roFormHtml() {
  if (!roState.lines) {
    try { roState.lines = (await api.lifecycle.report()).eogsTable.filter(e => e.product === 'esxi').map(e => e.version); }
    catch { roState.lines = []; }
  }
  const days = RO_DAYS.map((t, i) => `<label class="ms-opt"><input type="checkbox" name="roDay" value="${i}"${i >= 5 ? ' checked' : ''}> ${t}</label>`).join('');
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Lập kế hoạch</div>
    <p class="panel-sub">Chọn phạm vi và lịch đêm bảo trì (giờ Việt Nam), rồi xem trước các đợt trước khi lưu.</p>
    <div class="form-grid-aligned ro-form">
      <label class="field"><span>Tiêu đề</span><input id="roTitle" maxlength="255" placeholder="VD Vá ESXi quý 1"></label>
      <label class="field"><span>Phạm vi</span><select id="roScope">${Object.entries(RO_SCOPES).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
      <label class="field" id="roLineBox"><span>Dòng ESXi đích</span><select id="roLine"><option value="">Mặc định (dòng mới nhất)</option>${roState.lines.map(l => `<option>${esc(l)}</option>`).join('')}</select></label>
      <label class="field"><span>Ngày bắt đầu</span><input id="roStart" data-date value="${esc(uiTodayVn(1))}" min="${esc(uiTodayVn())}" required></label>
      <label class="field"><span>Giờ bắt đầu</span><input id="roFrom" value="22:00" maxlength="5" inputmode="numeric" placeholder="HH:MM"></label>
      <label class="field"><span>Giờ kết thúc</span><input id="roTo" value="04:00" maxlength="5" inputmode="numeric" placeholder="HH:MM"></label>
      <label class="field"><span>Phút mỗi host</span><input id="roMin" type="number" min="1" value="90"></label>
      <label class="field"><span>Tối đa host mỗi đêm</span><input id="roMax" type="number" min="1" value="4"></label></div>
    <div class="field" role="group" aria-labelledby="roDayLbl"><span id="roDayLbl">Các thứ trong tuần (ngày bắt đầu đêm)</span><div class="ag-checks">${days}</div></div>
    <label class="ms-opt ro-pilot"><input type="checkbox" id="roPilot" checked> Thí điểm: đêm đầu chỉ 1 host ít ảnh hưởng nhất</label>
    <div class="ro-actions"><button class="btn btn-secondary" type="button" data-ro-preview><i data-lucide="eye"></i>Xem trước</button>
      <button class="btn btn-primary" type="button" data-ro-save disabled><i data-lucide="save"></i>Lưu kế hoạch</button>
      <button class="btn btn-ghost" type="button" data-ro-cancel>Đóng</button></div>
    <div id="roMsg"></div><div id="roPreview"></div></section>`;
}

function roReadForm() {
  const scope = $('#roScope').value;
  return { title: $('#roTitle').value.trim(), scope, params: {
    startDate: $('#roStart').value, weekdays: [...document.querySelectorAll('input[name=roDay]:checked')].map(e => Number(e.value)),
    startTime: $('#roFrom').value.trim(), endTime: $('#roTo').value.trim(), minutesPerHost: Number($('#roMin').value), maxPerNight: Number($('#roMax').value),
    pilot: $('#roPilot').checked, esxiTargetLine: scope === 'firmware' ? undefined : $('#roLine').value || undefined, parallel: roState.parallel } };
}

function roPreviewHtml(d) {
  if (!d.totals.hosts) return uiNote('Không có host nào cần nâng cấp theo phạm vi này.');
  const groups = d.groups.map(g => `<tr><td>${esc(g.label)}<span class="muted-sub"> · ${esc(g.vcenter)}</span></td><td class="num">${uiNumber(g.hosts.length)}</td><td class="num">${uiNumber(g.safeParallel)}</td>
      <td><select data-ro-par="${esc(g.key)}" aria-label="Số host song song của ${esc(g.label)}">${Array.from({ length: g.safeParallel }, (_, i) => `<option${i + 1 === g.parallel ? ' selected' : ''}>${i + 1}</option>`).join('')}</select></td>
      <td>${g.reasons.length ? `<ul class="pc-reasons">${g.reasons.map(roReason).join('')}</ul>` : '—'}</td></tr>`).join('');
  const waves = d.waves.map(w => {
    const its = w.items;
    return `<div class="ro-wave"><h3 class="ro-wave-h">Đợt ${w.wave} · đêm ${esc(roDay(w.night))} <span class="muted-sub">${esc(roSpan(its[0].startsAt, its.reduce((m, i) => (i.endsAt > m ? i.endsAt : m), '')))}</span></h3>
      ${w.notes.map(n => uiNote(n, 'warn')).join('')}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Host của đợt ${w.wave}"><table class="data-table"><thead><tr><th>Host</th><th>Cluster</th><th>Giờ</th><th>Lý do nâng cấp</th></tr></thead><tbody>
        ${its.map(i => `<tr><td><strong>${esc(i.host)}</strong></td><td>${esc(i.cluster || '—')}</td><td>${esc(roSpan(i.startsAt, i.endsAt))}</td>
          <td><ul class="pc-reasons">${i.reasons.map(roReason).join('')}</ul></td></tr>`).join('')}</tbody></table></div>
      <ul class="pc-reasons"><li class="muted-sub">Sức chứa khi các host cùng giờ vắng mặt:</li>${roCapacity(w.capacity)}</ul></div>`;
  }).join('');
  return `${uiKpiStrip([{ label: 'Host cần nâng cấp', value: uiNumber(d.totals.hosts) }, { label: 'Nhóm (cluster)', value: uiNumber(d.totals.groups) },
      { label: 'Số đợt', value: uiNumber(d.totals.waves) }, { label: 'Host loại bỏ', value: uiNumber(d.excluded), sub: 'không cần nâng cấp' }])}
    <div class="panel-title" role="heading" aria-level="3">Nhóm và số host song song</div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Nhóm cluster"><table class="data-table"><thead><tr><th>Nhóm</th><th class="num">Số host</th><th class="num">Gợi ý song song</th><th>Song song</th><th>Ghi chú</th></tr></thead><tbody>${groups}</tbody></table></div>
    <div class="panel-title" role="heading" aria-level="3">Các đợt</div>${waves}`;
}

async function roPreview() {
  const msg = $('#roMsg'), box = $('#roPreview'), f = roReadForm();
  msg.innerHTML = '';
  box.innerHTML = uiLoading('Đang xếp đợt…');
  $('[data-ro-save]').disabled = true;
  try {
    roState.preview = await api.rollout.preview({ body: { scope: f.scope, params: f.params } });
    box.innerHTML = roPreviewHtml(roState.preview);
    const cf = roState.preview.conflicts || [];
    if (cf.length) msg.innerHTML = uiNote(`Host đã nằm trong kế hoạch đang chạy khác, không lưu được: ${cf.slice(0, 10).map(c => `${c.host} (kế hoạch #${c.planId})`).join(', ')}${cf.length > 10 ? '…' : ''}.`, 'warn');
    $('[data-ro-save]').disabled = !roState.preview.totals.hosts;
  } catch (err) { roState.preview = null; box.innerHTML = ''; msg.innerHTML = uiNote(err.message, 'crit'); }
  refreshIcons();
}

/* ---------------- detail ---------------- */
function roItemRow(it, plan, canMark) {
  const t = it.target || {};
  const target = [t.esxi ? `ESXi ${t.esxi.line || '?'}${t.esxi.build ? ` build ${t.esxi.build}` : ''}` : '', ...(t.firmware || []).map(f => `${f.component} → ${f.target}`)].filter(Boolean);
  const hostName = it.currentHost || it.host;
  const q = new URLSearchParams({ t: `host:${it.vcenterKey}:${hostName}`, from: it.startsAt, to: it.endsAt });
  const newR = it.newReasons || [];
  return `<tr><td>${uiEntityLink('host', hostName, it.vcenterKey)}<span class="muted-sub">${esc(it.cluster || 'Host đơn lẻ')}</span></td>
    <td>${esc(roSpan(it.startsAt, it.endsAt))}${it.maintWindowId ? `<span class="muted-sub">Đã có cửa sổ bảo trì</span>` : ''}</td>
    <td><ul class="pc-reasons">${it.reasons.map(roReason).join('')}</ul>${target.length ? `<span class="muted-sub">Đích: ${esc(target.join('; '))}</span>` : ''}</td>
    <td>${roStatePill(it.state)}${it.stateReasons.map(r => `<span class="muted-sub">${esc(r)}</span>`).join('')}
      ${newR.length ? `<div class="ro-new"><span class="muted-sub">Lý do mới ngoài kế hoạch:</span><ul class="pc-reasons">${newR.map(roReason).join('')}</ul></div>` : ''}
      ${it.fwMeasuredAt ? `<span class="muted-sub">Firmware đo lúc ${esc(uiDateTime(it.fwMeasuredAt, 'short'))}</span>` : ''}</td>
    <td class="ro-ops"><a class="btn btn-ghost btn-sm" href="#/incidents/prechange?${esc(q)}">Kiểm tra trước</a>
      ${canMark ? `<select data-ro-mark="${it.id}" aria-label="Đánh dấu ${esc(it.host)}"><option value="">Đánh dấu…</option>${Object.entries(RO_MARKS).filter(([k]) => k !== it.manualState)
        .map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select>` : ''}</td></tr>`;
}

function roDetailHtml(d) {
  const p = d.plan, pr = d.progress, closed = p.status === 'closed', admin = uiIsAdmin();
  const waves = [...new Set(d.items.map(i => i.wave))].sort((a, b) => a - b).map(w => {
    const its = d.items.filter(i => i.wave === w);
    const open = admin && !closed && its.some(i => i.manualState === 'planned');
    const hi = its.reduce((m, i) => (i.endsAt > m ? i.endsAt : m), '');
    const cap = [...new Map(its.flatMap(i => i.capacity || []).map(c => [c.text, c])).values()];
    return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đợt ${w}</div>
        <p class="panel-sub">${esc(roSpan(its[0].startsAt, hi))} · ${uiNumber(its.length)} host</p></div>
        ${open ? `<div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-ro-window="${w}"><i data-lucide="wrench"></i>Mở cửa sổ bảo trì</button></div>` : ''}</div>
      ${cap.length ? `<ul class="pc-reasons">${cap.map(roReason).join('')}</ul>` : ''}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Host của đợt ${w}"><table class="data-table"><thead><tr>
        <th>Host</th><th>Giờ</th><th>Lý do lúc lập</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
        <tbody>${its.map(i => roItemRow(i, p, admin && !closed)).join('')}</tbody></table></div></section>`;
  }).join('');
  const kpi = uiKpiStrip([{ label: 'Tổng host', value: uiNumber(pr.total) }, { label: 'Đã xong', value: uiNumber(pr.done), status: pr.done ? { cls: 'ok', text: 'AN TOÀN' } : undefined },
    { label: 'Đang chờ', value: uiNumber(pr.pending) },
    { label: 'Chưa xác nhận', value: uiNumber(pr.unconfirmed), status: pr.unconfirmed ? { cls: 'warn', text: 'THEO DÕI' } : undefined },
    { label: 'Bỏ qua', value: uiNumber(pr.skipped) }, { label: 'Lỗi', value: uiNumber(pr.failed), status: pr.failed ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined }]);
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(p.title)}</div>
      <p class="panel-sub">${uiTag(RO_STATUS[p.status] || p.status)} ${esc(RO_SCOPES[p.scope] || p.scope)} · tạo ${esc(uiDateTime(p.createdAt, 'short'))}${p.createdBy ? ` bởi ${esc(p.createdBy)}` : ''}.
        ICO không thực thi nâng cấp — chỉ lập lịch và theo dõi; trang không áp bộ lọc owner.</p></div>
      <div class="panel-toolbar"><a class="btn btn-ghost btn-sm" href="#/security/rollout">Danh sách</a>
        <button class="btn btn-secondary btn-sm" type="button" data-ro-export="pdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-ro-export="xlsx"><i data-lucide="sheet"></i>Excel</button>
        ${admin && !closed ? '<button class="btn btn-secondary btn-sm" type="button" data-ro-close>Đóng kế hoạch</button>' : ''}
        ${admin ? '<button class="btn btn-ghost btn-sm" type="button" data-ro-delete>Xoá</button>' : ''}</div></div>
      <div id="roMsg"></div>${kpi}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Runbook</div>
      <ol class="ro-runbook">${d.runbook.map(s => `<li>${esc(s)}</li>`).join('')}</ol></section>${waves}`;
}

/* ---------------- events: one delegated handler (bound once) ---------------- */
document.addEventListener('change', (e) => {
  const mount = $('#rolloutMount');
  if (!mount || !mount.contains(e.target)) return;
  if (e.target.id === 'roScope') $('#roLineBox').hidden = e.target.value === 'firmware';
  else if (e.target.dataset.roPar) { roState.parallel[e.target.dataset.roPar] = Number(e.target.value); roPreview(); }
  else if (e.target.dataset.roMark && e.target.value) roMark(Number(e.target.dataset.roMark), e.target.value, e.target);
});

async function roMark(id, state, sel) {
  const note = await uiPrompt(`Ghi chú cho trạng thái “${RO_MARKS[state]}” (có thể để trống):`, '', { title: 'Đánh dấu host', maxLength: 500 });
  if (note === null) { sel.value = ''; return; }
  try { await api.rollout.markItem(id, { body: { state, note } }); renderRolloutView(); } catch (err) { uiAlert(err.message); sel.value = ''; }
}

document.addEventListener('click', async (e) => {
  const mount = $('#rolloutMount');
  if (!mount || !mount.contains(e.target)) return;
  const id = Number(uiHashParams().get('id')) || 0;
  const hit = (a) => e.target.closest(`[${a}]`);
  if (hit('data-ro-reload')) renderRolloutView();
  else if (hit('data-ro-export')) {
    const fmt = hit('data-ro-export').dataset.roExport;
    (fmt === 'pdf' ? api.rollout.reportPdf : api.rollout.reportXlsx).download(id, undefined, `ICO_Ke_hoach_nang_cap_${id}.${fmt}`).catch(err => uiAlert(err.message));
  }
  else if (hit('data-ro-new')) { const box = $('#roForm'); box.innerHTML = await roFormHtml(); roState.preview = null; roState.parallel = {}; uiDateUpgrade(box); refreshIcons(); box.scrollIntoView({ block: 'start' }); }
  else if (hit('data-ro-cancel')) $('#roForm').innerHTML = '';
  else if (hit('data-ro-preview')) roPreview();
  else if (hit('data-ro-save')) {
    const f = roReadForm();
    try { location.hash = `#/security/rollout?id=${(await api.rollout.createPlan({ body: { title: f.title, scope: f.scope, params: f.params } })).id}`; }
    catch (err) { $('#roMsg').innerHTML = uiNote(err.message, 'crit'); }
  } else if (hit('data-ro-window')) {
    const btn = hit('data-ro-window');
    if (btn.disabled) return;
    btn.disabled = true;
    try {
      const r = await api.rollout.openWaveWindows(id, Number(btn.dataset.roWindow));
      const skip = [r.skippedPast ? `${uiNumber(r.skippedPast)} host đã quá giờ bắt đầu` : '', r.skippedDone ? `${uiNumber(r.skippedDone)} host đã xong` : '', r.noCi ? `${uiNumber(r.noCi)} host chưa có trong sổ CI` : ''].filter(Boolean);
      await uiAlert(`Đã tạo ${uiNumber(r.created)} cửa sổ bảo trì, đã có sẵn ${uiNumber(r.existing)}${skip.length ? `; bỏ qua: ${skip.join(', ')}` : ''}.`);
      renderRolloutView();
    } catch (err) { btn.disabled = false; uiAlert(err.message); }
  } else if (hit('data-ro-close')) {
    if (await uiConfirm('Đóng kế hoạch này? Sau khi đóng không đánh dấu hay mở cửa sổ bảo trì được nữa.', { okLabel: 'Đóng kế hoạch' }))
      api.rollout.closePlan(id).then(renderRolloutView).catch(err => uiAlert(err.message));
  } else if (hit('data-ro-delete')) {
    if (await uiConfirm('Xoá kế hoạch này cùng các cửa sổ bảo trì chưa bắt đầu của nó?', { okLabel: 'Xoá', danger: true }))
      api.rollout.deletePlan(id).then(() => { location.hash = '#/security/rollout'; }).catch(err => uiAlert(err.message));
  }
});
