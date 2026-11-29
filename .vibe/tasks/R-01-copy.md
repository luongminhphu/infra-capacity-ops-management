# R-01: Bộ chữ báo cáo Capacity (copy deck) — nguồn chữ DUY NHẤT; cập nhật theo code sau R-05 + R-06
Người dùng 30/11: đổi chữ ngay trong `_management_brief` (web Điều hành đổi theo). Giữ khoá / cấu trúc trả về. `{x}` = biến có sẵn trong code (giữ định dạng vi-VN qua `fmt_int` / `vn_num` / `fmt_pct`). Mỗi chuỗi có khoá `[K…]` để test đối chiếu (test dùng chuỗi ổn định, không cần khoá trong code).

## 0. Văn phong
- Một câu một ý, ≤ ~20 từ. Mở đầu việc cần làm bằng động từ. Không ngoặc lồng ngoặc. Không "—" nối hai mệnh đề dài.
- Bản Điều hành (PDF trang 1–2 + web Điều hành + brief) KHÔNG dùng: overcommit, headroom, right-size, footprint, finding, pCPU, idle, over-provision, policy. Thay:
  | Từ cũ | Bản Điều hành | Bản Kỹ thuật (giữ thuật ngữ, giải thích một lần trong "Đọc báo cáo này") |
  |---|---|---|
  | overcommit | mức chia sẻ (CPU / RAM) | overcommit (mức chia sẻ) |
  | % ngưỡng | mức dùng (so với giới hạn cho phép) | % ngưỡng |
  | headroom / dư địa | còn chứa thêm | headroom |
  | N+1 | dự phòng khi mất một host | N+1 |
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
- [H-hot] (có đề xuất "cao" khi tổng thể ok / warn; title1 chỉ giữ tối đa 1 tên cụm + "…", `_one_name`) warn: `Cần theo dõi, và cần xử lý: {title1}` · ok: `Nhìn chung an toàn, nhưng cần xử lý: {title1}` · cùng luật, khi có k > 0 việc cao khác: ` và {k} việc khác` · kết thúc `.`

## 2. `points` (tóm tắt 30 giây)
- [P-state] `Trạng thái: {health_word}. CPU dùng {cpu}%, RAM dùng {ram}% giới hạn cho phép.` (+ khi có Storage: `, Storage {st}%`; không có Storage: thêm câu riêng ở chân thẻ, không trong point)
- [P-fit] `Còn chứa thêm khoảng {fit} VM cỡ trung bình. {binding} sẽ hết trước.`
- [P-run] `Nếu nhu cầu tăng 10% mỗi quý, {binding} chạm giới hạn sau {runway}.`
- [P-ha] `{ok}/{n} cụm đáp ứng dự phòng khi mất một host.` + khi có lỗi ` Chưa đạt: {names}.`
- [P-rec] (chỉ VM đang bật, `reclaim["on"]`) `Thu hồi {count} VM không hoạt động sẽ trả lại {vcpu} CPU ảo và {ram} GB RAM.`

## 3. Đề xuất (`add(...)`: title · meaning · action · impact · decision · timeframe · `needsDecision`)
`needsDecision` = True: R-over, R-near, R-storage, R-cluster, R-ha, R-reclaim; False: R-crit, R-overprov, R-ok. Thẻ PDF `needsDecision=False`: nhãn `Để theo dõi`, không ô `Ý kiến`.
1. [R-over] (pct ≥ 100)
   - title `{label} vượt giới hạn cho phép`
   - meaning `Máy ảo đang dùng {label} gấp {oc} lần phần cứng, quá mức tối đa {oc_max} lần.`
   - action `Bổ sung {need}[ cho {cụm}] để về dưới 80% giới hạn.[ Chưa đủ: toàn hạ tầng vẫn ở {x}% giới hạn.] Trong lúc chờ mua: thu hồi VM không dùng, dời bớt VM sang cụm còn chỗ.`
   - impact `Ứng dụng có thể chậm giờ cao điểm. Hỏng 1 máy chủ sẽ không còn chỗ chạy lại.`
   - decision `Bổ sung ngân sách {label}.` · timeframe `Quý này`
