# DC-1: Xoá code chết trong backend

## Mục tiêu
Xoá các hàm / import đã xác nhận không dùng. Hành vi app không đổi.

## Bối cảnh cần biết
- Plan: `.vibe/PLAN-dead-code.md` (D1–D3).
- Quy tắc CLAUDE.md: 12 (không để code chết, pyflakes), 11 (test chạy được).
- Máy chỉ có Python 3.11 (dự án là 3.12): KHÔNG chạy được bộ pytest đầy đủ. Kiểm bằng pyflakes trong venv
  `C:/Users/luong/AppData/Local/Temp/claude/s/185074308627/scratchpad/venv/Scripts/python.exe -m pyflakes <file>`.
  CI sẽ chạy pytest.
- `backend/app/data_access.py` đang có thay đổi chưa commit của Opus — KHÔNG đụng file đó.

## Phạm vi
- Được sửa: các file liệt kê dưới đây + `CLAUDE.md` (chỉ một chỗ nhắc `is_virtual_mac`).
- KHÔNG sửa: `data_access.py`, `models.py` (import đăng ký model cố ý), `pdf_kit.py` (re-export cố ý), `frontend/`.

## Yêu cầu chi tiết
1. Xoá hàm (cả dòng trống thừa quanh nó):
   - `backend/app/capacity.py::get_cluster_list` (dòng ~118). Sau khi xoá, nếu `List` không còn dùng trong file thì bỏ khỏi import.
   - `backend/app/collectors/locks.py::busy_sources` (~52). Kiểm `known_sources` / import khác còn dùng không.
   - `backend/app/correlation/service.py::ips_of_ci` (~85). `MAX_HISTORY` / `binding_out` vẫn dùng ở chỗ khác — giữ.
   - `backend/app/dr/service.py::for_system` (~341).
   - `backend/app/showback/service.py::system_month` (~126).
   - `backend/app/owners/service.py::assign_auto` (~325). Trong `backend/tests/test_owners.py` (~dòng 106–114, khối "manual wins over automatic sources"):
     thay các lời gọi `service.assign_auto` bằng seed trực tiếp: giữ đúng ý test —
     (a) VM đã gán manual không bị đổi: bỏ assert `kept_manual` (hành vi này do `owners/rules.py` đảm nhiệm, có test riêng ở `test_owner_rules.py` — kiểm grep "manual" ở đó; nếu không có test manual-thắng thì báo lại, đừng tự viết test lớn);
     (b) tạo một gán tự động cho `vms["own-db-01"]` vào hệ thống `b`: `s.add(SystemMember(ci_id=vms["own-db-01"], system_id=b["id"], source="rule", confidence="weak", assigned_by="auto:rule")); s.commit()`
     để phần sau của test ("a manual assignment replaces an automatic one", mong `moved == 1`) vẫn đúng. Import `SystemMember` từ `app.owners.models`.
     Bỏ import không còn dùng trong `owners/service.py` (vd `invalidate_scope_cache`, `SOURCES` nếu chỉ assign_auto dùng — kiểm grep trong file).
   - `backend/app/shared/identity.py::is_virtual_mac` + hằng `VIRTUAL_MAC_PREFIXES` (nếu không còn ai dùng). Bỏ assert / import `is_virtual_mac` trong
     `backend/tests/test_correlation_e1.py` (giữ các assert khác của test đó). Trong `CLAUDE.md` dòng có `` `is_virtual_mac` `` ở mục `shared/identity.py`, bỏ đúng tên đó khỏi danh sách.
2. Xoá import thừa (pyflakes báo, đã kiểm không ai dùng như re-export):
   - `ai_tasks.py:7` `List`; `excel_quotes.py:16` `PatternFill`; `excel_sizing.py:23` `PatternFill`, `:25` `Table`, `TableStyleInfo`;
   - `backup/schedule.py:27` `io`; `routers/backup.py:26` `_csv_days`; `routers/spend_capex.py:6` `Query`; `routers/spend_contracts.py:16` `fiscal`;
   - `spend/files.py:24` `MAX_UNZIPPED`, `MAX_ZIP_ENTRIES`, `office_type as _office_type`; `spend/notify.py:10` `urllib.error`, `:19` `DISCORD_HOSTS`;
   - `spend/quotes.py:15` `MAX_ABS`, `_bounded`, `to_int`; `:186` `MAX_PART`, `MAX_TOTAL`.
   Chỉ bỏ tên thừa trong dòng import; giữ tên khác cùng dòng.

## Tiêu chí hoàn thành
- [ ] pyflakes (venv ở trên) không còn báo gì trên mọi file đã sửa (trừ lỗi cú pháp f-string do Python 3.11, nếu có — ghi lại).
- [ ] `grep -rnw "get_cluster_list\|busy_sources\|ips_of_ci\|for_system\|system_month\|assign_auto\|is_virtual_mac\|VIRTUAL_MAC_PREFIXES" backend CLAUDE.md docs` = 0 dòng.
- [ ] `PYTHONUTF8=1 <venv python> -m pytest tests/test_owners.py tests/test_correlation_e1.py -q -p no:cacheprovider` — chạy; báo kết quả thật (có thể lỗi môi trường 3.11 / WeasyPrint: ghi nguyên văn, không cố sửa môi trường).
- [ ] Báo `git diff --stat`.

## Bẫy
- `system_month`, `for_system` có tên chung chung — chỉ xoá đúng hàm trong file đã nêu, không đụng hàm cùng tên ở module khác (grep đã xác nhận không có).
- Không sửa logic nào khác, không "dọn thêm".
