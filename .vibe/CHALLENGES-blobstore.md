# Gate 1 — PLAN-blobstore (Fable, 01/12): BLOCK
Quyết định chủ sản phẩm sau Gate 1: KHÔNG dùng MinIO (community ngừng duy trì: hết image 10/2025, maintenance 12/2025, archived 02/2026);
chọn giải pháp thay thế phổ biến, điểm kỹ thuật cao → SeaweedFS (Apache-2.0, lâu năm, nhẹ cho 1–2 node, API S3); client S3 chung (boto3)
để đổi sang Ceph RGW / S3 của storage sau này không phải sửa code. Bằng chứng ISO: CHƯA cần bất biến (không Object Lock).
- F1 Blocker pod cũ đọc cột rỗng → Accepted: bản này GHI KÉP (cột cũ đủ byte + object), đọc object trước rồi cột cũ; ngừng ghi cột cũ ở bản sau cùng pha 4.
- F2 Blocker SpendFile không có dấu nơi lưu → Accepted: cột additive `blob_backend` (fs|s3, NULL = fs) trên spend_files; đọc theo dòng; xoá ở cả hai nơi; job chép bỏ dòng purged; gốc fs mỗi "bucket" riêng; PVC giữ tới pha 4.
- F3 Major versioning vô hiệu purge → Accepted: không versioning ở bucket files.
- F4 Major Object Lock + gói ISO → Accepted theo quyết định "chưa cần bất biến": bỏ D6 lưu bất biến; không lưu gói ISO lần này.
- F5 Major hai nguồn quyết định xoá → Accepted: không lifecycle bucket; app duy nhất quyết định xoá (lấy khoá trước, xoá object sau commit, lỗi ghi log); khoá object theo uuid; báo cáo tháng → bucket reports, KHÔNG xoá theo 400 ngày (giữ vô hạn như hiện nay); thêm sha256 additive cho monthly_report_run.
- F6 Major dọn mồ côi không phanh → Accepted: bản đầu chỉ báo cáo (đếm + Inbox), không xoá.
- F7 Major 4 pod phân tán → Accepted: SeaweedFS chế độ đơn giản (master + volume + filer/S3 gộp, 1 replica, PVC Longhorn) — Longhorn lo độ bền; tài liệu khôi phục.
- F8 Major MinIO upstream → Accepted (đã kiểm chứng) → đổi sang SeaweedFS.
- F9 Major lộ key → Accepted: secret riêng cho kho, không truyền qua tham số lệnh; một hàm chuẩn hoá lỗi kho cho log / job / Inbox (không host, bucket, khoá); NetworkPolicy ghi điều kiện CNI.
- F10 Minor → Accepted: tách task theo caller; một cách ghi (ghi thẳng khoá cuối trước commit, bù trừ khi lỗi); remove sau commit nuốt lỗi + log; tải xuống dùng get (kiểm sha) với trần 25 MB; job chép nạp từng dòng; nguồn Inbox mới không vào events.SOURCES; ghim dependency.

## Đổi quyết định (chủ sản phẩm 01/12): dùng RustFS thay SeaweedFS
RustFS (Apache-2.0, S3, GA 1.0 9/2026 theo Linuxiac; Helm chính thức rustfs/helm, image rustfs/rustfs, chế độ standalone / distributed). Ứng dụng không đổi
(client S3 chung boto3). B-04: StatefulSet RustFS standalone 1 pod + PVC Longhorn (F7), image GHIM tag GA cụ thể kiểm trên trang releases rustfs/rustfs (không
`latest`, chart mặc định là latest), Job init tạo bucket + user / policy riêng ICO (công cụ client S3 / mc tương thích, secret qua env / file); tài liệu ghi rủi
ro dự án mới (GA chưa lâu) và cách chuyển sang kho S3 khác bằng đổi S3_ENDPOINT + chép bucket.

## Gate 2 (retention R-10 + blobstore B-01/B-04), 01/12/2026
- F1 Major chọn tầng số đo theo retention, không theo dữ liệu thật → Accepted → R-11 (tầng mịn không phủ `since` thì rơi xuống tầng thô hơn).
- F2 Major raw = 1 ngày ghi đè bucket ngày hôm qua → Accepted → R-11 (min 2, `max(2, …)` khi xoá).
- F3 Major memory chọn được / s3 thiếu endpoint ra AWS → memory: đã sửa (pattern fs|s3). s3 thiếu endpoint / khoá → Accepted → BS-05 (từ chối khởi động).
- F4 Major DELETE metric_points một phát, dọn tay chạy rollup → Accepted → R-11 (`purge_metrics` chia khúc, dọn tay không rollup).
- F5 Major đếm quét toàn bảng, PUT 500 khi timeout → Accepted → R-11 (`WHERE col < cutoff`; timeout → đòi confirm, không 500).
- F6 Minor con số "sẽ xoá" sai khi tắt dọn / snapshot → Accepted một phần → R-11 (≤ 0 = Không dọn, nhãn snapshot). PUT null về mặc định: Deferred.
- F7 Major rustfs-init không idempotent khi xoay khoá → Accepted → BS-05 (luôn ghi đè user + policy). Secret qua argv: ngoại lệ có ghi nhận — Job chạy một lần trong pod riêng, không ai khác thấy argv; spike trên RustFS thật: Deferred (manifest tắt mặc định trong kustomization, tài liệu ghi "chạy thử compose profile s3 trước khi bật").
- F8 Minor quyền s3:* / khoá mặc định → Accepted → BS-05.
- F9 Minor NoSuchBucket → 404, sha lệch → 410 → Accepted → BS-05.
- F10 Minor hai khoá dọn tay, truy vấn thừa trong series, biến che → Accepted → R-11.
- Q1 dọn tay xếp hàng cho leader → Deferred (giữ thread nền, ghi job_runs "running" lúc bắt đầu là đủ cho bản này).
- Q2 object mồ côi khi B-02 xoá dòng report_archive → ghi vào brief B-02.
- A2 rollout: tài liệu ghi "đổi retention sau khi rollout xong" → R-11.

# Gate 2 (B-02 + B-03)
- G2-F1 [Blocker] dòng báo cáo ghi dưới fs không bao giờ sang s3 → Accepted: chỉ ghi kép / chép object báo cáo khi kho ≠ fs (BS-08).
- G2-F2 [Major] check: purged → missing, thumbs → orphan → Accepted (BS-08).
- G2-F3 [Major] nhân đôi PDF lên PVC → Accepted, cùng cách sửa F1.
- G2-F4 [Major] dòng lỗi chặn đầu hàng → Accepted: set id lỗi trong tiến trình, loại khỏi truy vấn.
- G2-F5 [Major] bản fs còn lại sau purge / xoá; race migrate ↔ purge → Accepted: remove / drop_thumbs xoá cả fs khi dòng s3; UPDATE 0 dòng thì kiểm dòng rồi mới xoá object s3.
- G2-F6 [Minor] save() rò session → Accepted.
- G2-F7 [Minor] HEAD từng dòng, lỗi treo 24 giờ → Accepted: so tập hợp, stat lại ứng viên; lỗi thì thử lại sau 1 giờ, giữ số lần trước.
- G2-F8 [Minor] race xoá ↔ migrate, pod cũ → Accepted chỉ ghi tài liệu (orphan chỉ báo).
- G2-F9 [Minor] khoá dựng 3 nơi, job_runs nhiễu → Accepted: `blobstore.report_key`, tick trả None khi không làm gì.
- Q1 tín hiệu pha 4: `remaining` (sau F1) đủ; Q2: xoá cả hai nơi (F5).
