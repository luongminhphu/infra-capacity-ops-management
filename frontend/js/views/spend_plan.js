/* =========================================================
   Ngân sách & chi phí → Kế hoạch năm sau (docs/design/spend-budget-plan.md).
   The backend (spend/budget_plan.py) suggests the lines, computes every amount, total,
   ceiling cut line and plan-vs-actual; this file renders and sends edits. Shares
   spState / spDialog / helpers with spend.js. Roles are re-checked by the API.
   ========================================================= */

const bpState = { list: null, planId: null, plan: null, line: null, error: null, bound: false, group: 'all', view: 'lines', dossier: null, dossierMsg: '', docxKind: 'A', deep: false };
const BP_STATUS = { draft: ['na', 'Nháp'], submitted: ['warn', 'Chờ duyệt'], approved: ['ok', 'Đã duyệt'], superseded: ['na', 'Đã thay thế'] };
const BP_SOURCE = { renewal: 'Gia hạn', committed: 'Đã ghi nhận', capex: 'Dự án Capex', replace: 'Thay thế thiết bị', extend: 'Dùng tiếp thiết bị', warranty: 'Bảo hành Dell', capacity: 'Mở rộng ảo hoá', license: 'License host mới', lifecycle: 'Hết hỗ trợ ESXi / vCenter', new: 'Mới đề xuất', fad: 'FAD' };
/* Draft / replaced are workflow states, not health levels: a neutral tag (MASTER §3). */
const bpStatusTag = (status, fallback) => { const [tone, label] = BP_STATUS[status] || ['na', fallback]; return spStatus(tone, label); };
const BP_DEVICE = (l) => l.source === 'replace' || l.source === 'extend' || l.source === 'warranty' || l.source === 'lifecycle';   /* priced in the plan */
const bpNoPrice = (l) => BP_DEVICE(l) && !l.amountNet;
const BP_DC_DEVICE = (l) => l.source === 'replace' || l.source === 'extend';                          /* DC asset decision */
const BP_USER = (l) => l.userLine;                                                      /* lines the user (or the FAD file) typed: editable like a new proposal */
const BP_PRIORITY = { must: 'Bắt buộc', should: 'Nên có', could: 'Tuỳ chọn' };

async function bpLoad() {
  try {
    bpState.list = await api.spendPlans.listPlans();
    const items = bpState.list.items;
    if (!bpState.planId || !items.some(p => p.id === bpState.planId)) {
      // Default: the newest plan of next year, else the newest plan.
      const next = items.find(p => p.fiscalYear === bpState.list.nextFiscalYear);
      bpState.planId = (next || items[0] || {}).id || null;
    }
    bpState.plan = bpState.planId ? await api.spendPlans.getPlan(bpState.planId) : null;
    bpState.error = null;
  } catch (err) { bpState.error = err.message; }
}

async function renderPlanPage() {
  const ln = uiHashParams().get('line');      // a shared link opens that line (phones: the sheet)
  if (ln) { bpState.line = Number(ln); bpState.deep = true; }
  bpState.hold = null;
  await bpLoad();
  bpRender();
  bpBind();
}

const bpPct = (v) => (v === null || v === undefined) ? '—' : `${v > 0 ? '+' : ''}${uiNumber(v, 1)}\u00a0%`;

/* Warnings of one line: the pills of the detail and the level glyph of the list row. */
/* Included device / user lines without a price count as 0 đ, so every total says it leaves them out. */
const bpUnpriced = (lines) => lines.filter(l => BP_DEVICE(l) && !l.amountNet && l.included && !l.appliedCode);
function bpLineFlags(l, cut) {
  const noPrice = BP_DEVICE(l) && !l.amountNet && l.included && !l.appliedCode;
  const flags = [l.stale && ['warn', 'Nguồn đã thay đổi'], cut.has(l.id) && ['crit', 'Vượt trần'],
    noPrice && ['warn', 'Chưa có giá dự toán']].filter(Boolean);
  const pills = [...flags.map(([t, w]) => spPill(t, w)), l.appliedCode ? `${spPill('ok', 'Đã tạo')} ${spRefLink(l.appliedCode)}` : ''].filter(Boolean).join(' ');
  // a line with no warning has no health verdict (na), not AN TOÀN; the first warning's words go on the row
  const level = !l.included || !flags.length ? 'na' : cut.has(l.id) ? 'crit' : 'warn';
  return { pills, level, first: flags.length ? flags[0][1] : '' };
}

