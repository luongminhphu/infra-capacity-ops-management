# BW-4: Frontend Wizard trên chi tiết Opex / Capex

## Mục tiêu
Chi tiết một dòng Opex / Capex trở thành không gian làm việc theo bước. Đầu chi tiết có thanh bước, nút chính duy nhất "Bước tiếp: …", khối "Liên quan" và hồ sơ chứng từ ngay tại chỗ. Hàng danh sách hiện "Bước n/N · tên bước". Kèm sửa lỗi deep link và hộp thoại (D11).

## Bối cảnh cần biết
- PLAN `.vibe/PLAN-budget-wizard.md`: D1–D3, D10, D11. CHALLENGES C-82 (luật bước), C-83 (hợp đồng kế thừa).
- Backend (BW-1 đã commit, `backend/app/spend/workflow.py`):
  - `GET /api/spend/opex/{code}` và `GET /api/spend/capex/{code}` có thêm:
    - `workflow = {steps:[{key,label,state,note}], current, index, total, label, next, note}`
      - `state` ∈ `done | current | todo | optional | warn`.
      - `next = {label, action, code, role}` hoặc `null`; `action` ∈ `ct-new | ct-goto | cpx-approve | renew`.
    - `refs = {proposals:[{code,status,statusLabel,imported}], quotes:[{code,title,status}], projects:[{code,name}], planLines:[{fiscalYear,version,planStatus,title,applied}]}`.
  - Danh sách `GET /api/spend/opex` và `GET /api/spend/capex`:
    - mỗi item có `step = {key,label,index,total,next}`;
    - có tham số `step=<key>` để lọc theo bước.
- Quy tắc CLAUDE.md:
  - 5: tiếng Việt có dấu, code tiếng Anh.
  - 6: MASTER — một nút chính mỗi pane, trạng thái glyph + nhãn, không hard-code màu; dùng token trong `tokens.css`.
  - 7: escape mọi chuỗi bằng `esc()`.
  - 12: tái dùng helper, CSS thêm vào cuối `modules.css`, không tạo file vá.
- Skill: `web-layout` (đọc SKILL.md), MASTER `design-system/ico/MASTER.md`.

## Phạm vi
- Được sửa:
  - `frontend/js/ui.js` (thêm `uiFlow`);
  - `frontend/js/views/spend.js` (chi tiết Opex, hàng danh sách, deep-link race);
  - `frontend/js/views/spend_capex.js` (chi tiết Capex, hàng danh sách);
  - `frontend/js/views/spend_docs.js` (dùng `uiFlow` thay `.db-flow`, `dbOpenUpload({link})`);
  - `frontend/js/views/spend_contract.js` (chỉ để đóng hộp thoại khi bấm mã OPX / CPX);
  - `frontend/css/modules.css` (cuối file; đổi `.db-flow` → `.ui-flow` dùng chung).
- KHÔNG sửa: backend, `core.js`, `routes.js`, các view không liên quan. Không đụng khối "Nhập dữ liệu cũ", Tổng quan, Ngân sách năm sau (để BW-5).

## Yêu cầu chi tiết
1. **`uiFlow(steps, {label})` trong `ui.js`**
   - Trả `<ol class="ui-flow" aria-label="…">`, mỗi bước một `<li>`. Class theo `state`: `done`, `cur` (cho current), `opt`, `warn`, `todo`.
   - Bước current có `aria-current="step"`.
   - Mỗi bước có glyph và nhãn chữ, không chỉ màu: ✓ cho done, ! cho warn, "tuỳ chọn" (`muted`) cho optional.
   - `note` hiện dạng chữ nhỏ dưới nhãn, hoặc trong `title` / `sr-only`.
   - Chuyển CSS `.db-flow` thành `.ui-flow` và cho `spend_docs.js` dùng `uiFlow`; giao diện Hồ sơ chứng từ giữ nguyên.
   - Ở 390 px thanh bước được cuộn ngang trong chính nó (`overflow-x:auto`), trang không cuộn ngang. Hoặc xuống dòng gọn — chọn cách đạt `ui_audit`.
