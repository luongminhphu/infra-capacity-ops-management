# T-E03…E06: nút "Xuất Excel" cho mọi danh sách lọc (P1e mở rộng)
## Mục tiêu
Mỗi danh sách có bộ lọc (ô tìm, chip, select, nút con số) ở các trang dưới đây có nút **Xuất Excel** tải đúng các dòng đang lọc,
cùng cột và cùng chữ như màn hình.
## Bối cảnh
- Mẫu đã làm: `frontend/js/views/licensing_summary.js::asItemsDialog` (nút + `asText` dùng chung bảng / file, đọc ô lọc lúc bấm).
- Helper chung (đã có, KHÔNG sửa): `frontend/js/ui.js` → `uiXlsxButton(attr)` (HTML nút) và
  `uiExportList({ btn, filename, title, cols:[{key,label,fmt?:'int'|'num1'|'pct'}], rows:[{key: text|number}], notes:[[nhãn, giá trị]…] })`.
  Helper khoá nút khi chạy, báo lỗi bằng uiAlert, thêm sheet "Ghi chú" (tên danh sách, số dòng, notes, giờ xuất). `notes` có giá trị rỗng / false tự bỏ.
- Quyết định PLAN.md (mục P1e "Mở rộng"): E4–E7. Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 + skill `web-layout` (nút trong
  `uiListPage({actions})` / thanh lọc, không cuộn ngang ở 390 px), 9 (danh sách VM luôn có cột IP), 12 (dùng helper, không chép), 13 (không `apiRequest`/`/api/` trong view).
## Yêu cầu chung
1. Xuất **toàn bộ mảng đã lọc** mà danh sách đang dùng, không chỉ phần đã vẽ (danh sách cắt 500 / 1000 / "Xem thêm" vẫn xuất hết tập đã lọc).
2. Chữ trong file = chữ hiển thị (nhãn trạng thái → chữ như "AN TOÀN" / "CẢNH BÁO", ngày → `uiDateTime(v,'full')` hoặc `uiDate`, tiền / số → số thô với `fmt`). Nếu view đã có hàm định dạng cột, tách phần chữ ra dùng chung bảng + file như `asText`; không viết bản định dạng thứ hai.
3. `notes`: ghi các bộ lọc đang áp (chữ tìm, chip, select), và "chỉ N / tổng" khi danh sách bị cắt ở server.
4. Danh sách phân trang ở server: gọi lại API list một lần với cùng bộ lọc và limit tối đa API cho (owners ≤ 500, backup jobs ≤ 5.000, spend `size` ≤ PAGE_MAX); nếu tổng > số đã tải thì xuất phần đã tải + note "Chỉ gồm N / tổng dòng". Không viết vòng lặp nhiều trang. Trần chung 20.000 dòng.
5. `filename`: ASCII `ICO_<Ten_danh_sach>`; `title` tiếng Việt ngắn (server tự cắt 31 ký tự).
6. Luôn truyền `btn` cho helper; nút tắt khi 0 dòng nếu dễ làm; đọc giá trị bộ lọc lúc bấm.
8. **Nút báo cáo có sẵn (G1-F1)**: trang đã có nút Excel / báo cáo server **đã theo đúng bộ lọc của danh sách** → không thêm, ghi "bỏ qua: đã có" trong báo cáo. Trang có nút Excel không theo lọc → vẫn thêm nút mới, đặt **trong thanh lọc của danh sách** (tham số `extra` của `uiListBar`, hoặc cạnh ô tìm / chip của danh sách), không đặt trong `panel-toolbar` cạnh PDF / Excel; gắn `title="Tải các dòng đang lọc"`. Vị trí này dùng thống nhất cho cả 4 task.
9. **Thứ tự và cột (G1-F9)**: dòng theo đúng thứ tự đang hiển thị (kể cả khi đã sắp xếp theo cột); danh sách VM luôn có cột "IP" riêng ngay sau tên VM, kể cả khi màn hình gộp IP vào ô tên.
10. Không đổi chữ ký hàm dùng chung giữa các view (vd `owners.js::osAssignDialog`).
7. Không thêm CSS, không sửa ui.js / routes.js / backend. Cần CSS hay helper mới → dừng và báo.
## Kiểm chứng (bắt buộc, dán output)
- `node -e "new Function(require('fs').readFileSync('<file>','utf8'))"` mỗi file đã sửa.
- `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_frontend_api_usage.py tests/test_api_catalog.py tests/test_report_center.py -q -p no:warnings`
- DEMO đang chạy ở http://localhost:8765 (admin / DemoPass12345). Không tự khởi động / dừng server (task khác dùng chung); không chạy được thì báo. Viết script Playwright tạm trong `/tmp/claude-0/-home-user/01572312-d7c5-577f-86e5-469042490492/scratchpad/<task>/` (chạy bằng `NODE_PATH=$(npm root -g) node`): với mỗi danh sách, mở trang, đặt một bộ lọc, bấm Xuất Excel, lưu file, đếm dòng bằng `/tmp/claude-0/venv/bin/python -c "import openpyxl…"` và so với số dòng màn hình. Báo bảng: danh sách → số dòng màn hình → số dòng file. Danh sách không có dữ liệu ở DEMO thì ghi "không có dữ liệu demo".
## Bẫy
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa, không tắt hook.
- Không đụng file ngoài danh sách của task (task khác chạy song song).

## File của từng task (chỉ sửa đúng các file này)
- E-03: views/agents.js, endpoint.js, vcaccess.js, config_audit.js, lifecycle.js, ransomware.js
- E-04: views/infra.js, contention.js, capacity.js (bảng Compliance: thanh lọc tĩnh ở `frontend/index.html` quanh `#complianceSearch` — chỉ E-04 được sửa index.html, và chỉ chỗ đó), entity.js (VM trên host / datastore), dc_assets.js (danh sách + bảo hành), licensing_summary.js (`asMissingHtml` "VM chưa có agent"). Bỏ qua hardware.js (Excel đã theo lọc).
- E-05: views/incidents.js, itsm.js (danh sách yêu cầu), rollout.js, sla.js, dr.js, backup.js (clients, jobs), showback.js (reclaim), owners.js (VM của hệ thống, danh sách hệ thống, VM chưa có owner). Bỏ qua outage.js (Excel đã theo lọc).
- E-06: views/spend.js (Opex), spend_capex.js, spend_contract.js, payments.js, spend_proposal.js, spend_quote.js (nhà cung cấp, báo giá), spend_docs.js, spend_plan.js (dòng kế hoạch), solution.js (báo giá hãng, phương án: lọc bằng ẩn `tr` → xuất theo `solState.list` lọc bằng cùng điều kiện).
