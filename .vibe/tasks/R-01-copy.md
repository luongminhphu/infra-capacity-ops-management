# R-01: Bộ chữ báo cáo Capacity (copy deck) — nguồn chữ DUY NHẤT cho R-02..R-04
Người dùng 30/11: đổi chữ ngay trong `_management_brief` (web Điều hành đổi theo). Giữ khoá / cấu trúc trả về. `{x}` = biến có sẵn trong code (giữ định dạng vi-VN qua `fmt_int` / `vn_num` / `fmt_pct`). Mỗi chuỗi có khoá `[K…]` để test đối chiếu (test dùng chuỗi ổn định, không cần khoá trong code).

## 0. Văn phong
- Một câu một ý, ≤ ~20 từ. Mở đầu việc cần làm bằng động từ. Không ngoặc lồng ngoặc. Không "—" nối hai mệnh đề dài.
- Bản Điều hành (PDF trang 1–2 + web Điều hành + brief) KHÔNG dùng: overcommit, headroom, right-size, footprint, finding, pCPU, idle, over-provision, policy. Thay:
  | Từ cũ | Bản Điều hành | Bản Kỹ thuật (giữ thuật ngữ, giải thích một lần trong "Đọc báo cáo này") |
  |---|---|---|
  | overcommit | mức chia sẻ (CPU / RAM) | overcommit (mức chia sẻ) |
  | % ngưỡng | mức dùng (so với giới hạn cho phép) | % ngưỡng |
  | headroom / dư địa | còn chứa thêm | headroom |
  | N+1 | chịu được mất 1 máy chủ | N+1 |
  | host | máy chủ | host |
  | VM idle | VM không hoạt động | VM idle |
  | right-size / over-provision | giảm cấu hình cho vừa / cấp dư | right-size / over-provision |
  | finding / mã đối soát | điểm cần xử lý / mã tra cứu | finding / mã đối soát |
  | System Owner | chủ hệ thống | System Owner |
  | vCPU | CPU ảo | vCPU |
  | cluster | cụm máy chủ (lần đầu: "cụm máy chủ (cluster)"), sau đó "cụm" | cluster |
- Giữ nguyên: CPU, RAM, VM, Storage, tên cluster / vCenter (dữ liệu).

## 1. `_management_brief` — headline (theo `health_cls`)
- [H-crit] `{binding} đã vượt giới hạn cho phép. Cần duyệt mở rộng ngay trong quý này.`
- [H-bad] `{binding} đã chạm giới hạn ({binding_pct}%). Cần duyệt kế hoạch mở rộng trong quý này.`
- [H-warn] `Vẫn an toàn, nhưng {binding} đã dùng {binding_pct}% giới hạn. Nên đưa mở rộng vào ngân sách kỳ tới.`
- [H-ok] `Hạ tầng ổn định, còn chỗ. Kỳ này chưa cần mua thêm máy chủ.`
- [H-hot] (có đề xuất "cao" khi tổng thể ok / warn) `Nhìn chung {health_word_lower}, nhưng cần xử lý: {title1}; {title2}.`

## 2. `points` (tóm tắt 30 giây)
- [P-state] `Trạng thái: {health_word}. CPU dùng {cpu}%, RAM dùng {ram}% giới hạn cho phép.` (+ khi có Storage: `, Storage {st}%`; không có Storage: thêm câu riêng ở chân thẻ, không trong point)
- [P-fit] `Còn chứa thêm khoảng {fit} VM cỡ trung bình. {binding} sẽ hết trước.`
- [P-run] `Nếu nhu cầu tăng 10% mỗi quý, {binding} chạm giới hạn sau {runway}.`
- [P-ha] `{ok}/{n} cụm vẫn chạy được khi mất 1 máy chủ.` + khi có lỗi `Chưa đạt: {names}.`
- [P-rec] `Thu hồi {count} VM không hoạt động sẽ trả lại {vcpu} CPU ảo và {ram} GB RAM.`

## 3. Đề xuất (`add(...)`: title · meaning · action · impact · decision · timeframe)
1. [R-over] (pct ≥ 100)
   - title `{label} vượt giới hạn cho phép`
   - meaning `Máy ảo đang dùng {label} gấp {oc} lần phần cứng, quá mức tối đa {oc_max} lần.`
   - action `Bổ sung {need}. Trước mắt thu hồi VM không dùng và dời bớt tải.`
   - impact `Ứng dụng có thể chậm giờ cao điểm. Hỏng 1 máy chủ sẽ không còn chỗ chạy lại.`
   - decision `Duyệt ngân sách bổ sung {label}.` · timeframe `Quý này`
