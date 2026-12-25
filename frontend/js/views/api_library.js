/* Hệ thống → Thư viện API (admin): every /api route from the catalog, and the JS function that calls it. */

const apiLibState = { group: '', q: '', data: null, all: false };
const API_LIB_FIRST = 100;      // ~700 rows: the first screenfuls, the rest on request (search always looks at all)
const API_ACCESS = { user: 'Người dùng', operate: 'Vai trò · Thao tác', admin: 'Quản trị', 'spend:viewer': 'Chi phí · xem', 'spend:editor': 'Chi phí · sửa', 'spend:approver': 'Chi phí · duyệt',
  'spend:admin': 'Chi phí · quản trị', owner_admin: 'Quản trị owner', owner: 'Cổng Owner', public: 'Công khai', session: 'Phiên đăng nhập' };

const apiLibFn = (x) => `api.${x.ns}.${x.jsName}`;
const apiLibParams = (x) => [...x.pathParams, ...x.queryParams.map(q => (q.required ? `${q.name}*` : q.name))];

function apiLibRows() {
  const q = apiLibState.q.trim().toLowerCase();
  const rows = apiLibState.data.items.filter(x => (!apiLibState.group || x.group === apiLibState.group)
    && (!q || [x.path, x.summary, apiLibFn(x)].some(s => String(s).toLowerCase().includes(q))));
  return applySort(rows, 'apiLib', (x, k) => ({ method: x.method, path: x.path, summary: x.summary, access: API_ACCESS[x.access] || x.access, params: apiLibParams(x).join(' '), fn: apiLibFn(x) }[k]));
}

function apiLibTable() {
  const rows = apiLibRows();
  $('#apiLibCount').textContent = `${fmtInt(rows.length)} API`;
  const shown = apiLibState.all ? rows : rows.slice(0, API_LIB_FIRST);
  $('#apiLibMore').hidden = shown.length === rows.length;
  $('#apiLibMore').textContent = `Hiện tất cả ${fmtInt(rows.length)} API`;
  $('#apiLibBody').innerHTML = shown.map(x => {
    const p = apiLibParams(x);
    return `<tr><td>${uiTag(x.method)}</td><td class="mono wrap">${esc(x.path)}</td><td class="wrap">${esc(x.summary)}</td>
      <td>${esc(API_ACCESS[x.access] || x.access)}</td><td class="mono wrap">${p.length ? esc(p.join(', ')) : '<span class="muted-sub">—</span>'}${x.body !== 'none' ? ` <span class="muted-sub">+ ${x.body === 'form' ? 'form' : 'body'}</span>` : ''}</td>
      <td class="mono wrap">${esc(apiLibFn(x))}</td></tr>`;
  }).join('') || uiEmptyRow(6, 'Không có API khớp bộ lọc.');
}

async function renderApiLibraryView() {
  const mount = $('#apiLibMount');
  if (!mount) return;
  if (!apiLibState.data) mount.innerHTML = uiLoading();
  try { apiLibState.data = await api.admin.getApiCatalog(); }
  catch (err) { mount.innerHTML = uiError(err.message); return; }
  const d = apiLibState.data;
  const th = (k, t) => `<th data-key="${k}">${t}</th>`;
  mount.innerHTML = `<section class="table-card">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Thư viện API</div>
      <p class="panel-sub">Mọi API của ICO, quyền tối thiểu và hàm JS tương ứng. Dấu * là tham số bắt buộc.</p></div>
      <div class="panel-toolbar"><select id="apiLibGroup" aria-label="Nhóm API"><option value="">Tất cả nhóm</option>${d.groups.map(g => `<option value="${esc(g.tag)}"${g.tag === apiLibState.group ? ' selected' : ''}>${esc(g.label)}</option>`).join('')}</select>
        <input type="search" id="apiLibQ" value="${esc(apiLibState.q)}" maxlength="120" placeholder="Đường dẫn, mô tả, tên hàm" aria-label="Tìm API">
        <span class="muted-sub" id="apiLibCount" role="status"></span>
        <button class="btn btn-secondary btn-sm" type="button" id="apiLibDl"><i data-lucide="download"></i>Tải openapi.json</button></div></div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="Danh sách API"><table class="data-table" id="apiLibTable">
      <caption class="sr-only">Danh sách API của ICO</caption>
      <thead><tr>${th('method', 'Method')}${th('path', 'Đường dẫn')}${th('summary', 'Mô tả')}${th('access', 'Quyền tối thiểu')}${th('params', 'Tham số')}${th('fn', 'Hàm JS')}</tr></thead>
      <tbody id="apiLibBody"></tbody></table></div>
    <button class="btn btn-ghost btn-sm" type="button" id="apiLibMore" hidden></button></section>`;
  apiLibTable();
  bindSortableHeaders('apiLibTable', 'apiLib', apiLibTable);
  highlightSortHeaders('apiLibTable', 'apiLib');
  refreshIcons();
  $('#apiLibGroup').onchange = (e) => { apiLibState.group = e.target.value; apiLibTable(); };
  $('#apiLibQ').oninput = (e) => { apiLibState.q = e.target.value; apiLibTable(); };
  $('#apiLibMore').onclick = () => { apiLibState.all = true; apiLibTable(); };
  const dl = () => api.admin.getOpenapi.download({}, 'openapi.json').catch((err) => uiFail('Chưa tải được openapi.json', err, dl));
  $('#apiLibDl').onclick = dl;
}
