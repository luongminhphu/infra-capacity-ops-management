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
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "-0.01em"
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

<!-- impeccable:design-map -->
Name: ICO — Infra Capacity Ops Management
Colors: primary: primary #074B9B (dark #79AEF0); secondary: series-violet #6020DF; neutral: paper #FFFFFF (dark #0B1120); status: status-safe #166534; secondary: series-pink #DB5799; neutral: ink #111827 (+ dark pairs in tokens.css)
Fonts: Inter Variable (verdict, headline, title, body, label); JetBrains Mono (machine-code)
Spacing: 1 4px, 2 8px, 3 12px, 4 16px, 5 24px, 6 32px, 7 48px, 8 64px
Radius: xs 4px, sm 6px, md 10px, lg 14px, pill 999px
North Star: "Bàn xử lý, sáng và tĩnh (infra-ops)"
Rules:
- The Four Signals Rule. Trạng thái chỉ có 4 mức: AN TOÀN (`status-safe`, viền mảnh), THEO DÕI (`status-watch`, nền hổ phách nhạt), CẢNH BÁO (`status-warning`, nền cam nhạt + vạch trái 3 px), VƯỢT NGƯỠNG (`status-breach`, khối đặc, chữ trắng); pill bo tròn, glyph + nhãn.
- The Status Is Not Decoration Rule. Không dùng màu trạng thái cho series biểu đồ, nhãn phân loại hay trạng thái quy trình — dùng nhãn trung tính `uiTag`.
- The One Accent Rule. Xanh logo `primary` chỉ cho hành động chính, link, mục đang chọn, focus; không nền khối, không chữ trang trí.
- The Quiet Panel Rule. Nền trắng, cấu trúc bằng nét kẻ mảnh; bóng chỉ ở theme sáng và rất nhẹ; không gradient, không thẻ lồng thẻ.
- The Problem-Only Colour Rule. Ô KPI chỉ tô (viền nhấn trái 3 px + số màu trạng thái) khi có vấn đề.
- The Pictures Carry No Status Rule. Hình thiết bị (`img/devices.svg`, vạch `--rk-type-*`) chỉ nói loại; trạng thái vẫn là pill / glyph 4 mức.
- The Three Themes Rule. Theo hệ thống / Sáng / Tối, mặc định theo hệ điều hành; mọi cặp chữ ≥ 4,5 : 1, glyph / viền ô / focus ≥ 3 : 1 ở cả hai theme.
- The No Shouting Rule. Không viết hoa toàn bộ cho nhãn nhóm hay tiêu đề; chữ hoa chỉ cho nhãn 4 mức trạng thái.
- The Vietnamese Numbers Rule. Mọi số người đọc theo vi-VN: `1.234.567` · `1.234,5` · `9,6%`; ngày `dd/mm/yyyy`.
- The Same Row Rule. Ô nhập cùng hàng phải thẳng hàng dù nhãn dài ngắn khác nhau; nhãn một dòng, chỉ tên + đơn vị.
- The Two Segments Rule. Nút chọn đoạn có hai kiểu: tab viền `.sim-tab` để đổi trang / khung con, pill `.hm-view` để chọn chế độ xem / lọc trong cùng một khối; không dùng `.btn[aria-pressed]` làm nhóm chọn đoạn.
Don't:
- Don't thêm mã màu hay px mới ngoài token, và đừng chép màu web vào báo cáo PDF / Excel (giữ HSC).
- Don't dùng pill 4 mức cho trạng thái quy trình hay ưu tiên, và đừng viết `<span class="pill …">` bằng tay.
- Don't dùng màu trạng thái cho series biểu đồ.
- Do dùng thang một sắc `--chart-seq-1…5` cho ma trận đậm nhạt, chữ trên nền nấc lấy đúng `--chart-seq-ink-1…5` cùng số (≥ 4,5 : 1 ở hai theme).
- Don't dùng `input type="date"`; dùng `input[data-date]` (`uiDateUpgrade` tự nâng cấp: gõ dd/mm/yyyy, ô ẩn giữ id + giá trị ISO).
- Don't cắt chữ thiết yếu bằng "…" hay để trang cuộn ngang ở 390 px.
- Don't dùng chữ < 12 px (trừ nhãn rail 11 px), viết hoa toàn bộ nhãn nhóm, hay trộn Anh – Việt trên nhãn (giữ thuật ngữ ngành: VM, host, RPO, Opex).
- Don't dùng GSAP / scroll reveal hay chuyển động trang trí.
Do:
- Do mở trang tổng quan bằng khối kết luận (vạch 4 px + một câu) trước mọi bảng.
- (+4 more)
Map: design-system/ico/MASTER.md
Map: frontend/css/tokens.css
Full: .impeccable/design-full.md (read a section when you need its detail)
