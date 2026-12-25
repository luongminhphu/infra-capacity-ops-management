/* =========================================================
   Trang chủ "Hôm nay cần làm" (bản tin + thẻ miền + Inbox),
   Lịch việc & nhắc hạn, Đợt thanh toán, kết quả Quy hoạch
   trên màn hình — super app SA2 (docs/design/super-app.md §2.2).
   Items come from api.home.getInbox (filtered by role server-side).
   ========================================================= */

const HOME_BULK_MAX = 200;      // same cap as the API
const homeRows = () => (matchMedia('(max-width:1023px)').matches ? 5 : 20);   // rows per level group before "Xem thêm"
const HOME_EVENTS = 5;           // related events shown before "Xem thêm"
/* pin = row order kept after assigning, until the list changes; url = the hash written from the filters (R1) */
const homeState = { show: 'open', view: 'open', level: '', entry: '', source: '', data: null, brief: null, bound: false, prefsLoaded: false, more: {}, picked: new Set(),
  selected: '', pin: null, hold: null, url: '', q: '', open_: {}, shown: [] };
const agState = { days: 120, kind: '', data: null, bound: false };
/* The word of one milestone, for its row and for the verdict: same word, same colour. */
const agWord = (i) => (i.daysLeft < 0 ? 'Quá hạn' : i.kind === 'drill' && /chưa diễn tập/.test(i.detail) ? 'Chưa diễn tập' : i.daysLeft === 0 ? 'Đến hạn hôm nay'
  : { crit: 'Cần làm ngay', bad: 'Sắp đến hạn', warn: 'Sắp tới' }[i.tone] || 'Còn xa');
const HOME_LEVEL_TONE = { crit: 'crit', bad: 'bad', warn: 'warn', task: 'na', info: 'na' };
const HOME_LEVEL_TEXT = { crit: 'VƯỢT NGƯỠNG', bad: 'CẢNH BÁO', warn: 'THEO DÕI', task: 'Chờ xử lý', info: 'Thông tin' };
const HOME_GROUPS = ['crit', 'bad', 'warn', 'task', 'info'].map(l => [l, UI_GROUP_LABEL[l]]);
const HOME_RANK = Object.fromEntries(HOME_GROUPS.map(([l], n) => [l, n]));
const HOME_VIEWS = [['open', 'Cần xử lý'], ['mine', 'Giao cho tôi'], ['unassigned', 'Chưa ai nhận'], ['done', 'Xong / ẩn']];
const HOME_PUT_AWAY = [['snooze', 'Đang ẩn, tự hiện lại đúng ngày'], ['done', 'Đã đánh dấu xong']];      // groups of the last view: a hidden item is not a finished one
/* Who handles an item, one rule for the tabs, the rows and the verdict: the inbox assignee, else whoever picked up
   its open incident ("Nhận" = status acked, the same "chưa ai nhận" as the Sự cố page). Assigned-only incidents still
   count as nobody's, their name is shown; a closed incident no longer covers the item. */
function homeHandler(i) {
  if (i.assignee) return { name: i.assignee.displayName, user: i.assignee.username };
  const inc = i.incident;
  return inc && inc.status === 'acked' ? { name: inc.assigneeName || inc.assignee || inc.ackedBy || 'đã nhận', user: inc.assignee || '' } : null;
}
const homeMine = (i, me) => !!me && ((i.assignee && i.assignee.username === me) || (!i.assignee && i.incident && i.incident.status !== 'resolved' && (i.incident.assignee ? i.incident.assignee === me : i.incident.status === 'acked' && i.incident.ackedBy === (currentUser.displayName || currentUser.username))));      // ackedBy is a display name
const HOME_GROUP_MIN = 4;          // that many rows of one cause fold into one (3 malware hosts stay visible)
/* "Nên làm gì" for a source whose items carry no "→ action" of their own (test_home_next_action.py keeps it complete). */
const HOME_NEXT = {
  capacity: 'Mở Capacity, chọn VM cần dời hoặc host cần bổ sung.', headroom: 'Dời VM hoặc bổ sung host cho cluster.', runway: 'Lên kế hoạch thu hồi hoặc bổ sung trước khi chạm ngưỡng.',
  contention: 'Mở Hiệu suất VM, xử lý nguyên nhân nghẽn của từng VM.', anomaly: 'So với thay đổi gần đây, xác nhận tải tăng là chủ ý hay sự cố.', reclaim: 'Xác nhận với chủ VM rồi tăng lại tài nguyên đã cắt.',
  datastore: 'Giải phóng dung lượng hoặc mở rộng datastore trước khi đầy.', guestdisk: 'Báo chủ VM dọn dữ liệu hoặc mở rộng phân vùng.', snapshot: 'Xác nhận với chủ VM rồi xoá / hợp nhất snapshot.',
  alarm: 'Mở alarm, xử lý nguyên nhân rồi xác nhận trên vCenter.', storage: 'Kiểm tra mảng, mở case với hãng nếu có linh kiện hỏng.', health: 'Kiểm tra cảm biến trên iDRAC, chuẩn bị thay linh kiện.',
  endpoint: 'Cách ly máy nếu chưa xử lý được, rồi quét lại trên Sophos Central.', agents: 'Cài hoặc khởi động lại agent trên các VM thiếu.', hardware: 'Mở case bảo hành hoặc thay linh kiện.',
  backup: 'Mở job lỗi, sửa nguyên nhân rồi chạy bù.', flex: 'Kiểm tra linh kiện trên Flex Appliance, mở case với hãng.', dr: 'Bổ sung bản backup immutable hoặc diễn tập khôi phục còn thiếu.',
  config: 'Sửa cấu hình theo baseline hoặc ghi ngoại lệ có thời hạn.', lifecycle: 'Lên lịch nâng cấp, vá hoặc gia hạn trước hạn.', license: 'Chuẩn bị gia hạn license trước ngày hết hạn.',
  iso: 'Rà soát xong thì cập nhật ngày hoặc ghi kết quả ở trang ISO 27001.',
  xcheck: 'Mở Đối soát dữ liệu, sửa nguồn sai hoặc bỏ qua có lý do.', asset: 'Đưa vào Kế hoạch năm sau hoặc gia hạn bảo hành.', system: 'Xem mức dùng và điều chỉnh hạn mức.',
  review: 'Quyết định thay owner hoặc nhắc trước khi kỳ đóng.', spend: 'Mở hồ sơ, hoàn tất việc trước hạn.', storage_blob: 'Khôi phục file từ bản sao lưu kho.', database: 'Kiểm tra cơ sở dữ liệu theo nội dung cảnh báo.',
};
const HOME_DATA_RISK = { backup: 'Nguy cơ mất dữ liệu', dr: 'Chưa chắc khôi phục được', storage: 'Lưu trữ có vấn đề', datastore: 'Lưu trữ có vấn đề', flex: 'Appliance backup có lỗi', hardware: 'Phần cứng lỗi' };
/* Consequence order: malware, data loss, "cannot lose a host", faults, the rest. {n: rank, why: word shown on "Làm trước"}. */
function homeRank(i) {
  if (i.threat) return { n: 0, why: i.threat === 'malware' ? 'Mã độc chưa xử lý' : 'Cảnh báo bảo mật chưa xử lý' };
  if (HOME_DATA_RISK[i.source]) return { n: 2, why: HOME_DATA_RISK[i.source] };
  if (i.source === 'headroom') return { n: 3, why: /mất 1 host/.test(i.title) ? 'Không chịu được mất 1 host' : 'Host vượt ngưỡng' };
  if (['capacity', 'runway'].includes(i.source)) return { n: 3, why: 'Thiếu tài nguyên' };
  if (['alarm', 'health', 'contention', 'guestdisk', 'endpoint', 'anomaly'].includes(i.source)) return { n: 4, why: 'Đang lỗi' };
  return { n: 5, why: '' };
}
/* What a one-object row is about, without the object: rows sharing it fold into one ("17 việc: chưa backup được"). */
function homeCause(i) {
  if ((i.objects || 1) > 1) return '';
  const t = homeCleanTitle(i.title), m = (re) => (t.match(re) || [])[1] || '';
  if (i.source === 'backup') return (i.facts || []).some(f => f.value === 'Client') ? m(/^[^\s:]+: (.+)$/) : '';
  if (i.source === 'guestdisk') return 'ổ đĩa trong HĐH sắp đầy';
  if (i.source === 'contention') return /^VM [^:]+: nghẽn/.test(t) ? 'VM nghẽn tài nguyên' : '';
  if (i.source === 'xcheck') return /^P01-/.test(t) ? 'VM đang chạy không có agent Sophos' : /^P02-/.test(t) ? 'agent Sophos không khoẻ' : '';
  if (i.source === 'config') return m(/(chưa đạt “.+”)/);
  if (i.source === 'lifecycle') return /^Chứng chỉ /.test(t) ? 'chứng chỉ sắp hết hạn' : '';
  return '';
}
const homeGroupKey = (i) => { const c = homeState.view === 'done' || homeState.q ? '' : homeCause(i); return c ? `${i.level}|${i.source}|${c}` : ''; };
const homeSearchText = (i) => [i.title, i.detail, i.sourceLabel, ...(i.facts || []).map(f => f.value), ...(i.events || []).flatMap(e => [e.title, e.ip, e.entity && e.entity.name])].filter(Boolean).join(' ');
const HOME_SOURCE_PAGE = { capacity: 'dashboard', backup: 'bk-overview', license: 'lic-assess', spend: 'spend-overview', guestdisk: 'infra-guest' };
const AG_KIND = { opex: 'Opex hết hạn', payment: 'Đợt thanh toán', license: 'License hết hạn', quote: 'Báo giá hết hiệu lực', drill: 'Diễn tập khôi phục', iso: 'ISO 27001', credential: 'Key nguồn hết hạn', milestone: 'Mốc dự án', warranty: 'Bảo hành Dell hết hạn', vsphere: 'License vSphere hết hạn' };
const AG_MUTED = 'Đã bỏ qua nhắc';
/* "Đã bỏ qua nhắc" line of one object; a mute that follows the device decision has no person or date. Not escaped. */
const agMutedText = (m, end) => (m.by ? `Đã bỏ qua nhắc bởi ${m.by} ngày ${uiDateTime(m.at, 'short')}${m.endDate && end > m.endDate ? `, lúc hạn là ${uiDate(m.endDate)}` : ''}${m.reason ? ` · ${m.reason}` : ''}` : `Đã bỏ qua nhắc: ${m.reason}`);
const agAskReason = (name) => uiPrompt('Lý do bỏ qua (không bắt buộc)', '', { title: `Bỏ qua nhắc: ${name}`, note: 'ICO không nhắc khoản này nữa, kể cả khi ngày hết hạn đổi.', okLabel: 'Bỏ qua nhắc', maxLength: 300 });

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

