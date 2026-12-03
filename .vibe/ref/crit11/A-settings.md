# Assessment A — Cài đặt (13 tab `#/settings/*`)

Ảnh: `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit11/A4/settings*-{d,m}.png` (+ `-c*.png` cắt đoạn), `dark-settings_sources.png`.
Đo DOM: không cuộn ngang trang ở 390 px trên cả 13 tab; không `input[type=date]`; ô chọn file đều qua `uiDropzone`; không nhãn chứa "(tuỳ chọn)". Chiều cao trang: Cảnh báo 5.039 px (desktop) / 8.360 px (390), Chi phí 2.673 / 5.436, AI 3.062 / 4.509.

## Điểm heuristic (22/40)

| # | Heuristic | Điểm | Lý do một dòng |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 3 | Trạng thái kết nối từng nguồn, lần dọn gần nhất, chi phí AI tháng, nút Lưu xám khi chưa đổi (Lưu trữ) — tốt; nhưng trang dài không báo "có thay đổi chưa lưu". |
| H2 | Khớp thế giới thực | 2 | Rò thuật ngữ kỹ thuật: `AUTH_MODE`, `ConfigMap: 180`, `Custom attribute`, "netbackup: … fixed: …", `low / medium / high`, `Server`. |
| H3 | Kiểm soát & tự do | 2 | Có "Về mặc định" ở vài khung, `uiConfirm` cho Dọn ngay; nhưng "Chạy ngay" báo cáo tháng gửi email thật không hỏi lại, và không có hoàn tác sau lưu. |
| H4 | Nhất quán | 1 | 9+ kiểu lưu khác nhau (Lưu ngưỡng, Lưu quy tắc, Lưu, Lưu site, Lưu SMTP, Lưu người ký A, Lưu checklist, "Lưu" từng dòng dạng chữ); nhãn Demo vừa là `uiTag` vừa là pill THEO DÕI; ngày giờ 3 định dạng. |
| H5 | Phòng lỗi | 2 | `type=number` min/max cho quy tắc đối soát, select cho mức; nhưng ngày lễ gõ tay YYYY-MM-DD trong textarea, bảng "Dữ liệu mồ côi" mời xoá dữ liệu của nguồn đang chạy. |
| H6 | Nhận biết hơn nhớ | 2 | Nhóm tab có nhãn (Ngưỡng & thông báo / Dữ liệu / Owner / Truy cập) tốt; nhưng X06 có hai ô số "30 ngày / 14 ngày" không nhãn hiện, ở 390 px cột bật/tắt và mức của bảng cảnh báo bị đẩy ra khỏi khung nhìn. |
| H7 | Linh hoạt / hiệu quả | 2 | Không tìm được cài đặt theo tên (Ctrl K không phủ cài đặt), không bật/tắt hàng loạt 40 quy tắc đối soát. |
| H8 | Thẩm mỹ tối giản | 2 | Tab Cảnh báo gộp 4 việc khác nhau (cảnh báo, báo cáo tháng, 40 quy tắc đối soát, mô phỏng site DR); Chi phí gộp 9 khối; bảng 14 dòng toàn số 0 ở AI. |
| H9 | Phục hồi lỗi | 3 | `uiSetStatus` tại form với lỗi từ API; dòng "Chưa có kênh…" chỉ đường tới nơi sửa. |
| H10 | Trợ giúp | 3 | Câu dẫn panel + `field-help` dưới ô cụ thể (mặc định, đơn vị), `ⓘ` ở tiêu chí; đôi chỗ thành đoạn văn dài (Tài khoản chỉ đọc NBU, MCP). |

## Độ riêng của thiết kế
**Đúng hệ thống, nhưng là "trang cấu hình kỹ sư viết cho kỹ sư"**: token infra-ops, nhóm tab có nhãn, `uiDropzone`, field-help đúng MASTER §6. Phần riêng của ICO (đọc chỉ-đọc, ISO 27001 tag trong Lưu trữ, mã quy tắc S/I/X/P) có hiện diện. Điểm yếu là kiến trúc thông tin: tab đặt theo nơi code nằm (`infra.js` render cả Cảnh báo + Báo cáo tháng + Đối soát + DR site) chứ không theo tác vụ của admin.

