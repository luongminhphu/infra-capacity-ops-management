/* =========================================================
   Tài sản & Tuân thủ → Bảo mật & tuân thủ → Sẵn sàng ransomware (#/security/ransomware, chi tiết ?id=N).
   Số liệu từ ransomware (ransomware/service.py) — cùng nguồn với PDF / Excel. Chỉ dùng dữ liệu ICO đã có.
   "Chưa đủ dữ liệu" là một trạng thái, không phải lỗi: thẻ trung tính, không dùng mức.
   ========================================================= */
const rwState = { seq: 0, data: null, key: '', at: 0 };
const RW_REUSE_MS = 60000;      // the list is reused for the detail and for the way back, for this long and the same owner filter
const RW_SOURCES = { backup: 'NetBackup', sophos: 'Sophos Central', pmp: 'Patch Manager Plus', baseline: 'Cấu hình host (vCenter)' };
const RW_NO_DATA = 'Chưa đủ dữ liệu';
const RW_FILES = '<button class="btn btn-secondary btn-sm" type="button" data-rw-report="pdf"><i data-lucide="file-text"></i>PDF</button><button class="btn btn-secondary btn-sm" type="button" data-rw-report="xlsx"><i data-lucide="sheet"></i>Excel</button>';

const rwScore = (x) => (x == null ? '' : uiNumber(x, 1));
const rwGroup = (s, key) => s.groups.find(g => g.key === key) || {};
/* One score cell of a system or a group ({score, level}): the number with its level when there is one, else the neutral "no data" tag. */
const rwCell = (x) => (x.score == null ? uiTag(RW_NO_DATA) : `${uiLevelPill(x.level)} <b class="num">${rwScore(x.score)}</b>`);
const rwOverall = (s) => (s.noVms ? uiTag('Không có VM đang bật') : rwCell(s));
const rwCover = (s) => `Đo được ${uiNumber(s.coverage.measured)} / ${uiNumber(s.coverage.applicable)}`;
function rwTopReason(s) {
  if (s.unmeasured.length) return `${s.unmeasured[0].label}: ${s.unmeasured[0].reason || 'chưa đo được'}`;
  const weak = s.components.filter(c => c.state === 'measured' && c.p < 1).sort((a, b) => a.p - b.p)[0];
  return weak ? `${weak.label}: ${uiNumber(weak.p * 100, 0)} % đạt` : UI_DASH;
}

async function renderRansomwareView() {
  const mount = $('#ransomwareMount');
  if (!mount) return;
  const seq = ++rwState.seq;
  const id = Number(uiHashParams().get('id')) || 0;
  mount.innerHTML = uiLoading();
  try {
    const key = JSON.stringify(ownerScope.value);
    const cached = rwState.data && rwState.key === key && Date.now() - rwState.at < RW_REUSE_MS ? rwState.data : null;
    const row = id && cached ? cached.systems.find(x => x.id === id) : null;
    let d = row ? { ...row, sources: cached.sources, notes: [...row.notes, ...cached.notes], ownerScope: cached.ownerScope } : null;
    if (!d && id) d = await api.ransomware.one(id);
    if (!d) d = cached || await api.ransomware.report();
    if (seq !== rwState.seq) return;
    if (!id) Object.assign(rwState, { data: d, key, at: cached === d ? rwState.at : Date.now() });
    mount.innerHTML = id ? rwDetailHtml(d) : rwListHtml(d);
    if (!id) { bindSortableHeaders('rwTable', 'ransomware', rwDraw); highlightSortHeaders('rwTable', 'ransomware'); }
  } catch (err) { if (seq === rwState.seq) mount.innerHTML = uiError(err.message); return; }
  refreshIcons();
}

/* ---------------- list ---------------- */
function rwSourcesHtml(sources) {
  const bad = Object.entries(sources).filter(([, s]) => !s.ok);
  if (!bad.length) return '';
  return uiNote(`Nguồn chưa đo được: ${bad.map(([k, s]) => `${RW_SOURCES[k] || k} (${s.reason || 'không rõ'})`).join('; ')}. Thành phần dùng nguồn này ghi “chưa đo được”, không tính là đạt.`, 'warn');
}

function rwRowsHtml(d) {
  const val = (s, k) => ({ name: s.name, crit: s.criticality ?? 99, recover: rwGroup(s, 'recover').score ?? -1, prevent: rwGroup(s, 'prevent').score ?? -1,
    score: s.score ?? -1, cover: s.coverage.measured / (s.coverage.applicable || 1) })[k] ?? '';
  return applySort(d.systems, 'ransomware', val).map(s => `<tr><td><a href="#/security/ransomware?id=${s.id}"><strong>${esc(s.name)}</strong></a><span class="muted-sub">${esc(s.code)}</span></td>
      <td>${s.criticalityLabel ? esc(s.criticalityLabel) : UI_DASH}</td><td>${rwCell(rwGroup(s, 'recover'))}</td>
      <td>${rwCell(rwGroup(s, 'prevent'))}</td><td>${rwOverall(s)}</td><td>${esc(rwCover(s))}</td><td>${esc(rwTopReason(s))}</td></tr>`).join('') || uiEmptyRow(7, 'Chưa có hệ thống nào.');
}
function rwDraw() { $('#rwBody').innerHTML = rwRowsHtml(rwState.data); }

