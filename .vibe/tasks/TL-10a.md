# TL-10a: Helper timeline — sửa Gate 2 + /simplify (ui.js, CSS)
## Mục tiêu
Gom các phần lặp ở view vào helper; sửa lỗi helper Gate 2. Sau task này view CŨ có thể tạm vỡ chữ ký — TL-10b sửa view ngay sau (cùng agent / agent kế); ghi rõ chữ ký mới trong báo cáo.
## Bối cảnh: .vibe/CHALLENGES.md mục "TL" (G2-F1, F2, F6, F7, F8 + dòng /simplify). Quy tắc CLAUDE.md 6, 7, 12.
## Phạm vi: `frontend/js/ui.js`, `frontend/css/modules.css`. Không sửa view (TL-10b), không backend.
## Yêu cầu
1. `uiDuration(ms)` trong ui.js cạnh `uiDateTime`: "x ngày y giờ" / "x giờ y phút" / "x phút" (số qua `uiNumber`), giá trị null/âm → '' . (TL-10b đổi `incDuration` / `bkdSpan` dùng nó.)
2. `uiEChart`: giữ handle trên element (vd `el._uiChart`); tạo mới trên element đã có handle → dispose handle cũ trước. Mỗi lần `make()` dọn mọi handle đã đăng ký (Set module) có `el` không còn `isConnected`. Thống nhất: `destroy()` là tên chính (giữ `dispose` alias nếu code ngoài timeline còn dùng — grep).
3. `uiTimelineHtml(opts)` nhận object: `{ table = '', note = '', read = '', legend = [], levels = true, changeTag = true }` (bỏ tham số vị trí; xoá `levels` nếu thật sự không ai truyền false — grep sau TL-10b; tạm giữ). `read` (câu cách đọc) đặt TRONG `[data-ui-tl-box]` để nhánh không vẽ gỡ luôn. `table` rỗng → không `<details>`. Gộp `uiTimelineLegend` vào nếu chỉ một nơi dùng.
4. `uiTimelineDraw(root, lanes, pts, opts)`:
   - `opts.bucket` (ms) ghi đè cỡ gom tự động (V1 dùng cỡ của server); tooltip nhóm theo cỡ: cỡ ngày → `uiDateTime(s,'date')` + "cả ngày".
   - Gom: cộng `n` (mặc định 1) và `followed` (mặc định 0) của các điểm trong nhóm; `symbol` nhận đối tượng nhóm có `followed` (để ◆ không mất khi gộp).
   - `opts.fit = true`: trục = [min điểm − pad, max điểm + pad], pad = max(10 % khoảng, cỡ gom) (thay phần tự tính ở backup_diagnose).
   - Chip "Bây giờ": ẩn/hiện bằng `hidden` theo `showNow` mỗi lần vẽ (không `.remove()`), để vẽ lại trên cùng DOM không lỗi (G2-F2).
   - aria: helper tự gán id cho `details.chart-table` (nếu có) và đặt `aria-describedby` của hộp chart; nếu không có `<details>` thì dùng `opts.describedBy` (chuỗi id).
5. CSS (modules.css): gộp hai luật `.ro-grid tbody th` trùng; trong khối `.mc-*` thay bản chép sr-only (`clip:rect…`) bằng class `.sr-only` chung (ghi lại tên class cần đổi trong sla.js cho TL-10b) hoặc `clip-path` như shell.css — không đổi giao diện.
## Tiêu chí
- [ ] `node --check frontend/js/ui.js`; grep chữ ký cũ `uiTimelineHtml(` liệt kê chỗ gọi cần sửa (báo cho TL-10b).
- [ ] Không chạy DEMO ở task này (view đang lệch chữ ký).
