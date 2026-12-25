/* Backup → Dung lượng: top servers by data size (last successful Full) and by data backed up in the period.
   Data: summary.sizeStats from backup/analysis.size_stats (successful leaf backup jobs only). */

const BK_SIZE_TOPS = [10, 20, 50];
const BK_SIZE_COLS = {
  size: [['rank', '#', 'num'], ['client', 'Máy chủ (client)', ''], ['sizeGB', 'Dung lượng', 'num'], ['totalGB', 'Đã backup trong kỳ', 'num'], ['basis', 'Căn cứ', ''],
         ['vmDiskUsedGB', 'Đĩa VM đã dùng / cấp phát', 'num'], ['policies', 'Policy', '']],
  total: [['rank', '#', 'num'], ['client', 'Máy chủ (client)', ''], ['totalGB', 'Đã backup trong kỳ', 'num'], ['sizeGB', 'Dung lượng máy chủ', 'num'], ['jobs', 'Số job', 'num'],
          ['largestGB', 'Job lớn nhất', 'num']],
};

/* GB → "512,4 GB" / "1,2 TB" (vi-VN, MASTER §4). */
const bkSize = (gb) => (gb === null || gb === undefined || !isFinite(gb)) ? '—' : (gb >= 1024 ? `${bkNum(gb / 1024, 1)} TB` : `${bkNum(gb, 1)} GB`);

function bkSizeState() {
  const st = bkState();
  if (!st.size) st.size = { top: 10, view: 'size', sort: { size: { key: 'sizeGB', dir: 'desc' }, total: { key: 'totalGB', dir: 'desc' } } };
  return st.size;
}

function bkSizeValue(r, key) {
  if (key === 'client') return (r.client || '').toLowerCase();
  if (key === 'largestGB') return r.largestJob ? r.largestJob.gb : null;
  if (key === 'basis') return r.sizeBasis === 'full' ? 0 : 1;
  if (key === 'policies') return (r.policies || []).join(', ').toLowerCase();
  return r[key];
}

function bkSizeRows(list, table) {
  const ss = bkSizeState(), s = ss.sort[table];
  // the server sends each ranking already ordered; "#" keeps that rank whatever column is sorted
  const ranked = (list || []).slice(0, ss.top).map((r, i) => ({ ...r, rank: i + 1 }));
  return [...ranked].sort((a, b) => {
    const av = bkSizeValue(a, s.key), bv = bkSizeValue(b, s.key);
    if (typeof av === 'string' || typeof bv === 'string') return String(av ?? '').localeCompare(String(bv ?? ''), 'vi') * (s.dir === 'asc' ? 1 : -1);
    const an = isFinite(av) && av !== null ? av : -Infinity, bn = isFinite(bv) && bv !== null ? bv : -Infinity;
    return (an - bn) * (s.dir === 'asc' ? 1 : -1);
  });
}

/* Column headers are buttons (keyboard) with aria-sort on the th (MASTER §7). */
function bkSizeHead(table) {
  const s = bkSizeState().sort[table];
  return `<tr>${BK_SIZE_COLS[table].map(([key, label, cls]) => {
    const on = s.key === key;
    const aria = on ? (s.dir === 'asc' ? 'ascending' : 'descending') : 'none';
    return `<th class="${cls}" aria-sort="${aria}"><button type="button" class="th-sort${on ? ' on' : ''}" data-bk-sizesort="${table}:${key}">${esc(label)}${on ? `<span aria-hidden="true">${s.dir === 'asc' ? ' ▲' : ' ▼'}</span>` : ''}</button></th>`;
  }).join('')}</tr>`;
}

/* Relative bar: share of the largest value in the table (not a status, so the series colour). */
const bkSizeBar = (v, max) => `<span class="bk-size-bar" aria-hidden="true"><i style="width:${max ? Math.max(2, Math.min(100, v * 100 / max)).toFixed(1) : 0}%"></i></span>`;

function bkSizeClient(r) {
  const vmLink = r.vm ? uiEntityLink('vm', r.vm, r.vcenterKey) : `<strong>${esc(r.client)}</strong>`;
  const ip = ' ' + uiVmIp(r.ip);
  return `${vmLink}${ip}${r.vm && r.vm.toLowerCase() !== String(r.client).toLowerCase() ? `<span class="muted-sub">client ${esc(r.client)}</span>` : ''}`;
}

