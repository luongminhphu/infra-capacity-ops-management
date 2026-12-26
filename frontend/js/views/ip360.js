/* =========================================================
   Kiểm kê → Tra IP (#/assets/ip): who holds an address, and everything around that object.
   Relation map (api.cmdb.ciAround, backend cmdb/around.py) → what needs work → owner → facts → network → who held the IP.
   ?ip= the address, CIDR or "VLAN 120" (which port groups and cards carry it) · &at= browser time · &ci=12,30 the objects opened one after the other, the last one is shown.
   Every node of the map re-centres the page on that object, so a VM leads to its host, server, array and back.
   ========================================================= */

const IP_SHOWN = 8, IP_SHOWN_CHAINS = 5;            // nodes / chains of a branch before "Xem tất cả"
const IP_TRAIL_MAX = 8;
const IP_FRESH = 60e3;         // an answer this recent is reused while the reader moves between objects
const ip360 = { ip: '', at: '', r: null, time: 0, ids: [], names: new Map(), a: null, seq: 0, open: new Set() };

const ipVlanOf = (v) => { const m = /^vlan\s*(\d{1,4})$/i.exec(v); return m && +m[1] >= 1 && +m[1] <= 4094 ? +m[1] : null; };
/* IPv4, optionally /22–/32; anything with ':' is IPv6 and judged by the server. */
function ipInputOk(v) {
  if (v.includes(':') || ipVlanOf(v)) return true;
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?:\/(\d{1,2}))?$/.exec(v);
  return !!m && m.slice(1, 5).every(o => +o <= 255) && (m[5] === undefined || (+m[5] >= 22 && +m[5] <= 32));
}

const ipHref = (ip, ids = [], at = '') => `#/assets/ip?${new URLSearchParams({ ip, ...(at ? { at } : {}), ...(ids.length ? { ci: ids.join(',') } : {}) })}`;
/* The next step of the trail: an object already on it takes the reader back there. */
function ipStep(id) {
  const at = ip360.ids.indexOf(id);
  const ids = at >= 0 ? ip360.ids.slice(0, at + 1) : [...ip360.ids, id];
  return ipHref(ip360.ip, ids.length > IP_TRAIL_MAX ? [ids[0], ...ids.slice(1 - IP_TRAIL_MAX)] : ids, ip360.at);
}

async function renderIpLookupView() {
  const mount = $('#ipLookupMount');
  if (!mount) return;
  const q = uiHashParams();
  const ip = q.get('ip') || '', at = q.get('at') || '';
  const ids = (q.get('ci') || '').split(',').filter(x => /^\d{1,9}$/.test(x)).map(Number).slice(0, IP_TRAIL_MAX);
  if ($('#ipObj', mount) && ip360.r && ip === ip360.ip && at === ip360.at && Date.now() - ip360.time < IP_FRESH) { ipObject(ids, true); return; }
  mount.innerHTML = `<section class="panel">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Tra IP</div>
        <p class="panel-sub">Ai đang giữ IP (hoặc cả dải /22 trở xuống) và mọi thứ quanh máy đó: owner, VM, phần cứng, storage, mạng. Gõ VLAN 120 để xem port group và VM trong VLAN đó. Chỉ đọc từ nguồn đã khai, ICO không dò mạng.</p></div></div>
      <form class="xc-ip-form" id="ipForm" novalidate>
        <label class="field"><span>IP, dải mạng, VLAN</span><input id="ipIn" data-field="ip" value="${esc(ip)}" placeholder="10.1.2.3, 10.1.2.0/24, VLAN 120" required maxlength="64"></label>
        <label class="field"><span>Tại thời điểm</span><input id="ipAt" data-datetime value="${esc(at)}"></label>
        <button class="btn btn-primary btn-sm" type="submit"><i data-lucide="search"></i>Tra</button>
      </form>
      <div id="ipRecent"></div></section><div id="ipOut"></div>`;
  ipDrawRecent();
  $('#ipIn').addEventListener('input', (e) => e.target.setCustomValidity(''));
  $('#ipForm').onsubmit = (e) => { e.preventDefault(); ipLookup(); };
  refreshIcons();
  if (ip) ipLookup(ids);
}

/* The last IPs looked up in this browser (a per-viewer shortcut only). */
const ipRecent = () => { try { return JSON.parse(localStorage.getItem('ico.recentIps') || '[]'); } catch (err) { return []; } };
function ipDrawRecent() {
  const box = $('#ipRecent'), list = ipRecent();
  if (!box) return;
  box.innerHTML = list.length ? `<p class="xc-recent"><span class="muted-sub">Vừa tra:</span>${list.map(ip => `<button class="btn btn-secondary btn-sm mono" type="button" data-ip-recent="${esc(ip)}">${esc(ip)}</button>`).join('')}</p>` : '';
  box.onclick = (e) => { const b = e.target.closest('[data-ip-recent]'); if (b) { $('#ipIn').value = b.dataset.ipRecent; ipLookup(); } };
}

/* ids = the trail of the address bar; a new lookup starts without one, so the old object never sits under the new IP. */
async function ipLookup(ids = []) {
  const out = $('#ipOut'), form = $('#ipForm'), v = $('#ipIn').value.trim(), local = $('#ipAt').value;
  $('#ipIn').setCustomValidity(!v || ipInputOk(v) ? '' : 'Nhập IPv4 như 10.1.2.3, dải từ /22 đến /32 hoặc VLAN từ 1 đến 4094.');
  if (!uiFormValid(form)) { out.innerHTML = ''; return; }      // never the previous IP's answer under an error
  uiSetHashParams({ ip: v, at: local, ci: ids.join(',') });
  try { localStorage.setItem('ico.recentIps', JSON.stringify([v, ...ipRecent().filter(x => x !== v)].slice(0, 6))); } catch (err) { /* private mode */ }
  ipDrawRecent();
  const seq = ++ip360.seq;
  Object.assign(ip360, { ip: v, at: local, r: null, ids: [], a: null });
  out.innerHTML = uiLoading();
  try {
    const vlan = ipVlanOf(v);
    if (vlan) { const r = await api.correlation.vlanLookup(vlan); if (seq === ip360.seq) out.innerHTML = ipVlanHtml(r); return; }
    if (v.includes('/')) { const r = await api.correlation.cidr({ query: { cidr: v } }); if (seq === ip360.seq) out.innerHTML = ipCidrHtml(r); return; }
    const at = uiIsoFromLocal(local);
    const r = await api.correlation.ipLookup(v, { query: at ? { at } : undefined });
    if (seq !== ip360.seq) return;
    Object.assign(ip360, { r, time: Date.now() });
    out.innerHTML = ipAnswerHtml(r, !!at);
    const net = $('#ipNet');
    if (net) net.onclick = () => { $('#ipIn').value = net.dataset.net; ipLookup(); };
    refreshIcons();
    ipObject(ids);
  } catch (err) { if (seq !== ip360.seq) return; if (uiFieldError(form, err)) out.innerHTML = ''; else out.innerHTML = uiError(err.message); }
}

