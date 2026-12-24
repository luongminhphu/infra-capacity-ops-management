"""JSON response for big report dicts already made of plain types: FastAPI's jsonable_encoder walks every value of a
returned dict (~50 % of the request at 3 000 VMs); this goes straight to json.dumps. A datetime still serialises (UTC ISO)."""
import datetime as dt
import decimal
import enum
import json
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from ..timeutil import to_iso_utc


def _default(v: Any) -> Any:
    if isinstance(v, dt.datetime):
        return to_iso_utc(v)
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, (set, frozenset)):                   # same fallbacks jsonable_encoder gave these routes
        return sorted(v, key=str)
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, enum.Enum):
        return v.value
    return jsonable_encoder(v)                            # anything rarer: the encoder these routes had before


class FastJSON(JSONResponse):
    def render(self, content: Any) -> bytes:
        return json.dumps(content, ensure_ascii=False, allow_nan=False, separators=(",", ":"), default=_default).encode("utf-8")
