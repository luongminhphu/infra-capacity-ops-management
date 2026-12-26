/* =========================================================
   Tài sản & Tuân thủ → ISO 27001 (#/iso, #/iso/controls; nhóm quyền "audit"). Các tab ghi của nhóm quyền "iso": iso_manage.js.
   Số liệu từ evidence/service.overview: cùng hàm với gói bằng chứng .zip, nên trang và gói không lệch nhau.
   Trạng thái (Có bằng chứng / Còn thiếu / …) là nhãn trung tính, không phải 4 mức; ICO không kết luận "đạt chuẩn".
   ========================================================= */
const isoState = { sub: 'overview', period: '', data: null, view: 'all', q: '', sel: '' };
const ISO_STATE = { error: 'Không đọc được', gap: 'Còn thiếu', have: 'Có bằng chứng', out: 'Làm ngoài ICO' };
const ISO_THEMES = [['A.5', 'Tổ chức'], ['A.7', 'Vật lý'], ['A.8', 'Công nghệ']];
/* The management loop of the standard and where ICO carries it: [clause, what must exist, page ids]. */
const ISO_LOOP = [['7.5', 'Kiểm soát tài liệu, hồ sơ', ['iso-documents']], ['8.1', 'Kiểm soát vận hành', ['iso-schedule', 'incidents', 'maintenance']], ['9.1', 'Theo dõi và đo lường', ['kpi', 'sla']], ['9.2', 'Đánh giá nội bộ', ['iso-controls', 'report-archive']],
  ['9.3', 'Xem xét của lãnh đạo', [['iso-overview', 'Báo cáo kỳ (nút Xuất báo cáo)']]], ['10.2', 'Điểm không phù hợp và khắc phục', ['iso-actions']]];

async function renderIsoView() {
  const mount = $('#isoMount');
  if (!mount) return;
  const own = { documents: isoDocuments, schedule: isoSchedule, actions: isoActions }[isoState.sub];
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

/* Overview and controls share the pack's figures; the other tabs load their own (iso_manage.js). */
const isoReads = () => isoState.sub === 'overview' || isoState.sub === 'controls';

async function isoLoad(mount, deep) {
  const period = isoState.period;
  if (!isoState.data || isoState.data.period !== period) mount.innerHTML = uiLoading();
  try {
    const [d, docs] = await Promise.all([api.evidence.overview({ query: { period } }), uiCan('iso') && isoState.sub === 'controls' ? api.iso.listDocuments().catch(() => null) : null]);
    if (period !== isoState.period) return;      // another period was picked while this one was loading
    Object.assign(isoState, { data: d, docs: docs && docs.documents });
    if (isoReads()) isoRender(mount, deep);
  } catch (err) { if (period === isoState.period && isoReads()) mount.innerHTML = uiError(err.message); }
}

function isoRender(mount, deep) {
  if (isoState.sub === 'controls') isoControls(mount, deep); else isoOverview(mount);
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

/* ---------------- Tổng quan ---------------- */
function isoOverview(mount) {
  const d = isoState.data, cls = { have: 'iso-b-have', gap: 'iso-b-gap', error: 'iso-b-error', out: 'iso-b-out' }, order = ['have', 'gap', 'error', 'out'];
  const used = order.filter(k => d.counts[k]);
  const bars = ISO_THEMES.map(([prefix, name]) => {
    const rows = d.rows.filter(r => r.code.startsWith(`${prefix}.`)), n = (k) => rows.filter(r => r.state === k).length;
    return `<div class="iso-bar"><span>${name}</span><div role="img" aria-label="${esc(`${name}: ${used.filter(n).map(k => `${n(k)} ${ISO_STATE[k].toLowerCase()}`).join(', ')}`)}">${used.map(k => (n(k)
      ? `<i class="${cls[k]}" style="flex:${n(k)}" title="${ISO_STATE[k]}: ${n(k)}">${n(k)}</i>` : '')).join('')}</div><span>${uiNumber(rows.length)} biện pháp</span></div>`;
  }).join('');
  const todo = d.rows.filter(r => r.state === 'error').concat(d.rows.filter(r => r.state === 'gap'));
  const list = todo.slice(0, 6).map(r => `<li><a href="${esc(isoLink(r))}">${esc(r.code)} ${esc(r.title)}</a><small>${esc(r.error || r.missing)}</small></li>`).join('');
  const loop = ISO_LOOP.map(([c, what, ids]) => `<tr><td><b>${c}</b></td><td data-label="Việc phải có">${what}</td><td data-label="Làm ở đâu trong ICO"><span>${isoPages(ids)
    .map(([id, l]) => `<a class="inline-link" href="#/${PAGE_ROUTE[id].path}">${esc(l)}</a>`).join(', ') || 'Bạn chưa có quyền xem trang này'}</span></td></tr>`).join('');
  mount.innerHTML = `${isoVerdict(d)}<div class="iso-tools">${isoPeriodField()}${isoExportMenu()}</div>
    <div class="iso-two"><section class="panel"><div class="panel-title" role="heading" aria-level="2">Biện pháp nào đã có bằng chứng</div>
      <p class="panel-sub">Phụ lục A, phần liên quan tới hạ tầng. Số trong ô là số biện pháp.</p>${bars}
      <div class="iso-key">${used.map(k => `<span><i class="${cls[k]}"></i>${ISO_STATE[k]}</span>`).join('')}</div>
      <p><a class="inline-link" href="#/iso/controls?period=${esc(isoState.period)}">Xem từng biện pháp</a></p></section>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Còn thiếu gì</div>
      <p class="panel-sub">${todo.length > 6 ? `6 trong ${uiNumber(todo.length)} biện pháp còn thiếu.` : 'Các biện pháp còn thiếu.'}</p>
      ${list ? `<ul class="iso-list">${list}</ul>${todo.length > 6 ? `<p><a class="inline-link" href="#/iso/controls?${esc(new URLSearchParams({ period: isoState.period, view: 'gap' }).toString())}">Xem cả ${uiNumber(todo.length)}</a></p>` : ''}`
    : uiNote('Không có biện pháp nào thiếu bằng chứng trong kỳ này.')}</section></div>
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Vòng quản lý</div>
      <p class="panel-sub">Yêu cầu của tiêu chuẩn về cách quản lý, và chỗ làm trong ICO. Phạm vi, chính sách, đánh giá rủi ro và SoA (điều khoản 4 đến 6) do bộ phận An toàn thông tin giữ.</p>
      <div class="table-scroll"><table class="data-table table-stack"><thead><tr><th>Điều khoản</th><th>Việc phải có</th><th>Làm ở đâu trong ICO</th></tr></thead><tbody>${loop}</tbody></table></div></section>`;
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
const isoFixLink = (r) => (r.state !== 'gap' || !uiCanEdit('iso') ? '' : `<a class="btn btn-secondary btn-sm" href="${esc(uiIsoFixHref({ title: r.missing, source: `Trang Biện pháp, ${isoState.data.label}`, controls: r.code }))}">Ghi điểm khắc phục</a>`);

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
