"""Role × feature-area matrix (PQ): what a full-app account may see and change.

`level(user, area)` is the one decision; `can` / `can_open` / `require_operate` read it. Administrators have every
right, "Chi phí" keeps its own levels (spend/roles.py) and the owner portal its own scope (owners/access.py).
Defaults live here; the table role_permission holds only the cells an admin changed."""
from typing import Any, Dict, Iterable, Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, object_session

from ..models import User
from ..security import get_current_user, is_admin
from .models import RolePermission
from .routes import ALWAYS, CARD_AREA, area_of

LEVELS = ("none", "view", "edit")
RANK = {x: i for i, x in enumerate(LEVELS)}
LEVEL_LABELS = {"none": "Không", "view": "Xem", "edit": "Thao tác"}
DEFAULT_ROLE = "engineer"
NARROWEST_ROLE = "finance"           # where an account goes when Entra withdraws its role: never wider than before
ROLES = {                            # Entra precedence when a token carries several: first match
    "operator": "Vận hành", "engineer": "Kỹ thuật", "auditor": "Kiểm toán", "finance": "Tài chính"}
_ROW = {"n": "none", "v": "view", "e": "edit"}
# area: (label, default level of operator / engineer / auditor / finance)
AREAS = {
    "home": ("Trang chủ, Inbox, KPI", "eevv"),
    "capacity": ("Capacity và sức khoẻ hạ tầng", "evvn"),
    "backup": ("Backup và DR", "evvn"),
    "incidents": ("Sự cố", "eevn"),
    "change": ("Thay đổi, bảo trì, kế hoạch nâng cấp", "evvn"),
    "simulate": ("Mô phỏng, sizing, BOM", "eevn"),
    "demand": ("Nhu cầu hạ tầng (ServiceDesk)", "evvv"),
    "license": ("License", "evvv"),
    "inventory": ("Kiểm kê và đối soát", "evvn"),
    "dcim": ("Trung tâm dữ liệu", "evvv"),
    "owners": ("Hệ thống và Owner", "evvv"),
    "security": ("Bảo mật và tuân thủ", "evvn"),
    "audit": ("Quyền quản trị vCenter, bằng chứng ISO", "nnvn"),
    "iso": ("ISO 27001: tài liệu, lịch, khắc phục", "vvvn"),
}
LOCKED_AREA = "settings"             # administrators only, never in the table
ALLOWED = {"home": ("view", "edit"), "audit": ("none", "view")}      # everything else takes the three levels
DEFAULTS: Dict[str, Dict[str, str]] = {
    role: {a: _ROW[row[i]] for a, (_, row) in AREAS.items()} for i, role in enumerate(ROLES)}


def matrix(db: Session) -> Dict[str, Dict[str, str]]:
    """Effective matrix, read once per DB session (= per request): a change applies to the next request on every pod."""
    got = db.info.get("role_matrix")
    if got is None:
        got = {r: dict(cells) for r, cells in DEFAULTS.items()}
        for p in db.query(RolePermission):
            if p.role in got and p.area in AREAS and p.level in allowed_levels(p.area):
                got[p.role][p.area] = p.level
        db.info["role_matrix"] = got
    return got


def allowed_levels(area: str) -> Iterable[str]:
    return ALLOWED.get(area, LEVELS)


def role_of(user: User) -> str:
    return "admin" if is_admin(user) else (user.app_role or DEFAULT_ROLE)


def level(user: User, area: str) -> str:
    """none | view | edit. Unknown role / area and owner-portal accounts get "none".
    A user outside a DB session is judged by the defaults, not the edited matrix: pass a user loaded from the DB."""
    if (user.access_scope or "full") != "full":
        return "none"
    if is_admin(user):
        return "edit"
    if area not in AREAS:
        return "none"
    db = object_session(user)
    got = (matrix(db) if db is not None else DEFAULTS).get(user.app_role or DEFAULT_ROLE, {}).get(area, "none")
    if user.owner_admin:             # flag "Quản trị Hệ thống & Owner": systems, plus the maintenance windows' page
        got = "edit" if area == "owners" else "view" if area == "change" and got == "none" else got
    return got