function bpRender() {
  const mount = $('#spendMount');
  if (bpState.error) { mount.innerHTML = `<section class="panel">${uiNote(bpState.error, 'crit')}</section>`; return; }
  const list = bpState.list, p = bpState.plan;
  const nextY = list.nextFiscalYear;
  const hasOpenNext = list.items.some(x => x.fiscalYear === nextY && x.status !== 'superseded');   // approved: use “Sửa đổi”
  const newBtn = spCan('editor') && !hasOpenNext
    ? `<button class="btn btn-primary btn-sm" type="button" data-bp-create="${esc(nextY)}"><i data-lucide="plus"></i>Lập kế hoạch FY ${esc(nextY)}</button>` : '';
  const picker = list.items.length ? `<select data-bp-pick aria-label="Kế hoạch">${list.items.map(x =>
    uiOption(x.id, `Kế hoạch FY ${x.fiscalYear} · v${x.version} · ${x.statusLabel}`, bpState.planId)).join('')}</select>` : '';
  if (!p) {
    mount.innerHTML = `<section class="panel">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Ngân sách năm sau</div>
        <p class="panel-sub">Hệ thống tự gợi ý từ dữ liệu đang có: Opex sẽ đến kỳ gia hạn (cộng % tăng giá), Opex đã ghi nhận cho năm sau, dự án Capex của năm sau. Bạn thêm đề xuất mới, đặt mức ưu tiên, trần ngân sách rồi gửi duyệt. Sau khi duyệt, kế hoạch là thước đo để theo dõi thực hiện trong năm.</p></div>
        <div class="panel-toolbar">${newBtn}</div></div>
      ${uiEmpty(spCan('editor') ? `Chưa có kế hoạch. Bước 1: bấm “Lập kế hoạch FY ${nextY}”. Bước 2: thêm đề xuất, đặt ưu tiên và trần ngân sách. Bước 3: gửi duyệt.` : 'Chưa có kế hoạch nào. Quyền lập kế hoạch do quản trị viên cấp.',
        '<button class="btn btn-ghost btn-sm" type="button" data-open-guide>Hướng dẫn</button>')}
    </section>`;
    refreshIcons();
    return;
  }
  const s = p.summary, can = p.can, cut = new Set(s.cutLineIds || []), act = p.actuals;
  const lines = p.lines.filter(l => bpState.group === 'all' || l.source === bpState.group);
  const editable = can.edit;
  const emptyPlan = !s.total;
  // One primary action by state; the rest sit in "Khác"; Xoá stays apart (it asks for confirmation).
  const submitOff = emptyPlan ? ' disabled title="Thêm ít nhất một đề xuất trước khi gửi duyệt"' : '';
  const items = [
    ['add', editable, 'data-bp-add', 'Thêm đề xuất', ''],
    ['submit', can.submit, 'data-bp-act="submit"', 'Gửi duyệt', submitOff],
    ['approve', can.approve, 'data-bp-act="approve"', 'Duyệt kế hoạch', ''],
    ['apply', can.apply, 'data-bp-act="apply"', 'Tạo Opex / Capex từ đề xuất mới', ''],
    ['revise', can.revise, 'data-bp-act="revise"', 'Sửa đổi (bản mới)', ''],
    ['refresh', editable, 'data-bp-act="refresh"', 'Làm mới gợi ý', ''],
    ['fad', editable, 'data-bp-fad', 'Nhập file ngân sách FAD (AOP)', ''],
    ['return', can.return, 'data-bp-act="return"', 'Trả lại', ''],
    ['export', true, 'data-bp-export', 'Xuất Excel', ''],
  ].filter(x => x[1]);
  const primary = (emptyPlan && editable ? items.find(x => x[0] === 'add') : items.find(x => ['submit', 'approve', 'apply', 'revise'].includes(x[0]))) || null;
  const rest = items.filter(x => x !== primary), phone = uiPhone();
  const actions = [
    primary ? `<button class="btn btn-primary btn-sm" type="button" ${primary[2]}${primary[4]}>${primary[3]}</button>` : '',
    uiMoreMenu([...rest.map(x => ({ attr: x[2] + x[4], label: x[3] })), phone && editable && { attr: 'data-bp-act="delete"', label: 'Xoá bản nháp', danger: true }]),
    editable && !phone ? '<button class="btn btn-ghost btn-sm btn-danger bp-delete" type="button" data-bp-act="delete">Xoá bản nháp</button>' : '',
  ].join('');
  const maxQ = Math.max(1, ...s.byQuarter);
  const quarters = s.byQuarter.map((v, i) => `<div class="sr-year"><div class="sr-year-label">Q${i + 1}</div>
      <div class="sr-year-bars"><span class="sr-seg sr-opex" style="width:${(v * 100 / maxQ).toFixed(2)}%"></span></div>
      <div class="sr-year-val num">${spMoney(v)}</div></div>`).join('');
  const cats = s.byCategory.map(c => `<tr><td class="wrap">${esc(c.category)}</td><td class="num">${spMoney(c.baseline)}</td>
      <td class="num">${spMoney(c.plan)}</td><td class="num ${c.delta > 0 ? 'tone-warn' : ''}">${bpPct(c.deltaPct)}</td></tr>`).join('');
  const groups = uiViews('data-bp-group', bpState.group, [['all', 'Tất cả'], ...Object.entries(BP_SOURCE)].flatMap(([k, t]) => {
    const n = k === 'all' ? p.lines.length : p.lines.filter(l => l.source === k).length;
    return !n && k !== bpState.group ? [] : [[k, `${esc(t)} (${n})`]];   // a view with no lines filters nothing
  }), 'Lọc theo nguồn');
  // worst first (over the ceiling, then warned), then in the plan, then the bigger amount: a wide screen opens the first row
  const flagged = lines.map(l => ({ l, ...bpLineFlags(l, cut) })).sort((x, y) => uiLevelCmp(x.level, y.level) || y.l.included - x.l.included || y.l.amountGross - x.l.amountGross);
  // after a FAD AOP import the rows sit under the file's headings, in file order (sort is stable: worst first within a heading)
  const byFad = bpState.byFad = p.lines.some(l => l.fadGroup);
  if (byFad) flagged.sort((x, y) => (x.l.fadOrder ?? Infinity) - (y.l.fadOrder ?? Infinity));
  if (bpState.hold) {      // a line just ticked off / on stays where it was until the page is opened again
    const at = (x) => { const i = bpState.hold.indexOf(x.l.id); return i < 0 ? Infinity : i; };
    flagged.sort((x, y) => at(x) - at(y));
  }
  bpState.shown = flagged;       // the rows the export button takes, in screen order
  const anyLv = flagged.some(x => x.level !== 'na');      // no warning anywhere: no level column at all
  const row = ({ l, level, first }) => `<li class="hm-row has-pick${l.included ? '' : ' bp-out'}" role="option" id="bp-opt-${esc(l.id)}" data-bp-line="${esc(l.id)}" aria-selected="${l.id === bpState.line}">
      ${anyLv ? `<span class="hm-lv lv-${level}" aria-hidden="true"></span>` : ''}${editable ? `<input type="checkbox" class="hm-pick" data-bp-inc="${esc(l.id)}" ${l.included ? 'checked' : ''} aria-label="Đưa vào kế hoạch: ${esc(l.title)}">` : `<span aria-hidden="true">${l.included ? '✓' : '—'}</span>`}
      <span class="hm-t">${esc(l.title)}</span>
      <span class="hm-r"><b>${bpNoPrice(l) ? 'Chưa có giá' : spMoney(l.amountGross)}</b>${esc(l.included ? first || BP_PRIORITY[l.priority] : 'Ngoài kế hoạch')}</span>
      <span class="hm-m">${esc([BP_SOURCE[l.source], l.startDate ? spDate(l.startDate) : ''].filter(Boolean).join(' · '))}${l.l8Code ? ` ${uiTag('L8', `Mã L8: ${l.l8Code}`)}` : ''}</span>${
        editable && l.included && !l.appliedCode && bpNoPrice(l) ? `<label class="bp-inline"><span>Giá trước VAT (đ)</span><input type="number" data-money data-bp-price="${esc(l.id)}" min="1" step="1" placeholder="Enter để lưu" aria-label="Giá dự toán trước VAT — ${esc(l.title)}"></label>` : ''}</li>`;
  const heads = byFad ? [...new Set(flagged.map(x => x.l.fadOrder ?? ''))] : [''];   // by place, not name: same screen order as `flagged`
  const rows = heads.map(o => {
    const items = flagged.filter(x => (x.l.fadOrder ?? '') === o);
    const g = items[0].l.fadGroup;
    if (heads.length === 1 && !g) return items.map(row).join('');      // nothing under a heading here: plain list
    const warn = items.filter(x => x.level !== 'na').length;
    const sum = items.reduce((t, x) => t + (x.l.included ? Number(x.l.amountGross) || 0 : 0), 0);
    return `<li class="hm-group" role="presentation"><span>${esc(g || 'Chưa thuộc đề mục FAD')}${warn ? ` · ${esc(warn)} cần xem` : ''}</span><span class="num">${spMoney(sum)}</span></li>${items.map(row).join('')}`;
  }).join('');
  const capTone = s.overCap ? 'tone-crit' : 'tone-ok';
  const unpricedLines = bpUnpriced(p.lines), without = unpricedLines.length ? `, chưa gồm ${unpricedLines.length} dòng chưa có giá` : '';
  const verdict = uiVerdict(s.overCap ? 'crit' : s.staleCount || flagged.some(x => x.level !== 'na') ? 'warn' : 'ok',
    `${s.count} dòng · Opex ${spMoney(s.byKind.opex)} · Capex ${spMoney(s.byKind.capex)}`,
    `Kế hoạch FY ${p.fiscalYear}: tổng ${spMoney(s.total)} sau VAT${without}.`,
    [`So với FY ${s.baseline.fiscalYear}: ${s.deltaText}.`, ...(s.overCap ? [`Vượt trần ${spMoney(s.overCap)}: ${s.cutLineIds.length} dòng nằm dưới đường cắt (theo ưu tiên).`] : []),
      ...(s.staleCount ? [`${s.staleCount} dòng có nguồn đã thay đổi (Opex đã gia hạn / ngừng, dự án bị xoá, số tay mà phần năm của khoản đã đổi) — kiểm tra rồi sửa, bỏ khỏi kế hoạch hoặc xoá.`] : [])], 'Kết luận kế hoạch năm sau',
    unpricedLines.length ? `<button class="btn btn-secondary btn-sm" type="button" data-bp-unpriced="${esc(unpricedLines[0].id)}">Xem dòng chưa có giá</button>` : '');
  const unplanned = act && act.unplanned.length ? `<section class="table-card">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">Phát sinh ngoài kế hoạch</div>
        <p class="panel-sub">Opex / Capex của FY ${esc(p.fiscalYear)} không thuộc dòng nào của kế hoạch — tổng ${spMoney(act.unplannedTotal)}.</p></div></div>
      <div class="table-scroll"><table class="data-table"><thead><tr><th>Mã</th><th>Nội dung</th><th class="num">Sau VAT</th></tr></thead>
      <tbody>${act.unplanned.map(u => `<tr><td>${spRefLink(u.code)}</td><td class="wrap">${esc(u.title)}</td><td class="num">${spMoney(u.amountGross)}</td></tr>`).join('')}</tbody></table></div></section>` : '';
  mount.innerHTML = `${verdict}
    <section class="panel">
      <div class="panel-head">
        <div><div class="panel-title" role="heading" aria-level="2">${esc(p.name)} ${bpStatusTag(p.status, p.statusLabel)}</div>
        </div>
        <div class="panel-toolbar">${phone ? '' : picker}${newBtn}${actions}</div>
      </div>
      ${phone ? uiPhoneFold(picker, { label: 'Phiên bản khác' }) : ''}
      ${editable ? '' : '<p class="muted-sub">Kế hoạch đã gửi duyệt hoặc bạn không có quyền sửa: các ô chỉ để xem.</p>'}
      <details class="chart-table"><summary>Thông số kế hoạch và hướng dẫn thao tác</summary>
      <p class="panel-sub">FY ${esc(p.fiscalYear)} (${spDate(p.fiscalRange[0])} – ${spDate(p.fiscalRange[1])}) · bản v${esc(p.version)} · lập bởi ${esc(p.createdBy)}${p.approvedBy ? ` · duyệt bởi ${esc(p.approvedBy)} ${esc(spTimeSafe(p.approvedAt))}` : ''}</p>
      <div class="form-grid-aligned bp-head">
        <label class="field"><span data-tip="Cộng thêm vào giá các khoản Opex đến kỳ gia hạn trong năm kế hoạch (trước VAT).">% tăng giá gia hạn</span><input type="number" min="0" max="100" step="0.5" data-bp-set="upliftPct" value="${esc(p.upliftPct)}" ${editable ? '' : 'disabled'}></label>
        <label class="field"><span data-tip="Mức tối đa của cả kế hoạch. Vượt trần thì các dòng ưu tiên thấp nằm dưới đường cắt.">Trần ngân sách sau VAT (đ)</span><input type="number" data-money min="0" step="1" data-bp-set="budgetCap" value="${esc(p.budgetCap ?? '')}" placeholder="Không đặt" ${editable ? '' : 'disabled'}></label>
        <label class="field sp-span2"><span>Ghi chú / giả định</span><input type="text" maxlength="5000" data-bp-set="notes" value="${esc(p.notes || '')}" placeholder="vd: tỷ giá 25.500, tăng giá license 8 %" ${editable ? '' : 'disabled'}></label>
      </div>
      ${emptyPlan && can.submit ? '<p class="field-help">Chưa gửi duyệt được: kế hoạch chưa có số tiền. Thêm đề xuất hoặc nhập giá cho các dòng trước.</p>' : ''}
      ${can.apply ? '<p class="field-help">“Tạo Opex / Capex từ đề xuất mới” tạo Opex (Dự kiến) và Capex (Nháp) cho đề xuất mới và dòng thay thế / dùng tiếp thiết bị chưa tạo.</p>' : ''}
      ${editable ? '<p class="field-help">“Làm mới gợi ý” cập nhật dòng gợi ý theo dữ liệu Opex / Capex mới nhất, giữ nguyên dòng bạn đã sửa.</p>' : ''}
      </details>
      <p class="criteria-status" id="bpMsg" role="status"></p>
    </section>
    <div class="bp-views">${uiViews('data-bp-view', bpState.view, [['lines', 'Dòng kế hoạch'], ['dossier', 'Hồ sơ mua sắm']], 'Nội dung kế hoạch')}${bpState.view === 'dossier' ? '' : uiPhoneFold(groups + uiXlsxButton('data-bp-lines-xlsx'), { active: bpState.group === 'all' ? 0 : 1 })}</div>
    ${bpState.view === 'dossier' ? bpDossierHtml() : `
    <h2 class="sr-only">Các dòng kế hoạch</h2>
      <section class="hm-split cp-split sp-split panel" aria-label="Các dòng kế hoạch">
      <div class="hm-list">${rows ? `<ul class="hm-rows${anyLv ? '' : ' no-lv'}" id="bpList" role="listbox" tabindex="0" aria-label="Các dòng kế hoạch">${rows}</ul>
        <div class="hm-hint"><span>${lines.length} dòng${s.excludedCount ? ` · bỏ khỏi kế hoạch ${spMoney(s.excludedTotal)} (${esc(s.excludedCount)} dòng)` : ''}</span><span><kbd>J</kbd> <kbd>K</kbd> chuyển</span></div>` : uiEmpty('Không có dòng nào.')}</div>
      <div class="hm-detail sp-detail" id="bpDetail" aria-live="polite" aria-labelledby="spPaneTitle">${rows ? uiNote('Đang mở…') : uiEmpty('Chọn một dòng ở danh sách bên trái.')}</div>
    </section>
    <div class="kpi-strip-wrap">${uiKpiStrip([
      { label: `Kế hoạch FY ${p.fiscalYear}`, valueHtml: spMoney(s.total), subHtml: `${esc(s.count)} dòng · ${esc(s.deltaText)}${esc(without)}` },
      { label: `Thực tế FY ${s.baseline.fiscalYear}`, valueHtml: spMoney(s.baseline.total), subHtml: `Opex ${spMoney(s.baseline.opex)} · Capex ${spMoney(s.baseline.capex)}` },
      { label: 'Opex kế hoạch', valueHtml: spMoney(s.byKind.opex), subHtml: `Capex ${spMoney(s.byKind.capex)} · tăng giá gia hạn ${spMoney(s.renewalUplift)} (trước VAT)` },
      act ? { label: 'Đã thực hiện', tip: 'Số đã chi thực tế trong năm kế hoạch (Opex, Capex đến hạn), so với kế hoạch.', valueHtml: `<span class="${act.variance > 0 ? 'tone-bad' : ''}">${spMoney(act.actualTotal)}</span>`, subHtml: `${act.usedPct === null ? '—' : uiNumber(act.usedPct, 1) + '% kế hoạch'} · ngoài kế hoạch ${spMoney(act.unplannedTotal)}` }
        : { label: 'Trần ngân sách', tip: 'Mức chi tối đa của cả kế hoạch. “Không đặt” là chưa giới hạn, nên không có đường cắt.', valueHtml: `<span class="${s.cap === null ? '' : capTone}">${s.cap === null ? 'Không đặt' : spMoney(s.cap)}</span>`, subHtml: s.overCap ? `Vượt ${spMoney(s.overCap)} — ${esc(s.cutLineIds.length)} dòng dưới đường cắt (theo ưu tiên)` : s.cap === null ? 'Chưa đặt trần' : 'Trong trần' },
    ])}</div>
    <div class="sr-two">
      <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo quý tài chính</div>
        <p class="panel-sub">Theo ngày bắt đầu / thanh toán của từng dòng — dùng để lên dòng tiền. Dòng chưa có ngày tính vào Q1.</p>${quarters}</section>
      <section class="panel"><div class="panel-title" role="heading" aria-level="2">Theo loại chi phí</div>
        <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Loại</th><th class="num">FY ${esc(s.baseline.fiscalYear)}</th><th class="num">Kế hoạch</th><th class="num">Thay đổi</th></tr></thead>
        <tbody>${cats || uiEmptyRow(4, 'Chưa có dòng nào.')}</tbody></table></div></section>
    </div>
    ${act ? uiNote('Thực tế tính theo kỳ dịch vụ — phần của khoản rơi vào năm. Kế hoạch duyệt trước 17/12/2026 tính cả kỳ gia hạn.') : ''}
    ${unplanned}`}`;
  refreshIcons();
  if (bpState.view !== 'dossier' && lines.length) {
    const deep = bpState.deep && lines.some(l => l.id === bpState.line);
    bpState.deep = false;
    if (deep && !uiWide()) bpOpenLine(bpState.line);
    else uiShowFirst(flagged.map(x => String(x.l.id)), String(bpState.line), (id) => bpOpenLine(Number(id)));
    if (deep) uiRevealSplit(mount);
  }
}

