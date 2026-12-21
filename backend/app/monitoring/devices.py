"""Network device (switch / firewall) numbers from Zabbix item.get rows — pure: no DB, no network.

Items are read by key (not by template name): serial / model / firmware, PSU / fan / temperature sensor state, cluster state and
port status / speed / type. Levels come from the TEXT of the value (valuemap), compared as exact tokens (never "contains")."""
import datetime as dt
import re
from typing import Any, Dict, List, Optional

from ..shared.identity import norm_fqdn, norm_serial, short_name, usable_serial
from ..shared.levels import worst

STALE_HOURS = 24        # one staleness rule for every Zabbix number (VM disks / RAM in service.py, network devices here)
from ..shared.text import norm_text

# Key prefixes sent to item.get (search.key_, startSearch, searchByAny) — specific, so traffic counters are never read.
PLAIN_SEARCH = ["system.hw.serialnumber", "system.hw.model", "system.sw.os", "system.descr", "system.objectid", "model",
                "watchguard.system.firmware", "firewallVersion", "applianceModel", "applianceKey", "net.if.status[",
                "net.if.oper.status[", "net.if.speed[", "net.if.type["]
# Only these need the valuemap text (sensor / cluster state words); asking it for every item would bloat the response.
VALUEMAP_SEARCH = ["sensor.psu.status[", "sensor.fan.status[", "sensor.temp.status[", "cluster.status", "cluster.role"]

_OK = {"normal", "ok", "nominal", "up", "available", "clustered", "standalone", "master", "standby", "primary", "secondary",
       "auxiliary", "ready"}
_WARN = {"warning", "belowmin", "abovemax", "rebooting"}
_CRIT = {"critical", "faulty", "notfunctioning", "shutdown", "down", "failed"}
_IGNORE = {"notpresent", "absent", "na", "notapplicable"}
PHYSICAL_TYPES = {"6", "117", "ethernetcsmacd", "gigabitethernet"}   # ifType number or its valuemap name (LAG 161 is not a port)
_PORT_NAME = re.compile(r"^(?:(?:gi|te|twe|tw|fo|hu|fa|eth)\d|port[a-z]*\d*)", re.I)
_VIRTUAL_NAME = re.compile(r"^(?:po\d|port-channel|lag|ipsec|ifb|pport|oct|mvmgmt|lo\d|loopback|vlan|vl\d|tun|null)", re.I)
_SENSOR = re.compile(r"^sensor\.(psu|fan|temp)\.status\[")
_MEMBER = re.compile(r"Switch\s+(\d+)", re.I)
_PORT_KEY = re.compile(r"^net\.if\.(status|oper\.status|speed|type)\[(?:[A-Za-z]+\.)?(\d+)\]$")
_VENDOR_OID = {"9": "Cisco", "3097": "WatchGuard", "2604": "Sophos"}


def is_fresh(measured_at, now) -> bool:
    """A Zabbix reading older than STALE_HOURS is "old": not running (S01 / S03), never coloured by its level, no ledger proposal."""
    return measured_at is not None and now - measured_at <= dt.timedelta(hours=STALE_HOURS)


def level_of(text: Any) -> Optional[str]:
    """ok | warn | crit | None (not a state to show: absent part) | "unknown" (text we do not know)."""
    t = re.sub(r"[\s_\-/]", "", str(text or "").lower())
    if t in _OK:
        return "ok"
    if t in _WARN:
        return "warn"
    if t in _CRIT:
        return "crit"
    return None if t in _IGNORE else "unknown"


def _value_text(item: Dict[str, Any]) -> str:
    raw = str(item.get("lastvalue") if item.get("lastvalue") is not None else "").strip()
    vm = item.get("valuemap")
    for m in (vm.get("mappings") or []) if isinstance(vm, dict) else []:
        if isinstance(m, dict) and str(m.get("type", "0")) == "0" and str(m.get("value")) == raw:
            return str(m.get("newvalue") or raw).strip()
    return raw


def _member(item: Dict[str, Any]) -> Optional[int]:
    m = _MEMBER.search(str(item.get("name") or ""))
    return int(m.group(1)) if m else None


def _vendor(oid: str, descr: str) -> Optional[str]:
    m = re.search(r"enterprises\.(\d+)|\.1\.3\.6\.1\.4\.1\.(\d+)", oid)
    if m and (m.group(1) or m.group(2)) in _VENDOR_OID:
        return _VENDOR_OID[m.group(1) or m.group(2)]
    text = f"{oid} {descr}".lower()
    for needle, name in (("sfos", "Sophos"), ("sophos", "Sophos"), ("watchguard", "WatchGuard"), ("cisco", "Cisco")):
        if needle in text:
            return name
    return None


