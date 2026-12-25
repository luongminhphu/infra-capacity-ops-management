/* =========================================================
   Tài sản & Tuân thủ → Bảo mật & tuân thủ → Sẵn sàng ransomware (#/security/ransomware, chi tiết ?id=N).
   Bố cục (P1c): một card — thanh lọc + danh sách bên trái, chi tiết hệ thống bên phải (điện thoại: sheet); link sâu ?id=N (hệ thống ngoài bộ lọc vẫn hiện, không dòng nào được chọn).
   Số liệu từ ransomware (ransomware/service.py) — cùng nguồn với PDF / Excel. Chỉ dùng dữ liệu ICO đã có.
   "Chưa đủ dữ liệu" là một trạng thái, không phải lỗi: thẻ trung tính, không dùng mức.
   ========================================================= */
const rwState = { dseq: 0, data: null, error: null, key: '', at: 0, q: '', sel: '', link: '', all: false };
const RW_REUSE_MS = 60000;      // the list is reused for the detail and for the way back, for this long and the same owner filter
const RW_SOURCES = { backup: 'NetBackup', sophos: 'Sophos Central', pmp: 'Patch Manager Plus', baseline: 'Cấu hình host (vCenter)' };
const RW_NO_DATA = 'Chưa đủ dữ liệu';
const rwFiles = () => uiMoreMenu([{ attr: 'data-rw-report="pdf"', label: 'Sẵn sàng ransomware (PDF)' }, { attr: 'data-rw-report="xlsx"', label: 'Sẵn sàng ransomware (Excel)' },
  { attr: 'data-rw-list', label: 'Danh sách đang lọc (Excel)' }], 'Xuất báo cáo', { text: 'Xuất báo cáo', icon: 'download' });

/* Where each gap is fixed: component key → [nav id, hash, page name, module]. */
const RW_FIX = { worm: ['bk-dr', '#/backup/dr', 'Khôi phục & DR', 'backup'], rpo: ['bk-dr', '#/backup/dr', 'Khôi phục & DR', 'backup'],
  drill: ['bk-dr', '#/backup/dr', 'Khôi phục & DR', 'backup'], sophos: ['infra-endpoint', '#/security/endpoint', 'Bảo vệ endpoint'],
  patch: ['ops-conform', '#/security/agents', 'Agent tiêu chuẩn'], ssh: ['infra-config', '#/security?rule=esxi_ssh', 'Lệch cấu hình'] };
/* The target opens on this system: Khôi phục & DR by id, Agent tiêu chuẩn by name, Bảo vệ endpoint by the failing VMs, Lệch cấu hình by its one host. */
function rwQuery(key, mod, s) {
  if (mod === 'backup') return `?sys=${encodeURIComponent(s.id)}`;
  if (key === 'patch') return `?sys=${encodeURIComponent(s.name)}`;
  const items = (s.components || []).find(c => c.key === key)?.items || [];
  if (key === 'sophos' && items.length) return `?q=${encodeURIComponent(items.map(i => i.vm).join(','))}`;
  return key === 'ssh' && items.length === 1 ? `&q=${encodeURIComponent(items[0].host)}` : '';
}
function rwFixLink(key, cls, s) {
  const [nav, href, page, mod] = RW_FIX[key] || [];
  if (!href || (mod && !featureOn(mod))) return '';
  const q = rwQuery(key, mod, s);      // data-nav-link would drop the ?query, so a filtered link is a plain hash link
  return `<a class="${cls}" href="${href}${q}"${q ? '' : ` data-nav-link="${nav}"`}>Mở ${esc(page)}</a>`;
}
/* The weakest point of a system, the one rwTopReason names. */
const rwWeakest = (s) => s.unmeasured[0] || s.components.filter(c => c.state === 'measured' && c.p < 1).sort((a, b) => a.p - b.p)[0];

const rwScore = (x) => (x == null ? '' : uiNumber(x, 1));
const rwGroup = (s, key) => s.groups.find(g => g.key === key) || {};
/* One score cell of a system or a group ({score, level}): the number with its level when there is one, else the neutral "no data" tag. */
const rwCell = (x) => (x.score == null ? uiTag(RW_NO_DATA) : `${uiLevelPill(x.level)} <b class="num">${rwScore(x.score)}</b>`);
const rwOverall = (s) => (s.noVms ? uiTag('Không có VM đang bật') : rwCell(s));
const rwCover = (s) => `Đo được ${uiNumber(s.coverage.measured)} / ${uiNumber(s.coverage.applicable)}`;
function rwTopReason(s) {
  const weak = rwWeakest(s);
  if (!weak) return UI_DASH;
  return s.unmeasured.length ? `${weak.label}: ${weak.reason || 'chưa đo được'}` : `${weak.label}: ${rwPct(weak.p)} đạt`;
}


