/* =========================================================
   Trang chủ "Hôm nay cần làm" (bản tin + thẻ miền + Inbox),
   Lịch việc & nhắc hạn, Đợt thanh toán, kết quả Quy hoạch
   trên màn hình — super app SA2 (docs/design/super-app.md §2.2).
   Items come from api.home.getInbox (filtered by role server-side).
   ========================================================= */

const homeRows = () => (matchMedia('(max-width:1023px)').matches ? 5 : 20);   // rows per level group before "Xem thêm"
const HOME_EVENTS = 5;           // related events shown before "Xem thêm"
const homeState = { show: 'open', view: 'open', level: '', source: '', data: null, brief: null, bound: false, prefsLoaded: false, more: {}, picked: new Set(),
  selected: '', assignees: null };
const agState = { days: 120, kind: '', data: null, bound: false };
const HOME_LEVEL_TONE = { crit: 'crit', bad: 'bad', warn: 'warn', task: 'na', info: 'na' };
const HOME_LEVEL_TEXT = { crit: 'VƯỢT NGƯỠNG', bad: 'CẢNH BÁO', warn: 'THEO DÕI', task: 'Chờ xử lý', info: 'Thông tin' };
const HOME_GROUPS = ['crit', 'bad', 'warn', 'task', 'info'].map(l => [l, UI_GROUP_LABEL[l]]);
const HOME_RANK = Object.fromEntries(HOME_GROUPS.map(([l], n) => [l, n]));
const HOME_VIEWS = [['open', 'Cần xử lý'], ['mine', 'Giao cho tôi'], ['unassigned', 'Chưa ai nhận'], ['done', 'Đã xong']];
/* Who handles an item, one rule for the tabs, the rows and the verdict: the inbox assignee, else whoever picked up
   its open incident ("Nhận" = status acked, the same "chưa ai nhận" as the Sự cố page). Assigned-only incidents still
   count as nobody's, their name is shown; a closed incident no longer covers the item. */
function homeHandler(i) {
  if (i.assignee) return { name: i.assignee.displayName, user: i.assignee.username };
  const inc = i.incident;
  return inc && inc.status === 'acked' ? { name: inc.assigneeName || inc.assignee || inc.ackedBy || 'đã nhận', user: inc.assignee || '' } : null;
}
const homeMine = (i, me) => !!me && ((i.assignee && i.assignee.username === me) || (!i.assignee && i.incident && i.incident.status !== 'resolved' && i.incident.assignee === me));
const HOME_SOURCE_PAGE = { capacity: 'dashboard', backup: 'bk-overview', license: 'lic-assess', spend: 'spend-overview' };
const AG_KIND = { opex: 'Opex hết hạn', payment: 'Đợt thanh toán', license: 'License hết hạn', quote: 'Báo giá hết hiệu lực', drill: 'Diễn tập khôi phục', credential: 'Key nguồn hết hạn', milestone: 'Mốc dự án' };

/* Link to a page, keeping a ?query (e.g. code=OPX-…) that the page reads from the hash. */
function homeLink(page, query) {
  const route = typeof PAGE_ROUTE !== 'undefined' ? PAGE_ROUTE[page] : null;
  return `#/${route ? route.path : page}${query ? `?${query}` : ''}`;
}

/* Drill-down target of a link / event: an app page (page + query) or an entity card. */
function homeJump(x) {
  if (x.entity && x.entity.name) return uiEntityHref(x.entity.type, x.entity.name, x.entity.vc);
  return x.page ? homeLink(x.page, x.query) : '';
}

const HOME_EVENT_TEXT = { crit: 'VƯỢT NGƯỠNG', bad: 'CẢNH BÁO', warn: 'THEO DÕI', ok: 'AN TOÀN', na: 'Thông tin' };

/* Deep dive of one item: key facts, the concrete events behind it (alerts, failed jobs, sensors, parts), jumps. */
function homeDrillHtml(i) {
  const facts = (i.facts || []).filter(f => f && f.value !== null && f.value !== undefined && f.value !== '');
  const events = i.events || [];
  const ext = (l) => typeof l.href === 'string' && /^https:\/\//.test(l.href);     // external link (vSphere Client)
  const ciLink = (id) => ({ label: 'Thẻ đối tượng', page: 'entity', query: `type=ci&id=${encodeURIComponent(id)}` });
  const links = (i.links || []).concat(i.ciId ? [ciLink(i.ciId)] : []).filter(l => (ext(l) || homeJump(l)) && !(i.incident && l.page === 'incidents'));
  const factHtml = facts.length ? `<div class="hm-d-sec"><h4>Chi tiết</h4><dl class="bk-facts hm-facts">${facts.map(f => `<div><dt>${esc(f.label)}</dt><dd>${
    f.kind === 'datetime' ? uiDateTime(f.value) : typeof f.value === 'number' ? esc(fmtNum(f.value, 0)) : esc(String(f.value))}</dd></div>`).join('')}</dl></div>` : '';
  const evItem = (e) => {
    const href = homeJump(e), lv = HOME_EVENT_TEXT[e.level] ? e.level : 'na';
    const body = `<span class="hm-lv lv-${esc(lv)}" aria-hidden="true"></span><span class="sr-only">${esc(HOME_EVENT_TEXT[lv])}: </span>
      <span class="hm-ev-t">${esc(e.title)}${e.ip ? ` <span class="muted-sub">${esc(e.ip)}</span>` : ''}</span>${e.at ? `<span class="hm-ev-at">${uiDateTime(e.at, 'short')}</span>` : ''}
      ${e.detail ? `<span class="hm-ev-d">${esc(e.detail)}</span>` : ''}`;
    const card = e.ciId ? ` <a class="hm-ev-card" href="${esc(homeJump(ciLink(e.ciId)))}">Thẻ đối tượng</a>` : '';
    return `<li>${href ? `<a class="hm-ev" href="${esc(href)}">${body}</a>` : `<div class="hm-ev">${body}</div>`}${card}</li>`;
  };
  const extra = events.slice(HOME_EVENTS);
  const evHtml = events.length ? `<div class="hm-d-sec"><h4>Sự kiện liên quan <span class="muted-sub">${esc(fmtInt(events.length))}</span></h4>
      <ul class="hm-events">${events.slice(0, HOME_EVENTS).map(evItem).join('')}</ul>
      ${extra.length ? `<details class="hm-ev-more"><summary>Xem thêm ${esc(fmtInt(extra.length))} sự kiện</summary><ul class="hm-events">${extra.map(evItem).join('')}</ul></details>` : ''}</div>` : '';
  const linkHtml = links.length ? `<div class="hm-d-sec"><h4>Đi tới</h4><div class="hm-jumps">${links.map(l => ext(l)
    ? `<a class="btn btn-secondary btn-sm" href="${esc(l.href)}" target="_blank" rel="noopener noreferrer"><i data-lucide="external-link"></i>${esc(l.label)}<span class="sr-only"> (mở tab mới)</span></a>`
    : `<a class="btn btn-secondary btn-sm" href="${esc(homeJump(l))}"><i data-lucide="${l.entity || l.page === 'entity' ? 'box' : 'arrow-up-right'}"></i>${esc(l.label)}</a>`).join('')}</div></div>` : '';
  return factHtml + evHtml + linkHtml;
}

