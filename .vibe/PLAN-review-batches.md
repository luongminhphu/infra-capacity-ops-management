# Mục tiêu
Rà soát owner chia nhỏ được theo hệ thống: thay vì một email gom mọi hệ thống của một owner, người lập tick chọn các hệ thống cho
từng đợt; mỗi đợt là một email (và một hạn) riêng. Áp dụng cho cả (1) bản nháp .eml "Email rà soát" trên trang Hệ thống & Owner và
(2) kỳ rà soát 6 tháng (Cài đặt → Rà soát owner, email tự gửi + Cổng Owner).

# Ngoài phạm vi
- Tự động tách (mỗi hệ thống một email, giới hạn N VM) — người dùng chọn "tick chọn hệ thống".
- Đổi quy tắc tín hiệu "nên rà", quyết định của owner, verify / summary.
- Đổi kỳ rà soát đang mở (kỳ cũ giữ hành vi gom theo owner).

# Ràng buộc & quyết định
- D1 (người dùng 30/11): cả hai luồng; cách chia = tick chọn hệ thống, mỗi lần chọn = một email.
- D2 Bản nháp .eml: hộp thoại `osMailDialog` sau khi chọn owner hiện danh sách hệ thống của owner có checkbox (mặc định chọn hết —
  hành vi cũ khi không bỏ tick). `preview` / `download?owner=` nhận `systems=<mã,…>` (⊆ hệ thống của owner trong phạm vi, sai → 400);
  mọi trường `{system_count}`, `{vm_count}`, `{vm_table}`, file Excel đính kèm tính trên tập đã chọn. Tải tất cả (không owner) giữ
  nguyên. Đánh dấu "đã tạo nháp kỳ <period>" cạnh từng hệ thống, đọc từ `AuditLog` `owners.mail_drafts.download` (thêm `systems`
  vào detail) — không bảng mới.
- D3 Kỳ rà soát: khi mở kỳ có lựa chọn **Gửi theo đợt** (cột `review_campaigns.batched` Boolean DEFAULT false). Kỳ theo đợt:
  item tạo cho mọi VM như cũ, nhưng KHÔNG tạo email "open" theo owner. Admin tạo đợt: chọn owner → tick hệ thống (hệ thống đã
  thuộc đợt khác hiện mờ, kèm số đợt / ngày) → hạn của đợt (≤ hạn kỳ) → Tạo đợt (email "open" của đợt; kỳ dry-run thì là bản xem trước).
- D4 Bảng mới `review_batches` (id, campaign_id FK CASCADE, no — số thứ tự trong kỳ, owner_email, due_at Date, created_at,
  created_by; UNIQUE (campaign_id, no)); `review_items.batch_id` (nullable FK SET NULL, index) — một item thuộc tối đa một đợt;
  item của đợt nhận `decide_by_date = due_at` của đợt.
- D5 Email nhiều lần cho cùng owner: `review_notices.batch_no` Integer NOT NULL DEFAULT 0 (0 = cả kỳ, như cũ). Thay
  UNIQUE (campaign, recipient, kind) bằng unique index (campaign, recipient, kind, batch_no); constraint cũ `uq_review_notice` bỏ ở
  PostgreSQL bằng cơ chế `RETIRED_CHECKS` (`DROP CONSTRAINT IF EXISTS` dùng được cho UNIQUE) — cần kiểm: `ensure_schema` có tự tạo
  unique index mới trên bảng đã có không; rollout hai pod (pod cũ ghi notice batch_no = 0 → vẫn duy nhất).
- D6 Nhắc / leo thang / đóng: kỳ theo đợt → nhắc −7 / −2 và leo thang tính theo `due_at` của từng đợt, chỉ item của đợt, notice
  `batch_no = no`; đóng kỳ vẫn theo hạn kỳ + 7 (email đóng liệt kê cả item chưa vào đợt nào). Kỳ không theo đợt: giữ nguyên.
- D7 Cổng Owner: link email `#/owner/review/<id>?batch=<no>` lọc đúng hệ thống của đợt (chip "Đợt n · hạn dd/mm" bỏ được để xem
  tất cả); `visible_items` giữ quyền như cũ, lọc batch chỉ là lọc thêm.
- D8 Quyền: tạo / gửi đợt = `require_admin` như mở / gửi kỳ hiện nay (kiểm router reviews); bản nháp = `require_owner_admin` như cũ.

# Tiêu chí hoàn thành
- [ ] Nháp: chọn 2 / 5 hệ thống của owner → .eml chỉ có 2 hệ thống, số VM / vCPU đúng tổng của 2 hệ thống, Excel đính kèm chỉ 2;
      `systems` lạ / của owner khác → 400; không truyền `systems` → giống hệt hiện nay (test).
- [ ] Kỳ theo đợt: mở → 0 email open; tạo đợt 1 (2 hệ thống) + đợt 2 (1 hệ thống) cho cùng owner → 2 notice open, mỗi email chỉ
      VM của đợt; hệ thống đã vào đợt không vào đợt khác được (409); nhắc / leo thang theo hạn từng đợt (test đồng hồ cụ thể).
- [ ] Kỳ không theo đợt: mọi test rà soát hiện có pass không sửa.
- [ ] Schema: cột additive trong `ensure_schema`, unique mới chạy SQLite + PostgreSQL; hai pod song song không vỡ.
- [ ] Cổng Owner lọc theo đợt; `test_owner_access` pass; UI audit 1440 + 390 px TỔNG 0.
- [ ] Tài liệu `docs/huong-dan-chi-tiet.md` mục rà soát owner. `python -m pytest tests -q` pass.

# Task (dự kiến, chốt sau Gate 1)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| V-01 | Nháp .eml theo hệ thống chọn (backend + hộp thoại + đánh dấu đã tạo) | — | TB | todo |
| V-02 | Schema đợt (bảng, cột, unique mới, retire) + `open_campaign(batched)` + `create_batch` + email đợt | — | Cao | todo |
| V-03 | `advance` theo đợt + cổng Owner lọc `batch` | V-02 | Cao | todo |
| V-04 | UI Cài đặt → Rà soát owner: mở kỳ theo đợt, khung tạo đợt; docs | V-02, V-03 | TB | todo |

Làm sau khi PR hiệu năng P-01 đã merge (cùng nhánh).
