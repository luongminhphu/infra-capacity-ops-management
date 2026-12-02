/* =========================================================
   Đối soát dữ liệu (đợt E): serial / IP / tài sản.
   - Hồ sơ thiết bị: khối Đối soát · Định danh & khoá · Mạng / IP · Linh kiện trên thẻ máy chủ (entity.js gọi xcDeviceHtml).
   - Trang Kiểm kê → Đối soát (#/assets/xcheck) và Tra IP (#/assets/ip).
   Mọi số lấy từ /api/correlation/* (correlation/service.py) — cùng nguồn với PDF / Excel và Inbox.
   ========================================================= */

function xcLevel(lv) {
  return lv === 'info' ? uiTag('Thông tin') : uiLevelPill(lv);
}

function xcDate(iso) { return iso ? uiDateTime(iso) : '—'; }

function xcCiLink(ci) {
  if (!ci) return '—';
  const ip = ci.ip ? ` <span class="muted-sub mono">${esc(ci.ip)}</span>` : '';     // VM always with its IP (rule 9)
  if (ci.type === 'physical_server') return uiEntityLink('server', ci.name, '', false) + ip;
  return `<a class="entity-link" href="${esc(uiEntityHref('ci', ci.name, '', ci.id))}">${esc(ci.name)}</a>${ip}`;
}

/* Findings as a list; actions only for users who may decide (the server checks again). */
function xcFindingsHtml(items, opts = {}) {
  if (!items.length) return uiEmpty(opts.empty || 'Không có phát hiện đối soát nào đang mở.');
  return `<ul class="home-list xc-list">${items.map(f => `<li class="home-item"><div class="home-item-main">
      <p class="home-item-title">${xcLevel(f.level)} <span class="mono">${esc(f.code)}</span> ${esc(f.title)}</p>
      <p class="home-item-detail">${esc(f.ruleLabel)} · từ ${esc(xcDate(f.firstSeen))}${f.state === 'ignored'
        ? ` · bỏ qua đến ${esc(xcDate(f.ignoredUntil))} (${esc(f.ignoredBy || '')}: ${esc(f.ignoredReason || '')})` : ''}${f.ci && opts.ciLink !== false ? ` · ${xcCiLink(f.ci)}` : ''}</p>
      ${(f.detail || []).length ? `<p class="home-item-detail muted-sub">${f.detail.map(e => `${esc(e.source)} · ${esc(e.field)}: ${esc(e.value)}`).join(' — ')}</p>` : ''}</div>
      ${opts.actions ? `<div class="xc-actions">${f.state === 'open'
        ? `<button class="btn btn-ghost btn-sm" type="button" data-xc="ignore" data-code="${esc(f.code)}">Bỏ qua…</button>
           <button class="btn btn-ghost btn-sm" type="button" data-xc="resolve" data-code="${esc(f.code)}">Đã xử lý</button>`
        : `<button class="btn btn-ghost btn-sm" type="button" data-xc="reopen" data-code="${esc(f.code)}">Mở lại</button>`}</div>` : ''}</li>`).join('')}</ul>`;
}

/* Findings page: grouped by rule (code + name + count), each group folds open to its rows; a row opens the detail dialog. */
function xcGroupedHtml(items) {
  if (!items.length) return uiEmpty('Không có phát hiện đối soát nào đang mở.');
  const groups = new Map();
  items.forEach(f => { if (!groups.has(f.rule)) groups.set(f.rule, []); groups.get(f.rule).push(f); });
  return [...groups].map(([rule, list], n) => `<details class="xc-group"${n === 0 || groups.size === 1 ? ' open' : ''}>
      <summary><span class="mono">${esc(rule)}</span> ${esc(list[0].ruleLabel)} <span class="muted-sub">${fmtInt(list.length)} mục</span></summary>
      <ul class="home-list xc-list">${list.map(f => `<li class="home-item"><div class="home-item-main">
        <button class="link-btn xc-open" type="button" data-xc-open="${esc(f.code)}">${xcLevel(f.level)} <span class="mono">${esc(f.code)}</span> ${esc(f.title)}</button></div></li>`).join('')}</ul></details>`).join('');
}