/* ---- Hồ sơ mua sắm (procurement/dossier.py): one source of numbers with the PDF / Excel / Word memo ---- */
const BP_QUOTE = 'Cần báo giá';
const bpUsable = (pr) => !!(pr && pr.complete && !pr.reference);

async function bpLoadDossier() {
  bpState.dossier = null;
  bpRender();
  try { bpState.dossier = await api.spendPlans.planDossier(bpState.planId); }
  catch (err) { bpState.dossier = { error: err.message }; }
  bpRender();
}

function bpPriceCell(l, can) {
  const pr = l.price;
  if (bpUsable(pr)) {
    const diff = pr.amountNet === l.amountNet ? '' : ' <span class="muted-sub">khác dòng kế hoạch</span>';
    const use = can && pr.amountNet !== l.amountNet
      ? `<button class="btn btn-secondary btn-sm" type="button" data-bp-useprice="${esc(l.id)}" data-bp-expect="${esc(pr.amountNet)}">Dùng giá này</button>` : '';
    return `<b>${spMoney(pr.amountNet)}</b>${diff}<span class="muted-sub bp-src">${esc(pr.source)}</span>${use}`;
  }
  const ref = pr && pr.reference && pr.amountNet ? `<span class="muted-sub bp-src">${uiTag('Tham khảo')} Giá model cũ ${spMoney(pr.amountNet)} — cần báo giá thay thế</span>`
    : pr && pr.priced ? `<span class="muted-sub bp-src">Mới có giá ${esc(pr.priced)} / ${esc(pr.n)} thiết bị</span>` : '';
  return `${uiTag(BP_QUOTE)}${ref}`;
}

function bpBomHtml(b) {
  return `<div class="bp-bom"><div class="panel-sub"><b>BOM tóm tắt</b> — ${esc(b.title)}, báo giá ${esc(b.quoteCode)}${b.fxRate ? `, tỷ giá ${uiNumber(b.fxRate, 0)}` : ''}</div>
    <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Cấu hình</th><th class="num">Số host</th><th class="num">Đơn giá / host</th><th class="num">Tổng host</th><th class="num">License</th></tr></thead>
    <tbody><tr><td class="wrap">${esc(b.title)}</td><td class="num">${uiNumber(b.hosts, 0)}</td><td class="num">${spMoney(b.hostPerUnitVnd)}</td>
      <td class="num"><b>${spMoney(b.hostTotalVnd)}</b></td><td class="num">${spMoney(b.licenseTotalVnd)}</td></tr></tbody></table></div></div>`;
}