const HOME_POWER = { on: 'Đang bật', off: 'Đang tắt', unknown: 'Không rõ' };
/* Deep dive of one item: key facts, the concrete events behind it (alerts, failed jobs, sensors, parts), jumps. */
function homeDrillHtml(i) {
  const facts = (i.facts || []).filter(f => f && f.value !== null && f.value !== undefined && f.value !== '');
  const events = i.events || [];
  const ext = (l) => typeof l.href === 'string' && /^https:\/\//.test(l.href);     // external link (vSphere Client)
  const ciLink = (id) => ({ label: 'Thẻ đối tượng', page: 'entity', query: `type=ci&id=${encodeURIComponent(id)}` });
  const links = (i.links || []).concat(i.ciId ? [ciLink(i.ciId)] : []).filter(l => (ext(l) || homeJump(l)) && !(i.incident && l.page === 'incidents'));
  const factHtml = facts.length ? `<div class="hm-d-sec"><h4>Chi tiết</h4><dl class="bk-facts hm-facts">${facts.map(f => `<div><dt>${esc(f.label)}</dt><dd>${
    f.kind === 'datetime' ? uiDateTime(f.value) : typeof f.value === 'number' && !/^Mã /.test(f.label) ? esc(fmtNum(f.value, 0)) : esc(HOME_POWER[f.label === 'Bật / tắt' && f.value] || String(f.value))}</dd></div>`).join('')}</dl></div>` : '';
  const evItem = (e) => {
    const href = homeJump(e), lv = HOME_EVENT_TEXT[e.level] ? e.level : 'na';
    const body = `<span class="hm-lv lv-${esc(lv)}" aria-hidden="true"></span><span class="sr-only">${esc(HOME_EVENT_TEXT[lv])}: </span>
      <span class="hm-ev-t">${esc(homeCleanTitle(e.title))}${e.ip ? ` <span class="muted-sub">${esc(e.ip)}</span>` : ''}</span>${e.at ? `<span class="hm-ev-at">${uiDateTime(e.at, 'short')}</span>` : ''}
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
    if (p.agendaDays) agState.days = p.agendaDays;
  } catch (err) { /* defaults */ }
}

window.addEventListener('ico:navigated', () => { if (activeNavId !== 'home') homeState.pin = null; });

/* Inbox filters live in the hash (reload keeps them; the menu's plain #/home opens the whole list again). */
const HOME_URL_KEYS = { view: 'open', level: '', entry: '', source: '', q: '' };
function homeSyncUrl(item) {
  if (activeNavId !== 'home') return;
  const p = new URLSearchParams(Object.entries(HOME_URL_KEYS).filter(([k, d]) => homeState[k] !== d).map(([k]) => [k, homeState[k]]));
  if (item) p.set('item', item);
  uiReplaceHash(`#/home${p.toString() ? `?${p}` : ''}`);
  homeState.url = location.hash;
}

async function renderHomeView(fresh) {
  const mount = $('#homeMount');
  if (!mount) return;
  homeBind();
  await homeLoadPrefs();
  if (location.hash !== homeState.url) {      // a fresh load or a link: the hash says what to show
    const q = uiHashParams();
    for (const [k, d] of Object.entries(HOME_URL_KEYS)) homeState[k] = q.get(k) || d;
    if (!HOME_VIEWS.some(([k]) => k === homeState.view)) homeState.view = 'open';
    homeState.url = location.hash;
  }
  if (!homeState.data) mount.innerHTML = uiLoading('Đang tải danh sách việc…');
  homeState.show = homeState.view === 'done' ? 'done' : 'open';
  // the open list always comes along: verdict, counts and domain strip describe it, whatever list is on screen
  const done = homeState.show === 'done';
  const openReq = fresh && !done ? api.home.getInbox({ query: { show: 'open', fresh: 'true' } }) : homeInboxOpen();
  const [open, doneBox, brief, ai] = await Promise.allSettled([openReq, done ? api.home.getInbox({ query: { show: 'done', fresh: fresh ? 'true' : undefined } }) : null, uiCan('capacity') ? api.reports.managementBrief({ cache: { fresh, onFresh: apiFreshRedraw(mount, renderHomeView) } }) : null,
    typeof aiStatus === 'function' ? aiStatus() : Promise.resolve({ tasks: {} })]);
  homeState.aiOn = ai.status === 'fulfilled' && !!(ai.value.tasks || {}).home_brief;
  const box = (r) => (r.status === 'fulfilled' ? { capped: [], ...r.value } : { items: [], counts: {}, sources: {}, unavailable: [], capped: [], error: r.reason.message });
  homeState.open = box(open);
  homeState.data = done ? box(doneBox) : homeState.open;
  homeState.brief = brief.status === 'fulfilled' ? brief.value : null;
  if (!homeState.open.error) homeNavBadges(homeState.open);
  homeRender();
}

/* Titles from the modules end with " — <object>" even when the object is already named ("47 VM … — 47 VM"):
   show the object once. Display only; the item key and the source text are unchanged. */
/* Display only: item keys and the source text are unchanged. */
const HOME_ALARM_RE = new RegExp(`\\bAlarm (${Object.keys(UI_ALARMS).join('|')})`, 'gi');
const homePct = (t) => String(t || '').replace(/(\d)\s?%/g, '$1\u00a0%');
function homeCleanTitle(raw) {
  const t = homePct(raw).replace(/\brpo\b/g, 'RPO').replace('ổ / dùng', 'phân vùng gốc (/) dùng').replace(HOME_ALARM_RE, (_, a) => `Cảnh báo vCenter “${uiAlarmName(a)}”`);      // the server lowers a status label into the title, and the title is part of the alert key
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
  d = homePct(d);
  const i = d.indexOf('→');
  return i < 0 ? { context: d || '', action: '' } : { context: d.slice(0, i).trim(), action: d.slice(i + 1).trim() };
}

function homeVisibleItems(v = homeVerdict(homeState.open)) {
  const d = homeState.data, me = currentUser ? currentUser.username : '';
  // nobody's items first inside a level: one order for the rows, the default pick and "next" after E
  const lead = homeState.view === 'done' ? [] : v.first.map(i => i.key), at = (i) => (lead.indexOf(i.key) + 1) || 9;      // the "Làm trước" three open the list, in the same order
  const away = (i) => (homeState.view === 'done' && i.ack ? HOME_PUT_AWAY.findIndex(([k]) => k === i.ack.state) : 0);
  const byLevelNobodyFirst = [...d.items].sort((a, b) => (away(a) - away(b)) || (HOME_RANK[a.level] - HOME_RANK[b.level]) || (at(a) - at(b)) || (!!homeHandler(a) - !!homeHandler(b)) || (homeRank(a).n - homeRank(b).n));
  const pin = homeState.pin;
  if (pin) byLevelNobodyFirst.sort((a, b) => (pin.get(a.key) ?? -1) - (pin.get(b.key) ?? -1));      // rows that came in since lead, in level order
  const list = byLevelNobodyFirst.filter(i => (!homeState.level || i.level === homeState.level) && (!homeState.source || i.source === homeState.source) && (!homeState.entry || homeEntryOf(i) === homeState.entry)
    && (!homeState.q || uiMatchWords(homeSearchText(i), homeState.q)) && (homeInView(i, me) || (pin && homeState.hold && homeState.hold.has(i.key))));
  // rows of one cause sit together, where the first of them was: the screen order is the order J / K / "next" follow
  const lead2 = new Map(), at2 = (i) => { const k = homeGroupKey(i) || i.key; if (!lead2.has(k)) lead2.set(k, lead2.size); return lead2.get(k); };
  return list.map(i => [at2(i), i]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
}
const homeInView = (i, me) => (homeState.view !== 'mine' || homeMine(i, me)) && (homeState.view !== 'unassigned' || !homeHandler(i));

/* One line above the list, from the counts (rules, not AI): what is new (opened or worse in the last 24 h) at its worst
   level, else what remains. `sub` = the standing backlog, so a calm new day never hides an old VƯỢT NGƯỠNG. */
function homeVerdict(d) {
  if (d.error) return { tone: 'na', label: 'Chưa rõ', text: 'Chưa đọc được Inbox nên chưa kết luận được hôm nay có việc gì', sub: '', first: [] };
  const open = d.items.filter(i => !i.ack);
  const worstOf = (list) => HOME_GROUPS.map(g => g[0]).find(l => list.some(i => i.level === l));
  const put = d.hiddenIncidents || { count: 0 };
  if (!open.length && put.count) return { tone: HOME_LEVEL_TONE[put.worst], label: HOME_LEVEL_TEXT[put.worst], text: `Inbox của bạn đã trống, nhưng ${fmtInt(put.count)} sự cố còn mở`, sub: '', first: [] };
  if (!open.length) return d.unavailable.length ? { tone: 'na', label: 'Chưa đủ dữ liệu', text: `Chưa thấy việc nào, nhưng có ${fmtInt(d.unavailable.length)} nguồn chưa đọc được`, sub: '', first: [] }
    : { tone: 'ok', label: 'AN TOÀN', text: 'Không có việc cần xử lý', sub: '', first: [] };
  const what = { crit: 'vượt ngưỡng', bad: 'cảnh báo', warn: 'cần theo dõi', task: 'chờ xử lý', info: 'thông tin' };
  const fresh = open.filter(i => i.fresh), old = open.filter(i => !i.fresh);
  const lead = fresh.length ? fresh : old, lv = worstOf(lead), top = lead.filter(i => i.level === lv);
  const unowned = top.filter(i => !homeHandler(i)).length;
  const owned = unowned === top.length ? 'chưa ai nhận' : unowned ? `${fmtInt(unowned)} chưa ai nhận` : 'đều đã có người nhận';
  // "Làm trước": up to 3 of the worst level nobody handles, by consequence (homeRank), then new, nearest due, most objects;
  // one per source first so 34 backup rows do not fill all three
  const nobody = open.filter(i => !homeHandler(i)), firstLv = worstOf(nobody);   // a handled worst level does not hide the next one
  const pool = nobody.filter(i => i.level === firstLv)
    .sort((a, b) => (homeRank(a).n - homeRank(b).n) || (b.fresh - a.fresh)
      || String(a.due || '9').localeCompare(String(b.due || '9')) || ((b.objects || 1) - (a.objects || 1)));
  const seen = new Set(), head = pool.filter(i => !seen.has(i.source) && seen.add(i.source));
  const first = [...head, ...pool.filter(i => !head.includes(i))].slice(0, 3);
  return { tone: HOME_LEVEL_TONE[lv], label: HOME_LEVEL_TEXT[lv], first,
    text: fresh.length ? `${fmtInt(top.length)} việc ${what[lv]} mới trong 24 giờ, ${owned}` : `Không có việc mới trong 24 giờ, còn ${fmtInt(top.length)} việc ${what[lv]} từ trước, ${owned}`,
    sub: `Đang mở ${d.capped.length ? 'ít nhất ' : ''}${fmtInt(d.total)} việc${fresh.length && old.length ? `, ${fmtInt(old.length)} việc tồn từ trước` : ''}` };
}

const homeEntryLabel = (key) => { const e = MENU.flatMap(g => g.entries).find(x => x.key === key); return e ? [e.parent, e.label].filter(Boolean).join(' › ') : 'Khác'; };
/* The domain filter ("Mọi miền"): one group per menu entry, worst first, its count = the menu badge; a source that feeds two
   entries (Backup jobs / kho backup) is listed in each with its own count. Value = "<entry>|<source>". */
function homeDomainSelect(d, items) {
  const groups = new Map();
  const add = (g, i) => { g.n += 1; if (HOME_RANK[i.level] < HOME_RANK[g.worst]) g.worst = i.level; };
  items.forEach(i => {
    const e = homeEntryOf(i);
    if (!groups.has(e)) groups.set(e, { n: 0, worst: 'info', by: new Map() });
    const g = groups.get(e);
    if (!g.by.has(i.source)) g.by.set(i.source, { n: 0, worst: 'info', label: i.sourceLabel });
    add(g, i); add(g.by.get(i.source), i);
  });
  const now = `${homeState.entry}|${homeState.source}`, seen = new Set(['|']);
  // the closed box is narrow: the chosen option shows its name only (the chip under it and the views carry the numbers)
  const opt = (v, text, more = '') => { seen.add(v); return `<option value="${esc(v)}"${v === now ? ' selected' : ''}>${esc(v === now ? text : text + more)}</option>`; };
  const count = (g) => ` · ${fmtInt(g.n)} · ${HOME_LEVEL_TEXT[g.worst].toLowerCase()}`;
  const worstFirst = (a, b) => (HOME_RANK[a[1].worst] - HOME_RANK[b[1].worst]) || (b[1].n - a[1].n);
  const uses = new Map();
  groups.forEach(g => g.by.forEach(x => uses.set(x.label, (uses.get(x.label) || 0) + 1)));
  const body = [...groups].sort(worstFirst).map(([e, g]) => `<optgroup label="${esc(homeEntryLabel(e))}">${
    e && g.by.size > 1 ? opt(`${e}|`, homeEntryLabel(e), ` (tất cả)${count(g)}`) : ''}${
    [...g.by].sort(worstFirst).map(([src, x]) => opt(`${e}|${src}`, uses.get(x.label) > 1 ? `${x.label} (${homeEntryLabel(e)})` : x.label, count(x))).join('')}</optgroup>`).join('');
  // the filter in force may have no option of its own: a link to a source over all entries, or its last item was just closed
  const current = seen.has(now) ? '' : opt(now, homeDomainText(d));
  return `<label class="hm-lvsel"><span class="sr-only">Lọc theo miền</span><select data-home-domain-sel>
    <option value="|">Mọi miền</option>${current}${body}</select></label>`;
}
const homeDomainText = (d) => [homeState.entry && homeEntryLabel(homeState.entry), homeState.source && (d.sources[homeState.source] || {}).label].filter(Boolean).join(' · ') || 'Miền khác';

function homeRender() {
  const d = homeState.data, o = homeState.open, b = homeState.brief;      // d = the list on screen, o = the open items
  const v = homeVerdict(o), items = homeVisibleItems(v);
  const bulk = items.filter(i => !i.ack);
  homeState.picked = new Set([...homeState.picked].filter(k => bulk.some(i => i.key === k)));
  const picked = [...homeState.picked];
  const sizes = new Map();
  const lead = homeState.view === 'done' ? [] : items.filter(i => v.first.some(f => f.key === i.key)).map(i => i.key);      // "Làm trước" rows are never folded into a group; numbered as they stand on screen
  items.forEach(i => { const k = homeGroupKey(i); if (k && !lead.includes(i.key)) sizes.set(k, (sizes.get(k) || 0) + 1); });
  const folded = (i) => !lead.includes(i.key) && sizes.get(homeGroupKey(i)) >= HOME_GROUP_MIN;
  const want = new URLSearchParams(location.hash.split('?')[1] || '').get('item');   // a shared link opens that item
  const deep = !!want && !homeState.selected && items.some(i => i.key === want);      // opens the sheet on a phone, once
  if (deep) homeState.selected = want;
  if (!items.some(i => i.key === homeState.selected)) homeState.selected = (items.find(i => !folded(i)) || {}).key || '';      // never open a folded group unasked
  if (!o.error) homeSyncUrl(want === homeState.selected ? want : '');
  const nContention = o.items.filter(i => !i.ack && i.source === 'contention').length;   // same items as the Capacity verdict
  const mine = currentUser ? o.items.filter(i => !i.ack && homeMine(i, currentUser.username)).length : 0;
  const unassigned = o.items.filter(i => !i.ack && !homeHandler(i)).length;
  const shown = [];
  const rowHtml = (i, inGroup) => {
      const sd = homeSplitDetail(i.detail);
      const first = lead.indexOf(i.key);
      if (!i.ack) shown.push(i.key);
      return `<li class="hm-row${i.ack ? ' is-done' : ' has-pick'}${inGroup ? ' is-member' : ''}" role="option" id="hm-${esc(btoa(unescape(encodeURIComponent(i.key))).replace(/[^a-zA-Z0-9]/g, ''))}" data-key="${esc(i.key)}" aria-selected="${i.key === homeState.selected}">
        <span class="hm-lv lv-${esc(HOME_LEVEL_TONE[i.level])}" aria-hidden="true"></span>${i.ack || !uiCanEdit('home') ? '' : `<input type="checkbox" class="hm-pick" data-home-pick="${esc(i.key)}" aria-label="Chọn việc: ${esc(homeCleanTitle(i.title))}"${homeState.picked.has(i.key) ? ' checked' : ''}>`}
        <span class="hm-t">${esc(homeCleanTitle(i.title))}</span>
        <span class="hm-r">${(h => h ? `<b>${esc(h.name)}</b>` : '')(homeHandler(i))}${i.ack && i.ack.until ? `<b>tới ${esc(uiDate(i.ack.until))}</b>` : ''}${esc(i.sourceLabel)}</span>
        <span class="hm-m">${first < 0 ? '' : `<b class="hm-lead">Làm trước ${first + 1}: ${esc([homeRank(i).why, i.fresh ? 'mới' : ''].filter(Boolean).join(', ') || i.sourceLabel)}.</b> `}${i.ip ? `<span class="mono">${esc(i.ip)}</span> · ` : ''}${esc(i.due ? `Hạn ${uiDate(i.due)} · ` : '')}${esc(homeRowBrief(i, sd.context))}</span>
        <span class="sr-only">Mức ${esc(i.levelLabel)}</span></li>`;
  };
  const groupHtml = (key, members) => {
    const open = homeState.open_[key] || members.some(i => i.key === homeState.selected), head = members[0], cause = homeCause(head);
    const n = members.filter(i => homeState.picked.has(i.key)).length;
    const names = members.slice(0, 2).map(i => homeObjName(homeCleanTitle(i.title))).join(', ');
    return `<li class="hm-grp" role="presentation"><span class="hm-lv lv-${esc(HOME_LEVEL_TONE[head.level])}" aria-hidden="true"></span>${head.ack || !uiCanEdit('home') ? '<span></span>' : `<input type="checkbox" class="hm-pick" data-home-pickgrp="${esc(key)}" aria-label="Chọn ${esc(fmtInt(members.length))} việc: ${esc(cause)}"${n === members.length ? ' checked' : ''}>`}
      <button type="button" class="hm-grp-t" data-home-grp="${esc(key)}" aria-expanded="${open}"><span class="hm-t">${esc(fmtInt(members.length))} việc: ${esc(cause)}</span><span class="hm-m">${esc(names)}${members.length > 2 ? ` và ${esc(fmtInt(members.length - 2))} khác` : ''} · ${esc(head.sourceLabel)}</span></button><i data-lucide="${open ? 'chevron-up' : 'chevron-down'}"></i></li>${open ? members.map(i => rowHtml(i, true)).join('') : ''}`;
  };
  const groups = (homeState.view === 'done' ? HOME_PUT_AWAY : HOME_GROUPS).map(([lvl, label]) => {
    const all = items.filter(i => (homeState.view === 'done' ? i.ack.state : i.level) === lvl);
    if (!all.length) return '';
    const entries = [], at = new Map();      // one entry = a row, or the rows of one cause
    all.forEach(i => {
      const k = folded(i) ? homeGroupKey(i) : '';
      if (!k) entries.push({ items: [i] });
      else if (at.has(k)) at.get(k).items.push(i);
      else { at.set(k, { key: k, items: [i] }); entries.push(at.get(k)); }
    });
    // A level shows HOME_ROWS entries until "Xem thêm": 100 flat rows are not scannable, least of all on a phone.
    const g = homeState.more[lvl] ? entries : entries.slice(0, homeRows());
    const mine = entries.find(e => e.items.some(i => i.key === homeState.selected));
    if (mine && !g.includes(mine)) g.push(mine);
    const rest = entries.slice(g.length).length && entries.filter(e => !g.includes(e)).reduce((sum, e) => sum + e.items.length, 0);
    return `<li class="hm-group" role="presentation"><span>${esc(label)}</span><span>${esc(fmtInt(all.length))} việc</span></li>` +g.map(e => (e.key ? groupHtml(e.key, e.items) : rowHtml(e.items[0]))).join('')
      + (rest ? `<li class="hm-more" role="presentation"><button class="link-btn" type="button" data-home-more="${esc(lvl)}">Xem thêm ${esc(fmtInt(rest))} việc ${esc(label.toLowerCase())}</button></li>` : '');
  }).join('');
  homeState.shown = shown;
  const n = o.error ? {} : { open: o.total, mine, unassigned };      // not read: no number, never 0
  const views = HOME_VIEWS.map(([k, t]) => `<button class="hm-view" type="button" data-home-view="${k}" aria-pressed="${homeState.view === k}">${esc(t)}${
    k in n ? ` <span class="n">${esc(fmtInt(n[k]))}</span>` : ''}</button>`).join('');
  const allShown = shown.length > 0 && shown.every(k => homeState.picked.has(k));
  const filters = [homeState.level, homeState.entry || homeState.source].filter(Boolean).length;
  const typing = $('#homeMount [data-home-q]'), hadFocus = document.activeElement === typing;
  const keep = uiSheetKeep($('#homeMount'));      // a redraw (assign, tick, filter) must not drop an open phone sheet
  $('#homeMount').innerHTML = `
    <section class="hm-now" aria-label="Kết luận hôm nay">${uiPill(v.tone, v.label)}<h2>${esc(v.text)}${o.error ? '' : uiInfo('Mới: mở ra hoặc nặng thêm trong 24 giờ qua. Danh sách này là việc của riêng bạn: đánh dấu xong hay ẩn chỉ đổi ở đây. Trang Sự cố là hồ sơ chung của cả nhóm: ai nhận, đóng lúc nào.', 'Việc mới, Inbox và Sự cố')}</h2>
      <p class="hm-now-sub">${[v.sub && `${esc(v.sub)}${o.incidents ? uiInfo(`Inbox gom việc theo đối tượng, sự cố đếm riêng: đang mở ${fmtInt(o.total)} việc, ${fmtInt(o.incidents.count)} sự cố chưa ai nhận.`, 'Số việc và số sự cố') : ''}`, b && b.available && b.capacityReason ? `<button class="link-btn" type="button" data-nav-link="executive">Capacity: ${esc(b.capacityReason)}</button>` : '',
        nContention ? `<button class="link-btn" type="button" data-nav-link="cap-contention">${esc(fmtInt(nContention))} việc nghẽn tài nguyên</button>` : '',
        o.hidden && o.hidden.snooze ? `<button class="link-btn" type="button" data-home-view="done">${esc(fmtInt(o.hidden.snooze))} việc đang ẩn</button>` : '',
        o.hiddenIncidents && o.hiddenIncidents.count ? `<a class="inline-link" href="#/incidents">${esc(fmtInt(o.hiddenIncidents.count))} sự cố (${esc(HOME_LEVEL_TEXT[o.hiddenIncidents.worst].toLowerCase())}) còn mở sau việc bạn đã ẩn / xong</a>` : '', uiPartialRole() ? 'Chỉ tính các phần bạn được xem.' : ''].filter(Boolean).map(x => `<span>${x}</span>`).join('')}</p>
      ${homeState.aiOn ? '<button class="btn btn-ghost btn-sm" type="button" data-home-ai><i data-lucide="sparkles"></i>AI tóm tắt hôm nay</button>' : ''}</section>
    <div id="homeAiBrief"></div>
        ${d.unavailable.length ? `<p class="criteria-status">Tạm thời không đọc được: ${esc(d.unavailable.map(k => d.sources[k].label).join(', '))}.</p>` : ''}
    <section class="hm-split hm-sheet panel${groups ? '' : ' hm-empty'}" aria-label="Inbox" data-sel-param="item">
      <div class="hm-list">
        <div class="hm-toolbar"><div class="hm-views" role="group" aria-label="Chế độ xem">${views}</div>
          <input type="search" class="hm-q" data-home-q data-nodirty value="${esc(homeState.q)}" placeholder="Tìm việc, VM, IP…" aria-label="Tìm trong danh sách việc theo tiêu đề, đối tượng, IP">
          ${uiPhoneFold(`${homeDomainSelect(d, homeState.view === 'done' ? d.items : o.items.filter(i => !i.ack))}
          <label class="hm-lvsel"><span class="sr-only">Lọc theo mức</span><select data-home-level-sel>
          <option value="">Mọi mức</option>${HOME_GROUPS.map(([l, t]) => `<option value="${esc(l)}"${homeState.level === l ? ' selected' : ''}>${esc(HOME_LEVEL_TEXT[l])}${homeState.view === 'done' || d.error ? '' : ` (${esc(fmtInt(o.items.filter(i => !i.ack && i.level === l).length))})`}</option>`).join('')}</select></label>
          <button class="btn btn-ghost btn-sm" type="button" data-home-refresh title="Đọc lại từ mọi module"><i data-lucide="refresh-cw"></i><span class="sr-only">Làm mới</span></button>`, { active: filters })}</div>
        ${filters || homeState.q ? `<div class="hm-filters"><span role="status">Đang hiện <b>${esc(fmtInt(items.length))} / ${esc(fmtInt(d.items.filter(i => homeInView(i, currentUser ? currentUser.username : '')).length))}</b> · ${
          esc([homeState.q && `“${homeState.q}”`, homeState.level && HOME_LEVEL_TEXT[homeState.level], (homeState.entry || homeState.source) && homeDomainText(d.error ? o : d)].filter(Boolean).join(' · '))}</span><button class="chip-x" type="button" data-home-unfilter>Bỏ lọc</button></div>` : ''}
        ${homeState.view !== 'done' && bulk.length && uiCanEdit('home') ? `<div class="hm-bulk">${shown.length ? `<label><input type="checkbox" data-home-pickall${allShown ? ' checked' : ''}> Chọn tất cả đang hiện (${esc(fmtInt(shown.length))})</label>` : ''}
${allShown && picked.length < bulk.length ? `<button class="link-btn" type="button" data-home-picktotal>Chọn cả ${esc(fmtInt(bulk.length))} việc</button>` : ''}
${picked.length ? `<span role="status">Đang chọn <b>${esc(fmtInt(picked.length))}</b> việc${picked.length > HOME_BULK_MAX ? `, mỗi lần xử lý ${esc(fmtInt(HOME_BULK_MAX))} việc đầu` : ''}</span>
          <button class="btn btn-secondary btn-sm" type="button" data-home-take-bulk>Nhận</button>
          <button class="btn btn-secondary btn-sm" type="button" data-home-bulk-people>Giao cho…</button>
          <button class="btn btn-secondary btn-sm" type="button" data-home-bulk="snooze">Ẩn 7 ngày</button>
          <button class="btn btn-secondary btn-sm" type="button" data-home-bulk="done">Đánh dấu xong</button>` : ''}</div>` : ''}
        ${groups ? `<ul class="hm-rows" role="listbox" tabindex="0" aria-label="Việc, sắp theo mức">${groups}</ul>`
          : d.error ? uiError(`Chưa tải được danh sách việc, đừng hiểu là không có việc. ${d.error}`, 'data-home-refresh')
          : `${uiEmpty(homeState.view === 'done' ? 'Chưa có việc nào được đánh dấu xong hay đang ẩn.' : homeState.view === 'mine' ? 'Chưa có việc nào giao cho bạn.' : 'Không có việc cần xử lý theo bộ lọc này.')}
            ${homeState.q ? `<p class="hm-empty-next"><button class="btn btn-secondary btn-sm" type="button" data-home-find>Tìm “${esc(homeState.q)}” trên toàn ứng dụng (Ctrl K)</button>${
              homeState.view !== 'done' ? ' <button class="btn btn-ghost btn-sm" type="button" data-home-view="done">Xem việc đã xong / ẩn</button>' : ''}</p>` : ''}
            ${homeState.view !== 'open' ? `<p class="hm-empty-next"><button class="btn btn-secondary btn-sm" type="button" data-home-view="${homeState.view === 'mine' && unassigned ? 'unassigned' : 'open'}">Xem ${
              homeState.view === 'mine' && unassigned ? `${esc(fmtInt(unassigned))} việc chưa ai nhận` : 'việc cần xử lý'}</button></p>` : ''}`}
        ${homeState.view !== 'done' && o.capped.length ? `<p class="criteria-status hm-cap">${esc(o.capped.map(k => o.sources[k].label).join(', '))}: chỉ hiện các việc nặng nhất, xem đủ ở trang của mục.</p>` : ''}
        ${groups ? `<p class="hm-hint"><span><kbd>J</kbd> <kbd>K</kbd> chuyển việc</span><span><kbd>E</kbd> xong</span><span><kbd>H</kbd> ẩn 7 ngày</span><span><kbd>N</kbd> nhận việc</span><span><kbd>Ctrl K</kbd> tìm</span><span><kbd>?</kbd> mọi phím tắt</span></p>` : ''}
      </div>
      <div class="hm-detail" id="homeDetail" aria-live="polite"></div>
    </section>`;
  if (typing) { $('#homeMount [data-home-q]').replaceWith(typing); if (hadFocus) typing.focus(); else typing.value = homeState.q; }      // same node: typing (and its IME) goes on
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
  const list = homeListParts(sd.context);
  // taking: the item alone by default; its open incident too when no other unclaimed item hangs on it, else the choice is explicit
  const me = currentUser ? currentUser.username : '', unowned = !homeHandler(i), inc = i.incident && i.incident.status === 'open' && uiCanEdit('incidents') ? i.incident : null;
  const mates = inc ? homeMates(i) : 0;
  const incName = inc && (inc.openIds.length > 1 ? `${fmtInt(inc.openIds.length)} sự cố` : `sự cố #${inc.id}`);
  const mine = !!me && homeMine(i, me);      // once mine, "done" is the next step; its open incident stays a second choice
  const incTake = mine && !i.ack && inc ? `<button class="btn btn-secondary btn-sm" type="button" data-home-take-inc data-key="${esc(i.key)}"><i data-lucide="users"></i>${mates ? `Nhận cả ${esc(incName)} (gồm ${esc(fmtInt(mates + 1))} việc)` : `Nhận ${esc(incName)}`}</button>` : '';
  const takeBtn = me && !i.ack && !mine ? `<button class="btn btn-${unowned ? 'primary' : 'secondary'} btn-sm" type="button" data-home-take data-key="${esc(i.key)}"><i data-lucide="user-plus"></i>${
    mates ? 'Nhận việc này' : `Nhận việc${inc ? ` (và ${esc(incName)})` : ''}`} <kbd>N</kbd></button>${
    mates ? `<button class="btn btn-secondary btn-sm" type="button" data-home-take-inc data-key="${esc(i.key)}"><i data-lucide="users"></i>Nhận cả ${esc(incName)} (gồm ${esc(fmtInt(mates + 1))} việc)</button>` : ''}` : '';
  const openBtn = i.page ?`<a class="btn btn-secondary btn-sm" href="${esc(homeLink(i.page, i.query))}"><i data-lucide="arrow-up-right"></i>${esc(i.pageLabel && i.pageLabel !== 'Mở trang' ? i.pageLabel : `Mở ${NAV_ITEMS[i.page] ? NAV_ITEMS[i.page].label : i.sourceLabel}`)}</a>` : '';
  box.innerHTML = `
    ${uiSheetBar('data-home-back', 'Về danh sách việc')}
    <div class="hm-d-top">${uiPill(HOME_LEVEL_TONE[i.level], i.levelLabel)}<h3>${esc(homeCleanTitle(i.title))}</h3></div>
    <div class="hm-d-meta"><span>${esc(i.sourceLabel)}</span>${i.ip ? `<span class="mono">${esc(i.ip)}</span>` : ''}${i.due ? `<span>Hạn ${esc(uiDate(i.due))}</span>` : ''}
      ${i.assignee ? `<span>Ai xử lý: <b>${esc(i.assignee.displayName)}</b> (giao bởi ${esc(i.assignee.assignedBy)})</span>` : (i.incident && i.incident.status !== 'resolved' ? '' : '<span>Chưa ai nhận</span>')}
      ${i.ack ? `<span>${i.ack.state === 'done' ? 'Đã đánh dấu xong' : `Đang ẩn tới ${esc(uiDate(i.ack.until))}`}</span>` : ''}</div>
    ${i.incident ? `<p class="hm-inc"><a href="#/incidents?id=${esc(String(i.incident.id))}">Sự cố #${esc(String(i.incident.id))}</a>
      · ${esc(INC_STATUS[i.incident.status] || i.incident.status)}
      · ${[i.incident.status === 'acked' && i.incident.ackedBy ? `${esc(i.incident.ackedBy)} đã nhận` : i.incident.status === 'open' ? 'sự cố chưa có người nhận' : '',
        i.incident.assignee ? `giao cho <b>${esc(i.incident.assigneeName || i.incident.assignee)}</b>` : ''].filter(Boolean).join(' · ')}${
        i.incident.count > 1 ? ` · ${esc(fmtInt(i.incident.count))} sự cố trong việc gộp này` : ''}
      ${i.incident.status !== 'resolved' && uiCanEdit('home') && uiCanEdit('incidents') ? '<span class="muted-sub">Đánh dấu xong sẽ hỏi có đóng cả sự cố này không.</span>' : ''}</p>` : ''}
    <div class="hm-d-actions">
      ${!uiCanEdit('home') ? openBtn : `${i.ack ? `<button class="btn btn-secondary btn-sm" type="button" data-home-ack="undo" data-key="${esc(i.key)}">Hiện lại</button>${openBtn}` : `${takeBtn || `<button class="btn btn-primary btn-sm" type="button" data-home-ack="done" data-key="${esc(i.key)}"><i data-lucide="check"></i>Đánh dấu xong <kbd>E</kbd></button>${incTake}`}${openBtn}`}
      ${uiMoreMenu([
        ...(!i.ack && takeBtn ? [{ attr: `data-home-ack="done" data-key="${esc(i.key)}"`, label: 'Đánh dấu xong (E)' }] : []),
        ...(i.ack ? [] : [1, 7, 30].map(n => ({ attr: `data-home-ack="snooze" data-days="${n}" data-key="${esc(i.key)}"`, label: `Ẩn ${n} ngày${n === 7 ? ' (H)' : ''}` }))),
        { attr: 'data-home-load-people', label: i.assignee ? 'Đổi người xử lý…' : 'Giao việc…' }], 'Thao tác khác', { text: 'Khác', icon: 'ellipsis' })}`}
    </div>
    <div class="hm-d-sec"><h4>Nên làm gì</h4><p>${esc(sd.action || HOME_NEXT[i.source] || 'Mở trang để xem chi tiết và xử lý.')}</p></div>
    ${!sd.context || ((i.objects || 0) > 1 && (i.events || []).length) ? '' : list ? `<details class="hm-d-sec hm-objs"><summary>${homeListCut(sd.context, i.title) ? `${esc(fmtInt(list.length))} đối tượng đầu danh sách` : `${esc(fmtInt(list.length))} đối tượng`}</summary><p>${esc(sd.context)}</p></details>`
      : `<div class="hm-d-sec"><h4>Nội dung</h4><p>${esc(sd.context)}</p></div>`}
    ${homeDrillHtml(i)}
`;
  refreshIcons();
}

function homeSelect(key, focusList) {
  homeState.selected = key;
  homeSyncUrl(key);
  const lb = $('#homeMount .hm-rows');
  if (!lb) return;
  uiListSelect('#homeMount .hm-rows', 'key', key, focusList);
  const sheet = !focusList && uiSheetMode();
  if (sheet) { homeRenderDetail(); homeOpenDetail(true); return; }   // full-screen sheet: no cross-fade, focus its back button
  uiViewSwap(() => homeRenderDetail());
}

/* Below 1024 px the detail is a full-screen sheet over the list (MASTER §1.3), with a way back to the same row. */
const homeOpenDetail = (on) => uiSheet($('#homeMount .hm-split'), on);

/* The row the keys act on must stay in view after a redraw. */
const homeShowSelected = () => $('#homeMount .hm-rows [aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });

async function homeAck(key, action, days = 7) {
  if (action !== 'undo') homeState.hold = null;
  const shown = homeVisibleItems().map(i => i.key);      // the order on screen: rows keep it, the next one takes the selection
  if (action !== 'undo') homeState.pin = new Map(shown.map((k, n) => [k, n]));
  const it = homeState.data.items.find(i => i.key === key);
  // one model: a done item with an open incident asks first — close the incident for everyone too, only mark done, or cancel
  const inc = action === 'done' && uiCanEdit('incidents') && it && it.incident && it.incident.status !== 'resolved' ? it.incident : null;
  const ids = inc ? inc.openIds : [], many = ids.length > 1, incs = many ? `${fmtInt(ids.length)} sự cố` : `sự cố #${ids[0]}`;
  let note = null;
  const closed = [];
  if (inc) {
    // primary (and Enter) = only mark done; uiPrompt returns false for the other button, so read the note from its input
    const r = await uiPrompt('Nguyên nhân / cách xử lý', '',
      { title: many ? `Việc này gộp ${incs} còn mở` : `Sự cố #${inc.id} của việc này còn mở`,
        note: `${many ? `${ids.slice(0, 5).map(x => `#${x}`).join(', ')}${ids.length > 5 ? ` và ${fmtInt(ids.length - 5)} sự cố khác` : ''}. ` : ''}${many ? 'Các sự cố này' : 'Sự cố này'} gồm ${fmtInt(homeState.data.items.filter(x => x.incident && x.incident.openIds.some(id => ids.includes(id))).length)} việc trong Inbox. Chỉ đánh dấu xong, hay đóng cả ${incs} cho mọi người? Ghi chú có thể để trống; có ghi thì được lưu vào sự cố.`,
        okLabel: 'Chỉ đánh dấu xong', altLabel: many ? `Đóng cả ${incs}` : 'Đóng cả sự cố',
        required: (many || inc.level === 'crit') && 'Ghi lý do trước khi đóng sự cố còn lỗi ở nguồn.', maxLength: 2000, multiline: true });
    if (r === null) return;                         // Huỷ: nothing changes
    if (r === false) note = $('#uiPromptInput').value;
    else if (r.trim()) for (const id of ids) await api.incidents.incidentAction(id, 'note', { body: { note: r } });
  }
  if (note !== null) {      // close first: an item marked done must not hide an incident that stayed open
    try { for (const id of ids) { await api.incidents.incidentAction(id, 'resolve', { body: { note } }); closed.push(id); } }
    catch (err) { homeInboxInvalidate(); uiFail(`Mới đóng được ${fmtInt(closed.length)} / ${fmtInt(ids.length)} sự cố, việc chưa đánh dấu xong`, err); return; }
  }
  await api.home.ackItem({ body: { key, action, days } });
  homeInboxInvalidate();   // the shared copy predates both changes
  const idx = shown.indexOf(key);
  homeState.selected = action === 'undo' ? key : shown[idx + 1] || shown[idx - 1] || '';
  await renderHomeView();
  uiFocusList('#homeMount .hm-rows');
  homeShowSelected();
  if (action === 'undo' && it) uiToast(`Đã hiện lại: ${homeCleanTitle(it.title)}.`);
  if (action !== 'undo' && it) {
    const after = !inc ? '' : closed.length === ids.length ? ` Đã đóng ${incs}.` : ` Còn ${fmtInt(ids.length - closed.length)} sự cố vẫn mở.`;
    uiToast(`${action === 'done' ? 'Đã đánh dấu xong' : `Đã ẩn ${days} ngày`}: ${homeCleanTitle(it.title)}.${after}`, { undo: async () => {
      try { for (const id of closed) await api.incidents.incidentAction(id, 'reopen'); }
      finally { await homeAck(key, 'undo'); const l = $('#homeMount .hm-rows'); if (l) l.focus(); }       // the mark comes off even when an incident cannot be reopened
    } });
  }
}

const HOME_ACK_FAIL = { done: 'Chưa đánh dấu xong được việc này', snooze: 'Chưa ẩn được việc này', undo: 'Chưa hiện lại được việc này' };
const homeTryAck = (key, action, days) => homeAck(key, action, days).catch(err => uiFail(HOME_ACK_FAIL[action], err, () => homeTryAck(key, action, days)));

async function homeAckMany(keys, action, still = '') {
  homeState.pin = null;
  await api.home.ackItem({ body: { keys, action, days: 7 } });
  homeInboxInvalidate();
  if (action !== 'undo') { homeState.selected = ''; homeState.picked.clear(); }
  await renderHomeView();
  if (action === 'undo') { uiToast(`Đã hiện lại ${fmtInt(keys.length)} việc.`); return; }
  uiToast(`${action === 'done' ? 'Đã đánh dấu xong' : 'Đã ẩn 7 ngày'} ${fmtInt(keys.length)} việc.${still}`, { undo: () => homeAckMany(keys, 'undo') });
}

/* Who gets the item(s): the same dialog as an incident; null = cancelled. */
const homePickPerson = (key, now, opts = {}) => incPickAssignee(key, now ? now.username : '', now ? now.displayName : '',
  { title: 'Giao việc', load: () => api.home.inboxAssignees({ query: { key } }), ...opts });

/* Other unclaimed items of the same open incidents: taking this one claims them too, so say how many. */
const homeMates = (i, ids = i.incident.openIds) => homeState.data.items.filter(x => x !== i && !x.ack && !homeHandler(x) && x.incident && x.incident.openIds.some(id => ids.includes(id))).length;

/* Give items to people ([[key, username | null]], one call each). The rows stay put and keep the focus; the toast
   hands them back to who had them. */
async function homeAssign(pairs, opts = {}) {
  const { undoing = false, bulk = false, unack = [], whole } = opts;
  const rows = homeVisibleItems().map(i => i.key);
  if (!homeState.pin) homeState.pin = new Map(rows.map((k, n) => [k, n]));
  homeState.hold = new Set(rows);      // a row just given away stays on screen until the list is redrawn for something else
  const was = [], failed = [];
  let who = '', title = '';
  const took = [];
  for (const id of unack) try { await api.incidents.incidentAction(id, 'unack'); } catch (err) { failed.push(err.message); }
  for (const [key, assignee] of pairs) {
    const it = homeState.data.items.find(x => x.key === key);
    if (!it) continue;
    const old = it.assignee ? it.assignee.username : null;
    try {
      it.assignee = (await api.home.assignItem({ body: { key, assignee } })).assignee;
      was.push([key, old]); who = it.assignee ? it.assignee.displayName : ''; title = homeCleanTitle(it.title);
    } catch (err) { failed.push(err.message); }
  }
  // taking one item yourself takes its open incident too (one owner, not two) — unless other unclaimed items hang on it,
  // then only "Nhận cả sự cố" (whole) does
  const own = pairs.length === 1 && !undoing && was.length && currentUser && pairs[0][1] === currentUser.username
    ? homeState.data.items.find(x => x.key === pairs[0][0]) : null;
  const incOpen = own && own.incident && own.incident.status === 'open' && uiCanEdit('incidents') ? own.incident : null;
  const others = incOpen ? homeMates(own) : 0;
  const mineInc = incOpen && (whole ?? !others) ? incOpen : null;
  for (const id of (mineInc && mineInc.openIds) || []) {
    try { await api.incidents.incidentAction(id, 'ack'); took.push(id); } catch (err) { if (err.status !== 409) failed.push(err.message); }      // 409: someone has it
  }
  const mates = took.length ? homeMates(homeState.data.items.find(x => x.key === pairs[0][0]), took) : 0;
  homeInboxInvalidate();
  if (bulk) { homeState.picked.clear(); }
  if (took.length || unack.length) await renderHomeView(); else homeRender();
  $($('#homeMount .hm-split.hm-open') ? '#homeDetail .hm-d-actions .btn' : '#homeMount .hm-rows')?.focus({ preventScroll: true });
  homeShowSelected();
  const verb = currentUser && pairs[0][1] === currentUser.username ? 'nhận' : 'giao';
  const miss = failed.length ? ` ${fmtInt(failed.length)} việc chưa ${verb} được: ${failed[0]}` : '';
  if (!was.length) {
    if (failed.length) return uiFail(`Chưa ${verb} được việc`, new Error(failed[0]), () => homeAssign(pairs, opts));
    uiToast('Việc này không còn trong danh sách.'); return;
  }
  if (undoing) { uiToast(`Đã trả lại người xử lý cũ.${miss}`); return; }
  const what = pairs.length > 1 ? `${fmtInt(was.length)} việc` : title;
  uiToast(`${who ? `Đã giao cho ${who}` : 'Đã bỏ giao'}: ${what}.${took.length ? ` Đã nhận cả ${took.length > 1 ? `${fmtInt(took.length)} sự cố` : `sự cố #${took[0]}`}${mates ? `, nên ${fmtInt(mates)} việc khác cùng sự cố cũng tính là đã có người nhận` : ''}.` : incOpen && others ? ` Chỉ nhận việc này; sự cố #${incOpen.id} và ${fmtInt(others)} việc còn lại vẫn chưa ai nhận.` : ''}${miss}`,{ undo: () => homeAssign(was, { undoing: true, unack: took }) });
}

/* The one count of open items, shared by the menu badges, the "Cần xử lý" tab and the domain filter: per menu
   entry (by the item's page, else its source's page) and overall ('home'): n items, c of them VƯỢT NGƯỠNG, b CẢNH BÁO. */
function homeEntryOf(i) {
  const route = typeof PAGE_ROUTE !== 'undefined' ? PAGE_ROUTE[i.page] || PAGE_ROUTE[HOME_SOURCE_PAGE[i.source]] : null;
  return route && route.entry ? route.entry.key : '';
}
function homeCounts(items) {
  const per = {}, open = items.filter(i => !i.ack);
  const bump = (entry, lvl, fresh) => {
    const p = per[entry] || (per[entry] = { n: 0, c: 0, b: 0, f: 0 });
    p.n += 1; if (fresh) p.f += 1; if (lvl === 'crit') p.c += 1; if (lvl === 'bad') p.b += 1;
  };
  open.forEach(i => { const e = homeEntryOf(i), f = !!i.fresh && !homeHandler(i); if (i.page) bump(`tab:${i.page}`, i.level, f); if (e) { bump(e, i.level, f); const by = per[e].by || (per[e].by = {}); by[i.sourceLabel] = (by[i.sourceLabel] || 0) + 1; } bump('home', i.level, f); });
  return per;
}

/* Under a page verdict: the open inbox items of this page's menu entry (= its menu badge), by source. */
function homeVerdictInbox(box, source) {   // the line under a page verdict: open items of this menu entry (or one source)
  if (!box) return;
  const fill = (d) => {
    const route = PAGE_ROUTE[activeNavId], e = route && route.entry && route.entry.key;
    const items = e ? (d.items || []).filter(i => !i.ack && (source ? i.source === source : homeEntryOf(i) === e)) : [];
    const v = box.matches('.verdict') ? box : box.querySelector('.verdict');
    if (!items.length || !v || v.querySelector('.verdict-inbox')) return;
    // The next step, last in the band's aside (critique 25/11/2026: it was a link at the end of a sentence). Same number as
    // the menu badge; a grouped row of N objects says so, so "2 việc" next to "4 alarm" adds up. The Inbox ignores the page's scope: say it.
    const obj = items.reduce((n, i) => n + (i.objects || 1), 0), fresh = items.filter(i => i.fresh).length;
    (v.querySelector('.verdict-aside') || v).insertAdjacentHTML('beforeend', `<p class="verdict-inbox"><a class="btn btn-ghost btn-sm" href="#/home?${source ? `source=${encodeURIComponent(source)}` : `entry=${encodeURIComponent(e)}`}">Xử lý ${
      esc(fmtInt(items.length))} việc ${scopeActive() ? 'toàn tổ chức' : 'của mục này'} trong Inbox<i data-lucide="arrow-right"></i></a><span>${obj > items.length ? `${esc(fmtInt(obj))} đối tượng gộp trong ${esc(fmtInt(items.length))} việc · ` : ''}${
      fresh ? `${esc(fmtInt(fresh))} việc mới trong 24 giờ` : 'đều tồn đọng từ trước'}</span></p>`);
    refreshIcons();
  };
  const s = homeInboxShared;
  if (s && s.data && Date.now() - s.at <= 30000) fill(s.data);        // same copy as the badges: no request, no flicker
  else homeInboxOpen().then(fill).catch(() => { /* optional line */ });
}

function homeNavBadges(d) {
  if (!d || !Array.isArray(d.items) || typeof PAGE_ROUTE === 'undefined') return;
  const per = homeCounts(d.items);
  // "Sự cố & thay đổi": incidents nobody has picked up yet, toned by their worst level
  const inc = d.incidents;
  // its own unit: incidents nobody picked up (a queue of its own), not the inbox items again
  if (inc && inc.count) per.incidents = { n: inc.count, f: 0, c: inc.crit || 0, b: inc.bad || 0, unit: 'sự cố', tip: 'sự cố chưa ai nhận (các việc Inbox gom theo đối tượng)' };
  homeBadgePer = per;
  homeBadgeFailed = false;
  homeApplyBadges();
}

/* Counts on the open group's sub-menu entries and, summed, on every rail group (icon badge). */
let homeBadgePer = null, homeBadgeFailed = false;
function homeApplyBadges() {
  const per = homeBadgePer;
  if (typeof MENU === 'undefined') return;
  if (!per) {      // never read: "unknown" must not look like "nothing to do" (a later read replaces these)
    if (!homeBadgeFailed) return;
    $$('#mainNav .nav-item, #rail .rail-item[data-group]').forEach(b => {
      const c = b.querySelector('.nav-count') || b.appendChild(document.createElement('span'));
      c.className = `nav-count is-unknown${b.matches('.rail-item') ? ' rail-count' : ''}`;
      c.innerHTML = '<span class="sr-only">: chưa đọc được số việc</span><span class="nav-count-v" aria-hidden="true">?</span>';
      c.title = 'Chưa đọc được số việc';
    });
    return;
  }
  const sum = (entries) => entries.reduce((a, en) => {
    const p = per[en.key];
    return p && !p.unit ? { n: a.n + p.n, c: a.c + p.c, b: a.b + p.b, f: a.f + p.f } : a;   // incidents are their own queue, not "việc"
  }, { n: 0, c: 0, b: 0, f: 0 });
  const phrase = (p) => `${fmtInt(p.n)} ${p.unit || 'việc'}`;
  const put = (el, cls, p, tip) => {
    let c = el.querySelector('.nav-count');
    if (!p || !p.n) { if (c) c.remove(); return; }
    if (!c) { c = document.createElement('span'); el.appendChild(c); }
    c.className = cls;      // a count of open Inbox work, never a level: the page's own sentence says how bad it is (the rail shows a dot only)
    c.innerHTML = `<span class="sr-only">: ${esc(phrase(p))}</span>${cls.includes('rail') ? '' : `<span class="nav-count-v" aria-hidden="true">${esc(fmtInt(p.n))}<small>${p.unit ? ' chưa nhận' : ' việc'}</small></span>`}`;
    c.title = tip || '';
  };
  $$('#mainNav .nav-item').forEach(b => {
    const p = per[b.dataset.entry];
    // "Capacity 5" next to an all-safe Capacity page: the tooltip names what the 5 are (e.g. Nghẽn tài nguyên 5)
    put(b, 'nav-count', p, p && (p.tip ? `${phrase(p)}: ${p.tip}` : [phrase(p), ...Object.entries(p.by || {}).map(([s, n]) => `${s}: ${n} việc`)].join(' · ')));
  });
  $$('#pageTabs [data-nav-link]').forEach(b => {      // the tabs share out their entry's count
    const p = per[`tab:${b.dataset.navLink}`];
    put(b, 'nav-count', p, p && `${phrase(p)} đang mở trong Inbox`);
  });
  $$('#pageTabs [data-page-pick] option').forEach(o => {
    const p = per[`tab:${o.value}`], t = o.dataset.label || (o.dataset.label = o.textContent);
    o.textContent = p ? `${t} (${fmtInt(p.n)} việc)` : t;
  });
  $$('#rail .rail-item[data-group]').forEach(b => {
    const p = sum(MENU[+b.dataset.group].entries);
    put(b, 'nav-count rail-count', p.f ? p : null, `${phrase(p)} đang mở trong Inbox, ${fmtInt(p.f)} mới trong 24 giờ chưa ai nhận${MENU[+b.dataset.group].entries.some(en => per[en.key] && per[en.key].unit) ? ' · sự cố đếm riêng ở Sự cố & thay đổi' : ''}`);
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
let homeInvalidateTimer = null;
/* A run of writes (paying 20 instalments) reads the inbox once, after the last one. */
function homeInboxInvalidate() { homeInboxShared = null; clearTimeout(homeInvalidateTimer); homeInvalidateTimer = setTimeout(homeRefreshBadges, 1000); }
function homeRefreshBadges() {
  const run = () => homeInboxOpen().then(homeNavBadges).catch(() => { homeBadgeFailed = true; homeApplyBadges(); });      // the last counts stay; none yet = "?"
  run();
  if (!homeBadgeTimer) homeBadgeTimer = setInterval(run, 5 * 60 * 1000);
}
window.addEventListener('ico:navigated', () => { if (homeBadgeFailed) homeRefreshBadges(); });      // a failed read is retried on the next page


function homeBind() {
  if (homeState.bound) return;
  homeState.bound = true;
  const mount = $('#homeMount');
  mount.addEventListener('click', async (e) => {
    const t = (s) => e.target.closest(s);
    let b;
    if (t('[data-home-refresh]')) { homeState.pin = null; return renderHomeView(true); }
    if ((b = t('[data-home-take], [data-home-take-inc]'))) { b.disabled = true; return homeAssign([[b.dataset.key, currentUser.username]], { whole: b.matches('[data-home-take-inc]') || undefined }); }
    if ((b = t('[data-home-take-bulk]'))) { b.disabled = true; return homeAssign([...homeState.picked].slice(0, HOME_BULK_MAX).map(k => [k, currentUser.username]), { bulk: true }); }
    if (t('[data-home-bulk-people]')) {
      const keys = [...homeState.picked].slice(0, HOME_BULK_MAX), n = `${fmtInt(keys.length)} việc`;
      const who = await homePickPerson(keys[0], null, { title: `Giao ${n}`, ok: `Giao ${n}`, required: true });
      return who ? homeAssign(keys.map(k => [k, who]), { bulk: true }) : undefined;
    }
    if ((b = t('[data-home-bulk]'))) {
      const keys = [...homeState.picked].slice(0, HOME_BULK_MAX);   // the bulk buttons show only once something is picked
      const what = b.dataset.homeBulk === 'done' ? 'đánh dấu xong' : 'ẩn 7 ngày';
      const openInc = new Set(homeState.data.items.filter(i => keys.includes(i.key) && i.incident).flatMap(i => i.incident.openIds)).size;
      const still = openInc ? ` ${fmtInt(openInc)} sự cố của các việc này vẫn mở.` : '';
      const rest = homeState.picked.size - keys.length;
      if (!keys.length || !(await uiConfirm(`Bạn muốn ${what} ${fmtInt(keys.length)} việc${rest > 0 ? ` đầu trong ${fmtInt(homeState.picked.size)} việc đã chọn (${fmtInt(rest)} việc còn lại giữ nguyên)` : ' đã chọn'}?${still} Có thể hoàn tác ngay sau đó.`, { danger: false, okLabel: `${what[0].toUpperCase()}${what.slice(1)} ${fmtInt(keys.length)} việc` }))) return;
      b.disabled = true;
      const act = b.dataset.homeBulk, run = () => homeAckMany(keys, act, still).catch(err => { b.disabled = false; return uiFail(`Chưa ${what} được ${fmtInt(keys.length)} việc`, err, run); });
      await run();
      return;
    }
    if (t('[data-home-pick]') || t('[data-home-pickall]') || t('[data-home-pickgrp]')) return;   // handled on change; do not select the row
    if ((b = t('[data-home-grp]'))) {
      const key = b.dataset.homeGrp, open = b.getAttribute('aria-expanded') !== 'true';
      homeState.open_[key] = open;
      if (!open && homeVisibleItems().some(i => i.key === homeState.selected && homeGroupKey(i) === key)) homeState.selected = '';
      homeRender();
      return $$('#homeMount [data-home-grp]').find(x => x.dataset.homeGrp === key)?.focus();
    }
    if (t('[data-home-find]')) { openPalette(); const box = $('#palInput'); box.value = homeState.q; box.dispatchEvent(new Event('input')); return; }
    if (t('[data-home-picktotal]')) { homeState.picked = new Set(homeVisibleItems().filter(i => !i.ack).map(i => i.key)); return homeRender(); }
    if ((b = t('[data-home-more]'))) { homeState.more[b.dataset.homeMore] = true; return homeRender(); }
    if (t('[data-home-back]')) return homeOpenDetail(false);
    if ((b = t('[data-home-ai]'))) return homeAiBrief(b);
    if ((b = t('[data-home-view]'))) {
      const was = homeState.view; homeState.view = b.dataset.homeView; homeState.pin = null;
      return (was === 'done') !== (homeState.view === 'done') ? renderHomeView() : homeRender();
    }
    if (t('[data-home-unfilter]')) { homeState.pin = null; homeState.level = ''; homeState.entry = ''; homeState.source = ''; homeState.q = ''; homeRender(); return $('[data-home-q]').focus(); }
    if ((b = t('.hm-row'))) return homeSelect(b.dataset.key);
    if (t('[data-home-load-people]')) {
      const key = homeState.selected, now = homeState.data.items.find(x => x.key === key)?.assignee;
      const who = await homePickPerson(key, now);
      return who === null || who === (now ? now.username : '') ? undefined : homeAssign([[key, who || null]]);
    }
    if ((b = t('[data-home-ack]'))) {
      b.disabled = true;
      await homeTryAck(b.dataset.key, b.dataset.homeAck, Number(b.dataset.days) || 7);
      b.disabled = false;
    }
  });
  mount.addEventListener('change', async (e) => {
    const pk = e.target.closest('[data-home-pick]'), all = e.target.closest('[data-home-pickall]'), lv = e.target.closest('[data-home-level-sel]'), dm = e.target.closest('[data-home-domain-sel]');
    if (pk) {
      const k = pk.dataset.homePick;
      homeState.picked[pk.checked ? 'add' : 'delete'](k); homeRender();
      const n = [...$$('#homeMount [data-home-pick]')].find(x => x.dataset.homePick === k); if (n) n.focus();   // keep keyboard place after the redraw
      return;
    }
    if (all) { homeState.picked = new Set(all.checked ? homeState.shown : []); homeRender(); return $('[data-home-pickall]')?.focus(); }
    const grp = e.target.closest('[data-home-pickgrp]');
    if (grp) {
      const key = grp.dataset.homePickgrp, lead = homeVerdict(homeState.open).first.map(i => i.key);      // those rows stand alone, outside the group
      homeVisibleItems().filter(i => !i.ack && homeGroupKey(i) === key && !lead.includes(i.key)).forEach(i => homeState.picked[grp.checked ? 'add' : 'delete'](i.key));
      homeRender();
      return $$('#homeMount [data-home-pickgrp]').find(x => x.dataset.homePickgrp === key)?.focus();
    }
    if (lv) { homeState.pin = null; homeState.level = lv.value; homeRender(); return $('[data-home-level-sel]').focus(); }      // the redraw replaced the select under the keyboard
    if (dm) { homeState.pin = null; [homeState.entry, homeState.source] = dm.value.split('|'); homeRender(); return $('[data-home-domain-sel]').focus(); }
  });
  const search = (e) => {
    if (!e.target.matches('[data-home-q]') || e.isComposing) return;      // IME: wait for the finished word
    clearTimeout(homeState.qTimer);
    homeState.qTimer = setTimeout(() => { if (e.target.value === homeState.q) return; homeState.q = e.target.value; homeState.pin = null; homeRender(); }, 200);
  };
  mount.addEventListener('input', search);
  mount.addEventListener('compositionend', search);
  mount.addEventListener('keydown', async (e) => {
    const lb = e.target.closest('.hm-rows');
    if (!lb || e.ctrlKey || e.metaKey || e.altKey || (e.key === 'Enter' && e.target.closest('button'))) return;
    const keys = [...lb.querySelectorAll('[role="option"]')].map(o => o.dataset.key);
    const i = keys.indexOf(homeState.selected), k = e.key.toLowerCase();
    if (k === 'arrowdown' || k === 'j') { e.preventDefault(); if (keys.length) homeSelect(keys[Math.min(i + 1, keys.length - 1)], true); }
    else if (k === 'arrowup' || k === 'k') { e.preventDefault(); if (keys.length) homeSelect(keys[Math.max(i - 1, 0)], true); }
    else if (k === 'home' || k === 'end') { e.preventDefault(); if (keys.length) homeSelect(k === 'home' ? keys[0] : keys[keys.length - 1], true); }
    else if (k === 'enter') { const it = homeState.data.items.find(x => x.key === homeState.selected); if (it && it.page) location.hash = homeLink(it.page, it.query); }
    else if (!uiCanEdit('home')) return;
    else if (k === 'n' && currentUser && homeState.selected && homeState.view !== 'done') {
      e.preventDefault();
      const it = homeState.data.items.find(x => x.key === homeState.selected);
      if (!e.repeat && it?.assignee?.username !== currentUser.username) await homeAssign([[homeState.selected, currentUser.username]]);
    }
    else if ((k === 'e' || k === 'h') && homeState.selected && homeState.view !== 'done') {
      e.preventDefault();
      await homeTryAck(homeState.selected, k === 'e' ? 'done' : 'snooze');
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
    mount.addEventListener('click', (e) => {
      const mute = e.target.closest('[data-ag-ref]');
      if (mute) return agMute(mute);
      if (!e.target.closest('[data-ag-clear]')) return;
      agState.kind = ''; uiSetHashParams({ kind: '' }); agRender(); $('#agKind')?.focus();
    });
    mount.addEventListener('change', (e) => {
      const el = e.target.closest('#agKind, #agDays');
      if (!el) return;
      if (el.id === 'agDays') { agState.days = Number(el.value); api.home.putPrefs({ body: { agendaDays: agState.days } }).catch(() => { /* preference only */ }); renderAgendaView(); }
      else { agState.kind = el.value; uiSetHashParams({ kind: el.value }); agRender(); }
    });
  }
  const kind = uiHashParams().get('kind');
  agState.kind = AG_KIND[kind] || kind === 'muted' ? kind : '';
  try { agState.data = await api.home.agenda({ query: { days: agState.days } }); }
  catch (err) { mount.innerHTML = uiError(err.message); return; }
  agRender();
}

/* "Bỏ qua nhắc" / "Nhắc lại" from one row. */
async function agMute(btn) {
  const { agSource: source, agRef: ref } = btn.dataset, on = btn.dataset.agOn === '1';
  const it = agState.data.items.find(i => i.source === source && i.ref === ref);
  if (!it) return;
  let reason = '';
  if (on) {
    reason = await agAskReason(it.title);
    if (reason === null) return;
  }
  const pos = $$('#agendaMount [data-ag-ref]').indexOf(btn);
  const save = async (muted) => { await api.home.muteRenewal({ body: { source, ref, muted, reason: muted ? reason : undefined } }); await renderAgendaView(); };
  const focus = () => {
    const rows = $$('#agendaMount [data-ag-ref]');
    (rows.find(b => b.dataset.agSource === source && b.dataset.agRef === ref) || rows[Math.min(pos, rows.length - 1)] || $('#agKind'))?.focus();
  };
  try { await save(on); } catch (err) { uiToast(err.message); return; }
  focus();
  uiToast(`${on ? AG_MUTED : 'Đã bật nhắc lại'}: ${it.title}.`, on ? { undo: async () => { await save(false); focus(); } } : {});
}

function agRender() {
  const d = agState.data, mutedView = agState.kind === 'muted';
  const pool = d.items.filter(i => !!i.muted === mutedView);       // muted objects show only in their own view
  const items = pool.filter(i => mutedView || !agState.kind || i.kind === agState.kind);
  const groups = [];
  items.forEach(i => {
    const label = mutedView ? AG_MUTED : i.daysLeft < 0 ? 'Đã quá hạn' : i.daysLeft <= 7 ? '7 ngày tới' : i.daysLeft <= 30 ? 'Trong 30 ngày'
      : `Tháng ${i.date.slice(5, 7)}/${i.date.slice(0, 4)}`;
    let g = groups.find(x => x.label === label);
    if (!g) { g = { label, items: [] }; groups.push(g); }
    g.items.push(i);
  });
  // the verdict reads what is on screen and says which kind; other kinds that are late stay in the sentence, so a filter is never AN TOÀN (R4)
  const name = mutedView ? AG_MUTED : agState.kind ? AG_KIND[agState.kind] : '', late = items.filter(i => i.daysLeft < 0), soon = items.filter(i => i.daysLeft >= 0 && ['crit', 'bad'].includes(i.tone));
  const other = pool.filter(i => !mutedView && agState.kind && i.kind !== agState.kind && i.daysLeft < 0);
  const lead = late.length ? late : soon.length ? soon : items, first = [...lead].sort((a, b) => uiLevelCmp(a.tone, b.tone) || a.daysLeft - b.daysLeft)[0];
  const elsewhere = other.length ? ` Loại khác còn ${fmtInt(other.length)} mốc quá hạn.` : '';
  const meta = `${d.days} ngày tới${name ? ` · ${name}` : ''}`, clear = name ? '<button class="btn btn-secondary btn-sm" type="button" data-ag-clear>Bỏ lọc loại mốc</button>' : '';
  // an empty filter is neutral: the late milestones of other types are a note, not this view's level
  const worst = first && uiWorst(...lead.map(i => i.tone), other.length ? 'warn' : 'ok');
  const verdict = mutedView ? uiVerdict('info', meta, items.length ? `${fmtInt(items.length)} mốc đã bỏ qua nhắc.` : 'Chưa bỏ qua mốc nào.', [], 'Kết luận lịch hạn', clear)
    : !first ? uiVerdict(name ? 'info' : 'ok', meta, `Không có mốc ${name ? `“${name}”` : 'hạn'} nào trong khoảng này.`, elsewhere ? [elsewhere.trim()] : [], 'Kết luận lịch hạn', clear)
    : uiVerdictBand(worst, `${uiPill(worst, other.length && !late.length && !['crit', 'bad', 'warn'].includes(first.tone) ? 'Loại khác quá hạn' : agWord(first))}<span>${esc(meta)}</span>`,
      esc(`${late.length ? `${fmtInt(late.length)} mốc đã quá hạn, lâu nhất` : soon.length ? `${fmtInt(soon.length)} mốc sắp đến hạn, gần nhất` : 'Chưa mốc nào gấp, gần nhất'}: ${first.title} (${
        first.daysLeft < 0 ? `quá ${-first.daysLeft} ngày` : first.daysLeft ? `còn ${first.daysLeft} ngày` : 'hôm nay'}).${elsewhere}`), clear ? `<div class="verdict-decision">${clear}</div>` : '', 'Kết luận lịch hạn');
  const when = (i) => (i.daysLeft < 0 ? `Quá ${-i.daysLeft} ngày` : i.daysLeft ? `Còn ${i.daysLeft} ngày` : 'Hôm nay');
  // one line per milestone: level, date, title, kind and detail
  const muteBtn = (i) => (i.canMute ? `<button class="btn btn-secondary btn-sm" type="button" data-ag-source="${esc(i.source)}" data-ag-ref="${esc(i.ref)}" data-ag-on="${i.muted ? '' : '1'}" aria-label="${esc(`${i.muted ? 'Nhắc lại' : 'Bỏ qua nhắc'}: ${i.title}`)}">${i.muted ? 'Nhắc lại' : 'Bỏ qua nhắc'}</button>` : '');
  const row = (i) => `<li class="ag-row">${mutedView ? uiTag('Đã bỏ qua') : uiPill(i.tone, agWord(i))}<span class="ag-when"><b>${esc(when(i))}</b> ${esc(uiDate(i.date))}</span>
    <a class="inline-link ag-title" href="${esc(homeLink(i.page, i.query))}">${esc(homePct(i.title))}</a><span class="muted-sub ag-detail">${esc([AG_KIND[i.kind] || i.kind, homePct(i.detail), mutedView && agMutedText(i.muted, i.date)].filter(Boolean).join(' · '))}</span>${muteBtn(i)}</li>`;
  $('#agendaMount').innerHTML = `${verdict}<section class="panel">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lịch hạn${uiInfo('Mọi mốc có ngày: Opex, license (kể cả key vSphere), bảo hành Dell hết hạn, đợt thanh toán, báo giá, mốc dự án, diễn tập, key nguồn — kể cả mốc đã quá hạn trong 90 ngày. Mục đã bỏ qua nhắc xem ở Loại mốc.', 'Lịch hạn gồm gì')}</div></div>
      <div class="panel-toolbar">
        ${uiSelectField('agKind', 'Loại mốc', uiOption('', 'Tất cả loại', agState.kind) + Object.entries(AG_KIND).map(([k, t]) => uiOption(k, t, agState.kind)).join('') + uiOption('muted', AG_MUTED, agState.kind))}
        ${uiSelectField('agDays', 'Khoảng thời gian', [30, 60, 120, 180, 365].map(n => uiOption(n, `${n} ngày tới`, agState.days)).join(''))}</div></div>
    ${groups.length ? groups.map(g => `<div class="sp-h">${esc(g.label)}</div><ul class="ag-list">${g.items.map(row).join('')}</ul>`).join('')
      : uiEmpty('Không có mốc nào trong khoảng này.')}
  </section>`;
}
