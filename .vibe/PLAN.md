# PLAN — chuỗi "bớt nhập tay" (chủ sản phẩm chọn 23/12/2026)
Làm tuần tự, mỗi mục một PR. Merge: chủ sản phẩm duyệt trước cho mục 4 và 7 (24/12/2026, thẻ "Merge #407, tự merge cả mục 4 và 7"), merge khi test + /security-review đạt.

| Mục | Mô tả | Trạng thái |
|-----|-------|------------|
| 1 NB | Nhận thiết bị theo lô | done (#405) |
| 2 HD | Hộp đề xuất điền dữ liệu | done (#406) |
| 3 ND | Bộ nhân bản: tủ rack, Opex, Capex, gói báo giá, cửa sổ bảo trì lặp lại | done (#407) |
| 4 | Dán là điền: serial hoặc dòng Excel vào form thiết bị | doing |
| 7 | Kiểm kê tủ bằng điện thoại | todo |

Bỏ, không đề xuất lại: 5 (nhật ký diễn tập khôi phục tự ghi), 6 (thanh lý khép vòng).

# Mục 4 DD — Dán là điền
**Mục tiêu**: ở form *Thêm thiết bị* / *Nhân bản*, admin dán một serial hoặc một dòng Excel; ICO điền các ô còn trống từ dòng đó và từ nguồn đã đồng bộ, ghi rõ ô nào lấy từ đâu. Không ghi gì cho tới khi bấm Thêm.
**Ngoài phạm vi**: AI; nhiều dòng (đã có *Nhận theo lô*, báo và chỉ sang đó); form Sửa (đã có *Đề xuất*); gọi trực tiếp nguồn dữ liệu; đoán cột theo nội dung.

## Quyết định
- D1 `POST /api/assets/dc/lookup` `{text, columns?}`, `require_admin`, chỉ đọc DB, không audit. Text ≤ 20.000 ký tự.
- D2 Nguồn = `serial_index` (đã có chỉ mục `serial_key`, dựng lại mỗi vòng; gồm host ảo hoá, OME, storage, Zabbix, IPAM, Opex, sổ) + `serial_alias` + `opex_links([sn])` + `suggest_vendor`. Không đọc lại từng bảng nguồn.
- D3 Chỉ bản ghi `last_seen` ≤ 24 giờ (`monitoring.devices.is_fresh`, như Đề xuất) được điền; cũ hơn chỉ liệt kê kèm ngày thấy lần cuối. Opex không xét tuổi.
- D4 Thứ tự lấy: dòng Excel > OME > ảo hoá > storage > Zabbix > IPAM. Model: OME, ảo hoá, storage, Zabbix (stack nhiều serial thì bỏ, như `zdev.proposals`). Hãng: Dell (OME) hoặc `vendor` bỏ đuôi Inc / Corp. Ngày: ngày giao hàng Dell. Tên: `short_name` của host ảo hoá, rồi IPAM, rồi host Zabbix (không phải thành viên stack), rồi tên OME; bỏ tên là IP hoặc chính serial. Nhóm: ảo hoá / OME → server, storage → storage, Zabbix → network. Loại: ô Excel, không có thì `suggest_kind`, chỉ khi biết nhóm. NCC: `suggest_vendor`, chỉ người có quyền Chi phí; Opex cũng chỉ hiện cho họ.
- D5 Nguồn cho giá trị khác giá trị được chọn (so `norm_model` / `norm_text`) → trả ở `others`, form hiện "nguồn X ghi …", không tự chọn thay.
- D6 SN đã có trong sổ → trả `holder` (id, tên, đã thanh lý chưa) và KHÔNG điền gì; form hiện cảnh báo. SN là linh kiện (`scope=component`) → nói rõ, không điền.
- D7 Dòng Excel: `csv.reader` tab (ô có xuống dòng trong ngoặc kép). Có dòng tiêu đề (`_header`) → đọc đúng luật nhập Excel; tách phần đọc một dòng của `parse` thành `_record` dùng chung. Trả lại `columns` (tên trường theo vị trí); form nhớ ở tuỳ chọn cá nhân `dcPasteCols` (máy chủ kiểm: chỉ tên trường hợp lệ, ≤ 40), gửi lại khi dán dòng không tiêu đề.
- D8 Không tiêu đề và chưa nhớ cột (hoặc ngày không đọc được theo cột đã nhớ): chỉ nhận serial: một ô duy nhất, hoặc đúng một ô có trong `serial_index` / sổ; kèm câu "dán kèm dòng tiêu đề một lần". Không thì 400 nói cách làm.
- D9 Form: chỉ điền ô trống hoặc ô do chính lần dán trước điền (`auto`, như `dcReceive`); ô người dùng đã gõ hoặc bản nhân bản đã chép thì giữ, liệt kê khác biệt. Ô mặc định (Nhóm, Số lượng, Tình trạng) coi là chưa gõ khi form mở trống. Trả lời đến muộn sau một lần dán mới bị bỏ.
- D10 Ô dán là `textarea` (input một dòng nuốt ký tự xuống dòng), tra ngay khi dán, có nút *Tra cứu*. Mọi chuỗi từ nguồn escape.

## Tiêu chí hoàn thành
- [ ] `tests/test_dc_lookup.py`: serial có ở OME + ảo hoá + IPAM + Opex; nguồn cũ; xung đột; stack Zabbix; linh kiện; alias; SN trong sổ; dòng có tiêu đề; dòng theo cột nhớ; ngày hỏng; nhiều dòng 400; user thường 403; không quyền Chi phí không thấy Opex / NCC; không ghi DB
- [ ] `test_dc_assets*.py` vẫn pass sau khi tách `_record`
- [ ] Playwright 1440 + 390: dán serial demo, dán tiêu đề + dòng, dán dòng không tiêu đề, ô đã gõ được giữ; không lệch hàng, không cuộn ngang, không lỗi JS

## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-01 | Backend lookup + pref + test | Cao (endpoint mới) | review |
| T-02 | Form + tài liệu | Thấp | review |