function bkSizeTables(s) {
  const z = s.sizeStats || { bySize: [], byTotal: [], clients: 0 };
  const sizeRows = bkSizeRows(z.bySize, 'size'), totalRows = bkSizeRows(z.byTotal, 'total');
  const maxSize = Math.max(0, ...sizeRows.map(r => r.sizeGB || 0)), maxTotal = Math.max(0, ...totalRows.map(r => r.totalGB || 0));
  const sizeBody = sizeRows.map(r => `<tr>
      <td class="num">${r.rank}</td><td>${bkSizeClient(r)}</td>
      <td class="num bk-size-cell"><b>${bkSize(r.sizeGB)}</b>${bkSizeBar(r.sizeGB, maxSize)}</td>
      <td class="num">${bkSize(r.totalGB)}<span class="muted-sub">${bkNum(r.jobs)} job</span></td>
      <td>${r.sizeBasis === 'full' ? `Full ${bkDate(r.sizeAt)}` : uiTag('Job lớn nhất')}</td>
      <td class="num">${r.vmDiskUsedGB !== null && r.vmDiskUsedGB !== undefined ? `${bkSize(r.vmDiskUsedGB)} / ${bkSize(r.vmDiskProvGB)}` : '—'}</td>
      <td class="wrap">${esc((r.policies || []).join(', ') || '—')}</td></tr>`).join('');
  const totalBody = totalRows.map(r => `<tr>
      <td class="num">${r.rank}</td><td>${bkSizeClient(r)}</td>
      <td class="num bk-size-cell"><b>${bkSize(r.totalGB)}</b>${bkSizeBar(r.totalGB, maxTotal)}</td>
      <td class="num">${bkSize(r.sizeGB)}<span class="muted-sub">${r.sizeBasis === 'full' ? 'Full' : 'Job lớn nhất'}</span></td>
      <td class="num">${bkNum(r.jobs)}</td>
      <td class="num">${r.largestJob ? `${bkSize(r.largestJob.gb)}<span class="muted-sub">${esc(r.largestJob.schedule || '—')} · ${bkDate(r.largestJob.startTime)}</span>` : '—'}</td></tr>`).join('');
  const view = bkSizeState().view;
  const tabs = uiViews('data-bk-sizeview', view, [['size', 'Dung lượng lớn nhất'], ['total', 'Backup nhiều nhất']], 'Xếp hạng theo');
  return `
    <section class="table-card">
      ${tabs}
      <div${view === 'size' ? '' : ' hidden'}>
      <div class="panel-head panel-head-tight"><div><div class="panel-title" role="heading" aria-level="2" id="bkSizeT1">Máy chủ có dung lượng lớn nhất${uiInfo('Dung lượng = bản Full thành công gần nhất trong kỳ (ước tính dữ liệu cần backup của máy chủ); chưa có Full thì lấy job thành công lớn nhất. Cột đĩa VM lấy từ vCenter khi khớp tên / IP. Bấm tiêu đề cột để sắp xếp; cột # giữ thứ hạng gốc.', 'Cách tính dung lượng')}</div></div>
        <div class="panel-toolbar"><select data-bk-sizetop aria-label="Số máy chủ hiển thị">${BK_SIZE_TOPS.map(n => `<option value="${n}"${bkSizeState().top === n ? ' selected' : ''}>Top ${n}</option>`).join('')}</select></div></div>
      <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-labelledby="bkSizeT1"><table class="data-table table-stack table-stack-inline" id="bkSizeTable" data-fold="3">
        <caption class="sr-only">Top ${sizeRows.length} máy chủ theo dung lượng</caption>
        <thead>${bkSizeHead('size')}</thead><tbody>${bkCells(sizeBody, BK_SIZE_COLS.size.map(c => c[1])) || uiEmptyRow(7, 'Chưa có job backup thành công trong kỳ.')}</tbody></table></div>
      </div>
      <div${view === 'total' ? '' : ' hidden'}>
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2" id="bkSizeT2">Máy chủ backup nhiều dữ liệu nhất</div>
        <p class="panel-sub">Tổng dữ liệu các job thành công (Full + Incremental …) trong ${bkNum(s.period ? s.period.days : bkState().days)} ngày.</p></div></div>
      <div class="table-scroll table-scroll-flat" role="region" tabindex="0" aria-labelledby="bkSizeT2"><table class="data-table table-stack table-stack-inline" id="bkTotalTable" data-fold="3">
        <caption class="sr-only">Top ${totalRows.length} máy chủ theo dữ liệu đã backup</caption>
        <thead>${bkSizeHead('total')}</thead><tbody>${bkCells(totalBody, BK_SIZE_COLS.total.map(c => c[1])) || uiEmptyRow(6, 'Chưa có job backup thành công trong kỳ.')}</tbody></table></div>
      </div>
    </section>`;
}