function ipCidrHtml(r) {
  const cis = new Map();      // address → the machines the sources name for it
  r.rows.forEach(b => { if (b.ci) (cis.get(b.ip) || cis.set(b.ip, new Map()).get(b.ip)).set(b.ci.id, b.ci); });
  r.rows.forEach(b => { if (!b.ci && cis.get(b.ip)?.size === 1) b.of = [...cis.get(b.ip).values()][0]; });
  const dup = [...cis].filter(([, m]) => m.size > 1).map(([ip]) => ip);
  const rows = xcIpByObject(r.rows).sort((a, b) => dup.includes(b.ip) - dup.includes(a.ip));      // the same address on two sources is one line
  return `<section class="panel"><p class="muted-sub">${esc(r.cidr)}: ${fmtInt(new Set(rows.map(b => b.ip)).size)} IP đang được giữ. Bấm một IP để xem 360 độ quanh máy đó.</p>
    ${dup.length ? uiNote(`${fmtInt(dup.length)} IP có nhiều máy cùng giữ: ${dup.join(', ')}. Tra từng IP để xem phát hiện.`) : ''}
    ${xcIpRowsHtml(rows, { empty: 'Không IP nào trong dải này đang được nguồn báo.' })}</section>`;
}

const IP_PG_RISK = [['promiscuous', 'nghe lén (promiscuous)'], ['forged', 'giả MAC khi gửi'], ['macChanges', 'đổi MAC']];
const ipVlanText = (x) => {
  const v = (x.vlan || '').replaceAll(',', ', ');
  return { trunk: `trunk ${v}`, pvlan: `PVLAN ${v}`, nsx: 'NSX', none: 'không gắn VLAN', access: v }[x.vlanType] || '';
};
const ipPgName = (x) => (x.portgroup ? `${esc(x.portgroup)}${x.vswitch ? `<span class="muted-sub">${esc(x.vswitch)}</span>` : ''}` : '—');
function ipVlanHtml(r) {
  const own = r.portgroups.filter(p => p.vlanType !== 'trunk'), trunk = r.portgroups.length - own.length, off = r.cards.filter(c => c.connected === false).length;
  const nets = r.networks.map(n => `<a class="entity-link mono" href="${esc(ipInputOk(n.cidr) ? ipHref(n.cidr) : '#/assets/ip')}">${esc(n.cidr)}</a>${n.descr ? ` ${esc(n.descr)}` : ''}`).join(', ');
  const gap = ipIpamGap(r.ipamState);
  const risk = (p) => IP_PG_RISK.filter(([k]) => p[k]).map(([, t]) => t).join(', ');
  return `<section class="panel ip-answer"><p class="ip-who"><strong>VLAN ${r.vlan}${r.name ? ` (${esc(r.name)})` : ''}</strong>: ${r.portgroups.length ? `${fmtInt(own.length)} port group gắn VLAN này${trunk ? `, ${fmtInt(trunk)} trunk cho đi qua` : ''}, ${fmtInt(r.total)} card mạng` : 'không port group nào ICO đọc được mang VLAN này'}</p>
      <p class="muted-sub">${gap ? esc(gap) : nets ? `Dải mạng khai ở IPAM: ${nets}` : 'IPAM không khai dải mạng nào ở VLAN này.'}</p></section>
    ${r.portgroups.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Port group</div>
      <div class="table-scroll"><table class="data-table table-stack table-stack-inline" data-ui-sort><thead><tr><th>Port group</th><th>Switch ảo</th><th>VLAN</th><th>vCenter</th><th class="num">Card mạng</th><th>Uplink chính</th><th>Cho phép</th></tr></thead>
      <tbody>${r.portgroups.map(p => `<tr><td class="wrap">${esc(p.name)}</td><td class="wrap" data-label="Switch ảo"><span>${esc(p.vswitch || '—')}${p.kind === 'std' ? `<span class="muted-sub">trên ${fmtInt(p.hosts)} host</span>` : ''}</span></td>
        <td class="wrap" data-label="VLAN"><span>${esc(ipVlanText(p))}</span></td><td data-label="vCenter">${esc(uiVcName(p.vcenterKey))}</td><td class="num" data-label="Card mạng">${fmtInt(p.cards)}</td>
        <td class="wrap" data-label="Uplink chính"><span>${esc(p.active.join(', ') || '—')}${p.standby.length ? `<span class="muted-sub">dự phòng ${esc(p.standby.join(', '))}</span>` : ''}</span></td><td class="wrap" data-label="Cho phép"><span>${esc(risk(p) || '—')}</span></td></tr>`).join('')}</tbody></table></div></section>` : ''}
    ${r.cards.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">VM và vmkernel trong VLAN</div>
      ${r.total > r.cards.length || off ? `<p class="muted-sub">${[r.total > r.cards.length && `Hiện ${fmtInt(r.cards.length)} trong ${fmtInt(r.total)} card mạng`, off && `${fmtInt(off)} card không cắm (VM tắt hoặc đã ngắt)`].filter(Boolean).join('. ')}.</p>` : ''}
      <div class="table-scroll"><table class="data-table table-stack table-stack-inline" data-ui-sort><thead><tr><th>Đối tượng</th><th>IP</th><th>Vai trò</th><th>Port group</th><th>MAC</th><th>vCenter</th></tr></thead>
      <tbody>${r.cards.map(c => `<tr><td class="wrap">${c.ci ? xcCiLink(c.ci) : esc(c.name || '—')}</td><td class="mono" data-label="IP">${c.ip ? `<a class="entity-link" href="${esc(ipHref(c.ip))}">${esc(c.ip)}</a>` : 'chưa có IP'}</td>
        <td data-label="Vai trò">${esc(c.kind === 'vm' ? 'Card mạng VM' : c.roleLabel)}</td><td class="wrap" data-label="Port group"><span>${ipPgName(c)}</span></td><td class="mono" data-label="MAC">${esc(c.mac || '—')}</td><td data-label="vCenter">${esc(uiVcName(c.vcenterKey))}</td></tr>`).join('')}</tbody></table></div></section>` : ''}`;
}

