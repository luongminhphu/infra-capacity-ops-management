# ICO tự mô tả: mô hình ứng dụng, liên thông dữ liệu và MCP kiến trúc (10/12/2026)

Mục tiêu: AI (và người) nhìn được **toàn bộ** ICO — module, dữ liệu, mức liên thông, mức sử dụng — từ một nguồn,
để đề xuất cải tiến theo khối thống nhất thay vì vá từng mảnh; và có test giữ cho app không phân mảnh trở lại.

Trạng thái: **bản thiết kế, chờ duyệt**. Chưa có code.

---

> **Sửa sau phản biện 10/12** (`.vibe/CHALLENGES.md` F1–F12, ưu tiên hơn phần dưới khi mâu thuẫn):
> bản kê chỉ giữ key / nhãn / miền, thành viên khai bằng trường `module` ngay tại registry sẵn có; bảng gán theo tiền tố tên;
> bỏ job `linkage` (trùng `kpi.py`), thay bằng spike so hai đường ghép VM ↔ backup trước khi gộp; phần tĩnh sinh thành
> `docs/design/ico-archmap.json` bằng `python -m app.archmap`; MCP còn 3 tool (`ico_arch_overview`, `ico_arch_usage`,
> `ico_arch_findings`) sau công tắc `archTools` mặc định tắt; mức dùng chỉ theo route / module, cửa sổ 30 ngày;
> mỗi finding ghi rõ đo được hay khai tay.

## 1. Hiện trạng đo được (khảo sát 10/12/2026)

Quy mô: 388 file Python (~86 nghìn dòng), 171 bảng, ~554 route, 66 view, 22 tool MCP.

### 1.1 Không có khái niệm "module" chung
Cùng một khái niệm được liệt kê ở nhiều danh sách viết tay, không danh sách nào là gốc:

| Khái niệm | Các danh sách riêng | Hệ quả đã thấy |
|---|---|---|
| Module / tính năng | `features.FEATURES` (7), `exports.GROUP_LABELS` (14), `api_catalog.GROUPS` (57 tag), `routes.js` `MENU` (20) + `PAGES[].feature`, `app.js::applyFeatures.groupOn`, `index.html data-rpt-group` | Nhãn lệch: "Ngân sách & chi phí" / "Chi phí & Hợp đồng" / "Ngân sách & hợp đồng". Chỉ 7 module tuỳ chọn có khoá; hạ tầng, sổ CI, owner, sự cố, ITSM… không có khoá nào |
| Họ nguồn | `source_status.FAMILIES` (9), `mcp_server.FAMILIES` (7), `correlation` `SERIAL_FAMILIES` / `IP_SOURCES` | **Bản MCP đã lỗi thời**: thiếu `monitoring`, `std_agents` |
| Job nền | chuỗi trong `scheduler.py` (15), `mcp_server.JOBS` (9), `retention_policy.Spec.job` | **Bản MCP đã lỗi thời**: thiếu dr, score, kpi, monthly, weekly-digest, tls, blob, filetext |
| Nguồn Inbox / sự kiện | `inbox.SOURCE_LABELS` (22) / `PROVIDERS`, `events.SOURCES` (14), `mcp_infra.INCIDENT_SOURCES` (chép tay), `alert_rules`, `healthscore.COMPONENTS` / `SOURCE_PAGE`, `home.js HOME_SOURCE_PAGE` | Chặn theo tính năng mỗi nơi một kiểu (events chỉ backup; home.py tự viết backup / license / spend) |
| Loại CI | `cmdb/models.CI_TYPES`, `events.CI_TYPES` + `TYPE_RANK`, `mcp_infra.BLOCKED_CI_TYPES` | |

### 1.2 Thực thể dữ liệu: có trục nhưng nhiều đường vòng
- **Trục chính**: sổ CI (`ci.id`) — 37 file ngoài gói đọc model CMDB, 7 gói lưu `ci_id`. Trục thứ hai: `systems.id` (23 file).
- **Bảng trạng thái thô vẫn khoá bằng chữ** (vCenter + tên): `contention_state`, `cfg_fact_state`, `datastore_states`, `vc_alarm_states`,
  `host_health_states`, `tls_cert_state`, `vc_product_state`… → phần lớn nơi đọc đi vòng qua CI.
