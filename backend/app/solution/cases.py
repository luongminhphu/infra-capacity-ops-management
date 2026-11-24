"""Hồ sơ giải pháp (docs/design/solution-quotes.md S2): one VM demand, options A / B / C each priced by vendor quotes, and
the capacity check of each option with the sizing engine — no new capacity math here:
  sizing.summarize_demand → sizing.size_profile (hosts needed, utilisation, N+x) → sizing_advisory.projection (year by year).

The host configuration of an option comes from a server configuration of its quote (sockets × cores, RAM, count), or
from the fields typed on the option (they win). The hypervisor reserve follows the option's platform (platforms.py)."""
import datetime as dt
import json
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import platforms, sizing, sizing_advisory
from ..shared.text import vn_g
from ..shared.money import from_minor
from . import service, tco
from .models import SolutionCase, SolutionOption, SolutionOptionQuote, VendorQuote, VendorQuoteConfig, VendorQuoteLine

MAX_OPTIONS = 4
LABELS = "ABCD"


class CaseError(ValueError):
    """A request the case cannot take; the message is safe to show."""


class CaseConflict(CaseError):
    """The case changed since the caller read it (row_version)."""


# ---------------------------------------------------------------- host configuration read from a quote
_CORES = re.compile(r"(\d{1,3})\s*c\s*/\s*\d{1,3}\s*t\b|(\d{1,3})\s*[- ]?cores?\b|(\d{1,3})c\b", re.IGNORECASE)
_LEAD_QTY = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*×")
_RAM = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(GB|TB)\b", re.IGNORECASE)


def host_profile_of(summary: List[List[str]]) -> Dict[str, Optional[int]]:
    """bom.summarise rows of a server → {sockets, coresPerSocket, ramGB} (None when the quote does not say).
    CPU "2 × Intel Xeon 6 … 6515P 2.3G, 16C/32T" → 2 sockets × 16 cores; RAM "256 GB (8 × 32GB …)" → 256."""
    rows = {str(k): str(v) for k, v in summary if isinstance(k, str)}
    sockets = cores = ram = None
    for part in (rows.get("CPU") or "").split(";"):
        q, c = _LEAD_QTY.match(part), _CORES.search(part)
        if q:
            sockets = (sockets or 0) + int(float(q.group(1).replace(",", ".")))
        if c and cores is None:
            cores = int(next(g for g in c.groups() if g))
    m = _RAM.match(rows.get("RAM") or "")
    if m:
        v = float(m.group(1).replace(",", "."))
        ram = int(round(v * 1024 if m.group(2).upper() == "TB" else v))
    return {"sockets": sockets, "coresPerSocket": cores, "ramGB": ram}


# ---------------------------------------------------------------- evaluation
def _params(case: SolutionCase, platform: str) -> sizing.SizingParams:
    p = sizing.SizingParams(**json.loads(case.params or "{}"))
    res = platforms.PLATFORMS[platform]["reserve"]
    p.platform, p.reserve_cores, p.reserve_ram_gb = platform, float(res["cores"]), float(res["ram_gb"])
    p.horizon_years = p.tco_years                       # "còn đủ tới năm nào" over the TCO period
    return p


def _vms(case: SolutionCase) -> List[sizing.VmSpec]:
    return [sizing.VmSpec(name=v.get("name") or f"VM-{i + 1:02d}", qty=int(v.get("qty") or 0), vcpu=float(v.get("vcpu") or 0),
                          ram_gb=float(v.get("ramGB") or 0), disk_gb=float(v.get("diskGB") or 0), note=v.get("note") or "")
            for i, v in enumerate(json.loads(case.vms or "[]"))]


