# LY — Bố cục phương án A, mục tiêu 35/40

# Mục tiêu
Chủ sản phẩm chọn phương án A cho Trang chủ, thẻ VM, điều hướng (23/12/2026, hình ở `critique/phuong-an-35/`). Làm đúng ba hình đó, sửa các điểm trừ lặp lại của lần chấm trước (32/40), chấm lại bằng hai người chấm mới cùng đề bài cũ. Không đạt 35 thì báo điểm thật.

# Ngoài phạm vi
- Không cột / bảng DB mới, không đổi công thức, mức trạng thái, token màu, font. Không gộp Inbox với Sự cố.
- Thẻ host / cluster / máy chủ / datastore giữ bốn tab hiện có (chủ sản phẩm chỉ chọn cho thẻ VM).
- Tạo nhiều thiết bị một lần: đã có Nhập Excel.
- Chỉ code sau khi PR xuất Excel danh sách thiết bị được merge. Merge PR này: chờ chủ sản phẩm duyệt.

# Quyết định
- D1 Điều hướng: mọi mục dùng tab trên đầu trang; bỏ cây con ở menu trái. Tách `MENU`:
  - Backup & DR → **Backup** (Tổng quan, Client & RPO, Job backup, Chẩn đoán lỗi, Tuân thủ lịch, Độ phủ VM) và **Kho backup & DR** (Flex Appliance, Dung lượng, Lưu trữ backup, Giả định, Khôi phục & DR).
  - Cài đặt → **Ngưỡng & thông báo** (4), **Dữ liệu & tích hợp** (6), **Quy tắc owner** (2), **Truy cập** (4). 18 → 22 mục. Key: `backup`, `backupstore`, `settings`, `setdata`, `setowner`, `setaccess` (chỉ `[a-z]+`, test regex đọc được).
  - Tên cha vẫn nhìn thấy: menu con có nhãn nhóm "Cài đặt" phía trên bốn mục (thuộc tính `parent: 'Cài đặt'`), thanh trên ghi "Cài đặt / Dữ liệu & tích hợp", phím `G S` hiện "Cài đặt". Nhờ đó hơn 120 câu "Cài đặt → …" vẫn dẫn đúng chỗ (F1). Chữ "Backup & DR" còn 6 chỗ: sửa tay.
  - Trang chủ giữ nguyên bốn mục ở menu trái như hình A (F13). `pinName` xét slug rỗng, không so đường dẫn với key.
  - Đường dẫn KHÔNG đổi: mục mới có `base: 'backup'` / `base: 'settings'`, `PAGE_ROUTE.path` dựng từ `base || key`. Link cũ, email, `inbox`, trang đã ghim, phím G, `#/settings/...` chạy như cũ, không cần alias.
  - Xoá `PAGE_TAB_GROUPS`, `tabGroups`, `subNavGroups`, nhánh `nav-sub` trong `markNav` / `navPlace`, CSS `.nav-sub*`, `.tab-group*`, `.page-tabs-grouped`, `.page-tabs-in-menu` (giữ `.nav-sub-label` của Đã ghim). Điện thoại giữ ô chọn "Mục".
  - Sửa test `test_frontend_links`, `test_frontend_markup` theo cấu trúc mới (≤ 8 tab mỗi mục không còn ngoại lệ), MASTER §6 và hướng dẫn.
