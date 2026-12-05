# SAU GATE 1 — đọc CHALLENGES-blobstore.md trước: thay MinIO bằng SeaweedFS + client S3 chung (boto3), không Object Lock, ghi kép, cột blob_backend, dọn mồ côi chỉ báo cáo.

# Mục tiêu
File (PDF, hình ảnh, Excel, docx) của ICO lưu ở kho object S3 = MinIO chạy trong Kubernetes (chủ sản phẩm 01/12: MinIO trong k8s, làm cả 4 pha),
thay cho ổ PVC RWX qua NFS (`/data/files`) và cột nhị phân trong PostgreSQL (`report_archive.content`, `monthly_report_run.pdf`). Thêm lưu bất biến
(Object Lock) cho bằng chứng ISO / báo cáo tháng.

# Ngoài phạm vi
Presigned URL ra ngoài App Proxy (mọi lượt tải qua app, kiểm quyền như cũ); CDN; Redis; logo (giữ data-URL trong DB, quy tắc 7).
Pha 4 (xoá cột nhị phân trong DB + gỡ PVC) = PR sau, bản phát hành sau (quy tắc 4: không xoá cột cùng bản phát hành).

# Hiện trạng
- `spend/files.py`: `store` (kiểm `shared/filetype`, ghi tmp → `finalize` os.replace sau commit, `discard`, `remove`, `path_of`, `disk_usage`),
  khoá `storage_key` uuid, đường dẫn `<files_dir>/<key[:2]>/<key>`; gọi từ `routers/spend.py` (upload / download / xoá), `procurement/memo.py`,
  `routers/spend_admin.py` (disk_usage); `SpendFile`, `OpexAttachment` metadata trong DB.
- `report_archive.py` + `ReportArchive.content` LargeBinary (sha256, size, giữ 400 ngày, giới hạn số / dung lượng).
- `monthly/models.py` `MonthlyReportRun.pdf` LargeBinary (một lần / tháng, UNIQUE).
- `evidence/service.pack` dựng zip mỗi lần tải (không lưu).
- k8s: `05-files-pvc.yaml` RWX 10 Gi, gắn vào `04-app.yaml` (web) và `06-worker.yaml`; `docker-compose.yml` volume `ico_files`.

# Quyết định
- D1 `backend/app/shared/blobstore.py`: giao diện `put(bucket, key, data, content_type) / get(bucket, key) -> bytes / stream(bucket, key) / delete /
  exists / stat`, 3 backend: `fs` (thư mục gốc = `SPEND_FILES_DIR`, đường dẫn như hiện tại cho bucket files để không phải chép khi vẫn dùng fs), `s3`
  (thư viện `minio` — Python SDK chính thức, một dependency ghim phiên bản; TLS, kiểm CA như các client nguồn), `memory` (test). Chọn bằng `BLOB_BACKEND=fs|s3`
  (mặc định fs → demo / test / compose không cần MinIO, quy tắc 2). Cấu hình `S3_ENDPOINT`, `S3_ACCESS_KEY` / `S3_SECRET_KEY` (Secret k8s, không log),
  `S3_SECURE`, `S3_CA_FILE`, `S3_BUCKET_FILES` (ico-files), `S3_BUCKET_REPORTS` (ico-reports), `S3_BUCKET_EVIDENCE` (ico-evidence). Kiểm sha256 khi đọc
  (so với metadata DB); lỗi kho → HTTP 503 tiếng Việt, không lộ endpoint / key.
- D2 Ghi an toàn: upload Chi phí giữ thứ tự hiện có (kiểm file → ghi object với khoá tạm `tmp/<key>` → commit DB → copy/rename sang khoá cuối; lỗi → xoá tạm).
  Với S3 không có rename: ghi thẳng khoá cuối TRƯỚC commit, commit lỗi → xoá object (bù trừ); job đối soát dọn object mồ côi > 24 giờ.
- D3 Bucket + chính sách (tạo bằng job khởi tạo / `mc` trong manifest, không phải app lúc chạy — app chỉ kiểm tồn tại và báo lỗi rõ):
  ico-files (versioning bật), ico-reports (lifecycle xoá sau 400 ngày — giữ cả job xoá hiện có cho fs), ico-evidence (Object Lock compliance 13 tháng — phải bật
  khi TẠO bucket). Access key riêng của ICO chỉ có quyền trên 3 bucket này.
