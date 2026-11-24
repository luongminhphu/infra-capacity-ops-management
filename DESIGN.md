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

<!-- impeccable:design-map -->
Name: ICO — Infra Capacity Ops Management
Colors: primary: signal-cyan #1FA3BA; secondary: series-violet #8070F0; neutral: rack-graphite #0E1319; status: status-safe #4CC38A; secondary: series-pink #D45EA3; neutral: cold-ink #E8EEF5 (+3 more in the sidecar)
Fonts: Be Vietnam Pro (verdict, headline, title, body, label); JetBrains Mono (machine-code)
Spacing: 1 4px, 2 8px, 3 12px, 4 16px, 5 24px, 6 32px, 7 48px, 8 64px
Radius: xs 3px, sm 6px, md 10px, lg 14px, pill 999px
North Star: "Phòng máy — Bàn xử lý"
Rules:
- The Four Signals Rule. Trạng thái chỉ có 4 mức: AN TOÀN (`status-safe`, viền mảnh), THEO DÕI (`status-watch`, nền hổ phách
- The Status Is Not Decoration Rule. Không dùng màu trạng thái cho series biểu đồ, nhãn phân loại hay trạng thái quy trình
- The Cyan Is A Verb Rule. Cyan nghĩa là "bấm được / đang chọn / đang focus".
- The No Shouting Rule. Không viết hoa toàn bộ cho nhãn nhóm hay tiêu đề; chữ hoa chỉ cho nhãn 4 mức trạng thái (và tiêu đề
- The Vietnamese Numbers Rule. Mọi số người đọc theo vi-VN: `1.234.567` · `1.234,5` · `9,6%` — qua `uiNumber` / `fmtNum`.
- The Same Row Rule. Ô nhập cùng hàng phải thẳng hàng dù nhãn dài ngắn khác nhau; nhãn một dòng, chỉ tên + đơn vị.
- The Flat Panel Rule. Thẻ, panel, bảng không có bóng; chỉ thứ nằm trên trang (dialog, popover) mới nổi.
Don't:
- Don't thêm mã màu hay px mới ngoài token, và đừng chép màu web vào báo cáo PDF / Excel (giữ HSC).
- Don't dùng pill 4 mức cho trạng thái quy trình hay ưu tiên, và đừng viết `<span class="pill …">` bằng tay.
- Don't dùng màu trạng thái cho series biểu đồ.
- Don't đặt bóng lên thẻ / panel / bảng.
- Don't cắt chữ thiết yếu bằng "…" hay để trang cuộn ngang ở 390 px.
- Don't dùng chữ < 12 px, viết hoa toàn bộ nhãn nhóm, hay trộn Anh – Việt trên nhãn (giữ thuật ngữ ngành: VM, host, RPO, Opex).
- Don't dùng GSAP / scroll reveal hay chuyển động trang trí.
Do:
- Do mở trang tổng quan bằng khối kết luận (vạch 4 px + một câu) trước mọi bảng.
- (+4 more)
Map: design-system/ico/MASTER.md
Map: frontend/css/tokens.css
Full: .impeccable/design-full.md (read a section when you need its detail)
