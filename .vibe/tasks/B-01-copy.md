# B-01: Bộ chữ báo cáo Backup (nguồn chữ duy nhất cho B-02..B-05)
Văn phong theo `.vibe/tasks/R-01-copy.md` §0 (câu ≤ ~20 từ, một ý, mở bằng động từ cho việc cần làm). Quyết định Gate 1: `.vibe/CHALLENGES-backup-report.md` B-C1..B-C9, Q1..Q4. Lấp đầy trang: R-01 §9.

## 0. Thuật ngữ
- Người dùng 30/11: **giữ nguyên RPO, RTO, WORM, Job** ở cả bản Điều hành (thuật ngữ kỹ thuật quen thuộc); chỉ giải nghĩa ngắn lần đầu xuất hiện.
| Kỹ thuật (bản Kỹ thuật giữ, giải thích một lần) | Bản Điều hành |
|---|---|
| job | job (giữ nguyên — người dùng 30/11) |
| client | máy được backup (VM / máy chủ) |
| policy / schedule | lịch backup (bản Điều hành không nhắc tên lịch) |
| `clients[].system` (tên nhóm lịch NBU) | nhóm lịch — KHÔNG gọi "hệ thống" |
| RPO / RTO | RPO / RTO (giữ nguyên — người dùng 30/11; lần đầu kèm nghĩa ngắn: "RPO — mất tối đa bao nhiêu giờ dữ liệu", "RTO — thời gian khôi phục tối đa") |
| WORM / immutable | WORM (giữ nguyên — người dùng 30/11; lần đầu: "bản WORM — không xoá / sửa được, chống mã độc tống tiền") |
| duplication / SLP / bản sao DR | bản sao sang kho dự phòng |
| storage unit / disk pool / HWM | kho lưu trữ backup; "ngưỡng đầy" (HWM = mức kho tự dọn, ~98 %) |
| restore drill | diễn tập khôi phục |
| status code / nhóm lỗi | nguyên nhân lỗi (theo nhóm, chữ thường — bảng mục 5) |
| VCSA backup | sao lưu cấu hình vCenter |
- Không in mã lỗi số, tên cổng / dịch vụ (bpcd, vnetd, 1556…), tên công cụ (nbstlutil) ở bản Điều hành.

## 1. Headline (`backup_brief`, theo mức xấu nhất của các đề xuất needsDecision và độ phủ)
- [BH-crit] `Có hệ thống quan trọng chưa được bảo vệ đủ. Cần quyết định ngay trong tháng này.`
- [BH-bad] `Backup đang chạy, nhưng còn {n} việc lớn cần xử lý để dữ liệu an toàn.`
- [BH-warn] `Backup ổn định, còn vài điểm cần theo dõi.`
- [BH-ok] `Dữ liệu được bảo vệ tốt. Kỳ này chưa cần quyết định đầu tư.`
- [BH-empty] `Chưa đủ dữ liệu backup để đánh giá ({lý do}).`

## 2. Thẻ số trang 1 (4 thẻ; mỗi thẻ ghi "hiện tại" hoặc "{days} ngày qua")
- [BS-cov] `VM được bảo vệ` · `{pct}%` · `{protected}/{total} VM đang chạy có backup trong 7 ngày`
- [BS-sys] `Hệ thống quan trọng đạt RPO` (đổi 30/11: "an toàn" sai nghĩa khi chưa xét WORM / diễn tập) · `{ok}/{n}` · `mức 1–2: đủ backup, đạt RPO` (đạt = mọi VM có backup và không VM nào vượt RPO — B-C2) · rỗng: `—` / `chưa khai hệ thống mức 1–2`
- [BS-worm] `Có bản WORM` · `{ok}/{n} hệ thống` · `chống mã độc tống tiền` · rỗng như trên
- [BS-ok] `Job thành công` · `{successRate}%` · `{days} ngày qua · {jobs} job`