- D4 Dữ liệu trong DB: thêm cột additive `storage_key` (String nullable) cho `report_archive` và `monthly_report_run`; cột nhị phân cũ thành nullable? → KHÔNG đổi
  ràng buộc cột cũ trong bản này nếu không làm được an toàn trên PostgreSQL (NOT NULL → nullable là ALTER an toàn, idempotent — làm trong ensure_schema nếu cơ chế
  có sẵn; nếu không, ghi chuỗi rỗng b'' khi đã có object). Đọc: có storage_key → blobstore; không → cột cũ (đọc kép).
- D5 Chép dữ liệu cũ: job `blob_migrate` ở pod leader (jobruns.timed), mỗi vòng ≤ 200 file / ≤ 200 MB, idempotent (kiểm exists + sha256 trước khi đánh dấu),
  thứ tự: report_archive, monthly, spend files (khi backend = s3 và file nằm trên fs); không xoá nguồn (pha 4). Tiến độ ở Cài đặt → Nguồn dữ liệu? → trang
  admin sẵn có hiển thị disk_usage (`spend_admin`) thay bằng thống kê blobstore (số object / dung lượng / còn phải chép).
- D6 Bằng chứng ISO + báo cáo tháng lưu bất biến: khi tạo báo cáo tháng (đã lưu một lần / tháng) và khi admin tải gói ISO kỳ đã đóng → ghi bản vào ico-evidence
  (khoá `<loại>/<kỳ>/<sha256>.zip|pdf`); manifest kèm `objectKey` + `versionId`. Backend fs: thư mục `evidence/` (không bất biến — ghi rõ ở trang).
- D7 Vận hành: chip trạng thái kho file trên thanh nguồn (`source_status` nhóm mới "Kho file" ok / error) đọc bằng `stat` một object canary; job đối soát mỗi ngày:
  object mồ côi (không có dòng DB) > 24 h → xoá ở bucket files / reports (không đụng evidence), dòng DB thiếu object → mục Inbox nguồn mới hoặc nguồn `asset`?
  → nguồn mới `storage_blob` sẽ thêm nhãn vào inbox.SOURCE_LABELS.
- D8 Triển khai: `k8s/08-minio.yaml` — MinIO phân tán 4 pod (StatefulSet, 4 PVC RWO mỗi pod, headless service, anti-affinity theo node, image ghim phiên bản cụ thể
  đã có ≥ 2 tuần, TLS bằng Secret cert, resource requests), Job `minio-init` (mc) tạo 3 bucket + Object Lock + lifecycle + user / policy riêng ICO; Secret ví dụ
  trong `02-secret.example.yaml` (không commit secret thật, quy tắc 7); `docker-compose.yml` thêm service `minio` 1 node (profile `s3`, không bật mặc định).
  Tài liệu `docs/huong-dan-chi-tiet.md` mục mới "Kho file MinIO" (triển khai, backup `mc mirror` / replication, khôi phục, chuyển dữ liệu, giấy phép AGPL-3.0 —
  dùng nội bộ không sửa mã). NetworkPolicy chỉ cho pod ICO gọi MinIO.

# Tiêu chí hoàn thành
- [ ] Test (backend memory + fs): upload / tải / xoá file Chi phí như cũ; Kho báo cáo + báo cáo tháng đọc kép (storage_key và cột cũ); job chép idempotent
      (chạy 2 lần không chép lại, sha sai không đánh dấu); lỗi kho → 503; object mồ côi bị dọn, evidence không bị dọn; route mới admin-only.
- [ ] Test client s3 bằng server giả (moto nếu cài được, không thì monkeypatch SDK) — ít nhất put / get / stat / lỗi kết nối.
- [ ] `kubectl kustomize k8s` dựng được; `docker compose --profile s3 config` hợp lệ.
- [ ] `pytest -m "not slow"` pass; pyflakes; ui_audit trang đụng tới.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| B-01 | shared/blobstore.py (fs / s3 / memory) + config + spend/files.py chuyển qua blobstore | — | Cao | todo |
| B-02 | report_archive + monthly: storage_key, đọc kép, ghi mới qua blobstore; evidence lưu bất biến | B-01 | Cao | done |
| B-03 | job chép dữ liệu cũ + đối soát mồ côi + chip trạng thái + inbox | B-02 | TB | done |
| B-04 | k8s MinIO phân tán + init job + NetworkPolicy + compose profile + docs | B-01 | TB | todo |
