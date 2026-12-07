# BW-1: Backend, các bước của một dòng ngân sách và tham chiếu chéo

## Mục tiêu
Viết `backend/app/spend/workflow.py`: suy ra các bước (Wizard) và "bước tiếp" của mỗi dòng Opex / Capex từ dữ liệu sẵn có.
Không thêm cột trạng thái. Kèm khối `refs` (tham chiếu chéo).

Nối kết quả vào:
- API chi tiết Opex / Capex;
- API danh sách Opex / Capex, có lọc `step`;
- endpoint tổng hợp mới cho Tổng quan.

## Bối cảnh cần biết
- Đọc trước:
  - `.vibe/PLAN-budget-wizard.md`: D4, D5, D6, D7, D10 và mục "Sau Gate 1";
  - `.vibe/CHALLENGES-budget-wizard.md`: C-82, C-83, C-84, C-85 (bắt buộc làm đúng).
- BW-2 đã thêm hoặc đang thêm: `QuoteRequest.opex_id`, `Proposal.approved_at` / `approved_by` / `imported`. Đọc model hiện tại
  trước khi dùng.
- Quy tắc CLAUDE.md:
  - 8 / 12: số truy vấn cố định, không N+1, không gọi hàm tổng hợp hai lần; tái dùng `execution.py`.
  - 11: test có số cụ thể.
  - 5: nhãn tiếng Việt có dấu.
- Skill: `spend-module`.

## Phạm vi
- Được sửa:
  - `backend/app/spend/workflow.py` (mới)
  - `backend/app/spend/execution.py`: chỉ khi cần chia lô `IN`, giữ nguyên chữ ký hàm
  - `backend/app/routers/spend.py`: `_detail`, `list_opex`, thêm endpoint `GET /spend/workflow/summary`
  - `backend/app/routers/spend_capex.py`: `_detail`, `list_projects`
  - Test mới `backend/tests/test_spend_workflow.py`
- KHÔNG được sửa: frontend, models / schema, các endpoint ghi.

## Yêu cầu chi tiết

### 1. Hàm thuần `steps(kind, f) -> dict`
`kind` là `"opex"` hoặc `"capex"`. `f` là dict "facts" của một dòng (loader điền). Gợi ý các trường:
- `status`: trạng thái Opex / Capex
- `budget`
- `proposals`: danh sách trạng thái
- `quotes`: danh sách trạng thái
- `contracts`: danh sách `{id, code, status, versions, payments: [{seq, status, docsMissing}]}`, với `docsMissing` là
  số chứng từ thiếu
- `inheritedContract`: mã OPX / CPX hoặc None, theo C-83
- `daysLeft`: số ngày còn lại của Opex
- `reminderDays`: ngưỡng nhắc lớn nhất

Trả về:
```
{"steps": [{"key", "label", "state", "note"}], "current": key | None, "index": n (1-based, None nếu không có current),
 "total": N, "label": "<tên bước hiện tại hoặc nhãn tổng>",
 "next": {"label", "action", "code", "role"} | None, "note": str | None}
```
`state` ∈ `done | current | todo | optional | warn`.

**Các bước:**

| Loại | Thứ tự (khoá) |
|---|---|
| Opex | `info` Thông tin → `proposal` Tờ trình (tuỳ chọn) → `contract` Hợp đồng → `schedule` Đợt thanh toán → `payment` Thanh toán → `docs` Hồ sơ → `done` Hoàn tất |
| Capex | `info` → `quote` Báo giá (tuỳ chọn) → `proposal` (tuỳ chọn) → `approve` Duyệt dự án → `contract` → `schedule` → `payment` → `docs` → `done` |

**Luật** (C-82):
- `info`: luôn `done`.
- `proposal`:
  - `done` nếu có `approved`;
  - có `draft` / `submitted` thì `optional` với note "Đang trình";
  - còn lại `optional`. Không bao giờ là `current`.
- `quote`: `done` nếu có gói `selected` / `closed`; còn lại `optional`.
- `approve`: `done` nếu Capex `status in (approved, in_progress, closed)`.
- `contract`:
  - `done` nếu có ≥ 1 hợp đồng và mọi hợp đồng `signed`;
  - 0 hợp đồng mà `inheritedContract` có giá trị: bước này và `schedule` / `payment` / `docs` đều `optional`, note
    "Hợp đồng ở {mã}".