/* The machines behind the address, the holder itself before a backup client that only shares its name. */
function ipHolders(r) {
  const real = r.holders.filter(b => b.ci && b.role !== 'declared');
  const main = real.filter(b => b.role !== 'backup');
  return [...new Map((main.length ? main : real).map(b => [b.ci.id, b.ci])).values()];
}

const ipVlan = (n) => (n && n.vlan ? `${n.vlan}${n.vlanName ? ` (${n.vlanName})` : ''}` : '');
/* "10.1.2.0/24 (Server PRD) · VLAN 120 (SRV)" of an IPAM network. */
const ipNetText = (n) => (n ? [`${n.cidr}${n.descr ? ` (${n.descr})` : ''}`, ipVlan(n) && `VLAN ${ipVlan(n)}`, n.site].filter(Boolean).join(' · ') : '');
const ipCustom = (x, key) => { const hit = Object.entries(x?.custom || {}).find(([k]) => k.trim().toLowerCase() === key); return hit ? hit[1] : ''; };
const ipIpamGap = (st) => (!st.configured ? 'Chưa khai nguồn IPAM nên chưa biết dải mạng, VLAN.' : !st.readAt ? 'Nguồn IPAM đã khai nhưng chưa đọc được lần nào.' : '');

function ipAnswerHtml(r, past) {
  const cis = ipHolders(r), names = [...new Set(r.holders.map(b => b.label).filter(Boolean))];
  if (!r.conflict && cis.length === 1) r.holders.forEach(b => { if (!b.ci) b.of = cis[0]; });      // a source that only has a name (IPAM) links to it too
  const src = [...new Set(r.holders.map(b => b.sourceLabel))].join(', ');
  const who = r.conflict ? `IP ${esc(r.ip)} ${past ? 'lúc đó ở' : 'đang ở'} ${fmtInt(cis.length)} máy cùng lúc`
    : cis.length || names.length ? `IP ${esc(r.ip)} ${past ? 'lúc đó do' : 'đang do'} ${cis.length ? cis.map(c => esc(c.name)).join(', ') : names.map(esc).join(', ')} giữ`
      : r.closed ? `IP ${esc(r.ip)} ${past ? 'lúc đó có máy giữ' : 'đang có máy giữ'}, từ nguồn vai trò của bạn không được xem`
        : `Không nguồn nào ${past ? 'báo IP này tại thời điểm đó' : 'đang báo IP này'}`;
  const net = ipNetText(r.ipam?.network), entry = r.ipam?.entry, gap = ipIpamGap(r.ipamState);
  const ipam = gap || (net || entry ? [net && `Dải ${net}`, entry && `IPAM ghi: ${[entry.hostname, entry.descr, ipCustom(entry, 'usage')].filter(Boolean).join(' · ') || 'có khai, không có tên'}`].filter(Boolean).join('. ')
    : 'IP này không có trong IPAM và không thuộc dải nào đã khai.');
  const past0 = r.history.filter(b => !b.current);      // open bindings are the "Đang giữ" rows: never twice
  const m = !r.holders.length && /^(\d+\.\d+\.\d+)\.\d+$/.exec(r.ip);
  return `<section class="panel ip-answer"><p class="ip-who">${r.conflict ? uiLevelPill('bad') : ''} <strong>${who}</strong>${src ? ` <span class="muted-sub sr-inline">theo ${esc(src)}</span>` : ''}</p>
      <p class="muted-sub">${esc(ipam)}</p>
      ${past && cis.length ? '<p class="muted-sub">Sơ đồ và thông tin bên dưới là hiện tại, không phải tại thời điểm đã chọn.</p>' : ''}
      ${r.findings.length ? xcFindingsHtml(r.findings) : ''}
      ${m ? `<p><button class="btn btn-secondary btn-sm" type="button" id="ipNet" data-net="${esc(`${m[1]}.0/24`)}">Tra cả dải ${esc(`${m[1]}.0/24`)}</button></p>` : ''}</section>
    <div id="ipObj"></div>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">${esc(r.ip)}: ${past ? 'máy giữ tại thời điểm đã chọn' : 'máy đang giữ'}</div>
      ${xcIpRowsHtml(xcIpByObject(r.holders), { empty: past ? 'Không ai giữ IP này tại thời điểm đó.' : 'Không nguồn nào đang báo IP này.' })}
      <div class="panel-title ip-sub" role="heading" aria-level="2">Đã gán trước đây (13 tháng)</div>
      ${xcIpRowsHtml(xcIpByObject(past0), { empty: 'Chưa có lần gán nào đã đóng.' })}</section>`;
}

/* ---------------------------------------------------------------- the object in the centre */
const IP_ICON = { vm: '<i data-lucide="monitor"></i>', hypervisor_host: '<i data-lucide="server"></i>', cluster: '<i data-lucide="boxes"></i>', physical_server: '<i data-lucide="server-cog"></i>',
  dc_asset: '<i data-lucide="warehouse"></i>', datastore: '<i data-lucide="database"></i>', storage_volume: '<i data-lucide="layers"></i>', storage_array: '<i data-lucide="hard-drive"></i>',
  backup_client: '<i data-lucide="database-backup"></i>', system: '<i data-lucide="box"></i>', owner: '<i data-lucide="user-round"></i>', ip: '<i data-lucide="network"></i>', gap: '<i data-lucide="unlink"></i>' };
const ipKind = (t) => enCap(EN_CI_TYPE[t] || t);
/* One fact under the name: what tells this object apart, never a number of an area the reader may not see. */
function ipFact(n) {
  const maker = [n.vendor || n.brand, n.model].filter(Boolean).join(' ');
  return { vm: n.ip || 'chưa có IP', hypervisor_host: n.cluster && `Cluster ${n.cluster}`, physical_server: maker, dc_asset: n.rack ? `Tủ ${n.rack}` : n.location || 'Chưa đặt vào tủ',
    datastore: n.dsType, storage_volume: n.kind === 'lun' ? 'LUN' : n.array && `Trên ${n.array}`, storage_array: maker, cluster: n.vcenterKey && uiVcName(n.vcenterKey) }[n.type] || '';
}

