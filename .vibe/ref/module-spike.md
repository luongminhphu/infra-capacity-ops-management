# Spike K1a — phân bố module (tạo bởi script, không sửa code app)

Nguồn đếm: `app.routes` có `/api` (581 route, mỗi route 1 tag), 171 bảng `Base.metadata`, 115 file phẳng `backend/app/*.py`, 88 page `routes.js`, 63 export, 22 nguồn Inbox, 14 nguồn sự kiện, 26 job (17 tên `jobruns.timed` / `_timed` + 9 họ `sync:<family>` từ `source_status.FAMILIES`).

Đã đủ mọi thứ chưa? Chưa gán: không

## 1. Bảng phân bố

| Module | Nhãn | Miền | tag | route | bảng | file | page | export | inbox | sự kiện | job |
|---|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| `platform` | Nền tảng (đăng nhập, cài đặt, Trang chủ, báo cáo, quan sát) | system | 13 | 72 | 20 | 33 | 13 | 0 | 1 | 0 | 5 |
| `sources` | Nguồn dữ liệu & trạng thái kết nối | system | 1 | 13 | 1 | 3 | 1 | 0 | 0 | 0 | 0 |
| `ai` | AI & MCP | system | 2 | 15 | 4 | 9 | 1 | 0 | 0 | 0 | 0 |
| `capacity` | Capacity & xu hướng | ops | 5 | 10 | 5 | 4 | 5 | 3 | 2 | 1 | 1 |
| `infra_health` | Sức khoẻ hạ tầng (datastore, snapshot, alarm, storage) | ops | 1 | 13 | 7 | 3 | 5 | 2 | 5 | 5 | 1 |
| `contention` | Nghẽn tài nguyên | ops | 1 | 3 | 1 | 0 | 1 | 0 | 1 | 1 | 0 |
| `events` | Sự cố, thay đổi, SLA, bảo trì | ops | 3 | 14 | 7 | 4 | 4 | 2 | 0 | 0 | 1 |
| `insight` | Điểm sức khoẻ, KPI, báo cáo tháng, ISO | ops | 3 | 10 | 4 | 3 | 1 | 3 | 0 | 0 | 4 |
| `backup` | Backup (NetBackup) | ops | 1 | 16 | 6 | 2 | 9 | 2 | 1 | 1 | 1 |
| `dr` | Khôi phục & DR | ops | 1 | 7 | 4 | 2 | 1 | 2 | 1 | 1 | 1 |
| `hardware` | Phần cứng Dell OME & thiết bị Data Center | ops | 2 | 12 | 10 | 3 | 2 | 2 | 2 | 1 | 1 |
| `security` | Cấu hình & bản vá (baseline, vòng đời, TLS) | ops | 2 | 14 | 7 | 4 | 2 | 4 | 2 | 2 | 1 |
| `endpoint` | Endpoint & agent tiêu chuẩn (Sophos, Fleet, PMP, Zabbix) | ops | 2 | 16 | 11 | 4 | 2 | 5 | 2 | 1 | 3 |
| `planning` | Quy hoạch: dự phóng, what-if, sizing | plan | 1 | 12 | 1 | 10 | 3 | 2 | 0 | 0 | 0 |
| `outage` | Mô phỏng sự cố | plan | 1 | 7 | 3 | 2 | 1 | 2 | 0 | 0 | 0 |
| `itsm` | Nhu cầu hạ tầng (ServiceDesk Plus) | plan | 1 | 23 | 9 | 4 | 4 | 4 | 0 | 0 | 1 |
| `cmdb` | Sổ CI | assets | 1 | 7 | 3 | 1 | 0 | 1 | 0 | 0 | 1 |
| `correlation` | Đối soát dữ liệu & IPAM | assets | 1 | 12 | 9 | 2 | 3 | 2 | 1 | 1 | 2 |
| `owners` | Hệ thống & Owner, rà soát | assets | 3 | 54 | 9 | 4 | 5 | 5 | 2 | 0 | 2 |
| `showback` | Showback & thu hồi | assets | 1 | 6 | 1 | 3 | 2 | 3 | 0 | 0 | 0 |
| `licensing` | License & HĐH | assets | 1 | 26 | 4 | 3 | 6 | 3 | 1 | 0 | 0 |
| `spend` | Ngân sách, Opex, Capex | finance | 6 | 75 | 15 | 5 | 7 | 6 | 1 | 0 | 0 |
| `contracts` | Hợp đồng, thanh toán, đề xuất, hồ sơ chứng từ | finance | 4 | 71 | 13 | 0 | 4 | 0 | 0 | 0 | 1 |
| `quotes` | Báo giá, giải pháp, BOM | finance | 3 | 47 | 13 | 5 | 5 | 7 | 0 | 0 | 0 |
| `renovation` | Quản lý dự án cải tạo | finance | 1 | 26 | 4 | 2 | 1 | 3 | 0 | 0 | 0 |
| **Tổng** | | | **61** | **581** | **171** | **115** | **88** | **63** | **22** | **14** | **26** |

