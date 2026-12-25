/* =========================================================
   Đối soát dữ liệu (đợt E): serial / IP / tài sản.
   - Hồ sơ thiết bị: khối Đối soát · Định danh & khoá · Mạng / IP · Linh kiện trên thẻ máy chủ (entity.js gọi xcDeviceHtml).
   - Trang Kiểm kê → Đối soát (#/assets/xcheck) và Tra IP (#/assets/ip).
   Mọi số lấy từ correlation/* (correlation/service.py) — cùng nguồn với PDF / Excel và Inbox.
   ========================================================= */

function xcLevel(lv) {
  return lv === 'info' ? uiTag('Thông tin') : uiLevelPill(lv);
}

function xcCiLink(ci) {
  if (!ci) return '—';
  const ip = ci.ip ? ' ' + uiVmIp(ci.ip) : '';     // VM always with its IP (rule 9)
  if (ci.type === 'physical_server') return uiEntityLink('server', ci.name, '', false) + ip;
  return `<a class="entity-link" href="${esc(uiEntityHref('ci', ci.name, '', ci.id))}">${esc(ci.name)}</a>${ip}`;
}

/* Every rule / finding code named on a page is a link to it (filters of an earlier visit are cleared). */
const xcHref = (q) => `#/assets/xcheck?${new URLSearchParams({ tab: 'findings', q: '', level: '', rule: '', state: 'open', ...q })}`;
const xcCodeLink = (code) => `<a class="inline-link mono" href="${esc(xcHref({ code }))}">${esc(code)}</a>`;
const xcRuleLink = (rule) => `<a class="inline-link mono" href="${esc(xcHref({ rule }))}" aria-label="${esc(`Xem phát hiện quy tắc ${rule}`)}">${esc(rule)}</a>`;

/* One evidence line: a VM (the line carries "ip") is a link with its IP (rule 9), the rest is text. */
const xcEvValue = (e) => ('ip' in e ? `${uiEntityLink('vm', e.value, '', false)} ${uiVmIp(e.ip)}` : esc(e.value));

/* Decision buttons of one finding (list rows use ghost, the dialog secondary for the main action). */
/* Same rule as the server (correlation/service.decide). */
const xcMayDecide = (f) => uiCanEdit('inventory') || uiCanManageOwners() || (f.spend && spendRoleOk('editor'));
function xcActionButtons(f, cls) {
  if (!xcMayDecide(f)) return '';
  const btn = (act, c, label) => `<button class="btn ${c} btn-sm" type="button" data-xc="${act}" data-code="${esc(f.code)}">${label}</button>`;
  return f.state === 'open' ? btn('ignore', 'btn-ghost', 'Bỏ qua…') + btn('resolve', cls, 'Đã xử lý') : btn('reopen', cls, 'Mở lại');
}

/* Findings as a list; actions only for users who may decide (the server checks again). */
function xcFindingsHtml(items, opts = {}) {
  if (!items.length) return uiEmpty(opts.empty || 'Không có phát hiện đối soát nào đang mở.');
  return `<ul class="home-list xc-list">${items.map(f => `<li class="home-item"><div class="home-item-main">
      <p class="home-item-title">${xcLevel(f.level)} ${xcCodeLink(f.code)} ${esc(f.title)}</p>
      <p class="home-item-detail">${esc(f.ruleLabel)} · từ ${esc(uiDateTime(f.firstSeen))}${f.state === 'ignored'
        ? ` · bỏ qua đến ${esc(uiDateTime(f.ignoredUntil))} (${esc(f.ignoredBy || '')}: ${esc(f.ignoredReason || '')})` : ''}${f.ci && opts.ciLink !== false ? ` · ${xcCiLink(f.ci)}` : ''}</p>
      ${(f.detail || []).length ? `<p class="home-item-detail muted-sub">${f.detail.map(e => `${esc(e.source)} · ${esc(e.field)}: ${xcEvValue(e)}`).join(' — ')}</p>` : ''}</div>
      ${opts.actions ? `<div class="xc-actions">${xcActionButtons(f, 'btn-ghost')}</div>` : ''}</li>`).join('')}</ul>`;
}

/* An IP rule (I01–I12) is about an address: the IP is the title and the machines go to the line below; the others keep their title. */
function xcTitle(f) {
  const m = f.rule[0] === 'I' ? /\b(?:\d{1,3}\.){3}\d{1,3}\b/.exec(f.title) : null;
  return m ? { t: m[0], sub: f.title.replace(/^IP \S+ /, '') } : { t: f.title, sub: '' };
}

