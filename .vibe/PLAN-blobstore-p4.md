# Blobstore pha 4 (05/12/2026)
# Mục tiêu
Khi kho file là S3 (RustFS), DB không còn giữ byte của báo cáo (Kho báo cáo, báo cáo tháng) và k8s chạy được không cần PVC RWX `/data/files` —
an toàn với rollout hai pod và không mất dữ liệu nếu việc chép (pha 3) chưa xong. Backend `fs` (demo / compose / test) giữ nguyên hành vi.
# Ràng buộc
- Quy tắc 4: không xoá / đổi tên cột trong cùng bản phát hành với thay đổi ngừng ghi. Bản này: NGỪNG GHI + làm rỗng có kiểm chứng; xoá cột vật lý = bản sau
  (ghi tài liệu + giữ cột nullable). Pod bản trước (đang có trong main) đã đọc object trước rồi mới cột cũ (`blobstore.read_or`), nên ngừng ghi cột cũ không vỡ pod cũ.
- Không tự xoá dữ liệu khi chưa kiểm sha256 của object.
# Quyết định
- D1 Ghi mới khi kho ≠ fs: `report_archive.save` / báo cáo tháng ghi object TRƯỚC, chỉ ghi `content` / `pdf` = NULL khi object ghi được; object lỗi → ghi cột như cũ
  (không mất báo cáo). Kho = fs: không đổi (cột là bản duy nhất).
- D2 Schema: `report_archive.content`, `monthly_report_run.pdf` → nullable (model + `ensure_schema` `ALTER … DROP NOT NULL` trên PostgreSQL, như mẫu `ai_runs.cost_usd`;
  SQLite: DB mới theo model, DB cũ giữ NOT NULL — chỉ dùng với fs nên không ghi NULL).
- D3 Làm rỗng dữ liệu cũ: bước trong job blob (leader, `blob_jobs.tick`) khi kho ≠ fs: dòng có `storage_key` + `blob_backend` = kho hiện tại và cột còn byte → đọc
  object, so sha256 với DB; khớp → UPDATE cột = NULL (có điều kiện `storage_key` không đổi); lệch / thiếu → giữ, đếm vào `failed`. Theo lô (≤ 200 dòng / vòng), idempotent.
  Tắt mặc định bằng biến `BLOB_DB_RELEASE=true` (admin bật sau khi `remaining` = 0) — hoặc bật mặc định? → câu hỏi Gate 1.
- D4 Spend files: đã có `blob_backend` theo dòng; khi kho = s3 và mọi dòng đã chép (`remaining` = 0), bản fs không còn được đọc. Không xoá file trên PVC trong code;
  tài liệu: kiểm `remaining` = 0 → gỡ PVC.
- D5 k8s: overlay / hướng dẫn gỡ PVC — `kustomization.yaml` giữ PVC (an toàn mặc định); thêm `k8s/overlays/s3-only/` (hoặc patch trong docs) bỏ volume `ico-files` khỏi
  `04-app.yaml` / `06-worker.yaml`, `SPEND_FILES_DIR` trỏ thư mục tạm trong pod (`emptyDir`) cho file tạm nếu code còn dùng. Kiểm `kubectl kustomize` cả hai.
- D6 Trang trạng thái kho (`blob_jobs` / admin): thêm số "còn byte trong DB" (cột chưa làm rỗng) bên cạnh `remaining`, để admin biết khi nào gỡ PVC / xoá cột.
- D7 Tài liệu `docs/huong-dan-chi-tiet.md` mục Kho file: trình tự pha 4 (chép xong → bật làm rỗng → `VACUUM FULL` / `pg_repack` nếu cần lấy lại dung lượng → gỡ PVC → bản sau xoá cột).
# Ngoài phạm vi
Xoá cột vật lý (bản sau); xoá file trên PVC bằng code; lưu bất biến.
# Tiêu chí
- [ ] Test memory backend: ghi mới kho s3 giả → cột NULL, đọc vẫn ra byte; object lỗi khi ghi → cột giữ byte; làm rỗng: sha khớp → NULL, sha lệch / thiếu → giữ, chạy 2 lần
      không đổi; kho fs → không làm gì; pod cũ đọc dòng cột NULL qua `read_or` ra byte.
- [ ] `kubectl kustomize k8s` và overlay dựng được (nếu có kubectl; không thì kustomize / yaml lint).
- [ ] pytest toàn bộ pass; pyflakes; docs.
# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| BS4-1 | D1 + D2 + D3 + D6 backend + test | Cao (schema, xoá dữ liệu DB) | done |
| BS4-2 | D5 k8s overlay + D7 docs | TB | done |

# Sau Gate 1 (xem CHALLENGES-blobstore-p4.md)
- D1 bỏ: luôn ghi kép. D3 sau cờ `BLOB_DB_RELEASE` (tắt mặc định). D6 = đếm theo yêu cầu trong `blob.check` / Inbox, không trang mới. `read_or` không trả rỗng. Overlay `k8s/overlays/s3-only` dùng `$patch: delete`.
