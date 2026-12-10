# K1a: spike — phân bố module (không sửa code app)
## Mục tiêu
Đề xuất ~25 module và cho thấy phân bố thật trước khi viết `modules.py` (CHALLENGES F1, F2, Q4).
## Bối cảnh
- Đọc `docs/design/ico-architecture-model.md` (ghi chú sửa đổi ở đầu + §1, §2.1), `.vibe/PLAN.md` D1–D2.
- Registry: `backend/app/api_catalog.py::GROUPS` (tag), `backend/app/exports.py` (EXPORTS / GROUP_LABELS), `inbox.SOURCE_LABELS`, `events.SOURCES`, `features.FEATURES`, `frontend/js/routes.js` (PAGES / MENU), bảng = mọi `__tablename__` trong `Base.metadata`, file phẳng `backend/app/*.py`, job = tên truyền cho `jobruns.timed` / `_timed`.
## Phạm vi
- Chỉ ghi: `.vibe/ref/module-spike.md` và script tạm trong `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/` (không commit). KHÔNG sửa gì trong backend/ hay frontend/.
## Yêu cầu
1. Đề xuất danh sách module (key tiếng Anh, nhãn tiếng Việt, miền theo MENU). Gom theo nghiệp vụ, không theo thư mục.
2. Gán: mỗi tag API, mỗi bảng (theo TIỀN TỐ tên bảng — ghi bảng tiền tố → module; bảng không khớp tiền tố nào liệt kê riêng), mỗi file phẳng (theo tiền tố tên file), mỗi export, nguồn Inbox, nguồn sự kiện, page, job → đúng 1 module.
3. Module nền tảng (`platform`: home, entities, export, reports, settings, admin, auth, ai_platform, observability…) phải ≤ 25 % số route (`app.routes` có `/api`) và ≤ 25 % số bảng. Vượt thì chia lại và ghi lý do.
4. Bảng kết quả trong module-spike.md: mỗi module một dòng — số tag / route / bảng / file / page / export / inbox / job; cuối file: các mục không gán được hoặc mơ hồ + đề xuất.
5. Ghi script dùng để đếm (đường dẫn trong /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad) và lệnh chạy, để kiểm lại được.
## Tiêu chí hoàn thành
- [ ] Mọi tag / bảng / page / export / inbox / sự kiện có module (hoặc nằm trong danh sách "mơ hồ" có lý do)
- [ ] platform ≤ 25 % route và bảng, có số cụ thể
## Bẫy
- 47 bảng ở `app/models.py`, 42 ở `spend/models.py` → đừng gán theo file model.
- Không in dữ liệu thật; chỉ tên cấu trúc.
