/* =========================================================
   Sự cố & thay đổi → Cửa sổ bảo trì (#/incidents/maintenance) + SLA hệ thống (#/incidents/sla).
   Số liệu từ maintenance, sla (events/sla.py) — SLA cũng hiện trong Hồ sơ hệ thống.
   ========================================================= */
const MW_SCOPE = { all: 'Toàn bộ hạ tầng', system: 'Một hệ thống', ci: 'Một đối tượng (host, máy chủ, datastore…)' };
const MW_STATE = { active: 'Đang bảo trì', planned: 'Sắp tới', done: 'Đã xong' };
const MW_REPEAT = { '': 'Không lặp', weekly: 'Hàng tuần', monthly: 'Hàng tháng' };
const SLA_CRIT = { 1: 'Rất quan trọng', 2: 'Quan trọng', 3: 'Trung bình', 4: 'Thấp' };

const mwSpan = (w) => `${uiDateTime(w.startsAt, 'short')} → ${uiDateTime(w.endsAt, 'short')}`;

/* One table row per window; the occurrences of a repeated window share one row showing the running / next one. */
function mwRowsHtml(items, canManage) {
  const groups = new Map();
  items.forEach(w => { const k = w.seriesId || w.id; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(w); });
  const del = (w, label) => `<button class="btn btn-ghost btn-sm" type="button" data-mw-del="${esc(w.id)}">${label}</button>`;
  const at = (w) => new Date(w.startsAt).getTime();
  // single windows only; a rollout window is changed on its plan, one closed for over 31 days is history (the API refuses both)
  const edit = (w) => !w.seriesId && !w.rollout && Date.parse(w.endsAt) > Date.now() - 31 * 864e5
    ? `<button class="btn btn-ghost btn-sm" type="button" data-mw-edit="${esc(w.id)}">Sửa</button> ` : '';
  const order = (w) => ({ active: 0, planned: 1, done: 2 })[w.state];
  const rows = [...groups.values()].map(list => {
    const occ = [...list].sort((a, b) => at(a) - at(b)), left = occ.filter(w => w.state !== 'done');
    return { occ, left, w: left[0] || occ[occ.length - 1] };
  }).sort((a, b) => order(a.w) - order(b.w) || (order(a.w) === 2 ? at(b.w) - at(a.w) : at(a.w) - at(b.w)));
  return applySort(rows, 'mw', ({ w }, k) => (k === 'title' ? w.title : k === 'start' ? at(w) : order(w))).map(({ occ, left, w }) => {
    const series = !!w.seriesId;
    const more = series ? `<details class="mw-series"><summary>${left.length ? `Còn ${uiNumber(left.length)} lần, đến ${esc(uiDateTime(left[left.length - 1].startsAt, 'date'))}` : `Đã xong ${uiNumber(occ.length)} lần`}</summary>
        <ul>${occ.map(o => `<li><span>${esc(mwSpan(o))}</span>${uiTag(MW_STATE[o.state])}${canManage ? `${del(o, 'Xoá')}<button class="btn btn-ghost btn-sm" type="button" data-mw-clone="${esc(o.id)}" aria-label="Nhân bản lần này">Nhân bản</button>` : ''}</li>`).join('')}</ul></details>` : '';
    const action = !series ? `${edit(w)}${del(w, 'Xoá')}`
      : occ.some(o => o.state === 'planned') ? `<button class="btn btn-ghost btn-sm" type="button" data-mw-series="${esc(w.id)}">Xoá các lần sắp tới</button>` : '';
    return `<tr><td><b>${esc(w.title)}</b>${w.note ? `<span class="muted-sub">${esc(w.note)}</span>` : ''}${w.createdBy ? `<span class="muted-sub">Người khai: ${esc(w.createdBy)}</span>` : ''}</td>
      <td data-label="Phạm vi"><span>${esc(MW_SCOPE[w.scope])}${w.scopeName ? `<span class="muted-sub">${esc(w.scopeName)}</span>` : ''}</span></td>
      <td data-label="Thời gian" data-fold-keep><span>${esc(mwSpan(w))}${more}</span></td>
      <td data-label="Trạng thái" data-fold-keep>${uiTag(MW_STATE[w.state])}</td>
      ${canManage ? `<td class="stack-actions">${action} <button class="btn btn-ghost btn-sm" type="button" data-mw-clone="${esc(w.id)}">Nhân bản</button></td>` : ''}</tr>`;
  }).join('');
}

/* Calendar of maintenance windows: weeks from the Monday of (today − 30 d) to the Sunday of (today + 30 d); a window touches a day when it overlaps [00:00, 24:00) local. */
const MW_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'], MW_SCOPE_WORD = { all: 'Toàn bộ', system: 'Hệ thống', ci: 'CI' };
function mwCalendarHtml(items) {
  const DAY = 864e5, day0 = (t) => { const d = new Date(t); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };
  const today = day0(Date.now()), lo = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 30), hi = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 31);
  const ws = items.map(w => ({ ...w, a: new Date(w.startsAt), b: new Date(w.endsAt) })).filter(w => w.a < hi && w.b > lo).sort((x, y) => x.a - y.a);
  if (!ws.length) return uiEmpty('Không có cửa sổ bảo trì nào trong 60 ngày quanh hôm nay.');
  const start = new Date(lo.getFullYear(), lo.getMonth(), lo.getDate() - ((lo.getDay() + 6) % 7));
  const weeks = [];
  for (let d = start; d < hi; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 7)) {
    const cells = Array.from({ length: 7 }, (_, i) => {
      const c = new Date(d.getFullYear(), d.getMonth(), d.getDate() + i), nx = new Date(c.getFullYear(), c.getMonth(), c.getDate() + 1);
      const hit = ws.filter(w => w.a < nx && w.b > c), isToday = +c === +today, out = c < lo || c >= hi;
      const dm = uiDateTime(c, 'date'), num = c.getDate() === 1 || (weeks.length === 0 && i === 0) ? dm.slice(0, 5) : dm.slice(0, 2);
      const names = hit.slice(0, 2).map(w => `<span class="mc-w" title="${esc(`${MW_SCOPE_WORD[w.scope]}${w.scopeName ? ` ${w.scopeName}` : ''}: ${w.title}, ${uiDateTime(w.startsAt, 'short')} → ${uiDateTime(w.endsAt, 'short')}`)}">${w.scope === 'all' ? `${uiTag('Toàn bộ')} ` : ''}${esc(w.title)}</span>`).join('');
      return `<td class="mc-d${isToday ? ' mc-today' : ''}${out ? ' mc-out' : ''}"><span class="mc-n">${num}</span>${isToday ? '<span class="tag mc-tag">Hôm nay</span>' : ''}${hit.length ? `<span class="mc-c"><b>${uiNumber(hit.length)}</b><span class="mc-u"> cửa sổ</span></span><span class="mc-names">${names}${hit.length > 2 ? `<span class="muted-sub">+${hit.length - 2}</span>` : ''}</span>` : ''}</td>`;
    });
    weeks.push(`<tr>${cells.join('')}</tr>`);
  }
  return `<p class="muted-sub">Mỗi ô là một ngày; số là cửa sổ bảo trì chạm ngày đó (30 ngày trước → 30 ngày tới).</p>
    <table class="data-table mc-cal"><thead><tr>${MW_DAYS.map(t => `<th scope="col">${t}</th>`).join('')}</tr></thead><tbody>${weeks.join('')}</tbody></table>`;
}

