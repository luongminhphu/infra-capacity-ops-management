# ICO Design System — MASTER (nguồn sự thật duy nhất)

> Áp dụng cho web (`frontend/`), báo cáo PDF (`report_*.py`, `pdf_kit.py`) và Excel (`excel_style.py`).
> Trang có quy tắc riêng nằm ở `pages/*.md` và **ghi đè** file này cho trang đó.
> **Nguồn thiết kế web (02/12/2026): infra-ops `docs/design-system.md`** (sáng và tĩnh, nét kẻ mảnh, một màu nhấn xanh logo
> `#074B9B`, Inter + JetBrains Mono, icon rail + menu con) **+ quyết định chủ sản phẩm 02/12/2026**: theme theo hệ điều hành
> (Theo hệ thống / Sáng / Tối), giữ 4 mức trạng thái của ICO (THEO DÕI vẫn là hổ phách), menu con luôn hiện, chữ thân 14 px,
> làm toàn bộ một lượt. Kế hoạch / lý do: `.vibe/PLAN-infraops-style.md`.
> Khung "Bàn xử lý" (kết luận trước, danh sách → chi tiết, bullet bar) từ đợt 16/11/2026 vẫn giữ; bối cảnh: `docs/design/redesign/`.

## 1. Nguyên tắc

1. **Hai bộ nhận diện, tách bạch** (quyết định 16/11/2026, giữ nguyên):
   - **App web:** hệ infra-ops (§2–§8). Lịch sử: bảng “Phòng máy” + Be Vietnam Pro (16/11 – 01/12/2026) đã thay ngày 02/12/2026.
   - **Báo cáo PDF / Excel:** **vẫn là HSC Design System** (màu HSC, Inter / Calibri) — xem §9. Đợt infra-ops không đổi báo cáo;
     không chép màu web sang báo cáo và ngược lại.
   Cả hai đều phải đạt WCAG 2.2 AA.
   - Giữ cứng khi đổi bảng màu / font web: WCAG 2.2 AA, font có subset `vietnamese` tự host, §3 (4 mức trạng thái glyph + nhãn),
     §4 số vi-VN. Mỗi lần đổi ghi lý do vào bảng tương ứng; `ui-ux-pro-max` là nguồn tham khảo.
2. **Kết luận trước, bằng chứng sau.** Trang tổng quan và báo cáo mở bằng một câu kết luận + trạng thái.
3. **Danh sách → chi tiết, không rời trang.** Mọi đối tượng có thể xử lý (việc, Opex, hợp đồng, báo giá, host, VM)
   mở ở khung chi tiết bên phải; < 1024 px thì chi tiết chiếm toàn màn.
4. **Trạng thái đọc được không cần màu**: hình biểu tượng + độ nặng + nhãn chữ.
5. **Số liệu do code tính** (`capacity.py` ⇄ `core.js`). Giao diện không làm tròn khác nhau giữa web, PDF, Excel.
6. **Sáng và tĩnh**: nền trắng, cấu trúc vẽ bằng nét kẻ mảnh, bóng gần như không có, màu nhấn xanh logo chỉ cho hành động chính và
   link; màu trạng thái chỉ khi có việc cần chú ý. Không gradient, không thẻ lồng thẻ.

## 2. Màu web (infra-ops)

Token: `frontend/css/tokens.css`. Theme: `js/theme-init.js` luôn đặt `<html data-theme="light|dark">` = lựa chọn đã lưu
(**Theo hệ thống** / Sáng / Tối, mặc định theo `prefers-color-scheme`, đổi theo khi OS đổi), `:root` mang theme tối làm dự phòng
khi không chạy JS. JS đọc theme qua `icoTheme` / `uiTheme()`, không đọc `data-theme` trực tiếp. Tên token ngữ nghĩa của ICO giữ
nguyên (`--bg-app`, `--text-primary`, `--status-*`, `--btn-*`…), chỉ giá trị theo infra-ops (`paper` / `surface` / `surface-2` /
`line` / `control-border` / `primary` / `focus` / `rail`). Vai trò nền nhạt: `--selected-bg` (mục đang chọn), `--brand-tint` +
`--brand-tint-border` (hộp ghi chú), `--selection-bg`, `--row-hover`, `--row-best`, `--track-bg`, `--status-warn-border` /
`--status-crit-border`, `--danger-fg`.

| Vai trò | Token | Sáng | Tối | Nguồn |
|---|---|---|---|---|
| Nền app / bề mặt | `--bg-app` `--bg-surface` | `#FFFFFF` `#FFFFFF` | `#0B1120` `#111A2C` | infra-ops `paper` / `surface` |
| Bề mặt 2 / nổi | `--bg-surface-2` `--bg-elevated` | `#F4F6F9` `#E9EDF3` | `#18233A` `#1F2D48` | `surface-2` (đầu bảng, hover, code) |
| Rail | `--bg-rail` | `#FAFBFC` | `#0E1626` | `rail` |
| Nét kẻ | `--border` `--border-strong` | `#E4E8EE` `#C2CCDA` | `#233049` `#33425F` | `line` / `line-strong` (trang trí) |
| Chữ chính / phụ / mờ | `--text-primary` `--text-secondary` `--text-tertiary` | `#111827` `#3D4757` `#5B6472` | `#E5EAF3` `#B4BFD1` `#95A1B6` | `ink` / `muted`; mờ là mức thấp nhất cho chữ |
| Link / thương hiệu | `--text-brand` `--brand` | `#074B9B` | `#79AEF0` | `primary` (xanh logo HSC) |
| Focus | `--focus-ring` | `#074B9B` | `#A5C9F5` | `focus` (outline 2 px, offset 2) |
| Nút chính | `--btn-primary-bg` / `-fg` | `#074B9B` / `#FFFFFF` | `#79AEF0` / `#0B1120` | `primary`; hover `#053A7A` / `#A5C9F5` |
| Viền ô nhập | `--field-border` | `#74819A` | `#6F7D97` | `control-border` (≥ 3 : 1, WCAG 1.4.11) |
| Mục đang chọn | `--selected-bg` | `#E3ECF8` | `#132A4D` | `primary-soft` |
| Bóng thẻ | `--shadow-card` | slate 4 % (rất nhẹ) | không | `shadow-card` chỉ ở theme sáng |

Một màu nhấn: xanh logo. Xanh nghĩa là "bấm được / đang chọn / đang focus"; không dùng xanh cho chữ trang trí hay nền khối.
Không dùng xanh lá cho nhấn (trùng AN TOÀN).

