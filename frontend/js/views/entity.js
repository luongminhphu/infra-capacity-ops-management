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

const EN_TIPS = { 'RPO (giờ)': 'Khoảng dữ liệu tối đa được phép mất: phải có bản backup thành công trong số giờ này.', NAA: 'Mã định danh chuẩn của LUN trên mảng lưu trữ.',
  instanceUuid: 'Mã định danh VM do vCenter cấp.', 'UUID phần cứng': 'Mã định danh máy do phần cứng báo (BIOS UUID).', 'Discovery vCenter': 'Host Zabbix được tạo tự động từ vCenter.' };
const enDl = (pairs) => `<dl class="sp-dl en-dl">${pairs.map(([l, v]) => `<div class="sp-dl-item"><dt>${esc(l)}${EN_TIPS[l] ? uiInfo(EN_TIPS[l], l) : ''}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
const EN_SEV = { critical: ['crit', 'VƯỢT NGƯỠNG', 'Nghiêm trọng'], warning: ['warn', 'THEO DÕI'], info: ['na', 'Thông tin'] };

async function renderEntityView() {
  const mount = $('#entityMount');
  if (!mount) return;
  let p = entityParams();
  let hash0 = location.hash;                   // the user may leave while we await: never write into / re-route another page
  if (['datastore', 'ci'].includes(p.type) ? !/^\d+$/.test(p.id) : !p.name) { mount.innerHTML = uiEmpty('Chưa chọn đối tượng — tìm bằng Ctrl + K.'); return; }
  mount.innerHTML = uiNote('Đang tải…');
  mount.enD = null;                       // late answers of the previous card must not draw into this one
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
    if (err.status !== 404) {      // a failed read is not a missing object
      mount.innerHTML = `<section class="panel">${uiError(err.message, 'data-en-reload')}</section>`;
      mount.querySelector('[data-en-reload]').onclick = () => renderEntityView();
      return;
    }
    mount.innerHTML = `<section class="panel">${uiError(err.message, '', `<button class="btn btn-secondary btn-sm" type="button" data-en-find><i data-lucide="search"></i>Tìm đối tượng (Ctrl K)</button>
      <a class="btn btn-ghost btn-sm" href="#/assets">Về Kiểm kê</a>`, 'Không tìm thấy đối tượng', 'missing')}</section>`;
    const f = mount.querySelector('[data-en-find]');
    if (f) f.onclick = () => openPalette();
    refreshIcons();
    return;
  }
  const kind = p.type === 'ci' ? (EN_CI_TYPE[d.type] || d.type).replace(/^./, c => c.toUpperCase()) : EN_KIND[p.type];
  // D2: every card sits under Kiểm kê (not lit when the user cannot see that entry)
  const assets = MENU.flatMap(g => g.entries).find(e => e.key === 'assets');
  if (assets && assets.tabs.some(([id]) => navItemVisible(id))) navMarkEntry('assets');
  navEntityTitle(kind, d.name);
  mount.enD = d;                                   // late answers (events, health score) only apply to the card still shown
  mount.innerHTML = enCardHtml(mount, p, d);
  const back = mount.querySelector('[data-en-back]');
  if (back) back.onclick = () => { if (history.length > 1) history.back(); else location.hash = '#/assets'; };
  refreshIcons();
  enRecent(p, d);
  xcBindActions(mount, () => renderEntityView());   // Đối soát: Bỏ qua… / Đã xử lý
  enGraphBind(mount);
  if (mount.enAreas.some(a => a.key === 'events')) enTimeline(mount, d, d.ci.id);
  if (mount.enAreas.some(a => a.key === 'score')) enScore(mount, d);
  const jump = mount.enAreas.find(a => a.key === mount.enJump);
  if (jump && !jump.state) enJumpTo(mount);         // a late area scrolls once its answer is in
  const focus = mount.enOpen.focus && mount.querySelector(`.en-area[data-en-key="${mount.enOpen.focus}"]`);
  if (focus) focus.focus();                         // a redraw of the same card (gán hệ thống, đối soát)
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

window.addEventListener('ico:navigated', () => {
  const mount = $('#entityMount');
  if (mount) mount.enOpen = null;                // a new visit, also to the same object (enCardHtml)
});
document.addEventListener('focusin', (e) => {
  const area = e.target.closest && e.target.closest('#entityMount .en-area');
  if (area && $('#entityMount').enOpen) $('#entityMount').enOpen.focus = area.dataset.enKey;
});

/* The "Sự kiện & thay đổi" row from the open events of a CI. One full partition is one row: its open event is counted on the Zabbix row (`zabbix`), at the worse of the two levels. */
function enEventAreas(d, all, areas) {
  const zbx = areas.find(a => a.key === 'zabbix'), same = zbx && zbx.disk ? all.filter(x => x.source === 'guestdisk') : [];
  const open = all.filter(x => !same.includes(x)), worst = (l) => (l.length ? uiWorst(...l.map(x => x.level)) : ''), lv = worst(open);
  const link = (l) => (l.length && navItemVisible('incidents') ? enIncidentLink(l, worst(l)) : '');
  const top = homeCleanTitle((open.find(x => x.level === lv) || {}).title)      // the card title already says whose event it is
    .replace(new RegExp(`^((VM|Host|Cluster|Datastore|Máy chủ) )?${String(d.name).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}: `, 'i'), '');
  return {
    zabbix: same.length ? { ...zbx, lv: uiWorst(zbx.lv, ...same.map(x => x.level)), text: zbx.text.replace(/(?=<span)|$/, ' · Zabbix và sự kiện đang mở cùng báo'), action: link(same) } : null,      // before the muted note, if any
    events: { key: 'events', lv: lv || (same.length ? '' : 'ok'), tag: 'đã tính', open: open.length, action: link(open),
      text: (open.length ? esc(`${fmtInt(open.length)} sự kiện đang mở, nặng nhất: ${top}`)
        : same.length ? 'Sự kiện đang mở duy nhất đã tính ở Giám sát Zabbix' : 'Không có sự kiện đang mở')
        + (d.type === 'cluster' ? ' <span class="muted-sub">Chỉ sự kiện của riêng cluster, không gồm host và datastore.</span>' : '') } };
}

/* Event timeline (G5) + change log (G6) of this CI, in the "Sự kiện & thay đổi" area; a failed load shows an error with a retry. */
function enTimeline(mount, d, ciId) {
  const gone = () => mount.enD !== d;   // the user moved on, or the card was redrawn
  const fail = (err) => { if (!gone()) enAreaFailed(mount, 'events', err, () => enTimeline(mount, d, ciId)); };
  Promise.all([api.cmdb.ciTimeline(ciId), api.cmdb.ciChanges(ciId)]).then(([t, c]) => {
    if (gone()) return;
    const ev = enEventAreas(d, t.open, mount.enAreas);
    if (ev.zabbix) enAreaUpdate(mount, ev.zabbix);
    const panels = `<section class="panel" id="enTimeline"><div class="panel-title" role="heading" aria-level="2">Timeline sự kiện</div>
      <p class="panel-sub">Lịch sử mở / nặng hơn / hết của sự kiện, gồm cả sự kiện đã đóng, và lần đặt / dời / gỡ thiết bị khỏi tủ. Số "đang mở" ở hàng này chỉ đếm sự kiện còn mở. Mỗi điểm là sự kiện / thay đổi trong cùng giờ; hình theo mức; bấm điểm để mở.</p>
      ${uiTimelineHtml({ table: incEventsHtml(t.items, true) })}</section>
      ${!c.items ? '' : `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Thay đổi gần đây</div>
        <div class="panel-toolbar"><a class="btn btn-secondary btn-sm" href="${esc(homeLink('changes', `q=${encodeURIComponent(d.name)}&days=90`))}">Nhật ký thay đổi</a></div></div>${chgListHtml(c.items)}</section>`}`;
    enAreaUpdate(mount, { ...ev.events, body: panels });
    const tl = mount.querySelector('#enTimeline');
    uiTimelineDraw(tl, ['Sự cố', 'Thay đổi', 'Cảnh báo / sự kiện'], [
      ...t.items.map(e => incEventPoint(e, e.incidentId ? 0 : e.source === 'dcim' ? 1 : 2)), ...(c.items || []).filter(x => x.at).map(x => incChangePoint(x, 1))].filter(x => x.t));
    refreshIcons();
  }, fail).catch(err => { fail(err); throw err; });   // a render error is a bug: still reported, and the row says so
}

/* Health score of a cluster card: a second late answer. */
async function enScore(mount, d) {
  const gone = () => mount.enD !== d;
  let x;
  try { x = await hsIntoEntity({ ci: d.id }); } catch (err) { if (!gone()) enAreaFailed(mount, 'score', err, () => enScore(mount, d)); return; }
  if (gone()) return;
  const worst = x && x.components.flatMap(c => c.issues).filter(i => i.page)
    .sort((a, b) => (a.page === 'infra-snap') - (b.page === 'infra-snap') || uiLevelCmp(a.level, b.level))[0];      // same rule as Điều hành: a lone snapshot never leads
  enAreaUpdate(mount, x ? { key: 'score', lv: x.level, action: worst && navItemVisible(worst.page) ? enNavBtn(worst.page, `Mở ${NAV_ITEMS[worst.page].label}`) : '', text: esc(`${uiNumber(x.score, 1)}/100 (không tính mất 1 host) · ${hsTop(x)}`), body: `<section class="panel">${hsBreakdownHtml(x)}</section>` }
    : { key: 'score', tag: 'chưa có dữ liệu', text: 'Cluster này chưa có điểm sức khoẻ' });
  refreshIcons();
}

const enCap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const enAgentsIn = (a, state) => (a && a.cells ? a.cols.filter(c => (a.cells[c.code] || {}).state === state).map(c => c.label) : []);
const enFindingLv = (f) => f.level || (EN_SEV[f.severity] || ['na'])[0];
/* Levels of the VM areas (enVmAreas), worst of each key wins; why = the reason shown when that level is not AN TOÀN. "Not applicable" marks add nothing. */
function enVmParts(d) {
  const out = [], add = (key, lv, why = '', disk = false) => { if (lv && lv !== 'na') out.push({ key, lv, why, disk }); };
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
    if (lv && lv !== 'ok') { const x = disks.find(y => y.level === lv); add('zabbix', lv, `phân vùng ${x.fs === '/' ? 'gốc (/)' : x.fs} đã dùng ${enPct(x.usedPct)}`, true); }
  }
  return out;
}
function enFindings(fs) {
  if (!fs.length) return '<p class="qt-ok">Không có phát hiện tuân thủ.</p>';
  return `<ul class="home-list">${fs.map(f => `<li class="home-item"><div class="home-item-main">${f.level ? uiLevelPill(f.level) : uiPill(...(EN_SEV[f.severity] || ['na', f.severity]))}
    <b>${esc(f.typeLabel)}</b> <span class="muted-sub sr-inline mono">${esc(f.code || '')}</span>
    <p class="home-item-detail">${esc(f.metric || '')} — ${esc(f.recommendation || '')}</p></div></li>`).join('')}</ul>`;
}

