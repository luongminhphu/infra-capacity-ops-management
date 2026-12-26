# Log
- LK-4b 26/12: Opus tự code (nối vào `_Correlator`, `slow_volumes`), Gate 2 hai vòng, simplify + security review xong.
- ISO-5 26/12: Opus tự code (nối vào các hàm sẵn có), Gate 1 + Gate 2 hai vòng (PASS), simplify + security review xong.
- RV 26/12: Opus tự code, Gate 1 + Gate 2 mỗi PR một vòng, simplify + security review xong.
- IP360 26/12: Opus tự code (nối các hàm sẵn có), Gate 1 hai vòng, Gate 2 một vòng, simplify + security review xong. Simplify không sửa: nạp cả `Ci` mỗi liên kết (5.003 VM: 0,26 giây), chuyển hàm IPAM sang gói `ipam`, cờ `owner` của `enVmInfoHtml`.
- VN 26/12: Opus tự code, Gate 1 + Gate 2 mỗi cổng một vòng, simplify + security review xong. Simplify không sửa: đọc QueryNetworkHint thưa hơn mỗi lượt, chữ hoa trong `owner_ref`, gộp hai hàm dựng port group, `read` ghi thẳng vào dòng host / VM.
- DT 26/12: Opus tự code (một luật, một route hoàn tác), Gate 1 + Gate 2 mỗi cổng một vòng, simplify + security review xong.
