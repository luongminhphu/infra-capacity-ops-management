/* =========================================================
   Tài sản & Tuân thủ → ISO 27001 (#/iso = Việc cần làm, nhóm quyền "iso"; #/iso/controls, nhóm "audit"). Các tab ghi: iso_manage.js.
   Số liệu từ evidence/service.overview: cùng hàm với gói bằng chứng .zip, nên trang và gói không lệch nhau.
   Trạng thái (Có bằng chứng / Còn thiếu / …) là nhãn trung tính, không phải 4 mức; ICO không kết luận "đạt chuẩn".
   ========================================================= */
const isoState = { sub: 'overview', period: '', data: null, view: 'all', q: '', sel: '' };
const ISO_STATE = { error: 'Không đọc được', gap: 'Còn thiếu', have: 'Có bằng chứng', out: 'Làm ngoài ICO' };
const ISO_THEMES = [['A.5', 'Tổ chức'], ['A.7', 'Vật lý'], ['A.8', 'Công nghệ']];
/* The management loop of the standard and where ICO carries it: [clause, what must exist, page ids]. */
const ISO_LOOP = [['7.5', 'Kiểm soát tài liệu, hồ sơ', ['iso-documents']], ['8.1', 'Kiểm soát vận hành', ['iso-schedule', 'incidents', 'maintenance']], ['9.1', 'Theo dõi và đo lường', ['kpi', 'sla']], ['9.2', 'Đánh giá nội bộ', ['iso-controls', 'report-archive']],
  ['9.3', 'Xem xét của lãnh đạo', [['iso-controls', 'Báo cáo kỳ (nút Xuất báo cáo)']]], ['10.2', 'Điểm không phù hợp và khắc phục', ['iso-actions']]];

async function renderIsoView() {
  const mount = $('#isoMount');
  if (!mount) return;
  const own = { documents: isoDocuments, schedule: isoSchedule, actions: isoActions, overview: isoWork }[isoState.sub];
  if (own) { own(mount); return; }
  isoBind(mount);
  const p = uiHashParams(), deep = p.get('id') || '';
  const periods = uiIsoPeriods();
  isoState.period = [p.get('period'), isoState.period].find(v => periods.some(([k]) => k === v)) || periods[0][0];
  const how = uiListEntry(isoState, deep);
  if (ISO_STATE[p.get('view')]) isoState.view = p.get('view');
  await isoLoad(mount, how === 'deep');
  isoState.link = '';
}

async function isoLoad(mount, deep) {
  const period = isoState.period;
  if (!isoState.data || isoState.data.period !== period) mount.innerHTML = uiLoading();
  try {
    const [d, docs] = await Promise.all([api.evidence.overview({ query: { period } }), uiCan('iso') ? api.iso.listDocuments().catch(() => null) : null]);
    if (period !== isoState.period) return;      // another period was picked while this one was loading
    Object.assign(isoState, { data: d, docs: docs && docs.documents });
    if (isoState.sub === 'controls') isoRender(mount, deep);
  } catch (err) { if (period === isoState.period && isoState.sub === 'controls') mount.innerHTML = uiError(err.message); }
}

function isoRender(mount, deep) {
  isoControls(mount, deep);
  refreshIcons();
}

const isoPeriodField = () => `<label class="field"><span>Kỳ</span><select data-iso-period>${uiIsoPeriods().map(([v, l]) => uiOption(v, l, isoState.period)).join('')}</select></label>`;
const isoExportMenu = () => uiMoreMenu([{ label: 'Gói bằng chứng (.zip)', attr: 'data-iso-export="zip"' }, { label: 'PDF tổng hợp', attr: 'data-iso-export="pdf"' }, { label: 'Báo cáo kỳ cho lãnh đạo (PDF)', attr: 'data-iso-export="report"' }], 'Xuất bằng chứng của kỳ đang chọn', { text: 'Xuất báo cáo', icon: 'download' });
const isoIn = (d) => d.counts.have + d.counts.gap + d.counts.error;      // controls ICO can speak about
const isoLink = (r) => `#/iso/controls?${new URLSearchParams({ period: isoState.period, id: r.code })}`;
const isoStateTag = (r) => uiTag(ISO_STATE[r.state]);
/* Pages of a control the reader may open. */
const isoPages = (ids) => ids.map(p => (Array.isArray(p) ? p : [p, ''])).filter(([id]) => PAGE_ROUTE[id] && navItemVisible(id)).map(([id, label]) => [id, label || pageName(id)]);

