"""Optional shared-password auth with signed session cookies.

If FINTRACK_PASSWORD is unset, every request passes. The static SPA shell is
always served; only /api/* (except auth + health) is protected.
"""
import hmac

from fastapi import Request
from fastapi.responses import JSONResponse
from itsdangerous import BadSignature, TimestampSigner
from starlette.middleware.base import BaseHTTPMiddleware

from . import config

_signer: TimestampSigner | None = None

PUBLIC_PATHS = {"/api/auth/login", "/api/auth/status", "/api/health"}


def get_signer() -> TimestampSigner:
    global _signer
    if _signer is None:
        _signer = TimestampSigner(config.get_secret())
    return _signer


def make_session_cookie() -> str:
    return get_signer().sign(b"family").decode()


def is_valid_session(value: str | None) -> bool:
    if not value:
        return False
    try:
        get_signer().unsign(value, max_age=config.SESSION_MAX_AGE)
        return True
    except BadSignature:
        return False


def check_password(candidate: str) -> bool:
    return hmac.compare_digest(candidate.encode(), config.PASSWORD.encode())


def auth_enabled() -> bool:
    return bool(config.PASSWORD)


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if (
            auth_enabled()
            and path.startswith("/api/")
            and path not in PUBLIC_PATHS
            and not is_valid_session(request.cookies.get(config.SESSION_COOKIE))
        ):
            return JSONResponse({"detail": "authentication required"}, status_code=401)
        return await call_next(request)
