/* License tab 3: assessment, entitlements, rules — moved out of licensing.js (audit FE-29). */

/* =========================================================
   3. License assessment
   ========================================================= */
/* Reasons come from the backend (`verdictReasons`, same text as the PDF); old snapshots lack the key and claim nothing. */
function licVerdictText(a, ov) {
  const why = a.verdictReasons;
  if (!why) return `${ov.label === 'Đủ license' ? 'Ảnh chụp cũ' : ov.label}: xem đủ / thiếu ở từng sản phẩm bên dưới.`;
  if (!why.length) return 'Đủ license cho phạm vi đang xem.';
  const text = why.join('; ');
  return `${a.overallStatus === 'no_entitlement' ? 'Chưa kết luận' : ov.label}: ${text}.`;
}

/* Next step of the verdict (MASTER §6): entering what is owned opens here; without it there is nothing to conclude. */
function licVerdictAction(a, st) {
  if (st.viewingSnapshot) return '';
  const need = ['no_entitlement', 'insufficient_data'].includes(a.overallStatus);
  return uiCanEdit('license') ? `<button class="btn btn-${need ? 'primary' : 'secondary'} btn-sm" type="button" data-lic-action="ent-open">Khai quyền sử dụng</button>`
    : need ? `<p class="muted-sub">Cần quản trị viên nhập quyền sử dụng. ${ADMIN_ONLY_NOTE}</p>` : '';
}

/* Shortage / surplus of one product. Undeclared says so (D6); a declared "Chưa có" is a shortage of everything. */
function licGapHtml(o, demandMax, short, shortMax, entitled) {
  if (licNoEnt(o)) return `<span class="muted-sub">${LIC_NOT_DECLARED}</span>`;
  if (o.status === 'shortfall') return `${uiLevelPill('crit')} <b class="lic-bad">Thiếu ${licRange(short, shortMax)}</b>`;
  if (o.status === 'insufficient_data') return `${uiLevelPill('warn')} <b>Thiếu ${licRange(short, shortMax)}</b>`;
  const spare = entitled - (demandMax ?? 0);
  return `${uiLevelPill('ok')} <span>${spare > 0 ? `Dư ${szNum(spare)}` : 'Đủ'}</span>`;
}

/* Owned (bar) against needed (tick; two ticks when VMs of unknown OS make it a range). Nothing drawn without a declared figure or a need. */
function licMeter(o, have, need, needMax) {
  const top = Math.max(have || 0, needMax ?? need ?? 0);
  return licNoEnt(o) || !top ? '' : uiMeter(have || 0, needMax != null && needMax !== need ? [need, needMax] : [need], top);
}

function licProductTable(a, st) {
  const ws = a.windowsServer, vm = a.vmware;
  const have = (o, units, none) => none && !(units > 0) ? 'Chưa có (đã xác nhận)' : licNoEnt(o) ? LIC_NOT_DECLARED : szNum(units);
  const rows = [
    ['VMware per-core', 'Core cần license = tổng theo host của max(core vật lý, số core tối thiểu mỗi CPU × socket) theo quy tắc đang áp dụng.',
      `${szNum(vm.demandCores)} core`, have(vm, vm.entitledCores, vm.declaredNone), licGapHtml(vm, vm.demandCores, vm.shortfallCores, vm.shortfallCores, vm.entitledCores), licMeter(vm, vm.entitledCores, vm.demandCores)],
    ...[['Standard', ws.standard, 'Mỗi host: core tính license × số bộ license; mỗi bộ cho một số VM Windows Server (mặc định 2). Hai số khi có VM chưa rõ HĐH: chưa tính và tính cả chúng.'],
      ['Datacenter', ws.datacenter, 'Mỗi host chỉ cần đủ core tính license một lần, không giới hạn số VM Windows Server trên host.']].map(([n, o, tip]) => [`Windows Server ${n}`, tip,
      `${licRange(o.demandCores, o.demandCoresMax)} core`, have(o, o.entitledCores, o.entitlement?.declaredNone), licGapHtml(o, o.demandCoresMax ?? o.demandCores, o.shortfallCores, o.shortfallCoresMax, o.entitledCores), licMeter(o, o.entitledCores, o.demandCores, o.demandCoresMax)]),
    ...(vm.legacy ? [['VMware per-CPU (perpetual)', 'License CPU cũ, chưa quy đổi sang core.', `${szNum(vm.legacy.demandCpuLicenses)} CPU`,
      have(vm.legacy, vm.legacy.entitled), licGapHtml(vm.legacy, vm.legacy.demandCpuLicenses, vm.legacy.shortfall, vm.legacy.shortfall, vm.legacy.entitled), licMeter(vm.legacy, vm.legacy.entitled, vm.legacy.demandCpuLicenses)]] : []),
  ];
  const snap = st.viewingSnapshot || !uiCanEdit('license') ? '' : '<button class="btn btn-secondary btn-sm" data-lic-action="snap-save" type="button">Lưu ảnh chụp</button>';
  return `<section class="table-card lic-products">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Thiếu / dư theo sản phẩm</div>${rows.some(r => r[5]) ? '<p class="panel-sub">Thanh: đang có. Vạch đứng: số cần.</p>' : ''}</div>
      <div class="panel-toolbar">${snap}${uiMoreMenu([
        { attr: 'data-lic-action="export-pdf"', label: 'PDF tóm tắt' }, { attr: 'data-lic-action="export-assess"', label: 'Excel' },
      ], 'Xuất đánh giá license', { text: 'Xuất báo cáo', icon: 'download' })}</div></div>
    <div class="table-scroll"><table class="data-table table-stack table-stack-inline lic-table">
      <thead><tr><th>Sản phẩm</th><th class="num">Cần</th><th class="num">Đang có</th><th>Thiếu / dư</th></tr></thead>
      <tbody>${rows.map(([n, tip, need, has, gap, meter]) => `<tr><td><b>${n}</b> ${uiInfo(tip)}</td><td class="num" data-label="Cần">${need}</td><td class="num" data-label="Đang có">${has}</td><td data-label="Thiếu / dư"><div class="meter-cell"><span>${gap}</span>${meter}</div></td></tr>`).join('')}</tbody>
    </table></div>
  </section>`;
}