/* What to do about a rule's finding, and the page where it is done (nav id of routes.js). IP rules open Tra IP on that address. */
const XC_TODO = {
  S01: ['Thêm máy vào sổ thiết bị; máy Dell thấy qua OME tạo được theo lô ở Sơ đồ & tủ.', 'assets-racks'],
  S02: ['Kiểm tra máy còn dùng không, rồi cập nhật quyết định trong sổ thiết bị.', 'dc-assets'],
  S03: ['Tắt và thu hồi máy, hoặc sửa lại tình trạng trong sổ thiết bị.', 'dc-assets'],
  S04: ['Sửa model trong sổ thiết bị hoặc ở nguồn ghi sai.', 'dc-assets'],
  S05: ['Sửa serial bị trùng trong sổ thiết bị hoặc ở nguồn ghi trùng.', 'dc-assets'],
  S06: ['Rà khoản Opex: dừng trả bảo hành hoặc sửa serial.', 'spend-opex'],
  S07: ['Sửa tên host ghi ở Opex.', 'spend-opex'],
  S08: ['Khai serial ở nguồn; nếu không khai được thì bỏ qua phát hiện.', 'set-sources'],
  S09: ['Đối chiếu biên bản giao hàng, sửa ngày đưa vào dùng.', 'dc-assets'],
  S10: ['Lập khoản Opex bảo hành hoặc gắn đúng serial vào khoản đã có.', 'spend-opex'],
  S11: ['Gia hạn khoản Opex bảo hành cho tới hết bảo hành Dell.', 'spend-opex'],
  S12: ['Gia hạn bảo hành Dell hoặc dừng khoản Opex.', 'spend-opex'],
  S13: ['Gia hạn bảo hành hoặc chuyển VM quan trọng sang máy khác.', 'hardware'],
  S14: ['Mở yêu cầu thay ổ đĩa khi máy còn bảo hành.', 'hardware'],
  S15: ['Xác nhận linh kiện đã được chuyển máy.', 'hardware'],
  S16: ['Kiểm serial trên máy, sửa sổ thiết bị.', 'dc-assets'],
  I01: ['Đổi IP của một trong các máy.'], I02: ['Đổi IP quản lý hoặc IP của VM.'], I03: ['Xác nhận việc đổi chủ IP là chủ ý.'],
  I04: ['Sửa tên client trong chính sách backup.', 'bk-clients'], I05: ['Kiểm tra mạng và VMware Tools của VM.', 'inventory'],
  I07: ['Đặt tên client backup trùng đúng một VM.', 'bk-clients'], I08: ['Khai IP vào IPAM.'], I09: ['Thu hồi IP trong IPAM.'],
  I10: ['Sửa tên máy trong IPAM.'], I11: ['Sửa serial hoặc MAC trong IPAM.'], I12: ['Khai dải mạng vào IPAM.'],
  X01: ['Sửa phần cứng hoặc chuyển VM sang máy khác.', 'hardware'],
  X02: ['Chuyển bớt VM của hệ thống sang máy khác.', 'systems'],
  X03: ['Gán owner cho VM trên máy.', 'systems-unowned'],
  X04: ['Chuyển một phần VM sang datastore khác.', 'infra-ds'],
  X05: ['Thêm VM dự phòng, hoặc ghi nhận rủi ro.', 'systems'],
  X06: ['Mở phiếu ServiceDesk bổ sung cho VM.', 'itsm-requests'],
  X07: ['Chỉnh VM theo phiếu hoặc bổ sung phiếu.', 'itsm-provision'],
  P01: ['Cài agent Sophos cho VM.', 'infra-endpoint'], P02: ['Xử lý cảnh báo sức khoẻ của agent trên Sophos Central.', 'infra-endpoint'],
  P03: ['Bật lại Tamper protection trên Sophos Central.', 'infra-endpoint'], P04: ['Kiểm tra agent và kết nối của VM.', 'infra-endpoint'],
  P05: ['Gỡ endpoint đã bỏ khỏi Sophos Central, hoặc đặt đúng tên máy.', 'infra-endpoint'],
  P06: ['Đặt tên máy duy nhất để ghép được.', 'infra-endpoint'], P07: ['Đối chiếu IP của máy ở Sophos và vCenter.', 'infra-endpoint'],
};
function xcTodoHtml(f) {
  const [text, page] = XC_TODO[f.rule] || [];
  if (!text) return '';
  const ip = f.rule[0] === 'I' && /\b(?:\d{1,3}\.){3}\d{1,3}\b/.exec(f.title);
  const go = page ? (PAGE_ROUTE[page] ? navLink(page, 'btn btn-primary btn-sm', `Mở ${esc(NAV_ITEMS[page].label)}`) : '')
    : ip ? `<a class="btn btn-primary btn-sm" href="#/assets/ip?ip=${encodeURIComponent(ip[0])}">Tra IP ${esc(ip[0])}</a>` : '';
  return `<div class="xc-todo"><div class="sp-h" role="heading" aria-level="4">Việc cần làm</div><p>${esc(text)}</p>${go}</div>`;
}

/* Findings page: one list, worst level first (the server sorts level → rule → code), beside the detail pane; a row opens the finding in the pane (phones: a sheet). */
/* The findings shown: "chỉ mục cần xử lý" hides the info level — list, export and its button use this one filter. */
const xcShownFindings = (fnd) => (xcState.issues ? fnd.items.filter(f => f.level !== 'info') : fnd.items);
/* One cell: the worst finding in words, the rest as a count that opens them all. */
function xcDevFinding(r) {
  const x = r.findings[0], label = (xcState.rules.find(y => y.rule === x.rule) || {}).label || '';
  return `<span class="xc-find">${xcLevel(x.level)} ${esc(label)} ${xcCodeLink(x.code)}</span>${r.findings.length > 1
    ? ` <a class="inline-link" href="${esc(xcHref({ q: r.serial }))}" aria-label="${esc(`Xem cả ${r.findings.length} phát hiện của ${r.serial}`)}">+${fmtInt(r.findings.length - 1)} phát hiện</a>` : ''}`;
}

const XC_STATE = { open: 'Đang mở', ignored: 'Đã bỏ qua', resolved: 'Đã hết' };
const XC_BULK_MAX = 50;      // one decide call per finding, in turn
function xcListHtml(list) {
  const open = xcState.dev.kpi.findingsOpen;
  if (!list.length) return open && xcState.state === 'open' ? uiNoMatch(open, 'data-xc-clear', 'phát hiện') : uiEmpty(`Không có phát hiện nào ở trạng thái ${XC_STATE[xcState.state].toLowerCase()}${xcState.q || xcState.level || xcState.rule ? ' khớp bộ lọc' : ''}.`);
  const pick = xcState.state === 'open';      // only an open finding can be ignored
  const codes = new Set(pick ? list.filter(xcMayDecide).map(f => f.code) : []);
  [...xcState.sel].forEach(c => { if (!codes.has(c)) xcState.sel.delete(c); });
  const rows = list.map(f => {
    const { t } = xcTitle(f);
    return `<li class="hm-row${codes.size ? ' has-pick' : ''}" role="option" id="xc-${esc(f.code)}" data-xc-open="${esc(f.code)}" aria-selected="${f.code === xcState.cur}">
      <span class="hm-lv lv-${f.level === 'info' ? 'na' : esc(f.level)}" aria-hidden="true"></span>${codes.has(f.code) ? `<input type="checkbox" class="hm-pick" tabindex="-1" data-xc-pick="${esc(f.code)}"${xcState.sel.has(f.code) ? ' checked' : ''} aria-label="${esc(`Chọn ${f.code}`)}">` : ''}<span class="hm-t">${esc(t)}</span>
      <span class="hm-r"><b>${esc(uiLevelText(f.level))}</b></span><span class="hm-m">${esc(f.ruleLabel)} <span class="mono">${esc(f.rule)}</span></span></li>`;
  }).join('');
  return `<section class="hm-split hm-sheet cp-split" data-sel-param="code" aria-label="Phát hiện đối soát"><div class="hm-list">
      ${codes.size ? `<div class="hm-bulk"><label><input type="checkbox" id="xcPickAll"> Chọn ${list.length > XC_BULK_MAX ? `${XC_BULK_MAX} dòng đầu` : 'tất cả đang hiện'}</label></div><div class="dc-bulk" id="xcBulk" role="status"></div>` : ''}
      <ul class="hm-rows" id="xcList" role="listbox" tabindex="0" aria-label="Phát hiện đối soát">${rows}</ul>
      <p class="hm-hint"><span>${fmtInt(list.length)} phát hiện</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển${pick ? ' · <kbd>Space</kbd> chọn' : ''}</span></p></div>
    <div class="hm-detail" id="xcDetail" aria-live="polite">${uiEmpty('Chọn một phát hiện ở danh sách bên trái.')}</div></section>`;
}

