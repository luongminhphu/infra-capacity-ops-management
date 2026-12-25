/* Cài đặt → Chi phí & nhắc hạn (settings, SMTP, channels, reminder log, roles) — moved out of spend.js (audit FE-29). */

/* =========================================================
   Cài đặt → Chi phí & nhắc hạn
   ========================================================= */
async function initSpendSettings(user) {
  const panel = $('#spendSettingsPanel');
  if (!panel) return;
  const role = (user && user.spendRole) || 'none';
  panel.classList.toggle('hidden', role === 'none');
  if (role === 'none') return;
  try { await spLoadMeta(true); } catch (err) { $('#spendSettingsMount').innerHTML = uiError(err.message); return; }
  spRenderSettings();
}

/* The add rows share the panel with "Lưu cài đặt", which validates the whole panel: their boxes are required only during their own check. */
function spRowValid(row) {
  const boxes = [...row.querySelectorAll('input[aria-label]:not([data-vk="basis"])')];      // "Căn cứ" may stay empty
  boxes.forEach(i => { i.required = true; });
  const ok = uiFormValid(row);
  boxes.forEach(i => { i.required = false; });
  return ok;
}

/* Lịch thuế suất VAT (NS-2): rows {fromDate, vatPct, basis}; the admin saves the whole list. */
async function spRenderVatRates(admin) {
  const mount = $('#spVatMount');
  let rates;
  try { rates = (await api.spend.getVatRates()).rates; } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (!mount.isConnected) return;                      // the page was drawn again meanwhile: that call fills its own table
  const dis = admin ? '' : 'disabled';
  const row = (r, i) => `<tr data-vi="${i}">
      <td><input data-date data-vk="fromDate" value="${esc(r.fromDate || '')}" ${dis} aria-label="Áp dụng từ ngày"></td>
      <td><input type="number" data-vk="vatPct" min="0" max="100" step="0.01" value="${esc(r.vatPct ?? '')}" ${dis} aria-label="Thuế suất (%)"></td>
      <td><input type="text" data-vk="basis" maxlength="255" value="${esc(r.basis || '')}" ${dis} placeholder="Vd: Nghị quyết giảm thuế GTGT" aria-label="Căn cứ"></td>
      <td>${admin ? `<button class="btn btn-ghost btn-sm" type="button" data-vat-del="${i}" aria-label="Bỏ dòng"><i data-lucide="x"></i></button>` : ''}</td></tr>`;
  const read = () => [...mount.querySelectorAll('tr[data-vi]')].map(tr => {
    const r = {}; tr.querySelectorAll('[data-vk]').forEach(i => { r[i.dataset.vk] = i.value.trim(); });
    return { fromDate: r.fromDate, vatPct: r.vatPct === '' ? null : Number(r.vatPct), basis: r.basis };
  });
  let dirty = false;
  const draw = () => {
    mount.innerHTML = `<div class="table-scroll table-scroll-flat"><table class="data-table sp-vat-table"><thead><tr><th>Áp dụng từ</th><th>Thuế suất (%)</th><th>Căn cứ</th><th></th></tr></thead>
      <tbody>${rates.map(row).join('') || '<tr><td colspan="4" class="muted-sub">Chưa khai — tách kỳ dùng thuế suất đang nhập ở khoản.</td></tr>'}</tbody></table></div>
      ${admin ? `<div class="sim-actions"><button class="btn btn-ghost btn-sm" type="button" id="spVatAdd"><i data-lucide="plus"></i>Thêm mốc</button><button class="btn btn-secondary btn-sm" type="button" id="spVatSave"${dirty ? '' : ' disabled'}>Lưu lịch thuế suất</button></div>` : ''}`;
    refreshIcons();
    if (!admin) return;
    $('#spVatAdd').onclick = () => { rates = [...read(), { fromDate: '', vatPct: 10, basis: '' }]; dirty = true; draw(); };
    mount.querySelectorAll('[data-vat-del]').forEach(b => { b.onclick = () => { rates = read().filter((_, i) => i !== Number(b.dataset.vatDel)); dirty = true; draw(); }; });
    mount.oninput = mount.onchange = () => { dirty = true; $('#spVatSave').disabled = false; };
    $('#spVatSave').onclick = async () => {
      if (![...mount.querySelectorAll('tr[data-vi]')].every(spRowValid) || !uiDatesValid(mount)) return;
      try { rates = (await api.spend.putVatRates({ body: { rates: read() } })).rates; dirty = false; draw(); spNote('Đã lưu lịch thuế suất.', true, '#spVatSave'); }
      catch (err) { spSettingsStatus(err.message); }
    };
  };
  draw();
}

