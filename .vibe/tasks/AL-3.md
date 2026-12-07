# AL-3: Smoke baseline các lời gọi API

## Mục tiêu
Tạo script Playwright để ghi lại mọi request `/api` mà app gửi khi mở từng trang ở chế độ demo. Chụp **baseline** trước khi chuyển sang thư viện API. Sau khi chuyển (AL-6), chạy lại và so sánh.

## Bối cảnh cần biết
- Kế hoạch: `.vibe/PLAN-api-library.md`.
- Challenge liên quan: `.vibe/CHALLENGES-api-library.md`, mục C-03. Smoke so **tập** `(method, path, query đã sắp)`, không chỉ đếm số request lỗi.
- Quy tắc CLAUDE.md: không in mật khẩu demo; script là công cụ dev, không phải code app.
- Skill nên dùng: `web-layout` (script `scripts/run_demo.sh` khởi động demo ở port 8765).

## Phạm vi
- Được tạo / sửa:
  - `.claude/skills/web-layout/scripts/api_smoke.js` (file mới);
  - một dòng mô tả trong `.claude/skills/web-layout/SKILL.md` (mục scripts).
- KHÔNG được sửa: mọi file trong `backend/app/` và `frontend/`.

## Yêu cầu chi tiết
1. Cách gọi: `node api_smoke.js <url> <passFile> <out.json> [width]`.
   - Đăng nhập admin bằng `#loginUsername` / `#loginPassword` / `#btnLogin`.
   - Mật khẩu đọc từ `passFile`. Không in mật khẩu ra màn hình.
2. Danh sách trang lấy từ `frontend/js/routes.js`, đọc lúc chạy (không chép tay):
   - mọi trang trong `MENU`;
   - mọi tab con của `VIEWS`.

   Mở từng hash route, chờ network idle (tối đa khoảng 4 giây / trang) rồi ghi lại:
   - mọi request có path bắt đầu `/api/`: method, path, query string đã sắp theo khoá;
   - mã trạng thái của từng request;
   - `pageerror` / `console.error`.
3. Gom kết quả thành JSON:
   ```
   {
     pages: { "<hash>": { requests: [[method, path, sortedQuery, status]...], errors: [...] } },
     set: [ ...duy nhất "METHOD path?sortedQuery" ]
   }
   ```
   Trong `set`, thay các đoạn path giống id / mã (số, `OPX-…`, `HD-…`, `HSCT-…`, uuid) bằng `{id}`, để hai lần chạy so được với nhau.
4. Lượt owner, tuỳ chọn:
   - Nếu tạo được tài khoản cục bộ có `access_scope="owner"` qua API admin có sẵn (đọc `backend/app/routers/users_admin.py`) thì đăng nhập tài khoản đó, mở `#/owner` và ghi vào khoá `owner`.
   - Nếu không tạo được bằng API có sẵn: bỏ qua và ghi lý do vào báo cáo.
5. Thêm chế độ so sánh: `node api_smoke.js --diff a.json b.json`. In ra:
   - các mục chỉ có ở `a` hoặc chỉ có ở `b`;
   - các trang có lỗi JS mới;
   - các request trạng thái ≥ 400 mới.
6. Chạy baseline:
   - Khởi động demo: `S=/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad; (ICO_PASS=$(cat $S/demo_pass) bash .claude/skills/web-layout/scripts/run_demo.sh > $S/demo.log 2>&1 &)`. Có thể demo đã chạy sẵn ở 8765: kiểm bằng curl trước.
   - Chạy hai lần liên tiếp ra `$S/api-baseline.json` và `$S/api-baseline2.json`.
   - Chạy `--diff` giữa hai file để đo độ nhiễu, tức các request khác nhau giữa hai lần chạy không có thay đổi code. Nếu nhiễu lớn, chuẩn hoá thêm (bỏ tham số thời gian như `_`, `t`, `ts`).

## Tiêu chí hoàn thành
- [ ] `node --check .claude/skills/web-layout/scripts/api_smoke.js` pass.
- [ ] `$S/api-baseline.json` tồn tại.
- [ ] Báo cáo gồm:
  - số trang đã mở;
  - số mục trong `set`;
  - số request lỗi theo mã trạng thái;
  - số lỗi JS theo trang;
  - kết quả `--diff` giữa hai lần chạy (độ nhiễu);
  - lượt owner có chạy hay không.
- [ ] Không sửa file nào ngoài phạm vi.

## Ghi chú / bẫy đã biết
- Playwright có sẵn (`require('playwright')`), không cài lại.
- Một số trang dùng `uiRequire` nạp JS chậm: chờ network idle, không chờ selector cố định.
- Hộp thoại mở tự động (nếu có) thì đóng bằng Escape trước khi sang trang khác.
