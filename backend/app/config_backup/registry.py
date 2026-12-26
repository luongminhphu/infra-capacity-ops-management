"""The one place that says which tables / app_settings keys are in a configuration backup, in which group and
how they are written back. tests/test_config_backup_registry.py fails when a new table or setting key is not
classified here (rule: a table is either in TABLES or in EXCLUDED, never both).

Modes (restore, all inside one transaction, ids kept):
  replace  delete every row, insert the file's rows (parents first, children deleted first)
  upsert   match on `natural_key`, never delete (users: a restore must not lock the operator out)
  relink   rows that point at a CI (VM); the CI ids of another install differ, so they are exported by the CI's
           stable key and written by the separate "Gán lại VM" step (`ci_col` = the column that holds the CI id)
"""
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from .. import secrets_box

CHUNK = 500       # rows per IN list / executemany batch

# (key, Vietnamese label) in display order
GROUPS: Tuple[Tuple[str, str], ...] = (
    ("settings", "Cài đặt hệ thống"),
    ("sources", "Nguồn dữ liệu"),
    ("classify", "Phân loại & quy tắc"),
    ("users", "Tài khoản & quyền"),
    ("spend", "Chi phí & Hợp đồng"),
)


@dataclass(frozen=True)
class Entry:
    group: str
    mode: str = "replace"
    natural_key: Optional[Tuple[str, ...]] = None    # upsert match columns
    skip_cols: Tuple[str, ...] = ()                  # run-state columns: not exported, left at their default
    where: Optional[str] = None                      # SQL condition: only these rows are exported
    filtered: bool = False                           # app_settings: only keys of SETTINGS_PREFIXES / SETTINGS_EXACT_KEYS
    ci_col: Optional[str] = None                     # relink: column holding the CI id
    note: str = ""


def _g(group: str, names: str, **kw) -> Dict[str, Entry]:
    return {n: Entry(group, **kw) for n in names.split()}


TABLES: Dict[str, Entry] = {
    **_g("settings", "monthly_report_config spend_smtp_config report_logo controlled_document"),
    "app_settings": Entry("settings", filtered=True, note="chỉ khoá thuộc SETTINGS_PREFIXES / SETTINGS_EXACT_KEYS"),
    "spend_ai_config": Entry("settings", skip_cols=("reserved_micros", "reserved_at", "alert_month"),
                             note="giữ chỗ ngân sách + tháng đã cảnh báo là trạng thái chạy"),
    "license_rule_sets": Entry("settings", "upsert", ("product", "key", "version"), note="có bản seed khi khởi động"),
    "data_sources": Entry("sources", skip_cols=("last_test_at", "last_test_ok", "last_test_message")),
    **_g("classify", "systems owner_rules owner_mail_templates owner_sequences cfg_rule cfg_exception lifecycle_eogs "
                     "vmsa_advisory showback_price ep_vm_pin serial_alias itsm_label_map itsm_project_map "
                     "vm_os_overrides backup_scope_rules backup_schedule_rules outage_site outage_site_member "
                     "outage_storage_unit spend_notify_channels import_mappings restore_drill vc_perm_review iso_document iso_task iso_task_log iso_action_log"),
    "iso_action": Entry("classify", skip_cols=("incident_id", "done_by_id"), note="sự cố và id tài khoản không theo sang máy khác nên bỏ"),
    "xcheck_finding": Entry("classify", "upsert", ("code",), where="state = 'ignored'", skip_cols=("ci_id",),
                            note="chỉ quyết định bỏ qua, ghép theo mã; mục còn lại do vòng đối soát tự dựng lại"),
    "system_members": Entry("classify", "relink", ci_col="ci_id", where="source = 'manual'",
                            note="chỉ dòng gán tay; gán tự động do bộ quy tắc dựng lại"),
    "std_agent_exemption": Entry("classify", "relink", ci_col="ci_id"),
    "maint_window": Entry("classify", "relink", ci_col="scope_id", note="scope_id là id CI chỉ khi scope = 'ci'"),
    "dc_asset_kind": Entry("spend", "upsert", ("code",), note="danh mục Loại thiết bị; bảng trống = mặc định trong dc_assets"),
    "users": Entry("users", "upsert", ("username",), note="không xoá, không đụng người đang thao tác (BF1)"),
    **_g("users", "user_prefs spend_saved_filters role_permission"),
    **_g("spend", "budget_plans budget_plan_lines capex_projects capex_items capex_asset contracts contract_payments "
                  "contract_versions doc_bundles doc_items doc_links evaluation_criteria evaluation_scores "
                  "opex_items opex_assets opex_periods spend_vat_rates opex_attachments payment_documents project_milestones proposal_contracts "
                  "proposal_opex proposal_recipients proposal_templates proposals quotation_findings quotation_lines "
                  "quotations quote_requests renovation_cost_groups renovation_costs renovation_projects "
                  "spend_categories spend_cost_centers spend_files spend_payment_doc_defaults spend_quote_layouts "
                  "spend_reminder_log renewal_reminder_log renewal_mute spend_sequences spend_vendors sol_case sol_option sol_option_quote "
                  "sol_vendor_quote sol_vendor_quote_config sol_vendor_quote_line dc_site dc_cage dc_rack dc_rack_feed dc_reservation dc_rack_item dc_device_type dc_assets license_entitlements "
                  "itsm_year_plan sizing_scenario"),
}