async function spRenderSettings() {
  const mount = $('#spendSettingsMount');
  const m = spState.meta, s = m.settings, admin = spCan('admin'), dis = admin ? '' : 'disabled';
  const months = Array.from({ length: 12 }, (_, i) => uiOption(i + 1, `Tháng ${i + 1}`, s.fiscalStartMonth)).join('');
  const hours = Array.from({ length: 24 }, (_, i) => uiOption(i, `${String(i).padStart(2, '0')}:00`, s.reminderHour)).join('');
  const cats = m.categories.map(c => `<tr data-cat="${esc(c.id)}">
      <td><code>${esc(c.code)}</code></td>
      <td><input type="text" data-k="name" value="${esc(c.name)}" maxlength="128" ${dis} aria-label="Tên loại"></td>
      <td><select data-k="grp" ${dis} aria-label="Nhóm">${Object.entries(SP_GROUPS).map(([k, t]) => uiOption(k, t, c.grp)).join('')}</select></td>
      <td><input type="number" data-k="renewalPct" min="0" max="100" step="0.01" value="${esc(c.renewalPct ?? '')}" ${dis} placeholder="—" aria-label="% gia hạn"></td>
      <td><label class="set-check"><input type="checkbox" data-k="active" ${c.active ? 'checked' : ''} ${dis} aria-label="Đang dùng ${esc(c.name)}"></label></td></tr>`).join('');
  const groups = SP_SET_GROUPS.filter(([key]) => admin || key === 'fiscal');
  const was = [...mount.querySelectorAll('details.set-group[open]')].map(d => d.id);
  const open = (key) => (was.includes(`spg-${key}`) || window.spOpenGroup === key || (!was.length && key === 'fiscal' && !window.spOpenGroup && window.innerWidth >= 640) ? ' open' : '');
  const head = (key) => `<details class="set-group" id="spg-${key}"${open(key)}><summary>${SP_SET_GROUPS.find(g => g[0] === key)[1]}</summary>`;
  const ccs = m.costCenters.map(c => `<li><b>${esc(c.code)}</b> — ${esc(c.name)}${c.active ? '' : ' ' + uiPill('na', 'Không dùng')}</li>`).join('') || '<li class="muted-sub">Chưa có cost center.</li>';
  mount.innerHTML = `
    ${admin ? '' : '<p class="panel-sub">Chỉ quản trị viên được sửa cài đặt này.</p>'}
    ${groups.length > 1 ? `<nav class="set-toc" aria-label="Mục lục cài đặt chi phí">${groups.map(([key, t]) => `<button class="btn btn-ghost btn-sm" type="button" data-sp-goto="${key}">${t}</button>`).join('')}</nav>` : ''}
    ${head('fiscal')}
    <div class="sp-settings-grid">
      <div data-guard>
        <h3 class="sp-h">Năm tài chính &amp; mốc nhắc</h3>
        <div class="settings-form form-grid-aligned sp-form-2">
          <label class="field"><span>Tháng bắt đầu năm tài chính</span><select id="spSetMonth" ${dis}>${months}</select><span class="field-help"></span></label>
          <label class="field"><span>Mốc nhắc (ngày trước hạn)</span><input type="text" id="spSetDays" value="${esc(s.reminderDays.join(', '))}" ${dis} placeholder="90, 60, 30" aria-describedby="spSetDaysH" required pattern="\\s*\\d+([\\s,;]+\\d+)*[\\s,;]*" data-pattern-msg="Nhập số ngày cách nhau bằng dấu phẩy, ví dụ 90, 60, 30."><span class="field-help" id="spSetDaysH">Phân cách bằng dấu phẩy.</span></label>
          <label class="field"><span>Giờ gửi nhắc (giờ VN)</span><select id="spSetHour" ${dis}>${hours}</select><span class="field-help">Gửi một lần mỗi ngày.</span></label>
          <label class="field"><span>Địa chỉ ứng dụng</span><input type="text" id="spSetUrl" value="${esc(s.appBaseUrl)}" ${dis} placeholder="https://ico.congty.vn" aria-describedby="spSetUrlH"><span class="field-help" id="spSetUrlH">Dùng làm link trong tin nhắc.</span></label>
          <label class="field"><span>Đơn vị đề xuất (tờ trình)</span><input type="text" id="spSetDept" maxlength="128" value="${esc(s.proposalDepartment || '')}" ${dis} placeholder="Phòng Hạ tầng IT"><span class="field-help">Mặc định khi soạn tờ trình.</span></label>
          <label class="field"><span>Bắt buộc tờ trình từ (VND)</span><input type="number" data-money id="spSetPropFrom" min="0" step="1" value="${esc(s.proposalRequiredFrom || 0)}" ${dis} aria-describedby="spSetThrH"><span class="field-help" id="spSetThrH">0 = không bắt buộc. So với ngân sách sau VAT của dòng.</span></label>
          <label class="field"><span>Bắt buộc báo giá từ (VND)</span><input type="number" data-money id="spSetQuoteFrom" min="0" step="1" value="${esc(s.quoteRequiredFrom || 0)}" ${dis} aria-describedby="spSetThrH"><span class="field-help">Áp dụng cho dự án Capex.</span></label>
          <label class="field"><span>Giữ version hợp đồng cũ (ngày)</span><input type="number" id="spSetPurge" min="1" max="365" value="${esc(s.purgeDays)}" ${dis} aria-describedby="spSetPurgeH"><span class="field-help" id="spSetPurgeH">Sau đó chỉ giữ bản Final và bản ký.</span></label>
        </div>
        <p class="panel-sub">Năm tài chính đặt tên theo năm bắt đầu (tháng 4: 04/2026–03/2027 = FY 2026). Đổi tháng bắt đầu không làm thay đổi năm tài chính của các khoản đã lưu.</p>
        ${admin ? '<div class="sp-inline set-save"><span class="src-spacer"></span><button class="btn btn-primary btn-sm" type="button" id="spSetSave" data-validate>Lưu cài đặt</button></div>' : ''}
      </div>
      <div>
        <h3 class="sp-h">Trung tâm chi phí</h3>
        <p class="panel-sub">Bộ phận chịu chi phí, dùng để lọc và tổng hợp Opex / Capex.</p>
        <ul class="sp-cc">${ccs}</ul>
        ${spCan('editor') ? `<div class="sp-add-row"><input type="text" id="spCcCode" maxlength="32" placeholder="Mã" aria-label="Mã trung tâm chi phí"><input type="text" id="spCcName" maxlength="128" placeholder="Tên bộ phận" aria-label="Tên trung tâm chi phí"><button class="btn btn-secondary btn-sm" type="button" id="spCcAdd">Thêm</button></div>` : ''}
      </div>
      <div class="sp-span-all">
        <h3 class="sp-h">Loại chi phí</h3>
        <p class="panel-sub">% gia hạn dùng để tự tính Opex dự kiến từ Capex (giai đoạn sau). Loại đã dùng không xoá được, chỉ bỏ chọn “Dùng”.</p>
        <div class="table-scroll table-scroll-flat"><table class="data-table sp-cat-table"><thead><tr><th>Mã</th><th>Tên</th><th>Nhóm</th><th>% gia hạn</th><th>Dùng</th></tr></thead><tbody>${cats}</tbody></table></div>
        ${admin ? `<div class="sim-actions"><button class="btn btn-secondary btn-sm" type="button" id="spCatSave" disabled title="Sửa một dòng loại chi phí để bật nút này">Lưu loại chi phí</button></div>
        <div class="sp-add-row"><input type="text" id="spCatCode" maxlength="32" placeholder="MÃ_MỚI" aria-label="Mã loại"><input type="text" id="spCatName" maxlength="128" placeholder="Tên loại" aria-label="Tên loại mới"><button class="btn btn-secondary btn-sm" type="button" id="spCatAdd">Thêm loại</button></div>` : ''}
      </div>
    </div>
    <div class="sp-span-all">
      <h3 class="sp-h">Lịch thuế suất VAT</h3>
      <p class="panel-sub">Thuế suất áp dụng từ ngày nào, theo căn cứ nào. Chỉ dùng để gợi ý khi tách kỳ VAT của khoản Opex; số trên báo giá vẫn sửa được từng kỳ.</p>
      <div id="spVatMount">${uiLoading('Đang tải lịch thuế suất…')}</div>
    </div>
    ${admin ? '<div id="spRolesMount"></div>' : ''}
    </details>
    ${admin ? `${head('channels')}<p class="panel-sub">Kênh gửi nhắc hạn (email, Discord, Teams, Slack, Telegram) và máy chủ SMTP nằm cùng cảnh báo vận hành.</p>
      <p><a class="btn btn-secondary btn-sm" href="#/settings/alerts" data-nav-link="set-alerts">Mở Kênh gửi ở Cảnh báo</a></p></details>
    ${head('log')}<div id="spLogMount"></div></details>
    ${head('docs')}<div id="ppAdminMount"></div><div id="payDefaultsMount"></div></details>` : ''}
    <p class="criteria-status" id="spSettingsMsg" role="status"></p>`;
  // one message line, moved beside whichever button was pressed (the payment / proposal blocks use it too)
  mount.addEventListener('click', spPlaceMsg, true);
  mount.querySelectorAll('[data-sp-goto]').forEach(b => { b.onclick = () => spOpenSetGroup(b.dataset.spGoto); });
  spRenderVatRates(admin);
  setIdleSave($('#spSetSave'));
  spOnce('#spSetSave', async () => {
    const days = $('#spSetDays').value.split(/[,;\s]+/).filter(Boolean).map(Number);
    try {
      await api.spend.putModuleSettings({ body: { fiscalStartMonth: Number($('#spSetMonth').value),
        reminderDays: days, reminderHour: Number($('#spSetHour').value), appBaseUrl: $('#spSetUrl').value.trim(),
        proposalDepartment: $('#spSetDept').value.trim(), proposalRequiredFrom: Number($('#spSetPropFrom').value || 0),
        quoteRequiredFrom: Number($('#spSetQuoteFrom').value || 0), purgeDays: Number($('#spSetPurge').value) } });
      await spLoadMeta(true); await spRenderSettings(); spNote('Đã lưu cài đặt.', true, '#spSetSave');
    } catch (err) { spSettingsStatus(err.message); }
  });
  spOnce('#spCcAdd', async () => {
    if (!spRowValid($('#spCcCode').parentElement)) return;
    try { await api.spend.createCostCenter({ body: { code: $('#spCcCode').value, name: $('#spCcName').value } }); await spLoadMeta(true); spRenderSettings(); }
    catch (err) { spSettingsStatus(err.message); }
  });
  spOnce('#spCatAdd', async () => {
    if (!spRowValid($('#spCatCode').parentElement)) return;
    try { await api.spend.createCategory({ body: { code: $('#spCatCode').value, name: $('#spCatName').value, grp: 'other' } }); await spLoadMeta(true); spRenderSettings(); }
    catch (err) { spSettingsStatus(err.message); }
  });
  // One save for the table: only the rows that were edited (the button stays grey until then).
  const catTable = mount.querySelector('.sp-cat-table'), catSave = $('#spCatSave');
  const markDirty = (e) => { const tr = e.target.closest('[data-cat]'); if (tr && catSave) { tr.dataset.dirty = '1'; catSave.disabled = false; } };
  catTable.addEventListener('input', markDirty); catTable.addEventListener('change', markDirty);
  if (catSave) catSave.onclick = async () => {
    const rows = [...catTable.querySelectorAll('[data-cat][data-dirty]')];
    catSave.disabled = true;
    try {
      for (const tr of rows) {
        const get = (k) => tr.querySelector(`[data-k="${k}"]`);
        await api.spend.updateCategory(tr.dataset.cat, { body: {
          name: get('name').value, grp: get('grp').value, renewalPct: get('renewalPct').value === '' ? null : Number(get('renewalPct').value), active: get('active').checked } });
        delete tr.dataset.dirty;
      }
      await spLoadMeta(true); spSettingsStatus(`Đã lưu ${fmtInt(rows.length)} loại chi phí.`, true);
    } catch (err) { catSave.disabled = false; spSettingsStatus(err.message); }   // unsaved rows keep their mark
  };
  if (admin) spRenderAdmin();
}