- **Ghép lại thứ đã ghép**:
  - VM ↔ backup client: builder đã ghi liên kết `protected_by`, nhưng 8 module (backup analysis / service, dr, showback, outage, itsm/fulfil…)
    vẫn ghép lại bằng `vm_client_keys` lúc đọc, và hàm này không chuẩn hoá IP như builder → có thể cho kết quả khác thẻ CI.
  - VM → IP: `vm_ip.py` dựng chỉ mục riêng từ snapshot (~29 file dùng) song song với khoá `ip` của CI.
  - Opex ↔ thiết bị: 5 nơi, 3 luật tên máy khác nhau (builder, `services/entities`, `dc_assets`, `correlation/index`, `procurement/dossier`).
  - `serial_alias` chỉ đối soát dùng; builder sổ CI bỏ qua → hai bên có thể bất đồng trên cùng một máy chủ.
  - `short_name` viết lại bằng `split(".")[0]` ở 4 nơi thay vì `shared/identity.short_name`.
- **Thực thể dùng chung chưa có**:
  - **Nhà cung cấp**: `spend_vendors` (FK) và chữ tự do ở `sol_vendor_quote`, `doc_items`, `dc_assets.brand`.
  - **Người / đơn vị**: `users`, `systems.owner_email` / `department`, `opex_items.owner_*`, `itsm_request.requester_email` / `department`,
    `spend_cost_centers` — ba khái niệm "đơn vị" không nối nhau; chỉ `owners/access.py` nối email user ↔ owner.
  - **Báo giá**: `quotations` (spend) và `sol_vendor_quote` (solution) — hai kho.
- **Đảo dữ liệu**: `spend` (~43 bảng) chỉ chạm hạ tầng qua `opex_assets.serial` / `host_name` (chữ thô); hợp đồng, Capex, báo giá,
  đề xuất, thanh toán không có khoá hạ tầng. `solution/` và `bom` đứng riêng. `outage/` khoá bằng chữ, không `ci_id`.
- **Dữ liệu thu mà không dùng**: `ipam_vlan` (chỉ đếm), `zbx_host.serial` (0 nơi đọc), cảnh báo vCenter / sức khoẻ host / cảnh báo storage /
  `hw_alert` / `hw_component_health` không gắn CI, không vào thẻ đối tượng.

### 1.3 AI hiện chỉ thấy vận hành + dữ liệu hạ tầng
MCP có 22 tool: log, request chậm, job, độ tươi dữ liệu, và (tuỳ chọn) dữ liệu hạ tầng. **Không tool nào mô tả chính ứng dụng**
(module, bảng, liên thông, mức dùng). Vì vậy AI chỉ đề xuất được theo mảnh người dùng đưa vào.

---

## 2. Thiết kế: ba lớp

```
 ┌──────────────────────── Lớp 3: MCP kiến trúc (chỉ đọc, admin) ────────────────────────┐
 │ ico_arch_modules · ico_arch_module · ico_arch_entities · ico_arch_linkage ·             │
 │ ico_arch_usage · ico_arch_findings · prompt ico_architect_review                       │
 └──────────────▲───────────────────────────▲───────────────────────────▲─────────────────┘
                │                           │                           │
 ┌──── Lớp 1: Bản kê module ────┐  ┌── Lớp 2: Hợp đồng thực thể ──┐  ┌── Số đo sống ──────────┐
 │ app/modules.py (MODULES)     │  │ app/entities.py (ENTITIES)   │  │ perf_buckets (request) │
 │ + test: mọi tag / bảng / page│  │ + Column/Table info={entity, │  │ job_runs, report_archive│
 │ / export / nguồn Inbox / job │  │   key} + test: bảng mới phải │  │ ai_runs, metrics kind   │
 │ thuộc đúng 1 module          │  │   khai thực thể              │  │ "linkage" (mỗi ngày)    │
 └──────────────────────────────┘  └──────────────────────────────┘  └─────────────────────────┘
```

### 2.1 Lớp 1 — Bản kê module (`backend/app/modules.py`)
Một danh sách **duy nhất** các module (~25), mỗi mục:

```python
Module(key="backup", label="Backup", domain="ops",            # miền của MENU
       packages=("backup", "dr"),                             # → bảng (Model.__module__), code
       tags=("backup", "dr"),                                 # router tag → route
       feature="backup",                                      # khoá bật / tắt (None = luôn bật)
       pages=("backup", "backup-clients", "dr"),              # id trong routes.js PAGES
       inbox=("backup", "dr"), events=("backup",),            # nguồn Inbox / sự kiện
       jobs=("sync:netbackup", "dr"), exports=("backup",),    # job_runs, nhóm exports.py
       settings=("backup_",),                                 # tiền tố app_settings
       entities_out=("backup_client",), entities_in=("vm", "system"))
```

- **Chỉ thêm, không đổi hành vi**: các danh sách cũ giữ nguyên ở đợt đầu; test `test_module_manifest.py` bắt buộc mỗi router tag,
  mỗi bảng, mỗi page, mỗi export, mỗi nguồn Inbox / sự kiện, mỗi job thuộc **đúng một** module, và nhãn trùng thì phải giống nhau.
  → Thêm tính năng mà quên khai = test đỏ, thay vì phát hiện khi dùng.
- Đợt sau dẫn xuất dần các danh sách chép tay từ đây (trước hết `mcp_server.FAMILIES` / `JOBS` đang lỗi thời, `INCIDENT_SOURCES`,
  chặn theo tính năng của Inbox / sự kiện).
- Frontend: `routes.js` không đọc Python; test so `PAGES` / `MENU` (parse như `test_frontend_links.py` đã làm) với `MODULES.pages`.

### 2.2 Lớp 2 — Hợp đồng thực thể (`backend/app/entities.py`)
- `ENTITIES`: ~16 thực thể thật (vm, host, cluster, datastore, physical_server, storage_array, backup_client, endpoint, ip, network, system,
  person, org_unit, vendor, contract, request, incident) — mỗi cái: khoá chuẩn (CI type / bảng gốc), hàm chuẩn hoá trong `shared/identity.py`.
- Mỗi cột tham chiếu thực thể khai bằng `Column(..., info={"entity": "vm", "key": "ci_id" | "vc_name" | "serial" | "ip" | "fqdn" | "text"})`
  (SQLAlchemy `info` — **không đổi schema**). Test: bảng mới có cột tên `*_key`, `vm_name`, `serial`, `ip`, `ci_id`, `host*`… mà chưa khai → đỏ.
- **Số liên thông sống** (`linkage.py`, chạy ở leader mỗi ngày, lưu `metrics` kind `linkage` để xem xu hướng), ví dụ:

  | Cặp | Đo |
  |---|---|
  | VM đang bật → hệ thống / owner | % có `system_members` |
  | VM → IP, → backup client, → Sophos, → HSOC / PMP / SDP, → phiếu ITSM | % có liên kết CI tương ứng |
  | Máy chủ vật lý → bảo hành Dell, → Opex, → thiết bị DC, → IPAM | % theo serial |
  | Opex → thiết bị / hệ thống; hợp đồng → nhà cung cấp chuẩn | % có khoá |
  | Phiếu ITSM → hệ thống; người yêu cầu → user / đơn vị | % |
  | Bảng trạng thái → CI | % dòng ghép được `ci_id` (đo mức "đi vòng") |

  Cặp được sinh từ `ENTITIES` + `info`, không viết tay từng truy vấn khi có thể; cặp đặc thù khai thêm trong `linkage.py`.

### 2.3 Lớp 3 — MCP kiến trúc (`backend/app/mcp_arch.py`)
Chỉ đọc, chỉ admin (token MCP hiện có), **không trả tên máy / IP / người** — chỉ siêu dữ liệu và con số, nên không cần `Masker`.