/* ---------- areas of the other cards: the backend's own levels, nothing recomputed (PLAN D1) ---------- */
const enLv = (lv) => (lv && lv !== 'na' && lv in UI_LEVEL_RANK ? lv : '');
const enWorstLv = (levels) => { const real = levels.map(enLv).filter(Boolean); return real.length ? uiWorst(...real) : ''; };
const enPanel = (title, html) => `<section class="panel">${title ? `<div class="panel-title" role="heading" aria-level="2">${title}</div>` : ''}${html}</section>`;

function enImpactArea(d, kind, skip, target) {
  return d.ci ? { key: 'impact', tag: 'tác động', text: esc(enImpactText(d.ci.impact, kind)), body: enCiHtml(d.ci, skip, target) }
    : { key: 'impact', tag: 'chưa có dữ liệu', text: esc(`${enCap(kind)} chưa có trong sổ CI`) };
}

function enContentionArea(ct, off, offText, plan) {
  const figures = ct && ct.readyPct !== undefined ? [['chờ CPU', ct.readyPct, 'Ready'], ['chờ đồng bộ vCPU', ct.costopPct, 'co-stop']] : [];
  const text = ct ? [...figures.filter(f => f[1] !== null && f[1] !== undefined).map(([l, v, term]) => `${l} ${ctnN(v, 2)}\u00a0% (${term})`), `độ trễ disk ${ctnN(ct.latencyMs)} ms`].join(' · ') : '';
  const lv = enLv(ct && ct.level);
  return { key: 'contention', lv, tag: off ? 'không áp dụng' : 'chưa có dữ liệu',
    text: ct ? (lv && lv !== 'ok' && (ct.reasons || []).length ? esc([ct.reasons.join('; '), ctnCauses(ct)].filter(Boolean).join('. Nguyên nhân: ')) : esc([text, ctnCauses(ct), ct.cut && ct.cut.text].filter(Boolean).join(' · ')))
      + uiInfo('CPU ready: thời gian vCPU chờ được cấp CPU thật. Co-stop: chờ giữa các vCPU của cùng máy. Balloon và swap: host lấy lại RAM của VM.', 'Số đo nghẽn')
      : esc([off ? offText : 'Chưa có số đo', plan && plan.steps.length ? plan.steps[0].text : ''].filter(Boolean).join(' · ')),
    action: ct ? enNavA('cap-contention', `q=${encodeURIComponent(ct.name)}`, 'Mở Hiệu suất VM') : enNavBtn('cap-contention', 'Mở Hiệu suất VM'), body: enContentionHtml(ct, plan) };
}

/* "Cấu hình" of a VM / host: compliance findings (VM only; a host shows them under Capacity) and the baseline rules. */
function enConfigArea(d, findings) {
  const cfg = d.cfgFindings || [], open = cfg.filter(f => !f.exception), excepted = cfg.length - open.length;
  const sev = findings.filter(f => enFindingLv(f) !== 'na').length, info = findings.length - sev;
  return { key: 'config', lv: enWorstLv([...findings.map(enFindingLv), ...open.map(f => f.level)]) || 'ok',
    text: esc([sev ? `${fmtInt(sev)} phát hiện tuân thủ` : '', open.length ? `${fmtInt(open.length)} cấu hình chưa đạt` : '', info ? `${fmtInt(info)} phát hiện mức thông tin` : '',
      excepted ? `${fmtInt(excepted)} ngoại lệ được chấp nhận` : ''].filter(Boolean).join(' · ') || 'Không có phát hiện'),
    action: cfg.length ? enNavA('infra-config', `q=${encodeURIComponent(d.name)}`, 'Mở Lệch cấu hình') : findings.length ? enNavA('compliance', `q=${encodeURIComponent(d.name)}`, 'Xem phát hiện') : '' };
}

function enOmeArea(o) {
  if (!o) return { key: 'ome', tag: 'chưa có dữ liệu', text: 'Không có dữ liệu Dell OME cho máy này' };
  // name the failed part, not the roll-up "Trạng thái OME …" that only repeats the pill
  const parts = (o.reasons || []).filter(r => !/^Trạng thái OME/.test(r)), why = parts.length ? parts : o.reasons || [];
  const text = why.slice(0, 2).map(r => r.replace(/\.$/, '')).join('; ') + (why.length > 2 ? ` và ${fmtInt(why.length - 2)} lỗi khác` : '');
  return { key: 'ome', lv: enLv(o.level), tag: 'chưa rõ', text: `${esc(text || [o.model, o.powerText].filter(Boolean).join(' · ') || 'Có trong Dell OME')} ${hwWarrantyPill(o.warranty)}`, body: enOmeHtml(o),
    action: why.length ? enNavA('home', 'source=hardware', 'Việc phần cứng trong Inbox') : '' };
}

/* VM table of a host / datastore card: one summary sentence, the table inside; IP next to the name (rule 9). */
function enVmsArea(name, vms, head, row) {
  return { key: 'vms', name, tag: `${fmtInt(vms.length)} VM`, text: vms.length ? `${fmtInt(vms.length)} VM, ${fmtInt(vms.filter(v => v.powerOn).length)} đang bật` : 'Không có VM',
    body: vms.length ? enPanel('', `<div class="table-scroll"><table class="data-table" data-ui-sort><thead><tr>${head}</tr></thead><tbody>${vms.map(row).join('')}</tbody></table></div>`) : '' };
}

/* Warranty / Opex rows; the caller adds the area only when the backend sent a list (Chi phí permission). */
function enWarrantyArea(list, empty) {
  const items = list.map(x => `<li class="home-item"><div class="home-item-main">
    <a class="home-item-title" href="${esc(homeLink('spend-opex', `code=${encodeURIComponent(x.code)}`))}">${esc(x.code)} — ${esc(x.title)}</a>
    <p class="home-item-detail">Serial ${esc(x.serial)} · hết hạn ${esc(uiDate(x.endDate))} · ${esc(x.statusLabel)}${x.matchedBy === 'name' ? ' ' + uiTag('ghép theo tên', 'Host không báo serial: ghép theo tên host khai trong Opex') : ''}</p></div></li>`).join('');
  return { key: 'devices', tag: list.length ? `${fmtInt(list.length)} khoản` : 'chưa khai', text: list.length ? esc(list.map(x => `${x.code} hết hạn ${uiDate(x.endDate)}`).join(' · ')) : empty,
    body: list.length ? enPanel('', `<ul class="home-list">${items}</ul>`) : '' };
}

function enHostAreas(d, p) {
  const c = d.capacity || {}, o = c.overall, cl = d.clusterStatus, fs = d.findings || [];
  const sev = fs.filter(f => enFindingLv(f) !== 'na').length;
  const out = [{ key: 'capacity', lv: enWorstLv([o && o.cls, ...fs.map(enFindingLv)]), tag: 'chưa có dữ liệu',
    text: esc([o ? `CPU ${fmtNum(c.cpuPct || 0, 0)}\u00a0%, RAM ${fmtNum(c.ramPct || 0, 0)}\u00a0% của ngưỡng` : 'Chưa có số đo',
      sev ? `${fmtInt(sev)} phát hiện theo ngưỡng` : ''].filter(Boolean).join(' · ')),
    action: enNavBtn('dashboard', 'Mở Capacity'), body: fs.length ? enPanel('Phát hiện tuân thủ', enFindings(fs)) : '' },
    ...(d.cfgFindings ? [{ ...enConfigArea(d, []), body: enConfigHtml(d.cfgFindings) }] : [])];
  if (d.ome) out.push(enOmeArea(d.ome));
  out.push(enContentionArea(d.contention, false, ''));
  if (d.paths !== undefined) out.push(enPathsArea(d.paths));      // absent: not an ESXi host
  if (cl) out.push({ key: 'cluster', tag: `${fmtInt(cl.hosts)} host`, action: uiEntityLink('cluster', cl.name, d.vcenterKey), text: esc(`${cl.name}: ${fmtInt(cl.hosts)} host, ${fmtInt(cl.vms)} VM, capacity ${String(cl.overall.text).toLowerCase()}${
    cl.overall.cls !== 'crit' && buildHostRows().some(h => h.cluster === cl.name && h.vcenterKey === d.vcenterKey && h.overall.cls === 'crit') ? ' (tổng), có host vượt ngưỡng' : ''}`),
    body: enPanel(`Cluster ${esc(cl.name)} ${uiPill(cl.overall.cls, cl.overall.text)}`, enDl([['Host', enVal(cl.hosts)], ['VM', enVal(cl.vms)], ['CPU', enPct(cl.cpuPct)], ['RAM', enPct(cl.ramPct)],
      ['HA', cl.ha === true ? 'Bật' : cl.ha === false ? 'Tắt' : '—'], ['DRS', cl.drs === true ? 'Bật' : cl.drs === false ? 'Tắt' : '—']])) });
  out.push(enVmsArea('VM trên host', d.vms, '<th>VM</th><th>Bật / tắt</th><th class="num">vCPU</th><th class="num">RAM (GB)</th><th>IP</th>',
    v => `<tr><td>${uiEntityLink('vm', v.name, d.vcenterKey, false)}</td><td>${uiPower(v.powerOn)}</td><td class="num">${enVal(v.vcpu)}</td><td class="num">${enVal(v.ramGB)}</td><td>${enVal(v.ip)}</td></tr>`));
  if (d.devices) out.push(enWarrantyArea(d.devices, 'Chưa có khoản Opex nào khai báo thiết bị này (Opex → Thiết bị liên quan → tên host).'));
  out.push(enImpactArea(d, 'host', 'hosted_on:in', enOutageTarget(p, d)));
  return out;
}

