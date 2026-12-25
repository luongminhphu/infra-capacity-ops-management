/* =========================================================
   Kiểm kê → Tổng hợp tài sản & license (#/assets/summary).
   Số liệu từ api.licensing.assetSummary (licensing/summary.build) — cùng nguồn với PDF / Excel.
   ========================================================= */
const AS_PLATFORM = { vmware: 'VMware', proxmox: 'Proxmox VE', nutanix: 'Nutanix AHV' };
const AS_SW = { sql_server: 'SQL Server', office: 'Office / 365 Apps', visio: 'Visio', project: 'Project' };
const AS_MISSING_SHOWN = 50;
const AS_EP_TYPE = { computer: 'Máy trạm', server: 'Máy chủ' };
const AS_EP_OS = { windows: 'Windows', linux: 'Linux', macos: 'macOS' };
const asEp = (x) => `${AS_EP_TYPE[x.type] || x.type} · ${AS_EP_OS[x.platform] || x.platform}`;
const asState = { allMissing: false, d: null, open: new Set() };

const asN = (v) => (v === null || v === undefined) ? '—' : uiNumber(v);
const asRange = (a, b) => (b === null || b === undefined || b === a) ? asN(a) : `${asN(a)}–${asN(b)}`;   // min–max when matching is uncertain
const asList = (rows) => rows.length ? `<table class="data-table"><tbody>${rows.map(([k, v]) => `<tr><th scope="row">${k}</th><td class="num">${v}</td></tr>`).join('')}</tbody></table>` : uiEmpty('Chưa có dữ liệu.');
/* A count that opens the list of what it counts (licensing/summary.items); 0 stays plain text. */
const asNum = (n, group, title, extra = {}) => !n ? fmtInt(n || 0)
  : `<button type="button" class="link-btn" data-as-items="${esc(group)}"${extra.type !== undefined ? ` data-as-type="${esc(extra.type)}"` : ''}${extra.platform !== undefined ? ` data-as-platform="${esc(extra.platform)}"` : ''}${extra.state !== undefined ? ` data-as-state="${esc(extra.state)}"` : ''} data-as-title="${esc(title)}" aria-label="${esc(`Xem danh sách ${title}`)}">${fmtInt(n)}</button>`;
/* Supporting tables: folded, the one opened stays open over a redraw. */
const asPanel = (key, title, sub, body) => `<details class="panel as-fold" data-as-fold="${key}"${asState.open.has(key) ? ' open' : ''}><summary><span class="panel-title" role="heading" aria-level="2">${esc(title)}</span></summary>${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}${body}</details>`;

function asLicenseTable(lics, showEnt) {
  const rows = lics.map(l => {
    return `<tr><td class="wrap"><b>${esc(l.label)}</b><span class="muted-sub">${esc(l.basis || '')}</span></td><td data-label="Đơn vị">${esc(l.unit)}</td><td class="num" data-label="Nhu cầu">${asRange(l.demand, l.demandMax)}</td>
      ${showEnt ? `<td class="num" data-label="Đang có">${l.entitled === 0 && l.shortfall === null ? 'Chưa khai' : asN(l.entitled)}</td><td class="num" data-label="Thiếu">${asRange(l.shortfall, l.shortfallMax)}</td>` : ''}
      <td>${l.status ? licPill(l.status) : '—'}</td><td data-label="Tin cậy">${uiTag(LIC_CONF_LABEL[l.confidence] || l.confidence || '—')}</td></tr>`;
  }).join('');
  const notes = new Map();      // the same note under several products is written once, with its products
  lics.forEach(l => (l.gaps || []).forEach(g => notes.set(g, [...(notes.get(g) || []), l.label])));
  return `<div class="table-scroll" role="region" tabindex="0" aria-label="Nhu cầu license"><table class="data-table table-stack table-stack-inline">
    <caption class="sr-only">Nhu cầu license suy ra từ dữ liệu thu thập</caption>
    <thead><tr><th>Sản phẩm</th><th>Đơn vị</th><th class="num">Nhu cầu</th>${showEnt ? '<th class="num">Đang có</th><th class="num">Thiếu</th>' : ''}<th>Trạng thái</th><th>Độ tin cậy</th></tr></thead>
    <tbody>${rows}</tbody></table></div>${notes.size ? `<details class="rpt-opts"><summary>Ghi chú về số liệu (${fmtInt(notes.size)})</summary><ul class="en-links">${[...notes]
      .map(([g, who]) => `<li>${esc(g)}<span class="muted-sub">${esc(who.join(' · '))}</span></li>`).join('')}</ul></details>` : ''}`;
}