async function homeLoadPrefs() {
  if (homeState.prefsLoaded) return;
  homeState.prefsLoaded = true;
  try {
    const p = await uiLoadPrefs();
    if (p.inboxFilter && typeof p.inboxFilter === 'object') {
      homeState.level = p.inboxFilter.level || '';
      homeState.source = p.inboxFilter.source || '';
    }
    if (p.agendaDays) agState.days = p.agendaDays;
  } catch (err) { /* defaults */ }
}

function homeSavePrefs() {
  api.home.putPrefs({ body: { inboxFilter: { level: homeState.level, source: homeState.source }, agendaDays: agState.days } })
    .catch(() => { /* preference only */ });
}

async function renderHomeView(fresh) {
  const mount = $('#homeMount');
  if (!mount) return;
  homeBind();
  await homeLoadPrefs();
  const [path, query] = location.hash.split('?'), q = new URLSearchParams(query || '');
  if (q.has('source')) {                    // a page verdict's "Xử lý N việc" opens the inbox filtered to its source, once
    homeState.source = q.get('source');
    q.delete('source');
    uiReplaceHash(`${path}${q.toString() ? `?${q}` : ''}`);
  }
  if (!homeState.data) mount.innerHTML = uiNote('Đang tải…');
  homeState.show = homeState.view === 'done' ? 'done' : 'open';
  // the open list always comes along: verdict, counts and domain strip describe it, whatever list is on screen
  const done = homeState.show === 'done';
  const openReq = fresh && !done ? api.home.getInbox({ query: { show: 'open', fresh: 'true' } }) : homeInboxOpen();
  const [open, doneBox, brief, ai] = await Promise.allSettled([openReq, done ? api.home.getInbox({ query: { show: 'done', fresh: fresh ? 'true' : undefined } }) : null, api.reports.managementBrief({ cache: { fresh, onFresh: apiFreshRedraw(mount, renderHomeView) } }),
    typeof aiStatus === 'function' ? aiStatus() : Promise.resolve({ tasks: {} })]);
  homeState.aiOn = ai.status === 'fulfilled' && !!(ai.value.tasks || {}).home_brief;
  const box = (r) => (r.status === 'fulfilled' ? r.value : { items: [], counts: {}, sources: {}, unavailable: [], error: r.reason.message });
  homeState.open = box(open);
  homeState.data = done ? box(doneBox) : homeState.open;
  homeState.brief = brief.status === 'fulfilled' ? brief.value : null;
  if (!homeState.open.error) homeNavBadges(homeState.open);
  homeRender();
}

/* Titles from the modules end with " — <object>" even when the object is already named ("47 VM … — 47 VM"):
   show the object once. Display only; the item key and the source text are unchanged. */
function homeCleanTitle(raw) {
  const t = String(raw || '').replace(/\brpo\b/g, 'RPO');      // the server lowers a status label into the title, and the title is part of the alert key
  const i = t.lastIndexOf(' — ');
  if (i < 0) return t;
  const head = t.slice(0, i), tail = t.slice(i + 3).trim();
  return tail && head.toLowerCase().includes(tail.toLowerCase()) ? head : t;
}

/* Module texts list their objects as "a, b, c, …" (14 hosts of an EoGS item). A list of more than 3 is shown as a
   count + the first two in the row, and folded in the detail: the related events already name each one. */
function homeListParts(text) {
  const parts = String(text || '').replace(/\s*…$/, '').split(/,\s*/).filter(Boolean);
  return parts.length > 3 && parts.every(p => p.length <= 80 && !/[.:;]\s/.test(p)) ? parts : null;
}
/* The module cut the list ("…", or a title that counts more than it names: "127 VM …" over 10 names): its length is not the count. */
const homeListCut = (text, title) => /…\s*$/.test(String(text || '')) || Number((String(title || '').match(/^(\d{1,3}(\.\d{3})+|\d+)(?=\s)/) || ['0'])[0].replace(/\./g, '')) > (homeListParts(text) || []).length;
/* Object name of an event title: "VM x: 1 snapshot…" → "VM x"; "Alarm A — DS-01" → "DS-01". */
const homeObjName = (t) => { const s = String(t || ''); return s.includes(' — ') ? s.split(' — ').pop() : s.split(/:\s/)[0]; };
/* "N đối tượng: A, B và M khác" (n = 0: the list was cut, the count is unknown). */
const homeNames = (n, names) => `${n ? fmtInt(n) : 'Nhiều'} đối tượng: ${names.slice(0, 2).join(', ')}${
  !n ? ' và các đối tượng khác' : n > 2 ? ` và ${fmtInt(n - 2)} khác` : ''}`;
function homeRowBrief(i, context) {
  const ev = i.events || [];
  if ((i.objects || 0) > 1 && ev.length) return homeNames(i.objects, [...new Set(ev.map(e => `${homeObjName(e.title)}${e.ip ? ` (${e.ip})` : ''}`))]);   // one datastore can raise two alarms
  return homeBrief(context, i.title);
}
function homeBrief(text, title) {
  const parts = homeListParts(text);
  return parts ? homeNames(homeListCut(text, title) ? 0 : parts.length, parts) : text;
}

/* "context → action" (rule text of the modules) → { context, action }. */
function homeSplitDetail(d) {
  const i = String(d || '').indexOf('→');
  return i < 0 ? { context: d || '', action: '' } : { context: d.slice(0, i).trim(), action: d.slice(i + 1).trim() };
}

function homeVisibleItems() {
  const d = homeState.data, me = currentUser ? currentUser.username : '';
  // nobody's items first inside a level: one order for the rows, the default pick and "next" after E
  const lead = homeState.view === 'done' ? [] : homeVerdict(homeState.open).first.map(i => i.key), at = (i) => (lead.indexOf(i.key) + 1) || 9;      // the "Làm trước" three open the list, in the same order
  const byLevelNobodyFirst = [...d.items].sort((a, b) => (HOME_RANK[a.level] - HOME_RANK[b.level]) || (at(a) - at(b)) || (!!homeHandler(a) - !!homeHandler(b)));
  return byLevelNobodyFirst.filter(i => (!homeState.level || i.level === homeState.level) && (!homeState.source || i.source === homeState.source)
    && (homeState.view !== 'mine' || homeMine(i, me))
    && (homeState.view !== 'unassigned' || !homeHandler(i)));
}

/* One sentence for the verdict block, from the counts (rules, not AI). */
/* The verdict leads with what is new (opened or worse in the last 24 h): today's fire, not the standing backlog,
   which gets its own line. Nothing new: it says so, then names the backlog. */