/* Draws the object at the end of `ids` (the holder when the trail is empty). move = the reader came from another object: go to it. */
async function ipObject(ids, move = false) {
  const box = $('#ipObj'), r = ip360.r;
  if (!box || !r) return;
  const holders = ipHolders(r), id = ids.length ? ids[ids.length - 1] : (holders[0] || {}).id;
  const seq = ++ip360.seq;
  ip360.ids = ids.length ? ids : id ? [id] : [];
  ip360.open.clear();
  if (!id) { box.innerHTML = ''; return; }
  holders.forEach(c => ip360.names.set(c.id, c.name));
  box.innerHTML = `<section class="panel">${uiLoading('Đang đọc các đối tượng liên quan…')}</section>`;
  if (move) box.scrollIntoView({ block: 'start' });
  let a, own = null, ci;
  try { [a, ci] = await Promise.all([api.cmdb.ciAround(id), api.cmdb.ciDetail(id)]); } catch (err) {
    if (seq !== ip360.seq) return;
    box.innerHTML = `<section class="panel">${uiError(err.message, 'data-ip-retry', '', 'Không mở được đối tượng này')}</section>`;
    box.querySelector('[data-ip-retry]').onclick = () => ipObject(ids);
    return;
  }
  await Promise.all([a.ci.type === 'vm' && a.systems && api.owners.systemOfVm(id).then(x => { own = x; }, err => { own = { error: err.message }; }),
    ...ip360.ids.filter(x => !a.nodes[x] && !ip360.names.has(x)).map(x => api.cmdb.ciDetail(x).then(c => ip360.names.set(x, c.name), () => {}))]);      // a shared link names its whole trail
  if (seq !== ip360.seq) return;
  Object.values(a.nodes).forEach(n => ip360.names.set(n.id, n.name));
  Object.assign(ip360, { a, own });
  const n = a.ci, retired = n.status === 'retired';
  box.innerHTML = `<section class="panel rel-top">${ipTrailHtml(holders)}
      <div class="rel-head"><span class="rel-ico" aria-hidden="true">${IP_ICON[n.type] || ''}</span>
        <div class="rel-name"><h2 id="ipObjName" tabindex="-1">${esc(n.name)}</h2><p class="muted-sub">${esc([ipKind(n.type), n.type === 'cluster' ? '' : ipFact(n), n.vcenterKey && uiVcName(n.vcenterKey)].filter(Boolean).join(' · '))}</p></div>
        <span class="en-head-mark" id="ipObjMark">${retired ? uiTag('không còn thấy') : ''}</span>
        <a class="btn btn-secondary btn-sm rel-card" href="${esc(uiEntityHref('ci', n.name, '', n.id))}">Mở thẻ đầy đủ</a></div>
      <p class="en-lead" id="ipObjLead" role="status">${retired ? `Các nguồn không còn thấy đối tượng này từ ${esc(uiDateTime(ci.lastSeen, 'short'))}, nên không có liên kết hiện tại.` : 'Đang đọc tình trạng…'}</p>
      <div id="ipObjKpi">${retired ? '' : uiKpiStrip(ipKpi(null, a))}</div></section>
    <section class="panel" id="ipObjMap"${retired ? ' hidden' : ''}></section>
    <section class="panel en-areas" id="ipObjAct" hidden></section>
    <section class="panel" id="ipObjOwner">${ipOwnerHtml(a, own)}</section>
    <div id="ipObjInfo"></div>
    <section class="panel" id="ipObjNet">${ipNetworkHtml(a)}</section>`;
  ipMapDraw();
  box.onclick = ipClick;
  refreshIcons();
  if (move) uiGoTo(box, 'start', $('#ipObjName'));
  if (!retired) ipCard(ci, seq);
}

function ipTrailHtml(holders) {
  const ids = ip360.ids, last = ids[ids.length - 1], name = (id) => esc(ip360.names.get(id) || `Đối tượng ${id}`);
  const pick = holders.length > 1 ? `<div class="ip-pick"><span class="muted-sub">${fmtInt(holders.length)} máy cùng giữ IP này, xem:</span>${holders.map(c =>
    `<a class="btn btn-secondary btn-sm" href="${esc(ipHref(ip360.ip, [c.id], ip360.at))}"${c.id === ids[0] ? ' aria-current="true"' : ''}>${esc(c.name)}</a>`).join('')}</div>` : '';
  const trail = ids.length > 1 || !holders.some(c => c.id === last) ? `<nav class="rel-trail" aria-label="Các đối tượng vừa xem"><ol>
      <li><a href="${esc(ipHref(ip360.ip, [], ip360.at))}">IP ${esc(ip360.ip)}</a></li>${ids.map((id, i) => `<li>${i === ids.length - 1 ? `<span aria-current="page">${name(id)}</span>`
    : `<a href="${esc(ipHref(ip360.ip, ids.slice(0, i + 1), ip360.at))}">${name(id)}</a>`}</li>`).join('')}</ol></nav>` : '';
  return pick + trail;
}

/* The object's own card: level, what needs work, facts. It comes after the map, which does not wait for it. */
async function ipCard(ci, seq) {
  const [full, ev] = await Promise.all([enFullCard(ci), uiCan(EN_SEES.events) ? api.cmdb.ciTimeline(ci.id).then(t => t.open, () => null) : null]);
  if (seq !== ip360.seq) return;
  // cards are found by name + vCenter: a twin with the same name must not lend its figures to this object
  const same = full && full.d.ci && full.d.ci.id === ci.id;
  const p = same ? full.p : { type: 'ci', id: String(ci.id) }, d = same ? full.d : { ...ci, ci: { id: ci.id } };
  let all = enAreasOf(p, same ? d : ci).filter(x => !['events', 'score', 'impact'].includes(x.key));      // impact = the map itself
  if (ev) {
    const x = enEventAreas(ci, ev, all);
    all = [x.events, ...all.map(y => (y.key === 'zabbix' && x.zabbix) || y)];
  }
  const areas = enSeen(all), need = enBlock(areas, true), sum = enSummary(d, areas, areas.length < all.length);
  $('#ipObjMark').innerHTML = sum.mark;
  $('#ipObjLead').textContent = sum.lead;
  $('#ipObjKpi').innerHTML = uiKpiStrip(ipKpi(same ? full : null, ip360.a));
  const act = $('#ipObjAct');
  act.hidden = !need.length;
  act.innerHTML = `<div class="panel-title" role="heading" aria-level="2">Cần xử lý</div>${need.map(x => `<div class="en-area" data-en-key="${x.key}">${enAreaInner({ ...x, body: '' }, false)}</div>`).join('')}`;
  $('#ipObjInfo').innerHTML = p.type === 'vm' ? enVmInfoHtml(d, false) : enInfoHtml(p, d);
  refreshIcons();
}

