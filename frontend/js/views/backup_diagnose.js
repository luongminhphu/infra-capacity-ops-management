/* Backup → Chẩn đoán lỗi (N0a): why jobs failed on one Vietnam day. Numbers come from backend/app/backup/diagnose.py via
   api.backup.diagnose; this file only renders them (server = the page header's select, day = the box below). */

const BKD_CONF = { matched: 'Khớp phạm vi + thời gian', code_only: 'Chỉ khớp mã lỗi', current_only: 'Trạng thái hiện tại, không chắc lúc lỗi' };   // = report_backup_diagnose.CONF_LABEL
const BKD_KIND = { pool: 'Disk pool', volume: 'Volume', trylog: 'Try-log', code: 'Mã lỗi' };
const BKD_MAX_DAYS = 30;

const bkdDayIso = (offset = 0) => new Date(Date.now() + offset * 864e5).toLocaleDateString('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' });

/* ISO UTC → "dd/mm hh:mm" in Vietnam time, whatever the browser's zone. */
function bkdVn(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(+d)) return esc(String(iso));
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(d).map(x => [x.type, x.value]));
  return `${p.day}/${p.month} ${p.hour}:${p.minute}`;
}

function bkdState() {
  const st = bkState();
  if (!st.diag) st.diag = { day: bkdDayIso(), data: null, error: null, key: null, seq: 0, ai: {} };
  return st.diag;
}

const bkdJobsTable = (rows, withSchedule) => `<div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Client</th><th>IP</th><th>Policy</th>${withSchedule ? '<th>Schedule</th>' : ''}<th>Mã</th><th>Kết thúc (giờ VN)</th></tr></thead>
  <tbody>${(rows || []).map(s => `<tr><td>${bkClientLink(s.client)}</td><td class="mono">${esc(s.ip || '—')}</td><td>${esc(s.policy || '—')}</td>${withSchedule ? `<td>${esc(s.schedule || '—')}</td>` : ''}
    <td class="num">${esc(String(s.status ?? '—'))}</td><td>${bkdVn(s.endTime)}</td></tr>`).join('') || uiEmptyRow(withSchedule ? 6 : 5, 'Không có job mẫu.')}</tbody></table></div>`;

function bkdEvidence(e) {
  const body = e.kind === 'trylog' ? `<pre class="bkd-log">${esc(e.text)}</pre>` : `<div>${esc(e.text)}</div>`;
  return `<li><div><b>${esc(BKD_KIND[e.kind] || e.kind)}</b> · ${e.measuredAt ? bkdVn(e.measuredAt) : 'không có giờ đo'} · ${esc(BKD_CONF[e.confidence] || '')}</div>${body}</li>`;
}

function bkdDeep(d) {
  return `<div class="bkd-deep">
    <div class="sp-h">Bằng chứng</div><ul class="bkd-list">${d.evidence.map(bkdEvidence).join('')}</ul>
    <div class="sp-h">Dòng thời gian</div><ul class="bkd-list">${d.timeline.map(t => `<li>${bkdVn(t.at)} — ${esc(t.text)}</li>`).join('')}</ul>
    <div class="sp-h">Mã lỗi</div><ul class="bkd-list">${d.codes.map(c => `<li><b>${esc(String(c.code))}</b> — ${esc(c.desc)} · ${uiNumber(c.jobs)} job</li>`).join('')}</ul>
    <div class="sp-h">Việc cần làm</div><p>${esc(d.action)}</p>
    <div class="sp-h">Job mẫu${d.ownerJobs ? ` (${uiNumber(d.ownerJobs)} của owner đang lọc)` : ''}</div>${bkdJobsTable(d.sampleJobs, true)}
    <div class="bkd-ai"><button class="btn btn-secondary btn-sm hidden" type="button" data-bkd-ai="${esc(d.id)}" data-ai-gate="backup_diagnose"><i data-lucide="sparkles"></i>Phân tích sâu bằng AI</button>
      <div class="bkd-ai-out" id="bkdAi_${esc(d.id)}"></div></div></div>`;
}

