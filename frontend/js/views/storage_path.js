/* =========================================================
   Sức khoẻ hạ tầng → Đường đi storage (LK-2): system → VM / host → datastore → volume → array as one table, the slow segment marked.
   Data: storage/chain.path_map (route infra.storagePath). Links in: ?vm=&vc= (VM card), ?array= (VMs of an array), ?system= (profile).
   ========================================================= */
const spathState = { data: null, at: '', sel: '', seq: 0 };
// the three measured segments between the objects: [key, column title, figure]
const SPATH_SEGS = [['host', 'Chờ ở host', 'queueMs'], ['path', 'Host thấy', 'waitMs'], ['array', 'Mảng đo', 'arrayMs']];
const spathMs = (v) => (v === null || v === undefined ? 'chưa đo' : `${uiNumber(v, 1)} ms`);
const spathKey = (r) => JSON.stringify([r.vcenterKey, r.vmKey, r.dsKey]);

async function renderStoragePathView() {
  const mount = $('#storagePathMount');
  if (!mount) return;
  const p = uiHashParams(), svc = scopeNow().svc, seq = ++spathState.seq;
  if (!spathState.data) mount.innerHTML = uiLoading();
  const query = { vcenter: svc === 'import' ? '' : svc, ...Object.fromEntries(['array', 'vm', 'vc', 'system'].map(k => [k, p.get(k) || undefined])) };
  let d = null, err = '';
  try { d = await api.infra.storagePath({ query }); } catch (e) { err = e.message; }
  if (seq !== spathState.seq) return;          // a later scope or link took over
  spathState.data = d && { ...d, asked: query };
  spathState.at = d && Object.hasOwn(d.labels, p.get('at') || '') ? p.get('at') : '';
  if (!d) { mount.innerHTML = uiError(err, 'data-spath-retry', query.array || query.vm || query.system ? '<a class="btn btn-secondary btn-sm" href="#/health/path">Xem mọi VM đang chậm</a>' : ''); }
  else spathDraw(mount);
  mount.onclick = (e) => {
    const t = /** @type {Element} */ (e.target), view = /** @type {HTMLElement} */ (t.closest('[data-spath-at]')), row = /** @type {HTMLElement} */ (t.closest('[data-spath-sel]'));
    if (t.closest('[data-spath-retry]')) renderStoragePathView();
    else if (view) { spathState.at = view.dataset.spathAt; uiSetHashParams({ at: spathState.at }); spathDraw(mount, `[data-spath-at="${spathState.at}"]`); }
    else if (row) spathPick(mount, row.dataset.spathSel);
  };
  mount.onchange = (e) => {
    const el = /** @type {HTMLSelectElement} */ (e.target);
    if (el.id === 'spathArray') { uiSetHashParams({ array: el.value, at: '', vm: '', vc: '', system: '' }); renderStoragePathView().then(() => $('#spathArray')?.focus()); }
    if (el.id === 'spathPick') spathPick(mount, el.value);
  };
}

const spathRows = () => spathState.data.rows.filter(r => !spathState.at || r.at === spathState.at);

/* What the page answers, in one sentence: how many VMs, and the array most of them share. */
function spathVerdict(d) {
  const { vm, system, array } = d.asked, first = d.rows[0];
  if (d.total && !d.measured) return uiVerdict('na', 'Độ trễ disk của VM', 'Chưa có số đo độ trễ disk nên chưa kết luận được. ICO đọc số đo này ở mỗi lần đồng bộ vCenter.', [], 'Kết luận đường đi storage');
  const [top, next] = [...d.arrays].sort((x, y) => y.slow - x.slow);
  const whose = vm ? `VM ${vm}` : system && first ? `Hệ thống ${first.system}` : '';
  const text = whose ? (d.slow ? `${whose}: ${system ? `${fmtInt(d.slow)} VM có ` : ''}disk đang chậm.` : `${whose}: disk không chậm ở lần đo gần nhất.`)
    : d.slow ? `${fmtInt(d.slow)} VM có disk đang chậm${array ? ' mà mảng này có thể là nguyên nhân' : top && top.slow > (next ? next.slow : 0) ? `, nhiều nhất trên mảng ${top.name} (${fmtInt(top.slow)} VM)` : ''}.` : array ? 'Không có VM nào có disk chậm mà mảng này có thể là nguyên nhân.' : 'Không có VM nào có disk đang chậm.';
  return uiVerdict(d.level, 'Độ trễ disk của VM, từ 20 ms là chậm', text, [], 'Kết luận đường đi storage');
}

