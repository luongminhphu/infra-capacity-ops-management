"""API catalog: every `/api` route of the app described from its own declaration (tag, dependencies, parameters).

One source for the admin page "Thư viện API" and the JS client generator (scripts/gen_api_client.py). Nothing is
registered by hand: the group comes from the router tag (GROUPS maps it to a label and a JS namespace), the minimum
access from the dependency tree, the parameters from FastAPI's own dependant."""
import re
from typing import Any, Dict, List

from fastapi import params as fa_params
from fastapi.dependencies.utils import get_flat_dependant
from fastapi.routing import APIRoute

from .owners.access import get_owner_user, get_reviewer
from .access.routes import ALWAYS, area_of
from .security import get_current_user, get_session_user, require_admin
from .spend.roles import RANK as SPEND_RANK

# tag -> (Vietnamese label, JS namespace under `api`). Namespaces must not collide with the flat functions of js/api.js.
GROUPS: Dict[str, tuple] = {
    "auth": ("Đăng nhập & tài khoản", "auth"),
    "health": ("Sức khoẻ ứng dụng", "health"),
    "vcenters": ("vCenter", "vcenters"),
    "dashboard": ("Dashboard", "dashboard"),
    "data": ("Dữ liệu kiểm kê", "data"),
    "compliance": ("Compliance", "compliance"),
    "import": ("Nhập dữ liệu", "imports"),
    "export": ("Xuất dữ liệu", "exportFiles"),
    "exports": ("Danh mục file xuất", "exports"),
    "reports": ("Báo cáo", "reports"),
    "settings": ("Cài đặt", "settings"),
    "sizing": ("Sizing", "sizing"),
    "licensing": ("License", "licensing"),
    "backup": ("Backup", "backup"),
    "admin": ("Quản trị hệ thống", "admin"),
    "retention": ("Lưu trữ dữ liệu", "retention"),
    "config_backup": ("Sao lưu & khôi phục cấu hình", "configBackup"),
    "app-config": ("Cấu hình ứng dụng", "appConfig"),
    "sources": ("Nguồn dữ liệu", "sources"),
    "spend": ("Chi phí & Hợp đồng", "spend"),
    "spend-admin": ("Chi phí: quản trị", "spendAdmin"),
    "spend-capex": ("Chi phí: Capex", "spendCapex"),
    "spend-plans": ("Chi phí: kế hoạch", "spendPlans"),
    "spend-import": ("Chi phí: nhập Excel", "spendImport"),
    "spend-reports": ("Chi phí: báo cáo", "spendReports"),
    "spend-contracts": ("Chi phí: hợp đồng", "spendContracts"),
    "spend-proposals": ("Chi phí: tờ trình", "spendProposals"),
    "spend-payments": ("Chi phí: đợt thanh toán", "spendPayments"),
    "spend-docs": ("Chi phí: hồ sơ chứng từ", "spendDocs"),
    "spend-quotes": ("Chi phí: báo giá", "spendQuotes"),
    "spend-renovations": ("Chi phí: cải tạo", "spendRenovations"),
    "home": ("Trang chủ & Inbox", "home"),
    "usage": ("Mức dùng ứng dụng", "usage"),
    "infra": ("Sức khoẻ hạ tầng", "infra"),
    "entities": ("Tìm kiếm & thẻ đối tượng", "entities"),
    "ai": ("AI", "ai"),
    "ai-data": ("AI: dữ liệu", "aiData"),
    "report-archive": ("Kho báo cáo", "reportArchive"),
    "admin-users": ("Người dùng & quyền", "adminUsers"),
    "bom": ("Chuẩn hoá BOM", "bom"),
    "solution": ("Giải pháp", "solution"),
    "dc-assets": ("Thiết bị Data Center", "dcAssets"),
    "racks": ("Rack & điện", "racks"),
    "cmdb": ("Sổ CI", "cmdb"),
    "incidents": ("Sự cố", "incidents"),
    "baseline": ("Baseline cấu hình", "baseline"),
    "vcaccess": ("Quyền quản trị vCenter", "vcaccess"),
    "lifecycle": ("Vòng đời & bảo mật", "lifecycle"),
    "contention": ("Hiệu suất VM", "contention"),
    "dr": ("Khôi phục & DR", "dr"),
    "showback": ("Showback", "showback"),
    "health-score": ("Điểm sức khoẻ", "healthScore"),
    "monthly-report": ("Báo cáo tháng", "monthlyReport"),
    "evidence": ("Bằng chứng ISO 27001", "evidence"),
    "iso": ("ISO 27001: tài liệu, lịch, khắc phục", "iso"),
    "changes": ("Nhật ký thay đổi", "changes"),
    "itsm": ("ServiceDesk Plus", "itsm"),
    "hardware": ("Máy chủ", "hardware"),
    "correlation": ("Đối soát dữ liệu", "correlation"),
    "endpoint": ("Bảo vệ endpoint", "endpoint"),
    "agent_compliance": ("Tuân thủ agent", "agentCompliance"),
    "sla": ("SLA & bảo trì", "sla"),
    "outage": ("Mô phỏng sự cố", "outage"),
    "prechange": ("Kiểm tra trước thay đổi", "prechange"),
    "ransomware": ("Sẵn sàng ransomware", "ransomware"),
    "rollout": ("Kế hoạch nâng cấp", "rollout"),
    "owners": ("Hệ thống & Owner", "owners"),
    "owner-portal": ("Cổng Owner", "ownerPortal"),
    "owner-reviews": ("Rà soát owner", "ownerReviews"),
}

