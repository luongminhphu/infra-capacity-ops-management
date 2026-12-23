/* =========================================================
   Super app SA3 — thẻ đối tượng (Host / VM) and global search
   (Ctrl + K command palette). docs/design/super-app.md §2.3–2.4.
   ========================================================= */

/* ---------------------------------------------------------------- entity page (#/entity?type=host|vm|server|datastore&name=…&vc=…&id=…) */
const EN_TYPES = ['host', 'vm', 'server', 'datastore', 'ci', 'cluster'];
function entityParams() {
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  const type = EN_TYPES.includes(q.get('type')) ? q.get('type') : 'host';
  return { type, name: q.get('name') || '', vc: q.get('vc') || '', id: q.get('id') || '', tab: q.get('tab') || '' };
}

function entityFetch(p) {
  if (p.type === 'server') return api.entities.serverCard(p.name);
  if (p.type === 'datastore') return api.entities.datastoreCard(p.id);
  if (p.type === 'ci') return api.cmdb.ciDetail(p.id);
  return api.entities[`${p.type}Card`]({ query: { name: p.name, vcenter: p.vc } });
}

const enPct = (v) => (v === null || v === undefined) ? '—' : `${fmtNum(v, 1)} %`;   // one decimal, as on Capacity (MASTER §1.5)
const enVal = (v, suffix = '') => (v === null || v === undefined || v === '') ? '—' : `${typeof v === 'number' ? uiNumber(v, 2) : esc(v)}${suffix}`;   // numbers vi-VN, ≤ 2 decimals
const enOsName = (os) => { const l = os.label || '', v = os.version || ''; return [v.toLowerCase().startsWith(l.toLowerCase()) ? '' : l, v, os.edition || ''].filter(Boolean).map(esc).join(' ') || '—'; };
/* Thẻ VM: host Zabbix khớp (d.zabbix, đọc đúng các host đã ghép). Trạng thái interface "không rõ" (chỉ agent chủ động) không tô đỏ. */
const ZBX_AVAIL = { ok: () => `${uiPill('ok', 'AN TOÀN')} kết nối tốt`, bad: () => `${uiPill('bad', 'CẢNH BÁO')} mất kết nối`, unknown: () => uiTag('không rõ') };
/* Partitions of the guest OS (Zabbix pused): a reading older than a day carries no level. */
function zbxDisksHtml(z) {
  const rows = (z.disks || []).map(d => `<tr><td>${esc(d.fs)}</td><td class="num">${enPct(d.usedPct)}</td>
    <td class="num">${enVal(d.totalGB, ' GB')}</td><td class="num">${d.daysToFull == null ? UI_DASH : '~' + uiNumber(d.daysToFull, 0) + ' ngày'}</td>
    <td>${d.stale ? uiTag('số đo cũ') : d.level ? uiLevelPill(d.level) : UI_DASH}</td></tr>`).join('');
  const ram = z.memory && z.memory.usedPct != null ? `<p class="muted-sub">RAM dùng ${uiNumber(z.memory.usedPct, 1)} %${z.memory.peakPct == null ? '' : ` · đỉnh 30 ngày ${uiNumber(z.memory.peakPct, 1)} %`}</p>` : '';
  return (rows ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Phân vùng</th><th class="num">Đã dùng</th><th class="num">Dung lượng</th><th class="num">Đầy sau</th><th>Mức</th></tr></thead><tbody>${rows}</tbody></table></div>` : '') + ram;
}
function zbxVmHtml(z) {
  if (!z) return '';
  const hosts = z.hosts.map(h => enDl([['Host', esc(h.name && h.name !== h.host ? `${h.name} (${h.host})` : h.host || h.name || '—')],
    ['Giám sát', h.enabled ? 'Bật' : 'Tắt'], ['Bảo trì', h.maintenance ? 'Đang bảo trì' : 'Không'],
    ['Discovery vCenter', h.discovered ? 'Có' : 'Không'], ['Interface', (ZBX_AVAIL[h.available] || ZBX_AVAIL.unknown)()]])).join('');
  return `<section class="panel">${hosts}${zbxDisksHtml(z)}<p class="muted-sub">Ghép theo ${esc(epBy(z.matchedBy) || '—')}${z.confidence === 'medium' ? ' ' + uiTag('tin cậy vừa') : ''}</p></section>`;
}

const enDl = (pairs) => `<dl class="sp-dl en-dl">${pairs.map(([l, v]) => `<div class="sp-dl-item"><dt>${esc(l)}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
const EN_SEV = { critical: ['crit', 'VƯỢT NGƯỠNG', 'Nghiêm trọng'], warning: ['warn', 'THEO DÕI'], info: ['na', 'Thông tin'] };

async function renderEntityView() {
  const mount = $('#entityMount');
  if (!mount) return;
  let p = entityParams();
  let hash0 = location.hash;                   // the user may leave while we await: never write into / re-route another page
  if (['datastore', 'ci'].includes(p.type) ? !/^\d+$/.test(p.id) : !p.name) { mount.innerHTML = uiEmpty('Chưa chọn đối tượng — tìm bằng Ctrl + K.'); return; }
  mount.innerHTML = uiNote('Đang tải…');
  mount.dataset.enCi = '';                       // enTimeline of the previous card must not draw into this one
  let d;
  try {
    if (p.type === 'cluster') {                    // name + vCenter → the registry card of that cluster (with its health score)
      const r = await api.entities.clusterCi({ query: { name: p.name, vcenter: p.vc } });
      if (location.hash !== hash0) return;
      p = { ...p, type: 'ci', id: String(r.id) };
      uiReplaceHash(`#/entity?type=ci&id=${r.id}`);
      hash0 = location.hash;
    }
    d = await entityFetch(p);
    if (location.hash !== hash0) return;
    if (p.type === 'ci') {
      const full = await enFullCard(d);               // an active VM / host / server / datastore: show its full card, not the registry entry
      if (location.hash !== hash0) return;
      if (full) { p = full.p; d = full.d; uiReplaceHash(uiEntityHref(p.type, p.name, p.vc, p.type === 'datastore' ? p.id : '') + (p.tab ? `&tab=${encodeURIComponent(p.tab)}` : '')); }
    }
    if (p.type === 'ci') {             // generic CI card: registry entry + its downstream impact
      const imp = await api.cmdb.ciImpact(p.id, { query: { direction: 'down' } });
      if (location.hash !== hash0) return;
      d.ci = { id: d.id, keys: d.keys, links: d.links, linksTruncated: d.linksTruncated, impact: imp };
    }
  }
  catch (err) {        // a stale link (Discord, email, PDF): say so and offer the two ways on
    if (location.hash !== hash0) return;
    mount.innerHTML = `<section class="panel">${uiError(err.message, '', `<button class="btn btn-secondary btn-sm" type="button" data-en-find><i data-lucide="search"></i>Tìm đối tượng (Ctrl K)</button>
      <a class="btn btn-ghost btn-sm" href="#/assets">Về Kiểm kê</a>`, 'Không tìm thấy đối tượng', 'missing')}</section>`;
    const f = mount.querySelector('[data-en-find]');
    if (f) f.onclick = () => openPalette();
    refreshIcons();
    return;
  }
  // the card title and breadcrumb already name the object: the top bar names its kind (no name 3× above the fold)
  $('#pageTitle').textContent = d.name;
  const eb = $('#pageGroup');
  const from = enFrom || { href: '#/assets', label: 'Kiểm kê', entry: 'assets' };
  if (eb) { eb.textContent = from.label; eb.hidden = false; }
  document.title = `${d.name} — Infra Capacity Ops Management`;
  // The card has no menu entry of its own: an arrow goes back to where the user came from; the menu marks that entry.
  const backBtn = `<button class="btn btn-ghost btn-sm en-back" type="button" data-en-back aria-label="${esc(`Quay lại ${from.label}`)}"><i data-lucide="arrow-left"></i></button>`;
  mount.enAreas = null;
  mount.innerHTML = p.type === 'vm' ? enVmCardHtml(mount, d, p.tab, backBtn)
    : `<div class="en-back-row">${backBtn}</div>` + enVerdict(mount, d)
      + { host: entityHostHtml, server: entityServerHtml, datastore: entityDatastoreHtml, ci: entityCiHtml }[p.type](d)
      + enCiHtml(d.ci, { host: 'hosted_on:in', datastore: 'stored_on:in' }[p.type], enOutageTarget(p, d));   // the card already lists these VMs in a table
  navMarkEntry(from.entry);
  const back = mount.querySelector('[data-en-back]');
  if (back) back.onclick = () => { if (history.length > 1) history.back(); else location.hash = from.href; };
  refreshIcons();
  enRecent(p, d);
  xcBindActions(mount, () => renderEntityView());   // Đối soát: Bỏ qua… / Đã xử lý
  if (!mount.enAreas) enTabs(mount, p.tab || 'overview');
  enGraphBind(mount);
  mount.enD = d;                                   // late answers (enVerdictAdd) only apply to the card still shown
  const ciId = d.ci && d.ci.id;
  if (p.type === 'ci' && d.type === 'cluster') {
    // one level for the cluster: the worse of its events and its health score, both named on the sub-line
    hsIntoEntity(mount, { ci: d.id }).then(x => {
      if (!x) return;
      enVerdictAdd(mount, d, { key: 'score', lv: x.level, text: `Điểm sức khoẻ ${uiNumber(x.score, 1)}/100 ${uiLevelWord(x.level)}`,
        sub: `Điểm sức khoẻ: ${uiNumber(x.score, 1)}/100 ${uiLevelWord(x.level)}` });
    });
  }
  if (ciId && typeof incEventsHtml === 'function') enTimeline(mount, d, ciId);
  if (mount.enAreas && mount.enJump && mount.enJump !== 'events') enJumpTo(mount);      // Sự kiện: once its late row is in
}

/* The card just opened goes first in "Vừa mở" of Ctrl K (pref recentEntity, routers/home.py checks its shape). */
const RECENT_ENTITY_MAX = 8;
function enRecent(p, d) {
  if (!d.name) return;
  const vc = d.vcenterKey || p.vc || '', id = Number(d.id || p.id) || null;
  const x = { type: p.type, name: String(d.name).slice(0, 120), vc, id: ['ci', 'datastore'].includes(p.type) ? id : null, kind: d.type || p.type,
    sub: [p.type === 'vm' && (d.ips || [])[0], vc].filter(Boolean).join(' · ').slice(0, 80) };
  const same = (y) => y.type === x.type && y.name === x.name && y.vc === x.vc && y.id === x.id;
  const old = uiPrefList('recentEntity');
  if (!old.length || !same(old[0])) uiSetPref('recentEntity', JSON.stringify([x, ...old.filter(y => !same(y))].slice(0, RECENT_ENTITY_MAX)));
}

/* L1: the full card of an active CI (retired CI or a failed load keep the registry card). */
async function enFullCard(ci) {
  const vc = (ci.attrs || {}).vcenterKey || '';
  const kind = { vm: 'vm', hypervisor_host: 'host', physical_server: 'server', datastore: 'datastore' }[ci.type];
  if (ci.status !== 'active' || !kind || (['vm', 'host'].includes(kind) && !vc)) return null;
  const q = { type: kind, name: ci.name, vc, id: String(ci.id), tab: entityParams().tab };
  try { return { p: q, d: await entityFetch(q) }; } catch (err) { return null; }
}

/* L10: the page the user came from names the card's breadcrumb and lights its menu entry. */
let enFrom = null;
window.addEventListener('ico:navigated', (e) => {
  const mount = $('#entityMount');
  if (mount) mount.enOpen = null;                // a new visit, also to the same VM (enVmCardHtml)
  const old = /** @type {CustomEvent} */ (e).detail.from || '';
  const m = /^#\/([a-z0-9/-]+)/.exec(old);
  if (!m) return;
  const raw = m[1].replace(/\/+$/, ''), id = PATH_PAGE[raw] || PATH_ALIASES[raw] || (NAV_ITEMS[raw] ? raw : null);
  const route = id && id !== 'entity' && PAGE_ROUTE[id];
  if (route) enFrom = { href: old, label: route.entry.label, entry: route.entry.key };
});

/* Event timeline (G5) + change log (G6) of this CI; a failed load shows an error with a retry. On the VM card both go
   into the "Sự kiện & thay đổi" area; the other cards get two panels. */
function enTimeline(mount, d, ciId) {
  mount.dataset.enCi = String(ciId);
  const vm = !!mount.enAreas;
  const gone = () => mount.dataset.enCi !== String(ciId) || (vm && mount.enD !== d);   // the user moved on, or the card was redrawn
  const fail = (err) => {
    if (gone()) return;
    if (vm) {
      enAreaUpdate(mount, { key: 'events', state: 'error', tag: 'chưa tải được', text: esc(`Chưa tải được${err.message ? `: ${err.message}` : ''}`),
        action: '<button class="btn btn-secondary btn-sm" type="button" data-en-retry>Thử lại</button>' });
      mount.querySelector('.en-area[data-en-key="events"] [data-en-retry]').onclick = () => {
        enAreaUpdate(mount, enEventsLoading());
        enTimeline(mount, d, ciId);
      };
      return;
    }
    const sec = document.createElement('section');
    sec.className = 'panel'; sec.id = 'enTimelineErr';
    sec.innerHTML = `<div class="panel-title" role="heading" aria-level="2">Timeline sự kiện</div>${uiError(err.message || '', 'data-en-retry', '', 'Không tải được timeline và thay đổi')}`;
    const old = mount.querySelector('#enTimelineErr');
    if (old) old.remove();
    mount.appendChild(sec);
    sec.querySelector('[data-en-retry]').onclick = () => { sec.remove(); enTimeline(mount, d, ciId); };
    delete mount.dataset.wantTab;
    enTabs(mount);
  };
  Promise.all([api.cmdb.ciTimeline(ciId), api.cmdb.ciChanges(ciId)]).then(([t, c]) => {
    if (gone()) return;
    const part = enEventsPart(t, d.name);
    const panels = `<section class="panel" id="enTimeline"><div class="panel-title" role="heading" aria-level="2">Timeline sự kiện</div>
      <p class="panel-sub">Lịch sử mở / nặng hơn / hết của sự kiện, gồm cả sự kiện đã đóng, và lần đặt / dời / gỡ thiết bị khỏi tủ. Số "đang mở" ở ${vm ? 'hàng này' : 'tiêu đề thẻ'} chỉ đếm sự kiện còn mở. Mỗi điểm là sự kiện / thay đổi trong cùng giờ; hình theo mức; bấm điểm để mở.</p>
      ${uiTimelineHtml({ table: incEventsHtml(t.items, true) })}</section>
      <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Thay đổi gần đây</div>
        <div class="panel-toolbar"><a class="btn btn-secondary btn-sm" href="${esc(homeLink('changes', `q=${encodeURIComponent(d.name)}&days=90`))}">Nhật ký thay đổi</a></div></div>${chgListHtml(c.items)}</section>`;
    if (vm) {
      enAreaUpdate(mount, { key: 'events', lv: part.lv, open: t.openCount, body: panels,
        text: t.openWorst ? esc(`${fmtInt(t.openCount)} sự kiện đang mở, nặng nhất: ${part.top}`) : 'Không có sự kiện đang mở' });
    } else {
      const head = mount.querySelector('.panel .panel-title');
      enVerdictAdd(mount, d, part);
      if (head && t.openWorst && d.type !== 'cluster') head.insertAdjacentHTML('beforeend', ` <button class="en-open link-plain" type="button" data-en-timeline><span class="muted-sub">Sự kiện</span>${uiLevelPill(t.openWorst)}<span class="muted-sub">${esc(fmtInt(t.openCount))} sự kiện đang mở</span></button>`);
      mount.insertAdjacentHTML('beforeend', panels);
    }
    const tl = mount.querySelector('#enTimeline');
    if (tl) {
      uiTimelineDraw(tl, ['Sự cố', 'Thay đổi', 'Cảnh báo / sự kiện'], [
        ...t.items.map(e => incEventPoint(e, e.incidentId ? 0 : e.source === 'dcim' ? 1 : 2)), ...c.items.filter(x => x.at).map(x => incChangePoint(x, 1))].filter(x => x.t));
    }
    const jump = mount.querySelector('[data-en-timeline]');
    if (jump) jump.onclick = () => { enTabs(mount, 'events'); const el = document.getElementById('enTimeline'); if (el) el.scrollIntoView({ block: 'start' }); };
    if (!vm) enTabs(mount);
    refreshIcons();
  }, fail).catch(err => { if (vm) fail(err); throw err; });   // a render error is a bug: still reported; only the VM row says so (Thử lại on the other cards would add the header button twice)
}

/* A long card in 4 tabs (Tổng quan · Sự kiện & thay đổi · Cấu hình & tuân thủ · Kiểm kê), by panel heading in one table.
   Sections added later (timeline, health score) take their tab through the same call; an unknown heading stays in Tổng quan. */
const EN_TABS = [['overview', 'Tổng quan'], ['events', 'Sự kiện & thay đổi'], ['config', 'Cấu hình & tuân thủ'], ['inventory', 'Tài sản & liên kết']];
const EN_TAB_OF = [[/^(Timeline|Thay đổi)/, 'events'], [/^(Cấu hình|Phát hiện tuân thủ|Dell OME)/, 'config'],
  [/^(VM trên|Liên kết|Bảo hành|Thiết bị|Host ảo hoá|Host trong|Volume)/, 'inventory']];
function enTabs(mount, tab) {
  if (tab && !EN_TABS.some(([k]) => k === tab)) tab = undefined;
  const secs = [...mount.querySelectorAll(':scope > section')];
  secs.forEach(sec => {
    const h = sec.querySelector('.panel-title');
    const t = h ? (EN_TAB_OF.find(([re]) => re.test(h.textContent.trim())) || [])[1] : '';
    sec.dataset.enTab = sec.dataset.enTab || t || 'overview';      // a section may declare its tab (data-en-tab)
  });
  const used = EN_TABS.filter(([k]) => secs.some(s2 => s2.dataset.enTab === k));
  const old = mount.querySelector('.en-tabs');
  if (old) old.remove();
  if (used.length < 2) { if (tab === 'overview') delete mount.dataset.wantTab; else if (tab) mount.dataset.wantTab = tab; delete mount.dataset.tab; secs.forEach(sec => { sec.hidden = false; }); return; }
  // a tab asked for before its sections load (shared link to Sự kiện: the timeline comes later) waits in wantTab
  const has = (k) => used.some(([x]) => x === k), want = tab || mount.dataset.wantTab || mount.dataset.tab;
  const cur = has(want) ? want : 'overview';
  if (has(want)) delete mount.dataset.wantTab; else if (tab) mount.dataset.wantTab = tab;
  mount.dataset.tab = cur;
  secs.forEach(sec => { sec.hidden = sec.dataset.enTab !== cur; });
  const n = (k) => secs.filter(s2 => s2.dataset.enTab === k).length;
  const bar = `<div class="sim-tabbar en-tabs" role="tablist" aria-label="Phần của thẻ">${used.map(([k, t]) => `<button class="sim-tab${k === cur ? ' active' : ''}" type="button" role="tab"
      aria-selected="${k === cur}" tabindex="${k === cur ? 0 : -1}" data-en-tab-btn="${k}">${esc(t)}<span class="sr-only">, ${n(k)} mục</span></button>`).join('')}</div>`;
  (mount.querySelector('#enVerdict') || mount.querySelector('.en-back-row')).insertAdjacentHTML('afterend', bar);
  const tl = mount.querySelector('.en-tabs');
  tl.onclick = (e) => { const b = e.target.closest('[data-en-tab-btn]'); if (b) enTabs(mount, b.dataset.enTabBtn); };
  // the open tab lives in the URL: a reload or a shared link lands on the same tab (replaceState: no re-render)
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (cur !== 'overview') q.set('tab', cur); else if (!mount.dataset.wantTab) q.delete('tab');
  uiReplaceHash(`${location.hash.split('?')[0]}?${q}`);
  tl.onkeydown = (e) => {        // ARIA tabs: ← → Home End move and select, focus follows
    const keys = used.map(([k]) => k), i = keys.indexOf(mount.dataset.tab);
    const next = { ArrowRight: keys[(i + 1) % keys.length], ArrowLeft: keys[(i - 1 + keys.length) % keys.length], Home: keys[0], End: keys[keys.length - 1] }[e.key];
    if (!next) return;
    e.preventDefault();
    enTabs(mount, next);
    const b = mount.querySelector(`[data-en-tab-btn="${next}"]`);
    if (b) b.focus();
  };
}

/* Conclusion of every card (MASTER §1.2): one level = the worst of the parts the card already shows (capacity, datastore, Dell OME,
   contention, config, health score, open events), one sentence naming what pulls it down. No part → no band (DC4).
   Parts come from the backend's own levels; the timeline / health score answer later and call enVerdictAdd. */
const enCap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
function enSyncParts(d) {
  const out = [], vc = d.vcenterKey || 'import';
  if (d.type === 'host' && d.capacity && d.capacity.overall) {
    const c = d.capacity.overall;
    out.push({ lv: c.cls, text: `Capacity ${String(c.text || '').toLowerCase()}: CPU ${fmtNum(d.capacity.cpuPct || 0, 0)} %, RAM ${fmtNum(d.capacity.ramPct || 0, 0)} % của ngưỡng`, meta: `Host · ${vc}` });
  }
  if (d.type === 'datastore' && d.level) out.push({ lv: d.level, text: `Datastore ${uiLevelWord(d.level)}: ${(d.levelReasons || [])[0] || `đã dùng ${fmtNum(d.capacity.usedPct || 0, 1)} %`}`, meta: `Datastore · ${vc}` });
  if (d.type === 'server' && d.ome && d.ome.level) out.push({ lv: d.ome.level, text: `Dell OME ${uiLevelWord(d.ome.level)}${(d.ome.reasons || [])[0] ? `: ${d.ome.reasons[0]}` : ''}`, meta: 'Máy chủ vật lý' });
  if (d.type === 'vm') out.push(...enVmParts(d));
  if (d.contention && d.contention.level) out.push({ key: 'contention', lv: d.contention.level, text: `Nghẽn tài nguyên ${uiLevelWord(d.contention.level)}${(d.contention.reasons || [])[0] ? `: ${d.contention.reasons[0]}` : ''}` });
  const cfg = (d.cfgFindings || []).filter(f => !f.exception);
  if (cfg.length) out.push({ key: 'config', lv: uiWorst(...cfg.map(f => f.level)), text: `${fmtInt(cfg.length)} quy tắc cấu hình chưa đạt` });
  return out;
}
const enAgentsIn = (a, state) => (a && a.cells ? a.cols.filter(c => (a.cells[c.code] || {}).state === state).map(c => c.label) : []);
const enFindingLv = (f) => f.level || (EN_SEV[f.severity] || ['na'])[0];
/* Levels of the VM areas (enVmAreas), worst of each key wins; why = the reason shown when that level is not AN TOÀN. "Not applicable" marks add nothing. */
function enVmParts(d) {
  const out = [], add = (key, lv, why = '') => { if (lv && lv !== 'na') out.push({ key, lv, why }); };
  const b = d.backup, cv = b && EN_COVER[b.coverage], cl = b && b.client;
  if (cv || cl) {
    const st = cl && ['ok', 'warn', 'crit'].includes(cl.status) ? cl.status : '', worse = st && (!cv || uiWorst(cv[0], st) !== cv[0]);
    add('backup', worse ? st : cv && cv[0], worse ? cl.statusLabel || '' : cv ? cv[2].toLowerCase() : '');
  }
  ['missing', 'stale', 'ok'].forEach(s => { if (enAgentsIn(d.agents, s).length) add('agents', CMP_CELL[s][2]); });
  const s = d.ci && d.ci.sophos;
  if (s) add('sophos', epLevel(s));
  const z = d.zabbix;
  if (z) {
    if (z.hosts.some(h => h.available === 'bad')) add('zabbix', 'bad', 'interface lỗi');
    else if (z.monitored) add('zabbix', 'ok');
    const disks = (z.disks || []).filter(x => x.level && !x.stale), lv = disks.length ? uiWorst(...disks.map(x => x.level)) : '';
    if (lv && lv !== 'ok') { const x = disks.find(y => y.level === lv); add('zabbix', lv, `phân vùng ${x.fs} đã dùng ${enPct(x.usedPct)}`); }
  }
  (d.findings || []).forEach(f => add('config', enFindingLv(f)));
  return out;
}
function enVerdict(mount, d) {
  const parts = mount.enParts = enSyncParts(d);
  return `<div id="enVerdict">${enVerdictHtml(d, parts)}</div>`;
}
function enVerdictHtml(d, parts) {
  const real = parts.filter(p => p.lv);
  if (!real.length || real.every(p => p.key === 'events' && p.lv === 'ok')) return '';   // "no open events" alone is not a conclusion
  const level = uiWorst(...real.map(p => p.lv)), pulled = real.filter(p => p.lv === level);
  const meta = (parts.find(p => p.meta) || {}).meta || { server: 'Máy chủ vật lý', datastore: 'Datastore', cluster: 'Cluster' }[d.type] || 'Đối tượng';
  const sub = ['events', 'score'].map(k => (parts.find(p => p.key === k) || {}).sub).filter(Boolean).join(' · ');
  const rest = d.type === 'cluster' ? [] : real.filter(p => p.lv !== level).map(p => p.text);
  const sentence = `${enCap(pulled.map(p => p.text).join('; '))}.`;
  return uiVerdict(level, meta, sentence, [...(level === 'ok' ? [] : rest), ...(d.type === 'cluster' && sub ? [sub] : [])].map(enCap), `Kết luận ${meta.split(' · ')[0].toLowerCase()}`);
}
/* Add a late answer (open events, health score) and redraw the band; the band is created under the back arrow when the card had none. */
function enVerdictAdd(mount, d, part) {
  if (mount.enD !== d) return;
  const parts = (mount.enParts || []).filter(p => p.key !== part.key).concat(part);
  mount.enParts = parts;
  let box = mount.querySelector('#enVerdict');
  if (!box) {
    const cr = mount.querySelector('.en-back-row');
    if (!cr) return;
    cr.insertAdjacentHTML('afterend', '<div id="enVerdict"></div>');
    box = mount.querySelector('#enVerdict');
  }
  box.innerHTML = enVerdictHtml(d, parts);
}
function enEventsPart(t, name) {
  let top = homeCleanTitle(t.openTitle);
  top = top.replace(new RegExp(`^(VM )?${String(name).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}: `, 'i'), '');      // the card title already says whose event it is
  return { key: 'events', lv: t.openWorst || 'ok', top, text: t.openWorst ? `${fmtInt(t.openCount)} sự kiện đang mở, mức cao nhất ${uiLevelWord(t.openWorst)}: ${top} (tab Sự kiện)` : 'không có sự kiện đang mở',
    sub: `Sự kiện: ${t.openWorst ? uiLevelWord(t.openWorst) : 'không có sự kiện đang mở'}` };
}

function enFindings(fs) {
  if (!fs.length) return '<p class="qt-ok">Không có phát hiện tuân thủ.</p>';
  return `<ul class="home-list">${fs.map(f => `<li class="home-item"><div class="home-item-main">${f.level ? uiLevelPill(f.level) : uiPill(...(EN_SEV[f.severity] || ['na', f.severity]))}
    <b>${esc(f.typeLabel)}</b> <span class="muted-sub sr-inline mono">${esc(f.code || '')}</span>
    <p class="home-item-detail">${esc(f.metric || '')} — ${esc(f.recommendation || '')}</p></div></li>`).join('')}</ul>`;
}

function entityHostHtml(d) {
  const hw = d.hardware, c = d.capacity, cl = d.clusterStatus;
  const vms = d.vms.map(v => `<tr><td>${uiEntityLink('vm', v.name, d.vcenterKey, false)}</td><td>${uiPower(v.powerOn)}</td>
      <td class="num">${enVal(v.vcpu)}</td><td class="num">${enVal(v.ramGB)}</td><td>${enVal(v.ip)}</td></tr>`).join('');
  const dev = d.devices === null ? '' : `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Bảo hành / hợp đồng (Opex)</div>
      ${d.devices.length ? `<ul class="home-list">${d.devices.map(x => `<li class="home-item"><div class="home-item-main">
        <a class="home-item-title" href="${esc(homeLink('spend-opex', `code=${encodeURIComponent(x.code)}`))}">${esc(x.code)} — ${esc(x.title)}</a>
        <p class="home-item-detail">Serial ${esc(x.serial)} · hết hạn ${esc(spDateSafe(x.endDate))} · ${esc(x.statusLabel)}${x.matchedBy === 'name' ? ' ' + uiTag('ghép theo tên', 'Host không báo serial: ghép theo tên host khai trong Opex') : ''}</p></div></li>`).join('')}</ul>`
        : '<p class="muted-sub">Chưa có khoản Opex nào khai báo thiết bị này (Opex → Thiết bị liên quan → tên host).</p>'}</section>`;
  return `
    <section class="panel"><div class="panel-head"><div>
      <div class="panel-title" role="heading" aria-level="2">Thông tin host ${c.overall ? `<span class="en-open"><span class="muted-sub">Capacity</span>${uiPill(c.overall.cls, c.overall.text)}</span>` : ''}</div>
      <p class="panel-sub">Cluster ${uiEntityLink('cluster', d.cluster, d.vcenterKey)} · ${esc(c.vmCount ?? 0)} VM đang chạy</p></div>
      <div class="panel-toolbar"><a class="btn btn-secondary btn-sm" href="#/health/hosts?host=${esc(encodeURIComponent(d.name))}">Cảm biến host</a>
        <button class="btn btn-secondary btn-sm" type="button" data-nav-link="dashboard">Capacity</button>
        <button class="btn btn-secondary btn-sm" type="button" data-nav-link="lic-hardware">ESXi & phần cứng</button></div></div>
      ${enDl([['CPU dùng (theo ngưỡng)', enPct(c.cpuPct)], ['RAM dùng (theo ngưỡng)', enPct(c.ramPct)], ['vCPU cấp', enVal(c.vcpuUsed)],
              ['RAM cấp (GB)', enVal(c.ramUsedGB)], ['Hãng / model', `${enVal(hw.vendor)} ${hw.model ? esc(hw.model) : ''}`],
              ['CPU', `${enVal(hw.cpuModel)}`], ['Socket × core', `${enVal(hw.cpuSockets)} × ${enVal(hw.cores)}`], ['RAM (GB)', enVal(hw.ramGB)],
              ['ESXi', `${enVal(hw.esxiVersion)} ${hw.esxiBuild ? `(build ${esc(hw.esxiBuild)})` : ''}`], ['Service Tag', d.server ? enServerLink(d.server.serial) : enVal(hw.serial)], ['Kết nối vCenter', enVal(UI_HOST_STATE[hw.status] || hw.status)]])}
    </section>
    ${cl ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Cluster ${esc(cl.name)} ${uiPill(cl.overall.cls, cl.overall.text)}</div>
      ${enDl([['Host', enVal(cl.hosts)], ['VM', enVal(cl.vms)], ['CPU', enPct(cl.cpuPct)], ['RAM', enPct(cl.ramPct)],
              ['HA', cl.ha === true ? 'Bật' : cl.ha === false ? 'Tắt' : '—'], ['DRS', cl.drs === true ? 'Bật' : cl.drs === false ? 'Tắt' : '—']])}</section>` : ''}
    ${enOmeHtml(d.ome)}
    ${enContentionHtml(d.contention)}
    ${enConfigHtml(d.cfgFindings)}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Phát hiện tuân thủ</div>${enFindings(d.findings)}</section>
    ${dev}
    <section class="table-card"><div class="panel-title" role="heading" aria-level="2">VM trên host (${esc(d.vms.length)})</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>VM</th><th>Bật / tắt</th><th class="num">vCPU</th><th class="num">RAM (GB)</th><th>IP</th></tr></thead>
      <tbody>${vms || `<tr><td colspan="5">${uiEmpty('Không có VM.')}</td></tr>`}</tbody></table></div></section>`;
}

const EN_COVER = { protected: ['ok', 'AN TOÀN', 'Có backup'], failing: ['warn', 'THEO DÕI', 'Có job nhưng lỗi'], unprotected: ['crit', 'VƯỢT NGƯỠNG', 'Chưa backup'] };
const enCoverPill = (b) => { const cv = EN_COVER[b.coverage]; return cv ? uiPill(...cv) : uiPill('na', 'Không xác định'); };
const enCoverageHref = (name, vc) => homeLink('bk-coverage', `cq=${encodeURIComponent(name)}&state=all${vc ? `&vc=${encodeURIComponent(vc)}` : ''}`);
const enOwnerRows = (s) => [['Owner', s.ownerEmail ? `${esc(s.ownerName || '')} <span class="mono">${esc(s.ownerEmail)}</span>` : uiTag('Chưa có owner')],
  ...(s.deputyEmail ? [['Owner dự phòng', `${esc(s.deputyName || '')} <span class="mono">${esc(s.deputyEmail)}</span>`]] : [])];

const enIpsHtml = (ips) => ips.length ? `<span class="mono">${ips.map(esc).join('</span>, <span class="mono">')}</span>` : '—';
const enAgentPairs = (a) => a.cols.map(col => { const [, label, tone] = CMP_CELL[(a.cells[col.code] || {}).state] || CMP_CELL.unknown; return `<span class="en-pair">${esc(col.label)} ${uiPill(tone, label)}</span>`; }).join(' ');

/* [label, html] rows of a VM, shared by the Ctrl K preview (d = null, only the search hit) and the VM card. */
function enVmRows(d, hit) {
  const hv = (hit && hit.vm) || {};
  const c = (d && d.config) || null;
  const vc = d ? d.vcenterKey : ((hit && hit.entity) || {}).vcenterKey;
  const ips = d && d.ips ? d.ips : (hv.ips || []);
  const more = !d && hv.ipMore ? ` <span class="muted-sub">+${esc(uiNumber(hv.ipMore))}</span>` : '';
  const host = d ? d.host : hv.host, cluster = d ? d.cluster : hv.cluster;
  const osText = d ? (d.os ? `${enOsName(d.os)}${d.os.overridden ? ' ' + uiTag('ghi đè') : ''}` : '—') : esc(hv.os || '—');
  const ident = [['IP', enIpsHtml(ips) + more], ['Hostname', esc((c ? c.guestHostname : hv.guestHostname) || '—')], ['Hệ điều hành', osText]];
  const sys = d && d.system;
  const resp = sys ? [['Hệ thống', uiSystemLink(sys.id, sys.name)], ...enOwnerRows(sys)] : [['Hệ thống', uiTag('Chưa gán hệ thống')]];
  const inf = d && d.infra, sv = inf && inf.server, ds = inf && inf.datastore, st = ds && ds.storage;
  const where = [['vCenter · cluster', `${esc(vc || '—')} › ${uiEntityLink('cluster', cluster, vc, false)}`],
    ['Host', host ? uiEntityLink('host', host, vc, false) : '—'],
    ...(d ? [['Máy chủ vật lý', sv ? `${enServerLink(sv.serial)}${sv.model ? ' ' + esc(sv.model) : ''}${sv.level ? ' ' + uiLevelPill(sv.level) : ''}` : '—'],
      ['Datastore', ds ? `${uiDsLink(ds.name)}${ds.count > 1 ? ` ${uiTag('datastore chính')} <span class="muted-sub">(+${esc(uiNumber(ds.count - 1))})</span>` : ''}` : '—'],
      ['Volume › mảng', st ? `${enCiLink(st.volumeId, st.volume)} › ${st.array ? enCiLink(st.arrayId, st.array) : '—'}` : '<span class="muted-sub">chưa ghép volume</span>']] : [])];
  return { ident, resp, where };
}

/* Hồ sơ nhanh of the Ctrl K preview. */
function vmQuickHtml(d, hit) {
  const hv = (hit && hit.vm) || {};
  const c = (d && d.config) || null;
  const name = d ? d.name : ((hit && hit.entity) || {}).name;
  const on = c ? c.isPoweredOn : hv.isPoweredOn;
  const num = (v, u) => v === null || v === undefined ? '—' : `${esc(uiNumber(v))} ${u}`;
  const load = '<span class="muted-sub">Đang tải…</span>';
  const r = enVmRows(d, hit);
  const rows = [];
  if (d && featureOn('backup') && d.backup !== null) {
    const b = d.backup;
    rows.push(['Backup', `${enCoverPill(b)}${b.client ? ` <span class="muted-sub">${b.client.lastSuccessAt ? 'thành công ' + esc(spTimeSafe(b.client.lastSuccessAt)) : 'chưa có lần thành công'}</span>` : ''}`]);
  }
  if (d && d.agents) {
    const a = d.agents;
    // "Đạt" here = installed and reporting; the Sophos health level is its own area on the card
    rows.push(['Agent tiêu chuẩn', a.cells ? enAgentPairs(a) : `<span class="muted-sub">${esc(a.note || 'Không áp dụng')}</span>`]);
  }
  const z = d && d.zabbix;
  if (z) {
    const av = z.hosts.some(h => h.available === 'bad') ? 'bad' : z.hosts.length && z.hosts.every(h => h.available === 'ok') ? 'ok' : 'unknown';
    rows.push(['Zabbix', z.monitored ? ZBX_AVAIL[av]() : uiTag('không bật')]);
  }
  const prot = !d ? load : rows.length ? enDl(rows) : '<span class="muted-sub">—</span>';
  const grp = (t, h) => `<div class="vq-grp"><div class="vq-h">${t}</div>${h}</div>`;
  return `<div class="vq">${grp('Định danh', enDl([['VM', `<strong>${esc(name)}</strong> ${on === undefined || on === null ? '' : uiPower(on)}`], ...r.ident,
    ['vCPU · RAM · Disk', `${num(c ? c.vcpu : hv.vcpu, 'vCPU')} · ${num(c ? c.ramGB : hv.ramGB, 'GB')} · ${num(c ? c.diskProvGB : hv.diskProvGB, 'GB')}`]]))}${
    grp('Trách nhiệm', d ? enDl(r.resp) : load)}${grp('Chạy ở đâu', enDl(r.where))}${grp('Bảo vệ', prot)}</div>`;
}

/* ---------- VM card: one page (Cần xử lý · Thông tin · Các phần khác), each area exactly once ---------- */
const EN_AREAS = { events: 'Sự kiện & thay đổi', backup: 'Backup', agents: 'Agent tiêu chuẩn', sophos: 'Sophos', contention: 'Nghẽn tài nguyên',
  zabbix: 'Giám sát Zabbix', config: 'Cấu hình & tuân thủ', itsm: 'Yêu cầu ServiceDesk', impact: 'Tác động & liên kết' };
const EN_TAB_AREA = { events: 'events', config: 'config', inventory: 'impact' };      // ?tab= links of the old tabbed card

const enNavBtn = (page, label) => `<button class="btn btn-secondary btn-sm" type="button" data-nav-link="${page}">${esc(label)}</button>`;
const enNavA = (page, query, label) => `<a class="btn btn-secondary btn-sm" href="${esc(homeLink(page, query))}">${esc(label)}</a>`;
const enEventsLoading = () => ({ key: 'events', state: 'loading', tag: 'đang đọc', text: 'Đang đọc…' });

/* The areas of one VM, in the fixed order. lv = worst of the parts of that key (enSyncParts); no lv → a neutral tag. text / body are HTML. */
function enVmAreas(d) {
  const parts = enSyncParts(d), of = (k) => parts.filter(p => p.key === k);
  const lvOf = (k) => (of(k).length ? uiWorst(...of(k).map(p => p.lv)) : '');
  const bad = (lv) => !!lv && lv !== 'ok';
  const out = [], add = (key, a) => out.push({ key, lv: lvOf(key), ...a });
  if (d.ci && d.ci.id && typeof incEventsHtml === 'function') out.push(enEventsLoading());

  const b = d.backup;
  if (featureOn('backup') && b) {
    const cl = b.client, lv = lvOf('backup');
    const last = cl && cl.lastSuccessAt ? `thành công ${spTimeSafe(cl.lastSuccessAt)}` : 'chưa có lần thành công';
    const why = of('backup').map(p => p.why).join('; ');
    const text = !cl ? 'Chưa khớp client backup nào'
      : bad(lv) ? [enCap(why), last].join(' · ')
        : [enCap(last), cl.rpoHours === null || cl.rpoHours === undefined ? '' : `RPO ${uiNumber(cl.rpoHours)} giờ`, (cl.policies || [])[0]].filter(Boolean).join(' · ');
    const cover = `<a class="btn btn-secondary btn-sm" href="${esc(enCoverageHref(d.name, d.vcenterKey))}">Độ phủ backup VM</a>`;
    add('backup', { tag: 'chưa có dữ liệu', text: esc(text),
      action: cl ? `<button class="btn btn-secondary btn-sm" type="button" data-en-restore="${esc(cl.key)}" data-client="${esc(cl.client)}"><i data-lucide="history"></i>Điểm khôi phục &amp; giả định</button>` : cover,
      body: `<section class="panel">${cl ? enDl([['Client', `<a class="entity-link" href="#/backup/clients?client=${encodeURIComponent(cl.client)}" title="Mở client trong Client &amp; RPO">${esc(cl.client)}</a>${b.matchedBy ? ' ' + uiTag('ghép theo tên', EN_MATCH[b.matchedBy] || '') : ''}`], ['Đánh giá', uiPill(({ ok: 'ok', warn: 'warn', crit: 'crit' })[cl.status] || 'na', cl.statusLabel)],
          ['Độ phủ', enCoverPill(b)], ['Policy', enVal((cl.policies || []).join(', '))], ['Thành công gần nhất', cl.lastSuccessAt ? esc(spTimeSafe(cl.lastSuccessAt)) : '—'],
          ['Đã qua (giờ)', enVal(cl.hoursSinceSuccess)], ['RPO (giờ)', enVal(cl.rpoHours)],
          ['Lỗi liên tiếp', enVal(cl.consecutiveFail)], ['Kết quả lần cuối', enVal(cl.lastStatusText)]]) + `<div class="panel-toolbar">${cover}</div>`
        : '<p class="muted-sub">Không khớp client backup nào (theo tên VM, hostname guest hoặc IP).</p>'}</section>` });
  }

  const a = d.agents;
  if (a) {
    const inState = (s) => enAgentsIn(a, s).join(', ');
    const list = (pairs) => pairs.map(([s, t]) => (inState(s) ? `${t}: ${inState(s)}` : '')).filter(Boolean);
    const okN = enAgentsIn(a, 'ok').length;
    const other = list([['unknown', 'Chưa xác định'], ['exempt', 'Miễn trừ']]);
    const text = !a.cells ? a.note || 'Không áp dụng'
      : bad(lvOf('agents')) ? list([['missing', 'Thiếu'], ['stale', 'Mất liên lạc']]).join(' · ')
        : [okN ? `${fmtInt(okN)} agent đạt` : '', ...other].filter(Boolean).join(' · ') || 'Không agent nào áp dụng';
    add('agents', { tag: a.cells && inState('unknown') ? 'chưa xác định' : 'không áp dụng', text: esc(text),
      action: enNavA('ops-conform', `q=${encodeURIComponent(d.name)}`, 'Agent tiêu chuẩn'),
      body: a.cells ? `<section class="panel"><p>${enAgentPairs(a)}</p></section>` : '' });
  }

  const s = d.ci && d.ci.sophos;
  if (s) {
    add('sophos', { text: esc(bad(lvOf('sophos')) ? [`Sức khoẻ: ${EP_HEALTH[s.health] || s.health || 'Chưa rõ'}`, s.tamper === false ? 'chống gỡ agent tắt' : ''].filter(Boolean).join(' · ')
      : `Endpoint khoẻ, liên lạc ${uiDateTime(s.lastSeen, 'short')}`),
    action: enNavA('infra-endpoint', `q=${encodeURIComponent(d.name)}`, 'Bảo vệ endpoint'), body: epVmHtml(s) });
  }

  const ct = d.contention;
  const figures = ct ? `CPU ready ${ctN(ct.readyPct, 2)} % · co-stop ${ctN(ct.costopPct, 2)} % · độ trễ disk ${ctN(ct.latencyMs)} ms` : '';
  const off = !ct && !d.config.isPoweredOn;
  add('contention', { tag: off ? 'không áp dụng' : 'chưa có dữ liệu', text: ct ? esc(bad(ct.level) && (ct.reasons || []).length ? ct.reasons.join('; ') : figures) : off ? 'VM đang tắt' : 'Chưa có số đo',
    action: enNavBtn('cap-contention', 'Nghẽn tài nguyên'), body: enContentionHtml(ct) });

  if ('zabbix' in d) {           // the key is there only when Zabbix is configured and the VM is in the CI registry; null = no matching host
    const z = d.zabbix, ram = z && z.memory && z.memory.usedPct !== null && z.memory.usedPct !== undefined ? ` · RAM dùng ${uiNumber(z.memory.usedPct, 1)} %` : '';
    add('zabbix', { tag: z ? 'không bật' : 'chưa có dữ liệu',
      text: esc(!z ? 'Chưa thấy host khớp' : bad(lvOf('zabbix')) ? of('zabbix').filter(p => p.lv !== 'ok').map(p => enCap(p.why)).join('; ')
        : z.monitored ? `Đang giám sát${ram}` : 'Có host, đang tắt giám sát'),
      body: zbxVmHtml(z) });
  }

  const open = (d.cfgFindings || []).filter(f => !f.exception).length, excepted = (d.cfgFindings || []).length - open;
  const sev = (d.findings || []).filter(f => enFindingLv(f) !== 'na').length, info = (d.findings || []).length - sev;
  add('config', { lv: lvOf('config') || 'ok',
    text: esc([sev ? `${fmtInt(sev)} phát hiện tuân thủ` : '', open ? `${fmtInt(open)} cấu hình chưa đạt` : '', info ? `${fmtInt(info)} phát hiện mức thông tin` : '',
      excepted ? `${fmtInt(excepted)} ngoại lệ được chấp nhận` : ''].filter(Boolean).join(' · ') || 'Không có phát hiện'),
    action: (d.cfgFindings || []).length ? enNavBtn('infra-config', 'Lệch cấu hình') : '',
    body: `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Phát hiện tuân thủ</div>${enFindings(d.findings)}</section>${enConfigHtml(d.cfgFindings)}` });

  const reqs = new Map([...(d.itsm || []), ...(d.provision || [])].map(r => [String(r.reqId), r]));
  if (reqs.size) {
    const newest = [...reqs.values()].sort((x, y) => String(y.createdAt || '').localeCompare(String(x.createdAt || '')))[0];
    add('itsm', { tag: `${fmtInt(reqs.size)} yêu cầu`, text: esc(`Mới nhất: #${newest.reqId}${newest.subject ? ` ${newest.subject}` : ''}`),
      solo: !(d.provision || []).length, action: enNavBtn('itsm-requests', 'Nhu cầu hạ tầng'), body: enItsmHtml(d.itsm) + enProvisionHtml(d.provision) });
  }

  add('impact', d.ci ? { tag: 'tác động', text: esc(enImpactText(d.ci.impact, 'VM')), body: enCiHtml(d.ci) }
    : { tag: 'chưa có dữ liệu', text: 'VM chưa có trong sổ CI' });
  return out;
}

