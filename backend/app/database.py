from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from .config import get_settings

settings = get_settings()

def _engine_args(s) -> dict:
    """Pool sized from settings; on PostgreSQL: fail fast when the server is unreachable (connect timeout), notice a
    dead peer within ~1 minute (TCP keepalive — a dead node no longer keeps the leader lock for hours), and cut runaway
    statements / transactions left open (statement / idle-in-transaction timeouts). Migrations lift the statement
    timeout for their own connection (CREATE INDEX CONCURRENTLY can be long)."""
    if not s.database_url.startswith("postgresql"):
        return {"pool_pre_ping": True}
    opts = [f"-c statement_timeout={s.db_statement_timeout_s * 1000}",
            f"-c idle_in_transaction_session_timeout={s.db_idle_in_transaction_timeout_s * 1000}"]
    return {"pool_pre_ping": True, "pool_size": s.db_pool_size, "max_overflow": s.db_max_overflow,
            "pool_timeout": s.db_pool_timeout, "pool_recycle": 1800,
            "executemany_mode": "values_plus_batch",                 # bulk UPDATE / INSERT in pages, not one round trip per row
            "connect_args": {"connect_timeout": 5, "keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10,
                             "keepalives_count": 3, "options": " ".join(opts)}}


engine = create_engine(settings.database_url, **_engine_args(settings))
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def ensure_schema() -> None:
    """create_all() plus tiny additive migrations for columns introduced after
    the first release (SQLAlchemy's create_all never alters existing tables).
    Safe to call on every start — each ALTER runs only when the column is
    missing, on both SQLite and PostgreSQL."""
    import logging
    import time

    from sqlalchemy import inspect, text
    from sqlalchemy.exc import IntegrityError, ProgrammingError

    # Two app processes starting at once on an empty database (e.g. old and new pod
    # during a rollout) race on CREATE TABLE; the loser sees "already exists" —
    # wait briefly and retry: create_all skips tables that now exist.
    for attempt in range(5):
        try:
            Base.metadata.create_all(bind=engine)
            break
        except (IntegrityError, ProgrammingError):
            if attempt == 4:
                raise
            time.sleep(2)
    additive = {
        "maint_window": [("series_id", "VARCHAR(36)")],
        "iso_action": [("self_checked_on", "DATE")],
        "iso_action_log": [("self_check", "BOOLEAN NOT NULL DEFAULT FALSE")],
        "controlled_document": [("signers", "VARCHAR(255)")],
        "vc_access_state": [("reads", "TEXT")],
        "ds_scan_state": [("skipped_dirs", "INTEGER")],
        "std_agent_host": [("match_candidates", "TEXT")],
        "data_sources": [("credential_expires", "DATE")],
        "spend_files": [("blob_backend", "VARCHAR(8)")],
        "opex_items": [("import_batch", "VARCHAR(32)")],
        "capex_projects": [("import_batch", "VARCHAR(32)")],
        "report_archive": [("export_id", "VARCHAR(40)"), ("storage_key", "VARCHAR(80)"), ("blob_backend", "VARCHAR(8)")],
        "monthly_report_run": [("storage_key", "VARCHAR(80)"), ("blob_backend", "VARCHAR(8)"), ("sha256", "VARCHAR(64)")],
        "monthly_report_config": [("holidays", "TEXT"), ("weekly_enabled", "BOOLEAN NOT NULL DEFAULT FALSE"),
                                  ("weekly_dry_run", "BOOLEAN NOT NULL DEFAULT TRUE")],
        "vm_snapshots": [
            ("instance_uuid", "VARCHAR(64)"),
            ("guest_id", "VARCHAR(64)"), ("guest_full_name", "VARCHAR(255)"),
            ("tools_guest_full_name", "VARCHAR(255)"), ("tools_guest_family", "VARCHAR(64)"),
            ("tools_status", "VARCHAR(32)"), ("guest_hostname", "VARCHAR(255)"),
            ("folder_path", "VARCHAR(512)"), ("resource_pool", "VARCHAR(255)"), ("custom_attrs", "TEXT"), ("ds_count", "INTEGER"),
            ("cpu_busy_pct", "FLOAT"), ("cpu_peak_pct", "FLOAT"), ("cpu_days", "INTEGER"), ("cpu_hold", "VARCHAR(300)"),
        ],
        "contention_state": [("limited_pct", "FLOAT"), ("active_mb", "FLOAT"), ("drop_pct", "FLOAT"), ("drop_polls", "INTEGER"),
                             ("cpu_pct", "FLOAT"), ("luns", "TEXT"), ("hot_since", "TIMESTAMP")],
        "vm_cpu_day": [("hot_slots", "BIGINT"), ("held", "INTEGER")],
        "reclaim_item": [("perf", "TEXT")],
        "host_snapshots": [
            ("vendor", "VARCHAR(128)"), ("model", "VARCHAR(128)"), ("esxi_version", "VARCHAR(64)"),
            ("esxi_build", "VARCHAR(64)"), ("cpu_model", "VARCHAR(255)"), ("cpu_sockets", "INTEGER"),
            ("cpu_threads", "INTEGER"), ("cluster_ha", "BOOLEAN"), ("cluster_drs", "BOOLEAN"),
            ("serial", "VARCHAR(64)"), ("hw_uuid", "VARCHAR(64)"),
        ],
        "license_entitlements": [
            ("kind", "VARCHAR(16) NOT NULL DEFAULT 'owned'"), ("unit_price_minor", "BIGINT"),
        ],
        "spend_vendors": [
            ("short_name", "VARCHAR(64)"), ("aliases", "TEXT"), ("address", "VARCHAR(500)"),
            ("contact_name", "VARCHAR(128)"), ("contact_email", "VARCHAR(255)"), ("contact_phone", "VARCHAR(64)"),
            ("website", "VARCHAR(255)"), ("tags", "VARCHAR(500)"), ("notes", "TEXT"),
            ("status", "VARCHAR(12) DEFAULT 'active'"), ("status_reason", "VARCHAR(500)"),
        ],
        "quote_requests": [("renovation_project_id", "INTEGER REFERENCES renovation_projects(id)"),
                           ("ai_summary", "TEXT"), ("ai_summary_at", "TIMESTAMP"), ("ai_summary_by", "VARCHAR(255)"),
                           ("opex_id", "INTEGER REFERENCES opex_items(id) ON DELETE RESTRICT")],
        "renovation_projects": [("kind", "VARCHAR(12) NOT NULL DEFAULT 'renovation'"), ("scale_json", "TEXT"),
                                ("manual_estimate", "BIGINT"), ("manual_awarded", "BIGINT"), ("manual_actual", "BIGINT"),
                                ("phase", "VARCHAR(10) NOT NULL DEFAULT 'init'")],
        "doc_items": [("project_id", "INTEGER REFERENCES renovation_projects(id)")],
        "doc_links": [("opex_id", "INTEGER REFERENCES opex_items(id) ON DELETE CASCADE")],
        "proposals": [("quote_request_id", "INTEGER REFERENCES quote_requests(id)"), ("approved_at", "TIMESTAMP"),
                      ("approved_by", "VARCHAR(255)"), ("imported", "BOOLEAN DEFAULT FALSE"), ("reject_reason", "VARCHAR(500)")],
        "spend_notify_channels": [("ops_alerts", "BOOLEAN DEFAULT FALSE"), ("ops_min_level", "VARCHAR(8)"), ("chat_id", "VARCHAR(64)")],
        "budget_plan_lines": [("detail", "VARCHAR(1000)"), ("plan_assets", "TEXT"), ("l8_code", "VARCHAR(255)"),
                              ("fad_group", "VARCHAR(255)"), ("fad_order", "INTEGER")],
        "dc_rack": [("cage_id", "INTEGER REFERENCES dc_cage(id) ON DELETE SET NULL"), ("grid_row", "INTEGER"),
                    ("grid_col", "INTEGER"), ("site_id", "INTEGER REFERENCES dc_site(id)"),
                    ("feed_mode", "VARCHAR(8) NOT NULL DEFAULT '2n'"), ("max_kg", "INTEGER"),
                    ("checked_at", "TIMESTAMP"), ("checked_by", "VARCHAR(255)"), ("check_total", "INTEGER"), ("check_found", "INTEGER"),
                    ("check_extra", "INTEGER")],
        "dc_rack_item": [("power_w", "INTEGER"), ("feed", "VARCHAR(2)"), ("weight_kg", "INTEGER"), ("partner", "VARCHAR(128)")],
        "dc_assets": [("disposed_on", "DATE"), ("exit_kind", "VARCHAR(16)"), ("wiped_on", "DATE"), ("wipe_method", "VARCHAR(16)"), ("wipe_ref", "VARCHAR(255)"),
                      ("rack_id", "INTEGER REFERENCES dc_rack(id) ON DELETE SET NULL"), ("u_start", "INTEGER"),
                      ("u_height", "INTEGER"), ("power_w", "INTEGER"), ("face", "VARCHAR(8)"),
                      ("feed", "VARCHAR(2)"), ("parent_id", "INTEGER REFERENCES dc_assets(id) ON DELETE SET NULL"),
                      ("site_id", "INTEGER REFERENCES dc_site(id) ON DELETE SET NULL"),
                      ("vendor_id", "INTEGER REFERENCES spend_vendors(id) ON DELETE SET NULL"),
                      ("slot", "VARCHAR(32)"), ("kind", "VARCHAR(8)"), ("asset_tag_prev", "VARCHAR(64)"),
                      ("suggest_dismissed", "TEXT")],
        "ops_alert_state": [("source", "VARCHAR(16)"), ("sent_channels", "TEXT")],
        "spend_ai_config": [("tasks_json", "TEXT"), ("mask_names", "BOOLEAN DEFAULT TRUE"), ("budget_usd", "INTEGER DEFAULT 100"),
                            ("alert_usd", "INTEGER DEFAULT 50"), ("alert_month", "VARCHAR(7)"), ("rate_per_hour", "INTEGER DEFAULT 30"),
                            ("reserved_micros", "BIGINT DEFAULT 0"), ("reserved_at", "TIMESTAMP")],
        "quotation_lines": [("cost_group_id", "INTEGER REFERENCES renovation_cost_groups(id) ON DELETE SET NULL"),
                            ("vat_pct", "NUMERIC(5, 2)"), ("vat_amount", "NUMERIC(18, 2)"), ("sets", "NUMERIC(10, 3)"),
                            ("raw_type", "VARCHAR(8)"), ("seq_label", "VARCHAR(16)")],
        "contracts": [("value_amount", "BIGINT"), ("value_note", "VARCHAR(255)")],
        "quotations": [("layout", "VARCHAR(120)"), ("layout_sig", "VARCHAR(32)")],
        "datastore_states": [("backing", "TEXT"), ("hosts", "TEXT")],
        "storage_volume_states": [("latency_read_ms", "FLOAT"), ("latency_write_ms", "FLOAT"), ("latency_ms", "FLOAT"),
                                  ("san_ms", "FLOAT"), ("qos_ms", "FLOAT"), ("iops", "FLOAT"), ("mbps", "FLOAT")],
        "net_iface": [("portgroup", "VARCHAR(255)"), ("vswitch", "VARCHAR(255)"), ("vlan_type", "VARCHAR(8)"), ("vlan_id", "INTEGER"), ("vlan", "TEXT"), ("connected", "BOOLEAN"), ("mtu", "INTEGER"), ("services", "VARCHAR(64)")],
        "vm_datastore_state": [("iops", "FLOAT"), ("mbps", "FLOAT"), ("latency_ms", "FLOAT")],
        "app_logs": [("request_id", "VARCHAR(64)"), ("pod", "VARCHAR(64)")],
        "ops_incident": [("flap_sent_channels", "TEXT"), ("security", "BOOLEAN NOT NULL DEFAULT FALSE"), ("root_cause", "TEXT"), ("lessons", "TEXT")],
        "ai_runs": [("cost_usd_micros", "BIGINT"), ("request_id", "VARCHAR(64)"), ("prompt_version", "VARCHAR(32)"), ("feedback", "VARCHAR(4)")],
        "vc_alarm_states": [("entity_moid", "VARCHAR(64)"), ("vim_type", "VARCHAR(32)"), ("vc_uuid", "VARCHAR(64)")],
        "systems": [("deputy_name", "VARCHAR(128)"), ("support_emails", "TEXT"), ("support_name", "VARCHAR(128)"),
                    ("support_contact", "VARCHAR(255)")],
        "hw_source_state": [("inventory_at", "TIMESTAMP"), ("warranty_at", "TIMESTAMP"), ("alert_cursor", "TIMESTAMP"), ("power_at", "TIMESTAMP"),
                            ("baseline_configured", "BOOLEAN"), ("last_warning", "TEXT")],
        "hw_warranty": [("ship_date", "DATE")],
        "hw_power_state": [("current_w", "FLOAT"), ("peak_at", "TIMESTAMP"), ("since_at", "TIMESTAMP")],
        "backup_image": [("storage_units", "TEXT")],
        "backup_storage_snapshots": [("volumes_json", "TEXT")],
        "outage_storage_unit": [("disk_pool", "VARCHAR(255)")],
        "ep_source_state": [("software_at", "TIMESTAMP"), ("software_note", "TEXT")],
        "zbx_source_state": [("metrics_at", "TIMESTAMP"), ("trend_at", "TIMESTAMP"), ("metrics_note", "TEXT"), ("devices_at", "TIMESTAMP"), ("devices_note", "TEXT")],
        "itsm_source_state": [("templates", "TEXT")],
        "itsm_request": [("unknown_labels", "TEXT"), ("reviewed_hash", "VARCHAR(64)")],
        "itsm_label_map": [("template", "VARCHAR(255) NOT NULL DEFAULT ''"), ("status", "VARCHAR(16) NOT NULL DEFAULT 'approved'"),
                           ("source", "VARCHAR(16) NOT NULL DEFAULT 'manual'"), ("evidence", "INTEGER")],
        "itsm_request_line": [("ip", "VARCHAR(255)"), ("subnet", "VARCHAR(255)"), ("backup_policy", "VARCHAR(255)"),
                              ("monitoring", "VARCHAR(255)"), ("note", "VARCHAR(1000)")],
        "review_campaigns": [("batched", "BOOLEAN NOT NULL DEFAULT FALSE"),
                             ("parent_id", "INTEGER REFERENCES review_campaigns(id) ON DELETE CASCADE")],
        "review_items": [("action_date", "DATE"), ("new_vcpu", "INTEGER"), ("new_ram_gb", "INTEGER"),
                         ("transfer_to", "VARCHAR(255)"), ("resolved_at", "TIMESTAMP"), ("resolved_by", "VARCHAR(255)")],
        "users": [
            ("auth_source", "VARCHAR(16) NOT NULL DEFAULT 'local'"), ("external_id", "VARCHAR(64)"),
            ("email", "VARCHAR(255)"), ("last_login_at", "TIMESTAMP"),
            ("is_admin", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("spend_role", "VARCHAR(16) NOT NULL DEFAULT 'none'"), ("spend_role_source", "VARCHAR(8)"),
            ("owner_admin", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("access_scope", "VARCHAR(8) NOT NULL DEFAULT 'full'"),
            ("session_version", "INTEGER NOT NULL DEFAULT 0"), ("disabled_at", "TIMESTAMP"),
            ("app_role", "VARCHAR(16) NOT NULL DEFAULT 'engineer'"), ("app_role_source", "VARCHAR(8)"),
        ],
    }
    indexed = {"instance_uuid", "external_id", "renovation_project_id", "quote_request_id"}
    pg = engine.dialect.name == "postgresql"
    with engine.begin() as conn:
        if pg:
            conn.execute(text("SET LOCAL statement_timeout = 0"))   # a migration may scan a big table
            # Old and new pod start together during a rollout (rule 4): one migrates at a time (SCH-02),
            # and a DDL waiting behind a long transaction gives up instead of queueing every query
            # behind its lock; the pod then restarts and tries again.
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": MIGRATION_LOCK_KEY})
            conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        insp = inspect(conn)                     # read after the lock: the other pod may just have migrated
        for table, cols in additive.items():
            if table not in insp.get_table_names():
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {'IF NOT EXISTS ' if pg else ''}{name} {ddl}"))
                    if name in indexed:
                        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_{name} ON {table} ({name})"))
        # DAT-10 (money as integers). Release 1 added the integer twins and dual-wrote, release 2 switched
        # reads, release 3 (this code) no longer maps the Float columns at all. While they still exist:
        # copy any row an older pod wrote with only the Float (idempotent), and let rows be inserted without
        # them (ai_runs.cost_usd was NOT NULL). The columns are dropped when DROP_LEGACY_MONEY_COLUMNS=true —
        # set it on the deploy after this release, once no older pod runs (rule 4). SQLite (dev / tests,
        # one process) drops them right away.
        def _cols(t):
            return {c["name"]: c for c in insp.get_columns(t)} if t in insp.get_table_names() else {}
        lic, air = _cols("license_entitlements"), _cols("ai_runs")
        if "unit_price" in lic and "unit_price_minor" in lic:
            conn.execute(text("UPDATE license_entitlements SET unit_price_minor = "
                              "CASE WHEN upper(currency) IN ('VND', 'JPY', 'KRW') THEN ROUND(unit_price) ELSE ROUND(unit_price * 100) END "
                              "WHERE unit_price IS NOT NULL AND unit_price_minor IS NULL"))
        for t, c in (("report_archive", "content"), ("monthly_report_run", "pdf"), ("opex_items", "vendor_id")):
            # bytes may live in the object store; a planned Opex may have no vendor yet (NS-1)
            col = _cols(t).get(c)
            if pg and col and not col.get("nullable", True):
                conn.execute(text(f"ALTER TABLE {t} ALTER COLUMN {c} DROP NOT NULL"))
        if "cost_usd" in air and "cost_usd_micros" in air:
            conn.execute(text("UPDATE ai_runs SET cost_usd_micros = ROUND(cost_usd * 1000000) "
                              "WHERE cost_usd IS NOT NULL AND cost_usd_micros IS NULL"))
            if pg and not air["cost_usd"].get("nullable", True):
                conn.execute(text("ALTER TABLE ai_runs ALTER COLUMN cost_usd DROP NOT NULL"))
        rp = _cols("renovation_projects")
        if rp:      # the column was just added above (the inspector cache may not show it yet); projects running before phases existed (idempotent: matches nothing afterwards)
            conn.execute(text("UPDATE renovation_projects SET phase = 'execute' WHERE status = 'executing' AND phase = 'init'"))
            conn.execute(text("UPDATE renovation_projects SET status = 'executing' "
                              "WHERE status = 'planning' AND phase IN ('execute', 'accept', 'handover')"))
        if pg and "floor" in rp and not rp["floor"].get("nullable", True):      # kind = it has no floor
            conn.execute(text("ALTER TABLE renovation_projects ALTER COLUMN floor DROP NOT NULL"))
        if not pg or get_settings().drop_legacy_money_columns:
            for t, c, have in (("license_entitlements", "unit_price", lic), ("ai_runs", "cost_usd", air)):
                if c in have:
                    conn.execute(text(f"ALTER TABLE {t} DROP COLUMN {'IF EXISTS ' if pg else ''}{c}"))
                    logging.getLogger("vco.database").info("DAT-10: dropped legacy Float column %s.%s", t, c)
        # NULL in a flag that has a safe default is read as that default by the code, but backfill it so
        # every reader agrees (SCH-08). Idempotent; matches no row after the first run.
        for table, col, val in (("spend_ai_config", "mask_names", "TRUE"), ("spend_notify_channels", "ops_alerts", "FALSE"),
                                ("spend_vendors", "status", "'active'")):
            if table in insp.get_table_names() and col in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"UPDATE {table} SET {col} = {val} WHERE {col} IS NULL"))
        # One short name per vendor (used in every comparison / evaluation document and in tờ trình);
        # partial unique index on the lower-cased value works on SQLite and PostgreSQL.
        if "spend_vendors" in insp.get_table_names():
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_spend_vendor_short_name "
                              "ON spend_vendors (lower(short_name)) WHERE short_name IS NOT NULL"))
        # One OS override per VM (by uuid, or by name when the uuid is unknown). COALESCE because
        # NULLs never collide in a unique index. Created only when the existing rows are already
        # unique: duplicates are left for the newest-wins read path, never deleted at startup.
        if "vm_os_overrides" in insp.get_table_names():
            for name, cols, where in (
                ("uq_vm_os_override_uuid", "COALESCE(vcenter_key, ''), instance_uuid", "instance_uuid IS NOT NULL"),
                ("uq_vm_os_override_name", "COALESCE(vcenter_key, ''), vm", "instance_uuid IS NULL"),
            ):
                dup = conn.execute(text(f"SELECT 1 FROM vm_os_overrides WHERE {where} "
                                        f"GROUP BY {cols} HAVING COUNT(*) > 1 LIMIT 1")).first()
                if dup is None:
                    conn.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON vm_os_overrides ({cols}) WHERE {where}"))
                else:
                    logging.getLogger("vco.database").warning(
                        "vm_os_overrides has duplicate rows; %s not created (newest row is used)", name)
        # Entra user principal names can be longer than the original 64-character username column.
        if engine.dialect.name == "postgresql" and "users" in insp.get_table_names():
            col = next((c for c in insp.get_columns("users") if c["name"] == "username"), None)
            if col is not None and getattr(col["type"], "length", None) and col["type"].length < 255:
                conn.execute(text("ALTER TABLE users ALTER COLUMN username TYPE VARCHAR(255)"))
    _post_migrate()


