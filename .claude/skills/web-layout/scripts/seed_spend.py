#!/usr/bin/env python3
"""Seed a running ICO demo with Chi phí & Hợp đồng data so every page and every state of the chain shows.

usage: ICO_PASS='<admin password>' python3 seed_spend.py [--url http://localhost:8765] [--user admin]

Only the public API, only the standard library (no direct DB writes: nothing a real flow cannot create).
Safe to run again: each record is looked up by its title first and skipped when it exists; later steps
(instalments, status moves) only run while the record is still in the earlier state.
Not seeded: vendor files of quotations (two file-less quotations per package are), the AI split (done by hand through the items API).
Systems, OME, ServiceDesk Plus and rollout plans are seeded by seed_demo.py.
"""
import argparse
import datetime as dt
import http.cookiejar
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from xml.sax.saxutils import escape

TODAY = dt.date.today()
Y = TODAY.year
D = lambda days: (TODAY + dt.timedelta(days=days)).isoformat()  # noqa: E731


# ---------------------------------------------------------------- tiny HTTP client
class Api:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None, query=None, form=None, file=None):
        """file = (field, filename, bytes, mime); form = extra text fields. Returns parsed JSON (or None)."""
        url = self.base + path + ("?" + urllib.parse.urlencode(query) if query else "")
        headers, data = {"Accept": "application/json"}, None
        if file or form:
            b = uuid.uuid4().hex
            buf = io.BytesIO()
            for k, v in (form or {}).items():
                buf.write(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
            if file:
                f, name, raw, mime = file
                buf.write(f'--{b}\r\nContent-Disposition: form-data; name="{f}"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode())
                buf.write(raw + b"\r\n")
            buf.write(f"--{b}--\r\n".encode())
            data, headers["Content-Type"] = buf.getvalue(), f"multipart/form-data; boundary={b}"
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            with self.op.open(urllib.request.Request(url, data=data, method=method, headers=headers), timeout=120) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            raise SystemExit(f"{method} {path} -> {e.code}: {detail}")
        return json.loads(raw) if raw else None

    get = lambda self, p, **q: self.call("GET", p, query=q or None)  # noqa: E731
    post = lambda self, p, body=None: self.call("POST", p, body if body is not None else {})  # noqa: E731
    put = lambda self, p, body: self.call("PUT", p, body)  # noqa: E731


# ---------------------------------------------------------------- generated sample files
def make_pdf(title, pages=3):
    """A valid PDF of `pages` A4 pages (Helvetica, ASCII text), built from bytes."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(pages))
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Kids[{kids}]/Count {pages}>>".encode(),
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i in range(pages):
        s = f"BT /F1 20 Tf 72 740 Td ({title} - page {i + 1}) Tj ET".encode()
        objs.append(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 3 0 R>>>>/Contents {5 + 2 * i} 0 R>>".encode())
        objs.append(b"<</Length %d>>\nstream\n" % len(s) + s + b"\nendstream")
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    return bytes(out + f"trailer\n<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{x}\n%%EOF\n".encode())


NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _p(text, num=None):
    pr = f'<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="{num}"/></w:numPr></w:pPr>' if num else ""
    return f"<w:p>{pr}<w:r><w:t>{escape(text)}</w:t></w:r></w:p>"


def _tbl(rows):
    cols = len(rows[0])
    grid = "<w:tblGrid>" + '<w:gridCol w:w="3000"/>' * cols + "</w:tblGrid>"
    body = "".join("<w:tr>" + "".join(f'<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr>{_p(c)}</w:tc>' for c in r) + "</w:tr>" for r in rows)
    return f"<w:tbl>{grid}{body}</w:tbl>"


def make_docx(blocks):
    """Minimal .docx from stdlib: blocks = ("p", text) | ("h", text, numbered heading) | ("li", text, bullet) | ("t", rows)."""
    kind = {"p": lambda a: _p(a), "h": lambda a: _p(a, 1), "li": lambda a: _p(a, 2), "t": _tbl}
    body = "".join(kind[b[0]](b[1]) for b in blocks)
    lvl = lambda fmt: f'<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="%1."/></w:lvl>'  # noqa: E731
    numbering = (f'<w:numbering {NS}><w:abstractNum w:abstractNumId="0">{lvl("decimal")}</w:abstractNum>'
                 f'<w:abstractNum w:abstractNumId="1">{lvl("bullet")}</w:abstractNum>'
                 '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num><w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num></w:numbering>')
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/></Relationships>',
        "word/numbering.xml": '<?xml version="1.0" encoding="UTF-8"?>' + numbering,
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?><w:document {NS}><w:body>{body}<w:sectPr/></w:body></w:document>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, c in parts.items():
            z.writestr(n, c)
    return buf.getvalue()


TEMPLATE = make_docx([
    ("p", "TỜ TRÌNH"),
    ("t", [["Về việc:", "Mẫu"], ["Đề xuất bởi:", "Phòng"], ["Trình đến:", "Lãnh đạo"], ["Thời gian:", "Ngày 01 tháng 01 năm 2020"]]),
    ("p", "Kính gửi: Lãnh đạo"),
    ("h", "Mục đích"), ("p", "Nội dung mẫu."), ("li", "Ý mẫu"),
    ("h", "Dự toán chi phí"), ("p", "Bảng chi phí mẫu."),
    ("h", "Phê duyệt"),
    ("t", [["Đề xuất", "Họ và tên: A\nChức vụ: B", "Chữ ký"], ["Kiểm soát", "Họ và tên: C\nChức vụ: D", "Chữ ký"],
           ["Phê duyệt", "Họ và tên: E\nChức vụ: F", "Chữ ký"]]),
])


def contract_docx(title):
    return make_docx([("p", f"HỢP ĐỒNG {title}"), ("h", "Phạm vi dịch vụ"), ("p", "Nhà cung cấp cung cấp dịch vụ theo phụ lục kèm theo."),
                      ("h", "Giá trị và thanh toán"), ("p", "Thanh toán theo các đợt ghi trong hợp đồng.")])


# ---------------------------------------------------------------- seed
class Seed:
    def __init__(self, api):
        self.a = api
        self.rows = []       # (kind, detail GET path, label of the instalment or None)
        self.notes = []

    def track(self, kind, path):
        self.rows.append((kind, path))

    # -- lookup helpers
    def opex(self, title, fy):
        got = self.a.get("/api/spend/opex", fy=fy, q=title[:100], size=50, status="all")["items"]
        return next((i for i in got if i["title"] == title), None)

    def make_opex(self, title, fy, body):
        it = self.opex(title, fy)
        if it:
            return it
        return self.a.post("/api/spend/opex", {"title": title, "fiscalYear": fy, **body})

    def contract(self, kind, code, title):
        got = self.a.get("/api/spend/contracts", **{kind: code})
        c = next((c for c in got if c["title"] == title), None)
        return c or self.a.post("/api/spend/contracts", {"title": title, f"{kind}Code": code})

    def sign(self, c):
        if c["status"] == "draft" and not c["currentVersion"]:     # archived contract: signed scan straight away
            c = self.a.call("POST", f"/api/spend/contracts/{c['code']}/sign", form={"signedAt": D(-60)},
                            file=("file", f"{c['code']}-signed.pdf", make_pdf(c["code"], 2), "application/pdf"))
        return c

    def draft_to_final(self, c, upload_only=False):
        if c["status"] == "draft" and not c["currentVersion"]:
            self.a.call("POST", f"/api/spend/contracts/{c['code']}/versions", form={"editorParty": "legal", "baseVersion": 0, "note": "Bản đầu"},
                        file=("file", f"{c['code']}-v1.docx", contract_docx(c["title"]),
                              "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
            c = self.a.get(f"/api/spend/contracts/{c['code']}")
        if not upload_only and c["status"] in ("draft", "negotiating"):
            c = self.a.post(f"/api/spend/contracts/{c['code']}/finalize")
        return c

    def payments(self, c, rows):
        """rows = [(title, amount, dueDate)], created once (the contract has none yet); returns the instalments."""
        base = f"/api/spend/contracts/{c['code']}/payments"
        cur = self.a.get(base)
        if not cur["items"]:
            for t, amount, due in rows:
                cur = self.a.post(base, {"title": t, "amount": amount, "dueDate": due, "documents": [
                    {"name": "Hóa đơn VAT", "required": True}, {"name": "Biên bản nghiệm thu", "required": True}, {"name": "Đề nghị thanh toán", "required": True}]})
        return cur["items"]

    def advance(self, c, p, to):
        """pending -> submitted (all documents ticked) -> paid, only while the instalment is still behind `to`."""
        base = f"/api/spend/contracts/{c['code']}/payments/{p['id']}"
        if p["status"] == "pending" and to in ("submitted", "paid"):
            for d in p["documents"]:
                self.a.put(f"{base}/documents/{d['id']}", {"done": True})
            self.a.post(f"{base}/submit")
            p["status"] = "submitted"
        if p["status"] == "submitted" and to == "paid":
            self.a.post(f"{base}/paid", {"paidAt": D(-45)})

    def prices(self, items):
        return [{"categoryId": cat, "vendorName": v, "description": d, "quantity": q, "amountNet": n, "vatPct": 10,
                 "coverageYears": cov} for cat, v, d, q, n, cov in items]

    # -- main
    def run(self):
        a = self.a
        meta = a.get("/api/spend/meta")
        fy = meta["currentFiscalYear"]
        cats = [c["id"] for c in meta["categories"] if c["active"]][:3]
        if len(cats) < 3:
            raise SystemExit("Cần ít nhất 3 nhóm chi phí đang dùng (Cài đặt → Chi phí).")
        c_hw, c_sw, c_dc = cats
        vendors = ["Công ty TNHH Dell Technologies Việt Nam", "Công ty CP Hạ tầng Số Thăng Long",
                   "Công ty TNHH Giải pháp An ninh Mạng Bảo Minh", "Công ty CP Viễn thông Quang Minh"]
        have = {v["name"] for v in meta["vendors"]}
        for v in vendors:
            if v not in have:
                a.post("/api/spend/vendors", {"name": v})
        v_dell, v_tl, v_bm, v_qm = vendors
        own = {"ownerName": "Nguyễn Minh Khôi", "ownerEmail": "khoi.nguyen@example.vn", "billingCycle": "yearly", "vatPct": 10}
        span = {"startDate": f"{Y}-01-01", "endDate": f"{Y}-12-31"}
        big = {"startDate": f"{Y}-01-01", "endDate": f"{Y + 1}-12-31"}

        # (a) paying: signed contract, 3 instalments (paid / submitted / waiting for documents, overdue)
        ta = "Bảo hành và hỗ trợ máy chủ Dell PowerEdge R760 (24 máy) – 24 tháng"
        oa = self.make_opex(ta, fy, {**own, **big, "categoryId": c_hw, "vendorName": v_dell, "amountNet": 1_320_000_000, "contractRef": "HD-DELL-2026",
                                    "description": "Bảo hành ProSupport Plus 24x7, linh kiện thay trong 4 giờ."})
        ca = self.sign(self.contract("opex", oa["code"], "Hợp đồng bảo hành máy chủ Dell PowerEdge 2026–2027"))
        pa = self.payments(ca, [("Đợt 1 – 40% khi ký hợp đồng", 580_800_000, D(-90)), ("Đợt 2 – 30% sau nghiệm thu quý 3", 435_600_000, D(-20)),
                                ("Đợt 3 – 30% sau nghiệm thu quý 4", 435_600_000, D(-12))])
        self.advance(ca, pa[0], "paid")
        self.advance(ca, pa[1], "submitted")
        # (b) draft contract with a v1 and one waiting instalment (the contract has not reached the payment step)
        tb = "Gia hạn license VMware vSphere Enterprise Plus (96 core)"
        ob = self.make_opex(tb, fy, {**own, **span, "categoryId": c_sw, "vendorName": v_tl, "amountNet": 860_000_000, "description": "Subscription 12 tháng."})
        cb = self.draft_to_final(self.contract("opex", ob["code"], "Hợp đồng gia hạn VMware vSphere 2027"), upload_only=True)
        self.payments(cb, [("Thanh toán 100% sau khi ký", 946_000_000, D(30))])
        # (c) final contract waiting for the signed scan
        tc = "Thuê kênh truyền Internet và MPLS dự phòng DC – DR"
        oc = self.make_opex(tc, fy, {**own, **span, "categoryId": c_dc, "vendorName": v_qm, "amountNet": 540_000_000, "billingCycle": "quarterly"})
        cc = self.draft_to_final(self.contract("opex", oc["code"], "Hợp đồng thuê kênh truyền Quang Minh 2027"))
        # (d) no contract, large budget (over the proposal threshold when the admin sets one)
        td = "Dịch vụ giám sát an ninh mạng SOC 24x7"
        od = self.make_opex(td, fy, {**own, **span, "categoryId": c_dc, "vendorName": v_bm, "amountNet": 2_400_000_000, "description": "Gói SOC thuê ngoài, 12 tháng."})
        # (e) renewal: last year's line, then renew it
        te = "Bảo hành hệ thống lưu trữ Pure Storage FlashArray//X"
        prev = self.make_opex(te, fy - 1, {**own, "startDate": f"{Y - 1}-01-01", "endDate": f"{Y - 1}-12-31", "categoryId": c_hw, "vendorName": v_tl,
                                           "amountNet": 410_000_000})
        oe = self.opex(te, fy)
        if not oe and prev["status"] == "active":
            oe = a.post(f"/api/spend/opex/{prev['code']}/renew", {})
        # (f) stopped
        tf = "License giám sát hạ tầng SolarWinds (đã thay bằng Zabbix)"
        of = self.make_opex(tf, fy, {**own, **span, "categoryId": c_sw, "vendorName": v_bm, "amountNet": 150_000_000})
        if of["status"] == "active":
            a.post(f"/api/spend/opex/{of['code']}/stop", {"reason": "Đã chuyển sang Zabbix, không gia hạn."})
        # (g) / (h) lines carrying a submitted / an approved proposal
        og = self.make_opex("Mua license Veeam Backup & Replication Universal (200 VM)", fy, {
            **own, **span, "categoryId": c_sw, "vendorName": v_tl, "amountNet": 690_000_000, "status": "planned"})
        oh = self.make_opex("Gia hạn Microsoft Enterprise Agreement 2027", fy, {**own, **span, "categoryId": c_sw, "vendorName": v_bm, "amountNet": 1_750_000_000})

        # Capex: 1 waiting for approval, 2 approved without contract, 3 in progress with signed contract + instalments
        cap1 = self.capex("Mở rộng cluster vSphere cho DC chính – 4 máy chủ Dell R760", fy, "draft", [
            (c_hw, v_dell, "Máy chủ Dell PowerEdge R760 (2x Xeon, 1 TB RAM)", 4, 1_680_000_000, 3)])
        cap2 = self.capex("Nâng cấp hệ thống lưu trữ Pure FlashArray cho DR", fy, "approved", [
            (c_hw, v_tl, "Pure FlashArray//X50 (60 TB hữu dụng)", 1, 2_100_000_000, 3), (c_dc, v_tl, "Dịch vụ triển khai và di chuyển dữ liệu", 1, 180_000_000, 0)])
        cap3 = self.capex("Triển khai hệ thống sao lưu NetBackup Appliance 5250", fy, "in_progress", [
            (c_hw, v_bm, "Veritas NetBackup Appliance 5250 (96 TB)", 1, 1_450_000_000, 3)])
        cc3 = self.sign(self.contract("capex", cap3["code"], "Hợp đồng cung cấp và triển khai NetBackup Appliance"))
        p3 = self.payments(cc3, [("Đợt 1 – 50% tạm ứng", 797_500_000, D(-50)), ("Đợt 2 – 50% sau nghiệm thu", 797_500_000, D(45))])
        self.advance(cc3, p3[0], "paid")

        # Proposals: draft (Capex 1), submitted (g), approved (h)
        tpl = self.template()
        self.proposal(tpl, "Tờ trình mở rộng cluster vSphere cho DC chính", {"capexCode": cap1["code"]}, "draft")
        self.proposal(tpl, "Tờ trình mua license Veeam Backup & Replication", {"opexCodes": [og["code"]]}, "submitted")
        self.proposal(tpl, "Tờ trình gia hạn Microsoft Enterprise Agreement 2027", {"opexCodes": [oh["code"]]}, "approved")

        # Document bundles: one linked to Opex (a) (items saved, not split), one to its contract (split)
        self.bundle("Hồ sơ thanh toán đợt 1 – bảo hành Dell PowerEdge", [{"kind": "opex", "id": oa["id"]}],
                    ["payment_request", "invoice", "handover"], split=False)
        self.bundle("Hợp đồng và phụ lục bảo hành Dell PowerEdge", [{"kind": "contract", "id": ca["id"]}],
                    ["contract", "contract_annex", "acceptance"], split=True)

        # quote requests (So sánh báo giá) and IT / renovation projects (Quản lý dự án): the list -> page checks need >= 2 rows each
        have_q = {q["title"] for q in a.get("/api/spend/quotes")}
        for t, ws, est in (("Cáp quang và patch panel tầng FL6", "cabling", 480_000_000), ("Thiết bị mạng core switch cho DC phụ", "network", 1_250_000_000)):
            if t not in have_q:
                a.post("/api/spend/quotes", {"title": t, "workstream": ws, "estimateAmount": est, "description": "Gói demo cho kiểm tra giao diện."})
        for q in a.get("/api/spend/quotes"):      # two vendor quotations (no file) so the evaluation tab has rows to score
            for v in ("Công ty Mạng Demo A", "Công ty Mạng Demo B")[q.get("quotations", 0):]:
                a.call("POST", f"/api/spend/quotes/{q['code']}/quotations", form={"vendorName": v})
        have_p = {p["name"] for p in a.get("/api/spend/renovations")}
        for body in ({"kind": "it", "name": "Dự án nâng cấp hạ tầng mạng DC (demo)", "year": Y},
                     {"kind": "renovation", "name": "Cải tạo văn phòng tầng 6 (demo)", "year": Y, "floor": "FL6"}):
            if body["name"] not in have_p:
                a.post("/api/spend/renovations", body)

        # next-year budget plan: one draft (lines come from the data above); a second run finds it and skips
        plans = a.get("/api/spend/plans")["items"]
        if not any(x["status"] in ("draft", "submitted") for x in plans):
            a.post("/api/spend/plans", {})

        for o in (oa, ob, oc, od, prev, oe, of, og, oh):
            if o:
                self.track("Opex", f"/api/spend/opex/{o['code']}")
        for c in (ca, cb, cc, cc3):
            self.track("Hợp đồng", f"/api/spend/contracts/{c['code']}")
        for p in (cap1, cap2, cap3):
            self.track("Capex", f"/api/spend/capex/{p['code']}")

    def capex(self, name, fy, target, items):
        got = self.a.get("/api/spend/capex", fy=fy, q=name[:100])
        p = next((p for p in got if p["name"] == name), None) or self.a.post("/api/spend/capex", {
            "name": name, "fiscalYear": fy, "ownerName": "Trần Quốc Bảo", "goLiveDate": f"{Y + 1}-03-31", "description": "Dự án demo cho kiểm tra giao diện.",
            "items": self.prices(items)})
        order = ("draft", "approved", "in_progress")
        for step in order[order.index(p["status"]) + 1:order.index(target) + 1]:
            p = self.a.post(f"/api/spend/capex/{p['code']}/status", {"status": step})
        return p

    def template(self):
        got = self.a.get("/api/spend/proposals/templates")
        t = next((t for t in got if t["name"] == "Mẫu A – Tờ trình mua sắm (demo)"), None)
        if t:
            return t
        return self.a.call("POST", "/api/spend/proposals/templates", form={"kind": "A", "name": "Mẫu A – Tờ trình mua sắm (demo)"},
                           file=("file", "mau-a.docx", TEMPLATE, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))

    def proposal(self, tpl, subject, link, target):
        p = next((p for p in self.a.get("/api/spend/proposals") if p["subject"] == subject), None)
        if not p:
            p = self.a.post("/api/spend/proposals", {"kind": "A", "templateId": tpl["id"], "subject": subject, "department": "Phòng Hạ tầng IT",
                                                    "contextNote": "Dữ liệu demo.", **link})
            if target != "draft":
                self.a.post(f"/api/spend/proposals/{p['code']}/generate", {"useAi": False})
        for cmd, src in (("submit", "draft"), ("approve", "submitted")):
            if p["status"] == src and (target == "approved" or (target == "submitted" and cmd == "submit")):
                p = self.a.post(f"/api/spend/proposals/{p['code']}/status/{cmd}")
        self.track("Tờ trình", f"/api/spend/proposals/{p['code']}")
        return p

    def bundle(self, title, links, cats, split):
        got = self.a.get("/api/doc-bundles", q=title[:70])["items"]
        b = next((b for b in got if b["title"] == title), None)
        if not b:
            b = self.a.call("POST", "/api/doc-bundles", form={"title": title, "links": json.dumps(links)},
                            file=("file", "ho-so.pdf", make_pdf(title.encode("ascii", "ignore").decode() or "bundle"), "application/pdf"))
        if b["status"] == "uploaded":
            b = self.a.put(f"/api/doc-bundles/{b['code']}/items", {"rowVersion": b["rowVersion"], "items": [
                {"category": c, "pageFrom": i + 1, "pageTo": i + 1, "title": c.replace("_", " ").title()} for i, c in enumerate(cats)]})
        if split and b["status"] == "review":
            b = self.a.post(f"/api/doc-bundles/{b['code']}/split", {"rowVersion": b["rowVersion"]})
        self.track("Hồ sơ chứng từ", f"/api/doc-bundles/{b['code']}")

    def report(self):
        print(f"{'Mã':<18}{'Loại':<18}Trạng thái")
        for kind, path in self.rows:
            d = self.a.get(path)
            print(f"{d['code']:<18}{kind:<18}{d.get('statusLabel') or d.get('status')}")
            if kind == "Hợp đồng":
                for p in self.a.get(path + "/payments")["items"]:
                    print(f"{'  ' + d['code'] + '#' + str(p['seq']):<18}{'Đợt thanh toán':<18}{p['statusLabel']} · {p['dueLabel']}"
                          + (f" · thiếu {len(p['requiredMissing'])} hồ sơ" if p["status"] == "pending" and p["requiredMissing"] else ""))
        open_ = self.a.get("/api/spend/payments", status="open")
        print("Đợt chưa trả:", open_["global"])
        print("Workflow summary:", json.dumps(self.a.get("/api/spend/workflow/summary"), ensure_ascii=False)[:600])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", default="http://localhost:8765")
    ap.add_argument("--user", default="admin")
    args = ap.parse_args()
    password = os.environ.get("ICO_PASS")
    if not password:
        sys.exit("Đặt ICO_PASS = mật khẩu admin của demo.")
    api = Api(args.url)
    api.call("POST", "/api/auth/login", {"username": args.user, "password": password})
    s = Seed(api)
    s.run()
    s.report()


if __name__ == "__main__":
    main()
