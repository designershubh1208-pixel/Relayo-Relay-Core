from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time


# Unambiguous Base58 alphabet (avoids 0/O/I/l visual confusion)
REC_KEY_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
REC_KEY_PREFIX = "REC-"
REC_KEY_RANDOM_LEN = 12
SESSION_TOKEN_PREFIX = "sess_"
DEFAULT_SESSION_TTL_SEC = 20 * 86400  # 20 days of inactivity before auto-logout


def is_rec_api_key_format(candidate: str) -> bool:
    if not candidate.startswith(REC_KEY_PREFIX):
        return False
    suffix = candidate[len(REC_KEY_PREFIX):]
    return len(suffix) == REC_KEY_RANDOM_LEN and all(ch in REC_KEY_ALPHABET for ch in suffix)


def _derive_hmac_key(secret: str, context: str) -> bytes:
    """Derive a domain-separated 32-byte key from a configured secret."""
    clean = (secret or "").strip()
    if not clean:
        raise ValueError(f"Cryptographic secret for '{context}' must not be empty")
    return hmac.new(
        clean.encode("utf-8"),
        f"relayo:{context}:v1".encode("utf-8"),
        hashlib.sha256,
    ).digest()


def hash_api_key(raw_key: str, pepper: str) -> str:
    key = _derive_hmac_key(pepper, "api-key")
    return hmac.new(
        key,
        raw_key.strip().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_rec_api_key(pepper: str) -> tuple[str, str, str]:
    """Generate a unique REC-XXXXXXXXXXXX API key, its HMAC-SHA256 hash, and masked preview."""
    suffix = "".join(secrets.choice(REC_KEY_ALPHABET) for _ in range(REC_KEY_RANDOM_LEN))
    raw_key = f"{REC_KEY_PREFIX}{suffix}"
    key_hash = hash_api_key(raw_key, pepper)
    key_preview = f"{REC_KEY_PREFIX}{suffix[:4]}••••{suffix[-4:]}"
    return raw_key, key_hash, key_preview


def hash_password(password: str) -> str:
    """Hash password with a 16-byte random salt using PBKDF2-HMAC-SHA256 (210,000 iterations)."""
    salt = secrets.token_bytes(16)
    iterations = 210_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    try:
        algo, iter_str, salt_hex, dk_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def create_session_token(user_id: str, secret: str, ttl_sec: int = DEFAULT_SESSION_TTL_SEC) -> str:
    signing_key = _derive_hmac_key(secret, "session")
    payload = {"uid": user_id, "exp": int(time.time()) + ttl_sec}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(signing_key, b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{SESSION_TOKEN_PREFIX}{b64}.{sig}"


def verify_session_token(token: str, secret: str) -> str | None:
    if not token.startswith(SESSION_TOKEN_PREFIX):
        return None
    body = token[len(SESSION_TOKEN_PREFIX):]
    if "." not in body:
        return None
    b64, sig = body.split(".", 1)
    try:
        signing_key = _derive_hmac_key(secret, "session")
    except ValueError:
        return None
    expected_sig = hmac.new(signing_key, b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        uid = str(payload.get("uid") or "")
        return uid or None
    except Exception:
        return None


def generate_otp_code() -> str:
    return f"{secrets.randbelow(900000) + 100000:06d}"


def hash_otp(email: str, otp_code: str, secret: str) -> str:
    otp_key = _derive_hmac_key(secret, "otp")
    msg = f"{email.strip().lower()}:{otp_code.strip()}"
    return hmac.new(
        otp_key,
        msg.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
