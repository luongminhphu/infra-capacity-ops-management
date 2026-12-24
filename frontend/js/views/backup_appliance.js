/* Backup → Flex Appliance (N0b-2a): hardware map, capacity, instances and issues of each Veritas Flex Appliance.
   Numbers come from backend/app/flex/service.py via api.backup.flexReport / flexIssue; this file only renders them.
   Source / node can be opened from the inbox: #/backup/appliance?s=<source>&n=<node>. */

const BKA_KIND = { appliance: 'Appliance', rbods: 'RBOD', ebods: 'EBOD', jbods: 'JBOD' };
const BKA_STATE = { ok: 'Đọc bình thường', error: 'Lần đọc gần nhất lỗi', never: 'Chưa đọc lần nào', stale: 'Dữ liệu cũ' };
const BKA_PROP = { State: 'Trạng thái', Status: 'Chi tiết', Slot: 'Khe', Present: 'Có mặt' };      // what Flex calls a field
const BKA_WORD = { Power: 'Nguồn', Network: 'Mạng', Temperature: 'Nhiệt độ' };   // display only; other Flex words stay as sent
const bkaWord = (s) => BKA_WORD[s] || s;
/* Hardware states stay as Flex sent them, with the meaning after: "Failed (Lỗi)". */
const BKA_STATE_VI = { Failed: 'Lỗi', 'Not Present': 'Không có mặt', Degraded: 'Suy giảm' };
const bkaGloss = (t) => String(t ?? '').replace(/\b(Failed|Not Present|Degraded)\b(?! \()/g, (w) => `${w} (${BKA_STATE_VI[w]})`);
const BKA_ISO = /^\d{4}-\d\d-\d\dT/;

function bkaState() {
  const st = bkState();
  if (!st.app) st.app = { data: null, error: null, loading: false, seq: 0, source: '', focus: '', issue: '', openIssue: false, comps: [] };
  return st.app;
}

const bkaBytes = (n) => (n === null || n === undefined) ? '—' : n < 0 ? `−${uiBytes(-n)}` : uiBytes(n);
const bkaVal = (v) => typeof v === 'string' && BKA_ISO.test(v) ? bkDate(v) : esc(String(v));

function bkaCell(c, type, idx) {
  const lv = c.level || 'na', word = c.level ? (UI_LEVELS[c.level] || UI_LEVELS.info)[1] : 'Chưa biết';
  return `<button type="button" class="bka-cell is-${lv}" data-bka-comp="${idx}" aria-label="${esc(`${bkaWord(type)} ${c.id}: ${bkaGloss(c.state) || '—'} (${word})`)}" title="${esc(`${bkaWord(type)} ${c.id}: ${bkaGloss(c.state) || '—'}`)}">
    <span class="hm-lv lv-${lv}" aria-hidden="true"></span><span class="bka-cell-id">${esc(c.id)}</span></button>`;
}

/* The hardware grid of one node: an enclosure per block, a row per component type. The order is the order Flex answered in;
   it does not say where a part sits in the rack. */
function bkaGrid(n, g) {
  if (!n.enclosures.length) return n.hwError ? '' : uiNote('Chưa có dữ liệu linh kiện của node này — không phải là phần cứng ổn.', 'warn');
  return `<div class="bka-encl-list">${n.enclosures.map(e => `<div class="bka-encl"><div class="bka-encl-h">${esc(BKA_KIND[e.kind] || e.kind)}${e.id && e.id !== e.kind ? ` ${esc(e.id)}` : ''}</div>
    ${e.types.map(t => bkaType(t, n, g)).join('')}</div>`).join('')}</div>`;
}

/* Healthy parts are folded away; anything not "ok" (unknown included) stays on screen. */
function bkaType(t, n, g) {
  const ok = [], other = [];
  t.components.forEach(c => { g.comps.push({ c, type: t.type, node: n.name }); (c.level === 'ok' ? ok : other).push(bkaCell(c, t.type, g.comps.length - 1)); });
  return `<div class="bka-type"><div class="bka-type-h">${esc(bkaWord(t.type))} <span class="muted-sub">${uiNumber(t.components.length)}</span></div>
    ${other.length ? `<div class="bka-cells">${other.join('')}</div>` : ''}
    ${ok.length ? `<details class="bka-ok"><summary>${uiNumber(ok.length)} bình thường</summary><div class="bka-cells">${ok.join('')}</div></details>` : ''}</div>`;
}

function bkaNode(n, g) {
  const hw = n.hwError;
  const hwBox = hw ? `<div class="bka-alert" role="alert"><b>Không đọc được sức khoẻ phần cứng — mã ${esc(hw.code)}${hw.lastFailed ? ` từ ${bkDate(hw.lastFailed)}` : ''}</b>
    <p>Lỗi quạt / nguồn / ổ đĩa sẽ không được báo trong thời gian này.${n.lastResponded ? ` Phản hồi gần nhất của node: ${bkDate(n.lastResponded)}.` : ''}</p>${hw.message ? `<p class="muted-sub">${esc(hw.message)}</p>` : ''}</div>` : '';
  const stale = n.stale ? `<p class="bka-stale">${uiPill('warn', UI_LEVELS.warn[1])} Dữ liệu phần cứng cũ từ ${bkDate(n.lastCached)}; trạng thái linh kiện có thể đã đổi.</p>` : '';
  const facts = [['Serial', n.serial], ['Flex', n.version], ['Firmware', n.firmware], ['BIOS', n.bios], ['IP', n.ip], ['IPMI', n.ipmiIp]].filter(f => f[1])
    .map(f => `<span class="bka-fact"><span class="muted-sub">${f[0]}</span> <span class="mono">${esc(f[1])}</span></span>`).join('');
  return `<article class="bka-node" data-bka-node="${esc(n.name)}"><div class="bka-node-h"><div class="panel-title" role="heading" aria-level="3">${esc(n.name)}</div>${uiLevelPill(n.level)}
      ${n.lastCached ? `<span class="muted-sub">Dữ liệu phần cứng lúc ${bkDate(n.lastCached)}</span>` : ''}</div>
    <div class="bka-facts">${facts}</div>${n.error ? uiNote(`Lần đọc gần nhất lỗi (${uiDateTime(n.polledAt, 'short')}): ${n.error}`, 'warn') : ''}${n.note ? uiNote(n.note) : ''}${hwBox}${stale}${bkaGrid(n, g)}</article>`;
}

function bkaCapBar(c) {
  const scale = Math.max(100, c.allocatedPct), left = 100 / scale * 100, over = c.allocatedPct > 100;
  const label = over ? `${uiNumber(c.allocatedPct, 1, 1)}\u00a0% — vượt dung lượng vật lý ${uiNumber(c.allocatedPct - 100, 1, 1)} điểm %` : `${uiNumber(c.allocatedPct, 1, 1)}\u00a0%`;
  return `<div class="bka-bar" role="img" aria-label="${esc(`Đã cấp phát ${label}`)}"><span class="bka-bar-fill is-${c.level}" style="width:${Math.min(left, c.allocatedPct / scale * 100)}%"></span>
    ${over ? `<span class="bka-bar-over" style="left:${left}%;width:${(c.allocatedPct - 100) / scale * 100}%"></span>` : ''}<span class="bka-bar-limit" style="left:${left}%" title="Dung lượng vật lý"></span></div>
    <p class="bka-bar-t">${uiLevelPill(c.level)} <b>${esc(label)}</b></p>`;
}

function bkaTrend(c) {
  const t = c.trend, n = t.points.length;
  if (n < 3) return `<p class="muted-sub">Chưa đủ lịch sử để vẽ xu hướng (${uiNumber(n)} điểm, cần ≥ 3).</p>`;
  const days = t.daysToFull === null || t.daysToFull === undefined ? '' : `Dự báo đầy sau khoảng ${uiNumber(t.daysToFull, 0)} ngày (+${bkaBytes(t.perDayBytes)} / ngày).`;
  return `<div class="bka-chart"><canvas id="bkaChart" role="img" aria-label="Dung lượng cấp phát 30 ngày"></canvas></div><p class="muted-sub">${esc(days || 'Chưa có dự báo đầy: mức cấp phát không tăng hoặc chưa đủ 3 ngày lịch sử.')}</p>`;
}

function bkaDrawTrend(c) {
  const el = $('#bkaChart');
  if (!el || !c) return;
  const pts = c.trend.points, TB = 1e12;
  bkState().charts.appliance = uiChart(el, () => {
    const p = chartPalette();
    return { type: 'line',
      data: { labels: pts.map(x => { const d = new Date(x.at); return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`; }),
        datasets: [{ label: 'Đã cấp phát (TB)', data: pts.map(x => x.allocatedBytes / TB), borderColor: p.series[0], backgroundColor: p.series[0], pointRadius: 0, borderWidth: 2, tension: .2 },
          { label: 'Dung lượng vật lý (TB)', data: pts.map(() => c.totalBytes / TB), borderColor: p.text, borderDash: [5, 4], pointRadius: 0, borderWidth: 1.5 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { labels: { color: p.muted, boxWidth: 10 } } },
        scales: { x: { ticks: { color: p.axis, maxTicksLimit: 8 }, grid: { display: false } }, y: { ticks: { color: p.axis }, grid: { color: p.grid } } } } };
  });
}

const bkaTable = (head, rows, empty, cls = '') => `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack ${cls}"><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead>
  <tbody>${bkCells(rows.join(''), head) || uiEmptyRow(head.length, empty)}</tbody></table></div>`;

/* Days until the write-stop mark of one pool (server analysis), or the mark already reached. */
function bkaToHwm(p) {
  const f = (p && p.fill) || {};
  if (p && p.overHwm) return `Đã chạm ngưỡng dừng ghi${p.highWaterPct == null ? '' : ` ${uiNumber(p.highWaterPct, 0)}\u00a0%`}`;
  return f.daysToHwm == null ? '—' : `${uiNumber(f.daysToHwm, 0)} ngày${f.dateHwm ? ` (${uiDateTime(f.dateHwm, 'date')})` : ''}`;
}

function bkaCapacity(s) {
  const c = s.capacity;
  if (!c) return uiNote('Chưa đọc được dung lượng của appliance này.', 'warn');
  const kpis = uiKpiStrip([{ label: 'Dung lượng vật lý', value: bkaBytes(c.totalBytes) }, { label: 'Đã cấp phát', value: bkaBytes(c.allocatedBytes) },
    { label: 'Còn trống', valueHtml: `<span class="${c.availableBytes < 0 ? 'tone-crit' : ''}">${bkaBytes(c.availableBytes)}</span>` }, { label: 'Dự trữ', value: bkaBytes(c.reservedBytes) }]);
  const vols = c.volumes.map(v => `<tr><td>${esc(v.instance || '—')}</td><td>${esc(v.type || '—')}</td><td>${esc(v.name || '—')}</td><td class="mono">${esc(v.mount || '—')}</td>
    <td class="num">${bkaBytes(v.sizeBytes)}</td><td>${v.immutable ? uiTag('Immutable') : '—'}</td></tr>`);
  const fill = new Map(((s.analysis && s.analysis.nodes) || []).flatMap(n => n.pools).map(p => [p.name, p]));
  const pools = s.nbuPools ? bkaTable(['Disk pool', 'Loại', 'Đã dùng / tổng', 'Đã dùng', 'Ngưỡng dừng ghi', 'Trạng thái', 'Tới ngưỡng dừng ghi'], s.nbuPools.map(p => `<tr><td>${esc(p.name)}</td><td>${esc(p.type || '—')}</td>
    <td class="num">${bkaBytes(p.usedBytes)} / ${bkaBytes(p.totalBytes)}</td><td class="num">${p.usedPct === null ? '—' : `${uiNumber(p.usedPct, 1, 1)}\u00a0%`}</td>
    <td class="num">${p.highWaterPct === null ? '—' : `${uiNumber(p.highWaterPct, 0)}\u00a0%`}</td><td>${esc(p.state || '—')}</td><td>${bkaToHwm(fill.get(p.name))}</td></tr>`), 'NetBackup chưa có disk pool.') : uiNote(s.nbuNote);
  return `<div class="kpi-strip-wrap">${kpis}</div>${bkaCapBar(c)}${bkaTrend(c)}
    <details class="bk-more"><summary>Volume theo instance (${uiNumber(c.volumes.length)})</summary><p class="muted-sub">${esc(c.note)}</p>${bkaTable(['Instance', 'Loại', 'Tên', 'Mount', 'Dung lượng cấp phát', 'Bảo vệ'], vols, 'Chưa có volume.', 'table-stack-inline')}</details>
    <div class="sp-h">Disk pool NetBackup cùng domain</div>${pools}`;
}

function bkaInstances(s) {
  const rows = s.instances.map(i => `<tr><td>${esc(i.name || '—')}<span class="muted-sub bk-wrap mono">${esc(i.hostname || '')}</span></td><td>${esc(i.type || i.application || '—')}</td><td>${esc(i.version || '—')}</td>
    <td>${(i.states || []).map(x => `<div>${uiPill((x.status || '').toUpperCase() === 'ONLINE' ? 'ok' : 'warn', (x.status || '—'))} <span class="muted-sub">${esc(x.node || '')}</span></div>`).join('') || '—'}</td>
    <td>${i.immutable ? uiTag('Immutable') : '—'}</td><td class="mono">${(i.ips || []).map(esc).join(', ') || '—'}</td></tr>`);
  return bkaTable(['Instance', 'Loại', 'Phiên bản', 'Trạng thái theo node', 'Immutable', 'IP'], rows, 'Chưa đọc được instance.');
}

function bkaIssues(s, g) {
  if (!s.issues.length) return uiEmpty('Không có vấn đề.');
  const issues = s.issues.slice().sort((a, b) => uiLevelCmp(a.level, b.level));      // worst first: the wide screen opens it
  return `<section class="hm-split hm-sheet cp-split" data-sel-param="i" aria-label="Vấn đề"><div class="hm-list"><ul class="hm-rows" id="bkaIssueList" role="listbox" tabindex="0" aria-label="Vấn đề">${issues.map((i, n) => `
    <li class="hm-row" role="option" id="bka-i-${n}" data-bka-issue="${esc(i.id)}" aria-selected="${g.issue === i.id}"><span class="hm-lv lv-${esc(i.level)}" aria-hidden="true"></span>
      <span class="hm-t">${esc(bkaGloss(i.title))}</span><span class="hm-r"><b>${esc((UI_LEVELS[i.level] || UI_LEVELS.info)[1])}</b></span>
      <span class="hm-m">${esc(bkaGloss(i.summary))}<span class="muted-sub">${esc(i.node || '—')}${i.since ? ` · từ ${bkDate(i.since)}` : ''}</span></span></li>`).join('')}</ul>
    <p class="hm-hint"><span>${uiNumber(s.issues.length)} vấn đề</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></p></div>
    <div class="hm-detail" id="bkaIssueDetail" aria-live="polite">${uiEmpty('Chọn một vấn đề ở danh sách bên trái.')}</div></section>`;
}

/* The verdict names the faults themselves, worst first ("Power Supply 2 hỏng; Disk 7 suy giảm"); the count and the
   other insights (capacity, stale data, token…) are its points. */
const BKA_FAULT = { Failed: 'hỏng', Degraded: 'suy giảm', 'Not Present': 'không có mặt' };
function bkaFault(i, s) {
  const [part, state] = i.title.split(': ');
  const text = BKA_FAULT[state] ? `${part} ${BKA_FAULT[state]}` : bkaGloss(i.title);
  return i.node && s.nodes.length > 1 ? `${i.node}: ${text}` : text;
}
function bkaVerdict(s) {
  const ins = s.insights || [], issues = s.issues.slice().sort((a, b) => uiLevelCmp(a.level, b.level));
  if (!ins.length) return '';
  const crit = issues.filter(i => i.level === 'crit').length;
  const head = issues.length ? `${issues.slice(0, 2).map(i => bkaFault(i, s)).join('; ')}.` : bkaGloss(ins[0].text);
  const points = issues.length
    ? [`${uiNumber(issues.length)} vấn đề${crit ? ` (${uiNumber(crit)} vượt ngưỡng)` : ''} trên ${s.name}.`, ...ins.filter(i => !/linh kiện/.test(i.text)).map(i => bkaGloss(i.text))]
    : ins.slice(1).map(i => bkaGloss(i.text));
  return uiVerdict(s.level, s.name, head, points, 'Kết luận Flex Appliance');
}

const bkaSection = (title, sub, body) => `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(title)}${bkOrgTag()}</div>
  ${sub ? `<p class="panel-sub">${esc(sub)}</p>` : ''}</div></div>${body}</section>`;

/* FX-1: failure groups of the last 14 days, trend, recommendations and pools per node. Numbers: backend/app/flex/analyze.py. */
function bkaGroups(groups) {
  const rows = groups.map(x => `<tr><td>${uiLevelPill(x.level)} ${esc(x.groupLabel)}</td><td>${esc(x.scope)}</td><td class="num">${uiNumber(x.jobs7)}</td><td class="num">${uiNumber(x.jobsPrev7)}</td>
    <td class="num">${uiNumber(x.clients7)}</td><td><div>${x.topCodes.map(c => `<div><span class="mono">${esc(c.code)}</span> ${esc(c.desc)} <span class="muted-sub">${uiNumber(c.jobs)} job</span></div>`).join('')}</div></td>
    <td class="bka-cause">${esc(x.cause)} ${uiTag(BKD_CONF[x.confidence] || x.confidence)}${x.evidence.length ? `<details class="bka-ev"><summary>Bằng chứng (${uiNumber(x.evidence.length)})</summary><ul class="bkd-list">${x.evidence.map(e => `<li>${esc(bkaGloss(e.text))} ${uiTag(BKD_CONF[e.confidence] || e.confidence)}</li>`).join('')}</ul></details>` : ''}</td>
    <td><a href="#/backup/diagnose?day=${esc(x.peakDay)}" title="Mở Chẩn đoán lỗi ngày này">${uiDateTime(x.peakDay, 'date')}</a></td></tr>`);
  return bkaTable(['Nhóm', 'Phạm vi', '7 ngày', '7 ngày trước', 'Client', 'Mã chính', 'Nguyên nhân khả dĩ', 'Ngày đỉnh'], rows, 'Không có job lỗi trên media server của node trong 14 ngày', 'table-stack-prose');
}

function bkaPoolRows(pools) {
  return bkaTable(['Disk pool', 'Đã dùng', 'Ngưỡng dừng ghi', 'Trạng thái', 'Tới ngưỡng dừng ghi'], pools.map(p => `<tr><td>${esc(p.name)}</td><td class="num">${p.usedPct == null ? '—' : `${uiNumber(p.usedPct, 1, 1)}\u00a0%`}</td><td class="num">${p.highWaterPct == null ? '—' : `${uiNumber(p.highWaterPct, 0)}\u00a0%`}</td>
      <td>${esc(p.state || '—')}</td><td>${bkaToHwm(p)}</td></tr>`), 'Node chưa dùng disk pool nào trong 7 ngày.');
}

/* Pools of a node are listed once: the domain table under Dung lượng when NetBackup gave one. */
function bkaAnalysis(s) {
  const a = s.analysis;
  if (!a) return '';
  const nodes = a.nodes.map(n => `<div class="bka-an"><div class="panel-title" role="heading" aria-level="3">${esc(n.node)}</div>
    <p class="muted-sub">${esc(n.trend.text)}</p>
    <div class="sp-h">Việc nên làm</div>${n.recommendations.length ? `<ul class="bka-recs">${n.recommendations.map(r => `<li>${uiLevelPill(r.level)} <b>${esc(bkaGloss(r.title))}</b>
      <span class="bk-wrap">${esc(r.action)}</span><span class="muted-sub bk-wrap">${esc(bkaGloss(r.why))}</span></li>`).join('')}</ul>` : uiNote('Chưa có việc nào cần làm theo dữ liệu hiện có.')}
    <details class="bk-more"><summary>Nhóm lỗi 14 ngày (${uiNumber(n.groups.length)})</summary>${bkaGroups(n.groups)}</details>
    ${s.nbuPools ? '' : `<div class="sp-h">Disk pool của node</div>${bkaPoolRows(n.pools)}`}</div>`).join('');
  return bkaSection('Phân tích & đề xuất', 'Job lỗi 14 ngày trên media server của từng node. Phần cứng chỉ là bằng chứng đi kèm, không phải nguyên nhân đã chứng minh.',
    `${nodes || uiEmpty('Không có node nào để phân tích.')}${a.limits.length ? uiNote(`Giới hạn: ${a.limits.join(' ')}`) : ''}`);
}

function bkaBody(d, g) {
  if (!d.sources.length) {
    return `<div class="empty-state">Chưa có nguồn Flex Appliance. Thêm ở <a href="#/settings/sources" data-nav-link="set-sources">Cài đặt → Nguồn dữ liệu</a> (bật DEMO để chạy thử).</div>`;
  }
  const s = d.sources.find(x => x.key === g.source) || d.sources[0];
  g.source = s.key;
  const bad = s.instances.filter(i => (i.states || []).some(x => (x.status || '').toUpperCase() !== 'ONLINE')).length;
  g.comps = [];
  const pick = d.sources.length > 1 ? `<label class="field"><span>Nguồn</span><select id="bkaSource">${d.sources.map(x => `<option value="${esc(x.key)}"${x.key === s.key ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>` : `<b>${esc(s.name)}</b>`;
  const bar = `<div class="bka-bar-top">${pick}${uiLevelPill(s.level)}<span class="muted-sub">${esc(BKA_STATE[s.state] || s.state)}${s.lastOkAt ? ` · đọc lúc ${bkDate(s.lastOkAt)}` : ''}</span></div>
    ${s.state === 'error' ? uiNote(`Lỗi đọc: ${s.lastError || ''}`, 'crit') : ''}${s.note ? uiNote(s.note) : ''}`;
  const dl = uiMoreMenu([{ attr: 'data-bka-dl="pdf"', label: 'PDF' }, { attr: 'data-bka-dl="xlsx"', label: 'Excel' }], 'Báo cáo Flex Appliance', { text: 'Xuất báo cáo', icon: 'download' });
  return `${uiListPage({ verdict: bkaVerdict(s), title: 'Vấn đề' + bkOrgTag(), sub: 'Mỗi dòng là một lý do mức không phải AN TOÀN. Bấm một dòng để xem việc cần làm và dòng thời gian.', actions: dl, bar, split: bkaIssues(s, g) })}
    ${bkaAnalysis(s)}
    ${bkaSection('Sơ đồ phần cứng', 'Mỗi ô là một linh kiện Flex báo về; vị trí ô không phải vị trí khe vật lý. Bấm một ô để xem chi tiết.', s.nodes.map(n => bkaNode(n, g)).join('') || uiNote('Chưa đọc được node nào.', 'warn'))}
    ${bkaSection('Dung lượng', 'Cấp phát so với dung lượng vật lý; có thể vượt 100 %.', bkaCapacity(s))}
    <section class="table-card"><details class="bk-more"><summary>Instance (${uiNumber(s.instances.length)}${bad ? `, ${uiNumber(bad)} không ONLINE` : ''})${bkOrgTag()}</summary>${bkaInstances(s)}</details></section>`;
}

function bkaDraw(out, d, g) {
  const keep = g.keep || uiSheetKeep(out);      // g.keep: taken by renderBackupView before the page was emptied for the reload
  g.keep = null;
  bkDestroyCharts();
  out.innerHTML = bkaBody(d, g);
  const s = d.sources.find(x => x.key === g.source);
  if (s) bkaDrawTrend(s.capacity);
  refreshIcons();
  if ($('#bkaIssueList')) {      // a wide screen opens the first issue when nothing is picked; a link (g.openIssue) opens the sheet on a phone, once
    if (!g.openIssue) g.issue = uiListPick('#bkaIssueList', 'bkaIssue', g.issue);
    keep();
    if (g.issue) bkaSelectIssue(g.issue, g.openIssue);
    if (g.openIssue) uiRevealSplit(out);
    g.openIssue = false;
  } else keep();
  if (g.focus) {
    const el = [...out.querySelectorAll('[data-bka-node]')].find(x => x.dataset.bkaNode === g.focus);
    g.focus = '';
    if (el) { el.scrollIntoView({ block: 'start' }); el.classList.add('is-focus'); }
  }
}

function bkApplianceHtml() {
  const g = bkaState();
  if (!g.data && !g.error && !g.loading) bkaLoad();
  return `<div class="bka-wrap" id="bkaOut">${g.error ? uiError(g.error, 'data-bka-retry') : g.data ? bkaBody(g.data, g) : uiLoading('Đang tải Flex Appliance…')}</div>`;
}

async function bkaLoad() {
  const g = bkaState(), seq = ++g.seq;
  g.data = null; g.error = null; g.loading = true;
  let res = null, err = null;
  try { res = await api.backup.flexReport(); } catch (e) { err = e.message; }
  if (seq !== g.seq) return;
  g.loading = false; g.data = res; g.error = err;
  const out = $('#bkaOut');
  if (!out) return;
  if (err) { out.innerHTML = uiError(err, 'data-bka-retry'); return; }
  bkaDraw(out, res, g);
}

/* Entering the page reads again: the data is only as new as the last sync. */
function bkaReset() { const g = bkaState(); g.seq++; g.data = g.error = null; g.loading = false; }

function bkaTakeQuery() {
  const g = bkaState(), q = uiHashParams();
  if (q.get('s')) g.source = q.get('s');
  if (q.get('n')) g.focus = q.get('n');
  g.issue = q.get('i') || '';
  g.openIssue = !!g.issue;      // a link opens the issue (phones: the sheet) once
}

const bkaKv = (rows) => `<table class="data-table bka-kv"><tbody>${rows.map(r => `<tr><th scope="row">${esc(r[0])}</th><td>${r[1]}</td></tr>`).join('')}</tbody></table>`;

function bkaOpenComp(i) {
  const x = bkaState().comps[i];
  if (!x) return;
  const c = x.c, props = Object.entries(c.props || {});
  const dlg = uiDialog('bkaCompDlg', { title: `${x.node} · ${x.type} ${c.id}`, narrow: true });
  const raw = (v) => `<span class="mono">${esc(v || '—')}</span>`;      // what Flex answered, word for word
  dlg.body.innerHTML = `<p>${c.level ? uiLevelPill(c.level) : uiPill('na', 'Chưa biết')}</p>${bkaKv([['Node', esc(x.node)], ['Trạng thái do Flex báo', raw(bkaGloss(c.state))], ['Chi tiết do Flex báo', raw(bkaGloss(c.status))],
    ['Từ khi', c.since ? bkDate(c.since) : '—'], ...props.map(p => [BKA_PROP[p[0]] || p[0], raw(p[1])])])}
    ${c.level === 'ok' || c.level === null ? '' : '<p class="muted-sub">Lỗi đã hết sẽ không còn dấu ở mức linh kiện; lịch sử mức của node nằm ở Vận hành → Sự cố.</p>'}`;
  dlg.open();
}

/* Events of the whole node (or of the appliance capacity), not of this issue alone: chart + the list as its table. */
function bkaTimeline(d) {
  const i = d.issue, tl = d.timeline;
  const list = `<ul class="bkd-list">${tl.map(t => `<li>${bkDate(t.at)} — ${esc(t.transition === 'clear' ? 'Đã hết' : t.title)}${t.level ? ` <span class="muted-sub">mức sự kiện ${esc((UI_LEVELS[t.level] || UI_LEVELS.info)[1])}</span>` : ''}</li>`).join('')}</ul>`;
  const open = i.since ? `Mở lúc ${uiDateTime(i.since, 'short')}, đang mở ${uiDuration(Math.max(6e4, Date.now() - Date.parse(i.since)))}. ` : '';
  const note = `${open}${i.kind === 'capacity' ? 'Dung lượng' : `Node ${i.node || '—'}`}: ${uiNumber(tl.length)} sự kiện từ ${uiDateTime(tl[0].at, 'date')}${tl.length === 50 ? ' (50 sự kiện mới nhất)' : ''}.`;
  return `<div data-bka-tl>${uiTimelineHtml({ table: list, note, read: 'Mỗi điểm là một sự kiện của cả node, không chỉ lỗi này; hình tròn trống là sự kiện đã hết.', legend: ['Đã hết'], changeTag: false })}</div>`;
}

function bkaTlDraw(box, d) {
  const root = box.querySelector('[data-bka-tl]');
  if (!root) return;
  const pts = d.timeline.map(t => ({ t: Date.parse(t.at), lane: 0, level: t.transition === 'clear' ? '' : t.level, tip: `${uiDateTime(t.at, 'short')} — ${t.transition === 'clear' ? 'Đã hết' : t.title}` })).filter(x => !isNaN(x.t));
  uiTimelineDraw(root, ['Sự kiện'], pts, { symbol: (x) => x.level ? UI_TL_SYMBOL[x.level] || 'circle' : 'emptyCircle' });
}

function bkaDeep(d, g) {
  const i = d.issue, cj = d.concurrentJobs;
  const tl = d.timeline.length ? bkaTimeline(d)
    : '<p class="muted-sub">Chưa có sự kiện nào của vấn đề này trong kho sự kiện.</p>';
  const meas = d.measures.length ? bkaKv(d.measures.map(m => [m.label, m.unit === 'bytes' ? esc(bkaBytes(m.value)) : bkaVal(m.value)])) : '<p class="muted-sub">Không có số đo.</p>';
  const jobs = !cj ? '' : `
    <p>${uiNumber(cj.total)} job lỗi trên ${esc(cj.mediaServers.join(', '))} từ ${bkDate(cj.from)}; ${cj.baselinePerDay == null ? 'chưa đủ lịch sử để so mức nền.' : `mức nền ${uiNumber(cj.baselinePerDay, 1, 1)} job/ngày trong 14 ngày trước.`}
      <span class="muted-sub bk-wrap">Đây là các job lỗi xảy ra cùng thời gian, chưa chứng minh là do vấn đề này.${cj.ownerScope ? ` ${esc(cj.ownerScope)}.` : ''}</span></p>
    ${cj.byDay.length ? `<p class="muted-sub">${cj.byDay.map(x => `${esc(x.day.slice(8))}/${esc(x.day.slice(5, 7))}: ${uiNumber(x.failed)}`).join(' · ')}</p>` : ''}
    ${bkdJobsTable(cj.sampleJobs, false)}`;
  const node = (g.node || {});
  const acts = uiDetailActions(`<a class="btn btn-secondary btn-sm" href="#/backup/appliance?s=${esc(encodeURIComponent(g.source))}&n=${esc(encodeURIComponent(i.node || ''))}">Xem node trong sơ đồ</a>
    ${node.serial ? `<a class="btn btn-secondary btn-sm" href="${esc(uiEntityHref('server', node.serial, ''))}">Mở thẻ máy chủ</a>` : ''}`);
  return `${uiDetailHead(esc(bkaGloss(i.title)), `${esc(i.node || '—')}${i.since ? ` · từ ${bkDate(i.since)}` : ''}`, uiLevelPill(i.level))}<p>${esc(bkaGloss(i.summary))}</p>${acts}
    <div class="sp-h">Việc cần làm</div><ul class="bkd-list">${d.actions.map(a => `<li>${esc(a)}</li>`).join('')}</ul>
    <div class="sp-h">Dòng thời gian</div>${tl}<div class="sp-h">Số đo</div>${meas}
    ${cj ? `<div class="sp-h">Job lỗi cùng thời gian</div>${jobs}` : ''}
    <p class="muted-sub">${esc(d.limits)}</p>`;
}

/* Select an issue: mark the row, keep the deep link, load its detail into the pane (phones: a full-screen sheet). */
async function bkaSelectIssue(id, open, focus) {
  const g = bkaState();
  g.issue = id;
  uiListSelect('#bkaIssueList', 'bkaIssue', id, focus);
  uiSelHash({ i: id }, open);
  const box = $('#bkaIssueDetail');
  if (!box) return;
  const back = uiSheetBar('data-bka-back');
  box.innerHTML = back + uiLoading();
  if (uiSheetMode() && open) uiSheet(box.closest('.hm-split'), true);
  let html, detail;
  try { const d = detail = await api.backup.flexIssue(id, { query: { source: g.source } }), src = g.data.sources.find(x => x.key === g.source);
    g.node = src && src.nodes.find(n => n.name === d.issue.node);
    html = bkaDeep(d, g); }
  catch (e) { html = uiError(e.message, null, '', 'Không tải được chi tiết', e.status === 404 ? 'missing' : 'error'); }
  if (g.issue !== id) return;      // another issue was picked meanwhile
  box.innerHTML = back + html;
  if (detail && detail.timeline.length) bkaTlDraw(box, detail);
  refreshIcons();
}

function bindBackupAppliance() {
  const body = $('#bkBody');
  if (!body || body.dataset.bkaBound) return;
  body.dataset.bkaBound = '1';
  body.addEventListener('change', e => {
    if (e.target.id !== 'bkaSource') return;
    const g = bkaState();
    g.source = e.target.value;
    g.issue = '';
    uiSetHashParams({ s: g.source, n: '', i: '' });
    bkaDraw($('#bkaOut'), g.data, g);
  });
  body.addEventListener('keydown', e => {
    if (e.target.closest('#bkaIssueList')) uiListKeys(e, 'bkaIssue', bkaState().issue, (k) => bkaSelectIssue(k, false, true), () => uiFocusDetail('#bkaIssueDetail'));
  });
  body.addEventListener('click', async e => {
    const dl = e.target.closest('[data-bka-dl]');
    if (dl) {
      const pdf = dl.dataset.bkaDl === 'pdf';
      dl.disabled = true;
      try { await (pdf ? api.backup.flexPdf : api.backup.flexXlsx).download({ query: { source: bkaState().source } }, `ICO_Flex_Appliance.${pdf ? 'pdf' : 'xlsx'}`); }
      catch (err) { bkSetStatus(`Không xuất được báo cáo: ${err.message}`, true); }
      finally { dl.disabled = false; }
      return;
    }
    const cell = e.target.closest('[data-bka-comp]'), iss = e.target.closest('[data-bka-issue]');
    if (cell) return bkaOpenComp(Number(cell.dataset.bkaComp));
    if (e.target.closest('[data-bka-back]')) return uiSheet(e.target.closest('.hm-split'), false);
    if (iss && !e.target.closest('a')) return bkaSelectIssue(iss.dataset.bkaIssue, true);
    if (e.target.closest('[data-bka-retry]')) { bkaReset(); renderBackupBody(); }
  });
}
