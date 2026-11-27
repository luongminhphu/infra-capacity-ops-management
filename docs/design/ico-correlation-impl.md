# Đợt E — Triển khai đối soát C1–C6 (thiết kế chi tiết, 27/11/2026)

Nguồn nghiệp vụ: `docs/design/ico-correlation.md` (đã chốt 20/11/2026, gọi tắt **TK**). Tài liệu này **không lặp lại TK**, mà
chốt cách làm trên code hiện tại (sau G5, G6, G9, G10). Gồm: điểm khác so với TK, mô hình dữ liệu cuối, thuật toán, bảy PR
E1–E6 (= C1–C6) + **E7 (nguồn Sophos Central, thêm 27/11/2026)** với file cần sửa, test có số liệu, nghiệm thu, và prompt cho từng PR.

Trạng thái: **chờ chủ sản phẩm duyệt mục 9** (câu hỏi mở). Mọi nguồn vẫn **chỉ đọc**. E1–E6 **không thêm ngoại lệ ghi nào**
vào quy tắc 1, chỉ đọc thêm thuộc tính hoặc endpoint GET đang dùng trong cùng phiên. E7 thêm **một** ngoại lệ:
`POST https://id.sophos.com/api/v2/oauth2/token` để lấy token (không thay đổi gì trên Sophos), ghi vào quy tắc 1 trong cùng PR.

## Trạng thái triển khai (28/11/2026)

E1–E7 đã làm trên nhánh `claude/sweet-archimedes-gfmwaz` (mỗi PR một commit). Câu hỏi mục 9 lấy theo phương án đề xuất:
`guest.net` đọc cho mọi VM; giữ mã `W…`; cài đặt ở Cài đặt → Cảnh báo, trang ở Kiểm kê; Discord `xcheck` tắt, `endpoint` bật từ
VƯỢT NGƯỠNG; Proxmox guest agent **chưa** làm. Chỗ khác so với thiết kế bên dưới:

| Mục | Thiết kế | Đã làm | Lý do |
|---|---|---|---|
| Δ3 | CI `storage_controller` | **Không** thêm loại CI: serial controller là khoá `serial` trên CI `storage_array` + dòng `serial_index` `storage_controller`; DC asset loại `storage` ghép mảng theo serial | Tránh sửa CHECK `ci.type`, phân tích tác động, nhãn giao diện cho cùng kết quả |
| Δ4 | `hw_device_inventory.ship_date` | `hw_warranty.ship_date` | Ngày giao hàng nằm trong cùng dòng Warranties của OME |
| 4.1 | OME `DeviceManagement` → `net_iface` | Không: IP iDRAC lấy thẳng `hw_device_state.idrac_ip`; IP storage từ `nfs_endpoints`; client backup là IP từ sổ CI | `net_iface` chỉ còn NIC hypervisor + Sophos |
| 5.4 | JSON cài đặt một khoá | Mỗi quy tắc một dòng `app_settings` `xcheck.rule.<mã>` | `app_settings.value` chỉ 255 ký tự |
| P01 | VM bật > 7 ngày | VM có CI từ > 7 ngày (không có thời điểm bật thật) | DEMO mới dựng sẽ chưa có P01 trong 7 ngày đầu |
| E5 | `/devices` phân trang SQL | Lọc trong Python trên chỉ mục serial (vài nghìn dòng) | Ma trận cần gộp nhiều nguồn mỗi serial |

---

## 1. Điểm khác so với TK (do code đã thay đổi sau 20/11)

| # | TK viết | Chốt cho đợt E | Lý do |
|---|---|---|---|
| Δ1 | VM có mọi IP / MAC, nhưng không nói lưu ở đâu | Bảng trạng thái mới **`net_iface`** (thay theo nguồn mỗi lần đồng bộ, giống `cfg_fact_state`). **Không** thêm cột vào `vm_snapshots` | `vm_snapshots` khoảng 13 triệu dòng; chỉ cần NIC hiện tại, lịch sử đã nằm ở `ip_binding` |
| Δ2 | `ip_scope` hoãn | Cột `ip_binding.scope` vẫn giữ, luôn là `"default"`. Không tạo bảng, API hay UI vùng. Bỏ I06 khỏi đợt E | Quyết định 14.1; thêm bảng sau không phải đổi schema |
| Δ3 | CI `storage_controller` | Serial controller / node ghi vào JSON **`storage_array_states.controllers`** đã có (thêm khoá `serial`). Không thêm cột. CI `storage_controller` thêm vào `CI_TYPES` (CHECK `_v2`) | Không cần migration cột |
| Δ4 | OME `SystemShipDate` | Cột additive `hw_device_inventory.ship_date` (Date, nullable) | Đọc cùng lượt InventoryDetails / Warranties (G4b) |
| Δ5 | “Chuyển 4 ca bảo hành G4b vào” | **Giữ nguyên mã** `WNOP / WOPE / WDLE / WCRT-xxxxx` (mã đối soát người dùng đã ghi chép). Quy tắc S10–S13 gọi `hardware/warranty.reconcile()` để không tính lại. Nhóm bảo hành của Hộp việc nguồn `asset` **đọc từ `xcheck_finding`**, để bỏ qua (ignore) có hiệu lực ở mọi nơi | Một nguồn số (quy tắc 12) |
| Δ6 | Sự kiện G5 “khi có” | G5 đã có. Nguồn Hộp việc `xcheck` được thêm vào `events.SOURCES` ở **E6** (không làm ở E3), để E3–E5 ổn định trước khi phát sinh sự cố | Tránh sự cố giả khi đang chỉnh ngưỡng |
| Δ7 | Cài đặt → Đối soát là trang riêng | Gộp vào **Cài đặt → Cảnh báo**: thêm khối “Quy tắc đối soát” (bật / tắt, ngưỡng) cạnh `alert_rules`, lưu bằng cùng bảng key / value | Không thêm tab Cài đặt (menu đã dài) |
| Δ8 | Trang Đối soát ở “Quản lý thông tin” | Menu hiện tại không có miền này. Đặt ở **Danh mục → Kiểm kê**: tab `Đối soát` (`#/assets/xcheck`) + tab `Tra IP` (`#/assets/ip`) | `routes.js::MENU` có sẵn mục `assets` |
| Δ9 | S14 VƯỢT NGƯỠNG | S14 vẫn ở mức VƯỢT NGƯỠNG nhưng **gắn cùng CI `physical_server`** với mục ổ dự báo hỏng của nguồn `hardware`, nên bộ gom G6 tự gộp thành một sự cố. Mục của S14 chỉ thêm việc “Mở case RMA” | Không báo hai lần cho cùng một ổ |

