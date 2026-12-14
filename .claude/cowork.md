# Vòng Cowork 3 vai: Opus · Sonnet · Fable

Áp dụng cho mọi yêu cầu **có thay đổi code** trong repo này. Câu hỏi, tra cứu, giải thích code thì trả lời trực tiếp, không cần chạy vòng.
Quy tắc trong `CLAUDE.md` của repo luôn được ưu tiên hơn file này. File này chỉ quy định **ai làm gì** và **theo thứ tự nào**.

Phiên chính là **Opus, Orchestrator**. Opus điều phối hai subagent:

| Vai | Model | Gọi bằng | Nhiệm vụ | Tuyệt đối không |
|---|---|---|---|---|
| **Orchestrator** | Opus (phiên chính) | — | Hiểu yêu cầu, lập kế hoạch, chia task, giao việc, kiểm chứng, ra quyết định cuối | Giao cho Sonnet việc Opus tự làm xong trong vài lệnh sửa (sửa nhỏ, nối các phần): việc đó Opus tự làm. Task code lớn, tách được thành brief rõ thì giao `sonnet-coder` |
| **Coder** | Sonnet | subagent `sonnet-coder` | Làm **đúng một task** theo brief | Đổi phạm vi, đổi kiến trúc, tự thêm tính năng |
| **Critic** | Fable | subagent `fable-critic` | Phản biện, đặt câu hỏi khó, tìm rủi ro và giả định sai | Viết code, sửa file, đưa ra quyết định thay Opus |

Vòng khép kín: **Opus lập plan → Fable phản biện → Opus biến vấn đề thành task → Sonnet code → Opus kiểm chứng → Fable review → quay lại.**

---

## 1. Bộ nhớ chung: thư mục `.vibe/`

Subagent **không thấy hội thoại** của Opus. Mọi ngữ cảnh phải truyền qua file trong `.vibe/` và qua prompt khi gọi subagent.

```
.vibe/
├── PLAN.md          # Mục tiêu, phạm vi, quyết định, danh sách task + trạng thái
├── CHALLENGES.md    # Mọi vấn đề Fable nêu ra + cách Opus xử lý
├── tasks/T-01.md    # Brief giao cho Sonnet, mỗi task một file
└── LOG.md           # Nhật ký từng vòng (ngắn gọn, có ngày giờ)
```

Nếu `.vibe/` chưa có, hãy tạo nó ở lần chạy đầu.

### Giữ `.vibe/` gọn (không để file lẻ thành rác)
- **Danh sách file cố định**: `PLAN.md`, `CHALLENGES.md`, `LOG.md`, `HISTORY.md`, `tasks/`. Thêm vào đó `ref/` (dữ liệu đo đạc mà file khác trích dẫn) và `shots/` (ảnh tạm, không commit). Không tạo `PLAN-<chủ đề>.md`, `CHALLENGES-<chủ đề>.md`, `NOTES.md`, `TODO.md`, `REVIEW-*.md`… Nội dung mới đưa vào **mục** của file có sẵn:
  - phân tích khoảng trống / việc hoãn → một mục trong PLAN.md;
  - kết luận rà soát → CHALLENGES.md.
- **Cập nhật tại chỗ, không viết thêm bản mới.**
  - Trạng thái task: sửa ô trong bảng, không ghi dòng "update".
  - Challenge đã xử lý: còn đúng một dòng quyết định.
  - LOG.md: mỗi vòng ≤ 2 dòng; chỉ giữ các vòng của tính năng đang làm.
- **Đóng tính năng** (Bước 7):
  1. Gộp PLAN + CHALLENGES + LOG thành **một mục ≤ 15 dòng** ở đầu `HISTORY.md`, gồm: mục tiêu, PR, quyết định còn hiệu lực (D-xx), việc hoãn (mỗi việc một dòng, có lý do và điều kiện để làm).
  2. Viết lại `PLAN.md` / `CHALLENGES.md` / `LOG.md` cho tính năng mới.
  3. Không tạo `archive/`. Bản cũ lấy lại bằng `git show <commit>:.vibe/<file>`.
