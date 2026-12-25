"""Plain Vietnamese cause + next step for the raw text of a failed connection (socket / OpenSSL / DNS)."""
import re
from typing import Optional

_CAUSES = [
    (r"timed out|timeout", "Máy chủ không trả lời trong thời gian chờ. Kiểm tra firewall, địa chỉ và số cổng."),
    (r"hostname mismatch|certificate is not valid for|doesn't match", "Chứng chỉ của máy chủ không ghi địa chỉ vừa nhập. Nhập đúng tên miền (FQDN) in trong chứng chỉ thay cho IP."),
    (r"certificate has expired", "Chứng chỉ của máy chủ đã hết hạn. Gia hạn chứng chỉ ở máy chủ rồi thử lại."),
    (r"CERTIFICATE_VERIFY_FAILED|self[- ]signed|unable to get (local )?issuer", "ICO chưa tin chứng chỉ của máy chủ. Dán chứng chỉ CA vào ô CA, hoặc dùng địa chỉ có chứng chỉ hợp lệ."),
    (r"WRONG_VERSION_NUMBER|UNKNOWN_PROTOCOL|record layer failure", "Cổng này không nói HTTPS. Kiểm tra lại số cổng."),
    (r"\[SSL|SSLError|handshake", "Không bắt tay được TLS với máy chủ. Kiểm tra cổng và phiên bản TLS mà máy chủ cho phép."),
    (r"Connection refused|Errno 111", "Máy chủ từ chối kết nối ở cổng này. Kiểm tra địa chỉ, số cổng và dịch vụ có đang chạy không."),
    (r"Name or service not known|getaddrinfo|nodename nor servname|No address associated|Temporary failure in name resolution", "Không tìm thấy tên máy chủ trong DNS. Kiểm tra chính tả hoặc nhập địa chỉ IP."),
    (r"No route to host|Network is unreachable|Errno 11[03]\b", "Không có đường mạng tới máy chủ. Kiểm tra firewall và VLAN giữa ICO và máy chủ."),
    (r"Connection reset|Remote end closed|EOF occurred", "Máy chủ đóng kết nối giữa chừng. Kiểm tra số cổng và firewall."),
]


def explain(raw: Optional[str]) -> Optional[str]:
    """The sentence to show first (the raw text goes under "Chi tiết"); None when the text is not a known network failure."""
    if not raw or re.search(r"(?<![:.\d])[45]\d\d\b(?!\.)|DsScan|Unauthorized|Forbidden", raw):      # the server answered: its own message says why
        return None
    return next((text for pat, text in _CAUSES if re.search(pat, raw, re.I)), None)
