# CHALLENGES
## KT Gate 1 (0 Blocker, nhận cả)
- F1 wasm trong worker trên WebKit chưa chứng minh → đã thử WebKitGTK 2.52 + Chromium: worker mang CSP riêng thì chạy, không mang thì bị chặn; lỗi worker thì báo nhập tay, không treo.
- F2 CSP theo đường dẫn → rẽ trong middleware, cả 304 và `?h=`, có test; tên vendor kèm phiên bản.
- F3 mã lạ gồm cả P/N, MAC → chỉ mã mà nguồn đồng bộ biết mới tính là lạ, còn lại gập riêng.
- F4 khớp từng phần dễ nhận nhầm → cả chuỗi trước, phần sau chỉ so SN; trùng SN trên hai máy đang dùng thì không tự chọn.
- F5 lượt dở cũ / của người khác, lưu khi còn thiếu → hỏi trước; máy chủ tính lại lúc lưu; tích tay chỉ nhận máy của tủ.
- F6–F8 giới hạn mã, vòng đời camera, cột additive, không ghi `updated_by` → làm đủ.
