/* =========================================================
   Vận hành → Phần cứng (ICO v2 G4c): Dell OME servers, list → detail.
   List: overall status (OME rollup, failing parts, disks predicting failure, firmware behind the baseline),
   Dell warranty vs Opex, host / systems / VMs from the CI registry. Filters: status, model, warranty ending within
   N days, owner (global owner filter, G2c — added by apiRequest / uiDownload).
   Layout (P1c): one card — filter bar + list left, the server's detail in the right pane (a sheet on phones); deep link ?s=<source>&d=<id>
   (a server outside the filter / the first 1.000 rows still shows, no row selected, with a "Xoá lọc" note).
   Data: hardware, hardware/servers/<source>/<device>, hardware/report.pdf|xlsx.
   ========================================================= */
const hwState = { chart: null, data: null, error: null, status: '', model: '', days: '', q: '', sel: '', link: '', dseq: 0, detail: null };
const HW_DAYS = [['', 'Mọi hạn bảo hành'], ['30', 'Hết trong 30 ngày'], ['90', 'Hết trong 90 ngày'], ['180', 'Hết trong 180 ngày'], ['365', 'Hết trong 1 năm']];
const HW_OPEX = { active: ['ok', 'AN TOÀN', 'Còn hiệu lực'], planned: ['warn', 'THEO DÕI', 'Chưa bắt đầu'], expired: ['bad', 'CẢNH BÁO', 'Đã hết hạn'], none: ['na', 'Chưa có Opex'] };

function hwQuery() {
  const p = new URLSearchParams();
  if (hwState.status) p.set('status', hwState.status);
  if (hwState.model) p.set('model', hwState.model);
  if (hwState.days) p.set('warrantyDays', hwState.days);
  return p.toString();
}

async function hwLoad(onFresh) {
  try { hwState.data = await api.hardware.servers({ query: hwQuery(), cache: { onFresh } }); hwState.error = null; }
  catch (err) { hwState.error = err.message; }
}

const HW_URL = [['status', 'status'], ['model', 'model'], ['days', 'days'], ['q', 'q']];
const hwSyncUrl = () => uiSetHashParams(Object.fromEntries(HW_URL.map(([k, f]) => [k, String(hwState[f]).trim()])));

async function renderHardwareView() {
  const mount = $('#hardwareMount');
  if (!mount) return;
  hwBind(mount);
  const q = uiHashParams(), urlKey = q.get('s') && q.get('d') ? `${q.get('s')}|${q.get('d')}` : '';
  const how = uiListEntry(hwState, urlKey);
  for (const [k, f] of HW_URL) if (q.has(k)) hwState[f] = q.get(k);     // list filters: ?status= ?model= ?days= ?q=
  const keep = uiSheetKeep(mount);
  hwState.detail = null;      // a page entry / fresh data / sync: the cached detail may be stale (a filter change keeps it)
  mount.innerHTML = uiLoading();
  await hwLoad(apiFreshRedraw(mount, renderHardwareView));
  hwRender(mount, how, keep);
}

function hwLevel(level) { const [tone, text] = UI_LEVELS[level] || UI_LEVELS.info; return uiPill(tone, text); }
/* The server's overall level is hardware only: it says so, and an expired Dell warranty is a pill of its own (never part of the level). */
function hwOverall(level) { return `<span class="hw-pill">Phần cứng ${hwLevel(level)}</span>`; }
function hwWarrantyPill(w) { return w && w.daysLeft != null && w.daysLeft < 0 ? `<span class="hw-pill">Hết bảo hành ${uiPill('warn', 'THEO DÕI')}</span>` : ''; }

function hwWarrantyCell(w) {
  if (!w || !w.dellEnd) return '<span class="muted-sub">Chưa có dữ liệu</span>';
  const d = w.daysLeft;
  const note = d < 0 ? `hết ${fmtInt(-d)} ngày trước` : `còn ${fmtInt(d)} ngày`;
  return `${esc(uiDate(w.dellEnd))}<span class="muted-sub">${esc(note)}</span>`;
}

function hwOpexCell(w) {
  if (!w) return '—';
  const [tone, word, text] = HW_OPEX[w.opexState] || HW_OPEX.none;
  return `${w.opexCode ? `<span class="mono">${esc(w.opexCode)}</span>` : uiPill(tone, word, text)}${w.opexEnd ? `<span class="muted-sub">hết ${esc(uiDate(w.opexEnd))}</span>` : ''}`;
}

