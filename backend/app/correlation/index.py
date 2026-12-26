"""Serial index + IP history, rebuilt after the CI registry at every leader round (docs/design/ico-correlation-impl.md §5).

`load` reads every source table once (no query per device) into a Ctx that the rule engine reuses; `serial_rows` /
`ip_rows` are pure; `build` writes only the differences. A source that is not `ok` (source_status) never moves
last_seen and never ends an IP binding (D6).
"""
import datetime as dt
import json
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session, undefer

from ..cmdb.query import parse_attrs
from .. import data_access, features, source_status
from ..cmdb.models import Ci, CiKey, CiLink, primary_links, vc_key
from ..config import get_settings
from ..shared.identity import ip_for_identity, is_junk_serial, norm_serial, usable_serial
from ..storage import paths
from ..monitoring.devices import is_fresh
from .models import IpBinding, NetIface, SerialAlias, SerialIndex, VnetPortgroup, VnetSwitch

logger = logging.getLogger(__name__)

ALWAYS_OK = ("asset", "finance")          # typed / imported data: never "down"
SCOPE = "default"                         # one network scope (decision 14.1 of ico-correlation.md)
TOUCH_MINUTES = 30                        # last_seen written again only after this long (fewer writes)
CHUNK = 1000


@dataclass
class Ctx:
    now: dt.datetime
    ok: Set[Tuple[str, str]] = field(default_factory=set)          # (family, source key) synced ok
    fam_ok: Dict[str, bool] = field(default_factory=dict)          # family → every configured source ok
    configured: Dict[str, List[str]] = field(default_factory=dict)  # family → source keys
    cis: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    ci_by: Dict[Tuple[str, str], int] = field(default_factory=dict)
    serial_ci: Dict[str, int] = field(default_factory=dict)        # serial → physical_server / storage_array CI
    uuid_ci: Dict[str, int] = field(default_factory=dict)
    vm_name_ci: Dict[Tuple[str, str], int] = field(default_factory=dict)
    links: List[Tuple[int, int, str, str]] = field(default_factory=list)
    hosts: List[Dict[str, Any]] = field(default_factory=list)
    vms: List[Dict[str, Any]] = field(default_factory=list)
    ome: List[Any] = field(default_factory=list)
    disks: List[Any] = field(default_factory=list)
    parts: List[Any] = field(default_factory=list)
    ship: Dict[str, dt.date] = field(default_factory=dict)
    arrays: List[Any] = field(default_factory=list)
    dc: List[Any] = field(default_factory=list)
    zbx: List[Tuple[Any, Optional[str]]] = field(default_factory=list)   # (zbx_device, Zabbix host name) of the declared Zabbix sources
    opex: List[Tuple] = field(default_factory=list)
    host_state: Dict[Tuple[str, str], Tuple[str, bool]] = field(default_factory=dict)  # (vCenter, host) → (connection, maintenance)
    datastores: List[Any] = field(default_factory=list)              # datastore_states of the declared vCenters
    host_paths: Dict[Tuple[str, str], Dict[str, Any]] = field(default_factory=dict)  # storage/paths.current
    vnet_switches: List[Any] = field(default_factory=list)           # vnet_switch / vnet_portgroup of the declared vCenters (X12, X13)
    vnet_portgroups: List[Any] = field(default_factory=list)
    held: Set[Tuple[str, str]] = field(default_factory=set)         # (rule, subject prefix) a rule could not judge this round
    ipam_hosts: List[Any] = field(default_factory=list)
    ipam_nets: List[Any] = field(default_factory=list)
    nets: List[Any] = field(default_factory=list)
    aliases: Dict[str, str] = field(default_factory=dict)
    platform: Dict[str, str] = field(default_factory=dict)         # vCenter key → vmware | proxmox | nutanix
    endpoints: List[Any] = field(default_factory=list)              # Sophos (E7)
    endpoint_ci: Dict[str, int] = field(default_factory=dict)       # endpoint id → VM CI (ep_vm_match, matched / pinned)
    ep_match: Dict[str, Any] = field(default_factory=dict)          # endpoint id → ep_vm_match row (every state)
    serials: List[Dict[str, Any]] = field(default_factory=list)     # filled by build (serial_rows)
    junk: List[Dict[str, Any]] = field(default_factory=list)        # devices reporting a placeholder serial (S08)
    bindings: List[Any] = field(default_factory=list)               # ip_binding rows after build (open + last 13 months)
    # filled by engine.prepare for the rules
    db_first: Dict[Tuple[str, str, str], dt.datetime] = field(default_factory=dict)
    db_running_last: Dict[str, dt.datetime] = field(default_factory=dict)
    db_components: Dict[str, List[Tuple[Optional[int], dt.datetime]]] = field(default_factory=dict)
    warranty: List[Dict[str, Any]] = field(default_factory=list)
    dell: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    critical: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    hw_status: Dict[str, str] = field(default_factory=dict)
    systems: Dict[int, Dict[str, Any]] = field(default_factory=dict)  # VM CI → {code, name, criticality, hasOwner}
    guest_names: Dict[int, Set[str]] = field(default_factory=dict)
    statuses: List[Dict[str, Any]] = field(default_factory=list)   # source_status.status_all rows of this round
    sophos_missing: Optional[Set[int]] = None                       # VM CIs with a missing Sophos cell (P01); None = not loaded
    itsm_backfilled: bool = True                                    # every ServiceDesk source finished its backfill (X06)
    vm_changes: List[Tuple[int, str, dt.datetime, Optional[str], Optional[str]]] = field(default_factory=list)  # (ci, kind, at, user, name)
    provision: Optional[Dict[str, Any]] = None                      # itsm.fulfil.report of the last PROVISION_DAYS (X07); None = not loaded
    itsm_links: Dict[int, List[Tuple[str, Optional[dt.datetime], Optional[dt.datetime]]]] = field(default_factory=dict)  # VM CI → strong (kind, created, resolved)
    clusters: List[Dict[str, Any]] = field(default_factory=list)    # {vcenterKey, cluster, at, facts} (vcenter/config_facts.py: DRS rules, HA)
    ha_off: Set[Tuple[str, str]] = field(default_factory=set)       # (vCenter, VM name) of powered-on VMs that HA does not restart
    memo: Dict[str, Any] = field(default_factory=dict)              # groupings the rules share, built once per round

    def families_ok(self, fams) -> bool:
        """Every configured family among `fams` synced ok, and at least one is configured."""
        watched = [f for f in fams if self.configured.get(f)]
        return bool(watched) and all(self.fam_ok.get(f) for f in watched)

    def source_ok(self, family: str, key: Optional[str]) -> bool:
        return family in ALWAYS_OK or (family, key or "") in self.ok

    def canon(self, serial: Any) -> str:
        sk = usable_serial(serial)
        return self.aliases.get(sk, sk)


