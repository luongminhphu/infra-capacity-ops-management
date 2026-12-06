# CF-B3: What-if license tràn ngang + chữ bị cắt (Lý do, Ghi chú, pill)
## Mục tiêu
Trang license không tràn ngang sau khi chạy kịch bản what-if; cột Lý do (VM nghẽn), Ghi chú (EoGS) và pill trong hộp thoại điểm sức khoẻ không bị cắt chữ.
## Bối cảnh
- PLAN-critique-fix2.md PR-B (B-3, B-6). Critique: bảng "Capacity cluster bị ảnh hưởng" (`frontend/js/views/licensing_whatif.js` ~66) không bọc `.table-scroll`; ô HA 2 pill + mũi tên phá `minmax(0,1fr)` của `.lic-2col` (`frontend/css/pages.css` ~227) → trang 1592 / 1440, 749 / 390. Đích mặc định của move_vms trùng nguồn (~17). Nhãn 2 dòng làm lệch hàng ô (~13, MASTER §6: nhãn một dòng, tên + đơn vị).
- Cắt chữ: `contention.js` ~78 (Lý do tràn 52 px ở 1440), `lifecycle.js` ~99 (Ghi chú tràn 118 px), dialog điểm sức khoẻ (`health_score.js`) cắt pill "VƯỢT NGƯỠ…" ở 390.
- Quy tắc 6, 12; skill `web-layout` (ui_audit.js). Không dùng cách cắt + title cho chữ thiết yếu; cho xuống dòng.
## Phạm vi
- Sửa: `licensing_whatif.js`, `contention.js`, `lifecycle.js`, `health_score.js`, CSS ở CUỐI `frontend/css/modules.css` (hoặc sửa luật gốc gây cắt nếu nó chỉ dùng ở đây).
- KHÔNG: executive.js, bom.js, spend*, showback.js, ui.js.
## Yêu cầu
1. Bọc bảng capacity what-if trong `.table-scroll`; ô HA cho phép xuống dòng; cột `.lic-2col` có `min-width:0`.
2. move_vms: nếu `f.target` trống, chọn cluster đầu tiên khác nguồn.
3. Nhãn dài thành nhãn ngắn một dòng (vd "Core / host" + ⓘ `uiInfo`/`data-tip` "trống = như host hiện có"; "Số host giảm" + tip "host nhỏ nhất trước"; "Số VM" + tip "trống = tất cả").
4. Lý do / Ghi chú: xuống dòng (bỏ nowrap / max-width cắt), không tràn khung. Pill trong dialog điểm sức khoẻ không bị cắt ở 390 (cho phép cột co / pill xuống dòng).
## Tiêu chí
- [ ] Demo :8765 (Playwright): chạy cả 5 kịch bản what-if ở `#/license` (tab What-if) → `document.documentElement.scrollWidth <= innerWidth` ở 1440 và 390; move_vms mặc định đích ≠ nguồn.
- [ ] `#/capacity/contention` 1440 và `#/security/lifecycle` 1440: ô Lý do / Ghi chú `scrollWidth <= clientWidth`. Dialog điểm sức khoẻ 390: pill không cắt.
- [ ] ui_audit.js 1440 + 390 các route đụng tới; impeccable hook sạch; `node --check`.
