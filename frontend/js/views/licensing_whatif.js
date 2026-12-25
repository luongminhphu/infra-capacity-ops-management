/* License tabs 4–5: what-if, snapshots — moved out of licensing.js (audit FE-29). */

/* =========================================================
   4. What-if license
   ========================================================= */
function renderLicWhatif() {
  const st = licState();
  const w = st.whatif;
  const clusters = [...new Set(st.inv.hosts.map(h => `${h.vcenterKey || ''}||${h.cluster}`))].sort().map(k => { const [vc, cl] = k.split('||'); return { vc, cl, key: k }; });
  const clOpt = (id, cur) => `<select id="${id}">${clusters.map(c => `<option value="${esc(c.vc)}||${esc(c.cl)}"${cur === c.key ? ' selected' : ''}>${esc(c.cl)} (${esc(c.vc || 'import')})</option>`).join('')}</select>`;
  const f = w.form;
  // default target = first cluster other than the source (the select's first option when unset)
  if (w.type === 'move_vms' && !f.target) f.target = clusters.find(c => c.key !== (f.cluster || clusters[0]?.key))?.key;
  const spec = licClusterSpec(st.inv.hosts, f.cluster || clusters[0]?.key);
  const ph = (k) => (spec[k] ? `hiện ${szNum(spec[k])}` : '');
  let fields = '';
  if (w.type === 'add_host') fields = `<div class="field"><label>Cluster</label>${clOpt('lwCluster', f.cluster)}</div><div class="field"><label>Số host thêm</label><input id="lwCount" type="number" required min="1" max="100" step="1" value="${f.count ?? 1}"></div><div class="field"><label>Core / host</label><input id="lwCores" placeholder="${ph('cores')}" type="number" min="1" max="1024" step="1" value="${f.cores ?? ''}"></div><div class="field"><label>Socket / host</label><input id="lwSockets" placeholder="${ph('sockets')}" type="number" min="1" max="8" step="1" value="${f.sockets ?? ''}"></div><div class="field"><label>RAM GB / host</label><input id="lwRam" placeholder="${ph('ramGB')}" type="number" min="1" max="65536" step="1" value="${f.ramGB ?? ''}"></div>`;
  else if (w.type === 'remove_host') fields = `<div class="field"><label>Cluster</label>${clOpt('lwCluster', f.cluster)}</div><div class="field"><label>Số host giảm</label><input id="lwCount" type="number" required min="1" step="1" value="${f.count ?? 1}"></div>`;
  else if (w.type === 'resize_host') fields = `<div class="field"><label>Cluster</label>${clOpt('lwCluster', f.cluster)}</div><div class="field"><label>Core / host mới</label><input id="lwCores" placeholder="${ph('cores')}" type="number" min="1" max="1024" step="1" value="${f.cores ?? ''}"></div><div class="field"><label>Socket / host mới</label><input id="lwSockets" placeholder="${ph('sockets')}" type="number" min="1" max="8" step="1" value="${f.sockets ?? ''}"></div><div class="field"><label>RAM GB / host mới</label><input id="lwRam" placeholder="${ph('ramGB')}" type="number" min="1" max="65536" step="1" value="${f.ramGB ?? ''}"></div>`;
  else if (w.type === 'add_vms') fields = `<div class="field"><label>Cluster</label>${clOpt('lwCluster', f.cluster)}</div><div class="field"><label>Số VM</label><input id="lwCount" type="number" required min="1" max="10000" step="1" value="${f.count ?? 5}"></div><div class="field"><label>Loại OS</label><select id="lwCat">${Object.entries(LIC_CATEGORY_LABEL).map(([k, l]) => `<option value="${k}"${(f.category || 'windows_server') === k ? ' selected' : ''}>${l}</option>`).join('')}</select></div><div class="field"><label>vCPU / VM</label><input id="lwVcpu" type="number" required min="1" max="1024" step="1" value="${f.vcpu ?? 4}"></div><div class="field"><label>RAM GB / VM</label><input id="lwRam" type="number" required min="1" max="65536" step="1" value="${f.ramGB ?? 16}"></div>`;
  else if (w.type === 'move_vms') fields = `<div class="field"><label>Từ cluster</label>${clOpt('lwCluster', f.cluster)}</div><div class="field"><label>Sang cluster</label>${clOpt('lwTarget', f.target)}</div><div class="field"><label>Loại OS cần chuyển</label><select id="lwCat">${Object.entries(LIC_CATEGORY_LABEL).map(([k, l]) => `<option value="${k}"${(f.category || 'windows_server') === k ? ' selected' : ''}>${l}</option>`).join('')}</select></div><div class="field"><label>Số VM</label><input id="lwCount" placeholder="tất cả" type="number" min="1" step="1" value="${f.count ?? ''}"></div>`;

  const hint = {
    add_host: 'Thêm host làm tăng core VMware và (với Standard) nhân thêm số bộ license cho cluster. Dùng để thấy chi phí license đi kèm khi mở rộng.',
    remove_host: 'Bỏ host nhỏ nhất trước, giữ lại ít nhất 1 host. Giảm host tiết kiệm core VMware/Windows Server nhưng bị chặn nếu cluster vượt ngưỡng overcommit hoặc mất khả năng N+1.',
    resize_host: 'Nâng core/socket mỗi host (thay CPU) — license per-core tăng tương ứng; thường nhiều core ít host rẻ hơn Datacenter.',
    add_vms: 'Thêm VM Windows Server trong cluster Standard làm tăng số bộ license; với Datacenter thì không đổi. Capacity được kiểm tra song song.',
    move_vms: 'Gom VM Windows Server về cluster đã license Datacenter để giảm nhu cầu Standard ở cluster nguồn — chỉ đề xuất khi cluster đích còn đủ capacity/HA.',
  }[w.type];

  return `<section class="table-card">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Mô phỏng license gắn với capacity ${uiInfo('Kịch bản vi phạm capacity/HA bị đánh dấu Không đề xuất dù có tiết kiệm license.', 'Cách đánh giá')}</div><p class="panel-sub">Mỗi kịch bản tính lại cả license lẫn capacity (overcommit, N+1).</p></div></div>
    <div class="hm-views sim-modes" role="group" aria-label="Kịch bản license">${LIC_SCENARIOS.map(s => `<button class="hm-view" data-lic-wtype="${s.type}" type="button" aria-pressed="${w.type === s.type}">${s.label}</button>`).join('')}</div>
    <p class="muted-sub">${hint}</p>
    <div class="sim-form-grid lic-form-5">${fields}</div>
    <div class="sim-actions"><button class="btn btn-primary" data-lic-action="whatif-run" type="button"${w.busy ? ' disabled' : ''}>${w.busy ? 'Đang tính…' : 'Chạy kịch bản'}</button>${w.result ? '<button class="btn btn-secondary" data-lic-action="export-whatif" type="button">Xuất Excel</button>' : ''}</div>
    <p class="src-result" id="licWhatifErr" role="alert"></p>
  </section>
  ${w.result ? renderLicWhatifResult(w.result) : ''}`;
}

