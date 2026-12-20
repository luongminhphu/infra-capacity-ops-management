> **Uỷ quyền chủ SP 21/12 00:00 (thẻ quyết định):** DX-13, DX-4, DX-5, DX-9, DX-6 — mỗi PR tự merge khi kiểm chứng đủ (pytest, Gate 2, /simplify, /security-review). DX-7, 8, 10, 11, 12 bỏ; DX-14 chờ dữ liệu Zabbix.

# PLAN DX-6 — Vòng đời → ngân sách khép vòng (21/12)
## Mục tiêu
Từ "máy 6 năm tuổi" đi thẳng tới "kế hoạch thay thế KH-2027 → Capex CPX-… (đã duyệt, x đ, báo giá / hợp đồng) → máy mới ở tủ A-02 U20" mà không tra tay. Giải quyết L6 trong `/mnt/project-files/dcim-redesign/de-xuat.md`.
## Ngoài phạm vi
- Tự tạo thiết bị mới khi Capex nghiệm thu (thiết bị mới vẫn nhập tay / Excel như hiện nay).
- Liên kết CI `replaces` trong sổ CI (xem D4) và đưa thay thế vào phép lan `impact.reach`.
- Tờ trình do AI viết: không đổi prompt / mẫu tờ trình.
- Showback vật lý (DX-7), giữ chỗ gắn Capex (DX-8): đã bỏ.
## Ràng buộc & quyết định
- D1 (Q1 Gate 1) Một bảng nối `capex_asset` (`id`, `project_id` FK capex_projects CASCADE, `asset_id` FK dc_assets CASCADE, `role` CHECK IN ('replaced','new'), `created_at`, `created_by`, UNIQUE(project_id, asset_id, role), index asset_id). `replaced` = thiết bị cũ Capex thay; `new` = thiết bị mua theo Capex. Cũ ↔ mới suy qua Capex (N:M, "3 cũ → 2 mới"). Không thêm cột `dc_assets.replaces_id`, không thêm quan hệ CI `replaces` (phải đổi CHECK `ck_ci_link_relation` + loại khỏi mọi phép lan; lợi chỉ là một dòng hiển thị). Registry sao lưu nhóm `spend` (mode replace, sau `capex_projects` + `dc_assets`).
- D2 (F3) Helper duy nhất `dc_assets.plan_line_asset_ids(db, lines) -> {line_id: [asset_id]}` (một truy vấn cho mọi dòng): phần tử `assetId` còn tồn tại → dùng; không có thì serial qua `usable_serial` → `serial_key`, ưu tiên dòng chưa `removed`, vẫn > 1 hoặc 0 → bỏ qua (trả kèm danh sách bỏ qua). `plan_suggestions` thêm `assetId` vào `planAssets` dòng replace, gồm cả thiết bị không serial (`serial: None`). F8: lần refresh đầu đánh dấu dòng replace nháp "updated" — chấp nhận, ghi PR.
- D3 `budget_plan.apply`: dòng `source = replace` (capex) → ghi `capex_asset(role='replaced')` theo D2 (thiết bị đã thanh lý vẫn ghi — lịch sử, Q2); serial bỏ qua → `out["skipped"]` "x thiết bị không ghép được". Dòng đã áp dụng trước bản này (F4): không backfill tự động — Deferred (tính năng áp dụng kế hoạch mới có từ 17/12; khối Capex cho thêm tay).
- D4 (F1, F6) Sửa tay trên chi tiết Capex: khối *Thiết bị thay thế* (role replaced) + *Thiết bị mới* (role new). `PUT /api/spend/capex/{code}/assets` body `{role, add: [ids], remove: [ids]}` (Chi phí editor, dự án `closed` → 409). Chỉ kiểm id **thêm mới**: tồn tại, không phải thành phần trong (`is_component`); thiết bị đã thanh lý được thêm (lịch sử); id gỡ không kiểm; một thiết bị không vừa `replaced` vừa `new` trong cùng Capex; ≤ 200 mỗi vai. Audit `spend.capex.assets` {code, role, add, remove}. `_detail` trả `assets: {replaced: [...], new: [...]}` (id, deviceId, model, serial, removed, rackName / U, tuổi tháng) qua một hàm `capex_assets(db, project_ids)` dùng chung.
- D5 (F5) Hồ sơ 360° khối `lifecycle` dựng theo nhánh ở backend:
  - Mọi người: `replacedBy` (thiết bị `new` của các Capex có máy này là `replaced`: id, deviceId, tủ / U), `replaces` (ngược lại), cờ `inPlan` / `hasCapex` (bool). Không mã kế hoạch / mã Capex / trạng thái / tiền.
  - Có `_spend_ok`: thêm `plans` (dòng replace chứa máy này — chỉ phiên bản mới nhất mỗi năm tài chính; KH-năm-v, trạng thái kế hoạch, `amountGross` của cả dòng + `deviceCount` của dòng, `appliedCode`) và `capex` (mã, tên, trạng thái, tổng gross cả dự án, `deviceCount` replaced, số báo giá / hợp đồng). Nhãn UI "cả dòng, N thiết bị" / "cả dự án".
  - Test assert JSON thô không có khoá `plans` / `capex` và không chứa chuỗi `CPX-` / `KH-` khi không quyền.
