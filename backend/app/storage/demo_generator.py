"""Demo storage arrays (DEMO mode, rule 2): Pure FlashArray//X20R3 or //RC20 (refurbished line) and NetApp AFF A300, with volumes /
LUNs / NFS exports that back the demo vCenter datastores (same correlation keys as real arrays), so the
datastore ↔ volume ↔ VM view works without hardware. Same shape as pure.parse / netapp.parse."""
import datetime as dt
import hashlib
import json
import random
import time
from typing import Any, Dict, List

from ..shared.identity import norm_naa
from . import StorageConfig

DEMO_NFS_HOST = "10.20.0.11"


def _model(cfg: StorageConfig) -> str:
    if cfg.vendor == "netapp":
        return "AFF-A300"
    return "FA-RC20" if "rc20" in f"{cfg.key} {cfg.name}".lower() else "FA-X20R3"


def _datastores() -> List[Dict[str, Any]]:
    try:
        from ..database import SessionLocal
        from ..models import DatastoreState
        with SessionLocal() as db:
            return [{"name": r.name, "vc": r.vcenter_key, "cap": r.capacity_gb, "used": r.capacity_gb - r.free_gb,
                     "backing": json.loads(r.backing or "{}")} for r in db.query(DatastoreState)]
    except Exception:  # noqa: BLE001 — tables not ready: empty demo array
        return []


def _slow_luns() -> List[str]:
    """NAAs the demo hosts measure as slow at the device (contention counters of the last vCenter sync)."""
    try:
        from ..contention.models import ContentionState
        from ..contention.rules import LATENCY
        from ..database import SessionLocal
        with SessionLocal() as db:
            return sorted({norm_naa(n) for (js,) in db.query(ContentionState.luns).filter(ContentionState.luns.isnot(None))
                           for n, ms in json.loads(js).items() if ms[0] >= LATENCY[0]})
    except Exception:  # noqa: BLE001 — tables not ready: every volume quiet
        return []


def _volume_perf(vendor: str, vol: Dict[str, Any], slow: List[str]) -> Dict[str, Any]:
    """Stable per volume (own hash, the seeded stream is not touched). A slow LUN is slow on the array too, except the last slow
    Pure one when there are several: array fine, time lost between host and array (sanMs)."""
    h = int(hashlib.sha1(vol["name"].encode()).hexdigest()[:8], 16)
    pure = vendor == "pure"
    read = round((0.3 if pure else 0.9) + (h % 10) / 10 * (0.5 if pure else 1.4), 2)
    san, iops = 0.2 if pure else None, 200 + h % 5800
    naa = norm_naa(vol.get("naa"))
    if naa in slow:
        between = [n for n in slow if n.startswith("624a9370")][-1:] if len(slow) > 1 else []
        if naa in between:
            san = 24.0
        else:
            read, iops = 26.4, 9000              # the demo VMs load it (vcenter/demo_generator.collect_perf)
    return {"latencyReadMs": read, "latencyWriteMs": round(read * 0.9, 2), "latencyMs": round(read * 0.97, 2), "sanMs": san, "qosMs": 0.0 if pure else None,
            "iops": float(iops), "mbps": round(iops * 0.055, 1)}


