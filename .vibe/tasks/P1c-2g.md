# P1c-2g: sửa P1/P2 của critique lần 4 (chốt P1c-2)
Chủ sản phẩm chọn: sửa P1/P2 rồi tạo PR; gọn khung app trên điện thoại tách PR riêng.
Critique: .impeccable/critique/2026-12-13T04-49-15Z__frontend-js-views-infra-js.md
## Phạm vi
ui.js, views {dc_assets,contention,backup_appliance,spend_plan,spend_quote}.js, modules.css (cuối), detail_audit.js nếu cần.
## Yêu cầu
1. [P1] DC (`dc_assets.js:~51`): kết luận không được AN TOÀN khi có thiết bị `noData`. Mọi thiết bị noData → THEO DÕI (`warn`) + câu "N thiết bị chưa có ngày đưa vào dùng — chưa đánh giá được vòng đời"; một phần noData → mức theo các thiết bị còn lại nhưng thêm ý đó vào kết luận.
2. [P1, phần trong trang] Flex: dải nguồn + nút PDF / Excel không đứng trên kết luận — chuyển vào đầu panel / sau card (`uiListPage`). Kế hoạch năm sau: kết luận đứng trước card kế hoạch; card kế hoạch (Thông số / Gửi duyệt / Xoá nháp) gọn thành một hàng đầu panel, trên điện thoại hành động phụ vào menu "…" sẵn có nếu có, không thì một hàng nút nhỏ.
3. [P2] Trước / Sau (`ui.js:~79-87`): `disabled` + `aria-disabled` ở dòng đầu / cuối, cập nhật mỗi lần chọn dòng.
4. [P2] Số lặp: contention — bỏ lý do trùng số chính (Ready x%) ở dòng và head; Flex — kết luận tóm tắt ("Node …: N linh kiện lỗi (M vượt ngưỡng)"), không chép từng dòng; NCC — "Sửa hồ sơ" chỉ một chỗ (giữ ở thanh hành động, dòng "Chưa khai" chỉ liệt kê).
5. [P3 nhanh] NCC: thiếu tên viết tắt không nâng kết luận lên THEO DÕI (giữ `ok`, để là một ý). Kế hoạch: mã OPX trong khung là link (cơ chế `spRefLink` như NCC), không lặp ở dòng phụ + Nguồn.
## Tiêu chí hoàn thành
- [ ] node --check; `python -m pytest tests/test_frontend_*.py tests/test_report_center.py tests/test_api_catalog.py -q` pass; check_api_usage OK.
- [ ] detail_audit toàn bộ PAGES pass; ui_audit 1440 + 390 = 0 — chạy SAU chỉnh cuối, dán output.
## Bẫy
Không git stash/checkout/commit, không in biến môi trường; tắt demo của bạn (cổng ≠ 8770). Không đổi theme qua prefs.
