# CF-C3: số liệu thật khi lọc / rỗng (Đợt thanh toán, Nghẽn, điểm khôi phục)
## Mục tiêu
Đợt thanh toán không còn "0 đợt chưa thanh toán · AN TOÀN" khi đang lọc mà vẫn còn đợt quá hạn; heatmap Nghẽn không vẽ khi < 2 mốc; "Gãy chuỗi" không chỉ bằng màu.
## Bối cảnh
- PLAN PR-C (C-4, DC4); CHALLENGES C-36. Critique R-payments [P2] (payments.js ~27, 30, 42-56), R-health [P2] heatmap (contention.js ~111-140, `visualMap show:false`), R-backup [P1] Gãy chuỗi (`.bk-rp-run.st-broken` modules.css ~710, backup_restore.js).
- Backend `backend/app/routers/spend_payments.py` ~449-479 (danh sách đợt + `openTotal` theo bộ lọc). Skill `spend-module` (tiền số nguyên, quyền). Quy tắc 6, 11 (test số liệu), 12.
## Phạm vi
- Sửa: `spend_payments.py` (thêm khối đếm toàn cục), test backend payments sẵn có, `frontend/js/views/payments.js`, `contention.js`, `backup_restore.js`, CSS (sửa luật `.st-broken` tại chỗ ~710).
- KHÔNG: các file của CF-C1 / CF-C2 / CF-C4.
## Yêu cầu
1. Response danh sách đợt thanh toán thêm `global: {open, overdue, missingDocs, openTotal}` tính trên mọi đợt chưa thanh toán trong phạm vi quyền, không phụ thuộc `status` / phân trang (một truy vấn tổng hợp, không N+1). Test: 3 đợt (1 quá hạn, 1 đã trả) → lọc `status=paid` vẫn trả `global.overdue == 1`.
2. payments.js: kết luận + KPI dùng `global`; khi không có đợt nào → "Chưa có đợt thanh toán", không pill.
3. contention.js: < 2 mốc thời gian → không vẽ heatmap, hiện `uiNote` "Cần ít nhất 2 lần đo để vẽ xu hướng" (bảng số hiện tại vẫn giữ).
4. "Gãy chuỗi": thêm glyph + chữ (vd "✕ Gãy chuỗi") trong ô, giữ màu; tương phản đạt AA.
## Tiêu chí
- [ ] pytest test payments pass (test mới có số); pyflakes; `node --check`.
- [ ] Demo :8765: `#/spend/payments` lọc Đã thanh toán → kết luận vẫn nêu đợt quá hạn; `#/capacity/contention`; điểm khôi phục ở Backup → Client & RPO. ui_audit 1440 + 390.
