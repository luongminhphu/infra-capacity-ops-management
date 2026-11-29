# Mục tiêu (người dùng 30/11)
Làm lại báo cáo PDF Sizing cho dự án mới: **3–4 trang**, lập luận chặt (nhu cầu → giả định → tính toán → phương án → khuyến nghị), có hình minh hoạ, **đề xuất tối ưu góc nhìn hạ tầng** (thẻ + hình Hiện tại → Sau khi tối ưu, dùng chung với Capacity). Chạy SAU Capacity R-09 (dùng helper chung) — song song được với Backup nếu không đụng file chung.

# Hiện trạng (khảo sát 30/11, `scratchpad/szrpt/`)
- Hai bản cùng khung `report_sizing_full.render_full_html`: đầy đủ 8–10 trang, rút gọn 4 trang (trang 3 trống ~70 %, không hình). 10 mục + 2 phụ lục.
- Lỗi lập luận: (1) "Lý do chọn" tự mâu thuẫn ("điểm cao hơn" nhưng phương án khác điểm cao hơn — `sizing.py:528-536`); (2) phương án rẻ hơn 11 % thua vì "ít host trước" mà không lượng hoá chi phí mỗi host; (3) cấu hình tham khảo ít license hơn (96 vs 144 core) chỉ là "Lưu ý"; (4) waterfall thiếu cột N+1 / làm tròn; (5) ba mẫu số khác nhau không nói; (6–9) trục / chú giải / trang trống; (10) "báo giá gửi kèm" khi không có; (11) bản tận dụng tin cờ `n1Ok` từ UI.
- Lập luận thiếu: nguồn tăng trưởng, vì sao N+1, overcommit không ảnh hưởng mà chiếm chỗ, căn cứ 80 %, không có bảng "đề xuất vs rẻ nhất vs ít license nhất", không có một trang nối nhu cầu → giả định → số host.

# Ngoài phạm vi
- Đổi công thức / xếp hạng sizing (`sizing.py`, `sizing_advisory.py` — quy tắc 3 / 11) — CHỈ trừ khi Opus chốt sửa lỗi #1 (chữ "Lý do chọn" sai sự thật) ở tầng chữ (S-C1). Excel Sizing, AI narrative, Hồ sơ giải pháp (chỉ đảm bảo không vỡ).
- License HĐH khách (Windows) — giữ ngoài phạm vi như hiện tại (ghi rõ).

