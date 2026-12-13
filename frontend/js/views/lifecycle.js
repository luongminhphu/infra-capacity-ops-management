/* =========================================================
   Sức khoẻ hạ tầng → Vòng đời & bản vá (ICO v2 G9b): ESXi / vCenter vs End of General Support, VMSA not patched, TLS
   certificates. Data: lifecycle (lifecycle/service.report — same numbers as the Excel / PDF and Inbox).
   EoGS / VMSA tables, certificate scan: admin (server-checked). Nothing is fetched from the Internet.
   ========================================================= */
const lcState = { q: '', data: null };
const LC_LV = (lv) => (lv === 'na' ? uiTag('không xác định') : uiLevelPill(lv));
const lcDate = (iso) => (iso ? String(iso).slice(0, 10).split('-').reverse().join('/') : '—');
const lcLvText = (lv) => (lv === 'na' ? 'không xác định' : (UI_LEVELS[lv] || [])[1] || '');
const lcDays = (r) => (r.daysLeft === null ? '—' : r.daysLeft < 0 ? `đã quá ${uiNumber(-r.daysLeft)}` : uiNumber(r.daysLeft));
const lcOverdueDays = (r) => Math.max(0, Math.floor((Date.now() - Date.parse(r.patchDue)) / 864e5));
const lcXlsx = (list) => uiXlsxButton(`data-lc-list="${list}"`);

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

