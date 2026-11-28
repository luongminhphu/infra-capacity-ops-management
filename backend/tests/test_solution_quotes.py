"""Giải pháp & báo giá → Báo giá hãng (S1): store a vendor quote read by bom.parse, totals per cost class, review edits,
confirm, rights by spend role, standard Excel + PDF summary. Synthetic files only (test_bom fixtures)."""
import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.database import SessionLocal
from app.solution.models import VendorQuote, VendorQuoteConfig, VendorQuoteLine

from test_bom import cisco_ccw, dell_configurator
from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)


def _clean():
    db = SessionLocal()
    for m in (VendorQuoteLine, VendorQuoteConfig, VendorQuote):
        db.query(m).delete()
    db.commit()
    db.close()


def _upload(c, data, name="quote.xlsx"):
    r = c.post("/api/solution/quotes", files={"file": (name, data)})
    assert r.status_code == 200, r.text
    return r.json()


def test_dell_quote_totals_per_unit_and_cost_classes(app_, editor):
    _clean()
    q = _upload(editor, dell_configurator(), "Dell R770.xlsx")
    assert (q["title"], q["vendor"], q["currency"], q["state"], q["layoutLabel"]) == ("DEMO_DC", "Dell", "USD", "read", "Dell Solutions Configurator")
    assert q["total"] == 34700                                                        # 17.000 × 2 servers + 700
    by = {x["key"]: x["amount"] for x in q["byClass"]}
    assert by == {"hw": 30800, "support": 3200, "subscription": 700}                  # (17.000 − 1.600 ProSupport) × 2; 0 đ base licence left out
    srv = q["configs"][0]
    assert (srv["qty"], srv["priceBasis"], srv["total"]) == (2, "per_unit", 34000)
    ps = next(i for i in srv["items"] if i["desc"].startswith("ProSupport"))
    assert (ps["costClass"], ps["termMonths"], ps["total"]) == ("support", 60, 1600)
    assert q["findings"] == []
    lst = editor.get("/api/solution/quotes").json()["items"]
    assert [(x["id"], x["total"], x["configs"]) for x in lst] == [(q["id"], 34700, 2)]       # same sum from SQL
    _clean()


def test_review_edits_reset_check_and_lock(app_, editor):
    _clean()
    q = _upload(editor, cisco_ccw())
    assert q["vendor"] == "Cisco" and q["total"] == 56520
    sw = q["configs"][0]
    dna = next(i for i in sw["items"] if i["pn"] == "C9300-DNA-A-3Y")
    assert (dna["listPrice"], dna["price"], dna["discountPct"], dna["costClass"]) == (3000, 1800, 40.0, "subscription")
    c = editor.post(f"/api/solution/quotes/{q['id']}/confirm", json={"rowVersion": q["rowVersion"]}).json()
    assert (c["state"], c["checkedBy"]) == ("checked", "editor1")
    assert editor.post(f"/api/solution/quotes/{q['id']}/confirm", json={"rowVersion": q["rowVersion"]}).status_code == 409   # stale
    body = {"rowVersion": c["rowVersion"], "vendor": "Cisco Systems", "quoteNo": "EST-77", "validUntil": "2026-12-31",
            "configs": [{"id": sw["id"], "category": "san_switch", "items": [{"id": dna["id"], "costClass": "sw", "termMonths": None}]}]}
    u = editor.put(f"/api/solution/quotes/{q['id']}", json=body).json()
    assert (u["state"], u["vendor"], u["quoteNo"], u["validUntil"]) == ("read", "Cisco Systems", "EST-77", "2026-12-31")
    cfg = u["configs"][0]
    assert cfg["category"] == "san_switch" and any(k == "Tốc độ" for k, _ in cfg["summary"])          # summary follows the category
    assert {x["key"]: x["amount"] for x in u["byClass"]}["sw"] == 3600
    bad = editor.put(f"/api/solution/quotes/{q['id']}", json={"rowVersion": u["rowVersion"], "quoteDate": "31/12/2026"})
    assert bad.status_code == 400 and "Ngày báo giá" in bad.json()["detail"]
    assert editor.put(f"/api/solution/quotes/{q['id']}", json={"rowVersion": 1, "title": "x"}).status_code == 409
    _clean()


