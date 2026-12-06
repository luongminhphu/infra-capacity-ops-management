# CF-C4: Kết luận Điều hành gộp mảng ngoài cluster / hệ thống
## Mục tiêu
Kết luận chung trên web Điều hành tính cả sự kiện hạ tầng không gắn cluster / hệ thống (VCSA, pool NetBackup, chứng chỉ TLS…) và nguồn mất kết nối, theo "mức xấu nhất mọi mảng".
## Bối cảnh
- PLAN PR-C (C-7, DC2 đã thay bằng C-31). KHÔNG dùng `/api/inbox` (C-31: khác theo người xem, không lọc vCenter, đếm trùng).
- `backend/app/healthscore/service.py::report` (đọc `ops_event_open`, gom vào cluster / hệ thống), `/api/health-score` (`routers/health_score.py`, có owner scope). Trạng thái nguồn: `/api/sources/status` đã tải ở `app.js::renderSourceStatusChips` (dùng lại dữ liệu đó nếu có biến lưu, không gọi lần hai nếu tránh được).
- Frontend: `frontend/js/views/executive.js::execScoreVerdict` / `renderExecutiveBriefCard` (PR-A). Khi lọc một vCenter: bỏ khối ngoài và nguồn (giống điểm hệ thống).
- Quy tắc 5, 6, 7, 11, 12.
## Phạm vi
- Sửa: `healthscore/service.py` (thêm khối `outside: [{source, level, count, sample}]` — sự kiện mở không thuộc CI nào của cluster / hệ thống đã gom; theo owner scope như phần còn lại), test healthscore sẵn có, `frontend/js/views/executive.js`, có thể `app.js` (chỉ để giữ lại kết quả sources status vào một biến dùng chung).
- KHÔNG: entity.js, health_score.js trừ khi bắt buộc (nếu bắt buộc, báo lại), owner_portal, inbox.py.
## Yêu cầu
1. Backend `outside`: chỉ mức warn / bad / crit; nhãn nguồn theo `inbox.SOURCE_LABELS`; không trùng sự kiện đã tính vào cluster / hệ thống. Test với số cụ thể: 1 sự kiện crit không có CI + 1 sự kiện warn thuộc VM của cluster → `outside` chỉ có mục crit.
2. Frontend: `execScoreVerdict` thêm `outside` + nguồn `error` / `stale` (khi vc = all) vào phép xấu nhất; câu kết nêu mảng kéo xuống ("VCSA vc1: VƯỢT NGƯỠNG" / "2 nguồn mất kết nối"); nhãn "Kết luận chung (capacity + điểm sức khoẻ + hạ tầng khác)" khi có.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests -q -k health` pass (test mới).
- [ ] Demo :8765 Trang chủ → Điều hành: kết luận nêu mảng ngoài cluster nếu demo có; chọn một vCenter → không tính khối ngoài. `node --check`, pyflakes, ui_audit home/leader 1440 + 390.
