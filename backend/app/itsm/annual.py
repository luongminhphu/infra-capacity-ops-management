"""Tổng kết năm + kế hoạch năm sau (ICO v2 G8): reads the database, the arithmetic is in planning.py (pure, tested).

build(db, year) is the one source of numbers for the page (Nhu cầu hạ tầng → Tổng kết năm / Kế hoạch năm sau), the PDF, the
Excel and the "capacity" line of the budget plan:
  summary     requests of `year` (Vietnam calendar year), counted ones only (parsed or reviewed): new VMs + reconfiguration change
  fulfilment  VMs created by a request (strong link G7c): requested → configuration when it appeared → used 90 / 180 days later
              (configured × average usage % of the vm_snapshots over 7 days from that day)
  plan        year + 1: natural growth of the last 12 months (history, minus the request VMs) + known demand (counted VM requests
              of the last 12 months not provisioned yet + projects typed for next year, × the "dùng thật / xin" factor when on)
              − committed reclaims (review G3: "Thu hồi" not done, "Giảm cấu hình" not applied) → hosts of the standard model.
"""
import datetime as dt
import json
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from .. import planning
from ..sizing import HostProfile
from .models import CLOSED_WORDS, ItsmRequest, ItsmRequestCi, ItsmRequestLine, ItsmYearPlan

VN = dt.timedelta(hours=7)
WINDOW = dt.timedelta(days=7)          # usage = average over 7 days from day 90 / 180
HORIZONS = (90, 180)
MAX_PROJECTS = 200
DEFAULT_PARAMS = {"useFactor": True, "sockets": 2, "coresPerSocket": 16, "ramGB": 512, "unitPrice": None, "targetPct": 80.0,
                  "defaultCluster": "", "defaultClusterVc": "", "vmwarePricePerCore": None, "windowsDatacenter": False, "windowsPricePerCore": None}
PRICE_KEYS = ("unitPrice", "vmwarePricePerCore", "windowsPricePerCore")      # may be cleared (None)


def _counted_requests(db: Session, kinds, since: dt.datetime, until: Optional[dt.datetime] = None) -> List[ItsmRequest]:
    from .process import counted
    q = counted(db.query(ItsmRequest)).filter(ItsmRequest.kind.in_(kinds), ItsmRequest.created_at >= since)
    if until is not None:
        q = q.filter(ItsmRequest.created_at < until)
    return q.all()


def _lines(db: Session, ids: List[int]) -> Dict[int, List[ItsmRequestLine]]:
    out: Dict[int, List[ItsmRequestLine]] = defaultdict(list)
    for i in range(0, len(ids), 500):
        for ln in db.query(ItsmRequestLine).filter(ItsmRequestLine.request_id.in_(ids[i:i + 500])).order_by(ItsmRequestLine.line_no):
            out[ln.request_id].append(ln)
    return out


def _size(ln: ItsmRequestLine, kind: str) -> Dict[str, float]:
    """Resources of a line × quantity: a new VM its size, a reconfiguration its change (fields with As-is only)."""
    q = ln.qty or 1
    out = {}
    for key, f in (("vcpu", "vcpu"), ("ramGB", "ram_gb"), ("diskGB", "disk_gb")):
        new, old = getattr(ln, f), getattr(ln, f + "_before")
        out[key] = (new or 0.0) * q if kind == "new_vm" else ((new - old) * q if new is not None and old is not None else 0.0)
    return out


def request_lines(db: Session, year: int) -> List[Dict[str, Any]]:
    start = dt.datetime(year, 1, 1) - VN
    reqs = _counted_requests(db, ("new_vm", "resize"), start, dt.datetime(year + 1, 1, 1) - VN)
    lines = _lines(db, [r.id for r in reqs])
    out = []
    for r in reqs:
        for ln in lines[r.id]:
            out.append({"requestId": r.id, "kind": r.kind, "createdAt": r.created_at + VN,
                        "resolvedAt": r.resolved_at + VN if r.resolved_at else None, "department": r.department,
                        "project": ln.project or r.project, "env": ln.env, "vms": (ln.qty or 1) if r.kind == "new_vm" else 0,
                        **_size(ln, r.kind)})
    return out


