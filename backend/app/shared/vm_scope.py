"""Which VMs should carry endpoint / standard agents: Windows / Linux servers, not vendor appliances (P01 and the agent matrix)."""
from typing import Any, Dict, List, Optional

APPLIANCE_WORDS = ("vcsa", "vcenter", "nsx", "vrops", "vrli", "aria", "ome", "netbackup", "nbu-appliance", "esxi")
SERVER_OS = ("windows", "linux", "rhel", "red hat", "centos", "ubuntu", "debian", "suse", "oracle", "rocky", "alma", "sles")
RULE_MATCHES = ("name_contains", "name_prefix", "os_contains")       # admin rules: {match, value, reason}
DEFAULT_REASON = "Appliance VMware (mặc định)"
OUT_OF_SCOPE = "Appliance / HĐH ngoài phạm vi"


def appliance_reason(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
    """Why the VM is a vendor appliance (built-in words, Photon OS, vCLS, then the admin `rules`), None for a normal VM."""
    name = (vm.get("vm") or "").lower()
    os_ = " ".join(str(vm.get(k) or "") for k in ("guestFullName", "toolsGuestFullName", "guestId")).lower()
    if "photon" in os_ or name.startswith("vcls-") or any(w in name for w in APPLIANCE_WORDS):
        return DEFAULT_REASON
    for r in rules or ():
        v = r["value"].lower()
        if (v in os_) if r["match"] == "os_contains" else name.startswith(v) if r["match"] == "name_prefix" else (v in name):
            return f"Appliance: {r['reason']}"
    return None


def agent_scope(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> Optional[str]:
    """None = a server VM that should carry an agent; otherwise the reason it is out of scope (CI attrs.agentScope)."""
    os_ = " ".join(str(vm.get(k) or "") for k in ("guestFullName", "toolsGuestFullName", "guestId")).lower()
    return appliance_reason(vm, rules) or (None if any(w in os_ for w in SERVER_OS) else OUT_OF_SCOPE)


def protected_vm(vm: Dict[str, Any], rules: Optional[List[Dict[str, str]]] = None) -> bool:
    return agent_scope(vm, rules) is None
