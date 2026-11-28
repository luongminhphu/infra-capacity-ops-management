# CHALLENGES — đợt "việc để sau" (tiếp từ C-162; cũ ở .vibe/archive/2026-11-28-dot-5-capsize-ux/)

## C-162 [Major] Chuỗi lịch sử theo label: lỗi cả khi 1 vCenter + import
- Nguồn: Gate 1 T-42 · Quyết định: Accepted → tra theo key; test seed ClusterAggregate.
## C-163 [Major] Label làm khoá lưu không ổn định
- Quyết định: Accepted → lưu (name, vcenterKey); không khớp → default + cờ clusterUnmatched hiển thị; label sau khi lọc nhóm không host.
## C-164 [Major] Thu hồi rơi khỏi dự báo khi tên trùng
- Quyết định: Accepted → _reclaims mang vcenterKey + _to_label; test.
## C-165 [Blocker] POST /cases bỏ qua vms / params
- Nguồn: Gate 1 T-43 · Quyết định: Accepted → create_case dùng _validated khi có vms/params.
## C-166 [Major] Payload phải từ sizingPayload; xung đột sizing.js với T-40
- Quyết định: Accepted → nút ở sizing_saved.js, chạy sau T-40.
## C-167 [Q] T-43 có trùng luồng nhập Excel của hồ sơ
- Quyết định (Opus): vẫn làm — nhập Excel không mang giả định sizing; nút một bước rẻ.

## C-168 [Major] _error đọc mất body lỗi Sophos dùng
- Nguồn: Gate 2 PR-F1 · Quyết định: Accepted → đọc body một lần (≤ 4 KB) vào detail, Sophos parse detail; test qua _error thật.
## C-169 [Major] PVE cũ đặt lỗi ở reason phrase
- Quyết định: Accepted → StorageError.reason; _outcome soi reason + detail; test HTTPError thật.
## C-170 [Minor] PDF Sizing đầy đủ vẫn tô dòng recommended khi noFit
- Quyết định: Deferred (pill đã bỏ; nền tô là phụ).

## C-171 [Major] _to_label: cặp đã lưu biến mất rơi sang cluster cùng tên ở vCenter khác
- Nguồn: Gate 2 T-42 · Quyết định: Accepted → trả 'tên · vc' (không khớp) → default + cờ; test.
## C-172 [Major] defaultClusterUnmatched không có trong PDF / Excel
- Quyết định: Accepted → annual.unmatched_note dùng chung trang-khác / PDF / Excel.

## C-173 [Major] Nút F4: ReferenceError lúc nạp + không hiện sau mở kịch bản / nạp ví dụ / import
- Nguồn: Gate 2 T-43 · Quyết định: Accepted → bỏ listener toàn trang, gọi szCaseBtnSync trong renderSizingVmTable; kiểm demo: hiện sau nạp ví dụ, tạo hồ sơ 20 VM, 0 lỗi console.

## C-174..C-178 Gate 2 F2 (T-41)
- C-174 [Major] ⓘ mới trong ô Opex danh sách Dell kích mở chi tiết → Accepted: handler bỏ qua `a, button`, Enter chỉ khi target = dòng (như dc_assets).
- C-175 [Major] Test nới loại trừ spend / backup cho cả mẫu cũ → Accepted: loại trừ chỉ áp mẫu map / label mới.
- C-176 [Minor] `isalpha` quá rộng; `LIC_STATUS.word` thoát test → Accepted: bỏ qua đúng glyph `●` `≠`, thêm mẫu `word:`.
- C-177 [Minor] EN_SEV warning ⓘ "Cảnh báo" trùng tên mức; AI_RISK low "AN TOÀN" từ nhận định AI → Accepted: bỏ ⓘ; low → tone na "Rủi ro thấp".
- C-178 [Minor] Nhãn qua biến còn sót (planning.js:20 ưu tiên, dc_assets.js:408 caseLabel, entity.js:242 statusLabel, nhãn backend) → Deferred cùng spPill / bkPill chờ chủ sản phẩm.
