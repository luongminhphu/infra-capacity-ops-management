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
| A-2 (CF-A2) | D3 RPO theo mức ở backup/analysis + dr.client_rpo trả mức + web Client & RPO (panel-sub, chi tiết ghi RPO mục tiêu + nguồn) + test | — | Cao (backup/analysis) | done |
| A-3 (CF-A3, gồm A-6) | D4 outage nhóm chưa có owner + test | — | TB | done |
| A-4 (CF-A4) | D1 + D2 Điều hành (executive.js, health_score.js) | — | TB | done |
| A-5 (CF-A5) | D5 license summary + web + test | — | Cao (licensing/) | done |
| A-6 | D6 planning tiêu đề + test | — | Cao (planning.py) | done |

PR-A = #283.

# PR-B / PR-C (phác, lập chi tiết sau)
- PR-B (bảng & form): helper ô tiền vi-VN dùng chung (spend, spend_plan); bảng → thẻ ở < 640 px (Điều hành đề xuất, Thu hồi, showback, Owner, Người dùng, Lưu trữ); What-if license tràn; BOM giữ trạng thái + thông số không cắt; Lưu đơn giá xác nhận / toast / ô trống; cột Lý do / Ghi chú bị cắt.
- PR-C (luồng & phân cấp): kết luận cho mọi loại thẻ đối tượng + thẻ CI một mức; cổng Owner; dự án → tờ trình, So sánh lên trên, phase có xác nhận; KPI 0 khi chưa có dữ liệu; heatmap Nghẽn < 2 mốc; Gãy chuỗi có glyph; Cài đặt menu con + trang Nguồn một thẻ + AI tắt thu gọn; form nguồn gợi ý theo loại.

# Sau PR-C (yêu cầu chủ sản phẩm 06/12)
- Hệ thống & Owner: Excel danh sách máy chủ của mỗi hệ thống có so sánh với lần rà soát trước — máy chủ bị bỏ gạch ngang, máy chủ mới highlight — để thấy nhanh thêm / bớt mỗi đợt. Lập PLAN riêng (mốc so sánh = kỳ rà soát owner gần nhất `review_campaigns` / `review_items`; dùng `owners/inventory.py` + `excel_systems.py`).

# PR-B chi tiết (bảng & form)
Nguồn: `.impeccable/critique/2026-12-06T*` (R-budget, R-bom, R-health, R-license, R-settings, R-planning). Chỉ frontend, không đổi API / schema.
## Quyết định
- DB1: Ô tiền dùng chung `uiMoneyUpgrade` trong `ui.js`, cùng cách `uiDateUpgrade`: `input[data-money]` → ô hiện chữ vi-VN (`1.250.000.000`, gõ đến đâu tách nghìn đến đó), ô ẩn giữ `id` + số nguyên; đặt `.value` bằng code vẫn cập nhật ô hiện; dòng gợi ý "≈ 1,25 tỷ đ"; số âm / ký tự lạ → `uiRangeError`. Tự nâng cấp qua MutationObserver đã có. Không đổi payload gửi API (vẫn số nguyên).
- DB2: Bảng → thẻ ở khổ hẹp dùng lại `.table-stack` + `data-label` sẵn có (modules.css:1227), không tạo lớp mới.
- DB3: Ô chữ dài (Lý do, Ghi chú) xuống dòng, không cắt (`white-space:normal`), tối đa 2 dòng hiện + phần còn lại trong `title`? → không: hiện đủ, xuống dòng (MASTER §6 không cắt chữ thiết yếu).
## Tiêu chí
- [ ] Gõ `1250000000` vào Trước VAT (Opex), Trần ngân sách (Kế hoạch), Trước VAT hạng mục Capex, đơn giá Chi phí hệ thống → ô hiện `1.250.000.000`; lưu → API nhận 1250000000 (test Playwright đọc request).
- [ ] 390 px: bảng Đề xuất Điều hành, Thu hồi, Phân bổ showback, Owner, Người dùng, Lưu trữ, cluster Dự phóng không cuộn ngang trong thẻ (ui_audit + đo DOM).
- [ ] What-if license sau khi chạy 5 kịch bản: trang không tràn ngang ở 1440 / 390; đích mặc định khác nguồn.
- [ ] BOM: đổi số lượng → `<details>` đang mở giữ nguyên, focus ở ô vừa sửa; thông số dài không bị cắt.
- [ ] Lưu đơn giá: ô trống khi chưa có giá (placeholder "Chưa nhập"), hỏi xác nhận khi ghi đè giá năm đã có, báo "Đã lưu đơn giá <năm>", chặn số âm.
- [ ] Lý do VM nghẽn / Ghi chú EoGS không bị cắt ở 1440; pill dialog điểm sức khoẻ không cắt ở 390.
- [ ] pytest không vỡ (test_report_center, test frontend nếu có); impeccable hook sạch; ui_audit 1440 + 390.
## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| B-1 | `uiMoneyUpgrade` + áp cho spend.js / spend_capex.js / spend_plan.js / spend_payment.js | — | Cao (tiền) | todo |
| B-2 | Bảng → `.table-stack` ở 390: executive (index.html:194), showback Phân bổ + Thu hồi, owners, passkey/users, retention (colgroup chung), planning cluster (tiêu đề cột nút) | — | TB | todo |
| B-3 | License what-if tràn ngang + đích ≠ nguồn + nhãn thẳng hàng | — | Thấp | todo |
| B-4 | BOM giữ trạng thái khi sửa + thông số không cắt | — | TB | todo |
| B-5 | Lưu đơn giá showback: ô trống, ô tiền, xác nhận ghi đè, báo đã lưu, chặn âm | B-1 | TB | todo |
| B-6 | Chữ bị cắt: contention Lý do, lifecycle Ghi chú, dialog điểm sức khoẻ ở 390 | — | Thấp | todo |

