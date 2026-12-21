---
name: ICO — Infra Capacity Ops Management
description: Bàn xử lý vận hành và chi phí hạ tầng IT, tiếng Việt, phong cách infra-ops (sáng và tĩnh, một màu nhấn xanh logo).
colors:
  paper: "#FFFFFF"
  paper-dark: "#0B1120"
  surface-2: "#F4F6F9"
  surface-2-dark: "#18233A"
  rail: "#FAFBFC"
  rail-dark: "#0E1626"
  line: "#E4E8EE"
  line-dark: "#233049"
  control-border: "#74819A"
  control-border-dark: "#6F7D97"
  ink: "#111827"
  ink-secondary: "#3D4757"
  ink-muted: "#5B6472"
  ink-dark: "#E5EAF3"
  ink-secondary-dark: "#B4BFD1"
  ink-muted-dark: "#95A1B6"
  primary: "#074B9B"
  primary-hover: "#053A7A"
  primary-pressed: "#042C5D"
  primary-dark: "#79AEF0"
  primary-hover-dark: "#A5C9F5"
  focus-dark: "#A5C9F5"
  status-safe: "#166534"
  status-watch: "#8A6100"
  status-warning: "#B93A0B"
  status-breach: "#B91C1C"
  status-safe-dark: "#4ADE80"
  status-watch-dark: "#F2C14E"
  status-warning-dark: "#FB923C"
  status-breach-dark: "#F87171"
  series-blue: "#2A78D6"
  series-violet: "#6020DF"
  series-pink: "#DB5799"
typography:
  verdict:
    fontFamily: "Inter Variable, Inter, Noto Sans, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "Inter Variable, Inter, Noto Sans, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: "24px"
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Inter Variable, Inter, Noto Sans, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: "24px"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Inter Variable, Inter, Noto Sans, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: "22px"
    fontFeature: "tnum, lnum"
  label:
    fontFamily: "Inter Variable, Inter, Noto Sans, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    lineHeight: "17px"
  machine-code:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 400
rounded:
  xs: "4px"
  sm: "6px"
  md: "10px"
  lg: "14px"
  pill: "999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "24px"
  "6": "32px"
  "7": "48px"
  "8": "64px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.paper}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-primary-active:
    backgroundColor: "{colors.primary-pressed}"
  button-secondary:
    backgroundColor: "{colors.surface-2}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "36px"
  button-secondary-hover:
    backgroundColor: "{colors.line}"
  input-field:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "36px"
  status-pill-breach:
    backgroundColor: "{colors.status-breach}"
    textColor: "{colors.paper}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    height: "22px"
  neutral-tag:
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    height: "20px"
  panel:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.md}"
    padding: "16px"
  nav-item-active:
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "36px"
---

# Design System: ICO — Infra Capacity Ops Management

# Design System: ICO — Infra Capacity Ops Management

> **Nguồn sự thật là `design-system/ico/MASTER.md`** (+ `design-system/ico/pages/*.md`) và token trong `frontend/css/tokens.css`
> (CLAUDE.md quy tắc 6). File này là bản đọc được cho Impeccable; lệch nhau thì MASTER thắng và file này phải được tạo lại
> (`/impeccable document`). Chỉ áp dụng cho **app web** — báo cáo PDF / Excel giữ HSC Design System (MASTER §9).
> Nguồn thiết kế: infra-ops `docs/design-system.md` + quyết định chủ sản phẩm 02/12/2026 (theme theo hệ điều hành, giữ 4 mức
> với THEO DÕI amber, menu con luôn hiện, chữ 14 px). Mọi hex dưới đây là theme sáng, cặp tối ở `tokens.css`.

## Overview

**Creative North Star: "Bàn xử lý, sáng và tĩnh"**

Trang trắng, cấu trúc vẽ bằng nét kẻ mảnh, một màu nhấn xanh logo; màu trạng thái chỉ xuất hiện khi có việc cần chú ý.
Mỗi màn là một bàn làm việc: câu kết luận trước, danh sách bên trái, chi tiết bên phải, không rời trang. Theme theo hệ điều hành
(Theo hệ thống / Sáng / Tối). Giao diện, số và văn phong là tiếng Việt (Inter, số vi-VN `1.234,5`, ngày `dd/mm/yyyy`).

**Key Characteristics:**
- Kết luận trước, bằng chứng sau (khối kết luận có vạch trạng thái 4 px).
- Danh sách → chi tiết trong cùng trang; < 1024 px chi tiết chiếm toàn màn.
- Phẳng: nét kẻ mảnh, bóng chỉ ở theme sáng và rất nhẹ, không gradient, không thẻ lồng thẻ.
- Trạng thái đọc được không cần màu: glyph + độ nặng + nhãn.
- Bo 4 / 6 / 10 px, pill cho nhãn trạng thái; chuyển màu 150 ms, tắt khi `prefers-reduced-motion`.

