/* =========================================================
   Sức khoẻ hạ tầng → Cấu hình (ICO v2 G9a): baseline ESXi / cluster / VM. Data: baseline (baseline/service.report —
   the same numbers as the Excel / PDF and Inbox). Rules: admin; exceptions: "Thao tác" on security (server-checked).
   ========================================================= */
const cfgState = { rule: '', lv: '', q: '', data: null, sel: new Set(), rulesOpen: false };
const CFG_SCOPE = { host: 'Host', cluster: 'Cluster', vm: 'VM' };
/* What to do per rule, in vSphere Client. Guidance only: ICO reads vCenter and changes nothing. */
const CFG_FIX = {
  esxi_ssh: 'Host → Configure → System → Services → SSH: Stop, rồi Edit startup policy chọn “Start and stop manually”. Mở tạm để hỗ trợ thì tắt lại sau khi xong.',
  esxi_shell: 'Host → Configure → System → Services → ESXi Shell: Stop, rồi đặt startup policy “Start and stop manually”.',
  lockdown: 'Host → Configure → System → Security Profile → Lockdown Mode → Edit, chọn Normal. Khai trước Exception Users cho tài khoản còn phải đăng nhập thẳng vào host.',
  ntp: 'Host → Configure → System → Time Configuration: khai NTP server, đặt NTP Daemon “Start and stop with host” rồi Start.',
  syslog: 'Host → Configure → System → Advanced System Settings → Syslog.global.logHost: nhập máy syslog tập trung (vd udp://log.congty.vn:514) và mở rule syslog ở Firewall của host.',
  cluster_ha: 'Cluster → Configure → Services → vSphere Availability → Edit: bật vSphere HA; ở Admission Control chọn một cách giữ chỗ dự phòng, không để Disabled.',
  ha_reserve: 'Cluster → Configure → Services → vSphere Availability → Edit → Admission Control: chọn Cluster resource percentage và để vSphere tự tính, hoặc nâng CPU / RAM lên ít nhất bằng tỷ lệ của host lớn nhất.',
  cluster_drs: 'Cluster → Configure → Services → vSphere DRS → Edit: bật DRS. Mức “Partially automated” là đủ.',
  build_drift: 'Cluster → Updates (vSphere Lifecycle Manager): đưa mọi host về cùng image / baseline, remediate từng host ở maintenance mode.',
  vm_tools: 'VM → Summary → Upgrade VMware Tools (Windows có thể phải khởi động lại). Linux dùng open-vm-tools thì cập nhật bằng trình quản lý gói.',
  vm_hw: 'Cập nhật VMware Tools, chụp snapshot, tắt VM, rồi Actions → Compatibility → Upgrade VM Compatibility. Chọn phiên bản mà host cũ nhất trong cluster còn chạy được; đã nâng thì không hạ lại được.',
  vm_iso: 'VM → Edit Settings → CD/DVD drive: bỏ Connected và Connect At Power On, hoặc chuyển sang Client Device.',
  vm_policy: 'VM → Summary → Storage Policies → Check Compliance để xem đĩa nào lệch, rồi Reapply policy hoặc chuyển đĩa sang datastore đạt policy.',
};
const cfgFixHtml = (rule) => (CFG_FIX[rule] ? `<details class="cfg-fix"><summary>Cách sửa</summary><p>${esc(CFG_FIX[rule])}</p></details>` : '');

