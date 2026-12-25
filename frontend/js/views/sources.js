/* =========================================================
   Settings → Kết nối nguồn dữ liệu (admin): vCenter and backup
   servers added from the UI. Secrets are write-only: the API only
   says whether one is saved.
   ========================================================= */

const srcState = { items: [], domainTypes: [], editing: null, kind: 'vcenter', keyTyped: false, picked: new Set() };
const SRC_DEFAULTS = {
  vcenter: { port: 443, user: 'infra.mon@vsphere.local', title: 'vCenter', label: 'vCenter', hostHint: 'vcenter01.corp.local', nameHint: 'vCenter HCM DC1', keyHint: 'vc-hcm-01' },
  proxmox: { port: 8006, user: '', title: 'cụm Proxmox VE', label: 'Proxmox VE', userLabel: 'Token ID (user@realm!token)',
    passLabel: 'Secret của API token', userHint: 'ico@pve!monitor', hostHint: 'pve01.corp.local' },
  nutanix: { port: 9440, user: '', title: 'cụm Nutanix (Prism Element)', label: 'Nutanix AHV', userLabel: 'Tài khoản Viewer (chỉ đọc)',
    userHint: 'ico_ro', hostHint: 'IP ảo của cụm Prism Element' },
  netbackup: { port: 1556, user: '', title: 'máy chủ backup (NetBackup)', label: 'Backup', keyLabel: 'API key (thay cho user / mật khẩu)', hostHint: 'nbu-primary.corp.local', userHint: 'ico_ro (user NetBackup chỉ đọc)', nameHint: 'NetBackup HCM', keyHint: 'nbu-hcm-01' },
  pure: { port: 443, user: '', title: 'mảng Pure FlashArray', label: 'Pure FlashArray', keyLabel: 'API token (user role readonly)', hostHint: 'pure01.corp.local', nameHint: 'Pure FlashArray HCM', keyHint: 'pure-hcm-01' },
  netapp: { port: 443, user: 'ico_ro', title: 'cụm NetApp ONTAP', label: 'NetApp ONTAP', hostHint: 'netapp-cluster.corp.local', nameHint: 'NetApp HCM', keyHint: 'ntap-hcm-01' },
  gestioip: { port: 443, user: '', title: 'GestióIP IPAM', label: 'GestióIP', userLabel: 'Tài khoản đọc (API)',
    userHint: 'ico_ro', hostHint: 'ipam.corp.local' },
  sdp: { port: 8443, user: '', title: 'ServiceDesk Plus (On-Premises)', label: 'ServiceDesk Plus',
    keyLabel: 'Technician key (tài khoản chỉ xem yêu cầu)', hostHint: 'sdp.corp.local' },
  ome: { port: 443, user: '', title: 'Dell OpenManage Enterprise', label: 'Dell OME', userLabel: 'Tài khoản Viewer (chỉ đọc)',
    userHint: 'ico_ro', hostHint: 'ome01.corp.local' },
  zabbix: { port: 443, user: '', title: 'Zabbix (giám sát)', label: 'Zabbix', keyLabel: 'API token (user chỉ đọc)', hostHint: 'zabbix.corp.local' },
  flex: { port: 443, user: '', title: 'Flex Appliance (Veritas)', label: 'Flex Appliance', keyLabel: 'Personal API token (tài khoản chỉ đọc)', hostHint: 'flex-console.corp.local' },
  elastic: { port: 443, user: '', title: 'Elastic Fleet (HSOC)', label: 'Elastic Fleet', keyLabel: 'API key Fleet (quyền đọc agent)', hostHint: 'kibana.corp.local' },
  pmp: { port: 8383, user: '', title: 'Patch Manager Plus', label: 'Patch Manager Plus', keyLabel: 'Authtoken (quyền đọc máy)', hostHint: 'pmp.corp.local' },
  sophos: { port: 443, user: '', host: 'api.central.sophos.com', title: 'Sophos Central', label: 'Sophos Central', userLabel: 'Client ID',
    passLabel: 'Client Secret', userHint: 'Service Principal Read-Only', hostHint: 'api.central.sophos.com' },
};
/* Which credential fields each kind uses: user + password, API key / token, NetBackup-only fields. */
const SRC_FIELDS = { vcenter: ['up', 'vmw'], proxmox: ['up', 'pve'], nutanix: ['up'], netbackup: ['up', 'key', 'nbu'], pure: ['key'], netapp: ['up'], ome: ['up'], gestioip: ['up', 'ipam', 'std'], sdp: ['key', 'sdp'], sophos: ['up'], zabbix: ['key', 'zbx'], flex: ['key'], elastic: ['key', 'std', 'fleet'], pmp: ['key', 'std'] };

function srcSetStatus(msg, isErr) { uiSetStatus('#srcStatus', msg, isErr ? 'error' : ''); }

function srcAuthLabel(it) {
  if (it.demo) return uiTag('Demo');
  const parts = [];
  if (it.hasApiKey) parts.push('API key');
  if (it.username) parts.push(esc(it.username) + (it.hasPassword ? '' : ' <span class="tone-crit">(thiếu mật khẩu)</span>'));
  if (!parts.length) return '<span class="tone-crit">Thiếu thông tin đăng nhập</span>';
  if (it.secretsReadable === false) parts.push('<span class="tone-crit">không giải mã được — nhập lại</span>');
  return parts.join('<br>');
}