/* Worse than AN TOÀN → Cần xử lý. Events only when heavier than every other area, so one matter is not listed twice. */
function enAreaNeeds(a, all) {
  if (!a.lv || a.lv === 'ok') return false;
  return a.key !== 'events' || all.every(x => x === a || !x.lv || UI_LEVEL_RANK[a.lv] < UI_LEVEL_RANK[x.lv]);
}
/* The rows of one block: worst first, then the fixed order of enVmAreas (stable sort). */
const enBlock = (areas, need) => areas.filter(a => enAreaNeeds(a, areas) === need).sort((a, b) => uiLevelCmp(a.lv, b.lv));

function enAreaInner(a, isOpen) {
  const more = a.body ? `<button class="btn btn-ghost btn-sm" type="button" data-en-more aria-expanded="${isOpen}" aria-controls="enArea-${a.key}" aria-label="${esc(`Chi tiết: ${EN_AREAS[a.key]}`)}">Chi tiết<i data-lucide="chevron-down"></i></button>` : '';
  return `<div class="en-area-row"><span class="en-area-lv">${a.lv ? uiLevelPill(a.lv) : uiTag(a.tag)}</span><h3 class="en-area-name">${esc(EN_AREAS[a.key])}</h3>
      <p class="en-area-text">${a.text}</p><span class="en-area-acts">${a.action || ''}${more}</span></div>
    ${a.body ? `<div class="en-area-body${a.solo ? ' en-solo' : ''}" id="enArea-${a.key}"${isOpen ? '' : ' hidden'}>${a.body.replaceAll('aria-level="2"', 'aria-level="4"')}</div>` : ''}`;      // under the h3 of the area
}

