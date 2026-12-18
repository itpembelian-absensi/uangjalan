from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.licensing.codec import LicenseError
from app.licensing.gate import license_required
from app.licensing.hardware import HardwareIdError
from app.licensing.service import activate_license, current_status

router = APIRouter(prefix="/api/license", tags=["license"])


class LicenseInstallIn(BaseModel):
    license_text: str = Field(min_length=20, max_length=20000)


@router.get("/status")
def license_status():
    status = current_status()
    status["enforced"] = license_required()
    return status


@router.post("/install")
def license_install(body: LicenseInstallIn):
    try:
        return activate_license(body.license_text)
    except HardwareIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LicenseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Lisensi tidak bisa disimpan.") from exc