function srcExpiryHtml(it) {
  if (!it.credentialExpires) return '';
  const n = it.credentialDaysLeft;
  const [y, m, d] = it.credentialExpires.split('-');
  const pill = it.credentialLevel ? uiPill(it.credentialLevel, n < 0 ? 'Đã hết hạn' : n === 0 ? 'Hết hạn hôm nay' : `Còn ${n} ngày`) : '';
  return `<span class="muted-sub">Key hết hạn ${d}/${m}/${y}</span>${pill}`;
}

function srcRow(it) {
  const kind = (SRC_DEFAULTS[it.kind] || {}).label || it.kind;
  const test = srcConnHtml(it);
  const origin = it.origin === 'env'
    ? `Biến môi trường${it.replacedByUi ? '<span class="muted-sub">đã thay bằng cấu hình giao diện — có thể xoá biến</span>' : ''}`
    : `Giao diện<span class="muted-sub">${esc(it.updatedBy || '')}</span>`;
  const toggle = it.origin === 'ui'
    ? `<label class="switch" title="Bật / tắt đồng bộ"><input type="checkbox" role="switch" data-src-toggle="${it.id}" ${it.enabled ? 'checked' : ''} aria-label="Bật ${esc(it.name)}"><span class="slider"></span></label>`
    : `<span class="muted-sub">${it.replacedByUi ? 'Không dùng' : 'Luôn bật'}</span>`;
  const actions = it.origin === 'ui'
    ? `${it.enabled ? `<button class="btn btn-secondary btn-sm src-sync-btn" type="button" data-src-sync="${it.id}" title="Đồng bộ ${esc(it.name)} ngay (chỉ đọc)" aria-label="Đồng bộ ${esc(it.name)} ngay"><i data-lucide="refresh-cw"></i></button>` : ''}
       <button class="btn btn-secondary btn-sm" type="button" data-src-edit="${it.id}">Sửa</button>
       <button class="btn btn-secondary btn-sm btn-danger" type="button" data-src-del="${it.id}">Xoá</button>`
    : '';
  const pick = it.origin === 'ui' ? `<label class="set-check src-pick"><input type="checkbox" data-src-pick="${it.id}" data-nodirty aria-label="Chọn ${esc(it.name)}"${srcState.picked.has(it.id) ? ' checked' : ''}></label>` : '';
  return `<tr class="${it.origin === 'env' && it.replacedByUi ? 'muted-row' : ''}">
    <td><span class="src-name">${pick}<span><b>${esc(it.name)}</b><span class="muted-sub">${kind} · ${esc(it.key)}</span></span></span></td>
    <td data-label="Địa chỉ">${esc(it.host)}:${esc(String(it.port))}${it.verifySsl ? '<span class="muted-sub">Kiểm tra TLS</span>' : ''}</td>
    <td data-label="Xác thực"><span>${srcAuthLabel(it)}${srcExpiryHtml(it)}</span></td><td data-label="Cấu hình từ"><span>${origin}</span></td><td class="wrap" data-label="Trạng thái" data-fold-keep><span>${test}</span></td><td data-label="Bật" data-fold-keep>${toggle}</td><td class="src-actions stack-actions">${actions}</td></tr>`;
}

async function loadSources() {
  const body = $('#srcTable tbody');
  if (!body.childElementCount) body.innerHTML = `<tr><td colspan="7">${uiLoading()}</td></tr>`;
  try {
    const r = await api.sources.listSources();
    srcState.items = r.items;
    srcState.domainTypes = r.domainTypes;
    srcKeyBox(r);
    $('#btnSrcImportEnv').classList.toggle('hidden', !r.items.some(i => i.origin === 'env' && !i.replacedByUi && i.kind !== 'flex'));
    srcState.picked = new Set(r.items.filter(i => i.origin === 'ui' && srcState.picked.has(i.id)).map(i => i.id));
    $('#srcTable tbody').innerHTML = r.items.length ? r.items.map(srcRow).join('')
      : uiEmptyRow(7, 'Chưa có nguồn dữ liệu — bấm “Thêm nguồn” rồi chọn loại.');
    refreshIcons();
  } catch (err) {      // without the source list, "no orphaned data" would be a claim about nothing
    $('#srcTable tbody').innerHTML = `<tr><td colspan="7">${uiError(err.message, 'data-src-retry')}</td></tr>`;
    $('#srcOrphans').innerHTML = '';
    return;
  }
  srcFind();
  srcBulkSync();
  loadOrphans();
}