2. [R-near] (80 ≤ pct < 100)
   - title `{label} đã dùng {pct}% giới hạn, chạm mức tối đa sau {runway}`
   - meaning `Với mức tăng 10% mỗi quý, {label} sẽ hết chỗ sau {runway}.`
   - action `Đưa máy chủ / {label} vào ngân sách kỳ tới. Chủ hệ thống chuẩn bị cấu hình và báo giá.`
   - impact `Mua sắm và lắp đặt mất 8–12 tuần. Mua muộn thì phải chạy quá tải trong lúc chờ.`
   - decision `Đồng ý chủ trương mở rộng {label}.` · `1–2 quý tới`
3. [R-storage] title `Storage đã dùng {pct}% dung lượng, sắp đầy` · meaning `Các datastore đã dùng {pct}% dung lượng cấp.` · action `Dọn snapshot cũ, rà VM cấp thừa. Vẫn thiếu thì mua thêm dung lượng.` · impact `Datastore đầy sẽ làm VM dừng bất ngờ.` · decision `Duyệt mua thêm dung lượng nếu sau khi dọn vẫn thiếu.` · `Quý này`
4. [R-cluster] title `{n} cụm đang quá tải: {names}` · meaning `Các cụm {names} đã ở mức cảnh báo trở lên. Các cụm khác vẫn an toàn.` · action `Ưu tiên máy chủ mới cho các cụm này, hoặc dời VM sang cụm còn trống.` · impact `Ứng dụng trên các cụm này dễ chậm hơn phần còn lại.` · decision `Đồng ý ưu tiên máy chủ cho {n} cụm này.` · `Quý này`
5. [R-ha] title `{f}/{n} cụm không chịu được mất 1 máy chủ ({names3})` · meaning `Nếu 1 máy chủ trong cụm {names} hỏng hoặc bảo trì, các máy còn lại không đủ chỗ cho mọi VM.` · action `Thêm 1 máy chủ dự phòng cho mỗi cụm, hoặc giảm tải bằng thu hồi / dời VM.` · impact `Chỉ một sự cố phần cứng cũng có thể làm gián đoạn dịch vụ.` · decision `Duyệt máy chủ dự phòng cho {f} cụm.` · `Trong 1 quý` · ref_note `Cụm: {names} — chi tiết ở phần "Chịu được mất 1 máy chủ" của Báo cáo Kỹ thuật`
6. [R-crit] (R-C8: chỉ đổi chữ, giữ priority "tb") title `{n} điểm vượt ngưỡng chờ xử lý` · meaning `Gồm: {kinds}. Phần lớn xử lý bằng thao tác vận hành, không cần mua sắm.` · action `Chủ hệ thống xử lý theo mã tra cứu, báo kết quả kỳ tới.` · impact `Để lâu sẽ thành rủi ro hiệu năng và chi phí.` · decision `Không cần ngân sách. Theo dõi tiến độ.` · `2–4 tuần`
   - `{kinds}` ở bản Điều hành dùng nhãn thường theo `type` (mục 5), không dùng `typeLabel` của capacity.py.