/* At most four figures: the ones that say how this kind of object is doing; without its card, how much hangs on it. */
const ipKpi = (card, a) => ipFigures(card, a).slice(0, 4);
function ipFigures(card, a) {
  const lvl = (lv) => (enLv(lv) ? { cls: lv, text: uiLevelText(lv) } : undefined);
  const count = (label, b) => (b ? [{ label, value: fmtInt(b.total) }] : []);
  const sys = a.systems ? [{ label: 'Hệ thống phục vụ', value: fmtInt(a.systems.total), sub: a.systems.unassigned ? `${fmtInt(a.systems.unassigned)} VM chưa gán hệ thống` : '' }] : [];
  const hosts = new Set(a.hardware.paths.flatMap(p => p.ids).filter(i => a.nodes[i].type === 'hypervisor_host')).size;
  const spread = [...count('VM', a.vms), ...sys, ...(a.ci.type === 'hypervisor_host' ? [] : [{ label: a.ci.type === 'vm' ? 'Host đang chạy' : 'Host chạy các VM', value: fmtInt(hosts) }]), ...count('Đường lưu trữ', a.storage)];
  if (!card) return spread;
  const { p, d } = card;
  if (p.type === 'vm') {
    const c = d.config, k = d.contention, b = d.backup && d.backup.client, used = c.diskProvGB ? 100 * (c.diskUsedGB || 0) / c.diskProvGB : null;
    return [{ label: 'vCPU · RAM', value: `${uiNumber(c.vcpu)} · ${uiNumber(c.ramGB)}`, unit: ' GB' }, { label: 'Disk đã dùng', value: enPct(used), sub: `${uiNumber(c.diskUsedGB, 0)} / ${uiNumber(c.diskProvGB, 0)} GB` },
      ...(uiCan('capacity') ? [{ label: 'Chờ CPU · trễ disk', value: k ? `${ctnN(k.readyPct, 1)} % · ${ctnN(k.latencyMs)} ms` : '—', sub: k ? '' : c.isPoweredOn ? 'Chưa có số đo' : 'VM đang tắt', status: k && k.level !== 'ok' ? lvl(k.level) : undefined }] : []),
      ...(d.backup ? [{ label: 'Backup gần nhất', value: b && b.lastSuccessAt ? uiDateTime(b.lastSuccessAt, 'date') : 'Chưa có', sub: b && b.rpoHours ? `RPO ${uiNumber(b.rpoHours)} giờ` : '', status: b && b.status !== 'ok' ? lvl(b.status) : undefined }] : [])];
  }
  if (p.type === 'host' && d.capacity) {
    const c = d.capacity, st = c.overall && c.overall.cls !== 'ok' ? lvl(c.overall.cls) : undefined, ram = (c.ramPct || 0) >= (c.cpuPct || 0);      // the level is that of the higher of the two
    return [{ label: 'CPU theo ngưỡng', value: enPct(c.cpuPct), status: ram ? undefined : st }, { label: 'RAM theo ngưỡng', value: enPct(c.ramPct), status: ram ? st : undefined }, ...count('VM trên host', a.vms), ...sys];
  }
  if (p.type === 'server' && d.ome) {
    const w = d.ome.warranty || {};
    return [{ label: 'Phần cứng', value: d.ome.level && enLv(d.ome.level) ? uiLevelText(d.ome.level) : 'Chưa rõ' }, { label: 'Bảo hành Dell đến', value: w.dellEnd ? uiDate(w.dellEnd) : 'Chưa có', sub: w.daysLeft == null ? '' : w.daysLeft < 0 ? `hết ${fmtInt(-w.daysLeft)} ngày trước` : `còn ${fmtInt(w.daysLeft)} ngày` },
      ...count('VM', a.vms), ...sys];
  }
  if (p.type === 'datastore' && d.capacity) {
    return [{ label: 'Đã dùng', value: enPct(d.capacity.usedPct), status: d.level !== 'ok' ? lvl(d.level) : undefined }, { label: 'Còn trống', value: uiNumber(d.capacity.freeGB, 0), unit: ' GB' }, ...count('VM', a.vms), ...sys];
  }
  return spread;
}

/* ---------------------------------------------------------------- relation map */
/* n: a CI of the map, or {type, name, fact} of something that is not one (system, owner, IP, gap). */
function ipNode(n, { href = n.id ? ipStep(n.id) : '', weak = false, kind = ipKind(n.type), fact = n.fact ?? ipFact(n), on = false } = {}) {
  const lv = enLv(n.state), body = `<span class="rel-ico" aria-hidden="true">${IP_ICON[n.type] || ''}</span><span class="rel-tx"><span class="rel-k">${esc(kind)}</span><b>${esc(n.name)}</b>${fact ? `<span class="rel-f${n.type === 'vm' || n.type === 'ip' ? ' mono' : ''}">${esc(fact)}</span>` : ''}${
    n.powerOn === false ? uiTag('đang tắt') : ''}${weak ? uiTag('ghép theo tên') : ''}${lv && lv !== 'ok' ? uiLevelPill(lv) : ''}</span>`;
  const cls = `rel-node${on ? ' is-on' : ''}${n.type === 'gap' ? ' is-gap' : ''}${weak ? ' is-weak' : ''}`;
  return href ? `<a class="${cls}" href="${esc(href)}">${body}</a>` : `<span class="${cls}">${body}</span>`;
}
const ipGap = (name, kind = 'Chưa có dữ liệu') => ipNode({ type: 'gap', name, fact: '' }, { kind });
const ipChain = (nodes) => `<ol class="rel-chain">${nodes.map(x => `<li>${x}</li>`).join('')}</ol>`;

