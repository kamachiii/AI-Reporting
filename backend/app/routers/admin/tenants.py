"""Endpoints admin untuk Tenant (penunjuk cabang -> database).

Model baru: tenants TIDAK menyimpan kredensial. Satu baris tenant
= penunjuk satu cabang ke satu entri di db_connections.
Satu cabang = satu database; satu database boleh dipakai banyak cabang.
"""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
import asyncpg
import logging

from app.core.database import get_core_pool
from app.core.security import require_admin_role, decrypt_credential
from app.services.chat_pipeline import tulis_audit
from app.services.admin_audit import audit_admin
from app.services.eval_runner import ambil_run_terakhir, status_gate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Tenants"])


class TenantCreate(BaseModel):
    branch_code: str
    db_connection_id: int


async def _introspect_dan_simpan(pool, branch_code: str) -> int | None:
    """Introspeksi skema DB tenant lalu simpan ke schema_config_json (F1.2).

    Best-effort: mengembalikan jumlah tabel, atau None bila koneksi/introspeksi
    gagal (tidak menggagalkan operasi connect yang memanggilnya).
    """
    from app.services.schema_introspector import introspect_schema

    row = await pool.fetchrow(
        """
        SELECT dc.db_host, dc.db_port, dc.db_name, dc.db_username, dc.db_password
        FROM tenants t
        JOIN db_connections dc ON dc.id = t.db_connection_id
        WHERE t.branch_code = $1
        """,
        branch_code,
    )
    if not row:
        return None
    conn = None
    try:
        password = decrypt_credential(row["db_password"])
        conn = await asyncpg.connect(
            host=row["db_host"], port=row["db_port"], database=row["db_name"],
            user=row["db_username"], password=password, timeout=5.0)
        skema = await introspect_schema(conn)
    except Exception as e:
        logger.warning(f"Auto-introspeksi skema {branch_code} gagal: {e}")
        return None
    finally:
        if conn:
            await conn.close()
    await pool.execute(
        "UPDATE tenants SET schema_config_json = $2::jsonb, updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1",
        branch_code, json.dumps(skema))
    return len(skema["tables"])


