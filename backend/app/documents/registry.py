"""Document codes, kinds, areas and classification levels (pure data; the owner approved them as defaults on 26/12/2026).

One report_key per report: its PDF and Excel share it, `exports.py` names it per file (`doc`). An administrator overrides
code, version and level in Cài đặt → Thương hiệu (documents/service.py); the table keeps only what was edited."""
from typing import Dict, NamedTuple, Optional, Tuple

KINDS = {"QT": "Quy trình", "HD": "Hướng dẫn", "BM": "Biểu mẫu và biên bản", "BC": "Báo cáo"}
AREAS = {"HT": "Vận hành hạ tầng", "BK": "Backup và khôi phục", "AT": "An toàn thông tin", "TS": "Tài sản và trung tâm dữ liệu",
         "HS": "Hệ thống và owner", "TC": "License, đầu tư và tài chính"}
CLASSIFICATIONS = {"public": "CÔNG KHAI", "internal": "NỘI BỘ", "restricted": "HẠN CHẾ", "confidential": "BẢO MẬT"}     # low → high
DEFAULT_CLASSIFICATION = "restricted"
DEFAULT_VERSION = "0.1"                    # a draft until HSC issues the document


class Doc(NamedTuple):
    code: str
    title: str
    classification: str = DEFAULT_CLASSIFICATION
    signers: Optional[Tuple[str, ...]] = ()        # who signs the printed PDF, left to right; () = no block, None = pdf_kit.report_page does not draw this report


_IN, _CONF = "internal", "confidential"
# Roles approved by the owner on 26/12/2026; an administrator may change them. The inventory form and the sizing proposal draw their own block.
_OPS = ("Kỹ sư Hạ tầng", "Trưởng phòng Hạ tầng", "Giám đốc IT")
_CHANGE = ("Người thực hiện", "Người kiểm tra", "Đại diện CAB")
_ACCESS = ("Kỹ sư Hạ tầng", "Trưởng phòng An toàn thông tin", "Giám đốc IT")
_INVEST = ("Người đề xuất", "Giám đốc IT, FAD", "Cấp có thẩm quyền")
DEFAULTS: Dict[str, Doc] = {
    "monthly": Doc("ITD-BC-HT-01", "Vận hành tháng", _IN, signers=_OPS),
    "capacity": Doc("ITD-BC-HT-02", "Capacity", signers=None),
    "incidents": Doc("ITD-BC-HT-03", "Sự cố và SLA tháng"),
    "infra": Doc("ITD-BC-HT-04", "Sức khoẻ hạ tầng"),
    "hardware": Doc("ITD-BC-HT-05", "Sức khoẻ phần cứng"),
    "vm-plan": Doc("ITD-BC-HT-06", "Kế hoạch tối ưu VM"),
    "rollout": Doc("ITD-BC-HT-07", "Kế hoạch nâng cấp theo đợt", signers=_CHANGE),
    "xcheck": Doc("ITD-BC-HT-08", "Đối soát dữ liệu"),
    "prechange": Doc("ITD-BM-HT-01", "Biên bản kiểm tra trước thay đổi", signers=_CHANGE),
    "backup": Doc("ITD-BC-BK-01", "Backup", signers=None),
    "backup-diagnose": Doc("ITD-BC-BK-02", "Chẩn đoán lỗi backup"),
    "flex": Doc("ITD-BC-BK-03", "Flex Appliance"),
    "dr": Doc("ITD-BC-BK-04", "Khôi phục và DR"),
    "outage": Doc("ITD-BC-BK-05", "Mô phỏng sự cố"),
    "ransomware": Doc("ITD-BC-AT-01", "Sẵn sàng chống ransomware", _CONF),
    "vcaccess": Doc("ITD-BC-AT-02", "Quyền quản trị vCenter", _CONF, signers=_ACCESS),
    "endpoint": Doc("ITD-BC-AT-03", "Bảo vệ endpoint", _CONF),
    "agents": Doc("ITD-BC-AT-04", "Tuân thủ agent tiêu chuẩn", _CONF),
    "baseline": Doc("ITD-BC-AT-05", "Baseline cấu hình", _CONF),
    "lifecycle": Doc("ITD-BC-AT-06", "Vòng đời và bản vá", _CONF),
    "evidence": Doc("ITD-BC-AT-07", "Bằng chứng ISO 27001", _CONF),
    "iso-period": Doc("ITD-BC-AT-08", "Báo cáo kỳ ISO 27001", _CONF, signers=_ACCESS),
    "asset-summary": Doc("ITD-BC-TS-01", "Tổng hợp tài sản và license"),
    "dc-catalog": Doc("ITD-BC-TS-02", "Danh mục thiết bị và tủ"),
    "dc-aged": Doc("ITD-BC-TS-03", "Thiết bị dùng từ 5 năm", signers=_INVEST),
    "racks": Doc("ITD-BC-TS-04", "Rack và điện"),
    "rack-elevation": Doc("ITD-BC-TS-05", "Bản vẽ mặt tủ", signers=None),
    "ci": Doc("ITD-BC-TS-06", "Sổ CI", signers=None),
    "dc-inventory": Doc("ITD-BM-TS-01", "Biên bản kiểm kê thiết bị", signers=None),
    "systems-vm": Doc("ITD-BC-HS-01", "VM theo hệ thống"),
    "review": Doc("ITD-BC-HS-02", "Kết quả rà soát owner", signers=_ACCESS),
    "showback": Doc("ITD-BC-HS-03", "Chi phí hạ tầng theo hệ thống", _CONF),
    "reclaim": Doc("ITD-BC-HS-04", "Dọn rác hệ thống", _CONF, signers=None),
    "annual": Doc("ITD-BC-HS-05", "Tổng kết nhu cầu năm và kế hoạch năm sau", signers=_OPS),
    "provision": Doc("ITD-BC-HS-06", "Đối soát VM cấp mới"),
    "license": Doc("ITD-BC-TC-01", "Tóm tắt license", signers=None),
    "sizing": Doc("ITD-BC-TC-02", "Đề xuất cấu hình máy chủ", _CONF, signers=None),
    "budget": Doc("ITD-BC-TC-03", "Kế hoạch ngân sách IT", _CONF, signers=None),
    "budget-plan": Doc("ITD-BC-TC-04", "Kế hoạch ngân sách năm sau", _CONF, signers=None),
    "procurement": Doc("ITD-BC-TC-05", "Tờ trình và hồ sơ mua sắm năm sau", _CONF, signers=None),
    "projects": Doc("ITD-BC-TC-06", "Danh mục dự án", _CONF, signers=None),
    "project": Doc("ITD-BC-TC-07", "Hồ sơ dự án", _CONF, signers=_INVEST),
    "solution": Doc("ITD-BC-TC-08", "So sánh phương án và TCO", _CONF, signers=_INVEST),
    "quotes": Doc("ITD-BC-TC-09", "So sánh và đánh giá báo giá", _CONF, signers=None),
    "vendor-quote": Doc("ITD-BC-TC-10", "Báo giá hãng", _CONF, signers=None),
}
