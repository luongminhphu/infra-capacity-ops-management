"""Executive Backup brief (copy deck `.vibe/tasks/B-01-copy.md`): one pure function that turns `backup.service.build_summary`
and `dr.service.report` into every text / number the Executive PDF prints. Nothing is re-scored here: counts come from `rep` / `dr`;
the only own rule is "a system is safe when it has VMs, all of them backed up, none over RPO" (B-C2).
Before / after figures of a proposal follow `report_pdf.svg_as_is_to_be`: kind 'computed' (rows of % on one scale), 'target'
(a count to bring to 0) or None. Proposals whose own metric is "higher is better" (coverage, success rate) are drawn as that
metric itself (`better: "high"`, goal `target`), so leadership reads "độ phủ 84% → 100%"."""
import math
from typing import Any, Dict, List, Optional

from ..shared.levels import LEVEL_RANK, worst
from ..shared.text import vn_num
from .analysis import BackupThresholds, fill_label

MAX_CARDS = 4
CRITICAL = (1, 2)
NO_SYSTEMS_TEXT = "Chưa khai hệ thống mức 1–2 — khai ở Hệ thống & Owner để theo dõi RPO, bản WORM và diễn tập."
NO_CATALOG_TEXT = "Chưa đọc được danh mục bản backup — chưa đánh giá bản WORM."
NO_VM_TEXT = "Chưa có dữ liệu VM."
NO_JOB_TEXT = "chưa có job backup nào"
NO_DR_TEXT = "Chưa đọc được dữ liệu khôi phục."
SCOPE_ALL = "toàn hệ thống backup"
_D = BackupThresholds()                         # defaults when `rep["thresholds"]` lacks a key

# failure group key (backup/status_codes.py::GROUPS) -> (cause, action) in plain words; unknown key -> "other"
CAUSE = {
    "client": ("Không kết nối được tới máy", "Kiểm mạng và dịch vụ backup trên máy"),
    "data": ("Backup thiếu một phần", "Kiểm file bị khoá hoặc quyền đọc"),
    "storage": ("Kho backup đầy hoặc lỗi", "Giải phóng hoặc mở rộng kho"),
    "snapshot": ("Không chụp được VM", "Kiểm snapshot cũ và quyền trên vCenter"),
    "window": ("Backup quá giờ hoặc bị huỷ", "Xem lại giờ chạy và tải của hệ thống backup"),
    "config": ("Lịch backup cấu hình sai", "Rà lịch cùng đội backup"),
    "other": ("Lỗi khác", "Xem chi tiết ở bản Kỹ thuật"),
}
# Q3 priority: lower slot first
SLOT = {"sys": 0, "store_crit": 1, "cov": 2, "worm": 3, "drill": 4, "store": 5, "fail": 6, "vcsa": 7, "owner": 8}


def _rate_level(rate: float, th: Dict[str, Any]) -> str:
    """Job success rate level: the one rule of the tile and of the figure (B-C12)."""
    return "ok" if rate >= (th.get("success_target_pct") or _D.success_target_pct) else "warn" if rate >= (th.get("success_crit_pct") or _D.success_crit_pct) else "bad"


def ratio_level(x: int, n: int) -> str:
    """Level of "x of n systems pass": every bar, tile and figure about systems uses this one rule."""
    return "ok" if x == n else "crit" if x == 0 else "bad"


def _store_level(pct: float, th: Dict[str, Any]) -> str:
    return "crit" if pct >= (th.get("storage_crit_pct") or _D.storage_crit_pct) else "warn" if pct >= (th.get("storage_warn_pct") or _D.storage_warn_pct) else "ok"


def _cov_level(cov: Dict[str, Any]) -> str:
    return "ok" if not (cov["unprotected"] or cov.get("failing")) else "bad" if (cov["pct"] or 0) < 80 else "warn"


def _n(v, d: int = 1) -> str:
    return vn_num(v, d)


def _names(rows: List[Dict[str, Any]], k: int = 3) -> str:
    names = [r["name"] for r in rows]
    return ", ".join(names[:k]) + (f" và {len(names) - k} hệ thống khác" if len(names) > k else "")