/* rows: HTML per chain; the first few, then a button; the server sends at most 200 of `total`. */
function ipBranch(key, icon, label, rows, { total = rows.length, wrap = false, note = '' } = {}) {
  const all = ip360.open.has(key), n = wrap ? IP_SHOWN : IP_SHOWN_CHAINS, shown = all ? rows : rows.slice(0, n);
  const more = rows.length > n ? `<button class="btn btn-ghost btn-sm" type="button" data-ip-more="${key}" aria-expanded="${all}">${all ? 'Thu gọn' : `Xem tất cả ${fmtInt(total)}`}</button>` : '';
  return `<li class="rel-branch"><h3><span aria-hidden="true">${IP_ICON[icon]}</span>${esc(label)}${total > 1 ? ` <span class="muted-sub sr-inline">${fmtInt(total)}</span>` : ''}</h3>
    <div class="rel-rows${wrap ? ' is-wrap' : ''}">${shown.join('')}</div>${more || note ? `<p class="rel-more">${more}${all && total > rows.length ? `<span class="muted-sub">Hiện ${fmtInt(rows.length)} mục nặng nhất trong ${fmtInt(total)}.</span>` : ''}${note ? `<span class="muted-sub">${esc(note)}</span>` : ''}</p>` : ''}</li>`;
}

function ipMapHtml(a) {
  const c = a.ci, many = c.type !== 'vm', out = [], node = (i) => a.nodes[i];
  const chain = (p, gap) => ipChain([...p.ids.map((i, k) => ipNode(node(i), { weak: p.weak.includes(i), fact: [ipFact(node(i)), k === 0 && p.vms && many ? `${fmtInt(p.vms)} VM` : ''].filter(Boolean).join(' · ') })), gap(p.ids)].filter(Boolean));
  const single = (p) => ipNode(node(p.ids[0]), { weak: p.weak.length > 0 });
  const s = a.systems;
  if (s) {
    const rows = s.items.map(x => ipChain([ipNode({ type: 'system', name: x.name, fact: [x.criticalityLabel, many ? `${fmtInt(x.vms)} VM` : x.code].filter(Boolean).join(' · ') }, { kind: 'Hệ thống', href: `#/systems?id=${encodeURIComponent(x.id)}` }),
      x.ownerEmail ? ipNode({ type: 'owner', name: x.ownerName || x.ownerEmail, fact: x.ownerName ? x.ownerEmail : '' }, { kind: 'Owner' }) : ipGap('Chưa có owner', 'Owner')]));
    if (s.unassigned) rows.push(ipChain([ipGap(many ? `${fmtInt(s.unassigned)} VM chưa gán hệ thống` : 'Chưa gán hệ thống', 'Hệ thống')]));
    out.push(ipBranch('systems', 'owner', 'Trách nhiệm', rows.length ? rows : [ipChain([ipGap('Không có VM nào phía trên', 'Hệ thống')])], { total: s.total }));
  } else out.push(ipBranch('systems', 'owner', 'Trách nhiệm', [ipChain([ipGap('Bạn không có quyền xem owner', 'Hệ thống')])]));
  if (a.vms) out.push(ipBranch('vms', 'vm', 'VM', a.vms.paths.length ? a.vms.paths.map(single) : [ipGap('Không có VM nào', 'VM')], { total: a.vms.total, wrap: true }));
  if (a.clusters.paths.length) out.push(ipBranch('clusters', 'cluster', 'Cluster', a.clusters.paths.map(p => ipChain([single(p)])), { total: a.clusters.total }));
  const has = (ids, t) => c.type === t || ids.some(i => node(i).type === t);
  const noAsset = () => ipGap('Chưa có trong sổ thiết bị', 'Thiết bị DC');
  const hwGap = (ids) => {
    if (has(ids, 'storage_array')) return '';
    if (!has(ids, 'physical_server')) return ipGap('Chưa ghép được máy vật lý', 'Máy chủ vật lý');
    return has(ids, 'dc_asset') ? '' : noAsset();
  };
  const hw = a.hardware.paths.map(p => chain(p, hwGap));
  if (!hw.length && c.type === 'physical_server') hw.push(ipChain([noAsset()]));
  out.push(ipBranch('hardware', 'physical_server', 'Phần cứng', hw.length ? hw : [ipChain([ipGap('Không thấy máy chủ nào', 'Host')])],
    { total: a.hardware.total, note: ['datastore', 'storage_volume', 'storage_array'].includes(c.type) && a.vms.total ? 'Host đang chạy các VM trên đây, không phải mọi host nối tới.' : '' }));
  const st = a.storage.paths.map(p => chain(p, (ids) => (!has(ids, 'storage_volume') && !has(ids, 'storage_array') ? ipGap('Chưa ghép được volume', 'Volume') : '')));
  if (st.length || ['vm', 'hypervisor_host', 'cluster'].includes(c.type)) out.push(ipBranch('storage', 'datastore', 'Storage', st.length ? st : [ipChain([ipGap('Chưa thấy datastore nào', 'Datastore')])], { total: a.storage.total }));
  if (a.backup && c.type !== 'backup_client') {
    out.push(ipBranch('backup', 'backup_client', 'Backup', a.backup.paths.length ? a.backup.paths.map(single) : [ipGap('Chưa thấy client backup nào', 'Client backup')], { total: a.backup.total, wrap: true }));
  }
  const net = a.network;
  if (net) {
    const rows = net.rows.filter(x => x.ip).map(x => ipChain([ipNode({ type: 'ip', name: x.ip, fact: [x.nic, x.mac].filter(Boolean).join(' · ') }, { kind: x.roleLabel, href: ipHref(x.ip), on: x.ip === ip360.ip }),
      x.portgroup && ipNode({ type: 'ip', name: x.portgroup, fact: [(x.vlanType === 'access' ? 'VLAN ' : '') + ipVlanText(x).replace(/^(.{36}).{4,}$/, '$1…'), x.vswitch].filter(Boolean).join(' · ') }, { kind: 'Port group', href: x.vlanId ? ipHref(`VLAN ${x.vlanId}`) : '' }),
      x.ipam?.network ? ipNode({ type: 'ip', name: x.ipam.network.cidr, fact: [x.ipam.network.descr, ipVlan(x.ipam.network) && `VLAN ${ipVlan(x.ipam.network)}`].filter(Boolean).join(' · ') }, { kind: 'Dải mạng', href: ipInputOk(x.ipam.network.cidr) ? ipHref(x.ipam.network.cidr) : '' })
        : ipGap(net.ipamState.readAt ? 'Không thuộc dải nào trong IPAM' : 'Chưa có dữ liệu IPAM', 'Dải mạng')].filter(Boolean)));
    if (rows.length) out.push(ipBranch('network', 'ip', 'Mạng', rows));
  }
  return `<div class="panel-title" role="heading" aria-level="2">Sơ đồ quan hệ${uiInfo('Bấm một ô để xem mọi thứ xoay quanh đối tượng đó. Mức trên ô là sự kiện nặng nhất đang mở. Ô nét đứt là chưa có dữ liệu hoặc ghép theo tên.', 'Sơ đồ quan hệ')}</div>
    <div class="rel-map"><div class="rel-centre">${ipNode(c, { href: '', on: true })}</div><ul class="rel-branches">${out.join('')}</ul></div>`;
}
function ipMapDraw() {
  $('#ipObjMap').innerHTML = ipMapHtml(ip360.a);
  refreshIcons();
}

