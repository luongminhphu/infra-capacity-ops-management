# RG — Đồ hoạ tủ rack, biểu tượng thiết bị, báo cáo danh mục (23/12/2026, đã qua Gate 1)

# Mục tiêu
Nhìn sơ đồ tủ (web, PDF, Excel) nhận ra ngay loại thiết bị; có bộ biểu tượng riêng cho máy chủ, switch, router, lưu trữ, load balancer, firewall; một báo cáo "Danh mục thiết bị và tủ rack" PDF + Excel đủ đẹp để gửi ra ngoài phòng.

# Ngoài phạm vi
Email trình thiết bị trên 5 năm (thread khác, sau thread này); ảnh thật của từng model; sửa báo cáo "Rack & điện" và "Thiết bị dùng từ 5 năm"; bảng / cột DB mới; vẽ sơ đồ phòng 3D.

# Bản mẫu (chạy bằng calc.analyze / calc.elevation thật, dữ liệu giả)
`/mnt/project-files/rack-graphics/`: `mau-danh-muc-thiet-bi-tu-rack.pdf|xlsx`, `bo-bieu-tuong.png`, `tu-rack-web-*.png`, mã ở `proto/`.

# Quyết định
- D1 Một nguồn hình: `frontend/img/devices.svg` (sprite tĩnh ~38 KB, gzip ~5 KB; `<symbol id="ic-…">` 24×24 và `f-<loại>-<1|2>` 480×44/U, màu ghi trong thuộc tính, vạch loại lấy `fill` kế thừa). Web `<use href="img/devices.svg#…">`; Python đọc cùng file (đường dẫn như `main.FRONTEND_DIR`), chèn ruột symbol vào SVG inline của PDF. Không chép hình ở hai nơi.
- D2 Máy cao hơn 2U ghép từ tấm 2U + 1U. Mặt sau dùng 3 tấm chung (máy 1U, máy 2U, thiết bị mạng).
- D3 Loại để vẽ `draw` tính ở backend (`dc_assets.draw_kind`): `kind` → nếu trống thì `suggest_kind` → nhóm. SR server, ST storage, SW network, RT router, LB lb, FW firewall; mã khác → theo nhóm (server / storage / network) hoặc `other`. Chỉ để vẽ và gom nhóm báo cáo, không ghi vào sổ. Thêm `draw` vào dòng `racks.service.report` và `dc_assets.listing`.
- D4 Hình không mang trạng thái: đèn trên mặt máy cùng một màu xanh nhạt, không xanh lá / đỏ. Trạng thái vẫn là pill / glyph 4 mức cạnh tên.
- D5 Web: hình bên trái, tên + model + W bên phải trên nền trang (chữ theo token, đạt AA cả hai theme); cả hàng là nút bấm sửa như cũ. Giữ: lỗi vị trí (viền đỏ + glyph), lỗi phần cứng OME, chồng U chia cột, giữ chỗ, mặt trước / sau, 0 U. Khung tủ 24 px/U.
- D6 PDF "Bản vẽ mặt tủ" thay hình mới: mặt trước · nhãn · mặt sau trên một trang, thanh U / kW / kg. Giữ `calc.elevation` làm nguồn vị trí, giữ danh sách "Không chiếm U" và "Chưa vẽ được".
- D7 Báo cáo mới `GET /api/assets/dc/catalog.pdf|xlsx` (`?site=` như `/api/racks`), mọi người dùng đủ phạm vi app. PDF vào Kho báo cáo, không có mã hợp đồng Opex (như aged-report). Thứ tự: Tổng kết → Cơ cấu theo loại → Tủ rack (hình nhỏ, 4 tủ / hàng) → Bản vẽ từng tủ → Danh mục theo loại (cuối, để trang cuối được phép vơi).
- D8 Một nguồn số `dc_assets.catalog(db, today, limit, warn, site)` ghép `listing` (bỏ `removed`, bỏ thành phần) với `racks.service.report`; đếm theo `qty`; thiết bị chưa đặt tủ vẫn có trong danh mục, ghi "Chưa đặt tủ". Mức đánh giá = `evaluate` sẵn có, không đặt luật mới. Bảo hành: 3 trạng thái còn / hết / chưa ghép hợp đồng, không gộp "chưa ghép" vào "hết".
- D9 Excel: 4 sheet Tổng quan (ô số, bảng loại có biểu tượng PNG, bảng tủ) · Danh mục thiết bị (lọc, cố định tiêu đề, ngày thật, thanh dữ liệu) · Tủ rack · Mặt tủ (vẽ bằng ô gộp, màu theo loại, mỗi tủ một khối). PNG biểu tượng dựng từ sprite bằng WeasyPrint + pypdfium2, cache một lần mỗi tiến trình. Dùng `excel_style`, `ext_cell` cho mọi chuỗi ngoài.
- D10 Màu vạch loại lấy từ `COLORS` / `SERIES` sẵn có; màu vỏ máy là một bảng nhỏ trong sprite, ghi vào MASTER §7 và skill hsc.