def _card(key: str, title: str, meaning: str, impact: str, action: str, timeframe: str, priority: str, decision: bool,
          visual: Optional[Dict[str, Any]] = None, scope_all: bool = False) -> Dict[str, Any]:
    return {"key": key, "slot": SLOT[key], "title": title, "meaning": meaning, "impact": impact, "action": action,
            "timeframe": timeframe, "priority": priority, "needsDecision": decision, "visual": visual, "scopeAll": scope_all}


def _system_items(dr: Optional[Dict[str, Any]], assess: bool) -> List[Dict[str, Any]]:
    """Level 1-2 systems with VMs (a system without VM cannot be judged). `assess` False (catalog not read) -> []."""
    if not dr or not assess:
        return []
    out = []
    for s in dr.get("systems") or []:
        if s.get("criticality") not in CRITICAL or not s.get("vms"):
            continue
        vms, prot = s["vms"], s.get("protected") or 0
        rpo_ok = prot == vms and not s.get("overRpo")                       # B-C2: no backup is never "within RPO"
        hours = [r["hoursSince"] for r in s.get("vmRows") or [] if r.get("hoursSince") is not None]
        level = worst(s.get("level") or "ok", "ok" if rpo_ok else ("crit" if prot == 0 else "bad"))
        out.append({"name": s["name"], "criticality": s["criticality"], "vms": vms, "protected": prot,
                    "unprotected": vms - prot, "overRpo": s.get("overRpo") or 0, "rpoHours": s.get("rpoHours"),
                    "hoursSince": max(hours) if hours else None, "rpoOk": rpo_ok,
                    "worm": prot > 0 and (s.get("immutable") or 0) >= prot,
                    "drillOk": (s.get("drill") or {}).get("level", "ok") != "bad", "level": level})
    return out


