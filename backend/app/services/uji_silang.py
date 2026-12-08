"""Uji silang dataset dengan angka laporan resmi dealer (Fase 2.3).

Admin memasukkan total tahunan dari laporan resmi (sementara isian manual, Keputusan terbuka 1). Sistem menghitung
angka dataset untuk tahun yang sama dari SQL dataset resmi (`katalog_definisi.susun_sql_dataset`) lewat
`verify_and_execute`, menyimpan keduanya, dan menampilkan selisihnya. Status per tahun:

- `cocok`: jumlah sama dan, bila diisi, nominal selisih kurang dari 1 rupiah;
- `dijelaskan`: ada selisih tetapi admin menulis penjelasannya;
- `selisih`: ada selisih tanpa penjelasan. Dataset dengan baris `selisih` tidak membuat domain Siap (2.5);
- `belum_diisi`: belum ada angka pembanding.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from sqlglot import exp

from app.services import katalog_data
from app.services import katalog_definisi as kd
from app.services import profil_data as pd

TOLERANSI_NOMINAL = Decimal("1")

_KOLOM = ("tahun", "jumlah_dataset", "nominal_dataset", "jumlah_pembanding", "nominal_pembanding",
          "sumber_pembanding", "penjelasan", "diperiksa_oleh", "diperiksa_pada")


def _desimal(nilai) -> Decimal | None:
    if nilai is None:
        return None
    try:
        return Decimal(str(nilai))
    except (InvalidOperation, ValueError):
        return None


def status_baris(b: dict) -> dict:
    """Tambahkan selisih (dataset - pembanding) dan status ke satu baris uji silang."""
    hasil = dict(b)
    sj = None
    if b.get("jumlah_pembanding") is not None and b.get("jumlah_dataset") is not None:
        sj = int(b["jumlah_dataset"]) - int(b["jumlah_pembanding"])
    nd, np_ = _desimal(b.get("nominal_dataset")), _desimal(b.get("nominal_pembanding"))
    sn = nd - np_ if nd is not None and np_ is not None else None
    hasil["selisih_jumlah"] = sj
    hasil["selisih_nominal"] = float(sn) if sn is not None else None
    beda = (sj not in (None, 0)) or (sn is not None and abs(sn) >= TOLERANSI_NOMINAL)
    if b.get("jumlah_pembanding") is None and np_ is None:
        hasil["status"] = "belum_diisi"
    elif not beda:
        hasil["status"] = "cocok"
    elif str(b.get("penjelasan") or "").strip():
        hasil["status"] = "dijelaskan"
    else:
        hasil["status"] = "selisih"
    return hasil


def pilih_metrik_nominal(metrik: list[dict], metrik_kode: str | None) -> dict | None:
    """Metrik nominal pembanding: yang diminta, atau metrik rupiah aditif aktif (yang disahkan lebih dulu)."""
    if metrik_kode:
        for m in metrik:
            if m["kode"] == metrik_kode:
                return m
        raise ValueError(f"Metrik '{metrik_kode}' tidak ada di dataset ini.")
    rupiah = [m for m in metrik if m.get("satuan") == "rupiah" and m.get("aditif") and m.get("aktif", True)]
    rupiah.sort(key=lambda m: (m.get("status") != "disahkan", m["kode"]))
    return rupiah[0] if rupiah else None


def susun_sql_tahun(definisi: dict, metrik: dict | None, tahun: int, dialect: str) -> str:
    """Jumlah baris dan nilai metrik nominal di atas SQL dataset untuk satu tahun kolom tanggal acuan."""
    if not definisi.get("kolom_tanggal"):
        raise ValueError("Dataset belum punya kolom tanggal acuan; uji silang per tahun tidak dapat dihitung.")
    dalam = kd._parse(kd.susun_sql_dataset(definisi, dialect), dialect, "SQL dataset")
    pilih = [exp.Count(this=exp.Star()).as_("jumlah")]
    if metrik:
        ekspresi = kd._parse(f"SELECT {metrik['ekspresi']} FROM x", dialect, "Ekspresi metrik").expressions[0]
        pilih.append(exp.alias_(ekspresi, "nominal"))
    kol = exp.column(definisi["kolom_tanggal"], table=kd.ALIAS_DATASET)
    awal, akhir = f"{tahun:04d}-01-01", f"{tahun + 1:04d}-01-01"
    sql = (exp.select(*pilih)
           .from_(exp.Subquery(this=dalam, alias=exp.TableAlias(this=exp.to_identifier(kd.ALIAS_DATASET))))
           .where(exp.and_(exp.GTE(this=kol, expression=exp.Literal.string(awal)),
                           exp.LT(this=kol.copy(), expression=exp.Literal.string(akhir)))))
    return sql.sql(dialect=dialect)


async def _hitung_dataset(core_pool, data: dict, metrik: dict | None, tahun: int, *, pool_manager=None,
                          jalankan=None) -> tuple[int | None, Decimal | None]:
    from app.services.database_source import _tenant, current_dialect, source_from_tenant, source_scope

    tenant, skema, _efektif, dilarang = await pd._konteks_tenant(core_pool, data["db_connection_id"])
    if jalankan is None:
        from app.services.query_executor import verify_and_execute as jalankan
    if pool_manager is None:
        from app.services.tenant_pool import get_tenant_pool_manager
        pool_manager = get_tenant_pool_manager()
    katalog, _ = await katalog_data.konteks_sumber(core_pool, data["db_connection_id"])
    token = _tenant.set(tenant)
    try:
        with source_scope(source_from_tenant(tenant)):
            dialect = current_dialect()
            definisi = kd.periksa_dataset(data, katalog, dialect)
            sql = susun_sql_tahun(definisi, metrik, tahun, dialect)
            pool_tenant = await pool_manager.get_pool(tenant)
            hasil = await jalankan(pool_tenant, sql, skema, kb_forbidden=dilarang)
    finally:
        _tenant.reset(token)
    verdict = hasil.get("verdict") or {}
    if not verdict.get("ok"):
        raise ValueError(f"Angka dataset tidak dapat dihitung: verifier menolak ({verdict.get('gate')}): "
                         f"{verdict.get('reason')}")
    baris = pd._baris_dict(hasil.get("result") or {})
    b = baris[0] if baris else {}
    jumlah = b.get("jumlah")
    return (int(jumlah) if jumlah is not None else None), _desimal(b.get("nominal"))


async def daftar(core_pool, dataset_id: int) -> dict:
    data = await katalog_data.detail_dataset(core_pool, dataset_id)
    rows = await core_pool.fetch(
        f"SELECT {', '.join(_KOLOM)} FROM uji_silang_dataset WHERE dataset_id = $1 ORDER BY tahun DESC", dataset_id)
    items = []
    for r in rows:
        b = dict(r)
        b["diperiksa_pada"] = b["diperiksa_pada"].isoformat() if b["diperiksa_pada"] else None
        for k in ("nominal_dataset", "nominal_pembanding"):
            b[k] = float(b[k]) if b[k] is not None else None
        items.append(status_baris(b))
    metrik = pilih_metrik_nominal(data.get("metrik") or [], None)
    return {"dataset_id": dataset_id, "kode": data["kode"], "metrik_nominal": metrik["kode"] if metrik else None,
            "items": items}


async def simpan(core_pool, dataset_id: int, payload: dict, user_id: int | None, **opsi) -> dict:
    """Hitung angka dataset untuk tahun itu sekarang, lalu simpan bersama angka pembanding admin."""
    tahun = int(payload["tahun"])
    data = await katalog_data.detail_dataset(core_pool, dataset_id)
    if data.get("galat"):
        raise ValueError(f"Definisi dataset tidak valid terhadap skema saat ini: {data['galat']}")
    metrik = pilih_metrik_nominal(data.get("metrik") or [], payload.get("metrik_kode"))
    if payload.get("nominal_pembanding") is not None and metrik is None:
        raise ValueError("Dataset belum punya metrik nominal (rupiah, aditif) untuk dibandingkan.")
    jumlah, nominal = await _hitung_dataset(core_pool, data, metrik, tahun, **opsi)
    await core_pool.execute(
        "INSERT INTO uji_silang_dataset (dataset_id, tahun, jumlah_dataset, nominal_dataset, jumlah_pembanding, "
        " nominal_pembanding, sumber_pembanding, penjelasan, diperiksa_oleh, diperiksa_pada) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, now()) "
        "ON CONFLICT (dataset_id, tahun) DO UPDATE SET jumlah_dataset = EXCLUDED.jumlah_dataset, "
        " nominal_dataset = EXCLUDED.nominal_dataset, jumlah_pembanding = EXCLUDED.jumlah_pembanding, "
        " nominal_pembanding = EXCLUDED.nominal_pembanding, sumber_pembanding = EXCLUDED.sumber_pembanding, "
        " penjelasan = EXCLUDED.penjelasan, diperiksa_oleh = EXCLUDED.diperiksa_oleh, diperiksa_pada = now()",
        dataset_id, tahun, jumlah, nominal, payload.get("jumlah_pembanding"),
        _desimal(payload.get("nominal_pembanding")), payload["sumber_pembanding"],
        (payload.get("penjelasan") or "").strip() or None, user_id)
    return await daftar(core_pool, dataset_id)


async def hapus(core_pool, dataset_id: int, tahun: int) -> None:
    status = await core_pool.execute(
        "DELETE FROM uji_silang_dataset WHERE dataset_id = $1 AND tahun = $2", dataset_id, tahun)
    if status == "DELETE 0":
        raise katalog_data.KatalogTidakAda("Uji silang untuk tahun itu tidak ditemukan.")
