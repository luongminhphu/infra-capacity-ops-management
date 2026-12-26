"""Điểm hỏng đơn of one system: the results other checks already have, gathered on its profile. No rule of its own, no alert, no table.

A check that could not judge this system is listed as `unchecked` with the reason, never as `clear`: the rules leave out what they
could not see (a VM without a known server, two VMs of one name…) without saying so."""
import datetime as dt
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session, load_only, undefer

from ..timeutil import parse_iso_utc, to_iso_utc

FRESH = dt.timedelta(hours=24)
OF_SYSTEM = ("X02", "X04", "X05", "X11")         # subject = "<system code>" or "<system code>|…"
RULES = OF_SYSTEM + ("X08", "X09", "X10")
CRITICAL_ONLY = ("X02", "X05", "X11")            # these rules look at criticality 1–2 only
PAUSED_KEY = "xcheck.paused"                     # written by correlation.engine.run: "<UTC ISO>|<rules that did not run, paused or off>"
NOT_CRITICAL = "quy tắc chỉ xét hệ thống mức 1–2"
# (check, label, area of the reader's role); in the order shown
CHECKS = (("X05", "Chỉ có một VM", "inventory"), ("X02", "Dồn một máy chủ", "inventory"), ("X04", "Dồn một datastore", "inventory"),
          ("local", "Datastore chỉ một host thấy", "capacity"), ("ha", "HA của cluster đang tắt", "security"),
          ("X11", "VM bị tắt HA", "inventory"), ("X08", "Luật tách VM đang bị vi phạm", "inventory"),
          ("X10", "Host còn tối đa một đường tới LUN", "inventory"), ("X09", "Host không dùng được datastore", "inventory"))
OTHER_PLATFORM = "ICO không đọc cấu hình này trên Proxmox / Nutanix"


def mine(code: str):
    """SQL: the findings of the system rules that are about this system."""
    from ..correlation.models import XcheckFinding as F
    return F.rule.in_(OF_SYSTEM) & or_(F.subject == code, F.subject.startswith(f"{code}|", autoescape=True))


def save_paused(db: Session, paused, now: dt.datetime) -> None:
    from ..models import AppSetting
    db.merge(AppSetting(key=PAUSED_KEY, value=f"{now.isoformat(timespec='seconds')}|{','.join(r for r in RULES if r in paused)}"))


def _rule_state(db: Session, criticality: int, now: dt.datetime) -> Callable[[str], str]:
    """Why a rule of Đối soát says nothing about this system ("" = it looked)."""
    from ..correlation import engine
    from ..models import AppSetting
    cfg = engine.config(db)
    row = db.get(AppSetting, PAUSED_KEY)
    at, _, paused = (row.value if row else "").partition("|")
    late = not at or now - parse_iso_utc(at) > FRESH

    def why(rule: str) -> str:
        if not cfg[rule]["on"]:
            return "quy tắc đang tắt"
        if rule in CRITICAL_ONLY and criticality > 2:
            return NOT_CRITICAL
        if late:
            return "chưa có lượt đối soát nào trong 24 giờ qua"
        return "chưa chạy ở lượt đối soát gần nhất (nguồn dữ liệu lỗi, cũ, hoặc quy tắc vừa bật)" if rule in paused.split(",") else ""
    return why