function bpItemHtml(it, can) {
  const clusters = (it.clusters || []).map(c => `${c.name}: CPU ${uiNumber(c.cpuPct, 1)}\u00a0% → ${uiNumber(c.cpuPctAfter, 1)}\u00a0%, RAM ${uiNumber(c.ramPct, 1)}\u00a0% → ${uiNumber(c.ramPctAfter, 1)}\u00a0%, thêm ${c.hostsAdded} host.`);
  const why = [...clusters, ...it.why];
  const rows = it.lines.map(l => `<tr><td class="wrap">${esc(l.title)}${l.note ? `<span class="muted-sub bp-detail">${esc(l.note)}</span>` : ''}</td>
    <td>${esc(BP_PRIORITY[l.priority] || '')}</td><td class="num">${l.amountNet ? spMoney(l.amountNet) : 'Chưa có giá'}</td><td class="wrap bp-price">${bpPriceCell(l, can)}</td></tr>`).join('');
  return `<section class="panel bp-item">
    <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(it.title)}</div>
      <p class="panel-sub">${esc(it.lines.length)} dòng · ${it.amountNet ? `trước VAT ${spMoney(it.amountNet)}${it.lines.some(l => !l.amountNet) ? ' (chưa đủ giá)' : ''}` : 'chưa có giá'}${it.price ? ` · giá gợi ý ${spMoney(it.price.amountNet)}` : ''}</p></div>
      <div class="panel-toolbar">${it.priceNote ? uiTag(it.priceNote) : ''}</div></div>
    ${why.length ? `<ul class="bp-why">${why.map(w => `<li>${bpDetail(w)}</li>`).join('')}</ul>` : ''}
    <div class="table-scroll table-scroll-flat"><table class="data-table"><thead><tr><th>Dòng</th><th>Ưu tiên</th><th class="num">Số tiền (trước VAT)</th><th>Gợi ý giá</th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    ${it.bom ? bpBomHtml(it.bom) : ''}</section>`;
}

function bpDossierHtml() {
  const d = bpState.dossier;
  if (!d) return `<section class="panel">${uiNote('Đang dựng hồ sơ…', 'info')}</section>`;
  if (d.error) return `<section class="panel">${uiNote(d.error, 'crit')}</section>`;
  const p = bpState.plan, can = p.status === 'draft' && spCan('editor');
  const need = d.items.reduce((n, it) => n + it.lines.filter(l => !bpUsable(l.price)).length, 0);
  const warns = d.items.flatMap(it => it.warnings.map(w => [it.title, w]));
  const unpriced = d.items.reduce((n, it) => n + it.lines.filter(l => !l.amountNet).length, 0);
  return `<section class="panel">
      <div class="panel-head"><div><div class="panel-title" role="heading" aria-level="2">${esc(d.plan.code)} ${bpStatusTag(p.status, d.plan.statusLabel)}</div>
        <p class="panel-sub">Dự toán hồ sơ ${d.totals.itemsGross ? `${spMoney(d.totals.itemsGross)} (sau VAT)${unpriced ? `, chưa gồm ${uiNumber(unpriced)} dòng chưa có giá` : ''}` : 'chưa có giá'} · ${esc(d.totals.itemsCount)} dòng${d.totals.outsideGross ? ` · ngoài hồ sơ ${spMoney(d.totals.outsideGross)}` : ''} · <b>${BP_QUOTE}: ${esc(need)} dòng</b></p></div>
        <div class="panel-toolbar">
          <button class="btn btn-secondary btn-sm" type="button" data-bp-dl="dossier.pdf"><i data-lucide="file-text"></i>Xuất tờ trình PDF</button>
          <button class="btn btn-secondary btn-sm" type="button" data-bp-dl="dossier-bom.xlsx"><i data-lucide="sheet"></i>Xuất Excel BOM</button>
          <select class="input input-sm" data-bp-docx-kind aria-label="Mẫu tờ trình Word">${['A', 'B'].map(k => `<option value="${k}"${k === bpState.docxKind ? ' selected' : ''}>Mẫu ${k}</option>`).join('')}</select>
          <button class="btn btn-secondary btn-sm" type="button" data-bp-dl="dossier.docx"><i data-lucide="file-text"></i>Word</button></div></div>
      <p class="criteria-status" id="bpDosMsg" role="status">${esc(bpState.dossierMsg)}</p>
      ${warns.length ? `<div class="insight-box src-warning"><strong>${uiLevelPill('warn')} ${esc(warns.length)} cảnh báo</strong><ul class="bp-why">${warns.map(([t, w]) => `<li><b>${esc(t)}:</b> ${esc(w)}</li>`).join('')}</ul></div>` : ''}
    </section>
    ${d.items.map(it => bpItemHtml(it, can)).join('') || `<section class="panel">${uiEmpty('Kế hoạch chưa có hạng mục.')}</section>`}`;
}

async function bpUsePrice(btn) {
  const p = bpState.plan;
  try {
    bpState.plan = await api.spendPlans.usePrice(p.id, btn.dataset.bpUseprice, { body: { expectedAmountNet: Number(btn.dataset.bpExpect) } });
    bpState.dossierMsg = 'Đã dùng giá gợi ý cho dòng.';
  } catch (err) { bpState.dossierMsg = err.status === 409 ? 'Giá vừa đổi — tải lại.' : err.message; }
  await bpLoadDossier();
}

function bpMsg(text, ok) { uiSetStatus('#bpMsg', text, ok ? 'ok' : 'error'); }

async function bpCall(call, okText) {
  try {
    const r = await call();
    if (r && r.id) { bpState.plan = r; bpState.planId = r.id; }
    bpState.list = await api.spendPlans.listPlans();
    bpRender();
    if (bpState.view === 'dossier') bpLoadDossier();
    if (okText) bpMsg(typeof okText === 'function' ? okText(r) : okText, !(r && r.applied && r.applied.skipped.length));
    return r;
  } catch (err) { bpMsg(err.message); return null; }
}

function bpLineForm(l) {
  const m = spState.meta, isNew = !l || BP_USER(l);
  const v = l || { kind: 'opex', priority: 'should', vatPct: 10, included: true };
  const long = !isNew && (l.detail || '').split('; ').length >= 4;      // serial walls go behind a summary, the price stays in view
  const src = long ? { ...l, detail: '' } : l;
  const fixed = isNew ? '' : l.source === 'extend'
    ? `<div class="insight-box">Thiết bị dùng tiếp, không thay (Trung tâm dữ liệu → Thiết bị), chưa có Opex bảo hành để gia hạn. Nhập “Giá dự toán” gia hạn bảo hành; khi kế hoạch được duyệt, dòng này tạo Opex Dự kiến kèm danh sách SN.${src.detail ? `<br>${esc(src.detail)}` : ''}</div>`
    : l.source === 'warranty'
    ? `<div class="insight-box">Máy chủ Dell còn chạy, bảo hành Dell (OME) hết trước cuối năm và chưa có Opex gia hạn. Nhập “Giá dự toán”; khi kế hoạch được duyệt, dòng này tạo Opex Dự kiến kèm danh sách service tag.${src.detail ? `<br>${esc(src.detail)}` : ''}</div>`
    : l.source === 'lifecycle'
    ? `<div class="insight-box">Host ESXi / vCenter hết hỗ trợ chung (EoGS) trước cuối năm (Cấu hình &amp; bản vá → Vòng đời &amp; bản vá). Nhập “Giá dự toán” nâng cấp; khi kế hoạch được duyệt, dòng này tạo dự án Capex nháp.${src.detail ? `<br>${esc(src.detail)}` : ''}</div>`
    : l.source === 'license'
    ? `<div class="insight-box">License cho host mới dự báo (Quy hoạch → Kế hoạch năm sau): ${spMoney(l.baseNet)} trước VAT.${src.detail ? `<br>${esc(src.detail)}` : ''}</div>`
    : l.source === 'replace'
    ? `<div class="insight-box">Thay thế thiết bị dùng từ 5 năm (Trung tâm dữ liệu → Thiết bị). Nhập “Giá dự toán”; khi kế hoạch được duyệt, dòng này tạo dự án Capex nháp.${src.detail ? `<br>${esc(src.detail)}` : ''}</div>`
    : `<div class="insight-box">${esc(BP_SOURCE[l.source])} ${esc(l.sourceCode || '')}: hiện tại ${spMoney(l.baseNet)} trước VAT${l.terms > 1 ? ` (${esc(l.terms)} kỳ)` : ''}. Để trống “Số tiền kế hoạch” để tính theo % tăng.</div>`;
  return `${fixed}${long ? `<details class="sp-history"><summary>Chi tiết nguồn</summary>${bpDetail(l.detail)}</details>` : ''}<div class="src-grid">
    ${isNew ? `<label class="field"><span>Loại</span><select id="bpKind">${uiOption('opex', 'Opex (chi phí vận hành)', v.kind)}${uiOption('capex', 'Capex (đầu tư)', v.kind)}</select></label>
      <label class="field"><span>Nội dung</span><input required id="bpTitle" maxlength="255" value="${esc(v.title || '')}" placeholder="vd: Dịch vụ SOC 24/7"></label>
      <label class="field"><span>Loại chi phí</span><select required id="bpCat">${uiOption('', '— Chọn —', '')}${m.categories.map(c => uiOption(c.id, c.name, v.categoryId)).join('')}</select></label>
      <label class="field"><span>Số tiền ước tính (trước VAT)</span><input required id="bpBase" type="number" data-money min="0" step="1" value="${esc(v.baseNet ?? '')}"></label>` : ''}
    <label class="field"><span>Nhà cung cấp</span><select id="bpVendor">${uiOption('', '— Chưa xác định —', '')}${m.vendors.map(x => uiOption(x.id, x.name, v.vendorId)).join('')}</select></label>
    <label class="field"><span>Trung tâm chi phí</span><select id="bpCc">${uiOption('', '—', '')}${m.costCenters.map(x => uiOption(x.id, `${x.code} — ${x.name}`, v.costCenterId)).join('')}</select></label>
    <label class="field"><span>Ngày bắt đầu / thanh toán</span><input id="bpStart" data-date value="${esc(v.startDate || '')}" min="${esc(bpState.plan.fiscalRange[0])}" max="${esc(bpState.plan.fiscalRange[1])}"></label>
    <label class="field"><span>VAT (%)</span><input id="bpVat" type="number" min="0" max="100" step="0.5" value="${esc(v.vatPct)}"></label>
    ${BP_DEVICE(v) ? '' : `<label class="field"><span>% tăng${isNew ? '' : ' (để trống = mặc định của kế hoạch)'}</span><input id="bpUplift" type="number" min="0" max="100" step="0.5" value="${esc(v.upliftPct ?? '')}"></label>`}
    <label class="field"><span>${BP_DEVICE(v) ? 'Giá dự toán (trước VAT)' : 'Số tiền kế hoạch (trước VAT)'}</span><input id="bpAmount" type="number" data-money min="0" step="1" value="${esc(v.amountMode === 'manual' ? v.amountNet : '')}" placeholder="${BP_DEVICE(v) ? 'Nhập giá dự toán' : 'Tự tính'}"></label>
    <label class="field"><span>Ưu tiên</span><select id="bpPrio">${Object.entries(BP_PRIORITY).map(([k, t]) => uiOption(k, t, v.priority)).join('')}</select></label>
    <label class="field"><span>Đưa vào kế hoạch</span><select id="bpInc">${uiOption('1', 'Có', v.included ? '1' : '0')}${uiOption('0', 'Không', v.included ? '1' : '0')}</select></label>
  </div>
  <label class="field"><span>Ghi chú / lý do${isNew ? ' (vì sao cần)' : ''}</span><textarea id="bpNote" maxlength="1000" rows="3">${esc(v.note || '')}</textarea></label>`;
}

