# Gate 2 N5-1c + N5-2 (12/12): PASS WITH CONCERNS → N5-2b
- F1 [Major] seed_demo ghi DB thật + vỡ unique — Accepted: chỉ khi mọi vCenter demo và dc_assets không có dòng ngoài `demo:`; có `demo:` rồi thì bỏ; commit riêng khỏi dr.seed_demo.
- F2 [Major] máy 4xx vĩnh viễn / hết ngân sách — Accepted: 4xx từng máy không làm "chưa xong"; hết ngân sách thì vòng sau đọc máy cũ nhất / chưa có trước; ghi thời lượng vòng.
- F3 [Major] thiếu powerW xoá số khai — Accepted: chỉ ghi khi có khoá. F4 — Accepted: số đo một dòng mỗi serial_key. F5 — Accepted: rack có lỗi vị trí ra danh sách "sửa vị trí trước"; gộp lỗi chồng theo cặp + khoảng U.
- F6 / Q1 — Quyết định Opus: **khai tay > đo** (admin chủ động đè, vd số PDU); đo = peakW khi `since` ≤ 35 ngày, ngoài ra avgW (đỉnh tích luỹ lâu năm không đại diện); report trả currentW / avgW / peakW / sinceAt / powerBasis. Ghi PLAN D3.
- F7 — Accepted hết (bỏ tham số thừa / dùng thật, Counter, PUT rack giữ giá trị khi thiếu khoá + warnings khi giảm U, omeMissing bỏ qua dòng removed, CLAUDE.md ở N5-3). A1 — Accepted: thêm 3 cột hw_power_state vào additive, max_w nullable an toàn.

# Gate 2 N5-1 (12/12): PASS WITH CONCERNS → N5-1b
- F1 [Major] lỗi mạng giữa vòng Metrics giữ khoá nguồn hàng giờ — Accepted: lỗi không có HTTP status → raise (power unset, thử vòng sau) + ngân sách thời gian.
- F2 [Major] đọc một phần thay cả bảng — Accepted: chỉ thay máy đọc được, xoá máy không còn trong MonitoredDevices, máy lỗi giữ dòng cũ.
- F3 / Q2 — Accepted: chỉ đặt power_at khi đọc xong hoặc 4xx; mọi máy 403 → ghi chú quyền. F4 — Accepted: không dòng nào có Id → "không ghép được". F5 — Accepted: bỏ điểm ≤ 0. F6 — Accepted: demo → thật ép tắt powerManager trừ khi gửi rõ. F7 / Q1 — Accepted (N5-2b): tuổi số đo theo captured_at, chỉ dùng khi nguồn đang bật powerManager.

# Gate 1 N5 — Điện & chỗ trong rack (12/12): PASS WITH CONCERNS
- F1 [Major] POST Metrics không xét body — Accepted: allow theo cấu hình (chỉ khi `powerManager`), một hàm dựng body từ hằng số (chỉ EntityId int), test body + quét "POST" trong hardware/, quy tắc 1 cấm PowerService ngoài GET MonitoredDevices và mọi `*/Actions/*`.
- F2 [Major] định mức PSU thổi phồng — Accepted: mức chỉ từ đo + khai; định mức PSU (max OutputWatts, parse từ `hw_part_state.detail`) hiện riêng là "trần định mức", không chấm mức.
- F3 [Major] thiếu số vẫn AN TOÀN — Accepted: có thiết bị không có số đo / khai → mức công suất = chưa đủ dữ liệu; rack đó bị gắn cờ trong "đặt thêm".
- F4 [Major] host chỉ có trong OME — Accepted: danh sách "máy OME chưa có trong thiết bị DC" + nút tạo thiết bị điền sẵn (form hiện có).
- F5 [Major] nhập lại Excel — Accepted: vị trí / `power_w` KHÔNG vào `_COLS`; `plan()` chuyển vị trí sang dòng mới cùng serial_key với đúng một dòng missing + xem trước nêu số; calc bỏ `removed`; chỉ đặt vị trí khi qty = 1; số đo một lần mỗi serial_key; endpoint vị trí riêng.
- F6 [Major] tải + số đo cũ — Accepted: `plan_for["power"]` mỗi `OME_POWER_HOURS` (24), trần `OME_POWER_MAX_DEVICES` (500), chỉ id trong MonitoredDevices, thay theo nguồn khi đọc được; số đo > 3 ngày rơi về bậc sau.
- F7 [Minor] — Accepted: rack_id ON DELETE SET NULL; `dc_rack` cùng nhóm với dc_assets trong registry, `hw_power_state` loại trừ; gen_api_client + summary; `dc_rack.location` là vị trí rack, `dc_assets.location` giữ chữ từ Excel.
- F8 [Minor] — Accepted một phần: cho chiều cao 0 U (PDU, không chiếm U); chặn khi lưu vượt số U; "dùng chung U" (half-width / sled) ghi là giới hạn.
- Q1 → nhãn ô "Công suất dùng được (kW)", gợi ý: cấp 2N thì nhập một nhánh. Q2 → max của Duration 6 (1 tháng) để chấm, avg hiện kèm. Q3 → role Viewer có gọi được Metrics không: hỏi chủ SP thử, 403 → ghi chú trên nguồn, không lỗi đồng bộ. A1 → parser phòng thủ (chuỗi điểm hoặc một giá trị; lạ → None), fixture theo script mẫu Dell.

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