def collect(cfg: StorageConfig, peers: List[str]) -> Dict[str, Any]:
    """peers: keys of every demo source of the same vendor (Pure datastores are spread over them)."""
    rnd = random.Random(hashlib.sha1(cfg.key.encode()).hexdigest())
    drift = (time.time() / 86400.0) % 30
    now = dt.datetime.utcnow().replace(microsecond=0)
    peers = sorted(peers) or [cfg.key]
    vols, used, prov = [], 0.0, 0.0
    dss = _datastores()
    pure_naa = sorted(n for d in dss for n in (d["backing"].get("naa") or [])[:1] if n.startswith("naa.624a9370"))
    owner = {n: peers[i % len(peers)] for i, n in enumerate(pure_naa)}          # round robin over the demo FlashArrays
    seen = set()                                    # a LUN / export shared by several vCenters exists once on the array
    for d in dss:
        b = d["backing"]
        ident = (b.get("naa") or [None])[0] or b.get("nfsPath")
        if ident in seen:
            continue
        seen.add(ident)
        naa = (b.get("naa") or [None])[0]
        mine = False
        label = d["name"].lower()
        if any(label in v["name"] for v in vols):          # the same datastore name in another vCenter: names are unique on an array
            label = f"{label}-{d['vc'].lower()}"
        if cfg.vendor == "pure" and naa and naa.startswith("naa.624a9370"):
            mine = owner.get(naa) == cfg.key
            if mine:
                vols.append({"name": label, "container": "", "kind": "volume", "sizeGB": round(d["cap"], 1),
                             "usedGB": round(d["used"], 1), "physicalGB": round(d["used"] / 3.2, 1), "naa": naa, "nfsPath": None})
        elif cfg.vendor == "netapp" and naa and naa.startswith("naa.600a0980"):
            mine = True
            vols.append({"name": f"/vol/{label}_vol/{label}.lun", "container": "svm_vmware", "kind": "lun",
                         "sizeGB": round(d["cap"], 1), "usedGB": round(d["used"], 1), "physicalGB": None, "naa": naa, "nfsPath": None})
            # the FlexVol holding the LUN (thin); not added to the array's used / provisioned
            vols.append({"name": f"{label}_vol", "container": "svm_vmware", "kind": "volume", "sizeGB": round(d["cap"] * 1.1, 1),
                         "usedGB": round(d["used"] * 1.02, 1), "physicalGB": None, "naa": None, "nfsPath": None})
        elif cfg.vendor == "netapp" and b.get("nfsPath"):
            mine = True
            vols.append({"name": b["nfsPath"].strip("/"), "container": "svm_vmware", "kind": "volume", "sizeGB": round(d["cap"], 1),
                         "usedGB": round(d["used"], 1), "physicalGB": None, "naa": None, "nfsPath": b["nfsPath"]})
        if mine:
            used += d["used"]
            prov += d["cap"]
    # a few volumes not presented to VMware (file shares, SQL physical servers…)
    for i in range(3):
        size = rnd.choice([2048, 4096, 8192])
        vols.append({"name": f"{'cifs' if cfg.vendor == 'netapp' else 'sql-phys'}-{i + 1:02d}", "container": "svm_files" if cfg.vendor == "netapp" else "",
                     "kind": "volume", "sizeGB": float(size), "usedGB": round(size * rnd.uniform(0.3, 0.7), 1), "physicalGB": None,
                     "naa": None, "nfsPath": None})
        used += vols[-1]["usedGB"] / (3.0 if cfg.vendor == "pure" else 1.4)
        prov += size
    slow = _slow_luns()
    for v in vols:
        v.update(_volume_perf(cfg.vendor, v, slow))
    model = _model(cfg)
    physical_used = used / (3.0 if cfg.vendor == "pure" else 1.4)
    capacity = max(20480.0, round(physical_used / (0.62 + drift * 0.003) / 1024) * 1024)
    sn = lambda i: ("PCHFL" if cfg.vendor == "pure" else "7212") + hashlib.sha1(f"{cfg.key}{i}".encode()).hexdigest()[:6].upper()  # noqa: E731
    ctl = ([{"name": "CT0", "model": model, "status": "ready", "mode": "primary", "version": "6.5.8", "serial": sn(0)},
            {"name": "CT1", "model": model, "status": "ready", "mode": "secondary", "version": "6.5.8", "serial": sn(1)}]
           if cfg.vendor == "pure"
           else [{"name": f"{cfg.key}-0{i}", "model": model, "status": "up", "mode": "ha", "version": None, "serial": sn(i)}
                 for i in (1, 2)])
    issues, alerts = [], []
    if cfg.vendor == "netapp":
        issues.append({"name": f"{cfg.key}-02", "type": "failed_power_supply", "status": "failed", "details": "1 nguồn hỏng: PSU2"})
        alerts.append({"id": "ems-1", "severity": "warning", "summary": "Power supply 2 on node is in a degraded state.",
                       "component": f"{cfg.key}-02 monitor.chassisPowerSupply.degraded", "at": (now - dt.timedelta(hours=3)).isoformat() + "Z"})
    elif "rc20" in model.lower():
        alerts.append({"id": "pure-77", "severity": "warning", "summary": "Array space utilisation above 75%",
                       "component": "array.capacity", "at": (now - dt.timedelta(hours=10)).isoformat() + "Z"})
    return {
        "array": {"vendor": cfg.vendor, "name": cfg.name, "model": model,
                  "version": "Purity//FA 6.5.8" if cfg.vendor == "pure" else "NetApp Release 9.11.1P13",
                  "capacityGB": capacity, "usedGB": round(physical_used, 1), "provisionedGB": round(prov, 1),
                  "dataReduction": 3.0 if cfg.vendor == "pure" else 1.4,
                  "latencyReadMs": round(rnd.uniform(0.3, 0.8) if cfg.vendor == "pure" else rnd.uniform(0.8, 2.5), 2),
                  "latencyWriteMs": round(rnd.uniform(0.2, 0.6) if cfg.vendor == "pure" else rnd.uniform(0.5, 1.8), 2),
                  "iops": rnd.randint(8000, 45000), "throughputMBps": round(rnd.uniform(300, 1800), 1),
                  "controllers": ctl, "hardwareIssues": issues},
        "volumes": vols, "alerts": alerts,
        "nfsEndpoints": [{"svm": "svm_vmware", "ip": DEMO_NFS_HOST}] if cfg.vendor == "netapp" else [],
    }
