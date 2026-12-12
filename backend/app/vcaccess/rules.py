"""vCenter access review rules (N4) — pure, no database. Tiers, principal kinds, grant hashes, V01–V04 and review validity."""
import datetime as dt
import hashlib
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..shared.codes import fnv_code

REVIEW_DAYS = 183
NOT_REVIEWED_ROLES = {-2, -3, -4, -5}          # ReadOnly, View, Anonymous, NoAccess
TIER_A_ROLES = {-1, -6}                        # Admin, NoCryptoAdmin
TIER_A_PREFIXES = ("Authorization.", "Sessions.ImpersonateUser", "Extension.", "Cryptographer.", "VcIdentityProviders.",
                   "Certificate", "Global.Settings", "Global.Licenses", "Host.Local.ManageUserGroups")
PERMISSION_ADMIN = ("Authorization.ModifyPermissions", "Authorization.ModifyRoles")
SYSTEM_USER_PREFIXES = ("vpxd-", "vsphere-webclient-", "vsan-health-", "machine-", "vclsadmin", "wcp-", "hms-", "vlcm-")
SYSTEM_GROUPS = {n.lower() for n in (
    "Administrators", "TrustedAdmins", "NsxAdministrators", "NsxAuditors", "NsxViAdministrators", "SyncUsers", "SolutionUsers",
    "ComponentManager.Administrators", "LicenseService.Administrators", "SystemConfiguration.Administrators",
    "SystemConfiguration.BashShellAdministrators", "CAAdmins", "ActAsUsers", "RegistryAdministrator", "AutoUpdate",
    "ServiceProviderUsers", "WorkloadStorage", "DCAdmins", "DCClients", "ExternalIDPUsers")}
LOCAL_DOMAIN = "vsphere.local"


def split_principal(principal: str) -> Tuple[str, str]:
    """(domain, name) lower-cased from DOMAIN\\name or name@domain; domain "" when neither form."""
    p = (principal or "").strip().lower()
    if "\\" in p:
        d, n = p.split("\\", 1)
        return d, n
    if "@" in p:
        n, d = p.rsplit("@", 1)
        return d, n
    return "", p


def sensitive(privileges: Sequence[str]) -> List[str]:
    return sorted({p for p in privileges if p.startswith(TIER_A_PREFIXES)})


def tier(role_id: int, privileges: Sequence[str]) -> Optional[str]:
    """None = outside the review (read-only roles, NoAccess, only System.* rights); A = platform administration; B = VM / data impact."""
    if role_id in NOT_REVIEWED_ROLES:
        return None
    if role_id in TIER_A_ROLES:
        return "A"
    if all(p.startswith("System.") for p in privileges):
        return None
    return "A" if sensitive(privileges) else "B"


def kind(principal: str, is_group: bool, ico_user: Optional[str]) -> str:
    dom, name = split_principal(principal)
    if ico_user and (dom, name) == split_principal(ico_user):
        return "ico"
    if dom == LOCAL_DOMAIN and (name in SYSTEM_GROUPS if is_group else name.startswith(SYSTEM_USER_PREFIXES)):
        return "builtin"
    return "person"


def grant_hash(role_id: int, propagate: bool, privileges: Sequence[str]) -> str:
    return hashlib.sha256(f"{role_id}|{int(bool(propagate))}|{','.join(sorted(privileges))}".encode()).hexdigest()[:16]


def _key(r: Dict[str, Any]) -> Tuple:
    return (r["vcenterKey"], r["principalKey"], bool(r["isGroup"]), r["roleId"], r["entityMoid"])


def review_index(reviews: Sequence[Dict[str, Any]]) -> Dict[Tuple, List[Dict[str, Any]]]:
    out: Dict[Tuple, List[Dict[str, Any]]] = {}
    for rv in reviews:
        out.setdefault(_key(rv), []).append(rv)
    return out


def review_status(row: Dict[str, Any], index: Dict[Tuple, List[Dict[str, Any]]], today: dt.date) -> Dict[str, Any]:
    """confirmed (valid) | expired (person, > 183 days) | pending. A review counts only for the same grant_hash and when made
    at / after first_seen; the latest one decides. Built-in principals are confirmed once and never expire."""
    ok = [rv for rv in index.get(_key(row), []) if rv["grantHash"] == row["grantHash"] and rv["reviewedAt"] >= row["firstSeen"]]
    if not ok:
        return {"status": "pending", "reviewedAt": None, "reviewedBy": None, "note": None}
    last = max(ok, key=lambda rv: rv["reviewedAt"])
    expired = row["kind"] == "person" and (today - last["reviewedAt"].date()).days > REVIEW_DAYS
    return {"status": "expired" if expired else "confirmed", "reviewedAt": last["reviewedAt"], "reviewedBy": last.get("reviewedBy"),
            "note": last.get("note")}


def _finding(rule: str, level: Optional[str], row: Dict[str, Any], detail: str, *code_parts: Any) -> Dict[str, Any]:
    return {"code": fnv_code(rule, *code_parts), "rule": rule, "level": level, "vcenterKey": row["vcenterKey"],
            "principal": row.get("principal"), "isGroup": row.get("isGroup"), "roleName": row.get("roleName"),
            "entityPath": row.get("entityPath"), "stateId": row.get("id"), "detail": detail}


def findings(state_rows: Sequence[Dict[str, Any]], ico: Sequence[Dict[str, Any]], reviews: Sequence[Dict[str, Any]],
             today: dt.date) -> List[Dict[str, Any]]:
    """state_rows: camelCase vc_perm_state rows + `sensitive` (the role's tier-A rights); ico: [{vcenterKey, icoUser, icoExtra}]
    (icoExtra None = not checkable: no finding, and the page must not show it as passing); reviews: camelCase vc_perm_review rows."""
    out: List[Dict[str, Any]] = []
    for i in ico:
        if i.get("icoExtra"):
            out.append(_finding("V01", "bad", {"vcenterKey": i["vcenterKey"], "principal": i.get("icoUser")},
                                f"Tài khoản ICO có quyền ngoài chỉ-đọc: {', '.join(i['icoExtra'][:5])}"
                                + (f" (+{len(i['icoExtra']) - 5})" if len(i["icoExtra"]) > 5 else ""), i["vcenterKey"]))
    idx = review_index(reviews)
    for r in state_rows:
        if r["kind"] != "person":
            continue
        parts = (r["vcenterKey"], r["principalKey"], bool(r["isGroup"]), r["roleId"], r["entityMoid"])
        if not r["isGroup"] and any(p in r.get("sensitive", ()) for p in PERMISSION_ADMIN):
            out.append(_finding("V02", "warn", r, "Role có quyền sửa phân quyền gán thẳng cho tài khoản cá nhân", *parts))
        st = review_status(r, idx, today)
        if st["status"] != "confirmed":
            out.append(_finding("V03", "warn", r, "Quyền chưa được xác nhận" if st["status"] == "pending"
                                else f"Xác nhận quá {REVIEW_DAYS} ngày", *parts))
        if r["tier"] == "A" and split_principal(r["principal"])[0] == LOCAL_DOMAIN and not r["isGroup"]:
            out.append(_finding("V04", None, r, "Tài khoản cục bộ vsphere.local có quyền quản trị nền tảng", *parts))
    return out