/* Dell warranty ends per quarter (this + next 7), then later / unknown so the bars add up to the list: the list already loaded, same rows as the table below. */
const HW_LATER = 9, HW_UNKNOWN = 10;      // bar indexes: "Sau 2 năm", "Không rõ"
const hwQIdx = (iso) => Number(iso.slice(0, 4)) * 4 + Math.floor((Number(iso.slice(5, 7)) - 1) / 3);
function hwWarrantyQuarters(list) {
  const q0 = hwQIdx(uiTodayVn());   // Vietnam date, like the backend's daysLeft
  const labels = ['Đã hết', ...Array.from({ length: 8 }, (_, i) => `Q${(q0 + i) % 4 + 1}/${Math.floor((q0 + i) / 4)}`), 'Sau 2 năm', 'Không rõ'], data = labels.map(() => 0);
  for (const i of list) {
    const e = i.warranty && i.warranty.dellEnd;
    if (!e) { data[HW_UNKNOWN]++; continue; }
    const k = i.warranty.daysLeft < 0 ? 0 : hwQIdx(e) - q0 + 1;
    data[Math.min(k, HW_LATER)]++;
  }
  return { labels, data };
}

function hwDrawWarranty(list) {
  if (hwState.chart) { hwState.chart.destroy(); hwState.chart = null; }
  const el = $('#hwChartWarranty');
  if (!el) return;
  const { labels, data } = hwWarrantyQuarters(list);
  hwState.chart = uiChart(el, () => {
    const c = chartPalette();
    return { type: 'bar', data: { labels, datasets: [{ label: 'Số máy chủ', data, backgroundColor: labels.map((l, i) => i >= HW_LATER ? c.other : chartSeriesColor(0, c)) }] },
      options: uiChartBase(c, { animation: false, plugins: { legend: { display: false } },
        scales: { x: { ticks: { color: c.axis }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: c.axis, precision: 0 }, grid: { color: c.grid } } } }) };
  });
}

/* Names the worst server and why (items come worst first from the server); at most two numbers, the rest is in the KPI strip. */
function hwVerdict(s, items) {
  const lv = s.byLevel.crit || s.disksPredictive ? 'crit' : s.byLevel.bad ? 'bad' : s.byLevel.warn || s.firmwareBehind || s.warrantyExpired ? 'warn' : 'ok';
  const meta = `${fmtInt(s.servers)} máy chủ`;
  const say = (text) => uiVerdict(lv, meta, text, [], 'Kết luận máy chủ');
  if (lv === 'ok') return say(`${fmtInt(s.servers)} máy chủ đều AN TOÀN.`);
  const hit = items.find(i => i.level !== 'ok'), issues = s.byLevel.crit + s.byLevel.bad + s.byLevel.warn;
  const why = hit && (hit.reasons.find(r => !r.startsWith('Trạng thái OME')) || hit.reasons[0] || (UI_LEVELS[hit.level] || UI_LEVELS.info)[1]).replace(/[.\s]+$/, '');
  // the OME message is English: the sentence names the failing part in Vietnamese, the raw text stays in the server's detail
  const part = why && /^([^:]{2,40}):/.exec(why);
  if (hit) return say(`${hit.name}: ${part ? `lỗi ${part[1].toLowerCase()}` : why}.${issues > 1 ? ` Còn ${fmtInt(issues - 1)} máy khác cần xử lý phần cứng.` : ''}`);
  const old = items.filter(i => i.warranty && i.warranty.daysLeft < 0).sort((a, b) => a.warranty.daysLeft - b.warranty.daysLeft);
  if (!old.length) return say('Có máy chủ cần theo dõi.');
  return say(`Phần cứng không lỗi, nhưng ${old[0].name} đã hết bảo hành Dell ${fmtInt(-old[0].warranty.daysLeft)} ngày.${old.length > 1 ? ` Còn ${fmtInt(old.length - 1)} máy khác cũng đã hết.` : ''}`);
}

/* how: 'deep' = entered with ?s=&d= naming another server (keep it, phones open the sheet), 'pick' = keep the open one while it is listed, else the first (wide screens),
   'keep' = after an action on the open server: keep it even outside the list (D7). */
