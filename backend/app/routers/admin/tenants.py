"""Endpoints admin untuk Tenant (penunjuk cabang -> database).

Model baru: tenants TIDAK menyimpan kredensial. Satu baris tenant
= penunjuk satu cabang ke satu entri di db_connections.
Satu cabang = satu database; satu database boleh dipakai banyak cabang.
SQL ada di `app.services.tenant_admin_data` (review 4.3); router memvalidasi dan memetakan galat.
"""
import asyncio
import json
import logging

import asyncpg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, field_validator

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin

from app.services import tenant_admin_data as data
from app.services.admin_audit import audit_admin


logger = logging.getLogger(__name__)

# Task latar harus dipegang referensinya: event loop hanya menyimpan referensi lemah, jadi task yang tak dipegang
# bisa dibuang pemulung memori sebelum selesai.
_TUGAS_LATAR: set[asyncio.Task] = set()


def _jalankan_di_latar(coro) -> None:
    tugas = asyncio.create_task(coro)
    _TUGAS_LATAR.add(tugas)
    tugas.add_done_callback(_TUGAS_LATAR.discard)
router = APIRouter(prefix="/admin", tags=["Admin - Tenants"])


_SQL_SAMBUNG_ULANG = data.SQL_SAMBUNG_ULANG  # nama lama


class TenantCreate(BaseModel):
    branch_code: str
    db_connection_id: int


class TenantStatusUpdate(BaseModel):
    is_active: bool


class TenantZonaWaktuUpdate(BaseModel):
    zona_waktu_data: str

    @field_validator("zona_waktu_data")
    @classmethod
    def _zona_iana(cls, value: str) -> str:
        from app.services.waktu_tenant import zona_valid
        value = (value or "").strip()
        if not zona_valid(value):
            raise ValueError("zona_waktu_data harus nama zona IANA yang valid, mis. Asia/Jakarta")
        return value


