"""Import rules that keep the modules apart (docs: .vibe/HISTORY.md OPT)."""
import ast
import asyncio
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def _imports(path: Path) -> set:
    """Modules of the app a file imports, lazy imports included: {"sources", "routers.spend_capex", …}."""
    pkg = path.relative_to(APP).parent.parts
    out = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom) and n.level:
            base = ".".join([*pkg[:len(pkg) - n.level + 1], *(n.module or "").split(".")]).strip(".")
            out |= {base} | {f"{base}.{a.name}".strip(".") for a in n.names}
    return out


def test_only_main_and_routers_import_routers():
    wrong = [f"{p.relative_to(APP)} → {m}" for p in APP.rglob("*.py") if p.name != "main.py" and "routers" not in p.relative_to(APP).parts
             for m in _imports(p) if m.split(".")[0] == "routers"]
    assert not wrong, "move the shared logic out of the router: " + "; ".join(wrong)


def test_low_level_modules_stay_low():
    """These two edges tied 100 more modules into one import cycle."""
    assert "observability" not in _imports(APP / "sources.py")
    assert not [m for m in _imports(APP / "leader.py") if m.startswith("collectors")]


def test_round_steps_keep_their_order_and_survive_a_failure(monkeypatch):
    from app import leader
    from app.collectors import scheduler
    steps = scheduler._round_steps()
    names = [s[0] for s in steps]
    assert names == ["dr", "reviews", "anomaly", "alerts", "dbsize", "retention", "metrics", "score", "kpi", "reclaim", "monthly",
                     "weekly-digest", "tls", "blob", "filetext"]
    monkeypatch.setattr(leader, "is_leader", lambda: True)
    ran, beats = [], []

    def fake(job):
        def step():
            ran.append(job)
            if job == "dr":
                raise RuntimeError("boom")
            return {"job": job}
        return step
    done = asyncio.run(scheduler._run_steps([(j, fake(j), none) for j, _fn, none in steps], lambda: beats.append(1)))
    assert ran == names and len(beats) == len(names)
    assert done["dr"] is None and done["alerts"] == {"job": "alerts"}


def test_leader_reads_the_job_loop_heartbeat(monkeypatch):
    from app import leader
    from app.collectors import scheduler
    monkeypatch.setattr(scheduler, "_heartbeat", {"at": None, "interval": None, "rounds": 0})
    assert leader._jobs_alive() is True                                       # not started yet: may lead
    monkeypatch.setattr(scheduler, "_heartbeat", {"at": -1e9, "interval": 300, "rounds": 1})
    assert leader._jobs_alive() is False