// level and name of each kind of problem path
const EN_LUN_LEVEL = { lost: 'bad', degraded: 'warn', single: 'warn', unused: 'warn' };
const EN_LUN_KIND = { lost: 'Mất đường', degraded: 'Mất một phần', single: 'Chỉ một đường', unused: 'Không còn datastore' };
/* Host → LUN paths (VC-5): the problem LUNs stand out, else one line; null = no current reading. */
function enPathsArea(p) {
  if (!p) return { key: 'paths', tag: 'chưa đo', text: 'Chưa đo đường tới LUN' };
  const at = `đọc lúc ${uiDateTime(p.at, 'short')}`;
  if (!p.problems.length) return { key: 'paths', lv: 'ok', tag: 'không có lỗi', text: esc(`${fmtInt(p.luns)} LUN, không có lỗi đường nào thấy qua hai lần đọc, ${at}`) };
  const n = p.problems.length + p.more;
  return { key: 'paths', lv: enWorstLv(p.problems.map(r => EN_LUN_LEVEL[r.kind])), tag: 'cần xem', text: esc(`${fmtInt(n)} / ${fmtInt(p.luns)} LUN cần xem, ${at}`),
    body: enPanel('', `<div class="table-scroll"><table class="data-table"><thead><tr><th>Tình trạng</th><th>LUN</th><th class="num">Đường sống</th><th>Datastore</th><th class="num">VM</th></tr></thead><tbody>${p.problems.map(r => `<tr>
      <td>${uiLevelPill(EN_LUN_LEVEL[r.kind])} ${EN_LUN_KIND[r.kind]}</td><td class="mono">${esc(r.lun)}</td><td class="num">${fmtInt(r.up)}/${fmtInt(r.total)}</td><td>${r.datastore ? uiDsLink(r.datastore) : '—'}</td><td class="num">${enVal(r.vms)}</td></tr>`).join('')}</tbody></table></div>
      ${p.more ? `<p class="muted-sub">Còn ${fmtInt(p.more)} LUN khác.</p>` : ''}`) };
}

function enServerAreas(d) {
  const x = d.xcheck, out = [enOmeArea(d.ome)];
  if (x) out.push({ key: 'xcheck', lv: enWorstLv(x.findings.map(f => f.level)), tag: x.findings.length ? 'thông tin' : 'không có phát hiện',
    text: x.findings.length ? `${fmtInt(x.findings.length)} phát hiện đối soát` : 'Các nguồn khớp nhau', body: xcDeviceHtml(x) });
  out.push({ key: 'hosts', tag: `${fmtInt(d.hosts.length)} host`, text: d.hosts.length ? esc(d.hosts.map(h => h.name).slice(0, 3).join(', ')) : 'Không có host ảo hoá nào báo serial này',
    body: d.hosts.length ? enPanel('', `<ul class="en-links">${d.hosts.map(h => `<li>${uiEntityLink('host', h.name, h.vcenterKey, false)}
      <span class="muted-sub">${esc(h.vcenterKey)} · cluster ${esc(h.cluster || '—')}</span></li>`).join('')}</ul>`) : '' });
  const assets = d.dcAssets || [];
  out.push({ key: 'dcassets', tag: `${fmtInt(assets.length)} thiết bị`, text: assets.length ? esc(assets.map(a => a.deviceId || a.model || '—').join(', ')) : 'Không có trong danh sách Thiết bị Data Center',
    action: assets.length ? enNavBtn('dc-assets', 'Mở Thiết bị Data Center') : '',
    body: assets.length ? enPanel('', `<div class="table-scroll"><table class="data-table"><thead><tr><th>Thiết bị</th><th>Model</th><th>Asset tag</th>
      <th>Vị trí</th><th>Đưa vào dùng</th></tr></thead><tbody>${assets.map(a => `<tr><td>${esc(a.deviceId || '—')}</td>
      <td>${esc([a.brand, a.model].filter(Boolean).join(' ') || '—')}</td><td>${esc(a.assetTag || '—')}</td><td>${esc(a.location || '—')}</td>
      <td>${esc(uiDate(a.acquiredOn))}</td></tr>`).join('')}</tbody></table></div>`) : '' });
  if (d.opex) out.push(enWarrantyArea(d.opex, 'Chưa có khoản Opex nào khai serial này.'));
  out.push(enImpactArea(d, 'máy chủ'));
  return out;
}

function enDatastoreAreas(d, p) {
  const c = d.capacity || { usedPct: null }, used = c.usedPct === null ? '' : `Đã dùng ${fmtNum(c.usedPct, 1)}\u00a0%`;
  return [{ key: 'capacity', lv: enLv(d.level), tag: 'chưa có dữ liệu', text: esc((d.levelReasons || []).join('; ') || used || 'Chưa có số đo'),
    action: enNavA('infra-ds', `q=${encodeURIComponent(d.name)}`, 'Mở Datastore') },
    enVmsArea('VM trên datastore', d.vms, '<th>VM</th><th>IP</th><th>Bật / tắt</th>',
      v => `<tr><td>${uiEntityLink('vm', v.name, v.vcenterKey, false)}</td><td class="mono">${esc(v.ip || '—')}</td><td>${uiPower(v.powerOn)}</td></tr>`),
    enImpactArea(d, 'datastore', 'stored_on:in', enOutageTarget(p, d))];
}

/* Capacity of a cluster card from the rows the Capacity page already built (core.js): same figures, nothing recomputed. */
/* {row, n1} of a cluster card from the Capacity page's rows; row is undefined outside the selected vCenter. */
function enClusterRow(d) {
  const vc = (d.attrs || {}).vcenterKey || '';
  const h = evaluateHaHeadroom().find(x => x.cluster === d.name && x.vcenterKey === vc);
  return { row: buildClusterRows().find(r => r.name === d.name && r.vcenterKey === vc), n1: h && h.eligible ? capHa(h) : null };
}

function enClusterCapacity(d) {
  const pc = (v) => (isFinite(v) ? enPct(v) : '—');
  const { row, n1 } = enClusterRow(d);
  const action = enNavBtn('dashboard', 'Mở Capacity');
  if (!row) return [{ key: 'capacity', tag: 'ngoài phạm vi', text: 'Cluster này không có trong phạm vi đang chọn (vCenter)', action }];
  const m = row.model, x = (v) => (isFinite(v) ? fmtX(v) : '—');
  const hot = buildHostRows().filter(h => h.cluster === d.name && h.vcenterKey === ((d.attrs || {}).vcenterKey || '') && h.overall.cls === 'crit');
  const hotText = hot.length ? `${fmtInt(hot.length)} host vượt ngưỡng: ${hot.slice(0, 3).map(h => uiEntityLink('host', h.host, h.vcenterKey, false)
    + esc(` ${[['CPU', h.cpuStatus, h.cpuPct], ['RAM', h.ramStatus, h.ramPct]].filter(k => k[1].cls === 'crit').map(k => `${k[0]} ${pc(k[2])}`).join(', ')}`)).join(' · ')}${hot.length > 3 ? ' …' : ''} · ` : '';
  return [{ key: 'capacity', lv: uiWorst(row.overall.cls, ...(n1 ? [n1.level] : []), ...(hot.length ? ['crit'] : [])), action,
    text: hotText + esc(`CPU ${pc(m.cpuPct)}, RAM ${pc(m.ramPct)} của ngưỡng · ${n1 ? `mất 1 host: CPU ${pc(n1.cpuPct)}, RAM ${pc(n1.ramPct)}` : 'chưa đủ host để tính N+1'} · ${fmtInt(row.hosts)} host`),
    body: enPanel('', enDl([['Số host', enVal(row.hosts)], ['VM', enVal(row.vms)], ['CPU (theo ngưỡng)', pc(m.cpuPct)], ['RAM (theo ngưỡng)', pc(m.ramPct)],
      ['Overcommit CPU', x(m.cpuOvercommit)], ['Overcommit RAM', x(m.ramOvercommit)],
      ['Mất 1 host (N+1)', n1 ? `CPU ${pc(n1.cpuPct)} · RAM ${pc(n1.ramPct)} ${uiLevelPill(n1.level)}` : 'chưa đủ host']])) }];
}

/* Registry card (cluster, DC asset, storage array / volume, retired objects). The cluster's level comes from its health score. */
function enCiAreas(d, p) {
  const score = d.type === 'cluster' && uiCan('capacity') ? [enLoading('score'), ...enClusterCapacity(d)] : [];
  return [...score, enImpactArea(d, 'đối tượng', undefined, enOutageTarget(p, d))];
}

const EN_COVER = { protected: ['ok', 'AN TOÀN', 'Có backup'], failing: ['warn', 'THEO DÕI', 'Có job nhưng lỗi'], unprotected: ['crit', 'VƯỢT NGƯỠNG', 'Chưa backup'] };
const enCoverPill = (b) => { const cv = EN_COVER[b.coverage]; return cv ? uiPill(...cv) : uiPill('na', 'Không xác định'); };
const enCoverageHref = (name, vc) => homeLink('bk-coverage', `cq=${encodeURIComponent(name)}&state=all${vc ? `&vc=${encodeURIComponent(vc)}` : ''}`);
const enOwnerRows = (s) => [['Owner', s.ownerEmail ? `${esc(s.ownerName || '')} <span class="mono">${esc(s.ownerEmail)}</span>` : uiTag('Chưa có owner')],
  ...(s.deputyEmail ? [['Owner dự phòng', `${esc(s.deputyName || '')} <span class="mono">${esc(s.deputyEmail)}</span>`]] : [])];