7. [R-reclaim] title `{count} VM không dùng vẫn giữ {vcpu} CPU ảo và {ram} GB RAM` · meaning `Các VM này không hoạt động hoặc đã tắt lâu{equiv}.` (`equiv` = ` — bằng khoảng {x} máy chủ`; BỎ câu "% dư địa RAM" — R-C2) · action `Hỏi lại chủ ứng dụng, rồi thu hồi trước khi mua thêm.` · impact `Vẫn tốn license, backup cho thứ không dùng, và phải mua sớm hơn cần thiết.` · decision `Đồng ý chủ trương thu hồi VM không dùng.` · `Trong 1 tháng`
8. [R-overprov] title `{n} VM được cấp nhiều hơn mức dùng thật` · meaning `Các VM này được cấp nhiều CPU ảo nhưng dùng rất ít, làm hạ tầng trông đầy hơn thực tế.` · action `Giảm cấu hình cho vừa, cùng chủ ứng dụng.` · impact `Có thể phải mua sắm sớm hơn nhu cầu thật.` · decision `Không cần ngân sách. Ủng hộ giảm cấu hình.` · `1–2 tháng`
9. [R-ok] title `Còn chỗ, chưa cần mua thêm máy chủ` · meaning `CPU ({cpu}) và RAM ({ram}) còn xa giới hạn. Còn chứa thêm khoảng {fit} VM cỡ trung bình.` · action `Theo dõi theo quý. Xem lại sau {runway} ({binding}).` · impact `Chưa có rủi ro đáng kể.` · decision `Kỳ này chưa cần quyết định đầu tư.` · `Quý sau`
- [D-line] có quyết định: `{n} việc cần duyệt: {d1}; {d2}; {d3}.` · không có: `Kỳ này không có quyết định đầu tư. Việc còn lại do chủ hệ thống từng cụm xử lý.`
- `_runway_phrase`: giữ cách tính, đổi chữ: `đã chạm giới hạn` / `chưa tới 1 tháng` / `hơn 3 năm` / `khoảng {m} tháng (≈ {quý})`.

## 4. Thẻ số (`stats`, 4 thẻ — bỏ thẻ "Vượt ngưỡng" khỏi thẻ, R-C4/A4; số này còn ở donut trang 2)
- [S-fit] label `Còn chứa thêm` · value `~{fit} VM` · sub `{binding} hết trước`
- [S-run] label `Chạm giới hạn` · value `~{m} tháng` / `đã chạm` / `hơn 3 năm` / `không tăng` · sub `≈ {quý} · giả định tăng 10%/quý`
- [S-ha] label `Mất 1 máy chủ` · value `{ok}/{n} cụm ổn` · sub `vẫn đủ chỗ cho mọi VM` (khi có cụm lỗi: sub `{f} cụm không đủ chỗ`)
- [S-rec] label `Thu hồi được` · value `{count} VM` · sub `≈ {host_equiv} máy chủ · {vcpu} CPU ảo · {ram} GB RAM` (bỏ phần máy chủ khi < 0,3)
- Web Điều hành nếu đang lặp `stats` thì nhận 4 thẻ này (kiểm `executive.js`).

## 5. Nhãn điểm cần xử lý theo `type` (CHỈ bản Điều hành PDF; không sửa capacity.py)
`vm_idle` VM không hoạt động · `vm_off` VM tắt lâu · `vm_overprovision` VM cấp dư CPU · `host_cpu` Máy chủ dùng CPU cao · `host_ram` Máy chủ dùng RAM cao · `overcommit_cpu` Cụm chia sẻ CPU quá mức · `overcommit_ram` Cụm chia sẻ RAM quá mức · khác: `typeLabel` gốc. Cột "Chỉ số" (metric có "overcommit") → bỏ khỏi bảng 5 dòng của bản Điều hành; thay bằng cột "Cụm".