/* A block that starts folded (D2); what the user opened stays open over a redraw. */
const licFold = (key, title, body, extra = '', open = false) => `<details class="table-card lic-fold" data-lic-fold="${key}"${licState().folds[key] ?? open ? ' open' : ''}>
  <summary><span class="panel-title" role="heading" aria-level="2">${title}</span>${extra}</summary>${body}</details>`;

function renderLicAssess() {
  const st = licState();
  const a = st.viewingSnapshot ? st.viewingSnapshot.result : st.assess;
  const ws = a.windowsServer, vm = a.vmware;
  const snapBanner = st.viewingSnapshot ? `<div class="insight-box lic-snap-banner"><strong>Đang xem ảnh chụp #${st.viewingSnapshot.id}</strong> — ${esc(st.viewingSnapshot.title || '')} · lưu lúc ${licDate(st.viewingSnapshot.createdAt)} bởi ${esc(st.viewingSnapshot.createdBy || '—')} · mã kiểm tra ${esc(st.viewingSnapshot.resultHash || '')}. <a class="btn btn-secondary btn-sm" href="#/license">Quay về dữ liệu hiện tại</a></div>` : '';
  const ruleWarn = [a.rules.windows_server, a.rules.vmware, a.rules.vmware_cpu_legacy].filter(Boolean).filter(r => r.status !== 'verified');
  const scp = a.scope || {};
  const scopeBanner = scp.partial ? `<div class="insight-box"><strong>Phạm vi mua đợt này:</strong> ${a.clusters.length} cluster (${esc(a.clusters.map(c => `${c.cluster} (${c.vcenterKey})`).join(', '))}). Chưa tính ${scp.excludedClusterKeys.length} cluster: ${esc(scp.excludedClusterKeys.map(licKeyLabel).join(', '))}.</div>` : '';

  const wsCard = (opt, title) => {
    const c = opt.cost;
    return `<div class="sim-card lic-opt-card">
      <div class="lic-opt-head"><b>${title}</b> ${licNoEnt(opt) ? '' : licPill(opt.status)}</div>
      <table class="lic-kv">
        <tr><td>Nhu cầu core</td><td class="num"><b>${licRange(opt.demandCores, opt.demandCoresMax)}</b></td></tr>
        <tr><td>Pack 16 + pack 2</td><td class="num">${licRange(opt.packs.pack16 || 0, opt.packsMax.pack16)} pack 16 core + ${licRange(opt.packs.pack2 || 0, opt.packsMax.pack2)} pack 2 core</td></tr>
        <tr><td>Chỉ pack 16 core</td><td class="num">${licRange(opt.packs.pack16Only, opt.packsMax.pack16Only)} pack</td></tr>
        <tr><td>Quyền sử dụng hiện có</td><td class="num">${opt.entitlement.declaredNone && !(opt.entitledCores > 0) ? uiLevelPill('crit') + '<span class="muted-sub">Chưa có (đã xác nhận)</span>' : licNoEnt(opt) ? LIC_NOT_DECLARED : `${szNum(opt.entitledCores)} core${opt.entitlement.hasSa ? ' <span class="tag">SA</span>' : ''}`}</td></tr>
        <tr><td>Thiếu hụt</td><td class="num">${licNoEnt(opt) ? `<span class="muted-sub">${LIC_NOT_DECLARED}</span>` : `<b class="${opt.shortfallCores > 0 ? 'lic-bad' : ''}">${licRange(opt.shortfallCores, opt.shortfallCoresMax)} core</b> → ${opt.shortfallPacks.pack16} × 16 + ${opt.shortfallPacks.pack2} × 2`}</td></tr>
        ${c ? `<tr><td>Đơn giá / core</td><td class="num">${licMoney(c.pricePerCore, c.currency)}</td></tr>
        <tr><td>Chi phí toàn bộ nhu cầu</td><td class="num">${licMoney(c.demandCost, c.currency)}${c.demandCostMax !== c.demandCost ? ` <span class="muted-sub">– ${licMoney(c.demandCostMax, c.currency)}</span>` : ''}</td></tr>
        <tr><td>Chi phí bù thiếu hụt</td><td class="num">${licNoEnt(opt) ? LIC_NOT_DECLARED : `<b>${licMoney(c.shortfallCost, c.currency)}</b>${c.shortfallCostMax !== c.shortfallCost ? ` <span class="muted-sub">– ${licMoney(c.shortfallCostMax, c.currency)}</span>` : ''}`}</td></tr>` : '<tr><td>Chi phí</td><td class="num muted-sub">Chưa có đơn giá</td></tr>'}
      </table></div>`;
  };
  const rec = ws.recommendedEdition || {};
  const recText = rec.byCores ? `Theo số core: <b>${rec.byCores === 'datacenter' ? 'Datacenter' : 'Standard'}</b> cần ít core hơn.` + (rec.byCost ? ` Theo chi phí: <b>${rec.byCost === 'datacenter' ? 'Datacenter' : 'Standard'}</b> rẻ hơn ${licMoney(rec.saving, rec.currency)}.` : ` ${esc(rec.note || '')}`) : 'Không có VM Windows Server trong phạm vi.';
  const vmwCost = vm.cost;
  const legacy = vm.legacy;

  // cluster size and HA sit under their parent cell, so the demand columns and the edition fit 1440 px
  const clusterRows = a.clusters.map(c => `<tr>
    <td>${uiEntityLink('cluster', c.cluster, c.vcenterKey)}<div class="muted-sub">${esc(c.vcenterKey || 'import')}${c.ha ? ' <span class="tag">HA</span>' : ''}${c.drs ? ' <span class="tag">DRS</span>' : ''}</div></td>
    <td class="num" data-label="Host"><span>${c.hostCount}<span class="muted-sub">${c.sockets} socket · ${szNum(c.physicalCores)} core</span><span class="muted-sub">${szNum(c.wsLicensableCores)} core tính license (WS)</span></span></td>
    <td class="num" data-label="VM Windows Server"><span>${c.wsVms}${c.wsVmsLowConfidence ? `<span class="muted-sub">${c.wsVmsLowConfidence} chưa chắc</span>` : ''}</span></td>
    <td class="num" data-label="VM chưa rõ">${c.unknownVms || 0}</td>
    <td class="num" data-label="Standard (core)"><span>${c.standard.sets !== null && c.standard.sets !== undefined ? `${c.standard.sets} bộ → ` : ''}<b>${licRange(c.standard.cores, c.standard.coresMax)}</b></span></td>
    <td class="num" data-label="Datacenter (core)"><b>${szNum(c.datacenter.cores)}</b></td>
    <td class="num" data-label="VMware core"><span><b>${szNum(c.vmwareCores)}</b>${legacy ? `<span class="muted-sub">${c.vmwareLegacyCpuLicenses} license CPU</span>` : ''}</span></td>
    <td data-label="Edition ít core hơn">${c.recommendedEdition ? `<span class="tag">${c.recommendedEdition === 'datacenter' ? 'Datacenter' : 'Standard'}</span>` : '—'}</td>
  </tr>`).join('');

  // missing entitlements are said once, in the verdict
  const gaps = [...(ws.dataGaps || []), ...(vm.dataGaps || [])].filter(x => !(a.overallStatus === 'no_entitlement' && /Chưa nhập entitlement/.test(x)));
  const list = (arr) => arr && arr.length ? `<ul class="lic-list">${arr.map(x => `<li>${esc(licVi(x))}</li>`).join('')}</ul>` : '<div class="muted-sub">—</div>';

  const ov = LIC_STATUS[a.overallStatus] || { cls: 'na', label: a.overallStatus };
  return `${snapBanner}
    ${uiVerdictBand(ov.cls, `${licPill(a.overallStatus)}<span>${esc(a.totals.hosts)} host · ${szNum(a.totals.physicalCores)} core vật lý · ${esc(a.totals.vms)} VM · ${esc(a.totals.windowsServerVms)} Windows Server${a.totals.unknownVms ? ` · ${esc(a.totals.unknownVms)} chưa rõ HĐH` : ''}</span>`,
      esc(licVerdictText(a, ov)), (st.viewingSnapshot ? '' : licVsphereUrgent(st.vsphere)) + licVerdictAction(a, st), 'Kết luận license')}
    ${scopeBanner}
    ${licProductTable(a, st)}
    ${ruleWarn.length ? `<p class="note-line">${uiLevelPill('warn')} Quy tắc chưa xác minh: ${ruleWarn.map(r => `${esc(r.name)} v${esc(r.version)}`).join('; ')}. Kết quả để tham khảo cho tới khi quy tắc được đối chiếu tài liệu nguồn (mục Tham chiếu ở cuối trang).</p>` : ''}

    ${licFold('cluster', `Nhu cầu license theo cluster (${szNum(a.clusters.length)} cluster)`, `
      <p class="panel-sub">Windows Server được tính theo cluster vì HA/DRS/vMotion cho phép mọi VM chạy trên mọi host; không đếm theo host hiện tại và không chỉ đếm số VM Windows. Cách đếm máy ảo cho Standard (OSE): <b>${ws.peakMode === 'current_placement' ? 'theo host hiện tại (tham chiếu)' : 'toàn cluster'}</b>.</p>
      <div class="table-scroll"><table class="data-table table-stack lic-table" data-ui-sort data-fold="3">
        <thead><tr><th>Cluster</th><th class="num" data-tip="Số host, socket, core vật lý và core tính license Windows Server (số lớn nhất giữa core vật lý, core tối thiểu mỗi CPU × socket và core tối thiểu mỗi host, theo rule đang áp dụng).">Host</th><th class="num" data-tip="Dòng “N chưa chắc”: N VM chỉ có bằng chứng cấu hình / tên, chưa chắc là Windows Server.">VM Windows Server</th><th class="num">VM chưa rõ</th><th class="num">Standard (core)</th><th class="num">Datacenter (core)</th><th class="num">VMware core</th><th>Edition ít core hơn</th></tr></thead>
        <tbody>${clusterRows || uiEmptyRow(8, 'Không có cluster.')}</tbody>
      </table></div>`)}

    ${licFold('detail', 'Chi tiết theo sản phẩm (pack, đơn giá, chi phí)', `<p class="note-line">So sánh edition Windows Server: ${recText}</p>
    <div class="lic-3col">
      ${wsCard(ws.standard, 'Windows Server Standard')}
      ${wsCard(ws.datacenter, 'Windows Server Datacenter')}
      <div class="sim-card lic-opt-card">
        <div class="lic-opt-head"><b>VMware (VCF / VVF / vSphere, per-core)</b> ${licNoEnt(vm) ? '' : licPill(vm.status)}</div>
        <table class="lic-kv">
          <tr><td>Nhu cầu core</td><td class="num"><b>${szNum(vm.demandCores)}</b></td></tr>
          <tr><td>Quyền sử dụng hiện có</td><td class="num">${vm.declaredNone && !(vm.entitledCores > 0) ? uiLevelPill('crit') + '<span class="muted-sub">Chưa có (đã xác nhận)</span>' : licNoEnt(vm) ? LIC_NOT_DECLARED : `${szNum(vm.entitledCores)} core`}${Object.values(vm.entitlements).filter(e => e.units > 0).map(e => `<div class="muted-sub">${esc(e.label)}: ${szNum(e.units)}</div>`).join('')}</td></tr>
          <tr><td>Thiếu hụt</td><td class="num">${licNoEnt(vm) ? `<span class="muted-sub">${LIC_NOT_DECLARED}</span>` : `<b class="${vm.shortfallCores > 0 ? 'lic-bad' : ''}">${szNum(vm.shortfallCores)} core</b>${vm.orderCores !== vm.shortfallCores ? ` <span class="muted-sub">(đặt hàng tối thiểu ${szNum(vm.orderCores)})</span>` : ''}`}</td></tr>
          ${vmwCost ? `<tr><td>Đơn giá / core (${esc(vmwCost.basis)})</td><td class="num">${licMoney(vmwCost.pricePerCore, vmwCost.currency)}</td></tr>
          <tr><td>Chi phí toàn bộ nhu cầu</td><td class="num">${licMoney(vmwCost.demandCost, vmwCost.currency)}</td></tr>
          <tr><td>Chi phí bù thiếu hụt</td><td class="num">${licNoEnt(vm) ? LIC_NOT_DECLARED : `<b>${licMoney(vmwCost.shortfallCost, vmwCost.currency)}</b>`}</td></tr>` : '<tr><td>Chi phí</td><td class="num muted-sub">Chưa có đơn giá</td></tr>'}
          ${legacy ? `<tr><td colspan="2" class="lic-sep">Per-CPU perpetual (legacy)</td></tr><tr><td>Số license CPU cần</td><td class="num">${szNum(legacy.demandCpuLicenses)}</td></tr><tr><td>Có / thiếu</td><td class="num">${licNoEnt(legacy) ? LIC_NOT_DECLARED : `${szNum(legacy.entitled)} / <b>${szNum(legacy.shortfall)}</b> ${licPill(legacy.status)}`}</td></tr>` : ''}
        </table></div>
    </div>`)}

    ${st.viewingSnapshot ? '' : renderLicVsphere(st.vsphere)}

    ${st.viewingSnapshot ? '' : renderLicEntitlements()}
    ${licFold('ref', `Tham chiếu: ${gaps.length ? `${szNum(gaps.length)} điểm cần xác nhận, ` : ''}cách tính${st.viewingSnapshot ? '' : ', quy tắc'}`, `
      ${gaps.length ? `<h3 class="lic-h4">Thiếu dữ liệu / cần xác nhận</h3>${list(gaps)}${a.totals.unknownVms ? '<a class="btn btn-secondary btn-sm" href="#/assets/os" data-nav-link="lic-os">Xác nhận HĐH của VM chưa rõ</a>' : ''}` : ''}
      <h3 class="lic-h4">Cách tính (công thức và giả định)</h3>
      <div class="lic-3col">
        <div class="sim-card"><h3 class="lic-h4">Công thức — Windows Server</h3>${list(ws.formula)}<h3 class="lic-h4">Giả định</h3>${list(ws.assumptions)}</div>
        <div class="sim-card"><h3 class="lic-h4">Công thức — VMware</h3>${list(vm.formula)}<h3 class="lic-h4">Giả định</h3>${list(vm.assumptions)}</div>
      </div>
      ${st.viewingSnapshot ? '' : renderLicRules()}`, '', !!st.ruleEditing)}`;
}

