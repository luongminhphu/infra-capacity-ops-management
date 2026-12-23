/* =========================================================
   Sự cố & thay đổi → Kế hoạch nâng cấp (#/incidents/rollout, chi tiết ?id=N).
   Bố cục (P1c): card danh sách kế hoạch + khung chi tiết bên phải (điện thoại: sheet); form Lập kế hoạch nằm dưới card.
   Số liệu từ rollout (rollout/service.py); trang không áp bộ lọc owner. ICO chỉ lập lịch và theo dõi, không thực thi nâng cấp.
   ========================================================= */
const RO_SCOPES = { esxi: 'ESXi', firmware: 'Firmware Dell', both: 'ESXi và firmware' };
const RO_STATUS = { active: 'Đang thực hiện', closed: 'Đã đóng' };
const RO_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];   // 0 = Monday, like the API
const RO_MARKS = { planned: 'Đang chờ', skipped: 'Bỏ qua', failed: 'Lỗi' };
const roState = { dseq: 0, items: [], error: null, q: '', sel: '', link: '', detail: null, preview: null, note: null, parallel: {}, lines: null };

const roNote = (n) => (n ? `<p class="panel-sub">${esc(n)}</p>` : '');
const roSpan = (a, b) => esc(`${uiDateTime(a, 'short')} → ${uiDateTime(b, 'short')}`);
const roReasons = (xs) => (xs.length ? `<ul class="pc-reasons">${xs.map(uiReasonItem).join('')}</ul>` : UI_DASH);
const roMin = (items, k) => items.reduce((m, i) => (i[k] < m ? i[k] : m), items[0][k]), roMax = (items, k) => items.reduce((m, i) => (i[k] > m ? i[k] : m), '');
const roWaveSpan = (items) => roSpan(roMin(items, 'startsAt'), roMax(items, 'endsAt'));
/* Waves of a plan in order: [{ w, g (its items), from, to }], built once per render. */
const roWaves = (items) => [...new Set(items.map(i => i.wave))].sort((a, b) => a - b).map(w => {
  const g = items.filter(i => i.wave === w);
  return { w, g, from: roMin(g, 'startsAt'), to: roMax(g, 'endsAt') };
});
// Consecutive time slots with the same capacity verdict collapse into one line.
function roCapacity(cells) {
  const runs = [];
  for (const c of cells) {
    const html = c.reasons.length ? roReasons(c.reasons) : `${uiLevelPill('ok')}<span>Đủ sức chứa</span>`;
    const last = runs[runs.length - 1];
    if (last && last.html === html) last.to = c.startsAt; else runs.push({ from: c.startsAt, to: c.startsAt, html });
  }
  return runs.map(r => `<li class="pc-reason"><span>${esc(uiDateTime(r.from, 'short'))}${r.to !== r.from ? ` – ${esc(uiDateTime(r.to, 'short'))}` : ''}</span>${r.html}</li>`).join('');
}

/* Derived item state → [pill, label]. Pending / skipped are plain facts (tag); the rest carry a level. */
const RO_STATES = { done: ['Đã xong', 'ok'], unconfirmed: ['Chưa xác nhận', 'warn'], failed: ['Lỗi', 'bad'], pending: ['Đang chờ'], skipped: ['Bỏ qua'] };
function roStatePill(state) {
  const [word, lv] = RO_STATES[state] || [state];
  return lv ? `${uiLevelPill(lv)} ${uiTag(word)}` : uiTag(word);
}

async function roLoad() {
  try { const r = await api.rollout.listPlans(); roState.items = r.items; roState.note = r.vlcmNote; roState.error = null; }
  catch (err) { roState.error = err.message; }
}

async function renderRolloutView() {
  const mount = $('#rolloutMount');
  if (!mount) return;
  roBind(mount);
  const p = uiHashParams(), id = p.get('id') || '';
  const how = uiListEntry(roState, id);
  if (p.has('q')) roState.q = p.get('q');
  const keep = uiSheetKeep(mount);
  roState.detail = null;
  mount.innerHTML = `<div id="roCard">${uiLoading()}</div><div id="roForm"></div>`;
  await roLoad();
  roRender(how, keep);
}