/* Sources whose trouble stops service or loses data: they lead "Làm trước" over housekeeping of the same level. */
const HOME_IMPACT = new Set(['storage', 'datastore', 'hardware', 'health', 'flex', 'backup', 'dr', 'alarm', 'contention', 'runway']);
const homeFirstWhy = (i) => [i.sourceLabel, i.fresh ? 'mới trong 24 giờ' : '', (i.objects || 0) > 1 ? `${fmtInt(i.objects)} đối tượng` : '', i.due ? `hạn ${spDateSafe(i.due)}` : ''].filter(Boolean).join(' · ');
function homeVerdict(d) {
  if (d.error) return { tone: 'na', label: 'Chưa rõ', text: 'Chưa đọc được Inbox nên chưa kết luận được hôm nay có việc gì.', backlog: '', first: [], unread: true };
  const open = d.items.filter(i => !i.ack);
  const worstOf = (list) => HOME_GROUPS.map(g => g[0]).find(l => list.some(i => i.level === l));
  const worst = worstOf(open);
  if (!worst) return { tone: 'ok', label: 'AN TOÀN', text: 'Không có việc cần xử lý.', backlog: '', first: [] };
  const what = { crit: 'vượt ngưỡng', bad: 'cảnh báo', warn: 'cần theo dõi', task: 'chờ bạn xử lý', info: 'thông tin' };
  const fresh = open.filter(i => i.fresh), old = open.filter(i => !i.fresh);
  const sentence = (list, lv) => {              // "13 vượt ngưỡng, nhiều nhất ở Backup" for the worst level of a list
    const top = list.filter(i => i.level === lv), by = {};
    top.forEach(i => { by[i.sourceLabel] = (by[i.sourceLabel] || 0) + 1; });
    const most = Object.entries(by).sort((a, b) => b[1] - a[1])[0];
    const nobody = top.filter(i => !homeHandler(i)).length;
    return `${fmtInt(top.length)} ${what[lv]}${most && Object.keys(by).length > 1 ? `, ${fmtInt(most[1])} ở ${most[0]}` : most ? ` ở ${most[0]}` : ''}${
      nobody === top.length ? ', chưa ai nhận' : nobody ? `, ${fmtInt(nobody)} chưa ai nhận` : ', đều đã có người nhận'}`;
  };
  // "Làm trước": up to 3 of the worst level nobody handles, new first, then service / data at risk, nearest due, most objects;
  // one per source first so 34 backup rows do not fill all three
  const nobody = open.filter(i => !homeHandler(i)), firstLv = worstOf(nobody);   // a handled worst level does not hide the next one
  const pool = nobody.filter(i => i.level === firstLv)
    .sort((a, b) => (b.fresh - a.fresh) || (HOME_IMPACT.has(b.source) - HOME_IMPACT.has(a.source))
      || String(a.due || '9').localeCompare(String(b.due || '9')) || ((b.objects || 1) - (a.objects || 1)));
  const seen = new Set(), head = pool.filter(i => !seen.has(i.source) && seen.add(i.source));
  const first = [...head, ...pool.filter(i => !head.includes(i))].slice(0, 3);
  const backlog = !old.length ? '' : `Đang mở: ${fmtInt(open.length)} việc (${fmtInt(fresh.length)} mới trong 24 giờ, ${fmtInt(old.length)} tồn đọng từ trước: ${sentence(old, worstOf(old))}).`;
  if (!fresh.length) return { tone: HOME_LEVEL_TONE[worst], label: HOME_LEVEL_TEXT[worst], text: 'Không có việc mới trong 24 giờ qua.', backlog, first };
  const lv = worstOf(fresh);
  return { tone: HOME_LEVEL_TONE[lv], label: HOME_LEVEL_TEXT[lv],
    text: `${fmtInt(fresh.length)} việc mới hoặc nặng hơn trong 24 giờ qua: ${sentence(fresh, lv)}.`, backlog, first };
}

/* Domain filter as one compact strip: only the modules with open work, grouped by menu entry (the group count is the
   menu badge), and the quiet ones folded into one "N miền không có việc" line. Replaces the 17-tile wall above the inbox. */
function homeDomainStrip(d) {
  const per = homeCounts(d.items).per, entryOf = {}, groups = new Map(), safe = [];
  d.items.filter(i => !i.ack).forEach(i => { if (!entryOf[i.source]) entryOf[i.source] = homeEntryOf(i); });
  const chip = (key, s) => `<button class="hm-chip${homeState.source === key ? ' active' : ''}" type="button" data-home-source="${esc(key)}" aria-pressed="${homeState.source === key}"${s.count ? ` title="${esc(fmtInt(s.count))} việc đang mở"` : ''}>
      <span class="hm-lv lv-${esc(s.worst ? HOME_LEVEL_TONE[s.worst] : 'ok')}" aria-hidden="true"></span>${esc(s.label)}${s.count ? ` <b>${esc(fmtInt(s.count))}</b>` : ''}
      <span class="sr-only">: ${esc(s.worst ? HOME_LEVEL_TEXT[s.worst] : 'AN TOÀN')}${s.count ? `, ${fmtInt(s.count)} việc` : ''}</span></button>`;
  Object.entries(d.sources).forEach(([key, s]) => {
    if (!s.count) { safe.push(chip(key, s)); return; }
    const e = entryOf[key] || '';
    if (!groups.has(e)) groups.set(e, []);
    groups.get(e).push(chip(key, s));
  });
  const label = (e) => { const r = Object.values(PAGE_ROUTE).find(x => x.entry && x.entry.key === e); return r ? r.entry.label : 'Khác'; };
  const others = d.items.filter(i => !i.ack && !entryOf[i.source]).length;
  const blocks = [...groups].map(([e, chips]) => {
    const lv = per[e] && per[e].crit ? 'crit' : per[e] && per[e].hot ? 'bad' : 'warn';
    const open = chips.some(c => c.includes(' active"'));
    return `<details class="hm-grp"${open ? ' open' : ''}><summary class="hm-grp-h"><span class="hm-lv lv-${lv}" aria-hidden="true"></span>${esc(label(e))}${
      per[e] || !e ? ` <b>${esc(fmtInt(per[e] ? per[e].n : others))}</b><span class="sr-only"> việc đang mở</span>` : ''}</summary>
      <div class="hm-chips">${chips.join('')}</div></details>`;
  }).join('');
  const quiet = safe.length ? `<details class="hm-safe"><summary>${esc(fmtInt(safe.length))} miền không có việc</summary><div class="hm-chips">${safe.join('')}</div></details>` : '';
  if (!blocks && !quiet) return '';
  const nav = `<nav class="hm-strip" aria-label="Lọc Inbox theo miền">${blocks}${quiet}</nav>`;
  return matchMedia('(max-width:1023px)').matches
    ? `<details class="hm-strip-m"${homeState.source ? ' open' : ''}><summary>Lọc theo miền · ${esc(fmtInt(groups.size))} miền có việc đang mở</summary>${nav}</details>` : nav;
}