/* ---------- License vSphere read from vCenter (R3): GET /licensing/vsphere, no key is ever sent whole ---------- */
const licVsKey = (k) => (k.eval ? 'Dùng thử' : `…${k.keyTail || '—'}`);
const licVsTotal = (k) => (k.total > 0 ? szNum(k.total) : 'không giới hạn');
const licVsLeft = (k) => (k.free === null || k.free === undefined ? '—' : szNum(k.free));
const licVsExpiry = (k) => (k.expiresAt ? uiDateTime(k.expiresAt, 'date') : '—');

/* What cannot wait behind the fold, said next to the verdict: keys that are not AN TOÀN and hosts without a paid licence. */
function licVsphereUrgent(d) {
  if (!d) return '';
  const bad = d.keys.filter(k => k.level && k.level !== 'ok');
  const worst = bad.slice().sort((a, b) => uiLevelCmp(a.level, b.level))[0];
  // the key gets its own line with its level: in a bullet list "hết hạn" read as just one more note
  const keyLine = worst ? `<p class="lic-urgent">${uiLevelPill(worst.level)} <span>Key ${esc(licVsKey(worst))}: ${esc(worst.reason || uiLevelText(worst.level).toLowerCase())}${bad.length > 1 ? ` (và ${szNum(bad.length - 1)} key khác)` : ''}</span></p>` : '';
  const items = d.unlicensed.hosts.length ? [`${szNum(d.unlicensed.hosts.length)} host chưa có license chính thức`] : [];
  return keyLine || items.length ? `${keyLine}${items.length ? uiVerdictPoints(items) : ''}<button class="link-btn" type="button" data-lic-action="goto-vsphere">Xem license vSphere</button>` : '';
}

