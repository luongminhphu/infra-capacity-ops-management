/* =========================================================
   Tài sản & Tuân thủ → ISO 27001 → Tài liệu (#/iso/documents) · Lịch định kỳ (#/iso/schedule) · Khắc phục (#/iso/actions) (nhóm quyền "iso", sửa cần Thao tác).
   ICO giữ mã, phiên bản, ngày rà soát và link; bản gốc nằm trên SharePoint.
   ========================================================= */
const isoDoc = { data: null, q: '', kind: '', view: 'all' };
const ISO_DOC_SOON = 30;

/* How far a due date is: 4-level pill when late or near, '' when far. Same thresholds as the Inbox. */
const isoDue = (n) => (n === null || n > ISO_DOC_SOON ? '' : uiPill(n < 0 ? 'crit' : n <= 7 ? 'bad' : 'warn', n < 0 ? `quá ${uiNumber(-n)} ngày` : n ? `còn ${uiNumber(n)} ngày` : 'hôm nay'));
/* One person often runs the whole page: their name and a date are already in the forms. */
const isoMe = () => (currentUser ? currentUser.displayName || currentUser.username.split('@')[0] : '');
const isoControlLinks = (codes) => codes.map(c => (navItemVisible('iso-controls') ? `<a class="inline-link" href="${esc(`#/iso/controls?${new URLSearchParams({ id: c })}`)}">${esc(c)}</a>` : esc(c))).join(', ');
const isoExternal = (url, text) => (/^https:\/\/[^\s"'<>\\]+$/.test(url || '') ? `<a class="inline-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>` : '');
const isoOriginal = (d, text) => isoExternal(d.link, text);
const isoEvidence = (v) => isoExternal(v, 'link biên bản') || esc(v || '');

/* Tick list of controls inside a form (name "controls"). `all` = [{code, title}]. */
const isoControlPick = (all, on) => `<fieldset class="iso-pick"><legend>Biện pháp áp dụng</legend>${all.map(c => `<label class="infra-check"><input type="checkbox" name="controls" value="${esc(c.code)}"${on.includes(c.code) ? ' checked' : ''}> <span>${esc(c.code)} ${esc(c.title)}</span></label>`).join('')}</fieldset>`;
async function isoDocuments(mount) {
  isoDocBind(mount);
  const p = uiHashParams();
  if (p.has('q')) { isoDoc.q = p.get('q'); isoDoc.view = 'all'; isoDoc.kind = ''; }
  if (!isoDoc.data) mount.innerHTML = uiLoading();
  try { isoDoc.data = await api.iso.listDocuments(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (isoState.sub === 'documents') isoDocRender(mount);
}

function isoDocVerdict(d) {
  const s = d.summary, late = d.documents.filter(ISO_DOC_VIEWS.late[1]), all = d.controls.length;
  if (!s.total) return uiVerdict('info', 'Danh mục tài liệu', 'Chưa có tài liệu nào trong danh mục.', ['Nhập từ Excel hoặc thêm từng tài liệu; bản gốc vẫn để trên SharePoint'], 'Kết luận tài liệu');
  const points = [s.soon && `${uiNumber(s.soon)} tài liệu đến hạn rà soát trong ${ISO_DOC_SOON} ngày`, s.draft && `${uiNumber(s.draft)} bản nháp chưa duyệt`,
    d.uncovered.length && `${uiNumber(d.uncovered.length)} / ${uiNumber(all)} biện pháp chưa gắn tài liệu đang áp dụng`].filter(Boolean);
  return uiVerdict(late.length ? 'crit' : s.soon ? 'warn' : s.active ? 'ok' : 'info', 'Danh mục tài liệu',
    late.length === 1 ? `${late[0].name} quá hạn rà soát ${uiNumber(-late[0].daysLeft)} ngày.` : late.length ? `${uiNumber(late.length)} tài liệu quá hạn rà soát, lâu nhất là ${late[0].name}.`
      : s.active ? 'Không có tài liệu nào quá hạn rà soát.' : 'Chưa có tài liệu nào đang áp dụng.', points, 'Kết luận tài liệu');
}

const ISO_DOC_VIEWS = { all: ['Tất cả', () => true], late: ['Quá hạn', (d) => d.daysLeft !== null && d.daysLeft < 0],
  soon: [`${ISO_DOC_SOON} ngày tới`, (d) => d.daysLeft !== null && d.daysLeft >= 0 && d.daysLeft <= ISO_DOC_SOON], draft: ['Nháp', (d) => d.status === 'draft'] };

function isoDocRender(mount) {
  const d = isoDoc.data, edit = uiCanEdit('iso');
  const hit = d.documents.filter(x => (!isoDoc.kind || x.kind === isoDoc.kind) && uiMatchWords([x.name, x.owner, x.approver, ...x.controls].join(' '), isoDoc.q));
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
    ${isoControlPick(d.controls, x.controls)}</form>`,
  `${doc ? '<button class="btn btn-secondary btn-danger btn-sm" type="button" data-iso-doc-del>Xoá</button>' : ''}<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="isoDocForm">Lưu</button>`);
  const show = (data, text) => { isoDoc.data = data; isoDocRender(mount); uiToast(text); };
  uiDialogSubmit('#isoDocForm', (f) => ({ ...Object.fromEntries(['title', 'code', 'kind', 'version', 'owner', 'approver', 'status', 'link'].map(k => [k, f.get(k)])),
    controls: f.getAll('controls'), approvedOn: $('#isoDocOn').value || null, reviewOn: $('#isoDocNext').value || null }),
  async (body) => show(await (doc ? api.iso.updateDocument(doc.id, { body }) : api.iso.addDocument({ body })), doc ? 'Đã lưu tài liệu.' : 'Đã thêm tài liệu.'));
  $('#spDialog [data-iso-doc-del]')?.addEventListener('click', async (e) => {
    if (await uiConfirm(`Xoá ${x.code || x.title} khỏi danh mục? Bản gốc trên SharePoint không bị xoá. Tài liệu không dùng nữa nên chuyển sang Hết hiệu lực để còn lịch sử.`, { okLabel: 'Xoá' }))
      uiDialogRun(e.target, async () => show(await api.iso.deleteDocument(doc.id), 'Đã xoá khỏi danh mục.'));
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
  go.onclick = () => uiDialogRun(go, async () => { isoDoc.data = await send(api.iso.importDocuments); isoDocRender(mount); uiToast('Đã nhập danh mục tài liệu.'); });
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

/* ---------------------------------------------------------------- Lịch định kỳ (#/iso/schedule) */
const isoSch = { data: null, q: '', view: 'all' };
/* Suggestions of the add form: [title, controls, months]. Nothing is added by itself. */
const ISO_TASK_IDEAS = [['Rà soát tài khoản và quyền trong ICO', ['A.5.15', 'A.5.18'], 6], ['Đánh giá nhà cung cấp', ['A.5.22'], 12], ['Kiểm kê thiết bị Data Center', ['A.5.9', 'A.7.14'], 12],
  ['Bảo trì UPS và điều hoà phòng máy', ['A.7.11', 'A.7.13'], 6], ['Khôi phục thử một bản backup', ['A.8.13'], 3],
  ['Rà tài khoản đặc quyền trên storage, backup và iDRAC', ['A.8.2'], 6], ['Kiểm tra log đã về máy chủ syslog', ['A.8.15'], 3], ['Xuất và lưu gói bằng chứng ISO 27001', ['A.5.28'], 3]];
const isoSchLate = (t) => t.active && t.late, isoSchSoon = (t) => t.active && !t.late && t.daysLeft !== null && t.daysLeft <= ISO_DOC_SOON;
const ISO_SCH_VIEWS = { all: ['Đang theo dõi', (t) => t.active], late: ['Quá hạn', isoSchLate], soon: [`${ISO_DOC_SOON} ngày tới`, isoSchSoon], off: ['Ngừng', (t) => !t.active] };
const isoSchPill = (t) => (!t.active ? uiTag('Ngừng theo dõi') : t.never ? uiPill('crit', 'VƯỢT NGƯỠNG', t.never) : isoDue(t.daysLeft));

async function isoSchedule(mount) {
  isoSchBind(mount);
  const p = uiHashParams();
  if (p.has('q')) { isoSch.q = p.get('q'); isoSch.view = 'all'; }
  if (!isoSch.data) mount.innerHTML = uiLoading();
  try { isoSch.data = await api.iso.listSchedule(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (isoState.sub === 'schedule') isoSchRender(mount);
}

function isoSchVerdict(d) {
  const late = d.tasks.filter(isoSchLate), s = d.summary, first = late[0];
  const lead = late.length > 1 ? `${uiNumber(late.length)} việc quá hạn, lâu nhất là ${first.title}.` : first ? `${first.title}: ${first.never ? first.never.toLowerCase().replace(/^có /, 'còn ') : `quá hạn ${uiNumber(-first.daysLeft)} ngày`}.` : 'Không có việc nào quá hạn.';
  return uiVerdict(first ? 'crit' : s.soon ? 'warn' : 'ok', 'Lịch định kỳ', lead, [s.soon && `${uiNumber(s.soon)} việc đến hạn trong ${ISO_DOC_SOON} ngày`,
    'Việc đã có số liệu trong ICO thì ICO tự tính lần gần nhất; việc còn lại người làm ghi ngày và số biên bản', d.hidden && `${uiNumber(d.hidden)} việc không hiện vì chức năng đang tắt hoặc bạn chưa có quyền xem`].filter(Boolean), 'Kết luận lịch');
}

function isoSchRender(mount) {
  const d = isoSch.data, edit = uiCanEdit('iso');
  const hit = d.tasks.filter(t => uiMatchWords([t.title, t.owner, ...t.controls].join(' '), isoSch.q)), rows = hit.filter(ISO_SCH_VIEWS[isoSch.view][1]);
  const act = (t) => (t.auto ? (navItemVisible(t.page) ? `<button class="btn btn-secondary btn-sm" type="button" data-nav-link="${esc(t.page)}" aria-label="${esc(`Mở trang ${pageName(t.page)}`)}">Mở trang</button>` : '')
    : `${edit && t.active ? `<button class="btn btn-secondary btn-sm" type="button" data-iso-done="${t.id}" aria-label="${esc(`Ghi hoàn thành ${t.title}`)}">Ghi hoàn thành</button>` : ''}<button class="btn btn-ghost btn-sm" type="button" data-iso-task="${t.id}" aria-label="${esc(`Chi tiết ${t.title}`)}">Chi tiết</button>`);
  const row = (t) => `<tr><td><b>${esc(t.title)}</b><span class="muted-sub">${esc(t.auto ? `ICO tự ghi · ${t.detail}` : ['Người làm ghi', t.owner].filter(Boolean).join(' · '))}</span></td>
    <td data-label="Biện pháp"><span>${isoControlLinks(t.controls) || '—'}</span></td><td data-label="Chu kỳ">${esc(t.cycle)}</td><td data-label="Lần gần nhất">${t.lastOn ? uiDate(t.lastOn) : 'Chưa có'}</td>
    <td data-label="Hạn"><span>${[t.due ? uiDate(t.due) : '—', isoSchPill(t)].filter(Boolean).join('<br>')}</span></td><td class="stack-actions">${act(t)}</td></tr>`;
  const views = uiViews('data-iso-sch-view', isoSch.view, Object.entries(ISO_SCH_VIEWS).map(([k, [l, test]]) => [k, `${l} ${uiNumber(hit.filter(test).length)}`]), 'Việc định kỳ');
  mount.innerHTML = uiListPage({ verdict: isoSchVerdict(d), title: 'Việc định kỳ', sub: 'Mỗi việc có chu kỳ, lần làm gần nhất và hạn kế tiếp. Inbox nhắc từ 30 ngày trước hạn.',
    actions: `${edit ? '<button class="btn btn-primary btn-sm" type="button" data-iso-task="new"><i data-lucide="plus"></i>Thêm việc</button>' : ''}<button class="btn btn-secondary btn-sm" type="button" data-iso-sch-export><i data-lucide="download"></i>Xuất Excel</button>`,
    bar: uiListBar({ qAttr: 'id="isoSchQ" data-iso-sch-q', q: isoSch.q, placeholder: 'Tên việc, người, biện pháp', extra: views }),
    split: rows.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Việc định kỳ"><table class="data-table table-stack"><thead><tr><th>Việc</th><th>Biện pháp</th><th>Chu kỳ</th><th>Lần gần nhất</th><th>Hạn</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody>${rows.map(row).join('')}</tbody></table></div>` : uiNoMatch(d.tasks.length, 'data-iso-sch-clear', 'việc') });
  refreshIcons();
}

const isoSchDone = (mount, data, text) => { isoSch.data = data; isoSchRender(mount); uiToast(text); };

function isoTaskForm(mount, task) {
  const t = task || { title: '', owner: isoMe(), everyMonths: 12, controls: [], active: true }, edit = uiCanEdit('iso'), all = isoSch.data.controls;
  const log = (task && task.log.length) ? `<h3 class="iso-h">Lần đã làm</h3><ul class="iso-log">${task.log.map(l => `<li><b>${uiDate(l.on)}</b> ${esc(l.by)} · ${isoEvidence(l.evidence)}${l.note ? ` · ${esc(l.note)}` : ''}
      ${l.cancelled ? `<span class="muted-sub">Đã huỷ: ${esc(l.cancelled.reason)} (${esc(l.cancelled.by)})</span>` : edit ? `<button class="btn btn-ghost btn-sm" type="button" data-iso-undo="${l.id}" aria-label="Huỷ lần ghi ngày ${uiDate(l.on)}">Huỷ lần này</button>` : ''}</li>`).join('')}</ul>` : '';
  uiPanelDialog(task ? esc(task.title) : 'Thêm việc định kỳ', `${task || !edit ? '' : `<label class="field"><span>Gợi ý</span><select id="isoIdea">${uiOption('', 'Tự nhập', '')}${ISO_TASK_IDEAS.map((x, i) => uiOption(String(i), x[0], '')).join('')}</select></label>`}
    <form id="isoTaskForm" novalidate><fieldset class="iso-plain"${edit ? '' : ' disabled'}><div class="form-grid-aligned sp-form-2">
      <label class="field"><span>Tên việc</span><input name="title" maxlength="255" required value="${esc(t.title)}"></label><label class="field"><span>Phụ trách</span><input name="owner" maxlength="120" value="${esc(t.owner || '')}"></label>
      <label class="field"><span>Chu kỳ (tháng)</span><input name="everyMonths" type="number" min="1" max="60" required value="${t.everyMonths}"></label>
      <label class="field"><span title="Tính tới khi có lần hoàn thành đầu tiên">Hạn đầu tiên</span><input data-date id="isoTaskDue" data-field="firstDue" value="${esc(t.firstDue || '')}"></label></div>
      <label class="field"><span>Ghi chú</span><textarea name="note" rows="2" maxlength="1000">${esc(t.note || '')}</textarea></label>
      ${isoControlPick(all, t.controls)}
      ${task ? `<label class="infra-check"><input type="checkbox" name="active"${t.active ? ' checked' : ''}> Đang theo dõi</label>` : ''}</fieldset></form>${log}`,
  edit ? `${task && !task.log.length ? '<button class="btn btn-secondary btn-danger btn-sm" type="button" data-iso-task-del>Xoá</button>' : ''}<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="isoTaskForm">Lưu</button>`
    : '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
  const dlg = $('#spDialog'), form = $('#isoTaskForm');
  $('#isoIdea')?.addEventListener('change', (e) => {
    const x = ISO_TASK_IDEAS[e.target.value];
    if (!x) return;
    form.elements.title.value = x[0]; form.elements.everyMonths.value = x[2];
    form.querySelectorAll('[name="controls"]').forEach(c => { c.checked = x[1].includes(c.value); });
  });
  uiDialogSubmit('#isoTaskForm', (f) => ({ title: f.get('title'), owner: f.get('owner'), note: f.get('note'), everyMonths: f.get('everyMonths'), firstDue: $('#isoTaskDue').value || null, controls: f.getAll('controls'), active: !task || f.has('active') }),
    async (body) => isoSchDone(mount, await (task ? api.iso.updateTask(task.id, { body }) : api.iso.addTask({ body })), task ? 'Đã lưu việc.' : 'Đã thêm việc.'));
  dlg.querySelector('[data-iso-task-del]')?.addEventListener('click', async (e) => { if (await uiConfirm(`Xoá việc “${task.title}” khỏi lịch?`, { okLabel: 'Xoá' })) uiDialogRun(e.target, async () => isoSchDone(mount, await api.iso.deleteTask(task.id), 'Đã xoá việc.')); });
  dlg.querySelectorAll('[data-iso-undo]').forEach(b => b.addEventListener('click', async () => {
    const reason = await uiPrompt('Lý do huỷ lần ghi này? Dòng cũ vẫn được giữ cho kiểm toán.', '', { okLabel: 'Huỷ lần ghi', required: 'Cần lý do huỷ.' });
    if (reason) uiDialogRun(b, async () => isoSchDone(mount, await api.iso.cancelTaskLog(b.dataset.isoUndo, { body: { reason } }), 'Đã huỷ lần ghi.'));
  }));
}

function isoDoneForm(mount, task) {
  uiPanelDialog(`Ghi hoàn thành: ${esc(task.title)}`, `<form id="isoDoneForm" novalidate><div class="form-grid-aligned sp-form-2">
      <label class="field"><span>Ngày làm</span><input data-date id="isoDoneOn" data-field="on" value="${uiTodayVn()}" max="${uiTodayVn()}"></label><label class="field"><span>Người làm</span><input name="by" maxlength="120" required value="${esc(task.owner || isoMe())}"></label>
      <label class="field"><span>Biên bản</span><input name="evidence" maxlength="1000" required placeholder="Số biên bản hoặc link SharePoint"></label><label class="field"><span>Ghi chú</span><input name="note" maxlength="1000"></label></div></form>
    <p class="muted-sub">Hạn kế tiếp = ngày làm + ${uiNumber(task.everyMonths)} tháng.</p>`,
  '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="isoDoneForm">Ghi hoàn thành</button>');
  uiDialogSubmit('#isoDoneForm', (f) => ({ ...Object.fromEntries(f), on: $('#isoDoneOn').value }), async (body) => isoSchDone(mount, await api.iso.completeTask(task.id, { body }), 'Đã ghi hoàn thành.'));
}

function isoSchBind(mount) {
  if (mount.dataset.schBound) return;
  mount.dataset.schBound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-iso-sch-q]')) return;
    isoSch.q = e.target.value;
    uiSearchRedraw(isoSch, e.target, () => isoSchRender(mount));
  });
  mount.addEventListener('click', (e) => {
    const v = e.target.closest('[data-iso-sch-view]'), t = e.target.closest('[data-iso-task]'), d = e.target.closest('[data-iso-done]');
    const find = (id) => isoSch.data.tasks.find(x => String(x.id) === id) || null;
    if (v) { isoSch.view = v.dataset.isoSchView; isoSchRender(mount); }
    else if (t) isoTaskForm(mount, find(t.dataset.isoTask));
    else if (d) isoDoneForm(mount, find(d.dataset.isoDone));
    else if (e.target.closest('[data-iso-sch-clear]')) { Object.assign(isoSch, { q: '', view: 'all' }); isoSchRender(mount); }
    else if (e.target.closest('[data-iso-sch-export]')) api.iso.scheduleXlsx.download({}, 'ICO_Lich_dinh_ky.xlsx').catch(err => uiToast(err.message));
  });
}

/* ---------------------------------------------------------------- Khắc phục (#/iso/actions) */
const isoAct = { data: null, q: '', view: 'open', sel: '' };
const ISO_ACT_VIEWS = { open: ['Đang mở', (a) => a.status === 'open'], late: ['Quá hạn', (a) => a.status === 'open' && a.daysLeft < 0], done: ['Chờ kiểm tra', (a) => a.status === 'done'],
  verified: ['Đã đóng', (a) => a.status === 'verified' || a.status === 'self'], all: ['Tất cả', () => true] };
const isoActLive = (a) => a.status === 'open' || a.status === 'done';      // not closed yet
const isoActFind = (id) => isoAct.data.actions.find(a => String(a.id) === String(id)) || null;

async function isoActions(mount) {
  isoActBind(mount);
  const deep = uiHashParams().get('id') || '';
  if (deep) Object.assign(isoAct, { sel: deep, q: '', view: 'all' });
  if (!isoAct.data) mount.innerHTML = uiLoading();
  try { isoAct.data = await api.iso.listActions(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  if (isoState.sub !== 'actions') return;
  isoActRender(mount, !!deep);
  const from = uiHashParams();
  if (from.get('new') && uiCanEdit('iso')) { uiSetHashParams({ new: '', title: '', source: '', controls: '', incident: '' }); isoActForm(mount, null, { title: from.get('title') || '', source: from.get('source') || '', controls: (from.get('controls') || '').split(',').filter(Boolean), incidentId: from.get('incident') || '' }); }
}

function isoActVerdict(d) {
  const s = d.summary, late = d.actions.filter(ISO_ACT_VIEWS.late[1]);
  const lead = late.length === 1 ? `${late[0].code} ${late[0].title} quá hạn ${uiNumber(-late[0].daysLeft)} ngày.` : late.length ? `${uiNumber(late.length)} điểm quá hạn, lâu nhất là ${late[0].code} ${late[0].title}.`
    : s.open ? `${uiNumber(s.open)} điểm đang mở, chưa điểm nào quá hạn.` : s.total ? 'Không còn điểm nào đang mở.' : 'Chưa ghi điểm khắc phục nào.';
  return uiVerdict(late.length ? 'crit' : s.soon ? 'warn' : s.total ? 'ok' : 'info', 'Khắc phục', lead,
    [s.soon && `${uiNumber(s.soon)} điểm đến hạn trong ${ISO_DOC_SOON} ngày`, s.done && `${uiNumber(s.done)} điểm chờ kiểm tra hiệu quả`, s.self && `${uiNumber(s.self)} điểm đã đóng do người khắc phục tự kiểm tra, chưa có người kiểm tra độc lập`].filter(Boolean), 'Kết luận khắc phục');
}

function isoActRender(mount, deep) {
  const d = isoAct.data, edit = uiCanEdit('iso');
  const hit = d.actions.filter(a => uiMatchWords([a.code, a.title, a.owner, a.source, ...a.controls].join(' '), isoAct.q)), rows = hit.filter(ISO_ACT_VIEWS[isoAct.view][1]);
  const row = (a) => `<li class="hm-row" role="option" id="iso-a-${a.id}" data-iso-act="${a.id}" aria-selected="${String(a.id) === String(isoAct.sel)}"><span class="hm-t">${esc(a.code)} ${esc(a.title)}</span>
    <span class="hm-r">${a.status === 'open' ? isoDue(a.daysLeft) : uiTag(a.statusLabel)}</span><span class="hm-m">${esc([a.owner, a.status === 'open' && `hạn ${uiDate(a.dueOn)}`, ...a.controls].filter(Boolean).join(' · '))}</span></li>`;
  const views = uiViews('data-iso-act-view', isoAct.view, Object.entries(ISO_ACT_VIEWS).map(([k, [l, test]]) => [k, `${l} ${uiNumber(hit.filter(test).length)}`]), 'Điểm khắc phục');
  mount.innerHTML = uiListPage({ verdict: isoActVerdict(d), title: 'Điểm không phù hợp và khắc phục', sub: 'Mỗi điểm có nguyên nhân gốc, cách ngăn lặp lại, hạn xử lý và lần kiểm tra hiệu quả.',
    actions: `${edit ? '<button class="btn btn-primary btn-sm" type="button" data-iso-act-new><i data-lucide="plus"></i>Ghi điểm mới</button>' : ''}<button class="btn btn-secondary btn-sm" type="button" data-iso-act-export><i data-lucide="download"></i>Xuất Excel</button>`,
    bar: uiListBar({ qAttr: 'id="isoActQ" data-iso-act-q', q: isoAct.q, placeholder: 'Mã, tên, người, biện pháp', extra: views }),
    split: rows.length ? `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Điểm khắc phục"><div class="hm-list"><ul class="hm-rows no-lv" id="isoActList" role="listbox" tabindex="0" aria-label="Điểm khắc phục">${rows.map(row).join('')}</ul></div>
      <div class="hm-detail" id="isoActDetail" aria-live="polite"></div></section>` : d.actions.length ? uiNoMatch(d.actions.length, 'data-iso-act-clear', 'điểm') : uiEmpty('Chưa ghi điểm khắc phục nào.') });
  if (rows.length) {
    if (!deep) isoAct.sel = uiListPick('#isoActList', 'isoAct', isoAct.sel);
    if (isoAct.sel) isoActSelect(isoAct.sel, !!deep);
    if (deep) uiRevealSplit(mount);
  }
  refreshIcons();
}

function isoActSelect(id, open, focus) {
  isoAct.sel = String(id);
  const pane = uiPaneOpen({ detail: '#isoActDetail', list: '#isoActList', attr: 'isoAct', key: isoAct.sel, params: { id: isoAct.sel }, open, focus, back: 'data-iso-act-back' });
  if (!pane) return;
  const { box, bar, out } = pane, a = isoActFind(id), edit = uiCanEdit('iso');
  if (!a) { box.innerHTML = bar + uiEmpty('Điểm này không còn trong danh sách.'); return; }
  const sec = (title, body, empty) => `<div class="hm-d-sec"><h4>${title}</h4>${body || `<p class="muted-sub">${empty}</p>`}</div>`, para = (t) => (t ? `<p>${esc(t)}</p>` : '');
  const btn = (act, label, kind = 'secondary') => `<button class="btn btn-${kind} btn-sm" type="button" data-iso-act-do="${act}">${label}</button>`;
  const actions = !edit ? '' : a.status === 'open' ? btn('done', 'Ghi đã khắc phục', 'primary') + btn('edit', 'Sửa, đổi hạn') : a.status === 'done' ? btn('verify', a.mine ? 'Tự kiểm tra và đóng' : 'Kiểm tra hiệu quả', 'primary') : a.status === 'self' ? (a.mine ? btn('verify', 'Mở lại vì lỗi quay lại') : btn('verify', 'Kiểm tra độc lập', 'primary')) : '';
  const sub = [`Ghi nhận ${uiDate(a.openedOn)}`, a.source && `từ ${esc(a.source)}`, a.owner && `phụ trách ${esc(a.owner)}`, `hạn ${uiDate(a.dueOn)}`].filter(Boolean).join(' · ');
  const inc = a.incidentId ? (navItemVisible('incidents') ? `<p><a class="inline-link" href="#/${PAGE_ROUTE.incidents.path}?id=${a.incidentId}">Sự cố #${a.incidentId}</a></p>` : `<p>Sự cố #${a.incidentId}</p>`) : '';
  box.innerHTML = `${bar}${out ? uiOutOfList('data-iso-act-clear') : ''}${uiDetailHead(`${esc(a.code)} ${esc(a.title)}`, sub, a.status === 'open' && isoDue(a.daysLeft) || uiTag(a.statusLabel))}${uiDetailActions(actions)}
    ${sec('Xử lý ngay', para(a.immediate), 'Chưa ghi.')}${sec('Nguyên nhân gốc', para(a.rootCause), 'Chưa ghi. Cần có trước khi ghi đã khắc phục.')}${sec('Ngăn lặp lại', para(a.prevent), 'Chưa ghi. Cần có trước khi ghi đã khắc phục.')}
    ${a.selfCheckedOn ? sec('Kiểm tra hiệu quả', `<p>Người khắc phục tự kiểm tra ngày ${uiDate(a.selfCheckedOn)}. ${a.verifiedOn ? `Người khác kiểm tra đạt ngày ${uiDate(a.verifiedOn)}.` : 'Chưa có người kiểm tra độc lập.'}</p>`) : ''}
    ${a.controls.length ? sec('Biện pháp', `<p>${isoControlLinks(a.controls)}</p>`) : ''}${inc ? sec('Sự cố liên quan', inc) : ''}
    ${sec('Các bước', `<ul class="iso-log">${a.log.map(x => `<li><b>${uiDate(x.on)}</b> ${esc(x.stepLabel)} · ${esc(x.by)}${x.note ? `: ${isoEvidence(x.note)}` : ''}</li>`).join('')}</ul>`)}`;
  refreshIcons();
}

function isoActForm(mount, action, preset) {
  const a = action || { controls: [], owner: isoMe(), dueOn: uiTodayVn(ISO_DOC_SOON), ...preset };
  const box = (name, label, attrs = '') => `<label class="field"><span>${label}</span><input name="${name}" value="${esc(a[name] || '')}" ${attrs}></label>`, area = (name, label, hint) => `<label class="field"><span>${label}</span><textarea name="${name}" rows="2" maxlength="2000" placeholder="${hint}">${esc(a[name] || '')}</textarea></label>`;
  uiPanelDialog(action ? `Sửa ${esc(a.code)}` : 'Ghi điểm khắc phục', `<form id="isoActForm" class="iso-form" novalidate>${box('title', 'Điểm không phù hợp', 'maxlength="255" required')}<div class="form-grid-aligned sp-form-2">
      ${box('source', 'Phát hiện từ', 'maxlength="255" placeholder="VD: đánh giá nội bộ quý 4"')}${box('owner', 'Phụ trách', 'maxlength="120"')}
      <label class="field"><span>Hạn xử lý</span><input data-date id="isoActDue" data-field="dueOn" value="${esc(a.dueOn || '')}"></label>${box('incidentId', 'Số sự cố', 'inputmode="numeric" maxlength="10" placeholder="Nếu phát hiện từ sự cố"')}</div>
      ${area('immediate', 'Xử lý ngay', 'Đã làm gì để chặn ảnh hưởng')}${area('rootCause', 'Nguyên nhân gốc', 'Vì sao xảy ra')}${area('prevent', 'Ngăn lặp lại', 'Thay đổi gì để không lặp lại')}
      ${isoControlPick(isoAct.data.controls, a.controls)}</form>`,
  '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="isoActForm">Lưu</button>');
  uiDialogSubmit('#isoActForm', (f) => ({ ...Object.fromEntries(['title', 'source', 'owner', 'incidentId', 'immediate', 'rootCause', 'prevent'].map(k => [k, f.get(k)])), controls: f.getAll('controls'), dueOn: $('#isoActDue').value || null }),
    async (body) => { isoAct.data = await (action ? api.iso.updateAction(action.id, { body }) : api.iso.addAction({ body })); isoActRender(mount); uiToast('Đã lưu điểm khắc phục.'); });
}

function isoActStep(mount, a, step) {
  const verify = step === 'verify', again = a.mine && a.status === 'self';      // own second look: only to reopen
  uiPanelDialog(`${verify ? 'Kiểm tra hiệu quả' : 'Ghi đã khắc phục'}: ${esc(a.code)}`, `<form id="isoActStep" class="iso-form" novalidate>${verify
    ? `<label class="field"><span>Kết quả</span><select name="ok">${again ? '' : uiOption('yes', a.status === 'self' ? 'Đạt, có người kiểm tra độc lập' : 'Đạt, đóng điểm này', '')}${uiOption('no', 'Không đạt, mở lại', '')}</select></label>` : `<label class="field"><span>Ngày khắc phục</span><input data-date id="isoActOn" data-field="on" value="${uiTodayVn()}" max="${uiTodayVn()}"></label>`}
    <label class="field"><span>${verify ? 'Đã kiểm tra thế nào' : 'Bằng chứng'}</span><textarea name="note" rows="3" maxlength="1000" required placeholder="${verify ? 'Kiểm tra gì, ngày nào, kết quả' : 'Số phiếu, biên bản hoặc link'}"></textarea></label>
    ${verify && a.mine && !again ? '<p class="muted-sub">Bạn là người đã khắc phục. ICO ghi đây là tự kiểm tra, chưa có người kiểm tra độc lập; người khác vẫn kiểm tra lại sau được.</p>' : ''}</form>`,
  `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="submit" form="isoActStep">Lưu</button>`);
  uiDialogSubmit('#isoActStep', (f) => (verify ? { ok: f.get('ok') === 'yes', note: f.get('note') } : { on: $('#isoActOn').value, note: f.get('note') }),
    async (body) => { isoAct.data = await (verify ? api.iso.verifyAction(a.id, { body }) : api.iso.completeAction(a.id, { body })); isoAct.view = 'all'; isoActRender(mount); uiToast(verify ? (body.ok ? `Đã đóng ${a.code}${a.mine ? ', ghi là tự kiểm tra' : ''}.` : `Đã mở lại ${a.code}.`) : `${a.code} chuyển sang chờ kiểm tra.`); });
}

function isoActBind(mount) {
  if (mount.dataset.actBound) return;
  mount.dataset.actBound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-iso-act-q]')) return;
    isoAct.q = e.target.value;
    uiSearchRedraw(isoAct, e.target, () => isoActRender(mount));
  });
  mount.addEventListener('click', (e) => {
    const v = e.target.closest('[data-iso-act-view]'), r = e.target.closest('[data-iso-act]'), go = e.target.closest('[data-iso-act-do]');
    if (v) { isoAct.view = v.dataset.isoActView; isoActRender(mount); }
    else if (e.target.closest('[data-iso-act-back]')) uiSheet(mount.querySelector('.hm-split'), false);
    else if (r) isoActSelect(r.dataset.isoAct, true);
    else if (go) { const a = isoActFind(isoAct.sel); if (go.dataset.isoActDo === 'edit') isoActForm(mount, a); else isoActStep(mount, a, go.dataset.isoActDo); }
    else if (e.target.closest('[data-iso-act-new]')) isoActForm(mount, null, {});
    else if (e.target.closest('[data-iso-act-clear]')) { Object.assign(isoAct, { q: '', view: 'all' }); isoActRender(mount); }
    else if (e.target.closest('[data-iso-act-export]')) api.iso.actionsXlsx.download({}, 'ICO_Khac_phuc.xlsx').catch(err => uiToast(err.message));
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#isoActList')) uiListKeys(e, 'isoAct', isoAct.sel, (k) => isoActSelect(k, false, true), () => uiFocusDetail('#isoActDetail'));
  });
}