/* What is short, else what is missing, else what is not known yet (never AN TOÀN while a quantity is undeclared). */
function asVerdict(d) {
  const ep = d.endpoint, lics = d.licenseOn ? d.licenses : [];
  const short = lics.filter(l => l.status === 'shortfall').sort((a, b) => b.shortfall - a.shortfall);
  const unknown = lics.filter(l => l.status === 'no_entitlement' || l.status === 'insufficient_data').length;
  const miss = ep.configured && !ep.pending ? ep.missing : [];
  if (!lics.length && !miss.length) return '';
  const one = miss[0];
  const agents = miss.length ? `${fmtInt(miss.length)} VM máy chủ đang bật chưa có agent Sophos, ví dụ ${one.vm}${one.ip ? ` (${one.ip})` : ''}.` : '';
  const open = unknown ? `${fmtInt(unknown)} sản phẩm chưa đủ dữ liệu để biết thiếu hay đủ license.` : '';
  const action = miss.length ? '<button class="link-btn" type="button" data-as-open="missing">Xem VM thiếu agent</button>'
    : unknown && featureOn('license') ? '<button class="link-btn" type="button" data-as-declare>Khai quyền sử dụng</button>' : '';
  const meta = 'Toàn tổ chức';
  if (short.length) return uiVerdict('crit', meta, `Thiếu ${asRange(short[0].shortfall, short[0].shortfallMax)} ${short[0].unit} ${short[0].label}.`, [agents, open].filter(Boolean), 'Kết luận tài sản & license', action);
  if (miss.length) return uiVerdict('bad', meta, agents, [open].filter(Boolean), 'Kết luận tài sản & license', action);
  if (unknown) return uiVerdict('warn', meta, open, [], 'Kết luận tài sản & license', action);
  return uiVerdict('ok', meta, 'Không sản phẩm nào thiếu license.', [], 'Kết luận tài sản & license');
}

function asMissingHtml(ep) {
  if (ep.pending) return uiNote(`Chưa đánh giá: ${ep.pendingLabel}.`);
  if (!ep.missing.length) return uiEmpty('Mọi VM máy chủ đang bật đều có agent Sophos.');
  const list = asState.allMissing ? ep.missing : ep.missing.slice(0, AS_MISSING_SHOWN);
  const more = ep.missing.length > list.length ? `<button class="btn btn-ghost btn-sm" type="button" data-as-more>Xem thêm ${fmtInt(ep.missing.length - list.length)} VM</button>` : '';
  return `<div class="table-scroll" role="region" tabindex="0" aria-label="VM thiếu agent"><table class="data-table"><caption class="sr-only">VM máy chủ chưa có agent Sophos</caption>
    <thead><tr><th>VM</th><th>IP</th><th>Loại HĐH</th></tr></thead><tbody>${list.map(m => `<tr><td>${uiEntityLink('vm', m.vm, m.vcenterKey)}</td><td>${esc(m.ip || '—')}</td><td>${esc(LIC_CATEGORY_LABEL[m.category] || m.category)}</td></tr>`).join('')}</tbody></table></div>
    <p class="muted-sub">${fmtInt(list.length)} / ${fmtInt(ep.missing.length)} VM. ${more} <button class="btn btn-ghost btn-sm" type="button" data-nav-link="infra-endpoint">Bảo vệ endpoint</button>
      ${uiXlsxButton('data-as-missing-xlsx')}</p>`;
}