function homeRender() {
  const d = homeState.data, o = homeState.open, b = homeState.brief;      // d = the list on screen, o = the open items
  const items = homeVisibleItems();
  const bulk = items.filter(i => !i.ack);
  homeState.picked = new Set([...homeState.picked].filter(k => bulk.some(i => i.key === k)));
  const picked = [...homeState.picked];
  const want = new URLSearchParams(location.hash.split('?')[1] || '').get('item');   // a shared link opens that item
  const deep = !!want && !homeState.selected && items.some(i => i.key === want);      // opens the sheet on a phone, once
  if (deep) homeState.selected = want;
  if (!items.some(i => i.key === homeState.selected)) homeState.selected = items.length ? items[0].key : '';
  const v = homeVerdict(o);
  const nContention = o.items.filter(i => !i.ack && i.source === 'contention').length;   // same items as the Capacity verdict
  const mine = currentUser ? o.items.filter(i => !i.ack && homeMine(i, currentUser.username)).length : 0;
  const unassigned = o.items.filter(i => !i.ack && !homeHandler(i)).length;
  const domains = homeDomainStrip(o);
  const groups = HOME_GROUPS.map(([lvl, label]) => {
    const all = items.filter(i => i.level === lvl);
    if (!all.length) return '';
    // A group shows HOME_ROWS rows until "Xem thêm": 100 flat rows are not scannable, least of all on a phone.
    const g = homeState.more[lvl] ? all : all.slice(0, homeRows());
    if (!g.some(i => i.key === homeState.selected) && all.some(i => i.key === homeState.selected)) g.push(all.find(i => i.key === homeState.selected));
    const rest = all.length - g.length;
    return `<li class="hm-group" role="presentation"><span>${esc(label)}</span><span>${all.length}</span></li>` + g.map(i => {
      const sd = homeSplitDetail(i.detail);
      return `<li class="hm-row${i.ack ? ' is-done' : ' has-pick'}" role="option" id="hm-${esc(btoa(unescape(encodeURIComponent(i.key))).replace(/[^a-zA-Z0-9]/g, ''))}" data-key="${esc(i.key)}" aria-selected="${i.key === homeState.selected}">
        <span class="hm-lv lv-${esc(HOME_LEVEL_TONE[i.level])}" aria-hidden="true"></span>${i.ack ? '' : `<input type="checkbox" class="hm-pick" data-home-pick="${esc(i.key)}" aria-label="Chọn việc: ${esc(homeCleanTitle(i.title))}"${homeState.picked.has(i.key) ? ' checked' : ''}>`}
        <span class="hm-t">${esc(homeCleanTitle(i.title))}</span>
        <span class="hm-r">${(h => h ? `<b>${esc(h.name)}</b>` : '')(homeHandler(i))}${esc(i.sourceLabel)}</span>
        <span class="hm-m">${esc(i.due ? `Hạn ${spDateSafe(i.due)} · ` : '')}${esc(homeRowBrief(i, sd.context))}</span>
        <span class="sr-only">Mức ${esc(i.levelLabel)}</span></li>`;
    }).join('') + (rest > 0 ? `<li class="hm-more" role="presentation"><button class="link-btn" type="button" data-home-more="${esc(lvl)}">Xem thêm ${esc(fmtInt(rest))} việc ${esc(label.toLowerCase())}</button></li>` : '');
  }).join('');
  const n = o.error ? {} : { open: homeCounts(o.items).total, mine, unassigned };      // not read: no number, never 0
  const views = HOME_VIEWS.map(([k, t]) => `<button class="hm-view" type="button" data-home-view="${k}" aria-pressed="${homeState.view === k}">${esc(t)}${
    k in n ? ` <span class="n">${esc(fmtInt(n[k]))}</span>` : ''}</button>`).join('');
  const keep = uiSheetKeep($('#homeMount'));      // a redraw (assign, tick, filter) must not drop an open phone sheet
  $('#homeMount').innerHTML = `
    ${uiVerdictBand(v.tone, `${uiPill(v.tone, v.label)}${v.unread ? '' : `<span>Mức cao nhất trong việc mới</span>
        <button class="link-btn" type="button" data-home-jump>Đến danh sách việc</button>`}
        ${homeState.aiOn ? '<button class="btn btn-ghost btn-sm" type="button" data-home-ai><i data-lucide="sparkles"></i>AI tóm tắt hôm nay</button>' : ''}`,
      esc(v.text),
      `${v.backlog ? `<p class="hm-lead">${esc(v.backlog)}</p>` : ''}${b && b.available && b.overall ? `<p class="hm-lead hm-lead-exec">Capacity: overcommit ${esc(String(b.overall.text || '').toLowerCase())}${
        nContention ? `, ${esc(fmtInt(nContention))} việc nghẽn tài nguyên (VM / host)` : ''}.
        <span class="hm-lead-links">${nContention ? '<button class="link-btn" type="button" data-nav-link="cap-contention">Xem nghẽn</button> · ' : ''}<button class="link-btn" type="button" data-nav-link="executive">Xem điều hành</button></span></p>` : ''}`, 'Kết luận hôm nay',
      v.first.length ? `<div class="hm-first"><p class="hm-first-h">Làm trước</p><ol>${v.first.map(i => `<li><button class="link-btn" type="button" data-home-first="${esc(i.key)}">${
        esc(homeCleanTitle(i.title))}</button> <span class="muted-sub">${esc(homeFirstWhy(i))}</span></li>`).join('')}</ol></div>` : '')}
    <div id="homeAiBrief"></div>
    ${domains}
        ${d.unavailable.length ? `<p class="criteria-status">Tạm thời không đọc được: ${esc(d.unavailable.join(', '))}.</p>` : ''}
    <section class="hm-split hm-sheet panel${groups ? '' : ' hm-empty'}" aria-label="Inbox" data-sel-param="item">
      <div class="hm-list">
        <div class="hm-toolbar"><div class="hm-views" role="group" aria-label="Chế độ xem">${views}</div>
          <label class="hm-lvsel"><span class="sr-only">Lọc theo mức</span><select data-home-level-sel>
          <option value="">Mọi mức</option>${HOME_GROUPS.map(([l, t]) => `<option value="${esc(l)}"${homeState.level === l ? ' selected' : ''}>${esc(HOME_LEVEL_TEXT[l])}${homeState.view === 'done' || d.error ? '' : ` (${esc(fmtInt(o.items.filter(i => !i.ack && i.level === l).length))})`}</option>`).join('')}</select></label>
          <button class="btn btn-ghost btn-sm" type="button" data-home-refresh title="Đọc lại từ mọi module"><i data-lucide="refresh-cw"></i><span class="sr-only">Làm mới</span></button></div>
        ${homeState.level || homeState.source ? `<div class="hm-filters">${homeState.level ? `<button class="chip-x" type="button" data-home-level="">Đang lọc: ${esc(HOME_LEVEL_TEXT[homeState.level])} ✕</button>` : ''}${
          homeState.source ? `<button class="chip-x" type="button" data-home-source="">Đang lọc: ${esc((o.sources[homeState.source] || d.sources[homeState.source] || {}).label || '')} ✕</button>` : ''}</div>` : ''}
        ${d.truncated ? `<p class="criteria-status hm-trunc">Hiện ${esc(fmtInt(d.items.length))} / ${esc(fmtInt(d.total))} mục — lọc theo miền để xem hết.</p>` : ''}
        ${homeState.view !== 'done' && bulk.length ? `<div class="hm-bulk"><label><input type="checkbox" data-home-pickall${picked.length === bulk.length ? ' checked' : ''}> Chọn tất cả đang hiện (${esc(fmtInt(bulk.length))})</label>
${picked.length ? `<button class="btn btn-secondary btn-sm" type="button" data-home-bulk="snooze">Ẩn 7 ngày ${esc(fmtInt(picked.length))} việc đã chọn</button>
          <button class="btn btn-secondary btn-sm" type="button" data-home-bulk="done">Đánh dấu xong ${esc(fmtInt(picked.length))} việc đã chọn</button>` : ''}</div>` : ''}
        ${groups ? `<ul class="hm-rows" role="listbox" tabindex="0" aria-label="Việc, sắp theo mức">${groups}</ul>`
          : d.error ? uiError(`Chưa tải được danh sách việc, đừng hiểu là không có việc. ${d.error}`, 'data-home-refresh')
          : `${uiEmpty(homeState.view === 'done' ? 'Chưa có việc nào được đánh dấu xong hay tạm ẩn.' : homeState.view === 'mine' ? 'Chưa có việc nào giao cho bạn.' : 'Không có việc cần xử lý theo bộ lọc này.')}
            ${homeState.view !== 'open' ? `<p class="hm-empty-next"><button class="btn btn-secondary btn-sm" type="button" data-home-view="${homeState.view === 'mine' && unassigned ? 'unassigned' : 'open'}">Xem ${
              homeState.view === 'mine' && unassigned ? `${esc(fmtInt(unassigned))} việc chưa ai nhận` : 'việc cần xử lý'}</button></p>` : ''}`}
        <p class="hm-hint"><span><kbd>J</kbd> <kbd>K</kbd> chuyển việc</span><span><kbd>E</kbd> xong</span><span><kbd>H</kbd> ẩn 7 ngày</span><span><kbd>Ctrl K</kbd> tìm</span><span><kbd>?</kbd> mọi phím tắt</span></p>
      </div>
      <div class="hm-detail" id="homeDetail" aria-live="polite"></div>
    </section>`;
  homeRenderDetail();
  keep();
  if (deep && uiSheetMode()) homeOpenDetail(true);
  const lb = $('#homeMount .hm-rows'), sel = lb && lb.querySelector('[aria-selected="true"]');
  if (lb && sel) lb.setAttribute('aria-activedescendant', sel.id);
  refreshIcons();
}