async def _validate_active_branch(pool, branch_code: str) -> None:
    row = await data.status_cabang(pool, branch_code)
    if not row:
        raise HTTPException(
            status_code=404, detail=f"Cabang '{branch_code}' tidak ditemukan.")
    if not row["company_aktif"]:
        raise HTTPException(
            status_code=400,
            detail=f"Perusahaan induk cabang '{branch_code}' sedang nonaktif.")
    if not row["branch_aktif"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cabang '{branch_code}' sedang nonaktif — aktifkan dulu sebelum menghubungkan database.")


async def _hitung_ulang_kesiapan(pool, db_connection_id: int) -> None:
    """Fase 2.6: setelah refresh skema, dataset diperiksa ulang; kolom hilang/tipe berubah -> domain Sebagian."""
    from app.services import kesiapan
    from app.services.profil_data import ProfilTidakTersedia
    try:
        await kesiapan.hitung_sumber(pool, db_connection_id)
    except (ProfilTidakTersedia, ValueError, LookupError) as error:
        logger.warning('Kesiapan sumber %s gagal dihitung ulang: %s', db_connection_id, type(error).__name__)


async def _introspect_dan_simpan(pool, branch_code: str) -> int | None:
    from app.services.source_introspection import introspect_source
    from app.services.tenant_pool import get_tenant_pool_manager
    row=await data.sumber_tenant(pool,branch_code)
    if not row:return None
    try:
        tenant_pool=await get_tenant_pool_manager().get_pool(row)
        schema=await introspect_source(tenant_pool,row)
        status=await data.simpan_skema(pool,branch_code,json.dumps(schema),row['id'],row['source_revision'])
        if status=='UPDATE 0':raise RuntimeError('Sumber berubah selama introspeksi')
        # Di latar: introspeksi dibungkus wait_for 4 detik; hitung ulang tidak boleh memicu introspeksi ganda.
        _jalankan_di_latar(_hitung_ulang_kesiapan(pool,row['id']))
        return len(schema['tables'])
    except Exception as error:
        logger.warning('Introspeksi cabang %s gagal: %s',branch_code,type(error).__name__)
        return None


@router.get("/tenants")
async def get_tenants(user: dict = Depends(require_platform_admin)):
    """
    Daftar tenant untuk admin. Password tidak pernah dikirim; username
    database disertakan sebagai metadata koneksi untuk detail cabang.
    """
    pool = await get_core_pool()
    rows = await data.daftar_tenant(pool)
    return [
        {
            "branch_code": r["branch_code"],
            "db_connection_id": r["db_connection_id"],
            "db_name_label": r["db_name_label"],
            "db_host": r["db_host"],
            "db_port": r["db_port"],
            "db_name": r["db_name"],
            "db_username": r["db_username"],
            'db_engine':r.get('db_engine','postgresql'),
            "is_active": r["is_active"],
            "branch_active": r["branch_active"],
            "company_active": r["company_active"],
            "db_connection_active": r["db_connection_active"],
            "zona_waktu_data": r.get("zona_waktu_data") or "Asia/Jakarta",
        } for r in rows
    ]


@router.post("/tenants")
@audit_admin("tenant-create", target="payload.branch_code", branch="payload.branch_code")
async def create_tenant(payload: TenantCreate, user: dict = Depends(require_platform_admin)):
    """Hubungkan cabang ke database registry (pilih dari dropdown)."""
    try:
        pool = await get_core_pool()
        await _validate_active_branch(pool, payload.branch_code)
        conn_row = await data.registry(pool, payload.db_connection_id)
        if not conn_row:
            raise HTTPException(status_code=404,
                detail=f"Database dengan ID {payload.db_connection_id} tidak ada di registry.")
        if not conn_row["is_active"]:
            raise HTTPException(status_code=400,
                detail="Database ini sedang dinonaktifkan di registry dan tidak bisa dihubungkan.")

        # Satu cabang hanya boleh satu database (UNIQUE branch_code juga menjaga)
        already = await data.status_putus(pool, payload.branch_code)
        if already and already.get("diputus_pada") is None:
            raise HTTPException(status_code=400,
                detail=f"Cabang {payload.branch_code} sudah terhubung ke sebuah database. Putuskan dulu jika ingin mengganti.")

        if already:
            # Sambung ulang cabang yang pernah diputus: KB, kuota, dan langganan lama dipulihkan.
            await data.sambung_ulang(pool, payload.branch_code, payload.db_connection_id)
        else:
            await data.sisipkan_tenant(pool, payload.branch_code, payload.db_connection_id)

        # Introspeksi skema: tunggu maksimal 4 detik agar respons HTTP segera kembali ke pengguna.
        # Jika DB remote/WAN butuh waktu lebih lama, lanjutkan di background task tanpa membuat modal macet/loading terus.
        n_tabel = None
        try:
            n_tabel = await asyncio.wait_for(_introspect_dan_simpan(pool, payload.branch_code), timeout=4.0)
        except TimeoutError:
            logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", payload.branch_code)
            _jalankan_di_latar(_introspect_dan_simpan(pool, payload.branch_code))
        except Exception as e_intro:
            logger.warning("Auto-introspeksi cabang %s gagal: %s", payload.branch_code, e_intro)

        pesan = f"Database berhasil dihubungkan ke cabang {payload.branch_code}"
        if n_tabel is not None:
            pesan += f" (skema: {n_tabel} tabel)"
        return {"message": pesan}
    except HTTPException:
        raise
    except asyncpg.exceptions.UniqueViolationError as exc:
        raise HTTPException(status_code=400, detail="Cabang ini sudah memiliki database") from exc
    except asyncpg.exceptions.ForeignKeyViolationError as exc:
        raise HTTPException(status_code=400, detail="Cabang atau database tidak valid") from exc


@router.put("/tenants/{branch_code}")
@audit_admin("tenant-update", target="branch_code", branch="branch_code")
async def update_tenant(branch_code: str, payload: TenantCreate, user: dict = Depends(require_platform_admin)):
    """Ganti database yang ditunjuk cabang."""
    pool = await get_core_pool()
    await _validate_active_branch(pool, branch_code)
    new_conn = payload.db_connection_id
    conn_ok = await data.registry_aktif(pool, new_conn)
    if conn_ok is None:
        raise HTTPException(status_code=404,
            detail=f"Database dengan ID {new_conn} tidak ada di registry.")
    if not conn_ok:
        raise HTTPException(status_code=400,
            detail="Database tujuan sedang dinonaktifkan di registry.")

    existing = await data.pemetaan(pool, branch_code)
    if existing and existing.get("diputus_pada") is not None:
        await data.sambung_ulang(pool, branch_code, new_conn)
        try:
            await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
        except TimeoutError:
            _jalankan_di_latar(_introspect_dan_simpan(pool, branch_code))
        except Exception as e_intro:
            logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
        return {"message": f"Database berhasil dihubungkan kembali ke cabang {branch_code}"}
    if not existing:
        # Upsert fallback: jika relasi tenant belum ada, hubungkan langsung
        await data.sisipkan_tenant_kosong(pool, branch_code, new_conn)
        try:
            await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
        except TimeoutError:
            logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", branch_code)
            _jalankan_di_latar(_introspect_dan_simpan(pool, branch_code))
        except Exception as e_intro:
            logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
        return {"message": f"Database berhasil dihubungkan ke cabang {branch_code}"}

    if new_conn != existing["db_connection_id"]:
        await data.ganti_sumber(pool, branch_code, new_conn)
        try:
            await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
        except TimeoutError:
            logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", branch_code)
            _jalankan_di_latar(_introspect_dan_simpan(pool, branch_code))
        except Exception as e_intro:
            logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
    return {"message": f"Database cabang {branch_code} berhasil diganti"}


@router.put("/tenants/{branch_code}/status")
@audit_admin("tenant-status", target="branch_code", branch="branch_code")
async def set_tenant_status(branch_code: str, payload: TenantStatusUpdate,
                            user: dict = Depends(require_platform_admin)):
    """Enable/disable a tenant mapping without removing the mapping."""
    pool = await get_core_pool()
    row = await data.lapisan_akses(pool, branch_code)
    if not row:
        raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")

    statuses = {
        "company_active": bool(row["company_active"]),
        "branch_active": bool(row["branch_active"]),
        "db_connection_active": bool(row["connection_active"]),
    }
    if payload.is_active and not all(statuses.values()):
        inactive = [name for name, active in statuses.items() if not active]
        raise HTTPException(
            status_code=400,
            detail=("Tenant tidak dapat diaktifkan karena status nonaktif: "
                    + ", ".join(inactive)))

    await data.ubah_status(pool, branch_code, payload.is_active)
    return {
        "branch_code": branch_code,
        "db_connection_id": row["db_connection_id"],
        "is_active": payload.is_active,
        "effective_access": payload.is_active and all(statuses.values()),
        **statuses,
        "message": f"Tenant cabang {branch_code} berhasil "
                   f"{'diaktifkan' if payload.is_active else 'dinonaktifkan'}",
    }


@router.put("/tenants/{branch_code}/zona-waktu")
@audit_admin("tenant-zona-waktu", target="branch_code", branch="branch_code")
async def set_tenant_zona_waktu(branch_code: str, payload: TenantZonaWaktuUpdate,
                                user: dict = Depends(require_platform_admin)):
    """Zona waktu data cabang: dasar frasa relatif seperti "tahun ini" dan "bulan lalu" (Fase 1.4)."""
    pool = await get_core_pool()
    try:
        ada = await data.ubah_zona_waktu(pool, branch_code, payload.zona_waktu_data)
    except data.MigrasiBelumDiterapkan as exc:
        raise HTTPException(status_code=409, detail=(
            "Kolom zona waktu belum tersedia: migrasi 051_zona_waktu_data belum diterapkan.")) from exc
    if not ada:
        raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
    return {"branch_code": branch_code, "zona_waktu_data": payload.zona_waktu_data,
            "message": f"Zona waktu data cabang {branch_code} menjadi {payload.zona_waktu_data}"}


@router.delete("/tenants/{branch_code}")
@audit_admin("tenant-delete", target="branch_code", branch="branch_code")
async def delete_tenant(branch_code: str, user: dict = Depends(require_platform_admin)):
    """Putuskan koneksi database dari cabang.

    Baris tenant TIDAK dihapus: KB, kuota, dan langganan cabang tetap tersimpan dan pulih saat cabang
    disambungkan lagi. Hapus permanen lewat DELETE /tenants/{kode}/permanen (admin root).
    """
    pool = await get_core_pool()
    result = await data.putuskan(pool, branch_code, user.get("user_id"))
    if result == "UPDATE 0":
        raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
    return {"message": f"Koneksi database cabang {branch_code} berhasil diputus. "
                       "KB dan kuota cabang tetap tersimpan."}


@router.delete("/tenants/{branch_code}/permanen")
@audit_admin("tenant-delete-permanent", target="branch_code", branch="branch_code")
async def delete_tenant_permanen(branch_code: str, user: dict = Depends(require_platform_admin)):
    """Hapus permanen tenant yang sudah diputus. Khusus admin root.

    Isi baris (KB, kuota, langganan) dikembalikan di respons sebagai ekspor terakhir sebelum dihapus.
    Transaksi kunci-hapus-audit wajib ada di `tenant_admin_data.hapus_permanen`.
    """
    if not user.get("is_root_admin"):
        raise HTTPException(status_code=403, detail="Hapus permanen tenant khusus admin root.")
    pool = await get_core_pool()
    with galat_http():
        row = await data.hapus_permanen(pool, user, branch_code)
    ekspor = {k: v for k, v in row.items() if k != "schema_config_json"}
    return {"message": f"Tenant cabang {branch_code} dihapus permanen.",
            "ekspor": jsonable_encoder(ekspor)}


@router.post("/tenants/{branch_code}/test-connection")
@audit_admin("tenant-test-connection", target="branch_code", branch="branch_code")
async def test_tenant_connection(branch_code: str, user: dict = Depends(require_platform_admin)):
    from app.services.source_probe import probe_source
    pool=await get_core_pool()
    row=await data.sumber_untuk_tes(pool,branch_code)
    if not row:raise HTTPException(404,detail='Tenant tidak ditemukan')
    return await probe_source(row,schema_loaded=bool(row['schema_config_json']))


@router.post("/tenants/{branch_code}/refresh-schema")
@audit_admin("tenant-refresh-schema", target="branch_code", branch="branch_code")
async def refresh_tenant_schema(branch_code: str, user: dict = Depends(require_platform_admin)):
    pool=await get_core_pool()
    exists=await data.tenant_ada(pool,branch_code)
    if not exists:raise HTTPException(404,detail='Tenant tidak ditemukan')
    count=await _introspect_dan_simpan(pool,branch_code)
    if count is None:raise HTTPException(502,detail='Introspeksi gagal. Periksa koneksi, izin dan cakupan skema. Snapshot sebelumnya dipertahankan.')
    raw=await data.skema_tersimpan(pool,branch_code)
    schema=json.loads(raw) if isinstance(raw,str) else raw
    columns=sum(len(info.get('columns') or []) for info in schema['tables'].values())
    return {'message':f'Skema {branch_code} diperbarui: {count} tabel/view','tables':count,'columns':columns}
