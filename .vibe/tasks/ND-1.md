# ND-1: Nhân bản tủ rack
## Bối cảnh cần biết
- Đọc `.vibe/PLAN.md` (mục *Sau Gate 1* đè lên quyết định phía trên) và CLAUDE.md quy tắc 5, 7, 12, 13. UI tiếng Việt có dấu; code, comment tiếng Anh. Thay đổi nhỏ nhất, dùng helper có sẵn.
- Các coder khác đang sửa file khác cùng cây làm việc: chỉ đụng file trong *Phạm vi*, không `git add / commit / stash / checkout`. Không sinh lại `api_client.js`, không sửa docs / CLAUDE.md.
- Test: `cd backend && /tmp/venv/bin/python -m pytest <file> -q -p no:cacheprovider`; không chạy cả bộ. pyflakes: `/tmp/venv/bin/python -m pyflakes <file>`.
- Căn hàng ô nhập theo skill `web-layout` (chủ sản phẩm từng phàn nàn ô bị lệch).
## Phạm vi
- Được sửa: `backend/app/racks/service.py`, `backend/app/routers/racks.py`, `frontend/js/views/racks.js`, `frontend/js/ui.js` (chỉ thêm helper tên), `backend/tests/test_racks_clone.py` (mới).
## Yêu cầu
1. LÀM ĐẦU TIÊN: helper `uiCloneName(name, max)` trong `ui.js`: cắt tên gốc cho vừa `max` rồi thêm " (bản sao)" (ND-3 chờ dùng).
2. `POST /api/racks`: khoá `cloneFrom` (int) + `cloneItems` (bool, mặc định true); sai kiểu → 422. Tủ gốc không còn → 404, không ghi gì. Cùng transaction với `save_rack`: chép `DcRackItem` có `kind != 'partner'` theo cột (không qua `save_item`). Response thêm `copiedItems`. Audit `racks.create` thêm `clonedFrom`, `copiedItems`. Cảnh báo quá U dùng `overflow_warnings` sẵn có.
3. `rkRackForm(r, prefill, from)`: `v = r || prefill`; nhân bản = `rkRackForm(null, rkCloneOf(gốc), gốc)`. Chú ý `inCage`, siteId, `disabled` ô Site: bản sao giữ site, không ở ô nào. Tiêu đề "Nhân bản từ …", khung ghi chú nói rõ chép gì / không chép gì (thiết bị, thiết bị đối tác, giữ chỗ, ô sơ đồ), ô chọn "Chép N thiết bị thụ động" kèm tên loại, chỉ khi N > 0. Ô tên focus + select. Đường prefill hiện có từ ô sơ đồ trống vẫn chạy.
4. Mục "Nhân bản tủ rack" trong menu thao tác của tủ, cùng quyền với Sửa. Sau khi lưu mở tủ mới, toast nêu số thiết bị thụ động đã chép theo response.
5. Form giữ `notes` của nhánh điện khi sửa và nhân bản (hiện bị rơi); khoá nút khi đang gửi.
## Tiêu chí hoàn thành
- [ ] test: chép nhánh (cả ghi chú) + thiết bị thụ động; `cloneItems=false`; không chép đối tác / thiết bị / giữ chỗ / ô; trùng tên cùng site 422 và số tủ, số món không đổi; 404; viewer 403; tủ gốc không đổi; món vượt U cuối không chặn
- [ ] `tests/test_racks_api.py tests/test_racks_power_res.py tests/test_racks_draw.py tests/test_frontend_*.py` pass
