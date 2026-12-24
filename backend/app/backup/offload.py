"""What-if: move the backups of some policies to a separate NAS. Pure maths over the unexpired catalog images (`dr.models.BackupImage`),
the unit -> disk pool map and the disk pool rows of `analysis.storage_table`; the DB read is `service.offload`.

Sizes are TB (1024^4). "Before dedup" = logical size of the live images (image kilobytes); "after dedup" = estimated physical size
on the pool: a RANGE for MSDP / PureDisk (low = logic x used / logic of the pool, high = min(logic, used)), logic itself for other
pool types. Backups already written stay where they are: the space comes back as their copies expire (`released`)."""
import datetime as dt
import json
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .. import metrics
from . import analysis

TB = 1024 ** 3                       # kilobytes per TB
MIN_COVERAGE_PCT = 80.0
HORIZONS = (30, 90, 365)
DEDUP_TYPES = ("PUREDISK", "MSDP")


def _r(x: Optional[float], n: int = 2) -> Optional[float]:
    return None if x is None else round(x, n)


def _ba(before: float, low: float, high: float) -> Dict[str, Any]:
    """Before / after dedup of one size: after as a range, % cut and dedup ratio at both ends."""
    return {"beforeTB": _r(before), "afterLowTB": _r(low), "afterHighTB": _r(high),
            "reductionPctLow": _r((1 - high / before) * 100, 1) if before else None,
            "reductionPctHigh": _r((1 - low / before) * 100, 1) if before else None,
            "dedupRatioLow": _r(before / high) if high else None, "dedupRatioHigh": _r(before / low) if low else None}


def _tail(rest: Iterable[Any]) -> Tuple[Optional[dt.datetime], Optional[dt.datetime]]:
    """(backupTime, image expires_at) from the optional trailing fields of an image tuple."""
    return (list(rest) + [None, None])[:2]


def copies(units: Any) -> List[List[Any]]:
    """[[storage unit, expiry], …] of an image: `storage_units` as stored (JSON text) or already parsed. The catalog read parses it
    once, since the what-if walks every image several times."""
    return json.loads(units or "[]") if units is None or isinstance(units, str) else units


def _live_pools(units: Any, nbu_key: str, unit_pool: Dict[Tuple[str, str], str], now: dt.datetime, expires: Optional[dt.datetime] = None):
    """(pool -> latest expiry or None = never, any live copy) of one image: one entry per pool however many copies it has there.
    An image with no copy listed (NetBackup gave no storage unit) is live while its own expires_at is open; it sits on no pool."""
    out: Dict[str, Optional[dt.datetime]] = {}
    listed = copies(units)
    live = not listed and (expires is None or expires > now)
    for unit, exp in listed:
        e = dt.datetime.fromisoformat(exp.rstrip("Z")) if exp else None
        if e is not None and e < now:
            continue
        live = True
        pool = unit_pool.get((nbu_key, unit))
        if pool is None:
            continue
        out[pool] = (None if out[pool] is None or e is None else max(e, out[pool])) if pool in out else e
    return out, live


def catalog_growth(images: Iterable[tuple], unit_pool: Dict[Tuple[str, str], str], now: dt.datetime) -> Dict[Tuple[str, str], Tuple[float, float]]:
    """{(nbuKey, pool): (logic TB alive, logic TB written in the last 30 days)} from images = (nbuKey, policy, kbytes, units as `copies` takes them, backupTime, expires_at).
    shortcut: the catalog only keeps live images, so images written and already expired within 30 days are not counted (rate a little low)."""
    since = now - dt.timedelta(days=30)
    out: Dict[Tuple[str, str], List[float]] = defaultdict(lambda: [0.0, 0.0])
    for key, _policy, kb, units, *rest in images:
        written, expires = _tail(rest)
        if not kb:
            continue
        for pool in _live_pools(units, key, unit_pool, now, expires)[0]:
            o = out[(key, pool)]
            o[0] += kb / TB
            if written and written >= since:
                o[1] += kb / TB
    return {k: (v[0], v[1]) for k, v in out.items()}


