# CF-C6: /simplify PR-C1 (giữ nguyên hành vi)
## Mục tiêu
Áp các điểm /simplify cho diff `git diff 316eab2..HEAD -- backend frontend`. Hành vi và số liệu giữ nguyên; test hiện có phải pass không đổi kỳ vọng.
## Quy tắc: CLAUDE.md 12. Skill: web-layout (không đổi bố cục).
## Phạm vi được sửa
backend/app/healthscore/service.py, backend/app/owners/profile.py, backend/app/routers/spend_payments.py, backend/app/infra.py, backend/app/services/entities.py, frontend/js/ui.js, frontend/js/views/{entity,executive,owner_portal,payments,incidents,capacity,config_audit}.js
## Việc
1. healthscore `report`: chỉ gọi `_outside` khi không có owner scope (fp is None); `_hidden_sources` lọc theo mẫu `count_incidents` của events/service.py (chỉ filter khi tập không rỗng, bỏ `or ["-"]`).
2. owners/profile.py `overview`: `per_system` dùng map ngược ci → system ids dựng một lần thay vòng S × I.
3. spend_payments `_global_counts`: thêm comment một dòng rằng "quá hạn" = cùng quy tắc `_tone` (due_date < hôm nay) — không đổi logic.
4. infra: thêm helper một-đối-tượng (vd `datastore_level_of(db, st)`) dựng entity + `metrics.series` cùng cửa sổ `FORECAST_DAYS` mà `datastores()` dùng (tái sử dụng `datastore_history` nếu khớp), trả dict/tuple; `entities.datastore_card` gọi nó, và lấy `usedPct` từ kết quả `datastore_assess` (làm tròn 1 chữ số như cũ) thay vì tự tính lại.
5. ui.js: thêm `uiLevelWord(lv)` = nhãn mức chữ thường (`String((UI_LEVELS[lv]||[])[1]||'').toLowerCase()`); thay 4 bản sao ở entity.js (enLow), incidents.js, capacity.js, config_audit.js.
6. entity.js: bỏ WeakMap `EN_PARTS`, lưu parts trên mount (cùng chỗ `mount.enD`).
7. executive.js: `execScoreVerdict` trả thêm `scored` (đã tính từ d) và bỏ tính lại `scored` trong `renderExecutiveBriefCard`; `hasOthers` giữ nếu cần. Khối nguồn mất kết nối: đếm theo `sourceStatusCache.summary.families` có state error/stale (cùng quy tắc chip trên thanh trên), mức = level của family; fallback items nếu không có summary. Xem `app.js::renderSourceStatusChips` để khớp.
8. owner_portal.js: helper `opIncBtn(id, text)` dùng cho cả opIncidentLinks và opSystemVerdict; helper `opReviewItem(r, href)` dùng chung cho danh sách rà soát ở renderOwnerPortal và renderOwnerReviewList; fetch profile song song trong Promise.all sẵn có nếu không phụ thuộc kết quả khác.
9. payments.js: tách dòng `g` cho dễ đọc; `payVerdict(g)` giữ.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests/test_health_score.py tests/test_owner_access.py tests/test_cmdb_impact.py tests/test_api_r2_pr12.py tests/test_entities.py tests/test_infra.py -q` pass
- [ ] pyflakes sạch file .py đã sửa; `node --check` file .js đã sửa; `npx --yes -p typescript@5.6.3 tsc -p frontend/jsconfig.json` sạch
## Không commit.
