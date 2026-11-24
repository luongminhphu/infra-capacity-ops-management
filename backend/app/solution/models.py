"""Vendor quotes, normalised (docs/design/solution-quotes.md S1): header → configurations → lines.

Amounts are integers in the quote currency's minor unit (shared/money.py: VND đồng, USD cents). The exchange rate
belongs to the solution case (owner decision 23/11/2026), not to the quote."""
from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, Numeric, String,
                        Text)

from ..bom import CATEGORY_LABELS, COST_CLASS_LABELS
from ..models import Base, utcnow
from ..shared.schema import in_check as _in

STATES = ("read", "checked")
PLATFORMS = ("vmware", "nutanix", "hyperv", "proxmox", "generic")   # platforms.PLATFORMS keys
CURRENCIES = ("USD", "VND")                # what bom.parse and excel_bom handle


class VendorQuote(Base):
    __tablename__ = "sol_vendor_quote"
    __table_args__ = (CheckConstraint(_in("state", STATES), name="ck_sol_vq_state"),
                      CheckConstraint(_in("currency", CURRENCIES), name="ck_sol_vq_currency"))

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    vendor = Column(String(60), nullable=True)          # hãng: Dell, Cisco, HPE…
    distributor = Column(String(120), nullable=True)    # nhà phân phối / đối tác gửi quote
    quote_no = Column(String(64), nullable=True)
    quote_date = Column(Date, nullable=True)
    valid_until = Column(Date, nullable=True)
    currency = Column(String(3), nullable=False, default="USD")
    layout = Column(String(30), nullable=True)          # bom.LAYOUT_LABELS key the file was read with
    file_name = Column(String(200), nullable=True)
    sheet = Column(String(60), nullable=True)
    note = Column(String(1000), nullable=True)          # terms: giao hàng, thanh toán, hiệu lực…
    warnings = Column(Text, nullable=True)              # JSON [str] from the reader
    stated_total_minor = Column(BigInteger, nullable=True)   # the vendor's own total before VAT (bom.stated_total)
    state = Column(String(8), nullable=False, default="read")
    checked_by = Column(String(255), nullable=True)
    checked_at = Column(DateTime, nullable=True)
    row_version = Column(Integer, nullable=False, default=1)
    created_by = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow)


