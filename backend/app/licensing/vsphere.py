"""Pure vSphere license maths (D-R3-5): merge keys across vCenters, key level, hosts without a real license,
reconcile with the hand-declared entitlement, idle keys. No DB, no I/O.

Datetimes are naive UTC like the rest of the codebase; `expiresAt` is an ISO string ('...Z' accepted).
"""
from datetime import datetime

from ..shared.levels import worst
from ..timeutil import parse_iso_utc


def merge_keys(licenses_by_vc: dict) -> list[dict]:
    """One row per keyId. Same (total, used) in every vCenter = Linked Mode (one copy); otherwise total = max and used = sum
    over the distinct (total, used) pairs (a linked group counts once next to a standalone vCenter)."""
    groups: dict[str, list[tuple[str, dict]]] = {}
    for vc, lics in licenses_by_vc.items():
        for lic in lics or []:
            groups.setdefault(lic["keyId"], []).append((vc, lic))
    out = []
    for key_id, items in groups.items():
        first = items[0][1]
        pairs = {(float(l.get("total") or 0), float(l.get("used") or 0)) for _, l in items}
        linked = len(pairs) == 1
        total, used = max(p[0] for p in pairs), sum(p[1] for p in pairs)     # one pair: both are that pair
        out.append({
            "keyId": key_id, "keyTail": first.get("keyTail"), "name": first.get("name"),
            "editionKey": first.get("editionKey"), "costUnit": first.get("costUnit"),
            "expiresAt": first.get("expiresAt"), "eval": bool(first.get("eval")),
            "total": total, "used": used, "free": None if total <= 0 else max(0.0, total - used),
            "linked": linked, "note": None if linked or first.get("eval") else f"Số đã dùng cộng từ {len(pairs)} nhóm vCenter",
            "vcenters": sorted({vc for vc, _ in items}),
        })
    return out


def key_level(k: dict, assigned_hosts: int, now: datetime) -> tuple[str, str]:
    """(level, Vietnamese reason). total <= 0 = unlimited (no count-based overrun)."""
    exp = parse_iso_utc(k.get("expiresAt"))
    total, used = k.get("total") or 0, k.get("used") or 0
    if exp and exp < now:
        if used == 0 and assigned_hosts == 0:      # an old key left in the inventory: clean-up, not an overrun
            return "warn", "Đã hết hạn, không còn dùng — gỡ khỏi vCenter"
        return "crit", "Đã hết hạn"
    if total > 0 and used > total:
        return "crit", "Dùng vượt số lượng được cấp"
    if k.get("eval") and assigned_hosts > 0:
        return "bad", f"Dùng thử, {assigned_hosts} host đang gán"
    if exp:
        days = (exp - now).days
        if days <= 30:
            return "bad", f"Còn {days} ngày hết hạn"
        if days <= 90:
            return "warn", f"Còn {days} ngày hết hạn"
    return "ok", "Bình thường"


def unlicensed_hosts(licenses_by_vc: dict, assigns_by_vc: dict, hosts: list, read_vcs: set) -> dict:
    """Connected hosts on an eval key or with no assignment row. vCenters without any host assignment row are
    reported in `noHostAssignments` (e.g. VCF 9 file licensing) and not judged; unread vCenters in `unread`."""
    real_keys = {vc: {l["keyId"] for l in lics or [] if not l.get("eval")} for vc, lics in licenses_by_vc.items()}
    rows, no_assign, unread = [], [], []
    by_vc: dict[str, list] = {}
    for h in hosts:
        by_vc.setdefault(h["vcenterKey"], []).append(h)
    for vc, vc_hosts in by_vc.items():
        if vc not in read_vcs:
            unread.append(vc)
            continue
        host_rows = [a for a in assigns_by_vc.get(vc, []) if a.get("kind") == "host"]
        if not host_rows:
            no_assign.append(vc)
            continue
        by_name: dict[str, list] = {}
        for a in host_rows:
            by_name.setdefault(str(a.get("entityName", "")).lower(), []).append(a)
        for h in vc_hosts:
            if not h.get("connected"):
                continue
            mine = by_name.get(str(h["host"]).lower(), [])
            if not mine:
                reason = "Chưa gán license"
            elif any(a["keyId"] in real_keys.get(vc, ()) for a in mine):
                continue
            else:       # eval key, or an assignment whose key is not in this vCenter's list: not a real license
                reason = "Đang dùng thử" if any(a["keyId"].endswith(":eval") for a in mine) else "License không có trong danh sách key"
            rows.append({"vcenterKey": vc, "host": h["host"], "cluster": h.get("cluster"), "reason": reason})
    return {"hosts": rows, "noHostAssignments": sorted(no_assign), "unread": sorted(unread)}


