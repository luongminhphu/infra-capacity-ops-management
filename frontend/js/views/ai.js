/* =========================================================
   Cài đặt → AI & MCP: nền tảng AI dùng chung (super app SA4) —
   provider, API key, công tắc từng tác vụ, che tên host / IP / VM,
   hạn mức tháng + ngưỡng cảnh báo, thống kê chi phí.
   Plus the AI pieces of other pages: bản tin trang chủ, tổng kết PDF.
   ========================================================= */

let aiStatusCache = null;
async function aiStatus(force) {
  if (!aiStatusCache || force) {
    try { aiStatusCache = await api.ai.aiStatus(); } catch (err) { return { enabled: false, tasks: {} }; }   // not cached: retried after login
  }
  return aiStatusCache;
}

const aiUsd = (v) => uiMoney(Number(v || 0), 'USD', 2);
const AI_RUN = { ok: 'Đã gọi', cached: 'Dùng lại', blocked: 'Bị chặn', error: 'Lỗi' };

let aiSettingsAt = 0;
async function renderAiSettings(force) {
  const mount = $('#aiSettingsMount');
  const panel = $('#aiPanel');
  if (!mount || !panel) return;
  // The settings view is re-synced on navigation and again when data arrives: never wipe a form being edited.
  if (!force && Date.now() - aiSettingsAt < 15000 && mount.childElementCount) return;
  aiSettingsAt = Date.now();
  if (!(currentUser && currentUser.isAdmin)) { panel.classList.add('hidden'); return; }
  panel.classList.remove('hidden');
  if (!mount.childElementCount) mount.innerHTML = uiLoading();
  let d;
  try { d = await api.ai.getAi(); } catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  const u = d.usage;
  const pct = Math.min(100, (u.costUsd / Math.max(1, u.budgetUsd)) * 100);
  const tone = u.costUsd >= u.budgetUsd ? 'crit' : u.costUsd >= u.alertUsd ? 'bad' : 'ok';
  const off = d.provider === 'none';
  const missing = [off && 'chọn nhà cung cấp', !d.hasApiKey && 'nhập API key', !d.allowExternal && 'bật “Cho phép gửi dữ liệu tới Anthropic”'].filter(Boolean).join(', ');
  // off: the month's cost and the per-task table are history, folded so the setup is the first screen
  const fold = (title, html) => off ? `<details class="sp-history"><summary>${title}</summary>${html}</details>` : html;
  mount.innerHTML = `
    ${fold(`AI đang tắt — chi phí tháng này ${esc(aiUsd(u.costUsd))}`, `<div class="ai-usage">
      <div><div class="eyebrow">Chi phí tháng ${esc(u.month.slice(5))}/${esc(u.month.slice(0, 4))}</div>
        <div class="ai-usage-value">${esc(aiUsd(u.costUsd))} <span class="muted-sub sr-inline">/ hạn mức ${esc(u.budgetUsd)} USD · cảnh báo ở ${esc(u.alertUsd)} USD</span></div>
        <div class="ai-bar"><span class="ai-bar-fill tone-${tone}" style="width:${pct.toFixed(1)}%"></span><span class="ai-bar-mark" style="left:${Math.min(100, u.alertUsd * 100 / Math.max(1, u.budgetUsd)).toFixed(1)}%"></span></div></div>
      ${uiTag(d.enabled ? 'AI đang bật' : 'AI đang tắt')}
    </div>`)}
    ${!d.enabled && missing ? `<p class="criteria-status">Để bật AI còn thiếu: ${esc(missing)}; rồi bấm “Lưu cấu hình AI”.</p>` : ''}
    <div class="settings-form ai-grid form-grid-aligned">
      <label class="field"><span>Nhà cung cấp</span><select id="aiProv">${uiOption('none', 'Không dùng AI', d.provider)}${uiOption('anthropic', 'Anthropic (Claude)', d.provider)}</select></label>
      <label class="field"><span>Model</span><input id="aiModel2" maxlength="64" value="${esc(d.model)}"></label>
      <label class="field"><span>Mức suy luận</span><select id="aiEffort2">${[['low', 'Thấp'], ['medium', 'Vừa'], ['high', 'Cao']].map(([x, l]) => uiOption(x, l, d.effort)).join('')}</select></label>
      <label class="field"><span>API key</span><input type="password" id="aiKey2" autocomplete="off" aria-describedby="aiKeyH" placeholder="${d.hasApiKey ? '••••••••' : 'sk-ant-…'}"><span class="muted-sub field-help" id="aiKeyH">${d.hasApiKey ? 'Đã lưu; để trống để giữ.' : 'Chưa lưu key.'}</span></label>
      <label class="field"><span>Hạn mức tháng (USD)</span><input id="aiBudget" data-field="budgetUsd" type="number" min="1" max="10000" value="${esc(d.budgetUsd)}" aria-describedby="aiBudgetH"><span class="muted-sub field-help" id="aiBudgetH">Chạm hạn mức thì AI tạm dừng.</span></label>
      <label class="field"><span>Ngưỡng cảnh báo (USD)</span><input id="aiAlert" data-field="alertUsd" type="number" min="1" max="10000" value="${esc(d.alertUsd)}" aria-describedby="aiAlertH"><span class="muted-sub field-help" id="aiAlertH">Báo Discord và Inbox admin.</span></label>
      <label class="field"><span>Lượt gọi / người / giờ</span><input id="aiRate" type="number" min="1" max="1000" value="${esc(d.ratePerHour)}"></label>
    </div>
    <div class="ai-checks">
      <div class="feature-row"><div><div class="feature-name" id="aiAllowL">Cho phép gửi dữ liệu tới Anthropic</div><div class="feature-desc">Chỉ dữ kiện tối thiểu của từng tác vụ; không gửi mật khẩu, API key, email, file nội bộ.</div></div>
        <label class="set-check"><input type="checkbox" id="aiAllow2" ${d.allowExternal ? 'checked' : ''} aria-labelledby="aiAllowL"></label></div>
      <div class="feature-row"><div><div class="feature-name" id="aiMaskL">Che tên host, IP, VM / client backup trước khi gửi</div><div class="feature-desc">Thay bằng mã &lt;host:…&gt;, khôi phục trong kết quả.</div></div>
        <label class="set-check"><input type="checkbox" id="aiMask" ${d.maskNames ? 'checked' : ''} aria-labelledby="aiMaskL"></label></div>
      ${d.secretsKeyConfigured ? '' : `<p class="criteria-status">Chưa có khoá mã hoá riêng: API key đang mã hoá bằng khoá suy ra từ khoá phiên đăng nhập.${uiInfo('Đặt biến SECRETS_KEY rồi khởi động lại app.', 'Khoá mã hoá riêng')}</p>`}
      ${off ? '' : '<div class="sp-h">Tác vụ AI</div>'}
      ${!off && !d.enabled ? uiNote('AI đang tắt nên chưa tác vụ nào chạy; công tắc giữ lựa chọn của bạn.', 'warn') : ''}
      <details class="ai-tasks"><summary>${off ? `${d.tasks.length} tác vụ AI — chọn nhà cung cấp để bật` : `${d.tasks.filter(t => t.on).length} / ${d.tasks.length} tác vụ đang chọn`}</summary>
      ${d.tasks.map(t => `<div class="feature-row"><div><div class="feature-name" id="aiTask-${esc(t.key)}">${esc(t.label)}</div><div class="feature-desc">${esc(t.desc)}</div></div>
        <label class="set-check"><input type="checkbox" data-ai-task="${esc(t.key)}" ${t.on ? 'checked' : ''}${off ? ' disabled' : ''} aria-labelledby="aiTask-${esc(t.key)}"></label></div>`).join('')}</details>
    </div>
    <div class="sp-inline set-save"><span class="src-spacer"></span><span class="src-result" id="aiMsg" role="status"></span>
      <button class="btn btn-secondary btn-sm" type="button" id="aiTest2">Kiểm tra kết nối</button>
      <button class="btn btn-primary btn-sm" type="button" id="aiSave2">Lưu cấu hình AI</button></div>
    ${off ? '' : `<div class="sp-h">Theo tác vụ (tháng này)</div><div class="table-scroll"><table class="data-table"><thead><tr><th>Tác vụ</th><th class="num">Lượt gọi</th><th class="num">Dùng lại (cache)</th><th class="num">Bị chặn</th><th class="num">Lỗi</th><th class="num">Chi phí</th></tr></thead><tbody>
      ${Object.values(u.byTask).map(t => `<tr><td>${esc(t.label)}</td><td class="num">${esc(t.calls)}</td><td class="num">${esc(t.cached)}</td><td class="num">${esc(t.blocked)}</td><td class="num">${esc(t.errors)}</td><td class="num">${esc(aiUsd(t.costUsd))}</td></tr>`).join('')}
    </tbody></table></div>`}
    ${off && !u.recent.length ? '' : `<details class="sp-history"><summary>30 lượt gần nhất</summary>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Lúc</th><th>Tác vụ</th><th>Người</th><th>Kết quả</th><th>Model</th><th class="num">Token vào / ra</th><th class="num">Chi phí</th><th>Ghi chú</th></tr></thead><tbody>
      ${u.recent.map(r => `<tr><td>${esc(spTimeSafe(r.at))}</td><td>${esc((d.tasks.find(t => t.key === r.task) || { label: r.task }).label)}</td><td>${esc(r.user || '—')}</td>
        <td>${uiTag(AI_RUN[r.status] || r.status)}</td><td>${esc(r.model || '—')}</td>
        <td class="num">${esc(r.inputTokens ?? '—')} / ${esc(r.outputTokens ?? '—')}</td><td class="num">${esc(aiUsd(r.costUsd))}</td><td class="wrap">${esc(r.message || '')}</td></tr>`).join('') || `<tr><td colspan="8">${uiEmpty('Chưa có lượt gọi AI.')}</td></tr>`}
      </tbody></table></div></details>`}`;
  setIdleSave($('#aiSave2'));
  $('#aiProv').onchange = (e) => $$('[data-ai-task]').forEach(c => { c.disabled = e.target.value === 'none'; });
  const msg = (t, ok) => uiSetStatus('#aiMsg', t, ok ? 'ok' : 'error', { saved: false });
  $('#aiSave2').onclick = async (e) => {
    if (!uiFormValid(mount)) return;
    if (Number($('#aiAlert').value) > Number($('#aiBudget').value)) { uiFieldError(mount, { field: 'alertUsd', message: 'Ngưỡng cảnh báo phải nhỏ hơn hoặc bằng hạn mức tháng.' }); return; }
    const b = e.currentTarget; b.disabled = true;
    const tasks = {};
    $$('[data-ai-task]').forEach(c => { tasks[c.dataset.aiTask] = c.checked; });
    try {
      await api.ai.putAi({ body: { provider: $('#aiProv').value, model: $('#aiModel2').value, effort: $('#aiEffort2').value,
        apiKey: $('#aiKey2').value, allowExternal: $('#aiAllow2').checked, maskNames: $('#aiMask').checked,
        budgetUsd: Number($('#aiBudget').value), alertUsd: Number($('#aiAlert').value), ratePerHour: Number($('#aiRate').value), tasks } });
      aiStatusCache = null;
      await renderAiSettings(true); uiSetStatus('#aiMsg', 'Đã lưu cấu hình AI.', 'ok');
    } catch (err) { msg(err.message); b.disabled = false; }
  };
  $('#aiTest2').onclick = async (e) => {
    const b = e.currentTarget; b.disabled = true;
    try { const r = await api.ai.testAi(); msg(r.message, r.ok); } catch (err) { msg(err.message); }
    finally { b.disabled = false; uiRefocus(b); }
  };
}

