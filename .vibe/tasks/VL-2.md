# VL-2: Frontend — Ctrl K khung xem trước VM + khối "Hồ sơ nhanh VM" trên thẻ VM
## Mục tiêu
Trong Ctrl K (`openPalette`), dòng VM đang chọn có khung xem trước bên phải (≥ 1024 px) với thao tác nhanh; thẻ VM có khối "Hồ sơ nhanh" ở đầu tab Tổng quan, cùng một hàm dựng.
## Bối cảnh cần biết
- PLAN.md mục "PLAN VL" (D6–D9) + CHALLENGES "VL Gate 1" (C-05, C-08).
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 (MASTER, token, 4 mức glyph + nhãn qua `uiPill`, `uiTag`, số qua `uiNumber`), 7 (escape mọi chuỗi ngoài bằng `esc()`), 9 (VM kèm IP), 12 (CSS cuối `modules.css`, dùng helper), 13 (gọi API qua `api.entities.vmCard`, không chuỗi `/api/`).
- Skill: `web-layout` (đọc SKILL.md), hook Impeccable chạy sau mỗi lần sửa — lỗi thật thì sửa.
- Backend (task VL-1 làm song song) trả:
  - Hit VM của `/api/search` thêm: `matched` ("ip" | "ip2" | "name" | "hostname"), `matchedValue`, `vm: {ips[≤4], ipMore, guestHostname, isPoweredOn, cluster, host, vcpu, ramGB, diskProvGB, os}`.
  - `vmCard` thêm: `ips` (mọi IP), `infra: {server: {serial, id, model?, level?, levelText?, name?, idracUrl?} | null, datastore: {id, name, primary, count, storage: {volume, volumeId, array, arrayId, vendor, confidence, matchedBy} | null} | null}`, `agents: {cols:[{code,label}], cells:{code:{state, …}} | null, note?} | null`. Có sẵn: `system` (hệ thống + owner / deputy / support), `backup` (coverage, client.status / statusLabel / lastSuccessAt / rpoHours), `os`, `config`, `zabbix`, `ci.sophos`, `vcenterKey`, `cluster`, `host`.
## Phạm vi
- Được sửa: `frontend/js/views/entity.js`, `frontend/css/modules.css` (chỉ thêm ở cuối).
- KHÔNG sửa: backend, `ui.js`, `app.js`, `routes.js`, `api_client.js`, CSS khác.
## Yêu cầu chi tiết
1. Hàm `vmQuickHtml(d, hit)` (một nguồn hiển thị): `hit` = phần (1) từ search (có thể chỉ có hit, `d` chưa có). Nhóm theo câu hỏi, dạng lưới gọn (dl hai cột hoặc 4 nhóm có tiêu đề nhỏ):
   (1) **Định danh**: tên VM, mọi IP (IP chính trước; IP còn lại; "+N" nếu ipMore), hostname HĐH, HĐH, Bật / Tắt (`uiTag`), vCPU / RAM (GB) / Disk (GB) bằng `uiNumber`.
   (2) **Trách nhiệm**: hệ thống (link `#/systems?id=` qua `homeLink('systems', 'id=…')` như code sẵn có), owner / deputy (tên + email), "Chưa gán hệ thống" nếu không có.
   (3) **Chạy ở đâu**: vCenter › cluster (`uiEntityLink('cluster', …)`) › host (`uiEntityLink('host', …)`) › máy chủ vật lý (`enServerLink(serial)` + model + `uiPill` mức OME nếu có, "—" nếu null); datastore (`uiDsLink` hoặc link CI) + nhãn `uiTag('datastore chính')` khi `count > 1` thêm "(+N)" › volume (`enCiLink`) › mảng (`enCiLink`). Không có storage → "chưa ghép volume".
   (4) **Bảo vệ**: Backup — `uiPill` theo coverage (map giống `entityVmHtml`) + lần thành công cuối (`spTimeSafe`); `featureOn('backup')` tắt hoặc `d.backup === null` → bỏ dòng. Agent — mỗi cột một `uiPill` nhỏ theo state (ok→ok "Đạt", exempt→na "Miễn trừ", na→na "Không áp dụng", unknown→na "Chưa xác định", stale→warn "Mất liên lạc", missing→crit "Thiếu"; nhãn dùng đúng chữ của trang Agent tiêu chuẩn nếu `agents.js` có hằng — không import, chỉ chép nhãn); `cells null` → note; `agents null` → bỏ dòng. Zabbix: dòng "Zabbix" từ `d.zabbix` nếu có (ok / bad / unknown) — tái dùng từ vựng `zbxVmHtml`.
   Không có mức chung / verdict trong khối này (C-05).
   Mọi chuỗi ngoài qua `esc()`.
