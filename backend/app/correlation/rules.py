"""Reconciliation rules (docs/design/ico-correlation.md §7, impl §5.4). Each rule is a pure function of the loaded
Ctx (correlation/index.py + engine.prepare) and the settings: it returns the findings it sees, or None when it cannot
judge this round (a source it needs is not ok) — the engine then keeps its open findings untouched (D6).

Levels: crit = VƯỢT NGƯỠNG, bad = CẢNH BÁO, warn = THEO DÕI, info = thông tin (never in the inbox).
"""
import datetime as dt
import json
import ipaddress
import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from ..cmdb.models import vc_key
from ..config import noise_networks
from ..endpoint import HEALTH_TEXT
from ..storage import paths
from .index import CHANGE_DAYS, PROVISION_DAYS, vm_ci_of
from ..hardware.warranty import CASES as _CASES
from ..itsm import fulfil
from ..shared.codes import fnv_code
from ..timeutil import parse_iso_utc, to_vn_str
from ..shared.identity import is_noise_ip, norm_mac, short_name, usable_serial

logger = logging.getLogger(__name__)

RUNNING = ("host", "ome_device", "storage_controller", "zbx_device")        # serial rows proving a device is running
RUN_FAMILIES = {"server": ("virtualization", "hardware"), "storage": ("storage",)}   # source families that can see a ledger group running (S02, Liên thông)
TOOLS_OK = ("guestToolsRunning",)
WARRANTY_RULE = {"no_opex": "S10", "opex_before_dell": "S11", "dell_expired_opex_active": "S12", "expired_critical": "S13"}


@dataclass
class Finding:
    rule: str
    subject_kind: str
    subject: str
    level: str
    title: str
    detail: List[Dict[str, Any]] = field(default_factory=list)
    ci_id: Optional[int] = None
    code: str = ""

    def __post_init__(self):
        self.code = self.code or fnv_code(self.rule, self.rule, self.subject_kind, self.subject)
        self.detail = self.detail[:10]


@dataclass
class Rule:
    rid: str
    label: str
    level: str
    needs: Tuple[str, ...]
    fn: Callable
    params: Dict[str, int] = field(default_factory=dict)       # thresholds editable in Cài đặt → Cảnh báo
    role: Optional[str] = None                                 # "spend": Opex data (Chi phí editor may ignore)
    group: str = "serial"
    on: bool = True                                            # default when nothing was saved


RULES: Dict[str, Rule] = {}


def rule(rid, label, level, needs=(), params=None, role=None, group="serial", on=True):
    def deco(fn):
        RULES[rid] = Rule(rid, label, level, tuple(needs), fn, dict(params or {}), role, group, on)
        return fn
    return deco


def ev(source: str, field_: str, value: Any) -> Dict[str, Any]:
    return {"source": source, "field": field_, "value": value}


SOURCE_NAMES = {"virtualization": "Ảo hoá", "hardware": "Dell OME", "storage": "Storage", "asset": "Sổ thiết bị DC",
                "finance": "Opex", "ipam": "IPAM", "backup": "NetBackup", "endpoint": "Sophos", "itsm": "ServiceDesk", "monitoring": "Zabbix"}
REF_NAMES = {"host": "vCenter", "ome_device": "Dell OME", "dc_asset": "sổ thiết bị DC", "zbx_device": "Zabbix"}
_MODEL_NOISE = re.compile(r"\b(dell|inc|emc|poweredge|hpe|hp|proliant|lenovo|thinksystem|cisco|ucs|nutanix|server)\b")


def norm_model(m: Any) -> str:
    """Model compared across sources: vendor / product-line words and separators dropped ("PowerEdge R750" → "r750")."""
    return re.sub(r"[^a-z0-9]", "", _MODEL_NOISE.sub(" ", str(m or "").lower()))


# ---------------------------------------------------------------- helpers on the Ctx
def by_serial(c) -> Dict[str, List[Dict[str, Any]]]:
    if "by_serial" not in c.memo:
        out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in c.serials:
            out[r["serial_key"]].append(r)
        c.memo["by_serial"] = out
    return c.memo["by_serial"]


def tag_of(c) -> Dict[int, str]:
    """physical_server / storage_array CI → its serial (inverse of c.serial_ci)."""
    if "tag_of" not in c.memo:
        c.memo["tag_of"] = {v: k for k, v in c.serial_ci.items()}
    return c.memo["tag_of"]


def _days(p: Dict[str, int], default: int) -> dt.timedelta:
    return dt.timedelta(days=int(p.get("days", default)))


def _ci_name(c, cid: Optional[int]) -> str:
    ci = c.cis.get(cid) if cid else None
    return ci["name"] if ci else "—"


# ---------------------------------------------------------------- S: by serial
@rule("S01", "Thiết bị đang chạy chưa có trong sổ thiết bị DC", "warn", ("asset",))
def s01(c, p):
    if not c.dc:
        return None                                     # no asset sheet imported: nothing to compare with
    out = []
    for sk, rows in by_serial(c).items():
        run = [r for r in rows if r["ref_type"] in RUNNING and r["attrs"].get("matchedBy") != "name"]   # named in the ledger: S16 reports a serial gap
        if run and not any(r["ref_type"] == "dc_asset" for r in rows):
            r0 = run[0]
            out.append(Finding("S01", "serial", sk, "warn", f"{r0['label'] or sk} ({sk}) đang chạy nhưng chưa có trong sổ thiết bị DC",
                               [ev(SOURCE_NAMES[r["family"]], "thấy", r["label"]) for r in run], c.serial_ci.get(sk)))
    return out


@rule("S02", "Tài sản không còn thấy chạy", "warn", ("asset",), {"days": 30})
def s02(c, p):
    limit = c.now - _days(p, 30)
    running_now = {r["serial_key"] for r in c.serials if r["ref_type"] in RUNNING}
    out = []
    for r in c.serials:
        fams = RUN_FAMILIES.get(r["attrs"].get("category"))
        if r["ref_type"] != "dc_asset" or r["attrs"].get("removed") or not fams:
            continue
        if not c.families_ok(fams) or r["serial_key"] in running_now:
            continue
        first = c.db_first.get((r["serial_key"], r["ref_type"], r["ref_id"]), c.now)
        last_run = c.db_running_last.get(r["serial_key"])
        if first <= limit and (last_run is None or last_run <= limit):
            seen = last_run.date().isoformat() if last_run else "chưa từng"
            out.append(Finding("S02", "serial", r["serial_key"], "warn",
                               f"{r['label'] or r['serial_key']} ({r['serial_key']}) có trong sổ nhưng không nguồn nào thấy chạy quá {p.get('days', 30)} ngày",
                               [ev("Sổ thiết bị DC", "dòng", r["ref_id"]), ev("Nguồn", "thấy lần cuối", seen)], r["ci_id"]))
    return out


@rule("S03", "Đã thanh lý / luân chuyển nhưng vẫn chạy", "crit", ("asset",))
def s03(c, p):
    out = []
    for sk, rows in by_serial(c).items():
        removed = [r for r in rows if r["ref_type"] == "dc_asset" and r["attrs"].get("removed")]
        run = [r for r in rows if r["ref_type"] in RUNNING]
        if removed and run and not any(r["ref_type"] == "dc_asset" and not r["attrs"].get("removed") for r in rows):
            out.append(Finding("S03", "serial", sk, "crit", f"{sk}: sổ ghi đã thanh lý / luân chuyển nhưng vẫn đang chạy ({run[0]['label']})",
                               [ev("Sổ thiết bị DC", "trạng thái", "đã loại khỏi sổ")] +
                               [ev(SOURCE_NAMES[r["family"]], "thấy", r["label"]) for r in run], c.serial_ci.get(sk)))
    return out


@rule("S04", "Lệch model giữa các nguồn", "warn")
def s04(c, p):
    out = []
    for sk, rows in by_serial(c).items():
        models = {}
        for r in rows:
            if r["ref_type"] in ("host", "ome_device", "dc_asset") and norm_model(r["model"]):
                models.setdefault(norm_model(r["model"]), r)
        if len(models) > 1:
            vals = list(models.values())
            out.append(Finding("S04", "serial", sk, "warn",
                               f"{sk}: model lệch giữa nguồn — " + " / ".join(f"{SOURCE_NAMES[r['family']]} {r['model']}" for r in vals),
                               [ev(SOURCE_NAMES[r["family"]], "model", r["model"]) for r in vals], c.serial_ci.get(sk)))
    return out