## 2. Vị trí trong vòng poll (pod leader)

```
sync_everything → cmdb (build_all) → xcheck (MỚI) → owners → dr → reviews → alerts (inbox._compute + events.run) → …
```

- Bước mới `jobruns.timed("xcheck", _correlate)` trong `collectors/scheduler.py`, ngay sau `cmdb`, chỉ chạy khi `cmdb` thành
  công (nếu không thì `jobruns.skipped("xcheck", "Bỏ qua: dựng sổ CI lỗi.")`, giống `owners`). Bước chạy dưới khoá liên pod
  `leader-step` sẵn có của `jobruns.timed`.
- `_correlate()` mở **một** session và gọi `correlation.index.build(db, now)` rồi `correlation.engine.run(db, now)`. Mỗi phần
  commit riêng. Lỗi phần nào thì log + rollback phần đó và **không** dừng vòng poll (giống `_build_cmdb`).
- Kết quả (`{"serials", "bindingsOpened", "bindingsEnded", "findingsOpen", "new", "resolved", "ms"}`) ghi vào `job_runs`
  và `metrics.record("correlation", …)`.
- Thao tác tay (bí danh, bỏ qua, đã xử lý) **không** đợi vòng poll để đổi trạng thái hiển thị: ghi thẳng `xcheck_finding.state`.
  Riêng bí danh chỉ có hiệu lực ở vòng sau. Màn hình hiện dòng “Áp dụng ở lần đồng bộ tới” kèm nút *Đồng bộ ngay*
  (`POST /api/sources/sync-all?background=1`, đã có).

## 3. Gói mới `backend/app/correlation/`

| File | Nội dung | Thuần? |
|---|---|---|
| `models.py` | `NetIface`, `SerialAlias`, `SerialIndex`, `IpBinding`, `XcheckFinding` + `stored_text` ở cuối file | — |
| `normalize.py` | `JUNK_SERIALS`, `usable_serial()`, `usable_ip()`, `is_virtual_mac()`, `norm_model()` | thuần |
| `index.py` | `load(db) -> Ctx` (đọc mọi bảng nguồn, mỗi bảng **một** truy vấn) · `serial_rows(ctx)` · `ip_rows(ctx)` · `build(db, now)` (ghi chênh lệch) | phần dựng là thuần |
| `rules.py` | Mỗi quy tắc là một hàm `rule(ctx, cfg) -> List[Finding]`; `RULES = {"S01": (fn, needs, level), …}`; `code(rule, subject)` FNV-1a | thuần |
| `engine.py` | `run(db, now)`: tính độ tươi nguồn → chạy quy tắc đủ nguồn → diff với `xcheck_finding` | — |
| `service.py` | Một nguồn số cho màn hình / PDF / Excel / Hộp việc: `devices()`, `device(serial)`, `findings()`, `ip_lookup(ip, at)`, `kpi()` | — |
| `report_xcheck.py`, `excel_xcheck.py` (đặt ở `backend/app/` như các báo cáo khác) | PDF HSC / Excel | — |
| `routers/correlation.py` | API mục 6 | — |

Phần dùng chung đặt đúng tầng:
- Chuẩn hoá thêm vào **`shared/identity.py`** (không để ở `correlation/`), vì `cmdb/builder.py` cũng phải bỏ serial rác:
  `is_junk_serial(sk)`, `ip_for_identity(ip) -> Optional[str]` (trả None cho loopback, link-local, `0.0.0.0`, multicast),
  `is_virtual_mac(mac)`. `correlation/normalize.py` chỉ giữ `norm_model`.
- FNV-1a: **gom về một helper `shared/codes.py::fnv_code(prefix, *parts, digits=5)`**. Hiện có hai bản chép
  (`capacity.py`, `hardware/warranty.py::code`), và đợt E sẽ thành bản thứ ba. `warranty.code` chuyển sang helper (test giữ
  đúng mã cũ). `capacity.py` chỉ chuyển nếu đầu ra giống hệt, có test so với mã mà `core.js` sinh (quy tắc 3); không thì để
  nguyên.

## 4. Mô hình dữ liệu (bảng mới, khai trên model; cột additive ở `database.py::ensure_schema()`)

### 4.1 `net_iface`: NIC / IP hiện tại theo nguồn (Δ1)

| Cột | Kiểu | Ghi chú |
|---|---|---|
| `id` | PK | |
| `source_kind` | String(16) NOT NULL | `vcenter` \| `ome` \| `storage` \| `netbackup` \| `ipam` \| `sophos` (E7) (CHECK) |
| `source_key` | String(64) NOT NULL | |
| `owner_kind` | String(16) NOT NULL | `vm` \| `host` \| `ome_device` \| `storage_array` \| `backup_client` \| `ipam_host` \| `endpoint` (E7) (CHECK) |
| `owner_ref` | String(255) NOT NULL | vCenter: `instanceUuid` cho VM, `host` name cho host; OME: `device_id`; storage: `source_key`; IPAM: `host_id` |
| `role` | String(12) NOT NULL | `guest` \| `mgmt` \| `vmotion` \| `vsan` \| `idrac` \| `data` \| `backup` \| `declared` (CHECK) |
| `ip` | String(64) NULL | `norm_ip`, đã qua `ip_for_identity` |
| `mac` | String(17) NULL | `norm_mac` |
| `nic` | String(64) | `Network adapter 1`, `vmk0`, tên LIF… |
| `captured_at` | DateTime NOT NULL | |

- Index (`source_kind`, `source_key`), (`ip`), (`mac`).
- Ghi kiểu “thay theo nguồn”: `DELETE WHERE source_kind = ? AND source_key = ?` rồi bulk INSERT, trong **cùng transaction**
  với snapshot của nguồn đó. Chỉ làm khi nguồn đồng bộ **ok**; nguồn lỗi thì giữ nguyên dòng cũ (D6).
- Giới hạn: tối đa 8 NIC / VM, 4 IP / NIC (cắt phần thừa, đếm vào `metrics`). Mục đích là không để một VM container có
  hàng trăm IP overlay làm phình bảng.