function homeRenderDetail() {
  const box = $('#homeDetail');
  if (!box) return;
  const i = homeState.data.items.find(x => x.key === homeState.selected);
  if (!i) { box.innerHTML = homeState.data.error ? '' : uiEmpty('Chọn một việc ở danh sách bên trái.'); return; }
  const sd = homeSplitDetail(i.detail);
  const people = homeState.assignees && homeState.assignees.key === i.key ? homeState.assignees.list : null;
  const assignSel = people ? `<label class="field hm-assign"><span>Ai xử lý</span><select data-home-assign data-nodirty>
      <option value="">— Chưa giao —</option>${people.map(p => `<option value="${esc(p.username)}"${i.assignee && i.assignee.username === p.username ? ' selected' : ''}>${esc(p.displayName)}</option>`).join('')}</select></label>`
    : `<button class="btn btn-secondary btn-sm" type="button" data-home-load-people><i data-lucide="user-plus"></i>${i.assignee ? 'Đổi người xử lý' : 'Giao việc'}</button>`;
  const list = homeListParts(sd.context);
  box.innerHTML = `
    ${uiSheetBar('data-home-back', 'Về danh sách việc')}
    <div class="hm-d-top">${uiPill(HOME_LEVEL_TONE[i.level], i.levelLabel)}<h3>${esc(homeCleanTitle(i.title))}</h3></div>
    <div class="hm-d-meta"><span>${esc(i.sourceLabel)}</span>${i.due ? `<span>Hạn ${esc(spDateSafe(i.due))}</span>` : ''}
      ${i.assignee ? `<span>Ai xử lý: <b>${esc(i.assignee.displayName)}</b> (giao bởi ${esc(i.assignee.assignedBy)})</span>` : (i.incident && i.incident.status !== 'resolved' ? '' : '<span>Chưa ai nhận</span>')}
      ${i.ack ? `<span>${i.ack.state === 'done' ? 'Đã đánh dấu xong' : `Đang ẩn tới ${esc(spDateSafe(i.ack.until))}`}</span>` : ''}</div>
    ${i.incident ? `<p class="hm-inc"><a href="#/incidents?id=${esc(String(i.incident.id))}">Sự cố #${esc(String(i.incident.id))}</a>
      · ${esc(INC_STATUS[i.incident.status] || i.incident.status)}
      · ${[i.incident.status === 'acked' && i.incident.ackedBy ? `${esc(i.incident.ackedBy)} đã nhận` : i.incident.status === 'open' ? 'chưa ai nhận' : '',
        i.incident.assignee ? `giao cho <b>${esc(i.incident.assigneeName || i.incident.assignee)}</b>` : ''].filter(Boolean).join(' · ')}${
        i.incident.count > 1 ? ` · ${esc(fmtInt(i.incident.count))} sự cố trong việc gộp này` : ''}
      ${i.incident.status !== 'resolved' ? '<span class="muted-sub">Đánh dấu xong sẽ hỏi có đóng cả sự cố này không.</span>' : ''}</p>` : ''}
    <div class="hm-d-actions">
      ${i.ack ? `<button class="btn btn-secondary btn-sm" type="button" data-home-ack="undo" data-key="${esc(i.key)}">Hiện lại</button>`
        : `<button class="btn btn-primary btn-sm" type="button" data-home-ack="done" data-key="${esc(i.key)}"><i data-lucide="check"></i>Đánh dấu xong <kbd>E</kbd></button>
           <button class="btn btn-secondary btn-sm" type="button" data-home-ack="snooze" data-key="${esc(i.key)}"><i data-lucide="clock"></i>Ẩn 7 ngày <kbd>H</kbd></button>`}
      ${assignSel}
    </div>
    ${i.page ? `<p class="hm-d-jump"><a href="${esc(homeLink(i.page, i.query))}"><i data-lucide="external-link"></i>${esc(i.pageLabel || `Mở trang ${i.sourceLabel}`)}</a></p>` : ''}
    ${sd.action ? `<div class="hm-d-sec"><h4>Nên làm gì</h4><p>${esc(sd.action)}</p></div>` : ''}
    ${!sd.context ? '' : list ? `<details class="hm-d-sec hm-objs"><summary>${homeListCut(sd.context, i.title) ? `${esc(fmtInt(list.length))} đối tượng đầu danh sách` : `${esc(fmtInt(list.length))} đối tượng`}</summary><p>${esc(sd.context)}</p></details>`
      : `<div class="hm-d-sec"><h4>Nội dung</h4><p>${esc(sd.context)}</p></div>`}
    ${homeDrillHtml(i)}
    <p class="muted-sub" id="homeAssignMsg" role="status"></p>`;
  refreshIcons();
}

function homeSelect(key, focusList) {
  homeState.selected = key;
  uiReplaceHash(`#/home?item=${encodeURIComponent(key)}`);
  const lb = $('#homeMount .hm-rows');
  if (!lb) return;
  uiListSelect('#homeMount .hm-rows', 'key', key, focusList);
  const sheet = !focusList && uiSheetMode();
  if (sheet) { homeRenderDetail(); homeOpenDetail(true); return; }   // full-screen sheet: no cross-fade, focus its back button
  uiViewSwap(() => homeRenderDetail());
}

