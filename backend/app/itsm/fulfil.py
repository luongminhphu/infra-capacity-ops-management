"""New-VM request ↔ the VM that was really built (provisioning check).

One source of numbers for the "Đối soát cấp mới" tab, the VM card, the PDF / Excel and rule X07.
Pure part: read_* (free text of the request), check_line (points of one line against one VM), request_status.
Database part: load (batched, no per-VM queries), report, for_vm.

A VM is judged as handed over: the first snapshot taken after the request was resolved (a later RAM upgrade does not make
it "diff"); no such snapshot → the latest one (basis "latest"). A value the request does not give is "na", one we cannot
read is "nodata" — never "diff". Disk only counts when it is SHORT by more than 10 % (disk_prov_gb includes swap)."""
import datetime as dt
import ipaddress
import json
import re
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from ..shared.identity import ip_for_identity
from ..shared.text import norm_text
from ..timeutil import parse_iso_to_vn_str, to_iso_utc
from .link import WINDOW_AFTER, sdp_base, sdp_url
from .models import CLOSED_WORDS

SETTLE = dt.timedelta(days=7)                    # backup / monitoring may still be on its way this long after hand-over
DISK_SHORT = 0.10
STATUS_LABELS = {"processing": "Đang xử lý", "ok": "Đạt", "diff": "Lệch", "wait": "Chờ", "missing": "Chưa thấy VM",
                 "unlinked": "Chưa ghép được", "retired": "Đã thu hồi", "nodata": "Thiếu dữ liệu"}
RANK = ("diff", "missing", "unlinked", "nodata", "wait", "processing", "retired", "ok")      # worst first
POINT_NAMES = {"vcpu": "vCPU", "ramGB": "RAM (GB)", "diskGB": "Disk (GB)", "ip": "IP", "subnet": "Subnet", "os": "HĐH",
               "backup": "Backup", "monitoring": "Giám sát", "owner": "Hệ thống"}
POINTS = tuple(POINT_NAMES)

_IP_RE = re.compile(r"(?<![\d.])((?:\d{1,3}\.){3}\d{1,3})(?![\d.])(?:/(\d{1,2})(?!\d))?")
_NET_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}/\d{1,2}(?!\d)")
_YES = ("daily", "weekly", "monthly", "full", "incr", "hang ngay", "hang tuan", "hang thang")
_YES_EXACT = {"co", "yes", "y", "x", "true", "1", "ok", "can"}
_NO_EXACT = {"khong", "no", "none", "false", "0"}


# ---------- pure readers ----------

def read_backup(text: Any) -> Optional[str]:
    """"yes" (Có / Daily / a policy name), "no" (Không / None), None (empty / N/A / cannot tell)."""
    t = norm_text(str(text or ""))
    first = t.split(" ")[0]
    if first in _NO_EXACT:                          # negatives first: "Không cần backup" is a no, not a policy name
        return "no"
    if first in _YES_EXACT or any(w in t for w in _YES):        # "Có (Zabbix)" → first word "co"
        return "yes"
    return None


def read_ips(text: Any) -> Set[str]:
    """IPv4 tokens of a free text ("10.1.2.3/24, 10.1.2.4" → 2); invalid ones (300.1.1.1) and the network address of a
    written network ("10.1.2.0/24") are dropped."""
    out = set()
    for tok, plen in _IP_RE.findall(str(text or "")):
        ip = ip_for_identity(tok)
        if not ip:
            continue
        if plen and int(plen) <= 30:
            try:
                if ipaddress.IPv4Network(f"{ip}/{plen}", strict=False).network_address == ipaddress.IPv4Address(ip):
                    continue
            except ValueError:
                pass
        out.add(ip)
    return out


def read_subnet(text: Any) -> Optional[ipaddress.IPv4Network]:
    """First a.b.c.d/n of the text as a network (host bits allowed); None when there is none."""
    for tok in _NET_RE.findall(str(text or "")):
        try:
            return ipaddress.IPv4Network(tok, strict=False)
        except ValueError:
            continue
    return None