function isoVerdict(d) {
  const all = isoIn(d), { have, gap, error } = d.counts, open = gap + error;
  const points = [error && `${uiNumber(error)} biện pháp không đọc được dữ liệu, xem dòng "Không đọc được"`, `${uiNumber(d.counts.out)} biện pháp làm ngoài ICO`,
    'Biện pháp ghi "hiện trạng" lấy số lúc xem, kể cả khi chọn kỳ cũ',
    'ICO chỉ cho thấy bằng chứng và chỗ thiếu; kết luận phù hợp tiêu chuẩn là của đánh giá viên'].filter(Boolean);
  return uiVerdict('info', `${d.label} · tính lúc ${uiDateTime(d.computedAt)}`,
    open ? `${uiNumber(open)} / ${uiNumber(all)} biện pháp còn thiếu bằng chứng.` : `${uiNumber(have)} / ${uiNumber(all)} biện pháp có bằng chứng.`, points, 'Kết luận ISO 27001');
}

/* ---------------- Việc cần làm: the operator's list (group "iso"); what the standard still misses needs "audit" ---------------- */
const isoOpenKp = (code) => isoState.work.actions.find(a => (a.status === 'open' || a.status === 'done') && a.controls.includes(code));
/* Rows of the three registers that are late, near or waiting. The schedule's own "Rà soát lại tài liệu" task is left out: each document has its row. */
function isoWorkRows() {
  const w = isoState.work, near = (n) => n !== null && n <= ISO_DOC_SOON, meta = (...x) => x.filter(Boolean).join(' · ');
  const acts = w.actions.filter(a => a.status === 'open' || a.status === 'done').map(a => ({ title: `${a.code} ${a.title}`, controls: a.controls, href: `#/iso/actions?id=${a.id}`, due: a.status === 'open' ? a.dueOn : null, left: a.daysLeft,
    sub: a.status === 'open' ? meta(a.rootCause && a.prevent ? 'Khắc phục rồi ghi bằng chứng' : 'Tìm nguyên nhân gốc, cách ngăn lặp lại', a.owner) : meta(`Đã khắc phục ${uiDate(a.doneOn)}, xem đã hết lỗi chưa rồi đóng`, a.owner), act: a.status === 'open' ? 'Xử lý' : 'Kiểm tra' }));
  const tasks = w.tasks.filter(t => t.active && t.key !== 'documents' && (t.late || near(t.daysLeft)) && (!t.auto || navItemVisible(t.page))).map(t => ({ title: t.title, controls: t.controls, never: t.never, due: t.due, left: t.daysLeft,
    href: t.auto ? `#/${PAGE_ROUTE[t.page].path}` : `#/iso/schedule?${new URLSearchParams({ q: t.title })}`, sub: meta(t.never, t.detail, `${t.cycle} một lần`, t.owner), act: t.auto ? 'Mở trang' : 'Ghi hoàn thành' }));
  const docs = w.documents.filter(d => d.status === 'active' && near(d.daysLeft)).map(d => ({ title: `Rà soát lại ${d.name}`, controls: d.controls, due: d.reviewOn, left: d.daysLeft,
    href: `#/iso/documents?${new URLSearchParams({ q: d.code || d.title })}`, sub: meta(`Phiên bản ${d.version}`, d.owner), act: 'Rà soát' }));
  const rank = (r) => (r.never ? -1e6 : r.left === null ? 0 : r.left);
  return [...acts, ...tasks, ...docs].sort((a, b) => rank(a) - rank(b));
}