def _post_migrate() -> None:
    """Index / CHECK steps run outside the startup transaction (CREATE INDEX CONCURRENTLY cannot run inside one), on one
    autocommit connection that holds the migration lock at session level. Two pods starting together would otherwise both
    build an index; the second could even drop the first one's build as "invalid" while it is still running. The lock is
    polled with pg_try_advisory_lock: a waiting statement would keep a snapshot open, and CONCURRENTLY waits for those."""
    import time

    from sqlalchemy import text
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        pg = engine.dialect.name == "postgresql"
        if pg:
            conn.execute(text("SET statement_timeout = 0"))       # CREATE INDEX CONCURRENTLY on a big table takes long
            while not conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": MIGRATION_LOCK_KEY}).scalar():
                time.sleep(2)
        try:
            _ensure_indexes(conn)               # no lock_timeout: CONCURRENTLY waits for older transactions, by design
            if pg:
                conn.execute(text("SET lock_timeout = '10s'"))
            _drop_retired_checks(conn)
            _ensure_checks(conn)
            if pg:
                _tune_autovacuum(conn)
        finally:
            if pg:
                conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": MIGRATION_LOCK_KEY})


# "Latest state" tables rewritten every poll round: the default 20 % dead-row threshold lets them bloat between vacuums.
HOT_STATE_TABLES = ("ops_event_open", "contention_state", "cfg_fact_state", "vm_snapshot_states", "datastore_states",
                    "vm_datastore_state", "vnet_switch", "vnet_portgroup", "host_health_states", "host_path_state", "hw_device_state", "hw_component_health", "backup_image_state", "cache_entry",
                    "perf_buckets")


