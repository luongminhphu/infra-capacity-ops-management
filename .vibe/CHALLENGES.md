# Challenges — Diễn tập thảm hoạ ảo

## Gate 1 vòng 1 (F1–F10 của Fable)
- C-179 [Blocker] Restore không có đích, không biết backup có sống không → Accepted: người dùng chọn khai site dự phòng + storage unit → site (D4); trạng thái restore_dr / wait_repair / lost (D5).
- C-180 [Blocker] Ngừng không xác định cho VM không phục hồi → Accepted: `repairHours`, 5 trạng thái loại trừ nhau, test cluster chết hết host.
- C-181 [Major] VM chỉ một datastore / Proxmox UNKNOWN → Accepted v1: ghi giới hạn, dòng "không rõ datastore"; đủ datastore = Deferred (collector).
- C-182 [Major] Tốc độ restore theo client sai → Accepted: `restoreMBps` toàn cục từ trung vị FULL ≥ 10 GB, kẹp; drill RTO đối chứng.
- C-183 [Major] Ghép client mơ hồ / N+1 catalog → Accepted: mơ hồ không tính bảo vệ; một truy vấn theo lô.
- C-184 [Major] Luật HA lệch evaluate_ha_headroom, HA None, host không connected, datastore cục bộ → Accepted (D2, D5).
- C-185 [Major] Owner scope lộ số tổng, VM mồ côi → Accepted (D6).
- C-186 [Minor] now nhảy số → Accepted: `at=`.
- C-187 [Minor] Khoá tên / `:`, VM tắt → Accepted (D3, D5).
- C-188 [Minor] T-45 to, đọc trùng → Accepted: tách task, nạp một lần (D7).
- C-189 [Minor] Ba chữ "diễn tập" → Accepted: "Mô phỏng sự cố"; link từ whatif / thẻ CI (D8).
- C-190 (Q5) RTO đạt nhưng SLA vỡ → Accepted: một cột kết luận mức xấu nhất + lý do.
- Q3 / Q4 (tỷ lệ phủ owner + backup, phân bố MB/s thật) → Deferred: cần DB thật; trang hiện độ phủ (số VM có hệ thống / có client) ở đầu trang.

## Gate 1 vòng 2
- C-191 [Major] storage_units đóng băng lần đầu → Accepted: UPDATE khi gặp lại + đọc lại 400 ngày khi còn NULL.
- C-192 [Major] Không có hạn từng copy → Accepted: JSON [[unit, exp]].
- C-193 [Major] Chưa khai vs offsite; mảng theo site → Accepted: cột `location`, luật mảng chết theo site.
- C-194 [Major] Chuỗi Full / Incr → Accepted: đánh dấu expired rồi `restore_points`.
- C-195 [Major] Sổ sức chứa chung, đích một bước, chọn đích tất định, khác nền tảng → Accepted (D5).
- C-196 [Minor] Danh sách storage unit → Accepted: upsert ở sync_catalog.
- C-197 [Minor] stored_text bulk, khoá mồ côi, `at` kẹp → Accepted.
- C-198 [Minor] Chia task → Accepted: T-45a / T-45b, helper ds_key sang T-46, seed demo ở T-44.
- Q1 vị trí NBU primary / VCSA → Deferred (giả định ghi trên trang). Q2 site ≠ vCenter → người dùng 29/11: mỗi vCenter ở một DC nhưng một DC có nhiều vCenter → C-199.

## C-199 [Blocker] Site = vCenter sai: một DC có 3 vCenter (prod-vcenter8, vcenter8, infra-vcenter), DR = dr-vcenter8
- Nguồn: người dùng 29/11.
- Quyết định: Accepted → T-44b: `outage_site` + `outage_site_member` thay `outage_site_map`; storage unit `site` theo tên site; mục tiêu `t=site:`.

## Gate 2 T-44
- C-200 [Major] Tự lành 400 ngày lặp mãi (ảnh > 400 ngày, catalog bị cắt 30k, ảnh xoá tay) → Accepted T-44c: sau một lần đọc dài thành công, đóng dấu `[]` mọi dòng NULL còn lại của NBU + log; D5: `[]` = chưa rõ vị trí, xử lý như NULL (còn, đếm giả định).
- C-201 [Minor] Nạp ORM cả cửa sổ → Accepted: tuple + bulk_update_mappings.
- C-202 [Minor] expires_at NULL không tự lành → Accepted (sau C-200).
- C-203 [Minor] `_note_units` cắt tên sau khi trừ tập → Accepted.
- C-204 [Minor] Seed demo khác nền tảng / ghi lại thứ admin xoá → Accepted: lọc platform, site chỉ seed khi `outage_site` trống, unit chỉ khi `updated_by IS NULL`.
- Q2 catalog > 30k ảnh / 400 ngày → Deferred (đếm trên production).

## Gate 2 T-45a
- C-205 [Major] VM trùng tên cùng vCenter → KeyError → Accepted: list theo thứ tự, khoá sắp thêm vcenterKey, mơ hồ theo instanceUuid.
- C-206 [Major] `datastores[].hosts` không có nguồn → Accepted: đầu vào `clusters` (DatastoreState), datastore cục bộ suy từ VM chạy trên host chết, loại hostCount == 0 khỏi đích.
- C-207 [Major] dsKey None trên vCenter chết → wait_repair → Accepted: vCenter chết = mọi datastore chết; đảo thứ tự kiểm cluster chết trước HA.
- C-208 [Major] 9 s / 3.000 VM → Accepted: chỉ mục dựng trước vòng VM; restore point mới nhất không dựng chain, chỉ chain cho điểm được chọn.
- C-209..C-212 [Minor] thứ tự mục tiêu, unknownDatastore mọi vCenter, ảnh sau `at` / kiểu backupTime, biên sổ (overcommit 0, disk 0, host standalone cluster None) → Accepted.
- C-213 (Q1) restore sang khác nền tảng → Accepted: chỉ đích cùng `platform`. (Q2) site chết khi mọi vCenter thành viên chết (kể cả qua `vcenter:`) → Accepted.
- C-214 [Minor] Test thiếu ca bó RAM, ht_factor ≠ 2, VM tắt, sổ chung HA → restore → Accepted.

## Gate 2 T-46 (vòng 2, milestone backend)
- C-215 [Major] Lọc owner rút ngắn hàng đợi restore; assumptions không lọc → Accepted T-46b: tách `assess` = tính thời gian từng VM trên sim đầy đủ → lọc → gom.
- C-216 [Major] Unit trỏ site mồ côi / gom vCenter vào site → backup "sống lại" → Accepted: dịch site không còn qua vc_site, còn lại location None (giả định); `save_sites` trả warnings unit mồ côi.
- C-217 [Major] site / vcenter / array không tồn tại → 200 → Accepted: 422.
- C-218 [Minor] 500 từ at tràn / body sai kiểu / độ dài `t` → Accepted.
- C-219 [Minor] 422 tiếng Anh → Accepted: thông điệp tiếng Việt.
- C-220 [Minor] Đọc trùng (backing, sla mọi hệ thống, _images ORM) → Accepted.
- C-221 [Minor] dead* không lọc owner → Accepted: ghi rõ là "phạm vi sự cố" (không lọc), tài liệu / UI nêu.
- Q1 require_feature backup → Rejected: mô phỏng vẫn có ích khi tắt Backup (HA / sức chứa); UI ẩn phần backup + ghi chú. Q2 nguồn stale → Accepted: trả `dataOldestAt` + cảnh báo khi lệch > 24 giờ.
