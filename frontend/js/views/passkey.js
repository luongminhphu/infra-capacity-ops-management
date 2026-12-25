/* =========================================================
   Passkey (WebAuthn) cho tài khoản cục bộ: đăng nhập bằng Face ID / Touch ID trên iPhone,
   link mời tạo passkey, "Passkey của tôi", và Cài đặt → Đăng nhập & bảo mật (admin).
   ========================================================= */

/* ---------- base64url ⇄ ArrayBuffer (browsers before parseCreationOptionsFromJSON) ---------- */
function pkB64ToBuf(s) {
  const b = atob(String(s).replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (String(s).length % 4)) % 4));
  return Uint8Array.from(b, c => c.charCodeAt(0)).buffer;
}
function pkBufToB64(buf) {
  let s = '';
  new Uint8Array(buf).forEach(b => { s += String.fromCharCode(b); });
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function pkSupported() { return !!(window.PublicKeyCredential && navigator.credentials); }

async function pkCreate(options) {
  const o = { ...options, challenge: pkB64ToBuf(options.challenge), user: { ...options.user, id: pkB64ToBuf(options.user.id) },
    excludeCredentials: (options.excludeCredentials || []).map(c => ({ ...c, id: pkB64ToBuf(c.id) })) };
  const cred = await navigator.credentials.create({ publicKey: o });
  return { id: cred.id, rawId: pkBufToB64(cred.rawId), type: cred.type,
    response: { clientDataJSON: pkBufToB64(cred.response.clientDataJSON), attestationObject: pkBufToB64(cred.response.attestationObject),
      transports: typeof cred.response.getTransports === 'function' ? cred.response.getTransports() : [] },
    clientExtensionResults: cred.getClientExtensionResults ? cred.getClientExtensionResults() : {} };
}

async function pkGet(options) {
  const o = { ...options, challenge: pkB64ToBuf(options.challenge), allowCredentials: (options.allowCredentials || []).map(c => ({ ...c, id: pkB64ToBuf(c.id) })) };
  const cred = await navigator.credentials.get({ publicKey: o });
  return { id: cred.id, rawId: pkBufToB64(cred.rawId), type: cred.type,
    response: { clientDataJSON: pkBufToB64(cred.response.clientDataJSON), authenticatorData: pkBufToB64(cred.response.authenticatorData),
      signature: pkBufToB64(cred.response.signature), userHandle: cred.response.userHandle ? pkBufToB64(cred.response.userHandle) : null },
    clientExtensionResults: cred.getClientExtensionResults ? cred.getClientExtensionResults() : {} };
}

function pkError(err) {
  if (err && err.name === 'NotAllowedError') return 'Đã huỷ hoặc hết thời gian xác nhận Face ID / Touch ID.';
  if (err && err.name === 'InvalidStateError') return 'Thiết bị này đã có passkey cho tài khoản.';
  if (err && err.name === 'SecurityError') return 'Trình duyệt chặn passkey trên địa chỉ này — mở đúng URL HTTPS của ứng dụng.';
  return (err && err.message) || 'Không dùng được passkey.';
}

/* ---------- Login screen ---------- */
function setupPasskeyLogin(cfg, params) {
  const btn = $('#btnLoginPasskey');
  if (!btn) return;
  if (cfg.passkey && pkSupported()) {
    btn.classList.remove('hidden');
    $('#loginPasskeyHint').classList.remove('hidden');
    btn.onclick = loginWithPasskey;
  }
  if (cfg.local && cfg.password === false) {               // passkey-only: password form only for break-glass accounts
    const alt = $('#btnShowLocalLogin');
    alt.classList.remove('hidden');
    alt.onclick = () => { $('#localLoginFields').classList.remove('hidden'); alt.classList.add('hidden'); $('#loginDivider').classList.remove('hidden');
      $('#loginUsername').required = true; $('#loginPassword').required = true; $('#loginUsername').focus(); };
  }
  if (window.pkInviteToken) pkShowInvite(window.pkInviteToken);
}

async function loginWithPasskey() {
  const btn = $('#btnLoginPasskey');
  $('#loginError').textContent = '';
  btn.disabled = true;
  try {
    const options = await api.auth.passkeyLoginOptions();
    const credential = await pkGet(options);
    await finishLogin(await api.auth.passkeyLoginVerify({ body: { credential } }));
  } catch (err) { $('#loginError').textContent = pkError(err); }
  finally { btn.disabled = false; }
}

async function pkShowInvite(token) {
  const box = $('#passkeyInvite');
  try {
    const info = await api.auth.passkeyInviteInfo({ body: { token } });
    $('#passkeyInviteText').textContent = `Tạo passkey cho tài khoản ${info.displayName || info.username} (${info.username}).`;
    box.classList.remove('hidden');
    // Only the invite button while registering; the normal choices come back afterwards (e.g. after sign-out).
    const hidden = ['#btnLoginEntra', '#loginEntraHint', '#btnLoginPasskey', '#loginPasskeyHint', '#localLoginFields', '#loginDivider', '#btnShowLocalLogin']
      .map(sel => $(sel)).filter(el => el && !el.classList.contains('hidden'));
    hidden.forEach(el => el.classList.add('hidden'));
    box.restore = () => hidden.forEach(el => el.classList.remove('hidden'));
    if (!pkSupported()) { $('#loginError').textContent = 'Trình duyệt này không hỗ trợ passkey — mở link trên Safari (iPhone) hoặc Chrome / Edge mới.'; return; }
    $('#btnInviteRegister').onclick = async (e) => {
      const b = e.currentTarget; b.disabled = true; $('#loginError').textContent = '';
      try {
        const options = await api.auth.passkeyRegisterOptions({ body: { invite: token } });
        const credential = await pkCreate(options);
        await api.auth.passkeyRegisterVerify({ body: { invite: token, credential } });
        window.pkInviteToken = null;
        box.classList.add('hidden');
        box.restore();
        await finishLogin(await api.auth.me());
      } catch (err) { $('#loginError').textContent = pkError(err); b.disabled = false; }
    };
  } catch (err) { $('#loginError').textContent = err.message; }
}

/* ---------- Step-up: Face ID (or password) again before changing passkeys ---------- */
async function pkReauth(hasPasskeys) {
  if (hasPasskeys) {
    const options = await api.auth.passkeyLoginOptions();
    const credential = await pkGet(options);
    await api.auth.passkeyReauthVerify({ body: { credential } });
    return;
  }
  const pw = $('#pkPw');
  if (!pw || !pw.value) throw new Error('Nhập mật khẩu hiện tại để xác nhận, rồi bấm lại.');
  await api.auth.reauthPassword({ body: { password: pw.value } });
}

async function pkWithReauth(fn, hasPasskeys) {
  try { return await fn(); }
  catch (err) {
    if (err.status !== 428) throw err;
    await pkReauth(hasPasskeys);
    return fn();
  }
}

/* ---------- Passkey của tôi (every local user) ---------- */
async function pkMyDialog() {
  let d;
  try { d = await api.auth.myPasskeys(); } catch (err) { uiFail('Chưa mở được Passkey của tôi', err, pkMyDialog); return; }
  const rows = d.items.map(p => `<tr><td><b>${esc(p.name)}</b>${p.synced ? ' ' + uiTag('Đồng bộ') : ''}</td>
      <td>${esc(spTimeSafe(p.createdAt))}</td><td>${esc(p.lastUsedAt ? spTimeSafe(p.lastUsedAt) : '—')}</td>
      <td><button class="btn btn-ghost btn-sm btn-danger" type="button" data-pk-del="${esc(p.id)}" aria-label="Xoá ${esc(p.name)}"><i data-lucide="trash-2"></i></button></td></tr>`).join('');
  const ui = uiDialog('pkMyDlg', { title: 'Passkey của tôi' });
  const dlg = ui.el;
  ui.body.innerHTML = `
    ${!d.local ? '<p class="muted-sub">Tài khoản Microsoft: quản lý passkey / phương thức đăng nhập ở trang bảo mật của Microsoft (mysignins.microsoft.com).</p>'
      : !d.enabled ? '<p class="muted-sub">Passkey cho tài khoản cục bộ đang tắt.</p>' : `
    <p class="muted-sub">Đăng nhập bằng Face ID / Touch ID thay cho mật khẩu. Nên có ít nhất 2 passkey (vd iPhone và Mac) phòng khi mất máy.
      Thêm / xoá passkey cần xác nhận lại danh tính nếu bạn đăng nhập đã quá 10 phút. Xoá một passkey sẽ đăng xuất các phiên khác của tài khoản.</p>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Passkey</th><th>Tạo lúc</th><th>Dùng gần nhất</th><th></th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4">${uiEmpty('Chưa có passkey.')}</td></tr>`}</tbody></table></div>
    ${!d.items.length && d.hasPassword ? '<label class="field"><span>Mật khẩu hiện tại (xác nhận trước khi thêm passkey)</span><input type="password" id="pkPw" autocomplete="current-password"></label>' : ''}
    <div class="sim-actions"><input id="pkName" maxlength="80" placeholder="Tên (vd iPhone 16 của Phú)" aria-label="Tên passkey">
      <button class="btn btn-primary btn-sm" type="button" id="pkAdd"><i data-lucide="fingerprint"></i>Thêm passkey trên thiết bị này</button></div>`}
    <p class="criteria-status" id="pkMsg" role="status"></p>`;
  refreshIcons();
  const add = $('#pkAdd', dlg);
  if (add) add.onclick = async () => {
    add.disabled = true;
    try {
      const options = await pkWithReauth(() => api.auth.passkeyRegisterOptions({ body: {} }), d.items.length > 0);
      const credential = await pkCreate(options);
      await api.auth.passkeyRegisterVerify({ body: { credential, name: $('#pkName', dlg).value } });
      pkMyDialog();
    } catch (err) { uiSetStatus('#pkMsg', pkError(err), 'error'); add.disabled = false; }
  };
  dlg.querySelectorAll('[data-pk-del]').forEach(b => { b.onclick = async () => {
    if (!(await uiConfirm('Xoá passkey này? Thiết bị đó sẽ không đăng nhập được nữa.', { okLabel: 'Xoá passkey' }))) return;
    try { await pkWithReauth(() => api.auth.deleteMyPasskey(b.dataset.pkDel), true); pkMyDialog(); }
    catch (err) { uiSetStatus('#pkMsg', err.message, 'error'); }
  }; });
  ui.open();
}

const AUTH_MODE_TEXT = { local: 'Chỉ tài khoản cục bộ', entra: 'Chỉ Microsoft Entra ID', both: 'Cục bộ và Microsoft Entra ID' };
const AUTH_METHOD_TEXT = { passkey: 'Chỉ passkey', password: 'Chỉ mật khẩu', both: 'Passkey hoặc mật khẩu' };
const authText = (map, v) => esc(map[v] || v);

/* ---------- Cài đặt → Đăng nhập & bảo mật (admin) ---------- */
let authSettingsAt = 0;
async function renderAuthSettings(force) {
  const mount = $('#authSettingsMount'), panel = $('#authPanel');
  if (!mount || !panel) return;
  if (!(currentUser && currentUser.isAdmin)) { panel.classList.add('hidden'); return; }
  panel.classList.remove('hidden');
  if (!force && Date.now() - authSettingsAt < 15000 && mount.childElementCount) return;
  authSettingsAt = Date.now();
  if (!mount.childElementCount) mount.innerHTML = uiLoading();
  let st;
  try { st = await api.adminUsers.authStatus(); }
  catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  const kv = (k, v, env) => `<div class="sp-dl-item"><dt>${esc(k)}${env ? uiInfo(`Biến cấu hình: ${env}`, k) : ''}</dt><dd>${v}</dd></div>`;
  mount.innerHTML = `
    <dl class="sp-dl">
      ${kv('Chế độ đăng nhập', authText(AUTH_MODE_TEXT, st.authMode), 'AUTH_MODE')}${kv('Tài khoản cục bộ', authText(AUTH_METHOD_TEXT, st.localMethod), 'AUTH_LOCAL_METHOD')}
      ${kv('Entra ID', uiTag(st.entraEnabled ? 'Đang bật' : 'Tắt'))}
      ${kv('Địa chỉ ngoài', esc(st.publicUrl || '—'), 'PUBLIC_URL')}${kv('Địa chỉ trả về sau đăng nhập', esc(st.redirectUri || '—'))}
      ${kv('Tên miền của passkey', esc(st.rpId || '—'))}${kv('Tài khoản khẩn cấp', esc((st.breakglass || []).join(', ') || '—'), 'AUTH_BREAKGLASS_USERS')}
      ${kv('Tài khoản & quyền', '<a href="#/settings/users" data-nav-link="set-users">Cài đặt → Người dùng &amp; quyền</a>')}
      ${kv('Yêu cầu vừa rồi', esc(`${st.request.scheme}://${st.request.host || ''} · IP ${st.request.clientIp || '—'}${st.request.forwardedHost ? ' · X-Forwarded-Host ' + st.request.forwardedHost : ''}`))}
    </dl>
    <div class="sp-h">Kiểm tra cấu hình</div>
    <ul class="home-list">${st.checks.map(c => `<li class="home-item"><div class="home-item-main">${c.na ? uiTag('Chưa khai URL ngoài') : uiLevelPill(c.ok ? 'ok' : 'warn')} ${esc(c.text)}${c.env ? uiInfo(`Biến cấu hình: ${c.env}`, c.text) : ''}${c.fix ? `<span class="muted-sub">${esc(c.fix)}</span>` : ''}</div></li>`).join('')}</ul>
    <details class="sp-history"><summary>Cấu hình Microsoft Entra Application Proxy</summary><div class="ap-guide">
      <ol>
        <li>Entra admin center → <b>Enterprise applications → New application → On-premises application</b>. Internal URL: địa chỉ nội bộ của ICO (vd <code>http://ico.internal:8000/</code>); External URL: <code>https://ico-&lt;tenant&gt;.msappproxy.net/</code> hoặc tên miền riêng + chứng chỉ.</li>
        <li><b>Pre-authentication</b>: <i>Microsoft Entra ID</i> nếu mọi người dùng là tài khoản công ty (an toàn nhất; bật <code>ENTRA_AUTO_REDIRECT=true</code> để không phải bấm nút lần hai). Chọn <i>Passthrough</i> nếu còn tài khoản cục bộ đăng nhập bằng passkey.</li>
        <li><b>Translate URLs in headers</b>: để mặc định (bật). <b>Translate URLs in application body</b>: tắt. <b>Backend application timeout</b>: Long (báo cáo PDF / AI có thể quá 85 giây).</li>
        <li>Đặt <code>PUBLIC_URL</code> = External URL. Thêm <code>PUBLIC_URL/api/auth/oidc/callback</code> vào Redirect URI (Web) của app registration. Đặt <code>FORWARDED_ALLOW_IPS</code> = IP máy chủ connector (hoặc ingress).</li>
        <li>Connector chỉ cần đi ra Internet (443) — không mở cổng vào. Người dùng tạo passkey <b>sau khi</b> đã đặt PUBLIC_URL: passkey gắn với tên miền ngoài.</li>
      </ol></div></details>`;
  refreshIcons();
}

let usersSettingsAt = 0;
/* Một vai trò module: chọn được, trừ tài khoản admin (toàn quyền) và vai trò lấy từ app role Entra. */
function usersRoleCell(u, roles) {
  if (u.isAdmin) return uiTag('Quản trị — toàn quyền');
  const locked = u.spendRoleSource === 'entra';
  const opts = roles.map(r => `<option value="${esc(r.value)}" ${r.value === u.spendRole ? 'selected' : ''}>${esc(r.label)}</option>`).join('');
  return `<select class="select-sm" data-commit data-au-role="${esc(u.id)}" ${locked ? 'disabled' : ''} aria-label="Vai trò Chi phí của ${esc(u.username)}">${opts}</select>${locked ? '<span class="muted-sub">Từ app role Entra</span>' : ''}`;
}

/* Role in the matrix: chosen here, except an administrator (every right) and a role that comes from an Entra app role. */
function usersAppRoleCell(u, roles) {
  if (u.isAdmin) return uiTag('Quản trị');
  const locked = u.roleSource === 'entra';
  return `<select class="select-sm" data-commit data-au-approle="${esc(u.id)}" data-was="${esc(u.role)}"${locked ? ' disabled' : ''} aria-label="Vai trò của ${esc(u.username)}">${roles.map(r => uiOption(r.value, r.label, u.role)).join('')}</select>${locked ? '<span class="muted-sub">Từ app role Entra</span>' : ''}`;
}

/* Role × area matrix: one select per cell, saved together. `cells` as read is sent back as `expect`, so two administrators
   never overwrite each other silently (409). */
async function renderRoleMatrix() {
  const mount = $('#roleMatrixMount');
  if (!mount) return;
  let d;
  try { d = await api.adminUsers.roleMatrix(); }
  catch (err) { mount.innerHTML = uiError(err.message, 'data-rm-retry'); mount.querySelector('[data-rm-retry]')?.addEventListener('click', renderRoleMatrix); return; }
  const label = Object.fromEntries(d.levels.map(l => [l.value, l.label]));
  const cell = (r, a) => `<td data-label="${esc(r.label)}"><select class="select-sm" data-rm="${esc(r.value)}|${esc(a.value)}" aria-label="${esc(`${a.label}: ${r.label}`)}">${
    a.allowed.map(l => uiOption(l, label[l], d.cells[r.value][a.value])).join('')}</select></td>`;
  mount.innerHTML = `<div class="table-scroll"><table class="data-table table-stack rm-table"><thead><tr><th>Nhóm tính năng</th>${d.roles.map(r => `<th>${esc(r.label)}</th>`).join('')}</tr></thead>
      <tbody>${d.areas.map(a => `<tr><th scope="row">${esc(a.label)}</th>${d.roles.map(r => cell(r, a)).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="muted-sub"><b>Không</b>: mục đó ẩn khỏi menu và máy chủ từ chối. <b>Xem</b>: chỉ đọc và xuất báo cáo. <b>Thao tác</b>: thêm, sửa, xoá dữ liệu của mục. Quản trị viên luôn có mọi quyền; phần Cài đặt và Đồng bộ ngay chỉ dành cho quản trị viên.</p>
    <div class="sp-inline set-save"><span class="src-spacer"></span><span class="src-result" id="rmMsg" role="status"></span>
      <button class="btn btn-ghost btn-sm" type="button" id="rmReset">Về mặc định</button>
      <button class="btn btn-primary btn-sm" type="button" id="rmSave" disabled>Lưu ma trận</button></div>`;
  const sels = [...mount.querySelectorAll('[data-rm]')], at = (s) => s.dataset.rm.split('|');
  setIdleSave($('#rmSave'));
  $('#rmReset').onclick = () => sels.forEach(s => {      // on screen only, until "Lưu ma trận"
    const [r, a] = at(s);
    s.value = d.defaults[r][a];
    uiPanelEdits[uiBoxChanged(s) ? 'add' : 'delete'](s);
    uiPanelMark(s.closest('[data-guard]'));
  });
  $('#rmSave').onclick = async (e) => {
    const cells = {};
    sels.forEach(s => { const [r, a] = at(s); (cells[r] = cells[r] || {})[a] = s.value; });
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const saved = await api.adminUsers.saveRoleMatrix({ body: { cells, expect: d.cells } });
      await renderRoleMatrix();
      uiToast('Đã lưu ma trận. Có hiệu lực từ lần bấm kế tiếp của mỗi người.', { undo: async () => {
        await api.adminUsers.saveRoleMatrix({ body: { cells: d.cells, expect: saved.cells } });
        await renderRoleMatrix();
      } });
    } catch (err) { btn.disabled = false; uiSetStatus('#rmMsg', err.message, 'error'); }
  };
}

/* Cài đặt → Người dùng & quyền (admin): every account, how it signs in, its passkeys and module roles. */
async function renderUsersSettings(force) {
  const mount = $('#usersSettingsMount'), panel = $('#usersPanel');
  if (!mount || !panel) return;
  if (!(currentUser && currentUser.isAdmin)) { panel.classList.add('hidden'); return; }
  panel.classList.remove('hidden');
  if (!force && Date.now() - usersSettingsAt < 15000 && mount.childElementCount) return;
  usersSettingsAt = Date.now();
  if (!$('#roleMatrixMount [data-rm]')) renderRoleMatrix();      // kept while cells are being edited
  if (!mount.childElementCount) mount.innerHTML = uiLoading();
  let users;
  try { users = await api.adminUsers.listUsers(); }
  catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  const src = { local: 'Cục bộ', entra: 'Microsoft Entra ID' };
  const spendCol = !!(users.spend && users.spend.on);
  const lockedOnly = $('#auLocked')?.checked || false;
  const nLocked = users.items.filter(u => u.disabledAt).length;
  const ownerCell = (u) => u.isAdmin ? '<span class="muted-sub">Có (admin)</span>'
    : `<label class="switch"><input type="checkbox" role="switch" data-au-owner="${esc(u.id)}"${u.ownerAdmin ? ' checked' : ''} aria-label="Quản trị Hệ thống &amp; Owner cho ${esc(u.username)}"><span class="slider"></span></label>`;
  mount.innerHTML = `
    <div class="au-create">
      <label class="field"><span>Tên đăng nhập</span><input id="auNewUser" name="username" required maxlength="64" pattern="\\s*[A-Za-z0-9][A-Za-z0-9._@\\-]{2,63}\\s*" data-pattern-msg="3–64 ký tự: chữ, số, . _ @ -" autocapitalize="off" placeholder="vd nguyen.van.a"></label>
      <label class="field"><span>Họ tên</span><input id="auNewName" maxlength="128" placeholder="Nguyễn Văn A"></label>
      <button class="btn btn-primary btn-sm" type="button" id="auCreate" title="Tạo tài khoản cục bộ đăng nhập bằng passkey; gửi link mời cho người dùng"><i data-lucide="user-plus"></i>Tạo tài khoản (passkey)</button></div>
    <p class="criteria-status" id="auMsg" role="status"></p>
    <div id="auInvite"></div>
    <div class="au-find"><label class="field set-find"><span class="sr-only">Tìm tài khoản</span><input type="search" id="auFind" placeholder="Tìm tài khoản (tên, họ tên, nguồn)" autocomplete="off" value="${esc($('#auFind')?.value || '')}"></label>
    <p class="muted-sub" data-set-none hidden>Không có tài khoản khớp.</p>
    <label class="infra-check"><input type="checkbox" id="auLocked"${lockedOnly ? ' checked' : ''}> Chỉ tài khoản đang khoá (${uiNumber(nLocked)})</label></div>
    <div class="table-scroll"><table class="data-table table-stack" id="auTable" data-ui-sort><thead><tr><th>Tài khoản</th><th>Đăng nhập bằng</th><th data-nosort>Vai trò</th>${spendCol ? '<th data-nosort>Chi phí &amp; HĐ</th>' : ''}<th data-nosort>Hệ thống &amp; Owner${uiInfo('Quản trị Hệ thống & Owner: tạo / sửa hệ thống, gán VM, nhập Excel.' + (spendCol ? ' Chi phí: Xem = đọc dữ liệu, Biên tập = tạo / sửa / gia hạn, Duyệt = xác nhận khoản dự kiến. Tài khoản Entra lấy vai trò từ app role ICO.Spend.*.' : ''), 'Vai trò')}</th><th>Đăng nhập gần nhất</th><th data-nosort><span class="sr-only">Thao tác</span></th></tr></thead><tbody>
      ${users.items.map(u => `<tr data-au-row data-locked="${u.disabledAt ? '1' : ''}"${lockedOnly && !u.disabledAt ? ' class="hidden"' : ''}><td><b>${esc(u.username)}</b>${u.isAdmin ? ' <span class="badge-admin">Admin</span>' : ''}${u.displayName ? `<span class="muted-sub">${esc(u.displayName)}</span>` : ''}${u.disabledAt ? `<span class="muted-sub">${uiTag('Đang khoá')} từ ${esc(spTimeSafe(u.disabledAt))}</span>` : ''}${u.inviteExpiresAt ? `<span class="muted-sub">Link mời hạn ${esc(spTimeSafe(u.inviteExpiresAt))}</span>` : ''}</td>
        <td data-label="Đăng nhập bằng">${esc(src[u.source] || u.source)}${u.source === 'local' ? `<span class="muted-sub">${esc([u.hasPassword && 'mật khẩu', u.passkeys && `${uiNumber(u.passkeys)} passkey`].filter(Boolean).join(', ') || 'chưa có cách đăng nhập')}</span>` : ''}</td>
        <td data-label="Vai trò">${usersAppRoleCell(u, users.roles)}</td>${spendCol ? `<td data-label="Chi phí &amp; HĐ">${usersRoleCell(u, users.spend.roles)}</td>` : ''}<td data-label="Hệ thống &amp; Owner">${ownerCell(u)}</td>
        <td data-label="Đăng nhập gần nhất" data-v="${esc(u.lastLoginAt || '')}">${esc(u.lastLoginAt ? spTimeSafe(u.lastLoginAt) : '—')}</td>
        <td class="stack-actions au-actions">${u.source === 'local' ? `${u.disabledAt ? '' : `<button class="btn btn-ghost btn-sm" type="button" data-au-invite="${esc(u.id)}">Link mời passkey</button>`}
          ${u.inviteExpiresAt ? `<button class="btn btn-ghost btn-sm" type="button" data-au-cancel="${esc(u.id)}">Huỷ link mời</button>` : ''}
          ${u.passkeys ? `<button class="btn btn-ghost btn-sm" type="button" data-au-keys="${esc(u.id)}" data-au-name="${esc(u.username)}">Passkey…</button>` : ''}
          ${currentUser && currentUser.username === u.username ? '' : `<button class="btn btn-ghost btn-sm${u.disabledAt ? '' : ' btn-danger'}" type="button" data-au-lock="${esc(u.id)}" data-au-name="${esc(u.username)}" data-au-on="${u.disabledAt ? '' : '1'}">${u.disabledAt ? 'Mở khoá' : 'Khoá'}</button>`}` : ''}</td></tr>`).join('')}
    </tbody></table></div>
    <p class="muted-sub" id="auNoLocked"${lockedOnly && !nLocked ? '' : ' hidden'}>Không có tài khoản nào đang khoá. Bỏ tích “Chỉ tài khoản đang khoá” để xem tất cả.</p>
    <p class="panel-sub">Đổi vai trò có hiệu lực ở lần tải trang kế tiếp của người dùng đó; mọi thay đổi được ghi nhật ký.</p>`;
  refreshIcons();
  setRowFind($('#auFind'), $('#auTable'));
  $('#auLocked').onchange = (e) => {
    const only = e.target.checked;
    mount.querySelectorAll('[data-au-row]').forEach(tr => tr.classList.toggle('hidden', only && !tr.dataset.locked));
    $('#auNoLocked').hidden = !(only && !nLocked);
  };
  const rowButton = (attr, id) => mount.querySelector(`[${attr}="${CSS.escape(id)}"]`);
  const lock = async (id, name, on) => {
    const consequence = 'Phiên đang mở, link mời và token MCP không được trả lại.';
    try {
      await api.adminUsers.setLock(id, { body: { locked: on } });
      await renderUsersSettings(true);
      uiToast(on ? `Đã khoá ${name}. ${consequence}` : `Đã mở khoá ${name}. ${consequence}`, { undo: async () => {
        await api.adminUsers.setLock(id, { body: { locked: !on } });
        await renderUsersSettings(true);
      } });
      rowButton('data-au-lock', id)?.focus({ preventScroll: true });
    } catch (err) { uiFail(on ? `Chưa khoá được ${name}` : `Chưa mở khoá được ${name}`, err, () => lock(id, name, on)); }
  };
  mount.querySelectorAll('[data-au-lock]').forEach(b => { b.onclick = async () => {
    const name = b.dataset.auName, on = b.dataset.auOn === '1';
    if (!await uiConfirm(on
      ? `Khoá “${name}”? Tài khoản không đăng nhập được nữa; phiên đang mở, link mời và token MCP bị huỷ ngay và không được trả lại khi mở khoá. Passkey và vai trò giữ nguyên.`
      : `Mở khoá “${name}”? Tài khoản đăng nhập lại được bằng passkey đã có; link mời và token MCP đã huỷ phải tạo mới.`,
    { okLabel: on ? 'Khoá tài khoản' : 'Mở khoá', danger: on })) return;
    lock(b.dataset.auLock, name, on);
  }; });
  mount.querySelectorAll('[data-au-cancel]').forEach(b => { b.onclick = async () => {
    const id = b.dataset.auCancel, name = b.closest('tr').querySelector('b').textContent;
    if (!await uiConfirm(`Huỷ link mời của “${name}”? Link đã gửi sẽ không dùng được; muốn mời lại thì tạo link mới.`, { okLabel: 'Huỷ link mời' })) return;
    const cancel = async () => {
      try { await api.adminUsers.cancelInvite(id); await renderUsersSettings(true); $('#auInvite').innerHTML = ''; uiToast(`Đã huỷ link mời của ${name}`); }
      catch (err) { uiFail(`Chưa huỷ được link mời của ${name}`, err, cancel); }
    };
    cancel();
  }; });
  const msg = (t, tone) => uiSetStatus('#auMsg', t, tone || 'ok');
  const showInvite = (r, who) => {
    $('#auInvite').innerHTML = `<div class="insight-box"><div><b>Link mời cho ${esc(who)}</b> (dùng 1 lần, hạn ${esc(spTimeSafe(r.expiresAt))}). Gửi riêng cho người dùng; mở trên iPhone để tạo passkey.</div>
      <div class="sim-actions"><input readonly value="${esc(r.inviteUrl)}" id="auInviteUrl" aria-label="Link mời"><button class="btn btn-secondary btn-sm" type="button" id="auCopy">Chép link</button></div></div>`;
    $('#auCopy').onclick = () => { navigator.clipboard?.writeText(r.inviteUrl).then(() => msg('Đã chép link mời.')).catch(() => $('#auInviteUrl').select()); };
  };
  $('#auCreate').onclick = async (e) => {
    const b = e.currentTarget, form = b.closest('.au-create');
    if (!uiFormValid(form)) return;
    b.disabled = true;
    try {
      const r = await api.adminUsers.createLocalUser({ body: { username: $('#auNewUser').value, displayName: $('#auNewName').value } });
      await renderUsersSettings(true); showInvite(r, r.user.username); msg('Đã tạo tài khoản (không mật khẩu).');
    } catch (err) {
      b.disabled = false;
      if (err.status === 400 || err.status === 409) uiFieldError(form, { field: 'username', message: err.message });
      else { msg(err.message, 'error'); b.focus(); }
    }
  };
  mount.querySelectorAll('[data-au-invite]').forEach(b => { b.onclick = async () => {
    const name = b.closest('tr').querySelector('b').textContent;
    try { const r = await api.adminUsers.newInvite(b.dataset.auInvite);
      await renderUsersSettings(true); showInvite(r, name); } catch (err) { msg(err.message, 'error'); }
  }; });
  mount.querySelectorAll('[data-au-keys]').forEach(b => { b.onclick = async () => {
    const id = b.dataset.auKeys;
    try {
      const r = await api.adminUsers.userPasskeys(id);
      $('#auInvite').innerHTML = `<div class="insight-box"><div><b>Passkey của ${esc(b.dataset.auName)}</b> — thu hồi khi người dùng mất / đổi máy.</div>
        <ul class="home-list">${r.items.map(p => `<li class="home-item"><div class="home-item-main">${esc(p.name)} · tạo ${esc(spTimeSafe(p.createdAt))} · dùng ${esc(p.lastUsedAt ? spTimeSafe(p.lastUsedAt) : '—')}
          <button class="btn btn-ghost btn-sm btn-danger" type="button" data-au-revoke="${esc(p.id)}">Thu hồi</button></div></li>`).join('')}</ul></div>`;
      $('#auInvite').querySelectorAll('[data-au-revoke]').forEach(x => { x.onclick = async () => {
        if (!(await uiConfirm('Thu hồi passkey này? Thiết bị đó không đăng nhập được nữa.', { okLabel: 'Thu hồi passkey' }))) return;
        try { await api.adminUsers.revokePasskey(id, x.dataset.auRevoke);
          await renderUsersSettings(true); msg('Đã thu hồi passkey.'); } catch (err) { msg(err.message, 'error'); }
      }; });
    } catch (err) { msg(err.message, 'error'); }
  }; });
  mount.onchange = async (e) => {
    const own = e.target.closest('[data-au-owner]');
    if (own) {
      const on = own.checked, save = (ownerAdmin) => api.adminUsers.setOwnerAdmin(own.dataset.auOwner, { body: { ownerAdmin } });
      try {
        await save(on);
        msg(on ? 'Đã cấp quyền quản trị Hệ thống & Owner.' : 'Đã bỏ quyền quản trị Hệ thống & Owner.');
        uiToast(on ? 'Đã cấp quyền quản trị Hệ thống & Owner' : 'Đã bỏ quyền quản trị Hệ thống & Owner', { undo: async () => { await save(!on); await renderUsersSettings(true); } });
      } catch (err) { msg(err.message, 'error'); renderUsersSettings(true); }
      return;
    }
    const app = e.target.closest('[data-au-approle]');
    if (app) {
      const name = app.closest('tr').querySelector('b').textContent, save = (role) => api.adminUsers.setAppRole(app.dataset.auApprole, { body: { role } });
      try {
        await save(app.value);
        const was = app.dataset.was;
        app.dataset.was = app.value;
        uiToast(`Đã đổi vai trò của ${name} thành ${app.selectedOptions[0].textContent}`, { undo: async () => { await save(was); await renderUsersSettings(true); } });
      } catch (err) { msg(err.message, 'error'); renderUsersSettings(true); }
      return;
    }
    const sel = e.target.closest('[data-au-role]');
    if (!sel) return;
    try {
      await api.spendAdmin.setUserRole(sel.dataset.auRole, { body: { role: sel.value } });
      msg('Đã đổi vai trò Chi phí.');
    } catch (err) { msg(err.message, 'error'); renderUsersSettings(true); }
  };
}

(function bindPasskeyUi() {
  const b = $('#btnMyPasskeys');
  if (b) b.addEventListener('click', pkMyDialog);
}());
