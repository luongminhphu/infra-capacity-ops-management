"""Scripts loaded with the page must not call a function that only a page module (uiRequire) defines."""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
DEFINED = re.compile(r"^(?:async )?(?:function|const|let) (\w+)", re.M)
CALLED = re.compile(r"(?<![\w.$'\"-])(\w+)\(")
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
# Runs after uiRequire() outside the calling statement, or as a palette action after its page was opened.
LOADED_FIRST = {("planning.js", "spOnce"), ("planning.js", "spLoadMeta"), ("planning.js", "spMsg"),
                ("prechange.js", "mwSlaMonths"), ("rollout.js", "mwSlaMonths"), ("entity.js", "rptFind")}


def _early_calls(eager: dict, lazy: dict) -> set:
    known = {n for s in eager.values() for n in DEFINED.findall(s)}
    only_lazy = {n for s in lazy.values() for n in DEFINED.findall(s)} - known
    found = set()
    for name, source in eager.items():
        s = COMMENT.sub("", source)
        for m in CALLED.finditer(s):
            fn = m.group(1)
            if fn in only_lazy and "uiRequire(" not in s[max(0, m.start() - 60):m.start()] and f"typeof {fn}" not in s:
                found.add((name, fn))
    return found


def test_startup_scripts_do_not_call_page_modules():
    startup = set(re.findall(r'src="(js/[^"?]+)', (FRONTEND / "index.html").read_text(encoding="utf-8")))
    files = {f.relative_to(FRONTEND).as_posix(): f.read_text(encoding="utf-8") for f in (FRONTEND / "js").rglob("*.js")}
    eager = {Path(k).name: v for k, v in files.items() if k in startup}
    lazy = {Path(k).name: v for k, v in files.items() if k not in startup and "worker" not in k}
    assert eager and lazy
    assert _early_calls(eager, lazy) - LOADED_FIRST == set()


def test_checker_finds_the_ctrl_k_regression():
    lazy = {"reports.js": "const rptCardOn = (c) => c;"}
    assert _early_calls({"entity.js": "function palReports(q) { return rptCardOn(q); }"}, lazy) == {("entity.js", "rptCardOn")}
    assert not _early_calls({"entity.js": "uiRequire('reports').then(() => rptCardOn(1));"}, lazy)


# Browser names, CSS functions and words of text inside template strings that the pattern also matches.
NOT_OURS = set("""BigInt Number String Symbol atob btoa clearTimeout createImageBitmap cytoscape decodeURIComponent encodeURIComponent
    fetch getComputedStyle isFinite isNaN matchMedia parseFloat parseInt requestAnimationFrame setInterval setTimeout
    beforeDatasetsDraw calc contention destroy diagnose dispose is minmax not page repeat roMax set unescape var""".split())
USED_AS_CALL = re.compile(r"(?:\.\.\.|\$\{|[=(:?,&|!] ?|=> |return |await )(\w+)\(")


def _unknown_calls(files: dict) -> set:
    known = {n for s in files.values() for n in re.findall(r"^(?:async )?(?:function|const|let|class) (\w+)", s, re.M)}
    found = set()
    for name, source in files.items():
        for block in re.split(r"\n(?=\S)(?!\})", COMMENT.sub("", source)):
            for fn in set(USED_AS_CALL.findall(block)) - known - NOT_OURS:
                declared = rf"(?:const|let|function|class) {fn}\b|\b{fn} =>|[(,{{\[]\s*{fn}\s*[,)}}=\]:]"
                if not re.search(declared, block):
                    found.add((name, fn))
    return found


def test_every_called_function_exists():
    files = {f.name: f.read_text(encoding="utf-8") for f in (FRONTEND / "js").rglob("*.js") if "worker" not in f.name}
    assert _unknown_calls(files) == set()


def test_checker_finds_the_proposal_regression():
    bad = "function open() {\n  const g = ([v, t]) => ({ ...btn(`x=\"${v}\"`, t) });\n}"
    assert _unknown_calls({"spend_proposal.js": bad}) == {("spend_proposal.js", "btn")}
    assert not _unknown_calls({"a.js": bad, "b.js": "const btn = (a) => a;"})
