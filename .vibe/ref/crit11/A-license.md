# Critique A — License (`#/license`, `#/license/whatif`, `#/license/snapshots`)

Bằng chứng: ảnh 1440 / 390 px, theme sáng + kiểm theme tối ở `crit11/A2/license*-{d,m}.png`, `dark_license.png`, ảnh cắt `c_lic1..3.png`, `c_licm1..2.png`.
Dữ liệu demo: 26 host, 880 core, 206 VM, **chưa có entitlement**, chưa có snapshot. Tab Mô phỏng chỉ đánh giá được form (chưa chạy kịch bản: trên trang không có kết quả nào để xem).
Không cuộn ngang ở 390 px. Theme tối đọc được.

## Điểm heuristic (tổng 23 / 40)

| # | Heuristic | Điểm | Lý do |
|---|---|---|---|
| H1 | Hiển thị trạng thái hệ thống | 3 | Có “Dữ liệu cập nhật 20:00 02-12 · 2 nguồn”, khối kết luận, pill trạng thái trên từng KPI. Nhưng nút *Chạy kịch bản* chỉ đổi chữ “Đang tính…”, không có vùng kết quả cho tới khi chạy xong. |
| H2 | Khớp với thế giới thực | 2 | Có “OSE”, “pack 16 + pack 2”, “717 × 16 + 0 × 2”, `min_cores_per_host`, “Engine”, “hash”, “Tái lập”. Người mua license hiểu được, còn lãnh đạo thì không. |
| H3 | Kiểm soát và tự do | 3 | Tab là link, có *Đổi* phạm vi cluster, *Tải lại*. Rule có version nên không sửa đè. |
| H4 | Nhất quán | 2 | Tab tên “Ảnh chụp đánh giá” nhưng panel ghi “Snapshot đánh giá”, nút ghi “Lưu snapshot”. Phạm vi nói 3 lần (thanh Phạm vi, chip “Tất cả vCenter · tất cả cluster”, “Phạm vi cluster: Tất cả 6 cluster”). Dòng rule đang dùng tô nền xanh lá `--row-best`, dễ đọc thành AN TOÀN. |
| H5 | Phòng lỗi | 2 | Form entitlement có select cho đơn vị / tiền tệ, có VND mặc định. Nhưng ô *Đơn giá / đơn vị* là chữ tự do, không định dạng nghìn. Hành động *Xác minh* / *Tắt* rule bị khuất ngoài khung cuộn (P1-2) nên dễ bấm nhầm. |
| H6 | Nhận biết thay vì nhớ | 2 | Khối kết luận nói “chưa nhập entitlement” nhưng không có nút dẫn tới form, nằm dưới ~1.900 px. Người dùng phải nhớ “mục Rule licensing bên dưới”. |
| H7 | Linh hoạt / hiệu quả | 2 | Có xuất PDF / Excel, lọc cluster. Không nhập entitlement hàng loạt (Excel) ngay trên form, không có phím tắt. |
| H8 | Thẩm mỹ & tối giản | 2 | Trang Đánh giá cao 3.432 px: KPI → bảng → 3 thẻ edition → 3 thẻ công thức / giả định luôn mở → form → bảng rule. Công thức chiếm ~650 px giữa trang. |
| H9 | Nhận ra và sửa lỗi | 2 | Trạng thái “chưa xác minh” có giải thích. Thiếu dữ liệu được liệt kê (thẻ *Thiếu dữ liệu*) nhưng không có hành động sửa đi kèm. |
| H10 | Trợ giúp | 3 | ⓘ trên KPI và cột, dòng `panel-sub` giải thích kỹ, công thức có nguồn Broadcom / Microsoft. |

## Mức “riêng” của thiết kế

**Đúng chất ICO, phần nhiều.** Khối kết luận 28 px, KPI có pill 4 mức, số vi-VN (`11.472 – 12.080`), bảng theo cluster có HA / DRS và ⓘ đều đi theo MASTER. Trang này không trông như một template. Điểm trừ: nửa dưới là “tài liệu kỹ thuật dán vào trang” (công thức, giả định, bảng rule có ghi chú nguồn bị cắt), đi ngược nguyên tắc *Kết luận trước, chi tiết khi cần*.