def for_system(db: Session, system, on: List[Dict[str, Any]], server_of: Dict[int, int], ds_of: Dict[int, List[int]],
               sees: Callable[[str], bool], owner: bool = False, now: Optional[dt.datetime] = None) -> Optional[Dict[str, Any]]:
    """on = powered-on VMs as in profile.build; server_of / ds_of = VM CI → its physical server / main datastores.
    None = no VM is on, or the reader may see none of the checks. "stop" = the whole system stops with it.
    owner = for the owner portal: the reason someone accepted a finding on shared hardware may name other systems."""
    checks = [c for c in CHECKS if sees(c[2])]
    if not on or not checks:
        return None
    from ..baseline import rules as cfg_rules, service as baseline
    from ..cmdb.models import Ci, vc_key
    from ..correlation.models import XcheckFinding as F
    from ..models import DatastoreState, HostHealthState as Health
    from ..sources import platform_of
    from ..spend.fiscal import today_vn
    from ..storage import paths
    now = now or dt.datetime.utcnow()
    items: List[Dict[str, Any]] = []
    why: Dict[str, str] = {}

    def add(check: str, title: str, vms=(), stop: bool = False, f=None, code: Optional[str] = None, accepted: Optional[Dict[str, Any]] = None,
            datastore: Optional[str] = None) -> None:
        if f is not None and f.state == "ignored" and not (f.ignored_until and f.ignored_until < now):
            accepted = {"reason": f.ignored_reason, "until": f.ignored_until and to_iso_utc(f.ignored_until)}
        if accepted:
            accepted = {"reason": accepted["reason"] if not owner or check in OF_SYSTEM else None, "until": accepted["until"]}
        items.append({"check": check, "title": title, "stop": stop, "vms": [{"name": v["name"], "ip": v["ip"]} for v in vms],
                      "code": f.code if f is not None else code, "state": f.state if f is not None else None, "accepted": accepted, "datastore": datastore,
                      "seenAt": to_iso_utc(f.last_seen) if f is not None else None})

    vcs = {v["vcenterKey"] or "" for v in on}
    vmware = {vc for vc in vcs if platform_of(vc) == "vmware"}
    clusters = {(v["vcenterKey"] or "", v["cluster"]) for v in on if (v["vcenterKey"] or "") in vmware}
    fresh = now - FRESH
    facts = baseline.by_name(db, vmware, ("cluster",), [c for _vc, c in clusters], newer_than=fresh)
    unread = sorted(c or "—" for vc, c in clusters if "rules" not in facts.get((vc, "cluster", c), {}))
    no_cluster = OTHER_PLATFORM if vcs - vmware else f"chưa đọc được cấu hình cluster {', '.join(unread)}" if unread else ""

    # ---- datastores of the VMs that are on
    ds_ids = {d for v in on for d in ds_of.get(v["ciId"], ())}
    keys = {k: i for i, k in db.query(Ci.id, Ci.source_key).filter(Ci.id.in_(ds_ids or {-1}))}
    dss = {keys[vc_key(d.vcenter_key, d.ds_key)]: d for d in db.query(DatastoreState).options(undefer(DatastoreState.hosts)).filter(
        DatastoreState.vcenter_key.in_(vcs), DatastoreState.captured_at >= fresh, DatastoreState.ds_key.in_({k.split(":", 1)[1] for k in keys if ":" in k} or {""}))
        if vc_key(d.vcenter_key, d.ds_key) in keys}
    no_ds = "có VM chưa biết nằm trên datastore nào" if any(not ds_of.get(v["ciId"]) for v in on) else ""
    no_ds_state = no_ds or ("chưa đọc được trạng thái datastore" if any(i not in dss or not dss[i].host_count for i in ds_ids) else "")
    why["local"] = no_ds_state
    for i, d in sorted(dss.items(), key=lambda x: x[1].name):
        if d.host_count == 1:
            add("local", f"Datastore {d.name} chỉ một host thấy: host đó hỏng thì VM không bật lại được ở host khác",
                [v for v in on if i in ds_of.get(v["ciId"], ())], datastore=d.name)

    # ---- HA of the clusters: the baseline rule, narrowed to HA off (it also reports admission control)
    rule = [r for r in baseline.rules(db) if r["rule"] == "cluster_ha"]
    rows = [{"vcenterKey": vc, "scope": "cluster", "entity": c, "cluster": c, "facts": f} for (vc, _s, c), f in facts.items() if (vc, c) in clusters]
    unknown = any(r["facts"].get("ha") is None for r in rows)
    why["ha"] = "quy tắc Lệch cấu hình đang tắt" if not rule[0]["enabled"] else no_cluster or ("chưa đọc được trạng thái HA" if unknown else "")
    res = cfg_rules.evaluate([r for r in rows if r["facts"].get("ha") is False], rule, baseline.exceptions(db), today_vn())
    for r in res["findings"] + res["excepted"]:
        add("ha", f"Cluster {r['entity']} đang tắt HA: host hỏng thì VM không tự bật lại",
            [v for v in on if (v["vcenterKey"] or "", v["cluster"]) == (r["vcenterKey"], r["entity"])], code=r["code"], accepted=r.get("exception"))

    # ---- findings of Đối soát
    state = _rule_state(db, system.criticality, now)
    host_of = {(v["vcenterKey"] or "", v["host"]) for v in on if v["host"]}
    names = {(v["vcenterKey"] or "", v["name"]): v for v in on}
    vm_facts = baseline.by_name(db, vmware, ("vm",), [v["name"] for v in on], newer_than=fresh)
    late_vms = sum((vc, "vm", n) not in vm_facts for vc, n in names if vc in vmware) + len(on) - len(names)
    luns = paths.used_luns(dss.values())
    readings = paths.current(db, now, {h for _vc, h in host_of}) if luns else {}
    no_path = no_ds_state or ("datastore của hệ thống không phải LUN" if not luns else
                              "chưa đọc được đường của mọi host đang chạy VM" if len(host_of & set(readings)) < len({(v["vcenterKey"], v["host"]) for v in on}) else "")
    known = {(vc, h) for vc, h in db.query(Health.vcenter_key, Health.host).filter(
        Health.vcenter_key.in_(vmware), Health.connection == "connected", Health.maintenance.is_(False))}
    away = "có host mất kết nối hoặc đang bảo trì" if any(k[0] in vmware and k not in known for k in host_of) else ""
    held = no_cluster or ("có luật chưa xét được vì một host đang ngoài dịch vụ" if any(
        r["on"] and r["kind"] == "apart" and r.get("broken") is None and sum((vc, n) in names for n in r["vms"]) > 1
        for (vc, _s, _c), f in facts.items() for r in f.get("rules") or []) else "")
    blind = {"X02": "có VM chưa biết chạy trên máy chủ nào" if any(v["ciId"] not in server_of for v in on) else "", "X04": no_ds, "X08": held,
             "X11": OTHER_PLATFORM if vcs - vmware else f"{late_vms} VM chưa đọc được cấu hình hoặc trùng tên" if late_vms else "",
             "X09": no_ds_state or ("vCenter chưa có danh sách host của datastore" if any(d.hosts is None for d in dss.values()) else away), "X10": no_path or away}
    for r in RULES:
        why[r] = state(r) or blind.get(r, "")
    for f in db.query(F).options(load_only(F.code, F.rule, F.subject, F.title, F.state, F.ignored_reason, F.ignored_until, F.last_seen)).filter(
            F.state.in_(("open", "ignored")), or_(
                mine(system.code), F.subject.in_([f"{vc_key(*h)}|{kind}" for h in host_of for kind in (paths.LOST, paths.SINGLE)]) & (F.rule == "X10"),
                *(F.subject.startswith(f"{vc}|{c}|", autoescape=True) & (F.rule == "X08") for vc, c in clusters),
                *(F.subject.endswith(f"|{d.ds_key}", autoescape=True) & (F.rule == "X09") for d in dss.values()))).order_by(F.rule, F.code):
        head, _, tail = f.subject.rpartition("|")
        if f.rule in ("X05", "X11"):
            add(f.rule, f.title, on if f.rule == "X05" else [v for (vc, n), v in names.items() if vm_facts.get((vc, "vm", n), {}).get("haOff")], f.rule == "X05", f)
        elif f.rule == "X04":
            add("X04", f.title, on, True, f)
        elif f.rule == "X02":
            there = [v for v in on if str(server_of.get(v["ciId"])) == tail]
            add("X02", f.title, there, len(there) == len(on), f)
        elif f.rule == "X08":                                 # one rule may hold VMs of several systems: only a host with two of ours counts
            vc, _, cluster = head.partition("|")
            r = next((x for x in facts.get((vc, "cluster", cluster), {}).get("rules") or [] if str(x["key"]) == tail and x["kind"] == "apart"), {})
            for host, vms in (r.get("where") or {}).items():
                ours = [names[(vc, n)] for n in vms if (vc, n) in names]
                if len(ours) > 1:
                    add("X08", f"Luật {r['name']} bắt tách VM nhưng {len(ours)} VM của hệ thống đang chung host {host}", ours, f=f)
        elif f.rule == "X10":
            for vc, host in host_of:
                if head == vc_key(vc, host):
                    rows = paths.problems(vc, readings.get((vc, host)), luns).get(tail, [])
                    if rows:
                        add("X10", f"{host}: {len(rows)} LUN của hệ thống còn tối đa một đường ({paths.lun_text(rows[0])})",
                            [v for v in on if (v["vcenterKey"] or "", v["host"]) == (vc, host)], f=f)
        elif f.rule == "X09":
            for i, d in dss.items():
                if tail == d.ds_key and head.startswith(vc_key(d.vcenter_key, "")):
                    add("X09", f.title, [v for v in on if i in ds_of.get(v["ciId"], ())], f=f)

    order = {c[0]: n for n, c in enumerate(checks)}
    items = sorted((x for x in items if x["check"] in order), key=lambda x: (not x["stop"], order[x["check"]]))
    hit = {x["check"] for x in items}
    for x in items:
        x["label"] = checks[order[x["check"]]][1]
        if not why[x["check"]]:
            x["seenAt"] = None                                # only a finding nobody could judge again tells how old it is
    return {"items": [x for x in items if not x["accepted"]], "accepted": [x for x in items if x["accepted"]],
            "clear": [label for c, label, _a in checks if c not in hit and not why[c]],
            "unchecked": [{"label": label, "why": why[c]} for c, label, _a in checks if why[c] and why[c] != NOT_CRITICAL],
            "skipped": [label for c, label, _a in checks if why[c] == NOT_CRITICAL]}      # nobody will ever look: not a gap to close