async function rwLoad() {
  const key = JSON.stringify(ownerScope.value);
  if (rwState.data && rwState.key === key && Date.now() - rwState.at < RW_REUSE_MS) return;
  try { rwState.data = await api.ransomware.report(); rwState.key = key; rwState.at = Date.now(); rwState.error = null; }
  catch (err) { rwState.error = err.message; }
}

async function renderRansomwareView() {
  const mount = $('#ransomwareMount');
  if (!mount) return;
  rwBind(mount);
  const p = uiHashParams(), id = p.get('id') || '';
  const how = uiListEntry(rwState, id, 'sel', p.has('q') && p.get('q') !== rwState.q);      // a link that sets the filter is deep too
  if (p.has('q')) rwState.q = p.get('q');
  const keep = uiSheetKeep(mount);
  mount.innerHTML = uiLoading();
  await rwLoad();
  rwRender(mount, how, keep);
}

/* ---------------- list ---------------- */
function rwSourcesHtml(sources) {
  const bad = Object.entries(sources).filter(([, s]) => !s.ok);
  if (!bad.length) return '';
  return uiNote(`Nguồn chưa đo được: ${bad.map(([k, s]) => `${RW_SOURCES[k] || k} (${s.reason || 'không rõ'})`).join('; ')}. Thành phần dùng nguồn này ghi “chưa đo được”, không tính là đạt.`, 'warn');
}

const rwLevel = (s) => (s.noVms ? 'na' : s.level || 'na');
const rwLevelWord = (s) => (s.noVms ? 'Không có VM' : s.score == null ? RW_NO_DATA : UI_LEVELS[s.level] ? UI_LEVELS[s.level][1] : '');

/* The systems after the search box, worst first (the wide screen opens the first). */
const rwFiltered = () => {
  const q = rwState.q.trim().toLowerCase();
  return rwState.data.systems.filter(s => !q || `${s.name} ${s.code}`.toLowerCase().includes(q))
    .sort((a, b) => uiLevelCmp(rwLevel(a), rwLevel(b)) || (a.score ?? 101) - (b.score ?? 101) || a.name.localeCompare(b.name));
};

/* Rounded down: 99,6 % met is not "100 %". */
const rwPct = (p) => `${uiNumber(Math.floor(p * 100 + 1e-6), 0)}\u00a0%`;
/* Heat matrix, system × component (pure). A cell is {state, step, p}: step 1–5 = the share still missing, in fifths; 0 = met. "Chưa đo được" and "không áp dụng"
   carry no step. Rows: below AN TOÀN, then not fully measured, then the rest; a system without a running VM is left out (nothing was looked at). */
function rwMatrix(systems) {
  const blind = (s) => s.components.some(c => c.state === 'unmeasured');
  const rank = (s) => (s.level && s.level !== 'ok' ? 0 : blind(s) || s.score == null ? 1 : 2);
  const rows = systems.filter(s => !s.noVms);
  return { blind: rows.filter(blind).length, cols: (rows[0] || { components: [] }).components.map(c => ({ key: c.key, label: c.label })),
    rows: rows.map((s, i) => [s, i]).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map(([s]) => ({ s, cells: s.components.map(c => (c.state === 'measured'
      ? { state: c.state, p: c.p, step: c.p >= 1 ? 0 : Math.max(1, Math.ceil((1 - c.p) * 5 - 1e-6)) } : { state: c.state })) })) };
}
const RW_SHORT = { worm: 'WORM', rpo: 'RPO', drill: 'Diễn tập', sophos: 'Sophos', patch: 'Agent vá', ssh: 'SSH' };
function rwMatrixHtml(list) {
  const m = rwMatrix(list), ROWS = 8, shown = rwState.all ? m.rows : m.rows.slice(0, ROWS);
  if (!m.rows.length) return '';
  const cell = (c) => (c.state === 'measured' ? `<td role="cell" class="hs-c hs-${c.step}" data-v="${c.p}">${rwPct(c.p)}</td>`
    : `<td role="cell" class="hs-c hs-0${c.state === 'na' ? ' rw-na' : ' rw-blind'}" data-v="">${c.state === 'na' ? '<span aria-hidden="true">–</span><span class="sr-only">không áp dụng</span>' : 'Chưa đo'}</td>`);
  return `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Đạt bao nhiêu ở từng thành phần</div>
    <p class="panel-sub">Ô càng nổi càng thiếu nhiều.${m.blind ? ` ${uiNumber(m.blind)} / ${uiNumber(m.rows.length)} hệ thống có thành phần chưa đo được.` : ''} Bấm tên hệ thống để xem chi tiết.</p>
    <div class="table-scroll"><table role="table" class="data-table hs-matrix rw-matrix"${m.rows.length > shown.length ? '' : ' data-ui-sort'}><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col" class="hs-name">Hệ thống</th>${uiHeatHead(m.cols, RW_SHORT)}</tr></thead>
      <tbody role="rowgroup">${shown.map(r => `<tr role="row"><th role="rowheader" scope="row" class="hs-name"><button class="link-btn" type="button" data-rw-pick="${r.s.id}">${esc(r.s.name)}</button><span class="muted-sub">${esc(rwLevelWord(r.s))}</span></th>${
        r.cells.map(cell).join('')}</tr>`).join('')}</tbody></table></div>
    ${m.rows.length > shown.length ? `<div class="multi-row-add"><button class="btn btn-ghost btn-sm" type="button" data-rw-all>Xem thêm ${uiNumber(m.rows.length - shown.length)} hệ thống</button></div>` : ''}
    ${uiHeatKey('Thiếu ít', 'Thiếu nhiều')}</section>`;
}

