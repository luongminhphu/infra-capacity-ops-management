# Assessment A — Hợp đồng & thanh toán (`#/contracts`, `/payments`)

Ảnh chụp: `crit11/A3/contracts*-{d,m}.png`, `contracts-dark.png`. **Dữ liệu demo trống ở cả 2 tab** (0 hợp đồng, 0 đợt), nên bài này chấm **trạng thái trống / lần dùng đầu** của khung danh sách → chi tiết. Không cuộn ngang ở 390 px.

## Điểm heuristic (tổng 25 / 40)

| # | Heuristic | Điểm | Lý do một dòng |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 3 | Có dải KPI và đếm “0 hợp đồng”. Chip lọc dùng `aria-pressed`, khung chi tiết nói “Chọn một hợp đồng…”. |
| H2 | Khớp với thực tế | 2 | Lẫn chữ Anh: “version”, “upload”, “scan PDF”. Câu phụ của “Đã ký” là “Tất cả hợp đồng”, đọc như tổng của mọi trạng thái. |
| H3 | Quyền kiểm soát | 3 | Lọc theo trạng thái, tìm theo mã hoặc tên, J / K để chuyển dòng. |
| H4 | Nhất quán & chuẩn | 2 | Thứ tự và tên KPI (Đang đàm phán · Nháp · Đã chốt, chờ ký · Đã ký) khác thứ tự và tên chip (Tất cả · Nháp · Đang đàm phán · Đã chốt · Đã ký). Tab Đợt thanh toán không có nút tạo, tab Hợp đồng có. |
| H5 | Phòng lỗi | 3 | Câu “Mỗi lần upload tạo một version mới, không sửa được” báo trước tính bất biến. Chưa kiểm được form tạo. |
| H6 | Nhận ra hơn nhớ | 3 | Lời nhắn trống ở Đợt thanh toán nói đợt được thêm trong chi tiết hợp đồng, nhưng không có link sang đó. |
| H7 | Linh hoạt & hiệu quả | 3 | Phím J / K, Enter, khung split đúng helper chung `hm-split`. |
| H8 | Thẩm mỹ & tối giản | 2 | Khi trống, khung chi tiết chiếm một nửa màn chỉ để nói “Chọn một hợp đồng”. Chip lọc xuống 2 dòng vì nút “Thêm hợp đồng” chen giữa. Bốn ô KPI toàn số 0. |
| H9 | Nhận diện & phục hồi lỗi | 2 | Lời nhắn trống có hướng đi (Thêm hợp đồng / tạo từ Opex) nhưng không có nút hay link “từ Opex”. |
| H10 | Trợ giúp & tài liệu | 2 | Câu phụ dưới KPI giúp hiểu, nhưng không có kết luận nào kiểu “2 hợp đồng chờ ký, 1 đợt quá hạn”. |

**Tải nhận thức:** trượt 3 / 8 mục (thứ bậc, ≤ 4 lựa chọn ở toolbar: 5 chip + CTA + tìm, cầu nối trí nhớ giữa hai tab). Mức trung bình.

## Độ đặc thù của thiết kế
**Đúng khung “Bàn xử lý” của ICO:** danh sách trái, chi tiết phải, nhóm theo hạn có tổng tiền (`payments.js:33`), tiền VND qua `uiMoney`. Trang nhận ra được là ICO. Thiếu câu kết luận ở đầu trang. Lúc trống, bố cục trông như bộ khung chưa có ruột chứ không như một màn chào lần đầu.

## 3 điểm mạnh
1. Khung danh sách → chi tiết dùng helper chung (`hm-split`, `role="listbox"`, `aria-label`, `h2.sr-only`), đúng MASTER §6 và tốt cho người dùng bàn phím và trình đọc màn hình.
2. Đợt thanh toán nhóm theo hạn, mỗi nhóm có tổng tiền, KPI đầu tiên là số tiền “0 đ” chứ không chỉ đếm đợt. Đúng câu hỏi của người làm chi phí.
3. Câu phụ dưới mỗi KPI nói việc cần làm (“Cần upload bản ký (scan PDF)”, “Chưa nộp được hồ sơ”) chứ không chỉ định nghĩa. Đây là cách viết hướng hành động mà PRODUCT.md muốn.

## Vấn đề ưu tiên

### P1-1: “Quá hạn” / “Thiếu hồ sơ” báo mức chỉ bằng màu chữ
- **Vị trí:** `frontend/js/views/payments.js:40-41` (`tone-crit` / `tone-warn` trên con số).
- **Người dùng thấy:** khi có đợt quá hạn, số chuyển đỏ hoặc vàng, nhưng không có glyph và không có nhãn mức.
- **Vì sao:** MASTER §3 và PRODUCT.md quy định trạng thái phải đọc được không cần màu (glyph + nhãn). Không đạt WCAG 1.4.1. Lúc trống thì chưa lộ, có dữ liệu là lộ ngay.
- **Sửa:** dùng `uiPill(tone, …)` cạnh số, hoặc glyph mức của `uiKpiStrip` nếu helper có. Ẩn khi giá trị là 0.
- **Lệnh:** `/impeccable harden` (a11y).

