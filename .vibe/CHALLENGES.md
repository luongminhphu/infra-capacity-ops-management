# Gate 1 (plan) — 2026-11-27
## C-01 [Major] Sophos server = endpoint + P01 đếm lẫn VDI, phụ thuộc trạng thái rule
- Quyết định: Accepted → T-01. Tính từ `classified` trừ tập VM đã ghép agent (`endpoint.service._vm_cis`): windows_server + linux (VM bật, bỏ appliance) → server; windows_client → computer. P01 chỉ tham chiếu.
## C-02 [Major] Khử trùng Windows client
- Quyết định: Accepted → T-01. Chỉ đếm Sophos computer chưa ghép VM và còn sống (last_seen ≤ 7 ngày, dùng `STALE_DAYS`); hostname trùng nhiều endpoint → gaps + confidence low. VM client đếm VM bật (ghi basis).
## C-03 [Major] Bare-metal Windows Server bị sót
- Quyết định: Accepted → T-01. Đếm physical_server không có host ảo hoá chạy trên, attrs.os chứa windows → gaps "chưa tính, ≥ 16 core / máy".
## C-04 [Major] Phạm vi lệch
- Quyết định: Accepted. Bỏ tham số vCenter, trang luôn toàn tổ chức.
## C-05 [Major] Sai router / feature
- Quyết định: Accepted → T-02/T-03. Endpoint ở `router` thường (Kiểm kê), `exports.py` feature None, nhóm báo cáo Kiểm kê-ngoài-License (đặt nhóm "Hệ thống & Owner"? → chọn nhóm Capacity? Quyết: nhóm "Sức khoẻ & cấu hình hạ tầng" không hợp; dùng nhóm License nhưng không ẩn? → đặt thẻ ở nhóm Capacity đầu trang). entitled/shortfall = None khi feature license tắt. Tab sub `summary`, giữ `inventory` mặc định.
## C-06 [Major] Demo không có computer (quy tắc 2)
- Quyết định: Accepted → T-01: thêm 3 computer demo (1 khớp VM Win10, 1 vật lý Windows, 1 macOS); kiểm test P05 cũ.
## C-07 [Minor] SQL khớp nhầm mysql/postgres
- Quyết định: Accepted nếu Q1 = heuristic: token mssql / sqlserver / sql đứng riêng, chỉ VM windows_server, làm chẵn pack 2, test ca âm.
## C-08 [Minor] Hiệu năng
- Quyết định: Accepted: không gọi endpoint.report; `_vm_cis` + 1 truy vấn; build gọi 1 lần / request.
## Câu hỏi
- Q-A "máy chủ vật lý": CI physical_server active làm số chính, tách host ảo hoá / bare-metal; OME, DC asset hiện cạnh làm đối chiếu (Opus quyết).
- Q-B VDI: đơn vị "số máy (ước tính)", ghi chú VDA theo user/thiết bị — hỏi người dùng cùng Q1.
## Trả lời người dùng (2026-11-28)
- Không dùng VDI → Windows client = Sophos computer Windows còn sống (≤ 7 ngày, chưa ghép VM). VM windows_client nếu có chỉ đưa vào gaps.
- Mở rộng khai báo quyền sử dụng: thêm Sophos server / computer, Windows client, SQL Std / Ent vào LicenseEntitlement (product là String(32), không CHECK → không đổi schema; thêm metric `device`).
- SQL Server: người dùng hỏi Sophos có đọc được ứng dụng cài không → chờ quyết định (xem Q-SQL).
# Gate 1 vòng 2 — 2026-11-28 (vòng cuối)
## C-09 [Blocker] Edition SQL không có trong tên chương trình; SSMS / driver bị đếm
- Quyết định: Accepted → T-01/T-02. Chỉ nhận mục engine (`Microsoft SQL Server <năm>[ R2] (64-bit|32-bit)?`), loại trừ tường minh (Management Studio, Native Client, ODBC, OLE DB, Setup, VSS Writer, Browser, Compact, LocalDB, Language Service, Express, Developer, Report Builder). Express / Developer nếu xuất hiện trong tên → miễn phí, bỏ. Một dòng "SQL Server (chưa rõ edition)", confidence low; entitlement sql_std + sql_ent cộng so với tổng; ghi giới hạn.
## C-10 [Major] XDR tách khỏi read(), cô lập mọi lỗi → Accepted T-01 (sau store+commit endpoint, try/except Exception riêng, trần poll 120 s/nguồn, không mở transaction khi chờ).
## C-11 [Major] Nhịp ngày theo lần THỬ, thay ep_software theo tenant thành công → Accepted T-01.
## C-12 [Major] Mẫu số máy có dữ liệu → Accepted: lưu tập endpoint có ≥ 1 dòng windows_programs (bảng ep_software dòng product='_reported' hoặc cột riêng) → "N / M máy Windows có dữ liệu".
## C-13 [Major] allow so bằng (host region_ok + path ==), chặn live-discover / cancel / host giả → Accepted T-01 + test.
## C-14 [Major] Metric ràng theo product (ALLOWED_METRICS), trả về /entitlements cho form → Accepted T-02/T-04.
## C-15 [Minor] Product mới lọt assess → Accepted: lọc ents theo PRODUCT của assess trước khi truyền vào.
## C-16 [Minor] Scope / valid_to → Accepted: product mới cấm scope; summary bỏ dòng valid_to đã qua (ghi gaps).
## C-17 [Minor] ep_software mồ côi → Accepted: summary join ep_endpoint còn sống.
## Q (role Read-Only có gọi được XDR không) → Deferred: báo người dùng, cần thử trên tenant thật; 403 được cô lập.
# Gate 2 T-01 — 2026-11-28
## C-18 [Major] office / visio / project khớp tiền tố → đếm thành phần miễn phí → Accepted T-01b (mẫu bộ sản phẩm + danh sách loại trừ + test âm).
## C-19 [Major] Tên cột Data Lake chưa kiểm → Accepted T-01b: khi run không succeeded, đưa trường lỗi Sophos (cắt ≤ 300 ký tự, không token) vào log + software_note.
## C-20 [Major cho T-02] Nhiều dòng / endpoint → Accepted: đã nhắn T-02 đếm DISTINCT endpoint; SQL 2017 + 2019 cùng máy = 1 máy.
## C-21 [Minor] Deadline không cứng; tenant cuối bị bỏ → Accepted T-01b: kiểm deadline trước mỗi POST / trang; tenant có dữ liệu cũ nhất đọc trước.
## C-22 [Minor] Sync thủ công bị nhịp 24 h chặn → Accepted T-01b: `force` từ nút đồng bộ admin (routers/sources.py fam endpoint, như itsm).
## C-23 [Minor] Vặt: LIKE tiền tố 'Microsoft %'; hết MAX_PAGES còn nextKey → lỗi; bỏ SQL_FREE (code chết); region fullmatch; 404 ở status/results ≠ "chưa có XDR"; docstring endpoint/__init__.py → Accepted T-01b.
## Q1 (ARP engine khi chỉ cài client tools) / A1–A3 → Deferred: cần tenant thật; ghi vào docs + báo người dùng.
# Gate 2 T-02 — 2026-11-28
## C-24 [Major] sophos_server đếm đôi agent chưa ghép VM → Accepted T-02b: demand dạng khoảng min = srvVms + max(0, unmatched − missing), max = srvVms + unmatched; status theo _status(min, max) → insufficient_data; gaps + confidence low khi unmatched > bareMetal. (Q1: demand = mục tiêu phủ 100 % VM máy chủ — đúng yêu cầu người dùng "đạt bao nhiêu %, từ đó tính license cần".) Builder ghi đè attrs.sophos → Deferred (ngoài phạm vi, ghi LOG).
## C-25 [Major] Không bao giờ insufficient_data → Accepted T-02b: SQL khi chưa có XDR → demand None; sql_phys > 0 hoặc reported < windowsEndpoints → insufficient_data (nếu chưa shortfall).
## C-26 [Minor] Agent ghép VM ngoài srvVms bị bỏ → Accepted: cộng vào demand (min & max), ghi basis.
## C-27 [Minor] O(n²) `in` trên list Row → Accepted.
## C-28 [Minor] Vặt → Accepted: đọc EpSourceState 1 lần; gaps legacy VMware khi có; runs_on bỏ host retired; license_on False lọc gaps nhắc entitlement; gaps bareMetalWindows chỉ từ OME (A1). Deferred: khoá source_key+endpoint_id, host import platform None, valid_to của assess.