/* Level + power next to the name, one sentence under it. */
function enVmSummary(d, areas) {
  const need = enBlock(areas, true);
  const levels = areas.map(a => a.lv).filter(Boolean), level = levels.length ? uiWorst(...levels) : '';
  const ev = areas.find(a => a.key === 'events'), waiting = ev && ev.state;      // events still loading / failed
  const measured = areas.some(a => a.lv && a.key !== 'config' && a.key !== 'events');      // "no finding" alone is not a conclusion (DC4)
  const mark = waiting && (!level || level === 'ok') ? uiTag(waiting === 'loading' ? 'đang đọc sự kiện' : 'chưa đủ dữ liệu') : level && (level !== 'ok' || measured) ? uiLevelPill(level) : uiTag('chưa đủ dữ liệu');
  const blind = areas.filter(a => !a.lv && a.tag === 'chưa có dữ liệu').length;
  const lead = need.length ? `${fmtInt(need.length)} phần cần xử lý: ${need.map(a => EN_AREAS[a.key]).join(', ')}.` : waiting || blind || !measured ? `Chưa thấy phần nào cần xử lý${blind ? `, ${fmtInt(blind)} phần chưa có dữ liệu` : ''}.` : 'Không có phần nào cần xử lý.';
  const note = waiting === 'loading' ? ' Đang đọc sự kiện.' : waiting ? ' Chưa tải được sự kiện.' : !d.ci ? ' VM chưa có trong sổ CI nên chưa có sự kiện.'
    : ev && ev.open && !need.includes(ev) ? ` Có ${fmtInt(ev.open)} sự kiện đang mở, xem Các phần khác.` : '';
  return { mark: `${mark} ${uiPower(d.config.isPoweredOn)}`, lead: lead + note };
}