def check(vms: List[sizing.VmSpec], params: sizing.SizingParams, profile: sizing.HostProfile, hosts: int) -> Dict[str, Any]:
    """The quoted `hosts` against the demand: hosts needed (size_profile), utilisation and N+x with the quoted count,
    and the year the growth needs more hosts (projection). level: ok = enough to the end of the period · warn = enough now,
    short before the end · bad = short now (or N+x fails)."""
    demand = sizing.summarize_demand(vms, params)
    r = sizing.size_profile(profile, demand, params)
    need = r["hostsTotal"]
    util = max(0.05, min(1.0, params.max_util_pct / 100.0))
    ph = r["perHost"]
    full_cpu, full_ram = ph["vcpuCapacity"] / util, ph["vramCapacityGB"] / util       # one host at 100 %
    pct = lambda d, cap, n: (d / (cap * n) * 100) if cap > 0 and n > 0 else None  # noqa: E731
    left = max(0, hosts - r["redundancy"])
    fail_cpu, fail_ram = pct(demand["vcpuPlanned"], full_cpu, left), pct(demand["ramPlannedGB"], full_ram, left)
    fail_ok = bool(left) and (fail_cpu or 0) <= 100 + 1e-6 and (fail_ram or 0) <= 100 + 1e-6
    proj = sizing_advisory.projection(vms, params, profile, hosts) if need else None
    expand = proj["expandYear"] if proj else None
    level = "bad" if (need and hosts < need) or not fail_ok else ("warn" if expand is not None else "ok")
    return {"hostsNeeded": need, "hosts": hosts, "gap": hosts - need, "binding": r["binding"],
            "cpuPct": pct(demand["vcpuPlanned"], full_cpu, hosts), "ramPct": pct(demand["ramPlannedGB"], full_ram, hosts),
            "failure": {"hostsLeft": left, "cpuPct": fail_cpu, "ramPct": fail_ram, "ok": fail_ok},
            "cores": profile.cores * hosts, "ramGB": profile.ram_gb * hosts,
            "projection": proj, "expandYear": expand, "level": level}


def _verdict(o: Dict[str, Any], years: int) -> str:
    c, st = o.get("check"), o.get("storage") or {}
    if c is None:
        return "Chưa đủ dữ liệu: cần cấu hình host (socket × core, RAM) và số host."
    short_st = (f" Thiếu storage: cần {vn_g(round(st['neededGB'] / 1000, 1))} TB, có {vn_g(round(st['haveGB'] / 1000, 1))} TB."
                if st.get("ok") is False else "")
    if c["gap"] < 0:
        return f"Thiếu {-c['gap']} host: cần {c['hostsNeeded']}, phương án có {c['hosts']} (tính cả N+{o['redundancy']})." + short_st
    if not c["failure"]["ok"]:
        return f"Đủ số host nhưng mất {o['redundancy']} host thì không gánh được tải." + short_st
    if short_st:
        return short_st.strip()
    if c["expandYear"] is not None:
        return f"Đủ hiện tại, phải thêm host từ năm thứ {c['expandYear']} (tăng trưởng {vn_g(o['growth'])}% / năm)."
    return f"Đủ cho {years} năm, kể cả N+{o['redundancy']}" + (f", dư {c['gap']} host." if c["gap"] else ".")


_SIZE = re.compile(r"(\d+(?:[.,]\d+)?)\s*×\s*(\d+(?:[.,]\d+)?)\s*(TB|GB)\b", re.IGNORECASE)


def raw_gb(summary: List[List[str]], category: str) -> Optional[float]:
    """Raw capacity of ONE unit from bom.summarise rows: storage "Dung lượng thô" "92.16 TB"; server "Ổ đĩa" "4 × 3.84TB SSD…"
    (boot devices M.2 / BOSS left out). Decimal TB, as vendors print them."""
    rows = {str(k): str(v) for k, v in summary if isinstance(k, str)}
    if category == "storage":
        m = _RAM.match(rows.get("Dung lượng thô") or "")
        return float(m.group(1).replace(",", ".")) * (1000 if m.group(2).upper() == "TB" else 1) if m else None
    gb = sum(float(q.replace(",", ".")) * float(v.replace(",", ".")) * (1000 if u.upper() == "TB" else 1)
             for part in (rows.get("Ổ đĩa") or "").split(";") if not re.search(r"m\.2|boss", part, re.IGNORECASE)
             for q, v, u in _SIZE.findall(part))
    return gb or None