def _tune_autovacuum(conn) -> None:
    """Only where the setting is missing: an ALTER on every start would take a lock on the busiest tables."""
    import logging

    from sqlalchemy import text
    todo = [t for (t,) in conn.execute(text(
        "SELECT relname FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace AND relname = ANY(:t) "
        "AND NOT coalesce(reloptions, '{}') @> ARRAY['autovacuum_vacuum_scale_factor=0.02']"), {"t": list(HOT_STATE_TABLES)})]
    for t in todo:
        try:
            conn.execute(text(f"ALTER TABLE {t} SET (autovacuum_vacuum_scale_factor = 0.02, autovacuum_analyze_scale_factor = 0.05)"))
        except Exception:  # noqa: BLE001 — tuning only (e.g. lock_timeout while a pod writes): next start retries
            logging.getLogger(__name__).warning("autovacuum settings not applied to %s", t)


# CHECK constraints replaced by a wider one under a new name (the new one is added by _ensure_checks):
# dropping the old one never breaks a pod of the previous release, whose values the new one still allows.
RETIRED_CHECKS = (("budget_plan_lines", "ck_bpl_source"), ("dc_assets", "ck_dc_asset_decision"),
                  ("budget_plan_lines", "ck_bpl_source_v2"), ("budget_plan_lines", "ck_bpl_source_v3"),
                  ("budget_plan_lines", "ck_bpl_source_v4"), ("budget_plan_lines", "ck_bpl_source_v5"),
                  ("budget_plan_lines", "ck_bpl_source_v6"),
                  ("spend_notify_channels", "ck_notify_kind"),
                  ("spend_notify_channels", "ck_notify_target"),
                  ("xcheck_finding", "ck_xcheck_rule"), ("xcheck_finding", "ck_xcheck_rule_v2"), ("xcheck_finding", "ck_xcheck_rule_v3"), ("xcheck_finding", "ck_xcheck_rule_v4"), ("xcheck_finding", "ck_xcheck_rule_v5"), ("xcheck_finding", "ck_xcheck_rule_v6"), ("xcheck_finding", "ck_xcheck_rule_v7"),
                  ("serial_index", "ck_serial_index_family"), ("serial_index", "ck_serial_index_ref"),
                  ("itsm_label_map", "ck_itsm_label_field"),
                  ("doc_links", "ck_doc_link_one"),       # v2 also counts opex_id
                  ("contracts", "ck_contract_final"),     # v2: signed without Final (old contract archived from its scan)
                  ("itsm_label_map", "uq_itsm_label_map"),       # old UNIQUE(label_norm): replaced by index uq_itsm_label_map_tpl
                  ("dc_rack", "dc_rack_name_key"),               # old UNIQUE(name): replaced by index uq_dc_rack_site_name
                  ("dc_assets", "ck_dc_asset_category"),         # device groups: built-in + app_settings (dc_assets.categories)
                  ("dc_asset_kind", "ck_dc_asset_kind_category"))