Gate 1 lớp UX (§2.4, U1–U5), kết luận PASS WITH CONCERNS.

## F13 [Major] Cổng "điểm tree test tăng" tự thoả mãn
- Quyết định: Accepted → U3 chia tập thiết kế / tập giữ lại (holdout); U5 chấm chỉ trên holdout, ≥ 5 lần chạy mỗi việc, phải tăng vượt dao động.
## F14 [Major] Không hiệu chỉnh AI với người thật
- Quyết định: Accepted → script U3 có chế độ người làm; chủ SP + 2–3 người dùng làm trước U5; chỉ tin AI ở nhóm việc đồng thuận cao. Tín hiệu hành vi đối chiếu = tỷ lệ đến qua Ctrl+K + chuỗi đi lạc, không dùng lượt mở thô.
## F15 [Major] Cây AI thấy khác cây người thấy
- Quyết định: Accepted → tree test lộ từng tầng (miền → mục → tab), chỉ nhãn, lọc theo quyền từng vai. Bỏ vai Owner (cổng Owner riêng, không dùng MENU) → 3 vai.
## F16 [Major] Chốt schema nguồn đến trước khi merge
- Quyết định: Accepted (biến thể) → K1c chưa lên main nên thay `page_view` bằng một bảng `page_flow(day, from_page, to_page, via, views)` UNIQUE 4 cột; lượt mở trang = tổng theo `to_page`. Một POST mỗi lần đổi trang → task K1d.
## F17 [Major] Nguồn đến dễ sai nghĩa
- Quyết định: Accepted → `via` truyền tường minh từ nơi gọi: rail, subnav, tab, search (chỉ kết quả trang / thao tác), link, history, direct; backend whitelist from / to / via; test mỗi nguồn một ca.
## F18 [Major] Thắng nhanh thật của Ctrl+K là bỏ dấu + khớp từng từ
- Quyết định: Accepted, đã làm (Opus) → `ui.js::uiFold` / `uiMatchWords` dùng chung (spend bỏ `spFold`), palette tìm trang / thao tác không dấu, mọi từ. `kw` chỉ thêm sau khi có dữ liệu; tree test không thấy `kw`. Ghi ngày phát hành làm mốc.
## F19 [Major] Bộ việc thiên lệch nếu viết từ desc
- Quyết định: Accepted → việc lấy từ lời người dùng (chủ SP + câu hỏi thật), test cấm trùng từ nhãn menu, `targets` là tập trang, người gán đích khác người viết; việc không có trang → finding "tính năng không có địa chỉ".
## F20 [Minor] Rò / phình page_flow
- Quyết định: Accepted → MCP chỉ trả tổng cửa sổ ≥ 7 ngày, ẩn ô n < 5; sau công tắc `archTools` + admin.
## F21 [Minor] Liên kết tĩnh thiếu một nửa
- Quyết định: Accepted → liên kết tĩnh nhãn `declared`, liên kết thật lấy từ `page_flow`; trang ngoài MENU `clicks: null`.
## Q7 Chi phí học lại
- Quyết định (Opus): mỗi đợt dời ≤ 5 mục, giữ `PATH_ALIASES`, so tỷ lệ đến qua Ctrl+K trước / sau 30 ngày.

