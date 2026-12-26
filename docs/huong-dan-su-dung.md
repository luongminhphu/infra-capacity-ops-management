# Hướng dẫn sử dụng ICO

Tài liệu ngắn cho người dùng: mỗi mục là một trang trên menu, viết theo việc cần làm. Nút **Hướng dẫn sử dụng** mở đúng mục của trang đang xem.

## Bắt đầu

**Đọc mức trạng thái.** Mọi trang dùng cùng 4 mức, luôn có biểu tượng và chữ:

- **AN TOÀN**: không cần làm gì.
- **THEO DÕI**: còn dư địa nhưng đang tiến gần ngưỡng; xem lại trong tuần.
- **CẢNH BÁO**: cần lên kế hoạch xử lý.
- **VƯỢT NGƯỠNG**: xử lý ngay.

**Đọc một trang.** Đầu trang là khối kết luận: một câu nói tình hình và mức của nó. Bên dưới là số liệu chứng minh. Nút ⓘ cạnh tên trang và cạnh số liệu giải thích cách tính.

**Phạm vi.** Dải *Phạm vi* ngay dưới tab chọn vCenter, cluster, host (Backup: máy chủ backup và kỳ thống kê). Số liệu, báo cáo PDF / Excel đều theo phạm vi đang chọn. Trên điện thoại, bấm nút *Phạm vi* để mở.

**Phím tắt.** `Ctrl K` tìm host, VM, IP, serial hoặc trang; ô còn trống thì liệt kê trang đã ghim và những thẻ vừa mở. `J` / `K` chuyển dòng trong danh sách, `Enter` mở, `Esc` đóng. `G` rồi một chữ mở thẳng một trang (`G` `B` là Backup). Bấm `?` để xem đủ phím.

**Ghim trang.** Nút ghim cạnh tên trang đưa trang đang xem lên đầu menu và đầu hộp `Ctrl K`. Bấm lần nữa để bỏ ghim. Tối đa 12 trang, lưu theo tài khoản.

**Việc hay làm**

