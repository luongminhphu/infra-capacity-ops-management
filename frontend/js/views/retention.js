/* Cài đặt → Lưu trữ dữ liệu (admin): how long each kind of data is kept; ICO deletes what is older (retention_policy.py). */
const retState = { data: null, timer: null };

const retBytes = (n) => {
  if (n === null || n === undefined) return UI_DASH;
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0, v = Number(n);
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return `${uiNumber(v, i ? 1 : 0)} ${u[i]}`;
};

async function renderRetentionSettings() {
  const mount = $('#retentionMount');
  if (!mount) return;
  if (!uiIsAdmin()) { mount.innerHTML = uiNote('Chỉ quản trị viên xem và sửa thời gian lưu trữ dữ liệu.'); return; }
  mount.innerHTML = uiLoading();
  try { retState.data = await apiRequest('/admin/retention'); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  retRender();
}

const retWill = (it, n) => n === null || n === undefined ? UI_DASH : `${uiNumber(n)}${it.willUnit && it.willUnit !== 'dòng' ? `<span class="muted-sub">${esc(it.willUnit)}</span>` : ''}`;

function retRowHtml(it) {
  const last = it.lastPurgeAt ? `${esc(uiDateTime(it.lastPurgeAt, 'short'))}${it.lastPurgeCount ? `<span class="muted-sub">xoá ${uiNumber(it.lastPurgeCount)} dòng</span>` : ''}` : UI_DASH;
  return `<tr data-ret="${esc(it.key)}">
    <td><b>${esc(it.label)}</b>${it.isoNote ? ` ${uiTag(it.isoNote)}` : ''}${it.note ? `<span class="muted-sub">${esc(it.note)}</span>` : ''}</td>
    <td class="num" data-label="Số dòng">${uiNumber(it.rows)}</td><td class="num" data-label="Dung lượng">${retBytes(it.sizeBytes)}</td>
    <td data-label="Cũ nhất">${esc(it.oldest ? uiDateTime(it.oldest, 'date') : UI_DASH)}</td>
    <td class="num" data-label="Giữ"><input id="ret-${esc(it.key)}" class="ret-num" aria-label="Giữ ${esc(it.label)} (${esc(it.unit)})" type="number" inputmode="numeric" min="${it.min}" max="${it.max}" step="1" value="${it.value}" data-ret-input
        title="${it.min} – ${it.max} ${esc(it.unit)}${it.custom ? '' : ` · mặc định ${it.default}`}"> <span class="ret-unit">${esc(it.unit)}</span></td>
    <td class="num" data-label="Sẽ xoá ở lần dọn tới" data-ret-will>${it.disabled ? 'Không dọn' : retWill(it, it.willDelete)}</td><td data-label="Dọn gần nhất">${last}</td></tr>`;
}

function retRender() {
  const mount = $('#retentionMount'), d = retState.data;
  const groups = d.groups.map(g => `<div class="sp-h">${esc(g)}</div>
      <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-label="${esc(g)}"><table class="data-table ret-table table-stack">
        <colgroup><col class="ret-c-name"><col><col><col><col class="ret-c-keep"><col><col></colgroup>
        <thead><tr><th>Loại dữ liệu</th><th class="num">Số dòng</th><th class="num">Dung lượng</th><th>Cũ nhất</th><th class="num">Giữ</th><th class="num">Sẽ xoá ở lần dọn tới</th><th>Dọn gần nhất</th></tr></thead>
        <tbody>${d.items.filter(i => i.group === g).map(retRowHtml).join('')}</tbody></table></div>`).join('');
  mount.innerHTML = `<p class="muted-sub">Quá hạn thì ICO tự xoá, mỗi ngày một lần. Biến môi trường (SNAPSHOT_RETENTION_MONTHS …) chỉ là giá trị mặc định; giá trị đặt ở đây thắng.
      Dữ liệu đã xoá không khôi phục được. Tổng dung lượng cơ sở dữ liệu: <b>${retBytes(d.databaseBytes)}</b>.</p>
    <div class="panel-toolbar ret-toolbar">
      <button class="btn btn-primary btn-sm" type="button" id="retSave" disabled>Lưu thay đổi</button>
      <button class="btn btn-secondary btn-sm" type="button" id="retRun"><i data-lucide="trash-2"></i>Dọn ngay</button>
      <span class="src-result" id="retMsg" role="status"></span></div>
    ${groups}`;
  refreshIcons();
  mount.oninput = (e) => { if (e.target.matches('[data-ret-input]')) retChanged(e.target); };
  $('#retSave').onclick = retSave;
  $('#retRun').onclick = retRun;
}

const retItem = (input) => retState.data.items.find(x => x.key === input.closest('tr').dataset.ret);
const retDirty = () => $$('[data-ret-input]').filter(i => Number(i.value) !== retItem(i).value);

/* Show how many rows the trial value would delete (debounced; nothing is saved). */
function retChanged(input) {
  $('#retSave').disabled = !retDirty().length;
  clearTimeout(retState.timer);
  retState.timer = setTimeout(async () => {
    const it = retItem(input), v = Number(input.value), will = input.closest('tr').querySelector('[data-ret-will]');
    const bad = input.value === '' || !Number.isInteger(v) || v < it.min || v > it.max;
    input.setAttribute('aria-invalid', String(bad));
    if (bad) { will.textContent = `Từ ${uiNumber(it.min)} đến ${uiNumber(it.max)} ${it.unit}`; return; }
    try {
      const r = await apiRequest(`/admin/retention/preview?key=${encodeURIComponent(it.key)}&value=${v}`);
      if (r.willDelete === null) will.textContent = r.note; else will.innerHTML = retWill(it, r.willDelete);
    } catch (err) { will.textContent = err.message; }
  }, 400);
}

async function retSave() {
  const dirty = retDirty(), msg = '#retMsg';
  if (dirty.some(i => !Number.isInteger(Number(i.value)) || i.value === '' || Number(i.value) < retItem(i).min || Number(i.value) > retItem(i).max)) {
    uiSetStatus(msg, 'Có giá trị ngoài khoảng cho phép.', 'error'); return;
  }
  const values = {};
  dirty.forEach(i => { values[retItem(i).key] = Number(i.value); });
  const send = (confirm) => apiRequest('/admin/retention', { method: 'PUT', body: JSON.stringify({ values, confirm }) });
  try {
    try { await send(false); } catch (err) {
      if (err.status !== 409 || !await uiConfirm(`${err.message} Không khôi phục được.`, { okLabel: 'Xoá và lưu' })) throw err;
      await send(true);
    }
    await renderRetentionSettings();
    uiSetStatus(msg, 'Đã lưu. Lần dọn tới áp dụng giá trị mới.', 'ok');
  } catch (err) { uiSetStatus(msg, err.message, 'error'); }
}

async function retRun() {
  if (!await uiConfirm('Dọn ngay mọi loại dữ liệu quá hạn? Dữ liệu đã xoá không khôi phục được.', { okLabel: 'Dọn ngay' })) return;
  const btn = $('#retRun'), msg = '#retMsg';
  btn.disabled = true;
  try {
    const { runId } = await apiRequest('/admin/retention/run', { method: 'POST' });
    uiSetStatus(msg, 'Đang dọn…', '');
    for (let i = 0; i < 300; i++) {
      await new Promise(r => setTimeout(r, 2000));
      const st = await apiRequest(`/admin/retention/runs/${encodeURIComponent(runId)}`);
      if (!st.done) continue;
      const ok = st.run.status === 'ok';
      await renderRetentionSettings();
      uiSetStatus(msg, ok ? 'Đã dọn xong.' : (st.run.error || 'Không dọn được: đang chạy ở nơi khác hoặc lỗi, xem Nhật ký.'), ok ? 'ok' : 'error');
      return;
    }
    uiSetStatus(msg, 'Vẫn đang dọn; xem lại sau ít phút.', '');
  } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  btn.disabled = false;
}