function rwListHtml(d) {
  const m = d.summary;
  const th = (k, t) => `<th data-key="${k}">${t}</th>`;
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Sẵn sàng chống ransomware</div>
      <p class="panel-sub">Nếu bị ransomware, hệ thống có khôi phục được không và có dễ bị lây không: backup bất biến, RPO, diễn tập, Sophos, agent vá, SSH / Shell trên host.
        Chỉ dùng dữ liệu ICO đã có, không quét thêm hạ tầng.</p></div><div class="panel-toolbar">${RW_FILES}</div></div>
      ${d.ownerScope ? `<p class="muted-sub">${esc(d.ownerScope)}</p>` : ''}
      ${uiKpiStrip([{ label: 'Hệ thống', value: uiNumber(m.systems) }, { label: 'Sẵn sàng', value: uiNumber(m.ready), sub: 'mức AN TOÀN' },
        { label: 'Cần chú ý', value: uiNumber(m.attention), sub: 'dưới mức AN TOÀN' }, { label: RW_NO_DATA, value: uiNumber(m.noData) }, { label: 'Không có VM đang bật', value: uiNumber(m.noVms) }])}
      ${rwSourcesHtml(d.sources)}
      <div class="table-scroll" role="region" tabindex="0" aria-label="Điểm sẵn sàng ransomware theo hệ thống"><table class="data-table" id="rwTable"><thead><tr>
        ${th('name', 'Hệ thống')}${th('crit', 'Quan trọng')}${th('recover', 'Khôi phục')}${th('prevent', 'Chống lây')}${th('score', 'Điểm chung')}${th('cover', 'Độ phủ')}<th>Lý do chính</th></tr></thead>
        <tbody id="rwBody">${rwRowsHtml(d)}</tbody></table></div>
      <ul class="rw-list">${d.notes.map(n => `<li class="muted-sub">${esc(n)}</li>`).join('')}</ul></section>`;
}

/* ---------------- detail ---------------- */
function rwStateHtml(c) {
  if (c.state === 'measured') return `${uiNumber(c.p * 100, 0)} % đạt`;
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
  const rows = s.components.filter(c => c.group === g.key).map(c => `<tr><td>${esc(c.label)}${rwItemsHtml(c)}</td><td class="num">${uiNumber(c.weight)}</td>
      <td>${rwStateHtml(c)}</td><td class="num">${c.points == null ? UI_DASH : uiNumber(c.points, 1)}</td></tr>`).join('');
  return `<section class="panel"><div class="panel-head"><div class="panel-title" role="heading" aria-level="2">${esc(g.label)}</div><div>${rwCell(g)}</div></div>
    <div class="table-scroll" role="region" tabindex="0" aria-label="${esc(g.label)}"><table class="data-table"><thead><tr><th>Thành phần</th><th class="num">Trọng số</th><th>Trạng thái</th><th class="num">Điểm</th></tr></thead>
      <tbody>${rows}</tbody></table></div></section>`;
}

function rwDetailHtml(s) {
  const facts = [['ambiguous', 'VM trùng tên ở nhiều vCenter (không tính backup)'], ['exempt', 'VM miễn trừ agent'], ['sshExceptions', 'host có ngoại lệ SSH / Shell đã duyệt'],
    ['notInInventory', 'VM không thấy trong kiểm kê']].filter(([k]) => s[k]).map(([k, t]) => `<li>${uiNumber(s[k])} ${esc(t)}</li>`).join('');
  return `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(`${s.name} (${s.code})`)}</div>
      <p class="panel-sub"><a href="#/security/ransomware">← Mọi hệ thống</a> · ${esc(s.criticalityLabel ? `Mức quan trọng ${s.criticalityLabel}` : 'Chưa gán mức quan trọng')} · ${uiNumber(s.vms)} VM đang bật · ${esc(rwCover(s))} thành phần</p></div>
      <div class="panel-toolbar">${rwOverall(s)}</div></div>
      ${s.unmeasured.length ? uiNote(`Chưa đo được: ${s.unmeasured.map(u => `${u.label} (${u.reason || 'không rõ'})`).join('; ')}.`) : ''}
      ${facts ? `<ul class="rw-list">${facts}</ul>` : ''}</section>
    ${s.groups.map(g => rwGroupHtml(s, g)).join('')}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Ghi chú</div>
      <ul class="rw-list">${s.notes.map(n => `<li class="muted-sub">${esc(n)}</li>`).join('') || '<li class="muted-sub">Không có.</li>'}</ul></section>`;
}

document.addEventListener('click', (e) => {
  const rep = e.target.closest('[data-rw-report]');
  if (!rep || !$('#ransomwareMount')?.contains(rep)) return;
  const fmt = rep.dataset.rwReport;
  ({ pdf: api.ransomware.reportPdf, xlsx: api.ransomware.reportXlsx })[fmt].download({}, `ICO_San_sang_ransomware.${fmt}`).catch(err => uiAlert(err.message));
});