# Dependencies that only turn query parameters into a value; they carry no access rule.
# Matched by module + name, not by object: the three router ones cannot be imported here without a cycle.
_PARAM_DEPS = {"app.database.get_db", "app.scope.owner_scope_query", "app.routers.backup.offload_scenario",
               "app.routers.correlation.device_filter", "app.routers.outage._simulation"}
_AUTH_ORDER = ("admin", "spend", "owner_admin", "operate", "owner", "user", "session", "public")


def _calls(dependant, acc: list) -> list:
    for d in dependant.dependencies:
        acc.append(d)
        _calls(d, acc)
    return acc


def _has_auth(dependant) -> bool:
    return any(d.call in (get_current_user, get_session_user) for d in _calls(dependant, []))


def access_of(route: APIRoute) -> str:
    """Narrowest access rule found in the dependency tree (router dependencies included): a minimum, not a guarantee."""
    deps = _calls(route.dependant, [])
    found = {"public"}
    spend_roles = []
    other = None
    for d in deps:
        fn = d.call
        if fn is require_admin:
            found.add("admin")
        elif getattr(fn, "access", None) in ("owner_admin", "operate"):    # routers.owners.require_owner_admin, access.require_operate
            found.add(fn.access)
        elif fn in (get_owner_user, get_reviewer):
            found.add("owner")
        elif fn is get_current_user:
            found.add("user")
        elif fn is get_session_user:
            found.add("session")
        elif hasattr(fn, "role"):
            spend_roles.append(fn.role)
        elif fn is not None and f"{fn.__module__}.{fn.__qualname__}" not in _PARAM_DEPS and _has_auth(d):
            other = fn.__name__
    spend_roles = [r for r in spend_roles if r == "admin" or r in SPEND_RANK]
    if spend_roles:
        found.add("spend")
    level = next(x for x in _AUTH_ORDER if x in found)
    if level == "spend":
        return "spend:" + max(spend_roles, key=lambda r: SPEND_RANK.get(r, len(SPEND_RANK)))
    if other and level == "user":
        return "other:" + other
    return level


def _feature_of(route: APIRoute):
    for d in _calls(route.dependant, []):
        f = getattr(d.call, "feature", None)
        if f:
            return f
    return None


def _area_out(area) -> List[str]:
    """Areas of the role matrix that open the route; [] = every full-app account."""
    return [] if area is ALWAYS else sorted(area) if isinstance(area, frozenset) else list(area) if isinstance(area, tuple) else [area]


def _camel(name: str) -> str:
    head, *rest = [p for p in name.split("_") if p]
    return head + "".join(p[:1].upper() + p[1:] for p in rest)


def build(app) -> List[Dict[str, Any]]:
    items = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api"):
            continue
        flat = get_flat_dependant(route.dependant)
        form = any(isinstance(b.field_info, fa_params.Form) for b in flat.body_params)    # File is a Form subclass
        body = "form" if form else ("json" if flat.body_params else "none")
        tag = (route.tags or [""])[0]
        label, ns = GROUPS.get(tag, ("", ""))
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            items.append({
                "method": method, "path": route.path, "name": route.name, "jsName": _camel(route.name),
                "group": tag, "groupLabel": label, "ns": ns, "summary": route.summary or "",
                "pathParams": re.findall(r"{(\w+)(?::\w+)?}", route.path),
                "queryParams": [{"name": q.name, "required": q.field_info.is_required()} for q in flat.query_params],
                "body": body, "access": access_of(route), "area": _area_out(area_of(route)), "feature": _feature_of(route),
            })
    return sorted(items, key=lambda i: (i["ns"], i["path"], i["method"]))


def groups() -> List[Dict[str, str]]:
    return [{"tag": t, "label": lbl, "ns": ns} for t, (lbl, ns) in GROUPS.items()]
