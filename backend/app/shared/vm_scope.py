"""Which VMs should carry endpoint / standard agents: Windows / Linux servers, not vendor appliances (P01 and the agent matrix)."""
from typing import Any, Dict

APPLIANCE_WORDS = ("vcsa", "vcenter", "nsx", "vrops", "vrli", "aria", "ome", "netbackup", "nbu-appliance", "esxi")
SERVER_OS = ("windows", "linux", "rhel", "red hat", "centos", "ubuntu", "debian", "suse", "oracle", "rocky", "alma", "sles")


def protected_vm(vm: Dict[str, Any]) -> bool:
    """A server VM that should carry an agent: Windows / Linux, not a vendor appliance (Photon OS, vCLS or a known name)."""
    name = (vm.get("vm") or "").lower()
    os_ = " ".join(str(vm.get(k) or "") for k in ("guestFullName", "toolsGuestFullName", "guestId")).lower()
    if "photon" in os_ or name.startswith("vcls-") or any(w in name for w in APPLIANCE_WORDS):
        return False
    return any(w in os_ for w in SERVER_OS)
