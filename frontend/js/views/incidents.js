/* =========================================================
   Vận hành → Sự cố (ICO v2 G5): incidents from the event store, list → detail (timeline + nhận / giao / đóng),
   monthly MTTA / MTTR, top CIs. Owner filter added by apiRequest. Data: incidents*, ci/<id>/timeline.
   ========================================================= */
const INC_DEFAULT = { status: 'active', level: '', source: '', days: '' };
const incState = { ...INC_DEFAULT, q: '', sort: '', all: [], sel: '', stats: null, rows: new Map(), open: new Set(), tl30: null, picked: new Set() };   // open: unfolded "same problem" groups; stats: 6 months; tl30: 30-day timeline data {at, inc, chg} — both independent of the list filters
// Workflow state of an incident (not a health level: the level glyph carries that) → plain text / neutral tag.
const INC_STATUS = { open: 'Đang mở', acked: 'Đã nhận', resolved: 'Đã đóng' };
// "Đang mở" splits in two: nobody took it, or it was given to someone who has not picked it up yet.
const INC_WAITING = 'Đã giao, chờ nhận';
const INC_VIEWS = [['active', 'Chưa đóng'], ['open', 'Chưa ai nhận'], ['assigned', INC_WAITING], ['acked', INC_STATUS.acked], ['resolved', INC_STATUS.resolved], ['', 'Tất cả']];
const incWaiting = (i) => i.status === 'open' && !!i.assignee;
const incStatusText = (i) => (incWaiting(i) ? INC_WAITING : INC_STATUS[i.status] || i.status);
// Age filter: one list for the <select> options and the export note.
const INC_DAYS = [['1', '24 giờ qua'], ['7', '7 ngày qua'], ['30', '30 ngày qua'], ['90', '90 ngày qua']];
const incDaysText = (v) => (INC_DAYS.find(([k]) => k === v) || [])[1];
const INC_TRANSITION = { open: 'Mở', worse: 'Nặng hơn', better: 'Nhẹ hơn', clear: 'Hết', ip_on: 'Nhận IP', ip_off: 'Thôi giữ IP', place: 'Đặt vào tủ', move: 'Dời tủ', unplace: 'Gỡ khỏi tủ' };

/* Minutes → "1 giờ 30 phút" / "45 phút" / "chưa có". */
const incDuration = (min) => (min === null || min === undefined ? 'chưa có' : uiDuration(min * 6e4));

/* Order inside a level: what a host / hardware failure takes down comes before a backup job or an expiring certificate. A ranking
   only (no level changes); sources not listed here sit last. */
const INC_IMPACT = { vcenter: 0, health: 1, hardware: 1, alarm: 1, storage: 1, datastore: 1, flex: 2, capacity: 2, guestdisk: 2, contention: 2, backup: 2 };
const INC_SORTS = [['', 'Ảnh hưởng, rồi chờ lâu'], ['old', 'Mở lâu nhất'], ['new', 'Mới mở nhất']];
const incRank = (i) => INC_IMPACT[i.source] ?? 3;
const incCmp = (sort) => (a, b) => uiLevelCmp(a.level, b.level)
  || (sort === 'new' ? b.openedAt.localeCompare(a.openedAt)
    : (sort === 'old' ? 0 : incRank(a) - incRank(b) || (a.status === 'open' ? 0 : 1) - (b.status === 'open' ? 0 : 1)) || a.openedAt.localeCompare(b.openedAt));

/* The listed incidents (ordered like the list) as an Excel sheet. */
async function incExport(btn) {
  const { ordered, sources, truncated } = incState.list;
  await uiExportList({ btn, filename: 'ICO_Su_co', title: 'Danh sách sự cố',
    cols: [{ key: 'id', label: 'Mã', fmt: 'int' }, { key: 'title', label: 'Sự cố' }, { key: 'level', label: 'Mức' }, { key: 'status', label: 'Trạng thái' }, { key: 'source', label: 'Nguồn' },
      { key: 'openedAt', label: 'Mở lúc' }, { key: 'events', label: 'Số sự kiện', fmt: 'int' }, { key: 'assignee', label: 'Người xử lý' }, { key: 'ticket', label: 'Phiếu' },
      { key: 'ci', label: 'Đối tượng' }, { key: 'ip', label: 'IP' }, { key: 'flapping', label: 'Chập chờn' }],
    rows: ordered.map(i => ({ id: i.id, title: i.title, level: uiLevelText(i.level), status: incStatusText(i), source: i.sourceLabel, openedAt: uiDateTime(i.openedAt, 'full'),
      events: i.eventCount, assignee: i.assigneeName || i.assignee || '', ticket: i.ticketRef || '', ci: i.ci ? i.ci.name : '', ip: i.ci && i.ci.ip || '', flapping: i.flapping ? 'Có' : '' })),
    notes: [['Trạng thái', (INC_VIEWS.find(([v]) => v === incState.status) || [])[1] || 'Tất cả'],
      ['Mức', uiLevelText(incState.level)], ['Nguồn', incState.source && (sources.find(s => s.key === incState.source) || {}).label],
      ['Mở trong', incDaysText(incState.days)], ['Tìm', incState.q.trim()], truncated && ['Giới hạn', `Chỉ gồm ${fmtInt(ordered.length)} sự cố mới nhất.`]] });
}

function incCi(ci) {
  if (!ci) return '<span class="muted-sub">Không gắn CI</span>';
  return `<a href="#/entity?type=ci&id=${encodeURIComponent(ci.id)}">${esc(ci.name)}</a>${ci.ip ? ` <span class="muted-sub sr-inline">(${esc(ci.ip)})</span>` : ''}`;
}

async function renderIncidentsView() {
  const mount = $('#incidentsMount');
  if (!mount) return;
  incBind(mount);
  const hp = uiHashParams(), id = hp.get('id');
  for (const k of Object.keys(INC_DEFAULT)) if (hp.has(k)) incState[k] = hp.get(k) === 'all' ? '' : hp.get(k);     // filters live in the URL: ?status= (all = tất cả) &level=&source=&days=
  incState.q = hp.get('q') || '';
  incState.sort = INC_SORTS.some(([v]) => v === hp.get('sort')) ? hp.get('sort') : '';
  if (id) incState.sel = id;             // deep link (inbox "Sự cố #N"): open that incident in the detail pane
  const keep = uiSheetKeep(mount);
  mount.innerHTML = uiLoading();
  try {
    const p = new URLSearchParams(Object.keys(INC_DEFAULT).map(k => [k, k === 'status' && incState[k] === 'assigned' ? 'open' : incState[k]]).filter(([, v]) => v));
    const fresh = incState.tl30 && Date.now() - incState.tl30.at < 6e4;     // changing a filter does not reload the 30-day timeline
    // the headline speaks for every open incident: a filter must never turn it into AN TOÀN
    const filtered = Object.keys(INC_DEFAULT).some(k => incState[k] !== INC_DEFAULT[k]);
    const [list, openList, stats, tl30, muted] = await Promise.all([api.incidents.incidents({ query: p }),
      filtered ? api.incidents.incidents({ query: { status: 'active' } }) : null, incState.stats || api.incidents.incidentStats({ query: { months: 6 } }),
      fresh ? incState.tl30 : Promise.all([api.incidents.incidents({ query: { days: 30 } }), api.changes.changeLog({ query: { days: 30 } })])
        .then(([inc, chg]) => ({ at: Date.now(), inc, chg })).catch(() => null),   // the timeline is optional
      // a window over the whole infrastructure holds every alert: the headline must say so (optional, the page works without it)
      featureOn('sla') ? api.sla.listWindows().then(d => d.items.filter(w => w.state === 'active' && w.scope === 'all')).catch(() => []) : []]);
    incState.muted = muted;
    const open = openList || { items: list.items, truncated: list.truncated };
    incState.stats = stats;
    incState.tl30 = tl30;
    if (incState.status === 'open' || incState.status === 'assigned') list.items = list.items.filter(i => incWaiting(i) === (incState.status === 'assigned'));
    incState.all = [...list.items].sort(incCmp(incState.sort));
    const ordered = incState.all.filter(incMatches);
    incState.picked = new Set(incOpen(ordered).filter(x => incState.picked.has(x)));      // a filter or someone else's close takes a row off the selection
    incState.rows = new Map(incState.all.map(i => [String(i.id), i]));
    incState.list = { ordered, sources: list.sources, truncated: list.truncated };
    if (!id && !ordered.some(i => String(i.id) === String(incState.sel))) incState.sel = ordered.length ? String(ordered[0].id) : '';
    const panel = incTimelinePanelHtml(tl30);
    // emptied by the filters: how many there are without them ("0 / N")
    const total = !ordered.length && (filtered || incState.q.trim()) ? stats.open : 0;
    mount.innerHTML = incListHtml(list, open, ordered, stats, total) + panel.html;
    const tl = mount.querySelector('#incTimeline');
    if (tl) uiTimelineDraw(tl, ['Sự cố', 'Thay đổi'], panel.pts, { bucket: 864e5 });
    refreshIcons();
    keep();
    uiPhoneRows($('#incList'));
    if (incState.sel) incSelect(incState.sel, false, !!id);
  } catch (err) { mount.innerHTML = uiError(err.message); keep(); }      // nothing left to show: the open sheet's history entry closes
}

/* Right of the verdict sentence: how fast incidents are handled this month and where they cluster (the tables below
   carry the detail). Nothing to say → no points, the band keeps one column. */
function incVerdictPoints(stats, ranked) {
  const m = stats.byMonth[stats.byMonth.length - 1], top = ranked && stats.topCis[0];
  // an average over a handful of picked-up incidents says so
  const speed = [m && m.mttaMin != null ? `MTTA ${incDuration(m.mttaMin)} (${fmtInt(m.acked)} / ${fmtInt(m.incidents)} đã nhận)` : '', m && m.mttrMin != null ? `MTTR ${incDuration(m.mttrMin)}` : ''].filter(Boolean);
  return [m && m.incidents ? `Tháng ${m.key.split('-').reverse().join('/')}: ${fmtInt(m.incidents)} sự cố${speed.length ? `, ${speed.join(', ')}` : ''}` : '',
    top ? `Nhiều sự cố nhất: ${top.ci.name} (${fmtInt(top.incidents)})` : ''].filter(Boolean);
}

/* Rows of the list, like the inbox: grouped by level, one line of facts, the object only when the incident has one. Inside a level,
   3 rows or more with the same problem (sig, from events/assist.signature), source, status and assignee show as the first row +
   "Xem thêm N đối tượng cùng lỗi"; a flapping one always has its own row. Display only: counts and Excel keep every incident. */
const INC_SAME = 3;
const INC_BULK_MAX = 200;      // same cap as the API
const incSameKey = (i) => (i.flapping || !i.sig ? `#${i.id}` : [i.level, i.source, i.status, i.assignee || '', i.sig].join('|'));

function incRowHtml(i) {
  const id = String(i.id), pick = i.status !== 'resolved' && uiCanEdit('incidents');      // ticked rows can be picked up (the open ones) or closed
  return `<li class="hm-row${pick ? ' has-pick' : ''}" role="option" id="inc-${esc(String(i.id))}" data-inc="${esc(String(i.id))}" aria-selected="${String(i.id) === String(incState.sel)}">
        <span class="hm-lv lv-${esc(i.level)}" aria-hidden="true"></span>${pick ? `<input type="checkbox" class="hm-pick" tabindex="-1" data-inc-pick="${esc(id)}" aria-label="Chọn sự cố #${esc(id)}: ${esc(homeCleanTitle(i.title))}"${incState.picked.has(id) ? ' checked' : ''}>` : ''}
        <span class="hm-t">${esc(homeCleanTitle(i.title))}</span>
        <span class="hm-r">${i.status !== 'open' || i.assignee ? `<b>${esc(incStatusText(i))}</b>` : ''}${esc(uiDateTime(i.openedAt, 'short'))}</span>
        <span class="hm-m">${i.status === 'resolved' && i.activeFaults ? `${uiTag('Lỗi vẫn còn')} ` : ''}#${esc(String(i.id))} · ${esc(i.sourceLabel)} · ${esc(fmtInt(i.eventCount))} sự kiện${i.assignee ? ` · ${esc(i.assigneeName || i.assignee)}` : ''}${i.ticketRef ? ` · phiếu ${esc(i.ticketRef)}` : ''}${i.ci ? ` · ${esc(i.ci.name)}${i.ci.ip ? ` (${esc(i.ci.ip)})` : ''}${i.ci.vcenterKey ? ` · ${esc(uiVcName(i.ci.vcenterKey))}` : ''}` : ''}${i.flapping ? ' · chập chờn' : ''}</span>
        <span class="sr-only">Mức ${esc(uiLevelText(i.level))}</span></li>`;
}

