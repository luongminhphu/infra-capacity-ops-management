# N0b-2c: Bằng chứng phần cứng Flex trong Chẩn đoán lỗi backup (NB-F1)
## Mục tiêu
Một cụm lỗi backup ở Chẩn đoán lỗi (`backup/diagnose.py`) có thể kèm bằng chứng `kind: "flex"`. Đó là trạng thái linh kiện Flex trên node chạy media server của cụm lỗi.
Bằng chứng này **chỉ là bằng chứng**: không đổi `cause`, `confidence` hay `level` của chẩn đoán. AI `backup_diagnose` được biết bằng chứng này.
## Bối cảnh cần biết
- Quyết định NB-F1 (Blocker, Gate 1) trong `.vibe/CHALLENGES.md`. Đọc dòng NB-F1 và M-F5.
- Phép tính thuần nằm ở `backend/app/backup/diagnose.py` (`_diagnosis`, `_cause`, `_pool_evidence`, `diagnose(...)`). Phần đọc DB ở `backup/service.py::diagnose_report`, quanh dòng 300–315: `pool_history`, `unit_pool`, `try_logs`, `slack`.
- Ghép Flex ↔ NetBackup đã có ở `flex/service.py`:
  - `_nbu_pools`: nguồn NBU có `short_name(host)` trùng hostname instance `NetBackupMaster`;
  - `_concurrent_jobs`: media server = hostname instance có `application in MEDIA_APPS` và có node trong `nodes`.
  Dùng lại cách ghép này, **đưa thành helper dùng chung** trong `flex/service.py` (ví dụ `nbu_links(db) -> list`). Sửa `_nbu_pools` / `_concurrent_jobs` gọi helper, không chép logic (quy tắc 12).
- Model: `flex/models.py`. Các trường cần dùng:
  - `FlexComponent`: type, comp_id, state, status, level, state_since;
  - `FlexNode`: name, error, hw_error_code, hw_last_failed, last_cached, last_responded.
- Quy tắc CLAUDE.md: 7 (escape), 11 (test có số cụ thể), 12 (helper, không N+1: đọc Flex **một lần** mỗi request).
- Skill: `netbackup-api`.
## Phạm vi
- Được sửa:
  - `backend/app/backup/diagnose.py`, `backend/app/backup/service.py`;
  - `backend/app/flex/service.py` (chỉ thêm helper và refactor 2 chỗ gọi);
  - `backend/app/ai_data.py` (`DIAGNOSE_SYSTEM`: thêm một câu), `backend/app/ai_platform.py` (bump `PROMPT_VERSIONS["backup_diagnose"]` → `"2026-12-b"`);
  - `backend/app/report_backup_diagnose.py` (`KIND_LABEL["flex"] = "Phần cứng Flex"`), `frontend/js/views/backup_diagnose.js` (`BKD_KIND.flex`);
  - `backend/tests/test_backup_diagnose.py` (hoặc file test mới `test_backup_diagnose_flex.py`);
  - `docs/huong-dan-chi-tiet.md`: một đoạn ngắn ở mục Chẩn đoán lỗi.
- KHÔNG sửa: `flex/client.py`, `flex/collector.py`, `flex/models.py`, `inbox.py`, schema.
## Yêu cầu chi tiết
1. `service.diagnose_report` đọc Flex **một lần** rồi truyền vào `dg.diagnose(..., flex_hw=[...])`. Dạng dữ liệu thuần, gợi ý:
   `{"nbuKey", "mediaHosts": set(short names), "node", "lastCached", "responding": bool, "hwError": {"code", "since"} | None, "components": [{"type", "id", "state", "level", "since"}]}`.
   - Chỉ gồm linh kiện có `level` khác ok / None.
   - Không có nguồn Flex hoặc không ghép được NBU thì truyền `[]`.
   - `flex_hw` mặc định `None`/`[]`, để các test cũ không phải sửa.
2. Trong `_diagnosis`, xét các entry Flex có cùng `nbuKey` với cụm và có `mediaHosts ∩ {short_name(j.mediaServer) của các job trong cụm}` khác rỗng. Ánh xạ loại linh kiện ↔ nhóm lỗi, so `type` không phân biệt hoa thường, theo kiểu "chứa":
   - nhóm `storage`: Disk, Enclosure, RAID, Controller, Storage, Shelf;
   - nhóm `client` (kết nối / mạng): Network, NIC, FC, Port, Interface;
   - Power / PSU / Fan / Temperature: **không** gắn với nhóm nào, kể cả khi đang lỗi;
   - các nhóm khác (`data`, `snapshot`, `window`, `config`, `other`): không gắn linh kiện.