## 3 điểm mạnh
1. Tab Cài đặt có 4 nhóm `role="group"` có nhãn, dưới 640 px thành một ô chọn "Mục" (MASTER §6) — khung tab không còn chiếm 446 px.
2. Lưu trữ dữ liệu: mỗi loại có số dòng, cũ nhất, "Sẽ xoá ở lần dọn tới", tag *Bằng chứng ISO 27001 · tối thiểu 12 tháng* — admin thấy hậu quả trước khi đổi; "Dọn ngay" có `uiConfirm` (`retention.js:91`).
3. Ngưỡng backup: mỗi ô có field-help "Mặc định: N" ngay dưới — dễ đối chiếu, có "Về mặc định".

## Vấn đề ưu tiên

### P1 — "Dữ liệu mồ côi" xếp dữ liệu Sophos đang chạy vào "Nền tảng ảo hoá" và mời xoá
- **Ở đâu**: `backend/app/orphans.py:51` (`NetIface` trong họ `vcenter`, khoá `source_key`) + `:32` FAMILIES; render `frontend/js/views/sources.js:114-127`.
- **Người dùng thấy**: `sophos-demo · Nền tảng ảo hoá · 373 dòng · Card mạng / IP (đối soát)` với nút đỏ "Xoá dữ liệu", trong khi nguồn Sophos ngay trên bảng đang "Kết nối tốt".
- **Vì sao**: `net_iface` có cả dòng kind `sophos` (và có thể `ome`/`gestioip`), nhưng chỉ đối chiếu với khoá vCenter → báo nhầm mồ côi; admin tin nhãn sẽ xoá IP đối soát của nguồn đang dùng (có xác nhận, dữ liệu về lại ở lần đồng bộ sau, nhưng Tra IP / lịch sử `ip_binding` lệch trong khoảng đó). Mất tin cậy với cả khối.
- **Sửa**: lọc `NetIface` theo `kind` của họ (hoặc so `source_key` với mọi nguồn đang cấu hình) trước khi gọi là mồ côi; nhãn họ lấy theo kind thật.
- **Lệnh**: (lỗi logic — giao cho coder) sau đó `/impeccable harden sources`.

### P1 — "Chạy ngay" báo cáo tháng gửi email thật mà không xác nhận
- **Ở đâu**: `frontend/js/views/infra.js:412` (nút), `:427-433` (`POST /monthly-report/run` trực tiếp).
- **Thấy**: hàng 4 nút "Xem trước bản tin tuần · Chạy bản tin tuần · Chạy ngay · Lưu"; nếu admin vừa bỏ tick "Chạy thử", "Chạy ngay" gửi PDF tới toàn bộ lãnh đạo ngay.
- **Vì sao**: gửi ra ngoài không thu hồi được (vùng nhạy cảm *Gửi ra ngoài*); nút cùng kích cỡ, đứng sát "Lưu".
- **Sửa**: `uiConfirm("Gửi báo cáo tháng N tới X người nhận ngay?")` khi không ở chế độ chạy thử; đổi nhãn theo chế độ ("Chạy thử ngay" / "Gửi ngay"); tách nhóm nút gửi khỏi "Lưu".
- **Lệnh**: `/impeccable harden settings-alerts`, `/impeccable clarify`.

### P1 — Bảng "Cảnh báo vận hành" ở 390 px giấu cột điều khiển
- **Ở đâu**: `js/views/infra.js:499-502` (bảng 4 cột Nguồn / Gửi cảnh báo / Gửi từ mức / Kênh); ảnh `settings_alerts-m-c0.png`.
- **Thấy**: chỉ thấy cột "Nguồn"; công tắc bật và select mức nằm sau cuộn ngang trong vùng 11 dòng.
- **Vì sao**: người trực trên điện thoại (PRODUCT: 390 px phải dùng được) không thấy cảnh báo nào đang tắt (Lệch cấu hình đang tắt).
- **Sửa**: < 640 px mỗi nguồn thành một dòng 2 tầng (tên + công tắc; select mức full width), bỏ cột Kênh lặp "Chưa có kênh".
- **Lệnh**: `/impeccable adapt settings-alerts`.