## Colors

Nền trắng (tối: xanh than `#0B1120`), một màu nhấn `primary` `#074B9B` (tối `#79AEF0`), bốn sắc trạng thái tách biệt; mọi cặp
chữ ≥ 4,5 : 1, glyph / viền ô / focus ≥ 3 : 1 (`.vibe/ref/contrast-IS01.txt`).

- **Primary** (`primary`, hover `primary-hover`, nhấn `primary-pressed`): nút chính, link, mục đang chọn, focus (outline 2 px).
- **Neutral:** `paper` / `surface-2` / `rail` (bề mặt), `line` (nét kẻ), `control-border` (viền ô nhập ≥ 3 : 1),
  `ink` / `ink-secondary` / `ink-muted` (chữ; không chữ nào mờ hơn `ink-muted`).
- **Series:** `series-blue`, `series-violet`, `series-pink` (+ xám cho "Khác"); không dùng cho chữ hay nút.

### Named Rules
**The Four Signals Rule.** AN TOÀN (`status-safe`, viền mảnh), THEO DÕI (`status-watch`, nền hổ phách nhạt), CẢNH BÁO
(`status-warning`, nền cam nhạt + vạch trái 3 px), VƯỢT NGƯỠNG (`status-breach`, khối đặc, chữ trắng). Pill bo tròn, glyph riêng,
nhãn chữ là mực trừ VƯỢT NGƯỠNG.

**The Status Is Not Decoration Rule.** Không dùng màu trạng thái cho series biểu đồ, nhãn phân loại hay trạng thái quy trình —
dùng nhãn trung tính `uiTag`.

**The One Accent Rule.** Xanh logo nghĩa là "bấm được / đang chọn / đang focus"; không nền khối, không chữ trang trí.

**The Problem-Only Colour Rule.** Ô KPI chỉ tô (viền nhấn trái 3 px + số màu trạng thái) khi có vấn đề.

## Typography

**Font:** Inter Variable (subset latin + vietnamese, tự host); **JetBrains Mono** chỉ cho mã máy (serial, IP, mã đối soát, OPX-…).
Số `tabular-nums`. Thang 12 · 13 · 14 · 16 · 20 · 28.

- **Verdict / KPI** (600, 28 px): câu kết luận và số KPI.
- **Headline** (600, 20 px): tiêu đề trang. **Title** (600, 16 px): tiêu đề panel, một dòng.
- **Body** (400, 14 / 22 px): chữ giao diện; ô nhập trên điện thoại 16 px. **Table / secondary** (13 px). **Label** (600, 12 px): pill, tiêu đề cột. Không chữ nào < 12 px (nhãn rail 11 px là ngoại lệ).

### Named Rules
**The No Shouting Rule.** Không viết hoa toàn bộ cho nhãn nhóm hay tiêu đề; chữ hoa chỉ cho nhãn 4 mức trạng thái.

**The Vietnamese Numbers Rule.** Số theo vi-VN qua `uiNumber` / `fmtNum`; ngày `dd/mm/yyyy`, giờ `HH:mm` giờ Việt Nam.

## Layout

Vỏ app: icon rail 76 px (4 miền Vận hành · Quy hoạch · Danh mục · Tài chính + Hệ thống ở đáy) + menu con 220 px luôn hiện (mục của
miền đang mở, có số việc) + topbar 48 px (tìm Ctrl K, chip nguồn, đồng bộ, theme, tài khoản). < 1024 px menu con thành dải cuộn ngang;
< 640 px rail thành thanh tab đáy 56 px. Lưới 4 pt (4 · 8 · 12 · 16 · 24 · 32 · 48 · 64). Danh sách → chi tiết: `minmax(380px, 44%)`
+ chi tiết bên phải. Breakpoint trang: 640 và 1024 px. Không cuộn ngang trang ở 390 px; bảng rộng cuộn trong vùng riêng.

**The Same Row Rule.** Ô nhập cùng hàng phải thẳng hàng dù nhãn dài ngắn khác nhau; nhãn một dòng, chỉ tên + đơn vị.

**The Two Segments Rule.** Nút chọn đoạn có hai kiểu: tab viền `.sim-tab` để đổi trang / khung con, pill `.hm-view` để chọn chế độ xem / lọc trong cùng một khối; không dùng `.btn[aria-pressed]` làm nhóm chọn đoạn.

## Elevation & Depth

Phẳng. Cấu trúc bằng nét kẻ `line`. `shadow-card` (slate 4 %) chỉ ở theme sáng; lớp nổi (dialog, popover, menu) dùng `--z400`;
phía sau hộp thoại là `--scrim`.

