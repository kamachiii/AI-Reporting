"""Endpoints admin untuk Kelola Izin Role (Fase C RBAC, Revisi v3).

Melihat/mengubah `role_permissions` (migrasi 017): allowed_tables,
denied_columns, allowed_branches_mode per 7 role bisnis. Perubahan
berlaku seketika untuk chat berikutnya (izin dibaca per request, tanpa
restart). Tercatat di audit.
"""
import json
import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.chat_pipeline import tulis_audit
from app.services.kategori_pohon import mode_sumber


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/roles", tags=["Admin - Roles"])

_NAMA_TABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NAMA_KOLOM_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")


class RoleUpdate(BaseModel):
    permission_mode: str = "allow"
    allowed_tables: list[str] = Field(default_factory=list)
    denied_tables: list[str] = Field(default_factory=list)
    denied_columns: list[str] = Field(default_factory=list)
    allowed_branches_mode: str = "own"


class RoleCakupanUpdate(BaseModel):
    """Setelan role yang berlaku lintas perusahaan.

    Akses tabel tidak ada di sini: itu milik kategori di Role Perusahaan.
    """

    allowed_branches_mode: str = "own"
    denied_columns: list[str] = Field(default_factory=list)


class RoleCreate(BaseModel):
    role: str = Field(min_length=2, max_length=30, pattern=r"^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=240)


class RoleSourceUpdate(BaseModel):
    permission_mode: str = "allow"
    allowed_tables: list[str] = Field(default_factory=list)
    denied_tables: list[str] = Field(default_factory=list)
    denied_columns: list[str] = Field(default_factory=list)


async def _audit(pool, user, aksi: str, target: str,
                 status: str, detail: str | None = None) -> None:
    try:
        await tulis_audit(
            pool, user_id=(user or {}).get("user_id"),
            branch_code="GLOBAL", prompt_text=f"[{aksi}] {target}",
            ai_json_filter={"category": "admin", "aksi": aksi},
            generated_sql=None, execution_time_ms=None,
            status=status, error_message=detail)
    except Exception as e:
        logger.error("audit %s gagal: %s", aksi, e)


def _baris(row) -> dict:
    return {
        "role": row["role"],
        "label": row.get("label") or row["role"],
        "description": row.get("description") or "",
        "requires_source_mapping": bool(row.get("requires_source_mapping", False)),
        "mapped_source_count": int(row.get("mapped_source_count") or 0),
        "permission_mode": row.get("permission_mode") or "allow",
        "allowed_tables": list(row["allowed_tables"] or []),
        "denied_tables": list(row.get("denied_tables") or []),
        "denied_columns": list(row["denied_columns"] or []),
        "allowed_branches_mode": row["allowed_branches_mode"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.get("")
async def list_roles(user: dict = Depends(require_admin_role)):
    """Daftar role yang memiliki konfigurasi izin."""
    try:
        pool = await get_core_pool()
        rows = await pool.fetch(
            "SELECT p.role, p.permission_mode, p.allowed_tables, p.denied_tables, p.denied_columns, "
            "p.allowed_branches_mode, p.updated_at, r.label, r.description, "
            "r.requires_source_mapping, "
            "(SELECT COUNT(*) FROM role_source_permissions sp "
            "JOIN db_connections dc ON dc.id = sp.db_connection_id "
            "WHERE sp.role = p.role AND dc.is_active = TRUE) AS mapped_source_count "
            "FROM role_permissions p LEFT JOIN role_registry r ON r.role = p.role "
            "WHERE r.is_active IS DISTINCT FROM FALSE ORDER BY p.role")
    except Exception as e:
        logger.error("Error listing roles: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"items": [_baris(r) for r in rows]}


@router.post("")
async def create_role(payload: RoleCreate,
                      user: dict = Depends(require_admin_role)):
    """Buat role baru dalam keadaan belum dapat dipakai untuk chat."""
    role = payload.role
    if role in {"admin", "user"}:
        raise HTTPException(status_code=400, detail="Nama role tersebut dicadangkan.")
    try:
        pool = await get_core_pool()
        exists = await pool.fetchval(
            "SELECT 1 FROM role_registry WHERE role = $1", role)
        if exists:
            raise HTTPException(status_code=409, detail="Role sudah terdaftar.")
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "INSERT INTO role_registry "
                    "(role, label, description, requires_source_mapping) "
                    "VALUES ($1, $2, $3, TRUE)", role, payload.label.strip(),
                    payload.description.strip())
                await conn.execute(
                    "INSERT INTO role_permissions "
                    "(role, permission_mode, allowed_tables, denied_tables, "
                    "denied_columns, allowed_branches_mode) "
                    "VALUES ($1, 'unrestricted', '{}', '{}', '{}', 'own')", role)
        await _audit(pool, user, "role-create", role, "success")
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error creating role %s: %s", role, type(e).__name__)
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"role": role, "label": payload.label.strip(),
            "description": payload.description.strip(), "active": True,
            "requires_source_mapping": True,
            "message": "Role dibuat tanpa batasan tabel. Batasi akses lewat mode allow atau deny."}


def _parse_catalog(snapshot) -> list[dict]:
    if isinstance(snapshot, str):
        try:
            snapshot = json.loads(snapshot)
        except (TypeError, ValueError):
            return []
    tables = snapshot.get("tables") if isinstance(snapshot, dict) else None
    if not isinstance(tables, dict):
        return []
    catalog = []
    for name, definition in tables.items():
        if not isinstance(name, str) or not _NAMA_TABEL_RE.fullmatch(name):
            continue
        columns = definition.get("columns", []) if isinstance(definition, dict) else []
        clean_columns: list[str] = []
        for column in columns:
            column_name = column.get("name") if isinstance(column, dict) else None
            if isinstance(column_name, str) and _NAMA_TABEL_RE.fullmatch(column_name):
                clean_columns.append(column_name)
        clean_columns = sorted(set(clean_columns))
        catalog.append({"name": name, "columns": clean_columns})
    return sorted(catalog, key=lambda table: table["name"].casefold())


async def _source_catalog(pool, db_connection_id: int) -> dict | None:
    source = await pool.fetchrow(
        "SELECT id, name, db_name FROM db_connections "
        "WHERE id = $1 AND is_active = TRUE", db_connection_id)
    if not source:
        return None
    snapshot = await pool.fetchval(
        "SELECT schema_config_json FROM tenants WHERE db_connection_id = $1 "
        "AND is_active = TRUE ORDER BY updated_at DESC LIMIT 1", db_connection_id)
    tables = _parse_catalog(snapshot)
    return {"id": source["id"], "name": source["name"],
            "db_name": source["db_name"], "tables": tables,
            "schema_available": bool(tables)}


@router.get("/sources")
async def list_role_sources(user: dict = Depends(require_admin_role)):
    """List active data sources with the saved schema catalog, never credentials."""
    pool = await get_core_pool()
    rows = await pool.fetch(
        "SELECT dc.id, COALESCE(ska.mode, 'lama') AS mode "
        "FROM db_connections dc LEFT JOIN sumber_kategori_aktif ska "
        "ON ska.db_connection_id = dc.id "
        "WHERE dc.is_active = TRUE ORDER BY dc.name")
    items = []
    for row in rows:
        source = await _source_catalog(pool, row["id"])
        if source:
            items.append({key: value for key, value in source.items()
                          if key != "tables"} | {"table_count": len(source["tables"]),
                                                 "mode": row["mode"]})
    return {"items": items}


@router.get("/{role}/sources")
async def list_role_source_mappings(role: str,
                                   user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    registered = await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)
    if not registered:
        raise HTTPException(status_code=404, detail="Role tidak ditemukan.")
    rows = await pool.fetch(
        "SELECT dc.id, dc.name, dc.db_name, "
        "(rp.db_connection_id IS NOT NULL) AS is_mapped, "
        "COALESCE(ska.mode, 'lama') AS mode "
        "FROM db_connections dc "
        "LEFT JOIN role_source_permissions rp "
        "ON rp.db_connection_id = dc.id AND rp.role = $1 "
        "LEFT JOIN sumber_kategori_aktif ska ON ska.db_connection_id = dc.id "
        "WHERE dc.is_active = TRUE ORDER BY dc.name", role)
    return {"items": [dict(row) for row in rows]}


@router.get("/{role}/sources/{db_connection_id}")
async def get_role_source(role: str, db_connection_id: int,
                          user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    registered = await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)
    source = await _source_catalog(pool, db_connection_id)
    if not registered or not source:
        raise HTTPException(status_code=404, detail="Role atau sumber database tidak ditemukan.")
    mapping = await pool.fetchrow(
        "SELECT permission_mode, allowed_tables, denied_tables, denied_columns, updated_at "
        "FROM role_source_permissions WHERE role = $1 AND db_connection_id = $2",
        role, db_connection_id)
    return {
        "role": role, "source": source,
        "mode": await mode_sumber(pool, db_connection_id),
        "permission_mode": mapping["permission_mode"] if mapping else "unrestricted",
        "allowed_tables": list(mapping["allowed_tables"] or []) if mapping else [],
        "denied_tables": list(mapping["denied_tables"] or []) if mapping else [],
        "denied_columns": list(mapping["denied_columns"] or []) if mapping else [],
        "updated_at": mapping["updated_at"].isoformat()
        if mapping and mapping["updated_at"] else None,
    }


@router.put("/{role}/sources/{db_connection_id}")
async def update_role_source(role: str, db_connection_id: int,
                             payload: RoleSourceUpdate,
                             user: dict = Depends(require_admin_role)):
    pool = await get_core_pool()
    mode = await mode_sumber(pool, db_connection_id)
    if mode != "kategori":
        if payload.permission_mode not in {"unrestricted", "allow", "deny"}:
            raise HTTPException(status_code=400, detail="Mode izin tidak valid.")
        if payload.permission_mode == "allow" and not payload.allowed_tables:
            raise HTTPException(status_code=400, detail="Mode allow memerlukan minimal satu tabel.")
    catalog_source = await _source_catalog(pool, db_connection_id)
    if not catalog_source or not catalog_source["schema_available"]:
        raise HTTPException(status_code=409, detail="Snapshot skema sumber belum tersedia; izin belum disimpan.")
    catalog = {table["name"]: set(table["columns"])
               for table in catalog_source["tables"]}
    denied = list(dict.fromkeys(column.strip() for column in payload.denied_columns))
    if mode == "kategori":
        # Tabel untuk sumber ini diatur lewat kategori (Role Perusahaan).
        # Yang masih disimpan di sini hanya kolom yang selalu ditutup; nilai
        # tabel lama dipertahankan apa adanya supaya tidak ada perubahan izin
        # yang tidak diminta.
        lama = await pool.fetchrow(
            "SELECT permission_mode, allowed_tables, denied_tables "
            "FROM role_source_permissions WHERE role = $1 AND db_connection_id = $2",
            role, db_connection_id)
        permission_mode = lama["permission_mode"] if lama else "unrestricted"
        allowed = list(lama["allowed_tables"] or []) if lama else []
        denied_tables = list(lama["denied_tables"] or []) if lama else []
    else:
        allowed = list(dict.fromkeys(table.strip() for table in payload.allowed_tables))
        denied_tables = list(dict.fromkeys(table.strip() for table in payload.denied_tables))
        unknown_tables = [table for table in allowed + denied_tables if table not in catalog]
        if unknown_tables:
            raise HTTPException(status_code=400,
                                detail="Tabel tidak ditemukan pada skema database terpilih.")
        if payload.permission_mode == "unrestricted" and denied_tables:
            raise HTTPException(status_code=400,
                                detail="Mode semua tabel tidak menerima daftar tabel dilarang; pilih mode deny.")
        if payload.permission_mode == "allow" and denied_tables:
            raise HTTPException(status_code=400,
                                detail="Daftar tabel dilarang hanya berlaku pada mode deny.")
        if payload.permission_mode == "deny" and allowed:
            raise HTTPException(status_code=400,
                                detail="Daftar tabel diizinkan hanya berlaku pada mode allow.")
        permission_mode = payload.permission_mode
    if mode != "kategori":
        for table in allowed + denied_tables:
            if table not in catalog:
                raise HTTPException(status_code=400,
                                    detail="Tabel tidak ditemukan pada skema database terpilih.")
    for column in denied:
        if column.endswith("_*") and column.count("*") == 1:
            prefix = column[:-1]
            if not _NAMA_TABEL_RE.fullmatch(prefix) or not any(
                    table.startswith(prefix) for table in catalog):
                raise HTTPException(status_code=400, detail="Pola tabel dibatasi tidak ditemukan pada sumber.")
        elif _NAMA_KOLOM_RE.fullmatch(column):
            table_name, column_name = column.split(".", 1)
            if column_name not in catalog.get(table_name, set()):
                raise HTTPException(status_code=400, detail="Kolom dibatasi tidak ditemukan pada sumber.")
        else:
            raise HTTPException(status_code=400, detail="Pola kolom tidak valid.")
    role_row = await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)
    source_row = await pool.fetchval(
        "SELECT 1 FROM db_connections WHERE id = $1 AND is_active = TRUE",
        db_connection_id)
    if not role_row or not source_row:
        raise HTTPException(status_code=404, detail="Role atau sumber database tidak ditemukan.")
    await pool.execute(
        "INSERT INTO role_source_permissions "
        "(role, db_connection_id, permission_mode, allowed_tables, denied_tables, denied_columns) "
        "VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT (role, db_connection_id) "
        "DO UPDATE SET permission_mode = EXCLUDED.permission_mode, "
        "allowed_tables = EXCLUDED.allowed_tables, denied_tables = EXCLUDED.denied_tables, "
        "denied_columns = EXCLUDED.denied_columns, updated_at = CURRENT_TIMESTAMP",
        role, db_connection_id, permission_mode, allowed,
        denied_tables, denied)
    await _audit(pool, user, "role-source-update", f"{role}:{db_connection_id}", "success")
    return {"role": role, "db_connection_id": db_connection_id, "mode": mode,
            "permission_mode": permission_mode,
            "allowed_tables": allowed, "denied_tables": denied_tables,
            "denied_columns": denied}


@router.put("/{role}")
async def update_role(role: str, payload: RoleUpdate,
                      user: dict = Depends(require_admin_role)):
    """Ubah izin role terdaftar (berlaku untuk chat berikutnya)."""
    if payload.permission_mode not in {"unrestricted", "allow", "deny"}:
        raise HTTPException(status_code=400, detail="Mode izin tidak valid.")
    allowed = [t.strip() for t in payload.allowed_tables if t.strip()]
    denied_tables = [t.strip() for t in payload.denied_tables if t.strip()]
    if payload.permission_mode == "allow" and not allowed:
        raise HTTPException(status_code=400,
                            detail="Mode allow memerlukan minimal satu tabel.")
    if payload.permission_mode == "unrestricted" and denied_tables:
        raise HTTPException(status_code=400, detail="Daftar tabel dilarang memerlukan mode deny.")
    if payload.permission_mode == "allow" and denied_tables:
        raise HTTPException(status_code=400, detail="Daftar tabel dilarang hanya berlaku pada mode deny.")
    if payload.permission_mode == "deny" and allowed:
        raise HTTPException(status_code=400, detail="Daftar tabel diizinkan hanya berlaku pada mode allow.")
    for t in allowed + denied_tables:
        if not _NAMA_TABEL_RE.match(t):
            raise HTTPException(status_code=400,
                                detail=f"Nama tabel tidak valid: '{t}'.")
    denied = [d.strip() for d in payload.denied_columns if d.strip()]
    for d in denied:
        if d.endswith("_*") and d.count("*") == 1:
            if not _NAMA_TABEL_RE.match(d[:-1]):
                raise HTTPException(status_code=400,
                                    detail=f"Pola prefix tidak valid: '{d}'.")
        elif not _NAMA_KOLOM_RE.match(d):
            raise HTTPException(status_code=400,
                                detail=f"Kolom tidak valid: '{d}' "
                                       f"(format 'tabel.kolom' atau 'prefix_*').")
    if payload.allowed_branches_mode not in ("own", "all"):
        raise HTTPException(status_code=400,
                            detail="allowed_branches_mode harus 'own'/'all'.")
    try:
        pool = await get_core_pool()
        ada = await pool.fetchval(
            "SELECT 1 FROM role_permissions WHERE role = $1", role)
        if not ada:
            await _audit(pool, user, "role-update", role,
                         "error", "Role tidak ditemukan")
            raise HTTPException(status_code=404,
                                detail=f"Role '{role}' tidak ditemukan.")
        await pool.execute(
            "UPDATE role_permissions SET permission_mode = $1, allowed_tables = $2, "
            "denied_tables = $3, denied_columns = $4, allowed_branches_mode = $5, "
            "updated_at = CURRENT_TIMESTAMP WHERE role = $6",
            payload.permission_mode, allowed, denied_tables, denied,
            payload.allowed_branches_mode, role)
        await _audit(pool, user, "role-update", role, "success")
        row = await pool.fetchrow(
            "SELECT role, permission_mode, allowed_tables, denied_tables, denied_columns, "
            "allowed_branches_mode, updated_at FROM role_permissions "
            "WHERE role = $1", role)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error updating role %s: %s", role, e)
        raise HTTPException(status_code=500, detail="Internal server error")
    return _baris(row)

def _validasi_kolom_terlarang(denied: list[str]) -> list[str]:
    bersih = [kolom.strip() for kolom in denied if kolom.strip()]
    for kolom in bersih:
        if kolom.endswith("_*") and kolom.count("*") == 1:
            if not _NAMA_TABEL_RE.match(kolom[:-1]):
                raise HTTPException(status_code=400,
                                    detail=f"Pola prefix tidak valid: '{kolom}'.")
        elif not _NAMA_KOLOM_RE.match(kolom):
            raise HTTPException(status_code=400,
                                detail=f"Kolom tidak valid: '{kolom}' "
                                       f"(format 'tabel.kolom' atau 'prefix_*').")
    return bersih


@router.get("/{role}/cakupan")
async def get_role_cakupan(role: str,
                           user: dict = Depends(require_admin_role)):
    """Cakupan cabang dan kolom yang selalu ditutup untuk satu role."""
    pool = await get_core_pool()
    row = await pool.fetchrow(
        "SELECT role, denied_columns, allowed_branches_mode, updated_at "
        "FROM role_permissions WHERE role = $1", role)
    if not row:
        raise HTTPException(status_code=404, detail=f"Role '{role}' tidak ditemukan.")
    return {"role": row["role"],
            "denied_columns": list(row["denied_columns"] or []),
            "allowed_branches_mode": row["allowed_branches_mode"] or "own",
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None}


@router.put("/{role}/cakupan")
async def update_role_cakupan(role: str, payload: RoleCakupanUpdate,
                              user: dict = Depends(require_admin_role)):
    """Ubah cakupan cabang dan kolom terlarang tanpa menyentuh akses tabel."""
    if payload.allowed_branches_mode not in ("own", "all"):
        raise HTTPException(status_code=400,
                            detail="allowed_branches_mode harus 'own'/'all'.")
    denied = _validasi_kolom_terlarang(payload.denied_columns)
    pool = await get_core_pool()
    hasil = await pool.execute(
        "UPDATE role_permissions SET denied_columns = $1, "
        "allowed_branches_mode = $2, updated_at = CURRENT_TIMESTAMP "
        "WHERE role = $3", denied, payload.allowed_branches_mode, role)
    if hasil.endswith(" 0"):
        await _audit(pool, user, "role-cakupan-update", role, "error",
                     "Role tidak ditemukan")
        raise HTTPException(status_code=404, detail=f"Role '{role}' tidak ditemukan.")
    await _audit(pool, user, "role-cakupan-update", role, "success")
    row = await pool.fetchrow(
        "SELECT role, denied_columns, allowed_branches_mode, updated_at "
        "FROM role_permissions WHERE role = $1", role)
    return {"role": row["role"],
            "denied_columns": list(row["denied_columns"] or []),
            "allowed_branches_mode": row["allowed_branches_mode"],
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None}
