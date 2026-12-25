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

/* Matrix of the score deductions (pure). Columns = the components in use, in the backend's order (the keys of `weights`); a cell is
   {deduction, step}: step 0 = nothing lost, 1–5 = the share of the rescaled weight lost, in fifths; null = not scored for this row. */
function hsMatrix(rows, available, weights) {
  const keys = Object.keys(weights).filter(k => available.includes(k));
  const total = keys.reduce((s, k) => s + weights[k], 0);
  const of = (x, k) => x.components.find(c => c.key === k);
  return { cols: keys.map(k => ({ key: k, label: rows.map(x => of(x, k)).find(Boolean)?.label || k })),
    rows: rows.map(x => keys.map((k) => {
      const c = of(x, k);      // the 0.05 step absorbs the one-decimal rounding of `deduction`
      return c ? { deduction: c.deduction, step: c.deduction > 0 ? Math.min(5, Math.max(1, Math.ceil(c.deduction / (weights[k] * 100 / total) * 5 - 0.05))) : 0 } : null;
    })) };
}
const HS_SHORT = { capacity: 'Capa\u00adcity', contention: 'Nghẽn', config: 'Cấu hình', lifecycle: 'Vòng đời', backup: 'Backup', hardware: 'Phần cứng', incidents: 'Sự cố' };      // phone column heads

/* The issue that leads: worst level, then the component that lost most; one VM's old snapshot never leads over another issue of that level. */
function hsLeadIssue(x) {
  const issues = [...x.components].sort((a, b) => b.deduction - a.deduction).flatMap(c => c.issues.map(i => ({ ...i, area: c.label })));
  const lv = uiWorst(...issues.map(i => i.level)), at = issues.filter(i => i.level === lv);
  return at.find(i => i.page !== 'infra-snap') || at[0];
}

