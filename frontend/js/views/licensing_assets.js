/* License tabs 1–2: ESXi & phần cứng, phân loại OS — moved out of licensing.js (audit FE-29). */

/* What on these hosts needs a decision: HA off, or specs that are assumed. No AN TOÀN: this page has no threshold. */
function licHostVerdict(inv) {
  if (!inv.hosts.length) return '';
  const vcs = {};      // cluster name → vCenters having it
  inv.hosts.forEach(h => (vcs[h.cluster || '—'] ||= new Set()).add(h.vcenterKey || 'import'));
  const names = (hosts) => [...new Set(hosts.map(h => { const c = h.cluster || '—'; return vcs[c].size > 1 ? `${h.vcenterKey || 'import'} / ${c}` : c; }))];
  const haOff = names(inv.hosts.filter(h => h.clusterHa === false)), drsOff = names(inv.hosts.filter(h => h.clusterDrs === false));
  const assumed = inv.hosts.filter(h => h.flags?.length);
  const meta = `${szNum(inv.hosts.length)} host`;
  const drsText = !drsOff.length ? '' : drsOff.length === 1 ? `Cluster ${drsOff[0]} đang tắt DRS: VM không tự cân bằng giữa các host.`
    : `${szNum(drsOff.length)} cluster đang tắt DRS: ${drsOff.join(', ')}.`;
  const drs = drsText ? [drsText] : [];
  const go = '<button class="link-btn" type="button" data-lic-action="goto-cluster">Xem trong bảng</button>';
  if (haOff.length) return uiVerdict('warn', meta, `Cluster ${haOff.join(', ')} đang tắt HA: VM không tự khởi động lại khi host lỗi.`, drs, 'Kết luận thông số host', go);
  if (assumed.length) return uiVerdict('warn', meta, `${assumed[0].host} thiếu thông số, đang tính bằng giả định${assumed.length > 1 ? ` cùng ${szNum(assumed.length - 1)} host khác` : ''}.`, drs, 'Kết luận thông số host');
  if (drsText) return uiVerdict('warn', meta, drsText, [], 'Kết luận thông số host', go);
  return uiVerdictBand('info', `<span>${esc(meta)}</span>`, 'Mọi host có đủ thông số để tính license.', '', 'Kết luận thông số host');
}

/* =========================================================
   1. ESXi & phần cứng
   ========================================================= */