function lcTable(head, rows, empty) {
  return `<div class="table-scroll"><table class="data-table"><thead><tr>${head.map(h => `<th${h.startsWith('#') ? ' class="num"' : ''}>${esc(h.replace(/^#/, ''))}</th>`).join('')}</tr></thead>
    <tbody>${rows.join('') || uiEmptyRow(head.length, empty)}</tbody></table></div>`;
}

function lcObj(r) {
  const link = r.product === 'esxi' ? uiEntityLink('host', r.name, r.vcenterKey) : `<b>${esc(r.name)}</b>`;
  return `${link}<span class="muted-sub">${esc(r.productLabel)} · ${esc(r.vcenterKey)}${r.cluster ? ' · ' + esc(r.cluster) : ''}</span>`;
}

/* Verdict: worst of the three blocks; the sentence names the biggest problems (EoGS, overdue VMSA, certificates). */
function lcVerdict(d) {
  const s = d.summary;
  const bad = (k) => s[k].crit + s[k].bad;
  const blocks = [s.lifecycle, s.vmsa, s.certs];
  if (!blocks.some(b => Object.values(b).some(Boolean)) && !s.noLine) return uiNote('Chưa nhập bảng EoGS / VMSA — nhập ở bảng bên dưới; chứng chỉ được đọc mỗi ngày.');
  const lv = ['crit', 'bad', 'warn'].find(l => blocks.some(b => b[l])) || 'ok';
  const points = [];
  if (s.oldestExposedDays !== null && s.vmsaOverdue) points.push(`VMSA cũ nhất đã phơi nhiễm ${fmtInt(s.oldestExposedDays)} ngày.`);
  if (s.noLine) points.push(`${fmtInt(s.noLine)} đối tượng chưa có dòng phiên bản trong bảng EoGS — bổ sung bảng để tính hạn.`);
  if (s.certs.na) points.push(`${fmtInt(s.certs.na)} chứng chỉ chưa đọc được.`);
  const meta = 'Phiên bản · VMSA · chứng chỉ';
  if (lv === 'ok') return uiVerdict('ok', meta, 'Không có phiên bản hết hỗ trợ hay VMSA quá hạn.', points, 'Kết luận vòng đời');
  const parts = [[bad('lifecycle'), 'host / vCenter hết hoặc sắp hết hỗ trợ chung'], [s.overdueHosts, `host / vCenter thiếu bản vá quá hạn (${fmtInt(s.overdueVmsa)} VMSA)`], [bad('certs'), 'chứng chỉ hết hạn trong 60 ngày']]
    .filter(([n]) => n).map(([n, t]) => `${fmtInt(n)} ${t}`);
  return uiVerdict(lv, meta, parts.length ? `${parts.join(', ')}.` : 'Có mục cần theo dõi: hỗ trợ sắp hết hoặc chứng chỉ sắp hết hạn trong 90 ngày.', points, 'Kết luận vòng đời');
}

function lcRender(mount) {
  const d = lcState.data, s = d.summary, admin = uiIsAdmin();
  const bad = (k) => s[k].crit + s[k].bad;
  const life = d.lifecycle.filter(lcMatch).slice(0, 500).map(r => `<tr><td>${LC_LV(r.level)}</td><td>${lcObj(r)}</td>
      <td>${esc(r.version || '—')}<span class="muted-sub">build ${esc(r.build || '—')}</span></td>
      <td>${r.eogs ? lcDate(r.eogs) : '<span class="muted-sub">chưa có trong bảng EoGS</span>'}</td>
      <td class="num">${lcDays(r)}</td></tr>`);
  const vmsa = d.vmsa.filter(lcMatch).slice(0, 500).map(r => `<tr><td>${LC_LV(r.level)}</td><td><b>${esc(r.vmsa)}</b><span class="muted-sub">${esc(r.title || '')}</span></td>
      <td class="num">${uiNumber(r.cvss, 1)}</td><td>${lcObj(r)}</td><td class="num">${esc(r.build)} → ${esc(r.fixedBuild)}</td>
      <td class="num">${r.exposedDays === null ? '—' : uiNumber(r.exposedDays)}</td>
      <td>${r.patchDue ? lcDate(r.patchDue) : '—'}${r.overdue ? `<span class="muted-sub">quá ${uiNumber(lcOverdueDays(r))} ngày</span>` : ''}</td></tr>`);
  const certs = d.certs.filter(lcMatch).map(c => `<tr><td>${LC_LV(c.level)}</td><td><b>${esc(c.name)}</b><span class="muted-sub">${esc(c.kindLabel)}</span></td>
      <td class="mono">${esc(c.host)}:${esc(c.port)}</td>
      <td>${c.error ? `<span class="muted-sub">${esc(c.error)}</span>` : `${lcDate(c.notAfter)}<span class="muted-sub">còn ${uiNumber(c.daysLeft)} ngày</span>`}</td>
      <td>${esc(c.issuer || '—')}${c.selfSigned ? ' ' + uiTag('tự ký') : ''}</td></tr>`);
  const del = (kind, id, label) => (admin ? `<button class="btn btn-ghost btn-sm" type="button" data-lc-del="${kind}|${esc(id)}" aria-label="Xoá dòng ${esc(kind === 'eogs' ? 'EoGS' : 'VMSA')} ${esc(label)}">Xoá</button>` : '');
  const eogsRows = d.eogsTable.map(e => `<tr><td>${esc(e.product === 'esxi' ? 'ESXi' : 'vCenter')} ${esc(e.version)}</td><td>${lcDate(e.eogs)}</td>
      <td>${lcDate(e.eotg)}</td><td class="wrap">${esc(e.note || '')}</td><td>${del('eogs', e.id, `${e.product} ${e.version}`)}</td></tr>`);
  const vmsaRows = d.vmsaTable.map(a => `<tr><td><b>${esc(a.vmsa)}</b><span class="muted-sub">${esc(a.title || '')}</span></td><td class="num">${uiNumber(a.cvss, 1)}</td>
      <td>${esc(a.product === 'esxi' ? 'ESXi' : 'vCenter')} ${esc(a.version)}</td><td class="num">${esc(a.fixedBuild)}</td><td>${del('vmsa', a.id, a.vmsa)}</td></tr>`);
  const tools = (kind, label) => admin ? `<div class="panel-toolbar">
      <button class="btn btn-ghost btn-sm" type="button" data-lc-tpl="${kind}"><i data-lucide="download"></i>File mẫu</button>
      <label class="btn btn-secondary btn-sm"><i data-lucide="upload"></i>Nhập ${label} (.xlsx)<input type="file" accept=".xlsx" data-lc-import="${kind}" hidden></label></div>` : '';
  mount.innerHTML = `${lcVerdict(d)}<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Vòng đời &amp; bản vá</div>
      <p class="panel-sub">Phiên bản ESXi / vCenter so với bảng hết hỗ trợ (EoGS), bản tin bảo mật VMSA chưa vá theo build, và chứng chỉ TLS của mọi nguồn (đọc bằng TLS handshake, mỗi ngày một lần). Hai bảng EoGS / VMSA do admin nhập — ICO không tải gì từ Internet.</p></div>
      <div class="panel-toolbar">${admin ? '<button class="btn btn-ghost btn-sm" type="button" data-lc-scan><i data-lucide="refresh-cw"></i>Đọc lại chứng chỉ</button>' : ''}
        <button class="btn btn-secondary btn-sm" type="button" data-lc-dl="pdf"><i data-lucide="file-text"></i>PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-lc-dl="xlsx"><i data-lucide="sheet"></i>Excel</button></div></div>
      ${uiKpiStrip([{ label: 'Hết / sắp hết hỗ trợ', tip: 'ESXi / vCenter có ngày hết hỗ trợ chung (EoGS) trong 180 ngày tới hoặc đã qua; trong 1 năm là THEO DÕI. Ngày EoGS lấy từ bảng admin nhập theo dòng phiên bản.', value: uiNumber(bad('lifecycle')), sub: `${uiNumber(s.lifecycle.warn)} trong 1 năm · ${uiNumber(s.noLine)} chưa có trong bảng`, status: uiLevelStatus(s.lifecycle) },
        { label: 'VMSA chưa vá', tip: 'Số bản tin bảo mật VMware (VMSA) mà build hiện tại của host / vCenter còn thấp hơn build đã vá. Lượt = cặp đối tượng × VMSA.', value: uiNumber(s.vmsaDistinct), sub: `${uiNumber(s.vmsaHosts)} đối tượng · ${uiNumber(d.vmsa.length)} lượt`, status: uiLevelStatus(s.vmsa) },
        { label: 'Lượt thiếu vá quá hạn', tip: 'VMSA chưa vá mà số ngày kể từ ngày công bố đã vượt hạn theo CVSS: ≥ 9 trong 14 ngày, ≥ 7 trong 30 ngày, còn lại 90 ngày.', value: uiNumber(s.vmsaOverdue), status: s.vmsaOverdue ? uiLevelStatus({ crit: 1 }) : undefined, sub: s.oldestExposedDays === null ? '' : `cũ nhất ${uiNumber(s.oldestExposedDays)} ngày` },
        { label: 'Chứng chỉ ≤ 60 ngày', value: uiNumber(bad('certs')), sub: `${uiNumber(s.certs.warn)} ≤ 90 ngày`, status: uiLevelStatus(s.certs) },
        { label: 'Chứng chỉ chưa đọc được', value: uiNumber(s.certs.na), sub: s.certsCheckedAt ? `đọc lúc ${uiDateTime(s.certsCheckedAt, 'short')}` : 'chưa đọc lần nào' }])}
      <div class="form-grid-aligned"><label class="field"><span>Tìm</span><input type="search" data-lc-q value="${esc(lcState.q)}" maxlength="120" placeholder="host, vCenter, VMSA, build"></label></div></section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Vòng đời ESXi / vCenter</div><div class="panel-toolbar">${lcXlsx('life')}</div></div>
      ${lcTable(['Mức', 'Đối tượng', 'Phiên bản', 'Hết hỗ trợ (EoGS)', '#Còn (ngày)'], life, 'Không có host / vCenter khớp.')}</section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">VMSA chưa vá</div><div class="panel-toolbar">${lcXlsx('vmsa')}</div></div>
      <p class="panel-sub">Hạn vá theo CVSS: ≥ 9 trong 14 ngày, ≥ 7 trong 30 ngày, còn lại 90 ngày kể từ ngày công bố. Số ngày phơi nhiễm tính từ ngày công bố VMSA (ICO không biết ngày host bắt đầu thiếu bản vá).</p>
      ${lcTable(['Mức', 'VMSA', '#CVSS', 'Đối tượng', '#Build hiện tại → đã vá', '#Phơi nhiễm (ngày)', 'Hạn vá'], vmsa, d.vmsaTable.length ? 'Không có VMSA chưa vá.' : 'Chưa nhập bảng VMSA.')}</section>
    <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Chứng chỉ TLS</div><div class="panel-toolbar">${lcXlsx('certs')}</div></div>
      ${lcTable(['Mức', 'Nguồn', 'Máy chủ', 'Hết hạn', 'Bên cấp'], certs, 'Chưa có chứng chỉ nào được đọc.')}</section>
    <div class="sr-two">
      <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Bảng EoGS</div>${tools('eogs', 'EoGS')}</div>
        ${lcTable(['Dòng phiên bản', 'EoGS', 'EoTG', 'Ghi chú', ''], eogsRows, 'Chưa có dòng nào.')}
        ${admin ? `<div class="form-grid-aligned"><label class="field"><span>Sản phẩm</span><select id="lcProd"><option value="esxi">ESXi</option><option value="vcenter">vCenter</option></select></label>
          <label class="field"><span>Phiên bản</span><input id="lcVer" maxlength="16" placeholder="8.0"></label>
          <label class="field"><span>EoGS</span><input id="lcEogs" data-date></label>
          <label class="field"><span>EoTG</span><input id="lcEotg" data-date></label></div>
          <button class="btn btn-primary btn-sm" type="button" data-lc-add-eogs>Lưu dòng EoGS</button>` : ''}</section>
      <section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">Bảng VMSA</div>${tools('vmsa', 'VMSA')}</div>
        ${lcTable(['VMSA', '#CVSS', 'Dòng phiên bản', '#Build đã vá', ''], vmsaRows, 'Chưa có dòng nào.')}</section>
    </div>`;
  refreshIcons();
}

/* Excel of the three filtered lists (all rows of the filter, not only the 500 drawn). */
const LC_EXPORTS = {
  life: { title: 'Vòng đời ESXi / vCenter', file: 'ICO_Vong_doi_ESXi_vCenter', rows: (d) => d.lifecycle,
    cols: [['level', 'Mức'], ['name', 'Đối tượng'], ['product', 'Loại'], ['vcenter', 'vCenter'], ['cluster', 'Cluster'], ['version', 'Phiên bản'], ['build', 'Build'], ['eogs', 'Hết hỗ trợ (EoGS)'], ['left', 'Còn (ngày)']],
    row: (r) => ({ level: lcLvText(r.level), name: r.name, product: r.productLabel, vcenter: r.vcenterKey, cluster: r.cluster || '', version: r.version || '', build: r.build || '',
      eogs: r.eogs ? lcDate(r.eogs) : 'chưa có trong bảng EoGS', left: lcDays(r) }) },
  vmsa: { title: 'VMSA chưa vá', file: 'ICO_VMSA_chua_va', rows: (d) => d.vmsa,
    cols: [['level', 'Mức'], ['vmsa', 'VMSA'], ['vmsaTitle', 'Tiêu đề'], ['cvss', 'CVSS', 'num1'], ['name', 'Đối tượng'], ['product', 'Loại'], ['vcenter', 'vCenter'], ['cluster', 'Cluster'],
      ['build', 'Build hiện tại'], ['fixed', 'Build đã vá'], ['exposed', 'Phơi nhiễm (ngày)', 'int'], ['due', 'Hạn vá'], ['over', 'Quá hạn (ngày)', 'int']],
    row: (r) => ({ level: lcLvText(r.level), vmsa: r.vmsa, vmsaTitle: r.title || '', cvss: r.cvss, name: r.name, product: r.productLabel, vcenter: r.vcenterKey, cluster: r.cluster || '',
      build: r.build, fixed: r.fixedBuild, exposed: r.exposedDays === null ? '' : r.exposedDays, due: r.patchDue ? lcDate(r.patchDue) : '', over: r.overdue ? lcOverdueDays(r) : '' }) },
  certs: { title: 'Chứng chỉ TLS', file: 'ICO_Chung_chi_TLS', rows: (d) => d.certs,
    cols: [['level', 'Mức'], ['name', 'Nguồn'], ['kind', 'Loại'], ['host', 'Máy chủ'], ['notAfter', 'Hết hạn'], ['left', 'Còn (ngày)', 'int'], ['issuer', 'Bên cấp'], ['self', 'Tự ký'], ['error', 'Lỗi']],
    row: (c) => ({ level: lcLvText(c.level), name: c.name, kind: c.kindLabel, host: `${c.host}:${c.port}`, notAfter: c.error ? '' : lcDate(c.notAfter), left: c.error ? '' : c.daysLeft,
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
  mount.addEventListener('change', async (e) => {
    const f = e.target.closest('[data-lc-import]');
    if (!f || !f.files.length) return;
    const fd = new FormData();
    fd.append('file', f.files[0], f.files[0].name);
    try {
      const kind = f.dataset.lcImport;
      if (!await uiConfirm(`Thay toàn bộ bảng ${kind === 'eogs' ? 'EoGS' : 'VMSA'} bằng nội dung file ${f.files[0].name}?`, { danger: false })) return;
      redraw(await api.lifecycle.importTable(kind, { body: fd }));
    } catch (err) { uiAlert(err.message); } finally { f.value = ''; }
  });
  mount.addEventListener('click', async (e) => {
    const lst = e.target.closest('[data-lc-list]');
    if (lst) { lcExport(lst); return null; }
    const dl = e.target.closest('[data-lc-dl]');
    const tpl = e.target.closest('[data-lc-tpl]');
    try {
      if (dl) return ({ pdf: api.lifecycle.reportPdf, xlsx: api.lifecycle.reportXlsx })[dl.dataset.lcDl].download(undefined, `ICO_Vong_doi_bao_mat.${dl.dataset.lcDl}`);
      if (tpl) return api.lifecycle.template.download(tpl.dataset.lcTpl, undefined, `ICO_mau_${tpl.dataset.lcTpl}.xlsx`);
      if (e.target.closest('[data-lc-scan]')) {
        e.target.closest('[data-lc-scan]').disabled = true;
        return redraw(await api.lifecycle.scanNow());
      }
      if (e.target.closest('[data-lc-add-eogs]')) {
        if (!uiDatesValid(e.target.closest('dialog, form, section, .panel'))) return;
        return redraw(await api.lifecycle.addEogs({ body: {
          product: $('#lcProd').value, version: $('#lcVer').value.trim(), eogs: $('#lcEogs').value, eotg: $('#lcEotg').value } }));
      }
      const del = e.target.closest('[data-lc-del]');
      if (del && await uiConfirm('Xoá dòng này khỏi bảng?')) {
        const [kind, id] = del.dataset.lcDel.split('|');
        return redraw(await api.lifecycle.deleteRow(kind, id));
      }
    } catch (err) { uiAlert(err.message); }
    return null;
  });
}