function incRowsHtml(ordered) {
  return ['crit', 'bad', 'warn'].map(lvl => {
    const g = ordered.filter(i => i.level === lvl), same = new Map();
    if (!g.length) return '';
    g.forEach(i => { const k = incSameKey(i); if (same.has(k)) same.get(k).push(i); else same.set(k, [i]); });
    return `<li class="hm-group" role="presentation"><span>${esc(UI_GROUP_LABEL[lvl] || lvl)}</span><span>${g.length}</span></li>` + [...same].map(([k, xs]) => {
      const fold = xs.length >= INC_SAME && !incState.open.has(k) && !xs.slice(1).some(i => String(i.id) === String(incState.sel));
      const first = esc(String(xs[0].id));
      const take = uiCanEdit('incidents') && xs.length >= INC_SAME && xs[0].status === 'open' ? `<button class="link-btn" type="button" data-inc-bulk="${first}">Nhận cả nhóm (${esc(fmtInt(xs.length))})</button>` : '';
      const more = fold ? `<button class="link-btn" type="button" data-inc-more="${first}">Xem thêm ${esc(fmtInt(xs.length - 1))} đối tượng cùng lỗi</button>`
        : incState.open.has(k) && xs.length >= INC_SAME ? `<button class="link-btn" type="button" data-inc-less="${first}">Thu gọn ${esc(fmtInt(xs.length))} đối tượng cùng lỗi</button>` : '';
      return (fold ? incRowHtml(xs[0]) : xs.map(incRowHtml).join('')) + (more || take ? `<li class="hm-more" role="presentation">${more}${take}</li>` : '');
    }).join('');
  }).join('');
}

/* "Chọn tất cả" + the bulk buttons, like the inbox. A row folded behind "Xem thêm" is included: the count says so. */
const incOpen = (rows) => rows.filter(i => i.status !== 'resolved').map(i => String(i.id));      // the ones that can be ticked
const incPickedOpen = () => [...incState.picked].filter(id => incState.rows.get(id)?.status === 'open').map(Number);
const incPickedGiven = () => [...incState.picked].filter(id => incState.rows.get(id)?.assignee);
function incBulkHtml(ordered) {
  const n = incOpen(ordered).length, k = incState.picked.size, take = incPickedOpen().length, given = incPickedGiven().length;
  const acts = [take && { attr: 'data-inc-take', label: `Nhận ${fmtInt(take)} sự cố đã chọn` }, given && { attr: 'data-inc-ungive', label: `Bỏ giao ${fmtInt(given)} sự cố` },
    k && { attr: 'data-inc-give', label: `Giao ${fmtInt(k)} sự cố đã chọn` }, k && { attr: 'data-inc-close', label: `Đóng ${fmtInt(k)} sự cố đã chọn` }].filter(Boolean);
  const btn = (a) => `<button class="btn btn-secondary btn-sm" type="button" ${a.attr}>${esc(a.label)}</button>`;
  return `<label><input type="checkbox" data-inc-pickall${k && k === n ? ' checked' : ''}> Chọn tất cả ${esc(fmtInt(n))} sự cố chưa đóng</label>
    ${uiPhone() && acts.length > 2 ? btn(acts[0]) + uiMoreMenu(acts.slice(1), 'Thao tác với sự cố đã chọn') : acts.map(btn).join('')}`;
}

/* The search box filters the loaded list in place: title, object name, IP, number, assignee, ticket. */
function incMatches(i) {
  const q = uiFold(incState.q.trim());
  return !q || uiFold([i.title, i.ci?.name, i.ci?.ip, `#${i.id}`, i.assigneeName || i.assignee, i.ticketRef].filter(Boolean).join(' ')).includes(q);
}
function incRowsBox(ordered, total, changed) {
  const groups = incRowsHtml(ordered);
  return `${incOpen(ordered).length && uiCanEdit('incidents') ? `<div class="hm-bulk" id="incBulk">${incBulkHtml(ordered)}</div>` : ''}${groups ? `<ul class="hm-rows" id="incList" role="listbox" tabindex="0" aria-label="Sự cố, sắp theo mức">${groups}</ul>`
    : total ? uiNoMatch(total, 'data-inc-reset', 'sự cố') : uiEmpty(incState.q.trim() ? 'Không có sự cố khớp từ khoá.' : changed ? 'Chưa có sự cố nào.' : 'Không có sự cố nào đang mở.')}`;
}
const incCountText = (ordered) => `${fmtInt(ordered.length)}${ordered.length < incState.all.length ? ` / ${fmtInt(incState.all.length)}` : ''} sự cố${incState.list.truncated ? ' (500 mới nhất)' : ''}`;
/* Redraw only the rows after typing in "Tìm": the open detail and the caret stay. */
function incDrawList() {
  const ordered = incState.all.filter(incMatches);
  incState.list.ordered = ordered;
  incState.picked = new Set(incOpen(ordered).filter(x => incState.picked.has(x)));
  $('#incRows').innerHTML = incRowsBox(ordered, ordered.length ? 0 : incState.all.length, true);
  if (!ordered.length) $('#incDetail').innerHTML = uiEmpty('Không có sự cố khớp từ khoá.');      // no live buttons for a row that is not listed
  else if (!ordered.some(i => String(i.id) === incState.sel) || !$('#incDetail [data-inc-act]')) { if (!uiSheetMode()) incSelect(ordered[0].id, false); }
  $('#incCount').textContent = incCountText(ordered);
  uiPhoneRows($('#incList'));
  uiSetHashParams({ q: incState.q.trim() });
}

function incListHtml(list, openList, ordered, stats, total) {
  const sel = (key, label, opts) => `<label class="field"><span>${esc(label)}</span><select data-commit data-inc-filter="${key}">${opts.map(([v, t]) => uiOption(v, t, incState[key])).join('')}</select></label>`;
  const view = (v, t) => `<button class="hm-view" type="button" data-inc-set="status" data-v="${esc(v)}" aria-pressed="${incState.status === v}">${esc(t)}</button>`;
  const chip = (key, v, t) => `<button class="hm-chip${incState[key] === v ? ' active' : ''}" type="button" data-inc-set="${key}" data-v="${esc(v)}" aria-pressed="${incState[key] === v}">${
    UI_LEVEL_RANK[v] !== undefined && v !== 'ok' ? `<span class="hm-lv lv-${esc(v)}" aria-hidden="true"></span>` : ''}${esc(t)}</button>`;
  // Status as chips (one tap, state visible); level, source and age fold into "Lọc thêm", open when one is set.
  const extra = (incState.level ? 1 : 0) + (incState.source ? 1 : 0) + (incState.days ? 1 : 0);
  const changed = incState.q.trim() !== '' || Object.keys(INC_DEFAULT).some(k => incState[k] !== INC_DEFAULT[k]);
  const on = [incState.status !== INC_DEFAULT.status && (INC_VIEWS.find(([v]) => v === incState.status) || [])[1],
    incState.level && `mức ${uiLevelText(incState.level)}`, incState.source && (list.sources.find(s => s.key === incState.source) || {}).label,
    incDaysText(incState.days) && `mở trong ${incDaysText(incState.days)}`, incState.q.trim() && `tìm “${incState.q.trim()}”`].filter(Boolean);
  const filters = `<div class="inc-filters">
      <label class="field inc-find"><span>Tìm</span><input type="search" id="incQ" value="${esc(incState.q)}" maxlength="120" placeholder="Tên, đối tượng, IP"></label>
      ${uiPhoneFold(`<div class="hm-views" role="group" aria-label="Trạng thái">${INC_VIEWS.map(([v, t]) => view(v, t)).join('')}</div>
      ${uiXlsxButton('data-inc-xlsx', ordered.length > 0)}
    <details class="rpt-opts inc-more"${extra ? ' open' : ''}><summary><i data-lucide="sliders-horizontal"></i>Lọc thêm${extra ? ` (${extra})` : ''}</summary>
      <div class="hm-chips inc-level" role="group" aria-label="Mức">${[['', 'Mọi mức'], ['crit', 'VƯỢT NGƯỠNG'], ['bad', 'CẢNH BÁO'], ['warn', 'THEO DÕI']].map(([v, t]) => chip('level', v, t)).join('')}</div>
      <div class="form-grid-aligned">
      ${sel('source', 'Nguồn', [['', 'Mọi nguồn'], ...list.sources.map(s => [s.key, s.label])])}
      ${sel('days', 'Mở trong', [['', 'Mọi thời gian'], ...INC_DAYS])}
      ${sel('sort', 'Xếp trong mỗi mức', INC_SORTS)}</div></details>`, { active: extra + (incState.status !== INC_DEFAULT.status ? 1 : 0) })}</div>
    ${uiFilterLine(changed ? on : [], 'data-inc-reset')}`;
  const month = stats.byMonth.map(m => `<tr><td data-v="${esc(m.key)}">${esc(m.key.split('-').reverse().join('/'))}</td><td class="num">${uiNumber(m.incidents)}</td>
      <td class="num">${uiNumber(m.crit)}</td><td class="num">${uiNumber(m.open)}</td><td class="num" data-v="${m.mttaMin ?? ''}">${esc(incDuration(m.mttaMin))}</td>
      <td class="num" data-v="${m.mttrMin ?? ''}">${esc(incDuration(m.mttrMin))}</td></tr>`).join('');
  const bySource = stats.bySource.map(m => `<tr><td>${esc(m.label)}</td><td class="num">${uiNumber(m.incidents)}</td>
      <td class="num" data-v="${m.mttaMin ?? ''}">${esc(incDuration(m.mttaMin))}</td><td class="num" data-v="${m.mttrMin ?? ''}">${esc(incDuration(m.mttrMin))}</td></tr>`).join('');
  const ranked = stats.topCis.some(t => t.incidents > 1);
  const top = !ranked ? '' : stats.topCis.map(t => `<li>${incCi(t.ci)} <span class="muted-sub sr-inline">${uiNumber(t.incidents)} sự cố</span></li>`).join('');
  const open = openList.items.filter(i => i.status !== 'resolved'), waiting = open.filter(incWaiting).length;
  const worstLv = uiWorst('ok', ...open.map(i => i.level)), top1 = [...open].sort(incCmp('')).find(i => i.level === worstLv);      // most impact, then longest waiting
  const unacked = open.filter(i => i.status === 'open').map(i => Date.parse(i.openedAt)).sort((a, b) => a - b)[0];
  const muted = (incState.muted || []).map(w => w.endsAt).sort().pop();
  const verdict = uiVerdict(worstLv, `Mọi sự cố chưa đóng${openList.truncated ? ' (500 mới nhất)' : ''}`, (open.length
    ? `${fmtInt(open.filter(i => i.level === worstLv).length)} sự cố ${uiLevelWord(worstLv)} chưa đóng, xử lý trước: ${homeCleanTitle(top1.title)}.`
    : 'Không có sự cố nào đang mở.') + (muted ? ` Mọi cảnh báo đang bị giữ đến ${uiDateTime(muted, 'short')}.` : ''),
    [open.length ? `${fmtInt(open.length)} chưa đóng, ${fmtInt(open.filter(i => i.status === 'open').length)} chưa nhận${waiting ? ` (${fmtInt(waiting)} đã giao)` : ''}${unacked ? `, chờ lâu nhất ${uiDuration(Date.now() - unacked)}` : ''}` : '', ...incVerdictPoints(stats, ranked)].filter(Boolean), 'Kết luận sự cố',
    muted ? '<a class="inline-link" href="#/incidents/maintenance">Xem cửa sổ đang giữ cảnh báo</a>' : '');
  return `${verdict}<section class="panel"><h2 class="sr-only">Danh sách sự cố</h2>
      ${filters}
      <div class="hm-split hm-sheet cp-split" data-sel-param="id">
        <div class="hm-list"><div id="incRows">${incRowsBox(ordered, total, changed)}</div>
          <p class="hm-hint"><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span><span><kbd>Space</kbd> chọn</span><span><kbd>N</kbd> nhận</span><span><kbd>E</kbd> đóng</span><span id="incCount">${esc(incCountText(ordered))}</span>${uiInfo('Sự cố mở khi một đối tượng chuyển sang THEO DÕI trở lên và tự đóng khi mọi sự kiện của nó hết.', 'Danh sách sự cố')}</p></div>
        <div class="hm-detail" id="incDetail" aria-live="polite">${uiEmpty('Chọn một sự cố ở danh sách bên trái.')}</div>
      </div></section>
    <details class="panel"><summary class="panel-title">Thống kê 6 tháng</summary>
      <p class="panel-sub">MTTA (thời gian chờ nhận trung bình): từ lúc mở đến lúc có người nhận. MTTR (thời gian đóng trung bình): từ lúc mở đến lúc đóng. Báo cáo tháng trước (sự cố, thay đổi, SLA):
        <button class="link-btn" type="button" data-inc-dl="pdf">PDF</button> · <button class="link-btn" type="button" data-inc-dl="xlsx">Excel</button></p>
      <div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr><th>Tháng</th><th class="num">Sự cố</th><th class="num">Vượt ngưỡng</th>
      <th class="num">Chưa đóng</th><th class="num">MTTA</th><th class="num">MTTR</th></tr></thead>
      <tbody>${month || uiEmptyRow(6, 'Chưa có sự cố trong 6 tháng.')}</tbody></table></div>
      <div class="sp-h">Theo nguồn</div>
      <div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr><th>Nguồn</th><th class="num">Sự cố</th><th class="num">MTTA</th><th class="num">MTTR</th></tr></thead>
      <tbody>${bySource || uiEmptyRow(4, 'Chưa có dữ liệu.')}</tbody></table></div>
      ${top ? `<div class="sp-h">10 đối tượng nhiều sự cố nhất</div><ol class="en-links">${top}</ol>` : ''}</details>`;
}