/* Largest host of a cluster: what the empty "per host" boxes keep. */
function licClusterSpec(hosts, key) {
  const list = hosts.filter(h => `${h.vcenterKey || ''}||${h.cluster}` === key);
  return Object.fromEntries(['cores', 'sockets', 'ramGB'].map(k => [k, Math.round(Math.max(0, ...list.map(h => h[k] || 0))) || null]));
}

/* A shortfall row of a product with nothing declared (D6). */
const licWhatifUndeclared = (r, key) => {
  const side = { vmwareShortfall: (x) => x.vmware, wsStandardShortfall: (x) => x.windowsServer.standard, wsDatacenterShortfall: (x) => x.windowsServer.datacenter }[key];
  return !!side && (licNoEnt(side(r.before)) || licNoEnt(side(r.after)));
};

function renderLicWhatifResult(r) {
  const verdict = { ok: ['ok', 'AN TOÀN', 'Đạt capacity/HA'], warn: ['warn', 'THEO DÕI', 'Capacity từ 80 % ngưỡng'], violation: ['crit', 'VƯỢT NGƯỠNG', 'Không đề xuất — vi phạm capacity/HA'] }[r.capacityVerdict] || ['na', r.capacityVerdict];
  const d = r.delta;
  const dRow = (label, x, unit = 'core', money = false, key = '') => {
    if (!x || x.before === null || x.before === undefined) return '';
    if (licWhatifUndeclared(r, key)) return `<tr><td>${label}</td><td class="num" colspan="3">${LIC_NOT_DECLARED}</td></tr>`;
    const fmt = money ? (v) => licMoney(v) : (v) => szNum(v);
    const dl = x.delta;
    const cls = dl > 0 ? 'lic-bad' : dl < 0 ? 'lic-good' : '';
    return `<tr><td>${label}</td><td class="num" data-label="Trước">${fmt(x.before)}</td><td class="num" data-label="Sau">${fmt(x.after)}</td><td class="num ${cls}" data-label="Chênh lệch"><b>${dl > 0 ? '+' : ''}${fmt(dl)}</b> ${money ? '' : unit}</td></tr>`;
  };
  const capRows = r.capacityAfter.map((a, i) => {
    const b = r.capacityBefore[i];
    const pct = (v) => isFinite(v) ? `${Math.round(v)}\u00a0%` : '—';
    const ha = (c) => !c.haEligible ? uiTag('1 host') : c.haSurvives ? uiPill('ok', 'AN TOÀN', 'N+1 đạt') : uiPill('crit', 'VƯỢT NGƯỠNG', 'N+1 không đạt');
    return `<tr><td>${uiEntityLink('cluster', a.cluster, a.vcenterKey)}</td><td class="num" data-label="Host">${b.hosts} → ${a.hosts}</td><td class="num" data-label="VM">${b.vms} → ${a.vms}</td><td class="num" data-label="CPU % ngưỡng"><span>${pct(b.cpuPct)} → <b>${pct(a.cpuPct)}</b></span></td><td class="num" data-label="RAM % ngưỡng"><span>${pct(b.ramPct)} → <b>${pct(a.ramPct)}</b></span></td><td class="wrap" data-label="HA N+1"><span>${ha(b)} → ${ha(a)}</span></td></tr>`;
  }).join('');
  const reasons = r.capacityVerdicts.flatMap(v => v.reasons.map(x => `${v.cluster}: ${x}`));
  // the licence answer leads, capacity is the second clause; the level is the capacity one (the only level this page rates)
  const moves = [['VMware', d.vmwareCores], ['Windows Standard', d.wsStandardCores], ['Windows Datacenter', d.wsDatacenterCores]].filter(([, x]) => x && x.delta);
  const up = moves.filter(([, x]) => x.delta > 0), down = moves.filter(([, x]) => x.delta < 0);
  const clause = (list, verb) => `${verb} ${list.map(([n, x]) => `${szNum(Math.abs(x.delta))} core ${n}`).join(', ')}`;
  const licAnswer = !moves.length ? 'Nhu cầu license không đổi' : up.length && down.length ? `${clause(up, 'Tăng')}, ${clause(down, 'giảm')}`
    : up.length ? `Không tiết kiệm license: ${clause(up, 'tăng')}` : `Tiết kiệm license: ${clause(down, 'giảm')}`;
  const capAnswer = r.capacityVerdict === 'ok' ? 'capacity an toàn' : r.capacityVerdict === 'warn' ? 'capacity ở mức theo dõi' : 'vi phạm capacity, không đề xuất';
  const vcs = [...new Set(r.capacityAfter.map(a => a.vcenterKey).filter(Boolean))].join(', ');
  return `<section class="sim-card sim-result">
    ${uiVerdict(verdict[0], 'Mức của capacity', `${licAnswer}; ${capAnswer}.`, [], 'Kết luận mô phỏng license')}
    <div class="lic-opt-head"><b>${esc(r.description)}${vcs ? ` · ${esc(vcs)}` : ''}</b></div>
    ${reasons.length ? `<div class="insight-box"><div class="lic-reasons">${reasons.map(x => `<div>⚠ ${esc(x)}</div>`).join('')}</div></div>` : ''}
    ${r.insights.length ? `<details class="rpt-opts"><summary>Diễn giải (${szNum(r.insights.length)})</summary>${r.insights.map(x => `<div>• ${esc(x.replace(/(?<![.,\d])\d{4,}(?![.,\d])/g, (n) => szNum(Number(n))))}</div>`).join('')}</details>` : ''}
    <div class="lic-2col lic-wi-stack">
      <div><h3 class="lic-h4">License trước → sau</h3><div class="table-scroll" role="region" tabindex="0" aria-label="License trước và sau"><table class="data-table table-stack table-stack-inline lic-table"><thead><tr><th>Chỉ số</th><th class="num">Trước</th><th class="num">Sau</th><th class="num">Chênh lệch</th></tr></thead><tbody>
        ${dRow('Host', d.hosts, 'host')}${dRow('Core vật lý', d.physicalCores)}${dRow('VM Windows Server', d.windowsServerVms, 'VM')}
        ${dRow('VMware core nhu cầu', d.vmwareCores)}${dRow('VMware core thiếu', d.vmwareShortfall, 'core', false, 'vmwareShortfall')}
        ${dRow('Core Windows Standard', d.wsStandardCores)}${dRow('Core Windows Standard (tối đa)', d.wsStandardCoresMax)}${dRow('Windows Standard thiếu', d.wsStandardShortfall, 'core', false, 'wsStandardShortfall')}
        ${dRow('Core Windows Datacenter', d.wsDatacenterCores)}${dRow('Windows Datacenter thiếu', d.wsDatacenterShortfall, 'core', false, 'wsDatacenterShortfall')}
        ${dRow('Chi phí VMware (toàn bộ nhu cầu)', d.vmwareCost, '', true)}${dRow('Chi phí Windows Standard', d.wsStandardCost, '', true)}${dRow('Chi phí Windows Datacenter', d.wsDatacenterCost, '', true)}
      </tbody></table></div></div>
      <div><h3 class="lic-h4">Capacity cluster bị ảnh hưởng</h3><div class="table-scroll"><table class="data-table table-stack table-stack-inline lic-table"><thead><tr><th>Cluster</th><th class="num">Host</th><th class="num">VM</th><th class="num">CPU % ngưỡng</th><th class="num">RAM % ngưỡng</th><th>HA N+1</th></tr></thead><tbody>${capRows}</tbody></table></div>
      <p class="muted-sub">% ngưỡng = overcommit sau kịch bản / overcommit tối đa theo chính sách. Mô phỏng license chấm 3 mức: đến 80\u00a0% AN TOÀN; trên 80 đến 100\u00a0% THEO DÕI; trên 100\u00a0% VƯỢT NGƯỠNG, không đề xuất.</p></div>
    </div>
  </section>`;
}

