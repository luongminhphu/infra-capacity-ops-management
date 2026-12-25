import pytest

from app.shared.neterr import explain


@pytest.mark.parametrize("raw, word", [
    ("Không kết nối được 10.0.0.1:443 — [Errno 111] Connection refused", "từ chối"),
    ("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: IP address mismatch, certificate is not valid for '10.9.9.9'. (_ssl.c:1001)", "FQDN"),
    ("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1001)", "hết hạn"),
    ("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate", "CA"),
    ("[SSL: WRONG_VERSION_NUMBER] wrong version number", "HTTPS"),
    ("[Errno -2] Name or service not known", "DNS"),
    ("[Errno 113] No route to host", "đường mạng"),
    ("Hết thời gian chờ — timed out", "thời gian chờ"),
])
def test_known_causes(raw, word):
    assert word in explain(raw)


def test_other_text_is_left_alone():
    assert explain("vcenter từ chối xác thực (401)") is None and explain(None) is None
    assert explain("HTTP 503 Gateway Timeout từ OME") is None and explain("401 Unauthorized: session timeout") is None
