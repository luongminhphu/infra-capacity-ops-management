"""Storage arrays monitored read-only: Pure Storage FlashArray (Purity REST 2.x — FlashArray//X, //C) and
NetApp ONTAP (REST, ONTAP ≥ 9.6 — AFF / FAS). Sources are added in Cài đặt → Nguồn dữ liệu (data_sources,
kind "pure" / "netapp"); secrets are encrypted with secrets_box and never returned by the API.

Read-only: GET only. The one exception is Pure's session endpoints (POST /api/2.x/login with the API token,
POST /api/2.x/logout) — the same exception as NetBackup's /login and /logout (CLAUDE.md rule 1).
"""
from dataclasses import dataclass
from typing import Any, Optional

GB = 1024 ** 3


def to_gb(v: Any) -> Optional[float]:
    """Bytes reported by an array -> GB (2 decimals); None when missing or not a number."""
    try:
        return round(float(v) / GB, 2) if v is not None else None
    except (TypeError, ValueError):
        return None


def parent_name(lun_name: Optional[str]) -> Optional[str]:
    """ONTAP LUN path /vol/<volume>/… → <volume> (the FlexVol holding it); None for any other name."""
    parts = (lun_name or "").split("/")
    return parts[2] or None if len(parts) > 3 and parts[:2] == ["", "vol"] else None


class StorageError(RuntimeError):
    """Connection / API error, message written for the admin (Vietnamese). `status` = HTTP status when the server answered."""

    def __init__(self, *args, status=None, detail=None, reason=None):
        super().__init__(*args)
        self.status = status
        self.detail = detail      # the HTTP error body (≤ 4 KB, read once here — callers must not re-read the response)
        self.reason = reason      # HTTP reason phrase (Proxmox puts its error text there)


@dataclass
class StorageConfig:
    key: str
    name: str
    vendor: str                      # pure | netapp
    host: str
    port: int = 443
    username: str = ""               # NetApp (role readonly)
    password: str = ""
    api_token: str = ""              # Pure (API token of a read-only user)
    verify_ssl: bool = False
    ca_pem: str = ""
    demo: bool = False
    timeout: int = 30
    origin: str = "ui"


def weighted(parts) -> Optional[float]:
    """(ms, op/s) of the read and write directions → their average over the operations, as ESXi averages a device. None = not measured."""
    known = [(ms, ops) for ms, ops in parts if ms is not None and ops]
    return round(sum(ms * ops for ms, ops in known) / sum(ops for _, ops in known), 2) if known else None
