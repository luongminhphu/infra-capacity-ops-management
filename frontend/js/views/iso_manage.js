/* =========================================================
   Tài sản & Tuân thủ → ISO 27001 → Tài liệu (#/iso/documents; nhóm quyền "iso", sửa cần Thao tác).
   ICO giữ mã, phiên bản, ngày rà soát và link; bản gốc nằm trên SharePoint.
   ========================================================= */
const isoDoc = { data: null, q: '', kind: '', view: 'all' };
const ISO_DOC_SOON = 30;

/* How far a due date is: 4-level pill when late or near, '' when far. Same thresholds as the Inbox. */
const isoDue = (n) => (n === null || n > ISO_DOC_SOON ? '' : uiPill(n < 0 ? 'crit' : n <= 7 ? 'bad' : 'warn', n < 0 ? `quá ${uiNumber(-n)} ngày` : n ? `còn ${uiNumber(n)} ngày` : 'hôm nay'));
const isoControlLinks = (codes) => codes.map(c => (navItemVisible('iso-controls') ? `<a class="inline-link" href="${esc(`#/iso/controls?${new URLSearchParams({ id: c })}`)}">${esc(c)}</a>` : esc(c))).join(', ');
const isoOriginal = (d, text) => (d.link ? `<a class="inline-link" href="${esc(d.link)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>` : '');

async function isoDocuments(mount) {
  isoDocBind(mount);
  const p = uiHashParams();
  if (p.has('q')) { isoDoc.q = p.get('q'); isoDoc.view = 'all'; isoDoc.kind = ''; }
  if (!isoDoc.data) mount.innerHTML = uiLoading();
  try { isoDoc.data = await api.iso.listDocuments(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (isoState.sub === 'documents') isoDocRender(mount);
}

function isoDocVerdict(d) {
  const s = d.summary, late = d.documents.filter(x => x.daysLeft !== null && x.daysLeft < 0), all = d.controls.length;
  const name = (x) => [x.code, x.title].filter(Boolean).join(' ');
  if (!s.total) return uiVerdict('info', 'Danh mục tài liệu', 'Chưa có tài liệu nào trong danh mục.', ['Nhập từ Excel hoặc thêm từng tài liệu; bản gốc vẫn để trên SharePoint'], 'Kết luận tài liệu');
  const points = [s.soon && `${uiNumber(s.soon)} tài liệu đến hạn rà soát trong ${ISO_DOC_SOON} ngày`, s.draft && `${uiNumber(s.draft)} bản nháp chưa duyệt`,
    d.uncovered.length && `${uiNumber(d.uncovered.length)} / ${uiNumber(all)} biện pháp chưa gắn tài liệu đang áp dụng`].filter(Boolean);
  return uiVerdict(late.length ? 'crit' : s.soon ? 'warn' : s.active ? 'ok' : 'info', 'Danh mục tài liệu',
    late.length === 1 ? `${name(late[0])} quá hạn rà soát ${uiNumber(-late[0].daysLeft)} ngày.` : late.length ? `${uiNumber(late.length)} tài liệu quá hạn rà soát, lâu nhất là ${name(late[0])}.`
      : s.active ? 'Không có tài liệu nào quá hạn rà soát.' : 'Chưa có tài liệu nào đang áp dụng.', points, 'Kết luận tài liệu');
}

const ISO_DOC_VIEWS = { all: ['Tất cả', () => true], late: ['Quá hạn', (d) => d.daysLeft !== null && d.daysLeft < 0],
  soon: [`${ISO_DOC_SOON} ngày tới`, (d) => d.daysLeft !== null && d.daysLeft >= 0 && d.daysLeft <= ISO_DOC_SOON], draft: ['Nháp', (d) => d.status === 'draft'] };

function isoDocRender(mount) {
  const d = isoDoc.data, edit = uiCanEdit('iso'), q = isoDoc.q.trim().toLowerCase();
  const hit = d.documents.filter(x => (!isoDoc.kind || x.kind === isoDoc.kind) && (!q || [x.code, x.title, x.owner, x.approver, ...x.controls].filter(Boolean).join(' ').toLowerCase().includes(q)));
  const rows = hit.filter(ISO_DOC_VIEWS[isoDoc.view][1]);
  const row = (x) => `<tr><td><b class="mono">${esc(x.code || 'Chưa có mã')}</b></td>
    <td data-label="Tài liệu"><span>${isoOriginal(x, x.title) || esc(x.title)}<span class="muted-sub">${esc(x.kindLabel)}${x.link ? '' : ' · chưa có link bản gốc'}</span></span></td>
    <td data-label="Phiên bản"><span>${esc(x.version)}<span class="muted-sub">${x.approvedOn ? `duyệt ${uiDate(x.approvedOn)}` : 'chưa duyệt'}</span></span></td><td data-label="Phụ trách">${esc(x.owner || '—')}</td>
    <td data-label="Rà soát lại"><span>${[x.reviewOn ? uiDate(x.reviewOn) : '—', isoDue(x.daysLeft)].filter(Boolean).join('<br>')}</span></td><td data-label="Biện pháp"><span>${isoControlLinks(x.controls) || '—'}</span></td>
    <td data-label="Trạng thái">${uiTag(x.statusLabel)}</td>${edit ? `<td class="stack-actions"><button class="btn btn-secondary btn-sm" type="button" data-iso-doc="${x.id}" aria-label="${esc(`Sửa ${x.code || x.title}`)}">Sửa</button></td>` : ''}</tr>`;
  const views = uiViews('data-iso-doc-view', isoDoc.view, Object.entries(ISO_DOC_VIEWS).map(([k, [l, test]]) => [k, `${l} ${uiNumber(hit.filter(test).length)}`]), 'Tài liệu');
  const actions = `${edit ? '<button class="btn btn-primary btn-sm" type="button" data-iso-doc="new"><i data-lucide="plus"></i>Thêm tài liệu</button><button class="btn btn-secondary btn-sm" type="button" data-iso-doc-import><i data-lucide="upload"></i>Nhập từ Excel</button>' : ''}
    <button class="btn btn-secondary btn-sm" type="button" data-iso-doc-export><i data-lucide="download"></i>Xuất Excel</button>`;
  const reports = d.reports.map(r => `<tr><td><b class="mono">${esc(r.code || 'Chưa có mã')}</b></td><td data-label="Mẫu báo cáo">${esc(r.title)}</td><td data-label="Phiên bản">${esc(r.version)}</td></tr>`).join('');
  mount.innerHTML = uiListPage({ verdict: isoDocVerdict(d), title: 'Danh mục tài liệu', sub: 'Bản gốc nằm trên SharePoint. ICO giữ mã, phiên bản, người duyệt, ngày rà soát lại và link.', actions,
    bar: uiListBar({ qAttr: 'id="isoDocQ" data-iso-doc-q', q: isoDoc.q, placeholder: 'Mã, tên, người, biện pháp',
      extra: `${uiSelectField('isoDocKind', 'Loại', uiOption('', 'Mọi loại', isoDoc.kind) + Object.entries(d.kinds).map(([k, l]) => uiOption(k, l, isoDoc.kind)).join(''))}${views}` }),
    split: rows.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Danh mục tài liệu"><table class="data-table table-stack"><thead><tr><th>Mã</th><th>Tài liệu</th><th>Phiên bản</th><th>Phụ trách</th><th>Rà soát lại</th><th>Biện pháp</th><th>Trạng thái</th>${edit ? '<th><span class="sr-only">Thao tác</span></th>' : ''}</tr></thead>
      <tbody>${rows.map(row).join('')}</tbody></table></div>` : d.documents.length ? uiNoMatch(d.documents.length, 'data-iso-doc-clear', 'tài liệu') : uiEmpty('Chưa có tài liệu nào.') })
    + `<section class="panel"><details class="ui-fold"><summary>Mẫu báo cáo do ICO sinh (${uiNumber(d.reports.length)})</summary><div class="ui-fold-body"><p class="panel-sub">Mã, phiên bản và mức phân loại của các mẫu này do admin sửa ở Cài đặt → Thương hiệu.</p>
      <div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>Mã</th><th>Mẫu báo cáo</th><th>Phiên bản</th></tr></thead><tbody>${reports}</tbody></table></div></div></details></section>`;
  refreshIcons();
}

/* Add (doc = null) or edit one document. */
function isoDocForm(mount, doc) {
  const d = isoDoc.data, x = doc || { kind: 'QT', status: 'draft', version: '0.1', controls: [] }, box = (name, label, attrs = '') => `<label class="field"><span>${label}</span><input name="${name}" value="${esc(x[name] || '')}" ${attrs}></label>`;
  const pick = (name, label, map) => `<label class="field"><span>${label}</span><select name="${name}">${Object.entries(map).map(([k, l]) => uiOption(k, l, x[name])).join('')}</select></label>`;
  uiPanelDialog(doc ? `Sửa ${esc(x.code || 'tài liệu')}` : 'Thêm tài liệu', `<form id="isoDocForm" novalidate><div class="form-grid-aligned sp-form-2">
      ${box('title', 'Tên tài liệu', 'maxlength="255" required')}${box('code', 'Mã tài liệu', 'maxlength="40" placeholder="Để trống nếu chưa cấp mã"')}
      ${pick('kind', 'Loại', d.kinds)}${box('version', 'Phiên bản', 'maxlength="16" placeholder="VD: 1.0"')}
      ${box('owner', 'Phụ trách', 'maxlength="120"')}${box('approver', 'Người duyệt', 'maxlength="120"')}
      <label class="field"><span>Ngày duyệt</span><input data-date id="isoDocOn" data-field="approvedOn" value="${esc(x.approvedOn || '')}" max="${uiTodayVn()}"></label>
      <label class="field"><span>Rà soát lại</span><input data-date id="isoDocNext" data-field="reviewOn" value="${esc(x.reviewOn || '')}"></label>
      ${pick('status', 'Trạng thái', d.statuses)}${box('link', 'Link bản gốc', 'type="url" maxlength="1000" placeholder="https://… trên SharePoint"')}
    </div>
    <fieldset class="iso-pick"><legend>Biện pháp áp dụng</legend>${d.controls.map(c => `<label class="infra-check"><input type="checkbox" name="controls" value="${esc(c.code)}"${x.controls.includes(c.code) ? ' checked' : ''}> <span>${esc(c.code)} ${esc(c.title)}</span></label>`).join('')}</fieldset></form>`,
  `${doc ? '<button class="btn btn-secondary btn-danger btn-sm" type="button" data-iso-doc-del>Xoá</button>' : ''}<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="isoDocForm">Lưu</button>`);
  const form = $('#isoDocForm'), dlg = $('#spDialog');
  const send = async (btn, run, text) => {
    btn.disabled = true;
    try { isoDoc.data = await run(); dlg.close(); isoDocRender(mount); uiToast(text); }
    catch (err) { if (!uiFieldError(form, err)) uiSetStatus('#spDialogMsg', err.message, 'error'); } finally { btn.disabled = false; }
  };
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    if (!uiFormValid(form)) return;
    const f = new FormData(form), body = { ...Object.fromEntries(['title', 'code', 'kind', 'version', 'owner', 'approver', 'status', 'link'].map(k => [k, f.get(k)])),
      controls: f.getAll('controls'), approvedOn: $('#isoDocOn').value || null, reviewOn: $('#isoDocNext').value || null };
    send(dlg.querySelector('[type="submit"]'), () => (doc ? api.iso.updateDocument(doc.id, { body }) : api.iso.addDocument({ body })), doc ? 'Đã lưu tài liệu.' : 'Đã thêm tài liệu.');
  });
  dlg.querySelector('[data-iso-doc-del]')?.addEventListener('click', async (e) => {
    if (await uiConfirm(`Xoá ${x.code || x.title} khỏi danh mục? Bản gốc trên SharePoint không bị xoá. Tài liệu không dùng nữa nên chuyển sang Hết hiệu lực để còn lịch sử.`, { okLabel: 'Xoá' }))
      send(e.target, () => api.iso.deleteDocument(doc.id), 'Đã xoá khỏi danh mục.');
  });
}

function isoDocImport(mount) {
  let file = null;
  uiPanelDialog('Nhập danh mục tài liệu từ Excel', `<p class="muted-sub">Dùng file của nút <b>Xuất Excel</b> làm mẫu: sửa dòng cũ, thêm dòng mới rồi nhập lại. Tài liệu không có trong file giữ nguyên.</p>
    ${uiDropzone('isoDocFile', 'Chọn file .xlsx', 'Tối đa 10 MB', '.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}<div id="isoDocPlan"></div>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="isoDocGo" disabled>Nhập</button>`);
  const msg = $('#spDialogMsg'), go = $('#isoDocGo'), send = (fn) => { const fd = new FormData(); fd.append('file', file); return fn({ body: fd }); };
  $('#isoDocFile').addEventListener('change', async (e) => {
    file = e.target.files[0] || null; go.disabled = true; $('#isoDocPlan').innerHTML = '';
    if (!file) return;
    uiSetStatus(msg, 'Đang đọc file…');
    try {
      const p = await send(api.iso.previewDocuments), n = p.create.length + p.update.length;
      const line = (r, text) => `<li>${r.row ? `Dòng ${uiNumber(r.row)}: ` : ''}<b>${esc([r.code, r.title].filter(Boolean).join(' '))}</b> ${esc(text)}</li>`;
      const part = (label, list, text) => (list.length ? `<details class="dc-issues"${list === p.errors ? ' open' : ''}><summary>${label} (${uiNumber(list.length)})</summary><ul>${list.map(r => line(r, text(r))).join('')}</ul></details>` : '');
      $('#isoDocPlan').innerHTML = part('Dòng lỗi', p.errors, r => r.message) + part('Thêm mới', p.create, () => '') + part('Cập nhật', p.update, r => `đổi ${r.changed.join(', ')}`);
      go.disabled = !n || p.errors.length > 0;
      uiSetStatus(msg, p.errors.length ? `${uiNumber(p.errors.length)} dòng lỗi. Sửa file rồi chọn lại, chưa ghi gì.` : n ? `Sẽ thêm ${uiNumber(p.create.length)}, cập nhật ${uiNumber(p.update.length)}, giữ nguyên ${uiNumber(p.same)}.` : 'Không có thay đổi nào.', p.errors.length ? 'error' : '');
    } catch (err) { uiSetStatus(msg, err.message, 'error'); }
  });
  go.onclick = async () => {
    go.disabled = true;
    try { isoDoc.data = await send(api.iso.importDocuments); $('#spDialog').close(); isoDocRender(mount); uiToast('Đã nhập danh mục tài liệu.'); }
    catch (err) { uiSetStatus(msg, err.message, 'error'); go.disabled = false; }
  };
}

function isoDocBind(mount) {
  if (mount.dataset.docBound) return;
  mount.dataset.docBound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-iso-doc-q]')) return;
    isoDoc.q = e.target.value;
    uiSearchRedraw(isoDoc, e.target, () => isoDocRender(mount));
  });
  mount.addEventListener('change', (e) => { if (e.target.id === 'isoDocKind') { isoDoc.kind = e.target.value; isoDocRender(mount); } });
  mount.addEventListener('click', (e) => {
    const v = e.target.closest('[data-iso-doc-view]'), row = e.target.closest('[data-iso-doc]');
    if (v) { isoDoc.view = v.dataset.isoDocView; isoDocRender(mount); }
    else if (row) isoDocForm(mount, isoDoc.data.documents.find(x => String(x.id) === row.dataset.isoDoc) || null);
    else if (e.target.closest('[data-iso-doc-clear]')) { Object.assign(isoDoc, { q: '', kind: '', view: 'all' }); isoDocRender(mount); }
    else if (e.target.closest('[data-iso-doc-import]')) isoDocImport(mount);
    else if (e.target.closest('[data-iso-doc-export]')) api.iso.documentsXlsx.download({}, 'ICO_Danh_muc_tai_lieu.xlsx').catch(err => uiToast(err.message));
  });
}