def _family(category: Optional[str]) -> Optional[str]:
    return {"windows_server": "windows", "windows_client": "windows", "linux": "linux"}.get(category or "")


def show(v: Any) -> str:
    """A point value as text (lists joined, None = "—")."""
    return ", ".join(str(x) for x in v) if isinstance(v, (list, tuple)) else "—" if v is None else str(v)


def _pt(state: str, expected: Any = None, actual: Any = None, note: Optional[str] = None) -> Dict[str, Any]:
    return {"state": state, "expected": expected, "actual": actual, "note": note}


def _num(want: Optional[float], got: Optional[float]) -> Dict[str, Any]:
    if not want:
        return _pt("na")
    if got is None:
        return _pt("nodata", want)
    return _pt("ok" if abs(want - got) < 0.01 else "diff", want, got)


def check_line(line: Any, vm: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Points of one request line against its VM.
    vm: {snap: {vcpu, ramGB, diskProvGB, ip, guestId, guestFullName, toolsGuestFullName, toolsGuestFamily, toolsStatus} | None
         (hand-over), snapNow: same for the latest snapshot | None, ips: set, backupAt: datetime | None, zabbix: dict | None, systemId: int | None}
    ctx: {now, resolvedAt, systemId, systems: {id: name}, usable: {backup: bool, monitoring: bool}}"""
    from ..licensing.os_classify import classify_vm
    snap, now_snap = vm.get("snap"), vm.get("snapNow")
    settling = bool(ctx.get("resolvedAt")) and ctx["now"] < ctx["resolvedAt"] + SETTLE
    pts: Dict[str, Dict[str, Any]] = {}

    def disk(s: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        got = s and s.get("diskProvGB")
        if not line.disk_gb:
            return _pt("na")
        if not got:                                  # no snapshot, or a disk size we could not read (0)
            return _pt("nodata", line.disk_gb)
        return _pt("diff" if got < line.disk_gb * (1 - DISK_SHORT) else "ok", line.disk_gb, round(got, 1), "Chỉ báo khi thiếu quá 10 % (disk gồm swap)")

    want_os = _family(classify_vm({"vm": "", "guestFullName": line.os})["category"]) if line.os else None

    def os_(s: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if want_os is None:
            return _pt("na")
        got_os = _family(classify_vm({**s, "vm": ""})["category"]) if s else None
        return _pt("nodata", want_os) if got_os is None else _pt("ok" if got_os == want_os else "diff", want_os, got_os)

    # handover judges; the latest snapshot only clears a difference (fixed after hand-over) and shows `actualNow`
    for k, fn in (("vcpu", lambda s: _num(line.vcpu, s and s.get("vcpu"))), ("ramGB", lambda s: _num(line.ram_gb, s and s.get("ramGB"))),
                  ("diskGB", disk), ("os", os_)):
        pts[k] = _both(fn(snap), fn(now_snap) if now_snap else None)
    want_ips, have = read_ips(line.ip), {ip for ip in vm.get("ips") or () if ip}
    if not want_ips:
        pts["ip"] = _pt("na")
    elif not have:
        pts["ip"] = _pt("nodata", sorted(want_ips))
    else:                                            # a gateway or an extra address on the request must not fail the VM
        both = want_ips & have
        pts["ip"] = _pt("ok" if both else "diff", sorted(want_ips), sorted(have), "Chỉ giao một phần các IP trên phiếu" if both and both != want_ips else None)
    net = read_subnet(line.subnet)
    inside = [ip for ip in have if ipaddress.ip_address(ip) in net] if net else []
    pts["subnet"] = (_pt("na") if net is None else _pt("nodata", str(net)) if not have
                     else _pt("ok" if inside else "diff", str(net), sorted(have)))
    pts["backup"] = _requested(read_backup(line.backup_policy), ctx["usable"].get("backup"), bool(vm.get("backupAt")), settling,
                               "Chưa có bản backup khôi phục được", vm.get("backupAt"))
    z = vm.get("zabbix")
    pts["monitoring"] = _requested(read_backup(line.monitoring), ctx["usable"].get("monitoring"), bool(z and z.get("monitored")), settling,
                                   "Không có host Zabbix đang bật", None,
                                   "Khớp theo " + str(z.get("matchedBy") or "?") + f" (độ tin cậy {z.get('confidence')})" if z else None)
    sid, want_sid = vm.get("systemId"), ctx.get("systemId")
    names = ctx.get("systems") or {}
    pts["owner"] = (_pt("na", note="Phiếu chưa ghép được hệ thống") if want_sid is None else
                    _pt("na", names.get(want_sid), None, "VM chưa thuộc hệ thống nào") if sid is None else
                    _pt("ok" if sid == want_sid else "na", names.get(want_sid), names.get(sid), None if sid == want_sid else "Khác hệ thống trên phiếu"))
    states = [p["state"] for k, p in pts.items() if k != "owner"]
    status = "diff" if "diff" in states else "wait" if "wait" in states else "ok" if "ok" in states else "nodata"
    return {"points": pts, "status": status}


def _both(p: Dict[str, Any], q: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """p = point at hand-over, q = same point on the latest snapshot: diff only when both differ; actualNow when it moved."""
    if q is None:
        return p
    out = dict(p)
    if p["state"] == "diff" and q["state"] == "ok":
        out.update(state="ok", note="Đã chỉnh sau bàn giao")
    if q["actual"] != p["actual"]:
        out["actualNow"] = q["actual"]
    return out


def _requested(want: Optional[str], usable: Optional[bool], present: bool, settling: bool, missing_note: str,
               actual: Any, note: Optional[str] = None) -> Dict[str, Any]:
    if want != "yes":
        return _pt("na")
    if not usable:
        return _pt("na", "Có", None, "Nguồn dữ liệu chưa sẵn sàng")
    if present:
        return _pt("ok", "Có", to_iso_utc(actual) if isinstance(actual, dt.datetime) else "Có", note)
    return _pt("wait" if settling else "diff", "Có", "Không", missing_note)


def request_status(line_statuses: List[str]) -> str:
    """Worst line decides; a request without lines cannot be matched."""
    return min(line_statuses or ["unlinked"], key=RANK.index)


# ---------- batched loader ----------

def _chunks(items: List[Any], n: int = 100):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def _snapshots(db: Session, targets: Dict[int, Tuple[str, str, Optional[dt.datetime]]]) -> Dict[int, Dict[str, Any]]:
    """ci id → snapshot row dict judged at hand-over (first one after resolved, else the latest: basis "latest") with the latest
    one under "latest" (None when it is the same). targets: ci id → (vcenter key, VM name, resolved_at). Grouped queries per
    100 VMs, one more to read the rows."""
    from ..models import VmSnapshot as S

    def pick(pairs: List[Tuple[str, str, Optional[dt.datetime]]], agg) -> Dict[Tuple[str, str], dt.datetime]:
        found: Dict[Tuple[str, str], dt.datetime] = {}
        for part in _chunks(pairs):
            cond = or_(*[and_(S.vcenter_key == vc, S.vm == vm, *([S.captured_at >= at] if at else [])) for vc, vm, at in part])
            found.update({(vc or "", vm): at for vc, vm, at in
                          db.query(S.vcenter_key, S.vm, agg(S.captured_at)).filter(cond).group_by(S.vcenter_key, S.vm)})
        return found

    first = pick([t for t in targets.values() if t[2]], func.min)
    last = pick([(vc, vm, None) for vc, vm, _ in targets.values()], func.max)
    rows: Dict[Tuple[str, str, dt.datetime], Any] = {}
    for part in _chunks(list(last.items())):
        cond = or_(*[and_(S.vcenter_key == vc, S.vm == vm, S.captured_at.in_({at, first.get((vc, vm), at)})) for (vc, vm), at in part])
        for r in db.query(S).filter(cond):
            rows[(r.vcenter_key or "", r.vm, r.captured_at)] = r

    def view(r: Any, vm: str) -> Dict[str, Any]:
        return {"vcpu": r.vcpu, "ramGB": r.ram_gb, "diskProvGB": r.disk_prov_gb, "ip": r.ip_address, "vm": vm,
                "guestId": r.guest_id, "guestFullName": r.guest_full_name, "toolsGuestFullName": r.tools_guest_full_name,
                "toolsGuestFamily": r.tools_guest_family, "toolsStatus": r.tools_status, "guestHostname": r.guest_hostname,
                "capturedAt": r.captured_at}

    out = {}
    for ci_id, (vc, vm, _at) in targets.items():
        k = (vc or "", vm)
        if k not in last:
            continue
        at = first.get(k, last[k])
        r, newest = rows.get((*k, at)), rows.get((*k, last[k]))
        if r is not None:
            out[ci_id] = {**view(r, vm), "basis": "handover" if k in first else "latest",
                          "latest": view(newest, vm) if newest is not None and last[k] != at else None}
    return out


def load(db: Session, since: Optional[dt.datetime] = None, request_ids: Optional[Iterable[int]] = None,
         now: Optional[dt.datetime] = None, usable: Optional[Dict[str, bool]] = None) -> Dict[str, Any]:
    """Everything check_line needs for the counted, not cancelled new-VM requests (`since`: resolved — else created — at or
    after it; `request_ids`: only those; `usable`: {backup, monitoring} when the caller knows the sources). A fixed number of
    queries per 100 requests / VMs."""
    from .. import source_status, vm_ip
    from ..backup.client import vm_client_keys
    from ..cmdb.models import Ci
    from ..correlation.models import NetIface
    from ..dr.models import BackupImage
    from ..owners.models import System, SystemMember
    from .models import ItsmRequest, ItsmRequestCi, ItsmRequestLine
    from .process import counted
    now = now or dt.datetime.utcnow()
    q = counted(db.query(ItsmRequest)).filter(ItsmRequest.kind == "new_vm")
    if since is not None:
        q = q.filter(func.coalesce(ItsmRequest.resolved_at, ItsmRequest.created_at) >= since)
    if request_ids is not None:
        want = list(request_ids)
        q = q.filter(or_(*[ItsmRequest.id.in_(p) for p in _chunks(want, 500)]) if want else ItsmRequest.id == -1)
    reqs = [r for r in q.order_by(ItsmRequest.created_at.desc())
            if not any(w in (r.status or "").lower() for w in CLOSED_WORDS)]
    ids = [r.id for r in reqs]
    lines: Dict[int, List[Any]] = defaultdict(list)
    links: Dict[Tuple[int, int], List[Tuple[int, str]]] = defaultdict(list)
    for part in _chunks(ids, 500):
        for ln in db.query(ItsmRequestLine).filter(ItsmRequestLine.request_id.in_(part)).order_by(ItsmRequestLine.line_no):
            lines[ln.request_id].append(ln)
        for rid, no, cid, match in db.query(ItsmRequestCi.request_id, ItsmRequestCi.line_no, ItsmRequestCi.ci_id, ItsmRequestCi.match).filter(
                ItsmRequestCi.request_id.in_(part)):
            links[(rid, no)].append((cid, match))
    by_id = {r.id: r for r in reqs}
    strong = {cid for (rid, no), ls in links.items() for cid, m in ls if m == "strong"}
    cis: Dict[int, Dict[str, Any]] = {}
    for part in _chunks(sorted(strong), 500):
        for c in db.query(Ci).filter(Ci.id.in_(part)):
            attrs = json.loads(c.attrs or "{}")
            cis[c.id] = {"id": c.id, "name": c.name, "retired": c.status == "retired", "vcenterKey": attrs.get("vcenterKey") or "",
                         "zabbix": attrs.get("zabbix")}
    resolved: Dict[int, Optional[dt.datetime]] = {}
    for (rid, _no), ls in links.items():
        for cid, m in ls:
            if m == "strong" and by_id[rid].resolved_at:
                resolved[cid] = min(resolved.get(cid) or by_id[rid].resolved_at, by_id[rid].resolved_at)
    live = {cid: (c["vcenterKey"], c["name"], resolved.get(cid)) for cid, c in cis.items() if not c["retired"]}
    snaps = _snapshots(db, live)
    # current IPs (net_iface of the VM) and backup state, keyed by what identifies the VM
    names = {(c["vcenterKey"], c["name"]) for cid, c in cis.items() if cid in live}
    ifaces: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    for part in _chunks(sorted({n for _v, n in names})):
        for sk, nm, ip in db.query(NetIface.source_key, NetIface.owner_name, NetIface.ip).filter(
                NetIface.owner_kind == "vm", NetIface.source_kind == "vcenter", NetIface.owner_name.in_(part)):
            ifaces[(sk, nm)].add(ip)
    vm_keys = {cid: vm_client_keys({"vm": c["name"], "guestHostname": snaps[cid].get("guestHostname") if cid in snaps else None,
                                    "ipAddress": snaps[cid].get("ip") if cid in snaps else None}) for cid, c in cis.items() if cid in live}
    backup: Dict[str, dt.datetime] = {}                     # client key → newest image still on the shelf, only for these VMs
    for part in _chunks(sorted({k for ks in vm_keys.values() for k in ks}), 500):
        backup.update(db.query(BackupImage.client_key, func.max(BackupImage.backup_time)).filter(
            BackupImage.client_key.in_(part), or_(BackupImage.expires_at.is_(None), BackupImage.expires_at > now)).group_by(BackupImage.client_key))
    ip_idx = vm_ip.index(db)
    member = dict(db.query(SystemMember.ci_id, SystemMember.system_id).filter(SystemMember.ci_id.in_(sorted(strong) or [-1])))
    wanted = {r.system_id for r in reqs if r.system_id} | set(member.values())
    systems = dict(db.query(System.id, System.name).filter(System.id.in_(sorted(wanted) or [-1])))
    ok = usable if usable is not None else {f: any(s["state"] == "ok" for s in source_status.status_all(db, now) if s["family"] == f)
                                            for f in ("backup", "monitoring")}
    vms = {}
    for cid, c in cis.items():
        snap = snaps.get(cid)
        ips = set(ifaces.get((c["vcenterKey"], c["name"]), ())) | ({ip_for_identity(snap["ip"])} if snap and snap["ip"] else set())
        times = [backup[k] for k in vm_keys.get(cid, ()) if k in backup]
        vms[cid] = {**c, "snap": snap, "snapNow": snap and snap.get("latest"), "ips": {i for i in ips if i}, "backupAt": max(times) if times else None,
                    "systemId": member.get(cid), "basis": snap["basis"] if snap else None,
                    "primaryIp": vm_ip.ip_of(ip_idx, c["name"], c["vcenterKey"]) or None}
    return {"now": now, "reqs": reqs, "lines": lines, "links": links, "vms": vms, "systems": systems, "usable": ok}


# ---------- report ----------

def _line_row(req: Any, ln: Any, data: Dict[str, Any]) -> Dict[str, Any]:
    now = data["now"]
    ls = data["links"].get((req.id, ln.line_no), [])
    strong = [cid for cid, m in ls if m == "strong"]
    row: Dict[str, Any] = {"lineNo": ln.line_no, "vmName": ln.vm_name, "requestedIp": ln.ip, "ciId": None, "ip": None,
                           "basis": None, "capturedAt": None, "points": None}
    if not req.resolved_at:
        row["status"] = "processing"
    elif len(strong) > 1 or (ls and not strong) or not ln.vm_name or (ln.qty or 1) > 1:
        row["status"] = "unlinked"
    elif not strong:
        row["status"] = "missing" if now > req.resolved_at + WINDOW_AFTER else "processing"
    else:
        vm = data["vms"][strong[0]]
        row.update(ciId=vm["id"], vmName=vm["name"])
        if vm["retired"]:
            row["status"] = "retired"
        else:
            r = check_line(ln, vm, {"now": now, "resolvedAt": req.resolved_at, "systemId": req.system_id, "systems": data["systems"],
                                    "usable": data["usable"]})
            row.update(r, ip=vm["primaryIp"] or (sorted(vm["ips"])[0] if vm["ips"] else None), basis=vm["basis"],
                       capturedAt=to_iso_utc(vm["snap"]["capturedAt"]) if vm["snap"] else None)
    row["statusLabel"] = STATUS_LABELS[row["status"]]
    return row


def _rows(data: Dict[str, Any], only_ci: Optional[int] = None) -> List[Dict[str, Any]]:
    base = sdp_base()
    out = []
    for req in data["reqs"]:
        rows = [_line_row(req, ln, data) for ln in data["lines"].get(req.id, [])]
        if only_ci is not None:
            rows = [r for r in rows if r["ciId"] == only_ci]
            if not rows:
                continue
        st = request_status([r["status"] for r in rows])
        out.append({"id": req.id, "reqId": req.req_id, "sourceKey": req.source_key, "subject": req.subject, "project": req.project,
                    "systemId": req.system_id, "system": data["systems"].get(req.system_id), "status": st, "statusLabel": STATUS_LABELS[st],
                    "url": sdp_url(req.source_key, req.req_id, base), "createdAt": to_iso_utc(req.created_at),
                    "resolvedAt": to_iso_utc(req.resolved_at), "lines": rows})
    return out


def report(db: Session, filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """{"summary": {status: n}, "requests": [...], "usable": {backup, monitoring}}. filters: since (datetime), ciIds (owner scope,
    applied before the others so the summary matches), status (str / list), month ("YYYY-MM" Việt Nam time of the resolved — else
    created — date), requestIds, usable (sources known by the caller), now (tests)."""
    f = filters or {}
    data = load(db, since=f.get("since"), request_ids=f.get("requestIds"), now=f.get("now"), usable=f.get("usable"))
    reqs = restrict({"requests": _rows(data)}, f.get("ciIds"))["requests"]
    if f.get("month"):
        reqs = [r for r in reqs if parse_iso_to_vn_str(r["resolvedAt"] or r["createdAt"], "%Y-%m") == f["month"]]
    if f.get("status"):
        want = {f["status"]} if isinstance(f["status"], str) else set(f["status"])
        reqs = [r for r in reqs if r["status"] in want]
    return {"summary": _summary(reqs), "requests": reqs, "usable": data["usable"]}


def _summary(reqs: List[Dict[str, Any]]) -> Dict[str, int]:
    out = {s: 0 for s in RANK}
    for r in reqs:
        out[r["status"]] += 1
    return out


def restrict(rep: Dict[str, Any], ci_ids: Optional[Iterable[int]]) -> Dict[str, Any]:
    """Owner scope: keep only the lines of the given VM CIs (a line without a VM is not in any scope); None = no filter."""
    if ci_ids is None:
        return rep
    keep = set(ci_ids)
    reqs = []
    for r in rep["requests"]:
        lines = [x for x in r["lines"] if x["ciId"] in keep]
        if lines:
            st = request_status([x["status"] for x in lines])
            reqs.append({**r, "lines": lines, "status": st, "statusLabel": STATUS_LABELS[st]})
    return {**rep, "summary": _summary(reqs), "requests": reqs}


def for_vm(db: Session, ci_id: int) -> List[Dict[str, Any]]:
    """Requests that built one VM (VM card): only its own lines, only the requests linked to it."""
    from .models import ItsmRequestCi
    ids = [rid for (rid,) in db.query(ItsmRequestCi.request_id).filter(ItsmRequestCi.ci_id == ci_id, ItsmRequestCi.match == "strong")]
    return _rows(load(db, request_ids=ids), only_ci=ci_id) if ids else []


# ---------- demo ----------

DEMO_PREFIX = "DEMO-PV-"


def seed_demo(db: Session, source_key: str) -> None:
    """DEMO only: five new-VM requests built on real demo VMs — ok, RAM short, VM never built, several VMs on one line, backup asked
    but none. Idempotent (fixed req_id); linked strongly like itsm/link.py would (created before the VM appeared)."""
    from ..backup.client import vm_client_keys
    from ..cmdb.models import Ci
    from ..dr.models import BackupImage
    from .link import appeared
    from .models import ItsmRequest, ItsmRequestCi, ItsmRequestLine
    if db.query(ItsmRequest.id).filter(ItsmRequest.req_id.like(DEMO_PREFIX + "%")).first():
        return
    cis = {c.id: (json.loads(c.attrs or "{}").get("vcenterKey") or "", c.name)
           for c in db.query(Ci).filter(Ci.type == "vm", Ci.status == "active").order_by(Ci.name).limit(60)}
    if len(cis) < 3:
        return
    backed = {k for (k,) in db.query(BackupImage.client_key).distinct()}
    protected = {cid for cid, (_vc, nm) in cis.items() if backed & set(vm_client_keys({"vm": nm}))}
    seen = appeared(db, cis, list(cis))
    snaps = _snapshots(db, {cid: (vc, nm, None) for cid, (vc, nm) in cis.items()})      # latest of each VM
    ids = [c for c in cis if seen.get(c) and c in snaps]
    ok_ci = next((c for c in ids if c in protected), None)
    bk_ci = next((c for c in ids if c not in protected and c != ok_ci), None)
    ram_ci = next((c for c in ids if c not in (ok_ci, bk_ci)), None)
    now = dt.datetime.utcnow()
    n = 0

    def add(label: str, ci: Optional[int], line: Dict[str, Any], resolved_ago: int = 0) -> None:
        nonlocal n
        n += 1
        at = seen.get(ci) if ci else None
        resolved = at - dt.timedelta(days=1) if at else now - dt.timedelta(days=resolved_ago)
        r = ItsmRequest(source_key=source_key, req_id=f"{DEMO_PREFIX}{n:02d}", template="System Service - VM Provisioning", subject=label,
                        kind="new_vm", status="Đã đóng", parse_status="parsed", project="Demo", created_at=resolved - dt.timedelta(days=4),
                        resolved_at=resolved, updated_at=resolved, fetched_at=now)
        db.add(r)
        db.flush()
        db.add(ItsmRequestLine(request_id=r.id, line_no=1, project="Demo", **line))
        if ci:
            db.add(ItsmRequestCi(request_id=r.id, line_no=1, ci_id=ci, match="strong", matched_by="name+window"))

    def spec(ci: int, **kw) -> Dict[str, Any]:
        sn = snaps[ci]
        return {"vm_name": cis[ci][1], "qty": 1, "vcpu": sn["vcpu"], "ram_gb": sn["ramGB"], "disk_gb": sn["diskProvGB"], **kw}

    if ok_ci:
        add("Cấp VM đúng cấu hình (demo)", ok_ci, spec(ok_ci, backup_policy="Daily"))
    if ram_ci:
        line = spec(ram_ci)
        add("Cấp VM thiếu RAM (demo)", ram_ci, {**line, "ram_gb": (line["ram_gb"] or 8) * 2})
    add("VM chưa được tạo (demo)", None, {"vm_name": "demo-never-built-01", "qty": 1, "vcpu": 2, "ram_gb": 8, "disk_gb": 100}, resolved_ago=30)
    add("Nhiều VM trên một dòng (demo)", None, {"vm_name": "demo-pool", "qty": 3, "vcpu": 2, "ram_gb": 8, "disk_gb": 100}, resolved_ago=30)
    if bk_ci:
        add("Yêu cầu backup, chưa có bản (demo)", bk_ci, spec(bk_ci, backup_policy="Weekly"))
    db.flush()
