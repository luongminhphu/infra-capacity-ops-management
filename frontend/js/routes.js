// @ts-check
/* =========================================================
   routes.js — the ONE route table of the super app (docs/design/super-app.md §2.1).
   PAGES — one row per page (id, view, sub-tab, feature / spend role, scope, title, description);
   MENU  — the 2-domain menu, each entry grouping pages as in-page tabs (#/<entry>/<tab>);
   VIEWS — per view: its section, how to render it and, for views with internal tabs, how to read /
           set that tab. app.js (navigation) and core.js (sections, rendering) read these tables
           instead of their own if/else chains. A new page = one PAGES row + one MENU tab (+ VIEWS).
   ========================================================= */

/* `scope` lists the global filters that make sense on the page.
   `area` = feature area of the role matrix (backend access/routes.py): one id, a list (any of them) or { all: [...] }; `min: 'edit'` =
   the page only makes sense with "Thao tác". A page without it (Báo cáo, Kho báo cáo, Chi phí) is decided by its own role. */
const PAGES = [
    { id: 'home', area: 'home', view: 'home', icon: 'house', label: 'Hôm nay', title: 'Trang chủ',
      desc: 'Hôm nay cần làm: bản tin, trạng thái từng miền và Inbox gom từ mọi module theo quyền của bạn.', scope: [] },
    { id: 'kpi', area: 'home', view: 'kpi', icon: 'chart-line', label: 'KPI 12 tháng', title: 'Trang chủ — KPI 12 tháng',
      desc: 'Xu hướng 12 tháng: độ phủ backup / owner / Sophos, thiết bị đủ 3 mảnh, phát hiện đối soát, MTTA / MTTR, % hệ thống đạt SLA, tiền có thể thu hồi.', scope: ['owner'] },
    { id: 'agenda', area: 'home', view: 'agenda', icon: 'calendar-clock', label: 'Lịch hạn', title: 'Lịch hạn',
      desc: 'Mọi mốc có ngày: Opex hết hạn, đợt thanh toán, license hết hạn, báo giá hết hiệu lực.', scope: [] },
    { id: 'owner-review', view: 'ownerreview', icon: 'clipboard-check', label: 'Rà soát của tôi', title: 'Rà soát owner',
      desc: 'Xác nhận VM của bạn trong kỳ rà soát: còn dùng, thu hồi, giảm cấu hình, chuyển owner.', scope: [] },
    { id: 'entity', area: ['inventory', 'capacity', 'dcim'], view: 'entity', icon: 'box', label: 'Thẻ đối tượng', title: 'Thẻ đối tượng',
      desc: '', scope: [] },
    { id: 'spend-payments', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'payments', icon: 'banknote', label: 'Đợt thanh toán', title: 'Đợt thanh toán',
      desc: 'Mọi đợt thanh toán của mọi hợp đồng, sớm nhất trước, kèm tình trạng hồ sơ.', scope: [] },
    { id: 'executive', area: 'capacity', view: 'executive', icon: 'briefcase', label: 'Điều hành', title: 'Tổng quan điều hành',
      desc: 'Tình trạng capacity, rủi ro, đề xuất và nội dung cần phê duyệt theo System Owner của từng cluster.', scope: ['vcenter', 'owner'] },
    { id: 'dashboard', area: 'capacity', view: 'dashboard', icon: 'layout-dashboard', label: 'Capacity', title: 'Capacity',
      desc: 'Tổng / đã dùng / còn dư CPU, RAM, Storage và tỷ lệ overcommit theo cluster, host, datastore.', scope: ['vcenter', 'cluster', 'host', 'footprint', 'owner'] },
    { id: 'compliance', area: 'capacity', view: 'compliance', icon: 'shield-alert', label: 'Phát hiện', title: 'Capacity — phát hiện theo ngưỡng',
      desc: 'Phát hiện theo ngưỡng đã cấu hình: host CPU/RAM, overcommit cluster, VM idle, tắt lâu, over-provision.', scope: ['vcenter', 'cluster', 'host', 'footprint', 'owner'] },
    { id: 'infra-ds', area: 'capacity', view: 'infra', sub: 'datastores', icon: 'hard-drive', label: 'Datastore', title: 'Sức khoẻ hạ tầng — datastore',
      desc: 'Dung lượng datastore, cấp phát thin và dự báo ngày đầy theo xu hướng 30 ngày.', scope: ['vcenter'] },
    { id: 'infra-snap', area: 'capacity', view: 'infra', sub: 'snapshots', icon: 'camera', label: 'Snapshot VM', title: 'Sức khoẻ hạ tầng — snapshot VM',
      desc: 'VM đang có snapshot: tuổi, số lượng, dung lượng — snapshot tồn lâu làm đầy datastore và chậm I/O.', scope: ['vcenter', 'owner'] },
    { id: 'infra-alarm', area: 'capacity', view: 'infra', sub: 'alarms', icon: 'triangle-alert', label: 'Alarm vCenter', title: 'Sức khoẻ hạ tầng — alarm vCenter',
      desc: 'Alarm đỏ / vàng đang kích hoạt trên vCenter.', scope: ['vcenter', 'owner'] },
    { id: 'infra-storage', area: 'capacity', view: 'infra', sub: 'storage', icon: 'database', label: 'Mảng lưu trữ', title: 'Sức khoẻ hạ tầng — mảng lưu trữ',
      desc: 'Mảng Pure FlashArray / NetApp ONTAP: dung lượng, hiệu năng, linh kiện, alert; volume ↔ datastore ↔ VM.', scope: [] },
    { id: 'infra-path', area: 'capacity', view: 'storagepath', icon: 'git-branch', label: 'Đường đi storage', title: 'Sức khoẻ hạ tầng — đường đi storage',
      desc: 'VM nào chậm vì disk, chậm ở đoạn nào từ host tới mảng, hệ thống nào bị ảnh hưởng.', scope: ['vcenter', 'owner'] },
    { id: 'infra-health', area: 'capacity', view: 'infra', sub: 'hosts', icon: 'heart-pulse', label: 'Cảm biến host', title: 'Sức khoẻ hạ tầng — cảm biến host',
      desc: 'Cảm biến phần cứng host (nguồn, quạt, nhiệt độ, bộ nhớ) và trạng thái kết nối.', scope: ['vcenter'] },
    { id: 'infra-guest', area: 'capacity', view: 'infra', sub: 'guest', icon: 'hard-drive', label: 'Ổ đĩa trong HĐH', title: 'Sức khoẻ hạ tầng — ổ đĩa trong HĐH',
      desc: 'Phân vùng bên trong hệ điều hành của VM sắp đầy, theo số đo Zabbix.', scope: ['vcenter', 'owner'] },
    { id: 'infra-config', area: 'security', view: 'configaudit', icon: 'list-checks', label: 'Lệch cấu hình', title: 'Bảo mật & tuân thủ — lệch cấu hình',
      desc: 'Baseline ESXi / cluster / VM: SSH, ESXi Shell, lockdown, NTP, syslog, HA / DRS, build trong cluster, VMware Tools, phiên bản phần cứng VM, ISO gắn.', scope: [] },
    { id: 'bk-dr', area: 'backup', feature: 'backup', view: 'dr', icon: 'life-buoy', label: 'Khôi phục & DR', title: 'Backup — khôi phục & DR',
      desc: 'RPO theo mức quan trọng hệ thống, bản backup khôi phục được và bản immutable (WORM), sổ diễn tập khôi phục, sức khoẻ và backup VCSA.', scope: [] },
    { id: 'cap-contention', area: 'capacity', view: 'contention', icon: 'gauge-circle', label: 'Hiệu suất VM', title: 'Capacity — hiệu suất VM',
      desc: 'VM nào đang chậm và vì sao, VM nào thiếu hoặc thừa vCPU / RAM; CPU ready, co-stop, balloon, swap, độ trễ disk 15 phút gần nhất mỗi lần đồng bộ.', scope: ['vcenter', 'cluster', 'host'] },
    { id: 'infra-lifecycle', area: 'security', view: 'lifecycle', icon: 'shield-half', label: 'Vòng đời & bản vá', title: 'Bảo mật & tuân thủ — vòng đời & bản vá',
      desc: 'ESXi / vCenter hết hỗ trợ (EoGS), bản tin bảo mật VMSA chưa vá theo build, chứng chỉ TLS của mọi nguồn sắp hết hạn.', scope: [] },
    { id: 'ops-rollout', area: 'change', view: 'rollout', icon: 'calendar-cog', label: 'Kế hoạch nâng cấp', title: 'Sự cố & thay đổi — kế hoạch nâng cấp theo đợt',
      desc: 'Host cần vá ESXi hoặc nâng firmware Dell xếp thành các đợt theo cluster (báo đợt thiếu sức chứa), gán đêm bảo trì, các bước thực hiện và tiến độ tự cập nhật. ICO chỉ lập lịch và theo dõi.', scope: [] },
    { id: 'security-access', area: 'audit', view: 'vcaccess', icon: 'key-round', label: 'Quyền quản trị vCenter', title: 'Bảo mật & tuân thủ — quyền quản trị vCenter',
      desc: 'Ai có quyền quản trị trên từng vCenter (role, phạm vi, lan xuống), tài khoản ICO có thừa quyền không, xác nhận định kỳ từng quyền (admin).', scope: [] },
    { id: 'iso-overview', area: 'iso', view: 'iso', sub: 'overview', icon: 'clipboard-check', label: 'Việc cần làm ISO 27001', title: 'ISO 27001 — việc cần làm',
      desc: 'Việc quá hạn và sắp đến hạn của người vận hành, biện pháp Phụ lục A còn thiếu gì, mỗi dòng có nút mở đúng chỗ làm.', scope: [] },
    { id: 'iso-controls', area: 'audit', view: 'iso', sub: 'controls', icon: 'list-checks', label: 'Biện pháp', title: 'ISO 27001 — biện pháp',
      desc: 'Từng biện pháp: số liệu đưa vào gói bằng chứng, chỗ còn thiếu, giới hạn, phần phải làm ngoài ICO.', scope: [] },
    { id: 'iso-documents', area: 'iso', view: 'iso', sub: 'documents', icon: 'files', label: 'Tài liệu', title: 'ISO 27001 — tài liệu',
      desc: 'Quy trình, hướng dẫn, biểu mẫu, biên bản: mã, phiên bản, người duyệt, ngày rà soát lại và link tới bản gốc trên SharePoint.', scope: [] },
    { id: 'iso-schedule', area: 'iso', view: 'iso', sub: 'schedule', icon: 'calendar-check', label: 'Lịch định kỳ', title: 'ISO 27001 — lịch định kỳ',
      desc: 'Việc phải làm lại theo chu kỳ: lần gần nhất, hạn kế tiếp, bằng chứng. Việc ICO có số liệu thì tự tính ngày, việc còn lại người làm ghi.', scope: [] },
    { id: 'iso-actions', area: 'iso', view: 'iso', sub: 'actions', icon: 'wrench', label: 'Khắc phục', title: 'ISO 27001 — khắc phục',
      desc: 'Điểm không phù hợp: nguyên nhân gốc, cách ngăn lặp lại, hạn xử lý. Người khắc phục tự kiểm tra được, ICO ghi rõ là chưa có người kiểm tra độc lập.', scope: [] },
    { id: 'infra-endpoint', area: 'security', view: 'endpoint', icon: 'shield-check', label: 'Bảo vệ endpoint', title: 'Bảo mật & tuân thủ — bảo vệ endpoint',
      desc: 'Sophos Central: VM máy chủ có / thiếu agent, sức khoẻ agent, chống gỡ agent, cảnh báo mã độc 30 ngày.', scope: ['owner'] },
    { id: 'ops-conform', area: 'security', view: 'conform', icon: 'shield-check', label: 'Agent tiêu chuẩn', title: 'Bảo mật & tuân thủ — agent tiêu chuẩn',
      desc: 'VM đã cài đủ agent tiêu chuẩn (HSOC, Sophos, Patch Manager, SDP) hay còn thiếu, kèm miễn trừ có thời hạn.', scope: ['owner'] },
    { id: 'conform-ransomware', area: { all: ['security', 'backup'] }, view: 'ransomware', icon: 'shield-alert', label: 'Sẵn sàng ransomware', title: 'Bảo mật & tuân thủ — sẵn sàng ransomware',
      desc: 'Điểm theo hệ thống: backup bất biến, RPO, diễn tập khôi phục, Sophos, agent vá, SSH / Shell trên host; VM và host chưa đạt kèm IP.', scope: ['owner'] },
    { id: 'hardware', area: 'dcim', view: 'hardware', icon: 'server-cog', label: 'Máy chủ', title: 'Trung tâm dữ liệu — máy chủ',
      desc: 'Máy chủ Dell trong OpenManage Enterprise: trạng thái, linh kiện, ổ đĩa dự báo hỏng, firmware so baseline, bảo hành Dell ↔ Opex.', scope: ['owner'] },
    { id: 'incidents', area: 'incidents', view: 'incidents', icon: 'siren', label: 'Sự cố', title: 'Sự cố',
      desc: 'Sự cố mở / đóng theo sự kiện của datastore, snapshot, alarm, host, storage, phần cứng, capacity, backup; MTTA / MTTR theo tháng.', scope: ['owner'] },
    { id: 'prechange', area: 'change', view: 'prechange', icon: 'list-checks', label: 'Kiểm tra trước thay đổi', title: 'Sự cố & thay đổi — kiểm tra trước thay đổi',
      desc: 'Trước khi bảo trì host, cluster hoặc datastore: VM và owner bị ảnh hưởng, sức chứa còn lại, backup trong RPO, sự cố đang mở, nháp email thông báo.', scope: [] },
    { id: 'maintenance', area: 'change', view: 'maintenance', icon: 'wrench', label: 'Cửa sổ bảo trì', title: 'Sự cố & thay đổi — cửa sổ bảo trì',
      desc: 'Khai thời gian bảo trì có kế hoạch: cảnh báo của đối tượng trong phạm vi được giữ, thời gian đó không tính vào SLA.', scope: [] },
    { id: 'sla', area: 'change', view: 'sla', icon: 'timer', label: 'SLA hệ thống', title: 'Sự cố & thay đổi — SLA hệ thống',
      desc: 'Độ khả dụng từng hệ thống theo tháng từ sự cố VƯỢT NGƯỠNG trên VM và hạ tầng bên dưới, trừ cửa sổ bảo trì, so với mục tiêu theo mức quan trọng.', scope: ['owner'] },
    { id: 'changes', area: 'change', view: 'changes', icon: 'history', label: 'Nhật ký thay đổi', title: 'Nhật ký thay đổi',
      desc: 'Ai đổi gì, khi nào trên vCenter: tạo / xoá / đổi cấu hình / di chuyển VM, bật tắt, bảo trì host, HA; kèm thay đổi chỉ thấy qua so sánh snapshot.', scope: ['owner'] },
    { id: 'itsm-annual', area: 'demand', view: 'itsm', sub: 'annual', icon: 'calendar-check', label: 'Tổng kết năm', title: 'Nhu cầu hạ tầng — tổng kết năm',
      desc: 'Yêu cầu VM của năm theo quý / dự án / phòng ban / môi trường, thời gian xử lý, xin → cấp → dùng thật sau 90 / 180 ngày.', scope: [] },
    { id: 'itsm-plan', area: 'demand', view: 'itsm', sub: 'plan', icon: 'calendar-plus', label: 'Nhu cầu năm sau', title: 'Nhu cầu hạ tầng — nhu cầu năm sau',
      desc: 'Tăng tự nhiên + nhu cầu đã biết − thu hồi → số host cần thêm theo host chuẩn (N+1); đưa vào Kế hoạch ngân sách.', scope: [] },
    { id: 'itsm-provision', area: 'demand', view: 'itsm', sub: 'provision', icon: 'list-checks', label: 'Đối soát cấp mới', title: 'Nhu cầu hạ tầng — đối soát cấp mới (VM)',
      desc: 'Phiếu cấp VM đã đóng so với VM thực tế: cấu hình, IP, subnet, HĐH, backup, giám sát, hệ thống; chấm lúc bàn giao.', scope: ['owner'] },
    { id: 'itsm-requests', area: 'demand', view: 'itsm', sub: 'requests', icon: 'inbox', label: 'Yêu cầu ServiceDesk', title: 'Nhu cầu hạ tầng — yêu cầu ServiceDesk',
      desc: 'Yêu cầu cấp / tăng tài nguyên VM đọc từ ServiceDesk Plus: bảng tài nguyên đọc tự động, hàng chờ duyệt, nhãn bảng.', scope: [] },
    { id: 'history', area: 'capacity', view: 'history', icon: 'trending-up', label: 'Xu hướng & biến động', title: 'Xu hướng & biến động',
      desc: 'Biến động CPU/RAM so với ngưỡng overcommit giữa các snapshot và danh sách VM thêm / bớt / đổi cấu hình.', scope: ['vcenter', 'cluster', 'host'] },
    { id: 'inventory', area: 'inventory', view: 'inventory', icon: 'server', label: 'Host & VM', title: 'Kiểm kê — host & VM',
      desc: 'Danh sách ESXi host và VM đã đồng bộ hoặc import, kèm mức sử dụng; xuất Excel theo bộ lọc.', scope: ['vcenter', 'cluster', 'host', 'footprint', 'owner'] },
    { id: 'assets-summary', area: ['inventory', 'license'], view: 'assetsummary', icon: 'clipboard-list', label: 'Tổng hợp tài sản', title: 'Kiểm kê — tổng hợp tài sản & license',
      desc: 'Toàn tổ chức: máy chủ vật lý, host, VM theo HĐH, độ phủ Sophos, phần mềm có license và nhu cầu license VMware / Windows / Sophos / SQL Server.', scope: [] },
    { id: 'systems', area: 'owners', view: 'owners', sub: 'systems', icon: 'users', label: 'Hệ thống & Owner', title: 'Hệ thống & Owner',
      desc: 'Hệ thống nghiệp vụ, owner (Team Lead) và VM thuộc từng hệ thống; nhập / xuất Excel.', scope: [] },
    { id: 'systems-reclaim', area: 'owners', view: 'reclaim', icon: 'recycle', label: 'Dọn rác hệ thống', title: 'Hệ thống & Owner — dọn rác hệ thống',
      desc: 'VM tắt lâu, VM không dùng, vCPU / RAM thừa, snapshot cũ, datastore không còn VM — mỗi đề xuất có tiền tiết kiệm mỗi tháng theo đơn giá showback và owner để xác nhận.', scope: [] },
    { id: 'systems-showback', area: 'owners', view: 'showback', icon: 'receipt', label: 'Chi phí theo hệ thống', title: 'Hệ thống & Owner — chi phí theo hệ thống',
      desc: 'Chi phí hạ tầng mỗi tháng theo hệ thống / phòng ban / cluster theo đơn giá nội bộ năm tài chính (showback, không thu tiền).', scope: [] },
    { id: 'systems-unowned', area: 'owners', view: 'owners', sub: 'unowned', icon: 'user-x', label: 'VM chưa có owner', title: 'VM chưa có owner',
      desc: 'VM trong sổ CI chưa thuộc hệ thống nào và tỷ lệ phủ owner.', scope: [] },
    { id: 'assets-xcheck', area: 'inventory', view: 'xcheck', icon: 'git-compare-arrows', label: 'Đối soát dữ liệu', title: 'Kiểm kê — đối soát dữ liệu',
      desc: 'Thiết bị × nguồn (vCenter, Dell OME, storage, sổ thiết bị DC, Opex) và các chỗ lệch serial / IP / tài sản, có mã đối soát.', scope: [] },
    { id: 'assets-ip', area: 'inventory', view: 'iplookup', icon: 'network', label: 'Tra IP', title: 'Kiểm kê — tra IP',
      desc: 'Ai đang giữ một IP hoặc một dải mạng, từ khi nào, trước đó là máy nào.', scope: [] },
    { id: 'dcim-overview', area: 'dcim', view: 'dcim', icon: 'building-2', label: 'Trung tâm dữ liệu', title: 'Trung tâm dữ liệu — tổng quan',
      desc: 'Một trang cho thiết bị vật lý: chỗ trống, điện, nhiệt, thiết bị cũ, bảo hành, lỗi phần cứng và việc cần làm.', scope: [] },
    { id: 'dcim-suggest', area: 'dcim', min: 'edit', view: 'dcimsuggest', icon: 'clipboard-check', label: 'Đề xuất', title: 'Trung tâm dữ liệu — đề xuất điền dữ liệu',
      desc: 'Ô của sổ thiết bị mà ICO suy ra được (loại, NCC, serial, model, hãng, ngày) từ Opex, Zabbix, Dell OME: duyệt hàng loạt, bỏ qua, hoàn tác (admin).', scope: [] },
    { id: 'dcim-linkage', area: 'dcim', view: 'dcimlinkage', icon: 'link', label: 'Liên thông', title: 'Trung tâm dữ liệu — liên thông dữ liệu',
      desc: 'Thiết bị nào còn thiếu vị trí tủ, OME, vCenter / storage, IP, bảo hành hay hệ thống — kèm gợi ý sửa.', scope: [] },
    { id: 'dcim-partners', area: 'dcim', view: 'dcimpartners', icon: 'handshake', label: 'Đối tác', title: 'Trung tâm dữ liệu — thiết bị đối tác',
      desc: 'Thiết bị của bên thứ ba đặt trong tủ HSC: vị trí, công suất, mở tủ để sửa.', scope: [] },
    { id: 'dcim-holds', area: 'dcim', view: 'dcimholds', icon: 'bookmark', label: 'Giữ chỗ', title: 'Trung tâm dữ liệu — giữ chỗ',
      desc: 'Mọi chỗ giữ U / điện trên các tủ: hạn, trạng thái, mở tủ để sửa.', scope: [] },
    { id: 'dc-assets', area: 'dcim', view: 'dcassets', icon: 'warehouse', label: 'Thiết bị', title: 'Trung tâm dữ liệu — thiết bị',
      desc: 'Danh sách thiết bị nhập từ Excel: tuổi theo chính sách 5 năm, bảo hành phần cứng và license / firmware ghép theo số serial với Opex.', scope: [] },
    { id: 'assets-racks', area: 'dcim', view: 'racks', icon: 'server-cog', label: 'Sơ đồ & tủ', title: 'Trung tâm dữ liệu — sơ đồ & tủ',
      desc: 'U đã dùng, khối U trống và công suất của từng rack; tìm rack còn chỗ cho một máy mới.', scope: [] },
    { id: 'lic-hardware', area: ['inventory', 'license'], view: 'licensing', sub: 'hardware', icon: 'cpu', label: 'Thông số host', title: 'License — thông số host',
      desc: 'Model, phiên bản hypervisor (ESXi, Proxmox VE, AHV), socket, physical core, logical thread, RAM và số VM của từng host.', scope: ['vcenter'] },
    { id: 'lic-os', area: ['inventory', 'license'], view: 'licensing', sub: 'os', icon: 'app-window', label: 'HĐH guest', title: 'License — HĐH guest',
      desc: 'Phân loại guest OS (Windows Server, Linux, khác) làm cơ sở tính license Windows Server.', scope: ['vcenter'] },
    { id: 'whatif', area: 'simulate', feature: 'whatif', view: 'whatif', icon: 'git-branch', label: 'Mô phỏng capacity', title: 'Mô phỏng capacity',
      desc: 'Mô phỏng thêm / nâng cấp host, thêm / resize VM, decommission VM idle và kịch bản mẫu.', scope: ['vcenter'] },
    { id: 'outage', area: 'simulate', view: 'outage', icon: 'flame', label: 'Mô phỏng sự cố', title: 'Mô phỏng sự cố',
      desc: 'Nếu site, cluster, host, datastore hay mảng storage ngừng: VM nào dừng, bao lâu chạy lại, hệ thống nào vượt RTO, chi phí và kịch bản phục hồi.', scope: ['owner'] },
    { id: 'sizing', area: 'simulate', feature: 'sizing', view: 'sizing', icon: 'calculator', label: 'Sizing máy chủ', title: 'Quy hoạch capacity — sizing máy chủ',
      desc: 'Từ danh sách VM của dự án mới tính số host vật lý cần mua theo từng cấu hình ứng viên.', scope: ['vcenter'] },
    { id: 'planning', area: 'simulate', feature: 'planning', view: 'planning', icon: 'chart-spline', label: 'Dự phóng tăng trưởng', title: 'Dự phóng tăng trưởng',
      desc: 'Dự phóng tăng trưởng CPU/RAM và thời điểm cần bổ sung node máy chủ cho từng cluster.', scope: ['vcenter', 'owner'] },
    { id: 'lic-assess', area: 'license', feature: 'license', view: 'licensing', sub: 'assess', icon: 'badge-check', label: 'Đánh giá & quyền sử dụng', title: 'License — đánh giá & quyền sử dụng',
      desc: 'Nhu cầu license VMware per-core và Windows Server theo cluster, so với entitlement và rule đang áp dụng.', scope: ['vcenter'] },
    { id: 'lic-whatif', area: 'license', feature: 'license', view: 'licensing', sub: 'whatif', icon: 'sliders-horizontal', label: 'Mô phỏng license', title: 'Mô phỏng license',
      desc: 'Ảnh hưởng license khi thêm / giảm / nâng cấp host, thêm VM hoặc chuyển workload.', scope: ['vcenter'] },
    { id: 'lic-snapshots', area: 'license', feature: 'license', view: 'licensing', sub: 'snapshots', icon: 'bookmark', label: 'Ảnh chụp đánh giá', title: 'License — ảnh chụp đánh giá',
      desc: 'Lưu kết quả đánh giá tại một thời điểm để đối chiếu, tái lập hoặc xuất PDF.', scope: ['vcenter'] },
    { id: 'bk-overview', area: 'backup', feature: 'backup', view: 'backup', sub: 'overview', icon: 'database-backup', label: 'Tổng quan backup', title: 'Tổng quan backup',
      desc: 'Tỷ lệ backup thành công, RPO, nguyên nhân lỗi và phát hiện từ hệ thống backup (tài khoản chỉ đọc).', scope: ['owner'] },
    { id: 'bk-clients', area: 'backup', feature: 'backup', view: 'backup', sub: 'clients', icon: 'monitor-check', label: 'Client & RPO', title: 'Client & RPO',
      desc: 'Lần backup thành công gần nhất, lỗi liên tiếp và đánh giá RPO của từng client.', scope: ['owner'] },
    { id: 'bk-jobs', area: 'backup', feature: 'backup', view: 'backup', sub: 'jobs', icon: 'list-checks', label: 'Job backup', title: 'Job backup',
      desc: 'Danh sách job theo kết quả, loại job, client, policy và mã lỗi backup.', scope: [] },
    { id: 'bk-diagnose', area: 'backup', feature: 'backup', view: 'backup', sub: 'diagnose', icon: 'siren', label: 'Chẩn đoán lỗi', title: 'Backup — chẩn đoán lỗi trong ngày',
      desc: 'Vì sao nhiều job backup lỗi trong ngày: cụm lỗi vượt mức nền, bằng chứng disk pool / try-log có giờ đo, việc cần làm.', scope: ['owner'] },
    { id: 'bk-appliance', area: 'backup', feature: 'backup', view: 'backup', sub: 'appliance', icon: 'hard-drive', label: 'Flex Appliance', title: 'Backup — Flex Appliance',
      desc: 'Phần cứng, dung lượng và nhận định của từng Flex Appliance: linh kiện lỗi, cấp phát so với dung lượng vật lý, disk pool NetBackup cùng domain.', scope: ['owner'] },
    { id: 'bk-schedule', area: 'backup', feature: 'backup', view: 'backup', sub: 'schedule', icon: 'calendar-check', label: 'Tuân thủ lịch', title: 'Backup — tuân thủ lịch',
      desc: 'Đối chiếu từng đêm backup với lịch (đọc từ schedule của policy backup hoặc khai báo / import Excel): đạt, trễ, sai loại, lỗi, thiếu.', scope: [] },
    { id: 'bk-coverage', area: 'backup', feature: 'backup', view: 'backup', sub: 'coverage', icon: 'shield-check', label: 'Độ phủ VM', title: 'Backup — độ phủ VM',
      desc: 'Đối chiếu VM trong vCenter với client backup: VM chưa có backup hoặc backup lỗi.', scope: ['owner'] },
    { id: 'bk-storage', area: 'backup', feature: 'backup', view: 'backup', sub: 'storage', icon: 'hard-drive', label: 'Lưu trữ backup', title: 'Backup — lưu trữ backup (disk pool & policy)',
      desc: 'Dung lượng disk pool, xu hướng và số ngày tới ngưỡng dừng ghi; tình trạng từng policy.', scope: [] },
    { id: 'bk-whatif', area: 'backup', feature: 'backup', view: 'backup', sub: 'whatif', icon: 'sliders-horizontal', label: 'Giả định', title: 'Backup — giả định chuyển policy ra NAS',
      desc: 'Nhập policy, disk pool, dung lượng NAS, tỷ lệ dedup, ngày bắt đầu và tăng trưởng để xem kho backup chính giảm bao nhiêu và NAS cần bao nhiêu.', scope: [] },
    { id: 'bk-size', area: 'backup', feature: 'backup', view: 'backup', sub: 'size', icon: 'chart-bar-big', label: 'Dung lượng', title: 'Dung lượng backup theo máy chủ',
      desc: 'Top máy chủ có dung lượng lớn nhất (bản Full gần nhất) và backup nhiều dữ liệu nhất trong kỳ; sắp xếp theo từng cột.', scope: [] },
    { id: 'bk-config', admin: true, feature: 'backup', view: 'backup', sub: 'config', icon: 'sliders-horizontal', label: 'Ngưỡng backup', title: 'Cài đặt — nguồn & ngưỡng backup',
      desc: 'Trạng thái kết nối máy chủ backup, hướng dẫn tài khoản chỉ đọc và ngưỡng giám sát backup.', scope: [] },
    { id: 'spend-overview', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'overview', icon: 'landmark', label: 'Tổng quan ngân sách', title: 'Tổng quan ngân sách',
      desc: 'Tổng hợp Opex và Capex theo năm tài chính, loại, nhà cung cấp; hết hạn theo quý; xuất PDF / Excel theo bộ lọc.', scope: [] },
    { id: 'spend-opex', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'opex', icon: 'wallet', label: 'Opex', title: 'Chi phí vận hành (Opex)',
      desc: 'Bảo hành, license, bảo trì, dịch vụ thuê ngoài theo năm tài chính; hạn hết hiệu lực và nhắc gia hạn.', scope: [] },
    { id: 'spend-capex', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'capex', icon: 'package-plus', label: 'Capex', title: 'Dự án đầu tư (Capex)',
      desc: 'Dự án mua mới gồm nhiều hạng mục; tự sinh Opex gia hạn bảo hành / license dự kiến cho các năm sau.', scope: [] },
    { id: 'spend-item', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'item', icon: 'wallet', label: 'Hồ sơ khoản chi', title: 'Hồ sơ khoản chi',
      desc: 'Cả chuỗi của một khoản chi: dòng ngân sách, tờ trình, báo giá, hợp đồng, đợt thanh toán và hồ sơ chứng từ — trạng thái từng khối và bước tiếp theo.', scope: [] },
    { id: 'spend-plan', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'plan', icon: 'piggy-bank', label: 'Ngân sách năm sau', title: 'Ngân sách năm sau',
      desc: 'Gợi ý từ Opex sắp gia hạn, Opex đã ghi nhận và Capex của năm sau; thêm đề xuất, ưu tiên, trần ngân sách, duyệt và theo dõi thực hiện.', scope: [] },
    { id: 'spend-contracts', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'contracts', icon: 'scroll-text', label: 'Hợp đồng', title: 'Hợp đồng',
      desc: 'Hợp đồng gắn Opex / Capex, version theo từng bên chỉnh sửa, so sánh, chốt Final, bản ký và lịch xoá version cũ.', scope: [] },
    { id: 'spend-vendors', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'vendors', icon: 'building-2', label: 'Nhà cung cấp', title: 'Nhà cung cấp',
      desc: 'Hồ sơ nhà cung cấp: tên viết tắt dùng thống nhất trong tài liệu, tên gọi khác, liên hệ, lịch sử báo giá / hợp đồng / chi phí.', scope: [] },
    { id: 'bom', area: 'simulate', feature: 'bom', view: 'bom', icon: 'list-tree', label: 'Chuẩn hoá BOM', title: 'Chuẩn hoá BOM',
      desc: 'Tải BOM thô (Dell Solutions Configurator, Cisco CCW, HPE, Excel thường) → xuất Excel chuyên nghiệp theo đầu mục, có tóm tắt cấu hình và giá.', scope: [] },
    { id: 'sol-quotes', feature: 'bom', spendRole: 'viewer', view: 'solquotes', icon: 'file-badge', label: 'Báo giá hãng', title: 'Báo giá hãng',
      desc: 'Quote của hãng (Dell, Cisco, HPE…) lưu ở dạng chuẩn: cấu hình, giá list / % giảm / net, loại chi phí — đầu vào phương án giải pháp và TCO.', scope: [] },
    { id: 'sol-cases', feature: 'bom', spendRole: 'viewer', view: 'solcases', icon: 'git-compare', label: 'Phương án giải pháp', title: 'Phương án giải pháp',
      desc: 'Nhu cầu VM + phương án A / B / C gắn báo giá hãng: đủ / thiếu host, N+x, năm phải mở rộng theo engine sizing.', scope: [] },
    { id: 'spend-quotes', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'quotes', icon: 'scale', label: 'So sánh báo giá', title: 'So sánh báo giá',
      desc: 'Gói nhiều báo giá: đọc file Excel / Word / PDF scan, kiểm tra công thức tiền, so sánh từng hạng mục, phiếu đánh giá NCC, chọn NCC.', scope: [] },
    { id: 'spend-quote-layouts', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'quote-layouts', icon: 'scan-search', label: 'Mẫu báo giá đã học', title: 'Mẫu báo giá đã học',
      desc: 'Engine đọc báo giá ghi nhớ cách hiểu bảng của từng nhà cung cấp mỗi lần báo giá được kiểm tra; tỷ lệ báo giá tự khớp không phải sửa tay.', scope: [] },
    { id: 'spend-renovations', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'renovations', icon: 'building', label: 'Quản lý dự án', title: 'Quản lý dự án — IT và cải tạo văn phòng',
      desc: 'Dự án IT (quy mô tự đặt, tiền từ Capex hoặc nhập tay, so với dự án tương đồng) và cải tạo văn phòng theo tầng với 3 khối Cabling / Network / VC.', scope: [] },
    { id: 'spend-docs', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'docs', icon: 'files', label: 'Hồ sơ chứng từ', title: 'Hồ sơ chứng từ',
      desc: 'Tải file scan PDF tổng, xem từng trang, tách thành tài liệu theo loại (đề nghị thanh toán, hợp đồng, hoá đơn, bảo hành, CO / CQ…) và gắn vào dự án, hợp đồng, đợt thanh toán, Capex.', scope: [] },
    { id: 'spend-proposals', feature: 'spend', spendRole: 'viewer', view: 'spend', sub: 'proposals', icon: 'file-pen', label: 'Tờ trình', title: 'Tờ trình',
      desc: 'Soạn tờ trình Mẫu A (trình TGĐ) / Mẫu B (trình Ban Mua sắm) từ mẫu .docx của công ty, AI viết nội dung theo dữ liệu Opex / Capex.', scope: [] },
    { id: 'report-archive', view: 'archive', icon: 'archive', label: 'Kho báo cáo', title: 'Kho báo cáo',
      desc: 'Bản PDF đã xuất và lưu lại (tick “Lưu vào kho” ở Trung tâm báo cáo): ai xuất, lúc nào, với tham số nào.', scope: [] },
    { id: 'reports', view: 'reports', icon: 'file-text', label: 'Trung tâm báo cáo', title: 'Trung tâm báo cáo',
      desc: 'Mọi báo cáo PDF và dữ liệu Excel / CSV, nhóm theo chức năng: Capacity, Sức khoẻ & cấu hình hạ tầng, Hệ thống & Owner, Quy hoạch, License & kiểm kê, Backup & DR, Tài chính, Bằng chứng ISO 27001.', scope: ['vcenter', 'owner'] },
    { id: 'settings', admin: true, view: 'settings', sub: 'criteria', icon: 'settings', label: 'Cài đặt', title: 'Cài đặt — tiêu chí & ngưỡng',
      desc: 'Tiêu chí và ngưỡng đánh giá capacity / compliance, dùng chung cho màn hình, báo cáo PDF và quy hoạch.', scope: [] },
    { id: 'set-sources', admin: true, view: 'settings', sub: 'sources', icon: 'plug', label: 'Nguồn dữ liệu', title: 'Cài đặt — nguồn dữ liệu',
      desc: 'Trạng thái đồng bộ và khai kết nối của mọi nguồn: ảo hoá, backup, storage, phần cứng, IPAM, ServiceDesk, agent, Zabbix (admin); nhập tay CSV / JSON.', scope: [] },
    { id: 'set-features', admin: true, view: 'settings', sub: 'features', icon: 'toggle-right', label: 'Tính năng', title: 'Cài đặt — tính năng',
      desc: 'Bật / tắt module cho mọi người dùng.', scope: [] },
    { id: 'set-spend', view: 'settings', sub: 'spend', icon: 'bell-ring', label: 'Chi phí & nhắc hạn', title: 'Cài đặt — chi phí & nhắc hạn',
      desc: 'Năm tài chính, loại chi phí, mốc nhắc, kênh gửi (email, Discord, Teams, Slack, Telegram), mẫu tờ trình và AI soạn tờ trình.', scope: [], spendRole: 'viewer', feature: 'spend' },
    { id: 'set-alerts', admin: true, view: 'settings', sub: 'alerts', icon: 'bell', label: 'Cảnh báo', title: 'Cài đặt — cảnh báo vận hành',
      desc: 'Nguồn nào gửi cảnh báo, từ mức nào, tới kênh nào (email, Discord, Teams, Slack, Telegram); giờ im lặng (admin).', scope: [] },
    { id: 'set-xcheck', admin: true, view: 'settings', sub: 'xcheck', icon: 'git-compare', label: 'Đối soát & mô phỏng', title: 'Cài đặt — đối soát & mô phỏng sự cố',
      desc: 'Bật / tắt quy tắc đối soát và ngưỡng ngày; site, site dự phòng và storage unit cho mô phỏng sự cố (admin).', scope: [] },
    { id: 'set-ai', admin: true, view: 'settings', sub: 'ai', icon: 'bot', label: 'AI & MCP', title: 'Cài đặt — AI & MCP',
      desc: 'MCP server chỉ đọc cho AI phân tích log / hiệu suất của app (admin).', scope: [] },
    { id: 'set-users', admin: true, view: 'settings', sub: 'users', icon: 'users', label: 'Người dùng & quyền', title: 'Cài đặt — người dùng & quyền',
      desc: 'Tài khoản, cách đăng nhập, passkey và vai trò từng module (admin).', scope: [] },
    { id: 'set-owners', area: 'owners', min: 'edit', view: 'settings', sub: 'owners', icon: 'user-cog', label: 'Gán owner tự động', title: 'Cài đặt — gán owner tự động',
      desc: 'Thuộc tính vCenter và quy tắc (thư mục, resource pool, cluster, tên VM) gán VM vào hệ thống; đề xuất cần duyệt.', scope: [] },
    { id: 'set-reviews', area: 'owners', min: 'edit', view: 'settings', sub: 'reviews', icon: 'clipboard-check', label: 'Rà soát owner', title: 'Cài đặt — rà soát owner',
      desc: 'Kỳ rà soát 6 tháng: mỗi owner nhận một email tổng hợp VM của mình kèm tín hiệu dọn dẹp; xem trước khi gửi.', scope: [] },
    { id: 'set-retention', admin: true, view: 'settings', sub: 'retention', icon: 'database', label: 'Lưu trữ dữ liệu', title: 'Cài đặt — lưu trữ dữ liệu',
      desc: 'Giữ từng loại dữ liệu bao lâu; quá hạn thì ICO tự xoá để cơ sở dữ liệu không phình (admin).', scope: [] },
    { id: 'set-backup', admin: true, view: 'settings', sub: 'cfgbackup', icon: 'database-backup', label: 'Sao lưu & khôi phục', title: 'Cài đặt — sao lưu & khôi phục cấu hình',
      desc: 'Xuất cấu hình ra file mã hoá, tải gói file đính kèm và khôi phục sang bản cài mới (admin).', scope: [] },
    { id: 'set-auth', admin: true, view: 'settings', sub: 'auth', icon: 'shield-check', label: 'Đăng nhập & bảo mật', title: 'Cài đặt — đăng nhập & bảo mật',
      desc: 'SSO Entra ID, passkey cho tài khoản cục bộ, App Proxy (admin).', scope: [] },
    { id: 'sys-api', admin: true, view: 'apilib', icon: 'link', label: 'Thư viện API', title: 'Thư viện API',
      desc: 'Mọi API của ICO theo nhóm: đường dẫn, quyền tối thiểu, tham số và hàm JS gọi tương ứng (admin).', scope: [] },
    { id: 'set-brand', admin: true, view: 'settings', sub: 'brand', icon: 'image', label: 'Thương hiệu', title: 'Cài đặt — thương hiệu',
      desc: 'Logo trang bìa báo cáo PDF và logo màn hình đăng nhập.', scope: [] },
];