def can(user: User, area: str, minimum: str = "view") -> bool:
    return RANK[level(user, area)] >= RANK[minimum]


def can_open(user: User, area, minimum: str = "view") -> bool:
    """`area` as routes.area_of gives it: ALWAYS, one area, a tuple (any of them) or a frozenset (all of them)."""
    if area is ALWAYS:
        return True
    if isinstance(area, frozenset):
        return all(can(user, a, minimum) for a in area)
    return any(can(user, a, minimum) for a in (area if isinstance(area, tuple) else (area,)))


def prune(user: User, payload: Dict[str, Any], areas: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """None for every block whose area the user cannot see: "not shown", never an empty list that reads as "nothing found"."""
    for key, area in (areas or CARD_AREA).items():
        if payload.get(key) is not None and not can_open(user, area):
            payload[key] = None
    return payload


def can_manage_windows(user: User) -> bool:
    """Maintenance windows: "Thao tác" on change, or the owner-admin flag (it had this right before the matrix)."""
    return can(user, "change", "edit") or bool(user.owner_admin)


def areas_of(user: User) -> Dict[str, str]:
    return {a: level(user, a) for a in (*AREAS, LOCKED_AREA)}


def require_operate(request: Request, user: User = Depends(get_current_user)) -> User:
    """Routes that change data of their area. (get_current_user has already checked "Xem".)"""
    if not can_open(user, area_of(request.scope["route"]), "edit"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Vai trò của bạn chỉ được xem phần này. Liên hệ quản trị viên ICO để có quyền Thao tác.")
    return user


require_operate.access = "operate"           # read by api_catalog.access_of


def require_windows(user: User = Depends(get_current_user)) -> User:
    if not can_manage_windows(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cần quyền Thao tác ở phần Thay đổi, bảo trì, hoặc quyền quản trị Hệ thống & Owner.")
    return user


require_windows.access = "operate"


# ---------------------------------------------------------------- changing it
def save_matrix(db: Session, cells: Dict[str, Dict[str, str]], who: str) -> Dict[str, list]:
    """Replace the matrix (missing cells = default). Returns {"role.area": [before, after]} of what changed. Caller commits."""
    if not isinstance(cells, dict):
        raise ValueError("Ma trận không hợp lệ.")
    want = {r: dict(row) for r, row in DEFAULTS.items()}
    for role, row in cells.items():
        if role not in ROLES or not isinstance(row, dict):
            raise ValueError(f"Vai trò “{role}” không chỉnh được.")
        for area, lv in row.items():
            if area not in AREAS or lv not in allowed_levels(area):
                raise ValueError(f"Mức “{lv}” không dùng được cho “{AREAS.get(area, (area,))[0]}”.")
            want[role][area] = lv
    before = matrix(db)
    changed = {f"{r}.{a}": [before[r][a], want[r][a]] for r in ROLES for a in AREAS if before[r][a] != want[r][a]}
    db.query(RolePermission).delete(synchronize_session=False)
    db.add_all(RolePermission(role=r, area=a, level=want[r][a], updated_by=who)
               for r in ROLES for a in AREAS if want[r][a] != DEFAULTS[r][a])
    db.info.pop("role_matrix", None)
    return changed


def apply_entra_role(user: User, role_lists: Dict[str, Iterable[str]], token_roles: Iterable[str]) -> Optional[list]:
    """App role in the token wins. Gone from the token → the narrowest role, so withdrawing one never widens access;
    a role an admin set in ICO is kept. Returns [before, after] when it changed."""
    have = set(token_roles or [])
    granted = next((r for r in ROLES if have & set(role_lists.get(r) or [])), None)
    before = user.app_role or DEFAULT_ROLE
    if granted:
        user.app_role, user.app_role_source = granted, "entra"
    elif user.app_role_source == "entra":
        user.app_role, user.app_role_source = NARROWEST_ROLE, None
    after = user.app_role or DEFAULT_ROLE
    return [before, after] if before != after else None
