# PLAN QN — Nút "Quét ngay" ở khối Quét datastore, trang Dọn rác (22/12/2026)

> Bước QN **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt.

## Mục tiêu
Admin sửa quyền `Datastore.Browse` xong thì quét lại được ngay trên giao diện, không phải chờ 24 giờ hoặc xoá `ds_scan_state` bằng tay.

## Hiện trạng
- Thiếu quyền / quá giờ → dòng `ds_key="*"` cho cả vCenter nghỉ 24 giờ, `pick` không chọn gì; ghi chú cũ vẫn hiện.
- `scan_round` chỉ chạy ở pod leader (`ico-worker`) cuối vòng đọc; request web vào `ico-app` (2–6 pod, không bao giờ là leader).

## Quyết định
- D1 `POST /api/showback/reclaim/scan` (`require_admin`, audit) → 202 + `runId`; chạy trong thread của pod nhận request như `sources/sync-all`,
  qua `jobruns.timed("dsscan", …, anywhere=True)`: khoá liên pod `leader-step:dsscan` + `source_lock` từng vCenter + `maintenance_shared`.
  `GET /api/showback/reclaim/scan-runs/{runId}` (`require_admin`) đọc `job_runs` nên pod nào cũng trả được. Không thêm bảng / cột.
- D2 `scan_round(manual=True)` bỏ kiểm `is_leader`; vẫn 1 datastore mỗi vCenter, vẫn `DSSCAN_BUDGET_SECONDS` / `DSSCAN_TASK_TIMEOUT`.
- D3 (sau Gate 1, F1) `pick(manual=True)` chỉ vượt khoảng nghỉ `*` có note đúng `NO_PERMISSION` và dòng datastore `no_permission` (quét trước để ghi chú cũ mất).
  Giữ nguyên: đã quét = `DSSCAN_HOURS`, lỗi / quá giờ / `running` = 24 giờ, LUN dùng chung / không rõ LUN không quét → luật 2 lượt không đổi.
  Nghỉ `UNSYNCED` tự hết ngay khi mọi vCenter đã đồng bộ, cả với lịch thường (Gate 2 F1).
- D4 bỏ (không cần khi D3 thu hẹp; `timed` khoá cả lượt gồm `pick` giữa các pod).
- D5 Quét được một datastore → xoá dòng `*` để ghi chú thiếu quyền biến mất và lịch thường chạy lại.
- D6 Giao diện: nút *Quét ngay* (chỉ admin) ở đầu khối *Quét datastore*; hỏi trạng thái mỗi 2 giây tới `deadlineSeconds` (`uiFollowRun`, dùng chung với *Đồng bộ ngay*); 0 datastore / lượt khác đang chạy thì nêu lý do.

## Ngoài phạm vi
Chọn riêng datastore / vCenter; quét hết mọi datastore một lần bấm; thanh tiến độ theo datastore; đổi lịch thường.

## Tiêu chí hoàn thành
- [x] Test service: thiếu quyền → manual quét được ngay, dòng `*` mất; quá giờ → vẫn nghỉ; đã quét thì không quét lại, `seen_count` vẫn 1; không phải leader vẫn chạy.
- [x] Test API: user thường 403; 202 + runId; scan-runs trả kết quả; không vCenter nào bật quét → 409.
- [x] `pytest tests -q` pass, pyflakes, `gen_api_client.py` không còn chênh, ui_audit 1440 + 390.

## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-01 | D1–D6 + test + tài liệu (Opus tự làm: 4 file, sửa nhỏ) | **Cao** (endpoint mới, tải vCenter) | done 22/12 |

## Rủi ro đã biết
Pod web dừng giữa lượt: datastore kẹt `running`, thử lại sau 24 giờ. Một lượt giữ 3 kết nối DB của pod web tới 15 phút (như `sync-all`).

## Hoãn
- Rút khoảng cách 2 lượt quét xuống dưới 7 ngày khi bấm tay — chỉ khi chủ SP chọn (Gate 1 Q1).
