# LY-4: Gọn trang Thiết bị DC, Sơ đồ & tủ, Capacity, Điều hành, Liên thông (D5)

## Mục tiêu
Mỗi trang một kết luận, mỗi dữ kiện một chỗ; hai bảng còn cuộn ngang trên điện thoại thành thẻ. Không mất dữ kiện hay nút nào.

## Bối cảnh cần biết
- Quyết định D5, D6 trong `.vibe/PLAN.md`. Quy tắc CLAUDE.md: 5, 6, 7 (escape), 9, 12 (dùng helper có sẵn, xoá code / CSS / import chết), 13.
- Skill nên dùng: `web-layout`. Demo cây đang sửa: http://localhost:8770 (admin / critique-demo-2026), tối đa 2 trang trình duyệt cùng lúc. KHÔNG khởi động lại hay tắt demo.

## Phạm vi
- Được sửa: `frontend/js/views/{dc_assets,racks,capacity,executive,dcim_linkage}.js`, phần `#viewExecutive` và `#viewDashboard` của `frontend/index.html`, `frontend/css/modules.css`, test tĩnh trong `backend/tests/` nếu cần đổi.
- KHÔNG sửa: `home.js`, `incidents.js`, `app.js`, `ui.js`, `core.js`, `entity.js`, `marks.css`, backend app, tài liệu, `.vibe/`. Không commit, không push.

## Yêu cầu chi tiết
1. **Thiết bị DC** (`dc_assets.js`): trang có hai khối kết luận lớn. Bỏ khối `uiVerdict` của bảo hành (`dcWarrantyVerdict`) khi danh mục có thiết bị; thay bằng một dòng trong đầu panel *Bảo hành Dell ↔ Opex*: pill mức xấu nhất + "N máy chủ cần đối chiếu" + các loại chênh lệch kèm số. Khối kết luận đầu trang thêm một ý (points) "N máy chủ cần đối chiếu bảo hành Dell" với link / nút cuộn tới panel đó (`data-scroll-to` có sẵn). Mức của kết luận đầu trang không được nhẹ hơn mức bảo hành: dùng `uiWorst`, và nếu chính bảo hành kéo mức lên thì câu phải nói vậy. Khi danh mục trống, panel bảo hành là kết luận duy nhất (giữ rõ ràng như hiện nay).
   Bộ lọc: ở 1440 px bốn ô (Tìm, Nhóm, Loại, Trạng thái) nằm một hàng nếu làm được bằng CSS trong phạm vi trang; ô chọn "Chỉ mục cần xử lý" không đứng giữa hai ô chọn.
2. **Sơ đồ & tủ** (`racks.js`): kết luận đầu trang và dải KPI đang nói cùng số (lỗi phần cứng, máy OME thiếu). Giữ mỗi số một chỗ: khối kết luận giữ câu + mức; KPI giữ số; bỏ các ý trùng khỏi cột phải của kết luận (giữ ý "Còn N tủ khác" và tên máy lỗi nếu KPI không nói tên: chuyển tên vào `subHtml` hoặc tip của ô KPI). *Tìm chỗ đặt máy* và *Máy OME chưa có trong danh sách* thành hai khối gập (`<details class="panel rk-fold">` có tiêu đề + số), đóng sẵn, tự mở khi có kết quả tìm (`rkState.fit`) hoặc khi người dùng tới từ link; giữ trạng thái mở khi vẽ lại. Site và Khu vực nằm cùng một hàng ở 1440.
   Form tủ rack: phần nhánh điện (Kiểu nhánh + Nhánh A / B) vào một `<details>` "Nhánh điện", mở sẵn khi tủ đã khai nhánh, đóng khi thêm tủ mới. Kiểm lỗi ở trường nằm trong khối gập thì phải mở khối ra và focus trường đó.
3. **Capacity → Tổng quan** (`capacity.js`, `index.html`): cluster đang hiện hai lần (*Theo cluster* dạng ô và bảng *Phân bổ theo cluster*). Bỏ khối ô *Theo cluster* và mọi code / CSS / cột chỉ phục vụ nó; đưa bảng *Phân bổ theo cluster* lên vị trí đó, ngay dưới dải KPI. Dữ kiện nào chỉ khối ô có (vd câu giải thích vạch 80 / 100 %) thì đưa vào `panel-sub` của bảng. Kiểm người dùng khác của khối đó (báo cáo, in, `core.js`, test) trước khi xoá. Cột "Thu hồi được" đang bị bó 4–5 dòng: cho đủ rộng ở 1440.
   Điện thoại (≤ 640 px): bảng cluster dùng `table-stack` + `data-label` có sẵn (modules.css ~1189), không cuộn ngang; mọi ô có nhãn.
4. **Điều hành** (`executive.js`, `index.html`): đề xuất đang hiện hai lần (*sổ quyết định* `#execDecisionPanel` và thẻ `#execRecommendationsPanel`). Còn một lần: mỗi thẻ mang đủ dữ kiện của cả hai (câu quyết định `r.decision`, mức ưu tiên, thời điểm, tình hình, đề xuất, ảnh hưởng, mã đối soát), thẻ cần quyết định đứng trước với `uiTag('cần quyết định')`. Bỏ bảng và code của nó. Báo cáo PDF không đổi.
5. **Liên thông** (`dcim_linkage.js`): trên điện thoại ba bảng (*Độ phủ*, *Thiết bị thiếu liên kết*, *Đang chạy nhưng chưa có trong danh mục*) dùng `table-stack` + `data-label`; ô liên kết hiện nhãn cột + glyph + chữ (Có / Thiếu / Không áp dụng / Chưa đủ dữ liệu), không chỉ glyph. Màn hình rộng giữ nguyên.

## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && /tmp/v/bin/python -m pytest -q -p no:warnings $(ls tests/test_frontend*.py) tests/test_api_catalog.py tests/test_report_center.py` pass
- [ ] `/tmp/v/bin/python backend/scripts/check_api_usage.py` OK; `node --check` các file JS đã sửa
- [ ] `ICO_PASS=critique-demo-2026 ICO_URL=http://localhost:8770 node .claude/skills/web-layout/scripts/ui_audit.js --widths 1440,390 --pages dcim/devices,dcim/racks,dcim/linkage,capacity,home/executive`: không cuộn ngang, không phát hiện mới
- [ ] Playwright ở 1440 và 390: không `pageerror`; đúng một `.verdict` trên Thiết bị; trên *Capacity* và *Liên thông* ở 390 không `.table-scroll` nào có `scrollWidth > clientWidth`
- [ ] Chụp ảnh trước / sau và tự nhìn. Ảnh "trước" 1440: `/tmp/claude-0/-home-user/56948a7a-f8e1-56e7-b860-7791c9c54cb9/scratchpad/m/b-*.png`; ảnh của bạn để cùng thư mục, tiền tố `ly4-`
- [ ] Báo cáo: danh sách file:hàm đã đổi, dữ kiện / nút đã chuyển chỗ → chỗ mới, output lệnh kiểm chứng, việc chưa làm

## Ghi chú / bẫy đã biết
- Mức trạng thái chỉ 4 chữ qua `uiPill` / `uiLevelPill`; nhãn khác dùng `uiTag`. Đừng gọi hàm tải dữ liệu hai lần.
- Người khác đang sửa `marks.css`, `home.js`, `incidents.js`, `app.js`, `ui.js` cùng lúc: đừng đụng, đừng `git stash` / `git checkout` file nào.
- Mỗi script kiểm nên xong trong khoảng một phút.
