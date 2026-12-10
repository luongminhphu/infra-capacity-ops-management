# Spike: API chẩn đoán backup Veritas (Flex Appliance + NetBackup REST)

Ngày: 2026-12-10. Chỉ đọc tài liệu công khai, không gọi hệ thống thật.

**Giới hạn của spike:** phiên này không mở được `www.veritas.com` và `sort.veritas.com` (DNS bị chặn theo
network allowlist). Nội dung từ hai host đó chỉ có qua **đoạn trích của công cụ tìm kiếm**, chưa đọc trọn trang.
Riêng repo mẫu chính thức `github.com/VeritasOS/netbackup-api-code-samples` (commit `29749ab`, 21/03/2024) đã clone
và đọc code. Muốn xác minh hết các mục "chưa xác minh" thì cần cho phép `www.veritas.com`, `sort.veritas.com` (và có thể
`docs.cohesity.com`, nơi Veritas/Cohesity chuyển tài liệu NetBackup về) trong network settings, rồi chạy lại spike.

## 1. Flex Appliance Console có REST API không?

- **Có.** Veritas có "NetBackup Flex Appliance API Guide" và white paper "NetBackup Flex Appliance Management with REST API".
  - https://www.veritas.com/support/en_US/doc/FlexApplianceAPIGuide
  - https://sort.veritas.com/DocPortal/pdf/FlexApplianceAPIGuide
  - https://www.veritas.com/content/dam/www/en_us/documents/white-papers/WP_netbackup_flex_appliance_api_guide_V1214.pdf
- **Xác thực:** có hai đường, hai nguồn nói khác nhau (thế hệ console cũ / mới):
  - `POST /api/v1/login`, `POST /api/v1/logout`: theo tài liệu tích hợp CyberArk; JWT mặc định sống 15 phút (theo đoạn trích).
    https://www.veritas.com/support/en_US/doc/FlexCyberArkAPIEndpoints
  - `POST /authservice/api/v1/auth`: trả token, gửi trong header `x-auth-token` (đoạn trích từ API Guide).
    https://www.veritas.com/support/en_US/doc/FlexApplianceAPIGuide
  - **Chưa xác minh** đường nào đúng cho Flex 2.x / 3.x hay 5.x / 6.x, và base URL / port (có phải `https://<flex-console>/` port 443 hay không).
- **Token định sẵn, không cần POST login:** Flex có 3 loại API token (white paper). Mỗi tài khoản có tối đa một
  *personal API token*. *Service account* chỉ dùng cho API, không đăng nhập Console được. Token *Metrics* dành cho công cụ
  giám sát, token *Support* cho API logscollect.
  - https://www.veritas.com/support/en_US/doc/130821112-166974842-0/v165999428-166974842 (Managing personal API tokens)
  - https://www.veritas.com/support/en_US/doc/130821112-166974842-0/v151900449-166974842 (Providing access for external monitoring)
  - → **Hướng chỉ đọc tốt nhất:** dùng token Metrics hoặc personal token của service account chỉ đọc, dán sẵn vào cấu hình.
    Không cần ngoại lệ POST login (cùng cách làm với Patch Manager Plus / Zabbix trong ICO).
- **Phiên bản tối thiểu:** **chưa xác minh**. Bài "Flex Appliance 2.1 new features" nhắc tới API, nhưng không thấy được
  nội dung: https://www.veritas.com/support/en_US/doc/130821112-151833038-0/v136237980-151833038

## 2. Endpoint chỉ đọc trên Flex

