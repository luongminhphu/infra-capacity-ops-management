# CHALLENGES — HD
- Gate 1: 0 Blocker, 4 Major, 3 Minor, nhận cả → quyết định ghi ở PLAN.md mục *Sau Gate 1* (C-01…C-07).
- Gate 2 HD-1: PASS WITH CONCERNS, 0 Blocker, 2 Major, 4 Minor.
  - F1 dryRun không kiểm trùng SN: Accepted, dryRun chạy đúng hàm ghi rồi rollback, đề xuất SN đang có chủ ra khỏi chọn tất cả.
  - F2 nhập Excel giữ SN đã có ở dòng khác của file: Accepted, không giữ SN đó.
  - F3 hoàn tác lần cũ đụng ô của lần mới: Accepted, ô đó được giữ.
  - F4 hoàn tác vướng trùng SN thì 409 cả lần: Rejected, thông báo nêu thiết bị đang giữ, sửa rồi bấm lại được.
  - F5, F6: giao HD-2. A2: khoá theo thứ tự id.
  - Q1 `apply-measured` vẫn đổi SN dòng `sn:`: giữ như trước, thao tác một thiết bị, người dùng tự chọn từng trường.
  - Bỏ qua một giá trị thì giá trị kia hết bị coi là lệch nguồn.