**Tương phản** (đo bằng `.vibe/ref/contrast.py` từ `tokens.css`, kết quả `.vibe/ref/contrast-IS01.txt`, 0 FAIL ở cả hai theme —
ghi lại trong PR mỗi khi đổi token):

| Cặp | Sáng | Tối |
|---|---|---|
| `--text-primary` trên nền app / bề mặt / bề mặt 2 / nổi | 17,74 / 17,74 / 16,39 / 15,10 | 15,60 / 14,40 / 12,98 / 11,39 |
| `--text-secondary` trên bề mặt (thấp nhất trên mọi bề mặt) | 9,39 (7,88) | 9,37 (7,41) |
| `--text-tertiary` trên bề mặt (thấp nhất) | 5,98 (5,02) | 6,67 (5,27) |
| `--text-brand` trên bề mặt (thấp nhất) | 8,44 (7,08) | 7,55 (5,98) |
| Chữ nút chính trên nền nút (hover / nhấn thấp nhất) | 8,44 (11,10 / 13,78) | 8,18 (11,00 / 6,56) |
| `--field-border` trên nền app / bề mặt / bề mặt 2 (≥ 3) | 3,93 / 3,93 / 3,63 | 4,53 / 4,19 / 3,77 |
| `--focus-ring` trên bề mặt (≥ 3) | 8,44 | 10,16 |
| Series biểu đồ s1 / s2 / s3 trên bề mặt (≥ 3) | 4,42 / 5,06 / 4,60 | 4,78 / 4,55 / 4,91 |

## 3. Trạng thái (4 mức + NA)

Nhãn và class lấy từ `getStatusForPct` / `combineStatus` (core.js) và `derived_status` (Chi phí). Không tự đặt nhãn.
Token: `--status-ok` / `--status-warn` / `--status-bad` / `--status-crit` (+ `-bg`, `--status-crit-solid`, `--status-crit-ink`,
`--status-warn-glyph`). Màu lấy từ vocabulary trạng thái của infra-ops (ok = `done`, warn = `waiting`, crit = `failed`) + một
cam riêng cho CẢNH BÁO (infra-ops chỉ có 3 mức). Nguồn: infra-ops §Colour; quyết định 02/12/2026 (giữ 4 mức, THEO DÕI amber);
`--domain ux` “Color Only”.

| Nhãn | class | Biểu tượng (lucide) | Hình thức | Màu glyph sáng / tối |
|---|---|---|---|---|
| AN TOÀN | `ok` | `circle-check` | viền mảnh, không nền | lục `#166534` / `#4ADE80` |
| THEO DÕI | `warn` | `eye` | nền hổ phách nhạt | hổ phách `#8A6100` / `#F2C14E` |
| CẢNH BÁO | `bad` | `triangle-alert` | nền cam nhạt + vạch trái 3 px | cam `#B93A0B` / `#FB923C` |
| VƯỢT NGƯỠNG | `crit` | `octagon-x` | **khối đặc** đỏ `#B91C1C`, chữ trắng (6,47) | trắng |
| NA | `na` | `circle-dashed` | nền xám nhạt | chữ phụ |

- **Chữ nhãn luôn là mực** (`--text-primary`), trừ VƯỢT NGƯỠNG (trắng trên khối đặc). Pill **bo tròn** (`--radius-pill`). Báo cáo PDF giữ sắc HSC (§9).
- Chữ màu trạng thái trên bề mặt ≥ 4,5 (sáng: ok 7,13 · warn 5,54 · bad 5,72 · crit 6,47; tối: ok 9,98 · warn 10,36 · bad 7,68 · crit 6,28).
- Web: `.pill.<cls>` vẽ glyph bằng `::before` + `mask` (SVG `data:`), nên mọi chỗ gọi `uiPill()` tự đúng.
- PDF: `report_pdf.status_pill()` vẽ glyph SVG inline, cùng quy tắc.
- Số to có màu (`.tone-*`) chỉ dùng cho số ≥ 18 px; nhãn nhỏ không tô màu trạng thái.
- Mức ưu tiên (`prio-cao/tb/thap`) **không phải trạng thái**: không có glyph, chữ mực.
- **Nhãn trung tính** (loại, nguồn, phân loại HĐH, “Lịch sử”, “Demo”, “ghi đè”) dùng `uiTag(label, title)` — viền mảnh,
  không glyph. Không mượn `pill ok/crit` để tô một nhãn không phải trạng thái. Không viết `<span class="pill …">` bằng tay:
  `uiPill` / `uiTag` lọc tone và escape nhãn. Nguồn: `--domain ux` “Color Only”; audit FE-23 (vòng 2).

## 4. Chữ

- **Web:** **Inter Variable** (subset `latin` + `vietnamese`, woff2 tự host ở `frontend/vendor/inter-5.3.0/`, SIL OFL) cho mọi chữ giao
  diện; **JetBrains Mono** chỉ cho mã máy / serial / IP / mã đối soát / OPX- … (`frontend/vendor/jetbrains-mono-5.2.5/`). Không CDN.
  Nguồn: infra-ops §Typography. Lịch sử: Be Vietnam Pro đã gỡ ngày 02/12/2026.
- **PDF:** Inter từ gói Debian `fonts-inter` (HSC), dự phòng Noto Sans; mã đối soát DejaVu Sans Mono. **Excel:** Calibri.
- Thang web: **12 · 13 · 14 (thân) · 16 · 20 · 28** (`--fs-*`; 12 là nhỏ nhất, 13 ô bảng / chữ phụ, 14 thân, 16 tiêu đề panel,
  20 tiêu đề trang và câu kết luận, 28 số KPI). Nhãn rail 11 px là ngoại lệ duy nhất của infra-ops. Số dùng `tabular-nums`.
  Nguồn: infra-ops §Typography; quyết định 02/12/2026 (thân 14 px, không 15–16 px); `--domain ux` “Line Height” (14 / 22 = 1,57).
