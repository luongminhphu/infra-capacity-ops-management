/* =========================================================
   Sức khoẻ hạ tầng → Bảo vệ endpoint (Sophos Central, đợt E7) + khối Sophos trên thẻ VM.
   Số liệu từ /api/endpoint (endpoint/service.report) — cùng nguồn với PDF / Excel và Inbox.
   ========================================================= */
const EP_HEALTH = { good: 'Tốt', suspicious: 'Đáng ngờ', bad: 'Xấu', unknown: 'Chưa rõ' };
const epState = { q: '' };

function epVm(v) {
  return v ? xcCiLink(v) : '<span class="muted-sub">không khớp VM nào</span>';
}

/* Why agents are not matched to VMs, from /api/endpoint diagnostics; [] when everything is fine. */
function epDiagnosticNotes(d) {
  const g = d.diagnostics;
  if (!g) return [];
  const notes = [];
  const run = (r, label, effect) => {
    if (r.status === 'ok') return;
    notes.push(r.status === 'never' ? `${label} chưa chạy lần nào → ${effect}.`
      : `${label} ${r.status === 'skipped' ? 'bị bỏ qua' : 'lỗi'} lúc ${uiDateTime(r.startedAt)}${r.error ? `: ${r.error}` : ''} → ${effect}.`);
  };
  run(g.cmdb, 'Dựng sổ CI', 'chưa ghép agent với VM, chưa đối soát');
  run(g.xcheck, 'Đối soát dữ liệu', 'độ phủ VM chưa cập nhật');
  if (g.p01.paused) notes.push(`Quy tắc P01 tạm dừng: ${g.p01.reason}.`);
  else if (!g.p01.enabled) notes.push('Quy tắc P01 đang tắt (Cài đặt → Cảnh báo → Quy tắc đối soát) → không có độ phủ.');
  const n = g.net;
  if (d.kpi.endpoints && !n.endpointsWithMac) notes.push(`Sophos trả MAC cho 0 / ${uiNumber(d.kpi.endpoints)} agent.`);
  if (d.kpi.endpoints && !n.endpointsWithIp) notes.push(`Sophos trả IP cho 0 / ${uiNumber(d.kpi.endpoints)} agent.`);
  if (n.vmsTotal && !n.vmsWithNic) notes.push(`vCenter chưa trả NIC (guest.net) cho VM nào trong ${uiNumber(n.vmsTotal)} VM.`);
  if (!g.matchedVms && d.kpi.endpoints) notes.push('Chưa ghép được agent nào với VM.');
  else if (d.kpi.coveragePct == null && !g.p01.paused && g.p01.enabled) notes.push('Chưa có độ phủ: quy tắc P01 chưa có kết quả.');
  return notes;
}

