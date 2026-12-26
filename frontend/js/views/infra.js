/* =========================================================
   Sức khoẻ hạ tầng (Giai đoạn 1): Datastore · Snapshot VM · Alarm vCenter · Sức khoẻ host.
   Data: infra/* (state stored at each vCenter sync — no call to vCenter from here).
   Cài đặt → Cảnh báo: settings/alerts (admin).
   ========================================================= */
const infraState = { tm: null, tmList: [], tmOpen: false, sub: 'datastores', q: '', onlyIssues: false, vmwareOnly: false, data: {}, summary: null, error: null, errorSub: '', at: {}, filters: {}, filterSub: '', loading: false, sel: { datastores: '', alarms: '', snapshots: '', hosts: '', guest: '' }, picked: new Set() };
const INFRA_SEL_PARAM = { datastores: 'ds', alarms: 'alarm', snapshots: 'snap', hosts: 'hsel', guest: 'gd' };
const INFRA_LEVEL = { crit: 'VƯỢT NGƯỠNG', bad: 'CẢNH BÁO', warn: 'THEO DÕI', ok: 'AN TOÀN' };
const INFRA_ENTITY = { host: 'Host', vm: 'VM', datastore: 'Datastore', cluster: 'Cluster', other: 'Khác' };
let infraChart = null;

/* "vc|key": the key may itself hold "|", the vCenter key does not. */
function infraSplit(v) { const i = String(v).indexOf('|'); return i < 0 ? ['', v] : [v.slice(0, i), v.slice(i + 1)]; }

function infraVc() {
  return (typeof currentVcenterFilter === 'undefined' || !currentVcenterFilter || currentVcenterFilter === 'import') ? 'all' : currentVcenterFilter;
}

async function infraLoad(force) {
  const sub = infraState.sub;
  if (infraState.vc !== infraVc()) { infraState.data = {}; infraState.vc = infraVc(); }      // another vCenter scope: nothing cached still applies
  if (infraState.data[sub] && !force) return;
  if (force) infraSparkCache.clear();
  infraState.loading = true;
  const opts = { query: { vcenter: infraVc() } };
  try {
    const [summary, rows, ds] = await Promise.all([
      api.infra.summary(opts),
      sub === 'storage' ? api.infra.storage() : api.infra[{ datastores: 'datastores', snapshots: 'snapshots', alarms: 'alarms', hosts: 'health', guest: 'guestDisks' }[sub]](opts),
      sub === 'alarms' ? api.infra.datastores(opts) : null]);      // alarms on a datastore show ICO's own capacity level beside vCenter's colour
    if (ds) infraState.data.datastores = ds;
    infraState.summary = summary;
    infraState.data[sub] = rows;
    infraState.at[sub] = new Date();
    infraState.error = null;
  } catch (err) { infraState.error = err.message; infraState.errorSub = sub; }
  infraState.loading = false;
}

async function renderInfraView() {
  const mount = $('#infraMount');
  if (!mount) return;
  infraBind();
  infraTabFilters();
  const target = infraTakeQuery();
  if (!target && (infraState.q || infraState.onlyIssues)) infraSyncUrl();      // a plain link back to this tab: the address says what is filtered
  if (!infraState.data[infraState.sub]) mount.innerHTML = uiLoading();
  const sub = infraState.sub, deepKey = target && target[INFRA_SEL_PARAM[sub]];
  if (deepKey) infraState.sel[sub] = deepKey;
  await infraLoad();
  if (deepKey && sub === 'datastores') {      // alarm links name the datastore ("vc|name"): find its row on that vCenter
    const [vc, k] = infraSplit(deepKey), rows = infraState.data.datastores || [];
    const hit = !rows.some(d => d.vcenterKey === vc && d.key === k) && rows.find(d => d.vcenterKey === vc && d.name === k);
    if (hit) infraState.sel.datastores = `${vc}|${hit.key}`;
  }
  infraRender(!!deepKey);      // the linked row opens in the same pass
  if (target) infraOpenTarget(target);
}

/* Search and "Chỉ mục cần xử lý" belong to one tab; coming back to it restores them (and puts them in the URL again). */
function infraTabFilters() {
  const s = infraState;
  if (s.filterSub === s.sub) return;
  if (s.filterSub) s.filters[s.filterSub] = [s.q, s.onlyIssues];
  [s.q, s.onlyIssues] = s.filters[s.sub] || ['', false];
  s.filterSub = s.sub;
}

/* Deep links from the inbox / alerts (once per hash): ?alarm=vc|key · ?ds=vc|key · ?vm= · ?host= · ?array= · ?q= (search) · ?issues=1 (chỉ mục cần xử lý). Filters are written back with infraSyncUrl. */
function infraTakeQuery() {
  const raw = location.hash.split('?')[1] || '';
  if (!raw || infraState.lastQuery === uiPageHash()) return null;
  infraState.lastQuery = uiPageHash();
  const q = new URLSearchParams(raw);
  const t = { alarm: q.get('alarm'), ds: q.get('ds'), snap: q.get('snap'), hsel: q.get('hsel'), gd: q.get('gd'), vm: q.get('vm'), host: q.get('host'), array: q.get('array') };
  if (q.get('q')) infraState.q = q.get('q');
  if (t.vm) infraState.q = t.vm;
  if (t.host) infraState.q = t.host;
  if ((t.alarm || t.ds || t.array) && !q.get('q')) infraState.q = '';      // a reload keeps its own search
  infraState.onlyIssues = q.get('issues') === '1';
  return t;
}

function infraSyncUrl() {
  uiSetHashParams({ q: infraState.q.trim(), issues: infraState.onlyIssues ? '1' : '', vm: '', host: '', array: '' });
  uiSelHash(Object.fromEntries(Object.entries(INFRA_SEL_PARAM).map(([sub, p]) => [p, infraState.sub === sub ? infraState.sel[sub] : ''])));
  infraState.lastQuery = uiPageHash();      // our own write is not a new deep link
}

function infraOpenTarget(t) {
  if (t.array) {
    const card = [...document.querySelectorAll('[data-infra-array]')].find(el => el.dataset.infraArray === t.array);
    if (!card) return;
    card.classList.add('is-target');
    const det = card.querySelector('details'); if (det) det.open = true;
    card.scrollIntoView({ block: 'start' });
  }
}

const infraAlarmName = (a) => uiAlarmName(a.alarm);

/* Alarm pane: the alarm, every active alarm on the same object, its host sensors, jumps to the object. */
async function infraAlarmPane(a) {
  const all = infraState.data.alarms || [];
  const same = all.filter(x => x !== a && x.vcenterKey === a.vcenterKey && x.entityType === a.entityType && x.entity === a.entity);
  let sensors = [];
  if (a.entityType === 'host') {
    try {
      if (!infraState.data.hosts) infraState.data.hosts = await api.infra.health({ query: { vcenter: infraVc() } });
      const h = infraState.data.hosts.find(x => x.vcenterKey === a.vcenterKey && x.host === a.entity);
      sensors = h ? h.issues || [] : [];
    } catch (err) { sensors = []; }
  }
  const card = (a.entityType === 'host' || a.entityType === 'vm') ? uiEntityLink(a.entityType, a.entity, a.vcenterKey) : esc(a.entity);
  const jumps = [
    typeof a.vsphereUrl === 'string' && /^https:\/\//.test(a.vsphereUrl)
      ? `<a class="btn btn-secondary btn-sm" href="${esc(a.vsphereUrl)}" target="_blank" rel="noopener noreferrer"><i data-lucide="external-link"></i>Mở trên vSphere Client<span class="sr-only"> (mở tab mới)</span></a>` : '',
    a.entityType === 'datastore' ? `<a class="btn btn-secondary btn-sm" href="#/health?ds=${esc(encodeURIComponent(`${a.vcenterKey}|${a.entity}`))}">Mở datastore ${esc(a.entity)}</a>` : '',
    a.entityType === 'host' ? `<a class="btn btn-secondary btn-sm" href="#/health/hosts?host=${esc(encodeURIComponent(a.entity))}">Mở cảm biến host</a>` : '',
    a.entityType === 'host' || a.entityType === 'vm' ? `<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref(a.entityType, a.entity, a.vcenterKey))}">Mở thẻ ${a.entityType === 'host' ? 'host' : 'VM'}</a>` : ''].join('');
  return `${uiSheetBar('data-infra-back')}${uiDetailHead(`${esc(infraAlarmName(a))}${infraAlarmName(a) === a.alarm ? '' : ` <span class="muted-sub">(alarm ${esc(a.alarm)})</span>`}`, `${esc(a.cluster || '—')} · ${esc(uiVcName(a.vcenterKey))}`,
      `${infraVcTag(a)} ${infraAlarmIco(a)}`)}${uiDetailActions(jumps)}
    <dl class="sp-dl">
      <div class="sp-dl-item"><dt>Kích hoạt lúc</dt><dd>${uiDateTime(a.at)}</dd></div>
      <div class="sp-dl-item"><dt>Đối tượng</dt><dd>${uiTag(INFRA_ENTITY[a.entityType] || a.entityType)} ${card}${a.entityType === 'vm' ? ` ${uiVmIp(a.ip)}` : ''}</dd></div>
      <div class="sp-dl-item"><dt>Xác nhận</dt><dd>${a.acknowledged ? 'Đã xác nhận trên vCenter' : 'Chưa xác nhận'}</dd></div>
      <div class="sp-dl-item"><dt>Mã alarm</dt><dd class="mono">${esc(a.key)}</dd></div>
    </dl>
    <div class="sp-h" role="heading" aria-level="4">Alarm khác trên cùng đối tượng (${fmtInt(same.length)})</div>
    ${same.length ? `<ul class="infra-reasons">${same.map(x => `<li>${infraVcTag(x)} <a href="#/health/alarms?alarm=${esc(encodeURIComponent(x.vcenterKey + '|' + x.key))}">${esc(infraAlarmName(x))}</a> <span class="muted-sub">${uiDateTime(x.at, 'short')}</span></li>`).join('')}</ul>`
      : uiNote('Không có alarm nào khác đang kích hoạt trên đối tượng này.')}
    ${a.entityType === 'host' ? `<div class="sp-h" role="heading" aria-level="4">Cảm biến phần cứng bất thường (${fmtInt(sensors.length)})</div>
      ${sensors.length ? `<ul class="infra-reasons">${sensors.map(i => `<li>${infraSensorHtml(i)}</li>`).join('')}</ul>`
        : uiNote('Không có cảm biến nào báo vàng / đỏ.')}` : ''}
    <p class="muted-sub">ICO chỉ đọc vCenter: xác nhận / xoá alarm làm trên vSphere Client${a.vsphereUrl ? ' (nút “Mở trên vSphere Client” mở đúng đối tượng, cần đăng nhập vCenter)' : ''}.</p>`;
}

/* vCenter's alarm colour is named as such; ICO's own level stands beside it (a datastore: the capacity level of the Datastore tab). */
const infraVcTag = (a) => uiTag(`vCenter: ${a.status === 'red' ? 'đỏ' : a.status === 'yellow' ? 'vàng' : a.status}`);
const infraAlarmDs = (a) => (a.entityType === 'datastore' && /usage on disk/i.test(a.alarm) && (infraState.data.datastores || []).find(x => x.vcenterKey === a.vcenterKey && x.name === a.entity)) || null;
/* The row, filter and verdict keep the alarm's own level (as Inbox and incidents do); ICO's capacity level is said beside it. */
const infraAlarmIco = (a, d = infraAlarmDs(a)) => `<span class="muted-sub">${d ? 'ICO (dung lượng)' : 'ICO'}: ${infraPill(d || a)}</span>`;
/* "Cần xử lý" = every row above AN TOÀN, the same set as the "Chỉ mục cần xử lý" filter; the levels inside it are spelled out. */
const infraNeed = (rows) => rows.filter(r => r.level !== 'ok');
const infraBreak = (rows) => ['crit', 'bad', 'warn'].map(l => [rows.filter(r => r.level === l).length, INFRA_LEVEL[l].toLowerCase()])
  .filter(([n]) => n).map(([n, w]) => `${fmtInt(n)} ${w}`).join(', ');

/* The verdict of the open tab only (critique 26/11/2026): the cross-domain rollup lives on Trang chủ (domain strip + sidebar
   badge), so each tab says its own level and at most three numbers, and its numbers are not repeated by a KPI strip. */
const INFRA_CTL = { ready: 'Sẵn sàng', up: 'Hoạt động', down: 'Ngừng', failed: 'Lỗi', degraded: 'Suy giảm' };   // unknown states keep the array's own word
const INFRA_SOURCE = { datastores: 'datastore', snapshots: 'snapshot', alarms: 'alarm', hosts: 'health', storage: 'storage', guest: 'guestdisk' };