/* The other facts of a system, on the VM card and on Tra IP. */
const enSystemRows = (s) => [...((s.supportEmails || []).length || s.supportName ? [['Support (đội dự án)', `${esc(s.supportName || '')}${(s.supportEmails || []).map(e => ` <span class="mono">${esc(e)}</span>`).join(',')}${s.supportContact ? `<span class="muted-sub">${esc(s.supportContact)}</span>` : ''}`]] : []),
  ['Dự án · phòng ban', esc([s.project, s.department].filter(Boolean).join(' · ') || '—')], ['Mức quan trọng', uiTag(s.criticalityLabel)]];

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
  const resp = !uiCan('owners') ? [] : sys ? [['Hệ thống', uiSystemLink(sys.id, sys.name)], ...enOwnerRows(sys)] : [['Hệ thống', uiTag('Chưa gán hệ thống')]];
  const inf = d && d.infra, sv = inf && inf.server, ds = inf && inf.datastore, st = ds && ds.storage;
  const pv = ds && ((((d.storagePath || []).find(h => h.datastore === ds.name) || {}).volumes || [])[0]);      // the asset register links the volume at its next build
  const where = [['vCenter · cluster', `${esc(vc || '—')} › ${uiEntityLink('cluster', cluster, vc, false)}`],
    ['Host', host ? uiEntityLink('host', host, vc, false) : '—'],
    ...(d ? [['Máy chủ vật lý', sv ? `${enServerLink(sv.serial)}${sv.model ? ' ' + esc(sv.model) : ''}${sv.level ? ' ' + uiLevelPill(sv.level) : ''}` : '—'],
      ['Datastore', ds ? `${uiDsLink(ds.name)}${(ds.others || []).length ? ` ${uiTag('chính')}, ${ds.others.map(uiDsLink).join(', ')}` : ''}` : '—'],
      ['Volume › mảng', st ? [st, ...(st.others || [])].map(x => `${enCiLink(x.volumeId, x.volume)} › ${x.array ? enCiLink(x.arrayId, x.array) : '—'}`).join('<br>') : pv ? `${esc(pv.name)} › ${esc(pv.array)}` : '<span class="muted-sub">chưa ghép volume</span>']] : [])];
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
  // the card's own rules, without the events (they load on the card only): no overall level here
  // open events (palPreview reads them) are a part like on the card, so both show the same level
  const ev = d && d.openEvents, evLv = ev && ev.length ? uiWorst(...ev.map(x => x.level)) : '';
  const all = d ? enSeen(enVmAreas(d)).map(a => (a.key === 'events' && ev ? { key: 'events', lv: evLv, text: esc(`${fmtInt(ev.length)} sự kiện đang mở`) } : a)) : null;
  const areas = all && enBlock(all, true), need = areas && areas.map(enAreaName), top = areas && areas[0];      // worst first
  const note = d && !ev && d.ci ? ' (chưa tính sự kiện)' : '';
  const todo = need ? `<p>${top ? `${uiLevelPill(top.lv)} ${esc(enAreaName(top))}: ${top.text}<span class="muted-sub">${fmtInt(need.length)} phần cần xử lý: ${esc(need.join(', '))}${note}</span>`
    : `Chưa thấy phần nào cần xử lý <span class="muted-sub">${note}</span>`}</p>` : '';
  return `<div class="vq">${todo}${grp('Định danh', enDl([['VM', `<strong>${esc(name)}</strong> ${on === undefined || on === null ? '' : uiPower(on)}`], ...r.ident,
    ['vCPU · RAM · Disk', `${num(c ? c.vcpu : hv.vcpu, 'vCPU')} · ${num(c ? c.ramGB : hv.ramGB, 'GB')} · ${num(c ? c.diskProvGB : hv.diskProvGB, 'GB')}`]]))}${
    r.resp.length ? grp('Trách nhiệm', d ? enDl(r.resp) : load) : ''}${grp('Chạy ở đâu', enDl(r.where))}${grp('Bảo vệ', prot)}</div>`;
}

/* ---------- The one card frame (Cần xử lý · Thông tin · Các phần khác), each area exactly once ---------- */
/* VM → datastore → volume → array of every datastore holding data of the VM, with what each side measured (storage/chain.py). */
const EN_HOP_AT = { esxi: 0, path: 1, array: 2, qos: 2 };      // the box the slow segment belongs to
const EN_DISK_TYPES = { thin: 'Thin', thick: 'Thick', eager: 'Thick (eager)', rdmPhysical: 'RDM physical', rdmVirtual: 'RDM virtual', other: 'Khác' };
/* Virtual disks of a VM; null = not read yet (or two VMs of one name). */
function enDisksHtml(disks) {
  if (!disks || !disks.length) return '';
  return enPanel('Đĩa ảo', `<div class="table-scroll"><table class="data-table"><thead><tr><th>Đĩa</th><th class="num">GB</th><th>Loại</th><th>Datastore</th><th class="num">IOPS limit</th></tr></thead>
    <tbody>${disks.map(x => `<tr><td>${esc(x.name)}</td><td class="num">${uiNumber(x.gb, 1)}</td><td>${esc(EN_DISK_TYPES[x.type] || x.type)}${x.mode ? ` ${uiTag(x.mode.startsWith('independent') ? 'independent' : x.mode, x.mode)}` : ''}</td>
      <td>${x.datastore ? uiDsLink(x.datastore) : '—'}</td><td class="num">${x.iopsLimit ? fmtInt(x.iopsLimit) : 'Không đặt'}</td></tr>`).join('')}</tbody></table></div>`);
}

function enStorageArea(hops, d) {
  const ms = (v) => (v === null || v === undefined ? '—' : `${uiNumber(v, 1)}\u00a0ms`);
  const slow = hops.filter(h => h.at in EN_HOP_AT || h.at === 'unclear');
  const step = (kind, name, facts, cls = '') => `<li${cls ? ` class="${cls}"` : ''}><span class="muted-sub">${kind}</span><b>${name}</b>${facts.filter(Boolean).map(f => `<span>${f}</span>`).join('')}</li>`;
  const path = (h) => {
    const at = EN_HOP_AT[h.at];
    const vols = h.volumes.map((v, i) => step(v.kind === 'lun' ? 'LUN' : 'Volume', esc(v.name), [`trên mảng <a class="entity-link" href="#/health/storage?q=${encodeURIComponent(v.array)}">${esc(v.array)}</a>`,
      v.parent && `trong FlexVol ${esc(v.parent)}`, `mảng đo: đọc ${ms(v.latencyReadMs)}, ghi ${ms(v.latencyWriteMs)}`, v.sanMs === null ? '' : `truyền tới host ${ms(v.sanMs)}`,
      v.iops === null ? '' : `${fmtInt(v.iops)} IOPS`, `đọc lúc ${uiDateTime(v.readAt, 'short')}`], [i ? 'is-more' : '', at === 2 && v.array === h.arrayName ? 'is-slow' : ''].filter(Boolean).join(' ')));
    return `<div class="en-hop"><p>${uiTag(h.label)} ${esc(h.text)}${h.pusher ? ` ${esc(h.pusher)}.` : ''}</p>
      <ol class="en-hop-path">${step('Host ESXi', esc(d.host || '—'), [`hàng đợi ${ms(h.queueMs)}`, h.paths ? `đường tới LUN ${fmtInt(h.paths.up)}/${fmtInt(h.paths.total)}` : '', h.measuredAt ? `đo lúc ${uiDateTime(h.measuredAt, 'short')}` : ''], at === 0 ? 'is-slow' : '')}
        ${step('Datastore', uiDsLink(h.datastore), [h.usedGB === null ? '' : `VM dùng ${uiNumber(h.usedGB, 0)} GB`, h.iops == null ? '' : `VM này: ${fmtInt(h.iops)} IOPS${h.mbps === null ? '' : `, ${uiNumber(h.mbps, 1)} MB/s`}`,
          h.vmMs == null ? `thiết bị trả lời ${ms(h.deviceMs)}` : `VM chờ ${ms(h.vmMs)}`], at === 1 ? 'is-slow' : '')}
        ${vols.join('') || step('Volume', '—', ['không khớp volume nào của mảng đã khai'])}</ol>
      ${h.unmatched && h.volumes.length ? `<p class="muted-sub">${fmtInt(h.unmatched)} extent của datastore không khớp volume nào.</p>` : ''}</div>`;
  };
  const names = hops.map(h => `${h.datastore}${h.volumes.length ? ` → ${[...new Set(h.volumes.map(v => v.array))].join(', ')}` : ''}`).join(' · ');
  return { key: 'storage', tag: `${fmtInt(hops.length)} datastore`, text: esc(slow.length ? slow.map(h => `${h.datastore}: ${h.label.toLowerCase()}. ${h.text}`).join(' ') : names || 'Chưa có datastore trong dữ liệu mới nhất')
      + uiInfo('Độ trễ thiết bị và hàng đợi do ESXi đo, trung bình 15 phút của mọi VM trên host. Độ trễ volume do mảng tự đo lúc đọc. ICO không đọc SAN switch.', 'Số đo từng chặng'),
    action: enNavA('infra-path', `vm=${encodeURIComponent(d.name)}&vc=${encodeURIComponent(d.vcenterKey || '')}`, 'Xem sơ đồ'), body: (hops.length ? enPanel('', hops.map(path).join('')) : '') + enDisksHtml(d.vdisks) };
}

const EN_AREAS = { events: 'Sự kiện & thay đổi', backup: 'Backup', storage: 'Đường đi storage', agents: 'Agent tiêu chuẩn', sophos: 'Sophos', contention: 'Hiệu suất',
  zabbix: 'Giám sát Zabbix', config: 'Cấu hình & tuân thủ', itsm: 'Yêu cầu ServiceDesk', impact: 'Tác động & liên kết', capacity: 'Capacity', ome: 'Dell OME',
  paths: 'Đường tới LUN', xcheck: 'Đối soát dữ liệu', score: 'Điểm sức khoẻ', cluster: 'Cluster', hosts: 'Host ảo hoá trên máy', dcassets: 'Thiết bị Data Center', devices: 'Bảo hành / hợp đồng' };
const EN_KIND = { vm: 'VM', host: 'Host', server: 'Máy chủ vật lý', datastore: 'Datastore' };
// the areas (rows) a role may see; a key that is not here holds names only
const EN_SEES = { events: ['incidents', 'change', 'capacity', 'inventory'], backup: 'backup', agents: 'security', sophos: 'security', contention: 'capacity', storage: 'capacity', paths: 'capacity', zabbix: 'capacity', config: ['security', 'capacity'],
  itsm: 'demand', capacity: 'capacity', score: 'capacity', cluster: 'capacity', ome: 'dcim', dcassets: 'dcim', xcheck: 'inventory' };
const enSeen = (areas) => areas.filter(a => uiCan(EN_SEES[a.key]));
const enAreaName = (a) => a.name || EN_AREAS[a.key];
// ?tab= links of the old tabbed card: the first area the card has
const EN_TAB_AREAS = { events: ['events'], config: ['config', 'ome', 'xcheck', 'capacity', 'score'], inventory: ['vms', 'hosts', 'impact'] };

const enNavBtn = (page, label) => !navItemVisible(page) ? '' : `<button class="btn btn-secondary btn-sm" type="button" data-nav-link="${page}">${esc(label)}</button>`;
/* The incident of the worst open event, not whatever incident the list opens first. */
const enIncidentLink = (open, lv) => { const id = (open.find(x => x.level === lv && x.incidentId) || open.find(x => x.incidentId) || {}).incidentId; return enNavA('incidents', id ? `id=${id}` : '', id ? `Mở sự cố #${id}` : 'Mở Sự cố'); };
const enNavA = (page, query, label) => !navItemVisible(page) ? '' : `<a class="btn btn-secondary btn-sm" href="${esc(homeLink(page, query))}">${esc(label)}</a>`;
const enLoading = (key) => ({ key, state: 'loading', tag: 'đang đọc', text: 'Đang đọc…' });