## 3. Trang 1 — hình
- [BF-vm] mục `VM được bảo vệ thế nào` · khối: `Đang chạy {total}` → `Có backup trong 7 ngày {protected}` → `Chưa có backup {unprotected}` (+ `lỗi gần đây {failing}` nếu có) · chú thích `Chỉ tính VM đang chạy trong phạm vi cần backup.` · dòng dưới: `{n} VM chưa thuộc hệ thống nào — chưa biết mức quan trọng.`
- [BF-sys] mục `Hệ thống quan trọng (mức 1–2)` · 3 thanh độc lập: `Đạt RPO {x}/{y}` · `Có bản WORM {x}/{y}` · `Diễn tập trong 12 tháng {x}/{y}` · chú thích `Mỗi thanh đếm số hệ thống, không cộng dồn.` · khối theo hệ thống (gộp an toàn như Capacity): tên · mức · `Bản gần nhất {h} giờ trước / RPO {rpo} giờ` · pill.
- [BF-copy] dòng: `{copyRate}% job sao chép sang kho dự phòng thành công ({days} ngày qua).`
- [BF-trend] mục `Tỷ lệ thành công theo ngày` (ẩn khi < 3 điểm — B-C6).

## 4. Đề xuất (trang 2; `proposal_card_html`; ưu tiên Q3: hệ thống mức 1–2 không backup / vượt RPO > kho crit > độ phủ VM > WORM > diễn tập > lỗi lặp lại > gán chủ hệ thống; tối đa 4)
1. [BR-sys] title `{n} hệ thống quan trọng chưa an toàn: {names3}` · Tình hình `{lý do: x VM chưa có backup / bản gần nhất {h} giờ, vượt RPO {rpo} giờ}` · Ảnh hưởng `Sự cố lúc này sẽ mất tới {h} giờ dữ liệu của hệ thống quan trọng.` · Đề xuất `Đưa {n VM} vào lịch backup và chạy bù ngay; kiểm lịch để bản mới luôn trong {rpo} giờ.` · `Trong tuần này` · needsDecision True · visual target (số hệ thống chưa an toàn → 0).
2. [BR-store] title `Kho backup {name} đã dùng {pct}%` · Tình hình `Còn khoảng {days} ngày trước ngưỡng đầy.` (không có số → bỏ câu) · Ảnh hưởng `Kho đầy thì các lần backup mới sẽ lỗi hàng loạt.` · Đề xuất `Mở rộng khoảng {tb} TB để về dưới {warn}% (đã tính thêm {gb} GB cho VM chưa có backup ở đề xuất độ phủ), hoặc rút ngắn thời gian giữ bản cũ.` · `Quý này` · True · visual computed % đã dùng trước / sau.
3. [BR-cov] title `{n} VM đang chạy chưa có backup` · Tình hình `Độ phủ hiện {pct}%; {n} VM ({gb} GB) chưa nằm trong lịch backup.` · Ảnh hưởng `Mất các VM này là mất hẳn dữ liệu.` · Đề xuất `Chủ hệ thống xác nhận VM cần backup trong 2 tuần; đội hạ tầng thêm vào lịch.` · `Trong 1 tháng` · True · visual computed độ phủ → 100 %.
4. [BR-worm] (Q2) title `{n} hệ thống quan trọng chưa có bản WORM` · Tình hình `Mã độc tống tiền có thể xoá cả bản backup của các hệ thống này.` · Ảnh hưởng `Bị tấn công thì không còn bản sạch để khôi phục.` · Đề xuất: đã có kho WORM → `Cấu hình sao bản backup sang kho WORM cho {n} hệ thống.` (needsDecision False); chưa có → `Đầu tư kho lưu trữ WORM cho hệ thống mức 1–2.` (True) · `Quý này` · visual target.
5. [BR-drill] title `{n} hệ thống quan trọng quá hạn diễn tập khôi phục` · Tình hình `Lần diễn tập gần nhất quá 12 tháng hoặc chưa có.` · Ảnh hưởng `Chưa chứng minh được khôi phục kịp khi có sự cố.` · Đề xuất `Lên lịch diễn tập khôi phục cho {names3} trong quý này, ghi kết quả vào ICO.` · `Quý này` · False · visual target.
6. [BR-fail] title `Lỗi lặp lại: {nhóm lỗi} ({count} lần, {clients} máy)` · Tình hình `{nhóm lỗi} chiếm {share}% số lần lỗi.` · Ảnh hưởng `Các máy này có thể không có bản backup mới.` · Đề xuất `{hành động theo nhóm — mục 5}` · `2–4 tuần` · False · visual computed tỷ lệ thành công → tối đa nếu hết nhóm lỗi này (ghi "tối đa").
7. [BR-owner] (Q1, khi < 50 % VM đang chạy có hệ thống) title `{n} VM chưa thuộc hệ thống nào` · Tình hình `Chưa biết mức quan trọng nên chưa áp được RPO.` · Đề xuất `Gán chủ hệ thống cho các VM này ở trang Hệ thống & Owner.` · False · không hình.
8. [BR-vcsa] title `Sao lưu cấu hình vCenter {vc} đang lỗi` · Đề xuất `Kiểm lịch sao lưu vCenter, chạy lại.` · False · không hình.
- [BD-line] `{n} đề xuất cần lãnh đạo cho ý kiến: {d1}; {d2}.` / rỗng `Kỳ này không có đề xuất cần cho ý kiến.`

