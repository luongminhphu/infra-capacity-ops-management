"""Architecture review 2026-11 (docs/design/architecture-review-2026-11.md): PDF worker processes, DB pool exhaustion → 503."""
import pytest

from app import report_pdf
from app.config import get_settings


def test_pdf_renders_in_a_worker_process_and_sheds_load(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "pdf_workers", 1)
    monkeypatch.setattr(s, "pdf_queue_seconds", 1)
    monkeypatch.setitem(report_pdf._pdf, "pool", None)
    try:
        pdf = report_pdf.html_to_pdf_bytes("<html><body><p>ICO</p></body></html>")
        assert pdf[:4] == b"%PDF" and report_pdf._pdf["pool"] is not None          # rendered by the process pool
        pool, slots = report_pdf._pdf_pool()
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
        if report_pdf._pdf["pool"] is not None:
            report_pdf._pdf["pool"].shutdown(wait=True)
        report_pdf._pdf["pool"] = None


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
    from fastapi.testclient import TestClient
    from app.main import app, _asset_version
    c = TestClient(app)
    v = _asset_version()
    assert c.get(f"/js/app.js?v={v}").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "immutable" in c.get("/vendor/LICENSE-lucide.txt").headers["cache-control"]
    assert c.get("/js/app.js").headers["cache-control"] == "no-cache"                 # not fingerprinted: revalidate
    page = c.get("/")
    assert page.headers["cache-control"] == "no-cache" and f"?v={v}" in page.text