/* Below 1024 px the detail is a full-screen sheet over the list (MASTER §1.3), with a way back to the same row. */
const homeOpenDetail = (on) => uiSheet($('#homeMount .hm-split'), on);

async function homeAck(key, action) {
  const it = homeState.data.items.find(i => i.key === key);
  // one model: a done item with an open incident asks first — close the incident for everyone too, only mark done, or cancel
  const inc = action === 'done' && it && it.incident && it.incident.status !== 'resolved' ? it.incident : null;
  const ids = inc ? inc.openIds : [], many = ids.length > 1, incs = many ? `${fmtInt(ids.length)} sự cố` : `sự cố #${ids[0]}`;
  let note = null;
  const closed = [];
  if (inc) {
    // primary (and Enter) = only mark done; uiPrompt returns false for the other button, so read the note from its input
    const r = await uiPrompt('Nguyên nhân / cách xử lý', '',
      { title: many ? `Việc này gộp ${incs} còn mở` : `Sự cố #${inc.id} của việc này còn mở`,
        note: `${many ? `${ids.slice(0, 5).map(x => `#${x}`).join(', ')}${ids.length > 5 ? ` và ${fmtInt(ids.length - 5)} sự cố khác` : ''}. ` : ''}Chỉ đánh dấu xong, hay đóng cả ${incs} cho mọi người? Ghi chú có thể để trống và chỉ lưu khi đóng sự cố.`,
        okLabel: 'Chỉ đánh dấu xong', altLabel: many ? `Đóng cả ${incs}` : 'Đóng cả sự cố', maxLength: 2000, multiline: true });
    if (r === null) return;                         // Huỷ: nothing changes
    if (r === false) note = $('#uiPromptInput').value;
  }
  await api.home.ackItem({ body: { key, action, days: 7 } });
  if (note !== null) {
    try { for (const id of ids) { await api.incidents.incidentAction(id, 'resolve', { body: { note } }); closed.push(id); } }
    catch (err) { uiAlert(`Đã đánh dấu xong, nhưng mới đóng được ${fmtInt(closed.length)} / ${fmtInt(ids.length)} sự cố: ${err.message}`); }
  }
  homeInboxInvalidate();   // the shared copy predates both changes
  const items = homeVisibleItems(), idx = items.findIndex(i => i.key === key);
  const next = items[idx + 1] || items[idx - 1];
  homeState.selected = action === 'undo' ? key : next ? next.key : '';
  await renderHomeView();
  if (action !== 'undo' && it) {
    const after = !inc ? '' : closed.length === ids.length ? ` Đã đóng ${incs}.` : ` Còn ${fmtInt(ids.length - closed.length)} sự cố vẫn mở.`;
    uiToast(`${action === 'done' ? 'Đã đánh dấu xong' : 'Đã ẩn 7 ngày'}: ${homeCleanTitle(it.title)}.${after}`, { undo: async () => {
      try { for (const id of closed) await api.incidents.incidentAction(id, 'reopen'); }
      finally { await homeAck(key, 'undo'); const l = $('#homeMount .hm-rows'); if (l) l.focus(); }       // the mark comes off even when an incident cannot be reopened
    } });
  }
}

const HOME_BULK_MAX = 200;      // same cap as the API
async function homeAckMany(keys, action) {
  await api.home.ackItem({ body: { keys, action, days: 7 } });
  homeInboxInvalidate();
  if (action !== 'undo') { homeState.selected = ''; homeState.picked.clear(); }
  await renderHomeView();
  if (action !== 'undo') uiToast(`${action === 'done' ? 'Đã đánh dấu xong' : 'Đã ẩn 7 ngày'} ${fmtInt(keys.length)} việc.`, { undo: () => homeAckMany(keys, 'undo') });
}

/* The one count of open items, shared by the menu badges, the "Cần xử lý" tab and the domain strip: per menu
   entry (by the item's page, else its source's page) and in total ('home'). Worst level drives the badge tone. */
function homeEntryOf(i) {
  const route = typeof PAGE_ROUTE !== 'undefined' ? PAGE_ROUTE[i.page] || PAGE_ROUTE[HOME_SOURCE_PAGE[i.source]] : null;
  return route && route.entry ? route.entry.key : '';
}
function homeCounts(items) {
  const per = {}, open = items.filter(i => !i.ack);
  const bump = (entry, lvl) => {
    const p = per[entry] || (per[entry] = { n: 0, hot: false });
    p.n += 1; if (lvl === 'crit' || lvl === 'bad') p.hot = true; if (lvl === 'crit') p.crit = true;
  };
  open.forEach(i => { const e = homeEntryOf(i); if (e) { bump(e, i.level); const by = per[e].by || (per[e].by = {}); by[i.sourceLabel] = (by[i.sourceLabel] || 0) + 1; } bump('home', i.level); });
  return { total: open.length, per };
}

/* Under a page verdict: the open inbox items of this page's menu entry (= its menu badge), by source.
   `onItems(items)` runs first, so a page can let those items raise its own verdict. */
function homeVerdictInbox(box, onItems, source) {   // the line under a page verdict: open items of this menu entry (or one source)
  if (!box) return;
  const fill = (d) => {
    const route = PAGE_ROUTE[activeNavId], e = route && route.entry && route.entry.key;
    const items = e ? (d.items || []).filter(i => !i.ack && (source ? i.source === source : homeEntryOf(i) === e)) : [];
    if (onItems) onItems(items);
    const v = box.matches('.verdict') ? box : box.querySelector('.verdict');
    if (!items.length || !v || v.querySelector('.verdict-inbox')) return;
    // The next step, last in the band's aside (critique 25/11/2026: it was a link at the end of a sentence). Same number as
    // the menu badge; a grouped row of N objects says so, so "2 việc" next to "4 alarm" adds up.
    const obj = items.reduce((n, i) => n + (i.objects || 1), 0), fresh = items.filter(i => i.fresh).length;
    (v.querySelector('.verdict-aside') || v).insertAdjacentHTML('beforeend', `<p class="verdict-inbox"><a class="btn btn-ghost btn-sm" href="#/home${source ? `?source=${encodeURIComponent(source)}` : ''}">Xử lý ${
      esc(fmtInt(items.length))} việc của mục này trong Inbox<i data-lucide="arrow-right"></i></a><span>${obj > items.length ? `${esc(fmtInt(obj))} đối tượng gộp trong ${esc(fmtInt(items.length))} việc · ` : ''}${
      fresh ? `${esc(fmtInt(fresh))} việc mới trong 24 giờ` : 'đều tồn đọng từ trước'}</span></p>`);
    refreshIcons();
  };
  const s = homeInboxShared;
  if (s && s.data && Date.now() - s.at <= 30000) fill(s.data);        // same copy as the badges: no request, no flicker
  else homeInboxOpen().then(fill).catch(() => { /* optional line */ });
}

