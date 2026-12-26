"""Canonical identity keys shared by every source (CI registry, DC assets, Opex, NetBackup, storage).

Pure functions only — no imports from business modules. Each returns a normalised string, or an
empty string / None for unusable input (documented per function) so callers can skip the key.
"""
import ipaddress
import json
import re
from functools import lru_cache
from typing import Any, Optional

_NON_ALNUM = re.compile(r"[^A-Z0-9]")
_HEX = re.compile(r"[^0-9a-f]")
_MAC_SEP = re.compile(r"[\s:.\-]")
_MAC12 = re.compile(r"[0-9a-f]{12}")


def norm_serial(s: Any) -> str:
    """Serial number / service tag: upper case, letters and digits only ("71fhkz3 " → "71FHKZ3"); "" if none."""
    return _NON_ALNUM.sub("", str(s or "").upper())[:128]


# Placeholder values firmware / spreadsheets put where a serial is missing: never a device identity.
JUNK_SERIALS = frozenset({"TOBEFILLEDBYOEM", "DEFAULTSTRING", "NONE", "NULL", "NA", "NOTAPPLICABLE", "UNKNOWN",
                          "0123456789", "123456789", "SYSTEMSERIALNUMBER", "SERIALNUMBER", "CHASSISSERIALNUMBER", "XXXXXXXX"})


def is_junk_serial(sk: Any) -> bool:
    """True for an empty / placeholder serial (after norm_serial): fewer than 4 characters, all zeros, or JUNK_SERIALS."""
    k = norm_serial(sk)
    return len(k) < 4 or set(k) == {"0"} or k in JUNK_SERIALS


def usable_serial(s: Any) -> str:
    """norm_serial, or "" when the value is a placeholder (is_junk_serial)."""
    k = norm_serial(s)
    return "" if is_junk_serial(k) else k


def norm_fqdn(s: Any) -> str:
    """DNS name: trimmed, lower case, trailing dot dropped ("ESX01.Corp.Local." → "esx01.corp.local")."""
    return str(s if s is not None else "").strip().lower().rstrip(".")[:255]


def short_name(s: Any) -> str:
    """First DNS label of a host name ("esx01.corp.local" → "esx01"); an IPv4 address is kept whole."""
    n = norm_fqdn(s)
    if not n:
        return ""
    return n if norm_ip(n) else n.split(".")[0]


def norm_mac(s: Any) -> Optional[str]:
    """MAC address as aa:bb:cc:dd:ee:ff from any of 'AA-BB-..', 'aabb.ccdd.eeff', 'AABBCCDDEEFF'; None if not 48 bits."""
    h = _MAC_SEP.sub("", str(s if s is not None else "").lower())
    if not _MAC12.fullmatch(h):
        return None
    return ":".join(h[i:i + 2] for i in range(0, 12, 2))


def norm_naa(s: Any) -> str:
    """SCSI NAA identifier: lower case, "naa." prefix and separators dropped ("naa.624A9370..." → "624a9370...")."""
    n = str(s if s is not None else "").strip().lower()
    if n.startswith("naa."):
        n = n[4:]
    return _HEX.sub("", n)[:64]


SCANNABLE_DS_TYPES = ("vmfs", "nfs", "nfs41")    # Proxmox / Nutanix storages, vSAN, vVol hold nothing to give back as a LUN


def datastore_backing_key(d: Any) -> Optional[tuple]:
    """Identity of the storage behind a datastore state row across vCenters: sorted NAAs, else the NFS export path; None = unknown."""
    b = json.loads(d.backing) if d.backing else {}
    naa = tuple(sorted(norm_naa(n) for n in b.get("naa") or [] if n))
    return ("naa", naa) if naa else ("nfs", b["nfsPath"].rstrip("/") or "/") if b.get("nfsPath") else None


def norm_ip(s: Any) -> Optional[str]:
    """IPv4 / IPv6 address in canonical text form; None when the value is not a valid address."""
    v = str(s if s is not None else "").strip()
    return _norm_ip_text(v) if v else None


@lru_cache(maxsize=65536)       # the CI build parses the same VM / agent addresses ~150 k times a round
def _norm_ip_text(v: str) -> Optional[str]:
    try:
        return str(ipaddress.ip_address(v))
    except ValueError:
        return None


def ip_for_identity(s: Any) -> Optional[str]:
    """norm_ip without addresses that never identify a machine: unspecified, loopback, link-local (169.254/16,
    fe80::/10), multicast, reserved. None for those and for invalid input."""
    ip = norm_ip(s)
    if ip is None:
        return None
    a = ipaddress.ip_address(ip)
    if a.is_unspecified or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved:
        return None
    return ip


# Docker bridge (02:42) and VRRP / HSRP virtual routers: shared across machines. Not the locally-administered bit: KVM 52:54:00 is a real VM MAC.
_NOISE_MAC_PREFIXES = ("02:42:", "00:00:5e:00:01:", "00:00:5e:00:02:")


def is_noise_mac(mac: Any) -> bool:
    """MAC that never identifies one machine: multicast, all zero, VRRP, docker."""
    m = norm_mac(mac)
    return bool(m) and (int(m[:2], 16) & 1 == 1 or m == "00:00:00:00:00:00" or m.startswith(_NOISE_MAC_PREFIXES))


def is_noise_ip(ip: Any, cidrs: Any = ()) -> bool:
    """True for an invalid, loopback, link-local or unspecified address, or one inside a network of `cidrs` (ip_network objects)."""
    n = norm_ip(ip)
    if n is None:
        return True
    a = ipaddress.ip_address(n)
    return a.is_unspecified or a.is_loopback or a.is_link_local or any(a in c for c in cidrs)


def vm_ident(uuid: Any, name: str) -> str:
    """What tells one VM of a vCenter from another: instance UUID (lower-case), else its name."""
    return str(uuid or "").strip().lower() or name


def nbu_client_key(name: Any) -> Optional[str]:
    """Key matching NetBackup clients with VMs / policy clients: lower-case short name (domain dropped),
    an IPv4 address kept whole; None for empty input."""
    if name is None:
        return None
    n = str(name).strip().lower()
    if not n:
        return None
    parts = n.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        return n
    return parts[0]