const SP_SET_GROUPS = [['fiscal', 'Chi phí & năm tài chính'], ['channels', 'Kênh gửi & SMTP'], ['log', 'Nhắc hạn'], ['docs', 'Tờ trình & thanh toán']];

/* The line may have gone with a redrawn block: make it again, then move it next to the button. */
function spBeside(button) {
  let msg = $('#spSettingsMsg');
  if (!msg) { msg = document.createElement('p'); msg.id = 'spSettingsMsg'; msg.className = 'criteria-status'; msg.setAttribute('role', 'status'); $('#spendSettingsMount').appendChild(msg); }
  const host = button?.closest('#ppAdminMount, #payDefaultsMount'), row = button?.closest('.sim-actions, .set-save, .sp-add-row');
  if (host) { if (host.nextElementSibling !== msg) { msg.textContent = ''; host.after(msg); } }      // those blocks redraw themselves: the line stays outside
  else if (row && msg.parentElement !== row) { msg.textContent = ''; row.appendChild(msg); }
}
function spPlaceMsg(e) { const b = e.target.closest('button'); if (b) spBeside(b); }
/* Result of a save, beside its button also after the block was drawn again. */
function spNote(text, ok, sel) { spBeside($(sel)); spSettingsStatus(text, ok); }

function spOpenSetGroup(key) {
  const d = $(`#spg-${key}`);
  if (!d) return;
  d.open = true;
  d.scrollIntoView({ block: 'start' });
  d.querySelector('summary').focus({ preventScroll: true });
}

