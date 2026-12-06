# CF-C1: kết luận một câu cho mọi loại thẻ đối tượng
## Mục tiêu
Thẻ VM, datastore, máy chủ vật lý và CI mở bằng một câu kết luận + một pill như thẻ host; thẻ CI cluster chỉ một mức.
## Bối cảnh
- PLAN-critique-fix2.md PR-C (C-1, DC1, DC4); CHALLENGES C-34. Critique R-entity: chỉ host có kết luận (entity.js ~202-205); thẻ CI cluster hiện pill sự kiện CẢNH BÁO cạnh điểm sức khoẻ VƯỢT NGƯỠNG (entity.js ~142, health_score.js ~27); datastore 75,5 % không pill; "Mảng lưu trữ" / "Volume / LUN" "—" không lý do.
- Backend: `backend/app/services/entities.py` (host có `overall` ~369; VM ~411; máy chủ ~487; datastore ~536-559 chỉ `usedPct`). Mức datastore phải lấy từ hàm sẵn có ở `backend/app/infra.py` (cùng ngưỡng `alert_rules`), không viết ngưỡng mới.
- Quy tắc 5, 6 (4 mức glyph + nhãn, `uiVerdict` / `uiPill`), 7 (escape), 12. Skill web-layout.
## Phạm vi
- Sửa: `frontend/js/views/entity.js`, `backend/app/services/entities.py` (thêm `level` cho datastore, và cho VM / máy chủ chỉ khi đã có sẵn dữ liệu mức ở backend), test backend tương ứng (file test entities sẵn có), CSS cuối `frontend/css/modules.css` nếu cần (đọc lại file ngay trước khi sửa — task khác cũng thêm ở cuối).
- KHÔNG: health_score.js (chỉ gọi hàm có sẵn), executive.js, owner_portal.js, ui.js.
## Yêu cầu
1. Mỗi loại thẻ: `uiVerdict` (hoặc đúng mẫu đang dùng cho host) — mức = xấu nhất của các mức đã có trên thẻ (sự kiện mở `openWorst`, datastore `level`, backup / nghẽn / cấu hình nếu thẻ có), câu nêu mảng kéo xuống; tất cả ổn → AN TOÀN với câu ngắn; không có dữ liệu → không pill (DC4).
2. Thẻ CI cluster: một pill (xấu nhất sự kiện / điểm sức khoẻ), dòng phụ "Sự kiện: <mức> · Điểm sức khoẻ: <điểm>/100 <mức>", bỏ pill thứ hai mâu thuẫn.
3. Datastore: pill mức cạnh % dùng; ô "—" ghi lý do ngắn ("chưa khai nguồn storage" / "không ghép được volume").
## Tiêu chí
- [ ] `cd backend && python -m pytest tests -q -k "entit or datastore"` pass, có test `level` datastore với số liệu cụ thể.
- [ ] Demo :8765: mở thẻ VM, host, datastore, máy chủ, CI cluster (qua Ctrl K hoặc `#/entity?type=…`) — mỗi thẻ một kết luận + một pill; ui_audit / đo 390 không cuộn ngang; `node --check`, pyflakes.
