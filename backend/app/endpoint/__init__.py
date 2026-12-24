"""Endpoint protection sources read-only (ICO đợt E7): Sophos Central.

Sources are added in Cài đặt → Nguồn dữ liệu (data_sources, kind "sophos"): Client ID (username) + Client Secret
(password, secrets_box). The Sophos credential needs the role "Service Principal Read-Only".

Read-only rule (CLAUDE.md rule 1): every call is GET, except (sophos.allow) the token request
POST https://id.sophos.com/api/v2/oauth2/token and POST {data region}/xdr-query/v1/queries/runs (starts a read-only
XDR Data Lake query; no Live Discover, no cancel, touches no device). Hosts are fixed in code: the token goes only to
id.sophos.com, api.central.sophos.com and the data region Sophos returns, accepted only when it matches
https://api-<region>.central.sophos.com (sophos.REGION_RE).
"""
from dataclasses import dataclass

from ..storage import StorageError as EndpointError  # same error family: the scheduler shows its message as is

KINDS = ("sophos",)
KIND_LABELS = {"sophos": "Sophos Central"}
API_HOST = "api.central.sophos.com"
HEALTH_TEXT = {"good": "tốt", "suspicious": "đáng ngờ", "bad": "xấu", "unknown": "chưa rõ"}

__all__ = ["EndpointConfig", "EndpointError", "KINDS", "KIND_LABELS", "API_HOST", "HEALTH_TEXT"]


@dataclass
class EndpointConfig:
    key: str
    name: str
    host: str = API_HOST
    port: int = 443
    username: str = ""                     # Client ID
    password: str = ""                     # Client Secret
    verify_ssl: bool = True
    ca_pem: str = ""
    demo: bool = False
    timeout: int = 60
    kind: str = "sophos"
    origin: str = "ui"
