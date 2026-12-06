# CF-A5: License — Tổng hợp tài sản khớp trang License, "thiếu" không hiện khi chưa nhập quyền sử dụng, Sophos chưa khai không ra 0 %
## Bối cảnh
- PLAN D5; CHALLENGES C-6 (status "chưa nhập" = `no_entitlement` từ licensing/assess.py:211-213). Quy tắc 3/11 (licensing → test có số), 5, 10, 12. Skill `capacity-math`.
## Phạm vi
- Được sửa: backend/app/licensing/summary.py, backend/app/report_license.py, frontend/js/views/licensing_assess.js, frontend/js/views/licensing_summary.js, backend/tests/test_licensing*.py (file hiện có, chọn file summary).
- KHÔNG: licensing/assess.py logic tính (giữ số cho chi phí / đặt hàng), schema, capacity.py.
## Yêu cầu
1. summary.py ~204-207: dòng WS Standard truyền `demand_max=std["demandCoresMax"]` và `given` thêm `shortfallMax` (`shortfallCoresMax`) — cùng nguồn assess; Datacenter tương tự nếu assess có trường Max.
2. summary.line(): khi `status == "no_entitlement"` → `shortfall` = `shortfallMax` = None (web, PDF, Excel tổng hợp cùng đi qua đây). Kiểm PDF / Excel tổng hợp hiển thị None là "—".
3. Sophos (summary.py ~110-130): khi `not keys` (chưa khai nguồn Sophos): `protected` = None, `coveragePct` = None, `missing` = [], `coverageSub` = "Chưa khai nguồn Sophos"; dòng license Sophos server độ tin cậy "low" + gap "Chưa có nguồn Sophos — nhu cầu là ước tính từ số VM máy chủ.". Không đổi khi có nguồn.
4. licensing_assess.js (:9-10, :42, :75-78, :105) và report_license.py chỗ tương ứng: khi status `no_entitlement` → không tô `lic-bad`, phần "thiếu" hiện "chưa so (chưa nhập quyền sử dụng)" thay vì số; dòng tóm tắt gaps không ghi "thiếu N core". Có quyền sử dụng → như cũ.
5. licensing_summary.js: None hiện "—" (asN/asRange đã có? kiểm), ghi chú gaps không lặp nguyên văn giữa WS Standard và Datacenter nếu sửa đơn giản được (chỉ giữ câu chung một lần) — nếu phức tạp thì bỏ qua, ghi lại.
6. Test số cụ thể: chưa có entitlement → dòng ws_std summary shortfall None, demandMax = demandCoresMax (vd 11.160 / 11.768 từ fixture); có entitlement → shortfall đúng; Sophos chưa khai → coveragePct None, missing [].
## Tiêu chí hoàn thành
- [ ] `python -m pytest tests -q -m "not slow" -p no:warnings -k "licens or summary or evidence"` pass; pyflakes sạch; `node --check` JS.
