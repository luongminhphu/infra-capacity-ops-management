/* =========================================================
   Điểm sức khoẻ (ICO v2 G10a): 0–100 per cluster / system from the open events (G5) and incidents, by component
   (capacity, contention, config, lifecycle, backup & DR, hardware, incidents). Data: /api/health-score. Every deduction lists
   the events behind it, each with its source page. Shown on Trang chủ → Điều hành, the cluster card and the system dialog.
   ========================================================= */
const HS_LV = (lv) => uiLevelPill(lv);

/* 90-day trend as a small inline SVG (one point per day, 0–100). */
function hsSpark(trend) {
  if (!trend || trend.length < 2) return '<span class="muted-sub">—</span>';
  const w = 90, h = 22, n = trend.length - 1;
  const pts = trend.map((p, i) => `${(i / n * w).toFixed(1)},${(h - p[1] / 100 * h).toFixed(1)}`).join(' ');
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="Xu hướng 90 ngày: ${uiNumber(trend[0][1], 1)} → ${uiNumber(trend[n][1], 1)}">
    <polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>`;
}

function hsTop(x) {
  const top = x.components.filter(c => c.deduction > 0).sort((a, b) => b.deduction - a.deduction).slice(0, 2);
  return top.map(c => `${esc(c.label)} −${uiNumber(c.deduction, 1)}`).join(' · ') || 'Không có điểm trừ';
}

function hsBreakdownHtml(x) {
  const rows = x.components.map(c => `<tr><td><b>${esc(c.label)}</b><span class="muted-sub">trọng số ${uiNumber(c.weight, 1)}</span></td>
      <td class="num">${c.deduction > 0 ? `−${uiNumber(c.deduction, 1)}` : '0'}</td>
      <td>${c.issues.length ? `<ul class="en-links">${c.issues.slice(0, 8).map(i => `<li>${uiLevelPill(i.level)} ${i.page
        ? `<button class="link-btn" type="button" data-nav-link="${esc(i.page)}">${esc(i.title)}</button>` : esc(i.title)}</li>`).join('')}
        ${c.issues.length > 8 ? `<li class="muted-sub">… và ${uiNumber(c.issues.length - 8)} sự kiện khác</li>` : ''}</ul>` : '<span class="muted-sub">Không có sự kiện đang mở</span>'}</td></tr>`).join('');
  return `<p>${HS_LV(x.level)} <b>${uiNumber(x.score, 1)}</b> / 100 ${hsSpark(x.trend)}</p>
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Thành phần</th><th class="num">Điểm trừ</th><th>Sự kiện đang mở</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${x.dropped.length ? `<p class="muted-sub">Không tính (nguồn chưa cấu hình / module tắt): ${esc(x.dropped.map(d => d.label).join(', '))} — trọng số chia lại cho các thành phần còn lại.</p>` : ''}`;
}

async function renderHealthScores() {
  const mount = $('#execScoreMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d;
  try { d = await apiCached('/health-score', { onFresh: apiFreshRedraw(mount, renderHealthScores) }); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  hsState.data = d;
  const table = (rows, kind) => `<div class="table-scroll"><table class="data-table"><thead><tr><th>Mức</th><th>${kind === 'cluster' ? 'Cluster' : 'Hệ thống'}</th>
      <th class="num">Điểm</th><th>90 ngày</th><th>Trừ nhiều nhất</th></tr></thead><tbody>${rows.map((x, i) => `<tr class="infra-row" tabindex="0" data-hs-open="${kind}|${i}">
      <td>${HS_LV(x.level)}</td><td>${kind === 'cluster' ? uiEntityLink('cluster', x.name, x.vcenterKey, false) : `<b>${esc(x.code)}</b>`}<span class="muted-sub">${esc(kind === 'cluster' ? x.vcenterKey : x.name)} · ${uiNumber(x.vms)} VM</span></td>
      <td class="num"><b>${uiNumber(x.score, 1)}</b></td><td>${hsSpark(x.trend)}</td><td>${hsTop(x)}</td></tr>`).join('') || uiEmptyRow(5, 'Chưa có dữ liệu.')}</tbody></table></div>`;
  mount.innerHTML = `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Điểm sức khoẻ</div>
      <p class="panel-sub">0–100 từ sự kiện và sự cố đang mở: Capacity & storage 20, Nghẽn 15, Cấu hình 10, Vòng đời 15, Backup & DR 20, Phần cứng 10, Sự cố 10.
        ≥ 85 an toàn · ≥ 70 theo dõi · ≥ 50 cảnh báo. Thấp nhất trước; bấm một dòng để xem từng điểm trừ.</p></div></div>
    ${table(d.clusters, 'cluster')}<div class="sp-h">Theo hệ thống</div>${table(d.systems, 'system')}`;
  hsVerdictNote();
}
const hsState = { data: null };

/* Verdict above is Capacity only; surface cluster scores worse than "ok" so the two readings do not contradict. */
function hsVerdictNote() {
  const el = $('#execScoreNote');
  if (!el || !hsState.data) return;
  const n = (lv) => hsState.data.clusters.filter(c => c.level === lv).length;
  const [crit, bad] = [n('crit'), n('bad')];
  el.innerHTML = crit + bad ? `Điểm sức khoẻ: ${uiNumber(crit)} cluster ${uiPill('crit', 'VƯỢT NGƯỠNG')} ${uiNumber(bad)} cluster ${uiPill('bad', 'CẢNH BÁO')} — kết luận trên chỉ xét capacity. <button class="link-btn" type="button" data-scroll-to="execScoreMount">xem bảng điểm</button>` : '';
}

document.addEventListener('click', (e) => {
  const row = e.target.closest('[data-hs-open]');
  if (!row || e.target.closest('a,button')) return;
  const [kind, i] = row.dataset.hsOpen.split('|');
  const x = hsState.data[kind === 'cluster' ? 'clusters' : 'systems'][Number(i)];
  uiPanelDialog(`Điểm sức khoẻ — ${esc(kind === 'cluster' ? x.name : `${x.code} ${x.name}`)}`, hsBreakdownHtml(x),
    '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
});
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-scroll-to]');
  if (b) document.getElementById(b.dataset.scrollTo)?.scrollIntoView({ block: 'start' });
});
document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.closest('[data-hs-open]')) e.target.click(); });

/* Cluster card (CI card) and system dialog: the breakdown of that entity. */
async function hsIntoEntity(mount, params) {
  try {
    const x = await apiRequest(`/health-score/entity?${new URLSearchParams(params)}`);
    mount.insertAdjacentHTML('beforeend', `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Điểm sức khoẻ</div>${hsBreakdownHtml(x)}</section>`);
    if (typeof enTabs === 'function') enTabs(mount);
    refreshIcons();
  } catch (err) { /* no score for this object */ }
}

async function hsIntoSystemDialog(id) {
  try {
    const x = await apiRequest(`/health-score/entity?system=${encodeURIComponent(id)}`);
    const host = $('#spDialogBody .sp-dialog-body');
    if (host) host.insertAdjacentHTML('beforeend', `<div class="sp-h">Điểm sức khoẻ</div>${hsBreakdownHtml(x)}`);
  } catch (err) { /* optional block */ }
}