/* Selection bar and the tick boxes follow xcState.sel. */
function xcBulkSync(list, note = '') {
  const bar = $('#xcBulk'), n = xcState.sel.size, first = list.slice(0, XC_BULK_MAX);
  if (!bar) return;
  $$('[data-xc-pick]').forEach(c => { c.checked = xcState.sel.has(c.dataset.xcPick); });
  $('#xcPickAll').checked = first.length > 0 && first.every(f => xcState.sel.has(f.code));
  const crit = list.filter(f => xcState.sel.has(f.code) && f.level === 'crit').length;
  bar.innerHTML = n ? `<span><b>${fmtInt(n)}</b> phát hiện đã chọn${crit ? `, ${fmtInt(crit)} VƯỢT NGƯỠNG` : ''}</span> <button class="btn btn-secondary btn-sm" type="button" data-xc-bulk="resolve">Đã xử lý</button>
      <button class="btn btn-secondary btn-sm" type="button" data-xc-bulk="ignore">Bỏ qua…</button>
      <button class="btn btn-ghost btn-sm" type="button" data-xc-unpick>Bỏ chọn</button>${note ? ` <span class="muted-sub">${esc(note)}</span>` : ''}` : '';
  bar.classList.toggle('active', n > 0);
}

/* One reason (ignore) or one confirmation (resolve) for all picked findings; a failure does not stop the rest, the toast counts them.
   Undo reopens what was done. */
async function xcBulkDecide(action, list) {
  const codes = [...xcState.sel], crit = list.filter(f => xcState.sel.has(f.code) && f.level === 'crit').length;
  const n = `${fmtInt(codes.length)} phát hiện`, warn = crit ? `Trong đó ${fmtInt(crit)} phát hiện VƯỢT NGƯỠNG. ` : '';
  const run = async (reason) => {
    const done = [], failed = new Map();
    for (const code of codes) {
      try { await api.correlation.decide(code, { body: { action, reason } }); done.push(code); }
      catch (err) { if (!done.length && !failed.size && err.field) throw err; failed.set(err.message, (failed.get(err.message) || 0) + 1); }
    }
    if (reason !== null) { uiMarkClean(); $('#spDialog').close(); }
    const redraw = async () => { xcState.sel.clear(); xcState.cur = null; xcState.dev = null; await renderXcheckView('findings'); $('#xcList')?.focus(); };
    await redraw();
    uiToast([`${action === 'ignore' ? 'Đã bỏ qua' : 'Đã đánh dấu xử lý'} ${fmtInt(done.length)} phát hiện.`, ...[...failed].map(([m, k]) => `${fmtInt(k)} lỗi: ${m}`)].join(' '),
      done.length ? { undoLabel: 'Mở lại', undo: async () => {
        for (const code of done) await api.correlation.decide(code, { body: { action: 'reopen', reason: null } });
        await redraw();
      } } : {});
  };
  if (action === 'ignore') return xcIgnoreDialog(n, run, warn);
  if (await uiConfirm(`${warn}Đánh dấu ${n} đã xử lý? Vòng đồng bộ sau vẫn thấy thì phát hiện tự mở lại cùng mã.`, { danger: false, okLabel: 'Đánh dấu đã xử lý' })) {
    try { await run(null); } catch (err) { uiFail('Chưa cập nhật được phát hiện', err); }
  }
}

/* Detail of one finding: evidence + reconciliation code; the decision buttons live here. */
function xcSelect(code, open, focus) {
  const f = (xcState.fnd ? xcState.fnd.items : []).find(x => x.code === code), box = $('#xcDetail');
  if (!f || !box) return;
  xcState.cur = code;
  uiListSelect('#xcList', 'xcOpen', code, focus);
  uiSelHash({ code }, open);
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
  const ev = (f.detail || []).length ? `<ul class="en-links">${f.detail.map(e => `<li><span class="muted-sub">${esc(e.source)} · ${esc(e.field)}</span> ${xcEvValue(e)}</li>`).join('')}</ul>` : '';
  const tt = xcTitle(f);
  box.innerHTML = `${uiSheetBar('data-xc-back')}
    ${uiDetailHead(esc(tt.t), `${esc(f.ruleLabel)} · ${xcRuleLink(f.rule)}${tt.sub ? ` · ${esc(tt.sub)}` : ''}`, xcLevel(f.level))}
    ${xcTodoHtml(f)}
    ${uiDetailActions(xcActionButtons(f, 'btn-secondary'))}
    <dl class="sp-dl">
      <div class="sp-dl-item"><dt>Mã đối soát</dt><dd class="mono">${esc(f.code)}</dd></div>
      ${f.ci ? `<div class="sp-dl-item"><dt>Đối tượng</dt><dd>${xcCiLink(f.ci)}</dd></div>` : ''}
      <div class="sp-dl-item"><dt>Thấy từ</dt><dd>${esc(uiDateTime(f.firstSeen))}</dd></div>
      ${f.state === 'ignored' ? `<div class="sp-dl-item"><dt>Bỏ qua</dt><dd>đến ${esc(uiDateTime(f.ignoredUntil))} (${esc(f.ignoredBy || '')}: ${esc(f.ignoredReason || '')})</dd></div>` : ''}
    </dl>${ev ? `<div class="sp-h" role="heading" aria-level="4">Bằng chứng</div>${ev}` : ''}`;
  xcBindActions(box, () => {      // a decision moves the finding to another state view: leave it (close the phone sheet) and reload the list
    xcState.cur = null; uiSetHashParams({ code: '' });
    const split = box.closest('.hm-split');
    if (split.classList.contains('hm-open')) uiSheet(split, false);
    xcState.dev = null;      // the verdict, KPI and tab counts change with the decision
    return renderXcheckView('findings').then(() => $('#xcList')?.focus({ preventScroll: true }));
  });
  refreshIcons();
}