Gate 2 K1c (PASS WITH CONCERNS): F1 POST xoá cache SWR, F2 trang đầu phiên không đếm [Major]; F3 purge 2 lần, F4 whitelist hỏng im lặng, F5 scan/purge lệch 1 ngày PG, F6 trang ẩn đếm thành home [Minor].
- Quyết định: Accepted tất cả → gộp vào K1d.

---
# CHALLENGES — Sao lưu & khôi phục cấu hình (PLAN 2), Gate 1: BLOCK (3 Blocker, 7 Major, 2 Minor)

## BF1 [Blocker] xoá users kéo theo passkey / token → tự khoá ngoài
- Quyết định: Accepted → users upsert theo username, giữ id đích, không xoá dòng không có trong file, không đụng người đang thao tác; password_hash nằm trong secrets.enc; không có mật khẩu file → tài khoản mới tạo ở trạng thái phải đặt lại mật khẩu.
## BF2 [Blocker] xoá systems cascade sang bảng ngoài registry
- Quyết định: Accepted (a) → registry đóng theo FK: mọi bảng có FK tới bảng thay nguyên phải ở trong registry (restore_drill, itsm_project_map, review_*) hoặc ghi rõ upsert; test duyệt FK chặn.
## BF3 [Blocker] bỏ bí mật vi phạm CHECK kênh thông báo
- Quyết định: Accepted → sai mật khẩu = từ chối ở bước xem trước; "bỏ bí mật" là lựa chọn tường minh, giữ bí mật đích nếu khớp khoá tự nhiên, kênh thiếu webhook bỏ cả dòng + log, báo số dòng; test có ca discord không mật khẩu.
## BF4 [Major] hai bản cài cùng chạy → poll / gửi trùng
- Quyết định: Accepted → spend_reminder_log vào registry; id bản cài trong manifest; khôi phục sang bản cài khác thì nguồn + kênh + báo cáo tháng mặc định TẮT, có ô "bật ngay". Chờ chủ SP Q2.
## BF5 [Major] blob vượt giới hạn upload / RAM
- Quyết định: Accepted → tách: file cấu hình (nhỏ, qua giao diện) + gói đính kèm (CLI trong pod, stream, theo sha256). Thiếu blob → đánh dấu, không chặn. Chờ Q3 dung lượng.
## BF6 [Major] blob ngoài transaction, blob_backend
- Quyết định: Accepted → ghi blob trước vào backend đích, đặt lại blob_backend, kiểm sha256, rồi mới transaction DB; không xoá blob cũ.
## BF7 [Major] ghi đè đồng thời job leader
- Quyết định: Accepted → advisory lock "maintenance"; vòng leader / bước ghi bỏ qua khi đang khôi phục; lock_timeout ngắn, khoá bảng theo thứ tự; không TRUNCATE CASCADE.
## BF8 [Major] gán lại CI = ghi đè lần hai
- Quyết định: Accepted → thao tác riêng "Gán lại VM" idempotent (system_members manual, std_agent_exemption, maint_window ci) dùng owners service.find_vms; báo dòng không khớp vcenterKey.
## BF9 [Major] khác phiên bản
- Quyết định: Accepted → manifest `format` số nguyên; file mới hơn → từ chối; cũ hơn → chạy lại backfill idempotent (tách hàm từ ensure_schema); chèn bằng Core insert; fixture file cũ trong tests.
## BF10 [Major] app_settings trộn cấu hình / trạng thái
- Quyết định: Accepted → registry khai tiền tố cả hai phía; test quét hằng khoá trong code; chỉ thay khoá thuộc tiền tố "sao lưu".
## BF11 [Minor] mật mã: Accepted → PBKDF2 ≥ 600k, salt 16 B, mật khẩu ≥ 12 ký tự, HMAC manifest, ciphertext mã hoá lại bằng khoá đích; audit_log ngoài registry.
## BF12 [Minor] PostgreSQL / tuần tự hoá: Accepted → xoá theo reversed(sorted_tables), chèn theo sorted_tables, tự tham chiếu NULL rồi UPDATE, setval trong transaction, spend_sequences / owner_sequences vào registry, Decimal → chuỗi.