- Tìm một VM khi chỉ biết IP hoặc hostname: `Ctrl K`, gõ IP; hoặc [Tra IP](#/assets/ip).
- Biết vì sao backup lỗi đêm qua: [Chẩn đoán lỗi](#/backup/diagnose).
- Kiểm tra trước khi bảo trì một host: [Kiểm tra trước thay đổi](#/incidents/prechange), rồi khai [Cửa sổ bảo trì](#/incidents/maintenance).
- Tìm tủ còn chỗ cho máy mới: [Sơ đồ & tủ](#/dcim/racks), khung *Tìm chỗ đặt máy*.
- Lấy lại dung lượng: [Dọn rác hệ thống](#/owners/reclaim).
- Gán owner cho VM chưa có: [VM chưa có owner](#/owners/unowned).
- Xuất báo cáo cho lãnh đạo: [Trung tâm báo cáo](#/docs).

**Khi gặp lỗi.** Hộp lỗi nói nguyên nhân và có nút đi tiếp (*Thử lại*, *Tải lại trang*, về danh sách). Lỗi máy chủ kèm *Mã yêu cầu*: gửi mã này cho quản trị viên để tra nhật ký.

## Trang chủ

**Xử lý việc buổi sáng.**

1. Mở *Trang chủ → Hôm nay*. Dòng đầu nói mức cao nhất và số việc mới (hoặc nặng hơn) trong 24 giờ; ba dòng đầu danh sách mang nhãn *Làm trước* kèm lý do.
2. Inbox gom mọi việc cần làm của các trang (capacity, sức khoẻ, backup, cấu hình, chi phí…), nhóm theo mức. Ô *Mọi miền* và *Mọi mức* lọc danh sách theo mục menu, nguồn hoặc mức.
3. Chọn một việc (`J` / `K`): khung bên phải nói chuyện gì xảy ra, nên làm gì, và nút sang trang chi tiết.
4. Xong thì bấm *Đánh dấu xong* (`E`). Chưa xử lý được ngay thì *Ẩn 7 ngày* (`H`). Thông báo dưới màn hình có nút *Hoàn tác*. Việc gộp nhiều sự cố còn mở thì hộp thoại nêu số sự cố; *Đóng cả N sự cố* đóng hết, *Hoàn tác* mở lại hết.
5. Việc có *Sự cố #N* đang mở: đánh dấu xong sẽ hỏi trước, với 3 lựa chọn: *Chỉ đánh dấu xong* (Enter, sự cố vẫn mở cho người khác), *Đóng cả sự cố* (kèm ghi chú nguyên nhân) hoặc *Huỷ* (không đổi gì).

**Giao việc.** Bấm *Giao việc* rồi chọn người; người đó thấy việc ở chế độ xem *Giao cho tôi*. Chọn nhiều việc thì mỗi lần xử lý tối đa 200 việc đầu. Ẩn hoặc đánh dấu xong không đóng sự cố: Trang chủ còn ghi số sự cố vẫn mở.

**Điều hành (cho quản lý).**

1. Đọc câu kết luận: việc cần duyệt, số mục đang nặng nhất. Mức capacity đã tính cả trường hợp mất 1 host.
2. Xem *Nhận định & đề xuất* để biết lý do và khung thời gian.
3. Bấm một dòng ở *Điểm sức khoẻ* để xem điểm trừ đến từ đâu.

**KPI 12 tháng.**

1. Câu kết luận nêu chỉ số xấu đi so với tháng trước (ICO chưa đặt mục tiêu).
2. Chỉ số xấu đi nằm đầu bảng.
3. Bấm tên chỉ số để mở trang nguồn.

**Lịch hạn.**

1. Đọc câu kết luận: số mốc quá hạn hoặc sắp đến hạn.
2. Lọc theo loại mốc và khoảng thời gian nếu cần.
3. Bấm tên mốc để mở đúng khoản và xử lý.
4. Khoản không cần gia hạn: bấm **Bỏ qua nhắc**. Muốn nhắc lại: chọn loại mốc *Đã bỏ qua nhắc*, bấm **Nhắc lại**.

## Capacity

**Còn đủ tài nguyên không?** Câu kết luận nói CPU / RAM đang ở mức nào so với ngưỡng overcommit (số vCPU / RAM cấp cho VM chia cho tài nguyên vật lý).

- Thanh ngang: phần tô là mức dùng; vạch mảnh là 80 % ngưỡng (bắt đầu THEO DÕI), vạch đậm là ngưỡng.
- *Khi mất 1 host*: mỗi cluster một dòng; vòng rỗng là hiện tại, chấm đặc là sau khi mất một host, quá vạch 100 % là không chịu được. Mở dòng để xem từng host.
- *Phân bổ theo cluster*: cluster nào sắp đầy, thu hồi được bao nhiêu VM.
- Tab *Phát hiện*: danh sách host / cluster vượt ngưỡng, VM nhàn rỗi, VM tắt lâu, VM cấp dư; mỗi dòng có khuyến nghị.
- Tab *Hiệu suất VM*: VM nào đang chậm và vì sao, VM nào thiếu hoặc thừa vCPU / RAM, kế hoạch tối ưu từng VM kèm tiền; số đo CPU ready, co-stop, độ trễ disk, balloon / swap RAM.
- Tab *Xu hướng & biến động*: thay đổi theo thời gian, VM mới / bị xoá / đổi cấu hình.

**Việc chính trên từng trang.**

- *Tổng quan*: (1) đọc câu kết luận; (2) ở *Phân bổ theo cluster*, cluster nặng nhất đứng đầu, ghi “khi mất 1 host” nếu mức đó chỉ xảy ra khi hỏng một host; (3) chọn một host ở *Phạm vi* để xem riêng; (4) bấm số ở *Thu hồi được*.
- *Phát hiện*: (1) chọn mức hoặc loại; (2) mở dòng nặng nhất, *Nên làm gì* ghi số GB / vCPU phải dời; (3) *Kiểm tra trước thay đổi*; (4) *Xuất danh sách*.
- *Xu hướng & biến động*: (1) chọn khoảng thời gian; (2) đọc kết luận; (3) xem cluster tăng nhanh ở bảng; (4) rà danh sách VM thêm / bớt.

Host vượt ngưỡng và cluster không chịu được mất 1 host có việc riêng trong Inbox (*Capacity vượt ngưỡng*, một việc mỗi cluster).

Ngưỡng đổi ở *Cài đặt → Tiêu chí & ngưỡng*: ô sai giới hạn được báo ngay tại chỗ; số mới chỉ dùng sau khi bấm *Lưu ngưỡng* (có hỏi lại) và dùng cho toàn hệ thống; rời trang khi chưa lưu thì ICO hỏi lại.

## Sức khoẻ hạ tầng

Một trang cho datastore, snapshot VM, alarm vCenter, mảng lưu trữ và cảm biến host. Máy chủ Dell nằm ở *Trung tâm dữ liệu → Máy chủ*.

- **Datastore sắp đầy**: cột *Dự báo đầy* tính theo tốc độ tăng gần đây.
- **Snapshot VM**: snapshot cũ hoặc lớn làm chậm VM và tốn chỗ; xoá trên vCenter sau khi xác nhận với owner.

**Việc chính trên từng tab** (ô *Tìm* nhớ riêng từng tab).

- *Datastore*: (1) đọc kết luận; (2) chọn dòng để xem lý do và xu hướng; (3) *Kiểm tra trước thay đổi*.
- *Snapshot VM*: (1) bấm tên VM xem các snapshot; (2) xác nhận với owner; (3) xoá trên vCenter.
- *Ổ đĩa trong HĐH* (cần Zabbix): (1) xem ổ đầy nhất và ngày dự kiến đầy; (2) *Nhận việc* (`N`); (3) báo owner dọn hoặc mở rộng ổ.
- *Alarm vCenter*: (1) chọn alarm; (2) *Mở datastore* / thẻ host đúng vCenter; (3) xác nhận trên vSphere Client.
- *Mảng lưu trữ*: (1) xem mảng báo lỗi; (2) tìm volume đầy nhất và datastore dùng nó; (3) *Đồng bộ storage* sau khi sửa.
- *Cảm biến host*: (1) xem loại lỗi (hỏng nguồn, lỗi quạt…); (2) bấm tên host; (3) *Kiểm tra trước thay đổi* rồi mới bảo trì.

ICO chỉ đọc dữ liệu, không thay đổi gì trên hạ tầng.

## Backup

**Backup đêm qua có ổn không?** Câu kết luận đếm các nhóm vấn đề; 4 ô số: tỷ lệ thành công, client đạt RPO, độ phủ VM, disk pool đầy nhất.

- *Client & RPO*: client nào quá RPO (thời gian tối đa được phép mất dữ liệu). Mở một client để xem điểm khôi phục.
- *Job backup*: lọc job lỗi theo mã, xem gợi ý xử lý.
- *Tuân thủ lịch*: đêm nào thiếu backup theo lịch đã khai.
- *Độ phủ VM*: VM đang chạy chưa có bản backup thành công.

Đổi máy chủ backup và kỳ thống kê ở dải *Phạm vi*; xuất Excel / PDF ở cùng chỗ.

Việc làm mỗi sáng:

1. Đọc câu kết luận ở Tổng quan: nó nêu vấn đề nặng nhất (disk pool hoặc nguyên nhân lỗi).
2. Mở *Chẩn đoán lỗi*, chọn ngày: làm theo *Việc cần làm*; client *mới lỗi* xếp đầu bảng theo ngày.
3. Mở *Client & RPO*, chọn client cần xử lý, xem *Điểm khôi phục & giả định*.
4. Ở *Độ phủ VM*, xác nhận với owner các VM chưa có backup.

## Kho backup & DR

**Còn chỗ để backup không, và khôi phục được không?**

- *Lưu trữ backup*: disk pool và storage unit nào sắp đầy, policy nào ghi vào đâu.
- *Dung lượng*: dung lượng backup theo client và theo thời gian.
- *Flex Appliance*: tình trạng phần cứng thiết bị backup.
- *Giả định*: thử chuyển policy ra NAS thì giảm được bao nhiêu.
- *Khôi phục & DR*: bản khôi phục mới nhất, bản bất biến (WORM), diễn tập khôi phục.

Việc làm mỗi tuần:

1. *Lưu trữ backup*: xử lý disk pool sắp chạm ngưỡng dừng ghi; bấm tên policy để xem job.
2. *Flex Appliance*: mở từng vấn đề ở danh sách, làm theo việc cần làm.
3. *Khôi phục & DR*: ghi lần diễn tập cho hệ thống mức 1–2 sắp đến hạn.
4. Cần thêm chỗ: *Giả định*, chọn policy, bấm *Tính* để biết NAS cần bao nhiêu.

## Sự cố & thay đổi

**Sự cố** gom các cảnh báo liên quan đến cùng một đối tượng thành một mục, tự đóng khi mọi cảnh báo hết.

1. Chọn sự cố (`J` / `K`). Khung chi tiết có diễn biến, đối tượng bị ảnh hưởng, thay đổi trong 24 giờ trước đó.
2. *Nhận xử lý* (`N`) để mọi người biết đã có người làm. Nhiều sự cố một lần: đánh dấu ô đầu dòng (hoặc phím `Space`) rồi *Nhận N sự cố đã chọn*.
3. Xử lý xong: *Đóng sự cố* (`E`), ghi ngắn nguyên nhân.
4. Bấm nhầm: thông báo dưới màn hình có *Hoàn tác*. Muộn hơn thì *Bỏ nhận*, hoặc *Mở lại* trong 7 ngày sau khi đóng (ghi chú đã lưu giữ nguyên trong diễn biến).

**Nhật ký thay đổi**: ai làm gì trên vCenter, khi nào (tạo / xoá VM, đổi cấu hình, HA restart…). Dùng để tìm nguyên nhân khi có sự cố.

**Kiểm tra trước thay đổi**: (1) chọn một hoặc nhiều host, cluster hay datastore; (2) chọn khung giờ; (3) đọc kết luận và danh sách VM bị ảnh hưởng (kèm IP, owner); (4) soạn email báo owner. Sửa mục tiêu hoặc giờ thì phải kiểm tra lại.

**Bảo trì**: khai cửa sổ trước khi làm để ICO không gửi cảnh báo và không tính vào SLA. Việc lặp lại thì tạo cả chuỗi một lần.

**SLA**: cột *Có dữ liệu* cho biết ICO đã ghi được bao nhiêu ngày trong tháng; ít ngày thì con số chưa nói lên nhiều.

**Kế hoạch nâng cấp**: (1) lập đợt từ danh sách host cần nâng; (2) *Kiểm tra trước đợt*; (3) mở cửa sổ bảo trì; (4) đánh dấu từng host khi xong. ICO chỉ lập lịch và theo dõi, không tự nâng cấp.

## Bảo mật & tuân thủ

**Agent tiêu chuẩn**: ma trận VM × agent tiêu chuẩn (HSOC / Elastic, Sophos, Patch Mgmt, SDP), mẫu số là VM đang bật trên vCenter / Proxmox / Nutanix.

- Ô **Đạt** khi agent khớp VM và còn liên lạc; **Thiếu** / **Mất liên lạc** là việc cần làm. Nguồn lỗi hoặc chưa ghép xong thì cột hiện **Chưa xác định**, không tính %.
- VM không cài được agent (appliance): chọn VM → *Đánh dấu appliance*, hoặc admin thêm quy tắc theo tên / HĐH. Miễn trừ một agent cần lý do.
- Tab **Agent không khớp VM**: agent báo về nhưng không tìm thấy VM tương ứng (tên lệch, VM đã xoá, máy vật lý).
- Xuất Excel ngay trên trang; PDF kỹ thuật / điều hành ở Báo cáo.

**Lệch cấu hình**: host / cluster / VM khác baseline (SSH, NTP, syslog, lockdown, VMware Tools…).

1. Đọc câu kết luận, lọc theo *Quy tắc* của mục nặng nhất.
2. Mở *Cách sửa*, sửa trên vCenter (ICO chỉ đọc).
3. Chưa sửa được: *Chấp nhận có hạn*, ghi lý do và ngày (tối đa 1 năm).

**Vòng đời & bản vá**: phiên bản sắp hết hỗ trợ, bản vá bảo mật còn thiếu, chứng chỉ TLS sắp hết hạn.

1. Xem mốc hạn và ba bảng, mỗi dòng là một phiên bản hoặc một bản tin VMSA; mở dòng để xem tên máy.
2. Lên lịch vá mục quá hạn, gia hạn chứng chỉ còn dưới 60 ngày.
3. Admin cập nhật bảng EoGS / VMSA ở cuối trang.

**Quyền quản trị vCenter** (admin)

1. Thu hồi quyền thừa của tài khoản ICO nếu có.
2. Đối chiếu từng quyền với người / nhóm được phép; bấm tên phạm vi để xem đường dẫn đầy đủ.
3. Chọn dòng đã kiểm, bấm *Xác nhận đã rà soát* (hiệu lực 6 tháng, không hoàn tác được).

**Bảo vệ endpoint** (Sophos)

1. Xử lý cảnh báo chưa được chặn trước.
2. Cài agent cho *VM máy chủ chưa có agent*; bật lại chống gỡ agent.
3. Agent chưa ghép được VM: bấm *Ghép tay*.

**Sẵn sàng ransomware**

1. Chọn hệ thống yếu nhất ở đầu danh sách.
2. Xem thành phần chưa đạt (WORM, RPO, diễn tập, Sophos, bản vá, SSH) và mở *mục chưa đạt*.
3. Sửa ở trang nguồn, điểm cập nhật sau lần đồng bộ kế tiếp.

## ISO 27001

Cho người vận hành thấy hôm nay phải làm gì để đủ bằng chứng ISO 27001. ICO không kết luận “đạt chuẩn”.

1. **Việc cần làm**: làm từ trên xuống. Mỗi dòng có nút mở đúng chỗ làm. Bảng dưới là biện pháp còn thiếu bằng chứng của quý này.
2. **Khắc phục**: ghi điểm không phù hợp, nguyên nhân gốc, hạn. Sửa xong bấm *Ghi đã khắc phục*, rồi kiểm tra để đóng. Làm một mình thì bấm *Tự kiểm tra và đóng*; ICO ghi rõ là chưa có người kiểm tra độc lập.
3. **Lịch định kỳ**: việc phải làm lại theo chu kỳ. Việc *ICO tự ghi* tự cập nhật; việc còn lại bấm *Ghi hoàn thành* và nhập số biên bản sau mỗi lần làm.
4. **Biện pháp**: chọn *Kỳ*. Mỗi biện pháp có số liệu trong gói, giới hạn, việc phải làm ngoài ICO và nút mở trang liên quan. Thẻ *Hiện trạng* nghĩa là số lấy lúc xem, kể cả khi chọn kỳ cũ.
5. **Xuất báo cáo** (ở *Biện pháp*): tải gói bằng chứng .zip của kỳ, hoặc PDF tổng hợp. Nên xuất ngay sau cuối kỳ và lưu ở nơi khác.
6. **Tài liệu**: danh mục quy trình, biểu mẫu với link bản gốc trên SharePoint. Nhập một lần bằng Excel: *Xuất Excel*, điền, *Nhập từ Excel*. ICO nhắc trước hạn rà soát 30 ngày.
7. **Báo cáo kỳ**: *Xuất báo cáo → Báo cáo kỳ cho lãnh đạo*, PDF ngắn có việc cần quyết định và ô ký.

## Quy hoạch capacity

**Thêm VM mới thì cluster còn chịu được không?** Mở *Mô phỏng capacity*, nhập số VM thêm hoặc host bớt, bấm *Chạy mô phỏng*. Kết quả nói mức mới của cluster; không đổi gì trên vCenter.

**Khi nào phải mua thêm host?** Mở *Dự phóng tăng trưởng*: cluster nào chạm ngưỡng trước, ở quý nào, theo tốc độ tăng hiện tại.

**Mua bao nhiêu host cho một dự án?** Mở *Sizing máy chủ*, nhập nhu cầu và cấu hình host. Số host đã tính dự phòng N+1 (mất một host vẫn đủ).

**Một site / cluster ngừng thì sao?**

1. Mở *Mô phỏng sự cố*, chọn mục tiêu, bấm *Chạy mô phỏng*.
2. Đọc câu kết luận (bao lâu chạy lại, bao nhiêu hệ thống vượt RTO), rồi bảng *Theo hệ thống*.
3. Xuất PDF / Excel để gửi người phụ trách.

Số ở *Dự phóng tăng trưởng* là kịch bản giả định. Số dùng cho ngân sách lấy ở *Nhu cầu hạ tầng → Nhu cầu năm sau*.

## Nhu cầu hạ tầng

Yêu cầu cấp / đổi / thu hồi VM đọc từ ServiceDesk Plus. ICO không sửa phiếu.

**Xác nhận yêu cầu đọc chưa chắc chắn.** Tab *Yêu cầu ServiceDesk*: mở yêu cầu chờ duyệt, so bảng bên phải với phiếu gốc, sửa nếu sai rồi xác nhận. Chỉ yêu cầu đã chắc chắn mới được cộng vào nhu cầu.

**Lập nhu cầu cho năm sau.**

1. Tab *Tổng kết năm*: năm nay các phòng ban đã xin bao nhiêu, dùng thật bao nhiêu.
2. Tab *Nhu cầu năm sau*: thêm dự án đã biết, bấm *Lưu và tính lại* để ra số host cần mua.
3. Bấm *Đưa vào Kế hoạch ngân sách*: dòng mua sắm hiện ở *Ngân sách năm sau*.

**Phiếu cấp VM đã làm đúng chưa?**

1. Tab *Đối soát cấp mới*: phiếu lệch hoặc chưa thấy VM xếp trên cùng.
2. Bấm một ô đếm để lọc, bấm một phiếu để xem từng điểm kiểm.
3. Lệch có chủ ý thì bỏ qua ở *Kiểm kê → Đối soát dữ liệu*.

## License

**Đang thiếu hay thừa license?**

1. Tab *Đánh giá & quyền sử dụng*: bấm *Nhập quyền sử dụng* để khai số license đang có.
2. Câu kết luận cho biết từng sản phẩm đủ hay thiếu bao nhiêu, tính theo số core thật của host.

**Đổi host thì license đổi thế nào?** Tab *Mô phỏng license*.

**Giữ lại kết quả để đối chiếu khi kiểm toán.** Bấm *Lưu ảnh chụp*; xem lại ở tab *Ảnh chụp đánh giá*.

## Kiểm kê

Danh sách host, VM (kèm IP), tổng hợp tài sản, thông số host, HĐH guest và đối soát dữ liệu. Bấm tên một đối tượng để mở thẻ của nó (xem mục *Thẻ đối tượng*). Ở *Tổng hợp tài sản*, bấm vào một con số để xem danh sách đối tượng được đếm.

**Kiểm tra các nguồn có khớp nhau không** (*Đối soát dữ liệu*)

1. Đọc câu kết luận, bấm *Mở phát hiện* để xem bằng chứng của mục nặng nhất.
2. Tab *Thiết bị*: mỗi dòng là một serial, gồm cả lỗi của linh kiện bên trong (ví dụ ổ dự báo hỏng). Bấm tiêu đề cột để sắp.
3. Xử lý xong bấm *Đã xử lý*; chưa muốn xử lý bấm *Bỏ qua* kèm lý do.

**Biết ai đang giữ một IP** (*Tra IP*): gõ IP hoặc dải /22 trở xuống, bấm *Tra*; chọn *Tại thời điểm* nếu cần xem quá khứ.

**Trước khi tính license** (*HĐH guest*, *Thông số host*): lọc VM *Chưa rõ* và ghi đè; kiểm tra host đang tính bằng giả định.

## Thẻ đối tượng

Mỗi host, VM, cluster, máy chủ, datastore có một thẻ. Mở bằng `Ctrl K` hoặc bấm tên ở bất kỳ danh sách nào. Mọi thẻ xếp giống nhau:

1. **Đầu thẻ**: tên, mức nặng nhất của đối tượng, và một câu nói vì sao.
2. **Cần xử lý**: chỉ những phần đang có vấn đề, nặng nhất trước. Bấm *Chi tiết* để xem số liệu và khuyến nghị. Không có phần nào thì không cần làm gì.
3. **Thông tin**: cấu hình, vị trí, IP, hệ thống và owner.
4. **Các phần khác**: phần đang ổn hoặc chưa có dữ liệu, và lịch sử *Sự kiện & thay đổi*; bấm *Chi tiết* để mở.

**Vì sao thẻ báo VƯỢT NGƯỠNG?** Mức ở đầu thẻ là mức của phần nặng nhất trong *Cần xử lý*. Chưa có dữ liệu thì thẻ ghi *Chưa đủ dữ liệu*, không báo AN TOÀN.

## Trung tâm dữ liệu

Một mục cho mọi thứ về thiết bị vật lý.

**Nhận máy mới** (quản trị viên)

1. *Thiết bị* → *Thêm thiết bị* (hoặc *Nhận theo lô*), dán serial để ICO điền sẵn. SN đã có trong sổ thì ICO báo trước khi lưu.
2. *Sơ đồ & tủ* → chọn tủ → *Đặt thiết bị*.
3. *Liên thông*: kiểm tra máy còn thiếu liên kết nào.

**Xử lý chồng U**

1. *Sơ đồ & tủ*: mở tủ có nhãn *Lỗi vị trí U*, bấm dòng lỗi để tới thiết bị.
2. Bấm nút sửa trên dòng, chọn U khác theo gợi ý khối trống rồi *Lưu*.
3. Khi đặt mới, nút lưu đổi thành *Vẫn lưu (chồng U)* nếu trùng chỗ.

**Máy chủ lỗi phần cứng**: *Máy chủ* → máy đứng đầu danh sách → xem phân hệ lỗi và bảo hành → *Mở thẻ máy chủ* để biết VM bị ảnh hưởng.

- **Tổng quan**: U đã dùng, công suất, nhiệt, thiết bị dùng từ 5 năm, bảo hành phần cứng, máy lỗi phần cứng trên tủ; tủ cần chú ý và việc cần làm (thiết bị chưa đặt tủ, máy OME chưa có trong danh sách, chỗ giữ sắp hết hạn). Số tính trên mọi site.
- **Sơ đồ & tủ**: sơ đồ khu vực, mặt tủ, điện theo nhánh, tìm chỗ đặt máy. Bấm tên thiết bị trong bảng tủ để mở thiết bị.
- **Thiết bị**: danh sách nhập từ Excel, tuổi theo chính sách 5 năm, bảo hành ghép theo serial với Opex; dòng *Vị trí trong tủ* mở thẳng tủ.
- **Máy chủ**: máy chủ Dell trong OME: linh kiện lỗi, firmware lệch baseline, bảo hành sắp hết.
- **Giữ chỗ**: mọi chỗ giữ U / điện trên các tủ, hạn và trạng thái; sửa ở khung tủ.

Lỗi phần cứng máy chủ nay hiện ở nhóm *Trung tâm dữ liệu* trên Trang chủ, không còn ở *Sức khoẻ hạ tầng*.

## Hệ thống & Owner

**Mỗi VM thuộc một hệ thống, mỗi hệ thống có owner.** Mỗi 6 tháng ICO gửi kỳ rà soát để owner xác nhận VM còn dùng hay thu hồi.

**Hệ thống**

1. *Thêm hệ thống* (hoặc *Nhập Excel*), khai owner và mức quan trọng.
2. Hệ thống chưa có owner đứng đầu danh sách: mở, bấm *Sửa*, điền email owner.
3. Chuyển, bỏ gán hết VM hoặc xoá hệ thống ở nút *Khác*.

**VM chưa có owner**

1. Lọc theo tên, IP, cluster hoặc thư mục.
2. Đánh dấu VM (hoặc *Chọn cả … VM khớp lọc*), bấm *Gán vào hệ thống*.
3. Gán nhầm: bấm *Hoàn tác* ở thông báo.

**Chi phí theo hệ thống**

1. Quản trị Chi phí nhập đơn giá của năm tài chính (*Dùng giá gợi ý* để điền sẵn), bấm *Lưu đơn giá*.
2. Mục ghi *Chưa có đơn giá* chưa nằm trong tổng.
3. Gom theo hệ thống, phòng ban hoặc cluster; xuất PDF / Excel.

**Dọn rác hệ thống**

1. Tìm hoặc lọc theo loại đề xuất, xác nhận với owner.
2. VM chưa gán hệ thống: đánh dấu rồi *Gán hệ thống*.
3. Thu hồi / xoá trên vCenter; ICO tự kiểm sau 3 ngày và ghi vào *Đã dọn*.

## Ngân sách

**Năm nay đã chi bao nhiêu so với kế hoạch?** Mở *Tổng quan ngân sách*. *Opex* là chi phí định kỳ (bảo trì, license), *Capex* là dự án đầu tư.

**Khoản nào sắp hết hạn?** Hạn gia hạn và thanh toán tự hiện ở Inbox và *Lịch hạn* trên Trang chủ. Mở khoản đó rồi bấm nút *Bước tiếp:*.

**Theo dõi và gia hạn Opex.**

1. Mở *Opex*: câu đầu trang nêu khoản quá hạn hoặc sắp hết hạn gấp nhất.
2. Chọn khoản, bấm *Bước tiếp:* (tờ trình, hợp đồng, gia hạn hoặc ngừng).
3. Đổi người phụ trách nhiều khoản: nút *Khác → Chọn nhiều*.

**Làm một dự án Capex.**

1. Mở *Capex*, *Thêm dự án*, khai hạng mục kèm số năm bảo hành.
2. Người có quyền Duyệt bấm *Duyệt dự án*; ICO sinh các khoản Opex gia hạn.
3. Lập hợp đồng và đợt thanh toán từ nút *Bước tiếp:*.

**Lập ngân sách năm sau.**

1. Mở *Ngân sách năm sau*, bấm *Lập kế hoạch FY…*. ICO tự lấy các khoản Opex phải gia hạn, thiết bị cần thay và nhu cầu capacity.
2. Bỏ chọn khoản không làm, sửa số tiền, bấm *Thêm khoản* cho việc chưa có.
3. Xuất tờ trình ngay trên trang.

## Hồ sơ khoản chi

Trang một khoản Opex / Capex gom mọi việc của khoản đó, theo thứ tự từ trên xuống.

- Dải bước ở đầu cho biết khoản đang ở đâu; nút *Bước tiếp:* làm đúng việc kế tiếp.
- Mỗi khối là một phần hồ sơ, theo chuỗi: tờ trình, báo giá, hợp đồng, đợt thanh toán, chứng từ.
- Nhãn trạng thái của khối: *Xong*, *Bước hiện tại*, *Chưa tới* hoặc *Tuỳ chọn*.
- Nút bị mờ có chữ hoặc gợi ý nói rõ vì sao chưa dùng được.
- Thao tác ít dùng nằm trong menu *Khác*.

## Mua sắm

**Chọn nhà cung cấp.** 1. *So sánh báo giá → Tạo gói báo giá*. 2. Tải file của từng NCC, kiểm tra số đọc được. 3. Chấm điểm, chọn NCC, rồi soạn *Tờ trình*.

Hồ sơ nhà cung cấp, so sánh báo giá, soạn tờ trình. Trong *Xem / sửa báo giá* của một báo giá, ô *Cách hiểu bảng* đổi cách
đọc bảng (giá trên dòng nhóm, gói × N…) mà không gọi lại AI; thanh dưới cùng cho biết khớp, lệch bao nhiêu hay còn dòng thiếu số.

*Mẫu báo giá đã học*: mỗi lần bạn bấm *Xác nhận đã kiểm tra* cho một báo giá đọc từ file, ICO ghi nhớ cách hiểu bảng của nhà cung
cấp đó; báo giá sau cùng dạng sẽ tự đọc đúng. Trang cho biết tỷ lệ báo giá tự khớp không phải sửa tay. Thấy mẫu học sai thì
bấm *Quên*.

## Giải pháp & báo giá

**Chuẩn hoá BOM.** 1. Chọn file BOM .xlsx / .pdf. 2. Kiểm đầu mục, số lượng từng cấu hình. 3. Bấm *Xuất Excel*.

Khu vực pre-sale: chuẩn hoá quote của hãng, sau đó là phương án giải pháp A / B / C và TCO 3–5 năm.
- *Chuẩn hoá BOM*: tải file cấu hình của hãng (Dell, Cisco, HPE…), xuất một file Excel trình bày chuẩn. Không lưu.
- *Báo giá hãng*: tải quote .xlsx và lưu lại ở dạng chuẩn (giá list / % giảm / net, loại chi phí từng dòng). Đọc lại đầu mục,
  số lượng, loại chi phí rồi bấm *Xác nhận đã kiểm tra*. Xuất Excel chuẩn hoặc PDF tóm tắt. Cần vai trò Chi phí.
- *Phương án giải pháp*: tạo hồ sơ, nhập danh sách VM (tay hoặc Excel), thêm phương án A / B / C — chọn nền tảng, tick báo giá
  hãng, chọn cấu hình host — rồi bấm *Lưu & tính lại*. Mỗi phương án cho biết đủ / thiếu bao nhiêu host, còn đủ khi mất 1 host không,
  năm nào phải mở rộng, đủ storage không và TCO 3 / 5 năm (nhập tỷ giá nếu báo giá bằng USD). Hệ thống chọn phương án rẻ nhất trong các
  phương án đủ cả kỳ; xuất PDF / Excel so sánh & TCO. Báo giá hãng nhận cả PDF có kẻ bảng.

## Hợp đồng & thanh toán

Hợp đồng, phụ lục, đợt thanh toán và hạn gia hạn. Đợt sắp đến hạn hiện ở Trang chủ.

**Ký hợp đồng.**

1. *Thêm hợp đồng* gắn khoản Opex hoặc dự án Capex.
2. Tải bản .docx, chốt bản, ghi bản ký.
3. Lập lịch các đợt thanh toán.

**Thanh toán một đợt.**

1. Mở *Đợt thanh toán*, chọn đợt, đính đủ hồ sơ bắt buộc.
2. *Nộp hồ sơ*, rồi người duyệt bấm *Ghi nhận đã thanh toán*.
3. Số tiền khác đợt hoặc vượt giá trị hợp đồng thì ICO hỏi lại trước khi ghi.

### Hồ sơ chứng từ

Tải một file PDF scan tổng, xem ảnh từng trang, chia thành các tài liệu theo loại (đề nghị thanh toán, hợp đồng, hoá đơn, CO / CQ…)
rồi liên kết vào dự án, hợp đồng, đợt thanh toán hoặc Capex. Bấm vạch giữa hai trang để cắt hoặc nối, rồi bấm *Tách*. Các lần tách
trước nằm ở mục *Các lần tách trước*. Chi tiết trong hướng dẫn chi tiết.

## Báo cáo

**Xuất báo cáo tháng.**

1. Mở *Báo cáo → Trung tâm báo cáo*, chọn nhóm (Capacity, Backup, Chi phí…).
2. Chỉnh phạm vi ở dải *Phạm vi* hoặc trong *Tuỳ chọn* của thẻ báo cáo.
3. Bấm PDF hoặc Excel. Số liệu giống hệt trang của tính năng.

Không biết báo cáo nằm ở nhóm nào: gõ vào ô *Tìm báo cáo*, hoặc bấm Ctrl K rồi gõ tên báo cáo.

**Tải lại một bản đã xuất.**

1. Ở Trung tâm báo cáo, bật *Lưu vào Kho báo cáo* trước khi xuất PDF.
2. Mở *Báo cáo → Kho báo cáo*, lọc theo loại hoặc *Chỉ của tôi*.
3. Bấm tên file để tải; cột *Tham số* cho biết phạm vi lúc xuất.

## Ngưỡng & thông báo

Mục đầu tiên của nhóm *Cài đặt* (miền Hệ thống). Chỉ quản trị viên đổi được cài đặt.

- *Tiêu chí & ngưỡng*, *Ngưỡng backup*: từ bao nhiêu thì ICO báo THEO DÕI, CẢNH BÁO, VƯỢT NGƯỠNG.
- *Cảnh báo*: gửi tới đâu (email, Teams, Slack, Telegram, Discord) và từ mức nào.
- *Chi phí & nhắc hạn*: nhắc hạn hợp đồng, license, thanh toán.

**Bật gửi cảnh báo.**

1. Mở *Cài đặt → Cảnh báo*; máy chủ SMTP và các kênh nhận nằm ngay trên trang này.
2. Thêm kênh, tick *Nhận cả cảnh báo vận hành*, rồi bấm *Gửi thử*.
3. Chọn nguồn gửi, mức tối thiểu, giờ im lặng và bấm *Lưu quy tắc*.

Công tắc áp dụng ngay (Tính năng, bật / tắt nguồn, kênh) có nút *Hoàn tác* ở thông báo góc màn hình.

Sửa ở Tiêu chí & ngưỡng, Cảnh báo, Lưu trữ dữ liệu, Ngưỡng backup, AI, Quy tắc đối soát, Site mà chưa lưu: cạnh nút Lưu hiện *Có thay đổi chưa lưu*, rời trang thì ICO hỏi lại.

Cần quyền mà không có: hỏi quản trị viên ICO.

## Dữ liệu & tích hợp

Dành cho quản trị viên ICO.

- Thêm vCenter, NetBackup, storage hoặc nguồn khác: tab *Nguồn dữ liệu*. Mật khẩu được mã hoá; ICO chỉ đọc, không đổi gì trên nguồn.
- Một nguồn báo lỗi: bấm *Nguồn dữ liệu* trên thanh trên cùng để xem nguồn nào, lỗi gì, lần đọc tốt gần nhất.
- Tắt một phần không dùng: tab *Tính năng*.
- Giảm dung lượng cơ sở dữ liệu: tab *Lưu trữ dữ liệu*.
- Chuyển sang máy chủ khác hoặc phòng mất cấu hình: tab *Sao lưu & khôi phục*. File có mật khẩu riêng; mất mật khẩu thì không đọc lại được phần bí mật.

## Quy tắc owner

- VM mới tự vào đúng hệ thống: tab *Gán owner tự động*, thêm quy tắc theo tên, tag hoặc thư mục. Bấm *Chạy thử* để xem VM nào sẽ được gán trước khi áp dụng.
- Hỏi owner xem VM còn dùng không: tab *Rà soát owner*, mở kỳ. Owner nhận email và trả lời trong ICO; ICO nhắc khi gần hạn.

VM đã gán bằng tay luôn thắng quy tắc.

## Truy cập

Dành cho quản trị viên ICO.

- Thêm người dùng, đổi quyền: tab *Người dùng & quyền*.
- Người nghỉ việc hoặc nghi lộ tài khoản: *Khoá* tài khoản cục bộ ở cùng tab. Link mời gửi nhầm: *Huỷ link mời*.
- Đăng nhập bằng tài khoản công ty (SSO) hoặc passkey: tab *Đăng nhập & bảo mật*.
- Đổi logo trên báo cáo PDF: tab *Thương hiệu*.