async function renderEndpointView() {
  const mount = $('#endpointMount');
  if (!mount) return;
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (q.get('q')) epState.q = q.get('q');
  mount.innerHTML = uiLoading();
  let d;
  try { d = await apiRequest('/endpoint'); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (!d.configured) {
    mount.innerHTML = `<section class="panel">${uiIsAdmin()
      ? uiEmpty('Chưa có nguồn Sophos Central — thêm ở Nguồn dữ liệu → “+ Sophos Central”.', '<button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-sources">Mở Nguồn dữ liệu</button>')
      : uiEmpty('Chưa có nguồn Sophos Central — quản trị viên thêm ở Cài đặt → Nguồn dữ liệu.')}</section>`;
    return;
  }
  epState.data = d;
  const k = d.kpi;
  const errs = d.sources.filter(s => s.lastError).map(s => `<li>${uiPill('crit', 'VƯỢT NGƯỠNG', 'Lỗi kết nối')} <b>${esc(s.name)}</b> — ${esc(s.lastError)}</li>`).join('');
  const diag = epDiagnosticNotes(d).map(t => uiNote(t, 'warn')).join('');
  mount.innerHTML = `${d.ownerScope ? uiNote(d.ownerScope) : ''}${diag}${errs ? `<div class="insight-box"><ul class="hw-src-issues">${errs}</ul></div>` : ''}
    ${uiKpiStrip([
      { label: 'Độ phủ VM máy chủ', value: k.coveragePct == null ? '—' : `${uiNumber(k.coveragePct)} %`, sub: `${uiNumber(k.vmsMissing)} VM thiếu agent`,
        status: k.vmsMissing ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined },
      { label: 'Agent', value: uiNumber(k.endpoints), sub: `${uiNumber(k.stale)} mất liên lạc > 7 ngày` },
      { label: 'Không khoẻ', value: uiNumber(k.unhealthy), sub: `${uiNumber(k.tamperOff)} tắt tamper protection`,
        status: k.unhealthy ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined },
      { label: 'Cảnh báo 7 ngày', value: uiNumber(k.alerts7d), sub: `${uiNumber(k.alertsHigh)} mức cao / 30 ngày`,
        status: k.alertsHigh ? { cls: 'crit', text: 'VƯỢT NGƯỠNG' } : undefined },
    ])}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">VM máy chủ chưa có agent (${fmtInt(d.missing.length)})</div>
      <p class="panel-sub">VM Windows / Linux đang chạy quá 7 ngày, không phải appliance, không khớp agent Sophos nào (quy tắc P01).</p></div>
      <div class="panel-toolbar infra-toolbar">
        <button class="btn btn-secondary btn-sm" type="button" data-ep-dl="pdf"><i data-lucide="file-text"></i>Báo cáo PDF</button>
        <button class="btn btn-ghost btn-sm" type="button" data-ep-dl="xlsx"><i data-lucide="sheet"></i>Excel</button></div></div>
      ${d.missing.length ? `<ul class="home-list">${d.missing.map(m => `<li class="home-item"><div class="home-item-main"><p class="home-item-title">${uiLevelPill(m.level)}
        <span class="mono">${esc(m.code)}</span> ${m.vm ? xcCiLink(m.vm) : esc(m.title)}</p></div></li>`).join('')}</ul>` : uiEmpty('Mọi VM máy chủ đang chạy đều có agent.')}</section>
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Agent Sophos</div></div></div>
      <div class="panel-toolbar infra-toolbar dc-filters"><input type="search" id="epQ" placeholder="Tìm máy, VM, IP…" value="${esc(epState.q)}" aria-label="Tìm agent"></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Agent Sophos"><table class="data-table infra-table">
        <caption class="sr-only">Agent Sophos, VM khớp và trạng thái</caption>
        <thead><tr><th>Endpoint</th><th>VM</th><th>Trạng thái</th><th>Tamper</th><th>Liên lạc cuối</th></tr></thead>
        <tbody id="epRows"></tbody></table></div>
      <p class="muted-sub" id="epCount"></p></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Cảnh báo 30 ngày (${fmtInt(d.alerts.length)})</div>
      ${d.alerts.length ? `<ul class="home-list">${d.alerts.slice(0, 200).map(a => `<li class="home-item"><div class="home-item-main"><p class="home-item-title">${uiLevelPill(a.level)} ${esc(a.description || a.type || '')}</p>
        <p class="home-item-detail">${esc(uiDateTime(a.at, 'short'))} · ${a.vm ? epVm(a.vm) : esc(a.hostname || '—')}</p></div></li>`).join('')}</ul>` : uiEmpty('Không có cảnh báo trong 30 ngày.')}</section>`;
  const qi = $('#epQ');
  epList();
  qi.oninput = () => { epState.q = qi.value; uiSetHashParams({ q: epState.q.trim() }); clearTimeout(epState.t); epState.t = setTimeout(epList, 300); };
  mount.querySelectorAll('[data-ep-dl]').forEach(b => {
    b.onclick = () => uiDownload(`${API_BASE}/endpoint/report.${b.dataset.epDl}`, { method: 'GET' }, `ICO_Bao_ve_endpoint.${b.dataset.epDl}`);
  });
  refreshIcons();
}

/* Filter the already loaded agents locally and redraw only the list (the search box keeps focus and caret). */
function epList() {
  const d = epState.data, tb = $('#epRows');
  if (!d || !tb) return;
  const t = epState.q.trim().toLowerCase();
  const list = t ? d.endpoints.filter(e => [e.hostname, e.os, e.vm && e.vm.name, e.vm && e.vm.ip].some(x => String(x || '').toLowerCase().includes(t))) : d.endpoints;
  const rows = list.slice(0, 1000).map(e => `<tr><td><b>${esc(e.hostname || e.endpointId)}</b><span class="muted-sub">${esc(e.os || '—')}</span></td>
      <td>${epVm(e.vm)}</td><td>${uiLevelPill(e.level)} <span class="muted-sub">${esc(EP_HEALTH[e.health] || e.health)}${e.stale ? ' · mất liên lạc' : ''}</span></td>
      <td>${e.tamper === false ? uiLevelPill('bad') + ' tắt' : 'Bật'}</td><td>${esc(uiDateTime(e.lastSeenAt, 'short'))}</td></tr>`).join('');
  tb.innerHTML = rows || uiEmptyRow(5, 'Không có agent khớp bộ lọc.');
  $('#epCount').textContent = `${fmtInt(list.length)} / ${fmtInt(d.endpoints.length)} agent${list.length > 1000 ? ' (hiện 1.000 dòng đầu)' : ''}.`;
}

/* Thẻ VM: agent Sophos (attrs.sophos của CI, do bộ dựng sổ CI ghép). */
function epVmHtml(s, vmName) {
  if (!s) return '';
  const lv = s.health === 'good' && s.tamper !== false ? 'ok' : s.health === 'bad' || s.tamper === false ? 'bad' : 'warn';
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Bảo vệ endpoint (Sophos) ${uiLevelPill(lv)}</div>
    ${enDl([['Sức khoẻ', esc(EP_HEALTH[s.health] || s.health || '—')], ['Tamper protection', s.tamper === false ? 'Tắt' : 'Bật'],
            ['Liên lạc cuối', esc(uiDateTime(s.lastSeen, 'short'))], ['Ghép theo', esc({ mac: 'MAC', hostname: 'tên máy', ip: 'IP' }[s.matchedBy] || '—')]])}
    <a class="btn btn-ghost btn-sm" href="${esc(homeLink('infra-endpoint', `q=${encodeURIComponent(vmName || '')}`))}">Bảo vệ endpoint</a></section>`;
}
