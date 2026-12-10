"""K1c: page-open counter (no user, no IP), whitelist from routes.js, retention by day."""
import datetime as dt

from sqlalchemy import func

from app import retention_policy as rp
from app.database import SessionLocal
from app.models import PageView, User
from app.security import hash_password
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)


def _views(page):
    with SessionLocal() as db:
        return db.query(func.sum(PageView.views)).filter(PageView.page == page).scalar()


def test_counts_unknown_400_owner_403(app_, admin):  # noqa: F811
    with SessionLocal() as db:
        db.query(PageView).delete()
        db.query(User).filter(User.username == "pv.owner@corp.example").delete()
        db.add(User(username="pv.owner@corp.example", password_hash=hash_password(PW), email="pv.owner@corp.example", access_scope="owner"))
        db.commit()
    assert admin.post("/api/usage/page-view", json={"page": "home"}).status_code == 204
    assert admin.post("/api/usage/page-view", json={"page": "home"}).status_code == 204
    assert _views("home") == 2
    assert admin.post("/api/usage/page-view", json={"page": "khong-co"}).status_code == 400
    assert _views("khong-co") is None
    assert _login(app_, "pv.owner@corp.example").post("/api/usage/page-view", json={"page": "home"}).status_code == 403


def test_retention_purges_old_days():
    with SessionLocal() as db:
        db.query(PageView).delete()
        old = dt.date.today() - dt.timedelta(days=500)
        db.add_all([PageView(day=old, page="home", views=3), PageView(day=dt.date.today(), page="home", views=1)])
        db.commit()
        assert rp.scan(db, rp.BY_KEY["page_view"], 400)["willDelete"] == 1
        assert rp.purge_page_views(db, 400) == 1
        assert [r.day for r in db.query(PageView)] == [dt.date.today()]
        db.query(PageView).delete()
        db.commit()