async function isoWork(mount) {
  if (!isoState.work) mount.innerHTML = uiLoading();
  try {
    const [a, t, d] = await Promise.all([api.iso.listActions(), api.iso.listSchedule(), api.iso.listDocuments()]);
    isoState.work = { actions: a.actions, tasks: t.tasks, documents: d.documents, hidden: t.hidden };
  } catch (err) { if (isoState.sub === 'overview') mount.innerHTML = uiError(err.message); return; }
  if (isoState.sub !== 'overview') return;
  isoOverview(mount);
  if (!uiCan('audit')) return;
  let box = '';
  try {                                    // the figures of the controls take longer: the list above is usable meanwhile
    isoState.period = uiIsoPeriods()[0][0];
    isoState.data = await api.evidence.overview({ query: { period: isoState.period } });
  } catch (err) { box = uiError(err.message); }
  if (isoState.sub !== 'overview' || !$('#isoGaps')) return;
  $('#isoGaps').innerHTML = box || isoGapsHtml();
  $('#isoShare').innerHTML = box ? '' : isoBarsHtml();
  refreshIcons();
}

function isoOverview(mount) {
  const rows = isoWorkRows(), w = isoState.work, late = rows.filter(r => r.never || (r.left !== null && r.left < 0)), first = late[0];
  const lead = first ? `${uiNumber(late.length)} việc quá hạn, gấp nhất: ${first.title}.` : rows.length ? `${uiNumber(rows.length)} việc cần làm, chưa việc nào quá hạn.` : 'Không có việc nào quá hạn hoặc đến hạn trong 30 ngày.';
  const blank = [!w.tasks.some(t => !t.auto) && 'Lịch định kỳ chưa có việc nào do người làm ghi', !w.documents.length && 'Chưa khai tài liệu nào', w.hidden && `${uiNumber(w.hidden)} việc không hiện vì chức năng đang tắt hoặc bạn chưa có quyền xem`].filter(Boolean);
  const row = (r) => `<tr><td><b>${esc(r.title)}</b><span class="muted-sub">${esc(r.sub)}</span></td><td data-label="Biện pháp"><span>${isoControlLinks(r.controls) || '—'}</span></td>
    <td data-label="Hạn"><span>${[r.due && uiDate(r.due), r.never ? uiPill('crit', 'chưa làm') : r.due && isoDue(r.left)].filter(Boolean).join('<br>') || '—'}</span></td>
    <td class="stack-actions"><a class="btn btn-secondary btn-sm" href="${esc(r.href)}" aria-label="${esc(`${r.act}: ${r.title}`)}">${r.act}</a></td></tr>`;
  const loop = ISO_LOOP.map(([c, what, ids]) => `<tr><td><b>${c}</b></td><td data-label="Việc phải có">${what}</td><td data-label="Làm ở đâu trong ICO"><span>${isoPages(ids)
    .map(([id, l]) => `<a class="inline-link" href="#/${PAGE_ROUTE[id].path}">${esc(l)}</a>`).join(', ') || 'Bạn chưa có quyền xem trang này'}</span></td></tr>`).join('');
  mount.innerHTML = `${uiVerdict(first ? 'crit' : rows.some(r => r.left !== null && r.left <= 7) ? 'bad' : rows.length ? 'warn' : blank.length ? 'info' : 'ok', 'Việc của người vận hành', lead, blank, 'Kết luận việc cần làm')}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Việc quá hạn và đến hạn trong ${ISO_DOC_SOON} ngày</div>
      <p class="panel-sub">Mọi điểm khắc phục chưa đóng, việc định kỳ và tài liệu cần rà soát lại.</p>
      ${rows.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Việc cần làm"><table class="data-table table-stack"><thead><tr><th>Việc</th><th>Biện pháp</th><th>Hạn</th><th><span class="sr-only">Thao tác</span></th></tr></thead><tbody>${rows.map(row).join('')}</tbody></table></div>`
    : uiNote('Không có việc nào quá hạn hoặc sắp đến hạn.')}</section>
    ${uiCan('audit') ? `<section class="panel" id="isoGaps">${uiLoading()}</section>` : ''}
    <details class="panel iso-more"${isoState.more ? ' open' : ''}><summary class="panel-title">Cho đánh giá viên và lãnh đạo</summary>${uiCan('audit') ? '<div id="isoShare"></div>' : ''}
      <p class="panel-sub">Yêu cầu của tiêu chuẩn về cách quản lý, và chỗ làm trong ICO. Phạm vi, chính sách, đánh giá rủi ro và SoA (điều khoản 4 đến 6) do bộ phận An toàn thông tin giữ.</p>
      <div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>Điều khoản</th><th>Việc phải có</th><th>Làm ở đâu trong ICO</th></tr></thead><tbody>${loop}</tbody></table></div></details>`;
  mount.querySelector('.iso-more').addEventListener('toggle', (e) => { isoState.more = e.target.open; });
  refreshIcons();
}

function isoGapsHtml() {
  const d = isoState.data, gaps = d.rows.filter(isoGap).map(r => ({ ...r, kp: isoOpenKp(r.code) })).sort((a, b) => !!a.kp - !!b.kp), top = gaps.slice(0, 8);
  const all = `<a class="inline-link" href="#/iso/controls?${esc(new URLSearchParams({ period: isoState.period, view: 'gap' }).toString())}">`;
  const row = (r) => {
    const [page] = isoPages(r.pages);
    return `<tr><td><b><a class="inline-link" href="${esc(isoLink(r))}">${esc(r.code)} ${esc(r.title)}</a></b></td><td data-label="Còn thiếu"><span>${esc(r.error || r.missing)}${r.kp ? `<br><a class="inline-link" href="#/iso/actions?id=${r.kp.id}">Đang xử lý ở ${esc(r.kp.code)}</a>` : ''}</span></td>
      <td class="stack-actions">${page ? `<a class="btn btn-secondary btn-sm" href="#/${PAGE_ROUTE[page[0]].path}">Mở ${esc(page[1])}</a>` : ''}${r.kp ? '' : isoFixLink(r, 'ghost')}</td></tr>`;
  };
  return `<div class="panel-title" role="heading" aria-level="2">Biện pháp còn thiếu bằng chứng, ${esc(d.label)}</div>
    <p class="panel-sub">Mở trang để làm phần còn thiếu. Việc cần nhiều bước thì ghi điểm khắc phục để theo dõi hạn.</p>
    ${top.length ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Biện pháp còn thiếu"><table class="data-table table-stack"><thead><tr><th>Biện pháp</th><th>Còn thiếu</th><th><span class="sr-only">Thao tác</span></th></tr></thead><tbody>${top.map(row).join('')}</tbody></table></div>
      ${gaps.length > top.length ? `<p>${all}Xem cả ${uiNumber(gaps.length)} biện pháp</a></p>` : ''}` : uiNote('Không có biện pháp nào thiếu bằng chứng trong kỳ này.')}`;
}

