"""Stable reconciliation codes ("mã đối soát"): prefix + 5 hex of 32-bit FNV-1a over the "|"-joined parts.
frontend/js/core.js computes the capacity codes with the same hash (CLAUDE.md rule 3)."""
from typing import Any


def fnv_code(prefix: str, *parts: Any) -> str:
    """fnv_code("WNOP", "no_opex", "7FHKZ53") → "WNOP-1A2B3"; None parts count as ""."""
    h = 0x811C9DC5
    for b in "|".join("" if p is None else str(p) for p in parts).encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{prefix}-{h:08X}"[:len(prefix) + 6]