function homeNavBadges(d) {
  if (!d || !Array.isArray(d.items) || typeof PAGE_ROUTE === 'undefined') return;
  const per = homeCounts(d.items).per;
  // "Sự cố & thay đổi": incidents nobody has picked up yet, toned by their worst level
  const inc = d.incidents;
  // its own unit: incidents nobody picked up (a queue of its own), not the inbox items again
  if (inc && inc.count) per.incidents = { n: inc.count, hot: ['crit', 'bad'].includes(inc.worst), crit: inc.worst === 'crit', unit: 'sự cố', tip: `${inc.count} sự cố chưa ai nhận (các việc Inbox gom theo đối tượng)` };
  homeBadgePer = per;
  homeApplyBadges();
}

/* Counts on the open group's sub-menu entries and, summed, on every rail group (icon badge). */
let homeBadgePer = null;
function homeApplyBadges() {
  const per = homeBadgePer;
  if (!per || typeof MENU === 'undefined') return;
  const sum = (entries) => entries.reduce((a, en) => {
    const p = per[en.key];
    return p && !p.unit ? { n: a.n + p.n, hot: a.hot || p.hot, crit: a.crit || !!p.crit, unit: '' } : a;   // incidents are their own queue, not "việc"
  }, { n: 0, hot: false, crit: false, unit: '' });
  // the count is part of the link's name, read as a phrase ("14 việc, có cảnh báo"), not a bare number;
  // neutral count + a small glyph of the worst level: a red badge on every entry stopped meaning anything
  const put = (el, cls, p, tip) => {
    let c = el.querySelector('.nav-count');
    if (!p || !p.n) { if (c) c.remove(); return; }
    if (!c) { c = document.createElement('span'); el.appendChild(c); }
    c.className = cls + (cls.includes('rail') && p.crit ? ' is-crit' : '');      // the rail says only that something is open; the numbers are in the menu beside it
    const lv = p.crit ? 'crit' : p.hot ? 'bad' : '';   // rail: a dot, its title + sr-only text carry count and level
    c.innerHTML = `<span class="sr-only">: </span>${lv && !cls.includes('rail') ? `<span class="hm-lv lv-${lv}" aria-hidden="true"></span>` : ''}${cls.includes('rail') ? `<span class="sr-only">${p.n}</span>` : fmtInt(p.n)}<span class="sr-only"> ${p.unit || 'việc'}${p.crit ? ', có mức vượt ngưỡng' : p.hot ? ', có cảnh báo' : ''}</span>`;
    c.title = tip || '';
  };
  $$('#mainNav .nav-item').forEach(b => {
    const p = per[b.dataset.entry];
    // "Capacity 5" next to an all-safe Capacity page: the tooltip names what the 5 are (e.g. Nghẽn tài nguyên 5)
    put(b, 'nav-count', p, p && (p.tip || (p.by ? Object.entries(p.by).map(([s, n]) => `${s}: ${n} việc`).join(' · ') : '')));
  });
  $$('#rail .rail-item[data-group]').forEach(b => {
    const p = sum(MENU[+b.dataset.group].entries);
    put(b, 'nav-count rail-count', p, `${p.n} việc mở trong Inbox · ${p.crit ? 'Vượt ngưỡng' : p.hot ? 'Cảnh báo' : 'Theo dõi'}${MENU[+b.dataset.group].entries.some(en => per[en.key] && per[en.key].unit) ? ' · sự cố đếm riêng ở Sự cố & thay đổi' : ''}`);
  });
}

/* Badges without opening the home page: once after sign-in, then every 5 minutes (server caches 60 s). */
let homeBadgeTimer = null;
/* One /inbox?show=open shared by the badges and the home page when both ask within 30 s
   (after sign-in both did, audit API-03). The server caches 60 s anyway. */
let homeInboxShared = null;
function homeInboxOpen() {
  const now = Date.now();
  if (!homeInboxShared || now - homeInboxShared.at > 30000) {
    const p = api.home.getInbox({ query: { show: 'open' } });
    const shared = homeInboxShared = { at: now, p, data: null };
    p.then(d => { shared.data = d; }, () => { if (homeInboxShared === shared) homeInboxShared = null; });
  }
  return homeInboxShared.p;
}
/* After a change the inbox reads (ack, assign, an incident picked up or closed): drop the shared copy, redo the badges. */
function homeInboxInvalidate() { homeInboxShared = null; homeRefreshBadges(); }
function homeRefreshBadges() {
  const run = () => homeInboxOpen().then(homeNavBadges).catch(() => { /* badges are optional */ });
  run();
  if (!homeBadgeTimer) homeBadgeTimer = setInterval(run, 5 * 60 * 1000);
}

const spDateSafe = (iso) => iso ? String(iso).slice(0, 10).split('-').reverse().join('/') : '—';