### P1-2: Bốn ô KPI lệch tên và thứ tự với chip lọc
- **Vị trí:** `spend_contract.js:49-53` so với `CT_VIEWS` ở `spend_contract.js:31`.
- **Người dùng thấy:** KPI xếp “Đang đàm phán · Nháp · Đã chốt, chờ ký · Đã ký”, còn chip xếp “Nháp · Đang đàm phán · Đã chốt · Đã ký”. Bốn ô KPI cũng vượt mức “≤ 3 số” của `pages/danh-sach.md`. Ô “Đã ký” có câu phụ “Tất cả hợp đồng”.
- **Vì sao:** H4 / H2. Một trạng thái mang hai tên, thứ tự vòng đời bị đảo, nên người đọc phải dò lại.
- **Sửa:** xếp theo vòng đời Nháp → Đang đàm phán → Đã chốt → Đã ký, dùng cùng tên với chip. Giữ 3 ô cần hành động (Đang đàm phán · Chờ ký · Sắp hết hiệu lực) và bỏ “Đã ký” khỏi dải. Bấm vào ô KPI thì áp chip tương ứng.
- **Lệnh:** `/impeccable clarify` → `/impeccable distill`.

### P1-3: Toolbar danh sách: chip xuống dòng vì CTA chen giữa
- **Vị trí:** `spend_contract.js:58-60`.
- **Người dùng thấy:** ở 1440 px, khung trái rộng khoảng 460 px, chip xuống 2 dòng (“Đã chốt · Đã ký” rơi xuống dưới). Ở 390 px thì thành 3 dòng, nút “Thêm hợp đồng” nằm kẹt giữa các chip.
- **Vì sao:** H8. MASTER §6 “ô cùng hàng thẳng hàng”. Một hàng lọc mà gãy thành 2–3 dòng thì mắt không quét được.
- **Sửa:** đưa “Thêm hợp đồng” lên đầu trang, cạnh tab (cùng chỗ với “Tạo gói báo giá” của Mua sắm), để chip có trọn một hàng. Trên điện thoại cho chip cuộn ngang trong vùng riêng.
- **Lệnh:** `/impeccable layout` → `/impeccable adapt`.

### P2-1: Khung chi tiết trống chiếm nửa màn ở lần dùng đầu
- **Vị trí:** `spend_contract.js` và `payments.js` (khung `#ctDetail` khi danh sách trống).
- **Người dùng thấy:** danh sách trống và khung phải ghi “Chọn một hợp đồng ở danh sách bên trái”, trong khi bên trái chẳng có gì để chọn.
- **Vì sao:** chỉ dẫn mâu thuẫn với trạng thái thật. H9.
- **Sửa:** khi danh sách không có dòng nào, khung phải hiện màn hướng dẫn lần đầu (3 bước: tạo từ Opex hoặc Thêm hợp đồng → upload version → đặt đợt thanh toán), hoặc gộp cả khung split thành một trạng thái trống duy nhất.
- **Lệnh:** `/impeccable onboard`.

### P2-2: Tab Đợt thanh toán không có đường tới nơi thêm đợt
- **Vị trí:** `payments.js:47`.
- **Người dùng thấy:** “Thêm đợt trong chi tiết hợp đồng.” nhưng không có nút hay link nào.
- **Vì sao:** H6 / H9. Bắt người dùng nhớ đường đi qua tab khác.
- **Sửa:** biến cụm “chi tiết hợp đồng” thành link `#/contracts`. Nếu có hợp đồng đã ký mà chưa có đợt nào, liệt kê luôn ở đây.
- **Lệnh:** `/impeccable clarify`.

## Vấn đề nhỏ
- Chữ Anh trong giao diện: “version”, “upload”, “scan PDF” ở `spend_contract.js:50`, `:52`, `:70` (MASTER §10). Nên viết “phiên bản”, “tải lên”, “bản quét PDF”.
- Câu “Mỗi lần upload tạo một version mới, không sửa được” nằm trong `hm-hint`. Ở 1440 px câu này đứng mồ côi dưới vạch “0 hợp đồng”. Nên chuyển sang khung chi tiết, chỗ tải version.
- Ô “Chưa thanh toán” chỉ hiện “0 đ”, còn hai ô bên cạnh là số đếm không đơn vị. Đặt cạnh nhau thì lệch đơn vị (chấp nhận được, nhưng nên ghi rõ “đợt” ở hai ô kia).
- Ở 390 px, 4 ô KPI 2 × 2 đẩy danh sách xuống dưới màn đầu, kỹ sư phải cuộn mới thấy hợp đồng. Trên điện thoại nên thu dải KPI thành một dòng.
- Theme tối (`contracts-dark.png`): không thấy lỗi tương phản rõ.

## Cờ đỏ theo persona
- **Nhân sự chi phí (persona 3) đầu tuần:** muốn biết “đợt nào sắp tới hạn, thiếu hồ sơ gì”. KPI có, nhưng mức quá hạn chỉ là màu (P1-1), và không có câu kết luận “N đợt / X đ trong 30 ngày tới”.
- **Kiểm toán ISO (persona 5):** tính bất biến của version là điểm bán hàng với kiểm toán, nhưng chỉ được nói bằng một dòng chữ xám. Câu này nên nằm cạnh lịch sử version trong chi tiết.
- **Người mới (“Jordan”):** cả hai tab đều trống, khung phải bảo “chọn bên trái”, tab thanh toán bảo “thêm ở hợp đồng”. Không tab nào dẫn tới bước tạo đầu tiên, ngoài nút “Thêm hợp đồng” đang bị kẹt giữa các chip.