- D2 Trang chủ: một dòng kết luận (pill + câu + số việc đang mở, trong đó bao nhiêu việc cũ, Capacity một cụm có link), hộp *Làm trước* 3 cột, rồi tới danh sách. Bỏ cột phải và dải chip miền; thay bằng ô chọn **Mọi miền** cạnh **Mọi mức**, nhóm theo mục menu (`optgroup`), mỗi nguồn kèm số việc, nhóm cuối "Không có việc". Vẫn dùng `homeState.source` và `?source=`. Khi Inbox không đọc được: vẫn nói "chưa kết luận được", không hiện số 0. Nút AI tóm tắt giữ.
  - Mốc đo: dòng việc đầu tiên ≤ 430 px ở 1440 × 900, ≤ 600 px ở 390 × 844.
  - Bốn ca câu: có việc mới · không có việc mới nhưng còn tồn ("Không có việc mới; còn 4 việc cũ, 3 vượt ngưỡng ở …") · sạch · không đọc được (F11). Mốc đo tính khi không có bộ lọc, không có khung AI, mọi nguồn đọc được.
  - Ô Mọi miền: chữ mỗi dòng kèm số và mức nặng nhất ("Backup · 60 · vượt ngưỡng"), nhóm nặng xếp trước, đầu mỗi nhóm có "Tất cả <mục>"; thêm `?entry=` để link "Xử lý N việc của mục này" lọc đúng mục (F10).
- D3 Thẻ VM một trang: tên + mức + Bật / Tắt + một câu; **Cần xử lý**; **Thông tin**; **Các phần khác**.
  - Mỗi mảng (Sự kiện, Backup, Agent tiêu chuẩn, Sophos, Zabbix, Nghẽn, Cấu hình & tuân thủ, Yêu cầu ServiceDesk, Liên kết & tác động) xuất hiện đúng MỘT lần: mức khác AN TOÀN thì ở *Cần xử lý*, còn lại ở *Các phần khác*, xếp theo mức. Mỗi mảng là một hàng thường: mức + tên + một câu + nút việc chính + nút "Chi tiết" có `aria-expanded` mở vùng bên dưới (không đặt nút trong `<summary>`, F8). Vùng mở = panel hiện có, ẩn tiêu đề panel lặp.
  - Mức và câu lấy từ `enVmParts` / `enSyncParts` (thêm `key`; mức mảng = nặng nhất của các phần cùng key), không tính lại; mức chung = nặng nhất của các mảng. Câu tóm tắt theo bảng mảng × (an toàn / xấu / không áp dụng / chưa có dữ liệu / nút chính) chốt trong brief LY-3 (F3). "Không áp dụng", "chưa có dữ liệu" và AN TOÀN là ba trạng thái khác nhau.
  - Sự kiện: câu đầu thẻ đếm mảng cần xử lý, không cộng sự kiện. Mảng Sự kiện chỉ lên *Cần xử lý* khi mức của nó nặng hơn mọi mảng khác, để không báo một chuyện hai lần (F4). Dòng có sẵn chỗ từ đầu với ba trạng thái đang đọc / lỗi + Thử lại / kết quả; đang đọc hoặc lỗi mà phần còn lại an toàn thì mức chung là "chưa đủ dữ liệu" (F5).
  - Bổ sung mảng Phiếu cấp mới (gộp với Yêu cầu ServiceDesk) và Thay đổi gần đây (gộp với Sự kiện). Brief có bảng kiểm mọi dữ kiện và nút hiện có → chỗ mới (F6): ngày không hoạt động / tắt, nhiều IP, tag ghi đè HĐH, volume › mảng, mức máy chủ vật lý, owner / deputy / support / dự án / mức quan trọng / gán bởi; mọi nút hiện có.
  - *Thông tin* gộp Hồ sơ nhanh + Thông tin VM + Hệ thống & Owner, mỗi dữ kiện một lần (IP luôn có, quy tắc 9). Tách phần dựng dòng của `vmQuickHtml` thành hàm trả mảng `[nhãn, html]`, khung Ctrl K và thẻ dùng chung (F7). Nhãn deputy đổi "Backup" → "Owner dự phòng".
  - Sự kiện tới muộn (`enVerdictAdd`): thêm / dời đúng dòng Sự kiện, không vẽ lại các mảng đang mở, không làm mất focus.
  - Link cũ `?tab=events|config|inventory` mở sẵn mảng tương ứng. Gán hệ thống / đối soát vẽ lại thẻ thì giữ các mảng đang mở (F14). Đồ thị tác động vẽ khi mở mảng, đổi theme chỉ vẽ lại khi đang hiện (cytoscape cần khung có kích thước).
