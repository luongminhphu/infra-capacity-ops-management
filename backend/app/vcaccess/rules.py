"""vCenter access review rules (N4) — pure, no database. Tiers, principal kinds, grant hashes, V01–V04 and review validity."""
import datetime as dt
import hashlib
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..shared.codes import fnv_code

REVIEW_DAYS = 183
NOT_REVIEWED_ROLES = {-2, -3, -4, -5}          # ReadOnly, View, Anonymous, NoAccess
TIER_A_ROLES = {-1, -6}                        # Admin, NoCryptoAdmin
TIER_A_PREFIXES = ("Authorization.", "Sessions.ImpersonateUser", "Extension.", "Cryptographer.", "VcIdentityProviders.",
                   "Certificate", "Global.Settings", "Global.Licenses", "Host.Local.ManageUserGroups")
PERMISSION_ADMIN = ("Authorization.ModifyPermissions", "Authorization.ModifyRoles")
# Solution users are "<service>-<uuid>" (or at least 8 hex / dash characters after the prefix); a hand-made "machine-ops" is a person.
SYSTEM_USER_RE = re.compile(r"^(?:vpxd-extension|vpxd|vsphere-webclient|vsan-health|machine|wcp|hms|vlcm)-[0-9a-f-]{8,}$|^vclsadmin$")
SYSTEM_GROUPS = {n.lower() for n in (
    "Administrators", "TrustedAdmins", "NsxAdministrators", "NsxAuditors", "NsxViAdministrators", "SyncUsers", "SolutionUsers",
    "ComponentManager.Administrators", "LicenseService.Administrators", "SystemConfiguration.Administrators",
    "SystemConfiguration.BashShellAdministrators", "CAAdmins", "ActAsUsers", "RegistryAdministrator", "AutoUpdate",
    "ServiceProviderUsers", "WorkloadStorage", "DCAdmins", "DCClients", "ExternalIDPUsers")}
LOCAL_DOMAIN = "vsphere.local"   # assumption: built-ins live in the default SSO domain; a renamed domain is treated as person


RULE_TEXT = {"V01": "Tài khoản ICO có quyền ngoài chỉ-đọc", "V02": "Quyền sửa phân quyền gán thẳng cho tài khoản cá nhân",
             "V03": f"Quyền chưa xác nhận hoặc xác nhận quá {REVIEW_DAYS} ngày", "V04": "Tài khoản vsphere.local có quyền quản trị nền tảng"}


def head(items: Sequence[str], n: int, sep: str = ", ") -> str:
    """First n items joined, plus "(+rest)" when more."""
    return sep.join(items[:n]) + (f" (+{len(items) - n})" if len(items) > n else "")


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


SCAN_RIGHTS = frozenset({"Datastore.Browse"})   # ICO may hold these on a vCenter with datastore scanning on (DR R2)
VLCM_READ = "VcIntegrity.lifecycleSoftwareSpecification.Read"
READ_RIGHTS = frozenset({"StorageProfile.View", VLCM_READ})   # SPBM + vLCM compliance read, always allowed for ICO (DR R4, R5)
ALLOWED_WHY = {"Datastore.Browse": "quét datastore", "StorageProfile.View": "storage policy", VLCM_READ: "vLCM"}
ICO_ROLE_OK = frozenset(ALLOWED_WHY)


def ico_allowed(privileges: Sequence[str], allowed) -> bool:
    """True when every right outside System.* is one ICO may hold (`allowed`)."""
    return all(p.startswith("System.") or p in allowed for p in privileges)


def ico_excess(ico: Dict[str, Any], rows: Sequence[Dict[str, Any]]) -> Tuple[List[str], List[Dict[str, Any]]]:
    """What counts against ICO on one vCenter: (rights outside read-only, ICO role rows). With ico["dsScan"] the SCAN_RIGHTS are
    allowed there, and a row counts unless its role holds only System.* + the rights ICO may hold (ICO_ROLE_OK, flag `browseOnly`; READ_RIGHTS are always allowed)."""
    scan = bool(ico.get("dsScan"))
    extra = [p for p in ico.get("icoExtra") or [] if p not in READ_RIGHTS and not (scan and p in SCAN_RIGHTS)]
    return extra, [r for r in rows if not (scan and r.get("browseOnly"))]


