/* Kho báo cáo (PDF đã lưu): moved out of ai_assist.js (audit FE-35). */

/* ---------------------------------------------------------------- Kho báo cáo */


/* The query string of the export ("view=executive&vcenter=all&months=12") in words; unknown names are kept. */
const ARCH_PARAM = { view: 'Mẫu', vcenter: 'vCenter', clusters: 'Cluster', hosts: 'Host', types: 'Loại phát hiện', months: 'Xu hướng (tháng)',
  storage: 'Tiêu chí Storage', server: 'Máy chủ backup', days: 'Số ngày', appendix: 'Phụ lục', ai: 'Nhận định AI', policy: 'Policy',
  period: 'Kỳ', month: 'Tháng', year: 'Năm', level: 'Mức', status: 'Trạng thái', horizon: 'Tầm nhìn (tháng)', growth: 'Tăng trưởng %/quý', target: 'Đích %' };
const ARCH_VALUE = { view: { executive: 'Vận hành', technical: 'Kỹ thuật', planning: 'Quy hoạch' }, storage: { 1: 'có', 0: 'không' },
  ai: { 1: 'có' }, appendix: { true: 'có', false: 'không' }, level: { warn: 'THEO DÕI', bad: 'CẢNH BÁO', crit: 'VƯỢT NGƯỠNG' } };
const archParams = (qs) => [...new URLSearchParams(qs || '')].map(([k, v]) =>
  `${ARCH_PARAM[k] || k}: ${(ARCH_VALUE[k] || {})[v] || (v === 'all' ? 'tất cả' : v)}`).join(' · ');

async function renderArchiveView() {
  const mount = $('#archiveMount');
  if (!mount) return;
  const q = uiHashParams();      // filters live in the URL: ?kind= ?mine=1
  const archState = { kind: q.get('kind') || '', mine: q.get('mine') === '1' };
  if (!mount.childElementCount) mount.innerHTML = uiLoading();
  let d;
  try { d = await api.reportArchive.listArchive({ query: { kind: archState.kind || undefined, mine: archState.mine ? 'true' : 'false' } }); }
  catch (err) { mount.innerHTML = `${uiError(err.message)}`; return; }
  mount.innerHTML = `<section class="table-card">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Kho báo cáo</div>
      <p class="panel-sub">Bản PDF đúng như lúc xuất. Bật “Lưu vào Kho báo cáo” ở <a href="#/docs">Trung tâm báo cáo</a> để mỗi lần xuất được lưu một bản. Mỗi người giữ tối đa ${esc(d.maxPerUser)} bản, ${esc(d.retentionDays)} ngày.</p></div>
      <div class="panel-toolbar"><select id="archKind" aria-label="Loại báo cáo"><option value="">Mọi loại</option>${Object.entries(d.kinds).map(([k, l]) => `<option value="${esc(k)}"${archState.kind === k ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>
        <label class="finding-filter-item"><input type="checkbox" id="archMine" ${archState.mine ? 'checked' : ''}><span>Chỉ của tôi</span></label></div></div>
    ${d.items.length ? `<div class="table-scroll"><table class="data-table table-stack" data-ui-sort><thead><tr><th>Lúc</th><th>Loại</th><th>Báo cáo</th><th data-nosort>Tham số</th><th>Người xuất</th><th class="num">Dung lượng</th><th data-nosort></th></tr></thead><tbody>
    ${d.items.map(x => `<tr><td data-v="${esc(x.createdAt)}">${esc(spTimeSafe(x.createdAt))}</td><td data-label="Loại">${esc(x.kindLabel)}</td>
      <td class="wrap" data-label="Báo cáo"><a href="${esc(api.reportArchive.download.url(x.id))}" download>${esc(x.filename)}</a></td>
      <td class="wrap" data-label="Tham số"><span class="muted-sub">${esc(archParams(x.params)) || '—'}</span></td><td data-label="Người xuất">${esc(x.createdBy)}</td><td class="num" data-label="Dung lượng" data-v="${Number(x.sizeBytes) || 0}">${esc(uiBytes(x.sizeBytes))}</td>
      <td class="stack-actions">${x.createdBy === (currentUser && currentUser.username) || (currentUser && currentUser.isAdmin) ? `<button class="btn btn-ghost btn-sm btn-danger" type="button" data-arch-del="${esc(x.id)}" aria-label="Xoá ${esc(x.filename)}"><i data-lucide="trash-2"></i></button>` : ''}</td></tr>`).join('')}
    </tbody></table></div>` : uiEmpty(archState.kind || archState.mine ? 'Không có báo cáo nào khớp bộ lọc.' : reportArchiveOn() ? 'Chưa có báo cáo nào trong kho. Xuất một PDF ở Trung tâm báo cáo để lưu bản đầu tiên.' : 'Chưa có báo cáo nào trong kho vì “Lưu vào Kho báo cáo” đang tắt.',
      archState.kind || archState.mine ? '<button class="btn btn-secondary btn-sm" type="button" id="archClear">Bỏ lọc</button>' : '<a class="btn btn-secondary btn-sm" href="#/docs">Mở Trung tâm báo cáo</a>')}</section>`;
  refreshIcons();
  if ($('#archClear')) $('#archClear').onclick = () => { uiSetHashParams({ kind: '', mine: '' }); renderArchiveView(); };
  $('#archKind').onchange = (e) => { uiSetHashParams({ kind: e.target.value }); renderArchiveView(); };
  $('#archMine').onchange = (e) => { uiSetHashParams({ mine: e.target.checked ? '1' : '' }); renderArchiveView(); };
  mount.querySelectorAll('[data-arch-del]').forEach(b => { b.onclick = async () => {
    const name = d.items.find(x => String(x.id) === b.dataset.archDel).filename;
    if (!(await uiConfirm(`Xoá “${name}” khỏi Kho báo cáo? Không khôi phục được, muốn có lại thì xuất bản mới.`, { okLabel: 'Xoá bản báo cáo' }))) return;
    const del = async () => {
      try { await api.reportArchive.delete(b.dataset.archDel); await renderArchiveView(); $('#archKind')?.focus({ preventScroll: true }); }
      catch (err) { await uiFail(`Chưa xoá được “${name}”`, err, del); }
    };
    await del();
  }; });
}