## 2. Platform

- route: 72/581 = 12.4 % (ngưỡng 25 %)
- bảng: 20/171 = 11.7 % (ngưỡng 25 %)
- file phẳng: 33/115 = 28.7 % (không có ngưỡng; nhiều file là hạ tầng chung: config, models, security, pdf_kit…)
- Đạt ngưỡng; không phải chia lại. `sources` và `ai` tách khỏi platform từ đầu (nếu gộp: route 17.2 %, bảng 14.6 %).

## 3. Quy tắc gán (để kiểm lại)

- tag → module: bảng `TAGS` trong script (61 tag, route lấy theo tag đầu).
- bảng → module theo **tiền tố tên bảng, tiền tố dài nhất thắng**; riêng `ci`, `ci_key`, `ci_link` khớp chính xác (tiền tố `ci` trần sẽ nuốt nhầm). Bảng tiền tố → module:

| Tiền tố | Module |
|---|---|
| `api_tokens`, `app_`, `audit_log`, `cache_entry`, `inbox_`, `job_runs`, `login_failure`, `passkey_invites`, `user`, `perf_buckets`, `report_archive`, `report_logo`, `metric_`, `spend_smtp_config`, `spend_notify_channels` | platform |
| `data_sources` | sources |
| `ai_`, `import_mappings`, `spend_ai_config` | ai |
| `cluster_aggregates`, `compliance_findings`, `host_snapshots`, `vm_snapshots`, `snapshot_runs` | capacity |
| `datastore_states`, `vc_alarm_states`, `host_health_states`, `vm_snapshot_states`, `storage_` | infra_health |
| `contention_` | contention |
| `ops_`, `change_`, `maint_window` | events |
| `monthly_`, `weekly_digest` | insight |
| `backup_` | backup |
| `backup_image`, `vcsa_`, `restore_drill` | dr |
| `hw_`, `dc_assets` | hardware |
| `cfg_`, `lifecycle_`, `vmsa_`, `tls_`, `vc_product_state` | security |
| `ep_`, `std_agent_`, `zbx_` | endpoint |
| `sizing_` | planning |
| `outage_` | outage |
| `itsm_` | itsm |
| `serial_`, `ip_binding`, `net_iface`, `xcheck_`, `ipam_` | correlation |
| `systems`, `system_members`, `owner_`, `review_` | owners |
| `showback_` | showback |
| `license_`, `vm_os_overrides` | licensing |
| `spend_`, `spend_file`, `opex_`, `capex_`, `budget_plan` | spend |
| `spend_payment_doc_defaults`, `contract`, `payment_documents`, `proposal`, `doc_` | contracts |
| `spend_quote_layouts`, `quotation`, `quote_`, `sol_`, `evaluation_` | quotes |
| `renovation_`, `project_milestones` | renovation |
| `ci`, `ci_key`, `ci_link` (chính xác) | cmdb |

Bảng chọn theo tên **không theo tiền tố** (ngoại lệ gán riêng, lệch với module 'tự nhiên' của tiền tố): `spend_ai_config`→ai, `spend_smtp_config` / `spend_notify_channels`→platform, `spend_payment_doc_defaults`→contracts, `spend_quote_layouts`→quotes, `import_mappings`→ai, `vm_os_overrides`→licensing, `vm_snapshot_states`→infra_health (trái với `vm_snapshots`→capacity), `backup_image*`→dr (trái với `backup_`→backup).

File phẳng và export, page, job: gán theo bảng prefix trong script (`FILES`, `EXPORT_ID`, `PAGES`, `JOBS`).

## 4. Danh sách chi tiết theo module