def _storage(params: sizing.SizingParams, demand: Dict[str, Any], o: SolutionOption, cfgs: List[VendorQuoteConfig],
             host_cfg: Optional[VendorQuoteConfig], hosts: Optional[int]) -> Dict[str, Any]:
    """SAN: usable TB typed on the option (RAID / data reduction depend on the array) against the need; the raw TB of the
    option's storage quotes is shown as a hint. HCI (local): the hosts' disks against the need, which already carries the
    protection factor (sizing.summarize_demand)."""
    need = demand["storageNeededGB"]
    if params.storage_mode == "local":
        per = raw_gb(json.loads(host_cfg.summary or "[]"), "server") if host_cfg else None
        have = per * hosts if per and hosts else None
        return {"mode": "local", "neededGB": need, "rawGB": have, "haveGB": have, "ok": (have >= need) if have and need else None}
    raw = sum((raw_gb(json.loads(c.summary or "[]"), "storage") or 0) * c.qty for c in cfgs if c.category == "storage") or None
    have = float(o.usable_tb) * 1000 if o.usable_tb is not None else None
    return {"mode": "san", "neededGB": need, "rawGB": raw, "haveGB": have, "ok": (have >= need) if have is not None and need else None}


def _load(db: Session, case: SolutionCase):
    opts = db.query(SolutionOption).filter_by(case_id=case.id).order_by(SolutionOption.seq).all()
    links: Dict[int, List[int]] = {o.id: [] for o in opts}
    for oid, qid in (db.query(SolutionOptionQuote.option_id, SolutionOptionQuote.quote_id)
                     .filter(SolutionOptionQuote.option_id.in_(list(links))).all() if opts else []):
        links[oid].append(qid)
    return opts, links


def _quote_lines(db: Session, quote_ids: List[int]):
    """{quote_id: [configs]}, {config_id: [lines]} of the linked quotes — two queries for the whole case."""
    cfgs: Dict[int, List[VendorQuoteConfig]] = {q: [] for q in quote_ids}
    lines: Dict[int, List[VendorQuoteLine]] = {}
    for c in (db.query(VendorQuoteConfig).filter(VendorQuoteConfig.quote_id.in_(quote_ids)).all() if quote_ids else []):
        cfgs[c.quote_id].append(c)
        lines[c.id] = []
    for ln in (db.query(VendorQuoteLine).filter(VendorQuoteLine.config_id.in_(list(lines))).all() if lines else []):
        lines[ln.config_id].append(ln)
    return cfgs, lines


COSTS_DEFAULT = {"hvMode": "quote", "hvPrice": None, "windows": False, "winPackPrice": None}


def _tco(o: SolutionOption, costs: Dict[str, Any], quotes: Dict[int, Dict[str, Any]], qids: List[int], cfgs, lines,
         host_cfg: Optional[VendorQuoteConfig], host: Dict[str, Any], fx: Optional[int], years: int) -> Dict[str, Any]:
    """VND amounts of the option's quote lines (× units of per-unit configurations, × host count / quoted count for the host
    configuration, × the case rate for USD) → tco.schedule, with the hypervisor licence and Windows packs."""
    if not qids:
        return {"tco": None, "missing": "Chưa gắn báo giá hãng."}
    if any(quotes[q]["currency"] == "USD" for q in qids) and not fx:
        return {"tco": None, "missing": "Báo giá bằng USD — nhập tỷ giá của hồ sơ."}
    scale = (host["hosts"] / host_cfg.qty) if host_cfg and host["hosts"] else 1.0
    items = []
    for q in qids:
        rate = fx if quotes[q]["currency"] == "USD" else 1
        for c in cfgs[q]:
            k = service._mult(c) * (scale if host_cfg and c.id == host_cfg.id else 1.0)
            for ln in lines[c.id]:
                if ln.total_minor:
                    items.append({"amount": (from_minor(ln.total_minor, quotes[q]["currency"]) or 0) * k * rate,
                                  "costClass": ln.cost_class, "termMonths": ln.term_months})
    full = all(host.get(x) for x in ("sockets", "coresPerSocket", "hosts"))
    lic = tco.hypervisor_license(o.platform, host["sockets"], host["coresPerSocket"], host["hosts"],
                                 costs.get("hvPrice") if costs["hvMode"] == "per_core" else None) if full else None
    packs = tco.windows_datacenter_packs(host["sockets"], host["coresPerSocket"], host["hosts"]) if full and costs["windows"] else 0
    win = packs * float(costs.get("winPackPrice") or 0)
    res = tco.schedule(items, years, license_year=(lic or {}).get("yearlyCost") or 0.0, one_off_extra=win)
    return {**res, "scale": scale, "license": lic, "windowsPacks": packs, "windowsCost": win, "missing": None}