# Chốt sau Gate 1 (thắng D1–D10 khi khác nhau; lý do ở challenges-draft.md)
- D1b Bộ sinh `backend/scripts/gen_device_sprite.py` là nguồn, sprite là file sinh có test so khớp. Sinh lại, không chép `proto/devices.svg` (ổ chung chèn thêm metadata). URL web không có `?v=`. Test: sprite chỉ chứa `<symbol>`.
- D3b Mã loại tự thêm: theo `grp` SEC + category network → firewall, còn lại theo nhóm. Loại lạ (`dc_rack_item.kind`) → tấm `other`, không bao giờ KeyError. Router có tấm riêng, không dùng tấm switch.
- D5b Web không ghi hex: vạch loại, khung tủ, số U là token mới trong `tokens.css`; PDF lấy `COLORS`; bảng màu vỏ máy chỉ ở sprite.
- D6b Nhãn cột giữa dựng từ block của `calc.elevation` (uid, span); máy trong `extra` chỉ nằm ở "Chưa vẽ được". Nhãn mặt sau dài thì xuống dòng / thu chữ, không cắt im lặng; W luôn có. Chiều cao U = `room / uCount` như bản hiện tại.
- D7b (Gate 2: hạ còn 20 tủ, `draw.MAX_DETAIL`) Trên 30 tủ: danh mục chỉ in hình nhỏ và ghi rõ "bản vẽ từng tủ xem báo cáo Bản vẽ mặt tủ". Tiêu đề đánh số theo thứ tự, không theo id. Pill Tổng kết ghi "Tuổi và bảo hành", pill tủ ghi "U và điện". Mọi route catalog gọi `opex_detail=False`, cả PDF lẫn Excel.
- D8b Site: thiết bị đã đặt tủ theo site của tủ (cùng luật `racks.service.report`); chưa đặt tủ theo `siteCode` của `listing`; `site=none` = tủ chưa gán site + thiết bị không xác định được site. Khi lọc, in "n thiết bị chưa xác định site không nằm trong báo cáo".
- D8c Đếm theo `qty`, nhãn "thiết bị". Không lọc thì tổng = `listing().summary.total`, số từ 5 năm = `aged_report().kpis.devices` (test so trực tiếp). Bảo hành 4 trạng thái theo `HW_STATE_TEXT`; `nocover` còn hạn = "Không mua bảo hành", không tính là hết. Chữ dùng: "hết hợp đồng bảo hành phần cứng". Dòng `qty` > 1 ghi "cần tách dòng để vẽ".
- D9b Biểu tượng Excel là 7 file PNG tĩnh do bộ sinh xuất ra, không dựng lúc chạy.

# Tiêu chí hoàn thành
- [ ] `pytest tests/test_dc_catalog.py tests/test_racks_elevation_pdf.py tests/test_report_center.py tests/test_pdf_fill.py` qua; toàn bộ test qua.
- [ ] Test: `draw_kind` cho 9 mã mặc định + mã tự thêm + trống; tổng theo loại = tổng thiết bị (qty); lọc site; tên có `<` / `=` không thành HTML / công thức; máy 3U, 5U đủ tấm; mọi id mà Python / JS gọi đều có trong sprite.
- [ ] Mỗi trang PDF trừ trang cuối đầy ≥ 85 %, với 1, 3, 5 và 20 tủ; tủ 60 U vẫn một trang.
- [ ] Đo và ghi thời gian + RSS cho 4 / 20 / 30 tủ (mẫu trong container cloud: 4 tủ 3,0 giây, 20 tủ 15,5 giây, 1,6 MB); test chỉ in số, không đặt ngưỡng sát.
- [ ] Test: 2 máy chồng U, 1 máy ngoài tủ, tủ không site + thiết bị có site, tên tủ `<script>`, brand / model / ngày None, loại thụ động lạ.
- [ ] `ui_audit.js` ở 1440 và 390 px, sáng và tối, không tràn ngang.

# Task (một PR, tên "RG: Đồ hoạ tủ rack và danh mục thiết bị")
| ID | Việc | Phụ thuộc | Rủi ro | Trạng thái |
|---|---|---|---|---|
| T-01 | Sprite, `draw_kind`, `racks/draw.py` (đọc sprite, vẽ tủ), test | — | TB | done |
| T-02 | PDF Bản vẽ mặt tủ theo hình mới | T-01 | TB | done |
| T-03 | Web: `rkDiagram` mới, biểu tượng ở danh sách + thẻ thiết bị, CSS | T-01 | TB | done |
| T-04 | `catalog()` + PDF + Excel + route + `exports.py` + Trung tâm báo cáo + `gen_api_client.py` | T-01, T-02 | Cao | done |
| T-05 | `tokens.css` đã ở T-03; MASTER, `DESIGN.md`, `.impeccable/design.json`, hướng dẫn chi tiết, CLAUDE.md, HISTORY | tất cả | Thấp | done |

# Uỷ quyền merge
Chủ SP 23/12/2026 00:21 (giờ VN), trong thread: “Tự động merge PR sau khi done” — PR RG được merge vào main khi Gate 2 và toàn bộ test đạt.