/* Re-read the list and redraw the card only (the open form stays); the open plan is read again. */
async function roReload(how = 'keep') {
  const mount = $('#rolloutMount');
  if (!mount) return;
  const keep = uiSheetKeep(mount);
  roState.detail = null;      // a mark / close / window changed the open plan
  await roLoad();
  roRender(how, keep);
}

/* ---------------- list + form ---------------- */
function roVerdict(items) {
  const sum = (k) => items.reduce((n, p) => n + p.progress[k], 0), active = items.filter(p => p.status === 'active').length;
  const lv = sum('failed') ? 'bad' : sum('unconfirmed') ? 'warn' : 'info';
  return uiVerdict(lv, `${fmtInt(items.length)} kế hoạch`, items.length
    ? `${fmtInt(active)} kế hoạch đang thực hiện; ${fmtInt(sum('total') - sum('done') - sum('skipped'))} host chưa xong${sum('failed') ? `, ${fmtInt(sum('failed'))} lỗi` : ''}${sum('unconfirmed') ? `, ${fmtInt(sum('unconfirmed'))} chưa xác nhận` : ''}.`
    : 'Chưa có kế hoạch nâng cấp nào.', [], 'Kết luận kế hoạch nâng cấp');
}

function roListed() {
  const q = roState.q.trim().toLowerCase();
  return roState.items.filter(p => !q || p.title.toLowerCase().includes(q)).sort((a, b) => (a.status === 'active' ? 0 : 1) - (b.status === 'active' ? 0 : 1));
}

const roProgress = (p) => `${fmtInt(p.progress.done)} / ${fmtInt(p.progress.total)}`;
async function roExportList(btn) {
  await uiExportList({ btn, filename: 'ICO_Ke_hoach_nang_cap', title: 'Kế hoạch nâng cấp',
    cols: [{ key: 'title', label: 'Kế hoạch' }, { key: 'status', label: 'Trạng thái' }, { key: 'scope', label: 'Phạm vi' }, { key: 'progress', label: 'Host xong / tổng' },
      { key: 'firstAt', label: 'Bắt đầu' }, { key: 'lastAt', label: 'Kết thúc' }],
    rows: roListed().map(p => ({ title: p.title, status: RO_STATUS[p.status] || p.status, scope: RO_SCOPES[p.scope] || p.scope, progress: roProgress(p),
      firstAt: uiDateText(p.firstAt), lastAt: uiDateText(p.lastAt) })),
    notes: [['Tìm', roState.q.trim()]] });
}

