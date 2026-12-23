# HD-1: Máy chủ của Hộp đề xuất điền dữ liệu
## Mục tiêu
Một chỗ dựng mọi đề xuất điền ô cho sổ thiết bị Data Center, ghi theo lô, bỏ qua, hoàn tác. Không làm giao diện (HD-2), chỉ gỡ lời gọi JS của hai endpoint bị xoá.
## Bối cảnh
- Đọc `.vibe/PLAN.md` trọn vẹn; mục *Sau Gate 1* + D11 đè lên phần trên. Quy tắc CLAUDE.md: 4 (schema), 7, 8, 11, 12, 13. Skill: không cần.
- Code dùng lại: `dc_assets.py` (`kind_suggestions`, `vendor_suggestions`, `bulk_ids`, `bulk_warnings`, `is_component`, `serial_key`, `_LIMITS`, `ensure_kinds`, `kinds`), `dc_profile.py` (`_zabbix_devices`, `_proposals`), `monitoring/devices.py` (`proposals`, `is_fresh`, `STALE_HOURS`), `hardware/models.py` (`HwSourceState`, `HwDeviceState`, `HwWarranty`), `shared/identity.py` (`usable_serial`, `norm_serial`), `correlation/index.py` ~135 (cách chọn `ship`: sớm nhất), `racks/models.py` `DcDeviceType.model_key`, `routers/dc_assets.py` `_need_spend` / `_opex_detail` / `_audit`.
## Phạm vi
- Tạo `backend/app/dc_suggest.py`, `backend/tests/test_dc_suggest.py`. Sửa `dc_assets.py`, `dc_profile.py`, `routers/dc_assets.py`, `models.py`, `database.py`, đăng ký cột ở `shared/stored_text` (theo cách cuối `models.py`), test cũ gọi endpoint bị xoá, `api_client.js` (sinh lại), `frontend/js/views/dc_assets.js` (chỉ gỡ hai hộp thoại cũ + nút của chúng, xem mục 7).
- KHÔNG sửa: client nguồn dữ liệu, `capacity.py`, `core.js`, `.vibe/`, CLAUDE.md, docs. Không commit / push.
## Yêu cầu chi tiết
1. Cột `DcAsset.suggest_dismissed` Text nullable; thêm vào `additive`; kiểm JSON khi ghi. Nội dung `{field: [value…]}`.
2. `dc_suggest.build(db, today, spend_ok, now=None) -> list[dict]`: số truy vấn KHÔNG phụ thuộc số thiết bị. Mỗi dòng:
   `{id, deviceId, assetTag, serial, field, label, old, new, oldText, newText, sources: [mã], sourceText, conflict, selectable, note, dismissed}`.
   `field` ∈ kind, vendorId, serial, model, brand, acquiredOn (tên như `BULK_COLS` + model / serial); `old` / `new` = giá trị ghi (ngày = ISO, NCC = id, trống = null); `oldText` / `newText` = chữ hiển thị (tên loại, tên NCC, ngày dd/mm/yyyy).
   - Nguồn `keyword` (kind), `opex` (vendor, chỉ khi spend_ok), `zabbix` (bản theo lô của `_zabbix_devices`, một hàm dùng cho cả một thiết bị lẫn nhiều; vẫn qua `_proposals`), `ome`.
   - OME: chỉ thiết bị sổ chưa thanh lý, không phải thành phần, SN `usable_serial`, đúng MỘT dòng sổ chưa thanh lý và đúng MỘT `hw_device_state` mang service tag đó, nguồn có `last_ok_at` còn tươi (`zdev.is_fresh`). Đề xuất: `model` khi trống hoặc khác sau khi bỏ hoa thường / dấu / khoảng trắng / tiền tố "PowerEdge"; `brand` "Dell" khi trống; `acquiredOn` = ship date sớm nhất chỉ khi trống, `sourceText` "Ngày giao hàng Dell".
   - Dòng có `asset_key` bắt đầu `sn:` không được có đề xuất `serial`. Cắt theo `_LIMITS`.
   - Khử trùng theo (id, field, giá trị): gộp `sources`. Hai giá trị khác nhau cho cùng (id, field) → `conflict: true` trên cả hai.
   - `selectable` = false (kèm `note` tiếng Việt ngắn nói vì sao) khi conflict; khi ghi đè `model` / `serial` / `brand` đang có giá trị; hoặc khi model cũ khớp một `dc_device_type` mà model mới không khớp. Vẫn được duyệt riêng từng dòng.
   - `dismissed` = giá trị nằm trong `suggest_dismissed`.
