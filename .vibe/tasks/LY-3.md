# LY-3: Thẻ VM một trang (D3 + D4)

## Mục tiêu
Thẻ VM (`#/entity?type=vm…`) còn một trang, không tab: hàng tên → **Cần xử lý** → **Thông tin** → **Các phần khác**. Mỗi dữ kiện và mỗi mảng đúng một chỗ. Hình đã được chủ sản phẩm chọn: phương án A ở `/mnt/project-files/critique/phuong-an-35/2-the-vm.png` (đọc hình trước khi làm).

## Bối cảnh cần biết
- Quyết định D3, D4 trong `.vibe/PLAN.md`; góp ý F2–F8, F14, F15 trong `.vibe/CHALLENGES.md`.
- Quy tắc CLAUDE.md: 5 (chữ tiếng Việt, code / comment tiếng Anh), 6 (MASTER; mức chỉ 4 chữ qua `uiPill` / `uiLevelPill`, nhãn trung tính `uiTag`), 7 (escape), 9 (VM có IP), 12 (không chép code, không code chết; CSS thêm cuối `modules.css`), 13 (gọi API qua `api.*`).
- Skill nên dùng: `web-layout`.

## Phạm vi
- Được sửa: `frontend/js/views/entity.js`, `frontend/css/modules.css` (cuối file, và xoá luật không còn dùng), `backend/tests/` nếu có test tĩnh cần đổi.
- KHÔNG sửa: `home.js`, `app.js`, `routes.js`, `marks.css`, backend app, tài liệu. KHÔNG đổi thẻ host / cluster / máy chủ / datastore / CI ngoài mục D4 (vẫn 4 tab).
- Không commit.

## Yêu cầu chi tiết
1. **Hàng tên (mọi loại thẻ, D4)**: bỏ `<nav class="en-crumbs">` (đường dẫn lặp với thanh trên). Thay bằng một nút mũi tên quay lại `data-en-back` (icon, `aria-label="Quay lại <from.label>"`, vẫn `history.back()` như cũ) trong hàng đầu thẻ, có ở mọi bề rộng, vùng bấm ≥ 44 px ở điện thoại.
   - Thẻ VM: hàng = nút quay lại + `h2` tên VM + pill mức chung + `uiPower`; dưới là một câu ("2 phần cần xử lý: Sophos, Agent tiêu chuẩn." / "Không có phần nào cần xử lý."). Thẻ VM không dùng `uiVerdict` nữa.
   - Thẻ khác: nút quay lại đứng trên khối kết luận như hiện nay, chỉ bỏ phần chữ đường dẫn. `enTabs` và `enVerdictAdd` đang bám `.en-crumbs`: đổi sang phần tử mới.
