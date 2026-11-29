# Challenges — báo cáo Sizing

## Gate 1 vòng 1
- S-C1 [Blocker] TCO so không cùng thành phần, engine chọn sai khi thiếu giá → Accepted (người dùng 30/11 "Sửa engine"): `_cost_basis` không dùng "tco" khi bất kỳ ứng viên (không `suggested`) thiếu giá phần cứng → xếp theo host / core; lý do in rõ; test số cụ thể (300 / 450 / None). Bảng 3 phương án chỉ gọi "Rẻ nhất" khi mọi ứng viên cùng tập thành phần chi phí, không thì ghi cơ sở so sánh.
- S-C2 [Major] Ba cột trùng / không tồn tại → Accepted: tập ứng viên = không `suggested`; phương án gợi ý chỉ ở thẻ tối ưu; gộp cột trùng; hoà theo tên; nhãn đơn vị theo `license.unit`; manual → `selectionNote`; test từng ca.
- S-C3 [Major] Thẻ tối ưu không có số → Accepted: thẻ có số: fewer_cores (core license, % khi mất host, tiền license; "chưa gồm chênh lệch phần cứng"), more_ram (% RAM, VM chứa thêm), cheaper_alt (khi S-C1 cho phép). Bỏ thẻ balance (gộp vào fewer_cores), paddedCores / NUMA / expandYear = dòng thông tin. Helper `svg_as_is_to_be` tham số hoá nhãn ("Phương án đề xuất" / "Phương án thay thế") + đơn vị (%, core, tỷ đồng, host) và `proposal_card_html` nhãn dòng — làm ở S-02 (dùng chung, không phá Capacity).
- S-C4 [Major] "Lý do chọn" sửa ở `sizing._recommendation_text` (chỉ nêu tiêu chí thắng thật theo `_rank_key`, kèm số); web / Excel / AI đúng theo. Ngoại lệ phạm vi ghi trong PLAN.
- S-C5 [Major] reportOptions → Accepted: dữ liệu bản mới qua `customer_view` + `_apply_report_options` (trừ `sections`); thẻ tối ưu từ findings còn lại theo id; giữ `selectionNote`, `extraFindings`.
- S-C6 [Major] Reuse không tính lại được N+1 → Accepted nhánh 2: pill suy từ `n1CpuPct` / `n1RamPct` (theo % khi mâu thuẫn `n1Ok`), ghi nguồn "dữ liệu vCenter lúc lập".
- S-C7 [Major] 3–4 trang vs lấp đầy → Accepted: 2–4 trang tuỳ nội dung (gộp khi ít), `no_fit` bố cục riêng, reuse cắt bảng cụm top N; luật lấp áp mọi trang trừ trang cuối.
- S-C8 [Minor] Thứ tự sơ đồ theo engine (host đơn vị, cpuHostsRaw / ramHostsRaw, làm tròn, dự phòng, min_hosts, override) → Accepted.
- S-C9 [Minor] "Nếu sai thì" chỉ cho 3 giả định có sensitivity; 2 cái còn lại bỏ cột → Accepted.
- S-C10 [Minor] Code chết / test / docs / tên file `_de_xuat` → Accepted.
- Q1 người dùng: nêu thẳng đánh đổi "ưu tiên ít host, chấp nhận +x". Q3 người dùng: tổng theo nhóm + Excel. A3: thẻ dùng `atLimit` / `tight`.

## Gate 2 S-02 (engine + sizing_brief)
- S-C11 [Major] Chọn tay phương án gợi ý → basis "tco" chỉ-license → Accepted: tính lại basis + note sau khối manual trên tập ứng viên cuối; test.
- S-C12 [Major] Manual: thẻ tối ưu so sai mốc → Accepted (Q1 Opus): khi `selection.manual` ẩn thẻ tối ưu, thay một dòng "Người lập đã chọn phương án — các đề xuất tối ưu tự động không áp dụng."; chữ "vẫn / cùng N host" chỉ khi hostsTotal bằng nhau thật.
- S-C13 [Major] no-fit / failure không ok được "Rẻ nhất" / thẻ → Accepted: loại khỏi vai và thẻ; sửa cùng finding `sizing_advisory.py:522`.
- S-C14 [Major] TCO chỉ-license in như "Chi phí 5 năm" → Accepted: brief trả `costScope` ("Chi phí 5 năm" đủ thành phần / "Chỉ license 5 năm" / None); S-03 in theo nhãn.
- S-C15..S-C18 [Minor] vai theo chỉ số dòng (key trùng); câu đánh đổi dùng chung hàm "rẻ nhất" với brief + số host đúng từng phương án; hình quantity không in mức (S-03 làm, sau B-06 vì cùng helper); money_txt làm tròn trước ngưỡng; unitPrice 0 = chưa có giá (kiểm form web gửi null / 0 — A1); mức thẻ CPU / RAM riêng; "nếu sai thì" với host_override dùng số host đề xuất → Accepted.
- Q2 optimize_for=cost thiếu giá → Accepted: xếp theo core + note "Thiếu giá phần cứng — không tối ưu chi phí được, xếp theo số core license."
- A2 kịch bản đã lưu có giữ `why` cũ không → kiểm trong S-02b; nếu lưu result thì tính lại khi mở.
