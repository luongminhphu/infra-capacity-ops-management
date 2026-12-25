# UI10: quy tắc chung cho mọi task (đọc trước brief của task)
Mục tiêu: người dùng ICO làm việc nhanh hơn, không hiểu sai số liệu. Sửa đúng điều brief nêu, tại gốc, ít code nhất. Không thêm tính năng ngoài brief, không đổi công thức, token màu, font, cột DB.
Đọc: `CLAUDE.md` (quy tắc 5, 6, 7, 9, 12, 13), `.claude/skills/web-layout/SKILL.md`, `.claude/skills/impeccable/reference/craft-floor.md`, `design-system/ico/MASTER.md` §3, §6.
## Mẫu dùng chung, không viết bản riêng (frontend/js/ui.js)
- Lỗi nhập: form `novalidate`, thuộc tính `required/min/max/step/pattern` trên ô, lưu thì `if (!uiFormValid(form)) return;`; luật chéo ô thì `setCustomValidity` trước đó; lỗi server có `err.field` thì `uiFieldError(form, err)`, còn lại hiện ngay cạnh nút bằng `uiSetStatus`. Không `uiAlert` cho lỗi nhập. Lưu lỗi thì hộp thoại còn mở, chữ đã gõ còn nguyên. Một lần bấm đánh dấu MỌI ô sai.
- Ghi xong: `uiToast('Đã <việc> <tên đối tượng>', { undo })`; `undo` chỉ khi có API đảo đúng nguyên trạng. Sau khi đóng hộp thoại mới gọi toast. Nút bị khoá lúc gửi phải mở lại ở `finally`.
- Focus: trước khi vẽ lại, trả focus về dòng / nút của chính đối tượng, hoặc danh sách. Có lưới an toàn chung (`uiFocusWas`) khớp theo id / data-*, đừng dựa vào nó khi biết rõ chỗ cần về.
- Kết luận trang: `uiVerdict(level, meta, câu, điểm phụ, nhãn, nút)`; câu nêu điều nặng nhất kèm tên đối tượng và số; không lặp lại số đó ở dải KPI. Chưa đọc được dữ liệu / phạm vi rỗng thì không hiện AN TOÀN.
- Bảng ở 390 px: `.table-stack` + `data-label` trên từng `td`, nút ở `td.stack-actions`; ở 1440 px cột quyết định và cột thao tác phải thấy ngay, không cuộn ngang: gộp cột phụ thành `.muted-sub` dưới tên.
- Nhiều nút xuất / phụ: `uiMoreMenu(items, label, { text: 'Xuất báo cáo', icon })`. Phần dài, ít dùng: `<details>` gập sẵn.
- Hộp thoại có ô nhập: `uiPanelDialog` / `uiDialog`; đóng khi còn sửa dở phải hỏi (`uiMayCloseDialog`, `uiTrackDirty`).
- Số vi-VN qua `uiNumber`, `uiMoney`, `uiDate`; NBSP trước đơn vị. Chữ tiếng Việt ngắn, thuật ngữ gốc kèm nghĩa bằng `uiInfo`.
- Mọi chuỗi dữ liệu qua `esc()`. Gọi API chỉ qua `api.<nhóm>.<hàm>`; thêm route thì chạy `python backend/scripts/gen_api_client.py`, có `summary=` tiếng Việt, quyền rõ ràng, test.
- Bộ lọc ở điện thoại: giữ ô tìm, bọc phần còn lại (lọc phụ, xuất, làm mới) bằng `uiPhoneFold(html, { active: <số bộ lọc đang bật> })`; máy tính nhận nguyên HTML.
- Hàng loạt: `const r = await uiRunMany(items, run, { verb: 'Đã nhận', noun: 'việc', name: it => it.title, progress })`; giữ chọn đúng `r.failed`, vẽ lại rồi `uiToast(r.text)`. Xác nhận nêu số mục trước khi chạy.
- Đã có sẵn ở nền, đừng làm lại: số việc trên tab trang, nút "Bỏ thay đổi" + báo đã lưu ở `[data-guard]`, Enter vào chi tiết, Esc đóng từng lớp, toast tắt khi đổi trang. Không sửa `ui.js`, `app.js`, `routes.js`, `index.html`, `tokens/base/components/shell/marks.css`; cần đổi ở đó thì ghi vào báo cáo.
- CSS chỉ đặt giữa `/* UI10-n */` và `/* end UI10-n */` của phần mình trong `frontend/css/modules.css`, chỉ dùng token. Không vạch màu một cạnh, không thẻ lồng thẻ.
## Kiểm trước khi báo xong
- Python: `/tmp/venv/bin/python` (đủ thư viện). Demo riêng: `/tmp/ui/serve.sh <PORT> <thư mục worktree>` (chép DB mẫu mới, dừng bản cũ cùng cổng). Trình duyệt: `NODE_PATH=$(npm root -g) node script.js` với `const {open}=require('/tmp/ui/lib.js'); const {page,go,shot,errors,browser}=await open(PORT,{width:1440|390})`. Script và ảnh để ở `/tmp/ui/work/<ID>/`, không để trong repo.
- Tự thử TỪNG điểm trong brief trên trình duyệt ở 1440 và 390 px, xem ảnh bằng Read, sửa chỗ còn xấu.
- `node --check` file JS; `/tmp/venv/bin/python -m pytest -q -p no:warnings tests/test_frontend_*.py` + test liên quan; pyflakes file .py đã sửa; `ICO_URL=http://localhost:PORT ICO_PASS=$(cat /tmp/ui/pass) NODE_PATH=$(npm root -g) node .claude/skills/web-layout/scripts/ui_audit.js --theme light --widths 1440,390 --pages <các trang của phần>`.
- Không chạy toàn bộ pytest (Opus chạy). Không commit, không sửa `.vibe/`, `CLAUDE.md`.
- Báo cáo ≤ 400 từ: từng điểm của brief = xong / không làm (lý do), file đã sửa, output lệnh kiểm, ảnh đã xem.
