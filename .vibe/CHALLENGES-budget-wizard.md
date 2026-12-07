# Gate 1: Wizard ngân sách (07/12/2026)

## C-81 [Blocker] Importer `contract` để editor ghi đợt `paid`
- Quyết định: **Accepted** (BW-3).
  - `kind=contract` cần quyền **approver** ở cả preview và commit.
  - Mỗi đợt paid ghi audit `spend.payment.paid_legacy` (code, seq, paidAt, paidAmount, paymentRef). D9(a) và importer đi qua
    cùng một hàm service `payments.mark_paid_legacy`.

## C-82 [Blocker] D5 chưa đủ định nghĩa
- Quyết định: **Accepted** (D5 bản 2 trong PLAN):
  - Thông tin luôn `done`.
  - Thanh toán: ≥ 1 đợt **và** mọi đợt paid.
  - Capex `closed` giống Opex `stopped`: không có current.
  - Capex `in_progress` tính là đã duyệt.
  - Hợp đồng dùng cho `next` là id nhỏ nhất chưa signed. Ba nhãn:
    - `final` → "Tải bản ký HD-…";
    - `current_version_no = 0` → "Mở hợp đồng HD-…: tải bản ký hoặc bản Word";
    - còn lại → "Chốt Final HD-…".
  - `next` kèm `role` (editor / approver). Giao diện chỉ để nút chính khi đủ quyền; thiếu quyền thì hiện chữ "chờ người duyệt".
  - Chứng từ chỉ tính liên kết mức **đợt** (`doc_links.payment_id`).
  - Q2 (Hoàn tất khi lịch mới phủ một phần): Hoàn tất = ≥ 1 đợt và mọi đợt paid. Khi `scheduled < budget` thì `note`
    "Lịch mới phủ N% ngân sách" (không chặn). Opex nhiều năm hay chi ít hơn ngân sách là chuyện bình thường.

## C-83 [Major] Opex gia hạn / sinh từ Capex kẹt ở bước Hợp đồng
- Quyết định: **Accepted.** Dòng có 0 hợp đồng thì `for_lines` xét hợp đồng của `renewed_from_id` (một bậc) và
  `capex_project_id`.
  - Có hợp đồng thì bước Hợp đồng `optional`, `note` "Hợp đồng ở OPX-… / CPX-…", và các bước tiền phía sau theo dữ liệu đó?
    Không: đợt nằm ở dòng kia. Các bước Đợt / Thanh toán / Hồ sơ = `optional` cùng note. Hoàn tất theo trạng thái của dòng.
  - Q1 (Opex chỉ có `contract_ref` dạng chữ): vẫn `current = Hợp đồng`, `next` "Tạo hợp đồng (số HĐ giấy …)". Hiện đúng thực
    tế, có lối nhập dữ liệu cũ để chuyển dần.

## C-84 [Major] `planLines` theo `source_id` sai nguồn
- Quyết định: **Accepted.** Opex khớp `source IN ('renewal', 'committed')`, Capex khớp `source = 'capex'`; còn lại chỉ qua
  `applied_code`. Có test id trùng năm.

## C-85 [Major] Lọc `step` sau khi phân trang
- Quyết định: **Accepted.**
  - Có `step`: lấy id của cả tập lọc theo thứ tự, chạy `for_lines`, lọc, rồi tính `total` / tổng tiền / trang trên tập đã lọc.
  - Không có `step`: chỉ tính cho trang.
  - Mệnh đề `IN` chia lô 5.000.
  - JS chịu được khi pod cũ không trả `step`.

## C-86 [Major] `approvedAt` của tờ trình không có cột
- Quyết định: **Accepted.**
  - Thêm cột additive `proposals.approved_at DATETIME`, `approved_by VARCHAR(255)`, `imported BOOLEAN DEFAULT FALSE`.
  - Duyệt thường cũng ghi `approved_at` / `approved_by`.
  - Giao diện hiện "Nhập từ PDF" thay cho tên mẫu.
  - Khi chưa có mẫu đúng loại thì 409, thông báo chỉ tới Cài đặt → Chi phí & nhắc hạn → Mẫu tờ trình.

## C-87 [Major] Paid legacy lệch các luật quanh nó
- Quyết định: **Accepted.**
  - unpay về `pending` khi `submitted_at IS NULL`.
  - Legacy bắt buộc `paidAt` ≤ hôm nay.
  - Đợt tạo từ importer không gắn checklist mặc định. Đợt paid mà không có checklist bắt buộc nào và không có hồ sơ chứng từ
    thì tính là thiếu chứng từ (`warn`).
  - Bước Hồ sơ dẫn tới "Tải hồ sơ cho đợt" (`dbOpenUpload` gắn với `payment`).
  - Cờ legacy chỉ ghi trong audit.

## C-88 [Major] Importer không chống nhập trùng
- Quyết định: **Accepted.** Dòng ngân sách đã có hợp đồng cùng tên (`norm_text`) thì đánh `skip` ở bước xem trước. Có test
  nhập hai lần. Q3 (mất bản scan → hợp đồng mãi `draft`): chấp nhận, ghi vào docs.

## C-89 [Minor] `quote_requests.opex_id` còn 5 chỗ phải chạm
- Quyết định: **Accepted đủ 5.**
  - PUT chỉ đổi khi khoá có trong body.
  - Tạo Capex từ gói đã gắn Opex → 409.
  - Tạo hợp đồng từ gói Opex → hợp đồng gắn Opex.
  - Tờ trình từ gói Opex kế thừa `ProposalOpex`.
  - `delete_opex` → 409 khi đã có gói báo giá.
  - Thêm CHECK `ck_quote_one_budget`.

## C-90 [Minor] `signedAt`
- Quyết định: **Accepted.** Ngày VN lưu thành 12:00 giờ VN (05:00 UTC). Audit ghi `signedAt`.

## Phạm vi
- Fable đề xuất cắt importer / lọc step / `opex_id`.
- Quyết định: **Rejected.** Chủ sản phẩm yêu cầu làm tất cả trong một PR. Bù lại: chạy Gate 2 riêng sau BW-2 / BW-3 (vùng
  quyền và tiền), rồi Gate 2 chung ở cuối.
- Q4 (approver tự nhập / tự duyệt): chủ ý, giống luồng hiện tại.