function bkSizePage(s) {
  const z = s.sizeStats || { bySize: [], byTotal: [], clients: 0, totalGB: 0 };
  const ss = bkSizeState();
  const top = Number(uiHashParams().get('top'));
  if (BK_SIZE_TOPS.includes(top)) ss.top = top;
  if (uiHashParams().get('view') === 'total') ss.view = 'total';
  const biggest = (z.bySize || [])[0], most = (z.byTotal || [])[0];
  const full = (s.storage || []).filter(p => p.status !== 'ok' && p.status !== 'na').sort((a, b) => uiLevelCmp(a.status, b.status))[0];
  // this page is about size: the pool's level belongs to Lưu trữ backup, said here only as a link
  const verdict = uiVerdict(biggest ? 'info' : 'na', s.period ? `${s.period.days} ngày qua` : '',
    !biggest ? 'Chưa đủ dữ liệu: chưa có job backup thành công trong kỳ.'
      : `${bkNum(z.clients)} máy chủ đã backup ${bkSize(z.totalGB)}; lớn nhất là ${biggest.client} (${bkSize(biggest.sizeGB)}).`, [], 'Kết luận dung lượng backup',
    full ? `<a class="btn btn-secondary btn-sm" href="#/backup/storage" data-nav-link="bk-storage">Disk pool ${esc(full.name)} cần xem</a>` : '');
  // the lists come before the numbers; the biggest server is already named in the verdict
  return `
    ${verdict}
    <div id="bkSizeMount">${bkSizeTables(s)}</div>
    ${uiKpiStrip([
      { label: '10 máy chủ lớn nhất chiếm', value: bkPct(z.top10SharePct), sub: 'trên tổng dữ liệu đã backup' },
      { label: 'Backup nhiều nhất', value: most ? bkSize(most.totalGB) : '—', sub: most ? `${most.client} · ${bkNum(most.jobs)} job` : 'Chưa có dữ liệu' },
    ])}`;
}

function bkSizeBind(s) {
  const mount = $('#bkSizeMount');
  if (!mount) return;
  const rerender = () => { mount.innerHTML = bkSizeTables(s); refreshIcons(); };
  mount.onclick = (e) => {
    const v = e.target.closest('[data-bk-sizeview]');
    if (v) {
      bkSizeState().view = v.dataset.bkSizeview;
      uiSetHashParams({ view: bkSizeState().view === 'size' ? '' : bkSizeState().view });
      bkState().lastQuery = uiPageHash();
      rerender();
      mount.querySelector(`[data-bk-sizeview="${bkSizeState().view}"]`).focus();
      return;
    }
    const b = e.target.closest('[data-bk-sizesort]');
    if (!b) return;
    const [table, key] = b.dataset.bkSizesort.split(':');
    const cur = bkSizeState().sort[table];
    bkSizeState().sort[table] = { key, dir: cur.key === key ? (cur.dir === 'desc' ? 'asc' : 'desc') : (key === 'client' || key === 'policies' || key === 'basis' ? 'asc' : 'desc') };
    rerender();
    const again = mount.querySelector(`[data-bk-sizesort="${table}:${key}"]`);
    if (again) again.focus();
  };
  mount.onchange = (e) => {
    if (!e.target.matches('[data-bk-sizetop]')) return;
    bkSizeState().top = Number(e.target.value) || 10;
    uiSetHashParams({ top: bkSizeState().top === 10 ? '' : String(bkSizeState().top) });
    bkState().lastQuery = uiPageHash();
    rerender();
    mount.querySelector('[data-bk-sizetop]').focus();
  };
}

/* Tổng quan backup: one summary line with a link to the full tab (the two rankings live there). */
function bkSizeOverview(s) {
  const z = s.sizeStats;
  if (!z || !z.clients) return '';
  const top = (z.bySize || [])[0];
  return `<p class="bk-size-line">Dung lượng: ${bkNum(z.clients)} máy chủ backup thành công trong ${bkNum(s.period ? s.period.days : bkState().days)} ngày, tổng <b>${bkSize(z.totalGB)}</b>;
    10 máy chủ lớn nhất chiếm <b>${bkPct(z.top10SharePct)}</b>${top ? `; lớn nhất ${esc(top.client)} (${bkSize(top.sizeGB)})` : ''}.
    <a href="#/backup/size" data-nav-link="bk-size">Xem bảng dung lượng theo máy chủ</a></p>`;
}