@rule("S05", "Một serial cho nhiều thiết bị", "bad")
def s05(c, p):
    out = []
    for sk, rows in by_serial(c).items():
        for typ in ("host", "ome_device", "dc_asset"):
            refs = sorted({r["ref_id"] for r in rows if r["ref_type"] == typ})
            if len(refs) > 1:
                out.append(Finding("S05", "serial", sk, "bad", f"{sk} gắn với {len(refs)} thiết bị khác nhau ({REF_NAMES[typ]})",
                                   [ev(REF_NAMES[typ], "bản ghi", x) for x in refs], c.serial_ci.get(sk)))
                break
    return out


@rule("S06", "Opex trả bảo hành cho máy không tồn tại", "bad", ("finance",), role="spend")
def s06(c, p):
    if not c.families_ok(("virtualization", "hardware", "storage")):
        return None                                     # a device source down: the machine may exist after all
    today = c.now.date().isoformat()
    out = []
    for sk, rows in by_serial(c).items():
        paid = [r for r in rows if r["ref_type"] == "opex_asset" and r["attrs"].get("group") == "hw_warranty"
                and (r["attrs"].get("end") or "9999") >= today]
        if paid and not any(r["family"] in ("virtualization", "hardware", "storage", "asset") for r in rows):
            out.append(Finding("S06", "serial", sk, "bad",
                               f"Opex {', '.join(sorted({r['label'] for r in paid}))} trả bảo hành cho {sk} — không nguồn nào thấy máy này",
                               [ev("Opex", "hạng mục", r["label"]) for r in paid]))
    return out


@rule("S07", "Opex ghi sai host", "warn", ("finance", "virtualization"), role="spend")
def s07(c, p):
    out = []
    for sk, rows in by_serial(c).items():
        hosts = {short_name(r["label"]) for r in rows if r["ref_type"] == "host"}
        if not hosts:
            continue
        for r in rows:
            hn = r["attrs"].get("hostName") if r["ref_type"] == "opex_asset" else None
            if hn and short_name(hn) not in hosts:
                out.append(Finding("S07", "serial", f"{sk}|{r['label']}", "warn",
                                   f"Opex {r['label']} ghi host {hn} cho {sk}, vCenter thấy {', '.join(sorted(hosts))}",
                                   [ev("Opex", "host", hn), ev("Ảo hoá", "host", ", ".join(sorted(hosts)))], c.serial_ci.get(sk)))
    return out


@rule("S08", "Nguồn không báo serial / serial rác", "warn")
def s08(c, p):
    return [Finding("S08", "ci" if j.get("ci_id") else "serial", f"{j['sourceKey']}:{j['ref']}", "warn",
                    f"{j['label'] or j['ref']}: {SOURCE_NAMES[j['source']]} không báo serial hợp lệ ({j['value'] or 'trống'})",
                    [ev(SOURCE_NAMES[j["source"]], "serial", j["value"] or "")], j.get("ci_id"))
            for j in c.junk if c.source_ok(j["source"], j["sourceKey"])]


@rule("S09", "Ngày đưa vào dùng lệch ngày giao hàng", "info", ("hardware",), {"days": 90})
def s09(c, p):
    lim = int(p.get("days", 90))
    out = []
    for sk, rows in by_serial(c).items():
        ship = next((r["attrs"].get("shipDate") for r in rows if r["ref_type"] == "ome_device" and r["attrs"].get("shipDate")), None)
        for r in rows:
            acq = r["attrs"].get("acquiredOn") if r["ref_type"] == "dc_asset" else None
            if ship and acq:
                gap = abs((dt.date.fromisoformat(acq) - dt.date.fromisoformat(ship)).days)
                if gap > lim:
                    out.append(Finding("S09", "serial", sk, "info", f"{sk}: sổ ghi đưa vào dùng {acq}, Dell giao hàng {ship} (lệch {gap} ngày)",
                                       [ev("Sổ thiết bị DC", "ngày đưa vào dùng", acq), ev("Dell OME", "ngày giao hàng", ship)],
                                       c.serial_ci.get(sk)))
    return out


def _warranty(rid):
    def fn(c, p):
        return [Finding(rid, "serial", f["serviceTag"], f["level"], f"{f['serviceTag']} ({f['name'] or '—'}): {f['caseLabel']}",
                        [ev("Dell OME", "hết bảo hành", f["dellEnd"])] +
                        ([ev("Opex", f["opex"]["code"], f["opex"]["end"])] if f.get("opex") else []), f.get("ciId"), code=f["code"])
                for f in c.warranty if WARRANTY_RULE[f["case"]] == rid]
    return fn


for _case, _rid in WARRANTY_RULE.items():
    rule(_rid, _CASES[_case][1], _CASES[_case][2], ("hardware", "finance"), role="spend")(_warranty(_rid))


@rule("S14", "Ổ dự báo hỏng còn bảo hành Dell — mở case RMA", "crit", ("hardware",))
def s14(c, p):
    today = c.now.date()
    out = []
    for r in c.serials:
        if r["ref_type"] != "ome_disk" or not r["attrs"].get("predictive"):
            continue
        tag = tag_of(c).get(r["ci_id"]) if r["ci_id"] else None
        end = c.dell.get(tag, {}).get("end") if tag else None
        if end and end >= today:
            out.append(Finding("S14", "serial", r["serial_key"], "crit",
                               f"{tag}: {r['label']} (SN {r['serial_key']}) dự báo hỏng — còn bảo hành Dell đến {end.strftime('%d/%m/%Y')}, mở case RMA",
                               [ev("Dell OME", "service tag", tag), ev("Dell OME", "SN ổ", r["serial_key"]),
                                ev("Dell OME", "bảo hành đến", end.isoformat())], r["ci_id"]))
    return out


@rule("S15", "Linh kiện chuyển máy", "info", ("hardware",), {"days": 7})
def s15(c, p):
    since = c.now - _days(p, 7)
    out = []
    for sk, rows in c.db_components.items():
        cis = {r[0] for r in rows if r[0]}
        if len(cis) > 1 and max(r[1] for r in rows) >= since:
            names = ", ".join(sorted(_ci_name(c, x) for x in cis))
            out.append(Finding("S15", "serial", sk, "info", f"Linh kiện SN {sk} xuất hiện ở {len(cis)} máy: {names}",
                               [ev("Dell OME", "máy", _ci_name(c, x)) for x in sorted(cis)]))
    return out


@rule("S16", "Serial thiết bị khác sổ", "warn", ("asset",))
def s16(c, p):
    """Ledger row matched to a Zabbix device by name only, ledger has a serial, and none of the serials Zabbix reads equals it."""
    measured: Dict[Tuple[str, str], set] = defaultdict(set)
    for r in c.serials:
        if r["ref_type"] == "zbx_device":
            measured[(r["source_key"], r["attrs"]["hostid"])].add(r["serial_key"])
    out = []
    for a in c.dc:
        cid = c.ci_by.get(("dc_asset", a.asset_key))
        sk = c.canon(a.serial_key or a.serial)
        if a.removed or not sk or cid is None:
            continue
        named = [z for z in c.cis[cid]["attrs"].get("zabbix") or [] if z.get("matchedBy") == "name"]
        got = sorted(set().union(*(measured[(z["source"], z["hostid"])] for z in named))) if named else []
        if got and sk not in got:
            out.append(Finding("S16", "ci", str(cid), "warn", f"{a.device_id or sk}: sổ ghi {sk}, Zabbix đo {', '.join(got)}",
                               [ev("Sổ thiết bị DC", "serial", sk), ev("Zabbix", "serial", ", ".join(got))], cid))
    return out


# ---------------------------------------------------------------- I: by IP
CONFLICT_ROLES = ("guest", "mgmt", "vmotion", "vsan", "other", "data")


def _open(c):
    if "open" not in c.memo:
        c.memo["open"] = [b for b in c.bindings if b.ended_at is None]
    return c.memo["open"]


def _bind_evs(bs) -> List[Dict[str, Any]]:
    out = [ev(SOURCE_NAMES.get(b.source, b.source), b.role, b.label) for b in bs]
    for e, b in zip(out, bs):
        if b.source == "virtualization":
            e["vcenterKey"] = b.source_key            # lets the VM's IP be looked up in the right vCenter
    return out


def _by_ip(rows):
    out = defaultdict(list)
    for b in rows:
        out[b.ip].append(b)
    return out


@rule("I01", "Xung đột IP", "bad", ("virtualization",), group="ip")
def i01(c, p):
    out = []
    nets = noise_networks()                      # static noise only (docker bridge, loopback…), read-time
    for ip, rows in _by_ip(b for b in _open(c) if b.role in CONFLICT_ROLES and b.ci_id and not is_noise_ip(b.ip, nets)).items():
        cis = sorted({b.ci_id for b in rows})
        if len(cis) > 1:
            out.append(Finding("I01", "ip", ip, "bad", f"IP {ip} đang ở {len(cis)} máy: " + ", ".join(_ci_name(c, x) for x in cis),
                               _bind_evs(rows), cis[0]))
    return out