| Nhu cầu | Kết quả | Nguồn |
|---|---|---|
| Dung lượng storage | `GET https://<Flex IP>/metric` (định dạng Prometheus, token Metrics). Có metric `flex_storage_total_space`, `flex_storage_total_used_space`. Header: chưa thống nhất, KB không ghi tên header, API Guide ghi `X-Auth-Token`. | https://www.veritas.com/support/en_US/article.100053753 · https://vox.veritas.com/t5/Protection/Flex-Appliance-API-integration-with-Grafana/ba-p/884647 |
| Danh sách instance | Guide 6.0 ghi "Use `GET /v3/instances` instead" (bản `/api/v1/instances` cũ đã deprecated). Chưa thấy prefix đầy đủ hay ví dụ JSON. | https://www.veritas.com/support/en_US/doc/130821112-166974842-1 |
| Phần cứng (node, shelf, ổ, PSU, quạt, NIC / HBA, nhiệt độ, slot) | **Không tìm thấy REST công khai.** Tài liệu chỉ có CLI Flex Shell `system hardware-health show …` và trang Console "Viewing the hardware status". White paper nhắc `getHealthHardwareStatus` ("Appliance / Health monitoring") nhưng đó là REST của NetBackup Appliance 5.0, không phải Flex, và path chưa xác minh. | https://www.veritas.com/support/en_US/doc/130821112-136840843-0/v130880456-136840843 · https://www.veritas.com/support/en_US/doc/130821112-151833038-0/v130880456-151833038 |
| Alert đang mở | **Không tìm thấy REST.** Alert chỉ đẩy ra qua Call Home / email / SNMP. | (như dòng dưới, mục 3) |
| Phân vùng `/log`, `/inst`, MSDP | **Chưa xác minh.** Ngoài 2 metric storage tổng ở trên, không tìm thấy endpoint hay metric nào khác. | — |

Không có ví dụ JSON response nào đọc được trong phiên này.

## 3. Lựa chọn chỉ đọc thay thế

**Flex SNMP / Call Home**
- Flex gửi trap SNMP v2c / v3, có file MIB tải về. Cấu hình ở Console → Settings → SNMP (thuộc vai trò security admin).
  - https://www.veritas.com/support/en_US/doc/109354493-152587296-0/v80731656-152587296
  - https://www.veritas.com/support/en_US/doc/130821112-166974842-0/v151974234-166974842
- Flex Scale chỉ gửi trap, **không** cho poll / walk. Flex 5260 / 5360 có cùng giới hạn không thì chưa xác minh.
  Nhận trap nghĩa là ICO phải mở cổng UDP 162 (đổi kiến trúc), cần quyết định riêng.
- Call Home / AutoSupport gửi về Veritas, ICO không đọc được:
  https://www.veritas.com/support/en_US/doc/118608033-130448966-0/v151974234-130448966

**NetBackup REST** (base `https://<primary>:1556/netbackup`; ICO đã dùng ở `backend/app/backup/client.py`)

| Endpoint | Trạng thái | Nguồn / trường chính |
|---|---|---|
| `GET /storage/disk-pools`, `GET /storage/disk-pools/{id}` | **Đã xác minh** | Repo mẫu `snippets/python/storage/storage.py`. ICO đã đọc `diskVolumes[]`, `usableSizeBytes` / `availableSpaceBytes` / `usedCapacityBytes` (`client.py` ~L293). |
| `GET /storage/storage-servers`, `GET /storage/storage-servers/{id}` | **Đã xác minh** (method GET) | Repo mẫu `snippets/python/storage/storage.py` (`get_storage_servers`). Trường response: chưa xác minh. |
| `GET /storage/storage-units` | **Đã xác minh** | Repo mẫu, và ICO đang dùng. |
| `…/storage-servers/{storageServerId}/disk-volumes` | Path **tồn tại**: release notes 8.3 ghi `POST` (tạo cloud volume MSDP). RBAC mẫu có `\|STORAGE\|STORAGE-SERVERS\|DISK-VOLUMES\|` với VIEW. **GET chưa xác minh** trực tiếp. | https://www.veritas.com/support/en_US/doc/103228346-138966007-0/v133235069-138966007 · `recipes/perl/access-control/rbac_role_templates.pl` L309 |
| `/storage/disk-pools/{id}/disk-volumes` | **Không tìm thấy.** Volume nằm dưới storage-servers, hoặc trong `diskVolumes[]` của disk pool. | — |
| `GET /admin/jobs/{jobId}/try-logs` | **Tồn tại.** API ref 8.1.1 ghi job từ `GET /admin/jobs/{jobId}` có link `try-logs` trỏ tới path này. Cấu trúc response và phiên bản 10.x / 11.x chưa xác minh. | https://www.veritas.com/content/support/en_US/doc/NBU_811_API_REF |
| `GET /admin/hosts/{hostUuid}/services`, `…/services/{name}`, `…/processes` | **Đã xác minh** (trạng thái dịch vụ / tiến trình NBU trên media server) | Repo mẫu `recipes/python/admin/services_api.py`, `processes_api.py`, `recipes/go/utils/api_helper.go` L688–781 |
| Appliance health trong NetBackup Web UI API | **Không tìm thấy.** | — |

