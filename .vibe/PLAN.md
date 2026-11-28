# Mục tiêu
Review tổng thể ICO sau PR #198: (1) điểm cần tối ưu / cải thiện (hiệu năng, code, độ tin cậy) chưa có trong
`docs/design/architecture-review-2026-11.md`; (2) tính năng hữu ích nên thêm; (3) UI / UX giao diện vận hành và **liên kết thông tin**
giữa các trang / thẻ đối tượng. Kết quả: báo cáo có ưu tiên + đề xuất task; người dùng chọn đợt làm trước khi giao code.

# Ngoài phạm vi
- Không lặp lại việc đã làm ở architecture-review P1–P5 và IA 21/11 (`docs/design/redesign/ia-2026-11-21.md`).
- Không đổi bảng màu / font (quy tắc 6 — chỉ đề xuất).
- Không code ở giai đoạn A.

# Giai đoạn A — Review (chỉ đọc)
| ID | Mảng | Cách làm |
|----|------|----------|
| R-1 | Backend: hiệu năng / N+1 / tính lặp / chỗ chưa xong ở arch review (health-score entity, metric tier), nợ kỹ thuật lớn (file > 900 dòng), test thiếu | Explore agent |
| R-2 | UX vận hành + liên kết thông tin: thẻ đối tượng (entity.js), Ctrl+K, trang chủ / Hộp việc, link chéo giữa trang (VM ↔ host ↔ datastore ↔ hệ thống ↔ backup ↔ Sophos ↔ sự cố), ngõ cụt, trạng thái rỗng | Explore agent |
| R-3 | Tính năng: khoảng trống so với `ico-v2-plan.md` / `ico-correlation.md` / CLAUDE.md, quy trình vận hành thường ngày còn thiếu | Explore agent |
| R-4 | Đo giao diện: `ui_audit.js` toàn bộ trang 1440 + 390 px, xem ảnh trang chính | Opus tự chạy |

# Giai đoạn B — Báo cáo + chọn đợt
- `docs/design/review-2026-11-28.md`: phát hiện xếp ưu tiên (tác động × công), đề xuất tính năng, đề xuất UX; mỗi mục có bằng chứng file:dòng.
- Gate 1 (Fable) phản biện báo cáo + danh sách task đề xuất.
- Hỏi người dùng chọn đợt → Giai đoạn C (code) theo vòng cowork.

# Tiêu chí hoàn thành giai đoạn A–B
- [ ] Báo cáo có ≥ 1 bằng chứng file:dòng hoặc ảnh / số đo cho mỗi mục.
- [ ] Danh sách task đề xuất có rủi ro + phụ thuộc.

# Giai đoạn C — người dùng chọn (28/11): Đ1a → Đ1b → Đ2 → Đ4, mỗi đợt một PR
Báo cáo đã sửa sau Gate 1: `docs/design/review-2026-11-28.md` §6. Đổi tên "Hộp việc" → "Inbox" (người dùng yêu cầu) đi cùng PR Đ1a.

## Đ1a — sửa lỗi
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-01 | Backend: B1 Inbox `collect()`, B2 SAVEPOINT, B3 job leader nhả transaction trước gọi mạng, B4 Ctrl+K client backup có `client=` + test | Cao (B1 đường cảnh báo, B3 job leader) | done |
| T-02 | Frontend: B5 ô tìm Sophos lọc cục bộ giữ con trỏ, B6 link VM/host kèm vCenter, B7 thẻ đối tượng báo lỗi + thử lại | TB | done |

## Đ1b — liên kết nhanh (sau Đ1a)
Quyết định Q1 (C-11): giữ địa chỉ thẻ hiện có; `#/entity?type=ci&id=` của CI **active** loại vm / hypervisor_host / physical_server / datastore
tự chuyển sang thẻ đầy đủ (frontend, dựa `attrs.vcenterKey` / tên / id); CI retired hoặc thẻ đầy đủ lỗi → giữ thẻ CI.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-03 | Frontend: L1 chuyển thẻ, L5 ~15 tên → link, L7 (VM → client backup, thẻ host hiện khối OME + link cảm biến), L10 breadcrumb theo trang đi tới, link thiết bị DC kèm vCenter | TB | done |
| T-04 | Backend + incidents.js: O3 giao sự cố bằng danh sách người dùng + backend kiểm người nhận; host_card trả `ome`; dc_assets trả `vcenterKey`; test tĩnh link `#/…` ↔ routes.js | TB (auth: endpoint người nhận) | done |