function asSoftwareHtml(sw) {
  if (!sw.available) return uiEmpty(`Chưa có dữ liệu phần mềm cài đặt. ${sw.note || 'Cần tenant Sophos có Extended Detection and Response (XDR) và credential đủ quyền chạy truy vấn Data Lake.'}`);
  return `${asList(Object.entries(AS_SW).map(([k, l]) => [esc(l), asNum(sw.products[k], `sw:${k}`, `máy cài ${l}`)]))}
    <p class="muted-sub">${fmtInt(sw.reported)} / ${fmtInt(sw.windowsEndpoints)} máy Windows có dữ liệu · cập nhật ${esc(uiDateTime(sw.capturedAt, 'short'))}.</p>
    ${sw.note ? `<p class="muted-sub">${esc(sw.note)}</p>` : ''}`;
}

// Plain text of one cell, shared by the table and the Excel export so both read the same.
function asText(c, v, row, dateStyle = 'short') {
  if (c.key === 'os' && row.osCategory && v === row.osCategory) return LIC_CATEGORY_LABEL[v] || v;   // no version known: the category label
  if (c.key === 'product') return AS_SW[v] || v;
  if (c.key === 'stale') return v ? 'Mất liên lạc' : '';
  if (c.key === 'lastSeen') return v ? uiDateTime(v, dateStyle) : '';
  return uiBlank(v) ? '' : v;
}

function asCell(c, v, row) {
  if (c.key === 'name') {
    const e = row.entity;
    if (!e) return esc(row.name);
    const href = e.type === 'ci' ? uiEntityHref('ci', row.name, null, e.id) : uiEntityHref(e.type, e.name, e.vc);
    return `<a class="entity-link" href="${esc(href)}"><strong>${esc(row.name)}</strong></a>`;       // label stays the row's own name
  }
  if (c.key === 'stale') return v ? uiTag('Mất liên lạc') : '';
  if (typeof v === 'number') return uiNumber(v);
  const t = asText(c, v, row);
  return t === '' ? '—' : esc(t);
}