/* The areas of one VM, in the fixed order. lv = worst of the parts of that key (enVmParts); no lv → a neutral tag. text / body are HTML. */
function enVmAreas(d) {
  const parts = enVmParts(d), of = (k) => parts.filter(p => p.key === k);
  const lvOf = (k) => (of(k).length ? uiWorst(...of(k).map(p => p.lv)) : '');
  const bad = (lv) => !!lv && lv !== 'ok';
  const out = [], add = (key, a) => out.push({ key, lv: lvOf(key), ...a });
  if (d.ci && d.ci.id && typeof incEventsHtml === 'function') out.push(enLoading('events'));

  const b = d.backup;
  if (featureOn('backup') && b) {
    const cl = b.client, lv = lvOf('backup'), gone = b.disks;
    const last = cl && cl.lastSuccessAt ? `thành công ${spTimeSafe(cl.lastSuccessAt)}` : 'chưa có lần thành công';
    const why = of('backup').map(p => p.why).join('; ');
    const text = !cl ? 'Chưa khớp client backup nào'
      : bad(lv) ? (cl.consecutiveFail > 0 ? `Lỗi ${fmtInt(cl.consecutiveFail)} lần liên tiếp, ` : `${enCap(why)}, `)
        + (cl.lastSuccessAt ? `thành công gần nhất ${spTimeSafe(cl.lastSuccessAt)}` : last)
        : [enCap(last), cl.rpoHours === null || cl.rpoHours === undefined ? '' : `RPO ${uiNumber(cl.rpoHours)} giờ`, (cl.policies || [])[0], gone && gone.state === 'missed' ? `${fmtInt(gone.disks.length)} đĩa không nằm trong backup VMware` : ''].filter(Boolean).join(' · ');
    const cover = `<a class="btn btn-secondary btn-sm" href="${esc(enCoverageHref(d.name, d.vcenterKey))}">Xem độ phủ backup</a>`;
    add('backup', { tag: 'chưa có dữ liệu', text: esc(text),
      action: cl ? `<button class="btn btn-secondary btn-sm" type="button" data-en-restore="${esc(cl.key)}" data-client="${esc(cl.client)}"><i data-lucide="history"></i>Điểm khôi phục &amp; giả định</button>` : cover,
      body: cl ? `<section class="panel">${enDl([['Client', `<a class="entity-link" href="#/backup/clients?client=${encodeURIComponent(cl.client)}" title="Mở client trong Client &amp; RPO">${esc(cl.client)}</a>${b.matchedBy ? ' ' + uiTag('ghép theo tên', EN_MATCH[b.matchedBy] || '') : ''}`], ['Đánh giá', uiPill(({ ok: 'ok', warn: 'warn', crit: 'crit' })[cl.status] || 'na', cl.statusLabel)],
          ['Độ phủ', enCoverPill(b)], ['Policy', enVal((cl.policies || []).join(', '))], ['Thành công gần nhất', cl.lastSuccessAt ? esc(spTimeSafe(cl.lastSuccessAt)) : '—'],
          ['Đã qua (giờ)', enVal(cl.hoursSinceSuccess)], ['RPO (giờ)', enVal(cl.rpoHours)],
          ['Lỗi liên tiếp', enVal(cl.consecutiveFail)], ['Kết quả lần cuối', enVal(cl.lastStatusText)],
          ...(gone ? [['Đĩa ngoài backup VMware', `${esc(gone.disks.map(x => `${x.name} (${x.why}, ${fmtNum(x.gb, 0)} GB)`).join(', '))}<span class="muted-sub">${esc(gone.note)}.</span>`]] : [])])}<div class="panel-toolbar">${cover}</div></section>` : '' });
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
      action: enNavA('ops-conform', `q=${encodeURIComponent(d.name)}`, 'Mở Agent tiêu chuẩn'),
      body: a.cells ? `<section class="panel"><p>${enAgentPairs(a)}</p></section>` : '' });
  }

  const s = d.ci && d.ci.sophos;
  if (s) {
    add('sophos', { text: esc(bad(lvOf('sophos')) ? [`Sức khoẻ: ${EP_HEALTH[s.health] || s.health || 'Chưa rõ'}`, s.tamper === false ? 'chống gỡ agent tắt' : ''].filter(Boolean).join(' · ')
      : `Endpoint khoẻ, liên lạc ${uiDateTime(s.lastSeen, 'short')}`),
    action: enNavA('infra-endpoint', `q=${encodeURIComponent(d.name)}`, 'Mở Bảo vệ endpoint'), body: epVmHtml(s) });
  }

  out.push(enContentionArea(d.contention, !d.contention && !d.config.isPoweredOn, 'VM đang tắt', d.plan));
  if ((d.storagePath || []).length) out.push(enStorageArea(d.storagePath, d));

  if ('zabbix' in d) {           // the key is there only when Zabbix is configured and the VM is in the CI registry; null = no matching host
    const z = d.zabbix, ram = z && z.memory && z.memory.usedPct !== null && z.memory.usedPct !== undefined ? ` · RAM dùng ${uiNumber(z.memory.usedPct, 1)} %` : '';
    add('zabbix', { tag: z ? 'không bật' : 'chưa có dữ liệu', disk: of('zabbix').some(p => p.disk),
      action: of('zabbix').some(p => p.disk) ? enNavA('home', `source=guestdisk&q=${encodeURIComponent(d.name)}`, 'Việc ổ đĩa trong Inbox') : '',
      text: esc(!z ? 'Chưa thấy host khớp' : bad(lvOf('zabbix')) ? of('zabbix').filter(p => p.lv !== 'ok').map(p => enCap(p.why)).join('; ')
        : z.monitored ? `Đang giám sát${ram}` : 'Có host, đang tắt giám sát')
        // the Inbox caps a full partition at CẢNH BÁO (inbox._slow_burn): say why, or the two pages look to disagree
        + (of('zabbix').some(p => p.disk && p.lv === 'crit') ? '<span class="muted-sub">Inbox và hệ thống xếp CẢNH BÁO: ổ đầy là tình trạng kéo dài, chưa tính là dừng dịch vụ.</span>' : ''),
      body: zbxVmHtml(z) });
  }

  out.push({ ...enConfigArea(d, d.findings || []),
    body: `${(d.findings || []).length ? enPanel('Phát hiện tuân thủ', enFindings(d.findings)) : ''}${enConfigHtml(d.cfgFindings)}` });

  const reqs = new Map([...(d.itsm || []), ...(d.provision || [])].map(r => [String(r.reqId), r]));
  if (reqs.size) {
    const newest = [...reqs.values()].sort((x, y) => String(y.createdAt || '').localeCompare(String(x.createdAt || '')))[0];
    add('itsm', { tag: `${fmtInt(reqs.size)} yêu cầu`, text: esc(`Mới nhất: #${newest.reqId}${newest.subject ? ` ${newest.subject}` : ''}`),
      solo: !(d.provision || []).length, action: enNavBtn('itsm-requests', 'Mở Nhu cầu hạ tầng'), body: enItsmHtml(d.itsm) + enProvisionHtml(d.provision) });
  }

  out.push(enImpactArea(d, 'VM'));
  return out;
}

/* THEO DÕI or worse → Cần xử lý, and counted there: every section, events and cluster score included. */
const enAreaNeeds = (a) => !!a.lv && a.lv !== 'ok';
/* The rows of one block: worst first, then the fixed order of enVmAreas (stable sort). */
const enBlock = (areas, need) => areas.filter(a => enAreaNeeds(a) === need).sort((a, b) => uiLevelCmp(a.lv, b.lv));

function enAreaInner(a, isOpen) {
  const more = a.body ? `<button class="btn btn-ghost btn-sm" type="button" data-en-more aria-expanded="${isOpen}" aria-controls="enArea-${a.key}" aria-label="${esc(`Chi tiết: ${enAreaName(a)}`)}">Chi tiết<i data-lucide="chevron-down"></i></button>` : '';
  return `<div class="en-area-row"><span class="en-area-lv">${a.lv ? uiLevelPill(a.lv) : uiTag(a.tag)}</span><h3 class="en-area-name">${esc(enAreaName(a))}</h3>
      <p class="en-area-text">${a.text}</p><span class="en-area-acts">${a.action || ''}${more}</span></div>
    ${a.body ? `<div class="en-area-body${a.solo ? ' en-solo' : ''}" id="enArea-${a.key}"${isOpen ? '' : ' hidden'}>${a.body.replaceAll('aria-level="2"', 'aria-level="4"')}</div>` : ''}`;      // under the h3 of the area
}

const EN_LEVEL_HELP = 'Mức chung là mức nặng nhất trong các phần bên dưới. AN TOÀN: trong ngưỡng; THEO DÕI: cần để mắt; CẢNH BÁO: cần xử lý sớm; VƯỢT NGƯỠNG: xử lý ngay. Bảng Điểm sức khoẻ ở Trang chủ cộng dồn điểm trừ nên có thể nhẹ hơn mức này.';
const EN_LATE = { events: 'sự kiện', score: 'điểm sức khoẻ' };

/* Level next to the name (+ power of a VM), one sentence under it. */
function enSummary(d, areas, partial) {
  const need = enBlock(areas, true);
  const levels = areas.map(a => a.lv).filter(Boolean), level = levels.length ? uiWorst(...levels) : '';
  const late = areas.filter(a => a.state), loading = late.filter(a => a.state === 'loading'), failed = late.filter(a => a.state === 'error');
  const names = (list) => list.map(a => EN_LATE[a.key]).join(', ');
  const measured = areas.some(a => a.lv && a.key !== 'config' && a.key !== 'events');      // "no finding" alone is not a conclusion (DC4)
  const known = level && (level !== 'ok' || (measured && !late.length));
  const mark = known ? `${uiLevelPill(level)}${uiInfo(EN_LEVEL_HELP, 'Mức chung')}` : uiTag(loading.length ? `đang đọc ${names(loading)}` : 'chưa đủ dữ liệu');
  const blind = areas.filter(a => !a.lv && a.tag === 'chưa có dữ liệu').map(enAreaName);
  const gap = blind.length ? `, chưa có dữ liệu: ${blind.join(', ')}` : measured || late.length ? '' : ', chưa có số đo cho đối tượng này';
  const lead = need.length ? `${fmtInt(need.length)} phần cần xử lý: ${need.map(enAreaName).join(', ')}.`
    : gap || late.length ? `Chưa thấy phần nào cần xử lý${gap}.` : 'Không có phần nào cần xử lý.';
  const ev = areas.find(a => a.key === 'events');
  const note = [partial ? 'Chỉ tính các phần bạn được xem.' : '', loading.length ? `Đang đọc ${names(loading)}.` : '', failed.length ? `Chưa tải được ${names(failed)}.` : '',
    !d.ci ? 'Đối tượng chưa có trong sổ CI nên chưa có sự kiện.' : '',
    ev && ev.open && !need.includes(ev) ? `Có ${fmtInt(ev.open)} sự kiện đang mở, xem Các phần khác.` : ''].filter(Boolean).join(' ');
  return { mark: `${mark}${d.config ? ` ${uiPower(d.config.isPoweredOn)}` : ''}`, lead: note ? `${lead} ${note}` : lead };
}