@rule("I02", "IP quản lý trùng IP khách", "bad", ("hardware", "virtualization"), group="ip")
def i02(c, p):
    rows = _by_ip(b for b in _open(c) if b.ci_id)
    out = []
    for ip, bs in rows.items():
        mg = [b for b in bs if b.role in ("idrac", "mgmt")]
        gu = [b for b in bs if b.role == "guest"]
        if mg and gu and {b.ci_id for b in mg} != {b.ci_id for b in gu}:
            out.append(Finding("I02", "ip", ip, "bad", f"IP {ip} vừa là IP quản lý ({mg[0].label}) vừa là IP của VM {gu[0].label}",
                               _bind_evs(mg + gu), mg[0].ci_id))
    return out


@rule("I03", "IP vừa đổi chủ", "info", (), {"days": 7}, group="ip")
def i03(c, p):
    since = c.now - _days(p, 7)
    cur = {(b.ip, b.ci_id): b for b in _open(c) if b.ci_id and b.role not in ("declared", "backup")}
    holder = defaultdict(set)
    for ip, ci in cur:
        holder[ip].add(ci)
    out = []
    for b in c.bindings:
        if b.ended_at and b.ended_at >= since and b.ci_id and b.role not in ("declared", "backup") and holder.get(b.ip) \
                and b.ci_id not in holder[b.ip]:
            new = sorted(holder[b.ip])[0]
            out.append(Finding("I03", "ip", f"{b.ip}|{b.ci_id}|{new}", "info",
                               f"IP {b.ip} chuyển từ {_ci_name(c, b.ci_id)} sang {_ci_name(c, new)} ({b.ended_at.strftime('%d/%m/%Y')})",
                               [ev("Lịch sử IP", "trước", _ci_name(c, b.ci_id)), ev("Lịch sử IP", "nay", _ci_name(c, new))], new))
    return out


@rule("I04", "Client backup theo IP đang trỏ máy khác", "warn", ("backup", "virtualization"), {"days": 30}, group="ip")
def i04(c, p):
    since = c.now - _days(p, 30)
    guests_now = defaultdict(set)
    for b in _open(c):
        if b.role == "guest" and b.ci_id:
            guests_now[b.ip].add(b.ci_id)
    before = defaultdict(set)
    for b in c.bindings:
        if b.role == "guest" and b.ci_id and b.ended_at and b.ended_at >= since:
            before[b.ip].add(b.ci_id)
    out = []
    for b in _open(c):
        if b.role != "backup":
            continue
        old = before.get(b.ip, set()) - guests_now.get(b.ip, set())
        if old and guests_now.get(b.ip):
            out.append(Finding("I04", "ip", b.ip, "warn",
                               f"Client backup {b.ip} trước là {', '.join(_ci_name(c, x) for x in old)}, nay IP thuộc {', '.join(_ci_name(c, x) for x in guests_now[b.ip])}",
                               [ev("NetBackup", "client", b.label)], b.ci_id))
    return out


@rule("I05", "VM bật không báo IP", "info", ("virtualization",), group="ip")
def i05(c, p):
    with_ip = {b.ci_id for b in _open(c) if b.role == "guest"}
    out = []
    for v in c.vms:
        if not v.get("isPoweredOn") or v.get("toolsStatus") not in TOOLS_OK:
            continue
        ci = c.uuid_ci.get(str(v.get("instanceUuid") or "").lower())
        if ci and ci not in with_ip:
            out.append(Finding("I05", "ci", str(ci), "info", f"VM {v['vm']} đang bật, VMware Tools chạy nhưng không báo IP nào",
                               [ev("Ảo hoá", "VMware Tools", v.get("toolsStatus"))], ci))
    return out


@rule("I07", "Không ghép được vì mơ hồ", "warn", ("backup",), group="ip")
def i07(c, p):
    links = defaultdict(set)
    for a, b, rel, _conf in c.links:
        if rel == "protected_by":
            links[b].add(a)
    return [Finding("I07", "ci", str(cl), "warn", f"Client backup {_ci_name(c, cl)} khớp {len(vms)} VM — không biết là máy nào",
                    [ev("NetBackup", "VM khớp", _ci_name(c, v)) for v in sorted(vms)], cl)
            for cl, vms in links.items() if len(vms) > 1]


def _networks(c):
    nets = []
    for n in c.ipam_nets:
        try:
            nets.append(ipaddress.ip_network(n.cidr, strict=False))
        except ValueError:
            continue
    return nets


def _in_any(ip, nets) -> bool:
    a = ipaddress.ip_address(ip)
    return any(a.version == n.version and a in n for n in nets)


USED_ROLES = ("guest", "mgmt", "idrac", "data")


@rule("I08", "IP đang dùng chưa khai trong IPAM", "warn", ("ipam",), group="ip")
def i08(c, p):
    if not c.ipam_hosts:
        return None
    nets = _networks(c)
    declared = {b.ip for b in _open(c) if b.role == "declared"}
    out = []
    for ip, bs in _by_ip(b for b in _open(c) if b.role in USED_ROLES and c.source_ok(b.source, b.source_key)).items():
        if ip not in declared and _in_any(ip, nets):
            out.append(Finding("I08", "ip", ip, "warn", f"IP {ip} ({bs[0].label}) đang dùng nhưng chưa khai trong IPAM",
                               _bind_evs(bs), bs[0].ci_id))
    return out


@rule("I09", "IPAM khai nhưng không còn ai dùng", "warn", ("ipam", "virtualization"), {"days": 30}, group="ip")
def i09(c, p):
    if not c.families_ok(("virtualization", "hardware", "storage")):
        return None
    limit = c.now - _days(p, 30)
    last_used: Dict[str, dt.datetime] = {}
    for b in c.bindings:
        if b.role in USED_ROLES:
            last_used[b.ip] = max(last_used.get(b.ip, b.last_seen), b.last_seen if b.ended_at else c.now)
    alive = {h.ip: str(h.alive or "").lower() for h in c.ipam_hosts}
    out = []
    for b in _open(c):
        if b.role != "declared" or b.first_seen > limit or alive.get(b.ip) == "up":
            continue
        lu = last_used.get(b.ip)
        if lu is None or lu <= limit:
            out.append(Finding("I09", "ip", b.ip, "warn", f"IPAM khai {b.ip} ({b.label or '—'}) nhưng không nguồn nào thấy dùng quá {p.get('days', 30)} ngày",
                               [ev("IPAM", "hostname", b.label), ev("Nguồn", "thấy lần cuối", lu.date().isoformat() if lu else "chưa từng")]))
    return out


def _names_of(c, ci_id) -> set:
    ci = c.cis.get(ci_id) or {}
    names = {short_name(ci.get("name"))}
    a = ci.get("attrs") or {}
    for k in ("omeName", "osHostname"):
        if a.get(k):
            names.add(short_name(a[k]))
    names |= c.guest_names.get(ci_id, set())
    return {n for n in names if n}


@rule("I10", "Tên trong IPAM khác tên thực tế", "warn", ("ipam",), group="ip")
def i10(c, p):
    held = _by_ip(b for b in _open(c) if b.role in USED_ROLES and b.ci_id)
    out = []
    for h in c.ipam_hosts:
        sn = short_name(h.hostname)
        bs = held.get(h.ip)
        if not sn or not bs:
            continue
        names = set().union(*(_names_of(c, b.ci_id) for b in bs))
        if names and sn not in names:
            out.append(Finding("I10", "ip", h.ip, "warn", f"IPAM ghi {h.ip} là {h.hostname}, thực tế là {', '.join(sorted(names))}",
                               [ev("IPAM", "hostname", h.hostname)] + _bind_evs(bs),
                               bs[0].ci_id))
    return out


@rule("I11", "Serial / MAC khai trong IPAM sai", "bad", ("ipam",), group="ip")
def i11(c, p):
    held = _by_ip(b for b in _open(c) if b.ci_id)
    macs = defaultdict(set)
    for n in c.nets:
        if n.ip and n.mac:
            macs[n.ip].add(n.mac)
    tags = tag_of(c)
    out = []
    for h in c.ipam_hosts:
        bs = held.get(h.ip) or []
        sk = usable_serial(h.serial)
        real = {tags[b.ci_id] for b in bs if b.role == "idrac" and b.ci_id in tags}
        if sk and real and sk not in real:
            out.append(Finding("I11", "ip", f"{h.ip}|serial", "bad", f"IPAM ghi serial {sk} cho {h.ip}, máy thật là {', '.join(sorted(real))}",
                               [ev("IPAM", "serial", sk), ev("Dell OME", "service tag", ", ".join(sorted(real)))], bs[0].ci_id))
        mac = norm_mac(h.mac)
        if mac and macs.get(h.ip) and mac not in macs[h.ip]:
            out.append(Finding("I11", "ip", f"{h.ip}|mac", "bad", f"IPAM ghi MAC {mac} cho {h.ip}, card mạng thật là {', '.join(sorted(macs[h.ip]))}",
                               [ev("IPAM", "MAC", mac), ev("Ảo hoá", "MAC", ", ".join(sorted(macs[h.ip])))], bs[0].ci_id if bs else None))
    return out