/* how: 'deep' = entered with ?id= naming another plan (keep it, phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = after an action on the open plan (mark, close, windows) or clearing the filter: keep it even outside the list (D7). */
function roRender(how, keep = uiSheetKeep($('#rolloutMount') || document)) {
  if (how === 'deep') roState.link = '';
  const card = $('#roCard');
  if (!card) return;
  if (roState.error) { card.innerHTML = uiError(roState.error, 'data-ro-reload'); keep(); return; }
  const list = roListed();
  const rows = list.map((p, n) => `<li class="hm-row" role="option" id="ro-${n}" data-ro-key="${p.id}" aria-selected="false">
      <span class="hm-lv lv-na" aria-hidden="true"></span><span class="hm-t">${esc(p.title)}</span>
      <span class="hm-r"><b>${esc(RO_STATUS[p.status] || p.status)}</b></span>
      <span class="hm-m">${esc(`${RO_SCOPES[p.scope] || p.scope} · ${roProgress(p)} host xong`)}${p.firstAt ? `<span class="muted-sub">${roSpan(p.firstAt, p.lastAt)}</span>` : ''}</span></li>`).join('');
  card.innerHTML = `${roVerdict(roState.items)}${roNote(roState.note)}
    ${uiListPage({ title: 'Kế hoạch nâng cấp theo đợt',
      sub: 'Xếp host cần vá ESXi hoặc nâng firmware thành các đợt theo cluster, vẫn giữ đủ sức chứa. ICO không thực thi nâng cấp — chỉ lập lịch và theo dõi. Tiến độ tự cập nhật theo lần đồng bộ; số liệu không áp bộ lọc owner.',
      actions: uiIsAdmin() ? '<button class="btn btn-primary btn-sm" type="button" data-ro-new><i data-lucide="plus"></i>Lập kế hoạch</button>' : '',
      bar: uiListBar({ qAttr: 'id="roQ"', q: roState.q, placeholder: 'Tiêu đề kế hoạch…', extra: uiXlsxButton('data-ro-xlsx', list.length) }),
      split: `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Kế hoạch nâng cấp"><div class="hm-list">
        ${rows ? `<ul class="hm-rows" id="roList" role="listbox" tabindex="0" aria-label="Kế hoạch nâng cấp">${rows}</ul>`
          : uiEmpty(roState.items.length ? 'Không có kế hoạch khớp bộ lọc.' : uiIsAdmin() ? 'Chưa có kế hoạch. Bấm “Lập kế hoạch” để xem trước các đợt.' : 'Chưa có kế hoạch nào.')}
        <p class="hm-hint"><span>${fmtInt(list.length)} / ${fmtInt(roState.items.length)} kế hoạch</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="roDetail" aria-live="polite">${uiEmpty('Chọn một kế hoạch ở danh sách bên trái.')}</div></section>` })}`;
  refreshIcons();
  roState.sel = uiListSettle('#roList', 'roKey', roState.sel, how === 'pick', keep);
  if (roState.sel) roOpen(roState.sel, how === 'deep');
}

