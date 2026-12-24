/* =========================================================
   Sự cố & thay đổi → Cửa sổ bảo trì (#/incidents/maintenance) + SLA hệ thống (#/incidents/sla).
   Số liệu từ maintenance, sla (events/sla.py) — SLA cũng hiện trong Hồ sơ hệ thống.
   ========================================================= */
const MW_SCOPE = { all: 'Toàn bộ hạ tầng', system: 'Một hệ thống', ci: 'Một đối tượng (host, máy chủ, datastore…)' };
const MW_STATE = { active: 'Đang bảo trì', planned: 'Sắp tới', done: 'Đã xong' };
const MW_REPEAT = { '': 'Không lặp', weekly: 'Hàng tuần', monthly: 'Hàng tháng' };

const mwSpan = (w) => `${uiDateTime(w.startsAt, 'short')} → ${uiDateTime(w.endsAt, 'short')}`;

/* One table row per window; the occurrences of a repeated window share one row showing the running / next one. */
function mwRowsHtml(items, canManage) {
  const groups = new Map();
  items.forEach(w => { const k = w.seriesId || w.id; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(w); });
  const del = (w, label) => `<button class="btn btn-ghost btn-sm" type="button" data-mw-del="${esc(w.id)}">${label}</button>`;
  const at = (w) => new Date(w.startsAt).getTime();
  return [...groups.values()].map(list => {
    const occ = [...list].sort((a, b) => at(a) - at(b)), left = occ.filter(w => w.state !== 'done');
    return { occ, left, w: left[0] || occ[occ.length - 1] };
  }).sort((a, b) => at(b.w) - at(a.w)).map(({ occ, left, w }) => {
    const series = !!w.seriesId;
    const more = series ? `<details class="mw-series"><summary>${left.length ? `Còn ${uiNumber(left.length)} lần, đến ${esc(uiDateTime(left[left.length - 1].startsAt, 'date'))}` : `Đã xong ${uiNumber(occ.length)} lần`}</summary>
        <ul>${occ.map(o => `<li><span>${esc(mwSpan(o))}</span>${uiTag(MW_STATE[o.state])}${canManage ? del(o, 'Xoá') : ''}</li>`).join('')}</ul></details>` : '';
    const action = !series ? del(w, 'Xoá')
      : occ.some(o => o.state === 'planned') ? `<button class="btn btn-ghost btn-sm" type="button" data-mw-series="${esc(w.id)}">Xoá các lần sắp tới</button>` : '';
    return `<tr><td><b>${esc(w.title)}</b>${w.note ? `<span class="muted-sub">${esc(w.note)}</span>` : ''}</td>
      <td>${esc(MW_SCOPE[w.scope])}${w.scopeName ? `<span class="muted-sub">${esc(w.scopeName)}</span>` : ''}</td>
      <td>${esc(mwSpan(w))}${more}</td>
      <td>${uiTag(MW_STATE[w.state])}</td><td>${esc(w.createdBy || '')}</td>
      ${canManage ? `<td>${action}</td>` : ''}</tr>`;
  }).join('');
}