function spathNotes(d) {
  const { vm, array, system } = d.asked;
  return [
    d.stale && uiNote(`${fmtInt(d.stale)} VM có số đo cũ hơn 6 giờ: vCenter chưa đồng bộ lại.`, 'warn'),
    d.hidden && uiNote(`Đang vẽ ${fmtInt(d.vms - d.hidden)} VM chậm nhất trong ${fmtInt(d.vms)} VM. Số trên bộ lọc tính cả ${fmtInt(d.vms)} VM.`),
    d.noPath && uiNote(`${fmtInt(d.noPath)} VM chưa có datastore trong dữ liệu mới nhất nên không vẽ được đường đi.`),
    (vm || array || system) && `<p class="cap-scope-note" role="status">Đang xem ${esc(vm ? `VM ${vm}` : system ? 'một hệ thống' : 'một mảng')}${system ? '' : ', không theo bộ lọc owner vì mảng dùng chung'}. <a class="btn btn-ghost btn-sm" href="#/health/path">Xem mọi VM đang chậm</a></p>`,
  ].filter(Boolean).join('');
}

/* One segment: line + figure; the slow one is thick, coloured and named (never colour alone). */
function spathSeg(r, i, tag) {
  const [key, title, field] = SPATH_SEGS[i], name = spathState.data.labels;
  const isHot = r.hot.includes(key), open = r.at === 'unclear' && key !== 'host';
  const ms = r.at === 'qos' && key === 'array' ? r.qosMs : r[field] ?? (key === 'path' ? r.deviceMs : null);          // the limit is what slows it, not the volume's own time
  const word = !isHot ? (open && key === 'path' ? name.unclear : '') : key === 'host' ? name.esxi : name[r.at];
  const cls = `spath-seg${isHot ? ' is-hot' : ''}${ms === null || open ? ' is-open' : ''}`;
  return `<${tag} class="${cls}">${tag === 'li' ? `<span class="muted-sub">${title}</span>` : ''}<b>${isHot ? '<span aria-hidden="true">▲ </span>' : ''}${spathMs(ms)}</b>${word ? `<span>${esc(word)}</span>` : ''}</${tag}>`;
}

/* The objects of a row: [key of the block it belongs to, HTML]; the same block on the next row is drawn once. */
function spathCells(r, d) {
  const v = r.volume, arr = v && d.arrays.find(a => a.key === v.sourceKey);
  return {
    system: [r.systemId ? `s${r.systemId}` : `vm${r.vcenterKey}|${r.vmKey}`, r.system ? `${uiSystemLink(r.systemId, r.system)}${r.criticalityLabel ? `<span class="muted-sub">${esc(r.criticalityLabel)}</span>` : ''}` : '<span class="muted-sub">Chưa có hệ thống</span>'],
    ds: [`${r.vcenterKey}|${r.dsKey}`, `${uiDsLink(r.datastore)}<span class="muted-sub">${esc(uiVcName(r.vcenterKey))} · ${fmtInt(r.vmCount)} VM</span>`],
    vol: [v ? JSON.stringify([v.sourceKey, v.container, v.name]) : `none${r.vcenterKey}|${r.dsKey}`, v ? `<b>${esc(v.name)}</b><span class="muted-sub">${v.kind === 'lun' ? 'LUN' : 'Volume'}${v.parent ? ` trong ${esc(v.parent)}` : ''}${r.moreVolumes ? ` · và ${fmtInt(r.moreVolumes)} volume khác` : ''}</span>`
      : '<span class="muted-sub">Không khớp volume nào của mảng đã khai</span>'],
    arr: [v ? v.sourceKey : `none${r.vcenterKey}|${r.dsKey}`, v ? `<a class="entity-link" href="#/health/storage?array=${encodeURIComponent(v.sourceKey)}">${esc(v.array)}</a>${arr ? `<span class="spath-lv">${uiLevelPill(arr.level)}</span>` : ''}` : '—'],
  };
}