/* ---------- Admin: reminder log, roles ---------- */
async function spRenderAdmin() {
  const logMount = $('#spLogMount'), rolesMount = $('#spRolesMount');
  let log, users;
  try {
    [log, users] = await Promise.all([api.spendAdmin.reminderLog({ query: { limit: 50 } }), api.spendAdmin.listUsers()]);
  } catch (err) { logMount.innerHTML = uiError(err.message); return; }
  const st = log.state || {};
  const STATUS = { sent: ['ok', 'Đã gửi'], failed: ['crit', 'Lỗi'], skipped: ['na', 'Bỏ qua (đã có mốc nhỏ hơn)'], unknown: ['warn', 'Không rõ'], pending: ['na', 'Đang gửi'] };
  const logRows = log.items.map(r => `<tr><td>${esc(spTime(r.createdAt))}</td><td><b>${esc(r.code)}</b><span class="muted-sub">${esc(r.title)}</span></td>
      <td>${r.threshold ? `${esc(r.threshold)} ngày` : 'Quá hạn'}<span class="muted-sub">hết hạn ${spDate(r.endDate)}</span></td><td>${esc(r.channel)}</td>
      <td>${spPill(...(STATUS[r.status] || ['na', r.status]))}${r.error ? `<span class="muted-sub bk-wrap">${esc(r.error)}</span>` : ''}</td>
      <td>${['failed', 'unknown'].includes(r.status) ? `<button class="btn btn-ghost btn-sm" type="button" data-log-retry="${esc(r.id)}" data-log="${esc(r.log)}">Gửi lại</button>` : ''}</td></tr>`).join('');
  const free = log.storage && log.storage.freeBytes !== null ? `${fmtNum(log.storage.freeBytes / 1073741824, 1)} GB trống` : 'không đọc được';
  const userRows = users.items.map(u => {
    const locked = u.isAdmin || u.roleSource === 'entra';
    return `<tr><td><b>${esc(u.displayName || u.username)}</b><span class="muted-sub">${esc(u.username)}</span></td><td>${u.authSource === 'entra' ? 'Entra ID' : 'Cục bộ'}</td>
      <td>${u.isAdmin ? spPill('ok', 'Quản trị — toàn quyền') : `<select data-user-role="${esc(u.id)}" ${locked ? 'disabled' : ''} aria-label="Vai trò ${esc(u.username)}">${users.roles.map(r => uiOption(r.value, r.label, u.spendRole)).join('')}</select>`}
      ${u.roleSource === 'entra' ? '<span class="muted-sub">Từ app role Entra</span>' : ''}</td></tr>`;
  }).join('');
  logMount.innerHTML = `
        <h3 class="sp-h">Nhật ký nhắc hạn</h3>
        <p class="panel-sub">Lần chạy gần nhất: ${st.at ? esc(spTime(st.at)) : 'chưa chạy'}
          ${st.at ? ` · gửi ${esc(st.sent)} · lỗi ${esc(st.failed)} · bỏ qua ${esc(st.skipped)}` : ''} · volume file: ${esc(free)}</p>
        <div class="sim-actions"><button class="btn btn-secondary btn-sm" type="button" id="spRunNow">Chạy nhắc hạn ngay</button></div>
        <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Thời gian</th><th>Khoản</th><th>Mốc</th><th>Kênh</th><th>Kết quả</th><th></th></tr></thead>
          <tbody>${logRows || uiEmptyRow(6, 'Chưa có lượt nhắc nào.')}</tbody></table></div>`;
  rolesMount.innerHTML = `
        <h3 class="sp-h">Vai trò người dùng</h3>
        <p class="panel-sub">Xem: đọc dữ liệu. Biên tập: tạo / sửa / gia hạn / ngừng. Duyệt: thêm xác nhận khoản dự kiến, kích hoạt lại. Tài khoản Entra lấy vai trò từ app role ICO.Spend.Viewer / Editor / Approver.</p>
        ${currentUser && currentUser.isAdmin ? '<p class="panel-sub">Quản lý cùng tài khoản và passkey ở <a href="#/settings/users" data-nav-link="set-users">Cài đặt → Người dùng &amp; quyền</a>.</p>'
          : `<div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Người dùng</th><th>Nguồn</th><th>Vai trò Chi phí</th></tr></thead><tbody>${userRows}</tbody></table></div>`}`;
  const fresh = !$('#payDefaultsMount').childElementCount;
  if (fresh && typeof payRenderDefaults === 'function') payRenderDefaults($('#payDefaultsMount'));
  if (fresh && typeof ppRenderAdmin === 'function') ppRenderAdmin($('#ppAdminMount'));
  refreshIcons();
  if (window.spOpenGroup) { spOpenSetGroup(window.spOpenGroup); window.spOpenGroup = null; }
  spOnce('#spRunNow', async () => {
    try { const r = await api.spendAdmin.runReminders(); await spRenderAdmin(); spNote(`Đã chạy: gửi ${r.sent}, lỗi ${r.failed}, bỏ qua ${r.skipped}.`, !r.failed, '#spRunNow'); }
    catch (err) { spSettingsStatus(err.message); }
  });
  logMount.onclick = async (e) => {
    const b = e.target.closest('[data-log-retry]');
    if (!b) return;
    try {
      await api.spendAdmin.retryReminder(b.dataset.logRetry, { query: { log: b.dataset.log } });
      await spRenderAdmin(); spNote('Đã đánh dấu gửi lại — sẽ gửi ở lần chạy kế tiếp (hoặc bấm “Chạy nhắc hạn ngay”).', true, '#spRunNow');
    } catch (err) { spSettingsStatus(err.message); }
  };
  rolesMount.onchange = async (e) => {
    const ur = e.target.closest('[data-user-role]');
    if (!ur) return;
    try {
      await api.spendAdmin.setUserRole(ur.dataset.userRole, { body: { role: ur.value } });
      uiToast('Đã đổi vai trò — có hiệu lực ở lần tải trang kế tiếp của người dùng đó');
    } catch (err) { uiFail('Chưa đổi được vai trò', err); spRenderAdmin(); }
  };
}

