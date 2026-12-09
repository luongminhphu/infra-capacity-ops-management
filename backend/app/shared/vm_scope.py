"""Which VMs should carry endpoint / standard agents: Windows / Linux servers, not vendor appliances (P01 and the agent matrix)."""
import re
from typing import Any, Dict, List, Optional

APPLIANCE_WORDS = ("vcsa", "vcenter", "nsx", "vrops", "vrli", "aria", "ome", "netbackup", "nbu-appliance", "esxi")
# a word matches at the start of a name token (vcsa01, nsx-mgr); words under 4 letters only as a whole token (mariadb / home / chrome are not aria / ome)
_APPLIANCE_RE = re.compile("(?:^|-)(?:" + "|".join(re.escape(w) + ("" if len(w) >= 4 else "(?=-|$)") for w in APPLIANCE_WORDS) + ")")
SERVER_OS = ("windows", "linux", "rhel", "red hat", "centos", "ubuntu", "debian", "suse", "oracle", "rocky", "alma", "sles")
RULE_MATCHES = ("name_contains", "name_prefix", "name_exact", "os_contains")       # admin rules: {match, value, reason, action}
RULE_ACTIONS = ("exclude", "include")
DEFAULT_REASON = "Appliance VMware (mặc định)"
OUT_OF_SCOPE = "Appliance / HĐH ngoài phạm vi"


def _name_os(vm: Dict[str, Any]) -> tuple:
    return ((vm.get("vm") or "").lower(),
            " ".join(str(vm.get(k) or "") for k in ("guestFullName", "toolsGuestFullName", "guestId")).lower())


def default_hit(vm: Dict[str, Any]) -> bool:
    """Built-in appliance words, Photon OS, vCLS."""
    name, os_ = _name_os(vm)
    return "photon" in os_ or name.startswith("vcls-") or bool(_APPLIANCE_RE.search(re.sub(r"[^a-z0-9]+", "-", name)))


def rule_hit(vm: Dict[str, Any], r: Dict[str, str]) -> bool:
    name, os_ = _name_os(vm)
    v = r["value"].lower()
    m = r["match"]
    return (v in os_) if m == "os_contains" else name.startswith(v) if m == "name_prefix" else (name == v) if m == "name_exact" else (v in name)


def agent_scope(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
    """None = a server VM that should carry an agent; otherwise the reason it is out of scope (CI attrs.agentScope):
    a matching admin `include` rule wins over everything (forced into scope); else built-in appliance words / Photon OS / vCLS,
    then the admin `exclude` rules (action missing = exclude), then a non-server OS."""
    rules = rules or ()
    if any(r.get("action") == "include" and rule_hit(vm, r) for r in rules):
        return None
    if default_hit(vm):
        return DEFAULT_REASON
    hit = next((f"Appliance: {r['reason']}" for r in rules if r.get("action") != "include" and rule_hit(vm, r)), None)
    return hit or (None if any(w in _name_os(vm)[1] for w in SERVER_OS) else OUT_OF_SCOPE)