/* ---------- Super-app menu (docs/design/super-app.md §2.1, regrouped 21/11/2026) ----------
   Four domains (Vận hành / Quy hoạch / Tài sản & Tuân thủ / Tài chính) + Hệ thống. Each menu entry groups
   existing pages (NAV_ITEMS ids) as in-page tabs; the hash route of a tab is `<base or key>/<slug>`
   (#/backup/jobs; `base` keeps the addresses of an entry split off another one), `parent` names the family of an entry
   ("Cài đặt": the menu label above it and the first word of its page names). Old ids (#/bk-jobs) and paths of moved tabs (PATH_ALIASES) still work. */
const MENU = [
  { label: '', icon: 'house', entries: [
    { key: 'home', label: 'Trang chủ', icon: 'house', tabs: [['home', '', 'Hôm nay'], ['executive', 'leader', 'Điều hành'], ['kpi', 'kpi', 'KPI 12 tháng'], ['agenda', 'agenda', 'Lịch hạn']] },
  ] },
  { label: 'Vận hành', icon: 'activity', entries: [
    { key: 'capacity', label: 'Capacity', icon: 'gauge', tabs: [
      ['dashboard', '', 'Tổng quan'], ['compliance', 'compliance', 'Phát hiện'], ['history', 'trends', 'Xu hướng & biến động'], ['cap-contention', 'contention', 'Hiệu suất VM']] },
    { key: 'health', label: 'Sức khoẻ hạ tầng', icon: 'activity', tabs: [
      ['infra-ds', '', 'Datastore'], ['infra-snap', 'snapshots', 'Snapshot VM'], ['infra-alarm', 'alarms', 'Alarm vCenter'], ['infra-storage', 'storage', 'Mảng lưu trữ'], ['infra-path', 'path', 'Đường đi storage'],
      ['infra-health', 'hosts', 'Cảm biến host'], ['infra-guest', 'guest-disks', 'Ổ đĩa trong HĐH']] },
    { key: 'backup', label: 'Backup', icon: 'database-backup', tabs: [
      ['bk-overview', '', 'Tổng quan'], ['bk-clients', 'clients', 'Client & RPO'], ['bk-jobs', 'jobs', 'Job backup'], ['bk-diagnose', 'diagnose', 'Chẩn đoán lỗi'], ['bk-schedule', 'schedule', 'Tuân thủ lịch'],
      ['bk-coverage', 'coverage', 'Độ phủ VM']] },
    { key: 'backupstore', label: 'Kho backup & DR', icon: 'hard-drive', base: 'backup', tabs: [
      ['bk-storage', 'storage', 'Lưu trữ backup'], ['bk-size', 'size', 'Dung lượng'], ['bk-appliance', 'appliance', 'Flex Appliance'], ['bk-whatif', 'whatif', 'Giả định'], ['bk-dr', 'dr', 'Khôi phục & DR']] },
    { key: 'incidents', label: 'Sự cố & thay đổi', icon: 'siren', tabs: [['incidents', '', 'Sự cố'], ['changes', 'changes', 'Nhật ký thay đổi'],
      ['prechange', 'prechange', 'Kiểm tra trước thay đổi'], ['maintenance', 'maintenance', 'Cửa sổ bảo trì'], ['sla', 'sla', 'SLA hệ thống'], ['ops-rollout', 'rollout', 'Kế hoạch nâng cấp']] },
  ] },
  { label: 'Quy hoạch', icon: 'git-branch', entries: [
    { key: 'simulate', label: 'Quy hoạch capacity', icon: 'git-branch', tabs: [
      ['whatif', '', 'Mô phỏng capacity'], ['planning', 'planning', 'Dự phóng tăng trưởng'], ['sizing', 'sizing', 'Sizing máy chủ'], ['outage', 'outage', 'Mô phỏng sự cố']] },
    { key: 'demand', label: 'Nhu cầu hạ tầng', icon: 'inbox', tabs: [['itsm-requests', '', 'Yêu cầu ServiceDesk'], ['itsm-annual', 'annual', 'Tổng kết năm'], ['itsm-plan', 'plan', 'Nhu cầu năm sau'], ['itsm-provision', 'provision', 'Đối soát cấp mới']] },
    { key: 'license', label: 'License', icon: 'badge-check', tabs: [
      ['lic-assess', '', 'Đánh giá & quyền sử dụng'], ['lic-whatif', 'whatif', 'Mô phỏng license'], ['lic-snapshots', 'snapshots', 'Ảnh chụp đánh giá']] },
  ] },
  { label: 'Tài sản & Tuân thủ', icon: 'server', entries: [
    { key: 'assets', label: 'Kiểm kê', icon: 'server', tabs: [
      ['inventory', '', 'Host & VM'], ['assets-summary', 'summary', 'Tổng hợp tài sản'], ['lic-hardware', 'hardware', 'Thông số host'], ['lic-os', 'os', 'HĐH guest'],
      ['assets-xcheck', 'xcheck', 'Đối soát dữ liệu'], ['assets-ip', 'ip', 'Tra IP']] },
    { key: 'dcim', label: 'Trung tâm dữ liệu', icon: 'building-2', tabs: [['dcim-overview', '', 'Tổng quan'], ['assets-racks', 'racks', 'Sơ đồ & tủ'],
      ['dc-assets', 'devices', 'Thiết bị'], ['hardware', 'servers', 'Máy chủ'], ['dcim-linkage', 'linkage', 'Liên thông'],
      ['dcim-partners', 'partners', 'Đối tác'], ['dcim-holds', 'holds', 'Giữ chỗ'], ['dcim-suggest', 'suggestions', 'Đề xuất']] },
    { key: 'owners', label: 'Hệ thống & Owner', icon: 'users', tabs: [['systems', '', 'Hệ thống'], ['systems-unowned', 'unowned', 'VM chưa có owner'], ['systems-showback', 'showback', 'Chi phí theo hệ thống'],
      ['systems-reclaim', 'reclaim', 'Dọn rác hệ thống']] },
    { key: 'security', label: 'Bảo mật & tuân thủ', icon: 'shield-half', tabs: [['infra-config', '', 'Lệch cấu hình'], ['infra-lifecycle', 'lifecycle', 'Vòng đời & bản vá'], ['security-access', 'access', 'Quyền quản trị vCenter'],
      ['ops-conform', 'agents', 'Agent tiêu chuẩn'], ['infra-endpoint', 'endpoint', 'Bảo vệ endpoint'], ['conform-ransomware', 'ransomware', 'Sẵn sàng ransomware']] },
    { key: 'iso', label: 'ISO 27001', icon: 'clipboard-check', tabs: [['iso-overview', '', 'Việc cần làm'], ['iso-actions', 'actions', 'Khắc phục'], ['iso-schedule', 'schedule', 'Lịch định kỳ'], ['iso-controls', 'controls', 'Biện pháp'], ['iso-documents', 'documents', 'Tài liệu']] },
  ] },
  { label: 'Tài chính', icon: 'wallet', domain: 'finance', entries: [
    { key: 'budget', label: 'Ngân sách', icon: 'wallet', tabs: [
      ['spend-overview', '', 'Tổng quan ngân sách'], ['spend-opex', 'opex', 'Opex'], ['spend-capex', 'capex', 'Capex'], ['spend-plan', 'plan', 'Ngân sách năm sau']] },
    { key: 'procure', label: 'Mua sắm', icon: 'shopping-cart', tabs: [
      ['spend-vendors', '', 'Nhà cung cấp'], ['spend-quotes', 'quotes', 'So sánh báo giá'], ['spend-quote-layouts', 'layouts', 'Mẫu báo giá đã học'],
      ['spend-proposals', 'proposals', 'Tờ trình'], ['spend-renovations', 'renovations', 'Quản lý dự án']] },
    { key: 'solution', label: 'Giải pháp & báo giá', icon: 'briefcase-business', tabs: [['bom', '', 'Chuẩn hoá BOM'], ['sol-quotes', 'quotes', 'Báo giá hãng'], ['sol-cases', 'cases', 'Phương án giải pháp']] },
    { key: 'contracts', label: 'Hợp đồng & thanh toán', icon: 'scroll-text', tabs: [['spend-contracts', '', 'Hợp đồng'], ['spend-payments', 'payments', 'Đợt thanh toán'], ['spend-docs', 'docs', 'Hồ sơ chứng từ']] },
  ] },
  { label: 'Hệ thống', icon: 'settings', domain: 'system', entries: [
    { key: 'docs', label: 'Báo cáo', icon: 'file-text', tabs: [['reports', '', 'Trung tâm báo cáo'], ['report-archive', 'archive', 'Kho báo cáo']] },
    { key: 'settings', label: 'Ngưỡng & thông báo', icon: 'sliders-horizontal', parent: 'Cài đặt', tabs: [
      ['settings', '', 'Tiêu chí & ngưỡng'], ['bk-config', 'backup', 'Ngưỡng backup'], ['set-alerts', 'alerts', 'Cảnh báo'], ['set-spend', 'spend', 'Chi phí & nhắc hạn']] },
    { key: 'setdata', label: 'Dữ liệu & tích hợp', icon: 'plug', base: 'settings', parent: 'Cài đặt', tabs: [
      ['set-sources', 'sources', 'Nguồn dữ liệu'], ['set-xcheck', 'xcheck', 'Đối soát & mô phỏng'], ['set-features', 'features', 'Tính năng'], ['set-ai', 'ai', 'AI & MCP'], ['set-retention', 'retention', 'Lưu trữ dữ liệu'], ['set-backup', 'cfgbackup', 'Sao lưu & khôi phục']] },
    { key: 'setowner', label: 'Quy tắc owner', icon: 'user-cog', base: 'settings', parent: 'Cài đặt', tabs: [
      ['set-owners', 'owners', 'Gán owner tự động'], ['set-reviews', 'reviews', 'Rà soát owner']] },
    { key: 'setaccess', label: 'Truy cập', icon: 'shield-check', base: 'settings', parent: 'Cài đặt', tabs: [
      ['set-users', 'users', 'Người dùng & quyền'], ['set-auth', 'auth', 'Đăng nhập & bảo mật'], ['set-brand', 'brand', 'Thương hiệu'], ['sys-api', 'api', 'Thư viện API']] },
  ] },
];