- **Ô nhập trên điện thoại (< 640 px): 16 px** để iOS không tự phóng to (quick-reference `readable-font-size`; Q8).
- Không viết hoa toàn bộ cho nhãn nhóm / tiêu đề bảng (ALL CAPS chỉ cho nhãn trạng thái).
- **Định dạng số vi-VN ở mọi nơi người đọc**: `1.234.567` · `1.234,5` · `0,64x` (web, PDF, chữ trong Excel). Phần trăm: **web `9,6 %`**
  (dấu cách không ngắt U+00A0; vòng chấm 23/12/2026), PDF / Excel và câu chữ máy chủ sinh (dùng chung với PDF, Discord) giữ `9,6%`.
  Web: `fmtInt` / `fmtNum` / `fmtPct` / `fmtX` (core.js), `uiNumber` / `uiMoney` (ui.js), Chart.js `locale = 'vi-VN'`.
  Python: `vn_num` / `vn_g` (`shared/text.py`), qua `fmt_num` / `fmt_int` / `fmt_pct` của `report_pdf.py`.
  Giữ số thuần (dấu chấm, không nhóm) cho dữ liệu máy đọc: CSV, dữ liệu biểu đồ, toạ độ SVG, độ rộng CSS, công thức Excel;
  ô số Excel vẫn là số. Nguồn: `--domain ux` “Number Formatting”; quyết định Q7 (16/11/2026).

## 5. Khoảng cách, bo góc, đổ bóng, chuyển động

- Khoảng cách: 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64 (`--space-1…8`); hai vùng bấm cạnh nhau cách ≥ 8 px.
- Bo góc (`--radius-*`): **4** ô / chip nhỏ · **6** control, nút · **10** panel, thẻ, dialog · **14** lớp nổi lớn · **pill** nhãn trạng thái
  và chip lọc. Nguồn: infra-ops §Layout (radius theo cấp bậc).
- Bóng: thẻ / panel gần như phẳng — `--shadow-card` chỉ ở theme sáng (slate 4 %), theme tối không bóng; lớp nổi (dialog, popover)
  dùng `--z400`. Không gradient, không thẻ lồng thẻ.
- Control: 36 px mặc định; **< 1024 px: nút, ô nhập, tab, dòng danh sách, mục menu ≥ 44 px** (`--control-h-lg`); không dưới 24 px
  ở mọi nơi (WCAG 2.5.8). Dòng bảng 36 px (thoải mái 44 px).
- Icon (lucide): `--icon-sm` 14 · `--icon-md` 16 · `--icon-lg` 20.
- Chuyển động: **màu / nền 150 ms** (`--motion-base`, 100 / 200 ms cho nhanh / chậm), `cubic-bezier(.2,0,0,1)`. Chỉ chuyển động khi
  người dùng thao tác; **tắt hết khi `prefers-reduced-motion`**. GSAP / scroll reveal bị loại. Nguồn: infra-ops; D6 kế hoạch
  02/12/2026; `--domain ux` “Duration Timing”, “Reduced Motion”.

## 6. Bố cục & điều hướng

- **Vỏ app** (theo infra-ops `AppShell`, quyết định 02/12/2026): **icon rail 76 px** = các miền *Vận hành* · *Quy hoạch* · *Tài sản & Tuân thủ* ·
  *Tài chính* (+ *Hệ thống* ở đáy rail), nhãn 11 px dưới icon; **menu con 248 px luôn hiện** = các mục của miền đang mở, có **số việc**
  từng mục (badge Inbox: `5 việc`, số trung tính **không kèm mức**: mức của một chủ đề chỉ do câu kết luận của trang nói, badge đỏ cạnh trang AN TOÀN từng bị đọc là mâu thuẫn; critique 25/12/2026); trên rail chỉ là **chấm** trung tính, số đọc ở menu con; **< 1024 px** menu con thành dải cuộn ngang dưới topbar; **< 640 px** rail thành **thanh tab đáy 56 px**.
  Skip link, `nav` / `main`, chuyển trang thì focus về `h1`, `scroll-padding` chừa topbar và thanh tab đáy. Bảng route duy nhất
  `routes.js` (`MENU`, `PAGES`, `VIEWS`, icon từng miền). Mỗi mục ≥ 2 tab (mục một tab gộp vào mục gần nhất; ngoại lệ duy nhất: “Hồ sơ chứng từ” là mục riêng của miền Tài chính, chủ sản phẩm quyết 03/12/2026 — thanh tab ẩn khi chỉ có một tab); tính năng giống nhau ở
  cùng một mục; hai tab không trùng tên (trừ “Tổng quan” — tên mục đã nói là tổng quan của gì); tên tiếng Việt, thuật ngữ ngành (Capacity, Backup, License, Opex) giữ nguyên.
  Đổi vị trí tab thì đường dẫn cũ vào `PATH_ALIASES` (`routes.js`).
  Tab trong trang là **link trong `<nav aria-label="Trang con">`** (nút có `aria-current="page"`), không phải ARIA tab: chúng đổi
  trang; từ 3 tab, dưới 640 px thay bằng một ô chọn *Mục*. **Mọi mục đi bằng tab**, không có cây con ở menu trái; mục quá 8 tab thì
  tách thành mục mới, giữ đường dẫn cũ bằng `base`, và `parent` ghi tên họ chung ở menu (*Cài đặt*) để câu “Cài đặt → Cảnh báo” vẫn đúng
  (chủ sản phẩm chọn 23/12/2026).
  Tiêu đề trang (`h1`) là tên tab đang mở, dòng nhỏ là tên mục; tab “Tổng quan” hoặc mục một tab thì tiêu đề là tên mục, dòng nhỏ là miền.
  Thẻ của mọi loại đối tượng dùng một khung, luôn nằm ở *Kiểm kê*: một trang, mỗi mảng một dòng (mức, tên, câu, nút chính, *Chi tiết* mở tại chỗ), mảng cần xử lý đứng đầu; không dữ kiện
  nào ở hai chỗ. Nguồn: chủ sản phẩm chọn 23/12/2026 (phương án A cho thẻ VM), mở rộng cho mọi thẻ ở vòng chấm sau.
  Tên tab là tên duy nhất của tính năng: nhãn trang, tiêu đề, thẻ trang chủ (`inbox.SOURCE_LABELS`) dùng đúng tên đó
  (`test_frontend_markup.py`). Nguồn: critique Impeccable 22/11/2026 (khối tab Cài đặt cao 446 px ở 390 px; tab ARIA không có
  phím mũi tên; tên lệch giữa trang chủ / menu / Trung tâm báo cáo).
  Nguồn: quyết định hướng C (16/11/2026); quyết định 21/11/2026 (gom nhóm sau critique Impeccable: License ở 3 mục, phần cứng
  ở 4 chỗ, 3 mục một tab, 2 tab “Kế hoạch năm sau”); `--domain ux` “Active State”, “Consistent Help”; ``--domain ux` “Navigation Pattern”; infra-ops §Layout.
- **Topbar 48 px**: tìm kiếm Ctrl + K (điện thoại chỉ icon), chip trạng thái nguồn, đồng bộ, **chọn theme** (Theo hệ thống / Sáng / Tối), tài khoản.
  Tiêu đề trang (`h1`) + tab trong trang (`#/<mục>/<tab>`) nằm ở đầu nội dung. Phạm vi (vCenter / cluster / host) nằm **trong** trang,
  ngay trên nội dung, không đẩy topbar xuống nhiều dòng.