### P1 — Tab "Cảnh báo" gộp 4 tác vụ, dài 5.000 / 8.360 px
- **Ở đâu**: `infra.js` (renderMonthlySettings, renderXcheckRules), `index.html:1427` (Mô phỏng sự cố: site & storage unit).
- **Thấy**: cuộn qua 40 quy tắc đối soát để tới cấu hình site DR; "Mô phỏng sự cố" không phải cảnh báo.
- **Vì sao**: wall of options; vi phạm "tính năng giống nhau ở cùng một mục" (MASTER §6). Admin phải nhớ site DR nằm dưới Cảnh báo.
- **Sửa**: tách "Quy tắc đối soát" thành tab riêng nhóm *Dữ liệu*; chuyển "Site & storage unit" về Ngưỡng backup (hoặc Backup → Khôi phục & DR); giữ Cảnh báo = kênh + mức + giờ im lặng + báo cáo định kỳ. Cập nhật `PATH_ALIASES`.
- **Lệnh**: `/impeccable layout settings`, `/impeccable distill`.

### P1 — 13 nút "+ thêm nguồn" cùng trọng lượng
- **Ở đâu**: `index.html:1306` và nhóm nút trong panel *Kết nối nguồn dữ liệu*; ảnh `settings_sources-{d,m}.png` (390 px: 7 hàng nút).
- **Thấy**: Proxmox VE, Nutanix, Pure, NetApp, Dell OME, GestióIP, Zabbix, Sophos, ServiceDesk, Máy chủ backup, vCenter + "Chuyển từ biến môi trường".
- **Vì sao**: > 8 lựa chọn ở một điểm quyết định; việc hiếm (thêm nguồn) chiếm chỗ hơn danh sách nguồn (việc thường: xem trạng thái / đồng bộ).
- **Sửa**: một nút "Thêm nguồn" mở hộp thoại chọn loại theo nhóm (Ảo hoá / Backup / Storage / Phần cứng / IPAM / ITSM / Endpoint / Giám sát) — trùng nhóm `source_status.py`.
- **Lệnh**: `/impeccable distill sources`.

### P2 — Màu trạng thái dùng cho chế độ DEMO
- **Ở đâu**: `frontend/js/app.js:577` (`i.cls === 'demo' ? 'warn'`), bảng *Nguồn dữ liệu* đầu tab.
- **Thấy**: DC1 / DC2 "THEO DÕI"-style pill vàng có mắt, trong khi bảng ngay dưới cùng nguồn đó là `uiTag('Demo')` (`sources.js:33`).
- **Vì sao**: The Status Is Not Decoration Rule; người trực đọc vàng = có vấn đề.
- **Sửa**: `uiTag('Demo')` như `sources.js`; hoặc bỏ hẳn bảng vCenter trùng với bảng kết nối.
- **Lệnh**: `/impeccable polish`.

### P2 — Nhãn vi phạm MASTER §6 và quy tắc ngày dd/mm/yyyy
- **Ở đâu**: `infra.js:406` "Người nhận (cách nhau dấu phẩy)", `:407` "Ngày nghỉ lễ (YYYY-MM-DD)" (textarea), `spend_admin.js:233` cùng mẫu; `ai.js:45` option `low/medium/high`; người ký A/B và Trung tâm chi phí chỉ có placeholder ("Anh / Chị", "Họ và tên", "Chức vụ", "Mã").
- **Thấy**: nhãn kèm hướng dẫn; ngày lễ ISO trái quy tắc vi-VN; ô không nhãn hiện.
- **Sửa**: "Người nhận" + field-help; ngày lễ thành danh sách `input[data-date]` thêm/xoá (hoặc ít nhất nhận dd/mm/yyyy); option "Thấp / Vừa / Cao"; nhãn hiện (hoặc `sr-only` + tiêu đề cột) cho hàng người ký.
- **Lệnh**: `/impeccable clarify settings`, `/impeccable harden`.

### P2 — Danh sách VM không kèm IP (quy tắc 9) ở Gán owner tự động
- **Ở đâu**: `js/views/owners.js:728` cột "Ví dụ VM".
- **Thấy**: khối 8–10 tên VM nối bằng dấu phẩy, ngắt giữa tên ("vc1-prod-cluster-a-vm-" / "015"), không IP.
- **Sửa**: hiển thị 3 VM đầu dạng chip `tên · IP` + "và N VM khác" (mở danh sách); dùng `vm_ip.attach`.
- **Lệnh**: `/impeccable distill owners`.

