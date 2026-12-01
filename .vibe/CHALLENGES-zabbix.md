# Gate 1 — PLAN-zabbix (Fable, 01/12): BLOCK → đã xử lý
- F1/F2 Blocker net_iface kind zabbix (CHECK cũ + family sai) → Accepted: KHÔNG ghi net_iface trong PR này; IP chỉ trong zbx_host.ips (JSON). Family monitoring thêm khi quy tắc cần.
- F3 Major phân trang → Accepted: host.get output hostid (toàn bộ id) rồi lô hostids 500, trần số lô.
- F4 Major whitelist → Accepted: JsonClient giữ nguyên; allow = POST + path == apiPath; `zabbix.call(method, params)` duy nhất, READ_METHODS frozenset {apiinfo.version, host.get}, params dict, body do hàm tự dựng (không batch); test opener không bị gọi khi method ngoài whitelist.
- F5 Major lộ secret → Accepted: output tường minh (hằng số), cấm "extend", inventory chỉ serialno_a / macaddress_a; lỗi JSON-RPC cắt ngắn, không chứa token.
- F6 Major xác thực → Accepted: apiinfo.version không kèm xác thực; ≥ 6.4 Bearer, 5.4–6.2 trường auth (so tuple số); < 5.4 báo lỗi rõ. Chủ sản phẩm: chạy 6.0 / 6.4 / 7.x → hỗ trợ 6.0+ (5.4 vẫn đi nhánh auth). selectHostGroups (≥ 6.2) / selectGroups (< 6.2). Fixture 6.0 / 6.4 / 7.0 / 7.2.
- F7 Major ghép VM → Accepted: dùng lại endpoint/match.match() (mở rộng nhận nhiều tên: host, name, dns); ghép chỉ IP khi main=1, useip=1, IP duy nhất, ngoài noise → confidence medium; attrs.zabbix có matchedBy / confidence; gộp theo VM.
- F8 Major rỗng xoá sạch → Accepted: nguồn thật 0 host = lỗi, giữ dữ liệu cũ; test kết nối báo lỗi khi rỗng; family "monitoring" trong source_status để quy tắc tạm dừng.
- F9 Minor → Accepted: bỏ lọc nhóm host, bỏ last_seen, first_seen theo mẫu Sophos, groups JSON + stored_text.
- F10 Minor available ba mức ok / lỗi / không rõ → Accepted.
- F11 Minor → Accepted: quy tắc 1 CLAUDE.md trong Z-01; apiPath dùng _API_PATH_RE; tên host vào ai_platform._source_names; credential_expires; docs role API allowlist; mục tiêu chỉ VM (máy chủ vật lý ngoài phạm vi).
- Chủ sản phẩm (01/12): phiên bản 6.0 / 6.4 / 7.x; "đang giám sát" = host bật bất kỳ (kể cả host discovery vCenter, maintenance vẫn tính); Zabbix CHỈ HTTP → cho phép scheme http riêng nguồn Zabbix (mặc định https), giao diện cảnh báo "token gửi dạng rõ" — rủi ro chủ sản phẩm chấp nhận.
- A5 attrs.zabbix.available đổi liên tục làm CI ghi lại mỗi vòng → không đưa available vào attrs; đọc từ zbx_host khi dựng thẻ.

# Gate 2 — Z-01 (Fable, 01/12): PASS WITH CONCERNS → Z-01b
- F1 Major http + proxy môi trường → Accepted: client Zabbix không dùng proxy môi trường (tuỳ chọn `proxy=False` trên JsonClient → ProxyHandler({})), test.
- F2 Minor lô chi tiết rỗng xoá sạch → Accepted: kiểm 0 host sau vòng lô.
- F3 Minor parser gãy → Accepted: bỏ qua phần tử sai kiểu / thiếu hostid; result không phải list → MonitoringError.
- F4 Minor token có khoảng trắng → Accepted: strip; ký tự điều khiển → MonitoringError.
- F5 Minor demo VIP → Accepted: VIP mang IP của VM bị bỏ; 1 host có serial / mac.
- F6 Minor test → Accepted: allow từ chối, redirect, proxy, < 5.4 không gửi token, 6.2 (auth + selectHostGroups).

# Gate 2 — Z-02 (Fable, 01/12): PASS WITH CONCERNS (không chặn PR #250)
- F1/F2 Minor → nâng Major cho PR đối soát VM cấp mới (đọc attrs.zabbix.monitored): ghép chỉ IP + host bad không tính monitored / tag trung tính; IP duy nhất chỉ tính host enabled; nạp NIC VM từ net_iface như _endpoint; bỏ macs nếu không nạp. → làm trong PR provision-check (task V-00).
- F3 Minor order_by ZbxHost(source_key, hostid) → V-00.
- F4 Minor cổng 80 chỉ khi kind zabbix, so sau lower() → V-00.
- F5 Minor bỏ groups, monitored tính từ rows → V-00.