/* Calendar of maintenance windows: weeks from the Monday of (today − 30 d) to the Sunday of (today + 30 d); a window touches a day when it overlaps [00:00, 24:00) local. */
const MW_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'], MW_SCOPE_WORD = { all: 'Toàn bộ', system: 'Hệ thống', ci: 'CI' };
function mwCalendarHtml(items) {
  const DAY = 864e5, day0 = (t) => { const d = new Date(t); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };
  const today = day0(Date.now()), lo = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 30), hi = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 31);
  const ws = items.map(w => ({ ...w, a: new Date(w.startsAt), b: new Date(w.endsAt) })).filter(w => w.a < hi && w.b > lo).sort((x, y) => x.a - y.a);
  if (!ws.length) return uiEmpty('Không có cửa sổ bảo trì nào trong 60 ngày quanh hôm nay.');
  const now = new Date(), in30 = new Date(+today + 31 * DAY), soon = ws.filter(w => w.b > now && w.a < in30);
  // windows not yet over that share hours on the same scope (or one of them covers everything); sorted by start: stop at the first that begins after i ends
  const live = ws.filter(w => w.b > now), clash = new Set(), same = (x, y) => x.scope === 'all' || y.scope === 'all' || (x.scope === y.scope && x.scopeId === y.scopeId);
  for (let i = 0; i < live.length; i++) for (let j = i + 1; j < live.length && live[j].a < live[i].b; j++) if (same(live[i], live[j])) { clash.add(live[i]); clash.add(live[j]); }
  const sum = `${uiNumber(soon.length)} cửa sổ trong 30 ngày tới${soon.length ? `; gần nhất: ${soon[0].title} ${uiDateTime(soon[0].startsAt, 'short')}` : ''}.${clash.size ? ` ${uiNumber(clash.size)} cửa sổ chưa kết thúc trùng giờ trên cùng phạm vi.` : ''}`;
  const start = new Date(lo.getFullYear(), lo.getMonth(), lo.getDate() - ((lo.getDay() + 6) % 7));
  const weeks = [];
  for (let d = start; d < hi; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 7)) {
    const cells = Array.from({ length: 7 }, (_, i) => {
      const c = new Date(d.getFullYear(), d.getMonth(), d.getDate() + i), nx = new Date(c.getFullYear(), c.getMonth(), c.getDate() + 1);
      const hit = ws.filter(w => w.a < nx && w.b > c), isToday = +c === +today, out = c < lo || c >= hi;
      const dm = uiDateTime(c, 'date'), num = c.getDate() === 1 || (weeks.length === 0 && i === 0) ? dm.slice(0, 5) : dm.slice(0, 2);
      const names = hit.slice(0, 2).map(w => `<span class="mc-w" title="${esc(`${MW_SCOPE_WORD[w.scope]}${w.scopeName ? ` ${w.scopeName}` : ''}: ${w.title}, ${uiDateTime(w.startsAt, 'short')} → ${uiDateTime(w.endsAt, 'short')}`)}">${w.scope === 'all' ? `${uiTag('Toàn bộ')} ` : ''}${esc(w.title)}</span>`).join('');
      return `<td class="mc-d${isToday ? ' mc-today' : ''}${out ? ' mc-out' : ''}"><span class="mc-n">${num}</span>${isToday ? '<span class="tag mc-tag">Hôm nay</span>' : ''}${hit.length ? `<span class="mc-c"><b>${uiNumber(hit.length)}</b><span class="mc-u"> cửa sổ</span></span><span class="mc-names">${names}${hit.length > 2 ? `<span class="muted-sub">+${hit.length - 2}</span>` : ''}</span>` : ''}</td>`;
    });
    weeks.push(`<tr>${cells.join('')}</tr>`);
  }
  return `<p class="muted-sub">Mỗi ô là một ngày; số là cửa sổ bảo trì chạm ngày đó (30 ngày trước → 30 ngày tới).</p><p>${esc(sum)}</p>
    <table class="data-table mc-cal"><thead><tr>${MW_DAYS.map(t => `<th scope="col">${t}</th>`).join('')}</tr></thead><tbody>${weeks.join('')}</tbody></table>`;
}

