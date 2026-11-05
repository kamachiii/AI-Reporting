"""Admin inbox for deduplicated application error incidents."""
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel

from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.chat_pipeline import tulis_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/errors", tags=["Admin - Error Center"])


class IncidentStatusUpdate(BaseModel):
    status: Literal["open", "acknowledged", "resolved"]


@router.get("/summary")
async def incident_summary(user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    row = await pool.fetchrow("""SELECT
        COUNT(*) FILTER (WHERE status = 'open')::int AS open_count,
        (SELECT id FROM admin_error_incidents ORDER BY last_seen_at DESC, id DESC LIMIT 1) AS latest_id,
        (SELECT occurrence_count FROM admin_error_incidents ORDER BY last_seen_at DESC, id DESC LIMIT 1) AS latest_count,
        (SELECT last_seen_at FROM admin_error_incidents ORDER BY last_seen_at DESC, id DESC LIMIT 1) AS latest_seen_at
        FROM admin_error_incidents""")
    latest = None
    if row["latest_id"] is not None:
        latest = {
            "id": row["latest_id"],
            "occurrence_count": row["latest_count"],
            "last_seen_at": row["latest_seen_at"].isoformat(),
        }
    return {"open_count": row["open_count"], "latest_activity": latest}


@router.get("")
async def list_incidents(
    status: Literal["open", "acknowledged", "resolved", "all"] = "open",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: dict = Depends(require_admin_role),
):
    pool = await get_core_pool()
    where = "" if status == "all" else "WHERE status = $1"
    args = () if status == "all" else (status,)
    count = await pool.fetchval(
        f"SELECT COUNT(*) FROM admin_error_incidents {where}", *args)
    rows = await pool.fetch(
        f"""SELECT id, category, code, cause_type, reason_code, branch_code,
                   role, summary, first_seen_at, last_seen_at,
                   occurrence_count, status, acknowledged_by, acknowledged_at,
                   resolved_by, resolved_at, last_audit_id
            FROM admin_error_incidents {where}
            ORDER BY CASE status WHEN 'open' THEN 0 WHEN 'acknowledged' THEN 1 ELSE 2 END,
                     last_seen_at DESC, id DESC
            LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}""",
        *args, limit, offset,
    )
    return {"data": [dict(row) for row in rows], "total": count,
            "limit": limit, "offset": offset, "status": status}


@router.patch("/{incident_id}/status")
async def update_incident_status(
    payload: IncidentStatusUpdate,
    incident_id: int = Path(..., ge=1),
    user: dict = Depends(require_admin_role),
):
    pool = await get_core_pool()
    actor_id = (user or {}).get("user_id")
    row = await pool.fetchrow("""UPDATE admin_error_incidents SET
        status = $2::varchar,
        acknowledged_by = CASE WHEN $2::varchar = 'acknowledged' THEN COALESCE(acknowledged_by, $3)
                               WHEN $2::varchar = 'open' THEN NULL ELSE acknowledged_by END,
        acknowledged_at = CASE WHEN $2::varchar = 'acknowledged' THEN COALESCE(acknowledged_at, CURRENT_TIMESTAMP)
                               WHEN $2::varchar = 'open' THEN NULL ELSE acknowledged_at END,
        resolved_by = CASE WHEN $2::varchar = 'resolved' THEN $3
                           WHEN $2::varchar = 'open' THEN NULL ELSE resolved_by END,
        resolved_at = CASE WHEN $2::varchar = 'resolved' THEN CURRENT_TIMESTAMP
                           WHEN $2::varchar = 'open' THEN NULL ELSE resolved_at END
        WHERE id = $1
        RETURNING id, status, category, branch_code, role, last_audit_id""",
        incident_id, payload.status, actor_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Insiden tidak ditemukan.")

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
    return dict(row)
