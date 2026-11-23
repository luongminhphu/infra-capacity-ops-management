---
name: ICO — Infra Capacity Ops Management
description: Bàn xử lý vận hành và chi phí hạ tầng IT, tiếng Việt, bảng màu "Phòng máy".
colors:
  rack-graphite: "#0E1319"
  panel-graphite: "#151B23"
  panel-graphite-raised: "#1B2330"
  panel-graphite-elevated: "#232D3B"
  rack-seam: "#2A3443"
  rack-seam-strong: "#3D4A5C"
  field-edge: "#66768B"
  cold-ink: "#E8EEF5"
  cold-ink-secondary: "#A9B6C6"
  cold-ink-muted: "#8C9AAC"
  signal-cyan: "#1FA3BA"
  signal-cyan-text: "#5CD0E4"
  signal-cyan-button: "#0E7490"
  signal-cyan-button-hover: "#0B8099"
  signal-cyan-pressed: "#0E6A82"
  status-safe: "#4CC38A"
  status-watch: "#F2C14E"
  status-warning: "#F28C38"
  status-breach: "#F26B75"
  status-breach-solid: "#C7303D"
  series-violet: "#8070F0"
  series-pink: "#D45EA3"
  daylight-app: "#F5F7F9"
  daylight-surface: "#FFFFFF"
  daylight-ink: "#121A24"
  daylight-ink-secondary: "#3E4C5E"
  daylight-signal-text: "#0E6A82"
typography:
  verdict:
    fontFamily: "Be Vietnam Pro, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "Be Vietnam Pro, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: "24px"
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Be Vietnam Pro, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: "24px"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Be Vietnam Pro, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: "22px"
    fontFeature: "tnum, lnum"
  label:
    fontFamily: "Be Vietnam Pro, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    lineHeight: "17px"
  machine-code:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 400
rounded:
  xs: "3px"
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
    backgroundColor: "{colors.signal-cyan-button}"
    textColor: "{colors.daylight-surface}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.signal-cyan-button-hover}"
  button-primary-active:
    backgroundColor: "{colors.signal-cyan-pressed}"
  button-secondary:
    backgroundColor: "{colors.panel-graphite-elevated}"
    textColor: "{colors.cold-ink}"
    rounded: "{rounded.sm}"
    padding: "0 16px"
    height: "36px"
  button-secondary-hover:
    backgroundColor: "{colors.rack-seam}"
  input-field:
    backgroundColor: "{colors.rack-graphite}"
    textColor: "{colors.cold-ink}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "36px"
  status-pill-breach:
    backgroundColor: "{colors.status-breach-solid}"
    textColor: "{colors.daylight-surface}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    height: "22px"
  neutral-tag:
    textColor: "{colors.cold-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    height: "20px"
  panel:
    backgroundColor: "{colors.panel-graphite}"
    rounded: "{rounded.md}"
    padding: "16px"
  nav-item-active:
    textColor: "{colors.cold-ink}"
    rounded: "{rounded.sm}"
    height: "36px"
---

# Design System: ICO — Infra Capacity Ops Management

> **Nguồn sự thật là `design-system/ico/MASTER.md`** (+ `design-system/ico/pages/*.md`) và token trong
> `frontend/css/tokens.css` (CLAUDE.md quy tắc 6). File này là bản đọc được cho Impeccable, tóm từ hai nguồn đó; lệch nhau thì
> MASTER thắng và file này phải được tạo lại (`/impeccable document`). Chỉ áp dụng cho **app web** — báo cáo PDF / Excel giữ
> HSC Design System (MASTER §9), không dùng màu ở đây.
>
> **Bảng màu và font không ràng buộc** (chủ sản phẩm, 23/11/2026): đây là lựa chọn hiện tại, được thay khi có đề xuất đẹp,
> cân đối, hài hoà hơn. Giữ cứng: WCAG 2.2 AA, font đủ dấu tiếng Việt, 4 mức trạng thái glyph + nhãn, số vi-VN.

## Overview

**Creative North Star: "Phòng máy — Bàn xử lý"**

Chất liệu là phòng máy: graphite ánh xanh lạnh của dãy tủ rack, đèn tín hiệu cyan, mọi thứ yên khi hạ tầng ổn và chỉ sáng lên
khi có việc. Cách dùng là bàn xử lý: mỗi màn là một bàn làm việc — câu kết luận trước, danh sách bên trái, chi tiết bên phải,
không rời trang. Người trực đọc câu đầu là biết việc gì gấp nhất; kỹ sư mở sâu khi cần.

