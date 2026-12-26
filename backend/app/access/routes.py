"""Which feature area an API route belongs to: by router tag, with exceptions by path.

Values: an area of access.AREAS, a tuple (any of them is enough), a frozenset (all are needed), ALWAYS (every full-app
account: own preferences, start-up data, endpoints that filter their content themselves) or "settings" (administrators).
A tag that is not listed is closed. "Chi phí" routes are ALWAYS here because require_spend decides them."""

ALWAYS = "*"
TAG_AREA = {
    # personal / start-up / filtered inside
    "auth": ALWAYS, "app-config": ALWAYS, "settings": ALWAYS, "exports": ALWAYS, "report-archive": ALWAYS, "usage": ALWAYS,
    "ai": ALWAYS, "ai-data": ALWAYS, "sources": ALWAYS, "vcenters": ALWAYS, "health": ALWAYS,
    "home": "home", "owner-portal": "owners",
    "dashboard": "capacity", "compliance": "capacity", "contention": "capacity", "health-score": "capacity", "infra": "capacity",
    "reports": "capacity", "export": "capacity", "data": ("capacity", "inventory", "simulate"),
    "backup": "backup", "dr": "backup",
    "incidents": "incidents",
    "changes": "change", "prechange": "change", "rollout": "change", "sla": "change",
    "sizing": "simulate", "outage": "simulate", "bom": "simulate",
    "itsm": "demand", "licensing": "license",
    "cmdb": "inventory", "correlation": "inventory", "entities": ("inventory", "capacity"),
    "dc-assets": "dcim", "racks": "dcim", "hardware": "dcim",
    "owners": "owners", "owner-reviews": "owners", "showback": "owners",
    "baseline": "security", "lifecycle": "security", "endpoint": "security", "agent_compliance": "security",
    "ransomware": frozenset({"security", "backup"}),
    "vcaccess": "audit", "evidence": "audit", "iso": "iso",
    "monthly-report": frozenset({"capacity", "incidents"}),
    # administrators
    "admin": "settings", "admin-users": "settings", "config_backup": "settings", "import": "settings", "retention": "settings",
    # decided by require_spend
    **{t: ALWAYS for t in ("solution", "spend", "spend-admin", "spend-capex", "spend-contracts", "spend-docs", "spend-import", "spend-payments",
                           "spend-plans", "spend-proposals", "spend-quotes", "spend-renovations", "spend-reports")},
}
PATH_AREA = {
    "/api/me/prefs": ALWAYS, "/api/help/guide": ALWAYS,
    "/api/search": ALWAYS,                          # each hit type is filtered in services/entities.search
    "/api/export/xlsx": ALWAYS,                     # packs rows the browser already has
    "/api/kpi": "home",
    "/api/outage/targets": ("simulate", "change"),     # the object picker of Kiểm tra trước thay đổi too
    "/api/reports/planning": "simulate",
    "/api/entities/server/{serial}": ("dcim", "inventory"),
    **{f"/api/ci/{{ci_id}}{x}": ("inventory", "capacity") for x in ("", "/impact", "/timeline", "/changes", "/around")},      # the card of a cluster / array
    "/api/import-mappings": "simulate",               # layouts remembered for everyone who loads a host / VM file
    "/api/ai/home-brief": "home",
    "/api/ai/backup-analysis": "backup", "/api/ai/vm-changes": "capacity", "/api/ai/os-classify": ("license", "inventory"),
    **{f"/api/licensing/summary{x}": ("inventory", "license") for x in ("", ".pdf", ".xlsx", "/items")},
    **{f"/api/licensing/{x}": ("inventory", "license") for x in ("clusters", "inventory", "overrides", "overrides/{override_id}")},     # HĐH guest, Thông số host
}

# Inbox / event source → area of its items (inbox.visible, owners/profile, dc_profile). A source that is not listed is closed.
SOURCE_AREA = {
    **dict.fromkeys(("capacity", "headroom", "runway", "contention", "anomaly", "datastore", "guestdisk", "snapshot", "alarm", "storage", "health"), "capacity"),
    **dict.fromkeys(("backup", "flex", "dr"), "backup"), **dict.fromkeys(("endpoint", "agents", "config", "lifecycle"), "security"),
    **dict.fromkeys(("hardware", "asset"), "dcim"), **dict.fromkeys(("system", "review", "reclaim"), "owners"),
    "license": "license", "iso": "iso", "xcheck": "inventory", "vcenter": "change", "spend": ALWAYS,                             # spend items carry their own role
    **dict.fromkeys(("storage_blob", "database"), "settings"),
}
FEATURE_AREA = {"backup": "backup", "license": "license"}          # an item that needs a module needs its area too
# Search hit (services/entities.search) → area of the page it opens.
HIT_AREA = {
    **dict.fromkeys(("host", "vm", "cluster", "datastore", "storage_array", "storage_volume"), ("inventory", "capacity")),
    "server": ("dcim", "inventory"), "client": "backup", "incident": "incidents", "sdp": "demand", "config": "security",
    "xcheck": "inventory", "ip": "inventory", "system": "owners", "endpoint": "security",
}
# Registry types that belong to another area (cmdb/query.hidden_types); names of VMs, hosts, clusters… may appear anywhere.
CI_AREA = {"backup_client": "backup", "dc_asset": "dcim"}
CI_ATTR_AREA = {"sophos": "security", "agents": "security", "agentsUnknown": "security", "zabbix": ("dcim", "capacity"),
                **dict.fromkeys(("omeSource", "omeDeviceId", "omeName"), "dcim")}       # facts another area put on a CI
# Object cards that also open without Kiểm kê; every other registry type needs it.
CI_CARD_AREA = {**dict.fromkeys(("vm", "hypervisor_host", "cluster", "datastore", "storage_array", "storage_volume"), ("inventory", "capacity")),
                **dict.fromkeys(("physical_server", "dc_asset"), ("inventory", "dcim"))}
# Family of a data source (source_status.FAMILIES) → who sees its connection state.
FAMILY_AREA = {
    "virtualization": ("capacity", "inventory", "license", "simulate"), "backup": "backup", "flex": "backup", "storage": "capacity",
    "hardware": "dcim", "ipam": "inventory", "itsm": "demand", "endpoint": "security", "monitoring": ("capacity", "dcim"), "std_agents": "security",
}
# Block of a composite payload → its area; a reader without it gets None (access.prune). Pages that are built from several
# areas on purpose (điểm sức khoẻ, sẵn sàng ransomware, kiểm tra trước thay đổi, báo cáo tháng, sự cố, liên thông tủ, Dọn rác, bằng chứng ISO) count as their own area.
CARD_AREA = {
    **dict.fromkeys(("capacity", "clusterStatus", "findings", "contention", "plan", "level", "levelReasons", "zabbix", "storagePath", "vdisks", "paths"), "capacity"),
    "backup": "backup", **dict.fromkeys(("cfgFindings", "agents"), "security"), **dict.fromkeys(("ome", "dcAssets"), "dcim"),
    "os": ("license", "inventory"), "xcheck": "inventory", "system": "owners", **dict.fromkeys(("itsm", "provision"), "demand"),
}


def area_of(route):
    """Area of a FastAPI route; a route nobody classified belongs to "settings" (closed to everyone but administrators)."""
    path = getattr(route, "path", "")
    if path in PATH_AREA:
        return PATH_AREA[path]
    return TAG_AREA.get((getattr(route, "tags", None) or [""])[0], "settings")
