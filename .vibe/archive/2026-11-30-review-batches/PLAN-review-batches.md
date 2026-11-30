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
- D3 (vòng 2, theo F1 / Q1) **Đợt = kỳ con.** Kỳ "theo đợt" là kỳ mẹ (`review_campaigns.batched = true`, KHÔNG có item, KHÔNG
  có email). Tạo đợt = tạo một kỳ con (`review_campaigns.parent_id` → kỳ mẹ, nhãn `<kỳ>/<n>`, ví dụ `2027-H1/2`) bằng chính logic
  `open_campaign`, nhưng chỉ cho VM của các hệ thống được tick và dữ liệu đọc **lúc tạo đợt** (owner / hệ thống / tín hiệu tươi — F3,
  Q3: owner = `systems.owner_email` hiện tại). Kỳ con có hạn, dry-run, email open, nhắc −7 / −2, leo thang, đóng +7, link cổng Owner
  `#/owner/review/<id>` y như kỳ thường → `review_notices`, `advance`, `deliver`, `send_campaign`, cổng Owner KHÔNG đổi (bỏ D5, D7;
  F2, F4, F8 hết đối tượng).
- D4 Chọn hệ thống cho một đợt: hệ thống đang hoạt động, có owner, có ≥ 1 VM, và chưa thuộc đợt nào của cùng kỳ mẹ (409 nếu trùng).
  Một đợt có thể gồm hệ thống của nhiều owner (mỗi owner một email như kỳ thường), UI lọc theo owner để tick nhanh.
  Hạn đợt ≥ hôm nay + 8 ngày (F5: tránh open + nhắc cùng lúc), ≤ 120 ngày; không ràng buộc với hạn kỳ mẹ. Dry-run của đợt = cài đặt
  của kỳ mẹ lúc tạo; mỗi đợt có Xem trước / Gửi riêng (F4).
- D5 Kỳ mẹ: không tự đóng theo hạn; đóng khi admin bấm Đóng, hoặc tự đóng khi mọi đợt đã đóng và không còn hệ thống nào chưa vào đợt.
  `summary` / PDF / Excel / bằng chứng ISO / Inbox của kỳ mẹ = gộp item của các kỳ con (một helper `campaign_ids(c)`), thêm nhóm
  "Chưa vào đợt: N hệ thống, M VM" tách khỏi "chưa phản hồi" (F5). Danh sách kỳ ở Cài đặt gom kỳ con dưới kỳ mẹ. Inbox thêm mục
  "kỳ theo đợt còn N hệ thống chưa vào đợt" khi kỳ mẹ đã mở ≥ 14 ngày.
- D6 Kỳ tự mở (`tick`, F1): cài đặt `REVIEW_BATCHED` (mặc định false, theo cách `review_dry_run` / `review_due_days` đang khai
  — coder kiểm có chỉnh qua giao diện không, có thì thêm cạnh đó). Mở tay: ô "Gửi theo đợt" mặc định theo cài đặt.
  `tick` kiểm nhãn kỳ như cũ (kỳ con có nhãn `…/n` không làm `tick` mở lại kỳ).
- D7 Quyết định kỳ trước (`prev`, `lastReviewDecision`): lấy theo kỳ (mẹ hoặc thường) liền trước, gộp item của các kỳ con; kỳ con không
  coi kỳ anh em là "kỳ trước".
- D8 Quyền: tạo đợt / mở / gửi / đóng = `require_admin`; GET danh sách / kết quả theo quyền hiện có (`require_owner_admin`).
  `decide_by_date` không dùng thêm (F10). Không rollback về bản cũ khi có kỳ theo đợt đang mở (F9 — ghi PR).
- D9 Bản nháp .eml (F6, F7): lọc hệ thống ngay trong `inventory.build(..., systems=)` / `mail_drafts.owners(..., systems=)` để cc /
  tổng / Excel đúng tập chọn; audit `owners.mail_drafts.download` ghi `owner` + `systems` (cả nhánh tải tất cả); dấu "đã tạo nháp kỳ
  <period>" đọc audit theo `action` + cửa sổ 200 ngày, tối đa 2.000 dòng; tên file .eml thêm mã hệ thống đầu tiên khi chọn một phần.

# Tiêu chí hoàn thành
- [ ] Nháp: chọn 2 / 5 hệ thống của owner → .eml chỉ có 2 hệ thống, số VM / vCPU đúng tổng của 2 hệ thống, Excel đính kèm chỉ 2;
      `systems` lạ / của owner khác → 400; không truyền `systems` → giống hệt hiện nay (test).
- [ ] Kỳ theo đợt: mở → 0 email open; tạo đợt 1 (2 hệ thống) + đợt 2 (1 hệ thống) cho cùng owner → 2 notice open, mỗi email chỉ
      VM của đợt; hệ thống đã vào đợt không vào đợt khác được (409); nhắc / leo thang theo hạn từng đợt (test đồng hồ cụ thể).
- [ ] Kỳ không theo đợt: mọi test rà soát hiện có pass không sửa.
- [ ] Schema: `batched` BOOLEAN NOT NULL DEFAULT FALSE + `parent_id` INTEGER nullable trong `additive`; pod cũ insert vẫn chạy.
- [ ] `test_owner_access` pass; UI audit 1440 + 390 px TỔNG 0.
- [ ] Tài liệu `docs/huong-dan-chi-tiet.md` mục rà soát owner. `python -m pytest tests -q` pass.

# Bổ sung sau Gate 1 vòng 2: xem CHALLENGES-review-batches.md (F11–F19, Q4, Q5) — các quyết định ở đó thắng D5 cũ.

# Task (sau Gate 1 vòng 2)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| V-01 | Nháp .eml theo hệ thống chọn (D9: inventory / mail_drafts / router / hộp thoại / dấu đã tạo) | — | TB | todo |
| V-02 | Schema kỳ mẹ / kỳ con (`batched`, `parent_id` additive) + `REVIEW_BATCHED` + `open_campaign` tách hàm dựng item cho tập hệ thống + `create_batch` + tick + prev (D3, D4, D6, D7) | — | Cao | todo |
| V-03 | Gộp kỳ mẹ: `campaign_ids`, summary "chưa vào đợt", PDF / Excel / evidence / Inbox, đóng kỳ mẹ (D5) | V-02 | Cao | todo |
| V-04 | API + UI Cài đặt → Rà soát owner (mở kỳ theo đợt, khung tạo đợt, cây kỳ mẹ / con); docs | V-02, V-03 | TB | todo |

Làm sau khi PR hiệu năng P-01 đã merge (cùng nhánh).
