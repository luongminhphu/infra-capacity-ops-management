# Mục tiêu
File Excel "Danh sách VM theo hệ thống" cho người xem thấy ngay thay đổi của từng hệ thống so với kỳ rà soát owner gần nhất:
VM mới thêm được tô nổi bật, VM đã bỏ khỏi hệ thống hiện gạch ngang.
# Ngoài phạm vi
PDF, trang web, so với kỳ tuỳ chọn trên giao diện (chỉ tham số API), thay đổi cấu hình VM (vCPU / RAM) giữa hai kỳ.
# Ràng buộc & quyết định
- D1 (sửa sau C-55): Mốc so = kỳ rà soát gốc (`review_campaigns.parent_id IS NULL`) gần nhất có nhãn khác kỳ hiện tại (`review.period_label(today)`), hoặc kỳ chọn tay `compare=<nhãn>`; gồm mọi kỳ con (`review.campaign_ids`, cả "/x"). Ảnh chụp thành viên = `review_items` (ci_id, vm_name, vcenter_key, system_id/code/name) — không thêm bảng, không đổi schema.
- D2: Một nguồn số: `owners/inventory.build(..., compare=True)` thêm `baseline {id, label, openedAt}` và mỗi hệ thống `added` (ciId) / `removed` (dòng VM từ review_items, IP qua `vm_ip.attach`); `excel_systems.build_xlsx` vẽ. Không chưa có kỳ nào → như cũ + ghi chú.
- D3: So khớp theo `ci_id` (CI bền qua đổi tên); item `ci_id` NULL (CI bị xoá) → khớp theo (vcenter, tên chữ thường). VM chuyển hệ thống = "Đã bỏ" ở hệ thống cũ + "Mới" ở hệ thống mới.
- D4: Excel: sheet "VM theo hệ thống" thêm cột "So với <kỳ>" (Mới / Đã bỏ / trống); dòng Mới tô nền nhấn (HSC, excel_style), dòng Đã bỏ chữ gạch ngang + xám, nằm cuối nhóm hệ thống; sheet Tổng hợp thêm cột "+ Mới" / "− Đã bỏ"; dòng tiêu đề ghi mốc so. Chú giải một dòng.
- D5 (sửa sau C-57): `GET /api/systems/report.xlsx` mặc định so; `?compare=0` tắt, `?compare=<nhãn kỳ>` chọn mốc. File đính kèm bản nháp email rà soát cũng so (đã lọc owner); dòng Đã bỏ chỉ ghi lý do chung.
- D7 (C-56): hệ thống không có item nào trong mốc → `baselineMissing`, không tô VM là Mới.
- D8 (C-58): lý do: removed `reason` ∈ retired / moved / unassigned; added `movedIn` bool.
- D6: Phạm vi owner (`osc`) lọc cả dòng Đã bỏ: chỉ hệ thống trong phạm vi.
# Tiêu chí hoàn thành
- [ ] Test số liệu: kỳ có A,B ở hệ thống S1; hiện tại S1 có B,C, A chuyển S2 → S1 added=[C], removed=[A]; S2 added=[A]. Không có kỳ → baseline None, không cột so.
- [ ] Test Excel: ô dòng Đã bỏ font.strike = True; dòng Mới có fill; cột so đúng nhãn.
- [ ] `python -m pytest tests -q` pass; test_report_center pass (không thêm export mới).
- [ ] Tài liệu: mục báo cáo VM theo hệ thống trong docs/huong-dan-chi-tiet.md.
# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| SD-1 | inventory.build compare + test số liệu | TB | todo |
| SD-2 | excel_systems vẽ so sánh + route `compare` + test Excel + docs | TB | todo |