- **Khung danh sách → chi tiết**: danh sách trái (`minmax(380px, 44%)`), chi tiết phải; danh sách là
  `role="listbox"` + `aria-activedescendant`, phím J / K / ↑ ↓ / Home / End, Enter vào chi tiết; chi tiết `aria-live="polite"`.
  Một bộ helper cho mọi trang (ui.js): `uiListKeys`, `uiListSelect`, `uiFocusDetail`, `uiPaneOrDialog`, `uiPanelDialog`. Khoá dòng là
  mã / tên đối tượng, không phải chỉ số mảng.
  Nguồn: quyết định hướng C (16/11/2026); `--domain ux` “Keyboard Navigation”. `search.py` **không có kết quả phù hợp
  trong dữ liệu** cho mẫu list → detail (`master detail list`, `list detail split view`).
- **Chi tiết đối tượng** (P1c, quyết định 13/12/2026): danh sách + khung phải (≥ 1024 px) → **sheet toàn màn hình** có nút
  “Về danh sách” (< 1024 px); Back, Esc và nút đều đóng sheet và hỏi nếu có ô đã sửa (`uiTrackDirty` / `uiMayLeave`). Chọn dòng ở
  màn rộng ghi khoá vào hash bằng `replaceState`, không render lại; split khai `data-sel-param` — đóng sheet trên điện thoại xoá
  tham số chọn khỏi URL (URL về danh sách), vẽ lại không mở lại sheet (`uiSheetKeep` giữ sheet đang mở qua lần vẽ lại, `uiSelHash`
  chỉ ghi hash khi người dùng chọn). Vào trang ≥ 1024 px tự chọn dòng đầu (`uiListPick`), < 1024 px không tự mở sheet; link có
  tham số chọn mở sheet. Mở sheet → focus “Về danh sách”, đóng → focus dòng đã chọn. Chuẩn là `.hm-split` + `uiSheet`; Tài chính giữ `uiPaneOrDialog`
  (nhánh hẹp = `#spDialog.ui-sheet-dlg`, cùng dáng sheet). Hộp thoại chỉ cho xác nhận / form ngắn; chi tiết mở từ **trang khác**
  (điểm sức khoẻ cluster ở Điều hành) là ngoại lệ giữ hộp thoại; hệ thống từ DR / showback / thẻ luôn mở ở khung qua `#/systems?id=`; `#/entity` là thẻ đầy đủ. Kiểm bằng `detail_audit.js`
  (skill `web-layout`).
- **Đầu khung chi tiết + thanh hành động** (P1c-2d, critique 13/12/2026, 28 → ≥ 36): mọi khung chi tiết mở bằng `uiDetailHead(tiêu đề, dòng phụ, pill)` —
  tiêu đề là `panel-title` `role="heading" aria-level="3"` (dưới tiêu đề panel mức 2; tiêu đề nhỏ trong khung là `div.sp-h` `aria-level="4"`, không dùng
  thẻ `<h3>` để khỏi nhảy cấp), dòng phụ muted (vCenter / nguồn / mã), pill mức ở **dòng riêng** (lý do đi cùng pill, không dính vào số liệu), rồi
  `sp-dl`. Mọi nút và liên kết của khung nằm trong một `.hm-d-actions` (`uiDetailActions`; sticky đáy trên điện thoại): hành động chính trước, thao tác
  phá huỷ (`btn-danger`) tự đẩy sang cuối thanh. Khung dẫn tiếp: datastore → thẻ datastore + Kiểm tra trước thay đổi; nhãn nút có động từ (“Mở thẻ host”).
  Dòng danh sách: glyph không tự là nhãn — `hm-r` ghi chữ mức khi ≠ AN TOÀN (`uiRowLevel`, AN TOÀN là chữ sr-only); trạng thái quy trình (Nháp, Đang
  dùng, dòng kế hoạch không cảnh báo, thiết bị chưa có ngày) là `lv-na` + `uiTag`, không phải AN TOÀN. Mặc định chọn dòng đầu ở ≥ 1024 px; khung Tài chính
  ghi `?line=` (kế hoạch) / `?vendor=` (NCC) vào URL khi chọn, vào trang với tham số đó mở đúng dòng (điện thoại: sheet).
- **Trang danh sách → chi tiết: một khung chung** (P1c-2f, critique 13/12/2026 lần 3 = 29/40, H4 Nhất quán kẹt ở 2 vì mỗi lần sửa xong lại có một trang làm khác;
  chủ sản phẩm cho phép đổi quy tắc khi cách mới tốt hơn). Khung chốt bằng helper và kiểm tự động (`detail_audit.js` cột *frame*), không vá từng trang:
  1. Thứ tự: **kết luận một câu** (`uiVerdict`, mọi trang) → **một card** gồm tiêu đề panel + thanh lọc + split (`uiListPage`) → khối phụ (KPI, biểu đồ, bảng; dài thì `<details>`).
     Trên 390 px danh sách là thứ đầu tiên sau kết luận (KPI nằm sau card).
  2. Thanh lọc (`uiListBar`): ô tìm luôn có nhãn “Tìm” hiện; trang có mức có công tắc “Chỉ mục cần xử lý”; chọn nhiều / hành động hàng loạt nằm trong hàng đầu
     danh sách; select ít dùng gom vào “Lọc thêm” (`details.ui-more`), tối đa 3 select hiện.
  3. Sắp xếp: mức xấu nhất trước, rồi số chính; ≥ 1024 px tự chọn dòng đầu = dòng xấu nhất.
  4. Dòng: glyph mức + chữ mức chỉ khi danh sách có mức; danh sách không có mức (NCC, dòng kế hoạch không cảnh báo) dùng `.hm-rows.no-lv`, không cột glyph
     (chấm tròn đứt vô nghĩa). Số tiền / số chính luôn có nhãn ngắn (“Opex … · Capex …”).
  5. Sheet điện thoại: `uiSheetBar(attr)` = “Về danh sách” (không kéo giãn) + **Trước / Sau** (đi dòng trước / sau như J / K, giữ sheet mở; `[data-ui-nav]`), cả ở
     `.hm-open` và `#spDialog.ui-sheet-dlg`; thanh hành động sát mép, không viền thừa bên dưới.
  6. Khung chi tiết: đầu → mô tả / số liệu → hành động / liên kết đi tiếp → **việc cần làm** → bằng chứng / lịch sử; mục không áp dụng thì ẩn. Mọi đối tượng nhắc tới
     (VM, host, datastore, mã Opex / Capex / hợp đồng) là liên kết, VM kèm IP (quy tắc 9).