2. **Mảng** (thứ tự cố định khi cùng mức): `events` Sự kiện & thay đổi · `backup` Backup · `agents` Agent tiêu chuẩn · `sophos` Sophos · `contention` Nghẽn tài nguyên · `zabbix` Giám sát Zabbix · `config` Cấu hình & tuân thủ · `itsm` Yêu cầu ServiceDesk · `impact` Tác động & liên kết.
   Thêm `key` vào các phần của `enVmParts` / `enSyncParts`; mức mảng = nặng nhất các phần cùng key. Không tính mức mới.

   | Mảng | Mức lấy từ | Câu khi AN TOÀN | Câu khi xấu | Không áp dụng / chưa có dữ liệu | Nút chính |
   |---|---|---|---|---|---|
   | events | `enEventsPart` | "Không có sự kiện đang mở" | "N sự kiện đang mở, nặng nhất: <tiêu đề>" | đang đọc: "Đang đọc…"; lỗi: "Chưa tải được" + nút Thử lại | — |
   | backup | part backup (coverage / client) | "Thành công <giờ> · RPO <n> giờ · <policy đầu>" | text của part (bỏ tiền tố "Backup…:") + lần thành công gần nhất | `d.backup === null` (tính năng tắt): không có mảng; không khớp client: "Chưa khớp client backup nào" với mức của coverage | Điểm khôi phục & giả định (khi có client), không thì Độ phủ backup VM |
   | agents | part agent | "Đủ N agent" | "Thiếu: … · Mất liên lạc: …" | `cells` không có: note của `d.agents` với `uiTag('không áp dụng')`; `d.agents` không có: không có mảng | link tới trang Agent tiêu chuẩn (`ops-conform`, lọc theo tên VM nếu trang có tham số, kiểm trong agents.js) |
   | sophos | `epLevel` | "Endpoint khoẻ, liên lạc <giờ>" | sức khoẻ (`EP_HEALTH`) + "chống gỡ agent tắt" nếu có | không có `d.ci.sophos`: không có mảng (thiếu agent đã nằm ở `agents`) | Bảo vệ endpoint |
   | contention | `d.contention.level` | "CPU ready x % · co-stop x % · độ trễ disk x ms" | `reasons` nối bằng "; " | `d.contention` null: "Chưa có số đo" với `uiTag('chưa có dữ liệu')` | Nghẽn tài nguyên |
   | zabbix | part zabbix | "Đang giám sát" + RAM nếu có | interface lỗi / phân vùng đầy | có host nhưng tắt giám sát: `uiTag('không bật')` "Có host, đang tắt giám sát"; `d.zabbix` null: "Chưa thấy host khớp" chỉ khi API có trả khoá zabbix, không thì không có mảng (đọc backend `services/entities.py` để biết null nghĩa là gì) | — |
   | config | part phát hiện + `cfgFindings` | "Không có phát hiện" | "N phát hiện tuân thủ · M cấu hình chưa đạt" | — | Lệch cấu hình (khi có cfgFindings) |
   | itsm | không có mức | — | — | hiện khi có `d.itsm` hoặc `d.provision`: `uiTag('N yêu cầu')` + yêu cầu mới nhất | Nhu cầu hạ tầng |
   | impact | không có mức | — | — | `enImpactText` ngắn; không có `d.ci`: "VM chưa có trong sổ CI" với `uiTag('chưa có dữ liệu')` | — |

   Mảng agents và Sophos: cột Sophos trong bảng agent chỉ nói "đã cài và liên lạc", giữ như hiện tại trong phần chi tiết của `agents`.
3. **Phân chỗ**: mảng có mức xấu hơn `ok` → *Cần xử lý*, xếp mức nặng trước; còn lại → *Các phần khác*. `events` chỉ lên *Cần xử lý* khi mức của nó nặng hơn MỌI mảng khác; ngược lại ở *Các phần khác* với pill mức của nó. Không có mảng nào cần xử lý thì không vẽ khối đó.
4. **Mức chung**: nặng nhất của mọi mảng có mức (kể cả events). Khi events còn đang đọc hoặc lỗi mà phần còn lại đều AN TOÀN: hiện `uiTag('đang đọc sự kiện')` / `uiTag('chưa đủ dữ liệu')`, không hiện AN TOÀN. VM không có `d.ci`: không có timeline, mức chung theo các mảng còn lại và câu ghi rõ "chưa có trong sổ CI nên chưa có sự kiện".
5. **Một hàng mảng**: `div.en-area` gồm pill / tag, tên (`h3`), câu, nút chính, nút "Chi tiết" (`<button aria-expanded aria-controls>` có chevron). KHÔNG dùng `<details>/<summary>`. Vùng chi tiết = kết quả các hàm panel hiện có (`backup` trong `entityVmHtml`, `epVmHtml`, `zbxVmHtml`, `enContentionHtml`, `enConfigHtml`, `enFindings`, `enItsmHtml`, `enProvisionHtml`, `enCiHtml`, timeline + thay đổi). Tiêu đề panel trùng tên mảng thì ẩn bằng CSS theo ngữ cảnh (`.en-area-body …`); mảng gồm hai panel khác tên thì giữ tiêu đề. Nút đã đưa ra hàng thì không lặp trong vùng mở (ẩn hoặc bỏ ở chỗ dựng riêng cho VM). Agents: vùng mở là danh sách agent với pill như `vmQuickHtml` đang vẽ.
   Điện thoại (≤ 640 px): pill + tên một dòng, câu dòng dưới, hai nút dòng cuối; không cuộn ngang ở 390.
