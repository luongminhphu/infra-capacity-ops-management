# Bản đồ tổng thể ICO — báo cáo Graphify

Ngày dựng: 2026-11-21 · commit `93f8264` · Graphify `graphifyy==0.9.114` (skill `graphify`).
Đồ thị đầy đủ nằm ở `graphify-out/` (đã `.gitignore`): `graph.html` (mở bằng trình duyệt), `graph.json`, `GRAPH_REPORT.md`.
File này là bản tóm tắt có chọn lọc, viết lại bằng tiếng Việt, để Claude và cả nhóm đọc nhanh mà không cần dựng lại đồ thị.

## 1. Phạm vi quét

| Phần | Số file | Cách đọc |
|---|---|---|
| Code (`backend/`, `frontend/`, `k8s/`, `.github/`, `docker-compose.yml`) | 454 | AST cục bộ, không gọi AI |
| Tài liệu (`CLAUDE.md`, `README.md`, `docs/**/*.md`, `design-system/ico/`, `frontend/index.html`) | 21 | 4 subagent Claude đọc hết từng file, độ phủ 100 % |
| Bỏ qua | — | 200 ảnh, `.claude/`, `.agents/` (skill bên thứ ba), file giấy phép, 9 mock HTML trong `docs/design/redesign/*/` |

Kết quả: **9.834 node · 32.158 cạnh · 282 cộng đồng**. 91 % cạnh là EXTRACTED (có trong code / tài liệu),
9 % INFERRED (độ tin cậy trung bình 0,92), 0 % AMBIGUOUS. Chi phí đọc tài liệu khoảng 826 nghìn token (không có `GEMINI_API_KEY`).

Phân bố node theo khu vực (top): `backend/app` file gốc 1.705 · `backend/tests` 1.436 · `frontend/js` 1.148 ·
`backend/app/routers` 941 · `frontend/vendor` 761 · `spend/` 413 · `k8s/` 232 · `owners/` 199 · `backup/` 171 · `itsm/` 163 ·
`shared/` 148 · `hardware/` 136 · `vcenter/` 120. Khoảng 880 node là ký hiệu ngoài (thư viện) không gắn file.

## 2. Kiến trúc nhìn từ đồ thị

Các cộng đồng lớn khớp với bản đồ code trong `CLAUDE.md`. Gom lại thành 6 tầng:

1. **Thu thập (chỉ đọc)**: vCenter client, Proxmox / Nutanix / VCSA, NetBackup client, Pure / NetApp, Dell OME (collector + parser),
   GestióIP, ServiceDesk Plus. Mỗi nguồn có `demo_generator` cùng cộng đồng với client, đúng quy tắc 2.
2. **Điều phối nền**: `collectors/scheduler.py` + `config.py`, `leader.py` + `collectors/locks.py` (bầu leader, khoá theo nguồn),
   `collectors/retention.py`, `jobruns`.
3. **Mô hình dữ liệu dùng chung**: sổ CI (`cmdb/registry`, `cmdb/builder` + `shared/identity`), hệ thống & owner (+ luật gán tự động),
   kho sự kiện / sự cố, hộp việc (`inbox.py`).
4. **Tính toán nghiệp vụ**: capacity (`capacity.py` ⇄ `core.js`, cùng một cộng đồng với `test_core_js_parity.py`), planning / sizing,
   licensing, backup analysis, healthscore, contention, baseline, lifecycle, DR, showback.
5. **Chi phí & Hợp đồng (`spend/`)**: cụm lớn nhất về nghiệp vụ, tách thành Opex, Capex, báo giá nhà cung cấp, đề xuất,
   thanh toán & file, cải tạo, kế hoạch năm sau, nhập Excel.
6. **Trình bày**: helper PDF (`report_pdf.py`, `pdf_kit.py`), báo cáo sizing / tháng, Excel (`excel_style.py`), router API,
   frontend `ui.js` + các view.

## 3. Node trung tâm (nhiều cạnh nhất)

| # | Node | Cạnh | Ý nghĩa |
|---|---|---|---|
| 1 | `User` | 632 | Model người dùng, đi qua gần như mọi router (quyền, audit) |
| 2 | `get_settings()` | 281 | Cấu hình + danh sách nguồn; cầu nối giữa ~60 cộng đồng |
| 3 | `esc()` | 135 | Escape HTML cho PDF / web (quy tắc 7) |
| 4 | `tn` | 131 | Biến trong Chart.js đã minify — nhiễu, bỏ qua |
| 5 | `Ci` | 127 | Model sổ CI — xương sống ICO v2 |
| 6 | `_login()` | 117 | Helper đăng nhập trong test |
| 7 | `audit()` | 113 | Ghi nhật ký thao tác |
| 8 | Hướng dẫn chi tiết | 106 | `docs/huong-dan-chi-tiet.md` nối tới hầu hết tính năng |
| 9 | `OpexItem` | 100 | Trục của module Chi phí |
| 10 | `AuditLog` | 89 | Bảng nhật ký thao tác |

Đọc nhanh: phân quyền (`User`, `get_current_user`, `require_admin`) và cấu hình (`get_settings`) là hai điểm mọi module phụ thuộc.
Sửa ở đó ảnh hưởng toàn app, nên cần chạy đủ test (nhất là `test_owner_access.py`, `test_feature_gates.py`).

## 4. Vòng import