- `schedule`: `done` nếu hợp đồng ≥ 1, mọi hợp đồng có ≥ 1 đợt, tổng đợt > 0.
- `payment`: `done` nếu có ≥ 1 đợt và mọi đợt `paid`.
- `docs`:
  - chỉ xét khi `payment` đã `done`;
  - thiếu chứng từ ở ≥ 1 đợt paid thì `warn`, note "Thiếu chứng từ ở N đợt";
  - còn lại `done`;
  - `warn` vẫn tính là xong (D3).
- `done`: `done` khi mọi bước bắt buộc phía trước đã `done` hoặc `warn`.
- `current` = bước **bắt buộc** đầu tiên chưa xong. Bắt buộc gồm `approve`, `contract`, `schedule`, `payment`, `done`; `docs`
  không chặn. Các bước bắt buộc sau `current` là `todo`.
- Opex `stopped` / `renewed` và Capex `closed`:
  - không có `current`, `index = None`;
  - `label` = "Đã ngừng" / "Đã gia hạn" / "Đã đóng";
  - `next = None`;
  - các bước giữ trạng thái `done` / `optional` như tính; bước chưa xong thì đánh `todo`.
- Hoàn tất mà `scheduled < budget` và `budget > 0`: `note` "Lịch thanh toán mới phủ {pct}% ngân sách". `pct` làm tròn số
  nguyên; không chặn.

**`next`** (D6, C-82):

| Bước current | `next` |
|---|---|
| `approve` | `{"label": "Duyệt dự án", "action": "cpx-approve", "role": "approver"}` |
| `contract`, 0 hợp đồng | `{"label": "Tạo hợp đồng", "action": "ct-new", "role": "editor"}` |
| `contract`, có hợp đồng chưa ký | Lấy hợp đồng chưa signed có id nhỏ nhất: `final` → "Tải bản ký {code}" (role approver); `versions == 0` → "Mở hợp đồng {code}" (role editor); còn lại → "Chốt Final {code}" (role approver). Mọi trường hợp `action = "ct-goto"`, `code` = mã hợp đồng |
| `schedule` | Hợp đồng đầu tiên có 0 đợt: "Khai đợt thanh toán · {code}", `ct-goto`, editor |
| `payment` | Đợt chưa paid đầu tiên (theo hợp đồng id, rồi seq): `pending` → "Nộp hồ sơ đợt {seq} · {code}" (editor); `submitted` → "Ghi nhận thanh toán đợt {seq} · {code}" (approver). `action = "ct-goto"` |
| Hoàn tất, Opex `active`, `daysLeft <= reminderDays` | `{"label": "Gia hạn", "action": "renew", "role": "editor"}` |
| Khác | `None` |

### 2. Loader theo lô `for_lines(db, opex_ids=(), capex_ids=()) -> {("opex"|"capex", id): steps(...)}`
- Số truy vấn **cố định**, không tăng theo số dòng.
- Mệnh đề `IN` chia lô 5.000 id (helper nhỏ trong module).
- Cần đọc:
  - trạng thái, `renewed_from_id`, `capex_project_id`, `end_date` của dòng;
  - `execution.budgets` / `by_line` (dùng lại, không viết lại);
  - hợp đồng `(id, code, status, current_version_no, opex_id, capex_project_id)`;
  - đợt `(contract_id, seq, status)`;
  - thiếu chứng từ của đợt paid: đợt paid **có** liên kết `DocLink.payment_id` thì không thiếu. Không có liên kết: đếm
    `PaymentDocument` bắt buộc chưa done; đợt không có `PaymentDocument` bắt buộc nào thì cũng tính là thiếu (C-87);
  - tờ trình: Opex qua `ProposalOpex`, Capex qua `Proposal.capex_project_id`;
  - gói báo giá: Capex qua `QuoteRequest.capex_project_id`, Opex qua `QuoteRequest.opex_id`;
  - hợp đồng kế thừa (C-83): dòng Opex có 0 hợp đồng thì xét hợp đồng của `renewed_from_id` (một bậc) rồi của
    `capex_project_id`. Có thì `inheritedContract` = mã OPX / CPX đó.
- `daysLeft` tính bằng `fiscal.today_vn()`; `reminderDays` = `max(spend_settings.load(db).reminder_days)`.

### 3. Tham chiếu chéo `refs(db, kind, row) -> dict` (D7, C-84)
- `proposals`: `[{code, status, statusLabel, imported}]`.
- `quotes`: `[{code, title, status}]`.
- `projects`: `[{code, name}]`. Chỉ Capex, qua `RenovationProject.capex_project_id`.
- `planLines`: `[{fiscalYear, version, planStatus, title, applied}]`.
  - Khớp nếu `BudgetPlanLine.applied_code == code`, **hoặc**:
    - Opex: `source IN ('renewal', 'committed')` và `source_id = id`;
    - Capex: `source = 'capex'` và `source_id = id`.
  - Join `BudgetPlan` để lấy năm / version / trạng thái.