function renderLicVsphere(d) {
  const title = 'License vSphere trên vCenter';
  if (!d) return licFold('vsphere', title, uiNote('Không đọc được license vSphere lúc này. Bấm Làm mới để thử lại.', 'warn'), uiTag('Không đọc được'));
  const unl = d.unlicensed, rec = d.reconcile;
  const unread = (d.vcenters || []).filter(v => !v.read).map(v => v.key);
  const notes = [unread.length ? `Chưa đọc được license của ${unread.join(', ')} — chưa xét host của vCenter này.` : '',
    unl.noHostAssignments.length ? `${unl.noHostAssignments.join(', ')} không trả dòng gán license cho host nên không liệt kê host (VCF 9 cấp phép bằng file).` : '',
    d.keys.some(k => k.note) ? 'Có key báo số đã dùng khác nhau giữa các vCenter: ICO cộng lại.' : ''].filter(Boolean).map(t => uiNote(t)).join('');
  if (!d.keys.length) {
    const why = unread.length ? 'Chưa đọc được license từ vCenter nào; kiểm tra nguồn và lần đồng bộ gần nhất.' : 'vCenter không trả license nào.';
    return licFold('vsphere', `${title} (0 key)`, `${uiEmpty(why)}${notes}`);
  }
  const rows = d.keys.map(k => `<tr><td class="mono">${esc(licVsKey(k))}</td><td class="wrap" data-label="Tên"><span>${esc(k.name || '—')}${k.note ? `<span class="muted-sub">${esc(k.note)}</span>` : ''}</span></td>
    <td data-label="Đơn vị">${esc(k.costUnit || '—')}</td><td class="num" data-label="Tổng">${licVsTotal(k)}</td><td class="num" data-label="Đã dùng">${szNum(k.used)}</td><td class="num" data-label="Còn">${licVsLeft(k)}</td>
    <td data-label="Hết hạn">${licVsExpiry(k)}</td><td data-label="vCenter">${esc((k.vcenters || []).join(', '))}</td><td class="num" data-label="Host gán">${szNum(k.hostCount)}</td>
    <td data-label="Mức"><span>${uiLevelPill(k.level)}<span class="muted-sub">${esc(k.reason || '')}</span></span></td></tr>`).join('');
  const hostRows = unl.hosts.map(h => `<tr><td>${esc(h.vcenterKey)}</td><td>${esc(h.cluster || '—')}</td><td>${uiEntityLink('host', h.host, h.vcenterKey)}</td><td>${esc(h.reason)}</td></tr>`).join('');
  const recRow = (label, g) => `<tr><td>${label}</td><td class="num">${szNum(g.vcenterUnits)}</td><td class="num">${g.declared === null ? '—' : szNum(g.declared)}</td>
    <td class="num">${g.diff === null ? '—' : szNum(g.diff)}</td><td>${g.level ? uiLevelPill(g.level) : ''}<span class="muted-sub">${esc(g.reason)}</span></td></tr>`;
  const recShown = [['Per-core', rec.core], ['Per-CPU', rec.cpuPackage]].filter(([, g]) => g.vcenterUnits > 0 || g.declared !== null);
  const urgent = d.level !== 'ok';
  return licFold('vsphere', `${title} (${szNum(d.keys.length)} key)`, `
    <div class="panel-head"><p class="panel-sub">${szNum(unl.hosts.length)} host chưa có license chính thức${rec.notCompared.length ? ` · ${szNum(rec.notCompared.length)} key không đối chiếu (đơn vị khác)` : ''}.</p>
      <div class="panel-toolbar">${uiXlsxButton('data-lic-action="export-vs-keys"')}</div></div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="License vSphere theo key"><table class="data-table table-stack lic-table">
      <thead><tr><th>Key</th><th>Tên</th><th>Đơn vị</th><th class="num">Tổng</th><th class="num">Đã dùng</th><th class="num">Còn</th><th>Hết hạn</th><th>vCenter</th><th class="num">Host gán</th><th>Mức</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    ${notes}
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="3">Host chưa có license chính thức</div></div>
      <div class="panel-toolbar">${uiXlsxButton('data-lic-action="export-vs-hosts"', unl.hosts.length > 0)}</div></div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Host chưa có license chính thức"><table class="data-table lic-table">
      <thead><tr><th>vCenter</th><th>Cluster</th><th>Host</th><th>Lý do</th></tr></thead>
      <tbody>${hostRows || uiEmptyRow(4, 'Không có host nào.')}</tbody></table></div>
    ${recShown.length ? `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="3">Đối chiếu với quyền sử dụng đã khai</div>
      <p class="panel-sub">Chỉ key ESXi chính thức; tổng số trên vCenter so với tổng đã khai tay.</p></div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Đối chiếu license vSphere"><table class="data-table lic-table">
        <thead><tr><th>Nhóm</th><th class="num">Trên vCenter</th><th class="num">Đã khai</th><th class="num">Lệch</th><th>Mức</th></tr></thead>
        <tbody>${recShown.map(([l, g]) => recRow(l, g)).join('')}</tbody></table></div>` : ''}`, uiLevelPill(d.level), urgent);
}

