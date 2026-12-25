"""UI11 phần P9: Báo cáo, Kho báo cáo, Cài đặt (static rules of the frontend)."""
import pathlib
import re

FRONT = pathlib.Path(__file__).resolve().parents[2] / "frontend"
FILES = ["js/views/" + n for n in ("reports.js", "archive.js", "sources.js", "admin.js", "ai.js", "ai_assist.js",
                                   "api_library.js", "passkey.js", "retention.js", "config_backup.js")] + ["js/settings_page.js"]


def src(name):
    return (FRONT / name).read_text(encoding="utf-8")


def test_failures_say_what_failed():
    for name in FILES:
        assert not re.search(r"\buiAlert\(", src(name)), name


def test_iso_period_is_picked_and_tables_sort():
    html = src("index.html")
    assert '<select data-opt="iso.period">' in html
    assert 'id="srcTable" data-ui-sort' in html
    assert 'id="auTable" data-ui-sort' in src("js/views/passkey.js")
    assert "data-ui-sort" in src("js/views/archive.js")


def test_source_dialog_error_summary_sits_under_the_title():
    assert re.search(r'id="srcDialogTitle".*?</div>\s*<div class="sp-dialog-body"></div>\s*<div class="src-grid">', src("index.html"), re.S)


def test_no_enum_or_pod_wording_on_screen():
    assert "(${v})" not in src("js/views/passkey.js")
    for name in ("js/views/admin.js", "js/views/config_backup.js"):
        assert "các pod" not in src(name).lower(), name
