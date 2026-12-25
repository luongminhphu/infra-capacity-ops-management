/* =========================================================
   Sức khoẻ hạ tầng → Vòng đời & bản vá (ICO v2 G9b): ESXi / vCenter vs End of General Support, VMSA not patched, TLS
   certificates. Data: lifecycle (lifecycle/service.report — same numbers as the Excel / PDF and Inbox).
   EoGS / VMSA tables, certificate scan: admin (server-checked). Nothing is fetched from the Internet.
   ========================================================= */
const lcState = { q: '', data: null, admin: null };
const LC_TL_MONTHS = 24, LC_TL_BEFORE_DAYS = 30;
const LC_LV = (lv) => (lv === 'na' ? uiTag('không xác định') : uiLevelPill(lv));
const lcLvText = (lv) => (lv === 'na' ? 'không xác định' : uiLevelText(lv));
const lcDays = (r) => (r.daysLeft === null ? '—' : r.daysLeft < 0 ? `đã quá ${uiNumber(-r.daysLeft)}` : uiNumber(r.daysLeft));
const lcOverdueDays = (r) => Math.max(0, Math.floor((Date.now() - Date.parse(r.patchDue)) / 864e5));

async function renderLifecycleView() {
  const mount = $('#lifecycleMount');
  if (!mount) return;
  lcBind(mount);
  const p = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (p.has('q')) lcState.q = p.get('q');
  mount.innerHTML = uiLoading();
  try {
    lcState.data = await api.lifecycle.report();
    lcRender(mount);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

function lcMatch(r) {
  const q = lcState.q.toLowerCase();
  return !q || [r.name, r.host, r.vmsa, r.vcenterKey, r.cluster, r.version, r.build, r.kindLabel].some(v => String(v || '').toLowerCase().includes(q));
}

/* total = rows before the search box; > 0 and nothing shown = the search emptied the table. */
function lcTable(head, rows, empty, id, total = 0, attr = '') {
  const th = (h) => { const [label, key] = h.split('|'); return `<th${label.startsWith('#') ? ' class="num"' : ''}${key ? ` data-key="${key}"` : ''}>${esc(label.replace(/^#/, ''))}</th>`; };
  return `<div class="table-scroll"><table class="data-table table-stack ph-grid"${id ? ` id="${id}"` : ''}${attr}><thead><tr>${head.map(th).join('')}</tr></thead>
    <tbody>${rows.join('') || uiNoMatchRow(head.length, lcState.q ? total : 0, 'data-lc-clear', undefined, empty)}</tbody></table></div>`;
}

function lcObj(r) {
  const link = r.product === 'esxi' ? uiEntityLink('host', r.name, r.vcenterKey) : `<b>${esc(r.name)}</b>`;
  return `${link}<span class="muted-sub">${esc(r.productLabel)} · ${esc(r.vcenterKey)}${r.cluster ? ' · ' + esc(r.cluster) : ''}</span>`;
}

/* One row per thing to fix: hosts on the same version (or the same VMSA and build) are one line, their names behind it. */
function lcGroup(rows, key) {
  const groups = new Map();
  rows.forEach(r => { const k = key(r); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); });
  return [...groups.values()];
}
function lcObjs(g) {
  if (g.length <= 2) return g.map(r => `<div>${lcObj(r)}</div>`).join('');
  const kinds = [...new Set(g.map(r => r.productLabel))].join(' + ');
  return `<details class="lc-objs"><summary><b>Xem ${uiNumber(g.length)} ${esc(kinds)}</b></summary>
    <ul class="rw-list">${g.map(r => `<li>${lcObj(r)}</li>`).join('')}</ul></details>`;
}

/* The single heaviest item: an expired certificate (outage now), then the overdue VMSA with the highest CVSS (longest overdue),
   then a version out of support (longest), then a certificate about to expire, then a version about to lose support.
   Returns {kind, text} or null. */
function lcWorst(d) {
  const who = (r) => `${r.productLabel} ${r.name}`, lvs = ['crit', 'bad', 'warn'];
  const cert = (c) => ({ kind: 'certs', text: `Chứng chỉ ${c.kindLabel} ${c.name} ${c.daysLeft < 0 ? `đã hết hạn ${uiNumber(-c.daysLeft)} ngày` : `hết hạn sau ${uiNumber(c.daysLeft)} ngày`}.` });
  const vmsa = (v) => ({ kind: 'vmsa', text: `${who(v)} chưa vá ${v.vmsa} (CVSS ${uiNumber(v.cvss, 1)})${v.overdue ? `, quá hạn ${uiNumber(lcOverdueDays(v))} ngày` : ''}.` });
  const life = (r) => ({ kind: 'lifecycle', text: `${who(r)} ${r.version} ${r.daysLeft < 0 ? `đã hết hỗ trợ chung (EoGS) ${uiNumber(-r.daysLeft)} ngày` : `hết hỗ trợ chung (EoGS) sau ${uiNumber(r.daysLeft)} ngày`}.` });
  const byDays = (a, b) => a.daysLeft - b.daysLeft;
  const certs = d.certs.filter(c => !c.error && c.daysLeft !== null).sort(byDays), lives = d.lifecycle.filter(r => r.daysLeft !== null).sort(byDays);
  const holes = [...d.vmsa].sort((a, b) => Number(b.overdue) - Number(a.overdue) || b.cvss - a.cvss || lcOverdueDays(b) - lcOverdueDays(a));
  for (const lv of lvs) {      // inside one level: an expired certificate, an unpatched VMSA, end of support, a certificate about to expire
    const c = certs.find(x => x.level === lv), v = holes.find(x => x.level === lv), l = lives.find(x => x.level === lv);
    if (c && c.daysLeft < 0) return cert(c);
    if (v) return vmsa(v);
    if (l) return life(l);
    if (c) return cert(c);
  }
  return null;
}

const lcVmsaVcenters = (d) => new Set(d.vmsa.filter(v => v.product === 'vcenter').map(v => v.vcenterKey)).size;
const lcVmsaHosts = (d) => new Set(d.vmsa.filter(v => v.product === 'esxi').map(v => `${v.vcenterKey}|${v.name}`)).size;

/* Verdict: worst level of the three blocks, the sentence names the single heaviest item (the KPI strip carries the counts). */
function lcVerdict(d) {
  const s = d.summary;
  const blocks = [s.lifecycle, s.vmsa, s.certs];
  if (!blocks.some(b => Object.values(b).some(Boolean)) && !s.noLine) return uiNote('Chưa nhập bảng EoGS / VMSA — nhập ở khu quản trị cuối trang; chứng chỉ được đọc mỗi ngày.');
  const lv = ['crit', 'bad', 'warn'].find(l => blocks.some(b => b[l])) || 'ok';
  const points = [];
  if (s.noLine) points.push(`${fmtInt(s.noLine)} đối tượng chưa có dòng phiên bản trong bảng hết hỗ trợ (EoGS) — bổ sung bảng để tính hạn.`);
  if (s.certs.na) points.push(`${fmtInt(s.certs.na)} chứng chỉ chưa đọc được.`);
  const vcs = lcVmsaVcenters(d), hosts = lcVmsaHosts(d), over = d.lifecycle.filter(r => r.daysLeft !== null && r.daysLeft < 0).length;
  if (over) points.unshift(`${fmtInt(over)} đối tượng đã hết hỗ trợ chung (EoGS).`);
  if (vcs || hosts) points.unshift(`Chưa vá VMSA: ${[vcs && `${fmtInt(vcs)} vCenter`, hosts && `${fmtInt(hosts)} ESXi`].filter(Boolean).join(', ')}.`);
  const meta = 'Phiên bản · VMSA · chứng chỉ', worst = lcWorst(d);
  const go = d.vmsa.length ? `<button class="btn btn-primary btn-sm" type="button" data-lc-go>${vcs || hosts ? `Xem ${[vcs && `${fmtInt(vcs)} vCenter`, hosts && `${fmtInt(hosts)} ESXi`].filter(Boolean).join(', ')} cần vá` : 'Xem VMSA chưa vá'}</button>` : '';
  const sentence = worst && lv !== 'ok' ? worst.text : lv === 'ok' ? 'Không có phiên bản hết hỗ trợ hay VMSA quá hạn.' : 'Có mục cần theo dõi: hỗ trợ sắp hết hoặc chứng chỉ sắp hết hạn trong 90 ngày.';
  return uiVerdict(lv, meta, sentence, points, 'Kết luận vòng đời', go);
}

/* Deadlines on a time axis (today − 30 days … + 24 months): EoGS of a version line (ESXi / vCenter lanes) and certificate expiry. The two tables below are the table
   view. Counts use the server's daysLeft, like the KPI cards; rows without EoGS / with a read error are not drawn. */
function lcTimeline(f) {
  const day = 864e5, now = Date.now(), min = now - LC_TL_BEFORE_DAYS * day, end = new Date(now); end.setMonth(end.getMonth() + LC_TL_MONTHS);
  const max = +end, at = (iso) => Date.parse(`${String(iso).slice(0, 10)}T00:00:00`);
  const life = f.life.filter(r => r.eogs && r.daysLeft !== null), certs = f.certs.filter(c => !c.error && c.daysLeft !== null);
  const pts = [...life.map(r => ({ t: at(r.eogs), lane: r.product === 'vcenter' ? 1 : 0, level: r.level === 'na' ? '' : r.level, tip: `${r.productLabel} ${r.version || '—'} · ${r.name} — hết hỗ trợ chung ${uiDate(r.eogs)}` })),
    ...certs.map(c => ({ t: at(c.notAfter), lane: 2, level: c.level === 'na' ? '' : c.level, tip: `${c.kindLabel} ${c.name} (${c.host}:${c.port}) — hết hạn ${uiDate(c.notAfter)}` }))];
  const soon = life.filter(r => r.daysLeft >= 0 && r.daysLeft <= 365), first = Math.min(...soon.map(r => r.daysLeft));
  const nearest = soon.filter(r => r.daysLeft === first), vers = [...new Set(nearest.map(r => `${r.productLabel} ${r.version || '—'}`))].join(', ');
  const b = certs.filter(c => c.daysLeft >= 0 && c.daysLeft <= 90).length, over = life.filter(r => r.daysLeft < 0).length, expired = certs.filter(c => c.daysLeft < 0).length;
  const late = certs.filter(c => at(c.notAfter) > max).length;
  const parts = [soon.length && `${uiNumber(soon.length)} đối tượng hết hỗ trợ chung trong 365 ngày tới (gần nhất ${uiDate(nearest[0].eogs)}: ${vers})`,
    b && `${uiNumber(b)} chứng chỉ hết hạn trong 90 ngày`, over && `${uiNumber(over)} đối tượng đã hết hỗ trợ`, expired && `${uiNumber(expired)} chứng chỉ đã hết hạn`,
    late && `${uiNumber(late)} chứng chỉ hết hạn sau ${LC_TL_MONTHS} tháng (không vẽ)`].filter(Boolean);
  const sentence = `${parts.length ? parts.join('; ') : 'Không có mốc hạn nào trong 365 ngày tới'}${lcState.q ? ' (theo bộ lọc)' : ''}.`;
  const read = 'Mỗi điểm là ngày hết hỗ trợ chung (EoGS) của một dòng phiên bản hoặc ngày hết hạn chứng chỉ; số trên điểm là số đối tượng cùng ngày. Chứng chỉ đổi mức ở 90 / 60 / 30 ngày, phiên bản ở 365 / 180 ngày.';
  return { pts, min, max, html: `<details class="panel lc-tl"${lcState.tl ? ' open' : ''}><summary class="panel-title">Mốc hạn ${LC_TL_MONTHS} tháng tới (${uiNumber(pts.length)} mốc)</summary>
    <div data-lc-tl>${uiTimelineHtml({ note: sentence, read, changeTag: false })}</div></details>` };
}

function lcRender(mount) {
  const d = lcState.data, s = d.summary, admin = uiCanEdit('security'), f = { life: d.lifecycle.filter(lcMatch), vmsa: d.vmsa.filter(lcMatch), certs: d.certs.filter(lcMatch) }, tl = lcTimeline(f);
  const bad = (k) => s[k].crit + s[k].bad;
  const sorted = (rows, table, value) => applySort(rows, table, (g, k) => value(g[0], k, g));
  const lifeGroups = sorted(lcGroup(lcState.ok || lcState.q ? f.life : f.life.filter(r => r.level !== 'ok'), r =>[r.level, r.productLabel, r.version, r.build, r.eogs, r.daysLeft].join('|')), 'lcLife',
    (r, k, g) => ({ level: -(UI_LEVEL_RANK[r.level] ?? 9), object: g.length, version: `${r.version || ''} ${r.build || ''}`, eogs: r.eogs || '', days: r.daysLeft ?? Infinity })[k]);
  const life = lifeGroups.slice(0, 500).map(g => [g[0], g]).map(([r, g]) => `<tr><td>${LC_LV(r.level)}</td><td>${lcObjs(g)}</td>
      <td data-label="Phiên bản">${esc(r.version || '—')}<span class="muted-sub">build ${esc(r.build || '—')}</span></td>
      <td data-label="Hết hỗ trợ (EoGS)">${r.eogs ? uiDate(r.eogs) : '<span class="muted-sub">chưa có trong bảng EoGS</span>'}</td>
      <td class="num" data-label="Còn (ngày)">${lcDays(r)}</td></tr>`);
  const vmsaGroups = sorted(lcGroup(f.vmsa, r => [r.vmsa, r.productLabel, r.build, r.fixedBuild, r.level, r.exposedDays, r.patchDue].join('|')), 'lcVmsa',
    (r, k, g) => ({ level: -(UI_LEVEL_RANK[r.level] ?? 9), cvss: r.cvss, object: g.length, due: r.patchDue || '' })[k]);
  const vmsa = vmsaGroups.slice(0, 500).map(g => [g[0], g]).map(([r, g]) => `<tr><td>${LC_LV(r.level)}</td><td><b>${esc(r.vmsa)}</b><span class="muted-sub">CVSS ${uiNumber(r.cvss, 1)} · ${esc(r.title || '')}</span></td>
      <td>${lcObjs(g)}</td><td class="num" data-label="Build → đã vá">${esc(r.build)} → ${esc(r.fixedBuild)}</td>
      <td data-label="Hạn vá">${r.patchDue ? uiDate(r.patchDue) : '—'}${r.overdue ? `<span class="muted-sub">quá ${uiNumber(lcOverdueDays(r))} ngày</span>` : ''}${r.exposedDays === null ? '' : `<span class="muted-sub">công bố ${uiNumber(r.exposedDays)} ngày trước</span>`}</td></tr>`);
  // Healthy rows stay folded until asked for (a search shows everything it matches).
  const fold = (rows) => (lcState.ok || lcState.q ? rows : rows.filter(r => r.level !== 'ok'));
  const okBtn = (rows, what) => { const n = rows.filter(r => r.level === 'ok').length; return !lcState.q && n
    ? `<button class="btn btn-ghost btn-sm" type="button" data-lc-ok aria-pressed="${!!lcState.ok}">${lcState.ok ? `Ẩn ${what} an toàn` : `Hiện thêm ${fmtInt(n)} ${what} an toàn`}</button>` : ''; };
  const certs = applySort(fold(f.certs), 'lcCerts', (c, k) => ({ level: -(UI_LEVEL_RANK[c.level] ?? 9), name: c.name.toLowerCase(), host: c.host, days: c.daysLeft ?? Infinity, issuer: c.issuer || '' })[k]).map(c => `<tr><td>${LC_LV(c.level)}</td><td><b>${esc(c.name)}</b><span class="muted-sub">${esc(c.kindLabel)}</span></td>
      <td class="mono" data-label="Máy chủ">${esc(c.host)}:${esc(c.port)}</td>
      <td data-label="Hết hạn">${c.error ? `<span class="muted-sub">${esc(c.error)}</span>` : `${uiDate(c.notAfter)}<span class="muted-sub">còn ${uiNumber(c.daysLeft)} ngày</span>`}</td>
      <td data-label="Bên cấp">${esc(c.issuer || '—')}${c.selfSigned ? ' ' + uiTag('tự ký') : ''}</td></tr>`);
  const del = (kind, id, label) => (admin ? `<button class="btn btn-ghost btn-sm" type="button" data-lc-del="${kind}|${esc(id)}" aria-label="Xoá dòng ${esc(kind === 'eogs' ? 'EoGS' : 'VMSA')} ${esc(label)}">Xoá</button>` : '');
  const eogsRows = d.eogsTable.map(e => `<tr><td>${esc(e.product === 'esxi' ? 'ESXi' : 'vCenter')} ${esc(e.version)}</td><td data-label="Hết hỗ trợ">${uiDate(e.eogs)}</td>
      <td data-label="Hết hướng dẫn">${uiDate(e.eotg)}</td><td class="wrap" data-label="Ghi chú">${esc(e.note || '')}</td><td class="stack-actions">${del('eogs', e.id, `${e.product} ${e.version}`)}</td></tr>`);
  const vmsaRows = d.vmsaTable.map(a => `<tr><td><b>${esc(a.vmsa)}</b><span class="muted-sub">${esc(a.title || '')}</span></td><td class="num" data-label="CVSS">${uiNumber(a.cvss, 1)}</td>
      <td data-label="Dòng phiên bản">${esc(a.product === 'esxi' ? 'ESXi' : 'vCenter')} ${esc(a.version)}</td><td class="num" data-label="Build đã vá">${esc(a.fixedBuild)}</td><td class="stack-actions">${del('vmsa', a.id, a.vmsa)}</td></tr>`);
  const tools = (kind, label) => admin ? `<div class="panel-toolbar">
      <button class="btn btn-ghost btn-sm" type="button" data-lc-tpl="${kind}"><i data-lucide="download"></i>File mẫu</button>
      <label class="btn btn-secondary btn-sm"><i data-lucide="upload"></i>Nhập ${label} (.xlsx)<input type="file" accept=".xlsx" data-lc-import="${kind}" hidden></label></div>` : '';
  const bar = uiListBar({ qAttr: 'data-lc-q', q: lcState.q, placeholder: 'Host, vCenter, VMSA, build', extra: uiMoreMenu([{ attr: 'data-lc-dl="pdf"', label: 'Vòng đời & bản vá (PDF)' }, { attr: 'data-lc-dl="xlsx"', label: 'Vòng đời & bản vá (Excel)' },
    ...Object.entries(LC_EXPORTS).map(([k, x]) => ({ attr: `data-lc-list="${k}"`, label: `${x.title} đang lọc (Excel)` }))], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' }) });
  mount.innerHTML = `${lcVerdict(d)}${bar}${uiFilterLine([lcState.q && `“${lcState.q}”`], 'data-lc-clear')}<section class="panel" id="lcVmsa" tabindex="-1"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">VMSA chưa vá${uiInfo('Hạn vá theo CVSS: ≥ 9 trong 14 ngày, ≥ 7 trong 30 ngày, còn lại 90 ngày kể từ ngày công bố. Số ngày đã công bố tính từ ngày công bố VMSA (ICO không biết ngày host bắt đầu thiếu bản vá).', 'VMSA chưa vá')}</div></div></div>
      ${lcTable(['Mức|level', 'VMSA · CVSS|cvss', 'Đối tượng|object', '#Build hiện tại → đã vá', 'Hạn vá|due'], vmsa, d.vmsaTable.length ? 'Không có VMSA chưa vá.' : 'Chưa nhập bảng VMSA.', 'lcVmsaTable', d.vmsa.length)}</section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Vòng đời ESXi / vCenter</div>${okBtn(f.life, 'phiên bản')}</div>
      ${lcTable(['Mức|level', 'Đối tượng|object', 'Phiên bản|version', 'Hết hỗ trợ (EoGS)|eogs', '#Còn (ngày)|days'], life, 'Không có host / vCenter khớp.', 'lcLifeTable', d.lifecycle.length)}</section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Chứng chỉ TLS</div><div class="panel-toolbar">${okBtn(f.certs, 'chứng chỉ')}
        ${uiIsAdmin() ? '<button class="btn btn-ghost btn-sm" type="button" data-lc-scan><i data-lucide="refresh-cw"></i>Đọc lại chứng chỉ</button>' : ''}</div></div>
      ${lcTable(['Mức|level', 'Nguồn|name', 'Máy chủ|host', 'Hết hạn|days', 'Bên cấp|issuer'], certs, 'Chưa có chứng chỉ nào được đọc.', 'lcCertTable', d.certs.length)}</section>
    <details class="panel"><summary class="panel-title">Số liệu tổng hợp</summary><p class="muted-sub">${esc('Phiên bản ESXi / vCenter so với bảng hết hỗ trợ (EoGS), bản tin VMSA chưa vá theo build, chứng chỉ TLS (đọc bằng TLS handshake, mỗi ngày một lần). Hai bảng EoGS / VMSA do admin nhập, ICO không tải gì từ Internet.')}</p>
      ${uiKpiStrip([{ label: 'Hết / sắp hết hỗ trợ', tip: 'ESXi / vCenter có ngày hết hỗ trợ chung (EoGS) trong 180 ngày tới hoặc đã qua; trong 1 năm là THEO DÕI. Ngày EoGS lấy từ bảng admin nhập theo dòng phiên bản.', value: uiNumber(bad('lifecycle')), sub: `${uiNumber(s.lifecycle.warn)} hết trong 1 năm · ${uiNumber(s.noLine)} chưa có trong bảng`, status: uiLevelStatus(s.lifecycle) },
        { label: 'VMSA chưa vá', tip: 'Số bản tin bảo mật VMware (VMSA) mà build hiện tại của host / vCenter còn thấp hơn build đã vá. Một đối tượng thiếu một VMSA tính là một lượt.', value: uiNumber(s.vmsaDistinct), sub: `${uiNumber(s.vmsaHosts)} đối tượng · ${uiNumber(d.vmsa.length)} lượt`, status: uiLevelStatus(s.vmsa) },
        { label: 'Bản vá quá hạn', tip: 'VMSA chưa vá mà số ngày kể từ ngày công bố đã vượt hạn theo CVSS: ≥ 9 trong 14 ngày, ≥ 7 trong 30 ngày, còn lại 90 ngày.', value: uiNumber(s.vmsaOverdue), sub: s.worstOverdueDays === null ? '' : `quá hạn lâu nhất ${uiNumber(s.worstOverdueDays)} ngày` },
        { label: 'Chứng chỉ ≤ 60 ngày', value: uiNumber(bad('certs')), sub: `${uiNumber(s.certs.warn)} cái hết hạn trong 90 ngày · ${uiNumber(s.certs.na)} chưa đọc được${s.certsCheckedAt ? ` · đọc ${uiDateTime(s.certsCheckedAt, 'short')}` : ''}`, status: uiLevelStatus(s.certs) }])}</details>
    ${tl.html}
    <details class="panel lc-admin"${(lcState.admin ?? (!d.eogsTable.length && !d.vmsaTable.length)) ? ' open' : ''}><summary class="panel-title">Bảng hết hỗ trợ (EoGS) và VMSA${admin ? ' (quản trị)' : ''}</summary>
      <p class="muted-sub">EoGS (End of General Support): ngày hãng ngừng hỗ trợ chung. EoTG (End of Technical Guidance): ngày ngừng cả tư vấn kỹ thuật.</p>
      <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Hết hỗ trợ (EoGS)</div>${tools('eogs', 'EoGS')}</div>
        ${lcTable(['Dòng phiên bản', 'Hết hỗ trợ (EoGS)', 'Hết hướng dẫn (EoTG)', 'Ghi chú', ''], eogsRows, 'Chưa có dòng nào.', '', 0, ' data-ui-sort')}
        ${admin ? `<form id="lcEogsForm" data-guard novalidate><div class="form-grid-aligned"><label class="field"><span>Sản phẩm</span><select id="lcProd" data-field="product"><option value="esxi">ESXi</option><option value="vcenter">vCenter</option></select></label>
          <label class="field"><span>Phiên bản</span><input id="lcVer" data-field="version" maxlength="16" placeholder="8.0" required pattern="\\d+(\\.\\d+)*" title="Dạng 8.0 hoặc 8.0.2"></label>
          <label class="field"><span>Hết hỗ trợ (EoGS)</span><input id="lcEogs" data-field="eogs" data-date required></label>
          <label class="field"><span>Hết hướng dẫn (EoTG)</span><input id="lcEotg" data-field="eotg" data-date></label></div>
          <button class="btn btn-primary btn-sm" type="submit">Lưu dòng EoGS</button><p class="src-result" data-lc-msg role="status"></p></form>` : ''}</section>
      <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Bảng VMSA</div>${tools('vmsa', 'VMSA')}</div>
        ${lcTable(['VMSA', '#CVSS', 'Dòng phiên bản', '#Build đã vá', ''], vmsaRows, 'Chưa có dòng nào.', '', 0, ' data-ui-sort')}</section>
    </details>`;
  mount.querySelector('.lc-tl').addEventListener('toggle', (e) => { lcState.tl = e.target.open; });
  mount.querySelector('.lc-admin').addEventListener('toggle', (e) => { lcState.admin = e.target.open; });
  uiSetHashParams({ q: lcState.q });
  for (const [id, key] of [['lcLifeTable', 'lcLife'], ['lcVmsaTable', 'lcVmsa'], ['lcCertTable', 'lcCerts']]) {
    bindSortableHeaders(id, key, () => lcRender(mount));
    highlightSortHeaders(id, key);
  }
  mount.querySelectorAll('#lcLifeTable, #lcCertTable, #lcVmsaTable').forEach(t => uiPhoneRows(t, 10));
  refreshIcons();
  const root = mount.querySelector('[data-lc-tl]'), now = Date.now(), day = 864e5;
  uiTimelineDraw(root, ['Hỗ trợ ESXi', 'Hỗ trợ vCenter', 'Chứng chỉ'], tl.pts, { min: tl.min, max: tl.max, describedBy: 'lcLifeTable lcCertTable', marks: [180, 365].map(n => ({ t: now + n * day, label: `${n} ngày` })) });
}

/* Excel of the three filtered lists (all rows of the filter, not only the 500 drawn). */
const LC_EXPORTS = {
  life: { title: 'Vòng đời ESXi / vCenter', file: 'ICO_Vong_doi_ESXi_vCenter', rows: (d) => d.lifecycle,
    cols: [['level', 'Mức'], ['name', 'Đối tượng'], ['product', 'Loại'], ['vcenter', 'vCenter'], ['cluster', 'Cluster'], ['version', 'Phiên bản'], ['build', 'Build'], ['eogs', 'Hết hỗ trợ (EoGS)'], ['left', 'Còn (ngày)']],
    row: (r) => ({ level: lcLvText(r.level), name: r.name, product: r.productLabel, vcenter: r.vcenterKey, cluster: r.cluster || '', version: r.version || '', build: r.build || '',
      eogs: r.eogs ? uiDate(r.eogs) : 'chưa có trong bảng EoGS', left: lcDays(r) }) },
  vmsa: { title: 'VMSA chưa vá', file: 'ICO_VMSA_chua_va', rows: (d) => d.vmsa,
    cols: [['level', 'Mức'], ['vmsa', 'VMSA'], ['vmsaTitle', 'Tiêu đề'], ['cvss', 'CVSS', 'num1'], ['name', 'Đối tượng'], ['product', 'Loại'], ['vcenter', 'vCenter'], ['cluster', 'Cluster'],
      ['build', 'Build hiện tại'], ['fixed', 'Build đã vá'], ['exposed', 'Đã công bố (ngày)', 'int'], ['due', 'Hạn vá'], ['over', 'Quá hạn (ngày)', 'int']],
    row: (r) => ({ level: lcLvText(r.level), vmsa: r.vmsa, vmsaTitle: r.title || '', cvss: r.cvss, name: r.name, product: r.productLabel, vcenter: r.vcenterKey, cluster: r.cluster || '',
      build: r.build, fixed: r.fixedBuild, exposed: r.exposedDays === null ? '' : r.exposedDays, due: r.patchDue ? uiDate(r.patchDue) : '', over: r.overdue ? lcOverdueDays(r) : '' }) },
  certs: { title: 'Chứng chỉ TLS', file: 'ICO_Chung_chi_TLS', rows: (d) => d.certs,
    cols: [['level', 'Mức'], ['name', 'Nguồn'], ['kind', 'Loại'], ['host', 'Máy chủ'], ['notAfter', 'Hết hạn'], ['left', 'Còn (ngày)', 'int'], ['issuer', 'Bên cấp'], ['self', 'Tự ký'], ['error', 'Lỗi']],
    row: (c) => ({ level: lcLvText(c.level), name: c.name, kind: c.kindLabel, host: `${c.host}:${c.port}`, notAfter: c.error ? '' : uiDate(c.notAfter), left: c.error ? '' : c.daysLeft,
      issuer: c.issuer || '', self: c.selfSigned ? 'Có' : '', error: c.error || '' }) },
};
function lcExport(btn) {
  const x = LC_EXPORTS[btn.dataset.lcList];
  return uiExportList({ btn, filename: x.file, title: x.title, cols: x.cols,
    rows: x.rows(lcState.data).filter(lcMatch).map(x.row), notes: [['Tìm', lcState.q]] });
}

function lcBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const redraw = (d) => { lcState.data = d; lcRender(mount); };
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-lc-q]')) return;
    lcState.q = e.target.value.trim();
    clearTimeout(lcBind.t);
    lcBind.t = setTimeout(() => { const pos = e.target.selectionStart; lcRender(mount); const el = mount.querySelector('[data-lc-q]'); el.focus(); el.setSelectionRange(pos, pos); }, 300);
  });
  mount.addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    if (!uiFormValid(form)) return;
    const body = { product: $('#lcProd').value, version: $('#lcVer').value.trim(), eogs: $('#lcEogs').value, eotg: $('#lcEotg').value };
    try {
      const next = await api.lifecycle.addEogs({ body });
      uiPanelSaved(form);
      redraw(next);
      uiToast(`Đã lưu dòng EoGS ${body.product === 'esxi' ? 'ESXi' : 'vCenter'} ${body.version}.`);
    } catch (err) { if (!uiFieldError(form, err)) uiSetStatus(form.querySelector('[data-lc-msg]'), err.message, 'error'); }
  });
  mount.addEventListener('change', async (e) => {
    const f = e.target.closest('[data-lc-import]');
    if (!f || !f.files.length) return;
    const fd = new FormData();
    fd.append('file', f.files[0], f.files[0].name);
    try {
      const kind = f.dataset.lcImport;
      if (!await uiConfirm(`Thay toàn bộ bảng ${kind === 'eogs' ? 'EoGS' : 'VMSA'} bằng nội dung file ${f.files[0].name}?`, { danger: false, okLabel: 'Thay bảng' })) return;
      redraw(await api.lifecycle.importTable(kind, { body: fd }));
      uiToast(`Đã thay bảng ${kind === 'eogs' ? 'EoGS' : 'VMSA'} bằng ${f.files[0]?.name || 'file đã chọn'}.`);
    } catch (err) { uiFail('Chưa thay được bảng', err); } finally { f.value = ''; }
  });
  mount.addEventListener('click', async (e) => {
    if (e.target.closest('[data-lc-clear]')) { lcState.q = ''; lcRender(mount); return null; }
    const okb = e.target.closest('[data-lc-ok]');
    if (okb) { const i = [...mount.querySelectorAll('[data-lc-ok]')].indexOf(okb); lcState.ok = !lcState.ok; lcRender(mount); mount.querySelectorAll('[data-lc-ok]')[i]?.focus(); return null; }
    if (e.target.closest('[data-lc-go]')) { const to = mount.querySelector('#lcVmsa'); to.scrollIntoView(); to.focus({ preventScroll: true }); return null; }
    const lst = e.target.closest('[data-lc-list]');
    if (lst) { lcExport(lst); return null; }
    const dl = e.target.closest('[data-lc-dl]');
    const tpl = e.target.closest('[data-lc-tpl]');
    try {
      if (dl) return ({ pdf: api.lifecycle.reportPdf, xlsx: api.lifecycle.reportXlsx })[dl.dataset.lcDl].download(undefined, `ICO_Vong_doi_bao_mat.${dl.dataset.lcDl}`);
      if (tpl) return api.lifecycle.template.download(tpl.dataset.lcTpl, undefined, `ICO_mau_${tpl.dataset.lcTpl}.xlsx`);
      if (e.target.closest('[data-lc-scan]')) {
        await lcScan(mount, redraw);
        return null;
      }
      const del = e.target.closest('[data-lc-del]');
      if (del) {
        const [kind, id] = del.dataset.lcDel.split('|'), d = lcState.data;
        const row = (kind === 'eogs' ? d.eogsTable : d.vmsaTable).find(x => String(x.id) === id);
        if (!row || !await uiConfirm(lcDeleteText(kind, row, d), { okLabel: 'Xoá dòng', danger: true })) return null;
        redraw(await api.lifecycle.deleteRow(kind, id));
        // Only EoGS has a single-row write, so only its delete can be undone (a VMSA row comes back by importing the table).
        uiToast(`Đã xoá dòng ${lcRowName(kind, row)}.`, { undo: kind === 'eogs' && (async () => redraw(await api.lifecycle.addEogs({ body: row }))) });
        return null;
      }
    } catch (err) { uiFail(dl || tpl ? 'Chưa tải được file' : 'Chưa xoá được dòng', err); }
    return null;
  });
}

