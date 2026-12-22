# OPT — Tối ưu xử lý dữ liệu và kiến trúc (23/12/2026)

# Mục tiêu
Trang Điều hành và job nền nhanh hơn ở quy mô HSC, xuất Excel lớn không làm chậm người khác, bản phát hành mới không bắt tải lại cả giao diện, vòng phụ thuộc giữa các module nhỏ đi. Mọi số liệu hiển thị giữ nguyên từng con số.

# Đo trước khi làm (PostgreSQL 16, 4 vCenter demo, 1.278 VM, 168 host, 6 tháng lịch sử, DB 2,7 GB; HSC thật 2,2 GB, ~1.350 VM)
| Điểm | Trước | Bản thử |
|---|---|---|
| `/api/dashboard/executive` 1 / 2 / 4 yêu cầu cùng lúc | 619 / 1.799 / 5.308 ms | 295 / 508 / 971 ms |
| `/api/changes` lần đầu sau mỗi lần đồng bộ | 1.393 ms, 2 GROUP BY toàn lịch sử mỗi vCenter (~245 ms) | truy vấn chỉ tên chưa ghép: < 1 ms |
| Ghi snapshot VM mỗi vòng đồng bộ | 976 lệnh INSERT (cả vòng 1.400 lệnh SQL) | 4 lệnh (cả vòng ~400) |
| Dọn số đo theo giờ khi không có gì để xoá | duyệt 5,1 triệu dòng, 1,7 giây mỗi giờ | 0,1 ms (theo index sẵn có) |
| Excel backup 7 ngày (286 nghìn ô, ~6 giây) | chạy trong tiến trình web: `/api/infra/summary` 164 → 391 ms, cao nhất 813 | tiến trình riêng: không đổi thời gian tải, web không bị chậm |
| Tải trang lần đầu sau mỗi bản phát hành (20 Mbps) | 2,6 giây, tải lại cả 560 KB JS vì mọi file chung một mã | chỉ file đổi |
| Vòng phụ thuộc import lớn nhất | 171 / 483 module | 67 |

# Ngoài phạm vi (đã cân nhắc, không làm)
- Redis, Rust, bước build frontend, đổi thư viện Excel, phân mảnh bảng: chưa có số đo nào cần.
- Tổng hợp metric bằng SQL thay Python (~2 giây CPU mỗi giờ ở leader, không chạm người dùng), `jsonable_encoder` (15–60 ms), bộ dựng CI / đối soát (~0,9 giây mỗi vòng), 10 người mở cùng lúc các trang 60–170 ms: lợi ích nhỏ hơn rủi ro.
- Đổi tên ~850 lời gọi `_sheet_title` / `_write_rows`… thành tên công khai; tách các hàm 250–300 dòng của capacity / backup: thay đổi lớn, không đổi tốc độ.
- 18 import router → router: gom sau, khi chạm tới từng router.
- Không bảng, cột, index mới; không route mới; không đổi API.

# Quyết định
- D1 (OPT-1) `history.daily_latest()`: `row_number()` theo (vCenter, cluster, ngày VN = UTC+7), sắp `captured_at desc, run_id desc`; vòng Python cũ vẫn giữ nên cluster đổi tên trong ngày vẫn chỉ tính một lần. Dùng cho `get_resource_history` và `trend_history`. Biểu thức ngày: PostgreSQL `date(col + interval)`, SQLite `date(col, '+7 hours')`.
- D2 nhãn vCenter tính một lần mỗi vCenter, không mỗi dòng. Bí danh cluster nhớ theo (run đầu, run cuối, `finished_at`), `LruCache(256)`; run đã xong không đổi nội dung nên không cần hạn; chỉ giữ dict tên cũ → tên mới.
- D3 `_vm_changes`: min / max `captured_at` chỉ hỏi cho VM chưa ghép được, lô 500 tên / uuid.
- D4 `_bulk` (host / VM / cluster snapshot) và INSERT `backup_jobs`: `render_nulls=True`. Bẫy: cột có `default` / `server_default` (vd `datastore` = "UNKNOWN") mà giá trị None thì ghi đúng mặc định đó (mặc định dạng hàm / phía máy chủ: bỏ khoá như cũ). Một helper dùng chung `shared/bulk.py::insert_rows`. Các bảng khác mỗi vòng chỉ 1–12 lệnh: để nguyên.
- D5 `delete_chunked(order=)`: bảng số đo sắp theo cột của khoảng (`start`, `at`) để dùng index; mặc định vẫn `id`.
- D6 (OPT-2) `shared/workers.py::run(fn, *args)`: tách pool tiến trình của PDF ra dùng chung (cùng số worker, cùng hàng chờ, 503 khi quá tải, dự phòng chạy tại chỗ khi worker chết). Excel backup chạy qua đó. Excel sổ CI đọc DB bên trong, 1,1 giây: để nguyên.
- D7 mã `?h=` theo nội dung từng file (tham số mới: pod cũ không biết nên trả `no-cache`, không ghim nhầm); `routes.js` nhận bảng mã của các module nạp sau qua thuộc tính `data-` trên thẻ script. `Cache-Control: immutable` chỉ khi `h` đúng mã của file đang phục vụ.
- D8 (OPT-3) `shared/redact.py` giữ danh sách bí mật + `redact` (`sources` không còn import `observability`); `scheduler` gắn `heartbeat_status` vào `leader.heartbeat` (`leader` không còn import `scheduler`); `_apply_items` của Capex từ router về `spend/capex.py`.
- D9 `scheduler_loop`: các bước phụ khai một danh sách (tên, hàm); một bước lỗi không dừng vòng, thứ tự giữ nguyên.
- D10 `tests/test_architecture.py`: không module nào ngoài `main` / `routers` import router; hai cạnh đã cắt không quay lại.

# Tiêu chí hoàn thành
- [x] OPT-1: JSON history (3 / 6 / 12 tháng × vCenter / cluster × phạm vi), vm-changes, trend, planning giống hệt trước trên PostgreSQL; test SQLite có cluster đổi tên trong ngày, nhiều lần đồng bộ quanh 00:00 giờ VN, cột mặc định khi None; `/executive` 4 yêu cầu cùng lúc ≤ 1,5 giây; INSERT `vm_snapshots` ≤ ceil(n / 1000) mỗi vCenter
- [x] OPT-2: file Excel backup mở được, nội dung ô giống trước; `/api/infra/summary` khi đang xuất ≤ 1,3 × lúc rảnh; đổi một file JS thì chỉ URL file đó đổi; `h` sai hoặc `v` cũ → `no-cache`
- [x] OPT-3: `test_architecture.py` đạt; vòng đo được giảm từ 171; một bước lỗi thì các bước sau vẫn chạy
- [x] mỗi PR: `pytest tests -q`, pyflakes, Gate 2, /simplify, /security-review

# Task (mỗi bước một PR)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|---|---|---|---|---|
| OPT-1 | D1–D5 | Gate 1 | Cao (số liệu capacity) | done (PR #393) |
| OPT-2 | D6–D7 | OPT-1 | TB | done (PR #394) |
| OPT-3 | D8–D10 | OPT-2 | TB | done (PR #395) |

# Uỷ quyền merge
- Chủ sản phẩm, 23/12/2026, trong thread này: "Tự động merge PR vào main mà không cần tôi xác nhận". Áp dụng cho các PR OPT, sau khi pytest đạt và Gate 2 không còn Blocker / Major mở.
