# Mục tiêu
Nguồn Zabbix chỉ đọc: biết VM / máy chủ nào đang được giám sát (host Zabbix bật, interface khớp IP), để đối soát VM cấp mới kiểm điểm "giám sát" và thẻ VM hiện "Zabbix".
# Ngoài phạm vi
Đọc item / trigger / problem / lịch sử số đo; acknowledge; trang Zabbix riêng (chỉ chip trạng thái nguồn + khối trên thẻ VM + quy tắc đối soát sau).
# Thiết kế (đề xuất — Gate 1)
- D1 `backend/app/monitoring/` (tên gói không trùng thư viện chuẩn): `zabbix.py` client JSON-RPC `api_jsonrpc.php`. Zabbix API mọi lệnh đều là POST → quy tắc 1 thêm ngoại lệ: CHỈ
  method trong whitelist `READ_METHODS = {"apiinfo.version", "host.get", "hostinterface.get", "hostgroup.get"}` (so chính xác, kiểm trước khi gửi); xác thực bằng API token
  (Zabbix ≥ 5.4: header `Authorization: Bearer` từ 6.4, trường `auth` cho bản cũ hơn — chọn theo `apiinfo.version`), không `user.login` / `user.logout`. Dùng `storage/http.py::JsonClient`
  với `allow` riêng (POST đúng path + body method trong whitelist), timeout, TLS verify / CA như nguồn khác, giới hạn kích thước trả về, phân trang bằng `limit` + lọc `hostid` tăng dần.
- D2 Dữ liệu: `zbx_source_state` (source_key, last_ok_at, error, version), `zbx_host` (source_key, hostid, host, name, status enabled/disabled, available/agent status, groups CSV,
  ips JSON, inventory serial / mac nếu có, first_seen, last_seen); thay theo nguồn trong một transaction (mẫu `ipam/collector.py`); IP → `net_iface` kind `zabbix` (đối soát dùng sau).
- D3 Nguồn: kind `zabbix` trong `sources.py` (URL, API token qua `secrets_box`, verify TLS, nhóm host lọc tuỳ chọn), `Settings.monitoring()`, `scheduler._sync_monitoring_task`,
  nhóm *Giám sát (Zabbix)* ở `source_status.py`, `orphans.py`, test kết nối = `apiinfo.version` + `host.get limit 1`.
- D4 DEMO (quy tắc 2): `demo_generator.py` host khớp VM demo (tên + IP), vài VM thiếu, 1 host disabled, 1 host không truy cập được.
- D5 Ghép VM: `cmdb/builder.py` gắn `attrs.zabbix` {monitored, status, available, hostid} cho CI VM (tên đầy đủ / ngắn > IP, đúng một ứng viên — mẫu `_endpoint`); thẻ VM hiện khối "Giám sát (Zabbix)".
- D6 Docs: mục nguồn Zabbix trong `docs/huong-dan-chi-tiet.md` (quyền tối thiểu: user role "User" chỉ đọc host groups cần thiết, API token), quy tắc 1 trong CLAUDE.md, bản đồ code.
- D7 Test: parser + whitelist (method khác bị chặn trước khi gửi), collector thay theo nguồn, ghép VM có số liệu.
# Task dự kiến
Z-01 client + whitelist + demo + models + collector + sources + scheduler + status (rủi ro Cao — nguồn dữ liệu, schema) · Z-02 ghép CMDB + thẻ VM + docs + CLAUDE.md.