let asOpenSeq = 0;
async function asItemsDialog(group, title, type, platform, state) {
  const seq = ++asOpenSeq;
  const dlg = uiDialog('asItemsDlg', { title });
  dlg.body.innerHTML = uiLoading();
  dlg.open();
  let r;
  try {
    const query = { group };
    if (type !== undefined) query.type = type;
    if (platform !== undefined) query.platform = platform;
    if (state !== undefined) query.state = state;
    r = await api.licensing.assetSummaryItems({ query });
  } catch (err) { if (seq === asOpenSeq) dlg.body.innerHTML = uiError(err.message); return; }
  if (seq !== asOpenSeq) return;                // a newer dialog was opened while this one loaded
  const cols = r.columns;
  const pick = (needle) => {
    const n = needle.trim().toLowerCase();
    return n ? r.rows.filter(x => cols.some(c => String(x[c.key] ?? '').toLowerCase().includes(n))) : r.rows;
  };
  let exporting = false;
  const draw = (needle) => {
    const rows = pick(needle);
    dlg.body.querySelector('[data-as-xlsx]').disabled = exporting || !rows.length;     // draw owns the button state
    dlg.body.querySelector('[data-as-body]').innerHTML = rows.map(x => `<tr>${cols.map(c => `<td${typeof x[c.key] === 'number' ? ' class="num"' : ''}>${asCell(c, x[c.key], x)}</td>`).join('')}</tr>`).join('')
      || uiEmptyRow(cols.length, 'Không có dòng nào khớp.');
    dlg.body.querySelector('[data-as-count]').textContent = `${fmtInt(rows.length)} / ${fmtInt(r.total)}${r.rows.length < r.total ? ` — chỉ hiện ${fmtInt(r.limit)} dòng đầu` : ''}`;
  };
  dlg.body.innerHTML = `${r.rows.length > 20 ? '<input type="search" class="input" data-as-q placeholder="Lọc theo tên, IP…" aria-label="Lọc danh sách">' : ''}
    <div class="table-scroll" role="region" tabindex="0" aria-label="${esc(title)}"><table class="data-table"><caption class="sr-only">${esc(title)}</caption>
    <thead><tr>${cols.map(c => `<th>${esc(c.label)}</th>`).join('')}</tr></thead><tbody data-as-body></tbody></table></div>
    <div class="src-dialog-actions"><p class="muted-sub" data-as-count></p><span class="src-spacer"></span>
      ${uiXlsxButton('data-as-xlsx')}</div>`;
  draw('');
  const q = dlg.body.querySelector('[data-as-q]');
  const btn = dlg.body.querySelector('[data-as-xlsx]');
  btn.onclick = async () => {
    const needle = (q ? q.value : '').trim();       // read the box now: the table redraws 200 ms after typing
    const slug = [r.group, type, platform, state].filter(Boolean).join('_').replace(/[^A-Za-z0-9_-]+/g, '_');
    exporting = true;
    await uiExportList({ btn, filename: `ICO_Tong_hop_tai_san_${slug}`, title, cols: cols.map(c => ({ ...c, fmt: c.key === 'sockets' || c.key === 'cores' ? 'int' : null })),
      rows: pick(needle).map(x => Object.fromEntries(cols.map(c => [c.key, asText(c, x[c.key], x, 'full')]))),
      notes: [['Lọc theo', needle], r.rows.length < r.total && ['Giới hạn', `Chỉ gồm ${fmtInt(r.limit)} dòng đầu của ${fmtInt(r.total)}${needle ? ', lọc trong số đó' : ''}.`]] });
    exporting = false; draw(q ? q.value : '');
  };
  refreshIcons();
  if (q) { let t; q.oninput = () => { clearTimeout(t); t = setTimeout(() => draw(q.value), 200); }; }
}