function hwRender(mount, how, keep = uiSheetKeep(mount)) {
  if (how === 'deep') hwState.link = '';
  if (hwState.error) { mount.innerHTML = uiError(hwState.error); keep(); return; }
  const d = hwState.data, s = d.summary;
  if (!d.configured) {
    mount.innerHTML = `<section class="panel">${uiIsAdmin()
      ? uiEmpty('Chưa có nguồn Dell OpenManage Enterprise — thêm ở Nguồn dữ liệu → “Thêm nguồn”.', '<button class="btn btn-secondary btn-sm" type="button" data-nav-link="set-sources">Mở Nguồn dữ liệu</button>')
      : uiEmpty('Chưa có nguồn Dell OpenManage Enterprise — quản trị viên thêm ở Cài đặt → Nguồn dữ liệu.')}</section>`;
    return;
  }
  const q = hwState.q.trim().toLowerCase();
  const list = (q ? d.items.filter(i => [i.name, i.serviceTag, i.model, i.idracIp, ...i.hosts.map(h => h.name), ...i.systems.map(x => x.code)]
    .some(x => String(x || '').toLowerCase().includes(q))) : d.items.slice()).sort((a, b) => uiLevelCmp(a.level, b.level));      // worst first: the wide screen opens it
  const rows = list.slice(0, 1000).map((i, n) => {
    const w = i.warranty && i.warranty.dellEnd ? `Bảo hành Dell ${i.warranty.daysLeft < 0 ? `hết ${fmtInt(-i.warranty.daysLeft)} ngày trước` : `còn ${fmtInt(i.warranty.daysLeft)} ngày`}` : '';
    // one level per row (hardware); an ended warranty is a reason in words, not a second mark
    const why = i.reasons.length ? `${i.reasons[0]}${i.reasons.length > 1 ? ` (+${fmtInt(i.reasons.length - 1)})` : ''}` : '';
    const note = [why, why && !(i.warranty && i.warranty.daysLeft < 0) ? '' : w].filter(Boolean).join(' · ');
    return `<li class="hm-row" role="option" id="hw-${n}" data-hw-key="${esc(i.sourceKey)}|${esc(i.deviceId)}" aria-selected="false">
      <span class="hm-lv lv-${esc(i.level)}" aria-hidden="true"></span><span class="hm-t">${esc(i.name)}</span>
      <span class="hm-r"><b>${esc((UI_LEVELS[i.level] || UI_LEVELS.info)[1])}</b>Phần cứng</span>
      <span class="hm-m">${esc([i.serviceTag, i.model].filter(Boolean).join(' · '))}${note ? `<span class="muted-sub">${esc(note)}</span>` : ''}</span></li>`;
  }).join('');
  const src = d.sources.filter(x => !x.never).map(x => `${x.name}: ${x.capturedAt ? `đồng bộ ${uiDateTime(x.capturedAt, 'short')}` : 'chưa có dữ liệu'}${x.baselineConfigured === false ? ' · chưa cấu hình baseline firmware' : ''}`).join(' · ');
  /* Sources not synced yet / failing / partly read: one box, each with its state pill, sync button for the admin. */
  const issues = d.sources.filter(x => x.never || x.lastError || x.lastWarning).map(x => x.never
    ? `<li>${uiPill('na', 'Chưa đồng bộ')} <b>${esc(x.name)}</b> — chưa đọc lần nào; dữ liệu có sau vòng đồng bộ kế tiếp${uiIsAdmin() ? ' hoặc khi bấm Đồng bộ ngay' : ''}.</li>`
    : x.lastError ? `<li>${uiPill('crit', 'VƯỢT NGƯỠNG', 'Lỗi kết nối')} <b>${esc(x.name)}</b> — ${esc(uiDateTime(x.lastErrorAt, 'short'))}: ${esc(x.lastError)}${x.capturedAt ? ' Đang hiện dữ liệu lần đọc được gần nhất.' : ''}</li>`
    : `<li>${uiPill('warn', 'THEO DÕI', 'Đọc thiếu')} <b>${esc(x.name)}</b> — ${esc(x.lastWarning)}</li>`).join('');
  const notes = issues ? `<div class="insight-box hw-src-box"><ul class="hw-src-issues">${issues}</ul>
      ${uiIsAdmin() && d.sources.some(x => x.never || x.lastError) ? '<button class="btn btn-secondary btn-sm" type="button" data-hw-sync><i data-lucide="refresh-cw"></i>Đồng bộ ngay</button>' : ''}</div>` : '';
  const bar = uiListBar({ qAttr: 'id="hwQ"', q: hwState.q, placeholder: 'Tên, service tag, host, hệ thống…',
    extra: `${uiSelectField('hwStatus', 'Trạng thái', `${uiOption('', 'Mọi trạng thái', hwState.status)}${['crit', 'bad', 'warn', 'ok'].map(l => uiOption(l, UI_LEVELS[l][1], hwState.status)).join('')}`, 'hw-filter')}
      <details class="ui-listbar-more"${hwState.model || hwState.days ? ' open' : ''}><summary>Lọc thêm</summary><div class="ui-listbar-more-body">
      ${uiSelectField('hwModel', 'Model', `${uiOption('', 'Mọi model', hwState.model)}${d.models.map(m => uiOption(m, m, hwState.model)).join('')}`, 'hw-filter')}
      ${uiSelectField('hwDays', 'Hạn bảo hành Dell', HW_DAYS.map(([v, t]) => uiOption(v, t, hwState.days)).join(''), 'hw-filter')}</div></details>` });
  const rule = `Trạng thái tổng = mức xấu nhất của trạng thái OME, linh kiện lỗi, ổ dự báo hỏng (VƯỢT NGƯỠNG) và firmware lệch baseline (THEO DÕI).${d.opexDetail ? '' : ' Mã Opex cần quyền xem Chi phí.'}`;
  mount.innerHTML = `${d.ownerScope ? uiNote(d.ownerScope) : ''}${notes}
    ${uiListPage({ verdict: hwVerdict(s, d.items), title: `Máy chủ ${uiInfo(src || 'Chưa có dữ liệu đồng bộ.', 'Nguồn dữ liệu máy chủ')}`,
      actions: uiPhoneFold(`<button class="btn btn-secondary btn-sm" type="button" data-hw-dl="pdf"><i data-lucide="file-text"></i>Xuất PDF</button>
        <button class="btn btn-secondary btn-sm" type="button" data-hw-dl="xlsx"><i data-lucide="sheet"></i>Xuất Excel</button>`, { label: 'Thao tác' }), bar,
      split: `<section class="hm-split hm-sheet cp-split" data-sel-param="s,d" aria-label="Máy chủ vật lý"><div class="hm-list">
        ${rows ? `<ul class="hm-rows" id="hwList" role="listbox" tabindex="0" aria-label="Máy chủ vật lý">${rows}</ul>` : s.inScope ? uiNoMatch(s.inScope, 'data-hw-none', 'máy chủ') : uiEmpty('Không có máy chủ khớp bộ lọc.')}
        <p class="hm-hint"><span>${fmtInt(list.length)} / ${fmtInt(s.inScope)} máy chủ${list.length > 1000 ? ' (hiện 1.000 dòng đầu)' : ''} ${uiInfo(rule, 'Cách tính trạng thái tổng')}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
        <div class="hm-detail" id="hwDetail" aria-live="polite">${uiEmpty('Chọn một máy chủ ở danh sách bên trái.')}</div></section>` })}
    ${uiKpiStrip([
      { label: 'Máy chủ', value: uiNumber(s.servers), sub: `${uiNumber(s.vmsOn)} VM đang chạy` },
      { label: 'Cần xử lý', value: uiNumber(s.byLevel.crit + s.byLevel.bad + s.byLevel.warn), sub: [[s.byLevel.crit, 'vượt ngưỡng'], [s.byLevel.bad, 'cảnh báo'], [s.byLevel.warn, 'theo dõi']].filter(p => p[0]).map(p => `${uiNumber(p[0])} ${p[1]}`).join(' · ') || 'Không có',
        status: uiLevelStatus(s.byLevel) },
      { label: 'Ổ dự báo hỏng', value: uiNumber(s.disksPredictive), sub: 'SMART', status: s.disksPredictive ? { cls: 'crit', text: 'VƯỢT NGƯỠNG' } : undefined },
      { label: 'Firmware lệch', value: uiNumber(s.firmwareBehind), sub: 'so baseline OME' },
      { label: 'Hết bảo hành Dell', value: uiNumber(s.warrantyExpired), sub: `${uiNumber(s.warrantyExpiring90)} hết trong 90 ngày` },
    ])}
    ${list.length ? `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Hết bảo hành Dell theo quý</div>
      <p class="panel-sub">Bao nhiêu máy hết bảo hành Dell trong 2 năm tới, quý nào dồn nhiều? Cột “Đã hết” là máy đã quá hạn; “Sau 2 năm” và “Không rõ” (chưa có dữ liệu bảo hành) để tổng cột bằng số máy trong danh sách.</p></div></div>
      <div class="chart-wrap chart-wrap-split"><canvas id="hwChartWarranty" role="img" aria-label="Số máy chủ hết bảo hành Dell theo quý"></canvas></div></section>` : ''}`;
  refreshIcons();
  hwDrawWarranty(list);
  hwState.sel = uiListSettle('#hwList', 'hwKey', hwState.sel, how === 'pick', keep);
  if (hwState.sel) hwOpen(hwState.sel, how === 'deep');
}