Mật độ cao kiểu bảng điều khiển (thân chữ 14 px, bảng 12 px, lưới 4 px), nền tối là mặc định và có theme sáng tương đương.
Màu không trang trí: cyan chỉ cho hành động và trạng thái đang chọn, bốn sắc trạng thái chỉ cho dữ liệu *là* trạng thái.
Giao diện, số và văn phong là tiếng Việt (Be Vietnam Pro, số vi-VN `1.234,5`).

**Key Characteristics:**
- Kết luận trước, bằng chứng sau (khối kết luận có vạch trạng thái 4 px).
- Danh sách → chi tiết trong cùng trang; < 1024 px chi tiết chiếm toàn màn.
- Phẳng: chiều sâu bằng các bậc graphite, không bằng bóng.
- Trạng thái đọc được không cần màu: glyph + độ nặng + nhãn.
- Chính xác, tiết chế: viền mảnh, bo 6 / 10 / 14 px, chuyển động 120–220 ms chỉ khi thao tác.

## Colors

Graphite có ánh xanh lạnh làm nền, một tín hiệu cyan cho hành động, bốn sắc trạng thái tách biệt; mọi cặp chữ ≥ 4,5 : 1.

### Primary
- **Signal Cyan** (`signal-cyan`): vạch menu đang chọn, viền ô đang focus, icon mục đang mở, series 1 của biểu đồ.
- **Signal Cyan Text** (`signal-cyan-text`): link và chữ thương hiệu trên nền tối (9,56 : 1).
- **Signal Cyan Button** (`signal-cyan-button`, hover `signal-cyan-button-hover`, nhấn `signal-cyan-pressed`): nền nút chính,
  chữ trắng 5,36 : 1. Trên theme sáng nút chính dùng `signal-cyan-pressed` (chữ trắng 6,17).

### Secondary
- **Series Violet** (`series-violet`) và **Series Pink** (`series-pink`): series 2 và 3 của biểu đồ — không dùng cho chữ hay nút.

### Neutral
- **Rack Graphite** (`rack-graphite`): nền app và nền ô nhập.
- **Panel Graphite** / **Raised** / **Elevated** (`panel-graphite`, `panel-graphite-raised`, `panel-graphite-elevated`): ba bậc
  bề mặt — thẻ, tiêu đề bảng / dải phụ, lớp nổi và nút phụ.
- **Rack Seam** / **Strong** (`rack-seam`, `rack-seam-strong`): viền và đường chia.
- **Field Edge** (`field-edge`): viền ô nhập, ≥ 3 : 1 trên mọi bề mặt tối (WCAG 1.4.11).
- **Cold Ink** / **Secondary** / **Muted** (`cold-ink`, `cold-ink-secondary`, `cold-ink-muted`): chữ chính 14,8, phụ 8,4,
  mờ ≥ 4,86 — không có chữ nào mờ hơn `cold-ink-muted`.
- Theme sáng: **Daylight** (`daylight-app`, `daylight-surface`, `daylight-ink`, `daylight-ink-secondary`, `daylight-signal-text`)
  cùng vai trò.

### Named Rules
**The Four Signals Rule.** Trạng thái chỉ có 4 mức: AN TOÀN (`status-safe`, viền mảnh), THEO DÕI (`status-watch`, nền hổ phách
nhạt), CẢNH BÁO (`status-warning`, nền cam nhạt + vạch trái 3 px), VƯỢT NGƯỠNG (`status-breach-solid`, khối đặc, chữ trắng).
Mỗi mức có glyph riêng; nhãn chữ là mực, trừ VƯỢT NGƯỠNG.

**The Status Is Not Decoration Rule.** Không dùng màu trạng thái cho series biểu đồ, nhãn phân loại hay trạng thái quy trình
(nháp, chờ kiểm tra, đang so sánh) — những thứ đó dùng nhãn trung tính `uiTag`.

**The Cyan Is A Verb Rule.** Cyan nghĩa là "bấm được / đang chọn / đang focus". Không dùng cyan cho chữ trang trí hay nền khối.

## Typography

**Display Font:** Be Vietnam Pro (dự phòng -apple-system, Segoe UI, Roboto, Arial)
**Body Font:** Be Vietnam Pro
**Label/Mono Font:** JetBrains Mono — chỉ cho mã máy (mã đối soát, OPX-…, serial, mã lỗi)

