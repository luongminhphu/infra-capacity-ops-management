"""The configuration-backup registry must classify every table and every app_settings key (B1)."""
import ast
import pathlib

from app import main as app_main      # importing the app registers every model
from app.config_backup import registry as R
from app.database import Base

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
TABLES = {t.name: t for t in Base.metadata.sorted_tables}

# FK edges that cross the registry boundary on purpose: (child table, parent table) -> reason.
FK_ALLOWED = {
    ("review_items", "systems"): "SET NULL: the review history keeps its rows (system_id becomes NULL)",
    ("owner_proposals", "systems"): "SET NULL: proposals are rebuilt by the owner rules",
    ("system_members", "systems"): "relink: written after systems, by the 'Gán lại VM' step",
    ("system_members", "ci"): "relink: the CI id is re-resolved from the CI's stable key",
    ("iso_action", "ops_incident"): "incident_id is skipped on export (skip_cols): incidents are not in the backup",
    ("spend_file_text", "spend_files"): "CASCADE: extracted text is rebuilt by the text job",
}
# setting-key expressions the scan cannot resolve to a string: (file, source text) -> where the real keys are checked
UNRESOLVED_OK = {
    ("routers/settings.py", "key"): "SettingsUpdate fields, see test_threshold_keys_declared",
    ("owners/rules.py", "list(ATTR_SETTINGS.values())"): "owners.attr.* prefix",
    ("owners/rules.py", "key"): "owners.attr.* prefix (ATTR_SETTINGS values)",
    ("routers/backup.py", "key"): "'backup_' + field, built one line above",
    ("alert_rules.py", "key"): "_row / _put helper body; callers are scanned and give alerts.*",
    ("correlation/engine.py", "key"): "xcheck.rule.* prefix (SETTINGS_PREFIX in the same file)",
    ("baseline/service.py", "key"): "spbm.<vCenter> run state, built one line above (excluded prefix)",
}


def test_every_table_classified_once():
    assert app_main.app
    names = set(TABLES)
    assert not set(R.TABLES) & set(R.EXCLUDED), sorted(set(R.TABLES) & set(R.EXCLUDED))
    missing = names - set(R.TABLES) - set(R.EXCLUDED)
    stale = (set(R.TABLES) | set(R.EXCLUDED)) - names
    assert not missing, f"bảng chưa phân loại trong config_backup/registry.py: {sorted(missing)}"
    assert not stale, f"registry nhắc bảng không còn: {sorted(stale)}"


def test_entries_valid():
    groups = {g for g, _ in R.GROUPS}
    for name, e in R.TABLES.items():
        assert e.group in groups and e.mode in ("replace", "upsert", "relink"), name
        cols = set(TABLES[name].columns.keys())
        assert set(e.skip_cols) <= cols and set(e.natural_key or ()) <= cols, name
        if e.mode == "upsert":
            assert e.natural_key, name
        if e.mode == "relink":
            assert e.ci_col in cols, name
        for c in e.skip_cols:
            col = TABLES[name].columns[c]
            assert col.nullable or col.default is not None or col.server_default is not None, f"{name}.{c} needs a default"
    assert {e.group for e in R.TABLES.values()} == groups
    assert all(R.EXCLUDED.values())


def test_secret_columns():
    assert ("users", "password_hash") in R.SECRET_COLUMNS and len(R.SECRET_COLUMNS) == 6
    for table, col in R.SECRET_COLUMNS:
        assert table in R.TABLES and col in TABLES[table].columns
        assert col not in R.TABLES[table].skip_cols


def test_foreign_keys_closed():
    """Nothing outside a replaced table may depend on it (a restore deletes those rows), and registry tables only
    point at registry tables."""
    for t in TABLES.values():
        for fk in t.foreign_keys:
            child, parent = t.name, fk.column.table.name
            c, p = R.TABLES.get(child), R.TABLES.get(parent)
            bad_in = p is not None and p.mode == "replace" and (c is None or c.mode != "replace")
            bad_out = c is not None and p is None
            if (bad_in or bad_out) and (child, parent) not in FK_ALLOWED:
                raise AssertionError(f"FK {child}.{fk.parent.name} -> {parent}: thêm bảng vào registry hoặc FK_ALLOWED có lý do")
    for edge in FK_ALLOWED:
        assert edge[0] in TABLES and edge[1] in TABLES