function bpFormData(isNew) {
  const g = (id) => { const el = $(id); return el ? el.value : undefined; };
  const d = { vendorId: g('#bpVendor') || null, costCenterId: g('#bpCc') || null, startDate: g('#bpStart') || null, vatPct: g('#bpVat'),
    upliftPct: g('#bpUplift') === '' ? null : g('#bpUplift'), amountNet: g('#bpAmount') === '' ? null : g('#bpAmount'),
    priority: g('#bpPrio'), included: g('#bpInc') === '1', note: g('#bpNote') };
  if (isNew) Object.assign(d, { kind: g('#bpKind'), title: g('#bpTitle'), categoryId: g('#bpCat'), baseNet: g('#bpBase') });
  return d;
}

/* The price typed on a row: Enter saves (then the next unpriced row), Esc drops it, a bad value is said on the box. */
async function bpPriceKey(e, box) {
  e.stopPropagation();
  if (e.key === 'Escape') { e.preventDefault(); box.value = ''; box.dispatchEvent(new Event('input', { bubbles: true })); box.closest('[role="option"]').focus(); return; }
  if (e.key !== 'Enter') return;
  e.preventDefault();
  if (!box.value) box.setCustomValidity('Nhập giá lớn hơn 0.');
  const bad = uiFieldCheck(box);
  box.setCustomValidity('');
  if (bad) return;
  const p = bpState.plan, id = Number(box.dataset.bpPrice), ids = $$('#bpList [data-bp-price]').map(x => x.dataset.bpPrice);
  bpState.hold = bpState.shown.map(x => x.l.id);
  if (!await bpCall(() => api.spendPlans.updateLine(p.id, id, { body: { amountNet: box.value } }), 'Đã lưu giá.')) return;
  const after = [...ids.slice(ids.indexOf(String(id)) + 1), ...ids].find(x => x !== String(id) && $(`[data-bp-price="${x}"]`));
  (after ? $(`[data-bp-price="${after}"]`) : $(`#bp-opt-${id}`))?.focus();
}

/* A line taken out of (or back into) the plan: say the new total, and offer the way back. */
function bpIncToast(planId, lineId, included, note) {
  const l = bpState.plan.lines.find(x => x.id === lineId);
  uiToast(`Đã ${included ? 'đưa lại' : 'bỏ'} “${l.title}” ${included ? 'vào' : 'khỏi'} kế hoạch · tổng mới ${spMoney(bpState.plan.summary.total)}`,
    { undo: async () => { if (!await bpCall(() => api.spendPlans.updateLine(planId, lineId, { body: note === undefined ? { included: !included } : { included: !included, note } }))) throw new Error('Không hoàn tác được.'); } });
}

/* A line in the right pane (phones: a sheet); the edit form stays a dialog on top. */
/* A long "a; b; c" source text (device serials) as a list, one per line. */
function bpDetail(text) {
  const parts = text.split('; ');
  if (parts.length < 4) return esc(text);
  const lead = parts[0].match(/^(.*?: )(.*)$/);      // "n devices: SN1; SN2…": the lead stays a sentence, the first serial is a list item
  if (lead) parts[0] = lead[2];
  return `${lead ? esc(lead[1].trim()) : ''}<details><summary>${uiNumber(parts.length)} mục</summary><ul class="bp-detail">${parts.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>`;
}
function bpOpenLine(id, focus) {
  const p = bpState.plan, l = p.lines.find(x => x.id === id);
  if (!l) return;
  bpState.line = id;
  const act = p.actuals, a = act && act.lines[l.id], dl = (t, v) => `<div class="sp-dl-item"><dt>${t}</dt><dd>${v}</dd></div>`;
  const { pills } = bpLineFlags(l, new Set(p.summary.cutLineIds || []));
  const body = `<dl class="sp-dl">
    ${dl('Nguồn', `${esc(BP_SOURCE[l.source])} ${l.sourceCode ? spRefLink(l.sourceCode) : esc(l.kind.toUpperCase())}`)}
    ${dl('Loại chi phí · nhà cung cấp', esc([l.categoryName, l.vendorName].filter(Boolean).join(' · ') || '—'))}
    ${dl('Bắt đầu', `${spDate(l.startDate)}${l.terms > 1 ? ` · ${esc(l.terms)} kỳ` : ''}`)}
    ${BP_USER(l) || BP_DEVICE(l) ? '' : dl('Hiện tại (trước VAT)', spMoney(l.baseNet))}
    ${dl('% tăng', l.amountMode === 'manual' ? 'Nhập tay' : bpPct(l.effectiveUpliftPct))}
    ${dl('Kế hoạch (sau VAT)', bpNoPrice(l) ? '<b>Chưa có giá</b>' : `<b>${spMoney(l.amountGross)}</b> · trước VAT ${spMoney(l.amountNet)}`)}
    ${dl('Ưu tiên', esc(BP_PRIORITY[l.priority]))}
    ${act ? dl('Thực hiện', `${spMoney(a ? a.actual : 0)}${a && a.refs.length ? ` ${a.refs.map(spRefLink).join(' ')}` : ''}`) + dl('Chênh lệch', `<span class="${a && a.variance > 0 ? 'tone-bad' : ''}">${a ? spMoney(a.variance) : '—'}</span>`) : ''}
    ${l.l8Code ? dl('Mã L8', esc(l.l8Code)) : ''}
    ${l.detail ? dl('Chi tiết nguồn', bpDetail(l.detail)) : ''}
    ${dl('Ghi chú', esc(l.note || '—'))}
    ${dl('Cập nhật', `${esc(l.updatedBy || '—')} ${esc(spTimeSafe(l.updatedAt))}`)}</dl>`;
  uiSelHash({ line: String(id) }, true);      // before the sheet's history entry: both entries share one URL, so closing the sheet does not reload the page
  const host = uiPaneOrDialog('#bpDetail', esc(l.title), '', body,
    p.can.edit ? '<button class="btn btn-primary btn-sm" type="button" id="bpEdit"><i data-lucide="pencil"></i>Sửa dòng</button>' : '', pills, 'line');
  uiListSelect('#bpList', 'bpLine', String(id), focus);
  spOnce('#bpEdit', async () => bpEditLine(l));
  return host;
}

