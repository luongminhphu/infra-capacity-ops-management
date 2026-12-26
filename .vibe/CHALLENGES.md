# VC-4, Gate 1 (26/12): BLOCK → nhận hết
- F1 [Blocker] pool gốc luôn có limit = sức chứa cluster → Accepted: bỏ pool có `parent` không phải ResourcePool.
- F2 [Major] DRS không tự động → Accepted: một dòng mỗi cluster, dòng VM chỉ khi khác cluster. F3 [Major] ngập cảnh báo → Accepted: X08 / X11 mức `info`.
- F4 [Major] đọc pool hỏng làm hỏng kiểm kê → Accepted: lời gọi riêng. F5 [Major] VM trùng tên → Accepted: `by_name`. F6 [Major] dữ liệu cũ → Accepted: 24 / 48 giờ.
- F7 `since` thay số lần · F8 bỏ phần lẻ, bỏ cluster một host · F9 lời văn → Accepted.
# VC-4, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] Kế hoạch nâng cấp giấu dòng thông tin rồi nói "không thấy VM nào bị giữ lại" → Accepted: hiện mọi dòng VM bị giữ lại.
- F2 luật trỏ nhóm host rỗng → Accepted: bỏ luật. F3 cluster chưa đọc làm X08 / X11 tự đóng → Accepted: tạm dừng, có log. F5 X02 theo dữ liệu cũ → Accepted.
- F4 pod cũ khởi động lại giữa lúc rollout thêm lại CHECK v5 → giữ mẫu cũ, ghi bước kiểm trong PR. Q2 host standby / quarantine → không xét luật. Q3 tên vCLS cũ → Accepted.