/* Several sources at once: sync, turn on, turn off (the UI-made ones; environment sources are read-only). */
function srcBulkSync() {
  const table = $('#srcTable');
  if (!$('#srcBulk')) (table.closest('.table-scroll') || table).insertAdjacentHTML('beforebegin', `<div class="src-bulk" id="srcBulk">
      <label class="infra-check"><input type="checkbox" id="srcPickAll" data-nodirty> Chọn tất cả</label>
      <span class="muted-sub" id="srcPickCount" role="status"></span>
      <button class="btn btn-secondary btn-sm" type="button" data-src-bulk="sync"><i data-lucide="refresh-cw"></i>Đồng bộ</button>
      <button class="btn btn-ghost btn-sm" type="button" data-src-bulk="on">Bật</button>
      <button class="btn btn-ghost btn-sm" type="button" data-src-bulk="off">Tắt</button></div>`);
  const shown = srcState.items.filter(i => i.origin === 'ui'), n = srcState.picked.size;
  $('#srcBulk').classList.toggle('hidden', !shown.length);
  $('#srcPickCount').textContent = n ? `Đã chọn ${fmtInt(n)} nguồn` : '';
  $('#srcPickAll').checked = !!n && n === shown.length;
  $('#srcPickAll').indeterminate = !!n && n < shown.length;
  $$('[data-src-bulk]').forEach(b => { b.disabled = !n; });
  refreshIcons();
}

async function srcBulk(action) {
  const items = srcState.items.filter(i => srcState.picked.has(i.id) && (action === 'sync' ? i.enabled : i.enabled !== (action === 'on')));
  if (!items.length) { srcSetStatus(action === 'sync' ? 'Nguồn đã chọn đang tắt: bật rồi đồng bộ.' : 'Các nguồn đã chọn đã ở trạng thái đó.'); return; }
  const set = (list, enabled) => uiRunMany(list, (it) => api.sources.updateSource(it.id, { body: { ...it, enabled } }),
    { verb: enabled ? 'Đã bật' : 'Đã tắt', noun: 'nguồn', name: (it) => it.name });
  $$('[data-src-bulk]').forEach(b => { b.disabled = true; });
  const run = action === 'sync'
    ? await uiRunMany(items, async (it) => { const r = await api.sources.syncSource(it.id); if (!r.ok) throw new Error(r.status?.error || r.error || 'đồng bộ thất bại'); },
      { verb: 'Đã đồng bộ', noun: 'nguồn', name: (it) => it.name, progress: (i, n) => srcSetStatus(`Đang đọc nguồn ${fmtInt(i)} / ${fmtInt(n)}…`) })
    : await set(items, action === 'on');
  srcState.picked = new Set(run.failed.map(i => i.id));      // what failed stays picked
  srcSetStatus(run.text, run.failed.length > 0);
  await afterSourcesChanged();
  if (action !== 'sync' && run.done.length) {
    uiToast(run.text, { undo: async () => {
      const back = await set(run.done.map(i => ({ ...i, enabled: action === 'on' })), action !== 'on');
      await afterSourcesChanged();
      if (back.failed.length) throw new Error(back.text);
    } });
  }
}

/* The search box is made here (the panel is static HTML); the rows are drawn again on every load. */
function srcFind() {
  const table = $('#srcTable');
  if (!$('#srcFind')) (table.closest('.table-scroll') || table).insertAdjacentHTML('beforebegin', `<label class="field set-find"><span class="sr-only">Tìm nguồn</span>
    <input type="search" id="srcFind" placeholder="Tìm nguồn (tên, loại, địa chỉ)" autocomplete="off"></label><p class="muted-sub" data-set-none hidden>Không có nguồn khớp.</p>`);
  setRowFind($('#srcFind'), table);
}

/* Encryption key of the stored secrets: missing SECRETS_KEY, secrets still on a previous key, unreadable ones. */
function srcKeyBox(r) {
  const box = $('#srcKeyWarning'), s = r.secrets || { current: 0, previous: 0, unreadable: 0 };
  let html = '';
  if (!r.secretsKeyConfigured) {
    html = `<strong>Chưa có khoá mã hoá riêng.</strong> Mật khẩu / API key đang mã hoá bằng khoá suy ra từ khoá phiên đăng nhập. Người triển khai cần thêm khoá này.
      <details><summary>Chi tiết triển khai</summary>Thêm <code>SECRETS_KEY</code> (vd <code>openssl rand -hex 32</code>) vào Secret <code>ico-secrets</code> rồi khởi động lại app:
      mật khẩu đã lưu tự được mã hoá lại bằng khoá mới, không cần nhập lại.</details>`;
  } else if (s.previous) {
    html = `<strong>${fmtInt(s.previous)} mật khẩu / API key còn mã hoá bằng khoá cũ.</strong> App tự mã hoá lại khi khởi động;
      bấm để làm ngay. <button class="btn btn-secondary btn-sm" type="button" id="btnSrcRotate">Mã hoá lại ngay</button>`;
  }
  if (s.unreadable) {
    html += `${html ? '<br>' : ''}<strong>${fmtInt(s.unreadable)} mật khẩu / API key không giải mã được</strong> (lưu bằng khoá không còn trong cấu hình) —
      nhập lại ở nút Sửa của nguồn, kênh thông báo hoặc cấu hình AI tương ứng.`;
  }
  box.innerHTML = html;
  box.classList.toggle('hidden', !html);
  const b = $('#btnSrcRotate');
  if (b) b.onclick = async () => {
    b.disabled = true;
    try { const x = await api.sources.rotateSecrets(); srcSetStatus(`Đã mã hoá lại ${fmtInt(x.rotated)} mật khẩu / API key.`); await loadSources(); }
    catch (err) { srcSetStatus(err.message, true); b.disabled = false; }
  };
}