- **Một kiểu gập / mở** (critique 23/12/2026, H4): mọi `details > summary` dùng chung mũi tên chữ V ở `marks.css` (xuống = đóng, lên = mở); không thêm dấu riêng (▸, +, marker mặc định) ở từng trang.
  Mỗi trang một khối kết luận; cùng một số liệu không xuất hiện hai dạng (thẻ + bảng) trên một trang. Lỗi form luôn có câu tóm tắt ở đầu form (`uiFormSum`).
  Mất kết nối máy chủ thì chip nguồn dữ liệu đổi thành “Mất kết nối máy chủ, thử lại”; thẻ lỗi 5xx luôn có mã để báo.
- **Thanh phạm vi chỉ hiện ở tab dùng nó** (`routes.js` `scope`; Sizing giữ phạm vi vCenter vì kiểm hấp thụ vào cluster hiện có), không thêm nút “Phạm vi báo cáo” thứ hai trong form: mọi tab của một trang dùng chung một thanh. Form giả định dài là lưới nhiều cột (`auto-fill minmax(220px,1fr)`, 1 cột ở 390 px), nhóm nâng cao là `details` thu gọn. Nguồn: critique Impeccable 11 (Quy hoạch capacity, H4 / H8).
- **Phạm vi nằm trong URL** (`svc` / `scl` / `sh`, `scope_filter.js`): tải lại, Back và đường dẫn chia sẻ ra đúng số; ô đang lọc được tô, có nút *Bỏ lọc*;
  tham số lọc của trang không dùng ba tên này. Bộ lọc owner là của riêng người dùng, không vào đường dẫn. Nguồn: critique 25/12/2026.
- **Bộ lọc đã lưu**: nút cạnh tiêu đề trang lưu nguyên đường dẫn đang lọc (tối đa 8), hiện ở đầu menu con và trong Ctrl K; vì vậy bộ lọc của trang mới phải nằm trong URL.
- **Bảng sắp xếp được** (`data-ui-sort`) có dấu ↕ khi chưa bấm. Ô chọn ghi ngay (`data-commit`) chỉ gửi khi Enter hoặc rời ô nếu dùng bàn phím. Lỗi khi ghi dùng `uiFail(tên việc, lỗi, thử lại)`.
- Phạm vi (vCenter / cluster / host) trên điện thoại (< 640 px) gom sau nút “Phạm vi: …” (`aria-expanded`). Nguồn: §7 “không
  quá 3 select hiện cùng lúc”; vòng 2 PR8.
- **Khối kết luận**: vạch trạng thái 4 px + trạng thái + một câu (Inter 20 px / 1,35, ≤ 72ch trên web để danh sách bắt đầu sớm, critique 25/12/2026; 28 px trên PDF,
  `text-wrap:balance`) + câu dẫn. Nguồn: quyết định 16/11/2026 (khối kết luận của hướng B).
  - **Hai cột từ 1360 px** (critique 25/11/2026: khối dừng ở 44ch, bỏ trống tới 940 px bên phải): trái = trạng thái + câu;
    phải (vạch mảnh ngăn) = ý bằng chứng + **việc cần làm tiếp** (nút "Xử lý N việc mở", cùng số với badge menu). Hẹp hơn:
    xếp dọc. Mọi trang dựng qua `uiVerdict` / `uiVerdictBand` (`ui.js`); không viết HTML khối kết luận bằng tay.
  - **Danh sách việc làm ngay nằm ở cột chính** (tham số `mainExtraHtml`, ngay dưới câu: Điều hành dùng cho nguyên nhân; Trang chủ không dùng khối này, xem `pages/trang-chu.md`),
    cột phải chỉ còn bối cảnh. Nguồn: critique 23/12/2026 (việc cần làm bị đẩy xuống dưới màn hình đầu).
  - **Câu kết luận nói đúng một ý**: điểm nặng nhất, nêu tên đối tượng, tối đa khoảng 90 ký tự; các điểm khác là ý phụ, xếp nặng trước.
    Mức nhẹ hơn mức của pill chỉ làm vế phụ (“Capacity an toàn, nhưng …”), không làm ý chính. Nguồn: critique 23/12/2026.
  - **Không nói số hai lần**: ý trong khối kết luận chỉ mang thứ dải KPI ngay dưới chưa có (nguyên nhân, xu hướng, việc cần làm);
    con số đã có ô KPI thì để ở ô KPI. Cùng một đối tượng đếm theo hai cách thì ghi rõ danh từ ("17 VM có snapshot · 12 tồn lâu").
- Co giãn theo **container query** cho khối; breakpoint trang chỉ còn 640 và 1024. Nguồn: `modern-web-guidance` “size-aware-styling”.

### Form, nhãn và độ dài chữ

Duyệt 17/11/2026: chủ sản phẩm yêu cầu áp dụng thống nhất sau đợt rà toàn app (PR “căn hàng cột”). Cách làm và script
kiểm: skill `web-layout`.

- **Ô nhập cùng hàng thẳng hàng** dù nhãn dài ngắn khác nhau: lưới mới dùng `.form-grid-aligned` (subgrid nhãn · ô · trợ
  giúp), lưới cũ `align-items:end`. Nguồn: `--domain ux` “Input Labels” (nhãn luôn ở trên / cạnh ô); quyết định 17/11/2026.
- **Nhãn một dòng, ~≤ 24 ký tự, chỉ gồm tên trường + đơn vị.** “Tuỳ chọn”, ví dụ, đơn vị tiền đưa vào `placeholder`;
  giải thích ngắn vào nút ⓘ (`data-tip`, §7); giải thích người dùng *cần* biết vào dòng trợ giúp `.field-help` (title không hiện trên
  điện thoại). Placeholder không thay nhãn. Nguồn: `--domain ux` “Input Labels”, “Form Labels”; `search.py` **không có kết quả
  phù hợp trong dữ liệu** cho “helper text” (hai truy vấn) — theo `design-skills:ux-writing` (nhãn ngắn, giải thích tách riêng).