function bkdItem(d, openId) {
  return `<details class="bkd-item"${d.id === openId ? ' open' : ''}><summary>
    <span class="bkd-head">${uiLevelPill(d.level)}<b class="bkd-cause">${esc(d.cause)}</b>${uiTag(BKD_CONF[d.confidence] || d.confidence)}${d.kind === 'persistent' ? uiTag(`Kéo dài ${uiNumber(d.persistDays)} ngày`) : ''}</span>
    <span class="muted-sub bkd-meta">${esc(d.groupLabel)} · ${esc(d.scope)}</span>
    <span class="muted-sub bkd-meta">${uiNumber(d.jobs)} job · ${uiNumber(d.clients)} client · nền ${uiNumber(d.baseline, 1, 1)}/ngày · ${bkdVn(d.firstAt)} – ${bkdVn(d.lastAt)}</span></summary>${bkdDeep(d)}</details>`;
}

/* Failed jobs per Vietnam day, the baseline window + the viewed day (highlighted). */
function bkdHistory(d) {
  const h = d.history || [], max = Math.max(1, ...h.map(x => x.failed));
  const cols = h.map(x => {
    const cur = x.day === d.day, top = Object.keys(x.byGroup).sort((a, b) => x.byGroup[b] - x.byGroup[a])[0];
    return `<li class="bkd-day${cur ? ' is-current' : ''}" title="${esc(`${x.day}: ${x.failed} / ${x.leafJobs} job lỗi · ${x.failedClients} client${top ? ' · ' + top : ''}`)}"${cur ? ' aria-current="date"' : ''}>
      <span class="bkd-day-n">${uiNumber(x.failed)}</span><span class="bkd-day-bar" style="height:${Math.round(x.failed * 100 / max)}%"></span><span class="bkd-day-l">${esc(x.day.slice(8))}/${esc(x.day.slice(5, 7))}</span></li>`;
  }).join('');
  return `<section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">14 ngày gần nhất</div>
    <p class="panel-sub">Số job lỗi mỗi ngày; ngày đang xem tô đậm.</p></div></div><ol class="bkd-days">${cols}</ol></section>`;
}

function bkdBody(d) {
  const t = d.totals, sc = d.scattered;
  const kpis = uiKpiStrip([{ label: 'Job (leaf)', value: uiNumber(t.leafJobs) }, { label: 'Job lỗi', valueHtml: `<span class="${t.failed ? 'tone-crit' : ''}">${uiNumber(t.failed)}</span>` },
    { label: 'Client lỗi', value: uiNumber(t.failedClients) }]);
  const diag = d.diagnoses.length ? d.diagnoses.map(x => bkdItem(x)).join('')
    : (t.failed ? uiNote('Không có cụm lỗi bất thường — xem mục lỗi rải rác bên dưới.') : uiEmpty('Không có job lỗi trong ngày'));
  const scat = sc.jobs ? `<p class="muted-sub">${uiNumber(sc.jobs)} job · ${uiNumber(sc.clients)} client — ${sc.byGroup.map(g => `${esc(g.label)} ${uiNumber(g.jobs)}`).join(' · ')}</p>
    <details class="bkd-item"><summary><span class="bkd-head"><b>Job mẫu lỗi rải rác</b></span></summary><div class="bkd-deep">${bkdJobsTable(sc.sampleJobs, false)}</div></details>` : uiNote('Không có lỗi rải rác.');
  return `${d.ownerScope ? uiNote(`${d.ownerScope}${d.scopeNote ? ` · ${d.scopeNote}` : ''}`) : ''}<p class="bkd-headline"><b>${esc(d.headline)}</b></p>
    <div class="kpi-strip-wrap">${kpis}</div>
    ${bkdHistory(d)}
    <section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Chẩn đoán</div>
      <p class="panel-sub">Cụm lỗi vượt mức nền ${uiNumber(14)} ngày hoặc nhiều client lỗi cùng lúc. Bấm một dòng để xem bằng chứng và job mẫu.</p></div></div>${diag}</section>
    <section class="table-card"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Lỗi rải rác</div>
      <p class="panel-sub">Lỗi không thành cụm: có thể là sự cố riêng của từng client.</p></div></div>${scat}</section>`;
}

function bkdToolbar(g) {
  return `<div class="bkd-bar"><label class="field"><span>Ngày</span><input id="bkdDay" data-date value="${esc(g.day)}" min="${bkdDayIso(-BKD_MAX_DAYS)}" max="${bkdDayIso()}"></label>
    <button class="btn btn-secondary btn-sm" type="button" data-bkd-dl="xlsx"><i data-lucide="sheet"></i>Excel</button>
    <button class="btn btn-primary btn-sm" type="button" data-bkd-dl="pdf"><i data-lucide="file-text"></i>PDF</button></div>`;
}

