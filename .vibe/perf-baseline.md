# Đo chuyển trang / tab — baseline (PR-A, 01/12/2026)
Công cụ: `.claude/skills/web-layout/scripts/perf_audit.js` (demo, 81 route trong MENU, Chromium headless 1440x900, một trang đi lần lượt qua mọi route; lượt 1 = lạnh, lượt 2 = ấm). Số ms = từ đổi hash tới khi hết request /api + DOM yên 300 ms. Mỗi lần chuyển, script quay về `#/home` trước.

## Kết luận chính
1. **Nguyên nhân hàng đầu là JS trên main thread, không phải API.** TTFB của mọi endpoint trên demo ≤ 150 ms (đa số < 70 ms; curl: `/api/inbox` 18–150 ms, `/api/sla` 8 ms). Nhưng `apiMax` trong bảng ~400–650 ms vì main thread bận (long task ≈ ms của route) nên phản hồi bị xử lý trễ.
2. **`ui.js::uiAutoLabel` (ui.js:689, gọi ở ui.js:727)** quét `document` toàn bộ (mọi input / select / textarea, kể cả trong section ẩn của các trang đã mở) sau mỗi lần DOM đổi (MutationObserver childList + subtree, gom mỗi frame). Control không tìm ra nhãn thì không được đánh dấu → tính lại mỗi lần. DOM tích luỹ khi đi qua các trang (4.300 → 13.600 phần tử, 246 → 375 control). Đo bằng CDP profiler: hàm này 25 ms (trang đầu) → 360 ms (sau 15 trang) mỗi lần chuyển; `budget` gọi 12 lần = 1.083 ms; `settings/spend` 442 ms.
3. Chứng minh: ghi đè `window.uiAutoLabel = () => {}` rồi đi qua 15 route, long task = 0 ở 14/15 route (trước: budget 940, settings/spend 469, assets 230, settings/users 178, contracts 161, owners 156, license 129, procure 93, security 73 ms). Chỉ `assets` còn 75 ms (render thật).
4. Chạy chỉ 4 route (DOM nhỏ) thì mọi route 20–200 ms: độ chậm tăng theo số trang đã mở trong phiên → người dùng thật càng dùng lâu càng chậm.
5. `uiTipUpgrade` / `uiScrollRegions` không đáng kể (< 10 ms).

## Top 20 lạnh (ms)
```
== cold: top 20 chậm nhất ==
route                          ms  api  apiΣ  apiMax  jsKB  longtask  lỗi
settings/spend                1764    9  4561     544     0     1995  0
settings/owners               1497    4  2254     592     0     1746  0
settings/auth                  988    1   616     616     0     1238  0
settings/users                 941    2  1274     661     0     1863  0
budget/plan                    898    3  1177     781     0     1453  0
settings/reviews               898    2   543     536     0     1762  0
settings/retention             864    1   551     551     0     1130  0
settings/ai                    800    1   548     548     0     1633  0
budget/capex                   769    0     0       0    33     1395  0
settings/alerts                663    4  1670     418     0      911  0
settings/backup                575    1   414     414     0      828  0
contracts                      553    1   420     420     0      817  0
solution/cases                 533    1   394     394     0      803  0
owners/reclaim                 519    1   384     384     0      788  0
procure/proposals              515    3   396     372     0      762  0
license                        510    6   925     157     0      576  0
solution/quotes                509    1   400     400     0     1146  0
docs/archive                   508    1   383     383     0      771  0
docs                           504    1   389     389     0      765  0
```

## Top 20 ấm (ms)
```
== warm: top 20 chậm nhất ==
route                          ms  api  apiΣ  apiMax  jsKB  longtask  lỗi
settings/spend                2468    9  4697     548     0     2734  0
demand                        1385    4  1600     553     0     1621  0
incidents                     1254    2   991     503     0     1477  0
backup                        1208    2   706     573     0     1338  0
backup/jobs                   1022    2  1210     613     0     1875  0
home/leader                    935    2  1188     594     0     1184  0
incidents/changes              934    2  1038     519     0     1144  0
home/agenda                    933    1   624     624     0     1868  0
capacity/trends                921    2  1264     632     0     1834  0
demand/annual                  904    1   573     573     0     1737  0
security/lifecycle             901    1   518     518     0     1125  0
procure                        894    1   613     613     0     1161  0
incidents/maintenance          891    2   566     554     0     1139  0
owners/showback                888    1   549     549     0     1151  0
home/kpi                       886    1   577     577     0     1160  0
budget                         883    2  1145     573     0     1684  0
security                       881    1   570     570     0     1696  0
health/servers                 878    1   572     572     0     1140  0
settings/retention             868    1   566     566     0     1772  0
demand/plan                    867    1   554     554     0     1131  0
```
(Số ms tuyệt đối trong script cao hơn thực tế người dùng vì mỗi lần chuyển đi qua `#/home` có inbox 130 KB và DOM đã tích luỹ; so sánh tương đối giữa route là đáng tin. Cột `jsKB` = 0 vì script lười chỉ nạp ở một số route: `budget/capex` 33 KB, `budget/opex` 91 KB.)