function renderLicHardware() {
  const st = licState();
  const inv = st.inv, t = inv.totals;
  const ratio = t.physicalCores > 0 ? (t.vcpuAllocated / t.physicalCores) : NaN;
  const kpis = [
    ['Host', szNum(t.hosts), `${Object.keys(inv.distribution.model).length} model · ${Object.keys(inv.distribution.esxiVersion).length} phiên bản hypervisor`],
    ['CPU socket', szNum(t.sockets), 'Số CPU vật lý — cơ sở mức sàn 16 core/CPU (VMware) và 8 core/CPU (Windows Server)'],
    ['Core vật lý', szNum(t.physicalCores), 'Core vật lý — đơn vị tính license, KHÔNG phải vCPU'],
    ['Luồng logic', szNum(t.logicalThreads), 'Hyper-thread — không dùng để tính license'],
    ['vCPU đã cấp', szNum(t.vcpuAllocated), `Tỷ lệ vCPU : core vật lý = ${isFinite(ratio) ? szNum(ratio, 2) : '—'}`],
    ['VM', szNum(t.vms), 'Trong phạm vi lọc'],
  ];
  const distChips = (obj, label) => `<div class="lic-dist"><span class="lic-dist-label">${label}</span>${Object.entries(obj).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${uiTag(`${k} · ${v}`)}`).join('')}</div>`;

  // Group hosts: vCenter → cluster
  const groups = {};
  inv.hosts.forEach(h => {
    const k = `${h.vcenterKey || 'import'}||${h.cluster || '—'}`;
    (groups[k] = groups[k] || { vcenterKey: h.vcenterKey || 'import', cluster: h.cluster || '—', hosts: [] }).hosts.push(h);
  });
  const rows = Object.values(groups).sort((a, b) => (a.vcenterKey + a.cluster).localeCompare(b.vcenterKey + b.cluster)).map(g => {
    const key = `${g.vcenterKey}||${g.cluster}`;
    const open = !!st.hwOpen[key];
    const sum = (f) => g.hosts.reduce((s, h) => s + (Number(h[f]) || 0), 0);
    const models = [...new Set(g.hosts.map(h => h.model || '—'))].join(', ');
    const versions = [...new Set(g.hosts.map(h => h.esxiVersion || '—'))].join(', ');
    const ha = g.hosts.some(h => h.clusterHa), drs = g.hosts.some(h => h.clusterDrs);
    const head = `<tr class="lic-cluster-row" data-hw-toggle="${esc(key)}"${ha && drs ? '' : ' data-off'}>
      <td><button type="button" class="lic-toggle" aria-expanded="${open}"><i class="lic-caret" data-lucide="chevron-down" aria-hidden="true"></i> ${esc(g.cluster)}</button><div class="muted-sub">${esc(g.vcenterKey)}</div></td>
      <td data-label="Model">${esc(models)}</td><td data-label="Hypervisor">${esc(versions)}</td>
      <td class="num" data-label="Host">${g.hosts.length}</td><td class="num" data-label="Socket">${szNum(sum('sockets'))}</td><td class="num" data-label="Core"><b>${szNum(sum('cores'))}</b></td>
      <td class="num" data-label="Luồng">${szNum(sum('threads'))}</td><td class="num" data-label="RAM GB">${szNum(sum('ramGB'))}</td><td class="num" data-label="VM">${szNum(sum('vmCount'))}</td>
      <td>${ha ? uiTag('HA') : uiTag('HA tắt')} ${drs ? uiTag('DRS') : uiTag('DRS tắt')}</td>
    </tr>`;
    const hostRows = open ? g.hosts.map(h => `<tr class="lic-host-row">
      <td class="lic-indent">${uiEntityLink('host', h.host, h.vcenterKey, false)}${h.flags?.length ? ` ${uiTag('giả định', h.flags.join(', '))}` : ''}</td>
      <td>${esc(h.vendor || '')} ${esc(h.model || '—')}<div class="muted-sub">${esc(h.cpuModel || '')}</div></td>
      <td>${esc(h.esxiVersion || '—')}${h.esxiBuild ? `<div class="muted-sub">build ${esc(h.esxiBuild)}</div>` : ''}</td>
      <td class="num" data-label="Host">1</td><td class="num" data-label="Socket">${szNum(h.sockets)}</td><td class="num" data-label="Core"><b>${szNum(h.cores)}</b></td>
      <td class="num" data-label="Luồng">${szNum(h.threads)}</td><td class="num" data-label="RAM GB">${szNum(h.ramGB)}</td><td class="num" data-label="VM">${szNum(h.vmCount)}</td>
      <td><span class="muted-sub">WS lic. core ${szNum(h.wsLicensableCores)}${h.wsFloorApplied ? ' (sàn)' : ''} · VMware core ${szNum(h.vmwareCores)}${h.vmwareFloorApplied ? ' (sàn)' : ''}</span></td>
    </tr>`).join('') : '';
    return head + hostRows;
  }).join('');

  return `${licHostVerdict(inv)}
    <div class="kpi-strip lic-kpi-6">${kpis.map(([l, v, s]) => `<div class="kpi-cell"><div class="kpi-l">${l}</div><div class="kpi-v">${v}</div><div class="kpi-s">${s}</div></div>`).join('')}</div>
    <section class="table-card">
      <div class="panel-head">
        <div><div class="panel-title" role="heading" aria-level="2">Host theo nguồn / cluster</div><p class="panel-sub">Bấm vào dòng cluster để xem từng host. Core vật lý là số core vật lý của CPU; logical thread là số luồng khi bật Hyper-Threading; vCPU là tài nguyên ảo cấp cho VM — chỉ core vật lý được dùng để tính license.</p></div>
        <div class="panel-toolbar">
          <button class="btn btn-secondary btn-sm" data-lic-action="hw-expand" type="button">Mở tất cả</button>
          <button class="btn btn-secondary btn-sm" data-lic-action="hw-collapse" type="button">Thu gọn</button>
          <button class="btn btn-secondary btn-sm" data-lic-action="export-hw" type="button">Xuất Excel</button>
          <button class="btn btn-ghost btn-sm" data-lic-action="reload" type="button">Tải lại</button>
        </div>
      </div>
      ${distChips(inv.distribution.model, 'Model')}${distChips(inv.distribution.esxiVersion, 'Hypervisor')}
      <div class="table-scroll"><table class="data-table lic-table table-stack table-stack-inline">
        <thead><tr><th>Cluster / Host</th><th>Model</th><th>Hypervisor</th><th class="num">Host</th><th class="num">Socket</th><th class="num">Core vật lý</th><th class="num">Luồng logic</th><th class="num">RAM GB</th><th class="num">VM</th><th>HA / DRS · license core</th></tr></thead>
        <tbody>${rows || uiEmptyRow(10, 'Không có host trong phạm vi.')}</tbody>
      </table></div>
      <div class="row-count">${inv.hosts.length} host · ${Object.keys(groups).length} cluster</div>
    </section>`;
}

/* =========================================================
   2. Phân loại OS
   ========================================================= */
/* OS filters live in the URL: ?oc= ?ocf= ?os= ?oq= */
const LIC_URL = [['oc', 'category', 'all'], ['ocf', 'confidence', 'all'], ['os', 'source', 'all'], ['oq', 'q', '']];
function renderLicOs() {
  const st = licState();
  const params = uiHashParams();
  if (st.urlSeen !== location.hash) LIC_URL.forEach(([p, k]) => { if (params.has(p)) st.filters[k] = params.get(p); });
  const s = st.inv.summary;
  const cats = Object.entries(s.byCategory);
  const opt = (obj, cur, allLabel) => `<option value="all"${cur === 'all' ? ' selected' : ''}>${allLabel}</option>` + Object.entries(obj).map(([k, l]) => `<option value="${k}"${cur === k ? ' selected' : ''}>${esc(l)}</option>`).join('');
  const unknown = st.inv.vms.filter(v => v.os.category === 'other_unknown');
  const one = unknown[0];
  const verdict = !st.inv.vms.length ? '' : one
    ? uiVerdict('warn', `${szNum(st.inv.vms.length)} VM`, `${one.vm}${one.ipAddress ? ` (${one.ipAddress})` : ''}${unknown.length > 1 ? ` và ${szNum(unknown.length - 1)} VM khác` : ''} chưa rõ hệ điều hành: cần ghi đè thủ công trước khi tính license.`, [], 'Kết luận HĐH guest',
      '<button class="link-btn" type="button" data-lic-cat="other_unknown">Lọc VM chưa rõ</button>')
    : uiVerdict('ok', `${szNum(st.inv.vms.length)} VM`, 'Mọi VM đã phân loại được hệ điều hành.', [], 'Kết luận HĐH guest');
  return `${verdict}
    <div class="kpi-strip lic-kpi-5">${cats.map(([k, b]) => `<div class="kpi-cell lic-cat-card" role="button" tabindex="0" aria-pressed="${st.filters.category === k}" data-lic-cat="${k}" title="Lọc theo ${LIC_CATEGORY_LABEL[k]}"><div class="kpi-l">${LIC_CATEGORY_LABEL[k]}</div><div class="kpi-v">${b.count}</div><div class="kpi-s">${b.poweredOn} đang bật · ${szNum(b.vcpu)} vCPU · ${szNum(b.ramGB)} GB</div></div>`).join('')}</div>
    <section class="table-card">
      <div class="panel-head">
        <div><div class="panel-title" role="heading" aria-level="2">VM và phân loại hệ điều hành</div>
          <p class="panel-sub">Nguồn bằng chứng theo thứ tự ưu tiên: Ghi đè thủ công → VMware Tools (OS thực tế guest báo về) → Cấu hình VM (guestId đặt lúc tạo, có thể lỗi thời) → Tên VM. Edition Windows Server không lấy được từ vCenter, chỉ có khi ghi đè thủ công. Độ tin cậy: ${Object.entries(s.byConfidence).map(([k, v]) => `${LIC_CONF_LABEL[k]} ${v}`).join(' · ')}.</p></div>
        <div class="panel-toolbar">
          <select id="licOsCat" aria-label="Phân loại" data-lic-filter="category">${opt(LIC_CATEGORY_LABEL, st.filters.category, 'Tất cả phân loại')}</select>
          <select id="licOsConf" aria-label="Độ tin cậy" data-lic-filter="confidence">${opt(LIC_CONF_LABEL, st.filters.confidence, 'Mọi độ tin cậy')}</select>
          <select id="licOsSrc" aria-label="Nguồn bằng chứng" data-lic-filter="source">${opt(LIC_SOURCE_LABEL, st.filters.source, 'Mọi nguồn')}</select>
          <input id="licOsSearch" placeholder="Tìm VM / IP / OS / host…" value="${esc(st.filters.q)}">
          <button class="btn btn-secondary btn-sm" data-lic-action="export-os" type="button">Xuất Excel</button>
          <button class="btn btn-ghost btn-sm" data-lic-action="reload" type="button">Tải lại</button>
          <button class="btn btn-secondary btn-sm hidden" data-ai-act="os" data-ai-gate="os_classify" type="button">AI gợi ý VM chưa rõ</button>
        </div>
      </div>
      <div id="licAiOs" class="ai-out" aria-live="polite"></div>
      <div id="licOverrideEditor"></div>
      <div class="table-scroll"><table class="data-table lic-table table-stack table-stack-inline" id="licOsTable">
        <thead><tr><th>VM</th><th>IP</th><th>Cluster / Host</th><th>Bật / tắt</th><th class="num">vCPU</th><th class="num">RAM GB</th><th>Phân loại</th><th>Phiên bản HĐH</th><th>Ấn bản</th><th>Nguồn</th><th>Độ tin cậy</th><th>Ghi chú</th><th></th></tr></thead>
        <tbody></tbody></table></div>
      <div class="row-count" id="licOsFoot"></div>
    </section>`;
}

function licFilteredVms() {
  const st = licState();
  const f = st.filters, q = (f.q || '').toLowerCase();
  return st.inv.vms.filter(v => {
    if (f.category !== 'all' && v.os.category !== f.category) return false;
    if (f.confidence !== 'all' && v.os.confidence !== f.confidence) return false;
    if (f.source !== 'all' && v.os.source !== f.source) return false;
    if (q) {
      const hay = `${v.vm} ${v.ipAddress || ''} ${v.host} ${v.cluster} ${v.os.osVersion || ''} ${v.os.evidence?.guestFullName || ''} ${v.os.evidence?.toolsGuestFullName || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderLicOsTable() {
  const tb = $('#licOsTable tbody');
  if (!tb) return;
  const rows = licFilteredVms(), st = licState();
  if (!$('#licOsTable').closest('.view-section').classList.contains('hidden')) {
    uiSetHashParams(Object.fromEntries(LIC_URL.map(([p, k, none]) => [p, st.filters[k] === none ? '' : st.filters[k]])));
    st.urlSeen = location.hash;
  }
  tb.innerHTML = rows.slice(0, 1500).map((v, i) => {
    const o = v.os;
    const ev = o.evidence || {};
    const title = `guestId: ${ev.guestId || '—'}\nconfig: ${ev.guestFullName || '—'}\ntools: ${ev.toolsGuestFullName || '—'} (${UI_TOOLS_LABEL[ev.toolsStatus] || ev.toolsStatus || '—'})\nhostname: ${ev.guestHostname || '—'}`;
    return `<tr>
      <td>${uiEntityLink('vm', v.vm, v.vcenterKey)}${o.overridden ? ' ' + uiTag('ghi đè') : ''}</td>
      <td class="mono" data-label="IP"${ev.guestHostname ? ` title="hostname: ${esc(ev.guestHostname)}"` : ''}>${esc(v.ipAddress || '—')}</td>
      <td data-label="Cluster / Host">${esc(v.cluster || '—')}<div class="muted-sub">${esc(v.host || '—')}</div></td>
      <td>${uiPower(v.isPoweredOn)}</td>
      <td class="num" data-label="vCPU">${szNum(v.vcpu)}</td><td class="num" data-label="RAM GB">${szNum(v.ramGB)}</td>
      <td>${uiTag(LIC_CATEGORY_LABEL[o.category] || o.categoryLabel)}</td>
      <td data-label="HĐH" title="${esc(title)}">${esc(o.osVersion || '—')}</td>
      <td data-label="Ấn bản">${esc(o.osEdition || '—')}</td>
      <td data-label="Nguồn">${esc(LIC_SOURCE_LABEL[o.source] || o.source)}</td>
      <td data-label="Tin cậy">${uiTag(LIC_CONF_LABEL[o.confidence] || o.confidence)}</td>
      <td class="lic-note">${esc(o.note || '')}</td>
      <td class="stack-actions">${uiIsAdmin() ? `<button class="btn btn-secondary btn-sm" data-lic-action="override" data-idx="${st_idx(v)}" type="button">Ghi đè</button>` : ''}</td>
    </tr>`;
  }).join('') || uiEmptyRow(13, 'Không có VM khớp bộ lọc.');
  $('#licOsFoot').textContent = `${rows.length} / ${licState().inv.vms.length} VM${rows.length > 1500 ? ' (hiển thị 1500 dòng đầu — thu hẹp bộ lọc hoặc xuất Excel)' : ''}`;
  uiPhoneRows($('#licOsTable'), 10);
}
function st_idx(v) { return licState().inv.vms.indexOf(v); }

function renderLicOverrideEditor(vm) {
  const st = licState();
  const box = $('#licOverrideEditor');
  if (!box) return;
  uiMarkClean();
  if (!vm) { box.innerHTML = ''; return; }
  const o = vm.os;
  const existing = st.overrides?.find(x => x.vcenterKey === (vm.vcenterKey || null) && ((vm.instanceUuid && x.instanceUuid === vm.instanceUuid) || (!x.instanceUuid && x.vm === vm.vm)));
  const ev = o.evidence || {}, auto = o.inferred || o;
  box.innerHTML = `<div class="planning-panel lic-editor">
    <div class="planning-panel-title">Ghi đè phân loại HĐH — ${esc(vm.vm)} <span class="muted-sub">(${esc(vm.cluster || '')} · ${esc(vm.host || '')})</span></div>
    <div class="muted-sub">Bằng chứng từ vCenter: guestId <b>${esc(ev.guestId || '—')}</b> · cấu hình <b>${esc(ev.guestFullName || '—')}</b> · VMware Tools <b>${esc(ev.toolsGuestFullName || '—')}</b> (${esc(UI_TOOLS_LABEL[ev.toolsStatus] || ev.toolsStatus || '—')}) · hostname <b>${esc(ev.guestHostname || '—')}</b>. Hệ thống suy ra: ${esc(auto.categoryLabel)} / ${esc(auto.osVersion || '—')} (${esc(LIC_SOURCE_LABEL[auto.source])}, ${esc(LIC_CONF_LABEL[auto.confidence])}).${o.overridden ? ` Đang ghi đè: ${esc(o.categoryLabel)} / ${esc(o.osVersion || '—')}.` : ''}</div>
    <div class="sim-form-grid">
      <div class="field"><label>Phân loại</label><select id="licOvCat">${Object.entries(LIC_CATEGORY_LABEL).map(([k, l]) => `<option value="${k}"${(existing?.category || o.category) === k ? ' selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="field"><label>Phiên bản HĐH</label><input id="licOvVer" value="${esc(existing?.osVersion || o.osVersion || '')}" placeholder="VD: Windows Server 2019"></div>
      <div class="field"><label>Ấn bản (nếu đã kiểm tra)</label><input id="licOvEd" value="${esc(existing?.osEdition || '')}" placeholder="Standard / Datacenter" list="licEdList"><datalist id="licEdList"><option value="Standard"><option value="Datacenter"><option value="Essentials"></datalist></div>
      <div class="field"><label>Ghi chú / bằng chứng</label><input id="licOvNote" value="${esc(existing?.note || '')}" placeholder="VD: kiểm tra winver qua RDP ngày …"></div>
    </div>
    <div class="sim-actions">
      <button class="btn btn-primary btn-sm" data-lic-action="override-save" type="button">Lưu ghi đè</button>
      ${existing ? `<button class="btn btn-secondary btn-sm btn-danger" data-lic-action="override-delete" data-id="${existing.id}" type="button">Xoá ghi đè</button>` : ''}
      <button class="btn btn-secondary btn-sm" data-lic-action="override-cancel" type="button">Đóng</button>
    </div>
  </div>`;
  uiTrackDirty(box.firstElementChild);
  box.oninput = box.onchange = () => {      // any edit lifts the "nothing changed" message
    const n = $('#licOvNote');
    if (n.validity.customError) { n.setCustomValidity(''); n.dispatchEvent(new Event('input', { bubbles: true })); }
  };
  box.scrollIntoView({ block: 'nearest' });
}

/* Saving what is already shown, with no evidence, would only turn a guess into "Đã xác nhận". */
function licOverrideValid(vm) {
  const o = vm.os, old = licState().overrides?.find(x => x.vm === vm.vm && x.vcenterKey === (vm.vcenterKey || null));
  const val = (id) => $(id).value.trim();
  const same = val('#licOvCat') === (old?.category || o.category) && val('#licOvVer') === (old?.osVersion || o.osVersion || '')
    && val('#licOvEd') === (old?.osEdition || '') && val('#licOvNote') === (old?.note || '');
  $('#licOvNote').setCustomValidity(same && (old || !val('#licOvNote')) ? 'Chưa đổi gì: đổi phân loại, phiên bản, ấn bản, hoặc ghi bằng chứng đã kiểm tra.' : '');
  return uiFormValid($('#licOverrideEditor'));
}

/* Back to the row the editor was opened from (the table is drawn again after a save). */
function licFocusRow(vm) {
  const st = licState();
  const idx = st.inv.vms.findIndex(x => x.vm === vm.vm && x.vcenterKey === vm.vcenterKey && x.instanceUuid === vm.instanceUuid);
  const b = $(`#licOsTable [data-idx="${idx}"]`);
  if (!b) return;
  let more;
  while (b.closest('tr').hidden && (more = $('#licOsTable').closest('.table-scroll').nextElementSibling)?.classList.contains('ph-more')) more.click();      // phone: rows behind "Xem thêm"
  b.focus({ preventScroll: true });
  b.scrollIntoView({ block: 'center' });
}
