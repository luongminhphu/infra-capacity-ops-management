# Challenges — finance flow (Gate 1, 07/12/2026)

## C-01 [Blocker] Bước docs dẫn vào checklist đã khoá (F1)
- Quyết định: Accepted. Bước `docs` (đợt đã trả thiếu chứng từ) → hành động "Liên kết hồ sơ chứng từ đợt N · HĐ" (mở hợp đồng tại khối hồ sơ, `save_links`), nằm trong nhánh `finished` của `_next`, ưu tiên trước "Gia hạn". Gắn hàng loạt thuộc bước `payment` (đợt pending).
## C-02 [Blocker] Ngưỡng D7 làm mất dòng khỏi tổng hợp / kéo lùi dòng (F2)
- Quyết định: Accepted, chuyển PR 2. Chủ sản phẩm: so sánh **sau VAT** (budget hiện có), **mỗi năm một tờ trình** (dòng gia hạn cũng áp), **chặn mềm**. Luật: bước theo ngưỡng chỉ bắt buộc khi dòng chưa có hợp đồng **riêng**; dòng đã có hợp đồng riêng mà thiếu → `warn` (không kéo lùi). `summary` liệt kê cả `proposal` / `quote`; `_next` có nhánh `proposal` (soạn tờ trình) và `quote` (chỉ điều hướng trang báo giá sẵn có). Test: dòng đang trả + bật ngưỡng; dòng kế thừa; Σ summary = số dòng mở.
## C-03 [Major] value_amount thành cơ sở tiền thứ hai (F3)
- Accepted: `contract_value()` = `value_amount` nếu có, không thì ngân sách như cũ. Lịch mẫu dùng chung hàm chia % với `_apply` (ROUND_HALF_UP, đợt cuối nhận phần dư). NULL → không so sánh. Mức so với ngân sách tính ở `execution` (Σ giá trị hợp đồng của dòng), bỏ khi dòng có chuỗi gia hạn.
## C-04 [Major] Hợp đồng đã ký không sửa được giá trị (F4)
- Accepted: endpoint riêng `PUT /contracts/{code}/value` (approver, audit trước/sau, mọi trạng thái); `payments/plan` nhận `value` tuỳ chọn và ghi luôn nếu hợp đồng chưa có. Nhập Excel: Deferred.
## C-05 [Major] Gắn hàng loạt ghi đè / không một commit (F5)
- Accepted: `POST /spend/contracts/{code}/payments/{pid}/documents/attach-items` body `{pairs:[{bundle, itemId, documentId}]}`; mọi documentId thuộc đợt; từ chối trùng; dòng đã có file → bỏ qua (báo); kiểm hết trước khi ghi; all-or-nothing (tách lõi `attach_bytes` thành store/finalize/discard). Gợi ý gán 1–1. Không tick `done` (người xác nhận từng dòng — quy ước hiện có).
## C-06 [Major] Điền giá trị từ báo giá / Opex sai nghĩa (F6)
- Accepted: điền sẵn là gợi ý kèm nguồn; bỏ khi `stated_total` NULL, ngoại tệ không có tỷ giá, hoặc tờ trình gắn > 1 Opex. `proposalCode` khi tạo phải cùng dòng.
## C-07 [Major] D8 lặp khung Opex/Capex, phạm vi quá lớn (F7)
- Accepted: tách PR. PR 1 = hợp đồng + đợt + chứng từ + tờ trình→HĐ + liên kết. PR 2 = D7 + D8 (dùng chung hàm dựng `_detail`) + D9.
## C-08 [Major] contract_step lệch _next (F8)
- Accepted: một bảng luật `contract_step(c) -> {key,label,action,role}`; `_next` nhánh contract gọi nó; bỏ "chuyển đàm phán" khỏi chuỗi; nháp 0 bản có 2 lối (tải v1 / ký thẳng bản quét). Test khoá nhãn hai nơi.
## C-09 [Minor] Biên lịch cycle (F9)
- Accepted: dùng helper kỳ sẵn có (`budget_plan` / `fiscal`); kỳ lẻ → đợt cuối ngắn; ngày 29–31 kẹp cuối tháng; ≤ MAX_PAYMENTS; IntegrityError → 409; `one_time` / Capex chỉ có `full` / `split`.
## C-10 [Minor] Khác (F10)
- Accepted: đếm bước hợp đồng ở backend (`GET /spend/contracts/steps`); frontend chịu thiếu trường khi gặp pod cũ; CHECK `value_amount >= 0`; chạy full pytest trước khi đóng; setTimeout ở `spend_quote.js` giữ nguyên (vùng báo giá không đổi) — chỉ sửa `spend_renovation.js` nếu có.