/* ---------- Data of sources no longer configured ---------- */
async function loadOrphans() {
  const mount = $('#srcOrphans');
  if (!mount) return;
  let r;
  try { r = await api.sources.listOrphans(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const rows = r.items.map(o => `<tr>
      <td><b>${esc(o.key)}</b><span class="muted-sub">${esc(o.familyLabel)}</span></td>
      <td>${o.lastSeen ? uiDateTime(o.lastSeen, 'short') : '—'}</td>
      <td class="num">${fmtInt(o.rows)}</td>
      <td class="wrap">${esc(o.tables.map(t => `${t.label} ${fmtInt(t.rows)}`).join(' · '))}</td>
      <td><button class="btn btn-ghost btn-sm btn-danger" type="button" data-orphan="${esc(o.family)}|${esc(o.key)}">Xoá dữ liệu</button></td></tr>`).join('');
  mount.innerHTML = `<div class="panel-head src-orphans-head"><div><div class="panel-title" role="heading" aria-level="3">Dữ liệu mồ côi</div>
      <p class="panel-sub">Lịch sử của mã nguồn không còn được cấu hình (đã xoá, đổi mã, dữ liệu DEMO cũ). Xoá nguồn chỉ ngắt kết nối,
        dữ liệu vẫn giữ để nguồn thêm lại cùng mã dùng tiếp. Dữ liệu nhập tay (import) không nằm ở đây.</p></div></div>
    ${r.items.length ? `<div class="table-scroll table-scroll-flat"><table class="data-table">
      <caption class="sr-only">Dữ liệu của nguồn không còn cấu hình</caption>
      <thead><tr><th>Mã nguồn</th><th>Đồng bộ cuối</th><th class="num">Số dòng</th><th>Gồm</th><th></th></tr></thead>
      <tbody>${rows}</tbody></table></div>` : uiNote('Không có dữ liệu mồ côi — mọi lịch sử đều thuộc một nguồn đang cấu hình.')}`;
}

function purgeOrphanDialog(family, key) {
  uiPanelDialog(`Xoá dữ liệu của “${esc(key)}”`, `
    <p class="src-orphan-note">Xoá toàn bộ lịch sử của mã nguồn <b>${esc(key)}</b> (đồng bộ, VM / host, job backup, chuỗi số liệu…). Không hoàn tác được.
      Báo cáo, xu hướng và snapshot license cũ dùng dữ liệu này sẽ không còn số liệu của nguồn đó.</p>
    <label class="field"><span>Gõ lại mã nguồn để xác nhận</span><input id="orphanConfirm" autocomplete="off" placeholder="${esc(key)}"></label>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
   <button class="btn btn-secondary btn-sm btn-danger" type="button" id="orphanGo">Xoá dữ liệu</button>`);
  $('#orphanGo').onclick = async () => {
    const btn = $('#orphanGo');
    btn.disabled = true;
    uiSetStatus($('#spDialogMsg'), 'Đang xoá theo từng lô…');
    try {
      const x = await api.sources.purgeOrphan({ body: { family, key, confirm: $('#orphanConfirm').value.trim() } });
      $('#spDialog').close();
      srcSetStatus(`Đã xoá ${fmtInt(x.rows)} dòng dữ liệu của ${key}.`);
      loadOrphans();
      if (typeof refreshVcenterList === 'function') refreshVcenterList();
    } catch (err) { uiSetStatus($('#spDialogMsg'), err.message, 'error'); btn.disabled = false; }
  };
}

/* ---------- Dialog ---------- */
function srcFormPayload() {
  const kind = srcState.kind;
  const p = {
    kind, key: $('#srcKey').value.trim(), name: $('#srcName').value.trim(), host: $('#srcHost').value.trim(),
    port: Number($('#srcPort').value) || undefined, username: $('#srcUser').value.trim(),
    password: $('#srcPassword').value, verifySsl: $('#srcVerify').checked, caPem: $('#srcCaPem').value,
    demo: $('#srcDemo').checked, credentialExpires: $('#srcExpires').value,
  };
  if (kind === 'proxmox') p.guestAgent = $('#srcGuestAgent').checked;
  if (kind === 'vcenter') p.datastoreScan = $('#srcDsScan').checked;
  if (SRC_FIELDS[kind].includes('key')) p.apiKey = $('#srcApiKey').value;
  if (kind === 'sdp') {
    Object.assign(p, { apiKey: $('#srcApiKey').value, templates: $('#srcSdpTemplates').value, backfillFrom: $('#srcSdpFrom').value,
      ratePerMin: Number($('#srcSdpRate').value) || undefined, intervalMinutes: Number($('#srcSdpEvery').value) || undefined });
  }
  if (kind === 'zabbix') Object.assign(p, { apiKey: $('#srcApiKey').value, scheme: $('#srcZbxScheme').value, apiPath: $('#srcZbxPath').value.trim(), deviceGroups: $('#srcZbxDevGroups').value });
  if (kind === 'elastic' || kind === 'pmp') Object.assign(p, { apiKey: $('#srcApiKey').value, scheme: $('#srcZbxScheme').value, ...(kind === 'elastic' ? { basePath: $('#srcFleetPath').value.trim() } : {}) });
  if (kind === 'gestioip') {
    Object.assign(p, { scheme: $('#srcZbxScheme').value, clientName: $('#srcIpamClient').value.trim() || 'DEFAULT', apiPath: $('#srcIpamPath').value.trim(),
      serialColumn: $('#srcIpamSerial').value.trim(), macColumn: $('#srcIpamMac').value.trim() });
  }
  if (kind === 'netbackup') {
    Object.assign(p, { apiKey: $('#srcApiKey').value, apiVersion: $('#srcApiVersion').value.trim() || '8.0',
      domainType: $('#srcDomainType').value, domainName: $('#srcDomainName').value.trim() });
  }
  if (srcState.editing) { p.id = srcState.editing.id; p.enabled = srcState.editing.enabled; }
  return p;
}

function srcSetResult(msg, ok, detail) {
  const el = $('#srcResult');
  el.innerHTML = `${esc(msg || '')}${srcDetail(detail)}`;
  el.className = 'src-result' + (msg ? (ok ? ' ok' : ' err') : '');
}
/* The library's own words (socket / OpenSSL), folded under the Vietnamese cause. */
const srcDetail = (detail) => (detail ? `<details class="src-raw"><summary>Chi tiết</summary><code>${esc(detail)}</code></details>` : '');

/* A new password / key with an unchanged expiry date is probably a renewal that forgot the date. */
function srcExpiresNote() {
  const renewed = !!($('#srcPassword').value || $('#srcApiKey').value);
  const stale = srcState.editing && srcState.expiresShown && $('#srcExpires').value === srcState.expiresShown;
  $('#srcExpiresNote').innerHTML = renewed && stale ? uiNote('Đổi key mới? Nhớ cập nhật ngày hết hạn.', 'warn') : '';
}

/* Zabbix / GestióIP over http send the token / password in clear text: say so, and keep the default port in step with the scheme. */
function srcZbxWarn(fromUser) {
  const http = ['zabbix', 'elastic', 'pmp', 'gestioip'].includes(srcState.kind) && $('#srcZbxScheme').value === 'http';
  $('#srcZbxWarn').innerHTML = http ? uiNote(srcState.kind === 'gestioip' ? 'Tài khoản và mật khẩu GestióIP sẽ gửi dạng rõ trong mạng nội bộ (HTTP). Chỉ dùng khi máy chủ không có TLS; tài khoản chỉ nên có quyền đọc.' : 'Key / token sẽ gửi dạng rõ trong mạng nội bộ (HTTP). Chỉ dùng khi máy chủ không có TLS; nên tạo token chỉ đọc, có hạn.', 'warn') : '';
  const port = $('#srcPort');
  if (fromUser && ['zabbix', 'gestioip'].includes(srcState.kind) && ['80', '443'].includes(port.value)) port.value = http ? '80' : '443';
}

const srcSlug = (name) => uiFold(name).replace(/[^a-z0-9]+/g, '-').replace(/^-+/, '').slice(0, 41).replace(/-+$/, '');
/* The server fills a demo source's host itself. */
function srcHostRequired() { $('#srcHost').required = !$('#srcDemo').checked; }

function openSourceDialog(kind, item) {
  srcState.kind = kind;
  srcState.editing = item || null;
  const d = SRC_DEFAULTS[kind];
  $('#srcDialogTitle').textContent = (item ? 'Sửa ' : 'Thêm ') + d.title;
  const fields = SRC_FIELDS[kind] || ['up'];
  $$('#srcDialog .src-nbu').forEach(el => el.classList.toggle('hidden', !fields.includes('nbu')));
  $$('#srcDialog .src-ipam').forEach(el => el.classList.toggle('hidden', !fields.includes('ipam')));
  $$('#srcDialog .src-pve').forEach(el => el.classList.toggle('hidden', !fields.includes('pve')));
  $$('#srcDialog .src-vmw').forEach(el => el.classList.toggle('hidden', !fields.includes('vmw')));
  $$('#srcDialog .src-zbx').forEach(el => el.classList.toggle('hidden', !fields.includes('zbx')));
  $$('#srcDialog .src-std').forEach(el => el.classList.toggle('hidden', !fields.includes('std') && !fields.includes('zbx')));  // scheme + HTTP warning shared with Zabbix
  $$('#srcDialog .src-fleet').forEach(el => el.classList.toggle('hidden', !fields.includes('fleet')));
  $$('#srcDialog .src-sdp').forEach(el => el.classList.toggle('hidden', !fields.includes('sdp')));
  $$('#srcDialog .src-up').forEach(el => el.classList.toggle('hidden', !fields.includes('up')));
  $$('#srcDialog .src-key').forEach(el => el.classList.toggle('hidden', !fields.includes('key')));
  if (d.keyLabel) $('#srcApiKeyLabel').textContent = d.keyLabel;
  $('#srcUser').placeholder = d.userHint || (kind === 'netapp' ? 'ico_ro (role readonly, ứng dụng http)' : 'infra.mon@vsphere.local');
  $('label[for="srcUser"]').textContent = d.userLabel || 'Tài khoản chỉ đọc';
  $('label[for="srcPassword"]').textContent = d.passLabel || 'Mật khẩu';
  $('#srcHost').placeholder = d.hostHint || 'máy chủ.corp.local';
  $('#srcName').placeholder = d.nameHint || `Tên dễ nhận biết, vd ${d.label} HCM`;
  $('#srcKey').placeholder = d.keyHint || 'chữ thường, số, gạch ngang';
  $('#srcDomainType').innerHTML = srcState.domainTypes.map(t => `<option value="${esc(t)}">${esc(t)}</option>`).join('');
  const v = item || {};
  $('#srcName').value = v.name || '';
  $('#srcKey').value = v.key || '';
  $('#srcKey').disabled = !!item;
  $('#srcHost').value = v.host || d.host || '';
  $('#srcHost').readOnly = !!d.host;                 // Sophos: fixed address, the secret goes nowhere else
  $('#srcPort').value = v.port || d.port;
  $('#srcUser').value = item ? (v.username || '') : d.user;
  $('#srcPassword').value = '';
  $('#srcPassword').placeholder = v.hasPassword ? 'Đã lưu — để trống để giữ nguyên' : '';
  $('#srcApiKey').value = '';
  $('#srcApiKey').placeholder = v.hasApiKey ? 'Đã lưu — để trống để giữ nguyên' : '';
  $('#srcApiVersion').value = v.apiVersion || '';
  $('#srcDomainType').value = v.domainType || 'unixpwd';
  $('#srcDomainName').value = v.domainName || '';
  $('#srcZbxScheme').value = v.scheme || 'https';
  $('#srcZbxPath').value = kind === 'zabbix' ? v.apiPath || '/api_jsonrpc.php' : '';
  $('#srcZbxDevGroups').value = kind === 'zabbix' ? (v.deviceGroups || []).join(', ') : '';
  $('#srcFleetPath').value = kind === 'elastic' ? v.basePath || '' : '';
  srcZbxWarn();
  $('#srcIpamClient').value = v.clientName || '';
  $('#srcIpamPath').value = v.apiPath || '';
  $('#srcIpamSerial').value = v.serialColumn || '';
  $('#srcIpamMac').value = v.macColumn || '';
  $('#srcSdpTemplates').value = (v.templates || []).join(', ');
  $('#srcSdpFrom').value = v.backfillFrom || '2025-10-01';
  $('#srcSdpRate').value = v.ratePerMin || '';
  $('#srcSdpEvery').value = v.intervalMinutes || '';
  $('#srcGuestAgent').checked = !!v.guestAgent;
  $('#srcDsScan').checked = !!v.datastoreScan;
  const verify = item ? !!v.verifySsl : true;      // a new source checks the certificate unless the admin turns it off
  $('#srcVerify').checked = verify;
  $('#srcCaPem').value = v.caPem || '';
  $('.src-ca').classList.toggle('hidden', !verify);
  $('#srcDemo').checked = !!v.demo;
  srcState.keyTyped = false;
  srcHostRequired();
  $$('#srcForm [aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  $$('#srcForm .field-error').forEach(el => { if (el.closest('.date-field')) el.hidden = true; else el.remove(); });
  $('#srcExpires').value = v.credentialExpires || '';
  srcState.expiresShown = $('#srcExpires').value;
  srcExpiresNote();
  srcSetResult('');
  $('#btnSrcSave').disabled = false;
  $('#srcDialog').showModal();
  srcState.opened = JSON.stringify(srcFormPayload());
  refreshIcons();
  $('#srcName').focus();
}

const srcDirty = () => !!$('#srcDialog')?.open && JSON.stringify(srcFormPayload()) !== srcState.opened;
/* Huỷ, × and Escape: typed changes (host, account, secret, certificate) are not dropped without asking. */
async function askCloseSourceDialog() {
  if (!srcDirty() || await uiConfirmDiscard()) closeSourceDialog();
}
uiRegisterUnsaved(srcDirty, () => closeSourceDialog());

function closeSourceDialog() {
  $('#srcPassword').value = '';
  $('#srcApiKey').value = '';
  $('#srcDialog').close();
}

async function afterSourcesChanged() {
  await loadSources();
  if (typeof refreshVcenterList === 'function') refreshVcenterList();
  if (typeof bkInvalidate === 'function') bkInvalidate();
  if (typeof refreshSourceStatus === 'function') refreshSourceStatus();
}

function bindSourcesPanel() {
  const panel = $('#sourcesPanel');
  if (!panel || panel.dataset.bound) return;
  panel.dataset.bound = '1';
  ['#srcPassword', '#srcApiKey', '#srcExpires'].forEach(id => $(id).addEventListener('input', srcExpiresNote));
  panel.addEventListener('keydown', e => {      // "Thêm nguồn": arrow keys and Esc, like the other menus
    const menu = e.target.closest('.src-add-menu');
    if (menu?.open && e.key === 'Escape') { e.preventDefault(); menu.open = false; menu.querySelector('summary').focus(); return; }
    if (!menu || !['ArrowDown', 'ArrowUp'].includes(e.key)) return;
    e.preventDefault();
    menu.open = true;
    const its = [...menu.querySelectorAll('[data-src-add]')], i = its.indexOf(document.activeElement);
    its[e.key === 'ArrowDown' ? (i + 1) % its.length : (i <= 0 ? its.length : i) - 1].focus();
  });
  panel.addEventListener('click', async e => {
    if (e.target.closest('[data-src-retry]')) { loadSources(); return; }
    const orphan = e.target.closest('[data-orphan]');
    if (orphan) { const [family, ...k] = orphan.dataset.orphan.split('|'); purgeOrphanDialog(family, k.join('|')); return; }
    const sync = e.target.closest('[data-src-sync]');
    if (sync) { srcSyncOne(sync); return; }
    const bulk = e.target.closest('[data-src-bulk]');
    if (bulk) { srcBulk(bulk.dataset.srcBulk); return; }
    const add = e.target.closest('[data-src-add]');
    if (add) { add.closest('details')?.removeAttribute('open'); openSourceDialog(add.dataset.srcAdd); return; }
    const edit = e.target.closest('[data-src-edit]');
    if (edit) {
      const it = srcState.items.find(i => i.id === Number(edit.dataset.srcEdit));
      if (it) openSourceDialog(it.kind, it);
      return;
    }
    const del = e.target.closest('[data-src-del]');
    if (del) {
      const it = srcState.items.find(i => i.id === Number(del.dataset.srcDel));
      if (!it || !await uiConfirm(`Xoá kết nối "${it.name}"? Dữ liệu lịch sử vẫn giữ, nhưng mật khẩu / API key mất: muốn đồng bộ lại phải khai từ đầu. Chỉ dừng tạm thì tắt công tắc Bật.`, { okLabel: 'Xoá kết nối' })) return;
      const remove = async () => {
        try { await api.sources.deleteSource(it.id); srcSetStatus(`Đã xoá ${it.name}.`); afterSourcesChanged(); }
        catch (err) { uiFail(`Chưa xoá được ${it.name}`, err, remove); }
      };
      await remove();
    }
  });
  panel.addEventListener('change', async e => {
    const pick = e.target.closest('[data-src-pick], #srcPickAll');
    if (pick) {
      if (pick.id === 'srcPickAll') srcState.picked = new Set(pick.checked ? srcState.items.filter(i => i.origin === 'ui').map(i => i.id) : []);
      else srcState.picked[pick.checked ? 'add' : 'delete'](Number(pick.dataset.srcPick));
      if (pick.id === 'srcPickAll') $$('[data-src-pick]').forEach(c => { c.checked = pick.checked; });
      srcBulkSync();
      return;
    }
    const t = e.target.closest('[data-src-toggle]');
    if (!t) return;
    const it = srcState.items.find(i => i.id === Number(t.dataset.srcToggle));
    t.disabled = true;
    const save = async (enabled) => {
      await api.sources.updateSource(it.id, { body: { ...it, enabled } });
      srcSetStatus(`${it.name}: ${enabled ? 'đã bật' : 'đã tắt'} đồng bộ.`);
      await afterSourcesChanged();
    };
    try {
      const on = t.checked;
      await save(on);
      uiToast(`Đã ${on ? 'bật' : 'tắt'} đồng bộ ${it.name}`, { undo: () => save(!on) });
    } catch (err) { t.checked = !t.checked; uiFail(`Chưa đổi được đồng bộ của ${it.name}`, err); }
    finally {
      t.disabled = false;
      if (document.activeElement === document.body) $(`[data-src-toggle="${it.id}"]`)?.focus({ preventScroll: true });      // the row was drawn again
    }
  });
  $('#btnSrcImportEnv').addEventListener('click', async () => {
    if (!await uiConfirm('Sao chép mọi vCenter / NetBackup đang khai báo ở cấu hình triển khai (kèm mật khẩu, API key) vào giao diện? Sau đó người triển khai có thể xoá các biến đó (VCENTER_i_* / NETBACKUP_i_*).', { okLabel: 'Sao chép nguồn', danger: false })) return;
    try {
      const r = await api.sources.importEnv();
      srcSetStatus(r.added.length ? `Đã chuyển ${r.added.length} nguồn: ${r.added.join(', ')}.` : 'Không có nguồn mới để chuyển.');
      afterSourcesChanged();
    } catch (err) { uiFail('Chưa chép được nguồn', err); }
  });

  const dlg = $('#srcDialog');
  dlg.addEventListener('click', e => { if (e.target.closest('[data-src-close]')) askCloseSourceDialog(); });
  dlg.addEventListener('keydown', e => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); askCloseSourceDialog(); } });
  dlg.addEventListener('cancel', e => { if (srcDirty()) { e.preventDefault(); askCloseSourceDialog(); } });
  dlg.addEventListener('close', () => { $('#srcPassword').value = ''; $('#srcApiKey').value = ''; });
  $('#srcZbxScheme').addEventListener('change', () => srcZbxWarn(true));
  $('#srcVerify').addEventListener('change', e => $('.src-ca').classList.toggle('hidden', !e.target.checked));
  $('#btnSrcTest').addEventListener('click', async () => {
    const btn = $('#btnSrcTest');
    if (!uiFormValid($('#srcForm'))) return;
    btn.disabled = true;
    srcSetResult('Đang kiểm tra kết nối…', true);
    $('#srcResult').className = 'src-result';
    try {
      const r = await api.sources.testSource({ body: srcFormPayload() });
      if (uiFieldError($('#srcForm'), r)) srcSetResult(''); else srcSetResult(r.message, r.ok, r.detail);
      if (srcState.editing) loadSources();
    } catch (err) { srcSetResult(uiFieldError($('#srcForm'), err) ? '' : err.message, false); }
    finally { btn.disabled = false; }
  });
  $('#srcName').addEventListener('input', () => {          // suggest the code from the name until the user types one
    if (srcState.editing || srcState.keyTyped) return;
    const key = $('#srcKey');
    key.value = srcSlug($('#srcName').value);
    if (key.getAttribute('aria-invalid')) uiFieldCheck(key);
  });
  $('#srcKey').addEventListener('input', () => { srcState.keyTyped = true; });
  $('#srcDemo').addEventListener('change', srcHostRequired);
  $('#srcForm').addEventListener('submit', async e => {
    e.preventDefault();
    if (!uiFormValid($('#srcForm'))) return;
    const btn = $('#btnSrcSave');
    btn.disabled = true;
    try {
      const p = srcFormPayload();
      const r = srcState.editing
        ? await api.sources.updateSource(srcState.editing.id, { body: p })
        : await api.sources.createSource({ body: p });
      closeSourceDialog();
      await afterSourcesChanged();
      if (r.enabled && r.id) {                // read it at once: no waiting for the next scheduler round
        const b = document.querySelector(`[data-src-sync="${r.id}"]`);
        // not awaited: a first read (ServiceDesk backfill) can take minutes and must not lock the dialog's Save button
        if (b) { srcSetStatus(`Đã lưu ${r.name}. Đang đọc nguồn lần đầu…`); srcSyncOne(b); }
      } else {
        srcSetStatus(`Đã lưu ${r.name}.`);
      }
    } catch (err) { srcSetResult(uiFieldError($('#srcForm'), err) ? '' : err.message, false); }
    finally { btn.disabled = false; }
  });
}

