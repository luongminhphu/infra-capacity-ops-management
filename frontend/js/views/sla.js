/* =========================================================
   Sự cố & thay đổi → Cửa sổ bảo trì (#/incidents/maintenance) + SLA hệ thống (#/incidents/sla).
   Số liệu từ maintenance, sla (events/sla.py) — SLA cũng hiện trong Hồ sơ hệ thống.
   ========================================================= */
const MW_SCOPE = { all: 'Toàn bộ hạ tầng', system: 'Một hệ thống', ci: 'Một đối tượng (host, máy chủ, datastore…)' };
const MW_STATE = { active: 'Đang bảo trì', planned: 'Sắp tới', done: 'Đã xong' };

async function renderMaintenanceView() {
  const mount = $('#maintMount');
  if (!mount) return;
  mount.innerHTML = uiLoading();
  let d, systems = [];
  try {
    d = await api.sla.listWindows();
    if (d.canManage) systems = (await api.owners.listSystems({ query: { limit: 500 } })).items;
  } catch (err) { mount.innerHTML = uiError(err.message); return; }
  const rows = d.items.map(w => `<tr><td><b>${esc(w.title)}</b>${w.note ? `<span class="muted-sub">${esc(w.note)}</span>` : ''}</td>
      <td>${esc(MW_SCOPE[w.scope])}${w.scopeName ? `<span class="muted-sub">${esc(w.scopeName)}</span>` : ''}</td>
      <td>${esc(uiDateTime(w.startsAt, 'short'))} → ${esc(uiDateTime(w.endsAt, 'short'))}</td>
      <td>${uiTag(MW_STATE[w.state])}</td><td>${esc(w.createdBy || '')}</td>
      ${d.canManage ? `<td><button class="btn btn-ghost btn-sm" type="button" data-mw-del="${esc(w.id)}">Xoá</button></td>` : ''}</tr>`).join('');
  const local = (offsetH) => uiLocalInput(new Date(Date.now() + offsetH * 3600e3).toISOString());
  mount.innerHTML = `${d.canManage ? `<section class="panel"><div class="panel-title" role="heading" aria-level="2">Khai cửa sổ bảo trì</div>
      <p class="panel-sub">Trong khung giờ này, cảnh báo của đối tượng trong phạm vi được giữ nguyên (không gửi mới, không báo “Đã hết”); sự cố vẫn ghi lại nhưng không tính vào SLA.</p>
      <form class="mw-form" id="mwForm">
        <label class="field"><span>Tên</span><input id="mwTitle" maxlength="255" required placeholder="Nâng firmware cụm PROD-A"></label>
        <label class="field"><span>Phạm vi</span><select id="mwScope">${Object.entries(MW_SCOPE).map(([k, t]) => `<option value="${k}"${k === 'system' ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
        <label class="field" id="mwSysF"><span>Hệ thống</span><select id="mwSys">${systems.map(s => `<option value="${esc(s.id)}">${esc(s.code)} — ${esc(s.name)}</option>`).join('')}</select></label>
        <label class="field hidden" id="mwCiF"><span>Mã CI</span><input id="mwCi" type="number" min="1" placeholder="số ở địa chỉ thẻ đối tượng"></label>
        <label class="field"><span>Bắt đầu</span><input id="mwStart" type="datetime-local" required value="${local(1)}"></label>
        <label class="field"><span>Kết thúc</span><input id="mwEnd" type="datetime-local" required value="${local(3)}"></label>
        <label class="field mw-note"><span>Ghi chú</span><input id="mwNote" maxlength="500"></label>
        <button class="btn btn-primary btn-sm" type="submit">Lưu</button>
      </form><p class="src-result" id="mwMsg" role="status"></p></section>` : ''}
    <section class="panel"><div class="panel-title" role="heading" aria-level="2">Cửa sổ bảo trì (60 ngày qua và sắp tới)</div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="Cửa sổ bảo trì"><table class="data-table">
        <thead><tr><th>Tên</th><th>Phạm vi</th><th>Thời gian</th><th>Trạng thái</th><th>Người khai</th>${d.canManage ? '<th></th>' : ''}</tr></thead>
        <tbody>${rows || uiEmptyRow(d.canManage ? 6 : 5, 'Chưa có cửa sổ bảo trì nào.')}</tbody></table></div></section>`;
  const scope = $('#mwScope');
  if (scope) {
    scope.onchange = () => { $('#mwSysF').classList.toggle('hidden', scope.value !== 'system'); $('#mwCiF').classList.toggle('hidden', scope.value !== 'ci'); };
    $('#mwForm').onsubmit = async (e) => {
      e.preventDefault();
      const body = { title: $('#mwTitle').value.trim(), scope: scope.value, note: $('#mwNote').value.trim(),
        startsAt: uiIsoFromLocal($('#mwStart').value), endsAt: uiIsoFromLocal($('#mwEnd').value),
        scopeId: scope.value === 'system' ? Number($('#mwSys').value) : scope.value === 'ci' ? Number($('#mwCi').value) : null };
      try { await api.sla.createWindow({ body }); renderMaintenanceView(); }
      catch (err) { uiSetStatus($('#mwMsg'), err.message, 'error'); }
    };
  }
  mount.querySelectorAll('[data-mw-del]').forEach(b => {
    b.onclick = async () => {
      if (!(await uiConfirm('Xoá cửa sổ bảo trì này? Cảnh báo trong khung giờ đó sẽ được xử lý như bình thường ở vòng sau.'))) return;
      try { await api.sla.deleteWindow(b.dataset.mwDel); renderMaintenanceView(); }
      catch (err) { uiAlert(err.message); }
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
      <td class="num">${esc(uiNumber(r.availability))} %</td><td class="num">${esc(uiNumber(r.target))} %</td><td>${uiLevelPill(r.level)}</td>
      <td class="num">${esc(uiNumber(r.downtimeMinutes))}</td><td class="num">${esc(uiNumber(r.maintenanceMinutes))}</td></tr>`).join('');
  const now = new Date(Date.now() + 7 * 3600e3);
  const months = Array.from({ length: 12 }, (_, i) => { const t = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - i, 1)); return t.toISOString().slice(0, 7); });
  mount.innerHTML = `${d.ownerScope ? uiNote(d.ownerScope) : ''}
    ${uiKpiStrip([{ label: 'Hệ thống', value: uiNumber(d.summary.systems), sub: `tháng ${d.month}` },
      { label: 'Dưới mục tiêu', value: uiNumber(d.summary.breach), sub: 'độ khả dụng < mục tiêu', status: d.summary.breach ? { cls: 'bad', text: 'CẢNH BÁO' } : undefined }])}
    <section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">SLA hệ thống — tháng ${esc(d.month)}</div>
      <p class="panel-sub">Gián đoạn = sự cố VƯỢT NGƯỠNG trên VM của hệ thống hoặc host / máy chủ / datastore bên dưới, trừ cửa sổ bảo trì.
        SLA chỉ trừ thời gian sự cố VƯỢT NGƯỠNG ngoài cửa sổ bảo trì; sự cố mức thấp hơn không trừ, nên một hệ thống có thể còn 100 % dù có sự cố khác.
        Mục tiêu theo mức quan trọng: ${Object.entries(d.targets).map(([k, v]) => `mức ${k} ${uiNumber(v)} %`).join(' · ')}.</p></div>
      <div class="panel-toolbar"><select id="slaMonth" aria-label="Tháng">${months.map(m => `<option value="${m}"${m === (slaState.month || months[0]) ? ' selected' : ''}>${m.slice(5)}/${m.slice(0, 4)}</option>`).join('')}</select>
        ${uiXlsxButton(`data-sla-xlsx${d.items.length ? '' : ' disabled'}`)}</div></div>
      <div class="table-scroll" role="region" tabindex="0" aria-label="SLA hệ thống"><table class="data-table">
        <thead><tr><th>Hệ thống</th><th>Mức</th><th class="num">Khả dụng</th><th class="num">Mục tiêu</th><th>Trạng thái</th><th class="num">Gián đoạn (phút)</th><th class="num">Bảo trì (phút)</th></tr></thead>
        <tbody>${rows || uiEmptyRow(7, 'Chưa có hệ thống nào.')}</tbody></table></div></section>`;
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
    { label: 'Thay đổi gây sự cố (24 giờ)', unit: '%', vals: d.changeFailPct, now: d.changeFailPct[d.changeFailPct.length - 1], better: false },
    { label: 'Số sự cố', unit: '', vals: d.incidents, now: d.incidents[d.incidents.length - 1], better: false },
    { label: 'MTTA (phút)', unit: '', vals: d.mttaMin, now: d.mttaMin[d.mttaMin.length - 1], better: false },
    { label: 'MTTR (phút)', unit: '', vals: d.mttrMin, now: d.mttrMin[d.mttrMin.length - 1], better: false },
  ];
  const have = Math.max(0, ...Object.values(d.series).map(v => v.filter(x => x != null).length));    // months with a recorded KPI (SLA / incident rows are rebuilt from the incident store)
  const body = have <= 1 ? uiNote(`Cần ít nhất 2 tháng dữ liệu để xem xu hướng; hiện có ${have}. Chỉ số được ghi mỗi ngày một lần từ khi bật tính năng.`) : `<div class="table-scroll" role="region" tabindex="0" aria-label="KPI 12 tháng"><table class="data-table kpi-table">
      <thead><tr><th>Chỉ số</th><th class="num">Hiện tại</th><th>Xu hướng</th>${d.months.map(m => `<th class="num">${esc(mlabel(m))}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(r => `<tr><td>${esc(r.label)}</td><td class="num"><b>${esc(kpiFmt(r.now, r.unit))}</b></td><td>${uiSpark(r.vals, { label: r.label, unit: r.unit })} ${trend(r.vals, r.better)}</td>
        ${r.vals.map(v => `<td class="num">${esc(kpiFmt(v, r.unit))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  mount.innerHTML = `<section class="panel"><div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">KPI hạ tầng 12 tháng</div>
      <p class="panel-sub">Mỗi tỷ lệ là số của chính tính năng đó (Backup, Hệ thống & Owner, Sophos, Đối soát, Sự cố, SLA, Thu hồi), ghi mỗi ngày một lần; cột tháng là giá trị ghi cuối tháng.</p></div></div>
    ${body}
    <p class="muted-sub">Tỷ lệ bắt đầu có lịch sử từ ngày bật tính năng này; MTTA / MTTR / SLA tính lại từ kho sự cố (giữ 13 tháng).</p></section>`;
}
