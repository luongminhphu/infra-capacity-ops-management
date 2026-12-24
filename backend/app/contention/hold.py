"""Why the measured CPU of a VM cannot be used to take vCPU away: something keeps it low. Decided at each sync and stored on the VM
row (`cpu_hold`, capacity.right_vcpu), so every page and report gives the same answer.

  CPU limit   held back ≥ 1 % of the time on ≥ 2 of the last 7 days, or a limit is set and the counter was not read
  RAM         balloon / swap in ≥ 3 syncs in a row on any of the last 7 days, or a memory limit below the RAM given
  storage     latency ≥ 20 ms in at least a quarter of the readings of the last 7 days (one slow backup hour is not enough)
A mark lasts 7 days, by when the p90 of 30 days (usage.py) comes from the free days. RAM use inside the guest is no reason: a
database keeps its cache."""
import datetime as dt
import json
from collections import Counter
from typing import Any, Dict, List

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from .. import capacity
from ..baseline.models import CfgFactState
from ..cmdb.models import vc_key
from ..cmdb.registry import chunks
from ..models import MetricPoint
from ..shared.text import vn_num
from ..vcenter.perf import vm_key
from . import rules as R
from .models import ContentionState

DAYS = 7
LIMIT, RAM = 1, 2
LIMITED_PCT = 1.0
LIMIT_DAYS = 2
SLOW_SHARE, SLOW_MIN = 0.25, 3


def now_held(db: Session, vcenter_key: str, extras: Dict[str, Any]) -> Dict[str, int]:
    """{VM key: marks} of the readings of this sync. Runs before contention/service.store, so the stored counts are of the previous one."""
    S = ContentionState
    was = {name: {"balloonPolls": b, "swapPolls": s} for name, b, s in
           db.query(S.name, S.balloon_polls, S.swap_polls).filter(S.vcenter_key == vcenter_key, S.kind == "vm")}
    out: Dict[str, int] = {}
    for p in (extras.get("perf") or {}).get("vms") or []:
        polls = was.get(p["vm"], p)
        squeezed = any((p.get(k) or 0) > 0 and (polls.get(n) or 0) + 1 >= R.SUSTAINED for k, n in (("balloonMB", "balloonPolls"), ("swappedMB", "swapPolls")))
        mark = LIMIT * ((p.get("limitedPct") or 0) >= LIMITED_PCT) | RAM * squeezed
        if mark:
            out[vm_key(p)] = mark
    return out


def _slow_disk(db: Session, vcenter_key: str, names: List[str], now: dt.datetime) -> Dict[str, str]:
    """{VM: reason} counted in the database: a week is some 170 readings per VM."""
    M, out = MetricPoint, {}
    by = {vc_key(vcenter_key, n): n for n in names}
    for part in chunks(list(by)):
        for entity, n, slow in (db.query(M.entity, func.count(), func.sum(case((M.value >= R.LATENCY[0], 1), else_=0)))
                                .filter(M.kind == "vm", M.metric == "latencyMs", M.entity.in_(part), M.at >= now - dt.timedelta(days=DAYS)).group_by(M.entity)):
            if slow >= SLOW_MIN and slow >= n * SLOW_SHARE:
                out[by[entity]] = f"độ trễ disk từ {vn_num(R.LATENCY[0], 0)} ms ở {slow} / {n} lần đo trong {DAYS} ngày"
    return out


def apply(db: Session, vcenter_key: str, vm_rows: List[Dict[str, Any]], extras: Dict[str, Any], now: dt.datetime) -> None:
    """Set cpuHold on the VMs that would get a vCPU proposal. After usage.update. Of two VMs with one name only
    the daily marks count (kept per instanceUuid): configuration and latency are known by name."""
    names = Counter(v["vm"] for v in vm_rows)
    cands = [v for v in vm_rows if (names[v["vm"]] == 1 or v.get("instanceUuid")) and capacity.right_vcpu(v)]
    if not cands:
        return
    facts = {f["vm"]: f["facts"] for f in (extras.get("config") or {}).get("vms") or []}
    unread = [v["vm"] for v in cands if "cpuHotAdd" not in facts.get(v["vm"], {})]      # config_facts failed this time: the last ones stored
    for part in chunks(unread):
        for name, last in db.query(CfgFactState.entity, CfgFactState.facts).filter(
                CfgFactState.vcenter_key == vcenter_key, CfgFactState.scope == "vm", CfgFactState.entity.in_(part)):
            facts[name] = {**json.loads(last), **facts.get(name, {})}
    read = {p["vm"] for p in (extras.get("perf") or {}).get("vms") or [] if p.get("limitedPct") is not None}
    disk = _slow_disk(db, vcenter_key, [v["vm"] for v in cands], now)
    for v in cands:
        one = names[v["vm"]] == 1
        f, marks = facts.get(v["vm"]) or {} if one else {}, v.get("heldDays") or []
        limit, mem = f.get("cpuLimitMhz"), f.get("memLimitMB")
        days = sum(1 for m in marks if m & LIMIT)
        why = [f"bị CPU limit giữ lại ở {days} trong {DAYS} ngày gần nhất" if days >= LIMIT_DAYS else
               f"VM đặt CPU limit {vn_num(limit, 0)} MHz, chưa đo được mức bị giữ lại" if limit is not None and v["vm"] not in read else "",
               f"balloon hoặc swap kéo dài trong {DAYS} ngày gần nhất" if any(m & RAM for m in marks) else "",
               f"memory limit {vn_num(mem / 1024, 1)} GB thấp hơn RAM cấp" if mem is not None and mem < float(v.get("ramGB") or 0) * 1024 else "",
               disk.get(v["vm"], "") if one else ""]
        v["cpuHold"] = "; ".join(filter(None, why))[:300] or None
