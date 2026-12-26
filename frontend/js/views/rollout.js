/* =========================================================
   Sự cố & thay đổi → Kế hoạch nâng cấp (#/incidents/rollout, chi tiết ?id=N).
   Bố cục (P1c): card danh sách kế hoạch + khung chi tiết bên phải (điện thoại: sheet); form Lập kế hoạch nằm dưới card.
   Số liệu từ rollout (rollout/service.py); trang không áp bộ lọc owner. ICO chỉ lập lịch và theo dõi, không thực thi nâng cấp.
   ========================================================= */
const RO_SCOPES = { esxi: 'ESXi', firmware: 'Firmware Dell', both: 'ESXi và firmware' };
const RO_STATUS = { active: 'Đang thực hiện', closed: 'Đã đóng' };
const RO_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];   // 0 = Monday, like the API
const RO_MARKS = { planned: 'Đang chờ', skipped: 'Bỏ qua', failed: 'Lỗi' };
const roState = { dseq: 0, items: [], error: null, q: '', sel: '', link: '', detail: null, preview: null, previewKey: '', parallel: {}, lines: null, openWaves: {}, skipTaken: false, tab: 'next' };

const roNote = (n) => (n ? `<details class="ro-wave-d"><summary>vLCM (quản lý image của vSphere): chỗ chưa kiểm được</summary>${n.replace(/^vLCM — /, '').split(' | ').map(x => `<p class="panel-sub">${esc(x)}</p>`).join('')}</details>` : '');
/* Upgrade reasons are shared by most hosts of a wave: said once per wave (worst first, with the host count) as neutral tags, so a level
   pill on a wave only ever means capacity. The rows carry what differs. */
const roShort = (r) => r.text.split(' — ')[0];
const roReasonTags = (xs) => (xs.length ? xs.map(r => uiTag(roShort(r))).join(' ') : UI_DASH);      // the full text is in the wave summary
function roReasonSum(items) {
  const all = new Map();
  items.forEach(i => new Map(i.reasons.map(r => [roShort(r), r])).forEach((r, k) => {      // one per host: hosts differ only in the target build
    const x = all.get(k) || { level: r.level, text: k, n: 0 };
    x.level = uiWorst(x.level, r.level); x.n++; all.set(k, x);
  }));
  return all.size ? `<p class="ro-why"><b>Lý do nâng cấp</b> ${[...all.values()].sort((a, b) => uiLevelCmp(a.level, b.level)).map(r => uiTag(`${r.text} (${fmtInt(r.n)} / ${fmtInt(items.length)} host)`)).join(' ')}</p>` : '';
}
const roShared = (items) => new Set(items.length ? items[0].reasons.map(roShort).filter(k => items.every(i => i.reasons.some(r => roShort(r) === k))) : []);
/* One labelled line for "can this wave run?": the shortfalls and the VMs that stay behind, or one plain sentence. */
function roCapLine(cells) {
  const short = [...new Map(cells.filter(c => c.kind === 'stuck' || (c.level !== 'ok' && c.level !== 'info')).map(c => [c.text, c])).values()].sort((a, b) => uiLevelCmp(a.level, b.level));
  const calm = short.length ? '' : cells.length ? 'Đủ khi các host của đợt cùng vắng, không thấy VM nào bị giữ lại.' : 'Chưa tính (kế hoạch đã đóng hoặc host đã xong).';
  return `<p class="ro-why"><b>Sức chứa và VM bị giữ lại</b> ${uiInfo('Tính khi các host cùng giờ vắng mặt. Overcommit: cấp nhiều vCPU / RAM hơn phần cứng thật; ngưỡng đặt ở trang Capacity. VM bị giữ lại: passthrough hoặc luật DRS không cho rời host.', 'Sức chứa của đợt')} ${calm}</p>${short.length ? `<ul class="pc-reasons">${short.map(uiReasonItem).join('')}</ul>` : ''}`;
}
/* Pre-change check of several hosts over one window (a whole wave). */
const roCheckHref = (items) => `#/incidents/prechange?${new URLSearchParams([...items.map(i => ['t', `host:${i.vcenterKey}:${i.currentHost || i.host}`]), ['from', roMin(items, 'startsAt')], ['to', roMax(items, 'endsAt')]])}`;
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
const RO_STATES = { done: ['Đã xong', 'ok'], unconfirmed: ['Chưa xác nhận', 'warn'], failed: ['Lỗi', 'bad'], overdue: ['Quá giờ, chưa xong', 'bad'], pending: ['Đang chờ'], skipped: ['Bỏ qua'] };
const roKey = (it) => (it.overdue ? 'overdue' : it.state);      // still waiting after its slot
const roCluster = (it) => `${it.vcenterKey}|${it.cluster || ''}`;      // two vCenters may name a cluster the same
function roStatePill(state) {
  const [word, lv] = RO_STATES[state] || [state];
  return lv ? `${uiLevelPill(lv)} ${uiTag(word)}` : uiTag(word);
}

async function roLoad() {
  try { const r = await api.rollout.listPlans(); roState.items = r.items; roState.error = null; }
  catch (err) { roState.error = err.message; }
}

async function renderRolloutView() {
  const mount = $('#rolloutMount');
  if (!mount) return;
  roBind(mount);
  const p = uiHashParams(), id = p.get('id') || '';
  const how = uiListEntry(roState, id);
  if (p.has('q')) roState.q = p.get('q');
  roState.tab = p.get('tab') === 'all' ? 'all' : 'next';
  const keep = uiSheetKeep(mount);
  roState.detail = null;
  mount.innerHTML = `<div id="roVerdict"></div><div id="roForm"></div><div id="roCard">${uiLoading()}</div>`;
  await roLoad();
  roRender(how, keep);
}

/* Re-read the list and redraw the card only (the open form stays); the open plan is read again. */
async function roReload(how = 'keep') {
  const mount = $('#rolloutMount');
  if (!mount) return;
  const keep = uiSheetKeep(mount);
  roState.detail = null;      // a mark / close / window changed the open plan
  const y = scrollY, pane = $('#roDetail')?.scrollTop || 0;      // the card is drawn again: stay where the action was
  await roLoad();
  await roRender(how, keep);
  scrollTo(0, y);
  if (pane) $('#roDetail').scrollTop = pane;
}

