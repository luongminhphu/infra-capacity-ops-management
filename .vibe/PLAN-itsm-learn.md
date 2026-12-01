# Mục tiêu
Bộ đọc bảng yêu cầu ServiceDesk tự tốt dần theo số phiếu: học từ chỉnh sửa của người duyệt, nhớ bố cục theo mẫu phiếu, gợi ý nhãn lạ, đo độ chính xác.
Quyết định chủ sản phẩm (01/12): luật mới = ĐỀ XUẤT, admin duyệt mới áp; KHÔNG dùng AI cho gợi ý (chỉ luật + so gần đúng + kiểu giá trị + lịch sử sửa);
làm cả 4 phần, một PR, sau PR I-01 (IP / Subnet / ổ phụ / quay lại danh sách).

# Ngoài phạm vi
AI gợi ý nhãn; tự áp luật không qua duyệt; đổi AI dự phòng `itsm_parse` hiện có.

# Hiện trạng
`itsm/parse.py` (DEFAULT_LABELS + `itsm_label_map` admin thêm ở màn duyệt, `unknownLabels`, độ tin cậy), `itsm/process.py` (parsed ≥ 0,7 / review / failed,
`reparse` sau khi thêm nhãn), `routers/itsm.py` (`/review`, `/labels`), `ItsmRequestLine.raw` giữ ô gốc. Mẫu tương tự đã có: `spend/quote_layout.py`
(ghi nhớ cách hiểu theo NCC `spend_quote_layouts`) + `spend/quote_eval.py` (tỷ lệ tự khớp trên bộ mẫu).

# Sau Gate 1 (CHALLENGES-itsm-learn.md) — THAY các mục L1–L4 bên dưới khi mâu thuẫn
- Không có bảng itsm_layout: `itsm_label_map` + template / status / source; đề xuất = dòng status proposed.
- Bằng chứng = bảng `itsm_label_evidence` (request_id, label_norm, field, template, agrees) + 9 quy tắc F4; lưới đọc lại bằng `parse.grid`.
- Tiêu đề phát hiện độc lập từ điển (F2); nhãn lạ có dữ liệu số / IP hạ confidence (F3).
- L4 dùng `reviewed_hash`, chỉ phiếu có bảng, số dòng bằng (F8). Reparse theo lô, có mục tiêu (F9).

# Thiết kế
- L1 Dấu vân tay bố cục: `layout_key` = FNV (`shared/codes.fnv_code`) của danh sách nhãn tiêu đề đã chuẩn hoá (norm_text, theo thứ tự, gồm tầng trên của
  tiêu đề hai tầng) + template SDP. Bảng mới `itsm_layout` (layout_key UNIQUE, template, labels JSON, mapping JSON {nhãn → trường | "ignore" | "sum:disk"},
  status proposed|approved|rejected (CHECK), seen INT, sample_request_id, approved_by/at, created_at). Đọc: bố cục approved → dùng mapping của nó thay vì
  đoán theo DEFAULT_LABELS (vẫn giữ kiểm kiểu giá trị), độ tin cậy cao (≥ 0,9) → parsed.
- L2 Học từ sửa tay: khi `/review` lưu dòng đã sửa, so với ô gốc (`raw`): với mỗi trường người sửa, tìm cột của bảng gốc có giá trị khớp (số bằng nhau sau
  quy đổi đơn vị; chuỗi khớp norm_text) → ghi bằng chứng (layout_key, nhãn cột, trường, +1). Bảng `itsm_label_evidence` (label_norm, field, layout_key null,
  hits, last_request_id, UNIQUE label_norm + field + layout_key). Đủ ≥ 3 phiếu khác nhau cùng kết luận và không có kết luận trái → tạo đề xuất (L3).
- L3 Hàng đề xuất (admin): nhãn lạ gom theo số lần xuất hiện (từ các phiếu `unknownLabels` gần đây — lưu `unknown_labels` JSON trên `itsm_request` hoặc
  đếm từ `raw`; chọn cách không phải parse lại toàn bộ), ví dụ 3 giá trị ô, gợi ý trường kèm lý do: (a) so gần đúng `difflib` với DEFAULT_LABELS + nhãn đã duyệt
  (≥ 0,8); (b) kiểu giá trị: IP (norm_ip), CIDR / mặt nạ → subnet, số + GB/TB → ram/disk theo khoảng, môi trường (prod/uat/dev/test…), HĐH (windows/ubuntu/…);
  (c) bằng chứng sửa tay L2. Admin: Duyệt (→ `itsm_label_map` hoặc mapping bố cục approved) / Bỏ qua (nhãn "ignore") / Từ chối. Duyệt xong → `reparse`
  các phiếu chưa có người duyệt (cơ chế sẵn có). Mọi thao tác ghi audit; `require_admin`.
- L4 Đo độ chính xác: `itsm/evaluate.py` thuần — bộ mẫu = các phiếu đã duyệt (dòng người duyệt là đáp án); chạy bộ đọc hiện tại lên `description` gốc, so theo
  trường (vm_name, vcpu, ram_gb, disk_gb, ip, subnet, env, os, qty) → precision / recall / tỷ lệ phiếu đọc đúng hoàn toàn, theo template và theo layout.
  `GET /api/itsm/parser-stats` (admin): tỷ lệ tự đọc (parsed / tổng), tỷ lệ phải sửa tay, top nhãn lạ, độ chính xác trên bộ mẫu (tính khi gọi, có giới hạn
  N phiếu gần nhất, cache 10 phút) + lịch sử (metrics kind `itsm_parser` mỗi ngày ở leader nếu đơn giản). Khối trên trang Nhu cầu hạ tầng → tab mới hoặc
  khung "Chất lượng đọc phiếu" (admin) + hàng đề xuất.
- Tiền / quy tắc: không chạm hạ tầng; ServiceDesk vẫn chỉ GET (không ghi gì lên SDP). Schema: bảng mới (create_all) + có thể cột `itsm_request.unknown_labels`
  (additive). Nội dung phiếu là dữ liệu người dùng → escape khi hiện ví dụ ô.

# Tiêu chí hoàn thành
- [ ] Test: bố cục approved đọc đúng phiếu mới cùng bố cục với nhãn lạ; 3 lần sửa tay cùng kiểu → đề xuất; duyệt đề xuất → reparse phiếu chưa duyệt ra đúng;
      gợi ý theo kiểu giá trị (IP / subnet / GB / env) có số cụ thể; evaluate trên bộ mẫu dựng sẵn ra precision / recall cụ thể.
- [ ] API admin-only (403 user thường, owner scope); audit.
- [ ] pytest -m "not slow" pass; ui_audit trang mới 1440 + 390 TỔNG 0.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| L-01 | parse.grid + phát hiện tiêu đề độc lập + hạ confidence nhãn lạ có dữ liệu + label_map template/status/source + unknown_labels / reviewed_hash | I-01 | Cao | todo |
| L-02 | itsm_label_evidence + 9 quy tắc học + gợi ý nhãn lạ (difflib + kiểu giá trị) + hàng đề xuất API + reparse có mục tiêu | L-01 | Cao | todo |
| L-03 | evaluate.py + parser-stats API | L-01 | TB | todo |
| L-04 | UI: Chất lượng đọc phiếu + hàng đề xuất (admin), docs | L-02, L-03 | TB | todo |