## Gate 2 B2 (PASS WITH CONCERNS)
- G2-F1 [Major] ciRef thiếu loại CI → Accepted → B2b: thêm type, sourceKind, sourceKey; bỏ instanceUuid; test maint_window trỏ CI không phải VM.
- G2-F2 [Major] khôi phục không mật khẩu = file không xác thực → Opus quyết: LUÔN đòi mật khẩu file để kiểm HMAC; bí mật luôn khôi phục. Lệch B-D1 (lý do: chặn file bị sửa nâng quyền admin; chỉ một người dùng tự đặt mật khẩu). File có mục ngoài manifest → từ chối (B3).
- G2-F3 [Major] KDF params từ file không chặn trên → Accepted → B2b: 600k ≤ n ≤ 2M, salt đúng 16 B, mọi lỗi phân tích → WrongPassphrase.
- G2-F4 [Minor] gói đính kèm đánh số theo DB lúc gọi → Accepted → B2b: gói theo khoảng id (firstId / lastId), index.json có tổng gói + khoảng; chỉ nạp id trong khoảng; blob ZIP_STORED.
- G2-F5 [Minor] xuất không nhất quán → Accepted → B2b: REPEATABLE READ trên PostgreSQL; B3 kiểm FK ở xem trước.
- G2-F6 [Minor] PBKDF2 chạy 2 lần → Accepted → B2b: dẫn xuất một lần.
- G2-F7 [Minor] _audit chép lại → Deferred: đã có 5 bản _audit riêng ở router khác, gom chung là việc riêng (ghi Hoãn).
- Q2 users.session_version / external_id → B3: upsert chỉ ghi cột quyền + email; password_hash chỉ cho user mới; không ghi session_version / external_id của user đã có.

## Gate 2 B3 (khôi phục) — BLOCK → B3b
- F1 [Blocker] xcheck_finding chèn giữ id đụng PK/UNIQUE với dòng open ở đích → Accepted → B3b: upsert theo `code`, chỉ cập nhật state / ignored_*, chèn mới không kèm id.
- F2 [Major] xoá systems cascade system_members (+ SET NULL review_items / owner_proposals) → Accepted một phần → B3b: preview cảnh báo số dòng bị ảnh hưởng; giữ `review_items.system_id` / `owner_proposals.system_id` theo id còn tồn tại trong cùng transaction. Gán tay lấy lại bằng B4 "Gán lại VM" — PR PLAN 2 chỉ merge khi B4 + B5 xong nên route không bao giờ lên main thiếu B4. Đích chính là bản cài trống (B-D quyết định của chủ SP), không làm upsert theo id cho systems.
- F3 [Major] khoá maintenance không chặn vòng đang chạy / reminders / job tay → Accepted → B3b: vòng poll leader + `reminders.tick` giữ advisory lock SHARED suốt lần chạy; restore lấy EXCLUSIVE bằng try → không được thì 409 "Đang đồng bộ hoặc khôi phục, thử lại sau". Không thêm LOCK TABLE (một người dùng; ghi tay chen giữa = rollback hoặc dòng lạ, chấp nhận). Sync tay nền (`/sources/sync-all`) đi qua `scheduler.run_syncs` → cũng giữ shared.
- F4 [Major] logger.exception in SQL + tham số (password_hash) → Accepted → B3b: log tên lớp lỗi + bảng + `str(exc.orig)` cắt ngắn, không exc_info.
- F5 [Minor] maintenance_active thăm dò bằng lấy khoá → Accepted, thay bằng F3 (bỏ hàm thăm dò).
- F6 [Minor] user mới mất external_id → Accepted → B3b: user MỚI chèn kèm external_id của file.
- F7 [Minor] giải nén trước HMAC → Accepted → B3b: đọc manifest + kiểm MAC trước, rồi mới giải nén phần còn lại.
- Q2 cache ở pod khác → B3b: liệt kê TTL; cache không TTL thì thêm TTL ngắn có sẵn cơ chế, nếu không được thì B5 ghi "khởi động lại app sau khôi phục".
- A1 PostgreSQL chưa chạy → B3b: máy có /usr/lib/postgresql/16 → dựng cluster tạm, chạy test_config_backup_restore + test_leader với DATABASE_URL PostgreSQL.
- A2/A3 → B3b kiểm CHECK notify channels cho teams/slack/telegram; filetext tự trích lại (ghi kết quả).