@rule("I12", "IP nằm ngoài mọi network IPAM", "info", ("ipam",), group="ip")
def i12(c, p):
    nets = _networks(c)
    if not nets:
        return None
    return [Finding("I12", "ip", ip, "info", f"IP {ip} ({bs[0].label}) không thuộc network nào khai trong IPAM",
                    _bind_evs(bs), bs[0].ci_id)
            for ip, bs in _by_ip(b for b in _open(c) if b.role in USED_ROLES).items() if not _in_any(ip, nets)]


# ---------------------------------------------------------------- X: along the CI graph
def vms_by_server(c) -> Dict[int, List[int]]:
    """physical_server CI → VM CIs (VM hosted_on host runs_on server)."""
    host_srv = {a: b for a, b, rel, _ in c.links if rel == "runs_on"}
    out = defaultdict(list)
    for a, b, rel, _ in c.links:
        if rel == "hosted_on" and b in host_srv:
            out[host_srv[b]].append(a)
    return out


def _on(c, vm) -> bool:
    return bool((c.cis.get(vm) or {}).get("attrs", {}).get("powerOn"))


@rule("X01", "Máy hỏng chạy hệ thống quan trọng", "crit", ("hardware",), group="chain")
def x01(c, p):
    out = []
    for tag, crit in c.critical.items():
        status = c.hw_status.get(tag)
        if status == "crit" and crit.get("vms"):
            ci = c.serial_ci.get(tag)
            names = ", ".join(f"{s['code']} {s['name']} (mức {s['criticality']})" for s in crit["systems"][:4])
            out.append(Finding("X01", "serial", tag, "crit", f"{tag} báo lỗi phần cứng nghiêm trọng, đang chạy {crit['vms']} VM của {names}",
                               [ev("Dell OME", "trạng thái", "VƯỢT NGƯỠNG")] + [ev("Hệ thống", s["code"], s["name"]) for s in crit["systems"]], ci))
    return out


@rule("X02", "Hệ thống quan trọng dồn một máy", "warn", ("virtualization",), {"pct": 50}, group="chain")
def x02(c, p):
    pct = int(p.get("pct", 50))
    srv_of = {}
    for srv, vms in vms_by_server(c).items():
        for v in vms:
            srv_of[v] = srv
    out = []
    for code, vms in _systems_on(c).items():
        crit = c.systems[vms[0]]["criticality"]
        if crit is None or crit > 2:
            continue
        if len(vms) < 2:
            continue
        cnt = defaultdict(int)
        for v in vms:
            if v in srv_of:
                cnt[srv_of[v]] += 1
        if not cnt:
            continue
        srv, n = max(cnt.items(), key=lambda kv: (kv[1], -kv[0]))
        if n >= 2 and n * 100 >= pct * len(vms):                # one VM on each server is spread out, whatever its share
            s = c.systems[vms[0]]
            out.append(Finding("X02", "ci", f"{code}|{srv}", "warn",
                               f"{code} {s['name']} (mức {s['criticality']}): {n}/{len(vms)} VM đang bật nằm trên máy {_ci_name(c, srv)}",
                               [ev("Hệ thống", "VM trên máy", f"{n}/{len(vms)}")] + _apart_rule(c, [v for v in vms if srv_of.get(v) == srv]), srv))
    return out


def _vm_key(c, vm: int) -> Tuple[str, str]:
    return c.cis[vm]["attrs"].get("vcenterKey") or "", c.cis[vm]["name"]


def _vm_label(c) -> Callable[[Tuple[str, str]], str]:
    ips = {(v.get("vcenterKey") or "", v["vm"]): v.get("ipAddress") for v in c.vms}
    return lambda k: f"{k[1]} ({ips.get(k) or 'không có IP'})"


def _apart_rule(c, vms: List[int]) -> List[Dict[str, Any]]:
    """Evidence only: does a DRS rule keep these VMs of one server apart? Nothing when the rules of their cluster were not read."""
    names, clusters = {_vm_key(c, v) for v in vms}, {(c.cis[v]["attrs"].get("vcenterKey") or "", c.cis[v]["attrs"].get("cluster")) for v in vms}
    read = [x for x in c.clusters if (x["vcenterKey"], x["cluster"]) in clusters and _fresh(c, x)]
    if not read:
        return []
    found = [r for x in read for r in x["facts"]["rules"] if r["kind"] == "apart" and sum((x["vcenterKey"], vm) in names for vm in r["vms"]) > 1]
    text = ", ".join(r["name"] + ("" if r["on"] else " (đang tắt)") for r in found) or "chưa có"
    return [ev("vCenter", "luật tách VM", text)]


@rule("X03", "Máy chủ không thuộc owner nào", "warn", ("virtualization",), group="chain")
def x03(c, p):
    out = []
    for srv, vms in vms_by_server(c).items():
        on = [v for v in vms if _on(c, v)]
        if on and not any(c.systems.get(v, {}).get("hasOwner") for v in on):
            out.append(Finding("X03", "ci", str(srv), "warn", f"Máy {_ci_name(c, srv)} chạy {len(on)} VM, không VM nào thuộc hệ thống có owner",
                               [ev("Ảo hoá", "VM đang bật", len(on))], srv))
    return out


def _systems_on(c) -> Dict[str, List[int]]:
    """System code → its powered-on VM CIs."""
    out: Dict[str, List[int]] = defaultdict(list)
    for vm, s in c.systems.items():
        if _on(c, vm):
            out[s["code"]].append(vm)
    return out


@rule("X04", "Hệ thống dồn trên một datastore", "warn", ("virtualization",), group="chain")
def x04(c, p):
    ds_of = defaultdict(list)                                    # main datastore first (index.load orders the links)
    for a, b, rel, conf in c.links:
        if rel == "stored_on" and conf == "strong":
            ds_of[a].append(b)
    out = []
    for code, vms in _systems_on(c).items():
        if len(vms) < 2:
            continue
        s = c.systems[vms[0]]
        common = [ds for ds in ds_of.get(min(vms), ()) if all(ds in ds_of.get(v, ()) for v in vms)]
        if common:                                               # one finding per system, however many datastores its VMs share
            names = ", ".join(_ci_name(c, ds) for ds in common)
            out.append(Finding("X04", "ci", f"{code}|{common[0]}", "bad" if (s["criticality"] or 9) <= 2 else "warn",
                               f"{code} {s['name']}: cả {len(vms)} VM đang bật có dữ liệu trên datastore {names} — một datastore lỗi là dừng cả hệ thống",
                               [ev("Ảo hoá", "datastore", names), ev("Hệ thống", "VM đang bật", len(vms))], common[0]))
    return out


@rule("X05", "Hệ thống quan trọng chỉ có một VM", "warn", ("virtualization",), group="chain")
def x05(c, p):
    out = []
    for code, vms in _systems_on(c).items():
        s = c.systems[vms[0]]
        if len(vms) == 1 and s["criticality"] is not None and s["criticality"] <= 2:
            out.append(Finding("X05", "ci", code, "warn",
                               f"{code} {s['name']} (mức {s['criticality']}) chỉ có một VM đang bật ({_ci_name(c, vms[0])}) — không có bản dự phòng",
                               [ev("Hệ thống", "VM đang bật", 1)], vms[0]))
    return out


