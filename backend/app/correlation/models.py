"""Tables of the correlation layer. All derived from the sources' stored state except serial_alias (typed by an admin)
and the decisions on findings (ignore / resolve)."""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Index, Integer, String, Text, UniqueConstraint, text

from ..models import Base, utcnow
from ..shared.schema import in_check as _in

NET_SOURCES = ("vcenter", "sophos")
NET_OWNERS = ("vm", "host", "endpoint")
VLAN_TYPES = ("access", "trunk", "pvlan", "none", "nsx", "unknown")
NET_ROLES = ("guest", "mgmt", "vmotion", "vsan", "other")


class NetIface(Base):
    """Current NICs / IPs reported by one source, replaced at each successful sync of that source (a failed source keeps
    its rows). source_kind "vcenter" covers every hypervisor platform (vCenter / Proxmox / Nutanix keys)."""
    __tablename__ = "net_iface"
    __table_args__ = (CheckConstraint(_in("source_kind", NET_SOURCES), name="ck_net_iface_source"),
                      CheckConstraint(_in("owner_kind", NET_OWNERS), name="ck_net_iface_owner"),
                      CheckConstraint(_in("role", NET_ROLES), name="ck_net_iface_role"),
                      Index("ix_net_iface_source", "source_kind", "source_key"))

    id = Column(Integer, primary_key=True)
    source_kind = Column(String(16), nullable=False)
    source_key = Column(String(64), nullable=False)
    owner_kind = Column(String(16), nullable=False)
    owner_ref = Column(String(255), nullable=False)       # VM instanceUuid (else name) / host name / Sophos endpoint id
    owner_name = Column(String(255))
    role = Column(String(12), nullable=False)
    nic = Column(String(64))
    ip = Column(String(64), index=True)                   # shared/identity.ip_for_identity
    mac = Column(String(17), index=True)                  # shared/identity.norm_mac
    portgroup = Column(String(255))                       # virtual network of the card (vcenter/network.py)
    vswitch = Column(String(255))
    vlan_id = Column(Integer, index=True)                 # one VLAN (access / private); NULL = none, trunk, NSX or not read
    vlan_type = Column(String(8))                         # of VLAN_TYPES; with `vlan` as on vnet_portgroup
    vlan = Column(Text)                                   # raw: "120", or the ranges of a trunk
    connected = Column(Boolean)                           # False = card not plugged in (also every card of a powered-off VM)
    mtu = Column(Integer)                                 # vmkernel only; NULL = not read
    services = Column(String(64))                         # vmkernel only: codes of net.SERVICES, comma separated
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class VnetSwitch(Base):
    """One virtual switch on one host with its physical NICs, replaced per vCenter at each sync (kind none: NICs no switch uses)."""
    __tablename__ = "vnet_switch"
    __table_args__ = (CheckConstraint(_in("kind", ("std", "dvs", "none")), name="ck_vnet_switch_kind"),
                      Index("ix_vnet_switch_host", "vcenter_key", "host"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    host = Column(String(255), nullable=False)
    kind = Column(String(4), nullable=False)
    name = Column(String(255), nullable=False)
    mtu = Column(Integer)
    version = Column(String(32))
    uplinks = Column(Text, nullable=False, default="[]")  # [{device, mac, mbps, neighbor, neighborPort, proto, toldAt, downAt?}]
    captured_at = Column(DateTime, nullable=False, default=utcnow)


class VnetPortgroup(Base):
    """One port group with its VLAN: per host on a standard switch, once per vCenter (host "") on a distributed switch."""
    __tablename__ = "vnet_portgroup"
    __table_args__ = (CheckConstraint(_in("kind", ("std", "dvs")), name="ck_vnet_portgroup_kind"),
                      CheckConstraint(_in("vlan_type", VLAN_TYPES), name="ck_vnet_portgroup_vlan"),
                      Index("ix_vnet_portgroup_vc", "vcenter_key", "vlan_id"))

    id = Column(Integer, primary_key=True)
    vcenter_key = Column(String(64), nullable=False)
    kind = Column(String(4), nullable=False)
    host = Column(String(255), nullable=False, default="")
    name = Column(String(255), nullable=False)
    vswitch = Column(String(255))
    vlan_type = Column(String(8), nullable=False)
    vlan_id = Column(Integer)
    vlan = Column(Text)
    promiscuous = Column(Boolean)
    mac_changes = Column(Boolean)
    forged = Column(Boolean)
    teaming = Column(Text, nullable=False, default="{}")  # {active: [], standby: []}
    captured_at = Column(DateTime, nullable=False, default=utcnow)


SERIAL_SCOPES = ("device", "component")
SERIAL_FAMILIES = ("virtualization", "hardware", "storage", "asset", "finance", "ipam", "monitoring")
SERIAL_REFS = ("host", "ome_device", "ome_disk", "ome_part", "storage_controller", "dc_asset", "opex_asset", "ipam_host", "zbx_device")
IP_SOURCES = ("virtualization", "hardware", "storage", "backup", "ipam", "endpoint")
IP_ROLES = ("guest", "mgmt", "vmotion", "vsan", "other", "idrac", "data", "backup", "declared")


class SerialAlias(Base):
    """A second number of one device typed by an admin (Nutanix block serial, typo in the asset sheet confirmed…):
    alias_key is replaced by canonical_key before matching. Audited (correlation.alias.add / remove)."""
    __tablename__ = "serial_alias"
    __table_args__ = (CheckConstraint("alias_key <> canonical_key", name="ck_serial_alias_distinct"),)

    alias_key = Column(String(128), primary_key=True)
    canonical_key = Column(String(128), nullable=False, index=True)
    reason = Column(String(255), nullable=False)
    created_by = Column(String(255))
    created_at = Column(DateTime, nullable=False, default=utcnow)


class SerialIndex(Base):
    """Where a serial appears (derived, rebuilt every round). last_seen moves only while the source is ok."""
    __tablename__ = "serial_index"
    __table_args__ = (UniqueConstraint("serial_key", "ref_type", "ref_id", name="uq_serial_index"),
                      CheckConstraint(_in("scope", SERIAL_SCOPES), name="ck_serial_index_scope"),
                      CheckConstraint(_in("family", SERIAL_FAMILIES), name="ck_serial_index_family_v2"),
                      CheckConstraint(_in("ref_type", SERIAL_REFS), name="ck_serial_index_ref_v2"),
                      CheckConstraint("last_seen >= first_seen", name="ck_serial_index_seen"))

    id = Column(Integer, primary_key=True)
    serial_key = Column(String(128), nullable=False, index=True)
    scope = Column(String(12), nullable=False)
    family = Column(String(16), nullable=False)
    source_key = Column(String(64))
    ref_type = Column(String(24), nullable=False)
    ref_id = Column(String(255), nullable=False)
    ci_id = Column(Integer, index=True)                 # no FK: the index outlives a retired CI
    label = Column(String(255))
    model = Column(String(128))
    attrs = Column(Text, nullable=False, default="{}")
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False, index=True)


class IpBinding(Base):
    """Which object held an IP, from when to when (ended_at NULL = still held). One open row per
    (ip, scope, source, source_key, ref, role); duplicates across CIs are data (finding I01), not a write error."""
    __tablename__ = "ip_binding"
    __table_args__ = (CheckConstraint(_in("source", IP_SOURCES), name="ck_ip_binding_source"),
                      CheckConstraint(_in("role", IP_ROLES), name="ck_ip_binding_role"),
                      CheckConstraint("last_seen >= first_seen", name="ck_ip_binding_seen"),
                      CheckConstraint("ended_at IS NULL OR ended_at >= first_seen", name="ck_ip_binding_end"),
                      Index("ix_ip_binding_lookup", "ip", "scope", "ended_at"),
                      Index("uq_ip_binding_open", "ip", "scope", "source", "source_key", "ref", "role", unique=True,
                            postgresql_where=text("ended_at IS NULL"), sqlite_where=text("ended_at IS NULL")))

    id = Column(Integer, primary_key=True)
    ip = Column(String(64), nullable=False)
    scope = Column(String(64), nullable=False, default="default")
    ci_id = Column(Integer, index=True)                 # NULL: declared in IPAM, no CI matched
    role = Column(String(12), nullable=False)
    source = Column(String(16), nullable=False)
    source_key = Column(String(64), nullable=False)
    ref = Column(String(255), nullable=False)           # record of the source (VM instanceUuid, host, OME device…)
    label = Column(String(255))
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False, index=True)
    ended_at = Column(DateTime)