2. [R-near] (80 ≤ pct < 100)
   - title `{label} đã dùng {pct}% giới hạn, chạm mức tối đa sau {runway}`
   - meaning `Với mức tăng 10% mỗi quý, {label} sẽ hết chỗ sau {runway}.`
   - action `Đưa {label} vào ngân sách kỳ tới. Chủ hệ thống chuẩn bị cấu hình và báo giá[ trước {quý}].`
   - impact `Mua sắm và lắp đặt mất 8–12 tuần. Mua muộn thì phải chạy quá tải trong lúc chờ.`
   - decision `Mở rộng {label} trong ngân sách kỳ tới.` · `1–2 quý tới`
3. [R-storage] title `Storage đã dùng {pct}% dung lượng, sắp đầy` · meaning `Các datastore đã dùng {pct}% dung lượng cấp.` · action `Dọn snapshot cũ và rà VM cấp thừa trong 2 tuần. Nếu vẫn thiếu thì mua thêm dung lượng.` · impact `Datastore đầy sẽ làm VM dừng bất ngờ.` · decision `Bổ sung dung lượng nếu sau khi dọn vẫn thiếu.` · `Quý này`
4. [R-cluster] title `{n} cụm đang quá tải: {names3}[ …]` · meaning `Các cụm {names} đã ở mức cảnh báo trở lên. Các cụm khác vẫn an toàn.` · action `Ưu tiên host mới cho {names3}, hoặc dời bớt VM sang cụm còn chỗ.` · impact `Ứng dụng trên các cụm này dễ chậm hơn phần còn lại.` · decision `Ưu tiên host cho {n} cụm quá tải.` · `Quý này`. **Bỏ** khi tập cụm trùng đúng với tập cụm của R-over hoặc của R-ha (Q3).
5. [R-ha] title `{f}/{n} cụm không đáp ứng dự phòng khi mất một host ({names3})` · meaning `Nếu 1 host trong cụm {names} hỏng hoặc bảo trì, các host còn lại không đủ chỗ cho mọi VM.` · action `Bổ sung {k} host dự phòng cho cụm: {names3}.` (k nhỏ nhất để đạt N+1 VÀ mức xấu nhất sau khi mất host < 80 % — hình "sau" phải AN TOÀN, 1–10; bảng việc bản Kỹ thuật dùng cùng k qua `ha_spare_fit`; khác nhau thì `{lo}–{hi} host … mỗi cụm`; không đạt thì `Cần thiết kế lại cụm (thêm hơn 10 host không đủ): {names}.`) `Hoặc giảm tải bằng thu hồi / dời VM để đủ chỗ khi mất một host.` · impact `Chỉ một sự cố phần cứng cũng có thể làm gián đoạn dịch vụ.` · decision `Bổ sung host dự phòng cho {f} cụm.` · `Trong 1 quý` · ref_note `Cụm: {names} — chi tiết ở phần "Dự phòng khi mất một host (N+1)" của Báo cáo Kỹ thuật`
6. [R-crit] (giữ priority "tb") title `{n} điểm vượt ngưỡng chờ xử lý` · meaning `Gồm: {kinds}. Phần lớn xử lý bằng thao tác vận hành, không cần mua sắm.` · action `Chủ hệ thống xử lý {n} điểm theo mã tra cứu, báo kết quả kỳ tới.` · impact `Để lâu sẽ thành rủi ro hiệu năng và chi phí.` · decision `Theo dõi tiến độ xử lý.` · `2–4 tuần`
   - `{kinds}` dùng nhãn thường theo `type` (mục 5).