# ---------------------------------------------------------------- requested → provisioned → used
def _vm_windows(db: Session, wanted: List[Tuple[str, str, dt.datetime]]) -> Dict[Tuple[str, str, dt.datetime], List[tuple]]:
    """Snapshot rows (vcpu, ram, cpu %, ram %) of each (vCenter, VM) in [start, start + 7 days), oldest first."""
    from ..models import VmSnapshot
    out: Dict[Tuple[str, str, dt.datetime], List[tuple]] = defaultdict(list)
    for i in range(0, len(wanted), 100):
        part = wanted[i:i + 100]
        conds = [and_(VmSnapshot.vcenter_key == vc, VmSnapshot.vm == vm, VmSnapshot.captured_at >= t, VmSnapshot.captured_at < t + WINDOW)
                 for vc, vm, t in part]
        rows = (db.query(VmSnapshot.vcenter_key, VmSnapshot.vm, VmSnapshot.captured_at, VmSnapshot.vcpu, VmSnapshot.ram_gb,
                         VmSnapshot.cpu_usage_pct_raw, VmSnapshot.ram_usage_pct_raw)
                .filter(or_(*conds)).order_by(VmSnapshot.captured_at).all())
        for vc, vm, at, vcpu, ram, cpu_pct, ram_pct in rows:
            for key in part:
                if key[0] == (vc or "") and key[1] == vm and key[2] <= at < key[2] + WINDOW:
                    out[key].append((vcpu, ram, cpu_pct, ram_pct))
    return out


def _used(rows: List[tuple]) -> Optional[Dict[str, float]]:
    cpu = [v * p / 100.0 for v, _r, p, _q in rows if v and p is not None]
    ram = [r * q / 100.0 for _v, r, _p, q in rows if r and q is not None]
    if not cpu and not ram:
        return None
    return {"vcpu": round(sum(cpu) / len(cpu), 2) if cpu else 0.0, "ramGB": round(sum(ram) / len(ram), 2) if ram else 0.0}


def fulfilment_items(db: Session, since: dt.datetime, now: dt.datetime) -> List[Dict[str, Any]]:
    """VMs created by counted new-VM requests since `since` (strong links), with what they were given and what they use."""
    from ..cmdb.models import Ci
    from .link import appeared
    rows = (db.query(ItsmRequestCi.ci_id, ItsmRequest, ItsmRequestLine, Ci.name, Ci.attrs)
            .join(ItsmRequest, ItsmRequest.id == ItsmRequestCi.request_id)
            .join(ItsmRequestLine, and_(ItsmRequestLine.request_id == ItsmRequestCi.request_id, ItsmRequestLine.line_no == ItsmRequestCi.line_no))
            .join(Ci, Ci.id == ItsmRequestCi.ci_id)
            .filter(ItsmRequestCi.match == "strong", ItsmRequest.kind == "new_vm", ItsmRequest.created_at >= since).all())
    vms = {cid: (json.loads(attrs or "{}").get("vcenterKey") or "", name) for cid, _r, _l, name, attrs in rows}
    seen = appeared(db, vms, sorted(vms))
    wanted, items = [], []
    for cid, r, ln, name, attrs in rows:
        at = seen.get(cid)
        if at is None:
            continue
        vc = vms[cid][0]
        keys = {h: (vc, name, at + dt.timedelta(days=h)) for h in (0,) + HORIZONS}
        wanted += [k for h, k in keys.items() if k[2] <= now]
        items.append({"ciId": cid, "vm": name, "vcenterKey": vc, "cluster": json.loads(attrs or "{}").get("cluster"),
                      "requestId": r.id, "reqId": r.req_id, "department": r.department, "appearedAt": at, "_keys": keys,
                      "reqVcpu": ln.vcpu or 0.0, "reqRamGB": ln.ram_gb or 0.0})
    snaps = _vm_windows(db, sorted(set(wanted)))
    for it in items:
        keys = it.pop("_keys")
        first = snaps.get(keys[0]) or []
        it["provVcpu"], it["provRamGB"] = (first[0][0] or 0.0, first[0][1] or 0.0) if first else (None, None)
        for h in HORIZONS:
            it[f"used{h}"] = _used(snaps.get(keys[h]) or [])
    return items


