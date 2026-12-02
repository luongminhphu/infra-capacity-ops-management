/* =========================================================
   Kiểm kê → Tổng hợp tài sản & license (#/assets/summary).
   Số liệu từ GET /api/licensing/summary (licensing/summary.build) — cùng nguồn với PDF / Excel.
   ========================================================= */
const AS_PLATFORM = { vmware: 'VMware', proxmox: 'Proxmox VE', nutanix: 'Nutanix AHV' };
const AS_SW = { sql_server: 'SQL Server', office: 'Office / 365 Apps', visio: 'Visio', project: 'Project' };
const AS_MISSING_SHOWN = 50;
const asState = { allMissing: false, d: null };

const asN = (v) => (v === null || v === undefined) ? '—' : uiNumber(v);
const asRange = (a, b) => (b === null || b === undefined || b === a) ? asN(a) : `${asN(a)}–${asN(b)}`;   // min–max when matching is uncertain
const asList = (rows) => rows.length ? `<table class="data-table"><tbody>${rows.map(([k, v]) => `<tr><th scope="row">${k}</th><td class="num">${v}</td></tr>`).join('')}</tbody></table>` : uiEmpty('Chưa có dữ liệu.');
const asPanel = (title, sub, body) => `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(title)}</div>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div></div>${body}</section>`;