6. **Thông tin**: lưới dữ kiện, mỗi nhãn một lần. Đủ danh sách: IP (mọi IP), Hostname, Hệ điều hành (+ tag "ghi đè"), vCPU · RAM, Disk cấp / dùng, vCenter · cluster, Host, Máy chủ vật lý (+ model + pill mức), Datastore (+ "datastore chính" (+n)), Volume › mảng, VMware Tools, Không hoạt động (ngày) (chỉ khi có), Tắt (ngày) (chỉ khi VM tắt), Hệ thống (+ mã), Owner, Owner dự phòng, Support, Dự án · phòng ban, Mức quan trọng, Gán bởi. VM chưa gán hệ thống: "Chưa gán hệ thống" + nút *Gán hệ thống* (khi `d.canAssignSystem`). Thanh nút của khối: Xu hướng & biến động, Hệ điều hành, Đổi hệ thống, Mở hệ thống.
   Tách phần dựng dòng của `vmQuickHtml` (định danh, chạy ở đâu, trách nhiệm, bảo vệ) thành hàm trả `[nhãn, html][]`, khung Ctrl K và khối này dùng chung (Ctrl K trông như cũ). `enOwnerRows`: nhãn deputy "Backup" → "Owner dự phòng".
7. **Tới muộn**: khi timeline về, chỉ thay hàng `events` (và dời chỗ theo mục 3), cập nhật pill mức chung + câu; mảng đang mở vẫn mở, focus không mất. `enTimeline` hiện dùng chung mọi thẻ: giữ hành vi của thẻ khác. Biểu đồ timeline (`uiTimelineDraw`) tự chờ khung có kích thước.
8. **Trạng thái mở**: `?tab=events|config|inventory` cũ mở sẵn `events` / `config` / `impact` và cuộn tới. Vẽ lại thẻ (gán hệ thống, đối soát → `renderEntityView()`) giữ các mảng đang mở (lưu tập key trên `mount.dataset` hoặc biến, chỉ khi cùng VM). Đồ thị tác động: đổi theme chỉ vẽ lại khi `box.offsetParent`.
9. Xoá code / CSS không còn dùng sau thay đổi (`en-crumbs`, `en-back-t`, panel "Thông tin VM", `enSystemHtml` nếu hết nơi gọi…). Câu "(tab Sự kiện)" ở `enEventsPart` giữ cho thẻ khác, thẻ VM không có.

## Tiêu chí hoàn thành (phải chạy được)
- [ ] Demo đang chạy http://localhost:8769 (phục vụ thẳng thư mục repo, tải lại là thấy; admin / `critique-demo-2026`, KHÔNG tắt nó). Script Playwright trong scratchpad của bạn, `require('playwright')` có sẵn, `timezoneId:'Asia/Ho_Chi_Minh'`, chờ ~4 giây sau đăng nhập rồi đặt `location.hash`, chạy các ca song song cho xong trong khoảng 1 phút:
  - `vc1-prod-cluster-a-vm-001` (vc=vc1): mỗi nhãn `dt` trong *Thông tin* một lần; mỗi key mảng đúng một `.en-area`; mức chung = nặng nhất; mở / đóng mọi mảng bằng bàn phím; `?tab=events` mở mảng Sự kiện; nút quay lại có ở 1440, 1024, 390.
  - một VM tắt, một VM có hệ thống (vc1-dr-cluster-vm-001), một VM không khớp client backup, một VM có yêu cầu ServiceDesk nếu demo có.
  - giả lập bằng `page.route`: timeline trả 500 (mức chung không AN TOÀN, có Thử lại và chạy được); API thẻ VM trả `ci: null`.
  - thẻ host, cluster, máy chủ, datastore: còn tab như cũ, `?tab=events` và ← → chạy, không lỗi console.
  - 390 px: `document.documentElement.scrollWidth <= 390`.
- [ ] `cd backend && /tmp/v/bin/python -m pytest -q -p no:warnings tests/test_frontend_links.py tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_home.py` pass
- [ ] Chụp ảnh thẻ VM 1440 và 390 vào `/tmp/claude-0/-home-user/56948a7a-f8e1-56e7-b860-7791c9c54cb9/scratchpad/m/ly3-*.png` và tự xem so với hình phương án A.
- [ ] Hook Impeccable báo lỗi thật thì sửa, không tắt hook.

## Báo cáo
Danh sách file, bảng kiểm "dữ kiện / nút hiện có → chỗ mới", output test và script, điểm chưa làm.
