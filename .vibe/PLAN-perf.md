# Mục tiêu
Chuyển qua lại các trang nhanh hơn khi có nhiều nguồn (yêu cầu 01/12): trang đã xem hiện ngay khi quay lại, server không tính lại báo cáo nặng mỗi request,
bỏ ba chỗ tính thừa. Không thêm Redis (đề xuất đã trình bày: PostgreSQL `cache_entry` đủ cho app nội bộ nhiều pod).

# Ngoài phạm vi
Redis; ETag / 304; đổi kiến trúc trang Capacity / Sizing / License / Backup (chưa đo); index mới khi chưa có số đo `ico_slow_queries`.

# Sau Gate 1 (CHALLENGES-perf.md) — thay các D tương ứng
- G1 Q-02 (tính sẵn) hoãn tới khi Q-00 đo p95 thật; chỉ làm cho endpoint còn chậm, theo F1–F3.
- G2 Q-01: bỏ mục LIKE; health-score entity lọc CiLink trong SQL; DR đo từng đoạn, tối ưu system_members, giữ catalogClients.
- G3 Q-03: xoá cache khi 401 / đăng nhập; vẽ lại nền chỉ khi route còn nguyên và không đang thao tác, không thì nút "Có số liệu mới — Làm mới"; so bỏ trường thời gian; loại trừ /me/prefs, /dr/simulate, /ai/*.

# Ràng buộc & quyết định
- D1 (bước 2, sửa tính thừa) `GET /api/health-score/entity` tính đúng một cluster / hệ thống (không dựng cả báo cáo rồi lọc); `dr/service.report` đọc
  bản khôi phục được mới nhất mỗi client trong SQL (chỉ những client của VM cần), không tải hết `backup_image_state`; endpoint: không còn quét `Ci.attrs LIKE`
  (E-02 đã chuyển sang ep_vm_match — kiểm còn sót chỗ nào trong healthscore / endpoint / licensing thì bỏ). Số liệu trả về không đổi (test so trước / sau).
- D2 (bước 3, tính sẵn) Helper dùng chung `shared/cache.py`: `get(db, key, max_age)`, `put(key, value)` (session riêng, ghi đè), `invalidate(db, *keys)` —
  tách từ `inbox._shared_get / _shared_put` (Inbox dùng lại helper, hành vi giữ nguyên). Bảng `cache_entry` sẵn có (key 64 ký tự).
  Pod leader tính sẵn sau bước `alerts` mỗi vòng poll (trong `jobruns.timed`, lỗi một báo cáo không làm hỏng vòng): `health-score` (report + trend), `dr`
  (report), `endpoint` (report), `reports/brief` — chỉ phạm vi toàn tổ chức (không owner scope, không lọc vCenter / tham số). Router: request không có
  owner scope / tham số lọc → đọc cache nếu tuổi ≤ 15 phút, không có / quá tuổi → tính như cũ (và không ghi cache từ request web — chỉ leader ghi,
  tránh hai pod tranh nhau). Request có owner scope → tính như cũ.
  Huỷ cache khi dữ liệu nguồn của nó đổi do người dùng: ghim endpoint (`endpoint`), diễn tập khôi phục / cấu hình DR (`dr`), sửa hệ thống / gán VM /
  cửa sổ bảo trì / xác nhận sự cố ảnh hưởng điểm (`health-score`) — gọi `cache.invalidate` cạnh chỗ đang gọi `inbox.invalidate()` nếu có.
  Response có `computedAt` để trang hiện "Số liệu lúc HH:MM".
- D3 (bước 1, trình duyệt) Helper `apiCached(path, ttlSec=60)` trong `frontend/js/api.js`: Map theo path đã gắn owner scope (khoá = path sau
  `ownerScopeApply`), trả bản đã có rồi làm mới nền (stale-while-revalidate: gọi lại render khi bản mới khác bản cũ — callback `onFresh`), xoá toàn bộ khi:
  mọi `apiRequest` không phải GET thành công, đổi vCenter, đổi owner scope, đồng bộ xong (`sync-all` hoàn tất), đăng xuất. Dùng ở: health_score.js,
  dr.js, endpoint.js, hardware.js, home.js (`/reports/brief`). Không dùng cho dữ liệu sau thao tác ghi của chính trang (đã bị xoá do POST).
- D4 Đo: trước / sau bằng `observability` (test đếm truy vấn hoặc thời gian trên demo cho 3 endpoint của D1); test cache: leader ghi → request đọc
  không chạy service.report (monkeypatch đếm), owner scope bỏ qua cache, invalidate làm request tính lại.

# Tiêu chí hoàn thành
- [ ] test D1: kết quả `/health-score/entity`, `/dr`, `/endpoint` giống trước trên demo; số truy vấn / dòng đọc giảm (assert cụ thể).
- [ ] test D2: cache hit / miss / quá tuổi / owner scope / invalidate; Inbox test cũ pass.
- [ ] D3: `node --check`; demo: quay lại trang Điểm sức khoẻ không gọi lại API trong 60 s (kiểm bằng Playwright đếm request).
- [ ] `pytest -m "not slow"` pass; pyflakes; UI audit các trang đụng tới 0 lỗi.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| Q-00 | Đo p95 / số truy vấn 4 endpoint trên demo nhân số VM (trước / sau) | — | Thấp | todo |
| Q-01 | D1 sửa tính thừa (health-score entity, dr SQL, sót LIKE) + test | — | TB | todo |
| Q-02 | (HOÃN) D2 shared/cache.py + Inbox dùng lại + leader tính sẵn 4 báo cáo + router đọc + invalidate + test | Q-01 | Cao | todo |
| Q-03 | D3 apiCached + 5 trang + huỷ khi ghi / đổi phạm vi / đồng bộ | — | TB | todo |