@rule("X06", "VM tạo / xoá không có phiếu ServiceDesk", "warn", ("itsm", "virtualization"), {"days": 30, "grace_days": 14}, group="chain")
def x06(c, p):
    if not c.configured.get("itsm"):
        return []
    if not c.itsm_backfilled:
        return None                                             # requests still being loaded: cannot say "no ticket"
    limit, grace = c.now - min(_days(p, 30), dt.timedelta(days=CHANGE_DAYS)), dt.timedelta(days=int(p.get("grace_days", 14)))
    ips = {(v.get("vcenterKey") or "", v["vm"].lower()): v.get("ipAddress") for v in c.vms}
    present = {k[1] for k in ips}
    latest: Dict[Tuple[int, str], Tuple[dt.datetime, Optional[str], Optional[str]]] = {}
    for ci, kind, at, user, name in c.vm_changes:
        if at < limit or not user or (name or "").startswith("vCLS-"):    # vCLS-* are vSphere-owned; no user = system action
            continue
        links = c.itsm_links.get(ci, [])
        if kind == "vm_created":
            ok = any(k == "new_vm" for k, _, _ in links)
        else:
            ok = any(k == "decommission" and created and created - dt.timedelta(days=1) <= at <= (resolved or c.now) + grace
                     for k, created, resolved in links)
        if not ok and at > latest.get((ci, kind), (at - dt.timedelta(seconds=1),))[0]:
            latest[(ci, kind)] = (at, user, name)
    out = []
    for (ci, kind), (at, user, name) in sorted(latest.items()):
        cur = c.cis.get(ci)
        ip = ips.get((cur["attrs"].get("vcenterKey") or "", (cur["name"] or "").lower())) if cur else None
        gone = (name or "").lower() not in present
        what = "tạo" if kind == "vm_created" else "xoá"
        out.append(Finding("X06", "ci", f"{ci}|{kind}|{at:%Y-%m-%d}", "warn",
                           f"VM {name} ({'đã xoá' if gone else ip or 'không có IP'}) bị {what} ngày {to_vn_str(at, '%d/%m/%Y')} không có phiếu ServiceDesk",
                           [ev("Ảo hoá", "sự kiện", "VM được tạo" if kind == "vm_created" else "VM bị xoá"),
                            ev("Ảo hoá", "thời điểm (UTC)", f"{at:%Y-%m-%d %H:%M}"), ev("Ảo hoá", "người thực hiện", user),
                            ev("ServiceDesk", "phiếu", "không có phiếu ServiceDesk đã ghép với VM")], ci))
    return out


@rule("X07", "Phiếu cấp VM bàn giao lệch / chưa thấy VM", "warn", ("itsm", "virtualization"), {"days": 60}, group="chain")
def x07(c, p):
    if not c.configured.get("itsm"):
        return []
    if not c.itsm_backfilled or c.provision is None:
        return None                                             # requests still being loaded: cannot say "no VM"
    if any(c.configured.get(f) and not c.fam_ok.get(f) for f in ("backup", "monitoring")):
        return None                                             # a source is down: "no backup" / "not monitored" is not proven
    limit = c.now - min(_days(p, 60), dt.timedelta(days=PROVISION_DAYS))
    out = []
    for req in c.provision["requests"]:
        if not req["resolvedAt"] or dt.datetime.fromisoformat(req["resolvedAt"]).replace(tzinfo=None) < limit:
            continue
        for ln in req["lines"]:
            if ln["status"] not in ("diff", "missing"):
                continue
            who = f"{ln['vmName'] or '—'} ({ln['ip'] or ln['requestedIp'] or 'không có IP'})"
            detail = []
            if ln["status"] == "missing":
                title = f"Phiếu SDP {req['reqId']} đã đóng nhưng chưa thấy VM {ln['vmName']} trong vCenter"
            else:
                title = f"VM {who} lệch so với phiếu SDP {req['reqId']}"
                detail += [ev("Ảo hoá", fulfil.POINT_NAMES[k], f"phiếu {fulfil.show(pt['expected'])} → thực tế {fulfil.show(pt['actual'])}")
                           for k, pt in ln["points"].items() if pt["state"] == "diff"]
            out.append(Finding("X07", "ci", f"req:{req['id']}|{ln['lineNo']}", "warn", title, detail, ln["ciId"]))
    return out


DRS_SETTLE = dt.timedelta(minutes=30)          # DRS looks at a cluster every few minutes, and a vMotion may be under way
DRS_KINDS = {"apart": "phải tách host", "together": "phải ở chung một host", "must": "phải chạy trên nhóm host chỉ định", "mustNot": "không được chạy trên nhóm host chỉ định"}
FACTS_STALE = dt.timedelta(hours=24)


def _placement_read(c) -> bool:
    """Every cluster was read lately: findings would otherwise open or close on what nobody looked at."""
    late = [x["cluster"] for x in c.clusters if not _fresh(c, x)]
    if late:
        logger.info("X08 / X11 paused: no recent configuration of clusters %s", ", ".join(late[:10]))
    return bool(c.clusters) and not late


def _fresh(c, x) -> bool:
    return "rules" in x["facts"] and c.now - x["at"] <= FACTS_STALE


@rule("X08", "Luật DRS đang bị vi phạm", "info", ("virtualization",), group="chain")
def x08(c, p):
    if not _placement_read(c):
        return None
    label = _vm_label(c)
    out = []
    for x in c.clusters:
        f, vc = x["facts"], x["vcenterKey"]
        for r in f.get("rules") or []:
            if not r.get("broken") or c.now - parse_iso_utc(r["since"]) < DRS_SETTLE:
                continue
            why = ("nhiều VM bật hơn số host nên không thực thi được" if r.get("crowded") else "DRS của cluster đang tắt nên không ai thực thi" if not f.get("drs")
                   else "DRS không tự chuyển VM ở chế độ này" if f.get("drsBehavior") != "fullyAutomated" else "DRS chưa sửa được")
            out.append(Finding("X08", "ci", f"{vc}|{x['cluster']}|{r['key']}", "info",
                               f"Cluster {x['cluster']}: luật {r['name']} ({DRS_KINDS[r['kind']]}) đang bị vi phạm, {why}",
                               [ev("vCenter", host, ", ".join(label((vc, vm)) for vm in vms)) for host, vms in r["where"].items()],
                               c.ci_by.get(("cluster", vc_key(vc, x["cluster"])))))
    return out


@rule("X11", "VM của hệ thống quan trọng bị tắt HA", "info", ("virtualization",), group="chain")
def x11(c, p):
    if not _placement_read(c):
        return None
    label = _vm_label(c)
    out = []
    for code, vms in _systems_on(c).items():
        s = c.systems[vms[0]]
        off = [v for v in vms if _vm_key(c, v) in c.ha_off]
        if off and s["criticality"] is not None and s["criticality"] <= 2:
            out.append(Finding("X11", "ci", code, "info",
                               f"{code} {s['name']} (mức {s['criticality']}): {len(off)} VM đang bật không được HA bật lại khi host hỏng",
                               [ev("vCenter", "HA restart đang tắt", label(_vm_key(c, v))) for v in off], off[0]))
    return out


# ---------------------------------------------------------------- host → datastore / LUN (VC-5)
WHY_TEXT = {"notMounted": "chưa mount", "unmounted": "đã unmount", "AllPathsDown_Start": "mất mọi đường (APD)",
            "AllPathsDown_Timeout": "mất mọi đường quá thời gian chờ (APD)", "PermanentDeviceLoss": "mảng báo mất thiết bị (PDL)"}


def _esxi_hosts(c) -> Tuple[Dict[Tuple[str, str], Optional[str]], Set[Tuple[str, str]]]:
    """(vCenter, host) → cluster of every VMware host in the inventory, and those that can be judged this round."""
    clusters = {(h.get("vcenterKey") or "", h["host"]): h.get("cluster") for h in c.hosts
                if c.platform.get(h.get("vcenterKey") or "", "vmware") == "vmware"}
    return clusters, {k for k in clusters if c.host_state.get(k) == ("connected", False)}


def _forgotten(have: int, missing: int) -> bool:
    """A datastore / port group kept off more than a third of the hosts is likely meant to be."""
    return have >= 2 and missing * 3 <= have + missing


@rule("X09", "Host không dùng được datastore của cluster", "warn", ("virtualization",), group="chain", on=False)
def x09(c, p):
    clusters, judged = _esxi_hosts(c)
    blind = {d.vcenter_key for d in c.datastores if d.hosts is None}
    c.held.update(("X09", vc_key(*k)) for k in clusters if k not in judged or k[0] in blind)
    out = []
    for d in c.datastores:
        info = json.loads(d.hosts or "{}")
        for host, x in sorted((info.get("off") or {}).items()):
            key, why = (d.vcenter_key, host), x["why"]
            if key not in judged or not paths.confirmed(x.get("since"), d.captured_at):
                continue
            cluster, on = clusters[key], info.get("on") or []
            alive = sum((d.vcenter_key, h) in judged for h in on)      # what vCenter knows of a disconnected host is old
            reason = WHY_TEXT.get(why, "không truy cập được")
            if why not in paths.NOT_MOUNTED and alive:
                level, title = "bad", f"{host} không truy cập được datastore {d.name} ({reason}), {alive} host khác vẫn dùng được"
            elif why in paths.NOT_MOUNTED and cluster and cluster != "UNKNOWN":
                same = lambda h: clusters.get((d.vcenter_key, h)) == cluster  # noqa: E731
                used, missing = sum(map(same, on)), sum(map(same, info["off"]))
                if not _forgotten(used, missing):
                    continue
                level, title = "warn", f"{host} chưa mount datastore {d.name} mà {used} host khác cùng cluster đang dùng"
            else:
                continue
            detail = [ev("Ảo hoá", "cluster", cluster or "—"), ev("Ảo hoá", "lý do", reason), ev("Ảo hoá", "VM trên datastore", d.vm_count),
                      ev("Ảo hoá", "từ", to_vn_str(parse_iso_utc(x["since"])))]
            reading = c.host_paths.get(key)
            for naa in json.loads(d.backing or "{}").get("naa") or []:
                lun = reading and reading["luns"].get(paths.lun_key(naa))
                detail.append(ev("Host", f"LUN {naa}", f"thấy ({lun['up']}/{lun['total']} đường)" if lun else
                                 "không thấy LUN → kiểm zoning, masking" if reading else "chưa đo"))
            out.append(Finding("X09", "ci", f"{vc_key(*key)}|{d.ds_key}", level, title, detail,
                               c.ci_by.get(("hypervisor_host", vc_key(*key)))))
    return out