/* VN months ("12/2026") whose SLA a window that starts in the past rewrites: from its start to min(end, now). spans: [[startIso, endIso]]. */
function mwSlaMonths(spans, now = Date.now()) {
  const vn = (t) => new Date(t + 7 * 36e5).toISOString().slice(0, 7), out = new Set();
  for (const [a, b] of spans) {
    const from = Date.parse(a);
    if (!(from < now)) continue;
    for (let m = vn(from), last = vn(Math.max(from, Math.min(Date.parse(b), now) - 1)); m <= last;) {
      out.add(m);
      const [y, mm] = m.split('-').map(Number);
      m = new Date(Date.UTC(y, mm, 1)).toISOString().slice(0, 7);
    }
  }
  return [...out].sort().map(m => `${m.slice(5)}/${m.slice(0, 4)}`);
}

const mwSame = (x, y) => x.scope === 'all' || y.scope === 'all' || (x.scope === y.scope && x.scopeId === y.scopeId);
let mwItems = [];      // the listed windows, to warn about an overlap before saving

/* Page headline: what is muted now, what comes next, windows that overlap on the same scope. */
function mwVerdict(items, canManage) {
  const now = Date.now(), live = items.filter(w => Date.parse(w.endsAt) > now).sort((a, b) => Date.parse(a.startsAt) - Date.parse(b.startsAt));
  const active = live.filter(w => w.state === 'active'), soon = live.filter(w => w.state === 'planned' && Date.parse(w.startsAt) < now + 30 * 864e5);
  const clash = new Set();
  // sorted by start: stop at the first window that begins after i ends
  for (let i = 0; i < live.length; i++) for (let j = i + 1; j < live.length && Date.parse(live[j].startsAt) < Date.parse(live[i].endsAt); j++) if (mwSame(live[i], live[j])) { clash.add(live[i]); clash.add(live[j]); }
  const all = active.some(w => w.scope === 'all');
  const head = active.length ? `${uiNumber(active.length)} cửa sổ đang chạy: ${active[0].title}, đến ${uiDateTime(active[0].endsAt, 'short')}${all ? '; mọi cảnh báo đang bị giữ' : ''}`
    : soon.length ? `Không có cửa sổ đang chạy; ${uiNumber(soon.length)} cửa sổ trong 30 ngày tới, gần nhất ${soon[0].title} lúc ${uiDateTime(soon[0].startsAt, 'short')}`
      : 'Không có cửa sổ bảo trì đang chạy hay sắp tới trong 30 ngày';
  return uiVerdict(all || clash.size ? 'warn' : 'info', 'Cửa sổ bảo trì', `${head}${clash.size ? `; ${uiNumber(clash.size)} cửa sổ trùng giờ trên cùng phạm vi` : ''}.`, [], 'Kết luận cửa sổ bảo trì',
    canManage ? '<button class="btn btn-primary btn-sm" type="button" data-mw-new><i data-lucide="plus"></i>Khai cửa sổ</button>' : '');
}

/* CI search result → the text in the box (unique, shows the IP of a VM). */
const mwCiLabel = (c) => [c.name, MW_CI_TYPE[c.type] || c.type, c.vcenterKey ? uiVcName(c.vcenterKey) : '', c.type === 'vm' ? c.ip || 'IP chưa rõ' : c.ip, `#${c.id}`].filter(Boolean).join(' · ');
const MW_CI_TYPE = { vm: 'VM', hypervisor_host: 'Host', cluster: 'Cluster', datastore: 'Datastore', physical_server: 'Máy chủ', storage_array: 'Mảng storage', storage_volume: 'Volume', dc_asset: 'Thiết bị DC' };