def test_findings_line_arithmetic_and_missing_price():
    from app.solution import service
    db = SessionLocal()
    try:
        q = VendorQuote(title="t", currency="USD", warnings="[]")
        db.add(q)
        db.flush()
        c = VendorQuoteConfig(quote_id=q.id, seq=0, title="Server", category="server", qty=1, qty_mode="per_unit", price_basis="total")
        db.add(c)
        db.flush()
        db.add_all([VendorQuoteLine(config_id=c.id, seq=0, description="CPU", qty=2, price_minor=100000, total_minor=200000),
                    VendorQuoteLine(config_id=c.id, seq=1, description="RAM", qty=4, price_minor=50000, total_minor=180000),   # 4 × 500 ≠ 1.800
                    VendorQuoteLine(config_id=c.id, seq=2, description="Rail kit", qty=1),
                    VendorQuoteLine(config_id=c.id, seq=3, description="No OS", qty=1, empty=True)])
        db.flush()
        cfgs = service._load(db, q)
        f = service.findings(q, cfgs, service.totals(cfgs)["total"])
        assert [x["code"] for x in f] == ["PRICE", "LINE"]
        assert "1 dòng không có giá (Rail kit)" in f[0]["message"] and "4 × 500 ≠ 1.800" in f[1]["message"]
    finally:
        db.rollback()
        db.close()


def test_rights_exports_and_delete(app_, admin, editor):
    _clean()
    q = _upload(editor, cisco_ccw())
    viewer = _login(app_, "viewer1")
    assert viewer.get(f"/api/solution/quotes/{q['id']}").status_code == 200
    assert viewer.post("/api/solution/quotes", files={"file": ("q.xlsx", cisco_ccw())}).status_code == 403
    assert viewer.delete(f"/api/solution/quotes/{q['id']}").status_code == 403
    assert _login(app_, "nobody1").get("/api/solution/quotes").status_code == 403
    assert TestClient(app_).get("/api/solution/quotes").status_code == 401
    x = viewer.get(f"/api/solution/quotes/{q['id']}/export.xlsx")
    assert x.status_code == 200 and "bao-gia-hang-Cisco" in x.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(x.content))
    texts = {str(c.value) for r in wb["BOM"].iter_rows() for c in r if c.value is not None}
    assert {"Cisco", "Giá list (USD)", "% giảm"} <= texts
    p = viewer.get(f"/api/solution/quotes/{q['id']}/report.pdf")
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    assert editor.delete(f"/api/solution/quotes/{q['id']}").json() == {"ok": True}
    assert editor.get(f"/api/solution/quotes/{q['id']}").status_code == 404
    assert editor.post("/api/solution/quotes", files={"file": ("a.pdf", b"%PDF-1.7 x")}).status_code == 422
    from test_bom import _pdf_quote
    pq = _upload(editor, _pdf_quote(), "Q-77.pdf")
    assert (pq["total"], pq["statedTotal"], pq["findings"]) == (24800, 24800, [])
    _clean()


# ---------------------------------------------------------------- S2: hồ sơ giải pháp, phương án A / B / C
def _clean_cases():
    from app.solution.models import SolutionCase
    db = SessionLocal()
    db.query(SolutionCase).delete()
    db.commit()
    db.close()


def test_host_profile_read_from_a_server_summary():
    from app.solution.cases import host_profile_of
    assert host_profile_of([["CPU", "2 × Intel Xeon 6 Performance 6515P 2.3G, 16C/32T"], ["RAM", "256 GB (8 × 32GB RDIMM)"]]) == \
        {"sockets": 2, "coresPerSocket": 16, "ramGB": 256}
    assert host_profile_of([["CPU", "2 × Intel Xeon-Gold 6430 2.1GHz 32-core 270W"], ["RAM", "1 TB (16 × 64GB)"]]) == \
        {"sockets": 2, "coresPerSocket": 32, "ramGB": 1024}
    assert host_profile_of([["Model", "x"]]) == {"sockets": None, "coresPerSocket": None, "ramGB": None}