function enVmInfoHtml(d) {
  const c = d.config, s = d.system, r = enVmRows(d);
  const has = (v) => v !== null && v !== undefined;
  const btn = d.canAssignSystem ? `<button class="btn btn-secondary btn-sm" type="button" data-en-assign="${esc(d.ci.id)}" data-en-vm="${esc(d.name)}">${s ? 'Đổi hệ thống' : 'Gán hệ thống'}</button>` : '';
  const resp = !s ? [['Hệ thống', `${uiTag('Chưa gán hệ thống')} ${btn}`]] : [['Hệ thống', `${r.resp[0][1]} <span class="muted-sub mono">${esc(s.code)}</span>`],
    ...r.resp.slice(1),
    ...((s.supportEmails || []).length || s.supportName ? [['Support (đội dự án)', `${esc(s.supportName || '')}${(s.supportEmails || []).map(e => ` <span class="mono">${esc(e)}</span>`).join(',')}${s.supportContact ? `<span class="muted-sub">${esc(s.supportContact)}</span>` : ''}`]] : []),
    ['Dự án · phòng ban', esc([s.project, s.department].filter(Boolean).join(' · ') || '—')],
    ['Mức quan trọng', uiTag(s.criticalityLabel)], ['Gán bởi', esc(`${({ manual: 'Gán tay', itsm: 'Yêu cầu ServiceDesk' })[s.source] || s.source}${s.assignedBy ? ' · ' + s.assignedBy : ''}`)]];
  return `<section class="panel en-info"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Thông tin</div>
      <div class="panel-toolbar">${enNavBtn('history', 'Xu hướng & biến động')}${enNavBtn('lic-os', 'Hệ điều hành')}
        ${s ? `${btn}<a class="btn btn-secondary btn-sm" href="#/systems?id=${encodeURIComponent(s.id)}">Mở hệ thống</a>` : enNavBtn('systems', 'Hệ thống & Owner')}</div></div>
    ${enDl([...r.ident, ['vCPU · RAM', `${enVal(c.vcpu, ' vCPU')} · ${enVal(c.ramGB, ' GB')}`], ['Disk cấp / dùng', `${enVal(c.diskProvGB)} / ${enVal(c.diskUsedGB, ' GB')}`],
      ...r.where, ['VMware Tools', enVal(UI_TOOLS_LABEL[c.toolsStatus] || c.toolsStatus)],
      ...(has(c.lastActivityDays) ? [['Không hoạt động (ngày)', enVal(c.lastActivityDays)]] : []),
      ...(!c.isPoweredOn ? [['Tắt (ngày)', enVal(c.powerOffDays)]] : []), ...resp])}</section>`;
}