- D6 Báo giá / tờ trình gắn Capex: chi tiết trả `capexAssets` {replaced, new} (chỉ id / deviceId / model) qua `capex_assets`; frontend dòng "Thay cho N thiết bị · mua mới M thiết bị" có link `#/dcim/devices?id=`. Không đưa vào prompt / mẫu AI tờ trình (A4: kiểm `proposal_doc` không nhận dict chi tiết).
- D7 Khung chi tiết thiết bị (`listing`): `replacedBy` / `replaces` (deviceId) cho mọi người, một truy vấn gom; không mã Capex.
- D8 Thiết bị cũ đã có máy thay: không tự đổi trạng thái — chờ thẻ quyết định chủ SP (đề xuất giữ nguyên, hiện "Đã có máy thay: …").
- D9 (F2) Nhập lại Excel đổi tên: thiết bị có dòng `capex_asset` cũng carry (mở rộng điều kiện carry), `apply` repoint `capex_asset.asset_id` sang dòng mới (cạnh repoint `parent_id`), bỏ trùng UNIQUE. Test.
- D10 (F7) `delete_asset` xoá dòng `capex_asset` của nó (ghi mã Capex bị gỡ vào audit `dc_assets.delete`); xoá Capex xoá dòng nối trong code (SQLite demo không thực thi CASCADE).
- D11 (A3) Khôi phục file sao lưu cũ không có `capex_asset` → bảng rỗng, không lỗi (test).
## Tiêu chí hoàn thành
- [x] `tests/test_dc_lifecycle.py`: `plan_line_asset_ids` (assetId / serial rác / trùng serial ưu tiên chưa thanh lý / mơ hồ bỏ qua); apply dòng replace → `capex_asset` đủ, bỏ qua vào `skipped`; PUT assets (thêm / gỡ, thành phần → 400, thanh lý thêm được, gỡ máy đã thanh lý được, cùng máy hai vai → 400, đóng → 409, viewer → 403, audit); hồ sơ 360° `lifecycle` có / không quyền Chi phí (JSON thô không lộ); listing `replacedBy`; báo giá / tờ trình `capexAssets`; nhập lại Excel đổi tên giữ liên kết; xoá thiết bị / Capex dọn bảng nối; khôi phục cấu hình giữ bảng nối + file cũ không có bảng.
- [x] Schema: bảng mới qua `create_all` trên DB demo cũ; không cột mới.
- [x] `python -m pytest tests -q` pass (3340 passed, 7 skipped); pyflakes; gen_api_client; `/simplify`; `/security-review`; DEMO + ui_audit dcim/devices, capex, 360° ở 1440 / 390.
## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| DX6-1 | Backend D1–D7, D9–D11 + test | Gate 1 | Cao (tiền, schema) | done |
| DX6-2 | Frontend: khối Capex (2 vai), khối 360°, khung chi tiết, báo giá / tờ trình; docs + CLAUDE.md | DX6-1 | TB | done |
## Hoãn
- F4 backfill `capex_asset` cho dòng replace đã áp dụng trước DX-6 (tính năng áp dụng mới từ 17/12; thêm tay được) — làm khi chủ SP báo có Capex như vậy.
- F8 `procurement/dossier.py` ghép theo `plan_line_asset_ids` (hiện dict by_serial, bỏ sót máy không serial).
