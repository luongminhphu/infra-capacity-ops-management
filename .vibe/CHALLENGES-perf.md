# Gate 1 — PLAN-perf (Fable, 01/12): BLOCK riêng bước 3
- F1 Blocker cache 15 phút vs poll 60 phút → Accepted: bước 3 (Q-02) Deferred tới khi có số đo p95 (F4); nếu làm thì request miss tự ghi dưới khoá như Inbox.
- F2 Major huỷ cache thiếu đường ghi → Deferred cùng Q-02 (dùng "phiên bản dữ liệu" chung, không rải invalidate).
- F3 Major leader ghi đè lần huỷ → Deferred cùng Q-02 (computed_at = lúc bắt đầu tính + mốc huỷ).
- F4 Major chưa đo, dr.report tính hai lần → Accepted: Q-00 đo trước (histogram observability trên demo nhân số VM), Q-02 chỉ cho endpoint còn chậm.
- F5 Major DR nhắm sai chỗ + đổi catalogClients → Accepted: đo từng đoạn; tối ưu system_members; catalogClients giữ nguyên số.
- F6 Major cache trình duyệt qua lần đăng nhập lại → Accepted: xoá ở onApiUnauthorized + finishLogin; lỗi nền xoá mục.
- F7 Major onFresh ghi đè thao tác → Accepted: chỉ vẽ lại khi route còn nguyên, không có hộp thoại mở / ô đang focus trong mount; không thì hiện "Có số liệu mới — Làm mới".
- F8 Minor so khác + non-GET → Accepted: bỏ trường thời gian khi so; loại trừ /me/prefs, /dr/simulate, /ai/*.
- F9 Minor brief tham số / điểm hôm nay → Deferred cùng Q-02.
- F10 Minor LIKE không còn; entity cần cả đồ thị → Accepted: bỏ mục LIKE; entity lọc CiLink trong SQL, test so từng trường với report().

# Gate 2 (Fable, 01/12): PASS WITH CONCERNS
- F1 Major generated_at làm Trang chủ vẽ lại → Accepted (thêm vào khoá thời gian).
- F2 Minor VM hai hosted_on: entity khác report → Deferred (hiếm: trùng tên không uuid; entity hợp lý hơn).
- F3 Minor FastJSON chưa test tầng route → Accepted (test so với jsonable_encoder trên 3 báo cáo).
- F4 Minor hash có ?query; nút Làm mới Trang chủ đọc cache → Accepted (so phần trước "?", fresh bỏ qua cache).
- F5 Minor member_of truy vấn hai lần → Accepted.
- F6 Minor apiCached chưa test tự động → Deferred (repo không có test JS; đã đếm request bằng Playwright cho Điểm sức khoẻ).
- Q1 DR system_members → Rejected bằng số đo: get_latest_combined 2 ms nhờ cache theo run; chỗ nặng là serialize (đã sửa).