function spathTable(rows, d) {
  const cells = rows.map(r => spathCells(r, d));
  const span = (c, i) => {          // 0 = drawn by a row above
    if (i && cells[i - 1][c][0] === cells[i][c][0]) return 0;
    let n = 1;
    while (i + n < rows.length && cells[i + n][c][0] === cells[i][c][0]) n++;
    return n;
  };
  const obj = (c, i) => { const n = span(c, i); return n ? `<td class="spath-obj"${n > 1 ? ` rowspan="${n}"` : ''}>${cells[i][c][1]}</td>` : ''; };
  const th = (i) => `<th class="spath-segh">${SPATH_SEGS[i][1]}</th>`;
  return `<div class="table-scroll spath-wide" role="region" tabindex="0" aria-label="Sơ đồ đường đi storage"><table class="data-table spath" id="spathTable">
    <thead><tr>${d.systems ? '<th>Hệ thống</th>' : ''}<th>VM và host</th>${th(0)}<th>Datastore</th>${th(1)}<th>Volume / LUN</th>${th(2)}<th>Mảng</th></tr></thead>
    <tbody>${rows.map((r, i) => `<tr data-spath-row="${esc(spathKey(r))}">${d.systems ? obj('system', i) : ''}
      <td class="spath-vm"><button class="link-btn" type="button" data-spath-sel="${esc(spathKey(r))}" title="Xem căn cứ và việc nên làm">${esc(r.vm)}</button>${uiVmIp(r.ip)}<span class="muted-sub">${esc(r.host || '—')} · disk ${spathMs(r.latencyMs)}</span></td>
      ${spathSeg(r, 0, 'td')}${obj('ds', i)}${spathSeg(r, 1, 'td')}${obj('vol', i)}${spathSeg(r, 2, 'td')}${obj('arr', i)}</tr>`).join('')}</tbody></table></div>`;
}

/* Narrow screens: one path at a time, top to bottom. */
function spathColumn(r, d) {
  const c = spathCells(r, d), node = (label, html) => `<li class="spath-node"><span class="muted-sub">${label}</span>${html}</li>`;
  return `<ol class="spath-col">${d.systems ? node('Hệ thống', c.system[1]) : ''}${node('VM và host', `<b>${esc(r.vm)}</b>${uiVmIp(r.ip)}<span class="muted-sub">${esc(r.host || '—')} · disk ${spathMs(r.latencyMs)}</span>`)}
    ${spathSeg(r, 0, 'li')}${node('Datastore', c.ds[1])}${spathSeg(r, 1, 'li')}${node('Volume / LUN', c.vol[1])}${spathSeg(r, 2, 'li')}${node('Mảng', c.arr[1])}</ol>`;
}

function spathDetail(r, d) {
  const others = Math.max(0, r.vmCount - 1), arr = r.volume && d.arrays.find(a => a.key === r.volume.sourceKey), on = r.volume ? ` ${r.volume.array}` : '';
  const title = { esxi: `Chậm ở hàng đợi ESXi: host ${r.host}`, path: `Chậm giữa host và mảng${on}`, qos: `Mảng${on} giới hạn QoS của volume`, array: `Chậm tại mảng${on}`,
    unclear: 'Chưa kết luận được đoạn chậm', unmeasured: 'Chưa đủ số đo để chỉ ra đoạn chậm', clear: 'Datastore không chậm ở lần đo này' }[r.at];
  return `<section class="spath-detail" aria-live="polite"><h3 class="panel-title">${esc(title)}</h3>
    <p>${uiEntityLink('vm', r.vm, r.vcenterKey)} ${uiVmIp(r.ip)} · ${uiEntityLink('host', r.host, r.vcenterKey, false)}</p>
    <dl class="spath-why"><div><dt>Căn cứ</dt><dd>${esc(r.text)}${r.measuredAt ? ` <span class="muted-sub">vCenter đo lúc ${esc(uiDateTime(r.measuredAt, 'short'))}.</span>` : ''}</dd></div>
      ${r.paths ? `<div><dt>Đường tới LUN</dt><dd>${fmtInt(r.paths.up)}/${fmtInt(r.paths.total)} đường đang sống <span class="muted-sub">đọc lúc ${esc(uiDateTime(r.paths.readAt, 'short'))}.</span></dd></div>` : ''}
      <div><dt>Ảnh hưởng</dt><dd>${others ? `${fmtInt(others)} VM khác dùng cùng datastore ${uiDsLink(r.datastore)}.` : 'Không có VM nào khác trên datastore này.'}${r.iops == null ? '' : ` VM này đang chạy ${fmtInt(r.iops)} IOPS${r.mbps === null ? '' : `, ${fmtNum(r.mbps, 1)} MB/s`} ở đó.`}${arr && arr.reasons.length ? ` Mảng ${esc(arr.name)}: ${esc(arr.reasons.join('; '))}.` : ''}</dd></div>
      <div><dt>Việc nên làm</dt><dd>${esc(r.slow || (r.paths && r.paths.dead) ? r.action : r.latencyMs === null ? 'Chưa có số đo độ trễ disk của VM này (VM đang tắt hoặc chưa được đọc).' : r.at === 'clear' || r.at === 'unmeasured' ? 'Disk của VM không chậm ở lần đo gần nhất, chưa cần làm gì.' : `Disk của VM này chưa chậm, nhưng ${r.at === 'esxi' ? 'hàng đợi của host tới LUN đang dài' : r.vmMs == null ? 'LUN đang chậm với host' : 'VM đang phải chờ ở datastore này'}. ${r.action}`)}</dd></div></dl></section>`;
}

