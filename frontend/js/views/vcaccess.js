/* =========================================================
   Cấu hình & bản vá → Quyền quản trị vCenter (#/security/access, admin).
   Số liệu từ vcaccess (vcaccess/service.py) — cùng nguồn với PDF / Excel / bằng chứng ISO A.8.2.
   "Chưa kiểm được" / "Chưa đọc được" là trạng thái trung tính, không bao giờ hiện như AN TOÀN.
   ========================================================= */
const vaState = { data: null, vc: '', need: false, q: '', sel: new Set() };
const VA_RULES = { V01: 'Tài khoản ICO có quyền ngoài chỉ-đọc', V02: 'Quyền sửa phân quyền gán thẳng cho tài khoản cá nhân',
  V03: 'Quyền chưa xác nhận hoặc xác nhận quá 183 ngày', V04: 'Tài khoản vsphere.local có quyền quản trị nền tảng' };
const VA_TIER = { A: 'Bậc A', B: 'Bậc B' };
const VA_TIER_TIP = { A: 'Quản trị nền tảng: sửa phân quyền, extension, chứng chỉ, cài đặt chung…', B: 'Tác động VM / dữ liệu' };
const VA_FILES = '<button class="btn btn-secondary btn-sm" type="button" data-va-report="pdf"><i data-lucide="file-text"></i>PDF</button><button class="btn btn-secondary btn-sm" type="button" data-va-report="xlsx"><i data-lucide="sheet"></i>Excel</button>';
const VA_REVIEW_RANK = { pending: 0, expired: 1, confirmed: 2 };

