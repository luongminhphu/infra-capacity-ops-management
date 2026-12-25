# BD-1: biểu đồ Điều hành và Capacity
# Mục tiêu
Người đọc thấy ngay cluster nào yếu vì mảng nào, cluster nào không chịu được mất 1 host, và khi nào hết công suất. Mẫu đã duyệt: thẻ 25/12/2026 19:09, ảnh `1-dieu-hanh.png`, `2-capacity.png`, `5-dien-thoai.png`.
# Ngoài phạm vi
Đổi công thức, ngưỡng, API, schema; Backup và Ngân sách (đợt 2); 10 trang còn lại (đợt 3); PDF / Excel; thêm thư viện.
# Ràng buộc & quyết định
- D1 Chỉ sửa frontend. Mọi số lấy từ hàm / API có sẵn: `api.healthScore.report`, `buildClusterRows`, `evaluateHaHeadroom` + `capHa`, `hostScopeRows`, `/api/dashboard/executive` (`trend.trend`, `trend.forecast`).
- D2 Ma trận điểm sức khoẻ thay hai bảng ở `health_score.js`. Cột dựng từ `d.available` (trọng số `d.weights`), nhãn cột dùng nguyên `label` của backend, không rút "Capacity & storage" thành "Dung lượng". Độ đậm theo điểm trừ / trọng số: 0 = ô trung tính, còn lại ≤ 0,2 · 0,4 · 0,6 · 0,8 · 1 → nấc 1–5. Cột cuối: điểm + pill mức chung (`execClusterLevel`). Dòng phụ: "Điểm trừ theo sự kiện đang mở, không phải % overcommit". Lọc cluster theo vCenter đang chọn như `execScoreVerdict`, giữ chỉ số gốc `i` cho `data-hs-open`.
- D3 Ma trận là `<table>` thật có `th scope`, nên không cần "Xem bảng" riêng. Mỗi dòng một nút mở hộp thoại phân rã có sẵn. Giữ 5 dòng đầu + cluster không chịu được mất 1 host + "Xem thêm", `data-scroll-to`; xu hướng 90 ngày xem trong hộp thoại. Theo cluster hiện sẵn, Theo hệ thống vẫn gập.
- D4 Token `--chart-seq-ink-1…5` cho hai theme, mỗi cặp ≥ 4,5 : 1. Chữ đậm phải gần đen (nấc 3 tối `#4580D4`: trắng chỉ 3,97). Ghi MASTER §8 + `DESIGN.md`, chạy `/impeccable document`.
- D5 Khối "Khi mất 1 host" đứng trước bảng Phân bổ theo cluster, thay biểu đồ "10 host dùng nhiều nhất". Mỗi dòng tự vẽ chỉ số xấu hơn của cluster đó khi mất 1 host (không có nút CPU / RAM), ghi tên chỉ số, và ghi chỉ số còn lại bằng chữ. Vòng rỗng = hiện tại, chấm đặc = khi mất 1 host, chấm xám = từng host, cùng một chỉ số. Pill = cùng mức với bảng (mức xấu hơn của hiện tại và N+1), tính một lần dùng chung.
- D6 Trục 0 tới max(110, giá trị lớn nhất làm tròn lên 10), trần 200; vượt trần thì chấm nằm ở mép, số thật ghi bên phải. `Infinity` ghi "hết chỗ". Cluster 1 host: vẽ hiện tại, ghi "chưa đủ host". Xếp nặng trước, 5 dòng + "Xem thêm" (mọi cluster không chịu được mất 1 host luôn hiện).
- D7 Phạm vi như bảng cluster; chọn một host thì chỉ còn cluster của host đó nhưng chấm lấy mọi host của cluster (không dùng `hostScopeRows`). Chấm chỉ để nhìn (`aria-hidden`). Mỗi dòng một điểm focus mở danh sách host có liên kết (dùng lại `.hu-list`). Bỏ cột "Mất 1 host (N+1)" của bảng vì khối trên đã có đủ số. Khi lọc owner, ghi chú như phần N+1 hiện có.
- D8 Dự phóng chỉ cho RAM: ngưỡng RAM trùng công suất vật lý khi mức overcommit cho phép là 1,0. CPU vẽ đường đo được làm nền, không có mốc chạm. Trục Y không cắt ở 100 (CPU có thể trên 100 %). Không vẽ dải THEO DÕI. Khác mẫu ở điểm này. Khi `ramOvercommitMax` khác 1, tiêu đề vẫn nói "RAM vật lý", không nói "ngưỡng".
- D9 `execProjection` là nguồn duy nhất cho tiêu đề và nét đứt; bỏ hai thẻ `#execForecastCpu/Ram`. Nét đứt nối điểm cuối tới 100 % tại `daysTo100Pct` của backend. Vẽ khi lịch sử trải ≥ 30 ngày và mốc ≤ 12 tháng. Tách ca: đã ≥ 100 %; đi ngang / giảm; xa hơn 12 tháng; chưa đủ lịch sử. Trục X tuyến tính theo ngày, nhãn tháng/năm.
- D10 Xu hướng tính toàn tổ chức. Đang lọc vCenter hoặc owner thì tiêu đề bắt đầu bằng "Toàn bộ vCenter:" và khối gập. Không lọc và có mốc trong 12 tháng thì mở sẵn. Còn lại gập.
- D11 Tiêu đề ma trận nêu sự kiện nặng nhất, tiêu đề khối Capacity nêu số cluster không chịu được mất 1 host; có câu dự phòng khi không có vấn đề. Mức dùng đúng 4 chữ MASTER.
- D12 Ba cách tính mốc (kịch bản giả định ở thẻ đề xuất, chênh lệch đầu cuối ở phần lịch sử, hồi quy ở đường mới): dòng dưới tiêu đề ghi cách tính của đường mới và nói vì sao khác hai chỗ kia. Không sửa chữ của PDF.
- D13 Gom điều kiện "không chịu được mất 1 host" về một helper trong `capacity.js`, thay các bản lặp ở `executive.js`, `health_score.js`, `history.js`, giữ kết quả cũ.
# Tiêu chí hoàn thành
- [ ] Test node cho hàm thuần `hsMatrix`, `capStrip`, `execProjection` với số cụ thể (thiếu thành phần, Infinity, 1 host, > 200 %, lịch sử 29 / 30 ngày, mốc 11 / 13 tháng, RAM ≥ 100 %, CPU 200 %)
- [ ] `python -m pytest tests -q` pass; `node --check` sạch; `ui_audit.js` ở 1440 + 390, sáng + tối: không cuộn ngang, không lỗi JS
- [ ] Đo tương phản 10 cặp chữ / nấc ≥ 4,5
- [ ] Bàn phím: tới được từng dòng ma trận và từng dòng cluster, mở được danh sách host
- [ ] Ảnh trước / sau; `docs/huong-dan-chi-tiet.md`, `docs/huong-dan-su-dung.md`, MASTER §8, `DESIGN.md` và `pages/dieu-hanh.md` cập nhật
# Hoãn
- Cluster Proxmox / Nutanix trong môi trường hỗn hợp hiện 0 ở thành phần không đo: lỗi có sẵn của backend điểm sức khoẻ, làm khi sửa cách tính điểm.
- Cách tính điểm khi một snapshot cũ kéo nhiều cluster (LZ Mở 2): chờ anh Phú, không chặn ma trận.
- Độ dốc dự báo tính theo số mẫu, không theo ngày: có sẵn ở backend, ngoài phạm vi (không đổi công thức).
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | Ma trận điểm sức khoẻ + token chữ (`health_score.js`, `tokens.css`, `modules.css`) | — | TB | todo |
| T-02 | Khối mất 1 host (`capacity.js`, `index.html`, `modules.css`) | T-01 (chung CSS) | Cao (số capacity) | todo |
| T-03 | Đường dự phóng (`executive.js`, `index.html`) | T-02 | TB | todo |
| T-04 | Tài liệu, ảnh, ui_audit, Gate 2, /simplify, /security-review, PR (chờ anh Phú duyệt) | T-03 | — | todo |