function spathDraw(mount, focus) {
  const d = spathState.data, rows = spathRows();
  const views = [['', `Tất cả (${fmtInt(d.vms)})`], ...Object.entries(d.labels).filter(([k]) => d.counts[k]).map(([k, t]) => [k, `${t} (${fmtInt(d.counts[k])})`])];
  const bar = `<div class="ui-listbar">${d.arrays.length ? uiSelectField('spathArray', 'Mảng', uiOption('', 'Tất cả mảng', d.asked.array) + d.arrays.map(a => uiOption(a.key, a.name, d.asked.array)).join('')) : ''}
    ${views.length > 2 ? uiViews('data-spath-at', spathState.at, views, 'Lọc theo đoạn chậm') : ''}</div>`;
  const pick = `<div class="spath-narrow">${uiSelectField('spathPick', 'Đường đi', rows.map(r => uiOption(spathKey(r), rows.some(x => x !== r && x.vm === r.vm) ? `${r.vm} · ${r.datastore}` : r.vm)).join(''))}</div>`;
  mount.innerHTML = uiListPage({ verdict: spathVerdict(d), title: `Đường đi từ VM tới mảng${uiInfo('Chờ ở host và Host thấy do ESXi đo, trung bình 15 phút của mọi VM trên host; với NFS, Host thấy là độ trễ của chính VM. Mảng đo là số mảng tự đo trên volume lúc đọc. Đoạn đậm có dấu ▲ là đoạn đang chậm; nét đứt là chưa đo hoặc chưa kết luận. ICO không đọc SAN switch.', 'Cách đọc sơ đồ')}`,
    sub: 'Chọn một VM để xem căn cứ và việc nên làm.', bar: spathNotes(d) + bar,
    split: rows.length ? `${pick}${spathTable(rows, d)}<div id="spathPane"></div>`
      : uiEmpty(spathState.at ? 'Không có đường đi nào khớp bộ lọc.' : d.vms ? 'Chưa vẽ được đường đi vì chưa biết datastore của các VM này.' : d.asked.vm || d.asked.system ? 'Không thấy VM nào trong lần đồng bộ mới nhất.' : !d.total ? 'Không có VM nào trong phạm vi đang chọn.' : !d.measured ? 'Chờ lần đồng bộ vCenter kế tiếp có số đo hiệu suất.' : 'Không có VM nào cần xem: disk của các VM trong phạm vi đều dưới 20 ms.') });
  if (rows.length) spathPick(mount, rows.some(r => spathKey(r) === spathState.sel) ? spathState.sel : spathKey(rows[0]));
  refreshIcons();
  if (focus) mount.querySelector(focus)?.focus();
}

function spathPick(mount, key) {
  const d = spathState.data, r = d.rows.find(x => spathKey(x) === key);
  spathState.sel = key;
  mount.querySelectorAll('[data-spath-row]').forEach(tr => { const on = tr.dataset.spathRow === key; tr.classList.toggle('is-on', on); tr.querySelector('[data-spath-sel]').setAttribute('aria-pressed', String(on)); });
  $('#spathPick').value = key;
  $('#spathPane').innerHTML = `<div class="spath-narrow">${spathColumn(r, d)}</div>${spathDetail(r, d)}`;
}