function asDraw(mount) {
  const d = asState.d;
  const hw = d.hardware, vt = d.virtual, ep = d.endpoint, ps = hw.physicalServers;
  const hostN = Object.values(hw.hosts).reduce((a, p) => a + p.count, 0);
  const showEnt = d.licenseOn;
  const kpis = uiKpiStrip([
      { label: 'Máy chủ vật lý', valueHtml: asNum(ps.total, 'phys:all', 'máy chủ vật lý'),
        subHtml: `${asNum(ps.virtualization, 'phys:virt', 'máy chủ vật lý chạy ảo hoá')} chạy ảo hoá · ${asNum(ps.bareMetal, 'phys:bare', 'máy chủ bare-metal')} bare-metal` },
      { label: 'Host ảo hoá', value: fmtInt(hostN), sub: Object.entries(hw.hosts).map(([p, v]) => `${AS_PLATFORM[p] || p} ${v.count}`).join(' · ') || '—' },
      { label: 'VM (bật / tổng)', valueHtml: `${asNum(vt.poweredOn, 'vm:on', 'VM đang bật')} / ${asNum(vt.total, 'vm:all', 'mọi VM')}`,
        subHtml: `${asNum(vt.poweredOff, 'vm:off', 'VM đang tắt')} đang tắt` },
      { label: 'Độ phủ Sophos', value: ep.coveragePct == null ? '—' : `${uiNumber(ep.coveragePct, 1)}\u00a0%`, ...(ep.configured ? { sub: ep.pendingLabel || 'VM máy chủ đang bật' }
          : { subHtml: `${uiTag('Chưa có nguồn')} <button class="link-btn" type="button" data-nav-link="set-sources">Nguồn dữ liệu</button>` }),
        status: ep.configured && !ep.pending && ep.missing.length ? { cls: 'bad', text: UI_LEVELS.bad[1] } : undefined },
    ]);
  mount.innerHTML = `${asVerdict(d)}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Nhu cầu license ${ep.configured ? uiInfo('Thiếu agent ở đây xét độ phủ toàn tổ chức; Đối soát dữ liệu xếp từng VM, VM thuộc hệ thống mức 1–2 lên VƯỢT NGƯỠNG.', 'Mức thiếu agent') : ''}</div>
      <p class="panel-sub">Suy ra từ dữ liệu đã thu thập, toàn tổ chức.${d.licenseOn ? '' : ' Module License đang tắt nên không so với quyền sử dụng.'}</p></div>
      ${uiPhoneFold(`<div class="panel-toolbar infra-toolbar">
        <button class="btn btn-secondary btn-sm" type="button" data-as-dl="pdf"><i data-lucide="file-text"></i>Xuất PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-as-dl="xlsx"><i data-lucide="sheet"></i>Xuất Excel</button>
        ${featureOn('license') ? '<button class="btn btn-secondary btn-sm" type="button" data-as-declare>Khai quyền sử dụng</button>' : ''}</div>`, { label: 'Xuất, khai quyền' })}</div>
      ${asLicenseTable(d.licenses, showEnt)}</section>
    ${kpis}
    <div class="as-grid">
      ${asPanel('hw', 'Phần cứng', 'Máy chủ vật lý theo sổ CI; thiết bị Data Center chỉ để đối chiếu, không cộng vào tổng.', asList([
        ['Máy chủ vật lý chạy ảo hoá', asNum(ps.virtualization, 'phys:virt', 'máy chủ vật lý chạy ảo hoá')], ['Bare-metal', asNum(ps.bareMetal, 'phys:bare', 'máy chủ bare-metal')],
        ['Bare-metal chạy Windows', asNum(ps.bareMetalWindows, 'phys:bare_win', 'máy chủ bare-metal chạy Windows')],
        ...Object.entries(hw.hosts).map(([p, v]) => [`Host ${esc(AS_PLATFORM[p] || p)}`, `${asNum(v.count, `host:${p}`, `host ${AS_PLATFORM[p] || p}`)} · ${fmtInt(v.sockets)} socket · ${fmtInt(v.cores)} core`]),
        ['Mảng lưu trữ', asNum(hw.storageArrays, 'storage', 'mảng lưu trữ')],
        ['Thiết bị Dell OME', hw.ome.configured ? `<a href="${esc(homeLink('hardware'))}">${fmtInt(hw.ome.devices)}</a>` : 'chưa có nguồn'],
        ...Object.entries(hw.dcAssets).map(([c, v]) => [`Sổ DC · ${esc(v.label || c)}`, `<a href="${esc(homeLink('dc-assets', `cat=${encodeURIComponent(c)}`))}">${fmtInt(v.devices)}</a> thiết bị · ${fmtInt(v.units)} đơn vị`])]))}
      ${asPanel('os', 'Ảo hoá & HĐH', 'VM theo loại hệ điều hành guest.', asList([
        ...Object.entries(vt.byCategory).map(([c, n]) => [esc(LIC_CATEGORY_LABEL[c] || c), asNum(n.count, `os:${c}`, `VM ${LIC_CATEGORY_LABEL[c] || c}`)]),
        ...Object.entries(vt.windowsVersions).map(([n, c]) => [`Windows · ${esc(n)}`, asNum(c, `winver:${n}`, `VM Windows ${n}`)]),
        ...vt.linuxVersions.map(x => [`Linux · ${esc(x.name)}`, asNum(x.count, `linuxver:${x.name}`, `VM Linux ${x.name}`)])]))}
      ${asPanel('ep', 'Endpoint (Sophos)', ep.configured ? `${fmtInt(ep.alive)} agent còn hoạt động, ${fmtInt(ep.stale)} mất liên lạc quá 7 ngày.` : '',
        ep.configured ? asList(ep.byTypePlatform.map(x => [esc(asEp(x)),
          `${asNum(x.alive, 'ep', `agent ${asEp(x)} hoạt động`, { type: x.type, platform: x.platform, state: 'alive' })} hoạt động${x.stale ? ` · ${asNum(x.stale, 'ep', `agent ${asEp(x)} mất liên lạc`, { type: x.type, platform: x.platform, state: 'stale' })} mất liên lạc` : ''}`])) : uiEmpty('Chưa có nguồn Sophos Central.'))}
      ${asPanel('sw', 'Phần mềm có license', 'Đọc từ Sophos XDR (chương trình đã cài).', asSoftwareHtml(d.software))}
    </div>
    ${ep.configured ? asPanel('missing', `VM máy chủ chưa có agent (${fmtInt(ep.missing.length)})`, 'VM Windows / Linux đang bật, không khớp agent Sophos nào.', asMissingHtml(ep)) : ''}`;
  mount.querySelectorAll('[data-as-declare]').forEach(b => { b.onclick = asDeclare; });
  mount.querySelectorAll('[data-as-dl]').forEach(b => {
    b.onclick = () => ({ pdf: api.licensing.assetSummaryPdf, xlsx: api.licensing.assetSummaryXlsx })[b.dataset.asDl].download({}, `ICO_Tong_hop_tai_san.${b.dataset.asDl}`);
  });
  mount.querySelectorAll('[data-as-items]').forEach(b => {
    b.onclick = () => asItemsDialog(b.dataset.asItems, b.dataset.asTitle, b.dataset.asType, b.dataset.asPlatform, b.dataset.asState);
  });
  mount.querySelectorAll('[data-as-fold]').forEach(el => { el.ontoggle = () => asState.open[el.open ? 'add' : 'delete'](el.dataset.asFold); });
  const openBtn = mount.querySelector('[data-as-open]');
  if (openBtn) openBtn.onclick = () => { const el = mount.querySelector(`[data-as-fold="${openBtn.dataset.asOpen}"]`); uiGoToFold(el); };
  const more = mount.querySelector('[data-as-more]');
  if (more) more.onclick = () => { asState.allMissing = true; asDraw(mount); };
  const mx = mount.querySelector('[data-as-missing-xlsx]');
  if (mx) mx.onclick = () => uiExportList({ btn: mx, filename: 'ICO_VM_chua_co_agent_Sophos', title: 'VM chưa có agent Sophos',
    cols: [{ key: 'vm', label: 'VM' }, { key: 'ip', label: 'IP' }, { key: 'vcenterKey', label: 'vCenter' }, { key: 'category', label: 'Loại HĐH' }],
    rows: ep.missing.map(m => ({ ...m, category: LIC_CATEGORY_LABEL[m.category] || m.category })) });
  refreshIcons();
}

/* Straight to the entitlement form on Quy hoạch → License (browser Back returns here). The page builds its button only after
   its data has loaded, so wait for it (10 s), then press it. */
function asDeclare() {
  location.hash = `#/${PAGE_ROUTE['lic-assess'].path}`;
  const t0 = Date.now(), timer = setInterval(() => {
    const btn = $('#licBody [data-lic-action="ent-open"]:not([data-id])');
    if (btn) btn.click();
    if (btn || Date.now() - t0 > 10000) clearInterval(timer);
  }, 100);
}

async function renderAssetSummaryView() {
  const mount = $('#assetSummaryMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  try { asState.d = await api.licensing.assetSummary(); } catch (err) {
    mount.innerHTML = uiError(err.message, 'data-as-retry');
    mount.querySelector('[data-as-retry]').onclick = renderAssetSummaryView;
    return;
  }
  asDraw(mount);
}
window.renderAssetSummaryView = renderAssetSummaryView;