/* owner = false: Tra IP shows the owner in its own block. */
function enVmInfoHtml(d, owner = true) {
  const c = d.config, s = d.system, r = enVmRows(d);
  const has = (v) => v !== null && v !== undefined;
  const btn = owner && d.canAssignSystem ? `<button class="btn btn-secondary btn-sm" type="button" data-en-assign="${esc(d.ci.id)}" data-en-vm="${esc(d.name)}">${s ? 'Đổi hệ thống' : 'Gán hệ thống'}</button>` : '';
  const resp = !owner || !uiCan('owners') ? [] : !s ? [['Hệ thống', `${uiTag('Chưa gán hệ thống')} ${btn}`]] : [['Hệ thống', `${r.resp[0][1]} <span class="muted-sub mono">${esc(s.code)}</span>`],
    ...r.resp.slice(1),
    ...enSystemRows(s), ['Gán bởi', esc(`${({ manual: 'Gán tay', itsm: 'Yêu cầu ServiceDesk' })[s.source] || s.source}${s.assignedBy ? ' · ' + s.assignedBy : ''}`)]];
  return `<section class="panel en-info"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Thông tin</div>
      <div class="panel-toolbar">${enNavBtn('history', 'Xu hướng & biến động')}${enNavBtn('lic-os', 'Hệ điều hành')}
        ${!owner ? '' : s ? `${btn}<a class="btn btn-secondary btn-sm" href="#/systems?id=${encodeURIComponent(s.id)}">Mở hệ thống</a>` : enNavBtn('systems', 'Hệ thống & Owner')}</div></div>
    ${enDl([...r.ident, ['vCPU · RAM', `${enVal(c.vcpu, ' vCPU')} · ${enVal(c.ramGB, ' GB')}`], ['Disk cấp / dùng', `${enVal(c.diskProvGB)} / ${enVal(c.diskUsedGB, ' GB')}`],
      ...r.where, ['VMware Tools', enVal(UI_TOOLS_LABEL[c.toolsStatus] || c.toolsStatus)],
      ...(has(c.lastActivityDays) ? [['Hoạt động gần nhất', c.lastActivityDays < 1 ? 'hôm nay' : `${fmtInt(c.lastActivityDays)} ngày trước`]] : []),
      ...(!c.isPoweredOn ? [['Tắt (ngày)', enVal(c.powerOffDays)]] : []), ...resp])}</section>`;
}

/* "Thông tin" of the other cards: facts and the links out. */
function enInfoHtml(p, d) {
  const panel = (tools, pairs) => `<section class="panel en-info"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Thông tin</div>
    ${tools ? `<div class="panel-toolbar">${tools}</div>` : ''}</div>${enDl(pairs)}</section>`;
  if (p.type === 'vm') return enVmInfoHtml(d);
  if (p.type === 'host') {
    const hw = d.hardware, c = d.capacity || {}, cap = !!d.capacity;
    return panel(`${enNavA('infra-health', `host=${encodeURIComponent(d.name)}`, 'Xem cảm biến host')}${enNavBtn('lic-hardware', 'ESXi & phần cứng')}`,
      [['Cluster', uiEntityLink('cluster', d.cluster, d.vcenterKey)], ...(cap ? [['VM đang chạy', esc(c.vmCount ?? 0)], ['CPU dùng (theo ngưỡng)', enPct(c.cpuPct)], ['RAM dùng (theo ngưỡng)', enPct(c.ramPct)],
        ['vCPU cấp', enVal(c.vcpuUsed)], ['RAM cấp (GB)', enVal(c.ramUsedGB)]] : []), ['Hãng / model', `${enVal(hw.vendor)} ${hw.model ? esc(hw.model) : ''}`], ['CPU', enVal(hw.cpuModel)],
        ['Socket × core', `${enVal(hw.cpuSockets)} × ${enVal(hw.cores)}`], ['RAM (GB)', enVal(hw.ramGB)], ['ESXi', `${enVal(hw.esxiVersion)} ${hw.esxiBuild ? `(build ${esc(hw.esxiBuild)})` : ''}`],
        ['Service Tag', d.server ? enServerLink(d.server.serial) : enVal(hw.serial)], ['Kết nối vCenter', enVal(UI_HOST_STATE[hw.status] || hw.status)]]);
  }
  if (p.type === 'server') {
    const src = { host: 'vCenter / hypervisor', dc_asset: 'Thiết bị DC', opex: 'Opex', ome: 'Dell OME' };
    return panel('', [['Serial / Service Tag', esc(d.serial)], ['Hãng', enVal(d.vendor)], ['Model', enVal(d.model)], ['Nguồn ghi nhận', esc(d.origins.map(o => src[o] || o).join(', ') || '—')]]);
  }
  if (p.type === 'datastore') {
    const c = d.capacity, st = d.storage, vols = st ? [st, ...(st.others || [])] : [], noMatch = d.storageConfigured ? 'không ghép được volume' : 'chưa khai nguồn storage';
    return panel('', [['Loại', enVal(d.dsType)], ...(!c ? [] : [['Dung lượng (GB)', esc(uiNumber(c.capacityGB, 1))], ['Còn trống (GB)', esc(uiNumber(c.freeGB, 1))],
      ['Đã dùng', c.usedPct === null ? '—' : `${esc(uiNumber(c.usedPct, 1))}\u00a0%`],
      ['Truy cập được', c.accessible === null ? '—' : c.accessible ? 'Có' : 'Không'], ['Cluster', esc((c.clusters || []).join(', ') || '—')]]),
      ['Mảng lưu trữ', vols.some(v => v.array) ? [...new Map(vols.filter(v => v.array).map(v => [v.arrayId, v])).values()].map(v => `${enCiLink(v.arrayId, v.array)}${v.vendor ? ` <span class="muted-sub">${esc(v.vendor)}</span>` : ''}`).join('<br>') : `<span class="muted-sub">${st ? 'chưa ghép được mảng' : noMatch}</span>`],
      ['Volume / LUN', st ? vols.map(v => `${enCiLink(v.volumeId, v.volume)}${v.confidence === 'weak' ? ' ' + uiTag('ghép theo tên', EN_MATCH[v.matchedBy] || '') : ''}`).join('<br>') : `<span class="muted-sub">${noMatch}</span>`]]);
  }
  const attrs = Object.entries(d.attrs || {}).filter(([k, v]) => EN_ATTR[k] && v !== null && typeof v !== 'object')
    .map(([k, v]) => [EN_ATTR[k], k === 'endDate' ? esc(uiDate(v)) : enVal((k === 'platform' || k === 'vendor') && EN_PLATFORM[v] || v)]);
  const { row, n1 } = d.type === 'cluster' && uiCan('capacity') ? enClusterRow(d) : {};
  if (row) attrs.unshift(['Số host', enVal(row.hosts)], ['Số VM', `<a class="entity-link" href="${esc(homeLink('inventory', new URLSearchParams({ vcl: d.name, svc: (d.attrs || {}).vcenterKey || '' }).toString()))}" title="Mở danh sách VM của cluster">${enVal(row.vms)}</a>`],['Mất 1 host (N+1)', n1 ? uiLevelPill(n1.level) : 'chưa đủ host']);
  const keys = (d.keys || []).map(k => [EN_KEY[k.kind] || k.kind, `<span class="mono">${esc(k.value)}</span>`]);
  return panel('', [...attrs, ...keys, ['Thấy lần cuối', esc(spTimeSafe(d.lastSeen))]]);
}

/* The sub-line of the header: IP / serial, vCenter, kind. */
function enHeadSub(p, d) {
  if (p.type === 'vm') return d.ips && d.ips.length ? `${d.ips[0]}${d.ips.length > 1 ? ` +${d.ips.length - 1}` : ''}` : '';
  if (p.type === 'server') return [d.name === d.serial ? '' : d.serial, [d.vendor, d.model].filter(Boolean).join(' ') || 'Chưa rõ model', EN_KIND.server].filter(Boolean).join(' · ');
  return [d.vcenterKey || (d.attrs || {}).vcenterKey, p.type === 'ci' ? EN_CI_TYPE[d.type] || d.type : EN_KIND[p.type]].filter(Boolean).join(' · ');
}

const enAreasOf = (p, d) => ({ vm: enVmAreas, host: enHostAreas, server: enServerAreas, datastore: enDatastoreAreas, ci: enCiAreas })[p.type](d, p);

/* The whole card. Open areas are kept on the mount, so a redraw of the same object (gán hệ thống, đối soát) keeps them open. */
function enCardHtml(mount, p, d) {
  let areas = enAreasOf(p, d);
  if (p.type !== 'vm' && d.ci && d.ci.id && typeof incEventsHtml === 'function') areas = [enLoading('events'), ...areas];
  const every = areas.length;
  areas = mount.enAreas = enSeen(areas);
  mount.enPartial = areas.length < every;
  const id = [p.type, p.id || d.id || '', d.vcenterKey || p.vc, d.name, p.tab].join('|');
  if (!mount.enOpen || mount.enOpen.id !== id) {      // a new visit, not a redraw: open the area of ?tab= and scroll there once
    mount.enJump = (EN_TAB_AREAS[p.tab] || []).find(k => areas.some(a => a.key === k)) || null;
    mount.enOpen = { id, keys: new Set(mount.enJump ? [mount.enJump] : []) };
  }
  const sum = enSummary(d, areas, mount.enPartial), sub = enHeadSub(p, d);
  const block = (boxId, title, need) => {
    const rows = enBlock(areas, need);
    return `<section class="panel en-areas" id="${boxId}"${rows.length ? '' : ' hidden'}><div class="panel-title" role="heading" aria-level="2">${title}</div>
      ${rows.map(a => `<div class="en-area" tabindex="-1" data-en-key="${a.key}">${enAreaInner(a, mount.enOpen.keys.has(a.key))}</div>`).join('')}</section>`;
  };
  return `<div class="en-head"><button class="btn btn-ghost btn-sm en-back" type="button" data-en-back aria-label="Quay lại" title="Quay lại"><i data-lucide="arrow-left"></i></button>
      <h2>${esc(d.name)}</h2>${sub ? `<span class="mono muted-sub">${esc(sub)}</span>` : ''}${d.status === 'retired' ? uiTag('không còn thấy') : ''}<span class="en-head-mark">${sum.mark}</span></div>
    <p class="en-lead" role="status">${esc(sum.lead)}</p>`
    + block('enAct', 'Cần xử lý', true) + enInfoHtml(p, d) + block('enRest', 'Các phần khác', false);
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
  const need = enAreaNeeds(area), box = mount.querySelector(need ? '#enAct' : '#enRest'), order = enBlock(areas, need);
  const after = order[order.indexOf(area) + 1];
  box.insertBefore(row, after ? box.querySelector(`[data-en-key="${after.key}"]`) : null);
  ['#enAct', '#enRest'].forEach(q => { const b = mount.querySelector(q); b.hidden = !b.querySelector('.en-area'); });
  const sum = enSummary(mount.enD, areas, mount.enPartial);
  mount.querySelector('.en-head-mark').innerHTML = sum.mark;
  mount.querySelector('.en-lead').textContent = sum.lead;
  if (hadFocus) (row.querySelector('button, a') || row).focus();      // no button while loading: the row holds the focus
  refreshIcons();
  if (mount.enJump === area.key && !area.state) enJumpTo(mount);
}