function infraVerdict(sub) {
  const s = infraState.summary;
  if (!s) return '';
  const lv = (crit, bad) => (crit ? 'crit' : bad ? 'bad' : 'ok');
  const rows = infraState.data[sub] || [];
  const worst = (n) => infraWorst(rows, n)[0];
  if (sub === 'datastores') {
    const d = s.datastores, need = infraNeed(rows);
    const soon = d.soonestFullDays !== null && `đầy sớm nhất sau ${fmtInt(d.soonestFullDays)} ngày`;
    const w = worst(x => x.usedPct ?? 0);
    return uiVerdict(uiWorst('ok', ...rows.map(r => r.level)), [`${fmtInt(d.total)} datastore`, need.length && infraBreak(need), soon].filter(Boolean).join(' · '),
      need.length ? `${fmtInt(need.length)} datastore cần xử lý${w ? `, nặng nhất ${w.name} (${uiVcName(w.vcenterKey)}) ${infraPct(w.usedPct)} đã dùng` : ''}.` : 'Mọi datastore trong ngưỡng.', [], 'Kết luận datastore');
  }
  if (sub === 'snapshots') {
    const d = s.snapshots, need = infraNeed(rows);
    const w = worst(x => x.ageDays ?? 0);
    return uiVerdict(uiWorst('ok', ...rows.map(r => r.level)), [`${fmtInt(d.vms)} VM có snapshot`, need.length && infraBreak(need), need.length && `${fmtNum(d.sizeGB, 0)} GB dữ liệu snapshot`].filter(Boolean).join(' · '),
      need.length ? `${fmtInt(need.length)} VM cần xử lý snapshot${w ? `, nặng nhất ${w.vm} (${w.ip || 'không có IP'})${w.ageDays === null ? '' : ` ${fmtNum(w.ageDays, 0)} ngày`}` : ''}.` : 'Không có snapshot tồn lâu.',
      [], 'Kết luận snapshot VM');
  }
  if (sub === 'alarms') {
    const d = s.alarms, yellow = d.total - d.red;
    const parts = [d.red && `${fmtInt(d.red)} alarm đỏ`, yellow && `${fmtInt(yellow)} alarm vàng`].filter(Boolean).join(', ');
    return uiVerdict(uiWorst('ok', ...rows.map(r => r.level)), 'Alarm vCenter đang kích hoạt',
      d.total ? `${parts}; ${fmtInt(d.unacknowledged)} chưa xác nhận${(w => (w ? `. Nặng nhất: ${infraAlarmName(w).replace(/^./, c => c.toLowerCase())} trên ${w.entity}${w.entityType === 'vm' ? ` (${w.ip || 'không có IP'})` : ''} · ${uiVcName(w.vcenterKey)}` : ''))(worst(x => Date.parse(x.at) || 0))}.` : 'Không có alarm nào đang kích hoạt.', [], 'Kết luận alarm vCenter');
  }
  if (sub === 'guest') {
    if (!rows.length) return '';
    const need = rows.filter(r => r.inbox), vms = (list) => new Set(list.map(r => `${r.vcenterKey}|${r.vm}`)).size;
    const w = rows[0];
    return uiVerdict(uiWorst('ok', ...rows.map(r => r.level)), `${fmtInt(rows.length)} ổ đĩa trên ${fmtInt(vms(rows))} VM từ THEO DÕI trở lên`,
      `${need.length ? `${fmtInt(vms(need))} VM sắp đầy ổ đĩa` : 'Có ổ đĩa cần theo dõi'}, nặng nhất ${w.vm} (${w.ip || 'không có IP'}), ổ “${w.fs}” dùng ${infraPct(w.usedPct)}. Báo chủ VM dọn hoặc mở rộng.`, [], 'Kết luận ổ đĩa trong HĐH');
  }
  if (sub === 'hosts') {
    const d = s.health;
    const w = worst(x => x.issues.length);
    return uiVerdict(rows.length ? uiWorst('ok', ...rows.map(r => r.level)) : lv(0, d.issues), `${fmtInt(d.hosts)} host`,
      d.issues ? `${fmtInt(d.issues)} host có cảm biến phần cứng hoặc kết nối bất thường${w ? `, nặng nhất ${w.host} (${w.issues[0] ? infraFault(w.issues[0]).toLowerCase() : UI_HOST_STATE[w.connection] || w.connection})` : ''}.` : 'Mọi host có cảm biến và kết nối bình thường.', [], 'Kết luận cảm biến host');
  }
  const d = s.storage || {};
  if (!d.arrays) return '';                                             // the empty state says what to do
  const hot = (((infraState.data.storage || {}).arrays) || []).filter(a => a.level !== 'ok').sort((a, b) => uiLevelCmp(a.level, b.level));
  const why = (a) => `${a.name} · ${a.reasons[0] || infraLevelText(a).toLowerCase()}`;      // the array and what is wrong with it
  return uiVerdict(lv(d.crit, d.issues), `${fmtInt(d.arrays)} mảng · ${fmtInt(d.alerts)} alert đang mở`,
    hot.length ? `${why(hot[0])}${hot.length > 1 ? `; thêm ${fmtInt(hot.length - 1)} mảng có cảnh báo` : ''}.` : 'Mọi mảng bình thường.',
    hot.slice(1).map(why), 'Kết luận mảng lưu trữ');
}

function infraFilter(rows, text) {
  const q = infraState.q.trim().toLowerCase();
  return rows.filter(r => (!infraState.onlyIssues || r.level !== 'ok') && (!q || text(r).toLowerCase().includes(q)));
}
/* Worst level first, then the main figure: a wide screen opens the first row, so it is the one that needs a decision. */
const infraWorst = (list, n) => list.slice().sort((a, b) => uiLevelCmp(a.level, b.level) || n(b) - n(a));

const INFRA_FAULT = { power: 'Hỏng nguồn', fan: 'Lỗi quạt', temperature: 'Lỗi nhiệt độ', voltage: 'Lỗi điện áp', memory: 'Lỗi bộ nhớ', cpu: 'Lỗi CPU', processor: 'Lỗi CPU', storage: 'Lỗi ổ đĩa / controller' };
const infraFault = (i) => INFRA_FAULT[String(i.kind || '').toLowerCase()] || 'Lỗi cảm biến';
const infraHostFact = (h) => (h.connection !== 'connected' ? UI_HOST_STATE[h.connection] || h.connection
  : h.issues.length ? infraFault(h.issues.find(i => i.state === 'red') || h.issues[0]) : h.level === 'ok' ? 'Bình thường' : `Trạng thái tổng thể trên vCenter: ${h.overallStatus === 'red' ? 'đỏ' : 'vàng'}`);
const infraSensorHtml = (i) => `${esc(infraFault(i))} ${uiPill(i.state === 'red' ? 'crit' : 'bad', i.state === 'red' ? 'VƯỢT NGƯỠNG' : 'CẢNH BÁO')} <span class="muted-sub">${esc(i.name)}${i.reading !== null && i.reading !== undefined ? ' · ' + esc(String(i.reading)) : ''}</span>`;
/* Server reason text, "93,8%" shown like every other figure here ("93,8 %"). */
const infraWhy = (list) => esc(list.join(' · ').replace(/(\d)%/g, '$1\u00a0%'));
const infraPill = (r) => uiPill(r.level, r.levelText || INFRA_LEVEL[r.level]);

/* The list of a list → detail tab: one row per object, the full figures in the pane (and in the Excel / PDF). */
function infraSplitHtml(label, noun, rows, items) {
  return `<section class="hm-split hm-sheet cp-split" data-sel-param="ds,alarm,snap,hsel" aria-label="${esc(label)}"><div class="hm-list"><ul class="hm-rows" id="infraList" role="listbox" tabindex="0" aria-label="${esc(label)}">${items}</ul>
    <p class="hm-hint"><span>${fmtInt(rows)} ${esc(noun)}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
    <div class="hm-detail" id="infraDetail" aria-live="polite">${uiEmpty(`Chọn một ${noun} ở danh sách bên trái.`)}</div></section>`;
}

/* A row leads with the fact; its level is the mark, read out for screen readers. */
const infraFact = (r, fact) => `${fact}<span class="sr-only"> ${esc(infraLevelText(r))}</span>`;
const infraRow = (i, key, level, title, right, meta) => `<li class="hm-row" role="option" id="infra-r-${i}" data-infra="${esc(key)}" aria-selected="${infraState.sel[infraState.sub] === key}">
  <span class="hm-lv lv-${esc(level)}" aria-hidden="true"></span><span class="hm-t">${title}</span><span class="hm-r"><b>${right}</b></span><span class="hm-m">${meta}</span></li>`;

/* Capacity map: area = capacity, fill = level (glyph + word in the label / tooltip / table). Same filtered list as the rows. */
const INFRA_TM_GLYPH = { ok: '✓', warn: '!', bad: '▲', crit: '✖' };
const infraPct = (v) => (v === null || v === undefined ? '—' : fmtPct(v));
const infraSize = (gb) => (gb >= 1024 ? `${fmtNum(gb / 1024, 1)} TB` : `${fmtNum(gb, 0)} GB`);

function infraTmHtml(list) {
  if (!list.length) return '';
  const narrow = matchMedia('(max-width: 480px)').matches;
  const rows = list.slice().sort((a, b) => b.capacityGB - a.capacityGB).map(d => `<tr><td>${esc(d.name)}</td><td>${esc(uiVcName(d.vcenterKey))}</td><td class="num">${infraSize(d.capacityGB)}</td>
    <td class="num">${infraPct(d.usedPct)}</td><td>${uiLevelPill(d.level)}</td></tr>`).join('');
  return `<details class="ds-tm"${infraState.tmOpen ? ' open' : ''}><summary>Bản đồ dung lượng</summary>
    <p class="panel-sub">Datastore nào chiếm nhiều dung lượng và đang đầy?</p>
    ${narrow ? '' : '<div class="chart-box" data-ds-tm role="group" aria-label="Bản đồ dung lượng datastore"></div>'}
    <details class="chart-table"${narrow ? ' open' : ''}><summary>Xem bảng</summary><div class="table-scroll"><table class="data-table"><caption class="sr-only">Dung lượng datastore</caption>
      <thead><tr><th>Datastore</th><th>vCenter</th><th class="num">Dung lượng</th><th class="num">% dùng</th><th>Mức</th></tr></thead><tbody>${rows}</tbody></table></div></details></details>`;
}

function infraTmNode(d) {
  const used = d.usedGB ?? (d.capacityGB - (d.freeGB || 0)), pct = infraPct(d.usedPct);
  return { name: d.name, value: d.capacityGB, level: d.level, key: `${d.vcenterKey}|${d.key}`, pct,
    tip: `${d.name}\n${uiVcName(d.vcenterKey)}\n${infraSize(used)} / ${infraSize(d.capacityGB)} · ${pct}\nMức: ${uiLevelWord(d.level)}` };
}

const INFRA_TM_MAX = 60;      // cells per vCenter: the biggest by capacity, plus every bad / crit datastore
function infraTmData(list) {
  const group = (items) => {
    const keep = new Set(items.slice().sort((a, b) => b.capacityGB - a.capacityGB).slice(0, INFRA_TM_MAX));
    items.forEach(d => { if (d.level === 'bad' || d.level === 'crit') keep.add(d); });
    const big = items.filter(d => keep.has(d)).map(infraTmNode), small = items.filter(d => !keep.has(d));
    if (!small.length) return big;
    const worst = small.slice().sort((a, b) => uiLevelCmp(a.level, b.level))[0].level, cap = small.reduce((a, d) => a + d.capacityGB, 0);
    return [...big, { name: `Khác (${small.length} datastore)`, value: cap, level: worst, other: true, pct: '',
      tip: `Khác (${small.length} datastore nhỏ hơn)\n${infraSize(cap)}\nMức xấu nhất: ${uiLevelWord(worst)}` }];
  };
  const vcs = [...new Set(list.map(d => d.vcenterKey))];
  return vcs.length > 1 ? vcs.map(vc => ({ name: uiVcName(vc), children: group(list.filter(d => d.vcenterKey === vc)) })) : group(list);
}

function infraDrawTm(list) {
  const box = document.querySelector('details.ds-tm'), el = box && box.querySelector('[data-ds-tm]');
  if (!el) return;
  const draw = () => {
    if (infraState.tm || !box.open) return;
    const data = infraTmData(list.filter(d => d.capacityGB > 0));
    el.style.height = '320px';
    infraState.tm = uiEChart(el, (p) => {
      const color = (n) => (n.level in INFRA_TM_GLYPH ? p[n.level] : p.other);
      const paint = (n) => (n.children ? { ...n, children: n.children.map(paint) } : { ...n, itemStyle: { color: chartAlpha(color(n), 0.25), borderColor: p.divider, borderWidth: 1 } });
      return { tipText: (x) => (x.data && x.data.tip) || '',
        series: [{ type: 'treemap', roam: false, nodeClick: false, breadcrumb: { show: false }, width: '100%', height: '100%', cursor: 'pointer',
          label: { show: true, color: p.text, overflow: 'truncate', formatter: (x) => `${INFRA_TM_GLYPH[x.data.level] || '·'} ${x.name}${x.data.pct ? `\n${x.data.pct}` : ''}` },
          upperLabel: { show: true, height: 20, color: p.muted, formatter: '{b}' }, levels: [{ upperLabel: { show: false } }], itemStyle: { borderColor: p.divider, borderWidth: 1, gapWidth: 1 },
          data: data.map(paint) }] };
    }, (e) => { if (e.data && e.data.key && !e.data.other) infraSelect(infraState.sub, e.data.key, true); });
  };
  box.addEventListener('toggle', () => { infraState.tmOpen = box.open; draw(); });
  draw();
}

/* Column sort of the volume table (none chosen = the server order). */
const INFRA_SORT = {
  storage: { name: v => v.name, array: v => v.array, size: v => v.sizeGB ?? -1, used: v => v.usedPct ?? -1, latency: v => Math.max(v.latencyReadMs ?? -1, v.latencyWriteMs ?? -1), datastore: v => (v.datastores[0] || {}).datastore || '', vms: v => (v.datastores.length ? v.vmCount : -1) },
};
const infraSort = (list, sub) => applySort(list, `infra-${sub}`, (r, key) => INFRA_SORT[sub][key](r));
const infraTh = (key, label, cls = '') => `<th data-key="${key}"${cls ? ` class="${cls}"` : ''}>${label}</th>`;