- NetBackup: client có tên là IP thì có một dòng `role=backup`. IPAM: mọi `ipam_host` có một dòng `role=declared` (dựng ở
  `index.load` từ `ipam_host`, **không** ghi vào `net_iface`, để không nhân đôi bảng IPAM).

### 4.2 `serial_alias`, `serial_index`, `ip_binding`, `xcheck_finding`

Giữ đúng cột của TK mục 5.1, 5.2, 5.4, 5.5. Bổ sung:

| Bảng | Bổ sung | Lý do |
|---|---|---|
| `serial_index` | `ref_type` CHECK gồm thêm `storage_controller`, `ipam_host` | IPAM có cột serial tuỳ chỉnh |
| `ip_binding` | `ci_id` **NULL được** cho role `declared` (IP khai trong IPAM chưa ghép được CI). Thêm cột `ref` String(255) (owner_ref gốc) | I09 / I12 cần IP chưa có CI |
| `ip_binding` | Partial unique (PostgreSQL): (`ip`, `scope`, `source`, `ref`, `role`) WHERE `ended_at IS NULL`. Trên SQLite chỉ là index thường; test kiểm bất biến bằng code | `ci_id` có thể NULL |
| `xcheck_finding` | `rule` CHECK theo `RULES.keys()` (`ck_xcheck_rule`); thêm `role_hint` String(16) NULL (`spend` cho S06, S07, S10–S13) | Quyết định 14.4: vai trò Chi phí editor được bỏ qua các quy tắc Opex |
| `xcheck_finding` | `ignored_until` mặc định = hôm nay + 90 ngày; quá hạn thì engine đặt lại `open` | TK 5.5 |

Cột additive:
- `hw_device_inventory.ship_date` Date (Δ4);
- `ci` CHECK `ck_ci_type_v2` thêm `storage_controller`; `ck_ci_source_kind` giữ nguyên (`storage`).

Retention trong `collectors/retention.py`:
- `ip_binding` theo `ended_at` quá `IP_BINDING_RETENTION_MONTHS` (13), xoá chia lô bằng `delete_chunked`;
- `xcheck_finding` `resolved` quá 13 tháng;
- `serial_index` có `last_seen` quá `CMDB_RETIRE_DAYS`.

## 5. Thuật toán

### 5.1 Độ tươi nguồn (D6)

`engine.freshness(db) -> Dict[family, bool]` lấy từ `source_status.status_all(db)` **một lần** mỗi vòng. Mỗi nhóm có giá trị
`True` khi mọi nguồn của nhóm ở trạng thái `ok`:

| family | Nguồn | Dùng cho |
|---|---|---|
| `virtualization` | vCenter / Proxmox / Nutanix | S01–S05, S07, S08, I01, I02, I04, I05, X01–X03 |
| `hardware` | Dell OME | S01–S05, S08–S15, I02, I11, X01 |
| `storage` | Pure / NetApp | S01–S05 (với mảng) |
| `backup` | NetBackup | I04 |
| `ipam` | GestióIP | I08–I12 |
| `endpoint` | Sophos Central (E7) | P01–P05 |
| `asset` | sổ DC (Excel): luôn `True` khi có ít nhất một dòng `dc_assets` | S01–S03, S09 |
| `finance` | Opex: luôn `True` khi module `spend` bật | S06, S07, S10–S13 |

Quy tắc có nhóm cần thiết bị `False` thì **không chạy**, và phát hiện đang mở của quy tắc đó **giữ nguyên** (không đóng).
Trang Đối soát hiện chip “Tạm dừng vì nguồn X lỗi” cho từng quy tắc bị bỏ.

Ca đặc biệt: S06 (“trả bảo hành cho máy không tồn tại”) cần **mọi** nhóm thiết bị `ok`. Nếu thiếu một nhóm thì có thể máy vẫn
có nhưng nguồn đang lỗi, nên quy tắc dừng.

### 5.2 Dựng `serial_index` (thuần trên `Ctx`)

1. `aliases = {alias_key: canonical_key}`. Áp cho mọi serial trước khi ghép.
2. Phát ra dòng `(serial_key, ref_type, ref_id, scope, family, source_key, label, model, attrs, ci_id)` cho từng loại:
   - host (`data_access` dòng host mới nhất);
   - OME device / disk / PSU / RAM (`hw_device_state`, `hw_disk_state`, `hw_part_state`);
   - storage controller (JSON `controllers[*].serial`);
   - DC asset (`serial_key`);
   - Opex (`opex_assets.serial`);
   - IPAM (`ipam_host.serial`).
3. Serial rác (`is_junk_serial`) **không** vào chỉ mục. Engine nhận danh sách rác riêng để làm S08.
4. Linh kiện có `ci_id` = CI `physical_server` của máy chứa, tra qua `ci_key(kind=serial)`, một truy vấn nạp dict.
5. Ghi chênh lệch theo khoá UNIQUE (`serial_key`, `ref_type`, `ref_id`): INSERT mới; UPDATE `last_seen` + cột đổi theo lô
   `WHERE id IN (…)` 1.000 dòng; không xoá ngay (retention xoá). Hai lần dựng liên tiếp không đổi gì ngoài `last_seen`.
   `last_seen` chỉ cập nhật khi nguồn **ok**, để S02 không đếm sai.

### 5.3 Dựng `ip_binding`

Đầu vào: `net_iface` (+ IPAM `declared`). `ci_id` tra qua `ci_key` / `source_key` của CI (VM theo `instanceUuid`, host theo
`vc:host`, OME theo service tag, storage theo `source_key`).

```
desired = {(ip, "default", source, ref, role): ci_id}  chỉ từ nguồn ok
open    = SELECT … FROM ip_binding WHERE ended_at IS NULL
for k in desired - open:              INSERT (first_seen = last_seen = now)
for k in desired ∩ open:              UPDATE last_seen = now  (và ci_id nếu đổi: đóng dòng cũ + mở dòng mới)
for k in open - desired:
    if source(k) không ok:           bỏ qua (D6)
    elif now - last_seen > grace:    UPDATE ended_at = last_seen
```

- `grace = IP_BINDING_GRACE_MINUTES`, mặc định `2 × poll_interval_minutes`.
- Ba nhóm câu lệnh theo lô. Đổi `ci_id` trên cùng khoá thì xử lý như “đổi chủ”, để I03 thấy được.

### 5.4 Engine phát hiện