function isoBarsHtml() {
  const d = isoState.data, cls = { have: 'iso-b-have', gap: 'iso-b-gap', error: 'iso-b-error', out: 'iso-b-out' }, used = ['have', 'gap', 'error', 'out'].filter(k => d.counts[k]);
  const bars = ISO_THEMES.map(([prefix, name]) => {
    const rows = d.rows.filter(r => r.code.startsWith(`${prefix}.`)), n = (k) => rows.filter(r => r.state === k).length;
    return `<div class="iso-bar"><span>${name}</span><div role="img" aria-label="${esc(`${name}: ${used.filter(n).map(k => `${n(k)} ${ISO_STATE[k].toLowerCase()}`).join(', ')}`)}">${used.map(k => (n(k)
      ? `<i class="${cls[k]}" style="flex:${n(k)}" title="${ISO_STATE[k]}: ${n(k)}">${n(k)}</i>` : '')).join('')}</div><span>${uiNumber(rows.length)} biện pháp</span></div>`;
  }).join('');
  return `<p class="panel-sub">Phụ lục A, phần liên quan tới hạ tầng, ${esc(d.label)}. Số trong ô là số biện pháp. ICO chỉ cho thấy bằng chứng và chỗ thiếu; kết luận phù hợp tiêu chuẩn là của đánh giá viên.</p>${bars}
    <div class="iso-key">${used.map(k => `<span><i class="${cls[k]}"></i>${ISO_STATE[k]}</span>`).join('')}</div>
    <p><a class="inline-link" href="#/iso/controls">Chọn kỳ, xuất gói bằng chứng và báo cáo kỳ ở trang Biện pháp</a></p>`;
}