/* Detail dialog of one finding: evidence + reconciliation code; the decision buttons live here. */
function xcFindingDialog(f, onDone) {
  const ev = (f.detail || []).length ? `<ul class="en-links">${f.detail.map(e => `<li><span class="muted-sub">${esc(e.source)} · ${esc(e.field)}</span> ${esc(e.value)}</li>`).join('')}</ul>` : '<p class="muted-sub">Không có bằng chứng chi tiết.</p>';
  uiPanelDialog(esc(f.title), `<dl class="sp-dl">
      <div class="sp-dl-item"><dt>Mã đối soát</dt><dd class="mono">${esc(f.code)}</dd></div>
      <div class="sp-dl-item"><dt>Quy tắc</dt><dd>${esc(f.rule)} · ${esc(f.ruleLabel)}</dd></div>
      <div class="sp-dl-item"><dt>Mức</dt><dd>${xcLevel(f.level)}</dd></div>
      ${f.ci ? `<div class="sp-dl-item"><dt>Đối tượng</dt><dd>${xcCiLink(f.ci)}</dd></div>` : ''}
      <div class="sp-dl-item"><dt>Thấy từ</dt><dd>${esc(xcDate(f.firstSeen))}</dd></div>
      ${f.state === 'ignored' ? `<div class="sp-dl-item"><dt>Bỏ qua</dt><dd>đến ${esc(xcDate(f.ignoredUntil))} (${esc(f.ignoredBy || '')}: ${esc(f.ignoredReason || '')})</dd></div>` : ''}
    </dl><h3 class="panel-subtitle">Bằng chứng</h3>${ev}`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>
    ${f.state === 'open'
      ? `<button class="btn btn-ghost btn-sm" type="button" data-xc="ignore" data-code="${esc(f.code)}">Bỏ qua…</button>
         <button class="btn btn-secondary btn-sm" type="button" data-xc="resolve" data-code="${esc(f.code)}">Đã xử lý</button>`
      : `<button class="btn btn-secondary btn-sm" type="button" data-xc="reopen" data-code="${esc(f.code)}">Mở lại</button>`}`);
  xcBindActions($('#spDialog'), () => { $('#spDialog').close(); onDone(); });
}

/* Wire the Bỏ qua… / Đã xử lý / Mở lại buttons of a mounted list; onDone re-renders. */
function xcBindActions(root, onDone) {
  root.querySelectorAll('[data-xc]').forEach(b => {
    b.onclick = async () => {
      const code = b.dataset.code, action = b.dataset.xc;
      let reason = null;
      if (action === 'ignore') {
        reason = await uiPrompt(`Lý do bỏ qua ${code} (ẩn 90 ngày, tự mở lại khi hết hạn)`, '', { title: 'Bỏ qua phát hiện', okLabel: 'Bỏ qua' });
        if (reason === null) return;
      } else if (action === 'resolve' && !(await uiConfirm(`Đánh dấu ${code} đã xử lý? Nếu vòng đồng bộ sau vẫn thấy, phát hiện tự mở lại cùng mã.`, { danger: false }))) {
        return;
      }
      try {
        await apiRequest(`/correlation/findings/${encodeURIComponent(code)}`, { method: 'POST', body: JSON.stringify({ action, reason }) });
        if (onDone) onDone();
      } catch (err) { uiAlert(err.message); }
    };
  });
}

function xcIpRowsHtml(rows, opts = {}) {
  if (!rows.length) return uiEmpty(opts.empty || 'Chưa có IP nào.');
  return `<div class="table-scroll"><table class="data-table"><thead><tr><th>IP</th><th>Vai trò</th><th>Đối tượng</th><th>Nguồn</th>
      <th>Từ</th><th>Đến</th></tr></thead><tbody>${rows.map(b => `<tr><td class="mono">${esc(b.ip)}</td><td>${esc(b.roleLabel)}</td>
      <td class="wrap">${b.ci ? xcCiLink(b.ci) : esc(b.label || '—')}</td>
      <td>${esc(b.sourceLabel)} <span class="muted-sub">${esc(b.sourceKey)}</span></td><td>${esc(xcDate(b.firstSeen))}</td>
      <td>${b.current ? uiTag('đang giữ') : esc(xcDate(b.endedAt))}</td></tr>`).join('')}</tbody></table></div>`;
}

/* Hồ sơ thiết bị — the correlation blocks of a physical server card (services/entities.server_card → "xcheck"). */
function xcDeviceHtml(x) {
  if (!x) return '';
  const seen = x.seenBy.length ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Nguồn</th><th>Bản ghi</th><th>Model</th><th>Thấy lần cuối</th></tr></thead>
      <tbody>${x.seenBy.map(s => `<tr><td>${esc(s.familyLabel)}</td><td class="wrap">${esc(s.label || '—')}</td><td>${esc(s.model || '—')}</td>
      <td>${esc(xcDate(s.lastSeen))}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted-sub">Chưa có trong chỉ mục serial (chờ vòng đồng bộ tới).</p>';
  const keys = x.keys.length ? `<ul class="en-links">${x.keys.map(k => `<li><span class="muted-sub">${esc(k.label)}</span> <span class="mono">${esc(k.value)}</span>
      ${k.strong ? '' : uiTag('khoá yếu', 'Ghép theo tên / IP: chỉ để liên kết, không hợp nhất thiết bị')}</li>`).join('')}</ul>` : '';
  const cur = x.ips.filter(b => b.current), old = x.ips.filter(b => !b.current);
  const parts = x.components.length ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Linh kiện</th><th>Serial</th><th>Model</th><th>Ghi chú</th></tr></thead>
      <tbody>${x.components.map(c => `<tr><td>${esc(c.label || '—')}</td><td class="mono">${esc(c.serial)}</td><td>${esc(c.model || '—')}</td>
      <td>${c.predictive ? uiLevelPill('crit') + ' dự báo hỏng' : ''}</td></tr>`).join('')}</tbody></table></div>` : '';
  return `<section class="panel" id="enXcheck"><div class="panel-title" role="heading" aria-level="2">Đối soát (${esc(fmtInt(x.findings.length))})</div>
      ${xcFindingsHtml(x.findings, { actions: true, ciLink: false, empty: 'Các nguồn khớp nhau: không có phát hiện đối soát.' })}</section>
    <section class="panel" data-en-tab="inventory"><div class="panel-title" role="heading" aria-level="2">Định danh &amp; khoá</div>
      <p class="panel-sub">Nguồn nào báo serial này, lần thấy cuối; khoá yếu chỉ dùng để liên kết.</p>${seen}${keys}</section>
    <section class="panel" data-en-tab="inventory"><div class="panel-title" role="heading" aria-level="2">Mạng / IP</div>
      ${xcIpRowsHtml(cur, { empty: 'Không nguồn nào đang báo IP của máy này.' })}
      ${old.length ? `<details class="rpt-opts"><summary>Lịch sử 13 tháng (${esc(fmtInt(old.length))})</summary>${xcIpRowsHtml(old)}</details>` : ''}</section>
    ${parts ? `<section class="panel" data-en-tab="inventory"><div class="panel-title" role="heading" aria-level="2">Linh kiện (${esc(fmtInt(x.components.length))})</div>${parts}</section>` : ''}`;
}

/* ---------- Kiểm kê → Đối soát (#/assets/xcheck) ---------- */
const xcState = { tab: 'devices', q: '', level: '', rule: '', missing: '', state: 'open', rules: [] };
const XC_CELL = { yes: ['ok', '●', 'Có'], no: ['na', '—', 'Không có'], diff: ['warn', '≠', 'Có nhưng lệch model'] };

const XC_URL = ['tab', 'q', 'level', 'rule', 'missing', 'state'];
const XC_DEFAULT = { state: 'open' };
const xcSyncUrl = () => uiSetHashParams(Object.fromEntries(XC_URL.map(k => [k, xcState[k] === (XC_DEFAULT[k] || '') ? '' : xcState[k]])));

function xcQuery(extra = {}) {
  const p = new URLSearchParams();
  for (const k of ['q', 'level', 'rule', 'missing']) if (xcState[k]) p.set(k, xcState[k]);
  for (const [k, v] of Object.entries(extra)) if (v) p.set(k, v);
  return p;
}

/* only = 'devices' | 'findings': re-read just the list a filter affects (the matrix scans the whole serial index). */
async function renderXcheckView(only) {
  const mount = $('#xcheckMount');
  if (!mount) return;
  if (!only) {
    const q = uiHashParams();      // filters live in the URL: ?tab= ?q= ?level= ?rule= ?missing= ?state=
    for (const k of XC_URL) if (q.has(k)) xcState[k] = q.get(k);
    if (!q.has('tab') && (q.has('rule') || q.has('q'))) xcState.tab = 'findings';      // deep link from the inbox
  }
  if (!only || !xcState.dev) mount.innerHTML = uiLoading();
  try {
    const [dev, fnd] = await Promise.all([
      only === 'findings' && xcState.dev ? xcState.dev : apiRequest(`/correlation/devices?${xcQuery()}`),
      only === 'devices' && xcState.fnd ? xcState.fnd : apiRequest(`/correlation/findings?${xcQuery({ state: xcState.state })}`)]);
    xcState.dev = dev; xcState.fnd = fnd;
    xcDraw(mount, dev, fnd);
  } catch (err) { mount.innerHTML = uiError(err.message); }
}

/* Verdict from the unfiltered KPI (the list below follows the filters): level by worst open finding, the rule with the most. */
function xcVerdict(k, ownerScope) {
  if (!k.devices) return uiNote('Chưa có nguồn để đối soát — khai nguồn ở Cài đặt → Nguồn dữ liệu.');
  const lv = k.findingsCrit ? 'crit' : k.findingsBad ? 'bad' : k.findingsWarn ? 'warn' : 'ok';
  const info = k.findingsOpen - k.findingsCrit - k.findingsBad - k.findingsWarn;
  const meta = `${fmtInt(k.devices)} thiết bị`;
  const infoPt = info ? [`${fmtInt(info)} mục thông tin.`] : [], ownPt = ownerScope ? ['Số trong khối này là toàn tổ chức, không theo bộ lọc Owner.'] : [];
  if (lv === 'ok') return uiVerdict('ok', meta, 'Các nguồn khớp nhau, không có phát hiện đối soát nào ở mức theo dõi trở lên.', [...infoPt, ...ownPt], 'Kết luận đối soát');
  const points = [...(k.topRule ? [`Nhiều nhất: ${k.topRule.label} (${fmtInt(k.topRule.count)} mục) — lọc ở tab Phát hiện.`] : []),
    ...(k.ipConflicts ? [`${fmtInt(k.ipConflicts)} IP đang trùng giữa các máy (quy tắc I01).`] : []), ...infoPt, ...ownPt];
  const hi = k.findingsCrit + k.findingsBad;
  return uiVerdict(lv, meta, `${fmtInt(k.findingsOpen - info)} phát hiện đối soát đang mở${hi ? `, ${fmtInt(hi)} ở mức cảnh báo trở lên` : ''}.`, points, 'Kết luận đối soát');
}

function xcDraw(mount, dev, fnd) {
  const k = dev.kpi;
  const opt = (v, t, cur) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(t)}</option>`;
  if (fnd.rules.length) xcState.rules = fnd.rules;
  const rows = dev.items.map(r => `<tr><td>${uiEntityLink('server', r.serial, '', true)}<span class="muted-sub">${esc([r.name !== r.serial ? r.name : '', r.model].filter(Boolean).join(' · '))}</span></td>
      ${dev.families.map(f => { const [tone, glyph, text] = XC_CELL[r.cells[f]]; return `<td class="xc-cell"><span class="xc-mark ${tone}" aria-label="${esc(text)}">${glyph}</span></td>`; }).join('')}
      <td>${r.dellEnd ? esc(uiDateTime(r.dellEnd, 'date')) : '—'}</td>
      <td class="wrap">${r.findings.slice(0, 4).map(x => `${xcLevel(x.level)} <span class="mono">${esc(x.code)}</span>`).join('<br>') || '—'}</td></tr>`).join('');
  const tabs = [['devices', `Thiết bị (${fmtInt(dev.total)})`], ['findings', `Phát hiện (${fmtInt(fnd.total)})`]];
  mount.innerHTML = `${dev.ownerScope ? uiNote(dev.ownerScope) : ''}
    ${xcVerdict(k, dev.ownerScope)}
    ${uiKpiStrip([
      { label: 'Thiết bị', value: uiNumber(k.devices), sub: `${uiNumber(k.running)} đang chạy` },
      { label: 'Đủ 3 mảnh', value: k.completePct == null ? '—' : `${uiNumber(k.completePct)} %`,
        ...(k.completePct == null ? { subHtml: `${uiTag('Chưa có nguồn')} <button class="link-btn" type="button" data-nav-link="set-sources">Nguồn dữ liệu</button>` } : { sub: 'đang chạy + sổ thiết bị + bảo hành' }) },
      { label: 'Phát hiện mở', value: uiNumber(k.findingsOpen), sub: `${uiNumber(k.findingsCrit)} vượt ngưỡng`,
        status: k.findingsCrit ? { cls: 'crit', text: 'VƯỢT NGƯỠNG' } : undefined },
      { label: 'IP trùng', value: uiNumber(k.ipConflicts), sub: 'quy tắc I01', status: k.ipConflicts ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined },
    ])}
    <section class="panel">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Đối soát dữ liệu</div>
        <p class="panel-sub">Các nguồn có khớp nhau theo serial, IP và sổ tài sản không. Mã đối soát giữ nguyên giữa các vòng đồng bộ.</p></div>
        <div class="panel-toolbar infra-toolbar">
          <button class="btn btn-secondary btn-sm" type="button" data-xc-dl="pdf"><i data-lucide="file-text"></i>Báo cáo PDF</button>
          <button class="btn btn-ghost btn-sm" type="button" data-xc-dl="xlsx"><i data-lucide="sheet"></i>Excel</button></div></div>
      <div class="sim-tabbar" role="tablist" aria-label="Đối soát">${tabs.map(([key, t]) => `<button class="sim-tab${key === xcState.tab ? ' active' : ''}" type="button" role="tab"
        aria-selected="${key === xcState.tab}" data-xc-tab="${key}">${esc(t)}</button>`).join('')}</div>
      <div class="panel-toolbar infra-toolbar dc-filters">
        <input type="search" id="xcQ" placeholder="Tìm serial, mã đối soát, tên…" value="${esc(xcState.q)}" aria-label="Tìm">
        <select id="xcLevel" class="hw-filter" aria-label="Mức">${opt('', 'Mọi mức', xcState.level)}${['crit', 'bad', 'warn', 'info'].map(l => opt(l, UI_LEVELS[l][1], xcState.level)).join('')}</select>
        <select id="xcRule" class="hw-filter" aria-label="Quy tắc">${opt('', 'Mọi quy tắc', xcState.rule)}${xcState.rules.map(r => opt(r.rule, `${r.rule} · ${r.label}`, xcState.rule)).join('')}</select>
        ${xcState.tab === 'devices'
          ? `<select id="xcMissing" class="hw-filter" aria-label="Thiếu ở nguồn">${opt('', 'Mọi nguồn', xcState.missing)}${dev.families.map(f => opt(f, `Thiếu ở ${dev.familyLabels[f]}`, xcState.missing)).join('')}</select>`
          : `<select id="xcStateSel" class="hw-filter" aria-label="Trạng thái">${[['open', 'Đang mở'], ['ignored', 'Đã bỏ qua'], ['resolved', 'Đã hết']].map(([v, t]) => opt(v, t, xcState.state)).join('')}</select>`}
      </div>
      ${xcState.tab === 'devices'
        ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Thiết bị × nguồn"><table class="data-table infra-table">
            <caption class="sr-only">Thiết bị theo serial và nguồn đang thấy</caption>
            <thead><tr><th>Serial</th>${dev.families.map(f => `<th class="xc-cell">${esc(dev.familyLabels[f])}</th>`).join('')}<th>Bảo hành Dell</th><th>Phát hiện</th></tr></thead>
            <tbody>${rows || uiEmptyRow(dev.families.length + 3, 'Không có thiết bị khớp bộ lọc.')}</tbody></table></div>
           <p class="muted-sub">● có · — không có · ≠ có nhưng lệch model. ${fmtInt(dev.items.length)} / ${fmtInt(dev.total)} thiết bị${dev.hasMore ? ' (500 dòng đầu)' : ''}.</p>`
        : xcGroupedHtml(fnd.items)}
    </section>`;
  mount.querySelectorAll('[data-xc-tab]').forEach(b => { b.onclick = () => { xcState.tab = b.dataset.xcTab; xcSyncUrl(); xcDraw(mount, dev, fnd); }; });
  const reload = () => { xcSyncUrl(); renderXcheckView(); };
  const q = $('#xcQ');
  q.onkeydown = (e) => { if (e.key === 'Enter') { xcState.q = q.value.trim(); reload(); } };
  q.onchange = () => { xcState.q = q.value.trim(); reload(); };
  $('#xcLevel').onchange = (e) => { xcState.level = e.target.value; reload(); };
  $('#xcRule').onchange = (e) => { xcState.rule = e.target.value; reload(); };
  const ms = $('#xcMissing'); if (ms) ms.onchange = (e) => { xcState.missing = e.target.value; xcSyncUrl(); renderXcheckView('devices'); };
  const st = $('#xcStateSel'); if (st) st.onchange = (e) => { xcState.state = e.target.value; xcSyncUrl(); renderXcheckView('findings'); };
  mount.querySelectorAll('[data-xc-dl]').forEach(b => {
    b.onclick = () => uiDownload(`${API_BASE}/correlation/report.${b.dataset.xcDl}?${xcQuery()}`, { method: 'GET' }, `ICO_Doi_soat_du_lieu.${b.dataset.xcDl}`);
  });
  mount.querySelectorAll('[data-xc-open]').forEach(b => {
    b.onclick = () => xcFindingDialog(fnd.items.find(f => f.code === b.dataset.xcOpen), () => renderXcheckView('findings'));
  });
  refreshIcons();
}

/* ---------- Kiểm kê → Tra IP (#/assets/ip) ---------- */
async function renderIpLookupView() {
  const mount = $('#ipLookupMount');
  if (!mount) return;
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  const ip = q.get('ip') || '';
  mount.innerHTML = `<section class="panel">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Tra IP</div>
        <p class="panel-sub">Ai đang giữ IP (hoặc cả dải /22 trở xuống), giữ từ khi nào, trước đó là máy nào. Chỉ đọc từ nguồn đã khai, ICO không dò mạng.</p></div></div>
      <form class="xc-ip-form" id="ipForm">
        <label class="field"><span>IP hoặc dải mạng</span><input id="ipIn" value="${esc(ip)}" placeholder="10.1.2.3 hoặc 10.1.2.0/24" required maxlength="64"></label>
        <label class="field"><span>Tại thời điểm</span><input id="ipAt" type="datetime-local"></label>
        <button class="btn btn-primary btn-sm" type="submit"><i data-lucide="search"></i>Tra</button>
      </form>
      <div id="ipOut"></div></section>`;
  $('#ipForm').onsubmit = (e) => { e.preventDefault(); ipLookup(); };
  refreshIcons();
  if (ip) ipLookup();
}

async function ipLookup() {
  const out = $('#ipOut');
  const v = $('#ipIn').value.trim();
  if (!v) return;
  out.innerHTML = uiLoading();
  try {
    if (v.includes('/')) {
      const r = await apiRequest(`/correlation/ip?cidr=${encodeURIComponent(v)}`);
      out.innerHTML = `<p class="muted-sub">${esc(r.cidr)}: ${fmtInt(r.rows.length)} gán đang mở.</p>${xcIpRowsHtml(r.rows, { empty: 'Không IP nào trong dải này đang được nguồn báo.' })}`;
      return;
    }
    const at = $('#ipAt').value ? new Date($('#ipAt').value).toISOString() : '';
    const r = await apiRequest(`/correlation/ip/${encodeURIComponent(v)}${at ? `?at=${encodeURIComponent(at)}` : ''}`);
    out.innerHTML = `${r.conflict ? `<div class="insight-box">${uiLevelPill('bad')} IP ${esc(r.ip)} đang ở nhiều máy cùng lúc — xem phát hiện I01.</div>` : ''}
      <div class="panel-title" role="heading" aria-level="3">${at ? 'Đang giữ tại thời điểm đã chọn' : 'Đang giữ'}</div>
      ${xcIpRowsHtml(r.holders, { empty: at ? 'Không ai giữ IP này tại thời điểm đó.' : 'Không nguồn nào đang báo IP này.' })}
      <div class="panel-title" role="heading" aria-level="3">Lịch sử 13 tháng</div>${xcIpRowsHtml(r.history, { empty: 'Chưa có lịch sử.' })}`;
  } catch (err) { out.innerHTML = uiError(err.message); }
}
