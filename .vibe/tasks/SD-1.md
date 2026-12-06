# SD-1: inventory.build so với kỳ rà soát trước
## Mục tiêu
`owners/inventory.build(..., compare=...)` trả thêm dữ liệu so sánh thành viên hệ thống với kỳ rà soát owner trước. Một nguồn số cho Excel (SD-2).
## Bối cảnh cần biết
- Đọc `.vibe/PLAN-system-diff.md` (D1–D8) và `.vibe/CHALLENGES-system-diff.md` (C-55..C-61).
- Quy tắc CLAUDE.md: 8 / 12 (không N+1, lọc trong SQL, dùng helper có sẵn), 9 (IP qua `vm_ip.attach`), 11 (test có số liệu).
- Model: `owners/models.py` `ReviewCampaign` (period_label, opened_at, parent_id, batched), `ReviewItem` (campaign_id, ci_id, vm_name, vcenter_key, system_id, system_code, system_name, signals JSON). `review.py`: `period_label(date)`, `campaign_ids(db, c)` (kỳ batched → con, gồm "/x"). CI: `cmdb/models.Ci` (`status` 'retired' / 'active'). Thành viên hiện tại: `SystemMember`.
## Phạm vi
- Được sửa: `backend/app/owners/inventory.py`, test mới `backend/tests/test_system_diff.py`.
- KHÔNG sửa: models / schema, `review.py` (chỉ gọi hàm có sẵn), excel_systems.py, router.
## Yêu cầu chi tiết
1. Tham số `compare: Union[bool, str, None] = None` (None/False = không so, như cũ; True = mốc tự động; chuỗi = nhãn kỳ).
2. Mốc tự động: kỳ gốc (`parent_id IS NULL`) có `period_label != review.period_label(today VN)` sắp `opened_at desc` lấy một. Chuỗi: kỳ gốc có `period_label` đúng chuỗi đó (không có → baseline None). Kỳ dry-run vẫn tính.
3. Kết quả thêm `baseline: {id, label, openedAt}` hoặc None (khi compare bật mà không có kỳ). Không bật compare → không có khoá `baseline` hoặc None, và không thêm khoá vào hệ thống (giữ đầu ra cũ).
4. Đọc item của mốc: một truy vấn SELECT các cột cần (`ci_id, vm_name, vcenter_key, system_id, signals`), `campaign_id IN campaign_ids(...)`, `system_id IN (sids của các hệ thống trong kết quả)` — chỉ hệ thống đã qua phạm vi owner.
5. Mỗi hệ thống (khi baseline có):
   - `baselineMissing: bool` = không có item nào của hệ thống trong mốc. Khi True: `added=[]`, `removed=[]`.
   - `added`: danh sách `ciId` VM hiện tại không có trong mốc của hệ thống này. Khớp theo `ci_id`; item `ci_id` NULL khớp theo (vcenter_key, vm_name chữ thường).
   - Đánh dấu trên dòng VM hiện tại: `vm["diff"] = "new"` hoặc `"newMoved"` (VM có trong mốc nhưng thuộc hệ thống khác). Dòng khác không có khoá hoặc None.
   - `removed`: dòng VM trong mốc của hệ thống nhưng không còn trong hệ thống: `{ciId, name, vcenter, ip, vcpu, ramGB, diskProvGB, poweredOn, reason}` — số lấy từ `signals` của item; `ip` qua `vm_ip.attach` (thiếu → None); `reason`: `"retired"` nếu CI không còn / `status='retired'` / ci_id NULL không khớp VM hiện tại nào, `"moved"` nếu CI hiện là thành viên hệ thống khác, ngược lại `"unassigned"`. Không ghi hệ thống đích.
   - Dùng một truy vấn theo lô cho Ci.status và SystemMember của tập ci_id removed (không N+1).
   - `removed` là khoá riêng; KHÔNG thêm vào `vms`, `totals` không đổi.
6. Thêm tổng `totals.added` / `totals.removed` CHỈ khi so bật (đặt ở `diff` riêng trên hệ thống: `s["diffTotals"]={added, removed}` cũng được — chọn một, ghi rõ).
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_system_diff.py -q` pass, gồm:
  (a) kỳ 2026-H1 có A,B ở S1; hiện S1 có B,C; A chuyển S2; D đã retire từ S1 → S1 added=[C], removed=[A moved, D retired]; S2 có A diff "newMoved"; totals.vms trước/sau compare bằng nhau.
  (b) hôm nay thuộc 2026-H2 và kỳ 2026-H2 vừa mở (item = thành viên hiện tại) → mốc vẫn là 2026-H1 (patch ngày/hàm today nếu cần).
  (c) kỳ batched có con + "/x": item ở con được tính; hệ thống không có item trong mốc → baselineMissing True, không VM nào diff.
  (d) owner scope: removed của hệ thống ngoài phạm vi không xuất hiện.
  (e) item ci_id NULL khớp theo tên.
  (f) không có kỳ nào → baseline None; compare=None → đầu ra như cũ.
  (g) `compare="2026-H1"` chọn đúng kỳ.
- [ ] `python -m pyflakes backend/app/owners/inventory.py backend/tests/test_system_diff.py` sạch.
- [ ] `python -m pytest tests -q -k "owner or system or review or mail"` pass.
## Ghi chú
- Xem cách test khác dựng dữ liệu review: grep `ReviewCampaign(` trong `backend/tests/`.
- Không đọc ORM cả kỳ; không truy vấn trong vòng lặp hệ thống.