```
fresh = freshness(db); ctx = index.load(db) (dùng lại Ctx của bước dựng chỉ mục, không đọc lại); cfg = rules_config(db)
found = {}; paused = set()
for rid, (fn, needs, level) in RULES:
    if not cfg.enabled(rid): continue
    if not all(fresh[f] for f in needs): paused.add(rid); continue
    for f in fn(ctx, cfg): found[f.code] = f
diff found vs xcheck_finding (state open/ignored):
    mới → INSERT open | còn → UPDATE last_seen/level/title/detail | hết (rule ∉ paused) → resolved
    ignored hết hạn → open | resolved xuất hiện lại → open (cùng mã)
```

- `Finding = {code, rule, subject_kind, subject, ci_id, level, title, detail}`. `detail` là JSON bằng chứng
  `[{source, field, value, at}]`, tối đa 10 mục.
- Ngưỡng lấy từ `cfg`: `S02_DAYS=30`, `S09_DAYS=90`, `I03_DAYS=7`, `I09_DAYS=30`, `X02_PCT=50`, `CRITICAL_MAX=2`
  (dùng chung `hardware/warranty.CRITICAL_MAX`).

### 5.5 Hộp việc nguồn `xcheck`

- `inbox.SOURCE_LABELS["xcheck"] = "Đối soát dữ liệu"` (đặt trước `asset`). Provider đọc `xcheck_finding` state `open`, gom
  **theo quy tắc**: một mục cho mỗi quy tắc, mức = mức cao nhất, `events` = tối đa 20 phát hiện, mỗi phát hiện có
  `entity` → Hồ sơ thiết bị.
- Riêng S14, X01 tạo **một mục cho mỗi máy** (có `ci={"type": "physical_server", "key": serial}`), để G5 gắn CI.
- Mức `info` không vào Hộp việc.
- Các quy tắc có `role_hint = spend` thì mục mang `role="spend:viewer"`.
- `asset` provider: bỏ `warranty_items()` tính trực tiếp, thay bằng đọc `xcheck_finding` với rule S10–S13 (Δ5). Text, mã và
  query `warranty=<case>` giữ nguyên.
- `alert_rules._RULES["xcheck"] = ("", False, "bad")`: **mặc định tắt** Discord cho đến khi chủ sản phẩm bật.

## 6. API (`routers/correlation.py`, prefix `/api/correlation`; mọi route `get_current_user` trừ ghi chú)

| Phương thức | Đường dẫn | Ghi chú |
|---|---|---|
| GET | `/devices?rule=&level=&missing=&q=&offset=&limit=` | Ma trận + KPI, phân trang server (`pagination.py`, tối đa 500); bộ lọc Owner qua `scope.OwnerScope` (máy chạy VM của hệ thống) |
| GET | `/devices/{serial}` | Hồ sơ thiết bị. `services/entities.server_card` gọi `service.device()` để thêm khối Định danh & khoá / Đối soát / Mạng (không tạo endpoint thứ hai cho cùng thẻ) |
| GET | `/findings?rule=&level=&state=&q=` | Danh sách phát hiện |
| POST | `/findings/{code}/ignore` body `{reason (≥ 5 ký tự), until?}` | `require_owner_admin`; rule có `role_hint=spend` thì chấp nhận thêm vai trò Chi phí ≥ editor; ghi `audit_log` |
| POST | `/findings/{code}/resolve` | Như trên; vòng sau tự mở lại nếu điều kiện còn |
| GET | `/ip/{ip}?at=` | Ai giữ IP (hiện tại / tại thời điểm `at` ISO), lịch sử 13 tháng, IPAM khai gì; `ip` qua `norm_ip`, sai định dạng → 422 |
| GET | `/ip?cidr=` | Liệt kê dải ≤ /22 (≤ 1.024 địa chỉ) |
| GET / POST / DELETE | `/aliases` | Ghi: `require_admin` + audit |
| GET / PUT | `/rules` | Bật / tắt + ngưỡng; ghi `require_admin` |
| GET | `/report.pdf`, `/report.xlsx` | Theo bộ lọc; `exports.py` nhóm Sức khoẻ & cấu hình hạ tầng, `archive=True` cho PDF |

- Phạm vi Owner: dùng `get_current_user` (403 cho `access_scope=owner`). Cổng Owner **không** có đối soát trong đợt E.
- Opex (mã, tên): chỉ trả khi `_spend_ok(user)`, giống G4c.
- `/api/search` (Ctrl + K): thêm nhóm **IP** (IP hiện tại trong `ip_binding`, mở Tra IP hoặc thẻ CI) và **serial linh kiện**
  (`serial_index.scope=component` → máy chứa).

## 7. Bảy PR

Mỗi PR chạy được độc lập, test xanh, có DEMO. Mã PR: `E1`… `E7`, branch `claude/ico-v2-e<n>`.
Thứ tự: E1 → E2 → E3, sau đó E4, E5, E6, E7 làm theo thứ tự nào cũng được (E7 cần `net_iface` của E1 và engine của E3).

### E1 (C1): Chuẩn hoá + thu thêm khoá ở nguồn

