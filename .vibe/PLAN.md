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
| T-03 | Frontend: L1 chuyển thẻ, L5 ~15 tên → link, L7 (VM → client backup, thẻ host hiện khối OME + link cảm biến), L10 breadcrumb theo trang đi tới, link thiết bị DC kèm vCenter | TB | todo |
| T-04 | Backend + incidents.js: O3 giao sự cố bằng danh sách người dùng + backend kiểm người nhận; host_card trả `ome`; dc_assets trả `vcenterKey`; test tĩnh link `#/…` ↔ routes.js | TB (auth: endpoint người nhận) | todo |
