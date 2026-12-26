/* =========================================================
   Quản lý thông tin → Hệ thống & Owner (ICO v2 G2a): hệ thống nghiệp vụ, owner (Team Lead, email Entra),
   VM thuộc hệ thống; tab "VM chưa có owner" (độ phủ). Data: api.owners.*, nhập / xuất Excel cùng mẫu.
   Ghi: admin hoặc người có quyền "Quản trị Hệ thống & Owner" (Cài đặt → Người dùng & quyền).
   ========================================================= */
const OS_F0 = { q: '', owner: '', department: '', criticality: '', env: '' };      // no list filter
const osState = { sub: 'systems', link: '', list: null, at: 0, total: 0, facets: null, cov: null, error: null, sel: new Set(), file: null,
  key: '', dseq: 0, cur: null, rep: null,      // key = open system (string id), dseq = detail load counter, cur = {s, vms} shown, rep = DR / showback reports reused for a minute
  f: { ...OS_F0 }, covQ: '',
  cf: { vcenter: [], cluster: [], power: '', folder: '' }, msOpen: '',
  all: [], noOwner: false, askOwner: false, more: false, covMore: false, focusRow: '', hidden: [], names: new Map(),      // all = the unfiltered list (verdict)
  direct: false };      // direct = entered with ?id=: the open system comes first, no page verdict

const osCan = () => !!((osState.facets && osState.facets.canManage) || uiCanManageOwners());

/* Only the latest call may write the state: a slow answer to an older filter / pre-assign load must not land last. */
let osSeq = 0;
async function osLoad() {
  const seq = ++osSeq;
  try {
    const f = osState.f, qs = new URLSearchParams({ limit: '500' });
    Object.entries(f).forEach(([k, v]) => { if (v) qs.set(k, v); });
    const [list, facets, cov, all] = await Promise.all([api.owners.listSystems({ query: qs }), osState.facets ? osState.facets : api.owners.facets(),
      api.owners.coverage({ query: osCovQuery() }), Object.values(f).some(Boolean) ? api.owners.listSystems({ query: { limit: 500 } }) : null]);
    if (seq !== osSeq) return;
    let hidden = [];      // ticked VMs the filters no longer list
    if (osState.sub === 'unowned') {
      cov.items.forEach(v => osState.names.set(v.ciId, `${v.vm} (${v.ip || 'không có IP'})`));
      if (osState.sel.size && osCovFiltered()) {
        const match = new Set((await api.owners.coverage({ query: osCovQuery({ limit: '1', ids: 'true' }) })).ids);
        if (seq !== osSeq) return;
        hidden = [...osState.sel].filter(x => !match.has(x));
      }
    }
    osState.hidden = hidden;
    osState.list = list.items; osState.all = (all || list).items; osState.facets = facets; osState.cov = cov; osState.error = null; osState.at = Date.now();
  } catch (err) { if (seq === osSeq) osState.error = err.message; }
}

function osCovQuery(extra = {}) {
  const cf = osState.cf;
  return new URLSearchParams({ q: osState.covQ, limit: '500', vcenter: cf.vcenter.join(','), cluster: cf.cluster.join(','),
    power: cf.power, folder: cf.folder, ...extra });
}
const osCovFiltered = () => !!(osState.covQ || osState.cf.vcenter.length || osState.cf.cluster.length || osState.cf.power || osState.cf.folder);

/* The filters of the open tab live in the URL: a reload or a pasted link keeps the view (?id= stays the open system). */
function osFilterParams() {
  const f = osState.f, cf = osState.cf;
  return osState.sub === 'unowned' ? { q: osState.covQ, vc: cf.vcenter.join(','), cl: cf.cluster.join(','), power: cf.power, folder: cf.folder }
    : { q: f.q, owner: f.owner, dept: f.department, crit: f.criticality, env: f.env, noowner: osState.noOwner ? '1' : '' };
}
function osTakeUrl() {
  const p = uiHashParams(), now = osFilterParams();
  if (!Object.keys(now).some(k => p.has(k)) || Object.entries(now).every(([k, v]) => String(v || '') === (p.get(k) || ''))) return;
  const g = (k) => p.get(k) || '', many = (k) => g(k).split(',').filter(Boolean);
  if (osState.sub === 'unowned') { osState.covQ = g('q'); osState.cf = { vcenter: many('vc'), cluster: many('cl'), power: g('power'), folder: g('folder') }; }
  else { osState.f = { q: g('q'), owner: g('owner'), department: g('dept'), criticality: g('crit'), env: g('env') }; osState.noOwner = g('noowner') === '1'; }
  osState.list = null;
}

async function renderOwnersView() {
  const mount = $('#ownersMount');
  if (!mount) return;
  osBind();
  osTakeUrl();
  const id = osState.sub === 'systems' ? uiHashParams().get('id') || '' : '';     // #/systems?id=N opens that system in the pane
  const how = uiListEntry(osState, id, 'key');
  osState.direct = how === 'deep';
  const keep = uiSheetKeep(mount);
  if (!osState.list) { mount.innerHTML = uiLoading(); await osLoad(); }
  else if (Date.now() - (osState.at || 0) > 5000) { osRender(how, keep, true); await osLoad(); osRender(how); return; }   // back on the page: members may have changed elsewhere
  osRender(how, keep);
}

/* Conclusion first (MASTER §6): how much of the estate has a responsible owner. Level by coverage — 100 % ok, ≥ 90 % warn,
   ≥ 50 % bad, below crit — and the two next steps. */
/* One level per topic: both tabs read it. */
const osLevel = (pct) => (pct >= 100 ? 'ok' : pct >= 90 ? 'warn' : pct >= 50 ? 'bad' : 'crit');
function osVerdict() {
  const c = osState.cov, orphans = osState.all.filter(s => !s.ownerEmail).sort((a, b) => a.criticality - b.criticality || a.name.localeCompare(b.name)),
    noOwner = orphans.length, vms = c.total - c.owned;
  if (c.ownedPct === null) return '';
  const meta = `Độ phủ owner ${fmtPct(c.ownedPct)}`;
  if (osState.sub === 'unowned') {
    const hinted = c.items.filter(v => v.suggest).length;
    const also = c.inSystemNoOwner ? ` (thêm ${fmtInt(c.inSystemNoOwner)} VM thuộc hệ thống chưa có owner)` : '';
    return uiVerdict(osLevel(c.ownedPct), meta, c.unassigned ? `${fmtInt(c.unassigned)} VM chưa thuộc hệ thống nào${also}${hinted ? `; gán trước ${fmtInt(hinted)} VM đã có gợi ý theo thư mục` : ''}.` : 'Mọi VM đã thuộc một hệ thống.',
      [], 'Kết luận VM chưa thuộc hệ thống', hinted && osCan() ? `<button class="btn btn-primary btn-sm" type="button" data-os-accept>Gán theo gợi ý (${fmtInt(hinted)} VM)</button>` : '');
  }
  const parts = c.unassigned && c.inSystemNoOwner ? ` (${fmtInt(c.unassigned)} chưa thuộc hệ thống, ${fmtInt(c.inSystemNoOwner)} thuộc hệ thống chưa có owner)` : '';
  const sentence = vms ? `${fmtInt(vms)} / ${fmtInt(c.total)} VM chưa có owner${parts}${noOwner ? `; ${fmtInt(noOwner)} hệ thống cần người nhận, trước hết ${orphans[0].name}` : ''}.` : 'Mọi VM đều có owner.';
  const acts = [noOwner ? `<button class="btn btn-primary btn-sm" type="button" data-os-noowner>Gán owner cho ${fmtInt(noOwner)} hệ thống</button>` : '',
    c.unassigned ? `<a class="btn btn-secondary btn-sm" href="#/owners/unowned" data-nav-link="systems-unowned">Gán ${fmtInt(c.unassigned)} VM vào hệ thống</a>` : ''].join(' ');
  return uiVerdict(osLevel(c.ownedPct), meta, sentence, [], 'Kết luận owner', acts.trim());
}

/* One group per folder and suggested system. Weak evidence (fewer than 3 VMs, or two systems tied) is listed but not ticked. */
function osSuggestGroups(items) {
  const by = new Map();
  items.filter(v => v.suggest).forEach(v => {
    const k = JSON.stringify([v.suggest.systemId, v.vcenterKey, v.folderPath]);
    const g = by.get(k) || { s: v.suggest, folder: v.folderPath, vcenter: v.vcenterKey, ids: [] };
    g.ids.push(v.ciId); by.set(k, g);
  });
  return [...by.values()].map(g => ({ ...g, sure: g.s.vms >= 3 && !g.s.tie })).sort((a, b) => b.sure - a.sure || b.ids.length - a.ids.length);
}
function osEvidence(s) { return `${fmtInt(s.vms)}/${fmtInt(s.of ?? s.vms)} VM cùng thư mục${s.tie ? ', hai hệ thống bằng nhau' : ''}`; }

/* Every suggestion on the listed VMs: a preview by group (tick what is right), then one undo for all of it. */
function osAcceptAll() {
  const groups = osSuggestGroups(osState.cov.items);
  if (!groups.length) return;
  const rows = groups.map((g, i) => `<tr><td class="dc-pick"><input type="checkbox" data-os-g="${i}"${g.sure ? ' checked' : ''} aria-label="${esc(`Gán ${g.s.name}, thư mục ${g.folder}`)}"></td>
      <td><b>${esc(g.s.name)}</b><span class="muted-sub">${esc(g.s.code)}</span></td><td class="wrap" data-label="Thư mục">${esc(g.folder)}<span class="muted-sub">${esc(uiVcName(g.vcenter))}</span></td>
      <td class="wrap" data-label="Lý do">${osEvidence(g.s)}</td><td class="num" data-label="VM">${fmtInt(g.ids.length)}</td></tr>`).join('');
  uiPanelDialog('Gán theo gợi ý', `<p class="muted-sub">Gợi ý dựa trên VM khác cùng thư mục vCenter đã thuộc hệ thống. Nhóm có dưới 3 VM làm bằng chứng hoặc hai hệ thống bằng nhau chưa được tích sẵn.</p>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Nhóm gợi ý"><table class="data-table table-stack os-suggest"><thead><tr><th class="dc-pick"><span class="sr-only">Chọn</span></th><th>Hệ thống</th><th>Thư mục</th><th>Lý do</th><th class="num">VM</th></tr></thead><tbody>${rows}</tbody></table></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="osgSave"></button>`);
  const picked = () => [...document.querySelectorAll('[data-os-g]:checked')].map(x => groups[Number(x.dataset.osG)]);
  const count = () => {
    const n = picked().reduce((t, g) => t + g.ids.length, 0), b = $('#osgSave');
    b.textContent = n ? `Gán ${fmtInt(n)} VM` : 'Chọn ít nhất một nhóm';
    b.disabled = !n;
  };
  count();
  $('#spDialogBody').onchange = count;
  $('#osgSave').onclick = async () => {
    const by = new Map();
    picked().forEach(g => by.set(g.s.systemId, [...(by.get(g.s.systemId) || []), ...g.ids]));
    const total = [...by.values()].reduce((n, ids) => n + ids.length, 0), done = [];
    const reload = async () => { osState.at = 0; await osLoad(); osRender(); };
    $('#osgSave').disabled = true;
    try {
      for (const [id, ids] of by) { await api.owners.addMembers(id, { body: { ciIds: ids } }); done.push([id, ids]); }
    } catch (err) {
      await reload();
      uiSetStatus($('#spDialogMsg'), `Chưa gán hết (xong ${fmtInt(done.length)} / ${fmtInt(by.size)} hệ thống): ${err.message}`, 'error');
      $('#osgSave').disabled = false;
      return;
    }
    $('#spDialog').close();
    osState.sel.clear();
    await reload();
    uiToast(`Đã gán ${fmtInt(total)} VM vào ${fmtInt(by.size)} hệ thống.`, { undo: async () => {
      for (const [id, ids] of done) await api.owners.removeMembers(id, { body: { ciIds: ids } });
      await reload();
    } });
  };
}

/* The toolbar of the page card: writes as buttons, every file in one menu. */
function osActions(rows) {
  const can = osCan();
  return `${can ? `<button class="btn btn-primary btn-sm" type="button" data-os-add><i data-lucide="plus"></i>Thêm hệ thống</button>
      <button class="btn btn-secondary btn-sm" type="button" data-os-import><i data-lucide="upload"></i>Nhập Excel</button>
      <button class="btn btn-secondary btn-sm" type="button" data-os-mail title="Bản nháp email rà soát tài nguyên định kỳ gửi owner (ISO 27001)"><i data-lucide="mail"></i>Email rà soát</button>` : ''}
      ${uiMoreMenu([{ attr: 'data-os-report="pdf"', label: 'VM theo hệ thống (PDF)' }, { attr: 'data-os-report="xlsx"', label: 'VM theo hệ thống (Excel)' },
        { attr: 'data-os-export', label: 'File nhập lại được (Excel)', title: 'Danh sách hệ thống và VM, sửa rồi nhập lại' },
        rows && { attr: 'data-os-xlsx="systems"', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}`;
}

/* how: 'deep' = entered with ?id= naming another system (keep it, phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = after an action on the open system: keep it even outside the list (D7). */
function osRender(how = 'pick', keepSheet, listOnly = false) {
  if (how === 'deep' && !listOnly) osState.link = '';
  const mount = $('#ownersMount');
  if (!mount) return;
  const keep = keepSheet || uiSheetKeep(mount);
  if (osState.error) { mount.innerHTML = uiError(osState.error); keep(); return; }
  if (!osState.list) return;                    // a newer load is still running (it draws when done)
  uiSetHashParams(osFilterParams());
  const act = document.activeElement, caret = act && mount.contains(act) && act.id ? [act.id, act.selectionStart] : null;
  const unowned = osState.sub === 'unowned';
  let cached = null, pick = how === 'pick';
  if (unowned) {
    mount.innerHTML = osVerdict() + osUnownedHtml();
    mount.querySelector('.ui-listbar-more')?.addEventListener('toggle', (e) => { osState.covMore = e.target.open; });
    bindSortableHeaders('osUnowned', 'osUnowned', () => osRender());
    highlightSortHeaders('osUnowned', 'osUnowned');
    uiPhoneRows(mount.querySelector('.os-unowned'), 10);
  }
  else {
    const body = mount.querySelector('[data-os-body]');
    cached = body && body.dataset.osFor ? { key: body.dataset.osFor, html: body.innerHTML } : null;
    pick = pick && !(osState.key && mount.querySelector('.hm-split.hm-open'));      // a phone sheet showing a system outside the list (D7) stays
    mount.innerHTML = (osState.direct ? '' : osVerdict()) + osSystemsHtml(osSorted());
    mount.querySelector('.ui-listbar-more')?.addEventListener('toggle', (e) => { osState.more = e.target.open; });
  }
  refreshIcons();
  if (caret) {                                  // filters re-render the panel: keep the caret in the box being typed in
    const el = document.getElementById(caret[0]);
    if (el) { el.focus(); if (typeof caret[1] === 'number' && el.setSelectionRange) el.setSelectionRange(caret[1], caret[1]); }
  }
  if (unowned) { keep(); osBulkBar(); return; }
  osState.key = uiListSettle('#osList', 'osKey', osState.key, pick, keep);
  if (osState.askOwner && !listOnly) { osState.askOwner = false; osAskOwner(); }
  if (how !== 'deep' && cached && cached.key === osState.key) osRestore(cached.key, cached.html);      // a redraw of the list keeps the pane already filled
  else if (osState.key && !listOnly) osOpen(osState.key, how === 'deep');      // listOnly: the pane opens once, after the reload
}

/* Systems list order: no owner first (the verdict is about owner coverage), then the most critical (level 1), then name. */
const osSorted = () => osState.list.filter(s => !osState.noOwner || !s.ownerEmail).sort((a, b) => Number(!!a.ownerEmail) - Number(!!b.ownerEmail) || a.criticality - b.criticality || a.name.localeCompare(b.name));

async function osExportSystems(btn) {
  const f = osState.f, fc = osState.facets, label = (xs, v) => (xs.find(x => String(x.value) === String(v)) || {}).label;
  const list = osSorted();
  await uiExportList({ btn, filename: 'ICO_He_thong_Owner', title: 'Hệ thống & Owner',
    cols: [{ key: 'code', label: 'Mã' }, { key: 'name', label: 'Hệ thống' }, { key: 'department', label: 'Phòng ban' }, { key: 'project', label: 'Dự án' }, { key: 'criticality', label: 'Mức quan trọng' },
      { key: 'env', label: 'Môi trường' }, { key: 'owner', label: 'Owner' }, { key: 'ownerEmail', label: 'Email owner' }, { key: 'vms', label: 'Số VM', fmt: 'int' }],
    rows: list.map(s => ({ code: s.code, name: s.name, department: s.department || '', project: s.project || '', criticality: s.criticalityLabel || '', env: s.envLabel || '',
      owner: s.ownerEmail ? s.ownerName || '' : 'Chưa có owner', ownerEmail: s.ownerEmail || '', vms: s.vmCount })),
    notes: [['Tìm', f.q], ['Owner', f.owner], ['Phòng ban', f.department], ['Mức quan trọng', f.criticality && label(fc.criticality, f.criticality)], ['Môi trường', f.env && label(fc.envs, f.env)],
      osState.noOwner && ['Chỉ hệ thống chưa có owner', 'Có'], list.length >= 500 && ['Giới hạn', 'Chỉ gồm 500 hệ thống đầu — lọc để thu hẹp.']] });
}

