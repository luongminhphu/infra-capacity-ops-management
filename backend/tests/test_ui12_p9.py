"""UI12 P9: the fields the settings pages show."""
from app.database import SessionLocal
from app.models import SnapshotRun

from test_sources import _vc, client  # noqa: F401  (fixture)


def test_source_list_gives_plain_cause_and_keeps_the_raw_text(client):  # noqa: F811
    client.post("/api/admin/sources", json=_vc())
    db = SessionLocal()
    db.add(SnapshotRun(vcenter_key="vc-ui-01", status="error", error_message="[Errno 111] Connection refused"))
    db.commit()
    db.close()
    sync = next(i for i in client.get("/api/admin/sources").json()["items"] if i["key"] == "vc-ui-01")["sync"]
    assert sync["error"].startswith("Máy chủ từ chối kết nối")
    assert sync["errorDetail"] == "[Errno 111] Connection refused"