- **Chữ tuỳ chọn `<select>` vừa ô**: rút gọn chữ hiển thị, giữ nguyên `value` gửi backend, tên đầy đủ ở `title`.
- **Tiêu đề panel / thẻ một dòng**; câu giải thích xuống `panel-sub`. Nút một dòng.
- **Không cắt chữ thiết yếu** (tiêu đề, nút, tên đối tượng, lỗi) bằng “…” — cho xuống dòng. `.muted-sub` dạng đoạn văn
  xuống dòng. Nguồn: `--domain ux` “Essential Text Truncation”, “Text Reflow and Spacing”.
- **Không cuộn ngang trang ở 390 px**: track lưới `minmax(0,1fr)`, con của grid / flex `min-width:0`, bảng rộng trong vùng
  cuộn riêng. Nguồn: `--domain ux` “Horizontal Scroll”.
- **Ô chọn file**: không dùng ô gốc của trình duyệt (“Choose File” tiếng Anh); dùng `uiDropzone` — vừa kéo thả vừa bấm
  chọn được (một con trỏ, dùng được bằng bàn phím). Nguồn: `--domain ux` “Dragging Movements” (WCAG 2.2 cần cách thay thế
  không kéo thả); §10 (không trộn Anh – Việt).
- **Bảng có ô nhập**: cột số rộng cố định, ô nhập lấp cột, số căn phải cùng mép với tiêu đề và dòng tổng (phiếu đánh giá
  NCC bị lệch cột, 17/11/2026). Nguồn: `--domain ux` “Table Handling”; quyết định 17/11/2026.
- Một trường / hành động giữ **một tên** ở mọi trang có nó (VD Quy hoạch và Tuỳ chọn báo cáo). Nguồn: §10.
- **Nút chọn đoạn — hai kiểu, mỗi kiểu một việc** (critique 21/12/2026: có 3 kiểu): đổi trang / khung con dùng tab viền
  `.sim-tabbar` + `.sim-tab` (đang chọn: gạch xanh dưới); chọn chế độ xem / lọc **trong cùng một khối** (Inbox, Sự cố, lớp phủ
  và mặt tủ, nhóm trong hộp thoại) dùng pill `.hm-views` + `.hm-view` (`role="group"`, `aria-pressed`). Không dùng `.btn` có
  `aria-pressed` làm nhóm chọn đoạn; `.btn[aria-pressed]` chỉ cho nút bật / tắt đơn (VD *Chọn nhiều*). Nguồn: critique Impeccable 21/12/2026.

## 7. Thành phần

| Thành phần | Quy tắc | Nguồn |
|---|---|---|
| Hộp thoại | `uiPanelDialog` / `uiConfirm` (một nơi tạo `<dialog>` trong `ui.js`); bảng điều khiển không chặn dùng `popover`; focus thấy rõ; bo 10 px | `modern-web-guidance` “dialog”; `--domain ux` “Focus States”, “Focus Appearance”; infra-ops `ui/dialog.tsx` |
| Bảng | `<table class="data-table">` + `<caption>`; **tiêu đề dính** trong `.table-scroll`; dòng **36 px** (44 px thoải mái); nút sắp xếp là `<button>` trong `th`, **`aria-sort` chỉ ở cột đang sắp xếp**; số căn phải + `tabular-nums`; khi cuộn ngang bọc `role="region" tabindex="0" aria-labelledby` | infra-ops `ui/data-table.tsx`; `modern-web-guidance` “responsive-table”, “sortable-table”; `--domain ux` “Table Handling” |
| Bộ lọc | Chip / chế độ xem đã lưu cho lọc chính; lọc phụ trong popover; không quá 3 `select` hiện cùng lúc | quyết định hướng C (16/11/2026) |
| KPI | Dải KPI liền khối (`uiKpiStrip` / `.kpi-strip` › `.kpi-cell`) có bullet bar (vạch 80 % / 100 %); **ô chỉ tô khi có vấn đề**: `status` warn / bad / crit → viền nhấn trái 3 px + số màu trạng thái, ok / không status → trung tính; ô bấm được để lọc có `role="button"` + `aria-pressed` | infra-ops §Layout (KPI chỉ nổi số có vấn đề); `--domain chart` “KPI target progress” |
| Bốn trạng thái dữ liệu | **Đang tải**: skeleton dòng, `role="status"` + chữ ẩn “Đang tải…” (`uiLoading`); **Rỗng**: icon + điều gì đang thiếu + một hành động (`uiEmpty`); **Lỗi**: `role="alert"` + nội dung từ API + nút “Thử lại” (`uiError(text, retry)`); **Thành công**: dòng trạng thái ngay tại form (`uiSetStatus`, `role="status"`) cùng động từ với nút (“Lưu” → “Đã lưu …”); không có toast chung | infra-ops §States; `--domain ux` “Error Recovery”, “Empty States” |
| Ô ngày | Markup `<input id="x" data-date value="yyyy-mm-dd" min max required>`; `uiDateUpgrade` (`ui.js`, tự chạy cho mọi `input[data-date]`, kể cả phần tử thêm sau) nâng cấp: gõ **dd/mm/yyyy** (chấp nhận d/m/yyyy, dấu `-` hoặc `.`) độc lập với locale trình duyệt; chính phần tử gốc (giữ `id` / `name` / listener) đổi thành `<input type="hidden">` luôn chứa **ISO `yyyy-mm-dd`** hoặc rỗng (mã đọc `.value` không đổi), phát `input` / `change`; lỗi tiếng Việt ngắn (`aria-invalid` + `.field-error`) chỉ sau khi rời ô; nút lịch mở popover lịch (phím mũi tên, PageUp / PageDown, Enter chọn, Esc đóng); ô hiển thị có `id` = `<id>-txt`, `label[for]` được chuyển theo. Không có hàm `uiDateInput`. Không dùng `type="date"` (còn `datetime-local` / `month`) | infra-ops `ui/date-input.tsx`; `--domain ux` “Input Labels” |
| Pill / tag | Trạng thái: `uiPill(tone, label, title)` — **bo tròn**, ok viền, warn nền, bad nền + vạch, crit đặc, glyph + nhãn; nhãn trung tính: `uiTag(label, title)` (§3) | `--domain ux` “Color Only”; infra-ops `ui/status.tsx` |
| Trợ giúp ngữ cảnh | Nút ⓘ (`uiInfo(text, label)` hoặc `data-tip="…"`) cạnh chỉ số / tiêu đề cột / nhãn cần giải thích: mở bằng bấm, chạm, Enter; đóng bằng Esc, bấm ra ngoài, cuộn (`popover="auto"`); vùng bấm 24 px. Không đặt `title` trên phần tử không nhận focus (`th`, `span`, `label`); `title` chỉ còn cho tên ngắn của nút / ô chọn. Câu giải thích nêu công thức + ngưỡng, khớp backend | WCAG 1.4.13, 2.5.8; `--domain ux` “Hover vs Tap”, “Consistent Help”; quyết định 21/11/2026 |
| Hình thiết bị / tủ rack | Một nguồn hình `frontend/img/devices.svg` (sinh bằng `backend/scripts/gen_device_sprite.py`, không sửa tay): biểu tượng `ic-<loại>` 24 × 24 (`uiDeviceIcon`) và mặt máy 1U / 2U / 4U / 5U / 6U; web dùng `<use>`, PDF dùng `racks/draw.py`. Màu vỏ máy chỉ nằm trong sprite; khung tủ và vạch loại là token `--rk-frame`, `--rk-frame-ink`, `--rk-type-*` (7 loại). Hình **không mang trạng thái** (đèn một màu xanh nhạt), màu vạch luôn đi kèm biểu tượng + tên; trạng thái vẫn là pill / glyph 4 mức | bản mẫu RG 22/12/2026, `.vibe/HISTORY.md` RG |
| Logo công ty | Khe cao cố định, `width:auto; object-fit:contain` — không bao giờ kéo giãn | quyết định vòng 1 (logo bị kéo giãn trên báo cáo) |