function homeBind() {
  if (homeState.bound) return;
  homeState.bound = true;
  const mount = $('#homeMount');
  mount.addEventListener('click', async (e) => {
    const t = (s) => e.target.closest(s);
    let b;
    if (t('[data-home-refresh]')) return renderHomeView(true);
    if ((b = t('[data-home-bulk]'))) {
      const keys = [...homeState.picked].slice(0, HOME_BULK_MAX);   // the bulk buttons show only once something is picked
      const what = b.dataset.homeBulk === 'done' ? 'đánh dấu xong' : 'ẩn 7 ngày';
      if (!keys.length || !(await uiConfirm(`Bạn muốn ${what} ${fmtInt(keys.length)} việc đã chọn? Có thể hoàn tác ngay sau đó.`, { danger: false, okLabel: `${what[0].toUpperCase()}${what.slice(1)} ${fmtInt(keys.length)} việc` }))) return;
      b.disabled = true;
      try { await homeAckMany(keys, b.dataset.homeBulk); } catch (err) { uiAlert(err.message); b.disabled = false; }
      return;
    }
    if (t('[data-home-pick]') || t('[data-home-pickall]')) return;   // handled on change; do not select the row
    const near = e.target.closest('.hm-row.has-pick'), box = near && near.querySelector('[data-home-pick]');      // phone: the whole left edge of a row is the checkbox, not its 24 px
    if (box && matchMedia('(max-width:639px)').matches && e.clientX - near.getBoundingClientRect().left < 48) { box.click(); return; }
    if ((b = t('[data-home-more]'))) { homeState.more[b.dataset.homeMore] = true; return homeRender(); }
    if (t('[data-home-back]')) return homeOpenDetail(false);
    if (t('[data-home-jump]')) {      // the verdict counts the open items: from "Đã xong" go back to them first
      if (homeState.show === 'done') { homeState.view = 'open'; await renderHomeView(); }
      const l = $('#homeMount .hm-rows'); if (l) { l.scrollIntoView({ block: 'start' }); l.focus(); } return;
    }
    if ((b = t('[data-home-first]'))) {      // the row may be filtered out or folded under "Xem thêm": show it, then select it
      const key = b.dataset.homeFirst;
      if (homeState.show === 'done') { homeState.view = 'open'; await renderHomeView(); }
      const it = homeState.data.items.find(i => i.key === key);
      if (!it) return;
      if (!homeVisibleItems().includes(it)) { homeState.level = ''; homeState.source = ''; homeState.view = 'open'; }
      homeState.more[it.level] = true; homeState.selected = it.key;
      homeRender();
      return homeSelect(it.key, !uiSheetMode());
    }
    if ((b = t('[data-home-ai]'))) return homeAiBrief(b);
    if ((b = t('[data-home-view]'))) {
      const was = homeState.view; homeState.view = b.dataset.homeView;
      return (was === 'done') !== (homeState.view === 'done') ? renderHomeView() : homeRender();
    }
    if ((b = t('[data-home-level]'))) { homeState.level = b.dataset.homeLevel; homeSavePrefs(); return homeRender(); }
    if ((b = t('[data-home-source]'))) {
      const s = b.dataset.homeSource;
      homeState.source = homeState.source === s ? '' : s; homeSavePrefs(); return homeRender();
    }
    if ((b = t('.hm-row'))) return homeSelect(b.dataset.key);
    if (t('[data-home-load-people]')) {
      try { homeState.assignees = { key: homeState.selected, list: await api.home.inboxAssignees({ query: { key: homeState.selected } }) }; homeRenderDetail(); const s = $('[data-home-assign]'); if (s) s.focus(); }
      catch (err) { uiAlert(err.message); }
      return;
    }
    if ((b = t('[data-home-ack]'))) {
      b.disabled = true;
      try { await homeAck(b.dataset.key, b.dataset.homeAck); }
      catch (err) { uiAlert(err.message); b.disabled = false; }
    }
  });
  mount.addEventListener('change', async (e) => {
    const pk = e.target.closest('[data-home-pick]'), all = e.target.closest('[data-home-pickall]'), lv = e.target.closest('[data-home-level-sel]');
    if (pk) {
      const k = pk.dataset.homePick;
      homeState.picked[pk.checked ? 'add' : 'delete'](k); homeRender();
      const n = [...$$('#homeMount [data-home-pick]')].find(x => x.dataset.homePick === k); if (n) n.focus();   // keep keyboard place after the redraw
      return;
    }
    if (all) { homeState.picked = new Set(all.checked ? homeVisibleItems().filter(i => !i.ack).map(i => i.key) : []); return homeRender(); }
    if (lv) { homeState.level = lv.value; homeSavePrefs(); return homeRender(); }
    const s = e.target.closest('[data-home-assign]');
    if (!s) return;
    const key = homeState.selected;
    s.disabled = true;
    try {
      const r = await api.home.assignItem({ body: { key, assignee: s.value || null } });
      const it = homeState.data.items.find(x => x.key === key);
      if (it) it.assignee = r.assignee;
      homeRender();
      uiSetStatus('#homeAssignMsg', r.assignee ? `Đã giao cho ${r.assignee.displayName}.` : 'Đã bỏ giao.', 'ok');
    } catch (err) { uiSetStatus('#homeAssignMsg', err.message, 'error'); s.disabled = false; }
  });
  mount.addEventListener('keydown', async (e) => {
    const lb = e.target.closest('.hm-rows');
    if (!lb || e.ctrlKey || e.metaKey || e.altKey) return;
    const keys = [...lb.querySelectorAll('[role="option"]')].map(o => o.dataset.key);
    const i = keys.indexOf(homeState.selected), k = e.key.toLowerCase();
    if (k === 'arrowdown' || k === 'j') { e.preventDefault(); if (keys.length) homeSelect(keys[Math.min(i + 1, keys.length - 1)], true); }
    else if (k === 'arrowup' || k === 'k') { e.preventDefault(); if (keys.length) homeSelect(keys[Math.max(i - 1, 0)], true); }
    else if (k === 'home' || k === 'end') { e.preventDefault(); if (keys.length) homeSelect(k === 'home' ? keys[0] : keys[keys.length - 1], true); }
    else if (k === 'enter') { const it = homeState.data.items.find(x => x.key === homeState.selected); if (it && it.page) location.hash = homeLink(it.page, it.query); }
    else if ((k === 'e' || k === 'h') && homeState.selected && homeState.view !== 'done') {
      e.preventDefault();
      try { await homeAck(homeState.selected, k === 'e' ? 'done' : 'snooze'); const l = $('#homeMount .hm-rows'); if (l) l.focus(); }
      catch (err) { uiAlert(err.message); }
    }
  });
}

/* ---------------------------------------------------------------- Lịch việc & nhắc hạn */
async function renderAgendaView() {
  const mount = $('#agendaMount');
  if (!mount) return;
  await homeLoadPrefs();
  if (!agState.bound) {
    agState.bound = true;
    mount.addEventListener('change', (e) => {
      const el = e.target.closest('[data-ag]');
      if (!el) return;
      if (el.dataset.ag === 'days') { agState.days = Number(el.value); homeSavePrefs(); renderAgendaView(); }
      else { agState.kind = el.value; agRender(); }
    });
  }
  try { agState.data = await api.home.agenda({ query: { days: agState.days } }); }
  catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  agRender();
}

function agRender() {
  const d = agState.data;
  const items = d.items.filter(i => !agState.kind || i.kind === agState.kind);
  const groups = [];
  items.forEach(i => {
    const label = i.daysLeft < 0 ? 'Đã quá hạn' : i.daysLeft <= 7 ? '7 ngày tới' : i.daysLeft <= 30 ? 'Trong 30 ngày'
      : `Tháng ${i.date.slice(5, 7)}/${i.date.slice(0, 4)}`;
    let g = groups.find(x => x.label === label);
    if (!g) { g = { label, items: [] }; groups.push(g); }
    g.items.push(i);
  });
  $('#agendaMount').innerHTML = `<section class="panel">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lịch hạn</div>
      <p class="panel-sub">Mọi mốc có ngày: Opex hết hạn, đợt thanh toán, license hết hạn, báo giá hết hiệu lực — kể cả mốc đã quá hạn trong 90 ngày.</p></div>
      <div class="panel-toolbar">
        <select data-ag="kind" aria-label="Loại mốc">${spOptSafe('', 'Tất cả loại', agState.kind)}${Object.entries(AG_KIND).map(([k, t]) => spOptSafe(k, t, agState.kind)).join('')}</select>
        <select data-ag="days" aria-label="Khoảng thời gian">${[30, 60, 120, 180, 365].map(n => spOptSafe(n, `${n} ngày tới`, agState.days)).join('')}</select></div></div>
    ${groups.length ? groups.map(g => `<div class="sp-h">${esc(g.label)}</div><ul class="home-list">${g.items.map(i => `<li class="home-item">
        <div class="home-item-main">${i.daysLeft === 0 ? uiTag('Hôm nay') : uiLevelPill(i.tone)}
          <span class="muted-sub sr-inline">${i.daysLeft < 0 ? `Quá ${-i.daysLeft} ngày · ` : i.daysLeft > 0 ? `Còn ${i.daysLeft} ngày · ` : ''}${esc(spDateSafe(i.date))} · ${esc(AG_KIND[i.kind] || i.kind)}</span>
          <a class="home-item-title" href="${esc(homeLink(i.page, i.query))}">${esc(i.title)}</a>
          ${i.detail ? `<p class="home-item-detail">${esc(i.detail)}</p>` : ''}</div></li>`).join('')}</ul>`).join('')
      : uiEmpty('Không có mốc nào trong khoảng này.')}
  </section>`;
}

const spOptSafe = (value, label, sel) => `<option value="${esc(value)}"${String(sel) === String(value) ? ' selected' : ''}>${esc(label)}</option>`;