/* The whole VM card. Open areas are kept on the mount, so a redraw of the same VM (gán hệ thống) keeps them open. */
function enVmCardHtml(mount, d, tab, backBtn) {
  const id = `${d.vcenterKey}|${d.name}|${tab}`;
  if (!mount.enOpen || mount.enOpen.id !== id) {      // a new visit, not a redraw: open the area of ?tab= and scroll there once
    mount.enJump = EN_TAB_AREA[tab] || null;
    mount.enOpen = { id, keys: new Set(mount.enJump ? [mount.enJump] : []) };
  }
  const areas = mount.enAreas = enVmAreas(d), sum = enVmSummary(d, areas);
  const block = (boxId, title, need) => {
    const rows = enBlock(areas, need);
    return `<section class="panel en-areas" id="${boxId}"${rows.length ? '' : ' hidden'}><div class="panel-title" role="heading" aria-level="2">${title}</div>
      ${rows.map(a => `<div class="en-area" tabindex="-1" data-en-key="${a.key}">${enAreaInner(a, mount.enOpen.keys.has(a.key))}</div>`).join('')}</section>`;
  };
  return `<div class="en-head">${backBtn}<h2>${esc(d.name)}</h2>${d.ips && d.ips.length ? `<span class="mono muted-sub">${esc(d.ips[0])}${d.ips.length > 1 ? ` +${d.ips.length - 1}` : ''}</span>` : ''}<span class="en-head-mark">${sum.mark}</span></div>
    <p class="en-lead" role="status">${esc(sum.lead)}</p>`
    + block('enAct', 'Cần xử lý', true) + enVmInfoHtml(d) + block('enRest', 'Các phần khác', false);
}

function enJumpTo(mount) {
  const row = mount.querySelector(`.en-area[data-en-key="${mount.enJump}"]`);
  mount.enJump = null;
  if (row) row.scrollIntoView({ block: 'start' });
}

/* A late answer for one area: redraw that row only, move it where it belongs, update the header. Other rows (open state, focus) stay. */
function enAreaUpdate(mount, area) {
  const areas = mount.enAreas = mount.enAreas.map(a => (a.key === area.key ? area : a));
  const row = mount.querySelector(`.en-area[data-en-key="${area.key}"]`);
  const hadFocus = row.contains(document.activeElement);
  row.innerHTML = enAreaInner(area, mount.enOpen.keys.has(area.key));
  const need = enAreaNeeds(area, areas), box = mount.querySelector(need ? '#enAct' : '#enRest'), order = enBlock(areas, need);
  const after = order[order.indexOf(area) + 1];
  box.insertBefore(row, after ? box.querySelector(`[data-en-key="${after.key}"]`) : null);
  ['#enAct', '#enRest'].forEach(q => { const b = mount.querySelector(q); b.hidden = !b.querySelector('.en-area'); });
  const sum = enVmSummary(mount.enD, areas);
  mount.querySelector('.en-head-mark').innerHTML = sum.mark;
  mount.querySelector('.en-lead').textContent = sum.lead;
  if (hadFocus) (row.querySelector('button, a') || row).focus();      // no button while loading: the row holds the focus
  refreshIcons();
  if (mount.enJump === area.key && !area.state) enJumpTo(mount);
}