async function renderVcaccessView() {
  const mount = $('#vcaccessMount');
  if (!mount) return;
  vaBind(mount);
  mount.innerHTML = uiLoading();
  try {
    vaState.data = await api.vcaccess.report();
    vaState.sel.clear();
    vaRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

const vaScope = (r) => (r.isRoot ? 'Toàn vCenter' : r.entityPath || r.entityMoid);
const vaRule = (code) => { const k = code.slice(0, 3); return uiTag(k, VA_RULES[k]); };

function vaReviewHtml(r) {
  const rv = r.review;
  if (rv.status === 'pending') return uiTag('Chưa xác nhận');
  const who = `<span class="muted-sub">${esc(rv.reviewedBy || UI_DASH)} · ${uiDateTime(rv.reviewedAt, 'date')}</span>`;
  return `${rv.status === 'expired' ? uiTag('Quá hạn') : uiTag('Đã xác nhận')}${who}`;
}

/* ---------------- per vCenter ---------------- */
function vaIcoHtml(v) {
  if (!v.read) return '';
  const who = `<span class="mono">${esc(v.icoUser || UI_DASH)}</span>`;
  if (v.icoStatus === 'bad') {
    const x = v.icoExtra;
    return `<div>${who} ${uiLevelPill('bad')}</div><div class="muted-sub">Thừa quyền ngoài chỉ-đọc: ${esc(x.slice(0, 8).join(', '))}${x.length > 8 ? esc(` (+${x.length - 8})`) : ''}</div>`;
  }
  if (v.icoStatus === 'ok') return `<div>${who} ${uiLevelPill('ok')}</div><div class="muted-sub">Chỉ có quyền chỉ-đọc</div>`;
  return `<div>${who} ${uiTag('Chưa kiểm được')}</div><div class="muted-sub">${esc(v.icoNote || 'Chưa có kết quả kiểm.')}${v.icoCheckedAt ? esc(` Kiểm lần cuối ${uiDateTime(v.icoCheckedAt)}.`) : ''}</div>`;
}

function vaVcenterHtml(v) {
  const read = v.read ? `<span class="muted-sub">Đọc lúc ${uiDateTime(v.capturedAt)}</span>${v.stale ? ` ${uiTag('Dữ liệu cũ')}` : ''}` : uiTag('Chưa đọc được');
  const c = v.counts;
  return `<article class="va-vc"><div class="va-vc-h"><strong>${esc(v.name)}</strong><span>${read}</span></div>${vaIcoHtml(v)}
    ${v.read ? `<div class="muted-sub">${uiNumber(c.person)} quyền cần rà soát · ${uiNumber(c.tierA)} bậc A · ${uiNumber(c.findings)} phát hiện</div>` : ''}</article>`;
}

/* ---------------- tables ---------------- */
const vaMatch = (r) => (!vaState.vc || r.vcenterKey === vaState.vc) && (!vaState.need || r.findings.length)
  && (!vaState.q || [r.principal, r.roleName, r.entityPath].some(t => String(t || '').toLowerCase().includes(vaState.q)));

const vaStale = (r) => !!vaState.data.vcenters.find(v => v.key === r.vcenterKey)?.stale;   // old data: confirming it would vouch for a state not seen today

function vaPick(r) {
  const stale = vaStale(r);
  return `<td><input type="checkbox" data-va-sel="${r.id}" aria-label="${esc(`Chọn ${r.principal} · ${r.roleName}`)}"${vaState.sel.has(r.id) ? ' checked' : ''}${stale ? ' disabled title="Dữ liệu vCenter đã cũ"' : ''}></td>`;
}

function vaRowsHtml() {
  const val = (r, k) => ({ vc: r.vcenterName || '', principal: r.principal.toLowerCase(), role: r.roleName, tier: r.tier, scope: vaScope(r), propagate: r.propagate ? 1 : 0,
    review: VA_REVIEW_RANK[r.review.status] * 1e13 + (r.review.reviewedAt ? Date.parse(r.review.reviewedAt) : 0), findings: r.findings.length })[k] ?? '';
  return applySort(vaState.data.grants.filter(vaMatch), 'vcaccess', val).map(r => `<tr>${vaPick(r)}
      <td>${esc(r.vcenterName || r.vcenterKey)}</td>
      <td><strong>${esc(r.principal)}</strong> ${uiTag(r.isGroup ? 'group' : 'user')}</td>
      <td>${esc(r.roleName)} ${uiTag(VA_TIER[r.tier], VA_TIER_TIP[r.tier])}${r.sensitive.length
        ? `<details class="va-sens"><summary>${uiNumber(r.sensitive.length)} quyền bậc A</summary><ul>${r.sensitive.map(p => `<li class="mono">${esc(p)}</li>`).join('')}</ul></details>` : ''}</td>
      <td>${esc(vaScope(r))}${r.isRoot ? '' : `<span class="muted-sub">${esc(r.entityType || UI_DASH)}</span>`}</td>
      <td>${r.propagate ? 'Có' : 'Không'}</td><td>${vaReviewHtml(r)}</td>
      <td>${r.findings.map(vaRule).join(' ') || UI_DASH}</td></tr>`).join('') || uiEmptyRow(8, 'Không có quyền nào khớp bộ lọc.');
}

function vaBuiltinHtml(d) {
  if (!d.builtin.length) return '';
  const rows = d.builtin.map(r => `<tr>${vaPick(r)}<td>${esc(r.vcenterName || r.vcenterKey)}</td><td>${esc(r.principal)} ${uiTag(r.isGroup ? 'group' : 'user')}</td>
      <td>${esc(r.roleName)}</td><td>${esc(vaScope(r))}</td><td>${vaReviewHtml(r)}</td></tr>`).join('');
  return `<details class="panel"><summary class="panel-title">Tài khoản hệ thống của vCenter (${uiNumber(d.builtin.length)})</summary>
    <p class="panel-sub">Solution user và group mặc định của vCenter: không xét V02–V04, chỉ cần xác nhận một lần (đổi role hoặc phạm vi thì xác nhận lại).</p>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Tài khoản hệ thống của vCenter"><table class="data-table"><thead><tr><th><span class="sr-only">Chọn</span></th><th>vCenter</th><th>Principal</th><th>Role</th><th>Phạm vi</th><th>Xác nhận</th></tr></thead>
      <tbody>${rows}</tbody></table></div></details>`;
}

function vaDraw() {
  $('#vaBody').innerHTML = vaRowsHtml();
  const n = vaState.sel.size, btn = $('#vaConfirm');
  btn.disabled = !n;
  btn.querySelector('span').textContent = n ? `Xác nhận đã rà soát (${uiNumber(n)})` : 'Xác nhận đã rà soát';
}

function vaRender(mount) {
  const d = vaState.data, s = d.summary;
  const th = (k, t) => `<th data-key="${k}">${t}</th>`;
  mount.innerHTML = `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Quyền quản trị vCenter</div>
      <p class="panel-sub">Ai đang có quyền đặc quyền trên từng vCenter, tài khoản ICO có thừa quyền không và quyền nào chưa được xác nhận trong 6 tháng.
        Chỉ đọc từ vCenter, không sửa quyền.</p></div><div class="panel-toolbar">${VA_FILES}</div></div>
      ${uiNote(d.note)}
      ${uiKpiStrip([{ label: 'Quyền cần rà soát', value: uiNumber(s.grants) }, { label: 'Bậc A', value: uiNumber(s.tierA), sub: 'quản trị nền tảng' },
        { label: 'Chưa xác nhận / quá hạn', value: uiNumber(s.V03) }, { label: 'Gán thẳng quyền sửa phân quyền', value: uiNumber(s.V02) },
        { label: 'Tài khoản ICO thừa quyền', value: uiNumber(s.V01) }])}
      ${d.vcenters.length ? `<div class="va-vcs">${d.vcenters.map(vaVcenterHtml).join('')}</div>` : uiEmpty('Chưa có vCenter VMware nào.')}</section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Quyền cần rà soát</div>
      <div class="panel-toolbar"><button class="btn btn-primary btn-sm" type="button" id="vaConfirm" disabled><i data-lucide="check"></i><span>Xác nhận đã rà soát</span></button></div></div>
      <div class="form-grid-aligned"><label class="field"><span>vCenter</span><select data-va-filter="vc"><option value="">Mọi vCenter</option>${d.vcenters.map(v => `<option value="${esc(v.key)}"${v.key === vaState.vc ? ' selected' : ''}>${esc(v.name)}</option>`).join('')}</select></label>
        <label class="field"><span>Tìm</span><input type="search" data-va-filter="q" value="${esc(vaState.q)}" maxlength="120" placeholder="principal, role, phạm vi"></label>
        <label class="finding-filter-item"><input type="checkbox" data-va-filter="need"${vaState.need ? ' checked' : ''}><span>Chỉ cần xử lý</span></label></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Quyền cần rà soát"><table class="data-table" id="vaTable"><thead><tr>
        <th><input type="checkbox" data-va-all aria-label="Chọn tất cả dòng đang hiện"></th>${th('vc', 'vCenter')}${th('principal', 'Principal')}${th('role', 'Role')}${th('scope', 'Phạm vi')}${th('propagate', 'Lan xuống')}${th('review', 'Xác nhận lần cuối')}${th('findings', 'Phát hiện')}</tr></thead>
        <tbody id="vaBody"></tbody></table></div></section>
    ${vaBuiltinHtml(d)}`;
  bindSortableHeaders('vaTable', 'vcaccess', vaDraw);
  highlightSortHeaders('vaTable', 'vcaccess');
  vaDraw();
  refreshIcons();
}

async function vaConfirm() {
  const rows = [...vaState.data.grants, ...vaState.data.builtin].filter(r => vaState.sel.has(r.id) && !vaStale(r));
  const ids = rows.map(r => r.id);
  if (!ids.length) return;
  const note = await uiPrompt(`Xác nhận đã rà soát ${uiNumber(ids.length)} quyền. Ghi chú (không bắt buộc):`, '', { title: 'Xác nhận đã rà soát', maxLength: 500, okLabel: 'Xác nhận' });
  if (note === null) return;
  try {
    const res = await api.vcaccess.confirm({ body: { items: rows.map(r => ({ id: r.id, grantHash: r.grantHash })), note: note.trim() } });
    await renderVcaccessView();
    if (res.skipped > 0) uiAlert('Một số quyền đã đổi hoặc dữ liệu vCenter đã cũ — tải lại rồi xác nhận lại.');
  } catch (err) { uiAlert(err.message); }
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
    const rep = e.target.closest('[data-va-report]');
    if (!rep) return;
    const fmt = rep.dataset.vaReport;
    ({ pdf: api.vcaccess.reportPdf, xlsx: api.vcaccess.reportXlsx })[fmt].download({}, `ICO_Quyen_quan_tri_vCenter.${fmt}`).catch(err => uiAlert(err.message));
  });
}