| Phần | Việc |
|---|---|
| `shared/identity.py` | `is_junk_serial` (`TOBEFILLEDBYOEM`, `DEFAULTSTRING`, `NONE`, `NA`, `0123456789`, `SYSTEMSERIALNUMBER`, toàn `0`, < 4 ký tự), `ip_for_identity`, `is_virtual_mac` (tiền tố `00:50:56`, `00:0c:29`, `00:05:69`, `00:15:5d`, `52:54:00`, bit multicast) |
| `cmdb/builder.py::_physical` | Bỏ serial rác (hiện giờ `TOBEFILLEDBYOEM` sẽ gom mọi máy whitebox thành **một** `physical_server`, đây là lỗi có thật) |
| `vcenter/client.py` | `VM_PROPS += ["guest.net"]`; thêm `nics: [{nic, mac, ips[]}]` vào dòng VM (giới hạn 8 × 4). Host: `config.network.vnic` (device, mac, ip) + `config.virtualNicManagerInfo.netConfig` (vai trò management / vmotion / vsan) trong **cùng** PropertyCollector kiểm kê |
| `hypervisors/nutanix.py`, `proxmox.py` | Nutanix: mọi `vm_nics[*]` (ip + mac); Proxmox: `agent/network-get-interfaces` **chỉ khi** guest agent bật (GET). Không có thì bỏ qua |
| `storage/pure.py` | `parse(..., hardware)`: lấy `serial` của mục `type in (controller, chassis)` vào `controllers[*].serial` |
| `storage/netapp.py` | Giữ `serial_number` node vào `controllers[*].serial` |
| `hardware/ome.py` + `collector.py` | `SystemShipDate` → `hw_device_inventory.ship_date`; `DeviceManagement[*]` có IP khác iDRAC → `net_iface` role `mgmt` |
| `correlation/models.py::NetIface` + ghi ở 5 collector | Mục 4.1, cùng transaction với lần lưu của nguồn |
| `demo_generator.py` × 5 | VM 1–3 NIC; 10 % VM có 2 IP; host vmk0 / vmk1; mảng có serial controller; OME ship date; **cố ý**: 2 VM trùng IP (I01), 1 iDRAC trùng IP khách (I02), 1 host `TOBEFILLEDBYOEM` (S08) |
| Test | `test_identity.py`: 12 ca rác / không rác, IPv6 link-local, MAC ảo; `test_vcenter_nics.py`: parser `guest.net` với 2 NIC × (IPv4 + fe80) → 2 dòng, fe80 bị bỏ; `test_builder_junk_serial.py`: 3 host `TOBEFILLEDBYOEM` → 0 `physical_server` (trước đây là 1); `test_net_iface_replace.py`: nguồn lỗi giữ dòng cũ |
| Nghiệm thu | DEMO: mọi host / mảng có serial; mọi VM bật có ≥ 1 IP mỗi NIC; thời gian đồng bộ vCenter demo tăng ≤ 10 % |

Rủi ro: `guest.net` nặng hơn `guest.ipAddress`. Đo trên vCenter thật trước khi merge (ghi vào mô tả PR). Nếu tăng > 20 %,
chỉ đọc `guest.net` cho VM bật.

### E2 (C2): `serial_alias`, `serial_index`, `ip_binding`, CI `storage_controller`

| Phần | Việc |
|---|---|
| `correlation/models.py` | 3 bảng + CHECK + index (mục 4.2) |
| `correlation/index.py` | `load`, `serial_rows`, `ip_rows`, `build` (mục 5.2, 5.3) |
| `cmdb/builder.py` | `_storage_controllers`: CI `storage_controller` (source_key = serial) với link `on` → `storage_array`, khoá `serial`; nối DC asset category `storage` theo serial (link `records`) |
| `collectors/scheduler.py` | Bước `xcheck` (mục 2), giai đoạn này mới chỉ dựng chỉ mục |
| `collectors/retention.py` | Mục 4.2 |
| Router (chỉ phần đọc + bí danh) | `GET /ip/{ip}`, `GET/POST/DELETE /aliases` |
| Test (`test_correlation_index.py`) | (a) dựng 2 lần, lần 2 có 0 INSERT và 0 `ended_at`; (b) IP 10.0.0.5 ở VM A vòng 1–2, sang VM B vòng 3, grace 120 phút với poll 60: vòng 3 mở B, vòng 5 đóng A (`ended_at` = `last_seen` vòng 2); (c) vCenter lỗi vòng 3–6: gán của nó không đóng; (d) bí danh `ABC123 → 7FHKZ53`: DC asset `ABC123` ghép vào máy `7FHKZ53`; (e) ổ đĩa SN `WBN0ABCD` có `ci_id` = máy chứa |
| Nghiệm thu | Tra IP trả “ai giữ, từ khi nào” trên DEMO; dựng 3.000 VM / 200 host / 20.000 linh kiện < 2 s (test hiệu năng đánh dấu `slow`, chạy tay) |

### E3 (C3): Engine + quy tắc + Hộp việc + cài đặt quy tắc

| Phần | Việc |
|---|---|
| `shared/codes.py::fnv_code` | Gom bản chép FNV (mục 3); test giữ đúng mã cũ: `warranty.code("no_opex", "7FHKZ53")` không đổi; mã capacity không đổi |
| `correlation/rules.py` | S01–S05, S07–S09, S14, S15; I01–I05, I07–I12; X01–X03; S06 và S10–S13 qua `warranty.reconcile()` (S06 là quy tắc mới, S10–S13 bọc kết quả có sẵn) |
| `correlation/engine.py` | Mục 5.1, 5.4 |
| `inbox.py` | Nguồn `xcheck` (mục 5.5); `asset` đọc S10–S13 từ bảng |
| `alert_rules.py` | `xcheck` mặc định tắt |
| Cài đặt → Cảnh báo (`infra.js`) | Khối “Quy tắc đối soát”: bảng quy tắc (mã, tên, mức, bật / tắt, ngưỡng nếu có) |
| Router | `/findings`, `/findings/{code}/ignore|resolve`, `/rules` |
| Test (`test_correlation_rules.py`, mỗi quy tắc ≥ 1 ca dương + 1 ca âm, số cụ thể) | S02: DC asset `server` có `last_seen` 31 ngày → mở; 29 ngày → không. S03: `removed=True` mà vCenter vẫn thấy → crit. S04: `PowerEdge R750` vs `R750` → không lệch; `R740` vs `R750` → lệch. S05: 2 host khác nhau cùng `7FHKZ53` → bad. S06: Opex bảo hành còn hạn với SN không có ở đâu, mọi nguồn ok → bad; OME lỗi → **không chạy** và phát hiện cũ giữ `open`. S09: chênh 91 ngày → info; 89 → không. I01: 2 VM khác CI cùng `10.1.2.3` → bad; cùng CI (2 NIC) → không. I03: đổi chủ 6 ngày trước → info; 8 ngày → không. I09: IPAM khai, không ai thấy 31 ngày → warn. X02: hệ thống mức 1 có 3/5 VM bật trên một máy = 60 % ≥ 50 → warn. Engine: ignore rồi hết hạn → mở lại cùng mã; ignored không bị resolved khi hết điều kiện mà về `resolved` |
| DEMO | Có ≥ 1 phát hiện mỗi nhóm S / I / X |
| Nghiệm thu | Hộp việc có nguồn “Đối soát dữ liệu”; nhóm bảo hành của `asset` ra đúng số như trước PR (test so trước / sau trên DEMO) |

### E4 (C4): Hồ sơ thiết bị + Ctrl + K