def reconcile(keys: list[dict], entitled: dict, complete: bool = True) -> dict:
    """Σ total of real esx.* keys vs hand-declared entitlement (one number per group, not per cluster). complete = every
    vCenter in scope was read and the scope is the whole estate; otherwise no level ("chưa đủ dữ liệu")."""
    sums = {"core": 0.0, "cpuPackage": 0.0}
    not_compared = []
    for k in keys:
        if not str(k.get("editionKey") or "").startswith("esx.") or k.get("eval"):
            continue
        unit = str(k.get("costUnit") or "")
        if unit in ("core", "cpuCore"):
            sums["core"] += k["total"]
        elif unit.startswith("cpuPackage"):          # cpuPackage:Ncore = per CPU, capped at N cores each
            sums["cpuPackage"] += k["total"]
        else:
            not_compared.append(k["keyId"])
    out = {}
    for g, units in sums.items():
        declared = entitled.get(g)
        diff = level = None
        if not complete:
            reason = "chưa đủ dữ liệu để đối chiếu"
        elif declared is None:
            reason = "chưa khai"
        else:
            diff = units - declared
            level, reason = ("warn", "Lệch với số đã khai") if diff else ("ok", "Khớp")
        out[g] = {"vcenterUnits": units, "declared": declared, "diff": diff, "level": level, "reason": reason}
    out["notCompared"] = not_compared
    return out


def idle_keys(keys: list[dict]) -> list[dict]:
    """Unused (used == 0, no host assigned), not eval — expired ones included (leftovers to remove)."""
    return [k for k in keys if (k.get("used") or 0) == 0 and not k.get("hostCount") and not k.get("eval")]


def merged(licenses_by_vc: dict, assigns_by_vc: dict, now: datetime) -> list[dict]:
    """merge_keys + per key: hostCount (distinct vCenter + host entity), expired, level, reason."""
    hosts: dict[str, set] = {}
    for vc, rows in assigns_by_vc.items():
        for a in rows:
            if a.get("kind") == "host":
                hosts.setdefault(a.get("keyId"), set()).add((vc, a["entityId"]))
    keys = merge_keys(licenses_by_vc)
    for k in keys:
        k["hostCount"] = sum(1 for vc, _ in hosts.get(k["keyId"], ()) if vc in k["vcenters"])
        exp = parse_iso_utc(k.get("expiresAt"))
        k["expired"] = bool(exp and exp < now)
        k["level"], k["reason"] = key_level(k, k["hostCount"], now)
    return keys


def report(licenses_by_vc, assigns_by_vc, hosts, read_vcs, entitled, now, whole_estate: bool = True) -> dict:
    keys = merged(licenses_by_vc, assigns_by_vc, now)
    unl = unlicensed_hosts(licenses_by_vc, assigns_by_vc, hosts, read_vcs)
    complete = whole_estate and bool(licenses_by_vc) and set(licenses_by_vc) <= set(read_vcs)
    rec = reconcile([k for k in keys if not k["expired"]], entitled, complete)   # expired keys entitle nothing
    levels = [k["level"] for k in keys] + ["bad" if unl["hosts"] else "ok"]
    levels += [g["level"] for g in (rec["core"], rec["cpuPackage"]) if g["level"]]
    return {"keys": keys, "unlicensed": unl, "reconcile": rec, "idle": idle_keys(keys), "level": worst(*levels)}