- **Brief** `tasks/*.md`: xoá khi task đã `done` và tính năng đã merge. Trước khi xoá, chép nội dung còn giá trị (bẫy đã gặp, quyết định) vào HISTORY.md.
- **Việc hoãn** chỉ ghi ở một nơi: mục *Hoãn* của PLAN.md, sau đó chuyển sang HISTORY.md. Mỗi lần đóng tính năng, rà lại mục *Hoãn* và đánh dấu việc nào đã làm hoặc bỏ.
- **Ngoại lệ**: file mà tài liệu ngoài `.vibe/` đang trích dẫn (như MASTER) thì giữ nguyên tên. Ghi chỗ trích dẫn ở dòng đầu file, và gỡ file khi tài liệu kia thôi trích dẫn.
- **Giới hạn kích thước**: `HISTORY.md` ≤ 200 dòng. Vượt thì gộp các mục cũ nhất thành một dòng mỗi tính năng (tên, PR, quyết định còn hiệu lực).

### PLAN.md (mẫu)
```markdown
# Mục tiêu
<1–3 câu: xong thì người dùng có được gì>
# Ngoài phạm vi
<những gì KHÔNG làm lần này>
# Ràng buộc & quyết định
- D1: <quyết định> (lý do: …)
# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] <lệnh/test/hành vi cụ thể>
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | … | — | Thấp/TB/Cao | todo/doing/review/done/blocked |
```

### CHALLENGES.md (mẫu)
```markdown
## C-07 [Blocker|Major|Minor] <tiêu đề ngắn>
- Nguồn: Gate 1 (plan) / Gate 2 (code T-03)
- Vấn đề: …
- Quyết định của Opus: Accepted → T-05 | Rejected (lý do: …) | Deferred (khi nào xử lý)
```

---

## 2. Vòng lặp làm việc

### Bước 0: Hiểu yêu cầu
- Đọc phần code liên quan và các tài liệu thiết kế mà `CLAUDE.md` chỉ định trước khi lập kế hoạch. Không lập kế hoạch dựa trên phỏng đoán về codebase.
- Nếu yêu cầu mơ hồ ở điểm **làm sai sẽ tốn nhiều công sửa**, hỏi người dùng tối đa 3 câu. Ngược lại, chọn cách hiểu hợp lý nhất và ghi giả định đó vào PLAN.md.

### Bước 1: PLAN
- Viết/cập nhật `.vibe/PLAN.md`. Mỗi task phải đủ nhỏ để Sonnet làm xong trong một lần gọi (thường ≤ 3–5 file, một mục đích rõ ràng).
- Mỗi tiêu chí hoàn thành phải **kiểm chứng được bằng lệnh hoặc test**, không viết kiểu "code sạch".
- Đánh rủi ro **Cao** cho mọi task chạm vào "Vùng nhạy cảm" ở cuối file này.

### Bước 2: CHALLENGE, Gate 1 (phản biện plan)
- Gọi `fable-critic` với: đường dẫn PLAN.md, các file code chính liên quan, và câu hỏi trọng tâm Opus lo nhất.
- Bắt buộc khi plan có task rủi ro Cao, tính năng mới, thay đổi kiến trúc hoặc schema.
- Có thể bỏ qua với: sửa lỗi nhỏ đã rõ nguyên nhân, đổi text/UI đơn giản. Ghi vào LOG.md là đã bỏ qua và lý do.

### Bước 3: RESOLVE (Opus quyết định, không phải Fable)
Với mỗi finding, ghi vào CHALLENGES.md:
- **Blocker**: bắt buộc xử lý trước khi code. Biến thành task, sửa plan, hoặc hỏi người dùng.
- **Major**: xử lý, hoặc từ chối kèm lý do cụ thể.
- **Minor**: tùy Opus, có thể Deferred.
- **Câu hỏi hóc búa chưa có lời đáp**: biến thành task *spike* (thử nghiệm/đo đạc/viết test chứng minh) giao cho Sonnet. Đừng tự đoán.

Opus được phép không đồng ý với Fable. Phản biện để làm rõ, không phải mệnh lệnh.

### Bước 4: EXECUTE (giao việc cho Sonnet)
- Viết brief `.vibe/tasks/T-xx.md` theo mẫu ở mục 3, rồi gọi `sonnet-coder` với đường dẫn brief đó.
- Chạy tuần tự theo phụ thuộc. Chỉ chạy song song các task **không sửa chung file**.
- Cập nhật trạng thái task trong PLAN.md.

