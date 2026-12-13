# P1c-2d: nội dung khung chi tiết đồng nhất (critique 28/40 → ≥ 36)
## Mục tiêu
Một kiểu đầu khung + một thanh hành động cho mọi trang P1c-2, và khôi phục số liệu / nhãn bị mất. Chạy SAU P1c-2c.
## Bối cảnh
- Critique 13/12 (.impeccable/critique/2026-12-13T01-58-24Z__frontend-js-views-infra-js.md), Gate 2 P1c-2 (CHALLENGES).
- MASTER §6; quy tắc 6 (glyph + nhãn, `uiTag` cho nhãn trung tính), 9 (IP), 12 (không code chết).
## Phạm vi
- Được sửa: frontend/js/ui.js (chỉ thêm helper đầu khung), views {infra,contention,backup_appliance,dr,dc_assets,xcheck,spend_plan,spend_quote}.js,
  frontend/css/modules.css (cuối file) + marks.css (xoá luật chết), backend/app/dc_assets.py (+ test), design-system/ico/MASTER.md §6.
## Yêu cầu
1. **Đầu khung chung**: helper `uiDetailHead(title, sub, pillHtml)` trong ui.js → tiêu đề `panel-title` (role heading, aria-level hợp lệ, không nhảy cấp — detector báo skipped-heading ở 5 trang), dòng phụ muted (vCenter / nguồn), pill ở dòng riêng, khoảng cách với `sp-dl` rõ (lý do của datastore không dính vào "Đã dùng"). Dùng ở mọi trang P1c-2, kể cả Flex (tiêu đề "<node> · <linh kiện>") và Finance (bỏ H3 22 px trong khung).
2. **Thanh hành động chung**: mọi nút của khung nằm trong `.hm-d-actions` (sticky đáy trên điện thoại). dc: Quyết định / Sửa ở thanh; "Xoá thiết bị" tách xa (spacer, kiểu nút nguy hiểm sẵn có), xcheck: Bỏ qua / Đã xử lý; plan / NCC: Sửa.
3. **Datastore**: thêm "Thẻ datastore" (`uiEntityHref` / `#/entity` cho datastore — xem cách search dẫn tới datastore) và "Kiểm tra trước thay đổi" (`#/incidents/prechange` với tham số datastore mà prechange.js đọc). Alarm: nhãn nút có động từ ("Mở datastore …", "Mở thẻ host").
4. **Nghẽn** (F5, critique): khung có `sp-dl` số hiện tại của dòng (ready %, co-stop %, độ trễ, balloon MB, swap MB, vCPU, IP VM) trước biểu đồ; ẩn chọn 7 / 30 ngày khi < 2 điểm; host lên trước VM hoặc có tiêu đề nhóm "Host" / "VM" (F11); câu tiêu đề khớp thứ tự.
5. **Nhãn mức trên dòng** (F6, critique P2): mọi `hm-r` có chữ mức khi level ≠ ok hoặc `sr-only` cho glyph; dr: mức quan trọng ghi rõ "Quan trọng mức 1", `na → lv-na`; plan: dòng không cảnh báo dùng `lv-na`, có cảnh báo thì `hm-r` ghi cảnh báo đầu ("Thiếu nhà cung cấp"…); NCC: trạng thái NCC là `uiTag`, không glyph `lv-ok`.
6. **Thiết bị DC thiếu ngày** (critique P1): backend `dc_assets.evaluate` trả thêm `noData: True` khi thiếu ngày đưa vào sử dụng và mức vẫn ok (không đổi level, không đổi Inbox); dòng / khung hiện `lv-na` + `uiTag('Chưa đủ dữ liệu')` thay pill AN TOÀN. Test backend có số cụ thể.
7. **DR khung**: bảng VM trong khung không bị cắt ở 528–580 px (bỏ cột "Số bản" vào dòng phụ hoặc xếp dọc khi hẹp).
8. **Xcheck** (F9): gom theo quy tắc theo lần xuất hiện đầu, tiêu đề nhóm không lặp; dòng của quy tắc IP lấy IP làm tiêu đề, máy ở dòng phụ.
9. **NCC** (F7): `vdState.sel = id` trước `await`, bỏ kết quả cũ; không `uiShowFirst` khi có link `?vendor=` đang chờ. Plan ghi `?line=` và NCC ghi `?vendor=` vào URL khi chọn (link chia sẻ được); vào trang với tham số đó chọn đúng dòng.
10. **Dọn** (F8, F12): xoá `.dc-table…` (marks.css:194-210), `.xc-group…` (modules.css:1265-1267) nếu không còn dùng (grep); sửa câu "cột xu hướng hiện khi đủ lịch sử" (infra.js:182).
11. **Flex**: chuỗi nguồn thô ("Trạng thái (State) / Status: Not Present") — nhãn tiếng Việt, giá trị nguồn để `mono` sau nhãn.
12. MASTER §6: ghi quy ước đầu khung + thanh hành động + mặc định chọn dòng đầu + Finance có tham số URL.
## Tiêu chí hoàn thành
- [ ] `node --check`; 4 test frontend + test dc_assets pass; `python -m pyflakes backend/app/dc_assets.py`.
- [ ] `detail_audit.js` toàn bộ PAGES pass; `ui_audit.js` 1440 + 390 = 0 finding (sau chỉnh cuối).
- [ ] Ảnh `.vibe/shots/p1c2d-<trang>-{1440,390}.png` sau khi chọn dòng, mỗi trang.
## Bẫy
- Hook Impeccable chạy sau mỗi lần sửa: lỗi thật thì sửa.
- Không chạy git stash/checkout/commit, không in biến môi trường.