def load(db: Session, now: Optional[dt.datetime] = None) -> Ctx:
    from ..hardware.models import HwDeviceState, HwDiskState, HwPartState, HwWarranty
    from ..ipam.models import IpamHost, IpamNetwork
    from ..models import DcAsset, StorageArrayState
    c = Ctx(now=now or dt.datetime.utcnow())
    c.statuses = source_status.status_all(db, c.now)
    for s in c.statuses:
        c.configured.setdefault(s["family"], []).append(s["key"])
        if s["state"] == "ok":
            c.ok.add((s["family"], s["key"]))
    c.fam_ok = {f: bool(keys) and all((f, k) in c.ok for k in keys) for f, keys in c.configured.items()}
    for f in ALWAYS_OK:
        c.fam_ok[f] = True
    for cid, typ, key, name, attrs, first in db.query(Ci.id, Ci.type, Ci.source_key, Ci.name, Ci.attrs, Ci.first_seen).filter(
            Ci.status == "active"):
        a = parse_attrs(attrs)
        c.cis[cid] = {"id": cid, "type": typ, "key": key, "name": name, "attrs": a, "firstSeen": first}
        c.ci_by[(typ, key)] = cid
        if typ == "vm":
            c.vm_name_ci.setdefault((a.get("vcenterKey") or "", (name or "").lower()), cid)
    from ..endpoint.models import EpVmMatch
    c.ep_match = {m.endpoint_id: m for m in db.query(EpVmMatch).filter(EpVmMatch.source_key.in_([x.key for x in get_settings().endpoint()]))}
    c.endpoint_ci = {ep: m.ci_id for ep, m in c.ep_match.items() if m.state in ("matched", "pinned") and m.ci_id in c.cis}
    for cid, kind, value in db.query(CiKey.ci_id, CiKey.kind, CiKey.value_norm).filter(CiKey.kind.in_(("serial", "instance_uuid"))):
        ci = c.cis.get(cid)
        if ci is None:
            continue
        if kind == "instance_uuid" and ci["type"] == "vm":
            c.uuid_ci[value] = cid
        elif kind == "serial" and ci["type"] in ("physical_server", "storage_array"):
            c.serial_ci.setdefault(value, cid)
    c.links = [tuple(r) for r in db.query(CiLink.from_ci, CiLink.to_ci, CiLink.relation, CiLink.confidence).order_by(primary_links().desc(), CiLink.id)]
    c.platform = {v.key: getattr(v, "platform", "vmware") for v in get_settings().vcenters()}
    vkeys = c.configured.get("virtualization", [])
    c.hosts, c.vms, _ = data_access.get_latest_combined(db, vkeys, include_import=False) if vkeys else ([], [], None)
    _load_placement(db, c, vkeys)
    hw = c.configured.get("hardware") or [""]
    c.ome = db.query(HwDeviceState).filter(HwDeviceState.source_key.in_(hw)).all()
    c.disks = db.query(HwDiskState).filter(HwDiskState.source_key.in_(hw)).all()
    c.parts = db.query(HwPartState).filter(HwPartState.source_key.in_(hw)).all()
    for tag, ship in db.query(HwWarranty.service_tag, HwWarranty.ship_date).filter(
            HwWarranty.source_key.in_(hw), HwWarranty.ship_date.isnot(None)):
        c.ship[norm_serial(tag)] = min(ship, c.ship.get(norm_serial(tag), ship))
    c.arrays = db.query(StorageArrayState).filter(StorageArrayState.source_key.in_(c.configured.get("storage") or [""])).all()
    c.dc = db.query(DcAsset).all()
    if c.configured.get("monitoring"):
        from ..monitoring.models import ZbxDevice, ZbxHost
        c.zbx = [(d, host or name) for d, host, name in db.query(ZbxDevice, ZbxHost.host, ZbxHost.name)
                 .outerjoin(ZbxHost, (ZbxHost.source_key == ZbxDevice.source_key) & (ZbxHost.hostid == ZbxDevice.hostid))
                 .filter(ZbxDevice.source_key.in_(c.configured["monitoring"]))]
    if features.is_on(features.get_features(db), "spend"):
        from ..spend.models import OpexAsset, OpexItem, SpendCategory
        c.opex = (db.query(OpexItem.id, OpexItem.code, OpexItem.title, OpexItem.status, OpexItem.start_date, OpexItem.end_date,
                           SpendCategory.grp, OpexAsset.serial, OpexAsset.vcenter_key, OpexAsset.host_name)
                  .join(OpexAsset, OpexAsset.opex_id == OpexItem.id)
                  .join(SpendCategory, SpendCategory.id == OpexItem.category_id).all())
    ip = c.configured.get("ipam") or [""]
    c.ipam_hosts = db.query(IpamHost).filter(IpamHost.source_key.in_(ip)).all()
    c.ipam_nets = db.query(IpamNetwork).filter(IpamNetwork.source_key.in_(ip)).all()
    c.nets = db.query(NetIface).all()
    from ..endpoint.models import EpEndpoint
    c.endpoints = db.query(EpEndpoint).filter(EpEndpoint.source_key.in_(c.configured.get("endpoint") or [""])).all()
    if c.configured.get("itsm"):
        _load_itsm(db, c)
    c.aliases = dict(db.query(SerialAlias.alias_key, SerialAlias.canonical_key))
    return c