/* ---------------- Biện pháp ---------------- */
const isoGap = (r) => r.state === 'gap' || r.state === 'error';
const isoInView = (r, v) => v === 'all' || (v === 'gap' ? isoGap(r) : r.state === v);
const isoHit = (r) => !isoState.q || `${r.code} ${r.title}`.toLowerCase().includes(isoState.q.trim().toLowerCase());

function isoControls(mount, deep) {
  const d = isoState.data, hit = d.rows.filter(isoHit), rows = hit.filter(r => isoInView(r, isoState.view));
  const groups = [['gap', 'CÒN THIẾU', isoGap], ['have', 'CÓ BẰNG CHỨNG', r => r.state === 'have'], ['out', 'LÀM NGOÀI ICO', r => r.state === 'out']];
  uiSetHashParams({ period: isoState.period, view: isoState.view === 'all' ? '' : isoState.view });
  const row = (r) => `<li class="hm-row" role="option" id="iso-r-${esc(r.code.replace(/\W+/g, '-'))}" data-iso-open="${esc(r.code)}" aria-selected="${r.code === isoState.sel}"><span class="hm-t">${esc(r.code)} ${esc(r.title)}</span>
    <span class="hm-r">${r.state === 'error' ? uiTag(ISO_STATE.error) : r.facts.length && r.basis === 'snapshot' ? uiTag('Hiện trạng') : ''}</span><span class="hm-m">${esc(r.error || r.missing || (r.state === 'out' ? r.outside : r.have))}</span></li>`;
  const listHtml = groups.map(([, label, test]) => { const g = rows.filter(test); return g.length ? `<li class="hm-group" role="presentation"><span>${label}</span><span>${uiNumber(g.length)}</span></li>${g.map(row).join('')}` : ''; }).join('');
  const views = uiViews('data-iso-view', isoState.view, [['all', 'Tất cả'], ['gap', 'Còn thiếu'], ['have', 'Có bằng chứng'], ['out', 'Làm ngoài ICO']]
    .map(([v, l]) => [v, `${l} ${uiNumber(hit.filter(r => isoInView(r, v)).length)}`]), 'Trạng thái');
  mount.innerHTML = uiListPage({ verdict: isoVerdict(d), title: 'Biện pháp Phụ lục A liên quan tới hạ tầng',
    bar: uiListBar({ qAttr: 'id="isoQ" data-iso-q', q: isoState.q, placeholder: 'Mã hoặc tên biện pháp', extra: `${isoPeriodField()}${views}${isoExportMenu()}` }),
    split: rows.length ? `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Biện pháp"><div class="hm-list"><ul class="hm-rows no-lv" id="isoList" role="listbox" tabindex="0" aria-label="Biện pháp">${listHtml}</ul></div>
      <div class="hm-detail" id="isoDetail" aria-live="polite">${uiEmpty('Chọn một biện pháp ở danh sách.')}</div></section>` : uiNoMatch(d.rows.length, 'data-iso-clear', 'biện pháp') });
  if (!rows.length) return;
  if (!deep) isoState.sel = uiListPick('#isoList', 'isoOpen', isoState.sel);
  if (isoState.sel) isoSelect(isoState.sel, !!deep);
  if (deep) uiRevealSplit(mount);
}

/* Start a corrective action from a gap; the reader needs Thao tác on the ISO area. */
const isoFixLink = (r, kind = 'secondary') => (r.state !== 'gap' || !uiCanEdit('iso') ? '' : `<a class="btn btn-${kind} btn-sm" href="${esc(uiIsoFixHref({ title: r.missing, source: `Trang Biện pháp, ${isoState.data.label}`, controls: r.code }))}">Ghi điểm khắc phục</a>`);