X10_TITLES = {paths.LOST: "{n} LUN datastore còn tối đa một đường sống", paths.DEGRADED: "{n} LUN mất một phần đường",
              paths.SINGLE: "{n} LUN datastore dùng chung chỉ có một đường",
              paths.UNUSED: "{n} LUN mất hết đường, không có datastore (đã gỡ khỏi mảng mà chưa detach, hoặc là RDM)"}


@rule("X10", "LUN mất đường hoặc còn một đường", "warn", ("virtualization",), group="chain", on=False)
def x10(c, p):
    clusters, judged = _esxi_hosts(c)
    c.held.update(("X10", vc_key(*k)) for k in clusters if k not in judged or k not in c.host_paths)
    used = paths.used_luns(c.datastores)
    out = []
    for key in sorted(judged):
        for kind, rows in paths.problems(key[0], c.host_paths.get(key), used).items():
            title = f"{key[1]}: {X10_TITLES[kind].format(n=len(rows))} ({'nặng nhất ' if len(rows) > 1 else ''}{paths.lun_text(rows[0])})"
            detail = [ev("Host", "số LUN", len(rows))] + [ev("Host", f"LUN {r['lun']}", paths.lun_text(r)) for r in rows[:8]]
            out.append(Finding("X10", "ci", f"{vc_key(*key)}|{kind}", rows[0]["level"], title, detail,
                               c.ci_by.get(("hypervisor_host", vc_key(*key)))))
    return out


# ---------------------------------------------------------------- virtual network of the hosts of a cluster
SERVICE_TEXT = {"mgmt": "Management", "vmotion": "vMotion", "vsan": "vSAN", "prov": "Provisioning", "ft": "Fault Tolerance"}
Key = Tuple[str, str]                   # (vCenter, host)


def _groups(c) -> Tuple[Dict[Key, Any], Dict[Any, List[Key]], Set[Key]]:
    """host → its cluster, cluster → hosts (maintenance included: their configuration still counts), hosts that can be judged.
    A host outside any cluster is a group of its own."""
    clusters, judged = _esxi_hosts(c)
    group = {k: (k[0], "cluster", cl) if cl and cl != "UNKNOWN" else (k[0], "host", k[1]) for k, cl in clusters.items()}
    members = defaultdict(list)
    for k in sorted(group):
        members[group[k]].append(k)
    return group, members, judged


def _vnet(c) -> Dict[str, Any]:
    """Virtual network read in the last day, and the port groups powered-on VMs use in each cluster."""
    if "vnet" in c.memo:
        return c.memo["vnet"]
    group, members, judged = _groups(c)
    switches, std = defaultdict(list), defaultdict(dict)
    for s in c.vnet_switches:
        if c.now - s.captured_at <= FACTS_STALE:
            switches[(s.vcenter_key, s.host)].append(s)
    for g in c.vnet_portgroups:
        if g.kind == "std":
            std[(g.vcenter_key, g.host)][g.name] = g
    dvs = {(g.vcenter_key, g.vswitch, g.name) for g in c.vnet_portgroups if g.kind == "dvs"}
    on = {(v.get("vcenterKey") or "", str(v.get("instanceUuid") or v["vm"])[:255], v["vm"][:255]): v for v in c.vms if v.get("isPoweredOn")}
    used = defaultdict(lambda: defaultdict(dict))       # cluster → ("std", "", port group) | ("dvs", switch, port group) → VM key → its host
    for n in c.nets:
        v = on.get((n.source_key, n.owner_ref, n.owner_name)) if n.owner_kind == "vm" and n.vswitch and n.connected is not False else None
        key = v and (n.source_key, v.get("host"))
        if not v or key not in group:
            continue
        g = std[key].get(n.portgroup)
        what = (("std", "", n.portgroup) if g is not None and g.vswitch == n.vswitch
                else ("dvs", n.vswitch, n.portgroup) if (n.source_key, n.vswitch, n.portgroup) in dvs else None)
        if what:
            used[group[key]][what][(n.source_key, v["vm"])] = key
    c.memo["vnet"] = {"group": group, "members": {g: [k for k in ks if k in switches] for g, ks in members.items()}, "judged": judged & switches.keys(),
                      "switches": switches, "std": std, "used": used}
    return c.memo["vnet"]


def _hold(c, rid: str, hosts, judged: Set[Key]) -> bool:
    """Hosts that cannot be judged keep their findings. True: none can, so the rule shows as paused."""
    c.held.update((rid, vc_key(*k)) for k in hosts if k not in judged)
    return bool(hosts) and not judged


def _some(items: List[str], n: int = 3) -> str:
    return ", ".join(items[:n]) + (f" và {len(items) - n} mục khác" if len(items) > n else "")


def _vms_text(label, vms) -> str:
    return f"{len(vms)} VM đang bật dùng: {_some([label(k) for k in sorted(vms)])}"


def _host_finding(c, rid: str, key: Key, kind: str, level: str, title: str, detail) -> Finding:
    ci = c.ci_by.get(("hypervisor_host", vc_key(*key)))
    return Finding(rid, "ci", f"{vc_key(*key)}|{kind}", level, f"{key[1]}: {title}", detail, ci)


@rule("X12", "Host thiếu port group hoặc khác VLAN", "warn", ("virtualization",), group="chain", on=False)
def x12(c, p):
    net, label = _vnet(c), _vm_label(c)
    if _hold(c, "X12", net["group"], net["judged"]):
        return None
    missing, differs = defaultdict(list), defaultdict(list)       # host → [(port group, evidence)]
    for grp, used in net["used"].items():
        hosts = net["members"][grp]
        for (kind, switch, name), vms in sorted(used.items()):
            has = ({k for k in hosts if name in net["std"][k]} if kind == "std"
                   else {k for k in hosts if any(s.kind == "dvs" and s.name == switch for s in net["switches"][k])})
            if _forgotten(len(has), len(hosts) - len(has)):
                why = "" if kind == "std" else f"host không nối vào {switch}, "
                row = (name, ev("vCenter", f"thiếu port group {name}", why + _vms_text(label, vms)))
                for k in set(hosts) - has:
                    missing[k].append(row)
            if kind == "dvs":
                continue
            vlan = {k: (net["std"][k][name].vlan_type, net["std"][k][name].vlan or "không gắn VLAN") for k in has if net["std"][k][name].vlan_type != "unknown"}
            votes, runs = Counter(vlan.values()), Counter(map(vlan.get, vms.values()))
            if len(votes) < 2:
                continue
            ref = max(sorted(votes), key=lambda v: (votes[v], runs[v]))        # most hosts, then most VMs
            for k, v in vlan.items():
                if v != ref:
                    differs[k].append((f"{name}: {v[1]}, nơi khác {ref[1]}", ev("vCenter", f"VLAN của {name}", f"{v[1]}, nơi khác {ref[1]} · " + _vms_text(label, vms))))
    out = []
    for kind, rows, text in (("missing", missing, "thiếu {n} port group mà VM của cluster đang dùng"), ("vlan", differs, "{n} port group khác VLAN với các host cùng cluster")):
        for k in sorted(rows.keys() & net["judged"]):
            out.append(_host_finding(c, "X12", k, kind, "warn", f"{text.format(n=len(rows[k]))} ({_some([r[0] for r in rows[k]])})",
                                     [ev("vCenter", "cluster", net["group"][k][2])] + [r[1] for r in rows[k][:8]]))
    return out