/* The form: a new window, `w` (a single window) being edited, or a new one filled from `from` (Nhân bản). */
function mwFormHtml(systems, w, from) {
  const local = (offsetH) => uiLocalInput(new Date(Date.now() + offsetH * 3600e3).toISOString());
  const src = w || from, scope = src ? src.scope : 'system';
  // The list holds active systems only: without its own option the select would silently move the window to the first system.
  const own = scope === 'system' && src && !systems.some(s => s.id === src.scopeId) ? uiOption(String(src.scopeId), src.scopeName || `#${src.scopeId}`, String(src.scopeId)) : '';
  return `<section class="panel" data-guard><div class="panel-title" role="heading" aria-level="2">${w ? `Sửa cửa sổ: ${esc(w.title)}` : 'Khai cửa sổ bảo trì'}</div>
      <p class="panel-sub">Trong khung giờ này, cảnh báo của đối tượng trong phạm vi được giữ nguyên (không gửi mới, không báo “Đã hết”); sự cố vẫn ghi lại nhưng không tính vào SLA.</p>
      <form class="mw-form" id="mwForm" novalidate${w ? ' data-edit' : ''}>
        <label class="field"><span>Tên</span><input id="mwTitle" maxlength="255" required placeholder="Vd: nâng firmware" value="${esc(w ? w.title : from ? uiCloneName(from.title, 255) : '')}"></label>
        <label class="field"><span>Phạm vi</span><select id="mwScope">${Object.entries(MW_SCOPE).map(([k, t]) => uiOption(k, t, scope)).join('')}</select></label>
        <label class="field${scope === 'system' ? '' : ' hidden'}" id="mwSysF"><span>Hệ thống</span><select id="mwSys" data-field="scopeId"${scope === 'system' ? ' required' : ''}>${own}${systems.map(s => uiOption(String(s.id), `${s.code} — ${s.name}`, String(src && src.scope === 'system' ? src.scopeId : ''))).join('')}</select></label>
        <label class="field${scope === 'ci' ? '' : ' hidden'}" id="mwCiF"><span>Đối tượng</span><input id="mwCi" list="mwCiList" autocomplete="off" placeholder="Gõ tên hoặc IP"${scope === 'ci' ? ' required' : ''}
          value="${src && src.scope === 'ci' ? esc(`${src.scopeName || ''} · #${src.scopeId}`) : ''}"><datalist id="mwCiList"></datalist></label>
        <label class="field"><span>Bắt đầu</span><input id="mwStart" data-datetime required value="${w ? esc(uiLocalInput(w.startsAt)) : local(1)}"></label>
        <label class="field"><span>Kết thúc</span><input id="mwEnd" data-datetime required value="${w ? esc(uiLocalInput(w.endsAt)) : local(3)}"></label>
        <label class="field${w ? ' hidden' : ''}"><span>Lặp lại</span><select id="mwRepeat">${Object.entries(MW_REPEAT).map(([k, t]) => `<option value="${k}">${t}</option>`).join('')}</select></label>
        <label class="field hidden" id="mwUntilF"><span>Đến ngày</span><input id="mwUntil" data-date></label>
        <label class="field mw-note"><span>Ghi chú</span><input id="mwNote" maxlength="500" value="${esc(src ? src.note || '' : '')}"></label>
        <div class="mw-actions"><button class="btn btn-primary btn-sm" type="submit">${w ? 'Lưu thay đổi' : 'Lưu'}</button>
        <button class="btn btn-ghost btn-sm" type="button" data-mw-cancel>${w ? 'Huỷ sửa' : 'Đóng'}</button></div>
      </form><p class="src-result" id="mwMsg" role="status"></p></section>`;
}

/* The form is shown only while a window is being declared or edited: the schedule comes first. */
function mwCloseForm() {
  $('#mwFormBox').innerHTML = '';
  $('#mwHead [data-mw-new]')?.focus();
}

function mwDrawForm(systems, w, from) {
  const box = $('#mwFormBox');
  box.innerHTML = mwFormHtml(systems, w, from);
  uiDateUpgrade(box);
  const scope = $('#mwScope'), form = $('#mwForm'), ci = $('#mwCi');
  const src = w || from;
  ciPickWire(ci, src && src.scope === 'ci' ? [{ id: src.scopeId, label: ci.value }] : [],
    async (q) => (await api.sla.windowTargets({ query: { q } })).items.map(c => ({ id: c.id, label: mwCiLabel(c) })));
  scope.onchange = () => {
    $('#mwSysF').classList.toggle('hidden', scope.value !== 'system'); $('#mwCiF').classList.toggle('hidden', scope.value !== 'ci');
    $('#mwSys').required = scope.value === 'system'; ci.required = scope.value === 'ci';
    uiSetStatus($('#mwMsg'), '');
  };
  $('#mwRepeat').onchange = (e) => { $('#mwUntilF').classList.toggle('hidden', !e.target.value); $('#mwUntil').required = !!e.target.value; };
  // a date box keeps its events to itself: mark the draft by hand, after the panel guard has looked at the hidden carrier
  form.addEventListener('change', (e) => { if (e.target.matches('[data-date-on]')) queueMicrotask(() => uiPanelTouched(e.target)); });
  uiDateAfter($('#mwStart'), $('#mwEnd'));
  $('#mwEnd').setAttribute('data-min-msg', 'Kết thúc phải sau Bắt đầu: chọn giờ muộn hơn.');
  form.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !e.defaultPrevented && !uiPopOpen()) { e.preventDefault(); box.querySelector('[data-mw-cancel]').click(); } });
  box.querySelector('[data-mw-cancel]').onclick = async () => {
    if (!(await uiMayLeave())) return;
    uiClearUnsaved();
    mwCloseForm();
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    // equal times pass the box's `min`; an earlier end already says so itself (and leaves the carrier empty)
    if ($('#mwEnd').value && $('#mwEnd').value === $('#mwStart').value) $('#mwEnd-txt').setCustomValidity($('#mwEnd').getAttribute('data-min-msg'));
    if (!uiFormValid(form)) return;
    const body = { title: $('#mwTitle').value.trim(), scope: scope.value, note: $('#mwNote').value.trim(),
      startsAt: uiIsoFromLocal($('#mwStart').value), endsAt: uiIsoFromLocal($('#mwEnd').value),
      scopeId: scope.value === 'system' ? Number($('#mwSys').value) : scope.value === 'ci' ? Number(ci.dataset.id) : null };
    const repeat = $('#mwRepeat').value, btn = form.querySelector('[type="submit"]'), all = body.scope === 'all';
    if (repeat) Object.assign(body, { repeat, until: $('#mwUntil').value });
    const months = mwSlaMonths([[body.startsAt, body.endsAt], ...(w ? [[w.startsAt, w.endsAt]] : [])]);
    const clashOf = (spans) => mwItems.filter(x => x.id !== w?.id && x.state !== 'done' && mwSame(x, body)
      && spans.some(o => Date.parse(x.startsAt) < Date.parse(o.endsAt) && Date.parse(x.endsAt) > Date.parse(o.startsAt)));
    const clashText = (clash) => clash.length ? `\nTrùng giờ với ${uiNumber(clash.length)} cửa sổ cùng phạm vi, ví dụ "${clash[0].title}" (${mwSpan(clash[0])}).` : '';
    const clash = repeat ? [] : clashOf([body]), clashLine = clashText(clash);
    btn.disabled = true;
    try {
      if (repeat) {
        const plan = await api.sla.createWindow({ body: { ...body, dryRun: true } });
        const ok = await uiConfirm(`Tạo ${uiNumber(plan.count)} cửa sổ bảo trì "${body.title}".\nLần đầu: ${mwSpan(plan.occurrences[0])}\nLần cuối: ${mwSpan(plan.occurrences[plan.count - 1])}${all ? '\nPhạm vi Toàn bộ hạ tầng: mỗi lần sẽ tắt mọi cảnh báo trong khung giờ đó.' : ''}${clashText(clashOf(plan.occurrences))}`,
          { okLabel: `Tạo ${uiNumber(plan.count)} cửa sổ`, danger: all });
        if (!ok) return;
      } else if (all || months.length || clash.length) {
        const ok = await uiConfirm(`${w ? 'Lưu thay đổi của' : 'Tạo'} cửa sổ bảo trì "${body.title}" (${mwSpan(body)})?${all ? '\nPhạm vi Toàn bộ hạ tầng: mọi cảnh báo bị giữ trong khung giờ này.' : ''}${months.length ? `\nBắt đầu trong quá khứ: sẽ tính lại SLA tháng ${months.join(', ')}.` : ''}${clashLine}`,
          { okLabel: w ? 'Lưu thay đổi' : 'Tạo cửa sổ', danger: true });
        if (!ok) return;
      }
      const r = w ? await api.sla.updateWindow(w.id, { body }) : await api.sla.createWindow({ body });
      uiClearUnsaved();
      $('#mwFormBox').innerHTML = '';
      await mwReload(systems);
      $('#mwHead [data-mw-new]')?.focus({ preventScroll: true });
      uiToast(repeat ? `Đã tạo ${uiNumber(r.count)} cửa sổ bảo trì ${body.title}.` : `Đã ${w ? 'sửa' : 'lưu'} cửa sổ bảo trì ${body.title}.`,
        !w ? { undo: async () => { await api.sla.deleteWindow(r.id, { query: repeat ? { series: true } : {} }); await mwReload(systems); } } : {});
    } catch (err) { if (!uiFieldError(form, err)) uiSetStatus($('#mwMsg'), err.message, 'error'); }
    finally { btn.disabled = false; }
  };
  refreshIcons();
}

/* Headline, calendar and table; the form (and a half-typed draft) stays. */
async function mwReload(systems) {
  const head = $('#mwHead'), lists = $('#mwLists');
  if (!lists) return;
  let d;
  try { d = await api.sla.listWindows(); } catch (err) { lists.innerHTML = uiError(err.message); return; }
  mwItems = d.items;
  const rows = mwRowsHtml(d.items, d.canManage), byId = new Map(d.items.map(w => [String(w.id), w]));
  head.innerHTML = mwVerdict(d.items, d.canManage);
  const add = head.querySelector('[data-mw-new]');
  if (add) add.onclick = () => {
    if (!$('#mwForm')) mwDrawForm(systems);      // an open draft is kept
    $('#mwTitle').focus();
  };
  lists.innerHTML = `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Cửa sổ bảo trì (60 ngày qua và sắp tới) ${uiInfo('1) Bấm “Khai cửa sổ”, chọn phạm vi và khung giờ (có thể lặp); 2) trong giờ đó cảnh báo của phạm vi được giữ im và không tính vào SLA; 3) Sửa, Nhân bản hoặc Xoá ở mỗi dòng.', 'Cách dùng cửa sổ bảo trì')}</div>
      ${rows ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Cửa sổ bảo trì"><table class="data-table table-stack" data-fold="1" id="mwTable">
        <thead><tr><th data-key="title">Tên</th><th>Phạm vi</th><th data-key="start">Thời gian</th><th data-key="state">Trạng thái</th>${d.canManage ? '<th></th>' : ''}</tr></thead>
        <tbody>${rows}</tbody></table></div>` : uiEmpty(d.canManage ? 'Chưa có cửa sổ bảo trì nào. Bấm “Khai cửa sổ” trước khi bảo trì để cảnh báo được giữ im.' : 'Chưa có cửa sổ bảo trì nào.')}</section>
    ${d.items.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Lịch bảo trì</div>${mwCalendarHtml(d.items)}</section>` : ''}`;
  bindSortableHeaders('mwTable', 'mw', () => mwReload(systems));
  highlightSortHeaders('mwTable', 'mw');
  uiPhoneRows($('#mwTable'), 10);
  lists.querySelectorAll('[data-mw-clone]').forEach(b => {
    b.onclick = async () => {
      if (!(await uiMayLeave())) return;
      uiClearUnsaved();
      mwDrawForm(systems, null, byId.get(b.dataset.mwClone));
      uiSelectName($('#mwTitle'));
      $('#mwFormBox').scrollIntoView({ block: 'nearest' });
    };
  });
  lists.querySelectorAll('[data-mw-edit]').forEach(b => {
    b.onclick = async () => {
      if (!(await uiMayLeave())) return;
      mwDrawForm(systems, byId.get(b.dataset.mwEdit));
      $('#mwTitle').focus();
    };
  });
  lists.querySelectorAll('[data-mw-del]').forEach(b => {
    b.onclick = async () => {
      const w = byId.get(b.dataset.mwDel), months = mwSlaMonths([[w.startsAt, w.endsAt]]);
      if (!(await uiConfirm(`Xoá cửa sổ bảo trì "${w.title}" (${mwSpan(w)})? Cảnh báo trong khung giờ đó sẽ được xử lý như bình thường ở vòng sau.${months.length ? ` SLA tháng ${months.join(', ')} được tính lại.` : ''}${!w.seriesId && !w.rollout && w.state === 'planned' ? '' : ' Không hoàn tác được.'}`, { okLabel: 'Xoá cửa sổ' }))) return;
      b.disabled = true;
      try {
        await api.sla.deleteWindow(w.id);
        // undo = create it again: only what creating gives back exactly (single, not started, not from a rollout plan)
        const undo = !w.seriesId && !w.rollout && w.state === 'planned' ? async () => {
          await api.sla.createWindow({ body: { title: w.title, scope: w.scope, scopeId: w.scopeId, startsAt: w.startsAt, endsAt: w.endsAt, note: w.note } });
          await mwReload(systems);
        } : undefined;
        if ($('#mwForm[data-edit]') && !uiHasUnsaved()) $('#mwFormBox').innerHTML = '';      // the window being edited may be the deleted one
        await mwReload(systems);
        uiToast(`Đã xoá cửa sổ bảo trì ${w.title}.`, { undo });
      }
      catch (err) { b.disabled = false; uiFail(`Chưa xoá được cửa sổ bảo trì ${w.title}`, err); }
    };
  });
  lists.querySelectorAll('[data-mw-series]').forEach(b => {
    b.onclick = async () => {
      if (!(await uiConfirm('Xoá mọi lần chưa bắt đầu của chuỗi này? Lần đang diễn ra và đã qua được giữ lại. Không hoàn tác được.', { okLabel: 'Xoá các lần sắp tới' }))) return;
      b.disabled = true;
      try { const r = await api.sla.deleteWindow(b.dataset.mwSeries, { query: { series: 1 } }); await mwReload(systems); uiToast(`Đã xoá ${uiNumber(r.count)} lần sắp tới.`); }
      catch (err) { b.disabled = false; uiFail('Chưa xoá được các lần sắp tới', err); }
    };
  });
  refreshIcons();
}

async function renderMaintenanceView() {
  const mount = $('#maintMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d, systems = [];
  try {
    d = await api.sla.listWindows();
    if (d.canManage) systems = (await api.owners.listSystems({ query: { limit: 500 } })).items;
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  mount.innerHTML = '<div id="mwHead"></div><div id="mwFormBox"></div><div id="mwLists"></div>';
  await mwReload(systems);
}

/* The incidents behind a system's downtime, newest first. */
const slaIncLinks = (ids) => (ids.length ? `<span class="muted-sub">Sự cố ${[...ids].reverse().slice(0, 5).map(i => `<a class="inline-link" href="#/incidents?id=${encodeURIComponent(i)}">#${esc(i)}</a>`).join(' ')}${ids.length > 5 ? ` và ${uiNumber(ids.length - 5)} sự cố khác` : ''}</span>` : '');

/* Minutes a system may be down in the period (same denominator as availability() in events/sla.py): over only when the level says so, both are rounded. */
function slaBudget(r, d) {
  const allowed = (Date.parse(d.end) - Date.parse(d.start)) / 60000 * (100 - r.target) / 100;
  return { allowed, over: r.availability < r.target ? Math.max(0, r.downtimeMinutes - allowed) : 0 };
}
function slaDownCell(r, d) {
  if (d.noRecord) return uiNumber(r.downtimeMinutes);      // nothing recorded: an empty bar would read as proof
  const b = slaBudget(r, d);
  return `<div class="meter-cell"><span>${uiNumber(r.downtimeMinutes)} / ${uiNumber(b.allowed, b.allowed < 100 ? 1 : 0)}${b.over ? `<span class="muted-sub">vượt ${uiNumber(b.over, b.over < 100 ? 1 : 0)}</span>` : ''}</span>${uiMeter(r.downtimeMinutes, [b.allowed], Math.max(r.downtimeMinutes, b.allowed))}</div>`;
}

const slaState = { month: '' };
async function renderSlaView() {
  const mount = $('#slaMount');
  if (!mount) return;
  slaState.month = uiHashParams().get('month')?.match(/^\d{4}-\d{2}$/)?.[0] || '';
  mount.innerHTML = uiLoading();
  let d;
  try { d = await api.sla.slaReport({ query: { month: slaState.month || undefined } }); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const sorted = applySort(d.items, 'sla', (r, k) => (k === 'name' ? r.code : r[k] ?? ''));      // unsorted = the server's order: furthest under target first
  const short = d.dataDays < d.periodDays, have = `${uiNumber(d.dataDays)}/${uiNumber(d.periodDays)} ngày`;
  const rows = sorted.map(r => `<tr><td><b>${uiSystemLink(r.systemId, r.code)}</b> ${esc(r.name)}${slaIncLinks(r.incidentIds)}</td><td data-label="Mức quan trọng">${esc(r.criticality ? `${r.criticality} — ${SLA_CRIT[r.criticality] || ''}` : '—')}</td>
      <td class="num" data-label="Khả dụng" data-fold-keep>${esc(uiNumber(r.availability, 3))}\u00a0%</td><td class="num" data-label="Mục tiêu">${esc(uiNumber(r.target, 2))}\u00a0%</td><td data-label="Trạng thái" data-fold-keep>${uiLevelPill(r.level)}</td><td class="num" data-label="Có dữ liệu">${esc(have)}</td>
      <td class="num" data-label="Gián đoạn / cho phép (phút)" data-fold-keep>${slaDownCell(r, d)}</td><td class="num" data-label="Bảo trì (phút)">${esc(uiNumber(r.maintenanceMinutes))}</td></tr>`).join('');
  const now = new Date(Date.now() + 7 * 3600e3);
  const months = Array.from({ length: 12 }, (_, i) => { const t = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - i, 1)); return t.toISOString().slice(0, 7); });
  const breach = d.summary.breach, loose = (slaState.month || months[0]) === months[0] ? d.summary.outside : 0;      // "open now" says nothing about a past month
  const worst = d.items.find(r => r.availability < r.target);
  const verdict = uiVerdict(d.noData ? 'na' : !d.summary.systems ? 'info' : breach ? 'bad' : loose ? 'warn' : short ? 'info' : 'ok', `tháng ${d.month}`,
    `${d.noData ? 'Chưa tính SLA: ICO chưa ghi nhận sự kiện nào trong hoặc trước tháng này' : !d.summary.systems ? 'Chưa có hệ thống nào để tính SLA' : breach ? `${uiNumber(breach)} / ${uiNumber(d.summary.systems)} hệ thống dưới mục tiêu khả dụng${worst ? `, thấp nhất ${worst.code} ${worst.name}: ${uiNumber(worst.availability, 3)}\u00a0%` : ''}` : `Cả ${uiNumber(d.summary.systems)} hệ thống đạt mục tiêu khả dụng`}${short && !d.noData && d.summary.systems ? `, mới có dữ liệu ${have}` : ''}${loose ? `; nhưng ${uiNumber(loose)} sự cố VƯỢT NGƯỠNG đang mở chưa gắn hệ thống nên không tính vào SLA` : ''}.`,
    d.noRecord && !d.noData ? ['ICO chưa ghi nhận sự kiện nào: 100\u00a0% là chưa có dữ liệu gián đoạn, chưa phải bằng chứng'] : d.recordedFrom ? [`ICO ghi nhận sự kiện đầu tiên ngày ${uiDateTime(d.recordedFrom, 'short')}; phần tháng trước đó tính là không gián đoạn vì chưa có dữ liệu`] : [], 'Kết luận SLA',
    loose ? `<a class="inline-link" href="#/incidents?level=crit">Xem mọi sự cố VƯỢT NGƯỠNG đang mở</a>${navItemVisible('systems-unowned') ? ` · ${navLink('systems-unowned', 'inline-link', 'Gán hệ thống')}` : ''}` : '');
  mount.innerHTML = `${d.ownerScope ? uiNote(d.ownerScope) : ''}${verdict}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">SLA hệ thống — tháng ${esc(d.month)} ${uiInfo(`Gián đoạn = sự cố VƯỢT NGƯỠNG trên VM của hệ thống hoặc host / máy chủ / datastore bên dưới, trừ cửa sổ bảo trì. Phút cho phép = độ dài tháng (tháng này tính đến hiện tại) × (100 % − mục tiêu). Sự cố mức thấp hơn không trừ, nên một hệ thống có thể còn 100 % dù có sự cố khác. Mục tiêu theo mức quan trọng: ${Object.entries(d.targets).map(([k, v]) => `mức ${k} ${uiNumber(v, 2)}\u00a0%`).join(' · ')}.`, 'Cách tính SLA')}</div></div>
      <div class="panel-toolbar"><select data-commit id="slaMonth" aria-label="Tháng">${(slaState.month && !months.includes(slaState.month) ? [slaState.month, ...months] : months).map(m => `<option value="${m}"${m === (slaState.month || months[0]) ? ' selected' : ''}>${m.slice(5)}/${m.slice(0, 4)}</option>`).join('')}</select>
        ${uiXlsxButton('data-sla-xlsx', d.items.length)}</div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="SLA hệ thống"><table class="data-table table-stack" data-fold="1" id="slaTable">
        <thead><tr><th data-key="name">Hệ thống</th><th data-key="criticality">Mức quan trọng</th><th class="num" data-key="availability">Khả dụng</th><th class="num" data-key="target">Mục tiêu</th><th>Trạng thái</th><th class="num">Có dữ liệu</th><th class="num" data-key="downtimeMinutes">Gián đoạn / cho phép (phút)</th><th class="num" data-key="maintenanceMinutes">Bảo trì (phút)</th></tr></thead>
        <tbody>${rows || uiEmptyRow(8, d.noData ? 'Chưa có dữ liệu của tháng này.' : 'Chưa có hệ thống nào.')}</tbody></table></div></section>`;
  refreshIcons();
  bindSortableHeaders('slaTable', 'sla', renderSlaView);
  highlightSortHeaders('slaTable', 'sla');
  const xl = mount.querySelector('[data-sla-xlsx]');
  xl.onclick = () => uiExportList({ btn: xl, filename: `ICO_SLA_he_thong_${d.month}`, title: 'SLA hệ thống',
    cols: [{ key: 'system', label: 'Hệ thống' }, { key: 'criticality', label: 'Mức' }, { key: 'availability', label: 'Khả dụng (%)' }, { key: 'target', label: 'Mục tiêu (%)' },
      { key: 'level', label: 'Trạng thái' }, { key: 'downtime', label: 'Gián đoạn (phút)', fmt: 'int' }, { key: 'maintenance', label: 'Bảo trì (phút)', fmt: 'int' }],
    rows: d.items.map(r => ({ system: `${r.code} ${r.name}`, criticality: r.criticality ?? '', availability: r.availability, target: r.target,
      level: uiLevelText(r.level), downtime: r.downtimeMinutes, maintenance: r.maintenanceMinutes })),
    notes: [['Tháng', d.month], ['Có dữ liệu', have], ...(d.recordedFrom ? [['Có dữ liệu từ', uiDateTime(d.recordedFrom, 'short')]] : []), ...(d.noRecord ? [['Lưu ý', 'ICO chưa ghi nhận sự kiện nào: 100 % chưa phải bằng chứng']] : [])] });
  $('#slaMonth').onchange = (e) => { uiSetHashParams({ month: e.target.value === months[0] ? '' : e.target.value }); renderSlaView(); };
}

/* ---------- Trang chủ → KPI 12 tháng (#/home/kpi): kpi.py ---------- */
function kpiFmt(v, unit) {
  if (v == null) return '—';
  if (unit === 'đ') return uiMoney(v);
  return `${uiNumber(v)}${unit ? ' ' + unit : ''}`;
}

/* The page each figure comes from. */
const KPI_PAGE = { backupCoveragePct: 'bk-coverage', ownerCoveragePct: 'systems-unowned', sophosCoveragePct: 'infra-endpoint', completePct: 'assets-xcheck',
  patchedPct: 'infra-lifecycle', firmwarePct: 'hardware', xcheckOpen: 'assets-xcheck', incidentsOpen: 'incidents', reclaimSaving: 'systems-reclaim' };

/* What each figure counts (kpi.py), for the ⓘ beside its name. */
const KPI_INFO = { backupCoveragePct: 'VM đang bật có ít nhất một client backup bảo vệ, trên tổng VM đang bật.',
  ownerCoveragePct: 'VM đang bật thuộc một hệ thống đã khai email owner, trên tổng VM đang bật.', sophosCoveragePct: 'VM đang bật có agent Sophos, trên tổng VM đang bật.',
  completePct: 'Thiết bị có đủ ba nguồn: thấy đang chạy, có trong sổ thiết bị, có bảo hành. Xem Đối soát dữ liệu.',
  patchedPct: 'Host ESXi và vCenter đã cài bản vá cho mọi VMSA đã khai, trên tổng host và vCenter.', firmwarePct: 'Linh kiện Dell (OME) có firmware đạt baseline, trên số linh kiện có đánh giá.',
  xcheckOpen: 'Phát hiện đối soát chưa đóng, không tính mức thông tin.', incidentsOpen: 'Sự cố chưa đóng, gồm cả sự cố đã có người nhận.',
  reclaimSaving: 'Tiền một tháng có thể bớt nếu làm hết đề xuất dọn rác. Trống khi chưa khai đơn giá showback.' };

/* What a tile draws of one figure (pure): the 12 months with an unrecorded head left out (zeroUnknown: 0 before the first incident is "not recorded"), and
   their lowest / highest; null under 2 recorded months. */
function kpiLine(vals, zeroUnknown) {
  const first = zeroUnknown ? vals.findIndex(Boolean) : 0;
  const shown = vals.map((v, i) => (v == null || first < 0 || i < first ? null : v)), xs = shown.filter(v => v != null);
  return xs.length < 2 ? null : { shown, lo: Math.min(...xs), hi: Math.max(...xs) };
}

async function renderKpiView() {
  const mount = $('#kpiMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d;
  try { d = await api.sla.kpiHistory(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const mlabel = (m) => `${m.slice(5)}/${m.slice(2, 4)}`;
  const trend = (vals, better) => {
    const xs = vals.filter(v => v != null);
    if (xs.length < 2) return '';
    const up = xs[xs.length - 1] > xs[0], same = xs[xs.length - 1] === xs[0];
    return same ? uiTag('không đổi') : uiTag(`${up ? '↗ tăng' : '↘ giảm'}, ${up === better ? 'tốt lên' : 'xấu đi'}`);
  };
  // "Hiện tại" of a recorded figure is its last daily record (the month is all the API tells); SLA / change / incident figures are computed on request
  const recorded = (vals) => { const i = vals.findLastIndex(v => v != null); return i < 0 ? '' : `ghi trong ${mlabel(d.months[i])}`; };
  const rows = [
    ...Object.entries(d.labels).map(([k, l]) => ({ label: l.label, unit: l.unit, vals: d.series[k], now: d.current[k], at: recorded(d.series[k]), better: l.higherIsBetter, page: KPI_PAGE[k], info: KPI_INFO[k] })),
    { label: '% hệ thống đạt SLA', page: 'sla', unit: '%', info: 'Hệ thống đạt mục tiêu khả dụng theo mức quan trọng trong tháng.', vals: d.slaOnTargetPct, now: d.slaOnTargetPct[d.slaOnTargetPct.length - 1], better: true },
    { label: 'Thay đổi có sự cố sau (24 giờ)', page: 'changes', unit: '%', info: 'Thay đổi có sự cố trên cùng đối tượng trong 24 giờ sau đó, trên tổng thay đổi trong tháng.', vals: d.changeFailPct, now: d.changeFailPct[d.changeFailPct.length - 1], better: false },
    { label: 'Số sự cố', zeroUnknown: true, page: 'incidents', unit: '', info: 'Sự cố mở trong tháng.', vals: d.incidents, now: d.incidents[d.incidents.length - 1], better: false },
    { label: 'Thời gian nhận việc (phút)', page: 'incidents', info: 'MTTA: trung bình từ lúc sự cố mở đến lúc có người nhận.', unit: '', vals: d.mttaMin, now: d.mttaMin[d.mttaMin.length - 1], better: false },
    { label: 'Thời gian xử lý (phút)', page: 'incidents', info: 'MTTR: trung bình từ lúc sự cố mở đến lúc đóng.', unit: '', vals: d.mttrMin, now: d.mttrMin[d.mttrMin.length - 1], better: false },
  ];
  rows.forEach(r => { r.line = kpiLine(r.vals, r.zeroUnknown); });
  rows.forEach(r => { r.at ??= r.now == null ? '' : `tháng ${mlabel(d.months[d.months.length - 1])}, tính lúc mở trang`; });
  const have = Math.max(0, ...Object.values(d.series).map(v => v.filter(x => x != null).length));    // months with a recorded KPI (SLA / incident rows are rebuilt from the incident store)
  const name = (r) => `${r.page && navItemVisible(r.page) ? navLink(r.page, 'link-btn kpi-name', r.label) : esc(r.label)}${r.info ? uiInfo(r.info, r.label) : ''}`;
  // no targets are decided: the only judgement is against the previous month; what got worse comes first
  rows.forEach(r => {
    const prev = r.zeroUnknown && !r.vals.slice(0, -1).some(Boolean) ? null : r.vals[r.vals.length - 2];
    r.prev = prev ?? null;
    r.worse = prev != null && r.now != null && (r.better ? r.now < prev : r.now > prev) ? Math.abs(r.now - prev) / (Math.abs(prev) || 1) : 0;
  });
  // not met comes first too: the only target that exists is SLA (every system on target)
  rows.forEach(r => { r.miss = r.page === 'sla' && r.now != null && r.now < 100; });
  rows.sort((a, b) => b.miss - a.miss || b.worse - a.worse);
  const worse = rows.filter(r => r.worse), compared = rows.filter(r => r.prev != null && r.now != null).length, last = d.months.length > 1 ? mlabel(d.months[d.months.length - 2]) : '';
  const change = (r) => `${r.label}: ${kpiFmt(r.prev, r.unit)} → ${kpiFmt(r.now, r.unit)}`;
  // without history: lead with the lowest coverage figures of now (no target is invented)
  const young = !compared || have <= 1;
  const coverage = rows.filter(r => r.unit === '%' && r.better && r.now != null).sort((a, b) => a.now - b.now);
  if (young) rows.sort((a, b) => b.miss - a.miss || (coverage.includes(b) - coverage.includes(a)) || (coverage.indexOf(a) - coverage.indexOf(b)));
  const verdict = young ? uiVerdict('info', 'chưa có số tháng trước để so xu hướng', coverage.length
    ? `Thấp nhất hiện tại: ${coverage.slice(0, 2).map(r => `${r.label} ${kpiFmt(r.now, r.unit)}`).join('; ')}.` : 'Chưa có số của tháng trước để so sánh, chưa kết luận được xu hướng.', [], 'Kết luận KPI')
    : uiVerdict(worse.length ? 'warn' : 'info', `so với tháng ${last}`,
      worse.length ? `${uiNumber(worse.length)} chỉ số xấu đi so với tháng ${last}, nhiều nhất ${change(worse[0])}.` : `Không chỉ số nào xấu đi so với tháng ${last}.`,
      worse.slice(1).map(change), 'Kết luận KPI');
  const worseTag = (r) => `${r.miss ? ` ${uiTag('chưa đạt')}` : ''}${r.worse ? ` ${uiTag(`xấu đi, trước ${kpiFmt(r.prev, r.unit)}`)}` : ''}`;
  const now = (r) => `<b>${esc(kpiFmt(r.now, r.unit))}</b>${r.at && have > 1 ? `<span class="muted-sub">${esc(r.at)}</span>` : ''}`;
  const num = (v) => ` data-v="${v ?? ''}"`;
  // one table per unit: percentages, counts, money and minutes do not share a column
  const unitOf = (r) => (r.unit === '%' ? 'Tỷ lệ' : r.unit === 'đ' ? 'Tiền' : /\(phút\)/.test(r.label) ? 'Thời gian' : 'Số lượng');
  const table = (rows) => have <= 1 ? `<table class="data-table kpi-now" data-ui-sort><thead><tr><th>Chỉ số</th><th class="num">Hiện tại</th></tr></thead>
      <tbody>${rows.map(r => `<tr><td>${name(r)}${worseTag(r)}</td><td class="num"${num(r.now)}>${now(r)}</td></tr>`).join('')}</tbody></table>` : `<div class="table-scroll" role="region" tabindex="0" aria-label="KPI 12 tháng"><table class="data-table kpi-table kpi-now" data-ui-sort>
      <thead><tr><th>Chỉ số</th><th class="num">Hiện tại</th><th class="kpi-m" data-nosort>Xu hướng</th>${d.months.map(m => `<th class="num kpi-m">${esc(mlabel(m))}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(r => `<tr><td>${name(r)}${worseTag(r)}</td><td class="num"${num(r.now)}>${now(r)}</td><td class="kpi-m">${uiSpark(r.line?.shown, { label: r.label, unit: r.unit })} ${r.line ? trend(r.line.shown, r.better) : ''}</td>
        ${r.vals.map(v => `<td class="num kpi-m"${num(v)}>${esc(kpiFmt(v, r.unit))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const tile = (r) => {
    const l = r.line;
    return `<li class="kpi-tile"><div class="kpi-tile-h">${name(r)}${worseTag(r)}</div><div class="kpi-tile-v">${now(r)}</div>
      ${l ? `${uiSpark(l.shown, { label: r.label, unit: r.unit, w: 240, h: 48 })}<span class="muted-sub">${l.lo === l.hi ? `không đổi ${esc(kpiFmt(l.lo, r.unit))}` : `thấp nhất ${esc(kpiFmt(l.lo, r.unit))} · cao nhất ${esc(kpiFmt(l.hi, r.unit))}`}</span>`
        : '<span class="muted-sub">Chưa đủ 2 tháng có số để vẽ.</span>'}</li>`;
  };
  const body = ['Tỷ lệ', 'Số lượng', 'Tiền', 'Thời gian'].map(u => [u, rows.filter(r => unitOf(r) === u)]).filter(([, list]) => list.length)
    .map(([u, list]) => `<h3 class="sp-h">${u}</h3>${have <= 1 ? table(list)
      : `<ul class="kpi-tiles">${list.map(tile).join('')}</ul><details class="chart-table"><summary>Xem bảng<span class="sr-only"> ${u}</span></summary>${table(list)}</details>`}`).join('');
  mount.innerHTML = `${verdict}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">KPI hạ tầng 12 tháng</div>
      ${have <= 1 ? `<p class="panel-sub">Xu hướng cần ít nhất 2 tháng số ghi mỗi ngày; hiện có ${have}.</p>` : `<p class="panel-sub">Đường: ${esc(mlabel(d.months[0]))} đến ${esc(mlabel(d.months[d.months.length - 1]))}. Trục của mỗi ô tự co theo số của ô đó.</p>`}</div></div>
    ${body}
    <p class="muted-sub">Tỷ lệ là số của chính tính năng đó, ghi mỗi ngày một lần từ khi bật; MTTA / MTTR / SLA tính lại từ kho sự cố (giữ 13 tháng).</p></section>`;
}
