# CHALLENGES — ICO tự mô tả (10/12)

Gate 1 (plan + `docs/design/ico-architecture-model.md`), kết luận PASS WITH CONCERNS.

## F1 [Major] modules.py liệt kê thành viên bằng tay = danh sách thứ 8
- Quyết định: Accepted → K1 đảo chiều: `modules.py` chỉ ~25 dòng (key, label, domain, feature); mỗi registry có sẵn thêm trường `module` tại chỗ khai (api_catalog.GROUPS, exports, inbox, events.SOURCES, PAGES, job). Test chỉ kiểm key tồn tại.
## F2 [Major] packages= không suy ra bảng / file phẳng
- Quyết định: Accepted → gán bảng theo tiền tố tên bảng, file phẳng theo tiền tố tên file; K1 bắt đầu bằng spike phân bố (Q4): module nền tảng ≤ 25 % route / bảng, vượt thì chia lại trước khi viết test.
## F3 [Major] linkage lặp kpi.py, đo độ phủ nghiệp vụ chứ không đo tận dụng
- Quyết định: Accepted → bỏ job + kind `linkage`. Số mới (độ bất đồng giữa đường ghép, % dòng bảng trạng thái ghép được CI) thêm vào `kpi.compute` sau spike K3a. Định nghĩa "tận dụng" chờ chủ SP (Q3).
## F4 [Major] K3 cần bộ so hai matcher, K2 không cung cấp
- Quyết định: Accepted → thứ tự mới K0 → K1 → K3a (spike so `protected_by` với `vm_client_keys`, in danh sách VM lệch, chạy demo + production) → quyết K3. Hợp đồng `Column.info` (K2a cũ) hoãn.
## F5 [Major] usage theo page không làm được với perf_buckets
- Quyết định: Accepted → chỉ hứa usage theo route / module, ghi rõ cửa sổ 30 ngày và nhãn "theo mùa" cho route định kỳ (ISO, tổng kết năm, rà soát). Bộ đếm theo page (bảng additive) chờ chủ SP.
## F6 [Major] findings tự động phần lớn là khai tay
- Quyết định: Accepted → mỗi finding nhãn `measured` / `declared`; tool chỉ trả loại đo được (lệch bản kê, bảng 0 dòng, route 0 lượt trong cửa sổ, import chéo, job chưa chạy). Phần khai tay ở tài liệu.
## F7 [Major] test hợp đồng theo tên cột nhiễu
- Quyết định: Deferred cùng K2a; làm spike đếm báo nhầm trước khi giao.
## F8 [Minor] bước leader lỗi cắt vòng
- Quyết định: Accepted → bước mới nào ở leader cũng bọc try/except như `tls`, đặt cuối vòng.
## F9 [Minor] count(*) 171 bảng
- Quyết định: Accepted → PostgreSQL `pg_class.reltuples`, SQLite đếm; bỏ "lần ghi gần nhất".
## F10 [Minor] rò qua tool kiến trúc
- Quyết định: Accepted → công tắc `archTools` mặc định tắt, admin; audit_log / ai_runs chỉ gộp theo module / route; cài đặt chỉ trả tiền tố + số khoá; test output demo không chứa email / IP / tên CI.
## F11 [Minor] ast trên pod, 28 tool
- Quyết định: Accepted → `python -m app.archmap` sinh `docs/design/ico-archmap.json` (commit, test chặn lệch như api_client.js); MCP chỉ 3 tool: `ico_arch_overview`, `ico_arch_usage`, `ico_arch_findings` + prompt.
## F12 [Minor] FAMILIES / JOBS của MCP lỗi thời
- Quyết định: Accepted → K0 sửa ngay, độc lập: `FAMILIES` lấy từ `source_status.FAMILIES`, `JOBS` bỏ whitelist cố định.