| Tool | Trả về | Nguồn |
|---|---|---|
| `ico_arch_modules` | Danh sách module: miền, bật / tắt, số route / bảng / page / export / job, thực thể vào / ra | `MODULES` + `api_catalog.build` + `Base.metadata` + `exports` |
| `ico_arch_module` | Chi tiết một module: route (summary, quyền), bảng (số dòng, lần ghi gần nhất), page, export, nguồn Inbox, job (lần chạy, lỗi), cài đặt, phụ thuộc vào / ra (import giữa gói, đo bằng `ast` một lần / tiến trình) | như trên + `job_runs` |
| `ico_arch_entities` | Đồ thị thực thể: bảng nào tham chiếu thực thể nào bằng khoá gì (CI / chữ) | `ENTITIES` + `info` |
| `ico_arch_linkage` | Ma trận liên thông hiện tại + xu hướng 90 ngày | `linkage` / `metrics` |
| `ico_arch_usage` | Mức dùng theo module / route / page / báo cáo / AI trong 30–90 ngày; route, export không ai gọi | `perf_buckets`, `report_archive`, `ai_runs`, `audit_log` |
| `ico_arch_findings` | "Mùi kiến trúc" tính tự động: danh sách lệch bản kê, bảng không ai đọc / không ghi, cột thu mà không hiển thị, module không có Inbox / báo cáo / thẻ đối tượng, đường ghép trùng (khai trong `ENTITIES.matchers`), import chéo giữa module bỏ qua service | tổng hợp các tool trên |
| prompt `ico_architect_review` | Hướng dẫn AI: modules → entities → linkage → usage → findings → đề xuất theo khối, mỗi đề xuất nêu bằng chứng (số), tác động, rủi ro, PR | — |

Mức dùng thật cần dữ liệu production → MCP chạy trên pod thật (token admin). Trên máy dev / Claude Code, cùng các hàm được gọi qua
`python -m app.archmap` để in JSON (không cần DB cho phần tĩnh).

---

## 2.4 Lớp 4 — Bản đồ giao diện + AI đóng vai người dùng (yêu cầu chủ SP 10/12)

Vấn đề: 6 miền · 20 mục · 88 trang, thêm theo từng tính năng; người dùng không nhớ tính năng nằm ở mục nào.
Nguyên tắc: không đoán bố cục bằng cảm giác — đo bằng **kiểm thử cây menu (tree testing)** trước và sau khi sắp xếp lại.

1. **Bản đồ UI tĩnh** (sinh bởi `python -m app.archmap`, cùng file JSON): miền → mục → tab; mỗi trang: nhãn, mô tả (`desc` đã có ở
   88/88 trang), module, feature / quyền, thực thể hiển thị, file xuất, liên kết sang trang khác (`data-nav-link`, ~68 chỗ) vào / ra,
   số cú bấm từ Trang chủ. Tool MCP `ico_arch_ui`.
2. **Hành vi thật** (không ghi người dùng, không ghi chữ gõ):
   - `page_views` (K1c): lượt mở mỗi trang mỗi ngày.
   - `page_flows`: cặp (trang trước → trang sau) mỗi ngày — trang hay đi liền nhau nên ở gần nhau.
   - Lượt đến trang qua Ctrl + K so với qua menu — trang chủ yếu được tìm bằng Ctrl + K là trang khó thấy trên menu.
3. **Bộ việc theo vai** (`docs/design/ux-tasks.json`, commit): 4 vai (Điều hành, Kỹ thuật vận hành, Tài chính, Owner hệ thống),
   mỗi vai ~10 việc thật ("Hợp đồng nào sắp hết hạn?", "VM này có backup không?") + trang đích đúng.
4. **AI đóng vai người dùng** (prompt MCP `ico_ux_review` + script chạy offline): với mỗi việc, AI chỉ thấy nhãn menu (như người mới),
   chọn đường đi; so với trang đích → tỷ lệ tìm đúng lần đầu, số bước, mục gây nhầm. Kết hợp lượt dùng thật để xếp ưu tiên.
   Đề xuất bố cục mới = bản sửa `MENU` + `PATH_ALIASES` (giữ link cũ), chỉ áp dụng khi điểm tree test tăng và chủ SP duyệt.
5. **Nhìn bằng mắt**: trong Claude Code, chụp trang bằng `ui_audit.js` / `impeccable shot` để rà bố cục trong trang (MCP không gửi ảnh).

