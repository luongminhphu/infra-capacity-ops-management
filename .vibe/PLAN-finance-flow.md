# Mục tiêu
Một khoản chi (Opex / Capex) đi trọn chuỗi tờ trình → hợp đồng → đợt thanh toán → chứng từ với ít thao tác nhất: mỗi màn hình nói đúng bước kế
và có nút làm bước đó, dữ liệu mang sang bước sau, chứng từ đã tách gắn một lần cho cả đợt.
Nguồn: `/impeccable critique` Tài chính 07/12/2026 (`.impeccable/critique/2026-12-07T10-44-09Z__…` 22/40; lần 2 `2026-12-07T13-15-03Z__…` 25/40).
Chủ sản phẩm chọn: tự động hoá chuỗi trước; phạm vi P0 + P1 + P2 + vỏ app; thêm *Hồ sơ khoản chi* và *Bước tuỳ chọn theo ngưỡng tiền*;
ưu tiên *trạng thái khớp nhau*; đợt của hợp đồng chưa ký *hiện, không báo*.

# Ngoài phạm vi
- Giải pháp & báo giá: không thêm liên kết / nút (chủ sản phẩm dùng riêng); chỉ đọc mã gói báo giá đã có của khoản chi.
- Sao chép file tờ trình / báo giá thành bản mới trong Hồ sơ chứng từ (dùng liên kết tới file sẵn có).
- Kế hoạch năm sau, Cải tạo, Nhập Excel: không đổi.

# PR1 (#300, đã merge) — quyết định còn hiệu lực
- Giá trị hợp đồng `contracts.value_amount` (VND sau VAT, CHECK ≥ 0, NULL = theo ngân sách sống); `contract_value()` = `value_amount` nếu > 0, không thì ngân sách; điền sẵn chỉ từ báo giá có VAT / tờ trình `approved` cùng dòng; `PUT /contracts/{code}/value` (approver, mọi trạng thái, audit); 0 → 400 (C-03, C-06, C-11, C-19, C-20, Q1, Q4).
- Bước hợp đồng = một bảng luật `workflow.contract_step(c) → {key, label, action, role}`; `_next` nhánh hợp đồng gọi nó; đếm bước ở backend `GET /spend/contracts/steps` (D2, C-08, C-10).
- Lịch đợt mẫu `POST …/payments/plan` (editor): `full` / `split` / `cycle`; chia % dùng chung `_apply` (ROUND_HALF_UP, đợt cuối nhận phần dư); `one_time` / Capex chỉ `full` / `split`; đợt ≤ 0 → 400; `value` khác giá trị hiện có → 409 (D4, C-09, C-12, C-14).
- Gắn hàng loạt `POST …/payments/{pid}/documents/attach-items` all-or-nothing, khoá đợt, Σ > 100 MB → 413, không tick `done` (người xác nhận từng dòng); bước `docs` → "Liên kết hồ sơ chứng từ đợt N · HĐ" (D5, C-01, C-05, C-17, C-18, C-21).
- Khung hợp đồng: thanh bước của khoản cha + khối Liên quan; tờ trình đã duyệt → "Tạo hợp đồng" (`ProposalContract`); mọi mã chứng từ qua `spCodeLink(kind, code)`; điều hướng bằng helper chờ render, không `setTimeout` (D3, D6).

# Ràng buộc & quyết định (PR2) — mâu thuẫn với CHALLENGES-finance-flow.md thì theo CHALLENGES
- D7 — **Bước tuỳ chọn theo ngưỡng tiền**: `SpendSettings.proposal_required_from`, `quote_required_from` (VND, 0 = tắt). Ngân sách dòng ≥ ngưỡng → bước bắt buộc (là bước hiện tại, chặn bước sau). Sửa ở Chi phí → Quản trị (admin). Luật chi tiết: C-02.
- D8 — **Hồ sơ khoản chi**: trang `#/budget/item?k=opex|capex&c=<mã>`; `GET /api/spend/workspace/{kind}/{code}` (viewer) một nguồn số: dòng + `workflow` + tờ trình + mã gói báo giá + hợp đồng (giá trị, bước D2) + đợt (trạng thái, chứng từ thiếu) + hồ sơ chứng từ liên kết. Mỗi khối có trạng thái và đúng một nút chính (mở khung / hộp thoại sẵn có). Khung Opex / Capex có "Mở hồ sơ khoản chi". Số truy vấn cố định (dùng chung hàm dựng `_detail`, C-07).
- D9 — P2: thanh công cụ Opex 390 px không cắt nút, chip lọc xếp ngang cuộn được, ô nhập / nút cùng hàng cao bằng nhau (cuối `modules.css`), tiêu đề hộp thoại không nhảy h2 → h4. (Ô `contractRef`: theo D13.)
- D10 — **Đợt chưa đến bước**: đợt `pending` của hợp đồng chưa đến bước thanh toán không tính "thiếu hồ sơ" ở đâu (`_global_counts.missingDocs`, Inbox, kết luận Đợt thanh toán); `requiredMissing` vẫn trả, hàng ghi "Chưa đến bước", tone trung tính. Vẫn tạo / sửa / lập lịch được. "Đến bước": C-23.
- D11 — **Thanh bước một chiều**: mọi bước sau bước hiện tại hiện `todo`; bước hiện tại = bước chưa xong đầu tiên (C-26).
- D12 — **Kết luận Hồ sơ chứng từ** theo số đợt đang chờ chứng từ (chỉ hợp đồng đến bước); không AN TOÀN khi còn đợt chờ.
- D13 — **Mã hợp đồng trên Opex suy ra** từ hợp đồng đã gắn (link); ô `contractRef` chỉ đọc khi có giá trị cũ và không có hợp đồng gắn. Nhập Excel giữ cột.
- D14 — **Gắn tài liệu đã tách = liên kết**: gắn (hàng loạt và từng dòng) thêm `DocLink` nếu chưa có, idempotent, cùng commit (đối tượng: C-25).
- D15 — **Khung đợt thanh toán**: bấm một đợt (trang Đợt, Inbox, bước tiếp) mở khung: đầu khung = hợp đồng + dòng Opex / Capex (link) + số tiền / hạn / trạng thái; checklist (`payRender` cho một đợt); tài liệu đã tách khớp + gắn hàng loạt; nút chính theo bước (Nộp hồ sơ / Ghi nhận thanh toán). Hàng đợt có nội dung hợp đồng; bỏ lặp "Đợt 1 · Đợt 1".
- D16 — **Mẫu đầu khung** cho mọi khung chi tiết Tài chính (Opex, Capex, hợp đồng, đợt, tờ trình, hồ sơ): [nút chính] [phụ] … [⋯ menu: Xoá…], một helper dùng chung (`spActionsHtml` hoặc tương đương).
- D17 — **Vỏ app**: số đếm trên rail ≥ 11 px (`base.css`), không vỡ ở 390 px (tab đáy).
- D18 — (Chủ sản phẩm, 07/12) Editor được nhập giá trị hợp đồng khi tạo / khai lịch; approver vẫn sửa được. Giữ hành vi hiện tại.
- Quy tắc áp dụng: 4, 5, 6, 7 (endpoint mới chọn quyền Chi phí rõ), 9 (không có danh sách VM), 10 (không file xuất mới), 11 (test số liệu), 12, 13 (`api.*`, chạy `gen_api_client.py`).

# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] (Chủ sản phẩm, 07/12) `/impeccable critique` Tài chính lần tới ≥ **36/40** (lần trước 25: Nielsen 3,3,3,2,2,2,3,2,2,3); vươn tới **40/40**, mọi tiêu chí mức 4. Khoảng trống + task: `.vibe/GAP.md`.
- [ ] `pytest tests -q -m "not slow"` pass. Test số liệu: `contract_step` mọi trạng thái, lịch đợt `split` 30/70 của 100.000.001 đ (30.000.000 + 70.000.001), `cycle` quý cho 12 tháng (4 đợt, hạn đúng), bulk attach 2 cặp ok + 1 cặp sai (PR1, đã đạt); ngưỡng D7 (ngân sách 99 / 100 / 101 triệu với ngưỡng 100 triệu); workspace: số truy vấn cố định khi 1 và 5 hợp đồng.
- [ ] `ctVerdict` trên demo có hợp đồng nháp → không còn "AN TOÀN".
- [ ] `check_api_usage.py` OK; `api_client.js` khớp generator.
- [ ] `ui_audit.js` 1440 + 390 cho `#/contracts`, `#/budget/opex`, `#/budget/item?...`, `#/docbundles`: không lệch hàng / cắt chữ / cuộn ngang.

# Task PR2
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| F-11a | D10 + D12 theo C-23 / C-24: biểu thức "đến bước" dùng chung; missingDocs / tone thiếu hồ sơ / nhãn requiredMissing / kết luận Hồ sơ chứng từ | — | Cao | done |
| F-11b | D11 theo C-26 + Gate 2 F3: `contract_step` dùng `reached` (HĐ nháp đã trả → bước nộp / trả) | F-11a | TB | done |
| F-11c | D14 theo C-25 (liên kết hợp đồng khi gắn) | F-11a | Cao | done |
| F-12 | Ngưỡng D7 theo C-02 | F-11b | Cao | done |
| F-13 | Khung đợt D15 + D13 theo C-27 | F-11c | TB | done |
| F-14a | Hồ sơ khoản chi backend (endpoint + test số truy vấn) | F-12, F-13 | Cao | done |
| F-14b | Hồ sơ khoản chi frontend (trang, routes, nút mở) | F-14a | TB | done |
| F-15 | P2 + polish + D16 + D17 | F-14b | TB | doing |
| G-1 | Chặn mất dữ liệu: xác nhận đóng / rời khi chưa lưu, Esc trả focus (GAP.md §3) | F-15 | Cao | todo |
| G-2 | Kiểm form tại chỗ, 409 giữ dữ liệu + "Mở bản mới nhất" | G-1 | TB | todo |
| G-3 | "Đã …" trong dòng trạng thái + Hoàn tác (ngừng khoản, ghi nhận thanh toán) | G-2 | TB | todo |
| G-4a | Thuật ngữ + ⓘ + trạng thái rỗng: Ngân sách / Kế hoạch / Nhập Excel | G-3 | Thấp | todo |
| G-4b | Thuật ngữ + ⓘ: Hợp đồng / Đợt / Tờ trình / Hồ sơ | F-13, G-4a | Thấp | todo |
| G-5 | Bộ lọc nhớ được (hash + uiPref), Opex dùng uiListKeys / uiPaneOrDialog | G-4a | TB | todo |
| G-6 | Tờ trình: danh sách → khung chi tiết | F-15 | TB | todo |
| G-40 | Phần thêm để lên 40/40: X-1..X-12 + spike S-1 trong `.vibe/GAP.md` §4 (Gate 1 trước khi code) | G-6 | Cao | todo |
| F-16 | Tạo dữ liệu demo đủ Opex / đợt / hồ sơ trước critique; Gate 2, /simplify, /security-review, docs, critique lại | tất cả | — | todo |
