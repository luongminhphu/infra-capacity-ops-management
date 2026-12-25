/* =========================================================
   Bảo mật & tuân thủ → Bảo vệ endpoint (Sophos Central, đợt E7) + khối Sophos trên thẻ VM.
   Số liệu từ endpoint (endpoint/service.report) — cùng nguồn với PDF / Excel và Inbox.
   ========================================================= */
const EP_HEALTH = { good: 'Tốt', suspicious: 'Đáng ngờ', bad: 'Xấu', unknown: 'Chưa rõ' };
const epState = { q: '', m: '', h: '' };
const EP_BY = { mac: 'MAC', hostname: 'tên máy', fqdn: 'FQDN', ip: 'IP', ipam: 'IPAM', pin: 'ghép tay' };
const EP_HEALTH_FILTERS = [['', 'Mọi mức sức khoẻ'], ['attn', 'Cần xử lý'], ['bad', 'Không khoẻ'], ['tamper', 'Chống gỡ agent tắt'], ['stale', 'Mất liên lạc']];
const EP_HEALTH_TEST = {
  attn: e => e.level !== 'ok', bad: e => e.health === 'bad' || e.health === 'suspicious', tamper: e => e.tamper === false, stale: e => e.stale,
};
const EP_LEVEL_RANK = { crit: 0, bad: 1, warn: 2, ok: 3 };
const EP_STATE_TAG = { ambiguous: 'Nhiều ứng viên', none: 'Không ứng viên', workstation: 'Máy trạm', pending: 'Chưa tính' };
const EP_MATCH_FILTERS = [['', 'Mọi trạng thái ghép'], ['unmatched', 'Cần ghép tay'], ['matched', 'Đã ghép'], ['pinned', 'Ghép tay'], ['ambiguous', 'Nhiều ứng viên'],
  ['none', 'Không ứng viên'], ['workstation', 'Máy trạm'], ['pending', 'Chưa tính']];
const EP_ALERT_SHOWN = 200;
const EP_UNMATCHED = ['ambiguous', 'none'];
const epBy = (l) => (Array.isArray(l) ? l : l ? [l] : []).map(x => EP_BY[x] || x).join(' · ');

/* "(64-bit)" stays on one line. */
const epOs = (os) => esc(os || '—').replace(/ (\([^)]*\))$/, ' <span class="ep-nw">$1</span>');

function epVm(v) {
  return v ? xcCiLink(v) : '<span class="muted-sub">không khớp VM nào</span>';
}

/* Why agents are not matched to VMs, from endpoint diagnostics; [] when everything is fine. */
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
  if (g.p01.paused) notes.push(`Quy tắc thiếu agent (P01) tạm dừng: ${g.p01.reason}.`);
  else if (!g.p01.enabled) notes.push('Quy tắc thiếu agent (P01) đang tắt (Cài đặt → Đối soát & mô phỏng → Quy tắc đối soát) → không có độ phủ.');
  const n = g.net;
  if (d.kpi.endpoints && !n.endpointsWithMac) notes.push(`Sophos trả MAC cho 0 / ${uiNumber(d.kpi.endpoints)} agent.`);
  if (d.kpi.endpoints && !n.endpointsWithIp) notes.push(`Sophos trả IP cho 0 / ${uiNumber(d.kpi.endpoints)} agent.`);
  if (n.vmsTotal && !n.vmsWithNic) notes.push(`vCenter chưa trả NIC (guest.net) cho VM nào trong ${uiNumber(n.vmsTotal)} VM.`);
  if (!g.matchedVms && d.kpi.endpoints) notes.push('Chưa ghép được agent nào với VM.');
  else if (d.kpi.coveragePct == null && !g.p01.paused && g.p01.enabled) notes.push('Chưa có độ phủ: quy tắc thiếu agent (P01) chưa có kết quả.');
  return notes;
}