@router.get("/tenants")
async def get_tenants(user: dict = Depends(require_admin_role)):
    """
    Daftar semua tenant (cabang yang terhubung database).
    Kredensial tidak dikirim balik — hanya metadata ringkas.
    """
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT t.branch_code, t.db_connection_id,
                   dc.name AS db_name_label, dc.db_host, dc.db_port,
                   dc.db_name, t.is_active, t.chat_tier2,
                   COALESCE(t.chat_mode, CASE WHEN t.chat_tier2 THEN 'tier2' ELSE 'vanna' END) AS chat_mode
            FROM tenants t
            JOIN db_connections dc ON dc.id = t.db_connection_id
            ORDER BY t.branch_code
        """)
        return [
            {
                "branch_code": r["branch_code"],
                "db_connection_id": r["db_connection_id"],
                "db_name_label": r["db_name_label"],
                "db_host": r["db_host"],
                "db_port": r["db_port"],
                "db_name": r["db_name"],
                "is_active": r["is_active"],
                "chat_tier2": r["chat_tier2"],
                "chat_mode": r["chat_mode"],
            } for r in rows
        ]
    except Exception as e:
        logger.error(f"Error fetching tenants: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/tenants")
@audit_admin("tenant-create", target="payload.branch_code", branch="payload.branch_code")
async def create_tenant(payload: TenantCreate, user: dict = Depends(require_admin_role)):
    """Hubungkan cabang ke database registry (pilih dari dropdown)."""
    try:
        pool = await get_core_pool()
        branch_row = await pool.fetchrow(
            "SELECT is_active FROM branches WHERE code = $1", payload.branch_code)
        if not branch_row:
            raise HTTPException(status_code=404,
                detail=f"Cabang '{payload.branch_code}' tidak ditemukan.")
        if not branch_row["is_active"]:
            raise HTTPException(status_code=400,
                detail=f"Cabang '{payload.branch_code}' sedang nonaktif — aktifkan dulu sebelum menghubungkan database.")
        conn_row = await pool.fetchrow(
            "SELECT id, is_active FROM db_connections WHERE id = $1", payload.db_connection_id)
        if not conn_row:
            raise HTTPException(status_code=404,
                detail=f"Database dengan ID {payload.db_connection_id} tidak ada di registry.")
        if not conn_row["is_active"]:
            raise HTTPException(status_code=400,
                detail="Database ini sedang dinonaktifkan di registry dan tidak bisa dihubungkan.")

        # Satu cabang hanya boleh satu database (UNIQUE branch_code juga menjaga)
        already = await pool.fetchval("SELECT 1 FROM tenants WHERE branch_code = $1", payload.branch_code)
        if already:
            raise HTTPException(status_code=400,
                detail=f"Cabang {payload.branch_code} sudah terhubung ke sebuah database. Putuskan dulu jika ingin mengganti.")

        await pool.execute("""
            INSERT INTO tenants (branch_code, db_connection_id)
            VALUES ($1, $2)
        """, payload.branch_code, payload.db_connection_id)

        # Introspeksi skema: tunggu maksimal 4 detik agar respons HTTP segera kembali ke pengguna.
        # Jika DB remote/WAN butuh waktu lebih lama, lanjutkan di background task tanpa membuat modal macet/loading terus.
        n_tabel = None
        try:
            n_tabel = await asyncio.wait_for(_introspect_dan_simpan(pool, payload.branch_code), timeout=4.0)
        except asyncio.TimeoutError:
            logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", payload.branch_code)
            asyncio.create_task(_introspect_dan_simpan(pool, payload.branch_code))
        except Exception as e_intro:
            logger.warning("Auto-introspeksi cabang %s gagal: %s", payload.branch_code, e_intro)

        pesan = f"Database berhasil dihubungkan ke cabang {payload.branch_code}"
        if n_tabel is not None:
            pesan += f" (skema: {n_tabel} tabel)"
        return {"message": pesan}
    except HTTPException:
        raise
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Cabang ini sudah memiliki database")
    except asyncpg.exceptions.ForeignKeyViolationError:
        raise HTTPException(status_code=400, detail="Cabang atau database tidak valid")
    except Exception as e:
        logger.error(f"Error creating tenant: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/tenants/{branch_code}")
@audit_admin("tenant-update", target="branch_code", branch="branch_code")
async def update_tenant(branch_code: str, payload: TenantCreate, user: dict = Depends(require_admin_role)):
    """Ganti database yang ditunjuk cabang."""
    try:
        pool = await get_core_pool()
        new_conn = payload.db_connection_id
        conn_ok = await pool.fetchval(
            "SELECT is_active FROM db_connections WHERE id = $1", new_conn)
        if conn_ok is None:
            raise HTTPException(status_code=404,
                detail=f"Database dengan ID {new_conn} tidak ada di registry.")
        if not conn_ok:
            raise HTTPException(status_code=400,
                detail="Database tujuan sedang dinonaktifkan di registry.")

        existing = await pool.fetchrow(
            "SELECT db_connection_id FROM tenants WHERE branch_code = $1", branch_code)
        if not existing:
            # Upsert fallback: jika relasi tenant belum ada, hubungkan langsung
            await pool.execute("""
                INSERT INTO tenants (branch_code, db_connection_id, schema_config_json, is_active, updated_at)
                VALUES ($1, $2, '{}'::jsonb, TRUE, CURRENT_TIMESTAMP)
            """, branch_code, new_conn)
            try:
                await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
            except asyncio.TimeoutError:
                logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", branch_code)
                asyncio.create_task(_introspect_dan_simpan(pool, branch_code))
            except Exception as e_intro:
                logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
            return {"message": f"Database berhasil dihubungkan ke cabang {branch_code}"}

        if new_conn != existing["db_connection_id"]:
            await pool.execute("""
                UPDATE tenants SET db_connection_id = $1, updated_at = CURRENT_TIMESTAMP
                WHERE branch_code = $2
            """, new_conn, branch_code)
            try:
                await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
            except asyncio.TimeoutError:
                logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", branch_code)
                asyncio.create_task(_introspect_dan_simpan(pool, branch_code))
            except Exception as e_intro:
                logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
        return {"message": f"Database cabang {branch_code} berhasil diganti"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating tenant {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/tenants/{branch_code}")
@audit_admin("tenant-delete", target="branch_code", branch="branch_code")
async def delete_tenant(branch_code: str, user: dict = Depends(require_admin_role)):
    """Putuskan koneksi database dari cabang (tenant dihapus; registry tetap)."""
    try:
        pool = await get_core_pool()
        result = await pool.execute("DELETE FROM tenants WHERE branch_code = $1", branch_code)
        if result == "DELETE 0":
            raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
        return {"message": f"Koneksi database cabang {branch_code} berhasil diputus"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting tenant {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/tenants/{branch_code}/test-connection")
@audit_admin("tenant-test-connection", target="branch_code", branch="branch_code")
async def test_tenant_connection(branch_code: str, user: dict = Depends(require_admin_role)):
    """Tes koneksi nyata database milik cabang (via registry)."""
    try:
        pool = await get_core_pool()
        row = await pool.fetchrow("""
            SELECT dc.id, dc.db_host, dc.db_port, dc.db_name, dc.db_username, dc.db_password
            FROM tenants t
            JOIN db_connections dc ON dc.id = t.db_connection_id
            WHERE t.branch_code = $1
        """, branch_code)
        if not row:
            raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
        password = decrypt_credential(row["db_password"])
        conn = await asyncpg.connect(
            host=row["db_host"], port=row["db_port"], database=row["db_name"],
            user=row["db_username"], password=password, timeout=5.0)
        await conn.close()
        return {"status": "connected", "message": "Koneksi berhasil"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Test connection failed for {branch_code}: {e}")
        return {"status": "disconnected", "message": f"Gagal koneksi: {str(e)}"}


@router.post("/tenants/{branch_code}/refresh-schema")
@audit_admin("tenant-refresh-schema", target="branch_code", branch="branch_code")
async def refresh_tenant_schema(branch_code: str, user: dict = Depends(require_admin_role)):
    """Introspeksi ulang skema DB tenant & simpan ke schema_config_json (F1.2).

    Berbeda dari auto-introspeksi (best-effort), endpoint ini melempar error
    yang jelas bila tenant tak ada (404) atau DB tenant tak bisa dihubungi (502).
    """
    from app.services.schema_introspector import introspect_schema

    pool = await get_core_pool()
    row = await pool.fetchrow(
        """
        SELECT dc.db_host, dc.db_port, dc.db_name, dc.db_username, dc.db_password
        FROM tenants t
        JOIN db_connections dc ON dc.id = t.db_connection_id
        WHERE t.branch_code = $1
        """,
        branch_code,
    )
    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"Tenant untuk cabang '{branch_code}' tidak ditemukan. Hubungkan database terlebih dahulu.")

    password = decrypt_credential(row["db_password"])
    try:
        conn = await asyncpg.connect(
            host=row["db_host"], port=row["db_port"], database=row["db_name"],
            user=row["db_username"], password=password, timeout=5.0)
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Gagal terhubung ke database tenant: {str(e).splitlines()[0][:150]}")
    try:
        skema = await introspect_schema(conn)
    finally:
        await conn.close()

    n_tabel = len(skema["tables"])
    n_kolom = sum(len(info["columns"]) for info in skema["tables"].values())
    await pool.execute(
        "UPDATE tenants SET schema_config_json = $2::jsonb, updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1",
        branch_code, json.dumps(skema))
    return {"message": f"Skema '{branch_code}' diperbarui: {n_tabel} tabel / {n_kolom} kolom",
            "tables": n_tabel, "columns": n_kolom}


# ===========================================================================
# F2.6 — toggle Tier 2 (Verified Text2SQL) per tenant
# ===========================================================================
class Tier2ToggleRequest(BaseModel):
    enabled: bool


class TenantModeUpdate(BaseModel):
    mode: str = Field(pattern="^(vanna|tier2|tier1)$")


@router.post("/tenants/{branch_code}/mode")
async def set_tenant_mode(branch_code: str, payload: TenantModeUpdate,
                          user: dict = Depends(require_admin_role)):
    """Ubah mode eksekusi AI untuk satu tenant: vanna | tier2 | tier1.

    - vanna: Pure Vanna engine (cepat, luwes, tanpa gerbang verifier).
    - tier2: Enterprise Verified Text2SQL (kueri kompleks, wajib lolos 6 gerbang
             dan gate aktivasi eval golden-set).
    - tier1: Deterministik (rencana JSON, paling ketat).
    """
    pool = await get_core_pool()
    try:
        row = await pool.fetchrow(
            "SELECT id FROM tenants WHERE branch_code = $1", branch_code)
        if not row:
            pesan = f"Tenant untuk cabang '{branch_code}' tidak ditemukan."
            await tulis_audit(
                pool, user_id=(user or {}).get("user_id"),
                branch_code=branch_code,
                prompt_text=f"[mode-toggle] {branch_code}",
                ai_json_filter={"chat_mode": payload.mode},
                generated_sql=None, execution_time_ms=None,
                status="error", error_message=pesan)
            raise HTTPException(status_code=404, detail=pesan)

        is_tier2 = (payload.mode == "tier2")
        if is_tier2:
            run_terakhir = await ambil_run_terakhir(pool, row["id"])
            gate = status_gate({"branch_code": branch_code}, run_terakhir)
            if not gate["tier2_diizinkan"]:
                await tulis_audit(
                    pool, user_id=(user or {}).get("user_id"),
                    branch_code=branch_code,
                    prompt_text=f"[mode-toggle] {branch_code}",
                    ai_json_filter={"chat_mode": payload.mode,
                                    "gate_ditolak": gate["alasan"]},
                    generated_sql=None, execution_time_ms=None,
                    status="error", error_message=gate["alasan"])
                raise HTTPException(status_code=400, detail=gate["alasan"])
    except HTTPException:
        raise

    await pool.execute(
        "UPDATE tenants SET chat_mode = $2, chat_tier2 = $3, updated_at = CURRENT_TIMESTAMP "
        "WHERE branch_code = $1",
        branch_code, payload.mode, is_tier2)
    await tulis_audit(
        pool, user_id=(user or {}).get("user_id"), branch_code=branch_code,
        prompt_text=f"[mode-toggle] {branch_code}",
        ai_json_filter={"chat_mode": payload.mode, "chat_tier2": is_tier2},
        generated_sql=None, execution_time_ms=None,
        status="success", error_message=None)
    return {"branch_code": branch_code, "chat_mode": payload.mode, "chat_tier2": is_tier2}


@router.post("/tenants/{branch_code}/tier2")
async def set_tenant_tier2(branch_code: str, payload: Tier2ToggleRequest,
                           user: dict = Depends(require_admin_role)):
    """Aktifkan/matikan jalur Tier 2 (docs v2 §1) untuk satu tenant."""
    pool = await get_core_pool()
    try:
        row = await pool.fetchrow(
            "SELECT id FROM tenants WHERE branch_code = $1", branch_code)
        if not row:
            pesan = f"Tenant untuk cabang '{branch_code}' tidak ditemukan."
            await tulis_audit(
                pool, user_id=(user or {}).get("user_id"),
                branch_code=branch_code,
                prompt_text=f"[tier2-toggle] {branch_code}",
                ai_json_filter={"chat_tier2": payload.enabled},
                generated_sql=None, execution_time_ms=None,
                status="error", error_message=pesan)
            raise HTTPException(status_code=404, detail=pesan)
        if payload.enabled:
            run_terakhir = await ambil_run_terakhir(pool, row["id"])
            gate = status_gate({"branch_code": branch_code}, run_terakhir)
            if not gate["tier2_diizinkan"]:
                await tulis_audit(
                    pool, user_id=(user or {}).get("user_id"),
                    branch_code=branch_code,
                    prompt_text=f"[tier2-toggle] {branch_code}",
                    ai_json_filter={"chat_tier2": True,
                                    "gate_ditolak": gate["alasan"]},
                    generated_sql=None, execution_time_ms=None,
                    status="error", error_message=gate["alasan"])
                raise HTTPException(status_code=400, detail=gate["alasan"])
    except HTTPException:
        raise
    await pool.execute(
        "UPDATE tenants SET chat_tier2 = $2, updated_at = CURRENT_TIMESTAMP "
        "WHERE branch_code = $1",
        branch_code, payload.enabled)
    await tulis_audit(
        pool, user_id=(user or {}).get("user_id"), branch_code=branch_code,
        prompt_text=f"[tier2-toggle] {branch_code}",
        ai_json_filter={"chat_tier2": payload.enabled},
        generated_sql=None, execution_time_ms=None,
        status="success", error_message=None)
    return {"branch_code": branch_code, "chat_tier2": payload.enabled}