7. [R-reclaim] (chỉ VM đang bật, `reclaim["on"]`, ≥ 3 VM; `host_equiv` = RAM thu hồi / (RAM trung bình một host × giới hạn RAM)) title `{count} VM không dùng vẫn giữ {vcpu} CPU ảo và {ram} GB RAM` · meaning `Các VM này không hoạt động{ — bằng khoảng {x} máy chủ}.` · action `Gửi danh sách {count} VM cho chủ ứng dụng xác nhận trong 2 tuần, rồi tắt và thu hồi. Giải phóng {vcpu} CPU ảo, {ram} GB RAM{ (≈ {x} máy chủ)}.` · impact `Vẫn tốn license, backup cho thứ không dùng, và phải mua sớm hơn cần thiết.` · decision `Thu hồi VM không dùng.` · `Trong 1 tháng`. VM đã tắt: dòng riêng ở trang 2 (mục 6, E-where).
8. [R-overprov] title `{n} VM được cấp nhiều hơn mức dùng thật` · meaning `Các VM này được cấp nhiều CPU ảo nhưng dùng rất ít, làm hạ tầng trông đầy hơn thực tế.` · action `Cùng chủ ứng dụng giảm CPU ảo cho {n} VM dùng ít. Không tốn chi phí.` · impact `Có thể phải mua sắm sớm hơn nhu cầu thật.` · decision `Giảm cấu hình VM cấp dư.` · `1–2 tháng`
9. [R-ok] title `Còn chỗ, chưa cần mua thêm máy chủ` · meaning `CPU ({cpu}) và RAM ({ram}) còn xa giới hạn. Còn chứa thêm khoảng {fit} VM cỡ trung bình.` · action `Theo dõi theo quý. Xem lại sau {runway} ({binding}).` · impact `Chưa có rủi ro đáng kể.` · decision `Chưa cần đầu tư kỳ này.` · `Quý sau`
- [D-line] có `needsDecision`: `{n} đề xuất cần lãnh đạo cho ý kiến: {d1}; {d2}; {d3}.` (tối đa 3 mục, mỗi mục bỏ dấu chấm cuối) · không có: `Kỳ này không có đề xuất cần cho ý kiến. Việc còn lại do chủ hệ thống từng cụm xử lý.` Web Điều hành hiện câu này không có tiền tố.
- `_runway_phrase`: `đã chạm giới hạn` / `chưa tới 1 tháng` / `hơn 3 năm` / `khoảng {m} tháng (≈ {quý})`.

## 4. Thẻ số (`stats`, 4 thẻ — bỏ thẻ "Vượt ngưỡng" khỏi thẻ, R-C4/A4; số này còn ở donut trang 2)
- [S-fit] label `Còn chứa thêm` · value `~{fit} VM` · sub `{binding} hết trước`
- [S-run] label `Chạm giới hạn` · value `~{m} tháng` / `đã chạm` / `hơn 3 năm` / `không tăng` · sub `≈ {quý} · giả định tăng 10%/quý`
- [S-ha] label `Dự phòng khi mất một host` · không lỗi: value `{n}/{n} cụm đạt`, sub `đủ chỗ cho mọi VM` · có lỗi: value `{f}/{n} cụm chưa đạt` (cls crit), sub `{ok} cụm còn lại đạt` (hoặc `chưa cụm nào đạt` khi {ok} = 0)
- [S-rec] label `Thu hồi được` · value `{count} VM` (chỉ VM đang bật) · sub `≈ {host_equiv} máy chủ · {vcpu} CPU ảo · {ram} GB RAM` (bỏ phần máy chủ khi < 0,3)
- Web Điều hành nếu đang lặp `stats` thì nhận 4 thẻ này (kiểm `executive.js`).

## 5. Nhãn điểm cần xử lý theo `type` (CHỈ bản Điều hành PDF; không sửa capacity.py)
`vm_idle` VM không hoạt động · `vm_off` VM tắt lâu · `vm_overprovision` VM cấp dư CPU · `host_cpu` Máy chủ dùng CPU cao · `host_ram` Máy chủ dùng RAM cao · `overcommit_cpu` Cụm chia sẻ CPU quá mức · `overcommit_ram` Cụm chia sẻ RAM quá mức · khác: `typeLabel` gốc. Cột "Chỉ số" (metric có "overcommit") → bỏ khỏi bảng 5 dòng của bản Điều hành; thay bằng cột "Cụm".

