"""Cek tanpa model: apakah data mekanik servis terisi sebelum agen dipanggil.

Dipindah apa adanya dari vanna_engine (12 Des 2026). Probe tetap lewat verifier dan executor baca-saja.
"""
import logging
import re

from app.services.database_source import current_source
from app.services.dimensi_permintaan import requested_group_dimensions
from app.services.query_executor import verify_and_execute
from app.services.sql_guard import SqlGuardError

logger = logging.getLogger(__name__)


async def _eksekusi_vanna_terverifikasi(pool_tenant, sql: str, sc: dict,
                                        kb_forbidden, row_cap: int = 500,
                                        params=None) -> dict:
    """Eksekusi SQL BUATAN LLM lewat gerbang penuh (Fase B durable fix).

    SQL builder internal (revenue/komparasi/rincian deterministik, splitter
    fanout) TIDAK lewat sini — dibentuk kode tepercaya dan dieksekusi jalur
    AST-only seperti semula (provenance-based trust boundary).
    Verdict deterministik gagal -> SqlGuardError (fail-closed; pemanggil
    single-query boleh repair maks 2x, fanout gagal per-tab). Transient
    (timeout/executor/asyncpg) -> propagasi ke pemanggil apa adanya.
    """
    hasil = await verify_and_execute(pool_tenant, sql, sc, params=params,
                                     kb_forbidden=kb_forbidden, row_cap=row_cap)
    if not hasil["verdict"]["ok"]:
        raise SqlGuardError(
            f"verifier menolak (gate {hasil['verdict'].get('gate')}): "
            f"{hasil['verdict'].get('reason')}")
    return hasil["result"]


def _kolom_skema(schema: dict, table_name: str) -> set[str]:
    tables = schema.get("tables") or {}
    info = next((value for name, value in tables.items()
                 if str(name).casefold() == table_name.casefold()), {})
    columns = (info.get("columns") or []) if isinstance(info, dict) else []
    return {
        str(column.get("name") if isinstance(column, dict) else column).casefold()
        for column in columns
    }


async def _preflight_mekanik_terisi(
    pool_tenant, schema: dict, kb_forbidden, question: str,
) -> dict | None:
    """Cek cepat apakah kode mekanik tersedia sebelum memanggil provider.

    Hanya aktif untuk permintaan rincian mekanik servis dan skema yang punya
    relasi transaksi mekanik yang dikenali. Tabel master saja tidak cukup.
    Query tetap parameterized, melalui verifier, tenant_pool, dan executor
    read-only yang sama dengan SQL Agent. `None` berarti skema tidak cukup
    dikenal untuk melakukan preflight dengan aman.
    """
    if "mekanik" not in requested_group_dimensions(question):
        return None
    if not re.search(r"\b(?:servis|service|bengkel|work\s+order|\bwo\b)\b",
                     question or "", re.IGNORECASE):
        return None
    wo_columns = _kolom_skema(schema, "srvt_wo")
    detail_columns = _kolom_skema(schema, "srvt_wodetail")
    faktur_columns = _kolom_skema(schema, "srvt_faktur")
    faktur_detail_columns = _kolom_skema(schema, "srvt_fakturdetail")
    years = set(re.findall(r"\b20\d{2}\b", question or ""))
    year = next(iter(years)) if len(years) == 1 else None
    clauses = []

    # Baris jasa pada faktur menyimpan nama/kode mekanik yang benar-benar
    # ditugaskan. Hitung kehadiran data transaksi, bukan keberadaan master.
    fact_detail_codes = [column for column in (
        "kode_mechanic", "kode_mekanik", "kodemechanic", "kodemekanik",
        "nama_mechanic", "nama_mekanik", "namamechanic", "namamekanik",
    ) if column in faktur_detail_columns]
    if fact_detail_codes and "nomor_faktur" in faktur_detail_columns and {
        "nomor", "tanggal",
    }.issubset(faktur_columns):
        assigned = " OR ".join(
            f"(fd.{column} IS NOT NULL AND TRIM(fd.{column}::text) <> '')"
            for column in fact_detail_codes
        )
        conditions = [f"({assigned})"]
        if "batal" in faktur_columns:
            conditions.append("NOT COALESCE(f.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM f.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_faktur AS f "
            "JOIN srvt_fakturdetail AS fd ON fd.nomor_faktur = f.nomor "
            "WHERE " + " AND ".join(conditions)
        )

    # Mekanik juga dapat dicatat pada header WO/faktur atau per rincian tugas.
    # Kehadiran tabel master saja tidak membuktikan ada penugasan transaksi.
    wo_code = next((column for column in (
        "kode_mechanic", "kode_mekanik", "kodemechanic", "kodemekanik",
    ) if column in wo_columns), None)
    if wo_code and "tanggal" in wo_columns:
        conditions = [
            f"w.{wo_code} IS NOT NULL",
            f"TRIM(w.{wo_code}::text) <> ''",
        ]
        if "batal" in wo_columns:
            conditions.append("NOT COALESCE(w.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM w.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_wo AS w WHERE " + " AND ".join(conditions)
        )

    if {"nomor", "tanggal"}.issubset(wo_columns) and {
        "nomor_wo", "kode_mekanik",
    }.issubset(detail_columns):
        conditions = [
            "d.kode_mekanik IS NOT NULL",
            "TRIM(d.kode_mekanik::text) <> ''",
        ]
        if "batal" in wo_columns:
            conditions.append("NOT COALESCE(w.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM w.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_wo AS w "
            "JOIN srvt_wodetail AS d ON d.nomor_wo = w.nomor "
            "WHERE " + " AND ".join(conditions)
        )

    mechanic_code = next((column for column in (
        "kode_mechanic", "kode_mekanik", "kodemechanic", "kodemekanik",
    ) if column in faktur_columns), None)
    if mechanic_code and (not year or "tanggal" in faktur_columns):
        conditions = [
            f"f.{mechanic_code} IS NOT NULL",
            f"TRIM(f.{mechanic_code}::text) <> ''",
        ]
        if "batal" in faktur_columns:
            conditions.append("NOT COALESCE(f.batal, FALSE)")
        if year:
            conditions.append("EXTRACT(YEAR FROM f.tanggal)::int = $1::int")
        clauses.append(
            "SELECT 1 FROM srvt_faktur AS f WHERE " + " AND ".join(conditions)
        )

    if not clauses:
        return None
    sql = " UNION ALL ".join(clauses) + " LIMIT 1"
    params = [int(year)] if year else None
    if not current_source().profil.template_asli:
        from app.services.internal_sql import compile_internal_sql
        sql,params=compile_internal_sql(sql,params or [],current_source())
    try:
        hasil = await _eksekusi_vanna_terverifikasi(
            pool_tenant, sql, schema, kb_forbidden, row_cap=1, params=params)
    except SqlGuardError:
        # Skema/profil tenant yang berbeda: lewati probe dan biarkan jalur
        # Agent + verifier menangani query seperti biasa.
        logger.debug("Preflight mekanik dilewati karena verifier menolak probe")
        return None
    return {
        "available": bool(hasil.get("rows")),
        "sql": sql,
        "duration_ms": int(hasil.get("duration_ms") or 0),
    }