/* Show one server in the pane (phones: the sheet). A late answer of an older pick is dropped (dseq). */
async function hwOpen(key, open, focus) {
  const at = key.lastIndexOf('|'), src = key.slice(0, at), dev = Number(key.slice(at + 1));
  const pane = uiPaneOpen({ detail: '#hwDetail', list: '#hwList', attr: 'hwKey', key, params: { s: src, d: String(dev) }, open, focus, back: 'data-hw-back' });
  if (!pane) return;
  const { box, out, bar } = pane;
  hwState.sel = key;
  const seq = ++hwState.dseq;
  let det = hwState.detail && hwState.detail.key === key ? hwState.detail.data : null;
  if (!det) {
    box.innerHTML = `${bar}${uiLoading()}`;
    try { det = await api.hardware.serverDetail(src, dev); }
    catch (err) { if (seq === hwState.dseq) { box.innerHTML = `${bar}${uiError(err.message)}`; refreshIcons(); } return; }
    if (seq !== hwState.dseq) return;
    hwState.detail = { key, data: det };
  }
  box.innerHTML = `${bar}${out ? uiOutOfList(hwState.data.items.some(i => `${i.sourceKey}|${i.deviceId}` === key) ? 'data-hw-clear' : '') : ''}${hwDetailHtml(det)}`;
  refreshIcons();
}