### `platform` — Nền tảng (đăng nhập, cài đặt, Trang chủ, báo cáo, quan sát) (system)
- tag: admin, admin-users, app-config, auth, entities, export, exports, health, home, report-archive, reports, retention, settings
- table: api_tokens, app_logs, app_settings, audit_log, cache_entry, inbox_acks, inbox_assignments, job_runs, login_failure, metric_points, metric_rollups, passkey_invites, perf_buckets, report_archive, report_logo, spend_notify_channels, spend_smtp_config, user_passkeys, user_prefs, users
- file: api_catalog, auth_entra, blob_jobs, config, database, downloads, excel_style, exports, features, http_guard, inbox, jobruns, leader, login_guard, main, metrics, models, observability, pagination, passkeys, pdf_kit, report_archive, report_pdf, report_view, retention_policy, schemas, scope, secrets_box, security, seed, seed_history, timeutil, vm_ip
- page: agenda, entity, home, report-archive, reports, set-alerts, set-auth, set-brand, set-features, set-retention, set-users, settings, sys-api
- inbox: storage_blob
- job: blob, filetext, metrics, retention, retention-manual

### `sources` — Nguồn dữ liệu & trạng thái kết nối (system)
- tag: sources
- table: data_sources
- file: orphans, source_status, sources
- page: set-sources

### `ai` — AI & MCP (system)
- tag: ai, ai-data
- table: ai_cache, ai_runs, import_mappings, spend_ai_config
- file: ai_advanced, ai_data, ai_platform, ai_tasks, ask_ico, mcp_config, mcp_extra, mcp_infra, mcp_server
- page: set-ai

### `capacity` — Capacity & xu hướng (ops)
- tag: compliance, dashboard, data, import, vcenters
- table: cluster_aggregates, compliance_findings, host_snapshots, snapshot_runs, vm_snapshots
- file: capacity, data_access, history, platforms
- page: compliance, dashboard, executive, history, inventory
- export: capacity-pdf, inventory-csv, inventory-xlsx
- inbox: capacity, runway
- event: capacity
- job: sync:virtualization

### `infra_health` — Sức khoẻ hạ tầng (datastore, snapshot, alarm, storage) (ops)
- tag: infra
- table: datastore_states, host_health_states, storage_alert_states, storage_array_states, storage_volume_states, vc_alarm_states, vm_snapshot_states
- file: excel_infra, infra, report_infra
- page: infra-alarm, infra-ds, infra-health, infra-snap, infra-storage
- export: infra-pdf, infra-xlsx
- inbox: alarm, datastore, health, snapshot, storage
- event: alarm, datastore, health, snapshot, storage
- job: sync:storage

### `contention` — Nghẽn tài nguyên (ops)
- tag: contention
- table: contention_state
- page: cap-contention
- inbox: contention
- event: contention

### `events` — Sự cố, thay đổi, SLA, bảo trì (ops)
- tag: changes, incidents, sla
- table: change_cursor, change_log, maint_window, ops_alert_state, ops_event, ops_event_open, ops_incident
- file: alert_rules, excel_incidents, ops_alerts, report_incidents
- page: changes, incidents, maintenance, sla
- export: incidents-pdf, incidents-xlsx
- job: alerts

### `insight` — Điểm sức khoẻ, KPI, báo cáo tháng, ISO (ops)
- tag: evidence, health-score, monthly-report
- table: monthly_report_config, monthly_report_notice, monthly_report_run, weekly_digest_notice
- file: kpi, report_evidence, report_monthly
- page: kpi
- export: evidence-pdf, evidence-zip, monthly-pdf
- job: kpi, monthly, score, weekly-digest

### `backup` — Backup (NetBackup) (ops)
- tag: backup
- table: backup_jobs, backup_policy_snapshots, backup_schedule_rules, backup_scope_rules, backup_storage_snapshots, backup_sync_runs
- file: excel_backup, report_backup
- page: bk-clients, bk-config, bk-coverage, bk-jobs, bk-overview, bk-schedule, bk-size, bk-storage, bk-whatif
- export: backup-pdf, backup-xlsx
- inbox: backup
- event: backup
- job: sync:backup

### `dr` — Khôi phục & DR (ops)
- tag: dr
- table: backup_image, backup_image_state, restore_drill, vcsa_state
- file: excel_dr, report_dr
- page: bk-dr
- export: dr-pdf, dr-xlsx
- inbox: dr
- event: dr
- job: dr