/* New-VM requests (đối soát cấp mới) that built this VM: status per line and the points that differ. */
function enProvisionHtml(list) {
  const rows = (list || []).flatMap(r => r.lines.map(l => `<tr><td><b>${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">#${esc(r.reqId)}</a>` : `#${esc(r.reqId)}`}</b>
      <span class="muted-sub">${esc(r.subject || '')}</span></td><td>${itsmPvStatus(l.status, l.statusLabel)}</td>
      <td>${itsmPvPoints(l.points, true)}</td></tr>`));
  if (!rows.length) return '';
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Phiếu cấp mới</div>
      <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-nav-link="itsm-provision">Đối soát cấp mới</button></div></div>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Phiếu</th><th>Trạng thái</th><th>Điểm lệch</th></tr></thead><tbody>${rows.join('')}</tbody></table></div></section>`;
}

/* ServiceDesk requests that created / changed / removed this VM (G7c): requested vs current resources. */
function enItsmHtml(list) {
  if (!list || !list.length) return '';
  const res = (o, k) => (o[k] === null || o[k] === undefined ? '—' : uiNumber(o[k]));
  const rows = list.map(r => {
    const q = r.requested, now = r.current;
    const want = ['vcpu', 'ramGB', 'diskGB'].map(k => `${q[k + 'Before'] !== null && q[k + 'Before'] !== undefined ? `${res(q, k + 'Before')} → ` : ''}${res(q, k)}`);
    const title = r.kind === 'new_vm' ? `Tạo theo yêu cầu #${esc(r.reqId)}` : `${esc(r.kindLabel)} #${esc(r.reqId)}`;
    return `<tr><td><b>${r.url ? `<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${title}</a>` : title}</b>
        <span class="muted-sub">${esc(r.subject || '')}${r.createdAt ? ' · ' + esc(uiDateTime(r.createdAt, 'short')) : ''}</span></td>
      <td>${r.match === 'strong' ? uiTag('khớp chắc') : uiTag('khớp theo tên ngắn')}</td>
      <td class="num">${want[0]}<span class="muted-sub">hiện ${res(now, 'vcpu')}</span></td>
      <td class="num">${want[1]}<span class="muted-sub">hiện ${res(now, 'ramGB')}</span></td>
      <td class="num">${want[2]}<span class="muted-sub">hiện ${res(now, 'diskGB')}</span></td></tr>`;
  }).join('');
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Yêu cầu ServiceDesk</div>
      <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-nav-link="itsm-requests">Nhu cầu hạ tầng</button></div></div>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Yêu cầu</th><th>Ghép</th><th>vCPU xin</th><th>RAM xin (GB)</th><th>Disk xin (GB)</th></tr></thead>
    <tbody>${rows}</tbody></table></div></section>`;
}

document.addEventListener('click', (e) => {
  const more = e.target.closest('[data-en-more]');
  if (more) {
    const mount = $('#entityMount'), key = more.closest('.en-area').dataset.enKey, open = more.getAttribute('aria-expanded') !== 'true';
    more.setAttribute('aria-expanded', String(open));
    document.getElementById(more.getAttribute('aria-controls')).hidden = !open;
    mount.enOpen.keys[open ? 'add' : 'delete'](key);
    return;
  }
  const r = e.target.closest('[data-en-restore]');
  if (r) { bkRestoreOpen(r.dataset.enRestore, r.dataset.client); return; }
  const b = e.target.closest('[data-en-assign]');
  if (!b || typeof osAssignDialog !== 'function') return;
  osAssignDialog([Number(b.dataset.enAssign)], b.dataset.enVm, () => renderEntityView());
});

/* ---------------------------------------------------------------- CI registry: links, impact, server, datastore (ICO v2 G1c) */
const EN_REL = {       // relation → [label seen from the source (out), label seen from the target (in)]
  hosted_on: ['Chạy trên host', 'VM trên host'], member_of: ['Thuộc cluster', 'Host trong cluster'],
  runs_on: ['Máy chủ vật lý', 'Host chạy trên máy này'], records: ['Ghi nhận máy chủ', 'Thiết bị Data Center'],
  covers: ['Bảo hành / hợp đồng cho', 'Opex bảo hành'], stored_on: ['Lưu trên datastore', 'VM trên datastore'],
  backed_by: ['Volume lưu trữ', 'Datastore dùng volume'], on: ['Thuộc mảng lưu trữ', 'Volume trên mảng'],
  protected_by: ['Client backup', 'VM được backup'],
};
const EN_CI_TYPE = { vm: 'VM', hypervisor_host: 'host', cluster: 'cluster', physical_server: 'máy chủ vật lý', datastore: 'datastore',
  storage_volume: 'volume', storage_array: 'mảng lưu trữ', backup_client: 'client backup', dc_asset: 'thiết bị DC', opex_item: 'khoản Opex' };
const EN_MATCH = { vm_name: 'Ghép theo tên VM', guest_hostname: 'Ghép theo hostname trong guest', ip: 'Ghép theo IP',
  host_name: 'Ghép theo tên host khai trong Opex', nfs_path: 'Ghép theo đường dẫn NFS' };
const EN_LINKS_SHOWN = 12;

function enServerLink(serial) {
  return `<a class="entity-link" href="${esc(uiEntityHref('server', serial))}" title="Mở thẻ máy chủ vật lý">${esc(serial)}</a>`;
}

function enPeer(p) {
  if (p.type === 'vm' || p.type === 'hypervisor_host') return uiEntityLink(p.type === 'vm' ? 'vm' : 'host', p.name, p.vcenterKey || '', false);
  if (p.type === 'physical_server') return enServerLink(p.name);
  if (p.type === 'datastore') return `<a class="entity-link" href="${esc(uiEntityHref('datastore', p.name, p.vcenterKey || '', p.id))}">${esc(p.name)}</a>`;
  return enCiLink(p.id, p.name);
}

function enCiLink(id, name) {
  return `<a class="entity-link" href="${esc(uiEntityHref('ci', name, '', id))}">${esc(name)}</a>`;
}

function enImpactText(imp, subject = 'đối tượng') {
  if (!imp.total) return `Không có đối tượng nào phụ thuộc vào ${subject} này.`;
  const order = ['physical_server', 'hypervisor_host', 'cluster', 'datastore', 'storage_volume', 'vm', 'backup_client'];
  const parts = Object.keys(imp.counts).sort((a, b) => order.indexOf(a) - order.indexOf(b))
    .map(t => `${uiNumber(imp.counts[t])} ${EN_CI_TYPE[t] || t}`);
  return `Nếu ${subject} này lỗi: ${parts.join(', ')}${imp.truncated ? ' (đã rút gọn)' : ''}.`;
}

/* Impact graph (U-04): Cytoscape loaded on first click; a table with the same rows is the default at <= 480 px and the
   accessible equivalent everywhere. Items / edges come from GET /ci/{id}/impact (one source with the card's sentence). */
const EN_GRAPH_SHAPE = { physical_server: 'rectangle', hypervisor_host: 'round-rectangle', cluster: 'barrel', datastore: 'round-diamond',
  storage_volume: 'round-pentagon', storage_array: 'hexagon', vm: 'ellipse', backup_client: 'round-tag' };
const EN_GRAPH_GLYPH = { crit: '✖ ', bad: '▲ ', warn: '● ', ok: '' };      // level glyph in the label: not colour alone

function enGraphTable(root, items) {
  const rows = [{ ...root, level: 0 }, ...items].map(n => `<tr><td>${esc(EN_CI_TYPE[n.type] || n.type)}</td>
    <td>${enCiLink(n.id, n.name)}</td><td>${esc(n.ip || '—')}</td><td>${uiLevelPill(n.state || 'ok')}</td><td class="num">${uiNumber(n.level)}</td></tr>`).join('');
  return `<div class="table-scroll"><table class="data-table"><thead><tr><th>Loại</th><th>Tên</th><th>IP</th><th>Trạng thái</th><th>Tầng</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

/* Left-to-right tree layout: one column per level; a leaf gets the next row, an inner node the row of its first child, so a VM
   and its backup client share a row and the root sits top-left. Pure (no DOM / EN_*): tests cut it out of this file. Edges outside the tree are drawn
   but do not place anything; a node whose parent is hidden hangs off the root without a tree edge. */
function enGraphLayout(rootId, items, edges) {
  const ROW_H = 34, COL_W = 260, root = String(rootId);
  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const info = new Map([[root, { id: root, type: '', name: '', level: 0 }]]);
  items.forEach(n => { if (String(n.id) !== root) info.set(String(n.id), { id: String(n.id), type: String(n.type || ''), name: String(n.name || ''), level: n.level }); });
  const nb = new Map([...info.keys()].map(k => [k, new Map()]));
  edges.forEach(e => {
    const a = String(e.source), b = String(e.target);
    if (a === b || !info.has(a) || !info.has(b)) return;
    [[a, b], [b, a]].forEach(([x, y]) => nb.get(x).set(y, nb.get(x).get(y) || !e.weak));   // strong if any edge is strong
  });
  const kids = new Map([...info.keys()].map(k => [k, []])), tree = new Set();
  info.forEach(n => {
    if (n.id === root) return;
    const order = (a, b) => (nb.get(n.id).get(b.id) - nb.get(n.id).get(a.id)) || cmp(a.name, b.name) || cmp(a.id, b.id);
    const near = [...nb.get(n.id).keys()].map(k => info.get(k));
    let c = near.filter(m => m.level === n.level - 1).sort(order);
    if (!c.length) c = near.filter(m => m.level < n.level).sort(order);
    if (c.length) tree.add(`${c[0].id}-${n.id}`);
    kids.get(c.length ? c[0].id : root).push(n);
  });
  let row = 0;
  const y = new Map();
  const place = id => {
    const ks = kids.get(id).sort((a, b) => cmp(a.type, b.type) || cmp(a.name, b.name) || cmp(a.id, b.id));
    y.set(id, ks.length ? ks.map(k => place(k.id))[0] : row++);   // top-aligned: the root shows first, no blank band
    return y.get(id);
  };
  place(root);
  const pos = {};
  info.forEach(n => { pos[n.id] = { x: n.level * COL_W, y: y.get(n.id) * ROW_H }; });
  return { pos, tree, rows: Math.max(row, 1), cols: Math.max(...[...info.values()].map(n => n.level)) + 1, rowH: ROW_H, colW: COL_W };
}

/* VM: name / IP on two lines; Cytoscape cannot ellipsize wrapped text, so the name is cut here (~200 px at 11 px), never the IP (rule 9). */
function enGraphLabel(n) { return n.type === 'vm' && n.ip ? `${n.name.length > 30 ? n.name.slice(0, 29) + '…' : n.name}\n${n.ip}` : n.name; }

function enGraphLegend(imp) {
  const byLevel = new Map();
  [{ ...imp.root, level: 0 }, ...imp.items].forEach(n => {
    if (!byLevel.has(n.level)) byLevel.set(n.level, new Set());
    byLevel.get(n.level).add(EN_CI_TYPE[n.type] || n.type);
  });
  const path = [...byLevel.keys()].sort((a, b) => a - b).map(l => [...byLevel.get(l)].join(' / ')).join(' → ');
  return path + (imp.edges.some(e => e.weak) ? ' · nét đứt = ghép theo tên' : '');
}

function enGraphDraw(cyBox, imp) {
  const pal = chartPalette(), tone = { ok: pal.ok, warn: pal.warn, bad: pal.bad, crit: pal.crit };
  const css = getComputedStyle(document.documentElement);
  const surface = css.getPropertyValue('--bg-surface-2').trim(), labelBg = css.getPropertyValue('--bg-surface').trim();
  const rootNode = { ...imp.root, level: 0, state: imp.root.state || 'ok' };
  const level = new Map([rootNode, ...imp.items].map(n => [String(n.id), n.level]));
  const lay = enGraphLayout(imp.root.id, imp.items, imp.edges);
  const nodes = [rootNode, ...imp.items].map(n => ({ data: { id: String(n.id), type: n.type, state: n.state || 'ok', name: n.name,
    label: (EN_GRAPH_GLYPH[n.state] || '') + enGraphLabel(n) } }));
  const edges = imp.edges.filter(e => level.has(String(e.source)) && level.has(String(e.target))).map((e, i) => {
    const swap = level.get(String(e.source)) > level.get(String(e.target)), s = String(swap ? e.target : e.source), t = String(swap ? e.source : e.target);
    return { data: { id: `e${i}`, source: s, target: t, weak: e.weak ? 1 : 0, tree: lay.tree.has(`${s}-${t}`) ? 1 : 0 } };
  });
  const pad = 28, labelW = 200;
  // touch: Cytoscape eats a drag that starts on a node, so the canvas is the frame and Cytoscape pans; mouse: the browser scrolls
  const touch = matchMedia('(pointer: coarse)').matches, frameW = cyBox.parentElement.clientWidth;
  let w = Math.max((lay.cols - 1) * lay.colW + labelW + 2 * pad, frameW), h = Math.max((lay.rows - 1) * lay.rowH + 2 * pad, 200);
  if (touch) { w = frameW; h = Math.min(h, Math.round(innerHeight * 0.7)); }
  cyBox.style.width = `${w}px`; cyBox.style.height = `${h}px`;      // size before cytoscape(): the browser scrolls, not Cytoscape
  const cy = cytoscape({
    container: cyBox, elements: [...nodes, ...edges], pixelRatio: Math.min(devicePixelRatio || 1, Math.sqrt(16e6 / (w * h))),   // iOS caps a canvas at ~16.7 M px
    userZoomingEnabled: false, userPanningEnabled: touch, boxSelectionEnabled: false, autoungrabify: true,
    layout: { name: 'preset', fit: false, positions: n => lay.pos[n.id()], animate: false },
    style: [
      { selector: 'node', style: { label: 'data(label)', 'font-size': 11, color: pal.text, 'text-halign': 'right', 'text-valign': 'center', 'text-margin-x': 8,
        'text-wrap': 'ellipsis', 'text-max-width': labelW, 'text-background-color': labelBg, 'text-background-opacity': 1, 'text-background-padding': 2,
        'background-color': surface, 'border-width': 3, 'border-color': pal.muted, width: 26, height: 26 } },
      { selector: 'node[type="vm"]', style: { 'text-wrap': 'wrap' } },
      ...Object.keys(EN_GRAPH_SHAPE).map(t => ({ selector: `node[type="${t}"]`, style: { shape: EN_GRAPH_SHAPE[t] } })),
      ...Object.keys(tone).map(l => ({ selector: `node[state="${l}"]`, style: { 'border-color': tone[l] } })),
      { selector: `node[id="${imp.root.id}"]`, style: { width: 38, height: 38, 'font-weight': 700, 'background-color': pal.primary } },
      { selector: 'edge', style: { events: 'no', width: 1, 'line-color': pal.muted, 'curve-style': 'bezier', opacity: 0.5 } },
      { selector: 'edge[tree = 1]', style: { width: 1.5, opacity: 1, 'curve-style': 'taxi', 'taxi-direction': 'horizontal', 'taxi-turn': -45 } },
      { selector: 'edge[weak = 1]', style: { 'line-style': 'dashed' } },
      { selector: '.faded', style: { opacity: 0.12 } },
    ],
  });
  cy.zoom(1); cy.pan({ x: pad, y: pad });
  cy.on('mouseover', 'node', ev => cy.batch(() => cy.elements().not(ev.target.closedNeighborhood()).addClass('faded')));
  cy.on('mouseout', 'node', () => cy.batch(() => cy.$('.faded').removeClass('faded')));
  cy.on('tap', 'node', (ev) => { location.hash = uiEntityHref('ci', ev.target.data('name'), '', ev.target.id()); });
  return cy;
}

function enGraphBind(mount) {
  const btn = mount.querySelector('[data-en-graph]'), box = mount.querySelector('[data-en-graph-box]');
  if (!btn || !box) return;
  let imp = null, cy = null, graphOn = !matchMedia('(max-width: 480px)').matches;
  const view = () => {
    if (cy) { cy.destroy(); cy = null; }
    box.innerHTML = `<div class="en-graph-bar"><button class="btn btn-ghost btn-sm" type="button" data-en-gmode>${graphOn ? 'Xem bảng' : 'Xem đồ thị'}</button>
      <span class="muted-sub">${esc(enGraphLegend(imp))}</span>
      ${imp.truncated ? `<span class="muted-sub">Đã cắt ở ${uiNumber(imp.items.length)} CI.</span>` : ''}</div>
      ${graphOn ? '<div class="en-graph-scroll" tabindex="0"><div data-en-gcy role="img" aria-label="Đồ thị tác động; bảng tương đương: bấm Xem bảng"></div></div>' : enGraphTable(imp.root, imp.items)}`;
    box.querySelector('[data-en-gmode]').onclick = () => { graphOn = !graphOn; view(); };
    if (graphOn) cy = enGraphDraw(box.querySelector('[data-en-gcy]'), imp);
  };
  new MutationObserver(function (_, ob) {          // theme switch: redraw with the new tokens; stop once the card is gone
    if (!box.isConnected) ob.disconnect();
    else if (cy && !box.hidden) {
      if (box.offsetParent) view(); else { box.hidden = true; btn.setAttribute('aria-expanded', 'false'); }   // closed area / other tab: no size to draw in
    }
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  btn.onclick = async () => {
    if (!box.hidden) { box.hidden = true; btn.setAttribute('aria-expanded', 'false'); return; }
    btn.disabled = true;
    try {
      if (!imp) {
        const [r] = await Promise.all([api.cmdb.ciImpact(btn.dataset.enGraph, { query: { direction: 'down' } }), uiRequire('cytoscape')]);
        imp = r;
      }
      box.hidden = false; btn.setAttribute('aria-expanded', 'true'); view();
    } catch (err) { box.hidden = false; box.innerHTML = uiError(err.message || '', '', '', 'Không tải được đồ thị'); }
    btn.disabled = false;
  };
}

/* Target string of the outage simulator (outage/calc.py::parse_target) for a host / cluster / datastore card; '' for the rest. */
function enOutageTarget(p, d) {
  const type = p.type === 'ci' ? { hypervisor_host: 'host', cluster: 'cluster', datastore: 'datastore' }[d.type] : p.type;
  const vc = p.vc || (d.attrs && d.attrs.vcenterKey) || d.vcenterKey;
  return ['host', 'cluster', 'datastore'].includes(type) && vc && d.name ? `${type}:${vc}:${d.name}` : '';
}

function enCiHtml(ci, skip, outageTarget) {
  if (!ci) return '';
  const groups = new Map();
  ci.links.forEach(l => {
    const key = `${l.relation}:${l.direction}`;
    if (key === skip) return;
    if (!groups.has(key)) groups.set(key, { label: (EN_REL[l.relation] || [l.relation, l.relation])[l.direction === 'out' ? 0 : 1], items: [] });
    groups.get(key).items.push(l);
  });
  const rows = [...groups.values()].map(g => {
    const shown = g.items.slice(0, EN_LINKS_SHOWN).map(l => `<li>${enPeer(l.peer)}${l.confidence === 'weak'
      ? ' ' + uiTag('ghép theo tên', EN_MATCH[(l.attrs || {}).matchedBy] || 'Ghép theo tên / IP, không dùng để gom sự cố') : ''}</li>`).join('');
    const more = g.items.length > EN_LINKS_SHOWN ? `<li class="muted-sub">và ${uiNumber(g.items.length - EN_LINKS_SHOWN)} đối tượng khác</li>` : '';
    return `<div class="sp-dl-item"><dt>${esc(g.label)} (${uiNumber(g.items.length)})</dt><dd><ul class="en-links">${shown}${more}</ul></dd></div>`;
  }).join('');
  const imp = ci.impact;
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Tác động</div>
        <div class="panel-toolbar">${imp.total && ci.id ? `<button class="btn btn-secondary btn-sm" type="button" data-en-graph="${esc(ci.id)}" aria-expanded="false">Đồ thị tác động</button>` : ''}
          ${outageTarget ? `<a class="btn btn-secondary btn-sm" href="${esc(outLink(outageTarget))}">Mô phỏng sự cố</a>
            <a class="btn btn-secondary btn-sm" href="#/incidents/prechange?${new URLSearchParams({ t: outageTarget })}">Kiểm tra trước thay đổi</a>` : ''}</div></div>
      <p>${esc(enImpactText(imp))}</p>
      <div class="en-graph" data-en-graph-box hidden></div>
      ${imp.weak ? `<p class="muted-sub">${esc(uiNumber(imp.weak))} đối tượng nối qua liên kết ghép theo tên.</p>` : ''}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Liên kết</div>
      ${rows ? `<dl class="sp-dl en-dl">${rows}</dl>` : uiEmpty('Chưa có liên kết trong sổ CI.')}
      ${ci.linksTruncated ? '<p class="muted-sub">Danh sách liên kết đã rút gọn.</p>' : ''}</section>`;
}

function entityServerHtml(d) {
  const hosts = d.hosts.length ? `<ul class="en-links">${d.hosts.map(h => `<li>${uiEntityLink('host', h.name, h.vcenterKey, false)}
      <span class="muted-sub">${esc(h.vcenterKey)} · cluster ${esc(h.cluster || '—')}</span></li>`).join('')}</ul>`
    : '<p class="muted-sub">Không có host ảo hoá nào báo serial này.</p>';
  const assets = d.dcAssets.length ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Thiết bị</th><th>Model</th><th>Asset tag</th>
      <th>Vị trí</th><th>Đưa vào dùng</th></tr></thead><tbody>${d.dcAssets.map(a => `<tr><td>${esc(a.deviceId || '—')}</td>
      <td>${esc([a.brand, a.model].filter(Boolean).join(' ') || '—')}</td><td>${esc(a.assetTag || '—')}</td><td>${esc(a.location || '—')}</td>
      <td>${esc(spDateSafe(a.acquiredOn))}</td></tr>`).join('')}</tbody></table></div>
      <button class="btn btn-secondary btn-sm" type="button" data-nav-link="dc-assets">Thiết bị Data Center</button>`
    : '<p class="muted-sub">Không có trong danh sách Thiết bị Data Center.</p>';
  const opex = d.opex === null ? '' : `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Bảo hành / hợp đồng (Opex)</div>
      ${d.opex.length ? `<ul class="home-list">${d.opex.map(x => `<li class="home-item"><div class="home-item-main">
        <a class="home-item-title" href="${esc(homeLink('spend-opex', `code=${encodeURIComponent(x.code)}`))}">${esc(x.code)} — ${esc(x.title)}</a>
        <p class="home-item-detail">Serial ${esc(x.serial)} · hết hạn ${esc(spDateSafe(x.endDate))} · ${esc(x.statusLabel)}</p></div></li>`).join('')}</ul>`
        : '<p class="muted-sub">Chưa có khoản Opex nào khai serial này.</p>'}</section>`;
  const src = { host: 'vCenter / hypervisor', dc_asset: 'Thiết bị DC', opex: 'Opex', ome: 'Dell OME' };
  return `
    <section class="panel"><div class="panel-head"><div><div class="eyebrow">Máy chủ vật lý</div>
      <div class="panel-title" role="heading" aria-level="2">${esc(d.serial)} ${d.status === 'retired' ? uiTag('không còn thấy') : ''}</div>
      <p class="panel-sub">${esc([d.vendor, d.model].filter(Boolean).join(' ') || 'Chưa rõ model')}</p></div></div>
      ${enDl([['Serial / Service Tag', esc(d.serial)], ['Hãng', enVal(d.vendor)], ['Model', enVal(d.model)],
              ['Nguồn ghi nhận', esc(d.origins.map(o => src[o] || o).join(', ') || '—')]])}
    </section>
    ${xcDeviceHtml(d.xcheck)}
    ${enOmeHtml(d.ome)}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Host ảo hoá chạy trên máy (${esc(d.hosts.length)})</div>${hosts}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Thiết bị Data Center</div>${assets}</section>
    ${opex}`;
}

function entityDatastoreHtml(d) {
  const c = d.capacity, st = d.storage, noMatch = d.storageConfigured ? 'không ghép được volume' : 'chưa khai nguồn storage';
  const vms = d.vms.map(v => `<tr><td>${uiEntityLink('vm', v.name, v.vcenterKey, false)}</td><td class="mono">${esc(v.ip || '—')}</td>
      <td>${uiPower(v.powerOn)}</td></tr>`).join('');
  return `
    <section class="panel"><div class="panel-head"><div><div class="eyebrow">Datastore · ${esc(d.vcenterKey || '—')}</div>
      <div class="panel-title" role="heading" aria-level="2">${esc(d.name)} ${d.status === 'retired' ? uiTag('không còn thấy') : ''}</div>
      <p class="panel-sub">${esc(d.dsType || '—')} · ${esc(uiNumber(d.vms.length))} VM</p></div>
      <div class="panel-toolbar"><a class="btn btn-secondary btn-sm" href="${esc(homeLink('infra-ds', `q=${encodeURIComponent(d.name)}`))}">Datastore</a></div></div>
      ${enDl([['Dung lượng (GB)', esc(uiNumber(c.capacityGB, 1))], ['Còn trống (GB)', esc(uiNumber(c.freeGB, 1))],
              ['Đã dùng', c.usedPct === null ? '—' : `${esc(uiNumber(c.usedPct, 1))}% ${d.level ? uiLevelPill(d.level) : ''}`],
              ['Truy cập được', c.accessible === null ? '—' : c.accessible ? 'Có' : 'Không'], ['Cluster', esc((c.clusters || []).join(', ') || '—')],
              ['Mảng lưu trữ', st && st.array ? `${enCiLink(st.arrayId, st.array)}${st.vendor ? ` <span class="muted-sub">${esc(st.vendor)}</span>` : ''}` : `<span class="muted-sub">${st ? 'chưa ghép được mảng' : noMatch}</span>`],
              ['Volume / LUN', st ? `${enCiLink(st.volumeId, st.volume)}${st.confidence === 'weak' ? ' ' + uiTag('ghép theo tên', EN_MATCH[st.matchedBy] || '') : ''}` : `<span class="muted-sub">${noMatch}</span>`]])}
    </section>
    <section class="table-card"><div class="panel-title" role="heading" aria-level="2">VM trên datastore (${esc(d.vms.length)})</div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>VM</th><th>IP</th><th>Bật / tắt</th></tr></thead>
      <tbody>${vms || `<tr><td colspan="3">${uiEmpty('Không có VM.')}</td></tr>`}</tbody></table></div></section>`;
}

const EN_ATTR = { vcenterKey: 'vCenter', cluster: 'Cluster', host: 'Host', platform: 'Nền tảng', vendor: 'Hãng', model: 'Model',
  dsType: 'Loại', kind: 'Kiểu', container: 'SVM / pod', array: 'Mảng', nbuKey: 'NetBackup', category: 'Nhóm', brand: 'Hãng',
  location: 'Vị trí', env: 'Môi trường', code: 'Mã', status: 'Trạng thái', endDate: 'Hết hạn', group: 'Nhóm chi phí' };
const EN_KEY = { serial: 'Serial', hw_uuid: 'UUID phần cứng', instance_uuid: 'instanceUuid', fqdn: 'FQDN', short_name: 'Tên ngắn', ip: 'IP',
  mac: 'MAC', naa: 'NAA', nbu_client: 'Client NetBackup', asset_tag: 'Asset tag', opex_code: 'Mã Opex', idrac_ip: 'iDRAC IP' };

function entityCiHtml(d) {
  const attrs = Object.entries(d.attrs || {}).filter(([k, v]) => EN_ATTR[k] && v !== null && typeof v !== 'object')
    .map(([k, v]) => [EN_ATTR[k], k === 'endDate' ? esc(spDateSafe(v)) : enVal(v)]);
  const keys = (d.keys || []).map(k => [EN_KEY[k.kind] || k.kind, `<span class="mono">${esc(k.value)}</span>`]);
  return `
    <section class="panel"><div class="panel-head"><div><div class="eyebrow">${esc((EN_CI_TYPE[d.type] || d.type).replace(/^./, c => c.toUpperCase()))} · sổ CI</div>
      <div class="panel-title" role="heading" aria-level="2">${esc(d.name)} ${d.status === 'retired' ? uiTag('không còn thấy') : ''}</div>
      <p class="panel-sub">Thấy lần cuối ${esc(spTimeSafe(d.lastSeen))}</p></div></div>
      ${enDl([...attrs, ...keys]) }
    </section>`;
}


/* ---------------------------------------------------------------- command palette (Ctrl + K) */
const palState = { timer: null, seq: 0, items: [], active: 0, typed: false, picked: false };
const PAL_TYPE = { ip: 'IP', page: 'Trang', action: 'Thao tác', host: 'Host', vm: 'VM', server: 'Máy chủ', datastore: 'Datastore', client: 'Client backup', opex: 'Opex', capex: 'Capex',
  contract: 'Hợp đồng', incident: 'Sự cố', config: 'Lệch cấu hình', xcheck: 'Đối soát', sdp: 'Phiếu SDP', cluster: 'Cluster',
  storage_array: 'Mảng', storage_volume: 'Volume', system: 'Hệ thống', endpoint: 'Endpoint', quote: 'Báo giá', renovation: 'Cải tạo', proposal: 'Tờ trình', vendor: 'NCC',
  payment: 'Đợt thanh toán', docbundle: 'Hồ sơ chứng từ', item: 'Hồ sơ khoản chi' };
const PAL_ACTIONS = [
  { label: 'Chẩn đoán lỗi backup', page: 'bk-diagnose' },
  { label: 'Kiểm tra trước thay đổi', page: 'prechange' },
  { label: 'Khai cửa sổ bảo trì', page: 'maintenance', admin: true },
  { label: 'Tra IP', page: 'assets-ip' },
  { label: 'Tạo khoản Opex', page: 'spend-opex', run: () => uiRequire('spend').then(() => spOpenForm()), role: 'editor', feature: 'spend' },
  { label: 'Tạo gói báo giá', page: 'spend-quotes', run: () => uiRequire('spend').then(() => qtOpenForm()), role: 'editor', feature: 'spend' },
  { label: 'Tạo dự án Capex', page: 'spend-capex', run: () => uiRequire('spend').then(() => cpxOpenForm()), role: 'editor', feature: 'spend' },
  { label: 'Thêm hợp đồng', page: 'spend-contracts', run: () => uiRequire('spend').then(() => ctOpenCreate()), role: 'editor', feature: 'spend' },
  { label: 'Soạn tờ trình', page: 'spend-proposals', run: () => uiRequire('spend').then(() => ppOpenCreate()), role: 'editor', feature: 'spend' },
  { label: 'Tạo hồ sơ chứng từ', page: 'spend-docs', run: () => uiRequire('spend').then(() => dbOpenUpload()), role: 'editor', feature: 'spend' },
  { label: 'Nhập Excel Opex', page: 'spend-opex', run: () => uiRequire('spend').then(() => spImpOpen('opex')), role: 'editor', feature: 'spend' },
  { label: 'Nhập Excel Capex', page: 'spend-capex', run: () => uiRequire('spend').then(() => spImpOpen('capex')), role: 'editor', feature: 'spend' },
  { label: 'Nhập Excel hợp đồng', page: 'spend-contracts', run: () => uiRequire('spend').then(() => spImpOpen('contract')), role: 'approver', feature: 'spend' },
  { label: 'Mở Tổng quan ngân sách', page: 'spend-overview', feature: 'spend' },
  { label: 'Tạo dự án cải tạo văn phòng', page: 'spend-renovations', run: () => uiRequire('spend').then(() => rnOpenForm()), role: 'editor', feature: 'spend' },
  { label: 'Xem kết quả quy hoạch tài nguyên', page: 'planning', run: () => typeof runPlanningPreview === 'function' && runPlanningPreview() },
  { label: 'Đồng bộ dữ liệu ngay', run: () => { const b = $('#btnSyncNow'); if (b) b.click(); }, admin: true },
];

/* Empty box: the actions of the menu group on screen come first (stable sort, so the order above holds inside each part); away from Tài chính only two of its actions show. */
function palHereFirst(items) {
  const here = PAGE_ROUTE[activeNavId]?.group, onScreen = (it) => here && PAGE_ROUTE[it.action.page]?.group === here;
  const at = (it) => (onScreen(it) ? 0 : it.action.feature === 'spend' ? 2 : 1);      // operations before finance elsewhere
  let money = 0;
  return items.sort((a, b) => at(a) - at(b)).filter(it => at(it) < 2 || ++money <= 2);
}

function palPages(q) {
  const out = [];
  MENU.forEach(g => g.entries.forEach(en => en.tabs.forEach(([id]) => {
    if (!navItemVisible(id)) return;
    const label = pageName(id), it = NAV_ITEMS[id];
    if (!q || uiMatchWords(`${label} ${it.label} ${it.title} ${it.desc || ''}`, q)) out.push({ type: 'page', label, sub: g.label || 'ICO', page: id });
  })));
  return out;
}

function palActions(q) {
  return PAL_ACTIONS.filter(a => (!a.feature || featureOn(a.feature)) && (!a.role || spendRoleOk(a.role)) && (!a.admin || uiIsAdmin()) && (!a.page || navItemVisible(a.page))
    && (!q || uiMatchWords(a.label, q))).map(a => ({ type: 'action', label: a.label, action: a }));
}

/* Recently opened spend records (spRecent in spend.js) → palette rows linking to the record; empty box only. */
const PAL_RECENT_PAGE = { opex: 'spend-opex', capex: 'spend-capex', contract: 'spend-contracts', proposal: 'spend-proposals', payment: 'spend-contracts', docbundle: 'spend-docs' };
const RECENT_SPEND_MAX = 8;       // = routers/home.py RECENT_SPEND_MAX
const recentSpendList = () => uiPrefList('recentSpend').slice(0, RECENT_SPEND_MAX);
/* Empty box: pinned pages, then the last objects and spend records opened. */
const palPinned = () => pinnedPages().map(id => ({ type: 'page', sec: 'Đã ghim', label: pageName(id), sub: '', page: id }));
const palRecentEntities = () => uiPrefList('recentEntity').slice(0, 6).filter(x => x && x.name)
  .map(x => ({ type: x.kind, sec: 'Vừa mở', label: x.name, sub: x.sub, entity: { type: x.type, name: x.name, vcenterKey: x.vc, id: x.id } }));
function palRecent() {
  if (!featureOn('spend') || !spendRoleOk('viewer')) return [];
  return recentSpendList().slice(0, 4).map(x => {
    const it = { type: x.type, sec: 'Vừa mở', label: `${x.code} — ${x.title}`, sub: '' };
    if (x.type === 'item') return { ...it, page: 'spend-item', query: new URLSearchParams({ k: /^CPX-/.test(x.code) ? 'capex' : 'opex', c: x.code }).toString() };
    return PAL_RECENT_PAGE[x.type] ? { ...it, page: PAL_RECENT_PAGE[x.type], query: `code=${encodeURIComponent(x.code)}` } : null;
  }).filter(Boolean);
}

function openPalette() {
  let dlg = $('#palDialog');
  if (!dlg) {
    dlg = document.createElement('dialog');
    dlg.id = 'palDialog';
    dlg.className = 'src-dialog pal-dialog';
    dlg.setAttribute('aria-label', 'Tìm kiếm');
    dlg.innerHTML = `<input type="text" id="palInput" autocomplete="off" aria-controls="palList">
      <div class="pal-body"><ul class="pal-list" id="palList" role="listbox"></ul><aside class="pal-preview" id="palPreview"></aside></div>
      <p class="pal-hint">↑ ↓ chọn · Enter mở · Esc đóng · bấm ? ngoài hộp này để xem mọi phím tắt</p>`;
    document.body.appendChild(dlg);
    $('#palPreview').addEventListener('click', palPreviewClick);
    $('#palInput').addEventListener('input', () => { palState.typed = true; palQuery(); });
    $('#palInput').addEventListener('keydown', palKeys);
    $('#palList').addEventListener('click', (e) => { const li = e.target.closest('[data-pal]'); if (li) palGo(Number(li.dataset.pal)); });
    dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
    // closed after typing without picking anything: one "search_none" row on the current page (the typed text is never sent)
    dlg.addEventListener('close', () => { clearTimeout(palPrev.timer); palPrev.seq++; if (palState.typed && !palState.picked && activeNavId) countNav(activeNavId, 'search_none'); });
  }
  palState.typed = false; palState.picked = false;
  palPrev.cache.clear();
  $('#palInput').placeholder = uiWide() ? 'Tìm VM theo tên, IP, hostname — hoặc host, serial, datastore, mã, trang…' : 'Tìm VM, IP, host, serial, trang…';
  $('#palInput').value = '';
  palShow(palPinned().concat(palRecentEntities(), palRecent(), palHereFirst(palActions('')).concat(palPages('')).slice(0, 12)));
  dlg.showModal();
  $('#palInput').focus();
}

/* The sub-line of a VM hit says which secondary field matched (built here, not in `sub`). */
const PAL_MATCH = { ip2: 'IP phụ', hostname: 'hostname' };
function palSub(it) { return it.type === 'vm' && PAL_MATCH[it.matched] && it.matchedValue ? `${PAL_MATCH[it.matched]} ${it.matchedValue}` : (it.sub || ''); }

const palSection = (it) => it.sec || { page: 'Trang', action: 'Thao tác' }[it.type] || 'Đối tượng và hồ sơ';
const PAL_NONE = 'Không tìm thấy. Thử một phần tên VM, IP, hostname, serial, mã Opex / hợp đồng, hoặc tên trang.';
function palShow(items, emptyText = PAL_NONE) {
  palState.items = items; palState.active = 0;
  const plain = (it) => it.type === 'page' || it.type === 'action';      // the group label already says what the row is
  $('#palList').innerHTML = items.map((it, i) => `${i && palSection(items[i - 1]) === palSection(it) ? '' : `<li class="pal-sec" role="presentation">${esc(palSection(it))}</li>`}
      <li class="pal-item${i === 0 ? ' active' : ''}${plain(it) ? ' pal-plain' : ''}" role="option" data-pal="${i}" aria-selected="${i === 0}">
      <span class="pal-type">${plain(it) ? '' : esc(PAL_TYPE[it.type] || EN_CI_TYPE[it.type] || it.type)}</span><span class="pal-label">${esc(it.label)}</span><span class="pal-sub">${esc(palSub(it))}</span></li>`).join('')
    || `<li class="pal-empty">${esc(emptyText)}</li>`;
  palPreview();
}

const plainSub = (it) => (it.type === 'action' ? '' : palSub(it));
/* Ctrl K preview (>= 1024 px): the hit's own fields at once, the full VM card after 200 ms on the same row. */
const palPrev = { timer: null, seq: 0, cache: new Map() };
function palPreview() {
  const box = $('#palPreview');
  if (!box || !uiWide()) return;
  clearTimeout(palPrev.timer);
  const seq = ++palPrev.seq;
  const hit = palState.items[palState.active];
  if (!hit) { box.innerHTML = ''; return; }
  if (hit.type !== 'vm' || !hit.entity) {
    const page = hit.page || (hit.action && hit.action.page), what = !hit.query && page && NAV_ITEMS[page] ? NAV_ITEMS[page].desc : '';
    box.innerHTML = `<p class="pal-prev-h">${esc(hit.label)}</p><p class="muted-sub">${esc([plainSub(hit), what].filter(Boolean).join('. ') || PAL_TYPE[hit.type] || '')}</p>
      <div class="pal-actions"><button class="btn btn-primary btn-sm" type="button" data-pal-open>${hit.type === 'action' ? 'Thực hiện' : 'Mở'}</button></div>`;
    return;
  }
  const key = `${hit.entity.vcenterKey}|${hit.entity.name}`;
  const draw = (d, note) => { box.innerHTML = palActionsHtml(hit, d) + (note ? `<p class="muted-sub">${esc(note)}</p>` : '') + vmQuickHtml(d, hit); refreshIcons(); };
  if (palPrev.cache.has(key)) { draw(palPrev.cache.get(key)); return; }
  draw(null);
  palPrev.timer = setTimeout(async () => {
    try {
      const d = await api.entities.vmCard({ query: { name: hit.entity.name, vcenter: hit.entity.vcenterKey } });
      if (seq !== palPrev.seq) return;
      // another VM with the same name (or vCenter) answered: keep the hit's own fields, never copy that VM's IP
      const ip0 = (hit.vm && hit.vm.ips || [])[0];
      if (d.vcenterKey !== hit.entity.vcenterKey || (ip0 && !(d.ips || []).includes(ip0))) { draw(null, 'Nhiều VM trùng tên — mở thẻ VM để xem đủ'); return; }
      palPrev.cache.set(key, d);
      draw(d);
    } catch (err) { if (seq === palPrev.seq) draw(null, 'Không tải được chi tiết'); }
  }, 200);
}

function palActionsHtml(hit, d) {
  const hv = hit.vm || {}, ent = hit.entity;
  const ip = ((d && d.ips) || hv.ips || [])[0] || '', host = (d && d.config ? d.config.guestHostname : hv.guestHostname) || '';
  const cp = (v, label) => v ? `<button class="btn btn-secondary btn-sm" type="button" data-pal-copy="${esc(v)}">${label}</button>` : '';
  return `<div class="pal-actions"><button class="btn btn-primary btn-sm" type="button" data-pal-open>Mở thẻ VM</button>
    ${cp(ip, 'Sao chép IP')}${cp(ent.name, 'Sao chép tên')}${cp(host, 'Sao chép hostname')}
    ${ip && navItemVisible('assets-ip') ? `<a class="btn btn-secondary btn-sm" href="${esc(homeLink('assets-ip', `ip=${encodeURIComponent(ip)}`))}">Tra IP</a>` : ''}
    ${featureOn('backup') ? `<a class="btn btn-secondary btn-sm" href="${esc(enCoverageHref(ent.name, ent.vcenterKey))}">Độ phủ backup</a>` : ''}
    <span class="muted-sub" id="palCopyMsg" role="status"></span></div>`;
}

async function palPreviewClick(e) {
  if (e.target.closest('[data-pal-open]')) { palGo(palState.active); return; }
  if (e.target.closest('a[href]')) { palState.picked = true; $('#palDialog').close(); return; }
  const b = e.target.closest('[data-pal-copy]');
  if (!b) return;
  let msg;
  try { await navigator.clipboard.writeText(b.dataset.palCopy); msg = 'Đã sao chép'; } catch (err) { msg = 'Không sao chép được — chọn chữ để sao chép'; }
  const m = $('#palCopyMsg'); if (m) m.textContent = msg;
}

function palQuery() {
  const raw = $('#palInput').value.trim();
  const q = raw.toLowerCase();
  const local = palActions(q).concat(palPages(q));
  clearTimeout(palState.timer);
  palShow(local.slice(0, 20), q.length < 2 ? undefined : 'Đang tìm…');
  if (q.length < 2) return;
  const seq = ++palState.seq;
  palState.timer = setTimeout(async () => {
    try {
      const r = await api.entities.search({ query: { q: raw } });
      if (seq !== palState.seq) return;
      palShow(r.items.concat(local).slice(0, 40));
    } catch (err) { if (seq === palState.seq && !local.length) palShow([], 'Không tải được kết quả — thử lại.'); }
  }, 250);
}

function palKeys(e) {
  const n = palState.items.length;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!n) return;
    palState.active = (palState.active + (e.key === 'ArrowDown' ? 1 : n - 1)) % n;
    $$('#palList .pal-item').forEach((li, i) => { li.classList.toggle('active', i === palState.active); li.setAttribute('aria-selected', i === palState.active); });
    const cur = $$('#palList .pal-item')[palState.active]; if (cur) cur.scrollIntoView({ block: 'nearest' });
    palPreview();
  } else if (e.key === 'Enter') { e.preventDefault(); palGo(palState.active); }
}

function palGo(i) {
  const it = palState.items[i];
  if (!it) return;
  palState.picked = true;
  $('#palDialog').close();
  if (it.entity) { setPendingVia('search'); location.hash = uiEntityHref(it.entity.type, it.entity.name, it.entity.vcenterKey, it.entity.id); return; }
  if (it.action) {
    Promise.resolve(it.action.page ? goPage(it.action.page, undefined, 'search') : true).then(ok => { if (ok) setTimeout(() => it.action.run && it.action.run(), 300); });
    return;
  }
  if (it.page && it.query) { setPendingVia('search'); location.hash = homeLink(it.page, it.query); }
  else if (it.page) goPage(it.page, undefined, 'search');
}

document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) {
    if (!currentUser) return;
    e.preventDefault();
    const dlg = $('#palDialog');
    if (dlg && dlg.open) dlg.close(); else openPalette();
  }
});