/* Paths of tabs that moved in the 21/11/2026 and 12/12/2026 regroupings (links in e-mails, bookmarks, docs). */
const PATH_ALIASES = {
  'health/config': 'infra-config', 'health/lifecycle': 'infra-lifecycle', 'health/datastores': 'infra-ds',
  'simulate/license': 'lic-whatif', 'assets/inventory': 'inventory', 'docs/reports': 'reports', 'procure/bom': 'bom', 'solution/layouts': 'spend-quote-layouts', 'budget/item': 'spend-item',
  // 12/12/2026 menu rebalance (P1b)
  'conform': 'ops-conform', 'conform/ransomware': 'conform-ransomware', 'security/rollout': 'ops-rollout', 'health/endpoint': 'infra-endpoint',
  'docbundles': 'spend-docs',
  // 20/12/2026 Trung tâm dữ liệu (DX-1)
  'assets/dc': 'dc-assets', 'assets/racks': 'assets-racks', 'health/servers': 'hardware',
};

const callIf = (name, ...args) => { const fn = /** @type {any} */ (window)[name]; if (typeof fn === 'function') return fn(...args); console.error(`No page renderer window.${name}`); };

/* Lazy modules: scripts fetched the first time a page of the module is opened (or a function of it is
   needed — uiRequire('spend').then(...)). Their fingerprints (?h=) come with this script's tag (main.py _index_page);
   a file without one is simply revalidated. Same origin only. */