## 3 điểm mạnh

1. Câu kết luận trung thực: “Chưa nhập quyền sử dụng (entitlement), nên chưa kết luận được đủ hay thiếu license.” Trang không giả vờ AN TOÀN và giữ trạng thái NA đúng nghĩa.
2. Khoảng nhu cầu khi VM chưa rõ HĐH (`11.472 – 12.080 core`) được hiện nhất quán ở KPI, bảng và thẻ edition, kèm chỉ dấu “3 ?” trên từng cluster.
3. Rule licensing có version, nguồn, người / ngày xác minh, và cảnh báo “Rule chưa xác minh” ở đầu trang. Đây là nền tốt cho kiểm toán.

## Vấn đề ưu tiên

### P1-1 Khối kết luận không có việc tiếp theo, form entitlement nằm sâu ~1.900 px
- File: `frontend/js/views/licensing_assess.js:63-65` (`uiVerdictBand(..., esc(licVerdictText(a, ov)), '', 'Kết luận license')`, tham số hành động để trống). Form ở `licensing_assess.js:160-167`.
- Người dùng thấy: câu “Chưa nhập quyền sử dụng…” rồi phải tự cuộn qua bảng, 3 thẻ edition và 3 thẻ công thức mới tới *Thêm entitlement / báo giá*. Trên 390 px còn xa hơn (trang cao 6.144 px).
- Vì sao: MASTER §6 yêu cầu khối kết luận có “việc cần làm tiếp”. Với trạng thái `no_entitlement`, việc duy nhất cần làm là nhập entitlement.
- Sửa: trạng thái `no_entitlement` / `insufficient_data` truyền nút “Nhập entitlement” (cuộn + focus vào `#licEntProduct`) vào tham số hành động của `uiVerdictBand`.
- Lệnh: `/impeccable layout` (trang License).

### P1-2 Bảng Rule licensing đẩy nút *Xác minh* / *Tắt* ra ngoài khung, ghi chú nguồn bị cắt giữa chữ
- File: `licensing_assess.js:176-187` (cột hành động có 3 nút), `licNote` ở `licensing_assess.js:211-214` (`slice(0, 140)`), CSS `css/pages.css:216`.
- Người dùng thấy ở 1440 px: nút “Xem / tạo versio” bị cắt, *Xác minh* và *Tắt* không thấy. Ghi chú kết thúc bằng “…còn hiệ”, “Tối thi”, “https://techdocs.broadco”.
- Vì sao: *Xác minh* là hành động quyết định độ tin cậy của cả trang (cảnh báo THEO DÕI ở đầu trang dẫn tới đây). MASTER §6 cấm cắt chữ thiết yếu. Cắt 140 ký tự giữa từ tiếng Việt làm đổi nghĩa.
- Sửa: chuyển hành động thành một menu “…” hoặc xuống dòng dưới tên rule. Ghi chú hiện dòng đầu đầy đủ, phần còn lại để trong `<details>` thay cho `slice`. Bỏ URL thô khỏi ghi chú vì link “Nguồn” đã có.
- Lệnh: `/impeccable harden` + `/impeccable layout`.

### P1-3 Công thức và giả định luôn mở chiếm giữa trang
- File: `licensing_assess.js:107-111` (3 `.sim-card` công thức / giả định / thiếu dữ liệu).
- Người dùng thấy: ~650 px gạch đầu dòng toán học (`ceil(số VM Windows Server trong cluster / 2)`) nằm giữa kết quả và form nhập.
- Vì sao: trang mất tối giản (H8), đẩy form xuống xa (P1-1). Người đọc chính là kỹ sư / mua sắm, cần kết quả và việc phải làm trước.
- Sửa: gói *Công thức* + *Giả định* vào `<details class="chart-table">` “Cách tính”. Giữ thẻ *Thiếu dữ liệu / cần xác nhận* mở và gắn link hành động cho từng dòng.
- Lệnh: `/impeccable distill`.

