# P1c-2e: critique lần 2 (28/40) → ≥ 36
## Bối cảnh
Critique 2 lưu ở .impeccable/critique/ (mới nhất, infra-js). Ảnh `.vibe/shots/crit2-a-*.png`. Dùng cơ chế P1c-2c/2d có sẵn (uiDetailHead, uiDetailActions, uiSheet*, uiSelHash, uiListPick). Sửa đúng gốc ở ui.js khi lỗi chung.
## Phạm vi
ui.js, api.js nếu cần, views {infra,contention,backup_appliance,dr,dc_assets,xcheck,spend_plan,spend_quote}.js, modules.css (cuối) / marks.css, MASTER §6, detail_audit.js.
## Yêu cầu
1. **Một kiểu sheet cho Tài chính** (P1-1): nhánh điện thoại của `uiPaneOrDialog` (`#spDialog.ui-sheet-dlg`) dùng `uiDetailHead` + `uiDetailActions` (thanh dính đáy, cùng luật `.hm-d-actions`), focus nút về danh sách khi mở và trả focus về dòng khi đóng, nút "Về danh sách" cùng căn lề với `.hm-back`. Tiêu đề không phải "CODE — tên" kiểu dialog.
2. **Link sâu trên điện thoại = luôn mở sheet** (P1-2): một quy tắc trong ui.js — trang vào với tham số chọn trong URL thì mở; chỉ `uiListPick` (không có tham số) để sheet đóng. Sửa `#/health?ds=` (infraSyncUrl xoá ds trước khi mở), `#/capacity/contention?sel=`, `#/procure?vendor=`. Sửa comment ui.js:146 cho khớp. detail_audit cột (g) phải lặp đủ 9 link ở 390 px (kể cả ?ds= và ?vendor=) và FAIL khi không mở.
3. **Danh sách lên trên** (P1-3): ở Flex (backup_appliance), Kế hoạch năm sau, Nghẽn, DR đặt khối danh sách → chi tiết ngay sau khối kết luận; KPI / biểu đồ / sơ đồ / bảng appliance / form cấu hình xuống dưới (hoặc `<details>` đóng mặc định nếu dài). Màn rộng có tham số chọn thì cuộn split vào tầm nhìn một lần.
4. **Đầu khung nhất quán** (P2-4): Flex — mức ở timeline là `uiTag` trung tính hoặc ghi rõ "mức sự kiện", không mâu thuẫn pill đầu khung; NCC — dòng phụ là tên viết tắt (bỏ nếu rỗng), không chữ "NCC"; Plan — đầu khung có chữ mức / cảnh báo đầu; Nghẽn — "Mở thẻ VM/host" là nút trong thanh hành động như datastore, tiêu đề không phải link. Alarm: bỏ "Đỏ trên vCenter" lặp pill.
5. **Bớt "—"** (P2-5): helper trong ui.js cho `sp-dl` bỏ trường rỗng và thêm một dòng "Chưa khai: a, b, c" (+ nút Sửa nếu có quyền); ghép chuỗi bằng `filter(Boolean)` trước `join(' · ')` (DC "SN · asset tag", "Đưa vào dùng"); DR dòng hết dấu "·" thừa (`uiRowLevel('ok')` trả '' hoặc lọc), dòng DR ≤ 3 dòng.
6. **Nghẽn 1 điểm**: khi chỉ 1 lần đọc vẫn hiện CPU ready / co-stop (giá trị hiện tại có thì in, không thì "chưa đo").
7. **Nhỏ**: Flex nhãn tiếng Việt cho State/Status/Slot/Present (giá trị nguồn để `mono` sau nhãn); NCC dòng "N nhà cung cấp chưa có tên viết tắt" không lệch hàng với ô Tìm (MASTER Same Row); dòng NCC đầu trên điện thoại không tô xám khi chưa mở; datastore tách "Trống" thành trường riêng; `.bka-encl` không thành thẻ lồng thẻ (bỏ viền/bóng thừa trong panel); câu `panel-sub` / `muted-sub` quá dài ở contention, dr, dc rút ≤ ~90 ký tự.
## Tiêu chí hoàn thành
- [ ] node --check; `python -m pytest tests/test_frontend_*.py tests/test_report_center.py tests/test_api_catalog.py -q` pass; check_api_usage OK.
- [ ] detail_audit.js toàn bộ PAGES pass (g lặp 9 link), ui_audit.js 1440 + 390 = 0 — chạy SAU chỉnh cuối, dán output.
- [ ] Ảnh `.vibe/shots/p1c2e-<trang>-{1440,390}.png` sau chọn dòng.
## Bẫy
Khoá localStorage theme là `vco.theme`; đổi theme ghi lên /api/me/prefs — trả lại "system". Chạm dòng ở 390 px: cuộn dòng vào giữa trước (thanh tab đáy). Không git stash/checkout/commit, không in biến môi trường, tắt demo của bạn.
