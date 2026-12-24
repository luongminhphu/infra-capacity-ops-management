# CHALLENGES
Gate 1 vòng 1 (24/12/2026): PASS WITH CONCERNS, không Blocker.
- C-01 [Major] D5: `executive_overview` gọi `resource_history`, `list_xlsx` gọi `list_assets` như hàm → Accepted: người gọi dùng hàm dựng dict, chỉ handler bọc FastJSON.
- C-02 [Major] D5: `FastJSON._default` 500 với kiểu lạ → Accepted: kiểu lạ rơi về `jsonable_encoder`; so body bằng byte, thêm lượt có bộ lọc Owner và OME demo.
- C-03 [Major] D1: chưa đo RSS ở pod worker → Accepted: đo đỉnh RSS vòng nền trên DB 2,1 GB; ngưỡng qua Settings `GC_GEN0_THRESHOLD` (0 = mặc định Python).
- C-04 [Minor] D4 → Accepted: bỏ qua commit khi `in_nested_transaction()`; `bk_catalog` không đụng.
- C-05 [Minor] D2 → Accepted: giữ lọc cụm rỗng, hai nhánh cùng kiểu.
- C-06 [Minor] D3 `lru_cache` xoay vòng / phình → Accepted: bỏ cache, image mang danh sách đã parse trong phiên; hàm vẫn nhận chuỗi JSON.
- C-07 [Minor] T-02 CSS ghép động → Accepted: đã dò theo tiền tố, chỉ xoá class không có tiền tố ghép.