Header mẫu: `Content-Type: application/vnd.netbackup+json; version=3.0`, `Authorization: <jwt hoặc API key>`
(repo mẫu). Đăng nhập: `POST /netbackup/login` (ICO đã có ngoại lệ này).

## 4. Mã trạng thái NetBackup

ICO đã có các mã này trong `backend/app/backup/status_codes.py`.

| Mã | Ý nghĩa | Nguồn |
|---|---|---|
| 84 | Media write error: driver của hệ điều hành báo lỗi I/O khi ghi media / file trên disk. | https://docs.cohesity.com/docs/netbackup/8.1/44037985-127664609-0/v15098227-127664609 |
| 129 | Disk storage unit is full: file system hết chỗ. | https://docs.cohesity.com/docs/netbackup/9.0/44037985-143647972-0/v15098829-143647972 |
| 213 | No storage units available for use: thường do disk pool bị DOWN. | https://docs.cohesity.com/docs/netbackup/9.0/44037985-143647972-0/v15100108-143647972 |
| 800 | Resource request failed (chỉ có thông điệp; KB nêu chung nguyên nhân với 84 / 213 / 2074 / 2106: Disk Polling Service quá timeout). | https://www.veritas.com/support/en_US/article.100007548 |
| 2074 | Disk volume is down. | https://www.veritas.com/support/en_US/article.100006330 |
| 2106 | Disk storage server is down. Có thể do chứng chỉ NBU trên media server. | https://www.veritas.com/support/en_US/article.100031506 |
| 4207 | Could not fetch snapshot metadata or state files: lỗi snapshot (VMware), hay đi cùng 156. **Không** liên quan đầy disk / phần cứng. | https://www.veritas.com/support/en_US/article.100014376 |

"Đầy log" (`/log` của appliance) **không có mã NBU riêng** trong các nguồn đã thấy: chưa xác minh.

## Đề xuất phạm vi đọc

**Làm được ngay** (NetBackup REST, cùng client và ngoại lệ hiện có, không cần ngoại lệ mới):
- `GET /netbackup/storage/storage-servers`
- `GET /netbackup/storage/disk-pools/{id}`
- `GET /netbackup/admin/jobs/{jobId}/try-logs` (đọc theo yêu cầu khi job lỗi; cấu trúc response cần đo trên máy thật / demo)
- `GET /netbackup/admin/hosts/{hostUuid}/services`

**Flex (giai đoạn sau, cần xác minh thêm):**
- `GET https://<flex>/metric` với token Metrics dán sẵn, **không cần ngoại lệ POST**. Khuyến nghị cách này.
- Nếu buộc phải dùng login thì ngoại lệ quy tắc 1 sẽ là `POST /api/v1/login` + `POST /api/v1/logout`, **hoặc**
  `POST /authservice/api/v1/auth` (tuỳ phiên bản). Chưa chọn được: cần đọc API Guide trên máy thật.
- `GET …/v3/instances`: chưa biết prefix.

## Chưa xác minh

- Base URL / port của Flex API; đường login nào ứng với Flex 2.x / 3.x; phiên bản tối thiểu có API / token Metrics.
- Tên header của token Metrics (`X-Auth-Token` hay header khác); danh sách đủ các metric (có `/log`, `/inst`, MSDP, nhiệt độ hay không).
- REST đọc phần cứng / alert của Flex (có lẽ không có, mới chỉ có CLI và Console).
- Flex 5260 / 5360 có cho SNMP poll không, hay chỉ gửi trap.
- `GET …/storage-servers/{id}/disk-volumes` (GET), các trường response của storage-servers và try-logs trên NBU 10.x / 11.x.
- Mã trạng thái riêng cho trường hợp đầy `/log` của appliance.