/* Dell OME block of the physical server card (G4c): status, iDRAC, warranty, link to Vận hành → Phần cứng. */
function enOmeHtml(o) {
  if (!o) return '';
  const lv = (UI_LEVELS[o.level] || UI_LEVELS.info);
  const w = o.warranty || {};
  const idrac = o.idracUrl ? `<a href="${esc(o.idracUrl)}" target="_blank" rel="noopener noreferrer">${esc(o.idracIp)}</a>` : esc(o.idracIp || '—');
  const dell = w.dellEnd ? `${esc(spDateSafe(w.dellEnd))}${w.daysLeft != null ? ` <span class="muted-sub">${w.daysLeft < 0 ? `hết ${uiNumber(-w.daysLeft)} ngày trước` : `còn ${uiNumber(w.daysLeft)} ngày`}</span>` : ''}` : 'Chưa có dữ liệu';
  const href = uiHwHref(o);
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Dell OME ${uiPill(lv[0], lv[1])}</div>
      <p class="panel-sub">${esc([o.name, o.model, o.powerText].filter(Boolean).join(' · '))}</p></div>
      <div class="panel-toolbar"><a class="btn btn-ghost btn-sm" href="${esc(href)}"><i data-lucide="server-cog"></i>Chi tiết phần cứng</a></div></div>
    ${o.reasons && o.reasons.length ? `<ul class="en-links">${o.reasons.slice(0, 6).map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    ${enDl([['iDRAC', idrac], ['Ổ dự báo hỏng', esc(uiNumber(o.disksPredictive || 0))],
            ['Firmware lệch baseline', o.firmware && o.firmware.baselineConfigured === false ? 'Chưa cấu hình baseline' : esc(uiNumber((o.firmware || {}).behind || 0))],
            ['Bảo hành Dell đến', dell], ['Chênh lệch với Opex', w.case ? `${esc(w.caseLabel)} <span class="muted-sub mono">${esc(w.code)}</span>` : 'Không có'],
            ['Hệ điều hành', esc(o.os || '—')]])}</section>`;
}
