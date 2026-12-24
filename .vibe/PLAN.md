# Mục tiêu
VP-2 (PR 2/3 của "Tối ưu hiệu suất VM gắn với Dọn rác"): mở một VM là biết nó chậm vì đâu và cần làm gì. Trang *Nghẽn tài nguyên* thành *Hiệu suất VM* với ba nhóm Đang chậm / Thiếu / Thừa tài nguyên; thẻ VM có khối nguyên nhân. VP-1 đã merge (#412). Merge PR này: CHƯA có uỷ quyền, chờ chủ sản phẩm duyệt.
# Ngoài phạm vi
VP-3: chặn đề xuất Dọn rác khi VM nghẽn / có limit, kế hoạch theo VM kèm tiền, so trước / sau, báo cáo PDF. Không chọn host đích cho VM. Proxmox / Nutanix không có số đo.
# Ràng buộc & quyết định
- D1 Số đo thêm (`vcenter/perf.py`, vẫn chỉ `QueryPerf`, 45 mẫu / 15 phút): VM `cpu.maxlimited.summation`, `mem.active.average`, `net.dropped{Rx,Tx}` + `net.packets{Rx,Tx}` (.summation) trong lô sẵn có; host `cpu.usage.average`. `disk.deviceLatency` / `disk.kernelLatency` (.average) + `disk.commandsAveraged` chỉ có theo LUN → lượt riêng TRƯỚC lượt CPU, instance `*`, lô 5 host, giữ từng LUN `naa.` có IO; lỗi / hết ngân sách thì bỏ trống. Log thời gian từng lượt. Counter nào vCenter không trả thì số đó là None = "không đo được", không coi là 0.
- D2 Cấu hình (`vcenter/config_facts.py`, thêm đường dẫn vào lời đọc `config.hardware.device` sẵn có): `cpuLimitMhz`, `memLimitMB` (chỉ khi ≠ -1), `cpuHotAdd`, `needsConsolidation` (summary.runtime); host `numaCores` = core / số NUMA node. Lưu ở `cfg_fact_state.facts` (JSON sẵn có, không thêm bảng). Hai VM trùng tên trong một vCenter: bỏ facts.
- D3 `contention_state` thêm cột nullable: `limited_pct`, `active_mb`, `drop_pct`, `drop_polls`, `cpu_pct` (host), `luns` (host, JSON {naa: [device, kernel]}), `hot_since` = lần đồng bộ thấy chuyển từ ok sang nghẽn; không có dòng trước thì NULL. `vm_cpu_day` thêm `hot_slots` (nửa giờ có trung vị CPU ≥ 80 %).
- D4 Chẩn đoán = hàm thuần `contention/diagnose.py::causes(row)`; mỗi nguyên nhân `{key, label, strength: strong|possible, evidence, action, link?}`, xếp strong trước. Không lưu DB. `ready thật` = ready − limited (tài liệu VMware: từ ESXi 6.5 %RDY gồm %MLMTD).
  1. `cpu_limit`: limited ≥ 1 % (≥ 5 % strong). Có `cpuLimitMhz` → gỡ / nâng limit của VM; không có → limit ở resource pool / vApp. Có limit mà không đo được limited → vào `unmeasured`.
  2. `too_many_vcpu`: co-stop ≥ 3 % và `capacity.right_vcpu` có đề xuất → strong; chưa đủ ngày đo → possible; đủ ngày mà không đề xuất giảm → không phải nguyên nhân này. Link Dọn rác.
  3. `host_cpu`: ready thật ≥ 5 % (hoặc co-stop ≥ 3 % mà không phải mục 2) → strong khi CPU host ≥ 80 %, còn lại possible. Nêu tối đa 3 VM cùng host có đề xuất giảm vCPU.
  4. `few_vcpu`: ≥ 5 ngày trong 30 ngày có ≥ 2 nửa giờ trung vị ≥ 80 %, `cpuDays` ≥ 14, p95 `readyPct` 7 ngày < 5 %, limited < 1 %. Đề xuất `more_vcpu` = ⌈vCPU × busy / 70⌉ lên số chẵn, tối đa gấp đôi.
  5. `ram`: balloon / swap ≥ 3 lần liên tiếp; `memLimitMB` < RAM (possible nếu chưa balloon / swap); đỉnh 30 ngày trong HĐH ≥ 90 % → possible (Zabbix, cùng điều kiện tin cậy với `ram_candidate`). Hành động theo từng dấu hiệu: gỡ limit / thêm RAM (`⌈RAM × đỉnh / 80⌉`) / giảm tải host.
  6. `storage`: độ trễ ≥ 20 ms strong; tách theo LUN của datastore chính của VM trên host đang chạy: kernel ≥ 2 ms → hàng đợi host, device ≥ 20 ms → mảng / đường SAN, không có số → nói không tách được.
  7. `snapshot`: cũ > 7 ngày hoặc cần gộp đĩa → possible. Link Dọn rác.
  8. `net_drop`: gói rớt ≥ 0,1 % trong ≥ 3 lần liên tiếp, chiều có ≥ 10.000 gói / 15 phút → strong. (0,1 % là ngưỡng ICO chọn, Broadcom không công bố.)
  9. `numa`: vCPU > core một NUMA node: kèm hot-add bật và hwVersion < 20 và > 8 vCPU → strong (mất vNUMA); không kèm → possible. Hẹp hơn chữ "hoặc" trong thiết kế: hot-add trên VM nằm gọn trong một node không gây hại, để nguyên sẽ báo gần cả hệ thống.
  10. `change`: `change_log` của VM trong [hot_since − 24 giờ, hot_since], chỉ khi có hot_since → possible.
  Không có nguyên nhân: "không thấy nguyên nhân ở tầng ảo hoá".
- D5 Nhóm: `slow` = mức nghẽn hiện có ≠ ok (giữ `rules.assess`, Inbox, điểm sức khoẻ không đổi số); `short` = có đề xuất tăng vCPU / RAM hoặc đang bị limit; `extra` = `reclaim.rightsizing` (hàm chung với Dọn rác). `numa` possible, `snapshot`, `change` chỉ cho VM slow; `causes` chỉ cho VM thuộc một nhóm. Một VM có thể ở nhiều nhóm.
- D6 `GET /api/contention` trả thêm `causes`, `groups`, `unmeasured` cho mỗi VM và `summary.groups`; hàm riêng `diagnosis.report` để Inbox / evidence không phải trả giá. Truy vấn theo lô: 1 lượt snapshot VM, facts, snapshot state, Zabbix, change_log (chỉ VM đang chậm), metrics 7 ngày (chỉ ứng viên mục 4). Thẻ VM chỉ nạp VM đó + VM cùng host. Có `unmeasured` thì kết luận là "chưa đủ số đo".
- D7 Route id `cap-contention`, URL `#/capacity/contention`, nguồn Inbox `contention` giữ nguyên; chỉ đổi nhãn trang. Excel của trang thêm cột Nguyên nhân, Đề xuất.
- D8 VP-1 còn lại: VM tắt theo lịch đêm không bao giờ đủ 40 khung → VM đang tắt và đã có dòng đo thì ghi khung vừa qua là đã đo, tải 0. CPU tức thời ở rà soát owner: `signals.cpuPct` không nơi nào hiển thị → đóng, không làm.
- D9 DEMO: mỗi nguyên nhân có một VM cố định trên vCenter demo đầu.
# Tiêu chí hoàn thành
- [x] Test số cụ thể cho cả 10 nguyên nhân, cho ca None = không đo được, và ready do limit không bị đổ cho host.
- [x] Test API demo: đủ 10 key trong `causes`; số truy vấn của report không tăng theo số VM.
- [x] Mức nghẽn, Inbox, điểm sức khoẻ không đổi với cùng số đo (test cũ giữ nguyên).
- [x] pytest đầy đủ, pyflakes, ui_audit 1440 + 390, /simplify, /security-review.
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | Counter, facts, cột, demo | — | Cao | done |
| T-02 | `diagnose.py`, report, thẻ VM, D8, test | T-01 | Cao | done |
| T-03 | Trang, thẻ, nhãn, Excel, tài liệu | T-02 | TB | done |
# Hoãn
- Lượt CPU `format="csv"`, chỉ đo VM ≥ 4 vCPU: chờ số thời gian đọc trên vCenter thật.
- Tách phần theo VM của `build_compliance_findings` thành hàm riêng (nay gọi với danh sách host rỗng); `monitoring.vm_metrics` đọc cả item disk khi chỉ cần RAM; gom các nhóm nút `hm-views` còn viết tay về `uiViews`: làm khi đụng tới các module đó.
- VM chỉ chạy 1 giờ mỗi đêm có thể chỉ đo được phần đầu giờ chạy khi chu kỳ đồng bộ là 60 phút: xét khi có số đo thật.
