# Mục tiêu
Agent Sophos Central được đối soát chắc chắn với VM (vCenter / Proxmox / Nutanix) và IPAM: ghép có điểm nhiều tín hiệu, lọc IP / MAC nhiễu,
lý do không khớp từng endpoint, admin ghép tay, finding P06 (khớp nhiều VM) / P07 (IP Sophos ≠ IP vCenter). Trên prod hiện mọi endpoint
"không khớp VM nào", độ phủ "—".

# Ngoài phạm vi
- Sửa lỗi gốc nếu job `cmdb` đang lỗi trên prod (chưa có dữ liệu; nếu có sẽ PR riêng). - Ghép máy trạm với tài sản người dùng.
- Đổi cách đếm `vmsProtected` khi 1 VM có 2 agent.

# Sau Gate 1 (CHALLENGES-endpoint-match.md) — các quyết định dưới đây THAY các D tương ứng phía dưới
- G1 (F1) Thêm E-00: trang tự chẩn đoán — không có quyền vào prod nên ICO phải tự nói lý do: lần chạy gần nhất của job `cmdb` / `xcheck`
  (job_runs: trạng thái, giờ, lỗi), P01 đang tạm dừng vì nguồn nào không ok, số endpoint có MAC / IP, số VM có NIC (guest.net).
- G2 (F2) `is_noise_mac`: multicast, toàn 0, VRRP 00:00:5e:00:01/02, tiền tố docker 02:42 — KHÔNG dùng bit LAA (KVM 52:54:00 là MAC thật).
- G3 (F3, F4, F10) Điểm: MAC 100, FQDN 60, tên ngắn 40, IP vCenter 30/IP (tối đa 60), IPAM 20 chỉ khi IP IPAM = IP vCenter của chính VM đó.
  Nhận chỉ khi có tín hiệu MAC hoặc tên (IP / IPAM chỉ cộng). Nhận khi: (a) điểm cao nhất ≥ 60 và hơn thứ hai ≥ 30, hoặc (b) tên ngắn khớp đúng một
  VM trên toàn kho và không ứng viên nào khác → confidence medium. Trước khi so: nếu có ứng viên bật thì loại ứng viên tắt / template. Endpoint stale
  (> STALE_DAYS) không ghép chỉ bằng IP và không sinh P07.
- G4 (F5) Lọc theo dữ liệu (IP / MAC trên > 1 VM bật, hoặc trên > 1 endpoint) CHỈ trong `match()`. I01 chỉ lọc tĩnh (CIDR cấu hình + MAC nhiễu) lúc đọc ở
  `ip_rows`, không lọc lúc lưu net_iface.
- G5 (F6, F8) `ep_vm_match` là nguồn duy nhất endpoint → CI (service.report, `Ctx.endpoint_ci`, độ phủ); ghi trong `build_all` sau upsert CI,
  xoá + chèn một commit. `attrs.sophos` chỉ cho thẻ VM: chọn endpoint `lastSeen` mới nhất, tất định (sort). VM có 2 agent: `vmsProtected` đếm VM
  phân biệt; endpoint thứ hai state matched cùng VM, ghi "trùng agent trên cùng VM". Endpoint chưa có dòng → state `pending` + giờ tính gần nhất.
- G6 (F7) Luôn ghép trước; `workstation` chỉ là nhãn khi type computer và 0 ứng viên.
- G7 (F9) Ghim phủ lúc đọc ở service.report (hiện ngay), builder cũng áp; ghim mồ côi (endpoint không còn) liệt kê để xoá; PDF / Excel / ISO A.8.7 có cột
  "Cách ghép" (tự động: MAC · tên … / ghép tay bởi X).

# Ràng buộc & quyết định
- D1 Tái dùng correlation / cmdb: hàm thuần `endpoint/match.py::match(...)` gọi từ `cmdb/builder._endpoint`; `attrs.sophos` giữ khoá cũ, thêm
  `matchedBy` (list), `confidence` (high / medium), `score`.
- D2 Nhiễu: `shared/identity.py::is_noise_mac` (multicast, locally administered bit 0x02 byte đầu, VRRP 00:00:5e:00:01/02, toàn 0); IP nhiễu =
  loopback / link-local / CIDR cấu hình `XCHECK_NOISE_CIDRS` (mặc định "172.17.0.0/16" — CHỈ docker bridge; 10.42/15 không mặc định vì có thể là
  dải thật) + lọc theo dữ liệu: IP / MAC xuất hiện trên > 1 VM vCenter (VM bật) thì không định danh. Áp dụng cả I01.