const lcRowName = (kind, r) => (kind === 'eogs' ? `EoGS ${r.product === 'esxi' ? 'ESXi' : 'vCenter'} ${r.version}` : `${r.vmsa} (${r.product === 'esxi' ? 'ESXi' : 'vCenter'} ${r.version})`);
/* What the row is and what changes when it goes: hosts on that version line lose their end-of-support date, VMSA findings disappear. */
function lcDeleteText(kind, r, d) {
  if (kind === 'vmsa') {
    const n = d.vmsa.filter(v => v.vmsa === r.vmsa && v.product === r.product).length;
    return `Xoá dòng ${lcRowName(kind, r)}? ${n ? `${uiNumber(n)} phát hiện chưa vá sẽ biến mất khỏi danh sách.` : 'Không phát hiện nào đang dựa vào dòng này.'} Không hoàn tác được: muốn lấy lại thì nhập lại bảng.`;
  }
  const n = d.lifecycle.filter(x => x.product === r.product && x.line === r.version).length;
  return `Xoá dòng ${lcRowName(kind, r)}? ${n ? `${uiNumber(n)} đối tượng dùng dòng này sẽ thành “không xác định” hạn hỗ trợ.` : 'Không đối tượng nào đang dùng dòng này.'}`;
}

/* Reading the certificates takes a while: the button says so, the result is announced, the focus stays on the button. */
async function lcScan(mount, redraw) {
  const btn = mount.querySelector('[data-lc-scan]');
  btn.disabled = true;
  btn.lastChild.textContent = 'Đang đọc chứng chỉ…';
  try {
    redraw(await api.lifecycle.scanNow());
    const c = lcState.data.certs, bad = c.filter(x => x.error).length;
    uiToast(`Đã đọc ${fmtInt(c.length - bad)} chứng chỉ${bad ? `, ${fmtInt(bad)} chưa đọc được` : ''}.`);
    mount.querySelector('[data-lc-scan]')?.focus();
  } catch (err) {
    btn.disabled = false; btn.lastChild.textContent = 'Đọc lại chứng chỉ';
    uiFail('Chưa đọc được chứng chỉ', err, () => lcScan(mount, redraw));
  }
}
