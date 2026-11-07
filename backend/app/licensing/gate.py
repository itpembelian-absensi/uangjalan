"""Menahan API bila lisensi komputer ini tidak sah."""

from __future__ import annotations

import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.licensing.service import current_status

_EXEMPT = {"/api/license/status", "/api/license/install"}


def license_required() -> bool:
    """Desktop dan MODE=production wajib lisensi. Development lokal tidak."""
    if os.environ.get("UP_DESKTOP") == "1":
        return True
    mode = os.environ.get("MODE")
    if mode is None:
        from app.core.config import settings

        mode = settings.mode
    return mode.strip().lower() == "production"


def is_license_exempt(path: str, method: str) -> bool:
    if not license_required():
        return True
    if method.upper() == "OPTIONS":
        return True
    normalized = path.rstrip("/") or "/"
    if normalized in _EXEMPT:
        return True
    if (
        os.environ.get("UP_DESKTOP") == "1"
        and method.upper() == "GET"
        and not normalized.startswith("/api")
    ):
        return True
    return False


class LicenseMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if is_license_exempt(request.url.path, request.method):
            return await call_next(request)
        status = current_status()
        if status["ok"]:
            return await call_next(request)
        return JSONResponse(
            status_code=403,
            content={
                "detail": status["message"],
                "code": "license_required",
                "hardware_id": status.get("hardware_id") or "",
            },
        )
