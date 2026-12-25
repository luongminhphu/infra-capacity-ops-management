"""Every Inbox source has a "Nên làm gì" line in home.js (HOME_NEXT), also the sources whose items carry no "→ action"."""
import re
from pathlib import Path

from app.inbox import SOURCE_LABELS


def test_every_inbox_source_has_a_next_action():
    js = (Path(__file__).resolve().parents[2] / "frontend" / "js" / "views" / "home.js").read_text(encoding="utf-8")
    block = js[js.index("const HOME_NEXT = {"):js.index("};", js.index("const HOME_NEXT = {"))]
    assert set(re.findall(r"(\w+): '", block)) >= set(SOURCE_LABELS)