function hwDetailHtml(d) {
  const h = (label) => `<div class="sp-h" role="heading" aria-level="4">${label}</div>`;
  const table = (label, head, rows, empty) => rows.length
    ? `<div class="table-scroll" role="region" tabindex="0" aria-label="${esc(label)}"><table class="data-table"><thead><tr>${head.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
       <tbody>${rows.join('')}</tbody></table></div>` : uiNote(empty);
  const w = d.warranty || {};
  const idrac = d.idracUrl ? `<a href="${esc(d.idracUrl)}" target="_blank" rel="noopener noreferrer">${esc(d.idracIp)}</a>` : esc(d.idracIp || '—');
  const subs = d.subsystems.map(x => `<tr><td>${esc(x.subsystemText || x.subsystem)}</td><td>${hwLevel(x.status)}</td><td class="wrap">${esc(x.detail || '—')}</td></tr>`);
  const badDisk = (x) => (x.predictiveFailure ? 2 : x.status && x.status !== 'ok' ? 1 : 0);      // a failing disk first: it is why the page was opened
  const disks = [...d.disks].sort((a, b) => badDisk(b) - badDisk(a)).map(x => `<tr><td class="wrap">${esc(x.slot)}</td><td>${esc(x.model || '—')}<span class="muted-sub">${esc(x.serial || '')}</span></td>
      <td>${esc(x.media || '—')}</td><td class="num">${x.sizeGB != null ? `${uiNumber(x.sizeGB, 0)} GB` : '—'}</td>
      <td>${x.predictiveFailure ? uiPill('crit', 'VƯỢT NGƯỠNG', 'Dự báo hỏng') : hwLevel(x.status)}</td></tr>`);
  const parts = d.parts.map(x => `<tr><td>${esc(x.kindText)}</td><td>${esc(x.name)}</td><td>${esc(x.model || '—')}<span class="muted-sub">${esc(x.serial || '')}</span></td>
      <td>${esc(x.detail || '—')}</td><td>${hwLevel(x.status)}</td></tr>`);
  const fwTone = { ok: ['ok', 'AN TOÀN'], upgrade: ['warn', 'THEO DÕI'], downgrade: ['warn', 'THEO DÕI'] };
  const fw = d.firmwareRows.map(x => `<tr><td class="wrap">${esc(x.component)}</td><td class="mono">${esc(x.version || '—')}</td>
      <td class="mono">${esc(x.baselineVersion || '—')}</td><td>${fwTone[x.compliance] ? uiPill(fwTone[x.compliance][0], fwTone[x.compliance][1], x.complianceText) : uiTag(x.complianceText)}</td></tr>`);
  const warr = d.warranties.map(x => `<tr><td>${esc(x.serviceLevel || '—')}</td><td>${esc(uiDate(x.start))}</td><td>${esc(uiDate(x.end))}</td></tr>`);
  const vms = d.vms.map(v => `<tr><td>${uiEntityLink('vm', v.name, v.vcenterKey, false)}</td><td class="mono">${esc(v.ip || '—')}</td><td>${esc(v.system || '—')}</td>
      <td>${uiPower(v.powerOn)}</td></tr>`);
  const sevTone = { crit: 'crit', bad: 'bad', warn: 'warn', info: 'na' };
  const alerts = d.alerts.map(a => `<tr><td>${esc(uiDateTime(a.at, 'short'))}</td><td>${uiPill(sevTone[a.severity] || 'na', (UI_LEVELS[a.severity] || UI_LEVELS.info)[1])}</td>
      <td>${esc(a.category || '—')}</td><td class="wrap">${esc(a.message || '—')}<span class="muted-sub">${esc(a.messageId || '')}</span></td></tr>`);
  const baseline = d.source && d.source.baselineConfigured === false ? uiNote('OME chưa cấu hình baseline firmware — chưa so được phiên bản.') : '';
  return `${uiDetailHead(esc(d.name), esc([d.serviceTag, d.model, d.powerText].filter(Boolean).join(' · ')), `${hwOverall(d.level)} ${hwWarrantyPill(w)}`)}
    ${uiDetailActions(d.serviceTag ? `<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref('server', d.serviceTag))}"><i data-lucide="box"></i>Mở thẻ Kiểm kê ${esc(d.serviceTag)}</a>` : '')}
    ${d.reasons && d.reasons.length ? `<ul class="en-links">${d.reasons.map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    ${uiDl([['Service tag', esc(d.serviceTag || '—')], ['iDRAC', idrac], ['Hệ điều hành', esc(d.os || '—')], ['Hostname', esc(d.osHostname || '—')],
            ['Kiểm kê cuối', esc(uiDateTime(d.lastInventoryAt))], ['Nguồn OME', esc(d.source ? d.source.name : '—')]])}
    ${h('Sức khoẻ phân hệ')}
      ${table('Sức khoẻ phân hệ', ['Phân hệ', 'Trạng thái', 'Chi tiết'], subs, d.reasons && d.reasons.length ? 'OME không báo lỗi ở phân hệ nào; lý do của mức trên nằm ở các mục dưới.' : 'Mọi phân hệ bình thường (OME chỉ báo chi tiết khi có bất thường).')}
    ${h(`Ổ đĩa (${fmtInt(d.disks.length)})`)}
      ${table('Ổ đĩa', ['Vị trí', 'Model · SN', 'Loại', 'Dung lượng', 'Trạng thái'], disks, 'Chưa có inventory ổ đĩa.')}
    ${h('Bộ nguồn, RAID, RAM')}
      ${table('Linh kiện', ['Loại', 'Tên', 'Model · SN', 'Thông số', 'Trạng thái'], parts, 'Chưa có inventory linh kiện.')}
    ${h('Firmware so baseline')}${baseline}
      ${table('Firmware', ['Linh kiện', 'Phiên bản', 'Baseline', 'So baseline'], fw, 'Chưa có inventory firmware.')}
    ${h('Bảo hành Dell ↔ Opex')}
      ${uiDl([['Bảo hành Dell đến', hwWarrantyCell(w)], ['Opex bảo hành', hwOpexCell(w)],
            ['Chênh lệch', w.case ? `${uiLevelPill(w.caseLevel === 'crit' ? 'crit' : 'warn')}<span class="muted-sub">${esc(w.caseLabel)} · <span class="mono">${esc(w.code)}</span></span>` : 'Không có']])}
      ${table('Gói bảo hành Dell', ['Gói', 'Từ', 'Đến'], warr, 'OME chưa có dữ liệu bảo hành Dell của máy này.')}
    ${h('Host, hệ thống và VM chạy trên máy')}
      ${uiDl([['Host ảo hoá', d.hosts && d.hosts.length ? d.hosts.map(x => `${uiEntityLink('host', x.name, x.vcenterKey, false)}${x.matchedBy === 'hostname' ? ' ' + uiTag('ghép theo tên') : ''}`).join(', ') : 'Không có (bare-metal)'],
            ['Hệ thống', d.systems && d.systems.length ? d.systems.map(x => `${uiSystemLink(x.id, `${x.code} — ${x.name}`)} (mức ${esc(x.criticality)})`).join('<br>') : '—']])}
      ${table('VM', ['VM', 'IP', 'Hệ thống', 'Bật / tắt'], vms, 'Không có VM chạy trên máy này.')}
      ${d.vmsTruncated ? '<p class="muted-sub">Danh sách VM đã rút gọn.</p>' : ''}
    ${h('Alert phần cứng gần đây')}
      ${table('Alert phần cứng', ['Thời điểm', 'Mức', 'Nhóm', 'Nội dung'], alerts, 'Không có alert phần cứng.')}`;
}

