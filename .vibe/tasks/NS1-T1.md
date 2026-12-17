# NS1-T1: NCC tuỳ chọn khi Opex Dự kiến — backend
## Mục tiêu
Khoản Opex trạng thái `planned` lưu được với `vendor_id` NULL; NCC bắt buộc khi khoản `active` và khi tạo hợp đồng gắn Opex; Áp dụng kế hoạch không bỏ dòng thiếu NCC.
## Bối cảnh cần biết
- Quyết định: D-NS1…D-NS8 ở `.vibe/PLAN.md` mục "# PLAN NS" (đọc kỹ). Challenge Gate 1: `.vibe/CHALLENGES.md` mục NS-1 (F1–F5, Q2).
- Quy tắc CLAUDE.md: 4 (schema an toàn, 2 pod song song), 5 (thông báo tiếng Việt có dấu, code tiếng Anh), 11 (test số liệu cụ thể), 12 (gọn, không code chết).
- Skill: `spend-module`.
## Phạm vi
- Được sửa: `backend/app/spend/models.py` (OpexItem), `backend/app/database.py` (ensure_schema), `backend/app/spend/service.py`,
  `backend/app/routers/spend_contracts.py`, `backend/app/spend/budget_plan.py`, `backend/app/spend/importer.py`, `backend/app/dc_assets.py` (chỉ `opex_links`),
  test mới `backend/tests/test_spend_vendor_optional.py` (dùng fixture / helper sẵn có của các test spend khác, xem `backend/tests/test_spend*.py`).
- KHÔNG sửa: frontend, tài liệu, Capex (CapexItem, nhánh capex của hợp đồng), mọi client nguồn dữ liệu.
## Yêu cầu chi tiết
1. Model: `OpexItem.vendor_id` `nullable=True`; thêm `CheckConstraint("vendor_id IS NOT NULL OR status <> 'active'", name="ck_opex_vendor_active")` vào `__table_args__` (ensure_schema tự thêm CHECK NOT VALID + VALIDATE).
2. `database.py`: thêm `("opex_items", "vendor_id")` vào vòng PG `DROP NOT NULL` có sẵn (cạnh `report_archive.content`), idempotent, chỉ khi cột còn NOT NULL.
3. `service.resolve_vendor(db, data, user, request, required=True) -> Optional[int]`: `required=False` và không có vendorId / vendorName (rỗng sau strip) → None. Người gọi khác giữ hành vi cũ (mặc định True).
4. `apply_fields`: trạng thái sau lưu = `data["status"] or "active"` khi creating, ngược lại `item.status`; gọi `resolve_vendor(..., required=(status == "active"))`. Lưu ý thứ tự: hiện `item.status` được gán cuối hàm khi creating — tính `status` trước. Thông báo khi thiếu: "Chọn nhà cung cấp cho khoản đang hiệu lực." field `vendorName`.
5. Helper `ensure_vendor_for_active(db, item, user, request)` trong service.py: nếu `item.vendor_id` None → lấy tập `Contract.vendor_id` (khác NULL) của các hợp đồng có `opex_id == item.id`; đúng một giá trị → gán `item.vendor_id` + audit `spend.opex.vendor_from_contract`; ngược lại `HTTPException(409, "Chọn nhà cung cấp cho khoản trước khi chuyển sang Đang hiệu lực.")`. Gọi trong `transition` khi target == "active" (trước khi đổi status) và trong `unmark_renewed` khi `status == "active"`.
6. `create_contract` (nhánh Opex): sau khi xét báo giá + nhập tay, nếu `c.vendor_id` None → 400 "Chọn nhà cung cấp cho hợp đồng." field `vendorName`. Không ghi ngược NCC về khoản Opex. Nhánh Capex giữ nguyên.
7. `budget_plan.apply`: bỏ nhánh `if l.vendor_id is None: skipped`. Truyền `vendorId` None vào `service.create` (status planned → hợp lệ). Sửa docstring / comment liên quan nếu có câu "thiếu nhà cung cấp".
8. `importer.py` Opex (D-NS6, F3): bỏ lỗi "Thiếu nhà cung cấp" lúc parse; ở vòng lặp cuối nơi trạng thái được chốt (~l.392-401), dòng không NCC mà trạng thái ≠ planned → thêm lỗi "Thiếu nhà cung cấp (bắt buộc khi khoản đang hiệu lực / đã gia hạn)" và đổi action sang lỗi như các lỗi khác ở đó (đọc code để theo đúng cơ chế). Không đưa dòng có `vendorName` rỗng vào ghép chuỗi gia hạn (`chains`). Chống trùng với khoản đã lưu: dòng `not vendorName` khớp khoản đã lưu có `vendor_id IS NULL` cùng (title chuẩn hoá, start_date); dòng có NCC mới (vendorId None nhưng vendorName có) KHÔNG khớp khoản không NCC.
9. `dc_assets.opex_links`: `.join(SpendVendor, …)` → `.outerjoin(...)`; kiểm phía đọc xử lý tên NCC None (đã `or "—"` theo critic, xác nhận).
10. Test (`test_spend_vendor_optional.py`), mỗi ca số liệu cụ thể:
   - tạo planned không NCC → 200/201, `vendorId` None; tạo active không NCC → 400.
   - confirm planned không NCC, không hợp đồng → 409; có một hợp đồng có NCC → 200 và khoản nhận NCC đó; hai hợp đồng hai NCC khác → 409.
   - reactivate stopped không NCC → 409.
   - tạo hợp đồng gắn Opex không NCC, không nhập NCC → 400; có vendorName → tạo được, Opex vẫn `vendor_id` None.
   - apply kế hoạch đã duyệt có dòng opex `vendor_id` None → sinh Opex planned (không có trong `skipped`).
   - importer: dòng Dự kiến không NCC → hợp lệ; dòng Đang hiệu lực không NCC → lỗi; dòng NCC mới "ABC" không bị coi trùng khoản không NCC cùng tên + ngày.
   - `dc_assets.opex_links` trả khoản planned không NCC có serial.
   - báo cáo chi phí (`spend/report`) hàng có vendor "—"; xuất tờ trình (payload `nha_cung_cap`) với khoản không NCC không in "None" (Q2) — tìm test tờ trình sẵn có để dựa vào.
   - DB: ghi trực tiếp OpexItem status active vendor_id None rồi flush → IntegrityError (SQLite create_all có CHECK).
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_spend_vendor_optional.py -q` pass
- [ ] `/home/user/venv/bin/python -m pytest tests -q -k "spend or budget or import or dc_asset or contract or proposal"` pass
- [ ] `/home/user/venv/bin/python -m pyflakes` các file .py đã sửa sạch
## Ghi chú / bẫy
- Python: dùng `/home/user/venv/bin/python` (3.12). Không chạy toàn bộ suite (18 phút) — Opus chạy.
- `bump_version` là optimistic lock; khi gán NCC trong helper đang trong `transition` (đã bump) không bump thêm.
- Không commit. Báo cáo kèm output lệnh.
