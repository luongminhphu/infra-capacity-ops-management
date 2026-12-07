> Giữ tên: được `design-system/ico/MASTER.md` trích dẫn. Gỡ khi MASTER thôi trích dẫn.
# Gate 1 — PLAN-ui-modern v1 (Fable, 01/12): BLOCK → kế hoạch viết lại
- F1 Blocker import map bị CSP chặn → Accepted: bỏ U1 dạng ES modules.
- F2 Blocker core.js export phá test parity → Accepted: core / api / ui giữ classic script.
- F3/F4/F5 Major global gọi chéo, test khoá cấu trúc, có cách rẻ hơn → Accepted: PR-C (lucide rút gọn, lười theo MODULES, giữ global) + test callIf.
- F6 Major sankey Opex/Capex bịa phân bổ → Accepted: thành phần → hệ thống → phòng ban (chủ sản phẩm chọn).
- F7 Major heatmap không có chuỗi cluster → Accepted: PR-G chốt nguồn số trước.
- F8 Major ECharts lệch MASTER §8 → chủ sản phẩm vẫn chọn ECharts: bắt buộc theme từ chartPalette / token, bảng thay thế, định dạng vi-VN, tooltip escape, nạp lười, NOTICE; ghi MASTER §8 ngoại lệ trong PR-E.
- F9 Major đồ thị CI thiếu cạnh / IP / giới hạn → Accepted: PR-D.
- F10/F11 → Accepted: bỏ @layer / nesting / Web Components.
- F12 Minor ts-check → Accepted: PR-B trước PR-C.
- Q1 chủ sản phẩm: chậm khi chuyển trang / tab → PR-A đo chuyển tab, không chỉ tải đầu.