const ASSET_H = (() => { try { return JSON.parse(/** @type {HTMLScriptElement} */ (document.currentScript).dataset.hashes || '{}'); } catch (e) { return {}; } })();
const MODULES = {
  spend: ['spend', 'spend_admin', 'spend_capex', 'spend_report', 'spend_contract', 'spend_proposal', 'spend_payment', 'spend_quote', 'spend_renovation', 'spend_docs', 'spend_workspace', 'spend_plan', 'spend_import', 'payments'],
  bom: ['bom', 'solution'],
  infra: ['infra'],
  storagepath: ['storage_path'],
  reports: ['reports'],
  archive: ['archive'],
  assetsummary: ['licensing_summary'],
  sla: ['sla'],
  dcassets: ['dc_assets', 'dcim_suggest'],
  racks: ['racks', 'rack_check'],
  dcim: ['dcim'],
  dcimlink: ['dcim_linkage'],
  lifecycle: ['lifecycle'],
  iso: ['iso', 'iso_manage'],
  retention: ['retention'],
  cfgbackup: ['config_backup'],
  apilib: ['api_library'],
  cytoscape: ['vendor/cytoscape-3.30.4.min.js'],
  echarts: ['vendor/echarts-5.5.1.min.js'],
  chart: ['vendor/chart-4.6.1.umd.min.js'],   // a path = a file outside js/views/
};
const moduleLoads = {};
const modulesReady = new Set();
function uiRequire(name) {
  if (moduleLoads[name]) return moduleLoads[name];
  const files = MODULES[name];
  if (!files) return Promise.reject(new Error(`Không có module ${name}`));
  // Sequential: later files of a module use top-level consts of the first one.
  moduleLoads[name] = files.reduce((p, f) => p.then(() => new Promise((resolve, reject) => {
    const el = document.createElement('script');
    const path = f.includes('/') ? f : `js/views/${f}.js`;
    el.src = ASSET_H[path] ? `${path}?h=${ASSET_H[path]}` : path;
    el.onload = resolve;
    el.onerror = () => reject(new Error('Không tải được giao diện, hãy tải lại trang.'));
    document.body.appendChild(el);
  })), Promise.resolve());
  moduleLoads[name].then(() => { modulesReady.add(name); }, () => { delete moduleLoads[name]; });   // failed: allow a retry
  return moduleLoads[name];
}