function licExportVsphere(btn, which) {
  const d = licState().vsphere;
  if (which === 'hosts') {
    return uiExportList({ btn, filename: 'ICO_License_vSphere_host', title: 'Host chưa có license',
      cols: [['vcenterKey', 'vCenter'], ['cluster', 'Cluster'], ['host', 'Host'], ['reason', 'Lý do']],
      rows: d.unlicensed.hosts.map(h => ({ vcenterKey: h.vcenterKey, cluster: h.cluster || '', host: h.host, reason: h.reason })) });
  }
  return uiExportList({ btn, filename: 'ICO_License_vSphere', title: 'License vSphere',
    cols: [['key', 'Key'], ['name', 'Tên'], ['unit', 'Đơn vị'], ['total', 'Tổng'], ['used', 'Đã dùng'], ['free', 'Còn'], ['expires', 'Hết hạn'],
      ['vcenters', 'vCenter'], ['hosts', 'Host gán'], ['level', 'Mức'], ['reason', 'Lý do']],
    rows: d.keys.map(k => ({ key: licVsKey(k), name: k.name || '', unit: k.costUnit || '', total: k.total > 0 ? k.total : 'không giới hạn', used: k.used,
      free: k.free === null ? '' : k.free, expires: uiDateText(k.expiresAt, 'date'), vcenters: (k.vcenters || []).join(', '), hosts: k.hostCount,
      level: uiLevelText(k.level), reason: k.reason || '' })) });
}

