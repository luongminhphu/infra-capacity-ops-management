/* =========================================================
   Điểm sức khoẻ (ICO v2 G10a): 0–100 per cluster / system from the open events (G5) and incidents, by component
   (capacity, contention, config, lifecycle, backup & DR, hardware, incidents). Data: health-score. Every deduction lists
   the events behind it, each with its source page. Shown on Trang chủ → Điều hành, the cluster card and the system dialog.
   ========================================================= */
const HS_LV = (lv) => uiLevelPill(lv);

function hsTop(x) {      // plain text: the caller escapes
  const top = x.components.filter(c => c.deduction > 0).sort((a, b) => b.deduction - a.deduction).slice(0, 2);
  return top.map(c => `${c.label} −${uiNumber(c.deduction, 1)}${c.issues.length ? ` (${uiNumber(c.issues.length)} sự kiện)` : ''}`).join(' · ') || 'Không có điểm trừ';
}

function hsBreakdownHtml(x) {
  const rows = x.components.map(c => `<tr><td><b>${esc(c.label)}</b><span class="muted-sub">trọng số ${uiNumber(c.weight, 1)}</span></td>
      <td class="num">${c.deduction > 0 ? `−${uiNumber(c.deduction, 1)}` : '0'}</td>
      <td class="wrap">${c.issues.length ? `<ul class="en-links">${c.issues.slice(0, 8).map(i => `<li>${uiLevelPill(i.level)} ${i.page
        ? `<button class="link-btn" type="button" data-nav-link="${esc(i.page)}">${esc(i.title)}</button>` : esc(i.title)}${i.ip ? ` <span class="muted-sub mono">${esc(i.ip)}</span>` : ''}</li>`).join('')}
        ${c.issues.length > 8 ? `<li class="muted-sub">… và ${uiNumber(c.issues.length - 8)} sự kiện khác</li>` : ''}</ul>` : '<span class="muted-sub">Không có sự kiện đang mở</span>'}</td></tr>`).join('');
  return `<p>${HS_LV(x.level)} Điểm sức khoẻ <b>${uiNumber(x.score, 1)}</b> / 100 ${(x.trend || []).length > 1 ? uiSpark(x.trend.map(p => p[1]), { label: 'Xu hướng 90 ngày', min: 0, max: 100 }) : ''}</p>
    <div class="table-scroll"><table class="data-table hs-table"><thead><tr><th>Thành phần</th><th class="num">Điểm trừ</th><th>Sự kiện đang mở</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${x.dropped.length ? `<p class="muted-sub">Không tính (nguồn chưa cấu hình / module tắt): ${esc(x.dropped.map(d => d.label).join(', '))} — trọng số chia lại cho các thành phần còn lại.</p>` : ''}`;
}