/* The VM list of the open system (what its table shows), IP next to the name. */
async function osExportMembers(btn) {
  const { s, vms } = osState.cur;
  await uiExportList({ btn, filename: `ICO_VM_he_thong_${s.code}`.replace(/[^A-Za-z0-9_-]+/g, '_'), title: `VM của ${s.code}`,
    cols: [{ key: 'vm', label: 'VM' }, { key: 'ip', label: 'IP' }, { key: 'vcenter', label: 'vCenter' }, { key: 'cluster', label: 'Cluster' }, { key: 'source', label: 'Nguồn gán' }, { key: 'by', label: 'Người gán' }],
    rows: vms.map(v => ({ vm: v.vm, ip: v.ip || '', vcenter: v.vcenterKey || '', cluster: v.cluster || '', source: OS_SRC[v.source] || v.source, by: v.assignedBy || '' })),
    notes: [['Hệ thống', `${s.code} — ${s.name}`]] });
}

/* The VMs without a system, as filtered above (the page holds the first 500). */
async function osExportUnowned(btn) {
  const c = osState.cov, cf = osState.cf;
  await uiExportList({ btn, filename: 'ICO_VM_chua_thuoc_he_thong', title: 'VM chưa thuộc hệ thống',
    cols: [{ key: 'vm', label: 'VM' }, { key: 'ip', label: 'IP' }, { key: 'folder', label: 'Thư mục' }, { key: 'vcenter', label: 'vCenter' }, { key: 'cluster', label: 'Cluster' }, { key: 'power', label: 'Bật / tắt' }],
    rows: c.items.map(v => ({ vm: v.vm, ip: v.ip || '', folder: v.folderPath || '', vcenter: v.vcenterKey || '', cluster: v.cluster || '', power: v.powerOn ? 'Bật' : 'Tắt' })),
    notes: [['Tên VM hoặc IP', osState.covQ], ['vCenter', cf.vcenter.join(', ')], ['Cluster', cf.cluster.join(', ')], ['Nguồn VM', { on: 'Đang bật', off: 'Đang tắt' }[cf.power]], ['Thư mục', cf.folder],
      c.itemsTotal > c.items.length && ['Giới hạn', `Chỉ gồm ${fmtInt(c.items.length)} / ${fmtInt(c.itemsTotal)} VM.`]] });
}

/* Verdict "Gán owner cho N hệ thống": the list narrows to systems without owner, then the first one's short form opens. */
async function osAskOwner() {
  const list = osSorted().filter(s => !s.ownerEmail), first = list[0];
  if (!first || !osCan()) return;
  try { osOwnerForm(await api.owners.getSystem(first.id), { chain: true, pos: 1, total: list.length }); } catch (err) { uiFail('Chưa mở được hệ thống', err, osAskOwner); }
}

/* Only the people: the one thing missing. In a queue the next system replaces this one; the last save keeps its undo on the toast,
   earlier ones keep theirs inside the dialog (a toast behind a modal cannot be clicked).
   after = what to redraw once saved / undone when the form is opened from another page (Tra IP). */