def tier(role_id: int, privileges: Sequence[str]) -> Optional[str]:
    """None = outside the review (read-only roles, NoAccess, only System.* rights); A = platform administration; B = VM / data impact."""
    if role_id in NOT_REVIEWED_ROLES:
        return None
    if role_id in TIER_A_ROLES:
        return "A"
    if all(p.startswith("System.") or p in READ_RIGHTS for p in privileges):
        return None
    return "A" if sensitive(privileges) else "B"


def kind(principal: str, is_group: bool, ico_user: Optional[str]) -> str:
    dom, name = split_principal(principal)
    if ico_user and (dom, name) == split_principal(ico_user):
        return "ico"
    if dom == LOCAL_DOMAIN and (name in SYSTEM_GROUPS if is_group else SYSTEM_USER_RE.match(name)):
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
    at / after first_seen; the latest one decides. Persons and built-in groups expire after 183 days; built-in users are confirmed once.
    A review dict may carry `reviewedDate` (Vietnam day, set by the service); else the UTC date is used."""
    ok = [rv for rv in index.get(_key(row), []) if rv["grantHash"] == row["grantHash"] and rv["reviewedAt"] >= row["firstSeen"]]
    if not ok:
        return {"status": "pending", "reviewedAt": None, "reviewedBy": None, "note": None}
    last = max(ok, key=lambda rv: rv["reviewedAt"])
    expires = row["kind"] == "person" or (row["kind"] == "builtin" and bool(row.get("isGroup")))
    expired = expires and (today - (last.get("reviewedDate") or last["reviewedAt"].date())).days > REVIEW_DAYS
    return {"status": "expired" if expired else "confirmed", "reviewedAt": last["reviewedAt"], "reviewedBy": last.get("reviewedBy"),
            "note": last.get("note")}


def _finding(rule: str, level: Optional[str], row: Dict[str, Any], detail: str, *code_parts: Any) -> Dict[str, Any]:
    return {"code": fnv_code(rule, *code_parts), "rule": rule, "level": level, "vcenterKey": row["vcenterKey"],
            "principal": row.get("principal"), "isGroup": row.get("isGroup"), "roleName": row.get("roleName"),
            "entityPath": row.get("entityPath"), "stateId": row.get("id"), "detail": detail}


def findings(state_rows: Sequence[Dict[str, Any]], ico: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """state_rows: camelCase vc_perm_state rows + `sensitive` (the role's tier-A rights) + `review` (review_status); ico:
    [{vcenterKey, icoUser, icoExtra, dsScan?}] (icoExtra None = not checkable: no finding, and the page must not show it as passing)."""
    out: List[Dict[str, Any]] = []
    ico_rows: Dict[str, List[Dict[str, Any]]] = {}
    for r in state_rows:
        if r["kind"] == "ico":
            ico_rows.setdefault(r["vcenterKey"], []).append(r)
    for i in ico:
        extra, mine = ico_excess(i, ico_rows.get(i["vcenterKey"], []))
        if extra or mine:
            parts = []
            if extra:
                parts.append(f"quyền ngoài chỉ-đọc: {head(extra, 5)}")
            if mine:
                parts.append("được gán role " + head([f"{r['roleName']} tại {r.get('entityPath') or r['entityMoid']}" for r in mine], 3, "; "))
            out.append(_finding("V01", "bad", {"vcenterKey": i["vcenterKey"], "principal": i.get("icoUser")},
                                "Tài khoản ICO có " + "; ".join(parts), i["vcenterKey"]))
    for r in state_rows:
        if r["kind"] != "person":
            continue
        parts = (r["vcenterKey"], r["principalKey"], bool(r["isGroup"]), r["roleId"], r["entityMoid"])
        if not r["isGroup"] and (r["roleId"] in TIER_A_ROLES or any(p in r.get("sensitive", ()) for p in PERMISSION_ADMIN)):
            out.append(_finding("V02", "warn", r, "Role có quyền sửa phân quyền gán thẳng cho tài khoản cá nhân", *parts))
        status = r["review"]["status"]
        if status != "confirmed":
            out.append(_finding("V03", "warn", r, "Quyền chưa được xác nhận" if status == "pending"
                                else f"Xác nhận quá {REVIEW_DAYS} ngày", *parts))
        if r["tier"] == "A" and split_principal(r["principal"])[0] == LOCAL_DOMAIN and not r["isGroup"]:
            out.append(_finding("V04", None, r, "Tài khoản cục bộ vsphere.local có quyền quản trị nền tảng", *parts))
    return out