/* Show one plan in the pane (phones: the sheet). Cached until roReload (marks change it); a late answer of an older pick is dropped (dseq). */
async function roOpen(key, open, focus) {
  const pane = uiPaneOpen({ detail: '#roDetail', list: '#roList', attr: 'roKey', key, params: { id: key }, open, focus, back: 'data-ro-back' });
  if (!pane) return;
  const { box, out, bar } = pane;
  roState.sel = key;
  const seq = ++roState.dseq;
  box.innerHTML = `${bar}${uiLoading()}`;
  try {
    let det = roState.detail && roState.detail.key === key ? roState.detail.det : null;
    if (!det) {
      det = await api.rollout.planDetail(Number(key));
      if (seq !== roState.dseq) return;
      roState.detail = { key, det };
    }
    box.innerHTML = `${bar}${out ? uiOutOfList(roState.items.some(p => String(p.id) === key) ? 'data-ro-clear' : '') : ''}${roDetailHtml(det)}`;
  } catch (err) { if (seq === roState.dseq) box.innerHTML = `${bar}${uiError(err.message)}`; }
  refreshIcons();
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
  if (!d.totals.hosts) return roNote(d.vlcmNote) + uiNote('Không có host nào cần nâng cấp theo phạm vi này.');
  const groups = d.groups.map(g => `<tr><td>${esc(g.label)}<span class="muted-sub"> · ${esc(g.vcenter)}</span></td><td class="num">${uiNumber(g.hosts.length)}</td><td class="num">${uiNumber(g.safeParallel)}</td>
      <td><select data-ro-par="${esc(g.key)}" aria-label="Số host song song của ${esc(g.label)}">${Array.from({ length: g.safeParallel }, (_, i) => `<option${i + 1 === g.parallel ? ' selected' : ''}>${i + 1}</option>`).join('')}</select></td>
      <td>${roReasons(g.reasons)}</td></tr>`).join('');
  const waves = d.waves.map(w => {
    const its = w.items;
    return `<div class="ro-wave"><h3 class="ro-wave-h">Đợt ${w.wave} · đêm ${esc(uiVnDate(w.night))} <span class="muted-sub">${roWaveSpan(its)}</span></h3>
      ${w.notes.map(n => uiNote(n, 'warn')).join('')}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Host của đợt ${w.wave}"><table class="data-table"><thead><tr><th>Host</th><th>Cluster</th><th>Giờ</th><th>Lý do nâng cấp</th></tr></thead><tbody>
        ${its.map(i => `<tr><td><strong>${esc(i.host)}</strong></td><td>${esc(i.cluster || UI_DASH)}</td><td>${roSpan(i.startsAt, i.endsAt)}</td>
          <td>${roReasons(i.reasons)}</td></tr>`).join('')}</tbody></table></div>
      <ul class="pc-reasons"><li class="muted-sub">Sức chứa khi các host cùng giờ vắng mặt:</li>${roCapacity(w.capacity)}</ul></div>`;
  }).join('');
  return `${roNote(d.vlcmNote)}${uiKpiStrip([{ label: 'Host cần nâng cấp', value: uiNumber(d.totals.hosts) }, { label: 'Nhóm (cluster)', value: uiNumber(d.totals.groups) },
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
function roItemRow(it, canMark) {
  const hostName = it.currentHost || it.host;
  const q = new URLSearchParams({ t: `host:${it.vcenterKey}:${hostName}`, from: it.startsAt, to: it.endsAt });
  const newR = it.newReasons || [];
  return `<tr data-ro-w="${it.wave}" data-ro-c="${esc(it.cluster || '')}"><td>${uiEntityLink('host', hostName, it.vcenterKey)}<span class="muted-sub">${esc(it.cluster || 'Host đơn lẻ')}</span></td>
    <td>${roSpan(it.startsAt, it.endsAt)}${it.maintWindowId ? `<span class="muted-sub">Đã có cửa sổ bảo trì</span>` : ''}</td>
    <td>${roReasons(it.reasons)}${it.targetText ? `<span class="muted-sub">Đích: ${esc(it.targetText)}</span>` : ''}</td>
    <td>${roStatePill(it.state)}${it.stateReasons.map(r => `<span class="muted-sub">${esc(r)}</span>`).join('')}
      ${newR.length ? `<div class="ro-new"><span class="muted-sub">Lý do mới ngoài kế hoạch:</span>${roReasons(newR)}</div>` : ''}
      ${it.fwMeasuredAt ? `<span class="muted-sub">Firmware đo lúc ${esc(uiDateTime(it.fwMeasuredAt, 'short'))}</span>` : ''}</td>
    <td class="ro-ops"><a class="btn btn-ghost btn-sm" href="#/incidents/prechange?${esc(q)}">Kiểm tra trước</a>
      ${canMark ? `<select data-nodirty data-ro-mark="${it.id}" aria-label="Đánh dấu ${esc(it.host)}"><option value="">Đánh dấu…</option>${Object.entries(RO_MARKS).filter(([k]) => k !== it.manualState)
        .map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select>` : ''}</td></tr>`;
}

/* Night grid (cluster × night). A wave's night is the local day of its earliest start; before noon it still belongs to the evening before. */
function roNight(from) {
  const d = new Date(from);
  if (d.getHours() < 12) d.setDate(d.getDate() - 1);
  return uiDateTime(d, 'date').slice(0, 5);
}
/* Glyph-only mark with the word for screen readers; skipped keeps a short tag so it differs from pending. */
function roStateMark(state) {
  const [word, lv] = RO_STATES[state] || [state];
  return state === 'skipped' ? uiTag(word) : `<span class="pill ${lv || 'na'}"><span class="sr-only">${esc(word)}</span></span>`;
}
const RO_ORDER = ['failed', 'unconfirmed', 'pending', 'done', 'skipped'];
/* One cell = host counts per state (glyph + number); the host names live in the title / aria-label. */
function roCell(cell, w, c) {
  const word = (st) => RO_STATES[st][0];
  const label = RO_ORDER.map(st => [st, cell.filter(i => i.state === st)]).filter(([, g]) => g.length).map(([st, g]) => ({ st, g }));
  const names = label.map(({ st, g }) => `${word(st)}: ${g.map(i => i.currentHost || i.host).join(', ')}`).join('; ');
  return `<button type="button" class="ro-cell" data-ro-wave="${w}" data-ro-cl="${esc(c)}" title="${esc(names)}" aria-label="${esc(names)}">${label.map(({ st, g }) => `<span class="ro-n">${roStateMark(st)}${uiNumber(g.length)}</span>`).join('')}</button>`;
}
function roGridHtml(its, byWave) {
  const now = new Date().toISOString(), waves = byWave.map(x => ({ ...x, night: roNight(x.from) }));
  const next = waves.find(x => x.from > now), live = waves.some(x => x.from <= now && now <= x.to);
  const tag = (x) => (x.from <= now && now <= x.to ? 'Đêm nay' : x === next && !live ? 'Đợt kế' : '');
  const clusters = [...new Set(its.map(i => i.cluster || ''))];
  const head = waves.map(x => `<th scope="col" class="${tag(x) ? 'ro-now' : ''}">Đợt ${x.w}<span class="muted-sub">${esc(x.night)}</span>${tag(x) ? `<span class="tag">${tag(x)}</span>` : ''}</th>`).join('');
  const rows = clusters.map(c => `<tr><th scope="row" title="${esc(c || 'Host đơn lẻ')}">${esc(c || 'Host đơn lẻ')}</th>${waves.map(x => {
    const cell = x.g.filter(i => (i.cluster || '') === c);
    return `<td class="${tag(x) ? 'ro-now' : ''}">${cell.length ? roCell(cell, x.w, c) : ''}</td>`;
  }).join('')}</tr>`).join('');
  const done = its.filter(i => i.state === 'done').length, failed = its.filter(i => i.state === 'failed').length;
  const sum = `${uiNumber(done)} / ${uiNumber(its.length)} host đã xong${next ? `; đợt kế: đêm ${next.night}, ${uiNumber(next.g.length)} host` : ''}.${failed ? ` ${uiNumber(failed)} host lỗi.` : ''}`;
  return `<div class="sp-h" role="heading" aria-level="4">Lịch theo đêm</div>
    <p class="muted-sub">Hàng là cluster, cột là đêm chạy theo đợt; mỗi ô là số host theo trạng thái đêm đó, rê chuột để xem tên.</p>
    <p>${esc(sum)}</p>
    <div class="table-scroll ro-gridwrap" role="region" tabindex="0" aria-label="Lịch nâng cấp theo cluster và đêm"><table class="data-table ro-grid"><thead><tr><th scope="col">Cluster</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="ro-legend">${Object.entries(RO_STATES).map(([k, [word]]) => `<span class="ro-leg">${roStateMark(k)}${k === 'skipped' ? '' : esc(word)}</span>`).join('')}</p>`;
}

function roDetailHtml(d) {
  const p = d.plan, pr = d.progress, closed = p.status === 'closed', admin = uiIsAdmin();
  const byWave = roWaves(d.items), waves = byWave.map(({ w, g: its }) => {
    const open = admin && !closed && its.some(i => i.manualState === 'planned');
    const cap = [...new Map(its.flatMap(i => i.capacity || []).map(c => [c.text, c])).values()];
    return `<div class="sp-h" role="heading" aria-level="4" id="ro-wave-${w}">Đợt ${w}</div>
      <p class="muted-sub">${roWaveSpan(its)} · ${uiNumber(its.length)} host${open ? ` <button class="btn btn-secondary btn-sm" type="button" data-ro-window="${w}"><i data-lucide="wrench"></i>Mở cửa sổ bảo trì</button>` : ''}</p>
      ${cap.length ? roReasons(cap) : ''}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Host của đợt ${w}"><table class="data-table"><thead><tr>
        <th>Host</th><th>Giờ</th><th>Lý do lúc lập</th><th>Trạng thái</th><th>Thao tác</th></tr></thead>
        <tbody>${its.map(i => roItemRow(i, admin && !closed)).join('')}</tbody></table></div>`;
  }).join('');
  const kpi = uiKpiStrip([{ label: 'Tổng host', value: uiNumber(pr.total) }, { label: 'Đã xong', value: uiNumber(pr.done), status: pr.done ? { cls: 'ok', text: UI_LEVELS.ok[1] } : undefined },
    { label: 'Đang chờ', value: uiNumber(pr.pending) },
    { label: 'Chưa xác nhận', value: uiNumber(pr.unconfirmed), status: pr.unconfirmed ? { cls: 'warn', text: UI_LEVELS.warn[1] } : undefined },
    { label: 'Bỏ qua', value: uiNumber(pr.skipped) }, { label: 'Lỗi', value: uiNumber(pr.failed), status: pr.failed ? { cls: 'bad', text: UI_LEVELS.bad[1] } : undefined }]);
  return `${uiDetailHead(esc(p.title), esc(`${RO_SCOPES[p.scope] || p.scope} · tạo ${uiDateTime(p.createdAt, 'short')}${p.createdBy ? ` bởi ${p.createdBy}` : ''}`), uiTag(RO_STATUS[p.status] || p.status))}
    ${uiDetailActions(`<button class="btn btn-secondary btn-sm" type="button" data-ro-export="pdf"><i data-lucide="file-text"></i>Báo cáo PDF</button>
      <button class="btn btn-secondary btn-sm" type="button" data-ro-export="xlsx"><i data-lucide="sheet"></i>Báo cáo Excel</button>
      ${admin && !closed ? '<button class="btn btn-secondary btn-sm" type="button" data-ro-close>Đóng kế hoạch</button>' : ''}
      ${admin ? '<button class="btn btn-danger btn-sm" type="button" data-ro-delete>Xoá</button>' : ''}`)}
    ${roNote(d.vlcmNote)}${kpi}${d.items.length ? roGridHtml(d.items, byWave) : ''}
    <div class="sp-h" role="heading" aria-level="4">Runbook</div>
    <ol class="ro-runbook">${d.runbook.map(s => `<li>${esc(s)}</li>`).join('')}</ol>${waves}`;
}

/* ---------------- events: bound once on the mount ---------------- */
async function roOpenForm() {
  const box = $('#roForm');
  box.innerHTML = await roFormHtml();
  roState.preview = null;
  roState.parallel = {};
  uiDateUpgrade(box);
  refreshIcons();
  box.scrollIntoView({ block: 'start' });
}

async function roMark(id, state, sel) {
  const note = await uiPrompt(`Ghi chú cho trạng thái “${RO_MARKS[state]}” (có thể để trống):`, '', { title: 'Đánh dấu host', maxLength: 500 });
  if (note === null) { sel.value = ''; return; }
  try { await api.rollout.markItem(id, { body: { state, note } }); roReload(); } catch (err) { uiAlert(err.message); sel.value = ''; }
}

function roBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('change', (e) => {
    if (e.target.id === 'roScope') $('#roLineBox').hidden = e.target.value === 'firmware';
    else if (e.target.dataset.roPar) { roState.parallel[e.target.dataset.roPar] = Number(e.target.value); roPreview(); }
    else if (e.target.dataset.roMark && e.target.value) roMark(Number(e.target.dataset.roMark), e.target.value, e.target);
  });
  mount.addEventListener('input', (e) => {
    if (e.target.id !== 'roQ') return;
    roState.q = e.target.value;
    uiSetHashParams({ q: roState.q.trim() });
    uiSearchRedraw(roState, e.target, () => roRender('pick'));
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#roList')) uiListKeys(e, 'roKey', roState.sel, (k) => roOpen(k, false, true), () => uiFocusDetail('#roDetail'));
  });
  mount.addEventListener('click', async (e) => {
    const hit = (a) => e.target.closest(`[${a}]`), id = Number(roState.sel) || 0;
    if (hit('data-ro-wave')) {
      const b = hit('data-ro-wave'), rows = [...document.querySelectorAll(`tr[data-ro-w="${b.dataset.roWave}"]`)];
      const tr = rows.find(r => r.dataset.roC === b.dataset.roCl);
      (document.getElementById(`ro-wave-${b.dataset.roWave}`) || tr)?.scrollIntoView({ block: 'start' });
      if (tr) { tr.classList.add('ro-hit'); setTimeout(() => tr.classList.remove('ro-hit'), 2000); }
      return;
    }
    if (hit('data-ro-xlsx')) { roExportList(hit('data-ro-xlsx')); return; }
    if (hit('data-ro-reload')) { renderRolloutView(); return; }
    if (hit('data-ro-back')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (hit('data-ro-clear')) { roState.q = ''; uiSetHashParams({ q: '' }); roRender('keep'); return; }
    const row = hit('data-ro-key');
    if (row && !e.target.closest('a')) { roOpen(row.dataset.roKey, true); return; }
    if (hit('data-ro-export')) {
      const fmt = hit('data-ro-export').dataset.roExport;
      (fmt === 'pdf' ? api.rollout.reportPdf : api.rollout.reportXlsx).download(id, undefined, `ICO_Ke_hoach_nang_cap_${id}.${fmt}`).catch(err => uiAlert(err.message));
    }
    else if (hit('data-ro-new')) roOpenForm();
    else if (hit('data-ro-cancel')) $('#roForm').innerHTML = '';
    else if (hit('data-ro-preview')) roPreview();
    else if (hit('data-ro-save')) {
      const f = roReadForm();
      try {
        const made = await api.rollout.createPlan({ body: { title: f.title, scope: f.scope, params: f.params } });
        $('#roForm').innerHTML = '';
        roState.sel = String(made.id);
        uiSetHashParams({ id: roState.sel });
        roReload('deep');
      } catch (err) { $('#roMsg').innerHTML = uiNote(err.message, 'crit'); }
    } else if (hit('data-ro-window')) {
      const btn = hit('data-ro-window');
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        const r = await api.rollout.openWaveWindows(id, Number(btn.dataset.roWindow));
        const skip = [r.skippedPast ? `${uiNumber(r.skippedPast)} host đã quá giờ bắt đầu` : '', r.skippedDone ? `${uiNumber(r.skippedDone)} host đã xong` : '', r.noCi ? `${uiNumber(r.noCi)} host chưa có trong sổ CI` : ''].filter(Boolean);
        await uiAlert(`Đã tạo ${uiNumber(r.created)} cửa sổ bảo trì, đã có sẵn ${uiNumber(r.existing)}${skip.length ? `; bỏ qua: ${skip.join(', ')}` : ''}.`);
        roReload();
      } catch (err) { btn.disabled = false; uiAlert(err.message); }
    } else if (hit('data-ro-close')) {
      if (await uiConfirm('Đóng kế hoạch này? Sau khi đóng không đánh dấu hay mở cửa sổ bảo trì được nữa.', { okLabel: 'Đóng kế hoạch' }))
        api.rollout.closePlan(id).then(() => roReload()).catch(err => uiAlert(err.message));
    } else if (hit('data-ro-delete')) {
      if (!await uiConfirm('Xoá kế hoạch này cùng các cửa sổ bảo trì chưa bắt đầu của nó?', { okLabel: 'Xoá', danger: true })) return;
      try { await api.rollout.deletePlan(id); } catch (err) { uiAlert(err.message); return; }
      roState.sel = '';
      if (!uiSheetMode()) uiSetHashParams({ id: '' });      // a phone sheet closes in roRender (keep → history.back)
      roReload('pick');
    }
  });
}