@rule("X13", "Host còn một uplink cho VM", "warn", ("virtualization",), group="chain", on=False)
def x13(c, p):
    net, label = _vnet(c), _vm_label(c)
    judged = {k for k in net["judged"] if any(s.uplinks != "[]" for s in net["switches"][k])}      # no physical NIC at all: not read
    if _hold(c, "X13", net["group"], judged):
        return None
    rows = defaultdict(list)                              # (host, kind) → [(switch, words, evidence)]
    for k in sorted(judged):
        used = net["used"].get(net["group"][k], {})
        for s in net["switches"][k]:
            nics = {u["device"]: u for u in json.loads(s.uplinks)}
            teams = []                                    # (its physical NICs, its VMs) of every port group in use
            for (kind, switch, name), vms in used.items():
                g = net["std"][k].get(name) if kind == "std" else None
                if s.kind == "std" and g is not None and g.vswitch == s.name:
                    t = json.loads(g.teaming)
                    teams.append(({*t.get("active", ()), *t.get("standby", ())} & nics.keys() or nics.keys(), vms))      # order not told: every NIC
                elif s.kind == kind == "dvs" and switch == s.name:
                    teams.append((nics.keys(), vms))
            thin = [(team, vms) for team, vms in teams if team and sum(nics[d]["mbps"] > 0 for d in team) <= 1]
            if not thin:
                continue
            team, vms = set().union(*(t for t, _ in thin)), set().union(*(v for _, v in thin))
            down = sorted(d for d in team if not nics[d]["mbps"])
            lost = [d for d in down if paths.confirmed(nics[d].get("downAt"), s.captured_at)]
            if any(nics[d].get("downAt") for d in down) and not lost:
                c.held.add(("X13", vc_key(*k)))            # just went down: the next read tells
                continue
            left, size = min((sum(nics[d]["mbps"] > 0 for d in t), -len(t)) for t, _ in thin)      # the worst port group, not the union
            up = [d for d in sorted(team) if nics[d]["mbps"]]
            words = f"{s.name}: {left}/{-size} card có link"
            detail = f"có link: {', '.join(up) or 'không card nào'} · mất link: {', '.join(down) or 'không'} · " + _vms_text(label, vms)
            if lost:
                detail += f" · mất từ {to_vn_str(parse_iso_utc(min(nics[d]['downAt'] for d in lost)))}"
            rows[(k, "lost" if lost else "single")].append((words, ev("vCenter", f"switch {s.name}", detail)))
    return [_host_finding(c, "X13", k, kind, "bad" if kind == "lost" else "warn",
                          ("mất link, VM còn tối đa một uplink" if kind == "lost" else "VM chỉ có một uplink dùng được") + f" ({_some([r[0] for r in found])})",
                          [ev("vCenter", "cluster", net["group"][k][2])] + [r[1] for r in found[:8]]) for (k, kind), found in rows.items()]


@rule("X14", "MTU của vmkernel lệch trong cluster", "warn", ("virtualization",), group="chain", on=False)
def x14(c, p):
    group, members, judged = _groups(c)
    vmks = defaultdict(list)
    for n in c.nets:
        if n.owner_kind == "host" and (n.source_key, n.owner_ref) in group:
            vmks[(n.source_key, n.owner_ref)].append(n)
    judged = {k for k in judged if any(n.mtu for n in vmks.get(k, ())) and all(n.mtu or not n.services for n in vmks[k])}
    if _hold(c, "X14", group, judged):
        return None
    rows = defaultdict(list)                              # host → [(words, evidence)]
    for hosts in members.values():
        by_service = defaultdict(lambda: defaultdict(list))            # service → host → its vmkernels
        for k in hosts:
            for n in vmks.get(k, ()):
                for svc in (n.services or "").split(","):
                    if n.mtu and svc in SERVICE_TEXT:
                        by_service[svc][k].append(n)
        for svc in sorted(by_service):
            votes = Counter(tuple(sorted({n.mtu for n in ns})) for ns in by_service[svc].values())      # a host may have two on purpose
            ref = max(votes, key=lambda m: (votes[m], m[::-1]))        # most hosts, then the larger one
            want = " / ".join(map(str, ref))
            for k, ns in by_service[svc].items():
                for n in sorted((n for n in ns if n.mtu not in ref), key=lambda n: n.nic or ""):
                    rows[k].append((f"{SERVICE_TEXT[svc]} {n.nic} {n.mtu}, nơi khác {want}", ev("vCenter", f"{n.nic} ({SERVICE_TEXT[svc]})", f"MTU {n.mtu}, {votes[ref]} host dùng {want}")))
    return [_host_finding(c, "X14", k, "mtu", "warn", f"MTU vmkernel lệch các host cùng cluster ({_some([r[0] for r in rows[k]])})",
                          [ev("vCenter", "cluster", group[k][2])] + [r[1] for r in rows[k][:8]]) for k in sorted(rows.keys() & judged)]


# One plain sentence per rule, "khi nào báo" (Cài đặt → Quy tắc đối soát); {days}… are the rule's own parameters.
WHEN = {
    "S01": "Serial thấy đang chạy ở nguồn hạ tầng nhưng không có trong sổ thiết bị DC.",
    "S02": "Thiết bị trong sổ không còn nguồn nào thấy chạy quá {days} ngày.",
    "S03": "Sổ ghi đã thanh lý hoặc luân chuyển mà nguồn hạ tầng vẫn thấy máy chạy.",
    "S04": "Cùng một serial nhưng các nguồn ghi model khác nhau.",
    "S05": "Một serial xuất hiện ở hơn một thiết bị trong cùng một nguồn.",
    "S06": "Opex còn trả bảo hành cho serial mà không nguồn nào thấy máy.",
    "S07": "Tên host ghi ở Opex khác tên host vCenter thấy cho cùng serial.",
    "S08": "Nguồn không trả serial, hoặc trả serial rác (trống, mặc định của hãng).",
    "S09": "Ngày đưa vào dùng ở sổ lệch ngày Dell giao hàng quá {days} ngày.",
    "S10": "Máy còn bảo hành Dell nhưng không có khoản Opex bảo hành.",
    "S11": "Khoản Opex bảo hành hết hạn trước bảo hành Dell.",
    "S12": "Bảo hành Dell đã hết mà khoản Opex bảo hành vẫn còn hiệu lực.",
    "S13": "Máy hết bảo hành và đang chạy VM quan trọng mức 1–2.",
    "S14": "Dell OME dự báo ổ đĩa sắp hỏng và máy còn bảo hành Dell.",
    "S15": "Một linh kiện có serial xuất hiện ở máy khác trong {days} ngày gần đây.",
    "S16": "Sổ và Zabbix ghép theo tên nhưng serial đo được khác serial trong sổ.",
    "I01": "Một IP đang gán cho từ hai máy trở lên.",
    "I02": "IP quản lý (iDRAC, host) trùng IP của một VM khác.",
    "I03": "IP chuyển sang máy khác trong {days} ngày gần đây.",
    "I04": "Client backup khai theo IP mà IP đó trong {days} ngày qua đã chuyển sang máy khác.",
    "I05": "VM đang bật, VMware Tools chạy nhưng không báo IP.",
    "I07": "Một client backup khớp nhiều VM nên không ghép được.",
    "I08": "IP đang dùng nằm trong network IPAM nhưng IPAM chưa khai.",
    "I09": "IP khai trong IPAM nhưng không nguồn nào thấy dùng quá {days} ngày.",
    "I10": "Tên máy trong IPAM khác tên thực tế đang giữ IP đó.",
    "I11": "Serial hoặc MAC khai trong IPAM khác với máy đang giữ IP.",
    "I12": "IP đang dùng không thuộc network nào khai trong IPAM.",
    "X01": "Máy chủ báo lỗi phần cứng mức VƯỢT NGƯỠNG đang chạy VM của hệ thống quan trọng.",
    "X02": "Hệ thống mức 1–2 có từ 2 VM và từ {pct} % VM đang bật nằm trên một máy chủ.",
    "X03": "Máy chủ đang chạy VM nhưng không VM nào thuộc hệ thống có owner.",
    "X04": "Hệ thống có từ 2 VM đang bật mà tất cả có dữ liệu trên cùng một datastore.",
    "X05": "Hệ thống mức 1–2 chỉ có một VM đang bật.",
    "X06": "VM được tạo hoặc xoá trong {days} ngày qua (tối đa 90) mà không có phiếu ServiceDesk (cho phiếu xoá chậm {grace_days} ngày).",
    "X07": "Phiếu cấp VM đóng trong {days} ngày qua (tối đa 90) mà VM chưa thấy hoặc cấu hình lệch phiếu.",
    "X09": "Host đang kết nối không dùng được datastore mà host khác dùng được (đọc hai lần cách nhau từ 30 phút); chưa mount chỉ báo khi số host thiếu không quá 1/3 cluster.",
    "X10": "Đường từ host tới LUN bị mất hoặc chỉ còn một, thấy ở hai lần đọc cách nhau từ 30 phút.",
    "X12": "Host thiếu port group mà VM đang bật của cluster dùng (khi không quá 1/3 số host thiếu), hoặc port group cùng tên mang VLAN khác.",
    "X13": "Switch mà VM đang bật của cluster dùng chỉ còn tối đa một uplink có link trên host. Card đang chạy rồi mất link phải thấy ở hai lần đọc cách nhau từ 30 phút.",
    "X14": "Vmkernel cùng dịch vụ (Management, vMotion, vSAN, Provisioning, Fault Tolerance) có MTU khác phần lớn host cùng cluster.",
    "X08": "Luật affinity bắt buộc của DRS bị vi phạm từ 30 phút, không tính lúc cluster có host bảo trì hoặc mất kết nối.",
    "X11": "VM đang bật của hệ thống mức 1–2 nằm trong cluster có HA nhưng HA restart của VM bị tắt.",
    "P01": "VM máy chủ đang chạy không có agent Sophos.",
    "P02": "Sophos báo sức khoẻ của agent là xấu hoặc đáng ngờ.",
    "P03": "Tamper protection của agent đang tắt.",
    "P04": "VM đang bật mà agent không liên lạc quá {days} ngày.",
    "P05": "Endpoint trên Sophos không khớp VM / host nào quá {days} ngày.",
    "P06": "Một agent khớp nhiều VM nên không biết là máy nào.",
    "P07": "IP Sophos ghi cho máy không trùng IP vCenter của VM đã ghép.",
}