**Character:** Một họ chữ thiết kế riêng cho dấu tiếng Việt, chạy từ câu kết luận tới ô bảng; mono chỉ xuất hiện khi chữ là thứ
máy đọc. Số luôn `tabular-nums` để cột thẳng hàng.

### Hierarchy
- **Verdict** (600, 22–28 px `clamp`, 1,25, `text-wrap: balance`, tối đa 44ch): câu kết luận đầu trang tổng quan.
- **Headline** (600, 20 / 24 px): tiêu đề trang trên topbar.
- **Title** (600, 16 / 24 px): tiêu đề panel / thẻ, một dòng.
- **Body** (400, 14 / 22 px): chữ giao diện; ô nhập trên điện thoại 16 px.
- **Label** (600, 12 / 17 px): pill, tiêu đề cột bảng, chữ phụ. Không chữ nào < 12 px.

### Named Rules
**The No Shouting Rule.** Không viết hoa toàn bộ cho nhãn nhóm hay tiêu đề; chữ hoa chỉ cho nhãn 4 mức trạng thái (và tiêu đề
cột bảng hiện có).

**The Vietnamese Numbers Rule.** Mọi số người đọc theo vi-VN: `1.234.567` · `1.234,5` · `9,6%` — qua `uiNumber` / `fmtNum`.

## Layout

Khung cố định: sidebar 240 px (4 miền Vận hành · Quy hoạch · Danh mục · Tài chính + Hệ thống, có số việc từng mục), topbar
56 px (tiêu đề + tab trong trang + Ctrl K + đồng bộ), nội dung không giới hạn rộng. Lưới khoảng cách 4 pt (4 · 8 · 12 · 16 · 24
· 32 · 48 · 64). Danh sách → chi tiết: cột danh sách `minmax(380px, 44%)`, chi tiết bên phải. Chỉ hai breakpoint trang: 640 và
1024 px; khối co giãn bằng container query. < 1024 px: sidebar thành drawer, vùng bấm ≥ 44 px, chi tiết toàn màn. < 640 px:
tab thành ô chọn *Mục*, phạm vi gom sau nút "Phạm vi: …". Không cuộn ngang trang ở 390 px; bảng rộng cuộn trong vùng riêng.

**The Same Row Rule.** Ô nhập cùng hàng phải thẳng hàng dù nhãn dài ngắn khác nhau; nhãn một dòng, chỉ tên + đơn vị.

## Elevation & Depth

Phẳng mặc định. Chiều sâu đến từ bốn bậc graphite (`rack-graphite` → `panel-graphite-elevated`), không từ bóng. Bóng duy nhất
là lớp nổi (dialog, popover, menu): `0 10px 24px rgba(0,0,0,.45)` trên nền tối, `0 10px 24px rgba(18,26,36,.10)` trên nền sáng.
Nền mờ phía sau hộp thoại `rgba(5,8,12,.78)`.

**The Flat Panel Rule.** Thẻ, panel, bảng không có bóng; chỉ thứ nằm trên trang (dialog, popover) mới nổi.

## Shapes

Bo góc vừa phải, ba cỡ theo vai trò: 6 px cho control (nút, ô nhập, pill, tag, mục menu), 10 px cho khối (panel, thẻ), 14 px
cho lớp nổi (dialog, popover); pill 999 px chỉ cho chip lọc / chế độ xem. Viền 1 px; vạch nhấn là đường thẳng 2–4 px ở mép
trái (mục menu đang chọn 2 px, CẢNH BÁO 3 px, khối kết luận 4 px).

## Components

Chính xác, tiết chế — như bảng điều khiển thiết bị: phẳng, viền mảnh, màu chỉ dành cho trạng thái và hành động chính.

### Buttons
- **Shape:** bo nhẹ (6 px), cao 36 px (≥ 44 px dưới 1024 px), chữ 14 / 500, một dòng.
- **Primary:** nền `signal-cyan-button`, chữ trắng; hover `signal-cyan-button-hover`, nhấn `signal-cyan-pressed`. Một nút chính
  mỗi vùng.
- **Secondary:** nền `panel-graphite-elevated`, chữ `cold-ink`; hover `rack-seam`.
- **Ghost:** trong suốt, hover phủ cyan 8 %; dùng cho hành động phụ trong thẻ.
- **Focus:** viền ngoài 2 px `signal-cyan-text`, cách 2 px.

