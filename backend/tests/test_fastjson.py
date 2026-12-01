"""FastJSON: same bytes-level JSON as FastAPI's encoder for plain report dicts, datetimes still serialise, NaN is refused."""
import datetime as dt
import json

import pytest

from app.shared.fastjson import FastJSON


def test_plain_dict_roundtrip_and_datetimes():
    body = {"a": 1, "b": [1.5, None, True], "vi": "Điểm", "d": dt.datetime(2026, 11, 21, 3, 0), "day": dt.date(2026, 11, 21)}
    out = json.loads(FastJSON(body).body)
    assert out == {"a": 1, "b": [1.5, None, True], "vi": "Điểm", "d": "2026-11-21T03:00:00+00:00", "day": "2026-11-21"}
    with pytest.raises(TypeError):
        FastJSON({"x": object()})
    with pytest.raises(ValueError):
        FastJSON({"x": float("nan")})