| Phần | Việc |
|---|---|
| `correlation/service.device(db, user, serial)` | ≤ 10 truy vấn có index: CI + khoá, `serial_index`, `ip_binding` mở + 13 tháng, `xcheck_finding` của CI, nguồn thấy (`source_status`) |
| `services/entities.server_card` | Gọi `service.device()`; không tạo route thẻ mới |
| `frontend/js/views/entity.js` | Khối Đối soát (nút *Bỏ qua…* qua `uiDialog`, *Đã xử lý*), Định danh & khoá (nguồn · lần thấy · mạnh / yếu), Mạng / IP; chip “Nguồn thấy”; thứ tự khối ở 390 px theo TK 8.1 |
| `services/entities.search` | Nhóm IP + serial linh kiện |
| Test | `test_entity_server_card.py`: thẻ có `identity`, `findings`, `ips`; user không có Chi phí không thấy mã OPX; `test_owner_access` vẫn xanh |
| Nghiệm thu | `ui_audit.js` 1440 + 390 px không lệch, không cắt chữ; Ctrl + K gõ `10.30.10.11` mở đúng máy |

### E5 (C5): Trang Đối soát + Tra IP + PDF / Excel

| Phần | Việc |
|---|---|
| `routes.js` | `PAGES` `assets-xcheck`, `assets-ip`; tab trong `MENU.assets` |
| `frontend/js/views/xcheck.js` | Ma trận (KPI, lọc, `uiMultiSelect` quy tắc / mức / nguồn thiếu), tab Phát hiện, Tra IP (ô IP / CIDR + ô thời điểm) |
| CSS | Cuối `modules.css` |
| `report_xcheck.py`, `excel_xcheck.py` | Từ `service.devices()` / `findings()`; PDF dùng `pdf_kit`; mọi chuỗi qua `esc()`; Excel có cột IP cạnh tên VM ở sheet phát hiện liên quan VM (quy tắc 9) |
| Trung tâm báo cáo (quy tắc 10) | `exports.py` + thẻ ở `#viewReports` nhóm Sức khoẻ & cấu hình + `RPT_ACTIONS` + bảng ở `docs/huong-dan-chi-tiet.md` |
| Test | `test_report_center.py` xanh; `test_xcheck_report.py`: số phát hiện theo mức trong PDF (đọc bằng `pdfplumber`) = `/findings` |
| Nghiệm thu | PDF đúng số với trang; ui_audit 1440 + 390 px |

### E6 (C6): Nối kho sự kiện G5

| Phần | Việc |
|---|---|
| `events/service.py` | `SOURCES += ("xcheck",)`; `current_from_items` tự nhận mục Hộp việc nguồn `xcheck` (đã có `ci` ở S14 / X01 và mục theo máy) |
| `events/service.ci_timeline` | Ghép thêm dòng `ip_binding` của CI (mở = “Nhận IP x”, `ended_at` = “Thôi giữ IP x”, đổi chủ ghi CI trước / sau). Đọc bằng index (`ci_id`), sắp theo thời gian cùng `ops_event`. **Không** ghi vào `change_log`: bảng đó dành cho event vCenter (UNIQUE `vcenter_key` + `vc_event_id`), và `ip_binding` đã là lịch sử |
| Timeline (`/api/ci/{id}/timeline`) | Phát hiện mở / đóng đi qua `ops_event` (nguồn `xcheck`), đổi IP đi qua `ip_binding`: không thêm bảng |
| Test | Một máy có PSU lỗi (hardware) + S14 + IP đổi chủ → timeline có đủ 3 loại; G6 gộp hardware + S14 thành 1 sự cố (Δ9) |
| Nghiệm thu | TK mục 13 dòng C6 |

### E7: Nguồn Sophos Central (bảo vệ endpoint)

**Mục tiêu.** Biết VM / máy chủ nào có và không có agent Sophos, agent có khoẻ không, tamper protection có bật không; đưa
cảnh báo mã độc vào Hộp việc → sự kiện / sự cố gắn đúng CI; có bằng chứng ISO 27001 A.8.7.

**Xác thực (chỉ đọc).** Admin tạo credential trong Sophos Central → *Global Settings → API Credentials Management*, vai trò
**Service Principal Read-Only**. ICO lưu `client_id` + `client_secret` (`secrets_box.encrypt()`); API chỉ trả `hasApiKey`.

| Bước | Lời gọi | Kiểm soát |
|---|---|---|
| Token | `POST https://id.sophos.com/api/v2/oauth2/token` (`grant_type=client_credentials`, `scope=token`) | **Ngoại lệ duy nhất** (`endpoint/sophos.py::allow`); host **cố định trong code**, không lấy từ cấu hình; token giữ trong bộ nhớ đến `expires_in − 60 s`, không log |
| Tenant | `GET https://api.central.sophos.com/whoami/v1` | `idType` = `tenant` → `X-Tenant-ID`; `organization` / `partner` → `GET /organization/v1/tenants` hoặc `/partner/v1/tenants` rồi đọc từng tenant (cấu hình chọn tenant nào, mặc định mọi tenant) |
| Dữ liệu | `GET {dataRegion}/endpoint/v1/endpoints?pageSize=500&pageFromKey=…&view=full` | `dataRegion` từ phản hồi **chỉ chấp nhận** `https://api-<vùng>.central.sophos.com` (regex). Khác thì lỗi nguồn: không gửi token tới host lạ (chống SSRF / lộ token) |
| Cảnh báo | `GET {dataRegion}/common/v1/alerts?from=<con trỏ>&pageSize=100` | Tăng dần theo con trỏ như `hw_source_state.alert_cursor`; lần đầu đọc 7 ngày |

- **Cấm** mọi endpoint hành động: `…/actions`, `…/isolation`, `…/scans`, `…/tamper-protection` (PUT / POST), xử lý alert
  (`/common/v1/alerts/{id}/actions`). `allow(method, url)` từ chối mọi phương thức khác GET, trừ đúng URL token ở trên.
- Dùng `storage/http.py::JsonClient` với `allow`, `product="Sophos Central"`, retry GET một lần (`shared/netretry`).
- Giới hạn tốc độ: 429 → đọc `Retry-After`, dừng lượt này và báo `stale` (không thử dồn).
- Mạng triển khai phải ra được `id.sophos.com`, `api.central.sophos.com`, `api-<vùng>.central.sophos.com`.

**Schema (gói `backend/app/endpoint/`, bảng mới).**

