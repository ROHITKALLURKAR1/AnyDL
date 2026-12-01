import json
import secrets
import threading
import time
from typing import Optional
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from fastapi import Header, HTTPException

from .config import TURNSTILE_SECRET_KEY

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
SESSION_GRANT_TTL_SECONDS = 8 * 60 * 60
ALLOWED_HOSTNAMES = {"localhost", "127.0.0.1"}
_session_grants: dict[str, float] = {}
_session_grants_lock = threading.Lock()


def verify_turnstile(token: str, origin: Optional[str]) -> None:
    if not TURNSTILE_SECRET_KEY:
        raise HTTPException(status_code=503, detail="CAPTCHA is not configured.")

    origin_hostname = urlparse(origin or "").hostname
    if origin_hostname not in ALLOWED_HOSTNAMES:
        raise HTTPException(status_code=403, detail="CAPTCHA verification is only available from this local app.")

    payload = urlencode({"secret": TURNSTILE_SECRET_KEY, "response": token}).encode()
    request = Request(
        TURNSTILE_VERIFY_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read())
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=502,
            detail="Could not reach the CAPTCHA verification service. Try again.",
        ) from error

    if not isinstance(result, dict) or not result.get("success"):
        raise HTTPException(status_code=400, detail="CAPTCHA verification failed. Please try again.")
    if result.get("hostname") != origin_hostname or result.get("action") != "anydl":
        raise HTTPException(status_code=400, detail="CAPTCHA verification did not match this app.")


def issue_session_grant() -> str:
    now = time.time()
    grant = secrets.token_urlsafe(32)
    with _session_grants_lock:
        expired = [token for token, expires_at in _session_grants.items() if expires_at <= now]
        for token in expired:
            del _session_grants[token]
        _session_grants[grant] = now + SESSION_GRANT_TTL_SECONDS
    return grant


def require_session_grant(
    token: Optional[str] = Header(default=None, alias="X-AnyDL-Verification"),
) -> None:
    with _session_grants_lock:
        expires_at = _session_grants.get(token or "")
        if expires_at is None or expires_at <= time.time():
            _session_grants.pop(token or "", None)
            raise HTTPException(status_code=401, detail="Complete CAPTCHA verification to continue.")