/* Block title: the lowest cluster and its heaviest open event (plain text). */
function hsHeadline(clusters) {
  const x = clusters[0];
  if (!x) return 'Điểm sức khoẻ';
  const top = hsLeadIssue(x);
  if (!top) return 'Không cluster nào bị trừ điểm';
  return `${x.name} (${x.vcenterKey}) thấp nhất, ${uiNumber(x.score, 1)}: ${homeCleanTitle(top.title)}`;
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
  const lost = new Set(evaluateHaHeadroom().filter(capIsLost).map(h => `${h.vcenterKey}|${h.cluster}`));
  const vc = historyVcenterParam();
  // [row, index in the report]: data-hs-open points into the unfiltered list
  const clusters = d.clusters.map((x, i) => [x, i]).filter(([x]) => vc === 'all' || x.vcenterKey === vc), systems = d.systems.map((x, i) => [x, i]);
  const table = (all, kind) => {
    const lostRow = (x) => kind === 'cluster' && lost.has(`${x.vcenterKey}|${x.name}`);
    const rows = all.filter(([x], n) => hsState.all || n < HS_ROWS || lostRow(x)), noun = kind === 'cluster' ? 'Cluster' : 'Hệ thống';
    const m = hsMatrix(rows.map(([x]) => x), d.available, d.weights);
    const cell = (c) => (c ? `<td role="cell" class="hs-c hs-${c.step}" data-v="${c.deduction}">${c.deduction > 0 ? `−${uiNumber(c.deduction, 1)}` : '0'}</td>`
      : '<td role="cell" class="hs-c hs-0" data-v=""><span aria-hidden="true">–</span><span class="sr-only">không tính</span></td>');
    const tr = ([x, i], n) => {
      // one level per cluster (executive.js); its parts are spelt out only when the pill says more than the score does
      const lv = kind === 'cluster' ? execClusterLevel(x.name, x.vcenterKey) : { lv: x.level };
      const why = lostRow(x) ? 'không chịu được mất 1 host' : lv.lv !== x.level ? lv.parts : '';
      const full = kind === 'cluster' ? `${x.name} (${x.vcenterKey})` : `${x.code} ${x.name}`;
      return `<tr role="row" class="infra-row" data-hs-open="${kind}|${i}"><th role="rowheader" scope="row" class="hs-name">${kind === 'cluster' ? uiEntityLink('cluster', x.name, x.vcenterKey, false) : `<b>${esc(x.code)}</b>`}<span class="muted-sub">${esc(kind === 'cluster' ? x.vcenterKey : x.name)} · ${uiNumber(x.vms)} VM</span></th>
        ${m.rows[n].map(cell).join('')}<td role="cell" class="hs-total" data-v="${x.score}"><button class="link-btn" type="button" data-hs-btn aria-label="${esc(`Xem điểm trừ của ${full}: ${uiNumber(x.score, 1)} trên 100`)}">${uiNumber(x.score, 1)}</button>${HS_LV(lv.lv)}${why ? `<span class="muted-sub">${esc(why)}</span>` : ''}</td></tr>`;
    };
    const head = m.cols.map(c => `<th role="columnheader" scope="col"><span class="hs-full">${esc(c.label)}</span><span class="hs-short">${esc(HS_SHORT[c.key] || c.label)}</span></th>`).join('');
    return `${rows.length ? `<div class="table-scroll"><table role="table" class="data-table hs-matrix" data-ui-sort><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col" class="hs-name">${noun}</th>${head}
      <th role="columnheader" scope="col" class="hs-total">Điểm / 100</th></tr></thead><tbody role="rowgroup">${rows.map(tr).join('')}</tbody></table></div>` : uiEmpty('Chưa có dữ liệu.')}
    ${all.length > rows.length ? `<div class="multi-row-add"><button class="btn btn-ghost btn-sm" type="button" data-hs-all>Xem thêm ${uiNumber(all.length - rows.length)} ${noun.toLowerCase()}</button></div>` : ''}`;
  };
  const key = `<p class="hs-key muted-sub">Ít ${[1, 2, 3, 4, 5].map(n => `<i class="hs-${n}" aria-hidden="true"></i>`).join('')} Nhiều<span>0: không trừ điểm</span></p>`;
  // clusters are open; systems stay folded, the summary keeping the count and the lowest score
  mount.innerHTML = `<div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(hsHeadline(clusters.map(([x]) => x)))}</div>
      <p class="panel-sub">Điểm trừ theo sự kiện đang mở, không phải % overcommit. Ô càng đậm càng mất nhiều so với trọng số của mảng đó; bấm một dòng để xem nguyên nhân. Điểm không tính mất 1 host (N+1), mức chung thì có.${uiInfo('0–100 từ sự kiện và sự cố đang mở: Capacity & storage 20, Nghẽn 15, Cấu hình 10, Vòng đời 15, Backup & DR 20, Phần cứng 10, Sự cố 10. Từ 85: an toàn; từ 70: theo dõi; từ 50: cảnh báo.', 'Cách tính điểm')}</p></div></div>
    ${table(clusters, 'cluster')}
    <details class="exec-more" data-hs-fold="system"${hsState.open.system ? ' open' : ''}><summary>Theo hệ thống (${uiNumber(systems.length)})${
      systems.length ? ` · thấp nhất ${uiNumber(Math.min(...d.systems.map(x => x.score)), 1)}` : ''}</summary>${table(systems, 'system')}</details>${key}`;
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
  if (!row || e.target.closest('a,button:not([data-hs-btn])')) return;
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

/* Cluster card (CI card): the score of that entity, null when it has none; other failures are the caller's to show. */
async function hsIntoEntity(params) {
  try { return await api.healthScore.one({ query: params }); } catch (err) { if (err.status === 404) return null; throw err; }
}

/* Hệ thống & Owner → system pane: the breakdown of system `id`. */
const hsSystemHtml = async (id) => `<div class="sp-h" role="heading" aria-level="4">Điểm sức khoẻ</div>${hsBreakdownHtml(await api.healthScore.one({ query: { system: id } }))}`;