### `hardware` — Phần cứng Dell OME & thiết bị Data Center (ops)
- tag: dc-assets, hardware
- table: dc_assets, hw_alert, hw_component_health, hw_device_inventory, hw_device_state, hw_disk_state, hw_firmware_state, hw_part_state, hw_source_state, hw_warranty
- file: dc_assets, excel_hardware, report_hardware
- page: dc-assets, hardware
- export: hardware-pdf, hardware-xlsx
- inbox: asset, hardware
- event: hardware
- job: sync:hardware

### `security` — Cấu hình & bản vá (baseline, vòng đời, TLS) (ops)
- tag: baseline, lifecycle
- table: cfg_exception, cfg_fact_state, cfg_rule, lifecycle_eogs, tls_cert_state, vc_product_state, vmsa_advisory
- file: excel_baseline, excel_lifecycle, report_baseline, report_lifecycle
- page: infra-config, infra-lifecycle
- export: baseline-pdf, baseline-xlsx, lifecycle-pdf, lifecycle-xlsx
- inbox: config, lifecycle
- event: config, lifecycle
- job: tls

### `endpoint` — Endpoint & agent tiêu chuẩn (Sophos, Fleet, PMP, Zabbix) (ops)
- tag: agent_compliance, endpoint
- table: ep_alert, ep_endpoint, ep_software, ep_source_state, ep_vm_match, ep_vm_pin, std_agent_exemption, std_agent_host, std_agent_source_state, zbx_host, zbx_source_state
- file: excel_agents, excel_endpoint, report_agents, report_endpoint
- page: infra-endpoint, ops-conform
- export: agents-pdf-exec, agents-pdf-tech, agents-xlsx, endpoint-pdf, endpoint-xlsx
- inbox: agents, endpoint
- event: endpoint
- job: sync:endpoint, sync:monitoring, sync:std_agents

### `planning` — Quy hoạch: dự phóng, what-if, sizing (plan)
- tag: sizing
- table: sizing_scenario
- file: excel_sizing, planning, report_planning, report_sizing, report_sizing_brief, report_sizing_charts, report_sizing_full, sizing, sizing_advisory, sizing_brief
- page: planning, sizing, whatif
- export: sizing-pdf, sizing-xlsx

### `outage` — Mô phỏng sự cố (plan)
- tag: outage
- table: outage_site, outage_site_member, outage_storage_unit
- file: excel_outage, report_outage
- page: outage
- export: outage-pdf, outage-xlsx

### `itsm` — Nhu cầu hạ tầng (ServiceDesk Plus) (plan)
- tag: itsm
- table: itsm_label_evidence, itsm_label_map, itsm_label_proposal, itsm_project_map, itsm_request, itsm_request_ci, itsm_request_line, itsm_source_state, itsm_year_plan
- file: excel_annual, excel_provision, report_annual, report_provision
- page: itsm-annual, itsm-plan, itsm-provision, itsm-requests
- export: annual-pdf, annual-xlsx, provision-pdf, provision-xlsx
- job: sync:itsm

### `cmdb` — Sổ CI (assets)
- tag: cmdb
- table: ci, ci_key, ci_link
- file: excel_cmdb
- export: ci-xlsx
- job: cmdb

### `correlation` — Đối soát dữ liệu & IPAM (assets)
- tag: correlation
- table: ip_binding, ipam_host, ipam_network, ipam_source_state, ipam_vlan, net_iface, serial_alias, serial_index, xcheck_finding
- file: excel_xcheck, report_xcheck
- page: assets-ip, assets-xcheck, set-xcheck
- export: xcheck-pdf, xcheck-xlsx
- inbox: xcheck
- event: xcheck
- job: sync:ipam, xcheck

### `owners` — Hệ thống & Owner, rà soát (assets)
- tag: owner-portal, owner-reviews, owners
- table: owner_mail_templates, owner_proposals, owner_rules, owner_sequences, review_campaigns, review_items, review_notices, system_members, systems
- file: excel_review, excel_systems, report_review, report_systems
- page: owner-review, set-owners, set-reviews, systems, systems-unowned
- export: review-pdf, review-xlsx, systems-vm-pdf, systems-vm-xlsx, systems-xlsx
- inbox: review, system
- job: owners, reviews