/* ---------- Cài đặt → Cảnh báo: kênh gửi và SMTP (module Chi phí, admin) ---------- */
async function spRenderChannels() {
  const mount = $('#spChanList');
  if (!mount) return;
  let channels;
  try { channels = await api.spendAdmin.listChannels(); }
  catch (err) { mount.innerHTML = uiError(err.message, 'data-ch-retry'); mount.querySelector('[data-ch-retry]').onclick = spRenderChannels; return; }
  const chRows = channels.map(c => `<tr>
      <td><b>${esc(c.name)}</b><span class="muted-sub">${SP_CH_KIND[c.kind] || esc(c.kind)}${c.opsAlerts ? ' · cảnh báo vận hành' + (c.opsMinLevel ? ' từ ' + esc(SP_CH_LEVEL[c.opsMinLevel]) : '') + ` · ${(c.opsSources || []).length} nguồn` : ''}</span></td>
      <td class="wrap" data-label="Gửi tới">${c.kind !== 'email' ? (c.webhookReadable === false ? '<span class="tone-crit">Webhook không giải mã được — nhập lại</span>' : 'Webhook đã lưu (ẩn)')
        : `${esc(c.recipients || '—')}${c.includeOwner ? '<span class="muted-sub">+ email người phụ trách</span>' : ''}`}</td>
      <td data-label="Thử gần nhất">${c.lastTestAt ? `<span class="${c.lastTestOk ? 'tone-ok' : 'tone-crit'}">${c.lastTestOk ? 'OK' : 'Lỗi'}</span><span class="muted-sub">${esc(spTime(c.lastTestAt))}</span>` : '—'}</td>
      <td data-label="Bật"><label class="switch" title="Bật / tắt kênh"><input type="checkbox" role="switch" data-ch-toggle="${esc(c.id)}" ${c.enabled ? 'checked' : ''} aria-label="Bật kênh ${esc(c.name)}"><span class="slider"></span></label></td>
      <td class="src-actions stack-actions"><button class="btn btn-secondary btn-sm" type="button" data-ch-test="${esc(c.id)}">Gửi thử</button>
        <button class="btn btn-secondary btn-sm" type="button" data-ch-edit="${esc(c.id)}">Sửa</button>
        <button class="btn btn-secondary btn-sm btn-danger" type="button" data-ch-del="${esc(c.id)}">Xoá</button></td></tr>`).join('');
  mount.innerHTML = `
        <div class="table-scroll table-scroll-flat"><table class="data-table table-stack"><thead><tr><th>Kênh</th><th>Gửi tới</th><th>Thử gần nhất</th><th>Bật</th><th></th></tr></thead>
          <tbody>${chRows || uiEmptyRow(5, 'Chưa có kênh. Thêm email, Discord, Teams, Slack hoặc Telegram để nhận cảnh báo và nhắc hạn.')}</tbody></table></div>
        <div class="sim-actions">${Object.entries(SP_CH_KIND).map(([k, t]) => `<button class="btn btn-secondary btn-sm" type="button" data-ch-add="${k}"><i data-lucide="plus"></i>${t}</button>`).join('')}</div>`;
  refreshIcons();
  mount.onclick = async (e) => {
    const t = (sel) => e.target.closest(sel);
    let b;
    try {
      if ((b = t('[data-ch-add]'))) return spOpenChannel(b.dataset.chAdd, null);
      if ((b = t('[data-ch-edit]'))) return spOpenChannel(null, channels.find(c => String(c.id) === b.dataset.chEdit));
      if ((b = t('[data-ch-test]'))) {
        b.disabled = true;
        const r = await api.spendAdmin.testChannel(b.dataset.chTest);
        await spRenderChannels(); return uiToast(r.message);
      }
      if ((b = t('[data-ch-del]'))) {
        const c = channels.find(x => String(x.id) === b.dataset.chDel);
        if (!await uiConfirm(`Xoá kênh “${c.name}”? Nhật ký gửi của kênh cũng bị xoá, cảnh báo không còn đi tới đây.`, { okLabel: 'Xoá kênh' })) return;
        await api.spendAdmin.deleteChannel(c.id); spChannelsChanged(); return uiToast(`Đã xoá kênh ${c.name}`);
      }
    } catch (err) { uiFail('Chưa làm được với kênh này', err); spRenderChannels(); }
  };
  mount.onchange = async (e) => {
    const tg = e.target.closest('[data-ch-toggle]');
    if (!tg) return;
    const c = channels.find(x => String(x.id) === tg.dataset.chToggle), on = tg.checked;
    const save = async (enabled) => { await api.spendAdmin.updateChannel(c.id, { body: { name: c.name, enabled, recipients: c.recipients, includeOwner: c.includeOwner } }); spChannelsChanged(); };
    try {
      await save(on);
      uiToast(`Đã ${on ? 'bật' : 'tắt'} kênh ${c.name}`, { undo: () => save(!on) });
    } catch (err) { tg.checked = !on; uiFail(`Chưa đổi được kênh ${c.name}`, err); }
  };
}

