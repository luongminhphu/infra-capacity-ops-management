# Kế hoạch
# VN — Mạng vCenter: vSwitch, port group, VLAN (26/12/2026)
Yêu cầu của anh Phú 26/12/2026 14:15 (giờ VN): "Lấy thêm dữ liệu chuyên sâu network, vlan trên vcenter vswitch"; 14:16: cần mở quyền gì thì cấp thêm nhưng nguyên tắc vẫn là read only, không tác động ngược hệ thống.
Mục tiêu: trên trang Tra IP, mỗi card mạng của VM / vmkernel cho biết port group, VLAN, switch ảo, card vật lý và cổng switch vật lý; bấm VLAN ra mọi port group + VM cùng VLAN; báo khi VLAN trên vCenter khác IPAM.
Merge: chờ anh Phú duyệt PR này (uỷ quyền 13:44 ghi cho #462).

## Ngoài phạm vi
Phần đọc sâu còn lại của vCenter (thread riêng "Đọc sâu toàn bộ thông tin vCenter"); trang danh sách VLAN / xuất báo cáo; quy tắc đối soát mới; VLAN đặt đè ở từng dvPort (FetchDVPorts); SAN switch; NSX.

## Quyết định
- D1 `vcenter/network.py`: chỉ thuộc tính `config.network.{vswitch,portgroup,pnic,proxySwitch,vnic}` của host, `DistributedVirtualSwitch.{name,uuid,summary.productInfo}`, `DistributedVirtualPortgroup.{name,key,config}`, `config.hardware.device` của VM (đọc chung một lần với `config_facts`, nay cho mọi VM) + một phương thức đọc `HostNetworkSystem.QueryNetworkHint` (System.Read, CDP / LLDP) theo host, ngân sách 20 giây, lỗi / hết giờ thì bỏ, không làm hỏng kiểm kê. Ghi vào quy tắc 1.
- D2 Hai bảng thay theo vCenter: `vnet_switch` (host × switch, MTU, phiên bản, uplinks JSON) và `vnet_portgroup` (kind std / dvs, host rỗng cho dvs, vlan_type access / trunk / pvlan / none / nsx / unknown, vlan_id, vlan chữ, chính sách bảo mật, thứ tự uplink). Đọc lỗi (`extras["network"]` None) thì giữ bảng cũ.
- D3 `net_iface` thêm cột nullable `portgroup`, `vswitch`, `vlan_id`, `vlan`, `connected`. Port group chuẩn thuộc từng host: VLAN lấy theo host VM đang chạy.
- D4 Card ảo ghép với guest.net theo MAC; card không có trong guest.net thêm dòng không IP. Card không nối (VM tắt) và không có IP KHÔNG tham gia ghép Sophos / Zabbix / agent (`builder._vm_inputs`): bản sao tắt cùng MAC sẽ làm mất ghép đúng một ứng viên.
- D5 VLAN lệch chỉ so khi vCenter là access (1–4094) và ô VLAN của IPAM chứa đúng một số.
- D6 `GET /api/correlation/vlan/{1..4094}` (nhóm quyền inventory): port group mang VLAN + trunk có chứa VLAN, card mạng (≤ 500, có tổng) kèm CI + IP, dải IPAM cùng VLAN. Trang dùng lại ô tra: gõ "VLAN 120".
- D7 DEMO sinh cùng dạng: vSwitch0 (quản trị, vMotion), dvSwitch (VM), VLAN khớp IPAM demo + một ca lệch, một trunk, một uplink đứt.

## Tiêu chí hoàn thành
- [ ] Test với đối tượng pyVmomi thật (std, dvs, trunk, pvlan, NSX, uplink đứt, CDP, LLDP, hint lỗi); test ghép MAC, VM tắt không ảnh hưởng ghép Sophos; test API VLAN + quyền; đọc lỗi giữ dữ liệu cũ.
- [ ] `pytest tests -q` pass, pyflakes sạch, `ui_audit.js` assets/ip ở 1440 + 390 px.

| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| VN-1 | Đọc + lưu + demo | Cao | done |
| VN-2 | API mạng / VLAN + trang Tra IP + tài liệu | TB | done |

# Chờ lượt: phần còn lại của LK
LK: liên kết VMware ↔ storage để chẩn đoán (app → VM → ESXi / datastore → volume → mảng)
Yêu cầu của anh Phú 25/12/2026: dữ liệu VMware và Pure / NetApp liên thông hai chiều, có hệ quả, chỉ ra điểm nghẽn để tìm nhanh nguyên nhân. Bỏ tầng SAN switch (và Xormon):
tiêu chí chọn việc là quan hệ, tác động, nguyên nhân để ra quyết định, không thành hệ thống monitoring thuần tuý.
Uỷ quyền merge: anh Phú viết trong thread này 26/12/2026 00:08 (giờ VN) "Tự duyệt PR và merge vào main mà không cần hỏi lại tôi" → LK-1 tự merge khi test, Gate 2 và security review đạt.
26/12/2026 00:29 (giờ VN), project chat: "Tự động chạy xuyên suốt đêm thực hiện tất cả các task rồi merge vào main mà không cần chờ tôi phê duyệt" → LK-2, LK-3, LK-4 mỗi bước một PR, tự merge khi Gate 2, test và security review đạt.

| Bước | Người vận hành có được | Trạng thái |
|---|---|---|
| LK-1 | Chuỗi đủ hai chiều + đoạn chậm nằm ở đâu (mảng / giữa host và mảng / hàng đợi ESXi), có số đo | done |
| LK-2 | Sơ đồ quan hệ hệ thống → VM → host / datastore → volume → mảng trên một trang, tô điểm nghẽn | done |
| LK-3 | Chiều ngược: VM nào tạo tải lên volume (IOPS, thông lượng mỗi VM), VM ồn ào, lịch sử từng volume | done |
| LK-4a | Sổ CI: mọi datastore của VM, mọi volume của datastore, LUN → FlexVol, tác động đúng | done |
| LK-4b | Sự cố / Inbox / Trợ lý sự cố: gom theo volume, mảng gốc | done |
| LK-5 | Cảnh báo sớm theo độ trễ volume | chờ ≥ 2 tuần lịch sử LK-3 thật |

LK-1 → LK-4b đã xong, quyết định còn hiệu lực ở HISTORY.md. LK-5 cần Gate 1 riêng.

# Hoãn
- Đổi `VmSnapshot.datastore` sang datastore chứa nhiều dữ liệu nhất: ảnh hưởng tầng Showback và biểu đồ capacity, cần quyết định riêng.
- Số SLA và điểm sức khoẻ theo datastore phụ, và sự cố ở volume dùng chung: đổi số đã báo cáo, cần quyết định riêng.
- RTO / số phút bắt buộc khi diễn tập khôi phục: chờ anh Phú quyết.
- Giữ mục *Volume chậm* khi chỉ còn một VM ≥ 20 ms: volume rất đông VM có thể giữ lâu. Xem lại khi có phân bố số thật (cùng dữ liệu LK-5).