/* The filtered, ordered rows of each tab: the screen and the Excel read the same list. */
const INFRA_LISTS = {
  datastores: (rows) => infraWorst(infraFilter(rows, r => `${r.name} ${r.clusters.join(' ')} ${r.vcenterKey}`), d => d.usedPct ?? 0),
  snapshots: (rows) => infraWorst(infraFilter(rows, r => `${r.vm} ${r.ip || ''} ${r.cluster || ''} ${r.host || ''} ${r.system || ''} ${r.owner || ''} ${r.items.map(i => i.name).join(' ')}`), s => s.ageDays ?? -1),
  alarms: (rows) => infraWorst(infraFilter(rows, r => `${r.alarm} ${infraAlarmName(r)} ${r.entity} ${r.cluster || ''}`), a => Date.parse(a.at) || 0),
  hosts: (rows) => infraWorst(infraFilter(rows, r => `${r.host} ${r.cluster || ''} ${r.reasons.join(' ')}`), h => h.issues.length),
  guest: (rows) => infraWorst(infraFilter(rows, r => `${r.vm} ${r.ip || ''} ${r.fs} ${r.cluster || ''} ${r.host || ''} ${r.system || ''} ${r.owner || ''}`), d => d.usedPct),
  storage: (data) => infraSort(infraFilter(((data && data.volumes) || []).slice().sort((a, b) => (b.usedPct ?? -1) - (a.usedPct ?? -1)), v => `${v.name} ${v.array} ${v.container || ''} ${v.datastores.map(d => d.datastore).join(' ')}`)
    .filter(v => !infraState.vmwareOnly || v.datastores.length), 'storage'),
};
const infraLevelText = (r) => r.levelText || INFRA_LEVEL[r.level] || '';
const infraYesNo = (v) => (v ? 'Có' : 'Không');
const INFRA_XLSX = {
  datastores: { file: 'Datastore', title: 'Datastore', cols: [['name', 'Datastore'], ['vcenterKey', 'vCenter'], ['clusters', 'Cluster'], ['level', 'Trạng thái'], ['usedPct', 'Đã dùng (%)', 'pct'],
    ['freeGB', 'Trống (GB)', 'int'], ['capacityGB', 'Dung lượng (GB)', 'int'], ['daysToFull', 'Đầy sau (ngày)', 'int'], ['reasons', 'Lý do']],
    row: (d) => ({ ...d, clusters: d.clusters.join(', '), level: infraLevelText(d), reasons: (d.reasons || []).join('; ') }) },
  snapshots: { file: 'Snapshot_VM', title: 'Snapshot VM', cols: [['level', 'Trạng thái'], ['vm', 'VM'], ['ip', 'IP'], ['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['host', 'Host'], ['system', 'Hệ thống'], ['owner', 'Owner'],
    ['count', 'Số snapshot', 'int'], ['ageDays', 'Cũ nhất (ngày)', 'num1'], ['oldestAt', 'Snapshot cũ nhất lúc'], ['sizeGB', 'Dữ liệu (GB)', 'num1'], ['items', 'Snapshot'], ['backupLike', 'Của phần mềm backup'], ['reasons', 'Lý do']],
    row: (s) => ({ ...s, level: infraLevelText(s), oldestAt: uiDateText(s.oldestAt), items: s.items.map(i => i.name).join('; '), backupLike: infraYesNo(s.backupLike), reasons: (s.reasons || []).join('; ') }) },
  alarms: { file: 'Alarm_vCenter', title: 'Alarm vCenter', cols: [['level', 'Mức alarm (ICO)'], ['color', 'Màu trên vCenter'], ['alarm', 'Alarm'], ['entityType', 'Loại đối tượng'], ['entity', 'Đối tượng'], ['ip', 'IP'], ['cluster', 'Cluster'],
    ['vcenterKey', 'vCenter'], ['at', 'Kích hoạt lúc'], ['acknowledged', 'Đã xác nhận']],
    row: (a) => ({ ...a, level: infraLevelText(a), color: a.status === 'red' ? 'Đỏ' : a.status === 'yellow' ? 'Vàng' : a.status, entityType: INFRA_ENTITY[a.entityType] || a.entityType, ip: a.entityType === 'vm' ? a.ip : '', at: uiDateTime(a.at, 'full'), acknowledged: infraYesNo(a.acknowledged) }) },
  hosts: { file: 'Suc_khoe_host', title: 'Sức khoẻ host', cols: [['level', 'Trạng thái'], ['host', 'Host'], ['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['connection', 'Kết nối'], ['maintenance', 'Bảo trì'], ['issues', 'Cảm biến bất thường']],
    row: (h) => ({ ...h, level: infraLevelText(h), connection: UI_HOST_STATE[h.connection] || h.connection, maintenance: infraYesNo(h.maintenance),
      issues: h.issues.map(i => `${i.state === 'red' ? 'Đỏ' : 'Vàng'} ${i.name}`).join('; ') }) },
  storage: { file: 'Volume_LUN', title: 'Volume và LUN', cols: [['name', 'Volume / LUN'], ['kind', 'Loại'], ['array', 'Mảng'], ['container', 'Container'], ['nfsPath', 'Đường dẫn NFS'], ['sizeGB', 'Dung lượng (GB)', 'int'],
    ['usedPct', 'Đã dùng (%)', 'num1'], ['latencyReadMs', 'Độ trễ đọc (ms)', 'num1'], ['latencyWriteMs', 'Độ trễ ghi (ms)', 'num1'], ['iops', 'IOPS', 'int'], ['datastores', 'Datastore VMware'], ['vmCount', 'VM', 'int']],
    row: (v) => ({ ...v, kind: v.kind === 'lun' ? 'LUN' : 'Volume', datastores: v.datastores.map(d => `${d.datastore} (${d.vcenterKey})`).join('; '), vmCount: v.datastores.length ? v.vmCount : null }) },
};

async function infraExport(btn) {
  const sub = infraState.sub, x = INFRA_XLSX[sub], data = infraState.data[sub];
  if (!data || infraState.error) return;
  await uiExportList({ btn, filename: `ICO_${x.file}`, title: x.title, cols: x.cols, rows: INFRA_LISTS[sub](data).map(x.row).map(r => (r.vcenterKey ? { ...r, vcenterKey: uiVcName(r.vcenterKey) } : r)),
    notes: [['Tìm', infraState.q.trim()], ['Chỉ mục cần xử lý', infraState.onlyIssues && 'Có'], ['Có datastore VMware', sub === 'storage' && infraState.vmwareOnly && 'Có'], ['vCenter', infraVc() === 'all' ? '' : infraVc()]] });
}

function infraDatastores(rows) {
  const list = INFRA_LISTS.datastores(rows);
  infraState.tmList = list;      // the treemap draws the same filtered rows after mount
  if (!rows.length) return uiEmpty('Chưa có dữ liệu datastore — dữ liệu có sau lần đồng bộ vCenter kế tiếp.');
  return (list.length ? infraSplitHtml('Datastore', 'datastore', list.length, list.map((d, i) => infraRow(i, `${d.vcenterKey}|${d.key}`, d.level, esc(rows.some(x => x !== d && x.name === d.name) ? `${d.name} · ${uiVcName(d.vcenterKey)}` : d.name), infraFact(d, `${infraPct(d.usedPct)} đã dùng`),
    `${fmtNum(d.freeGB, 0)} GB trống${d.daysToFull === null || d.daysToFull === undefined ? '' : ` · đầy sau ${fmtInt(d.daysToFull)} ngày`}
      <span class="muted-sub">${[esc(uiVcName(d.vcenterKey)), ...d.reasons.filter(r => !/^Đã dùng/.test(r)).map(r => infraWhy([r.replace(/\s*\([^)]*\)$/, '')]))].join(' · ')}</span>`)).join('')) : uiNoMatch(rows.length, 'data-infra-clear', 'datastore')) + infraTmHtml(list);
}

/* What each tab judges by: behind the ⓘ of its title, so the list starts sooner. */
const INFRA_RULE = {
  datastores: 'Ngưỡng: ≥ 80\u00a0% THEO DÕI · ≥ 90\u00a0% CẢNH BÁO · ≥ 95\u00a0% VƯỢT NGƯỠNG; dự báo đầy ≤ 30 ngày CẢNH BÁO, ≤ 7 ngày VƯỢT NGƯỠNG (xu hướng 30 ngày, cần ≥ 3 ngày lịch sử).',
  snapshots: 'Ngưỡng: tồn ≥ 24 giờ THEO DÕI · ≥ 3 ngày CẢNH BÁO · ≥ 7 ngày hoặc ≥ 200 GB VƯỢT NGƯỠNG · chuỗi ≥ 3 snapshot CẢNH BÁO. Mức THEO DÕI không vào Inbox.',
  alarms: 'Mức ICO: đỏ = VƯỢT NGƯỠNG, vàng = CẢNH BÁO; alarm dung lượng datastore kèm mức theo ngưỡng dung lượng của ICO. Alarm đã xác nhận trên vCenter không vào Inbox.',
  hosts: 'Đọc từ cảm biến phần cứng qua vCenter (nguồn, quạt, nhiệt độ, bộ nhớ, bộ điều khiển đĩa). Host đang bảo trì không vào Inbox.',
  storage: 'Mảng lưu trữ không lọc theo vCenter.',
  guest: 'Số đo từ Zabbix: ≥ 85\u00a0% THEO DÕI · ≥ 90\u00a0% CẢNH BÁO · ≥ 95\u00a0% VƯỢT NGƯỠNG; còn trống ≥ 50 GB và chưa đầy trong 30 ngày là AN TOÀN. Inbox gồm VM có ổ từ CẢNH BÁO hoặc đầy trong 30 ngày, và ghi tối đa CẢNH BÁO.',
};
const infraOwner = (s) => (s.system ? `${s.owner || 'chưa khai owner'} · ${s.system}` : 'Chưa có owner');

function infraSnapshots(rows) {
  const list = INFRA_LISTS.snapshots(rows);
  if (!rows.length) return uiEmpty('Không VM nào đang có snapshot.');
  return (list.length ? infraSplitHtml('Snapshot VM', 'VM', list.length, list.map((s, i) => infraRow(i, `${s.vcenterKey}|${s.vm}`, s.level, `${uiCanManageOwners() && s.ciId && !s.system ? `<input type="checkbox" data-infra-pick="${esc(s.ciId)}" aria-label="Chọn ${esc(s.vm)}"${infraState.picked.has(s.ciId) ? ' checked' : ''}> ` : ''}${esc(s.vm)} ${uiVmIp(s.ip)}`, s.ageDays === null ? esc(infraLevelText(s)) : infraFact(s, `${fmtNum(s.ageDays, 0)} ngày`),
    `${fmtInt(s.count)} snapshot${s.sizeGB === null ? '' : ` · ${fmtNum(s.sizeGB, 1)} GB`}<span class="muted-sub">Owner: ${esc(infraOwner(s))}</span><span class="muted-sub">${esc(s.cluster || '—')} · ${esc(uiVcName(s.vcenterKey))}</span>`)).join('')) : uiNoMatch(rows.length, 'data-infra-clear', 'VM'));
}

function infraSnapPane(s) {
  return `${uiSheetBar('data-infra-back')}${uiDetailHead(`Snapshot của ${esc(s.vm)}`, `${esc(s.cluster || '—')} · ${esc(s.host || '—')} · ${esc(uiVcName(s.vcenterKey))} · ${uiVmIp(s.ip)}`,
      `${infraPill(s)}${s.reasons.length ? ` <span class="muted-sub">${esc(s.reasons.join(' · '))}</span>` : ''}${s.backupLike ? ` ${uiTag('Snapshot của phần mềm backup')}` : ''}`)}
    ${uiDetailActions(`<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref('vm', s.vm, s.vcenterKey))}">${s.system ? 'Mở thẻ VM' : 'Mở thẻ VM để gán owner'}</a>`)}
    ${uiDl([['Owner', esc(infraOwner(s))], ['Số snapshot', fmtInt(s.count)], ['Cũ nhất', s.ageDays === null ? '—' : `${fmtNum(s.ageDays, 1)} ngày`], ['Dữ liệu', s.sizeGB === null ? '—' : `${fmtNum(s.sizeGB, 1)} GB`]])}
    <div class="sp-h" role="heading" aria-level="4">Nên làm gì</div><p>Xác nhận với chủ VM rồi xoá / hợp nhất trên vCenter (ICO chỉ đọc).${s.backupLike ? ' Snapshot của phần mềm backup thường tự xoá sau job.' : ''}</p>
    <ul class="infra-reasons">${s.items.map(i => `<li>${esc(i.name)}${i.createdAt ? ` <span class="muted-sub">${uiDateTime(i.createdAt, 'short')}</span>` : ''}</li>`).join('')}</ul>`;
}

function infraAlarms(rows) {
  const list = INFRA_LISTS.alarms(rows);
  if (!rows.length) return uiEmpty('Không có alarm đỏ / vàng nào đang kích hoạt.');
  return (list.length ? infraSplitHtml('Alarm vCenter', 'alarm', list.length, list.map((a, i) => infraRow(i, `${a.vcenterKey}|${a.key}`, a.level, `${esc(infraAlarmName(a))} · ${esc(a.entity)}${a.entityType === 'vm' ? ` ${uiVmIp(a.ip)}` : ''}`, infraVcTag(a),
    `${esc(INFRA_ENTITY[a.entityType] || a.entityType)} · ${uiDateTime(a.at, 'short')}${a.acknowledged ? ' · đã xác nhận' : ''}
      ${((d) => (d ? infraAlarmIco(a, d) : ''))(infraAlarmDs(a))}<span class="muted-sub">${esc(a.cluster || '—')} · ${esc(uiVcName(a.vcenterKey))}</span>`)).join('')) : uiNoMatch(rows.length, 'data-infra-clear', 'alarm'));
}

function infraGuest(rows) {
  const list = INFRA_LISTS.guest(rows);
  if (!rows.length) return uiEmpty('Không ổ đĩa nào trong HĐH từ mức THEO DÕI. Số đo chỉ có cho VM được Zabbix giám sát.',
    uiIsAdmin() ? '<button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-sources">Mở Nguồn dữ liệu</button>' : '');
  return list.length ? infraSplitHtml('Ổ đĩa trong HĐH', 'ổ đĩa', list.length, list.map((d, i) => infraRow(i, `${d.vcenterKey}|${d.key}`, d.level, `${esc(d.vm)} ${uiVmIp(d.ip)}`, infraFact(d, `${infraPct(d.usedPct)} đã dùng`),
    `Ổ <span class="mono">${esc(d.fs)}</span>${d.daysToFull === null ? '' : ` · đầy sau ~${fmtInt(Math.max(1, Math.round(d.daysToFull)))} ngày`}<span class="muted-sub">${esc(d.cluster || '—')} · ${esc(uiVcName(d.vcenterKey))}</span>`)).join('')) : uiNoMatch(rows.length, 'data-infra-clear', 'ổ đĩa');
}

function infraGuestPane(d) {
  return `${uiSheetBar('data-infra-back')}${uiDetailHead(`Ổ ${esc(d.fs)} của ${esc(d.vm)}`, `${esc(d.cluster || '—')} · ${esc(d.host || '—')} · ${esc(uiVcName(d.vcenterKey))} · ${uiVmIp(d.ip)}`, infraPill(d))}
    ${uiDetailActions(`<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref('vm', d.vm, d.vcenterKey))}">Mở thẻ VM</a>`)}
    <div class="sp-h" role="heading" aria-level="4">Nên làm gì</div><p>Báo chủ VM dọn dữ liệu trong ổ hoặc mở rộng phân vùng.</p>
    ${uiDl([['Đã dùng', infraPct(d.usedPct)], ['Dung lượng', d.totalGB === null ? '—' : infraSize(d.totalGB)], ['Dự báo đầy', d.daysToFull === null ? '' : `sau ~${fmtInt(Math.max(1, Math.round(d.daysToFull)))} ngày`],
      ['Owner', esc(infraOwner(d))], ['Đo lúc', uiDateTime(d.measuredAt, 'short')]])}
    ${d.confidence === 'high' ? '' : uiNote('Host Zabbix ghép theo IP: kiểm tra đúng máy trước khi làm.')}`;
}

function infraHosts(rows) {
  const list = INFRA_LISTS.hosts(rows);
  if (!rows.length) return uiEmpty('Chưa có dữ liệu sức khoẻ host — có sau lần đồng bộ vCenter kế tiếp.');
  return (list.length ? infraSplitHtml('Cảm biến host', 'host', list.length, list.map((h, i) => infraRow(i, `${h.vcenterKey}|${h.host}`, h.level, `${esc(h.host)}${h.maintenance ? ` ${uiTag('Bảo trì')}` : ''}`, infraFact(h, esc(infraHostFact(h))),
    `${h.issues.length > 1 || (h.issues.length && h.connection !== 'connected') ? esc(h.issues.slice(0, 3).map(infraFault).join(' · ')) : ''}<span class="muted-sub">${esc(h.cluster || '—')} · ${esc(uiVcName(h.vcenterKey))}</span>`)).join('')) : uiNoMatch(rows.length, 'data-infra-clear', 'host'));
}

function infraHostPane(h) {
  return `${uiSheetBar('data-infra-back')}${uiDetailHead(`Host ${esc(h.host)}`, `${esc(h.cluster || '—')} · ${esc(uiVcName(h.vcenterKey))}`, `${h.level === 'ok' ? '' : `<b>${esc(infraHostFact(h))}</b> `}${infraPill(h)}${h.maintenance ? ` ${uiTag('Bảo trì')}` : ''}`)}
    ${uiDetailActions(`<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref('host', h.host, h.vcenterKey))}">Mở thẻ host</a>
      <a class="btn btn-secondary btn-sm" href="#/incidents/prechange?t=${esc(encodeURIComponent(`host:${h.vcenterKey}:${h.host}`))}">Kiểm tra trước thay đổi</a>`)}
    ${uiDl([['Kết nối', esc(UI_HOST_STATE[h.connection] || h.connection)]])}
    ${h.issues.length ? `<ul class="infra-reasons">${h.issues.map(i => `<li>${infraSensorHtml(i)}</li>`).join('')}</ul>` : uiNote('Không có cảm biến nào báo vàng / đỏ.')}`;
}

/* ---------- Storage arrays (Pure FlashArray / NetApp ONTAP) ---------- */
const infraMs = (v) => (v === null || v === undefined) ? '—' : `${fmtNum(v, 2)} ms`;
function infraStorage(data) {
  const arrays = (data && data.arrays) || [];
  if (!arrays.length) return uiEmpty('Chưa có mảng lưu trữ — thêm Pure FlashArray / NetApp ONTAP ở Cài đặt → Nguồn dữ liệu.',
    uiIsAdmin() ? '<button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-sources">Mở Nguồn dữ liệu</button>' : '');
  const list = INFRA_LISTS.storage(data), q = infraState.q.trim().toLowerCase();
  const found = (a) => !q || `${a.name} ${a.model || ''}`.toLowerCase().includes(q) || list.some(v => v.array === a.name);
  const cards = arrays.filter(a => (!infraState.onlyIssues || a.level !== 'ok') && found(a)).map(a => `<article class="infra-array" data-infra-array="${esc(a.sourceKey)}">
      <header><div><b>${esc(a.name)}</b><span class="muted-sub">${esc(a.model || (a.vendor === 'pure' ? 'Pure FlashArray' : 'NetApp ONTAP'))} · ${esc(a.version || '—')}</span></div>${infraPill(a)}</header>
      ${a.reasons.length ? `<ul class="infra-reasons">${a.reasons.map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
      <div class="infra-use">${uiBullet(a.usedPct, a.name)}<b class="num">${a.usedPct === null ? '—' : fmtNum(a.usedPct, 1) + '\u00a0%'}</b><span data-infra-spark="${esc(a.sourceKey)}"><span class="muted-sub">—</span></span></div>
      ${uiPhoneFold(`<dl class="sp-dl">
        <div class="sp-dl-item"><dt>Vật lý đã dùng</dt><dd>${a.usedGB === null ? '—' : fmtNum(a.usedGB / 1024, 1)} / ${a.capacityGB === null ? '—' : fmtNum(a.capacityGB / 1024, 1)} TB</dd></div>
        <div class="sp-dl-item"><dt>Giảm dữ liệu</dt><dd>${a.dataReduction === null ? '—' : fmtNum(a.dataReduction, 1) + ' : 1'}</dd></div>
        <div class="sp-dl-item"><dt>Độ trễ đọc · ghi</dt><dd>${infraMs(a.latencyReadMs)} · ${infraMs(a.latencyWriteMs)}</dd></div>
        <div class="sp-dl-item"><dt>IOPS · băng thông</dt><dd>${a.iops === null ? '—' : fmtInt(a.iops)} · ${a.throughputMBps === null ? '—' : fmtNum(a.throughputMBps, 0) + ' MB/s'}</dd></div>
        <div class="sp-dl-item"><dt>Controller</dt><dd>${a.controllers.map(c => `${esc(c.name)} ${uiTag(INFRA_CTL[String(c.status).toLowerCase()] || c.status || '—')}`).join(' ') || '—'}</dd></div>
        <div class="sp-dl-item"><dt>Đọc lần cuối</dt><dd>${uiDateTime(a.lastOkAt, 'short')}</dd></div>
      </dl>`, { label: `Số liệu ${a.name}` })}
      ${a.alerts.length ? `<details class="infra-alerts"><summary>${fmtInt(a.alerts.length)} alert đang mở</summary><ul>${a.alerts.slice(0, 20).map(x =>
        `<li>${(x.severity === 'critical' ? uiLevelPill('crit') : x.severity === 'warning' ? uiLevelPill('bad') : uiTag('Thông tin'))} ${esc(x.summary)}<span class="muted-sub">${esc(x.component || '')} · ${uiDateTime(x.at, 'short')}</span></li>`).join('')}</ul></details>` : ''}
      <div><button class="btn btn-secondary btn-sm" type="button" data-infra-vms="${esc(a.sourceKey)}"><i data-lucide="network"></i>VM trên mảng này</button></div>
    </article>`).join('');
  const table = `<div class="table-scroll" role="region" tabindex="0" aria-label="Volume và LUN"><table class="data-table infra-table table-stack" id="infraVolTable">
    <caption class="sr-only">Volume / LUN của các mảng và datastore VMware tương ứng</caption>
    <thead><tr>${infraTh('name', 'Volume / LUN')}${infraTh('array', 'Mảng')}${infraTh('size', 'Dung lượng (GB)', 'num')}${infraTh('used', 'Đã dùng')}${infraTh('latency', 'Độ trễ (ms)', 'num')}${infraTh('datastore', 'Datastore VMware')}${infraTh('vms', 'VM', 'num')}</tr></thead>
    <tbody>${list.slice(0, 500).map(v => `<tr>
      <td><b>${esc(v.name)}</b><span class="muted-sub">${esc(v.kind === 'lun' ? 'LUN' : 'Volume')}${v.container ? ' · ' + esc(v.container) : ''}${v.nfsPath ? ' · NFS ' + esc(v.nfsPath) : ''}${v.parent ? ` · trong FlexVol ${esc(v.parent.name)}${v.parent.usedPct === null ? '' : ` (đã dùng ${fmtNum(v.parent.usedPct, 1)}\u00a0%)`}` : ''}${v.stretched ? ' · có trên nhiều mảng' : ''}</span></td>
      <td data-label="Mảng">${esc(v.array)}</td><td class="num" data-label="Dung lượng (GB)">${v.sizeGB === null ? '—' : fmtNum(v.sizeGB, 0)}</td>
      <td data-label="Đã dùng"><span class="infra-use">${uiBullet(v.usedPct, v.name)}<b class="num">${v.usedPct === null ? '—' : fmtNum(v.usedPct, 1) + '\u00a0%'}</b></span>${v.level !== 'ok' ? `<span class="muted-sub">${uiLevelPill(v.level)}${v.levelWhy ? ` ${esc(v.levelWhy)}` : ''}</span>` : ''}</td>
      <td class="num" data-label="Độ trễ (ms)">${v.latencyReadMs === null && v.latencyWriteMs === null ? '—' : fmtNum(Math.max(v.latencyReadMs ?? 0, v.latencyWriteMs ?? 0), 1)}${v.iops === null ? '' : `<span class="muted-sub">${fmtInt(v.iops)}\u00a0IOPS</span>`}</td>
      <td class="infra-stack-left">${v.datastores.length ? v.datastores.map(d => `${uiDsLink(d.datastore)}<span class="muted-sub">${esc(uiVcName(d.vcenterKey))} · ${esc(d.clusters.join(', ') || '—')}</span>`).join('') : '<span class="muted-sub">Không khớp datastore nào</span>'}</td>
      <td class="num" data-label="VM">${v.datastores.length ? `<button class="link-btn" type="button" data-infra-vms="${esc(v.sourceKey)}" data-volume="${esc(v.name)}" data-container="${esc(v.container || '')}" aria-label="Xem ${fmtInt(v.vmCount)} VM trên ${esc(v.name)}">${fmtInt(v.vmCount)}</button>` : '—'}</td></tr>`).join('') || uiNoMatchRow(7, (data.volumes || []).length, 'data-infra-clear', 'volume', 'Chưa có volume / LUN.')}</tbody></table></div>`;
  return `<div class="infra-arrays">${cards || uiNote(q ? 'Không mảng nào khớp ô Tìm.' : 'Không có mảng cần xử lý.')}</div><div class="sp-h" role="heading" aria-level="3">Volume / LUN ↔ datastore ↔ VM${uiInfo('Ghép volume / LUN với datastore theo mã NAA của extent VMFS (Pure: naa.624a9370 + serial; ONTAP: naa.600a0980 + serial) và theo IP LIF + đường dẫn export của datastore NFS.', 'Cách ghép volume với datastore')}</div>${table}`;
}

/* 30-day used-% sparkline per array card, filled after the page is drawn; a failed / short series stays "—". */
const infraSparkCache = new Map();      // sourceKey → promise of the sparkline HTML: a filter re-render does not fetch again
function infraStorageSparks(mount) {
  mount.querySelectorAll('[data-infra-spark]').forEach(async (el) => {
    const key = el.dataset.infraSpark;
    if (!infraSparkCache.has(key)) infraSparkCache.set(key, api.infra.storageHistory(key, { query: { days: 30 } }).then((h) => {
      const cap = new Map(h.capacityGB.map(p => [p[0], p[1]]));
      return uiSpark(h.usedGB.map(p => cap.get(p[0]) > 0 ? p[1] / cap.get(p[0]) * 100 : null), { label: 'Dùng 30 ngày', unit: '%', min: 0, max: 100 });
    }).catch(() => null));      // a failure stays null: no refetch per keystroke, cleared on reload
    const html = await infraSparkCache.get(key);
    if (html && el.isConnected) el.innerHTML = html;
  });
}

function infraRender(deep) {
  const mount = $('#infraMount');
  if (!mount) return;
  if (infraState.tm) { infraState.tm.dispose(); infraState.tm = null; }
  const sheetOpen = !!mount.querySelector('.hm-split.hm-open'), keep = uiSheetKeep(mount);
  const sub = infraState.sub, rows = infraState.data[sub] || [];
  const error = infraState.errorSub === sub ? infraState.error : null, have = !!infraState.data[sub];
  const noun = { datastores: 'datastore', snapshots: 'snapshot VM', alarms: 'alarm vCenter', hosts: 'sức khoẻ host', storage: 'mảng lưu trữ', guest: 'ổ đĩa trong HĐH' }[sub];
  const body = (error ? uiError(have ? `${error} Đang hiện số liệu lúc ${uiDateTime(infraState.at[sub], 'short')}.` : error, 'data-infra-retry',
    uiIsAdmin() ? '<button class="btn btn-ghost btn-sm" type="button" data-nav-link="set-sources">Xem trạng thái nguồn</button>' : '', `Không tải được ${noun}`) : '')
    + (error && !have ? '' : { datastores: infraDatastores, snapshots: infraSnapshots, alarms: infraAlarms, hosts: infraHosts, storage: infraStorage, guest: infraGuest }[sub](rows));
  const phone = uiPhone();
  const reload = '<button class="btn btn-ghost btn-sm" type="button" data-infra-reload><i data-lucide="refresh-cw"></i>Tải lại</button>';
  const unscoped = sub !== 'storage' && appState && (appState.filters.cluster !== 'all' || appState.filters.host !== 'all') ? ' Trang này không lọc theo cluster / host ở thanh trên.' : '';
  const vmwareTick = sub === 'storage' ? `<label class="infra-check"><input type="checkbox" data-infra-vmware${infraState.vmwareOnly ? ' checked' : ''}> Có datastore VMware</label>` : '';
  const issuesTick = `<label class="infra-check"><input type="checkbox" data-infra-issues${infraState.onlyIssues ? ' checked' : ''}> Chỉ mục cần xử lý</label>`;
  mount.innerHTML = uiListPage({ verdict: have ? infraVerdict(sub) : '',
    title: esc({ datastores: 'Dung lượng datastore & dự báo đầy', snapshots: 'Snapshot VM tồn lâu', alarms: 'Alarm vCenter đang kích hoạt', hosts: 'Sức khoẻ phần cứng host', storage: 'Mảng lưu trữ (Pure FlashArray · NetApp ONTAP)', guest: 'Ổ đĩa trong HĐH sắp đầy' }[sub])
      + uiInfo(`${INFRA_RULE[sub]} Chỉ đọc, cập nhật ở mỗi lần đồng bộ ${sub === 'storage' ? 'storage' : sub === 'guest' ? 'Zabbix' : 'vCenter'}.`, 'Ngưỡng đánh giá'),
    sub: unscoped.trim(),
    actions: `${sub === 'storage' && uiIsAdmin() ? `<span class="src-result" id="infraSyncMsg" role="status"></span><button class="btn btn-secondary btn-sm" type="button" data-infra-storage-sync${infraState.syncing ? ' disabled' : ''}><i data-lucide="database"></i>Đồng bộ storage</button>` : ''}
      ${phone ? '' : reload}`,
    bar: uiListBar({ qAttr: 'data-infra-q', q: infraState.q, placeholder: { snapshots: 'VM, IP, cluster, host', alarms: 'Alarm, đối tượng, cluster', hosts: 'Host, cluster, lý do', storage: 'Volume, mảng, datastore', guest: 'VM, IP, ổ, cluster' }[sub] || 'Tên, cluster, vCenter', issuesAttr: phone ? '' : 'data-infra-issues', issues: infraState.onlyIssues,
      extra: uiPhoneFold((phone ? issuesTick : '') + vmwareTick + (sub === 'guest' ? '' : uiXlsxButton('data-infra-xlsx'))
        + (sub === 'storage' ? '' : '<button class="btn btn-ghost btn-sm" type="button" data-infra-copy title="Chép tên, IP, vCenter và % đã dùng của các dòng đang lọc"><i data-lucide="copy"></i>Chép danh sách</button>') + (phone ? reload : ''),
        { active: (infraState.onlyIssues ? 1 : 0) + (sub === 'storage' && infraState.vmwareOnly ? 1 : 0) }) })
      + uiFilterLine([infraState.q.trim() && `“${infraState.q.trim()}”`, infraState.onlyIssues && 'chỉ mục cần xử lý'], 'data-infra-clear'),
    split: `<div id="infraBody">${sub === 'storage' ? '' : scopeImportNote()}${body}</div>` });
  const tableId = sub === 'storage' ? 'infraVolTable' : '';
  if (tableId) { bindSortableHeaders(tableId, `infra-${sub}`, () => infraRender()); highlightSortHeaders(tableId, `infra-${sub}`); }
  if (sub === 'storage') setTimeout(() => { if (infraState.syncMsg) uiSetStatus('#infraSyncMsg', ...infraState.syncMsg); });      // after insertion, so it is announced
  const xb = mount.querySelector('[data-infra-xlsx]'), loaded = infraState.data[sub];
  if (xb) xb.disabled = !loaded || !!error || !INFRA_LISTS[sub](loaded).length;
  const cb = mount.querySelector('[data-infra-copy]');
  if (cb) cb.disabled = !loaded || !!error || !INFRA_LISTS[sub](loaded).length;
  if (tableId) uiPhoneRows($(`#${tableId}`), 10);
  capNoBreak(mount);
  if (typeof homeVerdictInbox === 'function') homeVerdictInbox(mount, INFRA_SOURCE[sub]);
  if (sub === 'snapshots') infraPickBar(mount);
  if (sub === 'storage' && have) infraStorageSparks(mount);
  if (sub === 'datastores' && have) infraDrawTm(infraState.tmList);
  refreshIcons();
  if ($('#infraList')) {      // a re-render (filter, reload) keeps the open detail; a wide screen opens the first row when nothing is picked
    if (!deep) infraState.sel[sub] = uiListPick('#infraList', 'infra', infraState.sel[sub]);
    // a closed phone sheet loads nothing: the detail is fetched when it opens (deep link: open now; sheet kept across this redraw: reload into it)
    if (infraState.sel[sub] && (uiWide() || sheetOpen || deep)) infraSelect(sub, infraState.sel[sub], deep);
    keep();
    uiPhoneRows($('#infraList'), 10);
  }
}

/* Snapshot rows without an owner can be picked and put into one system together (owner admins). */
function infraPickBar(mount) {
  const rows = infraState.data.snapshots || [];
  const picked = rows.filter(r => r.ciId && !r.system && infraState.picked.has(r.ciId));
  mount.querySelector('[data-infra-pickbar]')?.remove();
  if (!picked.length) return;
  mount.querySelector('.hm-split')?.insertAdjacentHTML('beforebegin', `<p class="cap-scope-note" data-infra-pickbar>${fmtInt(picked.length)} VM đã chọn <button class="btn btn-primary btn-sm" type="button" data-infra-assign>Gán hệ thống</button></p>`);
}

function infraBind() {
  const mount = $('#infraMount');
  if (!mount || mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.matches('[data-infra-q]')) return;
    infraState.q = e.target.value;
    infraSyncUrl();
    const pos = e.target.selectionStart;
    infraRender();
    const box = $('[data-infra-q]'); if (box) { box.focus(); box.setSelectionRange(pos, pos); }
  });
  mount.addEventListener('change', (e) => {
    const pick = e.target.closest('[data-infra-pick]');
    if (pick) { infraState.picked[pick.checked ? 'add' : 'delete'](Number(pick.dataset.infraPick)); infraPickBar(mount); return; }
    if (e.target.matches('[data-infra-issues]')) { infraState.onlyIssues = e.target.checked; infraSyncUrl(); infraRender(); }
    if (e.target.matches('[data-infra-vmware]')) { infraState.vmwareOnly = e.target.checked; infraRender(); }
  });
  mount.addEventListener('click', async (e) => {
    const xl = e.target.closest('[data-infra-xlsx]');
    if (xl) { await infraExport(xl); return; }
    if (e.target.closest('[data-infra-copy]')) {
      const ofSub = infraState.sub, pct = ofSub === 'datastores' || ofSub === 'guest';
      await capCopyList(INFRA_LISTS[ofSub](infraState.data[ofSub]).map(r => [r.name || r.vm || r.entity || r.host, r.entityType && r.entityType !== 'vm' ? '' : r.ip, r.vcenterKey && uiVcName(r.vcenterKey), r.fs, pct ? infraPct(r.usedPct) : '']),
        { datastores: 'tên, vCenter, % đã dùng', snapshots: 'tên, IP, vCenter', guest: 'tên, IP, vCenter, ổ, % đã dùng' }[ofSub] || 'tên, vCenter');
      return;
    }
    if (e.target.closest('[data-infra-clear]')) { infraState.q = ''; infraState.onlyIssues = infraState.vmwareOnly = false; infraSyncUrl(); infraRender(); return; }
    if (e.target.closest('[data-infra-reload], [data-infra-retry]')) { await infraLoad(true); infraRender(); return; }
    if (e.target.closest('[data-infra-storage-sync]')) { await infraStorageSync(); return; }
    const vms = e.target.closest('[data-infra-vms]');
    if (vms) { infraVmsDialog(vms.dataset.infraVms, vms.dataset.volume, vms.dataset.container); return; }
    const card = e.target.closest('[data-infra-dscard]');
    if (card) { infraOpenCard(card.dataset.name, card.dataset.vc); return; }
    if (e.target.closest('[data-infra-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (e.target.closest('[data-infra-assign]')) {
      const rows = (infraState.data.snapshots || []).filter(r => !r.system && infraState.picked.has(r.ciId));
      await osAssignDialog(rows.map(r => r.ciId), `${fmtInt(rows.length)} VM`, async () => { infraState.picked.clear(); await infraLoad(true); infraRender(); }, { names: rows.map(r => `${r.vm}${r.ip ? ` (${r.ip})` : ''}`) });
      return;
    }
    const row = e.target.closest('[data-infra]');
    if (row && !e.target.closest('a, button, input')) infraSelect(infraState.sub, row.dataset.infra, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (!e.target.closest('#infraList')) return;
    const sub = infraState.sub;
    uiListKeys(e, 'infra', infraState.sel[sub], (k) => infraSelect(sub, k, false, true), () => uiFocusDetail('#infraDetail'));
  });
}

/* VMs and systems with data on an array (or one volume), slowest first: storage/chain.py `affected`. */
async function infraVmsDialog(sourceKey, volume, container) {
  uiPanelDialog(volume ? 'VM trên volume' : 'VM trên mảng', uiLoading());
  const box = $('#spDialogBody .sp-dialog-body');
  let r;
  try { r = await api.infra.storageVms(sourceKey, { query: volume ? { volume, container } : {} }); } catch (err) { if (box.isConnected) box.innerHTML = uiError(err.message); return; }
  if (!box.isConnected) return;          // closed, or another dialog took its place
  const where = `${esc(r.array)}${volume ? ` · ${esc(volume)}` : ''}`, l = r.load || {}, own = r.volume;
  const part = (v, pct) => (v == null ? '—' : `${fmtNum(v, v < 10 ? 1 : 0)}${pct == null ? '' : `<span class="muted-sub">${fmtNum(pct, 0)} %</span>`}`);
  box.innerHTML = r.vms.length ? `<p><b>${where}</b>: ${fmtInt(r.vms.length)} VM${r.systems === null ? '' : `, ${fmtInt(r.systems)} hệ thống`} có dữ liệu ở đây; ${r.slow ? `${fmtInt(r.slow)} VM có disk chậm (từ 20 ms) mà nơi này có thể là nguyên nhân` : 'không VM nào chậm vì nơi này ở lần đo gần nhất'}.${r.slow ? ` <a class="entity-link" href="#/health/path?array=${encodeURIComponent(sourceKey)}">Xem sơ đồ đường đi${volume ? ' của cả mảng' : ''}</a>` : ''}</p>
    <p>${l.at ? `Các VM cộng lại <b>${fmtInt(l.iops)} IOPS, ${fmtNum(l.mbps, 1)} MB/s</b> lúc ${uiDateTime(l.at, 'short')} (đo được ${fmtInt(l.measured)} / ${fmtInt(l.on)} VM đang bật)${own && own.iops !== null ? `; mảng đếm ${fmtInt(own.iops)} IOPS lúc ${uiDateTime(own.readAt, 'short')}${own.copies > 1 ? ' (volume có bản ở mảng khác, mỗi mảng chỉ đếm phần mình phục vụ)' : ''}` : ''}.${l.top ? ` <b>${uiEntityLink('vm', l.top.vm, l.top.vcenterKey, false)}</b> ${uiVmIp(l.top.ip)} ${esc(l.top.text)}.` : ''}` : 'Chưa có số đo tải theo VM ở đây.'}
      ${uiInfo('IOPS và MB/s của từng VM do vCenter đo trên từng datastore, trung bình 15 phút; mảng đếm lúc đọc. Phần trăm tính trên tổng của các VM đo được. ICO chỉ nêu tên VM đứng đầu khi đo được từ 80 % số VM đang bật, tải từ 500 IOPS hoặc 50 MB/s và VM đó chiếm từ 30 %.', 'Cách tính tải')}</p>
    ${volume ? '<section id="infraVolHist" aria-live="polite"></section>' : ''}
    <div class="table-scroll" role="region" tabindex="0" aria-label="VM bị ảnh hưởng"><table class="data-table table-stack" id="infraVmsTable" data-ui-sort><thead><tr><th>VM</th><th>IP</th><th class="num">IOPS</th><th class="num">MB/s</th><th class="num">Độ trễ disk (ms)</th><th>Datastore</th>${r.systems === null ? '' : '<th>Hệ thống</th>'}</tr></thead>
    <tbody>${r.vms.slice(0, 500).map(v => `<tr><td>${uiEntityLink('vm', v.vm, v.vcenterKey)}<span class="muted-sub">${esc(uiVcName(v.vcenterKey))} · ${uiEntityLink('host', v.host, v.vcenterKey, false)}${v.powerOn ? '' : ' · đang tắt'}</span></td><td class="mono" data-label="IP">${esc(v.ip || '—')}</td>
      <td class="num" data-label="IOPS" data-v="${v.iops ?? -1}">${part(v.iops, v.iopsPct)}</td><td class="num" data-label="MB/s" data-v="${v.mbps ?? -1}">${part(v.mbps, v.mbpsPct)}</td>
      <td class="num" data-label="Độ trễ disk (ms)">${v.latencyMs === null ? '—' : fmtNum(v.latencyMs, 1)}</td>
      <td class="infra-stack-left">${v.datastores.map(d => `${esc(d.datastore)}<span class="muted-sub">${d.usedGB === null ? '' : `${fmtNum(d.usedGB, 0)} GB · `}${esc(d.label)}</span>`).join('')}</td>
      ${r.systems === null ? '' : `<td data-label="Hệ thống">${uiSystemLink(v.systemId, v.system)}${v.criticalityLabel ? `<span class="muted-sub">${esc(v.criticalityLabel)}</span>` : ''}</td>`}</tr>`).join('')}</tbody></table></div>
    ${r.unnamed ? uiNote(`Còn khoảng ${fmtInt(r.unnamed)} VM nữa: nguồn chỉ cho biết số lượng, không cho biết tên VM.`) : ''}
    ${r.vms.length > 500 ? uiNote(`Đang hiện 500 VM đầu trong ${fmtInt(r.vms.length)} VM.`) : ''}
    <p class="muted-sub">Danh sách không theo bộ lọc owner vì volume dùng chung. Đĩa RDM, vVol và ổ mount thẳng từ hệ điều hành không đi qua datastore nên không có ở đây.</p>`
    : uiEmpty(r.unnamed ? `Khoảng ${fmtInt(r.unnamed)} VM ở đây, nhưng nguồn chỉ cho biết số lượng, không cho biết tên VM.` : `${volume ? 'Volume này' : 'Mảng này'} không khớp datastore nào có VM. Đĩa RDM, vVol và ổ mount thẳng từ hệ điều hành không đi qua datastore nên ICO không thấy.`);
  box.onclick = (e) => {
    if (e.target.closest('a')) { $('#spDialog').close(); return; }
    const days = e.target.closest('[data-infra-days]');
    if (days) infraVolHistory(sourceKey, volume, container, days.dataset.infraDays, true);
  };
  refreshIcons();
  if (volume && r.vms.length) infraVolHistory(sourceKey, volume, container, '1');
}

/* What the array measured on the volume (two charts: ms and IOPS do not share an axis), and who was on top when it was slowest. */
async function infraVolHistory(sourceKey, volume, container, days, focus) {
  const box = $('#infraVolHist');
  box.dataset.days = days;
  let h = null, err = '';
  try { h = await api.infra.storageVolumeHistory(sourceKey, { query: { volume, container, days } }); } catch (e) { err = e.message; }
  if (!box.isConnected || box.dataset.days !== days) return;          // closed, or another range asked meanwhile
  const slowest = h && h.moments.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Những lúc chậm nhất"><table class="data-table table-stack"><thead><tr><th>Lúc chậm nhất</th><th class="num">Độ trễ (ms)</th><th class="num">IOPS</th><th>VM đứng đầu lúc đó</th></tr></thead>
    <tbody>${h.moments.map(m => `<tr><td>${uiDateTime(m.at, 'short')}</td><td class="num" data-label="Độ trễ (ms)">${fmtNum(m.latencyMs, 1)}</td><td class="num" data-label="IOPS">${m.iops === null ? '—' : fmtInt(m.iops)}</td>
      <td class="infra-stack-left">${m.vms.map(v => `<div>${uiEntityLink('vm', v.vm, v.vcenterKey)} ${uiVmIp(v.ip)} <span class="muted-sub">${fmtInt(v.iops)} IOPS${v.mbps === null ? '' : `, ${fmtNum(v.mbps, 1)} MB/s`}</span></div>`).join('') || '<span class="muted-sub">Không có số đo tải theo VM lúc đó</span>'}</td></tr>`).join('')}</tbody></table></div>` : '';
  const chart = (id, label) => `<div><div class="infra-chart infra-chart-sm"><canvas id="${id}" aria-label="${label}"></canvas></div></div>`;   // "Xem bảng" lands beside the chart box
  box.innerHTML = `<div class="ui-listbar">${uiViews('data-infra-days', days, [['1', '24 giờ'], ['7', '7 ngày'], ['30', '30 ngày']], 'Khoảng thời gian')}</div>
    ${err ? uiError(err) : h.iops.length < 2 ? uiNote('Chưa đủ lịch sử của volume này (cần ít nhất 2 lần đồng bộ storage).')
    : `<div class="infra-volhist">${chart('infraVolMs', 'Độ trễ của volume do mảng đo (ms)')}${chart('infraVolIops', 'IOPS của volume do mảng đo')}</div>${slowest}`}`;
  if (focus) box.querySelector(`[data-infra-days="${days}"]`).focus({ preventScroll: true });
  if (err || h.iops.length < 2) return;
  const pal = chartPalette();
  [['#infraVolMs', 'Độ trễ (ms)', h.latencyMs, 1], ['#infraVolIops', 'IOPS', h.iops, 0]].forEach(([el, label, points, digits], i) => uiChart($(el), {
    type: 'line', data: { labels: points.map(p => uiDateTime(p[0], 'short')), datasets: [{ label, data: points.map(p => p[1]), borderColor: pal.series[i], backgroundColor: pal.series[i], pointRadius: 0, tension: 0.2 }] },
    options: infraLineOptions(pal, digits, { maxTicksLimit: 5, callback: (v) => fmtNum(v, digits && v % 1 ? 1 : 0) }, { maxTicksLimit: 4, maxRotation: 0 }) }));
}

/* "Đồng bộ storage": the outcome stays next to the button (role=status). */
async function infraStorageSync() {
  infraState.syncing = true;
  infraState.syncMsg = ['Đang đồng bộ…', ''];
  infraRender();
  try {
    const r = await api.infra.storageSync();
    const bad = r.results.filter(x => !x.ok);
    infraState.syncMsg = [`Đã đồng bộ ${fmtInt(r.results.length - bad.length)} mảng lúc ${uiDateTime(new Date(), 'short')}.`
      + (bad.length ? ` Lỗi: ${bad.map(x => `${x.key}: ${x.error || 'đang đồng bộ'}`).join('; ')}` : ''), bad.length ? 'error' : 'ok'];
    await infraLoad(true);
  } catch (err) { infraState.syncMsg = [err.message, 'error']; }
  infraState.syncing = false;
  infraRender();
  const btn = $('[data-infra-storage-sync]'); if (btn) btn.focus({ preventScroll: true });
}

/* Datastore pane: capacity facts + 30-day trend (chart drawn by infraDrawDs once the HTML is in the page). */
async function infraDsPane(d) {
  let h = null, err = '';
  try { h = await api.infra.datastoreHistory(d.vcenterKey, d.key, { query: { days: 30 } }); } catch (e) { err = e.message; }
  const trend = err ? uiError(err) : h.used.length < 2 ? uiNote('Chưa đủ lịch sử để vẽ xu hướng (cần ít nhất 2 lần đồng bộ).') : '<div class="infra-chart"><canvas id="infraDsChart" aria-label="Xu hướng dung lượng 30 ngày"></canvas></div>';
  const actions = `<button class="btn btn-secondary btn-sm" type="button" data-infra-dscard data-name="${esc(d.name)}" data-vc="${esc(d.vcenterKey)}">Mở thẻ datastore</button>
    <a class="btn btn-secondary btn-sm" href="#/incidents/prechange?t=${esc(encodeURIComponent(`datastore:${d.vcenterKey}:${d.name}`))}">Kiểm tra trước thay đổi</a>`;
  return { h: err ? null : h, html: `${uiSheetBar('data-infra-back')}${uiDetailHead(`Datastore ${esc(d.name)}`, esc(uiVcName(d.vcenterKey)),
      `${infraPill(d)}${d.reasons.length ? ` <span class="muted-sub">${infraWhy(d.reasons)}</span>` : ''}`)}${uiDetailActions(actions)}
    <dl class="sp-dl">
      <div class="sp-dl-item"><dt>Đã dùng</dt><dd>${fmtNum(d.usedGB, 0)} / ${fmtNum(d.capacityGB, 0)} GB (${d.usedPct === null ? '—' : fmtNum(d.usedPct, 1) + '\u00a0%'})</dd></div>
      <div class="sp-dl-item"><dt>Trống</dt><dd>${fmtNum(d.freeGB, 0)} GB</dd></div>
      <div class="sp-dl-item"><dt>Loại · cấp phát thin</dt><dd>${esc(d.type || '—')} · ${d.provisionedPct === null ? '—' : fmtNum(d.provisionedPct, 0) + '\u00a0%'}</dd></div>
      <div class="sp-dl-item"><dt>Tăng trung bình</dt><dd>${d.growthGBPerDay === null ? '—' : fmtNum(d.growthGBPerDay, 1) + ' GB / ngày'}</dd></div>
      <div class="sp-dl-item"><dt>Dự báo đầy</dt><dd>${d.daysToFull === null ? 'Chưa dự báo được' : `sau ${fmtInt(d.daysToFull)} ngày (${esc(d.fullDate.split('-').reverse().join('/'))})`}</dd></div>
      <div class="sp-dl-item"><dt>Cluster · host · VM</dt><dd>${esc(d.clusters.join(', ') || '—')} · ${fmtInt(d.hostCount)} host · ${fmtInt(d.vmCount)} VM</dd></div>
      ${d.storage ? `<div class="sp-dl-item"><dt>Storage</dt><dd>${esc(d.storage.array)} · ${esc(d.storage.kind === 'lun' ? 'LUN' : 'Volume')} ${esc(d.storage.volume)}</dd></div>` : ''}
    </dl>${trend}` };
}

const infraLineOptions = (pal, digits, y, x) => ({ responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
  scales: { y: { beginAtZero: true, ticks: { color: pal.axis, ...y }, grid: { color: pal.grid } }, x: { ticks: { color: pal.axis, ...x }, grid: { display: false } } },
  plugins: { legend: { labels: { color: pal.text } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmtNum(c.parsed.y, digits)}` } } } });