**The Quiet Panel Rule.** Không gradient, không thẻ lồng thẻ, không bóng nặng.

## Shapes

Bo 4 px (ô, chip nhỏ), 6 px (nút, ô nhập, mục menu), 10 px (panel, thẻ, dialog), 14 px (lớp nổi lớn), pill (nhãn trạng thái, chip
lọc). Viền 1 px; vạch nhấn 2–4 px ở mép trái (mục menu 2 px, CẢNH BÁO và ô KPI có vấn đề 3 px, khối kết luận 4 px).

## Components

### Buttons
Cao 36 px (≥ 44 px dưới 1024 px), bo 6 px, chữ 14 / 500, một dòng. **Primary:** nền `primary`, chữ trắng; một nút chính mỗi vùng.
**Secondary:** nền `surface-2`. **Ghost:** trong suốt, hover phủ `primary` 6 %. **Focus:** outline 2 px `focus`, cách 2 px.

### Chips
**Neutral tag** (`uiTag`): viền mảnh, chữ mực 12 / 500, không glyph. **Status pill** (`uiPill`): bo tròn, cao 22 px, glyph + nhãn.

### Cards / Containers
Bo 10 px, nền `surface`, viền 1 px `line`, padding 16 px; tiêu đề một dòng, giải thích xuống `panel-sub`.

### Inputs / Fields
Cao 36 px, viền 1 px `control-border`, bo 6 px, nhãn phía trên một dòng. **Ô ngày** `input[data-date]` (`uiDateUpgrade` tự nâng cấp): gõ `dd/mm/yyyy`, ô ẩn giữ id + giá trị ISO, popover lịch; lỗi báo sau khi rời ô (`aria-invalid` + `.field-error`). **Chọn file:** luôn qua `uiDropzone`.

### Navigation
**Rail:** icon + nhãn 11 px, miền đang mở nền `selected-bg`. **Menu con:** mục cao 36 px, đang chọn nền `selected-bg` + vạch trái
2 px `primary`, số việc là badge có glyph mức nặng nhất. **Tab trong trang:** link trong `<nav aria-label="Trang con">`, `aria-current="page"`.

### Verdict Block (signature)
Vạch trạng thái 4 px + dòng meta + câu kết luận 28 px + vài ý bằng chứng. Mở đầu Trang chủ, Capacity, Sức khoẻ, Backup và trang 1 báo cáo PDF.

### KPI Strip with Bullet Bars (signature)
Dải KPI liền khối; bullet bar vạch 80 % / 100 %; ô trung tính khi ok, viền nhấn trái + số màu trạng thái khi warn / bad / crit.

### Data Table
Chữ 13 px, dòng 36 px, tiêu đề dính nền `surface-2`, nút sắp xếp trong `th` + `aria-sort` chỉ ở cột đang sắp xếp, số căn phải
`tabular-nums`; bảng rộng trong vùng `role="region"`; VM luôn có cột IP cạnh tên.

### States
Đang tải = skeleton `role="status"`; rỗng = icon + ý nghĩa + hành động; lỗi = `role="alert"` + "Thử lại"; thành công = dòng trạng thái tại form (`uiSetStatus`) cùng động từ với nút, không có toast chung.

## Do's and Don'ts

### Do:
- **Do** mở trang tổng quan bằng khối kết luận (vạch 4 px + một câu) trước mọi bảng.
- **Do** hiển thị trạng thái bằng `uiPill` (glyph + nhãn) và nhãn trung tính bằng `uiTag`.
- **Do** lấy màu từ token (`tokens.css`); màu biểu đồ qua `chartPalette()` — tối đa 3 series màu, còn lại xám.
- **Do** giữ mọi cặp chữ ≥ 4,5 : 1 và viền điều khiển ≥ 3 : 1 trên cả hai theme.
- **Do** dùng chuyển màu 150 ms `cubic-bezier(.2,0,0,1)` chỉ khi người dùng thao tác, tôn trọng `prefers-reduced-motion`.

### Don't:
- **Don't** thêm mã màu hay px mới ngoài token, và đừng chép màu web vào báo cáo PDF / Excel (giữ HSC).
- **Don't** dùng pill 4 mức cho trạng thái quy trình hay ưu tiên, và đừng viết `<span class="pill …">` bằng tay.
- **Don't** dùng màu trạng thái cho series biểu đồ.
- **Don't** dùng `input type="date"`; dùng `input[data-date]`.
- **Don't** cắt chữ thiết yếu bằng "…" hay để trang cuộn ngang ở 390 px.
- **Don't** dùng chữ < 12 px, viết hoa toàn bộ nhãn nhóm, hay trộn Anh – Việt trên nhãn (giữ thuật ngữ ngành: VM, host, RPO, Opex).
- **Don't** dùng GSAP / scroll reveal hay chuyển động trang trí.