def _sys_card(items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    bad = [s for s in items if not s["rpoOk"]]
    if not bad:
        return None
    parts = [f"{s['name']}: " + (f"{s['unprotected']} VM chưa có backup" if s["unprotected"] else
                                 f"bản gần nhất {_n(s['hoursSince'], 0)} giờ, vượt RPO {_n(s['rpoHours'], 0)} giờ" if s["hoursSince"] is not None
                                 else "vượt RPO") for s in bad[:2]]
    meaning = "; ".join(parts) + (f"; còn {len(bad) - 2} hệ thống khác." if len(bad) > 2 else ".")
    hours = [s["hoursSince"] for s in bad if s["hoursSince"] is not None]
    missing = sum(s["unprotected"] for s in bad)
    impact = (f"Sự cố lúc này sẽ mất toàn bộ dữ liệu của {missing} VM chưa có backup." if missing else f"Sự cố lúc này sẽ mất tới {_n(max(hours), 0)} giờ dữ liệu của hệ thống quan trọng." if hours
              else "Sự cố lúc này có thể mất dữ liệu của hệ thống quan trọng.")
    rpo = min(s["rpoHours"] for s in bad if s["rpoHours"]) if any(s["rpoHours"] for s in bad) else None
    action = ((f"Đưa {missing} VM vào lịch backup và chạy bù ngay; " if missing else "Chạy bù backup ngay; ")
              + (f"kiểm lịch để bản mới luôn trong {_n(rpo, 0)} giờ." if rpo else "kiểm lịch để bản mới luôn đạt RPO."))
    return _card("sys", f"{len(bad)} hệ thống quan trọng chưa đạt RPO: {_names(bad)}", meaning, impact, action, "Trong tuần này",
                 "cao", True, {"kind": "target", "now": len(bad), "nowCls": "crit", "caption": "Số hệ thống quan trọng chưa đạt RPO"})


def _store_card(rep: Dict[str, Any], th: Dict[str, Any], gb: float) -> Optional[Dict[str, Any]]:
    warn, crit = th.get("storage_warn_pct") or _D.storage_warn_pct, th.get("storage_crit_pct") or _D.storage_crit_pct
    pools = [p for p in rep.get("storage") or [] if p.get("usedPct") is not None and p.get("totalTB")]
    if not pools:
        return None
    p = max(pools, key=lambda x: x["usedPct"])
    if p["usedPct"] < warn:
        return None
    used, total = p["usedTB"] + gb / 1024.0, p["totalTB"]
    add = math.ceil(max(0.0, used / ((warn - 0.6) / 100.0) - total) * 10 - 1e-9) / 10      # 0,6 point under the warn line: still "dưới" once rounded
    after = used / (total + add) * 100.0
    fl = p.get("fill")
    days = fl["daysToHwm"] if fl else p.get("daysToFull")
    meaning = (f"Còn khoảng {fill_label(fl) if fl else str(days) + ' ngày'} trước ngưỡng đầy"
               + (f"; đầy 100% sau {fill_label(fl, 'Full')}" if fl and fl["daysToFull"] is not None else "") + "." if days is not None
               else f"Đã dùng {_n(p['usedPct'], 0)}% dung lượng, quá ngưỡng cảnh báo {_n(warn, 0)}%.")
    extra = f" (đã tính thêm {_n(gb, 0)} GB cho VM chưa có backup ở đề xuất độ phủ)" if gb else ""
    crit_level = p["usedPct"] >= crit
    card = _card("store_crit" if crit_level else "store", f"Kho backup {p['name']} đã dùng {_n(p['usedPct'], 0)}%", meaning,
                 "Kho đầy thì các lần backup mới sẽ lỗi hàng loạt.",
                 f"Mở rộng khoảng {_n(add, 1)} TB để về dưới {_n(warn, 0)}%{extra}, hoặc rút ngắn thời gian giữ bản cũ.",
                 "Quý này", "cao" if crit_level else "tb", True,
                 {"kind": "computed", "mark": warn, "markLabel": f"ngưỡng cảnh báo {_n(warn, 0)}%",
                  "rows": [{"label": "Kho đã dùng", "now": round(p["usedPct"], 1), "after": round(after, 1),
                            "nowCls": p["status"], "afterCls": _store_level(after, th)}],
                  "caption": f"Thêm {_n(add, 1)} TB, tính cả {_n(gb, 0)} GB VM chưa có backup", "addTB": round(add, 1)}, scope_all=True)
    return card


def _cov_card(cov: Dict[str, Any], days: int) -> Optional[Dict[str, Any]]:
    u, f = cov.get("unprotected") or 0, cov.get("failing") or 0          # B-C10: a VM whose jobs fail has no usable backup either
    n = u + f
    if not cov.get("available") or not cov.get("total") or not n:
        return None
    gb = sum(v.get("diskGB") or 0 for v in (cov.get("unprotectedVms") or []) + (cov.get("failingVms") or []))
    title = f"{n} VM đang chạy chưa có bản backup dùng được: {u} chưa có lịch, {f} đang lỗi" if f else f"{n} VM đang chạy chưa có backup"
    meaning = (f"Độ phủ hiện {_n(cov['pct'], 0)}%; {u} VM ({_n(gb, 0)} GB) chưa nằm trong lịch backup"
               + (f", {f} VM có job nhưng chưa backup thành công trong {days} ngày." if f else "."))
    return _card("cov", title, meaning,
                 "Mất các VM này thì không còn bản backup mới để khôi phục." if f else "Mất các VM này là mất hẳn dữ liệu.",
                 "Chủ hệ thống xác nhận VM cần backup trong 2 tuần; đội hạ tầng thêm vào lịch." + (f" Đội backup xử lý lỗi của {f} VM đang lỗi." if f else ""),
                 "Trong 1 tháng", "cao" if (cov.get("pct") or 0) < 80 else "tb", True,
                 {"kind": "computed", "better": "high", "target": 100,
                  "rows": [{"label": "VM được bảo vệ", "now": cov["pct"], "after": 100.0, "nowCls": _cov_level(cov), "afterCls": "ok"}],
                  "caption": "Tỷ lệ VM đang chạy có backup trong phạm vi cần backup"})


def _worm_card(items: List[Dict[str, Any]], has_worm: bool) -> Optional[Dict[str, Any]]:
    bad = [s for s in items if s["protected"] and not s["worm"]]
    if not bad:
        return None
    return _card("worm", f"{len(bad)} hệ thống quan trọng chưa có bản WORM",
                 "Mã độc tống tiền có thể xoá cả bản backup của các hệ thống này.",
                 "Bị tấn công thì không còn bản sạch để khôi phục.",
                 (f"Cấu hình sao bản backup sang kho WORM cho {len(bad)} hệ thống." if has_worm
                  else "Đầu tư kho lưu trữ WORM cho hệ thống mức 1–2."),
                 "Quý này", "thap" if has_worm else "tb", not has_worm,
                 {"kind": "target", "now": len(bad), "nowCls": "warn" if has_worm else "bad", "caption": "Số hệ thống quan trọng chưa có bản WORM"})


def _drill_card(items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    bad = [s for s in items if not s["drillOk"]]
    if not bad:
        return None
    return _card("drill", f"{len(bad)} hệ thống quan trọng cần diễn tập khôi phục",
                 "Lần diễn tập gần nhất quá 12 tháng, không đạt hoặc chưa có.", "Chưa chứng minh được khôi phục kịp khi có sự cố.",
                 f"Lên lịch diễn tập khôi phục cho {_names(bad)} trong quý này, ghi kết quả vào ICO.", "Quý này", "tb", False,
                 {"kind": "target", "now": len(bad), "nowCls": "warn", "caption": "Số hệ thống quan trọng cần diễn tập"})


def _fail_card(rep: Dict[str, Any], th: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    groups = rep.get("failureGroups") or []
    total = sum(g["count"] for g in groups)
    rate = (rep.get("kpis") or {}).get("successRate")
    if not total or rate is None:
        return None
    g = max(groups, key=lambda x: x["count"])
    cause, action = CAUSE.get(g["group"], CAUSE["other"])
    share = g["count"] * 100.0 / total
    now = round(rate, 1)
    after = round(now + (100.0 - now) * g["count"] / total, 1)
    return _card("fail", f"Lỗi lặp lại: {cause.lower()} ({g['count']} lần, {g['clientCount']} máy)",
                 f"{cause} chiếm {_n(share, 0)}% số lần lỗi.", "Các máy này có thể không có bản backup mới.", action + ".",
                 "2–4 tuần", "thap", False,
                 {"kind": "computed", "better": "high", "target": 100,
                  "rows": [{"label": "Job thành công", "now": now, "after": after, "nowCls": _rate_level(now, th), "afterCls": _rate_level(after, th),
                            "afterLabel": "Tối đa"}],
                  "caption": "Tỷ lệ job thành công, tối đa nếu hết nhóm lỗi này"}, scope_all=True)


def _vcsa_card(dr: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    bad = [v["vcenterKey"] for v in (dr or {}).get("vcsa") or [] if v.get("level") in ("crit", "bad")]
    if not bad:
        return None
    return _card("vcsa", f"Sao lưu cấu hình vCenter {', '.join(bad)} đang lỗi", "Bản sao lưu cấu hình vCenter không chạy được.",
                 "Hỏng vCenter thì khôi phục lại hạ tầng ảo hoá rất lâu.", "Kiểm lịch sao lưu vCenter, chạy lại.", "Trong tuần này",
                 "tb", False)


def _owner_card(n: int) -> Dict[str, Any]:
    return _card("owner", f"{n} VM chưa thuộc hệ thống nào", "Chưa biết mức quan trọng nên chưa áp được RPO.",
                 "Hệ thống quan trọng có thể đang nằm ngoài tầm theo dõi.",
                 "Gán chủ hệ thống cho các VM này ở trang Hệ thống & Owner.", "Trong 1 tháng", "thap", False)


def _stat(key: str, label: str, value: Optional[str], sub: str, period: str, level: Optional[str] = None, scope_all: bool = False):
    return {"key": key, "label": label, "value": value if value is not None else "—", "sub": sub, "period": period, "level": level,
            "scopeAll": scope_all}


def backup_brief(rep: Dict[str, Any], dr: Optional[Dict[str, Any]], osc_active: bool = False, days: Optional[int] = None,
                 has_worm: Optional[bool] = None, no_system: Optional[int] = None, with_dr: bool = True) -> Dict[str, Any]:
    """rep = backup.service.build_summary (already Owner-filtered when osc_active), dr = dr.service.report (None = unreadable).
    has_worm: a WORM store exists (default: some system has an immutable copy). no_system: VMs of no system (default: coverage
    total - VMs of the systems in `dr`, which over-states the share of VMs with a system when systems hold powered-off VMs).
    with_dr False: the caller never read DR data (not the same as a failed read, `dr` None): no system tiles, no reason about DR."""
    th, k, cov = rep.get("thresholds") or {}, rep.get("kpis") or {}, rep.get("coverage") or {}
    days = days or (rep.get("period") or {}).get("days") or 7
    cov_ok = bool(cov.get("available") and cov.get("total"))
    catalog = (dr or {}).get("summary", {}).get("catalogClients", 1) > 0
    items = _system_items(dr, catalog)
    if has_worm is None:
        has_worm = any((s.get("immutable") or 0) > 0 for s in (dr or {}).get("systems") or [])

    reasons: List[str] = []
    if dr is None:
        if with_dr:
            reasons.append(NO_DR_TEXT)
    elif not catalog:
        reasons.append(NO_CATALOG_TEXT)
    elif not items:
        reasons.append(NO_SYSTEMS_TEXT)
    if not cov_ok:
        reasons.append(NO_VM_TEXT)
    no_jobs = not k.get("jobs")

    cards = [c for c in (_sys_card(items), _store_card(rep, th, sum(v.get("diskGB") or 0 for v in cov.get("unprotectedVms") or [])),
                         _cov_card(cov, days), _worm_card(items, has_worm), _drill_card(items), _fail_card(rep, th), _vcsa_card(dr)) if c]
    if cov_ok and dr is not None:
        in_sys = sum(s.get("vms") or 0 for s in dr.get("systems") or [])
        ns = no_system if no_system is not None else max(0, cov["total"] - in_sys)
        if not osc_active and ns and (cov["total"] - ns) * 2 < cov["total"]:
            cards.append(_owner_card(ns))
    else:
        ns = no_system
    cards.sort(key=lambda c: c["slot"])
    shown, more = cards[:MAX_CARDS], max(0, len(cards) - MAX_CARDS)
    decisions = [c for c in shown if c["needsDecision"]]
    n_big = sum(1 for c in cards if c["needsDecision"])

    # headline: worst needsDecision card, else coverage
    if no_jobs:
        level, headline = "empty", f"Chưa đủ dữ liệu backup để đánh giá ({NO_JOB_TEXT})."
        reasons.append(NO_JOB_TEXT.capitalize() + ".")
    elif any(c["key"] == "sys" for c in cards):
        level, headline = "crit", "Có hệ thống quan trọng chưa được bảo vệ đủ. Cần quyết định ngay trong tháng này."
    elif n_big:
        level, headline = "bad", f"Backup đang chạy, nhưng còn {n_big} việc lớn cần xử lý để dữ liệu được bảo vệ đủ."
    elif cards:
        level, headline = "warn", "Backup ổn định, còn vài điểm cần theo dõi."
    else:
        level, headline = "ok", "Dữ liệu được bảo vệ tốt. Kỳ này chưa cần quyết định đầu tư."
    decision_line = (f"{len(decisions)} đề xuất cần lãnh đạo cho ý kiến: " + "; ".join(c["title"] for c in decisions) + "."
                     if decisions else "Kỳ này không có đề xuất cần cho ý kiến.")

    # counts (B-C2 / B-C8)
    n = len(items)
    counts = {"rpoOk": sum(s["rpoOk"] for s in items), "worm": sum(s["worm"] for s in items),
              "drill": sum(s["drillOk"] for s in items), "n": n}
    sys_empty = None if n or not with_dr else (NO_DR_TEXT if dr is None else NO_CATALOG_TEXT if not catalog else NO_SYSTEMS_TEXT)
    sys_sub = {NO_DR_TEXT: "chưa đọc được dữ liệu khôi phục", NO_CATALOG_TEXT: "chưa đọc được danh mục backup", None: ""}.get(sys_empty, "chưa khai hệ thống mức 1–2")
    ratio = lambda x: f"{x}/{n}" if n else None                                           # noqa: E731
    now_txt, past = "hiện tại", f"{days} ngày qua"
    stats = [
        _stat("cov", "VM được bảo vệ", f"{_n(cov['pct'], 0)}%" if cov_ok else None,
              f"{cov['protected']}/{cov['total']} VM đang chạy có backup trong {th.get('coverage_days') or _D.coverage_days} ngày"
              + (f" · {cov['failing']} đang lỗi" if cov.get("failing") else "") if cov_ok else NO_VM_TEXT,
              now_txt, _cov_level(cov) if cov_ok else None),
        _stat("sys", "Hệ thống quan trọng đạt RPO", ratio(counts["rpoOk"]),
              "mức 1–2: đủ backup, đạt RPO" if n else sys_sub, now_txt,
              ratio_level(counts["rpoOk"], n) if n else None),
        _stat("worm", "Có bản WORM", f"{counts['worm']}/{n} hệ thống" if n else None,
              "chống mã độc tống tiền" if n else sys_sub, now_txt,
              ratio_level(counts["worm"], n) if n else None),
        _stat("ok", "Job thành công", f"{_n(k['successRate'], 1)}%" if k.get("successRate") is not None else None,
              f"{days} ngày qua · {k.get('jobs') or 0} job", past,
              None if k.get("successRate") is None else _rate_level(k["successRate"], th), scope_all=osc_active),
    ]
    if not with_dr:
        stats = [x for x in stats if x["key"] not in ("sys", "worm")]

    daily = [{"date": d["date"], "pct": round((d["success"] + d["partial"]) * 100.0 / t, 1)}
             for d in rep.get("daily") or [] if (t := d["success"] + d["partial"] + d["failed"])]
    pools = [{"name": p["name"], "usedPct": p["usedPct"], "warnPct": th.get("storage_warn_pct"), "critPct": th.get("storage_crit_pct"),
              "daysToFull": (p["fill"]["daysToHwm"] if p.get("fill") else p.get("daysToFull")), "fill": p.get("fill"), "level": p.get("status")} for p in rep.get("storage") or []]
    fails = []
    ftotal = sum(g["count"] for g in rep.get("failureGroups") or [])
    for g in rep.get("failureGroups") or []:
        cause, action = CAUSE.get(g["group"], CAUSE["other"])
        fails.append({"group": g["group"], "cause": cause, "action": action, "count": g["count"], "clients": g["clientCount"],
                      "share": round(g["count"] * 100.0 / ftotal, 1) if ftotal else None})
    tasks = [{"name": v["vm"], "ip": v.get("ip"), "task": "Xác nhận VM có cần backup"}
             for v in sorted(cov.get("unprotectedVms") or [], key=lambda v: -(v.get("diskGB") or 0))[:5]]
    tasks += [{"name": c["client"], "ip": c.get("ip"), "task": "Xử lý lỗi backup liên tục"}
              for c in (rep.get("clients") or []) if c.get("status") == "crit"][:10 - len(tasks)]
    return {
        "level": level, "headline": headline, "decisionLine": decision_line, "stats": stats,
        "vmFigure": {"total": cov.get("total") if cov_ok else None, "protected": cov.get("protected") if cov_ok else None,
                     "failing": cov.get("failing") if cov_ok else None, "unprotected": cov.get("unprotected") if cov_ok else None,
                     "noSystem": ns, "days": th.get("coverage_days") or _D.coverage_days},
        "systems": {"items": sorted(items, key=lambda s: (LEVEL_RANK[s["level"]], s["name"])),
                    "counts": counts, "empty": sys_empty, "read": with_dr},
        "copyRate": k.get("copyRate"), "trend": daily if len(daily) >= 3 else [],
        "proposals": shown, "allProposals": cards, "moreCount": more, "scopeAllLabel": SCOPE_ALL if osc_active else None,
        "details": {"byCluster": sorted(cov.get("byCluster") or [], key=lambda c: (c.get("pct") is None, c.get("pct") or 0)) if cov_ok else [],
                    "failures": fails, "failuresScopeAll": osc_active, "storage": pools, "storageScopeAll": osc_active,
                    "ownerTasks": tasks},
        "emptyReasons": reasons,
    }