/* ---------------- list + form ---------------- */
function roVerdict(items) {
  const active = items.filter(p => p.status === 'active'), sum = (k) => active.reduce((n, p) => n + p.progress[k], 0);      // closed plans are history
  const risk = active.filter(p => p.risk).sort((a, b) => uiLevelCmp(a.risk.level, b.risk.level) || a.risk.startsAt.localeCompare(b.risk.startsAt))[0];
  const late = active.find(p => p.progress.overdue), failed = sum('failed'), overdue = sum('overdue'), unconfirmed = sum('unconfirmed');
  const lv = uiWorst('info', risk?.risk.level || 'info', failed || overdue ? 'bad' : 'info', unconfirmed ? 'warn' : 'info');
  const parts = [risk && `Đợt ${risk.risk.wave} (${uiDateTime(risk.risk.startsAt, 'short')}) của “${risk.title}” không đủ sức chứa`, risk && risk.risk.text.replace(/\.$/, ''),
    overdue && `${fmtInt(overdue)} host quá giờ, chưa xong (“${late.title}”)`, failed && `${fmtInt(failed)} host lỗi`, unconfirmed && `${fmtInt(unconfirmed)} host chưa xác nhận`,
    `${fmtInt(active.length)} kế hoạch đang thực hiện, ${fmtInt(sum('total') - sum('done') - sum('skipped'))} host chưa xong`].filter(Boolean);
  const open = risk || late;
  return uiVerdict(lv, `${fmtInt(items.length)} kế hoạch`, !items.length ? 'Chưa có kế hoạch nâng cấp nào.' : !active.length ? 'Không có kế hoạch nào đang thực hiện.' : `${parts[0].replace(/ %/g, '\u00a0%')}.`,
    active.length ? parts.slice(1).map(x => x.replace(/ %/g, '\u00a0%')) : [], 'Kết luận kế hoạch nâng cấp', open ? `<a class="inline-link" href="#/incidents/rollout?id=${esc(open.id)}">Mở kế hoạch</a>` : '');
}

function roListed() {
  const q = roState.q.trim().toLowerCase();
  return roState.items.filter(p => !q || p.title.toLowerCase().includes(q)).sort((a, b) => (a.status === 'active' ? 0 : 1) - (b.status === 'active' ? 0 : 1));
}

const roProgress = (p) => `${fmtInt(p.progress.done)} / ${fmtInt(p.progress.total)}`;
const roLate = (p) => (p.status === 'active' && p.progress.overdue ? ` · ${fmtInt(p.progress.overdue)} quá giờ` : '') + (p.status === 'active' && p.risk ? ` · đợt ${p.risk.wave} thiếu sức chứa` : '');
async function roExportList(btn) {
  await uiExportList({ btn, filename: 'ICO_Ke_hoach_nang_cap', title: 'Kế hoạch nâng cấp',
    cols: [{ key: 'title', label: 'Kế hoạch' }, { key: 'status', label: 'Trạng thái' }, { key: 'scope', label: 'Phạm vi' }, { key: 'progress', label: 'Host xong / tổng' },
      { key: 'firstAt', label: 'Bắt đầu' }, { key: 'lastAt', label: 'Kết thúc' }],
    rows: roListed().map(p => ({ title: p.title, status: RO_STATUS[p.status] || p.status, scope: RO_SCOPES[p.scope] || p.scope, progress: roProgress(p),
      firstAt: uiDateText(p.firstAt), lastAt: uiDateText(p.lastAt) })),
    notes: [['Tìm', roState.q.trim()]] });
}

/* A plan row carries the level of its worst wave (capacity) or of its hosts (failed / late / unconfirmed); a closed plan has none. */
const roPlanLevel = (p) => (p.status !== 'active' ? '' : uiWorst('ok', p.risk?.level || 'ok', p.progress.failed || p.progress.overdue ? 'bad' : 'ok', p.progress.unconfirmed ? 'warn' : 'ok').replace(/^ok$/, ''));

