"""Veritas Flex Appliance (>= 5.0) read-only source: REST API with a pasted personal API token (header X-Auth-Token).
Only GET, only the paths whitelisted in flex/client.py (CLAUDE.md rule 1)."""
from dataclasses import dataclass

from ..storage import StorageError as FlexError  # same error family: the scheduler shows its message as is

__all__ = ["FlexConfig", "FlexError"]


@dataclass
class FlexConfig:
    key: str
    name: str
    host: str
    port: int = 443
    token: str = ""
    verify_tls: bool = False
    demo: bool = False
    timeout: int = 60
    ca_pem: str = ""
    origin: str = "ui"
    kind: str = "flex"

    @property
    def verify_ssl(self) -> bool:      # JsonClient / ssl_context read this name
        return self.verify_tls