def simulate(pools: List[Dict[str, Any]], unit_pool: Dict[Tuple[str, str], str], images: Iterable[tuple],
             selected: Set[Tuple[str, str]], th: analysis.BackupThresholds, now: dt.datetime, pools_selected: Optional[Set[Tuple[str, str]]] = None,
             nas_capacity_tb: Optional[float] = None, nas_ratio: float = 1.0, start: Optional[dt.datetime] = None,
             growth_pct_year: Optional[float] = None, known_policies: Iterable[Tuple[str, str]] = ()) -> Dict[str, Any]:
    """pools = `analysis.storage_table` rows; unit_pool = {(nbuKey, unit): pool}; images = (nbuKey, policy, kbytes, units as `copies` takes them, backupTime, expires_at);
    known_policies = {(nbuKey, policy)} read from NetBackup: listed even with no image in the catalog;
    selected = {(nbuKey, policy)}; pools_selected = {(nbuKey, pool)} the pools the policies move away from (None = every pool they are on).
    nas_ratio = dedup / compression of the NAS (x:1); start = day the backups switch (releases are counted from it); growth_pct_year = data growth
    typed by hand (percent / year, replaces the trend)."""
    start = max(start or now, now)
    pct_y = None if growth_pct_year is None else growth_pct_year / 100.0
    live_all: Dict[Tuple[str, str], float] = defaultdict(float)       # logic of every live image per pool
    sel_pool: Dict[Tuple[str, str], float] = defaultdict(float)
    nas_pool: Dict[Tuple[str, str], float] = defaultdict(float)       # selected logic counted once, on the first pool of the image
    rel: Dict[Tuple[str, str], List[Tuple[Optional[dt.datetime], float]]] = defaultdict(list)
    pol: Dict[Tuple[str, str], Dict[str, Any]] = {}
    den: Dict[str, float] = defaultdict(float)
    num: Dict[str, float] = defaultdict(float)
    nas_logic = 0.0
    n_img = n_units = n_live = n_pooled = n_jobs = 0
    pool_keys = {(r["nbuKey"], r["name"]) for r in pools}
    unmapped: Dict[str, List[float]] = defaultdict(lambda: [0, 0.0])  # storage units of live images (selected policies) with no known disk pool
    for key, policy, kb, units, *rest in images:
        by_pool, live = _live_pools(units, key, unit_pool, now, _tail(rest)[1])
        from_jobs = len(rest) > 2 and bool(rest[2])                    # storage unit inferred from the policy's jobs (service._units_from_jobs)
        n_img += 1
        n_jobs += from_jobs
        n_units += copies(units) != [] and not from_jobs
        n_live += live
        n_pooled += bool(by_pool)
        if not live or not kb:
            continue
        logic = kb / TB
        den[key] += logic
        if by_pool:
            num[key] += logic
        is_sel = (key, policy) in selected
        if is_sel or not selected:                                     # nothing chosen yet: report every policy's units
            for unit in {u for u, _e in copies(units) if (key, unit_pool.get((key, u))) not in pool_keys}:
                unmapped[unit][0] += 1
                unmapped[unit][1] += logic
        moved = {pl: e for pl, e in by_pool.items() if pools_selected is None or (key, pl) in pools_selected} if is_sel else {}
        p = pol.setdefault((key, policy or ""), {"images": 0, "logic": 0.0, "pools": defaultdict(float)})
        p["images"] += 1
        p["logic"] += logic
        if is_sel and (moved or (not by_pool and pools_selected is None)):     # an image on no known pool moves only when no pool was picked
            nas_logic += logic
            if moved:
                nas_pool[(key, min(moved))] += logic
        for pool, exp in by_pool.items():
            live_all[(key, pool)] += logic
            p["pools"][pool] += logic
            if pool in moved:
                sel_pool[(key, pool)] += logic
                rel[(key, pool)].append((exp, logic))

    for key, name in known_policies:                                  # no live image: listed, but its size cannot be computed
        pol.setdefault((key, name), {"images": 0, "logic": 0.0, "pools": defaultdict(float)})

    info = {}
    for row in pools:
        k = (row["nbuKey"], row["name"])
        info[k] = (row, row["usedTB"], live_all.get(k, 0.0), str(row.get("type") or "").upper() in DEDUP_TYPES)

    def phys(pool_key, logic):
        """(low, high) physical TB of `logic` TB of this pool's images; None when the pool has no used figure."""
        row, used, total_logic, dedup = info[pool_key]
        if used is None:
            return None
        if not dedup or not total_logic:
            return min(logic, used), min(logic, used)
        low = min(logic * used / total_logic, used)                       # its share of the pool at the pool's average dedup
        # high: the policy's own footprint when deduplicated on its own, at the NAS ratio typed (1:1 = no dedup at all)
        return low, max(low, min(logic / max(nas_ratio, 1.0), used))

    out_pools, sums = [], defaultdict(float)
    horizons = [(f"{d} ngày", d) for d in HORIZONS] + [("Hết retention", None)]
    total_rel = {lbl: [0.0, 0.0, 0.0] for lbl, _ in horizons}
    for k, (row, used, logic_all, dedup) in info.items():
        sel = sel_pool.get(k, 0.0)
        ratio = (logic_all / used if logic_all and used else None) if dedup else (1.0 if used is not None else None)
        item = {"nbuKey": k[0], "name": k[1], "type": row.get("type"), "dedup": dedup, "totalTB": row["totalTB"], "highWaterPct": row.get("highWaterPct"),
                "asIs": {"logicTB": _r(logic_all), "usedTB": used, "usedPct": row["usedPct"], "dedupRatio": _r(ratio),
                         "growthTBPerDay": row["growthTBPerDay"], "daysToFull": row["daysToFull"], "fill": row.get("fill"), "status": row["status"], "levelReason": row["levelReason"]},
                "selected": None, "toBe": None, "released": []}
        ph = phys(k, sel) if sel else None
        if ph:
            low, high = ph
            share = sel / logic_all
            tot, hwm = row["totalTB"], (row.get("highWaterPct") or 98.0) / 100.0
            used_hi, used_lo = used - low, used - high            # pessimistic / optimistic used after the old backups expire
            fill = row.get("fill") or {}
            g = fill["perDayTB"] if fill.get("source") else row["growthTBPerDay"]      # same rate (and source) as the as-is figures
            if pct_y is not None:                                 # typed growth: logic x pct / 365, physical = / the pool's dedup ratio
                g, src = (logic_all - sel) / (ratio or 1.0) * pct_y / 365, "manual"
                g2 = g
                fill = {**fill, "source": src}
            else:
                g2 = g * (1 - share) if g is not None and g > 0 else None      # the ingest of the moved policies leaves the pool
            def days(u):
                if not g2 or not tot:
                    return None
                d = max(0.0, (tot * hwm - u) / g2)
                return round(d) if d <= metrics.MAX_FORECAST_DAYS else None
            d_lo, d_hi = days(used_hi), days(used_lo)
            pct_hi = used_hi / tot * 100 if tot else None
            st, why = analysis.storage_level(pct_hi, d_lo, row.get("state"), th, hwm=hwm * 100)
            item["selected"] = {"logicTB": _r(sel), "logicSharePct": _r(share * 100, 1), "physicalLowTB": _r(low), "physicalHighTB": _r(high),
                                "usedReductionPctLow": _r(low / used * 100, 1) if used else None, "usedReductionPctHigh": _r(high / used * 100, 1) if used else None}
            item["toBe"] = {"logicTB": _r(logic_all - sel), "usedLowTB": _r(used_lo), "usedHighTB": _r(used_hi),
                            "usedPctLow": _r(used_lo / tot * 100, 1) if tot else None, "usedPctHigh": _r(pct_hi, 1),
                            "growthTBPerDay": _r(g2, 3), "growthKnown": g2 is not None, "daysToFullLow": d_lo, "daysToFullHigh": d_hi,
                            "fillLow": analysis.fill_eta(used_hi, tot, row.get("highWaterPct"), g if g2 is None else g2, now, fill.get("source")),
                            "fillHigh": analysis.fill_eta(used_lo, tot, row.get("highWaterPct"), g if g2 is None else g2, now, fill.get("source")),
                            "status": st, "levelReason": why}
            for lbl, d in horizons:
                lim = None if d is None else start + dt.timedelta(days=d)
                lg = sum(x for e, x in rel[k] if e is not None and e >= start and (lim is None or e < lim))
                lo, hi = phys(k, lg)
                item["released"].append({"label": lbl, "logicTB": _r(lg), "physicalLowTB": _r(lo), "physicalHighTB": _r(hi)})
                total_rel[lbl][0] += lg
                total_rel[lbl][1] += lo
                total_rel[lbl][2] += hi
            never = sum(x for e, x in rel[k] if e is None)
            item["neverLogicTB"] = _r(never)
            sums["never"] += never
            sums["low"] += low
            sums["high"] += high
            sums["logic"] += sel
            sums["used"] += used
            sums["poolsTotal"] += tot or 0
            if pct_y is not None:                                 # NAS 12-month growth = moved logic x pct
                sums["growthLogic"] += sel * pct_y
                sums["growthPhys"] += sel * pct_y / (ratio or 1.0)
            elif g2 is not None:                                  # NAS 12-month growth: the ingest that moves = growth x share
                sums["growthPhys"] += g * share * 365
                sums["growthLogic"] += g * share * 365 * (ratio or 1.0)
        out_pools.append(item)

    nas_low = nas_high = 0.0
    for k, lg in nas_pool.items():
        if k in info and info[k][1] is not None:
            lo, hi = phys(k, lg)
            nas_low += lo
            nas_high += hi
    unplaced = nas_logic - sum(nas_pool.values())                 # selected images with no disk pool: no dedup figure, kept as is
    nas_low, nas_high = nas_low + unplaced + sums["growthPhys"], nas_high + unplaced + sums["growthPhys"]
    nas_before = nas_logic + sums["growthLogic"]
    pools_total = sums["poolsTotal"]
    nas = {"logicNowTB": _r(nas_logic), "growth12mLogicTB": _r(sums["growthLogic"]), "growth12mPhysicalTB": _r(sums["growthPhys"]),
           **_ba(nas_before, nas_low, nas_high), "poolsTotalTB": _r(pools_total),
           "pctOfPoolsLow": _r(nas_low / pools_total * 100, 1) if pools_total else None,
           "pctOfPoolsHigh": _r(nas_high / pools_total * 100, 1) if pools_total else None,
           "ratio": nas_ratio, "nowTB": _r(nas_logic / nas_ratio), "needTB": _r(nas_before / nas_ratio),
           "growthTBPerDay": _r(sums["growthLogic"] / 365 / nas_ratio, 3)}
    if nas_capacity_tb:                                           # does the planned NAS hold the data + 12 months, and when does it fill up
        now_tb, need_tb = nas_logic / nas_ratio, nas_before / nas_ratio
        nas.update({"capacityTB": nas_capacity_tb, "fits": need_tb <= nas_capacity_tb, "shortTB": _r(max(0.0, need_tb - nas_capacity_tb)),
                    "freeTB": _r(nas_capacity_tb - now_tb), "usedPct": _r(now_tb / nas_capacity_tb * 100, 1),
                    "fill": analysis.fill_eta(now_tb, nas_capacity_tb, 100.0, sums["growthLogic"] / 365 / nas_ratio, now, "manual" if pct_y is not None else None)})

    policies = []
    for (key, name), p in sorted(pol.items(), key=lambda kv: (-kv[1]["logic"], kv[0])):
        if not name:
            continue
        lo = hi = pooled = 0.0
        for pool, lg in p["pools"].items():
            pk = (key, pool)
            if pk in info and info[pk][1] is not None:
                a, b = phys(pk, lg)
                lo, hi, pooled = lo + a, hi + b, pooled + lg
        item = {"key": f"{key}|{name}", "nbuKey": key, "name": name, "images": p["images"], "logicTB": _r(p["logic"]),
                "selected": (key, name) in selected, **_ba(pooled, lo, hi)}
        if not p["images"]:
            item.update(logicTB=None, beforeTB=None, afterLowTB=None, afterHighTB=None, noCatalog=True)
        policies.append(item)
    chosen = any(p["selected"] for p in policies)
    cov = sum(num.values()) / sum(den.values()) * 100 if sum(den.values()) else None
    return {
        "policies": policies, "pools": out_pools,
        "total": {**_ba(sums["logic"], sums["low"], sums["high"]), "poolUsedTB": _r(sums["used"]),
                  "usedReductionPctLow": _r(sums["low"] / sums["used"] * 100, 1) if sums["used"] else None,
                  "usedReductionPctHigh": _r(sums["high"] / sums["used"] * 100, 1) if sums["used"] else None} if chosen else None,
        "released": [{"label": lbl, "logicTB": _r(v[0]), "physicalLowTB": _r(v[1]), "physicalHighTB": _r(v[2])} for lbl, v in total_rel.items()] if chosen else [],
        "neverLogicTB": _r(sums["never"]), "nas": nas if chosen else None,
        "inputs": {"policies": [p["key"] for p in policies if p["selected"]], "pools": sorted(f"{k}|{n}" for k, n in pools_selected) if pools_selected else [],
                   "nasCapacityTB": nas_capacity_tb, "nasRatio": nas_ratio, "start": start.date().isoformat(), "growthPctYear": growth_pct_year},
        "catalog": {"images": n_img, "withUnits": n_units, "live": n_live, "livePooled": n_pooled, "unitsKnown": n_units + n_jobs > 0, "unitsFromJobs": n_jobs, "poolsKnown": bool(unit_pool),
                    "unmappedUnits": [{"unit": u, "images": v[0], "logicTB": _r(v[1])} for u, v in sorted(unmapped.items(), key=lambda x: -x[1][1])[:5]]},
        "coveragePct": _r(cov, 1), "coverageWarn": cov is not None and cov < MIN_COVERAGE_PCT, "minCoveragePct": MIN_COVERAGE_PCT,
    }