def _x(reason: str, names: str) -> Dict[str, str]:
    return {n: reason for n in names.split()}


EXCLUDED: Dict[str, str] = {
    **_x("thu thập vCenter / hypervisor: dựng lại sau lần đồng bộ đầu",
         "snapshot_runs vm_snapshots host_snapshots cluster_aggregates compliance_findings datastore_states vm_datastore_state "
         "host_health_states host_path_state vm_snapshot_states vc_alarm_states vc_product_state tls_cert_state vcsa_state "
         "contention_state vm_cpu_day cfg_fact_state vc_access_state vc_perm_state vc_license_state vc_license_assign ds_scan_state ds_file_finding vnet_switch vnet_portgroup vlcm_source_state vlcm_host_state"),
    **_x("thu thập backup NetBackup",
         "backup_jobs backup_policy_snapshots backup_storage_snapshots backup_sync_runs backup_image "
         "backup_image_state backup_try_log"),
    **_x("thu thập storage / phần cứng / IPAM / giám sát / endpoint / agent / ServiceDesk",
         "storage_alert_states storage_array_states storage_volume_states hw_alert hw_component_health "
         "hw_device_inventory hw_device_state hw_disk_state hw_firmware_state hw_part_state hw_power_state hw_source_state "
         "hw_warranty ipam_host ipam_network ipam_source_state ipam_vlan zbx_host zbx_item_state zbx_device zbx_source_state flex_source_state flex_node flex_component ep_alert "
         "ep_endpoint ep_software ep_source_state ep_vm_match std_agent_host std_agent_source_state itsm_request "
         "itsm_request_ci itsm_request_line itsm_source_state"),
    **_x("sổ CI / chỉ mục / đối soát: dựng lại từ dữ liệu thu thập",
         "ci ci_key ci_link net_iface ip_binding serial_index itsm_label_evidence itsm_label_proposal"),
    **_x("lịch sử, chuỗi thời gian, sự kiện, nhật ký thay đổi",
         "metric_points metric_rollups ds_top_vm perf_buckets page_flow change_log change_cursor ops_event ops_event_open "
         "ops_incident job_runs reclaim_item"),
    **_x("log, audit, cache, đo lường",
         "app_logs audit_log ai_runs ai_cache cache_entry login_failure"),
    **_x("trạng thái gửi / outbox / cảnh báo đang mở: bản mới không được gửi lại",
         "monthly_report_notice weekly_digest_notice ops_alert_state inbox_acks inbox_assignments"),
    **_x("kết quả sinh ra (PDF, đánh giá đã lưu, kỳ rà soát): lịch sử, không phải cấu hình",
         "report_archive monthly_report_run license_assessments review_campaigns review_items review_notices "
         "owner_proposals rollout_plan rollout_item"),
    **_x("bí mật đăng nhập: token / passkey / lời mời gắn với bản cài cũ",
         "api_tokens user_passkeys passkey_invites"),
    "spend_file_text": "chữ trích từ file: dựng lại bằng job trích chữ",
}

# app_settings keys saved (prefix match; a longer excluded prefix wins) and run-state keys never saved.
SETTINGS_PREFIXES: Tuple[str, ...] = ("feature.", "retention.", "mcp.", "xcheck.rule.", "owners.attr.",
                                      "agents.appliance_rules.", "alerts.", "anomaly.", "spend.", "backup_", "dc.")
SETTINGS_EXACT_KEYS: Tuple[str, ...] = ("cpu_overcommit_max", "ram_overcommit_max", "ht_factor", "idle_days",
                                        "include_storage")
SETTINGS_EXCLUDED_PREFIXES: Tuple[str, ...] = ("spend.state.", "blob.check", "itsm.parser_version", "spbm.", "xcheck.paused")


def setting_saved(key: str) -> Optional[bool]:
    """True = saved, False = run state, None = not classified (the registry test fails on such a key)."""
    best, saved = -1, None
    for p in SETTINGS_PREFIXES:
        if key.startswith(p) and len(p) > best:
            best, saved = len(p), True
    for p in SETTINGS_EXCLUDED_PREFIXES:
        if key.startswith(p) and len(p) > best:
            best, saved = len(p), False
    return True if key in SETTINGS_EXACT_KEYS else saved


def saved_key(key: str) -> bool:
    return setting_saved(key) is True


def ci_window(row: Dict[str, Any]) -> bool:
    """A maint_window row whose scope_id is a CI id (the only maint_window rows that are relinked)."""
    return row.get("scope") == "ci"


def _secret_columns():
    out = [(model.__tablename__, getattr(model, attr).property.columns[0].name) for model, attr in secrets_box._columns()]
    return tuple(out) + (("users", "password_hash"),)


# every secret column (re-encrypted with the file password; absent file password = left out)
SECRET_COLUMNS: Tuple[Tuple[str, str], ...] = _secret_columns()