def test_case_options_capacity_check_against_the_quote(app_, editor):
    """20 VM × (4 vCPU, 16 GB); host 2×16C / 256 GB (Dell quote, 2 servers); defaults: 3:1, HT 2, RAM 1:1, 80 %, +20 %, N+1,
    15 % / year over 5 years, VMware reserve 2 cores / 16 GB. Per host: 144 vCPU / 192 GB at 80 % → RAM binds:
    384 GB / 192 = 2 hosts + 1 = 3 needed. Year 2: 320 × 1.15² = 423 GB → 3 + 1 = 4 hosts."""
    _clean(); _clean_cases()
    dell = _upload(editor, dell_configurator())
    srv = next(c for c in dell["configs"] if c["category"] == "server")
    c = editor.post("/api/solution/cases", json={"name": "Core Banking 2027", "customer": "Khách A"}).json()
    assert c["params"]["tco_years"] == 5 and c["options"] == []
    body = {"rowVersion": c["rowVersion"], "vms": [{"name": "APP", "qty": 20, "vcpu": 4, "ramGB": 16, "diskGB": 100}],
            "options": [{"name": "Dell R770", "platform": "vmware", "quoteIds": [dell["id"]], "hostConfigId": srv["id"]},
                        {"name": "Dell R770 × 3", "platform": "vmware", "quoteIds": [dell["id"]], "hostConfigId": srv["id"], "hosts": 3},
                        {"name": "Dell R770 × 5", "platform": "vmware", "quoteIds": [dell["id"]], "hostConfigId": srv["id"], "hosts": 5}]}
    r = editor.put(f"/api/solution/cases/{c['id']}", json=body)
    assert r.status_code == 200, r.text
    a, b, c5 = r.json()["options"]
    assert [o["label"] for o in (a, b, c5)] == ["A", "B", "C"]
    assert a["host"] == {"sockets": 2, "coresPerSocket": 16, "ramGB": 256, "hosts": 2} and a["fromQuote"]["hosts"] == 2
    assert (a["check"]["hostsNeeded"], a["check"]["gap"], a["check"]["level"], a["check"]["binding"]) == (3, -1, "bad", "RAM")
    assert a["verdict"].startswith("Thiếu 1 host: cần 3, phương án có 2")
    assert (b["check"]["gap"], b["check"]["expandYear"], b["check"]["level"]) == (0, 2, "warn")
    assert round(b["check"]["ramPct"], 1) == 53.3 and round(b["check"]["failure"]["ramPct"], 1) == 80.0 and b["check"]["failure"]["ok"]
    assert (c5["check"]["expandYear"], c5["check"]["level"]) == (None, "ok") and c5["verdict"] == "Đủ cho 5 năm, kể cả N+1, dư 2 host."
    assert a["quotes"][0]["total"] == 34700 and r.json()["demand"]["ramPlannedGB"] == 384
    # Nutanix reserves 4 cores / 48 GB per host: 208 GB usable → 384 / 166,4 → 3 + 1 = 4 hosts with the same servers
    r2 = editor.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": r.json()["rowVersion"],
                    "options": [{"id": b["id"], "platform": "nutanix", "quoteIds": [dell["id"]], "hostConfigId": srv["id"], "hosts": 3}]})
    (only,) = r2.json()["options"]
    assert only["id"] == b["id"] and only["label"] == "A" and only["check"]["hostsNeeded"] == 4
    assert editor.get("/api/solution/cases").json()["items"][0]["options"] == 1
    _clean(); _clean_cases()


def test_case_validation_lock_and_rights(app_, editor):
    _clean(); _clean_cases()
    c = editor.post("/api/solution/cases", json={"name": "X"}).json()
    put = lambda body: editor.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": c["rowVersion"], **body})  # noqa: E731
    assert put({"params": {"cpu_ratio": 0}}).status_code == 400
    assert put({"vms": [{"name": "a", "vcpu": -1}]}).status_code == 400
    assert put({"options": [{"quoteIds": [999999]}]}).json()["detail"] == "Báo giá hãng không tồn tại."
    assert put({"options": [{}] * 5}).json()["detail"] == "Tối đa 4 phương án."
    assert put({"options": [{"hosts": 0}]}).json()["detail"] == "Số host phải là số nguyên từ 1 đến 500."
    ok = put({"name": "Y"})
    assert ok.status_code == 200 and ok.json()["name"] == "Y"
    assert put({"name": "Z"}).status_code == 409                                          # stale rowVersion
    viewer = _login(app_, "viewer1")
    assert viewer.get(f"/api/solution/cases/{c['id']}").status_code == 200
    assert viewer.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": 2}).status_code == 403
    assert editor.post("/api/solution/cases", json={"name": " "}).status_code == 400
    assert editor.delete(f"/api/solution/cases/{c['id']}").json() == {"ok": True}
    _clean_cases()


