# Spike: API chẩn đoán backup Veritas (Flex Appliance + NetBackup REST)

Ngày: 2026-12-10, lần 2. Chỉ đọc tài liệu công khai, không gọi hệ thống thật.
- Mở được `sort.veritas.com` và `docs.cohesity.com`.
- `www.veritas.com` chuyển hướng sang `www.cohesity.com`, host này vẫn bị chặn, nên link `www.veritas.com/support/...` của lần 1 vẫn chưa đọc được. Không cần nữa vì cùng nội dung đã có trên SORT / docs.cohesity.
- **Nguồn chính là file OpenAPI chính thức** trên SORT, đã tải về và đọc bằng script:
  - Flex: 3.2, 4.0, 5.0, 6.0, 7.0. Không thấy spec cho 2.x; spec 8.0 chưa có trên SORT.
  - NetBackup: 10.4 và 11.1, gồm `storage.yaml`, `admin.yaml`, `manage.yaml`.

Ký hiệu nguồn dùng trong file:

| Ký hiệu | URL (thư mục Swagger UI, file spec nằm cùng thư mục) |
|---|---|
| `[F32]` | https://sort.veritas.com/public/documents/FAPP/3.2/veritas5360/productguides/html/flex-restapis/flex-restapis.yaml |
| `[F40]` | https://sort.veritas.com/public/documents/FAPP/4.0/veritas5360/productguides/html/flex-restapis/flex-4.0.0-restapis.json (nội dung là YAML) |
| `[F50]` | https://sort.veritas.com/public/documents/FAPP/5.0/veritas5360/productguides/html/flex-restapis-5.0/flex-restapis-5.0-20240627014852.yaml |
| `[F60]` | https://sort.veritas.com/public/documents/FAPP/6.0/veritas5360/productguides/html/flex-restapis-6.0/flex-restapis-6.0-20241122232010.yaml |
| `[F70]` | https://sort.veritas.com/public/documents/FAPP/7.0/veritas5360/productguides/html/flex-restapis-7.0/flex-restapis-7.0-20260213161318.yaml |
| `[FWP]` | White paper "Flex Appliance API Guide", 02/2022, dành cho Flex 2.0–2.1: https://sort.veritas.com/DocPortal/pdf/FlexApplianceAPIGuide |
| `[FCA]` | "API Endpoints … for CyberArk", 2024: https://sort.veritas.com/DocPortal/pdf/FlexCyberArkAPIEndpoints |
| `[FAG]` | Getting Started and Administration Guide 6.0: https://sort.veritas.com/DocPortal/pdf/130821112-166974842-1 |
| `[NBS]` / `[NBA]` / `[NBM]` | Lần lượt `storage.yaml` / `admin.yaml` / `manage.yaml` trong https://sort.veritas.com/public/documents/nbu/10.4/windowsandunix/productguides/html/{storage,admin,manage}/ (11.1: thay `10.4` bằng `11.1`) |