function bpEditLine(l) {
  const p = bpState.plan;
  const isNew = BP_USER(l);
  const device = BP_DC_DEVICE(l) && l.sourceId && !l.stale && typeof dcDecisionForm === 'function';
  uiPanelDialog(`Sửa dòng — ${esc(l.title)}`, bpLineForm(l), `${isNew || l.stale ? '<button class="btn btn-ghost btn-sm btn-danger" type="button" id="bpDel">Xoá dòng</button>' : ''}
    ${device ? `<button class="btn btn-secondary btn-sm" type="button" id="bpKeep">${l.source === 'replace' ? 'Không thay — dùng tiếp' : 'Chuyển sang thay thế'}</button>` : ''}
    <span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="bpSave" data-validate>Lưu</button>`);
  if (BP_DEVICE(l)) setTimeout(() => $('#bpAmount')?.focus());      // the one missing figure
  spOnce('#bpSave', async () => {
    try {
      const body = bpFormData(isNew);
      bpState.hold = bpState.shown.map(x => x.l.id);
      const r = await api.spendPlans.updateLine(p.id, l.id, { body });
      bpState.plan = r; $('#spDialog').close(); bpRender(); bpMsg('Đã lưu dòng.', true);
      if (body.included !== l.included) bpIncToast(p.id, l.id, body.included, l.note || '');
    } catch (err) { spMsg(err.message); }
  });
  spOnce('#bpKeep', () => dcDecisionForm({
    title: `${l.source === 'replace' ? 'Không thay, dùng tiếp' : 'Chuyển sang thay thế'} — ${l.title}`,
    base: { groupOf: l.sourceId, fiscalYear: p.fiscalYear },
    current: l.source === 'replace' ? { decision: 'extend' } : { decision: 'replace' },
    defaultUntil: p.fiscalRange[1],
    onDone: async () => {
      bpState.plan = await api.spendPlans.refreshPlan(p.id);
      bpRender(); bpMsg('Đã lưu quyết định và làm mới gợi ý.', true);
    } }));
  spOnce('#bpDel', async () => {
    if (!(await uiConfirm(`Xoá dòng “${l.title}” khỏi kế hoạch?`, { okLabel: 'Xoá dòng' }))) return;
    try { bpState.plan = await api.spendPlans.deleteLine(p.id, l.id); $('#spDialog').close(); bpRender(); }
    catch (err) { spMsg(err.message); }
  });
}

function bpOpenNew() {
  uiPanelDialog('Thêm đề xuất mới', bpLineForm(null), `<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button>
    <button class="btn btn-primary btn-sm" type="button" id="bpSave" data-validate>Thêm</button>`);
  spOnce('#bpSave', async () => {
    try {
      bpState.plan = await api.spendPlans.addLine(bpState.plan.id, { body: bpFormData(true) });
      $('#spDialog').close(); bpRender(); bpMsg('Đã thêm đề xuất.', true);
    } catch (err) { spMsg(err.message); }
  });
}

/* What the approver will see, said before the plan leaves the drafter's hands (it cannot be withdrawn, only returned). */
/* Resolves true only on "Gửi duyệt"; focus starts on "Huỷ" (Enter must not submit) and every 0 đ line opens from here. */
function bpSubmitCheck(p) {
  const unpriced = bpUnpriced(p.lines);
  const out = p.lines.filter(l => !l.included).length;
  uiPanelDialog(`Gửi duyệt kế hoạch FY ${p.fiscalYear}`, `<p>Tổng ${spMoney(p.summary.total)} sau VAT, ${p.summary.count} dòng, ${out} dòng bị loại. Sau khi gửi, chỉ người duyệt trả lại được.</p>
    ${unpriced.length ? `<p>${uiLevelPill('warn')} ${unpriced.length} dòng chưa có giá dự toán (0 đ):</p>
      <ul class="sp-files">${unpriced.map(l => `<li><button class="btn btn-ghost btn-sm sp-link" type="button" data-bp-goto="${esc(l.id)}">${esc(l.title)}</button></li>`).join('')}</ul>` : ''}`,
    '<span class="src-spacer"></span><button class="btn btn-ghost btn-sm" type="button" data-sp-close>Huỷ</button><button class="btn btn-primary btn-sm" type="button" id="bpSubmitOk">Gửi duyệt</button>');
  const dlg = $('#spDialog');
  setTimeout(() => dlg.querySelector('.src-dialog-actions [data-sp-close], .hm-d-actions [data-sp-close]')?.focus());
  return new Promise(resolve => {
    let go = false;
    $('#bpSubmitOk').onclick = () => { go = true; spCloseDialog(); };
    $('#spDialogBody').querySelectorAll('[data-bp-goto]').forEach(b => { b.onclick = () => {
      spCloseDialog();
      setTimeout(() => { if (bpState.view !== 'lines') { bpState.view = 'lines'; bpRender(); } bpOpenLine(Number(b.dataset.bpGoto), true); uiRevealSplit($('#spendMount')); }, 50);
    }; });
    dlg.addEventListener('close', () => resolve(go), { once: true });
  });
}

