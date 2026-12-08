"""Which VMs should carry endpoint / standard agents: Windows / Linux servers, not vendor appliances (P01 and the agent matrix)."""
import re
from typing import Any, Dict, List, Optional

APPLIANCE_WORDS = ("vcsa", "vcenter", "nsx", "vrops", "vrli", "aria", "ome", "netbackup", "nbu-appliance", "esxi")
# a word matches at the start of a name token (vcsa01, nsx-mgr); words under 4 letters only as a whole token (mariadb / home / chrome are not aria / ome)
_APPLIANCE_RE = re.compile("(?:^|-)(?:" + "|".join(re.escape(w) + ("" if len(w) >= 4 else "(?=-|$)") for w in APPLIANCE_WORDS) + ")")
SERVER_OS = ("windows", "linux", "rhel", "red hat", "centos", "ubuntu", "debian", "suse", "oracle", "rocky", "alma", "sles")
RULE_MATCHES = ("name_contains", "name_prefix", "os_contains")       # admin rules: {match, value, reason}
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
    return (v in os_) if r["match"] == "os_contains" else name.startswith(v) if r["match"] == "name_prefix" else (v in name)


def appliance_reason(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
    """Why the VM is a vendor appliance (built-in words, Photon OS, vCLS, then the admin `rules`), None for a normal VM."""
    if default_hit(vm):
        return DEFAULT_REASON
    return next((f"Appliance: {r['reason']}" for r in rules or () if rule_hit(vm, r)), None)


def agent_scope(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
    """None = a server VM that should carry an agent; otherwise the reason it is out of scope (CI attrs.agentScope)."""
    os_ = " ".join(str(vm.get(k) or "") for k in ("guestFullName", "toolsGuestFullName", "guestId")).lower()
    return appliance_reason(vm, rules) or (None if any(w in os_ for w in SERVER_OS) else OUT_OF_SCOPE)


def protected_vm(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> bool:
    return agent_scope(vm, rules) is None
