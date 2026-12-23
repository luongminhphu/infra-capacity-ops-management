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


def test_finance_toolbars_have_at_most_four_buttons():
    """A Finance `panel-toolbar` shows at most 4 literal buttons; the rest go into the ⋯ menu (uiMoreMenu)."""
    import re
    for f in sorted(VIEWS.glob("spend*.js")):
        for block in re.findall(r'class="panel-toolbar">(.*?)</div>', f.read_text(encoding="utf-8"), re.S):
            assert block.count("<button") <= 4, f"{f.name}: panel-toolbar has more than 4 buttons"


def test_every_page_renderer_is_a_function_declaration():
    """routes.js looks renderers up on `window`; a `const render = () => …` is not there and the page stays blank."""
    import re
    js = VIEWS.parent
    code = "\n".join(f.read_text(encoding="utf-8") for f in sorted(js.rglob("*.js")))
    declared = set(re.findall(r"^(?:async )?function (\w+)", code, re.M))
    named = set(re.findall(r"callIf\('(\w+)'", (js / "routes.js").read_text(encoding="utf-8")))
    assert named and named - declared == set()


def test_date_time_is_vietnam_time_in_any_browser_zone():
    """A stored time without a zone is UTC (it used to read 7 h early); the output never follows the browser's own clock."""
    import os
    import shutil
    import subprocess
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    src = (VIEWS.parent / "ui.js").read_text(encoding="utf-8")
    fn = src[src.index("function uiDateTime("):src.index("/* A length of time in ms")]
    call = ("const UI_DASH='-',esc=(s)=>'E:'+s;" + fn + "console.log([uiDateTime('2026-12-22T20:30:00'),uiDateTime('2026-12-22T20:30:00Z','short'),"
            "uiDateTime('2026-12-23T03:30:00+07:00','date'),uiDateTime('<b>'),uiDateTime(null)].join('|'))")
    for tz in ("UTC", "Asia/Ho_Chi_Minh", "America/New_York"):
        out = subprocess.run([node, "-e", call], capture_output=True, text=True, env={**os.environ, "TZ": tz}, check=True).stdout.strip()
        assert out == "23/12/2026 03:30|23/12 03:30|23/12/2026|E:<b>|-", tz
