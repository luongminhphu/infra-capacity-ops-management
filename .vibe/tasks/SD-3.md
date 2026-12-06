# SD-3: Sửa sau Gate 2 (C-62..C-68)
## Mục tiêu
Sửa mốc so và nhãn trong `owners/inventory.py` + route theo `.vibe/CHALLENGES-system-diff.md` mục Gate 2.
## Phạm vi
- Được sửa: `backend/app/owners/inventory.py`, `backend/app/routers/owners.py` (route report.xlsx), `backend/app/excel_systems.py` (chỉ nhãn reason None), `backend/tests/test_system_diff.py`, `docs/huong-dan-chi-tiet.md` (đoạn so sánh).
- KHÔNG sửa: review.py, models.
## Yêu cầu
1. C-62 + C-65 `_baseline` tự động: ngày đầu chu kỳ hiện tại = `date(y, ((m-1)//months)*months+1, 1)` với `months` như `review.period_label` (dùng `get_settings().review_period_months`, kẹp 1..12; nếu cần thêm helper nhỏ trong inventory, không sửa review.py). Ứng viên: kỳ gốc có `review.today_vn(opened_at) < ngày đầu chu kỳ` (opened_at UTC naive), sắp opened_at desc, id desc; chọn kỳ đầu tiên mà `campaign_ids` khác rỗng và có ít nhất một ReviewItem (truy vấn EXISTS / `.first()` mỗi ứng viên — số kỳ nhỏ, dừng ở kỳ đầu tiên đạt). Chọn tay theo nhãn giữ như cũ.
2. C-63: `partial = base.batched and base.status != "closed"`. `baselineMissing = partial and not rs`. Khi không partial, hệ thống không có item: mọi VM là added (diff new / newMoved).
3. C-64: newMoved = ci_id của VM added có trong item của mốc với `system_id IS NOT NULL` (một truy vấn theo lô, không lọc phạm vi; đúng cả khi item thuộc hệ thống khác). Khớp tên cho item ci_id NULL giữ như cũ nhưng chỉ trong phạm vi (đủ). Đảm bảo VM có trong mốc ở chính hệ thống này không bị đánh dấu.
4. C-67: dòng removed có ci_id NULL → `reason: None`; Excel nhãn "Đã bỏ" (GONE_LABELS.get mặc định đã có — kiểm lại).
5. C-66: route: `compare` là nhãn và kết quả `baseline is None` → `HTTPException(404, "Không có kỳ rà soát <nhãn>.")` (escape không cần — JSON).
6. Tài liệu: mốc = kỳ gần nhất mở trước chu kỳ hiện tại và có dữ liệu; nhãn không tồn tại → 404; kỳ hiện tại mở lâu vẫn so với kỳ trước.
## Tiêu chí hoàn thành
- [ ] Test mới: (a) kỳ 2026-H1 + kỳ nhãn tự đặt "DOT2-2026" mở trong chu kỳ hiện tại → mốc 2026-H1; (b) hệ thống S9 tạo sau mốc đầy đủ → mọi VM diff "new", baselineMissing False; mốc batched chưa đóng → baselineMissing True; (c) owner scope: VM chuyển từ hệ thống ngoài phạm vi vẫn "newMoved" (giống file toàn bộ); (d) kỳ batched trống mới hơn bị bỏ qua, chọn kỳ cũ có item; (e) route nhãn không tồn tại → 404; (f) dòng Đã bỏ có IP khi monkeypatch nguồn IP (xem `vm_ip.py` hàm nội bộ để patch).
- [ ] Test cũ trong `tests/test_system_diff.py` vẫn pass (sửa kỳ vọng nếu đổi do C-63, ghi lý do).
- [ ] `cd backend && python -m pytest tests -q -k "owner or system or review or mail or report_center" -p no:warnings` pass; pyflakes các file nguồn sạch.
