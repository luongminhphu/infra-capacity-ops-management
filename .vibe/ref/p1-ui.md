# P1 — Kiểm kê giao diện: chi tiết, biểu đồ, menu (12/12/2026)
Nguồn: `frontend/js/routes.js` (PAGES / MENU / VIEWS / PATH_ALIASES), `ui.js`, `views/*.js`, `css/*.css`, MASTER §7–§8. Chỉ đọc, chưa sửa code.

## A. Helper hiển thị chi tiết hiện có
| Helper | File:dòng | Rộng ≥ 1024 px | Hẹp < 1024 px | Ghi chú |
|---|---|---|---|---|
| `uiPaneOrDialog(paneSel, title, code, body, actions)` | ui.js:44 | ghi vào khung phải (`.sp-detail`) | `uiPanelDialog` (#spDialog modal) + 1 mục history, Back đóng | **Gần mẫu nhất.** Dùng ở Opex, Capex, Hợp đồng, Đợt TT, Tờ trình, Hồ sơ chứng từ. Skill spend-module gọi nó là `spPaneOrDialog` — tên cũ, hàm thật là `uiPaneOrDialog` |
| `uiShowFirst(codes, sel, open, paneSel)` | ui.js:38 | tự mở dòng đầu / dòng đang chọn | không làm gì | đi kèm uiPaneOrDialog |
| `.hm-split` + `uiSheet(split, on)` / `uiSheetSet` / `uiSheetMode()` | ui.js:79 / 87 / 128 | 2 cột list + `.hm-detail` (shell.css:22) | `.hm-sheet` ẩn chi tiết; `.hm-open` → chi tiết `position:fixed` toàn màn (marks.css:215, modules.css:860–864), nút `.hm-back`, Esc, Back điện thoại | **Gần mẫu nhất (bản CSS).** Dùng: Inbox (home.js:243), Sự cố (incidents.js:101), Rack & điện (racks.js:65) |
| `.hm-split.cp-split` không `.hm-sheet` | backup.js:324 | 2 cột | xếp chồng list (60dvh) rồi chi tiết bên dưới (shell.css:86) | Client & RPO — chưa có sheet |
| `.sp-split` | marks.css:74/81 | 2 cột 42 % / còn lại | ẩn `.sp-detail`, chi tiết sang #spDialog | lớp riêng của nhóm Tài chính |
| `uiListKeys` / `uiListSelect` / `uiFocusDetail` | ui.js:183 / 213 / 204 | phím J/K/Enter, aria-activedescendant | như nhau | dùng chung cho cả hai cơ chế |
| `uiPanelDialog(title, body, actions)` | ui.js:231 | modal #spDialog, có cờ “chưa lưu” | modal | 40+ chỗ: cả form lẫn **chi tiết lớn** (hệ thống, datastore, alarm, DR, thiết bị DC…) |
| `uiDialog(id, {title, narrow, className})` | ui.js:479 | modal `<dialog>` riêng mỗi id | modal | 21 chỗ (14 file); có chi tiết lớn: Điểm khôi phục (backup_restore.js:18), vấn đề Flex (backup_appliance.js:203), danh sách tài sản (licensing_summary.js:66) |
| `uiConfirm` / `uiAlert` / `uiPrompt` | ui.js:422 / 446 / 452 | hộp xác nhận | như nhau | đúng vai “xác nhận / form ngắn” |
| Trang riêng `#/entity?type=…` | entity.js:39 | trang đầy đủ (tab, timeline, đồ thị tác động) | như nhau | đích của `uiEntityLink` / `uiEntityHref` ở ~20 view → **rời trang** khi bấm tên host/VM/DS |
| Đổi trang tại chỗ theo `?id=` | itsm.js:224, rollout.js:58, ransomware.js:55, hardware.js:224 (`#/hardware?s=&d=`) | danh sách thay bằng trang chi tiết + nút “Về” | như nhau | kiểu “navigator” |
| Thay `#spendMount` không đổi URL | spend_quote.js:256 (So sánh báo giá), spend_renovation.js:149 (Dự án) | trang chi tiết thay danh sách | như nhau | Back trình duyệt không quay lại danh sách |

Kết luận A: có **2 cơ chế list+pane** làm cùng việc (`uiPaneOrDialog`+#spDialog và `.hm-split`+`uiSheet`) và **3 cơ chế khác** (dialog lớn, đổi trang `?id=`, thay mount). Đề xuất: một helper `uiDetail(split, …)` = bản `uiPaneOrDialog` nhưng nhánh hẹp dùng `uiSheet` (sheet CSS) thay #spDialog; #spDialog / `uiDialog` chỉ còn cho form + xác nhận. Trang `#/entity` giữ làm “thẻ đầy đủ” (Ctrl+K, link sâu); từ danh sách thì mở tóm tắt ở khung phải + nút “Mở thẻ đầy đủ”.

## B. Mọi tab trong MENU
Cột “Hiện tại”: R = route / đổi trang, D = hộp thoại lớn, S = khung phải → sheet, P = khung phải → #spDialog, X = mở rộng dòng / `<details>`, E = link sang `#/entity`, — = không có chi tiết (bảng / form / công cụ).
| Mục › Tab | View | Hiện tại | Đổi? | Lý do | Khó |
|---|---|---|---|---|---|
| Trang chủ › Hôm nay | home.js | S (Inbox) | không | đã đúng mẫu | – |
| Trang chủ › Điều hành | executive.js, health_score.js:60 | D (điểm cluster / hệ thống) | có | chi tiết dạng đọc → khung phải | M |
| Trang chủ › KPI 12 tháng | sla.js:94 | — | không | bảng; thiếu biểu đồ (mục C) | – |
| Trang chủ › Lịch hạn | home.js | link sang trang nguồn | không | là danh sách việc | – |
| Capacity › Tổng quan | capacity.js | E (biểu đồ host → entity) | không | tổng quan, link sâu hợp lý | – |
| Capacity › Phát hiện | capacity.js:341 | E | có | danh sách phát hiện → khung phải (lý do + đối tượng) | M |
| Capacity › Xu hướng & biến động | history.js | E | không | trang biểu đồ | – |
| Capacity › Nghẽn tài nguyên | contention.js:151 | D (VM/host + chart) | có | list → khung phải | M |
| Sức khoẻ › Datastore | infra.js:352 | D (+chart lịch sử) | có | list → khung phải | M |
| Sức khoẻ › Snapshot VM | infra.js:201 | — (bảng, E) | không | bảng đủ | – |
| Sức khoẻ › Alarm vCenter | infra.js:80 | D | có | list → khung phải | S |
| Sức khoẻ › Mảng lưu trữ | infra.js:253 | X (`<details>` thẻ) | không | thẻ mở rộng ổn | – |
| Sức khoẻ › Cảm biến host | infra.js:237 | — | không | bảng | – |
| Sức khoẻ › Máy chủ Dell (OME) | hardware.js:125 | R `#/hardware?s=&d=` | có | đổi trang → khung phải, giữ `?s=&d=` để link sâu | M |
| Sức khoẻ › Bảo vệ endpoint | endpoint.js | — (+D ghép tay = form) | không | bảng; dialog là form | – |
| Backup › Tổng quan | backup.js:260 | — | không | – | – |
| Backup › Client & RPO | backup.js:324, backup_restore.js:17 | hm-split không sheet + D lớn “Điểm khôi phục” | có | thêm `.hm-sheet`; Điểm khôi phục vào khung phải (tab con) | M |
| Backup › Job backup | backup.js:415 | — (probe tại chỗ) | không | bảng | – |
| Backup › Chẩn đoán lỗi | backup_diagnose.js:35 | X | không | cụm lỗi đọc theo thứ tự | – |
| Backup › Flex Appliance | backup_appliance.js:175/201 | D (linh kiện, vấn đề) | có | vấn đề → khung phải; linh kiện giữ dialog hẹp | M |
| Backup › Tuân thủ lịch | backup_schedule.js | — (+editor) | không | – | – |
| Backup › Độ phủ VM | backup.js:429 | — | không | – | – |
| Backup › Dung lượng | backup_size.js | — | không | – | – |
| Backup › Lưu trữ backup | backup.js:472 | — | không | – | – |
| Backup › Giả định | backup.js:577 | — (form) | không | công cụ | – |
| Backup › Khôi phục & DR | dr.js:117 | D (hệ thống) | có | list hệ thống → khung phải | S |
| Sự cố › Sự cố | incidents.js:101 | S | không | đã đúng mẫu | – |
| Sự cố › Nhật ký thay đổi | incidents.js (changes) | E | có | dòng thay đổi → khung phải (event + sự cố liên quan) | M |
| Sự cố › Kiểm tra trước thay đổi | prechange.js | — (form → kết quả) | không | công cụ | – |
| Sự cố › Cửa sổ bảo trì | sla.js:8 | — | không | – | – |
| Sự cố › SLA hệ thống | sla.js:62 | — | không | – | – |
| Cấu hình › Lệch cấu hình | config_audit.js | E (+D ngoại lệ = form) | không | bảng phát hiện; dialog là form | – |
| Cấu hình › Vòng đời & bản vá | lifecycle.js | E | không | bảng | – |
| Cấu hình › Kế hoạch nâng cấp | rollout.js:58/159 | R `?id=` | có | list kế hoạch → khung phải | M |
| Cấu hình › Quyền quản trị vCenter | vcaccess.js | — (chọn + xác nhận) | không | – | – |
| Tuân thủ › Agent tiêu chuẩn | agents.js | — (ma trận; D miễn trừ = form) | không | – | – |
| Tuân thủ › Sẵn sàng ransomware | ransomware.js | R `?id=` | có | → khung phải, giữ `?id=` | M |
| Quy hoạch › 4 tab (whatif, planning, sizing, outage) | whatif.js, planning.js, sizing*.js, outage.js | — (công cụ) | không | không có “đối tượng” | – |
| Nhu cầu › Yêu cầu ServiceDesk | itsm.js:133/224 | R `#/demand?id=` | có | → khung phải, body iframe sandbox giữ nguyên | M |
| Nhu cầu › Tổng kết năm / Năm sau | itsm.js | — | không | – | – |
| Nhu cầu › Đối soát cấp mới | itsm.js:582 | X (dòng mở rộng) | không | ít trường | – |
| License › 3 tab | licensing*.js | — / X | không | – | – |
| Kiểm kê › Host & VM | capacity.js:436 | E | có | list → khung phải (tóm tắt + “Mở thẻ đầy đủ”) | L |
| Kiểm kê › Tổng hợp tài sản | licensing_summary.js:64 | D (danh sách mục) | không | là danh sách phụ, dialog chấp nhận được | – |
| Kiểm kê › Thông số host / HĐH guest | licensing_assets.js | X (sửa HĐH tại chỗ) | không | – | – |
| Kiểm kê › Thiết bị Data Center | dc_assets.js:175 | D | có | list → khung phải; form giữ dialog | M |
| Kiểm kê › Rack & điện | racks.js:65 | S | không | đúng mẫu | – |
| Kiểm kê › Đối soát dữ liệu | xcheck.js:48 | D (phát hiện) | có | → khung phải | S |
| Kiểm kê › Tra IP | xcheck.js:224 | — (kết quả tại chỗ) | không | – | – |
| Hệ thống & Owner › Hệ thống | owners.js:300–321 | D lớn + `?id=` | có | → khung phải giữ `?id=` (đích của showback sankey, dr) | L |
| Hệ thống & Owner › VM chưa có owner | owners.js | — (D gán = form) | không | – | – |
| Hệ thống & Owner › Chi phí theo hệ thống | showback.js:182 | D (hệ thống) | có | dùng chung khung hệ thống ở trên | S |
| Hệ thống & Owner › Thu hồi | showback.js:196 | — | không | – | – |
| Ngân sách › Tổng quan / Opex / Capex | spend.js, spend_capex.js | P | có | chỉ đổi nhánh hẹp #spDialog → sheet (đổi trong helper) | S |
| Ngân sách › Ngân sách năm sau | spend_plan.js:307 | D (xem dòng + sửa) | có | xem dòng → khung phải; sửa giữ dialog | M |
| Mua sắm › Nhà cung cấp | spend_quote.js:110 | D (hồ sơ NCC + form) | có | → khung phải | M |
| Mua sắm › So sánh báo giá | spend_quote.js:256 | thay mount, không URL | có | thêm `?code=` hoặc khung phải; Back phải hoạt động | M |
| Mua sắm › Mẫu báo giá đã học | spend_quote.js:661 | — | không | – | – |
| Mua sắm › Tờ trình | spend_proposal.js:240 | P | có | như Opex | S |
| Mua sắm › Quản lý dự án | spend_renovation.js:149 | thay mount, không URL | có | như So sánh báo giá | M |
| Giải pháp & báo giá › 3 tab | bom.js, solution.js | — | không | **ngoài phạm vi, không thêm liên kết** | – |
| Hợp đồng › Hợp đồng / Đợt TT | spend_contract.js:253, payments.js:114 | P | có | đổi trong helper | S |
| Hồ sơ chứng từ | spend_docs.js:301 | P (+D xem file / phóng trang) | có | đổi trong helper; xem file giữ dialog | S |
| Báo cáo › 2 tab | reports.js, archive.js | — | không | – | – |
| Cài đặt › 16 tab | settings, *.js | — (form; D nhỏ) | không | là form | – |

Tổng: 26 tab cần đổi (S 9 · M 15 · L 2). Làm theo thứ tự: (1) helper chung + đổi nhánh hẹp cho nhóm P (7 tab, một chỗ); (2) D → khung phải; (3) R/thay mount → khung phải giữ tham số URL; (4) Host & VM, Hệ thống (L).

## C. Biểu đồ
- Thư viện: **Chart.js 4.6.1** (`vendor/chart-4.6.1.umd.min.js`, nạp lười `uiChart` ui.js:784) cho đường / cột; **ECharts 5.5.1** (`uiEChart` ui.js:809, ngoại lệ MASTER §8 U-05: timeline / sankey / heatmap); Cytoscape 3.30.4 cho đồ thị tác động (entity.js:445).
- Helper: `chartPalette()` ui.js:745 (3 series + `other` + `seq` 5 nấc + band), `chartSeriesColor`, `chartAlpha`, plugin `uiThresholdPlugin` / “Xem bảng” `uiChartTablePlugin` / `uiSeriesStylePlugin`; `uiBullet` ui.js:888, `uiSmallMultiples` ui.js:932; sparkline SVG riêng `hsSpark` health_score.js:9 (nên đưa lên ui.js thành `uiSpark` để dùng lại).
- Đã có: Capacity tổng quan (cột host, cột datastore), Xu hướng (đường), Nghẽn (heatmap ECharts cluster × giờ + đường), Datastore dialog (đường), Điều hành (đường + sparkline điểm), Backup tổng quan (cột theo ngày + đường TB), Lưu trữ backup (đường), Flex (đường), Sự cố (scatter timeline ECharts), Mô phỏng sự cố (đường), Showback (sankey), Sizing (cột / donut / radar / đường), Báo cáo chi phí (cột), Dự án (cột), Giải pháp (đường TCO).

| Trang | Đề xuất cụ thể | Dữ liệu sẵn có (không thêm backend) |
|---|---|---|
| Capacity › Xu hướng | Heatmap cluster × ngày, % CPU / RAM so ngưỡng (thang `seq`, ô > 100 % viền đậm) | `GET /api/dashboard/history?group=cluster&months=3` |
| Capacity › Tổng quan | Đường CPU / RAM toàn tổ chức + vùng dự báo đầy | `GET /api/dashboard/trend?days=90` |
| Trang chủ › KPI 12 tháng | Sparkline trong cột “Xu hướng” mỗi dòng (thay tag ↗/↘) | `GET /api/kpi` (`api.sla.kpiHistory`) |
| Backup › Tổng quan / Chẩn đoán | Heatmap client × ngày số job lỗi (top 30 client) | `GET /api/backup/jobs?days=14&outcome=failed&limit=5000` gom ở client; nếu payload lớn → cần endpoint gom (backend) |
| Sức khoẻ › Datastore | Treemap dung lượng (diện tích = capacity, màu = mức) | `GET /api/infra/datastores`; treemap là loại ECharts mới → thêm vào ngoại lệ U-05 của MASTER |
| Sức khoẻ › Mảng lưu trữ | Sparkline mức dùng trên mỗi thẻ mảng | `GET /api/infra/storage/{source_key}/history` (ít mảng, chấp nhận gọi theo thẻ) |
| Sức khoẻ › Datastore (bảng) | Sparkline 30 ngày trong bảng | **cần backend**: gọi `/infra/datastores/{vc}/{ds}/history` từng dòng = N+1, cấm (quy tắc 8) |
| Hệ thống & Owner › VM chưa có owner | Thanh 100 % (hoặc donut) độ phủ owner theo vCenter | `GET /api/systems/coverage` |
| Tuân thủ › Agent tiêu chuẩn | Heatmap cluster × agent, % đạt | `GET /api/agent-compliance` (ma trận, gom ở client) |
| Sự cố › Sự cố / Nhật ký thay đổi | Cột sự cố theo tháng + đường MTTA / MTTR; đường % thay đổi gây sự cố | `GET /api/incidents/stats`, `GET /api/changes/stats` |
| Nhu cầu › Yêu cầu ServiceDesk | Cột chồng 12 tháng theo loại (cấp mới / resize / thu hồi) | `GET /api/itsm/stats` |
| Sức khoẻ › Máy chủ Dell | Cột số máy hết bảo hành theo quý | `GET /api/hardware` (trường bảo hành) |
| Kiểm kê › Rack & điện | Cột ngang kW dùng / định mức mỗi rack (bullet) | `GET /api/racks` |
| Hệ thống & Owner › Chi phí | Cột chồng chi phí theo phòng ban (bổ sung sankey) | `GET /api/showback` |

## D. Cân đối menu
Hiện tại (số tab): Trang chủ 4 · **Vận hành**: Capacity 4, Sức khoẻ 7, Backup & DR **11**, Sự cố & thay đổi 5, Cấu hình & bản vá 4, Tuân thủ **2** (6 mục / 33 tab) · **Quy hoạch**: Quy hoạch capacity 4, Nhu cầu 4, License 3 (3 / 11) · **Tài sản & Hệ thống**: Kiểm kê 8, Hệ thống & Owner 4 (2 / 12) · **Tài chính**: Ngân sách 4, Mua sắm 5, Giải pháp 3, Hợp đồng 2, Hồ sơ chứng từ **1** (5 / 15) · **Hệ thống**: Báo cáo 2, Cài đặt **16** (2 / 18).

| # | Đề xuất | Sau | PATH_ALIASES cần thêm (cũ → page id) | Khó |
|---|---|---|---|---|
| D1 | Gộp Cấu hình & bản vá + Tuân thủ → **“Bảo mật & tuân thủ”** (key `security`), thêm Bảo vệ endpoint từ Sức khoẻ; chuyển Kế hoạch nâng cấp sang Sự cố & thay đổi | Bảo mật & tuân thủ 6 (Lệch cấu hình, Vòng đời & bản vá, Quyền vCenter, Agent tiêu chuẩn, Bảo vệ endpoint, Sẵn sàng ransomware); Sức khoẻ 6; Sự cố & thay đổi 6 | `conform`→`ops-conform`, `conform/ransomware`→`conform-ransomware` (giữ `?id=`, navIdFromHash chỉ đọc path), `health/endpoint`→`infra-endpoint`, `security/rollout`→`ops-rollout` | S |
| D2 | Chuyển “Bảo mật & tuân thủ” sang miền **“Tài sản & Tuân thủ”** (đổi nhãn miền) | Vận hành 5 mục / 27 tab; Tài sản & Tuân thủ 3 / 18 | không (path theo key mục, không theo miền) | S |
| D3 | Tách Backup & DR 11 → **Backup** (Tổng quan, Client & RPO, Job, Chẩn đoán lỗi, Tuân thủ lịch, Độ phủ VM) + **Lưu trữ & DR** (key `dr`: Flex Appliance, Dung lượng, Lưu trữ backup, Giả định, Khôi phục & DR) | 6 + 5 | `backup/appliance`→`bk-appliance`, `backup/size`→`bk-size`, `backup/storage`→`bk-storage`, `backup/whatif`→`bk-whatif`, `backup/dr`→`bk-dr` | S–M (cùng VIEWS.backup; kiểm tab-bar con của backup.js lấy theo page id) |
| D4 | Kiểm kê 8: chuyển Thông số host + HĐH guest sang License (cùng view `licensing`) | Kiểm kê 6, License 5 | `assets/hardware`→`lic-hardware`, `assets/os`→`lic-os` | S |
| D5 | Hồ sơ chứng từ (1 tab) gộp vào Hợp đồng & thanh toán | Hợp đồng & thanh toán 3; Tài chính 4 mục | `docbundles`→`spend-docs` (`contracts/docs` đã có sẵn). Lưu ý: đây là đảo lại đợt tách 21/11/2026 → hỏi chủ SP | S |
| D6 | Cài đặt 16 → tách 2 mục: **Cài đặt** (Tiêu chí & ngưỡng, Ngưỡng backup, Cảnh báo, Chi phí & nhắc hạn, Nguồn dữ liệu, Đối soát & mô phỏng, Gán owner tự động, Rà soát owner = 8) + **Quản trị** (key `admin`: Người dùng & quyền, Đăng nhập & bảo mật, Tính năng, AI & MCP, Lưu trữ dữ liệu, Sao lưu & khôi phục, Thương hiệu, Thư viện API = 8) | 8 + 8 | `settings/users`, `settings/auth`, `settings/features`, `settings/ai`, `settings/retention`, `settings/cfgbackup`, `settings/brand`, `settings/api` → page id tương ứng (`set-users`, `set-auth`, `set-features`, `set-ai`, `set-retention`, `set-backup`, `set-brand`, `sys-api`) | S (phương án thay: tiêu đề nhóm trong menu con = sửa renderer app.js, M) |
| D7 | Giải pháp & báo giá | giữ nguyên | **không thêm liên kết nào** cho mục này | – |

Sau D1–D6 (rail vẫn 6 icon): Vận hành 5 / 27 · Quy hoạch 3 / 13 · Tài sản & Tuân thủ 3 / 16 · Tài chính 4 / 15 · Hệ thống 3 / 18; không mục nào > 8 tab, không mục 1 tab.
Việc kèm theo khi đổi menu: link do backend sinh (Inbox, email, Discord) đang dùng `#/conform/ransomware` (4), `#/security/rollout` (6), `#/backup/{appliance,size,whatif,dr}`, `#/settings/{users,ai,api}` — alias giữ chạy, nhưng nên sửa sang path mới trong cùng PR; `docs/huong-dan-chi-tiet.md` cập nhật đường dẫn; `test_report_center` / kiểm nav nếu có kiểm theo key.