/* Wire the Bỏ qua… / Đã xử lý / Mở lại buttons of a mounted list; onDone re-renders. */
function xcBindActions(root, onDone) {
  const nav = activeNavId;      // “Mở lại” pressed after leaving the page redraws nothing
  const send = async (code, action, reason, written) => {
    await api.correlation.decide(code, { body: { action, reason } });
    if (written) written();      // the dialog goes before the page redraws: an open form would count as unsaved
    if (onDone && activeNavId === nav) await onDone();
  };
  const done = (code, text) => uiToast(`${text} ${code}.`, { undoLabel: 'Mở lại', undo: () => send(code, 'reopen', null) });
  root.querySelectorAll('[data-xc]').forEach(b => {
    b.onclick = async () => {
      const code = b.dataset.code, action = b.dataset.xc;
      if (action === 'ignore') { xcIgnoreDialog(`phát hiện ${code}`, async (reason) => { await send(code, action, reason, () => { uiMarkClean(); $('#spDialog').close(); }); done(code, 'Đã bỏ qua'); }); return; }
      if (action === 'resolve' && !(await uiConfirm(`Đánh dấu ${code} đã xử lý? Nếu vòng đồng bộ sau vẫn thấy, phát hiện tự mở lại cùng mã.`, { danger: false, okLabel: 'Đánh dấu đã xử lý' }))) return;
      try {
        await send(code, action, null);
        if (action === 'resolve') done(code, 'Đã đánh dấu xử lý'); else uiToast(`Đã mở lại ${code}.`);
      } catch (err) { uiFail(`Chưa cập nhật được phát hiện ${code}`, err); }
    };
  });
}

/* The reason stays in the box when it is refused (too short, or by the server). */
function xcIgnoreDialog(what, save, warn = '') {
  uiPanelDialog(`Bỏ qua ${esc(what)}`, `<form id="xcIgnForm" novalidate><p class="muted-sub">${esc(warn)}Ẩn 90 ngày, tự mở lại khi hết hạn.</p>
      <label class="field"><span>Lý do (ít nhất 5 ký tự)</span><textarea id="xcIgnReason" data-field="reason" rows="3" required maxlength="500"></textarea></label></form>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-primary btn-sm" type="submit" form="xcIgnForm" id="xcIgnGo">Bỏ qua</button>`);
  const box = $('#xcIgnReason'), go = $('#xcIgnGo');
  box.oninput = () => box.setCustomValidity('');
  $('#xcIgnForm').onsubmit = async (e) => {
    e.preventDefault();
    const reason = box.value.trim();
    box.setCustomValidity(reason && reason.length < 5 ? 'Nhập lý do ít nhất 5 ký tự.' : '');
    if (!uiFormValid(e.target)) return;
    go.disabled = true;
    try {
      await save(reason);
    } catch (err) {
      if (!uiFieldError(e.target, err)) uiSetStatus($('#spDialogMsg'), err.message, 'error');
    } finally { go.disabled = false; }
  };
}

/* One row per object (same IP, same machine, same open / closed state): roles and sources listed together, the earliest start kept. */
function xcIpByObject(rows) {
  const by = new Map();
  for (const b of rows) {
    const key = `${b.ip}|${b.ci ? `ci${b.ci.id}` : `${b.of ? `ci${b.of.id}` : b.label}`}|${b.current}|${b.endedAt || ''}`;
    const g = by.get(key);
    if (!g) { by.set(key, { ...b, roles: [b.roleLabel], sources: [[b.sourceLabel, b.sourceKey]] }); continue; }
    if (!g.roles.includes(b.roleLabel)) g.roles.push(b.roleLabel);
    g.sources.push([b.sourceLabel, b.sourceKey]);
    if (b.ci && !g.ci) g.ci = b.ci;
    if (b.firstSeen < g.firstSeen) g.firstSeen = b.firstSeen;
  }
  return [...by.values()];
}

function xcIpRowsHtml(rows, opts = {}) {
  if (!rows.length) return uiEmpty(opts.empty || 'Chưa có IP nào.');
  return `<div class="table-scroll"><table class="data-table table-stack table-stack-inline" data-ui-sort><thead><tr><th>IP</th><th>Vai trò</th><th>Đối tượng</th><th>Nguồn</th>
      <th>Từ</th><th>Đến</th></tr></thead><tbody>${rows.map(b => `<tr><td class="mono">${esc(b.ip)}</td><td data-label="Vai trò">${esc((b.roles || [b.roleLabel]).join(', '))}</td>
      <td class="wrap" data-label="Đối tượng"><span>${b.ci ? xcCiLink(b.ci) : `${esc(b.label || '—')}${b.of ? ` <span class="muted-sub">${xcCiLink(b.of)}</span>` : ''}`}</span></td>
      <td data-label="Nguồn">${(b.sources || [[b.sourceLabel, b.sourceKey]]).map(([l, k]) => `<span class="xc-src">${esc(l)} <span class="muted-sub">${esc(k)}</span></span>`).join('')}</td><td data-label="Từ">${esc(uiDateTime(b.firstSeen))}</td>
      <td data-label="Đến">${b.current ? uiTag('đang giữ') : esc(uiDateTime(b.endedAt))}</td></tr>`).join('')}</tbody></table></div>`;
}