function initSourcesSettings(isAdmin) {
  const panel = $('#sourcesPanel');
  if (!panel) return;
  panel.classList.toggle('hidden', !isAdmin);
  $('#srcAdminNote').classList.toggle('hidden', isAdmin);
  if (!isAdmin) return;
  bindSourcesPanel();
  loadSources();
}

/* Connection state of a source: its last real sync (scheduler round or Đồng bộ) + the last manual connection test. */
function srcConnHtml(it) {
  const parts = [];
  const s = it.sync;
  if (s) {
    parts.push(uiPill(s.level, s.stateText));
    parts.push(`<span class="muted-sub">${s.lastSyncAt ? `Đồng bộ ${esc(uiDateTime(s.lastSyncAt, 'short'))}` : 'Chưa đồng bộ lần nào — bấm Đồng bộ'}</span>`);
    if (s.error) parts.push(`<span class="src-status-error">${esc(s.error)}</span>${s.errorDetail && s.errorDetail !== s.error ? srcDetail(s.errorDetail) : ''}`);
  } else {
    parts.push(uiTag(it.enabled === false || it.replacedByUi ? 'Không đồng bộ' : 'Chưa nạp'));
  }
  if (it.lastTest) {
    parts.push(`<span class="muted-sub">Kiểm tra tay: <span class="${it.lastTest.ok ? 'tone-ok' : 'tone-crit'}">${it.lastTest.ok ? 'OK' : 'lỗi'}</span> ${esc(uiDateTime(it.lastTest.at, 'short'))}</span>`);
  }
  return `<div class="src-conn">${parts.join('')}</div>`;
}

async function srcSyncOne(btn) {
  const it = srcState.items.find(i => i.id === Number(btn.dataset.srcSync));
  if (!it) return;
  btn.disabled = true;
  srcSetStatus(`Đang đọc ${it.name}…`);
  try {
    const r = await api.sources.syncSource(it.id);
    srcSetStatus(r.ok ? `${it.name}: đồng bộ thành công.` : `${it.name}: ${(r.status?.error || r.error || 'đồng bộ thất bại').replace(/\.$/, '')}.`, !r.ok);
    await loadSources();
    if (typeof refreshSourceStatus === 'function') refreshSourceStatus();
  } catch (err) { btn.disabled = false; uiFail(`Chưa đồng bộ được ${it.name}`, err, () => srcSyncOne(btn)); }
}