| Bảng | Cột chính | Ghi |
|---|---|---|
| `ep_source_state` | `source_key`, `tenant_id`, `data_region`, `endpoints`, `alert_cursor`, `captured_at`, `last_ok_at`, `last_error`, `last_error_at` | Một dòng / nguồn; `source_status` đọc qua `_states` |
| `ep_endpoint` | `source_key`, `endpoint_id`, `type` (`server` \| `computer`), `hostname`, `os_name`, `os_platform`, `health` (`good` \| `suspicious` \| `bad` \| `unknown`), `health_services`, `health_threats`, `tamper_protection` Bool, `products` Text JSON, `agent_version`, `last_seen_at`, `isolation`, `captured_at` | Thay theo nguồn mỗi lần đồng bộ ok; UNIQUE (`source_key`, `endpoint_id`); IP / MAC đi vào `net_iface` (`source_kind=sophos`, `owner_kind=endpoint`, `role=guest`) |
| `ep_alert` | `source_key`, `alert_id`, `raised_at`, `severity` (`high` \| `medium` \| `low`), `category`, `type`, `description`, `endpoint_id`, `hostname` | UNIQUE (`source_key`, `alert_id`); retention `EP_ALERT_RETENTION_MONTHS` = 13 (`collectors/retention.py`) |

**Nối vào app.**

| Phần | Việc |
|---|---|
| `sources.py` | Kind `sophos` (`ENDPOINT_KINDS`), `Settings.endpoint()`; form ở Cài đặt → Nguồn dữ liệu: Client ID, Client Secret, tenant (tuỳ chọn), chu kỳ (mặc định 60 phút); nút *Kiểm tra* gọi token + whoami |
| `source_status.py` | Nhóm `endpoint` = “Endpoint (Sophos)”; chip trên thanh trên |
| `collectors/scheduler.py` | `_sync_endpoint_task` trong `run_syncs` (khoá theo nguồn, `db.rollback()` trước khi gọi mạng như NBU / OME) |
| `cmdb/builder.py::_endpoint` | Không tạo CI loại mới: endpoint `server` ghép **VM** theo thứ tự MAC (mạnh) → FQDN / tên ngắn (yếu) → IP (yếu), đúng một ứng viên; ghép được thì gắn thuộc tính `attrs.sophos` = {health, tamper, lastSeen} lên CI VM / host. Không ghép được → danh sách “endpoint mồ côi” (P05) |
| `correlation/rules.py` | P01–P05 (bảng dưới), cần nhóm `endpoint` + `virtualization` ok |
| `inbox.py` | Nguồn `endpoint` = “Bảo vệ endpoint”: một mục cho mỗi máy có alert `high` chưa quá 7 ngày (mức VƯỢT NGƯỠNG) hoặc `medium` (CẢNH BÁO), `ci` = VM ghép được; `events.SOURCES += ("endpoint",)`; `alert_rules` `endpoint` mặc định **bật** mức `bad` |
| Trang | Tab **“Bảo vệ endpoint”** trong *Sức khoẻ hạ tầng* (`#/health/endpoint`): KPI độ phủ, bảng máy (tên VM + **IP** theo quy tắc 9, health, tamper, agent, lần thấy cuối), alert 30 ngày; khối Sophos trên thẻ VM |
| Báo cáo | PDF / Excel “Độ phủ bảo vệ endpoint” (`report_endpoint.py`, `excel_endpoint.py`), khai `exports.py`, thẻ Trung tâm báo cáo nhóm *Sức khoẻ & cấu hình hạ tầng* (quy tắc 10) |
| `evidence/service.py` | Control **A.8.7 Chống mã độc**: Excel độ phủ + alert trong kỳ; không có nguồn → `KHONG_CO_DU_LIEU.txt` |
| `ai_platform` / MCP | Hostname Sophos vào `_source_names` của `Masker`; `mcp_extra.ico_source_status` tự có nhóm mới |
| `demo_generator.py` | 90 % VM demo có agent, khớp tên / IP / MAC; cố ý: 5 VM bật không có agent (P01), 2 endpoint `bad` (P02), 1 tamper tắt (P03), 1 endpoint 20 ngày không liên lạc (P04), 1 endpoint không có trong vCenter (P05), 3 alert `high` |

**Quy tắc đối soát (mã `P`, đi qua engine E3, Hộp việc nguồn `xcheck`).**

| Mã | Phát hiện | Điều kiện | Mức |
|---|---|---|---|
| P01 | VM chưa có bảo vệ endpoint | VM bật > 7 ngày, HĐH Windows / Linux server (`os_classify`), không ghép được endpoint nào. Loại trừ: appliance (VCSA, NSX, OME…) theo danh sách tên / guestId cấu hình được | CẢNH BÁO (VM hệ thống mức 1–2: VƯỢT NGƯỠNG) |
| P02 | Agent không khoẻ | `health` = `bad` | CẢNH BÁO; `suspicious` → THEO DÕI |
| P03 | Tamper protection tắt | `tamper_protection` = false | CẢNH BÁO |
| P04 | Agent mất liên lạc | VM vẫn bật nhưng `last_seen_at` cũ hơn 7 ngày | THEO DÕI |
| P05 | Endpoint không có trong hạ tầng | endpoint `server` không ghép được VM / host nào quá 30 ngày (máy đã xoá, Sophos chưa dọn hoặc máy ngoài vCenter) | THEO DÕI (info nếu `type=computer`) |

Ngưỡng 7 / 30 ngày và danh sách loại trừ P01 nằm ở khối “Quy tắc đối soát” (Cài đặt → Cảnh báo, E3).

**Test.**
- `test_sophos_client.py`: `allow` cho POST token, từ chối POST `/endpoint/v1/endpoints/x/isolation` và PUT tamper;
  `dataRegion = https://evil.example.com` → lỗi nguồn, không gọi; phân trang 2 trang `pageFromKey`; 429 → `stale`;
  secret không xuất hiện trong log (`caplog`).
- `test_sophos_parse.py`: fixture `backend/tests/fixtures/sophos_*.json` (endpoint đủ trường / thiếu `ipv4Addresses` / `health` rỗng).
- `test_endpoint_rules.py`: VM bật 8 ngày không agent → P01 bad; mức 1 → crit; 6 ngày → không; appliance `VCSA` → không;
  `last_seen` 8 ngày → P04; endpoint không VM 31 ngày → P05; Sophos lỗi → P01–P05 không chạy, phát hiện cũ giữ `open`.
- `test_builder_endpoint.py`: MAC trùng → ghép mạnh; 2 VM cùng tên ngắn → không ghép (I07).
- `test_report_center.py`, `test_owner_access` (route mới) xanh.

