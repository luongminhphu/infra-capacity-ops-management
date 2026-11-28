"""Static check of in-app links: every `data-nav-link="<id>"` is a page id and every fixed `#/<entry>[/<tab>]` string
in the frontend is a route app.js can open (page id, MENU path or PATH_ALIASES key). Dynamic strings (`${…}`) are skipped."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "frontend"
ROUTES = (ROOT / "js" / "routes.js").read_text(encoding="utf-8")

PAGES_SRC = ROUTES[ROUTES.index("const PAGES = ["):ROUTES.index("const MENU = [")]
MENU_SRC = ROUTES[ROUTES.index("const MENU = ["):ROUTES.index("const PATH_ALIASES")]
ALIAS_SRC = ROUTES[ROUTES.index("const PATH_ALIASES"):ROUTES.index("const callIf")]

PAGE_IDS = set(re.findall(r"^\s{4}\{ id: '([a-z0-9-]+)'", PAGES_SRC, re.M))
PATHS = set()
for key, tabs in re.findall(r"key: '([a-z0-9-]+)', label: '[^']*', icon: '[^']*', tabs: \[(.*?)\] \}", MENU_SRC, re.S):
    PATHS |= {f"{key}/{slug}" if slug else key for slug in re.findall(r"\['[a-z0-9-]+', '([a-z0-9-]*)', '", tabs)}
ALIASES = set(re.findall(r"'([a-z0-9/-]+)': '", ALIAS_SRC))
VALID = PAGE_IDS | PATHS | ALIASES
OUTSIDE_MENU = {"owner/review", "login"}                  # owner portal routes handled by owner_portal.js

SOURCES = sorted(p for p in (ROOT / "js").rglob("*.js")) + [ROOT / "index.html"]
# Links to fix in the files another change is editing (T-03); remove entries as they are repaired.
KNOWN_DEAD: set = set()


def _links():
    nav, hashes = [], []
    for f in SOURCES:
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(ROOT).as_posix()
        nav += [(rel, m) for m in re.findall(r'data-nav-link="([^"$]+)"', text)]
        for m in re.finditer(r"#/([a-z0-9][a-z0-9/-]*)(?=[?'\"`)\s<&]|$)", text):
            if text[m.end():m.end() + 1] != "$":
                hashes.append((rel, m.group(1).rstrip("/")))
    return nav, hashes


def test_routes_parsed():
    assert {"home", "infra-ds", "bk-jobs"} <= PAGE_IDS and "backup/jobs" in PATHS and "health/config" in ALIASES


def test_nav_links_are_page_ids():
    dead = sorted({f"{f}: {i}" for f, i in _links()[0] if i not in PAGE_IDS} - KNOWN_DEAD)
    assert not dead, f"data-nav-link to an unknown page id: {dead}"


def test_hash_routes_exist():
    dead = sorted({f"{f}: #/{r}" for f, r in _links()[1]
                   if r not in VALID and not any(r == o or r.startswith(o + "/") for o in OUTSIDE_MENU)} - KNOWN_DEAD)
    assert not dead, f"#/ link to a route that does not exist: {dead}"