/* A channel changed: the alert rules list their channels, so draw them again unless an edit there is not saved yet. */
function spChannelsChanged() {
  const rules = $('#alertRulesPanel');
  if (typeof renderAlertSettings === 'function' && rules && !rules.classList.contains('is-dirty')) renderAlertSettings();
  else spRenderChannels();
}

async function spRenderSmtp() {
  const mount = $('#spSmtpMount');
  if (!mount) return;
  let smtp;
  try { smtp = await api.spendAdmin.getSmtp(); }
  catch (err) { mount.innerHTML = uiError(err.message, 'data-smtp-retry'); mount.querySelector('[data-smtp-retry]').onclick = spRenderSmtp; return; }
  mount.innerHTML = `
        <h3 class="sp-h">Máy chủ SMTP</h3>
        ${smtp.secretsKeyConfigured ? '' : `<div class="insight-box src-warning"><strong>Chưa có khoá mã hoá riêng.</strong> Mật khẩu SMTP / webhook đang mã hoá bằng khoá suy ra từ khoá phiên đăng nhập.${uiInfo('Đặt biến SECRETS_KEY rồi khởi động lại app.', 'Khoá mã hoá riêng')}</div>`}
        <div class="settings-form form-grid-aligned sp-form-2">
          <label class="field"><span>Máy chủ</span><input type="text" id="spSmtpHost" required data-field="host" value="${esc(smtp.host)}" placeholder="smtp.congty.vn"></label>
          <label class="field"><span>Cổng</span><input type="number" id="spSmtpPort" min="1" max="65535" value="${esc(smtp.port)}"></label>
          <label class="field"><span>Bảo mật</span><select id="spSmtpSec">${uiOption('starttls', 'STARTTLS', smtp.security)}${uiOption('ssl', 'SSL/TLS', smtp.security)}${uiOption('none', 'Không (relay nội bộ)', smtp.security)}</select></label>
          <label class="field"><span>Người gửi (From)</span><input type="email" id="spSmtpFrom" required data-field="fromAddr" value="${esc(smtp.fromAddr)}" placeholder="ico@congty.vn"></label>
          <label class="field"><span>Tài khoản</span><input type="text" id="spSmtpUser" value="${esc(smtp.username)}" autocomplete="off"></label>
          <label class="field"><span>Mật khẩu</span><input type="password" id="spSmtpPw" autocomplete="new-password" placeholder="${smtp.hasPassword ? (smtp.passwordReadable === false ? 'Không giải mã được — nhập lại' : 'Đã lưu — để trống để giữ') : ''}"></label>
        </div>
        <div class="sp-inline set-save"><span class="src-spacer"></span><span class="src-result" id="spSmtpMsg" role="status"></span><button class="btn btn-primary btn-sm" type="button" id="spSmtpSave" data-validate>Lưu SMTP</button></div>`;
  setIdleSave($('#spSmtpSave'));
  spOnce('#spSmtpSave', async () => {
    const lack = [['host', '#spSmtpHost', 'Nhập máy chủ SMTP.'], ['fromAddr', '#spSmtpFrom', 'Nhập địa chỉ người gửi.']].find(([, s]) => !$(s).value.trim() || !$(s).checkValidity());
    if (lack) { uiFieldError($(lack[1]).closest('.settings-form'), { field: lack[0], message: lack[2] }); return; }
    try {
      await api.spendAdmin.putSmtp({ body: { host: $('#spSmtpHost').value, port: Number($('#spSmtpPort').value),
        security: $('#spSmtpSec').value, fromAddr: $('#spSmtpFrom').value, username: $('#spSmtpUser').value, password: $('#spSmtpPw').value } });
      uiPanelSaved($('#spSmtpSave'));
      await spRenderSmtp(); uiSetStatus('#spSmtpMsg', 'Đã lưu cấu hình SMTP.', 'ok');
    } catch (err) { uiFail('Chưa lưu được máy chủ SMTP', err); }
  });
}