2. Thẻ VM (`entityVmHtml`): chèn `<section class="panel" data-en-tab="overview">` "Hồ sơ nhanh" chứa `vmQuickHtml(d)` lên đầu; gỡ các dòng trùng khỏi khối "Thông tin VM": IP, Hostname guest, Datastore, Hệ điều hành (giữ vCPU, RAM, Disk, VMware Tools, không hoạt động / tắt ngày). Khối "Hệ thống & Owner" giữ (có thao tác gán).
3. Ctrl K:
   - Placeholder: "Tìm VM theo tên, IP, hostname — hoặc host, serial, datastore, mã, trang…" (≤ 1 dòng ở 390 px; nếu dài quá thì rút gọn).
   - Dòng VM: dưới label hiện `matchedValue` khi `matched` là ip2 / hostname (vd "IP phụ 172.16.5.9", "hostname app01.corp.local") — dựng ở frontend, không dùng `sub`.
   - ≥ 1024 px (`matchMedia('(min-width: 1024px)')`): dialog rộng hơn (vd `min(1040px, 96vw)`), hai cột: danh sách | khung xem trước `<aside id="palPreview" aria-live="polite">` cao cố định = danh sách, cuộn riêng. Dòng đang chọn là VM → hiện ngay `vmQuickHtml(null, hit)`; sau 200 ms vẫn chọn dòng đó → `api.entities.vmCard({query: {name, vcenter}})` (cache Map trong phiên palette theo `vcenter|name`), về rồi chỉ vẽ nếu dòng vẫn đang chọn VÀ `d.vcenterKey === hit.entity.vcenterKey` (ngược lại giữ phần (1)). Lỗi → giữ phần (1) + dòng chữ "Không tải được chi tiết". Dòng không phải VM → khung trống gợi ý "Chọn một VM để xem nhanh".
   - Thao tác trong khung: nút "Mở thẻ VM" (= Enter), "Sao chép IP", "Sao chép tên", "Sao chép hostname" (ẩn nếu không có), "Tra IP" (`homeLink('assets-ip', 'ip=…')`, chỉ khi `navItemVisible('assets-ip')`), "Độ phủ backup" (chỉ khi `featureOn('backup')`, link giống `entityVmHtml`). Sao chép: `navigator.clipboard.writeText` bọc try / catch (http không có clipboard → báo "Không sao chép được — chọn chữ để sao chép"), báo kết quả bằng toast sẵn có nếu có (`uiToast`?) — kiểm `ui.js` có hàm nào, không viết mới. Nút đi được bằng Tab; Enter trong ô nhập vẫn mở dòng đang chọn.
   - < 1024 px: không có khung; giữ hành vi cũ.
   - Mũi tên ↑ ↓ cập nhật khung (gọi hàm vẽ khung trong `palKeys` và khi rê chuột / click? — chỉ khi đổi dòng active).
4. CSS: thêm cuối `modules.css`, chỉ dùng token (`var(--…)`), không màu cứng; khung không làm dialog nhảy chiều cao (chiều cao cố định theo `.pal-list` max-height); 390 px không cuộn ngang.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_api_usage.py tests/test_api_catalog.py -q` pass.
- [ ] `node --check frontend/js/views/entity.js` sạch.
- [ ] Hook Impeccable không báo lỗi thật còn lại.
## Ghi chú / bẫy đã biết
- `palShow` vẽ lại cả list; `palState.active` là chỉ số dòng.
- Hàm sẵn có: `uiEntityLink`, `uiEntityHref`, `uiDsLink`, `enServerLink`, `enCiLink`, `uiPill`, `uiTag`, `uiNumber`, `esc`, `homeLink`, `featureOn`, `navItemVisible`, `spTimeSafe`, `refreshIcons` (lucide icon `data-lucide`).
- Server demo đang chạy ở http://localhost:8765 (admin / DemoPass12345) nếu cần nhìn API thật; đừng tắt nó.