function infraDrawDs(h) {
  if (infraChart) { infraChart.destroy(); infraChart = null; }
  const el = $('#infraDsChart');
  if (!el || !h) return;
  const pal = chartPalette();
  const labels = h.used.map(p => uiDateTime(p[0], 'short'));
  infraChart = uiChart(el, {
    type: 'line',
    data: { labels, datasets: [
      { label: 'Đã dùng (GB)', data: h.used.map(p => p[1]), borderColor: pal.series[0], backgroundColor: pal.series[0], pointRadius: 0, tension: 0.2 },
      { label: 'Dung lượng (GB)', data: h.capacity.map(p => p[1]), borderColor: pal.other, backgroundColor: pal.other, pointRadius: 0, borderDash: [6, 4] }] },
    options: infraLineOptions(pal, 0, { callback: (v) => fmtInt(v) }, { maxTicksLimit: 8 }),
  });
}

/* The datastore card is addressed by CI id, which the datastore list does not carry: find it the way Ctrl + K does. */
async function infraOpenCard(name, vc) {
  try {
    const r = await api.entities.search({ query: { q: name } });
    const hit = r.items.find(x => x.type === 'datastore' && x.entity.name === name && (x.entity.vcenterKey || '') === vc);
    if (hit) location.hash = uiEntityHref('datastore', name, vc, hit.entity.id);
    else uiAlert('Datastore này chưa có thẻ trong sổ CI — thẻ có sau vòng dựng sổ CI kế tiếp.');
  } catch (err) { uiAlert(err.message); }
}