## 6. Bản Điều hành PDF — tiêu đề, chú thích
- Trang 1 tiêu đề lớn giữ `Báo cáo Vận hành — Capacity Ops` (R-C9). Dòng phụ: `Tóm tắt cho lãnh đạo · {phạm vi} · {ngày}`.
- [E-blocks] mục `Hạ tầng hôm nay` · chú thích `Mỗi khối là một cụm máy chủ. Thanh cho biết CPU và RAM đã dùng bao nhiêu so với giới hạn cho phép.` · khối: tên cụm (+ ` · {vCenter}` khi trùng tên), `{h} máy chủ · {v} VM`, hai thanh CPU / RAM có số %, `level_pill`, dòng đỏ khi N+1 lỗi: `Không đáp ứng dự phòng khi mất một host`. Ô gộp: `+{n} cụm an toàn khác (cao nhất {x}%)`; nhóm dư chỉ 1 cụm thì vẽ khối luôn; tối đa 9 khối (`pick_cluster_blocks(cap=9)`); quá nhiều cụm có vấn đề: danh sách tối đa 14 dòng + `+{n} cụm khác ở Báo cáo Kỹ thuật`.
- [E-time] mục `Khi nào cần mua thêm` · chú thích `Giả định nhu cầu tăng đều mỗi quý — để lập ngân sách, không phải dự báo từ lịch sử.` · nhãn mốc (mỗi nhãn một hàng riêng; vạch mốc chỉ trên hàng "Tăng vừa", chú thích `Vạch mốc tính theo mức tăng vừa (10%/quý).`) `Hôm nay`, `Hạn đặt hàng` (= chạm − 3 tháng; chú thích nhỏ `mua và lắp đặt mất khoảng 3 tháng`; chạm ≤ 3 tháng thì `Đã quá hạn đặt hàng`), `Chạm giới hạn`; 3 dòng kịch bản `Tăng chậm (5%/quý)` · `Tăng vừa (10%/quý)` · `Tăng nhanh (20%/quý)`; điểm ngoài trục: `sau 3 năm`; đã chạm: câu `{binding} đã chạm giới hạn. Cần mở rộng ngay.`
- Trang 2 [E-dec] mục `Cần anh/chị quyết` · mỗi thẻ: tiêu đề (title) + nhãn ưu tiên, dòng `Tình hình:` (meaning), `Ảnh hưởng nếu chưa xử lý:` (impact), `Đề xuất thực hiện:` (action), `Thời hạn:` (timeframe), ô `Ý kiến` chỉ khi `needsDecision`; thẻ không cần quyết: nhãn `Để theo dõi`, không ô `Ý kiến`. Thẻ bố cục 1 cột rộng: chữ trái (~60 %), hình bên phải (~40 %) — hai thanh `Hiện tại` / `Sau khi thực hiện` (đề xuất tính được số; `Hiện tại` / `Mục tiêu` cho nhóm điểm vượt ngưỡng), vạch `giới hạn 100%`, số + glyph + nhãn mức; chú thích 1 dòng dưới hình bắt đầu `Giả định: …` (vd `Giả định: thêm 1 máy chủ cỡ trung bình của cụm.`, `Giả định: tắt và thu hồi {n} VM không hoạt động.`) hoặc `Mục tiêu: xử lý hết {n} điểm vượt ngưỡng.`; không có số thì không hình, thẻ rộng toàn chiều ngang. Tối đa 4 thẻ, phần còn lại `Còn {n} đề xuất ở Báo cáo Kỹ thuật.` Không có đề xuất: `Kỳ này không có đề xuất cần cho ý kiến.`
- Trang 1: đầu trang, [E-blocks], [E-time], và [E-where] khi còn chỗ (không thì [E-where] mở trang 3). Trang 2: thẻ đề xuất. Trang 3: [E-where] (nếu không ở trang 1), [E-trend] hoặc bảng `Theo cụm`, [E-owner]. Mục bố cục: mục 9.
- [E-where] mục `Tài nguyên đang được dùng thế nào` · 2 thanh (CPU ảo, RAM) xếp chồng: `Đang dùng` · `Thu hồi được` (chỉ VM đang bật không hoạt động, nằm TRONG "đang dùng" — vẽ là phần tô sọc của "đang dùng") · `Còn trống` = giới hạn − đang dùng. Thanh vượt giới hạn: `Vượt {x} CPU ảo` / `Vượt {x} GB` thay `Còn trống`. Dòng dưới: `Thêm {n} VM đã tắt chiếm {disk} GB ổ đĩa, license và backup — trả lại khi xoá.` (disk = Σ diskProvGB của VM tắt; R-C2, R-C14)
- [E-trend] mục `12 tháng qua` (dữ liệu ≥ 300 ngày) hoặc `{n} ngày qua` · không có lịch sử: ẩn cả mục (Q3).
- [E-owner] mục `Việc của chủ hệ thống` · donut `{n} điểm cần xử lý` + 5–10 dòng đầu (10 khi trang còn chỗ), cùng mức thì host / cụm trước VM (Mã tra cứu · Đối tượng (+ IP nếu VM) · Cụm · Loại (nhãn mục 5)).