function bpBind() {
  if (bpState.bound) return;
  bpState.bound = true;
  const mount = $('#spendMount');
  mount.addEventListener('click', async (e) => {
    if (spState.sub !== 'plan') return;
    const p = bpState.plan;
    const create = e.target.closest('[data-bp-create]');
    if (create) {
      const y = create.dataset.bpCreate;
      if (!await uiConfirm(`Tạo bản nháp kế hoạch FY ${y} từ Opex / Capex hiện có? Bản nháp xoá được, chưa gửi đi đâu.`, { danger: false, okLabel: 'Tạo bản nháp' })) return;
      await bpCall(() => api.spendPlans.createPlan({ body: { fiscalYear: Number(y) } }),
        (r) => `Đã lập kế hoạch FY ${y}: ${r.lines.length} dòng gợi ý từ Opex / Capex hiện có.`);
      return;
    }
    const np = e.target.closest('[data-bp-unpriced]');
    if (np) { if (bpState.view !== 'lines') { bpState.view = 'lines'; bpRender(); } bpOpenLine(Number(np.dataset.bpUnpriced), true); uiRevealSplit($('#spendMount')); return; }
    const view = e.target.closest('[data-bp-view]');
    if (view) { bpState.view = view.dataset.bpView; bpState.dossierMsg = ''; if (bpState.view === 'dossier') await bpLoadDossier(); else bpRender(); return; }
    const use = e.target.closest('[data-bp-useprice]');
    if (use) { await bpUsePrice(use); return; }
    const dl = e.target.closest('[data-bp-dl]');
    if (dl) {
      const f = dl.dataset.bpDl;                          // file name comes from the server (Content-Disposition)
      const zero = (bpState.dossier?.items || []).reduce((n, it) => n + it.lines.filter(l => !l.amountNet).length, 0);
      if (zero && !await uiConfirm(`${uiNumber(zero)} dòng chưa có giá, trong file xuất ghi 0 đ. Vẫn xuất?`, { okLabel: 'Vẫn xuất', danger: false })) return;
      const fn = { 'dossier.pdf': api.spendPlans.dossierPdf, 'dossier-bom.xlsx': api.spendPlans.dossierXlsx, 'dossier.docx': api.spendPlans.dossierDocx }[f];
      try { await fn.download(p.id, f === 'dossier.docx' ? { query: { template: bpState.docxKind } } : undefined, `ho-so-mua-sam-${p.fiscalYear}-v${p.version}.${f.split('.').pop()}`); }
      catch (err) { bpState.dossierMsg = err.message; bpRender(); }
      return;
    }
    const grp = e.target.closest('[data-bp-group]');
    if (grp) { bpState.group = grp.dataset.bpGroup; bpRender(); return; }
    const xb = e.target.closest('[data-bp-lines-xlsx]');
    if (xb) {
      const group = bpState.group === 'all' ? '' : BP_SOURCE[bpState.group];
      return uiExportList({ btn: xb, filename: `ICO_Ke_hoach_FY${p.fiscalYear}`, title: `Kế hoạch FY ${p.fiscalYear}`,
        cols: [{ key: 'title', label: 'Dòng kế hoạch' }, { key: 'source', label: 'Nguồn' }, { key: 'start', label: 'Ngày bắt đầu' }, { key: 'amount', label: 'Sau VAT (đ)', fmt: 'int' }, { key: 'state', label: 'Ưu tiên / trạng thái' }, ...(bpState.byFad ? [{ key: 'fadGroup', label: 'Đề mục FAD' }] : [])],
        rows: bpState.shown.map(({ l, first }) => ({ title: l.title, source: BP_SOURCE[l.source] || l.source, start: l.startDate ? spDate(l.startDate) : '', amount: Number(l.amountGross) || 0,
          state: l.included ? first || BP_PRIORITY[l.priority] : 'Ngoài kế hoạch', fadGroup: l.fadGroup || '' })),
        notes: [['Kế hoạch', p.name], ['Nguồn', group]] });
    }
    if (e.target.closest('[data-bp-add]')) { bpOpenNew(); return; }
    if (e.target.closest('[data-bp-fad]')) { bpFadOpen(); return; }
    if (e.target.closest('[data-bp-export]')) {
      try { await api.spendPlans.exportPlan.download(p.id, undefined, `ke-hoach-ngan-sach-${p.fiscalYear}.xlsx`); } catch (err) { bpMsg(err.message); }
      return;
    }
    const act = e.target.closest('[data-bp-act]');
    if (act) {
      const cmd = act.dataset.bpAct;
      if (cmd === 'delete') {
        if (!(await uiConfirm(`Xoá “${p.name}” (FY ${p.fiscalYear}, ${uiNumber(p.lines.length)} dòng, tổng ${spMoney(p.summary.total)} sau VAT)? Giá đã nhập và dòng đã loại mất theo; chỉ hoàn tác được ngay trên thông báo sau khi xoá.`, { okLabel: 'Xoá bản nháp' }))) return;
        try { await api.spendPlans.deletePlan(p.id); bpState.planId = null; await renderPlanPage(); uiToast(`Đã xoá bản nháp FY ${p.fiscalYear}.`, { undone: `Đã khôi phục bản nháp FY ${p.fiscalYear}.`, undo: async () => { await api.spendPlans.restorePlan(p.id); bpState.planId = p.id; await renderPlanPage(); } }); } catch (err) { bpMsg(err.message); }
        return;
      }
      if (cmd === 'submit' && !await bpSubmitCheck(p)) return;
      const confirmText = { approve: 'Duyệt kế hoạch này? Bản đã duyệt trước đó của cùng năm (nếu có) sẽ được thay thế.',
        apply: 'Tạo Opex “Dự kiến” / Capex “Nháp” cho các đề xuất mới đang được đưa vào? Đề xuất Opex cần có nhà cung cấp.' }[cmd];
      if (cmd !== 'submit' && confirmText && !(await uiConfirm(confirmText, { okLabel: 'Tiếp tục' }))) return;
      let body = { rowVersion: p.rowVersion };
      if (cmd === 'return') {
        const reason = await uiPrompt('Lý do trả lại (người lập sẽ thấy trong nhật ký):');
        if (reason === null) return;
        body.reason = reason;
      }
      if (cmd === 'refresh') { await bpCall(() => api.spendPlans.refreshPlan(p.id), (r) => {
        const s = r.refreshed; return `Đã làm mới: thêm ${s.added}, cập nhật ${s.updated}, bỏ ${s.removed}, cần kiểm tra ${s.stale}.`; }); return; }
      const ok = { submit: 'Đã gửi duyệt.', return: 'Đã trả lại để sửa.', approve: 'Đã duyệt kế hoạch.', revise: 'Đã tạo bản sửa đổi (nháp).',
        apply: (r) => `Đã tạo ${r.applied.created.length} khoản${r.applied.created.length ? ': ' + r.applied.created.join(', ') : ''}.${r.applied.skipped.length ? ' Bỏ qua: ' + r.applied.skipped.join('; ') : ''}` }[cmd];
      await bpCall(() => api.spendPlans.movePlan(p.id, cmd, { body }), ok);
      return;
    }
    if (spHandleRef(e)) return;
    if (e.target.closest('[data-bp-inc], .bp-inline')) return;           // handled by change / Enter
    const row = e.target.closest('[data-bp-line]');
    if (row) bpOpenLine(Number(row.dataset.bpLine));
  });
  mount.addEventListener('change', async (e) => {
    if (spState.sub !== 'plan') return;
    const p = bpState.plan;
    const kind = e.target.closest('[data-bp-docx-kind]');
    if (kind) { bpState.docxKind = kind.value; return; }
    const pick = e.target.closest('[data-bp-pick]');
    if (pick) { bpState.planId = Number(pick.value); bpState.dossier = null; await renderPlanPage(); if (bpState.view === 'dossier') await bpLoadDossier(); return; }
    const set = e.target.closest('[data-bp-set]');
    if (set) {
      await bpCall(() => api.spendPlans.updatePlan(p.id, { body: { [set.dataset.bpSet]: set.value, rowVersion: p.rowVersion } }), 'Đã lưu.');
      return;
    }
    const inc = e.target.closest('[data-bp-inc]');
    if (inc) {
      const l = p.lines.find(x => x.id === Number(inc.dataset.bpInc));
      bpState.hold = bpState.shown.map(x => x.l.id);
      if (await bpCall(() => api.spendPlans.updateLine(p.id, l.id, { body: { included: inc.checked } }))) bpIncToast(p.id, l.id, inc.checked);
    }
  });
  mount.addEventListener('keydown', async (e) => {
    if (spState.sub !== 'plan' || !e.target.closest('#bpList')) return;
    const price = e.target.closest('[data-bp-price]');
    if (price) return bpPriceKey(e, price);
    uiListKeys(e, 'bpLine', String(bpState.line), (k, focus) => bpOpenLine(Number(k), focus));
  });
}

/* ---- Nhập file AOP của FAD (spend/aop_import.py): preview → choose → commit. The file is sent again on commit; the server
   re-reads it and checks its hash + the plan's rowVersion, so what is written is what was shown. ---- */
const bpFad = { file: null, pv: null, rows: {}, cats: {}, filter: 'all', confirm: false };
const BP_FAD_ACT = { ico: 'Ghi vào dòng ICO', fad: 'Thêm dòng FAD', skip: 'Bỏ qua' };

function bpFadOpen() {
  Object.assign(bpFad, { file: null, pv: null, rows: {}, cats: {}, filter: 'all', confirm: false });
  const dlg = uiDialog('bpFadDlg', { title: `Nhập file FAD — FY ${bpState.plan.fiscalYear}`, className: 'sp-import-dlg' });
  dlg.body.innerHTML = `<p class="panel-sub">Chọn file AOP của FAD (.xlsx, sheet “Ngân sách”). Bước xem trước chưa ghi gì vào kế hoạch.</p>
    <div class="sim-actions">${uiDropzone('bpFadFile', 'Chọn file .xlsx', 'Chỉ nhận .xlsx', '.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}</div>
    <p class="criteria-status" id="bpFadMsg" role="status"></p><div data-fad-result></div>`;
  refreshIcons();
  const body = dlg.body;
  body.querySelector('#bpFadFile').onchange = (e) => {
    bpFad.file = e.target.files[0] || null; bpFad.pv = null;
    body.querySelector('[data-fad-result]').innerHTML = '';
    if (bpFad.file) bpFadPreview(body, null);
  };
  body.onclick = (e) => {
    const f = e.target.closest('[data-fad-filter]');
    if (f) { bpFad.filter = f.dataset.fadFilter; bpFadDraw(body); }
    if (e.target.closest('[data-fad-commit]')) bpFadCommit(dlg, body);
  };
  body.onchange = (e) => {
    const t = e.target, tr = t.closest('[data-fad-row]');
    if (t.matches('[data-fad-unit]')) return bpFadPreview(body, t.value);
    if (t.matches('[data-fad-cat]')) bpFad.cats[t.dataset.fadCat] = t.value ? Number(t.value) : null;
    else if (t.matches('[data-fad-confirm]')) bpFad.confirm = t.checked;
    else if (tr && t.matches('[data-fad-act]')) { bpFad.rows[tr.dataset.fadRow].action = t.value; bpFadDraw(body); return; }
    else if (tr && t.matches('[data-fad-target]')) bpFad.rows[tr.dataset.fadRow].target = t.value ? [Number(t.value)] : [];
    bpFadSync(body);
  };
  dlg.open();
}

async function bpFadPreview(body, unit) {
  const f = bpFad;
  uiSetStatus('#bpFadMsg', 'Đang đọc file…', '');
  try {
    const fd = new FormData(); fd.append('file', f.file);
    if (unit) fd.append('unit', unit);
    const pv = await api.spendPlans.importFadPreview(bpState.plan.id, { body: fd });
    f.pv = pv; f.rows = {}; f.filter = 'all'; f.confirm = false;
    pv.rows.forEach(r => { f.rows[r.row] = { action: r.defaultAction, target: r.suggest.slice(0, 1) }; });
    pv.groups.forEach(g => { if (!(g.name in f.cats)) f.cats[g.name] = g.categoryId; });
    uiSetStatus('#bpFadMsg', '', '');
    bpFadRender(body);
  } catch (err) { uiSetStatus('#bpFadMsg', err.message, 'error'); }
}

