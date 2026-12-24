"""Speed-ups that must not change a result: kind matching, the latest-run memo across SAVEPOINTs, FastJSON, storage units."""
import json
import random
import uuid

from app import data_access
from app.backup import offload
from app.database import SessionLocal, ensure_schema
from app.dc_assets import _prep_kinds, match_kind
from app.shared.fastjson import FastJSON
from app.shared.text import norm_text


def _match_by_tokens(text, category, kinds):
    """The first implementation: runs of whole tokens."""
    toks = norm_text(text).split()

    def has(p):
        return any(toks[i:i + len(p)] == p for i in range(len(toks) - len(p) + 1))
    hits = [k for k in kinds if any(has(p) for p in (norm_text(x).split() for x in (k["code"], k["name"], *k["keywords"])) if p)]
    hits = [k for k in hits if k["category"] == category] or hits
    return hits[0]["code"] if len(hits) == 1 else None


def test_match_kind_equals_whole_word_runs():
    kinds = [{"code": "AP", "name": "Access Point", "category": "network", "keywords": ["wifi", "—"]},
             {"code": "SW", "name": "Switch", "category": "network", "keywords": ["core switch", "nexus 9000"]},
             {"code": "FW", "name": "Tường lửa", "category": "network", "keywords": ["fire wall", ""]},
             {"code": "SR", "name": "Máy chủ", "category": "server", "keywords": ["power edge", "sw"]}]
    words = ["sap", "ap", "app", "access", "point", "Tường", "lửa", "nexus", "9000", "SW", "core-switch", "power", "edge", "wifi", "-", "", "Máy", "chủ"]
    rnd = random.Random(7)
    prepped, seen = _prep_kinds(kinds), set()
    for _ in range(3000):
        text = " ".join(rnd.choices(words, k=rnd.randint(0, 5)))
        cat = rnd.choice(["network", "server", "other"])
        want = _match_by_tokens(text, cat, kinds)
        assert match_kind(text, cat, prepped) == match_kind(text, cat, kinds) == want, text
        seen.add(want)
    assert seen == {None, "AP", "SW", "FW", "SR"}


def test_latest_runs_memo_survives_a_savepoint_but_not_a_commit_or_rollback():
    ensure_schema()
    with SessionLocal() as db:
        for end, kept in (("release", True), ("undo", False), ("commit", False), ("rollback", False)):
            data_access.latest_runs(db)
            assert "latest_runs" in db.info
            if end in ("release", "undo"):
                sp = db.begin_nested()
                sp.commit() if end == "release" else sp.rollback()
            else:
                getattr(db, end)()
            assert ("latest_runs" in db.info) is kept, end


def test_fastjson_falls_back_to_the_encoder_for_rare_types():
    u = uuid.uuid4()
    assert json.loads(FastJSON({"id": u, "raw": b"x"}).body) == {"id": str(u), "raw": "x"}


def test_storage_units_read_as_text_or_parsed():
    units = [["stu1", None]]
    assert offload.copies(json.dumps(units)) == offload.copies(units) == units
    assert offload.copies(None) == offload.copies("") == offload.copies([]) == []