def _why(row: Dict[str, Any]) -> Optional[str]:
    """Why an option is not enough for the whole period, in a few words (for the conclusion sentence)."""
    c = row.get("check")
    if c is None:
        return "chưa đủ dữ liệu"
    if c["level"] == "ok":
        return None
    if c["gap"] < 0:
        return f"thiếu {-c['gap']} host"
    if not c["failure"]["ok"]:
        return f"mất {row['redundancy']} host không gánh được"
    if (row.get("storage") or {}).get("ok") is False:
        return "thiếu storage"
    return f"phải thêm host từ năm thứ {c['expandYear']}" if c["expandYear"] is not None else None


def _scope(costs: Dict[str, Any]) -> str:
    """What the TCO of an option covers beyond its quotes: compared across options in the conclusion."""
    parts = (["license hypervisor theo năm"] if costs.get("hvMode") == "per_core" else []) + (["Windows Server"] if costs.get("windows") else [])
    return "gồm " + " và ".join(parts) if parts else ""


def out(db: Session, case: SolutionCase) -> Dict[str, Any]:
    """The case, every option with its quotes, host configuration, capacity / storage check and TCO, the comparison, and
    the quotes / server configurations the editor can pick from — one source for the page, the PDF and the Excel."""
    opts, links = _load(db, case)
    vms = _vms(case)
    base = sizing.SizingParams(**json.loads(case.params or "{}"))
    years = base.tco_years
    demand = sizing.summarize_demand(vms, base)
    quotes = {q["id"]: q for q in service.listing(db)}
    cfgs, lines = _quote_lines(db, sorted({q for ids in links.values() for q in ids}))
    servers = {c.id: c for c in db.query(VendorQuoteConfig).filter(VendorQuoteConfig.category == "server").all()}
    rows = []
    for o in opts:
        cfg = servers.get(o.host_config_id)
        qids = sorted(q for q in links[o.id] if q in quotes)
        from_quote = host_profile_of(json.loads(cfg.summary or "[]")) if cfg else {"sockets": None, "coresPerSocket": None, "ramGB": None}
        sockets, cores, ram = o.sockets or from_quote["sockets"], o.cores_per_socket or from_quote["coresPerSocket"], o.ram_gb or from_quote["ramGB"]
        hosts = o.hosts or (cfg.qty if cfg else None)
        host = {"sockets": sockets, "coresPerSocket": cores, "ramGB": ram, "hosts": hosts}
        params = _params(case, o.platform)
        costs = {**COSTS_DEFAULT, **json.loads(o.costs or "{}")}
        row = {"id": o.id, "label": o.label, "name": o.name, "platform": o.platform, "platformLabel": platforms.PLATFORMS[o.platform]["label"],
               "licenseUnit": platforms.PLATFORMS[o.platform]["license_unit"],
               "note": o.note, "quoteIds": qids, "hostConfigId": o.host_config_id, "costs": costs,
               "set": {"sockets": o.sockets, "coresPerSocket": o.cores_per_socket, "ramGB": o.ram_gb, "hosts": o.hosts,
                       "usableTB": float(o.usable_tb) if o.usable_tb is not None else None},
               "fromQuote": {**from_quote, "hosts": cfg.qty if cfg else None}, "host": host,
               "redundancy": params.redundancy, "growth": params.annual_growth_pct, "check": None,
               "storage": _storage(base, demand, o, [c for q in qids for c in cfgs[q]], cfg, hosts),
               "quotes": [{k: quotes[q][k] for k in ("id", "title", "vendor", "currency", "total", "state", "stateLabel")} for q in qids],
               "tco": _tco(o, costs, quotes, qids, cfgs, lines, cfg, host, case.fx_usd_vnd, years)}
        if vms and sockets and cores and ram and hosts:
            prof = sizing.HostProfile(name=f"{sockets}×{cores}C / {ram} GB", sockets=sockets, cores_per_socket=cores, ram_gb=ram)
            row["check"] = check(vms, params, prof, hosts)
            if row["storage"]["ok"] is False:
                row["check"]["level"] = "bad"
        row["verdict"] = _verdict(row, years)
        rows.append(row)
    cmp = tco.compare([{"label": r["label"], "level": r["check"]["level"] if r["check"] else "bad", "tco": r["tco"].get("tco"),
                        "why": _why(r), "scope": _scope(r["costs"])} for r in rows], demand["vmCount"], demand["vcpu"], years)
    return {"id": case.id, "name": case.name, "customer": case.customer, "note": case.note, "rowVersion": case.row_version,
            "vms": json.loads(case.vms or "[]"), "params": json.loads(case.params or "{}"), "fxUsdVnd": case.fx_usd_vnd,
            "demand": demand, "options": rows, "compare": cmp, "years": years,
            "createdBy": case.created_by, "updatedAt": case.updated_at.isoformat() + "Z",
            "platforms": [{"key": k, "label": v["label"]} for k, v in platforms.PLATFORMS.items()],
            "quoteChoices": list(quotes.values()),
            "serverChoices": [{"id": c.id, "quoteId": c.quote_id, "title": c.title, "qty": c.qty,
                               **host_profile_of(json.loads(c.summary or "[]"))}
                              for c in servers.values()]}                  # the page filters by the quotes ticked