/* Select an incident: mark the row, keep the deep link, load its detail (timeline, changes before it, impact) into the pane. */
async function incSelect(id, focus, open) {
  incState.sel = String(id); incState.pend = '';
  uiListSelect('#incList', 'inc', id, focus);
  uiSelHash({ id: String(id) }, open);
  const box = $('#incDetail');
  if (!box) return;
  box.innerHTML = uiLoading();
  const sheet = uiSheetMode() && open;      // phones: a tapped / linked incident takes the screen, like the inbox
  if (sheet) uiSheet(box.closest('.hm-split'), true);
  try {
    // the list row already names the CI: detail and impact load together (a deep link outside the list: one after the other)
    const impact = (ci) => (ci && typeof enImpactText === 'function' ? api.cmdb.ciImpact(ci.id, { query: { direction: 'down' } }).catch(() => null) : null);
    const row = incState.rows.get(String(id));
    const [i, early] = await Promise.all([api.incidents.incident(id), row ? impact(row.ci) : null]);
    const imp = row ? early : await impact(i.ci);
    if (incState.sel !== String(id)) return;      // another row was picked meanwhile
    box.innerHTML = incDetailHtml(i, imp);
    requestAnimationFrame(() => { if (incState.sel === String(id)) incDrawDetail(i); });   // after the pane has a width
    refreshIcons();
    incState.detail = i;
    if (incState.pend) { const b = $(`#incDetail [data-inc-act="${incState.pend}"]`); incState.pend = ''; b?.click(); }      // N / E pressed while the pane was loading
    incAssistLoad(id);
    if ($('#incVms')) incVmsLoad(id, i.volume);
    if (sheet) uiSheet(box.closest('.hm-split'), true);
  } catch (err) {
    if (incState.sel !== String(id)) return;
    box.innerHTML = uiError(`${err.message} Link có thể đã cũ: sự cố được giữ 13 tháng.`, '',
      '<button class="btn btn-secondary btn-sm" type="button" data-inc-reset>Về danh sách sự cố</button>', 'Không mở được sự cố này', 'missing');
  }
}

function incEventsHtml(events, link) {
  if (!events.length) return uiEmpty('Chưa có sự kiện.');
  return `<ul class="home-list">${events.map(e => `<li class="home-item"><div class="home-item-main">
      ${e.level ? uiLevelPill(e.level) : uiTag('Hết')} <b>${esc(INC_TRANSITION[e.transition] || e.transition)}</b> · ${esc(e.title)}${link && e.incidentId ? ` <a href="#/incidents?id=${esc(String(e.incidentId))}">Sự cố #${esc(String(e.incidentId))}</a>` : ''}
      <p class="home-item-detail">${esc(uiDateTime(e.at, 'short'))} · ${esc(e.sourceLabel)}${e.detail ? `: ${esc(e.detail)}` : ''}</p></div></li>`).join('')}</ul>`;
}

/* vCenter event message without the trailing class name ("… (VmClonedEvent)"): the detail keeps that name in ⓘ. */
const chgMsg = (c) => (c.message || '').replace(/\s*\([A-Za-z]+Event\)\s*$/, '')
  .replace(/^Reconfigured (.+?): numCPU ([\d.]+) → ([\d.]+)$/, (m, vm, a, b) => `Đổi cấu hình ${vm}: vCPU ${uiNumber(+a)} → ${uiNumber(+b)}`);

/* Event of the CI timeline / incident row → timeline point. */
const incEventPoint = (e, lane) => ({ t: Date.parse(e.at), lane, level: e.level, href: e.incidentId ? `#/incidents?id=${e.incidentId}` : '',
  tip: `${INC_TRANSITION[e.transition] || e.transition}: ${e.title}\n${uiDateTime(e.at, 'short')} · ${e.sourceLabel}` });
const incChangePoint = (c, lane) => { const obj = c.object || (c.ci && c.ci.name) || ''; return ({ t: Date.parse(c.at), lane, level: '', href: c.ci ? `#/entity?type=ci&id=${encodeURIComponent(c.ci.id)}` : '',
  obj, ip: c.ip, title: `${c.kindLabel}${c.message ? `: ${chgMsg(c)}` : ''}`,
  tip: `${c.kindLabel}: ${obj || 'không rõ'}${c.ip ? ` (${c.ip})` : ''}\n${uiDateTime(c.at, 'short')} · ${c.user || 'hệ thống'}${c.message ? `\n${chgMsg(c)}` : ''}` }); };

/* 30 days of incidents + changes on the incidents page: incidents one by one, changes as the server's counts per Vietnam day (never cut at 1.000).
   Returns {html, pts}; no data (either list unavailable) → empty. */
function incTimelinePanelHtml(d) {
  if (!d || !d.chg.timeline) return { html: '', pts: [] };
  const { inc, chg } = d, tl = chg.timeline;
  const incPts = inc.items.filter(i => i.openedAt).map(i => { const title = `Sự cố #${i.id}: ${i.title}`; return { t: Date.parse(i.openedAt), lane: 0, level: i.level, href: `#/incidents?id=${i.id}`,
    obj: i.ci ? i.ci.name : '', title, tip: `${title}\n${uiDateTime(i.openedAt, 'short')} · ${i.sourceLabel}` }; });
  const cg = chg.items.filter(c => c.at).map(c => incChangePoint(c, 1));
  const day = tl.bucketMinutes * 6e4;
  const counts = tl.points.map(p => ({ t: Date.parse(p.t), lane: 1, level: '', n: p.n,
    tip: `Thay đổi: ${fmtInt(p.n)} · ${uiDateTime(p.t, day === 864e5 ? 'date' : 'short')} ${uiTimelineLabel(day)}` }));
  const html = `<details class="panel" id="incTimeline"><summary class="panel-title">Dòng thời gian 30 ngày</summary>
    <p class="panel-sub">Sự cố và thay đổi toàn hệ thống.</p>
    ${uiTimelineHtml({ table: uiTimelineTable([...incPts, ...cg].sort((a, b) => b.t - a.t)),
      note: chg.truncated ? 'Bảng chỉ có 1.000 thay đổi mới nhất; đồ thị đếm đủ.' : '',
      read: 'Mỗi điểm là sự cố hoặc thay đổi trong cùng ngày (ngày theo giờ Việt Nam); hình theo mức; bấm điểm lẻ để mở sự cố hoặc đối tượng; số trên điểm là số mục gộp.' })}
    </details>`;
  return { html, pts: [...incPts, ...counts] };
}

// Pick from the people who can use the app (name only), shared with the Inbox (load = its own list); '' = unassign. A dialog: arrow keys in a select must not commit.
async function incPickAssignee(id, current, currentName, { title = 'Giao sự cố', ok = 'Giao việc', load = () => api.incidents.incidentAssignees(id), required = false } = {}) {
  let people;
  try { people = [...await load()]; } catch (e) { uiFail('Chưa tải được danh sách người xử lý', e); return null; }
  // the current assignee may have left the list (account disabled): keep it selectable so a submit does not clear it
  if (current && !people.some(p => p.username === current)) people.push({ username: current, displayName: `${currentName || current} (không còn trong danh sách)` });
  const dlg = uiDialog('incAssign', { title, narrow: true });
  dlg.body.innerHTML = `<form method="dialog"><label class="field"><span>Người xử lý</span><select id="incAssignSel"${required ? ' required' : ''}>
      <option value="">${required ? 'Chọn người' : '— Chưa giao —'}</option>${people.map(p => `<option value="${esc(p.username)}"${p.username === current ? ' selected' : ''}>${esc(p.displayName)}</option>`).join('')}</select></label>
    <div class="src-dialog-actions"><button class="btn btn-ghost btn-sm" value="no" type="button" data-prompt="no">Huỷ</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" value="yes" type="submit">${esc(ok)}</button></div></form>`;
  dlg.body.querySelectorAll('[data-prompt]').forEach(b => { b.onclick = () => dlg.el.close('no'); });
  const pick = $('#incAssignSel', dlg.el), go = dlg.body.querySelector('[type="submit"]');
  pick.onchange = () => { go.disabled = pick.value === (current || ''); };      // nothing changed = nothing to save
  pick.onchange();
  return new Promise(resolve => {
    dlg.el.addEventListener('close', () => resolve(dlg.el.returnValue === 'yes' ? $('#incAssignSel', dlg.el).value : null), { once: true });
    dlg.el.returnValue = '';
    dlg.el.showModal();
  });
}

/* One sentence that always shows, even when the chart is not drawn: when it opened, how fast it was picked up / closed, what changed before. */
function incSummary(i) {
  const open = Date.parse(i.openedAt), now = Date.now(), min = (t) => (t - open) / 6e4, n = (i.changesBefore || []).length;
  const ack = i.ackedAt ? `nhận sau ${incDuration(min(Date.parse(i.ackedAt)))}` : i.status === 'resolved' ? 'không ai nhận' : `${incWaiting(i) ? 'đã giao, chờ nhận' : 'chưa ai nhận'} (đã ${incDuration(min(now))})`;
  const end = i.resolvedAt ? `đóng sau ${incDuration(min(Date.parse(i.resolvedAt)))}` : `đang mở ${incDuration(min(now))}`;
  return `Mở ${uiDateTime(i.openedAt, 'short')}; ${ack}; ${end}.${n ? ` ${fmtInt(n)} thay đổi trên các đối tượng trong 24 giờ trước.` : ''}`;
}

function incTimelineHtml(i) {
  return `<div class="hm-d-sec" id="incDetailTl"><h4>Dòng thời gian</h4><p>${esc(incSummary(i))}</p>
    ${uiTimelineHtml({ read: 'Mỗi điểm là một thay đổi hoặc sự kiện; vạch đứng là mốc Mở / Nhận / Đóng; dải mờ là thời gian chờ nhận (từ lúc mở) và thời gian xử lý (từ lúc mở đến lúc đóng). Danh sách bên dưới có đủ chi tiết.',
      legend: ['Dải mờ: chờ nhận / xử lý'] })}</div>`;
}

function incDrawDetail(i) {
  const root = $('#incDetailTl');
  if (!root) return;
  const open = Date.parse(i.openedAt), now = Date.now(), ack = i.ackedAt && Date.parse(i.ackedAt), end = i.resolvedAt ? Date.parse(i.resolvedAt) : now;
  const chg = (i.changesBefore || []).filter(c => c.at).map(c => incChangePoint(c, 0)), ev = i.events.map(e => incEventPoint(e, 1));
  const all = [...chg, ...ev], min = Math.min(open - 36e5, ...all.map(x => x.t)), last = Math.max(end, ...all.map(x => x.t));
  const max = i.resolvedAt || last > now ? last + Math.max(36e5, (last - min) * 0.05) : now;
  const marks = [{ t: open, label: 'Mở' }, ...(ack ? [{ t: ack, label: 'Nhận' }] : []), ...(i.resolvedAt ? [{ t: end, label: 'Đóng' }] : [])];
  const areas = [{ from: open, to: ack || end }, ...(end > open ? [{ from: open, to: end }] : [])];
  uiTimelineDraw(root, ['Thay đổi', 'Sự kiện'], all, { min, max, marks, areas, describedBy: 'incEvList incChgList' });
}