## Gate 2 B4 (đính kèm + Gán lại VM) — PASS WITH CONCERNS → B4b
- F1 [Major] gói ≥ 500 file không nạp lại được → Accepted → B4b: `plan` cắt thêm theo số file (≤ 400); nạp gói dùng giới hạn số mục riêng (≥ 2000) để gói cũ vẫn nạp được; test > 500 file.
- F2 [Major] relink theo system_id thô → Accepted → B4b: so `code` hệ thống trong file với `System.code` ở đích theo id; lệch bất kỳ → 409 "File không khớp cấu hình đang dùng — chỉ dùng đúng file vừa khôi phục".
- F3 [Minor] maint_window scope all/system chỉ về qua relink → Accepted → B4b: `restore.apply` ghi luôn dòng maint_window scope ≠ ci (registry where tương ứng nếu cần); relink chỉ lo scope ci; câu cảnh báo preview nêu riêng số cửa sổ bảo trì theo VM.
- F4 [Minor] → Accepted: đếm `kept` (manual xung đột giữ nguyên), ca thiếu hệ thống vào samples.
- F5 [Minor] → Accepted: chia lô IN, chỉ CI status active (không retired) cho tra cứu và ciCount, đọc CI trong khoá, bỏ tham số user thừa.
- Q1 blob_backend nguồn khác đích → B4b kiểm blob.check / filetext / inbox với dòng s3 trên đích fs; nếu nhiễu hoặc gọi S3: restore đặt `blob_backend` = backend đích (gói nạp sau ghi đúng chỗ).
- Q2 → docs: gói > 30 MB khi SPEND_MAX_UPLOAD_MB > 25 — `plan` cắt theo 25 MB, file đơn lẻ lớn hơn giới hạn upload restore → ghi rõ trong hướng dẫn.
- A1 → chạy relink test trên PostgreSQL (cluster ở /tmp/icopg như B3b). A3 → test vòng tròn restore.apply → nạp gói → relink.apply, có dòng blob_backend khác đích.

## Gate 1 N0 (10/12) — PASS WITH CONCERNS
- N0-F1 [Blocker] luật “25 + nbpem STOPPED” sai nghiệp vụ → Accepted: bỏ đọc dịch vụ khỏi N0a (N0-D4), luật đòi khớp phạm vi + thời gian (N0-D2).
- N0-F2 [Major] bằng chứng hiện tại vs job quá khứ → Accepted: snapshot gần endTime, `measuredAt`, 3 bậc tin cậy, id fnv (N0-D2).
- N0-F3 [Major] mức nền / leaf job / nguồn số thứ hai → Accepted (N0-D2).
- N0-F4 [Major] SVG trên schema chưa mẫu → Accepted: lưới theo dữ liệu, 404/403 (N0-D8), N0b.
- N0-F5 [Major] tách PR → Accepted: N0a / N0b.
- N0-F6 [Major] /config/hosts chưa xác minh, tải → Accepted: hoãn dịch vụ host; trần byte `_read` (N0-D4, D5).
- N0-F7 [Major] try-log vào AI / HTML → Accepted (N0-D5, D6).
- N0-F8 [Minor] disk-volumes thừa → Accepted (N0-D3).
- N0-F9 [Minor] hạn token Flex → Accepted (N0-D1).
- N0-F10 [Minor] whitelist GET Flex → Accepted (N0-D1).
- N0-F11 [Minor] IP + tên “Chẩn đoán” → Accepted (N0-D2, D7).

