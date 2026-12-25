"""UI11 P5 (planning, ServiceDesk, licence): guards for the critique's P1 / P2 fixes that live in the page scripts."""
from pathlib import Path

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def js(name):
    return (VIEWS / name).read_text(encoding="utf-8")


def test_project_mapping_select_does_not_save_on_arrow_keys():
    assert "<select data-commit data-itsm-project=" in js("itsm.js")


def test_bulk_review_does_not_promise_no_undo_and_skips_unread_requests():
    src = js("itsm.js")
    assert "Không hoàn tác được" not in src
    assert "picked.filter(r => !itsmUnread(r))" in src


def test_outage_headline_has_no_zero_over_rto():
    assert "const rto = over ? " in js("outage.js")


def test_licence_simulation_states_the_licence_answer():
    assert "Không tiết kiệm license" in js("licensing_whatif.js")
