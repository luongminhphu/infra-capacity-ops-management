/* =========================================================
   Bảo mật & tuân thủ → Quyền quản trị vCenter (#/security/access, admin).
   Số liệu từ vcaccess (vcaccess/service.py) — cùng nguồn với PDF / Excel / bằng chứng ISO A.8.2.
   "Chưa kiểm được" / "Chưa đọc được" là trạng thái trung tính, không bao giờ hiện như AN TOÀN.
   ========================================================= */
const vaState = { data: null, vc: '', todo: true, q: '', sel: new Set() };      // todo = only rights not confirmed yet
const VA_TIER = { A: 'Quản trị nền tảng', B: 'VM, dữ liệu' };
/* Short names of the rules; the long text and the code are the ⓘ. */
const VA_RULE = { V01: 'ICO thừa quyền', V02: 'Gán thẳng cá nhân', V03: 'Chưa xác nhận', V04: 'Tài khoản vsphere.local' };
const VA_ENTITY = { HostSystem: 'Host', ClusterComputeResource: 'Cluster', ComputeResource: 'Host', Datacenter: 'Datacenter', Folder: 'Thư mục', VirtualMachine: 'VM',
  Datastore: 'Datastore', StoragePod: 'Datastore cluster', ResourcePool: 'Resource pool', VirtualApp: 'vApp', Network: 'Network',
  DistributedVirtualSwitch: 'Distributed switch', VmwareDistributedVirtualSwitch: 'Distributed switch', DistributedVirtualPortgroup: 'Port group' };
const VA_TIER_TIP = { A: 'Bậc A, quản trị nền tảng: sửa phân quyền, extension, chứng chỉ, cài đặt chung…', B: 'Bậc B, tác động VM / dữ liệu' };
const VA_REVIEW_RANK = { pending: 0, expired: 1, confirmed: 2 };