function bpFadRender(body) {
  const pv = bpFad.pv, t = pv.totals;
  const sk = pv.skipped;
  const unitSel = `<label class="field"><span>Đơn vị của file</span><select data-fad-unit>${pv.unit ? '' : uiOption('', '— Chọn —', '')}${pv.units.map(u => uiOption(u.value, u.label, pv.unit)).join('')}</select></label>`;
  const sum = `<div class="sp-imp-sum">
      <span>${esc(pv.rows.length)} dòng có mã L8 · ${pv.detectedUnit ? `đơn vị phát hiện: ${esc((pv.units.find(u => u.value === pv.detectedUnit) || {}).label)}` : 'Không thấy dòng Đvt — chọn đơn vị'}</span>
      <span>Số FAD là sau VAT, quy về trước VAT theo VAT của dòng nhận (dòng FAD mới: ${esc(uiNumber(pv.vatPct, 1))}\u00a0%)</span></div>
    <div class="form-grid-aligned">${unitSel}</div>
    <div class="sp-imp-sum"><span>FAD sau quy đổi <b>${spMoney(t.fad)}</b></span><span>Kế hoạch ICO hiện tại <b>${spMoney(t.ico)}</b></span>
      <span>ICO đã nhận số FAD <b>${spMoney(t.icoReceived)}</b></span><span>ICO Opex chưa là đích <b>${spMoney(t.icoOpexOpen)}</b></span></div>
    ${pv.scaleWarning ? `<div class="insight-box src-warning"><strong>Tổng FAD lệch quá xa kế hoạch ICO</strong> — kiểm tra lại đơn vị của file.
      <label class="finding-filter-item"><input type="checkbox" data-fad-confirm><span>Tôi đã kiểm tra, vẫn nhập</span></label></div>` : ''}
    ${pv.replaceCount ? uiNote(`${pv.replaceCount} dòng FAD hiện có sẽ được thay (sửa tay trên đó sẽ mất).`, 'warn') : ''}
    ${pv.errors.length ? `<div class="insight-box src-warning"><ul class="bp-why">${pv.errors.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : ''}
    ${sk.noCode ? `<p class="muted-sub">Bỏ ${esc(sk.noCode)} dòng không có mã L8.</p>` : ''}`;
  const cats = `<div class="table-scroll table-scroll-flat"><table class="data-table table-stack bp-fad-table"><thead><tr><th>Nhóm</th><th class="num">Số dòng</th><th>Loại chi phí</th></tr></thead><tbody>
    ${pv.groups.map(g => `<tr><td class="wrap" data-label="Nhóm">${esc(g.name)}${g.defaultSkip ? ` ${uiTag('Mặc định bỏ qua')}` : ''}</td><td class="num" data-label="Số dòng">${esc(g.rows)}</td>
      <td data-label="Loại chi phí"><select data-fad-cat="${esc(g.name)}" aria-label="Loại chi phí của nhóm ${esc(g.name)}">${uiOption('', '— Chọn —', '')}${pv.categories.map(c => uiOption(c.id, c.name, bpFad.cats[g.name])).join('')}</select></td></tr>`).join('')}</tbody></table></div>`;
  body.querySelector('[data-fad-result]').innerHTML = `${sum}${cats}
    <div class="bp-fad-filter" data-fad-filters></div><div class="table-scroll sp-imp-table" data-fad-table></div>
    <p class="field-help" data-fad-hint></p>
    <div class="sim-actions"><span class="src-spacer"></span><button class="btn btn-primary btn-sm" type="button" data-fad-commit>Nhập vào kế hoạch</button></div>`;
  bpFadDraw(body);
}

/* The row table and its filter; keeps the scroll position while the filter / a choice changes. */
function bpFadDraw(body) {
  const f = bpFad, pv = f.pv, box = body.querySelector('[data-fad-table]'), top = box.scrollTop;
  const count = (k) => pv.rows.filter(r => k === 'all' || f.rows[r.row].action === k).length;
  body.querySelector('[data-fad-filters]').innerHTML = uiViews('data-fad-filter', f.filter,
    [['all', 'Tất cả'], ...Object.entries(BP_FAD_ACT)].map(([k, t]) => [k, `${esc(t)} (${count(k)})`]), 'Lọc dòng FAD');
  const lineOpts = pv.lines.map(l => uiOption(l.id, `${l.title} · ${l.sourceLabel} · ${uiMoney(l.amountNet, 'VND', 3)}`, '')).join('');   /* once; values set below */
  const rows = pv.rows.filter(r => f.filter === 'all' || f.rows[r.row].action === f.filter).map(r => {
    const c = f.rows[r.row], noAmount = !r.amountNet;
    const opt = (k) => `<option value="${k}"${k === c.action ? ' selected' : ''}${k !== 'skip' && (noAmount || (k === 'fad' && r.locked)) ? ' disabled' : ''}>${BP_FAD_ACT[k]}</option>`;
    return `<tr data-fad-row="${esc(r.row)}"><td class="num" data-label="Dòng">${esc(r.row)}</td><td class="wrap" data-label="Mã L8">${esc(r.l8Text)}</td>
      <td class="wrap" data-label="Nội dung">${esc(r.title)}<span class="muted-sub">${esc(r.group)}</span></td>
      <td class="num" data-label="Số tiền">${noAmount ? '—' : spMoney(r.amountNet)}</td>
      <td data-label="Lựa chọn"><select data-fad-act aria-label="Lựa chọn cho dòng ${esc(r.row)}">${Object.keys(BP_FAD_ACT).map(opt).join('')}</select></td>
      <td data-label="Đích">${c.action === 'ico' ? `<select data-fad-target aria-label="Dòng ICO nhận số của dòng ${esc(r.row)}">${uiOption('', '— Chọn —', '')}${lineOpts}</select>` : ''}</td></tr>`;
  }).join('');
  box.innerHTML = `<table class="data-table table-stack bp-fad-table"><thead><tr><th class="num">Dòng</th><th>Mã L8</th><th>Nội dung</th><th class="num">Số tiền</th><th>Lựa chọn</th><th>Đích</th></tr></thead>
    <tbody>${rows || uiEmptyRow(6, 'Không có dòng nào.')}</tbody></table>`;
  box.querySelectorAll('[data-fad-target]').forEach(sel => { sel.value = f.rows[sel.closest('[data-fad-row]').dataset.fadRow].target[0] || ''; });
  box.scrollTop = top;
  bpFadSync(body);
}

/* Why the import button is off (empty = ready). */
function bpFadProblem() {
  const f = bpFad, pv = f.pv;
  if (pv.errors.length) return 'File có lỗi — sửa file rồi chọn lại.';
  if (!pv.unit) return 'Chọn đơn vị của file.';
  const open = pv.rows.filter(r => f.rows[r.row].action === 'ico' && !f.rows[r.row].target.length).length;
  if (open) return `${open} dòng chọn “${BP_FAD_ACT.ico}” nhưng chưa chọn dòng ICO.`;
  const g = pv.groups.find(x => !f.cats[x.name] && pv.rows.some(r => r.group === x.name && f.rows[r.row].action === 'fad'));
  if (g) return `Chọn loại chi phí cho nhóm “${g.name}”.`;
  if (pv.scaleWarning && !f.confirm) return 'Tick xác nhận tổng FAD lệch kế hoạch.';
  return '';
}

function bpFadSync(body) {
  if (!bpFad.pv) return;
  const why = bpFadProblem();
  body.querySelector('[data-fad-commit]').disabled = !!why;
  body.querySelector('[data-fad-hint]').textContent = why;
}

async function bpFadCommit(dlg, body) {
  const f = bpFad, pv = f.pv, p = bpState.plan;
  const choices = { sha256: pv.sha256, rowVersion: pv.rowVersion, unit: pv.unit, confirmScale: f.confirm,
    categories: Object.fromEntries(Object.entries(f.cats).filter(([, v]) => v)),
    rows: Object.fromEntries(pv.rows.map(r => [String(r.row), { action: f.rows[r.row].action, target: f.rows[r.row].action === 'ico' ? f.rows[r.row].target : [] }])) };
  const btn = body.querySelector('[data-fad-commit]'); btn.disabled = true;
  uiSetStatus('#bpFadMsg', 'Đang nhập…', '');
  try {
    const fd = new FormData(); fd.append('file', f.file); fd.append('choices', JSON.stringify(choices));
    const r = await api.spendPlans.importFadCommit(p.id, { body: fd });
    bpState.plan = r; bpState.list = await api.spendPlans.listPlans();
    dlg.close(); bpRender();
    const s = r.imported;
    bpMsg(`Đã nhập: thêm ${s.added}, ghi vào ${s.updated} dòng ICO, bỏ qua ${s.skipped}, thay ${s.replaced}${s.reset ? `, trả ${s.reset} dòng ICO về số tự tính (mã L8 đổi đích)` : ""}.`, true);
  } catch (err) {
    uiSetStatus('#bpFadMsg', err.status === 409 ? `${err.message} Chọn file và xem trước lại.` : err.message, 'error');
    btn.disabled = false;
  }
}
