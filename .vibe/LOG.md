# LOG
- 20/12 DB plan (thread chỉ đọc, đo demo), Gate 1 vòng 1 BLOCK (C-01) → sửa D1 khung 6 giờ, D5 hoãn. Chủ SP chọn: bật thưa 4 lần/ngày, giờ 45 ngày.
- 22/12 T-00 số thật HSC (2,2 GB, 1 350 VM) → D8, D9, `snapshots_full=0` tắt được. Tới lượt code (coordinator).
- 22/12 Gate 1 vòng 2 PASS WITH CONCERNS: C-11…C-15 accepted, Q1 rejected.
- 22/12 T-01 commit 5fe4839, Gate 2 PASS WITH CONCERNS → C-16…C-21 + Q1 sửa cùng T-02. T-02 (Sonnet) xong, 38 test retention pass; full baseline 3372 pass.
- 22/12 T-02 Gate 2 PASS WITH CONCERNS → C-22…C-26 sửa. T-03 (Sonnet) xong; Opus đổi VN_OFFSET → timeutil.to_vn_date; 215 test liên quan pass.
- 22/12 T-03 Gate 2 PASS WITH CONCERNS → C-27…C-32 sửa; T-04 (Sonnet) xong, ui_audit 1440/390 sạch, commit 010f993.
- 22/12 /simplify (4 góc): sửa — level từ API (một thang mức), to_iso_utc, metrics chỉ trả more khi có ngân sách (bỏ pop), thin_victims nhận keep, tải song song + lưu ngưỡng chỉ tải lại khung, so sánh override một lần. Chưa sửa (ghi PR): Spec field thay nhánh snapshots_full (4 chỗ), đếm thưa bằng SQL window / cache, cache Inbox database theo max(at), helper giải mã counters job_runs, uiChartBase (gộp nông), GIB dùng chung.