/* ---------------------------------------------------------------- Trang chủ: bản tin AI */
async function homeAiBrief(btn) {
  const out = $('#homeAiBrief');
  if (!out) return;
  btn.disabled = true;
  out.innerHTML = uiNote('AI đang tóm tắt…');
  try {
    const s = await api.ai.homeBrief();
    out.innerHTML = `<div class="home-ai">
      <div class="home-brief-head"><span class="eyebrow">Bản tin AI${s.cached ? ' · dùng lại' : ''}</span><span class="muted-sub sr-inline">AI soạn từ Inbox của bạn — đối chiếu trước khi quyết định</span></div>
      <p class="home-brief-text">${esc(s.headline)}</p>
      ${s.points.length ? `<ul class="home-list">${s.points.map(p => `<li class="home-item"><div class="home-item-main">${uiLevelPill(p.level)} ${esc(p.text)}</div></li>`).join('')}</ul>` : ''}
      ${s.decisions.length ? `<div class="sp-h">Việc nên làm</div><ol class="home-ai-dec">${s.decisions.map(x => `<li>${esc(x)}</li>`).join('')}</ol>` : ''}</div>`;
  } catch (err) { out.innerHTML = `${uiError(err.message)}`; }
  finally { btn.disabled = false; }
}

/* ---------------------------------------------------------------- Tổng kết PDF bằng AI (Trung tâm báo cáo) */
function reportAiOn() {
  return uiPref('reportAi', false) === true;
}
(function bindReportAiToggle() {
  const cb = $('#rptAi');
  if (!cb) return;
  cb.checked = reportAiOn();
  cb.addEventListener('change', () => uiSetPref('reportAi', cb.checked));
}());