### P2-1 Số không theo vi-VN trong chuỗi từ backend
- File: `backend/app/licensing/assess.py:372` (`[{std_cores}; {std_cores_max}]`).
- Người dùng thấy: “nhu cầu Standard hiển thị dạng khoảng [11472; 12080] core”, ngay dưới KPI ghi `11.472 – 12.080`.
- Vì sao: MASTER §4 yêu cầu số vi-VN ở mọi nơi người đọc. Hai cách viết cùng một số trên cùng màn hình.
- Sửa: dùng `vn_num` từ `shared/text.py` và cùng dạng “11.472 – 12.080”.
- Lệnh: `/impeccable typeset` (đi kèm sửa backend).

### P2-2 Phạm vi được nói 3 lần, khung phạm vi chiếm 160 px trên đầu mọi tab
- File: `frontend/index.html:634` (`#licHeadNote`) cùng thanh *Phạm vi* và *Phạm vi cluster: Tất cả 6 cluster · Đổi*.
- Người dùng thấy ở cả 3 tab: chip “Tất cả vCenter · tất cả cluster”, một câu giải thích dài, nút *Tải lại* và một accordion phạm vi cluster, trước khi tới nội dung.
- Sửa: giữ một dòng “Phạm vi: tất cả 6 cluster · Đổi”, chuyển câu giải thích vào ⓘ, chuyển *Tải lại* lên topbar (đã có *Đồng bộ ngay*).
- Lệnh: `/impeccable distill`.

### P2-3 Thuật ngữ tab “Ảnh chụp đánh giá” ⇄ “Snapshot”
- File: `frontend/js/routes.js:105,207` và `licensing_whatif.js:93`. Nút “Lưu snapshot” ở `licensing_assess.js` (panel nhu cầu).
- Sửa: chọn một từ. Đề xuất “Snapshot đánh giá” cho cả tab vì “snapshot” đã là thuật ngữ ngành và dùng ở nút. Theo MASTER §6, tên tab là tên duy nhất của tính năng.
- Lệnh: `/impeccable clarify`.

## Vấn đề nhỏ

- Dòng rule đang dùng tô `--row-best` xanh lá (`css/pages.css:249`), trùng màu nghĩa AN TOÀN. Nên dùng `--selected-bg` hoặc chỉ dùng tag “đang dùng”.
- Pill THEO DÕI cho “Rule chưa xác minh” đứng một mình giữa hai khối (`licensing_assess.js:72`). Nên đưa vào khối kết luận làm ý bằng chứng.
- Bảng theo cluster ở 1440 px cắt cột “WS Datacenter” vào vùng cuộn ngang, trong khi khung còn chỗ nếu gộp “Host / Socket”.
- Tab Mô phỏng mở sẵn ở “Giảm host” thay vì tab đầu “Thêm host”, nên ngữ cảnh mặc định không rõ.
- Ô “Số host giảm (host nhỏ nhất trước)”: nhãn dài hơn 24 ký tự và chứa giải thích (MASTER §6).
- Thẻ edition: “Pack 16 + pack 2 · 717 × 16 + 0 × 2 (tối đa 755 × 16 + 0 × 2)” khó đọc. Nên viết “717 – 755 pack 16 core”.
- “Thiếu hụt” tô cam ở cỡ chữ 13–14 px, trái quy tắc `.tone-*` chỉ cho số ≥ 18 px.
- Tab Snapshot rỗng không giải thích lúc nào nên lưu (vd “Lưu trước mỗi đợt mua để đối chiếu sau”).

## Cờ đỏ theo persona

- **Kỹ sư mua license (Alex, người dùng thành thạo):** muốn nhập 10 dòng entitlement từ hợp đồng nhưng chỉ có form từng dòng. *Xác minh* rule phải cuộn ngang trong bảng mới bấm được.
- **Lãnh đạo IT (Jordan, lần đầu):** đọc câu kết luận và hiểu. Nhưng 3 KPI đều ghi “thiếu 928 / 11.472 – 12.080 / 880” màu cam trong khi pill nói “Chưa nhập entitlement”. Jordan dễ kết luận sai rằng thiếu license thật.
- **Người dùng bàn phím / trình đọc màn hình (Sam):** nút hành động rule nằm trong `table-scroll` cuộn ngang nên không biết có thêm nút. Ghi chú bị cắt đọc ra “Tối thi”.