# Ràng buộc & quyết định
- S1: Thay bản **rút gọn** bằng bản mới 3–4 trang ("Bản đề xuất"); giữ bản **đầy đủ** (đầy đủ chi tiết kỹ thuật, sửa lỗi #4–#11 trình bày) — hai lựa chọn hiện có ở UI / Trung tâm báo cáo giữ nguyên khoá (`sizing-full`, `sizing-brief`; `detail=brief` → bản mới). Giữ tham số `mode` new / reuse, `reportOptions` (công tắc mục áp cho bản đầy đủ; bản mới bỏ qua, ghi chú).
- S2 Bố cục bản mới (lấp đầy trang ≥ 85 % — luật chung; test pdfplumber):
  - Trang 1 "Kết luận": khuyến nghị một câu + thẻ số (số host, core / RAM mỗi host, dự phòng khi mất một host đạt?, chứa thêm ~VM, chi phí 5 năm nếu có giá); **sơ đồ khối "Từ nhu cầu tới số host"** (nhu cầu VM → + tăng trưởng → + dự phòng mất host → + vùng an toàn → làm tròn → lắp đặt — waterfall có đủ cột, cùng mẫu số; R-C2 bài học); **sơ đồ kiến trúc** đề xuất (giữ `svg_architecture`).
  - Trang 2 "Vì sao chọn phương án này": bảng + hình so sánh 3 phương án đại diện: **Đề xuất · Rẻ nhất · Ít license nhất** (chi phí 5 năm, số host, core license, CPU / RAM khi mất host, chứa thêm) — lập luận bằng số, nêu rõ quy tắc chọn (thứ tự xếp hạng thật `_rank_key`); giả định chính (tăng trưởng, chia sẻ CPU / RAM, dự phòng, ngưỡng) mỗi dòng có "vì sao" + "nếu sai thì" (dùng `sensitivity`).
  - Trang 3 "Đề xuất tối ưu góc nhìn hạ tầng": thẻ đề xuất (dùng chung Capacity) với hình Hiện tại → Sau khi tối ưu — chỉ số liệu có từ engine: cấu hình tham khảo ít license (`fewer_cores` → core license, chi phí), thêm RAM khi sát ngưỡng (`more_ram`), cân đối CPU / RAM (`_balance` stranded → lý tưởng), core license không dùng (`paddedCores`), phương án TCO thấp hơn (`cheaper_alt_pct`), NUMA / VM không vừa host, thời điểm mở rộng (`projection.expandYear`); không có số → không hình (R-07).
  - Trang 4 (khi cần) "Mở rộng & rủi ro": dự báo số host theo năm + độ nhạy (đường), rủi ro (bảng ngắn), kế hoạch triển khai; danh sách VM → Excel (không in, hoặc tối đa 1 trang).
- S3 Chữ: copy deck S-01 (Opus viết) theo văn phong R-01 §0 (thuật ngữ thay: overcommit → mức chia sẻ, N+1 → dự phòng khi mất một host, headroom → còn chứa thêm, TiB thô / dùng được → giải thích một lần). Sửa câu "báo giá gửi kèm" khi không có giá; "Lý do chọn" chỉ nêu điều đúng (S-C1).
- S4 Bản tận dụng (reuse): tự tính dự phòng khi mất host từ `existing` + nhu cầu (không tin `n1Ok` từ UI) — hoặc nếu tính lại là đổi engine, chỉ hiển thị số % và để mức theo `get_status_for_pct` (Opus chốt ở Gate 1).
- S5 Dùng chung: `proposal_card_html`, `svg_as_is_to_be`, `_exec_compact_css` — đưa sang `pdf_kit` (re-export, quy tắc 12) trong cùng thay đổi; giữ HSC, 4 mức glyph + nhãn, escape, VM kèm IP ở danh sách VM.
- S6 Tests cũ `test_sizing_advisory.py` (id mục, header CMC, công tắc, margin, "Kết luận BOM.", `brief-head`…) — giữ cho bản đầy đủ; cập nhật / thay cho bản rút gọn → bản mới (ghi rõ test nào đổi và vì sao).

# Tiêu chí hoàn thành
- [ ] `tests/test_sizing_report.py` (mới): bản mới 3–4 trang (pdfplumber) cho ví dụ, có giá / không giá, reuse, `no_fit`, HCI; độ lấp ≥ 0,85 mỗi trang trừ trang cuối; số khớp engine (số host, core, chi phí); 3 phương án đúng (rẻ nhất = min TCO, ít license = min core); không từ cấm; hình as-is / to-be số từ engine.
- [ ] `test_sizing_advisory.py` (đã cập nhật có lý do), `test_report_center.py`, toàn bộ pytest pass.
- [ ] PNG trước / sau; Gate 2 có ảnh; gửi người dùng ảnh.

- S7 (Gate 1): áp `.vibe/CHALLENGES-sizing-report.md` S-C1..S-C10 — ghi đè chỗ mâu thuẫn ở S1–S6 (ngoại lệ phạm vi: `_cost_basis` + `_recommendation_text` trong `sizing.py`, có test).

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| S-01 | Copy deck Sizing (Opus) | — | Thấp | todo |
| S-02 | Dữ liệu bản mới: `sizing_brief(result)` thuần — 3 phương án, waterfall đủ cột, giả định + vì sao, đề xuất tối ưu + visual — test | S-01, Capacity R-09 | TB | todo |
| S-03 | Render bản mới 3–4 trang + đưa helper sang pdf_kit + test | S-02 | TB | todo |
| S-04 | Sửa lỗi trình bày bản đầy đủ (#4–#11) + reuse S4 + test | S-02 | TB | todo |
| S-05 | UI chữ ("3–4 trang"), Trung tâm báo cáo, docs | S-03 | Thấp | todo |
