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
# menu entries: (key, address base, tabs source)
ENTRIES = [(k, base or k, tabs) for k, base, tabs in re.findall(
    r"key: '([a-z0-9-]+)', label: '[^']*', icon: '[^']*',(?: base: '([a-z]+)',)?(?: parent: '[^']*',)? tabs: \[(.*?)\] \}", MENU_SRC, re.S)]
PATHS = {f"{base}/{slug}" if slug else base for _k, base, tabs in ENTRIES for slug in re.findall(r"\['[a-z0-9-]+', '([a-z0-9-]*)', '", tabs)}
ALIASES = set(re.findall(r"'([a-z0-9/-]+)': '", ALIAS_SRC))
VALID = PAGE_IDS | PATHS | ALIASES
OUTSIDE_MENU = {"owner/review", "login"}                  # owner portal routes handled by owner_portal.js

APP = ROOT.parent / "backend" / "app"
SOURCES = sorted(p for p in (ROOT / "js").rglob("*.js")) + [ROOT / "index.html"] + sorted(APP.rglob("*.py"))
# Links to fix in the files another change is editing (T-03); remove entries as they are repaired.
KNOWN_DEAD: set = set()


def _links():
    nav, hashes = [], []
    for f in SOURCES:
        text = f.read_text(encoding="utf-8")
        rel = f.relative_to(ROOT.parent).as_posix()
        if f.suffix != ".py":
            nav += [(rel, m) for m in re.findall(r'data-nav-link="([^"$]+)"', text)]
        for m in re.finditer(r"#/([a-z0-9][a-z0-9/-]*)(?=[?'\"`)\s<&]|$)", text):
            if f.suffix == ".py" and m.group(1) in {"owner", "owner/review"}:      # owner portal routes (owner_portal.js)
                continue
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


# Every MENU path before the 12/12/2026 rebalance (P1b) -> page id it opened. Old links (e-mail, bookmarks) must keep working.
OLD_PATHS = {
    "home": "home",
    "home/leader": "executive",
    "home/kpi": "kpi",
    "home/agenda": "agenda",
    "capacity": "dashboard",
    "capacity/compliance": "compliance",
    "capacity/trends": "history",
    "capacity/contention": "cap-contention",
    "health": "infra-ds",
    "health/snapshots": "infra-snap",
    "health/alarms": "infra-alarm",
    "health/storage": "infra-storage",
    "health/path": "infra-path",
    "health/hosts": "infra-health",
    "health/servers": "hardware",
    "health/endpoint": "infra-endpoint",
    "backup": "bk-overview",
    "backup/clients": "bk-clients",
    "backup/jobs": "bk-jobs",
    "backup/diagnose": "bk-diagnose",
    "backup/appliance": "bk-appliance",
    "backup/schedule": "bk-schedule",
    "backup/coverage": "bk-coverage",
    "backup/size": "bk-size",
    "backup/storage": "bk-storage",
    "backup/whatif": "bk-whatif",
    "backup/dr": "bk-dr",
    "incidents": "incidents",
    "incidents/changes": "changes",
    "incidents/prechange": "prechange",
    "incidents/maintenance": "maintenance",
    "incidents/sla": "sla",
    "security": "infra-config",
    "security/lifecycle": "infra-lifecycle",
    "security/rollout": "ops-rollout",
    "security/access": "security-access",
    "conform": "ops-conform",
    "conform/ransomware": "conform-ransomware",
    "simulate": "whatif",
    "simulate/planning": "planning",
    "simulate/sizing": "sizing",
    "simulate/outage": "outage",
    "demand": "itsm-requests",
    "demand/annual": "itsm-annual",
    "demand/plan": "itsm-plan",
    "demand/provision": "itsm-provision",
    "license": "lic-assess",
    "license/whatif": "lic-whatif",
    "license/snapshots": "lic-snapshots",
    "assets": "inventory",
    "assets/summary": "assets-summary",
    "assets/hardware": "lic-hardware",
    "assets/os": "lic-os",
    "assets/dc": "dc-assets",
    "assets/racks": "assets-racks",
    "assets/xcheck": "assets-xcheck",
    "assets/ip": "assets-ip",
    "owners": "systems",
    "owners/unowned": "systems-unowned",
    "owners/showback": "systems-showback",
    "owners/reclaim": "systems-reclaim",
    "budget": "spend-overview",
    "budget/opex": "spend-opex",
    "budget/capex": "spend-capex",
    "budget/plan": "spend-plan",
    "procure": "spend-vendors",
    "procure/quotes": "spend-quotes",
    "procure/layouts": "spend-quote-layouts",
    "procure/proposals": "spend-proposals",
    "procure/renovations": "spend-renovations",
    "solution": "bom",
    "solution/quotes": "sol-quotes",
    "solution/cases": "sol-cases",
    "contracts": "spend-contracts",
    "contracts/payments": "spend-payments",
    "docbundles": "spend-docs",
    "docs": "reports",
    "docs/archive": "report-archive",
    "settings": "settings",
    "settings/backup": "bk-config",
    "settings/alerts": "set-alerts",
    "settings/spend": "set-spend",
    "settings/sources": "set-sources",
    "settings/xcheck": "set-xcheck",
    "settings/features": "set-features",
    "settings/ai": "set-ai",
    "settings/retention": "set-retention",
    "settings/cfgbackup": "set-backup",
    "settings/owners": "set-owners",
    "settings/reviews": "set-reviews",
    "settings/users": "set-users",
    "settings/auth": "set-auth",
    "settings/brand": "set-brand",
    "settings/api": "sys-api",
}