# PR-C chi tiết (luồng & phân cấp) — PR-B = #284
Nguồn: `.impeccable/critique/2026-12-06T*` + `$S/crit/R-*.md`; các mục Deferred từ C-10, C-29, C-30, Gate 1 PR-B.
## Quyết định
- DC1: Mỗi loại thẻ đối tượng (VM, datastore, máy chủ, CI) mở bằng **một câu kết luận + pill** như thẻ host (`uiVerdict`), mức = xấu nhất của các mảng trên thẻ, nêu mảng kéo xuống. Thẻ CI cluster: một mức (xấu nhất sự kiện / điểm sức khoẻ), dòng phụ ghi nguồn từng mức.
- DC2: Kết luận Điều hành (web) gộp thêm mảng không gắn cluster qua **Inbox** đã có (`/api/inbox`: nguồn mất kết nối, VCSA, pool NetBackup, TLS / vòng đời) — chỉ đếm mục crit / bad / warn, không tính lại. PDF giữ nguyên.
- DC3: Không đổi schema. Backend chỉ khi thật cần (ưu tiên dùng API sẵn có).
- DC4: Trạng thái rỗng không dùng pill AN TOÀN (KPI 0 khi chưa có dữ liệu → "Chưa có dữ liệu").
## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| C-1 | entity.js: kết luận cho VM / datastore / máy chủ / CI; thẻ CI cluster một mức; datastore pill % dùng; "—" có lý do | TB | todo |
| C-2 | owner_portal.js: "N sự cố đang mở" có link; kết luận giữ khi chọn hệ thống; bộ chọn hệ thống lên đầu; `#/owner-review` thiếu `c=` → danh sách kỳ | TB (auth phạm vi owner — chỉ frontend) | todo |
| C-3 | spend_renovation.js: nút "Soạn tờ trình" trong chi tiết dự án (`ppOpenCreate`), So sánh ngay sau Tiền + dòng tóm tắt dưới tiêu đề, khối rỗng một dòng; đổi phase có xác nhận; Chốt thực chi primary chỉ ở Nghiệm thu / Bàn giao, Xoá vào menu | TB | todo |
| C-4 | Sự thật nhỏ: Đợt thanh toán kết luận / KPI theo tập chưa thanh toán toàn cục + rỗng không pill (payments.js); heatmap Nghẽn < 2 mốc → ghi chú / bảng (contention.js); "Gãy chuỗi" có glyph + nhãn (backup_restore.js + CSS); hộp thoại giả định khôi phục: khoá So sánh khi chưa sửa, cột Δ | Thấp | todo |
| C-5 | Cài đặt: 4 nhóm vào menu con (routes.js MENU); trang Nguồn một thẻ (bỏ bảng lặp, import thủ công thành mục phụ); AI tắt → thu danh sách tác vụ; form nguồn gợi ý theo loại (sources.js + index.html) | TB (routes.js bảng route duy nhất) | todo |
| C-6 | Chi phí: Capex mở chi tiết bằng `spPaneOrDialog` như Opex; thanh nút Kế hoạch: một nút chính / trạng thái + "Khác ▾", Xoá tách có xác nhận; `dbLinkPicker` chọn là thêm, một nút Lưu; showback placeholder tầng disk "Theo GB disk mặc định", xác nhận tách đổi / xoá | TB (spend) | todo |
| C-7 | Điều hành: kết luận chung gộp mảng Inbox không gắn cluster (DC2) | TB | todo |
| C-8 | Sizing: form thành tóm tắt + "Sửa giả định" sau khi có kết quả; Tuỳ chỉnh báo cáo gập mặc định | TB | todo |
## Tiêu chí
- [ ] Demo :8765: mỗi thẻ (VM, host, datastore, máy chủ, CI cluster) có một câu kết luận + một pill; thẻ CI cluster không còn hai mức trái nhau.
- [ ] Cổng Owner: link sự cố mở được; chọn hệ thống vẫn còn kết luận.
- [ ] Dự án → "Soạn tờ trình" mở form tờ trình điền sẵn dự án.
- [ ] Đợt thanh toán lọc "Đã thanh toán" không còn "0 đợt chưa thanh toán · AN TOÀN" khi còn đợt quá hạn.
- [ ] Cài đặt: menu con có 4 nhóm; trang Nguồn không còn bảng vCenter lặp.
- [ ] pytest pass; ui_audit 1440 + 390 các route đụng tới; test_report_center pass; routes / owner access test pass.