const openFail = (e) => uiFail('Chưa mở được trang', e, () => location.reload());
const VIEWS = {
  home: { section: '#viewHome', render: () => callIf('renderHomeView') },
  agenda: { section: '#viewAgenda', render: () => callIf('renderAgendaView') },
  infra: { section: '#viewInfra', module: 'infra', render: () => callIf('renderInfraView'),
    sub: { pending: null,
           get: () => VIEWS.infra.sub.pending || (typeof infraState !== 'undefined' && infraState.sub) || 'datastores',
           set: (s) => { const v = s || 'datastores'; if (typeof infraState !== 'undefined') { infraState.sub = v; VIEWS.infra.sub.pending = null; } else VIEWS.infra.sub.pending = v; }, fallback: 'infra-ds' } },
  entity: { section: '#viewEntity', render: () => callIf('renderEntityView') },
  ownerreview: { section: '#viewOwnerReview', render: () => callIf('renderOwnerReviewView') },
  executive: { section: '#viewExecutive', render: () => callIf('renderExecutiveView') },
  dashboard: { section: '#viewDashboard', render: () => {
    renderCapacityKpis(); renderDashboardCharts(); renderClusterTable();
    bindSortableHeaders('clusterTable', 'clusterTable', renderClusterTable); highlightSortHeaders('clusterTable', 'clusterTable');
  } },
  compliance: { section: '#viewCompliance', render: () => renderComplianceView() },
  history: { section: '#viewHistory', render: () => {
    // Snapshot-history page (needs the backend; skipped silently in static mode).
    if (typeof renderHistoryPanel === 'function' && typeof api !== 'undefined') renderHistoryPanel('techHistoryMount', { showVmChanges: true, followClusterFilter: true });
  } },
  inventory: { section: '#viewInventory', render: () => renderInventoryView() },
  assetsummary: { module: 'assetsummary', section: '#viewAssetSummary', render: () => callIf('renderAssetSummaryView') },
  dcassets: { module: 'dcassets', section: '#viewDcAssets', render: () => callIf('renderDcAssetsView') },
  racks: { module: 'racks', section: '#viewRacks', render: () => callIf('renderRacksView') },
  dcim: { module: 'dcim', section: '#viewDcim', render: () => callIf('renderDcimView') },
  dcimsuggest: { module: 'dcassets', section: '#viewDcimSuggest', render: () => callIf('renderDcimSuggestView') },
  dcimlinkage: { module: 'dcimlink', section: '#viewDcimLinkage', render: () => callIf('renderDcimLinkageView') },
  dcimpartners: { module: 'dcim', section: '#viewDcimPartners', render: () => callIf('renderDcimPartnersView') },
  dcimholds: { module: 'dcim', section: '#viewDcimHolds', render: () => callIf('renderDcimHoldsView') },
  xcheck: { section: '#viewXcheck', render: () => callIf('renderXcheckView') },
  iplookup: { section: '#viewIpLookup', render: () => callIf('renderIpLookupView') },
  hardware: { section: '#viewHardware', render: () => callIf('renderHardwareView') },
  endpoint: { section: '#viewEndpoint', render: () => callIf('renderEndpointView') },
  vcaccess: { section: '#viewVcaccess', render: () => callIf('renderVcaccessView') },
  configaudit: { section: '#viewConfigAudit', render: () => callIf('renderConfigAuditView') },
  ransomware: { section: '#viewRansomware', render: () => callIf('renderRansomwareView') },
  conform: { section: '#viewConform', render: () => callIf('renderConformView') },
  lifecycle: { module: 'lifecycle', section: '#viewLifecycle', render: () => callIf('renderLifecycleView') },
  iso: { section: '#viewIso', module: 'iso', render: () => callIf('renderIsoView'),
    sub: { pending: null,
           get: () => VIEWS.iso.sub.pending || (typeof isoState !== 'undefined' && isoState.sub) || 'overview',
           set: (s) => { const v = s || 'overview'; if (typeof isoState !== 'undefined') { isoState.sub = v; VIEWS.iso.sub.pending = null; } else VIEWS.iso.sub.pending = v; }, fallback: 'iso-overview' } },
  storagepath: { section: '#viewStoragePath', module: 'storagepath', render: () => callIf('renderStoragePathView') },
  contention: { section: '#viewContention', render: () => callIf('renderContentionView') },
  dr: { section: '#viewDr', render: () => callIf('renderDrView') },
  showback: { section: '#viewShowback', render: () => callIf('renderShowbackView') },
  reclaim: { section: '#viewReclaim', render: () => callIf('renderReclaimView') },
  incidents: { section: '#viewIncidents', render: () => callIf('renderIncidentsView') },
  changes: { section: '#viewChanges', render: () => callIf('renderChangesView') },
  rollout: { section: '#viewRollout', render: () => callIf('renderRolloutView') },
  prechange: { section: '#viewPrechange', render: () => callIf('renderPrechangeView') },
  maintenance: { module: 'sla', section: '#viewMaintenance', render: () => callIf('renderMaintenanceView') },
  outage: { section: '#viewOutage', render: () => callIf('renderOutageView') },
  sla: { module: 'sla', section: '#viewSla', render: () => callIf('renderSlaView') },
  kpi: { module: 'sla', section: '#viewKpi', render: () => callIf('renderKpiView') },
  itsm: { section: '#viewItsm', render: () => callIf('renderItsmView'),
    sub: { get: () => (typeof itsmState !== 'undefined' && itsmState.sub) || 'requests',
           set: (s) => { if (typeof itsmState !== 'undefined') itsmState.sub = s || 'requests'; }, fallback: 'itsm-requests' } },
  owners: { section: '#viewOwners', render: () => callIf('renderOwnersView'),
    sub: { get: () => (typeof osState !== 'undefined' && osState.sub) || 'systems',
           set: (s) => { if (typeof osState !== 'undefined') osState.sub = s || 'systems'; }, fallback: 'systems' } },
  whatif: { section: '#viewWhatif', render: () => renderWhatifView() },
  planning: { section: '#viewPlanning' },                       // static form bound once in app.js
  sizing: { section: '#viewSizing', render: () => callIf('renderSizingView') },
  licensing: { section: '#viewLicensing', render: () => callIf('renderLicensingView'),
    sub: { get: () => (typeof licState === 'function' && licState().sub) || 'hardware',
           set: (s) => { if (typeof licState === 'function') licState().sub = s || 'hardware'; }, fallback: 'lic-hardware' } },
  backup: { section: '#viewBackup', render: () => callIf('renderBackupView'),
    sub: { get: () => (typeof bkState === 'function' && bkState().sub) || 'overview',
           set: (s) => { if (typeof bkState === 'function') bkState().sub = s || 'overview'; }, fallback: 'bk-overview' } },
  spend: { section: '#viewSpend', module: 'spend', render: () => callIf('renderSpendView'),
    // Before spend.js is loaded the wanted tab waits in `pending` (applied once the module is in).
    sub: { pending: null,
           get: () => VIEWS.spend.sub.pending || (typeof spState !== 'undefined' && spState.sub) || 'opex',
           set: (s) => { const v = s || 'opex'; if (typeof spState !== 'undefined') { spState.sub = v; VIEWS.spend.sub.pending = null; } else VIEWS.spend.sub.pending = v; },
           fallback: 'spend-opex' } },
  reports: { module: 'reports', section: '#viewReports', render: () => callIf('renderReportsView') },
  apilib: { module: 'apilib', section: '#viewApiLib', render: () => callIf('renderApiLibraryView') },
  archive: { module: 'archive', section: '#viewArchive', render: () => callIf('renderArchiveView') },
  bom: { section: '#viewBom', module: 'bom', render: () => callIf('renderBomView') },
  solquotes: { section: '#viewSolQuotes', module: 'bom', render: () => callIf('renderSolQuotesView') },
  solcases: { section: '#viewSolCases', module: 'bom', render: () => callIf('renderSolCasesView') },
  settings: { section: '#viewSettings',
    sub: { get: () => appState.settingsSub || 'criteria', set: (s) => { appState.settingsSub = s || 'criteria'; }, fallback: 'settings' },
    // Settings tabs whose panel is built by a view module when shown.
    tabRender: { alerts: () => uiRequire('infra').then(() => { callIf('renderAlertSettings'); callIf('renderAnomalySettings'); callIf('renderMonthlySettings'); }, openFail),
      xcheck: () => { uiRequire('infra').then(() => callIf('renderXcheckRules'), openFail); callIf('renderOutageSettings'); }, ai: () => callIf('renderAiSettings'), auth: () => callIf('renderAuthSettings'), users: () => callIf('renderUsersSettings'), owners: () => callIf('renderOwnerSettings'), reviews: () => callIf('renderReviewSettings'), retention: () => uiRequire('retention').then(() => callIf('renderRetentionSettings'), openFail),
      brand: () => callIf('renderDocumentSettings'),
      cfgbackup: () => uiRequire('cfgbackup').then(() => callIf('renderBackupSettings'), openFail),
      spend: () => { if (currentUser && currentUser.spendRole && currentUser.spendRole !== 'none') uiRequire('spend').then(() => callIf('initSpendSettings', currentUser), openFail); } } },
};