/* how: 'deep' = entered with ?id= naming another plan (keep it, phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = after an action on the open plan (mark, close, windows) or clearing the filter: keep it even outside the list (D7). */
function roRender(how, keep = uiSheetKeep($('#rolloutMount') || document)) {
  if (how === 'deep') roState.link = '';
  const card = $('#roCard');
  if (!card) return;
  $('#roVerdict').innerHTML = roState.error ? '' : roVerdict(roState.items);
  if (roState.error) { card.innerHTML = uiError(roState.error, 'data-ro-reload'); keep(); return; }
  const list = roListed(), search = roState.items.length > 5 || !!roState.q.trim();      // a handful of plans needs no search box
  const rows = list.map((p, n) => `<li class="hm-row" role="option" id="ro-${n}" data-ro-key="${p.id}" aria-selected="false">
      <span class="hm-lv lv-${roPlanLevel(p) || 'na'}" aria-hidden="true"></span><span class="hm-t">${esc(p.title)}${roPlanLevel(p) ? `<span class="sr-only">, mức ${esc(uiLevelText(roPlanLevel(p)))}</span>` : ''}</span>
      <span class="hm-r"><b>${esc(RO_STATUS[p.status] || p.status)}</b></span>
      <span class="hm-m">${esc(`${RO_SCOPES[p.scope] || p.scope} · ${roProgress(p)} host xong${roLate(p)}`)}${p.firstAt ? `<span class="muted-sub">${roSpan(p.firstAt, p.lastAt)}</span>` : ''}</span></li>`).join('');
  card.innerHTML = `
    ${uiListPage({ title: `Kế hoạch nâng cấp theo đợt ${uiInfo('Xếp host cần vá ESXi hoặc nâng firmware thành các đợt theo cluster và báo đợt nào không đủ sức chứa. ICO không thực thi nâng cấp — chỉ lập lịch và theo dõi. Tiến độ tự cập nhật theo lần đồng bộ; số liệu không áp bộ lọc owner.', 'Kế hoạch nâng cấp')}`,
      actions: `${search ? '' : uiXlsxButton('data-ro-xlsx', list.length)}${uiCanEdit('change') ? '<button class="btn btn-primary btn-sm" type="button" data-ro-new><i data-lucide="plus"></i>Lập kế hoạch</button>' : ''}`,
      bar: search ? uiPhoneFold(uiListBar({ qAttr: 'id="roQ"', q: roState.q, placeholder: 'Tiêu đề kế hoạch…', extra: uiXlsxButton('data-ro-xlsx', list.length) }), { active: roState.q.trim() ? 1 : 0 }) : '',
      split: `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Kế hoạch nâng cấp"><div class="hm-list">
        ${rows ? `<ul class="hm-rows" id="roList" role="listbox" tabindex="0" aria-label="Kế hoạch nâng cấp">${rows}</ul>`
          : uiEmpty(roState.items.length ? 'Không có kế hoạch khớp bộ lọc.' : uiCanEdit('change') ? 'Chưa có kế hoạch. Bấm “Lập kế hoạch” để xem trước các đợt.' : 'Chưa có kế hoạch nào.')}
        <p class="hm-hint"><span>${fmtInt(list.length)} / ${fmtInt(roState.items.length)} kế hoạch</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="roDetail" aria-live="polite">${uiEmpty('Chọn một kế hoạch ở danh sách bên trái.')}</div></section>` })}`;
  refreshIcons();
  roState.sel = uiListSettle('#roList', 'roKey', roState.sel, how === 'pick', keep);
  if (roState.sel) return roOpen(roState.sel, how === 'deep');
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
  const time = (id, label, v) => `<label class="field"><span>${label}</span><input id="${id}" ${UI_TIME_ATTRS.replace('placeholder="23:00"', `placeholder="${v}"`)} value="${v}" required data-pattern-msg="Giờ dạng HH:MM, ví dụ ${v}."></label>`;
  return `<section class="panel" data-guard><div class="panel-title" role="heading" aria-level="2">Lập kế hoạch ${uiInfo('1) Chọn phạm vi và lịch đêm, bấm Xem trước; 2) xem đợt nào thiếu sức chứa và chỉnh số host song song; 3) Lưu kế hoạch, rồi ở mỗi đợt kiểm tra trước và mở cửa sổ bảo trì.', 'Cách lập kế hoạch')}</div>
    <p class="panel-sub">Chọn phạm vi và lịch đêm bảo trì (giờ Việt Nam), rồi xem trước các đợt trước khi lưu.</p>
    <form id="roFields" novalidate>
    <div class="form-grid-aligned ro-form">
      <label class="field"><span>Tiêu đề</span><input id="roTitle" maxlength="255" required placeholder="VD Vá ESXi quý 1"></label>
      <label class="field"><span>Phạm vi</span><select id="roScope">${Object.entries(RO_SCOPES).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
      <label class="field" id="roLineBox"><span>Dòng ESXi đích</span><select id="roLine"><option value="">Mặc định (dòng mới nhất)</option>${roState.lines.map(l => `<option>${esc(l)}</option>`).join('')}</select></label>
      <label class="field"><span>Ngày bắt đầu</span><input id="roStart" data-date value="${esc(uiTodayVn(1))}" min="${esc(uiTodayVn())}" required></label>
      ${time('roFrom', 'Giờ bắt đầu', '22:00')}${time('roTo', 'Giờ kết thúc', '04:00')}
      <label class="field"><span>Phút mỗi host</span><input id="roMin" type="number" min="1" step="1" value="90" required></label>
      <label class="field"><span>Tối đa host mỗi đêm</span><input id="roMax" type="number" min="1" step="1" value="4" required></label></div>
    <div class="field" role="group" aria-labelledby="roDayLbl"><span id="roDayLbl">Các thứ trong tuần (ngày bắt đầu đêm)</span><div class="ag-checks">${days}</div></div>
    <label class="ms-opt ro-pilot"><input type="checkbox" id="roPilot" checked> Thí điểm: đêm đầu chỉ 1 host ít ảnh hưởng nhất</label>
    <div id="roMsg"></div>
    <div id="roRisk" hidden><p></p><label class="ms-opt"><input type="checkbox" id="roAccept"> Vẫn lưu</label></div>
    <div class="ro-actions"><button class="btn btn-secondary" type="button" data-ro-preview><i data-lucide="eye"></i>Xem trước</button>
      <button class="btn btn-primary" type="button" data-ro-save disabled><i data-lucide="save"></i>Lưu kế hoạch</button>
      <button class="btn btn-ghost" type="button" data-ro-cancel>Đóng</button></div>
    <p class="muted-sub" id="roWhy" role="status"></p></form>
    <div id="roPreview"></div></section>`;
}

/* Every wrong box is marked at once; the weekday group speaks through its first box. */
function roFormCheck() {
  const days = [...document.querySelectorAll('input[name=roDay]')];
  days[0].setCustomValidity(days.some(d => d.checked) ? '' : 'Chọn ít nhất một thứ.');
  return uiFormValid($('#roFields'));
}
/* Waves of a preview that leave a cluster short: [[wave, text]]. */
const roUnsafe = (d) => d.waves.map(w => [w.wave, w.capacity.flatMap(c => c.reasons).filter(r => r.level === 'bad' || r.level === 'crit')]).filter(([, t]) => t.length);
/* Above "Lưu kế hoạch": name them; saving needs the tick (the server still accepts the plan). */
function roRiskDraw(d) {
  const bad = d && d.totals.hosts && !(d.conflicts || []).length ? roUnsafe(d) : [];      // "Vẫn lưu" only when it would work
  $('#roAccept').checked = false;
  $('#roRisk').hidden = !bad.length;
  $('#roRisk p').innerHTML = bad.length ? `${uiLevelPill(uiWorst(...bad.flatMap(([, rs]) => rs.map(r => r.level))))} ${esc(`Đợt ${bad.map(([w]) => w).join(', ')} không đủ sức chứa. Đợt ${bad[0][0]}: ${bad[0][1][0].text}`)}` : '';
}
/* What the preview depends on: the request without the title. */
const roPreviewKey = (f) => JSON.stringify([f.scope, f.params]);
/* "Lưu kế hoạch" is open only for a preview of exactly what is on screen, with hosts and no conflict; the line under it says why not. */
function roSaveState() {
  const btn = $('[data-ro-save]');
  if (!btn) return;
  const p = roState.preview;
  const why = !p ? 'Bấm “Xem trước” trước khi lưu.' : roPreviewKey(roReadForm()) !== roState.previewKey ? 'Thông số đã đổi: bấm “Xem trước” lại trước khi lưu.'
    : !p.totals.hosts ? (p.skippedTaken ? 'Mọi host cần nâng cấp đã ở kế hoạch khác nên không lưu được.' : 'Không có host nào cần nâng cấp nên không lưu được.') : (p.conflicts || []).length ? 'Có host đã nằm trong kế hoạch khác nên không lưu được.'
    : !$('#roRisk').hidden && !$('#roAccept').checked ? 'Có đợt không đủ sức chứa: tích “Vẫn lưu” nếu chấp nhận.' : '';
  btn.disabled = !!why;
  $('#roWhy').textContent = why;
}

function roReadForm() {
  const scope = $('#roScope').value;
  return { title: $('#roTitle').value.trim(), scope, params: {
    startDate: $('#roStart').value, weekdays: [...document.querySelectorAll('input[name=roDay]:checked')].map(e => Number(e.value)),
    startTime: $('#roFrom').value.trim(), endTime: $('#roTo').value.trim(), minutesPerHost: Number($('#roMin').value), maxPerNight: Number($('#roMax').value),
    pilot: $('#roPilot').checked, esxiTargetLine: scope === 'firmware' ? undefined : $('#roLine').value || undefined, parallel: roState.parallel, skipTaken: roState.skipTaken } };
}

