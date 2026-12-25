"""Finance pages (UI9-8), run in node: the pre-submit warning of next year's plan and what a list filter remembers."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _js(name, pattern):
    return re.search(pattern, (VIEWS / name).read_text(encoding="utf-8"), re.S | re.M).group(0)


def _run(name, fn, code):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    src = _js(name, rf"^function {fn}\(.*?^}}")
    return json.loads(subprocess.run([node, "-e", src + "\n" + code], capture_output=True, text=True, check=True).stdout)


def test_submit_check_counts_unpriced_and_excluded_lines():
    line = lambda title, amount, included=True, applied=None: {"title": title, "amountNet": amount, "included": included, "appliedCode": applied}
    plan = {"fiscalYear": 2027, "summary": {"total": 5000, "count": 6},
            "lines": [line("A", 0), line("B", 0), line("C", 0), line("D", 0), line("E", 0, False), line("F", 0, True, "CPX-1"), line("G", 100)]}
    html = _run("spend_plan.js", "bpSubmitCheck",
                _js("spend_plan.js", r"^const bpUnpriced = .*?$") + f"""
let html = ''; const BP_DEVICE = () => true, spMoney = v => v + ' đ', esc = String, uiLevelPill = l => l, uiPanelDialog = (t, b) => {{ html = b; }};
const box = {{ querySelector: () => null, querySelectorAll: () => [], addEventListener() {{}} }}, $ = () => box;
bpSubmitCheck({json.dumps(plan)}); console.log(JSON.stringify(html))""")
    assert "Tổng 5000 đ sau VAT, 6 dòng, 1 dòng bị loại." in html
    assert "4 dòng chưa có giá dự toán (0 đ)" in html
    assert re.findall(r">([A-G])</button>", html) == ["A", "B", "C", "D"]      # every unpriced line opens from the list


def test_list_filter_does_not_remember_search_text():
    saved = _run("spend.js", "spFilterSync",
                 "let saved; const uiSetHashParams = () => {}, spFilterPrefs = () => ({}), uiSetPref = (k, v) => { saved = v; };\n"
                 "spFilterSync('opex', {q: 'dell', status: 'active', ven: ''});\nconsole.log(saved)")
    assert saved == {"opex": "status=active"}


def test_batch_payment_partial_failure_keeps_undo():
    code = """
let save, toast, asked = '', closed = 0; const undone = [];
const F = { paidAt: { value: '2026-12-24' }, paymentRef: { value: '' } }, $ = () => F, esc = String, spMoney = String;
const payBatchable = () => [1, 2, 3].map(id => ({ id, contractCode: 'HD-1', amount: 100 })), payName = p => `Đợt ${p.id}`, payListState = {};
const uiPanelDialog = () => {}, spCheckList = () => '', spCheckBind = () => {}, uiFormValid = () => true, spCheckValues = () => ['1', '2'], spMsg = () => {};
const spState = { meta: {} }, renderPaymentsPage = async () => {}, spCloseDialog = () => { closed++; }, spCan = () => true, spOnce = (s, h) => { save = h; };
const uiToast = (m, o) => { toast = [m, o]; };
const uiMoney = String, uiConfirm = async (q) => { asked = q; return true; };
const api = { spendPayments: { listPayments: async () => ({ contractCode: 'HD-1', contractValue: 1000, valueOverridden: true, paidTotal: 850 }), markPaid: async (c, id) => { if (id === 2) throw new Error('thiếu hồ sơ'); }, undoPaid: async (c, id) => { undone.push(id); } } };
payBatchDialog();
save().then(() => toast[1].undo()).then(() => console.log(JSON.stringify({ closed, msg: toast[0], undone, asked })));
"""
    out = _run("payments.js", "payBatchDialog", _js("spend_payment.js", r"^function payPaidWarning\(.*?^}") + code)
    assert out["closed"] == 1 and out["undone"] == [1]
    assert out["msg"] == "Đã ghi nhận 1 đợt thanh toán. Không ghi được: HD-1 Đợt 2: thiếu hồ sơ"
    assert out["asked"] == "HD-1: tổng đã trả sẽ vượt giá trị hợp đồng 50. Vẫn ghi nhận?"      # 850 + 100 picked + 100 picked - 1000