function hwBind(mount) {
  if (mount.dataset.bound) return;
  mount.dataset.bound = '1';
  const reload = async () => { const keep = uiSheetKeep(mount); await hwLoad(); hwRender(mount, 'pick', keep); };
  mount.addEventListener('change', (e) => {
    const f = { hwStatus: 'status', hwModel: 'model', hwDays: 'days' }[e.target.id];
    if (!f) return;
    hwState[f] = e.target.value;
    hwSyncUrl();
    reload();
  });
  mount.addEventListener('input', (e) => {
    if (e.target.id !== 'hwQ') return;
    hwState.q = e.target.value;
    hwSyncUrl();
    uiSearchRedraw(hwState, e.target, () => hwRender(mount, 'pick'));
  });
  mount.addEventListener('keydown', (e) => {
    if (e.target.closest('#hwList')) uiListKeys(e, 'hwKey', hwState.sel, (k) => hwOpen(k, false, true), () => uiFocusDetail('#hwDetail'));
  });
  mount.addEventListener('click', (e) => {
    if (e.target.closest('[data-hw-none]')) {
      Object.assign(hwState, { q: '', status: '', model: '', days: '' });
      hwSyncUrl();
      reload();
      return;
    }
    const dl = e.target.closest('[data-hw-dl]');
    if (dl) {
      const f = dl.dataset.hwDl;
      ({ pdf: api.hardware.reportPdf, xlsx: api.hardware.reportXlsx })[f].download({ query: hwQuery() }, `ICO_Suc_khoe_phan_cung.${f}`).catch(err => uiFail('Chưa xuất được báo cáo phần cứng', err));
      return;
    }
    if (e.target.closest('[data-hw-back]')) { uiSheet(e.target.closest('.hm-split'), false); return; }
    if (e.target.closest('[data-hw-clear]')) {      // the open server stays; the filters go
      Object.assign(hwState, { status: '', model: '', days: '', q: '' });
      hwSyncUrl();
      const keep = uiSheetKeep(mount);
      hwLoad().then(() => hwRender(mount, 'keep', keep));
      return;
    }
    const sb = e.target.closest('[data-hw-sync]');
    if (sb && typeof syncAllSources === 'function') {
      sb.disabled = true;
      sb.textContent = 'Đang đồng bộ…';
      syncAllSources().then(r => { if (r.failed) uiAlert(r.message); renderHardwareView(); })
        .catch(err => { uiFail('Chưa đồng bộ được', err); sb.disabled = false; sb.textContent = 'Đồng bộ ngay'; });
      return;
    }
    const row = e.target.closest('[data-hw-key]');
    if (row && !e.target.closest('a')) hwOpen(row.dataset.hwKey, true);
  });
}