# --- app_settings keys -------------------------------------------------------------------------------------
def _consts(tree):
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            out.update({t.id: n.value.value for t in n.targets if isinstance(t, ast.Name)})
    return out


def _resolve(node, consts):
    """Known leading text of a key expression, or None. 'PREFIX + k' and f'alerts.{x}' give 'PREFIX' / 'alerts.'."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = ""
        for part in node.values:        # leading literal / constant pieces; stop at the first dynamic one
            v = part.value if isinstance(part, ast.Constant) else _resolve(part.value, consts) \
                if isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Name) else None
            if v is None:
                return out or None
            out += v
        return out
    if isinstance(node, ast.Name):
        return consts.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _resolve(node.left, consts)
        right = _resolve(node.right, consts)
        return None if left is None else left + (right or "")
    return None


def _is(node, name):
    return isinstance(node, ast.Name) and node.id == name


def _key_exprs(tree, in_alert_rules):
    """Every expression used as an app_settings key: AppSetting(key=…), db.get/merge(AppSetting, …),
    AppSetting.key == / .like() / .in_(), and alert_rules' _row / _put helpers (key is their 2nd argument)."""
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            if _is(f, "AppSetting"):
                yield next((k.value for k in n.keywords if k.arg == "key"), n.args[0] if n.args else None)
            elif n.args and _is(n.args[0], "AppSetting") and len(n.args) > 1:
                yield n.args[1]
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Attribute) and _is(f.value.value, "AppSetting") \
                    and f.value.attr == "key" and n.args:
                yield n.args[0]
            elif (_is(f, "_row") or _is(f, "_put")) and in_alert_rules:
                yield n.args[1]
        elif isinstance(n, ast.Compare) and isinstance(n.left, ast.Attribute) and _is(n.left.value, "AppSetting") \
                and n.left.attr == "key":
            yield n.comparators[0]


def _scan():
    found, unresolved = set(), set()
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "AppSetting" not in text or path.name == "models.py" and path.parent == APP:
            continue
        tree = ast.parse(text)
        consts = _consts(tree)
        for expr in _key_exprs(tree, path.name == "alert_rules.py"):
            v = None if expr is None else _resolve(expr, consts)
            if v is None:
                unresolved.add((path.relative_to(APP).as_posix(), ast.unparse(expr)))
            else:
                found.add(v.rstrip("%"))
    return found, unresolved


def test_settings_keys_classified():
    found, unresolved = _scan()
    every = R.SETTINGS_PREFIXES + R.SETTINGS_EXACT_KEYS + R.SETTINGS_EXCLUDED_PREFIXES
    bad = sorted(k for k in found if R.setting_saved(k) is None and not any(p.startswith(k) for p in every))
    assert not bad, f"khoá app_settings chưa khai trong registry: {bad}"
    assert {"spend.state.", "blob.check", "itsm.parser_version", "alerts.", "backup_"} <= found
    assert unresolved <= set(UNRESOLVED_OK), sorted(unresolved - set(UNRESOLVED_OK))


def test_threshold_keys_declared():
    from app.schemas import SettingsUpdate
    assert set(SettingsUpdate.model_fields) <= set(R.SETTINGS_EXACT_KEYS)
    from app.owners.rules import ATTR_SETTINGS
    assert all(R.setting_saved(k) for k in ATTR_SETTINGS.values())
    assert R.setting_saved("spend.threshold") is True and R.setting_saved("spend.state.reminder") is False
    assert R.setting_saved("blob.check") is False and R.setting_saved("backup_schedule_mode") is True
    assert R.setting_saved("nope.x") is None