### Chips
- **Neutral tag** (`uiTag`): viền 1 px `rack-seam-strong`, chữ mực 12 / 500, cao 20 px, không glyph — loại, nguồn, trạng thái quy trình.
- **Status pill** (`uiPill`): cao 22 px, glyph 13 px vẽ bằng mask, 12 / 600; bốn hình thức theo The Four Signals Rule.

### Cards / Containers
- **Corner Style:** 10 px.
- **Background:** `panel-graphite`; tiêu đề bảng và dải phụ `panel-graphite-raised`.
- **Shadow Strategy:** không (xem Elevation & Depth).
- **Border:** 1 px `rack-seam`.
- **Internal Padding:** 16 px; tiêu đề một dòng, giải thích xuống `panel-sub`.

### Inputs / Fields
- **Style:** cao 36 px, nền `rack-graphite`, viền 1 px `field-edge`, bo 6 px; nhãn phía trên, một dòng.
- **Focus:** viền đổi `signal-cyan` + viền ngoài focus.
- **Error:** `aria-invalid="true"` → viền và vòng 1 px `status-breach`; lời lỗi nói chuyện gì xảy ra và cách sửa.
- **Chọn file:** luôn qua `uiDropzone`, không dùng ô gốc của trình duyệt.

### Navigation
- **Sidebar:** mục cao 36 px, chữ 14 / 500 `cold-ink-secondary`; hover phủ cyan 8 %; mục đang chọn nền cyan 16 %, chữ 600
  `cold-ink`, icon cyan, vạch trái 2 px `signal-cyan`. Số việc là badge có glyph mức nặng nhất.
- **Tab trong trang:** link trong `<nav aria-label="Trang con">`, `aria-current="page"`; < 640 px thành ô chọn *Mục*.

### Verdict Block (signature)
Vạch trạng thái 4 px bên trái + dòng meta (trạng thái, giờ) + câu kết luận (typography `verdict`) + vài ý bằng chứng
(`cold-ink-secondary`, tối đa 90ch). Mở đầu Trang chủ, Capacity, Sức khoẻ, Backup và trang 1 của báo cáo PDF.

### KPI Strip with Bullet Bars (signature)
Dải KPI liền khối thay cho thẻ số to rời; mỗi ô có bullet bar với vạch 80 % / 100 %; ô bấm để lọc có `aria-pressed`.

### Data Table
Chữ 12 px, dòng cao 32 px, tiêu đề dính nền `panel-graphite-raised`, cột số căn phải `tabular-nums`; bảng rộng nằm trong vùng
cuộn có `role="region"`; VM luôn có cột IP cạnh tên.

## Do's and Don'ts

### Do:
- **Do** mở trang tổng quan bằng khối kết luận (vạch 4 px + một câu) trước mọi bảng.
- **Do** hiển thị trạng thái bằng `uiPill` (glyph + nhãn) và nhãn trung tính bằng `uiTag`.
- **Do** lấy màu từ token (`tokens.css`); màu biểu đồ qua `chartPalette()` — tối đa 3 series màu, còn lại xám.
- **Do** giữ mọi cặp chữ ≥ 4,5 : 1 và viền điều khiển ≥ 3 : 1 trên cả hai theme.
- **Do** dùng chuyển động 120 / 160 / 220 ms `cubic-bezier(.2,0,0,1)` chỉ khi người dùng thao tác, tôn trọng `prefers-reduced-motion`.

### Don't:
- **Don't** thêm mã màu hay px mới ngoài token, và đừng chép màu web vào báo cáo PDF / Excel (giữ HSC).
- **Don't** dùng pill 4 mức cho trạng thái quy trình hay ưu tiên, và đừng viết `<span class="pill …">` bằng tay.
- **Don't** dùng màu trạng thái cho series biểu đồ.
- **Don't** đặt bóng lên thẻ / panel / bảng.
- **Don't** cắt chữ thiết yếu bằng "…" hay để trang cuộn ngang ở 390 px.
- **Don't** dùng chữ < 12 px, viết hoa toàn bộ nhãn nhóm, hay trộn Anh – Việt trên nhãn (giữ thuật ngữ ngành: VM, host, RPO, Opex).
- **Don't** dùng GSAP / scroll reveal hay chuyển động trang trí.
