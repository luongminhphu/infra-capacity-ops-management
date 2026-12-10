"""K1d: page-flow counter (no user, no IP, no typed text), whitelist from routes.js, retention by day."""
import datetime as dt
import re

import pytest
from sqlalchemy import func

from app import retention_policy as rp
from app.database import SessionLocal
from app.models import PAGE_VIA, PageFlow, User
from app.routers.usage import _ROUTES, page_ids
from app.security import hash_password
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

URL = "/api/usage/nav"


def _views(**kw):
    with SessionLocal() as db:
        return db.query(func.sum(PageFlow.views)).filter_by(**kw).scalar()


@pytest.fixture()
def clean():
    with SessionLocal() as db:
        db.query(PageFlow).delete()
        db.commit()


@pytest.mark.parametrize("via", PAGE_VIA)
def test_every_via_is_accepted(app_, admin, clean, via):  # noqa: F811
    assert admin.post(URL, json={"from": "" if via == "direct" else "home", "to": "home", "via": via}).status_code == 204
    assert _views(via=via) == 1


def test_same_key_twice_counts_two(app_, admin, clean):  # noqa: F811
    for _ in range(2):
        assert admin.post(URL, json={"from": "home", "to": "home", "via": "rail"}).status_code == 204
    assert _views(from_page="home", to_page="home", via="rail") == 2


def test_bad_input_400_owner_403(app_, admin, clean):  # noqa: F811
    assert admin.post(URL, json={"from": "home", "to": "home", "via": "magic"}).status_code == 400
    assert admin.post(URL, json={"from": "home", "to": "khong-co", "via": "rail"}).status_code == 400
    assert admin.post(URL, json={"from": "khong-co", "to": "home", "via": "rail"}).status_code == 400
    assert _views() is None
    with SessionLocal() as db:
        db.query(User).filter(User.username == "pf.owner@corp.example").delete()
        db.add(User(username="pf.owner@corp.example", password_hash=hash_password(PW), email="pf.owner@corp.example", access_scope="owner"))
        db.commit()
    assert _login(app_, "pf.owner@corp.example").post(URL, json={"from": "", "to": "home", "via": "direct"}).status_code == 403


def test_whitelist_covers_every_page_in_routes():
    pages = _ROUTES.read_text(encoding="utf-8")
    pages = pages[pages.index("const PAGES = ["):pages.index("const MENU = [")]
    assert len(page_ids()) == len(re.findall(r"^\s{4}\{ id: '", pages, re.M)) > 50


def test_retention_scan_and_purge_use_the_same_day_cut():
    with SessionLocal() as db:
        db.query(PageFlow).delete()
        old = dt.date.today() - dt.timedelta(days=500)
        db.add_all([PageFlow(day=old, from_page="", to_page="home", via="direct", views=3),
                    PageFlow(day=dt.date.today(), from_page="", to_page="home", via="direct", views=1)])
        db.commit()
        assert rp.scan(db, rp.BY_KEY["page_flow"], 400)["willDelete"] == 1
        assert rp.purge_page_flow(db, 400) == 1
        assert [r.day for r in db.query(PageFlow)] == [dt.date.today()]
        db.query(PageFlow).delete()
        db.commit()
