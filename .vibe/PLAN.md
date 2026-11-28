# Mục tiêu
Trang **Kiểm kê → Tổng hợp tài sản** (`#/assets/summary`): một màn hình gom hiện trạng tài sản HW + SW từ mọi nguồn đã thu thập
(máy chủ vật lý, host ảo hoá, VM theo HĐH, mảng lưu trữ, thiết bị DC, endpoint Sophos + độ phủ %) và **nhu cầu license suy ra**
(VMware per-core, Windows Server Std/DC, Windows client, Sophos server / computer, SQL Server), có PDF + Excel ở Trung tâm báo cáo.

# Review hiện trạng (Bước 0)
- Chưa có trang gom HW + SW + license. Dữ liệu nằm rải: `lic-hardware` (thông số host), `lic-os` (HĐH guest, `os_classify.summarize`),
  `lic-assess` (VMware + Windows Server, `licensing/assess.assess`), `infra-endpoint` (Sophos, `endpoint/service.report` kpi
  coveragePct), `hardware` (OME), `dc-assets` (sổ thiết bị DC), `/api/ci/stats` (CI theo loại, có `physical_server`).
- Không có nguồn kiểm kê phần mềm cài trong guest → **SQL Server không có dữ liệu trực tiếp**.
- Sophos `ep_endpoint.type` = server | computer, `os_platform` → đếm được máy trạm (Windows client vật lý).

# Ngoài phạm vi
- Không thêm nguồn thu thập mới, không đọc phần mềm trong guest (quy tắc 1).
- Không đổi phép tính `assess.py` / `capacity.py` (chỉ gọi lại).
- Không lọc theo owner (license là toàn tổ chức); chỉ lọc theo vCenter nếu có (dùng lại scope licensing).

# Ràng buộc & quyết định
- D1: Một nguồn số `backend/app/licensing/summary.py::build(db, license_on)` cho trang / PDF / Excel. Toàn tổ chức, không lọc vCenter / owner (C-04).
- D2 Phần cứng: số chính = CI `physical_server` active (khử trùng theo service tag), tách "chạy ảo hoá" (có hypervisor_host cùng serial / liên kết) và
  "bare-metal"; host ảo hoá theo platform (vmware / proxmox / nutanix) + socket / core; mảng lưu trữ; OME; thiết bị DC theo nhóm (đối chiếu, không cộng).
- D3 Ảo hoá: VM tổng / bật / tắt, theo `os_classify` category + phiên bản Windows / Linux (dùng `summarize`).
- D4 Endpoint: Sophos theo type server / computer × platform; VM máy chủ (windows_server + linux, bật, không appliance) có / thiếu agent
  qua `endpoint.service._vm_cis` → độ phủ %; P01 chỉ tham chiếu (C-01). Không gọi `endpoint.report` (C-08).
- D5 Phần mềm (MỚI — người dùng chọn Sophos XDR): đọc chương trình đã cài qua **Sophos XDR Data Lake** (query `windows_programs`),
  ngày một lần, chỉ giữ dòng thuộc sản phẩm có license (SQL Server, Office / M365 Apps, Visio, Project) vào bảng mới `ep_software`.
  Ngoại lệ quy tắc 1: `POST {region}/xdr-query/v1/queries/runs` (chạy truy vấn đọc Data Lake, không chạm máy) — thêm vào CLAUDE.md
  trong cùng thay đổi. Tenant không có XDR (403 / 404) → ghi chú trên `ep_source_state`, không làm hỏng đồng bộ endpoint.
  Tài liệu API Sophos không tải được trong phiên (developer.sophos.com bị chặn) → đường dẫn / tên cột gom ở hằng số, parser chịu nhiều tên cột,
  ghi "chưa đối chiếu tài liệu" trong docs.
- D6 License (mỗi dòng: product, label, unit, demand, entitled|None, shortfall|None, basis, confidence, gaps):
  - VMware per-core, Windows Server Std / DC: nguyên từ `assess`; gaps thêm bare-metal Windows (C-03).
  - Sophos server = VM máy chủ cần bảo vệ (D4) + endpoint server không ghép VM (bare-metal / ngoài vCenter); Sophos computer = computer còn sống ≤ 7 ngày.
  - Windows client = Sophos computer Windows còn sống chưa ghép VM (không VDI — người dùng). Hostname trùng → gaps (C-02).
  - SQL Server Std / Ent: endpoint có SQL Server từ D5; edition theo tên (Express / Developer miễn phí, bỏ); không rõ edition → Standard + gaps.
    Core / VM = chẵn lên(max(4, vCPU)) (pack 2); máy vật lý không ghép VM → gaps "chưa có số core".
  - Office / Visio / Project: chỉ đếm số máy (thông tin), không quyền sử dụng.
  - Quyền sử dụng: mở rộng `LicenseEntitlement` — product mới `sophos_server`, `sophos_computer`, `win_client`, `sql_std`, `sql_ent`;
    metric mới `device` (Sophos / Windows client); SQL dùng core / pack2. Product là String(32) không CHECK → không đổi cột.
  - license_on = feature `license` bật; tắt → entitled / shortfall = None (C-05).
- D7 Route: endpoint ở `routers/licensing.py::router` (không feature), `GET /api/licensing/summary`, `/summary.pdf`, `/summary.xlsx`, `get_current_user`.
  Tab mới `['assets-summary', 'summary', 'Tổng hợp tài sản']` trong MENU assets, `inventory` vẫn mặc định. `exports.py` feature None, Trung tâm báo cáo
  nhóm Capacity (không bị ẩn theo module License).
- D8 Schema: bảng mới `ep_software` (create_all), cột additive `ep_source_state.software_at` (DateTime), `software_note` (Text).

# Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q` pass; test mới: `test_endpoint_software.py` (allow chặn POST khác, parser, store, 403 không hỏng sync, nhịp ngày),
      `test_asset_summary.py` (số liệu cụ thể từng dòng license, khử trùng, SQL core, entitled None khi tắt license).
- [ ] `test_report_center.py`, `test_owner_access.py` pass.
- [ ] Demo mở `#/assets/summary` có số mọi khối; `ui_audit.js` 1440 + 390 px sạch.
- [ ] pyflakes sạch; CLAUDE.md quy tắc 1 + bản đồ code + `docs/huong-dan-chi-tiet.md` cập nhật.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | Sophos XDR: client + allow + parser + `ep_software` + nhịp ngày + demo (SQL / Office + 3 computer) + test + CLAUDE.md quy tắc 1 | — | Cao | review |
| T-02 | `licensing/summary.py` + mở rộng entitlement (product / metric, router validate) + test số liệu | T-01 | Cao | doing |
| T-03 | Router summary + `report_asset_summary.py` + `excel_asset_summary.py` + `exports.py` | T-02 | TB | todo |
| T-04 | Frontend: route / tab / view `licensing_summary.js` + form entitlement metric device + Trung tâm báo cáo + CSS + docs | T-03 | TB | todo |