async function renderEndpointView() {
  const mount = $('#endpointMount');
  if (!mount) return;
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  if (q.get('q')) epState.q = q.get('q');
  epState.m = q.get('m') || '';
  epState.h = q.get('h') || '';
  mount.innerHTML = uiLoading();
  let d;
  try { d = await api.endpoint.endpointReport({ cache: { onFresh: apiFreshRedraw(mount, renderEndpointView) } }); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (!d.configured) {
    mount.innerHTML = `<section class="panel">${uiIsAdmin()
      ? uiEmpty('Chưa có nguồn Sophos Central — thêm ở Nguồn dữ liệu → “Thêm nguồn”.', '<button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-sources">Mở Nguồn dữ liệu</button>')
      : uiEmpty('Chưa có nguồn Sophos Central — quản trị viên thêm ở Cài đặt → Nguồn dữ liệu.')}</section>`;
    return;
  }
  epState.data = d;
  const k = d.kpi;
  const errs = d.sources.filter(s => s.lastError).map(s => `<li>${uiPill('crit', 'VƯỢT NGƯỠNG', 'Lỗi kết nối')} <b>${esc(s.name)}</b> — ${esc(s.lastError)}</li>`).join('');
  const ms = d.matchSummary || {}, unmatched = EP_UNMATCHED.reduce((n, x) => n + (ms[x] || 0), 0);
  const orphans = uiCanEdit('security') && (d.pinsOrphan || []).length ? `<section class="panel">${uiNote(`${d.pinsOrphan.length} ghép tay không còn endpoint tương ứng:`, 'warn')}
    <ul class="home-list">${d.pinsOrphan.map(o => `<li class="home-item"><div class="home-item-main"><p class="home-item-title">${esc(o.endpointId)} → ${esc(o.vm)}
      <button class="btn btn-ghost btn-sm" type="button" data-ep-unpin="${esc(o.sourceKey)}|${esc(o.endpointId)}">Bỏ ghép tay</button></p>
      <p class="home-item-detail">${esc(o.reason || '')}${o.createdBy ? ` · bởi ${esc(o.createdBy)}` : ''}</p></div></li>`).join('')}</ul></section>` : '';
  const notes = [d.note, ...epDiagnosticNotes(d)].filter(Boolean), noCover = k.coveragePct == null, noServers = !k.vmsServers;
  const act = k.alertsActive, sick = k.unhealthy + k.tamperOff;
  const threats = d.alerts.filter(a => a.level === 'crit'), live = threats.filter(a => !a.blocked), held = threats.length - live.length;
  const first = live[0] || d.alerts[0], miss = d.missing[0];
  const who = (list) => { const names = [...new Set(list.map(a => a.vm?.name || a.hostname).filter(Boolean))]; return names.length > 1 ? `${names[0]} và ${uiNumber(names.length - 1)} máy khác` : names[0] || ''; };
  const on = (x) => (x ? `: ${x}` : '');      // the heaviest item only; the KPI strip carries the other counts
  // What still needs a person comes first; what Sophos already stopped is counted apart, so it is not read as open.
  const threatText = live.length
    ? `${uiNumber(live.length)} ${live.every(a => /malware/i.test(a.category || '')) ? 'mã độc' : 'cảnh báo mức cao'} chưa xử lý trên ${who(live)}${held ? `; ${uiNumber(held)} đã chặn nhưng lặp lại` : ''}`
    : `${uiNumber(held)} cảnh báo mức cao đã chặn nhưng lặp lại trên ${who(threats)}`;
  const parts = [[act, threatText],
    [sick, `${uiNumber(k.unhealthy)} agent không khoẻ, ${uiNumber(k.tamperOff)} tắt chống gỡ agent`],
    [k.vmsMissing, `${uiNumber(k.vmsMissing)} VM thiếu agent${on(miss && (miss.vm?.name || miss.title))}`], [unmatched, `${uiNumber(unmatched)} agent cần ghép tay`]].filter(p => p[0]);
  const level = act ? 'crit' : sick || k.vmsMissing ? 'bad' : unmatched || k.stale || noCover ? 'warn' : 'ok';
  const text = parts.length ? `${parts[0][1]}.` : noServers ? 'Không có cảnh báo cần xử lý, agent đều khoẻ.' : 'Mọi VM máy chủ có agent khoẻ, không có cảnh báo cần xử lý.';
  const hot = first?.vm, go = (key, label) => `<button class="btn btn-primary btn-sm" type="button" data-ep-kpi="${key}">${esc(label)}</button>`;
  // ICO only reads Sophos: the next step is named, the handling happens in Sophos Central.
  const step = live.length ? 'Việc cần làm: cách ly máy, quét toàn bộ rồi xử lý cảnh báo trong Sophos Central.'
    : held ? 'Việc cần làm: tìm nguồn lây (file, email, tài khoản) của cảnh báo đã chặn trong Sophos Central.' : '';
  const action = act && hot ? `<button class="btn btn-primary btn-sm" type="button" data-ep-see="${esc(hot.name)}">Xem cảnh báo của ${esc(hot.name)}</button>`
    : act ? go('alerts', 'Xem cảnh báo') : sick ? go(k.unhealthy ? 'bad' : 'tamper', `Xem ${uiNumber(sick)} agent cần xử lý`)
      : k.vmsMissing ? go('missing', `Xem ${uiNumber(k.vmsMissing)} VM thiếu agent`) : unmatched ? go('match', `Ghép tay ${uiNumber(unmatched)} agent`) : '';
  const verdict = uiVerdict(level, 'Sophos Central', noCover ? `Chưa tính được độ phủ: ${notes.length ? 'xem lý do bên dưới' : 'chưa có kết quả đối soát'}. ${text}` : text,
    [step, ...notes].filter(Boolean), 'Kết luận bảo vệ endpoint', action);
  const kpiBtn = (key, text) => `<button type="button" class="link-btn" data-ep-kpi="${key}">${esc(text)}</button>`;
  mount.innerHTML = `${verdict}${d.ownerScope ? uiNote(d.ownerScope) : ''}${errs ? `<div class="insight-box"><ul class="hw-src-issues">${errs}</ul></div>` : ''}
    <section class="panel" id="epTable"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Agent Sophos</div></div></div>
      ${uiListBar({ qAttr: 'id="epQ"', q: epState.q, placeholder: 'Máy, VM, IP…', extra: uiPhoneFold(`${uiSelectField('epH', 'Sức khoẻ', EP_HEALTH_FILTERS.map(([v, t]) => uiOption(v, t, epState.h)).join(''))}
        ${uiSelectField('epM', 'Ghép VM', EP_MATCH_FILTERS.map(([v, t]) => uiOption(v, t, epState.m)).join(''))}
        ${uiMoreMenu([{ attr: 'data-ep-dl="pdf"', label: 'Bảo vệ endpoint (PDF)' }, { attr: 'data-ep-dl="xlsx"', label: 'Bảo vệ endpoint (Excel)' },
          { attr: 'id="epXlsx"', label: 'Danh sách agent đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' })}`, { active: (epState.h ? 1 : 0) + (epState.m ? 1 : 0) }) })}
      <div id="epFilterLine"></div>
      <div class="table-scroll table-scroll-flat ep-scroll" role="region" tabindex="0" aria-label="Agent Sophos"><table class="data-table infra-table ep-table" id="epTableEl">
        <caption class="sr-only">Agent Sophos, VM khớp và trạng thái</caption>
        <thead><tr><th data-key="host">Endpoint</th><th data-key="vm">VM${uiInfo('Ghép agent ↔ VM theo điểm: MAC 100, FQDN 60, tên máy 40, IP 30.', 'Ghép agent ↔ VM')}</th><th data-key="level">Trạng thái</th>
          <th data-key="seen">Liên lạc cuối</th></tr></thead>
        <tbody id="epRows"></tbody></table></div>
      <p class="muted-sub" id="epCount"></p></section>
    <details class="panel" id="epAlerts"${live.length ? ' open' : ''}><summary class="panel-title">Cảnh báo 30 ngày (${fmtInt(k.alerts30d)})</summary>
      ${d.alerts.length ? `${uiListFold(epAlertGroups(d.alerts.slice(0, EP_ALERT_SHOWN)).map(epAlertHtml), 'máy')}${k.alerts30d > EP_ALERT_SHOWN ? `<p class="muted-sub">Hiện ${uiNumber(EP_ALERT_SHOWN)} / ${uiNumber(k.alerts30d)} cảnh báo (mức nặng nhất, mới nhất trước). Báo cáo PDF / Excel có tối đa 500 dòng.</p>` : ''}` : uiEmpty('Không có cảnh báo trong 30 ngày.')}</details>
    ${d.missing.length ? `<details class="panel" id="epMissing"><summary class="panel-title">VM máy chủ chưa có agent (${fmtInt(k.vmsMissing ?? d.missing.length)})</summary>
      <p class="panel-sub">VM Windows / Linux đang chạy quá ${uiNumber(d.newDays)} ngày, không phải appliance, không khớp agent Sophos nào (quy tắc đối soát P01).</p>
      ${uiCanEdit('security') ? `<div class="dc-bulk bulk-bar" data-ep-gap-bar><label class="infra-check"><input type="checkbox" data-ep-gap-all> Chọn mọi VM</label>
        <button class="btn btn-primary btn-sm" type="button" data-ep-gap-go disabled>Xử lý VM đã chọn ở Agent tiêu chuẩn</button></div>` : ''}
      ${uiListFold(d.missing.map(m => `<li class="home-item">${uiCanEdit('security') && m.vm ? `<input type="checkbox" data-ep-gap="${m.vm.id}" aria-label="${esc(`Chọn ${m.vm.name}`)}">` : ''}<div class="home-item-main"><p class="home-item-title">${uiLevelPill(m.level)}
        ${m.vm ? xcCiLink(m.vm) : esc(m.title)}${m.code ? ` <span class="muted-sub">mã đối soát ${esc(m.code)}</span>` : ''}</p></div></li>`), 'VM')}</details>`
      : `<div id="epMissing">${uiNote(noServers ? 'Chưa có VM máy chủ nào ghép được agent — độ phủ chưa tính được.' : `Mọi VM máy chủ đang chạy đều có agent (${uiNumber(k.vmsProtected)} / ${uiNumber(k.vmsServers)} VM).`)}</div>`}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Số liệu độ phủ và agent</div>
    ${uiKpiStrip([
      { label: 'Độ phủ VM máy chủ', value: k.coveragePct == null ? '—' : `${uiNumber(k.coveragePct)}\u00a0%`, subHtml: k.coveragePct == null ? (d.note ? 'chưa tính được — xem ghi chú phía trên' : 'chưa có VM máy chủ')
        : `${kpiBtn('missing', `Có agent ${uiNumber(k.vmsProtected)} / ${uiNumber(k.vmsServers)} VM`)}<span class="muted-sub">Mức theo độ phủ: an toàn từ 95\u00a0%, theo dõi từ 85\u00a0%, cảnh báo từ 70\u00a0%</span>`,
        tip: 'Tỷ lệ VM máy chủ đang chạy (không phải appliance) khớp một agent Sophos. VM thiếu agent do quy tắc P01 tìm ra.',
        status: k.coverageLevel ? { cls: k.coverageLevel, text: uiLevelText(k.coverageLevel) } : undefined },
      { label: 'Agent', value: uiNumber(k.endpoints), subHtml: kpiBtn('stale', `${uiNumber(k.stale)} mất liên lạc > 7 ngày`) },
      { label: 'Không khoẻ', value: uiNumber(k.unhealthy), subHtml: `${kpiBtn('bad', 'Xem agent không khoẻ')} · ${kpiBtn('tamper', `${uiNumber(k.tamperOff)} tắt chống gỡ agent`)}`,
        tip: 'Chống gỡ agent (Tamper Protection) chặn người dùng hoặc mã độc tắt / sửa agent. Tắt đi là rủi ro dù agent vẫn “Tốt”.',
        status: k.unhealthy ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined },
      { label: 'Cảnh báo 30 ngày', value: uiNumber(k.alerts30d), subHtml: kpiBtn('alerts', `${uiNumber(live.length)} chưa xử lý · ${uiNumber(held)} đã chặn, lặp lại · ${uiNumber(k.alertsHigh)} mức cao`),
        tip: 'Mức cao đã được Sophos chặn / dọn chỉ là THEO DÕI, trừ khi cùng máy có từ 2 cảnh báo mức cao trong 7 ngày.',
        status: act ? { cls: 'crit', text: 'VƯỢT NGƯỠNG' } : undefined },
      { label: 'Ghép agent ↔ VM', value: uiNumber((ms.matched || 0) + (ms.pinned || 0)), tip: 'Ghép theo điểm: MAC 100, FQDN 60, tên máy 40, IP 30. Đúng một VM cao nhất thì ghép; nhiều VM cùng điểm thì chờ ghép tay.',
        subHtml: kpiBtn('match', `${uiNumber(ms.ambiguous || 0)} nhiều ứng viên · ${uiNumber(ms.none || 0)} không ứng viên · ${uiNumber(ms.workstation || 0)} máy trạm · ${uiNumber(ms.pending || 0)} chưa tính`),
        status: unmatched ? { cls: 'warn', text: 'THEO DÕI' } : undefined },
    ])}
    <p class="muted-sub">“Có agent” gồm cả VM có agent nhưng đang mất liên lạc; <a href="#/security/agents" data-nav-link="ops-conform">Agent tiêu chuẩn</a> không tính các VM đó là Đạt.</p></section>${orphans}`;
  const qi = $('#epQ');
  epList();
  qi.oninput = () => { epState.q = qi.value; uiSetHashParams({ q: epState.q.trim() }); clearTimeout(epState.t); epState.t = setTimeout(epList, 300); };
  mount.querySelectorAll('[data-ep-dl]').forEach(b => {
    b.onclick = () => ({ pdf: api.endpoint.reportPdf, xlsx: api.endpoint.reportXlsx })[b.dataset.epDl].download(undefined, `ICO_Bao_ve_endpoint.${b.dataset.epDl}`);
  });
  $('#epXlsx').onclick = epExport;
  $('#epM').onchange = (ev) => { epState.m = ev.target.value; uiSetHashParams({ m: epState.m }); epList(); };
  $('#epH').onchange = (ev) => { epState.h = ev.target.value; uiSetHashParams({ h: epState.h }); epList(); };
  mount.onclick = epClick;
  mount.onchange = epGapChange;
  refreshIcons();
}

/* After a redraw, put the focus back on the agent's row (or the table when the filter hides it). */
function epFocusRow(id) {
  const tr = [...document.querySelectorAll('#epRows [data-ep-row]')].find(r => r.dataset.epRow === id);
  (tr || $('#epTable .table-scroll'))?.focus();
}

/* KPI link → filter the table (or scroll to its block). Keeps the select boxes and the hash in step. */
const EP_KPI = { bad: { h: 'bad', m: '' }, tamper: { h: 'tamper', m: '' }, stale: { h: 'stale', m: '' }, match: { h: '', m: 'unmatched' } };
function epKpi(key) {
  const f = EP_KPI[key];
  if (f) {
    Object.assign(epState, f); $('#epH').value = f.h; $('#epM').value = f.m;
    uiSetHashParams({ h: f.h, m: f.m }); epList();
  }
  const to = $(f ? '#epTable' : key === 'alerts' ? '#epAlerts' : '#epMissing');
  if (to?.tagName === 'DETAILS') to.open = true;
  to?.scrollIntoView({ block: 'start' });
}

/* Ticked VMs of the "no agent" list; the bulk actions (exempt, appliance) live on Agent tiêu chuẩn, so the picks go there. */
const epGapPicked = () => [...document.querySelectorAll('[data-ep-gap]:checked')].map(x => Number(x.dataset.epGap));
function epGapChange(ev) {
  const all = ev.target.closest('[data-ep-gap-all]');
  if (all) document.querySelectorAll('[data-ep-gap]').forEach(x => { x.checked = all.checked; });
  else if (!ev.target.closest('[data-ep-gap]')) return;
  const n = epGapPicked().length, btn = $('[data-ep-gap-go]');
  btn.disabled = !n;
  $('[data-ep-gap-bar]').classList.toggle('active', n > 0);      // floats only while something is ticked
  btn.textContent = n ? `Xử lý ${uiNumber(n)} VM ở Agent tiêu chuẩn` : 'Xử lý VM đã chọn ở Agent tiêu chuẩn';
}

/* Delegated clicks of the match buttons (the list is redrawn, so no per-row handlers). */
async function epClick(ev) {
  const see = ev.target.closest('[data-ep-see]');
  if (see) {      // the alerts of the named machine, not its card (the card sends people back here)
    const panel = $('#epAlerts'), li = [...panel.querySelectorAll('[data-ep-alert]')].find(x => x.dataset.epAlert === see.dataset.epSee);
    panel.open = true;
    if (li) li.closest('details.hm-ev-more')?.setAttribute('open', '');
    return uiGoTo(li || panel, 'center', li || panel.querySelector('summary'));
  }
  const pin = ev.target.closest('[data-ep-pin]'), un = ev.target.closest('[data-ep-unpin]'), kp = ev.target.closest('[data-ep-kpi]');
  if (kp) return epKpi(kp.dataset.epKpi);
  if (ev.target.closest('[data-ep-gap-go]')) {
    Object.assign(cmpState, { pick: epGapPicked(), q: '', miss: ['sophos'], st: '', vc: '', cl: '', sys: '', own: '' });
    location.hash = '#/security/agents?miss=sophos';
    return;
  }
  if (ev.target.closest('[data-ep-clear]')) {
    Object.assign(epState, { q: '', m: '', h: '' });
    $('#epQ').value = $('#epM').value = $('#epH').value = '';
    uiSetHashParams({ q: '', m: '', h: '' });
    return epList();
  }
  if (pin) { const e = epState.data.endpoints.find(x => `${x.sourceKey}|${x.endpointId}` === pin.dataset.epPin); if (e) epPinDialog(e); }
  if (un && await uiConfirm('Bỏ ghép tay? Endpoint sẽ được ghép lại tự động.', { okLabel: 'Bỏ ghép tay' })) {
    const [src, id] = un.dataset.epUnpin.split('|');
    try { await api.endpoint.pinRemove(src, id); await renderEndpointView(); epFocusRow(un.dataset.epUnpin); uiToast('Đã bỏ ghép tay, endpoint được ghép lại tự động.'); }
    catch (err) { uiFail('Chưa bỏ được ghép tay', err); }
  }
}

/* Manual match: pick a VM from the endpoint's candidates or search by name / IP, give a reason, save. */
function epPinDialog(e) {
  const dlg = uiDialog('epPinDlg', { title: `Ghép tay ${e.hostname || e.endpointId}` });
  let sel = null;
  dlg.body.innerHTML = `<form class="ui-prompt-form"><label class="field"><span>Tìm VM theo tên hoặc IP</span><input id="epPinQ" maxlength="80" autocomplete="off"></label>
    <fieldset class="ep-pick"><legend class="sr-only">VM ứng viên</legend><ul class="home-list" id="epPinList"></ul></fieldset>
    <p class="muted-sub" id="epPinSel" aria-live="polite">Chưa chọn VM.</p>
    <label class="field"><span>Lý do</span><input id="epPinWhy" data-field="reason" maxlength="255" placeholder="VD: agent cài lại, MAC đổi" required></label><p class="src-status-error" id="epPinErr" role="alert"></p>
    <div class="src-dialog-actions"><button class="btn btn-ghost btn-sm" type="button" data-ui-close2>Huỷ</button><span class="src-spacer"></span>
      <button class="btn btn-primary btn-sm" type="submit">Ghép tay</button></div></form>`;
  const list = $('#epPinList', dlg.el);
  const show = (rows) => {
    list.innerHTML = rows.length ? rows.map((c, i) => `<li class="home-item"><label class="sz-radio"><input type="radio" name="epPinVm" value="${i}">
      <span>${esc(c.name || c.vm)}<span class="muted-sub">${esc(c.ip || '—')} · ${esc(c.vcenterKey || '')}${c.score != null ? ` · điểm ${uiNumber(c.score)}` : ''}</span></span></label></li>`).join('')
      : '<li class="muted-sub">Không có VM.</li>';
    const keep = sel ? rows.findIndex(c => (c.name || c.vm) === sel.vm && (c.vcenterKey || '') === sel.vcenterKey) : -1;
    if (keep >= 0) list.querySelector(`input[value="${keep}"]`).checked = true;
    else { sel = null; $('#epPinSel', dlg.el).textContent = 'Chưa chọn VM.'; }
    list.onchange = (ev) => { const r = ev.target.closest('input[name=epPinVm]'); if (!r) return; const c = rows[+r.value];
      sel = { vm: c.name || c.vm, vcenterKey: c.vcenterKey || '' }; $('#epPinSel', dlg.el).textContent = `Đã chọn: ${sel.vm} (${c.ip || '—'})`; };
  };
  show(e.match.candidates);
  let t;
  $('#epPinQ', dlg.el).oninput = (ev) => { clearTimeout(t); const v = ev.target.value.trim();
    t = setTimeout(async () => { if (v.length < 2) return show(e.match.candidates);
      try { show(await api.endpoint.vmCandidates({ query: { q: v } })); } catch (err) { $('#epPinErr', dlg.el).textContent = err.message; } }, 300); };
  dlg.el.querySelector('[data-ui-close2]').onclick = () => dlg.close();
  const form = dlg.el.querySelector('form');
  form.noValidate = true;
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const box = $('#epPinWhy', dlg.el), why = box.value.trim(), err = $('#epPinErr', dlg.el);
    box.setCustomValidity(box.value && !why ? 'Nhập lý do.' : '');
    err.textContent = sel ? '' : 'Chọn một VM.';
    if (!uiFormValid(form) || !sel) return;
    try {
      await api.endpoint.pinAdd({ body: { sourceKey: e.sourceKey, endpointId: e.endpointId, vcenterKey: sel.vcenterKey, vm: sel.vm, reason: why } });
      dlg.close(); await renderEndpointView(); epFocusRow(`${e.sourceKey}|${e.endpointId}`);
      uiToast(`Đã ghép tay ${e.hostname || e.endpointId} với ${sel.vm}.`);
    } catch (x) { if (!uiFieldError(form, x)) err.textContent = x.message; }
  };
  dlg.open();
  $('#epPinQ', dlg.el).focus();
}

/* One row per machine: what nobody has handled yet first, then what Sophos already stopped. */
function epAlertGroups(alerts) {
  const by = new Map();
  alerts.forEach(a => { const k = a.vm?.name || a.hostname || '—'; const g = by.get(k) || { name: k, vm: a.vm, list: [] }; g.list.push(a); by.set(k, g); });
  const open = (g) => g.list.filter(a => !a.blocked).length, level = (g) => Math.min(...g.list.map(a => EP_LEVEL_RANK[a.level]));
  return [...by.values()].map(g => ({ ...g, open: open(g), level: g.list.find(a => EP_LEVEL_RANK[a.level] === level(g)).level }))
    .sort((a, b) => !!b.open - !!a.open || level(a) - level(b) || b.list.length - a.list.length);
}
function epAlertHtml(g) {
  const state = [g.open && `chưa xử lý ${uiNumber(g.open)}`, g.list.length - g.open && `đã chặn ${uiNumber(g.list.length - g.open)}`].filter(Boolean).join(', ');
  return `<li class="home-item" data-ep-alert="${esc(g.name)}" tabindex="-1"><div class="home-item-main"><p class="home-item-title">${uiLevelPill(g.level)} ${g.vm ? epVm(g.vm) : `<b>${esc(g.name)}</b>`} <span class="muted-sub">${state}</span></p>
    <details${g.open ? ' open' : ''}><summary>${uiNumber(g.list.length)} cảnh báo</summary><ul class="rw-list">${g.list.map(a => `<li>${uiTag(a.blocked ? 'đã chặn' : 'chưa xử lý')} ${esc(a.description || a.type || '')} <span class="muted-sub">${esc(uiDateTime(a.at))}</span></li>`).join('')}</ul></details></div></li>`;
}

/* VM cell: the VM + IP with how it was matched, or the match state, why there is none and the best candidates. */
function epMatchCell(e, admin) {
  const m = e.match, id = esc(`${e.sourceKey}|${e.endpointId}`), name = esc(e.hostname || e.endpointId);
  if (e.vm) {
    return `${epVm(e.vm)}<span class="muted-sub">ghép theo ${esc(epBy(m.matchedBy) || '—')}${m.confidence === 'medium' ? ' ' + uiTag('tin cậy vừa') : ''}${m.state === 'pinned' ? ' ' + uiTag(`ghép tay bởi ${m.pinnedBy || '—'}`) : ''}</span>`
      + (admin && m.state === 'pinned' ? `<button class="btn btn-ghost btn-sm" type="button" data-ep-unpin="${id}" aria-label="Bỏ ghép tay ${name}">Bỏ ghép tay</button>` : '');
  }
  const cands = (m.candidates || []).slice(0, 3).map(c => `${esc(c.name)} (${esc(c.ip || '—')}) · ${uiNumber(c.score)}`).join('; ');
  return `${epVm(null)} ${EP_STATE_TAG[m.state] ? uiTag(EP_STATE_TAG[m.state]) : ''}<span class="muted-sub">${esc(m.reason || '')}${cands ? ` · ứng viên: ${cands}` : ''}</span>`
    + (admin && EP_UNMATCHED.includes(m.state) ? `<button class="btn btn-ghost btn-sm" type="button" data-ep-pin="${id}" aria-label="Ghép tay ${name}">Ghép tay</button>` : '');
}

/* The loaded agents after the search box and the two selects, in screen order. */
function epFiltered() {
  const d = epState.data, terms = epState.q.toLowerCase().split(',').map(x => x.trim()).filter(Boolean);      // "a, b" = either
  const m = epState.m, h = EP_HEALTH_TEST[epState.h], st = (e) => e.match.state;
  return d.endpoints.filter(e => (!m || (m === 'matched' ? st(e) === 'matched' || st(e) === 'pinned' : m === 'unmatched' ? EP_UNMATCHED.includes(st(e)) : st(e) === m))
    && (!h || h(e)) && (!terms.length || terms.some(t => [e.hostname, e.os, e.vm && e.vm.name, e.vm && e.vm.ip].some(x => String(x || '').toLowerCase().includes(t)))))
    .sort((a, b) => EP_LEVEL_RANK[a.level] - EP_LEVEL_RANK[b.level] || !a.vm - !b.vm || String(a.hostname || '').localeCompare(String(b.hostname || ''), 'vi'));
}

/* Plain text of the match column, shared by the Excel export (the screen draws the same facts with links). */
function epMatchText(e) {
  const m = e.match;
  if (e.vm) return `ghép theo ${epBy(m.matchedBy) || '—'}${m.confidence === 'medium' ? ' · tin cậy vừa' : ''}${m.state === 'pinned' ? ` · ghép tay bởi ${m.pinnedBy || '—'}` : ''}`;
  return [EP_STATE_TAG[m.state], m.reason].filter(Boolean).join(' · ');
}

function epExport() {
  const sel = (id) => uiSelectText($(`#${id}`), { skipEmpty: true });
  const list = epFiltered();
  return uiExportList({ btn: $('#epXlsx'), filename: 'ICO_Agent_Sophos', title: 'Agent Sophos',
    cols: [['host', 'Endpoint'], ['os', 'HĐH'], ['vm', 'VM'], ['ip', 'IP'], ['match', 'Ghép agent ↔ VM'], ['level', 'Mức'], ['health', 'Sức khoẻ'], ['tamper', 'Chống gỡ agent'], ['seen', 'Liên lạc cuối']],
    rows: list.map(e => ({ host: e.hostname || e.endpointId, os: e.os || '', vm: e.vm ? e.vm.name : '', ip: e.vm ? e.vm.ip || '' : '', match: epMatchText(e),
      level: [uiLevelText(e.level), e.reason].filter(Boolean).join(' · '), health: `${EP_HEALTH[e.health] || e.health || ''}${e.stale ? ' · mất liên lạc' : ''}`,
      tamper: e.tamper === false ? 'Tắt' : 'Bật', seen: uiDateText(e.lastSeenAt) })),
    notes: [['Tìm máy, VM, IP', epState.q.trim()], ['Sức khoẻ', sel('epH')], ['Ghép', sel('epM')]] });
}

/* Filter the already loaded agents locally and redraw only the list (the search box keeps focus and caret). */
function epList() {
  const d = epState.data, tb = $('#epRows');
  if (!d || !tb) return;
  const list = applySort(epFiltered(), 'ep', (e, k) => ({ host: String(e.hostname || e.endpointId).toLowerCase(), vm: e.vm ? e.vm.name.toLowerCase() : '',
    level: -EP_LEVEL_RANK[e.level], seen: e.lastSeenAt || '' })[k]);
  const admin = uiCanEdit('security');
  const rows = list.slice(0, 1000).map(e => `<tr tabindex="-1" data-ep-row="${esc(`${e.sourceKey}|${e.endpointId}`)}"><td class="ep-c-host"><b>${esc(e.hostname || e.endpointId)}</b><span class="muted-sub">${epOs(e.os)}</span></td>
      <td class="ep-c-vm">${epMatchCell(e, admin)}</td><td class="ep-c-lv">${uiLevelPill(e.level)}${e.reason ? ` <b>${esc(e.reason)}</b>` : ''} <span class="muted-sub">Sức khoẻ: ${esc(EP_HEALTH[e.health] || e.health)}${e.stale ? ' · mất liên lạc' : ''}${e.tamper === false ? ' · tắt chống gỡ agent' : ''}</span></td>
      <td class="ep-c-seen" data-label="Liên lạc cuối">${esc(uiDateTime(e.lastSeenAt))}</td></tr>`).join('');
  tb.innerHTML = rows || uiNoMatchRow(4,d.endpoints.length, 'data-ep-clear', 'agent', 'Chưa có agent.');
  uiPhoneRows($('#epTableEl'), 10);
  const lbl = (id) => uiSelectText($(`#${id}`), { skipEmpty: true });
  $('#epFilterLine').innerHTML = uiFilterLine([epState.q.trim() && `“${epState.q.trim()}”`, lbl('epH'), lbl('epM')], 'data-ep-clear');
  bindSortableHeaders('epTableEl', 'ep', epList);
  highlightSortHeaders('epTableEl', 'ep');
  $('#epCount').textContent = `${fmtInt(list.length)} / ${fmtInt(d.endpoints.length)} agent${list.length > 1000 ? ' (hiện 1.000 dòng đầu)' : ''}.`;
}

/* Thẻ VM: agent Sophos (attrs.sophos của CI, do bộ dựng sổ CI ghép). */
const epLevel = (s) => (s.health === 'good' && s.tamper !== false ? 'ok' : s.health === 'bad' || s.tamper === false ? 'bad' : 'warn');
function epVmHtml(s) {
  return `<section class="panel">${enDl([['Sức khoẻ', esc(EP_HEALTH[s.health] || s.health || '—')], ['Chống gỡ agent', s.tamper === false ? 'Tắt' : 'Bật'],
            ['Liên lạc cuối', esc(uiDateTime(s.lastSeen, 'short'))], ['Ghép theo', `${esc(epBy(s.matchedBy) || '—')}${s.confidence === 'medium' ? ' ' + uiTag('tin cậy vừa') : ''}`]])}</section>`;
}
