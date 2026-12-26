"""What a VmReconfiguredEvent changed, old value → new value (VC-1; pure, tested).

The event's own sentence and its `configChanges` texts carry every parameter of the VM, extraConfig / guestinfo (cloud-init, passwords)
and annotation included, so neither is ever stored: only the fields below, as numbers, and a sentence written here.

Two sources confirm each other. `configSpec` (typed) says which fields the client sent, but tools resend values that did not change;
`configChanges.modified` (free text) says what changed, but a parameter value can imitate a line of it. A field counts when both agree on
the new value. Three states: resource (vCPU, RAM, limit, disk size, device), other (read, none of those), unknown (could not be read)."""
import re
from typing import Any, Dict, List, Tuple

from ..shared.text import vn_1, vn_num

RESOURCE, OTHER, UNKNOWN = "resource", "other", "unknown"
# key → (path in the text, label, unit)
FIELDS = {
    "vcpu": ("config.hardware.numCPU", "vCPU", ""),
    "coresPerSocket": ("config.hardware.numCoresPerSocket", "core mỗi socket", ""),
    "ramMB": ("config.hardware.memoryMB", "RAM", "GB"),
    "cpuLimitMhz": ("config.cpuAllocation.limit", "CPU limit", "MHz"),
    "cpuReservationMhz": ("config.cpuAllocation.reservation", "CPU reservation", "MHz"),
    "memLimitMB": ("config.memoryAllocation.limit", "memory limit", "GB"),
    "memReservationMB": ("config.memoryAllocation.reservation", "memory reservation", "GB"),
    "cpuHotAdd": ("config.cpuHotAddEnabled", "CPU hot-add", ""),
    "memHotAdd": ("config.memoryHotAddEnabled", "memory hot-add", ""),
}
DEVICES = {"disk": "đĩa", "nic": "card mạng", "cdrom": "CD-ROM", "device": "thiết bị khác"}
VERBS = {"add": "thêm", "remove": "bớt", "edit": "sửa"}
MAX_CHANGES = 40
_VALUE = r"(-?\d{1,18}|true|false|<unset>)"
GB_KB = 1024 ** 2


def _value(s: str) -> Any:
    return None if s == "<unset>" else s == "true" if s in ("true", "false") else int(s)


def _pairs(text: str, path: str) -> List[Tuple[Any, Any]]:
    """(old, new) of every line "path: old -> new;" of the text."""
    return [(_value(a), _value(b)) for a, b in re.findall(rf"(?m)^[ \t]*{re.escape(path)}:\s*{_VALUE}\s*->\s*{_VALUE}\s*(?:;|$)", text)]


def _sent(spec: Any) -> Dict[str, Any]:
    """The watched fields the client sent, None left out."""
    cpu, mem = getattr(spec, "cpuAllocation", None), getattr(spec, "memoryAllocation", None)
    out = {"vcpu": getattr(spec, "numCPUs", None), "coresPerSocket": getattr(spec, "numCoresPerSocket", None),
           "ramMB": getattr(spec, "memoryMB", None),
           "cpuLimitMhz": getattr(cpu, "limit", None), "cpuReservationMhz": getattr(cpu, "reservation", None),
           "memLimitMB": getattr(mem, "limit", None), "memReservationMB": getattr(mem, "reservation", None),
           "cpuHotAdd": getattr(spec, "cpuHotAddEnabled", None), "memHotAdd": getattr(spec, "memoryHotAddEnabled", None)}
    return {k: v if isinstance(v, bool) else int(v) for k, v in out.items() if v is not None}