/* Marked by a person only: ICO cannot tell an information security incident from a failure. */
async function incSecurityDialog(id) {
  let i;
  try { i = await api.incidents.incident(id); } catch (err) { uiFail(`Chưa đọc được sự cố #${id}`, err); return; }
  const area = (name, label, v) => `<label class="field"><span>${label}</span><textarea name="${name}" rows="3" maxlength="2000">${esc(v || '')}</textarea></label>`;
  uiPanelDialog(`Sự cố an toàn thông tin #${esc(String(id))}`, `<form id="incSecForm" class="iso-form" novalidate><label class="infra-check"><input type="checkbox" name="security"${i.security || !(i.rootCause || i.lessons) ? ' checked' : ''}> Đây là sự cố an toàn thông tin</label>
    ${area('rootCause', 'Nguyên nhân gốc', i.rootCause)}${area('lessons', 'Bài học', i.lessons)}</form><p class="muted-sub">Hai ô này vào gói bằng chứng ISO 27001 (A.5.24 – A.5.27). Có thể bổ sung sau khi đóng sự cố.</p>`,
  '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="incSecForm">Lưu</button>');
  uiDialogSubmit('#incSecForm', (f) => ({ security: f.has('security'), rootCause: f.get('rootCause'), lessons: f.get('lessons') }),
    async (body) => { await api.incidents.securityReview(id, { body }); uiToast(`Đã lưu sự cố #${id}.`); renderIncidentsView(); });
}

function incDetailHtml(i, imp) {
  const note = `<button class="btn btn-secondary btn-sm" type="button" data-inc-act="note">${i.note ? 'Sửa ghi chú' : 'Ghi cách xử lý'}</button>`;
  const mine = i.status === 'acked' && !!currentUser && (uiIsAdmin() || i.ackedBy === (currentUser.displayName || currentUser.username));
  const sec = [{ attr: 'data-inc-act="security"', label: i.security ? 'Sửa nguyên nhân gốc, bài học' : 'Đánh dấu sự cố ATTT' }, uiCanEdit('iso') && { attr: 'data-inc-act="fix"', label: 'Ghi điểm khắc phục' }];
  const canReopen = i.canReopen && i.resolvedBy !== 'system';
  const act = !uiCanEdit('incidents') ? '' : i.status === 'resolved' ? `<div class="hm-d-actions">${canReopen ? '<button class="btn btn-secondary btn-sm" type="button" data-inc-act="reopen">Mở lại</button>' : ''}${note}<button class="btn btn-secondary btn-sm" type="button" data-inc-act="ticket">Số phiếu SDP</button>${uiMoreMenu(sec, 'Thao tác khác của sự cố')}</div>` : `<div class="hm-d-actions">
      ${i.status === 'open' ? '<button class="btn btn-primary btn-sm" type="button" data-inc-act="ack">Nhận xử lý <kbd>N</kbd></button>' : ''}
      <button class="btn ${i.status === 'open' ? 'btn-secondary' : 'btn-primary'} btn-sm" type="button" data-inc-act="resolve"><i data-lucide="check"></i>Đóng sự cố <kbd>E</kbd></button>
      ${note}${uiMoreMenu([mine && { attr: 'data-inc-act="unack"', label: 'Bỏ nhận' }, { attr: 'data-inc-act="assign"', label: 'Giao việc' }, { attr: 'data-inc-act="ticket"', label: 'Số phiếu SDP' }, ...sec], 'Thao tác khác của sự cố')}</div>`;
  const facts = [['Trạng thái', uiTag(incStatusText(i))], ...(i.ci ? [['Đối tượng', incCi(i.ci)]] : []), ...(i.root ? [['Gốc sự cố', incCi(i.root)]] : []),
    ['Nhận', i.ackedAt ? `${esc(uiDateTime(i.ackedAt, 'short'))} · ${esc(i.ackedBy || '')}` : incWaiting(i) ? 'đã giao, chờ nhận' : 'chưa ai nhận'], ...(i.assignee ? [['Người xử lý', esc(i.assigneeName || i.assignee)]] : []),
    ...(i.resolvedAt ? [['Đóng', `${esc(uiDateTime(i.resolvedAt, 'short'))} · ${esc(i.resolvedBy === 'system' ? 'tự động (mọi sự kiện đã hết)' : i.resolvedBy || '')}`]] : []),
    ...(i.ticketRef ? [['Phiếu SDP', i.ticketUrl ? `<a href="${esc(i.ticketUrl)}" target="_blank" rel="noopener noreferrer">${esc(i.ticketRef)}</a>` : esc(i.ticketRef)]] : []),
    ...(i.activeFaults ? [['Lỗi ở nguồn', i.status === 'resolved' ? uiTag('Lỗi vẫn còn') : 'vẫn còn']] : []),
    ...(i.flapping ? [['Chập chờn', 'Có: mở / đóng nhiều lần trong 6 giờ']] : []), ...(i.note ? [['Cách xử lý', esc(i.note)]] : []),
    ...(i.security ? [['Phân loại', uiTag('Sự cố ATTT')]] : []), ...(i.security || i.rootCause ? [['Nguyên nhân gốc', esc(i.rootCause || 'Chưa ghi')]] : []), ...(i.security || i.lessons ? [['Bài học', esc(i.lessons || 'Chưa ghi')]] : [])];
  return `${uiSheetBar('data-inc-back', 'Về danh sách sự cố')}
    <div class="hm-d-top">${uiLevelPill(i.level)}<h3>${esc(homeCleanTitle(i.title))}</h3></div>
    <div class="hm-d-meta"><span>Sự cố #${esc(String(i.id))}</span><span>${esc(i.sourceLabel)}</span><span>Mở ${esc(uiDateTime(i.openedAt, 'short'))}</span></div>
    ${act}
    <dl class="sp-dl">${facts.map(([k, v]) => `<div class="sp-dl-item"><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>
    ${imp ? `<div class="hm-d-sec"><h4>Tác động</h4><p>${esc(enImpactText(imp))}</p></div>` : ''}
    ${i.volume && uiCan('capacity') ? `<div class="hm-d-sec"><h4>VM bị ảnh hưởng, hiện tại</h4><div id="incVms">${uiLoading()}</div></div>` : ''}
    <div id="incAssist" class="inc-assist">${uiLoading()}</div>
    ${incTimelineHtml(i)}
    <div class="hm-d-sec"><h4>Diễn biến</h4><div id="incEvList">${incEventsHtml(i.events)}</div></div>
    ${(i.changesBefore || []).length ? `<div class="hm-d-sec"><h4>Thay đổi trong 24 giờ trước sự cố</h4><p class="muted-sub">Event vCenter trên các đối tượng của sự cố: ai đổi gì ngay trước khi lỗi.</p><div id="incChgList">${chgListHtml(i.changesBefore)}</div></div>` : ''}`;
}

/* Probable causes + similar incidents (events/assist.py): loaded after the detail, which never waits for them. */
const INC_CONF = { high: 'Nên kiểm tra trước', medium: 'Nên kiểm tra', low: 'Liên quan yếu' };

async function incVmsLoad(id, vol) {
  const { sourceKey, name: volume, container } = vol;
  let html;
  try {
    const r = await api.infra.storageVms(sourceKey, { query: { volume, container } }), slow = r.vms.filter(v => v.slow);
    html = `<p>${slow.length ? `${fmtInt(slow.length)} VM có disk chậm trong ${fmtInt(r.vms.length)} VM có dữ liệu trên <b>${esc(volume)}</b> (${esc(r.array)}).` : `Lần đo gần nhất không còn VM nào chậm vì <b>${esc(volume)}</b> (${esc(r.array)}).`}</p>
      ${slow.length ? `<ul class="home-list">${slow.slice(0, 5).map(v => `<li class="home-item"><div class="home-item-main">${uiEntityLink('vm', v.vm, v.vcenterKey)} ${uiVmIp(v.ip)}
        <p class="home-item-detail">Chờ disk ${fmtNum(v.latencyMs, 1)} ms${v.system ? ` · ${uiSystemLink(v.systemId, v.system)}` : ''}</p></div></li>`).join('')}</ul>` : ''}
      ${slow.length > 5 ? `<p class="home-item-detail">và ${fmtInt(slow.length - 5)} VM khác</p>` : ''}
      <p><button class="btn btn-secondary btn-sm" type="button" data-inc-vms><i data-lucide="network"></i>Xem mọi VM và lịch sử volume</button></p>`;
  } catch (err) { html = uiError(err.message, '', '', 'Không đọc được VM trên volume'); }
  const box = $('#incVms');
  if (!box || incState.sel !== String(id)) return;
  box.innerHTML = html;
  box.querySelector('[data-inc-vms]')?.addEventListener('click', () => uiRequire('infra').then(() => infraVmsDialog(sourceKey, volume, container), (err) => uiFail('Chưa mở được danh sách VM', err)));
  refreshIcons();
}

async function incAssistLoad(id) {
  let html;
  try { html = incAssistHtml(await api.incidents.incidentAssist(id)); }
  catch (err) { html = uiError(err.message, '', '', 'Không tính được nguyên nhân khả dĩ'); }
  const box = $('#incAssist');
  if (!box || incState.sel !== String(id)) return;      // another incident was picked meanwhile
  box.innerHTML = html;
  refreshIcons();
  aiGate(box);
}

function incCauseHtml(c) {
  const vms = (c.vms || []).map(v => `${uiEntityLink('vm', v.vm, v.vcenterKey, false)} ${uiVmIp(v.ip)}${v.gb ? ` +${fmtInt(v.gb)} GB, ${esc(v.how)}` : ''}`).join(' · ');
  const other = c.incidentId && !c.sameIncident ? ` · ${chgIncLink(String(c.incidentId))}` : '';
  const facts = [c.at ? esc(uiDateTime(c.at, 'short')) : '', c.sourceLabel ? esc(c.sourceLabel) : '', c.ci ? incCi(c.ci) : '', c.user ? esc(c.user) : '', c.sameIncident ? 'trong sự cố này' : ''].filter(Boolean).join(' · ');
  return `<li class="home-item"><div class="home-item-main">${c.level ? uiLevelPill(c.level) : ''} <b>${esc(c.title)}</b>${other}
      <p class="home-item-detail">${facts}${c.message ? `: ${esc(chgMsg(c))}` : ''}</p>
      ${c.detail || vms ? `<p class="home-item-detail">${esc(c.detail || '')}${vms ? ` ${vms}` : ''}</p>` : ''}</div></li>`;
}

function incSimilarHtml(s, linked) {
  const done = (x) => x.note ? esc(x.note) : `Không ghi chú. Thao tác lúc đó: ${x.actions.map(a => `${esc(a.label)} (${esc(a.user)}, ${esc(uiDateTime(a.at, 'short'))})`).join(', ')}`;
  const sum = !s.total && !linked ? 'Sự cố chưa gắn đối tượng nên ICO chỉ tra được đúng sự kiện này: chưa kết luận được trước đây đã gặp hay chưa.' : s.total ? `${linked ? 'Đối tượng này' : 'Sự kiện này'} đã gặp ${fmtInt(s.total)} lần, gần nhất ${uiDateTime(s.lastAt, 'short')}${s.medianMinutes != null ? `, sự cố thường đóng sau ${incDuration(s.medianMinutes)}` : ''}.${s.unexplained ? ` ${fmtInt(s.unexplained)} lần không rõ đã xử lý thế nào.` : ''}` : 'Đối tượng này chưa gặp lỗi này.';
  return `<div class="hm-d-sec"><h4>Sự cố tương tự</h4><p>${esc(sum)}</p>${s.items.length ? `<ul class="home-list">${s.items.map(x => `<li class="home-item"><div class="home-item-main">
      ${chgIncLink(String(x.id), 'Sự cố')} · ${esc(x.title)}
      <p class="home-item-detail">${esc(uiDateTime(x.openedAt, 'short'))} · ${x.minutes == null ? 'chưa đóng' : `đóng sau ${esc(incDuration(x.minutes))}`}${x.why === 'kind' ? ' · đối tượng khác, cùng loại lỗi' : ''}${x.ci ? ` · ${incCi(x.ci)}` : ''}</p>
      <p class="home-item-detail">${done(x)}</p></div></li>`).join('')}</ul>` : ''}</div>`;
}

/* Nothing found: say it once, with where to look next. `inc` = the incident on screen. */
function incNoCauseHtml(inc) {
  const ci = inc && inc.ci;
  return `<p>Không thấy dấu hiệu nào trong dữ liệu ICO${inc && (inc.changesBefore || []).length ? '' : ', kể cả thay đổi trong 24 giờ trước'}.</p>
      <p>Bước tiếp theo: ${ci ? `<a href="#/entity?type=ci&id=${encodeURIComponent(ci.id)}">mở thẻ ${esc(ci.name)}</a> hoặc ` : ''}<a href="#/incidents/changes">xem nhật ký thay đổi</a>.</p>`;
}

function incAssistHtml(a) {
  const causes = a.causes;
  const group = (conf) => { const xs = causes.filter(c => c.confidence === conf); return xs.length ? `<h5>${INC_CONF[conf]}</h5><ul class="home-list">${xs.map(incCauseHtml).join('')}</ul>` : ''; };
  const how = a.event ? `Tính theo sự kiện “${a.event.title}”, ICO ghi nhận ${uiDateTime(a.event.at, 'short')}${a.lagMinutes ? ` (lần đọc trước cách đó ${incDuration(a.lagMinutes)} nên lỗi có thể bắt đầu sớm hơn)` : ''}. Đã xét đối tượng này và ${fmtInt(a.checked)} nơi nó phụ thuộc, 24 giờ trước đó.` : '';
  return `<div class="hm-d-sec"><h4>Nguyên nhân khả dĩ${how ? uiInfo(how, 'Cách tìm nguyên nhân') : ''}</h4>
      ${(a.context || []).map(w => `<p class="inc-context">${uiTag('Bảo trì')} Sự cố xảy ra trong ${esc(w.title.replace(/^Trong /, ''))} (đến ${esc(uiDateTime(w.endsAt, 'short'))}). Đây là bối cảnh, không phải nguyên nhân. <a class="inline-link" href="#/incidents/maintenance">Xem cửa sổ</a></p>`).join('')}
      ${causes.length ? '<p>Việc trùng thời điểm và có liên kết, chưa phải kết luận.</p>' : incNoCauseHtml(incState.detail)}
      ${['high', 'medium', 'low'].map(group).join('')}
      ${a.standing.length ? `<h5>Đang có sẵn từ trước</h5><ul class="home-list">${a.standing.map(incCauseHtml).join('')}</ul>` : ''}
      ${a.gaps.map(g => `<p class="muted-sub">${esc(g)}</p>`).join('')}
      ${a.event && a.event.source === 'backup' ? '<p><a href="#/backup/diagnose">Mở Chẩn đoán lỗi backup</a></p>' : ''}
      ${causes.length ? '<button class="btn btn-secondary btn-sm hidden" type="button" data-inc-ai data-ai-gate="incident_assist"><i data-lucide="sparkles"></i>Tóm tắt bằng AI</button><div id="incAiOut"></div>' : ''}</div>
    ${incSimilarHtml(a.similar, !!incState.detail?.ci)}`;
}

function incAi(btn) {
  return aiRunInto(btn, $('#incAiOut'), async () => {
    const r = await api.incidents.incidentAssistAi(incState.sel);
    return `<div class="home-ai"><div class="home-brief-head"><span class="eyebrow">AI đề xuất, kiểm chứng trước khi làm</span>${aiNote(r.cached)}</div>
      <p class="home-brief-text">${esc(r.summary)}</p>${aiListHtml('Cần kiểm tra', r.checks)}${aiListHtml('Chưa rõ', r.unknowns)}</div>`;
  });
}

/* Triage goes on after a close: the next listed row (else the one before) that was not just closed. */
function incNextRow(closed) {
  const rows = [...document.querySelectorAll('#incList [data-inc]')].map(r => r.dataset.inc), at = rows.indexOf(String(incState.sel));
  return rows.slice(at + 1).find(x => !closed.includes(x)) || rows.slice(0, at + 1).reverse().find(x => !closed.includes(x)) || '';
}
/* Make `id` the selected incident for the redraw that follows (phones: the open sheet shows it). */
function incPick(id) {
  incState.sel = id;
  uiSetHashParams({ id });
}

/* After a change of who holds an incident / whether it is open: MTTA / MTTR, the timeline and the inbox move with it. */
async function incChanged() {
  incState.stats = incState.tl30 = null;
  homeInboxInvalidate();
  const mount = $('#incidentsMount');
  if (mount && mount.offsetParent) { await renderIncidentsView(); uiFocusList('#incList'); }     // an undo may be clicked after leaving the page
}

/* "Hoàn tác" of the toast: unack / reopen, one by one; the first refusal is shown by uiToast. */
async function incUndo(ids, action, body) {
  let failed = null;
  for (let i = 0; i < ids.length; i += 6) {
    const done = await Promise.allSettled(ids.slice(i, i + 6).map(id => api.incidents.incidentAction(id, action, { body })));
    failed = failed || done.find(d => d.status === 'rejected')?.reason;
  }
  incChanged();
  if (failed) throw failed;
}

const incGroupIds = (id) => { const k = incSameKey(incState.rows.get(id)); return incState.list.ordered.filter(i => incSameKey(i) === k).map(i => i.id); };
/* Pick up a group or the ticked rows, INC_BULK_MAX per request; what already went through is reported even when a later request fails. */
async function incBulkAck(btn, ids) {
  btn.disabled = true;
  const acked = [];
  let skipped = 0, failed = null;
  try {
    for (let n = 0; n < ids.length; n += INC_BULK_MAX) {
      const r = await api.incidents.bulkAck({ body: { ids: ids.slice(n, n + INC_BULK_MAX) } });
      acked.push(...r.acked); skipped += r.skipped;
    }
  } catch (err) { failed = err; }
  if (failed && !acked.length) { btn.disabled = false; uiFail('Chưa nhận được sự cố nào', failed, () => incBulkAck(btn, ids)); return; }
  uiToast(`Đã nhận ${fmtInt(acked.length)} sự cố.${skipped ? ` Bỏ qua ${fmtInt(skipped)} sự cố không còn mở.` : ''}${failed ? ` Phần còn lại chưa nhận được: ${failed.message}` : ''}`,
    acked.length ? { undo: () => incUndo(acked, 'unack') } : {});
  incChanged();
}

/* What a close leaves behind: how many are the worst level and how many are still broken at the source (closing fixes nothing). */
function incCloseFacts(rows) {
  const crit = rows.filter(i => i.level === 'crit').length, still = rows.filter(i => i.activeFaults).length;
  return [crit && (rows.length > 1 ? `${fmtInt(crit)} sự cố VƯỢT NGƯỠNG.` : 'Sự cố mức VƯỢT NGƯỠNG.'),
    still && `${rows.length > 1 ? `${fmtInt(still)} sự cố` : 'Sự cố'} vẫn còn lỗi ở nguồn: đóng không sửa được lỗi.`].filter(Boolean).join(' ');
}

/* A close that needs a reason (the server refuses it without one): the worst level, still broken at the source, no note written yet. */
const incNeedsNote = (i) => i.level === 'crit' && !!i.activeFaults && !(i.note || '').trim();
const INC_NOTE_WHY = 'Sự cố VƯỢT NGƯỠNG còn lỗi ở nguồn: ghi lý do đóng.';

/* Close the ticked incidents with one shared note, INC_BULK_MAX at most; "Hoàn tác" reopens what was closed. An empty note keeps the old ones. */
async function incBulkClose(btn) {
  const all = [...incState.picked].map(Number), ids = all.slice(0, INC_BULK_MAX);
  const rows = ids.map(id => incState.rows.get(String(id))).filter(Boolean), must = rows.some(incNeedsNote);
  const note = await uiPrompt(`Nguyên nhân / cách xử lý chung${must ? '' : ' (có thể để trống)'}`, '', { required: must && INC_NOTE_WHY, title: `Đóng ${fmtInt(ids.length)} sự cố`, okLabel: `Đóng ${fmtInt(ids.length)} sự cố`, maxLength: 2000, multiline: true,
    note: `${incCloseFacts(rows)} Sự cố đóng cho mọi người. Sự cố đã có ghi chú riêng thì giữ ghi chú đó.${all.length > ids.length ? ` Mỗi lần tối đa ${fmtInt(INC_BULK_MAX)}: còn ${fmtInt(all.length - ids.length)} sự cố chưa đóng lần này.` : ''}` });
  if (note === null) return;
  btn.disabled = true;
  const plain = new Set(note.trim() ? ids.filter(id => { const i = incState.rows.get(String(id)); return i && !i.note; }) : []), done = [];      // never overwrite a note written for one incident
  let failed = null;
  for (let n = 0; n < ids.length; n += 6) {
    const res = await Promise.allSettled(ids.slice(n, n + 6).map(id => api.incidents.incidentAction(id, 'resolve', { body: plain.has(id) ? { note } : {} })));
    res.forEach((r, k) => { if (r.status === 'fulfilled') done.push(ids[n + k]); else failed = failed || r.reason; });
  }
  if (!done.length) { btn.disabled = false; uiFail('Chưa đóng được sự cố nào', failed, () => incBulkClose(btn)); return; }
  const next = done.includes(Number(incState.sel)) ? incNextRow(done.map(String)) : '';
  if (next) incPick(next);
  incState.picked.clear();
  uiToast(`Đã đóng ${fmtInt(done.length)} sự cố.${failed ? ` ${fmtInt(ids.length - done.length)} sự cố chưa đóng được: ${failed.message}` : ''}`, { undo: async () => {
    await incUndo(done, 'reopen');
    const noted = done.filter(id => plain.has(id));
    if (noted.length) await incUndo(noted, 'note', { note: '' });
  } });
  incChanged();
}

/* Give the ticked incidents to one person, one request each; the failed ones stay ticked. "Hoàn tác" gives each back to who had it. */
async function incBulkGive(btn, drop) {
  const all = drop ? incPickedGiven() : [...incState.picked], ids = all.slice(0, INC_BULK_MAX), rest = all.slice(INC_BULK_MAX), n = fmtInt(ids.length);
  const who = drop ? '' : await incPickAssignee(Number(ids[0]), '', '', { title: `Giao ${n} sự cố`, ok: `Giao ${n} sự cố`, required: true });
  if (who === null) return;
  btn.disabled = true;
  const was = new Map(ids.map(id => [id, incState.rows.get(id)?.assignee || '']));
  const give = (id, assignee) => api.incidents.incidentAction(Number(id), 'assign', { body: { assignee } });
  const r = await uiRunMany(ids, (id) => give(id, who), { verb: who ? 'Đã giao' : 'Đã bỏ giao', noun: 'sự cố', name: (id) => `#${id}` });
  incState.picked = new Set([...r.failed, ...rest]);
  await incChanged();
  uiToast(`${r.text}${rest.length ? ` Còn ${fmtInt(rest.length)} sự cố đã chọn, chưa giao (mỗi lần tối đa ${fmtInt(INC_BULK_MAX)}).` : ''}`, r.done.length ? { undo: async () => {
    const back = await uiRunMany(r.done, (id) => give(id, was.get(id)), { verb: 'Đã hoàn tác', noun: 'sự cố', name: (id) => `#${id}` });
    await incChanged();
    if (back.failed.length) throw new Error(back.text);
  } } : {});
}