function asLicenseTable(lics, showEnt) {
  const rows = lics.map(l => {
    return `<tr><td class="wrap"><b>${esc(l.label)}</b><span class="muted-sub">${esc(l.basis || '')}</span></td><td>${esc(l.unit)}</td><td class="num">${asRange(l.demand, l.demandMax)}</td>
      ${showEnt ? `<td class="num">${asN(l.entitled)}</td><td class="num">${asRange(l.shortfall, l.shortfallMax)}</td>` : ''}
      <td>${l.status ? licPill(l.status) : '—'}</td><td>${uiTag(LIC_CONF_LABEL[l.confidence] || l.confidence || '—')}</td></tr>
      ${(l.gaps || []).length ? `<tr class="as-gaps"><td colspan="${showEnt ? 7 : 5}">${l.gaps.map(g => `<span class="muted-sub">${esc(g)}</span>`).join('')}</td></tr>` : ''}`;
  }).join('');
  return `<div class="table-scroll" role="region" tabindex="0" aria-label="Nhu cầu license"><table class="data-table">
    <caption class="sr-only">Nhu cầu license suy ra từ dữ liệu thu thập</caption>
    <thead><tr><th>Sản phẩm</th><th>Đơn vị</th><th class="num">Nhu cầu</th>${showEnt ? '<th class="num">Đang có</th><th class="num">Thiếu</th>' : ''}<th>Trạng thái</th><th>Độ tin cậy</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

function asMissingHtml(ep) {
  if (ep.pending) return uiNote(`Chưa đánh giá: ${ep.notSynced ? 'nguồn Sophos chưa đồng bộ agent nào' : 'agent chưa ghép với VM, chờ lần dựng sổ CI kế tiếp'}.`);
  if (!ep.missing.length) return uiEmpty('Mọi VM máy chủ đang bật đều có agent Sophos.');
  const list = asState.allMissing ? ep.missing : ep.missing.slice(0, AS_MISSING_SHOWN);
  const more = ep.missing.length > list.length ? `<button class="btn btn-ghost btn-sm" type="button" data-as-more>Xem thêm ${fmtInt(ep.missing.length - list.length)} VM</button>` : '';
  return `<div class="table-scroll" role="region" tabindex="0" aria-label="VM thiếu agent"><table class="data-table"><caption class="sr-only">VM máy chủ chưa có agent Sophos</caption>
    <thead><tr><th>VM</th><th>IP</th><th>Loại HĐH</th></tr></thead><tbody>${list.map(m => `<tr><td>${uiEntityLink('vm', m.vm, m.vcenterKey)}</td><td>${esc(m.ip || '—')}</td><td>${esc(LIC_CATEGORY_LABEL[m.category] || m.category)}</td></tr>`).join('')}</tbody></table></div>
    <p class="muted-sub">${fmtInt(list.length)} / ${fmtInt(ep.missing.length)} VM. ${more} <button class="btn btn-ghost btn-sm" type="button" data-nav-link="infra-endpoint">Bảo vệ endpoint</button></p>`;
}

function asSoftwareHtml(sw) {
  if (!sw.available) return uiEmpty(`Chưa có dữ liệu phần mềm cài đặt. ${sw.note || 'Cần tenant Sophos có Extended Detection and Response (XDR) và credential đủ quyền chạy truy vấn Data Lake.'}`);
  return `${asList(Object.entries(AS_SW).map(([k, l]) => [esc(l), fmtInt(sw.products[k] || 0)]))}
    <p class="muted-sub">${fmtInt(sw.reported)} / ${fmtInt(sw.windowsEndpoints)} máy Windows có dữ liệu · cập nhật ${esc(uiDateTime(sw.capturedAt, 'short'))}.</p>
    ${sw.note ? `<p class="muted-sub">${esc(sw.note)}</p>` : ''}`;
}

function asDraw(mount) {
  const d = asState.d;
  const hw = d.hardware, vt = d.virtual, ep = d.endpoint, ps = hw.physicalServers;
  const hostN = Object.values(hw.hosts).reduce((a, p) => a + p.count, 0);
  const showEnt = d.licenseOn;
  mount.innerHTML = `${uiKpiStrip([
      { label: 'Máy chủ vật lý', value: fmtInt(ps.total), sub: `${fmtInt(ps.virtualization)} chạy ảo hoá · ${fmtInt(ps.bareMetal)} bare-metal` },
      { label: 'Host ảo hoá', value: fmtInt(hostN), sub: Object.entries(hw.hosts).map(([p, v]) => `${AS_PLATFORM[p] || p} ${v.count}`).join(' · ') || '—' },
      { label: 'VM (bật / tổng)', value: `${fmtInt(vt.poweredOn)} / ${fmtInt(vt.total)}`, sub: `${fmtInt(vt.poweredOff)} đang tắt` },
      { label: 'Độ phủ Sophos', value: ep.coveragePct == null ? '—' : `${uiNumber(ep.coveragePct, 1)} %`, ...(ep.configured ? { sub: ep.pending ? (ep.notSynced ? 'chưa đồng bộ' : 'chờ ghép agent ↔ VM')
            : `${fmtInt(ep.missing.length)} VM máy chủ đang bật chưa ghép agent${ep.pendingAgents ? ` · ${fmtInt(ep.pendingAgents)} agent chờ ghép` : ''}` }
          : { subHtml: `${uiTag('Chưa có nguồn')} <button class="link-btn" type="button" data-nav-link="set-sources">Nguồn dữ liệu</button>` }),
        status: ep.configured && !ep.pending && ep.missing.length ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined },
    ])}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Nhu cầu license</div>
      <p class="panel-sub">Suy ra từ dữ liệu đã thu thập, toàn tổ chức.${d.licenseOn ? '' : ' Module License đang tắt nên không so với quyền sử dụng.'}</p></div>
      <div class="panel-toolbar infra-toolbar">
        <button class="btn btn-secondary btn-sm" type="button" data-as-dl="pdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-ghost btn-sm" type="button" data-as-dl="xlsx"><i data-lucide="sheet"></i>Excel</button>
        ${featureOn('license') ? '<button class="btn btn-secondary btn-sm" type="button" data-nav-link="lic-assess">Khai quyền sử dụng</button>' : ''}</div></div>
      ${asLicenseTable(d.licenses, showEnt)}</section>
    <div class="as-grid">
      ${asPanel('Phần cứng', 'Máy chủ vật lý theo sổ CI; thiết bị Data Center chỉ để đối chiếu, không cộng vào tổng.', asList([
        ['Máy chủ vật lý chạy ảo hoá', fmtInt(ps.virtualization)], ['Bare-metal', fmtInt(ps.bareMetal)], ['Bare-metal chạy Windows', fmtInt(ps.bareMetalWindows)],
        ...Object.entries(hw.hosts).map(([p, v]) => [`Host ${esc(AS_PLATFORM[p] || p)}`, `${fmtInt(v.count)} · ${fmtInt(v.sockets)} socket · ${fmtInt(v.cores)} core`]),
        ['Mảng lưu trữ', fmtInt(hw.storageArrays)], ['Thiết bị Dell OME', hw.ome.configured ? fmtInt(hw.ome.devices) : 'chưa có nguồn'],
        ...Object.entries(hw.dcAssets).map(([c, v]) => [`Sổ DC · ${esc(c)}`, `${fmtInt(v.devices)} thiết bị · ${fmtInt(v.units)} đơn vị`])]))}
      ${asPanel('Ảo hoá & HĐH', 'VM theo loại hệ điều hành guest.', asList([
        ...Object.entries(vt.byCategory).map(([c, n]) => [esc(LIC_CATEGORY_LABEL[c] || c), fmtInt(n.count)]),
        ...Object.entries(vt.windowsVersions).map(([n, c]) => [`Windows · ${esc(n)}`, fmtInt(c)]), ...vt.linuxVersions.map(x => [`Linux · ${esc(x.name)}`, fmtInt(x.count)])]))}
      ${asPanel('Endpoint (Sophos)', ep.configured ? `${fmtInt(ep.alive)} agent còn hoạt động, ${fmtInt(ep.stale)} mất liên lạc quá 7 ngày.` : '',
        ep.configured ? asList(ep.byTypePlatform.map(x => [`${esc(x.type)} · ${esc(x.platform)}`, `${fmtInt(x.alive)} hoạt động${x.stale ? ` · ${fmtInt(x.stale)} mất liên lạc` : ''}`])) : uiEmpty('Chưa có nguồn Sophos Central.'))}
      ${asPanel('Phần mềm có license', 'Đọc từ Sophos XDR (chương trình đã cài).', asSoftwareHtml(d.software))}
    </div>
    ${ep.configured ? asPanel(`VM máy chủ chưa có agent (${fmtInt(ep.missing.length)})`, 'VM Windows / Linux đang bật, không khớp agent Sophos nào.', asMissingHtml(ep)) : ''}`;
  mount.querySelectorAll('[data-as-dl]').forEach(b => {
    b.onclick = () => uiDownload(`${API_BASE}/licensing/summary.${b.dataset.asDl}`, { method: 'GET' }, `ICO_Tong_hop_tai_san.${b.dataset.asDl}`);
  });
  const more = mount.querySelector('[data-as-more]');
  if (more) more.onclick = () => { asState.allMissing = true; asDraw(mount); };
  refreshIcons();
}

async function renderAssetSummaryView() {
  const mount = $('#assetSummaryMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  try { asState.d = await apiRequest('/licensing/summary'); } catch (err) {
    mount.innerHTML = uiError(err.message, 'data-as-retry');
    mount.querySelector('[data-as-retry]').onclick = renderAssetSummaryView;
    return;
  }
  asDraw(mount);
}
window.renderAssetSummaryView = renderAssetSummaryView;