def _devices(spec: Any, text: str) -> Tuple[List[Dict[str, Any]], bool]:
    """(device changes, a disk size changed but could not be read)."""
    from pyVmomi import vim
    dev = vim.vm.device
    out, unread = [], False
    for ch in getattr(spec, "deviceChange", None) or []:
        d, op = ch.device, str(ch.operation or "edit")
        key = ("disk" if isinstance(d, dev.VirtualDisk) else "nic" if isinstance(d, dev.VirtualEthernetCard)
               else "cdrom" if isinstance(d, dev.VirtualCdrom) else "device")
        row = {"key": key, "op": op if op in VERBS else "edit"}
        if key == "disk":
            kb = int(getattr(d, "capacityInKB", 0) or 0)                 # 0 = not sent
            if row["op"] == "edit":
                path = f"config.hardware.device({d.key}).capacityInKB"
                olds = {a for a, b in _pairs(text, path) if b == kb and a is not None}
                if len(olds) == 1:
                    row.update({"from": round(olds.pop() / GB_KB, 1), "to": round(kb / GB_KB, 1)})
                elif kb and "capacityInKB" in text:
                    unread = True
            elif kb:
                row["gb"] = round(kb / GB_KB, 1)
        out.append(row)
    return out, unread


def _is_resource(c: Dict[str, Any]) -> bool:
    if c["key"] == "disk":
        return c["op"] != "edit" or "to" in c                            # an edit without a new size: policy, shares, mode
    return c["key"] == "nic" or c["key"] in FIELDS


def read(ev: Any) -> Dict[str, Any]:
    """One VmReconfiguredEvent → {changes: [{key, from?, to} | {key, op, gb?, from?, to?}], changeState}."""
    spec, diff = getattr(ev, "configSpec", None), getattr(ev, "configChanges", None)
    text = None if diff is None else (getattr(diff, "modified", None) or "")
    out, unread = [], False
    for key, to in _sent(spec).items():
        path = FIELDS[key][0]
        if text is None:                                                 # vCenter gave no text: the new value only
            out.append({"key": key, "to": to})
            continue
        olds = {a for a, b in _pairs(text, path) if b == to}
        if len(olds) == 1:
            out.append({"key": key, "from": olds.pop(), "to": to})
        elif olds or path.rsplit(".", 1)[1] in text:                     # named, but not in a form read here
            unread = True
    devices, size_unread = _devices(spec, text or "")
    out += devices
    nothing = not any(getattr(diff, k, None) for k in ("modified", "added", "deleted"))
    state = RESOURCE if any(_is_resource(c) for c in out) else UNKNOWN if unread or size_unread or (nothing and not out) else OTHER
    return {"changes": out[:MAX_CHANGES], "changeState": state}


def _text(key: str, v: Any) -> str:
    if v is None:
        return "chưa đặt"
    if isinstance(v, bool):
        return "bật" if v else "tắt"
    if key.endswith(("LimitMhz", "LimitMB")) and v < 0:
        return "không giới hạn"
    if key.endswith("MB"):
        return vn_1(v / 1024)
    return vn_num(v)


def _one(c: Dict[str, Any]) -> str:
    key = c["key"]
    if key in FIELDS:
        _p, label, unit = FIELDS[key]
        unit = f" {unit}" if unit and isinstance(c["to"], int) and c["to"] >= 0 else ""
        old = f"{_text(key, c['from'])} → " if "from" in c else "→ "
        return f"{label} {old}{_text(key, c['to'])}{unit}" + ("" if "from" in c else " (chưa rõ giá trị trước)")
    size = f" {vn_1(c['from'])} → {vn_1(c['to'])} GB" if "to" in c else f" {vn_1(c['gb'])} GB" if c.get("gb") else ""
    return f"{VERBS[c['op']]} {DEVICES[key]}{size}"


def describe(d: Dict[str, Any]) -> str:
    """The sentence shown wherever the change log shows one: "vCPU 8 → 4, RAM 16 → 8 GB, thêm đĩa 100 GB"."""
    parts = [_one(c) for c in d["changes"]]
    parts = [p + (f" × {parts.count(p)}" if parts.count(p) > 1 else "") for p in dict.fromkeys(parts)]
    if not parts:
        return "Có đổi cấu hình, chưa rõ nội dung" if d["changeState"] == UNKNOWN else "Tham số khác, không phải vCPU, RAM, đĩa hay card mạng"
    text = ", ".join(parts)
    return text if text.startswith("vCPU") else text[0].upper() + text[1:]