PROVISION_DAYS = 90                       # new-VM requests kept in the Ctx (X07 filters by its own `days`)
CHANGE_DAYS = 90                          # VM created / removed events kept in the Ctx (X06 filters by its own `days`)


def _load_placement(db: Session, c: Ctx, vkeys) -> None:
    from ..baseline.models import CfgFactState as F
    q = db.query(F.vcenter_key, F.entity, F.captured_at, F.facts).filter(F.vcenter_key.in_(vkeys))
    c.clusters = [{"vcenterKey": vc, "cluster": name, "at": at, "facts": json.loads(facts)} for vc, name, at, facts in q.filter(F.scope == "cluster")]
    off = Counter((vc, vm) for vc, vm in db.query(F.vcenter_key, F.entity).filter(F.vcenter_key.in_(vkeys), F.scope == "vm", F.facts.like('%"haOff": true%')))
    twice = {k for k, n in Counter((v.get("vcenterKey") or "", v["vm"]) for v in c.vms).items() if n > 1}
    c.ha_off = set(off) - twice                       # two VMs of one name: not told apart


def _load_itsm(db: Session, c: Ctx) -> None:
    """X06 / X07 inputs, only when ServiceDesk is configured: backfill flags, VM created / removed events, their strong request links."""
    from ..events.models import ChangeLog
    from ..itsm.models import ItsmRequest, ItsmRequestCi, ItsmSourceState
    c.itsm_backfilled = all(d for (d,) in db.query(ItsmSourceState.backfill_done)
                            .filter(ItsmSourceState.source_key.in_(c.configured["itsm"])))
    c.vm_changes = [tuple(r) for r in db.query(ChangeLog.ci_id, ChangeLog.kind, ChangeLog.at, ChangeLog.user_name, ChangeLog.object_name)
                    .filter(ChangeLog.kind.in_(("vm_created", "vm_removed")), ChangeLog.ci_id.isnot(None),
                            ChangeLog.at >= c.now - dt.timedelta(days=CHANGE_DAYS))]
    ids = sorted({r[0] for r in c.vm_changes})
    for i in range(0, len(ids), 500):
        for ci, kind, created, resolved in (db.query(ItsmRequestCi.ci_id, ItsmRequest.kind, ItsmRequest.created_at, ItsmRequest.resolved_at)
                                            .join(ItsmRequest, ItsmRequest.id == ItsmRequestCi.request_id)
                                            .filter(ItsmRequestCi.match == "strong", ItsmRequestCi.ci_id.in_(ids[i:i + 500]))):
            c.itsm_links.setdefault(ci, []).append((kind, created, resolved))
    from ..itsm import fulfil
    try:
        c.provision = fulfil.report(db, {"since": c.now - dt.timedelta(days=PROVISION_DAYS), "now": c.now,
                                         "usable": {f: bool(c.fam_ok.get(f)) for f in ("backup", "monitoring")}})
    except Exception:  # noqa: BLE001 — X07 only: the other rules must still run (it reports "paused")
        logger.exception("Provisioning check failed")
        c.provision = None