## 7. Bản Kỹ thuật — tiêu đề, chú thích
- Dòng phụ `Chi tiết kỹ thuật · {phạm vi} · {ngày}`. Tóm tắt nửa trang: headline + 4 thẻ số (như mục 4, thuật ngữ cột phải) + `Quyết định đề nghị: {decision_line}` (Q5).
- [T-read] khung `Đọc báo cáo này`: `Overcommit = vCPU (hoặc RAM VM) chia cho năng lực vật lý. Giới hạn: CPU {cpu_max}x, RAM {ram_max}x.` · `% ngưỡng = overcommit / giới hạn. Từ 80% là THEO DÕI, từ 100% là VƯỢT NGƯỠNG.` · `N+1 = bỏ host lớn nhất của cluster, tính lại % ngưỡng.` · `VM idle = CPU trung bình dưới mức đặt trong {idle_days} ngày.` · `Mã đối soát = mã FNV-1a, giống ở web và Excel.`
- [T-cl] mục `Theo cluster` · mỗi khối: tên, `{h} host · {v} VM`, `CPU {x}x · {p}%`, `RAM {x}x · {p}%`, `Mất host lớn nhất: CPU {p}% · RAM {p}%`, pill.
- [T-ha] mục `Dự phòng khi mất một host (N+1)` · thanh đôi trước / sau theo cluster · chú thích `Thanh nhạt: hiện tại. Thanh đậm: sau khi mất host lớn nhất. Vạch: giới hạn 100%.`
- [T-heat] mục `Bản đồ nhiệt host` · mỗi ô: tên host rút gọn, `CPU {p}% · RAM {p}%`, glyph mức · chú giải 4 mức.
- [T-act] mục `Việc cần làm theo cluster` · cột `Cluster · Vấn đề · Đề xuất · Người làm · Hạn` · cụm trượt N+1 có dòng `Thêm 1 host dự phòng` (ưu tiên Cao, hạn `Trong 1 quý`, `Đội hạ tầng`) kể cả khi dưới 80%.
- [T-app] `Phụ lục A — Host` (đủ dòng) · `Phụ lục B — Findings` (chỉ vượt ngưỡng + theo dõi, tối đa 200 dòng, `Còn {n} điểm — xem Excel / web.`; dòng trỏ `Danh sách đầy đủ VM kèm IP: tải Excel "Bảng đang xem" hoặc CSV ở Trung tâm báo cáo.`) · `Phụ lục C — VM thêm mới / loại bỏ` (sau khi có lịch sử; mục C.1–C.5). Không còn phụ lục VM.