## Đ2 — địa chỉ đối tượng (sau Gate 1, C-22 … C-28)
Quyết định: D-Đ2a Ctrl+K **không** áp bộ lọc Owner (tìm toàn cục); D-Đ2b bộ lọc giữ trên **URL**, chưa nhớ phía server (O1-pref Deferred, hỏi chủ sản phẩm sau khi dùng thử);
D-Đ2c phiếu SDP trong tìm kiếm chỉ hiện số phiếu + loại + trạng thái. Thứ tự: T-06 (URL) trước mọi task trỏ tới trang đã lọc.
| ID | Mô tả | Rủi ro | Phụ thuộc | Trạng thái |
|----|-------|--------|-----------|------------|
| T-06 | Tham số lọc trên URL cho Sự cố, Nhật ký thay đổi, Sức khoẻ, Backup, Đối soát, Dell OME, Cấu hình, Sophos, ITSM (đọc khi vào trang, ghi lại bằng uiReplaceHash khi đổi lọc); L6 nút trên thẻ mở trang đã lọc; L9 timeline → sự cố #N | TB | — | done |
| T-10 | O2 Inbox: chọn mức lọc, chọn nhiều dòng để xong / ẩn, báo khi danh sách bị cắt 300 | TB | — (song song T-06) | done |
| T-07 | L2 hệ thống `#/systems?id=N`: `osOpen` đọc `GET /api/systems/{id}` (canManage, retired, 404 báo rõ), đóng hộp thoại gỡ `?id=`; `uiSystemLink` trả chữ thường khi accessScope owner; link ở thẻ VM, DR, chi phí, Dell OME, lịch backup (chỉ thêm field id, không đụng phép tính showback) | TB (Cao nếu sửa showback/service.py) | T-06 | done |
| T-08 | L3 cluster: resolver `GET /api/entities/cluster?name=&vcenter=` → CI id (đúng `vc_key`, thiếu vCenter mà trùng thì không đoán) → thẻ CI sẵn có; link chỉ khi dòng có vcenterKey; không sửa core.js / capacity.py | TB | T-07 | done |
| T-09 | L4 + L8: Inbox gắn `ciId` trong `collect()` trước `_grouped` (không đụng `_compute`), cả event của nhóm; Ctrl+K thêm loại theo mẫu (#N sự cố, CFG- / mã đối soát, số SDP) + LIKE có limit (cluster, hệ thống, mảng, endpoint), trần theo loại; cổng quyền = `_hidden_sources`, `correlation.service.visible`, `cmdb.query.hidden_types` — cấm viết điều kiện mới | Cao | T-06, T-08 | done |

## Đ4 — tính năng nhỏ (sau Đ2, PR #201 đã merge; người dùng duyệt commit + push + merge khi xong)
Báo cáo §5 F2, F12 + `ticket_ref`.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-12 | Báo cáo Vận hành (một nguồn số): sự cố (stats + danh sách tháng), nhật ký thay đổi tháng, SLA hệ thống tháng, KPI 12 tháng → PDF + Excel; `exports.py` + Trung tâm báo cáo + nút trên trang Sự cố; control ISO A.5.24–A.5.27 (quản lý sự cố) trong gói bằng chứng gọi cùng builder; docs | TB (quy tắc 10, owner filter) | done |
| T-13 | Lịch nghỉ lễ cho báo cáo tháng: cột `holidays` (CSV ngày, additive + stored_text) trên `monthly_report_config`; `first_working_day` bỏ qua ngày lễ; ô nhập ở Cài đặt → Cảnh báo (renderMonthlySettings) | TB (schema) | done |
| T-14 | Số phiếu SDP cho sự cố: hành động `ticket` đặt / xoá `ticket_ref` (định dạng số / chữ-số ≤ 32, kiểm), hiển thị + link `itsm.link.sdp_url` khi có nguồn SDP; không gọi ghi vào SDP (quy tắc 1) | Thấp | done |

# Giai đoạn D — Đ3 + Đ5 (người dùng 28/11: làm tuần tự cả hai, mỗi PR qua test + Gate 2 thì tự commit + merge; sau đó /impeccable critique + cowork đánh giá lại UI/UX)
Quyết định người dùng: F6 (bản tin owner) BỎ; F7 MCP hạ tầng: che tên + IP bằng HMAC khi MCP_MASK_HOSTS bật, tra IP chỉ khi tắt che, chỉ admin token;
Proxmox guest agent: LÀM, chỉ GET agent info (network-get-interfaces / get-osinfo), thêm ngoại lệ quy tắc 1, token cần VM.Monitor.
Thứ tự: Đ3 (spike đo → P1, P7, P3, P4, P2, P5, P8 theo số đo) → Đ5: F1 · F4 · F3 · F5 · F7 · F8 · F9 · F10 · F11 · Proxmox.

## Đ3 — hiệu năng (số đo: docs/design/perf-2026-11-28.md)
Làm: P1, P7, P4. Bỏ: P2, P3, P5 (dưới ngưỡng), P8 phần bỏ bước (~1 s), P6 (C-03). P8 ngủ bù: làm (một dòng) trong T-18.
Bỏ Gate 1 riêng cho Đ3: các mục đã qua phản biện ở Gate 1 báo cáo (C-08, C-09) và có số đo; Gate 2 bắt buộc (inbox nằm trên đường cảnh báo).
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-17 | P1 cache `history.get_vm_changes` theo (phạm vi, id run đầu / cuối từng vCenter, months, include_import, clusters, hosts) — đo lại x10 song song | TB | done |
| T-18 | P7 Inbox: single-flight liên pod / trả bản cũ trong lúc dựng lại; ack / undo nhiều khoá bằng `IN` + 1 commit; P4 `latest_runs` nhớ theo session; P8 vòng poll ngủ `max(0, interval − elapsed)` | Cao (đường cảnh báo) | done |

## Đ5-F1 — cảnh báo cluster sắp chạm ngưỡng (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-19 | `planning.months_to_threshold` (thuần, cùng công thức `_grow`) + nguồn Inbox mới `runway` (KHÔNG thuộc `events.SOURCES` → không sinh sự kiện / Discord đợt đầu, C-04) dùng `history.get_resource_history` + `trend_growth` theo cluster; ngưỡng 90 / 30 ngày; cần ≥ 30 ngày lịch sử | TB (rule 11 số liệu) | done |

## Đ5-F3 — thay đổi VM không có phiếu ServiceDesk (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-21 | Quy tắc đối soát X06 "Thay đổi VM không có phiếu ServiceDesk": change_log `vm_created` / `vm_reconfigured` (đổi vCPU / RAM) / `vm_removed` trong cửa sổ, không khớp `itsm_request_ci` strong + loại yêu cầu tương ứng + khoảng thời gian phiếu; tạm dừng khi chưa có nguồn SDP / SDP lỗi | TB | done |

## Đ5-F5 — bản tin tuần (email, PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-22 | Bản tin tuần: nội dung HTML ngắn trong email (không PDF) — sự cố mới / đóng, thay đổi theo loại, Inbox VƯỢT NGƯỠNG / CẢNH BÁO theo nguồn, cluster sắp chạm ngưỡng (runway), backup lỗi; gửi thứ Hai giờ VN tới người nhận của cấu hình Báo cáo tháng (cùng công tắc chạy thử); outbox riêng UNIQUE (tuần, người nhận), claim trước SMTP | Cao (email ra ngoài, outbox, schema) | done |

## Đ5-F7 — tool MCP dữ liệu hạ tầng (PR riêng)
Người dùng: che tên + IP khi MCP_MASK_HOSTS bật; tra IP chỉ khi tắt che; chỉ token admin (đã có ở `_authenticate`).
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-23 | 6–7 tool `ico_*` chỉ đọc dùng lại công cụ của Hỏi ICO (`ask_ico`): tìm kiếm, cluster capacity + sắp chạm ngưỡng, sự cố đang mở, CI lookup / impact, hệ thống, tra IP (chỉ khi tắt che); mọi chuỗi ra qua `mask_infra` (đệ quy), outputSchema / annotation / phân trang theo `mcp-builder`; bộ đánh giá thêm câu hỏi | Cao (dữ liệu hạ tầng ra AI ngoài) | done |

## Đ5-F8 — kế hoạch diễn tập khôi phục (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-24 | Hạn diễn tập = lần gần nhất + DRILL_DAYS (hệ thống mức 1–2; chưa có → hạn hôm nay) — hàm thuần `dr/rules.drill_due`; vào Lịch hạn (`/api/agenda` kind `drill`, module backup); trang DR có khối "Sắp đến hạn diễn tập" (30 / 60 ngày); form thêm diễn tập điền sẵn VM + bản khôi phục mới nhất của hệ thống (`GET /api/dr/drills/prefill?system=`) | TB | done (#209) |

## Đ5-F9 — thay đổi → sự cố (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-25 | `changes.failure_stats`: tỷ lệ thay đổi có sự cố trên cùng CI trong 24 h sau, theo tháng / loại / cluster / giờ VN; `GET /api/changes/stats`; dòng KPI; panel trên Nhật ký thay đổi | TB | done (#210) |

## Đ5-F10 — tuổi phơi nhiễm bản vá (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-26 | Tuổi phơi nhiễm VMSA (từ ngày công bố) + hạn vá theo CVSS 14 / 30 / 90 ngày; KPI `patchedPct` / `firmwarePct`; cột mới trang / PDF / Excel | TB | done (#211) |

## Đ5-F11 — license host mới năm sau → Kế hoạch ngân sách (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-27 | `planning.license_need` (VMware 16 core / CPU, Windows DC 8 / CPU · 16 / máy) cho host mới dự báo; đơn giá ở tham số kế hoạch năm; dòng Capex nguồn `license` (CHECK `ck_bpl_source_v6`) | Cao (schema CHECK, tiền) | done (#212) |

# Capacity + Sizing (yêu cầu 28/11: rà UI/UX, số liệu, hiệu năng, tính năng — làm sau F11)
Nguồn: khảo sát chỉ đọc `scratchpad/capsize/REVIEW.md` (demo 2 + 30 vCenter, parity script, ui_audit 0 lỗi).
## Quyết định
- D-C1: cluster định danh theo (vcenterKey, cluster) ở cả `capacity.py` và `core.js` (quy tắc 3) — hai cluster khác vCenter không chia tải. `name` giữ tên cluster (người gọi dùng), thêm `vcenterKey` + `label` ("<cluster> · <vCenter>" chỉ khi trùng tên giữa vCenter). Bộ lọc Phạm vi theo tên cluster giữ nguyên (lọc), chỉ phép gom đổi.
- D-C2: mã đối soát cluster (CCPU / CRAM) thêm vcenterKey → mã đổi một lần; ghi trong docs + PR.
- D-C3: mỗi PR một nhóm: A = định danh cluster (Cao), B = sửa đúng + hiệu năng + UI/UX, C = tính năng (người dùng chọn).
## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-28 | (PR-A, sau F11) Gom cluster theo (vCenter, cluster): giữ `getClusterList` / `get_cluster_list` (tên, cho bộ lọc), thêm hàm nhóm theo cặp; `capacity.build_cluster_rows` / `evaluate_ha_headroom` / finding cluster + `core.js` `buildClusterRows` / findings / HA; `vcenterKey` None / undefined → "" ở cả hai bên, sắp theo luật tường minh giống nhau (C-114); người dùng: `planning.build_plan` (C-113), `whatif.js`, `executive.js`, inbox (khoá `cap|<tên>` giữ nguyên khi tên duy nhất, thêm vCenter khi trùng; gợi ý CI theo `vc_key` — C-115), report_pdf, services/entities (lọc thêm vcenterKey), ask_ico (`cluster` = label), imports, sizing.js bảng hấp thụ, capacity.js (nhãn + `uiEntityLink` cluster); test parity cả danh sách phát hiện trên fixture 2 vCenter trùng tên + 1 ca thiếu vcenterKey; test một vCenter → alertKey không đổi | Cao | done (#213) |
| T-29 | (PR-B) Sửa đúng: glyph / nhãn mức phát hiện (warning = THEO DÕI, nhãn "sát / vượt ngưỡng"), tìm phát hiện khớp IP, lọc host ở Phát hiện, sắp NaN datastore JS = Python, nhãn KPI "Đã dùng / Tổng", Sizing: chữ TCO đúng `tco_years`, profile có VM không vừa host không được đề xuất, bảng hấp thụ đủ 4 mức theo `getStatusForPct`; test `size_profile` làm tay | TB (quy tắc 3) | done (#214) |
| T-30 | (PR-B) Hiệu năng: phát hiện tính một lần mỗi lần render + nhớ theo dữ liệu / bộ lọc (J/K không tính lại); `buildClusterRows` gom một lượt O(n) (cả Python); Tổng quan không gọi 2 lần | TB | done (#214) |
| T-31 | (PR-B) UI/UX: Sizing — kết luận hấp thụ ngay dưới "Kết quả sizing", biểu đồ phân tích gập; giữ khối "Chỉnh nhanh giả định" (tính lại tức thì, C-116) nhưng gập nhóm giả định trùng ở cột trái; Capacity — biểu đồ 10 host bấm được → thẻ host, 390 px dùng danh sách; phát hiện "Thông tin" ẩn mặc định (bật được); class thay style inline | TB | done (#214) |
| T-32 | (PR-C1) Cột N+1 trên bảng cluster (Tổng quan) từ HA sẵn có; tiềm năng thu hồi theo cluster (gom phát hiện cấp dư / idle → vCPU / RAM, link trang Thu hồi) + cluster đích Sizing (gộp T-33: hấp thụ theo cluster đã có, thêm chọn cluster đích trên trang) | TB | done (#215) |
| T-33 | (gộp vào T-32) Sizing: kiểm hấp thụ theo cluster đích (chọn cluster thật, N+1 sau khi thêm) | — | merged into T-32 |
| T-34 | (PR-C) Lưu / mở / chia sẻ kịch bản Sizing trên server (bảng mới, owner + chia sẻ, audit) | Cao (schema, auth) | done (#216) |

## PR-D — sửa critique (done #217)
## Proxmox guest agent (PR riêng)
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-36 | Đọc IP / OS / hostname qua QEMU guest agent (opt-in theo nguồn, mặc định tắt) + IP LXC; whitelist path; ngoại lệ quy tắc 1 | Cao (quy tắc 1) | done (#218) |

# Cowork đánh giá lại UI/UX toàn app (bước 6)
Nguồn: `.vibe/ref/ux-review-2026-11-28.md` (83 trang × 2 khổ: 0 lỗi bố cục; 15 điểm).
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-37 | (PR-E1) Pill đúng 4 chữ MASTER toàn app + test tĩnh; storage alert map; whatif N+1 | TB | done (#219; map / wrapper: C-155 deferred) |
| T-38 | (PR-E1) Điều hành nêu nguồn mức; chưa có nguồn ≠ 0 %; bóng cuộn bảng; Nhật ký thay đổi danh sách trước; IP cạnh VM ở Inbox / sự cố; chữ Anh assess; gập quy tắc admin; Xoá vào chi tiết; ui_audit đọc routes | TB | done (#219) |
| T-39 | (PR-E2) Khối kết luận cho 5 trang vận hành (Lệch cấu hình, Vòng đời, Nghẽn, DR, Đối soát) + cổng Owner | TB | done (#220) |
| — | Mục 11 (link thẻ cluster ở Điểm sức khoẻ / Lệch cấu hình): Deferred — chờ thẻ cluster L3 | — | deferred |
