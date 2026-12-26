"""Architecture review 2026-11 (docs/design/architecture-review-2026-11.md): PDF worker processes, DB pool exhaustion → 503."""
import pytest

from app import report_pdf
from app.config import get_settings
from app.shared import workers


def test_pdf_renders_in_a_worker_process_and_sheds_load(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "pdf_workers", 1)
    monkeypatch.setattr(s, "pdf_queue_seconds", 1)
    monkeypatch.setitem(workers._state, "pool", None)
    try:
        pdf = report_pdf.html_to_pdf_bytes("<html><body><p>ICO</p></body></html>")
        assert pdf[:4] == b"%PDF" and workers._state["pool"] is not None          # rendered by the process pool
        pool, slots = workers._pool()
        held = 0
        while slots.acquire(blocking=False):                                         # every admission slot busy
            held += 1
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as e:
            report_pdf.html_to_pdf_bytes("<p>x</p>")
        assert e.value.status_code == 503
        for _ in range(held):
            slots.release()
    finally:
        if workers._state["pool"] is not None:
            workers._state["pool"].shutdown(wait=True)
        workers._state["pool"] = None


def test_pool_exhaustion_is_a_503_with_retry_after(app_, admin, monkeypatch):  # noqa: F811
    from sqlalchemy.exc import TimeoutError as SATimeoutError
    from app.routers import health_score
    def busy(*a, **k):
        raise SATimeoutError("QueuePool limit reached")
    monkeypatch.setattr(health_score.service, "report", busy)
    r = admin.get("/api/health-score")
    assert r.status_code == 503 and r.headers["retry-after"] == "2" and "bận" in r.json()["detail"]


from test_spend_opex import admin, app_  # noqa: E402,F401  (fixtures)


def test_leader_step_is_skipped_when_leadership_was_lost(monkeypatch):
    from app import jobruns, leader
    ran, skipped = [], []
    monkeypatch.setattr(jobruns, "skipped", lambda job, reason: skipped.append((job, reason)))
    monkeypatch.setattr(leader, "is_leader", lambda: False)
    assert jobruns.timed("cmdb", lambda: ran.append(1) or {"cis": 1}) is None
    assert ran == [] and skipped[0][0] == "cmdb" and "leader" in skipped[0][1]
    monkeypatch.setattr(leader, "is_leader", lambda: True)
    assert jobruns.timed("cmdb", lambda: ran.append(1) or {"cis": 1}) == {"cis": 1} and ran == [1]


def test_static_files_cache_headers(app_):  # noqa: F811
    """A page names every JS / CSS file by its own content: a release makes browsers fetch only what changed."""
    import html
    import json
    import re
    from fastapi.testclient import TestClient
    from app.main import FRONTEND_DIR, _asset_hashes, app
    c, forever, hashes = TestClient(app), "public, max-age=31536000, immutable", _asset_hashes()
    cache = lambda url: c.get(url).headers["cache-control"]  # noqa: E731
    assert cache(f"/js/app.js?h={hashes['js/app.js']}") == forever
    assert "immutable" in cache("/vendor/LICENSE-lucide.txt")
    for stale in ("/js/app.js", "/js/app.js?h=0123456789", "/js/app.js?v=0123456789", f"/js/core.js?h={hashes['js/app.js']}"):
        assert cache(stale) == "no-cache"                   # no fingerprint, or one of another release / file: revalidate
    page = c.get("/")
    assert page.headers["cache-control"] == "no-cache" and "__ASSET_V__" not in page.text
    named = dict(re.findall(r'(?:src|href)="([^"?]+)\?h=(\w+)"', page.text))
    later = json.loads(html.unescape(re.search(r'data-hashes="([^"]*)" src="js/routes\.js', page.text)[1]))
    assert named["css/tokens.css"] == hashes["css/tokens.css"] and not named.keys() & later.keys()
    assert {**named, **later} == hashes
    modules = re.search(r"const MODULES = \{(.*?)\n\};", (FRONTEND_DIR / "js/routes.js").read_text(encoding="utf-8"), re.S)[1]
    files = [f if "/" in f else f"js/views/{f}.js" for block in re.findall(r"\[(.*?)\]", modules) for f in re.findall(r"'([^']+)'", block)]
    assert len(files) > 20 and set(files) <= later.keys()    # every module of uiRequire has its fingerprint


def test_backup_excel_is_built_in_a_worker_process(app_, admin, monkeypatch):  # noqa: F811
    import io
    import openpyxl
    from app import excel_backup
    cells = lambda data: [[[c.value for c in row] for row in w] for w in openpyxl.load_workbook(io.BytesIO(data))]  # noqa: E731
    sent = []
    monkeypatch.setattr(get_settings(), "pdf_workers", 1)
    monkeypatch.setitem(workers._state, "pool", None)
    real = workers.run
    monkeypatch.setattr(workers, "run", lambda fn, *a, **k: sent.append((fn, a, k)) or real(fn, *a, **k))
    try:
        assert admin.post("/api/backup/sync-all").status_code == 200
        r = admin.get("/api/backup/report/xlsx?days=3")
        (fn, a, k), = sent
        assert r.status_code == 200 and fn is excel_backup.build_backup_xlsx and workers._state["pool"] is not None
        inline = cells(fn(*a, **k))
        got = cells(r.content)
        assert len(got) == len(inline) and got[-1][2:] == inline[-1][2:] and len(got[-1]) > 10       # the job list, cell by cell, without the title (time of the build)
    finally:
        workers._state["pool"].shutdown(wait=True)
        workers._state["pool"] = None