/* The save button stays off until the text differs from what is saved (an empty or unchanged box is not a save);
   `emptyLabel` renames it when saving would remove what is there. */
function incSaveOnChange(input, btn, was, emptyLabel) {
  const label = btn.textContent;
  const sync = () => { btn.disabled = input.value.trim() === was.trim(); btn.textContent = !input.value.trim() && emptyLabel ? emptyLabel : label; };
  input.addEventListener('input', sync);
  sync();
}

/* SDP ticket number: a wrong one stays in the box with its reason. Empty removes the number. */
function incTicketDialog(id, was) {
  const dlg = uiDialog('incTicket', { title: `Số phiếu SDP của sự cố #${id}`, narrow: true });
  dlg.body.innerHTML = `<form novalidate><label class="field"><span>Số phiếu</span><input id="incTicketRef" name="note" maxlength="32" pattern="[A-Za-z0-9#._\\-]{1,32}"
      data-pattern-msg="Chỉ gồm chữ, số và # . _ - (không có dấu cách)." value="${esc(was)}"><span class="field-help">Để trống để gỡ số phiếu.</span></label>
    <p class="src-result" role="status"></p>
    <div class="src-dialog-actions"><button class="btn btn-ghost btn-sm" type="button" data-no>Huỷ</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" type="submit">Lưu</button></div></form>`;
  const form = dlg.body.querySelector('form'), input = $('#incTicketRef', dlg.el), save = (ref) => api.incidents.incidentAction(id, 'ticket', { body: { note: ref } });
  form.querySelector('[data-no]').onclick = () => dlg.close();
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!uiFormValid(form)) return;
    const btn = form.querySelector('[type="submit"]'), ref = input.value.trim();
    btn.disabled = true;
    try {
      await save(ref);
      dlg.close();
      uiToast(ref ? `Đã lưu số phiếu ${ref} cho sự cố #${id}.` : `Đã gỡ số phiếu của sự cố #${id}.`, { undo: async () => { await save(was); renderIncidentsView(); } });
      renderIncidentsView();
    } catch (err) { if (!uiFieldError(form, err)) uiSetStatus(form.querySelector('.src-result'), err.message, 'error'); }
    finally { btn.disabled = false; }
  };
  incSaveOnChange(input, form.querySelector('[type="submit"]'), was, was && 'Gỡ số phiếu');
  dlg.open();
  input.focus();
  input.select();
}

function incBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const reload = () => {
    uiSetHashParams({ id: '', q: incState.q.trim(), sort: incState.sort, ...Object.fromEntries(Object.keys(INC_DEFAULT).map(k => [k, incState[k] === INC_DEFAULT[k] ? '' : incState[k] || 'all'])) });
    renderIncidentsView();
  };
  mount.addEventListener('change', (e) => {
    const pk = e.target.closest('[data-inc-pick]'), all = e.target.closest('[data-inc-pickall]');
    if (pk || all) {      // only the bar changes: rows, focus and the open detail stay
      if (pk) incState.picked[pk.checked ? 'add' : 'delete'](pk.dataset.incPick);
      else {
        incState.picked = new Set(all.checked ? incOpen(incState.list.ordered) : []);
        mount.querySelectorAll('[data-inc-pick]').forEach(x => { x.checked = all.checked; });
      }
      $('#incBulk').innerHTML = incBulkHtml(incState.list.ordered);
      if (all) $('[data-inc-pickall]').focus();
      return;
    }
    const f = e.target.closest('[data-inc-filter]');
    if (f) { incState[f.dataset.incFilter] = f.value; reload(); }
  });
  mount.addEventListener('input', (e) => {
    if (e.target.id !== 'incQ') return;
    incState.q = e.target.value;
    incDrawList();
  });
  mount.addEventListener('click', async (e) => {
    let b;
    if (e.target.closest('[data-inc-pick], .hm-bulk label')) return;      // handled on change; do not open the row
    if ((b = e.target.closest('[data-inc-set]'))) { incState[b.dataset.incSet] = b.dataset.v; reload(); return; }
    if ((b = e.target.closest('[data-inc-xlsx]'))) { incExport(b); return; }
    if ((b = e.target.closest('[data-inc-dl]'))) { ({ pdf: api.incidents.reportPdf, xlsx: api.incidents.reportXlsx })[b.dataset.incDl].download(undefined, `ICO_Su_co_SLA.${b.dataset.incDl}`); return; }
    if (e.target.closest('[data-inc-reset]')) { Object.assign(incState, INC_DEFAULT, { q: '' }); reload(); return; }
    if (e.target.closest('[data-inc-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if ((b = e.target.closest('[data-inc-ai]'))) { incAi(b); return; }
    if ((b = e.target.closest('[data-inc-bulk]'))) { incBulkAck(b, incGroupIds(b.dataset.incBulk)); return; }
    if ((b = e.target.closest('[data-inc-take]'))) {
      const ids = incPickedOpen();
      if (await uiConfirm(`Bạn muốn nhận ${fmtInt(ids.length)} sự cố đã chọn? Có thể hoàn tác ngay sau đó.`, { danger: false, okLabel: `Nhận ${fmtInt(ids.length)} sự cố` })) incBulkAck(b, ids);
      return;
    }
    if ((b = e.target.closest('[data-inc-close]'))) { incBulkClose(b); return; }
    if ((b = e.target.closest('[data-inc-give]'))) { incBulkGive(b); return; }
    if ((b = e.target.closest('[data-inc-ungive]'))) { incBulkGive(b, true); return; }
    if ((b = e.target.closest('[data-inc-less]'))) {      // fold the group again; its first row becomes the selected one
      const id = b.dataset.incLess;
      incState.open.delete(incSameKey(incState.rows.get(id)));
      incState.sel = id;
      $('#incList').innerHTML = incRowsHtml(incState.list.ordered);
      incSelect(id, true);
      return;
    }
    if ((b = e.target.closest('[data-inc-more]'))) {      // unfold one group in place, go to its first new row
      const id = b.dataset.incMore, k = incSameKey(incState.rows.get(id));
      incState.open.add(k);
      $('#incList').innerHTML = incRowsHtml(incState.list.ordered);
      incSelect($(`#inc-${id}`).nextElementSibling.id.slice(4), true);      // focus and selection together: N / E act on the selected row
      return;
    }
    const a = e.target.closest('[data-inc-act]');
    if (a) {
      const id = incState.sel, action = a.dataset.incAct;
      let was = '';
      if (action === 'security') { incSecurityDialog(id); return; }
      if (action === 'fix') { location.hash = uiIsoFixHref({ title: homeCleanTitle(incState.detail.title), source: `Sự cố #${id}`, incident: id }); return; }
      if (action === 'note' || action === 'resolve') {      // the saved note, read first when E is faster than the pane: an empty box would overwrite it
        try { was = (incState.detail && String(incState.detail.id) === String(id) ? incState.detail : await api.incidents.incident(id)).note || ''; }
        catch (err) { uiFail(`Chưa đọc được ghi chú của sự cố #${id}`, err); return; }
      }
      let body = {};
      if (action === 'assign') {
        const r = incState.rows.get(String(id)) || {}, who = await incPickAssignee(id, r.assignee, r.assigneeName);
        if (who === null || who === (r.assignee || '')) return;      // nothing changed: no write, no success message
        body = { assignee: who };
      } else if (action === 'ticket') {
        incTicketDialog(id, (incState.detail && String(incState.detail.id) === String(id) && incState.detail.ticketRef) || '');
        return;
      } else if (action === 'note') {
        const asked = uiPrompt('Nguyên nhân / cách xử lý', was, { title: `Ghi cách xử lý sự cố #${id}`, okLabel: 'Lưu', maxLength: 2000, multiline: true });
        incSaveOnChange($('#uiPromptInput'), $('#uiPrompt [type="submit"]'), was, was.trim() && 'Xoá ghi chú');
        const note = await asked;
        if (note === null) return;
        body = { note };
      } else if (action === 'resolve') {
        const row = (incState.detail && String(incState.detail.id) === String(id) ? incState.detail : incState.rows.get(String(id))) || {};
        const note = await uiPrompt('Nguyên nhân / cách xử lý', was, { required: incNeedsNote({ ...row, note: '' }) && INC_NOTE_WHY, title: `Đóng sự cố #${id}`, note: `${incCloseFacts([row])} Sự cố đóng cho mọi người. Ghi chú này hiện lại ở Sự cố tương tự khi gặp lần sau.`, okLabel: 'Đóng sự cố', maxLength: 2000, multiline: true });
        if (note === null) return;
        body = { note };
      }
      try {
        const who = (incState.rows.get(String(id)) || {}).assignee || '';
        const next = action === 'resolve' ? incNextRow([String(id)]) : '';
        const r = await api.incidents.incidentAction(id, action, { body });
        if (next) incPick(next);
        const redo = action === 'note' ? renderIncidentsView : incChanged;      // a note does not move counts or timings
        const [text, back, backBody] = {
          ack: ['Đã nhận', 'unack'], resolve: ['Đã đóng', 'reopen'], unack: ['Đã bỏ nhận', 'ack'], reopen: ['Đã mở lại'],
          assign: [body.assignee ? `Đã giao cho ${r.assigneeName || r.assignee}:` : 'Đã bỏ giao', 'assign', { assignee: who }],
          note: ['Đã lưu cách xử lý', 'note', { note: was }],
        }[action];
        uiToast(`${text} sự cố #${id}.`, back ? { undo: async () => {
          try {
            await api.incidents.incidentAction(id, back, { body: backBody || {} });
            if (action === 'resolve') {      // put the note back too, then return to the reopened row
              incPick(String(id));
              if (body.note.trim() !== was.trim()) await api.incidents.incidentAction(id, 'note', { body: { note: was } });
            }
          } finally { await redo(); }      // a half-done undo still shows where things stand
        } } : {});
        redo();
      }
      catch (err) { uiFail(`Chưa ${{ ack: 'nhận được', resolve: 'đóng được', unack: 'bỏ nhận được', reopen: 'mở lại được', assign: 'giao được', note: 'lưu được cách xử lý của' }[action]} sự cố #${id}`, err, () => a.click()); }
      return;
    }
    const row = e.target.closest('[data-inc]');
    if (row && !e.target.closest('a')) incSelect(row.dataset.inc, false, true);
  });
  mount.addEventListener('keydown', (e) => {
    const inList = e.target.closest('#incList'), inDetail = !inList && e.target.closest('#incDetail') && !e.target.closest('input, select, textarea, [role="menu"]');
    if (!(inList || inDetail) || (/^[ en]$/i.test(e.key) && e.target.matches('[data-inc-pick]'))) return;      // on a tick box Space ticks; E / N would act on another row
    // E closes, N picks up the selected incident: the same keys and order as the inbox (E = xong)
    if (inList && e.key === ' ' && !e.target.matches('input, button, a')) {      // Space ticks the selected row (Enter opens it)
      e.preventDefault();
      $(`#incList [data-inc-pick="${CSS.escape(String(incState.sel))}"]`)?.click();
      return;
    }
    const act = !e.ctrlKey && !e.metaKey && !e.altKey && { e: 'resolve', n: 'ack' }[e.key.toLowerCase()];
    const btn = act && $(`#incDetail [data-inc-act="${act}"]`);
    if (btn) { e.preventDefault(); btn.click(); return; }
    if (act && !btn && incState.sel && String(incState.detail?.id) !== incState.sel) { incState.pend = act; return; }
    if (inList) { uiListKeys(e, 'inc', incState.sel, incSelect, () => uiFocusDetail('#incDetail')); return; }
    const step = !e.ctrlKey && !e.metaKey && !e.altKey && { j: 1, k: -1 }[e.key.toLowerCase()];      // J / K go on from the detail pane too
    const rows = step ? [...$('#incList').querySelectorAll('[data-inc]')] : [];
    const next = rows[rows.findIndex(r => r.dataset.inc === String(incState.sel)) + step];
    if (next) { e.preventDefault(); incSelect(next.dataset.inc, true); }
  });
}

/* =========================================================
   Vận hành → Nhật ký thay đổi (ICO v2 G6): vCenter events (ai · gì · khi nào) + snapshot changes no event explains.
   Data: changes?kind=&user=&q=&days= (owner filter added by apiRequest), ci/<id>/changes.
   ========================================================= */
const chgState = { kind: '', user: '', q: '', days: '7', ci: '', followed: '' };      // followed: only changes with an incident within 24 h (filtered here)
let chgList = null;      // last result, kept out of chgState (that object builds the query + hash)
const chgSt = { sel: '', link: '', dseq: 0, lseq: 0, t: 0, fail: null };      // list → detail state (uiListEntry); sel is not a filter, so it stays out of chgState

/* One change row: object (+ IP for VMs, rule 9), what, who, when. Shared by the page, the entity card and the incident page. */
const CHG_FOLLOWED = '◆ Có sự cố trong 24 giờ sau';
const chgObj = (c) => (c.ci ? `<a href="#/entity?type=ci&id=${encodeURIComponent(c.ci.id)}">${esc(c.object || c.ci.name)}</a>` : esc(c.object || 'không rõ'));
const chgWho = (c) => c.user || (c.source === 'snapshot' ? 'không rõ (so sánh snapshot)' : 'hệ thống');
function chgRowHtml(c) {
  const obj = chgObj(c);
  return `<tr><td>${c.at ? esc(uiDateTime(c.at, 'short')) : uiTag('snapshot')}</td><td>${uiTag(c.kindLabel)}</td>
    <td>${obj}${c.vcenterKey ? `<span class="muted-sub">${esc(uiVcName(c.vcenterKey))}</span>` : ''}</td><td class="mono">${c.ip ? esc(c.ip) : '<span class="muted-sub">chưa có</span>'}</td>
    <td>${esc(chgWho(c))}</td>
    <td>${c.followedByIncident === true ? `${uiTag(CHG_FOLLOWED)} ` : ''}${esc(chgMsg(c))}</td></tr>`;
}

function chgListHtml(items) {
  if (!items.length) return uiEmpty('Chưa có thay đổi.');
  return `<div class="table-scroll"><table class="data-table"><thead><tr><th>Lúc</th><th>Thay đổi</th><th>Đối tượng</th><th>IP</th>
    <th>Người thực hiện</th><th>Chi tiết</th></tr></thead><tbody>${items.map(chgRowHtml).join('')}</tbody></table></div>`;
}

function chgFailTable(title, head, rows) {
  const pct = (r) => (r.pct == null ? UI_DASH : `${uiNumber(r.pct, 1)} %`);
  return `<div><div class="muted-sub"><b>${esc(title)}</b></div><div class="table-scroll" role="region" tabindex="0" aria-label="${esc(title)}">
    <table class="data-table" data-ui-sort><thead><tr><th>${esc(head)}</th><th class="num">Thay đổi</th><th class="num">Có sự cố sau</th><th class="num">Tỷ lệ</th></tr></thead>
    <tbody>${rows.map(r => `<tr><td data-v="${esc(r.sort ?? r.name)}">${esc(r.name)}</td><td class="num">${uiNumber(r.changes)}</td><td class="num">${uiNumber(r.failed)}</td><td class="num" data-v="${r.pct ?? ''}">${pct(r)}</td></tr>`).join('')
      || `<tr><td colspan="4">${UI_DASH}</td></tr>`}</tbody></table></div></div>`;
}

function chgFailHtml(f) {
  if (!f || !f.total.changes) return '';
  const t = f.total, max = Math.max(1, ...f.byHour.map(h => h.changes));
  const hours = f.byHour.map(h => `<div class="chg-hour" title="${esc(`${h.hour} giờ: ${h.changes} thay đổi, ${h.failed} có sự cố sau`)}">
    <span class="chg-bar" style="height:${Math.round(h.changes * 100 / max)}%"><i style="height:${h.changes ? Math.round(h.failed * 100 / h.changes) : 0}%"></i></span><small>${h.hour}</small></div>`).join('');
  return `<details class="panel"><summary class="panel-title">Thay đổi có sự cố sau: ${uiNumber(t.failed)} / ${uiNumber(t.changes)} trong 12 tháng</summary>
    <p class="panel-sub">${t.pct == null ? '' : `${uiNumber(t.pct, 1)} % thao tác có sự cố sau. `}Thao tác có người thực hiện được tính khi nó là thao tác gần nhất trên cùng đối tượng trước một sự cố mở trong ${uiNumber(f.windowHours)} giờ (không tính DRS / HA, không lan sang host / cluster, chưa tính ${uiNumber(f.windowHours)} giờ gần nhất). Trùng thời điểm, chưa phải nguyên nhân.</p>
    <div class="chg-fail-grid">
      ${chgFailTable('Theo tháng', 'Tháng', f.byMonth.filter(r => r.changes).map(r => ({ ...r, sort: r.month, name: `${r.month.slice(5)}/${r.month.slice(0, 4)}` })))}
      ${chgFailTable('Theo loại thay đổi', 'Loại', f.byKind.map(r => ({ ...r, name: r.label })))}
      ${chgFailTable('Theo cluster (10 cao nhất)', 'Cluster', f.byCluster.map(r => ({ ...r, name: r.cluster })))}
    </div>
    <div class="muted-sub"><b>Theo giờ trong ngày (giờ Việt Nam)</b> — chiều cao = số thay đổi, phần đậm = có sự cố sau</div>
    <div class="chg-hours" role="img" aria-label="Số thay đổi theo giờ trong ngày">${hours}</div></details>`;
}

/* Server-grouped counts (never cut at 1.000): one point per lane and hour / day; ◆ = some change in it had an incident on the same object within 24 h. */
function chgTimelineHtml(d) {
  const tl = d.timeline, f = d.followed;
  if (!tl || !tl.points.length) return '';
  const unit = tl.bucketMinutes === 60 ? 'giờ' : 'ngày';
  const sentence = f && f.actions >= 5 ? `${fmtInt(f.followed)} / ${fmtInt(f.actions)} thao tác của người (${fmtInt(d.days)} ngày, trừ ${fmtInt(f.windowHours)} giờ cuối) có sự cố trên cùng đối tượng trong ${fmtInt(f.windowHours)} giờ sau (${uiNumber(f.pct, 1)} %). Con số này tính trên mọi thao tác trong phạm vi, không theo bộ lọc loại / người.` : '';
  return `<details class="panel" id="chgTimeline"><summary class="panel-title">Biểu đồ theo thời gian</summary>
    ${uiTimelineHtml({ note: d.truncated ? 'Danh sách ở trên chỉ có 1.000 thay đổi mới nhất; đồ thị đếm đủ.' : '', legend: [CHG_FOLLOWED], levels: false,
      read: `Mỗi điểm là số thay đổi của một nhóm trong cùng ${unit}${unit === 'ngày' ? ' (ngày theo giờ Việt Nam)' : ''}. Hình ◆ = có ít nhất một thao tác có sự cố trên cùng đối tượng trong 24 giờ sau; danh sách ở trên có đủ chi tiết.` })}
    ${sentence ? `<p>${esc(sentence)}</p>` : ''}</details>`;
}

function chgDrawTimeline(d) {
  const root = $('#chgTimeline');
  if (!root) return;
  const tl = d.timeline, size = tl.bucketMinutes * 6e4, day = size === 864e5;
  const pts = tl.points.map(p => ({ t: Date.parse(p.t), lane: p.lane, level: '', n: p.n, followed: p.followed,
    tip: `${tl.lanes[p.lane]}: ${fmtInt(p.n)} thay đổi · ${uiDateTime(p.t, day ? 'date' : 'short')} ${uiTimelineLabel(size)}${p.followed ? `\n${fmtInt(p.followed)} có sự cố trong 24 giờ sau` : ''}` }));
  // the axis runs over whole buckets: from the first bucket's start to the end of the last one (or now, when the data was read a while ago)
  const min = Math.min(Date.parse(tl.since), ...pts.map(p => p.t)), max = Math.max(Date.parse(tl.until), Date.now(), ...pts.map(p => p.t + size));
  uiTimelineDraw(root, tl.lanes, pts, { min, max, bucket: size, symbol: (x) => (x.followed ? 'diamond' : 'circle'), describedBy: 'chgList' });
}

/* The headline: how many, how many led to an incident, and which kind / person / object changed most. */
function chgSummary(items, truncated) {
  const top = (key) => {
    const n = new Map();
    items.forEach(c => { const k = key(c); if (k) n.set(k, (n.get(k) || 0) + 1); });
    return [...n].sort((a, b) => b[1] - a[1])[0];
  };
  const bad = items.filter(c => c.followedByIncident === true).length;
  const kind = top(c => c.kindLabel), user = top(c => c.user), obj = top(c => c.object || c.ci?.name);
  const ip = obj && items.find(c => (c.object || c.ci?.name) === obj[0] && c.ip)?.ip;      // a VM keeps its IP beside the name
  const points = [user && `Người thao tác nhiều nhất: ${user[0]} (${uiNumber(user[1])})`,
    obj && obj[1] > 1 && `Đối tượng đổi nhiều nhất: ${obj[0]}${ip ? ` (${ip})` : ''}, ${uiNumber(obj[1])} lần`].filter(Boolean);
  return { bad, points, text: `${uiNumber(items.length)} thay đổi${truncated ? ' mới nhất' : ''}${bad ? `, ${uiNumber(bad)} có sự cố trong 24 giờ sau` : ''}${kind ? `; nhiều nhất: ${kind[0]} (${uiNumber(kind[1])})` : ''}.` };
}

/* One list row: kind + object, time, then vCenter · IP (VMs, rule 9) · who · what. ◆ = an incident followed within 24 hours. */
function chgOptionHtml(c, gutter) {      // gutter: only when some row has a following incident
  const vm = c.objectType === 'vm', sel = String(c.id) === chgSt.sel;
  const meta = [c.vcenterKey && uiVcName(c.vcenterKey), vm ? c.ip || 'chưa có' : '', c.user || 'hệ thống', chgMsg(c).slice(0, 120)].filter(Boolean).map(esc).join(' · ');
  const bad = c.followedByIncident === true;
  const flag = bad ? ` ${uiTag('◆ Có sự cố sau')}` : '';
  return `<li class="hm-row" role="option" id="chg-${c.id}" data-chg-open="${c.id}" aria-selected="${sel}">${gutter ? `<span class="hm-lv ${bad ? 'lv-warn' : 'lv-none'}" aria-hidden="true"></span>` : ''}
    <span class="hm-t">${uiTag(c.kindLabel)} ${esc(c.object || (c.ci && c.ci.name) || 'không rõ')}${flag}</span><span class="hm-r">${esc(uiDateTime(c.at, 'short'))}</span><span class="hm-m">${meta}</span></li>`;
}

const chgShown = (d) => (chgState.followed ? d.items.filter(c => c.followedByIncident === true) : d.items);
const chgFollowedBtn = (text, cls) => `<button class="${cls}" type="button" data-chg-followed aria-pressed="${!!chgState.followed}">${esc(text)}</button>`;

/* The parts that follow the data (headline, list, chart); the filter boxes stay, so typing in "Tìm" is never interrupted. */
function chgDraw(how, keep) {
  const d = chgList, sum = chgSummary(d.items, d.truncated), items = chgShown(d);
  const action = sum.bad ? chgFollowedBtn(chgState.followed ? 'Xem mọi thay đổi' : `Xem ${fmtInt(sum.bad)} thay đổi có sự cố sau`, 'btn btn-secondary btn-sm') : '';
  const narrowed = [chgState.kind && (d.kinds.find(k => k.key === chgState.kind) || {}).label, chgState.user, chgState.q && `tìm “${chgState.q}”`,
    chgState.ci && `CI #${chgState.ci}`, chgState.followed && 'chỉ thay đổi có sự cố sau'].filter(Boolean), gutter = items.some(c => c.followedByIncident === true);
  $('#chgHead').innerHTML = uiVerdict(sum.bad ? 'warn' : 'info', [incDaysText(chgState.days), narrowed.length && 'theo bộ lọc'].filter(Boolean).join(' · '),
    !d.items.length && narrowed.length ? 'Không có thay đổi khớp bộ lọc.' : sum.text, sum.points, 'Kết luận nhật ký thay đổi', action);
  $('#chgResults').innerHTML = `${uiFilterLine(narrowed, 'data-chg-clear')}<section class="hm-split hm-sheet cp-split" data-sel-param="sel" aria-label="Thay đổi"><div class="hm-list">
        ${items.length ? `<ul class="hm-rows${gutter ? '' : ' no-lv'}" id="chgList" role="listbox" tabindex="0" aria-label="Thay đổi">${items.map(c => chgOptionHtml(c, gutter)).join('')}</ul>` : chgNarrowed() ? uiEmpty('Không có thay đổi khớp bộ lọc.', '<button class="btn btn-secondary btn-sm" type="button" data-chg-clear>Xoá bộ lọc</button>') : uiEmpty('Chưa có thay đổi.')}
        <p class="hm-hint"><span>${fmtInt(items.length)} thay đổi</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span>${uiInfo('Đọc từ event vCenter (chỉ đọc). Người thực hiện là tài khoản vCenter; DRS / HA ghi là hệ thống. Bấm một dòng để xem sự cố đi kèm và thay đổi lân cận.', 'Nhật ký thay đổi')}</p>${d.truncated ? '<p class="muted-sub">Chỉ hiện 1.000 thay đổi mới nhất — thu hẹp bộ lọc.</p>' : ''}</div>
        <div class="hm-detail" id="chgDetail" aria-live="polite">${uiEmpty('Chọn một thay đổi ở danh sách bên trái.')}</div></section>${chgTimelineHtml(d)}`;
  chgDrawTimeline(d);
  refreshIcons();
  chgSt.sel = uiListSettle('#chgList', 'chgOpen', chgSt.sel, how === 'pick', keep);      // D7: a change outside the list keeps its pane (and sheet)
  if (chgSt.sel) { chgOpen(chgSt.sel, how === 'deep'); if (how === 'deep') uiRevealSplit($('#changesMount')); }
  else if (uiHashParams().get('sel')) uiSetHashParams({ sel: '' });
  uiPhoneRows($('#chgList'));
}

/* how: 'deep' = entered with ?sel= naming another change (phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = a sheet is open under the redraw. live = typing in "Tìm": no spinner, only the results are drawn again. */
async function renderChangesView({ live = false } = {}) {
  const mount = $('#changesMount');
  if (!mount) return;
  chgBind(mount);
  const hp = uiHashParams(), id = /^\d+$/.test(hp.get('sel') || '') ? hp.get('sel') : '';
  for (const k of ['q', 'kind', 'user', 'days', 'ci', 'followed']) if (hp.has(k) && (k !== 'ci' || /^\d+$/.test(hp.get(k)))) chgState[k] = hp.get(k);     // ?q=<tên đối tượng> · kind · user · days · followed=1
  let how = uiListEntry(chgSt, id);
  if (how === 'pick' && mount.querySelector('.hm-split.hm-open')) how = 'keep';
  const keep = uiSheetKeep(mount);
  if (!live) mount.innerHTML = uiLoading();
  const seq = ++chgSt.lseq;
  try {
    const { followed, ...query } = chgState;
    const [d, fail] = await Promise.all([api.changes.changeLog({ query: new URLSearchParams(Object.entries(query).filter(([, v]) => v)) }),
      live ? chgSt.fail : api.changes.changeFailure().catch(() => null)]);       // the failure panel is optional: no panel when it fails
    if (seq !== chgSt.lseq) return;      // a newer filter change is drawing
    chgList = d;
    chgSt.fail = fail;
    if (how === 'deep') chgSt.link = '';
    if (!live || !$('#chgResults')) {
      const on = [chgState.kind, chgState.user, chgState.days !== '7', chgState.followed].filter(Boolean).length;
      mount.innerHTML = `<div id="chgHead"></div>
    <section class="panel"><h2 class="sr-only">Nhật ký thay đổi</h2>
      <div class="ui-listbar"><label class="field"><span>Tìm</span><input type="search" data-chg-q value="${esc(chgState.q)}" maxlength="80" placeholder="Tên, IP"></label>
        ${uiPhoneFold(`${chgFollowedBtn('Có sự cố sau', `hm-chip${chgState.followed ? ' active' : ''}`)}
        <label class="field"><span>Thay đổi</span><select data-commit data-chg-filter="kind">${uiOption('', 'Mọi loại', chgState.kind)}${d.kinds.map(k => uiOption(k.key, k.label, chgState.kind)).join('')}</select></label>
        <label class="field"><span>Người thực hiện</span><select data-commit data-chg-filter="user">${uiOption('', 'Mọi người', chgState.user)}${d.users.map(u => uiOption(u, u, chgState.user)).join('')}</select></label>
        <label class="field"><span>Thời gian</span><select data-commit data-chg-filter="days">${INC_DAYS.map(([v, t]) => uiOption(v, t, chgState.days)).join('')}</select></label>
        ${uiXlsxButton('data-chg-xlsx', d.items.length)}`, { active: on })}</div>
      ${chgState.ci ? `<p class="muted-sub">Đang lọc theo CI #${esc(chgState.ci)} · <button class="btn btn-ghost btn-sm" type="button" data-chg-clear-ci>Bỏ lọc</button></p>` : ''}
      <div id="chgResults"></div></section>
    ${d.snapshot.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Chỉ thấy qua so sánh snapshot</div>
      <p class="panel-sub">VM thêm / bớt / đổi cấu hình giữa hai lần đồng bộ mà không có event tương ứng (event đã quá hạn lưu của vCenter hoặc chưa đọc).</p>
      ${chgListHtml(d.snapshot)}</section>` : ''}${chgFailHtml(fail)}`;
    }
    chgDraw(how, keep);
  } catch (err) { mount.innerHTML = uiError(err.message); keep(); }
}

/* Any page filter narrower than the widest view (what "Xoá lọc" resets): then it may be what leaves the open change out of the list. */
const chgNarrowed = () => !!(chgState.kind || chgState.user || chgState.q || chgState.ci || chgState.followed || chgState.days !== INC_DAYS[INC_DAYS.length - 1][0]);

/* The vCenter event fields worth showing (vcenter/events.py); eventType and empty values are left out. */
const CHG_DETAIL_LABEL = { host: 'Host', alarm: 'Cảnh báo', from: 'Từ mức', to: 'Sang mức', fromHost: 'Từ host', toHost: 'Sang host' };
const chgIncLink = (n, word = 'sự cố') => `<a href="#/incidents?id=${encodeURIComponent(n)}">${word} #${esc(n)}</a>`;
const chgPickBtn = (id, text) => `<button class="btn btn-ghost btn-sm" type="button" data-chg-open="${esc(id)}">${esc(text)}</button>`;

/* Does the change lead to an incident? One sentence per case (F2); the 24-hour window is the one of the failure panel. */
function chgVerdictHtml(d) {
  const { item: c, incidents } = d;
  if (c.followedByIncident === true) {
    const i = incidents.find(x => x.creditedChangeId === c.id);
    return `<p>Có ${i ? chgIncLink(i.id) : 'sự cố'} mở trong 24 giờ sau thay đổi này, trên đối tượng này (sự cố có sự kiện của chính nó). Trùng thời điểm, chưa phải nguyên nhân.</p>`;
  }
  if (c.followedByIncident === false) {
    return incidents.length ? incidents.map(i => `<p>Sự cố #${esc(i.id)} mở sau thay đổi này; ICO gắn nó với thao tác gần hơn.
      ${i.creditedChangeId ? chgPickBtn(i.creditedChangeId, 'Xem thay đổi đó') : ''}</p>`).join('')
      : '<p>Không có sự cố nào trên đối tượng này trong 24 giờ sau.</p>';
  }
  if (c.followedReason === 'recent') return `<p>${incidents.length ? 'Đã có sự cố mở sau thay đổi này; chưa chốt vì chưa đủ 24 giờ.' : 'Chưa đủ 24 giờ để kết luận.'}</p>`;
  return `<p>${c.followedReason === 'no_user' ? 'Không tính vào tỷ lệ: không có người thực hiện (DRS / HA / hệ thống).' : 'Không tính vào tỷ lệ: đây là sự kiện của hạ tầng, không phải thao tác thay đổi.'}</p>`;
}

/* The pane of one change: what, who, verdict, the incidents that followed, the other changes on the same object. */
function chgDetailHtml(d) {
  const { item: c, incidents, ownIncident: own, nearby } = d, vm = c.objectType === 'vm';
  const obj = chgObj(c);
  const extra = Object.entries(c.detail || {}).filter(([k, v]) => CHG_DETAIL_LABEL[k] && v != null && v !== '')
    .map(([k, v]) => [CHG_DETAIL_LABEL[k], esc(typeof v === 'object' ? JSON.stringify(v) : String(v))]);
  const incTable = incidents.length ? `<div class="hm-d-sec"><h4>Sự cố trong 24 giờ sau</h4><ul class="home-list">${incidents.map(i => `<li class="home-item"><div class="home-item-main">
        <a href="#/incidents?id=${encodeURIComponent(i.id)}">#${esc(i.id)} ${esc(i.title)}</a>
        <p class="home-item-detail">${uiLevelPill(i.level)} ${uiTag(INC_STATUS[i.status] || i.status)} mở ${esc(uiDateTime(i.openedAt, 'short'))}</p></div></li>`).join('')}</ul></div>` : '';
  const near = nearby.length ? `<div class="hm-d-sec chg-near"><h4>Thay đổi khác trên đối tượng (± 24 giờ)</h4><ul class="en-links">${nearby.map(n => `<li>${chgPickBtn(n.id, `${uiDateTime(n.at, 'short')} · ${n.kindLabel} · ${chgWho(n)}${n.objectType === 'vm' ? ` · ${n.ip || 'chưa có IP'}` : ''}`)}</li>`).join('')}</ul></div>` : '';
  return `${uiDetailHead(`${esc(c.kindLabel)} · ${obj}`, `${vm ? `${uiVmIp(c.ip)} · ` : ''}${esc(c.vcenterKey ? uiVcName(c.vcenterKey) : '')}`, '')}
    ${uiDl([['Lúc', esc(uiDateTime(c.at, 'full'))], ['Người thực hiện', esc(chgWho(c))],
      ['Chi tiết', `${esc(chgMsg(c) || '—')}${c.detail?.eventType ? uiInfo(`Tên sự kiện vCenter: ${c.detail.eventType}`, 'Tên sự kiện gốc') : ''}`], ...extra])}
    ${chgVerdictHtml(d)}${own ? `<p>Sự kiện này thuộc ${chgIncLink(own.id)}.</p>` : ''}${incTable}${near}`;
}

/* Show one change in the pane (phones: the sheet); a late answer of an older pick is dropped (dseq). */
async function chgOpen(key, open, focus) {
  const pane = uiPaneOpen({ detail: '#chgDetail', list: '#chgList', attr: 'chgOpen', key, params: { sel: key }, open, focus, back: 'data-chg-back' });
  if (!pane) return;
  const { box, out, bar } = pane, seq = ++chgSt.dseq;
  chgSt.sel = key;
  box.innerHTML = `${bar}${uiLoading()}`;
  let d;
  try { d = await api.changes.changeDetail(key); }
  catch (err) { if (seq === chgSt.dseq) { box.innerHTML = `${bar}${uiError(err.message)}`; refreshIcons(); } return; }
  if (seq !== chgSt.dseq) return;
  box.innerHTML = `${bar}${out ? uiOutOfList(chgNarrowed() ? 'data-chg-clear' : '') : ''}${chgDetailHtml(d)}`;
  refreshIcons();
}

/* Same cells as chgRowHtml, as text; a VM row keeps its IP column. */
async function chgExport(btn) {
  const d = chgList;
  await uiExportList({ btn, filename: 'ICO_Nhat_ky_thay_doi', title: 'Nhật ký thay đổi',
    cols: [{ key: 'at', label: 'Lúc' }, { key: 'kind', label: 'Thay đổi' }, { key: 'object', label: 'Đối tượng' }, { key: 'vcenter', label: 'vCenter' }, { key: 'ip', label: 'IP' },
      { key: 'user', label: 'Người thực hiện' }, { key: 'message', label: 'Chi tiết' }],
    rows: chgShown(d).map(c => ({ at: c.at ? uiDateTime(c.at, 'full') : 'snapshot', kind: c.kindLabel, object: c.object || (c.ci && c.ci.name) || 'không rõ', vcenter: c.vcenterKey || '', ip: c.ip || '',
      user: c.user || (c.source === 'snapshot' ? 'không rõ (so sánh snapshot)' : 'hệ thống'), message: chgMsg(c) })),
    notes: [['Thay đổi', chgState.kind && (d.kinds.find(k => k.key === chgState.kind) || {}).label], ['Người thực hiện', chgState.user], ['Thời gian', incDaysText(chgState.days)],
      ['Tìm đối tượng', chgState.q], ['Mã CI', chgState.ci], chgState.followed && ['Lọc', 'Chỉ thay đổi có sự cố trong 24 giờ sau'], d.truncated && ['Giới hạn', `Chỉ gồm ${fmtInt(d.items.length)} thay đổi mới nhất.`]] });
}

function chgBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.matches('[data-chg-q]')) return;
    chgState.q = e.target.value.trim(); chgSt.sel = ''; uiSetHashParams({ q: chgState.q, sel: '' });
    clearTimeout(chgSt.t);
    chgSt.t = setTimeout(() => renderChangesView({ live: true }), 300);
  });
  mount.addEventListener('change', async (e) => {
    const f = e.target.closest('[data-chg-filter]');
    if (!f) return;
    const key = f.dataset.chgFilter;
    chgState[key] = f.value.trim(); chgSt.sel = ''; uiSetHashParams({ ...chgState, sel: '' });
    await renderChangesView();
    if (document.activeElement === document.body) mount.querySelector(`[data-chg-filter="${key}"]`)?.focus();
  });
  mount.addEventListener('click', (e) => {
    if (e.target.closest('[data-chg-followed]')) {      // filtered on the loaded list: no reload
      chgState.followed = chgState.followed ? '' : '1';
      chgSt.sel = ''; uiSetHashParams({ followed: chgState.followed, sel: '' });
      mount.querySelectorAll('.hm-chip[data-chg-followed]').forEach(b => { b.setAttribute('aria-pressed', !!chgState.followed); b.classList.toggle('active', !!chgState.followed); });
      chgDraw('pick', uiSheetKeep(mount));
      return;
    }
    const xl = e.target.closest('[data-chg-xlsx]');
    if (xl) { chgExport(xl); return; }
    if (e.target.closest('[data-chg-clear-ci]')) { chgState.ci = ''; chgSt.sel = ''; uiSetHashParams({ ...chgState, sel: '' }); renderChangesView(); return; }
    if (e.target.closest('[data-chg-clear]')) {      // keep the open change; widen the period to the longest one
      Object.assign(chgState, { kind: '', user: '', q: '', ci: '', followed: '', days: INC_DAYS[INC_DAYS.length - 1][0] });
      uiSetHashParams(chgState);
      renderChangesView();
      return;
    }
    if (e.target.closest('[data-chg-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    const row = e.target.closest('[data-chg-open]');
    if (row && !e.target.closest('a')) chgOpen(row.dataset.chgOpen, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#chgList')) return;
    uiListKeys(e, 'chgOpen', chgSt.sel, (k) => chgOpen(k, false, true), () => uiFocusDetail('#chgDetail'));
  });
}
