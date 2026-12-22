# PLAN QP — Ghi chú thiếu quyền nêu đúng quyền, đối tượng, datastore bị từ chối (22/12/2026)

> Bước QP **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt.

## Mục tiêu
Quét datastore bị vCenter từ chối thì cột *Ghi chú* nói đúng điều vCenter trả về (quyền, đối tượng, datastore), để admin biết sửa ở đâu.

## Hiện trạng
- `vcenter/dsfiles._fault_error` đổi mọi `vim.fault.NoPermission` thành một câu cố định, bỏ `privilegeId` / `object` / `missingPrivileges`;
  `dsfiles/service.scan_round` lại thay bằng hằng "Tài khoản ICO thiếu quyền Datastore.Browse". Dòng `*` không nêu datastore nào.
- 4 vCenter thật vẫn báo thiếu quyền dù role ICO-ReadOnly có Datastore.Browse; nguyên nhân **chưa rõ**, đã gửi chủ SP lệnh chỉ đọc để lấy dữ liệu.

## Quyết định
- D1 `_fault_error` ghép chữ từ `missingPrivileges`, không có thì từ `privilegeId` + `object`; không nêu tên quyền thì nói "vCenter không nêu tên quyền", không đoán.
  Đối tượng = chính datastore → "datastore này"; khác → kiểu + moId (không đọc thêm tên: chính lượt đọc đó có thể bị từ chối).
- D2 `NO_PERMISSION` thành tiền tố "Tài khoản ICO thiếu quyền"; `_resting(manual)` so `startswith` → ghi chú cũ và mới đều được *Quét ngay* bỏ qua.
- D3 Dòng `*` thêm tên datastore bị từ chối.
- D4 Không gọi thêm API nào của vCenter; không thêm cột (note đã là String(500), cắt ở `_fail` / `_rest`).
- D6 (Gate 1 F1) Datastore từng bị từ chối không chờ 24 giờ riêng: dòng `*` đã nghỉ thay; có quyền rồi thì lịch thường quét lại, ghi chú cũ tự hết.
- D7 (Gate 1 F2) `NotAuthenticated` là lỗi phiên, không phải thiếu quyền → lỗi thường.
- D5 Hướng dẫn: quyền gán ở cấp thấp hơn (hoặc Read-only cũ ở gốc vCenter) đè Global Permission; cách kiểm tra.

## Hoãn
- Một datastore bị từ chối làm cả vCenter nghỉ, *Quét ngay* luôn thử lại đúng datastore đó: chỉ sửa khi dữ liệu thật cho thấy bị chặn theo từng datastore.
  Lịch thường không kẹt (datastore lâu chưa quét đi trước), trừ khi admin bấm *Quét ngay* mỗi ngày: mỗi lần bị từ chối đặt lại 24 giờ nghỉ của cả vCenter.

## Tiêu chí hoàn thành
- [x] Test client: `privilegeId` + `object`, `missingPrivileges`, fault trống, NoPermission ngay khi gọi và trong Task.
- [x] Test service: ghi chú mới có quyền + datastore; *Quét ngay* bỏ nghỉ với cả ghi chú cũ và mới; quá giờ vẫn nghỉ.
- [x] `pytest tests -q` pass, pyflakes.

## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-01 | D1–D5 + test (Opus tự làm: 2 file, sửa nhỏ) | **Cao** (client nguồn) | done 22/12 |