RETIRED_GUARDS = {"uq_itsm_label_map": "uq_itsm_label_map_tpl", "dc_rack_name_key": "uq_dc_rack_site_name"}


def _drop_retired_checks(conn) -> None:
    """PostgreSQL only (SQLite keeps the constraint of the table it created: dev / test databases are
    recreated)."""
    if engine.dialect.name != "postgresql":
        return
    from sqlalchemy import inspect, text
    tables = set(inspect(engine).get_table_names())
    for table, name in RETIRED_CHECKS:
        if table not in tables:
            continue
        guard = RETIRED_GUARDS.get(name)       # never leave the table without its replacement unique key
        if guard and not conn.execute(text(
                "SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                "WHERE c.relname = :n AND i.indisvalid AND i.indisunique"), {"n": guard}).first():
            continue
        conn.execute(text(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}"))


MIGRATION_LOCK_KEY = 7_410_316                 # arbitrary constant shared by every ICO pod
# Composite indexes for the hot history queries (audit QRY-03, SCH-05):
# * vm_snapshots: history.py filters vcenter_key = ? AND captured_at >= ? (VM changes window);
# * snapshot_runs: data_access.latest_run_for_key / scheduler._enrich_activity filter vcenter_key,
#   status, source and take the newest finished_at;
# * backup_jobs: purge and job window by server and start time.
BIG_INDEXES = (
    ("ix_vm_snapshots_vc_captured", "vm_snapshots", "vcenter_key, captured_at"),
    ("ix_snapshot_runs_latest", "snapshot_runs", "vcenter_key, status, source, finished_at"),
    ("ix_backup_jobs_nbu_start", "backup_jobs", "nbu_key, start_time"),
)


def _ensure_indexes(conn) -> None:
    """Indexes declared on the models (Index(...), Column(index=True)) plus BIG_INDEXES, created when
    missing — create_all() never adds them to a table that already exists, so old databases drifted
    from new ones (SCH-04).

    PostgreSQL: CREATE INDEX CONCURRENTLY in autocommit mode, outside the startup transaction, so a
    build on a large table never blocks the collector's writes (SCH-03). A build interrupted earlier
    leaves an INVALID index: it is dropped and rebuilt. A unique index that cannot be built because
    of existing duplicates is logged and skipped, never fatal.
    SQLite: plain CREATE INDEX IF NOT EXISTS."""
    import logging

    from sqlalchemy import inspect, text
    from sqlalchemy.schema import CreateIndex

    log = logging.getLogger("vco.database")
    pg = engine.dialect.name == "postgresql"
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    wanted = []                                  # (name, table, sql)
    for name, table, cols in BIG_INDEXES:
        if table in tables:
            wanted.append((name, table, f"CREATE INDEX {{c}}IF NOT EXISTS {name} ON {table} ({cols})"))
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            continue
        have = {i["name"] for i in insp.get_indexes(table.name)}
        for idx in table.indexes:
            if idx.name and idx.name not in have:
                ddl = str(CreateIndex(idx, if_not_exists=True).compile(dialect=engine.dialect))
                wanted.append((idx.name, table.name, ddl.replace("CREATE INDEX ", "CREATE INDEX {c}", 1)
                               .replace("CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX {c}", 1)))
    for name, table, sql in wanted:
        try:
            if pg:
                bad = conn.execute(text("SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                                        "WHERE c.relname = :n AND NOT i.indisvalid"), {"n": name}).first()
                if bad:
                    conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS {name}"))
            conn.execute(text(sql.replace("{c}", "CONCURRENTLY " if pg else "")))
        except Exception as exc:  # noqa: BLE001 — a missing index must not stop the app
            log.warning("Index %s on %s not created (%s); the app works without it, only slower",
                        name, table, type(exc).__name__)


def _ensure_checks(conn) -> None:
    """PostgreSQL only: CHECK constraints declared on the models but missing on a table created by an
    older release (SCH-04). Added NOT VALID (new rows are checked at once, no table scan under lock),
    then VALIDATE; old rows that break it are logged, never fatal. SQLite cannot add constraints to
    an existing table: it keeps the app-level validation."""
    if engine.dialect.name != "postgresql":
        return
    import logging

    from sqlalchemy import CheckConstraint, inspect, text

    log = logging.getLogger("vco.database")
    tables = set(inspect(engine).get_table_names())
    have = {r[0] for r in conn.execute(text("SELECT conname FROM pg_constraint WHERE contype = 'c'"))}
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            continue
        for ck in table.constraints:
            if not isinstance(ck, CheckConstraint) or not ck.name or ck.name in have:
                continue
            expr = str(ck.sqltext.compile(dialect=engine.dialect, compile_kwargs={"literal_binds": True}))
            try:
                conn.execute(text(f'ALTER TABLE {table.name} ADD CONSTRAINT {ck.name} CHECK ({expr}) NOT VALID'))
            except Exception as exc:  # noqa: BLE001
                log.warning("CHECK %s on %s not added (%s)", ck.name, table.name, type(exc).__name__)
                continue
            try:
                conn.execute(text(f"ALTER TABLE {table.name} VALIDATE CONSTRAINT {ck.name}"))
            except Exception as exc:  # noqa: BLE001 — existing rows break it: new rows are still checked
                log.warning("CHECK %s on %s added but old rows do not satisfy it (%s); fix them, then "
                            "ALTER TABLE ... VALIDATE CONSTRAINT", ck.name, table.name, type(exc).__name__)


def get_db():
    """Always Depends(get_db, scope="function"): by default FastAPI closes it only after the client has read the whole response."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