FINDING_RULES = ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10", "S11", "S12", "S13", "S14", "S15",
                 "I01", "I02", "I03", "I04", "I05", "I07", "I08", "I09", "I10", "I11", "I12", "X01", "X02", "X03", "X04", "X05", "X06", "X07", "X08", "X09", "X10", "X11", "X12", "X13", "X14",
                 "P01", "P02", "P03", "P04", "P05", "P06", "P07", "S16")
FINDING_LEVELS = ("crit", "bad", "warn", "info")
FINDING_STATES = ("open", "resolved", "ignored")
SUBJECT_KINDS = ("serial", "ip", "ci")


class XcheckFinding(Base):
    """One reconciliation finding; `code` is stable across rounds (rule prefix + FNV-1a of rule | subject).
    Gone → resolved; back again → open with the same code; ignored until a date (then open again)."""
    __tablename__ = "xcheck_finding"
    __table_args__ = (CheckConstraint(_in("rule", FINDING_RULES), name="ck_xcheck_rule_v8"),
                      CheckConstraint(_in("level", FINDING_LEVELS), name="ck_xcheck_level"),
                      CheckConstraint(_in("state", FINDING_STATES), name="ck_xcheck_state"),
                      CheckConstraint(_in("subject_kind", SUBJECT_KINDS), name="ck_xcheck_subject"),
                      Index("ix_xcheck_state_rule", "state", "rule"))

    id = Column(Integer, primary_key=True)
    code = Column(String(16), nullable=False, unique=True)
    rule = Column(String(8), nullable=False)
    subject_kind = Column(String(8), nullable=False)
    subject = Column(String(255), nullable=False)
    ci_id = Column(Integer, index=True)
    level = Column(String(8), nullable=False)
    title = Column(String(300), nullable=False)
    detail = Column(Text, nullable=False, default="[]")       # JSON evidence [{source, field, value}]
    role_hint = Column(String(16))                            # "spend": Opex rules, the Chi phí editor may ignore them
    state = Column(String(8), nullable=False, default="open")
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False)
    resolved_at = Column(DateTime)
    ignored_by = Column(String(255))
    ignored_reason = Column(String(500))
    ignored_until = Column(DateTime)


# JSON kept in Text columns is checked on every ORM write (shared/stored_text.py).
from ..shared.stored_text import json_column as _json  # noqa: E402

_json(SerialIndex.attrs, dict, "Thuộc tính chỉ mục serial", nullable=False)
_json(VnetSwitch.uplinks, list, "Card vật lý của switch ảo", nullable=False)
_json(VnetPortgroup.teaming, dict, "Thứ tự uplink của port group", nullable=False)
_json(XcheckFinding.detail, list, "Bằng chứng phát hiện đối soát", nullable=False)