Giả thuyết ban đầu cần tree test xác nhận (không sửa trước khi đo):
- Mục quá mỏng: Tuân thủ (1 tab), Hồ sơ chứng từ (1 tab), Cấu hình & bản vá (2 tab). Mục quá dày: Cài đặt (15 tab), Backup & DR (9 tab).
- Cùng chủ đề tách nhiều nơi: chi phí (Hệ thống & Owner ↔ Tài chính), license (Kiểm kê có "Thông số host" / "HĐH guest", License ở Quy hoạch),
  endpoint Sophos (Sức khoẻ hạ tầng) ↔ Agent tiêu chuẩn (Tuân thủ), KPI (Trang chủ) ↔ SLA (Sự cố & thay đổi).
- Ctrl + K đã tìm theo nhãn + mô tả trang nhưng chưa có từ đồng nghĩa (`kw`) — "hợp đồng", "contract", "gia hạn" nên cùng ra một trang.

## 3. Luồng cải tiến liên tục

```
 Đo ──► AI kiến trúc sư đọc (prompt ico_architect_review) ──► Đề xuất theo khối (bằng chứng + số)
  ▲                                                                   │
  │                                                                   ▼
 Số liên thông / findings giảm ◄── Test bản kê + hợp đồng chặn tái phát ◄── Vòng cowork (PLAN → Gate → code)
```

- Mỗi tháng (hoặc trước mỗi đợt lớn) chạy prompt kiến trúc trên production → ghi kết quả vào `docs/design/` như các review cũ.
- Mục tiêu đo được, ví dụ: findings "danh sách lệch" = 0; % bảng trạng thái ghép được `ci_id` tăng; số đường ghép trùng giảm về 1 mỗi cặp.

---

## 4. Lộ trình tái cấu trúc (mỗi đợt một PR, đo trước / sau bằng chính MCP mới)

| Đợt | Nội dung | Rủi ro | Đổi hành vi |
|---|---|---|---|
| **K1** | `modules.py` + test bản kê; sửa ngay 2 danh sách MCP lỗi thời bằng cách dẫn xuất | Thấp | Không (trừ MCP sync_history đủ họ / job) |
| **K2** | `entities.py` + `info` trên cột + test; `linkage.py` + job `linkage`; 6 tool MCP + prompt; bộ đánh giá MCP thêm câu kiến trúc | Trung bình (MCP, job leader) | Không |
| **K3** | Một đường ghép mỗi cặp: 8 nơi `vm_client_keys` → liên kết CI `protected_by`; `serial_alias` vào builder; Opex ↔ thiết bị chỉ qua liên kết CI `covers` (cột `opex_assets.serial_key` chuẩn hoá, additive); `short_name` dùng helper | Cao (số liệu backup / DR / showback có thể đổi — đo bằng `ico_arch_linkage` trước / sau) | Có, có chủ đích |
| **K4** | Thực thể dùng chung: nhà cung cấp (gộp vendor của solution vào `spend_vendors`), đơn vị / người (một bảng `org_units`, nối department / cost center / requester), một kho báo giá | Cao (schema, tiền) | Có |
| **K5** | Gắn tín hiệu mồ côi vào CI: cảnh báo vCenter / sức khoẻ host / storage / `hw_alert` → sự kiện + thẻ đối tượng; `ipam_vlan` → mạng; `zbx_host.serial` → máy chủ vật lý | Trung bình | Có (thêm thông tin) |
| **K6** | Dẫn xuất danh sách còn chép tay (nguồn Inbox → page, chặn theo tính năng ở Inbox / sự kiện, nhóm báo cáo) từ `MODULES` | Thấp | Không |

K1–K2 là nền: làm xong thì các đợt sau có số đo trước / sau, và AI đề xuất được K3+ bằng dữ liệu thật thay vì đọc code từng mảnh.

---

## 5. Ràng buộc giữ nguyên
- Chỉ đọc mọi nguồn (quy tắc 1) — các tool mới chỉ đọc DB của ICO.
- Không đổi schema ở K1–K2 (`info` là siêu dữ liệu Python). K3+ theo quy tắc 4 (additive, chạy được SQLite + PostgreSQL).
- MCP: token admin, tool mới có `outputSchema`, annotation, phân trang (skill `mcp-builder`), không trả tên / IP / email.
- Job `linkage` chỉ chạy ở leader, idempotent (một điểm / ngày như `score`).
