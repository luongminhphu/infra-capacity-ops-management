"""Password-based protection of a configuration file (BF11): PBKDF2-HMAC-SHA256 600 000 rounds, random 16-byte salt,
two sub-keys (Fernet encryption / HMAC of the manifest). The file password is never stored or logged."""
import base64
import hashlib
import hmac
import json
import os
from typing import Any, Dict, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken

ITERATIONS = 600_000
MIN_PASSPHRASE = 12


class WrongPassphrase(Exception):
    """Wrong file password, or the data was altered."""


def params_new() -> Dict[str, Any]:
    return {"kdf": "pbkdf2-sha256", "iterations": ITERATIONS, "salt": base64.b64encode(os.urandom(16)).decode()}


def _keys(passphrase: str, params: Dict[str, Any]) -> Tuple[bytes, bytes]:
    if params.get("kdf") != "pbkdf2-sha256" or int(params.get("iterations", 0)) < ITERATIONS:
        raise WrongPassphrase("Tham số mã hoá của file không hợp lệ.")
    master = hashlib.pbkdf2_hmac("sha256", passphrase.encode(), base64.b64decode(params["salt"]), int(params["iterations"]))
    return (base64.urlsafe_b64encode(hmac.new(master, b"ico-enc", "sha256").digest()),
            hmac.new(master, b"ico-mac", "sha256").digest())


def seal(obj: Any, passphrase: str, params: Optional[Dict[str, Any]] = None) -> Tuple[bytes, Dict[str, Any]]:
    params = params or params_new()
    enc, _ = _keys(passphrase, params)
    return Fernet(enc).encrypt(json.dumps(obj, ensure_ascii=False).encode()), params


def open_(data: bytes, params: Dict[str, Any], passphrase: str) -> Any:
    enc, _ = _keys(passphrase, params)
    try:
        return json.loads(Fernet(enc).decrypt(data))
    except InvalidToken:
        raise WrongPassphrase("Sai mật khẩu file (hoặc file đã bị sửa).") from None


def mac(manifest: Dict[str, Any], passphrase: str) -> str:
    """HMAC-SHA256 over the manifest without its `hmac` field (sorted keys, so the byte form is stable)."""
    body = {k: v for k, v in manifest.items() if k != "hmac"}
    _, key = _keys(passphrase, manifest["kdf"])
    return hmac.new(key, json.dumps(body, sort_keys=True, ensure_ascii=False).encode(), "sha256").hexdigest()


def verify_mac(manifest: Dict[str, Any], passphrase: str) -> bool:
    return hmac.compare_digest(mac(manifest, passphrase), str(manifest.get("hmac", "")))
