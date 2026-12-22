# PLAN OV — Sửa logic quét VMDK mồ côi (22/12/2026)

> Bước OV **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt. Chủ SP chọn trên thẻ 22/12: "Sửa cả báo nhầm và bỏ sót".

## Mục tiêu
Trang Dọn rác thấy được đĩa / delta sót trong thư mục của VM đang bật, và không báo nhầm đĩa đang gắn khi `layoutEx` cũ / thiếu.

## Lỗi đã tái hiện
- L1 (bỏ sót) `rules._in_use_elsewhere` bỏ cả thư mục khi có `.vswp` / file < 7 ngày; VM đang bật luôn có → demo: 18/91 đĩa mồ côi được thấy.
- L2 (báo nhầm) tập đang dùng chỉ từ `layoutEx.file`: (a) `layoutEx` giữ tên datastore cũ sau đổi tên → đĩa VM tắt thành mồ côi; (b) `layoutEx` thiếu đĩa đang gắn.
  L1 đang che L2 cho VM bật → phải sửa L2 trước / cùng lúc.

## Quyết định
- D1 `_read_vms` đọc thêm `config.hardware.device` (thuộc tính, cùng `retrieve_refs`, không quyền / lời gọi mới → quy tắc 1 không đổi):
  `backing.fileName` + chuỗi `backing.parent` vào tập đang dùng. Thiếu thuộc tính ở một VM → `blocked` như thiếu `layoutEx`.
- D2 (sau Gate 1, F1 + F4a) Đường dẫn có tên datastore không thuộc datastore của chính VM (đổi tên, `[] /vmfs/volumes/…`) → bảo vệ cùng đường dẫn
  tương đối trên MỌI datastore của VM; không `blocked`. Chỉ gây bỏ sót.
- D2b (F2) VM chạy trên snapshot (chuỗi có `parent`) mà file hiện hành không có trong `layoutEx.file` → `blocked` (delta nhánh khác chỉ `layoutEx` biết).
  Chỉ lấy `VirtualDisk`, không CD-ROM (F5).
- D3 Thư mục của VM **đang bật** (`runningDirs`, đường dẫn gốc — Gate 2 F1, F2; VM tắt giữ luật cũ): không bỏ cả thư mục; xét từng nhóm đĩa — nhóm có file sửa < 7 ngày / không rõ ngày thì bỏ nhóm.
  Vẫn bỏ cả thư mục khi có file `hbr*` trừ `hbr-persistent-state*` (VM nguồn của vSphere Replication). Thư mục khác giữ luật cũ. Đĩa có sidecar `.vmfd` (FCD) bỏ qua (Q2).
- D4 `classify` trả `skippedDirs` = số thư mục có `.vmdk` bị bỏ vì có dấu hiệu đang dùng; cột `ds_scan_state.skipped_dirs` (additive, nullable);
  bảng *Quét datastore* thêm cột "Thư mục bỏ qua". Ghi chú vCenter hiện lý do datastore bị `blocked` gần nhất khi không có ghi chú nghỉ.
- D5 Demo: file mồ côi nằm trong thư mục VM **đang bật** có `.vswp` + `vmware.log` hôm nay.

## Ngoài phạm vi
Xoá / di chuyển file; ghép tập đang dùng giữa vCenter; `.vswp` / ISO sót; extent `-s001`; thư mục gốc datastore (giữ luật cũ).

## Tiêu chí hoàn thành
- [x] Test rules: VM bật có `.vswp` + log mới → thấy đĩa sót 80 GB; nhóm mới < 7 ngày không ra; hbr; `skippedDirs`.
- [x] Test client: đĩa chỉ có ở device backing + parent → trong `used`; tên datastore lạ → bảo vệ mọi datastore của VM; thiếu device → `blocked`.
- [x] Test demo: 1 đĩa thả vào mọi thư mục VM → thấy đủ; đĩa của VM không bao giờ ra. Service: `skipped_dirs` lưu + trả.
- [x] `pytest tests -q` pass, pyflakes, ui_audit 1440 + 390.

## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-01 | D1–D5 + test + tài liệu (Opus tự làm: ~6 file, sửa nhỏ) | **Cao** (client nguồn, schema) | done 22/12 |

## Chưa kiểm được (không có vCenter thật)
`layoutEx` / device backing có cùng cũ sau đổi tên không; dạng `fileName` của parent trên linked clone; thời gian đọc `config.hardware.device` cho ~1 350 VM.

## Hoãn
- (chuyển từ DB, xem HISTORY "DB" mục Mở.)