# ---------------------------------------------------------------- serial index
def _row(serial_key, scope, family, source_key, ref_type, ref_id, label, model, ci_id, **attrs) -> Dict[str, Any]:
    return {"serial_key": serial_key[:128], "scope": scope, "family": family, "source_key": (source_key or "")[:64] or None,
            "ref_type": ref_type, "ref_id": str(ref_id)[:255], "label": (label or "")[:255] or None,
            "model": (model or "")[:128] or None, "ci_id": ci_id,
            "attrs": {k: v for k, v in attrs.items() if v not in (None, "")}}


def serial_rows(c: Ctx) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(index rows, devices reporting a placeholder serial). Pure on the Ctx."""
    out: List[Dict[str, Any]] = []
    junk: List[Dict[str, Any]] = []
    for h in c.hosts:
        vc = h.get("vcenterKey") or ""
        ci = c.ci_by.get(("hypervisor_host", vc_key(vc, h["host"])))
        reports_serial = c.platform.get(vc, "vmware") != "proxmox"          # Proxmox never reports one
        if reports_serial and is_junk_serial(h.get("serial")):
            junk.append({"source": "virtualization", "sourceKey": vc, "ref": h["host"], "label": h["host"],
                         "value": h.get("serial"), "ci_id": ci})
        sk = c.canon(h.get("serial"))
        if sk:
            out.append(_row(sk, "device", "virtualization", vc, "host", vc_key(vc, h["host"]), h["host"], h.get("model"), ci,
                            vendor=h.get("vendor"), vcenterKey=vc, cluster=h.get("cluster")))
    dev_ci: Dict[Tuple[str, int], Optional[int]] = {}
    for d in c.ome:
        sk = c.canon(d.service_tag)
        ci = c.serial_ci.get(sk) if sk else None
        dev_ci[(d.source_key, d.device_id)] = ci
        if not sk:
            junk.append({"source": "hardware", "sourceKey": d.source_key, "ref": str(d.device_id), "label": d.name,
                         "value": d.service_tag, "ci_id": None})
            continue
        out.append(_row(sk, "device", "hardware", d.source_key, "ome_device", f"{d.source_key}:{d.device_id}", d.name, d.model, ci,
                        status=d.status, idracIp=d.idrac_ip, shipDate=c.ship.get(sk) and c.ship[sk].isoformat(),
                        capturedAt=d.captured_at and d.captured_at.isoformat()))
    for x in c.disks:
        sk = c.canon(x.serial)
        if sk:
            out.append(_row(sk, "component", "hardware", x.source_key, "ome_disk", f"{x.source_key}:{x.device_id}:{x.slot}",
                            f"Ổ {x.slot}", x.model, dev_ci.get((x.source_key, x.device_id)), deviceId=x.device_id,
                            predictive=bool(x.predictive_failure) or None))
    for x in c.parts:
        sk = c.canon(x.serial)
        if sk:
            out.append(_row(sk, "component", "hardware", x.source_key, "ome_part", f"{x.source_key}:{x.device_id}:{x.kind}:{x.name}",
                            x.name, x.model, dev_ci.get((x.source_key, x.device_id)), deviceId=x.device_id, kind=x.kind))
    for a in c.arrays:
        for ctl in json.loads(a.controllers or "[]"):
            sk = c.canon(ctl.get("serial"))
            if sk:
                out.append(_row(sk, "device", "storage", a.source_key, "storage_controller", f"{a.source_key}:{ctl.get('name')}",
                                f"{a.name} · {ctl.get('name')}", ctl.get("model") or a.model, c.ci_by.get(("storage_array", a.source_key)),
                                vendor=a.vendor))
    with_serial = {c.ci_by.get(("dc_asset", a.asset_key)) for a in c.dc if c.canon(a.serial_key or a.serial)}
    by_name = {(z["source"], z["hostid"]) for cid in with_serial - {None} for z in c.cis[cid]["attrs"].get("zabbix") or []
               if z.get("matchedBy") == "name"}    # S16 reports these; a blank ledger serial leaves them to S01
    for d, host in c.zbx:
        if not is_fresh(d.measured_at, c.now):
            continue                                    # a serial Zabbix keeps for a switched-off device is not "running" (S01 / S03)
        serials = json.loads(d.serials_json or "[]")
        for s in serials:
            sk, member = c.canon(s["serial"]), s.get("member")
            if sk:
                out.append(_row(sk, "device", "monitoring", d.source_key, "zbx_device", f"{d.source_key}:{d.hostid}:{member or 0}",
                                f"{host or d.hostid}" + (f" · thành viên {member}" if member else ""), d.model, None, vendor=d.vendor, hostid=d.hostid, stack=len(serials) > 1 or None,
                                matchedBy="name" if (d.source_key, d.hostid) in by_name else None))
    for a in c.dc:
        sk = c.canon(a.serial_key or a.serial)
        if sk:
            out.append(_row(sk, "device", "asset", a.sheet, "dc_asset", a.asset_key, a.device_id or a.serial, a.model,
                            c.ci_by.get(("dc_asset", a.asset_key)), category=a.category, brand=a.brand, removed=bool(a.removed) or None,
                            acquiredOn=a.acquired_on and a.acquired_on.isoformat(), assetTag=a.asset_tag, location=a.location))
    for oid, code, title, status, start, end, grp, serial, vc, host in c.opex:
        sk = c.canon(serial)
        if sk:
            out.append(_row(sk, "device", "finance", "opex", "opex_asset", f"{code}:{sk}", code, None,
                            c.ci_by.get(("opex_item", code)), opexId=oid, title=title, status=status, group=grp,
                            start=start and start.isoformat(), end=end and end.isoformat(), vcenterKey=vc, hostName=host))
    for h in c.ipam_hosts:
        sk = c.canon(h.serial)
        if sk:
            out.append(_row(sk, "device", "ipam", h.source_key, "ipam_host", f"{h.source_key}:{h.host_id or h.ip}", h.hostname,
                            None, None, ip=h.ip))
    dedup: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for r in out:
        dedup.setdefault((r["serial_key"], r["ref_type"], r["ref_id"]), r)
    return list(dedup.values()), junk


def _write_serials(db: Session, c: Ctx, rows: List[Dict[str, Any]]) -> Dict[str, int]:
    have = {(s.serial_key, s.ref_type, s.ref_id): s for s in db.query(SerialIndex)}
    touch = c.now - dt.timedelta(minutes=TOUCH_MINUTES)
    new, upd = [], []
    for r in rows:
        ok = c.source_ok(r["family"], r["source_key"] if r["family"] != "finance" else None)
        k = (r["serial_key"], r["ref_type"], r["ref_id"])
        cur = have.get(k)
        attrs = json.dumps(r["attrs"], ensure_ascii=False, sort_keys=True, default=str)
        if cur is None:
            new.append({**r, "attrs": attrs, "first_seen": c.now, "last_seen": c.now})
            continue
        changed = (cur.ci_id, cur.label, cur.model, cur.attrs, cur.scope, cur.family, cur.source_key) != (
            r["ci_id"], r["label"], r["model"], attrs, r["scope"], r["family"], r["source_key"])
        if changed or (ok and cur.last_seen < touch):
            upd.append({"id": cur.id, "ci_id": r["ci_id"], "label": r["label"], "model": r["model"], "attrs": attrs,
                        "scope": r["scope"], "family": r["family"], "source_key": r["source_key"],
                        "last_seen": c.now if ok else cur.last_seen})
    for i in range(0, len(new), CHUNK):
        db.bulk_insert_mappings(SerialIndex, new[i:i + CHUNK])
    for i in range(0, len(upd), CHUNK):
        db.bulk_update_mappings(SerialIndex, upd[i:i + CHUNK])
    return {"serialsNew": len(new), "serialsUpdated": len(upd)}


# ---------------------------------------------------------------- IP bindings
def vm_ci_of(c: Ctx, n) -> Optional[int]:
    """VM CI of a net_iface row (instanceUuid, else vCenter + name)."""
    return c.uuid_ci.get(n.owner_ref.lower()) or c.vm_name_ci.get((n.source_key, (n.owner_name or "").lower()))


def ip_rows(c: Ctx) -> List[Dict[str, Any]]:
    """Every IP held now: {ip, role, source (family), source_key, ref, ci_id, label}. Pure on the Ctx."""
    out: List[Dict[str, Any]] = []
    for n in c.nets:
        if not n.ip:
            continue
        family = "endpoint" if n.source_kind == "sophos" else "virtualization"
        if n.owner_kind == "vm":
            ci = vm_ci_of(c, n)
        elif n.owner_kind == "host":
            ci = c.ci_by.get(("hypervisor_host", vc_key(n.source_key, n.owner_ref)))
        else:
            ci = c.endpoint_ci.get(n.owner_ref)          # Sophos endpoint → the VM the CI build matched it to
        out.append({"ip": n.ip, "role": n.role, "source": family, "source_key": n.source_key, "ref": n.owner_ref,
                    "ci_id": ci, "label": n.owner_name})
    for d in c.ome:
        ip = ip_for_identity(d.idrac_ip)
        if ip:
            out.append({"ip": ip, "role": "idrac", "source": "hardware", "source_key": d.source_key,
                        "ref": f"{d.source_key}:{d.device_id}", "ci_id": c.serial_ci.get(c.canon(d.service_tag)), "label": d.name})
    for a in c.arrays:
        for e in json.loads(a.nfs_endpoints or "[]"):
            ip = ip_for_identity(e.get("ip"))
            if ip:
                out.append({"ip": ip, "role": "data", "source": "storage", "source_key": a.source_key,
                            "ref": f"{a.source_key}:{e.get('svm') or ''}", "ci_id": c.ci_by.get(("storage_array", a.source_key)),
                            "label": f"{a.name} · {e.get('svm') or 'LIF'}"})
    for ci in c.cis.values():
        if ci["type"] == "backup_client":
            nbu, _, ck = ci["key"].partition(":")
            ip = ip_for_identity(ck)
            if ip:
                out.append({"ip": ip, "role": "backup", "source": "backup", "source_key": nbu, "ref": ck,
                            "ci_id": ci["id"], "label": ci["name"]})
    for h in c.ipam_hosts:
        ip = ip_for_identity(h.ip)
        if ip:
            out.append({"ip": ip, "role": "declared", "source": "ipam", "source_key": h.source_key,
                        "ref": str(h.host_id or h.ip), "ci_id": None, "label": h.hostname})
    dedup: Dict[Tuple, Dict[str, Any]] = {}
    for r in out:
        dedup.setdefault((r["ip"], SCOPE, r["source"], r["source_key"], r["ref"], r["role"]), r)
    return list(dedup.values())


def grace_minutes() -> int:
    return 2 * get_settings().poll_minutes


def _write_bindings(db: Session, c: Ctx, rows: List[Dict[str, Any]]) -> Dict[str, int]:
    desired = {(r["ip"], SCOPE, r["source"], r["source_key"], r["ref"], r["role"]): r for r in rows
               if c.source_ok(r["source"], r["source_key"])}
    open_rows = {(b.ip, b.scope, b.source, b.source_key, b.ref, b.role): b
                 for b in db.query(IpBinding).filter(IpBinding.ended_at.is_(None))}
    grace = dt.timedelta(minutes=grace_minutes())
    touch = c.now - dt.timedelta(minutes=TOUCH_MINUTES)
    new, upd = [], []
    opened = ended = 0
    for k, r in desired.items():
        b = open_rows.get(k)
        if b is not None and b.ci_id != r["ci_id"] and b.ci_id is not None and r["ci_id"] is not None:
            upd.append({"id": b.id, "ended_at": b.last_seen})     # the same record now belongs to another CI
            ended += 1
            b = None
        if b is None:
            new.append({"ip": r["ip"], "scope": SCOPE, "ci_id": r["ci_id"], "role": r["role"], "source": r["source"],
                        "source_key": r["source_key"], "ref": str(r["ref"])[:255], "label": (r["label"] or "")[:255] or None,
                        "first_seen": c.now, "last_seen": c.now, "ended_at": None})
            opened += 1
        elif b.last_seen < touch or b.ci_id != r["ci_id"] or b.label != ((r["label"] or "")[:255] or None):
            upd.append({"id": b.id, "last_seen": c.now, "ci_id": r["ci_id"], "label": (r["label"] or "")[:255] or None})
    for k, b in open_rows.items():
        if k in desired or not c.source_ok(b.source, b.source_key):
            continue                                              # still held / source down: keep (D6)
        if c.now - b.last_seen > grace:
            upd.append({"id": b.id, "ended_at": b.last_seen})
            ended += 1
    if upd:
        for i in range(0, len(upd), CHUNK):
            db.bulk_update_mappings(IpBinding, upd[i:i + CHUNK])
        db.flush()
    for i in range(0, len(new), CHUNK):
        db.bulk_insert_mappings(IpBinding, new[i:i + CHUNK])
    return {"bindingsOpened": opened, "bindingsEnded": ended}


def load_host_state(db: Session, c: Ctx) -> None:
    """Which hosts X09, X10, X12, X13, X14 may judge; only when one of them is on."""
    from ..models import HostHealthState
    c.host_state = {(h.vcenter_key, h.host): (h.connection, bool(h.maintenance))
                    for h in db.query(HostHealthState).filter(HostHealthState.vcenter_key.in_(c.configured.get("virtualization") or [""]))}


def load_vnet(db: Session, c: Ctx) -> None:
    """What X12 / X13 read; only when one of them is on."""
    vkeys = c.configured.get("virtualization") or [""]
    c.vnet_switches = db.query(VnetSwitch).filter(VnetSwitch.vcenter_key.in_(vkeys)).all()
    c.vnet_portgroups = db.query(VnetPortgroup).filter(VnetPortgroup.vcenter_key.in_(vkeys)).all()


def load_paths(db: Session, c: Ctx) -> None:
    """What X09 / X10 read; only when one of them is on."""
    from ..models import DatastoreState
    vkeys = c.configured.get("virtualization") or [""]
    c.datastores = db.query(DatastoreState).options(undefer(DatastoreState.hosts)).filter(DatastoreState.vcenter_key.in_(vkeys)).all()
    c.host_paths = paths.current(db, c.now)


def build(db: Session, now: Optional[dt.datetime] = None) -> Tuple[Ctx, Dict[str, Any]]:
    """Rebuild the serial index and the IP history; returns the Ctx (for the rule engine) and counters. Commits.
    Give it a session with expire_on_commit=False (scheduler._correlate): the Ctx keeps the rows it loaded for the rules,
    and expired rows would cost one SELECT per attribute read (8 000 at 3 000 VMs)."""
    started = time.monotonic()
    c = load(db, now)
    c.serials, c.junk = serial_rows(c)
    counts = _write_serials(db, c, c.serials)
    db.commit()
    counts.update(_write_bindings(db, c, ip_rows(c)))
    db.commit()
    since = c.now - dt.timedelta(days=400)
    c.bindings = db.query(IpBinding).filter((IpBinding.ended_at.is_(None)) | (IpBinding.ended_at >= since)).all()
    counts.update({"serials": len(c.serials), "ms": round((time.monotonic() - started) * 1000)})
    return c, counts