def _speed_label(bps: float) -> Optional[str]:
    if bps <= 0:
        return None
    return f"{bps / 1e9:g}G" if bps >= 1e9 else f"{bps / 1e6:g}M"


def _component_name(name: str) -> str:
    return re.sub(r"^Switch\s+\d+\s*[-:]\s*", "", name.split(",")[0]).strip()[:120]


def _ports(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    ports: Dict[str, Dict[str, Any]] = {}
    for it in items:
        m = _PORT_KEY.match(str(it.get("key_") or ""))
        if not m:
            continue
        p = ports.setdefault(m.group(2), {})
        what, text = m.group(1), _value_text(it)
        if what == "speed":
            try:
                p["bps"] = float(text)
            except ValueError:
                pass
        elif what == "type":
            p["type"] = text.lower()
        else:
            p["status"] = text.lower()
            name = re.match(r"^(?:Interface\s+)?([^\s(:]+)", str(it.get("name") or ""))
            p["name"] = name.group(1) if name else ""
    total = up = 0
    by_speed: Dict[str, int] = {}
    for p in ports.values():
        name = p.get("name", "")
        physical = p["type"] in PHYSICAL_TYPES if "type" in p else bool(_PORT_NAME.match(name))
        if "status" not in p or not physical or "." in name or _VIRTUAL_NAME.match(name):
            continue
        total += 1
        if p["status"] in ("up", "1"):               # ifOperStatus 1 = up (raw number when the valuemap was not asked)
            up += 1
            label = _speed_label(p.get("bps", 0))
            if label:
                by_speed[label] = by_speed.get(label, 0) + 1
    return {"total": total, "up": up, "down": total - up, "bySpeed": by_speed}


def parse_device(raw_items: List[Any]) -> Dict[str, Any]:
    """item.get rows of ONE host → model, vendor, firmware, serials, components, level, ports, unknownN, measuredAt."""
    items = [i for i in raw_items if isinstance(i, dict) and str(i.get("state")) != "1" and str(i.get("lastclock") or "0") not in ("0", "")]
    first: Dict[str, str] = {}
    members: List[Dict[str, Any]] = []
    main_serial = ""
    components: List[Dict[str, Any]] = []
    unknown = 0
    sensors: List[Dict[str, Any]] = []              # sensor / cluster items: their clock is the real "measured" time
    for it in items:
        key, text = str(it.get("key_") or ""), _value_text(it)
        if not text:
            continue
        base = key.split("[")[0]
        sensor = _SENSOR.match(key)
        if key == "system.hw.serialnumber" or base == "applianceKey":
            main_serial = main_serial or text
        elif key.startswith("system.hw.serialnumber[entPhysicalSerialNum."):
            members.append({"serial": text[:128], "member": _member(it)})
        elif base in ("system.hw.model", "model", "applianceModel"):
            first.setdefault("model", text[:255])
        elif base in ("system.sw.os", "watchguard.system.firmware", "firewallVersion"):
            first.setdefault("firmware", text[:255])
        elif base == "system.objectid":
            first.setdefault("oid", text)
        elif base in ("system.descr", "system.description"):
            first.setdefault("descr", text)
        elif sensor or base in ("cluster.status", "cluster.role"):
            sensors.append(it)
            level = level_of(text)
            if level is None:
                continue
            if level == "unknown":
                unknown += 1
                continue
            name = str(it.get("name") or "")
            components.append({"kind": sensor.group(1) if sensor else "cluster", "member": _member(it),
                               "name": _component_name(name) if sensor else name[:120], "level": level, "text": text[:60]})
    serials: Dict[str, Dict[str, Any]] = {}
    for s in members:
        if usable_serial(s["serial"]):
            serials.setdefault(norm_serial(s["serial"]), s)
    if usable_serial(main_serial) and norm_serial(main_serial) not in serials:
        serials[norm_serial(main_serial)] = {"serial": main_serial[:128], "member": None}
    levels = [c["level"] for c in components]
    return {"model": first.get("model"), "vendor": _vendor(first.get("oid", ""), first.get("descr", "")), "firmware": first.get("firmware"),
            "serials": sorted(serials.values(), key=lambda s: (s["member"] is None, s["member"] or 0, s["serial"])),
            "components": components, "level": worst(*levels) if levels else None, "ports": _ports(items), "unknownN": unknown,
            "measuredAt": max((int(float(i["lastclock"])) for i in sensors or items), default=None)}


def is_empty(d: Dict[str, Any]) -> bool:
    """True when no item matched at all (host in a device group without the device template)."""
    return not (d["model"] or d["firmware"] or d["serials"] or d["components"] or d["ports"]["total"])


def match(assets: List[Dict[str, Any]], devices: List[Dict[str, Any]]) -> Dict[Any, List[Dict[str, Any]]]:
    """Ledger row id → the Zabbix devices that describe it: [{source, hostid, member, matchedBy}] sorted by (source, hostid, member).
    Order: (1) serial — a device serial equal to the ledger serial (usable_serial of serial_key or serial); a stack matches one
    ledger row per member. (2) name — only for a device with no serial match at all: short_name of its host / name equals
    short_name(device_id) of a `network` ledger row that has no serial match, and BOTH sides are unique (that ledger row names
    exactly one device and that device names exactly one ledger row); member is None. Removed ledger rows never match."""
    live = [a for a in assets if not a.get("removed")]
    by_serial: Dict[str, List[Dict[str, Any]]] = {}
    for a in live:
        sk = usable_serial(a.get("serial_key") or a.get("serial"))
        if sk:
            by_serial.setdefault(sk, []).append(a)
    out: Dict[Any, List[Dict[str, Any]]] = {}
    bare: List[Dict[str, Any]] = []
    for d in devices:
        hit = False
        for s in d.get("serials") or []:
            for a in by_serial.get(usable_serial(s["serial"]), []):
                out.setdefault(a["id"], []).append({"source": d["source"], "hostid": d["hostid"], "member": s.get("member"), "matchedBy": "serial"})
                hit = True
        if not hit:
            bare.append(d)
    serial_hit = set(out)
    by_name: Dict[str, List[Any]] = {}
    for a in live:
        n = short_name(a.get("device_id"))
        if a.get("category") == "network" and n and a["id"] not in serial_hit and not a.get("parent_id"):   # a component never names the device
            by_name.setdefault(n, []).append(a["id"])
    pairs: Dict[Any, List[Dict[str, Any]]] = {}
    for d in bare:
        ids = {i for n in {short_name(norm_fqdn(d.get(k))) for k in ("host", "name")} - {""} for i in by_name.get(n, [])}
        if len(ids) == 1:
            pairs.setdefault(next(iter(ids)), []).append(d)
    for aid, ds in pairs.items():
        if len(ds) == 1:
            out[aid] = [{"source": ds[0]["source"], "hostid": ds[0]["hostid"], "member": None, "matchedBy": "name"}]
    for v in out.values():
        v.sort(key=lambda m: (m["source"], m["hostid"], m["member"] is None, m["member"] or 0))
    return out


FIELD_LABELS = {"serial": "Số serial", "model": "Model", "brand": "Hãng"}


def proposals(asset: Dict[str, Any], matches: List[Dict[str, Any]], devices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ledger fields the measured numbers would change: [{field serial|model|brand, label, old, new}]. Only when exactly ONE Zabbix device
    describes the ledger row (`asset` = {serial, model, brand}; `matches` = attrs.zabbix; `devices` = [{source, hostid, vendor, model, serials}]).
    serial: when matched by name or the ledger serial is empty — the matched member's serial, else the only serial the device has;
    model: measured model differs from the ledger (ignoring case / spaces / punctuation); brand: only to fill an empty ledger brand."""
    keys = {(m["source"], m["hostid"]) for m in matches}
    found = [d for d in devices if (d["source"], d["hostid"]) in keys]
    if len(keys) != 1 or len(found) != 1:
        return []
    d, m = found[0], matches[0]
    old = {f: str(asset.get(f) or "").strip() for f in FIELD_LABELS}
    serials = d.get("serials") or []
    mem = m.get("member")
    pick = serials if mem is None else [s for s in serials if s.get("member") == mem]
    new = {"serial": pick[0]["serial"] if len(pick) == 1 and (m.get("matchedBy") == "name" or not old["serial"]) else "",
           # a stack has one model item (the master's): never propose it to the row of one member
           "model": "" if mem is not None and len(serials) > 1 else str(d.get("model") or "").strip(), "brand": str(d.get("vendor") or "").strip() if not old["brand"] else ""}
    out = []
    for f, v in new.items():
        same = norm_serial(v) == norm_serial(old[f]) if f == "serial" else norm_text(v).replace(" ", "") == norm_text(old[f]).replace(" ", "")
        if v and not same:
            out.append({"field": f, "label": FIELD_LABELS[f], "old": old[f], "new": v})
    return out