2. **Chi tiết Opex (`spOpenDetail`)**
   - **Thanh bước:** ngay dưới `sp-detail-head`. Có `workflow.note` thì hiện bằng `uiNote(note, 'warn')`.
   - **Nút chính "Bước tiếp: <next.label>"**
     - Đặt trong actions, class `btn-primary`; chỉ hiện khi `next` có và `spCan(next.role)`.
     - Theo `action`:
       - `ct-new` → `ctOpenCreate({kind:'opex', code, title})`, giống `data-ct-new-for` sẵn có;
       - `ct-goto` → `ctOpenDetail(next.code)`;
       - `renew` → `spOpenRenew(it)`.
     - Nút "Gia hạn" hiện có chỉ còn là `btn-primary` khi không có "Bước tiếp"; ngược lại hạ thành `btn-secondary`. Mỗi pane chỉ một nút chính.
   - **Khối "Liên quan"** (`<h4 class="sp-h">Liên quan</h4>`):
     - Liệt kê tờ trình, gói báo giá, dòng kế hoạch năm sau.
     - Mã tờ trình và báo giá bấm được qua `spOpenLink` hoặc cơ chế `data-*` sẵn có. Đọc `spOpenLink` và `SP_LINK_RE` ở đầu `spend.js` để biết dạng link.
     - Dòng kế hoạch: "FY 2027 · v2 · <title>" kèm `uiTag('Đã áp dụng')` nếu `applied`.
     - Trống hết thì ẩn khối.
   - **Hồ sơ chứng từ:**
     - Thêm `dbLinkedBlock('opex', it.id)` rồi gọi `dbHydrate(pane)`. Xem Capex / hợp đồng đang gọi thế nào; cần `uiRequire('spend_docs')` nếu module chưa nạp.
     - Thêm nút "Tải hồ sơ cho mục này" (editor) → `dbOpenUpload({link: {opexId: it.id}})`.
     - Sửa `dbOpenUpload` nhận `{link}`: sau khi tạo bundle, nếu có `link` thì gọi API lưu liên kết sẵn có (đọc `save_links` / endpoint `/api/doc-bundles/{code}/links` trong `routers/spend_docs.py` để đúng body). Gọi không tham số thì hành vi cũ giữ nguyên.
   - **Thứ tự body:** thanh bước → head/dl → mô tả → `spExecHtml` → Liên quan → Hồ sơ chứng từ → Thiết bị → File đính kèm → Lịch sử. Không thêm mục rời rạc khác.
3. **Chi tiết Capex (`cpxOpenDetail`)**
   - Thanh bước, "Bước tiếp" và "Liên quan" (thêm `projects`) như Opex.
   - `cpx-approve` → bấm vào nút duyệt / chuyển trạng thái sẵn có của Capex; đọc code để tìm nút đúng.
   - Capex đã có `dbLinkedBlock` thì giữ.
4. **Hàng danh sách**
   - Opex (`spRenderPage` `row`) và Capex (`cpxRender`): thêm dòng phụ "Bước n/N · <label>" khi `step.index`; khi hoàn tất thì "Hoàn tất".
   - Dùng `uiTag` hoặc `muted-sub`, không thêm màu mới.
5. **D11**
   - Deep-link race: `spOpenDetail` giữ `spState.openSeq` tăng mỗi lần gọi; sau `await apiRequest` nếu seq đã đổi thì `return`. Trong `spRenderPage`, khi URL có `?code=` (xem cách `SP_LINK_RE` / route truyền code) thì ưu tiên code đó, không mở dòng đầu đè lên.
   - Hộp thoại hợp đồng mở trên Opex (`spend_contract.js`): khi bấm mã OPX / CPX trong hộp thoại thì đóng `$('#spDialog')` trước khi mở chi tiết Opex / Capex.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_report_center.py tests/test_spend_workflow.py -q` pass (không đổi backend).
- [ ] Không lỗi cú pháp: `node --check` cho mọi file JS đã sửa.
- [ ] Demo:
  - Chạy `.claude/skills/web-layout/scripts/run_demo.sh` theo SKILL.md của web-layout; seed dữ liệu ngân sách bằng `$S/seed_budget.js` nếu có, với `S=/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`. Mật khẩu demo đọc từ file `$S/demo_pass` bên trong script, **không in ra**.
  - Mở `#/budget/opex` và `#/budget/capex` ở 1440 và 390 px.
  - Chụp ảnh vào `$S/bw4-*.png` (deviceScaleFactor 1).
  - Chạy `ui_audit.js` không có lệch hàng / cắt chữ / cuộn ngang mới.
- [ ] Deep link `#/budget/opex?code=<mã dòng thứ 3>` mở đúng mã đó trên desktop.
- [ ] Hook Impeccable sau mỗi lần sửa: lỗi thật thì sửa.

## Ghi chú / bẫy
- `spend_docs.js` nạp qua `uiRequire`; kiểm `typeof dbLinkedBlock === 'function'` hoặc `await uiRequire(...)` theo mẫu sẵn có ở Capex / hợp đồng.
- `ctOpenCreate` / `ctOpenDetail` nằm ở `spend_contract.js`, đã có mẫu `typeof … === 'function'`.
- Không commit. Báo cáo: file đã sửa, ảnh chụp, kết quả audit, sai lệch so với brief.