/* =========================================================
   5. Snapshot
   ========================================================= */
function renderLicSnapshots() {
  const st = licState();
  const snaps = st.snaps || [];
  const rows = snaps.map(s => {
    const sm = s.summary || {};
    const sc = s.scope || {};
    return `<tr>
      <td class="num">#${s.id}</td><td>${licDate(s.createdAt)}<div class="muted-sub">${esc(s.createdBy || '')}</div></td>
      <td><b>${esc(s.title || '')}</b>${s.note ? `<div class="muted-sub">${esc(s.note)}</div>` : ''}<div class="muted-sub">Mã kiểm tra <code class="lic-hash" data-tip="${esc(s.resultHash || '')}" data-tip-label="Mã kiểm tra">${esc(String(s.resultHash || '').slice(0, 10))}</code><span id="licRecomp${s.id}"></span></div></td>
      <td>${esc((sc.vcenterKeys || ['Tất cả vCenter']).join(', '))}${sc.partial ? ` ${uiTag('một phần', `Chưa tính: ${(sc.excludedClusterKeys || []).map(licKeyLabel).join(', ')}`)}` : ''}<div class="muted-sub lic-scope-cell">${sc.clusters ? esc(sc.clusters.join(', ')) : 'tất cả cluster'}</div></td>
      <td>${licPill(sm.overallStatus)}</td>
      <td class="num">${sm.vmware ? `${szNum(sm.vmware.demandCores)} / ${licNoEnt(sm.vmware) ? LIC_NOT_DECLARED.toLowerCase() : `thiếu ${szNum(sm.vmware.shortfallCores)}`}` : '—'}</td>
      <td class="num">${sm.windowsServer ? `Std ${licRange(sm.windowsServer.standard.demandCores, sm.windowsServer.standard.demandCoresMax)} · DC ${szNum(sm.windowsServer.datacenter.demandCores)}` : '—'}</td>
      <td class="lic-actions"><div class="lic-btns"><a class="btn btn-secondary btn-sm" href="#/license/snapshots?id=${Number(s.id)}">Xem</a>${uiMoreMenu([
        uiCanEdit('license') && { attr: `data-lic-action="snap-recompute" data-id="${s.id}"`, label: 'Tái lập' },
        { attr: `data-lic-action="snap-pdf" data-id="${s.id}"`, label: 'Xuất PDF' },
        uiCanEdit('license') && { attr: `data-lic-action="snap-delete" data-id="${s.id}"`, label: 'Xoá', danger: true },
      ], `Thao tác khác với ảnh chụp #${s.id}`)}</div></td>
    </tr>`;
  }).join('');
  return `<section class="table-card">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Ảnh chụp đánh giá</div><p class="panel-sub">Mỗi ảnh chụp lưu toàn bộ đầu vào (kiểm kê, ghi đè thủ công, phiên bản quy tắc và tham số, quyền sử dụng) cùng kết quả và mã kiểm tra. "Tái lập" tính lại trên đầu vào đã lưu và so mã để chứng minh kết quả tái lập được, độc lập với kiểm kê hiện tại.</p></div>
      ${uiCanEdit('license') ? '<div class="panel-toolbar"><input id="licSnapTitle" placeholder="Tiêu đề ảnh chụp"><button class="btn btn-primary btn-sm" data-lic-action="snap-save" type="button">Lưu ảnh chụp phạm vi hiện tại</button></div>' : `<span class="muted-sub">${ADMIN_ONLY_NOTE}</span>`}</div>
    <div class="table-scroll"><table class="data-table lic-table"><thead><tr><th class="num">#</th><th>Thời điểm</th><th>Tiêu đề</th><th>Phạm vi</th><th>Kết luận</th><th class="num">VMware core</th><th class="num">Windows Server core</th><th></th></tr></thead>
    <tbody>${rows || uiEmptyRow(8, 'Chưa có ảnh chụp nào. Lưu một ảnh chụp trước mỗi đợt mua để đối chiếu sau.')}</tbody></table></div>
  </section>`;
}