/* Select a row of the open tab (datastores / alarms): mark it, keep the deep link, load its detail into the pane (phones: a full-screen sheet). */
async function infraSelect(sub, key, open, focus) {
  infraState.sel[sub] = key;
  uiListSelect('#infraList', 'infra', key, focus);
  uiSelHash({ [INFRA_SEL_PARAM[sub]]: key }, open);
  infraState.lastQuery = uiPageHash();      // our own write is not a new deep link
  const box = $('#infraDetail');
  if (!box) return;
  const [vc, k] = infraSplit(key), rows = infraState.data[sub] || [];
  const id = { snapshots: 'vm', hosts: 'host' }[sub] || 'key';
  const r = rows.find(x => x.vcenterKey === vc && x[id] === k);
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
  if (!r) { box.innerHTML = `${uiSheetBar('data-infra-back')}${uiNote({ alarms: 'Alarm này không còn kích hoạt trên vCenter (đã hết sau lần đồng bộ gần nhất).', snapshots: 'VM này không còn snapshot trong dữ liệu đồng bộ gần nhất.', hosts: 'Host này không còn trong dữ liệu đồng bộ gần nhất.', guest: 'Ổ này không còn ở mức cần theo dõi.' }[sub] || 'Datastore này không còn trong dữ liệu đồng bộ gần nhất.')}`; refreshIcons(); return; }
  box.innerHTML = uiLoading();
  const out = sub === 'datastores' ? await infraDsPane(r) : { html: sub === 'alarms' ? await infraAlarmPane(r) : sub === 'snapshots' ? infraSnapPane(r) : sub === 'guest' ? infraGuestPane(r) : infraHostPane(r) };
  if (infraState.sel[sub] !== key) return;      // another row was picked meanwhile
  box.innerHTML = out.html;
  refreshIcons();
  if (sub === 'datastores') infraDrawDs(out.h);
  const at = { datastores: ['infra-ds', `ds=${r.vcenterKey}|${r.key}`], snapshots: ['infra-snap', `vm=${r.vm}`], alarms: ['infra-alarm', `alarm=${r.vcenterKey}|${r.key}`],
    hosts: ['infra-health', `host=${r.host}`], guest: ['infra-guest', `vm=${r.vm}`] }[sub];
  capWork(box, capItemAt(...at, r.vcenterKey));
}

