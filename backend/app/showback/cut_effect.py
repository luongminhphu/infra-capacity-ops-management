"""Trước / sau khi giảm vCPU / RAM: did the VM get worse once the cut was carried out? Kept as JSON on its reclaim_item (`perf`):
  before {busy, ram, ready, costop}   busy / ram at the last proposal, ready / co-stop p95 of the 7 days up to the last read of the old size
  since                               when the VM got its present size
  after  {busy, ram, ready, costop}   recomputed daily from day 7 to day 30 after `since`
  worse  [reasons]                    only what a cut can cause: CPU busy ≥ 90 % (a proposal aims at ≤ 70) on ≥ 10 measured days, or guest
                                      RAM peak ≥ 90 % (it aims at ≤ 80)
CPU ready and co-stop depend on the host, a smaller VM does not raise them: a rise is shown as a tight host, never as a bad cut."""
import datetime as dt
import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..contention import rules as R, service as contention
from ..shared.text import vn_num
from ..timeutil import iso_z, parse_iso_utc, to_vn_date
from .models import ReclaimItem as Item
from .reclaim import trusted_mem

FROM_DAY, TO_DAY = 7, 30
WINDOW = dt.timedelta(days=7)
MIN_POINTS = 24
BUSY_BAD, BUSY_DAYS = 90.0, 10
RAM_BAD = 90.0
KINDS = ("rightsize", "rightsize_ram")
FIGURES = {"busy": "CPU lúc bận", "ram": "đỉnh RAM trong HĐH", "ready": "CPU ready p95", "costop": "co-stop p95"}
DIGITS = {"busy": 0, "ram": 0, "ready": 1, "costop": 1}


def _get(it: Item) -> Dict[str, Any]:
    return json.loads(it.perf or "{}")


def _put(it: Item, p: Dict[str, Any]) -> None:
    it.perf = json.dumps(p, ensure_ascii=False)


def _load(v: Dict[str, Any], mem: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return {"busy": v.get("cpuBusyPct"), "ram": mem["peakPct"] if trusted_mem(v, mem) else None}


def proposed(it: Item, v: Dict[str, Any], mem: Optional[Dict[str, Any]]) -> None:
    """The proposal still stands: the load of the VM at its present size."""
    if it.kind in KINDS:
        _put(it, {"before": _load(v, mem)})


def noticed(db: Session, items: List[Item]) -> None:
    """The cut was just seen: keep the last week of the old size."""
    items = [it for it in items if it.kind in KINDS]
    got = contention.p95s(db, {(it.vcenter_key, it.name): (it.last_seen - WINDOW, it.last_seen) for it in items}, MIN_POINTS)
    for it in items:
        p = _get(it)
        week = got.get((it.vcenter_key, it.name)) or {}
        p["before"] = {**p.get("before", {}), "ready": week.get("readyPct"), "costop": week.get("costopPct")}
        _put(it, p)


def resized(it: Item, at: Optional[dt.datetime]) -> None:
    """The VM got its present size at `at`: the cut itself, or a part of it given back. None = cannot be compared from now on."""
    if it.kind in KINDS:
        p = _get(it)
        _put(it, {"before": p.get("before", {}), **({"since": iso_z(at)} if at else {})})


def measure(db: Session, items: List[Item], vm_of, size_of, mem: Dict[Any, Any], now: dt.datetime) -> None:
    """Finished cuts still at the size they were cut to, 7 to 30 days on."""
    todo = []
    for it in items:
        p = _get(it)
        since, v = parse_iso_utc(p["since"]) if p.get("since") else None, vm_of(it)
        if since is None or not FROM_DAY <= (to_vn_date(now) - to_vn_date(since)).days <= TO_DAY:
            continue
        if v is None or not v.get("isPoweredOn") or size_of(it, v) != it.qty_after:
            if p.pop("worse", None):                    # cut further or off: this cut no longer explains the load
                _put(it, p)
            continue
        todo.append((it, p, v))
    got = contention.p95s(db, {(it.vcenter_key, v["vm"]): (now - WINDOW, now) for it, _p, v in todo}, MIN_POINTS)
    for it, p, v in todo:
        week = got.get((it.vcenter_key, v["vm"])) or {}
        after = {**_load(v, mem.get((it.vcenter_key, v["vm"]))), "ready": week.get("readyPct"), "costop": week.get("costopPct")}
        if (v.get("cpuDays") or 0) < BUSY_DAYS:
            after["busy"] = None                        # the p90 of fewer days is their peak
        worse = [f"{FIGURES[k]} {vn_num(after[k], 0)} %" for k, kind, bad in (("busy", "rightsize", BUSY_BAD), ("ram", "rightsize_ram", RAM_BAD))
                 if it.kind == kind and after[k] is not None and after[k] >= bad]
        _put(it, {**{k: x for k, x in p.items() if k != "worse"}, "after": after, "at": iso_z(now), **({"worse": worse} if worse else {})})


def view(it: Item, now: dt.datetime) -> Optional[Dict[str, Any]]:
    """For the page / Excel / Inbox: {level ok | bad | none, text}. None = not a cut."""
    if it.kind not in KINDS or it.state == "open":
        return None
    p = _get(it)
    b, a = p.get("before") or {}, p.get("after") or {}
    pairs = [f"{label} {vn_num(b[k], DIGITS[k])} → {vn_num(a[k], DIGITS[k])} %" for k, label in FIGURES.items() if b.get(k) is not None and a.get(k) is not None]
    since = parse_iso_utc(p["since"]) if p.get("since") else None
    if it.state == "done" and p.get("worse"):
        if since and (to_vn_date(now) - to_vn_date(since)).days <= TO_DAY:
            return {"level": "bad", "text": f"VM xấu đi: {', '.join(p['worse'])}. Trả lại cấu hình cũ" + (f" ({'; '.join(pairs)})" if pairs else "")}
        return {"level": "none", "text": f"VM từng xấu đi ({'; '.join(pairs) or ', '.join(p['worse'])}), đã hết {TO_DAY} ngày theo dõi"}
    if not pairs:
        wait = since and (to_vn_date(now) - to_vn_date(since)).days < FROM_DAY
        return {"level": "none", "text": f"Chờ đủ {FROM_DAY} ngày sau khi cắt" if wait and it.state == "done" else "Chưa so được: thiếu số đo trước hoặc sau khi cắt"}
    tight = any((a.get(k) or 0) >= lim > (b.get(k) if b.get(k) is not None else lim) for k, lim in (("ready", R.READY[0]), ("costop", R.COSTOP[0])))
    return {"level": "ok", "text": "; ".join(pairs) + (". Host đang chật, không phải do cắt" if tight else "")}


def worse(db: Session, now: dt.datetime) -> List[Dict[str, Any]]:
    """Open warnings, for the Inbox. The JSON holds "worse" only while the last daily look said so."""
    out = []
    for it in db.query(Item).filter(Item.state == "done", Item.kind.in_(KINDS), Item.perf.like('%"worse"%')).order_by(Item.id):
        v = view(it, now)
        if v and v["level"] == "bad":
            out.append({"id": it.id, "kind": it.kind, "vm": it.name, "ip": it.ip, "vcenterKey": it.vcenter_key, "system": it.system_label, "evidence": it.evidence, "text": v["text"]})
    return out