def listing(db: Session) -> List[Dict[str, Any]]:
    n = dict(db.query(SolutionOption.case_id, func.count(SolutionOption.id)).group_by(SolutionOption.case_id).all())
    return [{"id": c.id, "name": c.name, "customer": c.customer, "vmCount": sum(int(v.get("qty") or 0) for v in json.loads(c.vms or "[]")),
             "options": n.get(c.id, 0), "createdBy": c.created_by, "updatedAt": c.updated_at.isoformat() + "Z"}
            for c in db.query(SolutionCase).order_by(SolutionCase.updated_at.desc(), SolutionCase.id.desc()).all()]


# ---------------------------------------------------------------- writes
def save(db: Session, case: SolutionCase, data: Dict[str, Any], user: str) -> None:
    """Header, VM list and params (already validated by the router), and the options (replaced as a set: an option
    without `id` is new, an existing option left out is deleted). Commit is the caller's."""
    if data.get("rowVersion") != case.row_version:
        raise CaseConflict("Hồ sơ vừa được người khác sửa — tải lại rồi sửa tiếp.")
    if "name" in data:
        case.name = str(data["name"] or "").strip()[:200]
        if not case.name:
            raise CaseError("Cần tên hồ sơ.")
    for key in ("customer", "note"):
        if key in data:
            setattr(case, key, str(data[key] or "").strip()[:200 if key == "customer" else 1000] or None)
    if "vms" in data:
        case.vms = json.dumps(data["vms"], ensure_ascii=False)
    if "params" in data:
        case.params = json.dumps(data["params"], ensure_ascii=False)
    if "fxUsdVnd" in data:
        case.fx_usd_vnd = _int(data["fxUsdVnd"], 1, 1_000_000, "Tỷ giá (VND / USD)")
    if "options" in data:
        _save_options(db, case, data["options"])
    case.row_version += 1
    case.updated_by, case.updated_at = user, dt.datetime.utcnow()