# ---------------------------------------------------------------- S3: TCO + storage, S1: tổng hãng ghi
def test_tco_schedule_renewals_licence_windows():
    from app.solution import tco
    lines = [{"amount": 1000.0, "costClass": "hw", "termMonths": None}, {"amount": 300.0, "costClass": "support", "termMonths": 36},
             {"amount": 120.0, "costClass": "subscription", "termMonths": 12}, {"amount": 50.0, "costClass": "service", "termMonths": None}]
    s = tco.schedule(lines, 5, license_year=10.0, one_off_extra=5.0)
    assert [r["total"] for r in s["yearly"]] == [1485.0, 130.0, 130.0, 230.0, 230.0]   # support 300/36×12 = 100 / year from year 4
    assert (s["capex"], s["tco"]) == (1055.0, 2205.0)
    assert tco.hypervisor_license("vmware", 2, 12, 3, 100)["coresTotal"] == 96            # 16 cores per CPU minimum
    assert tco.hypervisor_license("proxmox", 2, 32, 3, 100)["unit"] == "socket"
    assert tco.windows_datacenter_packs(1, 4, 2) == 16 and tco.windows_datacenter_packs(2, 24, 3) == 72   # ≥ 16 cores / host


def test_case_tco_storage_and_conclusion(app_, editor):
    """Dell quote (per unit: hw 15.400 + ProSupport 60 tháng 1.600 USD; DAP orchestrator 700 USD / 1 năm), rate 25.000.
    C = 5 hosts (× 2,5 the 2 quoted): Y1 hw 77.000 × 25.000 = 1.925 tr + Windows 80 packs × 1 tr + ProSupport 8.000 + DAP 700
    (217,5 tr) + VVF 160 cores × 3 tr = 480 tr → 2.702,5 tr; Y2–5: DAP 17,5 tr + 480 tr → TCO 4.692,5 tr.
    B = 3 hosts, licence in the quote: 1.155 + 120 + 17,5 = 1.292,5 tr, then 17,5 tr / year → 1.362,5 tr — cheaper, but THEO DÕI
    (short from year 2, expansion not priced), so C is the answer."""
    _clean(); _clean_cases()
    dell = _upload(editor, dell_configurator())
    srv = next(c for c in dell["configs"] if c["category"] == "server")
    c = editor.post("/api/solution/cases", json={"name": "TCO"}).json()
    opt = lambda hosts, **kw: {"platform": "vmware", "quoteIds": [dell["id"]], "hostConfigId": srv["id"], "hosts": hosts, **kw}  # noqa: E731
    body = {"rowVersion": c["rowVersion"], "vms": [{"name": "APP", "qty": 20, "vcpu": 4, "ramGB": 16, "diskGB": 100}],
            "options": [opt(None), opt(3), opt(5, costs={"hvMode": "per_core", "hvPrice": 3_000_000, "windows": True, "winPackPrice": 1_000_000})]}
    r = editor.put(f"/api/solution/cases/{c['id']}", json=body).json()
    a, b, cc = r["options"]
    assert a["tco"]["missing"] == "Báo giá bằng USD — nhập tỷ giá của hồ sơ." and r["compare"]["best"] is None
    r = editor.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": r["rowVersion"], "fxUsdVnd": 25000}).json()
    a, b, cc = r["options"]
    assert (cc["tco"]["scale"], cc["tco"]["windowsPacks"], cc["tco"]["license"]["coresTotal"]) == (2.5, 80, 160)
    assert [round(y["total"]) for y in cc["tco"]["yearly"]] == [2_702_500_000] + [497_500_000] * 4
    assert round(cc["tco"]["tco"]) == 4_692_500_000 and round(b["tco"]["tco"]) == 1_362_500_000
    assert r["compare"]["best"] == "C" and (r["compare"]["able"], r["compare"]["total"]) == (1, 3)
    assert r["compare"]["headline"] == "Phương án C là phương án duy nhất đủ 5 năm (TCO 4,69 tỷ)."
    assert r["compare"]["detail"] == ("Đắt hơn A 3,75 tỷ (thiếu 1 host), B 3,33 tỷ (phải thêm host từ năm thứ 2). Phạm vi chi phí khác nhau: "
                                      "A chỉ báo giá; B chỉ báo giá; C gồm license hypervisor theo năm và Windows Server.")
    assert r["compare"]["text"] == r["compare"]["headline"] + " " + r["compare"]["detail"]
    assert round(r["compare"]["byLabel"]["B"]["vsBest"]) == -3_330_000_000
    assert round(r["compare"]["byLabel"]["C"]["perVmMonth"]) == 3_910_417                      # 4.692,5 tr / 20 VM / 60 tháng
    assert round(r["compare"]["byLabel"]["B"]["vsBestPct"]) == -71
    # SAN storage: need 20 × 100 GB × 1,2 × 1,25 = 3.000 GB; 2 TB usable is short → CẢNH BÁO
    r = editor.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": r["rowVersion"],
                   "options": [{**opt(5), "id": cc["id"], "usableTB": 2}]}).json()
    (only,) = r["options"]
    assert (only["storage"]["neededGB"], only["storage"]["ok"], only["check"]["level"]) == (3000, False, "bad")
    assert "Thiếu storage: cần 3 TB, có 2 TB." in only["verdict"]
    bad = editor.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": r["rowVersion"], "options": [{**opt(5), "costs": {"hvMode": "x"}}]})
    assert bad.status_code == 400
    _clean(); _clean_cases()