/* ---------- Cài đặt: filter box + "Bật / Tắt cả nhóm" for long lists of switches ---------- */
function setListWire(mount) {
  mount.oninput = (e) => {
    if (!e.target.matches('[data-set-find]')) return;
    const q = uiFold(e.target.value.trim());
    let shown = 0;
    mount.querySelectorAll('[data-set-group]').forEach(g => {
      let n = 0;
      g.querySelectorAll('[data-set-item]').forEach(it => { const hit = uiFold(`${it.dataset.rule || ''} ${it.querySelector('.xc-rule-name, b').textContent}`).includes(q); it.hidden = !hit; n += hit ? 1 : 0; });
      g.hidden = !n;
      if (q && g.tagName === 'DETAILS') g.open = true;
      else if (q) g.classList.remove('al-closed');
      shown += n;
    });
    mount.querySelector('[data-set-none]').hidden = shown > 0;
  };
  mount.onclick = (e) => {
    const fold = e.target.closest('[data-al-fold]');
    if (fold) { fold.setAttribute('aria-expanded', String(!fold.closest('tbody').classList.toggle('al-closed'))); return; }
    const b = e.target.closest('[data-set-all]');
    if (!b) return;
    const on = b.dataset.setAll === '1';
    b.closest('[data-set-group]').querySelectorAll('[data-set-item]:not([hidden]) [data-set-on]').forEach(c => {
      if (c.checked === on) return;
      c.checked = on;
      uiPanelEdits[uiBoxChanged(c) ? 'add' : 'delete'](c);
    });
    setGroupCount(b);
    uiPanelMark(mount.closest('[data-guard]'));
  };
}
/* "3 / 5 đang bật" of the group follows its switches before the save. */
function setGroupCount(el) {
  const g = el.closest('[data-set-group]'), n = g && g.querySelector('[data-set-count]'), on = g ? [...g.querySelectorAll('[data-set-on]')] : [];
  if (n) n.textContent = `${on.filter(c => c.checked).length} / ${on.length} đang bật`;
}
/* A refused box may sit in a row the search hides: drop the search first. */
function setListValid(mount) {
  const find = mount.querySelector('[data-set-find]');
  if (find.value && mount.querySelector('[hidden] :invalid')) { find.value = ''; find.dispatchEvent(new Event('input', { bubbles: true })); }
  return uiFormValid(mount);
}
const setFind = (label) => `<label class="field set-find"><span class="sr-only">${label}</span><input type="search" data-set-find placeholder="${label}" autocomplete="off"></label>
  <p class="muted-sub" data-set-none hidden>Không có mục khớp.</p>`;
