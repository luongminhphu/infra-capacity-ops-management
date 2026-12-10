"""Password-based protection of a configuration file (BF11): PBKDF2-HMAC-SHA256 600 000 rounds, random 16-byte salt,
two sub-keys (Fernet encryption / HMAC of the manifest). The file password is never stored or logged."""
import base64
import hashlib
import hmac
import json
import os
from typing import Any, Dict, NamedTuple

from cryptography.fernet import Fernet

ITERATIONS = 600_000
MAX_ITERATIONS = 2_000_000
MIN_PASSPHRASE = 12


class WrongPassphrase(Exception):
    """Wrong file password, or the data was altered."""


def params_new() -> Dict[str, Any]:
    return {"kdf": "pbkdf2-sha256", "iterations": ITERATIONS, "salt": base64.b64encode(os.urandom(16)).decode()}


class Keys(NamedTuple):
    enc: bytes
    mac: bytes


def derive(params: Any, passphrase: str) -> Keys:
    """PBKDF2 once per export / restore. Parameters come from an untrusted file: any malformed value → WrongPassphrase."""
    try:
        if params.get("kdf") != "pbkdf2-sha256":
            raise ValueError("kdf")
        n = params["iterations"]
        if type(n) is not int or not ITERATIONS <= n <= MAX_ITERATIONS:
            raise ValueError("iterations")
        salt = base64.b64decode(params["salt"], validate=True)
        if len(salt) != 16:
            raise ValueError("salt")
        master = hashlib.pbkdf2_hmac("sha256", passphrase.encode(), salt, n)
    except Exception:
        raise WrongPassphrase("Tham số mã hoá của file không hợp lệ.") from None
    return Keys(base64.urlsafe_b64encode(hmac.new(master, b"ico-enc", "sha256").digest()),
                hmac.new(master, b"ico-mac", "sha256").digest())


def seal(obj: Any, keys: Keys) -> bytes:
    return Fernet(keys.enc).encrypt(json.dumps(obj, ensure_ascii=False).encode())


def open_(data: bytes, keys: Keys) -> Any:
    try:
        return json.loads(Fernet(keys.enc).decrypt(data))
    except Exception:
        raise WrongPassphrase("Sai mật khẩu file (hoặc file đã bị sửa).") from None


def mac(manifest: Dict[str, Any], keys: Keys) -> str:
    """HMAC-SHA256 over the manifest without its `hmac` field (sorted keys, so the byte form is stable)."""
    body = {k: v for k, v in manifest.items() if k != "hmac"}
    return hmac.new(keys.mac, json.dumps(body, sort_keys=True, ensure_ascii=False).encode(), "sha256").hexdigest()


def verify_mac(manifest: Dict[str, Any], keys: Keys) -> bool:
    return hmac.compare_digest(mac(manifest, keys), str(manifest.get("hmac", "")))