def _int(v: Any, lo: int, hi: int, label: str) -> Optional[int]:
    if v in (None, ""):
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise CaseError(f"{label} phải là số nguyên từ {lo} đến {hi}.")
    return v


def _num(v: Any, lo: float, hi: float, label: str) -> Optional[float]:
    if v in (None, ""):
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise CaseError(f"{label} phải là số từ {vn_g(lo)} đến {vn_g(hi)}.")
    return float(v)


def _costs(c: Dict[str, Any]) -> Dict[str, Any]:
    """Cost inputs of an option (tco.py): hypervisor licence from the quote / per core (VND per unit per year) / none;
    Windows Server Datacenter packs at a VND price per 2-core pack."""
    if not isinstance(c, dict) or c.get("hvMode", "quote") not in ("quote", "per_core", "none"):
        raise CaseError("Cách tính license hypervisor không hợp lệ.")
    return {"hvMode": c.get("hvMode", "quote"), "hvPrice": _num(c.get("hvPrice"), 0, 1e12, "Giá license / đơn vị / năm (VND)"),
            "windows": bool(c.get("windows")), "winPackPrice": _num(c.get("winPackPrice"), 0, 1e12, "Giá pack 2 core Windows (VND)")}


def _save_options(db: Session, case: SolutionCase, items: Any) -> None:
    if not isinstance(items, list) or len(items) > MAX_OPTIONS:
        raise CaseError(f"Tối đa {MAX_OPTIONS} phương án.")
    existing = {o.id: o for o in db.query(SolutionOption).filter_by(case_id=case.id).all()}
    keep = set()
    quote_ids = {q for (q,) in db.query(VendorQuote.id).all()}
    configs = dict(db.query(VendorQuoteConfig.id, VendorQuoteConfig.quote_id).filter(VendorQuoteConfig.category == "server").all())
    for seq, e in enumerate(items):
        if not isinstance(e, dict):
            raise CaseError("Phương án không hợp lệ.")
        o = existing.get(e.get("id")) if e.get("id") else None
        if e.get("id") and o is None:
            raise CaseError("Phương án không thuộc hồ sơ này.")
        if o is None:
            o = SolutionOption(case_id=case.id)
            db.add(o)
        if e.get("platform", o.platform or "vmware") not in platforms.PLATFORMS:
            raise CaseError("Nền tảng không hợp lệ.")
        qids = e.get("quoteIds") or []
        if not isinstance(qids, list) or any(q not in quote_ids for q in qids):
            raise CaseError("Báo giá hãng không tồn tại.")
        hc = e.get("hostConfigId")
        if hc is not None and (configs.get(hc) is None or configs[hc] not in qids):
            raise CaseError("Cấu hình host phải là cấu hình máy chủ của một báo giá trong phương án.")
        o.seq, o.label = seq, LABELS[seq]
        o.name = str(e.get("name") or "").strip()[:200] or None
        o.note = str(e.get("note") or "").strip()[:1000] or None
        o.platform = e.get("platform") or o.platform or "vmware"
        o.host_config_id = hc
        o.sockets = _int(e.get("sockets"), 1, 8, "Số socket")
        o.cores_per_socket = _int(e.get("coresPerSocket"), 1, 256, "Số core / socket")
        o.ram_gb = _int(e.get("ramGB"), 1, 65536, "RAM / host (GB)")
        o.hosts = _int(e.get("hosts"), 1, 500, "Số host")
        o.usable_tb = _num(e.get("usableTB"), 0, 1_000_000, "Dung lượng dùng được (TB)")
        o.costs = json.dumps(_costs(e.get("costs") or {}), ensure_ascii=False)
        db.flush()
        keep.add(o.id)
        db.query(SolutionOptionQuote).filter_by(option_id=o.id).delete()
        db.add_all(SolutionOptionQuote(option_id=o.id, quote_id=q) for q in dict.fromkeys(qids))
    for oid, o in existing.items():
        if oid not in keep:
            db.delete(o)
