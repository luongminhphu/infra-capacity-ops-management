"""Monitoring sources read-only: Zabbix (JSON-RPC API, API token). Sources are added in Cài đặt → Nguồn dữ liệu
(data_sources, kind "zabbix"); the token is encrypted with secrets_box and never returned.

Read-only rule (CLAUDE.md rule 1): every Zabbix API call is an HTTP POST, so the method is no guard — monitoring/zabbix.py
sends only the JSON-RPC methods in READ_METHODS and nothing else."""
from dataclasses import dataclass
from typing import Tuple

from ..storage import StorageError as MonitoringError  # same error family: the scheduler shows its message as is

KINDS = ("zabbix",)
KIND_LABELS = {"zabbix": "Zabbix"}
DEFAULT_API_PATH = "/api_jsonrpc.php"
DEMO_DEVICE_GROUPS = ("Network switchs", "Firewall devices")

__all__ = ["MonitoringConfig", "MonitoringError", "KINDS", "KIND_LABELS", "DEFAULT_API_PATH", "DEMO_DEVICE_GROUPS"]


@dataclass
class MonitoringConfig:
    key: str
    name: str
    host: str
    port: int = 443
    scheme: str = "https"                 # "http" allowed for Zabbix installs without TLS (token travels in clear)
    api_token: str = ""
    verify_ssl: bool = False
    ca_pem: str = ""
    demo: bool = False
    timeout: int = 60
    api_path: str = DEFAULT_API_PATH
    kind: str = "zabbix"
    origin: str = "ui"
    device_groups: Tuple[str, ...] = ()   # host groups of network devices (switch / firewall): their hardware items are read