GROUP_LABELS = {"serial": "Theo serial", "ip": "Theo IP", "chain": "Theo chuỗi liên kết", "endpoint": "Bảo vệ endpoint"}


# ---------------------------------------------------------------- P: endpoint protection (Sophos, E7)
@rule("P01", "VM chưa có bảo vệ endpoint", "bad", ("endpoint", "virtualization"), {"days": 7}, group="endpoint")
def p01(c, p):
    """Server VMs without a Sophos agent = the `missing` Sophos cells of the compliance matrix (std_agents.compliance, D14)."""
    if not c.configured.get("endpoint"):
        return []
    if c.sophos_missing is None:
        return None                                              # engine.prepare did not load it: do not resolve findings
    by_ci = {c.uuid_ci.get(str(v.get("instanceUuid") or "").lower()): v for v in c.vms}
    out = []
    for ci in sorted(c.sophos_missing):
        v = by_ci.get(ci)
        if v is None:                                            # VM not in the vCenter list (e.g. Proxmox / Nutanix): name, OS, IP from the CI + NICs
            reg = c.cis.get(ci) or {}
            nics = sorted((n for n in c.nets if n.owner_kind == "vm" and n.ip and n.owner_ref == reg.get("key")), key=lambda n: n.role != "guest")
            v = {"vm": reg.get("name"), "guestFullName": (reg.get("attrs") or {}).get("os"), "ipAddress": nics[0].ip if nics else None}
        crit = (c.systems.get(ci) or {}).get("criticality")
        level = "crit" if crit is not None and crit <= 2 else "bad"
        out.append(Finding("P01", "ci", str(ci), level, f"VM {v['vm']} ({v.get('ipAddress') or 'không có IP'}) đang chạy nhưng không có agent Sophos",
                           [ev("Ảo hoá", "HĐH", v.get("guestFullName") or v.get("guestId")),
                            ev("Hệ thống", "mức", crit if crit is not None else "chưa gán")], ci))
    return out




@rule("P02", "Agent Sophos không khoẻ", "bad", ("endpoint",), group="endpoint")
def p02(c, p):
    return [Finding("P02", "ci", e.endpoint_id, "bad" if e.health == "bad" else "warn",
                    f"{e.hostname or e.endpoint_id}: Sophos báo sức khoẻ {'xấu' if e.health == 'bad' else 'đáng ngờ'}"
                    f" (dịch vụ: {HEALTH_TEXT.get(e.health_services, '—')}, mối đe doạ: {HEALTH_TEXT.get(e.health_threats, '—')})",
                    [ev("Sophos", "health", e.health), ev("Sophos", "threats", e.health_threats)], c.endpoint_ci.get(e.endpoint_id))
            for e in c.endpoints if e.health in ("bad", "suspicious")]


@rule("P03", "Tamper protection tắt", "bad", ("endpoint",), group="endpoint")
def p03(c, p):
    return [Finding("P03", "ci", e.endpoint_id, "bad", f"{e.hostname or e.endpoint_id}: tamper protection đang tắt — agent có thể bị gỡ",
                    [ev("Sophos", "tamperProtectionEnabled", "false")], c.endpoint_ci.get(e.endpoint_id))
            for e in c.endpoints if e.tamper_protection is False]


@rule("P04", "Agent Sophos mất liên lạc", "warn", ("endpoint", "virtualization"), {"days": 7}, group="endpoint")
def p04(c, p):
    limit = c.now - _days(p, 7)
    out = []
    for e in c.endpoints:
        ci = c.endpoint_ci.get(e.endpoint_id)
        if ci and _on(c, ci) and e.last_seen_at and e.last_seen_at < limit:
            out.append(Finding("P04", "ci", e.endpoint_id, "warn",
                               f"{e.hostname}: VM đang bật nhưng agent Sophos không liên lạc từ {e.last_seen_at.strftime('%d/%m/%Y')}",
                               [ev("Sophos", "lastSeenAt", e.last_seen_at.isoformat())], ci))
    return out


@rule("P05", "Endpoint không có trong hạ tầng", "warn", ("endpoint", "virtualization"), {"days": 30}, group="endpoint")
def p05(c, p):
    limit = c.now - _days(p, 30)
    out = []
    for e in c.endpoints:
        m = c.ep_match.get(e.endpoint_id)
        if c.endpoint_ci.get(e.endpoint_id) or (m and m.state == "ambiguous") or not e.first_seen or e.first_seen > limit:
            continue                                             # ambiguous → P06
        out.append(Finding("P05", "ci", e.endpoint_id, "warn" if e.type == "server" else "info",
                           f"Sophos có {e.hostname or e.endpoint_id} nhưng không VM / host nào khớp quá {p.get('days', 30)} ngày — máy đã xoá hay ngoài ảo hoá?",
                           [ev("Sophos", "hostname", e.hostname), ev("Sophos", "loại", e.type)]
                           + ([ev("Ghép VM", "lý do", m.reason)] if m and m.reason else [])))
    return out


@rule("P06", "Agent khớp nhiều VM", "warn", ("endpoint", "virtualization"), group="endpoint")
def p06(c, p):
    out = []
    for e in c.endpoints:
        m = c.ep_match.get(e.endpoint_id)
        if not m or m.state != "ambiguous":
            continue
        cands = json.loads(m.candidates or "[]")
        total = re.match(r"(\d+) VM", m.reason or "")                # real count: candidates keep only the top 5
        out.append(Finding("P06", "ci", e.endpoint_id, "warn", f"Agent {e.hostname or e.endpoint_id} khớp {total.group(1) if total else len(cands)} VM — không biết là máy nào",
                           [ev("Ghép VM", x.get("name"), f"{x.get('vcenterKey')} · điểm {x.get('score')}") for x in cands]))
    return out


@rule("P07", "IP Sophos khác IP vCenter", "warn", ("endpoint", "virtualization"), group="endpoint")
def p07(c, p):
    from ..endpoint.match import ip_mismatch
    from ..endpoint.service import is_stale
    ep_ips, vm_ips = defaultdict(list), defaultdict(list)
    for n in c.nets:
        if n.owner_kind == "endpoint":
            ep_ips[n.owner_ref].append(n.ip)
        elif n.owner_kind == "vm":
            vm_ips[vm_ci_of(c, n)].append(n.ip)
    out = []
    for e in c.endpoints:
        m, ci = c.ep_match.get(e.endpoint_id), c.endpoint_ci.get(e.endpoint_id)
        if not m or not ci or m.state == "pinned":
            continue                                             # a manual pin is the admin's decision
        by = [x for x in (m.matched_by or "").split(",") if x]
        a, b = ep_ips.get(e.endpoint_id, []), vm_ips.get(ci, [])
        if ip_mismatch({"stale": is_stale(e.last_seen_at, c.now), "ips": a}, {"ips": b}, by, noise_networks()):
            out.append(Finding("P07", "ci", e.endpoint_id, "warn",
                               f"{e.hostname or e.endpoint_id}: IP Sophos không trùng IP vCenter của VM {_ci_name(c, ci)}",
                               [ev("Sophos", "IP", ", ".join(sorted({i for i in a if i}))), ev("Ảo hoá", "IP", ", ".join(sorted({i for i in b if i})))], ci))
    return out