/* A late answer that failed: the row says so, with a retry. */
function enAreaFailed(mount, key, err, retry) {
  enAreaUpdate(mount, { key, state: 'error', tag: 'chưa tải được', text: esc(`Chưa tải được${err.message ? `: ${err.message}` : ''}`),
    action: '<button class="btn btn-secondary btn-sm" type="button" data-en-retry>Thử lại</button>' });
  mount.querySelector(`.en-area[data-en-key="${key}"] [data-en-retry]`).onclick = () => {
    enAreaUpdate(mount, enLoading(key));
    retry();
  };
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
  const s = $('#entityMount').enD.system;      // changing: name the current system, move without asking again
  osAssignDialog([Number(b.dataset.enAssign)], b.dataset.enVm, () => renderEntityView(),
    s ? { move: true, exclude: s.id, undoTo: s.source === 'manual' ? s.id : null, current: `${s.code} — ${s.name}` } : {});
});

/* ---------------------------------------------------------------- CI registry: links, impact, server, datastore (ICO v2 G1c) */
const EN_REL = {       // relation → [label seen from the source (out), label seen from the target (in)]
  hosted_on: ['Chạy trên host', 'VM trên host'], member_of: ['Thuộc cluster', 'Host trong cluster'],
  runs_on: ['Máy chủ vật lý', 'Host chạy trên máy này'], records: ['Ghi nhận máy chủ', 'Thiết bị Data Center'],
  covers: ['Bảo hành / hợp đồng cho', 'Opex bảo hành'], stored_on: ['Lưu trên datastore', 'VM trên datastore'],
  backed_by: ['Volume lưu trữ', 'Datastore dùng volume'], on: ['Nằm trên', 'Volume / LUN trên đó'],
  protected_by: ['Client backup', 'VM được backup'],
};
const EN_CI_TYPE = { vm: 'VM', hypervisor_host: 'host', cluster: 'cluster', physical_server: 'máy chủ vật lý', datastore: 'datastore',
  storage_volume: 'volume', storage_array: 'mảng lưu trữ', backup_client: 'client backup', dc_asset: 'thiết bị DC', opex_item: 'khoản Opex' };
const EN_MATCH = { vm_name: 'Ghép theo tên VM', guest_hostname: 'Ghép theo hostname trong guest', ip: 'Ghép theo IP',
  host_name: 'Ghép theo tên host khai trong Opex', nfs_path: 'Ghép theo đường dẫn NFS' };
const EN_LINKS_SHOWN = 12;

function enServerLink(serial) {
  if (!uiCan(['dcim', 'inventory'])) return esc(serial);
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
  return path + (imp.edges.some(e => e.weak) ? ' · nét đứt = liên kết chưa chắc' : '');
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
      ? ' ' + (l.relation === 'stored_on' ? uiTag('mới thấy', 'VM có dữ liệu ở datastore này chưa đủ 24 giờ, có thể chỉ là đĩa gắn tạm khi backup') : uiTag('ghép theo tên', EN_MATCH[(l.attrs || {}).matchedBy] || 'Ghép theo tên / IP, không dùng để gom sự cố')) : ''}</li>`).join('');
    const more = g.items.length > EN_LINKS_SHOWN ? `<li class="muted-sub">và ${uiNumber(g.items.length - EN_LINKS_SHOWN)} đối tượng khác</li>` : '';
    return `<div class="sp-dl-item"><dt>${esc(g.label)} (${uiNumber(g.items.length)})</dt><dd><ul class="en-links">${shown}${more}</ul></dd></div>`;
  }).join('');
  const imp = ci.impact;
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Tác động</div>
        <div class="panel-toolbar">${imp.total && ci.id ? `<button class="btn btn-secondary btn-sm" type="button" data-en-graph="${esc(ci.id)}" aria-expanded="false">Đồ thị tác động</button>` : ''}
          ${outageTarget && uiCan('simulate') ? `<a class="btn btn-secondary btn-sm" href="${esc(outLink(outageTarget))}">Mô phỏng sự cố</a>` : ''}
          ${outageTarget ? enNavA('prechange', new URLSearchParams({ t: outageTarget }), 'Kiểm tra trước thay đổi') : ''}</div></div>
      <p>${esc(enImpactText(imp))}</p>
      <div class="en-graph" data-en-graph-box hidden></div>
      ${imp.weak ? `<p class="muted-sub">${esc(uiNumber(imp.weak))} đối tượng nối qua liên kết chưa chắc (ghép theo tên / IP, hoặc datastore VM mới có dữ liệu chưa đủ 24 giờ).</p>` : ''}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Liên kết</div>
      ${rows ? `<dl class="sp-dl en-dl">${rows}</dl>` : uiEmpty('Chưa có liên kết trong sổ CI.')}
      ${ci.linksTruncated ? '<p class="muted-sub">Danh sách liên kết đã rút gọn.</p>' : ''}</section>`;
}

const EN_ATTR = { vcenterKey: 'vCenter', cluster: 'Cluster', host: 'Host', platform: 'Nền tảng', vendor: 'Hãng', model: 'Model',
  dsType: 'Loại', kind: 'Kiểu', container: 'SVM / pod', array: 'Mảng', nbuKey: 'NetBackup', category: 'Nhóm', brand: 'Hãng',
  location: 'Vị trí', env: 'Môi trường', code: 'Mã', status: 'Trạng thái', endDate: 'Hết hạn', group: 'Nhóm chi phí' };
const EN_PLATFORM = { vmware: 'VMware vSphere', proxmox: 'Proxmox VE', nutanix: 'Nutanix AHV', netapp: 'NetApp', pure: 'Pure Storage' };
const EN_KEY = { serial: 'Serial', hw_uuid: 'UUID phần cứng', instance_uuid: 'instanceUuid', fqdn: 'FQDN', short_name: 'Tên ngắn', ip: 'IP',
  mac: 'MAC', naa: 'NAA', nbu_client: 'Client NetBackup', asset_tag: 'Asset tag', opex_code: 'Mã Opex', idrac_ip: 'iDRAC IP' };

/* ---------------------------------------------------------------- command palette (Ctrl + K) */
const palState = { timer: null, seq: 0, items: [], active: 0, typed: false, picked: false };
const PAL_TYPE = { ip: 'IP', page: 'Trang', action: 'Thao tác', host: 'Host', vm: 'VM', server: 'Máy chủ', datastore: 'Datastore', client: 'Client backup', opex: 'Opex', capex: 'Capex',
  contract: 'Hợp đồng', incident: 'Sự cố', config: 'Lệch cấu hình', xcheck: 'Đối soát', sdp: 'Phiếu SDP', cluster: 'Cluster',
  storage_array: 'Mảng', storage_volume: 'Volume', system: 'Hệ thống', endpoint: 'Endpoint', quote: 'Báo giá', renovation: 'Cải tạo', proposal: 'Tờ trình', vendor: 'NCC',
  payment: 'Đợt thanh toán', docbundle: 'Hồ sơ chứng từ', item: 'Hồ sơ khoản chi' };
const PAL_ACTIONS = [
  { label: 'Chẩn đoán lỗi backup', page: 'bk-diagnose' },
  { label: 'Kiểm tra trước thay đổi', page: 'prechange' },
  { label: 'Khai cửa sổ bảo trì', page: 'maintenance', can: uiCanManageWindows },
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
  const word = (t) => uiFold(q).split(/\s+/).every(w => ` ${uiFold(t)}`.includes(` ${w}`));      // "AI" is the AI page, not "Cài đặt"
  MENU.forEach(g => g.entries.forEach(en => en.tabs.forEach(([id]) => {
    if (!navItemVisible(id)) return;
    const label = pageName(id), it = NAV_ITEMS[id];
    const names = [label, it.label, id === en.tabs[0][0] ? en.label : ''].filter(Boolean).map(uiFold), f = uiFold(q);
    const name = `${label} ${it.label} ${it.title}`, rank = q && names.includes(f) ? 4 : q && names.some(n => n.startsWith(f)) ? 3 : !q || word(name) ? 2 : uiMatchWords(name, q) ? 1 : 0;
    if (rank || uiMatchWords(`${it.desc || ''} ${PAL_PAGE_WORDS[id] || ''}`, q)) out.push({ type: 'page', label, sub: g.label || 'ICO', page: id, rank });
  })));
  return out.sort((a, b) => b.rank - a.rank);      // the page called that, then starting with it, containing it, only mentioning it
}

/* Words people type for a setting that its page name does not hold. */
const PAL_PAGE_WORDS = {
  settings: 'ngưỡng overcommit hyperthreading vm idle tiêu chí storage',
  planning: 'mua máy chủ thêm host đầu tư mở rộng', sizing: 'mua máy chủ cấu hình host', 'spend-capex': 'mua sắm máy chủ thiết bị đầu tư', 'dc-assets': 'máy chủ serial bảo hành',
  'cap-contention': 'nghẽn tài nguyên chờ cpu', 'bk-diagnose': 'backup lỗi hỏng job', 'bk-dr': 'khôi phục diễn tập', maintenance: 'bảo trì', incidents: 'sự cố lỗi cảnh báo',
  'set-alerts': 'smtp email discord teams slack telegram webhook kênh nhận kênh gửi kênh cảnh báo giờ im lặng bất thường báo cáo tháng người nhận',
  'set-spend': 'nhắc hạn năm tài chính',
  'set-features': 'bật tắt ẩn module', 'set-retention': 'xoá dữ liệu cũ dung lượng csdl', 'set-users': 'passkey tài khoản quyền vai trò',
};

