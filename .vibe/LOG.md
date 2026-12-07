# LOG
- 2026-11-27: Bắt đầu tính năng Tổng hợp tài sản & license. Viết PLAN, gọi Gate 1.
- Gate 1: 6 Major + 2 Minor, chấp nhận hết; chờ người dùng quyết SQL Server / Windows client / quyền sử dụng.
- 2026-11-28: người dùng trả lời 3 câu; SQL Server còn chờ quyết định nguồn (Sophos XDR Data Lake cần ngoại lệ POST).
- 2026-11-28: Gate 1 vòng 2: 1 Blocker (edition SQL) + 5 Major + 3 Minor, chấp nhận hết. Giao T-01; viết sẵn T-02.
- 2026-11-28: T-01 xong, Opus kiểm: 55 test endpoint/sophos pass, pyflakes sạch; Opus thêm EpSoftware vào orphans.py. Gate 2 T-01 đang chạy; giao T-02 song song (khác file).
- 2026-11-28: T-01b xong (80 test pass). T-04 code xong, chờ T-03 để ui_audit + test_report_center. Commit WIP lần 2 bị classifier chặn — chờ người dùng.
- 2026-11-28: /simplify 4 agent → T-05 (11 mục, 3 sửa lỗi nhãn / retry / giờ in). Deferred: xem T-05.
- 2026-11-28: T-03, T-05 xong. Kiểm: full pytest 1286 passed / 5 skipped (sau T-05, theo Sonnet; Opus chạy lại 120 test liên quan pass), ui_audit 1440 + 390 sạch, security review không có lỗi chặn. Người dùng duyệt merge.
- Deferred (ghi PR): valid_to cho VMware/WS trong assess; đổi tên helper bỏ gạch dưới; coverage theo P01; chạy song song 2 truy vấn XDR; seed_rule_sets mỗi lần đọc; gaps license tắt lọc theo chuỗi; builder ghi đè attrs.sophos khi 2 agent / VM; XDR chưa đối chiếu tài liệu Sophos + role Read-Only.
- 2026-11-28: Mở vòng mới 'review tổng thể'. Lưu trữ vòng trước vào archive/2026-11-28-tong-hop-tai-san. Giai đoạn A chỉ đọc: bỏ Gate 1 cho bước review (không đổi code), Gate 1 áp cho báo cáo + task đề xuất.
- 2026-11-28: Gate 1 báo cáo: 8 Major + 2 Minor, chấp nhận hết, sửa báo cáo. Người dùng yêu cầu đổi 'Hộp việc' → 'Inbox': Opus sed toàn bộ UI / backend / test / docs hiện hành (bỏ qua docs lịch sử docs/design/*, audit-*), 47 test liên quan pass.
- 2026-11-28: Đ1a xong. Opus sửa C-12 / C-13. Full pytest 1290 passed / 5 skipped; ui_audit home, health/endpoint, health, assets/dc sạch; thẻ CI VM mở có timeline. Người dùng duyệt commit + merge.
- 2026-11-28: Đ1b xong (T-03, T-04, T-05). Full pytest 1296 passed / 5 skipped (Sonnet); Opus: 63 test liên quan pass, ui_audit ops / history / backup / assets/dc sạch, thẻ CI VM chuyển đúng. Chờ người dùng duyệt commit + merge.
- 2026-11-28: Đ1b merge PR #200. Bắt đầu Đ2 (người dùng duyệt commit + merge sau mỗi đợt Đ1b; Đ2 sẽ hỏi lại). Gate 1 cho plan Đ2.
- 2026-11-28: T-06, T-10 xong (Deferred: Capacity / Xu hướng chưa đọc ?q=; Nhật ký chưa lọc theo CI id). Giao T-07.
- 2026-11-28: T-07 xong (55 test, ui_audit sạch, Playwright deep link / 404 / list rỗng). Deferred: VM trên máy chủ OME chưa có id hệ thống; retired chưa thử (demo không có). Giao T-08.
- 2026-11-28: T-08 xong (full pytest 1298 passed / 5 skipped theo Sonnet; ui_audit sạch; Playwright thẻ cluster có điểm sức khoẻ). Giao T-09 (Cao).
- 2026-11-28: Đ2 xong (T-06…T-11). Full pytest 1304 passed / 5 skipped (Sonnet). Opus: ui_audit home/ops/systems/capacity/xcheck/health sạch; Playwright Inbox 'Thẻ đối tượng', Ctrl+K #4 / SYS- / cluster. Deferred: _like còn ở owners/service.py, mcp_server.py; CFG- single-flight; sự cố xcheck spend; Capacity/Xu hướng chưa đọc ?q=. Chờ người dùng duyệt commit + merge.
- 2026-11-28: Đ2 merge PR #201. Bắt đầu Đ4 (T-12…T-14). Người dùng duyệt sẵn commit + push + merge khi Đ4 xong.
- 2026-11-28: Đ4 xong (T-12…T-15). Full pytest 1313 passed / 5 skipped (Opus). Merge theo duyệt của người dùng.
- 2026-11-28: Đ4 merge PR #202. Người dùng duyệt Đ3 + Đ5 tự merge từng PR; bỏ F6; F7 che IP; làm Proxmox guest agent.
- 2026-11-28: Đ3 xong; Opus sửa C-50…C-54; full pytest 1321 passed / 5 skipped + 2 test mới pass. Tự merge theo duyệt.
- 2026-11-28: F1 xong, Opus sửa C-60…C-62.
- 2026-11-28: F4 (đổi thành hiển thị nguồn theo kênh + sửa flap chỉ Discord) xong; full pytest 1330 passed. Gate 2: Opus tự rà diff (thay đổi nhỏ, không schema).
- 2026-11-28: F3 (X06) xong, Gate 2 sửa C-74…C-79; full pytest 1340 passed (Sonnet), Opus chạy lại test liên quan.
- 2026-11-28: F5 bản tin tuần xong (Gate 2 sửa C-87…C-92, kể cả lỗi sẵn có của tháng gửi cho người nhận đã gỡ). Full pytest 1353 passed (Sonnet).
- 2026-11-28: F7 xong sau 2 vòng Gate 2 (vòng 2 Opus tự sửa C-108 / C-109); full pytest 1364 passed.
- 2026-11-28 Gate 1 bỏ qua cho PR-C1 (T-32): chỉ thêm cột / ô hiển thị, không schema; Gate 2 bắt buộc vì có port N+1 sang JS (quy tắc 3).
- 2026-11-28 Gate 1 bỏ qua cho T-37 / T-38: sửa giao diện theo bản đánh giá, không schema / không nguồn dữ liệu; Gate 2 bắt buộc cuối PR-E1.
- 2026-11-28 Đóng đợt: PR #198–#220 đã merge; báo cáo tổng kết publish thành artifact.
- 2026-12-01 06:16 U-01 (critique endpoint): Gate 1 bỏ qua — tinh chỉnh UI + đổi mức cảnh báo đã có quyết định chủ sản phẩm; Gate 2 sau khi code.
- 2026-12-01 U-03: Gate 2 bỏ qua — thay đổi giao diện không chạm vùng nhạy cảm, đã kiểm Playwright 81 route (icon, lỗi console) + ui_audit + tsc.
2026-12-02T14:35:17Z Nhóm B (CB-01..06): bỏ Gate 1 (chỉ giao diện, không vùng nhạy cảm); B-01 rủi ro TB vì mọi trang.
2026-12-02T18:54:59Z /simplify đợt style: bỏ qua observer document ô ngày (cần đồng bộ trước vẽ), observer thuộc tính (C-17); để sau: cờ tabs Trang chủ trong MENU, sheet Thêm dùng chung menu tài khoản, gom hàm định dạng ngày cũ của các view.
- 2026-12-05 13:42 OS-01 owners refresh: latest-load-wins guard, revalidate on return (>5 s), assign marks stale (VM card), alert after reopened dialog. Gate 1/2 skipped: ~12-line frontend fix outside sensitive zones; Playwright repro (VM card → back: 181→180) + ui_audit 0.
- 2026-12-05 14:23 F-rest: uiDateTime one format (dd/mm/yyyy HH:mm) for web dates, Settings tab 'Đối soát & mô phỏng' (xcheck rules + outage sites out of Cảnh báo), Chi phí category table one 'Lưu loại chi phí' for edited rows. Gate skipped: small UI changes; ui_audit 0 (light/dark), Playwright functional check, pytest 1843 passed.

## 2026-12-05 Blobstore B-02 / B-03
- BS-06 / BS-07 xong; Gate 2 BLOCK (G2-F1 fs không sang s3) → BS-08 sửa 9 finding; /simplify → BS-09.
- /simplify không làm (ghi vào PR): hook xoá object trong delete_chunked, staged_put cho ghi kép, quy ước blob_backend thống nhất ba bảng, layout FsStore, đọc kết quả check từ job_runs, bỏ đọc lại sau put (checksum), so khớp dạng luồng trong check.

## 2026-12-05 Projects PR2 (P-02)
- Gate 1 PASS WITH CONCERNS (F1–F6 Accepted), Gate 2 PASS WITH CONCERNS (F1–F5 Accepted, P-02b), /simplify → P-02c.
- /simplify không làm: suy status từ phase / bỏ cột status; helper set_phase ghi hai cột; gộp truy vấn mốc Inbox + agenda; bỏ UPDATE nạp lùi thứ hai (cần khi rollout).

## 2026-12-06 PR-C1 /simplify — điểm chưa sửa (đưa vào mô tả PR)
- `openTotal` gốc của `GET /spend/payments` giữ lại: trang chủ / test và frontend cũ trong lúc rollout còn đọc; trùng một SUM với `global.openTotal`.
- Mức datastore chưa lưu sẵn trên `DatastoreState` lúc đồng bộ (thẻ vẫn tính dự báo cho một datastore).
- Kết luận Điều hành đọc `sourceStatusCache` toàn cục qua `typeof`; chưa đổi sang sự kiện `sources:updated` hay đưa nguồn vào `/health-score`.
- entity.js còn nhiều lớp chặn thẻ cũ (`hash0`, `enCi`, `mount.enD`); chưa gộp thành một token mỗi lần render. Backend chưa trả sẵn các phần kết luận của thẻ.

## 2026-12-06 PR-C2 /simplify — điểm chưa sửa (đưa vào mô tả PR)
- Hồ sơ chứng từ có guard "chưa lưu" riêng; chưa gộp với `solTrackDirty` / `solMayLeave` (beforeunload) của trang Giải pháp.
- Menu "Khác" chưa chuyển sang `popover` gốc.
- `renderSubNav` / `markNav` còn nhánh riêng cho trang có `PAGE_TAB_GROUPS` (chỉ Cài đặt); chưa tổng quát hoá cho mọi mục nhiều tab.

## 2026-12-06 — System diff Excel (SD-1..SD-4)
- Gate 1 (C-55..C-61), Gate 2 (C-62..C-68) xử lý; /simplify → SD-4.
- /simplify chưa sửa (ghi vào PR): `_chunks` ở itsm/fulfil.py + cmdb/registry.py (ngoài diff); hook style theo dòng trong `excel_style._write_rows`; gộp quy tắc "kỳ trước" với `review._prev_decisions` (khác quy tắc); `ReviewItem.signals_dict`; PDF chưa có so sánh.
- Security review: không endpoint mới; dòng Đã bỏ chỉ từ hệ thống trong phạm vi; newMoved chỉ lộ có / không; ô Excel qua `guard_formula` của `_write_rows`; nhãn kỳ chỉ dùng tham số bind.
- 2026-12-06 dead-code: graphify + grep → xoá 10 hàm chết + ~20 import thừa (DC-1 Sonnet, phần known_sources/busy_elsewhere/noqa Opus), _platform tra một lần mỗi khoá vCenter. Gate 1 bỏ qua (xoá code đã grep). Local chỉ Python 3.11: pyflakes sạch, pytest đủ chờ CI.
- 2026-12-06 dead-code Gate 2 (Fable): F1 Blocker — bỏ re-export `quotes.to_int` làm vỡ 13 chỗ `qm.to_int` (pyflakes không thấy truy cập qua alias) → trả lại + noqa F401. F2 docs ico-correlation-impl bỏ is_virtual_mac; F3 comment test_owners; F4 noqa backup.py. Bài học: bỏ import phải grep cả `<alias>.<tên>`, không chỉ pyflakes.

## 2026-12-07 — Tài chính PR1 đóng
- F-04 xong (gắn hàng loạt, Đợt đang chờ, tờ trình → hợp đồng). Thư viện API chuyển vào tab Cài đặt (test menu).
- /simplify 4 hướng → F-05a (backend) + F-05b (frontend). Không làm: khối Liên quan hợp đồng giữ renderer riêng (shape khác `spRefsHtml`); guard `typeof` ngoài phạm vi.
- /security-review: không lỗi chặn; sửa phạm vi gắn hàng loạt (chỉ hồ sơ liên kết). Để chủ sản phẩm quyết: editor ghi giá trị khi tạo hợp đồng / lập lịch (hiện cho phép).
- Full pytest 2027 passed; ui_audit tài chính sáng + tối 1440/390 sạch.
