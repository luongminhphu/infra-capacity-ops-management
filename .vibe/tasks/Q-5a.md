# Q-5a: Tách hàm xoá Opex / Capex khỏi router (dùng chung cho hoàn tác nhập)
## Mục tiêu
`service.delete_opex(db, item, user, request)` và hàm xoá dự án Capex (trong `spend/capex.py`) chứa guard + xoá bản ghi con, không commit; route xoá hiện có gọi lại chúng. Hành vi route GIỮ NGUYÊN, trừ: xoá dự án Capex còn vướng gói báo giá / dự án cải tạo / tờ trình → 409 có lý do thay vì IntegrityError 500.
## Bối cảnh cần biết
- PLAN.md D2 (task sau Q-5b sẽ gọi các hàm này cho hoàn tác nhập; khi đó lỗi guard sẽ thành "giữ lại + lý do"), CHALLENGES F3.
- Quy tắc CLAUDE.md 7, 12; skill `spend-module`.
- Route: `backend/app/routers/spend.py` (~368-393 xoá Opex), `backend/app/routers/spend_capex.py` (~341-360 xoá dự án). FK ở `backend/app/spend/models.py`: `proposal_opex` (RESTRICT), `quote_requests.opex_id / capex_project_id` (RESTRICT), `renovation_projects.capex_project_id` (RESTRICT), `proposals.capex_project_id`, `doc_links.opex_id / capex_project_id` (CASCADE). `importer.py:~547` đang import ngược từ router — sau task này đổi sang gọi service nếu chạm cùng chỗ (chỉ khi cần).
## Phạm vi
- Được sửa: `backend/app/spend/service.py`, `backend/app/spend/capex.py`, `backend/app/routers/spend.py`, `backend/app/routers/spend_capex.py`, test trong `backend/tests/`.
- KHÔNG sửa: `spend/models.py`, `database.py` (chưa thêm cột ở task này), `spend/payments.py`, `spend/fiscal.py`, `spend/execution.py`, `spend/report.py`, `spend/budget_plan.py`, `routers/spend_contracts.py`, frontend.
## Yêu cầu chi tiết
1. Đọc 2 route xoá; chuyển guard (trạng thái, quyền theo dữ liệu, hợp đồng / đợt / file / tờ trình…) + thứ tự xoá con vào hàm service, ném `HTTPException` / `bad(...)` như cũ (không đổi mã + câu lỗi đang có). Quyền theo vai trò (`require_spend(...)`) giữ ở router.
2. Thêm guard cho dự án Capex: còn `QuoteRequest`, `RenovationProject`, `Proposal` trỏ tới → 409 tiếng Việt nêu loại vướng. Opex: còn `QuoteRequest` trỏ tới → 409 (nếu hiện chưa chặn). Liên kết hồ sơ chứng từ (`DocLink`, CASCADE): hàm nhận tham số `keep_doc_links: bool = False` — `True` thì 409 khi còn liên kết (đường hoàn tác dùng), `False` giữ hành vi CASCADE như cũ của route.
3. Test: route xoá Opex / Capex vẫn pass các test cũ; ca mới Capex có gói báo giá → 409 (không 500), có test với `PRAGMA foreign_keys=ON` như conftest.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest -q -k "spend"` pass
- [ ] `python -m pyflakes` file .py đã sửa
## Ghi chú
- Không commit. Không in biến môi trường hay bí mật.