async function renderConfigAuditView() {
  const mount = $('#configMount');
  if (!mount) return;
  cfgBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('rule')) cfgState.rule = p.get('rule');
  if (p.has('q')) cfgState.q = p.get('q');
  if (p.has('lv')) cfgState.lv = p.get('lv');
  mount.innerHTML = uiLoading();
  try {
    cfgState.sel.clear();
    cfgState.data = await api.baseline.report();
    cfgRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

function cfgMatch(f) {
  const q = cfgState.q.toLowerCase();
  return (!cfgState.rule || f.rule === cfgState.rule) && (!cfgState.lv || f.level === cfgState.lv)
    && (!q || [f.entity, f.cluster, f.ip, f.code, f.vcenterKey].some(v => String(v || '').toLowerCase().includes(q)));
}

/* A cluster name that repeats across vCenters carries its vCenter. */
function cfgCluster(name, vc) {
  const groups = buildClusterGroups(), i = groups.findIndex(g => g.name === name && g.vcenterKey === vc);
  return i < 0 ? name : clusterLabels(groups)[i];
}
const cfgName = (f) => (f.scope === 'cluster' ? cfgCluster(f.entity, f.vcenterKey) : f.entity);

function cfgEntity(f) {
  const name = f.scope === 'cluster' ? uiEntityLink('cluster', f.entity, f.vcenterKey, false) : uiEntityLink(f.scope, f.entity, f.vcenterKey);
  return `${name}${f.scope === 'vm' ? ` <span class="muted-sub mono sr-inline">${esc(f.ip || '—')}</span>` : ''}<span class="muted-sub">${esc(CFG_SCOPE[f.scope])} · ${esc(f.cluster || '—')} · ${esc(f.vcenterKey)}</span>`;
}

/* Verdict: worst level of the open findings, the rule with the most findings, what to do first. */
function cfgVerdict(d) {
  const s = d.summary, lv = uiLevelStatus(s.byLevel)?.cls || 'ok';
  if (!s.hosts && !s.vms) return uiNote('Chưa đọc được cấu hình — chờ lần đồng bộ vCenter tới.');
  const meta = `${fmtInt(s.hosts)} host · ${fmtInt(s.vms)} VM đã đọc`;
  if (!s.findings) return uiVerdict('ok', meta, 'Không lệch cấu hình nào so với baseline.', [], 'Kết luận cấu hình');
  const by = {};
  d.findings.forEach(f => { by[f.label] = (by[f.label] || 0) + 1; });
  const [top, n] = Object.entries(by).sort((a, b) => b[1] - a[1])[0];
  const worst = d.findings[0];      // the server sorts worst first
  // Same grouping as the Inbox (inbox.config_items): one job per host / cluster deviation, VM deviations per rule and cluster.
  const jobs = new Set(d.findings.map(f => (f.scope === 'vm' ? JSON.stringify([f.vcenterKey, f.cluster || '', f.rule]) : f.code))).size;
  return uiVerdict(lv, meta, `${fmtInt(s.findings)} lệch cấu hình (gộp thành ${fmtInt(jobs)} việc), ${fmtInt(s.byLevel[lv])} ở mức ${uiLevelWord(lv)}; nặng nhất: ${worst.label}, ${cfgName(worst)}.`,
    [`Nhiều nhất: ${top} (${fmtInt(n)} mục).`], 'Kết luận cấu hình',
    `<button class="btn btn-primary btn-sm" type="button" data-cfg-lv="${lv}">Xem ${fmtInt(s.byLevel[lv])} mục ${uiLevelWord(lv)}</button>`);
}

function cfgRender(mount) {
  const d = cfgState.data, s = d.summary, admin = uiCanEdit('security');
  const rows = d.findings.filter(cfgMatch);
  const exc = d.excepted.filter(cfgMatch);
  const findRows = applySort(rows, 'cfg', (f, k) => ({ level: -(UI_LEVEL_RANK[f.level] ?? 9), rule: f.label, object: String(f.entity).toLowerCase() })[k]).slice(0, 500).map(f => `<tr>${admin ? `<td class="cfg-pick"><input type="checkbox" data-cfg-sel="${esc(f.code)}"${cfgState.sel.has(f.code) ? ' checked' : ''} aria-label="Chọn ${esc(`${f.code} · ${f.entity}`)}"></td>` : ''}
      <td data-label="Mức">${uiLevelPill(f.level)}<span class="muted-sub mono">${esc(f.code)}</span></td>
      <td class="wrap" data-label="Quy tắc">${esc(f.label)}<span class="muted-sub">Hiện tại: ${esc(f.detail)}</span>${cfgFixHtml(f.rule)}</td><td class="wrap" data-label="Đối tượng">${cfgEntity(f)}</td>
      ${admin ? `<td class="stack-actions"><button class="btn btn-ghost btn-sm" type="button" data-cfg-exc="${esc(f.code)}">Chấp nhận có hạn</button></td>` : ''}</tr>`).join('');
  const excRows = exc.map(f => `<tr><td data-label="Mã">${uiTag('ngoại lệ')}<span class="muted-sub mono">${esc(f.code)}</span></td><td class="wrap" data-label="Quy tắc">${esc(f.label)}</td><td class="wrap" data-label="Đối tượng">${cfgEntity(f)}</td>
      <td class="wrap" data-label="Lý do">${esc(f.exception.reason)}<span class="muted-sub">đến ${esc(f.exception.until.split('-').reverse().join('/'))}</span></td>
      <td class="stack-actions">${admin ? `<button class="btn btn-ghost btn-sm" type="button" data-cfg-unexc="${esc(f.exception.id)}">Bỏ ngoại lệ</button>` : ''}</td></tr>`).join('');
  const ruleRows = d.rules.map(r => `<tr><td class="wrap">${esc(r.label)}<span class="muted-sub">${esc(r.scopeLabel)}</span>${cfgFixHtml(r.rule)}</td>
      <td data-label="Bật">${uiIsAdmin() ? `<label class="finding-filter-item"><input type="checkbox" data-cfg-rule="${esc(r.rule)}" data-k="enabled"${r.enabled ? ' checked' : ''}><span>Bật</span></label>` : (r.enabled ? 'Bật' : 'Tắt')}</td>
      <td data-label="Mức">${uiIsAdmin() ? `<select data-commit data-cfg-rule="${esc(r.rule)}" data-k="level" aria-label="Mức của ${esc(r.label)}">${['warn', 'bad', 'crit'].map(l => `<option value="${l}"${l === r.level ? ' selected' : ''}>${esc(UI_LEVELS[l][1])}</option>`).join('')}</select>` : uiLevelPill(r.level)}</td>
      <td data-label="Tham số">${r.paramLabel ? (uiIsAdmin() ? `<input data-cfg-rule="${esc(r.rule)}" data-k="param" value="${esc(r.param ?? '')}" inputmode="numeric" aria-label="${esc(r.paramLabel)}">` : esc(r.param)) : '—'}</td>
      <td class="num" data-label="Đã kiểm">${uiNumber(r.checked)}</td><td class="num" data-label="Lệch">${uiNumber(r.findings)}</td><td class="num" data-label="Ngoại lệ">${uiNumber(r.excepted)}</td></tr>`).join('');
  mount.innerHTML = `${cfgVerdict(d)}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lệch cấu hình${uiInfo('So cấu hình đọc từ vCenter (chỉ đọc) với baseline: SSH / ESXi Shell, lockdown, NTP, syslog, HA / DRS, build trong cluster, VMware Tools, phiên bản phần cứng VM, ISO đang gắn, storage policy. Mục không đọc được không tính là lệch. Đánh dấu nhiều dòng cùng một quy tắc để chấp nhận một lần.', 'Lệch cấu hình')}</div>
      </div></div>
      <div class="ui-listbar"><label class="field"><span>Tìm</span><input type="search" data-cfg-filter="q" value="${esc(cfgState.q)}" maxlength="120" placeholder="host, VM, IP, cluster, mã"></label>
      ${uiPhoneFold(`<label class="field"><span>Mức</span><select data-cfg-filter="lv">${uiOption('', 'Mọi mức', cfgState.lv)}${['crit', 'bad', 'warn'].map(l => uiOption(l, uiLevelText(l), cfgState.lv)).join('')}</select></label>
      <label class="field"><span>Quy tắc</span><select data-cfg-filter="rule">${uiOption('', 'Mọi quy tắc', cfgState.rule)}${d.rules.map(r => uiOption(r.rule, r.label, cfgState.rule)).join('')}</select></label>
      ${uiMoreMenu([{ attr: 'data-cfg-dl="pdf"', label: 'Báo cáo baseline (PDF)' }, { attr: 'data-cfg-dl="xlsx"', label: 'Báo cáo baseline (Excel)' },
        rows.length && { attr: 'data-cfg-list', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}`, { active: (cfgState.rule ? 1 : 0) + (cfgState.lv ? 1 : 0) })}</div>
      ${uiFilterLine([cfgState.q && `“${cfgState.q}”`, cfgState.lv && uiLevelText(cfgState.lv), cfgState.rule && d.rules.find(r => r.rule === cfgState.rule)?.label], 'data-cfg-clear')}
      ${admin ? `<div class="dc-bulk bulk-bar" data-cfg-bulk role="status"></div>
      ${rows.length ? '<label class="infra-check sel-all-ph"><input type="checkbox" data-cfg-all> Chọn mọi dòng đang hiện</label>' : ''}` : ''}
      <div class="table-scroll"><table class="data-table table-stack table-stack-prose cfg-table" id="cfgTable"><thead><tr>${admin ? '<th class="cfg-pick"><input type="checkbox" data-cfg-all aria-label="Chọn mọi dòng đang hiện"></th>' : ''}<th data-key="level">Mức · mã</th><th data-key="rule">Quy tắc (yêu cầu) · hiện tại</th><th data-key="object">Đối tượng</th>${admin ? '<th><span class="sr-only">Hành động</span></th>' : ''}</tr></thead>
        <tbody>${findRows || uiNoMatchRow(admin ? 5 : 3, d.findings.length, 'data-cfg-clear', 'lệch cấu hình', 'Không có lệch cấu hình.')}</tbody></table></div>
      ${rows.length > 500 ? `<p class="muted-sub">Hiện 500 / ${uiNumber(rows.length)} dòng. Lọc thêm hoặc xuất Excel.</p>` : ''}
      ${d.spbmNote ? `<p class="muted-sub">${esc(d.spbmNote)}</p>` : ''}
      ${uiKpiStrip([{ label: 'Theo dõi', value: uiNumber(s.byLevel.warn) },
        { label: 'Ngoại lệ còn hạn', value: uiNumber(s.excepted), tip: 'Lệch đã được admin chấp nhận có thời hạn: không tính vào số lệch và mức trạng thái cho tới khi ngoại lệ hết hạn.' }])}</section>
    ${excRows ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Lệch đã chấp nhận</div>
      <div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Mã</th><th>Quy tắc</th><th>Đối tượng</th><th>Lý do</th><th data-nosort><span class="sr-only">Hành động</span></th></tr></thead><tbody>${excRows}</tbody></table></div></section>` : ''}
    ${uiIsAdmin() ? `<details class="panel"><summary class="panel-title">Quy tắc (quản trị)</summary>
      <p class="panel-sub">Đổi bật / tắt, mức hoặc tham số thì lưu ngay; Inbox cập nhật ở lần làm mới tiếp theo.</p>
      <div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>Quy tắc</th><th>Bật</th><th>Mức</th><th>Tham số</th><th class="num">Đã kiểm</th><th class="num">Lệch</th><th class="num">Ngoại lệ</th></tr></thead>
        <tbody>${ruleRows}</tbody></table></div><p class="src-result" data-cfg-rulemsg role="status"></p></details>` : ''}`;
  if (cfgState.rulesOpen) mount.querySelector('details.panel')?.setAttribute('open', '');
  mount.querySelector('details.panel')?.addEventListener('toggle', (e) => { cfgState.rulesOpen = e.target.open; });
  cfgBulkBar(mount);
  uiSetHashParams({ q: cfgState.q, rule: cfgState.rule, lv: cfgState.lv });      // "Lưu bộ lọc" reads the URL, also after coming back through the menu
  bindSortableHeaders('cfgTable', 'cfg', () => cfgRender(mount));
  highlightSortHeaders('cfgTable', 'cfg');
  uiPhoneRows(mount.querySelector('.cfg-table'), 10);
  refreshIcons();
}

/* The accept button of the ticked rows: one exception dialog, only for findings of one rule. */
const cfgPicked = () => cfgState.data.findings.filter(f => cfgState.sel.has(f.code) && cfgMatch(f));
function cfgBulkBar(mount) {
  const bar = mount.querySelector('[data-cfg-bulk]');
  if (!bar) return;
  const list = cfgPicked();
  bar.classList.toggle('active', !!list.length);
  bar.hidden = !list.length;
  bar.innerHTML = !list.length ? ''
    :`<span><b>${fmtInt(list.length)}</b> lệch đã chọn</span><button class="btn btn-primary btn-sm" type="button" data-cfg-exc-sel>Chấp nhận ${fmtInt(list.length)} mục có hạn</button>
      <button class="btn btn-ghost btn-sm" type="button" data-cfg-desel>Bỏ chọn</button>`;
}

function cfgExport(btn) {
  const rule = cfgState.data.rules.find(r => r.rule === cfgState.rule);
  return uiExportList({ btn, filename: 'ICO_Lech_cau_hinh', title: 'Lệch cấu hình',
    cols: [['level', 'Mức'], ['code', 'Mã'], ['label', 'Quy tắc'], ['entity', 'Đối tượng'], ['scope', 'Loại'], ['ip', 'IP'], ['cluster', 'Cluster'], ['vcenter', 'vCenter'], ['detail', 'Hiện tại']],
    rows: cfgState.data.findings.filter(cfgMatch).map(f => ({ level: uiLevelText(f.level), code: f.code, label: f.label, entity: f.entity, scope: CFG_SCOPE[f.scope],
      ip: f.scope === 'vm' ? f.ip || '' : '', cluster: f.cluster || '', vcenter: f.vcenterKey, detail: f.detail })),
    notes: [['Quy tắc', rule ? rule.label : ''], ['Tìm', cfgState.q], ['Chưa gồm', 'Lệch đã chấp nhận (ngoại lệ còn hạn)']] });
}

async function cfgPutRule(rule, body) {
  cfgState.data = await api.baseline.saveRule(rule, { body });
  cfgRender($('#configMount'));
}

async function cfgSaveRule(rule) {
  const r = cfgState.data.rules.find(x => x.rule === rule);
  const val = (k) => { const el = document.querySelector(`[data-cfg-rule="${CSS.escape(rule)}"][data-k="${k}"]`); return el ? (el.type === 'checkbox' ? el.checked : el.value) : r[k]; };
  const body = { enabled: val('enabled'), level: val('level'), param: val('param') };
  if (r.enabled && !body.enabled) { document.querySelector(`[data-cfg-rule="${CSS.escape(rule)}"][data-k="enabled"]`).checked = true; cfgTurnOff(r, body); return; }
  await cfgPutRule(rule, body);
  uiReturnFocus(`[data-cfg-rule="${CSS.escape(rule)}"]`);
  uiToast(body.enabled && !r.enabled ? `Đã bật quy tắc ${r.label}.` : `Đã đổi mức / tham số quy tắc ${r.label}.`);
}

/* Turning a control off hides its open findings: say how many, ask why (audit log), offer to turn it back on. */
function cfgTurnOff(r, body) {
  const n = r.findings;
  uiPanelDialog('Tắt quy tắc', `<form id="cfgOffForm" novalidate><p>Tắt <b>${esc(r.label)}</b> sẽ ẩn <b>${fmtInt(n)} lệch đang mở</b> khỏi danh sách, Inbox và báo cáo.</p>
    <label class="field"><span>Lý do</span><input id="cfgOffReason" data-field="reason" maxlength="500" required placeholder="Ghi vào nhật ký kiểm toán"></label></form>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="cfgOffSave">Tắt quy tắc, ẩn ${fmtInt(n)} lệch</button>`);
  const form = $('#cfgOffForm');
  const save = async () => {
    const why = $('#cfgOffReason');
    why.setCustomValidity(why.value && !why.value.trim() ? 'Nhập lý do.' : '');
    if (!uiFormValid(form)) return;
    $('#cfgOffSave').disabled = true;
    try {
      await cfgPutRule(r.rule, { ...body, enabled: false, reason: why.value.trim() });
      $('#spDialog').close();
      uiReturnFocus(`[data-cfg-rule="${CSS.escape(r.rule)}"]`);
      uiToast(`Đã tắt quy tắc ${r.label}, ẩn ${fmtInt(n)} lệch.`, { undo: () => cfgPutRule(r.rule, { ...body, enabled: true }) });
    } catch (err) { $('#cfgOffSave').disabled = false; if (!uiFieldError(form, err)) uiSetStatus($('#spDialogMsg'), err.message, 'error'); }
  };
  $('#cfgOffSave').onclick = save;
  form.onsubmit = (e) => { e.preventDefault(); save(); };
  form.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); save(); } };
}

function cfgException(list) {
  const f = list[0], many = list.length > 1, rules = [...new Set(list.map(x => x.label))];
  const d = new Date(); d.setMonth(d.getMonth() + 3);
  const body = `<form id="cfgExcForm" novalidate>
    <p>${esc(rules.join(', '))}: ${many ? `<b>${fmtInt(list.length)} đối tượng</b>: ${esc(list.slice(0, 5).map(cfgName).join(', '))}${list.length > 5 ? ` và ${fmtInt(list.length - 5)} nữa` : ''}` : `<b>${esc(cfgName(f))}</b> <span class="muted-sub mono">${esc(f.code)}</span>`}</p>
    ${rules.length === 1 ? cfgFixHtml(f.rule) : '<p class="muted-sub">Một lý do và một hạn cho mọi mục đã chọn.</p>'}
    <div class="form-grid-aligned">${many ? '' : `<label class="field"><span>Áp dụng cho</span><select id="cfgExcScope"><option value="${esc(f.scope)}">${esc(CFG_SCOPE[f.scope])} ${esc(cfgName(f))}</option>
      ${f.scope !== 'cluster' && f.cluster ? `<option value="cluster">Cả cluster ${esc(cfgCluster(f.cluster, f.vcenterKey))}</option>` : ''}</select></label>`}
      <label class="field"><span>Đến ngày</span><input data-date id="cfgExcUntil" data-field="until" required min="${uiTodayVn(1)}" max="${uiTodayVn(365)}" data-min-msg="Hạn từ ngày mai tới tối đa 1 năm." value="${d.toISOString().slice(0, 10)}"></label></div>
    <label class="field"><span>Lý do</span><input id="cfgExcReason" data-field="reason" maxlength="500" required placeholder="VD: vendor cần SSH để hỗ trợ, ticket #…"></label></form>`;
  uiPanelDialog('Chấp nhận lệch có hạn', body, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="cfgExcSave">Lưu ngoại lệ</button>`);
  const form = $('#cfgExcForm');
  const save = async () => {
    const why = $('#cfgExcReason');
    why.setCustomValidity(why.value && !why.value.trim() ? 'Nhập lý do.' : '');
    if (!uiFormValid(form) || !uiDatesValid(form)) return;
    $('#cfgExcSave').disabled = true;
    const scope = many ? null : $('#cfgExcScope').value, made = [];
    const ids = (d) => new Set(d.exceptions.map(e => e.id));
    let failed = 0, error = null, before = ids(await api.baseline.report().catch(() => cfgState.data));
    for (const x of list) {      // one call per finding: the API adds one exception at a time
      const sc = scope || x.scope;
      try {
        cfgState.data = await api.baseline.addException({ body: { rule: x.rule, scope: sc, vcenterKey: x.vcenterKey, entity: sc === 'cluster' ? x.cluster : x.entity,
          reason: why.value.trim(), until: $('#cfgExcUntil').value } });
        const now = ids(cfgState.data);
        made.push(...[...now].filter(id => !before.has(id)));
        before = now;
      } catch (err) { failed++; error = err; }
    }
    const done = list.length - failed;
    if (!done && error) {
      $('#cfgExcSave').disabled = false;
      if (!uiFieldError(form, error)) { uiSetStatus($('#spDialogMsg'), error.message, 'error'); $('#cfgExcSave').focus(); }
      return;
    }
    const at = [...document.querySelectorAll('[data-cfg-exc]')].findIndex(b => b.dataset.cfgExc === f.code);
    $('#spDialog').close();
    cfgState.sel.clear();
    cfgRender($('#configMount'));
    const next = document.querySelectorAll('[data-cfg-exc]');      // focus the row that took the accepted one's place
    next[Math.min(Math.max(at, 0), next.length - 1)]?.focus();
    uiToast(`Đã chấp nhận ${many ? `${fmtInt(done)} lệch${rules.length === 1 ? ` “${f.label}”` : ''}` : `lệch ${f.code} của ${cfgName(f)}`}${failed ? `, ${fmtInt(failed)} mục lỗi: ${error.message}` : ''}.`, { undo: made.length === done && (async () => {      // an exception that was there before was overwritten: not undoable
      for (const id of made) cfgState.data = await api.baseline.deleteException(id);
      cfgRender($('#configMount'));
    }) });
  };
  $('#cfgExcSave').onclick = save;
  form.onsubmit = (e) => { e.preventDefault(); save(); };
  form.onkeydown = (e) => { if (e.key === 'Enter' && e.target.matches('input')) { e.preventDefault(); save(); } };
}

function cfgBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    const f = e.target.closest('[data-cfg-filter="q"]');
    if (f) { cfgState.q = f.value.trim(); uiSetHashParams({ q: cfgState.q }); clearTimeout(cfgBind.t); cfgBind.t = setTimeout(() => cfgRender(mount), 250); }
  });
  mount.addEventListener('change', async (e) => {
    const f = e.target.closest('select[data-cfg-filter]');
    if (f) { cfgState[f.dataset.cfgFilter] = f.value; cfgRender(mount); return; }
    const r = e.target.closest('[data-cfg-rule]');
    if (r) { try { await cfgSaveRule(r.dataset.cfgRule); } catch (err) { cfgRender(mount); uiSetStatus(mount.querySelector('[data-cfg-rulemsg]'), err.message, 'error'); } return; }
    const one = e.target.closest('[data-cfg-sel]');
    if (one) { if (one.checked) cfgState.sel.add(one.dataset.cfgSel); else cfgState.sel.delete(one.dataset.cfgSel); cfgBulkBar(mount); return; }
    const all = e.target.closest('[data-cfg-all]');
    if (all) {
      mount.querySelectorAll('[data-cfg-sel]').forEach(c => { c.checked = all.checked; if (all.checked) cfgState.sel.add(c.dataset.cfgSel); else cfgState.sel.delete(c.dataset.cfgSel); });
      cfgBulkBar(mount);
    }
  });
  mount.addEventListener('click', async (e) => {
    if (e.target.closest('[data-cfg-clear]')) { cfgState.q = cfgState.rule = cfgState.lv = ''; cfgRender(mount); return; }
    const lvb = e.target.closest('[data-cfg-lv]');
    if (lvb) { Object.assign(cfgState, { q: '', rule: '', lv: lvb.dataset.cfgLv }); cfgRender(mount); uiGoTo(mount.querySelector('#cfgTable'), 'start', mount.querySelector('[data-cfg-filter="lv"]')); return; }
    if (e.target.closest('[data-cfg-exc-sel]')) { cfgException(cfgPicked()); return; }
    if (e.target.closest('[data-cfg-desel]')) { cfgState.sel.clear(); cfgRender(mount); return; }
    const lst = e.target.closest('[data-cfg-list]');
    if (lst) { cfgExport(lst); return; }
    const dl = e.target.closest('[data-cfg-dl]');
    if (dl) { ({ pdf: api.baseline.reportPdf, xlsx: api.baseline.reportXlsx })[dl.dataset.cfgDl].download(undefined, `ICO_Baseline_cau_hinh.${dl.dataset.cfgDl}`); return; }
    const x = e.target.closest('[data-cfg-exc]');
    const u = e.target.closest('[data-cfg-unexc]');
    try {
      if (x) cfgException(cfgState.data.findings.filter(f => f.code === x.dataset.cfgExc));
      if (u && await uiConfirm('Bỏ ngoại lệ này? Lệch sẽ hiện lại trong danh sách và Inbox.', { okLabel: 'Bỏ ngoại lệ' })) {
        cfgState.data = await api.baseline.deleteException(u.dataset.cfgUnexc);
        cfgRender(mount);
        uiToast('Đã bỏ ngoại lệ, lệch hiện lại trong danh sách.');
      }
    } catch (err) { uiFail(u ? 'Chưa bỏ được ngoại lệ' : 'Chưa mở được hộp chấp nhận lệch', err); }
  });
}

/* Entity cards (host / VM): the object's deviations and accepted ones. */
function enConfigHtml(list) {
  if (!list || !list.length) return '';
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Cấu hình</div>
      <div class="panel-toolbar"><button class="btn btn-ghost btn-sm" type="button" data-nav-link="infra-config">Lệch cấu hình</button></div></div>
    <ul class="en-links">${list.map(f => `<li>${f.exception ? uiTag('ngoại lệ') : uiLevelPill(f.level)} <b>${f.exception ? 'Chấp nhận lệch' : 'Chưa đạt'}: ${esc(f.label)}</b>${f.scope === 'cluster' ? ` (cluster ${esc(f.entity)})` : ''}
      <span class="muted-sub">Hiện tại: ${esc(f.detail)} · ${esc(f.code)}${f.exception ? ` · chấp nhận đến ${esc(f.exception.until.split('-').reverse().join('/'))}` : ''}</span></li>`).join('')}</ul></section>`;
}