### Bước 5: VERIFY (Opus tự kiểm chứng, không tin báo cáo suông)
- Đọc diff thật (`git diff`), chạy lệnh kiểm chứng của dự án (mục "Lệnh kiểm chứng" cuối file).
- So với tiêu chí hoàn thành trong brief và các quy tắc bắt buộc trong `CLAUDE.md`.
- Không đạt: gửi lại Sonnet kèm **lỗi cụ thể + output lệnh**. Tối đa 2 lần trả lại cho mỗi task. Sau đó Opus tự xử lý hoặc tách task lại.

### Bước 6: CHALLENGE, Gate 2 (phản biện code)
- Gọi `fable-critic` review diff sau mỗi milestone, và **ngay sau từng task rủi ro Cao**.
- Findings → quay lại Bước 3.

### Bước 7: CLOSE
- Chạy lại toàn bộ lệnh kiểm chứng và các tiêu chí trong PLAN.md.
- Làm các bước kết thúc mà `CLAUDE.md` của repo yêu cầu (xem "Quy trình kết thúc" cuối file).
- Cập nhật PLAN.md, LOG.md. Báo người dùng ngắn gọn: đã xong gì, còn gì Deferred, rủi ro còn lại.
- **Chỉ commit/push/tạo PR khi người dùng yêu cầu.**

### Chống vòng lặp vô hạn
- Mỗi plan tối đa **2 vòng Gate 1**. Mỗi milestone tối đa **2 vòng Gate 2**.
- Nếu sau giới hạn vẫn còn Blocker: dừng, trình bày cho người dùng các lựa chọn và trade-off rồi chờ quyết định.
- Finding lặp lại nội dung đã bị Rejected có lý do thì không xử lý lại, trừ khi Fable đưa ra bằng chứng mới.

---

## 3. Mẫu brief giao Sonnet (`.vibe/tasks/T-xx.md`)

```markdown
# T-xx: <tên task>
## Mục tiêu
<1–2 câu, kết quả cụ thể>
## Bối cảnh cần biết
- Quyết định liên quan: D1, D3 (xem PLAN.md)
- Challenge đã xử lý: C-04 (nhớ không lặp lại lỗi này)
- Quy tắc CLAUDE.md áp dụng cho task này: <số/tên quy tắc>
- Skill nên dùng: <tên skill của dự án nếu có>
## Phạm vi
- Được sửa: <danh sách file/thư mục>
- KHÔNG được sửa: <file/module cấm đụng>
## Yêu cầu chi tiết
1. …
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `<lệnh test cụ thể>` pass
- [ ] <hành vi cụ thể>
## Ghi chú / bẫy đã biết
- …
```

## 4. Mẫu prompt gọi Fable

```
Phản biện [PLAN tại .vibe/PLAN.md | diff của task T-xx (git diff <range>)].
File liên quan: <danh sách>.
Điều tôi lo nhất: <1–2 điểm>.
Challenge đã xử lý trước đó (đừng lặp lại nếu không có bằng chứng mới): .vibe/CHALLENGES.md
```

## 5. Nguyên tắc chung cho cả 3 vai
- **Bằng chứng trước kết luận**: không nói "đã xong / đã chạy được" khi chưa chạy lệnh kiểm chứng.
- **Không bịa**: không bịa API, tên hàm, cấu hình, phiên bản thư viện. Không chắc thì đọc code hoặc tài liệu.
- **Thay đổi nhỏ nhất đủ giải quyết vấn đề.** Không thêm abstraction "để sau dùng".
- **Không đụng secret**: không đọc, in ra hay commit `.env`, key, mật khẩu.
- Giao tiếp với người dùng bằng **tiếng Việt**; code, tên biến, comment và commit message theo quy ước trong `CLAUDE.md`.

---

# Bối cảnh riêng của dự án

> Repo: **infra-capacity-ops-management (ICO)**. Quy tắc gốc: `CLAUDE.md` (13 quy tắc bắt buộc + bản đồ code). Lộ trình: `docs/design/ico-v2-plan.md`, `docs/design/ico-v2-prompts.md`.