Spec cùng nội dung có cho các model 5150, 5250, 5260, 5340, 5350 và 5360. Chỉ khác thư mục `veritas5360`, theo kết quả tìm kiếm SORT
(https://sort.veritas.com/search/index?q=Flex%20API).

## 1. Flex Appliance REST API

### Base URL, phiên bản, xác thực

- **Base URL**:
  - Từ 5.0: `https://<console-hostname>/api`. Spec ghi `host: <console-hostname>`, `basePath: /api`, `schemes: [https]` `[F50][F60][F70]`.
  - 3.2 / 4.0: spec ghi `basePath: /api/v1/` nhưng ghép path không đồng nhất `[F32][F40]`.
  - Port không ghi trong spec, mặc định là 443 (suy ra, **chưa xác minh**).
- **Phiên bản**: title "Flex Appliance administration API", `info.version` = `5.0-…` / `6.0-…` / `7.0-…`.
- **Đăng nhập**: `POST /api/v1/login`, body `{"username","password","totp"?}` `[F50][F70][FCA]`.
  - Response `AuthResponse`: `token`, `refreshToken`, `userId`, `username`, `accountStatus`.
  - Mỗi tài khoản tối đa 10 phiên.
- **Gửi token**: header `X-Auth-Token`. securityDefinitions `AuthToken` ghi `in: header`, `name: X-Auth-Token`, "Format: JWT" `[F50][F70]`.
- **Đăng xuất**: `POST /api/v1/logout`, header `refresh-token` (bắt buộc) `[F70]`. Tài liệu CyberArk gửi thêm `x-auth-token` `[FCA]`.
- **Flex 2.x**: `POST https://<console>/authservice/api/v1/auth` trả `{"username","token"}`, header `x-auth-token` `[FWP]`.
  Spec 3.2 trở lên không còn path này. Flex 3.0 / 3.1 / 3.3 dùng đường nào thì **chưa xác minh**.
- **Token dán sẵn, không cần POST login**:
  - *Personal API token*: tạo trên Console (user icon → Generate personal API token), có quyền như tài khoản, giới hạn được IP nguồn
    (https://docs.cohesity.com/docs/flexappliances/8.0/130821112-173888505-0/v165999428-173888505).
    Login có `time-to-live` + `revocable` cũng tạo token loại này `[F70]`.
  - *Metrics token*: xem mục 2.

### Endpoint GET liên quan

Theo `[F50][F60][F70]`. Endpoint 4.0 ghi rõ ở cột cuối.

| Nhu cầu | Endpoint | Trường chính | Có từ |
|---|---|---|---|
| **Phần cứng** | `GET /api/v1/nodes/{node}/health/hardware?include=all`. Bỏ `include` thì chỉ trả linh kiện đang lỗi. | `hostname`, `last-cached`, `last-responded` (UNIX); `appliance[]`, `rbods[]`, `ebods[]`, `jbods[]`. Mỗi phần tử: `id`, `properties.shelfId`, `types[]` (`type` như "Fan", "giống `show hardware-health`"), `components[]` gồm `id` (vd "System Fan 1") và `properties.State` (OK / Failed…), `properties.Status` (Present…). Ghi chú: "attributes vary for different component". | 5.0 (không có trong 3.2 / 4.0) |
| Dịch vụ / instance | `GET /api/v1/nodes/{node}/health/services`. **Không** dùng `live=`, vì tài liệu ghi gọi realtime tăng tải hệ thống. | `cluster-svc.state` và `instances[].state`: 0 running · 1 not running · 2 không phản hồi · 3 failed · 4 unknown · 5 transition · 6 caution · 7 critical. Có thêm `local-svc[]` (`service-name`, `state` 0–4), `last-checked`. | 5.0 (3.2 / 4.0: `GET /services/health-check?node=`) |
| Node | `GET /api/v1/nodes`, `/nodes/{node}` | `name`, `serial-number`, `state`, `version`, `firmware-version`, `bios-version`, `ipmi.ip-addresses`, `cpu`, `memory` | 4.0 |
| Storage | `GET /api/v3/storage?include=enclosures` | `capacity`, `reserved`, `allocated`, `available`; `enclosures[]` gồm `id`, `capacity`, `internal`, `primary`, `luns[]` | 5.0 (4.0: `/v2/storage`, `/v1/storage/shelves`) |
| Shelf | `GET /api/v1/storage/enclosures` | **chưa đọc schema** | 4.0 |
| FC / NIC | `GET /api/v1/fcports`, `/fcports/{slot}/{port}`, `/networks` | **chưa đọc schema** | 4.0 |
| Instance | `GET /api/v3/instances`, `/v3/instances/{id}` | `id`, `name`, `hostname`, `application-name` (vd NetBackupMedia), `display-version`, `state[]` (`node`, `message`…), `networks[]`, `immutable-storage`, `lockdown.mode` | 4.0 |
| Task | `GET /api/v1/tasks`, `/tasks/{id}` | `id`, `status`, `type`, `details` `[FWP]` | 2.0 |
| Cấu hình cảnh báo (không phải alert) | `GET /api/v1/notifications/{snmp,smtp,callhome}` | — | 4.0 |

Hai nhu cầu **không có endpoint**:
- **Alert / sự kiện đang mở**: không có trong spec 3.2–7.0. Chỉ có cấu hình kênh gửi.
  Cách gần nhất: `health/hardware` không kèm `include` trả về linh kiện đang lỗi.
- **Phân vùng `/log`, `/inst`, MSDP**: không có trong spec. `/v3/storage` chỉ cho tổng của appliance.

Spec chỉ có schema, **không có ví dụ JSON đầy đủ**. Các giá trị ví dụ ở bảng trên lấy từ trường `example` của schema.

## 2. Metrics (Prometheus)

- **Endpoint**:
  - Từ 6.0: `GET /api/v1/metric/{querying-apis}`, quyền "all accounts, metrics token" `[F60][F70]`.
  - 5.0: `/v1/metric/{prometheus-querying-apis}` `[F50]`.
  - Grafana trong `[FWP]` dùng URL `http://<console>/metric`. URL nào thực sự phục vụ: **chưa xác minh**.
- **Metric có tên trong spec** `[F60][F70]`:
  - `flex_storage_total_space`, `flex_storage_used_space`, `flex_storage_up`;
  - `flex_storage_last_scrape_error`, `flex_storage_scrape_errors_total`, `flex_storage_scrapes_total`;
  - `appliance_pd_info` (thông tin ổ vật lý; M.2 không có manufacturer / model);
  - `instance_data_change_rate`.
- **Truy vấn PromQL tuỳ ý**: dạng `/metric/query?query=…`, ví dụ trong spec là `node_memory_Mem_Total_bytes`.
  Có metric node_exporter cho filesystem (`/log`, `/inst`) hay không thì **chưa xác minh**.
- **Tạo token**: Console → Settings → Remote management → Predefined API tokens → Generate → Metrics.
  - Vai trò Administrator hoặc Security administrator; mỗi loại chỉ một token; giới hạn được ≤ 5 IP / subnet
    (https://docs.cohesity.com/docs/flexappliances/8.0/130821112-173888505-0/v151900449-173888505).
  - Qua API: `POST /api/v1/tokens/{type}`, mã quyền `cb02` = metrics `[F70]`.
  - Có từ Flex 2.1 `[FWP]`.
- **Header**: `X-Auth-Token: <metrics token>` `[FWP]` (mục Grafana custom header).
- **Phạm vi quyền**: `health/hardware`, `nodes`, `storage` ghi quyền "all accounts", không có "metrics token".
  Suy ra metrics token **không** đọc được phần cứng; cần personal API token của một tài khoản. Vai trò tối thiểu: **chưa xác minh**
  (7.0 có custom role: `POST /v1/access/roles` `[F70]`).

## 3. SNMP

- **Chỉ gửi trap, v2c / v3**. Docs ghi "Flex Appliance supports SNMP v2c and SNMP v3 alerting capabilities"
  (https://docs.cohesity.com/docs/flexappliances/8.0/167328346-167361632-0/v167328393-167361632).
  `[FAG]` chỉ hướng dẫn "Configuring SNMP alerts", không có mục poll.
- **MIB**: `VERITAS-APPLIANCE-MONITORING-MIB`, gốc `enterprises.48328.3.9`, tức `1.3.6.1.4.1.48328.3.9`
  (https://sort.veritas.com/public/appliance/flex/documents/veritas-snmp-mib.txt).
  - Đúng **một** OBJECT-TYPE: `vrtssystemName` (read-only, chỉ là varbind của trap).
  - **40 NOTIFICATION-TYPE**, ví dụ `vrtsfanTrap` (systems.3), `vrtspowerTrap` (.4), `vrtstemperatureTrap`, `vrtsdiskTrap`,
    `vrtsenclosurediskTrap`, `vrtspartitionTrap`, `vrtsstoragestatusTrap`, `vrtsapplianceClusterServicesTrap`.
  - Không có bảng health để GET / walk. Vậy là **không poll được bằng MIB này**.
- Ví dụ trap test có các trường `…__errorstatus`, `…__state`, `…__status`
  (https://docs.cohesity.com/docs/flexappliances/8.0/167328346-167361632-0/v167328401-167361632).
- Dùng SNMP thì ICO phải nhận trap trên UDP 162. Đó là thay đổi kiến trúc, không khuyến nghị.

## 4. NetBackup REST 10.x

- **Base**: `https://<primary>:1556/netbackup` (`servers` trong `[NBS]`).
- **Header**: `Accept: application/vnd.netbackup+json;version=11.0`. 10.4 dùng API version 11.0, 11.1 dùng 14.0.
- **Xác thực**: `Authorization` (API key hoặc JWT).

| Endpoint | Kết quả | Trường chính |
|---|---|---|
| `GET /storage/storage-servers/{storageServerId}/disk-volumes` (và `/{diskVolumeId}`) | **Đã xác minh** `[NBS]` 10.4 + 11.1. Namespace `\|STORAGE\|STORAGE-SERVERS\|DISK-VOLUMES\|` VIEW. Có `filter` OData, `page[limit]`, `page[offset]`. | `diskVolumeName`, `state` (UP / DOWN / UNKNOWN), `rawSizeBytes`, `freeSizeBytes`, `availDiskSpace` (MSDP), `currentRead/WriteStreams`, `wormModeType`, `readOnly`. ⚠ Phần `cloudAttributes.proxyServerDetails.proxyCredentials.password` có trong schema: không được lưu hay log. |
| `GET /storage/disk-pools`, `/{diskPoolId}` | **Đã xác minh** `[NBS]` | `diskPoolState` (UP / DOWN / TRANSIENT), `highWaterMark`, `lowWaterMark` (%), `rawSizeBytes`, `usableSizeBytes`, `availableSpaceBytes`, `usedCapacityBytes`, `diskVolumes[]` (`name`, `state`, `rawSizeBytes`, `freeSizeBytes`), `sType` |
| `GET /admin/jobs/{jobId}/try-logs` (và `/{attempt}`) | **Đã xác minh** `[NBA]` | `tryNumber`, `tryStartTime`, `tryEndTime`, `tryStatusCode`, `tryStatusMessage`, `tryMediaServer`, `trySourceStorageUnit`, `tryDestinationStorageUnit`, `tryLog[]` (`timestamp`, `severity` INFO…CRITICAL, `message`) |
| `GET /admin/jobs/{jobId}/progress-logs` | Có `[NBA]`, chưa đọc schema | — |
| `GET /admin/hosts/{hostId}/services` (và `/{serviceName}`, `/processes`) | **Đã xác minh** `[NBA]`. `hostId` = `uuid` lấy từ `GET /config/hosts`. | `id` (tên daemon), `displayName`, `status` (RUNNING / STOPPED / DISABLED), `serviceExitCode` |
| `GET /manage/alerts` (và `/{alertId}`) | **Đã xác minh** `[NBM]`. Không lọc thì chỉ trả 10 alert mới nhất. | `title`, `description`, `severity` (INFO / WARNING / ERROR), `category` (chỉ có **JOB**), `subCategory`, `context` (JOB_STATE_FAILED…), `createdDateTime`, `params`. Lọc OData theo `alertId`, `severity`, `category`, `subCategory`. Chỉ là alert **job**, không có alert phần cứng / appliance. |
| `/admin/alerts` | **Không có** trong `[NBA]` 10.4 / 11.1 | — |
| Health appliance qua NBU | **Không có** trong storage / admin 10.4 / 11.1 | — |

## Đề xuất phạm vi đọc

**NetBackup**: làm được ngay, không cần ngoại lệ mới vì `POST /netbackup/login` đã có trong quy tắc 1.
- `GET /storage/disk-pools[/{id}]`
- `GET /storage/storage-servers[/{id}]`
- `GET /storage/storage-servers/{id}/disk-volumes`: bỏ qua `cloudAttributes`.
- `GET /admin/jobs/{jobId}/try-logs`: đọc theo yêu cầu, chỉ cho job lỗi.
- `GET /config/hosts` → `GET /admin/hosts/{uuid}/services`
- `GET /manage/alerts?filter=…`: chỉ alert job.

**Flex 5.0 trở lên**:
- **Sơ đồ phần cứng có nguồn chỉ đọc**: `GET /api/v1/nodes/{node}/health/hardware?include=all`, kèm `nodes`, `v3/storage?include=enclosures`,
  `storage/enclosures`, `health/services`, `v3/instances`, `metric/query`.
- **Xác thực khuyến nghị**: personal API token của tài khoản chỉ đọc, dán sẵn, gửi `X-Auth-Token`, giới hạn IP của ICO.
  Cách này **không cần ngoại lệ POST**. `JsonClient.allow` chỉ cho GET.
- Nếu buộc dùng mật khẩu thì ngoại lệ thêm vào quy tắc 1 là `POST /api/v1/login` và `POST /api/v1/logout` (header `refresh-token`).
  Cấm `POST /v1/tokens*`, `/token/renew`, `/smtp/test`, `/snmp/test` và mọi PUT / DELETE.
- Không dùng `health/services?live=…`.

**Flex 3.x / 4.0**: không có REST phần cứng; chỉ có `nodes`, `storage`, `services/health-check`, `metric`.
**Flex 2.x**: chỉ có metric và task.

## Chưa xác minh

- Port thực tế (mặc định 443?); full URL của login trên 3.x / 4.0 (spec ghép path lẫn lộn); Flex 3.0 / 3.1 / 3.3 / 8.0 không có spec.
- Metric nằm ở `/metric` hay `/api/v1/metric` trên từng phiên bản.
- Vai trò tối thiểu đọc được `health/hardware`. Metrics token có đọc được không (spec ngụ ý **không**).
- **Slot ổ đĩa**: `components[].id` / `properties` "tuỳ linh kiện". Có số slot hay không phải xem output thật.
  CLI `show hardware-health node component=Disk|Power|Fan|Network|Temperature…` có các loại linh kiện tương ứng `[FAG]`.
- Schema của `storage/enclosures`, `fcports`, `networks`, `progress-logs`.
- Metric node_exporter cho `/log`, `/inst`; dung lượng MSDP chỉ có từ phía NBU (`availDiskSpace`, disk-pool).
- Alert / sự kiện đang mở của Flex: không có REST (đã rà spec 3.2–7.0); chỉ có trap / email / Call Home.
- Mã NBU riêng cho đầy `/log` của appliance.
- Mã trạng thái NBU 84 / 129 / 213 / 800 / 2074 / 2106 / 4207: giữ kết quả lần 1 (đã có trong `backend/app/backup/status_codes.py`).