### P2 — AI: tắt nhà cung cấp nhưng 14 tác vụ vẫn tick và bảng 14 dòng 0
- **Ở đâu**: `js/views/ai.js:45-55` (khối "Tác vụ AI"), bảng "Theo tác vụ (tháng này)".
- **Thấy**: "Nhà cung cấp: Không dùng AI" cùng lúc 14 checkbox bật, model, API key; bảng toàn 0.
- **Sửa**: khi provider = none, thu gọn (disabled + một câu "Chọn nhà cung cấp để bật tác vụ"); ẩn bảng khi tổng lượt gọi = 0. Chuyển "Tổng kết bằng AI trong PDF — Tuỳ chọn của riêng bạn" (`index.html:1432`) ra khỏi trang admin (tuỳ chọn cá nhân ở Trung tâm báo cáo).
- **Lệnh**: `/impeccable distill settings-ai`.

### P2 — Huy hiệu "Admin" nền xanh primary trên mọi panel
- **Ở đâu**: `frontend/css/modules.css:83` `.badge-admin` (background `--btn-primary-bg`).
- **Thấy**: 10+ khối xanh đặc nhỏ cạnh tiêu đề — trông như nút.
- **Vì sao**: The One Accent Rule (primary chỉ cho hành động chính); cả trang Cài đặt vốn chỉ admin vào.
- **Sửa**: đổi sang `uiTag('Admin')` trung tính, hoặc bỏ khi toàn trang là admin-only.
- **Lệnh**: `/impeccable quieter settings`.

## Lỗi nhỏ
- Ngày giờ 3 kiểu trên cùng tab Nguồn: `20:00:20 2/12/2026`, `20:00 02-12`, `02/12/2026` (Lưu trữ) — dùng `timeutil`/`fmtDate` một kiểu.
- Bảng Lưu trữ: cột "Dung lượng" toàn "—" và "Tổng dung lượng: —" (demo / SQLite) — ẩn cột khi không đo được; cột "Giữ" lệch vị trí giữa 5 bảng con (mỗi bảng tự co).
- Bảng kết nối nguồn (desktop) bị cắt giữa dòng `nbu.demo` trong vùng cuộn cố định cao — không có dấu hiệu còn dòng.
- X06 hai ô số không nhãn hiện (chỉ `sr-only`, `infra.js:466`); người nhìn không biết 30 / 14 là gì.
- Spend: mỗi dòng "Loại chi phí" có nút "Lưu" dạng chữ; ở 390 px cột %, Dùng, Lưu bị đẩy khỏi khung.
- Tiêu chí: hai checkbox CPU / RAM disabled xám nhạt (khó đọc, có thể < 4,5:1) — dùng tag "Luôn bật".
- Ngưỡng đánh giá: ô số rộng 520 px cho giá trị 1–2 chữ số.
- "Thương hiệu" nằm trong nhóm *Truy cập*.
- Ngưỡng backup ở 390 px: nút "Lưu ngưỡng" ở đầu, form 19 ô ở dưới — không có nút lưu ở cuối.

## Persona red flags
- **Admin hạ tầng mới (Sam, cẩn trọng)**: thấy "Dữ liệu mồ côi" của Sophos đang chạy với nút đỏ — hoặc xoá nhầm, hoặc mất tin vào bảng; muốn chỉnh "Lệch cấu hình" cảnh báo trên điện thoại nhưng không thấy công tắc.
- **Alex (power user)**: không tìm được "giờ im lặng" hay "RPO theo mức" bằng Ctrl K; 40 quy tắc đối soát không bật/tắt theo nhóm; phải bấm 9 nút lưu khác nhau trong tab Chi phí, sợ mất thay đổi khi chuyển tab.
- **Nhân sự chi phí**: tab "Chi phí & nhắc hạn" dài 2.700 px gồm năm tài chính, SMTP, kênh, tờ trình, người ký, checklist thanh toán — không có mục lục; ô người ký chỉ có placeholder, gõ xong không còn biết ô nào là "Chức vụ".
