"""Static guard for the single page-change door: views go through `goPage()` (asks about unsaved edits, closes dialogs,
pushes one history entry); only app.js (router) may call `navigateTo()`."""
from pathlib import Path

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"
ALLOWED: set = set()   # "<file>:<line>" with a reason, if a view must call the router directly


def test_views_do_not_call_navigate_to():
    hits = [f"{f.name}:{n}" for f in sorted(VIEWS.glob("*.js"))
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if "navigateTo(" in line]
    assert [h for h in hits if h not in ALLOWED] == []


HISTORY_ALLOWED: set = set()   # "<file>:<line>" with a reason, if a view must write history directly


def test_views_do_not_write_history():
    """History entries are made in ui.js / app.js only (`uiPush`, `uiReplaceHash`): views that call history.* skip the idx bookkeeping."""
    hits = [f"{f.name}:{n}" for f in sorted(VIEWS.glob("*.js"))
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
            if "history.pushState" in line or "history.replaceState" in line]
    assert [h for h in hits if h not in HISTORY_ALLOWED] == []