/* Hồ sơ thiết bị — the correlation blocks of a physical server card (services/entities.server_card → "xcheck"). */
function xcDeviceHtml(x) {
  if (!x) return '';
  const seen = x.seenBy.length ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Nguồn</th><th>Bản ghi</th><th>Model</th><th>Thấy lần cuối</th></tr></thead>
      <tbody>${x.seenBy.map(s => `<tr><td>${esc(s.familyLabel)}</td><td class="wrap">${esc(s.label || '—')}</td><td>${esc(s.model || '—')}</td>
      <td>${esc(uiDateTime(s.lastSeen))}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted-sub">Chưa có trong chỉ mục serial (chờ vòng đồng bộ tới).</p>';
  const keys = x.keys.length ? `<ul class="en-links">${x.keys.map(k => `<li><span class="muted-sub">${esc(k.label)}</span> <span class="mono">${esc(k.value)}</span>
      ${k.strong ? '' : uiTag('khoá yếu', 'Ghép theo tên / IP: chỉ để liên kết, không hợp nhất thiết bị')}</li>`).join('')}</ul>` : '';
  const cur = x.ips.filter(b => b.current), old = x.ips.filter(b => !b.current);
  const parts = x.components.length ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Linh kiện</th><th>Serial</th><th>Model</th><th>Ghi chú</th></tr></thead>
      <tbody>${x.components.map(c => `<tr><td>${esc(c.label || '—')}</td><td class="mono">${esc(c.serial)}</td><td>${esc(c.model || '—')}</td>
      <td>${c.predictive ? uiLevelPill('crit') + ' dự báo hỏng' : ''}</td></tr>`).join('')}</tbody></table></div>` : '';
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Đối soát (${esc(fmtInt(x.findings.length))})</div>
      ${xcFindingsHtml(x.findings, { actions: true, ciLink: false, empty: 'Các nguồn khớp nhau: không có phát hiện đối soát.' })}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Định danh &amp; khoá</div>
      <p class="panel-sub">Nguồn nào báo serial này, lần thấy cuối; khoá yếu chỉ dùng để liên kết.</p>${seen}${keys}</section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Mạng / IP</div>
      ${xcIpRowsHtml(cur, { empty: 'Không nguồn nào đang báo IP của máy này.' })}
      ${old.length ? `<details class="rpt-opts"><summary>Lịch sử 13 tháng (${esc(fmtInt(old.length))})</summary>${xcIpRowsHtml(old)}</details>` : ''}</section>
    ${parts ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Linh kiện (${esc(fmtInt(x.components.length))})</div>${parts}</section>` : ''}`;
}

/* ---------- Kiểm kê → Đối soát (#/assets/xcheck) ---------- */
const xcState = { tab: 'findings', q: '', level: '', rule: '', missing: '', state: 'open', issues: false, rules: [], cur: null, sel: new Set(), seq: 0, t: 0 };
const XC_CELL = { yes: ['ok', '●', 'Có'], no: ['na', '—', 'Không có'], diff: ['warn', '≠', 'Có nhưng lệch model'] };

const XC_URL = ['tab', 'q', 'level', 'rule', 'missing', 'state', 'issues'];
const XC_DEFAULT = { tab: 'findings', state: 'open' };
const xcSyncUrl = () => uiSetHashParams(Object.fromEntries(XC_URL.map(k => [k, k === 'issues' ? (xcState.issues ? '1' : '') : xcState[k] === (XC_DEFAULT[k] || '') ? '' : xcState[k]])));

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
    for (const k of XC_URL) if (q.has(k)) xcState[k] = k === 'issues' ? q.get(k) !== '0' : q.get(k);
    if (!q.has('tab') && (q.has('rule') || q.has('q') || q.has('code'))) xcState.tab = 'findings';      // deep link from the inbox wins over the last tab
    if (q.has('code')) { xcState.cur = q.get('code'); xcState.deep = true; }
  }
  if (!only || !xcState.dev) mount.innerHTML = uiLoading();
  const seq = ++xcState.seq;
  try {
    const [dev, fnd] = await Promise.all([
      only === 'findings' && xcState.dev ? xcState.dev : api.correlation.devices({ query: xcQuery() }),
      only === 'devices' && xcState.fnd ? xcState.fnd : api.correlation.findings({ query: xcQuery({ state: xcState.state }) })]);
    if (seq !== xcState.seq) return;      // a newer read (another keystroke) is on its way
    xcState.dev = dev; xcState.fnd = fnd;
    xcDraw(mount, dev, fnd);
  } catch (err) { if (seq === xcState.seq) mount.innerHTML = uiError(err.message); }
}

/* Verdict from the unfiltered KPI (the list below follows the filters): level by worst open finding, the rule with the most. */
function xcVerdict(k, ownerScope) {
  if (!k.devices) return uiNote('Chưa có nguồn để đối soát — khai nguồn ở Cài đặt → Nguồn dữ liệu.');
  const lv = k.findingsCrit ? 'crit' : k.findingsBad ? 'bad' : k.findingsWarn ? 'warn' : 'ok';
  const info = k.findingsOpen - k.findingsCrit - k.findingsBad - k.findingsWarn;
  const meta = `${fmtInt(k.devices)} thiết bị · ${fmtInt(k.findingsOpen - info)} phát hiện cần xử lý`;
  const infoPt = info ? [`${fmtInt(info)} mục thông tin.`] : [], ownPt = ownerScope ? ['Số trong khối này là toàn tổ chức, không theo bộ lọc Owner.'] : [];
  if (lv === 'ok') return uiVerdict('ok', meta, 'Các nguồn khớp nhau, không có phát hiện đối soát nào ở mức theo dõi trở lên.', [...infoPt, ...ownPt], 'Kết luận đối soát');
  const w = k.worst, more = k.findingsCrit + k.findingsBad + k.findingsWarn - 1;
  return uiVerdict(lv, meta, `${w.title.split(' — ')[0].replace(/ \([^()]*\)$/, '')}.${more > 0 ? ` Còn ${fmtInt(more)} phát hiện khác cần xử lý.` : ''}`, ownPt, 'Kết luận đối soát',
    `${ownerScope ? '' : `<a class="btn btn-primary btn-sm" href="${esc(xcHref({ code: w.code }))}">Mở phát hiện ${esc(w.code)}</a> `}quy tắc ${xcRuleLink(w.rule)}`);
}

/* Findings tab as filtered on screen. The server Excel (matrix + open findings) follows q / level / rule / missing but not the state select or "chỉ mục cần xử lý". */
function xcExport(btn, fnd) {
  const items = xcShownFindings(fnd), ign = xcState.state === 'ignored';
  const rule = xcState.rules.find(r => r.rule === xcState.rule);
  return uiExportList({ btn, filename: 'ICO_Doi_soat_phat_hien', title: 'Phát hiện đối soát',
    cols: [['code', 'Mã'], ['level', 'Mức'], ['rule', 'Quy tắc'], ['ruleLabel', 'Tên quy tắc'], ['title', 'Phát hiện'], ['ci', 'Đối tượng'], ['ip', 'IP'], ['state', 'Trạng thái'], ['firstSeen', 'Thấy từ'],
      ...(ign ? [['ignoredUntil', 'Bỏ qua đến'], ['ignoredBy', 'Người bỏ qua'], ['ignoredReason', 'Lý do']] : [])],
    rows: items.map(f => ({ code: f.code, level: uiLevelText(f.level), rule: f.rule, ruleLabel: f.ruleLabel, title: f.title, ci: f.ci ? f.ci.name : '', ip: f.ci && f.ci.ip || '',
      state: XC_STATE[f.state] || f.state, firstSeen: uiDateTime(f.firstSeen, 'full'),
      ...(ign ? { ignoredUntil: uiDateText(f.ignoredUntil), ignoredBy: f.ignoredBy || '', ignoredReason: f.ignoredReason || '' } : {}) })),
    notes: [['Trạng thái', uiSelectText($('#xcStateSel'))], ['Tìm', xcState.q], ['Mức', uiLevelText(xcState.level)], ['Quy tắc', rule ? `${rule.rule} · ${rule.label}` : ''],
      ['Chỉ mục cần xử lý', xcState.issues && 'Bật'], fnd.hasMore && ['Giới hạn', `Chỉ gồm ${fmtInt(fnd.items.length)} / ${fmtInt(fnd.total)} phát hiện đầu (trước khi lọc mục thông tin).`]] });
}

function xcDraw(mount, dev, fnd) {
  const keep = uiSheetKeep(mount);
  const k = dev.kpi, shown = xcShownFindings(fnd);
  if (fnd.rules.length) xcState.rules = fnd.rules;
  const worstRank = (r) => (r.findings.length ? 9 - (UI_LEVEL_RANK[r.findings[0].level] ?? 8) : -1);      // bigger = worse: "desc" puts the worst first
  const items = applySort(dev.items, 'xcTable', (r, key) => (key === 'findings' ? worstRank(r) : key === 'dellEnd' ? r.dellEnd || '' : r.serial));
  const rows = items.map(r => `<tr><td>${uiEntityLink('server', r.serial, '', true)}<span class="muted-sub">${esc([r.name !== r.serial ? r.name : '', r.model].filter(Boolean).join(' · '))}</span></td>
      ${dev.families.map(f => { const [tone, glyph, text] = XC_CELL[r.cells[f]]; return `<td class="xc-cell" data-label="${esc(dev.familyLabels[f])}"><span class="xc-mark ${tone}" aria-label="${esc(text)}">${glyph}</span></td>`; }).join('')}
      <td data-label="Bảo hành Dell">${r.dellEnd ? esc(uiDateTime(r.dellEnd, 'date')) : '—'}</td>
      <td class="wrap" data-v="${r.findings.length}" data-label="Phát hiện"><span>${r.findings.length ? xcDevFinding(r) : '—'}</span></td></tr>`).join('');
  const filtered = !!(xcState.q || xcState.level || xcState.rule);
  const count = (n, all) => (filtered && all != null ? `${fmtInt(n)} / ${fmtInt(all)}` : fmtInt(n));      // a filtered zero shows what it was taken from
  const tabs = [['findings', `Phát hiện (${count(fnd.total, xcState.state === 'open' ? k.findingsOpen : null)})`], ['devices', `Thiết bị (${count(dev.total, k.devices)})`]];
  const sel = (id, label, options) => uiSelectField(id, label, options, 'hw-filter');
  const report = uiMoreMenu([{ attr: 'data-xc-dl="pdf"', label: 'Xuất PDF' }, { attr: 'data-xc-dl="xlsx"', label: 'Xuất Excel' },
    xcState.tab === 'findings' && shown.length && { attr: 'data-xc-xlsx', label: `Danh sách đang lọc (Excel, ${fmtInt(shown.length)})` }], 'Báo cáo đối soát', { text: 'Xuất báo cáo', icon: 'file-text' });
  const filtersOn = [xcState.level, xcState.rule, xcState.tab === 'devices' ? xcState.missing : xcState.state !== 'open', xcState.tab === 'findings' && xcState.issues].filter(Boolean).length;
  const tabbar = `<div class="sim-tabbar" role="tablist" aria-label="Đối soát">${tabs.map(([key, t]) => `<button class="sim-tab${key === xcState.tab ? ' active' : ''}" type="button" role="tab"
        aria-selected="${key === xcState.tab}" data-xc-tab="${key}">${esc(t)}</button>`).join('')}</div>`;
  const bar = `${uiPhone() ? tabbar : ''}
    ${uiListBar({ qAttr: 'id="xcQ"', q: xcState.q, placeholder: 'Serial, mã, tên…',
      extra: uiPhoneFold(`${sel('xcLevel', 'Mức', `${uiOption('', 'Mọi mức', xcState.level)}${['crit', 'bad', 'warn', 'info'].map(l => uiOption(l, uiLevelText(l), xcState.level)).join('')}`)}
        ${sel('xcRule', 'Quy tắc', `${uiOption('', 'Mọi quy tắc', xcState.rule)}${xcState.rules.map(r => uiOption(r.rule, `${r.rule} · ${r.label}`, xcState.rule)).join('')}`)}
        ${xcState.tab === 'devices' ? sel('xcMissing', 'Thiếu ở nguồn', `${uiOption('', 'Mọi nguồn', xcState.missing)}${dev.families.map(f => uiOption(f, `Thiếu ở ${dev.familyLabels[f]}`, xcState.missing)).join('')}`)
          : sel('xcStateSel', 'Trạng thái', Object.entries(XC_STATE).map(([v, t]) => uiOption(v, t, xcState.state)).join(''))}
        ${xcState.tab === 'findings' ? `<label class="infra-check"><input type="checkbox" data-xc-issues${xcState.issues ? ' checked' : ''}> Chỉ mục cần xử lý</label>` : ''}${uiPhone() ? report : ''}`, { active: filtersOn }) })}`;
  const split = xcState.tab === 'devices'
    ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Thiết bị × nguồn"><table class="data-table infra-table table-stack table-stack-inline" id="xcTable">
            <caption class="sr-only">Thiết bị theo serial và nguồn đang thấy</caption>
            <thead><tr><th data-key="serial">Serial</th>${dev.families.map(f => `<th class="xc-cell">${esc(dev.familyLabels[f])}</th>`).join('')}<th data-key="dellEnd">Bảo hành Dell</th><th data-key="findings">Phát hiện</th></tr></thead>
            <tbody>${rows || uiNoMatchRow(dev.families.length + 3, k.devices, 'data-xc-clear', 'thiết bị', 'Chưa có thiết bị nào.')}</tbody></table></div>
          <p class="muted-sub">● có · — không có · ≠ có nhưng lệch model. ${fmtInt(dev.items.length)} / ${fmtInt(dev.total)} thiết bị${dev.hasMore ? ' (500 dòng đầu)' : ''}.</p>`
    : xcListHtml(shown);
  // verdict → the list card → KPI (a phone shows the list right under the sentence)
  mount.innerHTML = `${dev.ownerScope ? uiNote(dev.ownerScope) : ''}
    ${uiListPage({ verdict: xcVerdict(k, dev.ownerScope), title: `Đối soát dữ liệu ${uiInfo('Các nguồn có khớp nhau theo serial, IP và sổ tài sản không. Mã đối soát giữ nguyên giữa các vòng đồng bộ.', 'Đối soát dữ liệu')}`,
      actions: uiPhone() ? '' : `${tabbar}${report}`, bar, split })}
    ${uiKpiStrip([
      { label: 'Thiết bị', value: uiNumber(k.devices), sub: `${uiNumber(k.running)} đang chạy` },
      { label: 'Đủ dữ liệu 3 nguồn', value: k.completePct == null ? '—' : `${uiNumber(k.completePct)} %`,
        ...(k.completePct == null ? { subHtml: `${uiTag('Chưa có nguồn')} <button class="link-btn" type="button" data-nav-link="set-sources">Nguồn dữ liệu</button>` } : { sub: 'đang chạy + sổ thiết bị + bảo hành' }) },
      { label: 'Phát hiện mở', value: uiNumber(k.findingsOpen), sub: `${uiNumber(k.findingsCrit)} vượt ngưỡng`,
        status: k.findingsCrit ? { cls: 'crit', text: 'VƯỢT NGƯỠNG' } : undefined },
      { label: 'IP trùng', value: uiNumber(k.ipConflicts), subHtml: `quy tắc ${xcRuleLink('I01')}`, status: k.ipConflicts ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined },
    ])}`;
  // findings and the menu badge ("32 việc") are two units: say how they join
  homeInboxOpen().then((d) => {
    const n = (homeCounts(d.items || [])['tab:assets-xcheck'] || {}).n, meta = $('.verdict-meta span:last-child', mount);
    if (n && meta && !meta.dataset.jobs) { meta.dataset.jobs = '1'; meta.textContent += `, gộp trong ${fmtInt(n)} việc ở Inbox`; }
  }).catch(() => { /* optional words */ });
  mount.querySelectorAll('[data-xc-tab]').forEach(b => { b.onclick = () => { xcState.tab = b.dataset.xcTab; xcSyncUrl(); xcDraw(mount, dev, fnd); }; });
  const reload = () => { xcSyncUrl(); renderXcheckView(); };
  mount.querySelectorAll('[data-xc-clear]').forEach(b => { b.onclick = () => { Object.assign(xcState, { q: '', level: '', rule: '', missing: '', issues: false }); reload(); }; });
  const q = $('#xcQ');
  const search = async () => {
    clearTimeout(xcState.t);
    if (q.value.trim() === xcState.q) return;
    xcState.q = q.value.trim(); xcSyncUrl();
    const pos = q.selectionStart, typing = document.activeElement === q;
    await renderXcheckView('search');
    const el = $('#xcQ');
    if (el && typing) { el.focus(); el.setSelectionRange(pos, pos); }
  };
  q.oninput = () => { clearTimeout(xcState.t); xcState.t = setTimeout(search, 300); };
  q.onkeydown = (e) => { if (e.key === 'Enter') search(); };
  $('#xcLevel').onchange = (e) => { xcState.level = e.target.value; reload(); };
  $('#xcRule').onchange = (e) => { xcState.rule = e.target.value; reload(); };
  const iss = $('[data-xc-issues]'); if (iss) iss.onchange = (e) => { xcState.issues = e.target.checked; xcSyncUrl(); xcDraw(mount, dev, fnd); };
  const ms = $('#xcMissing'); if (ms) ms.onchange = (e) => { xcState.missing = e.target.value; xcSyncUrl(); renderXcheckView('devices'); };
  const st = $('#xcStateSel'); if (st) st.onchange = (e) => { xcState.state = e.target.value; xcSyncUrl(); renderXcheckView('findings'); };
  const xl = $('[data-xc-xlsx]'); if (xl) xl.onclick = () => xcExport(xl, fnd);
  mount.querySelectorAll('[data-xc-dl]').forEach(b => {
    b.onclick = () => ({ pdf: api.correlation.reportPdf, xlsx: api.correlation.reportXlsx })[b.dataset.xcDl].download({ query: xcQuery() }, `ICO_Doi_soat_du_lieu.${b.dataset.xcDl}`);
  });
  if (xcState.tab === 'devices') {
    bindSortableHeaders('xcTable', 'xcTable', () => xcDraw(mount, dev, fnd));
    highlightSortHeaders('xcTable', 'xcTable');
    uiPhoneRows($('#xcTable'), 15);
  }
  const open = $('#xcList');
  if (open) {
    mount.onchange = (e) => {
      const t = e.target;
      if (t.id === 'xcPickAll') {
        xcState.sel.clear();
        if (t.checked) shown.slice(0, XC_BULK_MAX).forEach(f => xcState.sel.add(f.code));
        xcBulkSync(shown);
      } else if (t.dataset.xcPick) {
        const full = t.checked && xcState.sel.size >= XC_BULK_MAX;
        if (!t.checked) xcState.sel.delete(t.dataset.xcPick); else if (!full) xcState.sel.add(t.dataset.xcPick);
        xcBulkSync(shown, full ? `Mỗi lần tối đa ${XC_BULK_MAX} phát hiện.` : '');
      }
    };
    xcBulkSync(shown);
    mount.onclick = (e) => {
      if (e.target.matches('.hm-pick')) return;
      const bulk = e.target.closest('[data-xc-bulk]');
      if (bulk) { xcBulkDecide(bulk.dataset.xcBulk, shown); return; }
      if (e.target.closest('[data-xc-unpick]')) { xcState.sel.clear(); xcBulkSync(shown); return; }
      if (e.target.closest('[data-xc-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
      const row = e.target.closest('[data-xc-open]');
      if (row) xcSelect(row.dataset.xcOpen, true);
    };
    open.onkeydown = (e) => {
      if (e.key === ' ') { e.preventDefault(); $(`[data-xc-pick="${xcState.cur}"]`)?.click(); return; }
      uiListKeys(e, 'xcOpen', xcState.cur, (k) => xcSelect(k, false, true), () => uiFocusDetail('#xcDetail'));
    };
    if (!xcState.deep) xcState.cur = uiListPick('#xcList', 'xcOpen', xcState.cur) || null;      // a wide screen opens the first finding when nothing is picked
    keep();
    if (xcState.cur && fnd.items.some(f => f.code === xcState.cur)) xcSelect(xcState.cur, xcState.deep);
    else xcState.cur = null;
    uiPhoneRows($('#xcList'), 20);      // 169 findings are not one scroll on a phone
  }
  xcState.deep = false;      // a deep link counts once, on whichever tab it landed
  refreshIcons();
}

/* ---------- Kiểm kê → Tra IP (#/assets/ip) ---------- */
/* IPv4, optionally /22–/32; anything with ':' is IPv6 and judged by the server. */
function ipInputOk(v) {
  if (v.includes(':')) return true;
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?:\/(\d{1,2}))?$/.exec(v);
  return !!m && m.slice(1, 5).every(o => +o <= 255) && (m[5] === undefined || (+m[5] >= 22 && +m[5] <= 32));
}
async function renderIpLookupView() {
  const mount = $('#ipLookupMount');
  if (!mount) return;
  const q = new URLSearchParams((location.hash.split('?')[1]) || '');
  const ip = q.get('ip') || '';
  mount.innerHTML = `<section class="panel">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Tra IP</div>
        <p class="panel-sub">Ai đang giữ IP (hoặc cả dải /22 trở xuống), giữ từ khi nào, trước đó là máy nào. Chỉ đọc từ nguồn đã khai, ICO không dò mạng.</p></div></div>
      <form class="xc-ip-form" id="ipForm" novalidate>
        <label class="field"><span>IP hoặc dải mạng</span><input id="ipIn" data-field="ip" value="${esc(ip)}" placeholder="10.1.2.3 hoặc 10.1.2.0/24" required maxlength="64"></label>
        <label class="field"><span>Tại thời điểm</span><input id="ipAt" data-datetime></label>
        <button class="btn btn-primary btn-sm" type="submit"><i data-lucide="search"></i>Tra</button>
      </form>
      <div id="ipRecent"></div><div id="ipOut"></div></section>`;
  xcDrawRecent();
  $('#ipIn').addEventListener('input', (e) => e.target.setCustomValidity(''));
  $('#ipForm').onsubmit = (e) => { e.preventDefault(); ipLookup(); };
  refreshIcons();
  if (ip) ipLookup();
}

/* The last IPs looked up in this browser (a per-viewer shortcut only). */
const xcRecentIps = () => { try { return JSON.parse(localStorage.getItem('ico.recentIps') || '[]'); } catch (err) { return []; } };
function xcDrawRecent() {
  const box = $('#ipRecent'), list = xcRecentIps();
  if (!box) return;
  box.innerHTML = list.length ? `<p class="xc-recent"><span class="muted-sub">Vừa tra:</span>${list.map(ip => `<button class="btn btn-secondary btn-sm mono" type="button" data-ip-recent="${esc(ip)}">${esc(ip)}</button>`).join('')}</p>` : '';
  box.onclick = (e) => { const b = e.target.closest('[data-ip-recent]'); if (b) { $('#ipIn').value = b.dataset.ipRecent; ipLookup(); } };
}

async function ipLookup() {
  const out = $('#ipOut');
  const form = $('#ipForm'), v = $('#ipIn').value.trim();
  $('#ipIn').setCustomValidity(!v || ipInputOk(v) ? '' : 'Nhập IPv4 như 10.1.2.3 hoặc dải từ /22 đến /32.');
  if (!uiFormValid(form)) { out.innerHTML = ''; return; }      // never the previous IP's answer under an error
  uiSetHashParams({ ip: v });
  try { localStorage.setItem('ico.recentIps', JSON.stringify([v, ...xcRecentIps().filter(x => x !== v)].slice(0, 6))); } catch (err) { /* private mode */ }
  xcDrawRecent();
  out.innerHTML = uiLoading();
  try {
    if (v.includes('/')) {
      const r = await api.correlation.cidr({ query: { cidr: v } });
      const cis = new Map();      // address → the machines the sources name for it
      r.rows.forEach(b => { if (b.ci) (cis.get(b.ip) || cis.set(b.ip, new Map()).get(b.ip)).set(b.ci.id, b.ci); });
      r.rows.forEach(b => { if (!b.ci && cis.get(b.ip)?.size === 1) b.of = [...cis.get(b.ip).values()][0]; });
      const dup = [...cis].filter(([, m]) => m.size > 1).map(([ip]) => ip);
      const rows = xcIpByObject(r.rows);      // the same address on two sources is one line
      out.innerHTML = `<p class="muted-sub">${esc(r.cidr)}: ${fmtInt(new Set(rows.map(b => b.ip)).size)} IP đang được giữ.</p>${dup.length ? uiNote(`${fmtInt(dup.length)} IP có nhiều máy cùng giữ: ${dup.join(', ')}. Tra từng IP để xem phát hiện.`) : ''}${xcIpRowsHtml(rows.sort((a, b) => dup.includes(b.ip) - dup.includes(a.ip)), { empty: 'Không IP nào trong dải này đang được nguồn báo.' })}`;
      return;
    }
    const at = $('#ipAt').value ? new Date($('#ipAt').value).toISOString() : '';
    const r = await api.correlation.ipLookup(v, { query: at ? { at } : undefined });
    const past = r.history.filter(b => !b.current);      // open bindings are the "Đang giữ" rows: never twice
    let link = '';
    if (r.conflict) {
      const f = (await api.correlation.findings({ query: { rule: 'I01', q: r.ip, state: 'open' } }).catch(() => null))?.items.find(x => x.title.split(/[^\d.]+/).includes(r.ip));
      link = f ? `<a class="inline-link" href="${esc(xcHref({ code: f.code }))}">Xem phát hiện ${esc(f.code)}</a>` : `Xem các phát hiện quy tắc ${xcRuleLink('I01')}`;
    }
    // one machine behind the holders: a source that only has a name (IPAM) links to it too
    const cis = [...new Map(r.holders.filter(b => b.ci).map(b => [b.ci.id, b.ci])).values()];
    if (!r.conflict && cis.length === 1) r.holders.forEach(b => { if (!b.ci) b.of = cis[0]; });
    const owners = cis.length ? cis.map(xcCiLink) : [...new Set(r.holders.map(b => b.label).filter(Boolean))].map(esc);
    const answer = r.conflict || !owners.length ? '' : `<p><strong>IP ${esc(r.ip)} ${at ? 'lúc đó do' : 'đang do'} ${owners.join(', ')} giữ</strong> <span class="muted-sub">theo ${esc([...new Set(r.holders.map(b => b.sourceLabel))].join(', '))}</span></p>`;
    const net = !r.holders.length && /^(\d+\.\d+\.\d+)\.\d+$/.exec(r.ip);
    out.innerHTML = `${r.conflict ? `<div class="insight-box">${uiLevelPill('bad')} IP ${esc(r.ip)} đang ở nhiều máy cùng lúc. ${link}</div>` : answer}
      <div class="panel-title" role="heading" aria-level="3">${at ? 'Đang giữ tại thời điểm đã chọn' : 'Đang giữ'}</div>
      ${xcIpRowsHtml(xcIpByObject(r.holders), { empty: at ? 'Không ai giữ IP này tại thời điểm đó.' : 'Không nguồn nào đang báo IP này.' })}
      ${net ? `<p><button class="btn btn-secondary btn-sm" type="button" id="ipNet">Tra cả dải ${esc(`${net[1]}.0/24`)}</button></p>` : ''}
      <div class="panel-title" role="heading" aria-level="3">Đã gán trước đây (13 tháng)</div>${xcIpRowsHtml(xcIpByObject(past), { empty: 'Chưa có lần gán nào đã đóng.' })}`;
    if (net) $('#ipNet').onclick = () => { $('#ipIn').value = `${net[1]}.0/24`; ipLookup(); };
  } catch (err) { if (uiFieldError(form, err)) out.innerHTML = ''; else out.innerHTML = uiError(err.message); }
}