const SP_CH_KIND = { email: 'Email', discord: 'Discord', teams: 'Teams', slack: 'Slack', telegram: 'Telegram' };
const SP_CH_LEVEL = { warn: 'THEO DÕI', bad: 'CẢNH BÁO', crit: 'VƯỢT NGƯỠNG' };

function spOpenChannel(kind, c) {
  kind = c ? c.kind : kind;
  const v = c || { name: '', enabled: true, recipients: '', includeOwner: false, opsAlerts: true };      // added from Cảnh báo: receives alerts unless unticked
  const hooks = {
    discord: ['Discord #ha-tang', 'https://discord.com/api/webhooks/…', 'Discord → Cài đặt kênh → Tích hợp → Webhook → Sao chép URL.'],
    slack: ['Slack #ha-tang', 'https://hooks.slack.com/services/…', 'Slack → Apps → Incoming Webhooks → Add New Webhook to Workspace → chọn kênh → sao chép URL.'],
    teams: ['Teams Hạ tầng', 'https://….webhook.office.com/… hoặc URL Workflows', 'Teams → kênh → Workflows → “Post to a channel when a webhook request is received” (hoặc Incoming Webhook) → sao chép URL.'],
  };
  const srcs = (v.opsSources || []).map(s => esc(s.label)).join(', ');
  const ops = `<label class="finding-filter-item"><input type="checkbox" id="spChOps" ${v.opsAlerts ? 'checked' : ''}><span>Nhận cả cảnh báo vận hành (theo Cài đặt → Cảnh báo; gửi một lần, báo lại khi hết)</span></label>
       ${c ? `<p class="panel-sub">Nguồn đang gửi tới kênh này: ${v.opsAlerts ? (srcs || 'chưa có') : 'chưa bật cảnh báo vận hành'}. Chọn nguồn ở bảng quy tắc ngay dưới.</p>` : ''}
       <div class="src-grid"><label class="field"><span>Cảnh báo từ mức</span><select id="spChMin"><option value="">Theo quy tắc nguồn</option>${Object.entries(SP_CH_LEVEL).map(([k, t]) => `<option value="${k}"${v.opsMinLevel === k ? ' selected' : ''}>${t}</option>`).join('')}</select></label></div>`;
  const h = hooks[kind];
  const body = kind === 'telegram'
    ? `<div class="src-grid"><label class="field"><span>Tên kênh</span><input id="spChName" required maxlength="128" value="${esc(v.name)}" placeholder="Telegram nhóm hạ tầng"></label>
        <label class="field"><span>Bot token</span><input type="password" id="spChHook" autocomplete="off" ${c ? '' : 'required'} placeholder="${c ? 'Đã lưu — để trống để giữ' : '123456789:AA…'}"></label>
        <label class="field"><span>Chat ID</span><input id="spChChat" required maxlength="64" value="${esc(v.chatId || '')}" placeholder="-1001234567890 hoặc @kenh"></label></div>
       <p class="panel-sub">Tạo bot bằng @BotFather, thêm bot vào nhóm / kênh, rồi lấy Chat ID của nhóm. Token là bí mật: lưu mã hoá, không hiển thị lại.</p>${ops}`
    : h
    ? `<div class="src-grid"><label class="field"><span>Tên kênh</span><input id="spChName" required maxlength="128" value="${esc(v.name)}" placeholder="${esc(h[0])}"></label>
        <label class="field"><span>Webhook URL</span><input type="password" id="spChHook" autocomplete="off" ${c ? '' : 'required'} placeholder="${c ? 'Đã lưu — để trống để giữ' : esc(h[1])}"></label></div>
       <p class="panel-sub">${esc(h[2])} URL là bí mật: lưu mã hoá, không hiển thị lại.</p>${ops}`
    : `<div class="src-grid"><label class="field"><span>Tên kênh</span><input id="spChName" required maxlength="128" value="${esc(v.name)}" placeholder="Email nhóm hạ tầng"></label>
        <label class="field"><span>Người nhận</span><input id="spChTo" ${v.includeOwner ? '' : 'required'} value="${esc(v.recipients)}" placeholder="infra@congty.vn, finance@congty.vn" aria-describedby="spChToH"><span class="muted-sub field-help" id="spChToH">Nhiều địa chỉ cách nhau dấu phẩy.</span></label></div>
       <label class="finding-filter-item"><input type="checkbox" id="spChOwner" ${v.includeOwner ? 'checked' : ''}><span>Gửi thêm cho email người phụ trách của từng khoản (chỉ nhắc hạn, chỉ các khoản của họ)</span></label>${ops}`;
  uiPanelDialog(`${c ? 'Sửa' : 'Thêm'} kênh ${SP_CH_KIND[kind] || kind}`, body,
    `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="spChSave" data-validate>Lưu</button>`);
  if ($('#spChOwner')) $('#spChOwner').onchange = (e) => { $('#spChTo').required = !e.target.checked; };
  spOnce('#spChSave', async () => {
    const p = { kind, name: $('#spChName').value, enabled: v.enabled };
    if (kind === 'telegram') { const t = $('#spChHook').value.trim(); if (t) p.botToken = t; p.chatId = $('#spChChat').value.trim(); }
    else if (h) { const u = $('#spChHook').value.trim(); if (u) p.webhookUrl = u; }
    else { p.recipients = $('#spChTo').value; p.includeOwner = $('#spChOwner').checked; }
    p.opsAlerts = $('#spChOps').checked; p.opsMinLevel = $('#spChMin').value;
    try {
      await (c ? api.spendAdmin.updateChannel(c.id, { body: p }) : api.spendAdmin.createChannel({ body: p }));
      $('#spDialog').close(); spChannelsChanged(); uiToast(`Đã lưu kênh ${p.name}`);
    } catch (err) { spMsg(err.message); }
  });
}
