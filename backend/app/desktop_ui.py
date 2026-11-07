"""Sajikan tampilan React bila aplikasi dijalankan dari installer pelanggan."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse


def frontend_dist() -> Path | None:
    raw = os.environ.get("UP_FRONTEND_DIST", "").strip()
    if raw:
        path = Path(raw)
    else:
        path = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if (path / "index.html").is_file():
        return path
    return None


def mount_desktop_frontend(app: FastAPI) -> None:
    if os.environ.get("UP_DESKTOP") != "1":
        return
    dist = frontend_dist()
    if dist is None:
        return
    index = dist / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    def desktop_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if full_path == "ui" or full_path.startswith("ui/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = _safe_file(dist, full_path)
        if candidate is not None:
            return FileResponse(candidate)
        return FileResponse(index)


def _safe_file(dist: Path, relative: str) -> Path | None:
    if not relative or relative.endswith("/"):
        return None
    root = dist.resolve()
    candidate = (dist / relative).resolve()
    if candidate != root and root not in candidate.parents:
        return None
    if candidate.is_file():
        return candidate
    return None
