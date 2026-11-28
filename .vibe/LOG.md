# LOG
- 2026-11-27: Bắt đầu tính năng Tổng hợp tài sản & license. Viết PLAN, gọi Gate 1.
- Gate 1: 6 Major + 2 Minor, chấp nhận hết; chờ người dùng quyết SQL Server / Windows client / quyền sử dụng.
- 2026-11-28: người dùng trả lời 3 câu; SQL Server còn chờ quyết định nguồn (Sophos XDR Data Lake cần ngoại lệ POST).
- 2026-11-28: Gate 1 vòng 2: 1 Blocker (edition SQL) + 5 Major + 3 Minor, chấp nhận hết. Giao T-01; viết sẵn T-02.
- 2026-11-28: T-01 xong, Opus kiểm: 55 test endpoint/sophos pass, pyflakes sạch; Opus thêm EpSoftware vào orphans.py. Gate 2 T-01 đang chạy; giao T-02 song song (khác file).
- 2026-11-28: T-01b xong (80 test pass). T-04 code xong, chờ T-03 để ui_audit + test_report_center. Commit WIP lần 2 bị classifier chặn — chờ người dùng.
- 2026-11-28: /simplify 4 agent → T-05 (11 mục, 3 sửa lỗi nhãn / retry / giờ in). Deferred: xem T-05.
- 2026-11-28: T-03, T-05 xong. Kiểm: full pytest 1286 passed / 5 skipped (sau T-05, theo Sonnet; Opus chạy lại 120 test liên quan pass), ui_audit 1440 + 390 sạch, security review không có lỗi chặn. Người dùng duyệt merge.
- Deferred (ghi PR): valid_to cho VMware/WS trong assess; đổi tên helper bỏ gạch dưới; coverage theo P01; chạy song song 2 truy vấn XDR; seed_rule_sets mỗi lần đọc; gaps license tắt lọc theo chuỗi; builder ghi đè attrs.sophos khi 2 agent / VM; XDR chưa đối chiếu tài liệu Sophos + role Read-Only.
