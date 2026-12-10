# K3a: spike — so hai đường ghép VM ↔ backup client (chỉ đọc)
## Mục tiêu
Lệnh chỉ đọc cho biết bao nhiêu VM được coi là "có backup" theo liên kết CI `protected_by` khác với cách trang Backup / RPO / DR / Showback ghép bằng `backup.client.vm_client_keys`, chia theo lý do (CHALLENGES F3, F4). Chủ SP sẽ chạy trên production và chỉ gửi lại SỐ ĐẾM.
## Bối cảnh
- `cmdb/builder.py` (khoảng dòng 226–250): `protected_by` lấy client từ policy snapshot active của lần chạy mới nhất, dùng `norm_ip`, liên kết weak.
- `backup/client.py::vm_client_keys` (~dòng 198) dùng `ipAddress` thô; được gọi ở backup/service.py, backup/analysis.py, dr/service.py, showback/service.py, itsm/fulfil.py, outage/*, services/entities.py.
- `kpi.py` (~dòng 62–85) tính backupCoveragePct qua `protected_by`.
- Skill: `netbackup-api`.
## Phạm vi
- Được tạo: `backend/app/cmdb/matchdiff.py` (chạy bằng `python -m app.cmdb.matchdiff`), `backend/tests/test_matchdiff.py`.
- KHÔNG sửa: builder.py, backup/*, kpi.py hay bất kỳ file khác.
## Yêu cầu
1. Tập A = VM CI (đang active) có liên kết `protected_by`. Tập B = VM (snapshot mới nhất, cùng phạm vi) khớp ít nhất một backup client theo đúng cách trang Backup dùng `vm_client_keys` (đọc backup/service.py hoặc analysis.py để dùng ĐÚNG nguồn client mà trang dùng — policy hay job — ghi rõ trong docstring).
2. In JSON: tổng VM, |A∩B|, chỉ A, chỉ B, và với mỗi phần lệch đếm theo lý do suy ra được: VM tắt, client chỉ có trong job (không trong policy active), policy không active, khác do chuẩn hoá IP / FQDN / tên ngắn, khác. Mặc định KHÔNG in tên VM / IP; cờ `--names` mới in (chỉ dùng tại chỗ).
3. Chỉ SELECT; mở session bằng SessionLocal như các CLI khác trong repo; không ghi DB, không gọi nguồn ngoài.
4. Test trên dữ liệu demo / fixture: dựng một ca nhỏ có ít nhất 1 VM ở mỗi nhóm (cả hai, chỉ A, chỉ B) và kiểm số đếm cụ thể.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_matchdiff.py -q` pass; `python -m pyflakes app/cmdb/matchdiff.py` sạch
- [ ] Ghi lệnh chạy production (dạng `kubectl exec <pod> -- python -m app.cmdb.matchdiff`) và kết quả chạy trên demo vào cuối báo cáo
## Bẫy
- Không N+1: nạp client / link một lần, so trong bộ nhớ.
- Chuẩn hoá chỉ bằng `shared/identity.py`.