const setGroupButtons = (name) => `<span class="set-group-btns"><button class="btn btn-ghost btn-sm" type="button" data-set-all="1" aria-label="Bật cả nhóm ${esc(name)}">Bật cả nhóm</button>
  <button class="btn btn-ghost btn-sm" type="button" data-set-all="0" aria-label="Tắt cả nhóm ${esc(name)}">Tắt cả nhóm</button></span>`;
const setSaveBar = (id, label, msgId, before = '', note = '') => `<div class="sp-inline set-save">${note}<span class="src-spacer"></span><span class="src-result" id="${msgId}" role="status"></span>${before}
  <button class="btn btn-primary btn-sm" type="button" id="${id}">${label}</button></div>`;

/* ---------- Cài đặt → Cảnh báo → Báo cáo tháng (admin, G10b) ---------- */
const MR_STATUS = { preview: 'Chạy thử', pending: 'Chờ gửi', sending: 'Đang gửi', sent: 'Đã gửi', failed: 'Lỗi' };

async function renderMonthlySettings() {
  const mount = $('#monthlyReportMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa người nhận báo cáo tháng.'); return; }
  mount.innerHTML = uiLoading();
  let cfg;
  try { cfg = await api.monthlyReport.getSettings(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const draw = (c, note) => {
    const rows = c.notices.map(n => `<tr><td>${esc(n.month)}</td><td class="wrap">${esc(n.recipient)}</td>
      <td>${uiTag(MR_STATUS[n.status] || n.status)}</td><td>${esc(n.sentAt || '—')}</td><td class="wrap">${esc(n.error || '')}</td></tr>`).join('');
    const wkRows = c.weeklyNotices.map(n => `<tr><td>${esc(n.week)}</td><td class="wrap">${esc(n.recipient)}</td>
      <td>${uiTag(MR_STATUS[n.status] || n.status)}</td><td>${esc(n.sentAt || '—')}</td><td class="wrap">${esc(n.error || '')}</td></tr>`).join('');
    mount.innerHTML = `
      <div class="feature-list">${[['mrOn', 'Gửi báo cáo tháng', '', c.enabled], ['mrDry', 'Báo cáo tháng: chạy thử', 'Chỉ lập danh sách, không gửi.', c.dryRun],
        ['mrWkOn', 'Bản tin vận hành tuần', '', c.weeklyEnabled], ['mrWkDry', 'Bản tin tuần: chạy thử', 'Chỉ lập danh sách, không gửi.', c.weeklyDryRun]].map(([id, name, desc, on]) => `<div class="feature-row">
        <div><div class="feature-name" id="${id}Lbl">${name}</div>${desc ? `<div class="feature-desc">${desc}</div>` : ''}</div>
        <label class="set-check"><input type="checkbox" id="${id}" aria-labelledby="${id}Lbl"${on ? ' checked' : ''}></label></div>`).join('')}</div>
      <label class="field"><span>Người nhận</span><input id="mrTo" type="text" inputmode="email" value="${esc(c.recipients)}" placeholder="lanh-dao@congty.vn, ha-tang@congty.vn"><small class="muted-sub field-help">Nhiều địa chỉ cách nhau dấu phẩy.</small></label>
      <label class="field"><span>Ngày nghỉ lễ</span><textarea id="mrHol" rows="3" placeholder="01/01/2027&#10;08/02/2027">${esc(c.holidays.map(d => d.split('-').reverse().join('/')).join('\n'))}</textarea>
        <small class="muted-sub">Mỗi dòng một ngày, dd/mm/yyyy. Nhập lại mỗi năm; báo cáo gửi vào ngày làm việc đầu tiên không trùng ngày lễ.</small></label>
      ${setSaveBar('mrSave', 'Lưu', 'mrMsg', `<button class="btn btn-secondary btn-sm" type="button" id="mrWkView">Xem trước bản tin tuần</button>
        <button class="btn btn-secondary btn-sm" type="button" id="mrWkRun">Chạy bản tin tuần</button>
        <button class="btn btn-secondary btn-sm" type="button" id="mrRun">Chạy ngay</button>`,
    `<span class="muted-sub">${c.updatedBy ? `Sửa lần cuối: ${esc(c.updatedBy)} · ${esc(c.updatedAt)}` : ''}</span>`)}
      <div id="mrWkPreview"></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Tháng</th><th>Người nhận</th><th>Trạng thái</th><th>Gửi lúc</th><th>Lỗi</th></tr></thead>
        <tbody>${rows || uiEmptyRow(5, 'Chưa có lượt gửi nào.')}</tbody></table></div>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Tuần</th><th>Người nhận</th><th>Trạng thái</th><th>Gửi lúc</th><th>Lỗi</th></tr></thead>
        <tbody>${wkRows || uiEmptyRow(5, 'Chưa có bản tin tuần nào.')}</tbody></table></div>`;
    if (note) uiSetStatus($('#mrMsg'), note[0], note[1]);
    setIdleSave($('#mrSave'));
    $('#mrSave').onclick = async () => {
      const bad = $('#mrHol').value.split('\n').map(x => x.trim()).find(x => x && !/^(\d{1,2}\/\d{1,2}\/\d{4}|\d{4}-\d{2}-\d{2})$/.test(x));
      $('#mrHol').setCustomValidity(bad ? `Không đọc được ngày “${bad}”: nhập dd/mm/yyyy, mỗi dòng một ngày.` : '');
      if (!uiFormValid(mount)) return;
      try {
        const out = await api.monthlyReport.putSettings({ body: { enabled: $('#mrOn').checked, dryRun: $('#mrDry').checked, recipients: $('#mrTo').value, holidays: $('#mrHol').value.replace(/(\d{1,2})\/(\d{1,2})\/(\d{4})/g, (_, d, m, y) => `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`), weeklyEnabled: $('#mrWkOn').checked, weeklyDryRun: $('#mrWkDry').checked } });
        draw(out, ['Đã lưu.', 'ok']);
      } catch (err) { uiSetStatus($('#mrMsg'), err.message, 'error'); }
    };
    $('#mrRun').onclick = async () => {
      const n = c.recipients.split(',').filter(x => x.trim()).length;   // the run uses the saved settings, not unsaved edits
      if (!await uiConfirm(c.dryRun ? 'Chạy thử báo cáo tháng: chỉ lập danh sách người nhận, không gửi email.' : `Chạy ngay báo cáo tháng: gửi email thật tới ${n} người nhận. Không hoàn tác được.`, { danger: false, okLabel: c.dryRun ? 'Chạy thử' : 'Gửi email' })) return;
      if (!await uiMayLeave()) return;      // the block is drawn again after the run
      try {
        const out = await api.monthlyReport.runNow();
        const r = out.result;
        draw(out, [r ? (r.dryRun ? `Tháng ${r.month}: đã lập danh sách ${r.recipients} người nhận (chạy thử, không gửi).` : `Tháng ${r.month}: gửi ${r.sent}, lỗi ${r.failed}.`)
          : 'Tháng trước đã gửi xong — không gửi lại.', r && r.failed ? 'error' : 'ok']);
      } catch (err) { uiSetStatus($('#mrMsg'), err.message, 'error'); }
    };
    $('#mrWkRun').onclick = async () => {
      if (!await uiMayLeave()) return;
      try {
        const out = await api.monthlyReport.runWeeklyNow();
        const r = out.result;
        draw(out, [r ? (r.dryRun ? `Tuần ${r.week}: đã lập danh sách ${r.recipients} người nhận (chạy thử, không gửi).` : `Tuần ${r.week}: gửi ${r.sent}, lỗi ${r.failed}.`)
          : 'Tuần trước đã gửi xong — không gửi lại.', r && r.failed ? 'error' : 'ok']);
      } catch (err) { uiSetStatus($('#mrMsg'), err.message, 'error'); }
    };
    $('#mrWkView').onclick = async () => {
      try {
        const p = await api.monthlyReport.weeklyPreview();
        $('#mrWkPreview').innerHTML = `<p class="muted-sub">${esc(p.subject)}</p><iframe sandbox="" title="Xem trước bản tin tuần" class="mr-preview" srcdoc="${esc(p.html)}"></iframe>`;
      } catch (err) { uiSetStatus($('#mrMsg'), err.message, 'error'); }
    };
  };
  draw(cfg);
}

/* ---------- Cài đặt → Đối soát & mô phỏng → Quy tắc đối soát (admin, đợt E) ---------- */
const XC_PARAM = { days: 'Ngưỡng ngày', pct: 'Ngưỡng %', grace_days: 'Ân hạn sau phiếu' };
const XC_PARAM_SHORT = { days: 'xét', grace_days: 'ân hạn' };     // shown when a rule has several numbers (X06)
async function renderXcheckRules() {
  const mount = $('#xcheckRulesMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa quy tắc đối soát.'); return; }
  mount.innerHTML = uiLoading();
  let out;
  try { out = await api.correlation.rulesGet(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const draw = () => {
    const open = new Set([...mount.querySelectorAll('details[data-set-group][open]')].map(d => d.dataset.name));
    const row = (r) => `<li class="xc-rule" data-rule="${esc(r.rule)}" data-set-item>
      <span class="xc-rule-on"><label class="set-check"><input type="checkbox" data-on data-set-on aria-label="Bật quy tắc ${esc(r.rule)}" ${r.on ? 'checked' : ''}></label><span class="mono">${esc(r.rule)}</span></span>
      <span class="xc-rule-name">${esc(r.label)}${r.spend ? ' ' + uiTag('Opex') : ''}<span class="muted-sub">${esc(r.when)}</span></span>
      <span>${uiTag(INFRA_LEVEL[r.level] || 'Thông tin')}</span>
      <span class="xc-rule-params">${Object.entries(r.params).map(([k, v], _, all) => `<span class="field xc-param"><label${all.length > 1 ? '' : ' class="sr-only"'} for="xc-${esc(r.rule)}-${k}">${all.length > 1 ? esc(XC_PARAM_SHORT[k] || k) : `${esc(XC_PARAM[k] || k)} ${esc(r.rule)}`}</label>
        <input id="xc-${esc(r.rule)}-${k}" class="xc-num" type="number" required min="1" max="${k === 'pct' ? 100 : 3650}" step="1" data-param="${k}" data-field="rules.${esc(r.rule)}.${k}" value="${Number(v)}"> ${k === 'pct' ? '%' : 'ngày'}</span>`).join(' ')}</span></li>`;
    const groups = [...new Set(out.items.map(r => r.groupLabel))];
    mount.innerHTML = `${setFind('Lọc quy tắc (mã hoặc tên)')}${groups.map(g => {
      const list = out.items.filter(r => r.groupLabel === g);
      return `<details class="set-group" data-set-group data-name="${esc(g)}"${open.has(g) ? ' open' : ''}><summary>${esc(g)} <span class="muted-sub">${list.filter(r => r.on).length} / ${list.length} đang bật</span></summary>
        ${setGroupButtons(g)}<ul class="xc-rules">${list.map(row).join('')}</ul></details>`;
    }).join('')}${setSaveBar('xcSave', 'Lưu quy tắc', 'xcMsg')}`;
    setListWire(mount);
    setIdleSave($('#xcSave'));
    $('#xcSave').onclick = async () => {
      if (!setListValid(mount)) return;
      const rules = {};
      mount.querySelectorAll('[data-rule]').forEach(tr => {
        const v = { on: tr.querySelector('[data-on]').checked };
        tr.querySelectorAll('[data-param]').forEach(i => { v[i.dataset.param] = Number(i.value); });
        rules[tr.dataset.rule] = v;
      });
      const btn = $('#xcSave');
      btn.disabled = true;
      try {
        out = await api.correlation.rulesPut({ body: { rules } });
        draw();                                     // the boxes show what the server stored
        uiPanelMark(mount.closest('[data-guard]'));
        uiSetStatus('#xcMsg', `Đã lưu ${out.items.length} quy tắc (${out.items.filter(r => r.on).length} đang bật). Áp dụng ở lần đồng bộ tới.`, 'ok');
        $('#xcSave').focus();
      } catch (err) { btn.disabled = false; if (!uiFieldError(mount, err)) uiSetStatus('#xcMsg', err.message, 'error'); }
    };
  };
  draw();
}

/* ---------- Cài đặt → Cảnh báo → Kênh nhận: the block of spend_admin.js; its API belongs to module Chi phí (admin) ---------- */
const alertCanManageChannels = () => featureOn('spend') && !!currentUser && currentUser.spendRole === 'admin';
function renderAlertChannels(count) {
  const list = $('#spChanList'), smtp = $('#spSmtpMount');
  if (!list) return;
  // With no channel yet the block sits under the rules (the verdict's button jumps to it): the rules stay on the first screen.
  const panel = $('#alertChannelsPanel'), rules = $('#alertRulesPanel');
  if (count) rules.before(panel); else rules.after(panel);
  $('#alChanCount').textContent = count ? `${uiNumber(count)} kênh gửi được` : 'chưa có kênh nào gửi được';
  if (!alertCanManageChannels()) {
    smtp.innerHTML = '';
    list.innerHTML = featureOn('spend')
      ? `<p class="panel-sub">Khai kênh cần quyền quản trị module Chi phí.</p><button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-users">Cấp quyền ở Người dùng &amp; quyền</button>`
      : `<p class="panel-sub">Kênh gửi nằm trong module Chi phí đang tắt: bật module rồi quay lại đây.</p><button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-features">Bật ở Tính năng</button>`;
    return;
  }
  const fail = (e) => { list.innerHTML = uiError(e.message, 'data-al-chan-retry'); list.querySelector('[data-al-chan-retry]').onclick = () => renderAlertChannels(count); };
  uiRequire('spend').then(() => { if (!smtp.closest('#alertChannelsPanel').classList.contains('is-dirty')) spRenderSmtp(); return spRenderChannels(); }, fail);
}

/* ---------- Cài đặt → Cảnh báo (admin) ---------- */
const ALERT_GROUPS = [
  ['Capacity & hạ tầng', ['capacity', 'datastore', 'guestdisk', 'snapshot', 'alarm', 'health', 'storage', 'hardware', 'flex', 'contention']],
  ['Backup & DR', ['backup', 'dr']],
  ['Tài sản, tuân thủ & bảo mật', ['asset', 'config', 'lifecycle', 'xcheck', 'endpoint', 'reclaim']],
  ['Theo dõi ICO', ['anomaly', 'database']],
];
async function renderAlertSettings() {
  const mount = $('#alertRulesMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa quy tắc cảnh báo.'); return; }
  mount.innerHTML = uiLoading();
  let cfg;
  try { cfg = await api.infra.getAlertRules(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const chans = cfg.channels;
  const chanBox = (r) => `<div class="alert-chans"><label class="infra-check"><input type="checkbox" data-al-any${r.channels.length ? '' : ' checked'}> Mọi kênh</label>${chans.map(c => `<label class="infra-check"><input type="checkbox" data-al-chan="${esc(r.source)}" value="${esc(c.id)}"${r.channels.includes(c.id) ? ' checked' : ''}> ${esc(c.name)} (${esc(({ discord: 'Discord', teams: 'Teams', slack: 'Slack', telegram: 'Telegram', email: 'email' })[c.kind] || c.kind)})</label>`).join('')}</div>`;
  // the conclusion stands above the panel; no channel = said once here, not on every row
  const manage = alertCanManageChannels(), dead = chans.filter(c => c.ready === false), live = chans.length - dead.length;
  $('#alertVerdict').innerHTML = chans.length ? (dead.length ? uiVerdict(live ? 'warn' : 'bad', '', `${live ? `${fmtInt(dead.length)} kênh` : 'Chưa có cảnh báo nào được gửi: kênh'} email ${dead.map(c => c.name).join(', ')} chưa gửi được vì thiếu máy chủ SMTP.`, [], 'Trạng thái kênh cảnh báo',
    manage ? '<button class="btn btn-primary btn-sm" type="button" data-al-smtp>Khai máy chủ SMTP</button>' : '') : '') : uiVerdict('bad', '', 'Chưa có cảnh báo nào được gửi: chưa có kênh nhận.', ['Cần ít nhất một kênh Discord, Teams, Slack, Telegram hoặc email nhận cảnh báo vận hành.'], 'Trạng thái gửi cảnh báo',
    manage ? '<button class="btn btn-primary btn-sm" type="button" data-al-add-chan>Thêm kênh nhận</button>'
      : featureOn('spend') ? '<button class="btn btn-primary btn-sm" type="button" data-nav-link="set-users">Cấp quyền quản trị Chi phí</button>'
        : '<button class="btn btn-primary btn-sm" type="button" data-nav-link="set-features">Bật module Chi phí</button>');
  renderAlertChannels(live);
  const row = (r) => `<tr data-al-row="${esc(r.source)}" data-set-item>
        <td><b>${esc(r.label)}</b></td>
        <td><label class="set-check"><input type="checkbox" data-al-on data-set-on aria-label="Gửi cảnh báo ${esc(r.label)}"${r.enabled ? ' checked' : ''}></label></td>
        <td><select data-al-level aria-label="Mức tối thiểu ${esc(r.label)}">${cfg.levels.map(l => `<option value="${esc(l.key)}"${l.key === r.minLevel ? ' selected' : ''}>${esc(l.label)}</option>`).join('')}</select></td>
        ${chans.length ? `<td>${chanBox(r)}</td>` : ''}</tr>`;
  const known = ALERT_GROUPS.flatMap(g => g[1]);
  const phone = window.matchMedia('(max-width:640px)').matches;      // phones start with every group folded, wide screens with all but the first
  const groupLevel = (name) => `<select class="select-sm" data-al-group-level aria-label="Đặt mức gửi cho cả nhóm ${esc(name)}"><option value="">Đặt mức cả nhóm…</option>${cfg.levels.map(l => `<option value="${esc(l.key)}">${esc(l.label)}</option>`).join('')}</select>`;
  const groups = ALERT_GROUPS.map(([name, keys]) => [name, cfg.rules.filter(r => keys.includes(r.source))])
    .concat([['Khác', cfg.rules.filter(r => !known.includes(r.source))]]).filter(g => g[1].length);
  mount.innerHTML = `
    <div class="al-find">${setFind('Lọc nguồn cảnh báo')}${uiInfo('Chọn nguồn nào gửi cảnh báo, từ mức nào và tới kênh nào. Mục cần xử lý luôn hiện ở Inbox Trang chủ, kể cả khi không gửi.', 'Cảnh báo vận hành')}</div>
    <div class="table-scroll table-full"><table class="data-table alert-rules">
      <caption class="sr-only">Quy tắc gửi cảnh báo vận hành theo nguồn</caption>
      <thead><tr><th>Nguồn</th><th>Gửi cảnh báo</th><th>Gửi từ mức</th>${chans.length ? '<th>Kênh</th>' : ''}</tr></thead>
      ${groups.map(([name, list], i) => `<tbody data-set-group${phone || i ? ' class="al-closed"' : ''}><tr class="set-group-row"><th colspan="4" scope="rowgroup"><button class="al-fold" type="button" data-al-fold aria-expanded="${!phone && !i}">${esc(name)} <span class="muted-sub" data-set-count>${list.filter(r => r.enabled).length} / ${list.length} đang bật</span></button> ${setGroupButtons(name)} ${groupLevel(name)}</th></tr>
        ${list.map(row).join('')}</tbody>`).join('')}</table></div>
    ${chans.length ? `<p class="muted-sub">“Mọi kênh” gồm cả kênh thêm sau này. Chọn từng kênh thì chỉ gửi tới kênh đó.</p>` : ''}
    <p class="muted-sub">Capacity / Backup luôn gửi khi chạm mốc 90\u00a0% (quyết định chung), cộng thêm theo mức chọn ở đây. Mỗi cảnh báo gửi một lần cho đến khi hết, kèm tin “Đã hết”.</p>
    <div class="feature-row">
      <div><div class="feature-name" id="alQuietLbl">Giờ im lặng</div><div class="feature-desc">Trong khung giờ này (giờ Việt Nam) chỉ gửi VƯỢT NGƯỠNG; các tin khác gửi khi hết giờ im lặng.</div></div>
      <label class="set-check"><input type="checkbox" id="alQuietOn" aria-labelledby="alQuietLbl"${cfg.quiet.enabled ? ' checked' : ''}></label>
    </div>
    <div class="form-grid-aligned alert-quiet">
      <label class="field"><span>Bắt đầu</span><input ${UI_TIME_ATTRS} id="alQuietStart" value="${esc(cfg.quiet.start)}"></label>
      <label class="field"><span>Kết thúc</span><input ${UI_TIME_ATTRS} id="alQuietEnd" value="${esc(cfg.quiet.end)}"></label>
    </div>
    ${setSaveBar('btnAlertSave', 'Lưu quy tắc', 'alertMsg', '', `<span class="muted-sub">${cfg.quiet.activeNow ? 'Đang trong giờ im lặng.' : ''}</span>`)}`;
  setListWire(mount);
  mount.onchange = (e) => {
    setGroupCount(e.target);
    const any = e.target.closest('.alert-chans')?.querySelector('[data-al-any]');
    if (any) {      // "Mọi kênh" and the single channels exclude each other; nothing ticked = every channel
      const one = [...any.closest('.alert-chans').querySelectorAll('[data-al-chan]')];
      if (e.target === any && any.checked) one.forEach(c => { c.checked = false; uiPanelEdits[uiBoxChanged(c) ? 'add' : 'delete'](c); });
      any.checked = !one.some(c => c.checked);
      uiPanelEdits[uiBoxChanged(any) ? 'add' : 'delete'](any);
      uiPanelMark(mount.closest('[data-guard]'));
    }
    const g = e.target.closest('[data-al-group-level]');
    if (!g || !g.value) return;
    g.closest('tbody').querySelectorAll('[data-al-level]').forEach(s => { s.value = g.value; uiPanelEdits[uiBoxChanged(s) ? 'add' : 'delete'](s); });
    g.value = '';
    uiPanelMark(mount.closest('[data-guard]'));
  };
  const quiet = () => ['#alQuietStart', '#alQuietEnd'].forEach(id => { $(id).disabled = !$('#alQuietOn').checked; });
  $('#alQuietOn').onchange = quiet;
  quiet();
  const smtpBtn = $('#alertVerdict [data-al-smtp]');
  if (smtpBtn) smtpBtn.onclick = () => { $('#alertChannelsPanel').open = true; $('#spSmtpMount').scrollIntoView({ block: 'center' }); $('#spSmtpMount').querySelector('input, button')?.focus({ preventScroll: true }); };
  const addChan = $('#alertVerdict [data-al-add-chan]');
  if (addChan) addChan.onclick = () => {
    const panel = $('#alertChannelsPanel');
    panel.open = true;
    panel.scrollIntoView({ block: 'start' });
    panel.querySelector('[data-ch-add]')?.focus({ preventScroll: true });
  };
  setIdleSave($('#btnAlertSave'));
  $('#btnAlertSave').onclick = async () => {
    if (!setListValid(mount)) return;
    const rules = $$('[data-al-row]').map(tr => ({ source: tr.dataset.alRow, enabled: tr.querySelector('[data-al-on]').checked,
      minLevel: tr.querySelector('[data-al-level]').value, channels: $$(`[data-al-chan="${tr.dataset.alRow}"]:checked`).map(c => c.value) }));
    const body = { rules, quiet: $('#alQuietOn').checked ? { enabled: true, start: $('#alQuietStart').value, end: $('#alQuietEnd').value } : { enabled: false, start: cfg.quiet.start, end: cfg.quiet.end } };
    try { await api.infra.putAlertRules({ body }); Object.assign(cfg.quiet, body.quiet); uiSetStatus($('#alertMsg'), `Đã lưu: ${rules.filter(r => r.enabled).length} / ${rules.length} nguồn gửi cảnh báo. Áp dụng từ lượt kiểm tra kế tiếp.`, 'ok'); }
    catch (err) { if (!uiFieldError(mount, err)) uiSetStatus($('#alertMsg'), err.message, 'error'); }
  };
}

/* ---------- Cài đặt → Cảnh báo → Phát hiện bất thường (admin, anomaly.py) ---------- */
async function renderAnomalySettings() {
  const mount = $('#anomalyMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa độ nhạy.'); return; }
  mount.innerHTML = uiLoading();
  const draw = (c) => {
    const p = c.preview;
    const rows = c.options.filter(o => p.counts[o.key]).map(o => `<tr><td><b>${esc(o.label)}</b></td>
      <td class="num">${uiNumber(p.counts[o.key].total)}</td><td class="num">${uiNumber(p.counts[o.key].bad)}</td>
      <td class="wrap">${uiNumber(o.floorGb)} GB và ${uiNumber(o.floorPct)}\u00a0% dung lượng; backup gấp ${uiNumber(o.ratio)} lần</td></tr>`).join('');
    const ex = p.examples.map(e => `<tr><td class="wrap"><b>${esc(e.name)}</b><span class="muted-sub">${esc(e.kind)}</span></td><td>${esc(e.day)}</td>
      <td class="num">${uiNumber(e.gb)}</td><td class="num">${uiNumber(e.usualGb)}</td><td>${uiLevelPill(e.level)}</td></tr>`).join('');
    const state = c.sensitivity === 'off' ? 'Đang tắt: không quét, không có mục ở Inbox.'
      : c.scannedAt ? `Quét lúc ${uiDateTime(c.scannedAt)}: ${uiNumber(c.active)} mục đang mở.` : 'Chưa quét; chạy ở lượt đồng bộ tới.';
    mount.innerHTML = `
      <div class="form-grid-aligned">
        ${uiSelectField('anSens', 'Độ nhạy', c.options.map(o => `<option value="${esc(o.key)}"${o.key === c.sensitivity ? ' selected' : ''}>${esc(o.label)}</option>`).join(''))}
      </div>
      ${setSaveBar('anSave', 'Lưu và quét', 'anMsg', '', `<span class="muted-sub">${esc(state)}</span>`)}
      <p class="muted-sub">Thử trên ${uiNumber(p.days)} ngày qua: ${uiNumber(p.ready)} / ${uiNumber(p.objects)} đối tượng đủ dữ liệu để so. Tính lúc ${uiDateTime(p.at)}.</p>
      <div class="table-scroll table-scroll-flat"><table class="data-table"><caption class="sr-only">Số cảnh báo thử theo độ nhạy</caption>
        <thead><tr><th>Độ nhạy</th><th class="num">Số cảnh báo</th><th class="num">Mức CẢNH BÁO</th><th>Tăng ít nhất</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${ex ? `<div class="table-scroll table-scroll-flat"><table class="data-table"><caption class="sr-only">Ví dụ ở độ nhạy Vừa</caption>
        <thead><tr><th>Ví dụ ở độ nhạy Vừa</th><th>Ngày</th><th class="num">Tăng / ghi (GB)</th><th class="num">Thường lệ (GB)</th><th>Mức</th></tr></thead><tbody>${ex}</tbody></table></div>`
    : uiEmpty(p.ready ? 'Độ nhạy Vừa không có cảnh báo nào trong thời gian này.' : 'Chưa đủ lịch sử: cần ít nhất 14 ngày dung lượng hoặc 10 đêm backup.')}
      <p class="muted-sub">Mỗi ngày tính từ 12:00 trưa đến 12:00 trưa hôm sau. Gửi ra kênh: bật dòng “Bất thường” ở bảng trên.</p>`;
    setIdleSave($('#anSave'));
    $('#anSave').onclick = async () => {
      const btn = $('#anSave');
      btn.disabled = true;
      uiSetStatus($('#anMsg'), 'Đang lưu…');
      try {
        draw(await api.infra.putAnomalySettings({ body: { sensitivity: $('#anSens').value } }));
        uiSetStatus($('#anMsg'), 'Đã lưu.', 'ok');
      } catch (err) { btn.disabled = false; uiSetStatus($('#anMsg'), err.message, 'error'); }
    };
  };
  try { draw(await api.infra.getAnomalySettings()); } catch (err) { mount.innerHTML = uiError(err.message); }
}
