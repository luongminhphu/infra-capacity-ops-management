# Mục tiêu
Sửa các lỗi do /impeccable critique toàn dự án (06/12/2026, `.impeccable/critique/2026-12-06T*`) tìm ra, theo lựa chọn của chủ sản phẩm: "P0 + số liệu + P1 giao diện", chia 2–3 PR.
PR-A (file này, chi tiết): 3 P0 + mọi chỗ số liệu / kết luận sai. PR-B / PR-C: P1 giao diện (phác ở cuối, lập chi tiết sau khi PR-A merge).

# Quyết định của chủ sản phẩm (06/12)
- Q1: Kết luận trang Điều hành = **mức xấu nhất mọi mảng**, nêu mảng kéo xuống.
- Q2: Tab Client & RPO dùng **RPO theo mức quan trọng**; ngưỡng chung 26 / 72 giờ chỉ cho client không thuộc hệ thống.

# Ràng buộc & quyết định
- D1 (Q1): web Điều hành: tone + pill của khối kết luận = worst(capacity `brief.health_cls`, mức xấu nhất của Điểm sức khoẻ cluster — healthscore đã gộp 7 thành phần: capacity, sự kiện, backup, cấu hình, vòng đời, nghẽn, đối soát). Dòng nhãn đổi "Kết luận capacity" → "Kết luận chung"; khi điểm sức khoẻ kéo xuống, ghi "Điểm sức khoẻ: N cluster …" ngay dưới headline thay cho chú thích "chỉ xét capacity". PDF Capacity (report_pdf.exec brief) giữ nguyên — đó là báo cáo capacity.
- D2: Bảng "Đề xuất cần cho ý kiến" lọc `r.needsDecision` (cùng bộ lọc với `decision_line`, report_pdf.py:1516) thay vì `priority !== 'info'`.
- D3 (Q2): `backup/analysis.py` — client có RPO theo mức (`client_rpo`): dùng RPO đó (không lấy min với RPO theo lịch); biên crit giữ nguyên = RPO + (rpo_crit − rpo) cho mọi client (C-1: không crit tức thì); lỗi liên tiếp giữ nguyên. Client không thuộc hệ thống: giữ logic hiện tại (lịch → ngưỡng chung, crit = rpo + 46 giờ). Dòng client thêm `rpoSource` (`criticality` / `schedule` / `global`) + `criticality`. Nguồn "bản gần nhất" vẫn khác (job thành công vs image catalog) — ghi rõ trong panel-sub, không đổi.
- D4: `outage/calc.py` — nhóm "Chưa có owner" có mức theo RTO / RPO mặc định của mức 3 (đúng `crit = criticality or 3` đã dùng), không còn `level: None`; `overRto` đếm vào headline.
- D5: License — `summary.py` truyền `demand_max` / `shortfallMax` cho WS Standard (cùng nguồn `demandCoresMax` / `shortfallCoresMax` của assess); `coveragePct` / `protected` = None khi chưa khai nguồn Sophos (`not keys`), dòng Sophos server độ tin cậy `low` + gap "chưa có nguồn Sophos". Web: số "thiếu" không tô `lic-bad` và hiện "—" khi trạng thái là chưa nhập quyền sử dụng (status của assess).
- D6: `planning.py` tiêu đề khuyến nghị ghi thêm vCenter khi tên cluster trùng giữa các vCenter (test).
- D7: Nhỏ, Opus tự sửa: nút Nhóm chi phí (spend_renovation.js:504 → lên cạnh `import`), `#viewSizing .side-card{position:static}`, `ui_audit.js` chờ `#loginUsername` ẩn thay cho 1,8 s, deep link tab thẻ đối tượng (entity.js giữ `p.tab` đến khi tab có mặt).
- Không đổi schema. Không đổi mã đối soát.

# Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -m "not slow"` pass; test mới có số liệu cho D3 (client mức 1 30 giờ → warn RPO 24, 80 giờ → crit; mức 3 quá RPO → warn; không hệ thống → như cũ), D4 (nhóm chưa có owner vượt RTO → level ≠ None, overRto), D5 (Standard có demandMax / shortfallMax; Sophos chưa khai → coveragePct None), D6.
- [ ] Demo: Client & RPO và DR cho cùng kết luận "quá RPO" với VM mức 1–2; Mô phỏng sự cố cluster PROD-CLUSTER-A không còn AN TOÀN khi VM chưa có owner ngừng 72 giờ; nút Nhóm chi phí mở hộp thoại; sizing 1440 kết luận không bị che; `&tab=events` mở tab Sự kiện.
- [ ] pyflakes file đã sửa; ui_audit 1440 + 390 các trang đụng tới.

# Task PR-A
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| A-1 | D7 sửa nhỏ (Opus) | — | Thấp | done |
| A-2 (CF-A2) | D3 RPO theo mức ở backup/analysis + dr.client_rpo trả mức + web Client & RPO (panel-sub, chi tiết ghi RPO mục tiêu + nguồn) + test | — | Cao (backup/analysis) | todo |
| A-3 (CF-A3, gồm A-6) | D4 outage nhóm chưa có owner + test | — | TB | todo |
| A-4 (CF-A4) | D1 + D2 Điều hành (executive.js, health_score.js) | — | TB | todo |
| A-5 (CF-A5) | D5 license summary + web + test | — | Cao (licensing/) | todo |
| A-6 | D6 planning tiêu đề + test | — | Cao (planning.py) | todo |

# PR-B / PR-C (phác, lập chi tiết sau)
- PR-B (bảng & form): helper ô tiền vi-VN dùng chung (spend, spend_plan); bảng → thẻ ở < 640 px (Điều hành đề xuất, Thu hồi, showback, Owner, Người dùng, Lưu trữ); What-if license tràn; BOM giữ trạng thái + thông số không cắt; Lưu đơn giá xác nhận / toast / ô trống; cột Lý do / Ghi chú bị cắt.
- PR-C (luồng & phân cấp): kết luận cho mọi loại thẻ đối tượng + thẻ CI một mức; cổng Owner; dự án → tờ trình, So sánh lên trên, phase có xác nhận; KPI 0 khi chưa có dữ liệu; heatmap Nghẽn < 2 mốc; Gãy chuỗi có glyph; Cài đặt menu con + trang Nguồn một thẻ + AI tắt thu gọn; form nguồn gợi ý theo loại.

# Sau PR-C (yêu cầu chủ sản phẩm 06/12)
- Hệ thống & Owner: Excel danh sách máy chủ của mỗi hệ thống có so sánh với lần rà soát trước — máy chủ bị bỏ gạch ngang, máy chủ mới highlight — để thấy nhanh thêm / bớt mỗi đợt. Lập PLAN riêng (mốc so sánh = kỳ rà soát owner gần nhất `review_campaigns` / `review_items`; dùng `owners/inventory.py` + `excel_systems.py`).