- D3 Điểm cộng theo từng VM: MAC 100, FQDN == guestHostname FQDN 60, tên ngắn (tên VM hoặc guestHostname) 40, mỗi IP vCenter riêng 30 (tối đa 60),
  IPAM hostname ↔ IP 20. Nhận khi điểm cao nhất ≥ 60 và hơn thứ hai ≥ 30; hoà → VM bật, không template. Khoá VM = (vcenterKey, vm) như vm_ci,
  map net_iface qua (source_key, owner_ref) để không gộp uuid rỗng / Proxmox trùng.
- D4 Bảng mới (create_all, gói endpoint/models.py, đăng ký stored_text nếu cột JSON Text): `ep_vm_match` (source_key, endpoint_id, ci_id null,
  state matched|pinned|none|ambiguous|workstation CHECK, matched_by, score, candidates Text JSON ≤ 5 {ciId,name,vcenter,score,signals}),
  thay theo nguồn mỗi lần builder chạy (ở leader); `ep_vm_pin` (source_key, endpoint_id PK chung, vcenter_key, vm_name, instance_uuid null, reason,
  created_by, created_at). Ghim thắng tự động; ghim tới VM không còn → state none + lý do "VM đã ghim không còn".
- D5 API: `GET /api/endpoint` thêm `match` mỗi dòng (state, reason tiếng Việt, candidates); `POST /api/endpoint/pins`, `DELETE /api/endpoint/pins/{source}/{id}`
  `require_admin`, audit `endpoint.pin.add/remove`; sau ghim chạy lại ghép cho endpoint đó? → Không: ghi pin + `inbox.invalidate()`, kết quả có ở vòng
  dựng CI kế tiếp; trả `pendingRebuild: true` và UI nói rõ. (Tránh dựng CI trong request.)
- D6 Finding: P06 "Endpoint khớp nhiều VM" (warn, evidence ứng viên), P07 "IP Sophos khác IP vCenter" (warn; endpoint matched bằng mac/hostname,
  hai tập IP sau lọc nhiễu không rỗng và không giao), P05 evidence lý do; `SERVER_OS` thêm "sles". Cài đặt quy tắc như các quy tắc khác.
- D7 Máy trạm: endpoint `type` computer / OS không phải server → state workstation (không tính là lỗi ghép).
- D8 Demo: thêm ca nhiễu (3 worker k8s cùng 172.17.0.1 MAC 02:42 + MAC thật riêng; tên trùng 2 vCenter một VM tắt; một endpoint khớp 2 VM; một IP lệch).
- D9 Trang Bảo vệ endpoint: cột VM hiện VM + "ghép theo MAC · tên" hoặc lý do + ứng viên; nút "Ghép tay" (admin) mở hộp thoại chọn VM
  (tìm theo tên / IP, cột IP theo quy tắc 9); bộ lọc trạng thái ghép; thẻ tổng "Đã ghép / Nhiều ứng viên / Không ứng viên / Máy trạm".
  PDF / Excel thêm cột trạng thái ghép + lý do (cùng nguồn số `endpoint/service.report`).

# Tiêu chí hoàn thành
- [ ] `tests/test_endpoint_match.py` số liệu: 3 worker cùng 172.17.0.1 khác MAC → ghép đủ 3 (matchedBy mac+hostname); tên trùng 2 vCenter + IP riêng
      → VM bật 70 vs 40; 40=40 → ambiguous + P06; ghim đè; P07 10.1.1.5 vs 10.1.1.6 → 1 finding; is_noise_mac("02:42:ac:11:00:02") True;
      IP 172.17.0.1 không định danh.
- [ ] Demo: trang endpoint có đủ 4 trạng thái; test API pins (admin 200, user thường 403, owner scope 403).
- [ ] `python -m pytest tests -q` (hoặc các file liên quan + CI) pass; pyflakes; UI audit 1440 + 390.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| E-00 | Tự chẩn đoán đối soát trên trang endpoint (job cmdb / xcheck, P01 tạm dừng, số MAC / IP / NIC) + test | — | Thấp | todo |
| E-01 | identity noise + config CIDR + `endpoint/match.py` thuần + test | — | TB | todo |
| E-02 | bảng ep_vm_match / ep_vm_pin + builder dùng match + API pins + demo nhiễu + test | E-00 | Tự chẩn đoán đối soát trên trang endpoint (job cmdb / xcheck, P01 tạm dừng, số MAC / IP / NIC) + test | — | Thấp | todo |
| E-01 | Cao | todo |
| E-03 | P06 / P07 / P05 evidence / I01 lọc nhiễu / sles + test | E-02 | TB | todo |
| E-04 | UI endpoint.js + PDF / Excel + docs | E-02, E-03 | TB | todo |