## 8. Trạng thái rỗng
- Không cluster ≥ 2 host: thẻ S-ha value `—`, sub `không có cụm từ 2 host`. Mục T-ha: `Không có cluster nào từ 2 host để kiểm tra.`
- 0 đề xuất: E-dec câu ở mục 6. 0 điểm cần xử lý: E-owner `Không có điểm cần xử lý.`
- `months=None`: S-run `không tăng`, E-time câu `Nhu cầu không tăng theo giả định — chưa có mốc chạm giới hạn.`
- Storage bật: thêm khối Storage vào E-blocks? KHÔNG — thêm dòng dưới thẻ: `Storage đã dùng {p}% dung lượng cấp.`; tắt: `Storage quản lý riêng ở tầng SAN, không tính trong báo cáo này.`

## 9. Bố cục lấp đầy trang (R-09)
- Mỗi trang của bản Điều hành là một "tấm" A4 (`.sheet`, cao `SHEET_MM` = 262 mm, ba tấm, `overflow:hidden`): nội dung ≥ 85 % chiều cao vùng in (lề trên 16 mm, dưới 18 mm), đo bằng pdfplumber (`page_fill` trong `tests/test_capacity_report.py`: y thấp nhất của chữ / khung / đường / hình so với vùng in) cho mọi ca ma trận: 3 / 12 / 30 cụm, 1–6 đề xuất, có / không lịch sử, có / không hộp AI. Bản Kỹ thuật: mọi trang trừ trang cuối ≥ 85 %.
- Lấp bằng thông tin có ích, theo thứ tự: (1) trang 1: khối cụm cao hơn (tới 50 mm / hàng, thêm dòng `Mất 1 host: {x}% giới hạn`), hình mốc mua thêm và hình dùng tài nguyên phóng to (`_scaled`, vẽ hẹp rồi hiện 640 px: chữ, thanh, hàng to theo, tối đa 1,5 / 1,12 lần); (2) trang 2: thẻ đề xuất cao thêm (tối đa +70 mm), khi còn chỗ thêm `Nếu duyệt tất cả đề xuất` (một hình toàn hạ tầng Hiện tại → Sau: CPU, RAM, mất máy chủ lớn nhất; `_approve_all`, cùng máy chủ giả định như từng đề xuất, cụm có nhiều đề xuất lấy k lớn nhất) và `Dự phòng khi mất một host`; (3) trang 3: biểu đồ xu hướng cao hơn, `Việc của chủ hệ thống` tới 10 dòng, không có lịch sử thì bảng `Theo cụm` (cụm · máy chủ / VM · CPU % · RAM % · sau khi mất 1 host · mức) + `Máy chủ theo mức dùng`.
- Cách làm: Python ước lượng chiều cao từng khối (hằng số mm `_HEAD_MM`, `_BLOCK_MM`, `_SEC_MM`, `_card_mm`, `_ai_box_mm`… đo từ PDF thật), phần còn lại của tấm chia đều (`_share`, mỗi khối có trần) thành chiều cao thêm (`_pad`: đệm trên / dưới, nội dung nằm giữa). Không dùng flex lồng nhau: WeasyPrint đo sai chiều cao khối có `<svg>` và chạy chậm (7 giây thay vì 1,5 giây). Hộp AI: `AI_BOX` đặt trước khi dựng, kế hoạch trừ chiều cao ước lượng (`_ai_box_mm`), cụm tối đa 6 khối khi có hộp, hình dùng tài nguyên sang trang 3 nếu hết chỗ.
- Bản Kỹ thuật: khối chia nhỏ để trang kết thúc giữa hai khối thay vì chừa khoảng trống: hình N+1 theo nhóm 6 cụm (`_ha_chunks_html`), bản đồ nhiệt host ô inline-block (ngắt được giữa hai hàng ô), mục biến động 12 tháng cho phép ngắt, Phụ lục A nối tiếp ngay sau phần chính (không ép sang trang mới).
- Việc chung với PDF Mô phỏng sự cố (T-49) và báo cáo Backup / Sizing: cùng nguyên tắc (ghi vào plan, chưa làm).