## Gate 2 N0a-1 (10/12) — PASS WITH CONCERNS → N0a-1b
- G2-F1 [Major] bỏ theo job nên đọc dần mọi job lỗi → Accepted: cụm đã có log trong 24 giờ thì bỏ cả cụm.
- G2-F2 [Major] trùng tryNo / chuỗi dài / lô hỏng lặp / log lộ tham số → Accepted: enumerate, cắt 255, savepoint mỗi job, log không exc_info / không tham số.
- G2-F3 [Major] phong bì `data` dict → Accepted: bọc list; marker chỉ khi list rỗng thật.
- G2-F4 [Minor] giữ source_lock lâu → Accepted: dừng sau 2 lỗi mạng liên tiếp + ngân sách 120 s.
- G2-F5 [Minor] job cha ở biên + quét end_time → Accepted: tập cha 48 giờ, chặn start_time ≥ now − 8 ngày, một truy vấn.
- G2-F6 [Minor] cắt 8 KB bỏ ERROR đầu → Accepted: bỏ INFO trước.
- Q1 banner 403 thường trực → giữ (như warning policy / pool), ghi quyền RBAC vào docs ở N0a-3.
- Q2 404 job đầu → Accepted: chỉ kết luận "không hỗ trợ" khi 2 job đầu cùng 403/404.

## Gate 2 N0a milestone (11/12) — PASS WITH CONCERNS → N0a-6
- M-F1 [Major] che tên policy / SU / media server lan sang mọi task → Accepted: bỏ khỏi `_source_names`, chỉ nạp cho `backup_diagnose` (tên bổ sung của masker).
- M-F2 [Major] lỗi kéo dài thành "rải rác" sau ~8 ngày → Accepted: cụm ≥ MIN_JOBS không vượt nền = chẩn đoán loại "kéo dài" (vẫn tra bằng chứng), test 9 ngày.
- M-F3 [Major] lọc owner trên mẫu 50 → Accepted: tập client owner truyền vào `diagnose()`, xét trên toàn cụm; headline / totals ghi rõ phạm vi.
- M-F4 [Major] "job cuối thắng" che lỗi thật → Accepted: retry chỉ khi job OK bắt đầu sau khi job lỗi kết thúc và trong 4 giờ.
- M-F5 [Minor] confidence lấy cả bằng chứng không dẫn tới cause; HWM mặc định 95 ≠ 98 → Accepted.
- M-F6 [Minor] demo volume DOWN làm pool crit thường trực → Accepted: bỏ volume DOWN của staging; burst kẹp sau 00:00 giờ VN. HWM 40 của staging giữ (chủ ý: pool đầy trong demo).
- M-F7 [Minor] tên volume chưa che → Accepted: thêm vào tên bổ sung của `backup_diagnose`.
- M-F8 [Minor] slack cứng 2 giờ → Accepted: 2 × chu kỳ poll; cache job / O(n²) burst / try-log 14 vs 30 ngày → Deferred (đo khi có dữ liệu thật).
- Q1 storage_unit rỗng với 2074/213/800, Q2 403 storage-units → Đóng (chủ SP 11/12/2026): job lỗi 2074 / 213 / 800 có ghi storage unit; tài khoản NBU đọc được storage-units. Giữ thiết kế phạm vi = storageUnit.