3. `dc_suggest.write(db, changes, username)`: MỘT hàm ghi dùng cho apply, undo và `apply-measured`. `changes` = [(asset, field, new)]. Đổi serial phải cập nhật `serial_key` và chặn trùng SN với mọi dòng chưa thanh lý khác, kể cả trong cùng lô (lỗi `ImportError_` nêu thiết bị đang giữ; đọc DB một lần). Kiểm sau khi áp cả lô, để hai dòng đổi SN chéo nhau không bị báo nhầm. Gán kind thì `ensure_kinds`. Không đổi `asset_key`, `imported_at` (cả `apply-measured`). Đặt `updated_by`.
4. Route, đều `require_admin`, summary tiếng Việt ≤ 80 ký tự, đặt TRƯỚC các route `/{asset_id}`:
   - `GET /suggestions` → `{items, spend: bool, ownerProposals: n, runs: [{id, at, user, count, undone}]}`; `ownerProposals` = số đề xuất owner đang chờ (xem `owner_proposals`), `runs` = các lần áp trong 24 giờ, mới nhất trước, tối đa 10, `undone` khi đã có audit hoàn tác cho nó.
   - `POST /suggestions/apply` `{items: [{id, field, old, new}], dryRun}`: 1–500 mục, kiểm kiểu chặt, `dryRun` phải là bool, mặc định true. Dựng lại `build` ở máy chủ; mục nào không còn (id, field, old, new) trùng khớp → 409 với detail `{message, changed: [{id, field, deviceId}]}`, không ghi gì. Hai mục cùng (id, field) → 400. Có `vendorId` thì `_need_spend`. dryRun → `{count, devices, warnings}` với `warnings` từ `bulk_warnings`. Ghi → một audit `dc_assets.suggest_apply` `{"items": [[id, field, old, new]…]}` trong cùng transaction, trả `{updated, runId}` = id audit. Khoá các dòng `with_for_update` rồi so lại `old` với giá trị đang có trước khi ghi. `IntegrityError` → 409. `inbox.invalidate()`.
     Kiểm: audit detail có bị cắt độ dài ở `_audit` / cột không? 500 mục phải đọc lại được trọn vẹn để hoàn tác.
   - `POST /suggestions/undo` `{runId}`: audit đúng action, trong 24 giờ, chưa hoàn tác (khoá dòng audit để hai lần bấm không cùng chạy); có NCC thì `_need_spend`; chỉ trả ô còn đúng giá trị đã ghi, thiết bị đã xoá / đã thanh lý thì bỏ qua; trùng SN → 409; ghi audit `dc_assets.suggest_undo` `{runId, …}`; trả `{restored, kept}`.
   - `POST /suggestions/dismiss` `{items: [{id, field, new}], restore: bool}`: chỉ giá trị đang được đề xuất; ghi audit; giữ gọn theo D11; trả `{updated}`.
5. `dc_assets.plan()` (C-01 / D10): với dòng file đã khớp thiết bị, ô trống ở `brand`, `model`, `serial`, `acquiredOn` giữ giá trị ICO (đặt cạnh ngoại lệ asset tag; `serialKey` đi cùng `serial`). Ô có giá trị vẫn ghi đè.
6. Xoá `POST /kinds/apply-suggestions`, `/vendors/apply-suggestions`, `apply_vendor_suggestions`, `apply_kind_suggestions`; cập nhật docstring đầu router. Chuyển các ca test cũ đó sang endpoint mới, không bỏ ca nào còn ý nghĩa.
7. `dc_assets.js`: gỡ hai hộp thoại áp gợi ý; hai nút cũ thành liên kết `#/dcim/suggestions` (trang làm ở HD-2). Chạy `/tmp/venv/bin/python backend/scripts/gen_api_client.py`.
## Test (số liệu cụ thể)
Từng nguồn; hai nguồn trùng → một dòng hai nguồn; lệch → conflict; OME cũ quá hạn / hai máy cùng tag / hai dòng sổ cùng SN / thành phần → không có; `sn:` không đổi SN; 409 khi ô vừa đổi và không ghi gì; trùng SN; hoàn tác khi một ô đã sửa tiếp (kept = 1), hoàn tác lần hai bị từ chối, quá 24 giờ bị từ chối; bỏ qua rồi giá trị mới khác thì hiện lại; người không phải admin 403; không có quyền Chi phí thì không có NCC và apply NCC 403; nhập lại Excel ô trống giữ giá trị; số truy vấn của `build` với 5 và 40 thiết bị bằng nhau (kể cả có Zabbix).
## Tiêu chí hoàn thành
- [ ] `cd backend && /tmp/venv/bin/python -m pytest tests/test_dc_suggest.py -q` pass; mọi `tests/test_dc_*.py`, `tests/test_*zabbix*.py`, `tests/test_api_catalog.py`, `tests/test_frontend_api_usage.py`, `tests/test_config_backup*.py` pass (chia 3–4 tiến trình song song; không dùng -n)
- [ ] `/tmp/venv/bin/python -m pyflakes` sạch trên file đã sửa
## Bẫy
- `bulk_warnings` nhận diff khoá theo tên `BULK_FIELD`; dùng lại đúng dạng `{id, deviceId, removed, changes}`.
- SQLite test không ép FK và bỏ qua `FOR UPDATE`. Giờ trong DB là UTC naive.
- Code / comment tiếng Anh, ngắn; chữ người dùng thấy tiếng Việt có dấu.