## 8. Biểu đồ (web + PDF cùng quy tắc)

- Series web (`tokens.css`, chốt ở IS-04 02/12/2026; nguồn: infra-ops §Charts, series 1 = xanh logo; series 2–3 chọn bằng thử CVD
  Machado 1.0 + tương phản, **không** cam / đỏ / vàng / xanh lá để khỏi nhầm với 4 màu trạng thái; ≥ 3 : 1 trên bề mặt cả hai theme):

  | Token | Sáng (nền #FFFFFF) | Tối (nền #111A2C) |
  |---|---|---|
  | `--chart-s1` xanh | `#2A78D6` (4,42) | `#3987E5` (4,78) |
  | `--chart-s2` tím | `#6020DF` (7,58) | `#804CE6` (3,39) |
  | `--chart-s3` hồng | `#DB5799` (3,60) | `#E481D4` (6,95) |
  | `--chart-s4` xám “Khác / tổng” | `#6B7787` (4,55) | `#7D8A9B` (4,95) |
  | `--chart-seq-1…5` thang xanh một sắc (nấc 3–5 ≥ 3 : 1; nấc 1–2 là đầu thang “ít”, cần viền / nhãn) | `#D3E4F8 #9DC1EE #5B96E0 #2A6BBE #154C8F` | `#243F69 #2F5A9E #4580D4 #78A9EC #B0CFF8` |

  ΔE Lab tối thiểu giữa s1–s3 khi mô phỏng mù màu: sáng 28 (s1–s2 31,6 deutan), tối 15 (s1–s2 15,1 deutan). Xám s4 sát hồng s3 dưới
  deutan (13 / 17): s4 chỉ là “Khác”, luôn đi kèm nhãn / kiểu nét, không dựa vào màu. Phân biệt series đường vẫn có nét + điểm (`icoSeriesStyle`).
  Chữ in trên nền nấc: `--chart-seq-ink-1…5` (mỗi cặp ≥ 4,5 : 1 ở cả hai theme, đo trong `tests/test_ui_health_matrix.py`; nấc 3 tối dùng chữ
  gần đen vì trắng chỉ 3,97). Không tự chọn màu chữ khác trên nền `--chart-seq-*`.
  `--chart-deep` = `--chart-seq-5` (cột tổng). `--accent` dùng làm màu chữ / viền nên phải ≥ 4,5 : 1: sáng = s2 (`#6020DF`, 7,58), tối tách khỏi s2 và dùng `#9A7BF0` (5,35 trên surface, 4,82 trên surface-2; `.vibe/ref/contrast.py` có cặp accent). A2: s1 / s2 gần nhau với một số người mù màu — biểu đồ nhiều series không phân biệt chỉ bằng màu: luôn giữ chú giải, nét / điểm khác kiểu và “Xem bảng”.
  PDF dùng series HSC (`COLORS["series1…3"]`). Nhiều hơn 3 series → small multiples, hoặc chỉ tô 3 series nhấn
  và để các series còn lại xám (`chartSeriesColor(i)`), nét mảnh hơn. `s5–s8` đã bỏ (FE-06). Phần của một tổng
  (cột chồng 100 %): tối đa 3 sắc + các bậc xám (`chartAlpha(other, a)`). Tô màu trong suốt bằng `chartAlpha`, không nối chuỗi hex.
- **Không dùng màu trạng thái cho series.** Màu trạng thái chỉ khi dữ liệu *là* trạng thái (thành công / lỗi).
- Một trục Y. Ngưỡng vẽ bằng vạch + dải nền (`--chart-band-warn` 80–100 %, `--chart-band-bad` > 100 %).
- Nhãn trực tiếp trên đường khi ≤ 4 series; luôn có chú giải khi ≥ 2 series; luôn có “Xem bảng”.
- **Biểu đồ đường ≥ 2 series: khác màu và khác kiểu nét + hình điểm** (liền / gạch / chấm). Plugin `icoSeriesStyle` (ui.js)
  tự gán; đường ngưỡng tự đặt `borderDash` riêng. Nguồn: `--domain chart` “Trend Over Time” (Q8).
- **Ma trận nhiệt** (điểm sức khoẻ BD-1, sẵn sàng ransomware BD-3): `<table>` thật, in số trong ô nên không cần “Xem bảng”; 0 là ô trung tính, không tô nấc 1; ô không đo
  ghi “–” + chữ đọc máy. ≤ 640 px: tên + mức dòng trên, dải ô dòng dưới. Nguồn: mẫu chủ sản phẩm duyệt 25/12/2026.
- **Dải chấm so hai trạng thái** (`uiDpTrack`; khi mất 1 host BD-1, nhu cầu năm sau BD-3): vòng rỗng = trước, chấm đặc = sau, chấm nhỏ xám = từng phần tử; dải 80–100 % và > 100 %.
  Chấm chỉ để nhìn, một điểm focus mỗi dòng mở danh sách. Nguồn: như trên.
- **Thác nước** (ngân sách, BD-2): cột nổi `[lo, hi]`, cột đầu xám, các bước một sắc theo nấc, cột cuối `--chart-deep`; số trên mọi cột
  (`uiBarLabels`) nên bỏ trục Y; `dataset.tableData` = số thật cho “Xem bảng”. Nguồn: mẫu chủ sản phẩm duyệt 25/12/2026.
- **Thanh dùng + vạch ngưỡng** (disk pool BD-2; tủ rack, license, SLA BD-3): `uiMeter(pct, marks, max)`, một màu series, vạch đứng = ngưỡng, mức luôn
  bằng pill cạnh thanh; chưa có số thì ray trống kèm chữ, không vẽ 0. Trong ô bảng đặt trong `.meter-cell`. Nguồn: như trên.
- **Ô chỉ số có đường** (KPI 12 tháng, BD-3): số hiện tại + `uiSpark` rộng hết ô + chữ thấp nhất / cao nhất vì trục tự co. Nguồn: như trên.
- **Đường gần như không đổi** (Hiệu suất VM, BD-3): thu thành một dòng có khoảng số, mở ra mới thấy đường; chỉ khi mọi chuỗi đã đo, cả lịch sử lẫn số hiện tại dưới ngưỡng theo dõi và
  dao động ≤ 1/10 ngưỡng. Nguồn: như trên.
- **“Xem bảng”**: plugin `icoDataTable` (ui.js) dựng bảng thu gọn dưới mọi biểu đồ từ chính dữ liệu biểu đồ. Nguồn:
  `--domain chart` — mọi loại có *A11y Fallback* = bảng dữ liệu (Q8).
- KPI so với ngưỡng: bullet bar (`--domain chart` “KPI target progress” → bullet chart khi ≥ 3 KPI).
- `chartPalette()` (ui.js) là cửa duy nhất lấy màu biểu đồ trong JS: `series` (3), `other`, `seq` (một sắc, cho nhóm có thứ tự),
  `deep`, `grid`, `axis`, `bandWarn`, `bandBad`; PDF dùng `COLORS["series1…3"]`. Nguồn: `--domain chart` “Compare Categories”
  (không mã hoá hạng mục chỉ bằng màu), `--domain ux` “Color Only”; FE-06 duyệt 16/11/2026.

- **Ngoại lệ thư viện (U-05)**: timeline sự cố / thay đổi (và sau này sankey, heatmap, treemap dung lượng datastore) dùng ECharts 5.5.1 (`vendor/echarts-5.5.1.min.js`,
  Apache-2.0, nạp lười qua `uiEChart` trong ui.js); Chart.js vẫn cho biểu đồ đường / cột. Cùng quy tắc: màu từ `chartPalette()`,
  điểm phân biệt bằng màu + hình (không chỉ màu), tooltip luôn escape, có “Xem bảng”, ≤ 480 px chỉ hiện bảng, tắt animation khi
  `prefers-reduced-motion`. Nguồn: chủ sản phẩm, 01/12/2026 (F8, `.vibe/CHALLENGES-ui-modern.md`); treemap: chủ SP 12/12 P1 D5.

## 9. PDF / Excel — giữ HSC Design System

Nguồn: quyết định 16/11/2026 (hai bộ nhận diện tách bạch, §1). Skill `hsc-design-system` chỉ còn phạm vi này.

- `COLORS` trong `report_pdf.py` = vai trò HSC trên nền trắng (ink `#0B2D5C`, muted
  `#465F83`, faint `#597090`, ok `#187A2C`, bad `#B82E37`, crit `#8F282D`, crit_solid `#B82E37`…).
- Không thêm hex rời trong `report_*.py` / `excel_*.py`; cần màu mới thì thêm vào `COLORS` / `excel_style.py`.
- Báo cáo mở bằng **khối kết luận** giống web (trang 1 PDF Vận hành = trang Điều hành).

## 10. Chữ trên giao diện

Tiếng Việt có dấu, câu ngắn, động từ hành động (“Duyệt”, “Tạo gia hạn”, “Đánh dấu xong”). Một hành động giữ một tên
suốt luồng. Lỗi nói chuyện gì xảy ra và cách sửa, không xin lỗi. Không trộn Anh – Việt trên nhãn (“Add host” → “Thêm host”);
**giữ thuật ngữ kỹ thuật quốc tế** (vCPU, overcommit, VM, host, cluster, datastore, snapshot, Opex / Capex, RPO, N+1).
Nguồn: skill `design-skills:ux-writing`; `--domain ux` “Form Labels”; quyết định Q10 (16/11/2026).

## 11. Kiểm tra trước khi giao

- [ ] Không mã màu / px mới ngoài token (`:root`, `COLORS`, `excel_style.py`); không chép màu web vào báo cáo.
- [ ] Số hiển thị qua helper vi-VN (§4); không `toFixed` / `toLocaleString('en-US')` cho chữ người đọc.
- [ ] Không `<span class="pill …">` viết tay — `uiPill` / `uiTag` (§3).
- [ ] Dark + light, ≥ 1440 px và < 1024 px; không cuộn ngang trang.
- [ ] Chữ ≥ 4,5 : 1, glyph / viền điều khiển ≥ 3 : 1; focus nhìn thấy; dùng được hoàn toàn bằng bàn phím.
- [ ] Quyết định mới về màu / font / mật độ: tra `ui-ux-pro-max` (`python3 .claude/skills/ui-ux-pro-max/scripts/search.py`),
      kiểm độ phù hợp (loại mẫu landing / marketing), font phải có subset `vietnamese`, ghi nguồn vào bảng tương ứng.
- [ ] `prefers-reduced-motion` tôn trọng; không chữ < 12 px.
- [ ] Mọi ô nhập / chọn có nhãn (`<label>` hoặc `aria-label`; `uiAutoLabel` chỉ là lưới an toàn); vùng bấm ≥ 24 × 24 px.
- [ ] Không cắt chữ bằng “…” ở dòng danh sách — cho xuống dòng; bảng rộng nằm trong vùng cuộn riêng; tiêu đề không nhảy bậc.
- [ ] Form / nhãn / nút theo §6 “Form, nhãn và độ dài chữ”; `ui_audit.js` (skill `web-layout`) ở 1440 + 390 px không còn
      cuộn ngang, lệch hàng hay chữ bị cắt chưa giải thích được.
- [ ] Biểu đồ: ≤ 3 series màu, không màu trạng thái cho series, một trục Y, có “Xem bảng”.
- [ ] Số liệu khớp giữa web / PDF / Excel ở chế độ DEMO.
- [ ] `python -m pytest tests -q` (gồm `test_frontend_markup.py`).