async function renderHealthScores() {
  const mount = $('#execScoreMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  hsState.error = false; hsVerdictNote();      // the verdict waits (or retries) with the table
  let d;
  try { d = await api.healthScore.report({ cache: { onFresh: apiFreshRedraw(mount, renderHealthScores) } }); } catch (err) { mount.innerHTML = uiError(err.message); hsState.error = true; hsVerdictNote(); return; }
  hsState.data = d; hsState.error = false;
  const HS_ROWS = 5;      // lowest scores first; the rest on demand
  // the score leaves N+1 out (the verdict adds it), so a cluster that cannot lose a host is always listed and marked
  const lost = new Set(evaluateHaHeadroom().filter(h => h.eligible && capHa(h).level === 'crit').map(h => `${h.vcenterKey}|${h.cluster}`));
  const table = (all, kind) => { const lostRow = (x) => kind === 'cluster' && lost.has(`${x.vcenterKey}|${x.name}`);
    const rows = all.map((x, i) => [x, i]).filter(([x, i]) => hsState.all || i < HS_ROWS || lostRow(x)), trend = all.some(x => (x.trend || []).length > 1);      // no trend yet: no column of dashes
    const level = (x) => (kind === 'cluster' ? execClusterLevel(x.name, x.vcenterKey) : { lv: x.level, parts: '' });      // one level per cluster (executive.js)
    return `<div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>${kind === 'cluster' ? 'Mức chung' : 'Mức theo điểm'}</th><th>${kind === 'cluster' ? 'Cluster' : 'Hệ thống'}</th>
      <th class="num">Điểm</th>${trend ? '<th data-nosort>90 ngày</th>' : ''}<th>Trừ nhiều nhất</th></tr></thead><tbody>${rows.map(([x, i]) => `<tr class="infra-row" tabindex="0" data-hs-open="${kind}|${i}">
      <td data-v="${UI_LEVEL_RANK[level(x).lv] ?? 9}">${HS_LV(level(x).lv)}${level(x).parts ? `<span class="muted-sub">${esc(level(x).parts)}</span>` : ''}</td><td data-label="${kind === 'cluster' ? 'Cluster' : 'Hệ thống'}"><span>${kind === 'cluster' ? uiEntityLink('cluster', x.name, x.vcenterKey, false) : `<b>${esc(x.code)}</b>`}<span class="muted-sub">${esc(kind === 'cluster' ? x.vcenterKey : x.name)} · ${uiNumber(x.vms)} VM</span></span></td>
      <td class="num" data-label="Điểm" data-v="${x.score}"><b>${uiNumber(x.score, 1)}</b></td>${trend ? `<td data-label="90 ngày">${uiSpark((x.trend || []).map(p => p[1]), { label: 'Xu hướng 90 ngày', min: 0, max: 100 })}</td>` : ''}<td class="wrap" data-label="Trừ nhiều nhất"><span>${esc(hsTop(x))}</span></td></tr>`).join('') || uiEmptyRow(trend ? 5 : 4, 'Chưa có dữ liệu.')}</tbody></table></div>
    ${all.length > rows.length ? `<div class="multi-row-add"><button class="btn btn-ghost btn-sm" type="button" data-hs-all>Xem thêm ${uiNumber(all.length - rows.length)} ${kind === 'cluster' ? 'cluster' : 'hệ thống'}</button></div>` : ''}`; };
  // both tables folded: the verdict above already names the worst; the summary keeps the count and the lowest score
  const fold = (kind, title, all) => `<details class="exec-more" data-hs-fold="${kind}"${hsState.open[kind] ? ' open' : ''}><summary>${title} (${uiNumber(all.length)})${
    all.length ? ` · thấp nhất ${uiNumber(Math.min(...all.map(x => x.score)), 1)}` : ''}</summary>${table(all, kind)}</details>`;
  mount.innerHTML = `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Điểm sức khoẻ</div>
      <p class="panel-sub">Thấp nhất trước, bấm một dòng để xem điểm trừ. Điểm không tính mất 1 host (N+1), mức chung thì có.${uiInfo('0–100 từ sự kiện và sự cố đang mở: Capacity & storage 20, Nghẽn 15, Cấu hình 10, Vòng đời 15, Backup & DR 20, Phần cứng 10, Sự cố 10. Từ 85: an toàn; từ 70: theo dõi; từ 50: cảnh báo.', 'Cách tính điểm')}</p></div></div>
    ${fold('cluster', 'Theo cluster', d.clusters)}${fold('system', 'Theo hệ thống', d.systems)}`;
  mount.querySelectorAll('[data-hs-fold]').forEach(el => el.addEventListener('toggle', () => { hsState.open[el.dataset.hsFold] = el.open; }));
  hsVerdictNote();
}
const hsState = { data: null, error: false, all: false, open: {} };

/* The Điều hành verdict folds in cluster scores: redraw it from the stored brief. */
function hsVerdictNote() { if (execBriefLast) renderExecutiveBriefCard(execBriefLast); renderExecutiveTopRisk(); }      // cluster cards carry the same overall level

document.addEventListener('click', (e) => {
  if (e.target.closest('[data-hs-retry]')) { renderHealthScores(); return; }
  if (e.target.closest('[data-hs-all]')) { hsState.all = true; renderHealthScores(); return; }
  const row = e.target.closest('[data-hs-open]');
  if (!row || e.target.closest('a,button')) return;
  const [kind, i] = row.dataset.hsOpen.split('|');
  const x = hsState.data[kind === 'cluster' ? 'clusters' : 'systems'][Number(i)];
  uiPanelDialog(`Điểm sức khoẻ — ${esc(kind === 'cluster' ? `${x.name} (${x.vcenterKey})` : `${x.code} ${x.name}`)}`, hsBreakdownHtml(x),
    '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Đóng</button>');
});
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-scroll-to]');
  if (!b) return;
  const to = document.getElementById(b.dataset.scrollTo);
  to?.querySelectorAll('[data-hs-fold]').forEach(el => { el.open = true; });
  to?.scrollIntoView({ block: 'start' });
});
document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.closest('[data-hs-open]')) e.target.click(); });

/* Cluster card (CI card): the score of that entity, null when it has none; other failures are the caller's to show. */
async function hsIntoEntity(params) {
  try { return await api.healthScore.one({ query: params }); } catch (err) { if (err.status === 404) return null; throw err; }
}

/* Hệ thống & Owner → system pane: the breakdown of system `id`. */
const hsSystemHtml = async (id) => `<div class="sp-h" role="heading" aria-level="4">Điểm sức khoẻ</div>${hsBreakdownHtml(await api.healthScore.one({ query: { system: id } }))}`;
