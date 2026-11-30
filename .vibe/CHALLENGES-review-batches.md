# Challenges — rà soát owner theo đợt

## Gate 1 vòng 1
- F1 [Blocker] tick tự mở kỳ trước khi chọn theo đợt → Accepted: `REVIEW_BATCHED` + ô khi mở tay (D6).
- F2 [Major] đổi UNIQUE review_notices mất ràng buộc → Accepted gián tiếp: bỏ hẳn đổi unique (đợt = kỳ con, D3).
- F3 [Major] item ảnh chụp cũ → Accepted: kỳ con dựng item lúc tạo đợt (D3).
- F4 [Major] dry-run gửi mọi đợt cùng lúc → Accepted: mỗi đợt xem trước / gửi riêng (D4).
- F5 [Major] hạn đợt / đóng kỳ còn hệ thống chưa hỏi → Accepted: hạn ≥ +8 ngày, kỳ mẹ không tự đóng theo hạn, nhóm "chưa vào đợt" (D4, D5).
- F6 [Major] cc / tổng sai trên nháp → Accepted: lọc trong inventory (D9).
- F7 [Minor] dấu nháp từ audit → Accepted có giới hạn (D9).
- F8 [Minor] ?batch rơi khi viết hash → hết đối tượng (link kỳ con giữ dạng cũ).
- F9 [Minor] rollback khi có kỳ theo đợt → Deferred: ghi PR.
- F10 [Minor] decide_by_date chỉ ghi → Accepted: không dùng thêm.
- Q1 → Accepted (kỳ con). Q2 → hết đối tượng (kỳ mẹ không có item, owner chỉ thấy item của đợt đã gửi). Q3 → owner hiện tại của hệ thống.

## Gate 1 vòng 2 (PASS WITH CONCERNS)
- F11 [Major] advance đóng kỳ mẹ → Accepted: `advance` bỏ qua kỳ `batched`; `due_at` kỳ mẹ chỉ để hiển thị; tạo đợt trên kỳ mẹ đã đóng → 409.
- F12 [Major] quyết định thay / Gửi bằng id kỳ mẹ → Accepted: `infra_decide` lọc theo `campaign_ids(c)`; `send` kỳ mẹ → 409; `decisionLabel` theo trạng thái kỳ con chứa item.
- F13 [Major] đếm đôi evidence / Inbox → Accepted: evidence chỉ kỳ `parent_id IS NULL` (gộp qua summary); Inbox gom theo `coalesce(parent_id, id)`, nhãn kỳ mẹ.
- F14 [Major] limit bị kỳ con ăn → Accepted: `my_reviews` lọc SQL kỳ có item nhìn thấy rồi limit; `list_campaigns` limit trên kỳ gốc, nạp con bằng một IN.
- F15 [Major] VM không owner mất → Accepted (a): đóng kỳ mẹ chụp VM còn lại (chưa có item ở kỳ con nào) vào một kỳ con cuối không email (`<kỳ>/x`, đóng ngay) — summary giữ "chưa có owner".
- F16 [Major] nhãn → Accepted: cấm "/" nhãn nhập tay; kỳ theo đợt nhãn ≤ 12 ký tự; n ≤ 99; không cắt nhãn kỳ con, quá dài → 422.
- F17 [Minor] race → Accepted: flush kỳ con trước khi đọc hệ thống đã dùng; không tự thử lại n + 1; test hai lần cùng n.
- F18 [Minor] VM chuyển hệ thống → Accepted: bỏ qua ci_id đã có item ở kỳ anh em.
- F19 [Minor] prev / tiêu chí cũ → Accepted: prev lọc `parent_id IS NULL` + `campaign_ids`; xoá tiêu chí hết đối tượng.
- Đơn giản hoá → Accepted: không tự đóng kỳ mẹ (admin bấm Đóng; `tick` đóng kỳ mẹ cũ khi mở kỳ mới nếu không còn kỳ con mở); bỏ Inbox "sau 14 ngày"; `REVIEW_BATCHED` chỉ biến môi trường.
- Q4 → Đóng kỳ mẹ khi còn kỳ con mở → 409. Q5 → mục Inbox khi kỳ mẹ đang mở có 0 đợt (một dòng, cùng nguồn review).
- A1 → kiểm `period_label LIKE '%/%'` trước phát hành (ghi PR).

## Gate 2 V-02 (PASS WITH CONCERNS)
- G1 [Major] tick chỉ thử đóng kỳ mẹ cũ một lần → Accepted → V-02b: mỗi tick thử đóng mọi kỳ mẹ open không phải kỳ gốc mới nhất.
- G2 [Major] race close_parent ↔ create_batch / hai close → Accepted → V-02b: khoá dòng kỳ mẹ `with_for_update()` + kiểm lại status ở đầu cả hai hàm; IntegrityError của `/x` → Conflict.
- G3 [Minor] `/x` lộ ra Cổng Owner / Inbox, tính "chưa phản hồi" → Accepted → V-03: `/x` không hiện ở `my_reviews` / Inbox; summary xếp item `/x` vào "Chưa vào đợt" (không vào tỷ lệ phản hồi); helper `is_leftover(c)` một chỗ.
- G4 [Minor] đợt 0 item → Accepted → V-02b: rollback + Invalid.
- G5 [Minor] "/" trong tên file báo cáo → Accepted → V-03 (thay bằng "-").
- Q1 dry-run kỳ mẹ → V-04 hiện rõ "Chưa gửi" trên từng đợt + nút Gửi của đợt; không đổi D4.

## Gate 2 V-03 + V-04 (PASS WITH CONCERNS)
- H1 [Major] item `/x` hiện "Chờ team hạ tầng xác nhận", quyết định thay được → Accepted (Q1: mặc định an toàn = ẩn, chưa ai hỏi owner) → V-05.
- H2 [Major] đợt dry-run tính 0 % như owner không phản hồi → Accepted → V-05: PDF / Excel / UI in "Chưa gửi", % = "—"; mẫu số kỳ mẹ chỉ item của đợt đã gửi (notice open không còn preview); sửa câu chú thích.
- H3 [Minor] cột Phản hồi phụ thuộc kỳ chọn + summary nặng → Accepted → V-05 (GROUP BY trong list_campaigns).
- H4 [Minor] notBatched đếm VM không đưa vào đợt được + lọc Python → Accepted → V-05: tách "hệ thống chưa vào đợt" / "VM mới của hệ thống đã vào đợt (vào /x khi đóng)", lọc SQL; docs.
- H5 [Minor] quy tắc /x chép 5 chỗ → Accepted → V-05: một biểu thức SQL + `is_leftover` trong review.py (có parent_id); list_campaigns không trả /x.
- H6 [Minor] lặt vặt → Accepted → V-05 (portal /x 404, tên file JS, short_date, cột Excel, NOT EXISTS Inbox, counts.owned). A1 → V-05: tạo kỳ theo đợt sau cùng trong test_pdf_fill.