### `showback` — Showback & thu hồi (assets)
- tag: showback
- table: showback_price
- file: excel_reclaim, excel_showback, report_showback
- page: systems-reclaim, systems-showback
- export: reclaim-xlsx, showback-pdf, showback-xlsx

### `licensing` — License & HĐH (assets)
- tag: licensing
- table: license_assessments, license_entitlements, license_rule_sets, vm_os_overrides
- file: excel_asset_summary, report_asset_summary, report_license
- page: assets-summary, lic-assess, lic-hardware, lic-os, lic-snapshots, lic-whatif
- export: asset-summary-pdf, asset-summary-xlsx, license-pdf
- inbox: license

### `spend` — Ngân sách, Opex, Capex (finance)
- tag: spend, spend-admin, spend-capex, spend-import, spend-plans, spend-reports
- table: budget_plan_lines, budget_plans, capex_items, capex_projects, opex_assets, opex_attachments, opex_items, spend_categories, spend_cost_centers, spend_file_text, spend_files, spend_reminder_log, spend_saved_filters, spend_sequences, spend_vendors
- file: excel_budget_plan, excel_procurement, excel_spend, report_procurement, report_spend
- page: set-spend, spend-capex, spend-item, spend-opex, spend-overview, spend-plan, spend-vendors
- export: budget-pdf, budget-plan-xlsx, budget-xlsx, procurement-docx, procurement-pdf, procurement-xlsx
- inbox: spend

### `contracts` — Hợp đồng, thanh toán, đề xuất, hồ sơ chứng từ (finance)
- tag: spend-contracts, spend-docs, spend-payments, spend-proposals
- table: contract_payments, contract_versions, contracts, doc_bundles, doc_items, doc_links, payment_documents, proposal_contracts, proposal_opex, proposal_recipients, proposal_templates, proposals, spend_payment_doc_defaults
- page: spend-contracts, spend-docs, spend-payments, spend-proposals
- job: doc_split

### `quotes` — Báo giá, giải pháp, BOM (finance)
- tag: bom, solution, spend-quotes
- table: evaluation_criteria, evaluation_scores, quotation_findings, quotation_lines, quotations, quote_requests, sol_case, sol_option, sol_option_quote, sol_vendor_quote, sol_vendor_quote_config, sol_vendor_quote_line, spend_quote_layouts
- file: bom, excel_bom, excel_quotes, excel_solution, report_solution
- page: bom, sol-cases, sol-quotes, spend-quote-layouts, spend-quotes
- export: bom-xlsx, quote-compare-xlsx, quote-eval-xlsx, sol-case-pdf, sol-case-xlsx, sol-quote-pdf, sol-quote-xlsx

### `renovation` — Quản lý dự án cải tạo (finance)
- tag: spend-renovations
- table: project_milestones, renovation_cost_groups, renovation_costs, renovation_projects
- file: excel_renovation, report_renovation
- page: spend-renovations
- export: renovation-pdf, renovation-portfolio-xlsx, renovation-xlsx

## 5. Không gán được / mơ hồ