const roPlanLinks = (ids) => ids.map(id => `<a class="inline-link" href="#/incidents/rollout?id=${esc(id)}">kế hoạch #${esc(id)}</a>`).join(', ');
function roTakenHtml(d) {
  if (!d.skippedTaken) return '';
  const n = uiNumber(d.skippedTaken), links = roPlanLinks(d.takenPlans || []);
  return `<div class="ro-conflict">${uiTag('Đã bỏ host trùng')}<p>${d.totals.hosts ? `Đã bỏ ${n} host đang ở ${links}; kế hoạch này chỉ còn các host còn lại.`
    : `Cả ${n} host cần nâng cấp trong phạm vi này đã ở ${links}, không còn host nào để xếp đợt.`}</p>
    <button class="btn btn-secondary btn-sm" type="button" data-ro-unskip>Tính lại cả host trùng</button></div>`;
}
function roPreviewHtml(d) {
  if (!d.totals.hosts) return (roTakenHtml(d) || uiNote('Không có host nào cần nâng cấp theo phạm vi này. Đổi phạm vi hoặc dòng ESXi đích rồi xem trước lại.')) + roNote(d.vlcmNote);
  const groups = d.groups.map(g => `<tr><td>${esc(g.label)}<span class="muted-sub"> · ${esc(uiVcName(g.vcenter))}</span></td><td class="num">${uiNumber(g.hosts.length)}</td><td class="num">${uiNumber(g.safeParallel)}</td>
      <td><select data-commit data-ro-par="${esc(g.key)}" aria-label="Số host song song của ${esc(g.label)}">${Array.from({ length: g.safeParallel }, (_, i) => `<option${i + 1 === g.parallel ? ' selected' : ''}>${i + 1}</option>`).join('')}</select></td>
      <td>${roReasons(g.reasons)}</td></tr>`).join('');
  const waves = d.waves.map(w => {
    const its = w.items;
    const worst = uiWorst('ok', ...w.capacity.flatMap(c => c.reasons).map(r => r.level).filter(l => l === 'bad' || l === 'crit'));
    return `<details class="ro-wave-d"${w.wave === 1 || worst !== 'ok' ? ' open' : ''}><summary><b>Đợt ${w.wave}</b> · đêm ${esc(uiVnDate(w.night))} <span class="muted-sub">${roWaveSpan(its)} · ${uiNumber(its.length)} host</span>${worst !== 'ok' ? ` ${uiLevelPill(worst)}` : ''}</summary>
      ${w.notes.map(n => uiNote(n, 'warn')).join('')}${roReasonSum(its)}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Host của đợt ${w.wave}"><table class="data-table"><thead><tr><th>Host</th><th>Cluster</th><th>Giờ</th><th>Lý do nâng cấp</th></tr></thead><tbody>
        ${its.map(i => `<tr><td><strong>${esc(i.host)}</strong></td><td>${esc(i.cluster || UI_DASH)}</td><td>${roSpan(i.startsAt, i.endsAt)}</td>
          <td>${roReasonTags(i.reasons)}</td></tr>`).join('')}</tbody></table></div>
      <ul class="pc-reasons"><li class="muted-sub">Sức chứa khi các host cùng giờ vắng mặt:</li>${roCapacity(w.capacity)}</ul></details>`;
  }).join('');
  return `${roTakenHtml(d)}${roNote(d.vlcmNote)}${uiKpiStrip([{ label: 'Host cần nâng cấp', value: uiNumber(d.totals.hosts) }, { label: 'Nhóm (cluster)', value: uiNumber(d.totals.groups) },
      { label: 'Số đợt', value: uiNumber(d.totals.waves) }, { label: 'Host loại bỏ', value: uiNumber(d.excluded), sub: 'không cần nâng cấp' },
      ])}
    <div class="panel-title" role="heading" aria-level="3">Nhóm và số host song song</div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Nhóm cluster"><table class="data-table" data-ui-sort><thead><tr><th>Nhóm</th><th class="num">Số host</th><th class="num">Gợi ý song song</th><th data-nosort>Song song</th><th data-nosort>Ghi chú</th></tr></thead><tbody>${groups}</tbody></table></div>
    <div class="panel-title" role="heading" aria-level="3">Các đợt</div>${waves}`;
}