function osOwnerForm(s, opts = {}) {
  const { chain, pos = 1, total = 1, done, focus = '[data-os-edit]' } = opts;
  const after = async () => { osState.facets = null; osState.at = 0; await (opts.after || osAfter)(); };
  const inp = (id, label, val, extra) => `<label class="field"><span>${label}</span><input id="${id}" value="${esc(val ?? '')}" ${extra}></label>`;
  const email = 'type="email" maxlength="255" autocomplete="off"';
  uiPanelDialog(`${s.ownerEmail ? 'Sửa' : 'Gán'} owner: ${esc(s.code)}${total > 1 ? ` (${pos}/${total})` : ''}`, `
    ${done ? `<p class="insight-box" role="status">Đã lưu owner của ${esc(done.name)}. <button class="link-btn" type="button" id="osoUndo">Hoàn tác</button></p>` : ''}
    <p><b>${esc(s.name)}</b><span class="muted-sub">Áp dụng cho cả ${fmtInt(s.vmCount || 0)} VM của hệ thống. Owner và phó owner xem được hệ thống này ở cổng Owner.</span></p>
    <div class="form-grid-aligned dc-form">
      ${inp('osoOwner', 'Owner (email)', s.ownerEmail, `${email} required placeholder="team.lead@congty.vn"`)}
      ${inp('osoOwnerName', 'Tên owner', s.ownerName, 'maxlength="128"')}
      ${inp('osoDeputy', 'Phó owner (email)', s.deputyEmail, email)}
      ${inp('osoDeputyName', 'Tên phó owner', s.deputyName, 'maxlength="128"')}
    </div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>${chain && pos > 1 ? 'Dừng' : 'Huỷ'}</button>
   <button class="btn btn-primary btn-sm" type="button" id="osoSave">Lưu owner</button>`);
  $('#osoOwner').focus();
  const save = async () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    const g = (id) => $(id).value.trim();
    const all = { ownerEmail: g('#osoOwner'), ownerName: g('#osoOwnerName'), deputyEmail: g('#osoDeputy'), deputyName: g('#osoDeputyName') };
    const body = Object.fromEntries(Object.entries(all).filter(([k, v]) => v !== (s[k] ?? '')));      // only what was changed: an edit made elsewhere meanwhile stays
    if (!Object.keys(body).length) { uiSetStatus($('#spDialogMsg'), 'Chưa đổi thông tin nào.', 'error'); return; }
    const before = Object.fromEntries(Object.keys(body).map(k => [k, s[k] ?? '']));
    const undo = async () => { await api.owners.updateSystem(s.id, { body: before }); await after(); };
    $('#osoSave').disabled = true;
    try {
      await api.owners.updateSystem(s.id, { body });
      await after();
      const next = chain && pos < total && osSorted().find(x => !x.ownerEmail && x.id !== s.id);
      if (next) { osOwnerForm(await api.owners.getSystem(next.id), { chain, pos: pos + 1, total, done: { name: s.name, undo } }); return; }
      $('#spDialog').onclose = null; $('#spDialog').close();
      uiToast(`Đã lưu owner của ${s.name}.`, { undo });
      uiReturnFocus(focus);
    } catch (err) { if (!uiFieldError($('#spDialogBody'), err)) uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#osoSave').disabled = false; }
  };
  $('#osoSave').onclick = save;
  $('#spDialogBody').onkeydown = (e) => { if (e.key === 'Enter' && !e.isComposing && e.target.matches('input')) { e.preventDefault(); save(); } };
  const u = $('#osoUndo');
  if (u) $('#spDialog').onclose = () => { $('#spDialog').onclose = null; uiToast(`Đã lưu owner của ${done.name}.`, { undo: done.undo }); };      // "Dừng": the undo moves to the toast
  if (u) u.onclick = async () => {
    u.disabled = true;
    try { await done.undo(); $('#spDialog').onclose = null; u.parentElement.textContent = `Đã hoàn tác owner của ${done.name}.`; } catch (err) { u.disabled = false; uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
}

function osSystemsHtml(list) {
  const f = osState.f, fc = osState.facets;
  const rows = list.map((s, n) => `<li class="hm-row" role="option" id="os-${n}" data-os-key="${esc(s.id)}" aria-selected="false">
      <span class="hm-t">${esc(s.name)}</span><span class="hm-r"><b>${fmtInt(s.vmCount)} VM</b></span>
      <span class="hm-m">${esc([s.code, s.department, s.criticalityLabel].filter(Boolean).join(' · '))}<span class="muted-sub">${s.ownerEmail ? esc(s.ownerName || s.ownerEmail) : uiTag('Chưa có owner')}</span></span></li>`).join('');
  const more = [f.owner, f.department, f.criticality, f.env].filter(Boolean).length;
  const bar = `${uiListBar({ qAttr: 'id="osQ"', q: f.q, placeholder: 'Mã, tên, dự án…', extra:
    `<details class="ui-listbar-more"${more || osState.more ? ' open' : ''}><summary>Lọc thêm${more ? ` (${more})` : ''}</summary><div class="ui-listbar-more-body">
     <label class="field"><span>Owner</span><input type="search" id="osOwner" placeholder="Email hoặc tên" value="${esc(f.owner)}"></label>
     ${uiSelectField('osDept', 'Phòng ban', uiOption('', 'Mọi phòng ban', f.department) + fc.departments.map(d => uiOption(d, d, f.department)).join(''))}
     ${uiSelectField('osCrit', 'Mức quan trọng', uiOption('', 'Mọi mức', f.criticality) + fc.criticality.map(c => uiOption(c.value, c.label, f.criticality)).join(''))}
     ${uiSelectField('osEnv', 'Môi trường', uiOption('', 'Mọi môi trường', f.env) + fc.envs.map(e => uiOption(e.value, e.label, f.env)).join(''))}</div></details>` })}
    ${uiFilterLine([osState.noOwner && 'chỉ hệ thống chưa có owner', f.q && `“${f.q}”`, f.owner && `owner “${f.owner}”`, f.department, f.criticality && `mức ${f.criticality}`, f.env && `môi trường ${f.env}`], 'data-os-nofilter')}`;
  const filtered = osState.noOwner || Object.values(f).some(Boolean);
  return uiListPage({ title: `Hệ thống & Owner${uiInfo('Owner là Team Lead đại diện nhóm dự án / phòng ban (email Entra). Mỗi VM thuộc tối đa một hệ thống; gán tay luôn thắng gán tự động. Mức quan trọng 1 = quan trọng nhất.', 'Hệ thống & Owner')}`,
    actions: osActions(list.length), bar,
    split: `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Hệ thống"><div class="hm-list">
      ${rows ? `<ul class="hm-rows no-lv" id="osList" role="listbox" tabindex="0" aria-label="Hệ thống">${rows}</ul>`
        : filtered ? uiEmpty('Không có hệ thống khớp bộ lọc.', '<button class="btn btn-secondary btn-sm" type="button" data-os-nofilter>Xoá lọc</button>')
          : uiEmpty(osCan() ? 'Chưa có hệ thống — bấm “Thêm hệ thống” hoặc “Nhập Excel”.' : 'Chưa có hệ thống.')}
      <p class="hm-hint"><span>${fmtInt(list.length)} hệ thống${list.length >= 500 ? ' (hiện 500 dòng đầu — lọc để thu hẹp)' : ''}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
      <div class="hm-detail" id="osDetail" aria-live="polite">${uiEmpty(rows ? 'Chọn một hệ thống ở danh sách bên trái.' : 'Không có hệ thống để hiển thị.')}</div></section>` });
}

/* The suggestion says how many VMs its button takes (all listed VMs with the same one), with a way to take this VM only. */
function osHintHtml(v, items) {
  const s = v.suggest, n = items.filter(x => x.suggest?.systemId === s.systemId).length;
  return `<span class="muted-sub os-hint">Gợi ý: ${esc(s.code)} ${esc(s.name)} (${osEvidence(s)})</span><span class="os-hint-acts">
    <button class="link-btn" type="button" data-os-hint="${esc(s.systemId)}">${n > 1 ? `Gán ${fmtInt(n)} VM cùng gợi ý` : 'Gán theo gợi ý'}</button>${n > 1
    ? `<button class="link-btn" type="button" data-os-hint="${esc(s.systemId)}" data-os-one="${esc(v.ciId)}">Chỉ VM này</button>` : ''}</span>`;
}

function osUnownedHtml() {
  const c = osState.cov, can = osCan(), cf = osState.cf, fc = c.facets || { vcenters: [], clusters: [] };
  const allShown = can && c.items.length > 0 && c.items.every(v => osState.sel.has(v.ciId));
  const items = applySort(c.items, 'osUnowned', (v, k) => ({ vm: v.vm.toLowerCase(), ip: v.ip || '', vcenter: v.vcenterKey || '', cluster: v.cluster || '', power: v.powerOn ? 1 : 0 })[k]);
  const rows = items.map(v => `<tr>${can ? `<td class="dc-pick"><input type="checkbox" data-os-sel="${esc(v.ciId)}"${osState.sel.has(v.ciId) ? ' checked' : ''} aria-label="Chọn ${esc(v.vm)}"></td>` : ''}
      <td class="os-vm">${uiEntityLink('vm', v.vm, v.vcenterKey, false)}${v.folderPath ? `<span class="muted-sub">${esc(v.folderPath)}</span>` : ''}${can && v.suggest ? osHintHtml(v, c.items) : ''}</td><td class="mono" data-label="IP">${esc(v.ip || '—')}</td><td data-label="vCenter">${esc(v.vcenterKey || '—')}</td><td data-label="Cluster">${esc(v.cluster || '—')}</td>
      <td data-label="Bật / tắt">${uiPower(v.powerOn)}</td></tr>`).join('');
  const more = cf.vcenter.length + cf.cluster.length + [cf.power, cf.folder].filter(Boolean).length;
  const filters = `${uiListBar({ qAttr: 'id="osCovQ" title="Nhiều tên / IP cách nhau dấu phẩy; * thay cho đoạn bất kỳ"', q: osState.covQ, placeholder: 'Tên VM hoặc IP: a, b hoặc x*', extra:
    `<details class="ui-listbar-more"${more || osState.covMore || osState.msOpen ? ' open' : ''}><summary>Lọc thêm${more ? ` (${more})` : ''}</summary><div class="ui-listbar-more-body">
        ${uiMultiSelect('osCovVc', 'vCenter', fc.vcenters.map(x => ({ value: x.value, label: x.value || '—', count: x.count })), cf.vcenter, osState.msOpen === 'osCovVc')}
        ${uiMultiSelect('osCovCl', 'Cluster', fc.clusters.map(x => ({ value: x.value, label: x.value || '(không cluster)', count: x.count })), cf.cluster, osState.msOpen === 'osCovCl')}
        ${uiSelectField('osCovPower', 'Bật / tắt', `${uiOption('', 'Bật và tắt', cf.power)}${uiOption('on', 'Đang bật', cf.power)}${uiOption('off', 'Đang tắt', cf.power)}`)}
        <label class="field"><span>Thư mục</span><input type="search" id="osCovFolder" placeholder="Chứa…" value="${esc(cf.folder)}"></label>
      </div></details>
      ${uiXlsxButton('data-os-xlsx="unowned"', c.items.length)}
      ${can && c.itemsTotal ? `<button class="btn btn-ghost btn-sm" type="button" data-os-sel-all>Chọn cả ${fmtInt(c.itemsTotal)} VM khớp lọc</button>` : ''}` })}
      ${uiFilterLine([osState.covQ && `“${osState.covQ}”`, cf.vcenter.length && `vCenter ${cf.vcenter.join(', ')}`, cf.cluster.length && `cluster ${cf.cluster.join(', ')}`,
        cf.power && (cf.power === 'on' ? 'đang bật' : 'đang tắt'), cf.folder && `thư mục “${cf.folder}”`], 'data-os-cov-reset')}
      ${can && c.items.length ? `<label class="infra-check sel-all-ph"><input type="checkbox" data-os-selph${allShown ? ' checked' : ''}> Chọn mọi VM đang hiện</label>` : ''}`;
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">VM chưa thuộc hệ thống (${fmtInt(c.itemsTotal)})${uiInfo('VM đang có trong sổ CI nhưng chưa gán hệ thống. Đánh dấu ô đầu dòng (hoặc ô tiêu đề để chọn mọi VM đang hiện) rồi gán một lần; cũng gán được trên thẻ VM hoặc bằng file Excel (sheet VM). Độ phủ owner tính trên VM đang hoạt động của sổ CI.', 'VM chưa thuộc hệ thống')}</div></div></div>
      ${filters}
      ${can ? '<div class="dc-bulk bulk-bar" id="osBulk" role="status"></div>' : ''}
      <div class="table-scroll" role="region" tabindex="0" aria-label="VM chưa có owner"><table class="data-table infra-table table-stack os-unowned" id="osUnowned"${can ? ' data-fold="3"' : ' data-fold="2"'}>
        <caption class="sr-only">VM chưa thuộc hệ thống</caption>
        <thead><tr>${can ? `<th class="dc-pick"><input type="checkbox" id="osSelShown"${allShown ? ' checked' : ''} aria-label="Chọn mọi VM đang hiện"></th>` : ''}<th data-key="vm">VM · thư mục</th><th data-key="ip">IP</th><th data-key="vcenter">vCenter</th><th data-key="cluster">Cluster</th><th data-key="power">Bật / tắt</th></tr></thead>
        <tbody>${rows || uiNoMatchRow(can ? 6 : 5, osCovFiltered() ? c.total - c.owned : 0, 'data-os-cov-reset', 'VM', 'Mọi VM đã thuộc một hệ thống.')}</tbody></table></div>
      ${c.itemsTotal > c.items.length ? `<p class="muted-sub">Hiện ${fmtInt(c.items.length)} / ${fmtInt(c.itemsTotal)} VM. Lọc để thu hẹp hoặc “Chọn cả ${fmtInt(c.itemsTotal)} VM khớp lọc”.</p>` : ''}</section>`;
}

function osBulkBar() {
  const bar = $('#osBulk');
  if (!bar) return;
  const n = osState.sel.size;
  const out = osState.hidden.filter(x => osState.sel.has(x)).length;
  bar.innerHTML = n ? `<span><b>${fmtInt(n)}</b> VM đã chọn${out ? `, ${fmtInt(out)} đang ẩn do bộ lọc` : ''}</span>
      ${out ? '<button class="btn btn-ghost btn-sm" type="button" data-os-drop-hidden>Bỏ chọn VM đang ẩn</button>' : ''}
      <button class="btn btn-primary btn-sm" type="button" data-os-bulk>Gán vào hệ thống</button>
      <button class="btn btn-ghost btn-sm" type="button" data-os-clear>Bỏ chọn</button>`
    : '';
  bar.hidden = !n;
  bar.classList.toggle('active', n > 0);
}

/* Pick a system and assign the VMs (shared with the VM card). A VM already assigned by hand elsewhere: asks before moving. */
async function osAssignDialog(ciIds, label, onDone, opts = {}) {
  let systems;
  try { systems = (await api.owners.listSystems({ query: { limit: 500 } })).items.filter(x => x.id !== opts.exclude); }
  catch (err) { opts.onClose?.(); uiFail('Chưa mở được hộp gán hệ thống', err, () => osAssignDialog(ciIds, label, onDone, opts)); return; }
  if (!systems.length) { uiAlert(opts.exclude ? 'Chưa có hệ thống khác để chuyển VM sang — tạo hệ thống mới trước.' : 'Chưa có hệ thống nào — tạo hệ thống trước (Tài sản & Tuân thủ → Hệ thống & Owner).'); return; }
  const names = opts.names || [], rest = ciIds.length - Math.min(names.length, 10);
  uiPanelDialog(`Gán hệ thống — ${esc(label)}`, `
    ${names.length ? `<p class="muted-sub">${names.slice(0, 10).map(esc).join(', ')}${rest > 0 && names.length <= 10 ? ` và ${fmtInt(rest)} VM khác` : ''}</p>` : ''}
    ${names.length > 10 ? `<details class="os-names"><summary>Xem ${fmtInt(names.length - 10)} VM còn lại</summary><p class="muted-sub">${names.slice(10).map(esc).join(', ')}</p></details>` : ''}
    ${opts.current ? `<p>Hiện tại: <b>${esc(opts.current)}</b></p>` : ''}
    <div class="form-grid-aligned dc-form">
      <label class="field sp-span2"><span>${opts.current ? 'Hệ thống mới' : 'Hệ thống'}</span><select id="osaSys" required><option value="">Chọn hệ thống</option>${systems.map(s => `<option value="${esc(s.id)}">${esc(`${s.code} — ${s.name}${s.ownerEmail ? ` (${s.ownerEmail})` : ''}`)}</option>`).join('')}</select></label>
    </div>
    ${opts.current ? '' : `<label class="infra-check"><input type="checkbox" id="osaMove"${opts.move ? ' checked' : ''}> Chuyển sang hệ thống này nếu VM đã thuộc hệ thống khác</label>`}`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="osaSave">Gán</button>`);
  if (opts.preselect) $('#osaSys').value = opts.preselect;
  if (opts.onClose) $('#spDialog').addEventListener('close', opts.onClose, { once: true });
  $('#osaSave').onclick = async () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    $('#osaSave').disabled = true;
    const sel = $('#osaSys').cloneNode(true); sel.value = $('#osaSys').value;      // the dialog is gone when the toast is written
    try {
      const target = sel.value, r = await api.owners.addMembers(target, { body: { ciIds, move: !!opts.current || $('#osaMove').checked } });
      $('#spDialog').close();
      osState.at = 0;                             // the page's lists are stale (also when assigned from the VM card)
      if (onDone) await onDone();
      // Undo only where one call restores the old state: every VM was new, or all came from the one system they are moved back to.
      const back = r.added === ciIds.length ? () => api.owners.removeMembers(target, { body: { ciIds } })
        : opts.undoTo && r.moved === ciIds.length ? () => api.owners.addMembers(opts.undoTo, { body: { ciIds, move: true } }) : null;
      uiToast(`Đã gán ${label} vào ${uiSelectText(sel)}: ${fmtInt(r.added)} mới${r.moved ? `, chuyển ${fmtInt(r.moved)}` : ''}${r.unchanged ? `, ${fmtInt(r.unchanged)} đã ở đó` : ''}.${back ? '' : ' Không hoàn tác được, muốn đổi thì gán lại.'}`,
        { undo: back && (async () => { await back(); osState.at = 0; if (onDone) await onDone(); }) });
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#osaSave').disabled = false; }
  };
}

/* Add / edit / clone a system. Three groups: the system, operations (owner + backup: receive reviews and alerts),
   support (project team called in when needed — contact only, no Owner-portal access). Clone = a new system prefilled
   with the metadata of `s` (name "… (bản sao)", no VM). */
function osForm(s, opts = {}) {
  const clone = !!opts.clone;
  const v = s ? { ...s, ...(clone ? { name: uiCloneName(s.name, 255) } : {}) } : { criticality: 3, env: 'prod' }, fc = osState.facets;
  const editing = s && !clone;
  const inp = (id, label, val, extra = '', cls = '') => `<label class="field${cls ? ' ' + cls : ''}"><span>${esc(label)}</span><input id="${id}" value="${esc(val ?? '')}" ${extra}></label>`;
  const email = 'type="email" maxlength="255" autocomplete="off"';
  uiPanelDialog(editing ? `Sửa hệ thống — ${esc(s.code)}` : clone ? `Nhân bản từ ${esc(s.code)}` : 'Thêm hệ thống', `
    ${clone ? `<p class="insight-box">Đã chép thông tin của <b>${esc(s.code)} — ${esc(s.name)}</b>. Sửa tên và các trường cần đổi rồi bấm Thêm — VM không được chép.</p>` : ''}
    <section class="os-form-group"><div class="sp-h">Thông tin hệ thống</div>
      <div class="form-grid-aligned dc-form">
        ${inp('osfName', 'Tên hệ thống', v.name, 'maxlength="255" required')}
        ${inp('osfProject', 'Dự án', v.project, 'maxlength="128" list="osProjects"')}
        ${inp('osfDept', 'Phòng ban', v.department, 'maxlength="128" list="osDepts"')}
        <label class="field"><span>Mức độ quan trọng</span><select id="osfCrit">${fc.criticality.map(c => uiOption(c.value, c.label, v.criticality)).join('')}</select></label>
        <label class="field"><span>Môi trường</span><select id="osfEnv">${fc.envs.map(e => uiOption(e.value, e.label, v.env)).join('')}</select></label>
        ${inp('osfCost', 'Trung tâm chi phí', v.costCenter, 'maxlength="64"')}
      </div></section>
    <section class="os-form-group"><div class="sp-h">Vận hành — Owner &amp; Backup</div>
      <p class="muted-sub">Đội vận hành: nhận email rà soát định kỳ, cảnh báo; dùng email đăng nhập Microsoft (UPN). Đổi owner được ghi nhật ký.</p>
      <div class="form-grid-aligned dc-form">
        ${inp('osfOwner', 'Owner (email)', v.ownerEmail, `${email} placeholder="team.lead@congty.vn"`)}
        ${inp('osfOwnerName', 'Tên owner', v.ownerName, 'maxlength="128"')}
        ${inp('osfManager', 'Quản lý trực tiếp (email)', v.managerEmail, email)}
        ${inp('osfDeputy', 'Backup (email)', v.deputyEmail, email)}
        ${inp('osfDeputyName', 'Tên backup', v.deputyName, 'maxlength="128"')}
      </div></section>
    <section class="os-form-group"><div class="sp-h">Hỗ trợ — đội dự án (Support)</div>
      <p class="muted-sub">Đội dự án được gọi khi vận hành cần hỗ trợ. Chỉ để liên hệ — không nhận email rà soát, không có quyền cổng Owner.</p>
      <div class="form-grid-aligned dc-form">
        ${inp('osfSupportEmails', 'Email support (tối đa 5)', (v.supportEmails || []).join(', '), 'maxlength="1300" autocomplete="off" placeholder="dev.a@congty.vn, dev.b@congty.vn"', 'sp-span2')}
        ${inp('osfSupportName', 'Nhóm / người support', v.supportName, 'maxlength="128"')}
        ${inp('osfSupportContact', 'Liên hệ support', v.supportContact, 'maxlength="255" placeholder="Điện thoại, kênh Teams, hàng đợi ticket"', 'sp-span2')}
      </div></section>
    <section class="os-form-group">
      <div class="form-grid-aligned dc-form"><label class="field sp-span2"><span>Ghi chú</span><input id="osfNote" maxlength="500" value="${esc(v.note || '')}"></label></div>
    </section>
    <datalist id="osProjects">${fc.projects.map(p => `<option value="${esc(p)}">`).join('')}</datalist>
    <datalist id="osDepts">${fc.departments.map(d => `<option value="${esc(d)}">`).join('')}</datalist>`,
  `${editing && osCan() ? '<button class="btn btn-ghost btn-sm btn-danger" type="button" id="osfDel">Xoá hệ thống</button>' : ''}
   <span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="osfSave">${editing ? 'Lưu' : 'Thêm'}</button>`);
  if (clone) uiSelectName($('#osfName'));
  $('#spDialogBody').onkeydown = (e) => {
    if (e.key === 'Enter' && !e.isComposing && e.target.matches('input') && $('#osfSave')) { e.preventDefault(); $('#osfSave').click(); }
  };
  $('#osfSave').onclick = async () => {
    if (!uiFormValid($('#spDialogBody'))) return;
    const g = (id) => $(id).value.trim();
    const body = { name: g('#osfName'), project: g('#osfProject'), department: g('#osfDept'), ownerEmail: g('#osfOwner'), ownerName: g('#osfOwnerName'),
      deputyEmail: g('#osfDeputy'), deputyName: g('#osfDeputyName'), managerEmail: g('#osfManager'),
      supportEmails: g('#osfSupportEmails'), supportName: g('#osfSupportName'), supportContact: g('#osfSupportContact'),
      criticality: Number(g('#osfCrit')), env: g('#osfEnv'), costCenter: g('#osfCost'), note: g('#osfNote') };
    $('#osfSave').disabled = true;
    try {
      // The values before the save: saving them again is the undo (only when the owner or backup changed).
      const before = editing && Object.fromEntries(Object.keys(body).map(k => [k, k === 'supportEmails' ? (s.supportEmails || []).join(', ') : s[k] ?? '']));
      const moved = before && ['ownerEmail', 'deputyEmail'].some(k => before[k].toLowerCase() !== body[k].toLowerCase());
      const saved = await (editing ? api.owners.updateSystem(s.id, { body }) : api.owners.createSystem({ body }));
      $('#spDialog').close();
      if (!editing) osState.key = String(saved.id);        // a new / cloned system becomes the open one
      osState.facets = null; await osAfter();
      uiToast(`Đã lưu hệ thống ${body.name}.`,
        { undo: moved && (async () => { await api.owners.updateSystem(s.id, { body: before }); osState.facets = null; await osAfter(); }) });
      uiReturnFocus(editing ? '[data-os-edit]' : clone ? '[data-os-clone-sys]' : '[data-os-add]');
    } catch (err) { if (!uiFieldError($('#spDialogBody'), err)) uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#osfSave').disabled = false; }
  };
  const del = $('#osfDel');
  if (del) del.onclick = () => osDelete(s);
}

/* Reload the list after a change; the open system's pane is read again (its cached copy is dropped). */
async function osAfter(how = 'keep') {
  const body = $('[data-os-body]');
  if (body) body.dataset.osFor = '';
  osState.rep = null;      // DR / showback blocks of the pane: members changed
  await osLoad();
  osRender(how);
}

/* Delete a system: only when it has no VM. With VMs → explain and open the system, where they can be moved or unassigned. */
async function osDelete(s) {
  if (s.vmCount) {
    if (await uiConfirm(`${s.code} — ${s.name} còn ${fmtInt(s.vmCount)} VM. Chỉ xoá được hệ thống không còn VM: chuyển VM sang hệ thống khác hoặc bỏ gán hết trước. Mở hệ thống để xử lý VM?`, { okLabel: 'Mở hệ thống', danger: false })) {
      if ($('#spDialog').open) $('#spDialog').close();
      osOpen(String(s.id), true);
    }
    return;
  }
  if (!await uiConfirm(`Xoá hệ thống ${s.code} — ${s.name}? Thao tác được ghi nhật ký, mã ${s.code} không dùng lại.`, { danger: true, okLabel: 'Xoá' })) return;
  try {
    await api.owners.deleteSystem(s.id);
    if ($('#spDialog').open) $('#spDialog').close();
    if (osState.key === String(s.id)) { osState.key = ''; osState.cur = null; if (!uiSheetMode()) uiSetHashParams({ id: '' }); }      // a phone sheet closes in osRender (keep → history.back)
    osState.facets = null; await osAfter('pick');
    uiToast(`Đã xoá hệ thống ${s.code} — ${s.name}.`);
  } catch (err) { await osLoad(); osRender(); uiFail(`Chưa xoá được hệ thống ${s.code}`, err, () => osDelete(s)); }
}

/* Hồ sơ hệ thống (owners/profile.py): one call — status per module on its VMs and what they run on, placement, incidents. */
function osProfileParts(p, linkTo = {}) {      // linkTo: {kind: name → link}; the owner portal has no such pages
  const c = p.counts;
  const facets = p.facets.length ? `<ul class="home-list">${p.facets.map(f => `<li class="home-item"><div class="home-item-main">
      <p class="home-item-title">${uiLevelPill(f.level)} ${esc(f.label)} <span class="muted-sub">${esc(fmtInt(f.count))} mục · ${esc(fmtInt(f.objects))} đối tượng</span></p>
      ${f.top.length ? `<p class="home-item-detail">${f.top.map(t => esc(t)).join(' — ')}</p>` : ''}</div></li>`).join('')}</ul>`
    : uiEmpty('Không có vấn đề đang mở trên VM và hạ tầng của hệ thống.');
  const place = (kind, label, rows = p.placement[kind], a = linkTo[kind] || esc) => rows.length ? `<div class="sp-dl-item"><dt>${esc(label)}</dt><dd>${rows.slice(0, 6).map(r => `<span class="nowrap">${a(r.name)} <span class="muted-sub">${esc(fmtInt(r.vms))} VM</span></span>`).join(', ')}${rows.length > 6 ? ` <span class="muted-sub">và ${fmtInt(rows.length - 6)} nơi khác</span>` : ''}</dd></div>` : '';
  const sla = p.sla ? `<p class="muted-sub">SLA tháng này: <b>${esc(uiNumber(p.sla.availability, 3))} %</b> (mục tiêu ${esc(uiNumber(p.sla.target, 2))} %,
      ${esc(uiNumber(p.sla.downtimeMinutes))} phút gián đoạn) ${uiLevelPill(p.sla.level)}</p>` : '';
  // null = the role may not see that part: left out, never shown as 0
  const counts = `<p class="muted-sub os-counts">${[`${fmtInt(c.vms)} VM (${fmtInt(c.on)} đang bật)`, ...[[c.noBackup, 'VM bật chưa có backup'], [c.sophos, 'VM có agent Sophos'],
    [c.incidents, 'sự cố mở'], [c.findings, 'phát hiện đối soát']].filter(([n]) => n !== null).map(([n, t]) => `${fmtInt(n || 0)} ${t}`)].map(x => `<span class="nowrap">${x}</span>`).join(' ')}</p>`;
  return { sla, counts, facets, place: `<dl class="sp-dl">${place('server', 'Máy chủ vật lý')}${place('host', 'Host')}${place('datastore', 'Datastore')}</dl>` };
}
/* Single points of failure (owners/spof.py): what other checks found, each with a link to the check. No level pill: this list raises no alert of its own. */
function osSpofHtml(p, links) {
  const s = p.spof;
  if (!s) return p.counts.on ? '' : '<p class="muted-sub">Không có VM đang bật nên chưa xét điểm hỏng đơn.</p>';
  const source = (x) => !links ? '' : x.datastore ? ` ${uiDsLink(x.datastore)}` : x.check === 'ha' ? ` <a class="inline-link mono" href="#/security?rule=&lv=&q=${encodeURIComponent(x.code)}">${esc(x.code)}</a>`
    : ` <a class="inline-link mono" href="${esc(xcHref({ code: x.code, state: x.accepted ? 'ignored' : 'open' }))}">${esc(x.code)}</a>`;
  const vm = (v) => `${esc(v.name)} ${uiVmIp(v.ip)}`, day = (iso) => esc(iso.length > 10 ? uiDateTime(iso) : uiDate(iso));
  const item = (x) => `<li class="home-item"><div class="home-item-main"><p class="home-item-title">${uiTag(x.label)}${source(x)}</p>
      <p class="home-item-detail">${esc(x.title)}${x.accepted ? `. Đã chấp nhận${x.accepted.until ? ` tới ${day(x.accepted.until)}` : ''}${x.accepted.reason ? `: ${esc(x.accepted.reason)}` : ''}` : ''}${x.seenAt ? `. Kết quả cũ, thấy lần cuối ${day(x.seenAt)}` : ''}</p>
      ${x.vms.length ? `<p class="home-item-detail">${x.vms.slice(0, 5).map(vm).join(', ')}${x.vms.length > 5 ? ` và ${fmtInt(x.vms.length - 5)} VM khác` : ''}</p>` : ''}</div></li>`;
  const group = (title, rows) => rows.length ? `<p class="muted-sub">${title} (${fmtInt(rows.length)})</p><ul class="home-list">${rows.map(item).join('')}</ul>` : '';
  return `${group('Hỏng là dừng cả hệ thống', s.items.filter(x => x.stop))}${group('Hỏng là dừng một phần, hoặc không tự phục hồi', s.items.filter(x => !x.stop))}${group('Đã chấp nhận', s.accepted)}
    ${s.items.length || s.accepted.length ? '' : `<p>${!s.clear.length ? 'Chưa kiểm được mục nào.' : s.unchecked.length ? 'Chưa thấy điểm hỏng đơn ở các mục đã kiểm.' : 'Không thấy điểm hỏng đơn.'}</p>`}
    ${s.clear.length ? `<p class="muted-sub">Đã kiểm, không có: ${esc(s.clear.join(', '))}.</p>` : ''}
    ${s.unchecked.length ? `<p class="muted-sub">Chưa kiểm được:</p><ul class="muted-sub">${s.unchecked.map(x => `<li>${esc(x.label)}: ${esc(x.why)}</li>`).join('')}</ul>` : ''}
    ${s.skipped.length ? `<p class="muted-sub">Không áp dụng, chỉ xét hệ thống mức 1–2: ${esc(s.skipped.join(', '))}.</p>` : ''}`;
}
const osSpofTitle = (p) => {
  const s = p.spof, stop = s ? s.items.filter(x => x.stop).length : 0;
  return `Điểm hỏng đơn${s ? ` (${[fmtInt(s.items.length), stop && `${fmtInt(stop)} dừng cả hệ thống`, s.unchecked.length && `${fmtInt(s.unchecked.length)} mục chưa kiểm`].filter(Boolean).join(', ')})` : ''}`;
};
function osProfileHtml(p, linkTo) {
  const x = osProfileParts(p, linkTo), spof = osSpofHtml(p);
  return `<div class="sp-h">Tình trạng hệ thống ${uiLevelPill(p.level)}</div>${x.sla}${x.counts}${x.facets}${x.place}${spof ? osMore(osSpofTitle(p), spof) : ''}`;
}
/* The pane: the status in one sentence on top, the detail folded under the VM list. */
function osStatusHtml(p) {
  const top = p.facets[0], n = p.counts.incidents || 0;
  return `<p class="os-status">${uiLevelPill(p.level)} ${[top ? `${fmtInt(p.facets.length)} mảng có vấn đề, nặng nhất: ${esc(top.label)} (${fmtInt(top.count)} mục)` : 'Không có vấn đề đang mở', n && `${fmtInt(n)} sự cố mở`].filter(Boolean).join('; ')}.${uiPartialRole() ? ' <span class="muted-sub">Chỉ tính các phần bạn được xem.</span>' : ''}</p>`;
}
const osMore = (title, body) => `<details class="os-more"><summary>${title}</summary>${body}</details>`;
/* A block that brings its own heading ('.sp-h') becomes a folded section headed by it. */
function osFold(html, title) {
  const t = document.createElement('template');
  t.innerHTML = html;
  const head = t.content.querySelector('.sp-h');
  if (head) head.remove();
  return osMore(head ? head.innerHTML : title, t.innerHTML);
}

/* DR and showback reports are read once per minute for every system the pane shows (J / K do not call them again). */
function osReport(kind) {
  const key = JSON.stringify(ownerScope.value);
  if (!osState.rep || osState.rep.key !== key || Date.now() - osState.rep.at > 60000) osState.rep = { key, at: Date.now() };
  const c = osState.rep;
  if (!c[kind]) c[kind] = (kind === 'dr' ? api.dr.report() : api.showback.report()).catch((err) => { delete c[kind]; throw err; });
  return c[kind];
}

const osFrame = (inner) => `${uiSheetBar('data-os-back')}<div data-os-out></div>${inner}`;
/* D7: the pane shows a system that is not a row of the (filtered) list. */
function osOutNote(box) {
  const out = box.querySelector('[data-os-out]');
  if (out) out.innerHTML = box.closest('.hm-split').querySelector('.hm-row[aria-selected="true"]') ? '' : uiOutOfList(osFilterOut() ? 'data-os-nofilter' : '');
}
/* Does this page's own filter exclude the open system? (else the shared scope filter does: no "Xoá lọc" button) */
function osFilterOut() {
  const f = osState.f, s = osState.cur && String(osState.cur.s.id) === osState.key ? osState.cur.s : null;
  if (!s) return osState.noOwner || Object.values(f).some(Boolean);
  const has = (vals, q) => !q.trim() || vals.some(v => String(v || '').toLowerCase().includes(q.trim().toLowerCase()));
  return (osState.noOwner && !!s.ownerEmail) || !has([s.code, s.name, s.project], f.q) || !has([s.ownerEmail, s.ownerName], f.owner) || (!!f.department && s.department !== f.department)
    || (f.criticality !== '' && String(s.criticality) !== String(f.criticality)) || (!!f.env && s.env !== f.env);
}

/* A redraw of the list keeps the pane that is already filled (no reload, no new report calls). */
function osRestore(key, html) {
  const box = $('#osDetail');
  if (!box) return;
  box.innerHTML = osFrame(`<div data-os-body data-os-for="${esc(key)}">${html}</div>`);
  osOutNote(box);
  refreshIcons();
}

const OS_SRC = { manual: 'Gán tay', attribute: 'Thuộc tính vCenter', tag: 'vSphere tag', rule: 'Quy tắc', itsm: 'ServiceDesk' };

function osDetailHtml(s, vms) {
  const can = !!s.canManage && s.status !== 'retired', noOwner = !s.ownerEmail;
  const acts = can ? `${noOwner ? '<button class="btn btn-primary btn-sm" type="button" data-os-owner><i data-lucide="user-plus"></i>Gán owner</button>' : ''}
    <button class="btn btn-${noOwner ? 'secondary' : 'primary'} btn-sm" type="button" data-os-edit><i data-lucide="pencil"></i>Sửa</button>
    <button class="btn btn-secondary btn-sm" type="button" data-os-clone-sys><i data-lucide="copy"></i>Nhân bản</button>
    ${uiMoreMenu([vms.length && { attr: 'data-os-move', label: 'Chuyển hết VM…' }, vms.length && { attr: 'data-os-unall', label: 'Bỏ gán hết VM', danger: true },
      { attr: 'data-os-del', label: 'Xoá hệ thống', danger: true, title: vms.length ? `Còn ${vms.length} VM — chuyển hoặc bỏ gán hết trước` : '' }], 'Thao tác khác với hệ thống')}` : '';
  const sup = (s.supportEmails || []).length || s.supportName ? `${esc(s.supportName || '')}${(s.supportEmails || []).map(e => ` <span class="mono">${esc(e)}</span>`).join(',')}` : '';
  const person = (name, mail) => (mail ? `${esc(name || '')} <span class="mono">${esc(mail)}</span>` : '');
  // Ownership first (the page's purpose), then the VMs; status detail and facts are folded.
  return `${uiDetailHead(esc(s.name), `${esc([s.code, s.department].filter(Boolean).join(' · '))} ${uiTag(s.criticalityLabel)}${s.status === 'retired' ? ` ${uiTag('Đã ngừng sử dụng')}` : ''}`)}
    <div data-os-blk="status">${uiLoading('Đang tải tình trạng hệ thống…')}</div>
    <dl class="os-who"><div><dt>Owner</dt><dd>${person(s.ownerName, s.ownerEmail) || uiTag('Chưa có owner')}</dd></div>
      <div><dt>Phó owner</dt><dd>${person(s.deputyName, s.deputyEmail) || '<span class="muted-sub">chưa khai</span>'}</dd></div></dl>
    ${uiDetailActions(acts)}<p class="src-result" role="status" data-os-msg></p>
    <div class="sp-h" role="heading" aria-level="4">VM của hệ thống (${fmtInt(vms.length)})</div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="VM của hệ thống"><table class="data-table table-stack" data-ui-sort data-fold="2">
      <thead><tr><th>VM</th><th>IP</th><th>Cluster</th><th>Nguồn gán</th>${can ? '<th data-nosort></th>' : ''}</tr></thead>
      <tbody>${vms.map(v => `<tr tabindex="-1" data-os-row="${esc(v.ciId)}"><td>${uiEntityLink('vm', v.vm, v.vcenterKey, false)}<span class="muted-sub">${esc(v.vcenterKey)}</span></td>
        <td class="mono" data-label="IP">${esc(v.ip || '—')}</td><td data-label="Cluster">${esc(v.cluster || '—')}</td><td data-label="Nguồn gán">${uiTag(OS_SRC[v.source] || v.source)}<span class="muted-sub">${esc(v.assignedBy || '')}</span></td>
        ${can ? `<td class="stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-os-unassign="${esc(v.ciId)}">Bỏ gán</button></td>` : ''}</tr>`).join('')
        || uiEmptyRow(can ? 5 : 4, 'Chưa có VM — gán ở tab “VM chưa có owner” hoặc trên thẻ VM.')}</tbody></table></div>
    ${vms.length ? `<div class="sp-pane-actions">${uiXlsxButton('data-os-xlsx="members" title="Tải danh sách VM của hệ thống"')}</div>` : ''}
    <div data-os-blk="profile"></div><div data-os-blk="hs"></div><div data-os-blk="dr"></div><div data-os-blk="sb"></div>
    ${osMore('Thông tin khác', uiDl([
      ['Quản lý trực tiếp', esc(s.managerEmail || '')], ['Support', sup], ['Liên hệ support', esc(s.supportContact || '')],
      ['Dự án', esc(s.project || '')], ['Môi trường', esc(s.envLabel || '')], ['Trung tâm chi phí', esc(s.costCenter || '')], ['Ghi chú', esc(s.note || '')],
      ['Cập nhật', esc(`${spTimeSafe(s.updatedAt)}${s.updatedBy ? ' · ' + s.updatedBy : ''}`)]]))}`;
}

/* The blocks fill in as their data arrives, only while this system is still the open one (seq). */
function osBlocks(id, seq) {
  const slot = (name) => seq === osState.dseq && document.querySelector(`#osDetail [data-os-blk="${name}"]`);
  const put = (name, html) => { const el = slot(name); if (el && html) el.innerHTML = html; };
  api.owners.getProfile(id).then(p => {
    put('status', osStatusHtml(p));
    const x = osProfileParts(p, { host: n => uiEntityLink('host', n, '', false), datastore: uiDsLink, server: enServerLink });
    const spof = osSpofHtml(p, true);
    put('profile', (spof ? osMore(osSpofTitle(p), spof) : '') + osMore(`Vấn đề đang mở (${fmtInt(p.facets.length)}) và SLA`, x.sla + x.counts + x.facets) + osMore('Máy chủ, host, datastore', x.place
      + (uiCan('capacity') ? `<p><a class="entity-link" href="#/health/path?system=${encodeURIComponent(id)}">Xem đường đi storage của các VM</a></p>` : '')));
  }).catch(() => put('status', uiNote('Chưa đọc được tình trạng hệ thống. Chọn lại hệ thống để thử.', 'warn')));
  const fill = (name, title, html) => html.then((h) => put(name, h && osFold(h, title))).catch(() => {});      // optional block
  if (featureOn('backup') && uiCan('backup')) fill('dr', 'Khôi phục & DR', osReport('dr').then(d => drSystemHtml(d, id)));
  fill('sb', 'Chi phí hạ tầng', osReport('sb').then(d => sbSystemHtml(d, id)));
  if (uiCan('capacity')) fill('hs', 'Điểm sức khoẻ', hsSystemHtml(id));
}

/* Show one system in the pane (phones: the sheet) from GET /systems/{id} — works without the list (deep link, retired, filtered out, beyond 500 rows).
   A late answer of an older pick is dropped (dseq). */
async function osOpen(key, open, focus) {
  key = String(key);
  const pane = uiPaneOpen({ detail: '#osDetail', list: '#osList', attr: 'osKey', key, params: { id: key }, open, focus, back: 'data-os-back' });
  if (!pane) return;
  const box = pane.box;
  osState.key = key;
  const seq = ++osState.dseq;
  box.innerHTML = osFrame(`<div data-os-body>${uiLoading()}</div>`);
  osOutNote(box);
  let s, vms;
  try { [s, vms] = await Promise.all([api.owners.getSystem(key), api.owners.getMembers(key).then(r => r.items)]); }
  catch (err) {
    if (seq !== osState.dseq) return;
    osState.key = ''; osState.cur = null;
    uiSetHashParams({ id: '' });
    box.querySelector('[data-os-out]').innerHTML = '';
    box.querySelector('[data-os-body]').innerHTML = uiNote(err.status === 404 ? `Không tìm thấy hệ thống #${key}.` : err.status === 403 ? `Bạn không có quyền xem hệ thống #${key}.` : err.message);
    return;
  }
  if (seq !== osState.dseq) return;
  osState.cur = { s, vms };
  const body = box.querySelector('[data-os-body]');
  body.dataset.osFor = key;
  body.innerHTML = osDetailHtml(s, vms);
  osOutNote(box);
  if (osState.focusRow) { body.querySelector(`[data-os-row="${CSS.escape(osState.focusRow)}"]`)?.focus(); osState.focusRow = ''; }
  refreshIcons();
  osBlocks(Number(key), seq);
}

/* Unassign VMs, then say which and offer to put them back (they come back as hand assignments). */
async function osUnassign(s, vms, what, fail) {
  const ciIds = vms.map(v => v.ciId);
  try { await api.owners.removeMembers(s.id, { body: { ciIds } }); await osAfter(); } catch (err) { fail(err); return; }
  // Undo assigns by hand, so it restores the old state only when every VM was assigned by hand.
  uiToast(`Đã bỏ gán ${what} khỏi ${s.code}.`, { undo: vms.every(v => v.source === 'manual') && (async () => {
    await api.owners.addMembers(s.id, { body: { ciIds } });
    osState.focusRow = String(ciIds[0]);
    await osAfter();
  }) });
}

/* Buttons of the open system's pane. */
async function osPaneClick(e) {
  const c = osState.cur;
  if (!c || String(c.s.id) !== osState.key) return false;
  const { s, vms } = c, msg = () => $('#osDetail [data-os-msg]'), ids = vms.map(v => v.ciId);
  const fail = (err) => uiSetStatus(msg(), err.message, 'error');
  if (e.target.closest('[data-os-owner]')) osOwnerForm(s);
  else if (e.target.closest('[data-os-edit]')) osForm(s);
  else if (e.target.closest('[data-os-clone-sys]')) osForm(s, { clone: true });
  else if (e.target.closest('[data-os-del]')) {
    if (vms.length) uiSetStatus(msg(), `Còn ${fmtInt(vms.length)} VM — dùng “Chuyển hết VM” hoặc “Bỏ gán hết VM” trước khi xoá.`, 'error');
    else osDelete({ ...s, vmCount: 0 });
  } else if (e.target.closest('[data-os-move]')) osAssignDialog(ids, `${fmtInt(ids.length)} VM của ${s.code}`, osAfter, { move: true, exclude: s.id,
    undoTo: vms.every(v => v.source === 'manual') ? s.id : null, names: vms.map(v => `${v.vm} (${v.ip || 'không có IP'})`) });
  else if (e.target.closest('[data-os-unall]')) {
    if (!await uiConfirm(`Bỏ gán ${fmtInt(ids.length)} VM khỏi ${s.code}? Các VM sẽ thành chưa có owner (tab “VM chưa có owner”).`, { danger: true, okLabel: 'Bỏ gán' })) return true;
    await osUnassign(s, vms, `${fmtInt(ids.length)} VM`, fail);
  } else {
    const b = e.target.closest('[data-os-unassign]');
    if (!b) return false;
    const i = ids.indexOf(Number(b.dataset.osUnassign));
    osState.focusRow = String(ids[i + 1] ?? ids[i - 1] ?? '');
    await osUnassign(s, [vms[i]], vms[i].vm, fail);
  }
  return true;
}

/* ---------------------------------------------------------------- Email rà soát định kỳ (ISO 27001)
   One template (subject + body with {fields}) → one draft per owner, downloaded as .eml (opens as a new message in
   Outlook) or all owners as .zip. Nothing is sent from ICO. Follows the owner filter of the page (apiRequest / uiDownload). */
const osMail = { tpl: null, list: null, owner: '', sel: new Set() };

// Codes of the ticked systems of one owner; '' when every system is ticked (= the old whole-owner draft).
function osMailSystems(email) {
  const o = osMail.list.owners.find(x => x.email === email);
  return o && osMail.sel.size && osMail.sel.size < o.systems.length ? [...osMail.sel].join(',') : '';
}

function osMailQuery() {
  const p = new URLSearchParams();
  const period = ($('#osmPeriod')?.value || '').trim(), due = $('#osmDue')?.value || '';
  if (period) p.set('period', period);
  if (due) p.set('due', due);
  return p;
}

async function osMailDialog() {
  try {
    [osMail.tpl, osMail.list] = await Promise.all([api.owners.mailTemplate(), api.owners.mailDraftList()]);
  } catch (err) { uiFail('Chưa mở được hộp email rà soát', err, osMailDialog); return; }
  const l = osMail.list, t = osMail.tpl;
  osMail.owner = l.owners[0]?.email || '';
  osMail.sel = new Set((l.owners[0]?.systems || []).map(x => x.code));
  uiPanelDialog('Email rà soát tài nguyên định kỳ', `
    <p class="muted-sub os-mail-intro">Bản nháp gửi từng owner theo quy trình ISO/IEC 27001 (A.5.9 kiểm kê tài sản, A.5.11 thu hồi, A.5.18 quyền truy cập,
      A.8.6 dung lượng). ICO không tự gửi: tải file .eml, mở bằng Outlook, xem lại rồi gửi. Backup của hệ thống được CC.</p>
    ${l.scope ? `<p class="insight-box">${esc(l.scope)}</p>` : ''}
    <div class="form-grid-aligned dc-form" data-nodirty>
      <label class="field"><span>Kỳ rà soát</span><input id="osmPeriod" value="${esc(l.period)}" maxlength="16"></label>
      <label class="field"><span>Hạn phản hồi</span><input id="osmDue" data-date value="${esc(l.due)}"></label>
    </div>
    <p class="muted-sub">Danh sách VM của owner nằm trong file Excel đính kèm, không đưa vào nội dung email.</p>
    <div class="sp-h">Owner nhận email (${fmtInt(l.owners.length)})</div>
    ${l.owners.length ? `<div class="table-wrap"><table class="data-table os-mail-table"><thead><tr><th>Owner</th><th>Hệ thống</th><th class="num">VM</th><th>CC (backup)</th><th></th></tr></thead><tbody>
      ${l.owners.map(o => `<tr data-osm-row="${esc(o.email)}"><td><b>${esc(o.name || o.email)}</b><br><span class="muted-sub">${esc(o.email)}</span></td>
        <td>${o.systems.map(x => `${esc(x.code)} — ${esc(x.name)}`).join('<br>')}</td><td class="num">${fmtInt(o.vmCount)}</td>
        <td>${o.cc.length ? o.cc.map(esc).join('<br>') : '—'}</td>
        <td class="os-row-actions"><button class="btn btn-ghost btn-sm" type="button" data-osm-preview="${esc(o.email)}" aria-label="Xem trước email gửi ${esc(o.email)}"><i data-lucide="eye"></i>Xem</button>
          <button class="btn btn-ghost btn-sm" type="button" data-osm-dl="${esc(o.email)}" aria-label="Tải bản nháp gửi ${esc(o.email)}"><i data-lucide="download"></i>.eml</button></td></tr>`).join('')}
      </tbody></table></div>` : uiEmpty('Chưa có hệ thống nào có owner trong phạm vi.')}
    <div id="osmSystems" data-nodirty></div>
    ${l.noOwner.length ? `<p class="muted-sub">${fmtInt(l.noOwner.length)} hệ thống chưa có owner nên không có email: ${l.noOwner.slice(0, 10).map(x => esc(x.code)).join(', ')}${l.noOwner.length > 10 ? '…' : ''}.</p>` : ''}
    <details class="os-mail-tpl"><summary>Mẫu email — ${t.custom ? `đã sửa${t.updatedBy ? ` bởi ${esc(t.updatedBy)}` : ''}` : 'mặc định'}</summary>
      <label class="field"><span>Tiêu đề</span><input id="osmSubject" value="${esc(t.subject)}" maxlength="255"></label>
      <label class="field"><span>Nội dung</span><textarea id="osmBody" rows="14" maxlength="20000">${esc(t.body)}</textarea></label>
      <p class="muted-sub">Trường tự điền — bấm để chèn vào vị trí con trỏ. {vm_table} = câu dẫn tới file Excel danh sách VM đính kèm.</p>
      <div class="os-mail-fields">${t.placeholders.map(p => `<button class="btn btn-ghost btn-sm" type="button" data-osm-ph="${esc(p.key)}" title="${esc(p.label)}">{${esc(p.key)}}</button>`).join('')}</div>
      <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" id="osmTry"><i data-lucide="eye"></i>Xem trước mẫu đang sửa</button>
        <button class="btn btn-ghost btn-sm" type="button" id="osmReset">Khôi phục mặc định</button>
        <button class="btn btn-primary btn-sm" type="button" id="osmSave"><i data-lucide="save"></i>Lưu mẫu</button></div>
    </details>
    <div id="osmPreview"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
   <button class="btn btn-primary btn-sm" type="button" id="osmAll"${l.owners.length ? '' : ' disabled'}><i data-lucide="archive"></i>Tải tất cả (.zip)</button>`);
  const msg = $('#spDialogMsg');
  const owner = () => l.owners.find(x => x.email === osMail.owner);
  const ddmm = (iso) => { const d = new Date(iso); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; };
  const renderSystems = () => {
    const o = owner(), box = $('#osmSystems');
    if (!o) { box.innerHTML = ''; return; }
    const none = !osMail.sel.size;
    box.innerHTML = `<div class="sp-h">Hệ thống đưa vào email — ${esc(o.email)} (${fmtInt(osMail.sel.size)}/${fmtInt(o.systems.length)})</div>
      <p class="muted-sub">Mỗi lần tải là một email chỉ gồm các hệ thống đang chọn; CC chỉ gồm backup của các hệ thống đó. Kỳ ${esc(l.period)}.</p>
      <div class="os-mail-sys">${o.systems.map(x => `<label class="infra-check"><input type="checkbox" data-osm-sys="${esc(x.code)}"${osMail.sel.has(x.code) ? ' checked' : ''}>
        <span>${esc(x.code)} — ${esc(x.name)} · ${fmtInt(x.vms)} VM</span>${x.draftedAt ? uiTag(`Đã tạo nháp ${ddmm(x.draftedAt)}`) : ''}</label>`).join('')}</div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" id="osmPickNew">Chọn hệ thống chưa tạo nháp</button>
        ${none ? '<span class="muted-sub">Chọn ít nhất một hệ thống để xem trước hoặc tải.</span>' : ''}</div>`;
    $$('[data-osm-row]').forEach(r => r.querySelectorAll('[data-osm-preview], [data-osm-dl]').forEach(b => { b.disabled = none && r.dataset.osmRow === o.email; }));
    if (none) $('#osmPreview').innerHTML = '';
  };
  const pickOwner = (email) => {
    if (email === osMail.owner) return;
    osMail.owner = email;
    osMail.sel = new Set((owner()?.systems || []).map(x => x.code));
    renderSystems();
  };
  const preview = async (email, draft) => {
    pickOwner(email);
    $$('[data-osm-row]').forEach(r => r.classList.toggle('is-selected', r.dataset.osmRow === email));
    const q = osMailQuery(); q.set('owner', email);
    const sy = osMailSystems(email); if (sy) q.set('systems', sy);
    uiSetStatus(msg, 'Đang dựng bản nháp…');
    try {
      const p = await (draft ? api.owners.postMailDraftPreview({ query: q, body: draft }) : api.owners.getMailDraftPreview({ query: q }));
      uiMailPreview($('#osmPreview'), `Xem trước — ${email}${draft ? ' (mẫu chưa lưu)' : ''}`, p);
      uiSetStatus(msg, '');
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  };
  const draft = () => ({ subject: $('#osmSubject').value, body: $('#osmBody').value });
  $('#spDialogBody').onclick = (e) => {
    const pv = e.target.closest('[data-osm-preview]');
    if (pv) { preview(pv.dataset.osmPreview).then(() => $('#osmPreview').scrollIntoView({ block: 'nearest' })); return; }
    const dl = e.target.closest('[data-osm-dl]');
    if (dl) {
      pickOwner(dl.dataset.osmDl);
      const q = osMailQuery(); q.set('owner', osMail.owner);
      const sy = osMailSystems(osMail.owner); if (sy) q.set('systems', sy);
      api.owners.mailDraftDownload.download({ query: q }, 'ra-soat.eml')
        .then(n => uiSetStatus(msg, `Đã tải ${n}. Mở bằng Outlook, xem lại rồi gửi.`, 'ok'))
        .catch(err => uiSetStatus(msg, err.message, 'error'));
      return;
    }
    const ph = e.target.closest('[data-osm-ph]');
    if (ph) {
      const ta = $('#osmBody'), ins = `{${ph.dataset.osmPh}}`;
      const a = ta.selectionStart ?? ta.value.length, b = ta.selectionEnd ?? a;
      ta.value = ta.value.slice(0, a) + ins + ta.value.slice(b);
      ta.focus(); ta.selectionStart = ta.selectionEnd = a + ins.length;
    }
  };
  $('#osmSystems').onchange = (e) => {
    const cb = e.target.closest('[data-osm-sys]');
    if (!cb) return;
    if (cb.checked) osMail.sel.add(cb.dataset.osmSys); else osMail.sel.delete(cb.dataset.osmSys);
    renderSystems();
    if (osMail.sel.size) preview(osMail.owner);
  };
  $('#osmSystems').onclick = (e) => {
    if (!e.target.closest('#osmPickNew')) return;
    const o = owner(), fresh = o.systems.filter(x => !x.draftedAt).map(x => x.code);
    osMail.sel = new Set(fresh.length ? fresh : o.systems.map(x => x.code));
    renderSystems();
    preview(osMail.owner);
  };
  renderSystems();
  $('#osmTry').onclick = () => { if (osMail.owner && osMail.sel.size) preview(osMail.owner, draft()); else uiSetStatus(msg, 'Chưa có owner để xem trước.', 'error'); };
  $('#osmSave').onclick = async () => {
    try {
      osMail.tpl = await api.owners.saveMailTemplate({ body: draft() });
      $('#osmSubject').value = osMail.tpl.subject;
      if (osMail.owner) await preview(osMail.owner);
      uiSetStatus(msg, 'Đã lưu mẫu email.', 'ok'); uiMarkClean();
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  };
  $('#osmReset').onclick = async () => {
    if (!await uiConfirm('Khôi phục mẫu email mặc định? Nội dung đã sửa sẽ mất.', { danger: true, okLabel: 'Khôi phục mẫu' })) return;
    try { await api.owners.resetMailTemplate(); osMailDialog(); }
    catch (err) { uiSetStatus(msg, err.message, 'error'); }
  };
  $('#osmAll').onclick = () => {
    const q = osMailQuery();
    $('#osmAll').disabled = true;
    api.owners.mailDraftDownload.download({ query: q }, 'email-ra-soat.zip')
      .then(n => uiSetStatus(msg, `Đã tải ${n}: ${fmtInt(l.owners.length)} bản nháp .eml.`, 'ok'))
      .catch(err => uiSetStatus(msg, err.message, 'error'))
      .finally(() => { $('#osmAll').disabled = false; });
  };
  if (osMail.owner) preview(osMail.owner);
}

function osImportDialog() {
  osState.file = null;
  uiPanelDialog('Nhập Hệ thống & Owner từ Excel', `
    <p class="muted-sub">Sheet <b>Hệ thống</b>: Mã, Tên hệ thống, Dự án, Phòng ban, Owner (email), Tên owner, Backup (email), Tên backup,
      Quản lý trực tiếp (email), Support (email — nhiều email cách nhau dấu phẩy), Tên support, Liên hệ support, Mức độ quan trọng (1–4),
      Môi trường (prod / uat / dev / dr / other). Để trống mã để tạo mới; có mã thì cập nhật.
      Sheet <b>VM</b>: VM, vCenter, Hệ thống (mã hoặc tên). File mẫu chứa sẵn danh mục hiện có: sửa rồi nhập lại.</p>
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" id="osTpl"><i data-lucide="download"></i>Tải file mẫu</button></div>
    ${uiDropzone('osFile', 'Chọn file .xlsx', 'Tối đa 10 MB', '.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    <div id="osPreview"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-secondary btn-sm" type="button" id="osPrev" disabled>Kiểm tra</button>
   <button class="btn btn-primary btn-sm" type="button" id="osCommit" disabled>Nhập</button>`);
  const msg = $('#spDialogMsg');
  $('#osTpl').onclick = () => api.owners.exportXlsx.download({}, 'he-thong-owner.xlsx').catch(err => uiSetStatus(msg, err.message, 'error'));
  refreshIcons();
  $('#osFile').addEventListener('change', (e) => { osState.file = e.target.files[0] || null; $('#osPrev').disabled = !osState.file; $('#osCommit').disabled = true; $('#osPreview').innerHTML = ''; });
  const send = (fn) => { const fd = new FormData(); fd.append('file', osState.file); return fn({ body: fd }); };
  $('#osPrev').onclick = async () => {
    uiSetStatus(msg, 'Đang đọc file…');
    try {
      const p = await send(api.owners.importPreview);
      $('#osPreview').innerHTML = osPreviewHtml(p);
      uiSetStatus(msg, p.counts.rows ? `Sẵn sàng ghi ${fmtInt(p.counts.rows)} thay đổi.` : 'Không có thay đổi nào.', p.counts.rows ? 'ok' : 'error');
      $('#osCommit').disabled = !p.counts.rows;
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  };
  $('#osCommit').onclick = async () => {
    $('#osCommit').disabled = true;
    try {
      const r = await send(api.owners.importCommit);
      $('#spDialog').close();
      osState.facets = null; await osLoad(); osRender();
      uiToast(`Đã nhập: ${fmtInt(r.systemsNew)} hệ thống mới, ${fmtInt(r.systemsUpdated)} cập nhật; gán ${fmtInt(r.vmsAdded)} VM, chuyển ${fmtInt(r.vmsMoved)} VM${r.errors ? `; ${fmtInt(r.errors)} dòng lỗi bị bỏ qua` : ''}.`);
    } catch (err) { uiSetStatus(msg, err.message, 'error'); $('#osCommit').disabled = false; }
  };
}

function osPreviewHtml(p) {
  const c = p.counts;
  const act = { new: uiTag('Mới'), update: uiTag('Cập nhật'), move: uiTag('Chuyển hệ thống'), same: '<span class="muted-sub">Không đổi</span>' };
  return `<dl class="sp-dl">
      <div class="sp-dl-item"><dt>Hệ thống</dt><dd>${fmtInt(c.systemsNew)} mới · ${fmtInt(c.systemsUpdate)} cập nhật · ${fmtInt(c.systemsSame)} không đổi</dd></div>
      <div class="sp-dl-item"><dt>VM</dt><dd>${fmtInt(c.vmsNew)} gán mới · ${fmtInt(c.vmsMove)} chuyển hệ thống · ${fmtInt(c.vmsSame)} không đổi</dd></div>
      <div class="sp-dl-item"><dt>Dòng lỗi</dt><dd>${fmtInt(c.errors)}</dd></div></dl>
    ${p.errors.length ? `<details class="dc-issues" open><summary>Dòng lỗi — bỏ qua (${fmtInt(p.errors.length)})</summary><ul>${p.errors.map(e => `<li>${esc(e.sheet)} dòng ${esc(e.row)} ${esc(e.ref || '')}: ${esc(e.error)}</li>`).join('')}</ul></details>` : ''}
    <div class="table-scroll dc-preview" role="region" tabindex="0" aria-label="Xem trước"><table class="data-table">
      <caption class="sr-only">Xem trước dữ liệu nhập</caption>
      <thead><tr><th>Sheet · dòng</th><th>Nội dung</th><th>Thay đổi</th></tr></thead>
      <tbody>${p.systems.filter(r => r.action !== 'same').map(r => `<tr><td>Hệ thống · ${esc(r.row)}</td><td>${esc(r.code || 'mã mới')} — ${esc(r.name)}<span class="muted-sub">${esc(r.ownerEmail || 'chưa có owner')}</span></td><td>${act[r.action]}</td></tr>`).join('')}
        ${p.vms.filter(r => r.action !== 'same').slice(0, 200).map(r => `<tr><td>VM · ${esc(r.row)}</td><td>${esc(r.vm)}<span class="muted-sub">→ ${esc(r.system)}</span></td><td>${act[r.action]}</td></tr>`).join('')}
      </tbody></table></div>`;
}

function osBind() {
  const mount = $('#ownersMount');
  if (!mount || mount.dataset.bound) return;
  mount.dataset.bound = '1';
  let timer = null;
  const reloadSoon = () => { clearTimeout(timer); timer = setTimeout(async () => { await osLoad(); osRender(); }, 300); };      // osRender keeps an open phone sheet itself
  mount.addEventListener('input', (e) => {
    const map = { osQ: 'q', osOwner: 'owner' };
    if (map[e.target.id]) { osState.f[map[e.target.id]] = e.target.value; reloadSoon(); }
    else if (e.target.id === 'osCovQ') { osState.covQ = e.target.value; reloadSoon(); }
    else if (e.target.id === 'osCovFolder') { osState.cf.folder = e.target.value; reloadSoon(); }
  });
  mount.addEventListener('change', async (e) => {
    const map = { osDept: 'department', osCrit: 'criticality', osEnv: 'env' };
    if (map[e.target.id]) { osState.f[map[e.target.id]] = e.target.value; await osLoad(); osRender(); return; }
    if (e.target.id === 'osCovPower') { osState.cf.power = e.target.value; await osLoad(); osRender(); return; }
    const ms = e.target.closest('[data-ms]');
    if (ms && e.target.matches('[data-ms-opt]')) {
      const key = { osCovVc: 'vcenter', osCovCl: 'cluster' }[ms.id];
      if (key) { osState.cf[key] = uiMultiValues(ms.id); osState.msOpen = ms.id; reloadSoon(); }
      return;
    }
    if (e.target.id === 'osSelShown' || e.target.matches('[data-os-selph]')) {
      osState.cov.items.forEach(v => (e.target.checked ? osState.sel.add(v.ciId) : osState.sel.delete(v.ciId)));
      $$('[data-os-sel]').forEach(x => { x.checked = e.target.checked; });
      osBulkBar(); return;
    }
    if (e.target.dataset.osSel) {
      const x = Number(e.target.dataset.osSel);
      if (e.target.checked) osState.sel.add(x); else osState.sel.delete(x);
      osBulkBar();
    }
  });
  mount.addEventListener('click', async (e) => {
    if (!e.target.closest('[data-ms]')) osState.msOpen = '';          // a click outside closes the filter menu for good
    if (e.target.closest('[data-os-add]')) { osForm(null); return; }
    if (e.target.closest('[data-os-noowner]')) {
      Object.assign(osState, { f: { ...OS_F0 }, noOwner: true, askOwner: true, key: '' });
      if (osState.sub !== 'systems') { osState.list = null; location.hash = '#/owners'; return; }      // the page draws on arrival
      await osLoad(); osRender(); return;
    }
    if (e.target.closest('[data-os-import]')) { osImportDialog(); return; }
    const rep = e.target.closest('[data-os-report]');
    if (rep) {
      const f = rep.dataset.osReport;
      rep.disabled = true;
      ({ pdf: api.owners.reportPdf, xlsx: api.owners.reportXlsx })[f].download({}, `vm-theo-he-thong.${f}`).catch(err => uiFail('Chưa tải được báo cáo VM theo hệ thống', err)).finally(() => { rep.disabled = false; });
      return;
    }
    const xl = e.target.closest('[data-os-xlsx]');
    if (xl) { ({ systems: osExportSystems, unowned: osExportUnowned, members: osExportMembers })[xl.dataset.osXlsx](xl); return; }
    if (e.target.closest('[data-os-mail]')) { osMailDialog(); return; }
    if (e.target.closest('[data-os-export]')) { api.owners.exportXlsx.download({}, 'he-thong-owner.xlsx'); return; }
    if (e.target.closest('[data-os-clear]')) {
      osState.sel.clear(); $$('[data-os-sel]').forEach(c => { c.checked = false; });
      const h = $('#osSelShown'); if (h) h.checked = false;
      osBulkBar(); return;
    }
    const msClear = e.target.closest('[data-ms-clear]');
    if (msClear) {
      const ms = msClear.closest('[data-ms]'), key = { osCovVc: 'vcenter', osCovCl: 'cluster' }[ms.id];
      if (key) { osState.cf[key] = []; osState.msOpen = ''; await osLoad(); osRender(); }
      return;
    }
    if (e.target.closest('[data-os-cov-reset]')) {
      osState.covQ = ''; osState.cf = { vcenter: [], cluster: [], power: '', folder: '' }; osState.msOpen = '';
      await osLoad(); osRender(); return;
    }
    if (e.target.closest('[data-os-drop-hidden]')) { osState.hidden.forEach(x => osState.sel.delete(x)); osState.hidden = []; osBulkBar(); return; }
    if (e.target.closest('[data-os-sel-all]')) {
      try {
        const r = await api.owners.coverage({ query: osCovQuery({ limit: '1', ids: 'true' }) });
        r.ids.forEach(x => osState.sel.add(x));
        $$('[data-os-sel]').forEach(x => { x.checked = osState.sel.has(Number(x.dataset.osSel)); });
        osBulkBar();
      } catch (err) { uiFail('Chưa chọn được mọi VM khớp lọc', err); }
      return;
    }
    if (e.target.closest('[data-os-accept]')) { await osAcceptAll(); return; }
    const hint = e.target.closest('[data-os-hint]');      // the listed VMs of one suggestion (or one of them), assigned in one step
    const mine = hint && new Set(osState.sel);            // what was ticked before: put back when the dialog closes without saving
    if (hint) {
      const to = Number(hint.dataset.osHint), one = Number(hint.dataset.osOne);
      const like = osState.cov.items.filter(v => (one ? v.ciId === one : v.suggest?.systemId === to));
      osState.sel = new Set(like.map(v => v.ciId));
      osRender();
    }
    if (hint || e.target.closest('[data-os-bulk]')) {
      const ids = [...osState.sel];
      let saved = false;
      osAssignDialog(ids, `${fmtInt(ids.length)} VM`, async () => {      // also runs after "Hoàn tác": the rows are back
        saved = true; osState.sel.clear(); await osLoad(); osRender();
        ($(`[data-os-sel="${ids[0]}"]`) || $('#osUnowned')?.parentElement)?.focus();
      }, { names: ids.map(x => osState.names.get(x)).filter(Boolean), preselect: hint ? hint.dataset.osHint : '',
        onClose: mine && (() => { if (saved) return; osState.sel = mine; osRender(); }) });
      return;
    }
    if (e.target.closest('[data-os-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (e.target.closest('[data-os-nofilter]')) {       // the open system stays; the filters go
      osState.f = { ...OS_F0 }; osState.noOwner = false;
      await osLoad(); osRender('keep'); return;
    }
    if (await osPaneClick(e)) return;
    const row = e.target.closest('[data-os-key]');
    if (row && !e.target.closest('a')) osOpen(row.dataset.osKey, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#osList')) uiListKeys(e, 'osKey', osState.key, (k) => osOpen(k, false, true), () => uiFocusDetail('#osDetail'));
  });
}

/* ---------------------------------------------------------------- Cài đặt → Owner (G2b): attributes, rules, proposals */
const orState = { data: null, rules: [], systems: [], attrs: { system: '', owner: '' }, preview: null, proposals: [], pick: new Set() };

async function renderOwnerSettings() {
  const mount = $('#ownerSettingsMount');
  if (!mount) return;
  if (!osCan()) { mount.innerHTML = uiNote('Cần quyền quản trị Hệ thống & Owner (Cài đặt → Người dùng & quyền).'); return; }
  mount.innerHTML = uiLoading();
  try {
    const [d, sys, props] = await Promise.all([api.owners.getRules(), api.owners.listSystems({ query: { limit: 500 } }), api.owners.listProposals()]);
    orState.data = d; orState.rules = d.rules.map(r => ({ ...r })); orState.attrs = { ...d.attributes };
    orState.systems = sys.items; orState.proposals = props.items; orState.preview = null;
    orState.pick = new Set([...orState.pick].filter(id => props.items.some(p => p.id === id)));      // what failed stays ticked
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  orRender();
}

function orRuleRow(r, i) {
  const hint = { folder: '/Projects/CoreBanking', resource_pool: 'RP-Web', cluster: 'PROD-CLUSTER-A', attribute: 'Phòng ban=Tài chính', name_regex: '^web-\\d+$' }[r.matchKind] || '';
  return `<tr data-or-row="${i}"><td class="num" data-label="Thứ tự">${i + 1}</td>
    <td data-label="Loại"><select data-or-f="matchKind" aria-label="Loại quy tắc ${i + 1}">${orState.data.kinds.map(k => uiOption(k.value, k.label, r.matchKind)).join('')}</select></td>
    <td data-label="Giá trị so khớp"><input data-or-f="pattern" data-field="rule${i + 1}" required maxlength="200" value="${esc(r.pattern || '')}" placeholder="${esc(hint)}" aria-label="Giá trị so khớp ${i + 1}"></td>
    <td data-label="Hệ thống"><select data-or-f="systemId" aria-label="Hệ thống ${i + 1}">${orState.systems.map(s => uiOption(s.id, `${s.code} — ${s.name}`, r.systemId)).join('')}</select></td>
    <td data-label="Bật"><label class="switch"><input type="checkbox" role="switch" data-or-f="enabled" aria-label="Bật quy tắc ${i + 1}"${r.enabled !== false ? ' checked' : ''}><span class="slider"></span></label></td>
    <td class="or-actions stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-or-up="${i}" aria-label="Lên"${i ? '' : ' disabled'}><i data-lucide="arrow-up"></i></button>
      <button class="btn btn-ghost btn-sm" type="button" data-or-down="${i}" aria-label="Xuống"${i < orState.rules.length - 1 ? '' : ' disabled'}><i data-lucide="arrow-down"></i></button>
      <button class="btn btn-ghost btn-sm" type="button" data-or-del="${i}" aria-label="Xoá quy tắc ${i + 1}"><i data-lucide="trash-2"></i></button></td></tr>`;
}

function orPreviewHtml(p) {
  if (!p) return '';
  const c = p.counts, li = (x, to) => `<li>${esc(x.vm)} → ${esc(to ? x.system || '—' : x.fromSystem || '—')}${x.reason ? ` <span class="muted-sub">${esc(x.reason)}</span>` : ''}</li>`;
  const list = (title, arr, to) => arr.length ? `<details class="dc-issues"><summary>${esc(title)} (${fmtInt(arr.length)}${arr.length >= 200 ? '+' : ''})</summary><ul>${arr.map(x => li(x, to)).join('')}</ul></details>` : '';
  return `<div class="insight-box" role="status"><div><b>Chạy thử:</b> ${fmtInt(c.add)} VM được gán mới · ${fmtInt(c.change)} VM đổi hệ thống ·
      ${fmtInt(c.remove)} VM bỏ gán · ${fmtInt(c.keptManual)} VM gán tay giữ nguyên · ${fmtInt(c.unassigned)} VM vẫn chưa có hệ thống ·
      ${fmtInt(c.proposals)} đề xuất. Chưa lưu gì.</div></div>
    ${list('Gán mới', p.adds, true)}${list('Đổi hệ thống', p.changes, true)}${list('Bỏ gán', p.removes, false)}`;
}

function orRender() {
  const mount = $('#ownerSettingsMount');
  if (!mount) return;
  const d = orState.data, pend = d.pending;
  const props = orState.proposals.map(p => `<tr><td class="dc-pick"><input type="checkbox" data-or-pick="${esc(p.id)}"${orState.pick.has(p.id) ? ' checked' : ''} aria-label="${esc(`Chọn đề xuất ${p.systemName || p.ownerEmail}`)}"></td><td>${p.kind === 'system' ? `Hệ thống <b>${esc(p.systemName)}</b>` : 'Owner chưa có hệ thống'}
      ${p.ownerEmail ? `<span class="muted-sub mono">${esc(p.ownerEmail)}</span>` : ''}</td>
      <td class="num" data-label="VM">${fmtInt(p.vmCount)}</td><td class="wrap" data-label="Ví dụ VM">${orSampleHtml(p)}</td>
      <td class="or-actions stack-actions"><button class="btn btn-secondary btn-sm" type="button" data-or-accept="${esc(p.id)}">Tạo hệ thống</button>
        <button class="btn btn-ghost btn-sm" type="button" data-or-dismiss="${esc(p.id)}">Bỏ qua</button></td></tr>`).join('');
  const form = `
    <div id="orForm" data-guard><div class="sp-h">Thuộc tính vCenter dùng làm nguồn</div>
    <div class="form-grid-aligned dc-form">
      <label class="field"><span>Thuộc tính hệ thống</span><input id="orAttrSys" maxlength="64" value="${esc(orState.attrs.system || '')}" placeholder="System"></label>
      <label class="field"><span>Thuộc tính owner (email)</span><input id="orAttrOwner" maxlength="64" value="${esc(orState.attrs.owner || '')}" placeholder="Owner"></label>
    </div>
    <p class="muted-sub">Custom attribute của VM: giá trị là mã (SYS-…) hoặc tên hệ thống; hoặc email owner của đúng một hệ thống. Giá trị chưa có trong ICO thành đề xuất ở đầu trang này. Để trống để không dùng.</p>
    <div class="sp-h">Quy tắc (áp dụng từ trên xuống, quy tắc đầu tiên khớp thắng)</div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Quy tắc gán owner"><table class="data-table or-table table-stack">
      <thead><tr><th class="num">#</th><th>Loại</th><th>Giá trị so khớp</th><th>Hệ thống</th><th>Bật</th><th></th></tr></thead>
      <tbody>${orState.rules.map(orRuleRow).join('') || uiEmptyRow(6, orState.systems.length ? 'Chưa có quy tắc.' : 'Tạo hệ thống trước rồi thêm quy tắc.')}</tbody></table></div>
    <p class="muted-sub">Thư mục: khớp cả thư mục con (/Projects/Bank khớp /Projects/Bank/Core). Resource pool / cluster: đúng tên. Thuộc tính: Tên=giá trị.
      Tên VM: regex tối đa 200 ký tự, không có lượng từ lồng nhau.</p>
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-or-add${orState.systems.length ? '' : ' disabled'}><i data-lucide="plus"></i>Thêm quy tắc</button></div>
    <div class="sp-inline set-save"><span class="src-spacer"></span><span class="criteria-status" id="orMsg" role="status">${pend.add || pend.change || pend.remove ? esc(`Quy tắc đã lưu còn ${fmtInt(pend.add + pend.change + pend.remove)} thay đổi chưa áp dụng — sẽ chạy ở vòng đồng bộ kế tiếp.`) : ''}</span>
      <button class="btn btn-secondary btn-sm" type="button" data-or-preview><i data-lucide="flask-conical"></i>Chạy thử</button>
      <button class="btn btn-primary btn-sm" type="button" data-or-save>Lưu &amp; áp dụng</button></div></div>
    <div id="orPreview">${orPreviewHtml(orState.preview)}</div>`;
  const review = `
    <div class="sp-h">Đề xuất cần duyệt (${fmtInt(orState.proposals.length)})</div>
    ${orState.proposals.length ? `<div class="dc-bulk bulk-bar" id="orBulk" role="status"></div>` : ''}
    <div class="table-scroll" role="region" tabindex="0" aria-label="Đề xuất"><table class="data-table table-stack table-stack-prose">
      <thead><tr><th class="dc-pick"><input type="checkbox" data-or-pick-all aria-label="Chọn mọi đề xuất"></th><th>Đề xuất</th><th class="num">VM</th><th>Ví dụ VM</th><th></th></tr></thead>
      <tbody>${props || uiEmptyRow(5, 'Không có đề xuất — mọi giá trị thuộc tính đều khớp một hệ thống.')}</tbody></table></div>`;
  mount.innerHTML = orState.proposals.length ? review + form : form + review;      // proposals waiting are the work: first
  orBulkBar();
  refreshIcons();
  orBind();
}

function orSampleHtml(p) {
  const rest = p.vmCount - 3;
  return p.sample.slice(0, 3).map(v => `<span class="tag">${esc(v.vm)}${v.ip ? ` · ${esc(v.ip)}` : ''}</span>`).join(' ')
    + (rest > 0 ? ` <span class="muted-sub">và ${fmtInt(rest)} VM khác</span>` : '');
}

function orBody() {
  return { rules: orState.rules.map((r, i) => ({ matchKind: r.matchKind, pattern: r.pattern, systemId: Number(r.systemId), priority: (i + 1) * 10, enabled: r.enabled !== false })),
    attributes: { system: $('#orAttrSys').value.trim(), owner: $('#orAttrOwner').value.trim() } };
}

function orBulkBar() {
  const bar = $('#orBulk');
  if (!bar) return;
  const n = orState.pick.size;
  bar.classList.toggle('active', n > 0);
  bar.innerHTML = n ? `<span><b>${fmtInt(n)}</b> đề xuất đã chọn</span><button class="btn btn-primary btn-sm" type="button" data-or-bulk="accept">Tạo hệ thống</button>
      <button class="btn btn-secondary btn-sm" type="button" data-or-bulk="dismiss">Bỏ qua</button><span class="src-status-error" id="orBulkMsg"></span>`
    : '<span class="muted-sub">Đánh dấu nhiều đề xuất để duyệt hoặc bỏ qua một lần.</span>';
}

/* One call per proposal. Neither step can be undone, so the count and that fact are said before. */
async function orBulk(kind) {
  const picked = orState.proposals.filter(p => orState.pick.has(p.id)), name = (p) => p.systemName || p.ownerEmail;
  const list = kind === 'accept' ? picked.filter(p => p.systemName) : picked, unnamed = picked.length - list.length;
  if (!list.length) { $('#orBulkMsg').textContent = 'Đề xuất đã chọn chưa có tên hệ thống: mở từng cái bằng “Tạo hệ thống” để đặt tên.'; return; }
  const names = `${list.slice(0, 5).map(name).join(', ')}${list.length > 5 ? ` và ${fmtInt(list.length - 5)} nữa` : ''}`;
  const skip = unnamed ? ` ${fmtInt(unnamed)} đề xuất chưa có tên hệ thống được giữ lại.` : '';
  if (!await uiConfirm(kind === 'accept' ? `Tạo ${fmtInt(list.length)} hệ thống từ đề xuất (${names}) và gán VM? Không hoàn tác được.${skip}`
    : `Bỏ qua ${fmtInt(list.length)} đề xuất (${names})?`, { okLabel: kind === 'accept' ? 'Tạo hệ thống' : 'Bỏ qua đề xuất' })) return;
  if (!await uiMayLeave()) return;
  const r = await uiRunMany(list, (p) => (kind === 'accept' ? api.owners.acceptProposal(p.id, { body: {} }) : api.owners.dismissProposal(p.id)),
    { verb: kind === 'accept' ? 'Đã tạo' : 'Đã bỏ qua', noun: kind === 'accept' ? 'hệ thống' : 'đề xuất', name,
      progress: (n, all) => { const m = $('#orBulkMsg'); if (m) m.textContent = `Đang xử lý ${fmtInt(n)}/${fmtInt(all)}…`; } });
  orState.pick = new Set([...r.failed, ...picked.filter(p => !list.includes(p))].map(p => p.id));
  osState.list = null; osState.facets = null;
  await renderOwnerSettings();
  ($('[data-or-pick]') || $('[data-or-add]'))?.focus();
  uiToast(r.text, kind === 'dismiss' && r.done.length ? { undo: () => orReopen(r.done) } : undefined);
}
async function orReopen(list) {
  if (!await uiMayLeave()) return;
  await uiRunMany(list, (p) => api.owners.reopenProposal(p.id), { verb: 'Đã mở lại', noun: 'đề xuất', name: (p) => p.systemName || p.ownerEmail });
  await renderOwnerSettings();
}

function orBind() {
  const mount = $('#ownerSettingsMount');
  const msg = (t, tone) => uiSetStatus('#orMsg', t, tone || 'ok');
  mount.oninput = (e) => {
    const row = e.target.closest('[data-or-row]');
    if (row && e.target.dataset.orF) orState.rules[Number(row.dataset.orRow)][e.target.dataset.orF] = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    else if (e.target.id === 'orAttrSys') orState.attrs.system = e.target.value;
    else if (e.target.id === 'orAttrOwner') orState.attrs.owner = e.target.value;
  };
  mount.onchange = (e) => {
    const one = e.target.closest('[data-or-pick]'), all = e.target.closest('[data-or-pick-all]');
    if (!one && !all) return mount.oninput(e);
    for (const box of all ? mount.querySelectorAll('[data-or-pick]') : [one]) {
      if (all) box.checked = all.checked;
      if (box.checked) orState.pick.add(Number(box.dataset.orPick)); else orState.pick.delete(Number(box.dataset.orPick));
    }
    orBulkBar();
  };
  mount.onclick = async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const d = b.dataset;
    if (d.orBulk) { orBulk(d.orBulk); return; }
    if ('orAdd' in d) {
      orState.rules.push({ matchKind: 'folder', pattern: '', systemId: orState.systems[0].id, enabled: true }); orRender();
      uiPanelTouched($('#orForm .or-table')); $(`[data-or-row="${orState.rules.length - 1}"] [data-or-f="pattern"]`).focus(); return;
    }
    if (d.orUp || d.orDown || d.orDel) {
      const i = Number(d.orUp || d.orDown || d.orDel), r = orState.rules;
      if (d.orDel) r.splice(i, 1);
      else { const j = d.orUp ? i - 1 : i + 1; [r[i], r[j]] = [r[j], r[i]]; }
      orState.preview = null; orRender();
      uiPanelTouched($('#orForm .or-table'));
      const at = d.orDel ? Math.min(i, r.length - 1) : d.orUp ? i - 1 : i + 1;
      ($(`[data-or-row="${at}"] [data-or-f="pattern"]`) || $('[data-or-add]')).focus(); return;
    }
    if ('orPreview' in d || 'orSave' in d) {
      if (!uiFormValid($('#orForm'))) return;
      b.disabled = true;
      try {
        if ('orPreview' in d) {
          orState.preview = await api.owners.previewRules({ body: orBody() });
          $('#orPreview').innerHTML = orPreviewHtml(orState.preview); msg('Đã chạy thử — chưa lưu.');
        } else {
          const r = (await api.owners.saveRules({ body: orBody() })).applied;
          await renderOwnerSettings(); osState.list = null;
          msg(`Đã lưu và áp dụng: ${fmtInt(r.add)} gán mới, ${fmtInt(r.change)} đổi hệ thống, ${fmtInt(r.remove)} bỏ gán, ${fmtInt(r.proposals)} đề xuất.`);
        }
      } catch (err) {
        const row = /^Quy tắc (\d+):/.exec(err.message);      // the server names the row: mark its box
        if (!row || !uiFieldError($('#orForm'), { field: `rule${row[1]}`, message: err.message })) msg(err.message, 'error');
      }
      b.disabled = false;
      return;
    }
    if (d.orDismiss) {
      const p = orState.proposals.find(x => String(x.id) === d.orDismiss), name = p.systemName || p.ownerEmail;
      if (!await uiMayLeave()) return;      // the page is drawn again: unsaved rules would be lost
      try {
        await api.owners.dismissProposal(d.orDismiss); await renderOwnerSettings();
        uiToast(`Đã bỏ qua đề xuất ${name}`, { undo: () => orReopen([p]) });
        ($('[data-or-accept]') || $('[data-or-add]'))?.focus();
      } catch (err) { msg(err.message, 'error'); }
      return;
    }
    if (d.orAccept) orAcceptDialog(orState.proposals.find(p => String(p.id) === d.orAccept));
  };
}

function orAcceptDialog(p) {
  if (!p) return;
  uiPanelDialog('Tạo hệ thống từ đề xuất', `
    <div class="form-grid-aligned dc-form">
      <label class="field"><span>Tên hệ thống</span><input id="oraName" maxlength="255" value="${esc(p.systemName || '')}" required></label>
      <label class="field"><span>Owner (email)</span><input id="oraOwner" type="email" maxlength="255" value="${esc(p.ownerEmail || '')}"></label>
      <label class="field"><span>Phòng ban</span><input id="oraDept" maxlength="128"></label>
      <label class="field"><span>Dự án</span><input id="oraProject" maxlength="128"></label>
    </div>
    <p class="muted-sub">${fmtInt(p.vmCount)} VM có thuộc tính trỏ tới đề xuất này; chúng được gán ngay sau khi tạo.</p>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="oraSave">Tạo hệ thống</button>`);
  $('#oraSave').onclick = async () => {
    $('#oraSave').disabled = true;
    try {
      const body = { name: $('#oraName').value.trim(), ownerEmail: $('#oraOwner').value.trim(), department: $('#oraDept').value.trim(), project: $('#oraProject').value.trim() };
      const r = await api.owners.acceptProposal(p.id, { body });
      $('#spDialog').close();
      osState.list = null; osState.facets = null;
      await renderOwnerSettings();
      uiToast(`Đã tạo ${r.system.code} — ${r.system.name}; gán ${fmtInt(r.applied.add + r.applied.change)} VM.`);
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#oraSave').disabled = false; }
  };
}

/* ---------------------------------------------------------------- Cài đặt → Rà soát owner (G3a) */
const rvState = { list: null, sel: null, detail: null, cands: null, pick: new Set(), pickOwner: '' };
const RV_MIN_BATCH_DAYS = 8, RV_DEFAULT_BATCH_DAYS = 14;
const RV_NOTICE = { preview: 'Chạy thử — chưa gửi', pending: 'Chờ gửi', sending: 'Đang gửi', sent: 'Đã gửi', failed: 'Gửi lỗi' };

async function renderReviewSettings() {
  const mount = $('#reviewSettingsMount');
  if (!mount) return;
  if (!osCan()) { mount.innerHTML = uiNote('Cần quyền quản trị Hệ thống & Owner (Cài đặt → Người dùng & quyền).'); return; }
  mount.innerHTML = uiLoading();
  try {
    rvState.list = await api.ownerReviews.listCampaigns();
    const all = rvState.list.items.flatMap(c => [c, ...(c.children || [])]);
    const first = rvState.list.items[0];
    rvState.sel = rvState.sel && all.some(c => c.id === rvState.sel) ? rvState.sel : (first ? first.id : null);
    const cur = all.find(c => c.id === rvState.sel);
    const openParent = cur && cur.batched && cur.status === 'open';
    rvState.pick = new Set(); rvState.pickOwner = '';
    [rvState.detail, rvState.summary, rvState.queue, rvState.cands] = rvState.sel
      ? await Promise.all([api.ownerReviews.campaign(rvState.sel), api.ownerReviews.campaignSummary(rvState.sel), api.ownerReviews.reassignQueue(),
        openParent ? api.ownerReviews.batchCandidates(rvState.sel) : null])
      : [null, null, await api.ownerReviews.reassignQueue(), null];
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  rvRender();
}

/* Response cell: owned / decided come with the list (a batch not e-mailed yet has no rate). */
const rvPct = c => c.sent === false ? 'Chưa gửi' : c.owned ? `${uiNumber(c.decided * 100 / c.owned, 1)}\u00a0%` : '—';

function rvRender() {
  const mount = $('#reviewSettingsMount');
  const L = rvState.list, d = rvState.detail, admin = uiIsAdmin();
  const months = L.startMonths.map(m => `tháng ${m}`).join(' và ');
  const state = c => c.dryRun ? uiTag('Chạy thử') : uiTag(c.status === 'open' ? 'Đang mở' : 'Đã đóng');
  const row = (c, child) => {
    return `<tr class="infra-row${c.id === rvState.sel ? ' is-selected' : ''}${child ? ' rv-child' : ''}" tabindex="0" data-rv-id="${esc(c.id)}">
      <td><b>${child ? '<span aria-hidden="true">↳ </span>' : ''}${esc(c.periodLabel)}</b>${c.batched ? ` ${uiTag('Theo đợt')}` : ''}</td>
      <td>${esc(spTimeSafe(c.openedAt))}<span class="muted-sub">${esc(c.openedBy)}</span></td>
      <td>${esc(uiDate(c.dueAt))}</td><td>${state(c)}</td><td class="num">${fmtInt(c.itemCount)}</td>
      <td class="num">${esc(rvPct(c))}</td></tr>`;
  };
  const rows = L.items.map(c => row(c, false) + (c.children || []).map(k => row(k, true)).join('')).join('');
  mount.innerHTML = `
    <p class="muted-sub">Kỳ tự mở vào ${esc(months)} (kỳ hiện tại: <b>${esc(L.nextLabel)}</b>${rvNextFree(L) === L.nextLabel ? '' : `, đã mở; “Mở kỳ ngay” điền sẵn ${esc(rvNextFree(L))}`}), mỗi kỳ đúng một lần.</p>
    ${admin ? `<div class="panel-toolbar"><button class="btn ${L.items.some(c => c.status === 'open') ? 'btn-secondary' : 'btn-primary'} btn-sm" type="button" data-rv-open><i data-lucide="plus"></i>Mở kỳ ngay</button></div>` : ''}
    <div class="table-scroll" role="region" tabindex="0" aria-label="Kỳ rà soát"><table class="data-table">
      <thead><tr><th>Kỳ</th><th>Mở lúc</th><th>Hạn xác nhận</th><th>Trạng thái</th><th class="num">VM</th><th class="num">Phản hồi</th></tr></thead>
      <tbody>${rows || uiEmptyRow(6, 'Chưa có kỳ rà soát nào.')}</tbody></table></div>
    <div id="rvDetail">${d ? (d.batched ? rvParentHtml(d) : rvDetailHtml(d)) + rvResultsHtml(rvState.summary) : ''}</div>
    ${rvQueueHtml(rvState.queue)}`;
  refreshIcons();
  rvBind();
}

function rvDetailHtml(d) {
  const c = d.counts, admin = uiIsAdmin();
  const notices = d.notices.map(n => {
    return `<tr><td class="mono">${esc(n.recipient)}</td><td class="num">${fmtInt(n.vmCount)}</td><td>${uiTag(RV_NOTICE[n.status] || n.status)}${n.error ? `<span class="muted-sub">${esc(n.error)}</span>` : ''}</td>
      <td class="num">${fmtInt(n.attempts)}</td><td>${n.sentAt ? esc(spTimeSafe(n.sentAt)) : '—'}</td>
      <td><button class="btn btn-ghost btn-sm" type="button" data-rv-preview="${esc(n.id)}">Xem trước</button></td></tr>`;
  }).join('');
  const unowned = d.unowned.map(i => `<tr><td>${uiEntityLink('vm', i.vm, i.vcenterKey, false)}<span class="muted-sub">${esc(i.vcenterKey)}</span></td>
      <td class="mono">${esc(i.ip || '—')}</td><td>${esc(i.systemCode ? `${i.systemCode} — ${i.systemName} (chưa có owner)` : 'Chưa thuộc hệ thống')}</td>
      <td>${i.flagged ? `${uiLevelPill('warn')} <span class="muted-sub">${esc(i.reasons.join('; '))}</span>` : '—'}</td></tr>`).join('');
  return `<div class="sp-h">Kỳ ${esc(d.periodLabel)} — hạn ${esc(uiDate(d.dueAt))}</div>
    ${uiKpiStrip([
      { label: 'VM trong kỳ', valueHtml: `${fmtInt(c.items)}<small>VM</small>`, subHtml: `${fmtInt(c.flagged)} VM nên rà` },
      { label: 'Có owner', valueHtml: `${fmtInt(c.owned)}<small>VM</small>`, subHtml: `${fmtInt(c.owners)} owner nhận email` },
      { label: 'Chưa có owner', valueHtml: `${fmtInt(c.unowned)}<small>VM</small>`, subHtml: 'Team hạ tầng tự rà — không gửi ai' },
    ])}
    ${d.dryRun ? `<div class="insight-box" role="status"><div><b>Chạy thử:</b> email đã được lập nhưng chưa gửi ai. Xem trước từng email, rồi
      ${admin ? 'bấm <b>Gửi email</b> để gửi thật.' : 'đề nghị quản trị viên gửi.'}</div>
      ${admin ? '<button class="btn btn-primary btn-sm" type="button" data-rv-send><i data-lucide="send"></i>Gửi email</button>' : ''}</div>` : ''}
    <p class="criteria-status" id="rvMsg" role="status"></p>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Email của kỳ"><table class="data-table">
      <thead><tr><th>Người nhận</th><th class="num">VM</th><th>Trạng thái</th><th class="num">Lần thử</th><th>Gửi lúc</th><th></th></tr></thead>
      <tbody>${notices || uiEmptyRow(6, 'Không có owner nào để gửi.')}</tbody></table></div>
    <div class="sp-h">VM chưa có owner (${fmtInt(d.unowned.length)})</div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="VM chưa có owner"><table class="data-table">
      <thead><tr><th>VM</th><th>IP</th><th>Hệ thống</th><th>Tín hiệu</th></tr></thead>
      <tbody>${unowned || uiEmptyRow(4, 'Mọi VM đều có owner.')}</tbody></table></div>`;
}

const rvDateIso = (days) => uiTodayVn(days);

/* Batched parent: its batches (child campaigns) with their own send state, then the form that creates the next batch. */
function rvParentHtml(d) {
  const admin = uiIsAdmin(), open = d.status === 'open';
  const kids = rvState.list.items.find(c => c.id === d.id)?.children || [];
  const rows = kids.map(k => {
    const send = k.status !== 'open' ? '—' : k.dryRun ? `${uiTag('Chưa gửi')}${admin ? ` <button class="btn btn-secondary btn-sm" type="button" data-rv-send="${esc(k.id)}" data-rv-label="${esc(k.periodLabel)}">Gửi</button>` : ''}` : uiTag('Đã gửi');
    return `<tr><td><b>${esc(k.periodLabel)}</b></td><td>${esc(uiDate(k.dueAt))}</td><td>${uiTag(k.status === 'open' ? 'Đang mở' : 'Đã đóng')}</td>
      <td class="num">${fmtInt(k.itemCount)}</td><td class="num">${esc(rvPct(k))}</td><td>${send}</td>
      <td><button class="btn btn-ghost btn-sm" type="button" data-rv-goto="${esc(k.id)}">Xem email</button></td></tr>`;
  }).join('');
  return `<div class="sp-h">Kỳ ${esc(d.periodLabel)} theo đợt — ${open ? 'đang mở' : 'đã đóng'}</div>
    ${admin && open ? '<div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-rv-close>Đóng kỳ</button></div>' : ''}
    <p class="criteria-status" id="rvMsg" role="status"></p>
    <div id="rvbErr"></div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Các đợt"><table class="data-table">
      <thead><tr><th>Đợt</th><th>Hạn</th><th>Trạng thái</th><th class="num">VM</th><th class="num">Phản hồi</th><th>Email</th><th></th></tr></thead>
      <tbody>${rows || uiEmptyRow(7, 'Chưa có đợt nào.')}</tbody></table></div>
    ${open && admin ? rvBatchBoxHtml() : ''}`;
}

function rvBatchRowsHtml() {
  const f = rvState.pickOwner;
  return (rvState.cands?.items || []).filter(x => !f || x.ownerEmail === f).map(x => `<tr class="${x.batch ? 'is-used' : ''}">
    <td class="dc-pick"><input type="checkbox" data-rv-pick="${esc(x.id)}" aria-label="Chọn ${esc(x.code)}"${x.batch ? ' disabled' : ''}${rvState.pick.has(x.id) ? ' checked' : ''}></td>
    <td>${esc(x.code)} — ${esc(x.name)}</td><td class="mono">${esc(x.ownerEmail)}</td><td class="num">${fmtInt(x.vmCount)}</td>
    <td>${x.batch ? `Đợt ${esc(x.batch.split('/').pop())}` : '—'}</td></tr>`).join('') || uiEmptyRow(5, 'Không có hệ thống nào.');
}

function rvBatchTotalHtml() {
  const sel = (rvState.cands?.items || []).filter(x => rvState.pick.has(x.id));
  return `Đã chọn ${fmtInt(sel.length)} hệ thống · ${fmtInt(sel.reduce((n, x) => n + x.vmCount, 0))} VM`;
}

function rvBatchBoxHtml() {
  const owners = [...new Set((rvState.cands?.items || []).map(x => x.ownerEmail))].sort();
  return `<div class="sp-h">Tạo đợt</div>
    <div class="form-grid-aligned dc-form">
      <label class="field"><span>Lọc theo owner</span><select id="rvbOwner"><option value="">Tất cả owner</option>${owners.map(o => `<option value="${esc(o)}">${esc(o)}</option>`).join('')}</select></label>
      <label class="field"><span>Hạn của đợt</span><input id="rvbDue" data-date min="${rvDateIso(RV_MIN_BATCH_DAYS)}" max="${rvDateIso(120)}" value="${rvDateIso(RV_DEFAULT_BATCH_DAYS)}"></label>
    </div>
    <div class="table-scroll rv-pick" role="region" tabindex="0" aria-label="Hệ thống chọn vào đợt"><table class="data-table">
      <thead><tr><th class="dc-pick"><input type="checkbox" id="rvbAll" aria-label="Chọn tất cả đang hiện"></th><th>Hệ thống</th><th>Owner</th><th class="num">VM</th><th>Đợt</th></tr></thead>
      <tbody id="rvbRows">${rvBatchRowsHtml()}</tbody></table></div>
    <div class="panel-toolbar"><span class="muted-sub" id="rvbTotal" role="status">${rvBatchTotalHtml()}</span>
      <button class="btn btn-primary btn-sm" type="button" data-rv-batch><i data-lucide="plus"></i>Tạo đợt</button></div>
    <p class="muted-sub dc-form-help">Hạn tối thiểu ${RV_MIN_BATCH_DAYS} ngày kể từ hôm nay. Danh sách VM, owner và tín hiệu chốt tại lúc tạo đợt; mỗi đợt gửi email riêng.</p>`;
}

function rvBind() {
  const mount = $('#reviewSettingsMount');
  mount.onclick = async (e) => {
    const row = e.target.closest('[data-rv-id]');
    if (row && !e.target.closest('button, a')) { rvState.sel = Number(row.dataset.rvId); renderReviewSettings(); return; }
    const b = e.target.closest('button');
    if (!b) return;
    if ('rvOpen' in b.dataset) { rvOpenDialog(); return; }
    if (b.dataset.rvGoto) { rvState.sel = Number(b.dataset.rvGoto); renderReviewSettings(); return; }
    if ('rvBatch' in b.dataset) { rvCreateBatch(b); return; }
    if ('rvClose' in b.dataset) {
      if (!await uiConfirm(`Đóng kỳ ${rvState.detail.periodLabel}? Hệ thống chưa vào đợt được ghi nhận là chưa rà soát; không mở lại được.`, { okLabel: 'Đóng kỳ' })) return;
      b.disabled = true;
      try { await api.ownerReviews.close(rvState.sel); await renderReviewSettings(); }
      catch (err) { $('#rvbErr').innerHTML = rvErr(err.message, 'Không đóng được kỳ'); b.disabled = false; }
      return;
    }
    if (b.dataset.rvPreview) { rvPreview(Number(b.dataset.rvPreview)); return; }
    if (b.dataset.rvDl) {
      const c = rvState.detail;
      ({ pdf: api.ownerReviews.reportPdf, xlsx: api.ownerReviews.reportXlsx })[b.dataset.rvDl].download(c.id, {}, `ICO_Ra_soat_owner_${c.periodLabel.replace('/', '-')}.${b.dataset.rvDl}`).catch(err => uiFail('Chưa tải được báo cáo rà soát', err));
      return;
    }
    if (b.dataset.rvResolve) {
      try { await api.ownerReviews.resolveItem(b.dataset.rvResolve); await renderReviewSettings(); } catch (err) { uiFail('Chưa đánh dấu được mục rà soát', err); }
      return;
    }
    if ('rvInfra' in b.dataset) {
      const ids = $$('[data-rv-infra-sel]').filter(x => x.checked).map(x => Number(x.dataset.rvInfraSel));
      const dec = $('#rvInfraDec').value;
      if (!ids.length || !dec) { uiAlert('Chọn VM và quyết định trước.'); return; }
      try {
        await api.ownerReviews.infraDecide(rvState.sel, { body: { itemIds: ids, decision: dec, note: $('#rvInfraNote').value.trim() } });
        await renderReviewSettings();
      } catch (err) { uiFail('Chưa lưu được quyết định thay owner', err); }
      return;
    }
    if ('rvSend' in b.dataset) {
      const id = Number(b.dataset.rvSend) || rvState.sel;      // a batch's own button carries its id; the page button sends the open campaign
      const what = b.dataset.rvLabel ? `email rà soát đợt ${b.dataset.rvLabel}` : `${fmtInt(rvState.detail.notices.length)} email rà soát kỳ ${rvState.detail.periodLabel}`;
      if (!await uiConfirm(`Gửi ${what} cho owner? Không thu hồi được sau khi gửi.`, { okLabel: 'Gửi email' })) return;
      b.disabled = true;
      try {
        const r = await api.ownerReviews.send(id);
        await renderReviewSettings();
        uiSetStatus('#rvMsg', r.error ? r.error : `Đã gửi ${fmtInt(r.sent)} email${r.failed ? `, ${fmtInt(r.failed)} lỗi — gửi lại ở vòng đồng bộ kế tiếp` : ''}.`, r.error || r.failed ? 'error' : 'ok');
      } catch (err) { uiSetStatus('#rvMsg', err.message, 'error'); b.disabled = false; }
    }
  };
  mount.onchange = (e) => {
    const t = e.target;
    if (t.id === 'rvbOwner') { rvState.pickOwner = t.value; $('#rvbRows').innerHTML = rvBatchRowsHtml(); $('#rvbAll').checked = false; return; }
    if (t.id === 'rvbAll' || t.dataset.rvPick) {
      if (t.id === 'rvbAll') $$('[data-rv-pick]:not(:disabled)').forEach(x => { x.checked = t.checked; });
      $$('[data-rv-pick]:not(:disabled)').forEach(x => { x.checked ? rvState.pick.add(Number(x.dataset.rvPick)) : rvState.pick.delete(Number(x.dataset.rvPick)); });
      $('#rvbTotal').textContent = rvBatchTotalHtml();
      return;
    }
    if (e.target.id === 'rvInfraAll') $$('[data-rv-infra-sel]').forEach(x => { x.checked = e.target.checked; });
  };
  mount.onkeydown = (e) => {
    const row = e.target.closest('[data-rv-id]');
    if (row && e.target === row && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); rvState.sel = Number(row.dataset.rvId); renderReviewSettings(); }
  };
}

const rvErr = (msg, title) => uiError(msg, null, ' ', title);   // ' ' = no "reload page" button: the form stays usable

async function rvCreateBatch(btn) {
  if (!uiDatesValid(btn.closest('dialog, form, section, .panel'))) return;
  const ids = [...rvState.pick], due = $('#rvbDue').value, box = $('#rvbErr');
  box.innerHTML = '';
  if (!ids.length) { box.innerHTML = rvErr('Chọn ít nhất một hệ thống cho đợt.', 'Chưa chọn hệ thống'); return; }
  btn.disabled = true;
  try {
    const c = await api.ownerReviews.createBatch(rvState.sel, { body: { systemIds: ids, due } });
    await renderReviewSettings();
    uiSetStatus('#rvMsg', `Đã tạo đợt ${c.periodLabel} (${fmtInt(c.itemCount)} VM).`, 'ok');
  } catch (err) { box.innerHTML = rvErr(err.message, 'Không tạo được đợt'); btn.disabled = false; }
}

/* The default name in "Mở kỳ ngay": the current period, else the first one after it that is not open yet. */
function rvNextFree(L) {
  const used = new Set(L.items.flatMap(c => [c, ...(c.children || [])]).map(c => c.periodLabel));
  const m = /^(\d{4})-([HP])(\d+)$/.exec(L.nextLabel);
  let label = L.nextLabel, year = m && Number(m[1]), n = m && Number(m[3]);
  while (m && used.has(label)) {
    if (++n > L.startMonths.length) { n = 1; year++; }
    label = `${year}-${m[2]}${n}`;
  }
  return label;
}

function rvOpenDialog() {
  uiPanelDialog('Mở kỳ rà soát', `
    <div class="form-grid-aligned dc-form">
      <label class="field"><span>Tên kỳ</span><input id="rvoLabel" maxlength="${rvState.list.batchedDefault ? 12 : 16}" value="${esc(rvNextFree(rvState.list))}"></label>
      <label class="field"><span>Hạn xác nhận (ngày)</span><input id="rvoDue" type="number" min="1" max="120" value="21"></label>
    </div>
    <label class="infra-check"><input type="checkbox" id="rvoDry" checked> Chạy thử: lập email để xem trước, chưa gửi</label>
    <label class="infra-check"><input type="checkbox" id="rvoBatched"${rvState.list.batchedDefault ? ' checked' : ''}> Gửi theo đợt: chọn hệ thống cho từng đợt</label>
    <p class="muted-sub dc-form-help">Mỗi kỳ chỉ mở được một lần. Danh sách VM, owner và tín hiệu (tắt / không hoạt động lâu, chưa backup, snapshot cũ) chốt tại lúc mở; kỳ theo đợt chốt khi tạo từng đợt và chưa gửi email nào.</p>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="button" id="rvoSave">Mở kỳ</button>`);
  const lab = $('#rvoLabel');
  const fitLabel = () => { lab.maxLength = $('#rvoBatched').checked ? 12 : 16; lab.value = lab.value.replace(/\//g, '').slice(0, lab.maxLength); };
  lab.oninput = fitLabel;
  $('#rvoBatched').onchange = fitLabel;
  $('#rvoSave').onclick = async () => {
    $('#rvoSave').disabled = true;
    try {
      const c = await api.ownerReviews.openNow({ body: { periodLabel: $('#rvoLabel').value.trim(),
        dueDays: Number($('#rvoDue').value || 21), dryRun: $('#rvoDry').checked, batched: $('#rvoBatched').checked } });
      $('#spDialog').close();
      rvState.sel = c.id;
      await renderReviewSettings();
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); $('#rvoSave').disabled = false; }
  };
}

async function rvPreview(nid) {
  let n;
  try { n = await api.ownerReviews.notice(rvState.sel, nid); } catch (err) { uiFail('Chưa mở được bản xem trước email', err, () => rvPreview(nid)); return; }
  // The e-mail is ICO-generated HTML with every value escaped; it is still shown in a sandboxed frame (no script, no same-origin).
  uiPanelDialog('Xem trước email', `
    <dl class="sp-dl"><div class="sp-dl-item"><dt>Người nhận</dt><dd class="mono">${esc(n.recipient)}</dd></div>
      <div class="sp-dl-item"><dt>Tiêu đề</dt><dd>${esc(n.subject)}</dd></div></dl>
    <iframe class="rv-mail" sandbox="" title="Nội dung email" referrerpolicy="no-referrer"></iframe>`,
  '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
  const f = $('.rv-mail');
  f.srcdoc = n.bodyHtml;
}

/* Results of a period (G3b): response, decisions, reclaimed resources, team decisions, re-assign queue, PDF / Excel. */
function rvResultsHtml(s) {
  if (!s) return '';
  const t = s.totals, r = s.reclaim, closed = s.campaign.status === 'closed';
  const undecided = s.items.filter(i => i.ownerEmail && !i.decision && !i.notBatched);
  const opt = (v, txt) => `<option value="${esc(v)}">${esc(txt)}</option>`;
  const money = r.vndMonthly === null ? 'chưa khai đơn giá (REVIEW_UNIT_COST_*)' : `${uiNumber(r.vndMonthly)} đ/tháng · ${uiNumber(r.vndYearly)} đ/năm`;
  return `<div class="sp-h">Kết quả kỳ ${esc(s.campaign.periodLabel)}</div>
    ${uiKpiStrip([
      { label: 'Tỷ lệ phản hồi', valueHtml: t.responsePct === null ? '—' : `${esc(uiNumber(t.responsePct, 1))}<small>%</small>`, subHtml: `${fmtInt(t.decided)} / ${fmtInt(t.owned)} VM có quyết định` },
      { label: 'Tài nguyên thu hồi', valueHtml: `${esc(uiNumber(r.vcpu))}<small>vCPU</small>`, subHtml: `${esc(uiNumber(r.ramGB))} GB RAM · ${esc(uiNumber(r.diskGB))} GB disk` },
      { label: 'Giá trị thu hồi', valueHtml: r.vndMonthly === null ? '—' : `${esc(uiNumber(r.vndMonthly))}<small>đ/tháng</small>`, subHtml: esc(money) },
    ])}
    <dl class="sp-dl">${s.byDecision.map(x => `<div class="sp-dl-item"><dt>${esc(x.label)}</dt><dd>${fmtInt(x.count)} VM</dd></div>`).join('')}
      <div class="sp-dl-item"><dt>${closed ? 'Chờ team hạ tầng xác nhận' : 'Chưa quyết định'}</dt><dd>${fmtInt(t.undecided)} VM</dd></div>
      ${s.notBatched ? `<div class="sp-dl-item"><dt>Chưa vào đợt</dt><dd>${fmtInt(s.notBatched.systems)} hệ thống, ${fmtInt(s.notBatched.vms)} VM${s.notBatched.newVms ? ` · ${fmtInt(s.notBatched.newVms)} VM mới của hệ thống đã có đợt` : ''}</dd></div>` : ''}
      <div class="sp-dl-item"><dt>Đã leo thang</dt><dd>${fmtInt(t.escalated)} VM</dd></div>
      <div class="sp-dl-item"><dt>Thu hồi đã xác minh</dt><dd>${fmtInt(t.verified)} VM</dd></div></dl>
    <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-rv-dl="pdf"><i data-lucide="file-text"></i>Xuất PDF</button>
      <button class="btn btn-ghost btn-sm" type="button" data-rv-dl="xlsx"><i data-lucide="sheet"></i>Xuất Excel</button></div>
    ${undecided.length ? `<div class="sp-h">${closed ? 'Chờ team hạ tầng xác nhận' : 'VM chưa có quyết định'} (${fmtInt(undecided.length)})</div>
      <div class="form-grid-aligned dc-form">
        <label class="field"><span>Quyết định thay owner</span><select id="rvInfraDec">${opt('', '— Chọn —')}${opt('keep', 'Còn dùng')}${opt('not_mine', 'Không xác định được owner')}</select></label>
        <label class="field"><span>Ghi chú</span><input id="rvInfraNote" maxlength="500"></label></div>
      <div class="panel-toolbar"><button class="btn btn-secondary btn-sm" type="button" data-rv-infra>Áp dụng cho các VM đã chọn</button></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="VM chưa có quyết định"><table class="data-table">
        <thead><tr><th class="dc-pick"><input type="checkbox" id="rvInfraAll" aria-label="Chọn tất cả"></th><th>VM</th><th>IP</th><th>Owner</th><th>Tín hiệu</th></tr></thead>
        <tbody>${undecided.slice(0, 500).map(i => `<tr><td class="dc-pick"><input type="checkbox" data-rv-infra-sel="${esc(i.id)}" aria-label="Chọn ${esc(i.vm)}"></td>
          <td>${esc(i.vm)}<span class="muted-sub">${esc(i.systemCode || '—')}</span></td><td class="mono">${esc(i.ip || '—')}</td><td class="mono">${esc(i.ownerEmail)}</td>
          <td>${i.flagged ? esc(i.reasons.join('; ')) : '—'}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
}

function rvQueueHtml(q) {
  if (!q || !q.items.length) return '';
  return `<div class="sp-h">Cần gán lại owner (${fmtInt(q.items.length)})</div>
    <p class="muted-sub">Owner báo chuyển owner / không phải của mình. Gán lại ở Tài sản &amp; Hệ thống → Hệ thống &amp; Owner, rồi bấm Đã gán lại.</p>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Cần gán lại owner"><table class="data-table">
      <thead><tr><th>VM</th><th>IP</th><th>Kỳ</th><th>Owner hiện tại</th><th>Đề xuất</th><th></th></tr></thead>
      <tbody>${q.items.map(i => `<tr><td>${uiEntityLink('vm', i.vm, i.vcenterKey, false)}<span class="muted-sub">${esc(i.systemCode || '—')}</span></td>
        <td class="mono">${esc(i.ip || '—')}</td><td>${esc(i.periodLabel)}</td><td class="mono">${esc(i.ownerEmail || '—')}</td>
        <td>${i.decision === 'transfer' ? `Chuyển cho <span class="mono">${esc(i.transferTo)}</span>` : 'Không phải của tôi'}${i.note ? `<span class="muted-sub">${esc(i.note)}</span>` : ''}</td>
        <td><button class="btn btn-ghost btn-sm" type="button" data-rv-resolve="${esc(i.id)}">Đã gán lại</button></td></tr>`).join('')}</tbody></table></div>`;
}