# ---------------------------------------------------------------- next year: inputs
def _year_plan(db: Session, year: int) -> Optional[ItsmYearPlan]:
    return db.query(ItsmYearPlan).filter(ItsmYearPlan.year == year).first()


def inputs(db: Session, year: int) -> Dict[str, Any]:
    p = _year_plan(db, year)
    params = {**DEFAULT_PARAMS, **(json.loads(p.params) if p else {})}
    return {"params": params, "projects": json.loads(p.projects) if p else [],
            "pushed": json.loads(p.pushed) if p and p.pushed else None,
            "pushedAt": p.pushed_at.isoformat() + "Z" if p and p.pushed_at else None, "pushedBy": p.pushed_by if p else None}


def _num(v: Any, lo: float, hi: float, label: str, integer: bool = False) -> Optional[float]:
    from ..shared.text import parse_number
    if v in (None, ""):
        return None
    n = parse_number(v)
    if n is None or not lo <= n <= hi:
        raise ValueError(f"{label} phải từ {lo:g} đến {hi:g}.")
    return int(n) if integer else float(n)


def clean_inputs(data: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Validate what the page sends (ValueError with a Vietnamese message)."""
    raw = data.get("params") or {}
    params = dict(DEFAULT_PARAMS)
    params["useFactor"] = bool(raw.get("useFactor", True))
    params["windowsDatacenter"] = bool(raw.get("windowsDatacenter", False))
    for key, lo, hi, label, integer in (("sockets", 1, 8, "Số socket", True), ("coresPerSocket", 1, 256, "Core mỗi socket", True),
                                        ("ramGB", 16, 65536, "RAM host (GB)", True), ("targetPct", 50, 100, "Mục tiêu % ngưỡng", False),
                                        ("unitPrice", 0, 10 ** 13, "Đơn giá host (đ)", True),
                                        ("vmwarePricePerCore", 0, 10 ** 13, "Đơn giá VMware (đ / core)", True),
                                        ("windowsPricePerCore", 0, 10 ** 13, "Đơn giá Windows (đ / core)", True)):
        v = _num(raw.get(key), lo, hi, label, integer)
        if v is not None or key in PRICE_KEYS:
            params[key] = v
    std = raw.get("standardConfig")          # set by routers/itsm.py::annual_standard_config, carried back by every form save
    if isinstance(std, dict) and isinstance(std.get("id"), int) and not isinstance(std["id"], bool):
        # Kept only while the four host parameters still equal the copy: a hand edit means it is no longer "the standard host".
        cfg = {k: _num(std.get(k), *lim, k, True) for k, lim in (("sockets", (1, 8)), ("coresPerSocket", (1, 256)), ("ramGB", (16, 65536)),
                                                              ("unitPrice", (0, 10 ** 13)))}
        if all(cfg[k] == params.get(k) for k in cfg):
            fx = _num(std.get("fxRate"), 1000, 100000, "Tỷ giá")
            params["standardConfig"] = {"id": std["id"], "fxRate": fx, "fxDate": str(std.get("fxDate") or "")[:10] or None,
                                        "title": str(std.get("title") or "")[:255], "quoteCode": str(std.get("quoteCode") or "")[:64], **cfg}
    params["defaultCluster"] = str(raw.get("defaultCluster") or "")[:128]
    params["defaultClusterVc"] = str(raw.get("defaultClusterVc") or "")[:128] if params["defaultCluster"] else ""
    projects = []
    rows = data.get("projects") or []
    if not isinstance(rows, list) or len(rows) > MAX_PROJECTS:
        raise ValueError(f"Danh sách dự án tối đa {MAX_PROJECTS} dòng.")
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            raise ValueError(f"Dòng {i}: không hợp lệ.")
        name = str(r.get("name") or "").strip()[:255]
        sizes = {k: _num(r.get(k), 0, 10 ** 7, f"Dòng {i}: {label}") or 0.0
                 for k, label in (("vcpu", "vCPU"), ("ramGB", "RAM"), ("diskGB", "Disk"))}
        vms = int(_num(r.get("vms"), 0, 100000, f"Dòng {i}: số VM") or 0)
        if not name and not vms and not any(sizes.values()):
            continue
        if not name:
            raise ValueError(f"Dòng {i}: thiếu tên dự án.")
        projects.append({"name": name, "department": str(r.get("department") or "").strip()[:255] or None,
                         "cluster": str(r.get("cluster") or "").strip()[:128] or None,
                         "vcenterKey": str(r.get("vcenterKey") or "").strip()[:128] if r.get("cluster") else "",
                         "vms": vms, **sizes})
    return params, projects


def save_inputs(db: Session, year: int, params: Dict[str, Any], projects: List[Dict[str, Any]], user: str) -> None:
    p = _year_plan(db, year) or ItsmYearPlan(year=year)
    p.params, p.projects = json.dumps(params), json.dumps(projects, ensure_ascii=False)
    p.updated_by, p.updated_at = user, dt.datetime.utcnow()
    db.add(p)


def _pending(db: Session, since: dt.datetime) -> List[Dict[str, Any]]:
    """Counted new-VM requests of the last 12 months whose lines have no strong VM yet (approved, not provisioned)."""
    reqs = [r for r in _counted_requests(db, ("new_vm",), since)
            if not any(w in (r.status or "").lower() for w in CLOSED_WORDS)]
    done = {(rid, n) for rid, n in db.query(ItsmRequestCi.request_id, ItsmRequestCi.line_no)
            .filter(ItsmRequestCi.match == "strong", ItsmRequestCi.request_id.in_([r.id for r in reqs] or [-1]))}
    lines = _lines(db, [r.id for r in reqs])
    out = []
    for r in reqs:
        for ln in lines[r.id]:
            if (r.id, ln.line_no) in done:
                continue
            out.append({"label": f"#{r.req_id} {ln.vm_name or r.subject or ''}".strip(), "source": "approved", "reqId": r.req_id,
                        "department": r.department, "cluster": None, **_size(ln, "new_vm")})
    return out


def _reclaims(db: Session, vms_now: Dict[Tuple[str, str], Dict[str, Any]], labels: Dict[Tuple[str, str], str]) -> List[Dict[str, Any]]:
    """Latest review decision per VM: "Thu hồi" not verified on an active VM, or "Giảm cấu hình" above the current config.
    Only powered-on VMs free CPU / RAM in the capacity model."""
    from ..cmdb.models import Ci
    from ..owners.models import ReviewItem
    latest: Dict[int, ReviewItem] = {}
    for it in (db.query(ReviewItem).join(Ci, Ci.id == ReviewItem.ci_id)
               .filter(ReviewItem.decision.in_(("decommission", "resize")), Ci.status == "active", ReviewItem.verified_at.is_(None))
               .order_by(ReviewItem.decided_at)):
        latest[it.ci_id] = it
    out = []
    for it in latest.values():
        v = vms_now.get((it.vcenter_key or "", it.vm_name))
        if not v or not v.get("isPoweredOn"):
            continue
        vcpu, ram = float(v.get("vcpu") or 0), float(v.get("ramGB") or 0)
        if it.decision == "resize":
            vcpu = max(0.0, vcpu - it.new_vcpu) if it.new_vcpu else 0.0
            ram = max(0.0, ram - it.new_ram_gb) if it.new_ram_gb else 0.0
        if vcpu or ram:
            out.append({"label": it.vm_name, "decision": it.decision, "systemCode": it.system_code,
                        "cluster": _to_label(v.get("cluster"), it.vcenter_key, labels),
                        "vcpu": vcpu, "ramGB": ram})
    return out


def _to_label(name: Optional[str], vc: Optional[str], labels: Dict[Tuple[str, str], str]) -> Optional[str]:
    """Saved (cluster, vCenter) → the unique forecast label. No vCenter: the label when the name is unique; a repeated or unknown
    name stays as typed, which the forecast sends to the default cluster (callers flag it with `_matched`)."""
    if not name:
        return None
    if vc:      # a saved pair that is gone never falls onto the same name at another vCenter: unmatched → default + flag
        return labels.get((vc, name), f"{name} · {vc}")
    found = [lb for (_v, n), lb in labels.items() if n == name]
    return found[0] if len(found) == 1 else name


def unmatched_note(k: Dict[str, Any], fc: Dict[str, Any]) -> str:
    """Cluster-cell note for a known-demand row (page / PDF / Excel): its own saved cluster lost, or it went to a default
    cluster that is itself lost."""
    if k.get("clusterUnmatched"):
        return " (chưa khớp cluster — chọn lại)"
    if fc.get("defaultClusterUnmatched") and k.get("cluster") == fc.get("defaultCluster"):
        return " (cluster mặc định chưa khớp — chọn lại)"
    return ""


def _matched(label: Optional[str], labels: Dict[Tuple[str, str], str]) -> bool:
    return label in labels.values()


def _clusters(db: Session, items: List[Dict[str, Any]], now: dt.datetime):
    from .. import capacity, data_access, history
    from ..config import get_settings
    policy = data_access.get_effective_policy(db, get_settings())
    hosts, vms, _ = data_access.get_latest_combined(db, None)
    try:
        hist = history.get_resource_history(db, None, 12, "cluster", policy)
    except Exception:  # noqa: BLE001 — no history: natural growth 0, said on the page
        hist = {}
    series = {g["key"]: g.get("series") or [] for g in (hist or {}).get("groups", [])}     # key = "<vCenter or import>::<cluster>"
    groups = [g for g in capacity.cluster_groups(hosts, vms) if g[2]]
    labels = capacity._labels(groups)
    out = []
    for vc, name, c_hosts, c_vms in groups:
        label = labels[(vc, name)]
        model = capacity.build_capacity_model(c_hosts, c_vms, policy)
        s = series.get(f"{vc or 'import'}::{name}") or []
        span = (dt.datetime.fromisoformat(str(s[0]["date"])[:10]), dt.datetime.fromisoformat(str(s[-1]["date"])[:10]) + dt.timedelta(days=1)) if s else None
        req = {"vcpu": 0.0, "ramGB": 0.0}
        for it in items:
            if span and _to_label(it["cluster"], it["vcenterKey"], labels) == label and span[0] <= it["appearedAt"] + VN < span[1]:
                req["vcpu"] += it["provVcpu"] or it["reqVcpu"]
                req["ramGB"] += it["provRamGB"] or it["reqRamGB"]
        org = planning.organic_growth(s, req)
        out.append({"name": label, "cluster": name, "vcenterKey": vc, "hosts": [{"cores": h.get("cores"), "ramGB": h.get("ramGB")} for h in c_hosts],
                    "usedVcpu": float(model["usedVcpu"]), "usedRamGB": float(model["usedRamGB"]),
                    "organicVcpu": org["vcpu"], "organicRamGB": org["ramGB"], "organic": org})
    return out, policy, {(v.get("vcenterKey") or "", v["vm"]): v for v in vms}, labels


def _license(nodes: int, prm: Dict[str, Any]) -> Dict[str, Any]:
    """Cores (and money, where a price is typed) to license for the new hosts: VMware always, Windows Datacenter when switched on."""
    need = planning.license_need(nodes, int(prm["sockets"]), int(prm["coresPerSocket"]))
    win = bool(prm["windowsDatacenter"])

    def money(cores: Optional[int], price: Optional[int]) -> Optional[int]:
        return cores * int(price) if cores is not None and price is not None else None

    v_amount = money(need["vmwareCores"], prm["vmwarePricePerCore"])
    w_cores = need["windowsCores"] if win else None
    w_amount = money(w_cores, prm["windowsPricePerCore"])
    parts = [a for a in (v_amount, w_amount) if a is not None]
    return {"vmwareCores": need["vmwareCores"], "vmwareAmount": v_amount, "windowsCores": w_cores, "windowsAmount": w_amount,
            "amount": sum(parts) if parts else None}


def build(db: Session, year: int, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Everything of the two tabs, the PDF and the Excel: summary of `year` and the plan of `year` + 1."""
    from .. import vm_ip
    now = now or dt.datetime.utcnow()
    year_ago = now - dt.timedelta(days=365)
    summary = planning.demand_summary(request_lines(db, year), year)
    items = fulfilment_items(db, min(dt.datetime(year, 1, 1) - VN, year_ago - dt.timedelta(days=HORIZONS[-1])), now)
    year_items = [it for it in items if (it["appearedAt"] + VN).year == year]
    fulfil = planning.fulfilment(year_items)
    inp = inputs(db, year + 1)
    prm = inp["params"]
    clusters, policy, vms_now, labels = _clusters(db, items, now)
    manual = [{"label": p["name"], "source": "manual", **p, "cluster": _to_label(p.get("cluster"), p.get("vcenterKey"), labels)}
              for p in inp["projects"]]
    for k in manual:
        k["clusterUnmatched"] = bool(k["cluster"]) and not _matched(k["cluster"], labels)
    known = _pending(db, year_ago) + manual
    default = _to_label(prm["defaultCluster"], prm.get("defaultClusterVc"), labels)
    node = HostProfile(name=f"{prm['sockets']}×{prm['coresPerSocket']} core · {prm['ramGB']:g} GB", sockets=int(prm["sockets"]),
                       cores_per_socket=int(prm["coresPerSocket"]), ram_gb=float(prm["ramGB"]), unit_price=prm["unitPrice"])
    fc = planning.forecast(clusters, known, _reclaims(db, vms_now, labels), node, policy, float(prm["targetPct"]),
                           factors=fulfil if prm["useFactor"] else None, default_cluster=default)
    fc["defaultClusterUnmatched"] = bool(default) and not _matched(default, labels)
    for c, src in zip(fc["clusters"], clusters):
        c["organic"], c["cluster"], c["vcenterKey"] = src["organic"], src["cluster"], src["vcenterKey"]
    # organic_growth measures nothing under 30 days of history: no cluster measured = no "enough capacity" conclusion
    fc["organicMeasured"] = any(c["organic"]["observedVcpu"] is not None for c in fc["clusters"])
    fc["license"] = _license(fc["totals"]["nodes"], prm)
    vm_rows = [{k: v for k, v in it.items() if k != "appearedAt"} | {"appearedAt": it["appearedAt"].isoformat() + "Z"} for it in year_items]
    vm_ip.attach(db, vm_rows, vm_key="vm")
    return {"year": year, "planYear": year + 1, "generatedAt": now.isoformat() + "Z", "summary": summary,
            "fulfilment": {**fulfil, "vms": vm_rows}, "inputs": inp, "forecast": fc,
            "policy": {"cpuOvercommitMax": policy.cpu_overcommit_max, "ramOvercommitMax": policy.ram_overcommit_max, "htFactor": policy.ht_factor}}


# ---------------------------------------------------------------- budget plan (spend/budget_plan.py source "capacity")
def budget_snapshot(d: Dict[str, Any]) -> Dict[str, Any]:
    """What is frozen when the plan is sent to the budget: the hosts, the amount and where every number comes from."""
    from ..pdf_kit import vn
    t, n = d["forecast"]["totals"], d["forecast"]["node"]
    year = d["planYear"]
    price = f"{vn(n['unitPrice'])} đ/host" if n["unitPrice"] is not None else "chưa nhập đơn giá"
    detail = (f"{vn(t['nodes'])} host {n['name']} ({price}). Nhu cầu ròng {vn(t['netVcpu'])} vCPU · {vn(t['netRamGB'])} GB RAM "
              f"= hiện tại {vn(t['usedVcpu'])} vCPU · {vn(t['usedRamGB'])} GB + tăng tự nhiên {vn(t['organicVcpu'])} · {vn(t['organicRamGB'])} GB "
              f"+ nhu cầu đã biết {vn(t['knownVcpu'])} · {vn(t['knownRamGB'])} GB"
              f"{' (× hệ số dùng thật / xin)' if d['forecast']['useFactor'] else ''} − thu hồi {vn(t['reclaimVcpu'])} · {vn(t['reclaimRamGB'])} GB. "
              f"N+1, mục tiêu {vn(d['forecast']['targetPct'])} % ngưỡng overcommit. Nguồn: ICO Nhu cầu hạ tầng → Kế hoạch năm {year}.")
    lic = d["forecast"]["license"]
    return {"year": year, "nodes": t["nodes"], "amount": t["amount"] or 0, "title": f"Mở rộng hạ tầng ảo hoá {year}",
            "detail": detail[:1000], "clusters": {c["name"]: c["nodes"] for c in d["forecast"]["clusters"] if c["nodes"]},
            "profile": {"sockets": n["sockets"], "coresPerSocket": n["coresPerSocket"], "ramGB": n["ramGB"], "unitPrice": n["unitPrice"]},
            "standardConfig": d["inputs"]["params"].get("standardConfig"),
            "clusterPct": {c["name"]: {k: c[k] for k in ("cpuPct", "ramPct", "cpuPctAfter", "ramPctAfter")} for c in d["forecast"]["clusters"]},
            "license": lic, "licenseDetail": _license_detail(lic, d["inputs"]["params"], year)[:1000]}


def _license_detail(lic: Dict[str, Any], prm: Dict[str, Any], year: int) -> str:
    from ..pdf_kit import vn

    def part(label: str, cores: int, price: Optional[int], amount: Optional[int]) -> str:
        return f"{label}: {vn(cores)} core × {vn(price)} đ = {vn(amount)} đ" if amount is not None else f"{label}: {vn(cores)} core (chưa nhập đơn giá)"

    parts = [part("VMware", lic["vmwareCores"], prm["vmwarePricePerCore"], lic["vmwareAmount"])]
    if lic["windowsCores"] is not None:
        parts.append(part("Windows Server Datacenter", lic["windowsCores"], prm["windowsPricePerCore"], lic["windowsAmount"]))
    return (". ".join(parts) + ". Chưa trừ quyền sử dụng đang dư (xem Kiểm kê → Tổng hợp tài sản). "
            "Thuê bao VMware các năm sau cần nhập Opex gia hạn. "
            f"Nguồn: ICO Nhu cầu hạ tầng → Kế hoạch năm {year}.")


def push(db: Session, d: Dict[str, Any], user: str) -> Dict[str, Any]:
    p = _year_plan(db, d["planYear"]) or ItsmYearPlan(year=d["planYear"])
    snap = budget_snapshot(d)
    p.pushed, p.pushed_at, p.pushed_by = json.dumps(snap, ensure_ascii=False), dt.datetime.utcnow(), user
    db.add(p)
    return snap


def plan_suggestions(db: Session, year: int, year_start: dt.date) -> List[Dict[str, Any]]:
    """The "capacity" Capex line of the budget plan of fiscal `year` (sourceId = year: one line per year, refreshed in place)."""
    from decimal import Decimal
    from ..spend.models import SpendCategory
    p = _year_plan(db, year)
    snap = json.loads(p.pushed) if p and p.pushed else None
    if not snap or not snap.get("nodes"):
        return []
    cats = db.query(SpendCategory).filter(SpendCategory.active.is_(True)).order_by(SpendCategory.sort_order, SpendCategory.id).all()
    if not cats:
        return []
    cat = next((c for c in cats if c.code == "HW_SERVER"), cats[0])
    out = [{"kind": "capex", "source": "capacity", "sourceId": year, "sourceCode": f"{snap['nodes']} host", "categoryId": cat.id,
             "vendorId": None, "costCenterId": None, "title": snap["title"], "startDate": year_start, "terms": 1,
             "baseNet": int(snap["amount"] or 0), "vatPct": Decimal(10), "detail": snap["detail"], "priority": "must"}]
    lic = snap.get("license")
    if lic and lic.get("amount") is not None:          # old snapshots have none; no price typed = no 0 đ line
        gaps = [n for n, miss in (("VMware", lic.get("vmwareAmount") is None),
                                  ("Windows", lic.get("windowsCores") is not None and lic.get("windowsAmount") is None)) if miss]
        missing = f" (chưa có đơn giá {' / '.join(gaps)})" if gaps else ""
        lic_cat = next((c for c in cats if c.code == "LIC_VMWARE"), next((c for c in cats if c.grp == "license"), cats[0]))
        out.append({"kind": "capex", "source": "license", "sourceId": year, "sourceCode": f"{lic['vmwareCores']} core",        # source_code is String(20)
                    "categoryId": lic_cat.id, "vendorId": None, "costCenterId": None, "title": f"License cho host mới {year}" + missing,
                    "startDate": year_start, "terms": 1, "baseNet": int(lic["amount"]), "vatPct": Decimal(10),
                    "detail": snap.get("licenseDetail") or "", "priority": "must"})
    return out