/* ---------- Entitlements ---------- */
// Products sold per device / org-wide: metric limited by allowedMetrics, no vCenter / cluster scope.
const licOrgWide = (product) => (licState().entMeta?.orgWide || []).includes(product);   // list comes from GET /entitlements
const licMetricOptions = (meta, product, selected) => {
  const allowed = meta?.allowedMetrics?.[product];
  const sel = allowed && allowed.includes(selected) ? selected : (allowed ? allowed[0] : selected);
  return Object.entries(meta?.metrics || {}).filter(([k]) => !allowed || allowed.includes(k))
    .map(([k, l]) => `<option value="${k}"${sel === k ? ' selected' : ''}>${esc(l)}</option>`).join('');
};
function renderLicEntitlements() {
  const st = licState();
  const items = st.ents || [];
  const metrics = st.entMeta?.metrics || {};
  const admin = uiCanEdit('license');
  const rows = items.map(x => `<tr>
    <td><b>${esc(x.label)}</b>${x.kind === 'none' ? ' ' + uiPill('crit', 'VƯỢT NGƯỠNG', 'Chưa có') : ''}${x.hasSa && x.kind !== 'none' ? ' <span class="tag">SA</span>' : ''}</td><td>${esc(metrics[x.metric] || x.metric)}</td><td class="num">${x.kind === 'none' ? '0' : szNum(x.quantity)}</td>
    <td class="num">${x.unitPrice != null ? licMoney(x.unitPrice, x.currency) : '—'}</td>
    <td>${esc(x.scopeVcenter || 'Tất cả')} / ${esc(x.scopeCluster || 'Tất cả')}</td><td>${x.validTo ? licDate(x.validTo).split(' ')[0] : '—'}</td><td class="lic-note">${esc(x.note || '')}</td>
    <td>${admin ? `<button class="btn btn-secondary btn-sm" data-lic-action="ent-open" data-id="${x.id}" type="button">Sửa</button> <button class="btn btn-secondary btn-sm btn-danger" data-lic-action="ent-delete" data-id="${x.id}" type="button">Xoá</button>` : ''}</td>
  </tr>`).join('');
  return licFold('ents', `Quyền sử dụng đã khai (${szNum(items.length)})`, `
    <p class="panel-sub">Nhập license đang sở hữu, hoặc chọn tình trạng <b>Chưa có</b> để xác nhận chưa mua license sản phẩm đó (toàn bộ nhu cầu được tính là thiếu; có thể kèm báo giá để ước chi phí). Số lượng pack được quy đổi sang core; đơn giá là giá mỗi đơn vị đã chọn. Không có giá mặc định: thiếu giá thì không hiện chi phí.</p>
    ${admin ? '<p><button class="btn btn-secondary btn-sm" data-lic-action="ent-open" type="button">Thêm quyền sử dụng</button></p>' : `<p class="muted-sub">${ADMIN_ONLY_NOTE}</p>`}
    ${items.some(x => x.priceHidden) ? '<p class="muted-sub">Đơn giá chỉ hiện cho người có quyền xem Chi phí.</p>' : ''}
    <div class="table-scroll"><table class="data-table lic-table"><thead><tr><th>Sản phẩm</th><th>Đơn vị</th><th class="num">Số lượng</th><th class="num">Đơn giá</th><th>Phạm vi</th><th>Hết hạn</th><th>Ghi chú</th><th></th></tr></thead>
    <tbody>${rows || uiEmptyRow(8, 'Chưa có quyền sử dụng nào.')}</tbody></table></div>`);
}