**Nghiệm thu.** DEMO: trang Bảo vệ endpoint đúng 5 / 2 / 1 / 1 / 1 ca cố ý; PDF đúng số với trang; alert `high` demo thành
sự cố gắn VM; gói bằng chứng ISO có A.8.7; ui_audit 1440 + 390 px.

**Ngoài phạm vi E7.** Đọc chính sách / loại trừ quét (baseline), luồng SIEM `/siem/v1/*`, Sophos Firewall / XDR query,
thành phần điểm sức khoẻ G10a. Ghi lại làm bước sau nếu cần.

## 8. Hiệu năng (ước lượng ở 3.000 VM, 200 host, 20.000 linh kiện, 30.000 IP; poll 60 phút)

| Bước | Ngân sách | Cách giữ |
|---|---|---|
| `index.load` | ≤ 12 truy vấn, < 600 ms | Mỗi bảng nguồn một SELECT chọn cột; dòng host / VM lấy qua `data_access` cache L1 (không gọi `get_latest_combined` thêm lần nữa) |
| Dựng + diff chỉ mục | < 1,5 s | Dict trong bộ nhớ; ghi theo lô 1.000 |
| Engine | < 1 s | Quy tắc thuần trên dict đã có; X0x dùng `cmdb/impact.Graph` nạp một lần |
| Ghi vòng ổn định | ~0 INSERT; UPDATE `last_seen` theo lô | Chỉ UPDATE khi đổi, hoặc `last_seen` cũ hơn 30 phút (giảm ghi khi poll dày) |
| Hồ sơ thiết bị | < 150 ms | Index (`ci_id`), (`serial_key`), (`ip`, `scope`, `ended_at`) |

## 9. Câu hỏi cho chủ sản phẩm (cần trả lời trước E1)

1. **Δ1 – `guest.net`**: đồng ý đọc thêm thuộc tính này (chỉ đọc) nhưng làm đồng bộ vCenter chậm hơn, hay chỉ đọc cho VM bật?
2. **Δ5**: giữ mã `W…` cho 4 ca bảo hành (đề xuất) hay đổi sang `S10…S13`?
3. **Δ7, Δ8**: đặt cài đặt quy tắc ở Cài đặt → Cảnh báo, và trang Đối soát / Tra IP ở Danh mục → Kiểm kê, có ổn không?
4. **Discord cho `xcheck`**: mặc định tắt (đề xuất), hay bật từ mức VƯỢT NGƯỠNG (S03, S14, X01)?
5. **Proxmox guest agent** (`agent/network-get-interfaces`): đây là GET qua API token, không ghi gì. Có thêm vào phạm vi E1 không?
6. **E7 – tài khoản Sophos** là tenant đơn hay Enterprise / Partner (nhiều tenant)? Danh sách appliance loại trừ khỏi P01
   (VCSA, NSX, OME, NetBackup appliance…) có cần thêm gì? Discord cho nguồn `endpoint` bật sẵn mức VƯỢT NGƯỠNG (đề xuất) hay tắt?

## 10. Prompt cho từng PR (dán *Phần chung* của `ico-v2-prompts.md` ở đầu)

```text
E1 — Đọc docs/design/ico-correlation.md (TK) và docs/design/ico-correlation-impl.md mục 1, 3, 4.1, 7/E1.
Làm đúng bảng E1: chuẩn hoá ở shared/identity.py (sửa cả cmdb/builder._physical bỏ serial rác), thu thêm NIC / vmk /
serial controller / ship date ở 5 nguồn (chỉ đọc, cùng phiên), bảng net_iface thay theo nguồn trong cùng transaction,
demo có ca cố ý. Đo thời gian đồng bộ vCenter demo trước / sau và ghi vào mô tả PR.
Nghiệm thu: bảng E1.
```

```text
E2 — Đọc impl mục 2, 4.2, 5.2, 5.3, 7/E2. Tạo correlation/models.py (+ stored_text), index.py, bước "xcheck" trong
scheduler (sau cmdb, jobruns.timed), CI storage_controller (CHECK _v2), retention, router /ip và /aliases.
Test (a)–(e) của bảng E2 với đúng số liệu. Nghiệm thu: bảng E2.
```

```text
E3 — Đọc impl mục 3 (shared/codes.py), 5.1, 5.4, 5.5, 6, 7/E3. Engine + mọi quy tắc trừ I06; S10–S13 bọc
hardware/warranty.reconcile, giữ mã W…; nguồn Hộp việc xcheck; asset đọc S10–S13 từ xcheck_finding; alert_rules xcheck
mặc định tắt; khối "Quy tắc đối soát" ở Cài đặt → Cảnh báo. Test từng quy tắc đúng số trong bảng E3.
```

```text
E4 — Đọc impl mục 6, 7/E4 và TK 8.1. service.device + mở rộng services/entities.server_card + entity.js; Ctrl + K theo IP
và serial linh kiện. Chạy skill web-layout (ui_audit 1440 + 390 px).
```

```text
E5 — Đọc impl 7/E5, TK 8.2–8.4, CLAUDE.md quy tắc 10. Trang Đối soát + Tra IP ở Danh mục → Kiểm kê, PDF / Excel cùng
nguồn số, Trung tâm báo cáo. ui_audit 1440 + 390 px.
```

```text
E6 — Đọc impl 7/E6. Thêm "xcheck" vào events.SOURCES, ci_timeline ghép dòng ip_binding (không ghi change_log),
test timeline + gom sự cố của bảng E6.
```

```text
E7 — Đọc impl 7/E7. Nguồn kind "sophos" (gói backend/app/endpoint/): client chỉ GET qua JsonClient + allow, ngoại lệ duy nhất
POST https://id.sophos.com/api/v2/oauth2/token (thêm vào CLAUDE.md quy tắc 1 trong PR), kiểm dataRegion bằng regex trước khi
gửi token; bảng ep_source_state / ep_endpoint / ep_alert; net_iface source_kind sophos; ghép VM trong cmdb/builder;
quy tắc P01–P05; Hộp việc nguồn endpoint + events.SOURCES; tab Sức khoẻ hạ tầng → Bảo vệ endpoint; PDF / Excel + Trung tâm
báo cáo; control ISO A.8.7; demo có đủ ca cố ý. Cập nhật CLAUDE.md (bản đồ code) và docs/huong-dan-chi-tiet.md.
Test và nghiệm thu: bảng E7.
```