function rwExport(btn) {
  const sc = (s, k) => (rwGroup(s, k).score ?? '');
  return uiExportList({ btn, filename: 'ICO_San_sang_ransomware_he_thong', title: 'Sẵn sàng ransomware',
    cols: [['name', 'Hệ thống'], ['code', 'Mã'], ['crit', 'Mức quan trọng'], ['level', 'Mức'], ['score', 'Điểm', 'num1'], ['recover', 'Khôi phục', 'num1'], ['prevent', 'Chống lây', 'num1'],
      ['vms', 'VM đang bật', 'int'], ['reason', 'Lý do chính']],
    rows: rwFiltered().map(s => ({ name: s.name, code: s.code, crit: s.criticalityLabel || '', level: rwLevelWord(s), score: s.score ?? '', recover: sc(s, 'recover'), prevent: sc(s, 'prevent'),
      vms: s.vms, reason: rwTopReason(s) })),
    notes: [['Tên hoặc mã hệ thống', rwState.q.trim()]] });
}

function rwVerdict(d) {
  const m = d.summary, lv = uiWorst('na', ...d.systems.map(s => s.level).filter(Boolean));
  const worst = d.systems.filter(s => s.score != null).sort((a, b) => uiLevelCmp(rwLevel(a), rwLevel(b)) || a.score - b.score)[0];
  return uiVerdict(lv === 'na' ? 'info' : lv, `${fmtInt(m.systems)} hệ thống`, m.attention && worst
    ? `${fmtInt(m.attention)} / ${fmtInt(m.systems)} hệ thống dưới mức AN TOÀN; yếu nhất: ${worst.name} (${rwScore(worst.score)} điểm, ${rwTopReason(worst)}).`
    : `${fmtInt(m.ready)} / ${fmtInt(m.systems)} hệ thống sẵn sàng.`, [], 'Kết luận sẵn sàng ransomware',
    m.attention && worst && rwWeakest(worst) ? rwFixLink(rwWeakest(worst).key, 'btn btn-primary btn-sm', worst) : '');
}

