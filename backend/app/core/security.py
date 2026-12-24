"""Security primitives: Argon2id, opaque sessions, RFC 6238 TOTP MFA, signed URLs, scanning & headers."""

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any
from urllib.parse import quote

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import get_settings

_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Dangerous executable / script signatures checked during confidential upload scanning
_DISALLOWED_MAGIC_PREFIXES: tuple[bytes, ...] = (
    b"MZ",  # Windows PE/EXE/DLL
    b"\x7fELF",  # Linux ELF binary
    b"\xfe\xed\xfa",  # Mach-O
    b"\xca\xfe\xba\xbe",  # Mach-O fat / Java class
    b"#!/",  # Shell / script shebang
)
_DISALLOWED_EXTENSIONS: frozenset[str] = frozenset(
    {".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".js", ".vbs", ".msi", ".php", ".py", ".jar"}
)
_SCRIPT_BYTES_RE = re.compile(rb"(?i)(<script[\s>]|<\?php|javascript:|powershell\s+-e)")


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not plain_password or len(plain_password) < 12:
        raise ValueError("Password must be at least 12 characters long.")
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, Exception):
        return False


def generate_opaque_token(nbytes: int = 36) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token_sha256(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_totp_secret() -> str:
    """Generate a Base32 RFC 6238 TOTP secret compatible with authenticator apps."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_at_counter(secret: str, counter: int, digits: int = 6) -> str:
    padded = secret.upper() + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def verify_totp_code(secret: str, code: str, window: int = 1, period: int = 30) -> bool:
    """Constant-time RFC 6238 TOTP verification (±1 step drift window)."""
    clean = code.strip().replace(" ", "")
    if not clean.isdigit() or len(clean) != 6:
        return False
    cur_counter = int(time.time()) // period
    for delta in range(-window, window + 1):
        expected = _totp_at_counter(secret, cur_counter + delta)
        if hmac.compare_digest(expected, clean):
            return True
    return False


def build_totp_uri(secret: str, email: str, issuer: str = "CricAnalysis") -> str:
    return f"otpauth://totp/{quote(issuer)}:{quote(email)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"


def generate_recovery_codes(count: int = 6) -> tuple[list[str], list[str]]:
    """Return `(plaintext_once_codes, sha256_hashed_codes)`."""
    plain = [secrets.token_hex(4).upper() for _ in range(count)]
    hashed = [hash_token_sha256(c) for c in plain]
    return plain, hashed


def sign_file_download_token(
    file_id: str, organization_id: str, expires_epoch: int, secret_key: str
) -> str:
    """Create a short-lived HMAC-SHA256 signed download token."""
    payload = f"{file_id}.{organization_id}.{expires_epoch}"
    sig = hmac.new(secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_file_download_token(
    token: str, secret_key: str
) -> tuple[str, str] | None:
    """Validate HMAC signature and expiration; returns `(file_id, org_id)` or `None`."""
    parts = token.split(".")
    if len(parts) != 4:
        return None
    file_id, org_id, exp_str, sig = parts
    try:
        exp_epoch = int(exp_str)
    except ValueError:
        return None
    if int(time.time()) > exp_epoch:
        return None
    payload = f"{file_id}.{org_id}.{exp_str}"
    expected_sig = hmac.new(
        secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected_sig, sig):
        return None
    return file_id, org_id


def sanitize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection (Excel/Sheets CWE-1236) on exports."""
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def scan_uploaded_file(filename: str, content: bytes) -> tuple[str, str | None]:
    """Heuristic malware/content safety scanner for confidential uploads.

    Returns `(scan_status, reason)`. Note: complements (does not replace) ClamAV in production.
    """
    ext = Path(filename).suffix.lower()
    if ".." in filename or "/" in filename or "\\" in filename:
        return "QUARANTINED", "Path traversal characters detected in filename."
    if ext in _DISALLOWED_EXTENSIONS:
        return "QUARANTINED", f"Executable or script extension '{ext}' is blocked."
    head = content[:64]
    for prefix in _DISALLOWED_MAGIC_PREFIXES:
        if head.startswith(prefix):
            return "QUARANTINED", "Binary/executable magic bytes detected in upload."
    if ext in {".csv", ".txt", ".json", ".xml", ".html"} and _SCRIPT_BYTES_RE.search(content[:65536]):
        return "QUARANTINED", "Embedded script content detected inside text upload."
    return "CLEAN_HEURISTIC", None


class InMemoryRateLimiter:
    """Simple per-IP/route sliding-window rate limiter for auth & sensitive endpoints."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        dq = self._hits[key]
        cutoff = now - window_seconds
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= max_requests:
            return False
        dq.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = InMemoryRateLimiter()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach defensive OWASP HTTP security headers to every API response."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        settings = get_settings()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-XSS-Protection"] = "0"
        if request.url.path.startswith(("/api/v1/auth", "/api/v1/security", "/api/v1/auction")):
            response.headers["Cache-Control"] = "no-store"
        if settings.tls_enabled or settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