## 6. Bản Điều hành PDF — tiêu đề, chú thích
- Trang 1 tiêu đề lớn giữ `Báo cáo Vận hành — Capacity Ops` (R-C9). Dòng phụ: `Tóm tắt cho lãnh đạo · {phạm vi} · {ngày}`.
- [E-blocks] mục `Hạ tầng hôm nay` · chú thích `Mỗi khối là một cụm máy chủ. Thanh cho biết CPU và RAM đã dùng bao nhiêu so với giới hạn cho phép.` · khối: tên cụm (+ ` · {vCenter}` khi trùng tên), `{h} máy chủ · {v} VM`, hai thanh CPU / RAM có số %, `level_pill`, dòng đỏ khi N+1 lỗi: `Không chịu được mất 1 máy chủ`. Ô gộp: `+{n} cụm an toàn khác (cao nhất {x}%)`.
- [E-time] mục `Khi nào cần mua thêm` · chú thích `Giả định nhu cầu tăng đều mỗi quý — để lập ngân sách, không phải dự báo từ lịch sử.` · nhãn mốc `Hôm nay`, `Hạn đặt hàng` (= chạm − 3 tháng; chú thích nhỏ `mua và lắp đặt mất khoảng 3 tháng`), `Chạm giới hạn`; 3 dòng kịch bản `Tăng chậm (5%/quý)` · `Tăng vừa (10%/quý)` · `Tăng nhanh (20%/quý)`; điểm ngoài trục: `sau 3 năm`; đã chạm: câu `{binding} đã chạm giới hạn. Cần mở rộng ngay.`
- Trang 2 [E-dec] mục `Cần anh/chị quyết` · mỗi thẻ: tiêu đề (title), dòng `Vì sao:` (meaning), dòng `Đề nghị duyệt:` (decision), `Thời hạn:` (timeframe), ô `Ý kiến / ký duyệt`. Thẻ "info" (R-ok) không có ô ký. Không có quyết định: `Kỳ này không có việc cần duyệt.`
- [E-where] mục `Tài nguyên đang được dùng thế nào` · 2 thanh (CPU ảo, RAM) xếp chồng: `Đang dùng` · `Thu hồi được` (chỉ VM đang bật không hoạt động, nằm TRONG "đang dùng" — vẽ là phần tô sọc của "đang dùng") · `Còn trống` = giới hạn − đang dùng. Dòng dưới: `Thêm {n} VM đã tắt giữ {vcpu} CPU ảo / {ram} GB RAM — trả lại khi xoá.` (R-C2)
- [E-trend] mục `12 tháng qua` · không có lịch sử: ẩn cả mục (Q3).
- [E-owner] mục `Việc của chủ hệ thống` · donut `{n} điểm cần xử lý` + 5 dòng đầu (Mã tra cứu · Đối tượng (+ IP nếu VM) · Cụm · Loại (nhãn mục 5)).

## 7. Bản Kỹ thuật — tiêu đề, chú thích
- Dòng phụ `Chi tiết kỹ thuật · {phạm vi} · {ngày}`. Tóm tắt nửa trang: headline + 4 thẻ số (như mục 4, thuật ngữ cột phải) + `Quyết định đề nghị: {decision_line}` (Q5).
- [T-read] khung `Đọc báo cáo này`: `Overcommit = vCPU (hoặc RAM VM) chia cho năng lực vật lý. Giới hạn: CPU {cpu_max}x, RAM {ram_max}x.` · `% ngưỡng = overcommit / giới hạn. Từ 80% là THEO DÕI, từ 100% là VƯỢT NGƯỠNG.` · `N+1 = bỏ host lớn nhất của cluster, tính lại % ngưỡng.` · `VM idle = CPU trung bình dưới mức đặt trong {idle_days} ngày.` · `Mã đối soát = mã FNV-1a, giống ở web và Excel.`
- [T-cl] mục `Theo cluster` · mỗi khối: tên, `{h} host · {v} VM`, `CPU {x}x · {p}%`, `RAM {x}x · {p}%`, `Mất host lớn nhất: CPU {p}% · RAM {p}%`, pill.
- [T-ha] mục `Chịu được mất 1 máy chủ (N+1)` · thanh đôi trước / sau theo cluster · chú thích `Thanh nhạt: hiện tại. Thanh đậm: sau khi mất host lớn nhất. Vạch: giới hạn 100%.`
- [T-heat] mục `Bản đồ nhiệt host` · mỗi ô: tên host rút gọn, `CPU {p}% · RAM {p}%`, glyph mức · chú giải 4 mức.
- [T-act] mục `Việc cần làm theo cluster` · cột `Cluster · Vấn đề · Đề xuất · Người làm · Hạn`.
- [T-app] `Phụ lục A — Host` · `Phụ lục B — VM` · `Phụ lục C — Findings`.

## 8. Trạng thái rỗng
- Không cluster ≥ 2 host: thẻ S-ha value `—`, sub `không có cụm từ 2 máy chủ`. Mục T-ha: `Không có cluster nào từ 2 host để kiểm tra.`
- 0 đề xuất quyết định: E-dec câu ở mục 6. 0 điểm cần xử lý: E-owner `Không có điểm cần xử lý.`
- `months=None`: S-run `không tăng`, E-time câu `Nhu cầu không tăng theo giả định — chưa có mốc chạm giới hạn.`
- Storage bật: thêm khối Storage vào E-blocks? KHÔNG — thêm dòng dưới thẻ: `Storage đã dùng {p}% dung lượng cấp.`; tắt: `Storage quản lý riêng ở tầng SAN, không tính trong báo cáo này.`