function bkDiagnose() {
  const g = bkdState(), st = bkState();
  const key = `${st.server}|${g.day}`;
  if (g.key !== key) { g.key = key; bkdLoad(key); }
  return `<section class="table-card bkd-wrap">${bkdToolbar(g)}<div id="bkdOut">${g.error ? uiError(g.error, 'data-bkd-retry') : g.data ? bkdBody(g.data) : uiLoading('Đang chẩn đoán…')}</div></section>`;
}

async function bkdLoad(key) {
  const g = bkdState(), st = bkState(), seq = ++g.seq;
  g.data = null; g.error = null;
  const out = $('#bkdOut'); if (out) out.innerHTML = uiLoading('Đang chẩn đoán…');
  let res = null, err = null;
  try { res = await api.backup.diagnose({ query: { server: st.server || 'all', day: g.day } }); } catch (e) { err = e.message; }
  if (seq !== g.seq || g.key !== key) return;
  g.data = res; g.error = err;
  const el = $('#bkdOut');
  if (!el) return;
  el.innerHTML = err ? uiError(err, 'data-bkd-retry') : bkdBody(res);
  refreshIcons();
  aiGate(el);
}

async function bkdAi(btn) {
  const g = bkdState(), st = bkState(), id = btn.dataset.bkdAi, out = $(`#bkdAi_${CSS.escape(id)}`);
  await aiRunInto(btn, out, async () => {
    let r;
    try { r = await api.backup.diagnoseAi(id, { query: { server: st.server || 'all', day: g.day } }); }
    catch (e) { if (e.status === 409) return `${uiNote('Tác vụ đang tắt — bật ở Cài đặt → AI & MCP')}<a href="#/settings/ai" data-nav-link="set-ai">Mở Cài đặt → AI &amp; MCP</a>`; throw e; }
    const list = (title, xs) => xs.length ? `<div class="sp-h">${title}</div><ul class="bkd-list">${xs.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
    return `<div class="home-ai"><div class="home-brief-head"><span class="eyebrow">AI đề xuất — kiểm chứng trước khi làm</span>${aiNote(r.cached)}</div>
      <p class="home-brief-text">${esc(r.summary)}</p>
      ${r.likelyCauses.length ? `<div class="sp-h">Nguyên nhân khả dĩ</div><ul class="bkd-list">${r.likelyCauses.map(c => `<li><b>${esc(c.cause)}</b> ${uiTag('Tin cậy ' + (AI_CONF[c.confidence] || c.confidence))}<span class="muted-sub bk-wrap">${esc(c.why)}</span></li>`).join('')}</ul>` : ''}
      ${list('Cần kiểm tra', r.checks)}${list('Cách xử lý', r.fix)}${list('Chưa rõ', r.unknowns)}</div>`;
  });
}

function bindBackupDiagnose() {
  const body = $('#bkBody');
  if (!body || body.dataset.bkdBound) return;
  body.dataset.bkdBound = '1';
  body.addEventListener('change', e => {
    if (e.target.id !== 'bkdDay' || !e.target.value) return;
    bkdState().day = e.target.value;
    renderBackupBody();
  });
  body.addEventListener('click', async e => {
    const ai = e.target.closest('[data-bkd-ai]'), dl = e.target.closest('[data-bkd-dl]');
    if (ai) return bkdAi(ai);
    if (e.target.closest('[data-bkd-retry]')) { const g = bkdState(); g.key = null; return renderBackupBody(); }
    if (!dl) return;
    const g = bkdState(), st = bkState(), pdf = dl.dataset.bkdDl === 'pdf', fn = pdf ? api.backup.diagnosePdf : api.backup.diagnoseXlsx;
    dl.disabled = true;
    try { await fn.download({ query: { server: st.server || 'all', day: g.day } }, `ICO_Chan_doan_backup_${g.day}.${pdf ? 'pdf' : 'xlsx'}`); }
    catch (err) { bkSetStatus(`Không xuất được báo cáo: ${err.message}`, true); }
    finally { dl.disabled = false; }
  });
}
