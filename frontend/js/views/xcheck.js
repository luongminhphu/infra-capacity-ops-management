/* =========================================================
   Đối soát dữ liệu (đợt E): serial / IP / tài sản.
   - Hồ sơ thiết bị: khối Đối soát · Định danh & khoá · Mạng / IP · Linh kiện trên thẻ máy chủ (entity.js gọi xcDeviceHtml).
   - Trang Kiểm kê → Đối soát (#/assets/xcheck) và Tra IP (#/assets/ip).
   Mọi số lấy từ /api/correlation/* (correlation/service.py) — cùng nguồn với PDF / Excel và Hộp việc.
   ========================================================= */

function xcLevel(lv) {
  return lv === 'info' ? uiTag('Thông tin') : uiLevelPill(lv);
}

function xcDate(iso) { return iso ? uiDateTime(iso) : '—'; }

function xcCiLink(ci) {
  if (!ci) return '—';
  if (ci.type === 'physical_server') return uiEntityLink('server', ci.name, '', false);
  return `<a class="entity-link" href="${esc(uiEntityHref('ci', ci.name, '', ci.id))}">${esc(ci.name)}</a>`;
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
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Định danh &amp; khoá</div>
      <p class="panel-sub">Nguồn nào báo serial này, lần thấy cuối; khoá yếu chỉ dùng để liên kết.</p>${seen}${keys}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Mạng / IP</div>
      ${xcIpRowsHtml(cur, { empty: 'Không nguồn nào đang báo IP của máy này.' })}
      ${old.length ? `<details class="rpt-opts"><summary>Lịch sử 13 tháng (${esc(fmtInt(old.length))})</summary>${xcIpRowsHtml(old)}</details>` : ''}</section>
    ${parts ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Linh kiện (${esc(fmtInt(x.components.length))})</div>${parts}</section>` : ''}`;
}