def _menu_paths():
    paths = {}
    assert len(ENTRIES) == MENU_SRC.count("{ key: '")
    for _key, base, tabs in ENTRIES:
        for page_id, slug in re.findall(r"\['([a-z0-9-]+)', '([a-z0-9-]*)', '", tabs):
            path = f"{base}/{slug}" if slug else base
            assert path not in paths, path
            paths[path] = page_id
    return paths


def test_old_menu_paths_still_resolve():
    now, alias = _menu_paths(), dict(re.findall(r"'([a-z0-9/-]+)': '([a-z0-9-]+)'", ALIAS_SRC))
    lost = {p: i for p, i in OLD_PATHS.items() if (now.get(p) or alias.get(p)) != i}
    assert not lost, f"old path no longer opens its page: {lost}"
    assert {"conform", "conform/ransomware", "security/rollout", "health/endpoint", "docbundles"} <= set(alias)


def test_aliases_do_not_shadow_menu_paths():
    """PATH_PAGE wins over PATH_ALIASES in app.js, so an alias equal to a real path is dead code."""
    assert not sorted(set(_menu_paths()) & ALIASES)


def test_every_menu_entry_has_2_to_8_tabs():
    for key, _base, tabs in ENTRIES:
        assert 2 <= len(re.findall(r"\['[a-z0-9-]+', '[a-z0-9-]*', '", tabs)) <= 8, key


# Addresses before the 23/12/2026 split (LY): Backup & DR → Backup + Kho backup & DR, Cài đặt → four entries. None may change.
BEFORE_SPLIT = {
    "backup": "bk-overview", "backup/clients": "bk-clients", "backup/jobs": "bk-jobs", "backup/diagnose": "bk-diagnose", "backup/appliance": "bk-appliance",
    "backup/schedule": "bk-schedule", "backup/coverage": "bk-coverage", "backup/size": "bk-size", "backup/storage": "bk-storage", "backup/whatif": "bk-whatif",
    "backup/dr": "bk-dr", "settings": "settings", "settings/backup": "bk-config", "settings/alerts": "set-alerts", "settings/spend": "set-spend",
    "settings/sources": "set-sources", "settings/xcheck": "set-xcheck", "settings/features": "set-features", "settings/ai": "set-ai",
    "settings/retention": "set-retention", "settings/cfgbackup": "set-backup", "settings/owners": "set-owners", "settings/reviews": "set-reviews",
    "settings/users": "set-users", "settings/auth": "set-auth", "settings/brand": "set-brand", "settings/api": "sys-api",
}


def test_split_entries_keep_their_addresses():
    now = {p: i for p, i in _menu_paths().items() if p.split("/")[0] in {"backup", "settings"}}
    assert now == BEFORE_SPLIT


def test_feature_gated_tabs_do_not_leave_an_entry_of_other_features():
    """Turning a feature off hides its tabs; an entry must not be left holding tabs of an unrelated purpose (P1b F1).
    Tabs of one entry share one feature (or none), except these two historical mixes."""
    feat = {m.group(1): m.group(2) for m in re.finditer(r"\{ id: '([a-z0-9-]+)'(?:, area: (?:'[^']*'|\[[^\]]*\]|\{[^}]*\}))?(?:, feature: '(\w+)')?", PAGES_SRC)}
    for key, _base, tabs in ENTRIES:
        ids = re.findall(r"\['([a-z0-9-]+)', '[a-z0-9-]*', '", tabs)
        assert len({feat.get(i) for i in ids}) == 1 or key in {"simulate", "settings"}, key