async function roPreview() {
  if (!roFormCheck()) return;
  const msg = $('#roMsg'), box = $('#roPreview'), f = roReadForm();
  msg.innerHTML = '';
  box.innerHTML = uiLoading('Đang xếp đợt…');
  roState.preview = null;
  roRiskDraw();
  roSaveState();
  try {
    const d = await api.rollout.preview({ body: { scope: f.scope, params: f.params } });
    roState.preview = d; roState.previewKey = roPreviewKey(f);
    box.innerHTML = roPreviewHtml(d);
    roRiskDraw(d);
    const cf = d.conflicts || [];
    const plans = [...new Set(cf.map(c => c.planId))];
    if (cf.length) msg.innerHTML = `<div class="ro-conflict">${uiLevelPill('warn')}<p>Chưa lưu được: ${uiNumber(cf.length)} host đang nằm trong ${roPlanLinks(plans)}.</p>
      <button class="btn btn-secondary btn-sm" type="button" data-ro-skip>Bỏ các host trùng và tính lại</button>
      <details class="rpt-opts"><summary>Xem host trùng</summary><p>${esc(cf.map(c => `${c.host} (#${c.planId})`).join(', '))}</p></details></div>`;
  } catch (err) { box.innerHTML = ''; msg.innerHTML = uiNote(err.message, 'crit'); }
  roSaveState();
  refreshIcons();
}

/* ---------------- detail ---------------- */
/* Marking is a menu of buttons: a mark is made only by choosing an item, never by moving through a list with the arrow keys. */
const roMarkMenu = (attr, states, label, text) => uiMoreMenu(states.map(k => ({ attr: `${attr} data-state="${k}"`, label: RO_MARKS[k] })), label, { text, icon: 'check' });

function roItemRow(it, canMark, shared) {
  const own = it.reasons.filter(r => !shared.has(roShort(r)));
  const hostName = it.currentHost || it.host;
  const q = new URLSearchParams({ t: `host:${it.vcenterKey}:${hostName}`, from: it.startsAt, to: it.endsAt });
  const newR = it.newReasons || [];
  return `<tr data-ro-w="${it.wave}" data-ro-c="${esc(roCluster(it))}"><td data-label="Host">${canMark ? `<input type="checkbox" class="ro-pick" data-ro-pick="${it.id}" aria-label="Chọn host ${esc(it.host)}"> ` : ''}${uiEntityLink('host', hostName, it.vcenterKey)}<span class="muted-sub">${esc(it.cluster || 'Host đơn lẻ')}</span></td>
    <td data-label="Trạng thái">${roStatePill(roKey(it))}${it.stateReasons.map(r => `<span class="muted-sub">${esc(r)}</span>`).join('')}
      ${newR.length ? `<div class="ro-new"><span class="muted-sub">Lý do mới ngoài kế hoạch:</span>${roReasons(newR)}</div>` : ''}
      ${it.fwMeasuredAt ? `<span class="muted-sub">Firmware đo lúc ${esc(uiDateTime(it.fwMeasuredAt, 'short'))}</span>` : ''}</td>
    <td class="stack-actions" data-label="Thao tác"><div class="ro-ops"><a class="btn btn-ghost btn-sm" href="#/incidents/prechange?${esc(q)}">Kiểm tra trước</a>
      ${canMark ? roMarkMenu(`data-ro-mark="${it.id}"`, Object.keys(RO_MARKS).filter(k => k !== it.manualState), `Đánh dấu ${it.host}`, 'Đánh dấu…') : ''}</div></td>
    <td data-label="Giờ">${roSpan(it.startsAt, it.endsAt)}${it.maintWindowId ? `<span class="muted-sub">Đã có cửa sổ bảo trì</span>` : ''}</td>
    <td data-label="Đích, lý do riêng">${own.length ? roReasonTags(own) : ''}${it.targetText ? `<span class="muted-sub">Đích: ${esc(it.targetText)}</span>` : ''}</td></tr>`;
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
  return state === 'skipped' || state === 'overdue' ? uiTag(state === 'skipped' ? word : 'Quá giờ') : `<span class="pill ${lv || 'na'}"><span class="sr-only">${esc(word)}</span></span>`;
}
const RO_ORDER = ['failed', 'overdue', 'unconfirmed', 'pending', 'done', 'skipped'];
/* One cell = host counts per state (glyph + number); the host names live in the title / aria-label. */
function roCell(cell, w, c) {
  const word = (st) => RO_STATES[st][0];
  const label = RO_ORDER.map(st => [st, cell.filter(i => roKey(i) === st)]).filter(([, g]) => g.length).map(([st, g]) => ({ st, g }));
  const names = label.map(({ st, g }) => `${word(st)}: ${g.map(i => i.currentHost || i.host).join(', ')}`).join('; ');
  return `<button type="button" class="ro-cell" data-ro-wave="${w}" data-ro-cl="${esc(c)}" title="${esc(names)}" aria-label="${esc(names)}">${label.map(({ st, g }) => `<span class="ro-n">${roStateMark(st)}${uiNumber(g.length)}</span>`).join('')}</button>`;
}
function roGridHtml(its, byWave) {
  const now = new Date().toISOString(), waves = byWave.map(x => ({ ...x, night: roNight(x.from) }));
  const next = waves.find(x => x.from > now), live = waves.some(x => x.from <= now && now <= x.to);
  const tag = (x) => (x.from <= now && now <= x.to ? 'Đêm nay' : x === next && !live ? 'Đợt kế' : '');
  const clusters = [...new Map(its.map(i => [roCluster(i), i]))];      // [key, one of its hosts]
  const short = (x) => uiWorst('ok', ...x.g.flatMap(i => i.capacity || []).map(c => c.level).filter(l => l === 'bad' || l === 'crit'));
  const head = waves.map(x => `<th scope="col" class="${tag(x) ? 'ro-now' : ''}">Đợt ${x.w}${short(x) !== 'ok' ? ` <span class="pill ${short(x)}" title="Không đủ sức chứa"><span class="sr-only">Không đủ sức chứa</span></span>` : ''}<span class="muted-sub">${esc(x.night)}</span>${tag(x) ? `<span class="tag">${tag(x)}</span>` : ''}</th>`).join('');
  const rows = clusters.map(([c, one]) => `<tr><th scope="row">${esc(one.cluster || 'Host đơn lẻ')}<span class="muted-sub">${esc(uiVcName(one.vcenterKey))}</span></th>${waves.map(x => {
    const cell = x.g.filter(i => roCluster(i) === c);
    return `<td class="${tag(x) ? 'ro-now' : ''}">${cell.length ? roCell(cell, x.w, c) : ''}</td>`;
  }).join('')}</tr>`).join('');
  const done = its.filter(i => i.state === 'done').length, failed = its.filter(i => i.state === 'failed').length, late = its.filter(i => i.overdue).length;
  const sum = `${uiNumber(done)} / ${uiNumber(its.length)} host đã xong${next ? `; đợt kế: đêm ${next.night}, ${uiNumber(next.g.length)} host` : ''}.${failed ? ` ${uiNumber(failed)} host lỗi.` : ''}${late ? ` ${uiNumber(late)} host quá giờ, chưa xong: đánh dấu Bỏ qua / Lỗi, hoặc lập kế hoạch mới cho các host đó.` : ''}`;
  return `<div class="sp-h" role="heading" aria-level="4">Lịch theo đêm</div>
    <p class="muted-sub">Hàng là cluster, cột là đêm chạy theo đợt; mỗi ô là số host theo trạng thái đêm đó, bấm ô để xem các host đó.</p>
    <p>${esc(sum)}</p>
    <div class="table-scroll ro-gridwrap" role="region" tabindex="0" aria-label="Lịch nâng cấp theo cluster và đêm"><table class="data-table ro-grid"><thead><tr><th scope="col">Cluster</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="ro-legend">${Object.entries(RO_STATES).map(([k, [word]]) => `<span class="ro-leg">${roStateMark(k)}${k === 'skipped' || k === 'overdue' ? '' : esc(word)}</span>`).join('')}</p>`;
}

/* Waves a whole-wave mark would change: not yet in that state, and (skip / fail) not already confirmed done. */
const roMarkable = (items, state) => items.filter(i => i.manualState !== state && (state === 'planned' || i.state !== 'done'));
/* The wave to open first: running or next by time among those still waiting, else the first still waiting, else the first. */
function roNextWave(byWave, now = new Date().toISOString()) {
  const left = byWave.filter(x => x.g.some(i => i.state === 'pending'));
  return (left.find(x => x.to >= now) || left[0] || byWave[0] || {}).w;
}
function roStatsHtml(pr) {
  const part = (n, word, lv) => (n ? `<span>${lv ? uiLevelPill(lv) : ''} ${uiNumber(n)} ${word}</span>` : '');
  const late = pr.overdue ? `<span>${uiLevelPill('bad')} <button class="link-btn" type="button" data-ro-late>${uiNumber(pr.overdue)} quá giờ</button></span>` : '';
  return `<p class="ro-stats"><b>${uiNumber(pr.total)} host</b>${part(pr.failed, 'lỗi', 'bad')}${part(pr.unconfirmed, 'chưa xác nhận', 'warn')}${late}${part(pr.done, 'đã xong', 'ok')}${part(pr.pending - pr.overdue, 'đang chờ')}${part(pr.skipped, 'bỏ qua')}</p>`;
}

/* The wave to act on: the running / next one (tonight's), with its hosts and buttons. */
function roWaveHtml({ w, g: its, from, to }, canAct, open, tag) {
  const ahead = its.filter(i => i.manualState === 'planned' && i.state !== 'done' && Date.parse(i.endsAt) > Date.now());      // a window for a slot already over cannot be opened
  const planned = canAct && ahead.some(i => !i.maintWindowId);
  const over = canAct && !ahead.length && its.some(i => i.state === 'pending'), shared = roShared(its);
  const marks = canAct ? Object.keys(RO_MARKS).filter(k => roMarkable(its, k).length) : [];
  const done = its.filter(i => i.state === 'done').length;
  const check = canAct && ahead.length ? `<a class="btn btn-primary btn-sm" href="${esc(roCheckHref(ahead))}">Kiểm tra trước ${ahead.length > 1 ? `cả đợt (${uiNumber(ahead.length)} host)` : esc(ahead[0].currentHost || ahead[0].host)}</a>` : '';
  return `<details class="ro-wave-d" id="ro-wave-${w}" data-ro-wd="${w}"${open ? ' open' : ''}>
      <summary><b>Đợt ${w}</b>${tag ? ` ${uiTag(tag)}` : ''} <span class="muted-sub">${roSpan(from, to)} · ${uiNumber(done)} / ${uiNumber(its.length)} host xong</span></summary>
      ${roCapLine(its.flatMap(i => i.capacity || []))}${roReasonSum(its)}
      ${over ? `<p>${uiTag('Quá giờ')} Khung giờ đã qua nên không mở được cửa sổ bảo trì. Đánh dấu Bỏ qua / Lỗi, hoặc lập kế hoạch mới cho các host còn lại.</p>` : ''}
      ${canAct && ahead.length && !planned ? '<p class="muted-sub">Mọi host còn lại của đợt đã có cửa sổ bảo trì.</p>' : ''}
      ${check || planned || over || marks.length ? `<p class="ro-wave-ops">${check}${over ? '<button class="btn btn-primary btn-sm" type="button" data-ro-new><i data-lucide="plus"></i>Lập kế hoạch mới</button>' : ''}${planned ? `<button class="btn btn-${check ? 'secondary' : 'primary'} btn-sm" type="button" data-ro-window="${w}"><i data-lucide="wrench"></i>Mở cửa sổ bảo trì</button>` : ''}
        ${marks.length ? roMarkMenu(`data-ro-mark-wave="${w}"`, marks, `Đánh dấu cả đợt ${w}`, 'Đánh dấu cả đợt…') : ''}</p>` : ''}
      <div class="table-scroll table-full" role="region" tabindex="0" aria-label="Host của đợt ${w}"><table class="data-table table-stack table-stack-prose" data-fold="3"><thead><tr>
        <th>Host</th><th>Trạng thái</th><th>Thao tác</th><th>Giờ</th><th>Đích, lý do riêng</th></tr></thead>
        <tbody>${its.map(i => roItemRow(i, canAct, shared)).join('')}</tbody></table></div></details>`;
}

function roDetailHtml(d) {
  const p = d.plan, pr = d.progress, closed = p.status === 'closed', admin = uiCanEdit('change'), canAct = admin && !closed;
  const byWave = roWaves(d.items), opened = roState.openWaves[p.id] || (roState.openWaves[p.id] = new Set());
  const next = byWave.find(x => x.w === roNextWave(byWave)), now = new Date().toISOString();
  const tag = next && (next.from <= now && now <= next.to ? 'Đêm nay' : next.from > now ? 'Đợt kế' : 'Đang chờ');
  const tab = roState.tab === 'all' ? 'all' : 'next';
  const tabs = [['next', 'Đợt cần làm'], ['all', `Cả kế hoạch (${uiNumber(byWave.length)} đợt)`]];
  const body = tab === 'next'
    ? byWave.filter(x => x !== next && x.g.some(i => i.overdue)).map(x => roWaveHtml(x, canAct, true, 'Quá giờ')).join('') + (next ? roWaveHtml(next, canAct, true, tag) : uiEmpty('Kế hoạch chưa có host nào.'))
    : `${d.items.length ? roGridHtml(d.items, byWave) : ''}
    <div class="sp-h" role="heading" aria-level="4">Các đợt</div>${byWave.map(x => roWaveHtml(x, canAct, opened.has(x.w), '')).join('')}
    <details class="ro-wave-d"><summary><b>Các bước thực hiện</b></summary><ol class="ro-runbook">${d.runbook.map(s => `<li>${esc(s)}</li>`).join('')}</ol></details>${roNote(d.vlcmNote)}`;
  return `${uiDetailHead(esc(p.title), esc(`${RO_SCOPES[p.scope] || p.scope} · ${RO_STATUS[p.status] || p.status} · tạo ${uiDateTime(p.createdAt, 'short')}${p.createdBy ? ` bởi ${p.createdBy}` : ''}`))}
    ${uiDetailActions(`${uiMoreMenu([{ attr: 'data-ro-export="pdf"', label: 'PDF' }, { attr: 'data-ro-export="xlsx"', label: 'Excel' }], 'Xuất kế hoạch', { text: 'Xuất báo cáo', icon: 'file-text' })}
      ${uiMoreMenu([canAct && { attr: 'data-ro-close', label: 'Đóng kế hoạch' }, admin && { attr: 'data-ro-delete', label: 'Xoá kế hoạch', danger: true }], 'Thao tác với kế hoạch')}`)}
    ${canAct ? '<p class="muted-sub">Host tự chuyển “Đã xong” theo lần đồng bộ; chỉ đánh dấu Bỏ qua hoặc Lỗi. Tick vài host để đánh dấu riêng các host đó.</p>' : ''}
    <div class="ro-headrow"><div class="sim-tabbar" role="tablist" aria-label="Phần của kế hoạch">${tabs.map(([k, t]) => `<button class="sim-tab${k === tab ? ' active' : ''}" type="button" role="tab" aria-selected="${k === tab}" data-ro-tab="${k}">${t}</button>`).join('')}</div>${roStatsHtml(pr)}</div>
    ${body}`;
}

const roPlanName = (id) => { const p = roState.items.find(x => x.id === id); return p ? `kế hoạch “${p.title}”` : 'kế hoạch này'; };

/* ---------------- events: bound once on the mount ---------------- */
const roShowPlans = (show) => ['#roCard', '#roVerdict'].forEach(x => { const el = $(x); if (el) el.hidden = !show; });      // while a plan is being made the old ones are out of the way

async function roOpenForm() {
  const box = $('#roForm');
  box.innerHTML = await roFormHtml();
  roShowPlans(false);
  roState.preview = null;
  roState.parallel = {};
  roState.skipTaken = false;
  uiDateUpgrade(box);
  roSaveState();
  refreshIcons();
  box.scrollIntoView({ block: 'start' });
}

/* Mark one host or the markable hosts of a wave with one note; one call per host (no batch API). Undo restores each host's old
   state and note — not offered when the mark dropped a host's maintenance window, which undo would not bring back. */
async function roMark(items, state, btn) {
  const what = items.length === 1 ? items[0].host : `${uiNumber(items.length)} host`;
  const note = await uiPrompt(`Ghi chú cho trạng thái “${RO_MARKS[state]}” của ${what} (có thể để trống):${state !== 'planned' && items.some(it => it.maintWindowId) ? ' Cửa sổ bảo trì đã mở của host sẽ bị gỡ, không hoàn tác được.' : ''}`, '', { title: items.length === 1 ? 'Đánh dấu host' : 'Đánh dấu cả đợt', okLabel: `Đánh dấu ${RO_MARKS[state]}`, maxLength: 500 });
  if (note === null) return;
  const back = btn.dataset.roMark ? `[data-ro-mark="${btn.dataset.roMark}"]` : `[data-ro-mark-wave="${btn.dataset.roMarkWave}"]`;
  const done = [];
  let failed = null;
  for (const it of items) {
    try { await api.rollout.markItem(it.id, { body: { state, note } }); done.push(it); } catch (err) { failed = err; }
  }
  await roReload();
  document.querySelector(`#roDetail ${back}`)?.closest('.ui-more').querySelector('.ui-more-btn').focus();      // the menu of the same host / wave
  if (!done.length) { uiFail('Chưa đánh dấu được host nào', failed); return; }
  const undo = state === 'planned' || done.every(it => !it.maintWindowId) ? async () => {
    for (const it of done) await api.rollout.markItem(it.id, { body: { state: it.manualState, note: it.note || '' } });
    await roReload();
  } : undefined;
  uiToast(`Đã đánh dấu “${RO_MARKS[state]}” ${done.length === 1 ? done[0].host : `${uiNumber(done.length)} host`}.${failed ? ` ${uiNumber(items.length - done.length)} host lỗi: ${failed.message}` : ''}`, { undo });
}

/* Windows mute alerts: say which hosts and when first; "Hoàn tác" deletes exactly the windows made. */
async function roWindows(id, wave, btn) {
  const todo = (roState.detail ? roState.detail.det.items : []).filter(i => i.wave === wave && i.manualState === 'planned' && !i.maintWindowId && i.state !== 'done' && Date.parse(i.endsAt) > Date.now());
  if (!todo.length) { uiToast('Không có host nào của đợt cần mở cửa sổ: đã xong, đã có cửa sổ hoặc đã quá giờ.'); return; }
  btn.disabled = true;
  try {
    await uiRequire('sla');      // mwSlaMonths
    const months = mwSlaMonths(todo.map(i => [i.startsAt, i.endsAt]));
    const lines = todo.slice(0, 10).map(i => `${i.currentHost || i.host}: ${uiDateTime(i.startsAt, 'short')} → ${uiDateTime(i.endsAt, 'short')}`);
    if (todo.length > lines.length) lines.push(`và ${uiNumber(todo.length - lines.length)} host khác`);
    const short = [...new Set(todo.flatMap(i => i.capacity || []).filter(c => c.level === 'bad' || c.level === 'crit').map(c => c.text))];
    if (!(await uiConfirm(`${short.length ? `Đợt này không đủ sức chứa: ${short.join(' ')}\n\n` : ''}Mở cửa sổ bảo trì cho ${uiNumber(todo.length)} host của đợt ${wave}? Trong khung giờ này cảnh báo của các host được giữ im và không tính vào SLA.\n\n${lines.join('\n')}${months.length ? `\n\nĐã quá giờ bắt đầu: SLA tháng ${months.join(', ')} sẽ tính lại.` : ''}`,
      { okLabel: `Mở ${uiNumber(todo.length)} cửa sổ`, danger: false }))) { btn.disabled = false; return; }
    const r = await api.rollout.openWaveWindows(id, wave);
    const skip = [r.skippedPast ? `${uiNumber(r.skippedPast)} host đã quá giờ` : '', r.skippedDone ? `${uiNumber(r.skippedDone)} host đã xong` : '', r.noCi ? `${uiNumber(r.noCi)} host chưa có trong sổ CI` : ''].filter(Boolean);
    await roReload();
    document.querySelector(`#ro-wave-${wave} > summary`)?.focus({ preventScroll: true });
    uiToast(`Đã tạo ${uiNumber(r.created)} cửa sổ bảo trì, đã có sẵn ${uiNumber(r.existing)}${skip.length ? `; bỏ qua: ${skip.join(', ')}` : ''}.`,
      r.ids.length ? { undo: async () => {
        const left = (await Promise.allSettled(r.ids.map(w => api.sla.deleteWindow(w)))).filter(x => x.status === 'rejected').length;
        await roReload();
        if (left) throw new Error(`Còn ${uiNumber(left)} cửa sổ chưa gỡ được. Xem ở Cửa sổ bảo trì.`);
      } } : {});
  } catch (err) { btn.disabled = false; uiFail(`Chưa mở được cửa sổ bảo trì cho đợt ${wave}`, err, () => roWindows(id, wave, btn)); }
}

function roBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('submit', (e) => e.preventDefault());       // Enter in a box previews instead of reloading the page
  mount.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.matches('#roFields input:not([type=checkbox])')) { e.preventDefault(); roPreview(); } });
  mount.addEventListener('toggle', (e) => {
    const d = e.target.closest?.('[data-ro-wd]'), set = d && roState.openWaves[Number(roState.sel)];
    if (set) set[d.open ? 'add' : 'delete'](Number(d.dataset.roWd));
  }, true);
  mount.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !e.defaultPrevented && !uiPopOpen() && e.target.closest('#roFields')) { e.preventDefault(); $('[data-ro-cancel]').click(); }      // or the same key would close the discard question
  });
  mount.addEventListener('change', (e) => {
    const t = e.target;
    if (t.dataset.roPick) {      // the wave's mark menu says which hosts it now acts on
      const wave = t.closest('[data-ro-wd]'), n = wave.querySelectorAll('[data-ro-pick]:checked').length, btn = wave.querySelector('.ro-wave-ops .ui-more-btn');
      const label = n ? `Đánh dấu ${uiNumber(n)} host đã chọn…` : 'Đánh dấu cả đợt…';
      if (btn) { [...btn.childNodes].find(c => c.nodeType === 3 && c.textContent.trim()).textContent = label; btn.setAttribute('aria-label', label); }
      return;
    }
    if (t.id === 'roScope') $('#roLineBox').hidden = t.value === 'firmware';
    if (t.dataset.roPar) { roState.parallel[t.dataset.roPar] = Number(t.value); roPreview(); }
    else if (t.closest('#roFields')) roSaveState();
  });
  mount.addEventListener('input', (e) => { if (e.target.closest('#roFields')) roSaveState(); });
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
    const mark = hit('data-ro-mark') || hit('data-ro-mark-wave');
    if (mark) {
      const items = roState.detail ? roState.detail.det.items : [], state = mark.dataset.state;
      const picked = new Set([...(mark.closest('[data-ro-wd]')?.querySelectorAll('[data-ro-pick]:checked') || [])].map(x => Number(x.dataset.roPick)));
      const wave = items.filter(i => i.wave === Number(mark.dataset.roMarkWave) && (!picked.size || picked.has(i.id)));
      const hosts = mark.dataset.roMark ? items.filter(i => i.id === Number(mark.dataset.roMark)) : roMarkable(wave, state);
      if (hosts.length) roMark(hosts, state, mark); else uiToast(`Các host đã chọn không đánh dấu “${RO_MARKS[state]}” được.`);
      return;
    }
    if (hit('data-ro-tab')) {
      roState.tab = hit('data-ro-tab').dataset.roTab;
      uiSetHashParams({ tab: roState.tab === 'all' ? 'all' : '' });
      await roOpen(roState.sel, false);
      $(`[data-ro-tab="${roState.tab}"]`)?.focus();
      return;
    }
    if (hit('data-ro-wave')) {
      const b = hit('data-ro-wave'), rows = [...document.querySelectorAll(`tr[data-ro-w="${b.dataset.roWave}"]`)];
      const hits = rows.filter(r => r.dataset.roC === b.dataset.roCl), tr = hits[0];
      const wave = document.getElementById(`ro-wave-${b.dataset.roWave}`);
      if (wave) wave.open = true;
      (tr || wave)?.scrollIntoView({ block: 'nearest' });
      hits.forEach(r => { r.classList.add('ro-hit'); setTimeout(() => r.classList.remove('ro-hit'), 2000); });
      return;
    }
    if (hit('data-ro-late')) {
      const late = (roState.detail ? roState.detail.det.items : []).find(i => i.overdue), wave = late && document.getElementById(`ro-wave-${late.wave}`);
      uiGoToFold(wave);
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
      (fmt === 'pdf' ? api.rollout.reportPdf : api.rollout.reportXlsx).download(id, undefined, `ICO_Ke_hoach_nang_cap_${id}.${fmt}`).catch(err => uiFail('Chưa tải được báo cáo kế hoạch', err));
    }
    else if (hit('data-ro-new')) { if ($('#roForm').innerHTML) $('#roTitle').focus(); else roOpenForm(); }      // an open draft is kept
    else if (hit('data-ro-cancel')) { if (await uiMayLeave()) { uiClearUnsaved(); $('#roForm').innerHTML = ''; roShowPlans(true); $('[data-ro-new]')?.focus(); } }
    else if (hit('data-ro-skip')) { roState.skipTaken = true; roPreview(); }
    else if (hit('data-ro-unskip')) { roState.skipTaken = false; roPreview(); }
    else if (hit('data-ro-preview')) roPreview();
    else if (hit('data-ro-save')) {
      if (!roFormCheck()) return;
      const f = roReadForm(), btn = hit('data-ro-save');
      btn.disabled = true;
      try {
        const made = await api.rollout.createPlan({ body: { title: f.title, scope: f.scope, params: f.params } });
        $('#roForm').innerHTML = '';
        roShowPlans(true);
        roState.sel = String(made.id);
        uiSetHashParams({ id: roState.sel });
        await roReload('deep');
        uiToast(`Đã lưu kế hoạch ${f.title}.`);
      } catch (err) { $('#roMsg').innerHTML = uiNote(err.message, 'crit'); roSaveState(); }
    } else if (hit('data-ro-window')) {
      const btn = hit('data-ro-window');
      if (!btn.disabled) roWindows(id, Number(btn.dataset.roWindow), btn);
    } else if (hit('data-ro-close')) {
      if (await uiConfirm(`Đóng ${roPlanName(id)}? Sau khi đóng không đánh dấu hay mở cửa sổ bảo trì được nữa.`, { okLabel: 'Đóng kế hoạch' }))
        api.rollout.closePlan(id).then(() => roReload()).then(() => uiToast('Đã đóng kế hoạch.')).catch(err => uiFail('Chưa đóng được kế hoạch', err));
    } else if (hit('data-ro-delete')) {
      const det = roState.detail && roState.detail.det;
      const wins = new Set((det ? det.items : []).filter(i => i.maintWindowId && Date.parse(i.startsAt) > Date.now()).map(i => i.maintWindowId)).size;
      if (!await uiConfirm(`Xoá ${roPlanName(id)}${det ? ` (${uiNumber(det.items.length)} host) cùng ${uiNumber(wins)} cửa sổ bảo trì chưa bắt đầu của nó` : ' cùng các cửa sổ bảo trì chưa bắt đầu của nó'}? Không hoàn tác được.`, { okLabel: 'Xoá kế hoạch', danger: true })) return;
      try { await api.rollout.deletePlan(id); } catch (err) { uiFail('Chưa xoá được kế hoạch', err); return; }
      roState.sel = '';
      if (!uiSheetMode()) uiSetHashParams({ id: '' });      // a phone sheet closes in roRender (keep → history.back)
      await roReload('pick');
      uiToast('Đã xoá kế hoạch.');
    }
  });
}