Gán theo phán đoán (có thể đảo, không ảnh hưởng ngưỡng platform):
- Tag `admin` (MCP + api-catalog + openapi) → platform dù MCP là `ai`; tag `import` (`POST /api/import` nhập CSV / JSON) và `data` → capacity; tag `home` (Inbox / lịch / prefs / hướng dẫn) → platform.
- `metric_points` / `metric_rollups` → platform (chuỗi thời gian dùng chung nhiều module: infra, contention, score, kpi); có thể về `infra_health`.
- `import_mappings` + tag `ai-data` (`/api/import-mappings`, `/api/ai/ask`, os-classify, vm-changes) → ai; nhưng ánh xạ cột phục vụ nhập Excel của capacity / sizing / dc_assets.
- `vm_os_overrides` → licensing (phân loại HĐH cho license) nhưng route `os-classify` nằm ở tag `ai-data` → ai.
- `spend_smtp_config`, `spend_notify_channels` → platform: tên tiền tố `spend_` nhưng là kênh thông báo dùng chung (SMTP, Discord / Teams / Slack / Telegram của `ops_alerts` + báo cáo tháng). Nếu giữ theo tiền tố thì spend +2 bảng, platform −2.
- `spend_files`, `spend_file_text`, `spend_reminder_log`, `spend_saved_filters`, `spend_sequences`, `spend_categories`, `spend_cost_centers`, `spend_vendors` → spend (kể cả khi contracts / quotes dùng; `spend_files` là kho file dùng chung — ứng viên `shared`).
- `backup_*` có `backup_image` / `backup_image_state` → dr (tiền tố dài hơn); `backup_sync_runs` còn ở backup.
- `showback` tách khỏi owners (route 6, bảng 1, export 3) vì miền Chi phí; có thể gộp vào owners (owners route 54 → 60).
- Page `executive` (Điều hành) → capacity; `inventory` (Host & VM) → capacity (không phải cmdb); `history` → capacity; `assets-summary` → licensing (builder `licensing/summary.py`).
- Page `set-*` (cài đặt): chia theo nghiệp vụ (`set-sources`→sources, `set-ai`→ai, `set-owners` / `set-reviews`→owners, `set-xcheck`→correlation, `set-spend`→spend), còn lại (`settings`, `set-features`, `set-alerts`, `set-users`, `set-retention`, `set-auth`, `set-brand`) → platform. `set-alerts` thực ra là cảnh báo + báo cáo tháng (events / insight).
- Page `bk-config`, `bk-*` → backup; `bk-dr` → dr (page id `bk-dr` có prefix `bk-`, phải ghi trước).
- Export nhóm `exports.group` lệch module: `outage-*` (group `backup`) → outage; `dr-*` (group `backup`) → dr; `xcheck-*`, `baseline-*`, `lifecycle-*`, `endpoint-*`, `agents-*` (group `infra`) → module riêng; `annual-*`, `provision-*` (group `demand`) → itsm; `procurement-*` (group `spend`) → spend (có thể quotes); `asset-summary-*` (group `inventory`) → licensing; `inventory-*` → capacity; `monthly-pdf` (group `infra`) và `evidence-*` (group `compliance`) → insight. Nghĩa là `GROUP_LABELS` (14) không trùng 25 module — cần trường `module` riêng trên mỗi export (D1), không dẫn xuất từ `group`.
- Nguồn Inbox `asset` (Thiết bị DC + bảo hành) → hardware; `storage_blob` (Kho file) → platform; `license` → licensing; `spend` (hợp đồng / hạn Opex) → spend.
- Nguồn Inbox `capacity` + `runway` → capacity. Nguồn sự kiện `capacity` / `backup` → capacity / backup.
- Job `alerts` (`ops_alerts`) → events; `reviews` + `owners` → owners; `doc_split` (chạy ở web pod) → contracts; `retention-manual` → platform; `sync:virtualization` → capacity (có thể infra_health, vì cùng phiên cũng lấy datastore / alarm / event).
- Module không có mục nào ở một cột (không phải lỗi): `contracts` 0 file phẳng / 0 export (mọi thứ nằm trong `spend/` và `routers/spend_*`), `contention` 0 file phẳng, `cmdb` 0 page (thẻ CI qua `entity` ở platform), `events` 0 Inbox (sự kiện sinh từ Inbox các nguồn khác).
- File phẳng không thuộc module thật: `models.py`, `main.py`, `config.py`, `database.py`, `schemas.py`, `security.py`… → platform; `data_access.py` / `platforms.py` / `history.py` → capacity (dùng chung nhiều module, ứng viên `shared`).
- Các gói con (`app/<gói>/`, `routers/*.py`, `services/`, `shared/`) chưa gán trong spike này; bảng gán theo tiền tố tên nên không phụ thuộc gói (D2). `shared/` là hạ tầng dùng chung, không phải module.

## 6. Cách chạy lại
```
S=<scratchpad>   # /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad
cd backend
DATABASE_URL=sqlite:////tmp/spike.db python $S/dump.py $S/dump.json        # route / bảng / registry
node $S/pages.js ../frontend/js/routes.js $S/pages.json                      # PAGES / MENU
python $S/spike.py $S/dump.json $S/pages.json ../.vibe/ref/module-spike.md
```
Script: `$S/dump.py`, `$S/pages.js`, `$S/spike.py` (không commit). Job lấy tay từ `grep jobruns.timed|_timed` + `source_status.FAMILIES`, nên là danh sách trong `JOBS` của spike.py.