Graphify báo 15 vòng import 2 file. Đã kiểm tay, **không vòng nào gây lỗi khi nạp**:

- 13 vòng `models.py` ⇄ `<gói>/models.py` (spend, cmdb, owners, hardware, ipam, events, itsm, baseline, lifecycle, contention,
  dr, monthly, showback): `models.py` import các gói ở cuối file (`# noqa: E402`) để đăng ký bảng vào `Base.metadata`. Có chủ đích.
- `backup/service.py` ⇄ `dr/service.py`: `backup/service.py` import `dr` trong hàm (lazy).
- `sizing.py` ⇄ `sizing_advisory.py`: `sizing_advisory` import `sizing` trong hàm (lazy).

Nếu tách thêm gói mới có `models.py`, giữ đúng mẫu này (import ở cuối `models.py`).

## 5. Liên kết tài liệu ↔ code đáng chú ý

- *Mã đối soát (FNV-1a)* trong hướng dẫn → `capacity.finding_code()` (và `core.js`): tài liệu và code chỉ cùng một hàm.
- *What-if license* → `capacity.evaluate_ha_headroom()`.
- *Biến động tài nguyên theo thời gian* → `database.ensure_schema()`.
- *Tổng kết năm + kế hoạch năm sau* → `itsm/annual.build()`.
- *Sizing máy chủ* → `sizing_advisory.AdvisoryThresholds`.

Các nhóm luồng (hyperedge) tài liệu nêu rõ:

- **Nguồn dữ liệu chỉ đọc**: vCenter, NetBackup, Dell OME, GestióIP, ServiceDesk Plus, Pure / NetApp.
- **Hộp việc → kho sự kiện → sự cố → điểm sức khoẻ** (kèm sổ CI và cảnh báo Discord 90 %).
- **Đầu vào Kế hoạch năm sau**: kế hoạch ngân sách, tổng kết năm, thiết bị DC, đối chiếu bảo hành, vòng đời & bảo mật.
- **Trung tâm báo cáo**: `exports.py` + `reports.js` + `#viewReports` + `test_report_center.py` (quy tắc 10).
- **Xương sống ICO v2**: sổ CI (G1) → hệ thống & owner (G2) → kho sự kiện (G5).
- **Vòng đối soát**: chỉ mục serial + IP → xcheck → phát hiện (`ico-correlation.md`).
- **Báo giá**: nhận dạng → kiểm công thức → ghép dòng → so sánh trước VAT → phiếu đánh giá → chọn.

## 6. Điểm yếu đồ thị phát hiện

- **Cộng đồng ít liên kết**: Chart.js vendor (5 cụm, cohesion ≈ 0,02) — là thư viện, không cần sửa.
  `test_spend_opex.py` + `test_dc_assets.py` (cohesion 0,035) — file test lớn nhiều chủ đề, có thể tách khi sửa tới.
- **51 khái niệm trong tài liệu gần như không nối với code**, ví dụ *Lịch việc & nhắc hạn*, *Tìm kiếm chung (Ctrl + K)*,
  *Chuẩn hoá BOM*, *Inventory — lọc VM theo cluster*, *Chế độ DEMO*. Nghĩa là tài liệu chưa nêu tên file / hàm cho các mục này
  (code vẫn có: `routers/home.py`, `routers/entities.py`, `bom.py`…). Bổ sung tên file vào `docs/huong-dan-chi-tiet.md` sẽ giúp tra cứu.
- `User` có 537 cạnh INFERRED (vd. với `contract_summary()`, `read_invoice()`): suy ra từ tham số `user: User`, chưa kiểm từng cạnh.

## 7. Câu hỏi đồ thị trả lời tốt

- Vì sao `User` / `get_settings()` là cầu nối giữa nhiều module — đổi chữ ký thì module nào vỡ?
- Thiết kế *Super app* (`docs/design/super-app.md`) chạm tới những phần nào của code (inbox, scope, `core.js`, `ui.js`, owner scope)?
- Đường đi từ một nguồn (vd. Dell OME) tới sổ CI, hộp việc và sự cố.

## 8. Dùng lại / dựng lại

Hỏi đồ thị có sẵn (sau khi đã dựng trong phiên):

```bash
graphify query "Dell OME đi vào sổ CI thế nào"
```

```bash
graphify path "get_settings()" "Ci"
```

Dựng lại sau khi code đổi: chạy `/graphify . --update` (chỉ đọc lại file mới / đã sửa; tài liệu không đổi lấy từ cache).
`graphify-out/` không commit, nên phiên mới (container mới) phải dựng lại từ đầu. Phần AST miễn phí; phần tài liệu tốn token như mục 1.

### Giới hạn của đồ thị

- Kiểm tra sức khoẻ báo 1.803 cạnh trỏ tới ký hiệu không có trong đồ thị (đa số là lệnh gọi sang thư viện ngoài) và 51 cạnh tự vòng.
  Đồ thị vẫn dùng được, nhưng thiếu một phần quan hệ với thư viện.
- 16 trong 1.182 cạnh do subagent viết trỏ tới ID thư mục / tài liệu không có node riêng (vd. `backend_app_backup`) và bị bỏ khi dựng.
- Nhãn cộng đồng: 60 cụm lớn nhất đặt tên tay, các cụm còn lại lấy theo file chiếm nhiều node nhất.
