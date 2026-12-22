# CHALLENGES — QN
## Gate 1 (Fable 22/12): PASS WITH CONCERNS
- F1 [Major] D3 nới quá mục tiêu, yếu luật 2 lượt, dồn Task → Accepted: chỉ vượt nghỉ do thiếu quyền / chưa đồng bộ; bỏ D4.
- F2 [Major] pod web chết, giao diện hỏi mãi → Accepted: `deadlineSeconds`, `skipped` = xong có lý do.
- F3 [Minor] đua chỉ hở trên SQLite → Rejected: chỉ dev / test. F4 [Minor] so note → Accepted: hằng `FIXABLE` + test.
- F5 [Minor] kết nối DB pod web → chấp nhận, ghi PLAN. A1 (pod web tới vCenter) đúng vì `sync-all` chạy ở đó. A3 → Accepted.

## Gate 2 (Fable 22/12): PASS WITH CONCERNS (6 Minor)
- F1 bấm tay kéo dài nghỉ `UNSYNCED` → Accepted: dòng này bị xoá khi mọi vCenter đã đồng bộ (cả lịch thường).
- F2 lỗi ngoài `_timed` không ghi `job_runs` → Rejected: cạn pool thì cũng không ghi được, giao diện có hạn chờ. F4 kiểm dạng `runId` → Rejected: truy vấn có tham số, chỉ admin.
- F3 một lần hỏi lỗi là dừng → Accepted: `uiFollowRun` chịu 4 lần liên tiếp. F5 thông báo sống mãi → Accepted: hiện một lần. F6 → Accepted: test khoá + audit.
- Q1 bấm liên tục quét nối tiếp → chấp nhận: mỗi lần 1 Task / vCenter, tuần tự, chỉ admin; nêu trong PR.