/* how: 'deep' = entered with ?id= naming another system (keep it, phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = after the page's own filter is cleared: keep the open one even outside the list (D7). */
function rwRender(mount, how, keep = uiSheetKeep(mount)) {
  if (how === 'deep') rwState.link = '';
  if (rwState.error) { mount.innerHTML = uiError(rwState.error, 'data-rw-reload'); keep(); return; }
  const d = rwState.data, m = d.summary, list = rwFiltered();
  const rows = list.map((s, n) => `<li class="hm-row" role="option" id="rw-${n}" data-rw-key="${s.id}" aria-selected="false">
      <span class="hm-lv lv-${rwLevel(s)}" aria-hidden="true"></span><span class="hm-t">${esc(s.name)}</span>
      <span class="hm-r"><b>${esc(rwLevelWord(s))}</b></span>
      <span class="hm-m">${esc([s.code, s.criticalityLabel, `Khôi phục ${rwScore(rwGroup(s, 'recover').score) || UI_DASH}`, `Chống lây ${rwScore(rwGroup(s, 'prevent').score) || UI_DASH}`].filter(Boolean).join(' · '))}<span class="muted-sub">${esc(rwTopReason(s))}</span></span></li>`).join('');
  const bar = uiListBar({ qAttr: 'id="rwQ"', q: rwState.q, placeholder: 'Tên hoặc mã hệ thống…' });
  mount.innerHTML = `${rwVerdict(d)}${d.ownerScope ? uiNote(d.ownerScope) : ''}
    ${uiListPage({ title: `Sẵn sàng chống ransomware${uiInfo('Nếu bị ransomware, hệ thống có khôi phục được không và có dễ bị lây không: backup bất biến, RPO, diễn tập, Sophos, agent vá, SSH / Shell trên host. Chỉ dùng dữ liệu ICO đã có, không quét thêm hạ tầng.', 'Sẵn sàng chống ransomware')}`,
      actions: rwFiles(), bar,
      split: `<section class="hm-split hm-sheet cp-split" data-sel-param="id" aria-label="Hệ thống"><div class="hm-list">
        ${rows ? `<ul class="hm-rows" id="rwList" role="listbox" tabindex="0" aria-label="Hệ thống">${rows}</ul>` : d.systems.length ? uiNoMatch(d.systems.length, 'data-rw-clear', 'hệ thống') : uiEmpty('Chưa có hệ thống nào.', '<a class="btn btn-secondary btn-sm" href="#/owners" data-nav-link="systems">Mở Hệ thống & Owner</a>')}
        <p class="hm-hint"><span>${fmtInt(list.length)} / ${fmtInt(d.systems.length)} hệ thống</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="rwDetail" aria-live="polite">${uiEmpty('Chọn một hệ thống ở danh sách bên trái.')}</div></section>` })}
    ${rwMatrixHtml(list)}
    ${uiKpiStrip([{ label: 'Sẵn sàng', value: uiNumber(m.ready), sub: 'mức AN TOÀN' }, { label: RW_NO_DATA, value: uiNumber(m.noData) }, { label: 'Không có VM đang bật', value: uiNumber(m.noVms) }])}
    ${rwSourcesHtml(d.sources)}
    <ul class="rw-list">${d.notes.map(n => `<li class="muted-sub">${esc(n)}</li>`).join('')}</ul>`;
  refreshIcons();
  rwState.sel = uiListSettle('#rwList', 'rwKey', rwState.sel, how === 'pick', keep);
  if (rwState.sel) rwOpen(rwState.sel, how === 'deep');
}

/* Show one system in the pane (phones: the sheet). The list's own row when it is there, else one read; a late answer of an older pick is dropped (dseq). */
async function rwOpen(key, open, focus) {
  const pane = uiPaneOpen({ detail: '#rwDetail', list: '#rwList', attr: 'rwKey', key, params: { id: key }, open, focus, back: 'data-rw-back' });
  if (!pane) return;
  const { box, out, bar } = pane;
  rwState.sel = key;
  const seq = ++rwState.dseq, c = rwState.data, row = c.systems.find(x => String(x.id) === key);
  let det = row ? { ...row, sources: c.sources, ownerScope: c.ownerScope } : null;      // the page notes stay under the list
  if (!det) {
    box.innerHTML = `${bar}${uiLoading()}`;
    try { det = await api.ransomware.one(Number(key)); }
    catch (err) { if (seq === rwState.dseq) { box.innerHTML = `${bar}${uiError(err.message)}`; refreshIcons(); } return; }
    if (seq !== rwState.dseq) return;
  }
  box.innerHTML = `${bar}${out ? uiOutOfList(c.systems.some(x => String(x.id) === key) ? 'data-rw-clear' : '') : ''}${rwDetailHtml(det)}`;
  refreshIcons();
}

/* ---------------- detail ---------------- */
function rwStateHtml(c) {
  if (c.state === 'measured') return `${rwPct(c.p)} đạt`;
  return `${uiTag(c.state === 'na' ? 'Không áp dụng' : 'Chưa đo được')} <span class="muted-sub">${esc(c.reason || '')}</span>`;
}

function rwItemsHtml(c) {
  if (!c.items.length) return '';
  const rows = c.items.map(i => (i.host !== undefined
    ? `<li><span>${uiEntityLink('host', i.host, i.vcenterKey)}</span><span class="muted-sub">${esc(`${i.vcenterKey} · ${i.detail}`)}</span></li>`
    : `<li><span>${uiEntityLink('vm', i.vm, i.vcenterKey)}</span><span class="mono">${esc(i.ip || '—')}</span><span class="muted-sub">${esc(i.detail)}</span></li>`));
  return `<details class="rw-items"><summary>${uiNumber(c.items.length)} mục chưa đạt</summary><ul class="rw-list">${rows.join('')}</ul></details>`;
}