## Gate 1 N0b (Flex Appliance, 11/12)
- NB-F1 [Blocker] bằng chứng phần cứng / job bị ảnh hưởng = tương quan giả → Accepted (N0b-2c): chỉ gắn khi loại linh kiện khớp nhóm lỗi (Disk / Enclosure / RAID / Controller ↔ storage · media; Network / NIC / FC ↔ network; PSU / Fan / Temperature chỉ khi node không phản hồi); `matched` chỉ khi `state_since` trong ± slack quanh lúc cụm khởi phát, còn lại `current_only`, không nâng `cause` / độ tin cậy (M-F5); media server lấy từ `mediaServer` của job trong cụm; nhãn "job lỗi cùng thời gian" + so mức nền trước khi lỗi mở; test ca âm PSU hỏng 20 ngày + spike hôm nay.
- NB-F2 [Major] quy đổi State đoán → Accepted: mỗi node gọi 2 lần (không `include` = tập lỗi theo hãng; `include=all` = lưới); trong tập lỗi: Failed/Critical/Offline → crit, còn lại → bad; ngoài tập lỗi → ok, hiện nguyên văn State; so không phân biệt hoa thường.
- NB-F3 [Major] timeline qua events → Accepted: Inbox một mục / node (như OME), `flex_component.state_since` giữ qua các lần thay; giới hạn: lỗi đã hết không còn dấu mức linh kiện (ghi docs).
- NB-F4 [Major] cache / lỗi node → Accepted: thay theo node (node mất khỏi `/v1/nodes` mới xoá), lưu `last_cached` / `last_responded` + lỗi theo node; cũ > 2 giờ → node THEO DÕI "dữ liệu phần cứng cũ"; `measuredAt` = `last_cached`.
- NB-F5 [Major] xu hướng capacity → Accepted: `metrics.record` capacity Flex mỗi lượt; dự báo đầy dùng helper dự báo sẵn có (N0b-2a xác minh); khoá ghép pool ↔ instance xác minh trước khi viết service.
- NB-F6 [Minor] → Accepted: `events.SOURCE_FEATURE` flex→backup, `monthly.ITEM_SOURCES`, nhãn `owners/profile`; điểm sức khoẻ + enum MCP → Deferred.
- NB-F7 [Minor] → Accepted: node fullmatch `[A-Za-z0-9._-]+`, whitelist khoá + giá trị params, `proxy=False`, token không phải JWT → `tokenExpiresAt=None`.
- NB-F8 [Minor] → Accepted: bỏ `health/services`; `props_json` đăng ký stored_text, escape; AI không gửi `properties`, tăng `PROMPT_VERSIONS`.
- NB-F9 [Minor] → Accepted: tách 1a / 1b / 1c / 2a / 2b / 2c.
- Q1 phiên bản + mẫu JSON → đã xin chủ SP (không chặn 1a). Q2 → ghép mọi hostname instance của node với `mediaServer` theo `short_name` (A3: chấp nhận, ghi docs). Q3 → 403 trên `health/hardware` = `hardware=None` + cảnh báo nguồn, nodes / storage vẫn dùng. A4 → mục token hạn là loại quản trị, không thành sự cố.

## Gate 2 N0b-1a (11/12)
- G2-F1 [Major] dòng lỗi không khớp khoá `include=all` bị nuốt; `all_doc` rỗng xoá linh kiện → Accepted (N0b-1b §0): dòng lỗi lẻ thành dòng riêng bad / crit; tài liệu không có khoá enclosure nào → không đọc được, giữ dữ liệu cũ.
- G2-F2 [Major] 0 node xoá sạch → Accepted: nguồn thật 0 node = FlexError, giữ dữ liệu cũ (như Zabbix).
- G2-F3 [Major] cột String(64) < cắt 255 → Accepted: parser cắt theo `Column.type.length`, test chuỗi 300 ký tự.
- G2-F4 [Major] 403 / 404 có errorCode bị coi là "đang thu thập" → Accepted: xét 403 / 404 trước; errorCode chỉ khi 2xx / ≥ 500.
- G2-F5 [Minor] storage lỗi làm hỏng cả nguồn → Accepted: storage=None + note, không ghi đè storage_json cũ.
- G2-F6 [Minor] node `.` / `..` → Accepted: từ chối tên toàn dấu chấm / chứa `..`.
- A1 host chứa `/` `@` → 1b kiểm host ở sources.py; A2 bỏ NUL trong `_s`; A3 `_ts` nhận mili giây (> 1e12 → /1000). Q1 (403 body, khoá giữa 2 chế độ) → chờ mẫu thật khi appliance hết kẹt.