/* Add / edit in a dialog; after saving, the focus lands on the recomputed verdict. */
function licEntDialog(id) {
  const st = licState();
  const e = (id && st.ents.find(x => x.id === id)) || {};
  const products = st.entMeta?.products || {};
  const clusters = [...new Set(st.inv.hosts.map(h => h.cluster).filter(Boolean))].sort();
  const vcs = [...new Set(st.inv.hosts.map(h => h.vcenterKey).filter(Boolean))].sort();
  const kinds = st.entMeta?.kinds || LIC_KIND_LABEL;
  const isNone = e.kind === 'none';
  uiPanelDialog(e.id ? `Sửa quyền sử dụng #${Number(e.id)}` : 'Khai quyền sử dụng', `<div id="licEntForm">
    <div class="sim-form-grid lic-form-6">
      <div class="field lic-span-2"><label>Sản phẩm</label><select id="licEntProduct" data-lic-entproduct="1">${Object.entries(products).map(([k, l]) => `<option value="${k}"${(e.product || 'ws_dc') === k ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></div>
      <div class="field"><label>Tình trạng</label><select id="licEntKind" data-lic-entkind="1">${Object.entries(kinds).map(([k, l]) => `<option value="${k}"${(isNone ? 'none' : 'owned') === k ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></div>
      <div class="field"><label>Đơn vị</label><select id="licEntMetric">${licMetricOptions(st.entMeta, e.product || 'ws_dc', e.metric || 'pack16')}</select></div>
      <div class="field"><label${isNone ? ' title="Chưa có quyền sử dụng: số lượng = 0"' : ''} for="licEntQty">Số lượng</label><input id="licEntQty" type="number" required min="${isNone ? 0 : 1}" step="1" value="${isNone ? 0 : (e.quantity ?? '')}"${isNone ? ' disabled' : ''}></div>
      <div class="field"><label>${isNone ? 'Báo giá / đơn vị' : 'Đơn giá / đơn vị'}</label><input id="licEntPrice" type="number" min="0" step="1" value="${e.unitPrice ?? ''}" placeholder="Tuỳ chọn"></div>
      <div class="field"><label>Tiền tệ</label><input id="licEntCur" value="${esc(e.currency || 'VND')}"></div>
      <div class="field"><label>SA / Subscription</label><select id="licEntSa"><option value="0"${!e.hasSa ? ' selected' : ''}>Không</option><option value="1"${e.hasSa ? ' selected' : ''}>Có</option></select></div>
      <div class="field" data-lic-scopefield${licOrgWide(e.product) ? ' hidden' : ''}><label>Phạm vi vCenter</label><select id="licEntVc"><option value="">Tất cả</option>${vcs.map(v => `<option value="${esc(v)}"${e.scopeVcenter === v ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></div>
      <div class="field" data-lic-scopefield${licOrgWide(e.product) ? ' hidden' : ''}><label>Phạm vi cluster</label><select id="licEntCl"><option value="">Tất cả</option>${clusters.map(c => `<option value="${esc(c)}"${e.scopeCluster === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select></div>
      <div class="field"><label>Hết hạn</label><input id="licEntValid" data-date value="${e.validTo ? String(e.validTo).slice(0, 10) : ''}"></div>
      <div class="field"><label>Ghi chú (hợp đồng, PO…)</label><input id="licEntNote" value="${esc(e.note || '')}"></div>
    </div>
    </div>`, `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="licEntSave">${e.id ? 'Cập nhật' : 'Thêm'}</button>`);
  const box = $('#licEntForm');
  box.addEventListener('change', onLicBodyChange);
  $('#licEntSave').onclick = async (ev) => {
    const btn = ev.currentTarget;
    if (!uiDatesValid(box) || !uiFormValid(box)) return;
    const kind = $('#licEntKind').value;
    const payload = { product: $('#licEntProduct').value, kind, metric: $('#licEntMetric').value, quantity: kind === 'none' ? 0 : Number($('#licEntQty').value || 0), unitPrice: $('#licEntPrice').value === '' ? null : Number($('#licEntPrice').value), currency: $('#licEntCur').value.trim() || 'VND', hasSa: $('#licEntSa').value === '1', scopeVcenter: $('#licEntVc').value || null, scopeCluster: $('#licEntCl').value || null, validTo: $('#licEntValid').value || null, note: $('#licEntNote').value.trim() || null };
    btn.disabled = true;
    try {
      if (e.id) await api.licensing.updateEntitlement(e.id, {body: payload}); else await api.licensing.createEntitlement({body: payload});
    } catch (err) { if (!uiFieldError(box, err)) uiSetStatus('#spDialogMsg', err.message, 'error'); return; } finally { btn.disabled = false; }
    uiMarkClean(); $('#spDialog').close();
    await licLoad(true); renderLicBody();
    uiFocusDetail('#licBody .verdict h2');
    const name = st.entMeta.products[payload.product];
    uiToast(kind === 'none' ? `Đã ghi nhận chưa có license ${name} và tính lại đánh giá` : `Đã lưu quyền sử dụng ${name} và tính lại đánh giá`);
  };
}

/* ---------- Rules ---------- */
/* A rule's source link is shown only for http(s) URLs (never javascript: / data:); the API validates too. */
const licSafeUrl = (u) => typeof u === 'string' && /^https?:\/\//i.test(u.trim());

function renderLicRules() {
  const st = licState();
  const rules = st.rules || [];
  const ed = st.ruleEditing;
  const admin = uiIsAdmin();
  const rows = rules.map(r => `<tr class="${r.isActive ? 'lic-rule-active' : ''}">
    <td><b>${esc(r.name)}</b><div class="muted-sub">${esc(r.product)} · ${esc(r.key)}</div>
      <div class="lic-btns">
        <button class="btn btn-secondary btn-sm" data-lic-action="rule-edit" data-id="${r.id}" type="button">${admin ? 'Xem / tạo version' : 'Xem'}</button>
        ${r.status !== 'verified' && admin ? `<button class="btn btn-secondary btn-sm" data-lic-action="rule-verify" data-id="${r.id}" type="button">Xác minh</button>` : ''}
        ${!admin ? '' : r.isActive ? `<button class="btn btn-secondary btn-sm" data-lic-action="rule-deactivate" data-id="${r.id}" type="button">Tắt</button>` : `<button class="btn btn-secondary btn-sm" data-lic-action="rule-activate" data-id="${r.id}" type="button">Kích hoạt</button>`}
      </div></td>
    <td class="num">v${r.version}</td>
    <td>${licRulePill(r.status)}${r.isActive ? ' ' + uiTag('đang dùng') : ''}</td>
    <td>${licSafeUrl(r.sourceUrl) ? `<a href="${esc(r.sourceUrl)}" target="_blank" rel="noopener noreferrer">Nguồn</a>` : '—'}${licNote(r.sourceNote)}</td>
    <td>${r.verifiedAt ? `${licDate(r.verifiedAt)}<div class="muted-sub">${esc(r.verifiedBy || '')}</div>` : '<span class="muted-sub">chưa</span>'}</td>
  </tr>`).join('');
  const editor = ed ? `<div class="planning-panel lic-editor">
    <div class="planning-panel-title">Quy tắc ${esc(ed.name)} v${ed.version} — tạo phiên bản mới (không sửa đè, để đánh giá cũ tái lập được)</div>
    <div class="sim-form-grid lic-form-2">
      <div class="field"><label>Tên</label><input id="licRuleName" value="${esc(ed.name)}"></div>
      <div class="field"><label>URL nguồn</label><input id="licRuleUrl" value="${esc(ed.sourceUrl || '')}"></div>
    </div>
    <div class="field"><label>Tham số (JSON)</label><textarea id="licRuleParams" rows="10" class="lic-json">${esc(JSON.stringify(ed.params, null, 2))}</textarea><span class="muted-sub">Ví dụ tên tham số: min_cores_per_host, standard_peak_mode (cluster_total | current_placement), include_powered_off, min_cores_per_cpu, min_cores_per_order.</span></div>
    <div class="field"><label>Ghi chú nguồn / lý do thay đổi</label><input id="licRuleNote" value="${esc(ed.sourceNote || '')}"></div>
    <div class="sim-actions">
      ${admin ? `<button class="btn btn-primary btn-sm" data-lic-action="rule-save" data-id="${ed.id}" data-activate="1" type="button">Lưu phiên bản mới &amp; kích hoạt</button>
      <button class="btn btn-secondary btn-sm" data-lic-action="rule-save" data-id="${ed.id}" type="button">Chỉ lưu phiên bản mới</button>` : `<span class="muted-sub">${ADMIN_ONLY_NOTE}</span>`}
      <button class="btn btn-secondary btn-sm" data-lic-action="rule-cancel" type="button">Đóng</button>
    </div>
    </div>` : '';
  return `<details class="table-card lic-rules" data-lic-fold="rules"${st.folds.rules || ed ? ' open' : ''}>
    <summary><span class="panel-title" role="heading" aria-level="2">Quản trị quy tắc licensing</span> <span class="muted-sub">phiên bản, nguồn, ngày xác minh</span></summary>
    <p class="panel-sub">Phép tính chỉ đọc tham số từ quy tắc đang kích hoạt. Quy tắc mặc định lấy từ tài liệu công khai của Microsoft / Broadcom, ở trạng thái "Chưa xác minh" cho tới khi người có trách nhiệm đối chiếu và bấm Xác minh.</p>
    ${editor}
    <div class="table-scroll"><table class="data-table lic-table"><thead><tr><th>Quy tắc</th><th class="num">Phiên bản</th><th>Trạng thái</th><th>Nguồn</th><th>Xác minh</th></tr></thead><tbody>${rows}</tbody></table></div>
  </details>`;
}

/* Source note of a rule, whole (no cut mid-word): bare URLs dropped (the "Nguồn" link covers them), folded under a summary. */
function licNote(note) {
  const text = (note || '').replace(/https?:\/\/\S+/g, '').trim();
  return text ? `<details class="lic-note"><summary>Ghi chú nguồn</summary>${esc(text)}</details>` : '';
}