/* Render a view, loading its lazy module first. A page left before the load finished is not drawn. */
function renderView(name) {
  const v = VIEWS[name];
  if (!v || !v.render) return;
  if (!v.module || modulesReady.has(v.module)) { v.render(); return; }
  const mount = document.querySelector(v.section);
  if (mount && !mount.querySelector('[data-lazy-note]')) mount.insertAdjacentHTML('afterbegin', '<div class="empty-note" data-lazy-note>Đang tải…</div>');
  uiRequire(v.module).then(() => {
    if (mount) mount.querySelectorAll('[data-lazy-note]').forEach(el => el.remove());
    if (v.sub && v.sub.pending) { v.sub.set(v.sub.pending); if (appState.view === name) syncNavState(); }
    if (appState.view === name) v.render();
  }, (e) => {
    if (mount) mount.querySelectorAll('[data-lazy-note]').forEach(el => {
      el.className = ''; el.innerHTML = uiError(e.message, 'data-lazy-retry');
      el.querySelector('[data-lazy-retry]').onclick = () => { el.remove(); renderView(name); };
      refreshIcons();
    });
  });
}

/* Spend exports on the Reports page work before the module is loaded. */
document.addEventListener('click', (e) => {
  const b = /** @type {HTMLElement|null} */ (/** @type {Element} */ (e.target).closest('[data-spend-export]'));
  if (!b) return;
  e.preventDefault();
  uiRequire('spend').then(() => spendExport(b.dataset.spendExport, b), (err) => uiAlert(err.message));
});