def test_raw_capacity_and_stated_total_finding():
    from app.solution.cases import raw_gb
    assert raw_gb([["Dung lượng thô", "92.16 TB"]], "storage") == 92160
    assert raw_gb([["Ổ đĩa", "4 × 3.84TB SSD SATA; 2 × 960GB M.2 (BOSS)"]], "server") == 15360    # boot drives left out
    assert raw_gb([["Ổ đĩa", ""]], "server") is None


def test_case_reports_pdf_and_excel(app_, editor):
    _clean(); _clean_cases()
    dell = _upload(editor, dell_configurator())
    srv = next(c for c in dell["configs"] if c["category"] == "server")
    c = editor.post("/api/solution/cases", json={"name": "Báo cáo"}).json()
    editor.put(f"/api/solution/cases/{c['id']}", json={"rowVersion": c["rowVersion"], "fxUsdVnd": 25000,
               "vms": [{"name": "APP", "qty": 20, "vcpu": 4, "ramGB": 16, "diskGB": 100}],
               "options": [{"platform": "vmware", "quoteIds": [dell["id"]], "hostConfigId": srv["id"], "hosts": 5}]})
    viewer = _login(app_, "viewer1")
    p = viewer.get(f"/api/solution/cases/{c['id']}/report.pdf")
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    x = viewer.get(f"/api/solution/cases/{c['id']}/report.xlsx")
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["So sánh", "TCO theo năm", "Nhu cầu VM"]
    vals = {r[0]: r[1] for r in wb["So sánh"].iter_rows(values_only=True) if r and r[0]}
    assert vals["Số host cần (N+x)"] == 3 and vals["Kết luận"] == "AN TOÀN" and round(vals["TCO 5 năm (VND)"]) == 2_212_500_000   # 1.925 + 200 + 17,5 tr, then 17,5 tr / year
    from app.report_solution import case_html
    from app.solution import cases
    db = SessionLocal()
    try:
        html = case_html(cases.out(db, db.get(cases.SolutionCase, c["id"])), "<script>x</script>")
    finally:
        db.close()
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html                 # names are escaped
    _clean(); _clean_cases()


def test_case_created_with_vms_and_params_in_one_request(app_, editor):
    _clean_cases()
    body = {"name": "Từ Sizing", "customer": "Khách B",
            "vms": [{"name": "APP", "qty": 3, "vcpu": 4, "ramGB": 16, "diskGB": 100, "note": ""}],
            "params": {"cpu_ratio": 4, "pick_profile": "", "host_override": 0, "advisory": {}}}
    r = editor.post("/api/solution/cases", json=body)
    assert r.status_code == 200, r.text
    got = editor.get(f"/api/solution/cases/{r.json()['id']}").json()
    assert got["vms"][0]["qty"] == 3 and got["vms"][0]["ramGB"] == 16 and got["params"]["cpu_ratio"] == 4
    assert editor.post("/api/solution/cases", json={"name": "X", "params": {"cpu_ratio": 0}}).status_code == 400
    assert editor.post("/api/solution/cases", json={"name": "X", "vms": [{"name": "a", "vcpu": -1}]}).status_code == 400
    assert _login(app_, "viewer1").post("/api/solution/cases", json=body).status_code == 403
    _clean_cases()
