"""Admin inbox for deduplicated application error incidents.

SQL ada di `app.services.admin_error_incidents` (review 4.3); router mengurus auth dan audit.
"""
import logging
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services import admin_error_incidents as svc
from app.services.chat_pipeline import tulis_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/errors", tags=["Admin - Error Center"])


class IncidentStatusUpdate(BaseModel):
    status: Literal["open", "acknowledged", "resolved"]


@router.get("/summary")
async def incident_summary(user: dict = Depends(require_platform_admin)):
    pool = await get_core_pool()
    return await svc.ringkasan_insiden(pool)


@router.get("")
async def list_incidents(
    status: Literal["open", "acknowledged", "resolved", "all"] = "open",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_platform_admin),
):
    pool = await get_core_pool()
    return await svc.daftar_insiden(pool, status, limit, offset)


@router.patch("/{incident_id}/status")
async def update_incident_status(
    payload: IncidentStatusUpdate,
    incident_id: int = Path(..., ge=1),
    user: dict = Depends(require_platform_admin),
):
    pool = await get_core_pool()
    actor_id = (user or {}).get("user_id")
    with galat_http():
        hasil = await svc.ubah_status_insiden(pool, incident_id, payload.status, actor_id)

    try:
        await tulis_audit(
            pool, user_id=actor_id, branch_code="GLOBAL",
            prompt_text=f"[admin_error_incident_status] {incident_id}",
            ai_json_filter={"category": "admin_error_incident", "incident_id": incident_id,
                            "status": payload.status},
            generated_sql=None, execution_time_ms=None,
            status="success", error_message=None,
        )
    except Exception as error:
        logger.error("Audit perubahan status insiden gagal (%s)", type(error).__name__)
    return hasil