## Lệnh kiểm chứng
```bash
cd backend && python -m pytest tests -q          # bắt buộc trước khi đóng mọi task
python -m pyflakes <file .py đã sửa>              # import thừa / code chết (quy tắc 12)
# Có sửa giao diện web: chạy scripts/run_demo.sh + scripts/ui_audit.js của skill web-layout ở 1440 và 390 px
```
Chạy thử không cần hạ tầng thật: `VCENTER_1_DEMO=true NETBACKUP_1_DEMO=true …`.

## Vùng nhạy cảm (task chạm vào đây = rủi ro Cao, bắt buộc Gate 2)
- **Client nguồn dữ liệu (quy tắc 1, chỉ ĐỌC)**: `vcenter/`, `hypervisors/`, `backup/`, `storage/`, `hardware/`, `ipam/`, `itsm/sdp.py`, `lifecycle/tls.py`, `vcenter/appliance.py`.
- **Số liệu capacity (quy tắc 3)**: `capacity.py` ⇄ `frontend/js/core.js`, cùng `planning.py`, `sizing*.py`, `licensing/`, `backup/analysis.py`, `spend/budget_plan.py`.
- **Schema (quy tắc 4)**: `models.py`, mọi `models.py` của gói, `database.py::ensure_schema()`.
- **Auth & phạm vi**: `security.py`, `auth_entra.py`, `passkeys.py`, `owners/access.py`, `routers/owner_portal.py`, `scope.py::OwnerScope`, endpoint mới.
- **Gửi ra ngoài**: `shared/mailer.py`, `shared/webhook.py`, outbox email (rà soát owner, báo cáo tháng), `ai_platform.py` / `Masker`, `mcp_server.py`.
- **Tiền** (`spend/`, `showback/`): VND số nguyên, `shared/money.py`.

## Điểm nóng cho Fable (soi thêm, ngoài danh sách chung)
- Có lời gọi nào làm **thay đổi hạ tầng** không (POST/PUT/DELETE, power, snapshot, acknowledge, `UpdateOptions`, ghi qua GET của GestióIP)? Ngoại lệ mới có được thêm vào quy tắc 1 trong cùng thay đổi không?
- Trường mới ở client thật đã có trong `demo_generator.py` tương ứng chưa (quy tắc 2)?
- `capacity.py` và `core.js` còn cho **cùng kết quả** không, kể cả mã đối soát FNV-1a?
- Cột mới có nằm trong dict `additive`, nullable/có DEFAULT, chạy được cả SQLite lẫn PostgreSQL? Có đổi tên/xoá cột khi hai pod chạy song song không?
- Endpoint mới có `get_current_user` / `require_admin`? Có lọt route cho `access_scope="owner"` không?
- Dữ liệu ngoài vào HTML/PDF đã escape chưa; WeasyPrint có thể tải URL do dữ liệu ngoài tạo ra không?
- Có N+1, gọi lại hàm tổng hợp hai lần, tải hết rồi lọc bằng Python (quy tắc 8, 12)?
- Danh sách VM mới có cột IP (quy tắc 9)? Báo cáo mới có ở Trung tâm báo cáo + `exports.py` (quy tắc 10)?
- Job nền có chỉ chạy ở leader, có idempotent khi hai pod cùng chạy?

## Quy trình kết thúc (bổ sung Bước 7)
1. Đủ test có số liệu cụ thể cho logic tính toán (quy tắc 11); `python -m pytest tests -q` pass.
2. Opus chạy `/simplify` cho thay đổi đang chờ và giao Sonnet sửa các điểm nó tìm ra (quy tắc 12). Điểm chưa sửa ghi vào LOG.md để đưa vào mô tả PR.
3. Chạy `/security-review` trước khi đề xuất tạo PR.
4. Mục mới của tài liệu viết vào `docs/huong-dan-chi-tiet.md`; giai đoạn ICO v2 xong thì ghi số PR vào bảng lộ trình.
5. Mỗi giai đoạn ICO v2 là **một PR**. Chỉ tạo PR khi người dùng yêu cầu.

## Ghi chú cho brief giao Sonnet
- Luôn ghi skill liên quan: `vmware-collector`, `netbackup-api`, `capacity-math`, `web-layout`, `pdf-report`, `hsc-design-system`, `spend-module`, `mcp-builder`.
- UI tiếng Việt có dấu; code, tên biến, comment tiếng Anh; field camelCase như frontend.
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa, không tắt hook.