### 4. Nối API
- `routers/spend.py::_detail` và `routers/spend_capex.py::_detail`: thêm `out["workflow"] = for_lines(...)[key]` và
  `out["refs"] = refs(...)`.
- `list_opex`:
  - thêm tham số `step: Optional[str]` (khoá bước, hoặc `"done"`);
  - mỗi item có `step` (rút gọn: `{key, label, index, total, next}`);
  - **có `step`** (C-85): lấy `(id, amount_net, amount_gross)` của **cả tập lọc** theo đúng `order_by`, chạy `for_lines`,
    giữ id có `current == step` (hoặc `current is None` và `label == "Hoàn tất"` khi `step == "done"`); `total` / `sumNet` /
    `sumGross` tính trên tập đã lọc; cắt trang trên danh sách id rồi mới nạp các dòng;
  - **không có `step`**: chỉ tính cho các dòng của trang.
- `list_projects` (Capex): thêm `step` cho mỗi dòng, có tham số lọc `step` (danh sách này không phân trang; lọc trước khi
  `limit(500)` theo cùng cách lấy id).
- Endpoint mới `GET /api/spend/workflow/summary?fy=` (`require_spend("viewer")`):
  - đếm số dòng Opex `planned` / `active` và Capex chưa `closed` (lọc `fiscal_year` nếu có) theo `current`;
  - trả `{"opex": [{key, label, count}], "capex": [...]}` theo thứ tự bước, kể cả count 0, kèm `done`;
  - dùng chung `for_lines`, một lần tính.
- Không phá field cũ nào.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_spend_workflow.py -q` pass. Các ca, mỗi ca assert `current`, `index`,
  `next.label`, `next.role` và state của bước liên quan:
  1. Opex mới: `current = contract`, next "Tạo hợp đồng".
  2. Một hợp đồng nháp 0 version: "Mở hợp đồng HD-…".
  3. Một hợp đồng nháp có version: "Chốt Final HD-…".
  4. `final`: "Tải bản ký HD-…" (approver).
  5. Hai hợp đồng, một signed một draft: `contract` chưa xong, next chỉ hợp đồng draft.
  6. Signed, 0 đợt: `current = schedule`, `payment` không done.
  7. Hai đợt, một pending: "Nộp hồ sơ đợt 1", hoặc đợt đầu chưa paid tương ứng.
  8. Mọi đợt paid, đợt legacy không có checklist: `docs = warn`, `current` None, label "Hoàn tất", note lịch phủ % khi
     scheduled < budget (ví dụ budget 1.100.000.000, scheduled 660.000.000 → "60%").
  9. Đợt paid có `DocLink.payment_id`: `docs = done`.
  10. Capex nháp: `current = approve`, role approver.
  11. Capex có gói báo giá `selected`: `quote = done`.
  12. Tờ trình approved: `proposal = done`.
  13. Opex stopped: không có current, label "Đã ngừng".
  14. Opex gia hạn từ khoản có hợp đồng: `contract = optional`, note "Hợp đồng ở OPX-…".
  15. Opex `origin = capex` mà dự án có hợp đồng: tương tự, note "Hợp đồng ở CPX-…".
  16. `planLines`: dòng `source = 'warranty'` có `source_id` trùng id Opex thì **không** khớp; `applied_code` khớp thì có.
  17. Số truy vấn của `for_lines` với 1 dòng và với 30 dòng bằng nhau. Đếm bằng event listener `before_cursor_execute` trên
      engine.
  18. API: `/spend/opex?step=contract` trả `total` đúng bằng số dòng ở bước đó, trang đầu không rỗng khi có dòng khớp;
      `/spend/opex/{code}` có `workflow` và `refs`; `/spend/workflow/summary` đếm đúng.
- [ ] `cd backend && timeout 1500 python -m pytest tests -q -m "not slow" -p no:warnings` pass.
- [ ] `python -m pyflakes` trên các file .py đã sửa.

## Ghi chú / bẫy
- Fixture: `backend/tests/test_spend_contracts.py`, `test_spend_execution.py` (đã có cách tạo Opex / Capex / hợp đồng /
  đợt / paid trực tiếp qua DB).
- Đợt paid trong DB cần `paid_at` (CHECK `ck_payment_paid`).
- Không đổi kết quả của `execution.*`. Test cũ `test_spend_execution.py` phải xanh.
- Không commit.