def test_latest_rows_cached_per_run_and_etag(app_, admin):  # noqa: F811
    """Rows of a finished run are built once; /api/data/latest answers 304 while no new sync happened."""
    from app import data_access
    from app.database import SessionLocal
    from app.models import SnapshotRun, VmSnapshot
    import datetime as dt
    db = SessionLocal()
    run = SnapshotRun(vcenter_key="vc-cache", source="live", status="ok", started_at=dt.datetime(2026, 11, 1), finished_at=dt.datetime(2026, 11, 1, 0, 5))
    db.add(run)
    db.flush()
    db.add(VmSnapshot(run_id=run.id, vcenter_key="vc-cache", vm="cache-vm1", cluster="C", host="h1", vcpu=2, ram_gb=4,
                      is_powered_on=True, captured_at=dt.datetime(2026, 11, 1)))
    db.commit()
    try:
        _h, vms, _m = data_access.get_latest_combined(db, ["vc-cache"])
        vms[0]["ip"] = "mutated"                                                    # a caller adding keys…
        _h, again, _m = data_access.get_latest_combined(db, ["vc-cache"])
        assert "ip" not in again[0] and again[0]["vm"] == "cache-vm1"              # …never leaks into the cache
        r1 = admin.get("/api/data/latest?vcenter=vc-cache")
        etag = r1.headers["etag"]
        assert r1.status_code == 200 and [v["vm"] for v in r1.json()["vms"]] == ["cache-vm1"]
        assert admin.get("/api/data/latest?vcenter=vc-cache", headers={"If-None-Match": etag}).status_code == 304
        new = SnapshotRun(vcenter_key="vc-cache", source="live", status="ok", started_at=dt.datetime(2026, 11, 2), finished_at=dt.datetime(2026, 11, 2, 0, 5))
        db.add(new)
        db.flush()
        db.add(VmSnapshot(run_id=new.id, vcenter_key="vc-cache", vm="cache-vm2", cluster="C", host="h1", vcpu=2, ram_gb=4,
                          is_powered_on=True, captured_at=dt.datetime(2026, 11, 2)))
        db.commit()
        r2 = admin.get("/api/data/latest?vcenter=vc-cache", headers={"If-None-Match": etag})
        assert r2.status_code == 200 and [v["vm"] for v in r2.json()["vms"]] == ["cache-vm2"] and r2.headers["etag"] != etag
    finally:
        db.query(VmSnapshot).filter(VmSnapshot.vcenter_key == "vc-cache").delete()
        db.query(SnapshotRun).filter(SnapshotRun.vcenter_key == "vc-cache").delete()
        db.commit()
        db.close()


def test_inbox_shared_cache_between_pods(app_, monkeypatch):  # noqa: F811
    """A pod with an empty process cache reads the row another pod wrote; invalidate() clears it for every pod."""
    import datetime as dt
    from app import inbox
    from app.database import SessionLocal
    from app.models import CacheEntry
    calls = []

    def fake(db):
        calls.append(1)
        return [inbox.item("system", "warn", "k1", "Mục thử", due=dt.date(2026, 12, 1))]
    monkeypatch.setattr(inbox, "PROVIDERS", [("system", fake, False)])
    inbox.invalidate()
    db = SessionLocal()
    try:
        items, _ = inbox.collect(db)
        assert len(calls) == 1 and items[0]["due"] == dt.date(2026, 12, 1)
        inbox._cache.update(items=None)                       # "another pod": nothing in its process cache
        again, errors = inbox.collect(db)
        assert len(calls) == 1 and again[0]["key"] == "k1" and again[0]["due"] == dt.date(2026, 12, 1) and errors == []
        inbox.invalidate()
        assert db.get(CacheEntry, "inbox") is None
        inbox.collect(db)
        assert len(calls) == 2
    finally:
        inbox.invalidate()
        db.close()


def test_source_get_retried_once_on_reset_never_on_auth(monkeypatch):
    import io
    import urllib.error
    from app.shared import netretry
    from app.storage import StorageConfig, StorageError, http
    monkeypatch.setattr(netretry.time, "sleep", lambda s: None)
    c = http.JsonClient(StorageConfig(key="p", name="p", vendor="pure", host="arr.local"), "https://arr.local")
    calls = []

    class Resp(io.BytesIO):
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def flaky(req, timeout):
        calls.append(req.get_method())
        if len(calls) == 1:
            raise urllib.error.URLError(ConnectionResetError(104, "reset"))
        return Resp(b'{"ok": 1}')
    monkeypatch.setattr(c.opener, "open", flaky)
    assert c.get("/api/x") == {"ok": 1} and len(calls) == 2

    def denied(req, timeout):
        calls.append(req.get_method())
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    calls.clear()
    monkeypatch.setattr(c.opener, "open", denied)
    with pytest.raises(StorageError, match="401"):
        c.get("/api/x")
    assert len(calls) == 1
    assert netretry.transient(urllib.error.HTTPError("u", 503, "busy", {}, None)) and not netretry.transient(TimeoutError())