- D4 Bỏ hàng "Quay lại · Trang chủ › VM" lặp với thanh trên của mọi thẻ; giữ nút mũi tên quay lại (vẫn `history.back()`) cạnh tên thẻ, vì thanh trên ẩn tên miền dưới 1280 px (F2).
- D6 Hai PR (F9): **PR 1** = D1–D4 (Gate 2 riêng cho LY-1 và LY-3); **PR 2** = D5. Chấm thử sau PR 1, chấm chính thức sau PR 2.
- D5 Điểm trừ còn lại (chỉ sửa đúng các chỗ hai người chấm đã nêu, liệt kê file:dòng trong brief, không quét cả app):
  - Thiết bị DC: một khối kết luận; Sơ đồ & tủ: bớt khối phía trên sơ đồ; Capacity: cluster chỉ một dạng (bảng), ô thẻ bỏ hoặc gập.
  - Sự cố: chọn nhiều dòng (ô chọn như Inbox) → nhận hàng loạt qua `POST /api/incidents/bulk/ack` có sẵn.
  - Một kiểu gập / mở cho mọi khối; Đã xong tách "đã xong" và "đang ẩn tới ngày"; Điều hành chỉ nêu đề xuất một lần.
  - Cluster / datastore trùng tên kèm vCenter; thuật ngữ nguồn (co-stop, high-water, VCSA) có ⓘ; nút chỉ có icon trên thanh trên có nhãn khi đủ rộng.
  - Mất mạng: chip nguồn dữ liệu không còn xanh "15/15". Form tủ rack gập phần nhánh điện. Tóm tắt lỗi form cùng một chỗ. Thẻ lỗi 500 luôn có mã để báo.
  - Liên thông và Phân bổ theo cluster trên điện thoại thành thẻ, không cuộn ngang.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|---|---|---|---|---|
| LY-1 | D1 điều hướng (routes.js, app.js, CSS, test) | — | Cao | done |
| LY-2 | D2 Trang chủ (home.js, pages/trang-chu.md) | LY-1 | TB | done |
| LY-3 | D3 + D4 thẻ VM (entity.js) | LY-1 | Cao | done |
| LY-4 | D5 phần DC + Capacity + Điều hành | LY-1 | TB | review |
| LY-5 | D5 phần Sự cố, Inbox Đã xong, chip mất mạng, lỗi, thuật ngữ | LY-2 | TB | review |
| LY-6 | MASTER, DESIGN, hướng dẫn, chấm lại | tất cả | Thấp | todo |

# Tiêu chí hoàn thành
- [ ] Test: mọi đường dẫn trước thay đổi (danh sách chụp từ `MENU` cũ) vẫn mở đúng trang; 22 mục, mỗi mục 2–8 tab
- [ ] `git grep PAGE_TAB_GROUPS|nav-sub-group|hm-strip` không còn trong `frontend/`
- [ ] Playwright: mốc đo D2; thẻ VM: mỗi nhãn dữ kiện một lần, không mảng nào ở hai chỗ, `?tab=events` mở mảng Sự kiện, mức chung = nặng nhất; VM tắt, VM không có client backup, VM không gán hệ thống đều hiện đúng
- [ ] Thẻ VM: thêm ca VM không có trong sổ CI, timeline trả 500, đủ bảng kiểm dữ kiện / nút; nút quay lại có ở 390 và 1024 px
- [ ] Thẻ host / cluster / máy chủ / datastore: còn bốn tab, `?tab=events` và phím ← → chạy
- [ ] Danh sách đường dẫn cũ chụp từ main trước khi sửa; hướng dẫn sử dụng có mục cho từng mục menu mới
- [ ] `ui_audit.js` 1440 + 768 + 390: không cuộn ngang trang; bàn phím mở được mọi mảng
- [ ] pytest, pyflakes, check_api_usage, /simplify, /security-review
- [ ] Hai người chấm mới, cùng đề bài; báo cả hai điểm và trung bình