3. Với mỗi linh kiện khớp, thêm một bằng chứng:
   - `{"kind": "flex", "text": "Node <node>: <type> <id> <state>", "measuredAt": iso(lastCached), "confidence": ...}`;
   - `confidence = "matched"` khi `|since − firstAt của cụm| ≤ slack`, ngược lại `"current_only"`;
   - với `current_only`, thêm hậu tố giống `_pool_evidence`: `" (từ <giờ VN since>, không chắc liên quan)"`.
   Giới hạn tối đa 5 bằng chứng flex mỗi cụm.
4. Node không phản hồi (`responding=False`, tức node có `error` ở lần đọc mới nhất) và có job trong cụm chạy trên media của node đó: thêm một bằng chứng, áp cho **mọi nhóm**:
   - `"Node <node> không phản hồi ở lần đọc gần nhất"`, confidence `current_only`.
   Node có `hwError`: thêm một bằng chứng, `current_only`:
   - `"Không đọc được sức khoẻ phần cứng node <node> (mã <code>) từ <giờ>"` — lỗi phần cứng có thể không hiện.
5. `_cause` **không đổi**. Bằng chứng flex không bao giờ nâng `cause` hay `confidence`. Viết test khẳng định điều này.
6. Bằng chứng flex có `measuredAt` thì tự vào `timeline`. Không cần làm thêm gì.
7. AI:
   - thêm vào `DIAGNOSE_SYSTEM` một câu: bằng chứng "flex" là trạng thái phần cứng Flex của node chạy media server; chỉ là trạng thái, không phải nguyên nhân đã chứng minh; "current_only" nghĩa là lỗi có từ trước, không chắc liên quan;
   - bump `PROMPT_VERSIONS`;
   - `diagnose_facts` đã gửi `kind` / `text` / `measuredAt` / `confidence`; không gửi thêm `props`.
8. Test với số cụ thể. Nạp job demo hoặc dựng tay theo mẫu trong `tests/test_backup_diagnose.py`.
   - **Ca âm (NB-F1):**
     - PSU Failed từ 20 ngày trước + cụm `storage` hôm nay trên media của node → không có bằng chứng flex;
     - Disk 7 Degraded từ 20 ngày trước + cụm `storage` → 1 bằng chứng flex `current_only`; `cause` và `confidence` giữ như khi không có Flex.
   - **Ca khớp:** Disk lỗi từ 30 phút trước `firstAt`, `slack` 2 giờ → `matched`; `cause` vẫn là "… chưa có bằng chứng ngoài mã lỗi" / `code_only` nếu không có pool / try-log.
   - **Khác media server:** node chạy `media01`, job trên `media02` → không có bằng chứng.
   - **Khác NBU key** → không có bằng chứng.
   - **Nhóm không ánh xạ:** cụm `client` + NIC lỗi → có; cụm `window` + NIC lỗi → không.
   - **Node không phản hồi:** có bằng chứng ở cụm `window`.
   - **Giới hạn:** cụm có 7 disk lỗi → tối đa 5 bằng chứng flex.
   - `diagnose_report` chỉ đọc bảng Flex một lần mỗi lần gọi: đếm query bằng `event.listen` `before_cursor_execute` lọc tên bảng `flex_`, hoặc patch helper và đếm số lần gọi.
   - Test cũ của Chẩn đoán lỗi và Flex pass.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_backup_diagnose*.py tests/test_flex*.py tests/test_ai*.py -q -p no:cacheprovider` pass.
- [ ] Chạy toàn bộ suite: `python -m pytest tests -q -p no:cacheprovider --deselect "tests/test_pdf_fill.py::test_pdf_fill[backup-pdf]"`. Báo nguyên văn dòng tổng kết.
- [ ] `python -m pyflakes` sạch cho các file .py đã sửa.
## Ghi chú / bẫy
- Giờ trong DB là naive UTC. So `since` với `firstAt` (datetime) trước khi đổi sang ISO.
- `short_name` lấy từ `shared/identity.py`.
- Không chạy git stash / checkout / commit. Không in biến môi trường.