class VendorQuoteConfig(Base):
    __tablename__ = "sol_vendor_quote_config"
    __table_args__ = (CheckConstraint(_in("category", tuple(CATEGORY_LABELS)), name="ck_sol_vqc_category"),
                      CheckConstraint(_in("qty_mode", ("per_unit", "total")), name="ck_sol_vqc_qty_mode"),
                      CheckConstraint(_in("price_basis", ("per_unit", "total")), name="ck_sol_vqc_price_basis"),
                      CheckConstraint("qty >= 1", name="ck_sol_vqc_qty"))

    id = Column(Integer, primary_key=True)
    quote_id = Column(Integer, ForeignKey("sol_vendor_quote.id", ondelete="CASCADE"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    category = Column(String(16), nullable=False, default="other")
    qty = Column(Integer, nullable=False, default=1)
    qty_mode = Column(String(8), nullable=False, default="per_unit")      # component quantities: per unit / for all units
    price_basis = Column(String(8), nullable=False, default="total")      # per_unit: line amounts are for ONE unit (Dell)
    summary = Column(Text, nullable=True)                                 # JSON [[label, value]] per unit (bom.summarise)


class VendorQuoteLine(Base):
    __tablename__ = "sol_vendor_quote_line"
    __table_args__ = (CheckConstraint(_in("cost_class", tuple(COST_CLASS_LABELS)), name="ck_sol_vql_cost_class"),
                      CheckConstraint("term_months IS NULL OR term_months BETWEEN 1 AND 120", name="ck_sol_vql_term"))

    id = Column(Integer, primary_key=True)
    config_id = Column(Integer, ForeignKey("sol_vendor_quote_config.id", ondelete="CASCADE"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)
    pn = Column(String(80), nullable=True)
    description = Column(Text, nullable=False)
    module = Column(String(120), nullable=True)         # component group given by the vendor tool (Dell "Processor"…)
    unit = Column(String(20), nullable=True)
    qty = Column(Numeric(16, 3), nullable=True)
    list_minor = Column(BigInteger, nullable=True)      # unit list price
    price_minor = Column(BigInteger, nullable=True)     # unit net price
    total_minor = Column(BigInteger, nullable=True)     # line amount as quoted
    cost_class = Column(String(12), nullable=False, default="hw")
    term_months = Column(Integer, nullable=True)        # support / subscription period
    is_model = Column(Boolean, nullable=False, default=False)
    empty = Column(Boolean, nullable=False, default=False)   # "No OS", "Factory integrated" at 0


class SolutionCase(Base):
    """Hồ sơ giải pháp (S2): one VM demand + sizing assumptions shared by every option A / B / C."""
    __tablename__ = "sol_case"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    customer = Column(String(200), nullable=True)       # khách hàng / dự án, free text
    note = Column(String(1000), nullable=True)
    vms = Column(Text, nullable=False, default="[]")    # JSON [{name, qty, vcpu, ramGB, diskGB, note}] (sizing.VmSpec)
    params = Column(Text, nullable=False, default="{}") # JSON of routers.sizing.ParamsIn (overcommit, HT, headroom, N+x, growth, years)
    fx_usd_vnd = Column(BigInteger, nullable=True)      # one exchange rate for the whole case (owner decision 23/11/2026)
    row_version = Column(Integer, nullable=False, default=1)
    created_by = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow)


class SolutionOption(Base):
    """Phương án A / B / C of a case: platform, vendor quotes, the host configuration and count it buys.
    Host fields left NULL come from the host configuration of the quote."""
    __tablename__ = "sol_option"
    __table_args__ = (CheckConstraint(_in("platform", PLATFORMS), name="ck_sol_option_platform"),
                      CheckConstraint("hosts IS NULL OR hosts BETWEEN 1 AND 500", name="ck_sol_option_hosts"))

    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("sol_case.id", ondelete="CASCADE"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)
    label = Column(String(8), nullable=False)           # A, B, C…
    name = Column(String(200), nullable=True)
    platform = Column(String(10), nullable=False, default="vmware")
    host_config_id = Column(Integer, ForeignKey("sol_vendor_quote_config.id", ondelete="SET NULL"), nullable=True, index=True)
    sockets = Column(Integer, nullable=True)
    cores_per_socket = Column(Integer, nullable=True)
    ram_gb = Column(Integer, nullable=True)
    hosts = Column(Integer, nullable=True)
    usable_tb = Column(Numeric(12, 2), nullable=True)   # usable storage the option buys (SAN: after RAID / data reduction)
    costs = Column(Text, nullable=True)                 # JSON {hvMode, hvPrice, windows, winPackPrice} — tco.py inputs, VND
    note = Column(String(1000), nullable=True)


class SolutionOptionQuote(Base):
    """Vendor quotes priced into an option (many – many)."""
    __tablename__ = "sol_option_quote"

    option_id = Column(Integer, ForeignKey("sol_option.id", ondelete="CASCADE"), primary_key=True)
    quote_id = Column(Integer, ForeignKey("sol_vendor_quote.id", ondelete="CASCADE"), primary_key=True, index=True)


from ..shared.stored_text import json_column as _json  # noqa: E402

_json(VendorQuote.warnings, list, "Lưu ý khi đọc báo giá hãng")
_json(VendorQuoteConfig.summary, list, "Thông số chính của cấu hình")
_json(SolutionCase.vms, list, "Danh sách VM của hồ sơ giải pháp", nullable=False)
_json(SolutionCase.params, dict, "Tham số sizing của hồ sơ giải pháp", nullable=False)
_json(SolutionOption.costs, dict, "Tham số chi phí của phương án")
