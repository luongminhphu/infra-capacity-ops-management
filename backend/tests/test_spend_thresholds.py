"""D7: money thresholds make the tờ trình / báo giá step required (spend/workflow.py, spend/settings.py); soft, never pulls a line back."""
import pytest

from app.spend import settings as ss, workflow

from test_spend_opex import _opex, admin, app_, editor  # noqa: F401  (fixtures)

TH = {"proposal": 100_000_000, "quote": 200_000_000}


def _pay(status="pending"):
    return {"id": 1, "seq": 1, "status": status, "docsMissing": 0}


def _own_contract():
    return [{"id": 1, "code": "HD-1", "status": "signed", "versions": 1, "payments": [_pay()]}]


def _f(budget, th=TH, **kw):
    return {"status": "active", "budget": budget, "thresholds": th, "contracts": [], "proposals": [], "quotes": [], **kw}


def _st(w, k):
    return next(s for s in w["steps"] if s["key"] == k)


def test_opex_over_threshold_requires_proposal():
    w = workflow.steps("opex", _f(150_000_000))
    assert w["current"] == "proposal" and w["next"]["action"] == "pp-new" and w["next"]["role"] == "editor"


def test_opex_under_threshold_stays_optional():
    w = workflow.steps("opex", _f(50_000_000))
    assert _st(w, "proposal")["state"] == "optional" and w["current"] == "contract"


def test_boundary_and_off():
    assert workflow.steps("opex", _f(99_999_999))["current"] == "contract"
    assert workflow.steps("opex", _f(100_000_000))["current"] == "proposal"
    assert workflow.steps("opex", _f(10 ** 12, th={"proposal": 0, "quote": 0}))["current"] == "contract"


def test_approved_proposal_clears_step():
    assert workflow.steps("opex", _f(150_000_000, proposals=["approved"]))["current"] == "contract"


def test_own_contract_only_warns():
    f = _f(150_000_000, contracts=_own_contract())
    w = workflow.steps("opex", f)
    off = workflow.steps("opex", {**f, "thresholds": {"proposal": 0, "quote": 0}})
    assert _st(w, "proposal")["state"] == "warn" and _st(w, "proposal")["note"] == "Chưa có tờ trình được duyệt"
    assert w["current"] == off["current"] == "payment"


def test_inherited_line_still_required():
    chain = _f(150_000_000, contracts=_own_contract(), inheritedFrom="OPX-OLD")
    assert workflow.steps("opex", chain)["current"] == "proposal"


def test_capex_quote_then_proposal():
    w = workflow.steps("capex", _f(300_000_000, status="draft"))
    assert w["current"] == "quote" and w["next"]["action"] == "qt-goto"
    w = workflow.steps("capex", _f(300_000_000, status="draft", quotes=["selected"]))
    assert w["current"] == "proposal"
    assert workflow.steps("capex", _f(150_000_000, status="draft"))["current"] == "proposal"   # quote still optional below its threshold


def test_summary_sums_to_open_lines(editor, app_):
    from app.database import SessionLocal
    for n in (150_000_000, 50_000_000):
        editor.post("/api/spend/opex", json=_opex(assets=[], vatPct=0, amountNet=n))
    db = SessionLocal()
    try:
        before = sum(g["count"] for g in workflow.summary(db)["opex"])
        ss.save(db, ss.validate({"proposalRequiredFrom": 100_000_000}, ss.load(db)))
        db.commit()
        out = workflow.summary(db)["opex"]
        assert sum(g["count"] for g in out) == before
        assert next(g for g in out if g["key"] == "proposal")["count"] >= 1
    finally:
        ss.save(db, ss.SpendSettings())
        db.commit()
        db.close()


@pytest.mark.parametrize("bad", [-1, "100", 1.5, True, 10 ** 13])
def test_validate_rejects_bad(bad):
    with pytest.raises(ss.SettingsError):
        ss.validate({"proposalRequiredFrom": bad}, ss.SpendSettings())


def test_validate_roundtrip():
    s = ss.validate({"proposalRequiredFrom": 100_000_000, "quoteRequiredFrom": 0}, ss.SpendSettings())
    assert s.public()["proposalRequiredFrom"] == 100_000_000 and s.public()["quoteRequiredFrom"] == 0


def test_capex_inherited_contract_not_pulled_back():
    # Capex-generated Opex (inheritedContract only): the project's proposal covers it, same as thresholds off
    f = _f(150_000_000, inheritedContract="DA-1")
    off = workflow.steps("opex", {**f, "thresholds": {"proposal": 0, "quote": 0}})
    assert workflow.steps("opex", f) == off


def test_approved_capex_without_contract_only_warns():
    w = workflow.steps("capex", _f(150_000_000, status="approved"))
    assert w["current"] == "contract" and _st(w, "proposal")["state"] == "warn"


def test_open_proposal_is_opened_not_recreated():
    w = workflow.steps("opex", _f(150_000_000, proposals=["submitted"], proposalList=[{"code": "PP-1", "status": "submitted"}]))
    assert w["next"] == {"label": "Duyệt tờ trình PP-1", "action": "pp-open", "code": "PP-1", "role": "approver"}
    w = workflow.steps("opex", _f(150_000_000, proposals=["draft"], proposalList=[{"code": "PP-2", "status": "draft"}]))
    assert w["next"]["action"] == "pp-open" and w["next"]["code"] == "PP-2" and w["next"]["role"] == "editor"


def test_summary_lists_threshold_groups(app_):
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        assert "proposal" not in [g["key"] for g in workflow.summary(db)["opex"]]
        ss.save(db, ss.validate({"proposalRequiredFrom": 100_000_000, "quoteRequiredFrom": 10 ** 12}, ss.load(db)))
        db.commit()
        out = workflow.summary(db)
        assert "proposal" in [g["key"] for g in out["opex"]] and "quote" in [g["key"] for g in out["capex"]]
    finally:
        ss.save(db, ss.SpendSettings())
        db.commit()
        db.close()


def test_load_one_bad_threshold_keeps_other(app_):
    from app.database import SessionLocal
    from app.models import AppSetting
    db = SessionLocal()
    try:
        db.merge(AppSetting(key="spend.quote_required_from", value="abc"))
        db.merge(AppSetting(key="spend.proposal_required_from", value="5"))
        db.commit()
        c = ss.load(db)
        assert c.proposal_required_from == 5 and c.quote_required_from == 0
    finally:
        db.query(AppSetting).filter(AppSetting.key.in_(["spend.quote_required_from", "spend.proposal_required_from"])).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_settings_api_roundtrip(admin):
    r = admin.put("/api/spend/settings", json={"proposalRequiredFrom": 100_000_000})
    assert r.status_code == 200, r.text
    try:
        assert admin.get("/api/spend/settings").json()["proposalRequiredFrom"] == 100_000_000
    finally:
        admin.put("/api/spend/settings", json={"proposalRequiredFrom": 0})
