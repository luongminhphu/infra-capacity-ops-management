# CHALLENGES — OV
## Gate 1 (Fable 22/12): PASS WITH CONCERNS
- F1 [Major] `[] /vmfs/volumes/…` không được bảo vệ → Accepted: D2 bỏ tiền tố, bảo vệ trên mọi datastore của VM.
- F2 [Major] hợp tập giấu `layoutEx` cũ, delta nhánh snapshot khác lọt → Accepted: D2b `blocked`.
- F3 [Minor] extent `-s001` → Rejected: ESXi không chạy VM từ 2gbsparse; thêm hậu tố lại làm đĩa tên `x-s001` + `-flat` tách nhóm.
- F4 [Major] `blocked` theo tên khoá datastore vô thời hạn → Accepted (a): không `blocked`, ánh xạ đường dẫn.
- F5 [Minor] chỉ `VirtualDisk` → Accepted. F6 [Minor] prune blocked im lặng → Accepted: ghi `note`, hiện ở *Ghi chú*.
- F7 [Minor] demo tự khớp → Accepted: snapshot + ctk trong demo, ca thật ở test client. Q2 FCD → bỏ đĩa có `.vmfd`. Q1, Q3, A1–A4 → chưa kiểm, ghi PR.

## Gate 2 (Fable 22/12): PASS WITH CONCERNS
- F1 [Major] VM đăng ký nhưng tắt mà có swap / khoá / log mới = nơi khác đang chạy → Accepted: chỉ nới cho VM đang bật (`runningDirs`).
- F2 [Minor] đường dẫn ánh xạ nới luật ở datastore khác → Accepted: `runningDirs` chỉ lấy `vmPathName` gốc.
- F3 [Minor] `blocked` nghỉ đủ 7 ngày → Rejected đổi: thử lại mỗi ngày = Task mỗi ngày trên datastore bị chặn lâu; đếm *Ghi chú* tuần đầu sau deploy (ghi PR).
- F4 [Minor] note cũ → Accepted: chỉ trong 1,5 chu kỳ. F5 [Minor] UPDATE từng datastore → Accepted: gom.
- Q1, Q2, A1, A2 → chưa kiểm được trong cloud, ghi PR.
