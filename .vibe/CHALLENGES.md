# CHALLENGES — Tổng hợp tài sản bấm được + Tuân thủ (09/12)

## C-01 [Major] items không bảo đảm cùng phép tính với build (Gate 1 F1)
- Quyết định: Accepted → D1 (hàm thu dòng dùng chung, total, test số > 0 mỗi họ khoá). C-03.
## C-02 [Major] Sophos pending một phần làm Tổng hợp tài sản báo "không đồng bộ được" (F2)
- Quyết định: Accepted → D5, C-01 (task).
## C-03 [Major] Mục Inbox biến mất một vòng khi thêm nguồn (F3)
- Quyết định: Rejected (a) — hiếm, admin chủ động; ghi D5. Sophos thêm mục pending > 6 giờ: Accepted.
## C-04 [Minor] Truy vấn chung, đặt lại bộ lọc dc-assets, encode, storage hai đích, osText rỗng (F4–F6)
- Quyết định: Accepted → D2, D4, D5. Danh sách dài: lọc tên / IP trong hộp thoại (Q2).
## C-05 [Major] Gate 2: ep lệch con số (alive vs alive+stale), ep / sw thiếu IP, tên agent bị thay, mã thô (F1–F3, F5)
- Quyết định: Accepted → C-05 (tham số `state`, IP qua vm_ip.attach, nhãn tiếng Việt, `limit`, bỏ phản hồi trễ, test so với build).
## C-06 [Minor] Sophos pendingSince theo firstSeen của agent (F4)
- Quyết định: Deferred — chỉ lộ khi sổ CI chưa dựng lại sau lần đồng bộ đầu (bước cmdb chạy ngay sau sync ở leader); sửa đúng cần cột "lần đọc đầu" trên ep_source_state. Làm khi có báo nhầm thật.
