"""NICs / IPs of the hypervisor inventory → net_iface (replaced per source, in the transaction of the sync)."""
import datetime as dt
import json
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..shared.identity import ip_for_identity, norm_mac
from .models import NetIface, VnetPortgroup, VnetSwitch

NEIGHBOR_KEEP = dt.timedelta(hours=24)        # a neighbour not told again since is not shown: the cable may have moved
CARD_COLUMNS = ("portgroup", "vswitch", "vlan", "vlan_id", "vlan_type", "connected")      # of net_iface, from vcenter/network.py
_ROLE = {"management": "mgmt", "vmotion": "vmotion", "vsan": "vsan"}
SERVICES = {**_ROLE, "vSphereProvisioning": "prov", "faultToleranceLogging": "ft"}      # vmkernel services whose MTU is compared (X14)


def _vm_ref(v: Dict[str, Any]) -> str:
    return str(v.get("instanceUuid") or v["vm"])[:255]


def from_inventory(host_rows: Iterable[Dict[str, Any]], vm_rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rows of net_iface from host "vnics" / VM "nics" (vcenter/client, hypervisors, demo). A VM without "nics"
    (platform that does not report them) still gives its primary ipAddress."""
    out: List[Dict[str, Any]] = []
    for h in host_rows:
        for n in h.get("vnics") or []:
            role = next((_ROLE[r] for r in n.get("roles") or [] if r in _ROLE), "other")
            out.append({"owner_kind": "host", "owner_ref": h["host"], "owner_name": h["host"], "role": role,
                        "nic": n.get("nic"), "ip": ip_for_identity(n.get("ip")), "mac": norm_mac(n.get("mac")), **_card(n), "mtu": n.get("mtu"),
                        "services": ",".join(SERVICES[r] for r in n.get("roles") or [] if r in SERVICES) or None})
    for v in vm_rows:
        ref = _vm_ref(v)
        nics = v.get("nics")
        if nics is None:
            nics = [{"nic": None, "mac": None, "ips": [v.get("ipAddress")]}]
        for n in nics:
            ips = [i for i in (ip_for_identity(x) for x in n.get("ips") or []) if i] or [None]
            for ip in ips:
                if ip or n.get("mac"):
                    out.append({"owner_kind": "vm", "owner_ref": ref, "owner_name": v["vm"], "role": "guest",
                                "nic": n.get("nic"), "ip": ip, "mac": norm_mac(n.get("mac")), **_card(n)})
    return out


def _card(n: Dict[str, Any]) -> Dict[str, Any]:
    return {**{c: n.get(c) for c in CARD_COLUMNS}, "vlan_id": n.get("vlanId"), "vlan_type": n.get("vlanType")}


def keep_cards(db: Session, vcenter_key: str, rows: List[Dict[str, Any]], vm_rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The virtual network of this round could not be read: the cards keep their previous port group, those without an IP stay
    listed while their VM is still in the inventory."""
    old = {}
    for n in db.query(NetIface).filter(NetIface.source_kind == "vcenter", NetIface.source_key == vcenter_key, NetIface.mac.isnot(None),
                                       or_(NetIface.portgroup.isnot(None), NetIface.connected.isnot(None))):
        old[(n.owner_kind, n.owner_ref, n.mac)] = n
    key = lambda r: (r["owner_kind"], str(r["owner_ref"])[:255], r["mac"])      # noqa: E731
    out = [{**r, **{c: getattr(old[key(r)], c) for c in CARD_COLUMNS}} if key(r) in old else r for r in rows]
    have, there = {key(r) for r in rows}, {_vm_ref(v) for v in vm_rows}
    return out + [{c: getattr(n, c) for c in ("owner_kind", "owner_ref", "owner_name", "role", "nic", "ip", "mac", *CARD_COLUMNS)}
                  for k, n in old.items() if n.ip is None and k not in have and k[0] == "vm" and k[1] in there]


def store_network(db: Session, vcenter_key: str, data: Dict[str, Any], now: dt.datetime) -> None:
    """Replace the virtual switches and port groups of one vCenter ({} = a platform without them). A host that did not answer this round
    keeps its rows, with their own captured_at, for a day. Caller commits."""
    told = ("neighbor", "neighborPort", "proto", "toldAt")
    since = (now - NEIGHBOR_KEEP).isoformat()
    stored = db.query(VnetSwitch).filter(VnetSwitch.vcenter_key == vcenter_key).all()
    old = {(s.host, u["device"]): u for s in stored for u in json.loads(s.uplinks)}
    absent = {s.host for s in stored if s.captured_at >= now - NEIGHBOR_KEEP} - {s["host"][:255] for s in data["switches"]} if data else set()
    before = {k: {t: u.get(t) for t in told} for k, u in old.items() if (u.get("toldAt") or "") >= since}
    for s in data.get("switches") or []:
        s["uplinks"] = [{**u, "toldAt": now.isoformat()} if s["hinted"] else       # else CDP / LLDP not read for this host this round
                        {**u, **(before.get((s["host"], u["device"]), {}) if u["mbps"] else {})} for u in s["uplinks"]]
        for u in s["uplinks"]:                     # a link seen up, then down: since when (X13). Never seen up: no downAt
            was = old.get((s["host"], u["device"]))
            down = was and not u["mbps"] and (now.isoformat() if was["mbps"] else was.get("downAt"))
            if down:
                u["downAt"] = down
    for m in (VnetSwitch, VnetPortgroup):
        db.query(m).filter(m.vcenter_key == vcenter_key, m.host.notin_(absent)).delete(synchronize_session=False)
    common = {"vcenter_key": vcenter_key, "captured_at": now}
    db.bulk_insert_mappings(VnetSwitch, [{**common, "host": s["host"][:255], "kind": s["kind"], "name": s["name"][:255], "mtu": s["mtu"],
                                          "version": (s["version"] or "")[:32] or None, "uplinks": json.dumps(s["uplinks"], ensure_ascii=False)}
                                         for s in data.get("switches") or []], render_nulls=True)
    db.bulk_insert_mappings(VnetPortgroup, [{**common, "kind": p["kind"], "host": p["host"][:255], "name": p["name"][:255],
                                             "vswitch": (p["switch"] or "")[:255] or None, "vlan_type": p["vlanType"], "vlan_id": p["vlanId"],
                                             "vlan": p["vlan"] or None, "promiscuous": p["promiscuous"], "mac_changes": p["macChanges"], "forged": p["forged"],
                                             "teaming": json.dumps({"active": p["active"], "standby": p["standby"]}, ensure_ascii=False)}
                                            for p in data.get("portgroups") or []], render_nulls=True)


def store(db: Session, source_kind: str, source_key: str, rows: Optional[List[Dict[str, Any]]], now: dt.datetime) -> int:
    """Replace the rows of one source; None keeps the previous ones (source not read). Caller commits."""
    if rows is None:
        return 0
    db.query(NetIface).filter(NetIface.source_kind == source_kind, NetIface.source_key == source_key).delete(
        synchronize_session=False)
    db.bulk_insert_mappings(NetIface, [{**r, "ip": r.get("ip"), "mac": r.get("mac"), **{c: r.get(c) for c in (*CARD_COLUMNS, "mtu", "services")}, "owner_ref": str(r["owner_ref"])[:255],
                                        "owner_name": (r.get("owner_name") or "")[:255] or None,
                                        "nic": (r.get("nic") or "")[:64] or None,
                                        "source_kind": source_kind, "source_key": source_key, "captured_at": now}
                                       for r in rows], render_nulls=True)   # None kept → one executemany batch
    return len(rows)
