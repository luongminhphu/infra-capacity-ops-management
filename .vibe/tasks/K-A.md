# K-A: /simplify backend — Tuân thủ agent (quy tắc 12, giữ hành vi)

Phạm vi diff: `git diff e647938..HEAD -- backend`. Không commit / stash / checkout; không in env / secret. Không sửa `frontend/` trừ regen `frontend/js/api_client.js` khi đổi / bỏ route.

## Code chết / tham số thừa
1. Bỏ `POST /api/agent-compliance/exemptions` đơn lẻ + `ExemptionBody`; chuyển test 403/404/422/upsert sang `/exemptions/batch` (`agents=[x]`).
2. Bỏ `KINDS` / `KIND_LABELS` trong `std_agents/__init__.py` (không ai import). Bỏ `shared/vm_scope.protected_vm` (chỉ test dùng → test dùng `agent_scope`), inline `appliance_reason` vào `agent_scope`, `agent_scope` dùng `_name_os(vm)[1]`.
3. PUT `/appliance-rules` trả `{"ok": True}` (frontend tải lại bằng GET) — bỏ `pendingRebuild` ở PUT; `/appliances` không trả `pendingRebuild` (giữ như hiện tại). Báo lại thay đổi response cho frontend.
4. `compliance.build(db, osc=None, now=None, sources=None, reverse=False, cols=None)`: bỏ `days`, sentinel `scope=False`; `_matrix` tự đọc `new_days(db)` một lần. `sophos_missing(db, now, sources)` (bắt buộc, bỏ `days`). `correlation/engine.prepare(db, c)` trở lại không `cfg`; truyền `c.statuses` (không `or None`). `compliance._sources` đổi tên công khai `sources(db, now, statuses=None)` (giữ `statuses` tuỳ chọn chỉ nếu có caller thật không có statuses — kiểm). `endpoint/service.diagnostics` tham số bắt buộc.
5. `cmdb/builder.py`: `vm_in` bắt buộc ở `_zabbix` / `_endpoint` / `_std_agents` (test gọi `_vm_inputs`); `collect` chỉ tính `_vm_inputs` khi có ít nhất một nguồn Sophos / Zabbix / agent cấu hình (không quét NetIface thừa). Bỏ `getattr(s, "std_agents", …)` — gọi thẳng, sửa stub test.
6. Một hằng `SRC_DOWN` cho "Nguồn không đồng bộ được", bỏ default trùng; `_stats` không default `source_ok`; inline `_weak` (`"weak": a.get("confidence") == "medium"` — kiểm frontend / report chỉ test truthy); sort hàng không dùng khoá tạm `_gap`.
7. `report_agents.py`: docstring `unmatched_lines` / `state_text` đúng code; `exempt_lines(d)` dùng chung PDF + Excel (thống nhất nhãn agent = label); helper `_capped(n, total)` cho 3 chuỗi "hiện N / tổng (xem Excel)".

## Tái dùng
8. Một `source_keys(settings) -> {kind: [keys]}` (gồm `sophos` từ `endpoint()`) trong `std_agents/__init__.py`, dùng ở builder `_agent_keys`, `compliance` (`_sources`, `_pending`, `_reverse`). `_pending` gộp thành một truy vấn `GROUP BY kind` (count, count(match_state)) + một truy vấn Sophos.
9. ISO / epoch: `fleet._utc` và `compliance._dt` dùng `timeutil.parse_iso_utc` (giữ try/except); `pmp._epoch_ms` dùng `itsm.sdp.ms_to_dt(sdp._ms(v))` như `sdp_assets.py`.
10. `fleet.py` / `pmp.py`: `_clean`, `_text`, phần `_get` chung (kiểm key ASCII, scheme, `JsonClient(allow=lambda m,p: False, proxy=False)`, bắt lỗi + `_clean`) đưa vào một helper trong `std_agents/__init__.py`. Giữ nguyên whitelist path và header của từng client (quy tắc 1 — rủi ro Cao, không nới).
11. Datetime gửi frontend (`lastCheckin`, `createdAt`, `lastSeen`…) trong `compliance.py` / `routers/agent_compliance.py` dùng `timeutil.to_iso_utc` (đang lệch 7 giờ). Ngày thuần (`expiresOn`) giữ `YYYY-MM-DD`.

## Hiệu năng
12. `endpoint/service.report` và `licensing/summary.build` gọi đường chỉ cột Sophos (`build(..., cols=["sophos"])` hoặc `_matrix` + `_stats`), không `vm_ip.attach` / join hệ thống khi không cần (licensing lấy IP từ `classified` sẵn có). `endpoint/service` danh sách thiếu: nguồn ok → lấy thẳng id thiếu từ ma trận; nguồn lỗi → finding P01 mở; tra finding P01 mở một lần (tập nhỏ) rồi giao trong Python thay vì `in_(gap)` / `in_(scope)` lớn.
13. `compliance._reverse`: đếm bằng `GROUP BY kind, match_state`; danh sách chỉ dòng `match_state IN ('ambiguous','none')` với cột cần hiện; Sophos đếm bằng outer join gộp; NetIface lấy theo `source_kind`/`source_key` rồi lọc trong Python (không IN nghìn tham số). `_data` của router: PDF điều hành không cần `reverse`.
14. `builder._store_std_matches` chỉ UPDATE dòng có `match_state` đổi. `_matrix` lọc miễn trừ hết hạn trong SQL (`expires_on IS NULL OR >= hôm nay VN`). `_vm_cis` có scope: một truy vấn rồi lọc trong Python (bỏ chia lô 900) nếu đơn giản hơn.
15. (Nếu gọn) `endpoint/match.py`: tách bước chuẩn bị VM dùng lại cho các lần `match` trong một lượt dựng (Sophos, Zabbix, 3 kind). Nếu thay đổi > ~30 dòng hoặc chạm hành vi thì bỏ qua và báo.

## Đúng tầng
16. PK `std_agent_source_state` thành (`kind`, `source_key`) — bảng chưa phát hành (nhánh chưa lên main, không cần migration additive); sau đó bỏ 409 trùng key giữa elastic / pmp / sdp ở `routers/sources.py` nếu không còn cần (kiểm `std_agent_host` cũng phân biệt theo kind — UNIQUE (source_key, kind, agent_id)), sửa `collector.store` đọc / xoá cùng (source_key, kind), `scheduler._sync_sdp_assets` `db.get(..., (kind, key))`, `orphans.py` gọn lại. Cập nhật test `test_same_key_across_agent_kinds_refused` theo hành vi mới (nếu bỏ 409 thì đổi test thành "cùng key khác kind không lẫn dữ liệu").
17. Builder ghi thêm `attrs.agents["sophos"]` cùng dạng các agent khác (từ match Sophos mới nhất) để `cell_state` bỏ nhánh riêng Sophos; giữ `attrs.sophos` cho thẻ VM hiện có.

## Kiểm
`cd backend && python -m pytest tests -q -k "agent or sophos or endpoint or correlation or xcheck or summary or licensing or evidence or cmdb or std_agents or sources or zabbix or report_center or pdf_fill or api or owner"` pass; pyflakes các file đã sửa. Báo cáo: mục nào làm / bỏ qua (lý do), thay đổi response API.