async function renderVcaccessView() {
  const mount = $('#vcaccessMount');
  if (!mount) return;
  vaBind(mount);
  const p = uiHashParams();
  if (['vc', 'q', 'all'].some(k => p.has(k))) Object.assign(vaState, { vc: p.get('vc') || '', q: p.get('q') || '', todo: p.get('all') !== '1' });
  mount.innerHTML = uiLoading();
  try {
    vaState.data = await api.vcaccess.report();
    vaState.sel.clear();
    vaRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

const vaScope = (r) => (r.isRoot ? 'Toàn vCenter' : r.entityPath || r.entityMoid);
const vaRule = (code) => { const k = code.slice(0, 3); return uiTag(VA_RULE[k] || k, `${k}: ${vaState.data.rules[k]}`); };
const vaRuleText = (code) => { const k = code.slice(0, 3); return `${k} – ${vaState.data.rules[k] || ''}`; };
const vaShowVc = () => vaState.data.vcenters.length > 1 && !vaState.vc;   // name the vCenter under the principal only when it is ambiguous
const vaVcSub = (r) => (vaShowVc() ? `<span class="muted-sub">${esc(r.vcenterName || r.vcenterKey)}</span>` : '');
/* The last step of the inventory path; the whole path opens under it. */
function vaPath(r) {
  const full = vaScope(r), parts = full.split(' / ');
  return parts.length < 2 ? esc(full) : `<details class="va-path"><summary>${esc(parts.at(-1))}</summary><span class="muted-sub">${esc(full)}</span></details>`;
}
const vaScopeHtml = (r) => `<td class="wrap ph-wide" data-label="Phạm vi">${vaPath(r)}${r.isRoot ? '' : `<span class="muted-sub">${esc(VA_ENTITY[r.entityType] || r.entityType || UI_DASH)}</span>`}${r.propagate ? ` ${uiTag('gồm cả cấp dưới')}` : ''}</td>`;

const vaReviewLabel = (rv) => (rv.status === 'pending' ? 'Chưa xác nhận' : rv.status === 'expired' ? 'Quá hạn' : 'Đã xác nhận');   // table + Excel
function vaReviewHtml(r) {
  const rv = r.review;
  if (rv.status === 'pending') return uiTag(vaReviewLabel(rv));
  const who = `<span class="muted-sub">${esc(rv.reviewedBy || UI_DASH)} · ${uiDateTime(rv.reviewedAt, 'date')}</span>`;
  return `${uiTag(vaReviewLabel(rv))}${who}`;
}

/* ---------------- per vCenter ---------------- */
function vaIcoHtml(v) {
  if (!v.read) return '';
  const who = `<span class="mono">${esc(v.icoUser || UI_DASH)}</span>`;
  if (v.icoStatus === 'bad') {
    return `<div>${who} ${uiLevelPill('bad')}</div><div class="muted-sub">Thừa quyền ngoài chỉ-đọc: ${esc(v.icoExtraText)}</div>`;
  }
  if (v.icoStatus === 'ok') return `<div>${who} ${uiLevelPill('ok')}</div><div class="muted-sub">Chỉ có quyền chỉ-đọc${v.icoAllowedText ? esc(` + ${v.icoAllowedText}`) : ''}</div>`;
  return `<div>${who} ${uiTag('Chưa kiểm được')}</div><div class="muted-sub">${esc(v.icoNote || 'Chưa có kết quả kiểm.')}${v.icoCheckedAt ? esc(` Kiểm lần cuối ${uiDateTime(v.icoCheckedAt)}.`) : ''}</div>`;
}

/* What the latest sync could not read, and what ICO's own read-only lock refused to send. */
function vaReadsHtml(v) {
  if (!v.readFailed) return '';
  const blocked = v.readBlocked.length ? `<div>${uiLevelPill('warn')} Khoá chỉ đọc của ICO đã chặn: <span class="mono">${esc(v.readBlocked.join(', '))}</span></div>` : '';
  return `<div class="muted-sub">${v.readFailed.length ? `Chưa đọc được: ${esc(v.readFailed.join(', '))}` : 'Lần đồng bộ gần nhất không có phần nào báo lỗi'}</div>${blocked}`;
}

function vaVcenterHtml(v) {
  const read = v.read ? `<span class="muted-sub">Đọc lúc ${uiDateTime(v.capturedAt)}</span>${v.stale ? ` ${uiTag('Dữ liệu cũ')}` : ''}` : uiTag('Chưa đọc được');
  const c = v.counts;
  return `<article class="va-vc" data-va-vc="${esc(v.key)}" tabindex="-1"><div class="va-vc-h"><strong>${esc(v.name)}</strong><span>${read}</span></div>${vaIcoHtml(v)}${vaReadsHtml(v)}
    ${v.read ? `<div class="muted-sub">${vaLeft(vaState.data.grants.filter(r => r.vcenterKey === v.key))} chưa xác nhận · ${uiNumber(c.tierA)} quản trị nền tảng · ${uiNumber(c.findings)} phát hiện</div>` : ''}</article>`;
}

/* ---------------- tables ---------------- */
const vaTodo = (rows) => rows.filter(r => r.review.status !== 'confirmed').length;
const vaLeft = (rows) => `Còn ${uiNumber(vaTodo(rows))} / ${uiNumber(rows.length)}`;
const vaMatch = (r) => (!vaState.vc || r.vcenterKey === vaState.vc) && (!vaState.todo || r.review.status !== 'confirmed')
  && (!vaState.q || [r.principal, r.roleName, r.entityPath].some(t => String(t || '').toLowerCase().includes(vaState.q)));

const vaStale = (r) => !!vaState.data.vcenters.find(v => v.key === r.vcenterKey)?.stale;   // old data: confirming it would vouch for a state not seen today

function vaPick(r) {
  if (!uiIsAdmin()) return '<td class="va-pick"></td>';      // confirming a right is the administrator's; an auditor only reads
  const stale = vaStale(r);
  return `<td class="va-pick"><input type="checkbox" data-va-sel="${r.id}" aria-label="${esc(`Chọn ${r.principal} · ${r.roleName}`)}"${vaState.sel.has(r.id) ? ' checked' : ''}${stale ? ' disabled title="Dữ liệu vCenter đã cũ"' : ''}></td>`;
}

const vaRows = () => {
  const val = (r, k) => ({ principal: r.principal.toLowerCase(), role: r.roleName, tier: r.tier, scope: vaScope(r),
    review: VA_REVIEW_RANK[r.review.status] * 1e13 + (r.review.reviewedAt ? Date.parse(r.review.reviewedAt) : 0), findings: r.findings.length })[k] ?? '';
  const rows = vaState.data.grants.filter(vaMatch);
  const heavy = (r) => (r.findings.some(c => c.startsWith('V01')) ? 100 : 0) + r.findings.length;      // heaviest first until a header is picked
  return appState.sort.table.vcaccess ? applySort(rows, 'vcaccess', val) : rows.sort((a, b) => heavy(b) - heavy(a));
};

function vaExport(btn) {
  const d = vaState.data, vc = d.vcenters.find(v => v.key === vaState.vc);
  const cols = [['principal', 'Tài khoản / nhóm'], ['kind', 'Loại'], ['vcenter', 'vCenter'], ['role', 'Role'], ['tier', 'Bậc'], ['sensitive', 'Quyền bậc A'], ['scope', 'Phạm vi'],
    ['review', 'Xác nhận'], ['reviewedBy', 'Người xác nhận'], ['reviewedAt', 'Xác nhận lúc'], ['findings', 'Phát hiện']];
  return uiExportList({ btn, filename: 'ICO_Quyen_quan_tri_vCenter_ra_soat', title: 'Quyền cần rà soát', cols,
    rows: vaRows().map(r => ({ principal: r.principal, kind: r.isGroup ? 'nhóm' : 'người dùng', vcenter: r.vcenterName || r.vcenterKey, role: r.roleName, tier: VA_TIER[r.tier],
      sensitive: r.sensitive.join(', '), scope: vaScope(r), review: vaReviewLabel(r.review), reviewedBy: r.review.reviewedBy || '',
      reviewedAt: uiDateText(r.review.reviewedAt), findings: r.findings.map(vaRuleText).join('; ') })),
    notes: [['vCenter', vc ? vc.name : ''], ['Chỉ chưa xác nhận', vaState.todo && 'Có'], ['Tìm', vaState.q]] });
}

/* The ICO account's extra rights (V01) are not a grant to confirm: they are the first rows, with how to fix them. */
function vaIcoRows() {
  const q = vaState.q;
  return vaState.data.vcenters.filter(v => v.icoStatus === 'bad' && (!vaState.vc || v.key === vaState.vc) && (!q || String(v.icoUser || '').toLowerCase().includes(q)))
    .map(v => `<tr data-va-ico="${esc(v.key)}" tabindex="-1"><td class="va-pick"></td>
      <td data-label="Tài khoản / nhóm"><strong>${esc(v.icoUser || UI_DASH)}</strong> ${uiTag('tài khoản ICO')}${vaVcSub({ vcenterName: v.name })}</td>
      <td class="wrap" data-label="Role" colspan="3">Thừa quyền ngoài chỉ-đọc: <span class="mono">${esc(v.icoExtraText)}</span><span class="muted-sub">Cách sửa: vSphere Client, Administration, Access Control, Roles: sửa role đang gán cho tài khoản này, bỏ quyền thừa, giữ quyền chỉ đọc.</span></td>
      <td data-label="Phát hiện">${uiLevelPill('bad')} ${uiTag(VA_RULE.V01, `V01: ${vaState.data.rules.V01}`)}</td></tr>`).join('');
}

function vaRowsHtml() {
  return vaIcoRows() + (vaRows().map(r => `<tr>${vaPick(r)}
      <td data-label="Tài khoản / nhóm"><strong>${esc(r.principal)}</strong> ${uiTag(r.isGroup ? 'nhóm' : 'người dùng')}${vaVcSub(r)}</td>
      <td data-label="Role">${esc(r.roleName)} ${uiTag(VA_TIER[r.tier], VA_TIER_TIP[r.tier])}${r.sensitive.length
        ? `<details class="va-sens"><summary>${uiNumber(r.sensitive.length)} quyền quản trị nền tảng</summary><ul>${r.sensitive.map(p => `<li class="mono">${esc(p)}</li>`).join('')}</ul></details>` : ''}</td>
      ${vaScopeHtml(r)}<td data-label="Xác nhận">${vaReviewHtml(r)}</td>
      <td data-label="Phát hiện">${r.findings.length ? `${uiLevelPill(r.findings.some(c => c.startsWith('V01')) ? 'bad' : 'warn')} ` : ''}${r.findings.filter(c => !c.startsWith('V03')).map(vaRule).join(' ') || (r.findings.length ? '' : UI_DASH)}</td></tr>`).join('') || (vaState.todo && vaState.data.grants.length && !vaTodo(vaState.data.grants) ? uiEmptyRow(6, 'Mọi quyền cần rà soát đã được xác nhận.')
    : uiNoMatchRow(6, vaState.data.grants.length, 'data-va-clear', 'quyền', 'Chưa đọc được quyền nào.')));
}

function vaBuiltinHtml(d) {
  if (!d.builtin.length) return '';
  const rows = d.builtin.map(r => `<tr>${vaPick(r)}<td data-label="Tài khoản / nhóm">${esc(r.principal)} ${uiTag(r.isGroup ? 'nhóm' : 'người dùng')}${vaVcSub(r)}</td>
      <td data-label="Role">${esc(r.roleName)}</td>${vaScopeHtml(r)}<td data-label="Xác nhận">${vaReviewHtml(r)}</td></tr>`).join('');
  return `<details class="panel"><summary class="panel-title">Tài khoản hệ thống của vCenter (${uiNumber(d.builtin.length)})</summary>
    <p class="panel-sub">Solution user và group mặc định của vCenter: không xét V02–V04, chỉ cần xác nhận một lần (đổi role hoặc phạm vi thì xác nhận lại).</p>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Tài khoản hệ thống của vCenter"><table class="data-table table-stack" data-ui-sort><thead><tr><th data-nosort><span class="sr-only">Chọn</span></th><th>Tài khoản / nhóm</th><th>Role</th><th>Phạm vi</th><th>Xác nhận</th></tr></thead>
      <tbody>${rows}</tbody></table></div></details>`;
}

function vaDraw() {
  $('#vaBody').innerHTML = vaRowsHtml();
  uiSetHashParams({ vc: vaState.vc, q: vaState.q, all: vaState.todo ? '' : '1' });
  const vc = vaState.data.vcenters.find(v => v.key === vaState.vc);
  $('#vaFilterLine').innerHTML = uiFilterLine(vaState.q || vc ? [vaState.q && `“${vaState.q}”`, vc && vc.name, vaState.todo && 'chỉ quyền chưa xác nhận'] : [], 'data-va-clear');      // the default tick box speaks for itself
  const n = vaState.sel.size, btn = $('#vaConfirm');
  btn.hidden = !n;
  btn.disabled = !n;
  btn.querySelector('span').textContent = n ? `Xác nhận đã rà soát (${uiNumber(n)})` : 'Xác nhận đã rà soát';
  $('#vaBulk').classList.toggle('active', n > 0);
  $('#vaBulk [data-va-desel]').hidden = !n;
  $('#vaBulk').hidden = !n;
}

/* Conclusion first: counts per rule from the same findings the table shows. "Not read" never reads as safe. */
function vaVerdict(d) {
  const by = {};
  d.findings.forEach(f => { by[f.rule] = (by[f.rule] || 0) + 1; });
  const counts = Object.entries(by).sort().map(([k, n]) => `${VA_RULE[k] || k}: ${uiNumber(n)}`).join(' · ');      // the long rule text is in the ⓘ
  const points = counts ? [`Theo quy tắc (một quyền có thể dính hai): ${counts}`] : [];
  const unread = d.vcenters.filter(v => !v.read || v.stale || v.icoStatus !== 'ok' && v.icoStatus !== 'bad').length;
  if (unread) points.push(`${uiNumber(unread)} vCenter chưa đọc được, dữ liệu cũ hoặc chưa kiểm được tài khoản ICO.`);
  // One grant can break two rules (gán thẳng + chưa xác nhận): count the grants and the ICO accounts, not the rule hits. V04 carries no level.
  const hits = d.findings.filter(f => f.level);
  const grants = new Set(hits.filter(f => f.stateId !== null).map(f => f.stateId)).size, icos = new Set(hits.filter(f => f.stateId === null).map(f => f.vcenterKey)).size;
  const act = grants + icos;
  const level = by.V01 ? 'bad' : act ? 'warn' : unread || !d.vcenters.length ? 'info' : 'ok';
  const bad = d.findings.find(f => f.rule === 'V01'), vc = bad && d.vcenters.find(v => v.key === bad.vcenterKey);
  const what = [grants && `${uiNumber(grants)} quyền`, icos && `${uiNumber(icos)} tài khoản ICO`].filter(Boolean).join(' và ');
  const sentence = act ? `${what} cần xử lý${bad ? `; làm trước: thu hồi quyền thừa của tài khoản ICO ${bad.principal} ở ${vc?.name || bad.vcenterKey}` : by.V03 ? '; làm trước: xác nhận rà soát các quyền chưa xác nhận' : ''}.`
    : level === 'ok' ? 'Không có phát hiện về quyền quản trị.' : 'Chưa kết luận được về quyền quản trị.';
  const go = bad ? `<button class="btn btn-primary btn-sm" type="button" data-va-go="${esc(bad.vcenterKey)}">Xem quyền thừa ở ${esc(vc?.name || bad.vcenterKey)}</button>`
    : by.V03 ? '<button class="btn btn-primary btn-sm" type="button" data-va-go="">Xem quyền chưa xác nhận</button>' : '';
  return uiVerdict(level, '', sentence, points, 'Kết luận quyền quản trị vCenter', go);
}

function vaRender(mount) {
  const d = vaState.data, s = d.summary;
  const th = (k, t) => `<th data-key="${k}">${t}</th>`;
  mount.innerHTML = `${vaVerdict(d)}<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Quyền cần rà soát${uiInfo((uiIsAdmin() ? 'Đánh dấu dòng để xác nhận đã rà soát. ' : '') + Object.entries(d.rules).map(([k, t]) => `${VA_RULE[k] || k} (${k}): ${t}`).join('. ') + '.', 'Các loại phát hiện')}</div>
      </div>
      ${uiListBar({ qAttr: 'data-va-filter="q"', q: vaState.q, placeholder: 'Tài khoản, role, phạm vi', extra: uiPhoneFold(`<label class="field"><span>vCenter</span><select data-va-filter="vc"><option value="">Mọi vCenter</option>${d.vcenters.map(v => uiOption(v.key, v.name, vaState.vc)).join('')}</select></label>
        <label class="infra-check"><input type="checkbox" data-va-filter="todo"${vaState.todo ? ' checked' : ''}> Chỉ chưa xác nhận</label>
        ${uiMoreMenu([{ attr: 'data-va-report="pdf"', label: 'Quyền quản trị (PDF)' }, { attr: 'data-va-report="xlsx"', label: 'Quyền quản trị (Excel)' },
        { attr: 'data-va-list', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}`, { active: (vaState.vc ? 1 : 0) + (vaState.todo ? 1 : 0) }) })}
      <div id="vaFilterLine"></div>
      ${uiIsAdmin() ? '<label class="infra-check sel-all-ph"><input type="checkbox" data-va-all> Chọn mọi dòng đang hiện</label>' : ''}
      <div class="dc-bulk bulk-bar" id="vaBulk"><button class="btn btn-primary btn-sm" type="button" id="vaConfirm" disabled hidden><i data-lucide="check"></i><span>Xác nhận đã rà soát</span></button>
        <button class="btn btn-ghost btn-sm" type="button" data-va-desel hidden>Bỏ chọn</button></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Quyền cần rà soát"><table class="data-table table-stack ph-grid" id="vaTable"><thead><tr>
        <th>${uiIsAdmin() ? '<input type="checkbox" data-va-all aria-label="Chọn tất cả dòng đang hiện">' : ''}</th>${th('principal', 'Tài khoản / nhóm')}${th('role', 'Role')}${th('scope', 'Phạm vi')}${th('review', 'Xác nhận lần cuối')}${th('findings', 'Phát hiện')}</tr></thead>
        <tbody id="vaBody"></tbody></table></div></section>
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Quyền quản trị vCenter</div>
      <p class="panel-sub">Ai đang có quyền đặc quyền trên từng vCenter, tài khoản ICO có thừa quyền không và quyền nào chưa được xác nhận trong 6 tháng.
        Chỉ đọc từ vCenter, không sửa quyền.</p></div></div>
      ${uiNote(d.note)}
      ${uiKpiStrip([{ label: 'Chưa xác nhận', value: `${uiNumber(vaTodo(d.grants))} / ${uiNumber(d.grants.length)}` },      // the per-rule counts are in the verdict
        { label: 'Quản trị nền tảng', value: uiNumber(s.tierA) }])}
      ${d.vcenters.length ? `<div class="va-vcs">${d.vcenters.map(vaVcenterHtml).join('')}</div>` : uiEmpty('Chưa có vCenter VMware nào.')}</section>
    ${vaBuiltinHtml(d)}`;
  bindSortableHeaders('vaTable', 'vcaccess', vaDraw);
  highlightSortHeaders('vaTable', 'vcaccess');
  vaDraw();
  uiPhoneRows($('#vaTable'), 10);
  refreshIcons();
}

function vaConfirm() {
  const rows = [...vaState.data.grants, ...vaState.data.builtin].filter(r => vaState.sel.has(r.id) && !vaStale(r));
  if (!rows.length) return;
  const names = rows.slice(0, 5).map(r => `${r.principal} (${r.roleName}, ${r.vcenterName || r.vcenterKey})`).join('; ');
  // Own dialog, not uiPrompt: a failed save must leave the typed note on screen.
  uiPanelDialog('Xác nhận đã rà soát', `<p>Xác nhận đã rà soát ${uiNumber(rows.length)} quyền: ${esc(names)}${rows.length > 5 ? ` và ${uiNumber(rows.length - 5)} quyền khác` : ''}.
    Xác nhận được lưu làm bằng chứng kiểm toán, không rút lại được và hết hạn sau 183 ngày.</p>
    <label class="field"><span>Ghi chú</span><input id="vaNote" maxlength="500" placeholder="Không bắt buộc"></label>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="vaNoteSave">Xác nhận, không rút lại được</button>`);
  const save = async () => {
    const btn = $('#vaNoteSave');
    btn.disabled = true;
    try {
      const res = await api.vcaccess.confirm({ body: { items: rows.map(r => ({ id: r.id, grantHash: r.grantHash })), note: $('#vaNote').value.trim() } });
      $('#spDialog').close();
      await renderVcaccessView();
      uiReturnFocus('#vaTable input[data-va-sel]');
      uiToast(`Đã xác nhận rà soát ${rows.length === 1 ? `quyền ${rows[0].roleName} của ${rows[0].principal}` : `${uiNumber(rows.length - res.skipped)} quyền`}.`);
      if (res.skipped > 0) uiAlert('Một số quyền đã đổi hoặc dữ liệu vCenter đã cũ, tải lại rồi xác nhận lại.');
    } catch (err) {
      btn.disabled = false;
      uiSetStatus($('#spDialogMsg'), `Chưa xác nhận được: ${err.message}`, 'error');
      btn.focus();
    }
  };
  $('#vaNoteSave').onclick = save;
  $('#vaNote').onkeydown = (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); save(); } };
}

function vaBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    const f = e.target.closest('[data-va-filter="q"]');
    if (f) { vaState.q = f.value.trim().toLowerCase(); clearTimeout(vaBind.t); vaBind.t = setTimeout(vaDraw, 200); }
  });
  mount.addEventListener('change', (e) => {
    const f = e.target.closest('[data-va-filter]');
    if (f) { vaState[f.dataset.vaFilter] = f.type === 'checkbox' ? f.checked : f.value; vaDraw(); return; }
    const all = e.target.closest('[data-va-all]');
    if (all) {
      vaState.data.grants.filter(r => vaMatch(r) && !vaStale(r)).forEach(r => (all.checked ? vaState.sel.add(r.id) : vaState.sel.delete(r.id)));
      vaDraw();
      return;
    }
    const one = e.target.closest('[data-va-sel]');
    if (one) { const id = Number(one.dataset.vaSel); if (one.checked) vaState.sel.add(id); else vaState.sel.delete(id); vaDraw(); }
  });
  mount.addEventListener('click', (e) => {
    if (e.target.closest('#vaConfirm')) { vaConfirm(); return; }
    if (e.target.closest('[data-va-desel]')) { vaState.sel.clear(); $$('[data-va-sel], [data-va-all]').forEach(x => { x.checked = false; }); vaDraw(); return; }
    const go = e.target.closest('[data-va-go]');
    if (go) {
      if (!go.dataset.vaGo || vaState.q || (vaState.vc && vaState.vc !== go.dataset.vaGo)) { Object.assign(vaState, { todo: true, vc: '', q: '' }); vaRender(mount); }
      const to = go.dataset.vaGo ? mount.querySelector(`[data-va-ico="${CSS.escape(go.dataset.vaGo)}"]`) : mount.querySelector('#vaTable input[data-va-sel]');
      uiGoTo(to);
      return;
    }
    if (e.target.closest('[data-va-clear]')) { Object.assign(vaState, { vc: '', todo: false, q: '' }); vaRender(mount); return; }
    const lst = e.target.closest('[data-va-list]');
    if (lst) { vaExport(lst); return; }
    const rep = e.target.closest('[data-va-report]');
    if (!rep) return;
    const fmt = rep.dataset.vaReport;
    ({ pdf: api.vcaccess.reportPdf, xlsx: api.vcaccess.reportXlsx })[fmt].download({}, `ICO_Quyen_quan_tri_vCenter.${fmt}`).catch(err => uiFail('Chưa tải được báo cáo quyền quản trị', err));
  });
}