## Gate 2 N0b-1b/1c (11/12) — BLOCK
- G3-F1 [Blocker] sync nguồn NetBackup UI → 500 (`cfg.kind`) + G3-F2 [Blocker] chặn UI thay nguồn env NBU cùng mã + G3-F3 [Major] họ `backup` chung làm lệch đối soát / ITSM → Accepted (N0b-1d): Flex có họ trạng thái riêng `flex` ("Flex Appliance"); bỏ nhánh `cfg.kind == "flex"` trong họ backup và bỏ kiểm mã chéo NBU / Flex (do Opus thêm ở 45f3d09); test sync NBU qua route.
- G3-F4 [Major] credential_expires tự điền không đổi khi đổi token, env không được nhắc → Accepted: collector KHÔNG ghi DataSource nữa; `credential_items` thêm mục từ `FlexSourceState.token_expires_at` (phủ cả env), mục quản trị như cũ.
- G3-F5 [Major] warn thoáng qua flap → Accepted: `n.error` không còn là lý do riêng (chỉ thêm vào mô tả khi đã có lý do khác); ngưỡng cũ giữ 2 giờ, xét lại khi có số chu kỳ cache thật (Q1).
- G3-F6 [Minor] nút Xem appliance → trang 2a cùng PR (không sửa).
- G3-F7 [Minor] env flex → Accepted: `import_env` bỏ qua flex + nút không hiện cho flex; `env_flex` qua `validate_host`, thêm `FLEX_i_CA_CERT`; `.env.example` dời khối FLEX sau khối NETBACKUP.
- G3-F8 [Minor] "None" trong mô tả → Accepted: `state or status or "lỗi"`.
- Q2 `last-failed` = lần thử lỗi gần nhất? → kiểm trên production (so hai lần đọc); tới lúc đó giữ luật 7 ngày, chữ "từ" đổi thành "lần lỗi gần nhất" nếu đúng là lần thử.

## Gate 2 milestone N0b (2a + 1d + 2b + 2c) — PASS WITH CONCERNS
- G4-F1 [Major] `state_since` = now khi node / nguồn mới hoặc node quay lại → ổ hỏng cũ thành `matched` → Accepted (N0b-1e): linh kiện chưa có dòng cũ mà đã không ok → `state_since=None`; đổi giữa các mức không ok giữ `state_since`.
- G4-F2 [Major] FLEX_TYPES khớp chuỗi con → Accepted (N0b-1e): tách token, loại trừ fan / power / psu / temperature / thermal trước; thêm fibre / fibrechannel / hba / adapter.
- G4-F3 [Major] "Node không phản hồi" = lỗi đọc của ICO, chập chờn → Accepted: bỏ khỏi bằng chứng; `hwError` chỉ khi `since ≤ lastAt` của cụm.
- G4-F4 [Major] mức nền 0 giả + nạp job không chặn → Accepted: nền = 14 ngày trước `start` (cửa sổ ≤ 21 ngày); thiếu lịch sử → `baselinePerDay=None`, giao diện "chưa đủ lịch sử".
- G4-F5 [Minor] trang ↔ Inbox lệch → Accepted một phần: `n.error` một mình không thành vấn đề trên trang; dùng chung `STALE_HOURS` / `HW_OLD_DAYS`. "Instance không ONLINE" vào Inbox → Deferred.
- G4-F6 [Minor] "None" → Accepted: một helper `state or status or "lỗi"`.
- G4-F7 [Minor] → Accepted: bỏ linh kiện `since > lastAt + slack`; `matched` có `measuredAt = since`; cụm `persistent` luôn `current_only`.
- G4-F8 [Minor] `issue()` dựng cả nguồn → Deferred (một appliance, chi phí nhỏ); thêm "theo node" vào câu giới hạn.
- G4-F9 [Minor] → Accepted: không dự báo đầy khi đã `crit`; mức tính trên % đã làm tròn 1 chữ số.
- Q1 (từ vựng `type` thật), A1 (`mediaServer` ↔ hostname instance) → chờ mẫu `health/hardware` thật của người dùng.

## Gate 2 N5-3 (PASS WITH CONCERNS)
- F1 [Major] máy OME không tag / trùng serial đã thanh lý → Accepted → N5-3b.
- F2–F6 [Minor] sơ đồ chồng U, dữ liệu cũ, powerW ngầm, ngày UTC, PDF note + test escape → Accepted → N5-3b.
- Q1 qty > 1 giữ rack_id "ma" → Deferred (sửa ở trang Thiết bị DC; ghi chú tách dòng đã có).
- /simplify N5: S1,2,4,5,6,7,10–15 → N5-3b; S3 (gộp kiểm chồng U trong place), S8 (bỏ measured_at), S9 → Rejected (đổi hành vi / schema, lợi ích nhỏ).