/* A card of Trung tâm báo cáo this user can use: its module is on, its role is met (the "Mở trang" link of a page that is off is hidden). */
const rptCardOn = (c) => !c.closest('.feature-off') && !c.classList.contains('hidden') && !c.querySelector('[data-nav-link].hidden');

/* One row per card of Trung tâm báo cáo, found by its title; the card is in index.html whether or not the page was opened. */
function palReports(q) {
  if (!q || !navItemVisible('reports')) return [];
  return $$('#viewReports .report-card').filter(rptCardOn)
    .map(c => c.querySelector('.report-card-title').textContent)
    .filter(title => uiMatchWords(title.startsWith('Báo cáo') ? title : `Báo cáo ${title}`, q))
    .map(title => ({ type: 'action', label: `Báo cáo: ${title.replace(/^Báo cáo /, '')}`,
      action: { page: 'reports', run: () => { const box = $('#rptFind'); box.value = title; rptFind(); box.focus(); } } }));
}

function palActions(q) {
  return PAL_ACTIONS.filter(a => (!a.feature || featureOn(a.feature)) && (!a.role || spendRoleOk(a.role)) && (!a.admin || uiIsAdmin()) && (!a.can || a.can()) && (!a.page || navItemVisible(a.page))
    && (!q || uiMatchWords(a.label, q))).map(a => ({ type: 'action', label: a.label, action: a }));
}

/* Recently opened spend records (spRecent in spend.js) → palette rows linking to the record; empty box only. */
const PAL_RECENT_PAGE = { opex: 'spend-opex', capex: 'spend-capex', contract: 'spend-contracts', proposal: 'spend-proposals', payment: 'spend-contracts', docbundle: 'spend-docs' };
const RECENT_SPEND_MAX = 8;       // = routers/home.py RECENT_SPEND_MAX
const recentSpendList = () => uiPrefList('recentSpend').slice(0, RECENT_SPEND_MAX);
/* Empty box: pinned pages, then the last objects and spend records opened. */
const palPinned = () => [...pinnedPages().map(id => ({ type: 'page', sec: 'Đã ghim', label: pageName(id), sub: '', page: id })),
  ...savedViews().map(v => { const [path, query] = v.hash.slice(2).split('?'); return { type: 'page', sec: 'Bộ lọc đã lưu', label: v.name, sub: pageName(PATH_PAGE[path]), page: PATH_PAGE[path], query }; })];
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
    dlg.innerHTML = `<div class="pal-top"><input type="text" id="palInput" role="combobox" aria-expanded="true" aria-autocomplete="list" autocomplete="off" aria-controls="palList"><button class="btn btn-ghost btn-sm" type="button" data-pal-close>Đóng</button></div>
      <div class="pal-body"><ul class="pal-list" id="palList" role="listbox"></ul><aside class="pal-preview" id="palPreview"></aside></div>
      <p class="pal-hint">↑ ↓ chọn · Enter mở · Esc đóng · bấm ? ngoài hộp này để xem mọi phím tắt</p>`;
    document.body.appendChild(dlg);
    $('#palPreview').addEventListener('click', palPreviewClick);
    $('#palInput').addEventListener('input', () => { palState.typed = true; palQuery(); });
    $('#palInput').addEventListener('keydown', palKeys);
    $('#palList').addEventListener('click', (e) => { if (e.target.closest('[data-pal-retry]')) { $('#palInput').focus(); return palQuery(); } const li = e.target.closest('[data-pal]'); if (li) palGo(Number(li.dataset.pal)); });
    dlg.addEventListener('click', (e) => { if (e.target === dlg || e.target.closest('[data-pal-close]')) dlg.close(); });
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
function palShow(items, emptyText = PAL_NONE, retry = false) {
  palState.items = items; palState.active = 0;
  const plain = (it) => it.type === 'page' || it.type === 'action';      // the group label already says what the row is
  $('#palList').innerHTML = items.map((it, i) => `${i && palSection(items[i - 1]) === palSection(it) ? '' : `<li class="pal-sec" role="presentation">${esc(palSection(it))}</li>`}
      <li class="pal-item${i === 0 ? ' active' : ''}${plain(it) ? ' pal-plain' : ''}" role="option" id="pal${i}" data-pal="${i}" aria-selected="${i === 0}">
      <span class="pal-type">${plain(it) || it.full ? '' : esc(PAL_TYPE[it.type] || EN_CI_TYPE[it.type] || it.type)}</span><span class="pal-label">${esc(it.label)}</span><span class="pal-sub">${esc(palSub(it))}</span></li>`).join('')
    || `<li class="pal-empty">${esc(emptyText)}${retry ? ' <button class="btn btn-secondary btn-sm" type="button" data-pal-retry>Thử lại</button>' : ''}</li>`;
  palPreview();
}

const plainSub = (it) => (it.type === 'action' ? '' : palSub(it));
/* Ctrl K preview (>= 1024 px): the hit's own fields at once, the full VM card after 200 ms on the same row. */
const palPrev = { timer: null, seq: 0, cache: new Map() };
function palPreview() {
  const input = $('#palInput');      // every change of the active row passes here
  if (palState.active >= 0 && palState.items.length) input.setAttribute('aria-activedescendant', `pal${palState.active}`); else input.removeAttribute('aria-activedescendant');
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
      if (d.ci && d.ci.id) { try { d.openEvents = (await api.cmdb.ciTimeline(d.ci.id)).open; } catch (err) { /* stays marked "chưa tính sự kiện" */ } }
      if (seq !== palPrev.seq) return;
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

function palQuery(full = '') {
  const raw = $('#palInput').value.trim();
  const q = raw.toLowerCase();
  const local = palActions(q).concat(palPages(q), palReports(q));
  clearTimeout(palState.timer);
  palShow(local.slice(0, 20), q.length < 2 ? undefined : 'Đang tìm…');
  if (q.length < 2) return;
  const seq = ++palState.seq;
  palState.timer = setTimeout(async () => {
    try {
      const r = await api.entities.search({ query: { q: raw, full: full || undefined } });
      if (seq !== palState.seq) return;
      if (full) { const all = r.items.filter(it => it.type === full), n = (r.more || {})[full]; palShow(all); if (n) $('#palList').insertAdjacentHTML('beforeend', `<li class="pal-empty" role="presentation">Hiện ${uiNumber(all.length)} kết quả đầu trong ${uiNumber(n)}. Gõ thêm để thu hẹp.</li>`); return; }
      const more = Object.entries(r.more || {}).map(([type, n]) => ({ type, full: type, label: `Xem tất cả ${uiNumber(n)} ${PAL_TYPE[type].toLowerCase() === 'vm' ? 'VM' : PAL_TYPE[type].toLowerCase()}`, sub: '' }));
      // a page called (or starting with) what was typed leads, then objects and records, then pages that only mention it
      const named = local.filter(x => x.rank >= 3);
      const found = named.concat(r.items.slice(0, 40), more, local.filter(x => !named.includes(x))).slice(0, 48);
      if (found.length) { palShow(found); return; }
      // nothing matched: say so, and offer the actions of the empty box instead of a blank pane
      palShow(palHereFirst(palActions('')).slice(0, 8));
      $('#palList').insertAdjacentHTML('afterbegin', `<li class="pal-empty" role="presentation">${esc(PAL_NONE)} Có thể bạn cần một trong các thao tác dưới.</li>`);
      palState.active = -1;      // Enter on a miss must not open something nobody asked for
      const li = $('#palList .pal-item.active'); if (li) { li.classList.remove('active'); li.setAttribute('aria-selected', 'false'); }
      palPreview();
    } catch (err) { if (seq === palState.seq) palShow(local, `Không tải được kết quả: ${err.message}`, true); }
  }, 250);
}

function palKeys(e) {
  const n = palState.items.length;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!n) return;
    palState.active = palState.active < 0 ? (e.key === 'ArrowDown' ? 0 : n - 1) : (palState.active + (e.key === 'ArrowDown' ? 1 : n - 1)) % n;
    $$('#palList .pal-item').forEach((li, i) => { li.classList.toggle('active', i === palState.active); li.setAttribute('aria-selected', i === palState.active); });
    const cur = $$('#palList .pal-item')[palState.active]; if (cur) cur.scrollIntoView({ block: 'nearest' });
    palPreview();
  } else if (e.key === 'Enter') { e.preventDefault(); palGo(palState.active); }
}

function palGo(i) {
  const it = palState.items[i];
  if (!it) return;
  if (it.full) { $('#palInput').focus(); return palQuery(it.full); }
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
  const dell = w.dellEnd ? `${esc(uiDate(w.dellEnd))}${w.daysLeft != null ? ` <span class="muted-sub">${w.daysLeft < 0 ? `hết ${uiNumber(-w.daysLeft)} ngày trước` : `còn ${uiNumber(w.daysLeft)} ngày`}</span>` : ''}` : 'Chưa có dữ liệu';
  const href = uiHwHref(o);
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Dell OME <span class="hw-pill">Phần cứng ${uiPill(lv[0], lv[1])}</span> ${hwWarrantyPill(w)}</div>
      <p class="panel-sub">${esc([o.name, o.model, o.powerText].filter(Boolean).join(' · '))}</p></div>
      <div class="panel-toolbar"><a class="btn btn-ghost btn-sm" href="${esc(href)}"><i data-lucide="server-cog"></i>Chi tiết phần cứng</a></div></div>
    ${o.reasons && o.reasons.length ? `<ul class="en-links">${o.reasons.slice(0, 6).map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    ${enDl([['iDRAC', idrac], ['Ổ dự báo hỏng', esc(uiNumber(o.disksPredictive || 0))],
            ['Firmware lệch baseline', o.firmware && o.firmware.baselineConfigured === false ? 'Chưa cấu hình baseline' : esc(uiNumber((o.firmware || {}).behind || 0))],
            ['Bảo hành Dell đến', dell], ['Chênh lệch với Opex', w.case ? `${esc(w.caseLabel)} <span class="muted-sub mono">${esc(w.code)}</span>` : 'Không có'],
            ['Hệ điều hành', esc(o.os || '—')]])}</section>`;
}