async function renderMaintenanceView() {
  const mount = $('#maintMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d, systems = [];
  try {
    d = await api.sla.listWindows();
    if (d.canManage) systems = (await api.owners.listSystems({ query: { limit: 500 } })).items;
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const rows = mwRowsHtml(d.items, d.canManage);
  const local = (offsetH) => uiLocalInput(new Date(Date.now() + offsetH * 3600e3).toISOString());
  mount.innerHTML = `${d.canManage ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Khai cửa sổ bảo trì</div>
      <p class="panel-sub">Trong khung giờ này, cảnh báo của đối tượng trong phạm vi được giữ nguyên (không gửi mới, không báo “Đã hết”); sự cố vẫn ghi lại nhưng không tính vào SLA.</p>
      <form class="mw-form" id="mwForm" novalidate>
        <label class="field"><span>Tên</span><input id="mwTitle" maxlength="255" required placeholder="Vd: nâng firmware"></label>
        <label class="field"><span>Phạm vi</span><select id="mwScope">${Object.entries(MW_SCOPE).map(([k, t]) => `<option value="${k}"${k === 'system' ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
        <label class="field" id="mwSysF"><span>Hệ thống</span><select id="mwSys" required>${systems.map(s => `<option value="${esc(s.id)}">${esc(s.code)} — ${esc(s.name)}</option>`).join('')}</select></label>
        <label class="field hidden" id="mwCiF"><span>Mã CI</span><input id="mwCi" type="number" min="1" placeholder="số ở địa chỉ thẻ đối tượng"></label>
        <label class="field"><span>Bắt đầu</span><input id="mwStart" data-datetime required value="${local(1)}"></label>
        <label class="field"><span>Kết thúc</span><input id="mwEnd" data-datetime required value="${local(3)}"></label>
        <label class="field"><span>Lặp lại</span><select id="mwRepeat">${Object.entries(MW_REPEAT).map(([k, t]) => `<option value="${k}">${t}</option>`).join('')}</select></label>
        <label class="field hidden" id="mwUntilF"><span>Đến ngày</span><input id="mwUntil" data-date></label>
        <label class="field mw-note"><span>Ghi chú</span><input id="mwNote" maxlength="500"></label>
        <button class="btn btn-primary btn-sm" type="submit">Lưu</button>
      </form><p class="src-result" id="mwMsg" role="status"></p></section>` : ''}
    ${d.items.length ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Lịch bảo trì</div>${mwCalendarHtml(d.items)}</section>` : ''}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Cửa sổ bảo trì (60 ngày qua và sắp tới)</div>
      ${rows ? `<div class="table-scroll" role="region" tabindex="0" aria-label="Cửa sổ bảo trì"><table class="data-table">
        <thead><tr><th>Tên</th><th>Phạm vi</th><th>Thời gian</th><th>Trạng thái</th><th>Người khai</th>${d.canManage ? '<th></th>' : ''}</tr></thead>
        <tbody>${rows}</tbody></table></div>` : uiEmpty('Chưa có cửa sổ bảo trì nào.')}</section>`;
  const scope = $('#mwScope');
  if (scope) {
    scope.onchange = () => {
      $('#mwSysF').classList.toggle('hidden', scope.value !== 'system'); $('#mwCiF').classList.toggle('hidden', scope.value !== 'ci');
      $('#mwSys').required = scope.value === 'system'; $('#mwCi').required = scope.value === 'ci';
    };
    $('#mwRepeat').onchange = (e) => {
      $('#mwUntilF').classList.toggle('hidden', !e.target.value); $('#mwUntil').required = !!e.target.value;
    };
    uiDateAfter($('#mwStart'), $('#mwEnd'));
    $('#mwEnd').setAttribute('data-min-msg', 'Kết thúc phải sau Bắt đầu: chọn giờ muộn hơn.');
    $('#mwForm').onsubmit = async (e) => {
      e.preventDefault();
      const form = e.target, end = $('#mwEnd-txt');
      if (!uiFormValid(form)) return;
      if ($('#mwEnd').value <= $('#mwStart').value) { end.setCustomValidity('Kết thúc phải sau Bắt đầu: chọn giờ muộn hơn.'); end.focus(); end.reportValidity(); return; }
      const body = { title: $('#mwTitle').value.trim(), scope: scope.value, note: $('#mwNote').value.trim(),
        startsAt: uiIsoFromLocal($('#mwStart').value), endsAt: uiIsoFromLocal($('#mwEnd').value),
        scopeId: scope.value === 'system' ? Number($('#mwSys').value) : scope.value === 'ci' ? Number($('#mwCi').value) : null };
      const repeat = $('#mwRepeat').value, btn = form.querySelector('[type="submit"]');
      if (repeat) Object.assign(body, { repeat, until: $('#mwUntil').value });
      btn.disabled = true;
      try {
        if (repeat) {
          const plan = await api.sla.createWindow({ body: { ...body, dryRun: true } }), all = body.scope === 'all';
          const ok = await uiConfirm(`Tạo ${uiNumber(plan.count)} cửa sổ bảo trì "${body.title}".\nLần đầu: ${mwSpan(plan.occurrences[0])}\nLần cuối: ${mwSpan(plan.occurrences[plan.count - 1])}${all ? '\nPhạm vi Toàn bộ hạ tầng: mỗi lần sẽ tắt mọi cảnh báo trong khung giờ đó.' : ''}`,
            { okLabel: `Tạo ${uiNumber(plan.count)} cửa sổ`, danger: all });
          if (!ok) return;
        }
        const r = await api.sla.createWindow({ body });
        uiToast(repeat ? `Đã tạo ${uiNumber(r.count)} cửa sổ bảo trì ${body.title}.` : `Đã lưu cửa sổ bảo trì ${body.title}.`);
        renderMaintenanceView();
      } catch (err) { if (!uiFieldError(form, err)) uiSetStatus($('#mwMsg'), err.message, 'error'); }
      finally { btn.disabled = false; }
    };
  }
  mount.querySelectorAll('[data-mw-del]').forEach(b => {
    b.onclick = async () => {
      if (!(await uiConfirm('Xoá cửa sổ bảo trì này? Cảnh báo trong khung giờ đó sẽ được xử lý như bình thường ở vòng sau.', { okLabel: 'Xoá cửa sổ' }))) return;
      b.disabled = true;
      try { await api.sla.deleteWindow(b.dataset.mwDel); renderMaintenanceView(); }
      catch (err) { b.disabled = false; uiAlert(err.message); }
    };
  });
  mount.querySelectorAll('[data-mw-series]').forEach(b => {
    b.onclick = async () => {
      if (!(await uiConfirm('Xoá mọi lần chưa bắt đầu của chuỗi này? Lần đang diễn ra và đã qua được giữ lại.', { okLabel: 'Xoá các lần sắp tới' }))) return;
      b.disabled = true;
      try { const r = await api.sla.deleteWindow(b.dataset.mwSeries, { query: { series: 1 } }); uiToast(`Đã xoá ${uiNumber(r.count)} lần sắp tới.`); renderMaintenanceView(); }
      catch (err) { b.disabled = false; uiAlert(err.message); }
    };
  });
  refreshIcons();
}

const slaState = { month: '' };
async function renderSlaView() {
  const mount = $('#slaMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d;
  try { d = await api.sla.slaReport({ query: { month: slaState.month || undefined } }); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const rows = d.items.map(r => `<tr><td><b>${esc(r.code)}</b> ${esc(r.name)}</td><td>${esc(r.criticality ?? '—')}</td>
      <td class="num">${esc(uiNumber(r.availability, 3))}\u00a0%</td><td class="num">${esc(uiNumber(r.target, 2))}\u00a0%</td><td>${uiLevelPill(r.level)}</td>
      <td class="num">${esc(uiNumber(r.downtimeMinutes))}</td><td class="num">${esc(uiNumber(r.maintenanceMinutes))}</td></tr>`).join('');
  const now = new Date(Date.now() + 7 * 3600e3);
  const months = Array.from({ length: 12 }, (_, i) => { const t = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - i, 1)); return t.toISOString().slice(0, 7); });
  const loose = d.summary.outside, breach = d.summary.breach;
  const verdict = uiVerdict(!d.summary.systems ? 'info' : breach ? 'bad' : 'ok', `tháng ${d.month}`,
    !d.summary.systems ? 'Chưa có hệ thống nào để tính SLA.' : breach ? `${uiNumber(breach)} / ${uiNumber(d.summary.systems)} hệ thống dưới mục tiêu khả dụng.` : `Cả ${uiNumber(d.summary.systems)} hệ thống đạt mục tiêu khả dụng.`,
    loose ? [`${uiNumber(loose)} sự cố VƯỢT NGƯỠNG đang mở không thuộc hệ thống nào, nên không tính vào SLA.`] : [], 'Kết luận SLA',
    loose ? '<a class="inline-link" href="#/incidents?level=crit">Xem mọi sự cố VƯỢT NGƯỠNG đang mở</a>' : '');
  mount.innerHTML = `${d.ownerScope ? uiNote(d.ownerScope) : ''}${verdict}
    ${uiKpiStrip([{ label: 'Hệ thống', value: uiNumber(d.summary.systems), sub: `tháng ${d.month}` },
      { label: 'Dưới mục tiêu', value: uiNumber(d.summary.breach), sub: 'độ khả dụng < mục tiêu', status: d.summary.breach ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined }])}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">SLA hệ thống — tháng ${esc(d.month)} ${uiInfo(`Gián đoạn = sự cố VƯỢT NGƯỠNG trên VM của hệ thống hoặc host / máy chủ / datastore bên dưới, trừ cửa sổ bảo trì. Sự cố mức thấp hơn không trừ, nên một hệ thống có thể còn 100 % dù có sự cố khác. Mục tiêu theo mức quan trọng: ${Object.entries(d.targets).map(([k, v]) => `mức ${k} ${uiNumber(v)} %`).join(' · ')}.`, 'Cách tính SLA')}</div></div>
      <div class="panel-toolbar"><select id="slaMonth" aria-label="Tháng">${months.map(m => `<option value="${m}"${m === (slaState.month || months[0]) ? ' selected' : ''}>${m.slice(5)}/${m.slice(0, 4)}</option>`).join('')}</select>
        ${uiXlsxButton('data-sla-xlsx', d.items.length)}</div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="SLA hệ thống"><table class="data-table">
        <thead><tr><th>Hệ thống</th><th>Mức</th><th class="num">Khả dụng</th><th class="num">Mục tiêu</th><th>Trạng thái</th><th class="num">Gián đoạn (phút)</th><th class="num">Bảo trì (phút)</th></tr></thead>
        <tbody>${rows || uiEmptyRow(7, 'Chưa có hệ thống nào.')}</tbody></table></div></section>`;
  refreshIcons();
  const xl = mount.querySelector('[data-sla-xlsx]');
  xl.onclick = () => uiExportList({ btn: xl, filename: `ICO_SLA_he_thong_${d.month}`, title: 'SLA hệ thống',
    cols: [{ key: 'system', label: 'Hệ thống' }, { key: 'criticality', label: 'Mức' }, { key: 'availability', label: 'Khả dụng (%)' }, { key: 'target', label: 'Mục tiêu (%)' },
      { key: 'level', label: 'Trạng thái' }, { key: 'downtime', label: 'Gián đoạn (phút)', fmt: 'int' }, { key: 'maintenance', label: 'Bảo trì (phút)', fmt: 'int' }],
    rows: d.items.map(r => ({ system: `${r.code} ${r.name}`, criticality: r.criticality ?? '', availability: r.availability, target: r.target,
      level: uiLevelText(r.level), downtime: r.downtimeMinutes, maintenance: r.maintenanceMinutes })),
    notes: [['Tháng', d.month]] });
  $('#slaMonth').onchange = (e) => { slaState.month = e.target.value === months[0] ? '' : e.target.value; renderSlaView(); };
}

/* ---------- Trang chủ → KPI 12 tháng (#/home/kpi): kpi.py ---------- */
function kpiFmt(v, unit) {
  if (v == null) return '—';
  if (unit === 'đ') return uiMoney(v);
  return `${uiNumber(v)}${unit ? ' ' + unit : ''}`;
}

async function renderKpiView() {
  const mount = $('#kpiMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d;
  try { d = await api.sla.kpiHistory(); } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const mlabel = (m) => `${m.slice(5)}/${m.slice(2, 4)}`;
  const trend = (vals, better) => {
    const xs = vals.filter(v => v != null);
    if (xs.length < 2) return '';
    const up = xs[xs.length - 1] > xs[0], same = xs[xs.length - 1] === xs[0];
    return same ? uiTag('không đổi') : uiTag(`${up ? '↗ tăng' : '↘ giảm'}, ${up === better ? 'tốt lên' : 'xấu đi'}`);
  };
  const rows = [
    ...Object.entries(d.labels).map(([k, l]) => ({ label: l.label, unit: l.unit, vals: d.series[k], now: d.current[k], better: l.higherIsBetter })),
    { label: '% hệ thống đạt SLA', unit: '%', vals: d.slaOnTargetPct, now: d.slaOnTargetPct[d.slaOnTargetPct.length - 1], better: true },
    { label: 'Thay đổi có sự cố sau (24 giờ)', unit: '%', vals: d.changeFailPct, now: d.changeFailPct[d.changeFailPct.length - 1], better: false },
    { label: 'Số sự cố', unit: '', vals: d.incidents, now: d.incidents[d.incidents.length - 1], better: false },
    { label: 'Thời gian nhận việc (phút)', info: 'MTTA: trung bình từ lúc sự cố mở đến lúc có người nhận.', unit: '', vals: d.mttaMin, now: d.mttaMin[d.mttaMin.length - 1], better: false },
    { label: 'Thời gian xử lý (phút)', info: 'MTTR: trung bình từ lúc sự cố mở đến lúc đóng.', unit: '', vals: d.mttrMin, now: d.mttrMin[d.mttrMin.length - 1], better: false },
  ];
  const have = Math.max(0, ...Object.values(d.series).map(v => v.filter(x => x != null).length));    // months with a recorded KPI (SLA / incident rows are rebuilt from the incident store)
  const name = (r) => `${esc(r.label)}${r.info ? uiInfo(r.info, r.label) : ''}`;
  const body = have <= 1 ? `${uiNote(`Cần ít nhất 2 tháng dữ liệu để xem xu hướng; hiện có ${have}. Chỉ số được ghi mỗi ngày một lần từ khi bật tính năng.`)}
    <div class="table-scroll"><table class="data-table"><thead><tr><th>Chỉ số</th><th class="num">Hiện tại</th></tr></thead>
      <tbody>${rows.map(r => `<tr><td>${name(r)}</td><td class="num"><b>${esc(kpiFmt(r.now, r.unit))}</b></td></tr>`).join('')}</tbody></table></div>` : `<div class="table-scroll" role="region" tabindex="0" aria-label="KPI 12 tháng"><table class="data-table kpi-table">
      <thead><tr><th>Chỉ số</th><th class="num">Hiện tại</th><th>Xu hướng</th>${d.months.map(m => `<th class="num">${esc(mlabel(m))}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(r => `<tr><td>${name(r)}</td><td class="num"><b>${esc(kpiFmt(r.now, r.unit))}</b></td><td>${uiSpark(r.vals, { label: r.label, unit: r.unit })} ${trend(r.vals, r.better)}</td>
        ${r.vals.map(v => `<td class="num">${esc(kpiFmt(v, r.unit))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  mount.innerHTML = `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">KPI hạ tầng 12 tháng</div>
      <p class="panel-sub">Mỗi tỷ lệ là số của chính tính năng đó (Backup, Hệ thống & Owner, Sophos, Đối soát, Sự cố, SLA, Thu hồi), ghi mỗi ngày một lần; cột tháng là giá trị ghi cuối tháng.</p></div></div>
    ${body}
    <p class="muted-sub">Tỷ lệ bắt đầu có lịch sử từ ngày bật tính năng này; MTTA / MTTR / SLA tính lại từ kho sự cố (giữ 13 tháng).</p></section>`;
}