/* ---------------------------------------------------------------- owner */
/* The IPAM keeps an owner of its own: shown beside ICO's, and marked when the two do not name the same people. */
function ipIpamOwners(a) {
  return [...new Set(((a.network || {}).rows || []).filter(x => x.ipam?.entry).map(x => ipCustom(x.ipam.entry, 'owner')).filter(Boolean))];
}
function ipSameOwner(text, s) {
  const norm = (x) => uiFold(x).trim(), t = norm(text);
  return [s.ownerEmail, s.ownerName, s.deputyEmail, s.deputyName, s.department, String(s.ownerEmail || '').split('@')[0]].map(norm).some(x => x.length > 2 && (t.includes(x) || (t.length > 2 && x.includes(t))));
}

function ipOwnerHtml(a, own) {
  const head = (tools = '') => `<div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Owner &amp; hệ thống</div>${tools ? `<div class="panel-toolbar">${tools}</div>` : ''}</div>`;
  if (!a.systems) return `${head()}${uiEmpty('Vai trò của bạn không được xem owner.')}`;
  const can = uiCanManageOwners();
  if (a.ci.type !== 'vm') {
    const s = a.systems;
    if (!s.vms) return `${head()}${uiEmpty('Không có VM nào gắn với đối tượng này nên chưa có owner.')}`;
    return `${head()}<p class="panel-sub">${esc(ipKind(a.ci.type))} không gán owner trực tiếp: đây là owner của ${fmtInt(s.vms)} VM liên quan${s.unassigned ? `, còn ${fmtInt(s.unassigned)} VM chưa gán hệ thống` : ''}.</p>
      ${s.items.length ? `<div class="table-scroll"><table class="data-table table-stack table-stack-inline" data-ui-sort><thead><tr><th>Hệ thống</th><th>Owner</th><th>Owner dự phòng</th><th>Mức quan trọng</th><th class="num">VM</th>${can ? '<th><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead>
      <tbody>${s.items.map(x => `<tr><td>${uiSystemLink(x.id, x.name)}</td><td class="wrap" data-label="Owner"><span>${x.ownerEmail ? `${esc(x.ownerName || '')} <span class="mono">${esc(x.ownerEmail)}</span>` : uiTag('Chưa có owner')}</span></td><td class="mono" data-label="Dự phòng">${esc(x.deputyEmail || '—')}</td>
        <td data-label="Mức quan trọng">${esc(x.criticalityLabel)}</td><td class="num" data-label="VM">${fmtInt(x.vms)}</td>${can ? `<td><button class="btn btn-ghost btn-sm" type="button" data-ip-owner="${x.id}" aria-label="${esc(`Sửa owner của ${x.name}`)}">Sửa owner</button></td>` : ''}</tr>`).join('')}</tbody></table></div>
        ${s.total > s.items.length ? `<p class="muted-sub">Hiện ${fmtInt(s.items.length)} / ${fmtInt(s.total)} hệ thống.</p>` : ''}` : ''}`;
  }
  if (!own || own.error) return `${head()}${uiError((own && own.error) || 'Không đọc được hệ thống của VM.', 'data-ip-reload')}`;
  const s = own.system, ipam = ipIpamOwners(a);
  const ipamRow = ipam.length ? [['Owner theo IPAM', `${ipam.map(esc).join(', ')} ${s && ipam.some(x => ipSameOwner(x, s)) ? '' : uiTag('cần đối chiếu')}`]] : [];
  if (!s) return `${head(can ? '<button class="btn btn-primary btn-sm" type="button" data-ip-assign>Gán hệ thống</button>' : '')}<p>VM này chưa thuộc hệ thống nào nên chưa có owner.</p>${ipamRow.length ? enDl(ipamRow) : ''}`;
  const auto = s.source !== 'manual';
  return `${head(can ? `<button class="btn btn-secondary btn-sm" type="button" data-ip-assign>Đổi hệ thống</button><button class="btn btn-secondary btn-sm" type="button" data-ip-owner="${s.id}">Sửa owner</button>` : '')}
    ${enDl([['Hệ thống', `${uiSystemLink(s.id, s.name)} <span class="muted-sub mono">${esc(s.code)}</span>`], ...enOwnerRows(s), ...enSystemRows(s),
      ['VM được gán bằng', `${esc(OS_SRC[s.source] || s.source)}<span class="muted-sub">${esc([s.assignedBy && `bởi ${s.assignedBy}`, s.assignedAt && `lúc ${uiDateTime(s.assignedAt, 'short')}`].filter(Boolean).join(' '))}</span>`], ...ipamRow])}
    ${can ? `<p class="muted-sub">VM nằm sai hệ thống: bấm Đổi hệ thống. Đúng hệ thống nhưng sai người: bấm Sửa owner, áp dụng cho mọi VM của hệ thống.${auto ? ' Gán tay ở đây được giữ qua các lần đồng bộ sau; nếu nhiều VM cùng sai thì sửa quy tắc ở Cài đặt → Owner.' : ''}</p>` : ''}`;
}

/* ---------------------------------------------------------------- network */
function ipNetworkHtml(a) {
  const net = a.network, head = '<div class="panel-title" role="heading" aria-level="2">Mạng</div>';
  if (!net) return `${head}${uiEmpty('Vai trò của bạn không được xem thông tin mạng.')}`;
  if (!net.rows.length) return `${head}${uiEmpty(a.ci.type === 'vm' || a.ci.type === 'hypervisor_host' ? 'Không nguồn nào báo IP hay card mạng của đối tượng này.' : `ICO không đọc IP riêng của ${EN_CI_TYPE[a.ci.type] || 'đối tượng'} này.`)}`;
  const gap = ipIpamGap(net.ipamState), N = (x) => x.ipam?.network || {};
  const said = (x) => { const e = x.ipam?.entry; return e ? [e.hostname, ipCustom(e, 'usage') || e.descr, ipCustom(e, 'zone'), ipCustom(e, 'owner') && `owner ${ipCustom(e, 'owner')}`].filter(Boolean).join(' · ') || 'Có khai, không có tên' : '—'; };
  const vlan = (x) => {
    const has = x.vlanId ? `<a class="entity-link" href="${esc(ipHref(`VLAN ${x.vlanId}`))}">${esc(ipVlanText(x))}</a>` : esc(ipVlanText(x));
    const ipam = ipVlan(N(x));
    return has ? `${has}${x.vlanDiffers ? `<span class="muted-sub">IPAM ghi ${esc(ipam)} ${uiTag('cần đối chiếu')}</span>` : ''}` : ipam ? `${esc(ipam)}<span class="muted-sub">theo IPAM</span>` : '—';
  };
  return `${head}<div class="table-scroll"><table class="data-table table-stack table-stack-inline"><thead><tr><th>IP</th><th>Card mạng</th><th>MAC</th><th>Port group</th><th>VLAN</th><th>Dải mạng</th><th>IPAM ghi</th><th>Nguồn</th></tr></thead>
    <tbody>${net.rows.map(x => `<tr><td class="mono">${x.ip ? (x.ip === ip360.ip ? `<b>${esc(x.ip)}</b>` : `<a class="entity-link" href="${esc(ipHref(x.ip))}">${esc(x.ip)}</a>`) : 'chưa có IP'}</td><td class="wrap" data-label="Card mạng"><span>${esc(x.nic || '—')}${x.role === 'guest' ? '' : `<span class="muted-sub">${esc(x.roleLabel)}</span>`}${
    x.connected === false ? ` ${uiTag('không cắm')}` : ''}</span></td>
      <td class="mono" data-label="MAC">${esc(x.mac || '—')}</td><td class="wrap" data-label="Port group"><span>${ipPgName(x)}</span></td><td class="wrap" data-label="VLAN"><span>${vlan(x)}</span></td>
      <td class="wrap" data-label="Dải mạng"><span>${N(x).cidr ? `<span class="mono">${esc(N(x).cidr)}</span>${N(x).descr ? `<span class="muted-sub">${esc(N(x).descr)}</span>` : ''}` : '—'}</span></td>
      <td class="wrap" data-label="IPAM ghi"><span>${esc(said(x))}</span></td><td data-label="Nguồn">${esc(x.sourceLabel)}</td></tr>`).join('')}</tbody></table></div>
    ${gap ? `<p class="muted-sub">${esc(gap)}</p>` : ''}${ipSwitchesHtml(net.switches, a.ci.type)}`;
}

/* Virtual switches of the host with the physical NICs under them and the switch port each NIC is plugged into. */
function ipSwitchesHtml(list, type) {
  if (!list.length) return '';
  const speed = (m) => `${uiNumber(m / 1000)} Gb/s`;
  const rows = list.flatMap(s => (s.uplinks.length ? s.uplinks : [null]).map((u, i) => `<tr><td class="wrap">${esc(s.name || 'Chưa gắn switch nào')}${i ? '' : `<span class="muted-sub">${esc([{ dvs: 'Distributed switch', std: 'Standard switch' }[s.kind], s.version, s.mtu && `MTU ${s.mtu}`].filter(Boolean).join(' · '))}</span>`}</td>
      <td class="mono" data-label="Card vật lý">${u ? esc(u.device) : 'không có'}</td><td data-label="Tốc độ">${u ? u.mbps || s.kind === 'none' ? esc(u.mbps ? speed(u.mbps) : 'chưa cắm') : `${uiLevelPill('warn')} mất kết nối` : '—'}</td>
      <td class="mono" data-label="MAC">${esc((u && u.mac) || '—')}</td><td class="wrap" data-label="Cổng switch vật lý"><span>${u && u.neighbor ? `${esc(u.neighbor)} <span class="mono">${esc(u.neighborPort || '')}</span><span class="muted-sub">theo ${esc(u.proto)}</span>` : 'chưa báo'}</span></td></tr>`));
  return `<div class="panel-title ip-sub" role="heading" aria-level="2">${type === 'vm' ? 'Switch ảo của VM trên host đang chạy' : 'Switch ảo và card vật lý'}</div>
    <div class="table-scroll"><table class="data-table table-stack table-stack-inline"><thead><tr><th>Switch ảo</th><th>Card vật lý</th><th>Tốc độ</th><th>MAC</th><th>Cổng switch vật lý</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>
    <p class="muted-sub">Cổng switch vật lý chỉ có khi switch bật CDP hoặc LLDP.</p>`;
}

/* ---------------------------------------------------------------- actions */
async function ipClick(e) {
  const more = e.target.closest('[data-ip-more]');
  if (more) {
    const k = more.dataset.ipMore;
    ip360.open[ip360.open.has(k) ? 'delete' : 'add'](k);
    ipMapDraw();
    $(`[data-ip-more="${k}"]`).focus();
    return;
  }
  const reload = () => ipObject(ip360.ids);
  if (e.target.closest('[data-ip-reload]')) { reload(); return; }
  const o = e.target.closest('[data-ip-owner]');
  if (o) {      // read again: the form starts from what is stored now, not from what this page loaded
    try { osOwnerForm(await api.owners.getSystem(o.dataset.ipOwner), { after: reload, focus: `[data-ip-owner="${o.dataset.ipOwner}"]` }); } catch (err) { uiFail('Chưa mở được hệ thống', err); }
    return;
  }
  if (e.target.closest('[data-ip-assign]')) {
    const c = ip360.a.ci, s = ip360.own.system;      // always the CI on screen, also when a twin has the same name
    osAssignDialog([c.id], c.name, reload, s ? { move: true, exclude: s.id, undoTo: s.source === 'manual' ? s.id : null, current: `${s.code} — ${s.name}` } : {});
  }
}
