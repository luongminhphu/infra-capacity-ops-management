# HD-2: Trang Đề xuất (Trung tâm dữ liệu → Đề xuất) + tài liệu
## Mục tiêu
Admin mở `#/dcim/suggestions`, thấy mọi ô ICO gợi ý điền cho sổ thiết bị (thiết bị · trường · đang có → đề xuất · nguồn), chọn hàng loạt, xem cảnh báo, áp dụng, bỏ qua, hoàn tác.
## Bối cảnh
- API đã có (HD-1): `api.dcAssets.listSuggestions / applySuggestions / undoSuggestions / dismissSuggestions` — đọc `backend/app/routers/dc_assets.py` và `backend/app/dc_suggest.py`. KHÔNG sửa backend (đang được phản biện).
- Mẫu làm theo: `frontend/js/views/dcim.js` (tab Đối tác / Giữ chỗ), `routes.js`, `index.html` (section), cách một tab chỉ-admin khác được ẩn khỏi menu (vd `#/security/access`). Skill bắt buộc: `web-layout`. Quy tắc 5, 6, 12, 13; `design-system/ico/MASTER.md` §6.
## Phạm vi
- Sửa: `frontend/js/views/dcim.js` (hoặc file mới `dcim_suggest.js` khai module trong `routes.js` nếu > 120 dòng), `frontend/js/routes.js`, `frontend/index.html`, `frontend/js/views/dc_assets.js` (hai nút cũ: nhãn "Xem đề xuất", đích `#/dcim/suggestions?field=kind` và `?field=vendorId`), `frontend/css/modules.css` (chỉ khi thật cần, cuối file), `docs/huong-dan-chi-tiet.md`, `CLAUDE.md` (dòng Thiết bị Data Center trong Bản đồ code: thêm ngắn `dc_suggest.py`, route; bỏ nhắc endpoint đã xoá).
- KHÔNG sửa: backend, `.vibe/`, `api_client.js`. Không commit / push.
## Yêu cầu
1. Tab thứ 8 *Đề xuất*, chỉ admin; người khác mở link thì thấy thông báo cần quyền admin.
2. Trên cùng `uiVerdict`: số ô đề xuất / số thiết bị; số ô cần xem riêng (`selectable` false). Có `ownerProposals` > 0 thì một dòng liên kết sang nơi duyệt đề xuất owner (Cài đặt → Owner), không xử lý ở đây.
3. Thanh lọc: Trường (kèm số), Nguồn, ô tìm thiết bị / SN / asset tag, ô chọn "Hiện mục đã bỏ qua". Đọc `?field=` lúc mở. Mục `dismissed` ẩn mặc định, có nút đưa lại.
4. Bảng (`table-stack` ở điện thoại): ô chọn · Thiết bị (link hồ sơ như chỗ khác dùng, SN phụ) · Trường · Đang có · Đề xuất · Nguồn + `note`. *Chọn tất cả* chỉ chọn dòng đang lọc có `selectable`; dòng `selectable` false vẫn chọn tay được. Một ô (id, field) chỉ chọn một giá trị: chọn giá trị này thì bỏ giá trị kia. Tối đa 500 mục / lần, vượt thì chọn 500 đầu và nói rõ. Đổi bộ lọc: giữ lựa chọn nhưng nêu số đã chọn đang bị ẩn, hoặc bỏ chọn dòng bị ẩn — chọn cách bỏ chọn cho đơn giản và an toàn.
5. Nút *Áp dụng N ô* → gọi `dryRun: true` → hộp thoại xác nhận nêu số ô / thiết bị, cảnh báo (dùng lại chữ cảnh báo của hộp *Sửa hàng loạt*: tách hàm chung nếu đang nằm trong hộp đó), danh sách ô ghi đè giá trị đang có → *Áp dụng*. Xong: toast + nạp lại; khung *Đã áp dụng trong 24 giờ* liệt kê `runs` (giờ, người, số ô, nút *Hoàn tác* hoặc "Đã hoàn tác"); hoàn tác hỏi xác nhận, báo số ô khôi phục và số ô giữ nguyên vì đã sửa tiếp. Kiểm `dcState` / cache danh sách thiết bị phải nạp lại sau khi ghi.
6. 409: detail có thể là chuỗi hoặc `{message, changed}`; hiện message tiếng Việt và nạp lại danh sách. Kiểm `apiRequest` xử lý detail dạng object ra sao.
7. *Bỏ qua* cho các dòng đã chọn; không hỏi xác nhận (đưa lại được).
8. Rỗng: `uiEmpty`; lỗi tải: `uiError` có nút thử lại. Bàn phím + nhãn a11y cho ô chọn. Mọi chuỗi ngoài qua `esc`.
9. Docs: mục ngắn "Đề xuất điền dữ liệu" trong phần Trung tâm dữ liệu (nguồn nào điền trường nào, khi nào không đề xuất, chọn tất cả bỏ qua dòng nào, hoàn tác 24 giờ, bỏ qua); sửa dòng ~856 về NCC và chỗ nhắc gán loại theo gợi ý; mục nhập Excel: ô trống ở hãng / model / SN / ngày giữ giá trị ICO.
## Tiêu chí hoàn thành
- [ ] `run_demo.sh` + `seed_spend.py` (ICO_PASS từ file `/tmp/claude-0/-home-user/a33a639d-f4ab-5a27-881c-e22fd6780914/scratchpad/pw`, PATH có /tmp/venv/bin, cổng 8765) rồi Playwright 1440 + 390: áp dụng, bỏ qua, đưa lại, hoàn tác chạy thật; `ui_audit.js` không lỗi trên `#/dcim/suggestions` và `#/dcim/devices`. Xong thì tắt demo đã bật (đúng tiến trình của mình). Nếu demo thiếu dữ liệu cho một nguồn (OME, Zabbix, Opex, loại) thì tạo thiết bị phù hợp qua API trong script thử, và nói rõ nguồn nào có sẵn.
- [ ] Ảnh `/mnt/project-files/nb-fill/de-xuat-1440.png`, `de-xuat-390.png`, `xac-nhan-1440.png` (deviceScaleFactor 2)
- [ ] `tests/test_frontend_api_usage.py`, `tests/test_api_catalog.py` và test nào đọc routes / index.html pass (chạy song song, đừng để một lệnh quá 2 phút)
