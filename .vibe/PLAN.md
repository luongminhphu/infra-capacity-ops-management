# DC6 — Soạn email trình thay thiết bị DC từ 5 năm (23/12/2026, đã qua Gate 1)

# Mục tiêu
Từ trang Thiết bị Data Center, người dùng soạn được email trình cấp trên: danh sách thiết bị đủ ngưỡng 5 năm, đánh giá hiện trạng, đề xuất, nội dung xin phê duyệt, căn cứ ISO/IEC 27001:2022. Tải file .eml, mở bằng Outlook, xem lại rồi tự gửi.

# Ngoài phạm vi
- ICO tự gửi email; lưu mẫu email trong DB; cột / bảng mới; AI viết nội dung; tự lấy số tiền từ Kế hoạch năm sau (người soạn gõ vào ô Kinh phí dự kiến); sửa PDF / Excel DC5 (thread đồ hoạ tủ rack có thể chạm).

# Quyết định
- D1: một nguồn số = `dc_assets.aged_report(opex_detail=False)`: email, PDF, Excel đính kèm dựng từ CÙNG một dict trong một request. Không bao giờ có mã hợp đồng (người nhận có thể không có quyền Chi phí).
- D2: ngưỡng giữ như DC5 (≥ `ASSET_AGE_LIMIT_MONTHS`, 60 tháng), "trên 05 năm" không tạo ngưỡng thứ hai.
- D3: bản nháp là file .eml `X-Unsent: 1` qua `owners/mail_drafts.build_eml` (dùng lại), smtp=None: không có From, Outlook điền tài khoản người mở.
- D4: `dc_aged_mail.py` mới, thuần: chỉ `render(report, opts, sender)` → (subject, text, html). Cách xếp 6 đề xuất (replace / decide / verify / warranty / plan / keep) nằm trong CHÍNH `dc_assets.recommend()` (trả thêm khoá `action`, một cây duy nhất); mức ưu tiên must / should / review giữ nguyên.
  - Dell còn bảo hành (`dellEnd` ≥ hôm nay, hw không active) mà recommend đang nói thay thế / mua bảo hành → `verify`, câu đề xuất đổi thành đối chiếu bảo hành Dell trước (PDF, Excel, email cùng câu).
  - kept: nocover hoặc hw active / planned → keep; extend + hw expired → warranty, none → verify (Dell còn hạn: verify). KEEP_DECISIONS quá ngày xem lại → decide. decision replace → replace. Chưa quyết định: none → verify, expired → replace, active / planned → plan.
  - Số đứng cạnh chữ "thay thế" ở tiêu đề và mở đầu chỉ là nhóm replace. Email có một câu nói PDF xếp theo ưu tiên, email gom theo nội dung xin ý kiến.
  - Hiện trạng tách: hết bảo hành theo hợp đồng / chưa ghép hợp đồng / chưa bắt đầu / Dell còn hạn. Câu hậu quả chỉ gắn với số hết hạn.
- D5: body có bảng danh sách tối đa 30 dòng (theo thứ tự đề xuất, rồi tuổi giảm dần), còn lại ghi rõ "x/y dòng, đầy đủ trong Excel". Đếm theo số lượng (`qty`) như DC5.
- D6: API `POST /api/assets/dc/aged-mail/preview` ({to, cc, subject, html}) và `POST /api/assets/dc/aged-mail` (.eml, đính kèm PDF + Excel). POST vì có email / ghi chú, không đưa vào URL. `get_current_user` (cùng dữ liệu với báo cáo mọi người dùng tải được; chỉ là file, không gửi). Body: to[] (1–10), cc[] (≤ 20), name ≤ 120, due (ISO, sai → 400), budget ≤ 200, note ≤ 2.000. Kiểm email bằng `owners.service.norm_email` (không dùng `spend.service.EMAIL_RE`: nhận non-ASCII, làm hỏng địa chỉ); subject / địa chỉ qua `mailer.header`; mọi giá trị escape. Không có thiết bị nào → 409 "Không có thiết bị đủ ngưỡng". Ghi audit qua `_audit` của router: `dc_assets.aged_mail.download` (số thiết bị, KHÔNG ghi địa chỉ / ghi chú).
- D7: giao diện: nút *Soạn email trình* cạnh hai nút ≥ 5 năm PDF / Excel; hộp thoại `uiPanelDialog` + `form-grid-aligned`: Người nhận, CC, Kính gửi, Hạn xin ý kiến, Kinh phí dự kiến, Ghi chú; *Xem trước* trong iframe `sandbox=""` (như `osMailDialog`), *Tải .eml*. Không thêm vào `exports.py` (nháp email không phải báo cáo, như nháp email owner / bảo trì).
- D8: ISO: chỉ dẫn 5 mục 6.1.3, A.5.9, A.7.13, A.7.14, A.8.8 của ISO/IEC 27001:2022 với chữ "tham chiếu". Tên mục đã đối chiếu qua nguồn thứ cấp (không đọc được bản gốc ISO có phí). Không viết "đạt / tuân thủ / được chứng nhận". Không trích nguyên văn.

# Tiêu chí hoàn thành
- [ ] test bảng chéo decision × kept × hw × Dell trên `recommend()`: chỉ các cặp (priority, action) cho phép; số ở tiêu đề = nhóm replace
- [ ] test .eml: X-Unsent 1, không From, 2 file đính kèm mở được, không có mã Opex kể cả khi người soạn xem được Chi phí, tên thiết bị `<script>` được escape, `to` có CR/LF hoặc dấu phẩy → 400, > 30 dòng báo đúng x/y
- [ ] test 401 / 403 owner scope, 400 email sai, 409 rỗng
- [ ] thử tay: mở .eml không có From trên Outlook thật (nhờ anh Phú)
- [ ] `pytest tests -q`, pyflakes, gen_api_client, ui_audit 1440 + 390
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|---|---|---|---|---|
| T-01 | `dc_aged_mail.py` + 2 route + test + api_client | lượt code | TB | done |
| T-02 | Nút + hộp thoại + docs | T-01 | Thấp | done |

# Uỷ quyền merge
- Chủ sản phẩm, 23/12/2026 00:22 (giờ VN), trong thread này: "Tự động merge PR sau khi done". Áp dụng cho đúng PR của DC6, sau khi đủ: pytest pass, Gate 2 không còn Blocker / Major mở, /simplify, /security-review, CI xanh.