function isoSelect(code, open, focus) {
  isoState.sel = code;
  const pane = uiPaneOpen({ detail: '#isoDetail', list: '#isoList', attr: 'isoOpen', key: code, params: { id: code }, open, focus, back: 'data-iso-back' });
  if (!pane) return;
  const { box, bar, out } = pane, r = isoState.data.rows.find(x => x.code === code);
  if (!r) { box.innerHTML = bar + uiEmpty('Không có biện pháp này trong danh mục.'); return; }
  const sec = (title, body) => (body ? `<div class="hm-d-sec"><h4>${title}</h4>${body}</div>` : ''), para = (t) => (t ? `<p>${esc(t)}</p>` : '');
  const [first, ...rest] = isoPages(r.pages);
  const facts = r.facts.map(([k, v]) => `<tr><th scope="row">${esc(k)}</th><td>${typeof v === 'number' ? uiNumber(v) : esc(v)}</td></tr>`).join('');
  const docs = isoState.docs && isoState.docs.filter(x => x.status !== 'retired' && x.controls.includes(code)).map(x => `<p>${isoOriginal(x, x.name) || esc(x.name)}
    <span class="muted-sub">${esc([`phiên bản ${x.version}`, x.statusLabel, x.reviewOn && `rà soát lại ${uiDate(x.reviewOn)}`].filter(Boolean).join(' · '))}</span></p>`).join('');
  const basis = !r.facts.length ? '' : r.basis === 'snapshot' ? ' · hiện trạng lúc xem, không phải lúc kết thúc kỳ' : ' · tính theo việc làm trong kỳ';
  box.innerHTML = `${bar}${out ? uiOutOfList('data-iso-clear') : ''}${uiDetailHead(`${esc(r.code)} ${esc(r.title)}`, esc(isoState.data.label + basis), isoStateTag(r))}
    ${uiDetailActions(first ? `<a class="btn btn-primary btn-sm" href="#/${PAGE_ROUTE[first[0]].path}">Mở ${esc(first[1])}</a>${rest.map(([id, l]) => `<a class="btn btn-secondary btn-sm" href="#/${PAGE_ROUTE[id].path}">${esc(l)}</a>`).join('')}` : '') + isoFixLink(r)}
    ${sec(r.error ? 'Không đọc được' : 'Còn thiếu', para(r.error || r.missing))}${sec('Số liệu trong gói', facts && `<table class="iso-facts"><tbody>${facts}</tbody></table>`)}
    ${sec('Tài liệu liên quan', docs)}${sec('ICO có gì', para(r.have))}${sec('Giới hạn', para(r.limit))}${sec('Phải làm ngoài ICO', para(r.outside))}`;
  refreshIcons();
}

function isoBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    if (!e.target.closest('[data-iso-q]')) return;
    isoState.q = e.target.value;
    uiSearchRedraw(isoState, e.target, () => isoRender(mount));
  });
  mount.addEventListener('change', (e) => {
    const p = e.target.closest('[data-iso-period]');
    if (!p) return;
    isoState.period = p.value;
    uiSetHashParams({ period: p.value });
    isoLoad(mount);
  });
  mount.addEventListener('click', (e) => {
    const v = e.target.closest('[data-iso-view]'), x = e.target.closest('[data-iso-export]'), row = e.target.closest('[data-iso-open]');
    if (v) { isoState.view = v.dataset.isoView; isoRender(mount); }
    else if (e.target.closest('[data-iso-clear]')) { Object.assign(isoState, { q: '', view: 'all' }); isoRender(mount); }
    else if (x) uiIsoExport(x.dataset.isoExport, isoState.period);
    else if (e.target.closest('[data-iso-back]')) uiSheet(mount.querySelector('.hm-split'), false);
    else if (row) isoSelect(row.dataset.isoOpen, true);
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#isoList')) uiListKeys(e, 'isoOpen', isoState.sel, (k) => isoSelect(k, false, true), () => uiFocusDetail('#isoDetail'));
  });
}