## 5. Nhóm lỗi → chữ (theo khoá `group` của `backup/status_codes.py`, không sửa analysis)
Sonnet đọc `GROUPS` / `GROUP_SHORT` / `GROUP_ACTION` và đặt chữ thường cho từng khoá theo mẫu: `connectivity` → `Không kết nối được tới máy` / `Kiểm mạng và dịch vụ backup trên máy`; `snapshot` / `vmware` → `Không chụp được VM` / `Kiểm snapshot cũ và quyền trên vCenter`; `storage` → `Kho backup đầy hoặc lỗi` / `Giải phóng hoặc mở rộng kho`; `partial` → `Backup thiếu một phần` / `Kiểm file bị khoá hoặc quyền đọc`; `policy` / cấu hình → `Lịch backup cấu hình sai` / `Rà lịch cùng đội backup`; khác → `Lỗi khác` / `Xem chi tiết ở bản Kỹ thuật`. Khoá thật khác tên → ghép theo nghĩa, ghi lại.

## 6. Trang 3 — chi tiết
- `Độ phủ theo cụm` (thanh, cụm thấp nhất trước) · `Nguyên nhân lỗi` (nhóm chữ mục 5, số lần, số máy, việc cần làm) · `Kho lưu trữ backup` (thanh đã dùng / ngưỡng cảnh báo / ngưỡng đầy, ngày tới ngưỡng đầy) · `Việc của chủ hệ thống` (5–10 dòng: VM / máy · IP · việc). Khi lọc Owner: mục kho + nguyên nhân lỗi gắn nhãn `toàn hệ thống backup` (B-C5).

## 7. Bản Kỹ thuật
- Dòng phụ `Chi tiết kỹ thuật · {phạm vi} · {days} ngày · {ngày}`; tóm tắt nửa trang (headline + 4 thẻ + D-line).
- `Đọc báo cáo này`: job / client / policy / schedule; RPO theo lịch và theo mức quan trọng (lấy min); WORM; SLP / bản sao; HWM; mã lỗi theo nhóm; độ phủ = VM đang chạy trong phạm vi có job thành công trong 7 ngày.
- Mục giữ dữ liệu cũ (kết quả theo ngày, tuân thủ lịch, nguyên nhân lỗi + mã, client cần xử lý, độ phủ, kho, máy lớn nhất, policy, phát hiện) + mục mới `Khôi phục & DR` (hệ thống: RPO, WORM, diễn tập; VCSA). Bỏ mục "Tiêu chí & nguồn" (gộp vào Đọc báo cáo này). Phụ lục: job lỗi ≤ 200, VM chưa backup ≤ 200, có IP, phần dư "xem Excel".

## 8. Rỗng (B-C8)
- Chưa khai hệ thống / không có mức 1–2: BS-sys / BS-worm `—`, BF-sys thay bằng câu `Chưa khai hệ thống mức 1–2 — khai ở Hệ thống & Owner để theo dõi RPO, bản WORM và diễn tập.`
- Catalog chưa đồng bộ: `Chưa đọc được danh mục bản backup — chưa đánh giá bản WORM.`
- Không có VM: `Chưa có dữ liệu VM.` · Không có job: BH-empty · dr.report lỗi: `Chưa đọc được dữ liệu khôi phục.`