## Nguyên nhân từng route chậm
| Route | Nguyên nhân | Chỗ |
|---|---|---|
| mọi route sau khi đã mở nhiều trang (settings/*, budget/*, procure/*, contracts, owners/*, docs) | `uiAutoLabel(document)` quét toàn tài liệu sau mỗi lần đổi DOM; `budget` đổi DOM 12 lần / lần chuyển → 12 lần quét | `frontend/js/ui.js:689`, `:727` |
| settings/spend (≈ 2 s, 9 request) | 9 request (admin: smtp / channels / reminders / users + meta chi phí…) kèm 4 lần quét; TTFB mỗi request 13–46 ms | `frontend/js/views/spend_admin.js:93` (Promise.all 4 + spLoadMeta); `backend/app/routers/spend_admin.py:51,95,249` |
| demand (4–5 request) | nhiều request song song, đều nhanh (TTFB < 150); chậm vì main thread | `frontend/js/views/itsm.js` |
| backup, backup/jobs, backup/dr | `/api/backup/jobs?...limit=1000` TTFB 86–407 ms (lạnh), `/api/backup/summary` 113–146 ms, `/api/backup/offload` 68–91 ms: `analysis.iter_jobs` lọc job bằng Python trong vòng lặp rồi mới phân trang | `backend/app/routers/backup.py:133-155` |
| home/*, incidents | `/api/inbox` 130 KB (21–150 ms) + render | `backend/app/routers/home.py:88` |
| license | 6 request (inventory 66, assess 67, rules 59 ms), tuần tự nhẹ | `backend/app/routers/licensing.py` |

Endpoint server chậm nhất đo bằng TTFB (demo): backup/jobs 86–407, backup/summary 113–146, backup/offload 68–91, licensing/assess 67, licensing/inventory 66, health-score 47–64, dashboard/executive 38–59, changes 37–47. Dữ liệu thật lớn hơn demo nhiều → các endpoint này (nhất là backup/jobs, inbox, executive) cần đo lại trên dữ liệu thật; trên demo chưa thấy N+1 hay tính lại tổng hợp rõ ràng.

## Đề xuất sửa (lợi ích / công sức)
1. **`uiAutoLabel` chỉ xử lý node mới thêm** (lấy `addedNodes` từ MutationObserver, hoặc `WeakSet` các control đã xét kể cả khi không có nhãn; bỏ qua section `hidden`). Gần như xoá toàn bộ long task; ~30 dòng, một file. Lợi ích rất cao / công sức thấp.
2. Giải phóng DOM của trang đã rời (hoặc không quét section `[hidden]`): ngăn DOM tăng 4k → 13k, giúp mọi thao tác DOM / CSS khác.
3. `uiScrollRegions` / `uiTipUpgrade` cũng chạy theo node mới (lợi nhỏ).
4. `backup/jobs`: lọc / phân trang trong SQL thay vì `iter_jobs` + vòng lặp Python (quy tắc 12); cần đo trên dữ liệu thật.
5. `settings/spend`: gộp / lười tải các khối admin ít dùng (đợt sau).

## Sau khi sửa `uiAutoLabel` (WeakSet, mỗi control xét một lần) — 01/12/2026
Ấm: settings/spend 2468 → 223 ms; demand 1385 → 141; incidents 1254 → 142; backup 1208 → 345; home/leader 935 → 121. Chậm nhất còn lại: backup/whatif 410, backup 345, backup/jobs 254 (API backup/jobs lọc bằng Python — đợt sau).

## PR-C tải nhanh (U-03, 01/12/2026) — trước = 0f02c19, sau = nhánh hiện tại; demo, Chromium headless
| Chỉ số | Trước | Sau |
|---|---|---|
| Script nạp ngay (index.html) | 60 file, 1.967 KB thô / 598 KB gzip | 50 file, 1.168 KB thô / 375 KB gzip |
| `vendor/lucide` | 487 KB (2.355 icon) | 32 KB / 9 KB gzip (127 icon, `lucide-subset-1.73.0.js`) |
| Chart.js 210 KB | nạp ngay | nạp lười qua `uiRequire('chart')` (`uiChart` ở ui.js) |
| View chuyển sang lười | — | infra, reports, archive, licensing_summary, sla (kpi / maintenance / sla), dc_assets, lifecycle, retention; payments vào module spend |
| Tải trang đăng nhập (load event, trung vị 5 lần, context mới) | 405 ms | 275 ms |
| perf_audit 81 route, chuyển trang lạnh (trung vị / trung bình / max) | 68 / 81 / 418 ms | 66 / 78 / 276 ms |
| perf_audit ấm | 70 / 83 / 377 ms | 73 / 85 / 358 ms |
| Lỗi console / route timeout | 0 / 0 | 0 / 0 |
Chuyển trang không đổi đáng kể (đã nhanh sau PR-A); phần lợi là lần tải đầu. Route lười trả thêm 3–12 KB (gzip) ở lần mở đầu.