function rwGroupHtml(s, g) {
  const rows = s.components.filter(c => c.group === g.key).map(c => `<tr><td>${esc(c.label)}${c.state === 'unmeasured' || (c.state === 'measured' && c.p < 1) ? ` ${rwFixLink(c.key, 'link-btn rw-fix', s)}` : ''}${rwItemsHtml(c)}</td><td class="num" data-label="Trọng số">${uiNumber(c.weight)}</td>
      <td data-label="Trạng thái">${rwStateHtml(c)}</td><td class="num" data-label="Điểm">${c.points == null ? UI_DASH : uiNumber(c.points, 1)}</td></tr>`).join('');
  return `<div class="sp-h" role="heading" aria-level="4">${esc(g.label)} ${rwCell(g)}</div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="${esc(g.label)}"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Thành phần</th><th class="num">Trọng số</th><th>Trạng thái</th><th class="num">Điểm</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
}

function rwDetailHtml(s) {
  const facts = [['ambiguous', 'VM trùng tên ở nhiều vCenter (không tính backup)'], ['exempt', 'VM miễn trừ agent'], ['sshExceptions', 'host có ngoại lệ SSH / Shell đã duyệt'],
    ['notInInventory', 'VM không thấy trong kiểm kê']].filter(([k]) => s[k]).map(([k, t]) => `<li>${uiNumber(s[k])} ${esc(t)}</li>`).join('');
  return `${uiDetailHead(esc(`${s.name} (${s.code})`), esc(`${s.criticalityLabel ? `Mức quan trọng ${s.criticalityLabel}` : 'Chưa gán mức quan trọng'} · ${fmtInt(s.vms)} VM đang bật · ${rwCover(s)} thành phần`), rwOverall(s))}
    ${s.unmeasured.length ? uiNote(`Chưa đo được: ${s.unmeasured.map(u => `${u.label} (${u.reason || 'không rõ'})`).join('; ')}.`) : ''}
    ${facts ? `<ul class="rw-list">${facts}</ul>` : ''}
    ${s.groups.map(g => rwGroupHtml(s, g)).join('')}
    ${s.notes.length ? `<div class="sp-h" role="heading" aria-level="4">Ghi chú</div><ul class="rw-list">${s.notes.map(n => `<li class="muted-sub">${esc(n)}</li>`).join('')}</ul>` : ''}`;
}

function rwBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  mount.addEventListener('input', (e) => {
    if (e.target.id !== 'rwQ') return;
    rwState.q = e.target.value;
    uiSetHashParams({ q: rwState.q.trim() });
    uiSearchRedraw(rwState, e.target, () => rwRender(mount, 'pick'));
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#rwList')) uiListKeys(e, 'rwKey', rwState.sel, (k) => rwOpen(k, false, true), () => uiFocusDetail('#rwDetail'));
  });
  mount.addEventListener('click', (e) => {
    const rep = e.target.closest('[data-rw-report]');
    if (rep) {
      const fmt = rep.dataset.rwReport;
      ({ pdf: api.ransomware.reportPdf, xlsx: api.ransomware.reportXlsx })[fmt].download({}, `ICO_San_sang_ransomware.${fmt}`).catch(err => uiFail('Chưa tải được báo cáo sẵn sàng ransomware', err));
      return;
    }
    const lst = e.target.closest('[data-rw-list]');
    if (lst) { rwExport(lst); return; }
    if (e.target.closest('[data-rw-reload]')) { rwState.data = null; renderRansomwareView(); return; }
    if (e.target.closest('[data-rw-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (e.target.closest('[data-rw-clear]')) {      // the open system stays; the filter goes
      rwState.q = '';
      uiSetHashParams({ q: '' });
      rwRender(mount, 'keep');
      return;
    }
    if (e.target.closest('[data-rw-all]')) {      // focus goes to the first row that was hidden
      const n = mount.querySelectorAll('[data-rw-pick]').length;
      rwState.all = true;
      rwRender(mount, 'keep');
      mount.querySelectorAll('[data-rw-pick]')[n]?.focus();
      return;
    }
    const pick = e.target.closest('[data-rw-pick]');
    if (pick) { rwOpen(pick.dataset.rwPick, true, true); $('#rwDetail').closest('.hm-split').scrollIntoView({ block: 'nearest' }); return; }
    const row = e.target.closest('[data-rw-key]');
    if (row && !e.target.closest('a')) rwOpen(row.dataset.rwKey, true);
  });
}
